"""Put a mod of the project into a linked game, and take it out again.

    PROJECT/private/installs/I-…/install.json   the exact list: path, hash before, hash after
    PROJECT/private/installs/I-…/backup/HASH    the files of the game that were replaced
    PROJECT/private/installs/I-…/kept/PATH      files that changed afterwards and had to make room

The person sees the exact list first. Then everything is unpacked and saved in the project, the same steps run forwards and backwards in
a folder that is thrown away, and only then the game changes, one whole file after the other. A stop or an error takes it all back.
Nothing is run. A game with an anti-cheat program, a running game and one that its store is updating are refused.
"""
import contextlib
import errno
import hashlib
import json
import os
import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path,PurePosixPath
from . import artifacts,compat,games,mod_scout,stores
from .artifacts import _inside,_load,_root
from .evidence import digest_object,is_link,load_object,patient
from .largefiles import MIB,stream_hash

FOLDER="private/installs";IDENT=re.compile("I-[0-9a-f]{16}");MOST=10000;MOST_INSTALLS=500;SPARE=512*MIB
NOISE={"manifest.json","icon.png","readme.md","readme.txt","readme","changelog.md","changelog.txt","fomod","screenshots","reverseforge"}  # of a package, not of the mod
PACKED={".zip",".7z",".rar"}

# ---- where the files of a mod go

def _artifact(root,file):
    r=next((x for x in _load(root)["items"] if x["id"]==file),None)
    if r is None:raise ValueError("Unknown file")
    p=_inside(root,r["path"])[1]
    if not p.is_file():raise ValueError("A mod is not on this computer now")
    if p.suffix.lower() in (".7z",".rar"):raise ValueError("Open this package first; its content becomes a ZIP of the project")
    return r,p
def _names(p):
    """name → size. A JAR or a single file goes into the game as it is."""
    return {r["name"]:r["declared_bytes"] for r in mod_scout.members(p)[0]} if p.suffix.lower()==".zip" else {p.name:p.stat().st_size}
def _own(p):return re.sub(r"[^A-Za-z0-9_.-]+","_",re.sub(r"[-_ ]+v?\d[\d.]*$","",re.sub(r" \(\d+\)$","",p.stem))).strip("._")[:60] or "mod"
def _under(names,prefix):return {n:n[len(prefix):] for n in names if n.startswith(prefix)}
def _clean(m):return {k:v for k,v in m.items() if v.casefold().split("/",1)[0] not in NOISE}
def _strips(names):
    """Folders that only wrap the mod: none, or one after the other while there is nothing else beside it."""
    out=[""];at=""
    for _ in range(3):
        rest={n[len(at):] for n in names if n.startswith(at)};tops={x.split("/",1)[0] for x in rest if x.casefold().split("/",1)[0] not in NOISE}
        if len(tops)!=1 or not all("/" in x for x in rest if x.casefold().split("/",1)[0] not in NOISE):break
        at+=tops.pop()+"/";out.append(at)
    return out
def ways(p,names,profile,have):
    """Possible places, the best guess first: id, map from name to path in the game, and why. have: is this path in the game?"""
    out=[];low=lambda s:s.casefold();loaders={x.split(" ")[0] for x in profile.get("loaders",[])};own=_own(p);mod=compat._mod(p,p.name);wants={g["loader"].split(" ")[0] for g in mod["plugins"] if g.get("loader")}|({"BepInEx"} if any("bepinex" in low(n) for n in mod["needs"]) else set())
    def add(ident,m,why):
        if m and not any(m==x["map"] for x in out):n=sum(x["id"].split("-")[0]==ident for x in out);out.append({"id":f"{ident}-{n}" if n else ident,"map":m,"why":why})
    if any(n.startswith("reverseforge/") for n in names):
        from . import modpacks
        try:at=modpacks.manifest(p).get("game_root") or "";add("root",{n:f"{at}/{n}" if at else n for n in _clean({n:n for n in names})},"pack_says")
        except (ValueError,OSError,zipfile.BadZipFile):pass
    if p.suffix.lower()==".jar":add("mods",{p.name:"mods/"+p.name},"jar")
    # The Godot Mod Loader reads the ZIP itself, from a folder beside the program. "" is the whole file.
    if p.suffix.lower()==".zip" and any(n.startswith("mods-unpacked/") and n.endswith("/mod_main.gd") for n in names):add("godot",{"":(PurePosixPath(profile.get("exe") or "x").parent/"mods"/(own+".zip")).as_posix()},"whole_zip")
    for at in reversed(_strips(names)):
        m=_clean(_under(names,at));tops={low(v.split("/",1)[0]) for v in m.values() if "/" in v};hit=sum(have(v) for v in m.values());near=wants|(loaders if not wants and not hit else set())  # files of the game itself say more than a loader that happens to be there
        if "bepinex" in tops or "melonloader" in tops or tops and any(low(v) in ("winhttp.dll","version.dll","doorstop_config.ini") for v in m.values()):add("root",m,"loader_folders")
        elif "BepInEx" in near and any(low(n).endswith(".dll") for n in m):
            # As the tools of Thunderstore do it: these folders are parts of BepInEx, and the rest belongs into a folder of the mod.
            to={}
            for n,v in m.items():
                top,_,rest=v.partition("/");to[n]=f"BepInEx/{low(top)}/{own}/{rest}" if rest and low(top) in ("plugins","patchers","monomod","core") else f"BepInEx/config/{rest}" if rest and low(top)=="config" else f"BepInEx/plugins/{own}/{v}"
            add("bepinex",to,"plugin")
        elif "MelonLoader" in near and any(low(n).endswith(".dll") for n in m):add("melon",m if tops&{"mods","plugins","userlibs","userdata"} else {n:"Mods/"+v for n,v in m.items()},"plugin")
        paks={n:v for n,v in m.items() if low(v).endswith((".pak",".ucas",".utoc",".sig"))}
        if paks and (place:=profile.get("_paks")):add("paks",{n:f"{place}/~mods/{PurePosixPath(v).name}" for n,v in paks.items()},"packages")
        if hit:add("root",m,"same_paths" if hit>1 or len(m)==1 else "one_path")
        elif tops and any(have(t) for t in tops):add("root",m,"same_folders")
    for at in _strips(names):add("plain",_under(names,at),"as_packed")
    return out[:6]

class Place:
    """The folder of a game. Existing names are used as they are written there, since a mod often writes them with other capitals."""
    def __init__(self,folder):
        self.base=Path(folder);self.seen={}
        if is_link(self.base) or not self.base.is_dir():raise ValueError("The folder of this game is not there now")
    def _in(self,rel):
        if rel not in self.seen:
            try:self.seen[rel]={e.name.casefold():e for e in os.scandir(self.base/rel)}
            except FileNotFoundError:self.seen[rel]={}
        return self.seen[rel]
    def find(self,rel):
        """The real spelling, and what is there now (None: nothing)."""
        at="";e=None;parts=rel.split("/")
        for i,x in enumerate(parts):
            e=self._in(at).get(x.casefold()) if e or not i else None
            if e and is_link(e):raise ValueError("The game has a link where this mod would write. Nothing was changed")
            if e and i<len(parts)-1 and not e.is_dir():raise ValueError(f"The game has a file where this mod needs a folder: {at}{x}"[:300])
            at+=(e.name if e else x)+("/" if i<len(parts)-1 else "")
        return at,e

def _safe(rel):
    """A path below the folder of the game that Windows accepts too."""
    parts=rel.split("/")
    if len(rel)>300 or any(not x or x in (".","..") or x!=x.rstrip(" .") or not x.isprintable() or re.search(r'[<>:"\\|?*]',x) or re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?",x) for x in parts):raise ValueError(f"The mod has a name that is not allowed: {rel}"[:300])
    return rel

# ---- the exact list

def _game(root,game):
    d=games.load(root,game);p=d["profile"]
    if not Path(d["folder"]).is_dir():raise ValueError("The folder of this game is not there now")
    if not p:raise ValueError("Index the files of this game first. Without them, an anti-cheat program could stay unseen")
    if p.get("anticheat"):raise ValueError("This game has an anti-cheat program. The Studio installs nothing there")
    if d["updating"]:raise ValueError("The store is updating this game. Wait until it is done")
    return d
def _paks(root,game):
    with games._db(root,game) as c:r=c.execute("SELECT path FROM files WHERE path LIKE '%/Content/Paks/%.pak' ORDER BY length(path) LIMIT 1").fetchone()
    return r[0][:r[0].casefold().index("/content/paks/")+13] if r else None
def _map(root,d,file,way,into):
    r,p=_artifact(root,file);names=_names(p);place=Place(d["folder"]);found=ways(p,names,{**d["profile"],"exe":d["exe"] or d["profile"].get("exe"),"_paks":_paks(root,d["id"])},lambda v:_there(place,v))
    if into is not None:
        into="/".join(x for x in into.replace("\\","/").split("/") if x);at=_strips(names)[:2][-1] if way=="unwrapped" else "";m={n:f"{into}/{v}" if into else v for n,v in _under(names,at).items()};pick={"id":"own","map":m,"why":"person"}
    else:
        pick=next((w for w in found if w["id"]==way),None) if way else found[0]
        if pick is None:raise ValueError("Unknown place for this mod")
        if "" in pick["map"]:names={"":p.stat().st_size}
    return r,p,names,place,found,pick
def _there(place,v):
    try:return place.find(v)[1] is not None
    except ValueError:return False
def plan(root,game,file,way=None,into=None):
    """What would change, file by file. Nothing is written. The code stands for exactly this list and the game as it is now."""
    root=_root(root);d=_game(root,game);r,p,names,place,found,pick=_map(root,d,file,way,into);rows=[];seen=set()
    if len(pick["map"])>MOST:raise ValueError(f"The mod has more than {MOST} files")
    for n,to in sorted(pick["map"].items(),key=lambda x:x[1].casefold()):
        to,e=place.find(_safe(to))
        if to.casefold() in seen:raise ValueError(f"Two files of this mod want the same place: {to}"[:300])
        seen.add(to.casefold())
        if e and not e.is_file(follow_symlinks=False):raise ValueError(f"The game has a folder where this mod has a file: {to}"[:300])
        s=os.lstat(place.base/to) if e else None;rows.append({"path":to,"from":n,"size":names[n],"action":"replace" if e else "add","old":{"size":s.st_size,"mtime":s.st_mtime_ns} if e else None})
    fit=compat.check(root,game,file=file);over=[{"id":i["id"],"title":i["title"]} for i in _all(root) if i["state"]=="installed" and i["folder"]==d["folder"] and {x["path"].casefold() for x in i["rows"]}&seen]
    code=digest_object({"game":game,"folder":d["folder"],"file":r["sha256"],"rows":rows});new=sum(x["size"] for x in rows);old=sum(x["old"]["size"] for x in rows if x["old"])
    return {"game":game,"title":d["title"],"folder":d["folder"],"file":file,"name":p.name,"way":pick["id"],"why":pick["why"],"ways":[{"id":w["id"],"why":w["why"],"files":len(w["map"]),"into":_where(w["map"].values())} for w in found],
        "rows":rows[:500],"files":len(rows),"add":sum(x["action"]=="add" for x in rows),"replace":sum(x["action"]=="replace" for x in rows),"left_out":len(names)-len(rows),"programs":sum(x["path"].casefold().endswith((".dll",".exe",".asi",".jar",".bat",".cmd",".ps1",".so")) for x in rows),"bytes":new,"backup_bytes":old,"over":over,"warnings":[x for x in fit["rows"] if x["fits"] is False],"code":code,"_rows":rows}
def _where(paths):
    paths=list(paths);v=os.path.commonpath([str(PurePosixPath(x).parent) for x in paths]) if paths else "";return "" if v=="." else v.replace("\\","/")

# ---- records

def _path(root,ident,rel="install.json"):
    if not isinstance(ident,str) or not IDENT.fullmatch(ident):raise ValueError("Invalid installation")
    return _inside(root,f"{FOLDER}/{ident}/{rel}")[1]
def load(root,ident):
    p=_path(root,ident)
    if not p.is_file():raise ValueError("Unknown installation")
    d=load_object(p,16*MIB)
    if d.get("schema_version")!=1 or d.get("id")!=ident:raise ValueError("The record of this installation is damaged")
    return d
def _save(root,d):artifacts._make(root,_path(root,d["id"]).parent);stores._write(root,_path(root,d["id"]),d)
def _all(root):
    base=_inside(root,FOLDER)[1];out=[]
    for p in sorted(base.iterdir()) if base.is_dir() else []:
        if IDENT.fullmatch(p.name) and not is_link(p):
            with contextlib.suppress(OSError,ValueError):out.append(load(root,p.name))
    return sorted(out,key=lambda d:d["n"])
def listing(root,game=None):
    """Newest first. One that says running and is not run by this engine was cut off; it can be taken back."""
    root=_root(root);return {"installs":[{**{k:d[k] for k in ("id","game","game_title","file","title","at","state","problem","removed")},"files":len(d["rows"]),"replaced":sum(r["action"]=="replace" for r in d["rows"]),"bytes":sum(r["size"] for r in d["rows"]),"backup_bytes":sum({r["old"]["sha256"]:r["old"]["size"] for r in d["rows"] if r["old"] and r["old"].get("sha256")}.values())} for d in reversed(_all(root)) if game in (None,d["game"])]}

# ---- the steps. All of them work on any folder, so that the trial uses the same code as the game.

class Stopped(Exception):pass
def _copy(source,to,tell=None,stop=None):
    """Copy to a new file that is complete on the disk. Returns its SHA-256."""
    h=hashlib.sha256()
    with source as a,open(to,"xb") as b:
        while x:=a.read(MIB):
            if stop and stop():raise Stopped()
            b.write(x);h.update(x);tell and tell(len(x))
        b.flush();os.fsync(b.fileno())
    return h.hexdigest()
def _sha(p):
    return stream_hash(p)["sha256"] if os.path.lexists(p) else None
def _part(d,at):return at.with_name(f".{d['id']}.part")
def _guard(base,rel):
    """Each folder on the way is a real one, also when it changed since the list was made."""
    at=base
    for x in PurePosixPath(rel).parts[:-1]:
        at=at/x
        if is_link(at):raise ValueError("The game has a link where this mod would write")
    if is_link(base/rel):raise ValueError("The game has a link where this mod would write")
    return base/rel
def _put(d,base,new,tell=None,stop=None):
    for r in d["rows"]:
        if stop and stop():raise Stopped()
        at=_guard(base,r["path"]);at.parent.mkdir(parents=True,exist_ok=True);now=_sha(at)
        if now!=(r["old"]["sha256"] if r["old"] else None):raise ValueError(f"The game changed while the mod went in: {r['path']}"[:300])
        part=_part(d,at)
        try:
            if _copy((new/r["sha256"]).open("rb"),part,tell)!=r["sha256"]:raise ValueError("A file was damaged on its way into the game")
            patient(os.replace,part,at)
        finally:part.unlink(missing_ok=True)
def _look(d,base):
    """What is at each place now: new (of the mod), old (as before), gone, or other (somebody changed it)."""
    out=[]
    for r in d["rows"]:
        at=_guard(base,r["path"]);now=None
        if at.is_file():
            size=at.stat().st_size;now=_sha(at) if size in (r["size"],r["old"] and r["old"]["size"]) else "other"
        out.append("new" if now is not None and now==r["sha256"] else ("old" if r["old"] else "gone") if now==(r["old"]["sha256"] if r["old"] else None) else "gone" if now is None else "other")
    return out
def _take(d,base,backup,kept=None,tell=None):
    """Back to what was there before. kept: where changed files go if they must make room; None leaves them where they are."""
    state=_look(d,base);left=[];need={r["old"]["sha256"] for r,s in zip(d["rows"],state) if r["old"] and s in ("new","gone","other")}
    for h in need:
        if _sha(backup/h)!=h:raise ValueError("The backup of a file is missing or damaged. Nothing was changed; the store can repair the game")
    for r,s in list(zip(d["rows"],state))[::-1]:
        at=_guard(base,r["path"]);tell and tell(r["size"]);_part(d,at).unlink(missing_ok=True)
        if s=="old" or s=="gone" and not r["old"]:continue
        if s=="other":
            if kept is None:left.append(r["path"]);continue
            to=kept/r["path"];to.parent.mkdir(parents=True,exist_ok=True)
            if not to.exists():_copy(at.open("rb"),to)
        if r["old"]:
            part=_part(d,at);at.parent.mkdir(parents=True,exist_ok=True)
            try:
                if _copy((backup/r["old"]["sha256"]).open("rb"),part)!=r["old"]["sha256"]:raise ValueError("A file was damaged on its way into the game")
                patient(os.replace,part,at)
            finally:part.unlink(missing_ok=True)
        else:patient(os.unlink,at)
    for x in sorted(d["folders"],key=len,reverse=True):
        with contextlib.suppress(OSError):(base/x).rmdir()  # only the ones that the mod brought, and only if empty
    return left
def _trial(d,new,backup,work):
    """Forwards and backwards with the real files in a folder that is thrown away. The files of the game are only linked or copied there."""
    base=work/"game";base.mkdir()
    for r in d["rows"]:
        if r["old"]:
            at=base/r["path"];at.parent.mkdir(parents=True,exist_ok=True)
            try:os.link(backup/r["old"]["sha256"],at)
            except OSError:shutil.copyfile(backup/r["old"]["sha256"],at)
    have=lambda:{p.relative_to(base).as_posix():_sha(p) for p in base.rglob("*") if p.is_file()};before=have();_put(d,base,new)
    if {r["path"]:r["sha256"] for r in d["rows"]}!=have():raise ValueError("The trial in a copy did not give the expected files. The game was not touched")
    if _take(d,base,backup) or have()!=before:raise ValueError("The trial in a copy could not be taken back. The game was not touched")

def _free(folder,exe):
    """The game does not run and its folder takes files. Neither is changed: the test file is empty and goes at once."""
    t=folder/f".rf-{uuid.uuid4().hex}"
    try:t.touch(exist_ok=False);t.unlink()
    except OSError:raise ValueError("The folder of this game cannot be written. The store may protect it, or it needs an administrator") from None
    if exe and (folder/exe).is_file():
        try:(folder/exe).open("r+b").close()
        except OSError as e:
            if isinstance(e,PermissionError) or e.errno==errno.ETXTBSY:raise ValueError("The game seems to be running. Close it first") from None
            raise

def apply(root,game,file,code,way=None,into=None,*,authorized,stop=None,tell=lambda **k:None,count=lambda n:None):
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);p=plan(root,game,file,way,into)
    if p["code"]!=code:raise ValueError("The list changed since it was approved. Look at it again")
    past=_all(root)
    if len(past)>=MOST_INSTALLS:raise ValueError("Too many installations are kept in this project")
    r,mod=_artifact(root,file);base=Path(p["folder"]);exe=games.load(root,game)["exe"];_free(base,exe);rows=p.pop("_rows")
    if os.name=="nt" and any(len(str(base/x["path"]))>220 for x in rows):raise ValueError("A path would be too long for Windows. Nothing was changed")
    if shutil.disk_usage(root).free<p["bytes"]+p["backup_bytes"]+SPARE or shutil.disk_usage(base).free<p["bytes"]+SPARE:raise ValueError("Not enough free disk space to install this mod with a backup")
    d={"schema_version":1,"id":"I-"+uuid.uuid4().hex[:16],"n":past[-1]["n"]+1 if past else 1,"game":game,"game_title":p["title"],"folder":p["folder"],"file":file,"sha256":r["sha256"],"title":mod.name,"at":int(time.time()),"state":"preparing","problem":None,"removed":None,"way":p["way"],"rows":[{**x,"sha256":None} for x in rows],"folders":[]}
    place=Place(base);here=_path(root,d["id"]).parent;new,backup,trial=here/"new",here/"backup",here/"trial";artifacts._make(root,new);artifacts._make(root,backup);n=0
    def step(k):
        nonlocal n
        n+=k;count(n)
    try:
        _save(root,d);tell(step="unpack")
        if stream_hash(mod)["sha256"]!=r["sha256"]:raise ValueError("The file of the mod changed; record it again")
        with zipfile.ZipFile(mod) if mod.suffix.lower()==".zip" else contextlib.nullcontext() as z:
            for x in d["rows"]:
                t=here/"part"
                try:
                    h=_copy(z.open(x["from"]) if z and x["from"] else mod.open("rb"),t,step,stop)
                    if t.stat().st_size!=x["size"]:raise ValueError("A ZIP holds something else than it says")
                    os.replace(t,new/h);x["sha256"]=h
                finally:t.unlink(missing_ok=True)
        tell(step="backup")
        for x in d["rows"]:
            if not x["old"]:continue
            at=_guard(base,x["path"]);s=at.stat();t=here/"part"
            try:
                h=_copy(at.open("rb"),t,step,stop)
                if (s.st_size,s.st_mtime_ns)!=(x["old"]["size"],x["old"]["mtime"]) or _sha(t)!=h or _sha(at)!=h:raise ValueError("The game changed since the list was made. Look at it again")
                os.replace(t,backup/h);x["old"]["sha256"]=h
            finally:t.unlink(missing_ok=True)
        folders=set()
        for x in d["rows"]:
            for up in list(PurePosixPath(x["path"]).parents)[:-1]:
                if place.find(up.as_posix())[1] is None:folders.add(up.as_posix())
        d["folders"]=sorted(folders);tell(step="trial");artifacts._make(root,trial)
        try:_trial(d,new,backup,trial)
        finally:shutil.rmtree(trial,ignore_errors=True)
        if stop and stop():raise Stopped()
        # From here on the record is enough to go back, also after a crash.
        _free(base,exe);d["state"]="running";_save(root,d);tell(step="install")
        _put(d,base,new,step,stop)
        if set(_look(d,base))!={"new"}:raise ValueError("The game does not have the files that were written")
        d["state"]="installed";_save(root,d);shutil.rmtree(new,ignore_errors=True)
        return {"install":d["id"],"files":len(d["rows"]),"backup":sum(x["action"]=="replace" for x in d["rows"])}
    except BaseException as e:
        stopped=isinstance(e,Stopped)
        if d["state"]=="running":
            tell(step="back")
            try:
                left=_take(d,base,backup);d["state"]="partly" if left else "undone"
            except (OSError,ValueError) as again:d.update(state="cut_off",problem=str(again)[:300]);_save(root,d);bad=ValueError("The mod could not go in, and not everything could be taken back. Take it out again from the list");bad.loud=True;raise bad from e
        else:d["state"]="undone"
        shutil.rmtree(new,ignore_errors=True);d["problem"]="stopped" if stopped else str(e)[:300] if isinstance(e,(ValueError,OSError)) else type(e).__name__;_save(root,d)
        if stopped:return {"state":"stopped"}
        raise

def check(root,ident):
    """Compare the game with the list. Nothing is changed."""
    d=load(_root(root),ident);base=Path(d["folder"])
    if d["state"]=="preparing" or not base.is_dir():return {"id":ident,"state":d["state"],"here":base.is_dir(),"counts":{},"changed":[]}
    s=_look(d,base);return {"id":ident,"state":d["state"],"here":True,"counts":{k:s.count(k) for k in ("new","old","gone","other")},"changed":[{"path":r["path"],"is":x} for r,x in zip(d["rows"],s) if x!="new"][:200]}
def undo(root,ident,changed="keep",*,authorized,tell=lambda **k:None,count=lambda n:None):
    """Take a mod out. changed: what happens with files that somebody changed since: keep, or restore (they are saved in the project first)."""
    if not authorized:raise ValueError("Explicit authorization required")
    if changed not in ("keep","restore"):raise ValueError("Unknown choice")
    root=_root(root);d=load(root,ident);base=Path(d["folder"])
    if d["state"]=="preparing":
        for x in ("new","trial"):shutil.rmtree(_path(root,ident).parent/x,ignore_errors=True)
        d["state"]="undone";_save(root,d);return {"install":ident,"left":0}  # the game was never touched
    if d["state"] in ("removed","undone"):raise ValueError("This mod was taken out already")
    if is_link(base) or not base.is_dir():raise ValueError("The folder of this game is not there now")
    mine={r["path"].casefold() for r in d["rows"]};later=[x["title"] for x in _all(root) if x["id"]!=ident and x["state"] in ("installed","running","cut_off") and x["folder"]==d["folder"] and x["n"]>d["n"] and {r["path"].casefold() for r in x["rows"]}&mine]
    if later:raise ValueError("Another mod was installed over this one. Take it out first: "+", ".join(later)[:200])
    g=None
    with contextlib.suppress(ValueError):g=games.load(root,d["game"])
    _free(base,g and g["exe"]);tell(step="back");n=0
    def step(k):
        nonlocal n
        n+=k;count(n)
    left=_take(d,base,_path(root,ident).parent/"backup",_path(root,ident).parent/"kept" if changed=="restore" else None,step);d.update(state="partly" if left else "removed",removed=int(time.time()),problem=None);_save(root,d);shutil.rmtree(_path(root,ident).parent/"new",ignore_errors=True)
    return {"install":ident,"left":len(left)}
def forget(root,ident,*,authorized):
    """Delete the record and the backup of a mod that is no longer in the game."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);d=load(root,ident)
    if d["state"] not in ("removed","undone"):raise ValueError("The backup is still needed: take the mod out first")
    shutil.rmtree(_path(root,ident).parent);return {}
def blocks(root,game):
    """Titles of the mods that are in this game, so that its record is not lost while they are."""
    return [d["title"] for d in _all(root) if d["game"]==game and d["state"] in ("installed","running","cut_off","partly")]
