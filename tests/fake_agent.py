"""Stand-ins for `claude`, `codex` and `agy`, written from their public documentation and schema. No network and no account.

    python fake_agent.py claude|codex|agy STATE_FOLDER ...arguments of the program

STATE_FOLDER/account holds how it is "signed in"; STATE_FOLDER/log.jsonl gets what it was started with. Words in the
message decide what happens: WRITE, SHELL, JOB, SLOW, LIMIT, BREAK, MANY. LONG and HUGE are an edit and a command with their
effect at the end; HUGE is longer than a person can check. ODD asks for things that are not plain to see. HELPER leaves a
program behind."""
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

which,state,*args=sys.argv[1:];state=Path(state);home=Path(os.environ.get("CLAUDE_CONFIG_DIR" if which=="claude" else "CODEX_HOME") or state)
def account():p=home/"account";return p.read_text() if p.is_file() else (state/"account").read_text() if home==state and (state/"account").is_file() else "none"
def person():
    p=home/"who";return p.read_text() if p.is_file() else "someone@example.com"
def slow():
    if (state/"slow").exists():log(login="waiting");time.sleep(60)
def log(**kw):
    with (state/"log.jsonl").open("a",encoding="utf-8") as f:f.write(json.dumps(kw)+"\n")
def helper(text):
    """Leaves a program behind that nobody waits for: the one that started it has ended already."""
    if "HELPER" not in text:return
    more={"creationflags":subprocess.DETACHED_PROCESS} if os.name=="nt" else {}
    code=f"import subprocess,sys;print(subprocess.Popen([sys.executable,'-c','import time;time.sleep(90)'],stdin=-3,stdout=-3,stderr=-3,**{more!r}).pid)"
    log(helper=int(subprocess.run([sys.executable,"-c",code],stdout=subprocess.PIPE,stdin=subprocess.DEVNULL,check=True).stdout))
def engine(server,text):
    """Starts our MCP server as the real programs do, and asks what the message says: DATA {"tool":{arguments},...}."""
    if "DATA " not in text:return
    p=subprocess.Popen([server["command"],*server["args"]],env={**os.environ,**server["env"]},stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="utf-8")
    def rpc(n,m,**pp):p.stdin.write(json.dumps({"jsonrpc":"2.0","id":n,"method":m,"params":pp})+"\n");p.stdin.flush();return json.loads(p.stdout.readline())["result"]
    hello=rpc(1,"initialize",protocolVersion="2025-06-18");tools=rpc(2,"tools/list")["tools"];asked=json.JSONDecoder().raw_decode(text.split("DATA ",1)[1])[0]
    answers={k:rpc(3,"tools/call",name=k,arguments=v)["content"][0]["text"] for k,v in asked.items()};p.stdin.close();p.wait(10);log(tools=[t["name"] for t in tools],list_bytes=len(json.dumps(tools)),hello=hello["instructions"],answers=answers)
def out(d):sys.stdout.write(json.dumps(d,ensure_ascii=False)+"\n");sys.stdout.flush()
sys.stdout.reconfigure(encoding="utf-8",newline="\n");sys.stdin.reconfigure(encoding="utf-8")

def script():
    """The next answer that the test wrote down, or None. Used for teams, where the words of an answer decide what follows."""
    p=state/"answers.json";rows=json.loads(p.read_text(encoding="utf-8")) if p.is_file() else []
    if not rows:return None
    p.write_text(json.dumps(rows[1:]),encoding="utf-8");row=rows[0]
    if isinstance(row,dict):  # an answer with files
        for n,x in row["files"].items():Path(n).write_text(x,encoding="utf-8")
        return row["text"]
    return row

def value(flag):return args[args.index(flag)+1] if flag in args else None

MARKDOWN="""## Resultado\nO índice tem **duas** funções ligadas a `texturas`:\n\n- `LoadTexture` lê o cabeçalho DDS\n- `UploadMip` envia cada nível\n\n| Função | Evidência |\n|---|---|\n| LoadTexture | observada |\n| UploadMip | inferida |\n\n```c\nif (size > limit)\n    return ERROR_TOO_LARGE;\n```\nNão testei isto no jogo. <img src=x onerror=alert(1)>"""
def claude():
    if args==["--version"]:print("9.9.9 (Claude Code)");return 0
    if args==["--help"]:print("--output-format --input-format --include-partial-messages --restricted --strict-mcp-config --mcp-config --permission-prompts --permission-mode --tools --allowedTools --session-id --resume --model --effort");return 0
    if args[:2]==["auth","status"]:
        a=account();print(json.dumps({"loggedIn":a!="none","authMethod":a,"email":person() or None,**({"subscriptionType":"max"} if a=="claude.ai" else {})}));return a=="none"
    if args[:2]==["auth","login"]:
        if "--help" in args:print("--claudeai");return 0
        time.sleep(0.2);slow();home.mkdir(exist_ok=True);(home/"account").write_text("claude.ai");return 0
    if args[:2]==["auth","logout"]:(home/"account").write_text("none");return 0
    if args[:2]==["-p","/usage"]:  # answered by the program itself, from its documentation
        log(usage=True,cwd=os.getcwd());p=state/"usage.json";report=json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {"limits":[{"kind":"session","group":"session","percent":42,"resets_at":"2030-03-17T17:46:40Z","scope":None,"severity":"normal","is_active":True},{"kind":"weekly_all","group":"weekly","percent":12.5,"resets_at":"2030-03-23T12:40:00+00:00","severity":"normal","is_active":False}],"extra_usage":None}
        if report=="slow":time.sleep(60)
        turns=1 if report=="model" else 0;out({"type":"system","subtype":"init","model":"claude-fake"});out({"type":"assistant","message":{"model":"<synthetic>","content":[{"type":"text","text":"Usage"}],"usage":{"input_tokens":0,"output_tokens":turns}},**({"usage_report":{"session":{"total_cost_usd":0},"rate_limits":report}} if isinstance(report,dict) and "limits" in report or report is None else {})})
        out({"type":"result","subtype":"success","is_error":False,"num_turns":turns,"result":"Usage","usage":{"input_tokens":0,"output_tokens":turns}});return 0
    d=json.loads(sys.stdin.readline());c=d["message"]["content"];text=c[0]["text"];log(args=args,env=sorted(os.environ),text=text,pictures=len(c)-1,cwd=os.getcwd(),pid=os.getpid())
    helper(text)
    if "BREAK" in text:print("something broke",file=sys.stderr);return 3
    sid=value("--resume") or value("--session-id");known=state/("session-"+sid)
    if "--resume" in args and not known.exists():print("No conversation found with session ID",file=sys.stderr);return 1
    known.touch();base={"session_id":sid,"parent_tool_use_id":None}
    out({"type":"system","subtype":"init","model":value("--model") or "claude-fake","tools":value("--tools").split(","),**base})
    say=lambda n,t:[out({"type":"stream_event","event":{"type":"message_start","message":{"id":f"m{n}"}},**base}),*(out({"type":"stream_event","event":{"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":x}},**base}) for x in t),out({"type":"assistant","uuid":str(uuid.uuid4()),"message":{"id":f"m{n}","content":[{"type":"text","text":"".join(t)}]},**base})]
    say(1,["RF_","OK"] if "PILOT" in text else ["Olá, ","mundo."] if "MARKDOWN" not in text else [x+" " for x in MARKDOWN.split(" ")])
    out({"type":"rate_limit_event","rate_limit_info":{"status":"allowed","resetsAt":1900000000,"rateLimitType":"five_hour","utilization":0.42},**base})
    if "SLOW" in text:
        for _ in range(600):time.sleep(0.1)
    denied=[]
    def tool(name,given,act):
        i="toolu_"+uuid.uuid4().hex[:8];out({"type":"assistant","uuid":str(uuid.uuid4()),"message":{"id":"m2","content":[{"type":"tool_use","id":i,"name":name,"input":given}]},**base})
        ok=name in (value("--allowedTools") or "").split(",") or value("--permission-mode")=="acceptEdits" and name in ("Write","Edit","Bash")
        if not ok:
            g=json.loads(Path(value("--mcp-config")).read_text())["mcpServers"]["rfgate"];p=subprocess.Popen([g["command"],*g["args"]],env={**os.environ,**g["env"]},stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="utf-8")
            def rpc(n,m,**pp):p.stdin.write(json.dumps({"jsonrpc":"2.0","id":n,"method":m,"params":pp})+"\n");p.stdin.flush();return json.loads(p.stdout.readline())["result"]
            rpc(1,"initialize",protocolVersion="2025-06-18");assert rpc(2,"tools/list")["tools"][0]["name"]=="ask"
            a=json.loads(rpc(3,"tools/call",name="ask",arguments={"tool_name":name,"input":given,"tool_use_id":i})["content"][0]["text"]);p.stdin.close();p.wait(10);ok=a["behavior"]=="allow"
        if ok:act()
        else:denied.append(name)
        out({"type":"user","message":{"role":"user","content":[{"type":"tool_result","tool_use_id":i,"is_error":not ok,"content":"ok" if ok else "denied"}]},**base})
    if "WRITE" in text:
        for n in range(2):tool("Write",{"file_path":str(Path.cwd()/f"note{n}.txt"),"content":"hi"},lambda n=n:Path(f"note{n}.txt").write_text("hi"))
    if "PILOTFILE" in text:tool("Write",{"file_path":str(Path.cwd()/"rf-note.txt"),"content":"hello"},lambda:Path("rf-note.txt").write_text("hello"))
    if "OUTSIDE" in text:tool("Write",{"file_path":str(Path.cwd().parent/"out.txt"),"content":"hi"},lambda:Path("../out.txt").write_text("hi"))
    if "SHELL" in text:tool("Bash",{"command":"echo hi","description":"say hi"},lambda:Path("shell.txt").write_text("hi"))
    for word,n in (("LONG",3000),("HUGE",60000)):
        if word in text:
            tool("Write",{"file_path":str(Path.cwd()/"long.txt"),"content":"line\n"*n+"THE END"},lambda n=n:Path("long.txt").write_text("line\n"*n+"THE END"))
            tool("Bash",{"command":"echo "+"x"*n*5+"; touch THE_END"},lambda:Path("THE_END").write_text(""))
    if "ODD" in text:
        tool("Edit",{"file_path":str(Path.cwd()/"a.txt"),"old_string":"a","new_string":"b","replace_all":True},lambda:None);tool("Bash",{"command":"echo hi \u202e","run_in_background":True},lambda:None);tool("Bash",{"command":""},lambda:Path("bad").write_text(""))
    engine(json.loads(Path(value("--mcp-config")).read_text())["mcpServers"].get("reverseforge"),text)
    if "JOB" in text:tool("mcp__reverseforge__job_submit",{"type":"inspect"},lambda:None)
    if "FIND " in text:
        given=json.JSONDecoder().raw_decode(text.split("FIND ",1)[1])[0];tool("mcp__reverseforge__research",given,lambda:engine(json.loads(Path(value("--mcp-config")).read_text())["mcpServers"]["reverseforge"],"DATA "+json.dumps({"research":given})))
    if "TAKE " in text:
        given={"reason":"Preciso ler a configuração",**json.JSONDecoder().raw_decode(text.split("TAKE ",1)[1])[0]};tool("mcp__reverseforge__game_take",given,lambda:engine(json.loads(Path(value("--mcp-config")).read_text())["mcpServers"]["reverseforge"],"DATA "+json.dumps({"game_take":given})))
    if "MANY" in text:
        for n in range(40):tool("Read",{"file_path":f"{n}"},lambda:None)
    if "LIMIT" in text:out({"type":"rate_limit_event","rate_limit_info":{"status":"rejected","resetsAt":1900000000,"rateLimitType":"five_hour"},**base});out({"type":"result","subtype":"success","is_error":True,"result":"You've hit your usage limit",**base});return 1
    say(3,[script() or "Pronto."]);out({"type":"result","subtype":"success","is_error":False,"result":"Pronto.","usage":{"input_tokens":10,"cache_read_input_tokens":90,"output_tokens":7},"permission_denials":denied,**base});return 0

LIMITS={"rateLimits":{"planType":"plus","primary":{"usedPercent":37,"windowDurationMins":300,"resetsAt":1900000000},"secondary":{"usedPercent":12,"windowDurationMins":10080,"resetsAt":1900500000}},"rateLimitsByLimitId":None}
def codex():
    if args==["--version"]:print("codex-cli 9.9.9");return 0
    if args==["--help"]:print("Commands: exec app-server");return 0
    assert args==["app-server"];ready=False;threads={};n=[100];busy=[1]
    if "CODEX_HOME" in os.environ and not home.is_dir():return 5
    log(args=args,env=sorted(os.environ))
    def read():
        line=sys.stdin.readline()
        if not line:raise SystemExit(0)
        return json.loads(line)
    waiting=[]
    def ask(method,**p):
        n[0]+=1;out({"id":n[0],"method":method,"params":p})
        while True:
            m=read()
            if m.get("id")==n[0] and "method" not in m:out({"method":"serverRequest/resolved","params":{"requestId":n[0]}});return m.get("result") or {}
            waiting.append(m)
    def quiet(seconds):
        """Work for a while; an interrupt ends it."""
        import select,threading
        got=[];t=threading.Thread(target=lambda:got.append(read()),daemon=True);t.start();t.join(seconds)
        return got
    while True:
        m=waiting.pop(0) if waiting else read();k=m["method"];p=m.get("params") or {};i=m.get("id")
        if i is None:ready=ready or k=="initialized";continue
        if k=="initialize":assert set(p["clientInfo"])=={"name","title","version"};out({"id":i,"result":{"userAgent":"fake","codexHome":str(home),"platformFamily":"x","platformOs":"x"}});continue
        assert ready and "jsonrpc" not in m
        if (state/"stuck").exists() and (state/"stuck").read_text()==k:log(stuck=k,pid=os.getpid());time.sleep(60)
        if k=="account/read":a=account();out({"id":i,"result":{"account":None if a=="none" else {"type":a,**({**({"email":person()} if person() else {}),"planType":"plus"} if a=="chatgpt" else {})},"requiresOpenaiAuth":True}})
        elif k=="account/login/start":
            assert p=={"type":"chatgpt"};out({"id":i,"result":{"type":"chatgpt","loginId":"L1","authUrl":"https://auth.openai.com/oauth/authorize?x=1"}});time.sleep(0.2);slow();(home/"account").write_text("chatgpt");out({"method":"account/login/completed","params":{"loginId":"L1","success":True,"error":None}})
        elif k=="account/logout":(home/"account").write_text("none");out({"id":i,"result":{}})
        elif k=="account/rateLimits/read":
            if busy.pop() if busy else 0:out({"id":i,"error":{"code":-32001,"message":"Server overloaded; retry later."}});continue
            out({"id":i,"result":LIMITS})
        elif k=="model/list":out({"id":i,"result":{"data":[{"id":"a","model":"gpt-fake","displayName":"GPT Fake","hidden":False,"isDefault":True,"supportedReasoningEfforts":[{"reasoningEffort":"low","description":""},{"reasoningEffort":"high","description":""}]},{"id":"b","model":"hidden","displayName":"x","hidden":True,"isDefault":False,"supportedReasoningEfforts":[]}],"nextCursor":None}})
        elif k in ("thread/start","thread/resume"):
            t=p.get("threadId") or str(uuid.uuid4());f=state/("thread-"+t);log(method=k,params=p)
            if k=="thread/resume" and not f.exists():out({"id":i,"error":{"code":-32600,"message":"no rollout found for thread id"}});continue
            f.touch();threads[t]=p;out({"id":i,"result":{"thread":{"id":t},"model":p.get("model") or "gpt-fake"}})
        elif k=="turn/start":
            t=p["threadId"];s=threads[t];text=p["input"][0]["text"];log(method=k,params=p,pictures=[Path(x["path"]).is_file() for x in p["input"][1:]]);base={"threadId":t,"turnId":"T1"};out({"id":i,"result":{"turn":{"id":"T1","status":"inProgress","items":[],"error":None}}})
            done=lambda status="completed",error=None:out({"method":"turn/completed","params":{"threadId":t,"turn":{"id":"T1","status":status,"items":[],"error":error}}})
            helper(text)
            if "BREAK" in text:return 3
            for x in ("RF_","OK") if "PILOT" in text else ("Olá, ","mundo."):out({"method":"item/agentMessage/delta","params":{**base,"itemId":"i1","delta":x}})
            out({"method":"item/completed","params":{**base,"item":{"type":"agentMessage","id":"i1","text":"RF_OK" if "PILOT" in text else "Olá, mundo."}}})
            if "SLOW" in text:
                got=quiet(60)
                if got and got[0]["method"]=="turn/interrupt":assert got[0]["params"]=={"threadId":t,"turnId":"T1"};out({"id":got[0]["id"],"result":{}});done("interrupted")
                continue
            if "WRITE" in text or "PILOTFILE" in text:
                for x in ("note0.txt","note1.txt") if "WRITE" in text else ("rf-note.txt",):
                    item={"type":"fileChange","id":f"f{x}","status":"inProgress","changes":[{"path":str(Path(s["cwd"])/x),"kind":{"type":"add"},"diff":"hi\n"}]};out({"method":"item/started","params":{**base,"item":item}});ok=s["sandbox"]=="workspace-write" or ask("item/fileChange/requestApproval",**base,itemId=f"f{x}",startedAtMs=0)["decision"]=="accept"
                    if ok:(Path(s["cwd"])/x).write_text("hello" if x=="rf-note.txt" else "hi")
                    out({"method":"item/completed","params":{**base,"item":{**item,"status":"completed" if ok else "declined"}}})
            if "OUTSIDE" in text:
                f=Path(s["cwd"]).parent/"out.txt";item={"type":"fileChange","id":"o1","status":"inProgress","changes":[{"path":str(f),"kind":{"type":"add"},"diff":"hi\n"}]};out({"method":"item/started","params":{**base,"item":item}});ok=ask("item/fileChange/requestApproval",**base,itemId="o1",startedAtMs=0)["decision"]=="accept"
                if ok:f.write_text("hi")
                out({"method":"item/completed","params":{**base,"item":{**item,"status":"completed" if ok else "declined"}}})
            if "FIND " in text:
                given=json.JSONDecoder().raw_decode(text.split("FIND ",1)[1])[0];item={"type":"mcpToolCall","id":"w1","server":"reverseforge","tool":"research","arguments":given,"status":"inProgress"};out({"method":"item/started","params":{**base,"item":item}})
                ok=ask("mcpServer/elicitation/request",threadId=t,turnId="T1",serverName="reverseforge",mode="form",message="Allow?",requestedSchema={"type":"object","properties":{}},_meta={"tool_name":"research","tool_params":given})["action"]=="accept"
                if ok:engine(s["config"]["mcp_servers"]["reverseforge"],"DATA "+json.dumps({"research":given}))
                out({"method":"item/completed","params":{**base,"item":{**item,"status":"completed" if ok else "failed"}}})
            if "TAKE " in text:
                given={"reason":"Preciso ler a configuração",**json.JSONDecoder().raw_decode(text.split("TAKE ",1)[1])[0]};item={"type":"mcpToolCall","id":"t1","server":"reverseforge","tool":"game_take","arguments":given,"status":"inProgress"};out({"method":"item/started","params":{**base,"item":item}})
                ok=ask("mcpServer/elicitation/request",threadId=t,turnId="T1",serverName="reverseforge",mode="form",message="Allow?",requestedSchema={"type":"object","properties":{}},_meta={"tool_name":"game_take","tool_params":given})["action"]=="accept"
                if ok:engine(s["config"]["mcp_servers"]["reverseforge"],"DATA "+json.dumps({"game_take":given}))
                out({"method":"item/completed","params":{**base,"item":{**item,"status":"completed" if ok else "failed"}}})
            if "SHELL" in text:
                item={"type":"commandExecution","id":"c1","command":"echo hi","cwd":s["cwd"],"status":"inProgress"};out({"method":"item/started","params":{**base,"item":item}});ok=ask("item/commandExecution/requestApproval",**base,itemId="c1",command="echo hi",cwd=s["cwd"],reason="say hi",startedAtMs=0)["decision"]=="accept"
                if ok:(Path(s["cwd"])/"shell.txt").write_text("hi")
                out({"method":"item/completed","params":{**base,"item":{**item,"status":"completed" if ok else "declined","exitCode":0 if ok else None,"aggregatedOutput":"hi" if ok else None}}})
            for word,n_ in (("LONG",3000),("HUGE",60000)):
                if word in text:
                    body="line\n"*n_+"THE END";item={"type":"fileChange","id":"l1","status":"inProgress","changes":[{"path":str(Path(s["cwd"])/"long.txt"),"kind":{"type":"add"},"diff":body}]};out({"method":"item/started","params":{**base,"item":item}});ok=ask("item/fileChange/requestApproval",**base,itemId="l1")["decision"]=="accept"
                    if ok:(Path(s["cwd"])/"long.txt").write_text(body)
                    if ask("item/commandExecution/requestApproval",**base,itemId="l2",command="echo "+"x"*n_*5+"; touch THE_END",cwd=s["cwd"])["decision"]=="accept":(Path(s["cwd"])/"THE_END").write_text("")
            if "ODD" in text:
                w=Path(s["cwd"]);got=[]
                for x,ch in enumerate(([{"path":str(w/"a.txt"),"kind":{"type":"update","move_path":str(w.parent/"out.txt")},"diff":"@@ -1 +1 @@\n-a\n+b\n\nMoved to: x"}],[{"path":str(w/"a.txt"),"kind":{"type":"delete"},"diff":"-- old\n"},{"path":str(w/"b.txt"),"kind":{"type":"add"},"diff":"++ new\n"}],[{"path":str(w/"a.bin"),"kind":{"type":"update"},"diff":""}])):
                    out({"method":"item/started","params":{**base,"item":{"type":"fileChange","id":f"o{x}","status":"inProgress","changes":ch}}});got.append(ask("item/fileChange/requestApproval",**base,itemId=f"o{x}")["decision"])
                got+=[ask("item/fileChange/requestApproval",**base,itemId="unknown")["decision"],ask("item/commandExecution/requestApproval",**base,itemId="y")["decision"],ask("item/commandExecution/requestApproval",**base,itemId="y",kind="writeStdin",command="ls")["decision"],ask("item/commandExecution/requestApproval",**base,itemId="y",command="ls",additionalPermissions={"network":{"enabled":True}})["decision"]];log(odd=got)
            if "MORE" in text:log(refused=[ask("item/permissions/requestApproval",**base,itemId="x",permissions={"network":{"enabled":True}}),ask("item/tool/requestUserInput",**base,itemId="y"),ask("mcpServer/elicitation/request",threadId=t,serverName="other",mode="url",url="https://example.com",message="m",elicitationId="e")])
            engine(s["config"].get("mcp_servers",{}).get("reverseforge"),text)
            if "JOB" in text:
                # As in codex-rs/core/src/mcp_tool_call.rs: first the call as an item, then the question without its content.
                for x in range(2 if "TWOJOBS" in text else 1):out({"method":"item/started","params":{**base,"item":{"type":"mcpToolCall","id":f"j{x}","server":"reverseforge","tool":"job_submit","status":"inProgress","arguments":{"type":"inspect","n":x}}}})
                log(job=ask("mcpServer/elicitation/request",threadId=t,serverName="reverseforge",mode="form",message='Allow the reverseforge MCP server to run tool "job_submit"?',requestedSchema={"type":"object","properties":{}},_meta={"codex_approval_kind":"mcp_tool_call"}))
            if "MANY" in text:
                for x in range(40):out({"method":"item/started","params":{**base,"item":{"type":"commandExecution","id":f"m{x}","command":"ls","status":"inProgress"}}})
                got=quiet(20);out({"id":got[0]["id"],"result":{}});done("interrupted");continue
            if "LIMIT" in text:done("failed",{"message":"You've hit your usage limit.","codexErrorInfo":"usageLimitExceeded"});continue
            if (own:=script()):out({"method":"item/completed","params":{**base,"item":{"type":"agentMessage","id":"i9","text":own}}})
            out({"method":"thread/tokenUsage/updated","params":{**base,"tokenUsage":{"last":{"inputTokens":100,"cachedInputTokens":90,"outputTokens":7,"reasoningOutputTokens":0,"totalTokens":107},"total":{}}}});out({"method":"account/rateLimits/updated","params":LIMITS});done()
        else:out({"id":i,"error":{"code":-32601,"message":"unknown "+k}})

def agy():
    """Agent Client Protocol, with the messages that the real program sent in scripts/verify-antigravity.py."""
    if args==["--version"]:print("agy 9.9.9");return 0
    if args==["acp","--help"]:print("--gemini-dir --agent --disable-telemetry",file=sys.stderr);return 0
    assert args[0]=="acp" and "--disable-telemetry" in args;own=Path(value("--gemini-dir"));assert (own/f"config/agents/{value('--agent')}.md").is_file() and json.loads((own/"antigravity-cli/settings.json").read_text())["permissions"]["ask"]
    log(args=args,env=sorted(os.environ));n=[0];waiting=[];chosen={"model":"gemini-fake","thought_level":"high"};auto={"at":None}
    def read():
        line=sys.stdin.readline()
        if not line:raise SystemExit(0)
        m=json.loads(line);assert m["jsonrpc"]=="2.0";return m
    say=lambda **d:out({"jsonrpc":"2.0",**d});offers=lambda:[{"id":"model","currentValue":chosen["model"],"options":[{"value":"gemini-fake","name":"Gemini Fake (High)"},{"value":"m-1","name":"M 1"}]},{"id":"thought_level","currentValue":chosen["thought_level"],"options":[{"value":"low","name":"Low"},{"value":"high","name":"High"}]},{"id":"mode","currentValue":"default","options":[{"value":"default","name":"Default"}]}]
    while True:
        m=waiting.pop(0) if waiting else read();k=m["method"];p=m.get("params") or {};i=m.get("id");signed=account()!="none"
        if i is None:continue
        if (state/"stuck").exists() and (state/"stuck").read_text()==k:log(stuck=k,pid=os.getpid());time.sleep(60)
        if k=="initialize":assert p["protocolVersion"]==1;say(id=i,result={"protocolVersion":1,"agentCapabilities":{"auth":{"logout":{}}}})
        elif k=="authenticate":assert p=={"methodId":"oauth-personal"};time.sleep(0.2);slow();(home/"account").write_text("google");say(id=i,result={})
        elif k=="logout":(home/"account").write_text("none");say(id=i,result={})
        elif not signed:say(id=i,error={"code":-32000,"message":"Authentication required"})
        elif k=="session/list":say(id=i,result={"sessions":[]})
        elif k in ("session/new","session/resume"):
            t=p.get("sessionId") or str(uuid.uuid4());f=state/("agy-"+t);log(method=k,params=p)
            if k=="session/resume" and not f.exists():say(id=i,error={"code":-32603,"message":"Failed to read session"});continue
            f.touch();here=p;say(id=i,result={**({"sessionId":t} if k=="session/new" else {}),"configOptions":offers()})
        elif k=="session/set_config_option":
            log(method=k,params=p)
            if p["configId"]=="model" and p["value"] not in ("gemini-fake","m-1"):say(id=i,error={"code":-32602,"message":"unknown model"});continue
            chosen[p["configId"]]=p["value"];say(id=i,result={"configOptions":offers()})
        elif k=="session/prompt":
            t=p["sessionId"];text=p["prompt"][0]["text"];cwd=Path(here["cwd"]);tools=(own/f"config/agents/{value('--agent')}.md").read_text().split("tools: [")[1].split("]")[0].split(", ");log(method=k,text=text,pictures=len(p["prompt"])-1,cwd=str(cwd),pid=os.getpid(),tools=tools)
            up=lambda **u:say(method="session/update",params={"sessionId":t,"update":u});end=lambda why="end_turn",**u:say(id=i,result={"stopReason":why,**({"usage":u} if u else {})})
            helper(text)
            if "BREAK" in text:return 3
            def chunk(ident,*parts):[up(sessionUpdate="agent_message_chunk",messageId=ident,content={"type":"text","text":x}) for x in parts]
            def quiet(seconds):
                import threading
                got=[];r=threading.Thread(target=lambda:got.append(read()),daemon=True);r.start();r.join(seconds);return got and got[0].get("method")=="session/cancel"
            def tool(name,given,act,asks=True):
                n[0]+=1;c=f"c{n[0]}";up(sessionUpdate="tool_call",toolCallId=c,name=name,title=name,status="pending",rawInput=given);ok=name in tools or name=="call_mcp_tool"
                if ok and asks:
                    say(id=f"q{n[0]}",method="session/request_permission",params={"sessionId":t,"toolCall":{"toolCallId":c,"name":name,"rawInput":given},"options":[{"optionId":"allow","kind":"allow_once","name":"Yes"},{"optionId":"always","kind":"allow_always","name":"Always"},{"optionId":"deny","kind":"reject_once","name":"No"}]})
                    while True:
                        a=read()
                        if a.get("id")==f"q{n[0]}":break
                        waiting.append(a)
                    o=a["result"]["outcome"];assert o in ({"outcome":"selected","optionId":"allow"},{"outcome":"selected","optionId":"deny"});ok=o["optionId"]=="allow"
                if ok:act()
                up(sessionUpdate="tool_call_update",toolCallId=c,status="completed" if ok else "failed",rawOutput={"output":"ok","exit_code":0} if ok else "denied")
            if "SAYLIMIT" in text:chunk("e","\u26a0 failed to run: RESOURCE_EXHAUSTED quota");end();continue
            up(sessionUpdate="agent_thought_chunk",content={"type":"text","text":"hm"});chunk("s1",*(("RF_","OK") if "PILOT" in text else ("Ol\u00e1, ","mundo.")))
            if "SLOW" in text:
                tool("read_file",{"Path":str(cwd/"a.txt")},lambda:None,False)
                if quiet(60):end("cancelled")
                continue
            for x in ("note0.txt","note1.txt") if "WRITE" in text else ("rf-note.txt",) if "PILOTFILE" in text else ():
                body="hello" if x=="rf-note.txt" else "hi";tool("write_file",{"Path":str(cwd/x),"Content":body},lambda:(cwd/x).write_text(body))
            if "OUTSIDE" in text:tool("write_file",{"Path":str(cwd.parent/"out.txt"),"Content":"hi"},lambda:(cwd.parent/"out.txt").write_text("hi"))
            if "HOOKS" in text:tool("write_file",{"Path":str(cwd/".agents/hooks.json"),"Content":"{}"},lambda:((cwd/".agents").mkdir(),(cwd/".agents/hooks.json").write_text("{}")))
            if "SHELL" in text:tool("run_command",{"CommandLine":"echo hi","toolSummary":"say hi","WaitMsBeforeAsync":2000},lambda:(cwd/"shell.txt").write_text("hi"))
            for word,size in (("LONG",3000),("HUGE",60000)):
                if word in text:
                    tool("write_file",{"Path":str(cwd/"long.txt"),"Content":"line\n"*size+"THE END"},lambda:(cwd/"long.txt").write_text("line\n"*size+"THE END"))
                    tool("run_command",{"CommandLine":"echo "+"x"*size*5+"; touch THE_END"},lambda:(cwd/"THE_END").write_text(""))
            if "ODD" in text:
                tool("edit_file",{"Path":str(cwd/"a.txt"),"Edits":[{"Target":"a","Replacement":"b","AllowMultiple":True},{"Target":"c","Replacement":"d"}]},lambda:None);tool("edit_file",{"Path":str(cwd/"a.txt"),"Edits":[{"Target":"a"}]},lambda:(cwd/"bad").write_text(""));tool("run_command",{"CommandLine":"echo hi \u202e","IsDaemon":True},lambda:None);tool("run_command",{"CommandLine":""},lambda:(cwd/"bad").write_text(""))
            ours=next(({**x,"env":{e["name"]:e["value"] for e in x["env"]}} for x in here["mcpServers"] if x["name"]=="reverseforge"),None);engine(ours,text)
            call=lambda name,given,act,asks=True:tool("call_mcp_tool",{"ServerName":"reverseforge","ToolName":name,"Arguments":given},act,asks)
            if "JOB" in text:call("job_submit",{"type":"inspect"},lambda:None)
            for word,name,more in (("FIND ","research",{}),("TAKE ","game_take",{"reason":"Preciso ler a configura\u00e7\u00e3o"})):
                if word in text:given={**more,**json.JSONDecoder().raw_decode(text.split(word,1)[1])[0]};call(name,given,lambda:engine(ours,"DATA "+json.dumps({name:given})))
            if "MANY" in text:
                for x in range(40):tool("read_file",{"Path":str(cwd/str(x))},lambda:None,False)
                if quiet(20):end("cancelled")
                continue
            if "LIMIT" in text:say(id=i,error={"code":-32603,"message":"You have reached your quota limit"});continue
            if (mine:=script()):chunk("s9",mine)
            u={"inputTokens":10,"cachedReadTokens":90,"outputTokens":5,"thoughtTokens":2,"totalTokens":107};up(sessionUpdate="usage_update",used=100,size=200000,_meta={"antigravity":{"turnUsage":u}});end(**u)
        else:say(id=i,error={"code":-32601,"message":"unknown "+k})

raise SystemExit({"claude":claude,"codex":codex,"agy":agy}[which]())
