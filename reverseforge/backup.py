"""The whole project in a second place, in versions, and back into another folder.

    PLACE/<slug>-<id>/  or the folder of the project in Google Drive      a store as in stores.py
        objects    each large file once, small ones together in packs, and the list of each version
        backups    one small record for each version, the newest last

A version names every file with its size, its SHA-256 and where its content lies. Only contents that the place does not have
travel, so a version after a small change is small. Nothing in the place is replaced. Only drop() removes: one version that
the person names, and the contents that no other version and no stored file needs. A restore writes into a new
folder, checks each file and makes project.json last: a folder that was cut off is no project yet, and the same call goes on.

Left out and told: keys (by name, or by what is in a small text), and what this computer can make again. Links are never followed.
"""
import contextlib
import errno
import json
import os
import re
import shutil
import sqlite3
import tempfile
import time
import uuid
import zlib
from pathlib import Path
from . import __version__,diagnostics,needs,policy,projects,stores
from .artifacts import _inside,_load,_root
from .evidence import digest_bytes,digest_object,is_link,load_object,patient
from .largefiles import MIB,stream_hash

HOME="private/backup"  # what this computer knows about the backups of this project; never part of one
SMALL=MIB;PACK=8*MIB;MOST=200_000;LIST=256*MIB;KEPT_LIST=2000
IDENT=re.compile(r"B-[0-9a-f]{16}");MARK=".rf-restore.json";LOCK=".rf-restore.lock"
EVERY=(15,60,240,1440)  # minutes between two backups that are made by themselves
SETTINGS={"auto":False,"place":None,"every":60,"include":[]}

# -- what belongs to a version
_AGAIN=re.compile(r"^(?!inputs/|runs/jobs/)(?:.*/)?(?:node_modules|__pycache__|\.venv)(?:/|$)|^runs/cache(?:/|$)|^private/(?:partial|opening|knowledge|backup|ghidra)(?:/|$)|^private/games/[^/]+/index\.sqlite$|^private/studio-worker[.-]|^private/.*\.lock$|(?:^|/)\.rf[.-]|\.sqlite-(?:wal|shm|journal)$|\.db-(?:wal|shm|journal)$")
_KEYS=re.compile(r"(?i)(?:^|/)(?:\.env(?:\.(?!example$|sample$|template$)[^/]+)?|id_(?:rsa|dsa|ecdsa|ed25519)|[^/]+\.(?:pem|pfx|p12|keystore|jks|kdbx)|credentials\.json|auth\.json|client_secret[^/]*\.json|\.netrc|\.npmrc|\.pypirc|\.git-credentials)$")
_KEY_IN=re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:sk-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|ya29\.[A-Za-z0-9_.-]{20,}|AIza[A-Za-z0-9_-]{35}|xox[abprs]-[A-Za-z0-9-]{10,}|AKIA[A-Z0-9]{16})\b|\b[a-z][a-z0-9+.-]{1,20}://[^\s/:@\"'<>]{1,100}:[^\s/@\"'<>]{3,200}@[A-Za-z0-9]")
QUEUE="private/queue.db"

def _names(root):
    """(files as (path, size, mtime_ns), what is left out as {path: reason}). A folder is told once."""
    files=[];left={};stack=[""]
    while stack:
        at=stack.pop()
        with os.scandir(root/at if at else root) as rows:rows=sorted(rows,key=lambda e:e.name)
        for e in rows:
            rel=f"{at}/{e.name}" if at else e.name
            if _AGAIN.search(rel):left[rel]="again";continue
            if is_link(e.path):left[rel]="link";continue
            if e.is_dir(follow_symlinks=False):stack.append(rel);continue
            try:s=os.stat(e.path,follow_symlinks=False)
            except FileNotFoundError:continue
            if not e.is_file(follow_symlinks=False):left[rel]="link";continue
            files.append((rel,s.st_size,s.st_mtime_ns))
            if len(files)>MOST:raise ValueError(f"The project has more than {MOST} files")
    return sorted(files),left
def _has_key(data):return b"\0" not in data[:4096] and _KEY_IN.search(data) is not None

class _Known:
    """SHA-256 of files that did not change since they were read, and the packs of one place."""
    def __init__(self,root):self.root=root;self.p=_inside(root,HOME+"/files.json")[1];self.rows=self._read(self.p).get("files",{})
    @staticmethod
    def _read(p):
        try:return load_object(p,LIST)
        except (OSError,ValueError):return {}
    def sha(self,rel,size,at):
        r=self.rows.get(rel);return r[2] if isinstance(r,list) and len(r)==3 and r[:2]==[size,at] else None
    def set(self,rel,size,at,sha):
        # A file that was just written can change again without a new time.
        if time.time_ns()-at>2*10**9:self.rows[rel]=[size,at,sha]
        else:self.rows.pop(rel,None)
    def save(self,alive):self.rows={k:v for k,v in self.rows.items() if k in alive};stores._write(self.root,self.p,{"files":self.rows})

def _state(root,store):
    """What is known about one place: {"packs": {sha: [pack, size, at]}, "seen": [versions of this copy]}"""
    d=_Known._read(_place_file(root,store));ok=d.get("store")==store
    return {"store":store,"packs":d["packs"] if ok and isinstance(d.get("packs"),dict) else {},"seen":d["seen"] if ok and isinstance(d.get("seen"),list) else [],"loose":d["loose"] if ok and isinstance(d.get("loose"),list) else [],"files":d.get("files") if ok else None}
def _place_file(root,store):return _inside(root,f"{HOME}/place-{store[:16]}.json")[1]
def _keep_state(root,s):stores._write(root,_place_file(root,s["store"]),s)

# -- settings and what happened last
def settings(root):
    root=_root(root);d=_Known._read(_inside(root,HOME+"/settings.json")[1]);return _good({**SETTINGS,**{k:v for k,v in d.items() if k in SETTINGS}})
def _good(s):
    if type(s["auto"]) is not bool or s["every"] not in EVERY or not isinstance(s["include"],list) or len(s["include"])>1000 or any(not isinstance(x,str) or len(x)>500 for x in s["include"]):raise ValueError("Invalid backup settings")
    if s["place"] is not None and (not isinstance(s["place"],str) or s["place"]!="gdrive:" and not os.path.isabs(s["place"])):raise ValueError("Use gdrive: or the full path of a folder")
    if s["auto"] and s["place"] is None:raise ValueError("Choose where the backups go first")
    return s
def configure(root,**changes):
    """Nothing is stored by this. Backups that are made by themselves need this yes, for exactly one place."""
    root=_root(root);s=_good({**settings(root),**changes})
    if s["auto"]:_where(root,s["place"])
    stores._write(root,_inside(root,HOME+"/settings.json")[1],s);return s
def last(root):
    d=_Known._read(_inside(_root(root),HOME+"/last.json")[1]);return d if d.get("state") else None
def note(root,state,**more):stores._write(root,_inside(root,HOME+"/last.json")[1],{"state":state,"at":int(time.time()),**more})

# -- what the person calls a version, and what its last check found. Both stay on this computer
def names(root):return {k:v for k,v in _Known._read(_inside(_root(root),HOME+"/names.json")[1]).items() if IDENT.fullmatch(k) and isinstance(v,str)}
def called(text):
    text=" ".join(str(text or "").split())
    if len(text)>80 or any(ord(c)<32 for c in text):raise ValueError("The name is too long")
    return text
def name(root,ident,text):
    root=_root(root);d=names(root);d[ident]=called(text);stores._write(root,_inside(root,HOME+"/names.json")[1],dict(list(d.items())[-KEPT_LIST:]));return {"version":ident,"name":d[ident]}
def checks(root):return {k:v for k,v in _Known._read(_inside(_root(root),HOME+"/checks.json")[1]).items() if IDENT.fullmatch(k) and isinstance(v,dict)}
def checked(root,ident,row):
    """Keep what a check found. One that could not finish does not hide the last one that did."""
    root=_root(root);d=checks(root);old=d.pop(ident,{});d[ident]=row if "error" not in row else {**old,"tried":row};stores._write(root,_inside(root,HOME+"/checks.json")[1],dict(list(d.items())[-200:]))

# -- places
def _slug(root):
    d=projects.status(root);return f"{d['slug'][:60]}-{d['project_id'][:8]}"
def _where(root,place):
    if place=="gdrive:":policy.allow(root,{"type":"drive"})  # before anything of the account is read
    return policy.allow(root,stores.place(place))
def _open(root,place,make=False):
    """The store of this project in a place that the person chose. In a folder of the computer each project gets a folder of its own, which only a backup makes."""
    w=_where(root,place);project=projects.status(root)["project_id"]
    if w["type"]!="folder":return stores.open_store(w,project,root)
    base=Path(w["path"])
    if not base.is_absolute():raise ValueError("Use gdrive: or the full path of a folder")
    if is_link(base) or not base.is_dir():raise ValueError("The folder of the backups is not there")
    base=base.resolve();stores._outside(root,base);to=base/_slug(root)
    if make:stores._make(base,to)
    elif not to.exists():return stores.FolderStore(to,project,root)  # empty, and nothing is written there
    return stores.open_store({"type":"folder","path":str(to)},project,root)
def places(place):
    """Projects that have a store in a place: [{project, name, place}]. place: a folder with backups, the folder of one, or gdrive:."""
    w=stores.place(place)
    if w["type"]!="folder":
        s=stores.provider(w["type"])(w["path"],"0"*32).open();return [{"project":p,"name":str(f.get("name") or "")[:120],"place":w} for f in s._projects() if re.fullmatch("[0-9a-f]{32}",p:=(f.get("appProperties") or {}).get("rfProject") or "")]
    base=Path(w["path"]);out=[]
    if is_link(base) or not base.is_dir():raise ValueError("The folder of the backups is not there")
    for p in [base,*sorted(base.iterdir())][:2001]:
        if is_link(p) or not (p/"store.json").is_file():continue
        with contextlib.suppress(OSError,ValueError):
            d=load_object(p/"store.json",65536)
            if d.get("kind")=="reverseforge-store" and re.fullmatch("[0-9a-f]{32}",str(d.get("project_id"))):out.append({"project":d["project_id"],"name":p.name,"place":{"type":"folder","path":str(p)}})
    return out
def _record(d,project):
    if not isinstance(d,dict) or d.get("kind")!="reverseforge-backup" or d.get("schema_version")!=1 or d.get("project_id")!=project or not IDENT.fullmatch(str(d.get("id"))):raise ValueError("Damaged record of a backup")
    w=d.get("list")
    if not isinstance(w,dict) or not re.fullmatch("[0-9a-f]{64}",str(w.get("sha256"))) or type(w.get("size")) is not int or not 0<w["size"]<=LIST or any(type(d.get(k)) is not int or d[k]<0 for k in ("at","files","bytes")):raise ValueError("Damaged record of a backup")
    return d
def title(r):return " ".join(str(r.get("name") or "").split())[:80]
def versions(store,limit=20):
    """The newest first. A damaged record is left out and counted."""
    if store.id is None:return {"versions":[],"more":False,"damaged":0}
    rows,more=store.snapshots(limit);out=[];bad=0
    for d in rows:
        try:out.append(_record(d,store.project))
        except ValueError:bad+=1
    return {"versions":out,"more":more,"damaged":bad}
def overview(root,*,online=False):
    root=_root(root);s=settings(root);r={"settings":s,"last":last(root),"storage":policy.settings(root)["storage"],"versions":None}
    if online and s["place"]:
        st=_open(root,s["place"]);v=versions(st);seen=_state(root,st.id)["seen"] if st.id else [];mine=names(root);done=checks(root);r["versions"]=[{k:x.get(k) for k in ("id","at","files","bytes","engine","whole","sent")}|{"left":len(x.get("left") or []),"own":x["id"] in seen,"by":x.get("by"),"name":mine.get(x["id"],title(x)),"check":done.get(x["id"])} for x in v["versions"]];r.update(more=v["more"],damaged=v["damaged"])
    return r

# -- a new version
class Stopped(Exception):pass
def _dump(root,folder):
    """The queue as one file that is whole, also while a worker writes in it."""
    p=_inside(root,QUEUE)[1]
    if not p.is_file():return None
    to=folder/"queue.db";a=sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True,timeout=30);b=sqlite3.connect(to)
    try:a.backup(b)
    finally:a.close();b.close()
    return to
def look(root,*,include=(),end=None,step=lambda **k:None):
    """What a version would have now. Reads small files, and large ones that are new or changed."""
    root=_root(root);files,left=_names(root);known=_Known(root);rows=[];total=sum(f[1] for f in files);done=0;include=set(include)
    step(files_total=len(files),bytes_total=total,bytes_done=0)
    for n,(rel,size,at) in enumerate(files):
        if end is not None and end.is_set():raise Stopped
        if rel not in include and _KEYS.search(rel):left[rel]="key";continue
        if rel==QUEUE:rows.append([rel,size,at,None]);continue
        sha=known.sha(rel,size,at)
        if sha is None:
            try:
                if size<=SMALL:
                    data=patient((root/rel).read_bytes);size=len(data)
                    if rel not in include and _has_key(data):left[rel]="key_inside";continue
                    sha=digest_bytes(data)
                else:sha=stream_hash(root/rel,lambda:(_ for _ in ()).throw(Stopped()) if end is not None and end.is_set() else None)["sha256"]
            except FileNotFoundError:continue
            except (PermissionError,ValueError):left[rel]="busy";continue
            known.set(rel,size,at,sha)
        rows.append([rel,size,at,sha]);done+=size
        if n%200==0:step(files_done=n,bytes_done=done)
    known.save({f[0] for f in files});return rows,left

def _pack(data):return zlib.compress(data,6)
def _unpack(data,size):
    d=zlib.decompressobj();out=d.decompress(data,size)
    if len(out)!=size or not d.eof and d.decompress(d.unconsumed_tail,1):raise ValueError("A pack of the backup is damaged")
    return out

def plan(root,place,*,include=None,end=None,step=lambda **k:None):
    """For the person, before anything leaves: how much, what is new for this place, and what stays out."""
    root=_root(root);s=settings(root);store=_open(root,place);rows,left=look(root,include=s["include"] if include is None else include,end=end,step=step);packs=_state(root,store.id)["packs"] if store.id else {}
    for x in (x for x in rows if x[0]==QUEUE):  # its file can change while nothing in it did
        with tempfile.TemporaryDirectory(prefix="backup-",dir=_partial(root),ignore_cleanup_errors=True) as t:
            if q:=_dump(root,Path(t)):x[1],x[3]=q.stat().st_size,stream_hash(q)["sha256"]
    new=[r for r in rows if r[3] is None or not (store.id and (r[3] in packs and store.has(*packs[r[3]][:2]) or r[1]>SMALL and store.has(r[3],r[1])))]
    v=versions(store,1)["versions"];seen=_state(root,store.id)["seen"] if store.id else []
    return {"place":store.describe(),"files":len(rows),"bytes":sum(r[1] for r in rows),"new_files":len(new),"new_bytes":sum(r[1] for r in new),"left":[{"path":k,"why":w} for k,w in sorted(left.items(),key=lambda x:(x[1]=="again",x[0]))][:1000],"newest":v[0]["at"] if v else None,"conflict":bool(v) and v[0]["id"] not in seen}

def save(root,place,*,authorized,budget=None,anyway=False,by="person",name="",end=None,step=lambda **k:None):
    """One more version. (record, or None if nothing changed since the last one of this copy)"""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);name=called(name);base=_inside(root,HOME)[1];stores._make(root,base);fd=projects.open_lock(_inside(root,HOME+"/backup.lock")[1]);tmp=None
    try:
        if not projects.take_lock(fd):raise ValueError("A backup of this project is already running")
        store=_open(root,place,make=True)
        with store.lock():
            store.begin();s=_state(root,store.id);budget=budget or [None]
            v=versions(store,1)["versions"]
            if v and v[0]["id"] not in s["seen"] and not anyway:raise ValueError("Another copy of this project stored a newer backup here. Look at both before you go on")
            step(phase="look");rows,left=look(root,include=settings(root)["include"],end=end,step=step);tmp=Path(tempfile.mkdtemp(prefix="backup-",dir=_partial(root)))
            q=_dump(root,tmp);files=[];pending=[];big=[];packs=s["packs"]
            for rel,size,at,sha in rows:
                src=root/rel
                if rel==QUEUE:
                    if q is None:continue
                    src=q;h=stream_hash(q);size,sha=h["size"],h["sha256"]
                row=[rel,size,sha,int(at//10**9),None]
                if size>SMALL:
                    if not store.has(sha,size):big.append((row,src))
                elif sha in packs and store.has(*packs[sha][:2]):row[4]=packs[sha]
                else:pending.append((row,src))
                files.append(row)
            same=lambda:digest_object([r[:3] for r in files]+sorted(list(x) for x in left.items() if x[1]!="again"))
            if same()==s["files"] and v and v[0]["id"]==s["seen"][-1] and not pending and not big:return None
            need=sum(r[1] for r,_ in pending)+sum(r[1] for r,_ in big);store.room(need);step(phase="store",files_total=len(pending)+len(big),files_done=0,bytes_total=need,bytes_done=0);sent=base_=0;n=0
            def ship(p,sha,size,credit):
                nonlocal base_,sent
                if not store.has(sha,size):
                    if not store.put(p,sha,size,budget(base_) if callable(budget) else budget)[0]:raise Stopped
                    sent+=size
                base_+=credit;step(bytes_done=min(base_,need),files_done=n)
            # Small files travel together. A pack is cut at the same places again, so that one that was cut off goes on.
            group=[];buf=bytearray()
            def flush():
                nonlocal n
                if not group:return
                raw=bytes(buf);data=_pack(raw);sha=digest_bytes(data);p=tmp/"pack";p.write_bytes(data)
                n+=len(group);ship(p,sha,len(data),len(raw))
                for row,at in group:packs[row[2]]=row[4]=[sha,len(data),at,len(raw)]
                _keep_state(root,s);group.clear();buf.clear()
            seen={}
            for row,src in pending:
                if end is not None and end.is_set():raise Stopped
                if row[2] in packs:row[4]=packs[row[2]];continue
                if row[2] in seen:seen[row[2]].append(row);continue
                try:data=patient(src.read_bytes)
                except FileNotFoundError:files.remove(row);continue
                except PermissionError:left[row[0]]="busy";files.remove(row);continue
                if digest_bytes(data)!=row[2]:  # it went on meanwhile: the version takes what is there now
                    if len(data)>SMALL or row[0] not in settings(root)["include"] and _has_key(data):left[row[0]]="busy";files.remove(row);continue
                    row[1:3]=[len(data),digest_bytes(data)]
                if len(buf)+len(data)>PACK:flush()
                seen[row[2]]=[row];group.append((row,len(buf)));buf+=data
            flush()
            for rows_ in seen.values():
                for r in rows_[1:]:r[4]=rows_[0][4]
            for row,src in big:
                if end is not None and end.is_set():raise Stopped
                n+=1
                try:ship(src,row[2],row[1],row[1])
                except FileNotFoundError:files.remove(row)
                except (PermissionError,ValueError) as e:
                    if isinstance(e,ValueError) and "changed" not in str(e) and "match" not in str(e):raise
                    left[row[0]]="busy";files.remove(row)
            ident="B-"+uuid.uuid4().hex[:16];p=projects.status(root);doc=json.dumps({"schema_version":1,"id":ident,"project_id":p["project_id"],"files":files},ensure_ascii=False,separators=(",",":")).encode();data=_pack(doc);lp=tmp/"list";lp.write_bytes(data);sha=digest_bytes(data)
            if len(doc)>LIST:raise ValueError("The list of the backup is too large")
            step(phase="list");base_=need;ship(lp,sha,len(data),0);told=sorted(left.items(),key=lambda x:(x[1]=="again",x[0]))
            r={"schema_version":1,"kind":"reverseforge-backup","id":ident,"project_id":p["project_id"],"slug":p["slug"],"title":p["title"],"at":int(time.time()),"engine":__version__,"by":by,**({"name":name} if name else {}),"after":v[0]["id"] if v else None,"files":len(files),"bytes":sum(f[1] for f in files),"sent":sent,"left":[list(x) for x in told if x[1]!="again"][:200],"whole":not any(w=="busy" for w in left.values()),"list":{"sha256":sha,"size":len(data),"bytes":len(doc)}}
            store.snapshot(r);s["seen"]=[*s["seen"],ident][-KEPT_LIST:];s["files"]=same() if r["whole"] else None;_keep_state(root,s);return r
    finally:
        os.close(fd)
        if tmp:shutil.rmtree(tmp,ignore_errors=True)
def _partial(root):p=_inside(root,"private/partial")[1];stores._make(root,p);return p

# -- look at one, and bring it back
def _list(store,r,folder,budget):
    """The files of a version, checked before anything is written."""
    w=r["list"];p=folder/"list"
    if not p.is_file() or stream_hash(p)!={"size":w["size"],"sha256":w["sha256"]}:
        p.unlink(missing_ok=True)
        if not store.get(w["sha256"],w["size"],folder,p,folder/"partial",budget)[0]:raise Stopped
    n=w.get("bytes")
    if type(n) is not int or not 0<n<=LIST:raise ValueError("Damaged record of a backup")
    d=json.loads(_unpack(p.read_bytes(),n))
    if d.get("id")!=r["id"] or d.get("project_id")!=r["project_id"] or not isinstance(d.get("files"),list) or len(d["files"])>MOST:raise ValueError("The list of this backup is damaged")
    seen=set()
    for f in d["files"]:
        ok=isinstance(f,list) and len(f)==5 and isinstance(f[0],str) and type(f[1]) is int and f[1]>=0 and re.fullmatch("[0-9a-f]{64}",str(f[2])) and type(f[3]) is int
        if ok and f[4] is not None:ok=isinstance(f[4],list) and len(f[4])==4 and re.fullmatch("[0-9a-f]{64}",str(f[4][0])) and all(type(x) is int and x>=0 for x in f[4][1:]) and f[4][2]+f[1]<=f[4][3]<=PACK and 0<f[4][1]<=2*PACK
        if not ok or f[0].casefold() in seen and os.name=="nt" or f[0] in seen or f[0].split("/")[0] in (MARK,".rf.lock"):raise ValueError("The list of this backup is damaged")
        seen.add(f[0].casefold() if os.name=="nt" else f[0])
    if "project.json" not in seen:raise ValueError("This backup has no project")
    return d["files"]
def find(store,ident=None):
    v=versions(store,1 if ident is None else 1000)["versions"];r=next((x for x in v if ident in (None,x["id"])),None)
    if r is None:raise ValueError("This backup is not there")
    return r
def check(store,ident=None,*,folder,end=None,step=lambda **k:None):
    """Is every content of a version still there, whole? A folder is read; Google tells the SHA-256 that it has."""
    r=find(store,ident)
    with tempfile.TemporaryDirectory(dir=folder) as t:files=_list(store,r,Path(t),[None])
    start=time.monotonic();want={};bad={"missing":set(),"damaged":set(),"unread":set()}
    for f in files:want.setdefault((f[4][0],f[4][1]) if f[4] else (f[2],f[1]),[]).append(f[0])
    step(files_total=len(files),files_done=0);done=0
    for (sha,size),names in want.items():
        if end is not None and end.is_set():raise Stopped
        try:why="missing" if not store.has(sha,size) else None if store.verify(sha,size) else "damaged"
        except (OSError,ValueError):why="unread"
        if why:bad[why].update(names)
        done+=len(names);step(files_done=done)
    every=set().union(*bad.values());return {"id":r["id"],"at":r["at"],"files":len(files),"bytes":sum(f[1] for f in files),"contents":len(want),"stored_bytes":sum(k[1] for k in want),"seconds":round(time.monotonic()-start,1),"asked":store.type,"bad":sorted(every)[:200],"bad_count":len(every),**{k:len(v) for k,v in bad.items()}}

def _parts(files,r):
    """Every content that a version needs, once: {hash: size}"""
    return {**{(f[4][0] if f[4] else f[2]):(f[4][1] if f[4] else f[1]) for f in files},r["list"]["sha256"]:r["list"]["size"]}
def drop_plan(root,store,ident,*,folder,end=None,step=lambda **k:None):
    """What would go with one version. Every other version is read first; one that cannot be read stops this, because what it needs is not known."""
    if store.id is None:raise ValueError("This backup is not there")
    v=versions(store,1000)
    if v["damaged"] or v["more"]:raise ValueError("A version here is damaged or there are too many, so what they need is not known. Nothing was removed")
    r=next((x for x in v["versions"] if x["id"]==ident),None);need=set();own={}
    if r is None:raise ValueError("This backup is not there")
    step(files_total=len(v["versions"]),files_done=0)
    for n,x in enumerate(v["versions"]):
        if end is not None and end.is_set():raise Stopped
        with tempfile.TemporaryDirectory(dir=folder) as t:parts=_parts(_list(store,x,Path(t),[None]),x)
        if x is r:own=parts
        else:need|=set(parts)
        step(files_done=n+1)
    # The files that were sent one by one lie in the same store: by its list, and by the register of this computer.
    sheet=store.current("manifest") if store.type!="folder" else load_object(store.path/"manifest.json",16*MIB) if (store.path/"manifest.json").is_file() else None
    for f in [*((sheet or {}).get("files") or []),*(x for x in _load(root)["items"] if store.id in x["stored"])]:need.add(f["sha256"])
    loose={sha:size for sha,size in _state(root,store.id)["loose"]};go=sorted((sha,size) for sha,size in {**loose,**own}.items() if sha not in need)
    return {"id":ident,"at":r["at"],"files":r["files"],"bytes":r["bytes"],"own":ident in _state(root,store.id)["seen"],"left":len(v["versions"])-1,"contents":len(go),"free_bytes":sum(x[1] for x in go),"shared":len(set(own)&need),"trash":store.type!="folder","approve":digest_object([store.id,ident,go,sorted(x["id"] for x in v["versions"])])[:16]},go
def drop(root,store,ident,approve,*,authorized,folder,end=None,step=lambda **k:None):
    """Remove one version: first its record, then the contents that only it had. Cut off in the middle, the rest goes with the next one."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root)
    with store.lock():
        plan,go=drop_plan(root,store,ident,folder=folder,end=end,step=step)
        if plan["approve"]!=approve:raise ValueError("The backups changed since this was shown. Look at it again. Nothing was removed")
        s=_state(root,store.id);s["loose"]=[list(x) for x in go];_keep_state(root,s)
        if not store.forget(ident):raise ValueError("This backup is not there")
        gone={x[0] for x in go};s["packs"]={k:v for k,v in s["packs"].items() if v[0] not in gone};s["seen"]=[x for x in s["seen"] if x!=ident];s["files"]=None;_keep_state(root,s);step(phase="remove",files_total=len(go),files_done=0)
        for n,(sha,_) in enumerate(go):store.take(sha);step(files_done=n+1)
        s["loose"]=[];_keep_state(root,s)
    for p in ("names","checks"):
        d=_Known._read(_inside(root,f"{HOME}/{p}.json")[1])
        if d.pop(ident,None) is not None:stores._write(root,_inside(root,f"{HOME}/{p}.json")[1],d)
    old=last(root)
    if old and old.get("stored_id")==ident:
        rows=versions(store,1)["versions"];note(root,"gone" if not rows else old["state"],**{k:v for k,v in old.items() if k not in ("state","at","stored_at","stored_id")},**({"stored_at":rows[0]["at"],"stored_id":rows[0]["id"]} if rows else {}))
    return {k:plan[k] for k in ("id","contents","free_bytes","left","trash")}

def restore(where,folder,ident=None,*,authorized,budget=None,end=None,step=lambda **k:None):
    """where: a row of places(). folder: a new one, or one that a restore of the same version left unfinished."""
    if not authorized:raise ValueError("Explicit authorization required")
    store=stores.open_store(where["place"],where["project"])
    if store.id is None:raise ValueError("There is no backup in this place")
    r=find(store,ident);folder=Path(folder)
    if not folder.is_absolute() or not folder.parent.is_dir():raise ValueError("Choose an existing folder for the restored project")
    mark=folder/MARK;mine={"schema_version":1,"id":r["id"],"project":r["project_id"]}
    if folder.exists():
        if is_link(folder) or not folder.is_dir() or not mark.is_file() or load_object(mark,65536)!=mine:raise ValueError("Choose a new folder. Nothing that is there is replaced")
    else:folder.mkdir(mode=0o700);stores._write(folder,mark,mine)
    folder=folder.resolve();get=(lambda b:budget(b)) if callable(budget) else (lambda b:budget or [None])
    fd=projects.open_lock(folder/LOCK)
    try:
        if not projects.take_lock(fd):raise ValueError("This folder is being restored already")
        tmp=folder/"private/partial/restore";stores._make(folder,tmp);step(phase="list");files=_list(store,r,tmp,get(0));total=sum(f[1] for f in files);have=0;todo=[];bad=[]
        step(phase="look",files_total=len(files),bytes_total=total,bytes_done=0,files_done=0)
        for f in files:
            if end is not None and end.is_set():raise Stopped
            try:p=_inside(folder,f[0])[1]
            except ValueError:bad.append(f[0]);continue
            if p.is_file() and p.stat().st_size==f[1] and stream_hash(p)["sha256"]==f[2]:have+=f[1]
            elif f[0]!="project.json" and p.exists():raise ValueError("A file in the folder is not from this backup: "+f[0])
            else:todo.append((f,p))
        stores._room(folder,sum(f[1] for f,_ in todo));done=len(files)-len(todo);todo.sort(key=lambda x:(x[0][0]=="project.json",x[0][4] is None,(x[0][4] or [""])[0],x[0][0]));now=[None,b""];step(phase="fetch",files_done=done,bytes_done=have)
        def write(f,p,data=None,src=None):
            stores._make(folder,p.parent);t=p.with_name(f".rf-{uuid.uuid4().hex}")
            try:
                if data is not None:
                    with t.open("xb") as o:o.write(data)
                else:os.replace(src,t)
                os.utime(t,(f[3],f[3]));patient(os.replace,t,p)
            finally:t.unlink(missing_ok=True)
        for f,p in todo:
            if end is not None and end.is_set():raise Stopped
            if f[4]:
                sha,size,at,raw=f[4]
                if now[0]!=sha:
                    q=tmp/sha
                    if not q.is_file() and not store.get(sha,size,folder,q,tmp/"partial",get(have))[0]:raise Stopped
                    now=[sha,_unpack(q.read_bytes(),raw)];q.unlink()
                data=now[1][at:at+f[1]]
                if digest_bytes(data)!=f[2]:raise ValueError("A file of the backup is damaged: "+f[0])
                write(f,p,data)
            else:
                q=tmp/f[2]
                if not store.get(f[2],f[1],folder,q,tmp/"partial",get(have))[0]:raise Stopped
                write(f,p,src=q)
            have+=f[1];done+=1;step(files_done=done,bytes_done=have)
        if projects.status(folder)["project_id"]!=r["project_id"]:raise ValueError("This backup is of another project")
        for d in ("inputs","runs","private"):stores._make(folder,folder/d)
        shutil.rmtree(folder/"private/partial",ignore_errors=True)
        s={**_state(folder,store.id),"seen":[r["id"]],"packs":{f[2]:f[4] for f in files if f[4]},"files":None};_keep_state(folder,s);mark.unlink()
    finally:os.close(fd)
    (folder/LOCK).unlink(missing_ok=True);index=None;step(phase="index")
    if any(f[0].startswith("runs/") for f in files):
        from . import knowledge
        try:index=len(knowledge.rebuild(folder,authorized=True)["runs"])
        except (ValueError,OSError,sqlite3.DatabaseError):index=0  # there was nothing to index
    from .teams import Teams
    t=Teams();talks=t.chats.moved(folder);tasks=t.moved(folder)
    return {"folder":str(folder),"project":r["project_id"],"conversations":talks,"tasks":tasks,"id":r["id"],"at":r["at"],"files":len(files)-len(bad),"bytes":total,"names_refused":bad[:50],"left":r["left"],"indexed":index}

# -- by itself
def signature(root):
    """Changes when a file of the project does. Cheap: no file is opened."""
    files,_=_names(_root(root));return digest_object([list(f) for f in files])
def due(root,now=None):
    """Whether a backup by itself is due: enough time since the last try, or work of a team that ended since then."""
    s=settings(root)
    if not s["auto"]:return False
    l=last(root);now=now or time.time()
    if l is None or l["state"] in ("running","cut_off") or now-l["at"]>=s["every"]*60:return True  # the Studio was closed in the middle
    if now-l["at"]<120:return False
    base=_inside(_root(root),"private/agents")[1]
    for p in base.iterdir() if base.is_dir() else []:
        f=p/"team.json"
        with contextlib.suppress(OSError,ValueError):
            if p.name.startswith("T-") and not is_link(p) and f.stat().st_mtime>l["at"] and load_object(f,16*MIB).get("state")!="running":return True
    return False
