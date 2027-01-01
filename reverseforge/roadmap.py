"""Shared engine roadmap: one validated JSON file, a generated page and short start prompts."""
import re
from pathlib import Path
from .evidence import load_object

AREAS=("reverse","mods","mobile","cloud","studio","collaboration")
STATES=("todo","in_progress","review","done","blocked")
_KEYS={"id","title","area","priority","depends","status","owner","target","note"}
# How far a technical capability really is, apart from the status of the work. A tool in a catalog, a studied document or a version number is not an integration.
PROOF={"validated":"Implemented and validated","partial":"Implemented in part","interface_only":"Only in the interface","researched":"Only researched","pending":"Pending","blocked":"Blocked"}
# What was really seen, each by itself: one kind of evidence never stands for another. real: an engine or a game showed the result.
EVIDENCE={"researched":"researched","implemented":"written","own_files":"own test files","public_files":"public files of others","independent_tool":"a tool of others agrees","real_part":"a part in a real engine or game","real":"a real engine or game"}

def _line(v,limit,empty=False):
    if not isinstance(v,str) or len(v)>limit or any(ord(c)<32 for c in v) or not (empty or v.strip()):raise ValueError("Invalid roadmap text")
    return v

def load(path):
    doc=load_object(Path(path),1024*1024)
    if doc.get("schema_version")!=1 or not isinstance(doc.get("roles"),dict) or not doc["roles"] or not isinstance(doc.get("tasks"),list) or len(doc["tasks"])>500:raise ValueError("Unsupported roadmap")
    _line(doc.get("project"),100)
    for k,v in doc["roles"].items():
        if not re.fullmatch(r"[a-z]{2,16}",k):raise ValueError("Invalid role")
        _line(v,300)
    tasks={}
    for t in doc["tasks"]:
        if not isinstance(t,dict) or set(t)-{"proof","accept","evidence"}!=_KEYS or not isinstance(t["id"],str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}",t["id"]) or t["id"] in tasks:raise ValueError("Invalid or duplicate roadmap task")
        _line(t["title"],160);_line(t["target"],16);_line(t["note"],500,empty=True);_line(t.get("accept","-"),400)  # accept: what has to be seen before the task counts as done
        if t["area"] not in AREAS or t["status"] not in STATES or type(t["priority"]) is not int or not 1<=t["priority"]<=5:raise ValueError("Invalid roadmap area, status or priority: "+t["id"])
        if "proof" in t and (t["proof"] not in PROOF or t["status"] in ("done","blocked") and t["proof"]!={"done":"validated","blocked":"blocked"}[t["status"]]):raise ValueError("Invalid roadmap proof: "+t["id"])
        if t["owner"] is not None and t["owner"] not in doc["roles"]:raise ValueError("Unknown roadmap owner: "+t["id"])
        if "evidence" in t and (not isinstance(t["evidence"],list) or not t["evidence"] or t["evidence"]!=[k for k in EVIDENCE if k in t["evidence"]] or t["evidence"]!=["researched"] and "implemented" not in t["evidence"]):raise ValueError("Invalid roadmap evidence: "+t["id"])
        if t["status"] in ("in_progress","review") and t["owner"] is None:raise ValueError("Active roadmap task needs an owner: "+t["id"])
        if not isinstance(t["depends"],list) or any(not isinstance(d,str) for d in t["depends"]) or len(set(t["depends"]))!=len(t["depends"]):raise ValueError("Invalid roadmap dependencies: "+t["id"])
        if t["status"]=="blocked" and not t["note"].strip():raise ValueError("Blocked roadmap task needs a reason: "+t["id"])
        tasks[t["id"]]=t
    left={k:set(t["depends"]) for k,t in tasks.items()}
    if any(d not in tasks for v in left.values() for d in v):raise ValueError("Unknown roadmap dependency")
    while left:
        ready=[k for k,v in left.items() if not v]
        if not ready:raise ValueError("Roadmap dependency cycle")
        for k in ready:del left[k]
        for v in left.values():v.difference_update(ready)
    for t in tasks.values():
        if t["status"]=="done" and any(tasks[d]["status"]!="done" for d in t["depends"]):raise ValueError("Done roadmap task has open dependencies: "+t["id"])
    return doc

def status(path,agent=None):
    doc=load(path);tasks={t["id"]:t for t in doc["tasks"]}
    if agent is not None and agent not in doc["roles"]:raise ValueError("Unknown roadmap role")
    def brief(t):return {k:t[k] for k in ("id","title","area","priority","owner","target","note","accept","proof","evidence") if k in t}
    rank=lambda t:(t["priority"],t["id"])
    mine=lambda t:agent is None or t["owner"] in (None,agent)
    available=[];waiting=[]
    for t in sorted((t for t in tasks.values() if t["status"]=="todo"),key=rank):
        open_=[d for d in t["depends"] if tasks[d]["status"]!="done"]
        if open_:waiting.append({**brief(t),"waiting_for":open_})
        elif mine(t):available.append(brief(t))
    return {"schema_version":1,"project":doc["project"],"agent":agent,"counts":{s:sum(t["status"]==s for t in tasks.values()) for s in STATES},
            "available":available,"waiting":waiting,
            "active":[{**brief(t),"status":t["status"]} for t in sorted(tasks.values(),key=rank) if t["status"] in ("in_progress","review")],
            "blocked":[brief(t) for t in sorted(tasks.values(),key=rank) if t["status"]=="blocked"],
            "scope":"Declared planning data. Owners are labels, not authentication, and a status is not proof that work was tested."}

def markdown(path):
    doc=load(path)
    cell=lambda v:str(v).replace("|","\\|")
    out=["# Roadmap","","Generated from `docs/roadmap.json` with `reverseforge roadmap --markdown`. Edit the JSON, not this page.","","| Role | Work |","| --- | --- |"]
    out+=[f"| {k} | {cell(v)} |" for k,v in doc["roles"].items()]
    for area in AREAS:
        rows=sorted((t for t in doc["tasks"] if t["area"]==area),key=lambda t:(STATES.index(t["status"]),t["priority"],t["id"]))
        if not rows:continue
        out+=["",f"## {area}","","| Task | Status | Real state | Priority | Owner | Target | Depends on | Note |","| --- | --- | --- | --- | --- | --- | --- | --- |"]
        out+=[f"| **{t['id']}**: {cell(t['title'])} | {t['status']} | {PROOF.get(t.get('proof'),'-')} | {t['priority']} | {t['owner'] or '-'} | {cell(t['target'])} | {', '.join(t['depends']) or '-'} | {' '.join(x for x in (cell(t['note']),'**Seen:** '+'; '.join(EVIDENCE[k] for k in t['evidence'])+'.' if 'evidence' in t else '','**Accepted when:** '+cell(t['accept']) if 'accept' in t else '') if x) or '-'} |" for t in rows]
    return "\n".join(out)+"\n"

def prompt(path,agent,project=None):
    """Short start prompt for one agent, for the engine or for one private project ledger."""
    s=status(path,agent);role=load(path)["roles"][agent]
    head=[f"You are {agent} on {s['project']}. Role: {role}",
          "Get the latest main of https://github.com/reverseai001/reverseforge-ai and read AGENTS.md and docs/STATUS.md."]
    if project is None:
        head.append("Run `python -m reverseforge.cli roadmap --agent "+agent+"` and take the first available tasks, in this order today:")
        head+=[f"- {t['id']}: {t['title']}" for t in s["available"][:5]] or ["- none available; review active work instead"]
        # What somebody works on now comes first. The rest of a long list is one command away, so the prompt stays short.
        active=sorted(s["active"],key=lambda t:t["status"]!="in_progress")
        if active:head.append("Waiting for review or in progress: "+", ".join(f"{t['id']} ({t['owner']})" for t in active[:20])+(f", and {len(active)-20} more: see docs/ROADMAP.md" if len(active)>20 else "")+".")
    else:
        from .projects import status as ledger
        p=ledger(project)
        head.append(f"Work on private project {p['slug']} (ID {p['project_id']}, revision {p['revision']}). Its project.json is the only task ledger; follow docs/PROJECTS.md.")
        head+=[f"- {t['id']} [{t['status']}] {t['title']}" for t in p["tasks"] if t["status"] not in ("done","approved")][:10] or ["- no open tasks; propose the next one"]
    head+=["Keep existing features, add tests for each change, and report only results you ran.",
           "Never add credentials, private data or proprietary files to the public engine.",
           "Finish with a patch, pull-request.md, test results, limits and updated docs/STATUS.md and docs/roadmap.json."]
    return "\n".join(head)+"\n"
