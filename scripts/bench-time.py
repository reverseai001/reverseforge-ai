"""Time and memory of two engines on the same programs: one analysis at a time, engines in turn, in rounds. Only worth something on a machine that does nothing else.
Usage: bench-time.py GHIDRA_HOME --work FOLDER --engines 5.1.0=CHECKOUT,now=CHECKOUT [--builds "lua O2-stripped,zlib O2-stripped"] [--times 2] --out RESULT.json [--note TEXT]
A CHECKOUT is a folder with a copy of this repository, such as a git worktree of an older commit. The load of the machine before each run is kept with the result."""
import argparse
import importlib.util
import json
import os
import shutil
import statistics
import subprocess
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
_spec=importlib.util.spec_from_file_location("bench_engine",Path(__file__).with_name("bench-engine.py"));bench=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(bench)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("ghidra",type=Path);p.add_argument("--work",type=Path,required=True);p.add_argument("--engines",required=True);p.add_argument("--builds",default=",".join(f"{n} O2-stripped" for n in ("cjson","zlib","tinyxml2","lua","lz4","pugixml")));p.add_argument("--times",type=int,default=2);p.add_argument("--out",type=Path,required=True);p.add_argument("--note",default="");a=p.parse_args()
    work=a.work.resolve();engines={k:Path(v).resolve() for k,v in (e.split("=",1) for e in a.engines.split(","))};builds=[tuple(b.split()) for b in a.builds.split(",")];made={b:bench.build(work,*b)[0] for b in builds};results={}
    for n in range(a.times):
        for b in builds:
            for e in list(engines)[::1 if n%2 else -1]:  # who goes first changes with the round
                out=work/"time"/f"{'-'.join(b)}-{e}-{n}"
                if out.exists():raise SystemExit(f"{out} is there already; choose another work folder")
                load=round(os.getloadavg()[0],2) if hasattr(os,"getloadavg") else None
                subprocess.run([sys.executable,"-c",bench.CHILD,str(made[b]),str(out),str(a.ghidra)],cwd=engines[e],check=True,capture_output=True);cost=json.loads((out/"cost.json").read_text(encoding="utf-8"))
                results.setdefault(" ".join(b),{}).setdefault(e,[]).append({**cost,"bytes":sum(f.stat().st_size for f in out.rglob("*") if f.is_file() and f.name!="cost.json"),"load_before":load});shutil.rmtree(out);print(n," ".join(b),e,results[" ".join(b)][e][-1],flush=True)
                a.out.write_text(json.dumps({"schema_version":1,"note":a.note,"results":results},indent=1,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
    mean=lambda b,e,k:statistics.mean(r[k] for r in results[b][e])
    for b in results:print(b,"; ".join(f"{e}: {mean(b,e,'seconds'):.1f} s, {mean(b,e,'peak_mib'):.0f} MiB, {mean(b,e,'bytes')/1000:.0f} kB" for e in engines))
    print("TIME_MEASURED")
if __name__=="__main__":main()
