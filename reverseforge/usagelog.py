"""What each answer of an agent used, one row for one answer, kept in the project without a word of the conversation.

    private/usage/answers.jsonl    time, conversation, task, phase, account, model, effort and the numbers of the program

The conversation is the source: its events are read once and the row gets a fixed name, so nothing counts twice. The row stays
when the conversation is deleted, until the person deletes this history too. No number here is the quota of a subscription.
"""
import contextlib
import csv
import json
import os
import time
import uuid
from pathlib import Path
from . import projects,stores
from .artifacts import _inside
from .evidence import is_link,patient

FILE="private/usage/answers.jsonl"
NUMBERS=("input","cached","written","output","calls","largest","tool_bytes","studio_bytes")
FIELDS=("id","at","chat","task","phase","provider","profile","model","wanted","effort","state","ms",*NUMBERS,"partial")
_known={};_seen={}
_count=lambda v:v if type(v) is int and v>=0 else 0
_word=lambda v,most=100:v[:most] if isinstance(v,str) and v else None

@contextlib.contextmanager
def _door(root):
    p=_inside(root,FILE)[1];stores._make(root,p.parent);fd=projects.open_lock(p.with_name("lock"))
    try:projects.take_lock(fd);yield p
    finally:os.close(fd)
def rows(root):
    """Every row, in the order of writing. A line that cannot be read is left out; the others stay."""
    p=_inside(root,FILE)[1]
    if not p.is_file() or is_link(p):return []
    s=p.stat();key=(s.st_size,s.st_mtime_ns,s.st_ino)
    if (old:=_known.get(str(p))) and old[0]==key:return old[1]
    out={}
    with p.open("rb") as f:
        for line in f:
            try:r=json.loads(line)
            except ValueError:continue
            if isinstance(r,dict) and isinstance(r.get("id"),str) and isinstance(r.get("chat"),str):out.setdefault(r["id"],{**dict.fromkeys(FIELDS),**{k:r.get(k) for k in FIELDS},**{k:_count(r.get(k)) for k in NUMBERS},"partial":r.get("partial") is True})
    if len(_known)>200:_known.clear()
    _known[str(p)]=(key,list(out.values()));return _known[str(p)][1]

def of_events(chat,events,running=False):
    """The rows of one conversation from its events. chat: id, provider, profile, settings; task: whose conversation it is, if a task has it."""
    out=[];open_=[];n=0;model=None;sent=0;about={};began=None
    def close(state,at):
        for r in open_:r.update(state=state,ms=1000*max(0,at-began) if began and at else None)
        out.extend(open_);open_.clear()
    for e in events:
        k=e.get("kind")
        if k=="user":close("interrupted",None);sent=_count((e.get("sent") or {}).get("studio"));about=e["about"] if isinstance(e.get("about"),dict) else {};began=_count(e.get("at"))
        elif k=="session":model=_word(e.get("model")) or model
        elif k=="tokens":
            s=chat.get("settings") or {};open_.append({"id":f"{chat['id']}:{n}","at":_count(e.get("at")),"chat":chat["id"],"task":_word(about.get("task"),40) or chat.get("task"),"phase":_word(about.get("phase"),20),"provider":chat["provider"],"profile":chat["profile"],"model":model,"wanted":_word(about.get("model")) if about else _word(s.get("model")),"effort":_word(about.get("effort")) if about else _word(s.get("effort")),"state":None,"ms":None,
                **{x:_count(e.get(x)) for x in NUMBERS},"studio_bytes":sent,"partial":"calls" not in e});n+=1;sent=0  # older rows of Codex hold only the last call of an answer
        elif k=="end":close(_word(e.get("state"),20),_count(e.get("at")))
    if not running:close("interrupted",None)
    return out
def sync(root,chats,folder,running=()):
    """Take over what is new in these conversations. folder(id) is the private folder of one."""
    new=[]
    for c in chats:
        p=folder(c["id"])/"events.jsonl"
        if not p.is_file() or is_link(p):continue
        s=p.stat();key=(s.st_size,s.st_mtime_ns,c["id"] in running,c.get("task"))
        if _seen.get(str(p))==key:continue
        with p.open("rb") as f:lines=[x for x in f if any(w in x for w in (b'"user"',b'"session"',b'"tokens"',b'"end"'))]
        events=[]
        for x in lines:
            with contextlib.suppress(ValueError):
                e=json.loads(x)
                if isinstance(e,dict):events.append(e)
        new.append((str(p),key,of_events(c,events,c["id"] in running)))
    if not new:return
    if any(r for _,_,r in new):
        with _door(root) as p:
            have={r["id"] for r in rows(root)};more=[r for _,_,v in new for r in v if r["id"] not in have]
            if more:
                broken=p.is_file() and p.stat().st_size>0 and p.read_bytes()[-1:]!=b"\n"
                with p.open("a",encoding="utf-8",newline="\n") as f:f.write(("\n" if broken else "")+"".join(json.dumps(r,ensure_ascii=False)+"\n" for r in more));f.flush();os.fsync(f.fileno())
    if len(_seen)>5000:_seen.clear()
    _seen.update({p:k for p,k,_ in new})

def forget(root,keep,*,authorized):
    """Delete the rows of conversations that are not there any more. keep: the ones that are; their rows would only come back."""
    if not authorized:raise ValueError("Explicit authorization required")
    keep=set(keep)
    with _door(root) as p:
        v=rows(root);stay=[r for r in v if r["chat"] in keep]
        if len(stay)==len(v):return {"removed":0}
        tmp=p.with_name(f".{uuid.uuid4().hex}.part")
        try:tmp.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in stay),encoding="utf-8",newline="\n");patient(os.replace,tmp,p)
        finally:tmp.unlink(missing_ok=True)
    return {"removed":len(v)-len(stay)}
def export(root,folder,name,*,authorized):
    """The rows as a table for a spreadsheet, for comparing before and after. Nothing there is replaced."""
    if not authorized:raise ValueError("Explicit authorization required")
    folder=Path(folder)
    if not folder.is_absolute() or not folder.is_dir():raise ValueError("Choose a folder that exists")
    v=rows(root)
    if not v:raise ValueError("There are no numbers yet")
    for n in range(1,1000):
        to=folder/(f"{name}.csv" if n==1 else f"{name} ({n}).csv")
        try:f=to.open("x",encoding="utf-8-sig",newline="")
        except FileExistsError:continue
        with f:
            w=csv.writer(f);w.writerow((*FIELDS[:1],"time",*FIELDS[2:]))
            for r in v:w.writerow([r["id"],time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(r["at"])),*(("'"+x if isinstance(x,str) and x[:1] in "=+-@" else x) for x in (r[k] for k in FIELDS[2:]))])
        return {"path":str(to),"rows":len(v)}
    raise ValueError("Too many files with this name in the folder")
