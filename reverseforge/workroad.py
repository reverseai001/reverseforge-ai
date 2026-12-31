"""The way of one work from the request to the package, read from what the project already recorded.

Nothing new is claimed or stored here: a step is done because a file, an installation, a test of the person or a package is there.
The part that makes something is the workshop (workshop.py); the rest are the pages that existed, for exactly this file.
"""
from pathlib import Path

from . import artifacts,compat,games,modinstall,packages
from .artifacts import _inside

ENTERS=(".dll",".zip",".jar",".pak",".asi")  # what the installation of a mod can take, without opening a package first
STATES=("done","running","yours","todo","optional","skipped","failed","old")
OVER={"done","skipped","optional"}
STAYS=("installed","running","cut_off","partly")

def _items(root):return {r["id"]:r for r in artifacts._load(root)["items"]}
def _here(root,r):return _inside(root,r["path"])[1].is_file()
def _ends(name):return Path(name).suffix.lower() in ENTERS
def candidate(root,d,items):
    """The newest file of this work that can go into a game: compiled by a job, accepted from a team, or a mod of the plan that is in the library."""
    known={};plan=d["plan"];first={s["id"] for s in plan["steps"] if s["kind"]=="build"}  # the template alone, compiled: it does nothing yet
    for r in items.values():known.setdefault(r["sha256"],r)
    for r in reversed(d["runs"]):
        if r["plan"]!=plan["plan_id"] or r["step"] in first:continue
        if r["kind"]=="job" and r.get("type")=="compile" and r["state"]=="done":
            for path,sha in r.get("_sha",{}).items():
                if path.lower().endswith(".dll"):
                    if (kept:=known.get(sha)) and _here(root,kept):return {"name":Path(path).name,"sha256":sha,"file":kept["id"],"by":"job"}  # the worker recorded it
        if r["kind"]=="team" and r["state"]=="accepted":
            for f in r["files"]:
                if f.get("id") in items and _ends(f["path"]) and _here(root,items[f["id"]]):return {"name":Path(f["path"]).name,"sha256":items[f["id"]]["sha256"],"file":f["id"],"by":"team"}
    if plan["choice"]=="use" and d["research"]:
        from . import modlibrary
        urls={f["url"] for f in d["research"]["found"] if f["id"] in plan["uses"]}
        for m in modlibrary.listing(root)["mods"]:
            for f in m["files"] if m["url"] in urls else []:
                if f["here"] and f["artifact"] in items:return {"name":f["name"],"sha256":items[f["artifact"]]["sha256"],"file":f["artifact"],"by":"library"}
    return None
def _make(d):
    """How the approved steps stand, as one state."""
    if not d["approved"]:return ("skipped",None) if bare_plan(d) else ("todo",None)
    mine=[r for r in d["runs"] if r["plan"]==d["plan"]["plan_id"]];c=d.get("carry") or {};last={}
    for r in mine:last[r["step"] or r["job"]]=r  # a build of the person has no step
    states=[(r["kind"],r["state"]) for r in last.values() if r["step"]]
    if c.get("state")=="asks" or any(k=="team" and s in ("new","plan_ready","ready","paused") for k,s in states) or any(r["kind"]=="team" and r.get("asks") for r in last.values()):return "yours","answer"
    if c.get("state")=="running" or any(s in ("queued","running","cancelling","elsewhere") for _,s in states):return "running",None
    if any(s in ("failed","cancelled","removed","deleted") for _,s in states) or c.get("state") in ("failed","stopped","interrupted"):return "failed",None
    if set(d["approved"]["steps"])-set(last):return "yours","carry"
    return "done",None
def bare_plan(d):
    """A mod or a structure that exists is used, and no tool of the Studio has a part in it. There is nothing to approve."""
    return bool(d["plan"]) and (d["plan"]["choice"]=="use" or bool(d["plan"].get("base"))) and not d["plan"]["steps"]

def road(root,d):
    """{steps:[{name,state,…facts}], next, file}. next is the first step that waits; None when only optional ones are left."""
    out=[];research=d["research"] or {};plan=d["plan"];only=d["kind"]=="research"
    def add(name,state,**facts):out.append({"name":name,"state":state,**facts})
    working=d["state"]=="working"
    add("analysis","running" if working and not d["analysis"] else "done" if d["analysis"] else "skipped" if d["state"] not in ("draft","working") else "todo",why=None if d["files"] or d["analysis"] or working else "no_files")
    add("research","skipped" if d["way"]=="direct" else "done" if research.get("at") or research.get("found") else "running" if working else "skipped" if d["state"] not in ("draft","working") else "todo",found=len(research.get("found",[])),why="not_searched" if not (research.get("at") or research.get("found")) and not working and (d["way"]=="direct" or d["state"]!="draft") else None)
    if only:
        add("advice","done" if d["advice"] else "running" if working else "todo");return _end(out,None)
    ok=bool(d["approved"]) or bare_plan(d);add("plan","done" if ok else "yours" if d["state"] in ("advised","planned") else "todo",why=None if ok else "approve" if plan else "decide")
    state,why=_make(d);use=plan and plan["choice"]=="use"
    items=_items(root);file=candidate(root,d,items) if ok else None;made={file["sha256"]} if file else set()
    add("make",state,why=why)
    for r in d["runs"]:
        if r["kind"]=="job" and r["state"]=="done" and str(r.get("type","")).startswith("texture"):made|=set(r["_sha"].values())
        elif r["kind"]=="team" and r["state"]=="accepted":made|={items[f["id"]]["sha256"] for f in r["files"] if f.get("id") in items}
    mine=[r for r in d["runs"] if plan and r["plan"]==plan["plan_id"]];code=lambda r:[f["id"] for f in r["files"] if f.get("id") and f["path"].lower().endswith((".cs",".csproj"))]
    source=next((code(r) for r in reversed(mine) if r["kind"]=="team" and r["state"]=="accepted" and code(r)),[]);bare=next((r["template"] for r in mine if r["kind"]=="template"),(plan or {}).get("base",{}).get("template"));first={s["id"] for s in plan["steps"] if s["kind"]=="build"} if plan else set();tried=any(r["step"] in first and r["kind"]=="job" and r["state"]=="done" for r in mine);team=any(k!="research" for k in d["agents"]);textures=any(s["kind"]=="job" and s["type"].startswith("texture") for s in plan["steps"]) if plan else False
    # Without a file that can enter, the steps in the game cannot be named.
    alone=not team and not textures and plan and not use  # the tools of this plan only look: nobody writes the mod
    demo=bare=="rules-demo" and not file
    if demo:add("file","skipped" if state in ("done","skipped") else "todo",why="demo",source=[],template=bare)
    elif not file:add("file","optional" if state in ("done","skipped") and not (use or source or bare or alone) else "todo",why="download" if use else "compile" if source else ("template_built" if tried else "only_template") if bare else "not_planned" if not ok else "nobody_writes" if alone else "nothing_to_install",source=source,template=bare)
    else:add("file","done",by=file["by"])
    linked=d.get("link");game=None
    if linked:
        try:game=games.load(root,linked)
        except (OSError,ValueError):linked=None
    stop=None if file else "no_file"
    stop=stop or (None if linked else "no_game")
    if demo:
        for name in ("install","test"):add(name,"skipped",why="demo")
    elif stop:
        s="todo" if stop=="no_file" and out[-1]["state"]=="todo" else "optional"
        for name in ("install","test"):add(name,s,why=stop)
    else:
        there=next((i for i in modinstall.listing(root,linked)["installs"] if i["file"]==file["file"] and i["state"] in STAYS),None)
        add("install","done" if there and there["state"]=="installed" else "failed" if there else "todo",install=there["id"] if there else None,game=game["title"],at=there["at"] if there else None)
        t=next((t for t in reversed(game.get("trials",[])) if t["key"]=="file:"+file["sha256"]),None);now=bool(t) and t["mark"]==compat._mark(game)
        add("test","todo" if not t else "old" if not now else "done" if t["result"]=="works" else "failed",result=t["result"] if t else None,note=t["note"] if t else "",at=t["at"] if t else None)
    f=d.get("frames");add("speed","done" if f else "optional",at=f["at"] if f else None)
    p=_package(root,made) if made else None
    # A mod of somebody else is used, not handed on.
    add("package","done" if p else "optional" if use or not made else "todo",package=p["name"] if p else None,status=p["status"] if p else None,stage=p["stage"] if p else None)
    return _end(out,file,d["state"]=="closed")
def _end(out,file,closed=False):
    # A step that failed does not matter any more when a later file is there.
    wait=None if closed else next((s for s in out if s["state"] not in OVER and not (file and s["name"]=="make" and s["state"]=="failed")),None);return {"steps":out,"next":wait["name"] if wait else None,"file":file}
def _package(root,made):
    for p in packages.listing(root)["packages"]:
        if p.get("damaged"):continue
        try:parts,r=packages._receipt(packages._folder(root,p["name"]))
        except (OSError,ValueError,KeyError,TypeError):continue
        if made&{f["sha256"] for x in (r["parts"] if parts else [r]) for f in x["files"]}:return p
    return None
