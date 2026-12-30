"""Several mods together: which files collide, in which order they go in, and a trial with a copy that is thrown away.

The mods are ZIP files of the project. Only their files are compared. Whether a mod fits a version of a game, or another mod in the
game itself, cannot be seen here."""
import tempfile
import zipfile
from pathlib import Path
from . import artifacts,mod_scout,mod_stack
from .artifacts import _inside
from .evidence import digest_bytes
from .largefiles import MIB

MOST_MODS=20;MOST_FILES=5000;MOST_BYTES=2*1024*MIB

def _mods(root,ids):
    rows={r["id"]:r for r in artifacts._load(root)["items"]};ids=list(dict.fromkeys(ids));out=[]
    if not 2<=len(ids)<=MOST_MODS:raise ValueError(f"Choose 2 to {MOST_MODS} mods")
    for n,i in enumerate(ids,1):
        if i not in rows:raise ValueError("Unknown file")
        p=_inside(root,rows[i]["path"])[1]
        if not p.is_file():raise ValueError("A mod is not on this computer now")
        out.append({"id":f"m{n}","file":i,"name":p.name,"path":p})
    return out
def _read(mods):
    """Path, size and SHA-256 of every file in each mod. Names and declared sizes are checked first, and what comes out is counted."""
    total=0;count=0
    for m in mods:
        try:rows,size=mod_scout.members(m["path"])
        except (ValueError,zipfile.BadZipFile) as e:raise ValueError(f"{m['name']} cannot be compared: {e}. Only ordinary ZIP files can") from None
        total+=size;count+=len(rows)
        if total>MOST_BYTES or count>MOST_FILES:raise ValueError(f"These mods are too large to compare: at most {MOST_FILES} files and {MOST_BYTES//(1024*MIB)} GB unpacked")
        m["files"]=[]
        with zipfile.ZipFile(m["path"]) as z:
            for r in rows:
                with z.open(r["name"]) as f:h=_hash_of(f,r["declared_bytes"])
                m["files"].append({"path":r["name"],"size":r["declared_bytes"],"sha256":h})
    return mods
def _hash_of(f,size):
    import hashlib
    h=hashlib.sha256();n=0
    while b:=f.read(MIB):
        n+=len(b);h.update(b)
        if n>size:raise ValueError("A ZIP holds more than it says")
    if n!=size:raise ValueError("A ZIP holds less than it says")
    return h.hexdigest()

def compare(root,ids,winners=None,*,authorized):
    """winners: path → file ID of the mod whose version of that path stays."""
    if not authorized:raise ValueError("Explicit authorization required")
    mods=_read(_mods(root,ids));by={m["file"]:m["id"] for m in mods};name={m["id"]:m["name"] for m in mods};winners=winners or {};chosen={}
    for path,i in winners.items():
        if i not in by or path not in {f["path"] for m in mods for f in m["files"]}:raise ValueError("Unknown mod or path")
        chosen[path.casefold()]={"path":path,"winner":by[i]}
    order,shared,blocks=mod_stack._order({m["id"]:{"requires":[],"files":m["files"]} for m in mods},chosen);file={v:k for k,v in by.items()}
    say=lambda r:{**{k:v for k,v in r.items() if k not in ("owners","winner","mods")},**({"owners":[{"file":file[x],"name":name[x]} for x in r["owners"]]} if "owners" in r else {}),**({"winner":file[r["winner"]]} if "winner" in r else {})}
    open_=[say(b) for b in blocks];_fields(mods,open_,name)
    return {"status":"conflicts" if open_ else "clear","mods":[{"file":m["file"],"name":m["name"],"files":len(m["files"]),"bytes":sum(f["size"] for f in m["files"])} for m in mods],"open":open_[:300],"open_count":len(open_),"shared":[say(s) for s in shared][:300],
        "order":[{"file":file[x],"name":name[x]} for x in order] if not open_ else [],"scope":"Files with the same path, as they lie in the ZIP files. JSON and INI files that differ were also compared field by field, without the original of the game. Other formats, load order rules of a game and versions were not looked at."}

def _fields(mods,rows,name):
    """For a settings file that differs: whether the mods disagree about a field, or only change different ones."""
    from . import mod_merge
    left=40
    for r in rows:
        kind=mod_merge.KINDS.get(Path(r.get("path","")).suffix.lower()) if r["kind"]=="different_file_content" else None
        if kind is None or not left:continue
        left-=1;files={}
        for m in mods:
            f=next((f for f in m["files"] if f["path"]==r["path"]),None)
            if f is None:continue
            if f["size"]>mod_merge.MOST_BYTES or len(files)>=mod_merge.MOST_MODS:files={};break
            with zipfile.ZipFile(m["path"]) as z:raw=z.read(f["path"])
            if digest_bytes(raw)!=f["sha256"]:raise ValueError("A mod changed while it was read")
            files[f"{m['id']} {name[m['id']]}"[:120]]=raw
        if not files:continue
        try:x=mod_merge.compare(files,kind=kind)[0]
        except ValueError as e:r["fields"]={"status":"unread","reason":str(e)[:300]};continue
        r["fields"]={"status":x["status"],"conflicts":x["conflicts_count"],"only_in_some":x["unknown_count"],"examples":x["conflicts"][:5]}

def rehearse(root,ids,winners=None,*,authorized):
    """Install the mods one after the other into an empty folder that is thrown away, take them out again, and compare every byte."""
    r=compare(root,ids,winners,authorized=authorized)
    if r["open_count"]:raise ValueError("Decide first which mod wins for each file")
    mods=_read(_mods(root,ids));by={m["file"]:m["id"] for m in mods};name={m["id"]:m["name"] for m in mods}
    if any(len(m["files"])>256 or any(f["size"]>mod_stack.MAX_FILE for f in m["files"]) for m in mods) or sum(f["size"] for m in mods for f in m["files"])>mod_stack.MAX_TOTAL:raise ValueError("The trial takes mods with up to 256 files each, 16 MB for a file and 64 MB together")
    import json
    with tempfile.TemporaryDirectory(prefix="rf-trial-") as t:
        fixture=Path(t);(fixture/"base").mkdir();catalog=[]
        for m in mods:
            with zipfile.ZipFile(m["path"]) as z:
                for f in m["files"]:
                    raw=z.read(f["path"]);to=fixture/"payloads"/m["id"]/"1"/mod_stack._path(f["path"])
                    if digest_bytes(raw)!=f["sha256"]:raise ValueError("A mod changed while it was read")
                    to.parent.mkdir(parents=True,exist_ok=True);to.write_bytes(raw)
            catalog.append({"id":m["id"],"version":"1","game":"trial","edition":"trial","game_versions":["1"],"loaders":{},"requires":[],"conflicts":[],"files":m["files"]})
        spec=fixture/"spec.json";spec.write_text(json.dumps({"schema_version":1,"target":{"game":"trial","edition":"trial","version":"1","loaders":{}},"requested":[{"id":m["id"],"versions":["1"]} for m in mods],"catalog":catalog,"overrides":{p:by[i] for p,i in (winners or {}).items()}}),newline="\n",encoding="utf-8")
        x=mod_stack.rehearse(spec,fixture,authorized=True)
    return {"status":"passed" if x["status"]=="rehearsal_passed" else "failed","steps":[{"action":s["action"],"name":name[s["mod"]],**({"replaced":s["replaced"]} if "replaced" in s else {})} for s in x["steps"]],"restored":x["restored_file_contents"],"report_id":x["report_id"],"scope":"In an empty folder that was thrown away. No game, loader or script was run, and no game folder was touched."}
