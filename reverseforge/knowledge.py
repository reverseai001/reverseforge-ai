"""Persistent knowledge index of one project: small searches first, then one bounded context pack.

There is one SQLite file per analyzed binary, in the project's private folder. The index only gives hints. For every pack request the
run files are checked and read again, functions are selected from them and the packet is built from them. A stored pack is used only when
it is byte for byte that packet, because a digest inside a file cannot prove where the file came from.
"""
import contextlib
import functools
import json
import os
import re
import shutil
import sqlite3
import tempfile
from collections import Counter
from contextlib import closing
from itertools import zip_longest
from pathlib import Path
from .callgraph import _xref,constants,MAX_REFERENCES
from .evidence import MAX_FUNCTIONS,MAX_RUN,is_link,ROLES,digest_bytes,digest_object,load_object,patient,prepare,read_bounded
from .projects import _below,_lock,_root,status as ledger

SCHEMA=3
PACK_FORMAT=4
MAX_SEEDS=4  # functions that match equally well and start one pack together
FOLDER="private/knowledge"
PACKS="runs/packs"
RUNS={"ghidra-run.json":"ghidra","android-run.json":"android","outline-run.json":"outline","code-run.json":"code","map-run.json":"map"}
CLASSES=("android","outline","code")  # their entries are classes, not functions
GHIDRA=("ghidra","spot")  # an analysis of the whole program, and a reading of chosen functions only
RANK={"outline":0,"spot":.25,"map":.5}  # what shows less is the default only while nothing else is indexed for a program
MAX_EXPORT=64*1024*1024
MAX_CLASSES=20000
_SHA=re.compile(r"[0-9a-f]{64}")
_WORD=re.compile(r"0[xX][0-9a-fA-F]+|\w+")
_PART=re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+|[^\W\dA-Za-z_]+")
# Names that a decompiler invents. They are in almost every function, so they find nothing.
_NOISE=re.compile(r"(?:param|local|undefined|unaff|extraout|in)_?[0-9a-f]*|[a-z]{1,4}var\d+|void|int|uint|long|ulong|char|byte|return|if|else|while|do|for|code|double|float")
_DDL="""
CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE runs(run INTEGER PRIMARY KEY,run_id TEXT NOT NULL UNIQUE,kind TEXT NOT NULL,path TEXT NOT NULL,functions_sha256 TEXT NOT NULL,tool TEXT,tool_version TEXT,config TEXT NOT NULL,partial INTEGER NOT NULL);
CREATE TABLE entries(run INTEGER NOT NULL,id TEXT NOT NULL,seq INTEGER NOT NULL,kind TEXT NOT NULL,name TEXT NOT NULL,address TEXT NOT NULL,certainty TEXT NOT NULL,usable INTEGER NOT NULL,partial INTEGER NOT NULL,refs TEXT NOT NULL,stub INTEGER NOT NULL,text TEXT NOT NULL,text_sha256 TEXT NOT NULL,PRIMARY KEY(run,id));
CREATE TABLE edges(run INTEGER NOT NULL,source TEXT NOT NULL,kind TEXT NOT NULL,target TEXT,target_name TEXT NOT NULL,PRIMARY KEY(run,source,kind,target,target_name));
CREATE INDEX callers ON edges(run,target);
CREATE TABLE terms(run INTEGER NOT NULL,term TEXT NOT NULL,id TEXT NOT NULL,named INTEGER NOT NULL,n INTEGER NOT NULL,PRIMARY KEY(run,term,id)) WITHOUT ROWID;
"""

@functools.lru_cache(1<<16)
def _terms(w,minus):
    """The search terms of one word of a text. The same words come again and again, in every function."""
    whole=w.casefold()[:64];out=[whole]
    if re.fullmatch("0x[0-9a-f]+",whole):  # a text of a program can hold 0x alone, as in "-0x%x"
        # Ghidra can print 0xedb88320 as -0x12477ce0. Index the unsigned forms too.
        if minus and len(whole)<=18:out+=[hex((1<<bits)-int(whole,16)) for bits in (32,64) if 0<int(whole,16)<=1<<bits-1]
        # Decompilers switch between 540 and 0x21c, so both find each other.
        if len(whole)<=18 and len(whole)>2:out.append(str(int(whole,16)))
    elif w.isdecimal() and w.isascii() and len(w)<=19:
        if len(w)>1:out.append(hex(int(w)))
    else:
        parts=[p.casefold()[:64] for p in _PART.findall(w)]
        if len(parts)>1:out+=[p for p in parts if len(p)>1]
    return tuple(out)
# Words that only hold a sentence together, in English and Portuguese. A question can be written as a sentence.
_LINKING=frozenset("a an and are at be been being but by can could did do does for from had has have how if in into is it its of on or out so than that the their then there these they this those to was were what when where which while who why will with would "
    "ao aos as até com como cada da das de dela dele do dos e é ela ele em entre essa esse esta este eu faz foi isso isto mais mas na nas no nos não o onde os ou para pela pelo por porque qual quais quando que quem se sem ser seu são sua também tem um uma vai é".split())
@functools.lru_cache(1<<16)
def _noisy(term):return _NOISE.fullmatch(term) is not None
def words(text):
    """How often each search term is in a text: whole identifiers and numbers, plus the parts of snake_case and camelCase names."""
    out={}
    for (w,minus),n in Counter((m[0],text[m.start()-1:m.start()]=="-") for m in _WORD.finditer(text)).items():
        for t in _terms(w,minus):out[t]=out.get(t,0)+n
    return out

def is_stub(text):
    """Whether a function only forwards to an imported one. A guess from the shape of Ghidra's output."""
    body=re.sub(r"/\*.*?\*/","",text,flags=re.S);statements=body.count(";")
    return statements<=3 and bool(re.search(r"\(\*\(code \*\)PTR_\w+\)\(",body)) and not re.search(r"\b(?:if|while|for|switch)\b",body) or statements<=1 and "halt_baddata()" in body

# ---- storage

def _folder(root):
    p=root
    for part in FOLDER.split("/"):
        p=p/part
        if is_link(p):raise ValueError("Symlinks are not allowed in the knowledge folder")
    return p

def _run_path(root,run):
    """The run folder, relative to the project. It must be a real folder below runs/."""
    p=Path(run)
    p=(p if p.is_absolute() else Path.cwd()/p)
    try:rel=_below(root,p)
    except ValueError:raise ValueError("The run must be inside this project's runs/ folder") from None
    if len(rel.parts)<2 or rel.parts[0]!="runs" or not re.fullmatch(r"[^\x00-\x1f\\]{1,500}",rel.as_posix()):raise ValueError("The run must be inside this project's runs/ folder")
    q=root
    for part in rel.parts:
        q=q/part
        if is_link(q):raise ValueError("Symlinks are not allowed in a run path")
    if not q.is_dir():raise ValueError("Run folder is missing")
    return rel.as_posix()

def _create(db,project_id,sha):
    db.executescript("BEGIN;"+_DDL+f"PRAGMA user_version={SCHEMA};COMMIT;");db.executemany("INSERT INTO meta VALUES(?,?)",[("project_id",project_id),("binary_sha256",sha)])

def _indexes(root):
    """Index files of the project. A link could lead to another project's data, so none is accepted."""
    folder=_folder(root)
    if not folder.is_dir():return []
    rows=sorted(folder.iterdir())
    if any(is_link(p) or not p.is_file() for p in rows):raise ValueError("The knowledge folder contains a symlink or a file that is not regular; run knowledge-rebuild")
    return [p for p in rows if p.suffix==".sqlite" and _SHA.fullmatch(p.stem)]

def _connect(path,project_id,sha,write=False):
    try:
        db=sqlite3.connect(path if write else path.resolve().as_uri()+"?mode=ro",uri=not write,isolation_level=None,timeout=30)
        try:
            db.execute("PRAGMA trusted_schema=OFF")
            if write and db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]==0:_create(db,project_id,sha)
            if db.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA:raise ValueError("This knowledge index has another format version; run knowledge-rebuild")
            meta=dict(db.execute("SELECT key,value FROM meta"))
            if meta.get("project_id")!=project_id:raise ValueError("This knowledge index belongs to a different project")
            if meta.get("binary_sha256")!=sha:raise ValueError("This knowledge index belongs to a different binary")
            return db
        except BaseException:db.close();raise
    except sqlite3.DatabaseError as why:raise ValueError("Knowledge index is damaged; run knowledge-rebuild") from why

def _open(root,binary=None,run=None):
    """Read-only connection, project ID, binary hash and one run row. The newest run is the default."""
    root=_root(root);project=ledger(root)["project_id"];found=_indexes(root)
    if binary is not None:found=[p for p in found if isinstance(binary,str) and re.fullmatch(r"[0-9a-f]{4,64}",binary) and p.stem.startswith(binary)]
    if not found:raise ValueError("Nothing is indexed for this project or binary; use knowledge-import first")
    if len(found)>1:raise ValueError("Several binaries are indexed; choose one with binary (--binary): "+", ".join(p.stem[:12] for p in found[:10]))
    db=_connect(found[0],project,found[0].stem)
    try:
        rows=sorted(db.execute("SELECT run,run_id,kind,path,functions_sha256,partial FROM runs ORDER BY run DESC").fetchall(),key=lambda r:-RANK.get(r[2],1))
        if run is not None:rows=[r for r in rows if isinstance(run,str) and len(run)>=4 and r[1].startswith(run)]
        if not rows:raise ValueError("No such run in this index")
        if run is not None and len(rows)>1:raise ValueError("Several runs start with this ID")
        return root,db,found[0].stem,dict(zip(("run","run_id","kind","path","functions_sha256","partial"),rows[0]))
    except BaseException:db.close();raise

def _query(function):
    """Turn a database error in a read command into one clear message."""
    def wrapped(*a,**k):
        try:return function(*a,**k)
        except sqlite3.DatabaseError as why:raise ValueError("Knowledge index is damaged; run knowledge-rebuild") from why
    wrapped.__name__=function.__name__;wrapped.__doc__=function.__doc__;return wrapped

# ---- import

def _kind(name,meta):return "spot" if RUNS[name]=="ghidra" and meta.get("only") else RUNS[name]
def _read_run(folder):
    """Checked run metadata, function rows and type rows."""
    names=[n for n in RUNS if (folder/n).is_file()]
    if len(names)!=1:raise ValueError("Expected exactly one Ghidra or Android run file")
    for n in (names[0],"functions.jsonl","types.jsonl"):
        if is_link(folder/n):raise ValueError("Symlinks are not allowed in a run")
    meta=load_object(folder/names[0]);raw=read_bounded(folder/"functions.jsonl",MAX_RUN);source=meta.get("input")
    if meta.get("functions_sha256")!=digest_bytes(raw):raise ValueError("Function export hash missing or mismatched")
    if not isinstance(source,dict) or not isinstance(source.get("sha256"),str) or not _SHA.fullmatch(source["sha256"]):raise ValueError("Missing target hash")
    rows=[]
    for line in raw.splitlines():
        if not line.strip():continue
        row=json.loads(line)
        if not isinstance(row,dict) or not all(isinstance(row.get(k),str) for k in ("name","address","status","pseudo_c")):raise ValueError("Malformed function export")
        rows.append(row)
        if len(rows)>(MAX_FUNCTIONS if names[0]=="ghidra-run.json" else MAX_CLASSES):raise ValueError("Function count cap")
    if not rows and names[0]!="outline-run.json":raise ValueError("Empty function export")
    types={}
    if meta.get("types_sha256") is not None:
        from .ghidra_types import MAX_EXPORT as cap,parse
        data=read_bounded(folder/"types.jsonl",cap)
        if digest_bytes(data)!=meta["types_sha256"]:raise ValueError("Type export hash mismatch")
        types=parse(data)[1]
    facts=[]
    if names[0]=="ghidra-run.json" and meta.get("detail_sha256"):
        # The C++ classes of the program are facts of the run, and their virtual functions are found by the name of the class.
        from . import classes,detail
        d=detail.Detail(folder,meta);facts=classes.facts(d);of=classes.members(d)
        for r in rows:
            if r["address"] in of:r["method_of"]=of[r["address"]]
    if names[0]=="android-run.json":
        from .android_evidence import check_facts
        facts=check_facts(meta.get("android"))
    kind=_kind(names[0],meta)
    if kind in ("outline","code"):
        from .android_evidence import check_facts
        facts=check_facts(meta.get("facts"))
        for r in rows:
            if any(not isinstance(r.get(k),list) or len(r[k])>MAX_CLASSES or any(not isinstance(x,str) for x in r[k]) for k in ("uses","outside")):raise ValueError("Malformed class export")
    tool="Ghidra" if kind in GHIDRA else str(meta.get("tool"))[:64]
    config={"kind":kind,"tool":tool,"tool_version":str(meta["tool_version"])[:100] if meta.get("tool_version") else None,"functions_sha256":meta["functions_sha256"],"types_sha256":meta.get("types_sha256"),"facts_sha256":digest_object(facts),"format":str(source.get("format"))[:100],"architecture":str(source.get("architecture"))[:200],"status":str(meta.get("status"))[:40],"limit_reached":bool(meta.get("limit_reached")),**({"detail_sha256":str(meta["detail_sha256"])[:64]} if meta.get("detail_sha256") else {})}
    return source["sha256"],config,rows,types,facts

def _store(db,rel,run_id,config,rows,types,facts,terms_too=True):
    known=db.execute("SELECT run FROM runs WHERE run_id=?",(run_id,)).fetchone()
    if known:
        db.execute("UPDATE runs SET path=? WHERE run=?",(rel,known[0]));return False
    entries=[];edges=set();terms={};at={}
    for i,r in enumerate(rows,1):
        ident=f"F{i:04d}";address=r["address"][:128]
        if config["kind"] in (*GHIDRA,"map"):
            if address in at:raise ValueError("Duplicate entry address")
            at[address]=ident
        elif config["kind"]!="android":
            if r["name"] in at:raise ValueError("Duplicate class")
            at[r["name"]]=ident
    partial=config["status"]!="ok" or config["limit_reached"]
    def index(ident,name,text,*more):
        if not terms_too:return
        count={}
        for named,part in ((1,name),(0,text),*((0,x) for x in more)):
            for w,times in words(part).items():
                if not named and _noisy(w):continue
                n=count.setdefault(w,[0,0]);n[0]|=named;n[1]+=times
        for w,(named,n) in count.items():terms[w,ident]=(named,n)
    for i,r in enumerate(rows,1):
        ident=f"F{i:04d}";text=r["pseudo_c"];usable=r["status"]=="ok" and bool(text.strip());refs="missing"
        if "xrefs" in r:
            if not isinstance(r["xrefs"],list) or len(r["xrefs"])>MAX_REFERENCES or type(r.get("xref_partial")) is not bool:raise ValueError("Invalid xref export")
            refs="partial" if r["xref_partial"] else "available"
            for x in map(_xref,r["xrefs"]):
                if x["kind"]=="data":
                    # The address of a function, for example a callback. The function may be called later.
                    if x["target"] in at:edges.add((ident,"reference",at[x["target"]],""))
                    continue
                edges.add((ident,x["kind"],at.get(x["target"]) if x["target"] is not None else None,x["target_name"] or x["target"] or ""))
        if "uses" in r:
            refs="partial" if r.get("truncated") else "available";edges.update((ident,"reference",at[x],x[:200]) for x in r["uses"] if x in at);edges.update((ident,"call",None,x[:200]) for x in r["outside"])
        strings,code_refs=constants(r)
        for x in code_refs:
            if x["target"] in at:edges.add((ident,"reference",at[x["target"]],""))
        cut=bool(r.get("truncated")) or refs!="available" or not usable;partial|=cut
        entries.append((ident,i,"function",r["name"][:512],r["address"][:128],"unknown" if not usable else "inferred" if r.get("found_by")=="gap" or r.get("name_from") else "observed",usable,cut,refs,is_stub(text),text,digest_bytes(text.encode("utf-8","replace"))));index(ident,r["name"][:512],text,*(x["text"] for x in strings if x["text"] not in text),*(r.get("method_of",()) if config["kind"] in GHIDRA else ()))
    for i,(path,t) in enumerate(sorted(types.items()),1):
        text=t["record"]+f" size {t['size']}: "+"; ".join(f"+{f['offset']} {f['type'][:80]} {f['name'] or '?'}" for f in t["fields"][:200]);ident=f"T{i:04d}"
        entries.append((ident,i,"type",t["name"][:512],path[:512],"inferred",True,t["fields_total"]>200,"missing",False,text,digest_bytes(text.encode("utf-8","replace"))));index(ident,t["name"][:512],text)
    for i,f in enumerate(facts,1):
        text="\n".join(f["value"]) if config["kind"] in ("outline","code") and isinstance(f["value"],list) and all(isinstance(x,str) for x in f["value"]) else json.dumps(f["value"],ensure_ascii=False,sort_keys=True);entries.append((f["evidence_id"],i,"fact",f["fact"][:512],"package",f["classification"],True,False,"missing",False,text,digest_bytes(text.encode("utf-8","replace"))));index(f["evidence_id"],f["fact"][:512],text)
    run=db.execute("INSERT INTO runs(run_id,kind,path,functions_sha256,tool,tool_version,config,partial) VALUES(?,?,?,?,?,?,?,?)",(run_id,config["kind"],rel,config["functions_sha256"],config["tool"],config["tool_version"],json.dumps(config,sort_keys=True),partial)).lastrowid
    db.executemany("INSERT INTO entries VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",[(run,*(v.encode("utf-8","replace").decode() if isinstance(v,str) else v for v in e)) for e in entries])
    db.executemany("INSERT INTO edges VALUES(?,?,?,?,?)",[(run,*(v.encode("utf-8","replace").decode() if isinstance(v,str) else v for v in e)) for e in sorted(edges,key=str)])
    db.executemany("INSERT INTO terms VALUES(?,?,?,?,?)",[(run,w.encode("utf-8","replace").decode(),i,named,n) for (w,i),(named,n) in sorted(terms.items())])
    return True

def _run_id(sha,config):return digest_object({"schema":SCHEMA,"binary":sha,**config})

def _fresh(sha,config,rows,types,facts,terms_too=True):
    """The same index in memory, made from run data that was just checked. Its run number is 1."""
    db=sqlite3.connect(":memory:",isolation_level=None);_create(db,"",sha);_store(db,"",_run_id(sha,config),config,rows,types,facts,terms_too);return db

def _same(db,run,fresh):
    """Whether a stored run holds exactly what its files give."""
    for table,columns in (("runs","run_id,kind,functions_sha256,tool,tool_version,config,partial"),("entries","id,seq,kind,name,address,certainty,usable,partial,refs,stub,text,text_sha256"),("edges","source,kind,target,target_name"),("terms","term,id,named,n")):
        sql=f"SELECT {columns} FROM {table} WHERE run=? ORDER BY {columns}"
        if any(a!=b for a,b in zip_longest(db.execute(sql,(run,)),fresh.execute(sql,(1,)))):return False
    return True

def _import(root,folder,project,rel):
    sha,config,rows,types,facts=_read_run(root/rel);run_id=_run_id(sha,config);path=folder/(sha+".sqlite")
    if is_link(path):raise ValueError("Symlinks are not allowed in the knowledge folder")
    with closing(_connect(path,project,sha,write=True)) as db:
        db.execute("BEGIN IMMEDIATE")
        try:new=_store(db,rel,run_id,config,rows,types,facts);db.execute("COMMIT")
        except BaseException:db.execute("ROLLBACK");raise
        if not new:
            with closing(_fresh(sha,config,rows,types,facts)) as fresh:
                if not _same(db,db.execute("SELECT run FROM runs WHERE run_id=?",(run_id,)).fetchone()[0],fresh):raise ValueError("Knowledge index does not match its run; run knowledge-rebuild")
    path.chmod(0o600)
    return {"status":"imported" if new else "unchanged","binary":sha,"run":run_id[:16],"path":rel,"functions":len(rows),"types":len(types),"facts":len(facts)}

@_query
def add(root,run,*,authorized):
    """Index one run. The same run and settings are recognized and not indexed twice."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);rel=_run_path(root,run)
    with _lock(root):
        project=ledger(root)["project_id"];folder=_folder(root);folder.mkdir(mode=0o700,parents=True,exist_ok=True);_indexes(root);return _import(root,folder,project,rel)

def rebuild(root,*,authorized):
    """Build all indexes again from the runs in the project, then replace the old ones."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);done=[];skipped=[]
    with _lock(root):
        project=ledger(root)["project_id"];folder=_folder(root);folder.parent.mkdir(mode=0o700,exist_ok=True);found=[];before={}
        # Keep the old order when it can be read, because the newest run is the default in searches.
        for p in folder.glob("*.sqlite") if folder.is_dir() else []:
            if is_link(p):continue
            try:
                with closing(_connect(p,project,p.stem)) as db:before.update(db.execute("SELECT path,run FROM runs"))
            except (ValueError,sqlite3.DatabaseError):pass
        for at,dirs,files in os.walk(root/"runs"):
            rel=Path(at).relative_to(root).as_posix();dirs[:]=sorted(d for d in dirs if rel+"/"+d!=PACKS)
            if any(n in RUNS for n in files):found.append(rel)
            if len(found)>1000:raise ValueError("Run count cap")
        with tempfile.TemporaryDirectory(prefix=".rf-knowledge-",dir=folder.parent) as t:
            fresh=Path(t)/"new";fresh.mkdir(mode=0o700)
            for rel in sorted(found,key=lambda x:(before.get(x,10**9),x)):
                try:done.append(_import(root,fresh,project,_run_path(root,root/rel)))
                except (ValueError,TypeError,KeyError,OSError,sqlite3.DatabaseError) as why:skipped.append({"path":rel,"reason":str(why)[:200]})
            if not done:raise ValueError("No usable run was found; the current index was kept")
            old=Path(t)/"old"
            if folder.exists():os.replace(folder,old)
            try:os.replace(fresh,folder)
            except OSError:
                if old.exists():os.replace(old,folder)
                raise
    return {"status":"rebuilt" if not skipped else "partial","runs":done,"skipped":skipped}

# ---- queries

@_query
def starts(root,binary):
    """(addresses of all functions that a tool saw, those that a tool wrote code for) in every run of one program."""
    _,db,_,_=_open(root,binary)
    with closing(db):
        rows=db.execute("SELECT e.address,max(e.usable=1 AND r.kind IN ('ghidra','spot')) FROM entries e JOIN runs r ON r.run=e.run WHERE e.kind='function' AND r.kind IN ('ghidra','spot','map') GROUP BY e.address").fetchall()
    return {a for a,_ in rows},{a for a,c in rows if c}
@_query
def overview(root,verify=False):
    """Indexed binaries and runs. verify compares every run and entry with the files again."""
    root=_root(root);project=ledger(root)["project_id"];out=[];ok=True;names=_names(root)
    for p in _indexes(root):
        with closing(_connect(p,project,p.stem)) as db:
            for run,ident,kind,rel,sha,tool,version,partial in db.execute("SELECT run,run_id,kind,path,functions_sha256,tool,tool_version,partial FROM runs ORDER BY run").fetchall():
                row={"binary":p.stem,**({"name":names[p.stem]} if p.stem in names else {}),"run":ident[:16],"kind":kind,"path":rel,"tool":tool,"tool_version":version,"partial":bool(partial),"entries":dict(db.execute("SELECT kind,count(*) FROM entries WHERE run=? GROUP BY kind ORDER BY kind",(run,)).fetchall())}
                if verify:
                    try:
                        found=_read_run(root/_run_path(root,root/rel))
                        with closing(_fresh(*found)) as fresh:same=_run_id(*found[:2])==ident and _same(db,run,fresh)
                        row["evidence"]="match" if same else "changed"
                    except (ValueError,OSError,KeyError,TypeError):row["evidence"]="missing_or_changed"
                    ok&=row["evidence"]=="match"
                out.append(row)
    return {"status":"ok" if ok else "stale","project_id":project,"runs":out}

def _names(root):
    """SHA-256 → name of the file in this project."""
    from .artifacts import _load
    try:return {r["sha256"]:Path(r["path"]).name for r in reversed(_load(root)["items"])}
    except (OSError,ValueError,KeyError,TypeError):return {}

def _called(kind,run_kind):return "class" if kind=="function" and run_kind in CLASSES else kind
def _hits(db,run,text,kind=None):asked,rows=_scored(db,run,text,kind);return asked,[r for _,r in rows]
def _scored(db,run,text,kind=None):
    if not isinstance(text,str) or not 0<len(text)<=200:raise ValueError("Use a search text of 1–200 characters")
    asked=list(dict.fromkeys(w.casefold()[:64] for w in _WORD.findall(text)))
    if not asked:raise ValueError("Use at least one word or number")
    # These words are not indexed in code, so asking for them would hide every match.
    asked=[w for w in asked if not _NOISE.fullmatch(w)]
    if not asked:raise ValueError("Use a more specific word; decompiler names and C keywords are not indexed")
    if len(asked)>10:asked=[w for w in asked if w not in _LINKING]
    if not 0<len(asked)<=10:raise ValueError("Use up to 10 words")
    found=[{i:(named,exact,n) for i,named,exact,n in db.execute("SELECT id,max(named),max(term=?),sum(n) FROM terms WHERE run=? AND term>=? AND term<? GROUP BY id",(w,run,w,w+"\U0010ffff"))} for w in asked]
    ids=set.intersection(*map(set,found));least=len(asked)
    kept=[(w,g) for w,g in zip(asked,found) if w not in _LINKING]
    if not ids and len(kept)<len(asked) and any(len(w)>2 for w,_ in kept):
        asked,found=map(list,zip(*kept));ids=set.intersection(*map(set,found));least=len(asked)
    if not ids and len(asked)>1:
        # No entry has every word: the ones with the most words, if that is at least half of them. A word of one or two letters is in too many names.
        found=[{} if len(w)<3 and not w.isdigit() else g for w,g in zip(asked,found)];count={}
        for g in found:
            for i in g:count[i]=count.get(i,0)+1
        least=max(count.values(),default=0);ids={i for i,n in count.items() if n==least} if 2*least>=len(asked) else set()
    rows=[];phrase=" ".join(text.split())
    for i in ids:
        # Of entries with as many words, the one with the rarer words is the better one.
        has=[(g[i],len(g)) for g in found if i in g];named,exact,n=min(x[0][0] for x in has),min(x[0][1] for x in has),sum(x[0][2] for x in has);common=0 if least==len(asked) else sum(x[1] for x in has)
        seq,k,name,address,certainty,usable,partial,size,said=db.execute("SELECT seq,kind,name,address,certainty,usable,partial,length(text),instr(text,?) FROM entries WHERE run=? AND id=?",(phrase,run,i)).fetchone()
        if kind is None or k==kind:
            whole=name.casefold() in ("_".join(asked),"".join(asked));rows.append(((len(asked)-least,common,not whole,not named,not said,not exact,-n,k,seq),{"id":i,"kind":k,"name":name,"address":address,"certainty":certainty,"chars":size,**({"partial":True} if partial else {}),"in":"name" if named else "text",**({"words":[w for w,g in zip(asked,found) if i in g]} if least<len(asked) else {})}))
    return asked,sorted(rows,key=lambda x:x[0])
def _lines(db,run,asked,rows):
    """For a match inside a text, the line that has it."""
    for x in rows:
        if x["in"]=="text":x["line"]=next((l.strip() for l in _entry(db,run,x["id"])["text"].splitlines() if any(w in l.casefold() for w in asked)),"")[:120]

def _entry(db,run,ident):
    r=db.execute("SELECT id,kind,name,address,certainty,usable,partial,refs,stub,text,text_sha256 FROM entries WHERE run=? AND id=?",(run,str(ident))).fetchone()
    if r is None:raise ValueError("No such entry in this run: "+str(ident)[:40])
    r=dict(zip(("id","kind","name","address","certainty","usable","partial","refs","stub","text","text_sha256"),r))
    if digest_bytes(r["text"].encode())!=r["text_sha256"]:raise ValueError("Knowledge index is damaged; run knowledge-rebuild")
    return r

@_query
def search(root,text,*,kind=None,limit=20,offset=0,binary=None,run=None):
    """Entries that contain every word, best matches first. Words also match as prefixes. If no entry has every word, the ones with the most words, and words names them."""
    if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or not 0<=offset<=100000 or kind not in (None,"function","type","fact"):raise ValueError("Invalid search options")
    _,db,sha,r=_open(root,binary,run)
    with closing(db):
        asked,rows=_hits(db,r["run"],text,kind);page=rows[offset:offset+limit];_lines(db,r["run"],asked,page)
    return {"status":"found" if rows else "no_match","basis":"index","binary":sha[:16],"run":r["run_id"][:16],"total":len(rows),"results":page,**({"next_offset":offset+limit} if offset+limit<len(rows) else {})}

@_query
def find(root,text,*,kind=None,limit=20,offset=0,binary=None,run=None,runs=False):
    """As search, but over the default run of every indexed program, unless one is named. Then each row says its program. runs: each row also says its run, because an ID counts only inside one."""
    if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or not 0<=offset<=100000 or kind not in (None,"function","class","type","fact"):raise ValueError("Invalid search options")
    base=_root(root);found=[binary] if binary or run else [p.stem for p in _indexes(base)] or [None];every=[];names=_names(base)
    for sha in found:
        _,db,sha,r=_open(base,sha,run)
        with closing(db):
            if kind in ("function","class") and (kind=="class")!=(r["kind"] in CLASSES):asked=[];continue
            asked,rows=_scored(db,r["run"],text,"function" if kind=="class" else kind);every+=[(score,sha,r["run_id"],r["run"],{**x,"kind":_called(x["kind"],r["kind"])}) for score,x in rows]
    every.sort(key=lambda x:(x[0],x[1]))
    if every and not every[0][0][0]:every=[x for x in every if not x[0][0]]  # one program has every word
    page=every[offset:offset+limit]
    for sha in {x[1] for x in page}:
        mine=[x for x in page if x[1]==sha];_,db,_,_=_open(base,sha,mine[0][2])
        with closing(db):_lines(db,mine[0][3],asked,[x[4] for x in mine])
    one={(x[1],x[2]) for x in every};many=len(found)>1
    return {"status":"found" if every else "no_match","basis":"index","programs":len(found),**({"binary":found[0][:16],"name":names.get(found[0])} if len(found)==1 and found[0] else {}),"total":len(every),"results":[{**x[4],**({"binary":x[1][:12],"program":names.get(x[1])} if many or runs else {}),**({"run":x[2][:16]} if runs else {})} for x in page],**({"next_offset":offset+limit} if offset+limit<len(every) else {})}

@_query
def browse(root,*,kind=None,limit=20,offset=0,binary=None,run=None,runs=False):
    """Every entry by name, for who does not know a word to look for. As find: the default run of each program, or the one that is named."""
    if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or not 0<=offset<=10**7 or kind not in (None,"function","class","type","fact"):raise ValueError("Invalid search options")
    if run is not None and binary is None:raise ValueError("A run needs its binary")
    base=_root(root);names=_names(base);out=[];total=0;kinds={}
    for sha in [binary] if binary else [p.stem for p in _indexes(base)]:
        _,db,sha,r=_open(base,sha,run)
        with closing(db):
            count={_called(k,r["kind"]):(k,n) for k,n in db.execute("SELECT kind,count(*) FROM entries WHERE run=? GROUP BY kind",(r["run"],))}
            for k,(_,n) in count.items():kinds[k]=kinds.get(k,0)+n
            if kind and kind not in count:continue
            here=count[kind][1] if kind else sum(n for _,n in count.values());skip=max(0,offset-total);total+=here
            if len(out)<limit and skip<here:
                for i,k,name,address,certainty,partial in db.execute("SELECT id,kind,name,address,certainty,partial FROM entries WHERE run=?"+(" AND kind=?" if kind else "")+" ORDER BY name COLLATE NOCASE,seq LIMIT ? OFFSET ?",(r["run"],*([count[kind][0]] if kind else []),limit-len(out),skip)):
                    out.append({"id":i,"kind":_called(k,r["kind"]),"name":name,"address":address,"certainty":certainty,**({"partial":True} if partial else {}),"binary":sha[:12],"program":names.get(sha),**({"run":r["run_id"][:16]} if runs else {})})
    return {"status":"found" if total else "no_match","total":total,"kinds":kinds,"results":out,**({"next_offset":offset+limit} if offset+limit<total else {})}

def _asked(root,db,r,ident):d,names=_detail(root,db,r);return d,ident,names
def _methods(root,db,r):
    """Which virtual functions belong to which class, or nothing for a run without classes."""
    from .classes import members
    return members(_detail(root,db,r)[0]) if db.execute("SELECT 1 FROM entries WHERE run=? AND kind='fact' LIMIT 1",(r["run"],)).fetchone() else {}
def _structures(root,db,r):
    from .structures import load
    d,_=_detail(root,db,r);return load(d.run,d.meta)
def _detail(root,db,r):
    """The detail of an indexed run and the names of its functions."""
    from .detail import Detail
    folder=Path(root)/_run_path(root,Path(root)/r["path"]);meta=load_object(folder/"ghidra-run.json") if r["kind"] in GHIDRA else {}
    if meta and json.loads(db.execute("SELECT config FROM runs WHERE run=?",(r["run"],)).fetchone()[0]).get("detail_sha256")!=meta.get("detail_sha256"):raise ValueError("The run changed after it was indexed; import it again")
    return Detail(folder,meta),dict(db.execute("SELECT address,name FROM entries WHERE run=? AND kind='function'",(r["run"],)))
def _changes(root,db,r,sha,since):
    """(what changed since the run of another program, connection to that program, its run). Kept next to the index; the runs are checked by their hashes."""
    from . import changes
    if not isinstance(since,str) or not re.fullmatch(r"[0-9a-f]{4,64}",since):raise ValueError("since is the start of the SHA-256 of an earlier program, as in the list of programs")
    _,old,was,q=_open(root,since)
    try:
        if was==sha:raise ValueError("since has to be another program than the one that is asked about")
        if (r["kind"],q["kind"])!=("ghidra","ghidra"):raise ValueError("Only two programs analyzed with Ghidra can be compared")
        (new_detail,_),(old_detail,_)=_detail(root,db,r),_detail(root,old,q);key={"format":2,"new":[r["functions_sha256"],new_detail.meta["detail_sha256"]],"old":[q["functions_sha256"],old_detail.meta["detail_sha256"]]};kept=_folder(root)/f"{sha[:24]}-{was[:24]}.changes"
        with contextlib.suppress(OSError,ValueError):
            if not is_link(kept) and (d:=load_object(kept,MAX_EXPORT)).get("key")==key:return d,old,q
        d={"key":key,**changes.report(old_detail.run,new_detail.run,(old_detail,new_detail),authorized=True)}
        with contextlib.suppress(OSError,ValueError),_lock(root):
            # A reader may not write here. Then the comparison is made again the next time.
            t=kept.with_suffix(".part");t.write_text(json.dumps(d,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n");patient(os.replace,t,kept)
        return d,old,q
    except BaseException:old.close();raise
def _changed(root,db,r,sha,ident,since,max_chars,offset):
    """The list of what changed, or the changed lines of one function."""
    d,old,q=_changes(root,db,r,sha,since)
    with closing(old):
        new=dict(db.execute("SELECT address,id FROM entries WHERE run=? AND kind='function'",(r["run"],)));names=dict(db.execute("SELECT id,name FROM entries WHERE run=? AND kind='function'",(r["run"],)));was={a:(i,n) for a,i,n in old.execute("SELECT address,id,name FROM entries WHERE run=? AND kind='function'",(q["run"],))}
        if ident=="changes":
            out=[];used=0;rows=[*d["rows"],*({"address":a,"state":"removed"} for a in d["removed"])]
            for x in rows[offset:]:
                gone=x["state"]=="removed";i=was[x["address"]][0] if gone else new[x["address"]];row={"id":i,"name":was[x["address"]][1] if gone else names[i],"state":x["state"]}
                if "was" in x:row.update({"was":was[x["was"]][0],"why":x["why"]},**({"old_name":was[x["was"]][1]} if was[x["was"]][1]!=row["name"] else {}))
                if "lines" in x:row["lines"]=x["lines"]
                used+=len(json.dumps(row))
                if out and used>max_chars:break
                out.append(row)
            end=offset+len(out);return {"kind":"changes","certainty":"inferred","since_run":q["run_id"][:16],"counts":d["counts"],"characters":d["characters"],"note":"same: the machine code is the same and leads to the same places. id of a removed function belongs to the earlier program. lines: changed lines, or all lines of a new function.","rows":out,**({"next_offset":end} if end<len(rows) else {})}
        e=_entry(db,r["run"],ident);same=dict(map(tuple,d["same"]));row=next((x for x in d["rows"] if x["address"]==e["address"]),None)
        if e["kind"]!="function" or row is None and e["address"] not in same:raise ValueError("Only functions of the program can be compared")
        if row is None:return {"id":ident,"name":e["name"],"state":"same","certainty":"inferred","was":was[same[e["address"]]][0],"old_name":was[same[e["address"]]][1]}
        if row["state"]=="new":return {"id":ident,"name":e["name"],"state":"new","certainty":"inferred"}
        from .changes import difference
        i,name=was[row["was"]];text=difference({"pseudo_c":_entry(old,q["run"],i)["text"]},{"pseudo_c":e["text"]},d["names"]);page=text[offset:offset+max_chars];end=offset+len(page)
        return {"id":ident,"name":e["name"],"state":"changed","certainty":"inferred","was":i,"old_name":name,"why":row["why"],"similarity":row["similarity"],"text":page or "The pseudo-C has no other lines, only the machine code differs.",**({"next_offset":end} if end<len(text) else {})}
@_query
def partners(root,since,binary=None):
    """Which function of an earlier program is which one now: {"entries": {old id: (state, new id, new name, why)}} with the state same, changed or removed."""
    root,db,sha,r=_open(root,binary)
    with closing(db):
        d,old,q=_changes(root,db,r,sha,since)
        with closing(old):
            new={a:(i,n) for a,i,n in db.execute("SELECT address,id,name FROM entries WHERE run=? AND kind='function'",(r["run"],))};was=dict(old.execute("SELECT address,id FROM entries WHERE run=? AND kind='function'",(q["run"],)))
            out={was[a]:("same",*new[b],None) for b,a in d["same"]};out.update({was[x["was"]]:("changed",*new[x["address"]],x["why"]) for x in d["rows"] if "was" in x});out.update({was[a]:("removed",None,None,None) for a in d["removed"]})
            return {"was":old.execute("SELECT value FROM meta WHERE key='binary_sha256'").fetchone()[0],"was_run":q["run_id"][:16],"now":sha,"now_run":r["run_id"][:16],"entries":out}
@_query
def show(root,ident,*,max_chars=6000,offset=0,part="code",at=None,find=None,since=None,binary=None,run=None):
    """One entry with its direct callers and callees. part: asm, cfg, flow, calls, callers or data of a function, instead of its pseudo-C; c is the pseudo-C made ready for a compiler.

    ident can also be the address or name of a variable, a table or a C++ class of the program: then the answer says who uses it, or its bases and virtual functions. "classes" lists the classes and "structures" the inferred structures (S0001…); offset then counts rows.

    since: the start of the SHA-256 of an earlier program. "changes" then lists the functions that are not the same any more, and a function shows only its changed lines."""
    if type(max_chars) is not int or not 100<=max_chars<=100000 or type(offset) is not int or offset<0:raise ValueError("Invalid size options")
    from . import detail
    if part not in ("code","c",*detail.PARTS) or at is not None and not (isinstance(at,str) and re.fullmatch(r"(?:0x)?[0-9a-fA-F]{1,16}",at)) or find is not None and not (isinstance(find,str) and 0<len(find)<=200):raise ValueError("Use one of these parts: code, c, "+", ".join(detail.PARTS))
    root,db,sha,r=_open(root,binary,run)
    with closing(db):
        if ident=="changes" and since is None:raise ValueError("Say with since which earlier program to compare with")
        if since is not None:
            if part!="code" or at is not None or find is not None:raise ValueError("since goes with changes or with a function, and without part, at or find")
            return {"status":"found","basis":"index","binary":sha[:16],"run":r["run_id"][:16],"since":since[:16],**_changed(root,db,r,sha,ident,since,max_chars,offset)}
        if ident=="differences":
            from . import crosscheck
            return {"status":"found","basis":"index","binary":sha[:16],"id":ident,**crosscheck.listing(root,sha,offset)}
        known=db.execute("SELECT kind,address FROM entries WHERE run=? AND id=?",(r["run"],str(ident))).fetchone();head={"status":"found","basis":"index","binary":sha[:16],"run":r["run_id"][:16]}
        if known is None and r["kind"] in GHIDRA and isinstance(ident,str):
            try:
                found=detail.thing(*_asked(root,db,r,ident))
                if ident=="structures" or re.fullmatch(r"S\d{4,}",ident):
                    from . import structures
                    s=_structures(root,db,r);found=structures.listing(s,offset) if ident=="structures" else structures.show(s,ident,_detail(root,db,r)[1])
                if found is None and ident=="classes":from . import classes;found={"kind":"classes","certainty":"observed",**classes.listing(_detail(root,db,r)[0],offset)}
            except ValueError as e:
                if "no assembly" not in str(e) or ident in ("classes","structures"):raise
                found=None
            if found:return {**head,"id":ident,"kind":"data",**found}
        if part!="code":
            if known is None:raise ValueError("No such entry in this run: "+str(ident)[:40])
            if known[0]!="function" or r["kind"] not in GHIDRA:raise ValueError("Only functions of a program analyzed with Ghidra have these parts")
            d,names=_detail(root,db,r)
            if part=="c":
                if at is not None or find is not None:raise ValueError("at and find need another part")
                from . import pseudo
                return {**head,"id":ident,"name":names.get(known[1]),"address":known[1],"part":"c",**pseudo.show(pseudo.Program(d.run,detail=d),known[1],max_chars,offset)}
            callers=[a for a, in db.execute("SELECT DISTINCT n.address FROM edges e JOIN entries n ON n.run=e.run AND n.id=e.source WHERE e.run=? AND e.target=? AND e.kind IN ('call','computed_call') ORDER BY n.seq LIMIT 40",(r["run"],ident))] if part=="callers" else ()
            return {**head,"id":ident,"name":names.get(known[1]),"address":known[1],**detail.show(d,known[1],part,names,callers=callers,at=at,find=find,max_chars=max_chars,offset=offset)}
        if at is not None or find is not None:raise ValueError("at and find need a part other than code")
        e=_entry(db,r["run"],ident);text=e["text"][offset:offset+max_chars];end=offset+len(text)
        out={"status":"found","basis":"index","binary":sha[:16],"run":r["run_id"][:16],**{k:e[k] for k in ("id","name","address","certainty")},"kind":_called(e["kind"],r["kind"]),"partial":bool(e["partial"]),"text":text,**({"next_offset":end} if end<len(e["text"]) else {})}
        if e["kind"]=="function":
            if offset==0 and r["kind"] in GHIDRA and (of:=_methods(root,db,r)):out.update({"method_of":of[e["address"]]} if e["address"] in of else {})
            if offset==0 and r["kind"] in GHIDRA:
                with contextlib.suppress(ValueError,OSError):
                    from .structures import of_function
                    if s:=of_function(_structures(root,db,r),e["address"]):out["parameter_structures"]=s
            near=lambda sql:[{"id":i,"name":n} for i,n in db.execute(sql,(r["run"],e["id"]))]
            calls=near("SELECT DISTINCT target,target_name FROM edges WHERE run=? AND source=? ORDER BY target IS NULL,target,target_name");callers=near("SELECT DISTINCT e.source,n.name FROM edges e JOIN entries n ON n.run=e.run AND n.id=e.source WHERE e.run=? AND e.target=? ORDER BY n.seq")
            if offset==0 and r["kind"] in (*GHIDRA,"map"):
                from .crosscheck import of_function as others
                if x:=others(db,r["run"],r["kind"],e["address"]):out["other_tool"]=x
                if x:=_older(root,sha,e["address"]):out["older_version"]=x
            out.update(references=e["refs"],calls=calls[:40],callers=callers[:40],**({"more_calls":len(calls)-40} if len(calls)>40 else {}),**({"more_callers":len(callers)-40} if len(callers)>40 else {}))
    return out

def _older(root,sha,address):
    """The same function in an older version of this program: what was found out there holds here too, when its code is the same."""
    from . import versions
    for v in versions.before(root,sha,address):
        try:_,db,old,r=_open(root,v["binary"])
        except ValueError:continue  # that program is not in the index
        with closing(db):
            rows=db.execute("SELECT e.id,e.name,e.usable,r.run_id FROM entries e JOIN runs r ON r.run=e.run WHERE e.kind='function' AND e.address=? AND r.kind IN ('ghidra','spot','map') ORDER BY (e.usable AND r.kind!='map') DESC,r.run DESC",(v["address"],)).fetchone()
        if rows:return {"code_is":v["state"],"binary":old[:16],"id":rows[0],"name":rows[1],"run":rows[3][:16]}
    return None
@_query
def named(root,name,*,binary):
    """The class or function with this name in the default run of a program, with its text and tool; None if there is none."""
    if not isinstance(name,str):return None
    _,db,sha,r=_open(root,binary)
    with closing(db):
        found=db.execute("SELECT id FROM entries WHERE run=? AND kind='function' AND name=?",(r["run"],name)).fetchone()
        if found is None:return None
        e=_entry(db,r["run"],found[0]);tool,version=db.execute("SELECT tool,tool_version FROM runs WHERE run=?",(r["run"],)).fetchone()
        return {"id":e["id"],"name":e["name"],"text":e["text"],"partial":bool(e["partial"]),"tool":tool,"tool_version":version}

def _walk(db,run,seeds,depth,direction,limit):
    """Breadth-first and bounded, so cycles end by themselves. Returns {id: distance} in visiting order and whether it was cut."""
    seen={i:0 for i in seeds};layer=list(seeds)
    sql={"callees":"SELECT DISTINCT target FROM edges WHERE run=? AND source=? AND target IS NOT NULL ORDER BY target","callers":"SELECT DISTINCT source FROM edges WHERE run=? AND target=? ORDER BY source"}
    for d in range(1,depth+1):
        after=[]
        for i in layer:
            for way in ("callees","callers") if direction=="both" else (direction,):
                for t, in db.execute(sql[way],(run,i)).fetchall():
                    if t in seen:continue
                    if len(seen)>=limit:return seen,True
                    seen[t]=d;after.append(t)
        layer=after
    return seen,False

def _around(db,run,seeds,depth,limit):
    """Callees first. Then who calls the starting functions, and what those callers use directly: without names, a search often lands in a helper."""
    seen,cut=_walk(db,run,seeds,depth+1,"callees",limit);inner={i:d for i,d in seen.items() if d<=depth}
    for seed in seeds:
        callers=[i for i,d in _walk(db,run,[seed],1,"callers",limit)[0].items() if d and i not in inner]
        # A function with many callers is a general helper; its callers have little in common.
        if len(callers)>4:continue
        for c in callers:
            inner[c]=min(depth,1) if depth else 1
            for i,d in _walk(db,run,[c],1,"callees",limit)[0].items():
                if d and i not in inner:inner[i]=2 if depth>=2 else depth+1
    far={**inner,**{i:d for i,d in seen.items() if i not in inner}};return dict(sorted(far.items(),key=lambda x:x[1])),cut  # nearest first

def _direction(depth,direction,extra=()):
    if type(depth) is not int or not 0<=depth<=8 or direction not in ("callees","callers","both",*extra):raise ValueError("Use a depth from 0 to 8 and callees, callers or both")

@_query
def neighbors(root,ident,*,depth=2,direction="callees",limit=100,binary=None,run=None):
    """Functions around one function, without their text."""
    _direction(depth,direction)
    if type(limit) is not int or not 1<=limit<=1000:raise ValueError("Use a limit from 1 to 1000")
    _,db,sha,r=_open(root,binary,run)
    with closing(db):
        if _entry(db,r["run"],ident)["kind"]!="function":raise ValueError("Only functions have neighbors")
        seen,cut=_walk(db,r["run"],[ident],depth,direction,limit);rows=[];outside=set();unresolved=0
        for i,d in seen.items():
            name,refs,stub,size=db.execute("SELECT name,refs,stub,length(text) FROM entries WHERE run=? AND id=?",(r["run"],i)).fetchone();rows.append({"id":i,"name":name,"distance":d,"chars":size,**({"references":refs} if refs!="available" else {}),**({"library_stub":True} if stub else {})})
            for kind,name in db.execute("SELECT kind,target_name FROM edges WHERE run=? AND source=? AND target IS NULL",(r["run"],i)):
                if kind=="unresolved_call":unresolved+=1
                else:outside.add(name)
        edges=[[a,b] for a,b in db.execute("SELECT DISTINCT source,target FROM edges WHERE run=? AND target IS NOT NULL ORDER BY source,target",(r["run"],)) if a in seen and b in seen]
    return {"status":"found","basis":"index","binary":sha[:16],"run":r["run_id"][:16],"certainty":"inferred","functions":rows,"calls":edges[:2000],"outside_export":sorted(outside)[:50],"functions_with_unresolved_calls":unresolved,"cut":cut or len(edges)>2000 or len(outside)>50}

@_query
def outside(root,binary=None,run=None):
    """What a program calls that is not its own code: {name: [(id, name) of each function that calls it]}. A function that only passes on to the system is skipped, and its callers stand in its place."""
    _,db,_,r=_open(root,binary,run);out={}
    with closing(db):
        for name,i,who in db.execute("SELECT e.target_name,e.source,n.name FROM edges e JOIN entries n ON n.run=e.run AND n.id=e.source WHERE e.run=? AND e.target IS NULL AND e.kind IN ('call','computed_call') AND e.target_name<>'' ORDER BY n.seq",(r["run"],)).fetchall():
            v=out.setdefault(name,{})
            for x in db.execute("SELECT DISTINCT n.id,n.name FROM edges e JOIN entries n ON n.run=e.run AND n.id=e.source WHERE e.run=? AND e.target=? AND e.kind IN ('call','computed_call') ORDER BY n.seq",(r["run"],i)).fetchall() if who==name else [(i,who)]:v[x]=1
    return {k:list(v) for k,v in out.items()}
@_query
def coverage(root,binary=None,run=None):
    """How far one analysis went, in numbers: whether it ended, whether a limit was reached, and how many functions are not whole and why."""
    _,db,sha,r=_open(root,binary,run)
    with closing(db):
        config=json.loads(db.execute("SELECT config FROM runs WHERE run=?",(r["run"],)).fetchone()[0]);kinds=dict(db.execute("SELECT kind,count(*) FROM entries WHERE run=? GROUP BY kind",(r["run"],)).fetchall())
        n=lambda w:db.execute("SELECT count(*) FROM entries WHERE run=? AND kind='function' AND "+w,(r["run"],)).fetchone()[0]
        return {"binary":sha[:16],"run":r["run_id"][:16],"kind":r["kind"],"partial":bool(r["partial"]),"status":str(config.get("status")),"limit":bool(config.get("limit_reached")),"types":kinds.get("type",0),"facts":kinds.get("fact",0),
            "counts":{"functions":kinds.get("function",0),"without_code":n("usable=0"),"cut":n("usable=1 AND partial=1 AND refs='available'"),"refs_partial":n("usable=1 AND refs='partial'"),"refs_missing":n("usable=1 AND refs='missing'")}}

# ---- results of jobs

def results(root):
    """Finished jobs whose result can be indexed, and whether it is."""
    root=_root(root);base=root/"runs/jobs";runs=overview(root)["runs"];paths={r["path"] for r in runs};known=set()
    for p in _indexes(root):
        with closing(_connect(p,ledger(root)["project_id"],p.stem)) as db:known|={(r[0],p.stem,r[1]) for r in db.execute("SELECT functions_sha256,kind FROM runs")}
    out=[];names=_names(root)
    for p in sorted(base.iterdir()) if base.is_dir() and not is_link(base) else []:
        if is_link(p) or not (p/"job.json").is_file():continue
        at=p/"out";places=[at,*sorted(x for x in (at.iterdir() if at.is_dir() and not is_link(at) else ()) if re.fullmatch("A-[0-9a-f]{16}",x.name) and not is_link(x))];made=[(x,n) for x in places for n in RUNS if (x/n).is_file() and not is_link(x/n)]
        out+=[_result(root,p.name,x,n,paths,known,names) for x,n in made]
    return out
def _result(root,job,at,n,paths,known,names):
    rel=at.relative_to(root).as_posix();row={"job":job,"path":rel,"kind":RUNS[n]}
    try:meta=load_object(at/n);sha=meta["input"]["sha256"];row["kind"]=_kind(n,meta);return {**row,"binary":sha,"name":names.get(sha),"indexed":rel in paths or (meta["functions_sha256"],sha,row["kind"]) in known}
    except (ValueError,OSError,KeyError,TypeError) as e:return {**row,"binary":None,"name":None,"indexed":False,"problem":str(e)[:200]}
def gather(root,job=None,*,authorized):
    """Index what finished jobs found. A result that cannot be read does not stop the others."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);done=[];bad=[]
    for r in results(root):
        if r["indexed"] or job not in (None,r["job"]):continue
        try:done.append({**add(root,root/r["path"],authorized=True),"job":r["job"],"name":r["name"]})
        except (ValueError,OSError,KeyError,TypeError,sqlite3.DatabaseError) as e:bad.append({"job":r["job"],"name":r["name"],"problem":str(e)[:300]})
    return {"status":"partial" if bad else "ok","added":done,"problems":bad}

# ---- context packs

def _check_cached(out,new,rel):
    """Accept a stored pack only if every file equals the one just built. It is never repaired silently."""
    wrong=f"Cached pack does not match its verified source; review and delete {rel}, then try again"
    if is_link(out) or any(is_link(p) for p in (out.iterdir() if out.is_dir() else ())):raise ValueError("Symlinks are not allowed in a cached pack")
    if not out.is_dir() or {p.name for p in out.iterdir()}!={p.name for p in new.iterdir()}:raise ValueError(wrong)
    for p in new.iterdir():
        want=p.read_bytes()
        try:same=(out/p.name).is_file() and read_bounded(out/p.name,len(want))==want
        except ValueError:same=False
        if not same:raise ValueError(wrong)

@_query
def pack(root,*,authorized,ids=(),text=None,seeds=None,depth=3,direction="around",max_bytes=32000,role="reconstruct",layouts=(),binary=None,run=None):
    """Evidence packet for one question: the chosen functions, then their neighbors, nearest first, within a size limit. Without seeds, every function that matches the text as well as the best one starts it, up to four."""
    if not authorized:raise ValueError("Explicit authorization required")
    _direction(depth,direction,("around",));ids=list(dict.fromkeys(ids))
    if bool(ids)==(text is not None):raise ValueError("Choose functions by ID or by one search text")
    if len(ids)>20 or seeds is not None and (type(seeds) is not int or not 1<=seeds<=20) or type(max_bytes) is not int or not 4000<=max_bytes<=1000000 or role not in ROLES:raise ValueError("Invalid pack options")
    root,db,sha,r=_open(root,binary,run);db.close();source=root/_run_path(root,root/r["path"]);found=_read_run(source)
    if found[0]!=sha or _run_id(*found[:2])!=r["run_id"]:raise ValueError("The run changed after it was indexed; import it again")
    # Select from the checked run, not from the stored index: the choice and the names left out are part of the evidence.
    with closing(_fresh(*found,terms_too=text is not None)) as db:
        if text is not None:
            _,hits=_scored(db,1,text,"function");hits=[(score[:6],h["id"]) for score,h in hits if db.execute("SELECT usable FROM entries WHERE run=1 AND id=?",(h["id"],)).fetchone()[0]];ids=[i for score,i in hits if seeds or score==hits[0][0]][:seeds or MAX_SEEDS]
            if not ids:return {"status":"no_match","binary":sha[:16],"run":r["run_id"][:16],"text":text}
        for i in ids:
            e=_entry(db,1,i)
            if e["kind"]!="function" or not e["usable"]:raise ValueError("Not a usable function: "+i)
        # One step further than asked, so the pack can name what lies just outside.
        told=_WORD.findall(text) if text else [];told=[w for w in told if w.casefold() not in _LINKING] or told
        focus=list(dict.fromkeys(w.casefold() for w in (*told,*(db.execute("SELECT name FROM entries WHERE run=1 AND id=?",(i,)).fetchone()[0] for i in ids))))
        seen,cut=_around(db,1,ids,depth,1000) if direction=="around" else _walk(db,1,ids,min(depth+1,9),direction,1000);order=[];outside=[]
        for i,d in seen.items():
            name,usable,stub=db.execute("SELECT name,usable,stub FROM entries WHERE run=1 AND id=?",(i,)).fetchone()
            reason=None if i in ids else "depth" if d>depth else "no_code" if not usable else "library_stub" if stub else None
            if reason:outside.append({"id":i,"name":name[:120],"reason":reason})
            else:order.append(i)
    digests=[digest_object(load_object(Path(p),4*1024*1024)) for p in layouts]
    request={"format":PACK_FORMAT,"run":r["run_id"],"functions":ids,"depth":depth,"direction":direction,"max_bytes":max_bytes,"role":role,"layouts":digests,"focus":focus}
    key=digest_object(request);rel=f"{PACKS}/{key[:32]}";out=root/rel
    for p in (root/"runs",root/PACKS,out):
        if is_link(p):raise ValueError("Symlinks are not allowed in a run path")
    (root/PACKS).mkdir(mode=0o700,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".rf-pack-",dir=root/PACKS) as t:
        new=Path(t)/"pack";packet=prepare(source,new,authorized=True,role=role,layouts=layouts,select=order,max_bytes=max_bytes,selection={"key":key,"request":request,"outside":outside,"search_was_cut":cut},focus=focus)
        # prepare read the files again, so make sure that it saw the same run and layouts.
        facts=packet.get("android",[])
        if packet["input"]["sha256"]!=sha or packet["functions_sha256"]!=r["functions_sha256"] or facts!=found[4][:len(facts)] or [x["report_sha256"] for x in packet.get("layouts",[])]!=digests or _run_id(*_read_run(source)[:2])!=r["run_id"]:raise ValueError("The run or a layout changed while it was read; try again")
        size=(new/"packet.json").stat().st_size
        if size>max_bytes:raise ValueError("Size limit is too small for this evidence")
        cached=out.exists()
        if not cached:
            # A finished pack appears in one step. If another process made the same pack first, that one is compared.
            try:os.rename(new,out)
            except OSError:
                if not out.exists():raise
                cached=True
        if cached:_check_cached(out,new,rel)
    s=packet["selection"]
    return {"status":"ready","cached":cached,"packet":f"{rel}/packet.json","packet_id":packet["packet_id"],"functions":[{"id":x["evidence_id"],"name":x["name"],**({"truncated":True} if x["truncated"] else {})} for x in packet["selected_functions"]],
            "omitted":s["omitted"],"omitted_total":s["omitted_total"],"bytes":size,"estimated_tokens":(size+2)//3,"scope":"The token count is a rough estimate of one token for each three bytes. Omitted functions are named in the pack; ask for them by ID."}
