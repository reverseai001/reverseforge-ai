"""Work modes of a project: where its jobs run, where results are kept, and how much may stay on this disk.

local    jobs run only on this computer; nothing leaves it unless a store is set
cloud    jobs run only on cloud workers; this computer can be off
hybrid   any worker that fits; private files stay here unless share_private is set
"""
import os
import re
import time
from . import artifacts,cache,jobs,projects,shared,stores,worker
from .artifacts import _inside,_load
from .evidence import load_object
from .jobs import MODES,Queue
from .largefiles import MIB

GIB=1024**3
SETTINGS="private/settings.json"
DEFAULT={"mode":"local","store":None,"cache_bytes":20*GIB,"share_private":False}
MAX_FILES=1000  # of one result; the register of a project holds 5000

def settings(root):
    root=projects._root(root);p=_inside(root,SETTINGS)[1]
    if not p.exists():return dict(DEFAULT)
    d=load_object(p,65536)
    if set(d)!={"schema_version","project_id",*DEFAULT} or d["schema_version"]!=1 or d["project_id"]!=projects.status(root)["project_id"]:raise ValueError("Invalid project settings; set them again")
    return _check({k:d[k] for k in DEFAULT})

def _check(s):
    if s["mode"] not in MODES:raise ValueError("Unknown mode. Known: "+", ".join(MODES))
    if type(s["cache_bytes"]) is not int or not 0<=s["cache_bytes"]<=1<<50 or type(s["share_private"]) is not bool:raise ValueError("Invalid project settings")
    if s["store"] is not None:
        if not isinstance(s["store"],str):raise ValueError("Invalid project settings")
        if s["store"]!="gdrive:" and not os.path.isabs(s["store"]):raise ValueError("Use gdrive: or the full path of a private folder as store")
    if s["mode"]=="cloud" and s["store"]!="gdrive:":raise ValueError("Cloud workers get files through Google Drive. Set the store to gdrive: as well")
    return s

def configure(root,**changes):
    """Change some settings. Nothing is uploaded or removed by this."""
    if set(changes)-set(DEFAULT):raise ValueError("Unknown setting")
    root=projects._root(root)
    try:old=settings(root)
    except ValueError:old=dict(DEFAULT)
    s={**old,**changes}
    if changes.get("mode") in ("cloud","hybrid") and s["store"] is None:s["store"]="gdrive:"
    _check(s);stores._write(root,_inside(root,SETTINGS)[1],{"schema_version":1,"project_id":projects.status(root)["project_id"],**s});return s

def connected():
    """Is Google Drive connected on this computer? No request is made."""
    from .drive import connected as record
    try:record();return True
    except ValueError:return False

def _shared(root,log=print):return shared.SharedQueue(root,log)

def save(root,ids,store):
    """Copy recorded files to the store of the project, if it does not have them."""
    size=sum(r["size"] for r in _load(root)["items"] if r["id"] in ids);p=artifacts.plan(root,store,ids,authorized=True,max_bytes=max(1,size));return artifacts.run(root,p["plan"],authorized=True)

def start(root,kind,ids,*,params=None,priority=3,limits=None,authorized):
    """Queue a job where the mode of the project says. Files that a cloud worker needs are stored in Drive first."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=projects._root(root);s=settings(root);mode=s["mode"];why=None
    if mode=="hybrid":
        rows={r["id"]:r for r in _load(root)["items"]}
        if not s["share_private"] and any(rows.get(i,{}).get("sensitivity")=="private" for i in ids):mode="local";why="private files stay on this computer; share_private allows cloud workers to read them"
        elif s["store"]!="gdrive:" or not connected():mode="local";why="Google Drive is not connected yet, so only this computer can do it"
    spec=jobs.describe(root,kind,ids,params=params,mode=mode,limits=limits,share_private=s["share_private"] and mode!="local")
    if mode=="local":return {**Queue(root).submit(spec,priority=priority),"queue":"local","reason":why}
    if not connected():raise ValueError("Cloud mode needs a connected Google Drive. Use drive-connect, or change the mode")
    stored=save(root,list(dict.fromkeys(ids)),"gdrive:")
    if stored["status"]!="complete":raise ValueError("The files could not be stored completely; try again")
    return {**_shared(root).submit(spec,priority=priority),"queue":"shared","reason":None}

# ---- results and disk

def _results(root):
    base=_inside(root,"runs/jobs")[1]
    return sorted(p.name for p in base.iterdir() if re.fullmatch(r"J-[0-9a-f]{24}",p.name) and (p/"job.json").is_file()) if base.is_dir() else []

def keep(root,*,authorized,log=print):
    """Record finished results, copy them to the store, and then bring the local cache below its limit."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=projects._root(root);s=settings(root);items=_load(root)["items"];kept={r["path"] for r in items if r["stored"]} if s["store"] else {r["path"] for r in items};saved=[];problems=[]
    if s["store"]=="gdrive:" and not connected():return {"status":"waiting","reason":"Google Drive is not connected yet; results stay on this computer","saved":[],"problems":[],"cache":None}
    for job in _results(root):
        base=f"runs/jobs/{job}"
        if base+"/job.json" in kept:continue
        try:
            d=worker.check_result(root,job)
            if len(d["files"])>MAX_FILES:raise ValueError(f"more than {MAX_FILES} files; copy this result by hand")
            # job.json comes last: only a complete result counts as saved.
            ids=[artifacts.add(root,p,authorized=True,kind="derived",origin=f"Result of {job}")["id"] for p in (*(f"{base}/out/{f['path']}" for f in d["files"]),base+"/job.json")]
            if s["store"]:
                if ids[:-1]:save(root,list(dict.fromkeys(ids[:-1])),s["store"])
                save(root,ids[-1:],s["store"])
            saved.append(job)
        except (ValueError,OSError,KeyError,TypeError) as e:problems.append({"job_id":job,"problem":str(e)[:300]});log(f"{job}: not saved: {e}")
    c=None
    if s["store"]:
        c=cache.clean(root,s["store"],max_bytes=s["cache_bytes"],authorized=True,apply=True)
        c={**{k:c[k] for k in ("status","bytes_before","bytes_after","limit")},"removed":len(c["removed"]),"kept":len(c["kept"])}
    return {"status":"incomplete" if problems else "ok","saved":saved,"problems":problems,"cache":c}

def restore(root,job,*,authorized):
    """Bring back the files of a result that the cache limit removed, and check the whole result."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=projects._root(root);s=settings(root);jobs.folder(root,job);base=f"runs/jobs/{job}";p=_inside(root,base+"/job.json")[1]
    if not p.is_file():raise ValueError("This result is not on this computer. For a job of the shared queue, use job-fetch")
    files=worker.check_record(load_object(p,64*MIB),job);missing=[f for f in files if not _inside(root,f"{base}/out/{f['path']}")[1].exists()]
    if missing:
        if not s["store"]:raise ValueError("Files are missing and the project has no store")
        store=stores.open_store(stores.place(s["store"]),projects.status(root)["project_id"],root);partial=_inside(root,"private/partial")[1];stores._room(root,sum(f["size"] for f in missing));stores._make(root,_inside(root,base+"/out")[1])
        with projects._lock(root):
            for f in missing:
                if store.id is None or not store.has(f["sha256"],f["size"]):raise ValueError("The store does not have a file of this result: "+f["path"][:100])
                store.get(f["sha256"],f["size"],root,_inside(root,f"{base}/out/{f['path']}")[1],partial,[None])
    d=worker.check_result(root,job);return {"status":"complete","job_id":job,"restored":len(missing),"files":len(files),"bytes":d["bytes"]}

def collect(root,*,authorized,log=print):
    """Bring the results of finished shared jobs here, then save and tidy up."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=projects._root(root);q=_shared(root,log);here=set(_results(root));got=[];problems=[]
    for r in q.list("done"):
        if r["job_id"] in here:continue
        try:q.fetch(r["job_id"]);got.append(r["job_id"])
        except (ValueError,OSError) as e:problems.append({"job_id":r["job_id"],"problem":str(e)[:300]})
    k=keep(root,authorized=True,log=log);return {**k,"status":"incomplete" if problems else k["status"],"fetched":got,"problems":problems+k["problems"]}

# ---- worker on this computer

class Both:
    """The queue of this computer first, then the shared one. Results are saved before the next job starts."""
    poll=2
    def __init__(self,root,remote,log):self.root=projects._root(root);self.local=Queue(root);self.remote=remote;self.log=log;self.now=self.local;self.asked=-1e9;self.fresh=True
    def __getattr__(self,name):
        # Everything about a running job goes to the queue it came from.
        if name not in ("heartbeat","cancelled","prepare","finish","fail","release"):raise AttributeError(name)
        return getattr(self.now,name)
    def seen(self,*a):
        for q in filter(None,(self.local,self.remote)):q.seen(*a)
    def gone(self):
        self.tidy()
        if self.remote:self.remote.gone()
    def tidy(self):
        if self.fresh:
            self.fresh=False
            try:keep(self.root,authorized=True,log=self.log)
            except (ValueError,OSError) as e:self.log(f"Results could not be saved now: {e}")
    def claim(self,*a,**kw):
        self.tidy();c=self.local.claim(*a,**kw);self.now=self.local
        if c is None and self.remote and time.monotonic()-self.asked>=shared.POLL:
            self.asked=time.monotonic();c=self.remote.claim(*a,**kw);self.now=self.remote
            if c:self.asked=-1e9
        self.fresh=c is not None;return c
    def waiting(self,*a,**kw):return [x for q in filter(None,(self.local,self.remote)) for x in q.waiting(*a,**kw)]

def here(root,*,authorized,log=print,**limits):
    """Run the jobs that this computer may do in the mode of the project."""
    if not authorized:raise ValueError("Explicit authorization required")
    s=settings(root);remote=None
    if s["mode"]=="cloud":raise ValueError("In cloud mode, jobs run only on cloud workers. Change the mode to hybrid or local to work on this computer")
    if s["mode"]=="hybrid" and connected():
        try:remote=_shared(root,log)
        except (ValueError,OSError) as e:log(f"Only jobs of this computer now: {e}")
    return worker.work(root,location="local",authorized=True,log=log,queue=Both(root,remote,log),**limits)

def overview(root,*,online=False):
    """Mode, jobs, results and workers of a project in one answer."""
    root=projects._root(root);s=settings(root);q=Queue(root);p=projects.status(root);n={}
    for j in q.list():n[j["state"]]=n.get(j["state"],0)+1
    items=_load(root)["items"];r={"project_id":p["project_id"],"title":p["title"],"slug":p["slug"],"settings":s,"drive_connected":connected(),"files":len(items),"bytes":sum(x["size"] for x in items),"cache_bytes":sum(f.stat().st_size for _,_,f in cache._managed(root,items)),"local_jobs":n,"results":len(_results(root)),"shared":None}
    if online and r["drive_connected"]:
        try:x=_shared(root);r["shared"]={"jobs":x.list(),"workers":[{**{k:w[k] for k in ("id","location","on")},"os":w["caps"]["os"],"tools":w["caps"]["tools"]} for w in x.workers()]}
        except (ValueError,OSError) as e:r["shared"]={"problem":str(e)}
    return r
