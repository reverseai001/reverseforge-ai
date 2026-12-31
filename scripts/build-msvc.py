"""Build open-source programs with the compiler of Microsoft, for scripts/bench-msvc.py. Runs on Windows with Visual Studio; .github/workflows/tests.yml, job msvc.
Usage: build-msvc.py OUT [--programs a,b]
For each program and processor: NAME-ARCH.exe, and NAME-ARCH.map, in which the linker of Microsoft says where every function and class table is.
The programs and their fixed commits are those of benchmarks/programs.json. Nothing but this open-source code leaves the computer that builds it."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];PLAN=json.loads((ROOT/"benchmarks/programs.json").read_text(encoding="utf-8"))["programs"];DRIVERS=ROOT/"benchmarks/drivers"
# Programs that never guided the map. zlib comes with its own example, because our driver uses a function that Windows does not have.
PLAN["jsoncpp"]={"url":"https://github.com/open-source-parsers/jsoncpp","tag":"1.9.6","commit":"89e2973c754a9c02a49974d839779b151e95afd6","sources":["src/lib_json/json_reader.cpp","src/lib_json/json_value.cpp","src/lib_json/json_writer.cpp","src/jsontestrunner/main.cpp"],"include":["include"],"flags":[],"driver":None}
PLAN["zlib"]={**PLAN["zlib"],"sources":[*PLAN["zlib"]["sources"],"test/example.c"],"driver":None}
SKIP={"zlib":("-DHAVE_UNISTD_H","-DHAVE_STDARG_H")}
def sh(a,**k):
    r=subprocess.run(a,capture_output=True,text=True,errors="replace",**k)
    if r.returncode:print((r.stdout+r.stderr)[-3000:],flush=True)
    return r
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("out",type=Path);p.add_argument("--programs",default=",".join(PLAN));a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=True)
    where=sh(["C:/Program Files (x86)/Microsoft Visual Studio/Installer/vswhere.exe","-latest","-property","installationPath"]).stdout.strip();done=[];lost=[];version=""
    for name in a.programs.split(","):
        q=PLAN[name];src=out.parent/"src"/name
        if not src.is_dir():
            src.parent.mkdir(parents=True,exist_ok=True);sh(["git","-c","core.autocrlf=false","clone","-q","--depth","1","-b",q["tag"],q["url"],str(src)])
        if sh(["git","-C",str(src),"rev-parse","HEAD"]).stdout.strip()!=q["commit"]:raise SystemExit(f"{name}: another commit than the fixed one")
        files=[str(src/s) for s in q["sources"]]+([str(DRIVERS/q["driver"])] if q["driver"] else [])
        for arch in ("x64","x86"):
            work=out.parent/"obj"/f"{name}-{arch}";work.mkdir(parents=True,exist_ok=True);exe=out/f"{name}-{arch}.exe"
            flags=["/nologo","/O2","/MT","/GR","/EHsc","/w",*(f"/I{src/d}" for d in (".",*q.get("include",[]))),*(f for f in q["flags"] if f not in SKIP.get(name,()))]
            # The release settings of Visual Studio. Without the debug folder in the program, as it is given to people; the map stays beside it.
            line=subprocess.list2cmdline(["cl",*flags,*files,f"/Fe{exe}","/link",f"/MAP:{exe.with_suffix('.map')}","/INCREMENTAL:NO","/OPT:REF"])
            bat=work/"build.bat";bat.write_text(f'@call "{where}\\VC\\Auxiliary\\Build\\vcvarsall.bat" {arch} >nul\r\n@cl 2>&1 | findstr Version\r\n@{line}\r\n',encoding="utf-8")
            r=sh(["cmd","/c",str(bat)],cwd=work);version=next((l.strip() for l in r.stdout.splitlines() if "Version" in l),version);(done if r.returncode==0 and exe.is_file() else lost).append(exe.stem);print(exe.stem,"built" if exe.is_file() else "NOT built",flush=True)
    (out/"built.json").write_text(json.dumps({"schema_version":1,"compiler":version,"built":done,"not_built":lost},indent=1)+"\n",encoding="utf-8",newline="\n")
    print(f"MSVC_BUILT {len(done)} of {len(done)+len(lost)}");return 0 if done else 1
if __name__=="__main__":sys.exit(main())
