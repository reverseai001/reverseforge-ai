"""Optional Ghidra headless adapter. Requires a separately installed Ghidra."""
from pathlib import Path
import json
import os
import re
import shutil
import tempfile
import time
from . import scratch
from .analysis import run_tool
from .identify import identify
from .evidence import digest_bytes, is_link, load_object, read_bounded, MAX_FUNCTIONS, MAX_RUN, MOST_SPOTS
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

# Seconds that the decompiler gets for one function while Ghidra analyzes the program. In a large program Ghidra reads its hardest functions again after
# each new find, sixty seconds and gigabytes each time; Python 3.12 (8 MB) never got to the end. A small program keeps the sixty of Ghidra (docs/BENCHMARK.md 16).
LARGE=4*1024*1024;EACH=(60,10)
def _first(target,identity,timeout):
    """What the quick map knows of this program, or nothing: Ghidra then finds everything by itself, as before."""
    from . import quickmap,readers
    if readers.reads("map",identity)!="yes":return []
    try:return quickmap.known(target,seconds=max(10,min(120,timeout//5)))
    except ValueError:return []
PROJECT="reverseforge-project.json"
def _about(identity,version):return {"schema_version":1,"sha256":identity["sha256"],"ghidra":version}
def _kept(project,identity,version,goes_on):
    """The folder of a Ghidra project that stays. A new one has to be empty, and one that goes on has to hold this program, analyzed by this version of Ghidra."""
    project=Path(project).resolve()
    if is_link(project):raise ValueError("Symlinks are not allowed for a Ghidra project")
    if goes_on:
        try:same=load_object(project/PROJECT)==_about(identity,version)
        except (ValueError,OSError):same=False
        if not same:raise ValueError("This folder does not hold a Ghidra project of this program made by this version of Ghidra")
    else:
        project.mkdir(parents=True,exist_ok=True)
        if any(project.iterdir()):raise ValueError("Choose an empty folder for the Ghidra project")
    return project
def _before(run,identity,detail):
    """The run that a new one goes on from, checked."""
    from .detail import Detail
    from .match import rows
    meta=load_object(run/"ghidra-run.json")
    if meta.get("status")!="ok" or (meta.get("input") or {}).get("sha256")!=identity["sha256"]:raise ValueError("The earlier analysis is of another program, or it did not finish")
    if not meta.get("limit_reached"):raise ValueError("The earlier analysis holds every function already")
    if bool(meta.get("detail_sha256"))!=detail:raise ValueError("The earlier analysis has no assembly, blocks and data flow; analyze the program again" if detail else "The earlier analysis has assembly, blocks and data flow; go on with them")
    signed=b""
    if meta.get("signatures_sha256"):
        signed=read_bounded(run/"signatures.jsonl",MAX_RUN)
        if digest_bytes(signed)!=meta["signatures_sha256"]:raise ValueError("Signature export hash mismatch")
    return {"rows":rows(run),"signatures":signed,"detail":Detail(run,meta) if detail else None,"analysis_cut":"analysis" in (meta.get("cut_by_time") or ())}

def decompile(target: Path, output: Path, ghidra_home: Path, *, authorized: bool,
              max_functions: int=100, timeout: int=300, max_types: int=500, signatures: bool=True, detail: bool=True, project: Path=None, after: Path=None, spots: dict=None, known_first: bool=True) -> dict:
    """project: a folder that keeps the analyzed program of Ghidra, so that a later call can go on. after: the run that this one goes on from, with the
    same project. Ghidra then analyzes nothing again; it reads the next functions, and the new run holds the old ones too.
    An old function is read again when a new one says more about its signature.
    spots: {"read": addresses, "near": addresses}, starts that another tool found (spots.py). Ghidra then does not analyze the whole program: it makes
    functions of these starts and reads only the first group. The run says so, because what it does not show can still exist.
    known_first: the quick map reads the program first, where it was measured for that, and Ghidra begins with its firm starts and jump tables."""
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
    if spots is not None:
        if after is not None or project is not None:raise ValueError("Chosen functions are read without a project that stays")
        spots={k:[str(a) for a in spots.get(k,())] for k in ("read","near")}
        if not 1<=len(spots["read"])<=MOST_SPOTS or len(spots["near"])>MAX_FUNCTIONS or any(not re.fullmatch("[0-9a-f]{1,16}",a) for v in spots.values() for a in v):raise ValueError(f"Choose 1–{MOST_SPOTS} functions by their address")
        max_functions=len(spots["read"]);max_types=0;signatures=False
    identity=identify(target);before=None
    if after is not None:
        if project is None:raise ValueError("Going on needs the folder with the Ghidra project of the first analysis")
        before=_before(Path(after).resolve(),identity,detail)
        if len(before["rows"])+max_functions>MAX_FUNCTIONS:raise ValueError(f"One analysis holds at most {MAX_FUNCTIONS} functions, and the earlier one has {len(before['rows'])}")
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
    with scratch.folder("reverseforge-ghidra-") as td:
        tmp=Path(td);kept=_kept(project,identity,ghidra_version(home),before is not None) if project is not None else None
        export=tmp/"functions.jsonl"
        types=tmp/"types.jsonl";signed=tmp/"signatures.jsonl";more=tmp/"detail.jsonl"
        known=[]
        if before:known=[str(tmp/"known.txt")];(tmp/"known.txt").write_text("".join(r["address"]+"\n" for r in before["rows"]),encoding="utf-8",newline="\n")
        if spots:(tmp/"spots.txt").write_text("".join(f"{a} 1\n" for a in spots["read"])+"".join(f"{a} 0\n" for a in spots["near"]),encoding="utf-8",newline="\n")
        began=time.monotonic();first=_first(target,identity,timeout) if known_first and not before and not spots else []
        if first:(tmp/"first.txt").write_text("".join(l+"\n" for l in first),encoding="ascii",newline="\n");timeout=max(30,int(timeout-(time.monotonic()-began)))
        # A Ghidra project of its own for each program prevents contamination across analyses.
        result=run_tool([str(exe),str(kept or tmp),"RFProject",*(["-process","-noanalysis"] if before else ["-import",str(target),*(["-noanalysis"] if spots else [])]),
                         "-scriptPath",str(scripts),"-preScript","RFOptions.java","-" if before else str(EACH[target.stat().st_size>LARGE]),str(timeout),*([str(tmp/"first.txt")] if first else []),"-postScript","RFExport.java",
                         str(export),str(max_functions),*([str(more)] if detail else ["-"] if known or spots else []),*(known or (["-"] if spots else [])),*([str(tmp/"spots.txt")] if spots else []),
                         *(["-postScript","RFTypes.java",str(types),str(max_types)] if max_types else []),
                         *(["-postScript","RFSign.java",str(signed),str(max_functions),*known] if signatures else []),"-analysisTimeoutPerFile",str(max(10,timeout*6//10)),
                         *([] if kept else ["-deleteProject"])],timeout=timeout)
        if kept and not before and result.get("status")=="ok" and export.is_file():(kept/PROJECT).write_text(json.dumps(_about(identity,ghidra_version(home)),indent=2)+"\n",encoding="utf-8",newline="\n")
        if export.is_file():
            rows=[];old={r["address"]:r for r in before["rows"]} if before else {};changed={}
            try:
                with export.open(encoding="utf-8") as f:
                    for line in f:
                        if len(rows)>=max_functions and not old: break
                        if not line.endswith("\n") and result.get("status")=="timeout":break  # the time ended in the middle of this function
                        item=json.loads(line)
                        if not isinstance(item,dict) or "status" not in item:
                            raise ValueError("Invalid Ghidra export")
                        if item.get("address") in old:changed[item["address"]]=item
                        else:rows.append(item)
            except (ValueError,OSError) as e:
                result["export_error"]=str(e)
            else:
                said=result.get("stdout") or "";cut=[k for k,w in (("analysis","Analysis timed out at"),("reading","ReverseForge: the time ended after")) if w in said]
                if result.get("status")=="timeout":cut.append("export")
                if before and before["analysis_cut"]:cut=["analysis",*cut]  # the steps read one project, and its analysis did not end
                if cut:result["cut_by_time"]=cut  # what is here is right as far as it goes, and it is not everything
                result["limit_reached"]=len(rows)>=max_functions or bool(cut);reading=[c for c in cut if c!="analysis"]
                result["more_to_read"]=len(rows)>=max_functions or bool(reading)
                if before:result.update(functions_added=len(rows),functions_read_again=len(changed));rows=sorted([*(changed.get(a,r) for a,r in old.items()),*rows],key=lambda r:(":" in r["address"],len(r["address"]),r["address"]))
                dest.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows),encoding="utf-8",newline="\n")
                result["functions_sha256"]=digest_bytes(dest.read_bytes())
                result["functions_exported"]=len(rows)
                result["functions_ok"]=sum(r.get("status")=="ok" and bool(r.get("pseudo_c","").strip()) for r in rows)
                result["functions_failed"]=len(rows)-result["functions_ok"]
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
            try:
                raw=read_bounded(signed,MAX_RUN)
                if before and before["signatures"]:raw=b"\n".join([*before["signatures"].splitlines(),*raw.splitlines()[1:]])+b"\n"
                n=len(read_signatures(raw))
            except (ValueError,OSError,TypeError,KeyError) as e:result["signatures_error"]=str(e)[:300]
            else:(output/"signatures.jsonl").write_bytes(raw);result.update(signatures_sha256=digest_bytes(raw),signatures_exported=n)
        if detail and dest.is_file():
            # Assembly, blocks and data flow, read later in parts. Also never a reason to lose the functions.
            from . import detail as d
            try:result.update(d.pack(more,output,result["functions_sha256"],before and before["detail"]))
            except (ValueError,OSError,TypeError,KeyError) as e:
                result["detail_error"]=str(e)[:300]
                for n in (d.PACKED,d.INDEX):(output/n).unlink(missing_ok=True)
            else:
                from . import structures
                try:result.update(structures.save(output,result,{r["address"]:r["name"] for r in map(json.loads,filter(None,dest.read_bytes().split(b"\n")))}))
                except (ValueError,OSError,TypeError,KeyError,RecursionError) as e:result["structures_error"]=str(e)[:300]
        if not dest.is_file() or result.get("status")!="ok" or not result.get("functions_ok"):
            result["status"]="incomplete"
            why=java_hint() or ("Ghidra needed more memory than its Java may use. Read chosen functions of this program, or set GHIDRA_HEADLESS_MAXMEM, for example to 4G, before the engine starts" if "OutOfMemoryError" in (result.get("stdout") or "")+(result.get("stderr") or "") else "")
            if why:result["hint"]=why
        if spots:result.update(only=len(spots["read"]),limit_reached=True)
        if first:result["known_first"]={"functions":sum(l[0]=="F" for l in first),"stubs":sum(l[0]=="S" for l in first),"jumps":sum(l[0]=="J" for l in first)}
        result["input"]=identity
        result["tool_version"]=ghidra_version(home)
        result["limitations"]="Pseudo-C is evidence, not recovered original source. Export can be partial."
        (output/"ghidra-run.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
    return result
