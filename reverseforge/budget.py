"""How much an agent gets to read, and how much it really read. All numbers come from the programs or are counted here.

Tokens from a cache are not new input, and no number here is the quota of a subscription. docs/TOKENS.md has the measurements."""

# What a conversation may put in front of the agent. Codex has tools of its own that the Studio does not show or use: agents
# below the agent, goals, apps, plugins. "deep" leaves each program as its maker ships it.
_QUIET={"features":{"multi_agent":False,"goals":False,"apps":False,"plugins":False}}
PROFILES={
    "economy":{"answer":8_000,"notes":1_500,"finders":False,"codex":{"features":{**_QUIET["features"],"view_image":False},"skills":{"include_instructions":False}}},
    "balanced":{"answer":24_000,"notes":4_000,"finders":True,"codex":{**_QUIET,"skills":{"include_instructions":False}}},
    "deep":{"answer":None,"notes":6_000,"finders":True,"codex":{}},
}
KEYS=("input","cached","written","output","calls")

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

ORDER=("search","advice","plan","build","fix","review","check")  # as a task goes
SUMS=(*KEYS,"studio_bytes","tool_bytes")
def add(rows):
    out={**dict.fromkeys(SUMS,0),"answers":0,"partial":False,"largest":0,"ms":0}
    for r in rows:
        for k in SUMS:out[k]+=r[k]
        out["answers"]+=1;out["partial"]|=r["partial"];out["largest"]=max(out["largest"],r["largest"]);out["ms"]+=r["ms"] or 0
    return out
def fresh(r):return max(0,r["input"]-r["cached"])+r["output"]

def project(root,chats,teams=(),running=()):
    """What the agents used in a project, also in conversations that were deleted: together, by account, model, phase, day, task and conversation."""
    from . import usagelog
    from .artifacts import _inside
    from .chats import FOLDER,IDENT
    base=_inside(root,FOLDER)[1];chats=[c for c in chats if IDENT.fullmatch(c["id"])];owner={m:(i,kind,title) for i,kind,title,members in teams for m in members}
    usagelog.sync(root,[{**c,"task":owner[c["id"]][0] if c["id"] in owner else None} for c in chats],lambda i:base/i,running)
    rows=usagelog.rows(root);here={c["id"]:c for c in chats};named={i:(kind,title) for i,kind,title,_ in teams};account={c["profile"]:c["account"] for c in chats}
    def by(key,more=lambda k:{}):
        groups={}
        for r in rows:groups.setdefault(key(r),[]).append(r)
        return sorted(({**more(k),**add(v)} for k,v in groups.items() if k is not None),key=lambda r:-fresh(r))
    gone=[r for r in rows if r["chat"] not in here]
    kind=lambda i:named.get(i,("team" if i.startswith("T-") else "work",None))
    return {"total":add(rows) if rows else None,"agents":[{**x,"account":account.get(x["profile"])} for x in by(lambda r:(r["profile"],r["provider"]),lambda k:{"profile":k[0],"provider":k[1]})],"models":by(lambda r:(r["provider"],r["model"],r["effort"]),lambda k:dict(zip(("provider","model","effort"),k))),
        "phases":by(lambda r:r["phase"] or ("unknown" if r["task"] else "chat"),lambda k:{"phase":k}),"tasks":by(lambda r:r["task"],lambda k:{"id":k,"kind":kind(k)[0],"title":kind(k)[1],"phases":[{"phase":p,**add(v)} for p in sorted({r["phase"] for r in rows if r["task"]==k},key=lambda p:ORDER.index(p) if p in ORDER else 99) for v in [[r for r in rows if r["task"]==k and r["phase"]==p]]]})[:100],
        "chats":by(lambda r:r["chat"] if r["chat"] in here else None,lambda k:{"id":k,**{x:here[k][x] for x in ("title","profile","provider","account","updated")}})[:100],"days":sorted(by(lambda r:r["at"]//86400 if r["at"] else None,lambda k:{"day":86400*k}),key=lambda r:r["day"])[-60:],
        "removed":{**add(gone),"chats":len({r["chat"] for r in gone})} if gone else None,"since":min((r["at"] for r in rows if r["at"]),default=None),"scope":"Every answer of this project, as the programs reported it, also of deleted conversations. Not the quota of a subscription."}
