"""Opt-in syntax check of C/C++ proposals inside a trusted local Docker image.

No executable is produced or run. No internet, host credentials or Docker
socket are mounted. Docker is an additional isolation layer, not a VM.
"""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid
from .session import session_packet
from .providers import PROVIDERS
from .proposals import validate
from .evidence import is_link,load_object

def docker_command(image:str,folder:Path,source:str,name:str,flags=())->list[str]:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/:@-]{0,255}",image):
        raise ValueError("Invalid image reference")
    compiler="gcc" if source.endswith(".c") else "g++"
    std="-std=c11" if compiler=="gcc" else "-std=c++17"
    return ["docker","run","--rm","--name",name,"--pull=never","--network=none","--read-only","--cap-drop=ALL",
            "--security-opt=no-new-privileges","--pids-limit=64","--memory=256m","--cpus=1",
            "--user=65534:65534","--tmpfs","/tmp:rw,noexec,nosuid,size=64m",
            "--mount",f"type=bind,source={folder},target=/work,readonly","--workdir","/work",
            image,compiler,std,"-fsyntax-only","-Wall",*flags,"/work/"+source]

def syntax_check(root:Path,provider:str,image:str,*,authorized:bool,layout_header:str|None=None,include_inferred:bool=False)->dict:
    if not authorized:raise ValueError("Explicit authorization required")
    root=Path(root);packet=session_packet(root)
    if provider not in PROVIDERS:raise ValueError("Unknown provider")
    p=root/"proposals"/(provider+".json")
    if is_link(p):raise ValueError("Unsafe proposal")
    review=validate(root/"packet.json",p)
    if review["status"]!="ready_for_human_review":raise ValueError("Invalid proposal")
    if not shutil.which("docker"):raise ValueError("Docker not installed; no unsafe host fallback")
    data=load_object(p,2*1024*1024)
    sources=[f["path"] for f in data["files"] if Path(f["path"]).suffix in (".c",".cpp")]
    if not sources:raise ValueError("No C/C++ translation units")
    contract=None
    if layout_header is not None:
        from .layout_evidence import assertions
        if layout_header not in {f["path"] for f in data["files"]}:raise ValueError("Layout header is not part of the proposal")
        language="c" if all(s.endswith(".c") for s in sources) else "cpp"
        contract=assertions(packet,layout_header,language,include_inferred=include_inferred)
        check="rf_layout_check."+language
        if check in {f["path"] for f in data["files"]}:raise ValueError("Reserved check file name")
        data={**data,"files":[*data["files"],{"path":check,"content":contract["source"]}]};sources=[*sources,check]
    matches=[]
    with tempfile.TemporaryDirectory(prefix="reverseforge-syntax-") as td:
        folder=Path(td);folder.chmod(0o755)
        for f in data["files"]:
            dst=folder/f["path"];dst.parent.mkdir(parents=True,exist_ok=True)
            dst.write_text(f["content"],encoding="utf-8",newline="\n");dst.chmod(0o644)
        for source in sources:
            name="rf-syntax-"+uuid.uuid4().hex
            try:
                p=subprocess.run(docker_command(image,folder,source,name,contract["compiler_flags"] if contract and source==check else ()),capture_output=True,timeout=30)
                matches.append({"source":source,"exit":p.returncode,"diagnostics":p.stderr[:16384].decode(errors="replace"),
                                "truncated":len(p.stderr)>16384})
            except subprocess.TimeoutExpired:
                # Terminate only this uniquely named container; no host fallback.
                try:subprocess.run(["docker","rm","-f",name],capture_output=True,timeout=10)
                except (OSError,subprocess.TimeoutExpired):pass
                matches.append({"source":source,"error":"timeout"})
    return {"status":"syntax_passed" if all(x.get("exit")==0 for x in matches) else "syntax_failed",
            "checks":matches,**({"layout_contract":{k:v for k,v in contract.items() if k!="source"}} if contract else {}),"limitations":"Syntax checks only. No linking, execution, or equivalence. Use a trusted preinstalled image."}
