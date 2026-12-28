"""Run two reviewed C/C++ proposals on the same bounded inputs, each case in a fresh locked-down container.

This is the only module that runs proposal code. It never runs the analyzed binary, never falls back to the
host and needs a separate opt-in. A container shares the host kernel, so use it inside a disposable VM.
"""
import re
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from .evidence import is_link,digest_bytes,digest_object,load_object
from .proposals import VALID_SUFFIXES
from .session import write_new
from .validation import check_image,pin_image,proposal,seal,translation_units,write_sources

MAX_CASES=50
MAX_OUTPUT=65536
MAX_BINARY=64*1024*1024
_LIMITS=["--pull=never","--network=none","--ipc=none","--read-only","--cap-drop=ALL","--security-opt=no-new-privileges","--pids-limit=64","--memory=256m","--memory-swap=256m","--cpus=1",
         "--ulimit","core=0","--ulimit","nofile=256:256","--log-driver=none","--user=65534:65534","--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777"]
# The linked file leaves the compiler container through stdout, so no host folder is ever writable from inside.
_COMPILE='"$@" -o /tmp/candidate 1>&2 && cat /tmp/candidate'

def compile_command(image,folder,compiler,sources,name):
    return ["docker","run","--rm","--name",name,*_LIMITS,"--mount",f"type=bind,source={folder},target=/work,readonly","--workdir","/work","--entrypoint","sh",image,"-c",_COMPILE,"rf",
            compiler,"-std=c11" if compiler=="gcc" else "-std=c++17","-O1","-fmax-errors=10","-fdiagnostics-color=never",*["/work/"+s for s in sources]]

def run_command(image,binary,args,name):
    return ["docker","run","--rm","-i","--name",name,*_LIMITS,"--mount",f"type=bind,source={binary},target=/rf/candidate,readonly","--workdir","/tmp","--entrypoint","/rf/candidate",image,*args]

def load_cases(path):
    d=load_object(Path(path),4*1024*1024);rows=d.get("cases")
    if d.get("schema_version")!=1 or not set(d)<={"schema_version","cases","harness","oracle"} or not isinstance(rows,list) or not 1<=len(rows)<=MAX_CASES:raise ValueError(f"Expected 1–{MAX_CASES} cases")
    seen=set()
    for c in rows:
        if not isinstance(c,dict) or not {"id"}<=set(c)<={"id","args","stdin","expected"} or not isinstance(c["id"],str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",c["id"]) or c["id"] in seen:raise ValueError("Invalid or duplicate case")
        seen.add(c["id"]);args=c.get("args",[]);text=c.get("stdin","");e=c.get("expected")
        if not isinstance(args,list) or len(args)>20 or any(not isinstance(a,str) or len(a)>256 or "\0" in a for a in args) or not isinstance(text,str) or len(text)>65536:raise ValueError("Invalid case input")
        if "expected" in c and (not isinstance(e,dict) or set(e)!={"exit","stdout","stderr"} or type(e["exit"]) is not int or any(not isinstance(e[k],str) or len(e[k])>MAX_OUTPUT for k in ("stdout","stderr"))):raise ValueError("Invalid expected result")
    o=d.get("oracle")
    if "oracle" in d:
        keys={"request_id","packet_id","target_sha256","observations_sha256","environment","newlines","repeats","excluded"}
        if not isinstance(o,dict) or set(o)!=keys or any(not isinstance(o[k],str) or not re.fullmatch(r"[0-9a-f]{64}",o[k]) for k in ("request_id","packet_id","target_sha256","observations_sha256")) or not isinstance(o["environment"],dict) or o["newlines"] not in ("exact","lf") or not isinstance(o["excluded"],list) or any("expected" not in c for c in rows):raise ValueError("Invalid imported oracle data")
    h=d.get("harness")
    if "harness" in d and (not isinstance(h,dict) or set(h)!={"path","content"} or not isinstance(h["path"],str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}\.(?:c|cpp)",h["path"]) or Path(h["path"]).suffix not in VALID_SUFFIXES or not isinstance(h["content"],str) or not 0<len(h["content"])<=100000):raise ValueError("Invalid harness")
    # Reject unpaired Unicode surrogates before any Docker call.
    try:
        for c in rows:
            for value in [*c.get("args",[]),c.get("stdin",""),*([c["expected"][k] for k in ("stdout","stderr")] if "expected" in c else [])]:
                value.encode("utf-8")
        if h is not None:h["content"].encode("utf-8")
    except UnicodeError:raise ValueError("Invalid UTF-8 case text") from None
    return d

def _remove(name):
    try:subprocess.run(["docker","rm","-f",name],capture_output=True,timeout=20)
    except (subprocess.SubprocessError,OSError):pass

def execute(command,name,stdin,timeout,cap):
    """(state, exit, stdout, stderr). Output past the cap stops the container instead of filling memory."""
    buffers=[bytearray(),bytearray()];over=threading.Event()
    def read(pipe,into):
        while True:
            part=pipe.read1(65536)
            if not part:return
            into.extend(part[:cap+1-len(into)])
            if len(into)>cap:over.set();return
    with tempfile.TemporaryFile() as feed:
        feed.write(stdin);feed.seek(0)
        try:p=subprocess.Popen(command,stdin=feed,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        except OSError:return "runner_error",None,b"",b""
        threads=[threading.Thread(target=read,args=x,daemon=True) for x in ((p.stdout,buffers[0]),(p.stderr,buffers[1]))]
        for t in threads:t.start()
        end=time.monotonic()+timeout;state="ok"
        try:
            while p.poll() is None:
                if over.is_set():state="output_limit";break
                if time.monotonic()>end:state="timeout";break
                time.sleep(0.01)
            if state!="ok":
                p.kill();_remove(name)
            code=p.wait()
            for t in threads:t.join(5)
            if over.is_set() and state=="ok":state="output_limit"
        except BaseException:
            if p.poll() is None:p.kill()
            _remove(name);p.wait()
            raise
        finally:
            p.stdout.close();p.stderr.close()
    if state=="ok" and (code<0 or code in (125,126,127,137)):state="runner_error"
    return state,code if state=="ok" else None,bytes(buffers[0][:cap]),bytes(buffers[1][:cap])

def _environment():
    try:p=subprocess.run(["docker","info","--format","{{.ServerVersion}}\n{{json .SecurityOptions}}\n{{.OSType}}"],capture_output=True,text=True,timeout=20,check=True)
    except (subprocess.SubprocessError,OSError):raise ValueError("Docker service unavailable; no host fallback") from None
    rows=p.stdout.splitlines()
    if len(rows)<3 or "seccomp" not in rows[1] or rows[2]!="linux":raise ValueError("Docker needs a Linux engine with seccomp")
    return {"docker":rows[0][:64],"security_options":rows[1][:512]}

def _text(raw):return raw[:4096].decode("utf-8",errors="replace")

def compare(root,first,second,cases_path,image,out,*,authorized,allow_execution,repeats=2,timeout=10):
    if not authorized:raise ValueError("Explicit authorization required")
    if not allow_execution:raise ValueError("Running proposal code needs --allow-execution, inside a disposable VM")
    if first==second:raise ValueError("Choose two different agents")
    if type(repeats) is not int or not 2<=repeats<=5 or type(timeout) is not int or not 1<=timeout<=60:raise ValueError("Use 2–5 repeats and 1–60 seconds")
    spec=load_cases(cases_path);check_image(image);out=Path(out)
    if out.exists() or is_link(out):raise ValueError("Use a fresh report path")
    agents={}
    for name in (first,second):
        data,binding=proposal(root,name);files=[*data["files"],*([spec["harness"]] if "harness" in spec else [])]
        if "oracle" in spec and spec["oracle"]["packet_id"]!=binding["packet_id"]:raise ValueError("The imported results belong to a different evidence packet")
        agents[name]={"files":files,"binding":binding,"units":translation_units(files)}
    pin=pin_image(image);environment=_environment();results={};builds={}
    with tempfile.TemporaryDirectory(prefix="rf-behavior-") as td:
        for name,a in agents.items():
            work=Path(td)/name/"src";work.mkdir(parents=True);(Path(td)/name).chmod(0o755);Path(td).chmod(0o755);write_sources(work,a["files"])
            box="rf-compile-"+uuid.uuid4().hex;state,code,binary,log=execute(compile_command(pin,work,*a["units"],box),box,b"",60,MAX_BINARY)
            linked=state=="ok" and code==0 and binary[:4]==b"\x7fELF"
            builds[name]={**a["binding"],"status":"linked" if linked else "build_failed" if state=="ok" else state,"binary_sha256":digest_bytes(binary) if linked else None,"diagnostics":_text(log)}
            if linked:
                target=Path(td)/name/"candidate";target.write_bytes(binary);target.chmod(0o555);a["binary"]=target
        ready=all("binary" in a for a in agents.values())
        for case in spec["cases"] if ready else ():
            for name,a in agents.items():
                seen=[]
                for _ in range(repeats):
                    if seen and seen[-1][0]!="ok":break
                    box="rf-run-"+uuid.uuid4().hex;seen.append(execute(run_command(pin,a["binary"],case.get("args",[]),box),box,case.get("stdin","").encode("utf-8"),timeout,MAX_OUTPUT))
                results.setdefault(case["id"],{})[name]=seen
    rows=[]
    for case in spec["cases"] if ready else ():
        seen=results[case["id"]];row={"id":case["id"],"input_sha256":digest_object({"args":case.get("args",[]),"stdin":case.get("stdin","")}),"observations":{}}
        for name,runs in seen.items():
            state,code,o,e=runs[0];stable=all(r==runs[0] for r in runs)
            row["observations"][name]={"state":state if stable or state!="ok" else "unstable","exit":code,"stdout":_text(o),"stderr":_text(e),"stdout_sha256":digest_bytes(o),"stderr_sha256":digest_bytes(e)}
            if "expected" in case and state=="ok" and stable:
                x=case["expected"];row["observations"][name]["meets_expected"]=(code,o,e)==(x["exit"],x["stdout"].encode("utf-8"),x["stderr"].encode("utf-8"))
        states={v["state"] for v in row["observations"].values()};a,b=(seen[n][0] for n in (first,second))
        row["status"]=("match" if a==b else "difference") if states=={"ok"} else "unstable" if "unstable" in states else "inconclusive"
        rows.append(row)
    count={s:sum(r["status"]==s for r in rows) for s in ("match","difference","unstable","inconclusive")}
    status="build_failed" if not ready else "observed_difference" if count["difference"] else "observed_match" if count["match"]==len(rows) else "inconclusive"
    extra={}
    if "oracle" in spec:
        from .oracle import verdict
        extra={"oracle":verdict(spec,rows,[first,second])}
    report=seal({"schema_version":1,"kind":"behavior_comparison",**extra,"status":status,"agents":[first,second],"builds":builds,"cases_sha256":digest_object(spec),"harness":"harness" in spec,"image_id":pin,"environment":environment,
                 "repeats":repeats,"timeout_seconds":timeout,"counts":count,"cases":rows,
                 "scope":"Exit code, stdout and stderr on the listed inputs only. A match is not proof of equivalence and says nothing about the analyzed program unless the expected results came from it. Text is cut at 4096 characters; hashes cover up to 65536 bytes. A container is not a VM."})
    write_new(out,report);return report
