"""Measure reverseforge/versions.py: which functions of a new version need no analysis, found from the two files. docs/BENCHMARK.md 17.
Usage: bench-versions.py --work FOLDER [--pairs "zlib old O2 > zlib O2-stripped;..."] [--files OLD OLD_FULL NEW NEW_FULL] [--out RESULT.json] [--show]
The truth is the one of bench-changes.py: the bytes of each function and what every address in it stands for, from the linker. The engine sees stripped programs."""
import argparse
import importlib.util
import json
import sys
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
def _load(n):s=importlib.util.spec_from_file_location(n.replace("-","_"),ROOT/f"scripts/{n}.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
changes=_load("bench-changes");bench=changes.bench

def measure(job):
    title,old,old_full,new,new_full,show=job
    from reverseforge import versions
    r=versions.compare(old,new);A,B=changes.meaning(old_full),changes.meaning(new_full);base=r["new"]["format"]=="ELF" and 0x100000 or 0
    at=lambda s:int(s,16)-base;named=defaultdict(list);[named[n].append(v) for n,v in A.values()];tally=Counter();bad=[];open_=[]
    same={at(y):at(x) for x,y in r["same"]};pairs={**same,**{at(y):at(x) for x,y in r["changed"]}};known={at(x) for x in r["new_ones"]}|set(pairs)
    for a,(n,v) in B.items():
        if a not in known:tally["start not found"]+=1;continue
        p=A.get(pairs.get(a));really=v in named.get(n,()) or bool(p and p[1]==v)
        if a in same:
            if really:tally["same, right"]+=1
            elif p and changes._empty(p[1])==changes._empty(v):tally["same, open"]+=1;open_.append(n)
            else:tally["same, wrong"]+=1;bad.append([n,p and p[0]])
        else:tally["read again, needed" if not really else "read again, not needed"]+=1
        if p:tally["paired"]+=1;tally["paired with another name"]+=bench.root(p[0])!=bench.root(n)
    true=tally["same, right"]+tally["read again, not needed"];row={"functions":len(B),"really_same":true,**dict(sorted(tally.items())),"found_share":round(tally["same, right"]/true,4) if true else None,"wrong":bad[:20],"seconds":r["seconds"]}
    print(f"{title:36} same {tally['same, right']:5} of {true:5}  wrong {len(bad):3}  open {len(open_):3}  other name {tally['paired with another name']:3}  to read {len(r['changed'])+len(r['new_ones']):5} of {r['functions']['new']:5}  {r['seconds']} s"+(f"\n    {bad[:12]}" if show and bad else ""),flush=True);return title,row
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--work",type=Path);p.add_argument("--pairs",default=";".join(f"{a} > {b}" for a,b in changes.PAIRS));p.add_argument("--files",type=Path,nargs=4);p.add_argument("--out",type=Path);p.add_argument("--show",action="store_true");a=p.parse_args();jobs=[]
    if a.files:jobs.append((a.files[2].parent.name,*a.files,a.show))
    else:
        for pair in a.pairs.split(";"):
            sides=[]
            for s in pair.split(">"):name,*old,b=s.split();sides+=bench.build(a.work.resolve(),name,b,bench.PLAN["older"][name] if old else None)
            jobs.append((pair.strip(),*sides,a.show))
    with ProcessPoolExecutor(2) as pool:out=dict(pool.map(measure,jobs))
    if a.out:a.out.write_text(json.dumps({"schema_version":1,"pairs":out},indent=1,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
    print("VERSIONS_MEASURED")
if __name__=="__main__":main()
