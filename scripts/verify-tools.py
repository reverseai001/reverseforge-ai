#!/usr/bin/env python3
"""Real packages from their official pages: install, test, stop and resume, repair and remove, in a folder of its own.
Nothing outside of --into is changed. python scripts/verify-tools.py --into FOLDER --authorized [--parts java jadx …]"""
import argparse,json,os,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--into",type=Path,required=True);p.add_argument("--authorized",action="store_true");p.add_argument("--parts",nargs="+");a=p.parse_args()
    if not a.authorized:p.error("This downloads about 900 MB. Add --authorized")
    if a.into.exists() and any(a.into.iterdir()):p.error("Give a folder that is new or empty")
    a.into.mkdir(parents=True,exist_ok=True);os.environ["REVERSEFORGE_HOME"]=str(a.into.resolve())
    from reverseforge import needs,toolbox;facts=needs.facts
    parts=a.parts or [k for k,r in toolbox.RECIPES.items() if r["get"] and k!="ghidra"];began=time.monotonic();steps=[]
    def log(m):
        if m.startswith(toolbox.STEP):steps.append({**json.loads(m[len(toolbox.STEP):]),"t":time.monotonic()})
        else:print(m,flush=True)
    def put(ids,stop=toolbox._never):
        q=needs.plan(None,facts(),parts=ids,again=True);print(f"plan: {', '.join(ids)}: {q['download_bytes']//10**6} MB to download",flush=True)
        return needs.install(None,parts=ids,again=True,approve=q["code"],authorized=True,log=log,stop=stop)
    r=put(parts)
    if r["status"]!="ready":print(json.dumps(r["check"],indent=1));raise SystemExit("TOOLS_FAILED: something does not work after the installation")
    rows=needs.installed()["rows"];have={x["id"] for x in rows}
    if not set(parts)<=have:raise SystemExit(f"TOOLS_FAILED: missing {sorted(set(parts)-have)}")
    # A download that is over within a second or two has no speed to tell; the servers of a cloud are that fast. The wait for the first byte is not a part of it.
    pace={}
    for s in steps:
        if s["stage"]=="download" and s.get("done"):pace.setdefault(s["tool"],[]).append(s)
    if not any(s.get("speed") for v in pace.values() for s in v) and any(v[-1]["t"]-v[0]["t"]>=3 for v in pace.values()):raise SystemExit("TOOLS_FAILED: no download told its speed")
    for x in rows:print(f"{x['name']} {x['version']}: {x['bytes']//10**6} MB")
    # A program that the computer has in PATH is used before ours, so ours are also started by their own path.
    for k,arg in (("jdk17","-version"),("cmake","--version"),("gcc","--version")):
        if k not in parts:continue
        exe=toolbox.find(needs.tools_home(),k)/toolbox.RECIPES[k]["exe"];q=subprocess.run([str(exe),arg],stdin=subprocess.DEVNULL,capture_output=True,timeout=120);print(k,(q.stdout or q.stderr).decode(errors="replace").splitlines()[0])
        if q.returncode:raise SystemExit(f"TOOLS_FAILED: {k} does not start")
    if "gcc" in parts:
        c=a.into/"probe.c";c.write_text("#include <stdio.h>\nint main(void){printf(\"%d\",4242);return 0;}\n",encoding="ascii");out=a.into/"probe.exe";subprocess.run([str(toolbox.find(needs.tools_home(),"gcc")/toolbox.RECIPES["gcc"]["exe"]),str(c),"-o",str(out)],check=True,timeout=120)
        if subprocess.run([str(out)],capture_output=True,timeout=60).stdout!=b"4242":raise SystemExit("TOOLS_FAILED: GCC made a wrong program")
    # A stop in the middle leaves the old program as it was, and what was downloaded for the next try.
    one=max(parts,key=lambda k:toolbox.RECIPES[k]["get"][2]);size=toolbox.RECIPES[one]["get"][2];mark=len(steps);seen=[]
    def half():  # counted in pieces of the download, because a server of a cloud gets all of it within a second
        if any(s["tool"]==one and s["stage"]=="download" for s in steps[mark:]):seen.append(1)
        return len(seen)>40
    try:put([one],half);raise SystemExit("TOOLS_FAILED: it did not stop")
    except toolbox.Stopped:pass
    left=sum(x.stat().st_size for x in toolbox.leftovers(needs.tools_home()));print(f"stopped at {left//10**6} of {size//10**6} MB")
    if not 0<left<size or not toolbox.find(needs.tools_home(),one):raise SystemExit("TOOLS_FAILED: the stop lost the download or the program")
    mark=len(steps);r=put([one]);first=next(s for s in steps[mark:] if s["stage"]=="download")
    if r["status"]!="ready" or (first.get("done") or 0)<left:raise SystemExit("TOOLS_FAILED: the repair did not go on from what was there")
    ids=[x["id"] for x in needs.installed()["rows"]];q=needs.remove_plan(ids,facts());r=needs.remove(ids,approve=q["code"],authorized=True,log=log)
    rest=[x.name for x in needs.tools_home().iterdir()]
    if r["status"]!="removed" or needs.installed()["rows"] or rest:raise SystemExit(f"TOOLS_FAILED: left behind {rest}, {r}")
    print(f"TOOLS_OK {len(parts)} programs in {time.monotonic()-began:.0f} s");return 0
if __name__=="__main__":raise SystemExit(main())
