"""What do Claude Code and Codex really send, and which part of it comes from the Studio?

The real programs run against a small server on this computer. It only writes down what it gets and gives a fixed answer, so
no account, no quota and no network is used. The server is not a model: this measures size, not quality. Sizes are in bytes
of JSON; tokens are only estimated.

    python scripts/measure-context.py [--claude PROGRAM] [--codex PROGRAM] [--json FILE]
"""
import argparse
import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import agents,chats,projects

ASK="Qual é a situação deste projeto?"
size=lambda v:len(json.dumps(v,ensure_ascii=False,separators=(",",":")).encode())
class Api(ThreadingHTTPServer):
    """Answers like the two interfaces: first with one call of a tool of ReverseForge if there is one, then with a word."""
    daemon_threads=True
    def __init__(self):super().__init__(("127.0.0.1",0),Handler);self.seen=[];self.use=None;threading.Thread(target=self.serve_forever,daemon=True).start()
    @property
    def url(self):return f"http://127.0.0.1:{self.server_address[1]}"
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_GET(self):self._say(b'{"data":[],"models":[]}',"application/json")
    def _say(self,b,kind,code=200):self.send_response(code);self.send_header("Content-Type",kind);self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
    def do_POST(self):
        raw=self.rfile.read(int(self.headers.get("Content-Length") or 0))
        try:d=json.loads(raw)
        except ValueError:return self._say(b"{}","application/json",400)
        path=self.path.split("?")[0]
        if path.endswith("count_tokens"):return self._say(b'{"input_tokens":1}',"application/json")
        if path.endswith("/messages"):return self._claude(d)
        if path.endswith("/responses"):return self._codex(d)
        self._say(b"{}","application/json",404)
    def _events(self,rows):self._say("".join(f"event: {r['type']}\ndata: {json.dumps(r)}\n\n" for r in rows).encode(),"text/event-stream")
    def _claude(self,d):
        self.server.seen.append(d);use=self.server.use;names=[t.get("name") for t in d.get("tools") or []];last=(d["messages"][-1].get("content") or [])
        call=use in names and not any(isinstance(b,dict) and b.get("type")=="tool_result" for b in last)
        block={"type":"tool_use","id":f"toolu_{len(self.server.seen)}","name":use,"input":{}} if call else {"type":"text","text":""}
        self._events([{"type":"message_start","message":{"id":"msg_1","type":"message","role":"assistant","model":d.get("model"),"content":[],"stop_reason":None,"stop_sequence":None,"usage":{"input_tokens":1,"output_tokens":1}}},{"type":"content_block_start","index":0,"content_block":block},{"type":"content_block_delta","index":0,"delta":{"type":"input_json_delta","partial_json":"{\"project\":\""+(self.server.project or "")+"\"}"} if call else {"type":"text_delta","text":"ok"}},{"type":"content_block_stop","index":0},{"type":"message_delta","delta":{"stop_reason":"tool_use" if call else "end_turn","stop_sequence":None},"usage":{"output_tokens":1}},{"type":"message_stop"}])
    def _codex(self,d):
        self.server.seen.append(d);item={"type":"message","id":"m1","role":"assistant","status":"completed","content":[{"type":"output_text","text":"ok","annotations":[]}]}
        self._events([{"type":"response.created","response":{"id":"r1"}},{"type":"response.output_item.done","output_index":0,"item":item},{"type":"response.completed","response":{"id":"r1","status":"completed","output":[item],"usage":{"input_tokens":1,"input_tokens_details":{"cached_tokens":0},"output_tokens":1,"output_tokens_details":{"reasoning_tokens":0},"total_tokens":2}}}])

def parts(d):
    """The parts of one request, in bytes. What the Studio adds is named by its own marks."""
    out={"provider_instructions":0,"studio_instructions":0,"tools_provider":0,"tools_reverseforge":0,"tools_gate":0,"message":0,"history":0,"tool_results":0,"provider_context":0}
    out["provider_instructions"]=size(d["system"]) if d.get("system") else size(d["instructions"]) if d.get("instructions") else 0
    for t in d.get("tools") or []:
        n=json.dumps(t);mine="mcp__reverseforge" in n or t.get("name")=="reverseforge";out["tools_reverseforge" if mine else "tools_gate" if agents.agent_gate.NAME in str(t.get("name")) else "tools_provider"]+=size(t)
    rows=d.get("messages") or d.get("input") or []
    for m in rows:
        blocks=m.get("content") if isinstance(m,dict) else None
        if m.get("type") in ("function_call_output","custom_tool_call_output"):out["tool_results"]+=size(m);continue
        if isinstance(blocks,str):blocks=[{"type":"text","text":blocks}]
        for b in blocks or [m]:
            t=b.get("text","") if isinstance(b,dict) else ""
            if b.get("type")=="tool_result":out["tool_results"]+=size(b)
            elif t.startswith("<reverseforge>"):a,_,rest=t.partition("</reverseforge>");out["studio_instructions"]+=len(a.encode());out["message"]+=len(rest.encode())
            elif m.get("role") in ("developer","system") or "<system-reminder>" in t or t.lstrip().startswith("<environment_context") or t.lstrip().startswith("<"):out["provider_context"]+=size(b)
            elif m.get("role")=="assistant" or b.get("type")=="tool_use" or m.get("type") in ("function_call","reasoning"):out["history"]+=size(b)
            else:out["message"]+=size(b)
    out["total"]=sum(out.values());return out

def environment(provider,home,url):
    """Nothing of the person who runs this: an empty home, and a key that is no key."""
    e={k:v for k,v in os.environ.items() if k in ("PATH","SYSTEMROOT","SystemRoot","TEMP","TMP","LANG","COMSPEC","PATHEXT")};e.update(HOME=str(home),USERPROFILE=str(home),NO_PROXY="127.0.0.1,localhost")
    if provider=="claude":e.update(CLAUDE_CONFIG_DIR=str(home/"claude"),ANTHROPIC_BASE_URL=url,ANTHROPIC_API_KEY="not-a-key",DISABLE_TELEMETRY="1",CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",DISABLE_AUTOUPDATER="1")
    else:
        f=home/"codex";f.mkdir(exist_ok=True);e.update(CODEX_HOME=str(f),STAND_IN_KEY="not-a-key")
        (f/"config.toml").write_text(f'model_provider="local"\nmodel="gpt-5-codex"\n[model_providers.local]\nname="local"\nbase_url="{url}/v1"\nenv_key="STAND_IN_KEY"\nwire_api="responses"\nrequest_max_retries=0\nstream_max_retries=0\n',encoding="utf-8",newline="\n")
    return e
def program(provider,found):return found if isinstance(found,list) else [found]

def direct(provider,cmd,env,folder):
    """The program as a person starts it, in an empty folder."""
    args=[*cmd,"-p",ASK] if provider=="claude" else [*cmd,"exec","--skip-git-repo-check",ASK]
    subprocess.run(args,env=env,cwd=folder,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
def studio(provider,cmd,env,root,settings,turns=1):
    """The same words through the code of the Studio, with the project behind it."""
    who={"state":"subscription","who":"x","code":None}
    with patch.object(agents,"find",lambda p:cmd),patch.object(agents,"clean_env",lambda p:dict(env)),patch.object(agents,"account",lambda p:who),patch.object(agents,"_codex_account",lambda v:who),patch.object(agents,"_need",lambda *a:None):
        c=chats.Chats();c.allow(root,provider,True);i=c.create(root,provider,settings)["id"]
        for _ in range(turns):
            r=c.send(root,i,ASK)
            if r["status"]!="started":raise RuntimeError(r)
            while (v:=c.show(root,i))["live"]:time.sleep(0.05)
        c.close();bad=[e for e in v["events"] if e["kind"]=="end" and e["state"]!="done"]
        if bad:raise RuntimeError(bad)
CASES={"no project data":{"mode":"chat","data":False,"engine":False},"project data":{"mode":"chat","data":True,"engine":False},"project data, index and files":{"mode":"assisted","data":True,"engine":True}}

def measure(claude=None,codex=None):
    out=[]
    with tempfile.TemporaryDirectory(prefix="rf-context-",ignore_cleanup_errors=True) as t,patch.dict(os.environ,{"REVERSEFORGE_HOME":str(Path(t)/"home")}):
        t=Path(t);root=t/"lab";projects.init(root,"lab","Lab",authorized=True);project=projects.status(root)["project_id"]
        for provider,cmd in (("claude",claude),("codex",codex)):
            if not cmd:continue
            home=t/provider;home.mkdir();empty=t/(provider+"-empty");empty.mkdir()
            def case(name,run):
                api=Api();api.project=project;api.use="mcp__reverseforge__state" if name.startswith("project data") else None
                try:
                    env=environment(provider,home,api.url)
                    try:run(env);why=None
                    except (RuntimeError,subprocess.SubprocessError) as e:why=str(e)[:300]
                finally:api.shutdown();api.server_close()
                rows=[r for r in api.seen if r.get("tools") or provider=="codex" or len(api.seen)==1];out.append({"provider":provider,"case":name,"requests":len(rows),"problem":why,"first":parts(rows[0]) if rows else None,"last":parts(rows[-1]) if rows else None,"tools":[x.get("name") or x.get("type") for x in (rows[0].get("tools") or [])] if rows else [],"_seen":api.seen})
            case("direct",lambda env:direct(provider,cmd,env,empty))
            for name,s in CASES.items():case(name,lambda env,s=s:studio(provider,cmd,env,root,s))
    return out

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__.split("\n")[0]);p.add_argument("--claude",default=shutil.which("claude"));p.add_argument("--codex",default=shutil.which("codex"));p.add_argument("--json");p.add_argument("--raw",help="folder for the whole requests, to look at them");a=p.parse_args()
    rows=measure([a.claude] if a.claude else None,[a.codex] if a.codex else None)
    for n,r in enumerate(rows):
        seen=r.pop("_seen")
        if a.raw:Path(a.raw).mkdir(parents=True,exist_ok=True);(Path(a.raw)/f"{n}-{r['provider']}-{r['case'].replace(' ','_').replace(',','')}.json").write_text(json.dumps(seen,ensure_ascii=False,indent=1),encoding="utf-8",newline="\n")
        print(f"{r['provider']:7}{r['case']:32}{r['requests']} requests, {len(r['tools'])} tools",r["problem"] or "")
        for k in ("first","last"):
            if r[k]:print("       ",k,{x:v for x,v in r[k].items() if v})
    if a.json:Path(a.json).write_text(json.dumps(rows,ensure_ascii=False,indent=1),encoding="utf-8",newline="\n")
