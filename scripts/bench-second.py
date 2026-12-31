"""Where does a second tool see more than Ghidra? Starts of functions on processors that the quick map does not read: Ghidra, Rizin, and both together.
Usage: bench-second.py --work FOLDER --rizin PROGRAM [--ghidra HOME] [--targets a,b] [--programs a,b] [--flags "..."] [--out RESULT.json]
Needs a GCC for each target on the PATH, such as arm-linux-gnueabihf-gcc; --suffix -14 for one that is installed with its version, and --flags for one
that lies in a folder of its own ({target} is replaced). The truth is the symbol table of the same program before strip (docs/BENCHMARK.md)."""
import argparse
import importlib.util
import json
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
s=importlib.util.spec_from_file_location("bench_engine",ROOT/"scripts/bench-engine.py");b=importlib.util.module_from_spec(s);s.loader.exec_module(b)
RUNTIME=b.RUNTIME|{"call_weak_fn"}

def build(work,target,name,flags,suffix):
    """(program with names, the same without)."""
    p=b.PLAN["programs"][name];src=b.source(work,name);to=work/"old"/target;full=to/name;bare=to/(name+".s");to.mkdir(parents=True,exist_ok=True)
    if not bare.is_file():
        b.sh(f"{target}-gcc{suffix}","-O2","-w","-no-pie",*(x.replace("{target}",target) for x in flags),*(src/x for x in p["sources"]),*([b.BENCH/"drivers"/p["driver"]] if p["driver"] else []),"-I",src,*(x for i in p.get("include",[]) for x in ("-I",src/i)),*p["flags"],*p["libraries"],"-o",full);b.sh(f"{target}-strip","-o",bare,full)
    return full,bare
def truth(path):
    """({start: name} in .text, first and last address). An odd address is Thumb code and names the even one."""
    from elftools.elf.elffile import ELFFile
    with open(path,"rb") as f:
        e=ELFFile(f);t=e.get_section_by_name(".text");n=e.get_section_index(".text");lo=t["sh_addr"];return {s["st_value"]&~1:s.name for s in e.get_section_by_name(".symtab").iter_symbols() if s["st_info"]["type"]=="STT_FUNC" and s["st_shndx"]==n},lo,lo+t["sh_size"]
def rizin(exe,path,lo,hi):
    at=time.perf_counter();o=subprocess.run([exe,"-N","-q","-2","-e","scr.color=0","-c","aaa;aflj",str(path)],capture_output=True,text=True,errors="replace",stdin=subprocess.DEVNULL).stdout
    return {r["offset"]&~1 for r in json.loads(o[o.index("["):]) if lo<=r["offset"]<hi},round(time.perf_counter()-at,1)
def ghidra(home,path,out,lo,hi):
    if not (out/"cost.json").is_file():
        if home is None:raise SystemExit(f"{path}: no analysis of Ghidra yet; use --ghidra")
        b.sh(sys.executable,"-c",b.CHILD,path,out,home,cwd=ROOT)
    return {a for r in b.rows_of(out) if re.fullmatch("[0-9a-f]+",r["address"]) and lo<=(a:=int(r["address"],16)&~1)<hi},json.loads((out/"cost.json").read_text())["seconds"]

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("--work",type=Path,required=True);p.add_argument("--rizin",required=True);p.add_argument("--ghidra",type=Path);p.add_argument("--targets",default="arm-linux-gnueabihf,mips-linux-gnu,powerpc-linux-gnu");p.add_argument("--programs",default="lua,cjson,zlib,lz4");p.add_argument("--flags",default="");p.add_argument("--suffix",default="");p.add_argument("--out",type=Path);a=p.parse_args();work=a.work.resolve();results={}
    for t in a.targets.split(","):
        total={}
        for n in a.programs.split(","):
            full,bare=build(work,t,n,shlex.split(a.flags),a.suffix);every,lo,hi=truth(full);want={x for x,k in every.items() if k not in RUNTIME and ".cold" not in k};z,zs=rizin(a.rizin,bare,lo,hi);g,gs=ghidra(a.ghidra,bare,work/"old"/t/("gh-"+n),lo,hi);share=lambda v:[sum(x in every for x in v),len(v)]
            row={"functions":len(want),"ghidra":len(g&want),"rizin":len(z&want),"together":len((g|z)&want),"right_when_both":share(g&z),"right_when_only_ghidra":share(g-z),"right_when_only_rizin":share(z-g)}
            for k,v in row.items():total[k]=[x+y for x,y in zip(total.get(k,[0,0]),v)] if isinstance(v,list) else total.get(k,0)+v
            results[f"{n} {t}"]={**row,"ghidra_seconds":gs,"rizin_seconds":zs}
        results["total "+t]=total;print(t,json.dumps(total),flush=True)
    if a.out:a.out.write_text(json.dumps({"rizin":subprocess.run([a.rizin,"-v"],capture_output=True,text=True).stdout.splitlines()[0],"export":b.engine(),"results":results},indent=1)+"\n",encoding="utf-8",newline="\n")
if __name__=="__main__":main()
