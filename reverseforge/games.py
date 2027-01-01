"""An installed game that belongs to a project without being copied.

    PROJECT/private/games/G-…/game.json      where it is, what it is, which version, and what the person corrected
    PROJECT/private/games/G-…/index.sqlite   its files: size, time, kind and, for programs and texts, SHA-256 and headers

The folder of the game is only read. The index is made here, and only new or changed files are read again. A file comes into the
project only when the person or an approved work asks for it by name; then it is a copy, and work happens on the copy.
"""
import contextlib
import json
import os
import re
import sqlite3
import struct
import threading
import time
import uuid
from contextlib import closing
from pathlib import Path,PurePosixPath
from . import diagnostics,editions,engine_profile,gamefind,projects,stores,survey
from .artifacts import _inside
from .evidence import is_link,load_object,patient
from .largefiles import MIB

FOLDER="private/games";IDENT=re.compile("G-[0-9a-f]{16}")
MOST=400000;DEEP=20;MOST_GAMES=20
MOST_PROGRAM=1024*MIB;MOST_TEXT=2*MIB
MOST_TAKEN=40;MOST_TAKEN_BYTES=2048*MIB  # in one request
SCHEMA="""CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY,size INTEGER NOT NULL,mtime INTEGER NOT NULL,kind TEXT NOT NULL,ext TEXT NOT NULL,sha TEXT,facts TEXT,seen INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS by_kind ON files(kind,size)"""
# Which library a program loads says more about its graphics than the name of a file next to it.
APIS={"d3d8.dll":"Direct3D 8","d3d9.dll":"Direct3D 9","d3d10.dll":"Direct3D 10","d3d10_1.dll":"Direct3D 10","d3d11.dll":"Direct3D 11","d3d12.dll":"Direct3D 12","vulkan-1.dll":"Vulkan","opengl32.dll":"OpenGL"}
RULES=2  # raise it when the same files are understood better now; an older profile is then made again from the index
MOST_NAMED=256*MIB  # of one program, for the names of libraries that it loads later
# Folders where a loader or a person puts things. What is there did not come with the game.
_ADDED=("bepinex/","melonloader/","ue4ss/","mods/","reshade","enbseries/","skse/","f4se/")
_reads=lambda kind,name,size:kind=="program" and size<=MOST_PROGRAM or kind=="code" and size<=MOST_TEXT

def _path(root,ident,name="game.json"):
    if not isinstance(ident,str) or not IDENT.fullmatch(ident):raise ValueError("Invalid game")
    return _inside(root,f"{FOLDER}/{ident}/{name}")[1]
def load(root,ident):
    p=_path(root,ident)
    if not p.is_file():raise ValueError("Unknown game")
    d=load_object(p,MIB)
    if d.get("schema_version")!=1 or d.get("id")!=ident:raise ValueError("The record of this game is damaged")
    return d
def _save(root,d):stores._write(root,_path(root,d["id"]),d)
def _all(root):
    base=_inside(root,FOLDER)[1];out=[];bad=0
    for p in sorted(base.iterdir()) if base.is_dir() else []:
        if not IDENT.fullmatch(p.name) or is_link(p):continue
        try:out.append(load(root,p.name))
        except (OSError,ValueError):bad+=1
    return sorted(out,key=lambda d:(d["title"].casefold(),d["id"])),bad
def only(root,ident=None):
    """The game that is meant. Without an ID there must be exactly one."""
    if ident:return fresh(root,ident)
    rows,_=_all(root)
    if len(rows)!=1:raise ValueError("Several games are linked to this project; name one: "+", ".join(f"{d['id']} {d['title']}" for d in rows)[:400] if rows else "No game is linked to this project")
    return fresh(root,rows[0]["id"])
def version(d):
    """What counts as the version: the word of the person, else a store, else the program. certainty tells which."""
    v=d["found"];own=d["own_version"]
    return {**{k:v[k] for k in ("version","source","certainty","build","newest_build","rows")},**({"version":own,"source":"person","certainty":"person","found":v["version"]} if own else {})}
def view(d):
    here=Path(d["folder"]).is_dir();return {**{k:d[k] for k in ("id","title","folder","exe","store","store_id","updating","linked","checked","changed","profile","given")},"here":here,"version":version(d),"edition":editions.of(d)}

# ---- index

@contextlib.contextmanager
def _db(root,ident,make=False):
    p=_path(root,ident,"index.sqlite")
    if not make and not p.is_file():raise ValueError("The files of this game are not indexed yet")
    with closing(sqlite3.connect(p if make else p.resolve().as_uri()+"?mode=ro",uri=not make,timeout=20)) as c:
        if make:c.executescript(SCHEMA)
        yield c
def _walk(base,stop,skipped):
    stack=[(base,"",0)]
    while stack:
        at,rel,depth=stack.pop()
        try:entries=list(os.scandir(at))
        except OSError:skipped["closed"]+=1;continue
        for e in entries:
            if stop.is_set():return
            try:
                name=rel+e.name
                if is_link(e) or not name.isprintable() or "\\" in name or ":" in name or len(name)>400:skipped["names"]+=1;continue
                if e.is_dir(follow_symlinks=False):
                    if depth<DEEP:stack.append((e.path,name+"/",depth+1))
                    else:skipped["deep"]+=1
                elif e.is_file(follow_symlinks=False):s=e.stat(follow_symlinks=False);yield name,s.st_size,s.st_mtime_ns
            except OSError:skipped["closed"]+=1
def index(root,ident,stop=None,tell=lambda **k:None):
    """Bring the index up to date. What did not change in size and time is not read again. A stop keeps what is done."""
    stop=stop or threading.Event();d=load(root,ident);base=Path(d["folder"])
    if is_link(base) or not base.is_dir():raise ValueError("The folder of this game is not there now")
    skipped={"closed":0,"names":0,"deep":0};partial=False;n=0;turn=time.time_ns();changes={"new":0,"changed":0,"gone":0,"read":0}
    with _db(root,ident,True) as c:
        known=dict((p,(s,m)) for p,s,m in c.execute("SELECT path,size,mtime FROM files"));first=not known;batch=[]
        def flush():
            c.executemany("INSERT INTO files(path,size,mtime,kind,ext,seen) VALUES(?,?,?,?,?,?) ON CONFLICT(path) DO UPDATE SET seen=excluded.seen,sha=CASE WHEN size=excluded.size AND mtime=excluded.mtime THEN sha END,facts=CASE WHEN size=excluded.size AND mtime=excluded.mtime THEN facts END,size=excluded.size,mtime=excluded.mtime",batch);c.commit();batch.clear()
        for name,size,mtime in _walk(base,stop,skipped):
            if n>=MOST:partial=True;break
            n+=1;old=known.get(name)
            if old is None:changes["new"]+=1
            elif old!=(size,mtime):changes["changed"]+=1
            batch.append((name,size,mtime,survey.kind(name),PurePosixPath(name.casefold()).suffix[:16],turn))
            if len(batch)>=1000:flush();tell(phase="names",done=n,total=None)
        flush()
        if stop.is_set():return {"status":"stopped"}
        # A folder that could not be opened hides its files; they are not gone.
        if not partial and not skipped["closed"]:changes["gone"]=c.execute("DELETE FROM files WHERE seen<>?",(turn,)).rowcount;c.commit()
        todo=[r for r in c.execute("SELECT path,size,kind FROM files WHERE sha IS NULL AND facts IS NULL AND kind IN ('program','code') ORDER BY kind DESC,length(path)") if _reads(r[2],r[0],r[1])];last=time.monotonic()
        for i,(name,size,kind) in enumerate(todo,1):
            if stop.is_set():c.commit();return {"status":"stopped"}
            p=base/name
            try:
                before=p.stat();f,_=survey.facts(p,name,sha=True);after=p.stat()
                if is_link(p) or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):continue  # it is being changed right now
            except OSError as e:f={"problem":type(e).__name__}
            sha=f.pop("sha256",None);f={k:v for k,v in f.items() if k not in ("kind","size") and v not in (None,"unknown")};c.execute("UPDATE files SET sha=?,facts=? WHERE path=?",(sha,json.dumps(f,ensure_ascii=False,separators=(",",":")),name));changes["read"]+=1
            if time.monotonic()-last>0.5:c.commit();last=time.monotonic();tell(phase="reading",done=i,total=len(todo))
        c.commit();profile=_profile(c,d,base)
    profile.update(partial=partial or bool(skipped["deep"]),unreadable=skipped["closed"],skipped=skipped["names"],at=int(time.time()),last=changes if not first else None)
    _again(root,ident,profile);return {"status":"done","files":n,**changes}
def _profile(c,d,base):
    names=[r[0] for r in c.execute("SELECT path FROM files ORDER BY path")];mark=survey.markers(names)
    formats=[{"ext":e,"files":n,"bytes":b} for e,n,b in c.execute("SELECT ext,COUNT(*),SUM(size) FROM files WHERE ext<>'' GROUP BY ext ORDER BY 3 DESC LIMIT 15")]
    kinds={k:{"files":n,"bytes":b} for k,n,b in c.execute("SELECT kind,COUNT(*),SUM(size) FROM files GROUP BY kind")}
    exe=d["exe"] or gamefind.main_program(c.execute("SELECT path,size FROM files WHERE ext='.exe'"));out={"files":len(names),"bytes":sum(k["bytes"] for k in kinds.values()),"kinds":kinds,"formats":formats,"engines":engine_profile.clues(names),**{k:[x["name"] for x in v] for k,v in mark.items()},"exe":exe,"hashed":c.execute("SELECT COUNT(*) FROM files WHERE sha IS NOT NULL").fetchone()[0]}
    from .godot import loader
    with contextlib.suppress(OSError,ValueError):
        if loader(base,exe):out["loaders"].append("Godot Mod Loader")  # it is inside the package of the game, so no name in the folder tells it
    row=c.execute("SELECT facts,sha FROM files WHERE path=?",(exe,)).fetchone() if exe else None;f=json.loads(row[0]) if row and row[0] else {};out.update({k:f.get(k) for k in ("architecture","bits","managed")},exe_sha256=row[1] if row else None)
    from .desktop_route import _pe
    apis={};imports=set();programs=[n for n in dict.fromkeys([exe,*(x for x in names if x.casefold().rsplit("/",1)[-1]=="unityplayer.dll" or x.casefold().endswith("-shipping.exe"))]) if n][:5]
    for n in programs:
        try:
            with (base/n).open("rb") as g:found=_pe(g,(base/n).stat().st_size).get("imports",[]) if g.read(2)==b"MZ" else []
        except (OSError,ValueError,KeyError,IndexError,ArithmeticError,struct.error):continue
        for x in found:
            imports.add(x.casefold())
            if a:=APIS.get(x.casefold()):apis.setdefault(a,n)
    out["technologies"]=_technologies(base,exe,names,programs,imports,any(e["engine"]=="creation" for e in out["engines"]));out["rules"]=RULES
    out["apis"]=[{"name":k,"file":v} for k,v in sorted(apis.items())];out["plugins"]=[p for r in c.execute("SELECT path,facts FROM files WHERE facts LIKE '%\"plugin\"%' LIMIT 500") for p in _plugins(*r)][:300];out["loose_textures"]=c.execute("SELECT COUNT(*) FROM files WHERE kind='image'").fetchone()[0];return out
def _names_in(path,names):
    """Which of these file names are written in a program. A library that is loaded later is named there, not in the list of imports."""
    want={n:(n.casefold().encode(),n.casefold().encode("utf-16-le")) for n in names};keep=max((len(b) for _,b in want.values()),default=0);have=set();tail=b"";left=MOST_NAMED
    with path.open("rb") as f:
        while left>0 and len(have)<len(want) and (raw:=f.read(min(left,8*MIB))):
            left-=len(raw);part=tail+raw.lower();tail=part[-keep:];have|={n for n,v in want.items() if n not in have and any(x in part for x in v)}
    return have
def _technologies(base,exe,names,programs,imports,creation):
    """Graphics libraries and where each comes from: imported or named by the program of the game, brought by a mod, in the place of the one of Windows, or only a file. None of these proves that it is used."""
    own=PurePosixPath(exe).parent.as_posix().casefold() if exe else None;last=lambda n:n.casefold().rsplit("/",1)[-1];rows=[(what,n) for x in survey.markers(names,most=10**9)["graphics"] for what,n in ((x["name"],p) for p in x["paths"])]
    rows+=[(APIS.get(last(n),"DXGI"),n) for n in names if last(n) in (*APIS,"dxgi.dll") and last(n)!="vulkan-1.dll" and PurePosixPath(n).parent.as_posix().casefold()==own];named=set();out={}
    for p in programs:
        try:named|=_names_in(base/p,{last(n) for _,n in rows})
        except OSError:continue
    for what,n in rows:
        low=n.casefold();added=creation and low.startswith("data/") or any("/"+k in "/"+low for k in _ADDED)
        how="mod" if added else "replaces" if (last(n) in APIS or last(n)=="dxgi.dll") and PurePosixPath(n).parent.as_posix().casefold()==own else "imports" if last(n) in imports else "named" if last(n) in named else "file"
        r=out.setdefault((what,how),{"name":what,"how":how,"file":n,"count":0});r["count"]+=1
    for r in list(out.values())[:40]:
        with contextlib.suppress(OSError):
            if v:=(x:=gamefind.pe_version(base/r["file"])).get("file") or x.get("product"):r["version"]=v
    order=("imports","named","replaces","mod","file");return sorted(out.values(),key=lambda r:(order.index(r["how"]),r["name"]))[:40]
def fresh(root,ident):
    """The record of a game. A profile that older rules made is made again from the index; the folder is not listed again."""
    d=load(root,ident);p=d["profile"];base=Path(d["folder"])
    if not p or p.get("rules")==RULES or not base.is_dir():return d
    try:
        with _db(root,ident) as c:new=_profile(c,d,base)
    except (ValueError,OSError,sqlite3.Error):return d
    with projects._lock(root):
        d=load(root,ident)
        if d["profile"] and d["profile"].get("at")==p.get("at"):d["profile"]={**{k:p.get(k) for k in ("partial","unreadable","skipped","at","last")},**new};_save(root,d)
    return d
def _plugins(path,facts):
    f=json.loads(facts).get("plugin") or {};return [{"loader":f.get("loader"),"guid":p["guid"],"name":p["name"],"version":p["version"],"file":path} for p in f.get("plugins",[])]
def _again(root,ident,profile=None):
    """Look at the version again. changed tells that the game is another one than at the last look."""
    d=load(root,ident);names=[]
    if not Path(d["folder"]).is_dir():raise ValueError("The folder of this game is not there now")
    exe=d["exe"] or (profile or {}).get("exe")
    with contextlib.suppress(ValueError,sqlite3.Error),_db(root,ident) as c:names=[r[0] for r in c.execute("SELECT path FROM files WHERE ext IN ('.pck','.unity3d') OR path LIKE '%globalgamemanagers' OR path LIKE '%mainData' ORDER BY length(path) LIMIT 20")]
    g=gamefind.look(d["folder"],authorized=True);v=gamefind.versions(d["folder"],exe,names,g);now=int(time.time())
    with projects._lock(root):
        d=load(root,ident);d["exe"]=d["exe"] or exe
        if profile:d["profile"]=profile
        old=d["mark"] or {};new={"build":v["build"],"version":v["version"],"exe":(d["profile"] or {}).get("exe_sha256")};both=[k for k in new if old.get(k) and new[k] and old[k]!=new[k]]
        if both:d["changed"]={"at":now,"what":both,"before":{k:old[k] for k in both},"now":{k:new[k] for k in both}}
        d.update(found=v,store=g["store"],store_id=g["store_id"],updating=g["updating"],checked=now,mark=new);_save(root,d);return d

def rows(root,ident,*,text=None,kind=None,limit=30,offset=0):
    """Files of the index: all words of text must be in the path. Biggest first within a kind, else by name."""
    where=[];args=[]
    for w in (text or "").split()[:8]:where.append("path LIKE ? ESCAPE '\\'");args.append("%"+re.sub(r"([\\%_])",r"\\\1",w.replace("\\","/"))+"%")
    if kind:where.append("kind=?");args.append(kind)
    sql=" WHERE "+" AND ".join(where) if where else ""
    with _db(root,ident) as c:
        total=c.execute("SELECT COUNT(*) FROM files"+sql,args).fetchone()[0]
        return total,[{"path":p,"bytes":s,"kind":k,**({"sha256":h} if h else {}),**(json.loads(f) if f else {})} for p,s,k,h,f in c.execute("SELECT path,size,kind,sha,facts FROM files"+sql+(" ORDER BY size DESC,path" if kind else " ORDER BY length(path),path")+" LIMIT ? OFFSET ?",[*args,limit,offset])]

# ---- which files a wish needs

_CONFIG=("settings","config","engine.ini","game.ini","input.ini","options","graphics","bepinex.cfg","reshade")
def wanted(root,ident,areas=()):
    """Files that work in these areas usually needs, each with the reason. Names, sizes and headers decide; nothing is copied."""
    d=load(root,ident);p=d["profile"]
    if not p:raise ValueError("The files of this game are not indexed yet")
    areas=set(areas);out={};notes=[];code=not areas or bool(areas-{"textures"})
    with _db(root,ident) as c:
        def take(why,where,args=(),most=10,limit=MOST_PROGRAM):
            for n,s in c.execute(f"SELECT path,size FROM files WHERE size BETWEEN 1 AND ? AND ({where}) ORDER BY size DESC LIMIT ?",(limit,*args,most)):out.setdefault(n,{"name":n,"size":s,"why":why})
        if code:
            if p["exe"]:take("program","path=?",(p["exe"],))
            take("game_code","path LIKE '%/Managed/Assembly-CSharp%.dll' OR path LIKE '%GameAssembly.dll' OR path LIKE '%global-metadata.dat'",most=6)
        if areas&{"bugs","compatibility","performance"}:take("plugins","facts LIKE '%\"plugin\"%'",most=20,limit=64*MIB)
        if areas&{"shaders","graphics","lighting","technology"}:take("shaders","ext IN ('.hlsl','.hlsli','.glsl','.fx','.fxh','.shader','.usf','.ush')",most=20,limit=MOST_TEXT)
        if areas&{"textures","graphics"}:
            take("textures","kind='image'",most=20,limit=128*MIB)
            if not p["loose_textures"]:notes.append("packed_textures")
        if areas&{"graphics","performance","interface","qol","gameplay","technology"}:take("settings","ext IN ('.ini','.cfg','.json','.xml','.toml') AND ("+" OR ".join(["path LIKE ?"]*len(_CONFIG))+")",["%"+x+"%" for x in _CONFIG],most=12,limit=MIB)
    rows_=[];size=0
    for r in out.values():
        if len(rows_)>=MOST_TAKEN or size+r["size"]>MOST_TAKEN_BYTES:notes.append("more");break
        rows_.append(r);size+=r["size"]
    if p["anticheat"]:notes.append("anticheat")
    return {"files":rows_,"bytes":size,"notes":notes}
def take(root,ident,names,*,authorized,by="person",why=""):
    """Copy named files of the game into the project. Only what is in the index can be named."""
    from .workshop import bring
    if not authorized:raise ValueError("Explicit authorization required")
    d=load(root,ident);names=list(dict.fromkeys(names))
    if not 1<=len(names)<=MOST_TAKEN:raise ValueError(f"Take 1 to {MOST_TAKEN} files at a time")
    with _db(root,ident) as c:have={n:s for n in names for s in [(c.execute("SELECT size FROM files WHERE path=?",(n,)).fetchone() or [None])[0]]}
    if lost:=[n for n,s in have.items() if s is None]:raise ValueError("Not in the index of this game: "+", ".join(map(str,lost))[:300])
    if sum(have.values())>MOST_TAKEN_BYTES:raise ValueError("These files are too large together; take fewer")
    r=bring(root,d["folder"],names,authorized=True)
    if by=="agent":
        with projects._lock(root):
            d=load(root,ident);got={f["id"]:{"id":f["id"],"name":f["name"],"at":int(time.time()),"why":" ".join(str(why).split())[:300]} for f in r["files"]};d["given"]=[x for x in d["given"] if x["id"] not in got][-(500-len(got)):]+list(got.values());_save(root,d)
    return r
def given_text(root,file,*,offset=0,max_chars=4000):
    """A part of a text that the person let agents take out of a game."""
    from . import artifacts
    if not any(x["id"]==file for d in _all(root)[0] for x in d["given"]):raise ValueError("Agents may read only files that they got with game_take")
    r=next((x for x in artifacts._load(root)["items"] if x["id"]==file),None);p=_inside(root,r["path"])[1] if r else None
    if p is None or not p.is_file():raise ValueError("This file is not here any more")
    if p.stat().st_size>8*MIB:raise ValueError("Too large to read as text")
    raw=p.read_bytes()
    if raw[:2] in (b"\xff\xfe",b"\xfe\xff"):text=raw.decode("utf-16","replace")
    elif b"\0" in raw[:4096]:raise ValueError("This is no text. Programs are read by jobs: inspect, decompile")
    else:text=raw.decode("utf-8-sig","replace")
    end=offset+max_chars;return {"name":p.name,"chars":len(text),"text":text[offset:end],**({"next_offset":end} if end<len(text) else {})}

# ---- service

class Games:
    """Links and indexes of all projects. One index at a time for each game, in the background."""
    def __init__(self):self.active={};self.failed={};self.lock=threading.RLock();self.closing=False
    def link(self,root,path,*,authorized):
        g=gamefind.look(path,authorized=authorized);same=lambda a:os.path.normcase(os.path.realpath(a))
        base=Path(root).resolve();folder=Path(g["folder"]).resolve()
        if base==folder or base.is_relative_to(folder) or folder.is_relative_to(base):raise ValueError("The project and the game must be in different folders")
        rows_,_=_all(root);old=next((d for d in rows_ if same(d["folder"])==same(g["folder"])),None)
        if old:
            if g["exe"] and g["exe"]!=old["exe"] and Path(path).is_file():
                with projects._lock(root):old={**load(root,old["id"]),"exe":g["exe"]};_save(root,old)
            return view(_again(root,old["id"]))
        if len(rows_)>=MOST_GAMES:raise ValueError(f"At most {MOST_GAMES} games for each project")
        v=gamefind.versions(g["folder"],g["exe"],(),g);now=int(time.time())
        d={"schema_version":1,"id":"G-"+uuid.uuid4().hex[:16],"title":g["title"],"folder":g["folder"],"exe":g["exe"],"store":g["store"],"store_id":g["store_id"],"updating":g["updating"],"linked":now,"checked":now,"found":v,"own_version":None,"mark":None,"changed":None,"profile":None,"given":[]}
        with projects._lock(root):_save(root,d)
        return view(d)
    def list(self,root):rows_,bad=_all(root);work={d["id"]:self._work(root,d["id"]) for d in rows_};return {"games":[{**view(fresh(root,d["id"])),"work":work[d["id"]]} for d in rows_],"damaged":bad}
    def _work(self,root,ident):
        """How far the index is, or why it ended without one."""
        r=self.active.get((str(root),ident));why=self.failed.get((str(root),ident));return dict(r["state"]) if r else {"phase":"failed","problem":why} if why else None
    def show(self,root,ident):
        """The work is asked first. The other way round it could end in between, and the answer would be a finished look without what it found."""
        work=self._work(root,ident);return {**view(load(root,ident)),"work":work}
    def set(self,root,ident,*,title=None,own_version=None,seen=False):
        """The person corrects the name or the version. An empty version goes back to what was found."""
        with projects._lock(root):
            d=load(root,ident)
            if title is not None:d["title"]=gamefind._text(title,120) or d["title"]
            if own_version is not None:d["own_version"]=gamefind._text(own_version,64) or None
            if seen:d["changed"]=None
            _save(root,d)
        return self.show(root,ident)
    def again(self,root,ident):work=self._work(root,ident);return {**view(_again(root,ident)),"work":work}
    def unlink(self,root,ident):
        """Forget the link and its index. The game and the copies in the project stay."""
        import shutil
        with self.lock:
            if (str(root),ident) in self.active:raise ValueError("The files of this game are being indexed. Stop it first")
            load(root,ident)
            from .modinstall import blocks
            if inside:=blocks(root,ident):raise ValueError("Mods of this project are in this game. Take them out first: "+", ".join(inside)[:200])
            at=_path(root,ident).parent;gone=at.with_name(".gone-"+uuid.uuid4().hex)
            with projects._lock(root):patient(os.replace,at,gone)  # an agent may just be reading the index
        shutil.rmtree(gone,ignore_errors=True);return {"status":"forgotten"}
    def start(self,root,ident):
        with self.lock:
            if self.closing:raise ValueError("The window is closing")
            key=(str(root),ident);d=load(root,ident)
            if key in self.active:return {"status":"running"}
            if not Path(d["folder"]).is_dir():raise ValueError("The folder of this game is not there now")
            fd=projects.open_lock(_path(root,ident,"index.lock"))
            if not projects.lock_file(fd,wait=False):os.close(fd);raise ValueError("Another window is indexing this game")
            run={"stop":threading.Event(),"since":int(time.time()),"state":{"phase":"names","done":0,"total":None}};self.active[key]=run
            op=diagnostics.current()
            def work():
                problem=None
                try:
                    with diagnostics.operation("game.index",part="games",task=ident,op=op,expected=(ValueError,OSError)) as seen:index(root,ident,run["stop"],lambda **k:run["state"].update(k));seen.update(files=run["state"].get("done"))
                except (OSError,ValueError,sqlite3.Error) as e:problem=str(e)[:300] if isinstance(e,ValueError) else type(e).__name__
                finally:
                    with self.lock:self.active.pop(key,None);self.failed[key]=problem
                    os.close(fd)
            run["thread"]=threading.Thread(target=work,daemon=True);run["thread"].start()
        return {"status":"started"}
    def stop(self,root,ident):
        r=self.active.get((str(root),ident))
        if r is None:raise ValueError("This game is not being indexed")
        r["stop"].set();return {"status":"stopping"}
    def files(self,root,ident,text=None,kind=None,limit=50,offset=0):total,v=rows(root,ident,text=text,kind=kind,limit=limit,offset=offset);return {"total":total,"files":v}
    def close(self):
        with self.lock:self.closing=True;v=list(self.active.values())
        for r in v:r["stop"].set()
        for r in v:r["thread"].join(5)
