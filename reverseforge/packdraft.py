"""What the project already knows about the files of a new package, so that the person does not type it again.

Only facts: receipts of the jobs, records of the files, the linked game, earlier packages. The window makes the sentences and
the person can change all of them. What nobody recorded (rights, a test in a game, a review) stays open. No model is asked.
"""
import os
import re
from collections import Counter
from pathlib import Path
from . import filecare,jobs,packages,projects,releases
from .artifacts import _inside,_load
from .evidence import load_object
from .largefiles import MIB
from .projects import _root

MOD={".dll",".esp",".esm",".esl",".bsa",".ba2",".pak",".ucas",".utoc",".jar",".lua",".psc",".pex",".archive",".unity3d",".bundle",".cs"}
PICTURE={".png",".dds",".jpg",".jpeg",".tga",".bmp",".webp",".gif"}
KEEP=("id","title","version","channel","use","game","game_versions","platforms","summary","installation","dependencies","content")

def _by_agents(root,origin):
    """The work behind a file that agents made: its title and who wrote it, as recorded."""
    from . import agents,chats
    if m:=re.search(r"\b(T-[0-9a-f]{16})$",origin):
        p=_inside(root,f"runs/teams/{m[1]}/team.json")[1]
        d=load_object(p,64*MIB) if p.is_file() else {};chat=(d.get("chats") or {}).get("build");p=chat and _inside(root,f"{chats.FOLDER}/{chat}/thread.json")[1]
        who=load_object(p,64*MIB).get("provider") if p and p.is_file() else None;return {"kind":"team","id":m[1],"title":d.get("title"),"by":[agents.PROVIDERS[who]] if who in agents.PROVIDERS else []}
    if m:=re.fullmatch(r"written by (.+) in conversation (\S+)",origin):return {"kind":"chat","id":m[2],"title":None,"by":[m[1]]}
    return None
def _result(root,job,output,cache):
    if job not in cache:
        d=load_object(_inside(root,f"runs/jobs/{job}/job.json")[1],64*MIB);cache[job]=(d,filecare.used(root,job),{f["path"]:f for f in filecare.outputs(root,job)})
    d,used,files=cache[job];f=files.get(output)
    if f is None:raise ValueError("Unknown output of this job")
    s=d["spec"];m=re.match(r"(A-[0-9a-f]{16})/",output);one=(used["runs"] or [{}])[0] if used and len(used["runs"])==1 else {}
    made={"job":job,"type":s["type"],"method":one.get("method") or s["params"].get("backend"),"device":one.get("device"),"gpu":one.get("name"),"model":one.get("model"),"scale":s["params"].get("scale"),"seconds":d["seconds"]}
    if not m and len(s["inputs"])==1:m=[None,s["inputs"][0]["id"]]
    return {"name":filecare.shown_name(s,job,output),"size":f["size"],"sha256":f["sha256"],"here":f["here"],"picture":filecare.picture_facts(f["place"]) if f["here"] else None},made,m and m[1]
def _held(place):
    """Hash of each file of an earlier package by its name, from its receipt. Nothing if the receipt cannot be read; a name that is there twice has none."""
    out={}
    for name in ("release-receipt.json","parts-receipt.json"):
        try:r=load_object(Path(place)/name,16*MIB);rows=r["files"] if "files" in r else [f for p in r["parts"] for f in p["files"]]
        except (ValueError,OSError,KeyError,TypeError):continue
        for f in rows:n=f["path"].rsplit("/",1)[-1].casefold();out[n]=None if n in out else f["sha256"]
        break
    return out
def _differs(manifest,place,files):
    """What is not as in an earlier package, by name and hash: new, changed, same, gone, and unknown without a hash."""
    was={f["destination"].rsplit("/",1)[-1].casefold():f["destination"].rsplit("/",1)[-1] for f in manifest["files"]};held=_held(place);out={}
    for f in files:
        n=Path(f["name"]).name;old=held.get(n.casefold());out.setdefault("new" if n.casefold() not in was else "unknown" if not old else "same" if old==f["sha256"] else "changed",[]).append(n);was.pop(n.casefold(),None)
    if was:out["gone"]=list(was.values())
    return {k:{"count":len(v),"names":v[:5]} for k,v in out.items()}
def draft(root,entries,games=()):
    """entries: the chosen files, as for packages.pack. games: the linked games, as games.view tells them."""
    root=_root(root)
    if not isinstance(entries,list) or not 1<=len(entries)<=2000 or any(not isinstance(x,dict) for x in entries):raise ValueError("Choose 1 to 2000 files")
    items={r["id"]:r for r in _load(root)["items"]};cache={};files=[];made=Counter();origins=Counter();works=[];sizes=set()
    for x in entries:
        if x.get("job"):
            row,how,source=_result(root,x["job"],x.get("output"),cache);made[tuple(sorted((k,v) for k,v in how.items() if k not in ("job","seconds")))]+=1;r=items.get(source)
            if r and row["picture"]:
                before=filecare.picture_facts(_inside(root,r["path"])[1])
                if before:sizes.add((before["width"],before["height"],row["picture"]["width"],row["picture"]["height"]))
            if r:row["source"]=r["path"].rsplit("/",1)[-1]
        else:
            r=items.get(x.get("file"))
            if r is None:raise ValueError("Unknown file")
            p=_inside(root,r["path"])[1];row={"name":r["path"].rsplit("/",1)[-1],"size":r["size"],"sha256":r["sha256"],"here":p.is_file(),"picture":filecare.picture_facts(p) if p.is_file() else None}
        if r:
            origins[r["origin"]]+=1;w=_by_agents(root,r["origin"])
            if w and w not in works:works.append(w)
        files.append(row)
    ends=[Path(f["name"]).suffix.lower() for f in files];kind="report" if all(x.get("job") and filecare.what(cache[x["job"]][0]["spec"]["type"],x["output"])[0]!="ready" for x in entries) else "texture" if all(e in PICTURE for e in ends) else "mod" if any(e in MOD for e in ends) else "files"
    names={Path(f["name"]).name.casefold() for f in files};old=None;taken=[]
    for p in packages.listing(root)["packages"]:
        taken.append(p["name"])
        if old or p.get("damaged"):continue
        try:m=load_object(Path(p["place"])/packages.MANIFEST,16*MIB)
        except (ValueError,OSError):continue
        if {f["destination"].rsplit("/",1)[-1].casefold() for f in m.get("files",[])}&names:
            top={f["destination"].rsplit("/",1)[0] if "/" in f["destination"] else "" for f in m["files"]};old={**{k:m[k] for k in KEEP if k in m},"folder":top.pop() if len(top)==1 else None,"next":_next(m["id"],m["version"],root),"differs":_differs(m,p["place"],files)}
    for f in files:del f["sha256"]
    return {"project":projects.status(root)["title"],"kind":kind,"files":files,"bytes":sum(f["size"] for f in files),"sizes":[{"from":list(s[:2]),"to":list(s[2:])} for s in sorted(sizes)][:20],
        "made":[{**dict(k),"count":n} for k,n in made.most_common(20)],"origins":[{"text":k,"count":n} for k,n in origins.most_common(20)],"works":works[:10],"ai":sorted({"Real-ESRGAN" if dict(k)["method"]=="realesrgan" else dict(k).get("model") or "AI model" for k in made if dict(k)["method"] in ("realesrgan","model")}|{b for w in works for b in w["by"]}),
        "games":[{"id":g["id"],"title":g["title"],"version":(g.get("version") or {}).get("version"),"platform":"Windows" if str(g.get("exe") or "").lower().endswith(".exe") else None} for g in games],"before":old,"taken":taken}
def _next(ident,version,root):
    """The next free version after this one."""
    a,b,c=(int(x) for x in version.split("-")[0].split("."));base=_inside(root,packages.FOLDER)[1]
    if "-" in version and not os.path.lexists(base/f"{ident}-{a}.{b}.{c}"):return f"{a}.{b}.{c}"
    while True:
        c+=1
        if not os.path.lexists(base/f"{ident}-{a}.{b}.{c}"):return f"{a}.{b}.{c}"
