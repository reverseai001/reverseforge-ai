"""Facts about what an agent made: whether its files can be read as what they claim to be, and what its own tests say when they run.

check() reads and runs nothing. run() starts the tests of the agent, so it needs a yes of the person for exactly these files (see
digest) or for the task. They run in a copy that is thrown away, with limits, by proof_run.py. An agent only tells that it tested
something; what stands here was seen by the engine."""
import hashlib
import json
import os
import platform
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import warnings
from pathlib import Path
from . import winjob
from .artifacts import _inside
from .diagnostics import clean
from .largefiles import MIB,stream_hash

_TEST=re.compile(r"(?:^|/)(?:test_[^/]*|[^/]*_test|tests?)\.py$",re.I)
SECONDS=60;MOST=64*MIB;OUTPUT=200_000;TOLD=6000
RUNNER=Path(__file__).with_name("proof_run.py")
class Stopped(Exception):pass

def tests(names):return sorted(n for n in names if _TEST.search(n))[:100]
def digest(root,folder,names):
    """What a yes counts for: every file, since a test can use all of them."""
    return hashlib.sha256(json.dumps([[n,stream_hash(_inside(root,f"{folder}/{n}")[1])["sha256"]] for n in sorted(names)]).encode()).hexdigest()
def command(files):return "python -m unittest "+" ".join(files)

def check(root,folder,names):
    """Mistakes that show without running anything: Python, JSON and TOML that cannot be read."""
    out=[]
    for n in sorted(names)[:500]:
        p=_inside(root,f"{folder}/{n}")[1];end=p.suffix.lower()
        if end not in (".py",".json",".toml") or p.stat().st_size>2*MIB or re.search(r"(?:^|/)(?:[tj]sconfig[^/]*\.json$|\.vscode/)",n):continue  # these have comments
        try:
            raw=p.read_bytes()
            if end==".py":
                with warnings.catch_warnings():warnings.simplefilter("ignore");compile(raw,n,"exec",dont_inherit=True)
            elif end==".json":json.loads(raw.decode("utf-8-sig"))
            else:tomllib.loads(raw.decode("utf-8-sig"))
        except SyntaxError as e:out.append(f"{n}, line {e.lineno}: {e.msg}")
        except RecursionError:continue
        except (ValueError,UnicodeDecodeError) as e:out.append(f"{n}: {type(e).__name__}: {str(e)[:200]}")
    return out[:40]

def run(root,folder,names,*,stop=None,seconds=SECONDS):
    """Run the tests among these files. The answer is what was seen: exit code, time, how many ran, and the end of the output."""
    files=tests(names)
    if not files:raise ValueError("There is no test file. Python tests are named test_….py")
    size=0
    with tempfile.TemporaryDirectory(prefix="rf-proof-",ignore_cleanup_errors=True) as t:
        copy=Path(t)/"work";copy.mkdir()
        for n in names:
            p=_inside(root,f"{folder}/{n}")[1];size+=p.stat().st_size
            if size>MOST:raise ValueError(f"The files are larger than {MOST//MIB} MB together, so the tests are not run here")
            to=copy/n;to.parent.mkdir(parents=True,exist_ok=True);to.write_bytes(p.read_bytes())
        env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","SYSTEMDRIVE","LANG","LC_ALL","TZ")};env.update(HOME=str(copy),USERPROFILE=str(copy),TEMP=str(copy/".tmp"),TMP=str(copy/".tmp"),TMPDIR=str(copy/".tmp"),PATH="")
        python=getattr(sys,"_base_executable",None) or sys.executable if os.name=="nt" else sys.executable  # the one of an environment is a starter there, and only one process is allowed
        args=[python,"-I","-B","-X","utf8",str(RUNNER),str(copy),str(Path(t)/"result.json"),*files];kw={"cwd":copy,"env":env,"stdin":subprocess.DEVNULL,"stdout":subprocess.PIPE,"stderr":subprocess.STDOUT};job=None;start=time.monotonic();why=None
        if os.name=="nt":
            job=winjob.Job();job._limit(LimitFlags=0x2108,ActiveProcessLimit=1,ProcessMemory=4096*MIB)  # ends with the job, one process, limited memory
            try:p=job.start(args,creationflags=subprocess.CREATE_NO_WINDOW,**kw)
            except BaseException:job.close();raise
        else:p=subprocess.Popen(args,start_new_session=True,**kw)
        said=bytearray();seen=[0]
        def read():
            while b:=p.stdout.read1(65536):seen[0]+=len(b);said.extend(b);del said[:-OUTPUT]
        reader=threading.Thread(target=read,daemon=True);reader.start()
        try:
            while p.poll() is None:
                if stop and stop():why="stopped"
                elif time.monotonic()-start>seconds:why="time"
                if why:break
                time.sleep(0.03)
        finally:
            if job:job.end()
            else:
                try:os.killpg(p.pid,signal.SIGKILL)
                except (ProcessLookupError,PermissionError):pass
            p.wait();reader.join(5);p.stdout.close()
        if why=="stopped":raise Stopped
        try:r=json.loads((Path(t)/"result.json").read_text(encoding="utf-8"))
        except (OSError,ValueError):r=None
        # The folder of the copy means nothing to anybody. What is left is cleaned like a log.
        def tidy(x):
            for own in dict.fromkeys((str(copy),str(copy.resolve()),str(copy).replace("\\","\\\\"))):x=x.replace(own+os.sep,"").replace(own,".")
            return clean(x)
        text=tidy(bytes(said).decode("utf-8","replace"));out={"command":command(files),"files":files,"python":platform.python_version(),"where":"copy","code":p.returncode,"ms":round(1000*(time.monotonic()-start)),"seconds":seconds,"output":text[-TOLD:],"cut":seen[0]>TOLD,"ran":0,"skipped":0,"bad":0,"rows":[]}
        if why=="time":return {**out,"result":"time"}
        if r is None:return {**out,"result":"broken"}
        out.update(ran=r["ran"],skipped=r["skipped"],bad=r["bad"],rows=[{**x,"name":tidy(x["name"])[:200],"text":tidy(x["text"])} for x in r["rows"]])
        return {**out,"result":"failed" if r["bad"] or p.returncode else "none" if r["ran"]<=r["skipped"] else "passed"}

def words(r):
    """The facts for an agent. Short: the names and the ends of what failed, not the whole output."""
    if r["result"]=="unreadable":return "The engine read the files without running them. This cannot be right:"+"".join("\n- "+x["name"] for x in r["rows"])
    head=f"The engine ran `{r['command']}` with Python {r['python']} in a copy of the files, without network. Exit code {r['code']}, {r['ms']/1000:.1f} s: "
    if r["result"]=="time":return head+f"it was stopped after {r['seconds']} seconds.\n"+r["output"][-1500:]
    if r["result"]=="broken":return head+"the run ended without a result.\n"+r["output"][-1500:]
    if r["result"]=="none":return head+"no test was run."
    return head+f"{r['ran']} tests ran, {r['bad']} failed, {r['skipped']} skipped."+"".join(f"\n- {x['name']}: {x['result']}\n{x['text'][-700:].strip()}" for x in r["rows"][:8] if x["result"]!="skipped")
