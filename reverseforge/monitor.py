"""Live load of this computer. A value that cannot be measured is None, never a guess."""
import csv
import os
import shutil
import subprocess
from pathlib import Path
from .capabilities import MIB,memory

_QUERY="name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw"

def parse_gpu(text):
    """Rows of nvidia-smi for _QUERY as csv without units. [N/A] and similar become None."""
    out=[]
    for row in csv.reader(text.splitlines(),skipinitialspace=True):
        if len(row)!=6:continue
        def number(v,low,high):
            try:n=float(v)
            except ValueError:return None
            return n if low<=n<=high else None
        size=lambda v:None if (n:=number(v,0,1<<30)) is None else int(n)*MIB
        out.append({"name":row[0].strip()[:100],"load_percent":number(row[1],0,100),"vram_used_bytes":size(row[2]),"vram_bytes":size(row[3]),"temperature_c":number(row[4],-50,200),"power_w":number(row[5],0,5000)})
    return out

def gpus():
    exe=shutil.which("nvidia-smi")
    if not exe:return []
    extra={"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {}
    try:p=subprocess.run([exe,"--query-gpu="+_QUERY,"--format=csv,noheader,nounits"],stdin=subprocess.DEVNULL,capture_output=True,timeout=10,**extra)
    except (OSError,subprocess.TimeoutExpired):return []
    return parse_gpu(p.stdout[:65536].decode(errors="replace")) if p.returncode==0 else []

def cpu_times():
    """(busy, total) since the system started, in any unit, or None."""
    if os.name=="nt":
        import ctypes
        t=[ctypes.c_ulonglong() for _ in range(3)]
        if not ctypes.windll.kernel32.GetSystemTimes(*(ctypes.byref(x) for x in t)):return None
        idle,kernel,user=(x.value for x in t);return kernel+user-idle,kernel+user  # kernel time includes idle time
    try:v=[int(x) for x in Path("/proc/stat").read_text().split("\n",1)[0].split()[1:9]]
    except (OSError,ValueError):return None
    return sum(v)-v[3]-v[4],sum(v)

def ram_used():
    if os.name=="nt":
        from .capabilities import memory_status
        s=memory_status();return None if s is None else int(s.total-s.free)
    try:rows=dict(r.split(":",1) for r in Path("/proc/meminfo").read_text().splitlines() if ":" in r);return (int(rows["MemTotal"].split()[0])-int(rows["MemAvailable"].split()[0]))*1024
    except (OSError,ValueError,KeyError,IndexError):return None

class Monitor:
    """CPU load needs two looks; the first sample has none."""
    def __init__(self):self.last=cpu_times()
    def sample(self,folder="."):
        now=cpu_times();load=None
        if now and self.last and now[1]>self.last[1]:load=round(min(100,max(0,100*(now[0]-self.last[0])/(now[1]-self.last[1]))),1)
        self.last=now;d=shutil.disk_usage(folder)
        return {"schema_version":1,"cpu_percent":load,"cpus":os.cpu_count(),"ram_used_bytes":ram_used(),"ram_bytes":memory(),"disk_free_bytes":d.free,"disk_bytes":d.total,"gpus":gpus()}
