"""Types from a Ghidra run as inferred layout evidence. Ghidra derives them from code use, libraries, symbols or debug data."""
import json
import re
from pathlib import Path
from .evidence import digest_bytes,load_object,read_bounded
from .type_layout import MAX_DEPTH,MAX_FIELDS,valid_name

MAX_EXPORT=32*1024*1024
ALIASES=("typedef","enum","function_type")
_MACHINES={("x86",8):"EM_X86_64",("x86",4):"EM_386",("AARCH64",8):"EM_AARCH64",("ARM",4):"EM_ARM",("RISCV",8):"EM_RISCV",("RISCV",4):"EM_RISCV",("MIPS",4):"EM_MIPS",("MIPS",8):"EM_MIPS"}
_NAME=re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")

def _count(v,cap=2**31):return type(v) is int and 0<=v<cap

def parse(raw):
    """(program row, {path: type row}, complete). Rejects anything the export script would not write."""
    rows=[json.loads(x) for x in raw.splitlines() if x.strip()]
    if not rows or not isinstance(rows[0],dict) or rows[0].get("record")!="program" or rows[0].get("pointer_size") not in (4,8) or type(rows[0].get("big_endian")) is not bool or not isinstance(rows[0].get("processor"),str):raise ValueError("Invalid Ghidra type export")
    end=rows[-1] if isinstance(rows[-1],dict) and rows[-1].get("record")=="end" else None;types={}
    for r in rows[1:len(rows)-(end is not None)]:
        if isinstance(r,dict) and r.get("record") in ALIASES:
            # Names for other types. They have no fields; pseudo.py reads them to declare what the pseudo-C names.
            good=isinstance(r.get("name"),str) and (r["record"]!="typedef" or isinstance(r.get("of"),str)) and (r["record"]!="enum" or _count(r.get("size"),17) and isinstance(r.get("values"),list) and all(isinstance(v,list) and len(v)==2 and isinstance(v[0],str) and type(v[1]) is int for v in r["values"]))
            if not good:raise ValueError("Invalid Ghidra type name row")
            continue
        if not isinstance(r,dict) or r.get("record") not in ("struct","union") or not isinstance(r.get("name"),str) or not isinstance(r.get("path"),str) or not _count(r.get("size")) or not isinstance(r.get("fields"),list) or len(r["fields"])>MAX_FIELDS or not _count(r.get("fields_total")) or not (r.get("archive") is None or isinstance(r["archive"],str)):raise ValueError("Invalid Ghidra type row")
        for f in r["fields"]:
            if not isinstance(f,dict) or not (f.get("name") is None or isinstance(f["name"],str)) or not _count(f.get("offset")) or not _count(f.get("size")) or not isinstance(f.get("type"),str) or not (f.get("composite") is None or isinstance(f["composite"],str)) or any(f.get(k) is not None and not _count(f[k],1025) for k in ("bit_size","bit_offset")):raise ValueError("Invalid Ghidra field row")
        if r["path"] in types:raise ValueError("Duplicate Ghidra type path")
        types[r["path"]]=r
    return rows[0],types,bool(end and end.get("complete") is True and end.get("types")==len(types))

def _load(run,authorized):
    if not authorized:raise ValueError("Explicit permission required")
    run=Path(run);meta=load_object(run/"ghidra-run.json");raw=read_bounded(run/"types.jsonl",MAX_EXPORT)
    if meta.get("types_sha256")!=digest_bytes(raw):raise ValueError("Type export hash missing or mismatched; decompile again with v2.1 or later")
    sha=(meta.get("input") or {}).get("sha256")
    if not re.fullmatch(r"[0-9a-f]{64}",str(sha)):raise ValueError("Missing target hash")
    program,types,complete=parse(raw)
    abi={"machine":_MACHINES.get((program["processor"],program["pointer_size"]),program["processor"][:32]),"class":program["pointer_size"]*8,"little_endian":not program["big_endian"]}
    return meta,sha,types,complete,abi

def origin(r):
    """Where Ghidra files the type. A label for the reviewer, not a quality score."""
    top=r["path"].strip("/").split("/")[0].casefold() if r["path"].count("/")>1 else ""
    return "debug_information" if top in ("dwarf","pdb") or top.endswith(".pdb") else "automatic_structure" if top=="auto_structs" else "demangler" if top=="demangler" else "library_archive" if r["archive"] and r["archive"].endswith(".gdt") else "program"

def inventory(run,*,authorized,contains=None):
    _,sha,types,complete,abi=_load(run,authorized)
    rows=[{"name":r["name"][:256],"path":p,"record":r["record"],"size_bytes":r["size"],"fields":r["fields_total"],"origin":origin(r)} for p,r in sorted(types.items()) if not contains or contains.casefold() in p.casefold()]
    return {"schema_version":1,"kind":"ghidra-type-inventory","classification":"inferred","input":{"sha256":sha},"abi":abi,"status":"listed" if complete else "partial","total":len(rows),"types":rows,
            "scope":"Types stored in the Ghidra program database. They may come from analysis guesses, bundled libraries or debug data."}

def layout(run,name,*,authorized):
    """Same report shape as type-layout, always inferred. `name` is a type name or a full Ghidra path such as /auto_structs/astruct."""
    meta,sha,types,complete,abi=_load(run,authorized)
    found=[r for p,r in types.items() if (p==name if str(name).startswith("/") else r["name"]==name)]
    report={"schema_version":1,"kind":"type-layout","provenance":"ghidra","classification":"inferred","input":{"sha256":sha},"tool":"Ghidra types","version":meta.get("tool_version"),"abi":abi,"type_name":name,"matches":[],"export_complete":complete,
            "scope":"A hypothesis from Ghidra's type database, not compiler evidence. Sizes can be too small when only some fields were seen. Base classes and virtual functions are not reported."}
    if len(found)!=1:return {**report,"status":"ambiguous" if found else "not_found" if complete else "partial_limit","candidates":sorted(r["path"] for r in found)[:32]}
    r=found[0];report["type_name"]=r["name"]
    if not valid_name(r["name"]):raise ValueError("This Ghidra type name cannot be cited; rename it in Ghidra first")
    out=[];notes=[]
    def walk(t,base,path,depth,trail):
        if t["fields_total"]>len(t["fields"]):notes.append({"path":path or None,"reason":"field cap"})
        for f in t["fields"]:
            if f["name"] is None or not _NAME.fullmatch(f["name"]):notes.append({"path":path or None,"reason":f"unusable field name at {base+f['offset']}"});continue
            if len(out)>=MAX_FIELDS:raise ValueError("Flattened field cap")
            where=(path+"." if path else "")+f["name"];at=base+f["offset"];bits=f.get("bit_size")
            out.append({"path":where,"offset_bytes":at if bits is None else None,"size_bytes":f["size"] if bits is None else None,"bit_size":bits,"bit_offset":at*8+f["bit_offset"] if bits is not None and abi["little_endian"] and f.get("bit_offset") is not None else None,
                        "type":f["type"][:256],"reference":False,"access":None,"inherited_from":None,"hidden":False,"default_name":f.get("default_name") is True})
            inner=types.get(f.get("composite"))
            if f.get("composite") and inner is None:notes.append({"path":where,"reason":"nested type not exported"})
            elif inner is not None and inner["path"] not in trail and depth<MAX_DEPTH and bits is None:walk(inner,at,where,depth+1,trail|{inner["path"]})
            elif inner is not None:notes.append({"path":where,"reason":"nesting cap"})
    walk(r,0,"",0,{r["path"]})
    report["matches"]=[{"record":r["record"],"spelling":"tag","size_bytes":r["size"],"polymorphic":False,"bases":[],"fields":out,"notes":notes,"origin":origin(r),"ghidra_path":r["path"],"undefined":r.get("undefined") is True}]
    return {**report,"status":"incomplete_type" if r.get("undefined") else "found"}
