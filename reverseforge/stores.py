"""Private stores for project files, behind one small contract.

A store keeps files under their SHA-256. Every provider has the methods of FolderStore, and tests/store_contract.py
holds the checks that each provider must pass. This file has the store in a local folder and no network code. The store
in Google Drive is in drive.py.

    open()                      check that this is an empty place or a store of the same project; sets id or None
    lock()                      one writer at a time
    describe()                  how a plan names the place, without secrets
    has(sha,size)               is a finished file there; verify(sha,size) reads it and compares the hash
    pending(sha,size)           bytes of an unfinished copy; room(need) raises when they do not fit
    begin()                     mark an empty place as a store
    put(source,sha,size,budget) copy in parts and continue after an interruption; (finished, copied, kept)
    get(sha,size,...)           the same in the other direction, to a new local file
    receipt(name,doc)           keep a small JSON record
    manifest(doc)               replace the readable list of files in the store
    snapshot(doc)               add the record of a backup of the whole project; older ones stay
    snapshots(n)                (the newest n records, newest first, a damaged one as {}; whether there are more)
    type, cost, remote, valid() name, price, whether files leave this computer, and form of a place
"""
import contextlib
import json
import os
import re
import shutil
import tempfile
import uuid
from pathlib import Path
from .evidence import is_link,digest_bytes,load_object,patient
from .largefiles import MIB,stream_hash
from .projects import _lock

PART=8*MIB
RESERVE=64*MIB
FOLDERS=("objects","partial","receipts","backups")
_ID=re.compile(r"[0-9a-f]{32}")

def _make(base,folder):
    """Create folders below base one by one. A link or a file in the way is refused, also a broken link."""
    q=base
    for part in folder.relative_to(base).parts:
        q=q/part
        if is_link(q):raise ValueError("Symlinks are not allowed in a transfer or store")
        if not q.exists():q.mkdir(mode=0o700)
        elif not q.is_dir():raise ValueError("Unexpected file in place of a folder: "+part)

def _write(base,path,obj):
    """Replace a small JSON file below base in one step."""
    _make(base,path.parent)
    fd,name=tempfile.mkstemp(prefix=".rf-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as f:json.dump(obj,f,indent=1,ensure_ascii=False);f.write("\n");f.flush();os.fsync(f.fileno())
        patient(os.replace,name,path)
    except BaseException:
        Path(name).unlink(missing_ok=True);raise

def _layout(dest):
    """Look at every place of a store that is read or written, before anything is written there."""
    def rows(folder):
        out=sorted(folder.iterdir())
        if any(is_link(p) for p in out):raise ValueError("Symlinks are not allowed in a store")
        return out
    for p in rows(dest):
        if p.name in FOLDERS:
            if not p.is_dir():raise ValueError("Unexpected file in place of a folder: "+p.name)
            for q in rows(p):
                if p.name=="objects":
                    if not q.is_dir():raise ValueError("Unexpected file in the store: objects/"+q.name[:80])
                    rows(q)
                elif not q.is_file():raise ValueError(f"Unexpected folder in the store: {p.name}/{q.name[:80]}")
        elif p.name=="store.json" and not p.is_file():raise ValueError("Invalid store marker")

def _outside(root,dest):
    if root==dest or root in dest.parents or dest in root.parents:raise ValueError("The destination must be outside the project")

def _parts(size):return -(-size//PART)

def _room(folder,need):
    if need and need+RESERVE>shutil.disk_usage(folder).free:raise ValueError("Not enough free space at the destination")

def _store(dest,project):
    """A checked destination: a real folder that is empty or already belongs to this project."""
    dest=Path(os.path.abspath(dest))
    if is_link(dest) or not dest.is_dir():raise ValueError("The destination must be an existing real folder")
    dest=dest.resolve()
    if any((p/".git").exists() for p in (dest,*dest.parents)):raise ValueError("The destination is inside a Git repository, where private files could be published")
    _layout(dest);marker=dest/"store.json"
    if not marker.exists():
        if any(p.name!=".rf.lock" for p in dest.iterdir()):raise ValueError("Use an empty folder, or one that already is a store of this project")
        return dest,None
    d=load_object(marker,65536)
    if d.get("kind")!="reverseforge-store" or d.get("schema_version")!=1 or not isinstance(d.get("store_id"),str) or not _ID.fullmatch(d["store_id"]):raise ValueError("Invalid store marker")
    if d.get("project_id")!=project:raise ValueError("This store belongs to a different project")
    return dest,d["store_id"]

def _object(store,sha):
    p=store
    for part in ("objects",sha[:2],sha):
        p=p/part
        if is_link(p):raise ValueError("Symlinks are not allowed in a store")
    return p

def _read_part(f,n):
    out=bytearray()
    while len(out)<n:
        b=f.read(min(MIB,n-len(out)))
        if not b:break
        out+=b
    return bytes(out)

def _partial(folder,sha):
    """Data and journal of an unfinished copy. A second hard link would let a write reach a file outside."""
    found=folder/(sha+".part"),folder/(sha+".json")
    for p in (folder,*found):
        if is_link(p):raise ValueError("Symlinks are not allowed in a transfer")
    for p in found:
        if p.exists() and (not p.is_file() or p.stat().st_nlink!=1):raise ValueError("An unfinished copy is not a plain file, or has a second link")
    return found

def _pending(folder,sha,size):
    """Bytes of an unfinished copy that are already there."""
    data,_=_partial(folder,sha);return min(data.stat().st_size,size) if data.exists() else 0

class Budget(list):
    """A budget without a limit for transfers that a person watches: it tells how much of a file is there after each part, and ends when stop is set."""
    def __init__(self,tell,stop):super().__init__([None]);self.tell=tell;self.stop=stop
    def __getitem__(self,i):return 0 if self.stop.is_set() else super().__getitem__(i)
def _tell(budget,sha,at):
    if isinstance(budget,Budget):budget.tell(sha,at)
def _copy(base,source,final,partial,size,sha,budget):
    """Copy in parts with a journal. After an interruption, parts that still match their recorded hash are kept.

    budget is a one-item list with the number of parts that may still be copied, or None. Returns (done, copied, kept)."""
    _make(base,partial);data,journal=_partial(partial,sha)
    good=[]
    if journal.is_file() and data.is_file():
        # A crash can cut the last line. Everything before it is still checked against the data.
        rows=[]
        for line in journal.read_text(encoding="utf-8",errors="replace").splitlines():
            try:rows.append(json.loads(line))
            except ValueError:break
        if rows and rows[0]=={"sha256":sha,"size":size,"part_bytes":PART}:good=[x for x in rows[1:] if isinstance(x,str)]
    kept=0
    if good:
        with data.open("rb") as f:
            for i,h in enumerate(good):
                want=min(PART,size-i*PART)
                if want<=0:break
                part=_read_part(f,want)
                if len(part)!=want or digest_bytes(part)!=h:break
                kept+=1
    good=good[:kept];copied=0
    with journal.open("w",encoding="utf-8",newline="\n") as j,data.open("r+b" if data.exists() else "w+b") as t,source.open("rb") as s:
        os.chmod(data,0o600);j.write("".join(json.dumps(x)+"\n" for x in ({"sha256":sha,"size":size,"part_bytes":PART},*good)));j.flush();os.fsync(j.fileno());at=min(kept*PART,size);t.truncate(at);t.seek(at);s.seek(at);_tell(budget,sha,at)
        while at<size:
            if budget[0] is not None:
                if budget[0]<=0:return False,copied,kept
                budget[0]-=1
            part=_read_part(s,min(PART,size-at))
            if len(part)!=min(PART,size-at):break
            t.write(part);t.flush();os.fsync(t.fileno());j.write(json.dumps(digest_bytes(part))+"\n");j.flush();os.fsync(j.fileno());at+=len(part);copied+=1;_tell(budget,sha,at)
    # Read back everything that was written. This also finds a source that changed between two attempts.
    if stream_hash(data)!={"size":size,"sha256":sha}:
        data.unlink();journal.unlink();raise ValueError("The copy does not match the recorded hash. The source changed or a read failed; the partial copy was removed")
    _make(base,final.parent);os.replace(data,final);journal.unlink();return True,copied,kept

class FolderStore:
    type="folder"
    cost={"estimate":0,"limit":0,"basis":"A folder on this computer. No provider is used"}
    remote=False
    @staticmethod
    def valid(path):return os.path.isabs(path)
    def __init__(self,path,project,avoid=None):
        self.path=path;self.project=project;self.avoid=avoid;self.id=None
    def open(self):
        dest,self.id=_store(self.path,self.project)
        if self.avoid is not None:_outside(self.avoid,dest)
        self.path=dest;return self
    def lock(self):return _lock(self.path)
    def describe(self):return {"type":self.type,"path":str(self.path)}
    def has(self,sha,size):return _object(self.path,sha).is_file()
    def verify(self,sha,size):return stream_hash(_object(self.path,sha))=={"size":size,"sha256":sha}
    def pending(self,sha,size):return _pending(self.path/"partial",sha,size)
    def room(self,need):_room(self.path,need)
    def begin(self):
        if self.id is None:
            ident=uuid.uuid4().hex;_write(self.path,self.path/"store.json",{"schema_version":1,"kind":"reverseforge-store","store_id":ident,"project_id":self.project});self.id=ident
        return self.id
    def put(self,source,sha,size,budget):return _copy(self.path,source,_object(self.path,sha),self.path/"partial",size,sha,budget)
    def get(self,sha,size,base,final,partial,budget):return _copy(base,_object(self.path,sha),final,partial,size,sha,budget)
    def receipt(self,name,doc):
        if not re.fullmatch(r"[0-9a-f]{16,64}",name):raise ValueError("Invalid receipt name")
        _write(self.path,self.path/"receipts"/(name+".json"),doc)
    def manifest(self,doc):_write(self.path,self.path/"manifest.json",doc)
    def _backups(self):
        b=self.path/"backups";return sorted((p for p in b.iterdir() if re.fullmatch(r"[0-9]{6}\.json",p.name)),reverse=True) if b.is_dir() else []
    def snapshot(self,doc):old=self._backups();_write(self.path,self.path/"backups"/f"{int(old[0].stem)+1 if old else 1:06d}.json",doc)
    def forget(self,ident):
        """Remove the record of one version. Contents stay until take()."""
        for p in self._backups():
            with contextlib.suppress(OSError,ValueError):
                if load_object(p,MIB).get("id")==ident:p.unlink();return True
        return False
    def take(self,sha):
        """Remove one content that nothing needs. Only backup.drop asks for this, and it looks at every version first."""
        p=_object(self.path,sha)
        if is_link(p) or not p.is_file():return False
        p.unlink();return True
    def snapshots(self,n):
        def read(p):
            try:return load_object(p,MIB)
            except (OSError,ValueError):return {}
        rows=self._backups();return [read(p) for p in rows[:n]],len(rows)>n

def provider(kind):
    if kind=="folder":return FolderStore
    if kind=="drive":
        from .drive import DriveStore
        return DriveStore
    raise ValueError("No storage provider of this type")

def place(text):
    """What the user writes as a store: a folder, or gdrive: for the connected Google Drive folder."""
    if str(text)=="gdrive:":
        from .drive import connected
        return {"type":"drive","path":connected()}
    if re.match(r"[A-Za-z][A-Za-z0-9+.-]+:(//|/?$)",str(text)):raise ValueError("There is no adapter for this remote storage, and its price is unknown here. Use a folder, or gdrive:")
    return {"type":"folder","path":str(text)}

def open_store(place,project,avoid=None):
    """A checked store for a described place. avoid is the project folder, which must lie outside the store."""
    return provider(place.get("type"))(place["path"],project,avoid).open()
