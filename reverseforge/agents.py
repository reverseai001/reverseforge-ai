"""Claude Code, Codex and Antigravity (antigravity.py), started as the programs that their makers publish and that the person installed.

What this module does not do is as important: it never reads, stores or passes on a sign-in. Each program keeps its own.
Variables that could switch a program to a paid API key are not passed to it, and a turn starts only if the program itself
says that it is signed in with a subscription. See docs/AGENTS_STUDIO.md for the sources and the limits.
"""
import base64
import hmac
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from queue import Empty,Queue as Inbox
from . import __version__,agent_gate,budget,projects,stores,winjob
from .evidence import load_object,patient
from .largefiles import MIB
from datetime import datetime

PROVIDERS={"claude":"Claude Code","codex":"Codex","agy":"Antigravity"}
ONE_ONLY=("agy",)  # its terms forbid to pool accounts, and where it keeps its sign-in is not documented, so two could mix
MODES=("chat","assisted","autonomous")
EFFORT=re.compile("[a-z]{2,12}")
MODEL=re.compile(r"[A-Za-z0-9][A-Za-z0-9._:\[\]-]{0,99}")
READING=("projects","state","files","jobs","results","log","workers","search","show","neighbors","notes","game","game_files","file_text")  # tools of our MCP server that only read
USAGE_PAGE={"claude":"https://claude.ai/settings/usage","codex":"https://chatgpt.com/codex/settings/usage","agy":"https://antigravity.google/docs/plans/"}
CLAUDE_EFFORT=("low","medium","high","xhigh","max")  # documented; which ones work depends on the model
CLAUDE_MODELS=("sonnet","opus","haiku","fable")  # documented aliases for the newest model of each family
CLAUDE_FLAGS=("--output-format","--input-format","--include-partial-messages","--restricted","--strict-mcp-config","--mcp-config","--permission-prompts","--permission-mode","--tools","--allowedTools","--session-id","--resume","--model","--effort")
MOST_LINE=32*MIB
MOST_ASKED=200_000  # characters of one question; a person cannot look at more, so more is refused
MOST_ASKED_LINES=5_000
# Characters that a window does not show, or that change the order of what it shows. In a question they are written out.
_HIDDEN=re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u00ad\u061c\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufe00-\ufe0f\ufeff\U000e0000-\U000e0fff]|\r(?!\n)")

class Unavailable(ValueError):
    """The program is not installed, too old, or not signed in as needed. code: missing, old, signed_out, not_subscription, protocol, or storage if the answer cannot be saved."""
    def __init__(self,code,message):super().__init__(message);self.code=code

# ---- the installed programs

def find(provider):
    """How to start the installed program, as a list, or None. A .cmd file is never used: cmd.exe would read our arguments again."""
    places=[shutil.which(provider)];h=Path.home();nt=os.name=="nt"
    if provider in ("claude","agy"):places.append(h/".local/bin"/(provider+(".exe" if nt else "")))
    # Where the makers install on Windows. A Studio that was open before does not have the new PATH.
    if nt and provider=="codex" and os.environ.get("LOCALAPPDATA"):places.append(Path(os.environ["LOCALAPPDATA"])/"Programs/OpenAI/Codex/bin/codex.exe")
    if nt and provider=="agy" and os.environ.get("LOCALAPPDATA"):places.append(Path(os.environ["LOCALAPPDATA"])/"agy/bin/agy.exe")
    if nt and provider!="agy" and os.environ.get("APPDATA"):places.append(Path(os.environ["APPDATA"])/"npm"/(provider+".cmd"))
    for p in places:
        if not p or not Path(p).is_file():continue
        p=Path(p)
        if not nt or p.suffix.lower()==".exe":return [str(p)]
        if provider=="agy":continue
        base=p.parent/"node_modules";package=base/("@anthropic-ai/claude-code" if provider=="claude" else "@openai/codex")
        if provider=="claude" and (package/"bin/claude.exe").is_file():return [str(package/"bin/claude.exe")]
        node=p.parent/"node.exe";node=str(node) if node.is_file() else shutil.which("node.exe");script=package/("cli.js" if provider=="claude" else "bin/codex.js")
        if node and script.is_file():return [node,str(script)]
    return None

_SECRET=re.compile(r"(?i)^(ANTHROPIC|CLAUDE|OPENAI|CODEX|CHATGPT|AWS|AZURE|GOOGLE|GEMINI|VERTEX|CLOUD_ML|AGY_|ANTIGRAVITY|REVERSEFORGE_SECRETS)|(API_?KEY|TOKEN|SECRET|PASSWORD|CREDENTIALS?)($|_)")
def clean_env(profile):
    """The environment of this process without keys, tokens and settings of the programs."""
    e={k:v for k,v in os.environ.items() if not _SECRET.search(k)}
    if profile["folder"]:e["CLAUDE_CONFIG_DIR" if profile["provider"]=="claude" else "CODEX_HOME"]=profile["folder"]
    return e

def _spawn(args,env,cwd,group=True,**kw):
    """group: what the program starts belongs to it and ends with it. Not for a sign-in, which may open the browser of the person."""
    kw={"env":env,"cwd":cwd,"stdin":subprocess.PIPE,"stdout":subprocess.PIPE,"close_fds":True,**kw}
    if os.name!="nt":p=subprocess.Popen(args,start_new_session=True,**kw);p.alone=not group;return p
    kw["creationflags"]=subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_NO_WINDOW
    if not group:p=subprocess.Popen(args,**kw);p.alone=True;return p
    job=winjob.Job()
    try:p=job.start(args,**kw)
    except BaseException:job.close();raise
    p.job=job;return p

def _kill(p):
    """The signal alone, also to what the program started. It does not wait, so it can free somebody who waits for the program."""
    try:
        if job:=getattr(p,"job",None):job.kill()
        elif p.poll() is not None:return
        elif getattr(p,"alone",False):p.kill()
        elif os.name=="nt":subprocess.run(["taskkill","/PID",str(p.pid),"/T","/F"],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
        else:os.killpg(p.pid,signal.SIGKILL)
    except OSError:pass

def _end(p,gentle=3):
    """End the program and everything it started, also if the program itself has ended already. All of it has ended when this returns."""
    alone=getattr(p,"alone",False)  # then only the program itself
    if p.poll() is None and os.name!="nt" and gentle:
        try:(os.kill if alone else os.killpg)(p.pid,signal.SIGINT);p.wait(gentle)
        except (OSError,subprocess.TimeoutExpired):pass
    if os.name=="nt" or alone:_kill(p)
    else:
        try:os.killpg(p.pid,signal.SIGKILL)  # also what it left behind
        except OSError:pass
    try:p.wait(10)
    except subprocess.TimeoutExpired:p.kill();p.wait()
    if job:=getattr(p,"job",None):job.end()
    if os.name!="nt" and not alone:
        for _ in range(100):  # the others got the signal too; they are gone when the group is
            try:os.killpg(p.pid,0)
            except OSError:break
            time.sleep(0.02)
    for s in (p.stdin,p.stdout):
        try:s.close()
        except (OSError,ValueError):pass

def _ask(args,profile,timeout=30,errors=subprocess.DEVNULL):
    r=subprocess.run(args,env=clean_env(profile),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=errors,timeout=timeout,**({"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {}))
    return r.returncode,r.stdout[:MIB].decode("utf-8","replace")

_seen={}
def program(provider):
    """The program with its version. Checks once per file whether it has everything that is used here."""
    cmd=find(provider)
    if cmd is None:raise Unavailable("missing",PROVIDERS[provider]+" is not installed on this computer")
    key=(*cmd,*(os.stat(x).st_mtime_ns for x in cmd if Path(x).is_file()))
    if key not in _seen:
        blank={"provider":provider,"folder":None};version=re.search(r"\d+\.\d+\.\d+",_ask([*cmd,"--version"],blank)[1]);text=_ask([*cmd,*(["acp"] if provider=="agy" else []),"--help"],blank,errors=subprocess.STDOUT)[1];need=CLAUDE_FLAGS if provider=="claude" else antigravity.FLAGS if provider=="agy" else ()
        lost=[f for f in need if not re.search(re.escape(f)+r"(?![\w-])",text)] if need else [] if "app-server" in text else ["app-server"]
        _seen[key]=(version[0] if version else "?",lost)
    version,lost=_seen[key]
    if lost:raise Unavailable("old",f"{PROVIDERS[provider]} {version} is too old or changed: {', '.join(lost)} is missing. Update it")
    return {"command":cmd,"version":version}

# ---- profiles: which sign-in a conversation uses. The person changes it by hand, never this program

class Profiles:
    """The sign-in that each program has already, and more folders for more accounts of the same person."""
    def __init__(self,folder=None):
        from .studio import home
        self.base=Path(folder or home())/"agents";self.path=self.base/"profiles.json";self.lock=threading.RLock()
    def _more(self):
        if not self.path.exists():return []
        d=load_object(self.path,MIB);rows=d.get("profiles")
        if set(d)!={"schema_version","profiles"} or d["schema_version"]!=1 or not isinstance(rows,list) or len(rows)>20 or any(not isinstance(r,dict) or set(r)!={"id","provider","name"} or r["provider"] not in PROVIDERS or not isinstance(r["name"],str) or not re.fullmatch("P-[0-9a-f]{12}",str(r["id"])) for r in rows):raise ValueError("The list of accounts is damaged: "+str(self.path))
        return rows
    def list(self):
        with self.lock:own=self._names();return [*({"id":p,"provider":p,"name":own.get(p,PROVIDERS[p]),"folder":None} for p in PROVIDERS),*({**r,"folder":str(self.base/r["id"])} for r in self._more())]
    def get(self,ident):
        for r in self.list():
            if r["id"]==ident:return r
        raise ValueError("Unknown account")
    def _change(self,f):
        self.base.mkdir(parents=True,exist_ok=True);base=self.base.resolve()
        with self.lock,projects._lock(base):
            rows=f(self._more())
            if len(rows)>20:raise ValueError("Too many accounts")
            stores._write(base,base/self.path.name,{"schema_version":1,"profiles":rows})
    def add(self,provider,name):
        if provider not in PROVIDERS:raise ValueError("Unknown provider")
        if provider in ONE_ONLY:raise ValueError(f"The Studio uses one account of {PROVIDERS[provider]}")
        i="P-"+uuid.uuid4().hex[:12]
        def f(rows):(self.base/i).mkdir(mode=0o700);return [*rows,{"id":i,"provider":provider,"name":name}]
        self._change(f);return self.get(i)
    # The names of the two main accounts are in a file of their own: an older Studio still reads profiles.json, and only misses the names.
    def _names(self):
        p=self.base/"names.json"
        try:d=load_object(p,MIB) if p.exists() else {}
        except (OSError,ValueError):return {}
        return {k:v for k,v in d.items() if k in PROVIDERS and isinstance(v,str) and 0<len(v)<=60}
    def rename(self,ident,name):
        """Only the name that the person sees. The ID, the sign-in, the folder and everything that refers to the account stay."""
        name=" ".join(name.split());r=self.get(ident)
        if not name:raise ValueError("Write a name for the account")
        if any(x["id"]!=ident and x["name"].casefold()==name.casefold() for x in self.list()):raise ValueError("Another account has this name already")
        if r["folder"]:self._change(lambda rows:[{**x,"name":name} if x["id"]==ident else x for x in rows])
        else:
            self.base.mkdir(parents=True,exist_ok=True);base=self.base.resolve()
            with self.lock,projects._lock(base):
                d=self._names();d.pop(ident,None)
                if name!=PROVIDERS[ident]:d[ident]=name
                stores._write(base,base/"names.json",d)
        return self.get(ident)
    def forget(self,ident):
        """Only the entry goes. The folder with settings and conversations of the program stays."""
        r=self.get(ident)
        if not r["folder"]:raise ValueError("This is the sign-in of the installed program. Sign out instead")
        self._change(lambda rows:[x for x in rows if x["id"]!=ident]);return {"forgotten":ident,"kept_folder":r["folder"]}

    # An account must stay the same while an answer is written, also when two windows of the Studio are open. Each answer holds one
    # of a few lock files, and a sign-in, a sign-out or a removal holds all of them. The system frees them when a program ends.
    PLACES=8
    def _hold(self,ident,every):
        folder=self.base/"locks";folder.mkdir(parents=True,exist_ok=True);held=[]
        for n in range(self.PLACES):
            fd=projects.open_lock(folder/f"{self.get(ident)['id']}-{n}.lock")
            if projects.lock_file(fd,wait=False):
                held.append(fd)
                if not every:return held
            else:
                os.close(fd)
                if every:self.release(held);return None
        return held or None
    def for_turn(self,ident):
        """For one answer. Give it back with release."""
        if (h:=self._hold(ident,False)) is None:raise ValueError("This account is signing in or out now. Wait until that is done")
        return h
    def for_change(self,ident):
        """For a change of who is signed in."""
        if (h:=self._hold(ident,True)) is None:raise ValueError("This account is answering now, or another window changes it. Stop that first")
        return h
    # A mark on the disk that changes whenever somebody may have signed in or out in the Studio, so that every window sees it.
    def mark(self,ident):
        p=self.base/"marks"/ident
        try:return patient(p.read_text,"ascii")[:64]
        except FileNotFoundError:return ""
    def new_mark(self,ident):
        """Only for who holds the account for a change."""
        folder=self.base/"marks";folder.mkdir(parents=True,exist_ok=True);folder=folder.resolve();stores._write(folder,folder/ident,uuid.uuid4().hex)
    @staticmethod
    def release(held):
        while held:os.close(held.pop())

# ---- Codex: the app server, JSON lines without the jsonrpc field

class Server:
    """One `codex app-server` over standard input and output."""
    name="Codex";extra={}
    def __init__(self,profile,own=lambda p:None,**kw):
        Path(profile["folder"] or ".").mkdir(parents=True,exist_ok=True);self._begin(profile,[*program("codex")["command"],"app-server"],None,own,**kw)
        try:self.about=self.call("initialize",clientInfo={"name":"reverseforge_studio","title":"ReverseForge Studio","version":__version__});self.tell("initialized")
        except BaseException:self.close();raise
    def _begin(self,profile,args,cwd,own,**kw):
        self.profile=profile;self.n=0;self.lock=threading.Lock();self.waiting={};self.inbox=Inbox();self.closed=False;self.p=_spawn(args,clean_env(profile),cwd,stderr=subprocess.DEVNULL,**kw);own(self.p);threading.Thread(target=self._read,daemon=True).start()
    def __enter__(self):return self
    def __exit__(self,*_):self.close()
    def close(self):_end(self.p,0)
    def _read(self):
        try:
            while line:=self.p.stdout.readline(MOST_LINE):
                try:m=json.loads(line)
                except ValueError:continue
                if not isinstance(m,dict):continue
                if "method" in m:self.inbox.put(m)
                elif (w:=self.waiting.pop(m.get("id"),None)) is not None:w.put(m)
        except (OSError,ValueError):pass
        self.closed=True;self.inbox.put(None)
        for w in list(self.waiting.values()):w.put(None)
    def _send(self,m):
        data=(json.dumps({**self.extra,**m},ensure_ascii=False)+"\n").encode()
        try:
            with self.lock:self.p.stdin.write(data);self.p.stdin.flush()
        except (OSError,ValueError):raise Unavailable("protocol",self.name+" ended") from None
    def tell(self,method,**params):self._send({"method":method,**({"params":params} if params else {})})
    def reply(self,ident,result=None,refuse=None):self._send({"id":ident,**({"error":{"code":-32601,"message":refuse}} if refuse else {"result":result})})
    def post(self,method,**params):
        """A request whose answer does not matter. Codex may still ask something in between, so nothing waits here."""
        with self.lock:self.n+=1;i=self.n
        self._send({"id":i,"method":method,"params":params})
    def call(self,method,timeout=30,**params):
        for pause in (0.5,1.5,None):
            with self.lock:self.n+=1;i=self.n
            w=self.waiting[i]=Inbox()
            if self.closed:raise Unavailable("protocol",self.name+" ended")
            self._send({"id":i,"method":method,"params":params})
            try:m=w.get(timeout=timeout)
            except Empty:self.waiting.pop(i,None);raise Unavailable("protocol",f"{self.name} did not answer {method}") from None
            if m is None:raise Unavailable("protocol",self.name+" ended")
            if "error" not in m:return m.get("result") if isinstance(m.get("result"),dict) else {}
            e=m["error"] if isinstance(m["error"],dict) else {}
            if e.get("code")!=-32001 or pause is None:x=Unavailable("protocol",f"{self.name} refused {method}: {str(e.get('message'))[:300]}");x.rpc=e;raise x
            time.sleep(pause)  # it said that it is busy

# ---- who is signed in, models, usage

def _mark(*names):
    """Tells two identities apart without keeping a name: a keyed hash, and the key never leaves this computer. None if the program gave no name."""
    names=[n for n in names if isinstance(n,str) and n]
    if not names:return None
    from .studio import home
    p=Path(home())/"agents/identity.key";p.parent.mkdir(parents=True,exist_ok=True)
    try:
        fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,"O_BINARY",0),0o600)
        with os.fdopen(fd,"wb") as f:f.write(os.urandom(32))
    except FileExistsError:pass
    for _ in range(50):  # another window may just be writing it
        if len(key:=p.read_bytes())==32:return hmac.new(key,"\0".join(names).encode(),"sha256").hexdigest()[:24]
        time.sleep(0.02)
    return None

def account(profile):
    """What the program itself says about its sign-in. No name of the account leaves this function."""
    if profile["provider"]=="claude":
        cmd=program("claude")["command"];code,text=_ask([*cmd,"auth","status"],profile)
        try:d=json.loads(text)
        except ValueError:raise Unavailable("protocol","Claude Code gave an unknown answer about its sign-in") from None
        way=d.get("authMethod") if isinstance(d,dict) else None;state="signed_out" if code or not d.get("loggedIn") else "subscription" if way=="claude.ai" else "other"
        plan=d.get("subscriptionType");return {"state":state,"method":str(way)[:40] if state!="signed_out" else None,"plan":plan if isinstance(plan,str) and len(plan)<40 else None,"who":_mark(d.get("email"),d.get("orgId")) if state!="signed_out" else None}
    if profile["provider"]=="agy":return antigravity.account(profile)
    with Server(profile) as s:return _codex_account(s)

def _codex_account(s):
    a=s.call("account/read",refreshToken=False).get("account")
    if not isinstance(a,dict):return {"state":"signed_out","method":None,"plan":None,"who":None}
    return {"state":"subscription" if a.get("type")=="chatgpt" else "other","method":str(a.get("type"))[:40],"plan":a.get("planType") if isinstance(a.get("planType"),str) else None,"who":_mark(a.get("email"))}

def _need(a,provider):
    if a["state"]=="signed_out":raise Unavailable("signed_out",f"Sign in to {PROVIDERS[provider]} first")
    if a["state"]!="subscription":raise Unavailable("not_subscription",f"{PROVIDERS[provider]} is signed in with {a['method']}, which can cost money for each use. Sign in with your subscription")

def options(profile):
    """Models and levels of effort. Codex lists its own; Claude Code documents names for the newest ones."""
    if profile["provider"]=="claude":return {"source":"documentation","models":[{"id":m,"name":m.capitalize(),"default":False,"efforts":list(CLAUDE_EFFORT)} for m in CLAUDE_MODELS]}
    if profile["provider"]=="agy":return antigravity.options(profile)
    out=[];cursor=None
    with Server(profile) as s:
        for _ in range(10):
            r=s.call("model/list",**({"cursor":cursor} if cursor else {}))
            for m in r.get("data") or []:
                if m.get("hidden") or not MODEL.fullmatch(str(m.get("model"))):continue
                out.append({"id":m["model"],"name":str(m.get("displayName") or m["model"])[:80],"default":bool(m.get("isDefault")),"efforts":[x["reasoningEffort"] for x in m.get("supportedReasoningEfforts") or [] if EFFORT.fullmatch(str(x.get("reasoningEffort")))]})
            cursor=r.get("nextCursor")
            if not cursor:break
    return {"source":"program","models":out}

def _window(w,name=None):
    if not isinstance(w,dict) or type(w.get("usedPercent")) not in (int,float):return None
    whole=lambda v:v if type(v) is int and v>0 else None
    return {"name":name,"used_percent":w["usedPercent"],"minutes":whole(w.get("windowDurationMins")),"resets_at":whole(w.get("resetsAt"))}

def codex_limits(r):
    """account/rateLimits/read as rows. Nothing is computed: a window that Codex does not tell is not there."""
    by=r.get("rateLimitsByLimitId");groups=list(by.values()) if isinstance(by,dict) and by else [r.get("rateLimits")];rows=[];plan=None;reached=False
    for g in groups:
        if not isinstance(g,dict):continue
        plan=plan or (g.get("planType") if isinstance(g.get("planType"),str) else None);hit=bool(g.get("rateLimitReachedType"));reached=reached or hit;name=g.get("limitName") if isinstance(g.get("limitName"),str) else None
        new=[w for k in ("primary","secondary") if (w:=_window(g.get(k),name))];full=[w for w in new if w["used_percent"]>=100] or new
        if hit:
            for w in full:w["reached"]=True
        rows+=new
    return {"windows":rows,"plan":plan,"reached":reached}

def current(u,now=None):
    """Whether a limit is reached now. A window that has started again since then does not count."""
    now=time.time() if now is None else now;return {**u,"reached":any(w.get("reached") is True and not (w.get("resets_at") and w["resets_at"]<=now) for w in u["windows"])}

def usage(profile,seen=None):
    """Official numbers only. Claude Code has no documented question for them outside of its own window, so there it is what the last turn told, if anything."""
    base={"provider":profile["provider"],"profile":profile["id"],"page":USAGE_PAGE[profile["provider"]]}
    if profile["provider"]!="codex":return {**base,**(seen or {"windows":[],"plan":None,"reached":False,"observed_at":None}),"source":"last_turn" if seen else "none"}
    with Server(profile) as s:a=_codex_account(s);_need(a,"codex");return {**base,"who":a["who"],**codex_limits(s.call("account/rateLimits/read")),"observed_at":int(time.time()),"source":"account/rateLimits/read"}

# "/usage" as the only message is a documented question since Claude Code 2.1.273: the program answers it itself, with zero turns
# and zero tokens, and adds the numbers as usage_report. An older one might send the word to a model, so it is never asked.
USAGE_SINCE=(2,1,273);USAGE_ASK="/usage"
def claude_report(r):
    """usage_report of Claude Code as rows. Its kinds are the ones of the service: what is not known here keeps its own name."""
    limits=r.get("rate_limits");limits=limits if isinstance(limits,dict) else {};rows=limits.get("limits")
    if not isinstance(rows,list):raise ValueError("Claude Code could not get the limits of the plan now")
    out=[]
    for x in rows[:50]:
        if not isinstance(x,dict) or type(x.get("percent")) not in (int,float):continue
        kind=str(x.get("kind"))[:60];scope=x.get("scope") if isinstance(x.get("scope"),dict) else {};of=next((str(v["display_name"])[:60] for v in (scope.get("model"),scope.get("surface")) if isinstance(v,dict) and v.get("display_name")),None)
        minutes=300 if kind=="session" else 10080 if kind.startswith("weekly") else None
        try:end=int(datetime.fromisoformat(x["resets_at"]).timestamp()) if isinstance(x.get("resets_at"),str) else None
        except (ValueError,OverflowError,OSError):end=None
        out.append({"name":of or (None if kind in ("session","weekly_all") else kind),"used_percent":round(x["percent"],1),"minutes":minutes,"resets_at":end,**({"reached":True} if x["percent"]>=100 else {})})
    e=limits.get("extra_usage");number=lambda k:e[k] if type(e.get(k)) in (int,float) else None
    credits={"enabled":e.get("is_enabled") is True,"used":number("used_credits"),"limit":number("monthly_limit"),"currency":str(e["currency"])[:8] if e.get("currency") else None} if isinstance(e,dict) else None
    return {"windows":out,"plan":None,"reached":any(w.get("reached") for w in out),"credits":credits}
def claude_usage(profile):
    """The documented question. No model is called: that is checked in the answer too."""
    p=program("claude");a=account(profile);_need(a,"claude")
    if tuple(map(int,p["version"].split(".")))<USAGE_SINCE if p["version"]!="?" else True:raise Unavailable("old",f"Claude Code {p['version']} cannot tell the limits outside of an answer. Update it")
    where=tempfile.mkdtemp(prefix="rf-usage-");found=None;calls=0
    try:
        r=subprocess.run([*p["command"],"-p",USAGE_ASK,"--output-format","stream-json","--verbose","--restricted","--strict-mcp-config","--tools","","--max-turns","1"],env=clean_env(profile),cwd=where,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=45,**({"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {}))
        for line in r.stdout[:4*MIB].splitlines():
            try:d=json.loads(line)
            except ValueError:continue
            if not isinstance(d,dict):continue
            if isinstance(d.get("usage_report"),dict):found=d["usage_report"]
            if d.get("type")=="result":u=d.get("usage") if isinstance(d.get("usage"),dict) else {};calls=(d.get("num_turns") or 0)+(u.get("output_tokens") or 0)
    except subprocess.TimeoutExpired:raise ValueError("Claude Code did not answer the question about its limits") from None
    finally:shutil.rmtree(where,ignore_errors=True)
    if calls:raise ValueError("Claude Code answered with a model instead of its own numbers. The question is not used again")
    if found is None:raise ValueError("Claude Code did not tell the limits of this account")
    return {"provider":"claude","profile":profile["id"],"page":USAGE_PAGE["claude"],"who":a["who"],**claude_report(found),"observed_at":int(time.time()),"source":USAGE_ASK}

def claude_limit(d,known=()):
    """rate_limit_event of Claude Code. A number appears only if the event has it."""
    i=d.get("rate_limit_info");i=i if isinstance(i,dict) else {};kind=i.get("rateLimitType") if isinstance(i.get("rateLimitType"),str) else None;used=i.get("utilization");minutes={"five_hour":300,"seven_day":10080}.get(kind)
    row={"name":None if minutes else kind,"used_percent":round(used*100,1) if type(used) in (int,float) and 0<=used<=1 else None,"minutes":minutes,"resets_at":int(i["resetsAt"]) if type(i.get("resetsAt")) in (int,float) else None,**({"reached":True} if i.get("status")=="rejected" else {})}
    rows=[r for r in known if (r["name"],r["minutes"])!=(row["name"],row["minutes"])]
    return {"windows":[*rows,row],"plan":None,"reached":i.get("status")=="rejected","observed_at":int(time.time())}

# ---- sign in and out, always in the program itself

class Login:
    """One sign-in that runs. The page is the provider's own; the answer goes to the provider's program, not to us."""
    def __init__(self,profile,show,over=lambda:None):
        """over() is called once, when the program has ended and before `state` says so. If this raises, it is not called."""
        self.profile=profile;self.since=int(time.time());self.state="waiting";self.error=None;self.stopped=threading.Event();self.over=over;self.done=threading.Event()
        if profile["provider"]=="codex":
            self.server=Server(profile)
            try:
                r=self.server.call("account/login/start",type="chatgpt");self.ident=r.get("loginId");url=str(r.get("authUrl"))
                if not re.match(r"https://auth\.openai\.com/",url):raise Unavailable("protocol","Codex gave an unknown address for signing in")
                show(url)
            except BaseException:self.server.close();raise
            threading.Thread(target=self._codex,daemon=True).start()
        elif profile["provider"]=="agy":self.server=antigravity.Acp(profile);threading.Thread(target=self._antigravity,daemon=True).start()
        else:
            if profile["folder"]:Path(profile["folder"]).mkdir(parents=True,exist_ok=True)
            self.p=_spawn([*program("claude")["command"],"auth","login","--claudeai"] if _has_claudeai() else [*program("claude")["command"],"auth","login"],clean_env(profile),None,group=False,stderr=subprocess.DEVNULL);threading.Thread(target=self.p.stdout.read,daemon=True).start();threading.Thread(target=self._claude,daemon=True).start()
    def _codex(self,most=900):
        end=time.monotonic()+most;result=("failed","ended")
        try:
            while not self.stopped.is_set():
                left=end-time.monotonic()
                if left<=0:result=("failed","time");return
                try:m=self.server.inbox.get(timeout=min(left,0.5))
                except Empty:continue
                if m is None:return
                p=m.get("params") or {}
                if m["method"]=="account/login/completed" and p.get("loginId") in (None,self.ident):result=("done" if p.get("success") is True else "failed",str(p.get("error") or "")[:300] or None);return
        finally:self.server.close();self._over(*result)
    def _antigravity(self,most=900):
        """The program opens the page of Google in the browser by itself, and keeps what comes back."""
        result=("done",None)
        try:self.server.call("authenticate",most,methodId="oauth-personal")
        except Unavailable as e:result=("failed",str(e)[:300])
        finally:self.server.close();self._over(*result)
    def _claude(self,most=900):
        try:self.p.wait(most)
        except subprocess.TimeoutExpired:pass
        ok=self.p.poll()==0;_end(self.p,0)
        self._over("done" if ok else "failed",None if ok else "ended")
    def _over(self,state,error):
        try:self.over()
        finally:
            if not self.stopped.is_set():self.state=state;self.error=error
            self.done.set()
    def cancel(self):
        if self.state!="waiting":return
        self.stopped.set();self.state="cancelled"
        if self.profile["provider"]=="claude":_end(self.p,0)
        elif self.profile["provider"]=="agy":self.server.close()

def _has_claudeai():return "--claudeai" in _ask([*program("claude")["command"],"auth","login","--help"],{"provider":"claude","folder":None})[1]

def logout(profile):
    if profile["provider"]=="codex":
        with Server(profile) as s:s.call("account/logout")
    elif profile["provider"]=="agy":antigravity.logout(profile)
    elif _ask([*program("claude")["command"],"auth","logout"],profile)[0]:raise ValueError("Claude Code could not sign out")
    return account(profile)

# ---- one turn

def _visible(t):return _HIDDEN.sub(lambda m:"\\u{%x}"%ord(m[0]),t)
def _cut(t,most):return (t,0) if len(t)<=most else (t[:most],len(t)-most)
def _short(title,detail):
    """For the list of what happened. `cut` is the number of characters that are left out; a question is never made with this."""
    title,cut=_cut(title or "",4000);out={}
    for k,v in detail.items():
        if isinstance(v,str):v,n=_cut(v,20000);cut+=n
        elif isinstance(v,list):cut+=sum(len(str(x)) for x in v[100:]);v=v[:100]
        out[k]=v
    return title,{**out,**({"cut":cut} if cut else {})}

LAUNCH=Path(__file__).resolve().parent/"launch/agent_side.py"
def _ours(what,value,**env):
    """How an agent starts one of our two servers. Not with -m: Python would first look for modules in the working folder, where the agent can write."""
    return {"command":sys.executable,"args":[str(LAUNCH),what,value],"env":{"PYTHONUTF8":"1","PYTHONDONTWRITEBYTECODE":"1","PYTHONSAFEPATH":"1",**env}}

class Turn:
    """One message to an agent and everything until its answer is complete.

    settings: mode, commands (may it ask to run commands), model, effort, minutes, steps, project (ID, if our MCP server may
    be used), grants (folder with the permission for it), jobs (tools of that server that need no question). emit(kind, data) gets the events in one common form:

    session {id, model} · text {id, delta} · message {id, text} · thinking {delta} · tool {id, what, title, detail}
    tool_end {id, ok, output} · ask {id, what, title, detail, once} · asked {id, allow} · tokens {...} · limits {...}
    end {state: done|stopped|failed|limit|time|steps|budget|revoked, text}, once, and only when the program has ended

    allowed() says whether this turn may still send to the provider. It is asked before a turn, before each yes and, whatever the turn waits for, every second."""
    hold=None  # the open lock of the conversation. If the engine is killed, a program that goes on alone still has it, and nobody else writes in its folder
    def _held(self):return {"pass_fds":(self.hold,)} if self.hold is not None and os.name!="nt" else {}  # on Windows, the job object ends the program together with the engine
    def __init__(self,profile,settings,cwd,private,session,emit,allowed=None):
        self.allowed=allowed;self.profile=profile;self.s=settings;self.cwd=Path(cwd);self.private=Path(private);self.session=session;self._emit=emit;self.stop=threading.Event();self.questions={};self.always=set();self.lock=threading.RLock();self.ended=False;self.result=None;self.why="stopped";self.p=None;self.steps=0;self.who=None;self.limits=[];self.gentle=3;self.meter=budget.Meter();self.context=budget.PROFILES[settings.get("context") or "balanced"]
        if settings["mode"] not in MODES:raise ValueError("Unknown mode")
        if settings.get("model") and not MODEL.fullmatch(settings["model"]):raise ValueError("Unknown model")
        if settings.get("effort") and not EFFORT.fullmatch(settings["effort"]):raise ValueError("Unknown effort")
    def emit(self,kind,/,**data):
        with self.lock:
            if self.ended or self.result is not None:return
            if kind=="end":self.result=data  # told in _tell_end: who hears it may use the account and the folder at once
            else:self._emit(kind,data)
    def _tell_end(self):
        with self.lock:
            if self.ended:return
            self.ended=True
            if self.meter.calls or self.meter.official:
                try:self._emit("tokens",self.meter.row())
                except Exception:pass  # who listens keeps what could not be saved; the end must be told in any case
            self._emit("end",self.result or {"state":"failed","code":"protocol","text":None})
    def _own(self,p):
        self.p=p
        if self.stop.is_set() and not self.gentle:_kill(p)
    def _force(self):
        if self.p is not None:_kill(self.p)
    def cancel(self,why="stopped",now=False):
        """Ask for a polite end, and force it after some seconds. With now, force it at once: nothing more goes out."""
        got=self.lock.acquire(timeout=1)  # whoever holds it may be writing to a program that does not read
        try:
            if self.stop.is_set() and not (now and self.gentle):return
            if now:self.gentle=0
            if not self.stop.is_set():self.why=why
            self.stop.set()
        finally:
            if got:self.lock.release()
        if now:self._force()
        else:t=threading.Timer(self.gentle+4,self._force);t.daemon=True;t.start()
        for q in list(self.questions):
            try:self.answer(q,False)
            except ValueError:pass  # it was answered at the same moment
    def ask(self,ident,kind,title,detail,act):
        """Show a question. act(allow, why) passes on the answer. Only changes in the working folder can be allowed for the rest of a turn.

        A question holds everything that a yes allows. What is too long for that, or cannot be shown (title is None), is refused and never cut.

        Every yes without a person is given here. The programs' own modes for this are not used: acceptEdits of Claude Code
        also runs some commands without a question (seen with 2.1.358)."""
        def refuse(why,text,**more):
            with self.lock:act(False,text);self.emit("asked",id=ident,allow=False,why=why,what=kind,title=_cut(title or "",4000)[0],**more)
        if not self._may(kind):refuse("settings","The person switched this off for this conversation");return
        self._permitted()
        if title is None:refuse("unclear","The request does not say everything that it would do, so nobody can agree to it");return
        with self.lock:
            if not self.stop.is_set() and (kind in self.always or self.s["mode"]=="autonomous" and kind=="edit" or kind in ("job","web") and title in self.s.get("jobs",())):act(True);return
        title=_visible(title);detail={k:_visible(v) if isinstance(v,str) else v for k,v in detail.items()};texts=[title,*(v if isinstance(v,str) else json.dumps(v,ensure_ascii=False) for v in detail.values())];size=sum(map(len,texts));lines=sum(t.count("\n") for t in texts)
        if size>MOST_ASKED or lines>MOST_ASKED_LINES:refuse("too_long",f"This is too long for a person to check: {size} characters, {lines} lines. Do it in smaller steps of at most {MOST_ASKED} characters and {MOST_ASKED_LINES} lines",size=size,lines=lines);return
        with self.lock:self.questions[ident]=(kind,act)
        if self.stop.is_set():self.answer(ident,False);return
        self.emit("ask",id=ident,what=kind,title=title,detail=detail,once=kind not in ("edit","web"))
    def _may(self,kind):return kind=="web" or not self.s.get("reader") and (self.s["mode"]!="chat" and (kind!="command" or bool(self.s.get("commands"))) or kind in ("job","take"))
    def answer(self,ident,allow,rest=False):
        if type(allow) is not bool or type(rest) is not bool:raise ValueError("Expected true or false")
        if allow:self._permitted()
        if allow and ident not in self.questions and self.stop.is_set():return  # the stop has answered it
        with self.lock:
            q=self.questions.get(ident)
            if q is None:raise ValueError("This question is not open any more")
            if allow and rest and q[0] not in ("edit","web"):raise ValueError("Only changes of files and searches can be allowed for the whole turn")
            del self.questions[ident];allow=allow and not self.stop.is_set()  # after a stop there is no yes
            if allow and rest:self.always.add("edit")
            try:q[1](allow)
            except (OSError,ValueError):  # the program has ended: a no needs nobody to hear it, and a yes did nothing
                self.emit("asked",id=ident,allow=False)
                if allow:raise
                return
            self.emit("asked",id=ident,allow=allow)  # with the lock: the program may end at once, and nothing is written after the end
    def _permitted(self):
        if self.allowed and not (self.stop.is_set() and not self.gentle) and not self.allowed():self.cancel("revoked",now=True)
    def _watch(self,over):
        """The clock of the answer and the permission to send. While the person has a question to answer, the clock stands still."""
        left=self.s["minutes"]*60;last=time.monotonic()
        while not over.wait(min(1,max(0.02,left))):
            now=time.monotonic()
            if not self.questions:left-=now-last
            last=now
            if left<=0:self.cancel("time");left=float("inf")
            self._permitted()
    def _stopped(self):
        """Stopped before anything was sent."""
        self._permitted()
        if self.stop.is_set():self.emit("end",state=self.why,text=None)
        return self.stop.is_set()
    def _step(self):
        self.steps+=1
        if self.steps>self.s["steps"]:self.cancel("steps")
    def _used(self):
        """The person's own limit for one answer, in new tokens. It is looked at after each call, so the last one can go over it."""
        if self.s.get("budget") and self.meter.new()>self.s["budget"]:self.cancel("budget")
    def _mcp(self):
        """How the agent starts our MCP server for this project only, or nothing."""
        if not self.s.get("project"):return {}
        from .studio import home
        return {"reverseforge":{**_ours("mcp",self.s["project"],REVERSEFORGE_HOME=str(home()),**({"REVERSEFORGE_OP":self.s["op"]} if self.s.get("op") else {}),**({"REVERSEFORGE_ANSWER":str(self.context["answer"])} if self.context["answer"] else {}),**({"REVERSEFORGE_GRANTS":self.s["grants"]} if self.s.get("grants") else {}))}}
    def run(self,text,pictures=()):
        over=threading.Event();threading.Thread(target=self._watch,args=(over,),daemon=True).start()
        try:
            if self.profile["provider"]=="agy":antigravity.turn(self,text,pictures)
            else:(self._claude if self.profile["provider"]=="claude" else self._codex)(text,pictures)
        except Unavailable as e:self.emit("end",**({"state":self.why,"text":None} if self.stop.is_set() else {"state":"failed","code":e.code,"text":str(e)}))
        except (OSError,ValueError,KeyError,TypeError,AttributeError,subprocess.SubprocessError) as e:self.emit("end",state=self.why if self.stop.is_set() else "failed",code="protocol",text=f"{type(e).__name__}: {e}"[:500])
        finally:
            over.set()
            for q in list(self.questions):
                try:self.answer(q,False)
                except (ValueError,OSError):pass
            self._tell_end()

    # -- Claude Code
    def _claude(self,text,pictures):
        cmd=program("claude")["command"];a=account(self.profile);_need(a,"claude");self.who=a["who"];s=self.s
        if self._stopped():return
        self.private.mkdir(parents=True,exist_ok=True)
        gate=Path(tempfile.mkdtemp(prefix="ask-",dir=self.private));tools=[] if s["mode"]=="chat" else ["Read",*(["Glob","Grep"] if self.context["finders"] else []),*([] if s.get("reader") else ["Edit","Write"]),*(["Bash"] if s.get("commands") else [])]
        ours=self._mcp();servers={**ours,agent_gate.NAME:_ours("gate",str(gate))}
        config=gate/"mcp.json";config.write_text(json.dumps({"mcpServers":servers}),encoding="utf-8",newline="\n");new=str(uuid.uuid4())
        allowed=[f"mcp__reverseforge__{t}" for t in (*READING,*s.get("jobs",()))] if ours else []
        args=[*cmd,"-p","--input-format","stream-json","--output-format","stream-json","--verbose","--include-partial-messages","--restricted","--strict-mcp-config","--mcp-config",str(config),"--permission-prompts","host","--permission-prompt-tool",agent_gate.TOOL,"--permission-mode","manual","--max-turns",str(s["steps"]),"--tools",",".join(tools),*(["--allowedTools",",".join(allowed)] if allowed else []),*(["--model",s["model"]] if s.get("model") else []),*(["--effort",s["effort"]] if s.get("effort") else []),*(["--resume",self.session] if self.session else ["--session-id",new])]
        body=[{"type":"text","text":text},*({"type":"image","source":{"type":"base64","media_type":kind,"data":base64.b64encode(data).decode()}} for kind,data in pictures)]
        errors=tempfile.TemporaryFile();self.p=_spawn(args,{**clean_env(self.profile),"MCP_TOOL_TIMEOUT":str((agent_gate.WAIT+60)*1000)},self.cwd,stderr=errors,**self._held());self._own(self.p);lines=Inbox()
        def reader():
            try:
                while line:=self.p.stdout.readline(MOST_LINE):lines.put(line)
            except (OSError,ValueError):pass
            lines.put(None)
        threading.Thread(target=reader,daemon=True).start()
        try:
            try:self.p.stdin.write((json.dumps({"type":"user","message":{"role":"user","content":body}})+"\n").encode());self.p.stdin.close()
            except OSError:pass  # it ended; what it says comes below
            state={"result":None,"tools":{},"text":0}
            while not self.stop.is_set():
                self._questions(gate)
                try:line=lines.get(timeout=0.1)
                except Empty:continue
                if line is None:break
                try:d=json.loads(line)
                except ValueError:continue
                if isinstance(d,dict):self._claude_event(d,state)
            if self.stop.is_set():
                _end(self.p,self.gentle);self.emit("end",state=self.why,text=None);return
            r=state["result"]
            if r is None:
                self.p.wait(10);errors.seek(0);said=errors.read(4000).decode("utf-8","replace").strip()
                self.emit("end",state="failed",code="ended",text=said[-600:] or f"Claude Code ended with code {self.p.returncode}");return
            sub=r.get("subtype");limit=any(w for w in [state.get("rejected"),r.get("is_error") and re.search("usage limit|limit reached",str(r.get("result")),re.I)])
            self.emit("end",state="steps" if sub=="error_max_turns" else "limit" if limit else "failed" if r.get("is_error") or sub!="success" else "done",text=(str(r.get("result") or "; ".join(map(str,r.get("errors") or [])))[:1000] or None) if r.get("is_error") or sub!="success" else None)
        finally:
            _end(self.p,0);errors.close();shutil.rmtree(gate,ignore_errors=True)  # our own questions, nothing of the person
    def _questions(self,gate):
        for f in sorted(gate.glob("ask-*.json")):
            try:q=agent_gate.read(f);f.unlink()
            except (OSError,ValueError):continue
            tool=str(q["tool"]);given=q["input"] if isinstance(q["input"],dict) else {};kind=self._where([given.get("file_path") or given.get("notebook_path")]) if tool in ("Edit","Write","NotebookEdit") else "command" if tool=="Bash" else {"mcp__reverseforge__job_submit":"job","mcp__reverseforge__game_take":"take","mcp__reverseforge__research":"web"}.get(tool,"other")
            act=lambda ok,why=None,i=q["id"]:agent_gate.write(gate/f"answer-{i}.json",{"id":i,"allow":True} if ok else {"id":i,"allow":False,"why":why or "The person did not allow this"})
            self.ask(q["id"],kind,*self._describe(tool,given),act)
    def _where(self,paths):
        """edit if everything is in the working folder, links followed; else outside, which is always asked."""
        base=self.cwd.resolve()
        try:return "edit" if paths and all(isinstance(p,str) and p and (base/p).resolve().is_relative_to(base) for p in paths) else "outside"
        except (OSError,ValueError,RuntimeError):return "outside"
    def _name(self,p):
        """A path as the person knows it: below the working folder without that folder, else whole."""
        if not isinstance(p,str) or not p:return None
        try:return str((self.cwd/p).resolve().relative_to(self.cwd.resolve())).replace("\\","/")
        except (ValueError,OSError,RuntimeError):return p
    def _describe(self,tool,given):
        """Title and details with everything that the tool would do. What has no place of its own is in `more`."""
        text=lambda k:given[k] if isinstance(given.get(k),str) else None
        def rest(*shown):
            v={k:x for k,x in given.items() if k not in shown and x not in (None,False,"")};return {"more":json.dumps(v,ensure_ascii=False)} if v else {}
        if tool in ("Edit","Write","NotebookEdit","Read"):
            key="notebook_path" if tool=="NotebookEdit" else "file_path";p=self._name(given.get(key))
            if tool=="Write":return p if text("content") is not None else None,{"after":text("content") or "",**({"replaces":True} if p and os.path.lexists(self.cwd/p) else {}),**rest(key,"content")}
            if tool=="Edit":return p if None not in (text("old_string"),text("new_string")) else None,{"before":text("old_string") or "","after":text("new_string") or "",**rest(key,"old_string","new_string")}
            return p,rest(key)
        if tool=="Bash":return text("command") or None,{**({"reason":text("description")} if text("description") else {}),**rest("command","description")}
        return tool.replace("mcp__reverseforge__",""),{"input":json.dumps(given,ensure_ascii=False)}
    def _claude_event(self,d,state):
        k=d.get("type");m=d.get("message") if isinstance(d.get("message"),dict) else {}
        if k=="system" and d.get("subtype")=="init":
            self.session=d.get("session_id") or self.session;self.emit("session",id=self.session,model=str(d.get("model"))[:100])
        elif k=="system" and d.get("subtype")=="api_retry":self.emit("retry",attempt=d.get("attempt"),error=str(d.get("error"))[:60])
        elif k=="stream_event":
            e=d.get("event") or {}
            if e.get("type")=="message_start":
                state["message"]=(e.get("message") or {}).get("id");u=(e.get("message") or {}).get("usage") or {};got=[budget._count(u.get(x)) for x in ("input_tokens","cache_creation_input_tokens","cache_read_input_tokens")]
                self.meter.call(sum(got),got[2],got[1]);self._used()
            elif e.get("type")=="message_delta":self.meter.more((e.get("usage") or {}).get("output_tokens"));self._used()
            x=e.get("delta") or {}
            if e.get("type")=="content_block_delta" and x.get("type")=="text_delta":self.emit("text",id=f"{state.get('message')}-{e.get('index')}",delta=str(x.get("text")))
            elif e.get("type")=="content_block_start" and (e.get("content_block") or {}).get("type")=="thinking":self.emit("thinking")
        elif k=="assistant":
            for b in m.get("content") or []:
                if b.get("type")=="text" and b.get("text"):self.emit("message",id=str(d.get("uuid")),text=b["text"])
                elif b.get("type")=="tool_use":
                    self._step();name=str(b.get("name"));title,detail=_short(*self._describe(name,b.get("input") if isinstance(b.get("input"),dict) else {}));state["tools"][b.get("id")]=name
                    self.emit("tool",id=str(b.get("id")),what="edit" if name in ("Edit","Write") else "command" if name=="Bash" else "read" if name in ("Read","Glob","Grep") else "web" if name=="mcp__reverseforge__research" else "engine" if name.startswith("mcp__reverseforge__") else "other",name=name,title=title or name,detail=detail)
        elif k=="user":
            for b in m.get("content") or [] if isinstance(m.get("content"),list) else []:
                if b.get("type")=="tool_result":
                    name=state["tools"].get(b.get("tool_use_id"),"");c=b.get("content");c=c if isinstance(c,str) else "\n".join(str(x.get("text")) for x in c or [] if isinstance(x,dict) and x.get("type")=="text");self.meter.tools+=len(c.encode("utf-8","replace")) if name.startswith("mcp__reverseforge") else 0;self.emit("tool_end",id=str(b.get("tool_use_id")),ok=b.get("is_error") is not True,output=c[:8000])
        elif k=="rate_limit_event":
            v=claude_limit(d,self.limits);self.limits=v["windows"];state["rejected"]=v["reached"];self.emit("limits",**v)
        elif k=="result":
            state["result"]=d;u=d.get("usage") if isinstance(d.get("usage"),dict) else {};got=[budget._count(u.get(x)) for x in ("input_tokens","cache_creation_input_tokens","cache_read_input_tokens")];self.meter.total(input=sum(got),cached=got[2],written=got[1],output=u.get("output_tokens"));self.meter.calls=self.meter.calls or 1;self.meter.window=max((budget._count(x.get("contextWindow")) for x in (d.get("modelUsage") or {}).values() if isinstance(x,dict)),default=0) or None

    # -- Codex
    def _codex(self,text,pictures):
        s=self.s;private=self.private;private.mkdir(parents=True,exist_ok=True)
        # Codex can load settings from the working folder, and settings can start programs outside of its sandbox.
        if os.path.lexists(self.cwd/".codex"):raise Unavailable("foreign","The working folder holds settings for Codex (.codex). Look at them and remove the folder to go on")
        with Server(self.profile,self._own,**self._held()) as v,tempfile.TemporaryDirectory(prefix="pictures-",dir=private) as shown:
            a=_codex_account(v);_need(a,"codex");self.who=a["who"]
            if self._stopped():return
            write=s["mode"]=="autonomous";ours=self._mcp();shell=bool(s.get("commands")) and s["mode"]!="chat"
            config={"web_search":"disabled",**self.context["codex"],"features":{**self.context["codex"].get("features",{}),**({"view_image":True} if pictures and self.context["codex"] else {}),"shell_tool":shell,"unified_exec":shell},**({"mcp_servers":{k:{**x,"enabled_tools":[*READING,"job_submit","textures","game_take","research"],"default_tools_approval_mode":"writes"} for k,x in ours.items()}} if ours else {})}
            common={"cwd":str(self.cwd),"approvalPolicy":"on-request" if write else "untrusted","approvalsReviewer":"user","sandbox":"workspace-write" if write else "read-only","config":config,**({"model":s["model"]} if s.get("model") else {})}
            r=v.call("thread/resume",60,threadId=self.session,excludeTurns=True,**common) if self.session else v.call("thread/start",60,**common)
            self.session=r["thread"]["id"];self.emit("session",id=self.session,model=str(r.get("model") or s.get("model") or "")[:100]);items={};files=[]
            for n,(kind,data) in enumerate(pictures):
                f=Path(shown)/f"{n}.{kind.split('/')[1]}";f.write_bytes(data);files.append({"type":"localImage","path":str(f)})
            if self._stopped():return
            turn=v.call("turn/start",60,threadId=self.session,input=[{"type":"text","text":text},*files],**({"effort":s["effort"]} if s.get("effort") else {}))["turn"]["id"];asked=None
            while True:
                if self.stop.is_set():
                    if not self.gentle:self.emit("end",state=self.why,text=None);return
                    if asked is None:
                        asked=time.monotonic()
                        try:v.post("turn/interrupt",threadId=self.session,turnId=turn)
                        except Unavailable:asked=-1e9
                    elif time.monotonic()-asked>self.gentle+2:self.emit("end",state=self.why,text=None);return
                try:m=v.inbox.get(timeout=0.1)
                except Empty:continue
                if m is None:
                    self.emit("end",state=self.why if self.stop.is_set() else "failed",code="ended",text=None if self.stop.is_set() else "Codex ended before the answer was complete");return
                p=m.get("params") if isinstance(m.get("params"),dict) else {}
                if "id" in m:self._codex_question(v,m,p,items);continue
                if p.get("threadId") not in (None,self.session):continue
                if self._codex_event(m["method"],p,items):return
    def _codex_question(self,v,m,p,items):
        k=m["method"];i=f"c{m['id']}";item=items.get(p.get("itemId"),{});yes=lambda ok,why=None:v.reply(m["id"],{"decision":"accept" if ok else "decline"})
        if k=="item/fileChange/requestApproval":title,detail=self._changes(item);self.ask(i,self._where(self._paths(item)) if not p.get("grantRoot") else "other",title,{**detail,**({"more":json.dumps({"grantRoot":p["grantRoot"]},ensure_ascii=False)} if p.get("grantRoot") else {})},yes)
        elif k=="item/commandExecution/requestApproval":
            net=p.get("networkApprovalContext");net=str(net.get("host") or json.dumps(net,ensure_ascii=False)) if isinstance(net,dict) else None;what=p.get("command") or item.get("command") or net
            if p.get("kind") not in (None,"command") or not isinstance(what,str):what=None  # input for a program that runs already, or a kind that is not known here
            self.ask(i,"command",what,{**({"reason":str(p["reason"])} if p.get("reason") else {}),**({"folder":str(p["cwd"])} if p.get("cwd") else {}),**({"network":net} if net else {}),**({"more":json.dumps({"additionalPermissions":p["additionalPermissions"]},ensure_ascii=False)} if p.get("additionalPermissions") else {})},yes)
        elif k=="mcpServer/elicitation/request":
            # Codex asks this way before a tool of an MCP server. A form with fields is not filled in here.
            meta=p.get("_meta") if isinstance(p.get("_meta"),dict) else {};plain=p.get("serverName")=="reverseforge" and p.get("mode")=="form" and not ((p.get("requestedSchema") or {}).get("properties")) and not meta.get("codex_requires_user_input")
            if plain:
                # The tool and what it gets are in the call that Codex started just before. With two calls at once, only the request itself can tell.
                calls=[x for x in items.values() if x.get("type")=="mcpToolCall" and x.get("server")=="reverseforge" and x.get("status")=="inProgress"];call=calls[0] if len(calls)==1 else {}
                tool=meta.get("tool_name") or call.get("tool");given=meta["tool_params"] if isinstance(meta.get("tool_params"),dict) else call.get("arguments")
                self.ask(i,{"job_submit":"job","game_take":"take","research":"web"}.get(tool,"other"),tool if isinstance(tool,str) and isinstance(given,dict) else None,{"input":json.dumps(given,ensure_ascii=False)},lambda ok,why=None:v.reply(m["id"],{"action":"accept" if ok else "decline","content":{} if ok else None}))
            else:v.reply(m["id"],{"action":"decline","content":None})
        elif k=="item/permissions/requestApproval":v.reply(m["id"],{"permissions":{},"scope":"turn"})  # nothing beyond the sandbox
        else:v.reply(m["id"],refuse="ReverseForge Studio does not support this request")
    def _paths(self,item):
        """Every path that a change touches, also the new place of a moved file."""
        out=[]
        for x in item.get("changes") or [None]:
            k=x.get("kind") if isinstance(x,dict) and isinstance(x.get("kind"),dict) else {};out.append(x.get("path") if isinstance(x,dict) else None)
            if k.get("move_path") or k.get("movePathUri"):out.append(k.get("move_path"))
        return out
    def _changes(self,item):
        """All files with all lines. Codex gives the plain text for a new or deleted file, so the signs are added here."""
        files=[];parts=[];c=item.get("changes") or [];known=bool(c)
        for x in c:
            x=x if isinstance(x,dict) else {};k=x.get("kind") if isinstance(x.get("kind"),dict) else {};kind=k.get("type");p=self._name(x.get("path"));d=x.get("diff");to=k.get("move_path")
            if p is None or kind not in ("add","delete","update") or not isinstance(d,str) or kind=="update" and not d.strip() or k.get("movePathUri") and not to:known=False;continue
            files.append({"path":p,"kind":kind,**({"to":self._name(to)} if to else {})});sign={"add":"+","delete":"-"}.get(kind);body="\n".join(sign+l for l in d.removesuffix("\n").split("\n")) if sign and d else d
            parts.append((f"*** {p}\n" if len(c)>1 else "")+body)
        return ", ".join(f["path"] for f in files) if known else None,{"diff":"\n".join(parts),"files":files}
    def _codex_event(self,k,p,items):
        item=p.get("item") if isinstance(p.get("item"),dict) else {};t=item.get("type");i=str(item.get("id"))
        if k=="item/agentMessage/delta":self.emit("text",id=str(p.get("itemId")),delta=str(p.get("delta")))
        elif k in ("item/started","item/completed"):
            items[item.get("id")]=item
            if t=="agentMessage" and k=="item/completed" and item.get("text"):self.emit("message",id=i,text=item["text"])
            elif t=="reasoning" and k=="item/started":self.emit("thinking")
            elif t in ("commandExecution","fileChange","mcpToolCall","webSearch"):
                if k=="item/started":
                    self._step();title,detail=_short(*(self._changes(item) if t=="fileChange" else (str(item.get("command")),{}) if t=="commandExecution" else (str(item.get("tool") or item.get("query")),{"input":json.dumps(item.get("arguments"),ensure_ascii=False)} if t=="mcpToolCall" else {})))
                    self.emit("tool",id=i,what={"commandExecution":"command","fileChange":"edit","mcpToolCall":"other" if item.get("server")!="reverseforge" else "web" if item.get("tool")=="research" else "engine","webSearch":"other"}[t],name=t,title=title or "?",detail=detail)
                else:
                    r=item.get("result");text=item.get("aggregatedOutput") or (json.dumps(item["error"],ensure_ascii=False) if item.get("error") else "\n".join(str(x.get("text")) for x in (r.get("content") or []) if isinstance(x,dict)) if isinstance(r,dict) else "")
                    if t=="mcpToolCall" and item.get("server")=="reverseforge":self.meter.tools+=len(str(text).encode("utf-8","replace"))
                    self.emit("tool_end",id=i,ok=item.get("status")=="completed" and item.get("exitCode") in (0,None),output=str(text)[:8000])
        elif k=="thread/tokenUsage/updated":
            t=p.get("tokenUsage") or {};u=t.get("last") or {};self.meter.call(u.get("inputTokens"),u.get("cachedInputTokens"),u.get("cacheWriteInputTokens"),u.get("outputTokens"),t.get("modelContextWindow"));self._used()
        elif k=="account/rateLimits/updated":self.emit("limits",**codex_limits(p),observed_at=int(time.time()))
        elif k=="error" and p.get("willRetry"):self.emit("retry",attempt=None,error=str((p.get("error") or {}).get("message"))[:200])
        elif k=="turn/completed":
            x=p.get("turn") or {};e=x.get("error") or {};info=e.get("codexErrorInfo");s=x.get("status")
            self.emit("end",state=self.why if self.stop.is_set() or s=="interrupted" else "done" if s=="completed" else "limit" if info=="usageLimitExceeded" else "failed",text=str(e.get("message"))[:1000] if e else None);return True
        return False

from . import antigravity  # at the end: it is made of the parts above
