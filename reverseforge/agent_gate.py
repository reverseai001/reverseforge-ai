"""Ask the person before an agent uses a tool. Claude Code starts this as its permission tool (--permission-prompt-tool).

It is a tiny MCP server with one tool. Questions and answers are files in one private folder that only this conversation
uses, so no port is opened. Without a clear yes in time, the answer is no.
"""
import json
import os
import threading
import time
import uuid

NAME="rfgate"
TOOL=f"mcp__{NAME}__ask"
WAIT=3600
_SCHEMA={"type":"object","properties":{"tool_name":{"type":"string"},"input":{"type":"object"},"tool_use_id":{"type":"string"}},"required":["tool_name","input"]}

def write(path,value):
    """A reader sees the whole file or none."""
    t=path.with_name(path.name+".part");t.write_text(json.dumps(value,ensure_ascii=False),encoding="utf-8",newline="\n")
    for n in range(50):  # the same on Windows while somebody reads the old one
        try:os.replace(t,path);return
        except PermissionError:
            if n==49:raise
            time.sleep(0.02)

def read(path):
    for _ in range(50):  # on Windows, a file that was just put in place can be busy for a moment
        try:return json.loads(path.read_text(encoding="utf-8"))
        except PermissionError:time.sleep(0.02)
    raise ValueError("The file stays locked")

def ask(folder,given,wait=WAIT):
    no=lambda why:{"behavior":"deny","message":why}
    if not isinstance(given,dict) or not isinstance(given.get("tool_name"),str) or not isinstance(given.get("input"),dict):return no("The request was not clear")
    i=uuid.uuid4().hex;question=folder/f"ask-{i}.json";reply=folder/f"answer-{i}.json";write(question,{"id":i,"tool":given["tool_name"],"input":given["input"],"use":given.get("tool_use_id")});end=time.monotonic()+wait
    while time.monotonic()<end and folder.is_dir():
        if reply.is_file():
            try:a=read(reply)
            except ValueError:return no("The answer was damaged")
            return {"behavior":"allow","updatedInput":given["input"]} if a=={"id":i,"allow":True} else no(a.get("why") or "The person said no" if isinstance(a,dict) else "The person said no")
        time.sleep(0.1)
    question.unlink(missing_ok=True);return no("Nobody answered")

def serve(folder,source,target,wait=WAIT):
    lock=threading.Lock()
    def say(ident,**kw):
        with lock:target.write(json.dumps({"jsonrpc":"2.0","id":ident,**kw})+"\n");target.flush()
    def call(ident,p):
        try:a=ask(folder,p.get("arguments"),wait)
        except (OSError,ValueError) as e:a={"behavior":"deny","message":"The question could not be shown: "+type(e).__name__}
        say(ident,result={"content":[{"type":"text","text":json.dumps(a)}]})
    for line in source:
        try:m=json.loads(line)
        except ValueError:continue
        if not isinstance(m,dict) or m.get("id") is None or not isinstance(m.get("method"),str):continue
        p=m.get("params") if isinstance(m.get("params"),dict) else {};k=m["method"]
        if k=="initialize":say(m["id"],result={"protocolVersion":p.get("protocolVersion","2025-06-18"),"capabilities":{"tools":{}},"serverInfo":{"name":NAME,"version":"1"}})
        elif k=="ping":say(m["id"],result={})
        elif k=="tools/list":say(m["id"],result={"tools":[{"name":"ask","description":"Ask the person whether a tool may run.","inputSchema":_SCHEMA}]})
        elif k=="tools/call" and p.get("name")=="ask":threading.Thread(target=call,args=(m["id"],p),daemon=True).start()  # several tools can ask at once
        else:say(m["id"],error={"code":-32601,"message":"Method not found"})
