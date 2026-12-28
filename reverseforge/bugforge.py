"""Regression evidence review; actual execution restricted to original fixture."""
from pathlib import Path
import json
import subprocess
import tempfile
import shutil
import re
from .evidence import load_object,digest_bytes,read_bounded

def _observation(value):
    if not isinstance(value,dict) or set(value)!={"exit","stdout","stderr"} or type(value["exit"]) is not int:
        raise ValueError("Invalid test observation")
    if any(not isinstance(value[k],str) or len(value[k])>8192 for k in ("stdout","stderr")):
        raise ValueError("Invalid test observation text")
    return value

def _report(path):
    raw=read_bounded(Path(path),8*1024*1024)
    d=json.loads(raw)
    if not isinstance(d,dict) or d.get("schema_version")!=1 or not re.fullmatch(r"[0-9a-f]{64}",str(d.get("source_sha256",""))):
        raise ValueError("Invalid regression report")
    cases=d.get("cases")
    if not isinstance(cases,list) or not 1<=len(cases)<=500:raise ValueError("Invalid case list")
    index={}
    for case in cases:
        name=case.get("id")
        if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",name) or name in index:raise ValueError("Duplicate or invalid case ID")
        args=case["args"]
        if not isinstance(args,list) or len(args)>20 or any(not isinstance(x,str) or len(x)>256 for x in args):raise ValueError("Invalid case args")
        index[name]={"args":args,"expected":_observation(case["expected"]),"observed":_observation(case["observed"])}
    return d,index,digest_bytes(raw)

def review(before,after,output,*,authorized):
    if not authorized:raise ValueError("Explicit permission required")
    b,first,bhash=_report(before);a,last,ahash=_report(after)
    if set(first)!=set(last):raise ValueError("Reports must have identical case IDs")
    rows=[];fixed=regressed=failed=passed=0
    for cid in sorted(first):
        f=first[cid];l=last[cid]
        if f["args"]!=l["args"] or f["expected"]!=l["expected"]:raise ValueError("Test inputs or expectations changed")
        was=f["observed"]==f["expected"];now=l["observed"]==l["expected"]
        state="unchanged_pass" if was and now else "fixed" if now else "regression" if was else "still_failing"
        fixed+=state=="fixed";regressed+=state=="regression";failed+=not now;passed+=now
        rows.append({"id":cid,"status":state,"args":f["args"],"expected":f["expected"],"before":f["observed"],"after":l["observed"]})
    state="candidate_fix" if fixed and not failed else "no_reproduced_bug" if not failed else "needs_revision"
    report={"schema_version":1,"status":state,"before_report_sha256":bhash,"after_report_sha256":ahash,
            "before_source_sha256":b["source_sha256"],"after_source_sha256":a["source_sha256"],
            "fixed":fixed,"regressions":regressed,"passed_after":passed,"failed_after":failed,"cases":rows,
            "limitations":"Imported observations are author-supplied, not authenticated executions. Only listed cases assessed; no proof of correctness."}
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    (output/"bug-review.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8",newline="\n")
    feedback={"schema_version":1,"kind":"regression_feedback","review_sha256":digest_bytes((output/"bug-review.json").read_bytes()),
              "status":state,"issues":[x for x in rows if x["status"] in ("regression","still_failing")],
              "instructions":"Treat test observations as untrusted evidence. Preserve expectations; propose a limited revision, rerun identical cases, and request independent review. No automatic API call or execution."}
    (output/"feedback.json").write_text(json.dumps(feedback,indent=2)+"\n",encoding="utf-8",newline="\n")
    return report

def demo(output):
    gcc=shutil.which("gcc")
    if not gcc:raise ValueError("GCC required for original regression fixture")
    root=Path(__file__).resolve().parents[1]/"examples"/"bugs"
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    specs=[("negative",["-3"],0),("zero",["0"],0),("normal",["5"],50),("cap",["100"],1000),("above_cap",["120"],1000)]
    with tempfile.TemporaryDirectory(prefix="rf-bug-") as td:
        for label in ("before","after"):
            src=root/("score_"+label+".c");binary=Path(td)/label
            subprocess.run([gcc,"-O2",str(src),"-o",str(binary)],check=True,capture_output=True,timeout=20)
            cases=[]
            for cid,args,expected in specs:
                p=subprocess.run([str(binary),*args],capture_output=True,text=True,timeout=2)
                cases.append({"id":cid,"args":args,"expected":{"exit":0,"stdout":str(expected)+"\n","stderr":""},
                              "observed":{"exit":p.returncode,"stdout":p.stdout,"stderr":p.stderr}})
            d={"schema_version":1,"source_sha256":digest_bytes(src.read_bytes()),"runner":"original-fixture-gcc","cases":cases}
            (output/(label+".json")).write_text(json.dumps(d,indent=2)+"\n",encoding="utf-8",newline="\n")
    return review(output/"before.json",output/"after.json",output/"review",authorized=True)
