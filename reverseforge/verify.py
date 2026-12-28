"""Behavioral comparison limited to original, checked-in demo fixture sources."""
from pathlib import Path
import json
import random
import shutil
import subprocess
import tempfile

DEFAULT_SEED=2026
def compare_demo(output: Path, *, seed: int=DEFAULT_SEED, random_cases: int=100) -> dict:
    """Compile both original fixtures and compare exit status and output.

    This is a test harness demonstration, not a general binary sandbox.
    No path supplied by the caller is ever executed as a program.
    """
    if not 0 <= random_cases <= 1000:
        raise ValueError("random_cases must be between 0 and 1000")
    gcc=shutil.which("gcc")
    if not gcc:
        raise ValueError("GCC is required")
    root=Path(__file__).resolve().parents[1]
    sources=[root/"examples"/"demo.c",root/"examples"/"reconstruction.c"]
    if not all(p.is_file() for p in sources):
        raise ValueError("Run from a ReverseForge source checkout containing examples/")
    output=Path(output).resolve()
    output.mkdir(parents=True,exist_ok=True)
    summary=output/"verification.json"
    if summary.exists():
        raise ValueError("Choose a fresh output directory")
    rng=random.Random(seed)
    cases=[[],["-10001"],["-10000"],["-1"],["0"],["1"],["10000"],["10001"]]
    cases.extend([[str(rng.randint(-12000,12000))] for _ in range(random_cases)])
    report={"schema_version":1,"fixture_only":True,"seed":seed,"total_cases":len(cases),
            "passed":0,"failed":0,"builds":[],"mismatches":[],
            "limits":"Observed equivalence for these inputs only; not proof of universal equivalence."}
    with tempfile.TemporaryDirectory(prefix="reverseforge-verify-") as td:
        bins=[Path(td)/"original",Path(td)/"candidate"]
        for source,binary in zip(sources,bins):
            try:
                p=subprocess.run([gcc,"-O2",str(source),"-o",str(binary)],capture_output=True,timeout=90)  # the first start of a compiler can be slow
                report["builds"].append({"source":source.name,"returncode":p.returncode,
                                        "stderr":p.stderr[:8192].decode(errors="replace")})
            except (OSError,subprocess.TimeoutExpired) as e:
                report["builds"].append({"source":source.name,"error":str(e)})
                break
            if p.returncode!=0: break
        report["status"]="build_failed"
        if len(report["builds"])==2 and all(x.get("returncode")==0 for x in report["builds"]):
            for index,args in enumerate(cases):
                results=[]
                for binary in bins:
                    try:
                        p=subprocess.run([str(binary),*args],capture_output=True,timeout=2)
                        results.append({"exit":p.returncode,"stdout":p.stdout.decode(errors="replace"),
                                        "stderr":p.stderr.decode(errors="replace")})
                    except (OSError,subprocess.TimeoutExpired) as e:
                        results.append({"error":type(e).__name__})
                if results[0]==results[1] and "error" not in results[0]:
                    report["passed"]+=1
                else:
                    report["failed"]+=1
                    report["mismatches"].append({"case":index,"args":args,"original":results[0],"candidate":results[1]})
            report["status"]="passed" if report["failed"]==0 else "mismatch"
    summary.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
    return report
