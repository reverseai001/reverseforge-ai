"""What this engine has learned outside of any one project: technologies, and which tool worked for what.

Three levels, each in one place. What belongs to one project (its programs, functions, findings) stays in its index and its notes. Here are the other
two: facts about a technology (a format, an engine, a library), and facts about the work itself (a tool, its settings, its failures), with the numbers
of finished analyses. Everybody who uses the engine asks the same memory, whichever agent wrote it. No model is trained.

    ReverseForge home/memory/engine.db

A fact says where it comes from and for what it holds. Its state follows from its evidence and never from how often it was said: `confirmed` needs a
measurement, an official source or a person. Evidence against a fact makes it `contradicted`, and nothing is erased: history keeps every change. General
facts that everybody may read come with the engine (memory_facts.json). Names, paths and code of a project do not enter this memory."""
import json
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from .diagnostics import home
from .evidence import digest_object,is_link,load_object
from .largefiles import MIB

LEVELS=("technology","engine")
STATES=("confirmed","inferred","hypothesis","contradicted","obsolete")
PROOF=("measured","source","person")      # what can confirm; `observed` was seen once, `told` was only said, by an agent or a page
EVIDENCE=(*PROOF,"observed","told")
KEYS=("format","architecture","technology","technology_version","tool","tool_version","engine","system","compiler","min_size","max_size")
LONG=600;MOST=5000;SCHEMA=1;SEED=Path(__file__).with_name("memory_facts.json")
_WORD=re.compile(r"[\w.+-]+");_PRIVATE=re.compile(r"(?<![\w:/])(?:[A-Za-z]:[\\/]|\\\\\w|/(?:home|Users|mnt|media|root|tmp)/)|[\w.+-]+@[\w-]+\.\w+")
_SQL="""
CREATE TABLE about(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE facts(id TEXT PRIMARY KEY,level TEXT NOT NULL,topic TEXT NOT NULL,text TEXT NOT NULL,state TEXT NOT NULL,applies TEXT NOT NULL,by TEXT NOT NULL,created INTEGER NOT NULL,changed INTEGER NOT NULL,replaced_by TEXT);
CREATE TABLE evidence(fact TEXT NOT NULL REFERENCES facts(id),kind TEXT NOT NULL,ref TEXT NOT NULL,tool TEXT,tool_version TEXT,sha256 TEXT,agrees INTEGER NOT NULL,by TEXT NOT NULL,at INTEGER NOT NULL,UNIQUE(fact,kind,ref,agrees));
CREATE TABLE history(fact TEXT NOT NULL,at INTEGER NOT NULL,was TEXT,now TEXT NOT NULL,why TEXT NOT NULL,by TEXT NOT NULL);
CREATE TABLE runs(id TEXT PRIMARY KEY,at INTEGER NOT NULL,engine TEXT NOT NULL,tool TEXT NOT NULL,tool_version TEXT,job TEXT NOT NULL,format TEXT,architecture TEXT,size INTEGER NOT NULL,settings TEXT NOT NULL,state TEXT NOT NULL,why TEXT,seconds REAL,memory INTEGER,functions INTEGER,cut INTEGER NOT NULL);
CREATE INDEX runs_for ON runs(tool,format,architecture);
"""

def _place(create=False):
    d=home()/"memory"
    if is_link(d) or is_link(d/"engine.db"):raise ValueError("The memory of the engine is not a normal folder")
    if create:d.mkdir(parents=True,exist_ok=True)
    return d/"engine.db"
@contextmanager
def _open():
    """The memory, made and brought up to the facts of this version of the engine when needed. One change is done or not done."""
    db=sqlite3.connect(_place(True),timeout=10,isolation_level=None);db.row_factory=sqlite3.Row
    try:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='about'").fetchone():
            for s in _SQL.split(";"):
                if s.strip():db.execute(s)
            db.execute("INSERT INTO about VALUES('schema',?)",(str(SCHEMA),))
        if (v:=db.execute("SELECT value FROM about WHERE key='schema'").fetchone())[0]!=str(SCHEMA):raise ValueError(f"This memory has another format ({v[0]}). Use the newer engine that made it")
        _seed(db);yield db;db.execute("COMMIT")
    except sqlite3.DatabaseError as e:
        if db.in_transaction:db.execute("ROLLBACK")
        raise ValueError(f"The memory of the engine cannot be used: {e}")
    except BaseException:
        if db.in_transaction:db.execute("ROLLBACK")
        raise
    finally:db.close()

# ---- facts

def _clean(text,most=LONG):
    if not isinstance(text,str) or not (t:=re.sub(r"\s+"," ",text).strip()) or len(t)>most or not t.isprintable():raise ValueError(f"A fact has 1 to {most} characters")
    if _PRIVATE.search(t):raise ValueError("This memory is shared by all projects, so a path of a computer or an address of a person cannot be in it. Keep it as a note of the project")
    return t
def _applies(a):
    a={} if a is None else a
    if not isinstance(a,dict) or set(a)-set(KEYS) or any(type(v) is not int or v<0 if k.endswith("_size") else not isinstance(v,str) or not v.strip() or len(v)>80 for k,v in a.items()):raise ValueError("Say what a fact holds for with: "+", ".join(KEYS))
    for v in a.values():
        if isinstance(v,str):_clean(v)
    return dict(sorted(a.items()))
def _ident(level,topic,text,applies):return "K-"+digest_object({"level":level,"topic":topic.casefold(),"text":text.casefold(),"applies":applies})[:16]
def _proof(e):
    if not isinstance(e,dict) or e.get("kind") not in EVIDENCE or set(e)-{"kind","ref","tool","tool_version","sha256","agrees"}:raise ValueError("Evidence has a kind ("+", ".join(EVIDENCE)+") and a ref that says where to find it")
    if e.get("sha256") is not None and not re.fullmatch("[0-9a-f]{64}",str(e["sha256"])):raise ValueError("sha256 has 64 hexadecimal digits")
    if type(e.get("agrees",True)) is not bool:raise ValueError("agrees is true or false")
    return {"kind":e["kind"],"ref":_clean(e.get("ref"),300),"tool":e.get("tool") and _clean(e["tool"],80),"tool_version":e.get("tool_version") and _clean(str(e["tool_version"]),80),"sha256":e.get("sha256"),"agrees":e.get("agrees",True)}
def _state(rows):
    """What the evidence allows. Many voices that only say a thing are still one hypothesis."""
    good={r["kind"] for r in rows if r["agrees"]};bad={r["kind"] for r in rows if not r["agrees"]}
    if bad&set(PROOF) or bad and not good&set(PROOF):return "contradicted"
    return "confirmed" if good&set(PROOF) else "inferred" if "observed" in good else "hypothesis"
def _put(db,ident,e,by):
    db.execute("INSERT OR IGNORE INTO evidence VALUES(?,?,?,?,?,?,?,?,?)",(ident,e["kind"],e["ref"],e["tool"],e["tool_version"],e["sha256"],int(e["agrees"]),by,int(time.time())))
def _turn(db,ident,state,why,by):
    was=db.execute("SELECT state FROM facts WHERE id=?",(ident,)).fetchone()[0]
    if was!=state:db.execute("UPDATE facts SET state=?,changed=? WHERE id=?",(state,int(time.time()),ident));db.execute("INSERT INTO history VALUES(?,?,?,?,?,?)",(ident,int(time.time()),was,state,_clean(why,300),by))
def _evidence(db,ident):return [dict(r) for r in db.execute("SELECT kind,ref,tool,tool_version,sha256,agrees,by,at FROM evidence WHERE fact=? ORDER BY at,rowid",(ident,))]
def _whole(db,ident):
    r=db.execute("SELECT * FROM facts WHERE id=?",(ident,)).fetchone()
    if r is None:raise ValueError("Unknown fact")
    return {**dict(r),"applies":json.loads(r["applies"]),"evidence":[{**e,"agrees":bool(e["agrees"])} for e in _evidence(db,ident)],"history":[dict(h) for h in db.execute("SELECT at,was,now,why,by FROM history WHERE fact=? ORDER BY at,rowid",(ident,))]}
def _add(db,level,topic,text,applies,evidence,by):
    if level not in LEVELS:raise ValueError("Use one of these levels: "+", ".join(LEVELS))
    topic,text,applies=_clean(topic,80),_clean(text),_applies(applies);rows=[_proof(e) for e in evidence]
    if not rows:raise ValueError("A fact needs evidence: say where it comes from")
    if by.startswith("agent") and any(e["kind"]=="person" for e in rows):raise ValueError("Only a person can say that a person confirmed it")
    ident=_ident(level,topic,text,applies);old=db.execute("SELECT state FROM facts WHERE id=?",(ident,)).fetchone();now=int(time.time())
    if not old:
        if db.execute("SELECT count(*) FROM facts").fetchone()[0]>=MOST:raise ValueError(f"The memory holds at most {MOST} facts")
        db.execute("INSERT INTO facts VALUES(?,?,?,?,?,?,?,?,?,NULL)",(ident,level,topic,text,"hypothesis",json.dumps(applies),by,now,now));db.execute("INSERT INTO history VALUES(?,?,NULL,'hypothesis','first told',?)",(ident,now,by))
    for e in rows:_put(db,ident,e,by)
    if not old or old["state"]!="obsolete":_turn(db,ident,_state(_evidence(db,ident)),"evidence: "+rows[-1]["ref"][:200],by)
    return ident
def add(level,topic,text,*,applies=None,evidence,by="person"):
    """Remember a fact. The same fact again only adds its evidence."""
    with _open() as db:return _whole(db,_add(db,level,topic,text,applies,evidence,by))
def weigh(ident,evidence,*,by="person"):
    """More evidence for a fact or against it. Its state follows."""
    e=_proof(evidence)
    if by.startswith("agent") and e["kind"]=="person":raise ValueError("Only a person can say that a person confirmed it")
    with _open() as db:
        if _whole(db,ident)["state"]=="obsolete":raise ValueError("This fact does not hold any more; write the new one")
        _put(db,ident,e,by);_turn(db,ident,_state(_evidence(db,ident)),"evidence: "+e["ref"][:200],by);return _whole(db,ident)
def retire(ident,why,*,replaced_by=None,by="person"):
    """A fact that was right and does not hold any more, for example after a new version of a tool. It stays readable."""
    with _open() as db:
        _whole(db,ident)
        if replaced_by is not None:
            if replaced_by==ident:raise ValueError("A fact cannot replace itself")
            _whole(db,replaced_by);db.execute("UPDATE facts SET replaced_by=? WHERE id=?",(replaced_by,ident))
        _turn(db,ident,"obsolete",why,by);return _whole(db,ident)
def _seed(db):
    """The facts that come with this version of the engine. What a person decided here stays; a fact that left the file is obsolete."""
    d=load_object(SEED,4*MIB);mark=digest_object(d)
    if (r:=db.execute("SELECT value FROM about WHERE key='seed'").fetchone()) and r[0]==mark:return
    here=set();by="reverseforge"
    for x in d["facts"]:here.add(_add(db,x["level"],x["topic"],x["text"],x.get("applies"),x["evidence"],by))
    for (i,) in db.execute("SELECT id FROM facts WHERE by=? AND state!='obsolete'",(by,)).fetchall():
        if i not in here:_turn(db,i,"obsolete","not in the facts of this version of the engine any more",by)
    db.execute("INSERT OR REPLACE INTO about VALUES('seed',?)",(mark,))

def _holds(applies,about):
    """yes, no, or None when the question does not say something that the fact depends on."""
    open_=False
    for k,v in applies.items():
        if k.endswith("_size"):
            if about.get("size") is None:open_=True
            elif about["size"]<v if k=="min_size" else about["size"]>v:return False
        elif about.get(k) is None:open_=True
        elif str(about[k]).casefold()!=v.casefold():return False
    return None if open_ else True
def _short(r):return {"id":r["id"],"level":r["level"],"topic":r["topic"],"state":r["state"],"text":r["text"],"applies":json.loads(r["applies"])}
def look(text="",*,about=None,level=None,states=("confirmed","inferred","contradicted"),limit=10,topics=False):
    """Facts for these words and for this case, the best supported first. A fact for another tool, format or size is left out.
    topics: the words must name what a fact is about; for the wish of a person, whose other words say nothing."""
    if set(about or ())-{*KEYS,"size"}:raise ValueError("A case has: size, "+", ".join(k for k in KEYS if not k.endswith("_size")))
    if not isinstance(limit,int) or not 1<=limit<=100:raise ValueError("limit goes from 1 to 100")
    words={w.casefold() for w in _WORD.findall(text or "") if len(w)>1};out=[]
    with _open() as db:rows=db.execute("SELECT * FROM facts").fetchall()
    for r in rows:
        if level and r["level"]!=level or states and r["state"] not in states:continue
        holds=_holds(json.loads(r["applies"]),about or {})
        if holds is False or about and holds is None and not words:continue
        said={w.casefold() for w in _WORD.findall(" ".join((r["topic"],*(() if topics else (r["text"],)),*map(str,json.loads(r["applies"]).values()))))};hit=len(words&said)
        if words and not hit:continue
        out.append(((-hit,holds is not True,STATES.index(r["state"]),-r["changed"],r["id"]),_short(r)))
    out.sort(key=lambda x:x[0]);return {"facts":[x for _,x in out[:limit]],"more":max(0,len(out)-limit)}
def show(ident):
    with _open() as db:return _whole(db,ident)

# ---- finished analyses

def ran(*,tool,job,size,settings,state,tool_version=None,format=None,architecture=None,why=None,seconds=None,memory=None,functions=None,cut=False):
    """One finished or failed analysis, as numbers. No name, hash or path of the program: those stay in the project."""
    from . import __version__
    why=why and _PRIVATE.sub("…",re.sub(r"\s+"," ",str(why)))[:200]
    with _open() as db:
        db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(uuid.uuid4().hex,int(time.time()),__version__,tool,tool_version,job,format,architecture,int(size),json.dumps(settings,sort_keys=True),state,why,seconds,memory,functions,int(cut)))
        db.execute("DELETE FROM runs WHERE id IN (SELECT id FROM runs ORDER BY at DESC,rowid DESC LIMIT -1 OFFSET 20000)")
def expect(tool,job,*,size,format=None,architecture=None):
    """What earlier analyses of this kind needed here: {runs, failed, cut, seconds, memory_bytes}, from programs between a third and three times the size."""
    with _open() as db:rows=db.execute("SELECT * FROM runs WHERE tool=? AND job=? AND size BETWEEN ? AND ? AND format IS ? AND architecture IS ? ORDER BY at DESC,rowid DESC LIMIT 50",(tool,job,size//3,size*3,format,architecture)).fetchall()
    good=[r for r in rows if r["state"]=="done"];near=[r["seconds"]*max(.3,size/max(1,r["size"])) for r in good if r["seconds"]]
    return {"runs":len(rows),"failed":len(rows)-len(good),"cut":sum(r["cut"] for r in good),"seconds":[round(min(near)*.7,1),round(max(near)*1.4,1)] if near else None,"memory_bytes":max((r["memory"] for r in good if r["memory"]),default=None),"last_problem":next((r["why"] for r in rows if r["state"]!="done" and r["why"]),None)}
def came(tool,format):
    """What came of each kind of work of this tool with this format, in all projects and at any size: {job: {worked, refused, built_anew, why}}. why: the last three reasons that differ."""
    with _open() as db:rows=db.execute("SELECT job,state,why,settings FROM runs WHERE tool=? AND format IS ? ORDER BY at DESC,rowid DESC LIMIT 2000",(tool,format)).fetchall()
    out={}
    for r in rows:
        d=out.setdefault(r["job"],{"worked":0,"refused":0,"built_anew":0,"why":[]})
        if r["state"]=="done":d["worked"]+=1;d["built_anew"]+=bool(json.loads(r["settings"]).get("built_anew"))
        else:
            d["refused"]+=1
            if r["why"] and r["why"] not in d["why"] and len(d["why"])<3:d["why"].append(r["why"])
    return {k:{x:y for x,y in d.items() if y} for k,d in sorted(out.items())}

def of_job(job,format=None,most=2000):
    """The newest finished runs of one kind of work, of every tool and project."""
    with _open() as db:return [dict(r) for r in db.execute("SELECT tool,format,size,settings,seconds,memory,at FROM runs WHERE job=? AND state='done' AND (? IS NULL OR format=?) ORDER BY at DESC,rowid DESC LIMIT ?",(job,format,format,most))]

# ---- another computer

def export():
    """Everything for another computer, as one object. The facts of the engine itself are left out: it brings them."""
    with _open() as db:
        ids=[r[0] for r in db.execute("SELECT DISTINCT f.id FROM facts f LEFT JOIN evidence e ON e.fact=f.id LEFT JOIN history h ON h.fact=f.id WHERE f.by!='reverseforge' OR e.by!='reverseforge' OR h.by!='reverseforge' ORDER BY f.id")]
        d={"schema_version":SCHEMA,"kind":"engine-memory","facts":[_whole(db,i) for i in ids],"runs":[dict(r) for r in db.execute("SELECT * FROM runs ORDER BY at,id")]}
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='habits'").fetchone():d["habits"]=[dict(r) for r in db.execute("SELECT * FROM habits ORDER BY source,engine,place,word,purpose")]
    return {**d,"sha256":digest_object(d)}
def bring(d):
    """Join the memory of another computer. Evidence of both sides is kept and decides the state again, so no side is overwritten; where that changed something, it is told."""
    if not isinstance(d,dict) or d.get("kind")!="engine-memory" or d.get("schema_version")!=SCHEMA or d.get("sha256")!=digest_object({k:v for k,v in d.items() if k!="sha256"}):raise ValueError("This is not a whole export of an engine memory")
    new=changed=runs=habits=0;differ=[]
    with _open() as db:
        for f in d["facts"]:
            before=db.execute("SELECT state FROM facts WHERE id=?",(f["id"],)).fetchone();rows=[{k:e[k] for k in ("kind","ref","tool","tool_version","sha256","agrees")} for e in f["evidence"]]
            ident=_add(db,f["level"],f["topic"],f["text"],f["applies"],rows,"other computer")
            if ident!=f["id"]:raise ValueError("A fact of this export does not fit its id")
            now=db.execute("SELECT state FROM facts WHERE id=?",(ident,)).fetchone()[0];new+=before is None
            if f["state"]=="obsolete" and now!="obsolete":
                # Here it may still hold, for example with an older tool. A new one follows the other computer; a known one is only shown.
                if before is None:_turn(db,ident,"obsolete",(f["history"] or [{"why":"told by the other computer"}])[-1]["why"],"other computer");now="obsolete"
            if before is not None and before[0]!=now:changed+=1
            if now!=f["state"]:differ.append({"id":ident,"here":now,"there":f["state"],"text":f["text"]})
        columns=[r[1] for r in db.execute("PRAGMA table_info(runs)")]
        for r in d["runs"]:
            if set(r)!=set(columns):raise ValueError("An analysis of this export has another form")
            runs+=db.execute("INSERT OR IGNORE INTO runs VALUES("+",".join("?"*len(columns))+")",[r[c] for c in columns]).rowcount
        if d.get("habits"):
            from . import purpose
            purpose._table(db);columns=[r[1] for r in db.execute("PRAGMA table_info(habits)")]
            for r in d["habits"]:
                if set(r)!=set(columns):raise ValueError("A habit of this export has another form")
                habits+=db.execute("INSERT OR IGNORE INTO habits VALUES("+",".join("?"*len(columns))+")",[r[c] for c in columns]).rowcount
    return {"facts_new":new,"facts_changed":changed,"runs_new":runs,"differ":differ,**({"habits_new":habits} if habits else {})}
def overview():
    with _open() as db:return {"facts":{s:n for s,n in db.execute("SELECT state,count(*) FROM facts GROUP BY state")},"runs":db.execute("SELECT count(*) FROM runs").fetchone()[0],"tools":[dict(r) for r in db.execute("SELECT tool,job,count(*) AS runs,sum(state!='done') AS failed,sum(cut) AS cut FROM runs GROUP BY tool,job ORDER BY tool,job")]}

# ---- the jobs that read programs

TOOL={"decompile":"ghidra","map":"map","source":"source","outline":"outline"}
def _case(root,spec):
    """(tool, name of the job, what the program is). A job with several files says nothing about one of them."""
    from .artifacts import _inside
    from .identify import identify
    x=spec["inputs"][0];p=spec["params"];name=spec["type"]+("+functions" if "functions" in p else "+deepen" if p.get("deepen")=="auto" else "")
    about={"tool":TOOL[spec["type"]],"size":x["size"]}
    try:d=identify(_inside(root,x["path"])[1]);about.update({k:v for k,v in (("format",".NET" if d.get("managed") else d.get("format")),("architecture",d.get("architecture"))) if isinstance(v,str)})
    except (ValueError,OSError):pass
    return about["tool"],name,about
def held(root,spec):
    """The finished whole reading of the same program by the same tool, or None. One that ended at a limit, a map in place of code, or another version of the tool do not count.
    A whole reading can have a function that was cut or left out; the same tool would leave it out again, and partial says so."""
    from . import knowledge
    kind={"decompile":"ghidra","map":"map","source":"code","outline":"outline"}.get(spec["type"])
    if not kind or len(spec["inputs"])!=1 or spec["params"].get("deepen")=="auto":return None
    try:runs=knowledge.overview(root)["runs"]
    except (ValueError,OSError):return None
    now=_version(TOOL[spec["type"]]);sha=spec["inputs"][0]["sha256"]
    for r in reversed(runs):
        if r["binary"]!=sha or r["kind"]!=kind or now is not None and r["tool_version"]!=now:continue
        c=knowledge.coverage(root,sha,r["run"])
        if not c["limit"] and (c["status"]=="ok" or kind in ("outline","code")):return {**{k:r[k] for k in ("binary","run","kind","tool","tool_version")},**({"partial":True} if r["partial"] else {})}
    return None
def _version(tool):
    if tool!="ghidra":return None
    from .capabilities import ghidra_home
    from .ghidra import ghidra_version
    try:return ghidra_version(ghidra_home())
    except (ValueError,OSError,TypeError):return None
def before(root,spec):
    """What is known before a program is read: {held, expect, facts}, only what there is. It never stops a job; a memory that cannot be read says nothing."""
    if spec["type"] not in TOOL or len(spec["inputs"])!=1:return {}
    try:
        tool,name,about=_case(root,spec);e=expect(tool,name,size=about["size"],format=about.get("format"),architecture=about.get("architecture"));known=look(about=about,limit=3)["facts"]
        return {**({"held":h} if (h:=held(root,spec)) else {}),**({"expect":{k:v for k,v in e.items() if v}} if e["runs"] else {}),**({"facts":[{k:f[k] for k in ("id","state","text")} for f in known]} if known else {})}
    except (ValueError,OSError):return {}
def after(root,spec,state,*,why=None,used=None,seconds=None):
    """Remember how one analysis went. Never a reason for a job to fail."""
    from .artifacts import _inside
    from .knowledge import RUNS
    if spec["type"] not in TOOL or len(spec["inputs"])!=1 or state in (None,"cancelled"):return
    try:
        tool,name,about=_case(root,spec);x=spec["inputs"][0];meta={};out=_inside(root,f"runs/jobs/{spec['job_id']}/out")[1]
        for p in (out/x["id"],out):
            for n in RUNS:
                if state=="done" and not meta and (p/n).is_file():meta=load_object(p/n,64*MIB)
        for word in (x["path"],Path(x["path"]).name,x["id"]):why=why and why.replace(word,"…")
        ran(tool=tool,job=name,size=x["size"],settings={k:len(v) if isinstance(v,list) else v for k,v in spec["params"].items()},state="done" if state=="done" else "failed",tool_version=_version(tool),format=about.get("format"),architecture=about.get("architecture"),why=why,seconds=seconds,memory=(used or {}).get("memory_peak_bytes"),functions=meta.get("functions_exported") if type(meta.get("functions_exported")) is int else None,cut=bool(meta.get("cut_by_time")))
    except (ValueError,OSError,KeyError,TypeError):pass
