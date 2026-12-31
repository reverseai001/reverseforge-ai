"""Compare what decompilers write for the same functions: the Ghidra export of this engine, rz-ghidra in Rizin, and angr.
Usage: bench-decompile.py --work FOLDER [--rizin PROGRAM] [--angr PYTHON] [--programs a,b] [--build O2-named] [--keep-types] [--out RESULT.json]
Only decompilation is compared here, never the search for functions: the others get every start from the quick map. Three questions, told apart:
is there code, does it compile in the place of the original, and does the program then still give the same output (docs/BENCHMARK.md)?
The analyses of Ghidra come from bench-engine.py. --keep-types leaves the C library types of Rizin in place, as a person would start it."""
import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
s=importlib.util.spec_from_file_location("bench_engine",ROOT/"scripts/bench-engine.py");b=importlib.util.module_from_spec(s);s.loader.exec_module(b)
MARK="rf-function-"

def plain(code):
    """The names of Rizin as C can read them. Nothing else of the code is changed, so that no fault is hidden."""
    code=re.sub(r"\b_reloc\.([A-Za-z_]\w*?)(?:\.[0-9a-f]+)?\b(?!\.)",r"\1",code);code=re.sub(r"\b_?(?:sym\.imp|sym|obj|loc)\.(?=[A-Za-z_])","",code)
    code=re.sub(r"\b([A-Za-z]\w*)\.(constprop|isra|part)\.(\d+)\b",r"\1_\2_\3",code);code=re.sub(r"\b([A-Za-z]\w*)\.(\d+)\b",r"\1_\2",code)  # as the export of Ghidra writes them
    return re.sub(r"\b(fcn|str|section|segment|data|reloc)\.(\.?[\w.]+)",lambda m:m[0].replace(".","_"),code)
def rizin(exe,target,starts,names,keep):
    """({address: code}, functions at which the program died, cost). A crash costs one function: the rest runs in a new process."""
    got,died,left={},[],list(starts);cost={"seconds":0.0,"peak_mib":0,"processes":0};head=["aa",*([] if keep else ["t-*"])]
    while left:
        script=[*head,*(f"af @ {a:#x}" for a in starts),*(x for a in left for x in (f"echo {MARK}{a:x}",f"pdg @ {a:#x}"))];note=target.parent/"rizin-commands.txt";note.write_text("\n".join(script)+"\n");at=time.perf_counter()
        with open(target.parent/"rizin-output.txt","wb") as f:
            p=subprocess.Popen([exe,"-N","-q","-e","scr.color=0","-i",str(note),str(target)],stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.DEVNULL);_,code,use=os.wait4(p.pid,0);p.returncode=os.waitstatus_to_exitcode(code)
        cost["seconds"]=round(cost["seconds"]+time.perf_counter()-at,2);cost["peak_mib"]=max(cost["peak_mib"],use.ru_maxrss//1024);cost["processes"]+=1
        parts=(target.parent/"rizin-output.txt").read_text(encoding="utf-8",errors="replace").split(MARK)[1:];seen=[int(x.partition("\n")[0],16) for x in parts]
        for a,x in zip(seen,parts):
            body=re.sub(r"^\s*//.*\n","",x.partition("\n")[2],flags=re.M).strip()
            if "{" in body and "Decompiler Error" not in body:got[a]="#include <stdint.h>\n"+plain(body)  # its number types come from there
        if p.returncode==0:break
        if not seen:raise SystemExit(f"Rizin ended with {p.returncode} before the first function")
        died.append(seen[-1]);got.pop(seen[-1],None);left=left[left.index(seen[-1])+1:]
    return got,died,cost

def angr(python,target,starts,base):
    """As rizin() above. Declarations of names that the source has are left out, as with the others, which never write them; the types it recovered stay."""
    note=target.parent.parent/"angr";note.mkdir(exist_ok=True);(note/"starts.json").write_text(json.dumps(starts));at=time.perf_counter()
    subprocess.run([python,"-I",str(ROOT/"scripts/angr_decompile.py"),str(target),str(note/"starts.json"),str(note/"out.json"),"--base",f"{base:x}"],check=True,stdin=subprocess.DEVNULL,stderr=subprocess.DEVNULL);d=json.loads((note/"out.json").read_text())
    def plain_(c):
        c=re.sub(r"^extern [^\n]*?\b(?!g_)[A-Za-z_][\w.]*(?:\[\d*\])?;.*\n","",c,flags=re.M);c=re.sub(r"\b([A-Za-z]\w*)\.(constprop|isra|part)\.(\d+)\b",r"\1_\2_\3",c);return "#include <stdint.h>\n#include <stdbool.h>\n"+re.sub(r"\b([A-Za-z]\w*)\.(\d+)\b",r"\1_\2",c)
    return {int(a):plain_(c) for a,c in d["code"].items()},[int(a,16) for a,w in d["why"].items() if w!="no function"],{"seconds":round(time.perf_counter()-at,2),"peak_mib":d["peak_mib"],"version":d["version"],"phases":d["seconds"]}

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("--work",type=Path,required=True);p.add_argument("--rizin");p.add_argument("--angr",help="a Python with angr");p.add_argument("--programs",default="lua,cjson,zlib,lz4");p.add_argument("--build",default="O2-named");p.add_argument("--keep-types",action="store_true");p.add_argument("--out",type=Path);a=p.parse_args();work=a.work.resolve();results={}
    from reverseforge.quickmap import read
    for name in a.programs.split(","):
        target,full=b.build(work,name,a.build);t=b.truth(full,False);base=t["base"];runs=sorted(target.parent.parent.glob("run-*/cost.json"))
        if not runs:raise SystemExit(f"{name}: run bench-engine.py for {a.build} first")
        ghidra=runs[-1].parent;fn={x:n for x,(n,_) in t["functions"].items() if n not in b.RUNTIME and not b.SUFFIX.search(n)}
        starts=sorted(x for r in read(target)["rows"] if (x:=int(r["address"],16)-base) in t["functions"])
        ways={"ghidra":(ghidra,{"cost":json.loads(runs[-1].read_text())})}
        for way,go in (("rz-ghidra",lambda:rizin(a.rizin,target,starts,t["functions"],a.keep_types)),("angr",lambda:angr(a.angr,target,starts,base))):
            if not (a.rizin if way=="rz-ghidra" else a.angr):continue
            got,died,cost=go();out=target.parent.parent/way;out.mkdir(exist_ok=True);ways[way]=(out,{"cost":cost,"died_at":[t["functions"][x][0] for x in died if x in t["functions"]]})
            rows=[{"name":t["functions"][x][0],"address":f"{x+base:08x}","status":"ok" if x in got else "failed","pseudo_c":got.get(x,"")} for x in starts];(out/"functions.jsonl").write_text("".join(json.dumps(r)+"\n" for r in rows),encoding="utf-8")
        row=results[f"{name} {a.build}"]={"functions":len(fn)};same={}
        for way,(run,more) in ways.items():
            code={int(r["address"].split(":")[-1],16)-base:r for r in b.rows_of(run) if re.fullmatch("[0-9a-f]+",r["address"])};usable=[x for x in fn if x in code and code[x]["status"]=="ok" and code[x]["pseudo_c"].strip()]
            asked=[x for x in fn if t["params"].get(x) is not None];right=[x for x in asked if x in usable and b.parameters(code[x]["pseudo_c"])==t["params"][x]];kept=run/"compiled.json";c=json.loads(kept.read_text()) if way=="ghidra" and kept.is_file() else b.compiled(work,run,t,name,a.build,full);kept.write_text(json.dumps(c));same[way]={r["function"] for r in c["rows"] if r.get("reached") and r.get("same")};reached={r["function"] for r in c["rows"] if r.get("reached")}
            row[way]={"with_code":len(usable),"parameters_asked":len(asked),"parameters_right":len(right),"tried":c["functions"],"compiled":c["compiled"],"reached":len(reached),"same":len(same[way]),"wrong":sorted(reached-same[way]),"why_not_compiled":c["why_not_compiled"],**more}
        for way in ways:
            if way!="ghidra":k=way.replace("-","_");row[f"same_in_ghidra_and_{k}"]=len(same["ghidra"]&same[way]);row[f"same_only_ghidra_not_{k}"]=sorted(same["ghidra"]-same[way]);row[f"same_only_{k}"]=sorted(same[way]-same["ghidra"])
        print(name,len(fn),"functions |"," | ".join(f"{w}: code {r['with_code']} parameters {r['parameters_right']}/{r['parameters_asked']} compiled {r['compiled']}/{r['tried']} same {r['same']}/{r['reached']} {r['cost']['seconds']}s {r['cost']['peak_mib']}MiB"+(f" died {len(r['died_at'])}" if "died_at" in r else "") for w,r in ((w,row[w]) for w in ways)),"| only Ghidra / only the other:",{w:(len(same["ghidra"]-same[w]),len(same[w]-same["ghidra"])) for w in ways if w!="ghidra"},flush=True)
    if a.out:
        a.out.write_text(json.dumps({"rizin":a.rizin and subprocess.run([a.rizin,"-v"],capture_output=True,text=True).stdout.splitlines()[0],"processors":os.cpu_count(),"types_kept":a.keep_types,"results":results},indent=1)+"\n",encoding="utf-8",newline="\n")
if __name__=="__main__":main()
