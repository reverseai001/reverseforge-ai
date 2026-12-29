"""How the engine of the Studio does with a large made project, and while the window only waits.

    python scripts/measure-studio.py [--files 5000] [--jobs 600] [--chats 80] [--teams 20] [--idle 30]

It makes the project in a temporary folder, starts the real engine, and asks what the open page asks. Nothing of the
person is read. The numbers are of this computer; compare only runs on the same one."""
import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
REPO=Path(__file__).resolve().parents[1];sys.path.insert(0,str(REPO))

def make(base,a):
    os.environ["REVERSEFORGE_HOME"]=str(base/"home")
    from reverseforge import artifacts,jobs,stores
    from reverseforge.studio import Service
    s=Service();pid=s.project_create(str(base),"large","Large")["id"];other=s.project_create(str(base),"small","Small")["id"];root=s.projects.root(pid)
    d=artifacts._load(root)
    for n in range(a.files):
        p=root/f"inputs/set{n//250:03}/texture_{n:05}.bin";p.parent.mkdir(parents=True,exist_ok=True);b=b"%08d"%n*16;p.write_bytes(b);h=hashlib.sha256(b).hexdigest()
        d["items"].append({"id":"A-"+h[:16],"path":p.relative_to(root).as_posix(),"size":len(b),"sha256":h,"kind":"original","origin":"made","sensitivity":"private","added":"2026-01-01","keep_until":None,"stored":[]})
    stores._write(root,root/artifacts.REGISTER,d);q=jobs.Queue(root);ids=[x["id"] for x in d["items"]]
    for n in range(a.jobs):s.job_start(pid,"inspect",[ids[n]])
    with q._tx() as c:c.execute("UPDATE jobs SET state='done'")
    for r in q.list():
        f=root/"runs/jobs"/r["job_id"]/"out";f.mkdir(parents=True,exist_ok=True);(f/"report.json").write_text("{}");(f.parent/"job.json").write_text("{}")
    for n in range(a.chats):
        c=s.call("chats.create",{"project":pid,"profile":"claude"}) if hasattr(s,"call") else s.chats.create(root,"claude");i=c.get("id") or c.get("chat");f=root/"private/agents"/i/"events.jsonl"
        f.write_text("".join(json.dumps({"n":k+1,"at":1,"kind":"user" if k%2==0 else "text","text":"Words of a conversation. "*20})+"\n" for k in range(200)),encoding="utf-8")
    for n in range(a.teams):s.teams.create(root,f"Task {n}",{"build":"claude"})
    s.close();return pid,other

class Engine:
    def __init__(self):self.p=subprocess.Popen([sys.executable,"-m","reverseforge.studio"],cwd=REPO,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding="utf-8");self.n=0
    def ask(self,method,**params):
        self.n+=1;t=time.perf_counter();self.p.stdin.write(json.dumps({"id":self.n,"method":method,"params":params})+"\n");self.p.stdin.flush()
        while True:
            line=self.p.stdout.readline();r=json.loads(line)
            if r.get("id")==self.n:
                if "error" in r:raise SystemExit(f"{method}: {r['error']}")
                return 1000*(time.perf_counter()-t),len(line)
    def used(self):
        """(seconds of the processor, MB in memory), where the system tells it."""
        try:
            v=Path(f"/proc/{self.p.pid}/stat").read_text().rsplit(")",1)[1].split();m=next(x for x in Path(f"/proc/{self.p.pid}/status").read_text().splitlines() if x.startswith("VmRSS"));return (int(v[11])+int(v[12]))/os.sysconf("SC_CLK_TCK"),int(m.split()[1])/1024
        except (OSError,StopIteration):return None,None

def main():
    a=argparse.ArgumentParser();[a.add_argument(f"--{k}",type=int,default=v) for k,v in {"files":5000,"jobs":600,"chats":80,"teams":20,"idle":30}.items()];a=a.parse_args()
    with tempfile.TemporaryDirectory(prefix="rf-measure-",ignore_cleanup_errors=True) as t:
        pid,_=make(Path(t),a);e=Engine();e.ask("hello");out={"system":platform.platform(),"python":platform.python_version(),"project":{k:getattr(a,k) for k in ("files","jobs","chats","teams")},"ms":{}}
        asked=[("projects.list",{}),("jobs.list",{}),("activity.now",{}),("files.list",{"project":pid}),("chats.list",{"project":pid}),("teams.list",{"project":pid}),("results.list",{"project":pid})]
        for m,p in asked:
            v=[e.ask(m,**p) for _ in range(7)];out["ms"][m]={"first":round(v[0][0],1),"median":round(statistics.median(x[0] for x in v[1:]),1),"kb":round(v[-1][1]/1024)}
        # The open window at rest, as app.js asks: activity and hardware every 2 seconds, projects and jobs every 6.
        c,_=e.used();begun=time.monotonic();n=0
        while time.monotonic()-begun<a.idle:
            e.ask("activity.now");e.ask("hardware.sample")
            if n%3==0:e.ask("projects.list");e.ask("jobs.list")
            n+=1;time.sleep(2)
        d,mb=e.used();out["idle"]={"seconds":round(time.monotonic()-begun),"cpu_percent":None if c is None else round(100*(d-c)/(time.monotonic()-begun),1),"memory_mb":None if mb is None else round(mb)}
        e.p.stdin.close();e.p.wait(20);print(json.dumps(out,indent=1))
if __name__=="__main__":main()
