"""How much an agent gets to read, and how much it really read. All numbers come from the programs or are counted here.

Tokens from a cache are not new input, and no number here is the quota of a subscription. docs/TOKENS.md has the measurements."""
import json
from .evidence import is_link

# What a conversation may put in front of the agent. Codex has tools of its own that the Studio does not show or use: agents
# below the agent, goals, apps, plugins. "deep" leaves each program as its maker ships it.
_QUIET={"features":{"multi_agent":False,"goals":False,"apps":False,"plugins":False}}
PROFILES={
    "economy":{"answer":8_000,"notes":1_500,"finders":False,"codex":{"features":{**_QUIET["features"],"view_image":False},"skills":{"include_instructions":False}}},
    "balanced":{"answer":24_000,"notes":4_000,"finders":True,"codex":{**_QUIET,"skills":{"include_instructions":False}}},
    "deep":{"answer":None,"notes":6_000,"finders":True,"codex":{}},
}
KEYS=("input","cached","written","output","calls")
_seen={}

class Meter:
    """Adds up the calls of one answer. A program calls its model again after each tool, and reads everything again."""
    def __init__(self):self.sum=dict.fromkeys(("input","cached","written","output"),0);self.calls=0;self.largest=0;self.window=None;self.tools=0;self.official=False
    def call(self,input=0,cached=0,written=0,output=0,window=None):
        """One call. input counts all that the model read, also what came from the cache or went into it."""
        for k,v in (("input",input),("cached",cached),("written",written),("output",output)):self.sum[k]+=_count(v)
        self.calls+=1;self.largest=max(self.largest,_count(input));self.window=_count(window) or self.window
    def more(self,output):self.sum["output"]+=_count(output)
    def total(self,**sums):
        """The sums that the program itself gives at the end count more than ours."""
        self.sum.update({k:_count(v) for k,v in sums.items()});self.official=True
    def new(self):return max(0,self.sum["input"]-self.sum["cached"])+self.sum["output"]
    def row(self):return {**self.sum,"calls":self.calls,"largest":self.largest,"window":self.window,"tool_bytes":self.tools}
def _count(v):return v if type(v) is int and v>=0 else 0

def _of(folder):
    """The sums of one conversation. Its events are read again only after they changed."""
    p=folder/"events.jsonl"
    if not p.is_file() or is_link(p):return None
    s=p.stat();key=(s.st_size,s.st_mtime_ns)
    if (old:=_seen.get(str(p))) and old[0]==key:return old[1]
    out={**dict.fromkeys(KEYS,0),"answers":0,"studio_bytes":0,"tool_bytes":0,"partial":False,"largest":0}
    with p.open("rb") as f:
        for line in f:
            if b'"tokens"' not in line and b'"sent"' not in line:continue
            try:d=json.loads(line)
            except ValueError:continue
            if d.get("kind")=="user" and isinstance(d.get("sent"),dict):out["studio_bytes"]+=_count(d["sent"].get("studio"))
            if d.get("kind")!="tokens":continue
            for k in KEYS:out[k]+=_count(d.get(k))
            out["answers"]+=1;out["tool_bytes"]+=_count(d.get("tool_bytes"));out["largest"]=max(out["largest"],_count(d.get("largest")))
            out["partial"]|="calls" not in d  # older rows of Codex hold only the last call of an answer
    if len(_seen)>5000:_seen.clear()
    _seen[str(p)]=(key,out);return out
def _add(a,b):
    for k in (*KEYS,"answers","studio_bytes","tool_bytes"):a[k]=a.get(k,0)+b[k]
    a["partial"]=a.get("partial",False) or b["partial"];return a

def project(root,chats,teams=()):
    """What the conversations of a project used: together, for each agent, each task of a team or workshop, and each conversation."""
    from .artifacts import _inside
    from .chats import FOLDER,IDENT
    base=_inside(root,FOLDER)[1];rows={}
    for c in chats:
        if IDENT.fullmatch(c["id"]) and (u:=_of(base/c["id"])) and u["answers"]:rows[c["id"]]={"id":c["id"],"title":c["title"],"profile":c["profile"],"provider":c["provider"],"account":c["account"],"updated":c["updated"],**u}
    agents={};whole={}
    for r in rows.values():_add(whole,r);a=agents.setdefault(r["profile"],{"profile":r["profile"],"provider":r["provider"],"account":r["account"]});_add(a,r)
    tasks=[]
    for ident,kind,title,members in teams:
        mine=[rows[m] for m in members if m in rows]
        if mine:
            t={"id":ident,"kind":kind,"title":title}
            for r in mine:_add(t,r)
            tasks.append(t)
    big=lambda v:sorted(v,key=lambda r:-(r["input"]-r["cached"]+r["output"]))
    return {"total":whole or None,"agents":big(agents.values()),"tasks":big(tasks)[:100],"chats":big(rows.values())[:100],"scope":"Conversations that are still in this project, as the programs reported them. Not the quota of a subscription."}
