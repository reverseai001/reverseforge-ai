"""Compare ways to find functions and calls quickly: the quick map, Rizin, and an analysis of Ghidra that bench-engine.py already made.
Usage: bench-map.py --work FOLDER [--rizin PROGRAM] [--programs a,b] [--builds a,b] [--large FILE] [--out RESULT.json]
Same programs, same truth and same scoring as bench-engine.py (docs/BENCHMARK.md). Needs capstone and pyelftools. Rizin only reads the file."""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
s=importlib.util.spec_from_file_location("bench_engine",ROOT/"scripts/bench-engine.py");b=importlib.util.module_from_spec(s);s.loader.exec_module(b)
MAP="import sys;from reverseforge.quickmap import write;write(sys.argv[1],sys.argv[2])"

def timed(args,**k):
    """Seconds and the largest memory of one process of its own."""
    at=time.perf_counter();p=subprocess.Popen(args,cwd=ROOT,stdin=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**k);_,code,use=os.wait4(p.pid,0);p.returncode=os.waitstatus_to_exitcode(code)
    return {"seconds":round(time.perf_counter()-at,2),"peak_mib":use.ru_maxrss//1024,"code":p.returncode}
def rizin(exe,target,out,level,shift):
    """Rizin's list of functions with their references, written in the shape that the scoring reads."""
    out.mkdir(parents=True,exist_ok=True);raw=out/"rizin.json"
    with raw.open("wb") as f:cost=timed([exe,"-N","-q","-2","-e","scr.color=0","-c",level+";aflj",str(target)],stdout=f)
    text=raw.read_bytes().decode("utf-8","replace");rows=json.loads(text[text.index("["):]) if "[" in text else [];names={r["offset"]:r["name"] for r in rows};plain=lambda n:re.sub(r"^(?:sym\.)?(?:imp\.|sub\.[\w.]+?\.dll_|unk\.)?","",n);made=[]
    for r in rows:
        refs=[]
        for x in r.get("callrefs",[])+r.get("datarefs",[]):
            t=x["to"];call=x["type"]=="CALL" or x["type"]=="CODE" and t in names and t!=r["offset"]
            if call or x["type"]=="DATA":refs.append({"kind":"call" if call else "data","site":"","target":f"{t+shift:08x}","target_name":plain(names.get(t,"")) if call else ""})
        if ".imp." not in r["name"]:made.append({"name":r["name"],"address":f"{r['offset']+shift:08x}","status":"ok","pseudo_c":"","xrefs":refs})
    (out/"functions.jsonl").write_text("".join(json.dumps(x)+"\n" for x in made),encoding="utf-8");return cost

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("--work",type=Path,required=True);p.add_argument("--rizin");p.add_argument("--programs",default=",".join(b.PLAN["programs"]));p.add_argument("--builds",default="O2-stripped,O2-bare,O3-stripped");p.add_argument("--large",type=Path,action="append",default=[]);p.add_argument("--out",type=Path);a=p.parse_args();work=a.work.resolve();results={}
    ways=["map",*(["rizin aa","rizin aaa"] if a.rizin else [])]
    def run(way,target,out,shift):
        if way=="map":return timed([sys.executable,"-c",MAP,str(target),str(out)],env={**os.environ,"PYTHONPATH":str(ROOT)})
        return rizin(a.rizin,target,out,way.split()[1],shift)
    for name,build in b.chosen([x for x in a.programs.split(",") if x],[x for x in a.builds.split(",") if x]):
        target,full=b.build(work,name,build);truth=b.truth(full,"32" if "windows32" in build else "windows" in build);row=results[f"{name} {build}"]={"size":target.stat().st_size}
        for way in ways:
            out=work/"quick"/name/build/way.replace(" ","-");cost=run(way,target,out,truth["base"]);f=b.find(out,truth) if cost["code"]==0 else {};row[way]={**cost,**{k:f[k] for k in ("functions","calls","function_pointers","export_bytes") if k in f}}
        for g in sorted((target.parent.parent).glob("run-*/cost.json")):row["ghidra"]={**json.loads(g.read_text()),**{k:v for k,v in b.find(g.parent,truth).items() if k in ("functions","calls","function_pointers","export_bytes")}}
        say=lambda w:f"{w}: "+" ".join(f"{k[:4]} {100*row[w][k]['recall']:.1f}/{100*row[w][k]['precision']:.1f}" for k in ("functions","calls") if row[w].get(k) and row[w][k]["recall"] is not None and row[w][k]["precision"] is not None)+f" {row[w]['seconds']}s {row[w].get('peak_mib')}MiB"
        print(name,build,"|"," | ".join(say(w) for w in (*ways,*(["ghidra"] if "ghidra" in row else []))),flush=True)
    for f in a.large:
        row=results["large "+f.name]={"size":f.stat().st_size,"sha256":hashlib.sha256(f.read_bytes()).hexdigest()}
        for way in ways:
            out=work/"quick"/("large-"+f.name)/way.replace(" ","-");out.mkdir(parents=True,exist_ok=True);row[way]=run(way,f,out,0);x=out/"functions.jsonl";row[way]["functions_listed"]=sum(1 for _ in x.open(encoding="utf-8")) if x.is_file() else None
        print(f.name,json.dumps(row),flush=True)
    if a.out:a.out.write_text(json.dumps({"rizin":a.rizin and subprocess.run([a.rizin,"-v"],capture_output=True,text=True).stdout.splitlines()[0],"processors":os.cpu_count(),"map_sha256":hashlib.sha256((ROOT/"reverseforge/quickmap.py").read_bytes()).hexdigest(),"results":results},indent=1)+"\n",encoding="utf-8",newline="\n")
if __name__=="__main__":main()
