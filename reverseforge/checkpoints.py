"""Checkpoints of a task of agents: where it stood, and the files that were made, so that work can go on after anything.

    PROJECT/private/agents/T-…/checkpoints/K-00001-….json    the state of the task and the list of files, with an own SHA-256
    PROJECT/private/agents/T-…/checkpoints/objects/<sha256>  each content once, whatever its name and in however many checkpoints

The files come first and the list last, each in one step: an interruption leaves the older checkpoints as they were. Nothing
is trusted that does not have its recorded SHA-256. A damaged or missing one is told, never used. Only a person deletes one.
"""
import difflib
import hashlib
import json
import os
import re
import shutil
import time
import uuid
from pathlib import Path
from . import stores
from .artifacts import _inside
from .evidence import bytes_of,is_link,load_object
from .largefiles import MIB,stream_hash

IDENT=re.compile(r"K-(\d{5})-[0-9a-f]{8}")
MOST=99_999;BIGGEST=512*MIB;ROOM=256*MIB;SHOWN=400_000;LINES=3000
def _sum(d):return hashlib.sha256(json.dumps(d,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode("utf-8","surrogatepass")).hexdigest()
def _base(root,task):return _inside(root,f"private/agents/{task}/checkpoints")[1]
def _object(root,task,sha):
    if not re.fullmatch("[0-9a-f]{64}",sha):raise ValueError("Invalid checkpoint")
    return _inside(root,f"private/agents/{task}/checkpoints/objects/{sha}")[1]
def _names(root,task):
    b=_base(root,task);return sorted(p.name[:-5] for p in b.iterdir() if p.suffix==".json" and IDENT.fullmatch(p.name[:-5]) and not is_link(p)) if b.is_dir() else []

def _store(root,task,p,sha,size):
    """One content, copied and checked. True if it is new."""
    to=_object(root,task,sha)
    if to.is_file() and not is_link(to) and stream_hash(to)["sha256"]==sha:return False
    stores._make(root,to.parent);tmp=to.with_name(f".{uuid.uuid4().hex}.part")
    try:
        with p.open("rb") as a,tmp.open("xb") as b:shutil.copyfileobj(a,b,MIB);b.flush();os.fsync(b.fileno())
        if stream_hash(tmp)["sha256"]!=sha:raise ValueError("A file changed while the checkpoint was made: "+p.name)
        stores.patient(os.replace,tmp,to);return True
    finally:tmp.unlink(missing_ok=True)

def save(root,task,team,work,files,*,why,by="engine",title="",whole=True):
    """team: the state as it is in team.json. files: [{path,size}] below the folder work."""
    names=_names(root,task);n=int(IDENT.fullmatch(names[-1])[1])+1 if names else 1
    if n>MOST:raise ValueError("Too many checkpoints in this task")
    if files and shutil.disk_usage(root).free<sum(f["size"] for f in files if f["size"]<=BIGGEST)+ROOM:raise ValueError("Not enough free disk space for a checkpoint")
    rows=[]
    for f in files:
        p=Path(work)/f["path"]
        if is_link(p) or not p.is_file():whole=False;continue
        h=stream_hash(p);row={"path":f["path"],"size":h["size"],"sha256":h["sha256"]}
        if h["size"]>BIGGEST:row["kept"]=False
        else:_store(root,task,p,h["sha256"],h["size"])
        rows.append(row)
    ident=f"K-{n:05d}-{uuid.uuid4().hex[:8]}";d={"schema_version":1,"id":ident,"n":n,"task":task,"at":int(time.time()),"why":why,"by":by,"title":title,"team":team,"files":rows,"whole":whole and all(r.get("kept",True) for r in rows)}
    stores._write(root,_base(root,task)/f"{ident}.json",{"sum":_sum(d),"checkpoint":d});return d

def load(root,task,ident):
    if not isinstance(ident,str) or not IDENT.fullmatch(ident):raise ValueError("Invalid checkpoint")
    p=_base(root,task)/f"{ident}.json"
    if is_link(p) or not p.is_file():raise ValueError("This checkpoint does not exist any more")
    try:
        x=load_object(p,16*MIB);d=x["checkpoint"]
        if x["sum"]!=_sum(d) or d["schema_version"]!=1 or d["id"]!=ident or d["task"]!=task:raise ValueError
    except (OSError,ValueError,KeyError,TypeError):raise ValueError("This checkpoint is damaged and is not used") from None
    return d
def bad(root,task,d):
    """Names of the files whose content is not there any more as it was."""
    out=[]
    for f in d["files"]:
        p=_object(root,task,f["sha256"])
        if not f.get("kept",True) or is_link(p) or not p.is_file() or stream_hash(p)["sha256"]!=f["sha256"]:out.append(f["path"])
    return out
def rows(root,task):
    """The newest first. A damaged one is in the list, with nothing but its name."""
    out=[]
    for i in reversed(_names(root,task)):
        try:d=load(root,task,i);t=d["team"];out.append({**{k:d[k] for k in ("id","n","at","why","by","title","whole")},"ok":True,"files":len(d["files"]),"bytes":sum(f["size"] for f in d["files"]),"step":t.get("step"),"round":t.get("round"),"state":t.get("state"),"next":t.get("next"),"done":sum(1 for s in t.get("steps") or [] if s.get("state")=="done")})
        except (ValueError,KeyError,TypeError,AttributeError):out.append({"id":i,"n":int(IDENT.fullmatch(i)[1]),"ok":False})
    b=_base(root,task)/"objects";return {"checkpoints":out,"bytes":bytes_of(b.iterdir()) if b.is_dir() else 0}
def newest(root,task):
    """The newest one that can be read, with all of its files, or None."""
    for i in reversed(_names(root,task)):
        try:d=load(root,task,i)
        except ValueError:continue
        if not bad(root,task,d):return d
    return None
def put(root,task,d,folder):
    """Copy the files of a checkpoint into a folder. Nothing that is there is replaced."""
    if b:=bad(root,task,d):raise ValueError("Files of this checkpoint are missing or damaged: "+", ".join(b[:5]))
    for f in d["files"]:
        to=_inside(root,(folder/f["path"]).relative_to(root).as_posix())[1];stores._make(root,to.parent)
        with _object(root,task,f["sha256"]).open("rb") as a,to.open("xb") as b:shutil.copyfileobj(a,b,MIB)
def remove(root,task,ident):
    """Only this one. A content that no other checkpoint has goes too; if another list cannot be read, every content stays."""
    if not isinstance(ident,str) or not IDENT.fullmatch(ident):raise ValueError("Invalid checkpoint")
    p=_base(root,task)/f"{ident}.json"
    if is_link(p) or not p.is_file():raise ValueError("This checkpoint does not exist any more")
    p.unlink();used=set();freed=0
    try:
        for i in _names(root,task):used|={f["sha256"] for f in load(root,task,i)["files"]}
    except ValueError:return {"removed":ident,"freed":0}
    b=_base(root,task)/"objects"
    for q in b.iterdir() if b.is_dir() else []:
        if q.name not in used and not is_link(q) and q.is_file():freed+=q.stat().st_size;q.unlink()
    return {"removed":ident,"freed":freed}

# -- differences
def compare(a,b):
    """a and b: rows with path, size and sha256."""
    a={f["path"]:f for f in a};b={f["path"]:f for f in b};out=[]
    for p in sorted(set(a)|set(b)):
        x,y=a.get(p),b.get(p)
        if x and y and x["sha256"]==y["sha256"]:continue
        out.append({"path":p,"change":"added" if not x else "removed" if not y else "changed","before":x and x["size"],"after":y and y["size"]})
    return out
def _lines(p):
    if p is None:return []
    if p.stat().st_size>4*MIB:return None
    try:t=p.read_bytes().decode("utf-8")
    except UnicodeDecodeError:return None
    return None if "\0" in t else t.splitlines()
def whole(p,path):
    """One version of a file, from its first line. {path, text, cut, lines}; text is None when it is not text or is too large."""
    x=_lines(p)
    if x is None:return {"path":path,"text":None,"cut":False,"lines":None}
    n=size=0
    for line in x:
        size+=len(line)+1
        if size>SHOWN:break
        n+=1
    return {"path":path,"text":"\n".join(x[:n]),"cut":n<len(x),"lines":len(x)}
def diff(a,b,path):
    """Text of the change of one file. a and b: where the contents are, or None if it was not there."""
    x,y=_lines(a),_lines(b)
    if x is None or y is None:return {"path":path,"text":None,"cut":False}
    if len(x)+len(y)>60_000:return {"path":path,"text":None,"cut":True}
    out=[];size=0
    for line in difflib.unified_diff(x,y,"before/"+path,"after/"+path,lineterm=""):
        size+=len(line)
        if len(out)>=LINES or size>SHOWN:return {"path":path,"text":"\n".join(out),"cut":True}
        out.append(line)
    return {"path":path,"text":"\n".join(out),"cut":False}
