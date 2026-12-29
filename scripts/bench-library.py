#!/usr/bin/env python3
"""Measure reverseforge/libraries.py: which functions of a stripped program get the right library name, and what it says about programs without the library.

Programs of our own (benchmarks/drivers/host.c and host2.c) carry cJSON and zlib, and LZ4, built in several ways. The references come from other programs, builds
and versions. The truth is the symbol table of the unstripped twin, which the engine never sees. Same requirements and work folder as bench-engine.py."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse
import importlib.util
import json
import re
import shutil
import sys
import time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
_s=importlib.util.spec_from_file_location("bench_engine",ROOT/"scripts/bench-engine.py");bench=importlib.util.module_from_spec(_s);_s.loader.exec_module(bench)
HOSTS={"gcc O1":["gcc","-O1"],"gcc O2":["gcc","-O2"],"gcc O3":["gcc","-O3"],"gcc Os":["gcc","-Os"],"clang O2":["clang","-O2"],"static O2":["gcc","-O2","-static"]}
REFERENCES={"zlib 1.3.1":("zlib","O2",None),"zlib old":("zlib","O2","older"),"cjson":("cjson","O2",None),"lua":("lua","O2",None),"lz4":("lz4","O2",None),"libc":("lua","static",None)}
WITHOUT=[("lua","O2-stripped"),("tinyxml2","O2-stripped"),("pugixml","O2-stripped"),("lz4","O2-stripped"),("cjson","O2-stripped"),("zlib","O2-stripped")]

def host(work,label,which="host"):
    """Our program with its libraries: (stripped, with names)."""
    cc,*flags=HOSTS[label];to=work/"build"/which/label.replace(" ","-");target,full=to/"target/host",to/"truth/host"
    if target.is_file():return target,full
    for f in (target,full):f.parent.mkdir(parents=True,exist_ok=True)
    z,c,l=(bench.source(work,n) for n in ("zlib","cjson","lz4"));files=[*(z/s for s in bench.PLAN["programs"]["zlib"]["sources"]),c/"cJSON.c"] if which=="host" else [l/s for s in bench.PLAN["programs"]["lz4"]["sources"]]
    bench.sh(cc,*flags,"-g","-w","-ffunction-sections","-DHAVE_UNISTD_H","-DHAVE_STDARG_H","-I",z,"-I",c,"-I",l/"lib",*files,bench.BENCH/"drivers"/(which+".c"),"-lm","-o",full);bench.sh("strip","-o",target,full);return target,full
def static_lua(work):
    p=bench.PLAN["programs"]["lua"];src=bench.source(work,"lua");to=work/"build/lua/static-O2";target=to/"target/lua"
    if not target.is_file():target.parent.mkdir(parents=True,exist_ok=True);bench.sh("gcc","-O2","-w","-static",*(src/s for s in p["sources"]),"-lm","-o",target)
    return target
def symbols(path):
    """{offset: every name that this place has}."""
    out=defaultdict(set)
    for l in bench.sh("nm",path).splitlines():
        m=re.match(r"([0-9a-f]+) [TtWwiV] (\S+)$",l)
        if m:out[int(m[1],16)].add(bench.root(m[2]))
    return out
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("ghidra",type=Path);p.add_argument("--work",type=Path,required=True);p.add_argument("--out",type=Path);a=p.parse_args()
    from reverseforge import libraries
    work=a.work.resolve();made={(w,h):host(work,h,w) for w in ("host","host2") for h in HOSTS if w=="host" or "static" not in h};made.update({(n,b):bench.build(work,n,b) for n,b in [*WITHOUT,("zlib","O2"),("cjson","O2"),("lua","O2"),("lz4","O2")]});made["zlib old","O2"]=bench.build(work,"zlib","O2",bench.PLAN["older"]["zlib"]);one=static_lua(work);made["lua","static"]=(one,one)
    with ThreadPoolExecutor(2) as pool:runs=dict(zip(made,pool.map(lambda x:bench.analyze(work,a.ghidra,made[x][0])[0],made)))
    place=work/"references";shutil.rmtree(place,ignore_errors=True);place.mkdir();refs={}
    for label,(name,b,old) in REFERENCES.items():
        key=(f"{name} old" if old else name,b);to=place/(label.replace(" ","-")+".rflib")
        if label=="libc":info=libraries.make(runs[key],to,name="libc",version="glibc",without=[place/"lua.rflib"],authorized=True)
        else:info=libraries.make(runs[key],to,name=name,version=(bench.PLAN["older"][name]["tag"] if old else bench.PLAN["programs"][name]["tag"]).lstrip("v"),only=ours(work,name),authorized=True)
        refs[label]=to;print(f"reference {label:11} {info['functions']:5} functions, {info['with_signature']:5} with a signature, {info['bytes']:8} bytes",flush=True)
    names={k:{f["name"] for f in libraries.read(v)["functions"]} for k,v in refs.items()};out={"references":{k:len(v) for k,v in names.items()},"programs":{}}
    def measure(key,use,has):
        base=json.loads((runs[key]/"detail.json").read_text())["program"]["image_base"];base=int(base,16);known=symbols(made[key][1]);known={x+(base if base==0x100000 else 0):n for x,n in known.items()};at=time.monotonic();r=libraries.recognize(runs[key],[refs[u] for u in use],authorized=True);took=time.monotonic()-at;right=wrong=doubt=0;bad=[];there=set()
        exported={int(x["address"],16) for x in bench.rows_of(runs[key]) if ":" not in x["address"]}
        for x in r["functions"]:
            real=known.get(int(x["address"],16),set())
            if "ambiguous" in x:doubt+=1;continue
            if bench.root(x["name"]) in real:right+=1
            else:wrong+=1;bad.append([x["name"],sorted(real)[:3],x["library"],x["method"],x["similarity"],x["score"]])
        want={x for x,n in known.items() if x in exported and any(n&{bench.root(m) for m in names[u]} for u in use if u in has)};n=len(want)
        row={"right":right,"wrong":wrong,"ambiguous":doubt,"in_program":n,"missed":n-right,"recall":round(right/n,4) if n else None,"precision":round(right/(right+wrong),4) if right+wrong else None,"libraries":{x["library"]:x["present"] for x in r["libraries"]},"alone":sum(len(x["alone"]) for x in r["libraries"]),"functions":r["functions_in_program"],"seconds":round(took,1),"wrong_names":bad[:40]}
        out["programs"][f"{' '.join(key)} with {', '.join(use)}"]=row;print(f"{' '.join(key):24} {'+'.join(use):28} right {right:4} of {n:4}  wrong {wrong:3}  ambiguous {doubt:3}  alone {row['alone']:2}  said present: {[k for k,v in row['libraries'].items() if v]}  {took:.1f} s",flush=True)
    for h in HOSTS:
        measure(("host",h),["zlib 1.3.1","cjson","lua"],{"zlib 1.3.1","cjson"});measure(("host",h),["zlib old"],{"zlib old"})
    for h in HOSTS:
        if ("host2",h) in made:measure(("host2",h),["lz4","zlib 1.3.1","cjson","lua"],{"lz4"})
    measure(("host","static O2"),["libc","zlib 1.3.1","cjson"],{"libc","zlib 1.3.1","cjson"});measure(("host","gcc O2"),["libc"],set())
    for key in WITHOUT:measure(key,[u for u in refs if u.split()[0]!=key[0]],set())
    if a.out:a.out.write_text(json.dumps({"schema_version":1,"export":bench.engine(),**out},indent=1,sort_keys=True)+"\n")
    print("LIBRARY_MEASURED")
def ours(work,name):
    """A pattern with the functions of the library, from its own objects, so the test program around it is not learned."""
    found=set()
    for s in bench.PLAN["programs"][name]["sources"]:
        for o in (work/"build").glob(f"{name}*/O2/{Path(s).name}.o"):
            found|={l.split()[-1] for l in bench.sh("nm",o).splitlines() if len(l.split())==3 and l.split()[1] in "Tt"}
    return r"^(?:"+"|".join(sorted({re.escape(bench.root(f)) for f in found}))+r")(?:\.\w+)*$"
if __name__=="__main__":main()
