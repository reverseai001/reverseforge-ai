"""Build bounded cross-reference graphs from verified Ghidra export bytes."""
from pathlib import Path
import json
from collections import Counter
from .evidence import MAX_FUNCTIONS,MAX_RUN,load_object, read_bounded, digest_bytes

MAX_REFERENCES=1024  # Per function. RFExport.java has the same number.
def _str(value,cap=256,empty=False):
    if not isinstance(value,str) or len(value)>cap or (not empty and not value):raise ValueError("Invalid reference string")
    return value

def _xref(ref):
    if not isinstance(ref,dict):raise ValueError("Malformed xref")
    kind=ref.get("kind")
    if kind not in ("call","computed_call","data","unresolved_call"):raise ValueError("Invalid reference kind")
    site=_str(ref.get("site"),128)
    target=ref.get("target")
    if kind=="unresolved_call":
        if target is not None:raise ValueError("Unresolved reference cannot name a target")
    else:_str(target,128)
    return {"kind":kind,"site":site,"target":target,"target_name":_str(ref.get("target_name",""),256,empty=True)}

def constants(row):
    """Strings and function addresses that a function reaches through data. Exports made before v2.6 have none."""
    out=[]
    for key,field,cap in (("strings","text",32),("code_refs","target",256)):
        rows=row.get(key,[])
        if not isinstance(rows,list) or len(rows)>cap or any(not isinstance(x,dict) or x.get("how") not in ("direct","table") for x in rows):raise ValueError("Invalid constant export")
        out.append([{field:_str(x.get(field),200),"how":x["how"],**({"target_name":_str(x.get("target_name",""),256,empty=True)} if key=="code_refs" else {})} for x in rows])
    return out

def graph(run,output,*,authorized):
    if not authorized:raise ValueError("Explicit permission required")
    run=Path(run).resolve();output=Path(output).resolve()
    if output.exists() or output in run.parents or output==run:raise ValueError("Choose a fresh graph output")
    meta=load_object(run/"ghidra-run.json")
    raw=read_bounded(run/"functions.jsonl",MAX_RUN)
    if digest_bytes(raw)!=meta.get("functions_sha256"):raise ValueError("Ghidra export integrity mismatch")
    rows=[json.loads(l) for l in raw.splitlines() if l.strip()]
    if not 1<=len(rows)<=MAX_FUNCTIONS:raise ValueError("Invalid function count")
    nodes={};missing=0;truncated=0
    for row in rows:
        if not isinstance(row,dict):raise ValueError("Malformed function")
        addr=_str(row.get("address"),128)
        if addr in nodes:raise ValueError("Duplicate entry address")
        refs=row.get("xrefs")
        if refs is None:missing+=1;refs=[]
        elif not isinstance(refs,list) or len(refs)>MAX_REFERENCES or type(row.get("xref_partial")) is not bool:raise ValueError("Invalid xref export")
        if row.get("xref_partial"):truncated+=1
        nodes[addr]={"id":addr,"name":_str(row.get("name"),512),"xref_status":"missing" if "xrefs" not in row else "partial" if row["xref_partial"] else "available",
                     "refs":[_xref(x) for x in refs]}
    edges=[];counts=Counter();incoming=Counter();outgoing=Counter()
    for addr,node in nodes.items():
        for ref in node.pop("refs"):
            kind=ref["kind"];target=ref["target"]
            state="data_address" if kind=="data" else "unresolved" if target is None else "exported_function" if target in nodes else "outside_export"
            edges.append({"source":addr,**ref,"target_status":state})
            counts[kind]+=1
            if kind in ("call","computed_call"):
                outgoing[addr]+=1
                if target in nodes:incoming[target]+=1
    for addr,node in nodes.items():node.update(incoming_calls=incoming[addr],outgoing_calls=outgoing[addr])
    report={"schema_version":1,"input":meta.get("input"),"functions_sha256":meta["functions_sha256"],"nodes":list(nodes.values()),"edges":edges,
            "counts":dict(counts),"missing_xref_functions":missing,"truncated_xref_functions":truncated,
            "partial":bool(missing or truncated or meta.get("limit_reached") or meta.get("status")!="ok"),
            "limitations":"Static references reported by Ghidra are inferred analysis, not runtime call trace. Computed calls can be incomplete. Data references do not establish types/structures. Old exports may lack xrefs."}
    output.mkdir(parents=True,exist_ok=False)
    (output/"callgraph.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    # DOT contains stable numeric node IDs, escaped names; no external links or commands.
    ids={a:f"n{i}" for i,a in enumerate(nodes)}
    dot=["digraph ReverseForge {"]
    for a,n in nodes.items():
        label=json.dumps(n["name"]+" @ "+a,ensure_ascii=True)
        dot.append(f"  {ids[a]} [label={label}];")
    for e in edges:
        if e["kind"] in ("call","computed_call") and e["target"] in ids:
            dot.append(f"  {ids[e['source']]} -> {ids[e['target']]} [label={json.dumps(e['kind'])}];")
    dot.append("}")
    (output/"calls.dot").write_text("\n".join(dot)+"\n",encoding="utf-8",newline="\n")
    return report
