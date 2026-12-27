"""Observed DWARF layouts as citable evidence and as compile-time checks on proposals."""
import re
from pathlib import Path, PurePosixPath
from .evidence import load_object, digest_object

MAX_LAYOUTS=32
_NAME=re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")
_ENTRY={"evidence_id","structure","abi","size_bytes","fields","report_sha256"}

def _count(v,cap=2**31):return type(v) is int and 0<=v<cap

def check_entries(rows):
    if not isinstance(rows,list) or len(rows)>MAX_LAYOUTS:raise ValueError("Invalid layout evidence")
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or set(r)!=_ENTRY or not re.fullmatch(r"L[0-9]{4}",str(r["evidence_id"])) or not isinstance(r["structure"],str) or not _NAME.fullmatch(r["structure"]):
            raise ValueError("Invalid layout evidence")
        if r["evidence_id"] in seen or not isinstance(r["report_sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",r["report_sha256"]):raise ValueError("Invalid layout evidence identity")
        seen.add(r["evidence_id"])
        a=r["abi"]
        if not isinstance(a,dict) or a.get("class") not in (32,64) or type(a.get("little_endian")) is not bool or not isinstance(a.get("machine"),(str,int)):raise ValueError("Invalid layout ABI")
        if not _count(r["size_bytes"]) or not isinstance(r["fields"],list) or len(r["fields"])>256:raise ValueError("Invalid layout size or fields")
        for f in r["fields"]:
            if not isinstance(f,dict) or not (f.get("name") is None or isinstance(f["name"],str) and _NAME.fullmatch(f["name"])):raise ValueError("Invalid layout field")
            if any(f.get(k) is not None and not _count(f[k]) for k in ("offset_bytes","size_bytes","bit_size")) or not (f.get("type") is None or isinstance(f["type"],str) and len(f["type"])<=256):raise ValueError("Invalid layout field")
    return rows

def collect(paths,target_sha256):
    """Accept only unique, complete `dwarf-layout` reports of the same binary as the packet."""
    rows=[];seen=set()
    if len(paths)>MAX_LAYOUTS:raise ValueError("Layout report cap")
    for i,p in enumerate(paths,1):
        r=load_object(Path(p),4*1024*1024)
        if r.get("schema_version")!=1 or r.get("status")!="found" or not isinstance(r.get("matches"),list) or len(r["matches"])!=1:raise ValueError("Layout report must have exactly one complete match")
        if not isinstance(r.get("input"),dict) or r["input"].get("sha256")!=target_sha256:raise ValueError("Layout report belongs to a different binary")
        if r.get("structure") in seen:raise ValueError("Duplicate layout")
        seen.add(r.get("structure"));m=r["matches"][0]
        if not isinstance(m,dict) or not isinstance(m.get("fields"),list):raise ValueError("Invalid layout match")
        rows.append({"evidence_id":f"L{i:04d}","structure":r.get("structure"),"abi":r.get("abi"),"size_bytes":m.get("size_bytes"),
                     "fields":[{k:f.get(k) for k in ("name","offset_bytes","type","size_bytes","bit_size")} if isinstance(f,dict) else None for f in m["fields"]],
                     "report_sha256":digest_object(r)})
    return check_entries(rows)

def assertions(packet,header,language="c"):
    """C11/C++17 source that compiles only if the proposed header reproduces the observed layout."""
    rows=check_entries(packet.get("layouts",[]))
    if not rows:raise ValueError("Packet has no layout evidence")
    if language not in ("c","cpp"):raise ValueError("Unknown language")
    p=PurePosixPath(header) if isinstance(header,str) else None
    if p is None or not re.fullmatch(r"[A-Za-z0-9_./-]{1,160}",header) or p.is_absolute() or ".." in p.parts or p.suffix not in (".h",".hpp"):raise ValueError("Unsafe header path")
    if len({(r["abi"]["class"],r["abi"]["little_endian"],r["abi"]["machine"]) for r in rows})!=1:raise ValueError("Layouts mix ABIs")
    word="_Static_assert" if language=="c" else "static_assert"
    out=["/* Generated from DWARF evidence. Compile only; nothing here runs. */","#include <stddef.h>",f'#include "{header}"'];checked=0;skipped=[]
    def add(expression,label):
        nonlocal checked
        checked+=1;out.append(f'{word}({expression}, "{label}");')
    add(f"sizeof(void*) == {rows[0]['abi']['class']//8}","compiler pointer size must match the evidence ABI");checked-=1
    for r in rows:
        name="struct "+r["structure"];tag=r["evidence_id"]
        add(f"sizeof({name}) == {r['size_bytes']}",f"{tag} {r['structure']} size")
        for f in r["fields"]:
            if f["name"] is None or f.get("bit_size") is not None or f.get("offset_bytes") is None:
                skipped.append({"evidence_id":tag,"field":f["name"],"reason":"anonymous, bit-field or unknown offset"});continue
            add(f"offsetof({name}, {f['name']}) == {f['offset_bytes']}",f"{tag} {r['structure']}.{f['name']} offset")
            if f.get("size_bytes") is None:skipped.append({"evidence_id":tag,"field":f["name"],"reason":"unknown size"})
            else:add(f"sizeof((({name}*)0)->{f['name']}) == {f['size_bytes']}",f"{tag} {r['structure']}.{f['name']} size")
    return {"source":"\n".join(out)+"\n","language":language,"assertions":checked,"skipped":skipped,"abi":rows[0]["abi"],
            "scope":"Names, sizes and byte offsets only. Meaningful when the compiler targets the evidence ABI: pointer width is asserted, machine and byte order are not. Field types, signedness, behavior and equivalence are not checked."}
