#!/usr/bin/env python3
"""Check the commands of reverseforge/cloud.py with the static checker of the installed Google Cloud CLI.

Nothing is sent and no sign-in is used: the checker only knows commands, arguments and flags.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import cloud

def check(argv):
    with tempfile.TemporaryDirectory() as d:
        env={k:v for k,v in os.environ.items() if not k.startswith("CLOUDSDK_")};env["CLOUDSDK_CONFIG"]=d
        p=subprocess.run([shutil.which("gcloud"),"meta","lint-gcloud-commands","--command-string="+cloud.show([*argv,"--quiet"])],capture_output=True,text=True,env=env,timeout=120)
    try:r=json.loads(p.stdout)[0]
    except (ValueError,IndexError):return "no answer: "+p.stderr[-200:]
    return None if r.get("success") is True else r.get("error_message") or "refused"

def main():
    if not shutil.which("gcloud"):print("gcloud is not installed");return 2
    d=cloud.steps("example-project","ab"*16,"c"*40);rows=[(s["id"],k,s[k]) for s in d["steps"] for k in ("find","create","again","remove") if s.get(k)]
    if check(["compute","instances","create","x","--no-such-flag=1"]) is None:print("The checker accepts everything, so it proves nothing");return 1
    with ThreadPoolExecutor(4) as pool:found=list(pool.map(lambda r:check(r[2]),rows))
    for (i,k,_),e in zip(rows,found):print(f"{i} {k}: {e or 'ok'}")
    if any(found):return 1
    print("GCLOUD_OK",len(rows),"commands");return 0
if __name__=="__main__":raise SystemExit(main())
