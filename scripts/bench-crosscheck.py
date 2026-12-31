"""Is a difference between two tools worth a look? Every start and call that Ghidra and the quick map report, sorted by who reports it, against the truth.
Usage: bench-crosscheck.py --work FOLDER [--programs a,b] [--builds a,b] [--ghidra HOME] [--out RESULT.json]
Same programs and truth as bench-engine.py (docs/BENCHMARK.md). An analysis of Ghidra that is missing is made only when --ghidra is given."""
import argparse
import importlib.util
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
s=importlib.util.spec_from_file_location("bench_engine",ROOT/"scripts/bench-engine.py");b=importlib.util.module_from_spec(s);s.loader.exec_module(b)

def judged(target,ghidra,t):
    """{question: {who says it: [right, all]}} for one program."""
    from reverseforge import crosscheck,evidence,knowledge,projects,quickmap
    import shutil
    base=t["base"];fn=t["functions"];owner=b._finder(fn);out={"starts":{},"calls":{}}
    with tempfile.TemporaryDirectory(prefix="rf-cross-") as td:
        p=Path(td)/"p";projects.init(p,"bench","Bench",authorized=True);(p/"runs").mkdir(exist_ok=True)
        shutil.copytree(ghidra,p/"runs/ghidra");quickmap.write(target,p/"runs/map")
        for n in ("ghidra","map"):knowledge.add(p,p/"runs"/n,authorized=True)
        at=time.perf_counter();c=crosscheck.compare(p,json.loads((p/"runs/map/map-run.json").read_text())["input"]["sha256"]);took=time.perf_counter()-at
    real=lambda a:owner(a) is not None and fn[owner(a)][0] not in b.RUNTIME
    def count(q,who,ok):r=out[q].setdefault(who,[0,0]);r[0]+=ok;r[1]+=1
    fa,ca=c["_sides"]["ghidra"];fb,cb=c["_sides"]["map"];top=lambda a:b.root(fn[a][0]);both=set(fa)&set(fb)
    for x in {*fa,*fb}:
        a=int(x,16)-base
        if real(a) and not (x in fa and fa[x][4] or x in fb and fb[x][4]):count("starts","both" if x in both else "only ghidra" if x in fa else "only map",a in fn)
    if "calls" in t:
        true={(top(x),top(y)) for x,y in t["calls"] if type(y) is int}
        for x in both:
            if not real(int(x,16)-base) or int(x,16)-base not in fn:continue
            for y in {*ca[x],*cb[x]}&both:
                q=int(y,16)-base
                if q not in fn or top(int(x,16)-base)==top(q):continue
                count("calls","both" if y in ca[x] and y in cb[x] else "only ghidra" if y in ca[x] else "only map",(top(int(x,16)-base),top(q)) in true)
    return {**{q:{k:{"right":v[0],"all":v[1]} for k,v in sorted(r.items())} for q,r in out.items()},"differences_listed":len(c["rows"]),"seconds":round(took,3)}

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("--work",type=Path,required=True);p.add_argument("--programs",default=",".join(b.PLAN["programs"]));p.add_argument("--builds",default="O2-stripped,O2-bare,windows32-O2-stripped");p.add_argument("--ghidra",type=Path);p.add_argument("--out",type=Path);a=p.parse_args();work=a.work.resolve();results={};total={"starts":{},"calls":{}}
    for name,build in b.chosen(a.programs.split(","),a.builds.split(",")):
        target,full=b.build(work,name,build)
        if a.ghidra:run,_=b.analyze(work,a.ghidra,target)
        else:run=target.parent.parent/("run-"+b.engine())
        if not (run/"cost.json").is_file():continue
        r=results[f"{name} {build}"]=judged(target,run,b.truth(full,"32" if "windows32" in build else "windows" in build))
        for q in total:
            for k,v in r[q].items():x=total[q].setdefault(k,{"right":0,"all":0});x["right"]+=v["right"];x["all"]+=v["all"]
        print(name,build,"|"," | ".join(q+": "+", ".join(f"{k} {v['right']}/{v['all']}" for k,v in r[q].items()) for q in total),"| listed",r["differences_listed"],flush=True)
    print("total",json.dumps(total))
    if a.out:a.out.write_text(json.dumps({"export":b.engine(),"total":total,"results":results},indent=1)+"\n",encoding="utf-8",newline="\n")
if __name__=="__main__":main()
