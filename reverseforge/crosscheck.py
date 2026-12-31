"""What the tools that read one program say about the same function: where they agree, where they differ, and what only one of them saw.

Every run stays as it is. This reads the index and compares the newest run of each kind by the address of the functions, so nothing is started
and nothing is decided for the reader: a difference is shown with both sides and their origin.

Two tools count as two witnesses only for a question that they answer with different engines. Both ways to find functions here are of that kind:
Ghidra follows its own analysis, the quick map the tables of the program and Capstone. Two decompilers around the same core are one witness.
"""
from contextlib import closing
import json
import re
from . import knowledge

ENGINES={"ghidra":{"starts":"Ghidra analysis","calls":"Ghidra analysis","code":"Ghidra decompiler"},"map":{"starts":"program tables and Capstone","calls":"Capstone","code":None}}
KINDS=tuple(ENGINES)
_MADE=re.compile(r"(?:FUN|sub|thunk_FUN|SUB|LAB)_[0-9a-f]+",re.I)

def independent(a,b,question):
    """Whether two kinds of run are two witnesses for a question: starts, calls or code."""
    x,y=ENGINES[a].get(question),ENGINES[b].get(question);return x is not None and y is not None and x!=y

def _side(db,run):
    """{address: (id, name, certainty, whole)} and {address: called addresses} of one run."""
    fn={};who={}
    for i,n,a,c,refs,stub in db.execute("SELECT id,name,address,certainty,refs,stub FROM entries WHERE run=? AND kind='function'",(run,)):
        if ":" not in a:fn[a]=(i,n,c,refs=="available",bool(stub));who[i]=a
    calls={a:set() for a in fn}
    for s,t in db.execute("SELECT DISTINCT source,target FROM edges WHERE run=? AND kind='call' AND target IS NOT NULL",(run,)):
        if s in who and t in who and s!=t:calls[who[s]].add(who[t])
    return fn,calls

def compare(root,binary):
    """None when fewer than two tools read this program function by function."""
    _,db,sha,_=knowledge._open(root,binary)
    with closing(db):
        runs={}
        for run,ident,kind,tool,version,partial in db.execute("SELECT run,run_id,kind,tool,tool_version,partial FROM runs WHERE kind IN (%s) ORDER BY run"%",".join("?"*len(KINDS)),KINDS):runs[kind]={"run":run,"id":ident[:16],"tool":"quick map" if kind=="map" else tool,"version":version,"partial":bool(partial)}
        if len(runs)<2:return None
        sides={k:_side(db,r["run"]) for k,r in runs.items()}
    a,b="ghidra","map";fa,ca=sides[a];fb,cb=sides[b];rows=[]
    # A start that only one side has is no fault of the other when a limit ended that run.
    cut={k:runs[k]["partial"] and _limited(root,sha,runs[k]["id"]) for k in runs}
    for at in sorted({*fa,*fb},key=lambda x:(len(x),x)):
        x,y=fa.get(at),fb.get(at)
        if x and y:
            if x[4] or y[4]:continue  # a jump into a library is nobody's code
            # Only targets that both know as functions: a missing start is said once, and not again for every caller.
            p={t for t in ca[at] if t in fb};q={t for t in cb[at] if t in fa}
            if p!=q:rows.append({"address":at,"what":"calls",a:x[0],b:y[0],"name":_name(x,y),"only":{a:sorted(p-q),b:sorted(q-p)}})
        else:
            k=a if x else b;row=x or y
            if cut[b if x else a] or row[4]:continue
            rows.append({"address":at,"what":"start",k:row[0],"name":row[1],"only":k,"certainty":row[2]})
    both=[at for at in fa if at in fb];return {"binary":sha,"runs":runs,"both":len(both),"only":{a:len(fa)-len(both),b:len(fb)-len(both)},"incomplete":[k for k in cut if cut[k]],"rows":rows,"_sides":sides}

def _limited(root,sha,run):return knowledge.coverage(root,sha,run)["limit"]
def _name(x,y):return y[1] if _MADE.fullmatch(x[1]) and not _MADE.fullmatch(y[1]) else x[1]

def listing(root,binary,offset=0,most=40):
    """The differences between the tools as a short page, for show("differences")."""
    c=compare(root,binary)
    if c is None:raise ValueError("Only one tool has read this program function by function. A second reading (map or decompile) makes a comparison possible")
    kinds={w:sum(r["what"]==w for r in c["rows"]) for w in ("start","calls")};page=c["rows"][offset:offset+most]
    def brief(r):
        if r["what"]=="start":return {"address":r["address"],"name":r["name"],"what":"start","only":r["only"],"id":r[r["only"]],**({"certainty":r["certainty"]} if r["certainty"]!="observed" else {})}
        return {"address":r["address"],"name":r["name"],"what":"calls","ids":{k:r[k] for k in KINDS},"only":{k:v[:8] for k,v in r["only"].items() if v}}
    return {"kind":"differences","certainty":"observed","tools":{k:{"tool":r["tool"],**({"version":r["version"]} if r["version"] else {}),"run":r["id"]} for k,r in c["runs"].items()},"functions_in_both":c["both"],"differences":kinds,
        **({"not_finished":c["incomplete"]} if c["incomplete"] else {}),"rows":[brief(r) for r in page],**({"next_offset":offset+most} if offset+most<len(c["rows"]) else {})}

def of_function(db,run,kind,address):
    """What the other tool says about one function of a run, in the open index; None when there is no other reading or it says the same. For show."""
    other=next((k for k in KINDS if k!=kind),None)
    if kind not in KINDS or ":" in address:return None
    r=db.execute("SELECT run,run_id,tool,partial,config FROM runs WHERE kind=? ORDER BY run DESC LIMIT 1",(other,)).fetchone()
    if r is None:return None
    see=lambda n:db.execute("SELECT id,certainty,stub FROM entries WHERE run=? AND kind='function' AND address=?",(n,address)).fetchone();mine,its=see(run),see(r[0]);head={"tool":"quick map" if other=="map" else r[2],"run":r[1][:16]}
    if mine is None or mine[2] or its and its[2]:return None
    if its is None:return None if json.loads(r[4]).get("limit_reached") else {**head,"start":"not seen"}
    # Only targets that both know as functions, as in compare.
    sql="SELECT DISTINCT n.address FROM edges e JOIN entries n ON n.run=e.run AND n.id=e.target WHERE e.run=? AND e.source=? AND e.kind='call' AND n.address<>? AND EXISTS(SELECT 1 FROM entries o WHERE o.run=? AND o.kind='function' AND o.address=n.address)"
    a,b=({x for x, in db.execute(sql,(n,i,address,o))} for n,i,o in ((run,mine[0],r[0]),(r[0],its[0],run)))
    out={**({"start":"confirmed"} if mine[1]=="inferred"!=its[1] else {}),**({"calls_only_here":sorted(a-b)[:8]} if a-b else {}),**({"calls_only_there":sorted(b-a)[:8]} if b-a else {})}
    return {**head,"id":its[0],**out} if out else None
