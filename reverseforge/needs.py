"""What a task really needs on this computer, what is already there, and getting only the rest after an approval.

Nothing here runs a command from outside: a task and its parts are fixed names. Installing is done by toolbox.py, by the reviewed
scripts/setup-worker.py and by upscale.download, all with pinned hashes or versions. Everything else is only named, with
its official page, and can be shown by its folder. An environment that a person made is used, but never changed
here. Only doctor.align adds a missing small package to it, after the code that the person approved.
"""
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from . import policy,toolbox
from .evidence import is_link,patient

MB=10**6
GIB=1024**3
NETS=("pbrify-v4","pbrify-span-v4","ultrasharp-v2","realistic-rescaler")  # models for colors, the first one is what a setup brings; Real-ESRGAN only where a person names it
WINDOWS=os.name=="nt"
CHOICE="tools.json"
PLACES="tool-places.json"
STOP="setup.stop"
SETUP=Path(__file__).resolve().parents[1]/"scripts/setup-worker.py"
def _mine(k,**other):
    """A part that toolbox.py can install here, or one that the person installs."""
    r=toolbox.RECIPES[k];return {"name":r["name"],"how":"tools",**dict(zip(("download","disk"),toolbox.sizes(k))),"source":r["page"]} if r["get"] else {"name":r["name"],"how":"own","download":None,"disk":None,"source":r["page"],**other}
# how: "tools" one folder of toolbox.py, "python" packages of the setup, "models" pinned files, "torch" the large packages,
# "own" is installed by the person. Sizes are of the pinned files for Windows, disk sizes were measured on Linux; None is unknown.
PARTS={
    "java":_mine("java"),
    "jdk17":_mine("jdk17"),
    "ghidra":_mine("ghidra"),
    "pillow":{"name":"Pillow","how":"python","package":"pillow","pin":"Pillow==13.0.0","download":7*MB,"disk":25*MB,"source":"https://pypi.org/project/pillow/"},
    "numpy":{"name":"NumPy","how":"python","package":"numpy","pin":"numpy==2.3.5","download":13*MB,"disk":70*MB,"source":"https://pypi.org/project/numpy/"},
    "etcpak":{"name":"etcpak","how":"python","package":"etcpak","pin":"etcpak==0.9.15","download":3*MB,"disk":3*MB,"source":"https://pypi.org/project/etcpak/"},
    "capstone":{"name":"Capstone","how":"python","package":"capstone","pin":"capstone==5.0.9","download":2*MB,"disk":11*MB,"source":"https://pypi.org/project/capstone/"},
    "torch":{"name":"PyTorch","how":"torch","package":"torch","pin":"torch==2.8.0 torchvision==0.23.0","download":{"gpu":3461*MB,"cpu":619*MB},"disk":{"gpu":7*GIB,"cpu":2*GIB},"source":"https://pytorch.org/"},
    "spandrel":{"name":"Spandrel","how":"torch","package":"spandrel","pin":"spandrel==0.4.1","download":MB,"disk":2*MB,"source":"https://pypi.org/project/spandrel/"},
    **{m["id"]:{"name":m["name"],"how":"models","download":m["size"],"disk":m["size"],"source":m["page"]} for m in json.loads(Path(__file__).with_name("texture_models.json").read_text(encoding="utf-8"))["models"] if m["id"] in NETS},
    "x4plus":{"name":"RealESRGAN_x4plus","how":"models","download":64*MB,"disk":64*MB,"source":"https://github.com/xinntao/Real-ESRGAN"},
    "x2plus":{"name":"RealESRGAN_x2plus","how":"models","download":64*MB,"disk":64*MB,"source":"https://github.com/xinntao/Real-ESRGAN"},
    "texconv":{"name":"texconv","how":"models","download":MB,"disk":MB,"source":"https://github.com/microsoft/DirectXTex"},
    "nvidia":{"name":"NVIDIA driver","how":"own","download":None,"disk":None,"source":"https://www.nvidia.com/drivers/"},
    "jadx":_mine("jadx"),
    "android-sdk":{"name":"Android SDK","how":"own","download":None,"disk":None,"source":"https://developer.android.com/studio#command-line-tools-only"},
    "gradle":_mine("gradle"),
    "ilspycmd":_mine("ilspycmd"),
    "csc":_mine("csc"),
    "cl":{"name":"Visual C++ Build Tools","how":"own","download":None,"disk":None,"source":"https://visualstudio.microsoft.com/visual-cpp-build-tools/"},
    "gcc":_mine("gcc",name="GCC",source="https://gcc.gnu.org/"),
    "cmake":_mine("cmake"),
    "cuda-toolkit":{"name":"CUDA Toolkit","how":"own","download":None,"disk":None,"source":"https://developer.nvidia.com/cuda-downloads"},
    "comfyui":{"name":"ComfyUI","how":"own","download":None,"disk":None,"source":"https://github.com/Comfy-Org/ComfyUI"},
    "chainner":{"name":"chaiNNer","how":"own","download":None,"disk":None,"source":"https://github.com/chaiNNer-org/chaiNNer"},
}
# need: every row is met by one of its parts. extra: useful, not needed. without: often recommended, but not used by this program.
TASKS={
    "inspect":{"title":"Inventory and inspection of files","need":[],"extra":[]},
    "map":{"title":"Map functions and calls of native programs","need":[["capstone"]],"extra":[],"lighter":"inspect"},
    "decompile":{"title":"Decompile programs with Ghidra","need":[["java"],["ghidra"]],"extra":[],"lighter":"inspect"},
    "texture":{"title":"Check and convert textures, enlarge without AI","need":[["pillow"],["numpy"]],"extra":[]},
    "texture-bc7":{"title":"Write DDS textures in BC7","need":[["pillow"],["numpy"],["etcpak","texconv"]],"extra":["texconv"]},
    "texture-ai":{"title":"Enlarge textures with AI","need":[["pillow"],["numpy"],["torch"],["spandrel"],[*NETS,"x4plus","x2plus"]],"extra":["pbrify-span-v4","etcpak"],"lighter":"texture","without":["cuda-toolkit","comfyui","chainner"]},
    "android-read":{"title":"Read the code of Java and Android programs","need":[["java"],["jadx","android-sdk"]],"extra":[],"lighter":"inspect"},
    "android-build":{"title":"Build Android projects","need":[["jdk17"],["android-sdk"],["gradle"]],"extra":[],"lighter":"android-read"},
    "dotnet":{"title":"Read .NET programs with ILSpy","need":[["ilspycmd"]],"extra":[],"lighter":"inspect"},
    "dotnet-build":{"title":"Compile C# mods","need":[["csc"]],"extra":[]},
    "native-build":{"title":"Build C and C++ code","need":[["cl","gcc"] if WINDOWS else ["gcc"]],"extra":["cmake"]},
}

GENERAL="general"
def home():return Path(os.environ.get("REVERSEFORGE_HOME") or Path.home()/"ReverseForge")
def no_project(root):return Path(root)==(home()/GENERAL).resolve()

# ---- Python environments: found and read, not started

def _python(folder):
    """The Python of an environment, or of an installation of Python itself."""
    p=Path(folder);rows=[p/"Scripts/python.exe",p/"python.exe"] if WINDOWS else [p/"bin/python",p/"bin/python3"]
    return next((x for x in rows if x.is_file()),rows[0])

def _site(folder):
    return Path(folder)/"Lib/site-packages" if WINDOWS else next(iter(sorted(Path(folder).glob("lib/python3*/site-packages"))),Path(folder)/"none")

def _config(folder):
    """Lines of pyvenv.cfg, or None: then it is not an environment, but may be an installation."""
    try:text=(Path(folder)/"pyvenv.cfg").read_text(encoding="utf-8",errors="replace")[:4000]
    except OSError:return None
    return {k.strip().lower():v.strip() for k,_,v in (line.partition("=") for line in text.splitlines())}

def _version(folder):
    c=_config(folder);m=re.match(r"\d+\.\d+[\d.]*",(c.get("version") or c.get("version_info") or "")) if c else None
    if c is None:
        names=[p.name for p in (Path(folder).glob("python3*.dll") if WINDOWS else Path(folder).glob("lib/python3*"))];m=next((re.match(r"3\.\d+",n) for x in sorted(names) if (n:=re.sub(r"^python3\.?(\d+)(\.dll)?$",r"3.\1",x))!=x),None)
    return m[0].rstrip(".") if m else None

def _sites(folder):
    """Where the Python of this folder looks for packages, in its order. An environment made with --system-site-packages also
    uses the ones of the Python that made it: a PyTorch installed there belongs to it without being in its folder."""
    c=_config(folder);out=[_site(folder)]
    if c is not None and c.get("include-system-site-packages","").lower()!="true":return out
    short=".".join((_version(folder) or "").split(".")[:2])
    if short:out.append(Path(os.environ.get("APPDATA") or Path.home()/"AppData/Roaming")/f"Python/Python{short.replace('.','')}/site-packages" if WINDOWS else Path.home()/f".local/lib/python{short}/site-packages")
    if c and c.get("home"):
        base=Path(c["home"])
        if WINDOWS:out.append(base/"Lib/site-packages")
        else:out+=[base.parent/f"lib/python{short}/site-packages",base.parent/f"local/lib/python{short}/dist-packages",base.parent/"lib/python3/dist-packages"]
    return out

def versions(folder=None):
    """Versions of the packages that matter, from their installed records. No code of the environment runs."""
    want={p["package"] for p in PARTS.values() if "package" in p}|{"torchvision"};out={}
    try:rows=importlib.metadata.distributions(**({"path":[str(p) for p in _sites(folder)]} if folder else {}))
    except OSError:return out
    for d in rows:
        try:n=re.sub(r"[-_.]+","-",d.metadata["Name"] or "").lower();v=d.version
        except (OSError,TypeError,KeyError,ValueError):continue
        if n in want and n not in out and isinstance(v,str):out[n]=v[:60]
    return out

def _environment(folder):
    p=Path(folder)
    if not _python(p).is_file() or _config(p) is None and not _site(p).is_dir():return None
    n=_version(p);old=not n or tuple(int(x) for x in n.split(".")[:2])<(3,11)
    return {"folder":str(p),"name":p.name,"python":n,"packages":versions(p),"too_old":old}

def chosen():
    """The environment that the person chose instead of the one of the setup, or None."""
    p=home()/CHOICE
    try:v=json.loads(p.read_text(encoding="utf-8")).get("environment") if p.is_file() and not is_link(p) else None
    except (OSError,ValueError,AttributeError):return None
    return v if isinstance(v,str) and _python(v).is_file() else None

def _installed():
    """Usual folders of Python itself on Windows. Others can be chosen by their folder."""
    if not WINDOWS:return []
    return [p for v,sub in (("LOCALAPPDATA","Programs/Python"),("ProgramFiles","")) if os.environ.get(v) for p in sorted((Path(os.environ[v])/sub).glob("Python3*")) if p.is_dir()]

def environments():
    """Environments in the folder of ReverseForge, the chosen one, and installations of Python that have packages for this program."""
    try:rows=sorted(p for p in home().iterdir() if p.is_dir() and not is_link(p))
    except OSError:rows=[]
    c=chosen();now=Path(c) if c else home()/"venv"
    if c and now not in rows:rows.append(now)
    out=[e for p in rows[:200] if (e:=_environment(p))]
    try:out+=[e for p in _installed()[:20] if p not in rows and (e:=_environment(p)) and e["packages"]]
    except OSError:pass
    return [{**e,"in_use":Path(e["folder"])==now} for e in out]

def engine_python():
    """The Python of the engine itself. A worker can run in another one, and was told by worker_env."""
    return os.environ.get("REVERSEFORGE_ENGINE_PYTHON") or sys.executable

def worker_python():
    """The chosen Python, else the one of scripts/setup-worker.py because it has the packages for textures, else the one of the engine."""
    p=_python(chosen() or home()/"venv");return str(p) if p.is_file() else engine_python()

# ---- programs: shown by the person, of the computer, or installed by toolbox.py

def tools_home():return home()/"tools"
_X=".exe" if WINDOWS else ""
# What has to be in a folder that the person shows, and nothing is started to look at it.
SHOWN={"java":("bin/java"+_X,),"jdk17":("bin/java"+_X,),"ghidra":("support/analyzeHeadless"+(".bat" if WINDOWS else ""),),"jadx":("bin/jadx"+(".bat" if WINDOWS else ""),),"gradle":("bin/gradle"+(".bat" if WINDOWS else ""),),
       "ilspycmd":("ilspycmd"+_X,"bin/ilspycmd"+(".cmd" if WINDOWS else "")),"csc":("dotnet"+_X,),"cmake":("bin/cmake"+_X,"cmake"+_X),"gcc":("bin/gcc"+_X,"gcc"+_X),"android-sdk":("cmdline-tools",)}
def places():
    """{program: folder} that the person showed, only those that still hold it."""
    p=home()/PLACES
    try:v=json.loads(p.read_text(encoding="utf-8")) if p.is_file() and not is_link(p) else {}
    except (OSError,ValueError):return {}
    return {k:Path(f) for k,f in v.items() if k in SHOWN and isinstance(f,str) and any((Path(f)/x).exists() for x in SHOWN[k])} if isinstance(v,dict) else {}
def show(ident,folder,*,authorized):
    """Use a program that is already on this computer in a folder of its own. It is not copied, changed or started. None forgets it."""
    if not authorized:raise ValueError("Explicit authorization required")
    if ident not in SHOWN:raise ValueError("This program cannot be shown by its folder")
    now=places()
    if folder is None:now.pop(ident,None)
    else:
        p=Path(folder).expanduser().resolve();p=next((x for x in (p,p.parent) if any((x/f).exists() for f in SHOWN[ident])),None)
        if p is None:raise ValueError(f"This folder does not have {PARTS[ident]['name']}: {SHOWN[ident][0]} is missing")
        n=toolbox.java_major(p) if ident in ("java","jdk17") else None
        if ident=="java" and n and n<GHIDRA_JAVA or ident=="jdk17" and n and not n in GRADLE_JAVA:raise ValueError(f"This is Java {n}. "+(f"Ghidra needs {GHIDRA_JAVA} or newer" if ident=="java" else "Gradle 8.14 needs Java 17 to 24"))
        now[ident]=p
    home().mkdir(parents=True,exist_ok=True);to=home()/PLACES;new=to.with_name(PLACES+".new")
    if is_link(to) or is_link(new):raise ValueError("Unsafe link in the folder of ReverseForge")
    new.write_text(json.dumps({k:str(v) for k,v in now.items()},ensure_ascii=False)+"\n",encoding="utf-8",newline="\n");patient(os.replace,new,to);return {"id":ident,"folder":str(now[ident]) if ident in now else None}

GHIDRA_JAVA=21;GRADLE_JAVA=range(17,25)
def _java_of(path):
    """The home of the Java that a PATH leads to."""
    exe=shutil.which("java",path=path);return Path(os.path.realpath(exe)).parents[1] if exe else None
def gradle_java(env):
    """A JDK that Gradle 8.14 runs on, or None. One that does not say its version counts, as before."""
    rows=[places().get("jdk17"),env.get("JAVA_HOME"),_java_of(os.environ.get("PATH")),_java_of(env.get("PATH")),toolbox.find(tools_home(),"jdk17")];rows=[Path(p) for p in rows if p and Path(p).is_dir()]
    return next((p for p in rows if toolbox.java_major(p) in GRADLE_JAVA),None) or next((p for p in rows if toolbox.java_major(p) is None),None)

def worker_env(python=None):
    """What a worker is started with. A program that the person showed comes first, then the ones of the computer, then the ones of toolbox.py."""
    here=str(Path(__file__).resolve().parents[1]);more=os.environ.get("PYTHONPATH") if (python or worker_python())==engine_python() else None  # packages for this Python only
    env=dict(os.environ);env.update(PYTHONPATH=here+(os.pathsep+more if more else ""),PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1",REVERSEFORGE_ENGINE_PYTHON=engine_python());shown=places();tools=tools_home();mine=lambda k:toolbox.find(tools,k)
    first=[];last=[]
    own=env.get("JAVA_HOME");old=own and (toolbox.java_major(own) or GHIDRA_JAVA)<GHIDRA_JAVA
    java=shown.get("java") or ((mine("java") or (None if own else mine("jdk17"))) if old or not own else None)
    if java:env["JAVA_HOME"]=str(java);first.append(java/"bin")
    ghidra=shown.get("ghidra") or (None if env.get("GHIDRA_HOME") else mine("ghidra"))
    if ghidra:env["GHIDRA_HOME"]=str(ghidra)
    if "android-sdk" in shown:env["ANDROID_HOME"]=str(shown["android-sdk"])
    if "csc" in shown:env["DOTNET_ROOT"]=str(shown["csc"])
    for k in ("jadx","gradle","ilspycmd","csc","cmake","gcc"):
        if k in shown:first.append(next((shown[k]/x).parent for x in SHOWN[k] if (shown[k]/x).exists()))
        elif p:=mine(k):last.append((p/toolbox.RECIPES[k]["exe"]).parent)
    have=[x for x in env.get("PATH","").split(os.pathsep) if x];first=[str(x) for x in first];last=[str(x) for x in last if str(x) not in have]
    env["PATH"]=os.pathsep.join([*first,*(x for x in have if x not in first),*last]);return env

def _run(python,args,timeout=180):
    try:p=subprocess.run([python,*args],cwd=Path(__file__).resolve().parents[1],env=worker_env(python),stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout)
    except subprocess.TimeoutExpired:raise ValueError("The Python of the worker gave no answer in time") from None
    if p.returncode:raise ValueError("The Python of the worker does not start: "+(p.stderr or b"").decode(errors="replace")[-300:])
    return p.stdout

def facts(probe=False,python=None):
    """capabilities.discover, answered by the Python that would do the work, with the tools of the setup, and whether a worker starts in it."""
    python=python or worker_python();return {**json.loads(_run(python,["-m","reverseforge.cli","capabilities",*(["--probe-gpu"] if probe else [])])),"worker":starts(python)}

def starts(python=None):
    """Import everything that a worker imports, in the Python that it would use. Packages that are there do not prove that this program runs in it."""
    python=python or worker_python()
    try:
        p=subprocess.run([python,"-m","reverseforge.startup"],cwd=Path(__file__).resolve().parents[1],env=worker_env(python),stdin=subprocess.DEVNULL,capture_output=True,timeout=120);r=json.loads(p.stdout or b"null")
        if type(r) is dict and type(r.get("ok")) is bool and type(r.get("failed")) is list:return r
        why=("NoAnswer","It gave no usable answer")
    except subprocess.TimeoutExpired:why=("NoAnswer","It gave no answer in time")
    except OSError as e:why=(type(e).__name__,str(e.strerror or e))
    except ValueError:why=("NoAnswer",f"It ended with code {p.returncode}: "+(p.stderr or b"").decode(errors="replace")[-300:])
    return {"ok":False,"python":None,"executable":python,"checked":0,"stopped":0,"failed":[{"module":None,"type":why[0],"text":why[1][:300],"file":None,"line":None}]}

def why_not(r):
    """The first reason of starts() in one line."""
    f=r["failed"][0];return f"{f['type']}{' in '+f['file'] if f['file'] else ''}{', line '+str(f['line']) if f['line'] else ''}: {f['text']}"

def use(folder,*,authorized):
    """Work with an environment that is already there, for example one with PyTorch. It is started once to check it, and not changed.
    None goes back to the environment of the setup."""
    if not authorized:raise ValueError("Explicit authorization required: this starts the Python of that folder")
    if folder is not None:
        p=Path(folder).expanduser().resolve();e=_environment(p) or _environment(p.parent)  # also its folder Scripts or bin
        if not e:raise ValueError("This folder has no Python environment (venv) and no Python")
        p=Path(e["folder"])
        if e["too_old"]:raise ValueError("Python 3.11 or newer is needed")
        caps=facts("torch" in e["packages"],str(_python(p)))  # a real calculation, compared with the CPU
        if tuple(int(x) for x in caps["python"].split(".")[:2])<(3,11):raise ValueError("Python 3.11 or newer is needed")
        if not caps["worker"]["ok"]:raise ValueError(f"The worker does not start in this environment (Python {caps['python']}): "+why_not(caps["worker"]))
        if "torch" in e["packages"] and caps["gpus"] and not (caps["gpu_check"] or {}).get("usable"):raise ValueError("PyTorch in this environment cannot use the GPU: "+str((caps["gpu_check"] or {}).get("reason")))
    else:p=caps=None
    home().mkdir(parents=True,exist_ok=True);to=home()/CHOICE;new=to.with_name(CHOICE+".new")
    if is_link(to) or is_link(new):raise ValueError("Unsafe link in the folder of ReverseForge")
    new.write_text(json.dumps({"environment":None if p is None else str(p)},ensure_ascii=False)+"\n",encoding="utf-8",newline="\n");patient(os.replace,new,to)
    return {"environment":None if p is None else str(p),"gpu":caps and (caps["gpu_check"] or {}).get("status"),"packages":versions(p) if p else {}}

# ---- what is there and what is missing

def sdk():
    """Folder of the Android SDK, or None."""
    for p in (places().get("android-sdk"),os.environ.get("ANDROID_HOME"),os.environ.get("ANDROID_SDK_ROOT"),Path.home()/("AppData/Local/Android/Sdk" if WINDOWS else "Android/Sdk")):
        if p and (Path(p)/"cmdline-tools").is_dir():return Path(p)
    return None

def cuda(version):
    """CUDA number of a PyTorch version: 128 for 2.9.1+cu128, 0 for a build without it, None if the version does not say."""
    m=re.search(r"\+(?:cu(\d{2,3})|(cpu))",version or "");return None if not m else 0 if m[2] else int(m[1])

def for_job(type,params=None,tools=()):
    p=params or {}
    if type=="source":return "dotnet" if "ilspycmd" in tools else "android-read"
    if type=="texture-set":return "texture-ai" if p.get("backend") in ("realesrgan","model") else "texture-bc7" if p.get("bc7") else "texture"
    if type!="texture-upscale":return {"decompile":"decompile","map":"map","texture-2x":"texture","compile":"dotnet-build","android-build":"android-build","package-change":"texture","package-study":"texture","package-graphics":"texture"}.get(type,"inspect")
    return "texture-ai" if p.get("backend") in ("realesrgan","model") else "texture-bc7" if p.get("format")=="bc7" else "texture"

def plan(task,caps,*,device=None,found=None,environments_here=None,parts=None,again=False):
    """Every part of a task, or of a choice of parts, with its state, the sizes of what is missing and the steps. Nothing is changed.
    again: get the chosen programs of toolbox.py and models once more, to repair or renew them."""
    if (task is None)==(parts is None) or task is not None and task not in TASKS:raise ValueError("Unknown task. Choose one of: "+", ".join(TASKS))
    if device not in (None,"gpu","cpu"):raise ValueError("Choose gpu or cpu")
    if parts is not None and (not parts or len(set(parts))!=len(parts) or set(parts)-set(PARTS)):raise ValueError("Unknown part. Choose from: "+", ".join(PARTS))
    if again and (task is not None or any(PARTS[k]["how"] not in ("tools","models") for k in parts)):raise ValueError("Only programs and models that ReverseForge installed can be repaired")
    t=TASKS[task] if task else {"title":None,"need":[[k] for k in parts],"extra":[]};ai=any(k in ("torch","spandrel") for g in t["need"] for k in g);own=chosen();found=versions(own or (home()/"venv" if _python(home()/"venv").is_file() else None)) if found is None else found
    if ai and device is None:device="gpu" if caps["gpus"] else "cpu"
    if not ai:device=None
    have=set(caps["tools"])|set(caps["packages"])|({"nvidia"} if caps["gpus"] else set())|({"android-sdk"} if sdk() else set())|({"cuda-toolkit"} if shutil.which("nvcc") else set());why={}
    if "torch" in have and device=="gpu":
        n=cuda(found.get("torch"));new=any((g.get("compute_capability") or "").startswith("12.") for g in caps["gpus"])
        if n==0:have.discard("torch");why["torch"]="cpu_build"
        elif n and n<128 and new:have.discard("torch");why["torch"]="too_old_for_gpu"
    asked=[k for g in t["need"] for k in g];num=caps.get("versions") or {}
    if "ghidra" in asked and "java" in have and num.get("java") and num["java"]<GHIDRA_JAVA:have.discard("java");why["java"]="too_old_for_ghidra"
    if "ilspycmd" in asked and "ilspycmd" not in have and num.get("dotnet") and num["dotnet"]<10:have.discard("csc");why["csc"]="too_old_for_ilspy"
    if num.get("dotnet") and num.get("dotnet_base") is False and {"csc"}&set(asked):have.discard("csc");why["csc"]="without_base_classes"
    if again:have-=set(parts)
    def row(k,required):
        p=PARTS[k];size=lambda n:p[n][device or "gpu"] if isinstance(p[n],dict) else p[n]
        return {"id":k,"name":p["name"],"newest":toolbox.RECIPES[k]["version"] if p["how"]=="tools" else None,"required":required,"present":k in have,"version":found.get(p.get("package")) if k in have or k in why else None,"why":why.get(k),"how":p["how"],"can_show":k in SHOWN,"download_bytes":size("download"),"disk_bytes":size("disk"),"source":p["source"]}
    rows=[];missing=[]
    # What a missing program of toolbox.py runs on comes with it, before it.
    before=lambda k:[*(x for d in toolbox.RECIPES[k]["needs"] for x in before(d)),*toolbox.RECIPES[k]["needs"]] if k in toolbox.RECIPES and PARTS[k]["how"]=="tools" else []
    groups=[]
    for g in [*t["need"],*([["nvidia"]] if device=="gpu" and (task or "torch" in asked) else [])]:
        if len(g)==1 and g[0] not in have:groups+=[[d] for d in before(g[0]) if [d] not in groups and d not in {x for y in t["need"] for x in y}]
        if g not in groups:groups.append(g)
    for group in groups:
        # Of several choices, the one that is there counts, else the first one that this program can install.
        k=next((x for x in group if x in have),None) or next((x for x in group if PARTS[x]["how"]!="own" and (x!="texconv" or WINDOWS)),group[0]);r=row(k,True);r["instead"]=[PARTS[x]["name"] for x in group if x!=k and (x!="texconv" or WINDOWS)];rows.append(r)
        if not r["present"]:missing.append(k)
    shown={r["id"] for r in rows};rows+=[row(k,False) for k in t["extra"] if k not in shown and (k!="texconv" or WINDOWS)];how={PARTS[k]["how"] for k in missing};steps=[]
    packages=[k for k in missing if PARTS[k]["how"] in ("python","torch")];models=[k for k in missing if PARTS[k]["how"]=="models"]
    if own and packages:
        pins=" ".join(PARTS[k]["pin"] for k in packages);index=f" --index-url https://download.pytorch.org/whl/{'cu128' if device=='gpu' else 'cpu'} --extra-index-url https://pypi.org/simple" if "torch" in packages else ""
        steps.append({"do":"own","parts":packages,"command":f'"{_python(own)}" -m pip install{index} {pins}'})
    if programs:=sorted((k for k in missing if PARTS[k]["how"]=="tools"),key=list(toolbox.RECIPES).index):steps.append({"do":"tools","parts":programs,**({"again":True} if again else {})})
    if packages and not own:
        steps.append({"do":"setup","tools":False,"python":True,"upscale":device if "torch" in how and not own else "none"})
        if "torch" in how and not own:models=[]  # the setup brings them
    if models:steps.append({"do":"models","parts":models,**({"again":True} if again else {})})
    steps+=[{"do":"own","parts":[k],"command":None} for k in missing if PARTS[k]["how"]=="own"]
    # Without a card, the large packages for it would be of no use.
    problem="folder_letters" if WINDOWS and {"java","ghidra"}&set(programs) and not str(home()).isascii() else None
    automatic=[] if "nvidia" in missing or problem else [s for s in steps if s["do"]!="own"];brought=[r for r in rows if not r["present"] and any(r["id"] in s.get("parts",()) or s["do"]=="setup" and (r["how"] in ("python","torch") or r["how"]=="models" and s["upscale"]!="none") for s in automatic)]
    disk=sum(r["disk_bytes"] for r in brought);space=max([0,*([sum(PARTS[k]["download"]+PARTS[k]["disk"] for k in programs)+300*MB] if programs and automatic else []),*([(PARTS["torch"]["disk"][device]*2+2*GIB)] if any(s.get("upscale","none")!="none" for s in automatic) else []),*([disk+GIB] if automatic else [])])
    try:free=shutil.disk_usage(next(p for p in (home(),*home().parents) if p.exists())).free
    except OSError:free=0
    here=environments() if environments_here is None else environments_here
    wanted=[r["id"] for r in rows if r["required"] and r["how"] in ("python","torch")]  # all of them, also what is here already
    better=[e for e in here if not e["in_use"] and not e["too_old"] and packages and all(PARTS[k]["package"] in e["packages"] for k in wanted) and not (device=="gpu" and "torch" in packages and (n:=cuda(e["packages"].get("torch"))) is not None and n<128)]
    return {"task":task,"title":t["title"],"device":device,"ready":not missing,"parts":rows,"missing":missing,"steps":steps,"download_bytes":sum(r["download_bytes"] for r in brought),"disk_bytes":disk,"space_needed_bytes":space,"disk_free_bytes":free,"fits":free>=space,"folder":str(home()),"problem":problem,"asked":parts,"again":again,
            "reuse":[{k:e[k] for k in ("folder","name","packages")} for e in better],"lighter":t.get("lighter"),"without":[row(k,False) for k in t.get("without",())],"code":policy.ticket("tools",task,device,steps,str(home())) if automatic else None}

def check(task,caps,p=None):
    """Start or read every part that is there, once. For after an installation; found is not the same as working."""
    p=p or plan(task,caps);out=[];python=worker_python();names=[PARTS[r["id"]]["package"] for r in p["parts"] if r["present"] and "package" in PARTS[r["id"]]];told={}
    if names:
        code="import importlib,json,sys\nr={}\nfor n in sys.argv[1:]:\n    try:m=importlib.import_module({'pillow':'PIL.Image'}.get(n,n));r[n]=[True,'']\n    except Exception as e:r[n]=[False,type(e).__name__+': '+str(e)[:200]]\nprint('RF_CHECK'+json.dumps(r))"
        try:told=json.loads(_run(python,["-c",code,*names]).decode().rsplit("RF_CHECK",1)[1])
        except (ValueError,IndexError,subprocess.TimeoutExpired) as e:told={n:[False,str(e)[:200]] for n in names}
    for r in p["parts"]:
        k=r["id"];ok,note=r["present"],"" if r["present"] else "missing"
        try:
            if ok and r["id"] in (*NETS,"x4plus","x2plus"):
                from .upscale import weights
                weights(k)
            elif ok and "package" in PARTS[k]:ok,note=told.get(PARTS[k]["package"],[False,"no answer"])
            elif ok and k=="java":
                env=worker_env();exe=shutil.which("java",path=env["PATH"]);q=subprocess.run([exe or "java","-version"],env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=60);ok=q.returncode==0;note=(q.stderr or q.stdout).decode(errors="replace").splitlines()[0][:100] if q.stderr or q.stdout else ""
            elif ok and k=="nvidia" and "torch" in told and told["torch"][0]:
                g=facts(True)["gpu_check"] or {};ok=bool(g.get("usable"));note=str(g.get("reason") or g.get("status") or "")[:200]
            elif ok and k not in ("nvidia",):note="found, not started"
        except (ValueError,OSError,subprocess.TimeoutExpired) as e:ok,note=False,str(e)[:200]
        out.append({"id":k,"required":r["required"],"ok":bool(ok),"note":note})
    # Every part can be there while this program does not start in that Python. That was so for a worker of 3.11, see issue 65.
    ready=starts(python);return {"task":task,"ok":ready["ok"] and all(r["ok"] for r in out if r["required"]),"parts":out,"worker":ready}

# ---- installing

def setup_command(step=None,*,ghidra=False,upscale="none"):
    if not SETUP.is_file():raise ValueError("This installation has no setup script")
    s=step or {"tools":ghidra,"python":True,"upscale":upscale}
    return [sys.executable,str(SETUP),"--into",str(home()),*([] if s["tools"] else ["--no-ghidra"]),*([] if s["python"] else ["--no-python"]),*(["--upscale",s["upscale"]] if s["upscale"]!="none" else [])]

def _setup_step(s,stop):
    """The setup script with its helpers. pip has no way to stop, so the whole group is ended; what it began is completed by the next try."""
    env={**os.environ,"REVERSEFORGE_STEPS":"1","PYTHONUNBUFFERED":"1"};extra={"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session":True}
    p=subprocess.Popen([*setup_command(s),"--authorized"],stdin=subprocess.DEVNULL,env=env,**extra)
    while p.poll() is None:
        if stop():
            from .worker import _end_tree
            _end_tree(p.pid);p.wait();raise toolbox.Stopped()
        time.sleep(0.3)
    if p.returncode:raise ValueError("The setup failed, see above. Running it again goes on with what is missing")

def install(task,*,device=None,approve,authorized,log=print,parts=None,again=False,stop=toolbox._never):
    """Do the steps of the plan that has this code, then start or read every part."""
    if not authorized:raise ValueError("Explicit authorization required")
    p=plan(task,facts(),device=device,parts=parts,again=again)
    if p["ready"]:return {"status":"already_there","check":check(task,facts(),p)}
    if p["problem"]=="folder_letters":toolbox.refuse(home(),["java"])
    if not p["code"]:raise ValueError("Nothing here can be installed by this program. See the official pages of the parts")
    if approve!=p["code"]:raise ValueError("The list changed or was not approved. Look at the plan again")
    if not p["fits"]:raise ValueError(f"Not enough free disk space: {p['space_needed_bytes']//MB} MB are needed, {p['disk_free_bytes']//MB} MB are free. Nothing was changed")
    of=sum(len(s["parts"]) if s["do"] in ("tools","models") else 1+(s["upscale"]!="none") for s in p["steps"] if s["do"]!="own");at=0;new=[]
    for s in p["steps"]:
        if stop():raise toolbox.Stopped()
        if s["do"]=="tools":toolbox.install(tools_home(),s["parts"],again=s.get("again",False),stop=stop,out=log,index=at,of=of);at+=len(s["parts"]);new+=s["parts"]
        elif s["do"]=="setup":_setup_step(s,stop);at+=1+(s["upscale"]!="none")
        elif s["do"]=="models":
            from . import upscale
            if s.get("again"):
                for k in s["parts"]:_model(k).unlink(missing_ok=True)
            upscale.download(authorized=True,only=s["parts"],stop=stop,out=log,index=at,of=of);at+=len(s["parts"])
    say=toolbox.Teller("check","",out=log);say("check");caps=facts();p=plan(task,caps,device=device,parts=parts);r=check(task,caps,p)
    from . import registry
    tools=set(caps["tools"]);r["parts"]+=[{"id":k,"required":True,"ok":k in tools,"note":"" if k in tools else "missing"} for k in new if k not in {x["id"] for x in r["parts"]}]  # what another tool brought along
    for x in r["parts"]:
        if x["ok"] and x["id"] in new and registry.ROWS.get(x["id"],{}).get("check"):
            say("check",what=PARTS[x["id"]]["name"]);c=registry.check(x["id"],caps,authorized=True);x["ok"]=c["ok"];x["note"]=c["version"] or c["note"] or x["note"]
    r["ok"]=r["ok"] and all(x["ok"] for x in r["parts"] if x["required"])
    for x in r["parts"]:log(f"{'ok     ' if x['ok'] else 'missing' if x['note']=='missing' else 'failed '} {PARTS[x['id']]['name']} {x['note']}")
    broken=[x["id"] for x in r["parts"] if x["required"] and not x["ok"] and (PARTS[x["id"]]["how"]!="own" or x["note"]!="missing")]
    return {"status":"ready" if r["ok"] else "failed" if broken else "rest_is_yours","left":p["steps"],"check":r}

# ---- what this program put here, and taking it away again

def _model(k):
    from . import dds,upscale
    m=upscale.known().get(k);return upscale.models_home()/(m["file"] if m else "texconv.exe")
def _told(k):
    from .upscale import known
    m=known().get(k);return {"name":m["name"],"page":m["page"],"license":m["license"]} if m else {"name":PARTS[k]["name"],"page":PARTS[k]["source"],"license":"MIT"}
_AI=("torch","torchvision","functorch","torchgen","spandrel","nvidia")
def _ai_files():
    """The large packages of the environment of the setup, by their names. Never those of another environment."""
    s=_site(home()/"venv")
    try:return [p for p in s.iterdir() if not is_link(p) and re.split(r"[-_.]",p.name.lower())[0] in _AI]
    except OSError:return []
def installed():
    """Programs, packages and models that ReverseForge got, with their real sizes, and what an interrupted download left. Projects and results are never here."""
    out=[{**x,"how":"tools"} for x in toolbox.installed(tools_home())];v=home()/"venv"
    if _config(v) is not None and not is_link(v):
        ai=_ai_files();n=sum(toolbox.size(p) if p.is_dir() else p.stat().st_size for p in ai);have=versions(v);whole=toolbox.size(v)
        out.append({"id":"venv","name":"Python environment","how":"python","folder":str(v),"version":_version(v),"packages":have,"old":False,"bytes":whole-n,"page":"https://pypi.org/","license":None})
        if "torch" in have:out.append({"id":"torch","name":"PyTorch","how":"torch","folder":str(_site(v)),"version":have["torch"],"old":False,"bytes":n,"page":PARTS["torch"]["source"],"license":"BSD-3-Clause, parts under others"})
    from .upscale import found
    from .dds import texconv_here
    for k in [*found(),*(["texconv"] if texconv_here() else [])]:p=_model(k);out.append({"id":k,**_told(k),"how":"models","folder":str(p.parent),"version":None,"old":False,"bytes":p.stat().st_size})
    left=toolbox.leftovers(tools_home())
    if left:out.append({"id":"downloads","name":"Unfinished downloads","how":"left","folder":str(tools_home()),"version":None,"old":False,"bytes":sum(toolbox.size(p) if p.is_dir() else p.stat().st_size for p in left),"page":None,"license":None})
    shown=places();return {"folder":str(home()),"rows":out,"bytes":sum(r["bytes"] for r in out),"shown":[{"id":k,"name":PARTS[k]["name"],"folder":str(p)} for k,p in shown.items()],"can_show":[k for k in SHOWN]}

def outside(k):
    """Where this computer has the same program without the one of toolbox.py, or None."""
    t=tools_home();mine=lambda p:p and (Path(p)==t or t in Path(p).parents);path=os.pathsep.join(x for x in os.environ.get("PATH","").split(os.pathsep) if x and not mine(x));env={**os.environ,"PATH":path}
    if k in (s:=places()) and not mine(s[k]):return str(s[k])
    if k=="ghidra":v=env.get("GHIDRA_HOME") or env.get("GHIDRA_INSTALL_DIR");return v if v and not mine(v) else None
    if k in ("java","jdk17"):
        rows=[p for p in (env.get("JAVA_HOME"),_java_of(path)) if p and not mine(p)];ok=lambda p:(n:=toolbox.java_major(p)) is None or (n>=GHIDRA_JAVA if k=="java" else n in GRADLE_JAVA);return next((str(p) for p in rows if ok(p)),None)
    exe=shutil.which("dotnet" if k=="csc" else k,path=path);return exe

def remove_plan(ids,caps):
    """What would go, how much space it frees, what stops working and what this computer has besides. Nothing is changed."""
    have=installed();rows=[r for r in have["rows"] if r["id"] in ids]
    if not ids or len(set(ids))!=len(ids) or {r["id"] for r in rows}!=set(ids):raise ValueError("This is not something that ReverseForge installed")
    if "venv" in ids and Path(home()/"venv") in Path(engine_python()).parents:raise ValueError("ReverseForge itself runs in this Python environment")
    if "venv" in ids:rows+=[r for r in have["rows"] if r["id"]=="torch" and "torch" not in ids]
    other={k:outside(k) for k in ids if k in toolbox.RECIPES};gone={k for k in ids if not other.get(k)};packages=set(caps["packages"])
    if "torch" in ids and not chosen():packages-={"torch","spandrel"}
    if "venv" in ids and not chosen():packages&={k for k in versions(None)} if engine_python()==sys.executable else set()
    after={**caps,"tools":[k for k in caps["tools"] if k not in gone],"packages":sorted(packages)};ready=lambda c,k:plan(k,c,device="cpu" if k=="texture-ai" else None,found={},environments_here=[])["ready"]
    lost=[k for k in TASKS if ready(caps,k) and not ready(after,k)];needed=[r["name"] for r in have["rows"] if r["id"] in toolbox.RECIPES and r["id"] not in ids and set(toolbox.RECIPES[r["id"]]["needs"])&gone]
    return {"rows":[{k:r[k] for k in ("id","name","version","folder","bytes")}|{"outside":other.get(r["id"])} for r in rows],"bytes":sum(r["bytes"] for r in rows),"stops":lost,"needed_by":needed,"code":policy.ticket("tools-remove",sorted((r["id"],r["folder"]) for r in rows))}

def remove(ids,*,approve,authorized,log=print,stop=toolbox._never):
    """Take away what the approved list names, and nothing else. A program of the computer, a chosen environment, projects and results stay."""
    if not authorized:raise ValueError("Explicit authorization required")
    p=remove_plan(ids,facts())
    if approve!=p["code"]:raise ValueError("The list changed or was not approved. Look at the plan again")
    whole="venv" in ids;rows=[r for r in p["rows"] if not (whole and r["id"]=="torch")];failed=[]
    for n,r in enumerate(rows,1):
        if stop():raise toolbox.Stopped()
        k=r["id"];say=toolbox.Teller(k,r["name"],n,len(rows),log);say("remove")
        try:
            if k in toolbox.RECIPES:toolbox.remove(tools_home(),Path(r["folder"]).name)
            elif k=="venv":
                tools_home().mkdir(exist_ok=True)
                if is_link(home()/"venv"):raise ValueError("Unsafe link in the folder of ReverseForge")
                toolbox._wipe(toolbox._aside(home()/"venv",tools_home()).parent)
            elif k=="torch":
                names=sorted({d.metadata["Name"] for d in importlib.metadata.distributions(path=[str(_site(home()/"venv"))]) if re.split(r"[-_.]",(d.metadata["Name"] or "").lower())[0] in _AI})
                if subprocess.run([str(_python(home()/"venv")),"-m","pip","uninstall","-y","-q","--disable-pip-version-check",*names],stdin=subprocess.DEVNULL).returncode:raise ValueError("pip could not remove PyTorch, see above")
            elif k=="downloads":
                for x in toolbox.leftovers(tools_home()):toolbox._wipe(x) if x.is_dir() else x.unlink()
            else:_model(k).unlink()
            say("done");log(f"removed {r['name']}, {r['bytes']//MB} MB")
        except (ValueError,OSError) as e:say("failed");log(f"Error: {r['name']}: {e}");failed.append(k)
    return {"status":"failed" if failed else "removed","failed":failed,"bytes":sum(r["bytes"] for r in rows if r["id"] not in failed)}

def device(caps,asked,ai):
    """Where a texture job would calculate on this computer, and why the GPU is not possible. The window explains the reasons."""
    g=caps["gpu_check"];card=caps["gpus"][0]["name"] if caps["gpus"] else None
    why="method" if not ai else "no_card" if not caps["gpus"] else "no_torch" if "torch" not in caps["packages"] else "not_tested" if not g else None if g["usable"] else g["status"]
    # Automatic takes the GPU only after it has calculated. A GPU that was asked for is never replaced.
    use="cpu" if not ai or asked=="cpu" else "gpu" if why is None else None if asked=="gpu" else "cpu"
    return {"asked":asked,"use":use,"name":(g["probe"].get("name") or card) if use=="gpu" else None,"gpu_problem":why,"detail":g["reason"] if g and not g["usable"] else None}
