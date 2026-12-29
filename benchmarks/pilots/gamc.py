import json,urllib.request,sys
o=urllib.request.build_opener(urllib.request.ProxyHandler({}));sid=None
def call(m,p=None,n=[0]):
    global sid;n[0]+=1
    h={"Content-Type":"application/json","Accept":"application/json, text/event-stream"}
    if sid:h["Mcp-Session-Id"]=sid
    d={"jsonrpc":"2.0","method":m,"params":p or {}}
    if not m.startswith("notif"):d["id"]=n[0]
    r=o.open(urllib.request.Request("http://127.0.0.1:8127/mcp",json.dumps(d).encode(),h),timeout=40);sid=r.headers.get("Mcp-Session-Id") or sid;t=r.read().decode()
    for l in t.splitlines():
        if l.startswith("data:"):t=l[5:]
    return json.loads(t) if t.strip() else {}
print(json.dumps(call("initialize",{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"pilot","version":"1"}}))[:300]);call("notifications/initialized")
L=call("tools/list")["result"]["tools"];print(len(L),"tools,",len(json.dumps(L)),"bytes of descriptions");print([x["name"] for x in L])
def tool(n,a):
    x=call("tools/call",{"name":n,"arguments":a});s=json.dumps(x);print("==",n,a,len(s));return s
open("gamtools.json","w").write(json.dumps(L))
for n,a in(("get_program_info",{}),("list_functions",{"limit":400}),("get_functions",{"limit":400})):
    if any(x["name"]==n for x in L):print(tool(n,a)[:900])
