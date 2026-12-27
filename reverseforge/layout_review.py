"""Compare observable layouts of two authorized ELF objects; never run either."""
from pathlib import Path
from .binary_evidence import dwarf_layout
from .evidence import digest_object,load_object
from .largefiles import stream_hash

def compare_reports(target,candidate,mapping=None):
    """An explicit rename map is a reviewer hypothesis, not recovered identity."""
    out={"schema_version":1,"target":target,"candidate":candidate,
         "scope":"Only DWARF total size and byte offsets/sizes of named members; no bitfield, type-semantic, alignment, calling convention, runtime or equivalence conclusion.",
         "field_mapping":mapping,"differences":[],"unknown":[],"matches":[]}
    if target.get("status")!="found" or candidate.get("status")!="found":
        out["status"]="inconclusive";out["unknown"].append("Unique complete debug declaration missing")
    elif not target.get("abi") or target["abi"]!=candidate.get("abi"):
        out["status"]="inconclusive";out["unknown"].append("ELF class, machine or byte order differs or unavailable")
    else:
        a=target["matches"][0];b=candidate["matches"][0]
        def named(d):
            names=[f.get("name") for f in d["fields"]]
            if any(not isinstance(n,str) or not n for n in names) or len(set(names))!=len(names):return None
            return {f["name"]:f for f in d["fields"]}
        left=named(a);right=named(b)
        if left is None or right is None:
            out["status"]="inconclusive";out["unknown"].append("Anonymous or duplicate member names")
        else:
            m={k:k for k in left} if mapping is None else mapping
            if not isinstance(m,dict) or set(m)!=set(left) or any(not isinstance(v,str) or not v for v in m.values()) or len(set(m.values()))!=len(m):
                raise ValueError("Map must explicitly bind every target field once to a distinct candidate field")
            def compare(label,v,w):
                if type(v) is not int or v<0 or type(w) is not int or w<0:out["unknown"].append(label)
                elif v!=w:out["differences"].append({"item":label,"target":v,"candidate":w})
                else:out["matches"].append({"item":label,"value":v})
            compare("structure.size_bytes",a.get("size_bytes"),b.get("size_bytes"))
            for k,v in m.items():
                if v not in right:
                    out["differences"].append({"item":k,"reason":"candidate field missing","candidate_name":v});continue
                for metric in ("offset_bytes","size_bytes"):compare(k+"."+metric,left[k].get(metric),right[v].get(metric))
            for v in sorted(set(right)-set(m.values())):out["differences"].append({"item":v,"reason":"extra candidate member"})
            out["status"]="layout_mismatch" if out["differences"] else "inconclusive" if out["unknown"] else "observed_layout_match"
    out["report_id"]=digest_object(out)
    return out

def compare(target,candidate,target_name,candidate_name,*,mapping_path=None,authorized):
    if not authorized:raise ValueError("Explicit permission required")
    a=dwarf_layout(target,target_name,authorized=True);b=dwarf_layout(candidate,candidate_name,authorized=True)
    if stream_hash(target)!=a["input"] or stream_hash(candidate)!=b["input"]:raise ValueError("Object changed during inspection")
    mapping=load_object(Path(mapping_path),65536) if mapping_path is not None else None
    return compare_reports(a,b,mapping)
