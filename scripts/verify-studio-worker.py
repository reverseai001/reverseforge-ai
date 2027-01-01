"""The way of the window, with the Python of the engine and another one for the worker, as on the owner's computer.

    python scripts/verify-studio-worker.py --env FOLDER --backend model --device cpu --authorized

FOLDER is an environment that is there. It is started and not changed. The list of projects, the choice of the environment and the
project of this check are made in a temporary folder. The models are used where they are; none is downloaded.
"""
import argparse
import json
import os
import platform
import sys
import tempfile
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("--env",type=Path,required=True);p.add_argument("--backend",choices=("lanczos","model"),default="model");p.add_argument("--device",choices=("cpu","gpu"),default="cpu");p.add_argument("--authorized",action="store_true");a=p.parse_args()
    if not a.authorized:p.error("Add --authorized to allow starting the Python of that folder")
    from reverseforge import upscale
    os.environ["REVERSEFORGE_MODELS"]=str(upscale.models_home());out=None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        os.environ["REVERSEFORGE_HOME"]=str(Path(t)/"home")
        from reverseforge import needs,studio
        from PIL import Image
        s=studio.Service()
        def call(method,**params):
            r=studio.answer(s,json.dumps({"id":1,"method":method,"params":{**params,**({"confirmed":True} if studio.METHODS[method].changes else {})}}))
            if "error" in r:raise SystemExit(f"{method}: {r['error']['message']}")
            return r["result"]
        try:
            call("tools.use",folder=str(a.env.resolve()));tools=call("tools.list",again=True,probe=a.device=="gpu");print(f"engine: Python {platform.python_version()}; worker: Python {tools['worker']['python']}, starts: {tools['worker']['ok']}")
            pid=call("projects.create",parent=t,slug="check",title="Check")["id"];image=Path(t)/"original.png";im=Image.new("RGB",(64,64));im.putdata([((x*7)%256,(y*5)%256,(x*y)%256) for y in range(64) for x in range(64)]);im.save(image)
            f=call("files.import",project=pid,path=str(image))["id"];params={"class":"color","scale":2,"backend":a.backend,**({"device":a.device,"model":"pbrify-span-v4"} if a.backend=="model" else {})}
            job=call("jobs.start",project=pid,type="texture-upscale",files=[f],params=params)["job_id"];start=time.monotonic();print("start of the worker:",call("workers.start",project=pid)["status"]);end=start+600
            while (r:=call("jobs.show",project=pid,job=job))["state"] in ("queued","running") and time.monotonic()<end:time.sleep(0.5)
            if r["state"]!="done":raise SystemExit(f"The job ended as {r['state']}: {r.get('error')}\n{r.get('log')}")
            w=call("workers.list")["projects"][0]["start"];size=call("images.show",project=pid,job=job,output=r["outputs"][0]["path"]);print(f"job: {r['state']} in {time.monotonic()-start:.1f} s, attempt {r['attempt']}, {size['width']}x{size['height']}, used {json.dumps(r['used'])}")
            assert w["state"]=="started" and w["python"]==tools["worker"]["python"] and (size["width"],size["height"])==(128,128);out=w["python"]
        finally:s.close()
    print(f"STUDIO_WORKER_OK ({a.backend}, {a.device}, Python {out})")

if __name__=="__main__":main()
