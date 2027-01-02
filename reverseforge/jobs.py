"""Jobs for local and cloud workers: a checked description, a private queue and routing.

A job names a type that this engine knows, never a command. The queue is one SQLite file in the private folder of the
project. It serves workers that see the same folder on one computer; it must not be put on a network or cloud drive.
"""
import json
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from . import __version__
from .artifacts import _inside,_load
from .evidence import canonical,digest_object
from .projects import _root,status as ledger

QUEUE="private/queue.db"
MODES=("cloud","local","hybrid")
LOCATIONS=("cloud","local")
STATES=("queued","running","done","failed","cancelled","removed")  # removed: the person removed the result of a finished job
LEASE=60
SEEN=300
GIB=1024**3
LIMITS={"seconds":(10,86400,1800),"output_bytes":(1,1024*GIB,5*GIB),"attempts":(1,10,3)}
_KEYS={"schema_version","kind","project_id","engine","type","params","inputs","mode","share_private","needs","limits","job_id"}

STOPPED="Cancelled"  # what a worker says when the person stopped the job
class LostLease(Exception):
    """Another worker owns this job now, or it was closed."""

def _now():return time.time()
def _times(events,state):
    """Seconds in the queue and at work, of the last attempt: {waited, worked}. What did not happen is None; what goes on counts until now."""
    into=began=ended=None
    for e in events:
        if e["event"] in ("submitted","requeued","released","queued again"):into,began,ended=e["at"],None,None
        elif e["event"]=="started":began,ended=e["at"],None
        elif e["event"] in ("done","failed","cancelled"):ended=e["at"]
    now=_now();wait=None if into is None else (began or ended or (now if state=="queued" else None));work=None if began is None else ended or (now if state=="running" else None)
    return {"waited":None if wait is None else round(max(0,wait-into),3),"worked":None if work is None else round(max(0,work-began),3)}

def _runs(events):
    """The times that a person asked for the job, each with the attempts that the queue made by itself: [{number, asked, attempts:[{number, began, ended, end, where, resumed, detail}]}]."""
    out=[]
    for e in events:
        what,detail=e["event"],e["detail"]
        if what in ("submitted","queued again") or not out:out.append({"number":len(out)+1,"asked":e["at"],"attempts":[]})
        tries=out[-1]["attempts"]
        if what=="started":
            m=re.match(r"attempt (\d+), (\w+) worker",detail);tries.append({"number":int(m[1]) if m else len(tries)+1,"began":e["at"],"ended":None,"end":None,"where":m[2] if m else None,"resumed":RESUMED in detail,"detail":""})
        elif what in ("done","failed","cancelled","requeued","released") and tries and tries[-1]["ended"] is None:tries[-1].update(ended=e["at"],end=what,detail=detail)
    return out
RESUMED="from its last checkpoint"

# ---- description

def describe(root,kind,ids,*,params=None,mode="hybrid",limits=None,share_private=False):
    """A checked job for recorded artifacts. Its ID depends on everything that can change the result."""
    from .worker import TYPES
    root=_root(root)
    if kind not in TYPES:raise ValueError("Unknown job type. Known: "+", ".join(sorted(TYPES)))
    if mode not in MODES:raise ValueError("Unknown mode")
    register=_load(root);rows={r["id"]:r for r in register["items"]};ids=list(dict.fromkeys(ids))
    if not 1<=len(ids)<=1000 or set(ids)-set(rows):raise ValueError("Choose 1 to 1000 recorded artifacts by ID")
    params=TYPES[kind].check(params or {},[rows[i] for i in ids]);private=[i for i in ids if rows[i]["sensitivity"]=="private"]
    if mode!="local" and private and share_private is not True:raise ValueError("These artifacts are private, and this mode lets a cloud worker read them. Use --mode local, or confirm with --share-private: "+", ".join(private[:5]))
    chosen={k:v[2] for k,v in LIMITS.items()}
    for k,v in (limits or {}).items():
        if k not in LIMITS or type(v) is not int or not LIMITS[k][0]<=v<=LIMITS[k][1]:raise ValueError("Invalid limit: "+str(k)[:40])
        chosen[k]=v
    spec={"schema_version":1,"kind":"job","project_id":register["project_id"],"engine":__version__,"type":kind,"params":params,"inputs":[{k:rows[i][k] for k in ("id","path","size","sha256")} for i in ids],
          "mode":mode,"share_private":bool(share_private),"needs":TYPES[kind].needs(params,[rows[i] for i in ids]),"limits":{**chosen,"cost":0}}
    spec["job_id"]="J-"+digest_object(spec)[:24];return spec

def _rank(v):return tuple(int(x) for x in re.findall(r"\d+",v)[:3]) if isinstance(v,str) else ()
def check(root,spec,older=False):
    """Build the job again from its choices and compare. An edited queue cannot widen a job this way.

    older: a job that waited while the Studio was updated. This engine reads its choices as its own, and returns what it will do."""
    if not isinstance(spec,dict) or set(spec)!=_KEYS or not isinstance(spec["inputs"],list) or not isinstance(spec["limits"],dict) or any(not isinstance(x,dict) for x in spec["inputs"]):raise ValueError("Invalid job")
    old=spec["engine"]!=__version__
    if old and not (older and 0<len(_rank(spec["engine"])) and _rank(spec["engine"])<=_rank(__version__)):raise ValueError(f"The job was made for engine {str(spec['engine'])[:20]}")
    if old and spec["job_id"]!="J-"+digest_object({k:v for k,v in spec.items() if k!="job_id"})[:24]:raise ValueError("The job does not match its artifacts or was changed; submit it again")
    again=describe(root,spec["type"],[x.get("id") for x in spec["inputs"]],params=spec["params"],mode=spec["mode"],limits={k:v for k,v in spec["limits"].items() if k!="cost"},share_private=spec["share_private"])
    if old:
        again={**again,"engine":spec["engine"],"job_id":spec["job_id"]}  # what it needs and what is new in its choices come from this engine
        if canonical({**again,"needs":0,"params":{k:v for k,v in again["params"].items() if k in spec["params"]}})!=canonical({**spec,"needs":0}):raise ValueError("An older version of the Studio made this job, and this one reads it differently. Start it again")
        return again
    if canonical(again)!=canonical(spec):raise ValueError("The job does not match its artifacts or was changed; submit it again")
    return spec

# ---- routing

def why_not(spec,caps,location,*,disk_free=None,reserve=0):
    """Reasons why a worker cannot take a job; empty if it can."""
    n=spec["needs"];out=[]
    if spec["mode"]!="hybrid" and spec["mode"]!=location:out.append(f"the job is for {spec['mode']} workers only")
    if caps["engine"]!=spec["engine"]:out.append(f"engine {caps['engine']} instead of {spec['engine']}")
    out+=["missing "+x for x in n["tools"] if x not in caps["tools"]]+["missing Python package "+x for x in n["packages"] if x not in caps["packages"]]
    if n["ram_bytes"] and (caps["ram_bytes"] or 0)<n["ram_bytes"]:out.append("not enough memory")
    if n["vram_bytes"]:
        g=caps.get("gpu_check")
        if not g or not g["usable"]:out.append("no GPU that passed --probe-gpu")
        elif (g["probe"].get("total_bytes") or 0)<n["vram_bytes"]:out.append("not enough GPU memory")
    free=caps["disk_free_bytes"] if disk_free is None else disk_free
    if free<n["disk_bytes"]+reserve:out.append("not enough free disk space")
    return out

def route(root,spec,q=None):
    """Which known workers can take a job. The user's own computer is needed only if no cloud worker fits."""
    q=q or Queue(root);rows=[]
    for w in q.workers():rows.append({"worker":w["id"],"location":w["location"],"recent":_now()-w["seen"]<=SEEN,"reasons":why_not(spec,w["caps"],w["location"])})
    able=[r for r in rows if not r["reasons"]];able.sort(key=lambda r:(not r["recent"],r["location"]!="cloud"))
    return {"can_run":[{k:r[k] for k in ("worker","location","recent")} for r in able],"cannot_run":[r for r in rows if r["reasons"]],"best":able[0]["worker"] if able else None,
            "needs_own_computer":spec["mode"]=="local" or bool(able) and all(r["location"]=="local" for r in able),"scope":"Based on workers that have run on this queue. The first free worker that fits takes the job."}

# ---- queue

_SCHEMA='''
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,spec TEXT NOT NULL,state TEXT NOT NULL,priority INTEGER NOT NULL,attempt INTEGER NOT NULL DEFAULT 0,lease TEXT,worker TEXT,expires REAL,cancel INTEGER NOT NULL DEFAULT 0,progress TEXT,error TEXT,created REAL NOT NULL,updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS workers(id TEXT PRIMARY KEY,location TEXT NOT NULL,caps TEXT NOT NULL,seen REAL NOT NULL);
CREATE TABLE IF NOT EXISTS events(n INTEGER PRIMARY KEY AUTOINCREMENT,job TEXT NOT NULL,at REAL NOT NULL,event TEXT NOT NULL,detail TEXT NOT NULL);
'''

class Full(ValueError):pass  # too many jobs wait

def _nets(p):
    """The AI models that a job was asked to use, or that it uses none, so that no list has to guess it from the backend."""
    if "backend" not in p:return {}
    return {"ai":False} if p["backend"]=="lanczos" else {"ai":True,"models":p.get("models") or [p.get("model") or "x4plus"]}

class Queue:
    """submit, claim, heartbeat, finish, fail, release, cancel, retry. shared.py has the same for several computers."""
    poll=2
    def __init__(self,root):
        self.root=_root(root);self.project=ledger(self.root)["project_id"];_,self.path=_inside(self.root,QUEUE);self.path.parent.mkdir(mode=0o700,exist_ok=True)
        with self._tx() as c:
            row=c.execute("SELECT value FROM meta WHERE key='project'").fetchone()
            if row is None:c.executemany("INSERT INTO meta VALUES(?,?)",(("project",self.project),("schema","1")))
            elif row[0]!=self.project:raise ValueError("This queue belongs to a different project")
            elif c.execute("SELECT value FROM meta WHERE key='schema'").fetchone()[0]!="1":raise ValueError("Unsupported queue version")
    @contextmanager
    def _tx(self):
        c=sqlite3.connect(self.path,timeout=30,isolation_level=None);c.row_factory=sqlite3.Row
        try:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE name='events'").fetchone():c.executescript(_SCHEMA)
            c.execute("BEGIN IMMEDIATE")
            try:yield c
            except BaseException:c.execute("ROLLBACK");raise
            c.execute("COMMIT")
        except sqlite3.DatabaseError as e:raise ValueError("The queue cannot be used: "+str(e)) from None
        finally:c.close()
    def _event(self,c,job,event,detail=""):
        c.execute("INSERT INTO events(job,at,event,detail) VALUES(?,?,?,?)",(job,_now(),event,detail[:500]))
    def _set(self,c,job,event,detail="",**values):
        if values.get("state")=="queued":self._away(c);c.execute("DELETE FROM away WHERE job=?",(job,))
        values["updated"]=_now();c.execute("UPDATE jobs SET "+",".join(k+"=?" for k in values)+" WHERE id=?",(*values.values(),job));self._event(c,job,event,detail)
    def submit(self,spec,*,priority=3,most_waiting=None):
        """Add a job once. With most_waiting, a new job is refused if that many wait already; look and insert are one step."""
        if type(priority) is not int or not 1<=priority<=5:raise ValueError("Use a priority from 1 (first) to 5")
        check(self.root,spec)
        with self._tx() as c:
            self._expire(c)
            old=c.execute("SELECT state FROM jobs WHERE id=?",(spec["job_id"],)).fetchone()
            self._away(c);c.execute("DELETE FROM away WHERE job=?",(spec["job_id"],))  # asked for again, so it is in the list again
            if old and old[0]!="removed":return {"status":"unchanged","job_id":spec["job_id"],"state":old[0]}
            if most_waiting is not None and (n:=c.execute("SELECT COUNT(*) FROM jobs WHERE state='queued'").fetchone()[0])>=most_waiting:raise Full(f"{n} jobs are waiting already. The owner has to work on them first")
            self._present(spec)
            if old:self._set(c,spec["job_id"],"queued again","its result had been removed",state="queued",priority=priority,attempt=0,cancel=0,error=None,progress=None);return {"status":"queued","job_id":spec["job_id"],"state":"queued"}
            t=_now();c.execute("INSERT INTO jobs(id,spec,state,priority,created,updated) VALUES(?,?,'queued',?,?,?)",(spec["job_id"],json.dumps(spec,ensure_ascii=False),priority,t,t));self._event(c,spec["job_id"],"submitted")
        return {"status":"queued","job_id":spec["job_id"],"state":"queued"}
    def _present(self,spec):
        """Inside a transaction: a job may only wait for files that are here. unless_used takes the same lock."""
        for x in spec["inputs"]:
            p=_inside(self.root,x["path"])[1]
            if not p.is_file() or p.stat().st_size!=x["size"]:raise ValueError(f"{x['id']} is not here or was changed. If cache-clean removed it, bring it back first: transfer-fetch --id {x['id']} --out {x['path']}")
    def gone(self):pass
    def prepare(self,spec,alive):pass  # the files are here, see _present
    def waiting(self,caps,location,**room):return [{"job_id":s["job_id"],"reasons":why} for s in (self.show(r["job_id"])["spec"] for r in self.list("queued")) if (why:=why_not(s,self._as(s,caps),location,**room))]
    @staticmethod
    def _as(spec,caps):return {**caps,"engine":spec["engine"]} if caps["engine"]==__version__ and 0<len(_rank(spec["engine"])) and _rank(spec["engine"])<=_rank(__version__) else caps  # this engine does the jobs of older ones too
    def unless_used(self,path,action):
        """Run a quick action, such as removing a file, only if no waiting or running job reads the path.

        No job can be submitted, repeated or claimed in between. Returns whether the action ran."""
        with self._tx() as c:
            if path in self._pins(c) or any(x["path"]==path for r in c.execute("SELECT spec FROM jobs WHERE state IN ('queued','running')") for x in json.loads(r["spec"])["inputs"]):return False
            action();return True
    def drop_result(self,job,prefix,action,whole=True):
        """Move the result of a finished job away, in one step that no job can enter. Returns whether that was done.

        With whole=False only some of its files go, and the job stays finished."""
        with self._tx() as c:
            r=c.execute("SELECT state FROM jobs WHERE id=?",(job,)).fetchone();used=self._pins(c)|{x["path"] for s in c.execute("SELECT spec FROM jobs WHERE state IN ('queued','running')") for x in json.loads(s["spec"])["inputs"]}
            if r and r["state"] in ("queued","running") or any(x.startswith(prefix) for x in used):return False
            action()
            if r and r["state"]=="done":self._set(c,job,"result removed","by the person",state="removed") if whole else self._event(c,job,"textures removed","by the person")
            return True
    def _pins(self,c):
        c.execute("CREATE TABLE IF NOT EXISTS pins(path TEXT NOT NULL,owner TEXT NOT NULL,until REAL NOT NULL)");c.execute("DELETE FROM pins WHERE until<?",(_now(),));return {r[0] for r in c.execute("SELECT path FROM pins")}
    def pinned(self):
        with self._tx() as c:return self._pins(c)
    def pin(self,owner,paths,seconds):
        """Keep files from cache-clean while a job of the shared queue reads them here. Ends by itself after a crash."""
        with self._tx() as c:self._pins(c);c.executemany("INSERT INTO pins VALUES(?,?,?)",[(p,owner,_now()+seconds) for p in paths])
    def unpin(self,owner):
        with self._tx() as c:self._pins(c);c.execute("DELETE FROM pins WHERE owner=?",(owner,))
    def seen(self,worker,location,caps):
        with self._tx() as c:c.execute("INSERT INTO workers VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET location=excluded.location,caps=excluded.caps,seen=excluded.seen",(worker,location,json.dumps(caps),_now()))
    def workers(self):
        with self._tx() as c:return [{"id":r["id"],"location":r["location"],"caps":json.loads(r["caps"]),"seen":r["seen"]} for r in c.execute("SELECT * FROM workers WHERE seen>0 ORDER BY seen DESC LIMIT 100")]
    def forget_workers(self):
        """Take the records of workers that are gone off the list. The rows stay, because the jobs that they did name them. How many."""
        with self._tx() as c:self._expire(c);return c.execute("UPDATE workers SET seen=0 WHERE seen>0 AND seen<? AND id NOT IN (SELECT worker FROM jobs WHERE state='running' AND worker IS NOT NULL)",(_now()-SEEN,)).rowcount
    def _expire(self,c):
        """Jobs of workers that stopped answering go back, are closed, or fail after their last attempt."""
        for r in c.execute("SELECT * FROM jobs WHERE state='running' AND expires<?",(_now(),)).fetchall():
            free={"lease":None,"worker":None,"expires":None}
            if r["cancel"]:self._set(c,r["id"],"cancelled","worker stopped answering",state="cancelled",**free)
            elif r["attempt"]>=json.loads(r["spec"])["limits"]["attempts"]:self._set(c,r["id"],"failed","worker stopped answering",state="failed",error="The worker stopped answering in the last attempt",**free)
            else:self._set(c,r["id"],"requeued","worker stopped answering",state="queued",**free)
    def claim(self,worker,location,caps,*,disk_free=None,reserve=0):
        """The next job this worker can run, with a lease, or None."""
        with self._tx() as c:
            self._expire(c)
            for r in c.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY priority,created,id").fetchall():
                spec=json.loads(r["spec"])
                try:does=check(self.root,spec,older=caps["engine"]==__version__);bad=spec["job_id"]!=r["id"]
                except (ValueError,KeyError,TypeError) as e:
                    if "made for engine" in str(e):continue
                    self._set(c,r["id"],"failed",str(e),state="failed",error=str(e)[:500]);continue
                if bad:self._set(c,r["id"],"failed","wrong ID",state="failed",error="The stored job has another ID");continue
                if why_not(does,self._as(does,caps),location,disk_free=disk_free,reserve=reserve):continue
                lease=uuid.uuid4().hex;self._set(c,r["id"],"started",f"attempt {r['attempt']+1}, {location} worker {worker}"+(", "+RESUMED if self._resumes(r["id"]) else "")+("" if spec["engine"]==__version__ else f", made by engine {spec['engine']}, done by {__version__}"),state="running",attempt=r["attempt"]+1,lease=lease,worker=worker,expires=_now()+LEASE,error=None)
                return {"spec":spec,"lease":lease,"attempt":r["attempt"]+1,"run":1+c.execute("SELECT COUNT(*) FROM events WHERE job=? AND event='queued again'",(r["id"],)).fetchone()[0]}
        return None
    def _resumes(self,job):
        try:return (folder(self.root,job)/"checkpoint.json").is_file()
        except (ValueError,OSError):return False  # the attempt itself says what is wrong with the folder
    def _held(self,c,job,lease):
        r=c.execute("SELECT * FROM jobs WHERE id=?",(job,)).fetchone()
        # An expired lease is over even if nobody else has claimed the job yet.
        if r is None or r["state"]!="running" or r["lease"]!=lease or r["expires"]<_now():raise LostLease(job)
        return r
    def heartbeat(self,job,lease,progress=None):
        """Keep the lease. Returns True if the job should stop because it was cancelled."""
        with self._tx() as c:
            r=self._held(c,job,lease);t=_now();c.execute("UPDATE jobs SET expires=?,updated=?,progress=COALESCE(?,progress) WHERE id=?",(t+LEASE,t,None if progress is None else json.dumps(progress),job))
            c.execute("UPDATE workers SET seen=? WHERE id=?",(t,r["worker"]));return bool(r["cancel"])
    def cancelled(self,job):
        """A quick look without a write lock."""
        c=sqlite3.connect(self.path,timeout=30)
        try:r=c.execute("SELECT cancel FROM jobs WHERE id=?",(job,)).fetchone()
        finally:c.close()
        return bool(r and r[0])
    def finish(self,job,lease,publish):
        """Publish the result and close the job in one step; returns the new state. If the job was cancelled first, nothing is published.

        publish() must be quick and must not leave a partial result."""
        with self._tx() as c:
            if self._held(c,job,lease)["cancel"]:
                self._set(c,job,"cancelled","before publishing",state="cancelled",lease=None,worker=None,expires=None);return "cancelled"
            publish();self._set(c,job,"done",state="done",lease=None,expires=None);return "done"
    def fail(self,job,lease,error,*,again):
        """End an attempt. It is repeated only if that can help and attempts are left."""
        with self._tx() as c:
            r=self._held(c,job,lease);left=again and r["attempt"]<json.loads(r["spec"])["limits"]["attempts"];state="cancelled" if r["cancel"] else "queued" if left else "failed"
            # A stop that was asked for is no error. What else went wrong at that moment stays in the history.
            self._set(c,job,"cancelled" if r["cancel"] else "requeued" if left else "failed","by the person" if r["cancel"] and error==STOPPED else error,state=state,error=None if r["cancel"] else error[:500],lease=None,worker=None,expires=None);return state
    def release(self,job,lease):
        """Give a job back, for example because the computer shuts down. The attempt does not count."""
        with self._tx() as c:
            r=self._held(c,job,lease);self._set(c,job,"released",state="cancelled" if r["cancel"] else "queued",attempt=r["attempt"]-1,lease=None,worker=None,expires=None)
    def cancel(self,job):
        with self._tx() as c:
            self._expire(c)
            r=c.execute("SELECT * FROM jobs WHERE id=?",(job,)).fetchone()
            if r is None:raise ValueError("Unknown job")
            if r["state"]=="queued":self._set(c,job,"cancelled","by the person",state="cancelled");return "cancelled"
            if r["state"]=="running":self._set(c,job,"cancel requested","by the person",cancel=1);return "cancelling"
            return r["state"]
    def retry(self,job):
        """Queue a failed or cancelled job again. It continues from its last checkpoint."""
        with self._tx() as c:
            self._expire(c)
            r=c.execute("SELECT * FROM jobs WHERE id=?",(job,)).fetchone()
            if r is None or r["state"] not in ("failed","cancelled","removed"):raise ValueError("Only failed or cancelled jobs can be repeated")
            self._present(json.loads(r["spec"]))
            self._set(c,job,"queued again",state="queued",attempt=0,cancel=0,error=None,**({"progress":None} if r["state"]=="removed" else {}))
        return "queued"
    def _row(self,r):
        spec=json.loads(r["spec"]);return {"job_id":r["id"],"about":{"count":len(spec["inputs"]),"names":[x["path"].rsplit("/",1)[-1] for x in spec["inputs"][:3]],**{k:spec["params"][k] for k in ("scale","class","format","backend") if k in spec["params"]},**_nets(spec["params"])},"type":spec["type"],"mode":spec["mode"],"state":"cancelling" if r["state"]=="running" and r["cancel"] else r["state"],"priority":r["priority"],"attempt":r["attempt"],"worker":r["worker"],"progress":json.loads(r["progress"]) if r["progress"] else None,"error":None if r["state"]=="cancelled" else r["error"]}  # an older engine wrote the stop of the person as an error
    @staticmethod
    def _away(c):c.execute("CREATE TABLE IF NOT EXISTS away(job TEXT PRIMARY KEY)")
    def put_away(self,ids):
        """Take jobs that ended off the list. One with a result stays known, because its files name it; of the others nothing stays. ({forgotten, hidden}, those that work or wait again)"""
        out={"forgotten":[],"hidden":[]};busy=[]
        with self._tx() as c:
            self._away(c)
            for i in ids:
                r=c.execute("SELECT state FROM jobs WHERE id=?",(i,)).fetchone()
                if r is None:continue
                if r["state"] in ("queued","running"):busy.append(i)
                elif r["state"]=="done":c.execute("INSERT OR IGNORE INTO away VALUES(?)",(i,));out["hidden"].append(i)
                else:
                    for t,k in (("jobs","id"),("events","job"),("away","job")):c.execute(f"DELETE FROM {t} WHERE {k}=?",(i,))
                    out["forgotten"].append(i)
        return out,busy
    def list(self,state=None,away=True):
        """away: also those that the person took off the list."""
        if state is not None and state not in STATES:raise ValueError("Unknown state")
        with self._tx() as c:
            self._expire(c);self._away(c);rows=c.execute("SELECT * FROM jobs "+("" if away else "WHERE id NOT IN (SELECT job FROM away) ")+"ORDER BY created DESC,id LIMIT 1000").fetchall()
            again={r["job"]:r["n"] for r in c.execute("SELECT job,COUNT(*) AS n FROM events WHERE event='queued again' GROUP BY job")};begun={r["job"]:r["at"] for r in c.execute("SELECT job,MAX(at) AS at FROM events WHERE event='started' GROUP BY job")}
            return [{**self._row(r),"run":1+again.get(r["id"],0),"started":begun.get(r["id"]) if r["state"]=="running" else None} for r in rows if state in (None,r["state"])]
    def reading(self):
        """The jobs that wait or work now, those that work first: [{job_id, type, state, files}]. More than one can read the same file."""
        with self._tx() as c:
            self._expire(c);rows=c.execute("SELECT * FROM jobs WHERE state IN ('running','queued') ORDER BY state='queued',created,id LIMIT 1000").fetchall()
        return [{**{k:x[k] for k in ("job_id","type","state")},"files":{i["id"] for i in json.loads(r["spec"])["inputs"]}} for r in rows for x in (self._row(r),)]
    def ended(self,after,most=200):
        """The jobs that ended after a moment, the oldest first, with their files and when their last attempt began."""
        with self._tx() as c:
            rows=c.execute("SELECT j.*,(SELECT MAX(at) FROM events e WHERE e.job=j.id AND e.event='started') AS began FROM jobs j WHERE j.state IN ('done','failed','cancelled') AND j.updated>? ORDER BY j.updated DESC LIMIT ?",(after,most)).fetchall()
        return [{**self._row(r),"ended":r["updated"],"began":r["began"],"files":[x["path"] for x in json.loads(r["spec"])["inputs"]]} for r in reversed(rows)]
    def done_here(self,most=300):
        """The newest jobs that a worker of this computer ended well: (job, when, the tools and packages that it needed)."""
        with self._tx() as c:rows=c.execute("SELECT j.id,j.spec,j.updated FROM jobs j JOIN workers w ON w.id=j.worker WHERE j.state='done' AND w.location='local' ORDER BY j.updated DESC LIMIT ?",(most,)).fetchall()
        return [(r["id"],r["updated"],[*n["tools"],*n["packages"]]) for r in rows for n in (json.loads(r["spec"])["needs"],)]
    def show(self,job):
        with self._tx() as c:
            self._expire(c)
            r=c.execute("SELECT * FROM jobs WHERE id=?",(job,)).fetchone()
            if r is None:raise ValueError("Unknown job")
            past=c.execute("SELECT at,event,detail FROM events WHERE job=? ORDER BY n",(job,)).fetchall()
            return {**self._row(r),"spec":json.loads(r["spec"]),"times":_times(past,r["state"]),"runs":(runs:=_runs(past))[-20:],"run":len(runs) or 1,"events":[{"at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(e["at"])),"event":e["event"],"detail":e["detail"]} for e in c.execute("SELECT * FROM events WHERE job=? ORDER BY n DESC LIMIT 50",(job,))][::-1]}

def folder(root,job):
    if not isinstance(job,str) or not re.fullmatch(r"J-[0-9a-f]{24}",job):raise ValueError("Invalid job ID")
    return _inside(root,"private/jobs/"+job)[1]
