"""Projects that the person does not want any more. Three different things, never one hidden in the other:

- off the list: the folder stays as it is (studio.Register.forget);
- to the trash: the folder gets another name beside its old place, on the same disk, and comes back whole;
- for good: only what is in the trash, after the person typed the title.

A folder is never copied for this, so nothing can be half in the trash. A game that is linked, a backup and the copies in Google
Drive are other places: they are named in the list and never touched. A link inside the folder goes, what it points to stays.
"""
import contextlib
import os
import re
import shutil
import stat
import sys
import threading
import time
import uuid
from pathlib import Path
from . import backup,games,policy,projects,stores
from .artifacts import _inside,_load
from .evidence import is_link,load_object
from .largefiles import MIB

FOLDER=".reverseforge-lixeira";MOST=500;LOOK=20  # seconds to count a folder
KEYS={"id","project","title","from","place","at","files","bytes","state"}
def _within(p,root):
    p,root=(os.path.normcase(os.path.realpath(x)) for x in (p,root))
    try:return os.path.commonpath([p,root])==root
    except ValueError:return False  # another drive
def measure(root,seconds=LOOK):
    """What is in the folder, by the names at its top. Links are counted as links."""
    end=time.monotonic()+seconds;top={};links=0;files=0;whole=True;todo=[(str(root),None)]
    while todo:
        if time.monotonic()>end:whole=False;break
        folder,name=todo.pop()
        try:rows=list(os.scandir(folder))
        except OSError:whole=False;continue
        for e in rows:
            n=name or e.name;t=top.setdefault(n,[0,0])
            if is_link(e.path):links+=1;continue
            try:
                if e.is_dir(follow_symlinks=False):todo.append((e.path,n))
                else:t[0]+=1;t[1]+=e.stat(follow_symlinks=False).st_size;files+=1
            except OSError:whole=False
    return {"files":files,"bytes":sum(b for _,b in top.values()),"links":links,"whole":whole,"top":[{"name":n,"files":f,"bytes":b} for n,(f,b) in sorted(top.items(),key=lambda x:-x[1][1])[:12]]}
def _erase(folder):
    """Everything below a folder, without following a link. True if nothing is left."""
    def again(f,path,_):
        with contextlib.suppress(OSError):os.chmod(path,stat.S_IWRITE|stat.S_IREAD|(stat.S_IEXEC if os.path.isdir(path) else 0));f(path)  # read-only, as Git makes its files
    shutil.rmtree(folder,**{"onexc" if sys.version_info>=(3,12) else "onerror":again});return not os.path.lexists(folder)

class Trash:
    def __init__(self,register,active):
        """active(ident, root): what works in this project now, as a list of {what, title}."""
        self.register=register;self.active=active;self.lock=threading.RLock()
    @property
    def path(self):return self.register.path.parent/"trash.json"
    def rows(self):
        if not self.path.exists():return []
        d=load_object(self.path,MIB)
        if not isinstance(d.get("items"),list) or len(d["items"])>MOST or any(not isinstance(x,dict) or set(x)!=KEYS or not re.fullmatch("[0-9a-f]{12}",str(x["id"])) or not all(isinstance(x[k],str) for k in ("project","title","from","place","state")) for x in d["items"]):raise ValueError(f"Invalid list of the trash: {self.path}")
        return d["items"]
    def _keep(self,change):
        self.path.parent.mkdir(parents=True,exist_ok=True);base=self.path.parent.resolve()
        with projects._lock(base):stores._write(base,base/self.path.name,{"schema_version":1,"items":change(self.rows())})
    def _row(self,ident):
        r=next((x for x in self.rows() if x["id"]==ident),None)
        if r is None:raise ValueError("This is not in the trash any more")
        return r
    def _folder(self,r):
        """The folder of an entry, only if it is really one that this file put there."""
        p=Path(r["place"])
        if p.parent.name!=FOLDER or is_link(p.parent) or is_link(p) or not p.name.endswith("-"+r["id"]):raise ValueError("The folder in the trash is not what was put there")
        if not p.is_dir():raise ValueError("The folder is not in the trash any more")
        if r["state"]!="erasing" and projects.status(p)["project_id"]!=r["project"]:raise ValueError("The folder in the trash is not what was put there")
        return p
    # -- what would go
    def plan(self,ident):
        root=self.register.root(ident);p=projects.status(root);blocks=list(self.active(ident,root));linked=[]
        for x in self.register.rows():
            if x["id"]!=ident and _within(x["root"],root):blocks.append({"what":"project","title":Path(x["root"]).name})
        for g in games._all(root)[0]:
            linked.append({"title":g["title"],"folder":g["folder"]})
            if _within(g["folder"],root):blocks.append({"what":"game","title":g["title"]})
        for x in (self.register.path.parent,Path(__file__).parent,Path.home()):
            if _within(x,root):blocks.append({"what":"program","title":str(x)})
        if root.parent==root:blocks.append({"what":"program","title":str(root)})
        items=_load(root)["items"];b=backup.last(root) or {};m=measure(root)
        return {"project":ident,"title":p["title"],"folder":str(root),**m,"blocks":blocks,"games":linked,"git":(root/".git").exists(),"copies":{"files":sum(bool(x["stored"]) for x in items),"bytes":sum(x["size"] for x in items if x["stored"])},"backup":{"at":b.get("stored_at"),"place":b.get("place")} if b.get("stored_at") else None,"approve":None if blocks else policy.ticket("trash",ident,str(root))}
    # -- there and back
    def put(self,ident,approve):
        with self.lock:
            p=self.plan(ident)
            if p["blocks"]:raise ValueError("Something still works in this project, or its folder holds something else. Nothing was moved")
            if approve!=p["approve"]:raise ValueError("The list changed since it was shown. Look at the new one")
            root=Path(p["folder"]);key=uuid.uuid4().hex[:12];bin_=root.parent/FOLDER
            if is_link(bin_):raise ValueError("The folder of the trash is a link")
            to=bin_/f"{root.name[:60]}-{key}";row={"id":key,"project":ident,"title":p["title"],"from":str(root),"place":str(to),"at":int(time.time()),"files":p["files"],"bytes":p["bytes"],"state":"here"}
            if len(self.rows())>=MOST:raise ValueError("There are too many projects in the trash")
            # Written down first: a stop between the two steps leaves an entry without a folder, never a folder that nobody knows.
            self._keep(lambda v:[row,*v]);self.register.forget(ident)
            try:
                if self.active(ident,root):raise ValueError("Something still works in this project, or its folder holds something else. Nothing was moved")
                bin_.mkdir(exist_ok=True);os.rename(root,to)
            except (OSError,ValueError) as e:
                self.register.add(root);self._keep(lambda v:[x for x in v if x["id"]!=key])
                with contextlib.suppress(OSError):bin_.rmdir()
                if isinstance(e,PermissionError):raise ValueError("A file of this project is open in another program. Nothing was moved") from e
                raise
            return {"item":key,"place":str(to)}
    def list(self):
        """Entries whose folder is gone say so. One that never left its place, because the program stopped then, goes off the list."""
        out=[];lost=[]
        for x in self.rows():
            here=Path(x["place"]).is_dir()
            if not here and x["state"]=="here":
                try:never=projects.status(Path(x["from"]))["project_id"]==x["project"]
                except (OSError,ValueError,KeyError):never=False
                if never:lost.append(x)
                if never and not any(r["id"]==x["project"] for r in self.register.rows()):self.register.add(x["from"])
                if never:continue
            out.append({**x,"here":here,"taken":os.path.lexists(x["from"])})
        if lost:self._keep(lambda v:[x for x in v if x["id"] not in {y["id"] for y in lost}])
        return {"items":out,"bytes":sum(x["bytes"] for x in out if x["here"])}
    def restore(self,item,folder=None):
        """Back to where it was, or into another folder that does not exist yet."""
        with self.lock:
            r=self._row(item);p=self._folder(r);to=Path(folder) if folder else Path(r["from"])
            if r["state"]=="erasing":raise ValueError("Part of this project is already deleted, so it cannot come back")
            if any(x["id"]==r["project"] for x in self.register.rows()):raise ValueError("This project is open from another folder. Take that one off the list first")
            if os.path.lexists(to):raise ValueError("There is already something at the old place. Choose another folder")
            if _within(to,p):raise ValueError("Choose a folder outside the trash")
            to.parent.mkdir(parents=True,exist_ok=True)
            try:os.rename(p,to)
            except PermissionError as e:raise ValueError("A file of this project is open in another program. Nothing was moved") from e
            except OSError as e:raise ValueError("The project can only come back to the same disk. Choose a folder there") from e
            self.register.add(to);self._keep(lambda v:[x for x in v if x["id"]!=item])
            with contextlib.suppress(OSError):p.parent.rmdir()
            return {"project":r["project"],"folder":str(to),"same":str(to)==r["from"]}
    def erase(self,item,title):
        """For good. title: typed by the person."""
        with self.lock:
            r=self._row(item)
            if title.strip()!=r["title"].strip():raise ValueError("The title is not the one of this project")
            if not os.path.lexists(r["place"]):self._keep(lambda v:[x for x in v if x["id"]!=item]);return {"status":"deleted","left":False}
            p=self._folder(r);self._keep(lambda v:[{**x,"state":"erasing"} if x["id"]==item else x for x in v]);done=_erase(p)
            if done:
                self._keep(lambda v:[x for x in v if x["id"]!=item])
                with contextlib.suppress(OSError):p.parent.rmdir()
            return {"status":"deleted" if done else "partly","left":not done}
