"""Record frame times with the PresentMon that the person has, for a program that is already running.

    tool()        where PresentMon is, or None. Nothing is started and nothing is downloaded
    programs()    programs with a window, on Windows
    Captures      one recording at a time: it ends by its time, when the program ends, or when the person stops it

PresentMon only listens to events of Windows. It is not loaded into the game and changes nothing there. Its options were read in
https://github.com/GameTechDev/PresentMon/blob/v2.6.0/README-ConsoleApplication.md; those that a version does not have are left out.
"""
import contextlib
import json
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path
from . import artifacts,diagnostics,presentmon
from .artifacts import _inside,_root
from .evidence import is_link,patient
from .largefiles import MIB
from .moves import Runner

MOST_TOOL=64*MIB;NAME=re.compile(r"presentmon[^\\/]*\.exe",re.I);SIDES={"before":"antes","after":"depois","other":"captura"}
_NEEDED=("process_id","output_file","timed","terminate_after_timed")
_RIGHTS=re.compile(r"access.{0,3}denied|administrat|performance log users|elevat",re.I)
_known={}

def _options(p):
    """The options that this program knows, from its text. None if it is not the console program of PresentMon."""
    s=p.stat();key=(str(p),s.st_size,s.st_mtime_ns)
    if key not in _known:
        raw=p.read_bytes() if s.st_size<=MOST_TOOL else b"";have=lambda n:any(x in raw for x in (n.encode(),n.encode("utf-16-le")))
        if len(_known)>50:_known.clear()
        _known[key]={n for n in (*_NEEDED,"delay","no_console_stats","no_top","session_name","terminate_existing_session","terminate_existing","terminate_on_proc_exit") if have(n)}
    v=_known[key];return v if set(_NEEDED)<=v else None
def _places():
    for d in os.environ.get("PATH","").split(os.pathsep):
        if d:yield Path(d),"PresentMon*.exe"
    for k in ("ProgramFiles","LOCALAPPDATA"):
        if v:=os.environ.get(k):yield Path(v)/"Intel/PresentMon","**/PresentMon*.exe"
    yield Path.home()/"Downloads","PresentMon*.exe"
def _usable(p):
    try:return bool(NAME.fullmatch(p.name)) and p.is_file() and not is_link(p) and _options(p) is not None
    except OSError:return False
def _choice():return diagnostics.home()/"presentmon.json"
def tool():
    """The one that the person chose, else the first that is found."""
    with contextlib.suppress(OSError,ValueError,KeyError,TypeError):
        p=Path(json.loads(_choice().read_text(encoding="utf-8"))["path"])
        if _usable(p):return {"path":str(p),"chosen":True}
    for d,what in _places():
        with contextlib.suppress(OSError):
            for p in sorted(d.glob(what),reverse=True)[:20]:
                if _usable(p):return {"path":str(p),"chosen":False}
    return None
def choose(path):
    p=Path(path)
    if not p.is_absolute() or not _usable(p):raise ValueError("This is not the console program of PresentMon")
    to=_choice();to.parent.mkdir(parents=True,exist_ok=True);tmp=to.with_name(f".{uuid.uuid4().hex}.part")
    try:tmp.write_text(json.dumps({"path":str(p)}),encoding="utf-8",newline="\n");patient(os.replace,tmp,to)
    finally:tmp.unlink(missing_ok=True)
    return tool()

def _image(k,w,c,pid):
    h=k.OpenProcess(0x1000,False,pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:return None
    try:
        b=c.create_unicode_buffer(32768);n=w.DWORD(len(b));return b.value if k.QueryFullProcessImageNameW(h,0,b,c.byref(n)) else None
    finally:k.CloseHandle(h)
def _windows():
    """(process, title) of the windows that can be seen."""
    import ctypes as c
    from ctypes import wintypes as w
    u=c.WinDLL("user32");k=c.WinDLL("kernel32");k.OpenProcess.restype=w.HANDLE;k.OpenProcess.argtypes=(w.DWORD,w.BOOL,w.DWORD);k.CloseHandle.argtypes=(w.HANDLE,);k.QueryFullProcessImageNameW.argtypes=(w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD));u.GetWindowTextLengthW.argtypes=(w.HWND,);u.GetWindowTextW.argtypes=(w.HWND,w.LPWSTR,c.c_int);u.IsWindowVisible.argtypes=(w.HWND,);u.GetWindowThreadProcessId.argtypes=(w.HWND,c.POINTER(w.DWORD));out={}
    @c.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    def each(h,_):
        n=u.GetWindowTextLengthW(h)
        if n and u.IsWindowVisible(h):
            b=c.create_unicode_buffer(n+1);u.GetWindowTextW(h,b,n+1);pid=w.DWORD();u.GetWindowThreadProcessId(h,c.byref(pid));out.setdefault(pid.value,b.value)
        return True
    u.EnumWindows(each,0);return [(pid,title,_image(k,w,c,pid)) for pid,title in out.items()]
def programs(folders=()):
    """Programs with a window. folders: of the linked games; what runs from there comes first."""
    if os.name!="nt":return {"supported":False,"programs":[]}
    own=[Path(f) for f in folders];out=[]
    for pid,title,image in _windows():
        if image and pid!=os.getpid():p=Path(image);out.append({"pid":pid,"name":p.name[:120],"title":diagnostics.clean(title)[:120],"game":any(p.is_relative_to(f) for f in own)})
    return {"supported":True,"programs":sorted(out,key=lambda r:(not r["game"],r["name"].casefold()))[:200]}

def command(exe,pid,out,seconds,delay,session):
    have=_options(Path(exe)) or set();a=[str(exe),"--process_id",str(pid),"--output_file",str(out),"--timed",str(seconds),"--terminate_after_timed"]
    if delay:
        if "delay" not in have:raise ValueError("This version of PresentMon cannot wait before it records")
        a+=["--delay",str(delay)]
    if "terminate_on_proc_exit" in have:a.append("--terminate_on_proc_exit")
    a+=["--no_console_stats"] if "no_console_stats" in have else ["--no_top"] if "no_top" in have else []
    return a+(["--session_name",session] if "session_name" in have else [])
def _end(exe,session):
    """Ask the recording to end, so that its file is complete. PresentMon does this with a second call of itself."""
    have=_options(Path(exe)) or set();flag=next((x for x in ("terminate_existing_session","terminate_existing") if x in have),None)
    return [str(exe),"--"+flag,*(["--session_name",session] if "session_name" in have else [])] if flag else None

class Captures(Runner):
    PART="hardware";BUSY="Another recording is running. Wait for it, or stop it first"
    def _run(self,args,**kw):return subprocess.Popen(args,stdin=subprocess.DEVNULL,**({"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {}),**kw)
    def start(self,root,project,pid,name,seconds=60,delay=5,side="other",*,authorized):
        """name: the program as programs() told it, so that a number that was given away meanwhile is noticed."""
        if not authorized:raise ValueError("Explicit authorization required")
        if type(pid) is not int or pid<=4 or type(seconds) is not int or not 10<=seconds<=600 or type(delay) is not int or not 0<=delay<=60 or side not in SIDES:raise ValueError("Choose a program, 10 to 600 seconds and a wait of up to 60")
        root=_root(root);t=tool()
        if t is None:raise ValueError("PresentMon was not found on this computer")
        if os.name=="nt" and not any(p["pid"]==pid and p["name"]==name for p in programs()["programs"]):raise ValueError("This program is not running any more")
        if shutil.disk_usage(root).free<1024*MIB:raise ValueError("Not enough free disk space for this file")
        session="ReverseForge-"+uuid.uuid4().hex[:12];part=_inside(root,f"private/partial/capture-{uuid.uuid4().hex}.part")[1];args=command(t["path"],pid,part,seconds,delay,session)
        def work(tell):
            artifacts._make(root,part.parent);log=part.with_suffix(".log");began=time.monotonic();asked=None
            try:
                with log.open("wb") as out:p=self._run(args,stdout=out,stderr=subprocess.STDOUT)
                try:
                    while p.poll() is None:
                        now=time.monotonic()-began;tell(step="wait" if now<delay else "record",seconds_done=int(min(seconds,max(0,now-delay))))
                        if (self.end.is_set() or now>seconds+delay+20) and asked is None:
                            asked=time.monotonic();end=_end(t["path"],session)
                            if end:
                                with contextlib.suppress(OSError,subprocess.TimeoutExpired):self._run(end,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).wait(10)
                        if asked is not None and time.monotonic()-asked>10:p.kill()
                        time.sleep(.1)
                finally:
                    if p.poll() is None:p.kill()
                    p.wait()
                tell(step="read",seconds_done=None);said=diagnostics.clean(diagnostics.tail(log,2000)).strip()
                if not part.is_file() or not part.stat().st_size:
                    if self.end.is_set():return {"state":"stopped"}
                    if _RIGHTS.search(said):raise ValueError("Windows does not let this account record frame times")
                    raise ValueError(f"PresentMon recorded nothing (exit code {p.returncode}). {said[-300:]}".strip())
                try:r=presentmon.report(part)
                except ValueError as e:
                    if self.end.is_set():return {"state":"stopped"}
                    raise ValueError(f"The recording cannot be used: {e}") from None
                stem=re.sub(r"[^\w.-]+","-",Path(name).stem)[:60].strip(".-") or "programa";n=1+sum(Path(x["path"]).name.startswith(f"{stem}-{SIDES[side]}-") for x in artifacts._load(root)["items"])
                a=artifacts.take(root,part,f"{stem}-{SIDES[side]}-{n}.csv",authorized=True,origin="Recorded with PresentMon");return {"file":a["id"],"path":a["path"],"early":self.end.is_set(),"frames":r["frames"],"seconds":r["seconds"],"fps_average":r["fps_average"]}
            finally:
                for x in (part,log):
                    with contextlib.suppress(OSError):x.unlink(missing_ok=True)
        return self._start("record",work,project=project,name=name,side=side,step="wait" if delay else "record",seconds_total=seconds,seconds_done=0,delay=delay,bytes_total=None,bytes_done=0)
