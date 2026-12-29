"""Is a difference between two engines from the engine, or from Ghidra itself? Analyzes the same program several times with each and compares the exports.
Usage: bench-repeat.py GHIDRA_HOME --work FOLDER --engines NAME=CHECKOUT,NAME=CHECKOUT --builds "lua O2,zlib O0" [--times 3] [--jobs 2] [--out RESULT.json]
A CHECKOUT is a folder with a copy of this repository, such as a git worktree of an older commit. Runs that are there already are not made again."""
import argparse
import hashlib
import importlib.util
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge.detail import Detail  # noqa: E402
_spec=importlib.util.spec_from_file_location("bench_engine",Path(__file__).with_name("bench-engine.py"));bench=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(bench)
ROWS={"functions.jsonl":"address","signatures.jsonl":"address","types.jsonl":"name"}

def read(run):
    """{file: {address or name: {field: digest}}}. The order of the lines is left out on purpose."""
    out={}
    for f,key in ROWS.items():
        rows={}
        for l in (run/f).read_text(encoding="utf-8").splitlines() if (run/f).is_file() else []:
            r=json.loads(l)
            if key in r:rows[str(r[key])]={k:hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest()[:16] for k,v in r.items()}
        out[f]=rows
    d=Detail(run);out["detail"]={k:{n:hashlib.sha256(json.dumps(v,sort_keys=True).encode()).hexdigest()[:16] for n,v in d.function(k).items()} for k in d.index["functions"]}
    return out
def differ(a,b):
    out=[]
    for f in a:
        for k in sorted(a[f].keys()|b[f].keys()):
            x,y=a[f].get(k),b[f].get(k)
            if x!=y:out.append(f"{f} {k}: "+("only in one" if None in (x,y) else ",".join(sorted(i for i in x.keys()|y.keys() if x.get(i)!=y.get(i)))))
    return out
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("ghidra",type=Path);p.add_argument("--work",type=Path,required=True);p.add_argument("--engines",required=True);p.add_argument("--builds",required=True);p.add_argument("--times",type=int,default=3);p.add_argument("--jobs",type=int,default=2);p.add_argument("--out",type=Path)
    a=p.parse_args();work=a.work.resolve();engines={k:Path(v).resolve() for k,v in (e.split("=",1) for e in a.engines.split(","))};builds=[tuple(b.split()) for b in a.builds.split(",")]
    made={b:bench.build(work,*b)[0] for b in builds}
    def one(x):
        (b,e,i)=x;out=work/"repeat"/f"{'-'.join(b)}-{e}-{i}"
        if not (out/"cost.json").is_file():
            if out.exists():raise SystemExit(f"{out} holds a run that did not finish; remove it first")
            subprocess.run([sys.executable,"-c",bench.CHILD,str(made[b]),str(out),str(a.ghidra)],cwd=engines[e],check=True,capture_output=True)
        return x,out
    with ThreadPoolExecutor(a.jobs) as pool:runs=dict(pool.map(one,[(b,e,i) for i in range(a.times) for b in builds for e in engines]))
    result={}
    for b in builds:
        seen={k[1:]:read(v) for k,v in runs.items() if k[0]==b};pairs={"same engine":[],"between engines":[]}
        for x,y in combinations(sorted(seen),2):pairs["same engine" if x[0]==y[0] else "between engines"].append({"runs":[f"{x[0]} {x[1]}",f"{y[0]} {y[1]}"],"differences":differ(seen[x],seen[y])})
        result[" ".join(b)]={"functions":len(next(iter(seen.values()))["functions.jsonl"]),**pairs}
        print(f"\n{' '.join(b)}")
        for how,ps in pairs.items():
            for q in ps:print(f"  {how:16} {q['runs'][0]:12} {q['runs'][1]:12} {len(q['differences'])}",q["differences"][:4])
        sys.stdout.flush()
    if a.out:a.out.write_text(json.dumps({"schema_version":1,"times":a.times,"builds":result},indent=1,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
    print("REPEAT_MEASURED")
if __name__=="__main__":main()
