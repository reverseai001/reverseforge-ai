"""Private artifact register of a project, transfer plans and resumable copies to a private folder.

Only local folders are supported. There is no network code here, so nothing can be uploaded or charged.
"""
import json
import os
import re
import shutil
import tempfile
import uuid
from datetime import date
from pathlib import Path
from .evidence import digest_bytes,digest_object,load_object
from .largefiles import MIB,stream_hash
from .projects import _lock,_root,status as ledger

REGISTER="private/artifacts.json"
KINDS=("original","derived")
SENSITIVITY=("private","shareable")
PART=8*MIB
MAX_ITEMS=5000
MAX_BYTES=1<<50
RESERVE=64*MIB
FREE={"estimate":0,"limit":0,"basis":"A folder on this computer. No provider is used"}
FOLDERS=("objects","partial","receipts")
_SHA=re.compile(r"[0-9a-f]{64}")
_ID=re.compile(r"[0-9a-f]{32}")

def _make(base,folder):
    """Create folders below base one by one. A link or a file in the way is refused, also a broken link."""
    q=base
    for part in folder.relative_to(base).parts:
        q=q/part
        if q.is_symlink():raise ValueError("Symlinks are not allowed in a transfer or store")
        if not q.exists():q.mkdir(mode=0o700)
        elif not q.is_dir():raise ValueError("Unexpected file in place of a folder: "+part)

def _write(base,path,obj):
    """Replace a small JSON file below base in one step."""
    _make(base,path.parent)
    fd,name=tempfile.mkstemp(prefix=".rf-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(obj,f,indent=1,ensure_ascii=False);f.write("\n");f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    except BaseException:
        Path(name).unlink(missing_ok=True);raise

def _inside(root,relative):
    """A path below the project without links in between."""
    p=Path(relative)
    if p.is_absolute():
        try:p=Path(os.path.normpath(p)).relative_to(root)
        except ValueError:raise ValueError("The file must be inside this project") from None
    if not p.parts or ".." in p.parts or not re.fullmatch(r"[^\x00-\x1f\\]{1,500}",p.as_posix()):raise ValueError("Invalid file path")
    q=root
    for part in p.parts:
        q=q/part
        if q.is_symlink():raise ValueError("Symlinks are not allowed in an artifact path")
    return p.as_posix(),q

def _file(root,relative):
    """A path that may be recorded or restored: below inputs/ or runs/."""
    rel,p=_inside(root,relative)
    if len(Path(rel).parts)<2 or Path(rel).parts[0] not in ("inputs","runs"):raise ValueError("Only files below inputs/ or runs/ can be used")
    return rel,p

def _day(v):
    try:return v is None or isinstance(v,str) and date.fromisoformat(v).isoformat()==v
    except ValueError:return False

def _load(root):
    project=ledger(root)["project_id"];_,p=_inside(root,REGISTER)
    if not p.exists():return {"schema_version":1,"project_id":project,"items":[]}
    d=load_object(p,16*MIB);rows=d.get("items")
    if d.get("schema_version")!=1 or d.get("project_id")!=project:raise ValueError("This artifact register belongs to a different project")
    if not isinstance(rows,list) or len(rows)>MAX_ITEMS:raise ValueError("Invalid artifact register")
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or set(r)!={"id","path","size","sha256","kind","origin","sensitivity","added","keep_until","stored"} or not isinstance(r["sha256"],str) or not _SHA.fullmatch(r["sha256"]) or r["id"]!="A-"+r["sha256"][:16] or r["id"] in seen or type(r["size"]) is not int or r["size"]<0 or r["kind"] not in KINDS or r["sensitivity"] not in SENSITIVITY or not _day(r["added"]) or not _day(r["keep_until"]) or not isinstance(r["stored"],list) or any(not isinstance(x,str) or not _ID.fullmatch(x) for x in r["stored"]):raise ValueError("Invalid artifact register")
        if not isinstance(r["path"],str) or _file(root,r["path"])[0]!=r["path"]:raise ValueError("Invalid path in the artifact register")
        seen.add(r["id"])
    return d

def add(root,path,*,authorized,kind="original",origin,sensitivity="private",keep_until=None):
    """Record one file by hash. The file stays where it is."""
    if not authorized:raise ValueError("Explicit authorization required")
    if kind not in KINDS or sensitivity not in SENSITIVITY or not isinstance(origin,str) or not 0<len(origin.strip())<=300 or not origin.isprintable() or not _day(keep_until):raise ValueError("Invalid artifact description or date (YYYY-MM-DD)")
    root=_root(root);rel,p=_file(root,path)
    h=stream_hash(p);ident="A-"+h["sha256"][:16]
    with _lock(root):
        d=_load(root);old=next((r for r in d["items"] if r["id"]==ident),None)
        if old:
            if old["sha256"]!=h["sha256"]:raise ValueError("Artifact ID collision")
            return {"status":"unchanged","id":ident,"path":old["path"],"size":old["size"]}
        if len(d["items"])>=MAX_ITEMS:raise ValueError("Artifact count cap")
        d["items"].append({"id":ident,"path":rel,**h,"kind":kind,"origin":origin.strip(),"sensitivity":sensitivity,"added":date.today().isoformat(),"keep_until":keep_until,"stored":[]});_write(root,root/REGISTER,d)
    return {"status":"added","id":ident,"path":rel,**h}

def overview(root,*,verify=False):
    """Recorded files. The status is ok only if every local file was read and matches."""
    root=_root(root);rows=[];today=date.today().isoformat();count={"match":0,"present":0,"changed":0,"missing":0}
    for r in _load(root)["items"]:
        row={k:r[k] for k in ("id","path","size","kind","origin","sensitivity","keep_until","stored")};p=root/r["path"]
        if r["keep_until"] and r["keep_until"]<today:row["expired"]=True
        row["local"]="missing" if not p.is_file() else "present" if not verify else "match" if stream_hash(p)=={"size":r["size"],"sha256":r["sha256"]} else "changed"
        count[row["local"]]+=1;rows.append(row)
    status="changed" if count["changed"] else "incomplete" if count["missing"] else "ok" if verify else "listed"
    return {"status":status,"counts":count,"missing_without_stored_copy":[r["id"] for r in rows if r["local"]=="missing" and not r["stored"]],"artifacts":rows,"total_bytes":sum(r["size"] for r in rows),
            "scope":"ok means that every local file was read and matches; listed means that nothing was read. A stored copy is only what the register says; transfer-run checks it. Expired files are only marked. Nothing is deleted."}

# ---- private folder store

def _layout(dest):
    """Look at every place of a store that is read or written, before anything is written there."""
    def rows(folder):
        out=sorted(folder.iterdir())
        if any(p.is_symlink() for p in out):raise ValueError("Symlinks are not allowed in a store")
        return out
    for p in rows(dest):
        if p.name in FOLDERS:
            if not p.is_dir():raise ValueError("Unexpected file in place of a folder: "+p.name)
            for q in rows(p):
                if p.name=="objects":
                    if not q.is_dir():raise ValueError("Unexpected file in the store: objects/"+q.name[:80])
                    rows(q)
                elif not q.is_file():raise ValueError(f"Unexpected folder in the store: {p.name}/{q.name[:80]}")
        elif p.name=="store.json" and not p.is_file():raise ValueError("Invalid store marker")

def _outside(root,dest):
    if root==dest or root in dest.parents or dest in root.parents:raise ValueError("The destination must be outside the project")

def _parts(size):return -(-size//PART)

def _room(folder,need):
    if need and need+RESERVE>shutil.disk_usage(folder).free:raise ValueError("Not enough free space at the destination")

def _store(dest,project):
    """A checked destination: a real folder that is empty or already belongs to this project."""
    dest=Path(os.path.abspath(dest))
    if dest.is_symlink() or not dest.is_dir():raise ValueError("The destination must be an existing real folder")
    dest=dest.resolve()
    if any((p/".git").exists() for p in (dest,*dest.parents)):raise ValueError("The destination is inside a Git repository, where private files could be published")
    _layout(dest);marker=dest/"store.json"
    if not marker.exists():
        if any(p.name!=".rf.lock" for p in dest.iterdir()):raise ValueError("Use an empty folder, or one that already is a store of this project")
        return dest,None
    d=load_object(marker,65536)
    if d.get("kind")!="reverseforge-store" or d.get("schema_version")!=1 or not isinstance(d.get("store_id"),str) or not _ID.fullmatch(d["store_id"]):raise ValueError("Invalid store marker")
    if d.get("project_id")!=project:raise ValueError("This store belongs to a different project")
    return dest,d["store_id"]

def _object(store,sha):
    p=store
    for part in ("objects",sha[:2],sha):
        p=p/part
        if p.is_symlink():raise ValueError("Symlinks are not allowed in a store")
    return p

def plan(root,dest,ids,*,authorized,max_bytes=10*1024*MIB):
    """What would be copied, how much, and at what cost. Nothing is copied."""
    if not authorized:raise ValueError("Explicit authorization required")
    if re.match(r"[A-Za-z][A-Za-z0-9+.-]+://",str(dest)):raise ValueError("There is no adapter for remote storage, and its price is unknown here. Nothing was planned")
    if type(max_bytes) is not int or not 0<max_bytes<=MAX_BYTES:raise ValueError("Invalid size limit")
    root=_root(root);d=_load(root);project=d["project_id"];rows={r["id"]:r for r in d["items"]};ids=list(dict.fromkeys(ids))
    if not ids or set(ids)-set(rows):raise ValueError("Choose recorded artifacts by ID")
    dest,store=_store(dest,project);_outside(root,dest)
    files=[{k:rows[i][k] for k in ("id","path","size","sha256")} for i in ids]
    for f in files:
        _,p=_inside(root,f["path"])
        if not p.is_file() or p.stat().st_size!=f["size"]:raise ValueError(f"{f['id']} is missing or changed; record it again")
    todo=[f for f in files if not _object(dest,f["sha256"]).exists()];total=sum(f["size"] for f in todo)
    if total>max_bytes:raise ValueError(f"The plan needs {total} bytes, more than the limit of {max_bytes}")
    _room(dest,total)
    p={"schema_version":1,"kind":"transfer-plan","project_id":project,"destination":{"type":"folder","path":str(dest),"store_id":store},"files":files,"to_copy":[f["id"] for f in todo],"bytes_to_copy":total,"already_stored":len(files)-len(todo),"part_bytes":PART,"parts":sum(_parts(f["size"]) for f in todo),"max_bytes":max_bytes,"cost":FREE}
    p["plan_id"]=digest_object(p);rel=f"private/transfers/{p['plan_id'][:16]}.json";_,where=_inside(root,rel)
    if not where.exists():_write(root,where,p)
    return {"status":"planned","plan":rel,**{k:p[k] for k in ("plan_id","files","bytes_to_copy","already_stored","parts","cost")}}

def _check_plan(p,items):
    """Every field, also against the register and against each other. The hash only finds damage: anyone can compute a new one."""
    def fail(why="Unsupported or inconsistent plan; make a new one"):raise ValueError(why)
    whole=lambda v,low,high:type(v) is int and low<=v<=high
    if not isinstance(p,dict) or set(p)!={"schema_version","kind","project_id","destination","files","to_copy","bytes_to_copy","already_stored","part_bytes","parts","max_bytes","cost","plan_id"}:fail()
    if p["plan_id"]!=digest_object({k:v for k,v in p.items() if k!="plan_id"}):fail("The plan was changed; make a new one")
    d=p["destination"];c=p["cost"];files=p["files"]
    if type(p["schema_version"]) is not int or p["schema_version"]!=1 or p["kind"]!="transfer-plan" or not whole(p["max_bytes"],1,MAX_BYTES) or not whole(p["part_bytes"],PART,PART):fail()
    if not isinstance(c,dict) or c!=FREE or any(type(c[k]) is not int for k in ("estimate","limit")):fail()
    if not isinstance(d,dict) or set(d)!={"type","path","store_id"} or d["type"]!="folder" or not isinstance(d["path"],str) or not 0<len(d["path"])<=4096 or not os.path.isabs(d["path"]) or not (d["store_id"] is None or isinstance(d["store_id"],str) and _ID.fullmatch(d["store_id"])):fail()
    if not isinstance(files,list) or not 1<=len(files)<=MAX_ITEMS or any(not isinstance(f,dict) or set(f)!={"id","path","size","sha256"} or not isinstance(f["id"],str) for f in files):fail()
    known={r["id"]:r for r in items};ids=[f["id"] for f in files];todo=p["to_copy"]
    if any(i not in known for i in ids) or any(type(f["size"]) is not int or f!={k:known[f["id"]][k] for k in f} for f in files):fail("The artifact register changed; make a new plan")
    if len(set(ids))!=len(ids) or not isinstance(todo,list) or todo!=[i for i in ids if i in todo]:fail()
    sizes=[known[i]["size"] for i in todo]
    if not whole(p["bytes_to_copy"],sum(sizes),sum(sizes)) or sum(sizes)>p["max_bytes"] or not whole(p["parts"],sum(map(_parts,sizes)),sum(map(_parts,sizes))) or not whole(p["already_stored"],len(ids)-len(todo),len(ids)-len(todo)):fail()

def _read_part(f,n):
    out=bytearray()
    while len(out)<n:
        b=f.read(min(MIB,n-len(out)))
        if not b:break
        out+=b
    return bytes(out)

def _partial(folder,sha):
    """Data and journal of an unfinished copy. A second hard link would let a write reach a file outside."""
    found=folder/(sha+".part"),folder/(sha+".json")
    for p in (folder,*found):
        if p.is_symlink():raise ValueError("Symlinks are not allowed in a transfer")
    for p in found:
        if p.exists() and (not p.is_file() or p.stat().st_nlink!=1):raise ValueError("An unfinished copy is not a plain file, or has a second link")
    return found

def _copy(base,source,final,partial,size,sha,budget):
    """Copy in parts with a journal. After an interruption, parts that still match their recorded hash are kept.

    budget is a one-item list with the number of parts that may still be copied, or None. Returns (done, copied, kept)."""
    _make(base,partial);data,journal=_partial(partial,sha)
    good=[]
    if journal.is_file() and data.is_file():
        # A crash can cut the last line. Everything before it is still checked against the data.
        rows=[]
        for line in journal.read_text(encoding="utf-8",errors="replace").splitlines():
            try:rows.append(json.loads(line))
            except ValueError:break
        if rows and rows[0]=={"sha256":sha,"size":size,"part_bytes":PART}:good=[x for x in rows[1:] if isinstance(x,str)]
    kept=0
    if good:
        with data.open("rb") as f:
            for i,h in enumerate(good):
                want=min(PART,size-i*PART)
                if want<=0:break
                part=_read_part(f,want)
                if len(part)!=want or digest_bytes(part)!=h:break
                kept+=1
    good=good[:kept];copied=0
    with journal.open("w",encoding="utf-8") as j,data.open("r+b" if data.exists() else "w+b") as t,source.open("rb") as s:
        os.chmod(data,0o600);j.write("".join(json.dumps(x)+"\n" for x in ({"sha256":sha,"size":size,"part_bytes":PART},*good)));j.flush();os.fsync(j.fileno());at=min(kept*PART,size);t.truncate(at);t.seek(at);s.seek(at)
        while at<size:
            if budget[0] is not None:
                if budget[0]<=0:return False,copied,kept
                budget[0]-=1
            part=_read_part(s,min(PART,size-at))
            if len(part)!=min(PART,size-at):break
            t.write(part);t.flush();os.fsync(t.fileno());j.write(json.dumps(digest_bytes(part))+"\n");j.flush();os.fsync(j.fileno());at+=len(part);copied+=1
    # Read back everything that was written. This also finds a source that changed between two attempts.
    if stream_hash(data)!={"size":size,"sha256":sha}:
        data.unlink();journal.unlink();raise ValueError("The copy does not match the recorded hash. The source changed or a read failed; the partial copy was removed")
    _make(base,final.parent);os.replace(data,final);journal.unlink();return True,copied,kept

def run(root,plan_path,*,authorized,max_parts=None):
    """Carry out a plan. Running it again continues after the last good part."""
    if not authorized:raise ValueError("Explicit authorization required")
    if max_parts is not None and (type(max_parts) is not int or max_parts<1):raise ValueError("Use at least one part")
    root=_root(root);rel,where=_inside(root,plan_path);p=load_object(where,16*MIB);items=_load(root)["items"];_check_plan(p,items);project=ledger(root)["project_id"]
    if rel!=f"private/transfers/{p['plan_id'][:16]}.json":raise ValueError("Use the plan file in private/transfers that transfer-plan wrote")
    if p["project_id"]!=project:raise ValueError("The plan belongs to a different project")
    def look():
        dest,store=_store(p["destination"]["path"],project);_outside(root,dest)
        if p["destination"]["store_id"] is not None and store!=p["destination"]["store_id"]:raise ValueError("The destination is not the store in the plan")
        return dest,store
    done=[];left=[];copied=kept=0;budget=[max_parts];dest,_=look()
    with _lock(dest):
        # Look again under the lock. Everything is checked before the first write, because the store can differ from the time of the plan.
        dest,store=look();todo=[f for f in p["files"] if not _object(dest,f["sha256"]).exists()];need=0
        if {f["id"] for f in todo}-set(p["to_copy"]) or sum(f["size"] for f in todo)>p["max_bytes"]:raise ValueError("More files are missing from the store than this plan allows; make a new plan")
        for f in p["files"]:
            if f not in todo:
                if stream_hash(_object(dest,f["sha256"]))!={"size":f["size"],"sha256":f["sha256"]}:raise ValueError(f"The stored copy of {f['id']} is damaged; check it and remove it by hand")
                done.append(f["id"]);continue
            _,source=_inside(root,f["path"])
            if not source.is_file() or source.stat().st_size!=f["size"]:raise ValueError(f"{f['id']} is missing or changed; record it again")
            data,_=_partial(dest/"partial",f["sha256"]);need+=f["size"]-(min(data.stat().st_size,f["size"]) if data.exists() else 0)
        _room(dest,need)
        if store is None:store=uuid.uuid4().hex;_write(dest,dest/"store.json",{"schema_version":1,"kind":"reverseforge-store","store_id":store,"project_id":project})
        for f in todo:
            ok,c,k=_copy(dest,root/f["path"],_object(dest,f["sha256"]),dest/"partial",f["size"],f["sha256"],budget);copied+=c;kept+=k;(done if ok else left).append(f["id"])
        if not left:_write(dest,dest/"receipts"/(p["plan_id"][:32]+".json"),{"schema_version":1,"kind":"transfer-receipt","plan_id":p["plan_id"],"project_id":project,"store_id":store,"files":[{k:f[k] for k in ("id","size","sha256")} for f in p["files"]]})
    with _lock(root):
        d=_load(root)
        for r in d["items"]:
            if r["id"] in done and store not in r["stored"]:r["stored"].append(store)
        _write(root,root/REGISTER,d)
    return {"status":"paused" if left else "complete","store_id":store,"stored":done,"remaining":left,"parts_copied":copied,"parts_kept":kept,"cost":0}

def fetch(root,dest,ident,out,*,authorized):
    """Bring one stored file back to a new path below inputs/ or runs/."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);d=_load(root);r=next((r for r in d["items"] if r["id"]==ident),None)
    if r is None:raise ValueError("Unknown artifact")
    rel,final=_file(root,out)
    dest,store=_store(dest,d["project_id"]);source=_object(dest,r["sha256"])
    if store is None or not source.is_file():raise ValueError("The store does not have this artifact")
    with _lock(root):
        if final.exists():raise ValueError("Use a new path below inputs/ or runs/")
        _,partial=_inside(root,"private/partial");data,_=_partial(partial,r["sha256"]);_room(root,r["size"]-(min(data.stat().st_size,r["size"]) if data.exists() else 0));_,copied,kept=_copy(root,source,final,partial,r["size"],r["sha256"],[None])
    return {"status":"restored","id":ident,"path":rel,"size":r["size"],"sha256":r["sha256"],"parts_copied":copied,"parts_kept":kept}
