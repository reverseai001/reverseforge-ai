"""The installed Claude Code program against a stand-in for its service on this computer. No account, no key, no cost.

    python studio/tests/real-claude.py

It shows that the real program understands our options, sends its text in parts, asks before a change, and goes on with a
conversation. What it cannot show: a real sign-in, a real subscription and the limits of a real plan."""
import json
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from reverseforge import agents

seen=[]
class Service(BaseHTTPRequestHandler):
    def log_message(self,*_):pass
    def do_GET(self):self.send_response(404);self.end_headers()
    do_HEAD=do_GET
    def do_POST(self):
        b=json.loads(self.rfile.read(int(self.headers["content-length"])) or b"{}")
        if "count_tokens" in self.path:
            d=b'{"input_tokens":5}';self.send_response(200);self.send_header("content-type","application/json");self.send_header("content-length",str(len(d)));self.end_headers();self.wfile.write(d);return
        tools=[t["name"] for t in b.get("tools",[])];last=json.dumps(b["messages"]);seen.append({"tools":tools,"messages":len(b["messages"]),"model":b.get("model")});tool=None
        if "WRITE" in last and "Write" in tools and "tool_result" not in last:tool=("Write",{"file_path":str(work/"note.txt"),"content":"hi"})
        if "OUTSIDE" in last and "Write" in tools and "tool_result" not in last:tool=("Write",{"file_path":str(root/"out.txt"),"content":"hi"})
        if "PEEK" in last and "Bash" in tools and "tool_result" not in last:tool=("Bash",{"command":f"cat {root}/secret.txt","description":"d"})
        if "SHELL" in last and "Bash" in tools and "tool_result" not in last:tool=("Bash",{"command":"echo hi > shell.txt","description":"d"})
        ev=[("message_start",{"message":{"id":f"msg_{len(seen)}","type":"message","role":"assistant","model":b["model"],"content":[],"stop_reason":None,"stop_sequence":None,"usage":{"input_tokens":10,"output_tokens":1}}}),("content_block_start",{"index":0,"content_block":{"type":"text","text":""}}),*[("content_block_delta",{"index":0,"delta":{"type":"text_delta","text":t}}) for t in ("Olá, ","mundo.")],("content_block_stop",{"index":0})]
        if tool:ev+=[("content_block_start",{"index":1,"content_block":{"type":"tool_use","id":f"toolu_{len(seen)}","name":tool[0],"input":{}}}),("content_block_delta",{"index":1,"delta":{"type":"input_json_delta","partial_json":json.dumps(tool[1])}}),("content_block_stop",{"index":1})]
        ev+=[("message_delta",{"delta":{"stop_reason":"tool_use" if tool else "end_turn","stop_sequence":None},"usage":{"output_tokens":7}}),("message_stop",{})]
        self.send_response(200);self.send_header("content-type","text/event-stream");self.end_headers()
        for n,d in ev:self.wfile.write(f"event: {n}\ndata: {json.dumps({'type':n,**d})}\n\n".encode())

if agents.find("claude") is None:print("Claude Code is not installed here: nothing was tested");sys.exit(0)
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
    root=Path(t).resolve();work=root/"work";work.mkdir();web=ThreadingHTTPServer(("127.0.0.1",0),Service);threading.Thread(target=web.serve_forever,daemon=True).start();clean=agents.clean_env
    def env(profile):return {**clean(profile),"HOME":str(root),"USERPROFILE":str(root),"CLAUDE_CONFIG_DIR":str(root/"settings"),"ANTHROPIC_BASE_URL":f"http://127.0.0.1:{web.server_port}","ANTHROPIC_API_KEY":"not-a-key","NO_PROXY":"127.0.0.1","CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC":"1"}
    def turn(text,session=None,allow=True,**s):
        events=[]
        def emit(kind,data):
            events.append({"kind":kind,**data})
            if kind=="ask":threading.Thread(target=turn_.answer,args=(data["id"],allow)).start()
        turn_=agents.Turn({"id":"claude","provider":"claude","folder":None},{"mode":"assisted","commands":True,"model":None,"effort":None,"minutes":2,"steps":10,"project":None,**s},work,root/"private",session,emit);turn_.run(text);return events
    of=lambda e,k:[x for x in e if x["kind"]==k]
    with patch.object(agents,"clean_env",env),patch.object(agents,"account",lambda p:{"state":"subscription","method":"claude.ai","plan":None,"who":None}):
        a=turn("oi",mode="chat");assert of(a,"end")[0]["state"]=="done",a;assert len(of(a,"text"))>=2 and "".join(x["delta"] for x in of(a,"text"))=="Olá, mundo.",a;assert not [t for t in seen[-1]["tools"] if not t.startswith("mcp__")],seen[-1]
        n=seen[-1]["messages"];b=turn("mais uma",session=of(a,"session")[0]["id"],mode="chat");assert seen[-1]["messages"]>n and of(b,"end")[0]["state"]=="done",b;print("text in parts, chat without tools, conversation goes on")
        c=turn("WRITE",allow=False);assert of(c,"ask")[0]["title"]=="note.txt" and not (work/"note.txt").exists(),c;c=turn("WRITE");assert (work/"note.txt").read_text()=="hi",c;print("a change waits for a yes, a no stops it")
        d=turn("SHELL",mode="autonomous");assert of(d,"ask")[0]["what"]=="command" and (work/"shell.txt").exists(),d;print("a command is asked for also in autonomous mode")
        f=turn("OUTSIDE",mode="autonomous",allow=False);assert of(f,"tool_end")[0]["ok"] is False and not (root/"out.txt").exists(),f;(root/"secret.txt").write_text("private");g=turn("PEEK",mode="autonomous",allow=False);assert of(g,"ask") and "private" not in str(g),g;(work/"shell.txt").unlink();w=turn("WRITE",mode="autonomous");assert not of(w,"ask") and of(w,"tool_end")[0]["ok"],w;print("outside of the folder: file tools are refused, a command is asked; inside: changes without a question")
    web.shutdown()
print("REAL_PROGRAM_OK",agents.program("claude")["version"])
