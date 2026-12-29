"""Which mods a linked game has, as the mod managers of the person wrote it down. Only their notes are read; nothing is changed or started.

    Mod Organizer 2   ModOrganizer.ini, profiles/NAME/modlist.txt, mods/NAME/meta.ini. Active, disabled, order, version, same files
    Vortex            vortex.deployment*.json, which it leaves in the game: what is deployed there now, and what waits in its folder
    The Studio        what was installed with modinstall.py
    plugins.txt       which plugins of a Bethesda game are active, and which masters they name in their headers

The private database of Vortex and the one of the Nexus Mods App are not read: their formats are internal, and the first can hold keys.
A mod counts as absent only if a manager was read and every mod in it is known by its number of the site. Else the state is unknown.
"""
import json
import os
import re
import struct
import time
from pathlib import Path
from . import games,modinstall,projects,stores
from .evidence import is_link,load_object
from .largefiles import MIB

MOST=5000;MOST_NAMES=300000;MOST_PLUGINS=4096
NEXUS={"skyrimse":"skyrimspecialedition","skyrim":"skyrim","skyrimvr":"skyrimspecialedition","fallout4":"fallout4","fallout4vr":"fallout4","falloutnv":"newvegas","newvegas":"newvegas","fallout3":"fallout3","oblivion":"oblivion","morrowind":"morrowind","enderal":"enderal","enderalse":"enderalspecialedition","starfield":"starfield","witcher3":"witcher3","cyberpunk2077":"cyberpunk2077","stardewvalley":"stardewvalley","eldenring":"eldenring","baldursgate3":"baldursgate3"}
# Name of the folder below LOCALAPPDATA, by a file that only this game has.
BETHESDA={"data/skyrim.esm":("Skyrim Special Edition","Skyrim"),"data/fallout4.esm":("Fallout4",),"data/starfield.esm":("Starfield",),"data/falloutnv.esm":("FalloutNV",),"data/fallout3.esm":("Fallout3",),"data/oblivion.esm":("Oblivion",)}

def _local(name="LOCALAPPDATA",sub="AppData/Local"):return Path(os.environ.get(name) or Path.home()/sub)
def _same(a,b):
    try:return os.path.normcase(os.path.realpath(a)).rstrip("\\/")==os.path.normcase(os.path.realpath(b)).rstrip("\\/")
    except (OSError,ValueError):return False
def _text(p,most=4*MIB):
    if is_link(p) or not p.is_file() or p.stat().st_size>most:raise ValueError("Not a readable note")
    raw=p.read_bytes()
    try:return raw.decode("utf-8-sig")
    except UnicodeDecodeError:return raw.decode("cp1252","replace")
def _ini(p):
    """The settings files of Qt: {section: {key: value}}. Unknown forms stay as text."""
    out={};now=out.setdefault("",{})
    for line in _text(p).splitlines():
        line=line.strip()
        if m:=re.fullmatch(r"\[(.+)\]",line):now=out.setdefault(m[1].casefold(),{})
        elif "=" in line and line[:1] not in ";#":
            k,v=line.split("=",1);v=v.strip()
            if m:=re.fullmatch(r"@ByteArray\((.*)\)",v):
                v=re.sub(r"(?:\\x[0-9a-fA-F]{1,2})+",lambda m:bytes(int(x,16) for x in re.findall(r"\\x([0-9a-fA-F]{1,2})",m[0])).decode("utf-8","replace"),m[1])
            else:v=re.sub(r"\\x([0-9a-fA-F]{1,4})",lambda m:chr(int(m[1],16)),v.strip('"'))
            now.setdefault(k.strip().casefold(),v.replace("\\\\","\\"))
    return out
def _clean(v,most=200):return " ".join("".join(c if c.isprintable() else " " for c in v).split())[:most] if isinstance(v,str) and v.strip() else None
def _newer(have,new):
    """True, False, or None when these are no plain numbers."""
    n=[re.fullmatch(r"[vVfd]?(\d+(?:\.\d+)*)[a-z]?",x or "") for x in (have,new)]
    if not all(n):return None if have!=new or not have else False
    a,b=([int(y) for y in x[1].split(".")] for x in n);w=max(len(a),len(b));return b+[0]*(w-len(b))>a+[0]*(w-len(a))

# ---- Mod Organizer 2

def _organizers():
    base=_local()/"ModOrganizer";return [p/"ModOrganizer.ini" for p in sorted(base.iterdir()) if p.is_dir() and not is_link(p) and (p/"ModOrganizer.ini").is_file()][:50] if base.is_dir() else []
def _organizer(ini,folder,profile=None):
    """One instance for this game, or None. profile: another one than the chosen one."""
    d=_ini(ini);g=d.get("general",{});s=d.get("settings",{})
    if folder is not None and not _same(g.get("gamepath",""),folder):return None
    base=Path(s["base_directory"]) if s.get("base_directory") else ini.parent;at=lambda k,n:Path(s[k].replace("%BASE_DIR%",str(base))) if s.get(k) else base/n
    mods=at("mod_directory","mods");profiles=at("profiles_directory","profiles");names=sorted(p.name for p in profiles.iterdir() if p.is_dir()) if profiles.is_dir() else [];now=profile or g.get("selected_profile")
    if now not in names:raise ValueError("The profile of Mod Organizer 2 is not there")
    rows=[];lines=[x for x in _text(profiles/now/"modlist.txt").splitlines() if x[:1] in "+-"]  # the first line wins over all others
    for n,line in enumerate(lines[:MOST]):
        name=line[1:]
        if name.endswith("_separator"):continue
        try:m=_ini(mods/name/"meta.ini") if (mods/name/"meta.ini").is_file() else {}
        except (OSError,ValueError):m={}
        i=m.get("general",{});number=i.get("modid","");number=number if re.fullmatch("[1-9][0-9]{0,8}",number) else None;domain=NEXUS.get((i.get("gamename") or g.get("gamename") or "").replace(" ","").casefold());version=_clean(i.get("version"),60);new=_clean(i.get("newestversion"),60)
        rows.append({"manager":"mo2","name":_clean(name) or "?","state":"active" if line[0]=="+" else "disabled","nexus":number if i.get("repository","Nexus") in ("Nexus","") else None,"domain":domain,"version":version,"newest":new,"update":_newer(version,new) if new else None,"priority":len(lines)-n,"here":(mods/name).is_dir()})
    return {"manager":"mo2","where":str(ini.parent),"profile":now,"profiles":names,"rows":rows,"_mods":mods,"_profile":profiles/now}
def _overlaps(mods,rows):
    """Paths that several active mods bring. The one with the higher priority wins; only names are read."""
    seen={};n=0;partial=False
    for r in sorted((r for r in rows if r["state"]=="active"),key=lambda r:-r["priority"]):
        base=mods/r["name"]
        for at,folders,files in os.walk(base):
            folders[:]=[f for f in folders if not is_link(Path(at)/f)]
            for f in files:
                n+=1;rel=os.path.relpath(os.path.join(at,f),base).replace("\\","/")
                if rel.casefold() not in ("meta.ini",) and not rel.casefold().startswith(("fomod/","readme")):seen.setdefault(rel.casefold(),[]).append(r["name"])
            if n>MOST_NAMES:partial=True;break
        if partial:break
    pairs={}
    for path,who in seen.items():
        for other in who[1:]:x=pairs.setdefault((who[0],other),{"winner":who[0],"other":other,"count":0,"files":[]});x["count"]+=1;x["files"]=(x["files"]+[path])[:5]
    return sorted(pairs.values(),key=lambda x:-x["count"])[:200],partial

# ---- Vortex

def _vortex(folder):
    """The notes that Vortex leaves where it deploys. A mod in its folder that is not in them is not in the game now."""
    found=[]
    for at in (folder,*(p for p in sorted(Path(folder).iterdir()) if p.is_dir() and not is_link(p))):
        try:found+=[p for p in sorted(at.iterdir()) if re.fullmatch(r"vortex\.deployment(\.[A-Za-z0-9_-]+)?\.json",p.name) and p.is_file()]
        except OSError:continue
    if not found:return None
    names={};stage=None;when=0
    for p in found[:20]:
        d=load_object(p,64*MIB);when=max(when,int(d["deploymentTime"]/1000) if isinstance(d.get("deploymentTime"),(int,float)) else 0);stage=stage or (d.get("stagingPath") if isinstance(d.get("stagingPath"),str) else None)
        for f in d.get("files") or []:
            if isinstance(f,dict) and isinstance(f.get("source"),str):names[f["source"]]=names.get(f["source"],0)+1
    waits=[]
    if stage and Path(stage).is_dir():waits=[p.name for p in sorted(Path(stage).iterdir()) if p.is_dir() and not is_link(p) and p.name not in names and not p.name.startswith("__")][:MOST]
    rows=[]
    for name,state in [*((n,"active") for n in sorted(names)),*((n,"disabled") for n in waits)][:MOST]:
        # NAME-number-version-time, as the files of Nexus Mods are called. Other names say no number.
        m=re.fullmatch(r"(.+?)-([1-9]\d{0,8})-([\w-]+?)-(1\d{9})(?:\.\d+)?",name);rows.append({"manager":"vortex","name":_clean((m[1] if m else name).replace("_"," ")) or "?","state":state,"nexus":m[2] if m else None,"domain":None,"version":m[3].replace("-",".") if m else None,"newest":None,"update":None,"priority":None,"here":True,"files":names.get(name)})
    return {"manager":"vortex","where":str(folder),"profile":None,"deployed":when or None,"rows":rows}

# ---- plugins of the games of Bethesda

def masters(path):
    """The files that a plugin needs, from its own header. Nothing else of it is read."""
    with Path(path).open("rb") as f:
        head=f.read(24)
        if len(head)<24 or head[:4]!=b"TES4":raise ValueError("Not a plugin")
        size=struct.unpack_from("<I",head,4)[0];old=head[20:24]==b"HEDR"  # Oblivion has a shorter header
        body=(head[20:] if old else b"")+f.read(min(size,MIB))
    out=[];at=0
    while at+6<=len(body):
        kind,n=struct.unpack_from("<4sH",body,at);at+=6
        if kind==b"MAST":out.append(body[at:at+n].split(b"\0",1)[0].decode("cp1252","replace"))
        at+=n
    return out[:255]
def _load_order(folder,profile,mods):
    """What plugins.txt says, and which masters are not there. mods: (folder, active names by priority, disabled ones) of Mod Organizer 2."""
    low=lambda p:next((e for e in Path(folder).iterdir() if e.name.casefold()==p),None);data=low("data")
    if data is None:return None
    plugins=lambda at:{p.name.casefold():p for p in Path(at).iterdir() if p.suffix.casefold() in (".esp",".esm",".esl")} if Path(at).is_dir() else {}
    where=plugins(data);game=next((v for k,v in BETHESDA.items() if k.split("/")[1] in where),None)
    if game is None:return None
    note=profile/"plugins.txt" if profile else next((p for n in game if (p:=_local()/n/"plugins.txt").is_file()),None)
    if note is None or not note.is_file():return {"note":None,"plugins":[],"missing":[]}
    lines=[x.strip() for x in _text(note).splitlines() if x.strip() and not x.startswith("#")][:MOST_PLUGINS];star=any(x.startswith("*") for x in lines);rows=[{"name":x.lstrip("*"),"active":x.startswith("*") or not star} for x in lines]
    off={}
    if mods:
        for n in reversed(mods[1]):where.update(plugins(mods[0]/n))
        for n in mods[2]:off.update({k:n for k in plugins(mods[0]/n)})
    on={r["name"].casefold() for r in rows if r["active"]}|{n for n in where if n in {k.split("/")[1] for k in BETHESDA} or n in ("update.esm","dawnguard.esm","hearthfires.esm","dragonborn.esm") or n.startswith(("cc","dlc"))};lost=[]
    for r in rows:
        if not r["active"]:continue
        p=where.get(r["name"].casefold())
        if p is None:lost.append({"plugin":r["name"],"needs":None,"why":"not_there"});continue
        try:need=masters(p)
        except (OSError,ValueError):continue
        lost+=[{"plugin":r["name"],"needs":n,**({"why":"not_active"} if n.casefold() in where else {"why":"mod_disabled","mod":off[n.casefold()]} if n.casefold() in off else {"why":"not_there"})} for n in need if n.casefold() not in on]
    return {"note":str(note),"plugins":rows,"missing":lost[:200]}

# ---- all of it

def read(root,game,*,folder=None,profile=None,authorized):
    """Look now and keep the answer for this game. folder: a Mod Organizer 2 that is not in its usual place."""
    if not authorized:raise ValueError("Explicit permission required")
    root=projects._root(root);d=games.load(root,game);at=Path(d["folder"])
    if not at.is_dir():raise ValueError("The folder of this game is not there now")
    old=known(root,game) or {};folder=folder or old.get("chosen");told=[];rows=[];overlaps=[];part=False;use=None
    inis=[Path(folder)/"ModOrganizer.ini"] if folder else _organizers()
    if folder and not inis[0].is_file():raise ValueError("Choose the folder with ModOrganizer.ini")
    for ini in inis:
        try:x=_organizer(ini,at,profile)
        except (OSError,ValueError) as e:told.append({"manager":"mo2","state":"failed","where":str(ini.parent),"reason":str(e)[:200]});continue
        if x is None:
            if folder:raise ValueError("This Mod Organizer 2 is for another game")
            continue
        told.append({"manager":"mo2","state":"read",**{k:x[k] for k in ("where","profile","profiles")},"mods":len(x["rows"])});rows+=x["rows"]
        if use is None:use=x;overlaps,part=_overlaps(x["_mods"],x["rows"])
    if not any(t["manager"]=="mo2" for t in told):told.append({"manager":"mo2","state":"not_found"})
    try:v=_vortex(at)
    except (OSError,ValueError) as e:v=None;told.append({"manager":"vortex","state":"failed","reason":str(e)[:200]})
    else:told.append({"manager":"vortex","state":"read","where":v["where"],"deployed":v["deployed"],"mods":len(v["rows"])} if v else {"manager":"vortex","state":"not_found"})
    if v:rows+=v["rows"]
    told.append({"manager":"nexusapp","state":"not_supported"})
    for i in modinstall.listing(root,game)["installs"]:
        if i["state"]=="installed":rows.append({"manager":"studio","name":i["title"],"state":"active","nexus":None,"domain":None,"version":None,"newest":None,"update":None,"priority":None,"here":True,"files":i["files"]})
    try:order=_load_order(at,use and use["_profile"],use and (use["_mods"],[r["name"] for r in sorted(use["rows"],key=lambda r:-r["priority"]) if r["state"]=="active"],[r["name"] for r in use["rows"] if r["state"]!="active"]))
    except (OSError,ValueError) as e:order={"note":None,"plugins":[],"missing":[],"problem":str(e)[:200]}
    out={"schema_version":1,"at":int(time.time()),"chosen":str(folder) if folder else None,"managers":told,"mods":rows,"overlaps":overlaps,"partial":part,"order":order}
    stores._write(root,games._path(root,game,"mods.json"),out);return out
def known(root,game):
    """What was read last, or None."""
    p=games._path(root,game,"mods.json")
    if not p.is_file():return None
    try:d=load_object(p,64*MIB)
    except (OSError,ValueError):return None
    return d if d.get("schema_version")==1 else None
def state(inventory,mod,game=None):
    """active, disabled, update, absent or unknown, for a mod of a search. game: the name of the game in the address of Nexus Mods."""
    if not inventory:return {"state":"unknown","why":"not_read"}
    rows=inventory["mods"];provider,_,ident=mod["id"].partition(":");plain=lambda v:re.sub(r"[\W_]","",(v or "").casefold())
    hit=[r for r in rows if provider=="nexus" and r["nexus"]==ident and (game is None or r["domain"] in (None,game))]
    if hit:
        r=max(hit,key=lambda r:(r["state"]=="active",r["priority"] or 0));return {"state":"disabled" if r["state"]!="active" else "update" if r["update"] else "active","name":r["name"],"version":r["version"],"manager":r["manager"]}
    twin=next((r for r in rows if plain(r["name"]) and plain(r["name"])==plain(mod.get("title"))),None)
    if twin:return {"state":"unknown","why":"same_name","name":twin["name"],"manager":twin["manager"]}
    read_=any(m["state"]=="read" for m in inventory["managers"])
    if provider=="nexus" and read_ and all(r["nexus"] for r in rows):return {"state":"absent"}
    return {"state":"unknown","why":"other_source" if provider!="nexus" else "no_numbers" if read_ else "no_manager"}
def brief(inventory,most=60):
    """For agents: names, versions and states, with as few words as possible."""
    if not inventory:return None
    rows=[f"{r['name']}{' '+r['version'] if r['version'] else ''}" for r in inventory["mods"] if r["state"]=="active"];lost=(inventory["order"] or {}).get("missing",[])
    return {"active":rows[:most],**({"more_active":len(rows)-most} if len(rows)>most else {}),"disabled":sum(r["state"]!="active" for r in inventory["mods"]),**({"missing_masters":[f"{x['plugin']} needs {x['needs'] or 'itself'}" for x in lost[:20]]} if lost else {}),"read_at":time.strftime("%Y-%m-%d",time.gmtime(inventory["at"]))}
