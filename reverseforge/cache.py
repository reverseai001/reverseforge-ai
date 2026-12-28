"""Remove local copies that a private store also has, so that work fits on a small disk.

Only two places are managed: runs/cache/, where fetched copies go, and runs/jobs/, where results of jobs are. Files in
inputs/ and everything else are never touched. A file is removed only after its stored copy was checked now.
"""
import re
from .artifacts import _inside,_load
from .evidence import is_link
from .largefiles import stream_hash
from .projects import _lock,_root
from .stores import open_store,place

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

def clean(root,store,*,max_bytes,authorized,apply=False):
    """Bring the managed files below max_bytes, oldest first. Without apply, only say what would be removed."""
    if not authorized:raise ValueError("Explicit authorization required")
    if type(max_bytes) is not int or max_bytes<0:raise ValueError("Invalid size limit")
    root=_root(root);removed=[];kept=[]
    with _lock(root):
        d=_load(root);rows=_managed(root,d["items"]);total=before=sum(p.stat().st_size for _,_,p in rows)
        if total>max_bytes:
            s=open_store(place(store),d["project_id"],root);busy=_in_use(root)
            for r,rel,p in sorted(rows,key=lambda x:(x[2].stat().st_mtime_ns,x[1])):
                if total<=max_bytes:break
                size=p.stat().st_size;want={"size":r["size"],"sha256":r["sha256"]};first=p.stat()
                why=BUSY if rel in busy else "it differs from the register" if size!=r["size"] or stream_hash(p)!=want else "the store has no intact copy" if s.id is None or not s.has(r["sha256"],r["size"]) or not s.verify(r["sha256"],r["size"]) else None
                if why is None and apply:why=_remove(root,rel,p,first)
                if why:kept.append({"path":rel,"reason":why});continue
                total-=size;removed.append({"id":r["id"],"path":rel,"size":size})
    return {"status":"over_limit" if total>max_bytes else "ok","applied":apply,"bytes_before":before,"bytes_after":total,"limit":max_bytes,"removed" if apply else "would_remove":removed,"kept":kept,"note":"Bring a file back with transfer-fetch."}
