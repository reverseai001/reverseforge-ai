"""Compare two type-layout reports offset by offset, for example Ghidra's guess against debug data or against a rebuilt object."""
from pathlib import Path
from .evidence import digest_object,load_object
from .layout_evidence import check_entries,type_entry

def compare(target,candidate):
    rows=[]
    for r in (target,candidate):
        if r.get("kind")!="type-layout" or not isinstance(r.get("matches"),list):raise ValueError("Expected type-layout reports")
        rows.append(check_entries([type_entry(r,1)])[0] if r.get("status")=="found" and len(r["matches"])==1 else None)
    inferred=any(r.get("classification")!="observed" for r in (target,candidate))
    out={"schema_version":1,"kind":"type-comparison","target":{k:target.get(k) for k in ("type_name","classification","tool","status")},"candidate":{k:candidate.get(k) for k in ("type_name","classification","tool","status")},
         "report_sha256":[digest_object(target),digest_object(candidate)],"same_binary":(target.get("input") or {}).get("sha256")==(candidate.get("input") or {}).get("sha256"),"matches":0,"differences":[],"names":[],"unknown":[],
         "scope":"Top-level members by position, size and kind of record. Names are listed separately because a rename is not a layout change. No type meaning, behavior or equivalence is concluded."}
    if None in rows:out["unknown"].append("One complete definition is needed on each side")
    elif any(rows[0]["abi"][k]!=rows[1]["abi"][k] for k in ("class","little_endian","machine")):out["unknown"].append("Different ABI")
    else:
        a,b=rows
        def same(item,x,y):
            if x is None or y is None:out["unknown"].append(item)
            elif x==y:out["matches"]+=1
            else:out["differences"].append({"item":item,"target":x,"candidate":y})
        same("size_bytes",a["size_bytes"],b["size_bytes"])
        if "union" in (a["record"],b["record"]):same("record",a["record"]=="union",b["record"]=="union")
        def table(r):
            t={}
            for f in r["fields"]:
                if "." in f["path"]:continue
                at=f["offset_bytes"]*8 if f["offset_bytes"] is not None else f["bit_offset"]
                if at is None:out["unknown"].append("position of "+f["path"]);continue
                t.setdefault(at,[]).append((f["bit_size"] if f["bit_size"] is not None else None if f["size_bytes"] is None else f["size_bytes"]*8,f["path"]))
            return t
        x,y=table(a),table(b)
        for at in sorted(set(x)|set(y)):
            where=f"offset {at//8}"+(f" bit {at%8}" if at%8 else "")
            left=sorted(x.get(at,[]),key=lambda v:(v[0] is None,v));right=sorted(y.get(at,[]),key=lambda v:(v[0] is None,v))
            for i in range(max(len(left),len(right))):
                l=left[i] if i<len(left) else None;r=right[i] if i<len(right) else None
                if l is None or r is None:out["differences"].append({"item":where,"target":l and l[1],"candidate":r and r[1],"reason":"member only on one side"});continue
                same(where+" size in bits",l[0],r[0])
                if l[1]!=r[1]:out["names"].append({"item":where,"target":l[1],"candidate":r[1]})
    out["status"]=("inferred_" if inferred else "observed_")+("difference" if out["differences"] else "agreement") if out["differences"] or not out["unknown"] else "inconclusive"
    return {**out,"report_id":digest_object(out)}

def compare_files(target,candidate):return compare(*(load_object(Path(p),4*1024*1024) for p in (target,candidate)))
