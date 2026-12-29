"""Work modes of a project: where its jobs run, and how results are kept. What may leave this computer is in policy.py.

local    jobs run only on this computer (default)
cloud    jobs run only on cloud workers; this computer can be off
hybrid   any worker that fits; private files stay here unless share_private is set

Cloud and hybrid need a storage policy that allows Google Drive, and each job asks before its files are sent.
"""
import contextlib
import os
import re
import time
from . import artifacts,cache,filecare,jobs,policy,projects,shared,stores,worker
from .artifacts import _inside,_load
from .evidence import load_object
from .jobs import Queue
from .largefiles import MIB
from .policy import DEFAULT,configure,settings,ticket  # noqa: F401

MAX_FILES=1000  # of one result; the register of a project holds 5000

def connected():
    """Is Google Drive connected on this computer? No request is made."""
    from .drive import connected as record
    try:record();return True
    except ValueError:return False

def _shared(root,log=print):return shared.SharedQueue(root,log)

def save(root,ids,store):
    """Copy recorded files to the store of the project, if it does not have them."""
    size=sum(r["size"] for r in _load(root)["items"] if r["id"] in ids);p=artifacts.plan(root,store,ids,authorized=True,max_bytes=max(1,size));return artifacts.run(root,p["plan"],authorized=True)

def start(root,kind,ids,*,params=None,priority=3,limits=None,approve=None,authorized):
    """Queue a job where the mode of the project says.

    For the shared queue, the first call only says what would go to Google Drive. approve is the code from that answer."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=projects._root(root);s=settings(root);mode=s["mode"];why=None;rows={r["id"]:r for r in _load(root)["items"]}
    if mode=="hybrid":
        if not s["share_private"] and any(rows.get(i,{}).get("sensitivity")=="private" for i in ids):mode="local";why="private files stay on this computer; share_private allows cloud workers to read them"
        elif s["store"]!="gdrive:" or not connected():mode="local";why="Google Drive is not connected yet, so only this computer can do it"
    spec=jobs.describe(root,kind,ids,params=params,mode=mode,limits=limits,share_private=s["share_private"] and mode!="local")
    if mode=="local":return {**Queue(root).submit(spec,priority=priority),"queue":"local","reason":why}
    if not connected():raise ValueError("Cloud mode needs a connected Google Drive. Use drive-connect, or change the mode")
    ids=list(dict.fromkeys(ids));code=ticket("job",projects.status(root)["project_id"],spec["job_id"],ids)
    if approve!=code:
        if approve is not None:raise ValueError("This approval belongs to another job or other files. Look at the new list")
        files=[{**{k:rows[i][k] for k in ("id","path","size","sensitivity")},"stored":bool(rows[i]["stored"])} for i in ids]
        return {"status":"needs_approval","approve":code,"queue":"shared","job_id":spec["job_id"],"reason":None,"upload":{"destination":"gdrive:","files":files,"bytes":sum(f["size"] for f in files if not f["stored"]),"private":sum(f["sensitivity"]=="private" for f in files),"also":"The description, progress and result of the job go through Google Drive too. Everything stays there until you remove it"}}
    stored=save(root,ids,"gdrive:")
    if stored["status"]!="complete":raise ValueError("The files could not be stored completely; try again")
    return {**_shared(root).submit(spec,priority=priority),"queue":"shared","reason":None}

# ---- results and disk

def _results(root):
    base=_inside(root,"runs/jobs")[1]
    return sorted(n for n in os.listdir(base) if re.fullmatch(r"J-[0-9a-f]{24}",n) and os.path.isfile(os.path.join(base,n,"job.json"))) if base.is_dir() else []

def _record(root,job):
    """Check a finished result and record its files. Returns their IDs; job.json comes last, because only then a result is complete."""
    base=f"runs/jobs/{job}";d=worker.check_result(root,job)
    if len(d["files"])>MAX_FILES:raise ValueError(f"more than {MAX_FILES} files; copy this result by hand")
    return list(dict.fromkeys(artifacts.add(root,p,authorized=True,kind="derived",origin=f"Result of {job}")["id"] for p in (*(f"{base}/out/{f['path']}" for f in d["files"] if f["path"] not in filecare.gone(root,job)),base+"/job.json")))

def _open(root,stored,log):
    """Results that are not recorded yet, or not stored: {job: IDs}, and problems."""
    items=_load(root)["items"];done={r["path"] for r in items if r["stored"] or not stored};out={};problems=[]
    for job in _results(root):
        if f"runs/jobs/{job}/job.json" in done:continue
        try:out[job]=_record(root,job)
        except (ValueError,OSError,KeyError,TypeError) as e:problems.append({"job_id":job,"problem":str(e)[:300]});log(f"{job}: not saved: {e}")
    return out,problems

def _send(root,rows,store,problems,log):
    sent=[]
    for job,ids in rows.items():
        try:
            for part in (ids[:-1],ids[-1:]):
                if part and save(root,part,store)["status"]!="complete":raise OSError("the copy is not complete")
            sent.append(job)
        except (ValueError,OSError) as e:problems.append({"job_id":job,"problem":str(e)[:300]});log(f"{job}: not copied: {e}")
    return sent

def keep(root,*,authorized,log=print):
    """Record finished results. Only with sync-keep-local are they also copied to the store. Nothing is removed."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=projects._root(root);s=settings(root);rows,problems=_open(root,False,log);out={"recorded":list(rows),"sent":[],"waiting":None}
    if s["storage"]=="sync-keep-local":
        if s["store"]=="gdrive:" and not connected():out["waiting"]="Google Drive is not connected; results stay on this computer"
        else:rows,more=_open(root,True,log);problems=more;out["sent"]=_send(root,rows,s["store"],problems,log)
    return {"status":"incomplete" if problems else "waiting" if out["waiting"] else "ok",**out,"problems":problems,"disk":disk(root,s)}

def disk(root,s=None):
    """How much of the budget of this project is used. A full budget pauses work; it never removes anything."""
    limit=(s or settings(root))["cache_bytes"];n=cache.used(root);return {"used":n,"limit":limit,"full":n>limit}

def send(root,*,authorized,approve=None,log=print):
    """Copy finished results to the store of the project. The first call only shows the exact files."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=projects._root(root);s=settings(root)
    if s["store"] is None:raise ValueError("This project has no store. Set one with project-mode --storage manual --store gdrive: or the full path of a private folder")
    policy.allow(root,stores.place(s["store"]));rows,problems=_open(root,True,log);items={r["id"]:r for r in _load(root)["items"]};ids=list(dict.fromkeys(i for v in rows.values() for i in v));code=ticket("results",projects.status(root)["project_id"],s["store"],ids)
    if not rows:return {"status":"incomplete" if problems else "nothing_to_send","sent":[],"problems":problems}
    if approve is None:return {"status":"needs_approval","approve":code,"destination":s["store"],"results":list(rows),"files":[{k:items[i][k] for k in ("id","path","size","sensitivity")} for i in ids],"bytes":sum(items[i]["size"] for i in ids),"problems":problems,"note":"Nothing was sent. The files here stay in any case"}
    if approve!=code:raise ValueError("The list changed since it was shown. Look at the new one")
    done=_send(root,rows,s["store"],problems,log);return {"status":"incomplete" if problems else "ok","sent":done,"problems":problems}

def restore(root,job,*,authorized):
    """Bring back the files of a result that a cleanup removed, and check the whole result."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=projects._root(root);s=settings(root);jobs.folder(root,job);base=f"runs/jobs/{job}";p=_inside(root,base+"/job.json")[1]
    if not p.is_file():raise ValueError("This result is not on this computer. For a job of the shared queue, use job-fetch")
    files=worker.check_record(load_object(p,64*MIB),job);away=filecare.gone(root,job);missing=[f for f in files if f["path"] not in away and not _inside(root,f"{base}/out/{f['path']}")[1].exists()]
    if missing:
        if not s["store"]:raise ValueError("Files are missing and the project has no store")
        store=stores.open_store(policy.allow(root,stores.place(s["store"])),projects.status(root)["project_id"],root);partial=_inside(root,"private/partial")[1];stores._room(root,sum(f["size"] for f in missing));stores._make(root,_inside(root,base+"/out")[1])
        with projects._lock(root):
            for f in missing:
                if store.id is None or not store.has(f["sha256"],f["size"]):raise ValueError("The store does not have a file of this result: "+f["path"][:100])
                store.get(f["sha256"],f["size"],root,_inside(root,f"{base}/out/{f['path']}")[1],partial,[None])
    d=worker.check_result(root,job);return {"status":"complete","job_id":job,"restored":len(missing),"files":len(files),"bytes":d["bytes"]}

def collect(root,*,authorized,log=print):
    """Bring the results of finished shared jobs here and record them. What is in Drive stays there."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=projects._root(root);q=_shared(root,log);here=set(_results(root));got=[];problems=[]
    for r in q.list("done"):
        if r["job_id"] in here:continue
        try:q.fetch(r["job_id"]);got.append(r["job_id"])
        except (ValueError,OSError) as e:problems.append({"job_id":r["job_id"],"problem":str(e)[:300]})
    k=keep(root,authorized=True,log=log)
    if got:
        from . import knowledge
        with contextlib.suppress(ValueError,OSError):knowledge.gather(root,authorized=True)  # agents find it only in the index
    return {**k,"status":"incomplete" if problems else k["status"],"fetched":got,"problems":problems+k["problems"]}

# ---- worker on this computer

class Both:
    """The queue of this computer first, then the shared one. Results are recorded before the next job starts, and a full disk budget pauses the work."""
    poll=2
    def __init__(self,root,remote,log):self.root=projects._root(root);self.local=Queue(root);self.remote=remote;self.log=log;self.now=self.local;self.asked=-1e9;self.fresh=True;self.pause=None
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
            try:
                d=keep(self.root,authorized=True,log=self.log)["disk"];self.pause=f"The disk budget of this project is full: {d['used']} of {d['limit']} bytes. Nothing was removed. Raise it with project-mode --cache-bytes, or look at cache-clean" if d["full"] else None
            except (ValueError,OSError) as e:self.log(f"Results could not be recorded now: {e}")
    def claim(self,*a,**kw):
        self.tidy()
        if self.pause:self.log(self.pause);return None
        c=self.local.claim(*a,**kw);self.now=self.local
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
    q=Both(root,remote,log);r=worker.work(root,location="local",authorized=True,log=log,queue=q,**limits)
    return {**r,"status":"paused" if r["ended"]=="paused" and r["status"]=="ok" else r["status"],"reason":q.pause}

def overview(root,*,online=False):
    """Mode, jobs, results and workers of a project in one answer."""
    root=projects._root(root);s=settings(root);q=Queue(root);p=projects.status(root);n={}
    for j in q.list():n[j["state"]]=n.get(j["state"],0)+1
    items=_load(root)["items"];r={"project_id":p["project_id"],"title":p["title"],"slug":p["slug"],"settings":s,"notice":policy.notice(root),"drive_connected":connected(),"files":len(items),"bytes":sum(x["size"] for x in items),"stored_bytes":sum(x["size"] for x in items if x["stored"]),"cache_bytes":cache.used(root),"local_jobs":n,"results":len(_results(root)),"shared":None}
    if online and r["drive_connected"] and s["storage"]!="local-only":
        try:x=_shared(root);r["shared"]={"jobs":x.list(),"workers":[{**{k:w[k] for k in ("id","location","on")},"os":w["caps"]["os"],"tools":w["caps"]["tools"]} for w in x.workers()]}
        except (ValueError,OSError) as e:r["shared"]={"problem":str(e)}
    return r
