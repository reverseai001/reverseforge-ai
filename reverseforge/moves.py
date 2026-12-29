"""Google Drive for the window: sign in, send, and bring back, one at a time and in the background of the engine.

The rules are the ones of artifacts.py, stores.py and drive.py; this adds only the thread, the progress and the stop. A transfer that
was stopped, failed or was cut off goes on from the last good part, because its plan stays in the project. Nothing is sent without a
plan that the person saw, and nothing in Drive is changed or removed.
"""
import contextlib
import json
import re
import threading
import time
import webbrowser
from . import artifacts,backup,diagnostics,drive,filecare,jobs,policy,projects,stores
from .artifacts import _inside,_load,_root,_write
from .evidence import load_object

LAST="private/transfers/last.json"  # the transfer of this project that the person started last
PLAN=r"private/transfers/[0-9a-f]{16}\.json"
WINDOW=30  # seconds that the speed looks back

class Runner:
    """One long action at a time in a thread of the engine, with facts for the window."""
    PART="drive";BUSY="Google Drive is busy with something else. Wait for it, or stop it first"
    def __init__(self):self.lock=threading.Lock();self.end=threading.Event();self.thread=None;self.now=None;self.seen=[]
    def busy(self):return self.thread is not None and self.thread.is_alive()
    def state(self):
        """What goes on, or how the last one ended. Speed and time are None until they can be known."""
        with self.lock:
            if self.now is None:return {"what":None,"state":"idle"}
            d={k:v for k,v in self.now.items() if k!="_"};active=d["state"] in ("running","stopping");now=time.monotonic();old=[x for x in self.seen if x[0]>=now-WINDOW]
            speed=(old[-1][1]-old[0][1])/(now-old[0][0]) if active and len(old)>1 and now-old[0][0]>1 else None
            return {**d,"speed":int(speed) if speed is not None else None,"seconds_left":int((d["bytes_total"]-d["bytes_done"])/speed) if speed and d.get("bytes_total") else None}
    def stop(self):
        with self.lock:
            if not self.busy():return {"status":"nothing_to_stop"}
            self.end.set();self.now["state"]="stopping";return {"status":"stopping"}
    def close(self):
        self.end.set();t=self.thread
        if t:t.join(3)  # the parts that Google already has stay valid in any case
    def _start(self,what,f,**facts):
        """f gets a function that changes the facts. Its answer is added to them."""
        with self.lock:
            if self.busy():raise ValueError(self.BUSY)
            self.end.clear();self.seen=[];self.now={"what":what,"state":"running","started":int(time.time()),"error":None,**facts}
            self.thread=threading.Thread(target=self._work,args=(what,f,facts.get("project")),daemon=True);self.thread.start()
        return {"status":"started"}
    def _tell(self,**facts):
        with self.lock:self.now.update(facts)
    def _work(self,what,f,project):
        try:
            with diagnostics.operation(f"{self.PART}.{what}",begin="INFO",part=self.PART,project=project) as told:
                try:r=f(self._tell) or {}
                except Exception as e:
                    if not self.end.is_set() or getattr(e,"loud",False):raise
                    r={"state":"stopped"}  # a request that was cut off by the person is no fault
                told.update({"status":r.get("state","done")})
            if r.get("state","done")=="done" and self.now.get("bytes_total") is not None:r["bytes_done"]=self.now["bytes_total"]  # equal files are sent once
            self._tell(**{"state":"done",**r})
        except Exception as e:
            self._tell(state="failed",error=str(e)[:500] if isinstance(e,(ValueError,OSError)) else type(e).__name__)

    def _count(self,n,fresh=False):
        """n bytes are there now. fresh: what was there before is no speed."""
        with self.lock:t=self.now["bytes_total"];self.now["bytes_done"]=n if t is None else min(n,t);self.seen=[*([] if fresh else self.seen[-99:]),(time.monotonic(),n)]

class Moves(Runner):
    # -- sign-in
    def connect(self,client,own,show=None,timeout=600):
        drive.client(client)  # a wrong file is told at once
        def work(tell):
            def open_(url):tell(step="browser",url=None if (show or webbrowser.open)(url) else url)
            r=drive.connect(client,own=own,show=open_,timeout=timeout,stop=self.end,step=lambda s:tell(step=s,url=None));return {"folder":r["folder"],"made_by_app":r["made_by_app"],"step":None}
        return self._start("connect",work,step="start",url=None)
    def disconnect(self):
        if self.busy():raise ValueError(self.BUSY)
        return drive.disconnect()

    # -- transfers
    def _budget(self,base=0):
        """Counts what each file has, also what an earlier try already sent."""
        have={}
        def step(sha,at):
            first=sha not in have;have[sha]=at;self._count(base+sum(have.values()),first)
        return stores.Budget(step,self.end)
    def send(self,root,project,plan):
        root=_root(root)
        if not isinstance(plan,str) or not re.fullmatch(PLAN,plan):raise ValueError("Unknown plan")
        p=load_object(_inside(root,plan)[1],16*stores.MIB);artifacts._check_plan(p,_load(root)["items"]);total=p["bytes_to_copy"];policy.allow(root,p["destination"])
        def work(tell):
            self._note(root,plan,"running")
            try:r=artifacts.run(root,plan,authorized=True,budget=self._budget())
            except BaseException:self._note(root,plan,"stopped" if self.end.is_set() else "failed");raise
            done=r["status"]=="complete";self._note(root,plan,"done" if done else "stopped");return {"state":"done" if done else "stopped","files_done":len(r["stored"])}
        return self._start("send",work,project=project,plan=plan,files_total=len(p["files"]),files_done=0,bytes_total=total,bytes_done=0)
    def fetch(self,root,project,ids):
        """Bring files back to the place that the register names, if nothing is there now."""
        root=_root(root);rows={r["id"]:r for r in _load(root)["items"]};ids=list(dict.fromkeys(ids))
        if not ids or set(ids)-set(rows):raise ValueError("Choose recorded files")
        if any(_inside(root,rows[i]["path"])[1].exists() for i in ids):raise ValueError("A file is already in its place. Nothing here is replaced")
        policy.allow(root,stores.place("gdrive:"));total=sum(rows[i]["size"] for i in ids)
        def work(tell):
            done=base=0
            for i in ids:
                r=artifacts.fetch(root,"gdrive:",i,rows[i]["path"],authorized=True,budget=self._budget(base))
                if r["status"]!="restored":return {"state":"stopped","files_done":done}
                done+=1;base+=rows[i]["size"];tell(files_done=done,bytes_done=base)
            return {"files_done":done}
        return self._start("fetch",work,project=project,files=ids,files_total=len(ids),files_done=0,bytes_total=total,bytes_done=0)
    @staticmethod
    def _note(root,plan,state):_write(root,_inside(root,LAST)[1],{"schema_version":1,"plan":plan,"state":state,"at":int(time.time())})
    def last(self,root,project):
        """The last transfer of this project, if it did not finish and its plan can still be used."""
        try:
            d=load_object(_inside(root,LAST)[1],65536)
            if d["state"]=="done" or not re.fullmatch(PLAN,d["plan"]):return None
            if self.busy() and self.now.get("plan")==d["plan"]:return None
            p=load_object(_inside(root,d["plan"])[1],16*stores.MIB);artifacts._check_plan(p,_load(root)["items"])
            return {"plan":d["plan"],"state":"cut_off" if d["state"]=="running" else d["state"],"at":d["at"],"files":len(p["files"]),"bytes":p["bytes_to_copy"]}
        except (OSError,ValueError,KeyError,TypeError):return None

class Backups(Runner):
    """Backups of whole projects, by the person or by themselves. One at a time."""
    PART="backup";BUSY="Another backup is running. Wait for it, or stop it first"
    def __init__(self):super().__init__();self.quit=threading.Event();self.told={}
    def _budget(self,base=0):
        def step(sha,at):self._count(base+at)
        return stores.Budget(step,self.end)
    def _step(self,tell):
        def step(**k):
            tell(**{x:v for x,v in k.items() if x!="bytes_done"})
            if "bytes_done" in k:self._count(k["bytes_done"],"bytes_total" in k)
        return step
    @staticmethod
    def _facts(**k):return {"phase":"look","files_total":None,"files_done":0,"bytes_total":None,"bytes_done":0,**k}
    def plan(self,root,project,place,include=None):
        root=_root(root);return self._start("plan",lambda tell:{"plan":backup.plan(root,place,include=include,end=self.end,step=self._step(tell)),"bytes_total":None},**self._facts(project=project))
    def save(self,root,project,place,anyway=False,by="person"):
        root=_root(root);backup._where(root,place);old=backup.last(root) or {};kept={k:old[k] for k in ("stored_at","stored_id") if k in old}
        def work(tell):
            backup.note(root,"running",by=by,place=place,**kept)
            try:r=backup.save(root,place,authorized=True,budget=self._budget,anyway=anyway,by=by,end=self.end,step=self._step(tell))
            except BaseException as e:
                backup.note(root,"cut_off" if self.quit.is_set() else "stopped" if self.end.is_set() else "failed",by=by,place=place,error=None if self.end.is_set() else str(e)[:500],**kept);raise
            if r is None:backup.note(root,"same",by=by,place=place,**kept);return {"same":True,"bytes_total":None}
            f={k:r[k] for k in ("files","bytes","sent","whole")};backup.note(root,"done",by=by,place=place,stored_at=r["at"],stored_id=r["id"],left=len(r["left"]),**f);return {"same":False,"id":r["id"],"left":len(r["left"]),**f}
        return self._start("save",work,**self._facts(project=project,by=by))
    def check(self,root,project,place,ident=None):
        root=_root(root)
        def work(tell):r=backup.check(backup._open(root,place),ident,folder=backup._partial(root),end=self.end,step=self._step(tell));return {"check":r}
        return self._start("check",work,**self._facts(project=project,phase="check"))
    def restore(self,where,folder,ident=None,done=lambda r:{}):
        def work(tell):r=backup.restore(where,folder,ident,authorized=True,budget=self._budget,end=self.end,step=self._step(tell));return {"restored":{**r,**done(r)},"files_done":r["files"]}
        return self._start("restore",work,**self._facts(project=None,folder=str(folder)))
    def close(self):self.quit.set();super().close()
    # -- by themselves, only for projects where the person said yes to it
    def turn(self,register):
        """One look at all projects. Starts at most one backup."""
        for row in register.rows():
            if self.busy():return None
            try:
                root=register.root(row["id"])
                if not backup.due(root):continue
                self.save(root,row["id"],backup.settings(root)["place"],by="engine");self.told.pop(row["id"],None);return row["id"]
            except (OSError,ValueError,KeyError,TypeError) as e:
                why=str(e)[:300]
                if self.told.get(row["id"])!=why:
                    self.told[row["id"]]=why;diagnostics.failure("backup.automatic",e,part="backup",project=row["id"])
                    with contextlib.suppress(OSError,ValueError):root=register.root(row["id"]);old=backup.last(root) or {};backup.note(root,"failed",by="engine",error=why,**{k:old[k] for k in ("place","stored_at","stored_id") if k in old})
        return None
    def watch(self,register,pause=60):
        def work():
            while not self.quit.wait(pause):
                with contextlib.suppress(Exception):self.turn(register)
        threading.Thread(target=work,daemon=True).start()

def _names(root):
    """Results under the names that a person knows: {path in the project: name}."""
    out={}
    for r in jobs.Queue(root).list("done"):
        try:
            p=_inside(root,f"runs/jobs/{r['job_id']}/job.json")[1];d=load_object(p,64*stores.MIB)
            for f in filecare.outputs(root,r["job_id"]):out[f"runs/jobs/{r['job_id']}/out/{f['path']}"]=(filecare.shown_name(d["spec"],r["job_id"],f["path"]),d["spec"]["type"])
        except (ValueError,OSError,KeyError,TypeError):continue
    return out
def files(root,*,online=False):
    """The files of a project and whether Drive has them. Without online only the register is read. Results are one row for each job."""
    root=_root(root);items=_load(root)["items"];store=None;others=0
    if online:
        store=stores.open_store(policy.allow(root,stores.place("gdrive:")),projects.status(root)["project_id"],root);here={r["id"] for r in items};sheet=store.current("manifest") if store.id else None;others=sum(isinstance(f,dict) and f.get("id") not in here for f in (sheet or {}).get("files",[]))
    names=_names(root);rows=[];groups={}
    for r in items:
        have=bool(r["stored"]) if store is None else store.id is not None and store.has(r["sha256"],r["size"]);f={"id":r["id"],"size":r["size"],"here":_inside(root,r["path"])[1].is_file(),"stored":have};m=re.match(r"runs/jobs/(J-[0-9a-f]{24})/",r["path"])
        if m:groups.setdefault(m[1],[]).append((r["path"],f))
        else:rows.append({"ids":[f["id"]],"name":r["path"],"type":None,"count":1,"private":r["sensitivity"]=="private","added":r["added"],**{k:f[k] for k in ("size","here","stored")},"missing":[] if f["here"] else [f["id"]]})
    for job,v in groups.items():
        known=[names[p] for p,_ in v if p in names];rows.append({"ids":[f["id"] for _,f in v],"name":known[0][0] if known else job,"type":known[0][1] if known else "job","count":max(1,len(known)),"private":True,"added":None,"size":sum(f["size"] for _,f in v),"here":all(f["here"] for _,f in v),"stored":all(f["stored"] for _,f in v),"missing":[f["id"] for _,f in v if not f["here"]]})
    return {"files":rows[::-1],"checked":store is not None,"elsewhere":others}
