"""Bounded static-tool execution. Does not execute target binaries."""
from functools import lru_cache
from pathlib import Path
import os
import shutil
import signal
import subprocess
import tempfile
import json
from .identify import identify

MAX_CAPTURE = 256*1024

# Documented version switches only; a tool that is not listed gets no recorded version.
VERSION_ARGS={"readelf":["--version"],"objdump":["--version"],"javap":["-version"],"wasm-objdump":["--version"],
              "ilspycmd":["--version"],"jadx":["--version"],"rabin2":["-v"]}

@lru_cache(maxsize=64)
def _version(exe,name,stamp):
    try:p=subprocess.run([exe,*VERSION_ARGS[name]],stdin=subprocess.DEVNULL,capture_output=True,timeout=20)
    except (subprocess.TimeoutExpired,OSError):return None
    # Java launchers print environment notices to stderr, so prefer stdout.
    text=(p.stdout.strip() or p.stderr.strip())[:4096].decode(errors="replace")
    return text.splitlines()[0].strip()[:200] if p.returncode==0 and text else None

def tool_version(name):
    """First line the installed tool reports about itself, or None. Never derived from a guess."""
    exe=shutil.which(name)
    name=Path(name).name
    if not exe or name not in VERSION_ARGS:return None
    s=Path(exe).stat()
    return _version(exe,name,(s.st_size,s.st_mtime_ns))

def _below(pid):
    """Every process that this one started, and what those started. Linux only; elsewhere the program alone is known."""
    kids={}
    try:rows=[p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:return []
    for p in rows:
        try:kids.setdefault(int(Path("/proc",p,"stat").read_text(errors="replace").rpartition(")")[2].split()[1]),[]).append(int(p))
        except (OSError,ValueError,IndexError):pass
    out=[];todo=[pid]
    while todo:n=kids.pop(todo.pop(),[]);out+=n;todo+=n
    return out
def _stop(p):
    """End a tool with everything that it started: Ghidra begins as a script, and the script alone would leave Java and the decompilers with their memory.
    They stay in the group of the worker, so that the worker can still end all of them."""
    if os.name=="nt":subprocess.run(["taskkill","/PID",str(p.pid),"/T","/F"],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        for _ in range(3):  # what started meanwhile is found the next time
            left=_below(p.pid)
            for x in left:
                try:os.kill(x,signal.SIGKILL)
                except OSError:pass
            if not left:break
    p.kill();p.wait()

def run_tool(args: list[str], timeout: int=30) -> dict:
    exe = shutil.which(args[0])
    if not exe:
        return {"status":"unavailable","tool":args[0]}
    try:
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            p = subprocess.Popen([exe,*args[1:]],stdin=subprocess.DEVNULL,stdout=out,stderr=err)
            try:p.wait(timeout)
            except BaseException:_stop(p);raise
            out.seek(0); err.seek(0)
            a=out.read(MAX_CAPTURE+1); b=err.read(MAX_CAPTURE+1)
            return {"status":"ok" if p.returncode==0 else "error","tool":args[0],"tool_version":tool_version(args[0]),
                    "returncode":p.returncode,"stdout":a[:MAX_CAPTURE].decode(errors="replace"),
                    "stderr":b[:MAX_CAPTURE].decode(errors="replace"),
                    "truncated":len(a)>MAX_CAPTURE or len(b)>MAX_CAPTURE}
    except (subprocess.TimeoutExpired,OSError) as e:
        return {"status":"timeout" if isinstance(e,subprocess.TimeoutExpired) else "error",
                "tool":args[0],"error":str(e)}

def analyze(target: Path, output: Path, *, authorized: bool, external_tools: bool=False) -> dict:
    if not authorized:
        raise ValueError("Use --authorized only for binaries you have permission to analyze")
    target=Path(target).resolve()
    output=Path(output).resolve()
    if target == output or output in target.parents:
        raise ValueError("Output cannot overwrite or contain the target")
    evidence=identify(target)
    if external_tools:
        fmt=evidence["format"]
        commands = []
        if fmt=="ELF":
            commands = [["readelf","-h","-S","-s","-W",str(target)],["objdump","-p",str(target)]]
        elif fmt=="PE":
            commands = [["objdump","-f","-p",str(target)]]
        report_tools=[run_tool(x) for x in commands]
    else:
        report_tools=[]
    report={"schema_version":1,"input":evidence,"tools":report_tools,
            "limitations":["Static analysis only; no target execution.",
                           "Names, language and original source are not inferred without evidence.",
                           "No reconstruction or equivalence claim is made."],
            "next_step":route(evidence)}
    if evidence["format"] in ("ZIP","MSI","VBF","PAK","UTOC","RDAR","BSA","BA2","UNITYFS"):
        from . import inside
        try:report["inventory"]=inside.look(target)
        except (ValueError,OSError) as e:report["inventory"]={"problem":str(e)[:300]}
    output.mkdir(parents=True,exist_ok=True)
    (output/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
    return report

def route(evidence:dict)->str:
    fmt=evidence["format"]
    if fmt=="PE" and evidence.get("managed"): return "ILSpy (managed .NET candidate)"
    if fmt in ("PE","ELF","Mach-O"): return "Ghidra headless (native candidate)"
    if fmt=="APK": return "JADX (Android candidate)"
    if fmt=="JAR": return "Vineflower or CFR (Java candidate)"
    if fmt=="WebAssembly": return "WABT (Wasm candidate)"
    if fmt in ("ZIP","MSI","VBF","PAK","UTOC","RDAR","BSA","BA2","UNITYFS"): return "Read the list of what is inside, and add the file that matters"
    return "Manual format identification"
