"""Several mods together: which files collide, in which order they go in, and a trial with a copy that is thrown away.

The mods are ZIP files of the project. Only their files are compared. Whether a mod fits a version of a game, or another mod in the
game itself, cannot be seen here. What was compared and tried is kept in private/mod-trials: the SHA-256 of each ZIP, the choices, the
order, the steps and the state of the folder before and after. A record never says that mods work in a game."""
import contextlib
import hashlib
import json
import re
import tempfile
import time
import zipfile
import zlib
from pathlib import Path
from . import artifacts,mod_scout,mod_stack,stores
from .artifacts import _inside
from .evidence import digest_bytes,digest_object,is_link,load_object
from .largefiles import MIB,stream_hash

FOLDER="private/mod-trials";IDENT=re.compile("T-[0-9a-f]{16}");MOST_TRIALS=200
# Only what the file itself proves.
WHY={"empty":"the file is empty","not_zip":"it is not a ZIP","cut":"it starts like a ZIP, but the index at its end is missing","damaged":"a part of it cannot be read","password":"it is protected with a password",
    "unsafe":"it has links, repeated names or paths that leave the folder","unsupported":"it uses a kind of ZIP that is not read here","too_large":"it is too large"}
_BAD=(ValueError,zipfile.BadZipFile,zlib.error,RuntimeError,NotImplementedError,EOFError,OSError)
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
def broken(path,error=None):
    """Why this file cannot be read as a ZIP: {reason, format, member}, or None. error: what went wrong while its files were read."""
    from .identify import identify
    path=Path(path);say=lambda r,**k:{"reason":r,"format":None,"member":None,**k}
    if error is None:
        try:mod_scout.members(path);return None
        except _BAD as e:error=e
    size=path.stat().st_size
    if not size:return say("empty")
    with path.open("rb") as f:head=f.read(4);f.seek(max(0,size-65557));end=b"PK\x05\x06" in f.read()
    if not end:
        if head==b"PK\x03\x04":return say("cut")
        found=identify(path)["format"];return say("not_zip",format=None if found=="unknown" else found)
    if size>2*1024*MIB or re.search("Declared expanded size|member count cap",str(error)):return say("too_large")
    try:
        with zipfile.ZipFile(path) as z:locked=next((i.filename for i in z.infolist() if i.flag_bits&1),None)
    except _BAD:return say("unsupported" if "ZIP64" in str(error) else "damaged")
    if locked:return say("password",member=locked[:240])
    if re.search("unsafe path|collision, symlink",str(error)):return say("unsafe")
    if isinstance(error,NotImplementedError) or "ZIP64" in str(error):return say("unsupported")
    return say("damaged",member=getattr(error,"member",None))
def refuse(name,b):return ValueError(f"{name} cannot be compared ({b['reason']}): {WHY[b['reason']]}. Only ordinary ZIP files can")
def _invalid(mods):
    return [{"file":m["file"],"name":m["name"],**b} for m in mods if (b:=broken(m["path"]))]
def _read(mods):
    """Path, size and SHA-256 of every file in each mod, and the files that are no usable ZIP. Names and declared sizes are checked first, and what comes out is counted."""
    if bad:=_invalid(mods):return bad
    total=0;count=0
    for m in mods:
        rows,size=mod_scout.members(m["path"])
        total+=size;count+=len(rows)
        if total>MOST_BYTES or count>MOST_FILES:raise ValueError(f"These mods are too large to compare: at most {MOST_FILES} files and {MOST_BYTES//(1024*MIB)} GB unpacked")
        m["files"]=[]
        try:
            with zipfile.ZipFile(m["path"]) as z:
                for r in rows:
                    at=r["name"]
                    with z.open(at) as f:h=_hash_of(f,r["declared_bytes"])
                    m["files"].append({"path":at,"size":r["declared_bytes"],"sha256":h})
        except _BAD as e:e.member=at[:240];bad.append({"file":m["file"],"name":m["name"],**broken(m["path"],e)})
        m["sha256"]=stream_hash(m["path"])["sha256"]
    return bad
def _hash_of(f,size):
    h=hashlib.sha256();n=0
    while b:=f.read(MIB):
        n+=len(b);h.update(b)
        if n>size:raise ValueError("A ZIP holds more than it says")
    if n!=size:raise ValueError("A ZIP holds less than it says")
    return h.hexdigest()

def compare(root,ids,winners=None,*,authorized):
    """winners: path → file ID of the mod whose version of that path stays. A file that is no usable ZIP is named with the reason, and nothing is compared then."""
    if not authorized:raise ValueError("Explicit authorization required")
    r,mods=_compare(root,ids,winners)
    return r if r["status"]=="invalid" else {**r,"trial":_keep(root,"compare",mods,winners,r)}
def _compare(root,ids,winners):
    mods=_mods(root,ids)
    if bad:=_read(mods):return {"status":"invalid","invalid":bad,"mods":[{"file":m["file"],"name":m["name"]} for m in mods],"open":[],"open_count":0,"shared":[],"order":[],"scope":"Nothing was compared: a file is no usable ZIP."},mods
    by={m["file"]:m["id"] for m in mods};name={m["id"]:m["name"] for m in mods};winners=winners or {};chosen={}
    for path,i in winners.items():
        if i not in by or path not in {f["path"] for m in mods for f in m["files"]}:raise ValueError("Unknown mod or path")
        chosen[path.casefold()]={"path":path,"winner":by[i]}
    order,shared,blocks=mod_stack._order({m["id"]:{"requires":[],"files":m["files"]} for m in mods},chosen);file={v:k for k,v in by.items()}
    say=lambda r:{**{k:v for k,v in r.items() if k not in ("owners","winner","mods")},**({"owners":[{"file":file[x],"name":name[x]} for x in r["owners"]]} if "owners" in r else {}),**({"winner":file[r["winner"]]} if "winner" in r else {})}
    open_=[say(b) for b in blocks];_fields(mods,open_,name)
    return {"status":"conflicts" if open_ else "clear","mods":[{"file":m["file"],"name":m["name"],"files":len(m["files"]),"bytes":sum(f["size"] for f in m["files"])} for m in mods],"open":open_[:300],"open_count":len(open_),"shared":[say(s) for s in shared][:300],
        "order":[{"file":file[x],"name":name[x]} for x in order] if not open_ else [],"scope":"Files with the same path, as they lie in the ZIP files. JSON and INI files that differ were also compared field by field, without the original of the game. Other formats, load order rules of a game and versions were not looked at."},mods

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
    if not authorized:raise ValueError("Explicit authorization required")
    r,mods=_compare(root,ids,winners)
    if r["status"]=="invalid":raise refuse(r["invalid"][0]["name"],r["invalid"][0])
    if r["open_count"]:raise ValueError("Decide first which mod wins for each file")
    by={m["file"]:m["id"] for m in mods};name={m["id"]:m["name"] for m in mods}
    if any(len(m["files"])>256 or any(f["size"]>mod_stack.MAX_FILE for f in m["files"]) for m in mods) or sum(f["size"] for m in mods for f in m["files"])>mod_stack.MAX_TOTAL:raise ValueError("The trial takes mods with up to 256 files each, 16 MB for a file and 64 MB together")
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
    out={"status":"passed" if x["status"]=="rehearsal_passed" else "failed","order":r["order"],"cleaned":not fixture.exists(),"receipt":{"before":x["initial_tree_id"],"installed":x["installed_tree_id"],"after":x["restored_tree_id"]},"steps":[{"action":s["action"],"name":name[s["mod"]],**({"replaced":s["replaced"]} if "replaced" in s else {})} for s in x["steps"]],"restored":x["restored_file_contents"],"report_id":x["report_id"],"scope":"In an empty folder that was thrown away. No game, loader or script was run, and no game folder was touched."}
    return {**out,"trial":_keep(root,"rehearse",mods,winners,out)}

def _keep(root,kind,mods,winners,r):
    """One record for the same files, choices and kind; doing it again adds the time. The answer does not depend on the record, so a full disk only means None."""
    name={m["file"]:m["name"] for m in mods};inputs=[{"file":m["file"],"name":m["name"],"sha256":m["sha256"],"bytes":m["path"].stat().st_size,"files":len(m["files"])} for m in mods]
    choices=[{"path":p,"file":i,"name":name[i]} for p,i in sorted((winners or {}).items())];ident="T-"+digest_object([kind,[[m["file"],m["sha256"]] for m in inputs],[[c["path"],c["file"]] for c in choices]])[:16]
    now=int(time.time());p=_inside(root,f"{FOLDER}/{ident}.json")[1];old=[]
    with contextlib.suppress(OSError,ValueError,KeyError,TypeError):old=load_object(p,4*MIB)["times"][-49:]
    d={"schema_version":1,"id":ident,"kind":kind,"at":now,"times":[*old,now],"mods":inputs,"choices":choices,"status":r["status"],"order":r["order"],"open_count":r.get("open_count",0),"open":[{"kind":b["kind"],"path":b.get("path") or " + ".join(b.get("paths") or [])} for b in r.get("open",[])],"steps":r.get("steps",[]),"receipt":r.get("receipt"),"cleaned":r.get("cleaned"),"scope":r["scope"]}
    try:
        stores._write(root,p,d)
        for x in sorted(p.parent.glob("T-*.json"),key=lambda x:x.stat().st_mtime,reverse=True)[MOST_TRIALS:]:x.unlink(missing_ok=True)
    except (OSError,ValueError):return None
    return ident
def _trial(root,ident):
    if not IDENT.fullmatch(ident):raise ValueError("Unknown trial")
    p=_inside(root,f"{FOLDER}/{ident}.json")[1]
    if is_link(p) or not p.is_file():raise ValueError("Unknown trial")
    d=load_object(p,4*MIB)
    if d.get("schema_version")!=1 or d.get("id")!=ident:raise ValueError("The record of this trial is damaged")
    return d
_seen={}
def _now(root,rows,file):
    """The SHA-256 of a file of the project now. A file that did not change on the disk is not read again."""
    if file not in rows:return None
    try:p=_inside(root,rows[file]["path"])[1];s=p.stat();key=(str(p),s.st_size,s.st_mtime_ns)
    except (OSError,ValueError):return None
    if key not in _seen:
        if len(_seen)>500:_seen.clear()
        try:_seen[key]=stream_hash(p)["sha256"]
        except (OSError,ValueError):return None
    return _seen[key]
def trials(root):
    """What was compared and tried, the newest first. state: whether the files are still the ones of the record. other_choices: the same files were looked at later with other choices."""
    base=_inside(root,FOLDER)[1];out=[];bad=0;rows={r["id"]:r for r in artifacts._load(root)["items"]}
    for p in base.glob("T-*.json") if base.is_dir() else []:
        try:
            d=_trial(root,p.stem)
            for m in d["mods"]:n=_now(root,rows,m["file"]);m["state"]="missing" if n is None else "current" if n==m["sha256"] else "changed"
            states={m["state"] for m in d["mods"]};out.append({**d,"state":next((s for s in ("changed","missing") if s in states),"current"),"other_choices":False})
        except (OSError,ValueError,KeyError,TypeError):bad+=1
    out.sort(key=lambda d:(-d["at"],d["kind"]!="rehearse",d["id"]));last={}
    for d in out:
        same=frozenset((m["file"],m["sha256"]) for m in d["mods"]);d["other_choices"]=last.setdefault(same,d["choices"])!=d["choices"]
    return {"trials":out,"problems":bad}
def export(root,ident,folder,*,authorized):
    """A copy of one record as a file. It holds names, sizes and SHA-256 of the mods, and no path of this computer."""
    if not authorized:raise ValueError("Explicit authorization required")
    d=_trial(root,ident);folder=Path(folder)
    if not folder.is_absolute() or not folder.is_dir():raise ValueError("Choose a folder that exists")
    name=f"reverseforge-{'ensaio' if d['kind']=='rehearse' else 'comparacao'}-{ident[2:10]}";to=next((p for n in range(1,1000) if not (p:=folder/(name+(f" ({n})" if n>1 else "")+".json")).exists()),None)
    if to is None:raise ValueError("Too many copies with this name")
    with to.open("x",encoding="utf-8",newline="\n") as f:json.dump({**d,"proves":"Only what happened to file paths and bytes. Not that these mods work in a game."},f,indent=1,ensure_ascii=False);f.write("\n")
    return {"status":"copied","path":str(to),"size":to.stat().st_size}
