"""Optional Ghidra headless adapter. Requires a separately installed Ghidra."""
from pathlib import Path
import json
import os
import shutil
import tempfile
from .analysis import run_tool
from .identify import identify
from .evidence import digest_bytes, read_bounded
from .ghidra_types import MAX_EXPORT, parse

def ghidra_version(home):
    """application.version from the installation's own properties file, or None."""
    try:text=(Path(home)/"Ghidra"/"application.properties").read_bytes()[:65536].decode("utf-8",errors="replace")
    except OSError:return None
    for line in text.splitlines():
        key,_,value=line.partition("=")
        if key.strip()=="application.version":return value.strip()[:64] or None
    return None

def java_hint():
    """The start file of Ghidra 12.2 on Windows loses letters like ã in the folder of the JDK. Other folders may have them."""
    java=str(shutil.which("java") or os.environ.get("JAVA_HOME") or "") if os.name=="nt" else ""
    return "" if java.isascii() else "The folder of the JDK has a letter outside A-Z, which stops Ghidra on Windows. Use a JDK in a folder like C:\\ReverseForge"

def decompile(target: Path, output: Path, ghidra_home: Path, *, authorized: bool,
              max_functions: int=100, timeout: int=300, max_types: int=500, signatures: bool=True, detail: bool=True) -> dict:
    if not authorized:
        raise ValueError("Authorization required")
    if not (1<=max_functions<=5000 and 30<=timeout<=1800):
        raise ValueError("Use 1–5000 functions and 30–1800 seconds")
    if not 0<=max_types<=5000:
        raise ValueError("Use 0–5000 types")
    target=Path(target).resolve()
    output=Path(output).resolve()
    if not target.is_file() or target==output or output in target.parents:
        raise ValueError("Invalid input or output")
    identity=identify(target)
    home=Path(ghidra_home).resolve()
    exe=home/"support"/("analyzeHeadless.bat" if os.name=="nt" else "analyzeHeadless")
    if os.name=="nt" and set('"&|<>^%!')&set(f"{target}{output}{home}{tempfile.gettempdir()}"):
        raise ValueError("Ghidra starts through a batch file on Windows, so paths must not contain \" & | < > ^ % or !")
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
        types=tmp/"types.jsonl";signed=tmp/"signatures.jsonl";more=tmp/"detail.jsonl"
        # A distinct disposable Ghidra project prevents contamination across analyses.
        result=run_tool([str(exe),str(tmp),"RFProject","-import",str(target),
                         "-scriptPath",str(scripts),"-postScript","RFExport.java",
                         str(export),str(max_functions),*([str(more)] if detail else []),
                         *(["-postScript","RFTypes.java",str(types),str(max_types)] if max_types else []),
                         *(["-postScript","RFSign.java",str(signed),str(max_functions)] if signatures else []),"-analysisTimeoutPerFile",str(timeout-20),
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
                dest.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8",newline="\n")
                result["functions_sha256"]=digest_bytes(dest.read_bytes())
                result["functions_exported"]=len(rows)
                result["functions_ok"]=sum(r.get("status")=="ok" and bool(r.get("pseudo_c","").strip()) for r in rows)
                result["functions_failed"]=len(rows)-result["functions_ok"]
                result["limit_reached"]=len(rows)>=max_functions
        if max_types and types.is_file():
            # Types are extra evidence: a damaged export is reported and never blocks the functions.
            try:
                raw=read_bounded(types,MAX_EXPORT);_,rows,complete=parse(raw)
            except (ValueError,OSError,TypeError,KeyError) as e:
                result["types_error"]=str(e)[:300]
            else:
                (output/"types.jsonl").write_bytes(raw)
                result.update(types_sha256=digest_bytes(raw),types_exported=len(rows),types_complete=complete)
        if signatures:
            # As with types: useful for match-runs, and never a reason to lose the functions.
            from .match import read_signatures
            try:raw=read_bounded(signed,MAX_EXPORT);n=len(read_signatures(raw))
            except (ValueError,OSError,TypeError,KeyError) as e:result["signatures_error"]=str(e)[:300]
            else:(output/"signatures.jsonl").write_bytes(raw);result.update(signatures_sha256=digest_bytes(raw),signatures_exported=n)
        if detail and dest.is_file():
            # Assembly, blocks and data flow, read later in parts. Also never a reason to lose the functions.
            from . import detail as d
            try:result.update(d.pack(more,output,result["functions_sha256"]))
            except (ValueError,OSError,TypeError,KeyError) as e:
                result["detail_error"]=str(e)[:300]
                for n in (d.PACKED,d.INDEX):(output/n).unlink(missing_ok=True)
            else:
                from . import structures
                try:result.update(structures.save(output,result,{r["address"]:r["name"] for r in map(json.loads,filter(None,dest.read_bytes().split(b"\n")))}))
                except (ValueError,OSError,TypeError,KeyError,RecursionError) as e:result["structures_error"]=str(e)[:300]
        if not dest.is_file() or result.get("status")!="ok" or not result.get("functions_ok"):
            result["status"]="incomplete"
            why=java_hint()
            if why:result["hint"]=why
        result["input"]=identity
        result["tool_version"]=ghidra_version(home)
        result["limitations"]="Pseudo-C is evidence, not recovered original source. Export can be partial."
        (output/"ghidra-run.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
    return result
