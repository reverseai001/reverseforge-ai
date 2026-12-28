"""Measure searches and context packs on two original programs, with real Ghidra output, with and without symbols.
Usage: verify-knowledge.py GHIDRA_HOME [--runs FOLDER]. FOLDER keeps the Ghidra runs, so a second measurement skips Ghidra.
The questions in both tasks.json files were written before the first measurement."""
import argparse
import json
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from reverseforge.evidence import load_packet,prepare
from reverseforge.ghidra import decompile
from reverseforge.knowledge import add,overview,pack
from reverseforge.projects import init

ROOT=Path(__file__).resolve().parents[1]/"examples"
SOURCES={"greenhouse":ROOT/"knowledge","timesheet":ROOT/"desktop"}
WINDOWS="x86_64-w64-mingw32-gcc"

def runs(home,folder):
    """{build: (run, run with names, questions)}. Each binary gets its own folder, because Ghidra reads a PDB that lies next to it."""
    out={};todo=[]
    for name,where in SOURCES.items():
        for system,cc in (("linux","gcc"),*((("windows",WINDOWS),) if name=="timesheet" and shutil.which(WINDOWS) else ())):
            full,bare=(folder/f"{name}-{system}{x}/{name}" for x in ("","-stripped"));out[full.parent.name]=(full.parent/"run",full.parent/"run",where);out[bare.parent.name]=(bare.parent/"run",full.parent/"run",where)
            if not full.is_file():
                for p in (full,bare):p.parent.mkdir(parents=True)
                subprocess.run([cc,"-O1","-fno-inline","-w",where/(name+".c"),"-o",full],check=True);full=full if full.is_file() else full.with_suffix(".exe").rename(full);subprocess.run([cc[:-3]+"strip","-o",bare,full],check=True)
            todo+=[p for p in (full,bare) if not (p.parent/"run/ghidra-run.json").is_file()]
    one=lambda p:decompile(p,p.parent/"run",home,authorized=True,max_functions=1500)
    # The first start creates Ghidra's settings folder. Two first starts at once can fail, so it runs alone.
    first=[one(p) for p in todo[:1]]
    with ThreadPoolExecutor(2) as pool:
        for r in (*first,*pool.map(one,todo[1:])):
            if r["status"]!="ok":raise SystemExit(f"Ghidra failed: {r}")
    return out

def main():
    p=argparse.ArgumentParser();p.add_argument("ghidra",type=Path);p.add_argument("--runs",type=Path);a=p.parse_args()
    with tempfile.TemporaryDirectory(prefix="rf-knowledge-") as t:
        base=Path(t);made=runs(a.ghidra,a.runs or base/"runs");rows=lambda run:[json.loads(l) for l in (run/"functions.jsonl").read_text().splitlines()]
        for build,(run,named,where) in made.items():
            tasks=json.loads((where/"tasks.json").read_text())["tasks"];word="plain_text" if build.endswith("stripped") else "text"
            # Stripping keeps every address, so the names of the other build identify the functions.
            names={r["address"]:r["name"] for r in rows(named)}
            root=base/build;init(root,build,build,authorized=True);shutil.copytree(run,root/"runs/one")
            at=time.perf_counter();add(root,root/"runs/one",authorized=True);took=time.perf_counter()-at;assert add(root,root/"runs/one",authorized=True)["status"]=="unchanged" and overview(root,verify=True)["status"]=="ok"
            exported=rows(run);print(f"\n{build}: {len(exported)} functions, imported in {took*1000:.0f} ms, index {next((root/'private/knowledge').glob('*.sqlite')).stat().st_size} bytes, export {(run/'functions.jsonl').stat().st_size} bytes")
            sets={}
            for label,count in (("current packet, default 30",30),("current packet, up to 100",100)):
                prepare(run,base/f"{build}-{count}",authorized=True,max_functions=count);f=base/f"{build}-{count}/packet.json";sets[label]=[({names.get(x["address"]) for x in load_packet(f)["selected_functions"]},f.stat().st_size)]*len(tasks)
            for way,depth in (("callees",3),("around",2),("around",3)):
                got=[];slow=0
                for task in tasks:
                    at=time.perf_counter();r=pack(root,authorized=True,text=task[word],depth=depth,direction=way);slow=max(slow,time.perf_counter()-at)
                    again=pack(root,authorized=True,text=task[word],depth=depth,direction=way);assert r["status"]=="no_match" or again["cached"] and again["packet_id"]==r["packet_id"]
                    got.append(({names.get(x["address"]) for x in load_packet(root/r["packet"])["selected_functions"]},r["bytes"]) if r["status"]=="ready" else (set(),0))
                sets[f"context pack, {way}, depth {depth} (slowest {slow*1000:.0f} ms)"]=got
            for label,got in sets.items():
                needed=[set(x["needed"]) for x in tasks];found=sum(len(n&g) for n,(g,_) in zip(needed,got));total=sum(map(len,needed));whole=sum(n<=g for n,(g,_) in zip(needed,got));size=sum(b for _,b in got)/len(tasks)
                print(f"  {label}: {found}/{total} needed functions, {whole}/{len(tasks)} questions complete, {size:.0f} bytes on average")
                for x,n,(g,_) in zip(tasks,needed,got):
                    if n-g and "pack," in label:print(f"    {x['id']} misses {', '.join(sorted(n-g))}")
    print(f"\npeak memory of this process {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024} MiB, Python {sys.version.split()[0]}\nKNOWLEDGE_MEASURED (two small programs; the result says nothing about others)")

if __name__=="__main__":main()
