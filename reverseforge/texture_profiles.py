"""Profiles: which models, in which order, for which textures. A person writes them, and what a person saw with their own eyes stands above every number.

    profiles()                      the ones of the engine and the ones of this computer
    get(id)                         one of them
    edit(id, ...)                   change the order, the scale or the goal, or add a rule for a kind of object, a material, a map or a goal
    drop(id, number)                take one rule out; remove(id) takes the whole profile of the person away
    pick(models, kind, scale, here) the first model of an order that is here and was made for this

The profile of a new folder (remaster) holds the views of the owner of this project by material and by map (texture_models.json, preferred): a preference of eyes, no measurement, and nothing that counts for every game.
alternatives: {goal: models} says which order counts when a folder asks for another goal. Without it, a rule of a person counts for every goal.

A rule has the place where it counts ({"object": "ground", "stuff": "stone", "map": "albedo"}) and what counts there: an order of models, a scale, a goal, or to keep the
original. A model that the order does not name is never taken in its place. Where none of them is here, the texture stays as it is, and the plan says so.
The notes and orders of a person lie only on this computer (texture-profiles.json beside the memory of the engine)."""
import json
import re
import time
from . import memory
from .evidence import is_link,load_object
from .largefiles import MIB

_IDENT=re.compile(r"[a-z0-9][a-z0-9-]{0,40}");MOST=100;KEYS=("name","goal","scale","models","alternatives","maps","rules","note","changed");MAPS=("keep","exact","ai")
def _views(p):
    """The views of the owner as rules. Those for colors name no map, so a texture whose map nobody knows gets them too; the others count only where a folder lets a model try such maps."""
    out=[]
    for v in p["views"]:
        color=v["map"]=="color";where={"stuff":v["stuff"],**({} if color else {"map":v["map"]})};note="Preferência visual do dono do projeto"+(". "+v["note"] if v.get("note") else "")
        if not v["models"]:out.append({"where":where,"keep":True,"note":note});continue
        rest=[] if not color or v.get("only") else [m for m in p["models"] if m not in v["models"]];out.append({"where":where,"models":[*v["models"],*rest],**({"alternatives":{**({} if v.get("only") else p["alternatives"]),**v.get("alternatives",{})}} if color else {}),"note":note})
    return out
def _engine():
    from .texture_advice import PREFERRED
    return {"remaster":{"name":"Remaster","goal":"remaster","scale":2,"models":list(PREFERRED["models"]),"alternatives":dict(PREFERRED["alternatives"]),"maps":"keep","rules":_views(PREFERRED),"note":PREFERRED["by"]},
        "fast":{"name":"Rápido","goal":"fast","scale":2,"models":["pbrify-span-v4"],"maps":"keep","rules":[],"note":"One small model for everything: for a first look, or a slow computer"}}
def _file():return memory._place().parent/"texture-profiles.json"
def _own():
    p=_file()
    if is_link(p) or not p.is_file():return {}
    d=load_object(p,4*MIB)
    if d.get("schema_version")!=1 or not isinstance(d.get("profiles"),dict):raise ValueError("The file with your texture profiles is damaged: "+str(p))
    return {k:check(v) for k,v in d["profiles"].items() if _IDENT.fullmatch(k)}
def _keep(v):
    p=_file();p.parent.mkdir(parents=True,exist_ok=True);new=p.with_name(p.name+".new");new.write_text(json.dumps({"schema_version":1,"profiles":v},ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n");new.replace(p)
def check(d):
    from .texture_advice import GOALS
    from .texture_sets import check_rules
    if not isinstance(d,dict) or set(d)-{*KEYS} or not isinstance(d.get("name"),str) or not 0<len(d["name"])<=80 or not d["name"].isprintable():raise ValueError("A profile has a name, and may have goal, scale, models, alternatives, maps, rules and note")
    if d.get("goal","remaster") not in GOALS or d.get("scale",2) not in (2,4) or type(d.get("scale",2)) is bool or d.get("maps","keep") not in MAPS or not isinstance(d.get("note",""),str) or len(d.get("note",""))>1000:raise ValueError("A profile asks for a goal, a scale of 2 or 4, or maps (keep, exact, ai) that do not exist")
    order(d.get("models",[]));others(d.get("alternatives",{}));check_rules(d.get("rules",[]));return d
def order(v):
    """A list of models for an order. Ones that make another map, such as PBRify Normal V3, enlarge nothing and do not belong here."""
    from .upscale import MAPS,MODELS
    if not isinstance(v,list) or len(v)>20 or len(set(map(str,v)))!=len(v):raise ValueError("Give the models in their order, each once")
    if m:=next((m for m in v if m in MAPS),None):raise ValueError(f"{MAPS[m]['name']} makes a {MAPS[m]['does']} map from a color texture (texture-map) and enlarges nothing")
    if m:=next((m for m in v if m not in MODELS),None):raise ValueError(f"No model of the list: {m} (texture-models)")
    return v
def others(v):
    """{goal: an order of models} for the goals that are not the one of the profile."""
    from .texture_advice import GOALS
    if not isinstance(v,dict) or set(v)-set(GOALS) or not all(v.values()):raise ValueError("alternatives: {goal: models}")
    for m in v.values():order(m)
    return v
def profiles():
    """{id: profile}. One of the person with the same id stands for the one of the engine."""
    return {**{k:{**v,"from":"engine"} for k,v in _engine().items()},**{k:{**v,"from":"person"} for k,v in _own().items()}}
def get(ident):
    v=profiles()
    if ident not in v:raise ValueError("Unknown texture profile. There are: "+", ".join(v))
    return {"id":ident,**v[ident]}
def _start(ident,own):return {k:v for k,v in (own.get(ident) or _engine().get(ident,{"name":ident,"goal":"remaster","scale":2,"models":list(_engine()["remaster"]["models"]),"alternatives":{},"maps":"keep","rules":[],"note":""})).items()}
def copy(ident,name):
    """A profile of the person that begins as another one."""
    own=_own();d={k:v for k,v in get(ident).items() if k not in ("id","from")};base=re.sub(r"[^a-z0-9]+","-",name.casefold().translate(str.maketrans("áàâãéêíóôõúüç","aaaaeeiooouuc"))).strip("-")[:36] if isinstance(name,str) else ""
    if not base:raise ValueError("Give the profile a name with letters")
    have=profiles();new=next(x for x in (base,*(f"{base}-{i}" for i in range(2,MOST+3))) if x not in have)
    if len(own)>=MOST:raise ValueError(f"At most {MOST} profiles")
    own[new]=check({**d,"name":name.strip(),"changed":int(time.time())});_keep(own);return get(new)
def edit(ident,*,name=None,goal=None,scale=None,models=None,maps=None,note=None,where=None,rule=None,number=None):
    """Change a profile, or make one. number: put the rule in the place of this one (the first is 1). With where the change is one rule for some textures: rule has models, scale, goal, keep, model or note. A rule for the same textures takes the place of the old one."""
    if not isinstance(ident,str) or not _IDENT.fullmatch(ident):raise ValueError("An id has small letters, digits and -")
    own=_own();d=_start(ident,own)
    if ident not in own and len(own)>=MOST:raise ValueError(f"At most {MOST} profiles")
    if where is not None:
        if not rule:raise ValueError("Say what counts there: models, scale, goal, note or keep")
        v=list(d.get("rules",[]))
        if number is not None and (type(number) is not int or not 1<=number<=len(v)):raise ValueError("This profile has no such rule (the first is 1)")
        if number:v[number-1]={"where":where,**rule};d["rules"]=[x for i,x in enumerate(v) if i==number-1 or x["where"]!=where]
        else:d["rules"]=[x for x in v if x["where"]!=where]+[{"where":where,**rule}]
    d.update({k:v for k,v in (("name",name),("goal",goal),("scale",scale),("models",models),("maps",maps),("note",note)) if v is not None});d["changed"]=int(time.time());own[ident]=check(d);_keep(own);return get(ident)
def drop(ident,number):
    """Take one rule out. Of a profile of the engine this makes one of the person, and removing that brings the first back."""
    own=_own()
    if ident not in profiles() or type(number) is not int or not 1<=number<=len(_start(ident,own).get("rules",[])):raise ValueError("This profile has no such rule (the first is 1)")
    own[ident]=_start(ident,own);own[ident]["rules"].pop(number-1);own[ident]["changed"]=int(time.time());_keep(own);return get(ident)
def remove(ident):
    own=_own()
    if ident not in own:raise ValueError("Only a profile of yours can be removed")
    own.pop(ident);_keep(own);return {"status":"removed","id":ident,"now":"the one of the engine" if ident in _engine() else None}
def fits(m,kind,scale):
    from .upscale import MODELS,reads
    return reads(m,kind) and MODELS[m]["scale"]>=scale
def pick(models,kind,scale,here):
    """The first of an order that is here and was made for this, or None. A file that the person brought can stand for a model of the list (stands_for)."""
    from .upscale import MODELS
    for m in models:
        if m in here and fits(m,kind,scale):return m
        if own:=next((x for x in here if x in MODELS and MODELS[x].get("stands_for")==m and fits(x,kind,scale)),None):return own
    return None

def main(a):
    """texture-profile of the command line."""
    from .texture_kinds import _pairs
    if a.action=="list":return {"profiles":[{"id":k,**{x:v.get(x) for x in ("name","from","goal","scale","models","maps","note")},"rules":len(v.get("rules",[]))} for k,v in profiles().items()],"kept_in":str(_file())}
    if not a.profile:raise ValueError("Name a profile (texture-profile list)")
    if a.action=="show":return get(a.profile)
    if a.action=="copy":return copy(a.profile,a.name)
    if a.action=="remove":return remove(a.profile) if a.rule is None else drop(a.profile,a.rule)
    where=_pairs(a.where) or None;what={k:v for k,v in (("goal",a.goal),("scale",a.scale),("models",a.models),("note",a.note)) if v is not None}
    if where is None:
        if a.keep:raise ValueError("Say which textures keep the original, with --where")
        return edit(a.profile,name=a.name,maps=a.maps,**what)
    if a.name or a.maps:raise ValueError("name and maps are for the whole profile, without --where")
    return edit(a.profile,where=where,rule={**what,**({"keep":True} if a.keep else {})})
