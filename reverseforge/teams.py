"""The development of something by several agents in turns: plan, build, review, check. One of them writes, and only one works at a time.

    PROJECT/private/agents/T-…/team.json     task, who does what, limits, where it stands
    PROJECT/private/agents/T-…/log.jsonl     every step and every decision, only ever added to
    PROJECT/private/agents/T-…/checkpoints/  after each answer, before each risk, and when the person wants one (checkpoints.py)

It belongs to the project, not to a conversation, an account or a provider. A plan with steps is worked off step by step, each
with its own review. Another agent goes on in a new conversation with what is proven so far; the older one stays as it is.

Each agent has an own conversation of chats.py with its own folder, so two agents can never change the same file. The engine
hands copies of the files to the next one. If the task has a linked game, the engine compiles the C# files after each answer of the
builder and gives it the errors, before anybody reviews them (modbuild.py). Only the last line of a review counts as its verdict, and an unclear one is never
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
import hashlib
import shutil
from . import agents,budget,checkpoints,diagnostics,modbuild,notes,projects,proof,quota,stores
from .artifacts import _inside
from .chats import FOLDER,GONE,WEB,Chats,_copy,_whole_lines
from .evidence import digest_object,is_link,load_object
from .largefiles import MIB,stream_hash

IDENT=re.compile("T-[0-9a-f]{16}")
ROLES=("plan","build","review","check")
STATES=("new","running","plan_ready","ready","paused","accepted","closed")
MOST_FILES=200;MOST_TEXT=200_000  # characters of files in one message: a model reads all of it
_VERDICT=re.compile(r"^\W*VERDICT:\s*(APPROVE|CHANGES|BLOCKED)\W*$")

STEP_STATES=("todo","doing","done","failed","skipped");MOST_STEPS=40;MOST_PARTS=20;MOST_TESTS=300
_STEP=re.compile(r"^\W*STEP (\d{1,3}):\s*(\S.*?)\W*$");_AFTER=re.compile(r"^\W*AFTER:\s*(.*?)\s*$");_CHECK=re.compile(r"^\W*CHECK:\s*(\S.*?)\s*$");_PART=re.compile(r"^\W*PART:\s*(\S.*?)\s*$")
_PARTS=re.compile(r"^\W*PART (\d{1,2}):\s*(done|open)\b[ \t,.:;-]*(.*?)[ \t]*$",re.M|re.I);_TEST=re.compile(r"^\W*TEST \((passed|failed|not run)\):[ \t]*(\S.*?)[ \t]*$",re.M|re.I)
# What a task has besides what older versions wrote.
_MORE={"steps":[],"step":None,"final":False,"approved":{},"tests":[],"past":[],"builder":None,"fresh":False,"told":{},"shown":{},"remark":"","cut":False,"quota":None,"quota_ok":[],"made":{},"joined":{},"join":[],"compile":None,"due":False,"fixes":0,"built":None,"before":"","prove":"ask","allowed":None,"proof":None,"models":{},"judged":None,"met":{},"title_by":None,"used_tokens":0,"saved":None,"archived":False}
LIVE={"look":5,"quiet":10,"every":60}  # seconds, while an agent works: how often its files are looked at, how long they must rest, and how long between two checkpoints
PROVE=("ask","always","never")  # may the engine run the tests that the agents write: after a yes for these files, for the whole task, or not at all
WAITS=("permission","evidence","consent")  # reasons of a pause that only the person can end. No agent is called before that
MOST_FIXES=3  # answers in a row that only have to make the source compile or its tests pass. Then the person decides

def a_step(n,title,check="",after=(),parts=()):return {"id":n,"title":title[:200],"check":check[:500],"after":list(after),"parts":[{"title":x[:200],"state":"open","why":""} for x in parts][:MOST_PARTS],"state":"todo","by":None,"rounds":0,"seconds":0,"started":None,"ended":None,"proof":None,"stale":False,"from":None,"to":None}
def parse_steps(text):
    """The steps of a plan, from lines of a fixed form. [] if there are none: then the task is one piece. A step can only wait for one before it."""
    out=[];ids={}
    for line in text.splitlines():
        if m:=_STEP.match(line):
            if len(out)==MOST_STEPS:break
            if m[1] in ids:return []  # not clear which one is meant
            ids[m[1]]=len(out)+1;out.append(a_step(len(out)+1,m[2]))
        elif not out:continue
        elif m:=_AFTER.match(line):out[-1]["after"]=sorted({ids[x] for x in re.findall(r"\d+",m[1]) if x in ids and ids[x]<out[-1]["id"]})
        elif m:=_CHECK.match(line):out[-1]["check"]=m[1][:500]
        elif (m:=_PART.match(line)) and len(out[-1]["parts"])<MOST_PARTS:out[-1]["parts"].append({"title":m[1][:200],"state":"open","why":""})
    return out
def stand(steps):
    """The state of each step as a person sees it: one that waits for a step that failed is blocked."""
    by={s["id"]:s for s in steps};out={}
    for s in steps:
        waits=[by[a] for a in s["after"] if a in by and by[a]["state"] not in ("done","skipped")]
        out[s["id"]]=s["state"] if s["state"]!="todo" else "blocked" if any(w["state"]=="failed" or out.get(w["id"])=="blocked" for w in waits) else "waits" if waits else "todo"
    return out

def verdict(text):
    lines=[x for x in text.splitlines() if x.strip()];m=_VERDICT.match(lines[-1]) if lines else None;return m[1].lower() if m else "unclear"

_NOTES="If you learned something that everybody on this project should know, add lines like `NOTE (observed): text`. Kinds: decision, observed, inferred, hypothesis, todo. The person decides whether they are kept."
def _task(d):return f"The task of the person:\n<task>\n{d['goal']}\n</task>"
def _end(what):return f"End your answer with one line of its own, exactly `VERDICT: APPROVE` or `VERDICT: CHANGES`. Approve only if {what}. If you found no mistake, but something important can be checked only with a tool or a permission that is missing here, name it and write `VERDICT: BLOCKED`. Do not ask for changes because of it: the builder cannot do it either."
_AGAIN="The task of the person and the plan are the same as in your first message."
def _about(d):return digest_object({"goal":d["goal"],"plan":d["plan"]})
def _files_words(files,less):
    """How the files of the builder come: whole, as a change, or not again because this conversation has them."""
    if not less:return "The files are below, whole." if files else "The builder made no files. Its answer is all there is."
    out=[]
    if less["whole"]:out.append("New files, and files that changed a lot, are below, whole.")
    if less["changed"]:out.append("Of files that you know, only the changes are below, against the version that you saw last. Judge the whole file with them.")
    if less["same"]:out.append("Unchanged since you saw them, so not sent again: "+", ".join(less["same"][:60])+(f" and {len(less['same'])-60} more" if len(less["same"])>60 else "")+". They are part of your approval too.")
    if less["gone"]:out.append("Not there any more: "+", ".join(less["gone"][:60])+".")
    return " ".join(out)
def words(role,d,text,files,known=False,less=None):
    """What the engine tells an agent for one step. Answers of the other agents are data for it. known: this conversation has the task and the plan already."""
    if known:d={**d,"plan":""}
    task=_AGAIN if known else _task(d);plan=f"The plan that the person agreed to:\n<plan>\n{d['plan']}\n</plan>" if d["plan"] else None
    if role=="plan":return "\n\n".join([_task(d),"You are the planner of a team. Do not change files. Write a short plan: steps, files to make, how each step can be checked, risks, and what is not known. Another agent builds it, and a third one reviews it.","If the work has parts that can be built and reviewed one after the other, write each as lines of exactly this form, as few as make sense. A small task needs none:\nSTEP 1: title\nAFTER: none, or the numbers of steps it needs\nCHECK: how to see that it is done\nPART: a part of this step, if it has some",*([f"The person wants another plan:\n{text}"] if text else []),_NOTES])
    if role=="build":
        if text:return "\n\n".join([task,*([plan] if plan else []),f"Your work needs changes. What was found:\n<findings>\n{text}\n</findings>\n\nCheck each point yourself. Change what is right about it, and say why if you do not agree. Then list the files you changed and what you tested."])
        return "\n\n".join(x for x in (task,plan,"You are the builder of a team, the only one who writes. Put the results as files in your folder. Another agent reviews them. At the end, list the files, what you tested and what you did not.",_NOTES) if x)
    seen=_files_words(files,less)
    said=f"What the builder said about it:\n<answer>\n{text}\n</answer>"
    if role=="review":return "\n\n".join(x for x in (task,plan,"You are the reviewer. "+seen+" Look for mistakes, missing parts and claims without evidence. Name file and place for each finding, the worst ones first.",said,"" if known else _NOTES,_end("the work does what the task asks and you found no real mistake")) if x)
    return "\n\n".join(x for x in (task,plan,"You do the last check, after a review by another agent. "+seen+" Go through the task point by point: is each one done, and what is the evidence? Separate what was tested, what is only claimed, and what is missing.",said,_end("each point of the task is done")) if x)

_REPORT="Then report with lines of their own, only what is true: `TEST (passed): what and how`, `TEST (failed): …` or `TEST (not run): …` for each check, and `PART 2: done` or `PART 2: open, why` for each numbered part."
_CUT="Your last answer on this was cut off. Look first at what is in your folder already, and go on from there."
def _named(s):return f"Step {s['id']}: {s['title']}"+(f"\nDone when: {s['check']}" if s["check"] else "")+"".join(f"\nPart {n}: {x['title']}" for n,x in enumerate(s["parts"],1))
def brief(d,files):
    """What a new agent has to know about the work so far. Only what was recorded: no conversation, no account."""
    lines=[];short=lambda t,n:t if len(t)<=n else t[:n]+" [cut]"
    for s in d["steps"]:
        p=s["proof"];lines.append(f"- Step {s['id']}: {s['title']}: {s['state']}"+(f", approved by {p['by']} in round {p['round']}" if s["state"]=="done" and p else ", reviewed by nobody" if s["state"]=="done" else "")+(f", needs {', '.join(str(x) for x in s['after'])}" if s["after"] else ""))
    out=[_task(d)]
    if d["plan"]:out.append("The plan that the person agreed to:\n<plan>\n"+short(d["plan"],8000)+"\n</plan>")
    if lines:out.append("Where it stands. An approval is the word of a reviewer, not a proof:\n"+"\n".join(lines))
    if d["tests"]:out.append("Tests as the agents told them:\n"+"\n".join(f"- {t['result']}: {t['text']} (step {t['step']}, {t['by']})" if t["step"] else f"- {t['result']}: {t['text']} ({t['by']})" for t in d["tests"][-20:]))
    if files:out.append("Files so far:\n"+"\n".join(f"- {f['path']}, {f['size']} bytes" for f in files[:100])+(f"\n- and {len(files)-100} more" if len(files)>100 else ""))
    return "\n\n".join(out)
def step_words(role,d,s,text,handed,same,files,fresh,moved,less=None):
    """One step of a plan. An agent that worked on the step before gets only what is new, so nothing is paid for twice."""
    start=[brief(d,files)] if fresh else []
    if role=="build":
        if moved:start.append("You go on with the work of another agent. Its files lie in your folder now."+(" They are below too." if handed else "")+" Check them before you build on them, and change only what is needed.")
        else:start+=["You are the builder of a team, the only one who writes. Put the results as files in your folder. Another agent reviews each step."] if fresh else []
        what=f"Your work on this step needs changes. What was found:\n<findings>\n{text}\n</findings>\n\nCheck each point yourself. Change what is right about it, and say why if you do not agree." if text else "Do this step now, and only this one."
        return "\n\n".join(x for x in (*start,_named(s),what,"At the end, list the files you changed. "+_REPORT,_NOTES if fresh else "") if x)
    seen="These files are new or changed since the last approval. "+_files_words(handed,less) if less else "The files that are new or changed since the last approval are below, whole." if handed else "The builder changed no file. Its answer is all there is."
    return "\n\n".join(x for x in (*start,"You are the reviewer. Look only at this step."if fresh else "Now review this step.",_named(s),seen+(" Unchanged since they were approved: "+", ".join(same[:60])+(" and more" if len(same)>60 else "")+"." if same else "")+" Look for mistakes, missing parts and claims without evidence. Name file and place for each finding, the worst ones first.",f"What the builder said about it:\n<answer>\n{text}\n</answer>",_NOTES if fresh else "",_end("the step is done as described and you found no real mistake")) if x)

_COMPILES="After each of your answers the engine compiles all .cs files of your folder together, with at most one .csproj, against the DLLs of the linked game and its loader. You get the errors back. You cannot start the compiler, so do not say that it compiles. Packages from NuGet are not there."
def built_words(b):
    """What the engine found, as a fact for the agent that reviews."""
    if b["result"]=="ok":return f"The engine compiled the C# source against the DLLs of the linked game: no errors, {b['count']} warning{'' if b['count']==1 else 's'}. This proves that it compiles, not that it works."+"".join("\n- "+x for x in b["rows"][:10])
    if b["result"]=="errors":return "The engine compiled the C# source, and it has errors. The person wants the review anyway:"+"".join("\n- "+x for x in b["rows"][:10])
    return f"The engine could not compile the C# source here: {b['why']} So nobody knows yet whether it compiles."

_PROVES="You have no shell, so do not try to start programs or tests. After your answer the engine itself reads your Python, JSON and TOML files and runs the Python tests that you wrote (files test_*.py, unittest, only the standard library, without network). You get back what fails. Other checks are `TEST (not run)`."
def proof_words(d,names):
    """What the engine saw when it ran the tests, for the agent that reviews. "" if there was nothing to run."""
    p=d["proof"]
    if p and p["result"]!="refused":return proof.words(p)+(" The person wants the review anyway." if p.get("waived") else "")+(" This is what the engine saw, not the word of the builder. It proves only what these tests check." if p["result"]=="passed" else "")
    return "The builder wrote tests, and the person did not allow them to run here. So nobody knows yet whether they pass. That is no reason for changes." if proof.tests(names) else ""

def _is_text(p):
    try:return "\0" not in p.read_bytes().decode("utf-8")
    except UnicodeDecodeError:return False

def measure(goal,files=0):
    """(what the text wants, small, medium or large, its parts, is it only a question). Plain rules over the text."""
    from . import localask
    goal=goal.strip() if isinstance(goal,str) else ""
    if not 0<len(goal)<=20000:raise ValueError("Describe the task in 1 to 20000 characters")
    parts=len(re.findall(r"^\s*(?:[-*•]|\d{1,2}[.)])\s+\S",goal,re.M));size="large" if parts>=4 or len(goal)>=1200 or files>8 else "small" if parts<2 and len(goal)<200 and files<=2 else "medium"
    # A question changes nothing: one agent answers it once. A look into the records needs no agent at all, see localask.
    wish=localask.look(goal);asks=wish["intent"] in ("lookup","question") and files<=8;return wish,"small" if asks else size,parts,asks

class Teams:
    def __init__(self,chats=None):self.chats=chats or Chats();self.fresh=lambda profile:None;self.asked={};self.active={};self.lock=threading.RLock();self.closing=False

    # -- files
    def _path(self,root,ident,name="team.json"):
        if not isinstance(ident,str) or not IDENT.fullmatch(ident):raise ValueError("Invalid team task")
        return _inside(root,f"{FOLDER}/{ident}/{name}")[1]
    def _load(self,root,ident):
        p=self._path(root,ident)
        if not p.is_file():raise ValueError("Unknown team task")
        d=load_object(p,8*MIB)
        if d.get("schema_version")!=1 or d.get("id")!=ident or d.get("state") not in STATES:raise ValueError("This team task is damaged")
        return {**json.loads(json.dumps(_MORE)),**d}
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
            d=self._load(root,d["id"])
            if d["state"]!="running":return d
            k=checkpoints.newest(root,d["id"])  # it may have ended between a checkpoint and the note about it
            return {**d,"state":"interrupted",**({"saved":{"at":k["at"],"why":k["why"],"error":None}} if k and k["at"]>((d["saved"] or {}).get("at") or 0) else {})}
        finally:os.close(fd)

    # -- look
    def holding(self,root):
        """Conversations of tasks that have not ended. They are needed for the next round."""
        out=set();base=_inside(root,FOLDER)[1]
        for p in base.iterdir() if base.is_dir() else []:
            if not IDENT.fullmatch(p.name) or is_link(p):continue
            try:d=self._load(root,p.name)
            except (OSError,ValueError,KeyError,TypeError):continue
            if d["state"] not in ("accepted","closed"):out|={x for x in d["chats"].values() if x}|{x["chat"] for x in d.get("past",[])}
        return out
    def _provider(self,profile):return self.chats.profiles.get(profile)["provider"]
    def _seat(self,d,role,profile):
        """Another account for a role. The models of one program mean nothing to another one, so a choice stays only within the same."""
        old=d["members"].get(role)
        if old is not None and self._provider(old)!=self._provider(profile):d["models"].pop(role,None)
        d["members"][role]=profile;d["met"].pop(role,None)
    def _view(self,root,d):
        d=self._now(root,d);state=d["state"]
        run=self.active.get((str(root),d["id"]));chat=run and run["chat"];turn=self.chats.runs.get((str(root),chat)) if chat else None
        try:other=self._provider(d["members"]["review"])!=self._provider(d["members"]["build"]) if {"build","review"}<=set(d["members"]) else None
        except ValueError:other=False  # an account was removed
        return {**{k:d[k] for k in ("id","title","goal","members","limits","mode","jobs","files","state","reason","problem","next","round","rounds_allowed","used_seconds","used_tokens","chats","plan","result","unseen","created","updated","step","final","tests","past","quota","joined","compile","built","fixes","prove","proof","models","saved","archived")},"compiling":bool(run and run.get("compiling")),"testing":bool(run and run.get("testing")),"blocked":state=="paused" and d["reason"] in WAITS,"since":run["since"] if run else None,"waited":round(turn.waited+(time.monotonic()-turn.waiting if turn.waiting else 0)) if turn else 0,"web":d.get("web","ask"),"steps":[{**s,"shown":w} for s,w in zip(d["steps"],stand(d["steps"]).values())],"state":state,"other_provider":other,"asks":len(turn.asks) if turn else 0,"here":run is not None,"ending":bool(run and run["pause"].is_set() and not run["stop"].is_set()),"chat":chat,"working":self._working(root,d,chat),"conflicts":self.conflicts(root,d) if state not in ("accepted","closed") else []}
    def _working(self,root,d,chat):
        """Who works now, or next. The model is None if the account decides."""
        if d["state"] in ("accepted","closed","ready","plan_ready"):return None
        who=self._who(d);chat=chat or d["chats"].get(d["next"]);model=None
        if chat:
            with contextlib.suppress(OSError,ValueError,KeyError):model=self.chats._load(root,chat)["settings"]["model"]
        turn=self.chats.runs.get((str(root),chat)) if chat else None;return {"role":d["next"],"profile":who,"model":model,"told":(turn and turn.model) or d["met"].get(d["next"])}
    def list(self,root):
        base=_inside(root,FOLDER)[1];out=[];bad=0;broken=[]
        for p in sorted(base.iterdir()) if base.is_dir() else []:
            if not IDENT.fullmatch(p.name) or is_link(p) or (p/GONE).exists():continue
            try:v=self._view(root,self._load(root,p.name));out.append({**{k:v[k] for k in ("id","title","state","reason","round","next","updated","asks","blocked","chat","here","archived")},"chats":[*{x for x in (*v["chats"].values(),*(p["chat"] for p in v["past"])) if x}],"steps":len(v["steps"]),"done":sum(1 for s in v["steps"] if s["state"]=="done")})
            except (OSError,ValueError,KeyError,TypeError):
                bad+=1
                with contextlib.suppress(OSError,ValueError):broken.append({"id":p.name,"checkpoint":(checkpoints.newest(root,p.name) or {}).get("at")})
        out.sort(key=lambda r:(-r["updated"],r["id"]));return {"teams":out,"damaged":bad,"broken":broken,"consent":self.chats.consent(root)}
    def show(self,root,ident):return {"team":self._view(root,self._load(root,ident)),"log":self._rows(root,ident)[-300:]}
    def chats_of(self,root,ident):
        """Every conversation of a task, also those that another agent took over from."""
        d=self._load(root,ident);return list(dict.fromkeys([*(x["chat"] for x in d["past"]),*(x for x in d["chats"].values() if x)]))
    def _files(self,root,d):
        """(rows with path and size, whether these are all) of the builder."""
        chat=d["chats"].get("build")
        if not chat:return [],True
        try:got=self.chats.files(root,chat)
        except ValueError:return [],False
        return got["files"],not got["more"]
    def _work_of(self,root,d):return _inside(root,f"runs/agents/{d['chats']['build']}")[1] if d["chats"].get("build") else None

    # -- two tasks that made the same file
    def conflicts(self,root,d):
        """Files that another task made first, and differently. Each agent writes only in its own folder, so nothing is lost; but this one must not go into the project unseen."""
        out=[];mine={p.casefold():(p,v) for p,v in d["made"].items()};base=_inside(root,FOLDER)[1]
        for q in sorted(base.iterdir()) if mine and base.is_dir() else []:
            if q.name==d["id"] or not IDENT.fullmatch(q.name) or is_link(q):continue
            try:o=self._load(root,q.name)
            except (OSError,ValueError,KeyError,TypeError):continue
            if o["state"]=="closed" or o["state"]=="accepted" and o["updated"]<d["created"]:continue
            for p,v in o["made"].items():
                m=mine.get(p.casefold())
                if m and m[1]["sha256"]!=v["sha256"] and d["joined"].get(f"{o['id']}/{p}")!=v["sha256"] and (o["state"]=="accepted" or (v["at"],o["id"])<(m[1]["at"],d["id"])):out.append({"path":m[0],"team":o["id"],"title":o["title"],"sha256":v["sha256"],"state":o["state"]})
        return out
    def join(self,root,ident,together):
        """Two versions of a file: the builder joins them and the result is reviewed again, or the person says that both stay."""
        with self._alone(root,ident):
            d=self._load(root,ident);rows=self.conflicts(root,d)
            if d["state"] not in ("ready","paused") or not rows:raise ValueError("There is nothing to join now")
            if together:
                d.update(join=rows,next="build",text="",round=d["round"]+1,rounds_allowed=max(d["rounds_allowed"],d["round"]+1),state="paused",reason="decided",result=[],unseen=[])
                if d["steps"] and d["step"] is None:d["final"]=True
            else:d["joined"].update({f"{r['team']}/{r['path']}":r["sha256"] for r in rows})
            self._log(root,ident,"person","join" if together else "keep_both",files=[r["path"] for r in rows]);self._save(root,d);return self._view(root,d)

    # -- decisions of the person
    def create(self,root,goal,members,*,files=(),mode="assisted",rounds=3,minutes=60,jobs=(),steps=(),web="ask",compile=None,prove="ask",models=None,tokens=None):
        """members: account for each role. One agent can plan or build alone; then the person reviews. The agent that builds never reviews in the same conversation.
        prove: may the engine run the tests that they write. models: {role: {"model","effort"}}, else the account decides."""
        from . import games
        from .artifacts import _load
        from .worker import TYPES
        goal=goal.strip() if isinstance(goal,str) else ""
        if not 0<len(goal)<=20000:raise ValueError("Describe the task in 1 to 20000 characters")
        if not isinstance(members,dict) or set(members)-set(ROLES) or not set(members)&{"plan","build"}:raise ValueError("A task needs at least who plans or who builds")
        if "build" not in members and set(members)!={"plan"}:raise ValueError("There is nothing to review without somebody who builds")
        for p in members.values():self.chats.profiles.get(p)
        if mode not in ("assisted","autonomous"):raise ValueError("Unknown mode")
        if type(rounds) is not int or not 1<=rounds<=6 or type(minutes) is not int or not 5<=minutes<=480:raise ValueError("Choose 1 to 6 rounds and 5 to 480 minutes")
        if tokens is not None and (type(tokens) is not int or not 5000<=tokens<=10**8):raise ValueError("Choose 5000 to 100000000 tokens, or no limit")
        if set(jobs)-set(TYPES):raise ValueError("Unknown job type")
        if web not in WEB:raise ValueError("Unknown choice for searches")
        if prove not in PROVE:raise ValueError("Unknown choice for tests")
        models=self._models(models or {},members)
        have={r["id"] for r in _load(root)["items"]};files=list(files)
        if len(steps)>MOST_STEPS:raise ValueError(f"A plan has at most {MOST_STEPS} steps")
        if len(files)>20 or set(files)-have:raise ValueError("Choose at most 20 recorded files of this project")
        if compile is not None:games.load(root,compile)
        now=int(time.time());ident="T-"+uuid.uuid4().hex[:16]
        d={"schema_version":1,"id":ident,"title":re.sub(r"\s+"," ",goal)[:80],"goal":goal,"members":{r:members[r] for r in ROLES if r in members},"limits":{"rounds":rounds,"minutes":minutes,**({"tokens":tokens} if tokens else {})},"mode":mode,"web":web,"jobs":sorted(set(jobs)),"files":files,"state":"new","reason":None,"problem":None,"next":"plan" if "plan" in members else "build","round":1,"rounds_allowed":rounds,"used_seconds":0,"chats":{},"plan":None,"text":"","handover":None,"result":[],"unseen":[],"created":now,"updated":now,**json.loads(json.dumps(_MORE)),"compile":compile,"prove":prove,"models":models}
        for x in steps:d["steps"].append(self._new_step(d,**x))
        with projects._lock(root):self._save(root,d)
        self._log(root,ident,"person","created",members=d["members"],limits=d["limits"],mode=mode);return self._view(root,d)
    def propose(self,root,goal,files,accounts):
        """Who could do this task, with which limits, and what tasks of the same shape used in this project. Read from the text by plain rules: no model is asked, nothing is created.
        accounts: [{"id","provider"}] that are signed in, in the order of the person."""
        wish,size,parts,asks=measure(goal,len(files))
        builder=next((a["id"] for a in accounts if a["provider"]=="claude"),accounts[0]["id"] if accounts else None);kind={a["id"]:a["provider"] for a in accounts};other=next((a["id"] for a in accounts if a["provider"]!=kind.get(builder)),None)
        members={} if builder is None else {**({"plan":other or builder} if size=="large" else {}),"build":builder,**({"review":other or builder} if size!="small" else {})}
        rounds,minutes={"small":(2,30),"medium":(3,60),"large":(3,120)}[size]
        if asks:rounds,minutes=1,15
        # An answer for each role is the least. A plan has a number of steps that nobody knows yet, so then there is no most.
        least=len(members);most=None if size=="large" else rounds*(least or 1)
        return {"size":size,"parts":parts,"intent":wish["intent"],"local":wish["intent"]=="lookup" and not files,"limits":wish["limits"],"tokens":50000 if asks else None,"members":members,"rounds":rounds,"minutes":minutes,"answers":{"least":least,"most":most},"other_provider":None if size=="small" or not members else other is not None,"past":self._used(root,set(members))}
    def _used(self,root,roles):
        """What ended tasks with the same roles used here, or None. It is a record, not a promise."""
        base=_inside(root,FOLDER)[1];v=[]
        for p in base.iterdir() if roles and base.is_dir() else []:
            if not IDENT.fullmatch(p.name) or is_link(p) or (p/GONE).exists():continue
            with contextlib.suppress(OSError,ValueError,KeyError,TypeError):
                d=self._load(root,p.name)
                if d["state"] in ("ready","accepted") and set(d["members"])==roles and d["used_tokens"]>0:v.append((d["used_tokens"],d["used_seconds"]))
        if not v:return None
        t=sorted(x for x,_ in v);return {"tasks":len(v),"tokens":[t[0],t[-1]],"seconds":sorted(x for _,x in v)[len(v)//2]}
    @staticmethod
    def _models(v,members):
        if not isinstance(v,dict) or set(v)-set(members) or any(not isinstance(x,dict) or set(x)-{"model","effort"} for x in v.values()):raise ValueError("Unknown role")
        for x in v.values():
            for k,p in (("model",agents.MODEL),("effort",agents.EFFORT)):
                if x.get(k) is not None and (not isinstance(x[k],str) or not p.fullmatch(x[k])):raise ValueError("Unknown "+k)
        return {r:{"model":x.get("model"),"effort":x.get("effort")} for r,x in v.items() if x.get("model") or x.get("effort")}
    def model(self,root,ident,role,model=None,effort=None):
        """Another model for a role from its next answer on. None: the account decides."""
        with self._alone(root,ident):
            d=self._load(root,ident)
            if role not in d["members"] or d["state"] in ("accepted","closed"):raise ValueError("This role cannot be changed now")
            d["models"].pop(role,None);d["met"].pop(role,None);d["models"].update(self._models({role:{"model":model,"effort":effort}},d["members"]));self._log(root,ident,"person","model",role=role,model=model,effort=effort);self._save(root,d);return self._view(root,d)
    def rename(self,root,ident,title):
        """The name that the person sees. The task itself stays as it was written."""
        title=re.sub(r"\s+"," ",title).strip() if isinstance(title,str) else ""
        if not 0<len(title)<=80 or not title.isprintable():raise ValueError("A name has 1 to 80 characters")
        with self._alone(root,ident):d=self._load(root,ident);d.update(title=title,title_by="person");self._save(root,d);return self._view(root,d)
    @staticmethod
    def _new_step(d,title,check="",after=(),parts=()):
        clean=lambda t,n:re.sub(r"\s+"," ",t).strip()[:n];title=clean(title,200);have={s["id"] for s in d["steps"]}
        if not title:raise ValueError("Say what the step should do")
        if set(after)-have:raise ValueError("A step can only wait for one that is there")
        if len(d["steps"])>=MOST_STEPS:raise ValueError(f"A plan has at most {MOST_STEPS} steps")
        return a_step(max(have,default=0)+1,title,clean(check,500),sorted(set(after)),[clean(x,200) for x in parts if x.strip()])
    def start(self,root,ident,*,rounds=0,minutes=0,tokens=0,anyway=False):
        """Go on from where it stands. More rounds or time only if the person says so. anyway: also near the limit of the subscription."""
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
                if d["reason"] in ("compile","tests"):d["fixes"]=1  # two more tries
                d["rounds_allowed"]+=rounds;d["limits"]["minutes"]+=minutes
                if tokens and d["limits"].get("tokens"):d["limits"]["tokens"]+=tokens
                w=self._near(d,self._who(d))
                if w and w["level"]!="warn":
                    if not anyway:raise ValueError("The subscription of this account is at its limit. Wait for the renewal, or choose another agent")
                    d["quota_ok"]=[*d["quota_ok"],self._key(self._who(d),w)][-20:]
                if d["state"]=="running":d["cut"]=True;self._mark(root,d,"interrupted")  # the engine ended in the middle
                if (why:=self._over(d)):raise ValueError({"rounds":"All rounds are used. Allow another one first","time":"The time is used up. Allow more first","tokens":"The tokens for this task are used up. Allow more first"}[why])
                d.update(state="running",reason=None,problem=None,quota=None,archived=False);self._log(root,ident,"person","started",rounds=rounds,minutes=minutes,**({"tokens":tokens} if tokens else {}));self._save(root,d)
                run={"chat":None,"stop":threading.Event(),"pause":threading.Event(),"mark":None,"thread":None,"since":int(time.time())};run["thread"]=threading.Thread(target=self._work,args=(root,d,run,fd),daemon=True);self.active[key]=run;run["thread"].start();fd=None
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
            if agree:
                d.update(plan=d["plan"]+(f"\n\nRemark of the person: {text}" if text else ""),next="build",text="")
                if not any(s["state"]!="todo" for s in d["steps"]):d["steps"]=parse_steps(d["plan"]) or d["steps"]
            else:d.update(next="plan",text=text)
            d.update(state="paused",reason="agreed" if agree else "decided")
            if agree and "build" not in d["members"]:d.update(state="ready",reason=None)  # only a plan was asked for. It can still get a builder, see member()
            self._log(root,ident,"person","plan_agreed" if agree else "plan_refused",text=text);self._save(root,d);return self._view(root,d)
    def change(self,root,ident,text):
        """The person wants something else, also after an approval of the agents."""
        text=self._said(text)
        if not text:raise ValueError("Say what should change")
        with self._alone(root,ident):
            d=self._load(root,ident)
            if d["state"] not in ("ready","paused") or not d["chats"].get("build"):raise ValueError("There is no result to change yet")
            if d["steps"] and d["step"] is None and not d["final"] and self._ready_steps(d):d.update(remark=text,state="paused",reason="decided")  # goes with the next step
            else:d.update(next="build",round=d["round"]+1,text=text,state="paused",reason="decided",result=[],unseen=[],fixes=0,final=bool(d["steps"]) and d["step"] is None)
            self._log(root,ident,"person","wants_changes",text=text);self._save(root,d);return self._view(root,d)
    def member(self,root,ident,role,profile):
        """Another account for a role, only by hand. It starts a new conversation; one that builds gets the files made so far."""
        provider=self._provider(profile)
        with self._alone(root,ident):
            d=self._load(root,ident)
            if d["state"] in ("accepted","closed") or role not in d["members"] and (role=="plan" or role!="build" and "build" not in d["members"]):raise ValueError("This role cannot be changed now")
            if d["members"].get(role)==profile:return self._view(root,d)
            if role not in d["members"]:
                d["members"]={r:{**d["members"],role:profile}[r] for r in ROLES if r in d["members"] or r==role}
                if role=="build" and d["state"]=="ready":d.update(state="paused",reason="agreed",next="build")
                elif role in ("review","check") and d["state"]=="ready":d.update(state="paused",reason="decided",next=role)
                self._log(root,ident,"person","member",role=role,provider=provider);self._save(root,d);return self._view(root,d)
            if role=="build":return self._hand_over(root,d,profile,0,"")
            self._retire(d,role,"member");self._seat(d,role,profile);d["told"].pop(role,None)
            self._log(root,ident,"person","member",role=role,provider=provider);self._save(root,d);return self._view(root,d)
    def without(self,root,ident,role):
        """Go on without a second look by an agent. Then the person reviews."""
        with self._alone(root,ident):
            d=self._load(root,ident)
            if role not in ("review","check") or role not in d["members"] or d["state"] in ("accepted","closed"):raise ValueError("This role cannot be changed now")
            self._retire(d,role,"member");del d["members"][role];d["models"].pop(role,None);d["told"].pop(role,None)
            if role=="check" and d["next"]=="check":d["next"]="review"
            if d["state"]=="paused" and d["reason"]!="consent":d.update(reason="decided")
            self._log(root,ident,"person","without",role=role);self._save(root,d);return self._view(root,d)
    def prove(self,root,ident,answer):
        """The answer about the tests that agents wrote. once: these files, always: this task, never: not in this task, skip: review although they failed, waive: take the result although something could not be checked, keep: take the files that were reviewed although the reviewer wants another round."""
        with self._alone(root,ident):
            d=self._load(root,ident)
            if d["state"] in ("accepted","closed"):raise ValueError("This task has ended")
            if answer=="waive":
                if d["reason"]!="evidence" or not d["chats"].get("build"):raise ValueError("Nothing waits for this decision")
                self._log(root,ident,"person","waived",role=d["next"]);p=d["members"].get(d["next"]) or d["members"]["build"];self._approve(root,d,self._provider(p),p,d["chats"].get(d["next"]),waived=True)
                if d["state"]=="paused":d["reason"]="decided" if d["reason"]=="evidence" else d["reason"]
            elif answer=="keep":  # no agent is asked again: what was reviewed counts because the person says so
                if d["state"]!="paused" or d["reason"] not in ("rounds","stuck") or d["next"]!="build" or not d["judged"]:raise ValueError("Nothing waits for this decision")
                rows,unseen=self._hand(root,d["chats"]["build"],*((d["approved"],) if not d["final"] and self._open_step(d) else ()))[1:];role=json.loads(d["judged"])[0]
                if json.dumps([role,sorted([f["path"],f["sha256"]] for f in rows)])!=d["judged"]:raise ValueError("The files are not the ones that were reviewed. Another round is needed")
                self._log(root,ident,"person","kept",role=role);p=d["members"].get(role) or d["members"]["build"];d.update(next=role,round=max(1,d["round"]-1),result=rows,unseen=unseen);self._approve(root,d,self._provider(p),p,d["chats"].get(role),waived=True)
                if d["state"]=="paused":d["reason"]="decided"
            elif answer=="skip":
                if d["reason"]!="tests" or not d["proof"]:raise ValueError("Nothing waits for this decision")
                d["proof"]["waived"]=True;d.update(next="review",text=d["before"] or d["text"],due=True,fixes=0,before="",reason="decided");self._log(root,ident,"person","tests_skip")
            elif answer in ("once","always","never"):
                if answer=="once":
                    if d["reason"]!="permission" or not d["proof"]:raise ValueError("Nothing waits for this decision")
                    d["allowed"]=d["proof"]["digest"]
                else:d["prove"]="always" if answer=="always" else "never"
                if d["state"]=="paused" and d["reason"]=="permission":d["reason"]="decided"
                self._log(root,ident,"person","tests_"+answer)
            elif answer=="ask":d["prove"]="ask"
            else:raise ValueError("Unknown answer")
            self._save(root,d);return self._view(root,d)
    def hand(self,root,ident,profile,step=0,text=""):
        """Give one step, or everything from here on, to another agent, or to a new conversation of the same one."""
        self._provider(profile);text=self._said(text)
        with self._alone(root,ident):
            d=self._load(root,ident)
            if d["state"] in ("accepted","closed"):raise ValueError("This task has ended")
            return self._hand_over(root,d,profile,step,text)
    def _hand_over(self,root,d,profile,step,text):
        s=self._step_of(d,step) if step else None
        if s and s["state"] in ("done","skipped"):raise ValueError("This step has ended. Repeat it first")
        self._mark(root,d,"handover")
        if s:s["by"]=profile
        else:
            self._seat(d,"build",profile)
            for x in d["steps"]:
                if x["state"] in ("todo","doing","failed"):x["by"]=None
        if d["chats"].get("build") and (not s or s["state"]=="doing"):d["fresh"]=True
        if text:d["remark"]=text
        self._log(root,d["id"],"person","handover",role="build",provider=self._provider(profile),step=step or None,text=text)
        if d["state"]=="running":d.update(state="paused",reason="decided",cut=True)
        self._save(root,d);return self._view(root,d)
    def compile(self,root,ident,game=None):
        """Compile the C# files of this task against a linked game from now on, or no longer. Without it, source with errors goes to the reviewer as it is."""
        from . import games
        with self._alone(root,ident):
            d=self._load(root,ident)
            if d["state"] in ("accepted","closed"):raise ValueError("This task has ended")
            if game is not None:games.load(root,game)
            d.update(compile=game,fixes=0,due=game is not None and d["next"]=="review")
            if game is None and d["reason"]=="compile":d.update(next="review",text=d["before"],reason="decided")
            self._log(root,ident,"person","compile_on" if game else "compile_off");self._save(root,d);return self._view(root,d)
    def _retire(self,d,role,why):
        """The conversation of a role is over for this task. It stays as it is, and can be read."""
        if old:=d["chats"].pop(role,None):d["past"]=[*d["past"],{"role":role,"chat":old,"why":why,"step":d["step"],"at":int(time.time())}][-200:]
        return old

    def moved(self,root):
        """The project came back from a backup: every open task waits for the person, and its agents get their work and the state again. No file and no finished step changes."""
        n=0;base=_inside(root,FOLDER)[1]
        for p in sorted(base.iterdir()) if base.is_dir() else []:
            if not IDENT.fullmatch(p.name) or is_link(p):continue
            with contextlib.suppress(OSError,ValueError,KeyError,TypeError):
                with self._alone(root,p.name):
                    d=self._load(root,p.name)
                    if d["state"] in ("accepted","closed","new"):continue
                    for r in [r for r in d["chats"] if r!="build"]:self._retire(d,r,"restored")
                    d.update(told={},shown={},fresh="build" in d["chats"],quota=None)
                    if d["state"]=="running":d.update(state="paused",reason="recovered",cut=True)
                    self._log(root,d["id"],"engine","moved");self._save(root,d);n+=1
        return n

    # -- steps
    @staticmethod
    def _step_of(d,n):
        s=next((s for s in d["steps"] if s["id"]==n),None)
        if s is None:raise ValueError("Unknown step")
        return s
    @staticmethod
    def _open_step(d):return next((s for s in d["steps"] if s["id"]==d["step"]),None)
    @staticmethod
    def _ready_steps(d):w=stand(d["steps"]);return [s for s in d["steps"] if w[s["id"]]=="todo"]
    def add(self,root,ident,title,check="",after=(),parts=()):
        """One more step at the end, by the person."""
        with self._alone(root,ident):
            d=self._load(root,ident)
            if d["state"] in ("accepted","closed","plan_ready"):raise ValueError("A step can be added after the plan is decided, and before the end")
            s=self._new_step(d,title,check,after,parts);d["steps"].append(s)
            if d["state"]=="ready" or d["final"]:d.update(state="paused",reason="decided",next="build",final=False,step=None,round=1,rounds_allowed=d["limits"]["rounds"],text="",result=[],unseen=[])
            self._log(root,ident,"person","step_added",step=s["id"],text=s["title"]);self._save(root,d);return self._view(root,d)
    def step(self,root,ident,step,what,text=""):
        """repeat: do it once more, with a remark if wanted. skip: go on without it. fail: leave it, and go on with steps that do not need it."""
        text=self._said(text)
        with self._alone(root,ident):
            d=self._load(root,ident);s=self._step_of(d,step)
            if d["state"] in ("accepted","closed","plan_ready"):raise ValueError("This step cannot be changed now")
            if what in ("skip","fail") and s["state"] in ("done","skipped"):raise ValueError("This step has ended already")
            self._mark(root,d,"before_"+what)
            if what=="repeat":
                s.update(state="todo",ended=None,proof=None,stale=False,rounds=0)
                for x in s["parts"]:x.update(state="open",why="")
                need={s["id"]}
                for x in d["steps"]:
                    if need&set(x["after"]):
                        need.add(x["id"])
                        if x["state"]=="done":x["stale"]=True
            else:s.update(state="skipped" if what=="skip" else "failed",ended=int(time.time()))
            if text:d["remark"]=text
            open_=self._open_step(d)
            if open_ is s or what=="repeat":
                if open_ and open_ is not s:open_["state"]="todo"
                d.update(step=None,text="",next="build",round=1,rounds_allowed=d["limits"]["rounds"],final=False,result=[],unseen=[])
            if d["state"]!="new":d.update(state="paused",reason="decided")
            self._log(root,ident,"person","step_"+what,step=step,text=text);self._save(root,d);return self._view(root,d)

    # -- checkpoints
    def _mark(self,root,d,why,by="engine",title=""):
        """A checkpoint by itself. That it could not be made is written down, and the work goes on: the files are still where they are."""
        try:files,whole=self._files(root,d);k=checkpoints.save(root,d["id"],d,self._work_of(root,d),files,why=why,by=by,title=title,whole=whole);d["saved"]={"at":k["at"],"why":why,"error":None};return k["id"]
        except (OSError,ValueError) as e:
            if by=="person":raise
            self._unsaved(root,d,e);return None
    def checkpoint(self,root,ident,title=""):
        """By the person. While an agent answers, it is made right after the answer: a half-written file is no good state."""
        title=re.sub(r"\s+"," ",title).strip()[:120]
        with self.lock:
            if (run:=self.active.get((str(root),ident))) is not None:run["mark"]=title or " ";return {"status":"later"}
        with self._alone(root,ident):d=self._load(root,ident);k=self._mark(root,d,"person","person",title);self._log(root,ident,"person","checkpoint",text=title,checkpoint=k);return {"status":"made","id":k}
    def checkpoints(self,root,ident):self._path(root,ident);return checkpoints.rows(root,ident)
    def verify(self,root,ident,checkpoint):
        self._path(root,ident);d=checkpoints.load(root,ident,checkpoint);return {"id":checkpoint,"files":len(d["files"]),"bad":checkpoints.bad(root,ident,d)}
    def forget(self,root,ident,checkpoint):
        with self._alone(root,ident):r=checkpoints.remove(root,ident,checkpoint);self._log(root,ident,"person","checkpoint_removed",checkpoint=checkpoint);return r
    def restore(self,root,ident,checkpoint):
        """Go back to a checkpoint. Its files are copied into the folder of a new conversation: nothing that is there now is changed, and now is a checkpoint too."""
        with self._alone(root,ident):
            now=self._load(root,ident)
            if now["state"] in ("accepted","closed"):raise ValueError("This task has ended")
            k=checkpoints.load(root,ident,checkpoint);t=k["team"]
            if b:=checkpoints.bad(root,ident,k):raise ValueError("Files of this checkpoint are missing or damaged: "+", ".join(b[:5]))
            files,whole=self._files(root,now);checkpoints.save(root,ident,now,self._work_of(root,now),files,why="before_restore",whole=whole)
            d={**json.loads(json.dumps(_MORE)),**t,"id":ident,"created":now["created"],"used_seconds":now["used_seconds"],"used_tokens":now.get("used_tokens",0),"limits":now["limits"],"members":now["members"],"past":now["past"],"chats":now["chats"],"quota":None,"quota_ok":now["quota_ok"],"told":{},"shown":{},"fresh":False,"cut":False,"problem":None}
            for r in list(d["chats"]):self._retire(d,r,"restored")
            if k["files"]:
                chat=self._new_chat(root,d,"build",d["members"]["build"]);checkpoints.put(root,ident,k,_inside(root,f"runs/agents/{chat}")[1]);d["chats"]["build"]=chat;d.update(builder=d["members"]["build"],handover=chat)
            d.update(state=t["state"] if t["state"] in ("plan_ready","ready","new") else "paused",reason="restored" if t["state"] not in ("plan_ready","ready","new") else None)
            self._log(root,ident,"person","restored",checkpoint=checkpoint,count=len(k["files"]));self._save(root,d);return self._view(root,d)
    def recover(self,root,ident):
        """The state of a task cannot be read: take it from the newest checkpoint that is whole. The damaged file is kept beside it, and the files of the agents are not touched."""
        p=self._path(root,ident);fd=projects.open_lock(self._path(root,ident,"team.lock"))
        try:
            if not projects.lock_file(fd,wait=False):raise ValueError("The team is working on this now. Stop it first")
            try:self._load(root,ident);raise RuntimeError
            except RuntimeError:raise ValueError("This task can be read. Nothing has to be recovered") from None
            except (OSError,ValueError,KeyError,TypeError):pass
            k=checkpoints.newest(root,ident)
            if k is None:raise ValueError("There is no whole checkpoint of this task")
            if p.exists():os.replace(p,p.with_name(f"team.json.damaged-{int(time.time())}-{uuid.uuid4().hex[:6]}"))
            d={**json.loads(json.dumps(_MORE)),**k["team"]}
            if d["state"] not in ("new","plan_ready","ready","accepted","closed"):d.update(state="paused",reason="recovered",cut=True)
            self._save(root,d);self._log(root,ident,"person","recovered",checkpoint=k["id"]);return self._view(root,d)
        finally:os.close(fd)
    def _side(self,root,d,which):
        """The files of a checkpoint, or of now: (rows with SHA-256, function that finds a content)."""
        if which=="now":
            files,_=self._files(root,d);work=self._work_of(root,d);return [{"path":f["path"],"size":f["size"],"sha256":stream_hash(work/f["path"])["sha256"]} for f in files],lambda r:work/r["path"]
        k=checkpoints.load(root,d["id"],which);return k["files"],lambda r:checkpoints._object(root,d["id"],r["sha256"])
    def compare(self,root,ident,before,after="now"):
        d=self._load(root,ident);return {"files":checkpoints.compare(self._side(root,d,before)[0] if before!="start" else [],self._side(root,d,after)[0])}
    def diff(self,root,ident,before,after,path,whole=None):
        """What changed in one file, or one of its two versions from the first line to the last (whole: before or after)."""
        d=self._load(root,ident);out=[]
        for w in (before,after):
            rows,where=([],None) if w=="start" else self._side(root,d,w);f=next((f for f in rows if f["path"]==path),None);p=where(f) if f else None
            if p is not None and (is_link(p) or not p.is_file()):raise ValueError("This content is not there any more")
            out.append(p)
        if out==[None,None]:raise ValueError("This file is in neither of the two")
        if whole and out[whole=="after"] is None:raise ValueError("This file is not in this version")
        return checkpoints.whole(out[whole=="after"],path) if whole else checkpoints.diff(*out,path)
    def accept(self,root,ident):
        """Copy the files that the agents approved into the project, exactly as they were reviewed. One task at a time in the whole project."""
        from . import artifacts
        with self._alone(root,ident),self._one_door(root):
            d=self._load(root,ident)
            if d["state"]!="ready":raise ValueError("There is no approved result")
            if c:=self.conflicts(root,d):raise ValueError(f"Another task made its own version of {c[0]['path']}. Join them, or say that both stay")
            work=f"runs/agents/{d['chats']['build']}";paths=[(f,_inside(root,f"{work}/{f['path']}")[1]) for f in d["result"]]
            for f,p in paths:
                if is_link(p) or not p.is_file() or stream_hash(p)["sha256"]!=f["sha256"]:raise ValueError("A file changed after the review: "+f["path"]+". Ask for another round")
            kept=[]
            for f,p in paths:
                r=artifacts.bring(root,p,authorized=True,origin=f"made by a team of agents, {ident}");kept.append({"path":f["path"],"id":r["id"]})
                if next(x["sha256"] for x in artifacts._load(root)["items"] if x["id"]==r["id"])!=f["sha256"]:raise ValueError("A file changed while it was copied: "+f["path"])
            b=d["built"];made=None  # the DLL only if it comes from exactly the source that was approved
            if b and b["result"]=="ok" and b["digest"]==self._digest(d["result"]) and not is_link(p:=_inside(root,f"{b['folder']}/{b['name']}.dll")[1]) and p.is_file() and stream_hash(p)["sha256"]==b["sha256"]:made={"path":p.name,"id":artifacts.bring(root,p,authorized=True,origin=f"compiled by the engine from the files of {ident}")["id"]};kept.append(made)
            self._mark(root,d,"accepted");d.update(state="accepted",reason=None);self._log(root,ident,"person","accepted",files=kept);self._save(root,d);return {"status":"accepted","files":kept,"left_out":d["unseen"],"built":made}
    @contextlib.contextmanager
    def _one_door(self,root):
        fd=projects.open_lock(_inside(root,f"{FOLDER}/accept.lock")[1])
        try:projects.lock_file(fd);yield
        finally:os.close(fd)
    def finish(self,root,ident):
        """End a task without its result. Conversations and files stay."""
        with self._alone(root,ident):d=self._load(root,ident);d.update(state="closed",reason=None);self._log(root,ident,"person","closed");self._save(root,d);return self._view(root,d)
    def stop(self,root,ident):
        run=self.active.get((str(root),ident))
        if run is None:raise ValueError("The team does not work on this now")
        self._halt(root,run);return {"status":"stopping"}
    def pause(self,root,ident):
        """After the answer that is being written. Nothing is cut off."""
        run=self.active.get((str(root),ident))
        if run is None:raise ValueError("The team does not work on this now")
        run["pause"].set();return {"status":"pausing"}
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
    def _who(self,d):
        """The account that works next."""
        s=self._open_step(d) or next(iter(self._ready_steps(d)),None);return s["by"] if d["next"]=="build" and s and s["by"] and not d["final"] else d["members"].get(d["next"])
    @staticmethod
    def _key(profile,w):return [profile,w["window"],w["minutes"],w["resets_at"]]
    def _near(self,d,profile):
        """Whether the account is near a limit, from what the programs told last. The person can say to go on: that counts until the window starts again."""
        w=quota.near(self.chats.usage.read().get(profile),quota.settings(self.chats.usage.base));return {**w,"profile":profile} if w and self._key(profile,w) not in d["quota_ok"] else None
    def _refresh(self,d):
        """Ask the program for its limits before an answer, if what it told is not from the last minutes. Costs no tokens. Never a reason to stop."""
        profile=self._who(d);seen=self.chats.usage.read().get(profile) or {}
        if profile and time.time()-(seen.get("observed_at") or 0)>300 and time.monotonic()-self.asked.get(profile,float("-inf"))>300:  # this clock starts with the computer, so zero can be a moment ago
            self.asked[profile]=time.monotonic()
            with contextlib.suppress(Exception):self.fresh(profile)
        return False
    @staticmethod
    def _over(d):return "rounds" if d["round"]>d["rounds_allowed"] else "time" if d["used_seconds"]>=d["limits"]["minutes"]*60 else "tokens" if d["limits"].get("tokens") and d["used_tokens"]>=d["limits"]["tokens"] else None
    def _work(self,root,d,run,fd):
        key=(str(root),d["id"])
        try:
            while d["state"]=="running":
                if run["stop"].is_set():d.update(state="paused",reason="stopped")
                elif run["pause"].is_set():d.update(state="paused",reason="paused")
                elif d["due"] and d["next"]=="review":
                    self._compile(root,d,run)
                    if d["next"]=="review" and not d["due"]:self._prove(root,d,run)
                    if d["next"]=="review" and not d["due"] and d["fixes"]:d.update(text=(d["before"]+("\n\nAfter what the tests found:\n" if d["proof"] else "\n\nAfter the errors of the compiler:\n")+d["text"])[-20000:],fixes=0,before="")  # both are fine now, so the corrections are over
                    if d["state"]=="paused":self._save(root,d);self._mark(root,d,d["reason"])
                elif not self._pick(root,d):pass
                elif self._refresh(d):pass
                elif d["next"]=="review" and "review" not in d["members"]:self._unreviewed(root,d)
                elif (why:=self._over(d)):d.update(state="paused",reason=why)
                elif (w:=self._near(d,self._who(d))) and w["level"]!="warn":d.update(state="paused",reason="limit" if w["level"]=="reached" else "quota",quota=w)
                else:
                    if w and (d["quota"] is None or self._key(w["profile"],w)!=self._key(d["quota"]["profile"],d["quota"])):self._log(root,d["id"],"engine","quota_near",**{k:w[k] for k in ("window","minutes","used_percent","resets_at")},account=w["profile"])
                    d["quota"]=w
                    s=self._open_step(d);asked=d["next"]
                    if s and s["from"] is None:s["from"]=self._mark(root,d,"step") or "start"
                    if self._step(root,d,run) is False:continue
                    self._save(root,d);k=self._mark(root,d,d["reason"] or {"plan":"planned","build":"built"}.get(asked,"reviewed"))
                    if s and s["state"]=="done":s["to"]=k
                self._save(root,d)
                self._wanted(root,d,run)
        except Exception as e:  # also a fault of the engine must not leave a task that looks busy
            d.update(state="paused",reason="failed",problem=f"{type(e).__name__}: {e}"[:500] if not isinstance(e,ValueError) else str(e)[:500])
            diagnostics.failure("team.stopped",e,part="agents",task=d["id"])
            with contextlib.suppress(OSError,ValueError):self._log(root,d["id"],"engine","failed",text=d["problem"]);self._save(root,d)
        finally:
            with self.lock:self.active.pop(key,None)
            with contextlib.suppress(OSError,ValueError):self._wanted(root,d,run)
            os.close(fd)
    def _wanted(self,root,d,run):
        """A checkpoint that the person asked for while an agent was answering."""
        if run["mark"]:title,run["mark"]=run["mark"].strip(),None;k=self._mark(root,d,"person","engine",title);self._log(root,d["id"],"person","checkpoint",text=title,checkpoint=k)
    @staticmethod
    def _digest(rows):return hashlib.sha256(json.dumps(sorted([r["path"],r["sha256"]] for r in rows if modbuild.is_source(r["path"]))).encode()).hexdigest()
    def _compile(self,root,d,run):
        """Compile what the builder wrote. Errors go back to it, without a review: another agent would only pay for reading the same. What is missing on this computer is no fault of the builder."""
        from .artifacts import _load
        d["due"]=False;files,whole=self._files(root,d)
        if not d["compile"] or not any(f["path"].lower().endswith(".cs") and modbuild.is_source(f["path"]) for f in files):d["built"]=None;return
        work=f"runs/agents/{d['chats']['build']}";names=[f["path"] for f in files];digest=self._digest([{"path":n,"sha256":stream_hash(_inside(root,f"{work}/{n}")[1])["sha256"]} for n in names if modbuild.is_source(n)]);old=d["built"]
        if old and old["result"]=="ok" and old["digest"]==digest:return
        have={r["id"]:r for r in _load(root)["items"]};dlls=[(p,p.name) for i in d["files"] if i in have and (p:=_inside(root,have[i]["path"])[1]).suffix.lower()==".dll" and p.is_file()]
        place=f"{FOLDER}/{d['id']}/builds/B-{uuid.uuid4().hex[:12]}";out=_inside(root,place)[1];on={"step":d["step"]} if d["step"] else {};b={"digest":digest,"round":d["round"],"step":d["step"],"at":int(time.time()),"count":0,"rows":[],"why":None,"name":None,"folder":None,"sha256":None,"loader":None};run["compiling"]=True
        try:
            if not whole:raise ValueError("The builder made more than 500 files.")
            r=modbuild.in_folder(root,work,names,d["compile"],out,dlls=dlls,stop=lambda:run["stop"].is_set() or self.closing)
        except modbuild.Stopped:d["due"]=True;run["stop"].set();return
        except modbuild.SourceError as e:
            rows=[x[:500] for x in e.found] or [str(e)[:500]];d["built"]={**b,"result":"errors","count":len(rows),"rows":rows[:40]};d["fixes"]+=1
            if d["fixes"]==1:d["before"]=d["text"]
            self._log(root,d["id"],"engine","compile_errors",round=d["round"],count=len(rows),text="\n".join(rows[:40]),**on)
            d.update(next="build",text=f"The C# compiler of the engine stopped at your source. {len(rows)} error{'s' if len(rows)>1 else ''}:\n"+"\n".join("- "+x for x in rows[:40])+(f"\n- and {len(rows)-40} more" if len(rows)>40 else ""))
            if d["fixes"]>MOST_FIXES or old and old["result"]=="errors" and old["digest"]==digest:d.update(state="paused",reason="compile")
            return
        except (OSError,ValueError) as e:
            d["built"]={**b,"result":"none","why":str(e)[:300]+("" if str(e).endswith(".") else ".")};self._log(root,d["id"],"engine","not_compiled",round=d["round"],text=str(e)[:300],**on)
        else:
            dll=out/f"{r['name']}.dll";d["built"]={**b,"result":"ok","count":len(r["warnings"]),"rows":r["warnings"][:20],"name":r["name"],"folder":place,"sha256":stream_hash(dll)["sha256"],"loader":r["loader"] and r["loader"]["name"]}
            self._log(root,d["id"],"engine","compiled",round=d["round"],count=len(r["warnings"]),text="\n".join(r["warnings"][:20]),**on)
            for p in out.parent.iterdir():  # only the engine writes here, and only the newest result is used
                if p.name!=out.name and p.name.startswith("B-") and not is_link(p):shutil.rmtree(p,ignore_errors=True)
        finally:run["compiling"]=False
    def _prove(self,root,d,run):
        """Read the files and run the tests of the builder, before anybody reviews. What fails goes back to it. Without a yes of the person the task waits here, and no agent is asked anything."""
        files,whole=self._files(root,d);names=[f["path"] for f in files];old=d["proof"];d["proof"]=None
        if not files or not whole:return
        work=f"runs/agents/{d['chats']['build']}";on={"step":d["step"]} if d["step"] else {};digest=proof.digest(root,work,names);base={"digest":digest,"round":d["round"],"step":d["step"],"at":int(time.time())}
        if old and old["digest"]==digest and (old["result"]=="passed" or old.get("waived")):d["proof"]=old;return
        if bad:=proof.check(root,work,names):r={"result":"unreadable","rows":[{"name":x,"result":"error","text":""} for x in bad],"files":[],"command":None,"python":None,"code":None,"ms":None,"seconds":None,"output":"","cut":False,"ran":0,"skipped":0,"bad":len(bad)}
        elif not (tests:=proof.tests(names)):return
        elif d["prove"]=="never":d["proof"]={**base,"result":"refused","files":tests,"command":proof.command(tests)};return
        elif d["prove"]=="ask" and d["allowed"]!=digest:
            d["proof"]={**base,"result":"waits","files":tests,"command":proof.command(tests)};d.update(due=True,state="paused",reason="permission");self._log(root,d["id"],"engine","tests_wait",files=[{"path":x} for x in tests],**on);return
        else:
            run["testing"]=True
            try:
                with diagnostics.operation("team.tests",part="agents",task=d["id"],expected=(ValueError,OSError,proof.Stopped)):r=proof.run(root,work,names,stop=lambda:run["stop"].is_set() or self.closing)
            except proof.Stopped:d["due"]=True;run["stop"].set();return
            except (OSError,ValueError) as e:self._log(root,d["id"],"engine","tests_none",text=str(e)[:300],**on);return
            finally:run["testing"]=False
        d["proof"]={**base,**r};said=proof.words(d["proof"]);self._log(root,d["id"],"engine","tested",round=d["round"],result=r["result"],count=r["ran"],bad=r["bad"],code=r["code"],ms=r["ms"],text=said+(f"\n\n{r['output']}" if r["output"] else ""),**on)
        if r["result"] in ("passed","none"):return
        d["fixes"]+=1
        if d["fixes"]==1:d["before"]=d["text"]
        d.update(next="build",text=said)
        if d["fixes"]>MOST_FIXES or old and old["digest"]==digest and old["result"]!="waits":d.update(state="paused",reason="tests")
    def _unreviewed(self,root,d):
        """Nobody but the person looks at the result. It is every file as it is now."""
        d["result"]=self._all(root,d);d["unseen"]=[]
        if d["steps"] and (s:=self._open_step(d)):
            d["approved"].update({f["path"]:f["sha256"] for f in d["result"]});s.update(state="done",ended=int(time.time()),stale=False,rounds=s["rounds"]+1,proof=None)
            self._log(root,d["id"],"engine","step_done",step=s["id"],files=[{"path":f["path"]} for f in d["result"]]);d.update(step=None,next="build",text="",result=[]);return
        if "check" in d["members"]:d["next"]="check";return
        self._ready(root,d)
    def _all(self,root,d):
        files,whole=self._files(root,d);work=self._work_of(root,d)
        if not whole:raise ValueError("The builder made more than 500 files. That is too much for a review")
        return [{"path":f["path"],**{k:h[k] for k in ("size","sha256")}} for f in files for h in (stream_hash(work/f["path"]),)]
    def _pick(self,root,d):
        """The next step of the plan, or the end. False if there is nothing to ask an agent for now."""
        if not d["steps"] or d["final"] or d["next"]!="build" or self._open_step(d):return True
        if ready:=self._ready_steps(d):
            s=ready[0];s.update(state="doing",started=s["started"] or int(time.time()));d.update(step=s["id"],round=1,rounds_allowed=d["limits"]["rounds"],text="",fixes=0);self._save(root,d);return True
        if any(s["state"] in ("todo","failed") for s in d["steps"]):d.update(state="paused",reason="blocked");return False
        d["final"]=True
        if "check" in d["members"]:d.update(next="check",text="All steps were reviewed one by one.",round=1,rounds_allowed=d["limits"]["rounds"]);return True
        self._ready(root,d);return False
    def _ready(self,root,d):
        """The end of the work of the agents. With steps, the result is every file that was approved in one of them and is still the same."""
        if d["steps"]:
            rows=self._all(root,d);d.update(result=[r for r in rows if d["approved"].get(r["path"])==r["sha256"]],unseen=[r["path"] for r in rows if d["approved"].get(r["path"])!=r["sha256"]])
        d.update(state="ready",next="review")
    def _new_chat(self,root,d,role,profile):
        s=self._open_step(d);chat=self.chats.create(root,profile,self._settings(d,role,profile))["id"];self.chats.update(root,chat,title=f"{ {'plan':'Plano','build':'Execução','review':'Revisão','check':'Validação'}[role]}: {d['title']}"[:150]);return chat
    def _settings(self,d,role,profile):
        own=d["models"].get(role,{}) if self._provider(profile)==self._provider(d["members"][role]) else {}  # one step can go to another program
        left=d["limits"]["minutes"]*60-d["used_seconds"];return {"mode":d["mode"] if role=="build" else "assisted","reader":role!="build","minutes":max(1,min(30,math.ceil(left/60))),"steps":200 if role=="build" else 60,"jobs":d["jobs"] if role=="build" else [],"web":d.get("web","ask"),"model":None,"effort":None,**own}
    def _stamps(self,root,d):
        """Name, size and time of each file of the builder, or None while that cannot be read."""
        work=self._work_of(root,d);out=[]
        try:
            for f in self._files(root,d)[0]:s=(work/f["path"]).stat();out.append((f["path"],s.st_size,s.st_mtime_ns))
        except OSError:return None
        return sorted(out)
    def _live(self,root,d,was):
        """While the builder works: keep what lies in its folder when nothing there has moved for a while. It is no approved state, and the next look comes later the more there were."""
        now=time.monotonic()
        if now<was["next"]:return
        was["next"]=now+LIVE["look"];s=self._stamps(root,d)
        if s!=was["seen"]:was.update(seen=s,since=now);return
        if not s or s==was["kept"] or now-was["since"]<LIVE["quiet"] or now-was["at"]<LIVE["every"]*2**min(was["n"]//10,5):return
        try:files,whole=self._files(root,d);k=checkpoints.save(root,d["id"],{**d,"cut":True},self._work_of(root,d),files,why="live",whole=whole)
        except (FileNotFoundError,PermissionError):return  # the agent moved or holds a file just now: no fault, the next look tries again
        except (OSError,ValueError) as e:
            if not was["told"] and "changed while" not in str(e):was["told"]=True;self._unsaved(root,d,e);self._save(root,d)
            return
        was.update(at=time.monotonic(),n=was["n"]+1,kept=s);d["saved"]={"at":k["at"],"why":"live","error":None};self._save(root,d)
    def _unsaved(self,root,d,e):
        d["saved"]={**(d["saved"] or {"at":None,"why":None}),"error":str(e)[:300],"failed":int(time.time())}
        with contextlib.suppress(OSError,ValueError):self._log(root,d["id"],"engine","no_checkpoint",text=str(e)[:300])
    def _step(self,root,d,run):
        role=d["next"];s=None if d["final"] or role=="plan" else self._open_step(d);profile=self._who(d);provider=self._provider(profile);chat=d["chats"].get(role);files=[]
        if role=="build" and chat and (d["fresh"] or (d["builder"] or d["members"]["build"])!=profile):
            new=self._new_chat(root,d,role,profile);self._bring(root,chat,new);self._retire(d,role,"handover");d["chats"][role]=chat=new;d.update(fresh=False,handover=new);d["told"].pop(role,None);self._save(root,d);files=d["files"]
        elif chat is None:chat=self._new_chat(root,d,role,profile);d["chats"][role]=chat;d["fresh"]=False;self._save(root,d);files=d["files"]
        else:self.chats.update(root,chat,settings=self._settings(d,role,profile))
        if role=="build":d["builder"]=profile
        handed=[];same=[];known=d["approved"] if s else {}
        if role in ("review","check"):
            handed,d["result"],d["unseen"]=self._hand(root,d["chats"]["build"],*((known,same) if s else ()))
            if role=="check" and d["steps"]:d["unseen"]=[x for x in d["unseen"] if not self._approved(root,d,x)]
            if d["unseen"] and not handed and not same:raise ValueError("No file of the builder can be reviewed: they are not text, or too large together. First: "+d["unseen"][0])
        elif role=="build":
            if d["handover"] and provider=="codex":handed=self._hand(root,chat)[0]  # without commands it has no tool to read them
            for r in d["join"]:
                with contextlib.suppress(OSError,ValueError):
                    o=self._load(root,r["team"]);q=_inside(root,f"runs/agents/{o['chats']['build']}/{r['path']}")[1]
                    if _is_text(q) and q.stat().st_size<=MOST_TEXT:handed.append((f"{r['path']} (version of the other task)",q,r["sha256"]))
            if d["join"] and not handed:raise ValueError("The other version is not text or has changed. Join them by hand, or keep both")
        run["chat"]=chat;began=time.time()
        if run["stop"].is_set() or run["pause"].is_set():return False
        self._log(root,d["id"],"engine","step",role=role,round=d["round"],provider=provider,chat=chat,step=s and s["id"],files=[{k:f[k] for k in ("path","size","sha256")} for f in d["result"]] if role in ("review","check") else [])
        fresh=d["told"].get(role)!=chat;moved=bool(d["handover"]) and role=="build"
        # What this conversation has read already is not sent again. In doubt it is: after a cut answer, in another session, or when its window is rather full and the program may have shortened it.
        had=d["shown"].get(role) or {};has=not fresh and not d["cut"] and had.get("chat")==chat and had["memory"]==self._memory(root,chat) and not had["full"];again=has and had["about"]==_about(d);less=None;given={n:h for n,_,h in handed};fresh=fresh or bool(had.get("full"))
        if has and role in ("review","check") and handed:handed,less=self._lessen(root,d,handed,had["files"])
        if d["join"] and role=="build":text="\n\n".join([*([brief(d,self._files(root,d)[0])] if fresh else []),"Another task of this project made its own version of files that you made too. The other versions are below. Join both in your folder: keep what each of them needs, and say what you had to decide.\n"+"\n".join("- "+r["path"] for r in d["join"]),_REPORT])
        elif s:text=step_words(role,d,s,d["text"],handed,same,self._files(root,d)[0],fresh,moved,less)
        else:text=words(role,d,d["text"],handed,again,less);text+="\n\nYou go on with the work of another agent. Its files lie in your folder now. Check them before you build on them." if moved and self._files(root,d)[0] else ""
        if role=="build" and fresh and d["compile"]:text+="\n\n"+_COMPILES
        if role=="build" and fresh:text+="\n\n"+_PROVES
        if role in ("review","check") and (x:=proof_words(d,[f["path"] for f in self._files(root,d)[0]])):text+="\n\n"+x
        if role in ("review","check") and d["built"]:text+="\n\n"+built_words(d["built"])
        if d["remark"] and role=="build":text+=f"\n\nRemark of the person:\n{d['remark']}"
        if d["cut"] and not fresh:text=_CUT+"\n\n"+text
        if role in ("review","check") and d["unseen"]:text+="\n\nFiles that you cannot see, because they are not text or too large. They are not part of your approval:\n"+"\n".join("- "+x for x in d["unseen"][:50])
        r=self.chats.send(root,chat,text,files,handed=handed,about={"task":d["id"],"phase":"fix" if role=="build" and not fresh else role})
        if r["status"]!="started":d.update(state="paused",reason="consent");return
        first=r["first"];turn=self.chats.runs.get((str(root),chat))
        if run["stop"].is_set():self._halt(root,run)  # it was pressed while the program started
        was={"next":0,"seen":self._stamps(root,d) if role=="build" else None,"since":time.monotonic(),"at":time.monotonic(),"n":0,"told":False};was["kept"]=was["seen"]
        while turn is not None:
            with turn.change:
                if turn.over:break
                turn.change.wait(1)
            if role=="build":self._live(root,d,was)
        run["chat"]=None;spent=max(1,round(time.time()-began-(turn.waited if turn is not None else 0)));d["used_seconds"]+=spent;rows=[e for e in self.chats.show(root,chat,since=first-1)["events"]];end=next((e for e in reversed(rows) if e["kind"]=="end"),{"state":"failed","text":"No end was recorded"})
        if s:s["seconds"]+=spent
        d["used_tokens"]+=sum(budget.fresh({k:budget._count(e.get(k)) for k in ("input","cached","output")}) for e in rows if e["kind"]=="tokens")
        if met:=next((e.get("model") for e in reversed(rows) if e["kind"]=="session" and e.get("model")),None):d["met"][role]=met
        if role=="build":self._made(root,d)
        said=[e["text"] for e in rows if e["kind"]=="message" and not e.get("part")];text="\n\n".join(said).strip();who=f"{provider}:{role}";on={"step":s["id"]} if s else {}
        if end["state"]!="done":
            why="stopped" if run["stop"].is_set() else end["state"];self._log(root,d["id"],who,"ended",role=role,round=d["round"],state=end["state"],text=str(end.get("text") or "")[:500],**on);d.update(state="paused",reason=why,problem=str(end.get("text") or "")[:500] or None,cut=True)
            if why=="limit":d["quota"]=self._near({**d,"quota_ok":[]},profile)
            return
        d["cut"]=False;d["told"][role]=chat
        told=again or not s and not (role=="build" and d["join"]) or fresh and len(d["plan"] or "")<=8000  # the task and the whole plan were in it. brief() cuts a long plan
        d["shown"][role]={"chat":chat,"memory":self._memory(root,chat),"about":_about(d) if told else had.get("about") if has else None,"files":{**(had["files"] if has else {}),**given},"full":any(budget._count(e.get("largest"))>0.6*(budget._count(e.get("window")) or 200_000) for e in rows if e["kind"]=="tokens")}
        if role=="build":
            d.update(handover=None,remark="")
            for r in d["join"]:d["joined"][f"{r['team']}/{r['path']}"]=r["sha256"]
            d["join"]=[]
        found=dict.fromkeys(notes.propose(root,text,by=provider,source=d["id"]));about={"role":role,"round":d["round"],"text":text[:20000],"notes":len(found),**on}
        d["tests"]=[*d["tests"],*({"step":s and s["id"],"round":d["round"],"by":provider,"role":role,"result":a.lower(),"text":b[:300],"at":int(time.time())} for a,b in _TEST.findall(text)[:40])][-MOST_TESTS:]
        if role=="plan":
            if not text:raise ValueError("The planner gave no plan")
            self._log(root,d["id"],who,"plan",**about);d.update(state="plan_ready",plan=text[:40000],text="");return
        if role=="build":
            for n,state,why in _PARTS.findall(text) if s else []:
                if 0<int(n)<=len(s["parts"]):s["parts"][int(n)-1].update(state="told" if state.lower()=="done" else "open",why=why[:300])
            self._log(root,d["id"],who,"built",**about);d.update(next="review",text=text[-20000:],due=True,built=d["built"] if d["compile"] else None);return
        v=verdict(said[-1] if said else "");self._log(root,d["id"],who,"verdict",verdict=v,**about)
        if v=="unclear":d.update(state="paused",reason="unclear");return
        if v=="blocked":d.update(state="paused",reason="evidence");return
        if v=="changes":
            same=json.dumps([role,sorted([f["path"],f["sha256"]] for f in d["result"])]);stuck=bool(d["result"]) and d["judged"]==same;d["judged"]=same
            d.update(next="build",round=d["round"]+1,text=text[-20000:],result=[],unseen=[],fixes=0)
            if s:s["rounds"]+=1
            if stuck and not self._over(d):d.update(state="paused",reason="stuck")  # the builder changed nothing, and the reviewer still wants changes: another round would only repeat it
            return
        self._approve(root,d,provider,profile,chat)
    def _approve(self,root,d,provider,profile,chat,waived=False):
        # What was approved is what was handed out. If the folder looks different now, the approval is worth nothing.
        role=d["next"];s=None if d["final"] else self._open_step(d);known=d["approved"] if s else {}
        if [f for f in self._hand(root,d["chats"]["build"],*((known,) if s else ()))[1]]!=d["result"]:d.update(state="paused",reason="changed",next="review");return
        if d["steps"]:d["approved"].update({f["path"]:f["sha256"] for f in d["result"]})
        if s:
            s.update(state="done",ended=int(time.time()),stale=False,rounds=s["rounds"]+1,proof={"by":provider,"account":profile,"round":d["round"],"chat":chat,"files":[f["path"] for f in d["result"]],"unseen":list(d["unseen"]),**({"waived":True} if waived else {})})
            for x in s["parts"]:
                if x["state"]=="told":x["state"]="done"
            self._log(root,d["id"],"engine","step_done",step=s["id"],files=[{"path":f["path"]} for f in d["result"]]);d.update(step=None,next="build",text="",result=[],unseen=[]);return
        if role=="review" and "check" in d["members"]:d["next"]="check";return
        self._ready(root,d)
    def _approved(self,root,d,path):return d["approved"].get(path)==stream_hash(self._work_of(root,d)/path)["sha256"]
    def _made(self,root,d):
        """What the builder has in its folder now, with the time when each content was first seen."""
        files,_=self._files(root,d);work=self._work_of(root,d);now=round(time.time(),3);new={}
        for f in files:
            sha=stream_hash(work/f["path"])["sha256"];old=d["made"].get(f["path"]);new[f["path"]]={"sha256":sha,"at":old["at"] if old else now}
        d["made"]=new
    def _bring(self,root,old,new):
        """The files of one conversation into the folder of another, which is new. The older folder stays."""
        got=self.chats.files(root,old)
        if got["more"]:raise ValueError("The builder made more than 500 files. That is too much to hand over")
        work=_inside(root,f"runs/agents/{new}")[1];stores._make(root,work)
        for f in got["files"]:
            p=_inside(root,f"runs/agents/{old}/{f['path']}")[1];to=_inside(root,f"runs/agents/{new}/{f['path']}")[1];stores._make(root,to.parent);_copy(p,to,stream_hash(p)["sha256"])
    def _memory(self,root,chat):
        """A mark of the session in which the program remembers this conversation. The state of a task never holds the session itself."""
        return digest_object({"session":self.chats._load(root,chat)["session"]})[:16]
    def _lessen(self,root,d,handed,seen):
        """Of the files for a reviewer, what its conversation does not have yet: (what to send, how it is sent). The old version comes from the checkpoints; without it, the file goes whole."""
        there={f["path"] for f in self._files(root,d)[0]};out=[];less={"whole":[],"changed":[],"same":[],"gone":sorted(set(seen)-there)}
        for name,p,sha in handed:
            old=seen.get(name)
            if old==sha:less["same"].append(name);continue
            change=None
            if old:
                with contextlib.suppress(OSError,ValueError):
                    before=checkpoints._object(root,d["id"],old)
                    if stream_hash(before)["sha256"]==old and not (r:=checkpoints.diff(before,p,name))["cut"]:change=r["text"]
            if change and len(change.encode())<p.stat().st_size/2:less["changed"].append(name);out.append((name,p,sha,change))
            else:less["whole"].append(name);out.append((name,p,sha))
        return out,less if less["same"] or less["changed"] or less["gone"] else None
    def _hand(self,root,chat,known={},same=None):
        """Files of the builder: (what to copy, the list with SHA-256, names that a reviewer does not see)."""
        got=self.chats.files(root,chat);handed=[];rows=[];unseen=[];size=0
        if got["more"]:raise ValueError("The builder made more than 500 files. That is too much for a review")
        for f in got["files"]:
            p=_inside(root,f"runs/agents/{chat}/{f['path']}")[1]
            if f["path"] in known and stream_hash(p)["sha256"]==known[f["path"]]:
                if same is not None:same.append(f["path"])
                continue
            if len(rows)>=MOST_FILES or size+f["size"]>MOST_TEXT or not _is_text(p):unseen.append(f["path"]);continue
            h=stream_hash(p);size+=h["size"];rows.append({"path":f["path"],"size":h["size"],"sha256":h["sha256"]});handed.append((f["path"],p,h["sha256"]))
        return handed,rows,unseen
