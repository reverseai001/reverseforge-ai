"""What works now and what waits for the person, in all projects. The window asks for it every few seconds and shows it on every page.

Only facts: a state, since when, what was counted, and how long nothing was heard. No percentage where the total is not known.
Jobs are not here, the window has them from the queue already."""
import time
from .artifacts import _inside
from .chats import FOLDER
from .evidence import is_link
from .needs import GENERAL
from .teams import IDENT

class Activity:
    def __init__(self,service):self.s=service;self.seen={}
    def _waiting(self,root):
        """Tasks of teams that a person has to answer, from their files. A file is read again only after it changed."""
        base=_inside(root,FOLDER)[1];out=[]
        for p in base.iterdir() if base.is_dir() else []:
            if not IDENT.fullmatch(p.name) or is_link(p) or (str(root),p.name) in self.s.teams.active:continue
            f=p/"team.json"
            try:
                stamp=f.stat();key=(stamp.st_mtime_ns,stamp.st_size);old=self.seen.get(str(f))
                if not old or old[0]!=key:d=self.s.teams._load(root,p.name);old=self.seen[str(f)]=(key,{k:d[k] for k in ("id","title","state","reason","updated","next","round","archived")}|{"command":(d["proof"] or {}).get("command") if d["reason"]=="permission" else None})
            except (OSError,ValueError,KeyError,TypeError):continue
            if old[1]["archived"]:continue
            if old[1]["state"] in ("plan_ready","ready") or old[1]["state"]=="paused" and old[1]["reason"] not in ("paused","stopped","decided","agreed","restored"):out.append(old[1])
        return out
    def _answer(self,run):
        """An answer that is being written: does it wait for the person, or for the service, and when was it heard last?"""
        now=time.monotonic();return {"asks":len(run.asks),"tools":getattr(run,"tools",0),"quiet":round(now-run.heard),"retry":bool(run.retry),"waited":round(run.waited+(now-run.waiting if run.waiting else 0))}
    def now(self):
        s=self.s;out=[]
        def add(kind,state,since,**more):out.append({"kind":kind,"state":state,"since":int(since),**more})
        chats=dict(s.chats.runs)
        for row in [*s.projects.rows(),*([{"id":GENERAL}] if s.projects.general(make=False) else [])]:
            try:root=s.projects.root(row["id"]);here=str(root);on={"project":row["id"]}
            except (OSError,ValueError,KeyError):continue
            mine=set()
            for (r,ident),run in list(s.teams.active.items()):
                if r!=here:continue
                try:d=s.teams._load(root,ident)
                except (OSError,ValueError,KeyError,TypeError):continue
                chat=run["chat"];turn=chats.get((r,chat)) if chat else None;mine.add(chat);more=self._answer(turn) if turn else {}
                add("team","waits" if more.get("asks") else "working",turn.began if turn else run["since"],id=ident,title=d["title"],what="tests" if run.get("testing") else "compile" if run.get("compiling") else d["next"],round=d["round"],step=d["step"],provider=turn.provider if turn else None,chat=chat,reason="asks" if more.get("asks") else None,**more,**on)
            for d in self._waiting(root):add("team","waits",d["updated"],id=d["id"],title=d["title"],what=d["next"],reason=d["reason"] or d["state"],round=d["round"],command=d["command"],**on)
            for (r,ident),run in chats.items():
                if r!=here or ident in mine:continue
                work=next((w for (x,w),v in list(s.workshop.active.items()) if x==here and v.get("chat")==ident),None);more=self._answer(run)
                if work and not more["asks"]:continue  # told by the work itself
                try:title=s.chats._load(root,ident)["title"]
                except (OSError,ValueError,KeyError):title=None
                add("chat","waits" if more["asks"] else "working",run.began,id=ident,title=title,provider=run.provider,reason="asks" if more["asks"] else None,**more,**on)
            for (r,ident),v in [*s.workshop.active.items(),*s.workshop.carried.items()]:
                if r!=here:continue
                try:d=s.workshop._load(root,ident)
                except (OSError,ValueError,KeyError):continue
                step=d["steps"][-1] if d["steps"] and d["state"]=="working" else None;carry=d.get("carry") or {};add("work","working",step["at"] if step else carry.get("at") or d["updated"],id=ident,title=d["name"],what=step["name"] if step else "carry",jobs=carry.get("waits"),**on)
            for (r,ident),v in list(s.games.active.items()):
                if r==here:add("index","working",v["since"],id=ident,what=v["state"].get("phase"),done=v["state"].get("done"),total=v["state"].get("total"),**on)
            for (r,ident),v in list(s.sets.active.items()):
                if r==here:add("textures","working",v["since"],id=ident,what=v["state"].get("phase"),done=v["state"].get("done"),total=v["state"].get("total"),**on)
        for kind,x in (("drive",s.moves.state()),("download",s.downloads.state())):
            if x["state"] in ("running","stopping"):add(kind,"working" if x["state"]=="running" else "stopping",x["started"],what=x["what"],project=x.get("project"),done=x.get("bytes_done"),total=x.get("bytes_total"),unit="bytes",title=x.get("name"))
        x=s.backups.state()
        if x["state"] in ("running","stopping"):add("backup","working" if x["state"]=="running" else "stopping",x["started"],what=x["what"],project=x.get("project"),done=x.get("bytes_done"),total=x.get("bytes_total"),unit="bytes",by=x.get("by"))
        x=s.captures.state()
        if x["state"] in ("running","stopping"):add("capture","working" if x["state"]=="running" else "stopping",x["started"],what=x["step"],project=x["project"],title=x["name"],done=x["seconds_done"],total=x["seconds_total"],unit="seconds")
        for ident,x in list(s.logins.items()):
            if x.state=="waiting":add("login","waits",x.since,id=ident,provider=x.profile["provider"],reason="login")
        if s.setup_since():add("setup","working",s.setup_since())
        return {"at":int(time.time()),"rows":sorted(out,key=lambda r:(r["state"]!="waits",-r["since"]))}
