"""Every test module of tests/ in a process of its own, some at once. The same tests as `python -m unittest discover -s tests`, in less time.

    python scripts/run-tests.py [--at-once 4]

A module that fails, does not end within ten minutes, or runs no test at all makes this fail, with its whole output."""
import argparse
import concurrent.futures
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO=Path(__file__).resolve().parents[1]
# These fight for one file on purpose, or measure who gets it. They run after the others, one by one, so that the load of other modules decides nothing.
ALONE=("test_v310","test_races")

def one(name):
    start=time.monotonic()
    # A home folder of its own: what a test analyzes must not teach the memory of this computer anything.
    try:
        with tempfile.TemporaryDirectory(prefix="rf-home-",ignore_cleanup_errors=True) as home:p=subprocess.run([sys.executable,"-m","unittest","tests."+name],cwd=REPO,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding="utf-8",errors="replace",timeout=600,env={"REVERSEFORGE_HOME":home,**os.environ})
        text,code=p.stdout,p.returncode
    except subprocess.TimeoutExpired as e:text,code=(e.stdout or b"").decode("utf-8","replace") if isinstance(e.stdout,bytes) else e.stdout or "","no end within ten minutes"
    ran=re.findall(r"^Ran (\d+) tests?",text,re.M);skipped=re.findall(r"skipped=(\d+)",text)
    return name,code,int(ran[-1]) if ran else 0,int(skipped[-1]) if skipped else 0,time.monotonic()-start,text

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("--at-once",type=int,default=min(4,os.cpu_count() or 1));a=p.parse_args()
    names=[f.stem for f in sorted((REPO/"tests").glob("test_*.py"),key=lambda f:-f.stat().st_size)];rows=[]
    def told(r):
        name,code,ran,skipped,took,text=r;rows.append(r);bad=code!=0 or not ran;print(f"{'FAIL' if bad else 'ok  '}  {name:<24} {ran:>4} tests {skipped:>3} skipped {took:6.1f} s",flush=True)
        if bad:print(text,flush=True)
    with concurrent.futures.ThreadPoolExecutor(a.at_once) as pool:
        for r in concurrent.futures.as_completed([pool.submit(one,n) for n in names if n not in ALONE]):told(r.result())
    for n in names:
        if n in ALONE:told(one(n))
    bad=sorted(r[0] for r in rows if r[1]!=0 or not r[2]);print(f"{'TESTS_FAILED '+' '.join(bad) if bad else 'TESTS_OK'}  {len(rows)} modules, {sum(r[2] for r in rows)} tests, {sum(r[3] for r in rows)} skipped");return 1 if bad else 0

if __name__=="__main__":raise SystemExit(main())
