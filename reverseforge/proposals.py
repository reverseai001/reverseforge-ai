"""Validate proposal schema and references without executing or asserting correctness."""
import re
from pathlib import Path,PurePosixPath
from .evidence import load_packet,load_object,digest_object

VALID_SUFFIXES={".c",".h",".cpp",".hpp",".rs",".cs",".java",".kt",".py",".txt",".md"}

def validate(packet_path:Path,proposal_path:Path)->dict:
    packet=load_packet(packet_path)
    proposal=load_object(proposal_path,2*1024*1024)
    issues=[]
    known={r["evidence_id"] for r in [*packet["selected_functions"],*packet.get("layouts",[]),*packet.get("android",[])]}
    guesses={r["evidence_id"] for r in [*packet.get("layouts",[]),*packet.get("android",[])] if r.get("classification")=="inferred"}
    if proposal.get("schema_version")!=1:issues.append("Unsupported proposal schema")
    if proposal.get("packet_id")!=packet["packet_id"]:issues.append("Wrong evidence packet ID")
    agent=proposal.get("agent")
    if not isinstance(agent,str) or not agent.strip() or len(agent)>100:issues.append("Invalid agent label")
    files=proposal.get("files");claims=proposal.get("claims")
    paths=set();claim_ids=set();used=set();classes={"observed":0,"inferred":0,"unknown":0}
    if not isinstance(files,list) or not 1<=len(files)<=30:
        issues.append("A reconstruction proposal requires 1–30 source files");files=[]
    for i,row in enumerate(files):
        if not isinstance(row,dict):
            issues.append(f"File {i}: invalid object");continue
        path=row.get("path");content=row.get("content")
        if not isinstance(path,str) or not re.fullmatch(r"[A-Za-z0-9_./-]{1,160}",path):
            issues.append(f"File {i}: unsafe path");continue
        p=PurePosixPath(path)
        if p.is_absolute() or ".." in p.parts or "." in p.parts or path!=p.as_posix() or p.suffix not in VALID_SUFFIXES or path in paths:
            issues.append(f"File {i}: unsafe, duplicate or unsupported path")
        paths.add(path)
        if not isinstance(content,str) or not content.strip() or len(content)>100000:
            issues.append(f"File {i}: invalid or oversized content")
    if not isinstance(claims,list) or not 1<=len(claims)<=200:
        issues.append("A proposal requires 1–200 evidence claims");claims=[]
    for i,row in enumerate(claims):
        if not isinstance(row,dict):issues.append(f"Claim {i}: invalid object");continue
        cid=row.get("id");kind=row.get("classification");statement=row.get("statement");refs=row.get("evidence_ids")
        if not isinstance(cid,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",cid) or cid in claim_ids:
            issues.append(f"Claim {i}: missing or duplicate ID")
        else:claim_ids.add(cid)
        if not isinstance(kind,str) or kind not in classes:issues.append(f"Claim {i}: invalid classification")
        else:classes[kind]+=1
        if not isinstance(statement,str) or not statement.strip() or len(statement)>4000:issues.append(f"Claim {i}: invalid statement")
        if not isinstance(refs,list) or len(refs)>100 or any(not isinstance(x,str) or x not in known for x in refs):
            issues.append(f"Claim {i}: unknown or malformed evidence IDs")
        elif kind in ("observed","inferred") and not refs:issues.append(f"Claim {i}: evidence IDs required")
        elif kind=="observed" and all(x in guesses for x in refs):issues.append(f"Claim {i}: inferred evidence cannot support an observed claim")
        else:used.update(refs)
    return {"schema_version":1,"packet_id":packet["packet_id"],"proposal_sha256":digest_object(proposal),
            "agent":agent if isinstance(agent,str) else None,"status":"ready_for_human_review" if not issues else "invalid",
            "issues":issues,"source_files":len(files),"claim_counts":classes,
            "evidence_referenced":len(used),"evidence_available":len(known),
            "limitations":"Schema and reference checks only. No verification of semantics, safety, correctness, compilation or equivalence."}
