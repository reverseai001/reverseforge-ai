"""Expected results from the original program, observed by its owner in a separate VM and imported here.

This module writes a kit and reads the answers. It never runs the analyzed program or the kit.
"""
import re
from pathlib import Path
from .behavior import MAX_OUTPUT,load_cases
from .evidence import digest_object,load_object,load_packet
from .session import write_new
from .vm_runner import validate_request

STATES=("ok","timeout","output_limit","start_failed")
_HASH=re.compile(r"[0-9a-f]{64}")

def _seal(d,key):return {**d,key:digest_object(d)}

def _check(d,key):
    if not isinstance(d.get(key),str) or d[key]!=digest_object({k:v for k,v in d.items() if k!=key}):raise ValueError("Request integrity check failed")
    return d

def request(packet_path,cases_path,out,*,authorized,repeats=3,timeout=10):
    """Fresh folder with the inputs, the runner and instructions. The program itself is not copied."""
    if not authorized:raise ValueError("Explicit authorization required")
    if type(repeats) is not int or not 2<=repeats<=10 or type(timeout) is not int or not 1<=timeout<=120:raise ValueError("Use 2–10 repeats and 1–120 seconds")
    packet=load_packet(Path(packet_path));cases=load_cases(cases_path);out=Path(out)
    if any("expected" in c for c in cases["cases"]) or "oracle" in cases:raise ValueError("Use cases without expected results; the original program supplies them")
    r=_seal({"schema_version":1,"kind":"oracle-request","packet_id":packet["packet_id"],"target_sha256":packet["input"]["sha256"],"repeats":repeats,"timeout_seconds":timeout,
             "cases":[{"id":c["id"],"args":c.get("args",[]),"stdin":c.get("stdin","")} for c in cases["cases"]]},"request_id")
    runner=(Path(__file__).parent/"vm_runner.py").read_text(encoding="utf-8")
    out.mkdir(parents=True,exist_ok=False);write_new(out/"request.json",r);(out/"vm_runner.py").write_text(runner,encoding="utf-8",newline="\n")
    (out/"README.md").write_text(f"""# Oracle kit

Records what the original program prints for {len(r['cases'])} inputs. Use it only for a program you own or may analyze.

1. Create a VM with nothing personal in it. Take a snapshot and turn its network off.
2. Copy this folder and the program into the VM. Its SHA-256 must be `{r['target_sha256']}`.
3. Run `python vm_runner.py --program PATH --label "test VM" --confirm-isolated-vm`.
4. Copy back only `observations.json` and restore the snapshot.
5. Run `reverseforge oracle-import request.json observations.json --out cases.json --authorized` here.

Read the output before sharing it: a program can print user names or paths. `--label` is stored too.
""",encoding="utf-8",newline="\n")
    return {"status":"written","request_id":r["request_id"],"packet_id":r["packet_id"],"target_sha256":r["target_sha256"],"cases":len(r["cases"]),"files":["README.md","request.json","vm_runner.py"],"scope":"Inputs and a runner for a separate VM. Nothing was executed."}

def _runs(row,repeats):
    runs=row.get("runs")
    if not isinstance(runs,list) or len(runs)!=repeats:raise ValueError("Observations need every repeat of every case")
    out=[]
    for r in runs:
        if not isinstance(r,dict) or set(r)!={"state","exit","stdout","stderr"} or r["state"] not in STATES or (type(r["exit"]) is not int if r["state"]=="ok" else r["exit"] is not None) or r["exit"] is not None and not -2**31<=r["exit"]<2**32:raise ValueError("Invalid observation")
        for k in ("stdout","stderr"):
            if not isinstance(r[k],str) or len(r[k])>2*MAX_OUTPUT or not re.fullmatch(r"(?:[0-9a-f]{2})*",r[k]):raise ValueError("Invalid observation output")
        out.append((r["state"],r["exit"],bytes.fromhex(r["stdout"]),bytes.fromhex(r["stderr"])))
    return out

def load_result(request_path,observations_path,*,newlines="exact"):
    """Cases with expected results, plus the ones that cannot serve as an expectation and why."""
    if newlines not in ("exact","lf"):raise ValueError("Unknown newline mode")
    r=validate_request(load_object(Path(request_path),4*1024*1024));o=load_object(Path(observations_path),64*1024*1024)
    if r.get("schema_version")!=1 or r.get("kind")!="oracle-request" or o.get("schema_version")!=1 or o.get("kind")!="oracle-observations":raise ValueError("Unsupported oracle files")
    if o.get("request_id")!=r["request_id"] or o.get("target_sha256")!=r["target_sha256"]:raise ValueError("Observations belong to a different request or program")
    env=o.get("environment")
    if not isinstance(env,dict) or set(env)!={"label","system","release","machine"} or any(not isinstance(v,str) or len(v)>200 or any(ord(c)<32 for c in v) for v in env.values()) or not env["label"].strip():raise ValueError("Invalid environment description")
    rows=o.get("cases")
    if not isinstance(rows,list) or any(not isinstance(x,dict) or set(x)!={"id","runs"} for x in rows) or [x["id"] for x in rows]!=[c["id"] for c in r["cases"]]:raise ValueError("Observations must cover every case once, in order")
    cases=[];left=[]
    for case,row in zip(r["cases"],rows):
        runs=_runs(row,r["repeats"])
        if newlines=="lf":runs=[(s,c,a.replace(b"\r\n",b"\n"),b.replace(b"\r\n",b"\n")) for s,c,a,b in runs]
        state,code,stdout,stderr=runs[0];why=None
        if any(x!=runs[0] for x in runs):why="unstable"
        elif state!="ok":why=state
        else:
            try:expected={"exit":code,"stdout":stdout.decode("utf-8"),"stderr":stderr.decode("utf-8")}
            except UnicodeDecodeError:why="not_utf8_text"
            else:
                if any(len(expected[k])>MAX_OUTPUT for k in ("stdout","stderr")):why="output_limit"
        if why:left.append({"id":case["id"],"reason":why})
        else:cases.append({**case,"expected":expected})
    oracle={"request_id":r["request_id"],"packet_id":r["packet_id"],"target_sha256":r["target_sha256"],"observations_sha256":digest_object(o),"environment":env,"newlines":newlines,"repeats":r["repeats"],"excluded":left}
    return cases,oracle

def import_result(request_path,observations_path,out,*,authorized,newlines="exact",harness=None):
    if not authorized:raise ValueError("Explicit authorization required")
    out=Path(out)
    if out.exists() or out.is_symlink():raise ValueError("Use a fresh output file")
    cases,oracle=load_result(request_path,observations_path,newlines=newlines)
    if not cases:return {"status":"no_usable_cases","excluded":oracle["excluded"],"scope":"No case gave the same text result in every run, so nothing was written."}
    spec={"schema_version":1,"cases":cases,"oracle":oracle}
    if harness is not None:
        harness=Path(harness)
        if harness.is_symlink() or not harness.is_file() or harness.stat().st_size>100000:raise ValueError("Expected a regular harness file up to 100 kB")
        spec["harness"]={"path":harness.name,"content":harness.read_text(encoding="utf-8")}
    write_new(out,spec)
    try:load_cases(out)
    except ValueError:out.unlink();raise
    return {"status":"imported" if not oracle["excluded"] else "imported_partial","cases":len(cases),"excluded":oracle["excluded"],"oracle":oracle,"cases_sha256":digest_object(spec),
            "scope":"Results reported by the person who ran the program. The hashes tie them to one request and one program file, but nothing here proves who ran it, where, or that the VM was isolated."}

def verdict(spec,rows,agents):
    """How each proposal did against imported results. Only cases that ran cleanly count as met or missed."""
    out={}
    for name in agents:
        met=[];missed=[];unclear=[]
        for r in rows:
            v=r["observations"][name].get("meets_expected");(unclear if v is None else met if v else missed).append(r["id"])
        out[name]={"met":len(met),"missed":missed,"inconclusive":unclear}
    full=[n for n,v in out.items() if rows and not v["missed"] and not v["inconclusive"]]
    status="not_run" if not rows else "all_meet" if len(full)==len(out) else "some_meet" if full else "none_meet" if all(v["missed"] for v in out.values()) else "inconclusive"
    return {**{k:spec["oracle"][k] for k in ("request_id","target_sha256","observations_sha256","environment","newlines","excluded")},"status":status,"agents":out,
            "scope":"Imported, unauthenticated results on the listed inputs. Meeting them is evidence for those inputs only, not proof of equivalence."}
