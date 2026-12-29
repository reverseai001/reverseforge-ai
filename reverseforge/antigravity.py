"""Google Antigravity as an agent: the unmodified program `agy`, through the Agent Client Protocol that it documents.

Checked with Antigravity CLI 1.6.5 and its pages of December 2026. The terms allow a third-party user interface over this
protocol, and forbid the use of its sign-in inside of other software. So the program signs in and out by itself, and nothing here
reads its files, its tokens or its internal services.

It has a folder of its own for the Studio. With the usual settings, the program changed files without a question, also outside of the
working folder; the settings here make it ask. An agent file, which the program documents too, names the tools of a conversation.
"""
import json
import os
import re
import tempfile
import time
from pathlib import Path
from queue import Empty
from . import agents
from .agents import Unavailable
from .evidence import patient

FLAGS=("--gemini-dir","--agent","--disable-telemetry")
WHY_NOT="The working folder holds settings for Antigravity ({}). They can start programs without a question. Look at them and remove the folder to go on"
THEIRS=(".agents",".agent","_agents","_agent")  # hooks and MCP servers in these start at once, also in the root of a repository around the folder
_LIMIT=re.compile(r"(?i)quota|resource.?exhausted|rate.?limit|usage limit|limit reached|out of credits")
TOOLS={"read":("read_file",),"edit":("read_file","edit_file","write_file"),"chat":()}

def folder():
    from .studio import home
    return Path(home())/"agents/antigravity"
def _put(path,text):
    try:
        if patient(path.read_text,"utf-8")==text:return
    except (OSError,UnicodeDecodeError):pass
    path.parent.mkdir(parents=True,exist_ok=True);fd,name=tempfile.mkstemp(dir=path.parent,prefix=".new-")
    with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as f:f.write(text)
    patient(os.replace,name,path)
def agent(settings):
    """Which of our agent files fits the choices of the person."""
    base="chat" if settings["mode"]=="chat" else "read" if settings.get("reader") else "edit";return "reverseforge-"+base+("-run" if settings.get("commands") and base=="edit" else "")
def prepare():
    """The settings and agent files of the Studio. The same for every conversation, so two at once do not disturb each other."""
    base=folder();_put(base/"antigravity-cli/settings.json",json.dumps({"useG1Credits":False,"allowNonWorkspaceAccess":False,"permissions":{"allow":[f"mcp(reverseforge/{t})" for t in agents.READING],"ask":["write_file(*)","command(*)","read_url(*)","execute_url(*)"]}},indent=1)+"\n")
    for name,tools in TOOLS.items():
        for run in (False,True) if name=="edit" else (False,):
            n="reverseforge-"+name+("-run" if run else "");_put(base/f"config/agents/{n}.md",f"---\nname: {n}\ndescription: A conversation of the ReverseForge Studio.\ntools: [{', '.join((*tools,*(('run_command','manage_task') if run else ())))}]\nmainAgent: true\nsubagent: false\n---\n# System Prompt\nYou are Antigravity, and you work in a conversation of the ReverseForge Studio. The person reads your answers there and decides about every change and command. Answer in the language of the person.\n")
    return base
def foreign(cwd):
    """A folder with settings that the program would obey, or None."""
    here=Path(cwd).resolve();places=[here]
    for p in here.parents:
        places.append(p)
        if os.path.lexists(p/".git"):break
    else:places=[here]
    if os.path.lexists(here/".git"):places=[here]
    return next((p/n for p in places for n in THEIRS if os.path.lexists(p/n)),None)
def _touches(paths):
    """Windows reads ".agents." and ".agents::$DATA" as the same folder."""
    return any(x.split(":")[0].rstrip(". ").casefold() in THEIRS for p in paths if isinstance(p,str) for x in re.split(r"[\\/]",p))

class Acp(agents.Server):
    """One `agy acp` over standard input and output, JSON-RPC 2.0."""
    name="Antigravity";extra={"jsonrpc":"2.0"}
    def __init__(self,profile,name="reverseforge-chat",own=lambda p:None,**kw):
        cmd=agents.program("agy")["command"];base=prepare();self._begin(profile,[*cmd,"acp","--gemini-dir",str(base),"--agent",name,"--disable-telemetry"],str(base),own,**kw)
        try:
            self.about=self.call("initialize",protocolVersion=1,clientCapabilities={"fs":{"readTextFile":False,"writeTextFile":False},"terminal":False},clientInfo={"name":"reverseforge-studio","title":"ReverseForge Studio","version":agents.__version__})
            if self.about.get("protocolVersion")!=1:raise Unavailable("old","This version of Antigravity speaks another protocol. Update the Studio")
        except BaseException:self.close();raise
    def ask(self,method,timeout=30,**params):
        """A call whose refusal says whether somebody is signed in."""
        try:return self.call(method,timeout,**params)
        except Unavailable as e:
            if getattr(e,"rpc",{}).get("code")==-32000:raise Unavailable("signed_out","Sign in to Antigravity first") from None
            raise
    def session(self,cwd,known=None,servers=()):
        r=self.ask("session/resume" if known else "session/new",60,cwd=str(cwd),mcpServers=list(servers),**({"sessionId":known} if known else {}));ident=known or r.get("sessionId")
        if not isinstance(ident,str) or not re.fullmatch(r"[A-Za-z0-9._-]{8,100}",ident):raise Unavailable("protocol","Antigravity gave no conversation")
        return ident,{o["id"]:o for o in r.get("configOptions") or [] if isinstance(o,dict) and isinstance(o.get("id"),str)}

def account(profile):
    """Whether somebody is signed in. The program tells no name and no plan this way, so both stay unknown."""
    with Acp(profile) as s:
        try:s.ask("session/list",cwd=str(folder()))
        except Unavailable as e:
            if e.code!="signed_out":raise
            return {"state":"signed_out","method":None,"plan":None,"who":None}
    return {"state":"subscription","method":"Google","plan":None,"who":None}
def logout(profile):
    with Acp(profile) as s:s.call("logout")
def _rows(option):
    for o in option.get("options") or []:
        if not isinstance(o,dict):continue
        yield from (x for x in o["options"] if isinstance(x,dict)) if isinstance(o.get("options"),list) else (o,)
def options(profile):
    """The models that the program offers to this account, and the levels of the one that it takes by itself."""
    with Acp(profile) as s,tempfile.TemporaryDirectory(prefix="models-",dir=folder()) as t:
        ident,found=s.session(t);model=found.get("model",{});out=[]
        for m in _rows(model):
            if not agents.MODEL.fullmatch(str(m.get("value"))):continue
            if m["value"]!=model.get("currentValue") and len(out)<20:found={o["id"]:o for o in s.call("session/set_config_option",sessionId=ident,configId="model",value=m["value"]).get("configOptions") or [] if isinstance(o,dict) and "id" in o}
            out.append({"id":m["value"],"name":str(m.get("name") or m["value"])[:80],"default":m["value"]==model.get("currentValue"),"efforts":[x["value"] for x in _rows(found.get("thought_level",{})) if agents.EFFORT.fullmatch(str(x.get("value")))]})
    return {"source":"program","models":out}

# ---- one answer. t is the agents.Turn

def turn(t,text,pictures):
    if (bad:=foreign(t.cwd)) is not None:raise Unavailable("foreign",WHY_NOT.format(bad.name))
    servers=[{"name":k,"command":x["command"],"args":x["args"],"env":[{"name":a,"value":b} for a,b in x["env"].items()]} for k,x in t._mcp().items()]
    with Acp(t.profile,agent(t.s),t._own,**t._held()) as v:
        if t._stopped():return
        t.session,offers=v.session(t.cwd,t.session,servers)
        for key,want in (("mode","default"),("model",t.s.get("model")),("thought_level",t.s.get("effort"))):
            if want and offers.get(key,{}).get("currentValue")!=want:offers={o["id"]:o for o in v.call("session/set_config_option",sessionId=t.session,configId=key,value=want).get("configOptions") or [] if isinstance(o,dict) and "id" in o}
        t.emit("session",id=t.session,model=str(offers.get("model",{}).get("currentValue") or "")[:100])
        if t._stopped():return
        w=agents.Inbox();v.waiting["answer"]=w;state={"tools":{},"said":[None,""],"sum":{},"last":""}
        v._send({"id":"answer","method":"session/prompt","params":{"sessionId":t.session,"prompt":[{"type":"text","text":text},*({"type":"image","mimeType":kind,"data":agents.base64.b64encode(data).decode()} for kind,data in pictures)]}});asked=None
        while True:
            if t.stop.is_set():
                if not t.gentle:t.emit("end",state=t.why,text=None);return
                if asked is None:
                    asked=time.monotonic()
                    try:v.tell("session/cancel",sessionId=t.session)
                    except Unavailable:asked=-1e9
                elif time.monotonic()-asked>t.gentle+2:t.emit("end",state=t.why,text=None);return
            try:m=v.inbox.get(timeout=0.1)
            except Empty:
                try:r=w.get_nowait()
                except Empty:continue
                _said(t,state);_end(t,state,r);return
            if m is None:_said(t,state);t.emit("end",state=t.why if t.stop.is_set() else "failed",code="ended",text=None if t.stop.is_set() else "Antigravity ended before the answer was complete");return
            p=m.get("params") if isinstance(m.get("params"),dict) else {}
            if "id" in m:
                if m["method"]=="session/request_permission" and p.get("sessionId")==t.session:_said(t,state);_question(t,v,m["id"],p)
                else:v.reply(m["id"],refuse="ReverseForge Studio does not support this request")
            elif m["method"]=="session/update" and p.get("sessionId")==t.session and isinstance(p.get("update"),dict):_update(t,p["update"],state)

def _said(t,state):
    """A part of the answer is complete when something else follows."""
    ident,words=state["said"];state["said"]=[None,""]
    if words:t.emit("message",id=str(ident),text=words)
def _call(t,name,given):
    """What a call would do: kind, title, details. The title is None if that is not plain, and then nobody can agree to it."""
    text=lambda k:given[k] if isinstance(given.get(k),str) else None
    def rest(*shown):
        v={k:x for k,x in given.items() if k not in shown and x not in (None,False,"")};return {"more":json.dumps(v,ensure_ascii=False)} if v else {}
    if name in ("write_file","edit_file"):
        p=t._name(given.get("Path"));kind="edit" if t._where([given.get("Path")])=="edit" else "outside"
        if name=="write_file":return kind,p if text("Content") is not None else None,{"after":text("Content") or "",**({"replaces":True} if p and os.path.lexists(t.cwd/p) else {}),**rest("Path","Content","Overwrite")}
        rows=given.get("Edits") if isinstance(given.get("Edits"),list) and given["Edits"] else [given];plain=all(isinstance(r,dict) and isinstance(r.get("Target"),str) and isinstance(r.get("Replacement"),str) for r in rows)
        more=[x for r in rows if isinstance(r,dict) and r is not given and (x:={k:v for k,v in r.items() if k not in ("Target","Replacement") and v not in (None,False,"")})]
        # Several places of one file: all of them, one after the other.
        show=(lambda k:rows[0][k] if len(rows)==1 else "\n".join(f"[{n}] {r[k]}" for n,r in enumerate(rows,1))) if plain else lambda k:""
        return kind,p if plain else None,{"before":show("Target"),"after":show("Replacement"),**rest("Path","Edits","Target","Replacement"),**({"places":json.dumps(more,ensure_ascii=False)} if more else {})}
    if name=="run_command":return "command",text("CommandLine") or None,{**({"reason":text("toolSummary")} if text("toolSummary") else {}),**rest("CommandLine","toolSummary","WaitMsBeforeAsync")}
    if name=="call_mcp_tool" and given.get("ServerName")=="reverseforge":
        tool=text("ToolName");args=given.get("Arguments") if isinstance(given.get("Arguments"),dict) else {};return {"job_submit":"job","game_take":"take","research":"web"}.get(tool,"other"),tool,{"input":json.dumps(args,ensure_ascii=False),**rest("ServerName","ToolName","Arguments")}
    if name=="read_file":return "other",t._name(given.get("Path")),{"reason":"read_file",**rest("Path")}
    return "other",name or None,{"input":json.dumps(given,ensure_ascii=False)}
def _question(t,v,ident,p):
    c=p.get("toolCall") if isinstance(p.get("toolCall"),dict) else {};given=c.get("rawInput") if isinstance(c.get("rawInput"),dict) else {};rows=[o for o in p.get("options") or [] if isinstance(o,dict)]
    # Only for this one time. An answer that the program would remember is never given.
    pick=lambda k:next((o.get("optionId") for o in rows if o.get("kind")==k),None)
    def act(ok,why=None):
        o=pick("allow_once" if ok else "reject_once")
        if ok and o is None:raise ValueError("Antigravity does not offer to allow this once")
        v.reply(ident,{"outcome":{"outcome":"selected","optionId":o} if o is not None else {"outcome":"cancelled"}})
    name=str(c.get("name") or "");kind,title,detail=_call(t,name,given)
    if name in ("write_file","edit_file") and _touches([given.get("Path"),title]):title=None  # settings that would start programs later without a question
    t.ask(f"a{ident}",kind,title,detail,act)
def _update(t,u,state):
    k=u.get("sessionUpdate");i=str(u.get("toolCallId"))
    if k=="agent_message_chunk":
        c=u.get("content") if isinstance(u.get("content"),dict) else {};words=c.get("text") if c.get("type")=="text" else None
        if not isinstance(words,str) or not words:return
        ident=u.get("messageId") or "answer"
        if state["said"][0] not in (None,ident):_said(t,state)
        state["said"][0]=ident;state["said"][1]+=words;state["last"]=words;t.emit("text",id=str(ident),delta=words)
    elif k=="agent_thought_chunk":
        if not state.get("thinks"):t.emit("thinking")
        state["thinks"]=True;return
    elif k in ("tool_call","tool_call_update"):
        _said(t,state);old=state["tools"].get(i)
        if old is None:
            name=str(u.get("name") or u.get("title") or "?");given=u.get("rawInput") if isinstance(u.get("rawInput"),dict) else {};kind,title,detail=_call(t,name,given);title,detail=agents._short(title or str(u.get("title") or name),detail);t._step()
            old=state["tools"][i]={"open":True,"ours":name=="call_mcp_tool" and given.get("ServerName")=="reverseforge"}
            t.emit("tool",id=i,what={"write_file":"edit","edit_file":"edit","run_command":"command","read_file":"read"}.get(name) or ("web" if kind=="web" else "engine" if old["ours"] else "other"),name=name,title=title,detail=detail)
        if u.get("status") in ("completed","failed") and old["open"]:
            old["open"]=False;raw=u.get("rawOutput");code=raw.get("exit_code") if isinstance(raw,dict) else None
            told="\n".join(str(x["content"].get("text")) for x in u.get("content") or [] if isinstance(x,dict) and isinstance(x.get("content"),dict) and x["content"].get("type")=="text");out=raw if isinstance(raw,str) else str(raw["output"]) if isinstance(raw,dict) and "output" in raw else told
            if old["ours"]:t.meter.tools+=len(out.encode("utf-8","replace"))
            t.emit("tool_end",id=i,ok=u["status"]=="completed" and code in (0,None),output=out[:8000])
    elif k=="usage_update":
        # The sums of this answer until now. What came since the last time is one call of the model.
        now=_sums(((u.get("_meta") or {}).get("antigravity") or {}).get("turnUsage"))
        if now:new={x:max(0,now[x]-state["sum"].get(x,0)) for x in now};state["sum"]=now;t.meter.call(new["input"],new["cached"],new["written"],new["output"],u.get("size"));t._used()
    else:return
    state["thinks"]=False
def _sums(u):
    """Input counts everything that the model read, as in the other two programs. What is left of the total is output, with thinking."""
    if not isinstance(u,dict) or type(u.get("totalTokens")) is not int:return None
    n=agents.budget._count;read=n(u.get("inputTokens"))+n(u.get("cachedReadTokens"))+n(u.get("cachedWriteTokens"));return {"input":read,"cached":n(u.get("cachedReadTokens")),"written":n(u.get("cachedWriteTokens")),"output":max(0,u["totalTokens"]-read)}
def _end(t,state,r):
    if r is None or "error" in r:
        e=(r or {}).get("error") if isinstance((r or {}).get("error"),dict) else {};said=str(e.get("message") or "Antigravity ended")[:1000]
        if t.stop.is_set():t.emit("end",state=t.why,text=None)
        elif e.get("code")==-32000:t.emit("end",state="failed",code="signed_out",text="Sign in to Antigravity first")
        else:t.emit("end",state="limit" if _LIMIT.search(said) else "failed",text=said)
        return
    x=r.get("result") if isinstance(r.get("result"),dict) else {};why=x.get("stopReason");sums=_sums(x.get("usage"))
    if sums:t.meter.total(**sums);t.meter.calls=t.meter.calls or 1
    if t.stop.is_set() or why=="cancelled":t.emit("end",state=t.why if t.stop.is_set() else "stopped",text=None)
    elif why=="end_turn" and not t.meter.calls:t.emit("end",state="limit" if _LIMIT.search(state["last"]) else "failed",code="protocol",text=state["last"].strip()[:1000] or "Antigravity gave no answer")  # it tells its own errors as text
    elif why=="end_turn":t.emit("end",state="done",text=None)
    else:t.emit("end",state="steps" if why=="max_turn_requests" else "failed",text={"max_tokens":"The answer reached the largest size of the model","refusal":"The model refused to go on"}.get(why,f"Antigravity stopped: {str(why)[:100]}"))
