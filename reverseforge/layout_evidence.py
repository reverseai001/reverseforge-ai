"""Structure and class layouts as citable evidence and as compile-time checks on proposals.

L entries come from DWARF and are observed. G entries come from Ghidra's type analysis and stay inferred.
"""
import re
from pathlib import Path, PurePosixPath
from .evidence import load_object, digest_object
from .type_layout import valid_name

MAX_LAYOUTS=32
_NAME=re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")
_ENTRY={"evidence_id","structure","abi","size_bytes","fields","report_sha256"}
_TYPE_ENTRY={"evidence_id","kind","type_name","record","spelling","classification","tool","abi","size_bytes","polymorphic","bases","fields","report_sha256"}
_FIELD=("path","offset_bytes","size_bytes","bit_size","bit_offset","type","reference","hidden")
_PATH=re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}(?:\.[A-Za-z_][A-Za-z0-9_]{0,127}){0,16}")

def _count(v,cap=2**31):return type(v) is int and 0<=v<cap

def _check_type(r):
    inferred=r["classification"]=="inferred"
    if set(r)!=_TYPE_ENTRY or r["kind"]!="type" or r["classification"] not in ("observed","inferred") or not re.fullmatch(r"[LG][0-9]{4}",str(r["evidence_id"])) or (r["evidence_id"][0]=="G")!=inferred:raise ValueError("Invalid type evidence")
    if not valid_name(r["type_name"]) or r["record"] not in ("struct","class","union") or r["spelling"] not in ("tag","typedef") or type(r["polymorphic"]) is not bool or not isinstance(r["tool"],str) or len(r["tool"])>100:raise ValueError("Invalid type evidence")
    if not isinstance(r["bases"],list) or len(r["bases"])>64 or not _count(r["size_bytes"]) or not isinstance(r["fields"],list) or len(r["fields"])>1024:raise ValueError("Invalid type evidence size")
    for b in r["bases"]:
        if not isinstance(b,dict) or set(b)!={"type","offset_bytes","virtual"} or type(b["virtual"]) is not bool or not (b["type"] is None or valid_name(b["type"]) or isinstance(b["type"],str) and len(b["type"])<=512) or not (b["offset_bytes"] is None or _count(b["offset_bytes"])):raise ValueError("Invalid base class evidence")
    for f in r["fields"]:
        if not isinstance(f,dict) or set(f)!=set(_FIELD) or not isinstance(f["path"],str) or not _PATH.fullmatch(f["path"]) or type(f["hidden"]) is not bool or type(f["reference"]) is not bool:raise ValueError("Invalid type field")
        if any(f[k] is not None and not _count(f[k],2**34) for k in ("offset_bytes","size_bytes","bit_size","bit_offset")) or not isinstance(f["type"],str) or len(f["type"])>256:raise ValueError("Invalid type field")

def check_entries(rows):
    if not isinstance(rows,list) or len(rows)>MAX_LAYOUTS:raise ValueError("Invalid layout evidence")
    seen=set()
    for r in rows:
        typed=isinstance(r,dict) and "kind" in r
        if typed:
            if set(r)!=_TYPE_ENTRY:raise ValueError("Invalid type evidence")
            _check_type(r)
        elif not isinstance(r,dict) or set(r)!=_ENTRY or not re.fullmatch(r"L[0-9]{4}",str(r["evidence_id"])) or not isinstance(r["structure"],str) or not _NAME.fullmatch(r["structure"]):
            raise ValueError("Invalid layout evidence")
        if r["evidence_id"] in seen or not isinstance(r["report_sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",r["report_sha256"]):raise ValueError("Invalid layout evidence identity")
        seen.add(r["evidence_id"])
        a=r["abi"]
        if not isinstance(a,dict) or a.get("class") not in (32,64) or type(a.get("little_endian")) is not bool or not isinstance(a.get("machine"),(str,int)):raise ValueError("Invalid layout ABI")
        if typed:continue
        if not _count(r["size_bytes"]) or not isinstance(r["fields"],list) or len(r["fields"])>256:raise ValueError("Invalid layout size or fields")
        for f in r["fields"]:
            if not isinstance(f,dict) or not (f.get("name") is None or isinstance(f["name"],str) and _NAME.fullmatch(f["name"])):raise ValueError("Invalid layout field")
            if any(f.get(k) is not None and not _count(f[k]) for k in ("offset_bytes","size_bytes","bit_size")) or not (f.get("type") is None or isinstance(f["type"],str) and len(f["type"])<=256):raise ValueError("Invalid layout field")
    return rows

def type_entry(r,number):
    """Packet entry for one complete `type-layout` or `ghidra-type` report."""
    m=r["matches"][0]
    if not isinstance(m,dict) or not isinstance(m.get("fields"),list) or not isinstance(m.get("bases"),list):raise ValueError("Invalid layout match")
    inferred=r.get("classification")!="observed"
    return {"evidence_id":f"{'G' if inferred else 'L'}{number:04d}","kind":"type","type_name":r.get("type_name"),"record":m.get("record"),"spelling":m.get("spelling"),"classification":r.get("classification"),
            "tool":str(r.get("tool"))[:100],"abi":r.get("abi"),"size_bytes":m.get("size_bytes"),"polymorphic":m.get("polymorphic",False),
            "bases":[{k:b.get(k) for k in ("type","offset_bytes","virtual")} for b in m["bases"] if isinstance(b,dict)],
            "fields":[{k:f.get(k) for k in _FIELD} for f in m["fields"] if isinstance(f,dict)],"report_sha256":digest_object(r)}

def collect(paths,target_sha256):
    """Accept only unique, complete layout reports of the same binary as the packet."""
    rows=[];seen=set()
    if len(paths)>MAX_LAYOUTS:raise ValueError("Layout report cap")
    for i,p in enumerate(paths,1):
        r=load_object(Path(p),4*1024*1024)
        if r.get("schema_version")!=1 or r.get("status")!="found" or not isinstance(r.get("matches"),list) or len(r["matches"])!=1:raise ValueError("Layout report must have exactly one complete match")
        if not isinstance(r.get("input"),dict) or r["input"].get("sha256")!=target_sha256:raise ValueError("Layout report belongs to a different binary")
        if r.get("kind")=="type-layout":
            key=(r.get("classification"),r.get("type_name"))
            if key in seen:raise ValueError("Duplicate layout")
            seen.add(key);rows.append(type_entry(r,i));continue
        if r.get("structure") in seen:raise ValueError("Duplicate layout")
        seen.add(r.get("structure"));m=r["matches"][0]
        if not isinstance(m,dict) or not isinstance(m.get("fields"),list):raise ValueError("Invalid layout match")
        rows.append({"evidence_id":f"L{i:04d}","structure":r.get("structure"),"abi":r.get("abi"),"size_bytes":m.get("size_bytes"),
                     "fields":[{k:f.get(k) for k in ("name","offset_bytes","type","size_bytes","bit_size")} if isinstance(f,dict) else None for f in m["fields"]],
                     "report_sha256":digest_object(r)})
    return check_entries(rows)

def _type_checks(r,language,add,out,skip):
    """Checks for one class, struct or union. An alias keeps template commas out of the offsetof macro."""
    tag=r["evidence_id"];name=r["type_name"];alias="rf_"+tag.lower();short=name if len(name)<=80 else name[:77]+"..."
    if language=="c" and (not _NAME.fullmatch(name) or r["record"]=="class" or r["bases"] or r["polymorphic"]):raise ValueError(f"{name} needs --language cpp")
    out.append(f"typedef {r['record']+' ' if language=='c' and r['spelling']=='tag' else ''}{name} {alias};")
    add(f"sizeof({alias}) == {r['size_bytes']}",f"{tag} {short} size")
    if language=="cpp":
        if r["record"]=="union":add(f"__is_union({alias})",f"{tag} {short} is a union")
        if r["polymorphic"]:add(f"__is_polymorphic({alias})",f"{tag} {short} has virtual functions")
        for b in r["bases"]:
            if b["type"] is None or not valid_name(b["type"]):skip(tag,"base class","unnamed base")
            else:add(f"__is_base_of({b['type']}, {alias})",f"{tag} {short} base class")
    for f in r["fields"]:
        path=f["path"]
        if f["hidden"]:skip(tag,path,"hidden or ambiguous name");continue
        if f["reference"]:skip(tag,path,"reference member");continue
        if f["bit_size"] is not None or f["offset_bytes"] is None:skip(tag,path,"bit-field or unknown offset");continue
        add(f"offsetof({alias}, {path}) == {f['offset_bytes']}",f"{tag} {path} offset")
        # A flexible array member has no size of its own.
        if not f["size_bytes"]:skip(tag,path,"unknown or zero size")
        else:add(f"sizeof((({alias}*)0)->{path}) == {f['size_bytes']}",f"{tag} {path} size")

def assertions(packet,header,language="c",*,include_inferred=False):
    """C11/C++17 source that compiles only if the proposed header reproduces the evidence layouts."""
    rows=check_entries(packet.get("layouts",[]));skipped=[]
    if not rows:raise ValueError("Packet has no layout evidence")
    if language not in ("c","cpp"):raise ValueError("Unknown language")
    p=PurePosixPath(header) if isinstance(header,str) else None
    if p is None or not re.fullmatch(r"[A-Za-z0-9_./-]{1,160}",header) or p.is_absolute() or ".." in p.parts or p.suffix not in (".h",".hpp"):raise ValueError("Unsafe header path")
    def skip(tag,field,reason):skipped.append({"evidence_id":tag,"field":field,"reason":reason})
    if not include_inferred:
        for r in rows:
            if r["evidence_id"][0]=="G":skip(r["evidence_id"],None,"inferred layout, not checked unless requested")
        rows=[r for r in rows if r["evidence_id"][0]!="G"]
        if not rows:raise ValueError("Packet has only inferred layouts; request them explicitly")
    if len({(r["abi"]["class"],r["abi"]["little_endian"],r["abi"]["machine"]) for r in rows})!=1:raise ValueError("Layouts mix ABIs")
    word="_Static_assert" if language=="c" else "static_assert"
    out=["/* Generated from layout evidence. Compile only; nothing here runs. */","#include <stddef.h>",f'#include "{header}"'];checked=0
    def add(expression,label):
        nonlocal checked
        checked+=1;out.append(f'{word}({expression}, "{label}");')
    add(f"sizeof(void*) == {rows[0]['abi']['class']//8}","compiler pointer size must match the evidence ABI");checked-=1
    for r in rows:
        if "kind" in r:_type_checks(r,language,add,out,skip);continue
        name="struct "+r["structure"];tag=r["evidence_id"]
        add(f"sizeof({name}) == {r['size_bytes']}",f"{tag} {r['structure']} size")
        for f in r["fields"]:
            if f["name"] is None or f.get("bit_size") is not None or f.get("offset_bytes") is None:
                skip(tag,f["name"],"anonymous, bit-field or unknown offset");continue
            add(f"offsetof({name}, {f['name']}) == {f['offset_bytes']}",f"{tag} {r['structure']}.{f['name']} offset")
            if f.get("size_bytes") is None:skip(tag,f["name"],"unknown size")
            else:add(f"sizeof((({name}*)0)->{f['name']}) == {f['size_bytes']}",f"{tag} {r['structure']}.{f['name']} size")
    return {"source":"\n".join(out)+"\n","language":language,"assertions":checked,"skipped":skipped,"abi":rows[0]["abi"],"inferred_checked":sum(r["evidence_id"][0]=="G" for r in rows),
            "compiler_flags":["-fno-access-control","-Wno-invalid-offsetof"] if language=="cpp" else [],
            "scope":"Names, sizes, byte offsets, base classes and virtual functions being present. Meaningful when the compiler targets the evidence ABI: pointer width is asserted, machine and byte order are not. Member types, signedness, bit-field positions, behavior and equivalence are not checked. Inferred layouts are hypotheses."}
