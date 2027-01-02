"""What was seen of a picture, kept by its SHA-256, so that no picture is looked at twice: not in a second run, not in another folder, not in another game with the same file.

    eyes.db in the folder of ReverseForge, never in a project and never sent anywhere: the vectors come from the files of the person's games.
      vectors   model and its version, picture -> a row of numbers (half precision)
      looks     picture -> what its pixels say by themselves (size, gray, alpha, unit vectors, how the channels move together)
      seats     a texture inside a package -> its picture and what its name and pixels say together, as long as the package is the same file
      heard     what a model with words answered (texture_ask), with the model and the question it was asked
      runs      how long each pass took, on what, and how much memory of the card
      kept_out  pictures that measure how right the answers are; nothing ever learns from them"""
import json
import sqlite3
import time
from contextlib import contextmanager
from .evidence import is_link

_SQL="""CREATE TABLE IF NOT EXISTS vectors(eye TEXT NOT NULL,sha TEXT NOT NULL,row BLOB NOT NULL,PRIMARY KEY(eye,sha)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS looks(sha TEXT PRIMARY KEY,said TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS seats(package TEXT NOT NULL,path TEXT NOT NULL,sha TEXT,said TEXT NOT NULL,PRIMARY KEY(package,path)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS heard(model TEXT NOT NULL,sha TEXT NOT NULL,said TEXT NOT NULL,at INTEGER NOT NULL,PRIMARY KEY(model,sha)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS runs(at INTEGER NOT NULL,what TEXT NOT NULL,said TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kept_out(sha TEXT PRIMARY KEY,why TEXT NOT NULL) WITHOUT ROWID"""
def place():
    from .needs import home
    d=home()/"texture-vectors"
    if is_link(d) or is_link(d/"eyes.db"):raise ValueError("The folder of the vectors is not a normal folder")
    return d/"eyes.db"
def there():return place().is_file()
@contextmanager
def opened():
    p=place();p.parent.mkdir(parents=True,exist_ok=True);db=sqlite3.connect(p,timeout=30,isolation_level=None)
    try:
        db.execute("PRAGMA journal_mode=WAL");db.execute("PRAGMA synchronous=NORMAL")
        for s in _SQL.split(";"):db.execute(s)
        yield db
    finally:db.close()
def _all(db,rows):
    db.execute("BEGIN IMMEDIATE")
    try:rows(db);db.execute("COMMIT")
    except BaseException:db.execute("ROLLBACK");raise
def _some(db,sql,shas,first=()):
    """Rows for some pictures, asked for in parts, because SQLite takes only so many at once."""
    shas=list(shas)
    for i in range(0,len(shas),900):
        v=shas[i:i+900];yield from db.execute(sql+" IN ("+",".join("?"*len(v))+")",(*first,*v))
def put(db,eye,shas,rows):
    import numpy as np
    b=np.asarray(rows,np.float16);_all(db,lambda d:d.executemany("INSERT OR REPLACE INTO vectors VALUES(?,?,?)",[(eye,s,r.tobytes()) for s,r in zip(shas,b)]))
def have(db,eye,shas):return {s for s,in _some(db,"SELECT sha FROM vectors WHERE eye=? AND sha",shas,(eye,))}
def vectors(eye,shas):
    """(the pictures that were looked at, their vectors of length one)"""
    import numpy as np
    if not there():return [],np.zeros((0,1),np.float32)
    with opened() as db:got=dict(_some(db,"SELECT sha,row FROM vectors WHERE eye=? AND sha",dict.fromkeys(shas),(eye,)))
    k=sorted(got)
    if not k:return [],np.zeros((0,1),np.float32)
    a=np.frombuffer(b"".join(got[s] for s in k),np.float16).reshape(len(k),-1).astype(np.float32);return k,a/np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-9)
def looks(shas):
    if not there():return {}
    with opened() as db:return {s:json.loads(t) for s,t in _some(db,"SELECT sha,said FROM looks WHERE sha",dict.fromkeys(shas))}
def package_id(path):
    """A package by its name, size and time: reading tens of gigabytes only to name it would cost more than looking at its textures."""
    from pathlib import Path
    p=Path(path).resolve();s=p.stat();return f"{p}|{s.st_size}|{s.st_mtime_ns}"
def seats(package):
    """{path in the package: {sha, kind, why} or {problem}}"""
    if not there():return {}
    with opened() as db:return {p:{"sha":s,**json.loads(w)} for p,s,w in db.execute("SELECT path,sha,said FROM seats WHERE package=?",(package_id(package),))}
def heard(model,shas):
    if not there():return {}
    with opened() as db:return {s:json.loads(t) for s,t in _some(db,"SELECT sha,said FROM heard WHERE model=? AND sha",dict.fromkeys(shas),(model,))}
def note(db,what,said):db.execute("INSERT INTO runs VALUES(?,?,?)",(int(time.time()),what,json.dumps(said,ensure_ascii=False)))
def keep_out(shas,why):
    with opened() as db:_all(db,lambda d:d.executemany("INSERT OR REPLACE INTO kept_out VALUES(?,?)",[(s,why) for s in shas]))
def kept_out():
    if not there():return set()
    with opened() as db:return {s for s,in db.execute("SELECT sha FROM kept_out")}
def status():
    if not there():return {"file":str(place()),"pictures":0,"vectors":{},"runs":[]}
    with opened() as db:
        return {"file":str(place()),"bytes":place().stat().st_size,"pictures":db.execute("SELECT count(*) FROM looks").fetchone()[0],"vectors":dict(db.execute("SELECT eye,count(*) FROM vectors GROUP BY eye")),"answers_of_models_with_words":dict(db.execute("SELECT model,count(*) FROM heard GROUP BY model")),"kept_out_of_learning":db.execute("SELECT count(*) FROM kept_out").fetchone()[0],"runs":[{"at":a,"what":w,**json.loads(s)} for a,w,s in db.execute("SELECT at,what,said FROM runs ORDER BY rowid DESC LIMIT 10")]}
