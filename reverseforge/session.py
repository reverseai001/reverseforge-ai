"""Model-independent candidate collection and comparison, with optional API adapters."""
from pathlib import Path
import json
from itertools import combinations
from .source_compare import compare_sources
from .evidence import load_packet,load_object,digest_object
from .proposals import validate
from .providers import PROVIDERS,generate

DEFAULT_AGENTS=("gpt","claude")

def write_new(p:Path, obj:dict):
    with p.open("x",encoding="utf-8",newline="\n") as f:f.write(json.dumps(obj,indent=2,ensure_ascii=False)+"\n")

def _agents(values):
    if not isinstance(values,(list,tuple)) or not values or len(set(values))!=len(values) or any(v not in PROVIDERS for v in values):
        raise ValueError("Choose distinct known agents")
    return [p for p in PROVIDERS if p in values]

def init_session(packet_path:Path,root:Path,agents=DEFAULT_AGENTS)->dict:
    agents=_agents(agents)
    packet=load_packet(packet_path)
    root=Path(root).resolve()
    root.mkdir(parents=True,exist_ok=True)
    if any(root.iterdir()):raise ValueError("Session directory must be empty")
    write_new(root/"packet.json",packet)
    manifest={"schema_version":1,"packet_id":packet["packet_id"],"jobs":agents}
    write_new(root/"session.json",manifest)
    (root/"proposals").mkdir()
    return manifest

def session_agents(root:Path)->list:
    """Agents taking part. Sessions made before v1.9 list all three providers."""
    return _agents(load_object(Path(root)/"session.json",65536).get("jobs"))

def session_packet(root:Path)->dict:
    root=Path(root)
    if root.is_symlink() or (root/"proposals").is_symlink():raise ValueError("Unsafe session path")
    manifest=load_object(root/"session.json",65536)
    packet=load_packet(root/"packet.json")
    if manifest.get("schema_version")!=1 or manifest.get("packet_id")!=packet["packet_id"] or manifest.get("jobs")!=_agents(manifest.get("jobs")):
        raise ValueError("Session metadata does not match packet")
    return packet

def import_proposal(root:Path,provider:str,source:Path,*,origin:str="manual",model:str|None=None)->dict:
    if provider not in PROVIDERS:raise ValueError("Unknown provider slot")
    if origin not in ("manual","api"):raise ValueError("Unknown proposal origin")
    root=Path(root);session_packet(root)
    if provider not in session_agents(root):raise ValueError("Agent is not part of this session")
    target=root/"proposals"/(provider+".json")
    receipt=root/"proposals"/(provider+".receipt.json")
    if target.exists() or target.is_symlink() or receipt.exists() or receipt.is_symlink():raise ValueError("Proposal already exists; use a fresh session for another round")
    data=load_object(source,2*1024*1024)
    # Validate a stable canonical copy before importing, not a mutable external file.
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td)/"proposal.json";write_new(tmp,data)
        report=validate(root/"packet.json",tmp)
    if report["status"]!="ready_for_human_review":
        return report
    write_new(target,data)
    write_new(receipt,{"provider":provider,"origin":origin,"model":model,"proposal_sha256":report["proposal_sha256"]})
    return report

def run_provider(root:Path,provider:str,model:str,max_tokens:int,*,allow_network:bool,authorized:bool)->dict:
    root=Path(root);packet=session_packet(root)
    if provider not in PROVIDERS:raise ValueError("Unknown provider")
    if provider not in session_agents(root):raise ValueError("Agent is not part of this session")
    if (root/"proposals"/(provider+".json")).exists():raise ValueError("Provider already has a proposal; no repeat API call")
    candidate=generate(provider,model,packet,max_tokens,allow_network=allow_network,authorized=authorized)
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/"response.json";write_new(p,candidate)
        return import_proposal(root,provider,p,origin="api",model=model)

def compare(root:Path)->dict:
    root=Path(root);packet=session_packet(root);agents=[];files={};texts={}
    for provider in session_agents(root):
        path=root/"proposals"/(provider+".json")
        if not path.exists():
            agents.append({"provider":provider,"status":"pending"});continue
        if path.is_symlink():raise ValueError("Unsafe proposal path")
        report=validate(root/"packet.json",path)
        receipt_path=root/"proposals"/(provider+".receipt.json")
        receipt=load_object(receipt_path,65536) if receipt_path.is_file() and not receipt_path.is_symlink() else {}
        receipt_valid=receipt.get("proposal_sha256")==report["proposal_sha256"] and receipt.get("provider")==provider
        row={"provider":provider,"status":report["status"],"validation":report,
             "receipt":receipt if receipt_valid else None}
        agents.append(row)
        if report["status"]!="ready_for_human_review":continue
        data=load_object(path,2*1024*1024)
        for f in data["files"]:
            files.setdefault(f["path"],{})[provider]=digest_object(f["content"]);texts.setdefault(f["path"],{})[provider]=f["content"]
    comparisons=[]
    for path,versions in sorted(files.items()):
        status="single_candidate" if len(versions)==1 else "identical_text" if len(set(versions.values()))==1 else "different_text"
        comparisons.append({"path":path,"status":status,"candidate_hashes":versions,"pairs":[{"agents":[a,b],**compare_sources(path,texts[path][a],texts[path][b])} for a,b in combinations(sorted(versions),2)]})
    return {"schema_version":1,"packet_id":packet["packet_id"],"agents":agents,"source_comparisons":comparisons,
            "limitations":"Token and renaming comparison describes source form only. Text identity/differences and evidence coverage are not proof of semantics. No model is ranked by correctness."}
