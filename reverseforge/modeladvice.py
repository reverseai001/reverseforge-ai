"""Which model and effort fit a job. It joins two things: what the providers say about their models, and the models that an account has.
Nothing is measured here, no model is asked and nothing is changed: a person takes the advice or does not. What is not known is said."""
from __future__ import annotations
import re

CHECKED="2026-12-30"  # the day on which a person or an agent read these pages. Change it only after reading them again
SOURCES={"claude":{"name":"Claude Code: Model configuration","url":"https://code.claude.com/docs/en/model-config"},"codex":{"name":"Codex: Subagents, Models","url":"https://developers.openai.com/codex/subagents"}}
# From the lightest to the most capable, as those pages put them. The text about each one is in the window, by this name.
FAMILIES={"claude":("haiku","sonnet","opus","fable"),"codex":("luna","sol","astra")}
_IS={"claude":re.compile(r"(?:claude-)?(haiku|sonnet|opus|fable)(?:-([\d.-]+))?"),"codex":re.compile(r"gpt-([\d.]+)-(luna|sol|astra)")}
EFFORTS=("minimal","low","medium","high","xhigh","max")
# What a job needs: the family of each provider, and the effort. Luna starts at high because its page says so. Terra is not here: its page speaks of texts, pictures and the use of a computer.
NEEDS={"light":({"claude":"sonnet","codex":"luna"},"low"),"scoped":({"claude":"sonnet","codex":"sol"},"medium"),"usual":({"claude":"opus","codex":"sol"},"medium"),"deep":({"claude":"opus","codex":"sol"},"high")}
_START={"luna":"high"}

def need(role,size,asks):
    """role: plan, build, review, check or chat. size as teams.measure gives it. asks: the words are a question."""
    if asks:return "light"
    if size=="small":return "scoped"
    return "deep" if role=="review" or role=="plan" and size=="large" else "usual"

def family(provider,ident):
    """(name, version) of a model that the pages speak about, or None."""
    if not (m:=_IS[provider].fullmatch(ident) if provider in _IS else None):return None
    name,version=(m[1],m[2]) if provider=="claude" else (m[2],m[1]);return name,tuple(int(x) for x in re.findall(r"\d+",version or "999"))  # a name without a number is the newest one

def _effort(want,have):
    """The wanted level, or else the nearest lower one. Never a higher one, because that spends more."""
    v=[x for x in EFFORTS[:EFFORTS.index(want)+1] if x in have];return v[-1] if v else None

def advise(provider,options,roles,size,asks):
    """options as agents.options gives them. For each role: the model (None: the account decides), the effort, what the job needs, and a lighter and a stronger model that this account has."""
    best={}
    for m in options["models"]:
        if (f:=family(provider,m["id"])) and (f[0] not in best or f[1]>best[f[0]][0]):best[f[0]]=(f[1],m)
    line=[x for x in FAMILIES.get(provider,()) if x in best];default=next((m for m in options["models"] if m["default"]),None);out={}
    row=lambda f:{"id":best[f][1]["id"],"name":best[f][1]["name"],"family":f}
    for role in roles:
        kind=need(role,size,asks);families,level=NEEDS[kind];want=families.get(provider)
        if want in line:
            n=line.index(want);m=best[want][1];out[role]={"need":kind,"model":row(want),"effort":_effort(_START.get(want,level),m["efforts"]),"lighter":row(line[n-1]) if n else None,"stronger":row(line[n+1]) if n+1<len(line) else None,"why":None}
        else:out[role]={"need":kind,"model":None,"effort":_effort(level,default["efforts"]) if default else None,"lighter":None,"stronger":None,"why":"absent" if line else "unknown"}
    return {"checked":CHECKED,"source":SOURCES.get(provider),"listed":options["source"]=="program","default":default and {"id":default["id"],"name":default["name"]},"roles":out}

def refused(options,model,effort):
    """Why this pair cannot be used, or None. Only a list that comes from the program itself can refuse."""
    if options["source"]!="program" or not options["models"]:return None
    m=next((x for x in options["models"] if x["id"]==model),None) if model else next((x for x in options["models"] if x["default"]),None)
    if model and m is None:return "The program does not offer this model to the account now: "+model+". Choose another one. Nothing was sent"
    if effort and m and m["efforts"] and effort not in m["efforts"]:return f"The model {m['name']} does not have this effort: {effort}. Choose another one. Nothing was sent"
    return None
