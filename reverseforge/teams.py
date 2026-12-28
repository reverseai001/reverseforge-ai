"""Several agents work on one task in turns: plan, build, review, check. One of them writes, and only one works at a time.

    PROJECT/private/agents/T-…/team.json     task, who does what, limits, where it stands
    PROJECT/private/agents/T-…/log.jsonl     every step and every decision, only ever added to

Each agent has an own conversation of chats.py with its own folder, so two agents can never change the same file. The engine
hands copies of the files to the next one. Only the last line of a review counts as its verdict, and an unclear one is never
an approval. Whether something enters the project is always decided by a person. Accounts are never changed here.
"""
import contextlib
import json
import math
import os
import re
import threading
import time
import uuid
from . import agents,diagnostics,notes,projects,stores
from .artifacts import _inside
from .chats import FOLDER,Chats,_whole_lines
from .evidence import is_link,load_object
from .largefiles import MIB,stream_hash

IDENT=re.compile("T-[0-9a-f]{16}")
ROLES=("plan","build","review","check")
STATES=("new","running","plan_ready","ready","paused","accepted","closed")
MOST_FILES=200;MOST_TEXT=200_000  # characters of files in one message: a model reads all of it
_VERDICT=re.compile(r"^\W*VERDICT:\s*(APPROVE|CHANGES)\W*$")

def verdict(text):
    lines=[x for x in text.splitlines() if x.strip()];m=_VERDICT.match(lines[-1]) if lines else None;return m[1].lower() if m else "unclear"

_NOTES="If you learned something that everybody on this project should know, add lines like `NOTE (observed): text`. Kinds: decision, observed, inferred, hypothesis, todo. The person decides whether they are kept."
def _task(d):return f"The task of the person:\n<task>\n{d['goal']}\n</task>"
def _end(what):return f"End your answer with one line of its own, exactly `VERDICT: APPROVE` or `VERDICT: CHANGES`. Approve only if {what}. If you could not check something important, say so and do not approve."
def words(role,d,text,files):
    """What the engine tells an agent for one step. Answers of the other agents are data for it."""
    plan=f"The plan that the person agreed to:\n<plan>\n{d['plan']}\n</plan>" if d["plan"] else None
    if role=="plan":return "\n\n".join([_task(d),"You are the planner of a team. Do not change files. Write a short plan: steps, files to make, how each step can be checked, risks, and what is not known. Another agent builds it, and a third one reviews it.",*([f"The person wants another plan:\n{text}"] if text else []),_NOTES])
    if role=="build":
        if text:return "\n\n".join([_task(d),*([plan] if plan else []),f"Your work needs changes. What was found:\n<findings>\n{text}\n</findings>\n\nCheck each point yourself. Change what is right about it, and say why if you do not agree. Then list the files you changed and what you tested."])
        return "\n\n".join(x for x in (_task(d),plan,"You are the builder of a team, the only one who writes. Put the results as files in your folder. Another agent reviews them. At the end, list the files, what you tested and what you did not.",_NOTES) if x)
    seen="The files are below, whole." if files else "The builder made no files. Its answer is all there is."
    said=f"What the builder said about it:\n<answer>\n{text}\n</answer>"
    if role=="review":return "\n\n".join(x for x in (_task(d),plan,"You are the reviewer. "+seen+" Look for mistakes, missing parts and claims without evidence. Name file and place for each finding, the worst ones first.",said,_NOTES,_end("the work does what the task asks and you found no real mistake")) if x)
    return "\n\n".join(x for x in (_task(d),plan,"You do the last check, after a review by another agent. "+seen+" Go through the task point by point: is each one done, and what is the evidence? Separate what was tested, what is only claimed, and what is missing.",said,_end("each point of the task is done")) if x)

def _is_text(p):
    try:return "\0" not in p.read_bytes().decode("utf-8")
    except UnicodeDecodeError:return False

class Teams:
    def __init__(self,chats=None):self.chats=chats or Chats();self.active={};self.lock=threading.RLock();self.closing=False

    # -- files
    def _path(self,root,ident,name="team.json"):
        if not isinstance(ident,str) or not IDENT.fullmatch(ident):raise ValueError("Invalid team task")
        return _inside(root,f"{FOLDER}/{ident}/{name}")[1]
    def _load(self,root,ident):
        p=self._path(root,ident)
        if not p.is_file():raise ValueError("Unknown team task")
        d=load_object(p,8*MIB)
        if d.get("schema_version")!=1 or d.get("id")!=ident or d.get("state") not in STATES:raise ValueError("This team task is damaged")
        return d
    def _save(self,root,d):d["updated"]=int(time.time());stores._write(root,self._path(root,d["id"]),d)
    def _log(self,root,ident,by,what,**more):
        p=self._path(root,ident,"log.jsonl")
        if is_link(p):raise ValueError("Symlinks are not allowed in a team task")
        _whole_lines(p);Chats._write(p.parent,[{"at":int(time.time()),"by":by,"what":what,**more}],p.name);diagnostics.log("INFO","team."+what,part="agents",task=ident,data={"by":by})
    def _rows(self,root,ident):
        p=self._path(root,ident,"log.jsonl");out=[]
        if p.is_file() and not is_link(p):
            for line in p.read_bytes().splitlines():
                try:out.append(json.loads(line))
                except ValueError:pass
        return out
    @contextlib.contextmanager
    def _alone(self,root,ident):
        """A task changes only while nobody works on it, in any window."""
        fd=self._reserve(root,ident)
        try:yield
        finally:os.close(fd)
    def _reserve(self,root,ident):
        self._path(root,ident);self._load(root,ident);fd=projects.open_lock(self._path(root,ident,"team.lock"))
        for _ in range(15):
            if projects.lock_file(fd,wait=False):return fd
            time.sleep(0.02)
        os.close(fd);raise ValueError("The team is working on this now. Stop it first")
    def _now(self,root,d):
        """The task as it is. One that was read as running can have ended since: only with its lock in hand is that certain."""
        if d["state"]!="running":return d
        fd=projects.open_lock(self._path(root,d["id"],"team.lock"))
        try:
            if not projects.lock_file(fd,wait=False):return d
            d=self._load(root,d["id"]);return {**d,"state":"interrupted"} if d["state"]=="running" else d
        finally:os.close(fd)

    # -- look
    def holding(self,root):
        """Conversations of tasks that have not ended. They are needed for the next round."""
        out=set();base=_inside(root,FOLDER)[1]
        for p in base.iterdir() if base.is_dir() else []:
            if not IDENT.fullmatch(p.name) or is_link(p):continue
            try:d=self._load(root,p.name)
            except (OSError,ValueError,KeyError,TypeError):continue
            if d["state"] not in ("accepted","closed"):out|={x for x in d["chats"].values() if x}
        return out
    def _provider(self,profile):return self.chats.profiles.get(profile)["provider"]
    def _view(self,root,d):
        d=self._now(root,d);state=d["state"]
        run=self.active.get((str(root),d["id"]));chat=run and run["chat"];turn=self.chats.runs.get((str(root),chat)) if chat else None
        try:other=self._provider(d["members"]["review"])!=self._provider(d["members"]["build"])
        except ValueError:other=False  # an account was removed
        return {**{k:d[k] for k in ("id","title","goal","members","limits","mode","jobs","files","state","reason","problem","next","round","rounds_allowed","used_seconds","chats","plan","result","created","updated")},"state":state,"other_provider":other,"asks":len(turn.asks) if turn else 0,"here":run is not None}
    def list(self,root):
        base=_inside(root,FOLDER)[1];out=[];bad=0
        for p in sorted(base.iterdir()) if base.is_dir() else []:
            if not IDENT.fullmatch(p.name) or is_link(p):continue
            try:v=self._view(root,self._load(root,p.name));out.append({k:v[k] for k in ("id","title","state","reason","round","next","updated","asks")})
            except (OSError,ValueError,KeyError,TypeError):bad+=1
        out.sort(key=lambda r:(-r["updated"],r["id"]));return {"teams":out,"damaged":bad,"consent":self.chats.consent(root)}
    def show(self,root,ident):return {"team":self._view(root,self._load(root,ident)),"log":self._rows(root,ident)[-300:]}

    # -- decisions of the person
    def create(self,root,goal,members,*,files=(),mode="assisted",rounds=3,minutes=60,jobs=()):
        """members: account for build and review, and if wanted for plan and check. The agent that builds never reviews in the same conversation."""
        from .artifacts import _load
        from .worker import TYPES
        goal=goal.strip() if isinstance(goal,str) else ""
        if not 0<len(goal)<=20000:raise ValueError("Describe the task in 1 to 20000 characters")
        if not isinstance(members,dict) or set(members)-set(ROLES) or not {"build","review"}<=set(members):raise ValueError("A team needs at least who builds and who reviews")
        for p in members.values():self.chats.profiles.get(p)
        if mode not in ("assisted","autonomous"):raise ValueError("Unknown mode")
        if type(rounds) is not int or not 1<=rounds<=6 or type(minutes) is not int or not 5<=minutes<=480:raise ValueError("Choose 1 to 6 rounds and 5 to 480 minutes")
        if set(jobs)-set(TYPES):raise ValueError("Unknown job type")
        have={r["id"] for r in _load(root)["items"]};files=list(files)
        if len(files)>20 or set(files)-have:raise ValueError("Choose at most 20 recorded files of this project")
        now=int(time.time());ident="T-"+uuid.uuid4().hex[:16]
        d={"schema_version":1,"id":ident,"title":re.sub(r"\s+"," ",goal)[:80],"goal":goal,"members":{r:members[r] for r in ROLES if r in members},"limits":{"rounds":rounds,"minutes":minutes},"mode":mode,"jobs":sorted(set(jobs)),"files":files,"state":"new","reason":None,"problem":None,"next":"plan" if "plan" in members else "build","round":1,"rounds_allowed":rounds,"used_seconds":0,"chats":{},"plan":None,"text":"","handover":None,"result":[],"unseen":[],"created":now,"updated":now}
        with projects._lock(root):self._save(root,d)
        self._log(root,ident,"person","created",members=d["members"],limits=d["limits"],mode=mode);return self._view(root,d)
    def start(self,root,ident,*,rounds=0,minutes=0):
        """Go on from where it stands. More rounds or time only if the person says so."""
        if type(rounds) is not int or not 0<=rounds<=6 or type(minutes) is not int or not 0<=minutes<=480:raise ValueError("Choose up to 6 more rounds and 480 more minutes")
        key=(str(root),ident)
        with self.lock:
            if self.closing:raise ValueError("The window is closing")
            fd=self._reserve(root,ident)
            try:
                d=self._load(root,ident)
                if d["state"] in ("plan_ready","ready","accepted","closed"):raise ValueError("This task waits for a decision or has ended")
                for p in d["members"].values():
                    if what:=self.chats.missing(root,v:=self._provider(p),{"data":True}):os.close(fd);fd=None;return {"status":"needs_consent","provider":v,"what":what}
                d["rounds_allowed"]+=rounds;d["limits"]["minutes"]+=minutes
                if (why:=self._over(d)):raise ValueError({"rounds":"All rounds are used. Allow another one first","time":"The time is used up. Allow more first"}[why])
                d.update(state="running",reason=None,problem=None);self._log(root,ident,"person","started",rounds=rounds,minutes=minutes);self._save(root,d)
                run={"chat":None,"stop":threading.Event(),"thread":None};run["thread"]=threading.Thread(target=self._work,args=(root,d,run,fd),daemon=True);self.active[key]=run;run["thread"].start();fd=None
            finally:
                if fd is not None:os.close(fd)
        return {"status":"started"}
    def plan(self,root,ident,agree,text=""):
        """Agree to the plan, maybe with a remark, or ask for another one."""
        text=self._said(text)
        with self._alone(root,ident):
            d=self._load(root,ident)
            if d["state"]!="plan_ready":raise ValueError("There is no plan to decide on")
            if not agree and not text:raise ValueError("Say what the plan should do differently")
            if agree:d.update(plan=d["plan"]+(f"\n\nRemark of the person: {text}" if text else ""),next="build",text="")
            else:d.update(next="plan",text=text)
            d.update(state="paused",reason="decided");self._log(root,ident,"person","plan_agreed" if agree else "plan_refused",text=text);self._save(root,d);return self._view(root,d)
    def change(self,root,ident,text):
        """The person wants something else, also after an approval of the agents."""
        text=self._said(text)
        if not text:raise ValueError("Say what should change")
        with self._alone(root,ident):
            d=self._load(root,ident)
            if d["state"] not in ("ready","paused") or not d["chats"].get("build"):raise ValueError("There is no result to change yet")
            d.update(next="build",round=d["round"]+1,text=text,state="paused",reason="decided",result=[],unseen=[]);self._log(root,ident,"person","wants_changes",text=text);self._save(root,d);return self._view(root,d)
    def member(self,root,ident,role,profile):
        """Another account for a role, only by hand. It starts a new conversation and gets the files made so far."""
        provider=self._provider(profile)
        with self._alone(root,ident):
            d=self._load(root,ident)
            if role not in d["members"] or d["state"] in ("accepted","closed"):raise ValueError("This role cannot be changed now")
            if d["members"][role]==profile:return self._view(root,d)
            old=d["chats"].pop(role,None);d["members"][role]=profile
            if role=="build" and old:
                d["handover"]=old
                if d["next"]!="build":d.update(next="build",text="Another agent goes on with the work of the one before. Its files are below: copy what is good into your folder and complete it.",state="paused",reason="decided",result=[],unseen=[])
            self._log(root,ident,"person","member",role=role,provider=provider);self._save(root,d);return self._view(root,d)
    def accept(self,root,ident):
        """Copy the files that the agents approved into the project, exactly as they were reviewed."""
        from . import artifacts
        with self._alone(root,ident):
            d=self._load(root,ident)
            if d["state"]!="ready":raise ValueError("There is no approved result")
            work=f"runs/agents/{d['chats']['build']}";paths=[(f,_inside(root,f"{work}/{f['path']}")[1]) for f in d["result"]]
            for f,p in paths:
                if is_link(p) or not p.is_file() or stream_hash(p)["sha256"]!=f["sha256"]:raise ValueError("A file changed after the review: "+f["path"]+". Ask for another round")
            kept=[]
            for f,p in paths:
                r=artifacts.bring(root,p,authorized=True,origin=f"made by a team of agents, {ident}");kept.append({"path":f["path"],"id":r["id"]})
                if next(x["sha256"] for x in artifacts._load(root)["items"] if x["id"]==r["id"])!=f["sha256"]:raise ValueError("A file changed while it was copied: "+f["path"])
            d.update(state="accepted",reason=None);self._log(root,ident,"person","accepted",files=kept);self._save(root,d);return {"status":"accepted","files":kept,"left_out":d["unseen"]}
    def finish(self,root,ident):
        """End a task without its result. Conversations and files stay."""
        with self._alone(root,ident):d=self._load(root,ident);d.update(state="closed",reason=None);self._log(root,ident,"person","closed");self._save(root,d);return self._view(root,d)
    def stop(self,root,ident):
        run=self.active.get((str(root),ident))
        if run is None:raise ValueError("The team does not work on this now")
        self._halt(root,run);return {"status":"stopping"}
    def _halt(self,root,run):
        run["stop"].set();chat=run["chat"]
        if chat:
            with contextlib.suppress(ValueError):self.chats.stop(root,chat)
    @staticmethod
    def _said(text):
        if not isinstance(text,str) or len(text)>20000:raise ValueError("At most 20000 characters")
        return text.strip()
    def close(self):
        """The window closes. A task that worked is paused, or shown as interrupted later."""
        with self.lock:self.closing=True;runs=dict(self.active)
        for (root,_),run in runs.items():run["stop"].set()

    # -- the work
    @staticmethod
    def _over(d):return "rounds" if d["round"]>d["rounds_allowed"] else "time" if d["used_seconds"]>=d["limits"]["minutes"]*60 else None
    def _work(self,root,d,run,fd):
        key=(str(root),d["id"])
        try:
            while d["state"]=="running":
                if run["stop"].is_set():d.update(state="paused",reason="stopped")
                elif (why:=self._over(d)):d.update(state="paused",reason=why)
                else:self._step(root,d,run)
                self._save(root,d)
        except Exception as e:  # also a fault of the engine must not leave a task that looks busy
            d.update(state="paused",reason="failed",problem=f"{type(e).__name__}: {e}"[:500] if not isinstance(e,ValueError) else str(e)[:500])
            diagnostics.failure("team.stopped",e,part="agents",task=d["id"])
            with contextlib.suppress(OSError,ValueError):self._log(root,d["id"],"engine","failed",text=d["problem"]);self._save(root,d)
        finally:
            with self.lock:self.active.pop(key,None)
            os.close(fd)
    def _step(self,root,d,run):
        role=d["next"];profile=d["members"][role];provider=self._provider(profile);left=d["limits"]["minutes"]*60-d["used_seconds"];settings={"mode":d["mode"] if role=="build" else "assisted","reader":role!="build","minutes":max(1,min(30,math.ceil(left/60))),"steps":200 if role=="build" else 60,"jobs":d["jobs"] if role=="build" else []}
        chat=d["chats"].get(role)
        if chat is None:
            chat=self.chats.create(root,profile,settings)["id"];d["chats"][role]=chat;self.chats.update(root,chat,title=f"{ {'plan':'Plano','build':'Execução','review':'Revisão','check':'Validação'}[role]}: {d['title']}"[:150]);self._save(root,d);files=d["files"]
        else:self.chats.update(root,chat,settings=settings);files=[]
        handed=[]
        if role in ("review","check"):
            handed,d["result"],d["unseen"]=self._hand(root,d["chats"]["build"])
            if d["unseen"] and not handed:raise ValueError("No file of the builder can be reviewed: they are not text, or too large together. First: "+d["unseen"][0])
        elif role=="build" and d["handover"]:handed=self._hand(root,d["handover"])[0]
        run["chat"]=chat;began=time.time()
        if run["stop"].is_set():return
        self._log(root,d["id"],"engine","step",role=role,round=d["round"],provider=provider,chat=chat,files=[{k:f[k] for k in ("path","size","sha256")} for f in d["result"]] if role in ("review","check") else [])
        hidden="\n\nFiles that you cannot see, because they are not text or too large. They are not part of your approval:\n"+"\n".join("- "+x for x in d["unseen"][:50]) if role in ("review","check") and d["unseen"] else ""
        r=self.chats.send(root,chat,words(role,d,d["text"],handed)+hidden,files,handed=handed)
        if r["status"]!="started":d.update(state="paused",reason="consent");return
        first=r["first"];turn=self.chats.runs.get((str(root),chat))
        if run["stop"].is_set():self._halt(root,run)  # it was pressed while the program started
        if turn is not None:
            with turn.change:
                while not turn.over:turn.change.wait(1)
        run["chat"]=None;d["used_seconds"]+=max(1,round(time.time()-began));rows=[e for e in self.chats.show(root,chat,since=first-1)["events"]];end=next((e for e in reversed(rows) if e["kind"]=="end"),{"state":"failed","text":"No end was recorded"})
        said=[e["text"] for e in rows if e["kind"]=="message" and not e.get("part")];text="\n\n".join(said).strip();who=f"{provider}:{role}"
        if end["state"]!="done":
            self._log(root,d["id"],who,"ended",role=role,round=d["round"],state=end["state"],text=str(end.get("text") or "")[:500]);d.update(state="paused",reason="stopped" if run["stop"].is_set() else end["state"],problem=str(end.get("text") or "")[:500] or None);return
        d["handover"]=None if role=="build" else d["handover"];found=notes.propose(root,text,by=provider,source=d["id"]);about={"role":role,"round":d["round"],"text":text[:20000],"notes":len(found)}
        if role=="plan":
            if not text:raise ValueError("The planner gave no plan")
            self._log(root,d["id"],who,"plan",**about);d.update(state="plan_ready",plan=text[:40000],text="");return
        if role=="build":self._log(root,d["id"],who,"built",**about);d.update(next="review",text=text[-20000:]);return
        v=verdict(said[-1] if said else "");self._log(root,d["id"],who,"verdict",verdict=v,**about)
        if v=="unclear":d.update(state="paused",reason="unclear");return
        if v=="changes":d.update(next="build",round=d["round"]+1,text=text[-20000:],result=[],unseen=[]);return
        # What was approved is what was handed out. If the folder looks different now, the approval is worth nothing.
        if [f for f in self._hand(root,d["chats"]["build"])[1]]!=d["result"]:d.update(state="paused",reason="changed",next="review");return
        if role=="review" and "check" in d["members"]:d["next"]="check";return
        d.update(state="ready",next="review")
    def _hand(self,root,chat):
        """Files of the builder: (what to copy, the list with SHA-256, names that a reviewer does not see)."""
        got=self.chats.files(root,chat);handed=[];rows=[];unseen=[];size=0
        if got["more"]:raise ValueError("The builder made more than 500 files. That is too much for a review")
        for f in got["files"]:
            p=_inside(root,f"runs/agents/{chat}/{f['path']}")[1]
            if len(rows)>=MOST_FILES or size+f["size"]>MOST_TEXT or not _is_text(p):unseen.append(f["path"]);continue
            h=stream_hash(p);size+=h["size"];rows.append({"path":f["path"],"size":h["size"],"sha256":h["sha256"]});handed.append((f["path"],p,h["sha256"]))
        return handed,rows,unseen
