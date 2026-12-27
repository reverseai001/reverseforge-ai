"""Optional Ghidra headless adapter. Requires a separately installed Ghidra."""
from pathlib import Path
import json
import tempfile
from .analysis import run_tool
from .identify import identify
from .evidence import digest_bytes

def ghidra_version(home):
    """application.version from the installation's own properties file, or None."""
    try:text=(Path(home)/"Ghidra"/"application.properties").read_bytes()[:65536].decode("utf-8",errors="replace")
    except OSError:return None
    for line in text.splitlines():
        key,_,value=line.partition("=")
        if key.strip()=="application.version":return value.strip()[:64] or None
    return None

def decompile(target: Path, output: Path, ghidra_home: Path, *, authorized: bool,
              max_functions: int=100, timeout: int=300) -> dict:
    if not authorized:
        raise ValueError("Authorization required")
    if not (1<=max_functions<=500 and 30<=timeout<=1800):
        raise ValueError("Use 1–500 functions and 30–1800 seconds")
    target=Path(target).resolve()
    output=Path(output).resolve()
    if not target.is_file() or target==output or output in target.parents:
        raise ValueError("Invalid input or output")
    identity=identify(target)
    home=Path(ghidra_home).resolve()
    exe=home/"support"/"analyzeHeadless"
    if not exe.is_file():
        raise ValueError("Ghidra installation not found: support/analyzeHeadless")
    scripts=Path(__file__).parent/"ghidra_scripts"
    output.mkdir(parents=True,exist_ok=True)
    dest=output/"functions.jsonl"
    if dest.exists():
        raise ValueError("Choose a fresh output directory (functions.jsonl exists)")
    with tempfile.TemporaryDirectory(prefix="reverseforge-ghidra-") as td:
        tmp=Path(td)
        export=tmp/"functions.jsonl"
        # A distinct disposable Ghidra project prevents contamination across analyses.
        result=run_tool([str(exe),str(tmp),"RFProject","-import",str(target),
                         "-scriptPath",str(scripts),"-postScript","RFExport.java",
                         str(export),str(max_functions),"-analysisTimeoutPerFile",str(timeout-20),
                         "-deleteProject"],timeout=timeout)
        if export.is_file():
            rows=[]
            try:
                with export.open(encoding="utf-8") as f:
                    for line in f:
                        if len(rows)>=max_functions: break
                        item=json.loads(line)
                        if not isinstance(item,dict) or "status" not in item:
                            raise ValueError("Invalid Ghidra export")
                        rows.append(item)
            except (ValueError,OSError) as e:
                result["export_error"]=str(e)
            else:
                dest.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8")
                result["functions_sha256"]=digest_bytes(dest.read_bytes())
                result["functions_exported"]=len(rows)
                result["functions_ok"]=sum(r.get("status")=="ok" and bool(r.get("pseudo_c","").strip()) for r in rows)
                result["functions_failed"]=len(rows)-result["functions_ok"]
                result["limit_reached"]=len(rows)>=max_functions
        if not dest.is_file() or result.get("status")!="ok" or not result.get("functions_ok"):
            result["status"]="incomplete"
        result["input"]=identity
        result["tool_version"]=ghidra_version(home)
        result["limitations"]="Pseudo-C is evidence, not recovered original source. Export can be partial."
        (output/"ghidra-run.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    return result
