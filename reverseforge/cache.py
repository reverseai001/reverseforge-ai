"""Remove local copies that a private store also has, so that work fits on a small disk.

Only two places are managed: runs/cache/, where fetched copies go, and runs/jobs/, where results of jobs are. Files in
inputs/ and everything else are never touched. Nothing is removed by itself: a preview shows the exact list, and only that
list can be approved. A file is removed only after its stored copy was checked now.
"""
import os
import re
import time
import uuid
from datetime import date
from .artifacts import _inside,_load
from .evidence import is_link,load_object
from .largefiles import MIB,stream_hash
from .projects import _lock,_root
from .stores import _write,open_store,place

PINS="private/pins.json"
_PIN=re.compile("A-[0-9a-f]{16}|J-[0-9a-f]{24}")
BUSY="a waiting or running job reads it"

def cached(row):
    """Path of a fetched copy of a recorded file."""
    return f"runs/cache/{row['id']}/{row['path'].rsplit('/',1)[-1]}"

def _managed(root,items):
    """Every managed file that is there: (register row, relative path, path)."""
    out=[]
    for r in items:
        for rel in dict.fromkeys((cached(r),*([r["path"]] if r["kind"]=="derived" and re.match(r"runs/jobs/J-[0-9a-f]{24}/out/.",r["path"]) else []))):
            p=_inside(root,rel)[1]
            if p.is_file():out.append((r,rel,p))
    # The register names a content once. A recorded result can have it in more places.
    from .worker import check_record
    rows={r["id"]:r for r in items};seen={rel for _,rel,_ in out}
    for r in items:
        m=re.fullmatch(r"runs/jobs/(J-[0-9a-f]{24})/job\.json",r["path"])
        if not m or r["kind"]!="derived":continue
        try:files=check_record(load_object(_inside(root,r["path"])[1],64*MIB),m[1])
        except (ValueError,OSError,KeyError,TypeError):continue
        for f in files:
            rel=f"runs/jobs/{m[1]}/out/{f['path']}";row=rows.get("A-"+f["sha256"][:16])
            if row and row["sha256"]==f["sha256"] and row["size"]==f["size"] and rel not in seen and (p:=_inside(root,rel)[1]).is_file():seen.add(rel);out.append((row,rel,p))
    return out

def _in_use(root):
    """Files that a waiting or running job reads, for the preview and to skip slow checks."""
    from . import jobs
    if not (root/jobs.QUEUE).is_file():return set()
    q=jobs.Queue(root);return q.pinned()|{x["path"] for state in ("queued","running") for j in q.list(state) for x in q.show(j["job_id"])["spec"]["inputs"]}

def _remove(root,rel,p,first):
    """Last look and removal in one step that no job can enter. Returns a reason if the file stays."""
    from .jobs import Queue
    why=[]
    def action():
        now=p.stat()
        if is_link(p) or (now.st_ino,now.st_size,now.st_mtime_ns)!=(first.st_ino,first.st_size,first.st_mtime_ns):why.append("it changed during the check")
        else:p.unlink()
    try:return (why[0] if why else None) if Queue(root).unless_used(rel,action) else BUSY
    except OSError as e:return "it could not be removed: "+type(e).__name__

def used(root):
    """Bytes of fetched copies and results on this disk, recorded or not."""
    total=0
    for top in ("runs/cache","runs/jobs"):
        at=_inside(root,top)[1]
        for folder,ds,fs in os.walk(at) if at.is_dir() else ():
            ds[:]=[d for d in ds if not is_link(os.path.join(folder,d))]
            for f in fs:
                try:total+=os.lstat(os.path.join(folder,f)).st_size
                except OSError:pass
    return total

def pins(root):
    """Artifacts and jobs that the owner wants to keep here."""
    p=_inside(root,PINS)[1]
    if not p.exists():return []
    d=load_object(p,MIB)
    if set(d)!={"schema_version","project_id","pinned"} or d["schema_version"]!=1 or d["project_id"]!=_load(root)["project_id"] or not isinstance(d["pinned"],list) or any(not isinstance(x,str) or not _PIN.fullmatch(x) for x in d["pinned"]):raise ValueError("Invalid list of pinned files")
    return d["pinned"]

def pin(root,ident,*,authorized,off=False):
    """Protect a recorded file or the whole result of a job from every cleanup."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root)
    if not isinstance(ident,str) or not _PIN.fullmatch(ident):raise ValueError("Use the ID of an artifact or of a job")
    with _lock(root):
        d=_load(root);now=pins(root)
        if not off and ident[0]=="A" and ident not in {r["id"] for r in d["items"]} or not off and ident[0]=="J" and not _inside(root,f"runs/jobs/{ident}")[1].is_dir():raise ValueError("Unknown artifact or result")
        now=sorted(set(now)-{ident} if off else {*now,ident});_write(root,_inside(root,PINS)[1],{"schema_version":1,"project_id":d["project_id"],"pinned":now})
    return {"pinned":now}

def _why(r,rel,p,store,busy,pinned):
    """Reason to keep a file, or None. The stored copy is checked last, because that asks the store."""
    if rel in busy:return BUSY
    if r["id"] in pinned or rel.startswith("runs/jobs/") and rel.split("/")[2] in pinned:return "it is pinned"
    if r["keep_until"] and r["keep_until"]>=date.today().isoformat():return "it is to be kept until "+r["keep_until"]
    if p.stat().st_size!=r["size"] or stream_hash(p)!={"size":r["size"],"sha256":r["sha256"]}:return "it differs from the register"
    if store.id is None or not store.has(r["sha256"],r["size"]) or not store.verify(r["sha256"],r["size"]):return "the store has no intact copy"
    return None

def preview(root,store,*,max_bytes,authorized):
    """What would be removed to get below max_bytes, oldest first. Nothing is removed. The list gets a code to approve."""
    if not authorized:raise ValueError("Explicit authorization required")
    if type(max_bytes) is not int or max_bytes<0:raise ValueError("Invalid size limit")
    from .policy import allow
    root=_root(root);chosen=[];kept=[];where=allow(root,place(store));code=None
    with _lock(root):
        d=_load(root);rows=_managed(root,d["items"]);total=before=sum(p.stat().st_size for _,_,p in rows)
        if total>max_bytes:
            s=open_store(where,d["project_id"],root);busy=_in_use(root);pinned=pins(root)
            for r,rel,p in sorted(rows,key=lambda x:(x[2].stat().st_mtime_ns,x[1])):
                if total<=max_bytes:break
                why=_why(r,rel,p,s,busy,pinned)
                if why:kept.append({"path":rel,"reason":why});continue
                total-=r["size"];chosen.append({"id":r["id"],"path":rel,"size":r["size"],"copy_checked":True})
        if chosen:
            code=uuid.uuid4().hex[:12];_write(root,_inside(root,f"private/cleanups/{code}.json")[1],{"schema_version":1,"project_id":d["project_id"],"place":where,"made":int(time.time()),"files":[{k:f[k] for k in ("id","path","size")} for f in chosen]})
    return {"status":"needs_approval" if chosen else "over_limit" if total>max_bytes else "ok","approve":code,"bytes_before":before,"bytes_after":total,"limit":max_bytes,"would_remove":chosen,"kept":kept,"note":"Nothing was removed. The code is good for this list, once, for one day."}

def apply(root,code,*,authorized):
    """Remove the files of an approved preview. Each one is checked again; what no longer fits stays."""
    if not authorized:raise ValueError("Explicit authorization required")
    if not isinstance(code,str) or not re.fullmatch("[0-9a-f]{12}",code):raise ValueError("Use the code that the preview gave")
    from .policy import allow
    root=_root(root);plan=_inside(root,f"private/cleanups/{code}.json")[1];removed=[];kept=[]
    with _lock(root):
        if not plan.is_file():raise ValueError("This approval was used or never existed. Look at a new preview")
        d=load_object(plan,16*MIB);reg=_load(root)
        if set(d)!={"schema_version","project_id","place","made","files"} or d["project_id"]!=reg["project_id"] or type(d["made"]) is not int or not 0<=time.time()-d["made"]<=86400:raise ValueError("This approval is too old. Look at a new preview")
        where=allow(root,d["place"]);s=open_store(where,reg["project_id"],root);os.replace(plan,plan.with_suffix(".used"));busy=_in_use(root);pinned=pins(root);now={rel:(r,p) for r,rel,p in _managed(root,reg["items"])}
        for f in d["files"]:
            r,p=now.get(f["path"],(None,None))
            if r is None or r["id"]!=f["id"] or r["size"]!=f["size"]:kept.append({"path":f["path"],"reason":"it is not the file of the preview any more"});continue
            first=p.stat();why=_why(r,f["path"],p,s,busy,pinned) or _remove(root,f["path"],p,first)
            if why:kept.append({"path":f["path"],"reason":why})
            else:removed.append(f)
    return {"status":"incomplete" if kept else "ok","removed":removed,"kept":kept,"bytes_removed":sum(f["size"] for f in removed),"note":"Bring a file back with transfer-fetch."}
