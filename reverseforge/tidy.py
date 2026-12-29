"""Put away or delete what is over: works of the workshop (searches, analyses, plans), tasks of teams, and jobs of the queue.

Only a person starts this, after a list that says what goes, what stays, and why. Three things are apart from each other: the
record of a task with its checkpoints, the conversations that belong to it, and the files that the agents wrote in their own
folders. The last two go only if the person says so. Files that entered the project, results, notes and packages are never part
of it. What still works is not touched: it has to be stopped first.

A deletion first gives the main file another name. From then on nothing sees the task any more, also if the rest could not be
removed because a program had a file open; that rest goes with the next deletion.
"""
import contextlib
import os
import re
import shutil
import uuid
from . import filecare,jobs,policy,projects,teams,workshop
from .artifacts import _inside,_load
from .chats import FOLDER,GONE
from .evidence import is_link
from .largefiles import MIB
from .worker import _measure

DONE=("done","failed","cancelled","removed")
def _size(p):return sum(x.lstat().st_size for x in p.rglob("*") if is_link(x) or not x.is_dir()) if p.is_dir() and not is_link(p) else 0
def _wipe(p):
    try:shutil.rmtree(p);return True
    except FileNotFoundError:return True
    except OSError:return False

class Tidy:
    def __init__(self,chats,teams_,works):self.chats=chats;self.teams=teams_;self.works=works
    def _of(self,root,ident):
        """(who keeps it, its folder, its main file, its state as it is now)"""
        o,base,name=(self.teams,FOLDER,"team.json") if ident[0]=="T" else (self.works,workshop.FOLDER,"work.json")
        d=o._now(root,o._load(root,ident));return o,_inside(root,f"{base}/{ident}")[1],name,d
    def _busy(self,root,ident,d):
        k=(str(root),ident);return d["state"] in ("running","working") or k in self.teams.active or k in self.works.active or k in self.works.carried
    def _needed(self,root,idents):
        """{task or conversation: title of what still needs it}, from everything that is not in the list."""
        out={}
        for w in self.works._all(root)[0]:
            if w["id"] in idents:continue
            if w.get("chat"):out[w["chat"]]=w["name"]
            if w["state"]!="closed":out|={r["team"]:w["name"] for r in w["runs"] if r["kind"]=="team"}
        for t in self.teams.list(root)["teams"]:
            if t["id"] not in idents:out|=dict.fromkeys(self.teams.chats_of(root,t["id"]),t["title"])
        return out

    # -- put away: nothing is removed, the lists only leave it out
    def archive(self,root,idents,archived):
        n=0;kept=[]
        for i in dict.fromkeys(idents):
            o,_,_,d=self._of(root,i)
            if self._busy(root,i,d):kept.append({"id":i,"title":d.get("title") or d.get("name"),"why":"running"});continue
            fd=o._reserve(root,i)
            try:
                d=o._load(root,i)
                if bool(d.get("archived"))!=archived:d["archived"]=archived;at=d["updated"];o._save(root,d);n+=1
            finally:os.close(fd)
        return {"changed":n,"kept":kept}

    # -- delete
    def plan(self,root,idents,chats=False,written=False):
        """chats: also the conversations of these tasks. written: also what the agents wrote in their folders and never entered the project."""
        if written and not chats:raise ValueError("The files of the agents go only together with their conversations")
        idents=sorted(set(idents));needed=self._needed(root,idents);named=filecare._ledger(root);known=[r["path"] for r in _load(root)["items"]];rows=[];kept=[];talks={}
        for i in idents:
            _,folder,_,d=self._of(root,i);team=i[0]=="T";base={"id":i,"kind":"team" if team else "work","title":d["title"] if team else d["name"],"state":d["state"]};rel=folder.relative_to(root).as_posix()+"/"
            why="running" if self._busy(root,i,d) else "work" if i in needed else "task" if any(p.startswith(rel) for p in named) else None
            if why:kept.append({**base,"why":why,"of":needed.get(i)});continue
            mine=self.teams.chats_of(root,i) if team else [d["chat"]] if d.get("chat") else []
            for c in mine:talks.setdefault(c,i)
            rows.append({**base,"bytes":_size(folder),"chats":len(mine),"checkpoints":sum(1 for p in (folder/"checkpoints").glob("K-*.json")) if team else 0,"found":len(d["research"]["found"]) if not team and d["research"] else 0,"open":d["state"] not in ("accepted","closed"),"accepted":sum(1 for x in d["result"]) if team and d["state"]=="accepted" else 0})
        there=[c for c in talks if _inside(root,f"{FOLDER}/{c}/thread.json")[1].is_file()];rest={"count":len(there),"goes":[],"kept":[],"bytes":0,"written":0,"written_bytes":0}
        if there:
            p=self.chats.remove_plan(root,there,set(needed));rest["kept"]=p["kept"]
            for r in p["remove"]:
                w=_inside(root,f"runs/agents/{r['id']}")[1];n=r["written"];rest["written"]+=n
                if n:rest["written_bytes"]+=max(0,_size(w)-_size(w/"attachments"))
                if chats:rest["goes"].append(r["id"]);rest["bytes"]+=r["bytes"]
            rest["fixed"]=[c for c in rest["goes"] if any(x.startswith(f"runs/agents/{c}/") for x in [*known,*named])]  # a file of it is registered in the project
        size=sum(r["bytes"] for r in rows)+rest["bytes"]+(rest["written_bytes"] if written else 0)
        return {"remove":rows,"kept":kept,"chats":rest,"bytes":size,"approve":policy.ticket("remove-tasks",projects.status(root)["project_id"],[[r["id"],r["state"],r["bytes"]] for r in rows],sorted(rest["goes"]),bool(written)) if rows else None}
    def remove(self,root,idents,approve,chats=False,written=False,*,tasks=(),authorized):
        """Exactly the list of the plan. tasks: which conversation belongs to what, so that the counted tokens keep their name."""
        if not authorized:raise ValueError("Explicit authorization required")
        plan=self.plan(root,idents,chats,written);done=[];kept=list(plan["kept"]);left=0
        if plan["approve"] is None or approve!=plan["approve"]:raise ValueError("The list changed since it was shown. Look at the new one")
        with contextlib.suppress(OSError,ValueError):self.chats.tokens(root,tasks)
        for r in plan["remove"]:
            o,folder,name,_=self._of(root,r["id"])
            try:fd=o._reserve(root,r["id"])
            except ValueError:kept.append({**r,"why":"running"});continue
            try:os.replace(folder/name,folder/GONE)
            except PermissionError:kept.append({**r,"why":"open"});continue
            finally:os.close(fd)
            done.append(r["id"])
        gone=[];mine=[c for c in plan["chats"]["goes"]]
        if mine and done:
            held=set(self._needed(root,done));p=self.chats.remove_plan(root,mine,held)
            if p["approve"]:
                a=self.chats.remove(root,mine,p["approve"],held,tasks={c:i for i,_,_,v in tasks for c in v},authorized=True);gone=a["removed"];left+=len(a["unfinished"])
            if written:
                for c in gone:
                    w=_inside(root,f"runs/agents/{c}")[1]
                    if c not in plan["chats"]["fixed"] and w.is_dir() and not is_link(w):left+=not _wipe(w)
        self.sweep(root);left+=sum((self._of_gone(root,i)).exists() for i in done)
        return {"removed":done,"chats":gone,"kept":kept,"left":left}
    @staticmethod
    def _of_gone(root,i):return _inside(root,f"{FOLDER if i[0]=='T' else workshop.FOLDER}/{i}")[1]
    @staticmethod
    def sweep(root):
        """Also what an earlier deletion could not finish."""
        for base,ident in ((FOLDER,teams.IDENT),(workshop.FOLDER,workshop.IDENT)):
            b=_inside(root,base)[1]
            for p in b.iterdir() if b.is_dir() else []:
                if ident.fullmatch(p.name) and not is_link(p) and (p/GONE).is_file():
                    for x in p.iterdir():
                        if x.name!=GONE:
                            with contextlib.suppress(OSError):shutil.rmtree(x) if x.is_dir() and not is_link(x) else x.unlink()
                    with contextlib.suppress(OSError):
                        if [x.name for x in p.iterdir()]==[GONE]:_wipe(p)

    # -- jobs
    def jobs_plan(self,root,ids,results=False):
        """Jobs that ended can leave the queue. A result stays in the project unless results is given; then the usual rules for results decide."""
        rows=[];kept=[];uses={}
        for w in self.works._all(root)[0]:
            for r in w["runs"]:
                if r["kind"]=="job":uses.setdefault(r["job"],w["name"])
        have={r["job_id"]:r for r in jobs.Queue(root).list()}
        for i in dict.fromkeys(ids):
            r=have.get(i)
            if r is None:raise ValueError("Unknown job")
            base={"id":i,"type":r["type"],"state":r["state"],"of":uses.get(i)}
            if r["state"] not in DONE:kept.append({**base,"why":"running" if r["state"]!="queued" else "queued"});continue
            f=jobs.folder(root,i);rows.append({**base,"bytes":_size(f)})
        made=[r["id"] for r in rows if r["state"]=="done"];there=[i for i in made if (_inside(root,f"runs/jobs/{i}/job.json")[1]).is_file()];size=0
        for i in there:
            with contextlib.suppress(OSError,ValueError):size+=_measure(_inside(root,f"runs/jobs/{i}")[1])[1]
        files=filecare.plan(root,results=there) if results and there else None
        return {"clear":rows,"kept":kept,"results":{"count":len(there),"bytes":size,"remove":files["remove"] if files else [],"kept":files["kept"] if files else []},"bytes":sum(r["bytes"] for r in rows)+(files["bytes"] if files else 0),"approve":policy.ticket("clear-jobs",projects.status(root)["project_id"],[[r["id"],r["state"]] for r in rows],files and files["approve"]) if rows else None}
    def jobs_clear(self,root,ids,approve,results=False,*,authorized):
        if not authorized:raise ValueError("Explicit authorization required")
        plan=self.jobs_plan(root,ids,results)
        if plan["approve"] is None or plan["approve"]!=approve:raise ValueError("The list changed since it was shown. Look at the new one")
        gone=[];kept=list(plan["kept"]);stays=list(plan["results"]["kept"])
        if plan["results"]["remove"]:
            there=[r["id"] for r in plan["results"]["remove"]];p=filecare.plan(root,results=there)
            if p["approve"]:a=filecare.remove(root,results=there,approve=p["approve"],authorized=True);gone=[x["id"] for x in a["removed"]];stays+=a["kept"]
        done,busy=jobs.Queue(root).put_away([r["id"] for r in plan["clear"]]);kept+=[{"id":i,"why":"running"} for i in busy]
        for i in done["forgotten"]:
            f=jobs.folder(root,i)
            if f.is_dir() and not is_link(f):
                with contextlib.suppress(OSError):to=f.with_name(".removed-"+uuid.uuid4().hex);os.rename(f,to);_wipe(to)
        b=_inside(root,"private/jobs")[1]
        for p in b.glob(".removed-*") if b.is_dir() else ():
            if re.fullmatch(r"\.removed-[0-9a-f]{32}",p.name) and not is_link(p):_wipe(p)
        return {"cleared":done["forgotten"]+done["hidden"],"results":gone,"kept":kept,"stays":stays}
