"""Live load of this computer: processor, memory, disk and NVIDIA card. What cannot be measured is None, never a guess."""
import csv
import os
import shutil
import subprocess
import time
from pathlib import Path
from .capabilities import MIB,memory

def _times():
    """(busy, total) processor time since the start."""
    if os.name=="nt":
        import ctypes
        idle,kernel,user=(ctypes.c_ulonglong() for _ in range(3))
        if not ctypes.windll.kernel32.GetSystemTimes(*(ctypes.byref(x) for x in (idle,kernel,user))):return None
        total=kernel.value+user.value;return total-idle.value,total  # kernel contains idle
    try:v=[int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:9]]
    except (OSError,ValueError,IndexError):return None
    return sum(v)-v[3]-v[4],sum(v)

def _used():
    """Memory in use, in bytes."""
    if os.name=="nt":
        import ctypes
        class Status(ctypes.Structure):_fields_=[("size",ctypes.c_ulong),("load",ctypes.c_ulong)]+[(n,ctypes.c_ulonglong) for n in ("total","free","a","b","c","d","e")]
        s=Status();s.size=ctypes.sizeof(s);return int(s.total-s.free) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)) else None
    try:
        d=dict(x.split(":",1) for x in Path("/proc/meminfo").read_text().splitlines());n=lambda k:int(d[k].split()[0])*1024;return n("MemTotal")-n("MemAvailable")
    except (OSError,ValueError,KeyError):return None

_FIELDS=("name","utilization.gpu","memory.used","memory.total","temperature.gpu","power.draw")
def parse_gpu(text):
    """Rows of nvidia-smi as csv without units. A field that the card does not report is None."""
    out=[]
    for row in csv.reader(text.splitlines(),skipinitialspace=True):
        if len(row)!=len(_FIELDS):continue
        def number(v):
            try:return max(0.0,float(v))
            except ValueError:return None
        load,used,total,heat,power=map(number,row[1:]);out.append({"name":row[0].strip()[:100],"load":None if load is None else min(100,load),"used_bytes":None if used is None else int(used*MIB),"total_bytes":None if total is None else int(total*MIB),"celsius":heat,"watts":power})
    return out

def _gpus():
    exe=shutil.which("nvidia-smi")
    if not exe:return []
    try:p=subprocess.run([exe,"--query-gpu="+",".join(_FIELDS),"--format=csv,noheader,nounits"],stdin=subprocess.DEVNULL,capture_output=True,timeout=5,**({"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {}))
    except (OSError,subprocess.TimeoutExpired):return []
    return parse_gpu(p.stdout[:65536].decode(errors="replace")) if p.returncode==0 else []

class Monitor:
    """Values now. The load of the processor is the average since the last question."""
    def __init__(self,folder="."):self.folder=folder;self.last=_times();self.memory=memory()
    def sample(self):
        now=_times();cpu=None
        if now and self.last and now[1]>self.last[1]:cpu=round(min(100,max(0,100*(now[0]-self.last[0])/(now[1]-self.last[1]))),1)
        self.last=now;d=shutil.disk_usage(self.folder);return {"at":time.time(),"cpu":cpu,"ram_used":_used(),"ram_total":self.memory,"disk_free":d.free,"disk_total":d.total,"gpus":_gpus()}

def sample(seconds=0.5):
    m=Monitor();time.sleep(seconds);return m.sample()
