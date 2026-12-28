"""Workers take jobs from the private queue of a project and run them in a separate process.

The same worker runs on the user's computer and in a cloud environment. It opens no port. The job process gets no
credentials: only a short list of environment variables is passed on.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from . import capabilities,jobs
from .artifacts import _inside
from .evidence import load_object
from .largefiles import MIB,stream_hash
from .projects import _root,lock_file,open_lock
from .stores import _make

GIB=1024**3
LOG_CAP=MIB
BEAT=10
POLL=0.2
ENTRY=("-m","reverseforge.worker")
_ENV=("PATH","PATHEXT","HOME","USERPROFILE","TMPDIR","TEMP","TMP","SYSTEMROOT","SYSTEMDRIVE","COMSPEC","WINDIR","PROGRAMDATA","PROGRAMFILES","APPDATA","LOCALAPPDATA","XDG_CONFIG_HOME","XDG_CACHE_HOME","NUMBER_OF_PROCESSORS","PROCESSOR_ARCHITECTURE","LANG","LC_ALL","JAVA_HOME","GHIDRA_HOME","GHIDRA_INSTALL_DIR","LD_LIBRARY_PATH","CUDA_VISIBLE_DEVICES")

# ---- job types

def _needs(tools=(),packages=(),ram=0,vram=0,disk=0):return {"tools":list(tools),"packages":list(packages),"ram_bytes":ram,"vram_bytes":vram,"disk_bytes":disk}
def _options(params,rules):
    """Known parameters only, with defaults. A rule is (default, test)."""
    if not isinstance(params,dict) or set(params)-set(rules):raise ValueError("Unknown job parameter. Known: "+(", ".join(sorted(rules)) or "none"))
    out={k:params.get(k,d) for k,(d,_) in rules.items()}
    for k,(_,ok) in rules.items():
        if not ok(out[k]):raise ValueError("Invalid job parameter: "+k)
    return out
def _whole(low,high):return lambda v:type(v) is int and low<=v<=high

class Inspect:
    """Format, headers and suggested next step for each file."""
    @staticmethod
    def check(params,inputs):return _options(params,{})
    @staticmethod
    def needs(params,inputs):return _needs(disk=64*MIB)
    @staticmethod
    def run(ctx):
        from .analysis import analyze
        for i,(path,row) in enumerate(ctx.inputs):
            if i<(ctx.checkpoint or {}).get("done",0):continue
            analyze(path,ctx.out/row["id"],authorized=True);ctx.save({"done":i+1},i+1,len(ctx.inputs))

class Decompile:
    """Ghidra export of one program, as with the decompile command. It starts over after an interruption."""
    @staticmethod
    def check(params,inputs):
        if len(inputs)!=1:raise ValueError("Use one program for each decompile job")
        return _options(params,{"max_functions":(1000,_whole(1,5000)),"max_types":(500,_whole(0,5000))})
    @staticmethod
    def needs(params,inputs):return _needs(tools=("ghidra",),ram=3*GIB,disk=GIB+20*inputs[0]["size"])
    @staticmethod
    def run(ctx):
        from .ghidra import decompile
        if ctx.out.exists():shutil.rmtree(ctx.out);ctx.out.mkdir()
        r=decompile(ctx.inputs[0][0],ctx.out,capabilities.ghidra_home(),authorized=True,max_functions=ctx.params["max_functions"],max_types=ctx.params["max_types"],timeout=max(30,min(1800,ctx.seconds-5)))
        if r.get("status")!="ok":print((r.get("stderr") or "")[-4000:]);raise ValueError("Ghidra ended with status "+str(r.get("status")))
        ctx.save({},1,1)

class Texture:
    """Color textures at twice the size with the existing resumable batch, on the CPU."""
    @staticmethod
    def check(params,inputs):
        from .texture_batch import EXT
        if any(Path(r["path"]).suffix.lower() not in EXT for r in inputs):raise ValueError("Use image files: "+", ".join(sorted(EXT)))
        return _options(params,{"backend":("lanczos",lambda v:v=="lanczos")})
    @staticmethod
    def needs(params,inputs):return _needs(packages=("pillow",),ram=GIB,disk=256*MIB+20*sum(r["size"] for r in inputs))
    @staticmethod
    def run(ctx):
        from . import texture_batch as t
        source=ctx.work/"source";batch=ctx.out/"batch"
        if not (batch/"batch.json").is_file():
            for p in (source,batch):
                if p.exists():shutil.rmtree(p)
            source.mkdir()
            for path,row in ctx.inputs:shutil.copyfile(path,source/(row["id"]+path.suffix.lower()))
            t.init(source,batch,backend=ctx.params["backend"],authorized=True)
        while True:
            r=t.run(source,batch,authorized=True,limit=1);ctx.save({"done":r["completed"]},r["completed"],r["total"])
            if r["invalid"]:raise ValueError("A finished image was changed")
            if not r["pending"]:break
        shutil.rmtree(source)

TYPES={"inspect":Inspect,"decompile":Decompile,"texture-2x":Texture}

# ---- job process

def _put(path,obj):
    tmp=path.with_suffix(".tmp");tmp.write_text(json.dumps(obj),encoding="utf-8",newline="\n")
    for n in range(50):
        try:os.replace(tmp,path);return
        except PermissionError:  # Windows, while the worker reads the old file
            if n==49:raise
            time.sleep(0.02)

def _get(path):
    try:return json.loads(path.read_text(encoding="utf-8"))
    except (OSError,ValueError):return None

class Context:
    def __init__(self,root,base,spec):
        self.base=base;self.work=base/"work";self.out=self.work/"out";self.params=spec["params"];self.seconds=spec["limits"]["seconds"];self.checkpoint=_get(base/"checkpoint.json");self.inputs=[]
        for x in spec["inputs"]:
            p=_inside(root,x["path"])[1]
            if stream_hash(p)!={"size":x["size"],"sha256":x["sha256"]}:raise ValueError(f"{x['id']} is missing or changed; record it again")
            self.inputs.append((p,x))
        if self.checkpoint is None and self.work.exists():shutil.rmtree(self.work)
        self.out.mkdir(parents=True,exist_ok=True)
    def save(self,state,done,total):
        """Remember finished work. After an interruption the next attempt gets state as checkpoint."""
        self.checkpoint=state;_put(self.base/"checkpoint.json",state);_put(self.base/"progress.json",{"done":done,"total":total})

def _end_tree(pid,own=False):
    """Stop a job process and everything it started."""
    if os.name=="nt":subprocess.run(["taskkill","/PID",str(pid),"/T","/F"],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    else:
        try:os.killpg(pid,signal.SIGKILL)
        except (ProcessLookupError,PermissionError):pass

def child(root,job):
    """Entry of the job process. It ends with its worker, and a lock keeps two attempts apart."""
    def watch():
        try:
            while os.read(0,1):pass
        except OSError:pass
        _end_tree(os.getpid());os._exit(9)
    threading.Thread(target=watch,daemon=True).start()
    root=_root(root);base=jobs.folder(root,job);fd=open_lock(base/"lock");end=time.monotonic()+20
    while not lock_file(fd,wait=False):
        if time.monotonic()>end:print("An earlier attempt is still running");os._exit(3)
        time.sleep(0.2)
    code=0
    try:
        spec=jobs.check(root,load_object(base/"spec.json",16*MIB));ctx=Context(root,base,spec);TYPES[spec["type"]].run(ctx)
    except (ValueError,OSError,KeyError,TypeError) as e:
        _put(base/"error.json",{"error":f"{e}"[:500],"again":isinstance(e,OSError)});print("Error:",e);code=1
    except BaseException:
        import traceback
        traceback.print_exc();code=2
    sys.stdout.flush();sys.stderr.flush();os._exit(code)

# ---- worker

def _measure(folder):
    """Files below a folder and their total size. Links are refused."""
    rows=[];total=0
    for d,dirs,files in os.walk(folder):
        for n in (*dirs,*files):
            if Path(d,n).is_symlink():raise ValueError("The result contains a link")
        for n in files:
            p=Path(d,n)
            try:size=p.stat().st_size
            except FileNotFoundError:continue
            rows.append(p);total+=size
    return rows,total

def _log(pipe,path):
    """Copy output to a file up to a limit, and keep reading so that the job never blocks."""
    left=LOG_CAP
    with path.open("ab") as f:
        while True:
            b=pipe.read1(65536)
            if not b:break
            if left>0:
                f.write(b[:left]);left-=len(b)
                if left<=0:f.write(b"\n[log limit reached]\n")
                f.flush()

def _result(root,job):return _inside(root,f"runs/jobs/{job}")[1]

def check_result(root,job):
    """Read a finished job and compare every file with its record."""
    root=_root(root);jobs.folder(root,job);place=_result(root,job);d=load_object(place/"job.json",64*MIB);rows,_=_measure(place/"out")
    found={p.relative_to(place/"out").as_posix():stream_hash(p) for p in rows}
    if d.get("job_id")!=job or found!={f["path"]:{k:f[k] for k in ("size","sha256")} for f in d.get("files",[])}:raise ValueError("The result was changed")
    return d

def _run(q,claimed,location,log=print):
    """One attempt. Returns the state the job has afterwards, or None if the lease was lost."""
    spec,lease=claimed["spec"],claimed["lease"];job=spec["job_id"];root=q.root;base=jobs.folder(root,job);final=_result(root,job);limit=spec["limits"]
    _make(root,base);p=None;start=time.monotonic()
    try:
        if final.exists():
            # A crash after publishing: accept the result only if it is complete.
            try:check_result(root,job)
            except (ValueError,OSError,KeyError,TypeError):return q.fail(job,lease,f"runs/jobs/{job} exists and is not a valid result; look at it and move it away",again=False)
            q.finish(job,lease,lambda:None);return "done"
        for n in ("error.json","progress.json"):(base/n).unlink(missing_ok=True)
        _put(base/"spec.json",spec);env={k:v for k,v in os.environ.items() if k.upper() in _ENV};env.update(PYTHONPATH=os.pathsep.join(x for x in sys.path if x),PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1")
        with (base/"log.txt").open("ab") as f:f.write(f"--- attempt {claimed['attempt']}, {location}\n".encode())
        extra={"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP} if os.name=="nt" else {"start_new_session":True}
        p=subprocess.Popen([sys.executable,*ENTRY,str(root),job],cwd=Path(__file__).parents[1],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,**extra)
        reader=threading.Thread(target=_log,args=(p.stdout,base/"log.txt"),daemon=True);reader.start();beat=0;asked=measured=time.monotonic();stop=None
        while p.poll() is None and stop is None:
            time.sleep(POLL);now=time.monotonic()
            if now-beat>=BEAT or beat==0:
                beat=now
                if q.heartbeat(job,lease,_get(base/"progress.json")):stop=("Cancelled",False)
            elif now-asked>=1 and (asked:=now) and q.cancelled(job):stop=("Cancelled",False)
            if now-start>limit["seconds"]:stop=(f"Time limit of {limit['seconds']} seconds reached",False)
            if now-measured>=2:
                measured=now
                if _measure(base/"work")[1]>limit["output_bytes"]:stop=(f"Output limit of {limit['output_bytes']} bytes reached",False)
        if stop:
            _end_tree(p.pid);p.wait();reader.join(5);return q.fail(job,lease,*stop[:1],again=stop[1])
        reader.join(5);q.heartbeat(job,lease,_get(base/"progress.json"))
        if p.returncode:
            e=_get(base/"error.json") or {"error":f"The job process ended with code {p.returncode}","again":True};return q.fail(job,lease,str(e.get("error")),again=e.get("again") is True)
        rows,total=_measure(base/"work"/"out")
        if total>limit["output_bytes"]:return q.fail(job,lease,f"Output limit of {limit['output_bytes']} bytes reached",again=False)
        files=sorted(({"path":x.relative_to(base/"work"/"out").as_posix(),**stream_hash(x)} for x in rows),key=lambda r:r["path"]);q.heartbeat(job,lease)
        _put(base/"work"/"job.json",{"schema_version":1,"kind":"job-result","job_id":job,"spec":spec,"location":location,"attempt":claimed["attempt"],"seconds":round(time.monotonic()-start,1),"files":files,"bytes":total})
        for x in (base/"work").iterdir():
            if x.name not in ("out","job.json"):raise ValueError("The job left an unexpected file: "+x.name[:80])
        _make(root,final.parent);q.finish(job,lease,lambda:os.replace(base/"work",final));(base/"checkpoint.json").unlink(missing_ok=True);return "done"
    except jobs.LostLease:
        log(f"{job}: another worker has this job now, or it was closed");return None
    except KeyboardInterrupt:
        if p is not None and p.poll() is None:_end_tree(p.pid);p.wait()
        try:q.release(job,lease)
        except jobs.LostLease:pass
        raise
    except (ValueError,OSError) as e:
        try:return q.fail(job,lease,f"{e}",again=isinstance(e,OSError))
        except jobs.LostLease:return None
    finally:
        if p is not None and p.poll() is None:_end_tree(p.pid);p.wait()
        if p is not None:p.stdin.close();p.stdout.close()

def work(root,*,location,authorized,max_jobs=None,idle_seconds=0,probe=False,keep_free=5*GIB,log=print):
    """Run jobs until the queue has none that fit. There is no service: the worker ends by itself."""
    if not authorized:raise ValueError("Explicit authorization required")
    if location not in jobs.LOCATIONS:raise ValueError("Say where this worker runs: local or cloud")
    if max_jobs is not None and (type(max_jobs) is not int or max_jobs<1) or type(idle_seconds) is not int or not 0<=idle_seconds<=86400 or type(keep_free) is not int or keep_free<0:raise ValueError("Invalid worker limits")
    q=jobs.Queue(root);caps=capabilities.discover(q.root,probe=probe);me=uuid.uuid4().hex[:12];done=[];idle=time.monotonic();ended="queue_empty";q.seen(me,location,caps)
    def stop(*_):raise KeyboardInterrupt
    old=signal.signal(signal.SIGTERM,stop) if threading.current_thread() is threading.main_thread() else None
    try:
        while max_jobs is None or len(done)<max_jobs:
            claimed=q.claim(me,location,caps,disk_free=shutil.disk_usage(q.root).free,reserve=keep_free)
            if claimed is None:
                if time.monotonic()-idle>=idle_seconds:break
                time.sleep(min(2,max(0.1,idle_seconds/10)));continue
            done.append({"job_id":claimed["spec"]["job_id"],"state":_run(q,claimed,location,log)});idle=time.monotonic()
        else:ended="job_limit"
    except KeyboardInterrupt:ended="stopped"
    finally:
        if old is not None:signal.signal(signal.SIGTERM,old)
    waiting=[{"job_id":s["job_id"],"reasons":why} for s in (q.show(r["job_id"])["spec"] for r in q.list("queued")) if (why:=jobs.why_not(s,caps,location,disk_free=shutil.disk_usage(q.root).free,reserve=keep_free))]
    return {"status":"failed" if any(d["state"]=="failed" for d in done) else "ok","ended":ended,"worker":me,"location":location,"jobs":done,"not_for_this_worker":waiting}

if __name__=="__main__":child(sys.argv[1],sys.argv[2])
