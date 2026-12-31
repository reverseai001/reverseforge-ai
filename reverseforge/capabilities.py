"""What this computer can run: system, memory, disk, tools and GPU. Nothing is installed and nothing is sent."""
import csv
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

MIB=1024*1024
TOOLS={"java":"java","docker":"docker","jadx":"jadx","apktool":"apktool","ilspycmd":"ilspycmd","gcc":"gcc","cl":"cl","cmake":"cmake","gradle":"gradle","dotnet":"dotnet","node":"node","git":"git"}
PACKAGES={"pillow":"PIL","numpy":"numpy","torch":"torch","spandrel":"spandrel","pyelftools":"elftools","angr":"angr","z3":"z3","etcpak":"etcpak","capstone":"capstone","unitypy":"UnityPy"}
FAMILIES={5:"Maxwell",6:"Pascal",7:"Volta or Turing",8:"Ampere",9:"Hopper",10:"Blackwell (data center)",12:"Blackwell (GeForce RTX 50 and similar)"}

def ghidra_home():
    """The Ghidra folder this computer is set up for, or None."""
    for name in ("GHIDRA_HOME","GHIDRA_INSTALL_DIR"):
        v=os.environ.get(name)
        if v and (Path(v)/"support"/("analyzeHeadless.bat" if os.name=="nt" else "analyzeHeadless")).is_file():return Path(v)
    return None

def memory_status():
    """MEMORYSTATUSEX of Windows, or None."""
    import ctypes
    class Status(ctypes.Structure):
        _fields_=[("size",ctypes.c_ulong),("load",ctypes.c_ulong)]+[(n,ctypes.c_ulonglong) for n in ("total","free","page_total","page_free","virtual_total","virtual_free","extended")]
    s=Status();s.size=ctypes.sizeof(s)
    return s if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)) else None

def memory():
    """Physical memory in bytes that a program can use here, or None. In a container the container limit counts."""
    if os.name=="nt":s=memory_status();return int(s.total) if s else None
    try:total=os.sysconf("SC_PAGE_SIZE")*os.sysconf("SC_PHYS_PAGES")
    except (ValueError,OSError,AttributeError):return None
    for p in ("/sys/fs/cgroup/memory.max","/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:total=min(total,int(Path(p).read_text()))
        except (OSError,ValueError):pass
    return total if total>0 else None

def parse_nvidia_smi(text):
    """Rows of nvidia-smi --query-gpu=name,driver_version,memory.total,memory.free,compute_cap as csv without units."""
    out=[]
    for row in csv.reader(text.splitlines(),skipinitialspace=True):
        if len(row)!=5:continue
        def number(v,kind):
            try:return kind(v)
            except ValueError:return None
        cap=row[4].strip() if number(row[4],float) is not None and row[4].count(".")==1 else None;total,free=number(row[2],int),number(row[3],int)
        out.append({"name":row[0].strip()[:100],"driver":row[1].strip()[:40],"vram_bytes":None if total is None else total*MIB,"vram_free_bytes":None if free is None else free*MIB,"compute_capability":cap,"family":FAMILIES.get(int(cap.split(".")[0])) if cap else None})
    return out

def gpus():
    exe=shutil.which("nvidia-smi")
    if not exe:return []
    try:p=subprocess.run([exe,"--query-gpu=name,driver_version,memory.total,memory.free,compute_cap","--format=csv,noheader,nounits"],stdin=subprocess.DEVNULL,capture_output=True,timeout=20)
    except (OSError,subprocess.TimeoutExpired):return []
    return parse_nvidia_smi(p.stdout[:65536].decode(errors="replace")) if p.returncode==0 else []

# Runs in a separate process, because a broken driver can crash it. A result counts only if the GPU really calculated.
_PROBE='''
import json
r={}
try:
    import torch
    r["torch"]=torch.__version__;r["cuda"]=torch.version.cuda;r["available"]=torch.cuda.is_available()
    if r["available"]:
        r["name"]=torch.cuda.get_device_name(0);r["capability"]=".".join(map(str,torch.cuda.get_device_capability(0)));r["arch_list"]=torch.cuda.get_arch_list()
        torch.manual_seed(1);a=torch.rand(256,256);b=a.to("cuda");r["error"]=float(((b@b).cpu()-a@a).abs().max())
        image=torch.rand(1,3,64,64);k=torch.rand(8,3,3,3);r["conv_error"]=float((torch.nn.functional.conv2d(image.cuda(),k.cuda()).cpu()-torch.nn.functional.conv2d(image,k)).abs().max())
        r["bf16"]=bool(torch.cuda.is_bf16_supported());free,total=torch.cuda.mem_get_info();r["free_bytes"]=free;r["total_bytes"]=total
except ImportError:r["missing"]=True
except Exception as e:r["failed"]=type(e).__name__+": "+str(e)[:300]
print("RF_PROBE"+json.dumps(r))
'''

def judge_probe(r):
    """Say whether PyTorch can use the GPU, and why not."""
    def result(status,reason):return {"usable":status=="usable","status":status,"reason":reason,"probe":r}
    if not isinstance(r,dict):return result("failed","The probe gave no answer")
    if r.get("missing"):return result("no_torch","PyTorch is not installed for this Python")
    cap=r.get("capability");have=[a[3:] for a in r.get("arch_list",[]) if isinstance(a,str) and a.startswith("sm_") and a[3:].isdigit()]
    if cap and have:
        major,minor=cap.split(".")
        # Code for the same major version and an equal or lower minor version runs on the device.
        if not any(a[:-1]==major and int(a[-1])<=int(minor) for a in have):
            return result("unsupported_architecture",f"This PyTorch build ({r.get('torch')}, CUDA {r.get('cuda')}) has no code for sm_{major}{minor}."+(" Blackwell needs a build with CUDA 12.8 or newer." if major=="12" else ""))
    if r.get("failed"):return result("failed",r["failed"])
    if "torch" not in r:return result("failed","The probe gave no answer")
    if not r.get("cuda"):return result("cpu_build","This PyTorch build has no CUDA support")
    if not r.get("available"):return result("no_device","PyTorch finds no usable NVIDIA GPU or driver")
    errors=[r.get("error"),r.get("conv_error")]
    if any(not isinstance(e,(int,float)) or not 0<=e<0.01 for e in errors):return result("wrong_result","The GPU result differs from the CPU result")
    return result("usable","The GPU calculated a matrix product and a convolution that match the CPU")

def probe_gpu(timeout=120):
    try:p=subprocess.run([sys.executable,"-c",_PROBE],stdin=subprocess.DEVNULL,capture_output=True,timeout=timeout,cwd=Path(__file__).parents[1])
    except (OSError,subprocess.TimeoutExpired) as e:return judge_probe({"failed":type(e).__name__})
    for line in p.stdout.decode(errors="replace").splitlines():
        if line.startswith("RF_PROBE"):
            try:return judge_probe(json.loads(line[8:]))
            except ValueError:break
    return judge_probe({"failed":f"The probe ended with code {p.returncode}"})

def _tested():
    """A new calculation, with when and where it ran, so that nobody takes an older answer for it."""
    start=time.monotonic();r=probe_gpu();return {**r,"at":int(time.time()),"ms":round(1000*(time.monotonic()-start)),"python":platform.python_version()}
def discover(folder=".",*,probe=False):
    """Facts about this computer, without its name, user or paths."""
    tools=sorted(k for k,v in TOOLS.items() if shutil.which(v))
    if ghidra_home():tools.append("ghidra")
    from .dds import texconv_here
    from .needs import _java_of,gradle_java,sdk
    from .modbuild import compiler
    from .toolbox import java_major
    from .upscale import found
    tools+=found()+(["texconv"] if texconv_here() else [])+(["csc"] if (c:=compiler()) else [])+(["android-sdk"] if sdk() else [])+(["jdk17"] if gradle_java(os.environ) else [])
    packages=sorted(k for k,v in PACKAGES.items() if importlib.util.find_spec(v))
    from . import __version__
    return {"schema_version":1,"engine":__version__,"os":platform.system().lower(),"arch":platform.machine().lower(),"python":platform.python_version(),"cpus":os.cpu_count() or 1,"ram_bytes":memory(),"disk_free_bytes":shutil.disk_usage(folder).free,
            "tools":sorted(tools),"versions":{"java":java_major(_java_of(os.environ.get("PATH"))) if "java" in tools else None,"dotnet":int(c["version"].split(".")[0]) if c else None,"dotnet_base":bool(c["base"]) if c else None},"packages":packages,"gpus":gpus(),"gpu_check":_tested() if probe else None,
            "scope":"Tools were only found, not started. A listed GPU is not proof that a program can use it; use --probe-gpu for a real calculation."}
