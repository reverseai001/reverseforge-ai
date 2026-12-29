"""Job process with extra job types for the tests."""
import os
import subprocess
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parents[1]))
from reverseforge import jobs,worker

jobs.LIMITS["seconds"]=(1,86400,1800)  # short limits for the tests, in both processes

class Fake:
    may_be_empty=False
    @staticmethod
    def check(params,inputs):return worker._options(params,{"what":("steps",lambda v:isinstance(v,str)),"n":(4,worker._whole(0,10**9))})
    @staticmethod
    def needs(params,inputs):return worker._needs(tools=("no-such-tool",) if params["what"]=="tool" else (),vram=params["n"] if params["what"]=="gpu" else 0)
    @staticmethod
    def run(ctx):
        what,n=ctx.params["what"],ctx.params["n"];print("env",sorted(os.environ))
        if what=="steps":
            for i in range((ctx.checkpoint or {}).get("i",0),n):
                (ctx.out/f"{i}.txt").write_text(f"{os.getpid()}");ctx.save({"i":i+1},i+1,n);time.sleep(0.15)
        elif what=="hang":
            p=subprocess.Popen([sys.executable,"-c","import time;time.sleep(60)"],stdin=subprocess.DEVNULL);(ctx.base/"pids").write_text(f"{os.getpid()} {p.pid}");ctx.save({"i":1},0,1);time.sleep(60)
        elif what=="load":  # n: seconds of work, half of it in a second program, with 200 MB of memory and 30 MB written and read
            code="import sys,time\nb=bytearray(200_000_000)\nfor i in range(0,len(b),4096):b[i]=1\nend=time.process_time()+float(sys.argv[1])\nwhile time.process_time()<end:pass\n"
            subprocess.run([sys.executable,"-c",code,str(n/2)],stdin=subprocess.DEVNULL,check=True);end=time.process_time()+n/2
            while time.process_time()<end:pass
            (ctx.out/"done").write_bytes(bytes(30_000_000));(ctx.out/"done").read_bytes()
        elif what=="big":(ctx.out/"big").write_bytes(bytes(n))
        elif what=="noise":sys.stdout.write("x"*n);(ctx.out/"done").write_text("x")
        elif what=="bad":raise ValueError("not possible")
        elif what=="flaky":
            if ctx.checkpoint is None:ctx.save({"i":1},0,1);raise OSError("disk hiccup")
            (ctx.out/"done").write_text("x")
        elif what=="crash":os._exit(5)
        elif what=="link":(ctx.out/"l").symlink_to("/etc/hostname")
        elif what=="junction":
            import _winapi
            _winapi.CreateJunction(str(ctx.work.parents[3]/"inputs"),str(ctx.out/"l"))

worker.TYPES["fake"]=Fake
if __name__=="__main__":worker.child(sys.argv[1],sys.argv[2])
