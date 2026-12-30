"""What is wrong with a mod, and whether it is better afterwards.

    look(root,game,...)     one check of a mod against the linked game: a file of the project, or a mod that was installed here
    start(root,game,...)    the same, kept as the state before a repair
    again(root,ident,...)   after a change: what is solved, what is still there, what is new
    frames(root,ident,...)  captures of PresentMon before and after, for speed

    PROJECT/private/repairs/P-…/repair.json

The change itself is made with what is there already: a newer file from the library, the team of agents and the compiler, the
installation with a backup. Here everything is only read: names and signatures in the files, the list of an installation, and the
log of the mod loader. Nothing is run. That nothing was found is no proof that a mod works; only the game shows that."""
import contextlib
import re
import tempfile
import time
import uuid
import zipfile
from pathlib import Path,PurePosixPath
from . import artifacts,bepinex,compat,diagnostics,dotnet_links,games,modinstall,projects,stores
from .artifacts import _inside
from .dotnet_metadata import NotManaged
from .evidence import digest_bytes,is_link,load_object
from .largefiles import MIB

FOLDER="private/repairs";IDENT=re.compile("P-[0-9a-f]{16}")
MOST_DLLS=60;MOST_DLL=64*MIB;MOST_ALL=512*MIB;MOST_OTHERS=200;MOST_ROWS=80;MOST_LOG=4*MIB;MOST_REPAIRS=200
# Where a loader takes a library from, first the game itself.
_PLACES=[re.compile(x,re.I) for x in (r"(^|/)[^/]+_Data/Managed/[^/]+\.dll$",r"^BepInEx/(interop|unhollowed)/[^/]+\.dll$",r"^MelonLoader/(Il2CppAssemblies|Managed)/[^/]+\.dll$",r"^BepInEx/core/[^/]+\.dll$",r"^MelonLoader/(net\d+/)?[^/]+\.dll$",r"^dotnet/[^/]+\.dll$",r"^(BepInEx/(plugins|patchers)|Mods|Plugins|UserLibs)/.+\.dll$")]
_FRAME={"Update","LateUpdate","FixedUpdate","OnGUI"};_UNITY={"UnityEngine.MonoBehaviour","BepInEx.BaseUnityPlugin"}
_BEPINEX=re.compile(r"^\[(?P<level>Fatal|Error|Warning|Message|Info|Debug)\s*:\s*(?P<source>[^\]]*)\] ?(?P<text>.*)$")
_MELON=re.compile(r"^\[\d\d:\d\d:\d\d\.\d+\] ?(?P<marks>(?:\[[^\]]*\] ?)*)(?P<text>.*)$")
LEVELS=("bad","warn","info")
BAD={"library","type","method","field","method_changed","field_changed","patch_type","patch_method","loader","needs","architecture","edition","file_gone","log_error"}
WARN={"version","replaced_back","file_other","twice","unread","log_warning"}

def _row(kind,*about,**more):return {"key":"|".join(str(x or "") for x in (kind,*about)),"kind":kind,"level":"bad" if kind in BAD else "warn" if kind in WARN else "info",**more}

# ---- the parts of a check

def _own(root,file,at,t):
    """(name in the mod, path) of its libraries. Those of a ZIP are read in a folder that is thrown away."""
    if at.suffix.lower()==".dll":return [(at.name,at)]
    out=[];total=0
    with zipfile.ZipFile(at) as z:
        for i in z.infolist():
            if not i.filename.casefold().endswith(".dll") or i.file_size>MOST_DLL or total+i.file_size>MOST_ALL or len(out)>=MOST_DLLS:continue
            total+=i.file_size;p=Path(t)/f"{len(out)}.dll"
            with z.open(i) as g,p.open("wb") as f:f.write(g.read(MOST_DLL+1))
            out.append((i.filename,p))
    return out
def _world(root,game,base,own):
    """The libraries that the mod meets, and the paths of the other mods."""
    paths={PurePosixPath(n).stem:p for n,p in own};rows=[]
    with games._db(root,game) as c:
        for (n,) in c.execute("SELECT path FROM files WHERE ext='.dll' ORDER BY path"):
            k=next((i for i,r in enumerate(_PLACES) if r.search(n)),None)
            if k is not None:rows.append((k,n))
    mine={p for _,p in own};low={x.casefold() for x in paths}
    for _,n in sorted(rows,key=lambda x:x[0]):
        s=PurePosixPath(n).stem
        if s.casefold() not in low and not any(is_link(base.joinpath(*n.split("/")[:i+1])) for i in range(n.count("/")+1)):low.add(s.casefold());paths[s]=base/n
    return dotnet_links.World(paths),[n for k,n in rows if k==len(_PLACES)-1 and base/n not in mine]
def _derives(world,l,i,wanted):
    for _ in range(40):
        up=l.parents(i)[:1]
        if not up:return False
        n=l.named(*up[0])
        if n is None:return False
        if n[1] in wanted:return True
        at=(l,l.types.get(n[1])) if n[0] is None else world.find(*n)
        if not at or not at[1]:return False
        l,i=at
    return False
def _target(world,libraries,p):
    """The place of a patch: (library, row) of its class, None if it is gone, False if that cannot be said."""
    name=p["type"].replace("+","/");sure=bool(libraries)
    for lib in libraries:
        at=world.find(lib,name)
        if at:return at
        if at is False:sure=False
    return None if sure else False
def _code(world,name,path,out,seen):
    """Findings in one library of the mod. Returns its plugins and patches, or None."""
    try:l=dotnet_links.Library(path)
    except NotManaged:return None
    except (ValueError,OSError) as e:out.append(_row("unread",name,file=name,why=str(e)[:200]));return None
    try:r=dotnet_links.check(l,world)
    except ValueError as e:out.append(_row("unread",name,file=name,why=str(e)[:200]));return None
    seen["used"]+=r["used"];seen["open"]+=r["open"];seen["libraries"]+=1
    for x in r["libraries"]:out.append(_row("unread",x["name"],file=x["name"],why=x["unread"]) if x["unread"] else _row("library",x["name"],file=name,name=x["name"],version=x["version"]))
    for x in r["missing"]:out.append(_row(x["what"],x["library"],x["type"],x["member"],x.get("wants"),file=name,**{k:v for k,v in x.items() if k!="what"}))
    try:b=bepinex.read(path)
    except (ValueError,OSError):b={"plugins":[],"patches":[]}
    libraries=[x["name"] for x in l.a.references() if not dotnet_links.framework(x["name"])];every=[]
    for p in b["patches"]:
        if not p["type"]:continue
        at=_target(world,libraries,p);p["at"]=bool(at)
        if at is None:out.append(_row("patch_type",p["type"],file=name,type=p["type"],member=p["method"],by=p["class"]))
        elif at and p["method"]:
            found=[world.member(*at,x+p["method"]) for x in ("","get_","set_")]
            if not any(found) and None not in found:out.append(_row("patch_method",p["type"],p["method"],file=name,type=p["type"],member=p["method"],by=p["class"]))
            elif p["method"] in _FRAME:every.append(f"{p['type']}.{p['method']} ({p['class']})")
    for n,i in l.types.items():
        hit=_FRAME&set(l.members(i))
        if hit and _derives(world,l,i,_UNITY):every+=[f"{n}.{x}" for x in sorted(hit)]
    if every:out.append(_row("each_frame",name,file=name,names=every[:20],count=len(every)))
    return {**b,"name":l.name,"spaces":{n.rsplit(".",1)[0] for n in l.types if "." in n and "/" not in n and not n.startswith(("System.","Microsoft."))}}
def _others(base,names,mine):
    """Other mods that change the same method. That can be fine; it is where two mods disagree most often."""
    want={(p["type"].replace("+","/"),p["method"]) for b in mine for p in b["patches"] if p["type"] and p["method"]};out={}
    for n in names[:MOST_OTHERS] if want else ():
        try:b=bepinex.read(base/n)
        except (ValueError,OSError):continue
        for p in b["patches"]:
            k=((p["type"] or "").replace("+","/"),p["method"])
            if k in want:out.setdefault((k,n),b["plugins"][0]["name"] if b["plugins"] else PurePosixPath(n).name)
    return [_row("same_method",*k,who,type=k[0],member=k[1],who=who,file=n) for (k,n),who in sorted(out.items())]
def _log(base,words,names):
    """Errors and warnings of the loader about this mod, from the last time the game ran with it."""
    for rel in ("BepInEx/LogOutput.log","MelonLoader/Latest.log"):
        p=base/rel
        if p.is_file() and not is_link(p) and not is_link(p.parent):break
    else:return None,[]
    size=p.stat().st_size
    with p.open("rb") as f:
        if size>MOST_LOG:f.seek(size-MOST_LOG)
        lines=f.read(MOST_LOG).decode("utf-8","replace").splitlines()
    entries=[];melon=rel.startswith("Melon")
    for line in lines:
        m=(_MELON if melon else _BEPINEX).match(line)
        if not m:
            if entries and len(entries[-1][2])<40:entries[-1][2].append(line)
            continue
        if melon:
            marks=re.findall(r"\[([^\]]*)\]",m["marks"]);level=next((x for x in marks if x.upper() in ("ERROR","WARNING")),"");entries.append(["error" if level.upper()=="ERROR" else "warning" if level else "",next((x for x in marks if x!=level),""),[m["text"]]])
        else:entries.append([{"Fatal":"error","Error":"error","Warning":"warning"}.get(m["level"],""),m["source"].strip(),[m["text"]]])
    found={};names={x.casefold() for x in names if x};words=[re.compile(r"(?<![\w.])"+re.escape(w)+(r"(?!\w)" if len(w)>3 else r"\.\w")) for w in words if w and len(w)>2]  # a short word only as the beginning of a name in code
    for level,source,text in entries:
        whole="\n".join(text)
        if not level or not (source.casefold() in names or any(w.search(whole) for w in words)):continue
        same=re.sub(r"0x[0-9a-fA-F]+|\d+","#",text[0])[:300];x=found.setdefault((level,source,same),{"text":diagnostics.clean(whole)[:900],"count":0});x["count"]+=1
    return {"file":rel,"at":int(p.stat().st_mtime),"cut":size>MOST_LOG},[_row("log_"+l,s,digest_bytes(t.encode())[:16],source=s,**x) for (l,s,t),x in list(found.items())[:30]]

# ---- one check

def look(root,game,*,file=None,install=None):
    """Everything that can be read about a mod in this game. A mod of the project is compared as if it were in the game."""
    if (file is None)==(install is None):raise ValueError("Name one mod")
    root=projects._root(root);d=games.load(root,game);base=Path(d["folder"]);out=[];seen={"libraries":0,"used":0,"open":0}
    if not d["profile"]:raise ValueError("The files of this game are not indexed yet")
    if not base.is_dir():raise ValueError("The folder of this game is not there now")
    with tempfile.TemporaryDirectory(prefix="rf-repair-") as t:
        if install:
            i=modinstall.load(root,install)
            if i["game"]!=game or i["state"]!="installed":raise ValueError("This mod is not in the game now")
            title=i["title"];sha=None;file=i["file"];own=[(r["path"],base/r["path"]) for r in i["rows"] if r["path"].casefold().endswith(".dll") and (base/r["path"]).is_file() and not is_link(base/r["path"])][:MOST_DLLS]
            for x in modinstall.check(root,install)["changed"]:out.append(_row({"gone":"file_gone","old":"replaced_back"}.get(x["is"],"file_other"),x["path"],file=x["path"]))
        r=next((x for x in artifacts._load(root)["items"] if x["id"]==file),None);at=_inside(root,r["path"])[1] if r else None
        if not install:
            if r is None:raise ValueError("Unknown file")
            if not at.is_file():raise ValueError("A mod is not on this computer now")
            if at.suffix.lower() not in (".dll",".zip",".jar"):raise ValueError("A check takes a .dll, .zip or .jar file of a mod")
            title=at.name;sha=r["sha256"]
            try:own=_own(root,file,at,t)
            except (zipfile.BadZipFile,RuntimeError,NotImplementedError):raise ValueError("This package is damaged or protected with a password") from None
        world,others=_world(root,game,base,own);mine=[b for n,p in own if (b:=_code(world,n,p,out,seen))]
        if at and at.is_file():
            with contextlib.suppress(ValueError,OSError):out+=[_row(x["what"],x.get("mod") if isinstance(x.get("mod"),str) else None,**{k:v for k,v in x.items() if k in ("mod","game","of","says","files","count","reasons","ours")}) for x in compat.check(root,game,file=file)["rows"] if x["fits"] is False and x["what"]!="test"]
        guids={p["guid"] for b in mine for p in b["plugins"]};inside={n.casefold() for n,_ in own} if install else set();there=[p for p in d["profile"].get("plugins",[]) if p["guid"] in guids and p["file"].casefold() not in inside]
        for p in there:out.append(_row("twice" if install else "there",p["guid"],guid=p["guid"],version=p["version"],file=p["file"]))
        own_there={p["file"] for p in there};out+=_others(base,[n for n in others if n not in own_there],mine);log=None
        if install or there:log,rows=_log(base,{*guids,*(b["name"] for b in mine),*(s for b in mine for s in b["spaces"])},{p["name"] for b in mine for p in b["plugins"]});out+=rows
    # The same thing can be found in two libraries of one mod.
    rows=sorted({x["key"]:x for x in reversed(out)}.values(),key=lambda x:(LEVELS.index(x["level"]),x["key"]));n={k:sum(x["level"]==k for x in rows) for k in LEVELS}
    return {"at":int(time.time()),"title":title,"file":file if r else None,"install":install,"sha256":sha,"game":compat._mark(d),"counts":n,"rows":rows[:MOST_ROWS],"more":max(0,len(rows)-MOST_ROWS),"keys":[x["key"] for x in rows],"read":seen,"log":log,"scope":"Names, signatures, the installation and the log of the loader were read. Nothing was run. That nothing was found is no proof that the mod works."}
def compare(before,after):
    """Solved, still there, and new. An entry of a log is only solved if the game ran since."""
    a=set(before["keys"]);b=set(after["keys"]);new=bool(after["log"]) and after["log"]["at"]>(before["log"] or {"at":0})["at"];logged=lambda k:k.startswith("log_");by={x["key"]:x for x in before["rows"]};level=lambda k:by.get(k,{}).get("level","bad")
    gone=[k for k in before["keys"] if k not in b and level(k)!="info"]
    return {"solved":[k for k in gone if not logged(k) or new],"unsure":[k for k in gone if logged(k) and not new],"still":[k for k in before["keys"] if k in b and level(k)!="info"],"new":[x["key"] for x in after["rows"] if x["key"] not in a and x["level"]!="info"]}

# ---- a repair that is kept

def _path(root,ident):
    if not isinstance(ident,str) or not IDENT.fullmatch(ident):raise ValueError("Invalid repair")
    return _inside(root,f"{FOLDER}/{ident}/repair.json")[1]
def load(root,ident):
    p=_path(root,ident)
    if not p.is_file():raise ValueError("Unknown repair")
    d=load_object(p,16*MIB)
    if d.get("schema_version")!=1 or d.get("id")!=ident:raise ValueError("The record of this repair is damaged")
    return d
def _save(root,d):d["updated"]=int(time.time());stores._write(root,_path(root,d["id"]),d)
def listing(root):
    base=_inside(projects._root(root),FOLDER)[1];out=[]
    for p in base.iterdir() if base.is_dir() else []:
        if IDENT.fullmatch(p.name) and not is_link(p):
            with contextlib.suppress(OSError,ValueError,KeyError):d=load(root,p.name);out.append({**{k:d[k] for k in ("id","game","game_title","title","created","updated","work")},"before":d["before"]["counts"],"after":d["after"] and d["after"]["counts"]})
    return {"repairs":sorted(out,key=lambda d:-d["updated"])}
def show(root,ident):
    d=load(projects._root(root),ident)
    return {**d,"result":compare(d["before"],d["after"]) if d["after"] else None}
def start(root,game,*,file=None,install=None):
    root=projects._root(root)
    if len(listing(root)["repairs"])>=MOST_REPAIRS:raise ValueError("Too many repairs in this project. Remove old ones first")
    r=look(root,game,file=file,install=install);now=int(time.time());d={"schema_version":1,"id":"P-"+uuid.uuid4().hex[:16],"game":game,"game_title":games.load(root,game)["title"],"title":r["title"],"before":r,"after":None,"work":None,"frames":None,"created":now}
    with projects._lock(root):_save(root,d)
    return show(root,d["id"])
def again(root,ident,*,file=None,install=None):
    """The same check after a change. Without a name: the same mod once more."""
    root=projects._root(root);d=load(root,ident);b=d["after"] or d["before"]
    if file is None and install is None:file,install=(None,b["install"]) if b["install"] else (b["file"],None)
    r=look(root,d["game"],file=file,install=install)
    with projects._lock(root):d=load(root,ident);d["after"]=r;_save(root,d)
    return show(root,ident)
def work(root,ident,name):
    """The work of the workshop in which agents change this mod."""
    from .workshop import IDENT as W
    if not W.fullmatch(name):raise ValueError("Invalid work")
    root=projects._root(root)
    with projects._lock(root):d=load(root,ident);d["work"]=name;_save(root,d)
    return show(root,ident)
def captures(root,before,after):
    """Captures of the project from the same scene, without and with a change. The files are read, and only the numbers are kept."""
    from . import presentmon
    root=projects._root(root);have={r["id"]:r for r in artifacts._load(root)["items"]};sides=[]
    for side in (before,after):
        if set(side)-set(have):raise ValueError("Unknown file")
        paths=[_inside(root,have[i]["path"])[1] for i in dict.fromkeys(side)]
        if any(not p.is_file() for p in paths):raise ValueError("A capture is not on this computer now")
        sides.append(paths)
    if set(before)&set(after):raise ValueError("A capture can only stand on one side")
    return {**presentmon.compare(*sides),"files":{"before":list(before),"after":list(after)},"at":int(time.time())}
def frames(root,ident,before,after):
    root=projects._root(root);r=captures(root,before,after)
    with projects._lock(root):d=load(root,ident);d["frames"]=r;_save(root,d)
    return show(root,ident)
def forget(root,ident,*,authorized):
    """Delete the record of a repair. The mod, the game, the work and the captures stay."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=projects._root(root)
    with projects._lock(root):
        load(root,ident);p=_path(root,ident);p.unlink()
        with contextlib.suppress(OSError):p.parent.rmdir()
    return {}
