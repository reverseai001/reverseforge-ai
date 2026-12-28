"""The desktop flow on an original program, from the compiled file to a tested new program.

  verify-desktop.py prepare WORK --ghidra GHIDRA_HOME   build, decompile, index, write oracle kits
  verify-desktop.py observe WORK                        run the kits of the Linux builds; the program is our own source
  verify-desktop.py verify  WORK --image IMAGE          import, specify, compile and compare in containers

Windows kits are run on Windows with vm_runner.py between observe and verify. Builds without observations are reported as skipped.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from reverseforge.desktop_route import route
from reverseforge.desktop_spec import brief,check,split,template
from reverseforge.evidence import load_packet
from reverseforge.ghidra import decompile
from reverseforge.knowledge import add,pack
from reverseforge.oracle import import_result,request
from reverseforge.projects import init

HERE=Path(__file__).resolve().parents[1]/"examples/desktop"
# (compiler, stripped). The strip command has the same prefix as the compiler.
BUILDS={"linux":("gcc",False),"linux-stripped":("gcc",True),"windows":("x86_64-w64-mingw32-gcc",False),"windows-stripped":("x86_64-w64-mingw32-gcc",True)}

def rows(run):return [json.loads(x) for x in (run/"functions.jsonl").read_text().splitlines()]
def file_of(work,build):return work/build/"inputs"/("timesheet.exe" if build.startswith("windows") else "timesheet")

def prepare(work,home):
    made=[b for b,(cc,_) in BUILDS.items() if shutil.which(cc)];print("builds:",", ".join(made))
    for b in made:
        cc,bare=BUILDS[b];init(work/b,b,b,authorized=True);out=file_of(work,b);out.parent.mkdir(exist_ok=True);(work/b/"runs").mkdir(exist_ok=True);
        # The build without symbols is a stripped copy, so both have the same code at the same addresses.
        subprocess.run([cc[:-3]+"strip","-o",str(out),str(file_of(work,b[:-9]))] if bare else [cc,"-O1","-fno-inline","-w",str(HERE/"timesheet.c"),"-o",str(out)],check=True)
    def one(b):return decompile(file_of(work,b),work/b/"runs/ghidra",home,authorized=True,max_functions=1500)
    # The first start creates Ghidra's settings folder. Two first starts at once can fail, so it runs alone.
    first=one(made[0])
    with ThreadPoolExecutor(2) as pool:done=dict(zip(made,(first,*pool.map(one,made[1:]))))
    for b in made:
        assert done[b]["status"]=="ok" and not done[b]["limit_reached"],done[b];r=route(file_of(work,b),authorized=True,ghidra_home=home);assert r["status"]=="supported" and r["steps"][0]["tool_found"] and r["symbols"]["function_names"]==(not BUILDS[b][1]),r
        root=work/b;add(root,root/"runs/ghidra",authorized=True)
        # Stripping keeps every address, so the names of the other build identify the functions.
        names={x["address"]:x["name"] for x in rows(work/b.replace("-stripped","")/"runs/ghidra")};ids={names[x["address"]]:f"F{i:04d}" for i,x in enumerate(rows(root/"runs/ghidra"),1) if x["address"] in names}
        form=json.loads((HERE/"spec.json").read_text());cited=sorted({f for r in form["requirements"] for f in r["functions"]});missing=[f for f in cited if f not in ids];assert not missing,(b,missing)
        packets=[]
        for r in form["requirements"]:
            want=[ids[f] for f in r.pop("functions")];r["evidence_ids"]=want
            if want:
                got=pack(root,authorized=True,ids=want,depth=0,direction="callees");assert not got["omitted"] or all(o["reason"]!="size" for o in got["omitted"]);packets.append(got["packet"])
        packets=sorted(set(packets));(root/"draft.json").write_text(json.dumps({"form":form,"packets":packets}));request(root/packets[0],HERE/"cases.json",work/"kits"/b,authorized=True);shutil.copy(file_of(work,b),work/"kits"/b/file_of(work,b).name)
        print(f"{b}: {done[b]['functions_exported']} functions, {len(cited)} cited, {len(packets)} packets with {sum((root/p).stat().st_size for p in packets)} bytes, export {(root/'runs/ghidra/functions.jsonl').stat().st_size} bytes",flush=True)

def observe(work):
    for b in ("linux","linux-stripped"):
        kit=work/"kits"/b;subprocess.run([sys.executable,str(kit/"vm_runner.py"),"--program",str(kit/"timesheet"),"--label","original fixture","--confirm-isolated-vm"],check=True,stdout=subprocess.DEVNULL)

def verify(work,image,run=None):
    if run is None:
        from reverseforge.desktop_verify import verify as run
    for b in BUILDS:
        kit=work/"kits"/b;root=work/b
        if not (kit/"observations.json").is_file():print(b,"skipped: no observations");continue
        d=root/"private/pilot";shutil.rmtree(d,ignore_errors=True);d.mkdir(parents=True);draft=json.loads((root/"draft.json").read_text());packets=[root/p for p in draft["packets"]]
        r=import_result(kit/"request.json",kit/"observations.json",d/"all.json",authorized=True,newlines="lf" if b.startswith("windows") else "exact");assert r["status"]=="imported",r
        parts=split(d/"all.json",d/"examples.json",d/"held-out.json",authorized=True);cases=(d/"examples.json",d/"held-out.json")
        template(packets,*cases,d/"empty.json",authorized=True);spec=json.loads((d/"empty.json").read_text());spec.update({k:v for k,v in draft["form"].items() if k!="about"});(d/"spec.json").write_text(json.dumps(spec));c=check(d/"spec.json",packets,*cases);assert c["status"]=="ready",c
        brief(d/"spec.json",packets,*cases,d/"brief",authorized=True);text="".join(p.read_text() for p in (d/"brief").iterdir());held=json.loads((d/"held-out.json").read_text())["cases"];shown={json.dumps(x["stdin"]) for x in json.loads((d/"brief/brief.json").read_text())["examples"]}
        assert not re.search(r"FUN_|pseudo_c|F0\d\d\d",text) and not any(f'"{x["id"]}"' in text for x in held)
        r=run(d/"spec.json",packets,*cases,HERE/"rewrite",image,d/"report.json",authorized=True,allow_execution=True)
        print(f"{b}: {r['status']}, "+", ".join(f"{k} {v['met']}/{v['cases']}" for k,v in r["counts"].items())+f", shared code {r['shared_code']['status']}, original ran on {r['oracle']['environment']['system']}",flush=True)
        if r["status"]!="all_met":print(json.dumps([x for g in r["cases"].values() for x in g if x["result"]!="met"],indent=1),r["diagnostics"])
        assert r["status"]=="all_met" and r["shared_code"]["status"]=="none_found",r["shared_code"]
        # A small mistake in a rule must be found, and code taken from the original must be noticed.
        bad=d/"wrong";shutil.copytree(HERE/"rewrite",bad);p=bad/"entry.cpp";s=p.read_text();assert s.count("span > 540")==1;p.write_text(s.replace("span > 540","span >= 540"));r=run(d/"spec.json",packets,*cases,bad,image,d/"wrong.json",authorized=True,allow_execution=True)
        missed=[x for v in r["counts"].values() for x in v["missed"]];print(f"{b}: a wrong break limit gives {r['status']} in {missed}");assert missed==["break-limits"],r["counts"]
    print("DESKTOP_FLOW_OK (one original program; the same author wrote the original, the specification and the new program)")

def main():
    p=argparse.ArgumentParser();p.add_argument("phase",choices=("prepare","observe","verify"));p.add_argument("work",type=Path);p.add_argument("--ghidra",type=Path);p.add_argument("--image");a=p.parse_args()
    if a.phase=="prepare":a.work.mkdir(parents=True);(a.work/"kits").mkdir();prepare(a.work.resolve(),a.ghidra)
    elif a.phase=="observe":observe(a.work.resolve())
    else:verify(a.work.resolve(),a.image)

if __name__=="__main__":main()
