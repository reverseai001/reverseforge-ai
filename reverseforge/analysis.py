"""Bounded static-tool execution. Does not execute target binaries."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import json
from .identify import identify

MAX_CAPTURE = 256*1024

def run_tool(args: list[str], timeout: int=30) -> dict:
    exe = shutil.which(args[0])
    if not exe:
        return {"status":"unavailable","tool":args[0]}
    try:
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            p = subprocess.run([exe,*args[1:]],stdin=subprocess.DEVNULL,stdout=out,
                              stderr=err,timeout=timeout,check=False)
            out.seek(0); err.seek(0)
            a=out.read(MAX_CAPTURE+1); b=err.read(MAX_CAPTURE+1)
            return {"status":"ok" if p.returncode==0 else "error","tool":args[0],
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
    output.mkdir(parents=True,exist_ok=True)
    (output/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    return report

def route(evidence:dict)->str:
    fmt=evidence["format"]
    if fmt=="PE" and evidence.get("managed"): return "ILSpy (managed .NET candidate)"
    if fmt in ("PE","ELF","Mach-O"): return "Ghidra headless (native candidate)"
    if fmt=="APK": return "JADX (Android candidate)"
    if fmt=="JAR": return "Vineflower or CFR (Java candidate)"
    if fmt=="WebAssembly": return "WABT (Wasm candidate)"
    return "Manual format identification"
