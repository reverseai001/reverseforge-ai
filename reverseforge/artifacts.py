"""Private artifact register of a project, transfer plans and resumable copies to a private store."""
import json
import os
import re
import shutil
import uuid
from datetime import date
from pathlib import Path
from .evidence import is_link,digest_object,load_object
from .largefiles import MIB,stream_hash
from .projects import _below,_lock,_root,status as ledger
from . import stores
from .stores import _ID,_make,_parts,_pending,_room,_write,open_store

REGISTER="private/artifacts.json"
KINDS=("original","derived")
SENSITIVITY=("private","shareable")
MAX_ITEMS=5000
MAX_BYTES=1<<50
_SHA=re.compile(r"[0-9a-f]{64}");_PLAIN=re.compile(r"[^\x00-\x1f\\]{1,500}");_ROW={"id","path","size","sha256","kind","origin","sensitivity","added","keep_until","stored"}

def _inside(root,relative):
    """A path below the project without links in between."""
    p=Path(relative)
    if p.is_absolute():
        try:p=_below(root,p)
        except ValueError:raise ValueError("The file must be inside this project") from None
    if not p.parts or ".." in p.parts or not re.fullmatch(r"[^\x00-\x1f\\]{1,500}",p.as_posix()):raise ValueError("Invalid file path")
    if os.name=="nt" and ":" in p.as_posix():raise ValueError("Invalid file path")  # another drive, or a hidden stream
    q=root
    for part in p.parts:
        q=q/part
        if is_link(q):raise ValueError("Symlinks are not allowed in an artifact path")
    return p.as_posix(),q

def _file(root,relative):
    """A path that may be recorded or restored: below inputs/ or runs/."""
    rel,p=_inside(root,relative)
    if len(Path(rel).parts)<2 or Path(rel).parts[0] not in ("inputs","runs"):raise ValueError("Only files below inputs/ or runs/ can be used")
    return rel,p

def _recorded(root,relative,folders):
    """The same rule as _file for a path of the register, for thousands of them: each folder is looked at once, each file always."""
    parts=relative.split("/") if isinstance(relative,str) and _PLAIN.fullmatch(relative) else ()
    if len(parts)<2 or parts[0] not in ("inputs","runs") or any(x in ("",".","..") for x in parts) or os.name=="nt" and ":" in relative:raise ValueError("Invalid path in the artifact register")
    at=str(root);last=len(parts)-1
    for i,part in enumerate(parts):
        at=at+os.sep+part
        if at in folders:continue
        if is_link(at):raise ValueError("Symlinks are not allowed in an artifact path")
        if i<last:folders.add(at)
def _day(v):
    try:return v is None or isinstance(v,str) and date.fromisoformat(v).isoformat()==v
    except ValueError:return False

def _load(root):
    project=ledger(root)["project_id"];_,p=_inside(root,REGISTER)
    if not p.exists():return {"schema_version":1,"project_id":project,"items":[]}
    d=load_object(p,16*MIB);rows=d.get("items")
    if d.get("schema_version")!=1 or d.get("project_id")!=project:raise ValueError("This artifact register belongs to a different project")
    if not isinstance(rows,list) or len(rows)>MAX_ITEMS:raise ValueError("Invalid artifact register")
    seen=set();folders=set()
    for r in rows:
        if not isinstance(r,dict) or r.keys()!=_ROW or not isinstance(r["sha256"],str) or not _SHA.fullmatch(r["sha256"]) or r["id"]!="A-"+r["sha256"][:16] or r["id"] in seen or type(r["size"]) is not int or r["size"]<0 or r["kind"] not in KINDS or r["sensitivity"] not in SENSITIVITY or not _day(r["added"]) or not _day(r["keep_until"]) or not isinstance(r["stored"],list) or any(not isinstance(x,str) or not _ID.fullmatch(x) for x in r["stored"]):raise ValueError("Invalid artifact register")
        _recorded(root,r["path"],folders)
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
        row={k:r[k] for k in ("id","path","size","kind","origin","sensitivity","keep_until","stored")};p=f"{root}{os.sep}{r['path']}"
        if r["keep_until"] and r["keep_until"]<today:row["expired"]=True
        row["local"]="missing" if not os.path.isfile(p) else "present" if not verify else "match" if stream_hash(Path(p))=={"size":r["size"],"sha256":r["sha256"]} else "changed"
        count[row["local"]]+=1;rows.append(row)
    status="changed" if count["changed"] else "incomplete" if count["missing"] else "ok" if verify else "listed"
    return {"status":status,"counts":count,"missing_without_stored_copy":[r["id"] for r in rows if r["local"]=="missing" and not r["stored"]],"artifacts":rows,"total_bytes":sum(r["size"] for r in rows),
            "scope":"ok means that every local file was read and matches; listed means that nothing was read. A stored copy is only what the register says; transfer-run checks it. Expired files are only marked. Nothing is deleted."}

def plan(root,dest,ids,*,authorized,max_bytes=10*1024*MIB):
    """What would be copied, how much, and at what cost. Nothing is copied."""
    if not authorized:raise ValueError("Explicit authorization required")
    from .policy import allow
    dest=allow(root,stores.place(dest))
    if type(max_bytes) is not int or not 0<max_bytes<=MAX_BYTES:raise ValueError("Invalid size limit")
    root=_root(root);d=_load(root);project=d["project_id"];rows={r["id"]:r for r in d["items"]};ids=list(dict.fromkeys(ids))
    if not ids or set(ids)-set(rows):raise ValueError("Choose recorded artifacts by ID")
    store=open_store(dest,project,root)
    files=[{k:rows[i][k] for k in ("id","path","size","sha256")} for i in ids]
    for f in files:
        _,p=_inside(root,f["path"])
        if not p.is_file() or p.stat().st_size!=f["size"]:raise ValueError(f"{f['id']} is missing or changed; record it again")
    todo=[f for f in files if not store.has(f["sha256"],f["size"])];total=sum(f["size"] for f in todo)
    if total>max_bytes:raise ValueError(f"The plan needs {total} bytes, more than the limit of {max_bytes}")
    store.room(total)
    p={"schema_version":1,"kind":"transfer-plan","project_id":project,"destination":{**store.describe(),"store_id":store.id},"files":files,"to_copy":[f["id"] for f in todo],"bytes_to_copy":total,"already_stored":len(files)-len(todo),"part_bytes":stores.PART,"parts":sum(_parts(f["size"]) for f in todo),"max_bytes":max_bytes,"cost":store.cost}
    p["plan_id"]=digest_object(p);rel=f"private/transfers/{p['plan_id'][:16]}.json";_,where=_inside(root,rel)
    if not where.exists():_write(root,where,p)
    return {"status":"planned","plan":rel,"leaves_this_computer":store.remote,"private_files":sum(rows[i]["sensitivity"]=="private" for i in ids),**{k:p[k] for k in ("plan_id","files","to_copy","bytes_to_copy","already_stored","parts","cost")}}

def _check_plan(p,items):
    """Every field, also against the register and against each other. The hash only finds damage: anyone can compute a new one."""
    def fail(why="Unsupported or inconsistent plan; make a new one"):raise ValueError(why)
    whole=lambda v,low,high:type(v) is int and low<=v<=high
    if not isinstance(p,dict) or set(p)!={"schema_version","kind","project_id","destination","files","to_copy","bytes_to_copy","already_stored","part_bytes","parts","max_bytes","cost","plan_id"}:fail()
    if p["plan_id"]!=digest_object({k:v for k,v in p.items() if k!="plan_id"}):fail("The plan was changed; make a new one")
    d=p["destination"];c=p["cost"];files=p["files"]
    if type(p["schema_version"]) is not int or p["schema_version"]!=1 or p["kind"]!="transfer-plan" or not whole(p["max_bytes"],1,MAX_BYTES) or not whole(p["part_bytes"],stores.PART,stores.PART):fail()
    if not isinstance(d,dict) or set(d)!={"type","path","store_id"} or d["type"] not in ("folder","drive"):fail()
    kind=stores.provider(d["type"])
    if not isinstance(c,dict) or c!=kind.cost or any(type(c[k]) is not int for k in ("estimate","limit")):fail()
    if not isinstance(d["path"],str) or not 0<len(d["path"])<=4096 or not kind.valid(d["path"]) or not (d["store_id"] is None or isinstance(d["store_id"],str) and _ID.fullmatch(d["store_id"])):fail()
    if not isinstance(files,list) or not 1<=len(files)<=MAX_ITEMS or any(not isinstance(f,dict) or set(f)!={"id","path","size","sha256"} or not isinstance(f["id"],str) for f in files):fail()
    known={r["id"]:r for r in items};ids=[f["id"] for f in files];todo=p["to_copy"]
    if any(i not in known for i in ids) or any(type(f["size"]) is not int or f!={k:known[f["id"]][k] for k in f} for f in files):fail("The artifact register changed; make a new plan")
    if len(set(ids))!=len(ids) or not isinstance(todo,list) or todo!=[i for i in ids if i in todo]:fail()
    sizes=[known[i]["size"] for i in todo]
    if not whole(p["bytes_to_copy"],sum(sizes),sum(sizes)) or sum(sizes)>p["max_bytes"] or not whole(p["parts"],sum(map(_parts,sizes)),sum(map(_parts,sizes))) or not whole(p["already_stored"],len(ids)-len(todo),len(ids)-len(todo)):fail()

def run(root,plan_path,*,authorized,max_parts=None,budget=None):
    """Carry out a plan. Running it again continues after the last good part."""
    if not authorized:raise ValueError("Explicit authorization required")
    if max_parts is not None and (type(max_parts) is not int or max_parts<1):raise ValueError("Use at least one part")
    root=_root(root);rel,where=_inside(root,plan_path);p=load_object(where,16*MIB);items=_load(root)["items"];_check_plan(p,items);project=ledger(root)["project_id"]
    if rel!=f"private/transfers/{p['plan_id'][:16]}.json":raise ValueError("Use the plan file in private/transfers that transfer-plan wrote")
    if p["project_id"]!=project:raise ValueError("The plan belongs to a different project")
    from .policy import allow
    store=open_store(allow(root,p["destination"]),project,root);done=[];left=[];copied=kept=0;budget=[max_parts] if budget is None else budget
    with store.lock():
        # Look again under the lock. Everything is checked before the first write, because the store can differ from the time of the plan.
        store.open()
        if p["destination"]["store_id"] is not None and store.id!=p["destination"]["store_id"]:raise ValueError("The destination is not the store in the plan")
        todo=[f for f in p["files"] if not store.has(f["sha256"],f["size"])];need=0
        if {f["id"] for f in todo}-set(p["to_copy"]) or sum(f["size"] for f in todo)>p["max_bytes"]:raise ValueError("More files are missing from the store than this plan allows; make a new plan")
        for f in p["files"]:
            if f not in todo:
                if not store.verify(f["sha256"],f["size"]):raise ValueError(f"The stored copy of {f['id']} is damaged or was moved; look at it in the store, and remove it by hand if it is damaged")
                done.append(f["id"])
                if f["id"] in p["to_copy"]:stores._tell(budget,f["sha256"],f["size"])  # an earlier try of this plan sent it
                continue
            _,source=_inside(root,f["path"])
            if not source.is_file() or source.stat().st_size!=f["size"]:raise ValueError(f"{f['id']} is missing or changed; record it again")
            need+=f["size"]-store.pending(f["sha256"],f["size"])
        store.room(need);store.begin()
        for f in todo:
            ok,c,k=store.put(root/f["path"],f["sha256"],f["size"],budget);copied+=c;kept+=k;(done if ok else left).append(f["id"])
        if not left:store.receipt(p["plan_id"][:32],{"schema_version":1,"kind":"transfer-receipt","plan_id":p["plan_id"],"project_id":project,"store_id":store.id,"files":[{k:f[k] for k in ("id","size","sha256")} for f in p["files"]]})
        if done:
            # Files that another computer stored stay in the list.
            own=[{k:r[k] for k in ("id","path","size","sha256","kind","origin","sensitivity")} for r in items if r["id"] in done or store.id in r["stored"]];ids={r["id"] for r in items};old=store.current("manifest") if store.remote else None
            own+=[f for f in (old or {}).get("files",[]) if isinstance(f,dict) and f.get("id") not in ids]
            store.manifest({"schema_version":1,"kind":"store-manifest","project_id":project,**{k:ledger(root)[k] for k in ("slug","title")},"store_id":store.id,"files":own})
    with _lock(root):
        d=_load(root)
        for r in d["items"]:
            if r["id"] in done and store.id not in r["stored"]:r["stored"].append(store.id)
        _write(root,root/REGISTER,d)
    return {"status":"paused" if left else "complete","store_id":store.id,"stored":done,"remaining":left,"parts_copied":copied,"parts_kept":kept,"cost":0}

def fetch(root,dest,ident,out=None,*,authorized,max_parts=None,budget=None):
    """Bring one stored file back to a new path below inputs/ or runs/, by default into the managed cache."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);d=_load(root);r=next((r for r in d["items"] if r["id"]==ident),None)
    if r is None:raise ValueError("Unknown artifact")
    if out is None:
        from .cache import cached
        out=cached(r)
    rel,final=_file(root,out)
    from .policy import allow
    store=open_store(allow(root,stores.place(dest)),d["project_id"],None)
    if store.id is None or not store.has(r["sha256"],r["size"]):raise ValueError("The store does not have this artifact")
    # A download can take long. The lock of the project would hold up everything else in it.
    with store.lock() if store.remote else _lock(root):
        if final.exists():raise ValueError("Use a new path below inputs/ or runs/")
        _,partial=_inside(root,"private/partial");_room(root,r["size"]-_pending(partial,r["sha256"],r["size"]));ok,copied,kept=store.get(r["sha256"],r["size"],root,final,partial,[max_parts] if budget is None else budget)
    return {"status":"restored" if ok else "paused","id":ident,"path":rel,"size":r["size"],"sha256":r["sha256"],"parts_copied":copied,"parts_kept":kept}

def _name(text):
    """A file name that Windows and Linux accept."""
    name=re.sub(r'[\x00-\x1f<>:"/\\|?*]',"_",text).strip(" .")[-120:] or "file"
    return "_"+name if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?",name) else name
def take(root,part,name,*,authorized,origin):
    """Move a finished file of private/partial into inputs/ and record it. A file that is already there is not kept twice."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);h=stream_hash(part);known=next((r for r in _load(root)["items"] if r["sha256"]==h["sha256"]),None)
    if known and (root/known["path"]).is_file():Path(part).unlink();return {"status":"unchanged","id":known["id"],"path":known["path"],"size":known["size"]}
    rel=known["path"] if known else f"inputs/{_name(name)}";_,p=_file(root,rel)
    if p.exists():rel=f"inputs/{h['sha256'][:12]}-{_name(name)}";_,p=_file(root,rel)
    _make(root,p.parent);os.replace(part,p);return add(root,rel,authorized=True,origin=origin)

def bring(root,source,*,authorized,sensitivity="private",origin=None):
    """Copy a file into inputs/ of the project and record it. The original stays where it is and is never changed."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);source=Path(source)
    if is_link(source) or not source.is_file():raise ValueError("Expected a regular file, not a link")
    h=stream_hash(source);known=next((r for r in _load(root)["items"] if r["sha256"]==h["sha256"]),None)
    if known and (root/known["path"]).is_file():return {"status":"unchanged","id":known["id"],"path":known["path"],"size":known["size"]}
    name=_name(source.name)
    if shutil.disk_usage(root).free<h["size"]+256*MIB:raise ValueError("Not enough free disk space for the copy")
    rel=known["path"] if known else f"inputs/{name}";_,p=_file(root,rel)
    if p.exists():rel=f"inputs/{h['sha256'][:12]}-{name}";_,p=_file(root,rel)
    _make(root,p.parent);tmp=p.with_name(f".{uuid.uuid4().hex}.part")
    try:
        shutil.copyfile(source,tmp)
        if stream_hash(tmp)!=h:raise ValueError("The file changed while it was copied")
        os.replace(tmp,p)
    finally:tmp.unlink(missing_ok=True)
    return add(root,rel,authorized=True,origin=origin or "Chosen by the user: "+"".join(c if c.isprintable() else "_" for c in source.name)[-200:],sensitivity=sensitivity)
