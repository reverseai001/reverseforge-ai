"""What ended, in all projects: one row for each task, answer or operation that is over. It stays after a restart, and only on this computer.

    HOME/notices.json    the newest first, at most MOST rows; and for each project until when its jobs were already told

A row says what ended, how and when, and names the project and the thing itself, so that the window can open it. It is a note and
nothing more: to read, remove or clear rows changes no result, no job and nothing that works. The same thing again and again is one row with a count.
A failure to write it never disturbs the work."""
import contextlib
import threading
import time
import uuid
from pathlib import Path
from . import diagnostics,projects,stores
from .evidence import load_object

MOST=400;SAME=24*3600;LEVELS=("ok","info","warning","error");FIELDS=("id","kind","level","project","ref","what","title","text","since","at","count","read")
KINDS=("own","job","team","chat","work","index","textures","drive","backup","download","capture","login","setup","update")

def _short(v,n):return None if v is None else diagnostics.clean(" ".join(str(v).split()))[:n]
def _row(x):return isinstance(x,dict) and set(x)==set(FIELDS) and x["kind"] in KINDS and x["level"] in LEVELS and isinstance(x["id"],str) and all(type(x[k]) is int for k in ("at","count")) and type(x["read"]) is bool and all(x[k] is None or isinstance(x[k],str) for k in ("project","ref","what","title","text"))

def _named(files):
    names=[f.rsplit("/",1)[-1] for f in files];return None if not names else names[0]+(f" +{len(names)-1}" if len(names)>1 else "")

class Notices:
    def __init__(self,path=None):self.path=Path(path or diagnostics.home()/"notices.json");self.lock=threading.RLock();self.kept=None;self.stamp=None
    def _read(self):
        """A file that cannot be read is no reason to stop: the list begins again, and the old file stays beside it."""
        try:s=self.path.stat();stamp=(s.st_mtime_ns,s.st_size)
        except OSError:return {"schema_version":1,"rows":[],"jobs":{}}
        if self.stamp!=stamp:
            try:
                d=load_object(self.path,4*1024*1024)
                if d.get("schema_version")!=1 or not isinstance(d.get("rows"),list) or not isinstance(d.get("jobs"),dict):raise ValueError("Unknown list of notices")
                d={"schema_version":1,"rows":[x for x in d["rows"] if _row(x)][:MOST],"jobs":{k:v for k,v in d["jobs"].items() if isinstance(v,(int,float)) and not isinstance(v,bool)}}
            except (ValueError,RecursionError):
                with contextlib.suppress(OSError):self.path.replace(self.path.with_name("notices-damaged.json"))
                return {"schema_version":1,"rows":[],"jobs":{}}
            self.kept,self.stamp=d,stamp
        return self.kept
    def _change(self,f):
        """f changes the list in its place. Two windows can be open, so the list is read again under the lock."""
        self.path.parent.mkdir(parents=True,exist_ok=True);base=self.path.parent.resolve()
        with self.lock,projects._lock(base):
            d=self._read();d={**d,"rows":[dict(x) for x in d["rows"]],"jobs":dict(d["jobs"])};r=f(d);d["rows"]=d["rows"][:MOST];stores._write(base,base/self.path.name,d);self.stamp=None;return r
    @staticmethod
    def _put(d,kind,level,at=None,since=None,project=None,ref=None,what=None,title=None,text=None,read=False):
        at=int(at or time.time());new={"id":"N-"+uuid.uuid4().hex[:16],"kind":kind,"level":level,"project":project,"ref":ref,"what":_short(what,80),"title":_short(title,200),"text":_short(text,300),"since":int(since) if since else None,"at":at,"count":1,"read":read}
        # The same trouble, or the same button, again: one row that counts. Two results are never one row.
        alike=lambda x:all(x[k]==new[k] for k in ("kind","level","project","what","title","text")) and (x["ref"]==ref or level in ("warning","error")) and at-x["at"]<SAME
        old=next((x for x in d["rows"] if alike(x)),None) if kind=="own" or level in ("warning","error") else None
        if old:d["rows"].remove(old);new["count"]=old["count"]+1
        d["rows"].insert(0,new);d["rows"].sort(key=lambda x:-x["at"]);return new["id"]
    def add(self,kind,level,**facts):
        if kind not in KINDS or level not in LEVELS:raise ValueError("Unknown kind of notice")
        try:return self._change(lambda d:self._put(d,kind,level,**facts))
        except (OSError,ValueError) as e:diagnostics.log("WARNING","notice.lost",str(e),part="engine");return None
    def jobs(self,project,queue,partial):
        """partial(job): None, or what a finished result does not hold. The jobs of a project that ended since the last look, also while no window was open. What was there before the first look is not told."""
        with self.lock:mark=self._read()["jobs"].get(project)
        rows=queue.ended(mark) if mark is not None else []
        if mark is not None and not rows:return
        def f(d):
            last=d["jobs"].get(project)
            for r in rows:
                if last is not None and r["ended"]<=last:continue  # told by another window
                less=partial(r) if r["state"]=="done" else None;self._put(d,"job",{"done":"warning" if less else "ok","cancelled":"info"}.get(r["state"],"error"),at=r["ended"],since=r["began"],project=project,ref=r["job_id"],what=r["type"],title=_named(r["files"]),text=less or r["error"])
            d["jobs"][project]=max([last or 0,*(r["ended"] for r in rows)]) or time.time()
        try:self._change(f)
        except (OSError,ValueError) as e:diagnostics.log("WARNING","notice.lost",str(e),part="engine")
    def count(self):
        """For the button that is always there: what was not read yet, and the worst of it."""
        with self.lock:v=self._read()["rows"]
        new=[x for x in v if not x["read"]];return {"unread":len(new),"level":next((k for k in ("error","warning") if any(x["level"]==k for x in new)),None),"newest":v[0]["id"] if v else None,"total":len(v)}
    def list(self):
        with self.lock:return {"rows":[dict(x) for x in self._read()["rows"]],"most":MOST}
    def _some(self,ids):
        if ids is not None and (not isinstance(ids,list) or not 1<=len(ids)<=MOST or any(not isinstance(x,str) for x in ids)):raise ValueError("Name the notices")
        return (lambda x:True) if ids is None else set(ids).__contains__
    def read(self,ids=None,read=True):
        """ids: None for all of them."""
        want=self._some(ids)
        def f(d):
            n=0
            for x in d["rows"]:
                if want(x["id"]) and x["read"] is not read:x["read"]=read;n+=1
            return {"status":"changed","notices":n}
        return self._change(f)
    def remove(self,ids=None,before=None):
        """Take rows off the list. before: only those that were there when the person looked; one that comes meanwhile stays."""
        want=self._some(ids)
        def f(d):
            old=len(d["rows"]);d["rows"]=[x for x in d["rows"] if not want(x["id"]) or before is not None and x["at"]>before];return {"status":"removed","notices":old-len(d["rows"])}
        return self._change(f)
