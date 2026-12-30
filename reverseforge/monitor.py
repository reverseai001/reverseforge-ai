"""Live load of this computer. A value that cannot be measured is None, never a guess."""
import collections
import csv
import os
import shutil
import subprocess
import threading
import time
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

SERIES=("gpu_load_percent","gpu_memory_used_bytes","gpu_temperature_c","gpu_power_w","cpu_percent","ram_used_bytes")
class History:
    """The samples of the last hour, only in the memory of this process. The largest sample is not the true peak between two samples."""
    KEEP=3600;POINTS=240
    def __init__(self):self.rows=collections.deque(maxlen=4000);self.lock=threading.Lock();self.full=(None,None)
    def add(self,r,at=None):
        g=(r["gpus"] or [{}])[0];at=time.time() if at is None else at
        with self.lock:
            self.rows.append((at,g.get("load_percent"),g.get("vram_used_bytes"),g.get("temperature_c"),g.get("power_w"),r["cpu_percent"],r["ram_used_bytes"]));self.full=(g.get("vram_bytes"),r["ram_bytes"])
            while self.rows[0][0]<at-self.KEEP:self.rows.popleft()
    def _since(self,minutes,now):
        with self.lock:return [r for r in self.rows if now-minutes*60<=r[0]<=now]
    def look(self,minutes,now=None):
        """At most 240 points: of the samples that fall together, the mean and the largest. A time without samples has no point."""
        now=time.time() if now is None else now;rows=self._since(minutes,now);start=now-minutes*60;wide=minutes*60/self.POINTS;groups=[]
        for r in rows:
            n=int((r[0]-start)/wide)
            if groups and groups[-1][0]==n:groups[-1][1].append(r)
            else:groups.append((n,[r]))
        out={"from":round(start,3),"to":round(now,3),"minutes":minutes,"samples":len(rows),"every_seconds":round((rows[-1][0]-rows[0][0])/(len(rows)-1),1) if len(rows)>1 else None,"at":[round(g[-1][0],1) for _,g in groups],"series":{}}
        for i,k in enumerate(SERIES,1):
            have=[r[i] for r in rows if r[i] is not None];v=[[r[i] for r in g if r[i] is not None] for _,g in groups]
            out["series"][k]=None if not have else {"now":rows[-1][i],"mean":sum(have)/len(have),"least":min(have),"most":max(have),"full":{"gpu_memory_used_bytes":self.full[0],"ram_used_bytes":self.full[1]}.get(k),"means":[round(sum(x)/len(x),2) if x else None for x in v],"tops":[max(x) if x else None for x in v]}
        return out
    def export(self,folder,minutes,*,authorized,now=None):
        """Every sample as a table. Nothing in the folder is replaced."""
        if not authorized:raise ValueError("Explicit authorization required")
        folder=Path(folder);now=time.time() if now is None else now;rows=self._since(minutes,now)
        if not folder.is_absolute() or not folder.is_dir():raise ValueError("Choose a folder that exists")
        if not rows:raise ValueError("Nothing was measured in this time")
        name=time.strftime("uso-do-computador-%Y-%m-%d-%H%M",time.localtime(now))
        for n in range(1,1000):
            to=folder/(f"{name}.csv" if n==1 else f"{name} ({n}).csv")
            try:f=to.open("x",encoding="utf-8-sig",newline="")
            except FileExistsError:continue
            with f:
                w=csv.writer(f);w.writerow(("time_utc",*SERIES))
                for r in rows:w.writerow((time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(r[0])),*("" if x is None else x for x in r[1:])))
            return {"path":str(to),"rows":len(rows)}
        raise ValueError("Choose another folder")
