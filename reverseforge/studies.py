"""What is already known about a package of a game, asked before it is read, and only the rest is read.

    ReverseForge home/memory/studies.db

Each file of a package is known by the SHA-256 of what is stored, so nothing is unpacked only to find out that it is the same. A package that was read whole
is not read again, a new version of it costs what changed, and a mod that shares files with another one costs what is its own. An answer of an older
analysis (assets.ANALYSIS) does not count. A reading that ended at a limit is never kept as a whole one.

This is the private level of the memory: it holds the names inside the packages of this person. It stays on this computer and is in no export. What holds
for a kind of package in general goes to memory.py, without names. Whoever deletes studies.db loses time and nothing else."""
import hashlib
import json
import re
import sqlite3
import time
import zlib
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from struct import error as struct_error
from . import assets,inside,memory,phyre
from .diagnostics import home
from .evidence import is_link
from .largefiles import stream_hash

SCHEMA="1";MOST_FILES=200_000;MOST_READ=4*1024**3;MOST_PIECES=2_000_000;MOST_SECONDS=1800
_SQL="CREATE TABLE IF NOT EXISTS about(key TEXT PRIMARY KEY,value TEXT);CREATE TABLE IF NOT EXISTS pieces(key BLOB PRIMARY KEY,analysis INTEGER,at INTEGER,data TEXT);CREATE TABLE IF NOT EXISTS packs(sha256 TEXT PRIMARY KEY,analysis INTEGER,at INTEGER,kind TEXT,version TEXT,size INTEGER,files INTEGER,seconds REAL,rows BLOB)"
@contextmanager
def _open():
    d=home()/"memory"
    if is_link(d) or is_link(d/"studies.db"):raise ValueError("The memory of the engine is not a normal folder")
    d.mkdir(parents=True,exist_ok=True);db=sqlite3.connect(d/"studies.db",timeout=30)
    try:
        for s in _SQL.split(";"):db.execute(s)
        if (v:=db.execute("SELECT value FROM about WHERE key='schema'").fetchone()) is None:db.execute("INSERT OR IGNORE INTO about VALUES('schema',?)",(SCHEMA,));db.commit()
        elif v[0]!=SCHEMA:raise ValueError("The studies of packages were kept by another version of the engine")
        with db:yield db
    except sqlite3.DatabaseError as e:raise ValueError(f"The studies of packages cannot be used: {e}") from e
    finally:db.close()
_squeeze=lambda x:zlib.compress(json.dumps(x,ensure_ascii=False,separators=(",",":")).encode())
_loose=lambda b:json.loads(zlib.decompress(b))
plain=lambda s:re.sub(r"/+","/",s.replace("\\","/")).strip("/").casefold()

def _key(f,pack,row,salt):
    """From the stored bytes where the reader says where they are, else from the content."""
    h=hashlib.sha256(salt+repr((row["size"],str(row.get("how")),[bool(z) for _,z,_ in row["parts"]] if "store" in row and row.get("parts") else None)).encode());h.update(row.get("front") or b"")
    if "store" not in row:return None
    for at,n in row["store"]:
        f.seek(at)
        while n:
            b=f.read(min(1<<20,n))
            if not b:raise ValueError("The package ends before its content does")
            h.update(b);n-=len(b)
    return h.digest()
def recall(sha):
    """The whole study of exactly this file, or None."""
    try:
        with _open() as db:r=db.execute("SELECT kind,version,size,files,seconds,at,rows FROM packs WHERE sha256=? AND analysis=?",(sha,assets.ANALYSIS)).fetchone()
    except (ValueError,OSError):return None
    return r and {"sha256":sha,"package":r[0],"version":r[1],"size":r[2],"files":r[3],"first_seconds":r[4],"at":r[5],"rows":_loose(r[6])}
def _close(db,rows,sha):
    """The earlier package that shares most files with this one, and how they differ."""
    mine={x["key"] for x in rows if x["key"]};best=None
    if not mine:return None
    for other,at,b in db.execute("SELECT sha256,at,rows FROM packs WHERE sha256!=? ORDER BY at DESC LIMIT 200",(sha,)):
        theirs=_loose(b);n=len(mine&{x["key"] for x in theirs if x["key"]})
        if n and (best is None or n>best[0]):best=(n,other,at,theirs)
    if not best:
        # Nothing is the same byte by byte, for example because it was packed in another way. The names can still say that it is a kin.
        names={plain(x["path"]) for x in rows}
        for other,at,b in db.execute("SELECT sha256,at,rows FROM packs WHERE sha256!=? ORDER BY at DESC LIMIT 200",(sha,)):
            theirs={plain(x["path"]) for x in _loose(b)};n=len(names&theirs)
            if n>=max(2,len(names|theirs)//2) and (best is None or n>best[0]):best=(n,other,len(names|theirs))
        return best and {"sha256":best[1],"same_content":0,"same_names":best[0],"names_of_both":best[2],"by":"names only"}
    a={plain(x["path"]):x["key"] for x in best[3]};b={plain(x["path"]):x["key"] for x in rows};both=a.keys()&b.keys()
    return {"sha256":best[1],"same_content":best[0],"same":sum(a[p]==b[p] for p in both),"changed":sorted(p for p in both if a[p]!=b[p])[:50],"changed_count":sum(a[p]!=b[p] for p in both),"added":len(b.keys()-a.keys()),"gone":len(a.keys()-b.keys())}
def study(path,*,shared=None,fresh=False,seconds=MOST_SECONDS):
    """Everything assets.one says about every file of a package, from memory where it is known. from_memory says how much that was."""
    path=Path(path);began=time.monotonic();kind=inside.pack_kind(path);sha=stream_hash(path)["sha256"]
    if kind=="UTOC":
        # The content lies in the containers beside it, so they are part of what this file is.
        h=hashlib.sha256(sha.encode())
        for p in sorted(path.parent.glob(path.stem.replace("[","[[]")+"*.ucas")):h.update(stream_hash(p)["sha256"].encode())
        if shared or path.with_name("global.utoc").is_file():h.update(stream_hash(Path(shared) if shared else path.with_name("global.utoc"))["sha256"].encode())
        sha=h.hexdigest()
    if not fresh and (r:=recall(sha)):return {**r,"from_memory":{"whole":True,"files":r["files"],"unpacked":0},"seconds":round(time.monotonic()-began,3)}
    pack=inside.PACKS[kind](path)
    if len(pack.rows)>MOST_FILES:raise ValueError(f"This package has more than {MOST_FILES} files. Look at a part of it with pack-assets --find")
    known=assets.classes(path,shared) if kind=="UTOC" else {};salt=hashlib.sha256(json.dumps([kind,getattr(pack,"version",None),sorted(known.items())]).encode()).digest();rows=[];new={};unpacked=had=twice=total=0;cut=None
    with _open() as db,path.open("rb") as f:
        for r in pack.rows:
            x={"path":r["path"].replace("\\","/"),"size":r["size"],"key":None};why=r["problem"]
            if why is None and cut:why="limit"
            if why is None:
                try:
                    k=_key(f,pack,r,salt);b=None
                    if k is None:b=b"".join(pack.pieces(r)) if r["size"]<=assets.MOST_ONE else None;k=b is not None and hashlib.sha256(salt+b).digest()
                    if not k:why="large"
                    else:
                        x["key"]=k.hex();again=new.get(k);got=again if fresh else again or db.execute("SELECT data FROM pieces WHERE key=? AND analysis=?",(k,assets.ANALYSIS)).fetchone()
                        if got:x["is"]=json.loads(got[0]);had+=again is None;twice+=again is not None
                        elif r["size"]>assets.MOST_ONE:why="large"
                        else:
                            if b is None:b=b"".join(pack.pieces(r))
                            try:is_=r.get("is") or assets.one(b,known,r["path"] if kind=="UTOC" else "")
                            except (struct_error,IndexError):is_=None
                            x["is"]={k:v for k,v in (is_ or {}).items() if v not in (None,[],{})};new[k]=(json.dumps(x["is"],ensure_ascii=False,separators=(",",":")),);unpacked+=1;total+=len(b)
                except (ValueError,OSError):why="damaged"
            if why:x["note"]=why
            rows.append(x)
            if total>MOST_READ:cut="read"
            elif time.monotonic()-began>seconds:cut="time"
        db.execute("BEGIN IMMEDIATE")  # as a writer from here on: who begins as a reader is turned away when another one writes
        now=int(time.time());db.executemany("INSERT OR REPLACE INTO pieces VALUES(?,?,?,?)",[(k,assets.ANALYSIS,now,v[0]) for k,v in new.items()])
        near=_close(db,rows,sha);took=round(time.monotonic()-began,3);version=str(pack.about.get("version",""))
        if not cut:db.execute("INSERT OR REPLACE INTO packs VALUES(?,?,?,?,?,?,?,?,?)",(sha,assets.ANALYSIS,now,kind,version,path.stat().st_size,len(rows),took,_squeeze(rows)))
        if db.execute("SELECT count(*) FROM pieces").fetchone()[0]>MOST_PIECES:db.execute("DELETE FROM pieces WHERE key IN (SELECT key FROM pieces ORDER BY at LIMIT ?)",(MOST_PIECES//4,))
    out={"sha256":sha,"package":kind,"version":version,"size":path.stat().st_size,"files":len(rows),"rows":rows,"from_memory":{"whole":False,"files":had,"repeated":twice,"unpacked":unpacked},"seconds":took}
    if near:out["near"]=near
    if cut:out["partial"]=cut
    _learn(out);return out
def _learn(s):
    """What this package shows about its kind, without a name of it; and how the reading went. Never a reason to fail."""
    try:
        memory.ran(tool="assets",job="study",size=s["size"],settings={"files":s["files"],"known":s["from_memory"]["files"]},state="done",format=s["package"],seconds=s["seconds"],cut="partial" in s)
        forms=Counter(x["is"].get("format") for x in s["rows"] if x.get("is",{}).get("what")=="texture");games={x["is"].get("game") for x in s["rows"] if x.get("is",{}).get("what")=="model"}-{None}
        for f,_ in forms.most_common(6):
            if f:memory.add("technology",f"textures in {s['package']}",f"Packages of this kind and version carry textures in the format {f}.",applies={"format":s["package"],"technology_version":s["version"]},evidence=[{"kind":"observed","ref":"the study of a package on this computer","tool":"assets","tool_version":str(assets.ANALYSIS)}],by="engine")
        for g in sorted(games)[:3]:memory.add("technology",f"models in {s['package']}",f"Packages of this kind and version carry models written for {g}.",applies={"format":s["package"],"technology_version":s["version"]},evidence=[{"kind":"observed","ref":"the study of a package on this computer","tool":"assets","tool_version":str(assets.ANALYSIS)}],by="engine")
    except (ValueError,OSError):pass

# ---- what hangs on what

def _tail(name):
    """The part of a path that a game compares: models name a texture with or without the folder textures."""
    p=plain(name)
    for word in ("textures/","materials/","meshes/"):
        if p.startswith(word):return p[len(word):]
        if "/"+word in p:return p.rsplit("/"+word,1)[1]
    return p.lstrip("./")
def links(s,beside=()):
    """{file: files that name it} within the package, names that point to nothing in it, and the same for loose data files (plugins) beside it."""
    have={}
    for x in s["rows"]:have.setdefault(_tail(x["path"]),x["path"])
    stem={k.rsplit(".",1)[0]:v for k,v in have.items()};used={};out={};far=phyre.finder(have.values())
    sources=[(x["path"],x["is"].get("names",())) for x in s["rows"] if x.get("is",{}).get("names")]
    for p in beside:
        p=Path(p)
        if p.is_file() and p.stat().st_size<=assets.MOST_ONE and (d:=assets.plugin(p.read_bytes())):sources.append((p.name,d["names"]))
    for who,names in sources:
        for n in names:
            # An engine takes the .dds where a model says .tga, so the ending is not compared.
            t=_tail(n);hit=have.get(t) or stem.get(t.rsplit(".",1)[0]) or (far(n) if t.endswith(".phyre") else None)
            if hit:used.setdefault(hit,set()).add(who)
            else:out.setdefault(n,set()).add(who)
    return {"used_by":{k:sorted(v) for k,v in used.items()},"elsewhere":{k:sorted(v) for k,v in sorted(out.items())}}
def short(s,*,find=None,most=30,beside=()):
    """A study for a person or an agent: counts of everything, few rows."""
    rows=[x for x in s["rows"] if not find or plain(find) in plain(x["path"])];count=Counter(x["is"].get("what","not recognised") if "is" in x else "not read: "+x["note"] for x in s["rows"]);forms=Counter(x["is"]["format"] for x in s["rows"] if x.get("is",{}).get("what")=="texture" and "format" in x["is"]);l=links(s,beside)
    show=[{"path":x["path"],"size":x["size"],**({"note":x["note"]} if "note" in x else {}),**{k:v for k,v in x.get("is",{}).items() if k!="by"},**({"used_by":l["used_by"][x["path"]][:10]} if x["path"] in l["used_by"] else {})} for x in rows[:most]]
    return {"kind":"study","classification":"observed",**{k:s[k] for k in ("package","version","files","size","sha256","from_memory","seconds","near","partial") if k in s},"counts":dict(count.most_common()),"textures":dict(forms.most_common()),"named_but_elsewhere":len(l["elsewhere"]),"rows":show,"shown":f"{len(show)} of {len(rows)}"}
