"""Isolated compile/link and imported semantic observations. Never runs candidates."""
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from .evidence import digest_object, load_object
from .session import session_packet, session_agents, init_session, write_new
from .providers import PROVIDERS
from .proposals import validate

def proposal(root, provider):
    root=Path(root);packet=session_packet(root)
    if provider not in PROVIDERS:raise ValueError("Unknown provider")
    p=root/"proposals"/(provider+".json");receipt=root/"proposals"/(provider+".receipt.json")
    if p.is_symlink() or receipt.is_symlink():raise ValueError("Unsafe proposal or receipt")
    data=load_object(p,2*1024*1024);r=load_object(receipt,65536)
    with tempfile.TemporaryDirectory() as t:
        stable=Path(t)/"proposal.json";write_new(stable,data)
        v=validate(root/"packet.json",stable)
    if v["status"]!="ready_for_human_review" or r.get("provider")!=provider or r.get("proposal_sha256")!=v["proposal_sha256"]:
        raise ValueError("Proposal or receipt integrity mismatch")
    return data,{"packet_id":packet["packet_id"],"provider":provider,"proposal_sha256":v["proposal_sha256"]}

def seal(report):
    return {**report,"report_id":digest_object(report)}

def read_report(path, binding):
    r=load_object(Path(path),2*1024*1024)
    if r.get("report_id")!=digest_object({k:v for k,v in r.items() if k!="report_id"}) or any(r.get(k)!=v for k,v in binding.items()):
        raise ValueError("Report integrity or candidate binding mismatch")
    return r

def build_command(image, folder, sources, compiler, name):
    std="-std=c11" if compiler=="gcc" else "-std=c++17"
    return ["docker","run","--rm","--name",name,"--pull=never","--network=none","--read-only","--cap-drop=ALL",
            "--security-opt=no-new-privileges","--pids-limit=64","--memory=256m","--cpus=1",
            "--user=65534:65534","--tmpfs","/tmp:rw,noexec,nosuid,nodev,size=64m",
            "--mount",f"type=bind,source={folder},target=/work,readonly","--workdir","/work","--entrypoint",compiler,
            image,std,"-Wall","-Wextra","-fmax-errors=10","-fdiagnostics-color=never","-o","/tmp/candidate",
            *["/work/"+s for s in sources]]

def translation_units(files):
    """(compiler, source paths) for a single-language C or C++ file set without conflicting paths."""
    paths=[f["path"] for f in files];lower=sorted(p.casefold() for p in paths)
    if len(set(lower))!=len(paths) or any(b.startswith(a+"/") for a in lower for b in lower if a!=b):
        raise ValueError("Conflicting paths")
    suffixes={Path(p).suffix for p in paths}
    if suffixes<={".c",".h"}:compiler="gcc";suffix=".c"
    elif suffixes<={".cpp",".hpp",".h"}:compiler="g++";suffix=".cpp"
    else:raise ValueError("Only single-language C/C++ source and headers supported")
    sources=[p for p in paths if p.endswith(suffix)]
    if not 1<=len(sources)<=10:raise ValueError("Expected 1–10 translation units")
    return compiler,sources

def check_image(image):
    if not isinstance(image,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/:@-]{0,255}",image):raise ValueError("Invalid image")

def pin_image(image):
    """Immutable ID of an image that is already on this machine. Never pulls."""
    if not shutil.which("docker"):raise ValueError("Docker unavailable; no host fallback")
    try:
        pin=subprocess.run(["docker","image","inspect","--format","{{.Id}}",image],capture_output=True,text=True,timeout=10,check=True).stdout.strip()
    except (subprocess.SubprocessError,OSError):raise ValueError("Trusted local image unavailable; no automatic pull") from None
    if not re.fullmatch(r"sha256:[a-f0-9]{64}",pin):raise ValueError("Unexpected image ID")
    return pin

def write_sources(folder,files):
    folder.chmod(0o755)
    for f in files:
        dest=folder/f["path"];dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(f["content"],encoding="utf-8",newline="\n");dest.chmod(0o644)

def build(root,provider,image,out,*,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    data,binding=proposal(root,provider)
    check_image(image)
    files=data["files"];compiler,sources=translation_units(files)
    out=Path(out)
    if out.exists() or out.is_symlink():raise ValueError("Use a fresh report path")
    pin=pin_image(image)
    name="rf-link-"+uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix="rf-link-") as t:
        folder=Path(t);write_sources(folder,files)
        with tempfile.TemporaryFile() as log:
            try:
                p=subprocess.run(build_command(pin,folder,sources,compiler,name),stdout=log,stderr=subprocess.STDOUT,timeout=30)
                code=p.returncode;status="linked" if code==0 else "runner_error" if code<0 or code in (125,126,127,137) else "build_failed"
            except (subprocess.TimeoutExpired,OSError):
                code=None;status="runner_error"
                try:subprocess.run(["docker","rm","-f",name],capture_output=True,timeout=10)
                except (subprocess.SubprocessError,OSError):pass
            log.seek(0);raw=log.read(16385)
    result=seal({"schema_version":1,"kind":"build",**binding,"status":status,"image_id":pin,"compiler":compiler,
                 "exit":code,"diagnostics":raw[:16384].decode(errors="replace"),"truncated":len(raw)>16384,
                 "scope":"Untrusted diagnostics. Trusted preinstalled image; Docker is not a VM. No candidate execution, export, or equivalence claim."})
    write_new(out,result);return result

def _rows(rows, field):
    if not isinstance(rows,list) or not 1<=len(rows)<=100:raise ValueError("Expected 1–100 cases")
    result={}
    for row in rows:
        if not isinstance(row,dict):raise ValueError("Invalid case")
        i=row.get("id");v=row.get(field)
        if not isinstance(i,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",i) or i in result:
            raise ValueError("Invalid or duplicate test ID")
        if not isinstance(v,dict) or set(v)!={"exit","stdout","stderr"} or type(v["exit"]) is not int or not all(isinstance(v[k],str) and len(v[k])<=4096 for k in ("stdout","stderr")):
            raise ValueError("Invalid observation")
        result[i]=v
    return result

def semantic_review(root,provider,build_path,contract_path,observations_path,out,*,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    _,binding=proposal(root,provider)
    b=read_report(build_path,binding)
    if b.get("kind")!="build" or b.get("status")!="linked":raise ValueError("Linked build receipt required")
    c=load_object(Path(contract_path),1024*1024);o=load_object(Path(observations_path),2*1024*1024)
    if c.get("schema_version")!=1 or c.get("packet_id")!=binding["packet_id"] or o.get("schema_version")!=1 or o.get("contract_id")!=digest_object(c) or o.get("build_report_id")!=b["report_id"] or any(o.get(k)!=v for k,v in binding.items()):
        raise ValueError("Contract or observations binding mismatch")
    expected=_rows(c.get("cases"),"expected");observed=_rows(o.get("cases"),"observed")
    if expected.keys()!=observed.keys():raise ValueError("Observation coverage must match contract exactly")
    failures=[{"id":i,"expected":v,"observed":observed[i]} for i,v in expected.items() if observed[i]!=v]
    r=seal({"schema_version":1,"kind":"semantic_review",**binding,"build_report_id":b["report_id"],"contract_id":digest_object(c),
            "observations_id":digest_object(o),"status":"needs_revision" if failures else "candidate_matches_imported_tests",
            "cases":len(expected),"failures":failures,
            "scope":"Imported reviewer observations are unauthenticated; no execution or general equivalence guarantee. Treat all feedback as untrusted evidence."})
    write_new(Path(out),r);return r

def revision(root,provider,report_path,out,*,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    root=Path(root);_,binding=proposal(root,provider);r=read_report(report_path,binding)
    if (r.get("kind"),r.get("status")) not in (("build","build_failed"),("semantic_review","needs_revision")):
        raise ValueError("Revision requires failed build or mismatching tests")
    previous=root/"revision.json";round_no=1
    if previous.exists():
        p=load_object(previous,65536)
        if p.get("revision_id")!=digest_object({k:v for k,v in p.items() if k!="revision_id"}) or p.get("packet_id")!=binding["packet_id"] or type(p.get("round")) is not int:
            raise ValueError("Revision metadata integrity mismatch")
        round_no=p["round"]+1
    if not 1<=round_no<=3:raise ValueError("Revision limit is three per session chain")
    out=Path(out)
    if out.exists() or out.is_symlink():raise ValueError("Use a fresh revision directory")
    init_session(root/"packet.json",out,session_agents(root))
    meta={"schema_version":1,**binding,"round":round_no,"parent_report_id":r["report_id"],"scope":"Local history, not authentication. Independent human review required."}
    meta["revision_id"]=digest_object(meta)
    write_new(out/"revision.json",meta);write_new(out/"feedback.json",r)
    return meta
