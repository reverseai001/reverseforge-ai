"""Bounded-memory local inventories and independent, streamed ZIPs."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import stat
import tempfile
import zipfile
from .evidence import is_link,load_object
from .releases import validate, _source, _path, _render

CHUNK=1024*1024
MIB=1024*1024
MAX_ITEMS=10000

def stream_hash(path,tick=None):
    """Size and SHA-256. tick is called for each part, so that a caller can stop or show that it is alive."""
    p=Path(path)
    if is_link(p) or not p.is_file():raise ValueError("Expected regular non-link file")
    h=hashlib.sha256();size=0
    with p.open("rb") as f:
        before=os.fstat(f.fileno())
        while (b:=f.read(CHUNK)):
            h.update(b);size+=len(b)
            if tick:tick()
        after=os.fstat(f.fileno())
    if (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns) or size!=before.st_size:
        raise ValueError("File changed while hashing")
    return {"size":size,"sha256":h.hexdigest()}

def inventory(root,*,authorized,max_entries=10000,extensions=None):
    if not authorized:raise ValueError("Explicit permission required")
    if not 1<=max_entries<=MAX_ITEMS:raise ValueError("Invalid inventory cap")
    root=Path(root)
    if is_link(root) or not root.is_dir():raise ValueError("Expected real directory")
    rows=[];seen=0;partial=False
    stack=[root]
    while stack and seen<max_entries:
        folder=stack.pop()
        with os.scandir(folder) as entries:
            for item in entries:
                if seen>=max_entries:partial=True;break
                seen+=1
                if is_link(item) or item.name in (".git","__pycache__"):continue
                if item.is_dir(follow_symlinks=False):stack.append(Path(item.path))
                elif item.is_file(follow_symlinks=False):
                    p=Path(item.path)
                    if extensions is not None and p.suffix.lower() not in extensions:continue
                    rel=p.relative_to(root).as_posix()
                    rows.append({"path":rel,**stream_hash(p)})
    return {"schema_version":1,"entries_visited":seen,"partial":partial or bool(stack),
            "files":sorted(rows,key=lambda x:x["path"]),"total_bytes":sum(x["size"] for x in rows)}

def _copy_member(z,p,name,expected):
    h=hashlib.sha256();size=0
    info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));info.create_system=3;info.external_attr=0o100644<<16
    info.file_size=expected
    with p.open("rb") as src,z.open(info,"w",force_zip64=True) as dst:
        before=os.fstat(src.fileno())
        while (b:=src.read(CHUNK)):
            size+=len(b)
            if size>expected:raise ValueError("Payload grew during packaging")
            h.update(b);dst.write(b)
        after=os.fstat(src.fileno())
    if size!=expected or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise ValueError("Payload changed during packaging")
    return {"path":name,"size":size,"sha256":h.hexdigest()}

def package_parts(manifest,payload,output,*,part_mib=1024,authorized):
    if not authorized:raise ValueError("Explicit redistribution authorization required")
    if not 1<=part_mib<=1536:raise ValueError("Part cap must be 1–1536 MiB")
    d=validate(load_object(Path(manifest),16*MIB),max_files=MAX_ITEMS)
    root=Path(payload);out=Path(output)
    if is_link(root) or not root.is_dir():raise ValueError("Expected real payload directory")
    root=root.resolve();out=out.resolve()
    if out.exists() or root==out or root in out.parents or not out.parent.is_dir():raise ValueError("Use fresh output outside payload with existing parent")
    cap=part_mib*MIB
    # Store files without recompression, reserving conservatively for ZIP metadata.
    parts=[];batch=[];budget=128;total=0
    for f in sorted(d["files"],key=lambda x:x["destination"]):
        p=_source(root,f["source"]);size=p.stat().st_size
        cost=size+1024+2*len(f["destination"].encode())
        if cost+128>cap:raise ValueError("A single payload file exceeds part cap; choose larger part or an authorized alternative distribution method")
        if batch and budget+cost>cap:
            parts.append(batch);batch=[];budget=128
        batch.append((p,f["destination"],size));budget+=cost;total+=size
    if batch:parts.append(batch)
    if len(parts)>1000:raise ValueError("Too many release parts")
    if shutil.disk_usage(out.parent).free<total+len(d["files"])*2048+64*MIB:raise ValueError("Insufficient free space for estimated release")
    with tempfile.TemporaryDirectory(prefix=".rf-release-",dir=out.parent) as td:
        stage=Path(td)/"release";stage.mkdir()
        receipts=[]
        for idx,part in enumerate(parts,1):
            name=f'{d["id"]}-{d["version"]}-part{idx:03d}.zip'
            archive=stage/name
            with zipfile.ZipFile(archive,"x",compression=zipfile.ZIP_STORED,allowZip64=True) as z:
                files=[_copy_member(z,p,n,size) for p,n,size in part]
            digest=stream_hash(archive)
            if digest["size"]>cap:raise ValueError("Actual ZIP exceeds part cap")
            receipts.append({"archive":name,**digest,"files":files})
        eligible=d["human_review"] and all(t["status"]=="passed" for t in d["tests"])
        listing=_render(d,", ".join(p["archive"] for p in receipts),eligible)
        listing+="\nAll archives are independent ZIPs. Install all required parts following the game's loader instructions. Do not concatenate them.\n"
        (stage/"INSTALL_AND_RELEASE.md").write_text(listing,encoding="utf-8",newline="\n")
        (stage/"CHANGELOG.md").write_text("# Changelog\n"+"\n".join("- "+x for x in d["changelog"]),encoding="utf-8",newline="\n")
        if d["channel"]=="nexus":(stage/"NEXUS_DRAFT.md").write_text(listing+"\nReview game-specific setup, permissions and Nexus rules before manual upload.\n",encoding="utf-8",newline="\n")
        receipt={"schema_version":1,"kind":"independent-zip-parts","parts":receipts,"part_cap_bytes":cap,
                 "status":"candidate_for_review" if eligible else "draft","limitations":"No upload or installation; author declarations, unsigned hashes. Files are stored uncompressed."}
        (stage/"parts-receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
        if out.exists():raise ValueError("Output appeared during packaging")
        stage.rename(out)
    return receipt

def verify_parts(output):
    root=Path(output)
    r=load_object(root/"parts-receipt.json",16*MIB)
    if r.get("kind")!="independent-zip-parts" or not 1<=len(r["parts"])<=1000 or not MIB<=r["part_cap_bytes"]<=1536*MIB:raise ValueError("Invalid parts receipt")
    paths=set();archives=set();count=0
    for part in r["parts"]:
        a=_path(part["archive"])
        if "/" in a or not a.endswith(".zip") or a.casefold() in archives:raise ValueError("Invalid or duplicate archive")
        archives.add(a.casefold())
        p=root/a
        if is_link(p) or not p.is_file() or p.stat().st_size>r["part_cap_bytes"]:raise ValueError("Archive absent or oversized")
        if stream_hash(p)!={"size":part["size"],"sha256":part["sha256"]}:raise ValueError("Archive digest mismatch")
        expected={_path(f["path"]):f for f in part["files"]}
        if len(expected)!=len(part["files"]):raise ValueError("Duplicate receipt member")
        with zipfile.ZipFile(p) as z:
            entries=z.infolist()
            if len(entries)!=len(expected) or set(x.filename for x in entries)!=set(expected) or sum(x.file_size for x in entries)>r["part_cap_bytes"]:raise ValueError("Unexpected ZIP layout")
            for i in entries:
                name=i.filename.casefold();f=expected[i.filename]
                if any(name==v or name.startswith(v+"/") or v.startswith(name+"/") for v in paths):raise ValueError("Duplicate/colliding paths across parts")
                paths.add(name)
                if i.is_dir() or stat.S_ISLNK(i.external_attr>>16) or i.file_size!=f["size"] or i.compress_type!=zipfile.ZIP_STORED:raise ValueError("Invalid ZIP member")
                h=hashlib.sha256();n=0
                with z.open(i) as src:
                    while (b:=src.read(CHUNK)):
                        n+=len(b);h.update(b)
                if n!=f["size"] or h.hexdigest()!=f["sha256"]:raise ValueError("Member digest mismatch")
                count+=1
                if count>MAX_ITEMS:raise ValueError("Too many files")
    return {"status":"integrity_passed","parts":len(archives),"files":count,"limitations":"Hashes only; no extraction, malware scan or game compatibility."}
