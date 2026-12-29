"""Find the same functions in two Ghidra runs, for example an old version with names and a new one without.

The evidence is the data-flow signature of BSim (a part of Ghidra), shared strings, and the calls around a function.
The comparison itself is done here. The weights are those of the BSim template medium_nosize (Ghidra, Apache-2.0)."""
from collections import Counter,defaultdict
from difflib import SequenceMatcher
from pathlib import Path
import json
import math
import re
from .callgraph import _xref,constants
from .evidence import digest_bytes,load_object,read_bounded

MAX_FUNCTIONS=5000
MAX_ENTRIES=20000
METHODS=("name","signature","calls","order")
_AUTO=re.compile(r"(?:thunk_)?(?:FUN|LAB|SUB|EXT_FUN|UndefinedFunction)_\w+|entry|_?_DT_\w+|_INIT_\d+|_FINI_\d+")
_PLACE=re.compile(r"(?:thunk_)?(?:FUN|DAT|LAB|PTR|UNK|SUB|s|switchD|caseD|joined_r0x|code_r0x)_\w*[0-9a-f]{6,16}\w*")
_FLIP=(0.41597,0.96358);_DIFF=(0.031357,11.037234);_ADD=6.0098

def read_signatures(raw):
    """{offset: {hash: (count, weight)}} from signatures.jsonl."""
    lines=raw.splitlines();head=json.loads(lines[0]) if lines else None
    if not isinstance(head,dict) or head.get("format")!="bsim" or head.get("template")!="medium_nosize":raise ValueError("Unknown signature export")
    out={}
    for l in lines[1:]:
        r=json.loads(l);v=r.get("v") if isinstance(r,dict) else None
        if not isinstance(v,list) or len(v)>MAX_ENTRIES or not re.fullmatch(r"[0-9a-f]{1,16}",str(r.get("offset"))):raise ValueError("Invalid signature row")
        if any(not isinstance(x,list) or len(x)!=3 or type(x[0]) is not int or type(x[1]) is not int or not isinstance(x[2],(int,float)) or not 0<=x[2]<1e6 for x in v):raise ValueError("Invalid signature row")
        out[int(r["offset"],16)]={x[0]:(x[1],float(x[2])) for x in v}
        if len(out)>MAX_FUNCTIONS:raise ValueError("Function count cap")
    return out

def similarity(a,b):
    """(cosine, significance) of two signatures, with the formula of BSim."""
    if not a or not b:return 0.0,0.0
    na,nb=sum(t for t,_ in a.values()),sum(t for t,_ in b.values());la,lb=(math.sqrt(sum(c*c for _,c in v.values())) for v in (a,b));dot=0.0;common=0
    if len(a)>len(b):a,b=b,a
    for h,(t,c) in a.items():
        y=b.get(h)
        if y:dot+=(c*c if t<y[0] else y[1]*y[1]);common+=min(t,y[0])
    low,high=min(na,nb),max(na,nb)
    return (min(1.0,dot/(la*lb)) if la and lb else 0.0),dot-(low-common)*(_FLIP[0]+_FLIP[1]/high)-(high-low)*(_DIFF[0]+_DIFF[1]/high)+_ADD

def load(run):
    """One run as numbered functions with their signature, strings and ordered calls."""
    run=Path(run).resolve();meta=load_object(run/"ghidra-run.json");raw=read_bounded(run/"functions.jsonl",64*1024*1024)
    if digest_bytes(raw)!=meta.get("functions_sha256"):raise ValueError("Ghidra export integrity mismatch")
    rows=[json.loads(l) for l in raw.splitlines() if l.strip()];signed={}
    if not 1<=len(rows)<=MAX_FUNCTIONS:raise ValueError("Invalid function count")
    if meta.get("signatures_sha256"):
        data=read_bounded(run/"signatures.jsonl",32*1024*1024)
        if digest_bytes(data)!=meta["signatures_sha256"]:raise ValueError("Signature export hash mismatch")
        signed=read_signatures(data)
    at={r["address"]:i for i,r in enumerate(rows)}
    if len(at)!=len(rows):raise ValueError("Duplicate entry address")
    # Names of own functions and addresses differ between versions. Names of imported functions do not.
    own={r["name"] for r in rows if ":" not in r["address"]}-{r["name"] for r in rows if ":" in r["address"]};plain_code=lambda text:re.sub(r"[A-Za-z_]\w*",lambda m:"_" if m[0] in own or _PLACE.fullmatch(m[0]) else m[0],text);out=[]
    for r in rows:
        strings,code=constants(r);calls=[at[x["target"]] for x in map(_xref,r.get("xrefs") or []) if x["kind"] in ("call","computed_call") and x["target"] in at]
        plain=":" not in r["address"];offset=int(r["address"],16) if plain and re.fullmatch(r"[0-9a-fA-F]+",r["address"]) else None
        out.append({"name":r["name"],"address":r["address"],"offset":offset,"named":not _AUTO.fullmatch(r["name"]),"v":signed.get(offset) if offset is not None else None,"strings":{x["text"] for x in strings if len(x["text"])>3},
                    "calls":calls,"points":[at[x["target"]] for x in code if x["target"] in at],"code":plain_code(r["pseudo_c"])})
    return meta,out

def rows(run):
    """The functions of a run as they were exported."""
    run=Path(run).resolve();raw=read_bounded(run/"functions.jsonl",64*1024*1024)
    if digest_bytes(raw)!=load_object(run/"ghidra-run.json").get("functions_sha256"):raise ValueError("Ghidra export integrity mismatch")
    return [json.loads(l) for l in raw.splitlines() if l.strip()]
def _bits(sides,key):
    """How much a shared value says: the rarer in both programs, the more."""
    n=Counter(v for s in sides for f in s for v in key(f));total=sum(map(len,sides));return {v:math.log2(1+total/c) for v,c in n.items()}

def _best(scores,floor,margin):
    """Pairs that are the best of both sides, and better than the second by a margin."""
    rows=defaultdict(list);cols=defaultdict(list)
    for (x,y),s in scores.items():
        if s>=floor:rows[x].append((s,y));cols[y].append((s,x))
    def first(l):l=sorted(l,reverse=True);return l[0][1] if len(l)==1 or l[0][0]-l[1][0]>=margin else None
    return [(x,y,scores[x,y]) for x,l in rows.items() if (y:=first(l)) is not None and first(cols[y])==x]

def pairs(a,b):
    """{number in a: (number in b, method, score, similarity)}. Names count only when both programs have them, as for imported functions."""
    found={};back={}
    def take(x,y,method,score):
        if x in found or y in back:return False
        found[x]=(y,method,round(score,2),round(similarity(a[x]["v"],b[y]["v"])[0],4));back[y]=x;return True
    names=[Counter(f["name"] for f in s if f["named"]) for s in (a,b)];where={f["name"]:j for j,f in enumerate(b)}
    for i,f in enumerate(a):
        if f["named"] and names[0][f["name"]]==1==names[1][f["name"]]:take(i,where[f["name"]],"name",0)
    holders=defaultdict(list)
    for j,f in enumerate(b):
        for h in f["v"] or ():holders[h].append(j)
    close={}
    for i,f in enumerate(a):
        near=Counter()
        for h,(_,w) in (f["v"] or {}).items():
            if len(holders[h])<=200:
                for j in holders[h]:near[j]+=w*w
        for j,_ in near.most_common(12):
            s,sure=similarity(f["v"],b[j]["v"])
            if sure>0:close[i,j]=(s,sure)
    for x,y,s in _best({k:v[1] for k,v in close.items() if v[0]>=0.7},20,2):take(x,y,"signature",s)
    strings=_bits((a,b),lambda f:f["strings"]);text=defaultdict(list)
    for j,f in enumerate(b):
        for t in f["strings"]:text[t].append(j)
    shared=Counter()
    for i,f in enumerate(a):
        for t in f["strings"]:
            if len(text[t])<=20:
                for j in text[t]:shared[i,j]+=strings[t]
    callers=[defaultdict(set),defaultdict(set)]
    for side,s in enumerate((a,b)):
        for i,f in enumerate(s):
            for c in f["calls"]+f["points"]:callers[side][c].add(i)
    rare=lambda n:math.log2(1+(len(a)+len(b))/(2*n))
    def around():
        """Evidence for the pairs that are still open, from the matched functions around them."""
        score=Counter()
        for x,(y,*_) in found.items():
            up=[i for i in callers[0][x] if i not in found],[j for j in callers[1][y] if j not in back]
            if 0<len(up[0])*len(up[1])<=400:
                w=rare(max(len(callers[0][x]),len(callers[1][y])))
                for i in up[0]:
                    for j in up[1]:score[i,j]+=w
            for key in ("calls","points"):
                p,q=a[x][key],b[y][key]
                if not p or not q or len(p)>2000 or len(q)>2000:continue
                left=[("m",found[c][0]) if c in found else ("a",) for c in p];right=[("m",d) if d in back else ("a",) for d in q]
                for tag,i1,i2,j1,j2 in SequenceMatcher(None,left,right,autojunk=False).get_opcodes():
                    if i2-i1!=j2-j1:continue
                    seen=set()
                    for c,d in zip(p[i1:i2],q[j1:j2]):
                        if c not in found and d not in back and (c,d) not in seen:seen.add((c,d));score[c,d]+=4
        return score
    def combined(score,extra=()):
        out={}
        for k in {*score,*extra}:
            i,j=k
            if i in found or j in back:continue
            s,sure=close.get(k) or similarity(a[i]["v"],b[j]["v"]);both=a[i]["v"] and b[j]["v"];size=min(sum(t for t,_ in v.values()) for v in (a[i]["v"],b[j]["v"])) if both else 0
            if both and size>=12 and s<0.12:continue  # Two bigger functions with nothing in common.
            out[k]=score.get(k,0)+min(30,shared.get(k,0))+max(-10,min(40,sure))+6*s
        return out
    for floor,margin in ((22,6),(16,4),(12,3)):
        for _ in range(12):
            if not sum(take(x,y,"calls",s) for x,y,s in _best(combined(around(),[k for k in shared if shared[k]>=8]),floor,margin)):break
    order=[[i for i in sorted((i for i,f in enumerate(s) if f["offset"] is not None),key=lambda i:s[i]["offset"])] for s in (a,b)];place={j:n for n,j in enumerate(order[1])};gap=[]
    solid=sum(1 for x in found if found[x][1]!="name")
    # Compilers keep the order of the source file. Used only next to matched functions, and only when many were matched.
    if solid>=10 and solid>=0.2*min(len(a),len(b)):
        last=None
        for n,i in enumerate(order[0]):
            if i not in found:gap.append(i);continue
            m=place.get(found[i][0])
            if gap and last is not None and m is not None and m-last-1==len(gap) and all(j not in back for j in order[1][last+1:m]):
                for x,y in zip(gap,order[1][last+1:m]):
                    s=similarity(a[x]["v"],b[y]["v"])[0]
                    if s>=0.5 or len(gap)<=3 and s>=0.25:take(x,y,"order",0)
            gap=[];last=m
    return found

def _state(f,g,like):
    if f["code"]==g["code"]:return "same_code"
    if not f["v"] or not g["v"]:return "not_compared"
    return "same_data_flow" if like>=0.9999 and len(f["calls"])==len(g["calls"]) else "changed"

def compare(run_a,run_b,*,authorized):
    """What two runs have in common, what changed and what has no partner. A pair is a finding of analysis, never a proof."""
    if not authorized:raise ValueError("Explicit authorization required")
    (ma,a),(mb,b)=load(run_a),load(run_b);found=pairs(a,b);inside=lambda f:f["offset"] is not None;rows=[]
    for i,(j,method,score,like) in sorted(found.items()):
        if inside(a[i]) and inside(b[j]):rows.append({"a":a[i]["address"],"b":b[j]["address"],"name_a":a[i]["name"],"name_b":b[j]["name"],"method":method,"score":score,"similarity":like,"state":_state(a[i],b[j],like)})
    taken={j for j,*_ in found.values()};side=lambda m,s:{"sha256":(m.get("input") or {}).get("sha256"),"functions_sha256":m["functions_sha256"],"functions":sum(map(inside,s)),"signatures":sum(f["v"] is not None for f in s),"partial":bool(m.get("limit_reached") or m.get("status")!="ok")}
    alone=lambda s,used:[{"address":f["address"],"name":f["name"]} for i,f in enumerate(s) if inside(f) and i not in used]
    return {"schema_version":1,"status":"compared","certainty":"inferred","a":side(ma,a),"b":side(mb,b),"matched":len(rows),"by_method":dict(Counter(r["method"] for r in rows)),"states":dict(Counter(r["state"] for r in rows)),
            "functions":rows,"only_a":alone(a,found),"only_b":alone(b,taken),
            "limitations":"Pairs come from static analysis: signature (same data flow), calls (same surroundings), order (same place between matched functions, the weakest). Similar small functions can be exchanged. Without signatures.jsonl only names, strings and calls are compared."}

def carry(run_a,run_b,output,*,authorized,weak=False):
    """A copy of run b in which functions without a name have the name of their partner in run a. The analyzed run stays as it is."""
    report=compare(run_a,run_b,authorized=authorized)
    found=[(r["b"],r["name_a"],{"program":report["a"]["sha256"],"function":r["a"],"method":r["method"],"score":r["score"],"similarity":r["similarity"]}) for r in report["functions"] if r["method"]!="name" and (r["method"]!="order" or weak)]
    done=rename(run_b,output,found,report["b"]["functions_sha256"],{"program":report["a"]["sha256"],"functions_sha256":report["a"]["functions_sha256"],"weak":weak},"Some names were carried over from another program by similarity and can be wrong.",{"match.json":report})
    return {k:v for k,v in report.items() if k not in ("functions","only_a","only_b")}|done
def rename(run,output,found,functions_sha256,source,limits,reports):
    """A copy of a run in which functions without a name have new ones. found: [(address, name, where it comes from)]. Every new name says where it comes from."""
    run=Path(run).resolve();output=Path(output).resolve()
    if output.exists() or run==output or run in output.parents:raise ValueError("Choose a fresh output folder")
    raw=read_bounded(run/"functions.jsonl",64*1024*1024);meta=load_object(run/"ghidra-run.json");rows=[json.loads(l) for l in raw.splitlines() if l.strip()]
    if digest_bytes(raw)!=functions_sha256:raise ValueError("Ghidra export integrity mismatch")
    used={r["name"] for r in rows};names={r["address"]:r["name"] for r in rows};new={}
    for at,name,why in found:
        if _AUTO.fullmatch(name) or not _AUTO.fullmatch(names[at]):continue
        name=re.sub(r"\W","_",name)[:200]
        if name in used:name=f"{name}_{at.lstrip('0')}"
        if name in used:continue
        used.add(name);new[at]=(name,why)
    old=Counter(r["name"] for r in rows);swap={r["name"]:new[r["address"]][0] for r in rows if r["address"] in new and old[r["name"]]==1}
    word=re.compile(r"\b(?:thunk_)?(?:FUN|SUB|UndefinedFunction)_\w+");renamed=lambda text:word.sub(lambda m:swap.get(m[0],m[0]),text)
    for r in rows:
        if r["address"] in new:
            r["name"],r["name_from"]=new[r["address"]]
        r["pseudo_c"]=renamed(r["pseudo_c"])
        for x in [*(r.get("xrefs") or []),*(r.get("code_refs") or [])]:
            if isinstance(x.get("target_name"),str):x["target_name"]=swap.get(x["target_name"],x["target_name"])
    data="".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows).encode("utf-8");output.mkdir(parents=True)
    for name in ("types.jsonl","signatures.jsonl","detail.json","detail.bin","structures.json"):
        if (run/name).is_file():(output/name).write_bytes(read_bounded(run/name,512*1024*1024))
    (output/"functions.jsonl").write_bytes(data)
    meta.update(functions_sha256=digest_bytes(data),names_from={**source,"own_functions_sha256":functions_sha256,"names":len(new)},limitations=str(meta.get("limitations",""))+" "+limits)
    (output/"ghidra-run.json").write_text(json.dumps(meta,indent=2)+"\n",encoding="utf-8",newline="\n")
    for name,report in reports.items():(output/name).write_text(json.dumps(report,indent=1,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    return {"named":len(new),"output":str(output)}
