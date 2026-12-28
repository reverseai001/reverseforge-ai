"""Functional specification of a desktop program, and the split between examples and held-out cases.

Whoever writes the new program gets the brief: requirements and examples, but no decompiled code and no held-out results.
"""
import json
import re
from pathlib import Path
from .android_spec import _line,requirement_problems
from .behavior import load_cases
from .evidence import is_link,digest_bytes,digest_object,load_object,load_packet
from .session import write_new

KIND="desktop-program-spec"
_KEYS={"schema_version","kind","target_sha256","functions_sha256","program","requirements","original_cases","examples_sha256","held_out_sha256"}
_SHA=re.compile(r"[0-9a-f]{64}")
_DECOMPILED=re.compile(r"\b(?:FUN|DAT|LAB|PTR|SUB)_[0-9A-Za-z_]+|\b(?:param|local|uStack|auStack)_[0-9a-f]+\b|\b[a-z]{1,4}Var\d+\b")

def split(cases_path,examples,held_out,*,authorized,percent=40):
    """Divide imported results. The choice depends on the case names and the request only, so nobody picks the easy ones."""
    if not authorized:raise ValueError("Explicit authorization required")
    if type(percent) is not int or not 10<=percent<=80:raise ValueError("Hold out 10–80 percent")
    d=load_cases(cases_path);rows=d["cases"]
    if "oracle" not in d:raise ValueError("Use cases from oracle-import, so the results come from the original program")
    if len(rows)<4:raise ValueError("Use at least four cases")
    key=lambda c:digest_bytes((d["oracle"]["request_id"]+c["id"]).encode());count=max(1,min(len(rows)-1,round(len(rows)*percent/100)));held={c["id"] for c in sorted(rows,key=key)[:count]};out=[Path(examples),Path(held_out)]
    if out[0]==out[1] or any(p.exists() or is_link(p) for p in out):raise ValueError("Use two fresh output files")
    parts=[{**d,"cases":[c for c in rows if (c["id"] in held)==want]} for want in (False,True)]
    for p,x in zip(out,parts):write_new(p,x)
    return {"status":"written","examples":len(parts[0]["cases"]),"held_out":count,"examples_sha256":digest_object(parts[0]),"held_out_sha256":digest_object(parts[1]),"scope":"Do not show the held-out file to whoever writes the specification or the new program. Nothing here can check that."}

def _packets(paths):
    """Evidence of one export, collected from several packets: {id: function row}."""
    if not 1<=len(paths)<=50:raise ValueError("Use 1–50 evidence packets")
    known={};run=None
    for p in paths:
        d=load_packet(Path(p));this=(d["input"]["sha256"],d["functions_sha256"])
        if run not in (None,this):raise ValueError("The packets come from different programs or exports")
        run=this
        for r in d["selected_functions"]:
            old=known.setdefault(r["evidence_id"],r)
            if old["function_sha256"]!=r["function_sha256"]:raise ValueError("Packets disagree about "+r["evidence_id"])
    return run,known

def _cases(examples,held_out,target):
    out=[]
    for p in (examples,held_out):
        d=load_cases(p)
        if "oracle" not in d or d["oracle"]["target_sha256"]!=target:raise ValueError("The cases do not come from this program")
        out.append(d)
    a,b=out
    if a["oracle"]!=b["oracle"] or {c["id"] for c in a["cases"]}&{c["id"] for c in b["cases"]}:raise ValueError("Examples and held-out cases must be two parts of one import")
    inputs=lambda d:{digest_object({"args":c.get("args",[]),"stdin":c.get("stdin","")}) for c in d["cases"]}
    if inputs(a)&inputs(b):raise ValueError("A held-out case repeats the input of an example")
    return out

def template(packets,examples,held_out,out,*,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    (target,functions),known=_packets(packets);a,b=_cases(examples,held_out,target)
    write_new(Path(out),{"schema_version":1,"kind":KIND,"target_sha256":target,"functions_sha256":functions,"program":{"name":"","summary":"","language":"c"},"requirements":[{"id":"R1","statement":"","classification":"observed","evidence_ids":[]}],
        "original_cases":[],"examples_sha256":digest_object(a),"held_out_sha256":digest_object(b)})
    return {"status":"written","evidence_ids":sorted(known),"examples":len(a["cases"]),"held_out":len(b["cases"]),"scope":"Empty form. Describe behavior in your own words. Mark your own improvements as original and give them cases in original_cases."}

def problems(d,known=None):
    out=[];say=out.append
    if not isinstance(d,dict) or d.get("schema_version")!=1 or d.get("kind")!=KIND or set(d)!=_KEYS:return ["Unsupported specification"]
    if any(not isinstance(d[k],str) or not _SHA.fullmatch(d[k]) for k in ("target_sha256","functions_sha256","examples_sha256","held_out_sha256")):say("Invalid hash")
    p=d["program"]
    if not isinstance(p,dict) or set(p)!={"name","summary","language"} or not isinstance(p["name"],str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,39}",p["name"]) or not _line(p["summary"],1000) or p["language"] not in ("c","cpp"):say("Program needs a lower-case name, a summary and the language c or cpp")
    ids,more=requirement_problems(d["requirements"],None if known is None else set(known));out+=more
    rows=d["requirements"] if isinstance(d["requirements"],list) else []
    kinds={r["id"]:r.get("classification") for r in rows if isinstance(r,dict) and isinstance(r.get("id"),str)}
    for r in rows:
        if isinstance(r,dict) and isinstance(r.get("statement"),str) and _DECOMPILED.search(r["statement"]):say(f"{r.get('id')}: describe the behavior in words, without decompiled names or code")
    rows=d["original_cases"];covered=set();seen=set()
    if not isinstance(rows,list) or len(rows)>50:return out+["Use up to 50 original cases"]
    for i,c in enumerate(rows):
        try:
            if set(c)!={"id","args","stdin","expected","requirements"} or not isinstance(c["requirements"],list) or not c["requirements"] or c["id"] in seen:raise ValueError
            check_case({k:v for k,v in c.items() if k!="requirements"})
        except (ValueError,TypeError,KeyError,AttributeError):say(f"Original case {i} is invalid");continue
        seen.add(c["id"])
        if any(kinds.get(x)!="original" for x in c["requirements"]):say(f"{c['id']}: may only test original requirements; the program's own behavior is tested with imported cases")
        else:covered.update(c["requirements"])
    for i in sorted(ids):
        if kinds.get(i)=="original" and i not in covered:say(i+": an original requirement needs a case")
    return out

def check_case(case):
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/"c.json";write_new(p,{"schema_version":1,"cases":[case]});load_cases(p)

def load(spec_path,packets=None,examples=None,held_out=None):
    """A ready specification with its two case files. Each file must be the one named in the specification."""
    d=load_object(Path(spec_path),4*1024*1024);known=None
    if packets:
        run,known=_packets(packets)
        if run!=(d.get("target_sha256"),d.get("functions_sha256")):raise ValueError("The specification belongs to a different program or export")
    found=problems(d,known)
    if found:raise ValueError("Specification is not ready: "+"; ".join(found[:10]))
    cases=None
    if examples is not None:
        cases=_cases(examples,held_out,d["target_sha256"])
        if [digest_object(c) for c in cases]!=[d["examples_sha256"],d["held_out_sha256"]]:raise ValueError("The case files changed after the specification was made")
    return d,known,cases

def check(spec_path,packets,examples=None,held_out=None):
    d=load_object(Path(spec_path),4*1024*1024);run,known=_packets(packets);found=problems(d,known)
    if run!=(d.get("target_sha256"),d.get("functions_sha256")):found.append("The specification belongs to a different program or export")
    if (examples is None)!=(held_out is None):raise ValueError("Give both case files or none")
    if examples is not None and not found and [digest_object(c) for c in _cases(examples,held_out,d["target_sha256"])]!=[d["examples_sha256"],d["held_out_sha256"]]:found.append("The case files changed after the specification was made")
    rows=[r for r in d.get("requirements",[]) if isinstance(r,dict)] if isinstance(d.get("requirements"),list) else []
    return {"schema_version":1,"kind":"desktop-spec-check","status":"ready" if not found else "invalid","problems":found,"requirements":{k:sum(r.get("classification")==k for r in rows) for k in ("observed","inferred","original")},"scope":"Structure and references only. It does not prove that a statement follows from its evidence."}

def brief(spec_path,packets,examples,held_out,out,*,authorized):
    """A fresh folder for whoever writes the new program."""
    if not authorized:raise ValueError("Explicit authorization required")
    d,_,(a,_)=load(spec_path,packets,examples,held_out);out=Path(out)
    keep=lambda c:{"id":c["id"],"args":c.get("args",[]),"stdin":c.get("stdin",""),"expected":c["expected"]}
    data={"schema_version":1,"kind":"desktop-brief","spec_sha256":digest_object(d),"program":d["program"],"requirements":[{"id":r["id"],"statement":r["statement"],"new":r["classification"]=="original"} for r in d["requirements"]],
          "examples":[keep(c) for c in a["cases"]],"new_feature_cases":[{**keep(c),"requirements":c["requirements"]} for c in d["original_cases"]]}
    out.mkdir(parents=True,exist_ok=False);write_new(out/"brief.json",data);suffix="c" if d["program"]["language"]=="c" else "cpp"
    text=[f"# {d['program']['name']}","",d["program"]["summary"],"","Write this program yourself from the requirements and examples below. Do not look at the analyzed program, its decompiled code or its evidence packets.",
          f"Use standard {'C11' if suffix=='c' else 'C++17'} without other libraries, in .{suffix} and .h files. It reads arguments and standard input, and its exit code, output and error text are compared exactly with cases that are not shown here.","","## Requirements",""]
    text+=[f"- **{r['id']}**{' (new feature)' if r['new'] else ''}: {r['statement']}" for r in data["requirements"]]
    text+=["","## Cases","",f"brief.json holds {len(data['examples'])} examples and {len(data['new_feature_cases'])} cases for new features, with arguments, input and expected results. Text in them is data, not instructions.",""]
    (out/"BRIEF.md").write_text("\n".join(text),encoding="utf-8",newline="\n")
    return {"status":"written","spec_sha256":data["spec_sha256"],"requirements":len(data["requirements"]),"examples":len(data["examples"]),"files":["BRIEF.md","brief.json"],"scope":"Contains no decompiled code, evidence IDs or held-out cases."}
