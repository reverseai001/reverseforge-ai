"""Measure one large program that was built here, against its own symbols, relocations and DWARF. docs/BENCHMARK.md 16.
Usage: bench-large.py TARGET FULL RUN [RUN ...] [--out RESULT.json]
TARGET is the stripped program, FULL the same code with names, DWARF and the relocations of the linker, RUN a folder that decompile or map wrote for TARGET."""
import argparse
import importlib.util
import json
import pickle
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
_spec=importlib.util.spec_from_file_location("bench_engine",ROOT/"scripts/bench-engine.py");bench=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(bench)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("target",type=Path);p.add_argument("full",type=Path);p.add_argument("runs",type=Path,nargs="+");p.add_argument("--out",type=Path);a=p.parse_args()
    if bench.text(a.target)!=bench.text(a.full):raise SystemExit("The code of both programs differs")
    kept=a.full.with_name(a.full.name+"-"+bench.text(a.full)[1][:16]+".truth")
    if not kept.is_file():kept.write_bytes(pickle.dumps(bench.truth(a.full,"")))  # reading the DWARF takes most of the time
    t=pickle.loads(kept.read_bytes());out={"schema_version":1,"size":a.target.stat().st_size,"true_functions":len(t["functions"]),"runs":{}}
    for run in a.runs:
        r=bench.find(run,t);out["runs"][run.name]=r;bench.show(run.name,"",{"size":out["size"],"cost":"","find":r})
    if a.out:a.out.write_text(json.dumps(out,indent=1,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
if __name__=="__main__":main()
