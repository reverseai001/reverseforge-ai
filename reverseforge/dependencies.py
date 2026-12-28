"""Static dependency reporting, not runtime resolution."""
from pathlib import Path
import re
import json
from .identify import identify
from .analysis import run_tool

def dependencies(target, output, *, authorized):
    if not authorized:
        raise ValueError("Explicit permission required")
    target=Path(target).resolve();output=Path(output).resolve()
    if output.exists() or output in target.parents:
        raise ValueError("Use a fresh output directory")
    evidence=identify(target)
    fmt=evidence["format"]
    if fmt=="ELF":args=["readelf","-d","-W",str(target)]
    elif fmt=="PE":args=["objdump","-p",str(target)]
    else:raise ValueError("Dependency adapter supports ELF and PE")
    result=run_tool(args,timeout=30)
    if identify(target)["sha256"]!=evidence["sha256"]:
        raise ValueError("Target changed during analysis")
    names=[]
    if result["status"]=="ok":
        raw=result.get("stdout","")
        pattern=r"\(NEEDED\)[^\n]*?\[([^\]\r\n]+)\]" if fmt=="ELF" else r"(?im)^\s*DLL Name:\s*([^\r\n]+)"
        names=sorted(set(x.strip() for x in re.findall(pattern,raw) if x.strip()))
    report={"schema_version":1,"input":evidence,"tool":result,"dependencies":names,
            "partial":result["status"]!="ok" or bool(result.get("truncated")),
            "limitations":"Direct names reported by a static parser, not transitive, delay-load completeness, or runtime resolution. No target execution. Isolate unknown files."}
    output.mkdir(parents=True,exist_ok=False)
    (output/"dependencies.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
    return report
