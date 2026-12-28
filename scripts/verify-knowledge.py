"""Measure searches and context packs on an original program, with real Ghidra output, with and without symbols.
Usage: verify-knowledge.py GHIDRA_HOME [--runs FOLDER]. FOLDER keeps the two Ghidra runs, so a second measurement skips Ghidra.
The questions in examples/knowledge/tasks.json were written before the first measurement."""
import argparse
import json
import resource
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from reverseforge.evidence import load_packet,prepare
from reverseforge.ghidra import decompile
from reverseforge.knowledge import add,overview,pack
from reverseforge.projects import init

HERE=Path(__file__).resolve().parents[1]/"examples/knowledge"

def runs(home,folder):
    if not (folder/"greenhouse").is_file():
        folder.mkdir(parents=True,exist_ok=True);subprocess.run(["gcc","-O1","-fno-inline","-w",HERE/"greenhouse.c","-o",folder/"greenhouse"],check=True);subprocess.run(["strip","-o",folder/"stripped",folder/"greenhouse"],check=True)
        for name in ("greenhouse","stripped"):
            r=decompile(folder/name,folder/("run-"+name),home,authorized=True,max_functions=300)
            if r["status"]!="ok":raise SystemExit(f"Ghidra failed: {r}")
    return {n:folder/("run-"+n) for n in ("greenhouse","stripped")}

def main():
    p=argparse.ArgumentParser();p.add_argument("ghidra",type=Path);p.add_argument("--runs",type=Path);a=p.parse_args();tasks=json.loads((HERE/"tasks.json").read_text())["tasks"]
    with tempfile.TemporaryDirectory(prefix="rf-knowledge-") as t:
        base=Path(t);made=runs(a.ghidra,a.runs or base/"runs");rows=lambda run:[json.loads(l) for l in (run/"functions.jsonl").read_text().splitlines()]
        # Stripping keeps every address, so the names of the other build identify the functions.
        names={r["address"]:r["name"] for r in rows(made["greenhouse"])}
        for build,run in made.items():
            root=base/build;init(root,build,build,authorized=True);shutil.copytree(run,root/"runs/one")
            at=time.perf_counter();add(root,root/"runs/one",authorized=True);took=time.perf_counter()-at;assert add(root,root/"runs/one",authorized=True)["status"]=="unchanged" and overview(root,verify=True)["status"]=="ok"
            exported=rows(run);print(f"\n{build}: {len(exported)} functions, imported in {took*1000:.0f} ms, index {next((root/'private/knowledge').glob('*.sqlite')).stat().st_size} bytes, export {(run/'functions.jsonl').stat().st_size} bytes")
            sets={}
            for label,count in (("current packet, default 30",30),("current packet, up to 100",100)):
                prepare(run,base/f"{build}-{count}",authorized=True,max_functions=count);f=base/f"{build}-{count}/packet.json";sets[label]=[({names.get(x["address"]) for x in load_packet(f)["selected_functions"]},f.stat().st_size)]*len(tasks)
            for depth in (2,3,4):
                got=[];slow=0
                for task in tasks:
                    at=time.perf_counter();r=pack(root,authorized=True,text=task["text" if build=="greenhouse" else "plain_text"],depth=depth);slow=max(slow,time.perf_counter()-at)
                    again=pack(root,authorized=True,text=task["text" if build=="greenhouse" else "plain_text"],depth=depth);assert r["status"]=="no_match" or again["cached"] and again["packet_id"]==r["packet_id"]
                    got.append(({names.get(x["address"]) for x in load_packet(root/r["packet"])["selected_functions"]},r["bytes"]) if r["status"]=="ready" else (set(),0))
                sets[f"context pack, depth {depth} (slowest {slow*1000:.0f} ms)"]=got
            for label,got in sets.items():
                needed=[set(x["needed"]) for x in tasks];found=sum(len(n&g) for n,(g,_) in zip(needed,got));total=sum(map(len,needed));whole=sum(n<=g for n,(g,_) in zip(needed,got));size=sum(b for _,b in got)/len(tasks)
                print(f"  {label}: {found}/{total} needed functions, {whole}/{len(tasks)} questions complete, {size:.0f} bytes on average")
                for x,n,(g,_) in zip(tasks,needed,got):
                    if n-g and "pack," in label:print(f"    {x['id']} misses {', '.join(sorted(n-g))}")
    print(f"\npeak memory of this process {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024} MiB, Python {sys.version.split()[0]}\nKNOWLEDGE_MEASURED (one small program; the result says nothing about others)")

if __name__=="__main__":main()
