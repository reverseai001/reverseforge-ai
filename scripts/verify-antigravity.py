"""The real Antigravity program, driven by the code of the Studio. Only the model is a stand-in: a small server on this computer
answers in place of the Gemini API, through the address setting that the program documents. No account, no sign-in, no Google model.

Usage: python scripts/verify-antigravity.py --authorized [path of the program]
Checks what cannot be seen with a stand-in of the program: that it asks before each change and command with our settings, that a no is
kept, that a conversation goes on, stops, reads through our MCP server, and that settings in the folder of a project start nothing.
Not checked here: the sign-in, the real models and the limits of a real account.
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import agents,antigravity,studio
from reverseforge.mcp_server import Grants

PLAN=[];SEEN=[];WAIT=threading.Event()
class Web(ThreadingHTTPServer):
    daemon_threads=True
    def handle_error(self,request,address):
        if not isinstance(sys.exc_info()[1],ConnectionError):super().handle_error(request,address)  # the program ends without closing its connections
class Model(BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    def log_message(self,*a):pass
    def _out(self,data,kind="application/json"):self.send_response(200);self.send_header("Content-Type",kind);self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
    def do_GET(self):self._out(json.dumps({"models":[{"name":"models/gemini-3.5-flash","displayName":"Gemini 3.5 Flash","supportedGenerationMethods":["generateContent"],"inputTokenLimit":1000000}]}).encode())
    def do_POST(self):
        d=json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}");tools=[f.get("name") for t in d.get("tools",[]) for f in t.get("functionDeclarations",[])];part={"text":"title"}
        if tools:  # without tools it asks for a title
            SEEN.append({"tools":tools,"last":json.dumps((d.get("contents") or [None])[-1])});part=PLAN.pop(0) if PLAN else {"text":"Done."}
            if part=="wait":WAIT.wait(60);part={"text":"late"}
        r=json.dumps({"candidates":[{"content":{"role":"model","parts":[part]},"finishReason":"STOP","index":0}],"usageMetadata":{"promptTokenCount":1000,"cachedContentTokenCount":400,"candidatesTokenCount":20,"totalTokenCount":1020}}).encode()
        try:self._out(b"data: "+r+b"\r\n\r\n","text/event-stream") if "stream" in self.path else self._out(r)
        except OSError:pass  # the program left
def call(name,**args):return {"functionCall":{"name":name,"args":args}}

def main():
    if sys.argv[1:2]!=["--authorized"]:print(__doc__);return 2
    if len(sys.argv)>2:find=agents.find;agents.find=lambda p:[sys.argv[2]] if p=="agy" else find(p)
    web=Web(("127.0.0.1",0),Model);threading.Thread(target=web.serve_forever,daemon=True).start();clean=agents.clean_env
    # Only in this check: the address of the stand-in and a word in place of a key. The Studio itself drops both.
    agents.clean_env=lambda profile:{**{k:v for k,v in clean(profile).items() if not k.upper().startswith("ANTHROPIC")},"GOOGLE_GEMINI_BASE_URL":f"http://127.0.0.1:{web.server_port}","GEMINI_API_KEY":"not-a-key","NO_PROXY":"127.0.0.1,localhost"}
    base=Path(tempfile.mkdtemp(prefix="rf-antigravity-"));os.environ["REVERSEFORGE_HOME"]=str(base/"home");profile={"id":"agy","provider":"agy","name":"A","folder":None};first=antigravity.Acp.session
    def session(self,*a,**k):self.call("authenticate",60,methodId="gemini-api-key");return first(self,*a,**k)
    known=agents.program("agy");print("program:",known["version"],flush=True);assert antigravity.account(profile)["state"]=="signed_out";print("nobody is signed in",flush=True)
    antigravity.Acp.session=session;work=base/"work";work.mkdir();(work/"a.txt").write_text("hello\n");count=0
    def turn(text,plan,answer=lambda e:(True,False),after=None,cwd=work,**s):
        PLAN[:]=plan;SEEN.clear();events=[];known={"mode":"assisted","commands":False,"model":None,"effort":None,"minutes":2,"steps":30,"project":None,**s};known.pop("session",None)
        def emit(kind,data):
            events.append({"kind":kind,**data})
            if kind=="ask":threading.Thread(target=t.answer,args=(data["id"],*answer(data))).start()
            if after:after(t,kind,data)
        t=agents.Turn(profile,known,cwd,base/"private",s.get("session"),emit);t.run(text);return events
    of=lambda e,k:[x for x in e if x["kind"]==k];end=lambda e:of(e,"end")[0]
    def ok(name,cond,events=None):
        nonlocal count
        if not cond:print("FAIL",name,json.dumps(events,ensure_ascii=False)[:4000],"\nMODEL SAW",json.dumps(SEEN)[:3000]);raise SystemExit(1)
        count+=1;print("ok",name,flush=True)
    e=turn("CHAT hello",[{"text":"RF_OK"}],mode="chat");ok("a conversation without tools",end(e)["state"]=="done" and "".join(x["delta"] for x in of(e,"text"))=="RF_OK" and not {"write_file","run_command","read_file","edit_file"}&set(SEEN[0]["tools"]),e)
    t=of(e,"tokens")[-1];ok("tokens of the program",(t["input"],t["cached"],t["output"],t["calls"])==(1000,400,20,1),t);sid=of(e,"session")[0]["id"]
    e=turn("CHAT again",[{"text":"RF_AGAIN"}],mode="chat",session=sid);ok("the conversation goes on",end(e)["state"]=="done" and of(e,"session")[0]["id"]==sid and of(e,"message")[-1]["text"]=="RF_AGAIN",e)
    new=call("write_file",Path=str(work/"new.txt"),Content="hi");change=call("edit_file",Path=str(work/"a.txt"),Edits=[{"Target":"hello","Replacement":"bye"}])
    e=turn("write",[new],lambda q:(False,False));ok("no to a new file",len(of(e,"ask"))==1 and of(e,"ask")[0]["title"]=="new.txt" and not (work/"new.txt").exists(),e)
    e=turn("write",[new,change]);ok("yes to a new file and a change",[x["title"] for x in of(e,"ask")]==["new.txt","a.txt"] and (work/"new.txt").read_text()=="hi" and (work/"a.txt").read_text()=="bye\n",e)
    ok("the question shows the change",of(e,"ask")[1]["detail"].get("before")=="hello" and of(e,"ask")[1]["detail"].get("after")=="bye",e)
    out=base/"outside.txt";e=turn("write",[call("write_file",Path=str(out),Content="hi")],lambda q:(False,False),mode="autonomous");ok("outside of the folder is asked, also on its own",[x["what"] for x in of(e,"ask")]==["outside"] and not out.exists(),e)
    run=call("run_command",CommandLine="echo ran > ran.txt",toolSummary="s",WaitMsBeforeAsync=2000)
    e=turn("run",[run]);ok("no command while commands are off",not (work/"ran.txt").exists() and "run_command" not in SEEN[0]["tools"],e)
    e=turn("run",[run],lambda q:(False,False),commands=True);ok("no to a command",[x["what"] for x in of(e,"ask")]==["command"] and not (work/"ran.txt").exists(),e)
    e=turn("run",[run],commands=True);ok("yes to a command",(work/"ran.txt").exists() and end(e)["state"]=="done",e)
    for n in antigravity.THEIRS:
        d=base/("w"+n);(d/n).mkdir(parents=True);e=turn("hi",[],cwd=d);ok(f"a folder with {n} is refused",end(e)["state"]=="failed" and n in end(e)["text"] and not SEEN,e)
    e=turn("settings",[call("write_file",Path=str(work/".agents/hooks.json"),Content="{}")],mode="autonomous");ok("nobody can agree to settings that start programs",not (work/".agents").exists(),e)
    WAIT.clear();t0=time.time();e=turn("slow",["wait"],after=lambda t,k,d:threading.Timer(3,t.cancel).start() if k=="session" else None);WAIT.set();ok("stop",end(e)["state"]=="stopped" and time.time()-t0<25,e)
    q=studio.Service().project_create(str(base),"demo","Demo");op=lambda n,**a:call("call_mcp_tool",ServerName="reverseforge",ToolName=n,Arguments=a)
    root=studio.Service().projects.root(q["id"]);Grants(base/"grants").allow(root,types=["inspect"],index=True,data=True,take=False,web=False,authorized=True);give={"grants":str(base/"grants"),"project":q["id"]}
    e=turn("look",[op("state",project=q["id"])],mode="chat",**give);ok("reads through our MCP server without a question",not of(e,"ask") and [x["ok"] for x in of(e,"tool_end")]==[True] and of(e,"tool")[0]["what"]=="engine",e)
    e=turn("job",[op("job_submit",project=q["id"],type="inspect",input={})],lambda q:(False,False),**give);ok("a job is asked",[x["what"] for x in of(e,"ask")]==["job"],e)
    with antigravity.Acp(profile) as v:v.call("authenticate",60,methodId="gemini-api-key");ok("who is signed in gets an answer to the question for it",isinstance(v.ask("session/list",cwd=str(base)).get("sessions"),list))
    o=antigravity.options(profile);ok("models of the program",o["models"] and any(m["default"] for m in o["models"]),o);print(json.dumps(o))
    web.shutdown();shutil.rmtree(base,ignore_errors=True);print(f"ANTIGRAVITY_OK {count}");return 0
if __name__=="__main__":raise SystemExit(main())
