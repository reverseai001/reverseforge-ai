"""What everybody who works on a project should know: decisions, facts with their kind of evidence, and open points.

    PROJECT/private/agents/notes.json

An agent can only propose. A person accepts, and only accepted notes go to agents, as data. Nothing is deleted: a note that
is not valid any more is marked as dropped.
"""
import re
import time
import uuid
from . import projects,stores
from .artifacts import _inside
from .evidence import load_object
from .largefiles import MIB

FILE="private/agents/notes.json"
KINDS=("decision","observed","inferred","hypothesis","todo")  # observed, inferred, hypothesis: as in AGENTS.md
STATES=("proposed","accepted","dropped")
MOST=1000;LONG=500;TOLD=6000
_LINE=re.compile(r"^\s*(?:[-*]\s*)?NOTE \((%s)\):\s*(\S.*)$"%"|".join(KINDS),re.M)

def _read(root):
    p=_inside(root,FILE)[1];d=load_object(p,8*MIB) if p.exists() else {"schema_version":1,"notes":[]}
    if set(d)!={"schema_version","notes"} or d["schema_version"]!=1 or not isinstance(d["notes"],list) or any(not isinstance(n,dict) or n.get("kind") not in KINDS or n.get("state") not in STATES or not isinstance(n.get("text"),str) for n in d["notes"]):raise ValueError("The notes of this project are damaged")
    return d["notes"]
def _clean(text):
    if not isinstance(text,str) or not (t:=re.sub(r"\s+"," ",text).strip()) or len(t)>LONG or not t.isprintable():raise ValueError(f"A note has 1 to {LONG} characters")
    return t
_WORD=re.compile(r"\w+(?:[./\\-]\w+)*");_CODE=re.compile(r"`([^`]+)`");_RUNNER=re.compile(r"\b(unittest|pytest)\b",re.I);_FILE=re.compile(r"[\w./\\-]+\.\w{1,5}\b")
def _alike(a,b):
    """The same open point in other words: it names the same command, wants the same tests to run, or nearly all words are the same. Another file or number is another point."""
    x,y=(set(_CODE.findall(t)) for t in (a,b))
    if x and x==y:return True
    if len({m[0].lower() if (m:=_RUNNER.search(t)) else i for i,t in enumerate((a,b))})==1 and (not (f:=set(_FILE.findall(a))) or not (g:=set(_FILE.findall(b))) or f==g):return True
    x,y=(set(_WORD.findall(t.casefold())) for t in (a,b));exact=lambda v:{w for w in v if re.search(r"[\d./\\]",w)};return bool(x and y) and exact(x)==exact(y) and len(x&y)>=0.75*len(x|y)
def _change(root,f):
    with projects._lock(root):
        rows=_read(root);r=f(rows);p=_inside(root,FILE)[1];stores._make(root,p.parent);stores._write(root,p,{"schema_version":1,"notes":rows});return r

def show(root,state=None):return {"notes":[n for n in _read(root) if state is None or n["state"]==state][::-1],"kinds":list(KINDS)}
def add(root,kind,text,*,by="person",source=None):
    """A note of a person counts at once. One of an agent waits, and the same text is not proposed twice, also if it was dropped."""
    if kind not in KINDS:raise ValueError("Unknown kind of note: "+", ".join(KINDS))
    text=_clean(text)
    def f(rows):
        old=next((n for n in rows if n["text"]==text and n["kind"]==kind and (by!="person" or not source or n["source"] in (None,source))),None)  # the same words about another place are another note
        if old:
            if by=="person":old.update(state="accepted",decided_at=int(time.time()),**({"source":source} if source else {}))
            return dict(old)
        # An agent that tells an open point of the same task again, in other words, does not make a second one. The newest words stay while nobody has decided.
        if by!="person" and kind=="todo" and source and (old:=next((n for n in reversed(rows) if n["kind"]==kind and n["source"]==source and n["by"]!="person" and _alike(n["text"],text)),None)):
            if old["state"]=="proposed":old.update(text=text,by=by,at=int(time.time()))
            return dict(old)
        if len(rows)>=MOST:raise ValueError(f"A project has at most {MOST} notes")
        now=int(time.time());n={"id":"N-"+uuid.uuid4().hex[:12],"kind":kind,"text":text,"by":by,"source":source,"state":"accepted" if by=="person" else "proposed","at":now,"decided_at":now if by=="person" else None};rows.append(n);return dict(n)
    return _change(root,f)
def decide(root,ident,state):
    if state not in ("accepted","dropped"):raise ValueError("Accept or drop a note")
    def f(rows):
        n=next((n for n in rows if n["id"]==ident),None)
        if n is None:raise ValueError("Unknown note")
        n.update(state=state,decided_at=int(time.time()));return dict(n)
    return _change(root,f)
def carry(root,moves):
    """Copies of notes for another version of the program: [(id of a note, its new source)]. The old ones stay. Returns the new notes; a copy that is there already, also a dropped one, is not made again."""
    def f(rows):
        by={n["id"]:n for n in rows};out=[]
        for ident,source in moves:
            n=by[ident]
            if any(isinstance(s:=x.get("source"),dict) and (s.get("index"),s.get("entry"),x["kind"],x["text"])==(source["index"],source["entry"],n["kind"],n["text"]) for x in rows):continue
            if len(rows)>=MOST:raise ValueError(f"A project has at most {MOST} notes")
            new={**n,"id":"N-"+uuid.uuid4().hex[:12],"source":source};rows.append(new);out.append(dict(new))
        return out
    return _change(root,f)
def propose(root,text,*,by,source):
    """Take the lines `NOTE (kind): text` from an answer of an agent. At most ten for one answer."""
    out=[]
    for kind,t in _LINE.findall(text)[:10]:
        try:out.append(add(root,kind,t,by=by,source=source)["id"])
        except ValueError:pass  # too long or strange: it stays in the conversation
    return out
def _at(s,files):
    """The place of a note in words. With the names in it nobody needs a tool to learn which function and file are meant."""
    if not isinstance(s,dict) or not {"entry","index"}<=set(s):return ""
    file=next((v for k,v in files.items() if k.startswith(str(s["index"]))),None);return f" (index entry {s['entry']} of {s['index']}"+(f", run {s['run']}" if s.get("run") else "")+(": " if s.get("name") or file else "")+" in ".join(x for x in (s.get("name"),file) if x)+")"
def told(root,most=TOLD):
    """The newest accepted notes that fit, as text for an agent. Empty if there are none."""
    try:rows=_read(root)
    except (OSError,ValueError):return ""
    from .knowledge import _names
    lines=[];size=0;files=_names(root)
    for n in reversed([n for n in rows if n["state"]=="accepted"]):
        s=n.get("source");t=f"- {n['kind']}: {n['text']}"+_at(s,files)
        if size+len(t)>most:break
        size+=len(t)+1;lines.append(t)
    return "\n".join(lines)
