"""What a task really needs on this computer, what is already there, and getting only the rest after an approval.

Nothing here runs a command from outside: a task and its parts are fixed names. Installing is done by the reviewed
scripts/setup-worker.py and by upscale.download, both with pinned hashes or versions. Everything else is only named, with
its official page. An environment that a person made is used, but never changed.
"""
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from . import policy
from .evidence import is_link

MB=10**6
GIB=1024**3
WINDOWS=os.name=="nt"
CHOICE="tools.json"
SETUP=Path(__file__).resolve().parents[1]/"scripts/setup-worker.py"
# how: "tools" JDK and Ghidra of the setup, "python" packages of the setup, "models" pinned files, "torch" the large packages,
# "own" is installed by the person. Sizes are of the pinned files for Windows, disk sizes were measured on Linux; None is unknown.
PARTS={
    "java":{"name":"JDK (Temurin)","how":"tools","download":142*MB,"disk":303*MB,"source":"https://adoptium.net/"},
    "ghidra":{"name":"Ghidra","how":"tools","download":550*MB,"disk":885*MB,"source":"https://github.com/NationalSecurityAgency/ghidra"},
    "pillow":{"name":"Pillow","how":"python","package":"pillow","pin":"Pillow==13.0.0","download":7*MB,"disk":25*MB,"source":"https://pypi.org/project/pillow/"},
    "numpy":{"name":"NumPy","how":"python","package":"numpy","pin":"numpy==2.3.5","download":13*MB,"disk":70*MB,"source":"https://pypi.org/project/numpy/"},
    "etcpak":{"name":"etcpak","how":"python","package":"etcpak","pin":"etcpak==0.9.15","download":3*MB,"disk":3*MB,"source":"https://pypi.org/project/etcpak/"},
    "torch":{"name":"PyTorch","how":"torch","package":"torch","pin":"torch==2.8.0 torchvision==0.23.0","download":{"gpu":3461*MB,"cpu":619*MB},"disk":{"gpu":7*GIB,"cpu":2*GIB},"source":"https://pytorch.org/"},
    "spandrel":{"name":"Spandrel","how":"torch","package":"spandrel","pin":"spandrel==0.4.1","download":MB,"disk":2*MB,"source":"https://pypi.org/project/spandrel/"},
    "x4plus":{"name":"RealESRGAN_x4plus","how":"models","download":64*MB,"disk":64*MB,"source":"https://github.com/xinntao/Real-ESRGAN"},
    "x2plus":{"name":"RealESRGAN_x2plus","how":"models","download":64*MB,"disk":64*MB,"source":"https://github.com/xinntao/Real-ESRGAN"},
    "texconv":{"name":"texconv","how":"models","download":MB,"disk":MB,"source":"https://github.com/microsoft/DirectXTex"},
    "nvidia":{"name":"NVIDIA driver","how":"own","download":None,"disk":None,"source":"https://www.nvidia.com/drivers/"},
    "jadx":{"name":"JADX","how":"own","download":None,"disk":None,"source":"https://github.com/skylot/jadx"},
    "android-sdk":{"name":"Android SDK","how":"own","download":None,"disk":None,"source":"https://developer.android.com/studio#command-line-tools-only"},
    "gradle":{"name":"Gradle","how":"own","download":None,"disk":None,"source":"https://gradle.org/releases/"},
    "ilspycmd":{"name":"ILSpy (ilspycmd)","how":"own","download":None,"disk":None,"source":"https://github.com/icsharpcode/ILSpy"},
    "csc":{"name":".NET SDK 8 or newer","how":"own","download":None,"disk":None,"source":"https://dotnet.microsoft.com/download"},
    "cl":{"name":"Visual C++ Build Tools","how":"own","download":None,"disk":None,"source":"https://visualstudio.microsoft.com/visual-cpp-build-tools/"},
    "gcc":{"name":"GCC","how":"own","download":None,"disk":None,"source":"https://gcc.gnu.org/"},
    "cmake":{"name":"CMake","how":"own","download":None,"disk":None,"source":"https://cmake.org/download/"},
    "cuda-toolkit":{"name":"CUDA Toolkit","how":"own","download":None,"disk":None,"source":"https://developer.nvidia.com/cuda-downloads"},
    "comfyui":{"name":"ComfyUI","how":"own","download":None,"disk":None,"source":"https://github.com/Comfy-Org/ComfyUI"},
    "chainner":{"name":"chaiNNer","how":"own","download":None,"disk":None,"source":"https://github.com/chaiNNer-org/chaiNNer"},
}
# need: every row is met by one of its parts. extra: useful, not needed. without: often recommended, but not used by this program.
TASKS={
    "inspect":{"title":"Inventory and inspection of files","need":[],"extra":[]},
    "decompile":{"title":"Decompile programs with Ghidra","need":[["java"],["ghidra"]],"extra":[],"lighter":"inspect"},
    "texture":{"title":"Check and convert textures, enlarge without AI","need":[["pillow"],["numpy"]],"extra":[]},
    "texture-bc7":{"title":"Write DDS textures in BC7","need":[["pillow"],["numpy"],["etcpak","texconv"]],"extra":["texconv"]},
    "texture-ai":{"title":"Enlarge textures with AI","need":[["pillow"],["numpy"],["torch"],["spandrel"],["x4plus","x2plus"]],"extra":["x2plus","etcpak"],"lighter":"texture","without":["cuda-toolkit","comfyui","chainner"]},
    "android-read":{"title":"Read the code of Java and Android programs","need":[["java"],["jadx","android-sdk"]],"extra":[],"lighter":"inspect"},
    "android-build":{"title":"Build Android projects","need":[["java"],["android-sdk"],["gradle"]],"extra":[],"lighter":"android-read"},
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

def worker_env(python=None):
    here=str(Path(__file__).resolve().parents[1]);more=os.environ.get("PYTHONPATH") if (python or worker_python())==engine_python() else None  # packages for this Python only
    env=dict(os.environ);env.update(PYTHONPATH=here+(os.pathsep+more if more else ""),PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1",REVERSEFORGE_ENGINE_PYTHON=engine_python());tools=home()/"tools"
    for name,need in (("JAVA_HOME","bin/java.exe" if WINDOWS else "bin/java"),("GHIDRA_HOME","support/"+("analyzeHeadless.bat" if WINDOWS else "analyzeHeadless"))):
        if name not in env and tools.is_dir():
            for d in sorted(tools.iterdir(),reverse=True):
                if (d/need).is_file():
                    env[name]=str(d)
                    if name=="JAVA_HOME":env["PATH"]=str(d/"bin")+os.pathsep+env.get("PATH","")
                    break
    return env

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
    new.write_text(json.dumps({"environment":None if p is None else str(p)},ensure_ascii=False)+"\n",encoding="utf-8",newline="\n");os.replace(new,to)
    return {"environment":None if p is None else str(p),"gpu":caps and (caps["gpu_check"] or {}).get("status"),"packages":versions(p) if p else {}}

# ---- what is there and what is missing

def sdk():
    """Folder of the Android SDK, or None."""
    for p in (os.environ.get("ANDROID_HOME"),os.environ.get("ANDROID_SDK_ROOT"),Path.home()/("AppData/Local/Android/Sdk" if WINDOWS else "Android/Sdk")):
        if p and (Path(p)/"cmdline-tools").is_dir():return Path(p)
    return None

def cuda(version):
    """CUDA number of a PyTorch version: 128 for 2.9.1+cu128, 0 for a build without it, None if the version does not say."""
    m=re.search(r"\+(?:cu(\d{2,3})|(cpu))",version or "");return None if not m else 0 if m[2] else int(m[1])

def for_job(type,params=None,tools=()):
    p=params or {}
    if type=="source":return "dotnet" if "ilspycmd" in tools else "android-read"
    if type=="texture-set":return "texture-ai" if p.get("backend")=="realesrgan" else "texture-bc7" if p.get("bc7") else "texture"
    if type!="texture-upscale":return {"decompile":"decompile","texture-2x":"texture","compile":"dotnet-build","android-build":"android-build"}.get(type,"inspect")
    return "texture-ai" if p.get("backend")=="realesrgan" else "texture-bc7" if p.get("format")=="bc7" else "texture"

def plan(task,caps,*,device=None,found=None,environments_here=None):
    """Every part of a task with its state, the sizes of what is missing and the steps. Nothing is changed."""
    if task not in TASKS:raise ValueError("Unknown task. Choose one of: "+", ".join(TASKS))
    if device not in (None,"gpu","cpu"):raise ValueError("Choose gpu or cpu")
    t=TASKS[task];ai=task=="texture-ai";own=chosen();found=versions(own or (home()/"venv" if _python(home()/"venv").is_file() else None)) if found is None else found
    if ai and device is None:device="gpu" if caps["gpus"] else "cpu"
    if not ai:device=None
    have=set(caps["tools"])|set(caps["packages"])|({"nvidia"} if caps["gpus"] else set())|({"android-sdk"} if sdk() else set())|({"cuda-toolkit"} if shutil.which("nvcc") else set());why={}
    if "torch" in have and device=="gpu":
        n=cuda(found.get("torch"));new=any((g.get("compute_capability") or "").startswith("12.") for g in caps["gpus"])
        if n==0:have.discard("torch");why["torch"]="cpu_build"
        elif n and n<128 and new:have.discard("torch");why["torch"]="too_old_for_gpu"
    def row(k,required):
        p=PARTS[k];size=lambda n:p[n][device or "gpu"] if isinstance(p[n],dict) else p[n]
        return {"id":k,"name":p["name"],"required":required,"present":k in have,"version":found.get(p.get("package")) if k in have or k in why else None,"why":why.get(k),"how":p["how"],"download_bytes":size("download"),"disk_bytes":size("disk"),"source":p["source"]}
    rows=[];missing=[]
    for group in [*t["need"],*([["nvidia"]] if device=="gpu" else [])]:
        # Of several choices, the one that is there counts, else the first one that this program can install.
        k=next((x for x in group if x in have),None) or next((x for x in group if PARTS[x]["how"]!="own" and (x!="texconv" or WINDOWS)),group[0]);r=row(k,True);r["instead"]=[PARTS[x]["name"] for x in group if x!=k and (x!="texconv" or WINDOWS)];rows.append(r)
        if not r["present"]:missing.append(k)
    shown={r["id"] for r in rows};rows+=[row(k,False) for k in t["extra"] if k not in shown and (k!="texconv" or WINDOWS)];how={PARTS[k]["how"] for k in missing};steps=[]
    packages=[k for k in missing if PARTS[k]["how"] in ("python","torch")];models=[k for k in missing if PARTS[k]["how"]=="models"]
    if own and packages:
        pins=" ".join(PARTS[k]["pin"] for k in packages);index=f" --index-url https://download.pytorch.org/whl/{'cu128' if device=='gpu' else 'cpu'} --extra-index-url https://pypi.org/simple" if "torch" in packages else ""
        steps.append({"do":"own","parts":packages,"command":f'"{_python(own)}" -m pip install{index} {pins}'})
    if "tools" in how or packages and not own:
        steps.append({"do":"setup","tools":"tools" in how,"python":bool(packages) and not own,"upscale":device if "torch" in how and not own else "none"})
        if "torch" in how and not own:models=[]  # the setup brings them
    if models:steps.append({"do":"models","parts":models})
    steps+=[{"do":"own","parts":[k],"command":None} for k in missing if PARTS[k]["how"]=="own"]
    # Without a card, the large packages for it would be of no use.
    automatic=[] if "nvidia" in missing else [s for s in steps if s["do"]!="own"];brought=[r for r in rows if not r["present"] and any(r["id"] in s.get("parts",()) or s["do"]=="setup" and (r["how"]=="tools" and s["tools"] or r["how"] in ("python","torch") and s["python"] or r["how"]=="models" and s["upscale"]!="none") for s in automatic)]
    disk=sum(r["disk_bytes"] for r in brought);space=max([0,*([4*GIB] if any(s.get("tools") for s in automatic) else []),*([(PARTS["torch"]["disk"][device]*2+2*GIB)] if any(s.get("upscale","none")!="none" for s in automatic) else []),*([disk+GIB] if automatic else [])])
    try:free=shutil.disk_usage(next(p for p in (home(),*home().parents) if p.exists())).free
    except OSError:free=0
    here=environments() if environments_here is None else environments_here
    wanted=[r["id"] for r in rows if r["required"] and r["how"] in ("python","torch")]  # all of them, also what is here already
    better=[e for e in here if not e["in_use"] and not e["too_old"] and packages and all(PARTS[k]["package"] in e["packages"] for k in wanted) and not (device=="gpu" and "torch" in packages and (n:=cuda(e["packages"].get("torch"))) is not None and n<128)]
    return {"task":task,"title":t["title"],"device":device,"ready":not missing,"parts":rows,"missing":missing,"steps":steps,"download_bytes":sum(r["download_bytes"] for r in brought),"disk_bytes":disk,"space_needed_bytes":space,"disk_free_bytes":free,"fits":free>=space,"folder":str(home()),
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
            if ok and r["id"] in ("x4plus","x2plus"):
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

def install(task,*,device=None,approve,authorized,log=print):
    """Do the steps of the plan that has this code, then check the parts."""
    if not authorized:raise ValueError("Explicit authorization required")
    p=plan(task,facts(),device=device)
    if p["ready"]:return {"status":"already_there","check":check(task,facts(),p)}
    if not p["code"]:raise ValueError("Nothing here can be installed by this program. See the official pages of the parts")
    if approve!=p["code"]:raise ValueError("The list changed or was not approved. Look at the plan again")
    if not p["fits"]:raise ValueError(f"Not enough free disk space: {p['space_needed_bytes']//MB} MB are needed, {p['disk_free_bytes']//MB} MB are free. Nothing was changed")
    for s in p["steps"]:
        if s["do"]=="setup":
            if subprocess.run([*setup_command(s),"--authorized"],stdin=subprocess.DEVNULL).returncode:raise ValueError("The setup failed, see above. Running it again goes on with what is missing")
        elif s["do"]=="models":
            from .upscale import download
            log("Downloading "+", ".join(PARTS[k]["name"] for k in s["parts"]));download(authorized=True,only=s["parts"])
    caps=facts();p=plan(task,caps,device=device);r=check(task,caps,p)
    for x in r["parts"]:log(f"{'ok     ' if x['ok'] else 'missing'} {PARTS[x['id']]['name']} {x['note']}")
    broken=[x["id"] for x in r["parts"] if x["required"] and not x["ok"] and (PARTS[x["id"]]["how"]!="own" or x["note"]!="missing")]
    return {"status":"ready" if r["ok"] else "failed" if broken else "rest_is_yours","left":p["steps"],"check":r}

def device(caps,asked,ai):
    """Where a texture job would calculate on this computer, and why the GPU is not possible. The window explains the reasons."""
    g=caps["gpu_check"];card=caps["gpus"][0]["name"] if caps["gpus"] else None
    why="method" if not ai else "no_card" if not caps["gpus"] else "no_torch" if "torch" not in caps["packages"] else "not_tested" if not g else None if g["usable"] else g["status"]
    # Automatic takes the GPU only after it has calculated. A GPU that was asked for is never replaced.
    use="cpu" if not ai or asked=="cpu" else "gpu" if why is None else None if asked=="gpu" else "cpu"
    return {"asked":asked,"use":use,"name":(g["probe"].get("name") or card) if use=="gpu" else None,"gpu_problem":why,"detail":g["reason"] if g and not g["usable"] else None}
