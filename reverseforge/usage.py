"""What one job really used: time of the processors, memory, disk and, with a model on the graphics card, the card.

The numbers lie beside the log of the job (usage.json) and stay on the computer that did the work.
Processor, memory and disk count for the job and everything that it started. The load, power and temperature of the card
are those of the whole card, whoever used it. A value that the computer does not tell is None, never a guess."""
import os
import threading
import time
from pathlib import Path
from . import monitor
from .evidence import load_object
from .largefiles import MIB

FILE="usage.json";OWN="own.json";EVERY=1;CARD=2  # seconds between two looks at the programs, and at the card
NUMBERS=("cpu_seconds","memory_peak_bytes","read_bytes","written_bytes","gpu_memory_peak_bytes")

_most=0  # what the card held at most before the last call of card_again
def card_again(torch):
    """Look at the memory of the card anew, for one method after another in the same job. own() still tells the most of all."""
    global _most
    _most=max(_most,int(torch.cuda.max_memory_reserved()));torch.cuda.empty_cache();torch.cuda.reset_peak_memory_stats()
def now():
    """Bytes of memory that this program holds now, or None."""
    try:
        if os.name=="nt":
            import ctypes
            from ctypes import wintypes as w
            class Counters(ctypes.Structure):_fields_=[("size",w.DWORD),("faults",w.DWORD)]+[(n,ctypes.c_size_t) for n in ("peak","held","a","b","c","d","page","page_peak")]
            k=ctypes.WinDLL("kernel32");k.GetCurrentProcess.restype=w.HANDLE;k.K32GetProcessMemoryInfo.argtypes=[w.HANDLE,ctypes.POINTER(Counters),w.DWORD];c=Counters();c.size=ctypes.sizeof(c)
            return int(c.held) if k.K32GetProcessMemoryInfo(k.GetCurrentProcess(),ctypes.byref(c),c.size) else None
        return int(Path("/proc/self/statm").read_text().split()[1])*os.sysconf("SC_PAGE_SIZE")
    except (OSError,ValueError,IndexError,AttributeError):return None
class Held:
    """The most memory that this program held while the block ran, seen twenty times a second. Shorter peaks can be missed."""
    def __enter__(self):self.most=now();self._over=threading.Event();self._t=threading.Thread(target=self._watch,daemon=True);self._t.start();return self
    def _look(self):self.most=max((x for x in (self.most,now()) if x is not None),default=None)
    def _watch(self):
        while not self._over.wait(.05):self._look()
    def __exit__(self,*_):self._over.set();self._t.join();self._look()

def own():
    """Called by the job process at its end: exact for itself, and for what it started and waited for. Only what this system tells."""
    import sys
    out={}
    if os.name!="nt":
        import resource
        a,b=(resource.getrusage(x) for x in (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN))
        out["cpu_seconds"]=a.ru_utime+a.ru_stime+b.ru_utime+b.ru_stime
        if sys.platform.startswith("linux"):out.update(_io("self"),memory_peak_bytes=1024*max(a.ru_maxrss,b.ru_maxrss))
    torch=sys.modules.get("torch")
    if torch is not None and torch.cuda.is_initialized():out["gpu_memory_peak_bytes"]=max(_most,int(torch.cuda.max_memory_reserved()))
    return out

def _io(pid):io=dict(x.split(": ") for x in Path("/proc",str(pid),"io").read_text().splitlines());return {"read_bytes":int(io["rchar"]),"written_bytes":int(io["wchar"])}
def tree(group):
    """{seconds, memory, read, written} of all programs of a process group on Linux, or None. What ended counts as soon as its parent has waited for it."""
    seconds=memory=read=written=0;found=False;page=os.sysconf("SC_PAGE_SIZE");tick=os.sysconf("SC_CLK_TCK")
    try:names=os.listdir("/proc")
    except OSError:return None
    for n in names:
        if not n.isdigit():continue
        try:
            v=Path("/proc",n,"stat").read_text().rpartition(")")[2].split()
            if int(v[2])!=group:continue
            found=True;seconds+=sum(int(x) for x in v[11:15])/tick;memory+=int(v[21])*page
            io=_io(n);read+=io["read_bytes"];written+=io["written_bytes"]
        except (OSError,ValueError,KeyError,IndexError):continue  # it has just ended
    return {"cpu_seconds":seconds,"memory_peak_bytes":memory,"read_bytes":read,"written_bytes":written} if found else None

class Gauge:
    """Looks at a job while it runs. job: its group of programs on Windows, which counts by itself. put: how a file is written."""
    def __init__(self,base,process,attempt,put,job=None,card=False,before=None):
        self.base=base;self.p=process;self.job=job;self.put=put;self.start=self.looked=time.monotonic();self.over=threading.Event();self.lock=threading.Lock();self.row={**dict.fromkeys(NUMBERS),"attempt":attempt,"cpus":os.cpu_count()};self.cards={};self.thread=None
        if card:
            for i,g in enumerate(before or []):self._card(i,g,before=True)
            self.thread=threading.Thread(target=self._watch,daemon=True);self.thread.start()
    def _watch(self):
        while not self.over.wait(CARD):
            for i,g in enumerate(monitor.gpus()):self._card(i,g)
    def _card(self,i,g,before=False):
        with self.lock:
            c=self.cards.setdefault(i,{"name":g["name"],"vram_bytes":g["vram_bytes"],"vram_before_bytes":None,"load":[],"vram":[],"power":[],"heat":[]})
            if before:c["vram_before_bytes"]=g["vram_used_bytes"];return
            for k,v in (("load","load_percent"),("vram","vram_used_bytes"),("power","power_w"),("heat","temperature_c")):
                if g[v] is not None:c[k].append(g[v])
    def _more(self,d):
        for k in NUMBERS:
            if d and d.get(k) is not None:self.row[k]=max(self.row[k] or 0,d[k])
    def look(self,now=False):
        """Quick, and never a reason for a job to fail."""
        if not now and time.monotonic()-self.looked<EVERY:return
        self.looked=time.monotonic()
        try:self._more(self.job.used() if self.job else tree(self.p.pid) if os.name!="nt" else None);self._save()
        except (OSError,ValueError):pass
    def _save(self,over=False):
        mean=lambda v:round(sum(v)/len(v),1) if v else None;top=lambda v:max(v) if v else None
        with self.lock:cards=[{"name":c["name"],"vram_bytes":c["vram_bytes"],"vram_before_bytes":c["vram_before_bytes"],"vram_peak_bytes":top(c["vram"]),"load_mean":mean(c["load"]),"load_peak":top(c["load"]),"power_mean":mean(c["power"]),"temperature_peak":top(c["heat"]),"looks":max(len(c[k]) for k in ("load","vram","power","heat"))} for _,c in sorted(self.cards.items())][:4]
        r=dict(self.row);r["cpu_seconds"]=None if r["cpu_seconds"] is None else round(r["cpu_seconds"],2);self.put(self.base/FILE,{"schema_version":1,"over":over,"seconds":round(time.monotonic()-self.start,1),**r,"cards":cards})
    def end(self):
        """The last look. The process has ended."""
        self.over.set()
        try:
            if self.job:self._more(self.job.used())
            if (p:=self.base/OWN).is_file():self._more({k:v for k,v in load_object(p,MIB).items() if type(v) in (int,float) and v>=0});p.unlink()
            self._save(True)
        except (OSError,ValueError):pass
        return self.row

def of(root,job):
    """The numbers of the last attempt of a job on this computer, or None: it ran elsewhere, or before version 4.8."""
    from . import jobs
    p=jobs.folder(root,job)/FILE
    try:d=load_object(p,MIB) if p.is_file() else None
    except (OSError,ValueError):return None
    return d if d and d.get("schema_version")==1 and set(NUMBERS)<=set(d) and isinstance(d.get("cards"),list) else None
