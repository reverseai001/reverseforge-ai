"""Is code of chosen functions as good without an analysis of the whole program? The quick map chooses and gives the starts (readers.escalate), Ghidra reads.
Usage: bench-spots.py GHIDRA_HOME --work FOLDER [--programs a,b] [--build O2-stripped] [--full RUN-NAME] [--large FILE] [--out RESULT.json]
The same functions are taken from an analysis of the whole program that bench-engine.py made before. Three measures, told apart: the number of
parameters, whether the code compiles alone, and whether the program gives the same output with it (docs/BENCHMARK.md)."""
import argparse
import importlib.util
import json
import shutil
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
s=importlib.util.spec_from_file_location("bench_engine",ROOT/"scripts/bench-engine.py");b=importlib.util.module_from_spec(s);s.loader.exec_module(b)

def spots(home,target,out):
    """The way of the job map with deepen, timed: (decision, seconds of the map, seconds of Ghidra, run)."""
    from reverseforge import ghidra,quickmap,readers
    if out.exists():shutil.rmtree(out)
    at=time.perf_counter();quickmap.write(target,out/"map");rows=[json.loads(l) for l in (out/"map/functions.jsonl").read_text(encoding="utf-8").splitlines()];d=readers.escalate(rows,json.loads((out/"map/map-run.json").read_text()),small=0);mapped=time.perf_counter()-at
    # A whole analysis is asked for: here the same functions are read anyway, to have a number for both ways.
    read=d["read"] or sorted(r["address"] for r in sorted(rows,key=lambda r:-r["size"])[:readers.AT_ONCE]);at=time.perf_counter();r=ghidra.decompile(target,out/"deep",home,authorized=True,timeout=900,spots={"read":read,"near":readers.near(rows,read)})
    if r["status"]!="ok":raise SystemExit(f"{target}: {json.dumps(r)[:1500]}")
    return {"decision":d["decision"],"functions":len(rows),"read":len(read),"map_seconds":round(mapped,2),"ghidra_seconds":round(time.perf_counter()-at,1)},read,out/"deep"

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("ghidra",type=Path);p.add_argument("--work",type=Path,required=True);p.add_argument("--programs",default="lua,cjson,zlib,lz4");p.add_argument("--build",default="O2-stripped");p.add_argument("--full");p.add_argument("--large",type=Path,action="append",default=[]);p.add_argument("--out",type=Path);a=p.parse_args();work=a.work.resolve();results={}
    for name in filter(None,a.programs.split(",")):
        target,full=b.build(work,name,a.build);t=b.truth(full,False);whole=target.parent.parent/(a.full or "run-"+b.engine());row,read,run=spots(a.ghidra,target,work/"spots"/name)
        row["whole_seconds"]=json.loads((whole/"cost.json").read_text())["seconds"];want={x:n for x in read if (n:=t["params"].get(int(x,16)-t["base"])) is not None}
        for way,r in (("whole",whole),("spots",run)):
            code={x["address"]:x for x in b.rows_of(r)};s=b.swapped(r,target,name,only=set(read))
            row[way]={"with_code":sum(x in code and code[x]["status"]=="ok" for x in read),"parameters_right":sum(x in code and b.parameters(code[x]["pseudo_c"])==n for x,n in want.items()),"parameters_asked":len(want),**{k:s[k] for k in ("functions","compiled","reached_by_cases","same_behavior")}}
        results[f"{name} {a.build}"]=row;print(name,json.dumps(row),flush=True)
    for f in a.large:row,_,_=spots(a.ghidra,f,work/"spots"/("large-"+f.name));results["large "+f.name]={"size":f.stat().st_size,**row};print(f.name,json.dumps(row),flush=True)
    if a.out:a.out.write_text(json.dumps({"export":b.engine(),"results":results},indent=1)+"\n",encoding="utf-8",newline="\n")
if __name__=="__main__":main()
