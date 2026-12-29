"""Recognize functions of known libraries inside a program without names.

A reference is made once from an analysis of a program that has the library and its names, for example your own build. It keeps signatures,
names, strings and calls, and no code. Recognition uses the comparison of match.py, but with a stricter rule: a program is said to contain a
library only when several of its functions agree and support each other. One similar function alone is reported and never named."""
from collections import Counter,defaultdict
from pathlib import Path
import json
import re
import zlib
from . import match
from .evidence import canonical,digest_bytes,is_link,read_bounded

FORMAT="reverseforge-library";MAX_FILE=32*1024*1024;MAX_PLAIN=128*1024*1024
_NAME=re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._+-]{0,79}")
# Chosen on cJSON and zlib inside a program of our own, against programs without them, where at most one function ever qualified; checked on LZ4.
FIRM=(0.9,30,20);FAIR=(0.6,10,8);FEWEST_FIRM=3;FEWEST_FAIR=4;LEAST=0.3

def make(run,output,*,name,version="",only=None,without=(),authorized):
    """Write a reference from a run with names. only: a pattern for the names that belong to the library. without: references whose functions are left out, such as the C library of a static program."""
    if not authorized:raise ValueError("Explicit authorization required")
    if not isinstance(name,str) or not _NAME.fullmatch(name) or version and not _NAME.fullmatch(version):raise ValueError("Use a simple name and version")
    try:pattern=re.compile(only) if only else None
    except re.error as e:raise ValueError("Invalid pattern: "+str(e)) from None
    if only and len(only)>200000:raise ValueError("Pattern too long")
    output=Path(output)
    if output.exists() or is_link(output):raise ValueError("Choose a fresh output file")
    meta,rows=match.load(run);foreign={f["name"] for r in without for f in read(r)["functions"]};inside=lambda f:f["offset"] is not None and f["named"] and not re.match(r"_*(?:start|init|fini|entry)$|(?:de)?register_tm_clones$|__do_global_dtors_aux$|frame_dummy$|main$",f["name"])
    keep=[i for i,f in enumerate(rows) if inside(f) and f["name"] not in foreign and (pattern is None or pattern.search(f["name"]))];place={i:n for n,i in enumerate(keep)}
    if not any(rows[i]["v"] for i in keep):raise ValueError("This run has no function with a name and a signature to learn from")
    # Imported functions stay as names: a call to them is evidence that needs no signature.
    out=[{"name":rows[i]["name"],"v":[[h,t,w] for h,(t,w) in sorted((rows[i]["v"] or {}).items())],"strings":sorted(rows[i]["strings"])[:50],"calls":[place[c] if c in place else rows[c]["name"] if rows[c]["offset"] is None else None for c in rows[i]["calls"][:2000]],"points":[place[c] for c in rows[i]["points"] if c in place]} for i in keep]
    d={"schema_version":1,"format":FORMAT,"name":name,"version":version,"made_from":(meta.get("input") or {}).get("sha256"),"architecture":str((meta.get("input") or {}).get("architecture"))[:200],"functions":out};body=zlib.compress(canonical(d),9)
    if len(body)>MAX_FILE:raise ValueError("The reference is larger than the limit")
    with output.open("xb") as f:f.write(body)
    return {"status":"written","name":name,"version":version,"functions":len(out),"with_signature":sum(bool(f["v"]) for f in out),"bytes":len(body),"file":str(output),"left_out":sum(inside(f) for f in rows)-len(out)}

def read(path):
    if is_link(path):raise ValueError("Symlinks are not allowed here")
    raw=read_bounded(Path(path),MAX_FILE);z=zlib.decompressobj()
    try:plain=z.decompress(raw,MAX_PLAIN);d=json.loads(plain)
    except (zlib.error,ValueError):raise ValueError("Not a library reference") from None
    if z.unconsumed_tail or not isinstance(d,dict) or d.get("format")!=FORMAT or d.get("schema_version")!=1 or not isinstance(d.get("name"),str) or not _NAME.fullmatch(d["name"]) or not isinstance(d.get("version"),str) or not isinstance(d.get("functions"),list) or not 1<=len(d["functions"])<=match.MAX_FUNCTIONS:raise ValueError("Not a library reference")
    n=len(d["functions"])
    for f in d["functions"]:
        if not isinstance(f,dict) or set(f)!={"name","v","strings","calls","points"} or not isinstance(f["name"],str) or not 0<len(f["name"])<=2000 or not all(isinstance(s,str) for s in f["strings"]) or not all(c is None or isinstance(c,str) or type(c) is int and 0<=c<n for c in f["calls"]) or not all(type(c) is int and 0<=c<n for c in f["points"]):raise ValueError("Damaged library reference")
        if len(f["v"])>match.MAX_ENTRIES or any(not isinstance(x,list) or len(x)!=3 or type(x[0]) is not int or type(x[1]) is not int or not isinstance(x[2],(int,float)) or not 0<=x[2]<1e6 for x in f["v"]):raise ValueError("Damaged library reference")
    d["sha256"]=digest_bytes(raw);return d
def _side(d):
    """A reference in the form that match.pairs reads. Names that the program imports are one function each at the end."""
    out=[{"name":f["name"],"address":str(i),"offset":i,"named":False,"v":{h:(t,float(w)) for h,t,w in f["v"]} or None,"strings":set(f["strings"]),"calls":[],"points":f["points"],"code":""} for i,f in enumerate(d["functions"])];outside={}
    for f,g in zip(d["functions"],out):
        for c in f["calls"]:
            if isinstance(c,str):
                if c not in outside:outside[c]=len(out)+len(outside)
                c=outside[c]
            if c is not None:g["calls"].append(c)
    return out+[{"name":n,"address":"EXTERNAL:"+n,"offset":None,"named":True,"v":None,"strings":set(),"calls":[],"points":[],"code":""} for n in outside]

def recognize(run,references,*,authorized):
    """Which of these libraries the program contains, and which function is which. A finding of analysis, never a proof."""
    if not authorized:raise ValueError("Explicit authorization required")
    if not 1<=len(references)<=100:raise ValueError("Use 1 to 100 references")
    meta,b=match.load(run);claims=defaultdict(list);told=[]
    if not any(f["v"] for f in b):raise ValueError("This run has no signatures; decompile the program again")
    size=lambda f:sum(t for t,_ in f["v"].values()) if f["v"] else 0
    for path in references:
        d=read(path);a=_side(d);found={i:m for i,m in match.pairs(a,b).items() if a[i]["offset"] is not None and b[m[0]]["offset"] is not None};back={m[0]:i for i,m in found.items()};good={}
        for i,(j,how,score,like) in found.items():
            v=match.similarity(a[i]["v"],b[j]["v"]);same=len(a[i]["strings"]&b[j]["strings"])
            # Neighbors that are matched too, and in both programs call each other.
            links=sum(1 for c in set(a[i]["calls"]+a[i]["points"]) if c in found and found[c][0] in b[j]["calls"]+b[j]["points"])
            good[i]=[v[0],v[1],same,links,min(size(a[i]),size(b[j]))]
        for i,(j,*_) in found.items():
            for c in set(a[i]["calls"]+a[i]["points"]):
                if c in found and found[c][0] in b[j]["calls"]+b[j]["points"]:good[c][3]+=1
        # A function counts as firm when it is big enough, nearly the same, and something else than its own shape speaks for it.
        firm,fair=({i for i,(like,sure,same,links,n) in good.items() if like>=least[0] and sure>=least[1] and n>=least[2] and (same or links)} for least in (FIRM,FAIR))
        linked=len(_largest(fair,a,found,b));present=linked>=FEWEST_FAIR or len(_largest(firm,a,found,b))>=FEWEST_FIRM
        kept={i for i,(like,sure,same,links,n) in good.items() if i in firm or like>=LEAST and (same or links) or same and links>1} if present else set()
        label=(d["name"]+" "+d["version"]).strip();told.append({"library":label,"sha256":d["sha256"],"present":present,"functions_in_reference":len(d["functions"]),"recognized":len(kept),"firm":len(firm),"connected":linked,"alone":[] if present else [{"address":b[found[i][0]]["address"],"looks_like":a[i]["name"],"similarity":round(good[i][0],4)} for i in sorted(fair)[:10]]})
        for i in kept:j,how,score,_=found[i];claims[j].append((good[i][0],good[i][1],label,a[i]["name"],how,i in firm,d["sha256"]))
    rows=[]
    for j,c in sorted(claims.items()):
        c.sort(key=lambda x:(-x[0],-x[1],x[2]));like,sure,label,name,how,firm,sha=c[0];others=sorted({x[3] for x in c[1:] if x[3]!=name})
        rows.append({"address":b[j]["address"],"name_now":b[j]["name"],"library":label,"reference":sha,"name":name,"method":how,"similarity":round(like,4),"score":round(sure,2),"firm":firm,**({"ambiguous":others[:5]} if others else {})})
    return {"schema_version":1,"status":"compared","certainty":"inferred","program":(meta.get("input") or {}).get("sha256"),"functions_sha256":meta["functions_sha256"],"functions_in_program":sum(f["offset"] is not None for f in b),"libraries":told,"recognized":len(rows),"ambiguous":sum("ambiguous" in r for r in rows),"by_library":dict(Counter(r["library"] for r in rows)),"functions":rows,
        "limitations":"The version of a reference is the version it was made from, not a proof that the program has this one. Small functions of a library that nothing supports are not told."}
def _largest(firm,a,found,b):
    """The biggest group of firm functions that hang together through calls of both programs."""
    near=defaultdict(set);firm=set(firm)
    for i in found:
        j=found[i][0]
        for c in set(a[i]["calls"]+a[i]["points"]):
            if c in found and found[c][0] in b[j]["calls"]+b[j]["points"]:near[i].add(c);near[c].add(i)
    best=set();seen=set()
    for i in firm:
        if i in seen:continue
        group={i};todo=[i]
        while todo:
            for c in near[todo.pop()]:
                if c not in group:group.add(c);todo.append(c)
        seen|=group
        if len(group&firm)>len(best):best=group&firm
    return best

def name(run,references,output,*,authorized):
    """A copy of the run in which recognized functions have their names. Ambiguous ones keep their own."""
    r=recognize(run,references,authorized=authorized)
    found=[(x["address"],x["name"],{"library":x["library"],"reference":x["reference"],"method":x["method"],"score":x["score"],"similarity":x["similarity"]}) for x in r["functions"] if "ambiguous" not in x]
    return {k:v for k,v in r.items() if k!="functions"}|match.rename(run,output,found,r["functions_sha256"],{"libraries":[x["library"] for x in r["libraries"] if x["present"]]},"Some names come from libraries that were recognized by similarity and can be wrong.",{"libraries.json":r})
