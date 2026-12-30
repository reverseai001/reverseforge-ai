"""What changed between two analyses of a program, so that nobody reads again what stayed the same.

match.py says which function is which. That is similarity, and a similar function can hide a changed number. Here a function counts as the same only
when its machine code is the same, instruction by instruction, and every address in it leads to the partner of what the old one led to. Without the
machine code of both sides nothing is called the same. When in doubt a function is told as changed: reading it once more costs less than a wrong word."""
from collections import Counter,defaultdict
from difflib import unified_diff
import re
from . import match

STATES=("changed","new","removed","same")
_HEX=re.compile(r"(?<![\w.])-?0x[0-9a-f]+\b")
_JUMP=re.compile(r"(?:BND )?(?:J\w+|CALL|LOOP\w*|B|BL|BLX|B\.\w+|CB\w+|TB\w+)\b")
_BYTES=16  # what the detail keeps of a piece of data

class _Side:
    def __init__(self,detail,rows):
        self.detail=detail;self.rows=rows;self.at={r["offset"]:i for i,r in enumerate(rows) if r["offset"] is not None};self.data={int(c["address"],16):c for c in detail.all_data()};self.code={};self.cut=set()
        base=int(detail.program["image_base"],16);top=max([*self.at,*self.data,base]);self.range=(base,top+0x10000);self.spans=sorted(self.at)
        for r in rows:
            if r["offset"] is None or r["address"] not in detail.index["functions"]:continue
            f=detail.function(r["address"])
            if f["asm_cut"]:self.cut.add(self.at[r["offset"]])
            elif f["asm"]:self.code[self.at[r["offset"]]]=self.shape(f)
    def outside(self,i):
        """The name of the function of another library that this entry stands for, or None."""
        r=self.rows[i]
        if r["offset"] is None:return r["name"]
        c=self.code.get(i)
        if c is None:return r["name"] if r["named"] and i not in self.cut else None
        return r["name"] if r["named"] and len(c[0])<=3 and re.match(r"(?:BND )?JMP (?:qword|dword) ptr \[@\]$",c[0][-1]) else None
    def shape(self,f):
        """(the instructions without addresses, [(how, address)], the ways between the blocks) of one function."""
        asm=f["asm"];out=[];refs=[];place={int(a,16):n for n,(a,_) in enumerate(asm)}
        for a,text in asm:
            jump=_JUMP.match(text)
            def one(m):
                v=int(m[0],16)
                if v in place and jump:refs.append(("here",place[v]));return "@"
                known=v in self.at or v in self.data
                # A plain number is an address only when something is known to stand there. Otherwise it stays a number and has to be equal.
                if v>0 and self.range[0]<=v<self.range[1] and (jump or known or re.search(r"\["+re.escape(m[0])+r"\]",text)):refs.append(("to",v));return "@"
                return m[0]
            out.append(_HEX.sub(one,text))
        ways=[(place.get(int(a,16)),place.get(int(b,16)) if int(b,16) in place else None,[(place.get(int(t,16),"out"),k) for t,k in to]) for a,b,to in f["blocks"]]
        return tuple(out),refs,ways

def _content(c):
    """What a piece of data that nobody writes holds, as far as it is known, or None."""
    if m:=re.fullmatch(r"PTR_(?!FUN_|DAT_|LAB_|PTR_|s_)(\w+)_[0-9a-f]{6,16}",c["name"]):return ("name",m[1])  # a place that the loader fills in
    if c["writable"] or c["name"].startswith("PTR_") or "*" in c["type"] or c["type"]=="pointer" or c["name"].startswith("switchdata"):return None  # places move; the ways through the code tell what a switch does
    if c["text"] is not None:return ("text",c["text"])
    # rest: how many bytes stand there up to the next piece of data that the program uses, and their digest. A table can be longer than anybody told.
    if c.get("rest") and not 0<c["size"]<=_BYTES:return ("rest",c["rest"])
    n=min(c["size"],_BYTES);return ("bytes",c["size"],c["bytes"][:2*n]) if n else None

def compared(run_a,run_b,details,*,authorized):
    """{"pairs": {b: (a, method, similarity)}, "state": {b: (state, why)}, "a", "b"}: functions by their number in each run."""
    if not authorized:raise ValueError("Explicit authorization required")
    (_,ra),(_,rb)=match.load(run_a),match.load(run_b);A,B=_Side(details[0],ra),_Side(details[1],rb);found={i:(j,m,s) for i,(j,m,_,s) in match.pairs(ra,rb).items() if A.outside(i) is None is B.outside(j)};back={j:i for i,(j,*_) in found.items()}
    if A.detail.program["processor"]!=B.detail.program["processor"] or A.detail.program["pointer_size"]!=B.detail.program["pointer_size"]:raise ValueError("The two programs are for different processors")
    # A function of another library is the same when it has the same name, wherever its entry stands.
    imported=lambda s:{i:n for i in range(len(s.rows)) if (n:=s.outside(i)) is not None};ia,ib=imported(A),imported(B)
    # Functions without a partner whose instructions exist once in each program.
    groups=[defaultdict(list),defaultdict(list)]
    for side,(s,used) in enumerate(((A,found),(B,back))):
        for i,c in s.code.items():
            if i not in used and s.outside(i) is None:groups[side][c[0]].append(i)
    for shape,x in groups[0].items():
        y=groups[1].get(shape,())
        if len(x)==1==len(y) and len(shape)>=4:found[x[0]]=(y[0],"code",1.0);back[y[0]]=x[0]
    # Data has no name that lasts. Which piece became which one is decided by the functions that use both in the same place.
    votes=defaultdict(Counter);alike={}
    for i,(j,*_) in found.items():
        p,q=A.code.get(i),B.code.get(j);alike[i]=bool(p and q and p[0]==q[0] and len(p[1])==len(q[1]))
        if alike[i]:
            for (k,x),(l,y) in zip(p[1],q[1]):
                if k==l=="to" and x not in A.at and y not in B.at:votes[x][y]+=1
    other=defaultdict(Counter)
    for x,c in votes.items():
        for y,n in c.items():other[y][x]+=n
    def data(x,y):
        c,d=A.data.get(x),B.data.get(y)
        if c and d:
            p,q=_content(c),_content(d)
            if p is not None and q is not None:return p==q
            if c["writable"]!=d["writable"]:return False
        return votes[x][y]==max(votes[x].values()) and other[y][x]==max(other[y].values()) and list(votes[x].values()).count(votes[x][y])==1==list(other[y].values()).count(other[y][x])
    def why(i,j):
        p,q=A.code.get(i),B.code.get(j)
        if not p or not q:return "the machine code of one side is not known"
        if not alike[i]:return "other instructions"
        if p[2]!=q[2]:return "other ways through the code"  # the cases of a switch, for example
        for (k,x),(l,y) in zip(p[1],q[1]):
            if k!=l or k=="here" and x!=y:return "other jumps"
            if k=="here":continue
            f,g=A.at.get(x),B.at.get(y)
            if (f is None)!=(g is None):return "leads to something else"
            if f is not None:
                if (ia[f]!=ib.get(g)) if f in ia else found.get(f,(None,))[0]!=g:return "calls or names another function"
            elif not data(x,y):return "uses other data"
        return None
    state={}
    for j,r in enumerate(rb):
        if r["offset"] is None or j in ib:continue
        if j not in back:state[j]=("new",None);continue
        w=why(back[j],j);state[j]=("changed",w) if w else ("same",None)
    return {"a":ra,"b":rb,"pairs":{j:(i,*found[i][1:]) for j,i in back.items()},"state":state,"removed":[i for i,r in enumerate(ra) if r["offset"] is not None and i not in found and i not in ia]}

_WORD=re.compile(r"\"(?:\\.|[^\"\\\n])*\"|\b[A-Za-z_]\w*")
def difference(a,b,partner,context=2):
    """The changed lines of the pseudo-C of a pair. Names and addresses that only moved are written alike: partner says which own function of a is which one of b."""
    def plain(text,names):return [_WORD.sub(lambda m:m[0] if m[0][0]=='"' else names.get(m[0]) or (re.sub(r"[0-9a-f]{6,16}","…",m[0]) if match._PLACE.fullmatch(m[0]) else m[0]),l.rstrip()) for l in text.splitlines() if l.strip()]
    old,new=plain(a["pseudo_c"],partner),plain(b["pseudo_c"],{});return "\n".join(l for l in list(unified_diff(old,new,"before","after",n=context,lineterm=""))[2:])

def report(run_a,run_b,details,*,authorized):
    """The comparison as rows for the index: the functions of the new run that are not the same, biggest difference first."""
    r=compared(run_a,run_b,details,authorized=authorized);a,b=r["a"],r["b"];A={x["address"]:x for x in match.rows(run_a)};B={x["address"]:x for x in match.rows(run_b)}
    names={a[i]["name"]:b[j]["name"] for j,(i,*_) in r["pairs"].items() if a[i]["offset"] is not None};rows=[];size=lambda x:len(x["pseudo_c"]);read=0;whole=0
    for j,(state,why) in r["state"].items():
        n=B[b[j]["address"]];whole+=size(n)
        if state=="same":continue
        row={"address":n["address"],"state":state};lines=n["pseudo_c"].count("\n")
        if state=="changed":
            i,method,like=r["pairs"][j];text=difference(A[a[i]["address"]],n,names);lines=sum(l[:1] in "+-" for l in text.splitlines());read+=min(len(text),size(n));row.update(was=a[i]["address"],why=why,found_by=method,similarity=like)
        else:read+=size(n)
        rows.append({**row,"lines":lines})
    rows.sort(key=lambda x:(-x["lines"],x["address"]));same=[[b[j]["address"],a[r["pairs"][j][0]]["address"]] for j,(s,_) in r["state"].items() if s=="same"]
    return {"schema_version":1,"counts":{**dict.fromkeys(STATES,0),**Counter(s for s,_ in r["state"].values()),"removed":len(r["removed"])},"characters":{"all":whole,"to_read":read},"rows":rows,"same":same,"removed":[a[i]["address"] for i in r["removed"]],"names":names}
