"""A whole folder of textures: what each one is, how sure that is, and a plan for each group.

    private/textures/T-xxxxxxxxxxxxxxxx/set.json    the folder, and the plan of the person
    private/textures/T-xxxxxxxxxxxxxxxx/files.db    one row for each texture

The folder is only read. Looking at the pixels needs Pillow and numpy, so scan() runs in the Python that does the jobs. It writes
each file as soon as it is known, and goes on from there after a stop. Nothing is sent, and no model looks at a picture: names,
pixels and neighbours decide, and what they do not decide waits for the person.
"""
import functools
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from . import diagnostics,filecare,needs,projects,purpose,stores,texture_names,texture_same
from .artifacts import _inside
from .evidence import is_link,load_object
from .largefiles import MIB,stream_hash

PLACE="private/textures";IDENT=re.compile(r"T-[0-9a-f]{16}");START="remaster"  # the profile of a new folder; a person can change it (texture_profiles)
MOST=50000;MOST_SETS=50;DEEP=20;AT_ONCE=200
# sure: name and pixels agree, or the person said it. likely: from the name, the format or the neighbours. Everything else is unknown.
_EXT={".png",".jpg",".jpeg",".tga",".dds",".bmp",".webp"}
_SKIP={".git","node_modules","__pycache__"}
_TABLE="CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY,size INTEGER,mtime INTEGER,sha TEXT,width INTEGER,height INTEGER,form TEXT,mips INTEGER,alpha INTEGER,gray INTEGER,kind TEXT,why TEXT,own TEXT,skip INTEGER NOT NULL DEFAULT 0,material TEXT,tail TEXT,problem TEXT,looked INTEGER NOT NULL DEFAULT 0,way TEXT)"

def _home(root,ident,*more):
    if not isinstance(ident,str) or not IDENT.fullmatch(ident):raise ValueError("Unknown texture folder")
    return _inside(root,"/".join((PLACE,ident,*more)))[1]
def load(root,ident):
    p=_home(root,ident,"set.json")
    if not p.is_file():raise ValueError("Unknown texture folder")
    d=load_object(p,MIB)
    if d.get("schema_version")!=1 or d.get("id")!=ident or not isinstance(d.get("folder"),str) or not isinstance(d.get("plan"),dict):raise ValueError("The record of this texture folder is damaged")
    return d
def _save(root,d):stores._write(root,_home(root,d["id"],"set.json"),d)
def _db(root,ident):
    db=sqlite3.connect(_home(root,ident,"files.db"),timeout=20);db.row_factory=sqlite3.Row
    try:
        db.execute(_TABLE)
        lost=lambda:[c for c in ("way","object","map","stuff","told","game","own_kinds","seen","mark","copy") if c not in {r["name"] for r in db.execute("PRAGMA table_info(files)")}]  # way: lists of 4.9; the others: texture_kinds
        if lost():
            # The window and the program that scans may open a new list in the same moment. One adds the columns, the other waits and looks again.
            db.execute("BEGIN IMMEDIATE")
            for c in lost():db.execute(f"ALTER TABLE files ADD COLUMN {c} TEXT")
            db.commit()
        return db
    except sqlite3.DatabaseError as e:
        db.close()
        if isinstance(e,sqlite3.OperationalError):raise
        raise ValueError("The list of this texture folder is damaged. Forget the folder and choose it again") from None

# ---- the folder

def add(root,folder,*,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    p=Path(folder)
    if is_link(p) or not p.is_dir():raise ValueError("Expected a real directory")
    base=Path(root).resolve();p=p.resolve();same=lambda a:os.path.normcase(str(a))
    if p==base or base.is_relative_to(p) or p.is_relative_to(base):raise ValueError("Choose a folder outside of the project")
    old=listing(root)["sets"]
    if x:=next((x for x in old if same(x["folder"])==same(p)),None):return {"status":"unchanged","id":x["id"]}
    if len(old)>=MOST_SETS:raise ValueError(f"At most {MOST_SETS} texture folders for each project")
    d={"schema_version":1,"id":"T-"+uuid.uuid4().hex[:16],"folder":str(p),"name":p.name or str(p),"created":int(time.time()),"looked":None,"partial":False,"plan":{"scale":2,"method":"best","format":"same","off":[],"model":"auto","goal":"remaster","maps":"keep","tones":"source"}}
    d["plan"].update(_profile(START))
    with projects._lock(root):_save(root,d)
    return {"status":"added","id":d["id"]}
def listing(root):
    base=_inside(root,PLACE)[1];out=[];bad=[]
    for p in sorted(base.iterdir()) if base.is_dir() else []:
        if not IDENT.fullmatch(p.name):continue
        try:d=load(root,p.name);out.append({k:d[k] for k in ("id","folder","name","created","looked","partial")}|{"here":Path(d["folder"]).is_dir()})
        except (ValueError,OSError,KeyError) as e:bad.append({"id":p.name,"problem":str(e)[:200]})
    return {"sets":sorted(out,key=lambda x:-x["created"]),"damaged":bad}
def forget(root,ident):
    """Forget the list and the plan. The folder, copies and results stay."""
    load(root,ident);at=_home(root,ident);gone=at.with_name(".gone-"+uuid.uuid4().hex)
    with projects._lock(root):stores.patient(os.replace,at,gone)
    shutil.rmtree(gone,ignore_errors=True);return {"status":"forgotten"}

def _names(folder,stop):
    """(relative path, size, time) of every texture, and whether something was left out. Links are not followed."""
    stack=[(folder,0)];out=[];cut=False
    while stack:
        at,depth=stack.pop()
        if stop():return out,True
        try:entries=sorted(os.scandir(at),key=lambda e:e.name)
        except OSError:cut=True;continue
        for e in entries:
            try:
                if is_link(e):continue
                if e.is_dir(follow_symlinks=False):
                    if e.name in _SKIP:continue
                    if depth>=DEEP:cut=True
                    else:stack.append((Path(e.path),depth+1))
                elif e.is_file(follow_symlinks=False) and Path(e.name).suffix.lower() in _EXT:
                    rel=Path(e.path).relative_to(folder).as_posix();s=e.stat(follow_symlinks=False)
                    if len(out)>=MOST or not rel.isprintable() or "\\" in rel or len(rel)>400:cut=True
                    else:out.append((rel,s.st_size,s.st_mtime_ns))
            except OSError:cut=True
    return out,cut

# ---- what each texture is

def _linked(folder,rel):v=Path(rel).parts;return any(is_link(folder/Path(*v[:i])) for i in range(1,len(v)+1))
def place(root,ident,rel):
    """Where a texture of the list is. Only names of the list are taken."""
    folder=Path(load(root,ident)["folder"])
    with closing(_db(root,ident)) as db:
        if db.execute("SELECT 1 FROM files WHERE path=?",(rel,)).fetchone() is None or _linked(folder,rel):raise ValueError("This texture is not in the list")
    return folder/rel
def _look(folder,rel):
    p=folder/rel
    if _linked(folder,rel):return {"problem":"Links are not followed"}
    try:
        from .upscale import suggest
        head=filecare.picture_facts(p) or {};h=stream_hash(p);r=suggest(p,mark=True);why={"name and vectors agree":"agrees","by name":"name","by name; alpha is almost only on or off":"name"}.get(r["reason"]);kind=r["class"];form=head.get("format","")
        # A format can say what the name does not: BC5 stores two channels, as normal maps do, and BC4 one.
        if kind is None and form=="DDS BC5":kind,why="normal-xy","format"
        elif kind is None and form=="DDS BC4":kind,why="data","format"
        return {"sha":h["sha256"],"width":r["width"],"height":r["height"],"form":form,"mips":head.get("mipmaps"),"alpha":int(r["alpha"]),"gray":int(r["gray"]),"mark":r["mark"],"kind":kind,"why":why if kind else r["reason"][:200]}
    except (ValueError,OSError,SyntaxError,NotImplementedError,MemoryError) as e:return {"problem":(str(e) or type(e).__name__)[:300]}
def scan(root,ident,*,authorized,say=lambda **k:None,stop=lambda:False,threads=None):
    """Look at every texture that is new or changed since the last time."""
    if not authorized:raise ValueError("Explicit authorization required")
    from .textureforge import _pillow
    _pillow();import numpy  # noqa: F401 — say it at once if this Python cannot do it
    d=load(root,ident);folder=Path(d["folder"])
    if not folder.is_dir():raise ValueError("This folder is not there now")
    say(phase="names",done=0,total=None);names,cut=_names(folder,stop)
    if stop():return {"status":"stopped"}
    with closing(_db(root,ident)) as db:
        old={r["path"]:(r["size"],r["mtime"]) for r in db.execute("SELECT path,size,mtime FROM files")};now={n for n,_,_ in names}
        db.executemany("DELETE FROM files WHERE path=?",[(n,) for n in old if n not in now])
        together=texture_names.groups([n for n,_,_ in names])
        for n,size,mtime in names:
            if old.get(n)!=(size,mtime):m,t=(together[n][k] for k in ("material","tail"));db.execute("INSERT INTO files(path,size,mtime,material,tail) VALUES(?,?,?,?,?) ON CONFLICT(path) DO UPDATE SET size=excluded.size,mtime=excluded.mtime,looked=0,sha=NULL,kind=NULL,why=NULL,problem=NULL",(n,size,mtime,m,t))
        # A new neighbour can change which material a name belongs to, and lists of earlier versions had each map alone.
        db.executemany("UPDATE files SET material=?,tail=? WHERE path=? AND (material IS NOT ? OR tail IS NOT ?)",[(x["material"],x["tail"],n,x["material"],x["tail"]) for n,x in together.items()])
        # What a material says is an answer, and it is asked again each time, because materials change.
        try:said=purpose.slots(folder)[0]
        except (ValueError,OSError):said={}
        stated={n:k[0] for n,_,_ in names if (k:=purpose.match(said,folder/n))} if said else {}
        db.executemany("UPDATE files SET looked=0 WHERE path=? AND why='material'",[(n,) for (n,) in db.execute("SELECT path FROM files WHERE why='material'").fetchall() if n not in stated])
        db.commit();todo=[r[0] for r in db.execute("SELECT path FROM files WHERE looked=0 ORDER BY path")];total=len(names);done=total-len(todo);say(phase="look",done=done,total=total)
        with ThreadPoolExecutor(threads or max(1,min(4,(os.cpu_count() or 2)//2))) as pool:
            for i in range(0,len(todo),16):
                if stop():return {"status":"stopped","done":done,"total":total}
                part=todo[i:i+16]
                for n,r in zip(part,pool.map(lambda n:_look(folder,n),part)):
                    db.execute("UPDATE files SET sha=:sha,width=:width,height=:height,form=:form,mips=:mips,alpha=:alpha,gray=:gray,mark=:mark,kind=:kind,why=:why,problem=:problem,looked=1 WHERE path=:path",{k:r.get(k) for k in ("sha","width","height","form","mips","alpha","gray","mark","kind","why","problem")}|{"path":n})
                db.commit();done+=len(part);say(phase="look",done=done,total=total)
        # The same picture in another size or compression. The same bytes are known by their hash.
        if todo or len(old)!=len(now):
            db.execute("UPDATE files SET copy=NULL");db.executemany("UPDATE files SET copy=? WHERE path=?",[(b,a) for a,b in texture_same.groups([tuple(r) for r in db.execute("SELECT path,width,height,mark FROM files WHERE mark IS NOT NULL AND problem IS NULL")]).items()])
        # Neighbours: wood.png beside wood_n.png is the color of that material. This is likely and no proof.
        db.execute("UPDATE files SET kind=NULL,why='the name does not say what it is' WHERE why IN ('siblings','habit','pack')")
        db.execute("UPDATE files SET kind='color',why='siblings' WHERE kind IS NULL AND problem IS NULL AND gray=0 AND why='the name does not say what it is' AND EXISTS(SELECT 1 FROM files o WHERE o.material=files.material AND o.path<>files.path AND o.kind IN ('normal','normal-xy','data')) AND NOT EXISTS(SELECT 1 FROM files o WHERE o.material=files.material AND o.path<>files.path AND o.kind IN ('color','cutout'))")
        # arm.png or wood_metal.png beside other maps of the material: the neighbours say that the end is a map and no thing.
        beside=Counter(x["material"] for x in together.values())
        for (n,) in db.execute("SELECT path FROM files WHERE kind IS NULL AND problem IS NULL AND why='the name does not say what it is'").fetchall():
            if (m:=(x:=together[n])["map"] or x.get("hint")) and beside[x["material"]]>1 and m not in ("color","normal"):db.execute("UPDATE files SET kind=?,why='siblings' WHERE path=?",(purpose.TREAT.get(m,"data"),n))
        _stated(db,stated);_habits(db);db.commit()
    with projects._lock(root):d=load(root,ident);d.update(looked=int(time.time()),partial=cut);_save(root,d)
    from .texture_kinds import sort
    sort(root,ident)  # what it shows, which map it is and what it is made of: always, and apart from the class
    return {"status":"done","done":total,"total":total,"partial":cut}

def _stated(db,stated):
    """The kind that a material of the project gives, unless the pixels say that it cannot be."""
    for n,k in stated.items():
        r=db.execute("SELECT kind,why FROM files WHERE path=? AND problem IS NULL",(n,)).fetchone();t=purpose.TREAT.get(k,"data")
        if r and not (t!="normal" and "look like a normal map" in (r["why"] or "") or t=="normal" and "not unit vectors" in (r["why"] or "")):
            same={"color":("color","cutout","ui"),"normal":("normal","normal-xy")}.get(t,());db.execute("UPDATE files SET kind=?,why='material' WHERE path=?",(r["kind"] if r["kind"] in same else t,n))
def _habits(db):
    """Names that the word lists do not know, by what the materials of other projects call such textures. Likely, and no proof."""
    rows=db.execute("SELECT path,gray FROM files WHERE kind IS NULL AND problem IS NULL AND why='the name does not say what it is'").fetchall();known=purpose.sources() if rows else None
    for n,gray in rows:
        a=purpose.tell(Path(n).name,shows="gray" if gray else "colored",known=known)
        if a["trust"]=="likely" and a["treat"] and any(b.startswith("name") for b in a["by"]) and a["treat"]!="normal":db.execute("UPDATE files SET kind=?,why='habit' WHERE path=?",(a["treat"],n))

# ---- groups and plan

_KIND="COALESCE(own,kind)"
_TRUST="CASE WHEN problem IS NOT NULL THEN 'unreadable' WHEN own IS NOT NULL OR why IN ('agrees','material') THEN 'sure' WHEN kind IS NOT NULL THEN 'likely' ELSE 'unknown' END"
FORMATS=("same","png","dds");SCALARS=("roughness","ao","height","metallic")  # one value for each pixel; only these may be tried with a model, where a person asks for it
def _target(kind,form,alpha,wide,want):
    """Format of the result. DDS stays DDS with the same compression where that fits this kind; PNG is what loses nothing."""
    if want=="png" or want=="same" and not form.startswith("DDS"):return "png"
    if wide:return "rgba8"
    old=form[4:].lower() if form.startswith("DDS ") else ""
    if kind in ("normal","normal-xy"):return "bc5" if (old=="bc5" or not old) and not alpha else old if old in ("bc7","bc3","rgba8") else "bc7"
    if old=="bc4" and kind=="data" and not alpha:return "bc4"
    if old in ("bc3","bc7","rgba8") or old=="bc1" and not alpha:return old
    return "bc7"
COLOR=("color","emissive")  # the maps that a model for colors may touch
def treated(r):
    """What a texture is made as. Where its name says nothing, the word of the person for this very picture does, here or in an earlier project (texture-sample, texture-vision teach). Pixels that are unit vectors stand against it: then the original stays."""
    if (k:=r["own"] or r["kind"]) or r["map"] not in COLOR or "look like a normal map" in (r["why"] or "") or (json.loads(r["seen"] or "{}").get("pixels") or {}).get("vectors"):return k
    return "color" if (json.loads(r["told"] or "{}").get("map") or {}).get("by") in ("person","same-bytes") else None
def steps(d,rows,ai):
    """(group key, settings) for every texture; None when it is left out, with the reason. ai: the model can run here."""
    from .upscale import MAX_OUT,MODELS,WITH_MODEL,backend_of,found
    from .texture_kinds import match
    from .texture_profiles import fits,pick
    # Plans of earlier versions have no "maps" and name x4plus: they stay what the person saw.
    p=d["plan"];own=p.get("profile") or {};rules=[*own.get("rules",[]),*(p.get("rules") or [])];maps=p.get("maps","exact");here=tuple(found()) if ai else ()
    first=len(own.get("rules",[]));mine=p.get("model","x4plus") not in ("auto",None)  # a model that the person names for the colors of the folder stands above the profile, and below the rules of the folder
    def net(r,kind,k,asked,goal):
        """The model for this texture, or None. A rule speaks first, then the plan, then the order of the profile. Nothing that none of them names is taken."""
        for m in (asked,(p.get("normal_model") or ("auto" if own else None)) if kind in ("normal","normal-xy") else p.get("model","x4plus")):
            if isinstance(m,list):
                if x:=pick(m,kind,k,here):return x
                if any(fits(x,kind,k) for x in m):return None  # an order for this kind, and none of it is here
            elif m=="auto":return pick(own["models"],kind,k,here) if own.get("models") and goal==own.get("goal",goal) else pick(v,kind,k,here) if (v:=(own.get("alternatives") or {}).get(goal)) else _advised(r,kind,k,goal)
            elif m and fits(m,kind,k):return m
        return None
    def scalar(r,k,x):
        """The model for a map with one value for each pixel, and why none. Only a rule that names this map, or this very texture, lets a model near it."""
        if x is None or maps!="ai" and "path" not in x["where"]:return None,"map_unnamed" if maps=="ai" else "map_kept"
        if r["map"] not in SCALARS or json.loads(r["told"] or "{}").get("channels") or not r["gray"]:return None,"map_packed"
        v=x.get("models") or [x["model"]];m=pick(v,"data",k,here) if ai else None;return m,None if m else "no_model" if ai else "no_ai"
    for r in rows:
        kind=treated(r);k=p["scale"];asked=said=None;keep=False;tones=p.get("tones","source");goal=p.get("goal","remaster")
        for i,x in enumerate(rules):  # the last one that fits decides, each setting by itself
            if match(r,x["where"]):
                if ("models" in x or "model" in x) and not (i<first and mine and kind in WITH_MODEL):asked=x
                if ("models" in x or x.get("model") in MODELS) and (x["where"].keys()&{"map","path"}):said=x
                k=x.get("scale",k);keep=x.get("keep",keep and not ("models" in x or "model" in x));tones=x.get("tones",tones);goal=x.get("goal",goal)
        if asked:asked=asked.get("models",asked.get("model")) if "alternatives" not in asked or goal==own.get("goal",goal) else asked["alternatives"].get(goal)
        if r["skip"]:yield r,None,"left_out" if r["skip"]==1 else "hidden"
        elif r["problem"]:yield r,None,"unreadable"
        elif not r["looked"]:yield r,None,"not_looked"
        elif kind is None:yield r,None,"unknown"
        elif keep:yield r,None,"kept_original"
        elif kind in p["off"]:yield r,None,"group_off"
        elif max(r["width"],r["height"])*k>MAX_OUT:yield r,None,"too_large"
        else:
            f=_target(kind,r["form"] or "",r["alpha"],(r["width"]*k)%4 or (r["height"]*k)%4,p["format"])
            if k==1 and f=="png":yield r,None,"nothing_to_do";continue
            exact=k==1 or p["method"]=="classic" or r["way"]=="classic" or asked=="none"
            if kind=="data" and not exact and k>1:
                m,why=scalar(r,k,said)
                if m is None and (maps!="exact" or why!="map_kept"):yield r,None,why;continue
            else:m=None if exact else net(r,kind,k,asked,goal) if ai else None
            # An exact method is made only where somebody asked for it. Everything else without a model keeps its original, and the plan says why.
            if m is None and not exact and (kind in WITH_MODEL or maps!="exact"):yield r,None,("no_model" if ai else "no_ai") if kind in WITH_MODEL else "map_kept";continue
            yield r,{"class":kind,"scale":k,"backend":backend_of(m) if m else "lanczos","format":f,"model":m,"tones":(tones if kind in WITH_MODEL else "source") if m else None},None
def way_of(s):
    """How a texture is made, in plain words. The backend lanczos is the old name of everything that needs no model, and for most maps it is another calculation."""
    from .upscale import MODELS
    if s["model"]:
        n=MODELS[s["model"]]["scale"];return f"{MODELS[s['model']]['name']}, {n}x by the model"+(f", then reduced to {s['scale']}x by the mean of {n//s['scale']} x {n//s['scale']} pixels" if n!=s["scale"] else "")+(", held to the values of the map: an experiment" if s["class"]=="data" else "")
    return "only another format, the same pixels" if s["scale"]==1 else "directions, bicubic and made unit vectors again" if s["class"] in ("normal","normal-xy") else "each channel by itself, bicubic" if s["class"]=="data" else "Lanczos, because it was asked for"
def _advised(r,kind,k,goal):
    """The model that the advice names for this texture among the ones that are here, or None when it names the exact method."""
    from . import texture_advice
    from .upscale import FIRST,found
    return _advice(kind,k,r["form"] or "",goal,texture_advice.family(r["path"]),tuple(m for m in found() if m not in FIRST))
@functools.lru_cache(maxsize=512)
def _advice(kind,k,form,goal,family,here):
    from . import texture_advice
    return texture_advice.advise(kind,scale=k,form=form,goal=goal,name=family,here=here,only_here=True)["model"]
def plan(root,ident,*,ai=False):
    """What would be made, group by group. Equal files count once. native_scale: how many times the model itself enlarges; scale: the size of the result. by: the method in plain words. maps: how many of each map are in the group."""
    from .upscale import MODELS
    d=load(root,ident);groups={};out={};seen=set();whole=0
    with closing(_db(root,ident)) as db:
        for r,s,why in steps(d,db.execute("SELECT * FROM files ORDER BY path"),ai):
            if s is None and why=="hidden":continue
            if s is None:x=out.setdefault(why,{"why":why,"files":0,"examples":[]});x["files"]+=1;x["examples"]+=[r["path"]] if len(x["examples"])<3 else [];continue
            key=json.dumps(s,sort_keys=True);g=groups.setdefault(key,{**s,**({"native_scale":MODELS[s["model"]]["scale"]} if s["model"] else {}),"by":way_of(s),"maps":{},"files":0,"different":0,"bytes":0,"pixels":0,"sure":0,"examples":[]});g["files"]+=1;w=json.loads(r["told"] or "{}").get("as") or r["map"] or "unknown";g["maps"][w]=g["maps"].get(w,0)+1;g["sure"]+=r["own"] is not None or r["why"]=="agrees";once=(r["sha"],key)
            if once not in seen:seen.add(once);g["different"]+=1;g["bytes"]+=r["size"];px=r["width"]*r["height"]*s["scale"]**2;g["pixels"]+=px;whole+=r["size"]+int(px*{"png":3,"rgba8":5.4,"bc1":.67,"bc4":.67}.get(s["format"],1.34))
            if len(g["examples"])<3:g["examples"].append(r["path"])
    return {"plan":d["plan"],"groups":sorted(groups.values(),key=lambda g:(-g["files"],g["class"])),"left_out":sorted(out.values(),key=lambda x:-x["files"]),"ai":bool(ai),"disk_bytes_at_most":whole,"disk_free_bytes":shutil.disk_usage(root).free}
def show(root,ident):
    d=load(root,ident)
    with closing(_db(root,ident)) as db:
        kinds=[dict(r) for r in db.execute(f"SELECT {_KIND} kind,{_TRUST} trust,count(*) files,sum(size) bytes,sum(skip) skipped FROM files WHERE looked=1 AND skip<2 GROUP BY 1,2 ORDER BY 3 DESC")]
        total,looked,size,different=db.execute("SELECT count(*),COALESCE(sum(looked),0),COALESCE(sum(size),0),count(DISTINCT sha) FROM files").fetchone()
        hidden=db.execute("SELECT count(*) FROM files WHERE skip=2").fetchone()[0]
        # Unknown ones that share a last word or a folder are decided together.
        ask=[dict(r) for r in db.execute(f"SELECT CASE WHEN tail<>'' THEN 'word' ELSE 'folder' END by_,CASE WHEN tail<>'' THEN tail ELSE rtrim(rtrim(path,replace(path,'/','')),'/') END value,count(*) files,min(path) first,max(path) last,sum(gray) gray,sum(alpha) alpha FROM files WHERE {_TRUST}='unknown' AND looked=1 AND skip=0 GROUP BY 1,2 ORDER BY 3 DESC LIMIT 200")]
    return {**d,"here":Path(d["folder"]).is_dir(),"files":total,"seen":looked,"bytes":size,"different":different,"hidden":hidden,"kinds":kinds,"unknown":[{"by":r["by_"],**{k:r[k] for k in ("value","files","gray","alpha")},"examples":list(dict.fromkeys((r["first"],r["last"])))} for r in ask]}
def _where(kind=None,trust=None,by=None,value=None,paths=None,find=None):
    v=[];s=["1=1"]
    if find is not None:
        for w in find.split():s.append("path LIKE ? ESCAPE '!'");v.append("%"+re.sub(r"([!%_])",r"!\1",w)+"%")
    if kind is not None:s.append(f"{_KIND} IS ?");v.append(None if kind=="unknown" else kind)
    if trust is not None:s.append(f"{_TRUST}=?");v.append(trust)
    if by=="word":s.append("tail=?");v.append(value)
    elif by=="folder":s.append("tail='' AND rtrim(rtrim(path,replace(path,'/','')),'/')=?");v.append(value)
    elif by is not None:raise ValueError("Unknown choice of textures")
    if paths is not None:s.append(f"path IN ({','.join('?'*len(paths))})");v+=paths
    return " AND ".join(s),v
def files(root,ident,*,limit=50,offset=0,**which):
    if type(limit) is not int or not 1<=limit<=AT_ONCE or type(offset) is not int or offset<0:raise ValueError("Invalid search options")
    load(root,ident);s,v=_where(**which)
    with closing(_db(root,ident)) as db:
        total=db.execute(f"SELECT count(*) FROM files WHERE {s}",v).fetchone()[0]
        rows=[dict(r) for r in db.execute(f"SELECT path,size,width,height,form,mips,alpha,{_KIND} kind,{_TRUST} trust,CASE WHEN own IS NOT NULL THEN 'person' ELSE why END why,skip,problem,way FROM files WHERE {s} ORDER BY path LIMIT ? OFFSET ?",(*v,limit,offset))]
    return {"total":total,"files":rows,**({"next_offset":offset+limit} if offset+limit<total else {})}
_SAID={"skip":"skip=1","back":"skip=0","hide":"skip=2","auto":"own=NULL,skip=0","classic":"way='classic'","plan":"way=NULL"}
def decide(root,ident,what,**which):
    """The person says what textures are: a class, 'skip' to leave them out, 'hide' to take them from the list too, 'back' for both, 'auto' for what the Studio found, or how single ones are made: 'classic' or 'plan'."""
    from .upscale import CLASSES
    if what not in (*CLASSES,*_SAID):raise ValueError("Choose what the texture is: "+", ".join(CLASSES))
    if not {k:v for k,v in which.items() if v is not None}:raise ValueError("Choose textures first")
    load(root,ident);s,v=_where(**which)
    with closing(_db(root,ident)) as db:
        n=db.execute(f"UPDATE files SET {_SAID.get(what,'own=?,skip=0')} WHERE problem IS NULL AND {s}",v if what in _SAID else [what,*v]).rowcount;db.commit()
    return {"changed":n}
MOST_RULES=200
def check_rules(v):
    """Rules for some textures: [{"where": {object, map, stuff, group or path}, "scale": 1, 2 or 4, "model": an id, auto or none (the exact method), "models": ids in their order, "alternatives": {goal: models} for another goal of the folder, "goal": what auto looks for, "tones": source or model, "keep": true to leave the original, "note": words}]. The last that fits decides."""
    from .texture_advice import GOALS
    from .texture_profiles import order,others
    from .texture_kinds import check_choice
    from .upscale import MODELS
    if not isinstance(v,list) or len(v)>MOST_RULES:raise ValueError(f"At most {MOST_RULES} rules for a folder")
    for r in v:
        if not isinstance(r,dict) or set(r)-{"where","scale","model","models","alternatives","goal","tones","keep","note"} or len(set(r)-{"note","alternatives"})<2 or "model" in r and "models" in r:raise ValueError("A rule has where and at least one of scale, model, models, goal, tones and keep")
        check_choice(r.get("where"))
        if "alternatives" in r:others(r["alternatives"])
        if "models" in r:
            order(r["models"])
            if not r["models"]:raise ValueError("Name at least one model")
        if r.get("goal","remaster") not in GOALS or not isinstance(r.get("note",""),str) or len(r.get("note",""))>1000:raise ValueError("A rule asks for a goal that does not exist, or its note is too long")
        if r.get("scale",2) not in (1,2,4) or type(r.get("scale",2)) is bool or r.get("model","auto") not in ("auto","none",*MODELS) or r.get("tones","source") not in ("source","model") or type(r.get("keep",True)) is not bool:raise ValueError("A rule asks for a scale, model or colors that do not exist")
    return v
def settle(root,ident,*,scale=None,method=None,format=None,off=None,model=None,tones=None,normal_model=None,goal=None,rules=None,maps=None,profile=None):
    """What is made of the whole folder, and rules for some of it. model "auto": the order of the profile, or the advice for each texture for the goal. maps: keep leaves every map that no model was made for (normal, roughness, data, writing) as it is; exact enlarges them by calculation; ai lets a model try roughness, occlusion, height and metalness where a rule names the map, held to the values of the original. profile: an id of texture_profiles, copied into the plan as it is now, or none."""
    if maps not in (None,"keep","exact","ai"):raise ValueError("Maps: keep, exact or ai")
    given=_profile(profile) if profile not in (None,"none") else {"profile":None} if profile=="none" or goal is not None else {}
    from .upscale import CLASSES,MODELS
    if goal is not None or rules is not None:
        from . import texture_advice
        if goal not in (None,*texture_advice.GOALS):raise ValueError("Choose a goal: "+", ".join(texture_advice.GOALS))
        if rules is not None:check_rules(rules)
    if model not in (None,"auto") and "color" not in MODELS.get(model,{}).get("for",()) or normal_model not in (None,"none") and "normal" not in MODELS.get(normal_model,{}).get("for",()):raise ValueError("This model is not in the list, or was not made for that (texture-models)")
    if scale not in (None,1,2,4) or type(scale) is bool or method not in (None,"best","classic") or format not in (None,*FORMATS) or model not in (None,"auto",*MODELS) or tones not in (None,"source","model") or off is not None and (not isinstance(off,list) or set(off)-set(CLASSES)):raise ValueError("Unknown plan for these textures")
    with projects._lock(root):d=load(root,ident);d["plan"].update(given);d["plan"].update({k:None if v=="none" else v for k,v in (("scale",scale),("method",method),("format",format),("off",off),("model",model),("tones",tones),("normal_model",normal_model),("goal",goal),("rules",rules),("maps",maps)) if v is not None});_save(root,d)
    if rules:
        from .texture_kinds import sort
        sort(root,ident)
    if (method=="classic" or model not in (None,"auto")) and any(r.get("compare") for r in d.get("runs",[])):
        from . import texture_advice
        try:texture_advice.chosen("lanczos" if method=="classic" else model,d["plan"]["scale"])
        except (ValueError,OSError):pass  # the plan is changed all the same
    return d["plan"]

def _profile(ident):
    """What a profile puts into a plan. The plan keeps a copy, so a later change of the profile changes no folder by itself."""
    from . import texture_profiles
    try:p=texture_profiles.get(ident)
    except (ValueError,OSError):
        if ident!=START:raise
        p={"id":START,**texture_profiles._engine()[START]}  # a damaged file of the person stops no new folder
    return {"profile":{k:p[k] for k in ("id","name","models","alternatives","rules","goal") if p.get(k)},"model":"auto","method":"best","goal":p.get("goal","remaster"),"maps":p.get("maps","keep"),"scale":p.get("scale",2)}
def plan_rule(root,ident,where,rule):
    """One rule of this folder alone: for an object, a material, a map, or single textures (path). None takes it away. Single textures stand last, because the last that fits decides."""
    from .texture_kinds import check_choice
    check_choice(where)
    with projects._lock(root):
        d=load(root,ident);v=[x for x in d["plan"].get("rules") or [] if x["where"]!=where]
        if rule:v.append({"where":where,**rule})
        v.sort(key=lambda x:"path" in x["where"]);d["plan"]["rules"]=check_rules(v);_save(root,d)
    return d["plan"]
def one(root,ident,paths,model):
    """Single textures another way than the plan: an id of texture-models, keep (the original stays), or auto (the plan decides again). Every copy with the same bytes goes with them. Only a proven color gets a model here, and the rule ends by itself when the texture turns out to be another map."""
    from .texture_kinds import check_choice,fits
    from .upscale import MODELS
    if model not in ("auto","keep") and "color" not in MODELS.get(model,{}).get("for",()):raise ValueError("Say --model with a model for colors (texture-models), keep for the original, or auto for the plan")
    with projects._lock(root):
        d=load(root,ident)
        with closing(_db(root,ident)) as db:rows=[dict(r) for r in db.execute("SELECT path,sha,map,own,kind,why,told,seen FROM files WHERE looked=1 AND problem IS NULL")]
        hit={p:[r for r in rows if r["path"].lower()==p.lower() or fits(r["path"],p)] for p in paths}
        if lost:=[p for p,v in hit.items() if not v]:raise ValueError("No texture of this folder has this path: "+", ".join(lost[:5]))
        shas={r["sha"] for v in hit.values() for r in v};all_=[r for r in rows if r["sha"] in shas]
        if model not in ("auto","keep") and (no:=[r["path"] for r in all_ if r["map"] not in COLOR or treated(r) not in ("color","cutout")]):raise ValueError("Not known to be a color, so no model for colors touches it. If it is one, say so first (texture-kinds correct): "+", ".join(no[:5]))
        mine={r["path"].lower() for r in all_};v=[x for x in d["plan"].get("rules") or [] if not ("path" in x["where"] and set(x["where"])<={"path","map"} and x["where"]["path"].lower() in mine)]
        if model!="auto":v+=[{"where":{"path":r["path"]},"keep":True} if model=="keep" else {"where":{"path":r["path"],"map":list(COLOR)},"model":model} for r in all_]
        for x in v:check_choice(x["where"])
        d["plan"]["rules"]=check_rules(v);_save(root,d)
    return {"textures":sorted(r["path"] for r in all_),"model":model,"rules":len(v)}
def propose(root,ident,what):
    """A plan of an agent for the person to look at. It changes nothing until the person takes it (texture-set settle --proposed)."""
    from .texture_advice import GOALS
    from .upscale import MODELS
    if not isinstance(what,dict) or not what or set(what)-{"scale","goal","model","rules"} or what.get("scale",2) not in (1,2,4) or type(what.get("scale",2)) is bool or what.get("goal","remaster") not in GOALS or what.get("model","auto") not in ("auto","none",*MODELS):raise ValueError("Propose scale (1, 2, 4), goal ("+", ".join(GOALS)+"), model (auto, none or an id) or rules [{where, scale, model, keep}]")
    check_rules(what.get("rules",[]))
    with projects._lock(root):d=load(root,ident);d["proposed"]=what;_save(root,d)
    return {"proposed":what,"note":f"Nothing is changed yet. The person looks at it and takes it with: texture-set settle PROJECT {ident} --proposed"}
def accept(root,ident):
    d=load(root,ident)
    if not d.get("proposed"):raise ValueError("No agent proposed a plan for this folder")
    plan=settle(root,ident,**d["proposed"])
    with projects._lock(root):d=load(root,ident);d.pop("proposed",None);_save(root,d)
    return plan

# ---- a wish in plain words

# subject: (words of a wish, words of folders and file names). A name is a clue, so what it finds is likely and never certain.
SUBJECTS={"characters":("personagem personagens pessoa pessoas npc npcs character characters people","character characters char chars chara npc npcs actor actors player hero human humans body bodies face faces head heads hair skin eye eyes hand hands"),
    "creatures":("criatura criaturas monstro monstros inimigo inimigos animal animais creature creatures monster monsters enemy enemies animals","creature creatures monster monsters enemy enemies beast animal animals dragon"),
    "clothes":("roupa roupas armadura armaduras clothes clothing armor armour","clothes clothing cloth armor armour outfit boots gloves helmet"),
    "weapons":("arma armas espada espadas weapon weapons","weapon weapons wpn gun guns sword swords rifle pistol bow axe ammo"),
    "buildings":("casa casas construção construções prédio prédios parede paredes interior interiores building buildings wall walls","building buildings house houses wall walls floor floors roof door doors window windows architecture interior brick bricks"),
    "ground":("chão terreno terrenos paisagem paisagens cenário cenários rocha rochas ground terrain landscape landscapes environment","ground terrain landscape landscapes environment env rock rocks stone stones sand dirt mud snow road cliff"),
    "plants":("planta plantas árvore árvores vegetação grama folhas plant plants tree trees vegetation grass","plant plants tree trees grass leaf leaves foliage bush flower flowers bark vegetation"),
    "vehicles":("veículo veículos carro carros vehicle vehicles car cars","vehicle vehicles car cars truck bike ship plane"),
    "effects":("efeito efeitos fumaça fogo effect effects","effect effects fx vfx smoke fire particle particles spark sparks glow"),
    "interface":("interface menu menus ícone ícones hud icons icon","ui hud icon icons menu menus font cursor")}
_NOT=re.compile(r"(?i)\b(?:exceto|menos|sem|fora|tirando|except|without|but not)\b")
_WISH=(("scale",4,r"\b4 ?x|x ?4\b|quatro vezes|quádruplo|quadruplo|four times"),("scale",2,r"\b2 ?x|x ?2\b|dobro|duas vezes|dobrar|twice|double"),("scale",1,r"sem ampliar|só converter|apenas converter|mesmo tamanho|only convert|same size"),
    ("format","dds",r"\bdds\b"),("format","png",r"\bpng\b"),("method","classic",r"clássico|classico|lanczos|sem ia\b|without ai"),("method","best",r"\bcom ia\b|usando ia|real-?esrgan|with ai"),("tones","source",r"mesm[ao]s? (?:aparência|aparencia|cor|cores|visual|estilo)|cores originais|same (?:look|colors)"))
def _words(rel):return {w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+",rel.rsplit(".",1)[0])}
def _wish(d,rows,text):
    """What the words mean here: settings, subjects, and for each texture whether it belongs. No model is asked."""
    if not isinstance(text,str) or not text.strip() or len(text)>500 or not text.isprintable():raise ValueError("Write what you want in one line of at most 500 letters")
    low=text.lower();plan={};said=[]
    for k,v,p in _WISH:
        if k not in plan and (m:=re.search(p,low)):plan[k]=v;said.append({"what":k,"value":v,"words":m[0]})
    cut=_NOT.search(low);parts=(low[:cut.start()],low[cut.end():]) if cut else (low,"");subjects=[[s for s,(w,_) in SUBJECTS.items() if set(w.split())&set(re.findall(r"[^\W\d_]+",p))] for p in parts]
    # Words that are a folder of this very set count too: "só a pasta casa".
    folders={x.casefold() for r in rows for x in Path(r["path"]).parts[:-1]};named=[[w for w in re.findall(r"(?:pasta|folder) [\"'“]?([\w -]*?[\w-]+)(?=[\"'”,.;]|$| e | and | com | with )",p) if w in folders] for p in parts]
    hit=lambda r,i:any(_words(r["path"])&set(SUBJECTS[s][1].split()) for s in subjects[i]) or any(n in {x.casefold() for x in Path(r["path"]).parts[:-1]} for n in named[i])
    only=bool(subjects[0] or named[0]);but=bool(subjects[1] or named[1]);take=[(not only or hit(r,0)) and not (but and hit(r,1)) for r in rows]
    return plan,said,{"only":subjects[0]+named[0],"not":subjects[1]+named[1]},take,only or but
def wish(root,ident,text,*,apply=False):
    """A plan from a sentence. Without apply nothing changes, and the person sees which textures it would take."""
    d=load(root,ident)
    with closing(_db(root,ident)) as db:
        rows=db.execute("SELECT path,skip FROM files WHERE problem IS NULL ORDER BY path").fetchall();plan,said,subjects,take,chosen=_wish(d,rows,text);yes=[r["path"] for r,t in zip(rows,take) if t];no=[r["path"] for r,t in zip(rows,take) if not t]
        if chosen and not yes:raise ValueError("No texture of this folder has a name that fits. Decide by the groups instead")
        if not said and not chosen:raise ValueError("Nothing in this sentence was understood. Say the size, the format or which textures")
        if apply:
            if chosen:db.executemany("UPDATE files SET skip=? WHERE path=?",[(int(not t),r["path"]) for r,t in zip(rows,take)])
            db.commit()
    if apply:settle(root,ident,**plan)
    some=lambda v:[v[i] for i in sorted({round(j*(len(v)-1)/4) for j in range(5)})] if v else []
    return {"plan":plan,"understood":said,"subjects":subjects,"chosen":chosen,"take":len(yes),"leave":len(no) if chosen else 0,"examples":{"take":some(yes) if chosen else [],"leave":some(no) if chosen else []},"certainty":"likely","applied":apply}

# ---- in the background of the window

class Sets:
    """One scan at a time for each folder, in the Python that does the jobs. It ends with the window, and goes on later."""
    def __init__(self):self.active={};self.failed={};self.lock=threading.RLock();self.closing=False
    def work(self,root,ident):
        r=self.active.get((str(root),ident));why=self.failed.get((str(root),ident));return dict(r["state"]) if r else dict(why) if isinstance(why,dict) else {"phase":"failed","problem":why} if why else None
    def start(self,root,ident):
        with self.lock:
            key=(str(root),ident);d=load(root,ident)
            if self.closing:raise ValueError("The window is closing")
            if key in self.active:return {"status":"running"}
            if not Path(d["folder"]).is_dir():raise ValueError("This folder is not there now")
            fd=projects.open_lock(_home(root,ident,"scan.lock"))
            if not projects.lock_file(fd,wait=False):os.close(fd);raise ValueError("Another window is reading this folder")
            run={"stop":threading.Event(),"since":int(time.time()),"state":{"phase":"names","done":0,"total":None}};self.active[key]=run;self.failed.pop(key,None);op=diagnostics.current()
            def work():
                problem=None
                try:
                    with diagnostics.operation("textures.scan",part="textures",task=ident,op=op,expected=(ValueError,OSError)) as seen:problem=self._run(root,ident,run);seen.update(files=run["state"].get("done"))
                    if problem:raise ValueError(problem)
                except (OSError,ValueError) as e:problem=str(e)[:300] if isinstance(e,ValueError) else type(e).__name__
                finally:
                    with self.lock:self.active.pop(key,None);self.failed[key]=problem
                    os.close(fd)
            run["thread"]=threading.Thread(target=work,daemon=True);run["thread"].start()
        return {"status":"started"}
    def export(self,root,ident,folder,ai):
        """Copy the ready results into a new folder. The state says how far it is, and then where they are."""
        from .texture_runs import export
        return self.later(root,ident,"export",lambda stop,say:export(root,ident,folder,authorized=True,ai=ai,stop=stop,say=say),"exported")
    def pack(self,root,ident,out,**how):
        """Write the ZIPs of modpacks.build. The state says how far it is, and then what was written."""
        from .modpacks import build
        return self.later(root,ident,"pack",lambda stop,say:build(root,ident,out,authorized=True,stop=stop,say=lambda n,of:say(done=n,total=of),**how),"packed")
    def later(self,root,ident,phase,do,ended):
        with self.lock:
            key=(str(root),ident)
            if self.closing or key in self.active:raise ValueError("This folder is being read or copied")
            run={"stop":threading.Event(),"since":int(time.time()),"state":{"phase":phase,"done":0,"total":None}};self.active[key]=run;self.failed.pop(key,None);op=diagnostics.current()
            def work():
                end=None
                try:
                    with diagnostics.operation("textures."+phase,part="textures",task=ident,op=op,expected=(ValueError,OSError)):r=do(run["stop"].is_set,lambda **k:run["state"].update(k));end={**r,"phase":ended}
                except (OSError,ValueError) as e:end={"phase":"failed","what":phase,"problem":str(e)[:600] if isinstance(e,ValueError) else type(e).__name__}
                finally:
                    with self.lock:self.active.pop(key,None);self.failed[key]=end
            run["thread"]=threading.Thread(target=work,daemon=True);run["thread"].start()
        return {"status":"started"}
    def _run(self,root,ident,run):
        python=needs.worker_python();p=subprocess.Popen([str(python),"-m","reverseforge.cli","texture-set","scan",str(root),ident,"--authorized","--follow"],cwd=Path(__file__).resolve().parents[1],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=needs.worker_env(python),text=True,encoding="utf-8",errors="replace",**({"creationflags":subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS} if os.name=="nt" else {}));last=""
        def quit_():
            run["stop"].wait()
            try:p.stdin.close()  # the scan ends after the files it has in hand
            except OSError:pass
        q=threading.Thread(target=quit_,daemon=True);q.start()
        with p.stdout:
            for line in p.stdout:
                try:x=json.loads(line)
                except ValueError:last=line.strip() or last;continue
                if isinstance(x,dict) and "phase" in x:run["state"].update({k:x.get(k) for k in ("phase","done","total")})
        code=p.wait();run["stop"].set();q.join(5);return None if code==0 else (last.removeprefix("Error: ") or f"The scan ended with code {code}")
    def stop(self,root,ident):
        r=self.active.get((str(root),ident))
        if r is None:raise ValueError("This folder is not being read")
        r["stop"].set();return {"status":"stopping"}
    def forget(self,root,ident):
        with self.lock:
            if (str(root),ident) in self.active:raise ValueError("This folder is being read. Stop it first")
            return forget(root,ident)
    def close(self):
        with self.lock:self.closing=True;v=list(self.active.values())
        for r in v:r["stop"].set()
        for r in v:r["thread"].join(5)

def main(args):
    """texture-set of the command line."""
    from . import texture_runs
    a=args.action
    if a in ("pause","continue"):return (texture_runs.pause if a=="pause" else texture_runs.go_on)(args.root,args.what)
    if a=="check":return texture_runs.audit(args.root,args.what)
    if a in ("plan","run","status","files","methods"):
        from . import capabilities
        from .upscale import ready
        ai=ready(capabilities.discover(args.root)["packages"]);return plan(args.root,args.what,ai=ai) if a=="plan" else texture_runs.begin(args.root,args.what,authorized=args.authorized,device=args.device or "cpu",ai=ai,sample=args.sample,compare=args.compare,control=args.control,models=args.models,scale=args.scale,paths=args.paths,subject=args.subject,precision=args.precision) if a=="run" else texture_runs.listed(args.root,args.what,ai=ai,find=args.find,only=args.only,limit=AT_ONCE) if a=="files" else texture_runs.methods(args.root,args.what,ai=ai,control=args.control,models=args.models,scale=args.scale,paths=args.paths,subject=args.subject) if a=="methods" else texture_runs.state(args.root,args.what,ai=ai)
    if a=="scan":
        stop=threading.Event()
        if args.follow:
            from .stdio import take_input
            source=os.fdopen(take_input(),"rb");threading.Thread(target=lambda:(source.read(),stop.set()),daemon=True).start()  # see stdio: a plain read here stops NumPy from loading on Windows
        return scan(args.root,args.what,authorized=args.authorized,stop=stop.is_set,say=(lambda **k:print(json.dumps(k),flush=True)) if args.follow else lambda **k:None)
    if a=="settle" and args.paths:
        if args.proposed or any(x is not None for x in (args.scale,args.goal,args.normal_model,args.format,args.rules,args.maps,args.profile,args.method)):raise ValueError("--paths goes with --model alone. The plan of the whole folder is another command")
        return one(args.root,args.what,args.paths,args.model)
    if a=="settle":return accept(args.root,args.what) if args.proposed else settle(args.root,args.what,scale=args.scale,model=args.model,goal=args.goal,normal_model=args.normal_model,format=args.format,rules=json.loads(args.rules.read_text(encoding="utf-8")) if args.rules else None,maps=args.maps,profile=args.profile,method=args.method)
    if a=="clean" and not args.kinds:return texture_runs.room(args.root,args.what)
    if a=="clean":return texture_runs.clean(args.root,args.what,args.kinds or (),zips=args.zips or (),approve=args.approve,authorized=args.authorized)
    if a=="add":return add(args.root,args.what,authorized=args.authorized)
    return listing(args.root) if a=="list" else show(args.root,args.what)
