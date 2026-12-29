#!/usr/bin/env python3
"""Measure reverseforge/match.py: how many functions of a stripped program get the right name from another build or version.

The names come from the symbols of the unstripped twin, which match.py never sees. In the last pairs the programs have nothing
in common, so every pair that is reported there is false. Same requirements and work folder as bench-engine.py."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import importlib.util
import json
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
_s=importlib.util.spec_from_file_location("bench_engine",ROOT/"scripts/bench-engine.py");bench=importlib.util.module_from_spec(_s);_s.loader.exec_module(bench)
PAIRS=[("zlib old O2","zlib O2-stripped"),("zlib O2","zlib O3-stripped"),("cjson O2","cjson O3-stripped"),("cjson O0","cjson O2-stripped"),("lua O2","lua O2-bare"),("lua O2","lua O3-stripped"),("tinyxml2 O2","tinyxml2 O3-stripped"),
       ("lz4 old O2","lz4 O2-stripped"),("lz4 O2","lz4 O3-stripped"),("pugixml old O2","pugixml O2-stripped"),("pugixml O2","pugixml O3-stripped"),
       ("zlib O2","lua O2-stripped"),("zlib O2","cjson O2-stripped"),("lua O2","zlib O2-stripped"),("tinyxml2 O2","pugixml O2-stripped"),("pugixml O2","tinyxml2 O2-stripped")]

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("ghidra",type=Path);p.add_argument("--work",type=Path,required=True);p.add_argument("--only",default="");p.add_argument("--packs",action="store_true",help="also ask the questions of bench-engine.py before and after the names came over");p.add_argument("--out",type=Path);a=p.parse_args()
    from reverseforge import match
    work=a.work.resolve();todo=[x for x in PAIRS if a.only in " ".join(x)];made={}
    for side in dict.fromkeys(s for x in todo for s in x):
        name,*old,b=side.split();made[side]=bench.build(work,name,b,bench.PLAN["older"][name] if old else None)
    with ThreadPoolExecutor(2) as pool:runs=dict(zip(made,pool.map(lambda s:bench.analyze(work,a.ghidra,made[s][0])[0],made)))
    def names(side):
        t=bench.truth(made[side][1],False);return {x+t["base"]:bench.root(m) for x,(m,_) in t["functions"].items() if m not in bench.RUNTIME and ".cold" not in m}
    known={s:names(s) for s in made};loaded={s:match.load(r)[1] for s,r in runs.items()};out={}
    for x,y in todo:
        at=time.monotonic();found=match.pairs(loaded[x],loaded[y]);seconds=time.monotonic()-at;A,B=known[x],known[y];both=set(A.values())&set(B.values());good=Counter();bad=Counter();wrong=[]
        for i,(j,method,score,like) in found.items():
            p,q=A.get(loaded[x][i]["offset"]),B.get(loaded[y][j]["offset"])
            if p is None or q is None:continue  # Start files and imported functions.
            if p==q:good[method]+=1
            else:bad[method]+=1;wrong.append([p,q,method,score,like])
        n,m=sum(good.values()),sum(bad.values());r={"in_both":len(both),"right":n,"wrong":m,"recall":round(n/len(both),4) if len(both)>3 else None,"precision":round(n/(n+m),4) if n else None,"right_by":dict(good),"wrong_by":dict(bad),"seconds":round(seconds,2),"wrong_pairs":wrong}
        out[f"{x} -> {y}"]=r;print(f"{x:16}-> {y:20} right {n:4} of {len(both):4} {'' if r['recall'] is None else format(r['recall'],'6.1%'):6} wrong {m:3}  {dict(good)} {dict(bad)} {seconds:.1f} s",flush=True)
    packs={}
    if a.packs:
        import tempfile
        from reverseforge.evidence import digest_object
        with tempfile.TemporaryDirectory(dir=work) as scratch:
            for x,y in todo:
                name,*old,b=y.split()
                if x.split()[0]!=name or name not in bench.ASKED:continue
                to=Path(scratch)/digest_object([x,y])[:12];at=time.monotonic();match.carry(runs[x],runs[y],to,authorized=True);took=time.monotonic()-at;t=bench.truth(made[y][1],False)
                r={"carry_seconds":round(took,1),"before":bench.query(runs[y],t,name,b,scratch),"after":bench.query(to,t,name,b,scratch),"after_asked_by_name":bench.query(to,t,name,b,scratch,"text"),"before_asked_by_name":bench.query(runs[y],t,name,b,scratch,"text")};packs[f"{x} -> {y}"]=r
                print(f"{x} -> {y}, names in {took:.1f} s");[print(f"   {k:22}",{n:v for n,v in r[k].items() if n!="rows"},flush=True) for k in ("before","after","before_asked_by_name","after_asked_by_name")]
    if a.out:a.out.write_text(json.dumps({"schema_version":1,"export":bench.engine(),"pairs":out,**({"packs":packs} if packs else {})},indent=1,sort_keys=True)+"\n")
    print("MATCH_MEASURED")
if __name__=="__main__":main()
