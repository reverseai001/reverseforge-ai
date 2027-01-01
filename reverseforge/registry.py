"""One list of the outside programs and libraries: what this engine really does with each, its license, what it may touch, and the newest proof that it works here.

    look()        every row, with what is on this computer. Nothing is started.
    check(id)     one real run on a small program of our own, or the version that the tool tells. Kept with its time.

Who is here comes from capabilities.discover, how to get it from needs.PARTS. A row says what the engine does with a tool today, not what
the tool could do. A tool that this engine does not use yet is named as such. Found is not the same as working, so both are told apart.
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib
from pathlib import Path
from . import capabilities,needs
from .evidence import is_link,load_object
from .largefiles import MIB

KEPT="tools-checked.json"
# use: "job" the queue runs it, "command" only a command of this engine does, "window" a page starts it, "none" it is only known.
# touches: "reads" only the given file, writing to a folder of the job; "builds" also writes programs from source; "none".
# license: read on 2026-12-29 in the repository or package of each. None: terms of the maker, see its page.
def _row(name,group,does,use,jobs=(),files=(),license=None,touches="reads",check=None,source=None):return {"name":name,"group":group,"does":does,"use":use,"jobs":list(jobs),"files":list(files),"license":license,"touches":touches,"check":check,"source":source}
ROWS={
    "ghidra":_row("Ghidra","reverse","functions, calls and C-like code of native programs","job",["decompile"],["PE","ELF","Mach-O"],"Apache-2.0"),
    "capstone":_row("Capstone","reverse","turns bytes into instructions for the quick map","job",["map"],["PE","ELF"],"BSD-3-Clause",check="import"),
    "jadx":_row("JADX","reverse","Java-like source of Java and Android programs","job",["source"],["JAR","APK","DEX"],"Apache-2.0",check="run"),
    "ilspycmd":_row("ILSpy","reverse","C# source of .NET programs","job",["source"],[".NET"],"MIT",check="run"),
    "java":_row("Java","reverse","runs Ghidra and JADX","job",["decompile","source"],license="GPL-2.0 with Classpath Exception",check="version"),
    "jdk17":_row("JDK 17","build","runs Gradle, which does not run on every newer Java","job",["android-build"],license="GPL-2.0 with Classpath Exception",touches="builds"),
    "apktool":_row("Apktool","reverse","resources and Smali of APKs","none",files=["APK"],license="Apache-2.0",touches="none",source="https://apktool.org/"),
    "readelf":_row("GNU readelf","reverse","headers and symbols of ELF files","command",files=["ELF"],license="GPL-3.0-or-later",check="version",source="https://sourceware.org/binutils/"),
    "objdump":_row("GNU objdump","reverse","headers of ELF and PE files","command",files=["ELF","PE"],license="GPL-3.0-or-later",check="version",source="https://sourceware.org/binutils/"),
    "rabin2":_row("radare2","reverse","headers, sections and imports as data","command",files=["PE","ELF","Mach-O"],license="LGPL-3.0, parts under others",check="version",source="https://github.com/radareorg/radare2"),
    "wasm-objdump":_row("WABT","reverse","sections and code of WebAssembly","command",files=["WebAssembly"],license="Apache-2.0",check="version",source="https://github.com/WebAssembly/wabt"),
    "pillow":_row("Pillow","textures","reads and writes images, enlarges without AI","job",["texture-2x","texture-upscale","texture-set","package-study","package-change","package-graphics"],license="MIT-CMU",check="import"),
    "numpy":_row("NumPy","textures","calculates with images","job",["texture-upscale","texture-set","package-change","package-graphics"],license="BSD-3-Clause, parts under others",check="import"),
    "torch":_row("PyTorch","textures","calculates the AI model on the card or processor","job",["texture-upscale","texture-set"],license="BSD-3-Clause, parts under others",check="import"),
    "spandrel":_row("Spandrel","textures","loads the AI model","job",["texture-upscale","texture-set"],license="MIT",check="import"),
    "pbrify-v4":_row("PBRify Upscaler V4","textures","AI model made for game textures, four times the size","job",["texture-upscale","texture-set"],license="CC0-1.0",check="hash"),
    "pbrify-span-v4":_row("PBRify SPAN V4","textures","small and fast AI model for game textures, four times the size","job",["texture-upscale","texture-set"],license="CC0-1.0",check="hash"),
    "ultrasharp-v2":_row("UltraSharpV2","textures","AI model with sharp detail, four times the size; not for anything that earns money","job",["texture-upscale","texture-set"],license="CC-BY-NC-SA-4.0",check="hash"),
    "realistic-rescaler":_row("RealisticRescaler","textures","AI model for photos and textures, four times the size","job",["texture-upscale","texture-set"],license="WTFPL",check="hash"),
    "x4plus":_row("RealESRGAN_x4plus","textures","AI model for four times the size","job",["texture-upscale","texture-set"],license="BSD-3-Clause",check="hash"),
    "x2plus":_row("RealESRGAN_x2plus","textures","AI model for twice the size","job",["texture-upscale"],license="BSD-3-Clause",check="hash"),
    "etcpak":_row("etcpak","textures","writes DDS textures in BC7","job",["texture-upscale","texture-set","package-change"],license="MIT",check="import"),
    "texconv":_row("texconv","textures","writes DDS textures in BC7, on Windows","job",["texture-upscale","package-change"],license="MIT"),
    "csc":_row(".NET SDK","build","compiles C# mods","job",["compile"],[".cs"],"MIT","builds","run"),
    "gradle":_row("Gradle","build","builds Android projects","job",["android-build"],license="Apache-2.0",touches="builds",check="version"),
    "android-sdk":_row("Android SDK","build","reads, signs and builds Android programs","job",["android-build"],files=["APK"],touches="builds"),
    "gcc":_row("GCC","build","builds C and C++ code","command",license="GPL-3.0-or-later",touches="builds",check="version"),
    "cl":_row("Visual C++","build","builds C and C++ code on Windows","command",touches="builds"),
    "cmake":_row("CMake","build","prepares builds of C and C++","command",license="BSD-3-Clause",touches="builds",check="version"),
    "nvidia":_row("NVIDIA driver","system","tells load and memory of the card, runs CUDA","job",["texture-upscale","texture-set"],touches="none"),
    "presentmon":_row("PresentMon","system","records the frame times of a game","window",license="MIT",touches="none",source="https://github.com/GameTechDev/PresentMon"),
}
_NUMBER=re.compile(r"\d+(?:\.\d+)+[\w.+-]*")
_VERSION={"java":["-version"],"readelf":["--version"],"objdump":["--version"],"rabin2":["-v"],"wasm-objdump":["--version"],"gradle":["--version"],"gcc":["--version"],"cmake":["--version"]}

# ---- what is here

def _exe(ident,env=None):return shutil.which(ident,path=(env or os.environ).get("PATH"))
def _path(ident,env):
    if ident=="ghidra":
        v=env.get("GHIDRA_HOME") or env.get("GHIDRA_INSTALL_DIR");return Path(v) if v else None
    if ident=="csc":
        from .modbuild import compiler
        c=compiler();return c["csc"] if c else None
    if ident=="jdk17":return needs.gradle_java(env)
    if ident=="presentmon":
        from .framecapture import tool
        t=tool();return Path(t["path"]) if t and t.get("path") else None
    if ident in (*needs.NETS,"x4plus","x2plus"):
        from . import upscale as u
        return u.models_home()/u.MODELS[ident]["file"]
    v=_exe(ident,env);return Path(v) if v else None
def _folder():return needs.chosen() or (needs.home()/"venv" if needs.worker_python()!=needs.engine_python() else None)
def _packages():return needs.versions(_folder())
def _stamp(ident,env,packages):
    """What a proof belongs to. Another file or version of the tool needs a new proof."""
    if ident in packages:return "package "+packages[ident]
    try:s=_path(ident,env).stat();return f"{s.st_size} {s.st_mtime_ns}"
    except (OSError,AttributeError,TypeError,ValueError):return None
def _since(ident,stamp,packages):
    """When this version was put here, by its file or by the record of its installation. None: not known, so an older job proves nothing."""
    if ident not in packages:return int(stamp.split()[1])//10**9 if stamp else None
    want=f"{ident}-{packages[ident]}.dist-info".lower()
    for s in needs._sites(folder) if (folder:=_folder()) else sys.path:
        try:
            for d in os.scandir(s or "."):
                if d.name.lower()==want:return int(d.stat().st_mtime)
        except OSError:continue
    return None
def _ghidra_version(env):
    try:
        for line in (_path("ghidra",env)/"Ghidra/application.properties").read_text(encoding="utf-8",errors="replace")[:20000].splitlines():
            if line.startswith("application.version="):return line.partition("=")[2].strip()[:40] or None
    except (OSError,TypeError):pass
    return None

def _kept():
    p=needs.home()/KEPT
    try:d=load_object(p,MIB) if p.is_file() and not is_link(p) else {}
    except (OSError,ValueError):return {}
    ok=lambda v:isinstance(v,dict) and type(v.get("ok")) is bool and type(v.get("at")) is int and isinstance(v.get("note"),str)
    return {k:v for k,v in (d.get("checks") or {}).items() if k in ROWS and ok(v)} if isinstance(d.get("checks") or {},dict) else {}

def used(roots):
    """For each tool the newest job of this computer that ended well with it: {tool: {at, project, job}}."""
    from . import jobs
    out={}
    for project,root in roots:
        try:rows=jobs.Queue(root).done_here()
        except (OSError,ValueError):continue
        for job,at,tools in rows:
            for t in tools:
                if t in ROWS and (t not in out or out[t]["at"]<at):out[t]={"at":int(at),"project":project,"job":job}
    return out

def look(caps,roots=()):
    """Every row with state: "works" a task or our small program ended well with this very version, "starts" it told its version or was loaded, "found", "failed" the last check, "missing" or "known" when this engine does not use it."""
    env=needs.worker_env();packages=_packages();have=set(caps["tools"])|set(caps["packages"])|({"nvidia"} if caps["gpus"] else set())|({"android-sdk"} if needs.sdk() else set());kept=_kept();jobs=used(roots);out=[]
    for k,r in ROWS.items():
        extra=_VERSION.get(k) and k not in have and _exe(k,env) or k=="presentmon" and _path(k,env);here=k in have or bool(extra);stamp=_stamp(k,env,packages) if here else None;c=kept.get(k);c=c and {**{n:c.get(n) for n in ("ok","at","note","version","how","ms")},"old":c.get("stamp")!=stamp};part=needs.PARTS.get(k,{})
        # A job proves nothing about a tool that was put here after it, and a failed check that is newer counts more. A version that was told proves only that it starts.
        j=jobs.get(k);fresh=bool(c and not c["old"]);since=_since(k,stamp,packages) if j and here else None;newer=since is not None and since<=j["at"]+1 and not (fresh and not c["ok"] and c["at"]>j["at"])
        state="missing" if not here else "works" if newer else "failed" if fresh and not c["ok"] else "found" if not fresh else "works" if c["how"] in ("run","hash") else "starts"
        out.append({"id":k,**{n:r[n] for n in ("name","group","does","use","jobs","files","license","touches")},"here":here,"state":"known" if r["use"]=="none" else state,"version":packages.get(k) or (caps["gpus"][0].get("driver") if k=="nvidia" and caps["gpus"] else None) or (_ghidra_version(env) if k=="ghidra" and here else None) or (c["version"] if fresh else None),
            "check":c or None,"job":j,"can_check":bool(here and r["check"]),"source":part.get("source") or r["source"],"get":part.get("how") if k!="texconv" or needs.WINDOWS else None,"can_show":k in needs.SHOWN})
    return {"tools":out,"at":int(time.time())}

# ---- the check

# Our own small programs, made on 2026-12-29 from: public static class RfProbe { public static int Answer(int x) { return x + 4242; } }
_CLASS="yv66vgAAADQADAoAAgADBwAEDAAFAAYBABBqYXZhL2xhbmcvT2JqZWN0AQAGPGluaXQ+AQADKClWBwAIAQAHUmZQcm9iZQEABENvZGUBAAZhbnN3ZXIBAAQoSSlJACEABwACAAAAAAACAAEABQAGAAEACQAAABEAAQABAAAABSq3AAGxAAAAAAAJAAoACwABAAkAAAASAAIAAQAAAAYaERCSYKwAAAAAAAA="
_DLL="eNrtVk1oJEUU/mpmMnSym5i4GHbRzfYm2TVGbWZJwB/8ySQTs9H8OZNkgyjZnp6aSUtP99Bds0kQJYJ6dVHQ6x70IsvqwcOyIAjeZANePQh7FBT2JIIH46vqnplOMhBU8GJeUlXvr15/79VLVeZfu44kgBSNvT3gNkKawNG0Q6Pn3J0efN25e/42m9s9v7xhB3rN9yq+WdUt03U9oRe57tdd3Xb13GJBr3olbnR3dw1HMZamgTmWxK2z5r1G3HsY1E+wDJBGOIi+lxv0JrBexSdC3EBrVaASIZvExPvSVf621uaiaIviLkYJ30i0SfIqcJKW18nvEfwNInxaTNRIvhyTDcG3BK0/pKK80i3csRBXDT/wLUTYJqJEtf1+pJ4wfO54VohVYlaxTh7ymzwI82Z0EJfVlg7U6KO/UkMw/DMaSIxQJl2jz4ZrIvk2RUqNDib0j6jsa6OThZcnWRRdwrs2bmSMsczYpWekpgMOzYLMQ+9QH9C6IfmC8G23EiicybAEQysFzCXDsxyaWZnNyTMi+bqUJx2vGOGhMrArDwGdUviDjaE/zK0zKiVTfRKu6UjP0Mh/N1rT+BAaS+NLNVv4DQ9ghEl9Rmm+w4/ELzA5v6L4deLRjKMyZr0YwFPsTFPapL1SSuBdkggYLhCfxEX6CziHJdkV+OD0fYrGsNaU5O6Kkj7BzxiM0JZZJ6StD9L/DM1deEzxWZp7cUnxj+JBvAcDJ4gzcIrQG3iY+n8KQ1ijuYtmS/FWxD+ON5DaOXjK/aqyLCZ3Ndjn5r1S3eEvwOUiEKZbMv0S8uUl3ytyTFeLvFTipaygEy3WBceUV63ZDvdnuMt9U8RNTW4lMCu8pc/xYr1SMYtOTJfn5YJZ5mI7T98ODoY3he25ee6YW4qL2fN1V9hVLt3IVLQdW2zHrCFso+Q4KGwHglexyv2AQiDrBpvch2EJz49sRs42K64XCNsKGqoovtFIs8D9a7bFgygJ6moqF4nztuV7gVcW5FniWdd0tgM7aJVg2fQrVE8sFt/klsCWKnXPoPH5p7/cnPr4i9+fn/l2cwcpnTEtqYN1ENPXp+az2t23Tu3tPvnTq4m0lgLTNI1FF8iAbKXlRP8V36wteO70lsVrsj7LG763GTCNRRdSSh70xVBK0IburON4m/N1R9g1h5Oic9bd4L5Np0cdTc3VhnoPyDeGW/ydxt3ehm4Ox6X1Kc/POc68abuoBpbn8/BwJO1doBi9OKZ/QUwV8HT4iu7TyxbItNE33o41elxysfcrlxineRUFrNM8jTxxs3TTLJA8S/NL4auLb1L3/2z32rwYe9cPPss59eVVmPApjk1vBqeYLsrwlH1Y7Vomq0nagOwmBPl5JIX0VeozeQUTJkFeNukrbSLtKJ9M82ccRVkDPKHuvoZ/jkZAN6WMU9v3HV3VTIv5rtLwybvlI2/g1gCepleRKQxC+bqE3aF6maiSDKpjGUuk9wgLpz0lssr+H1GY5khXUTumyKOGbYWqgg2I5r9PMv5ipLej+A187pHfGVf5hJYS6pS3OJTV4Zzknix5BORZpYgOIdOP3HdM/wHp4f9hd8ePS/F/pL8A42tqkQ=="
_CS="public static class RfProbe { public static int Answer(int x) { return x + 4242; } }\n"
def _run(ident,folder):
    """A real run with a known answer. Returns (version, note)."""
    from . import outline
    out=folder/"out";work=folder/"work";out.mkdir()
    if ident=="csc":
        from . import modbuild
        src=folder/"RfProbe.cs";src.write_text(_CS,encoding="utf-8",newline="\n");r=modbuild.build([(src,"RfProbe.cs")],out,work,name="RfProbe",seconds=90);made=next(out.rglob("RfProbe.dll"));rows=outline.read(made)["rows"]
        if not any(x["name"]=="RfProbe" and "Answer" in json.dumps(x) for x in rows):raise ValueError("The compiled program does not hold what the source says")
        return r["compiler"].rpartition(" ")[2],"compiled a small program, and its content is right"
    if ident=="jadx":
        p=folder/"probe.jar"
        with zipfile.ZipFile(p,"w") as z:z.writestr("RfProbe.class",base64.b64decode(_CLASS))
    else:p=folder/"probe.dll";p.write_bytes(zlib.decompress(base64.b64decode(_DLL)))
    outline.source(p,out,work,seconds=90);rows=[json.loads(x) for x in (out/"functions.jsonl").read_text(encoding="utf-8").splitlines()]
    if not any("4242" in x["pseudo_c"] or "0x1092" in x["pseudo_c"].lower() for x in rows):raise ValueError("The source code that it wrote is not right")
    m=_NUMBER.search(json.loads((out/outline.CODE).read_text(encoding="utf-8"))["tool_version"] or "");return m[0] if m else None,"wrote the source code of a small program, and it is right"
def _probe(ident):
    """In the process of a check, with the environment that a worker gets."""
    how=ROWS[ident]["check"]
    if how=="run":
        with tempfile.TemporaryDirectory(prefix="rf-tool-",ignore_cleanup_errors=True) as t:return _run(ident,Path(t).resolve())
    if how=="hash":
        from .upscale import weights
        weights(ident);return None,"the file is the published one"
    if how=="import":
        m=__import__({"pillow":"PIL.Image"}.get(ident,ident));return needs.importlib.metadata.version(ident) if ident=="capstone" else str(getattr(m,"__version__",None) or "") or None,"loaded in the Python of the worker"
    exe=_exe(ident)
    if not exe:raise ValueError("It was not found")
    p=subprocess.run([exe,*_VERSION[ident]],stdin=subprocess.DEVNULL,capture_output=True,timeout=60);lines=[x.strip() for x in (p.stdout+b"\n"+p.stderr).decode(errors="replace").splitlines() if x.strip(" -\t")]
    if p.returncode or not lines:raise ValueError(f"It ended with code {p.returncode}")
    # Java names the options of the environment first; a version is a number with a dot.
    m=next((m for x in lines if not x.startswith("Picked up") and (m:=_NUMBER.search(x))),None);return m[0] if m else None,"told its version"

def check(ident,caps,*,authorized):
    """Start one tool for real and keep what came out. {id, ok, note, version, how, ms, at}"""
    if not authorized:raise ValueError("Explicit authorization required")
    if ident not in ROWS:raise ValueError("Unknown tool")
    row=next(r for r in look(caps)["tools"] if r["id"]==ident)
    if not row["here"]:raise ValueError("This tool is not on this computer")
    if not row["can_check"]:raise ValueError("This tool has no check of its own. A finished task is its proof")
    env=needs.worker_env();packages=_packages();start=time.monotonic()
    try:p=subprocess.run([needs.worker_python(),"-m","reverseforge.registry",ident],cwd=Path(__file__).resolve().parents[1],env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=200);r=json.loads(p.stdout.decode("utf-8","replace").rsplit("RF_TOOL",1)[1])
    except subprocess.TimeoutExpired:r={"ok":False,"note":"It did not finish in time","version":None}
    except (IndexError,ValueError):r={"ok":False,"note":"It gave no usable answer. "+p.stderr.decode(errors="replace")[-200:],"version":None}
    r={"ok":r["ok"],"note":" ".join(r["note"].split())[:300],"version":r["version"],"how":ROWS[ident]["check"],"ms":round(1000*(time.monotonic()-start)),"at":int(time.time())}
    from . import projects,stores
    base=needs.home();base.mkdir(parents=True,exist_ok=True);base=base.resolve()
    with projects._lock(base):stores._write(base,base/KEPT,{"schema_version":1,"checks":{**_kept(),ident:{**r,"stamp":_stamp(ident,env,packages)}}})
    return {"id":ident,**r}

def main(argv):
    ident=argv[0]
    try:version,note=_probe(ident);r={"ok":True,"version":version,"note":note}
    except Exception as e:r={"ok":False,"version":None,"note":f"{type(e).__name__}: {e}"[:300]}
    print("RF_TOOL"+json.dumps(r));return 0
if __name__=="__main__":raise SystemExit(main(sys.argv[1:]))
