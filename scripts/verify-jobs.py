"""Pilot for jobs and workers with one original program: inspect it, decompile it with Ghidra, and enlarge one original image.

A worker is killed while Ghidra runs, and a second worker has to finish the same job. Run it on any computer:

    python scripts/verify-jobs.py --location local|cloud [--ghidra FOLDER] [--probe-gpu]
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import artifacts,capabilities,jobs,knowledge,projects,worker

def rf(*args,**kw):return subprocess.Popen([sys.executable,"-m","reverseforge.cli",*map(str,args)],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,**kw)

def main():
    p=argparse.ArgumentParser();p.add_argument("--location",choices=("local","cloud"),required=True);p.add_argument("--ghidra",type=Path);p.add_argument("--probe-gpu",action="store_true");a=p.parse_args()
    if a.ghidra:os.environ["GHIDRA_HOME"]=str(a.ghidra.resolve())
    caps=capabilities.discover(probe=a.probe_gpu);print("capabilities:",json.dumps({k:v for k,v in caps.items() if k!="scope"}))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        root=Path(t)/"project";projects.init(root,"job-pilot","Job pilot",authorized=True);program=root/"inputs/timesheet.exe"
        subprocess.run(["gcc","-O1","-g0","-o",str(program),str(ROOT/"examples/desktop/timesheet.c")],check=True)
        add=lambda rel:artifacts.add(root,rel,authorized=True,origin="original fixture of this repository",sensitivity="shareable")["id"]
        ident=add("inputs/timesheet.exe");q=jobs.Queue(root);todo=[jobs.describe(root,"inspect",[ident],mode=a.location)]
        if "ghidra" in caps["tools"]:todo.append(jobs.describe(root,"decompile",[ident],mode=a.location,params={"max_functions":1500}))
        if "pillow" in caps["packages"]:
            from PIL import Image
            Image.effect_noise((256,256),40).convert("RGB").save(root/"inputs/noise.png");todo.append(jobs.describe(root,"texture-2x",[add("inputs/noise.png")],mode=a.location))
        for s in todo:q.submit(s)
        other="local" if a.location=="cloud" else "cloud";r=worker.work(root,location=other,authorized=True,keep_free=0);assert not r["jobs"] and len(r["not_for_this_worker"])==len(todo),r;print(f"a {other} worker took nothing: OK")
        killed=None
        if len(todo)>1 and todo[1]["type"]=="decompile":
            job=todo[1]["job_id"];w=rf("worker-run",root,"--location",a.location,"--keep-free",0,"--authorized");end=time.monotonic()+120
            while q.show(job)["state"]!="running":
                if time.monotonic()>end or w.poll() is not None:raise SystemExit("The first worker did not start Ghidra: "+w.communicate()[0].decode(errors="replace"))
                time.sleep(0.2)
            time.sleep(4);w.kill();w.communicate();killed=job;print("worker killed while Ghidra ran")
        start=time.monotonic()
        # The second worker waits until the lease of the killed one has ended.
        w=rf("worker-run",root,"--location",a.location,"--keep-free",0,"--idle-seconds",jobs.LEASE+15,"--max-jobs",len(q.list("queued"))+len(q.list("running")),"--authorized");out=w.communicate(timeout=900)[0].decode(errors="replace")
        for s in todo:
            r=q.show(s["job_id"]);assert r["state"]=="done",(r,out,(jobs.folder(root,s["job_id"])/"log.txt").read_text(errors="replace")[-3000:]);d=worker.check_result(root,s["job_id"]);print(f"{s['type']}: done, attempt {r['attempt']}, {d['seconds']} s, {len(d['files'])} files, {d['bytes']} bytes")
        if killed:
            assert q.show(killed)["attempt"]==2;d=knowledge.add(root,root/"runs/jobs"/killed/"out",authorized=True);print("knowledge index from the job result:",{k:d[k] for k in d if k in ("status","functions","binary")})
        print(f"second worker: {time.monotonic()-start:.0f} s including the wait for the lease");print(f"JOBS_OK ({a.location}, {caps['os']})")
main()
