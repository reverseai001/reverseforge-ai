"""Which mods a linked game has, as the mod managers of the person wrote it down. Only their notes are read; nothing is changed or started.

    Mod Organizer 2   ModOrganizer.ini, profiles/NAME/modlist.txt, mods/NAME/meta.ini. Active, disabled, order, version, same files
    Vortex            vortex.deployment*.json, which it leaves in the game: what is deployed there now, and what waits in its folder
    r2modman          and the Thunderstore Mod Manager, which is made from it: profiles/NAME/mods.yml of a game. Active, disabled, version, dependencies
    The Studio        what was installed with modinstall.py, with the mod of a site when the file came from the library
    plugins.txt       which plugins of a Bethesda game are active, and which masters they name in their headers

The private database of Vortex and the one of the Nexus Mods App are not read: their formats are internal, and the first can hold keys.
Nexus Mods ended its app in January 2026 (https://www.nexusmods.com/gearsofwar/news/15424), so no reader is planned for it.
A mod counts as absent only if a manager for its site was read and every mod in it is known by its number or name of that site. Else the state is unknown.
"""
import json
import os
import re
import struct
import time
from pathlib import Path,PurePosixPath
from . import gamefind,games,modinstall,modlibrary,projects,stores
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

# Where people put a portable one: the folder of its installer first. Only these names are looked at; no disk is searched.
FOLDERS=("Modding/MO2","MO2","ModOrganizer2","ModOrganizer","Mod Organizer 2","Mod Organizer","Games/MO2","Games/Mod Organizer 2","Program Files/Mod Organizer 2","Program Files/ModOrganizer2")
def _programs():
    """{name: folder or None} of the installed programs, as Windows lists them. Nothing outside Windows."""
    return {v["displayname"].casefold():v.get("installlocation","").strip('" ') or None for v in gamefind.registry(r"Software\Microsoft\Windows\CurrentVersion\Uninstall").values() if v.get("displayname")}
def _below(base):
    try:return [p for p in sorted(Path(base).iterdir()) if p.is_dir() and not is_link(p)][:200]
    except OSError:return []
def _organizers(game,programs):
    """Files ModOrganizer.ini by what the program itself notes and in the usual folders, and where was looked: ([ini], [{how,places,found}], program)."""
    base=_local()/"ModOrganizer";program=None;out=[];looked=[];seen=set()
    def look(how,places,told=None):
        nonlocal program
        n=0
        for p in places:
            try:
                if (p/"ModOrganizer.exe").is_file():program=program or str(p)
                ini=p/"ModOrganizer.ini";key=os.path.normcase(os.path.realpath(ini))
                if not ini.is_file():continue
            except (OSError,ValueError):continue
            n+=1
            if key not in seen:seen.add(key);out.append(ini)
        looked.append({"how":how,"places":[str(p) for p in (places if told is None else told)][:60],"found":n})
    look("instances",_below(base),[base])
    link=gamefind.registry(r"Software\Classes\nxm\shell\open\command").get("",{}).get("","");m=re.match(r'\s*(?:"([^"]+)"|(.+?\.exe))',link,re.I);exe=Path((m[1] or m[2]).replace("\\\\","\\")) if m else None;handler=exe.parent if exe and exe.name.casefold() in ("nxmhandler.exe","modorganizer.exe") else None
    noted=[handler] if handler else []
    for note in (base/"nxmhandler.ini",*([handler/"nxmhandler.ini"] if handler else [])):
        try:noted+=[Path(x.strip().strip('"').replace("\\\\","\\")).parent for x in re.findall(r"(?im)=\s*(.+?modorganizer\.exe)\b",_text(note))]
        except (OSError,ValueError):continue
    look("links",list(dict.fromkeys(noted)));look("installed",[Path(v) for k,v in programs.items() if k.startswith("mod organizer") and v])
    look("usual",list(dict.fromkeys([d/n for d in gamefind.drives() for n in FOLDERS]+[d/n for d in (game,*list(game.parents)[:3]) for n in FOLDERS[1:6]])))
    return out[:50],looked,program
def _chosen(folder):
    """The files ModOrganizer.ini of a folder that the person chose: in it, one level below, or beside its folder of mods or profiles."""
    p=Path(folder)
    for places in ([p],_below(p),[p.parent] if p.name.casefold() in ("mods","profiles","downloads","overwrite") else []):
        if found:=[x/"ModOrganizer.ini" for x in places if (x/"ModOrganizer.ini").is_file()]:return found
    return [x/"ModOrganizer.ini" for x in _below(_local()/"ModOrganizer") if (x/"ModOrganizer.ini").is_file()] if (p/"ModOrganizer.exe").is_file() else []
class _Other(Exception):"""An instance for another folder: (state, name of its game, folder of its game)."""
def _organizer(ini,folder,profile=None,exe=None,chosen=False):
    """One instance. For another folder it is refused, unless the person chose it and that folder has the program of this game. profile: another one than the chosen one."""
    d=_ini(ini);g=d.get("general",{});s=d.get("settings",{})
    where=g.get("gamepath","");copy=None
    if not _same(where,folder):
        same=bool(where) and any((Path(where)/n).is_file() and (Path(folder)/n).is_file() for n in ((exe,) if exe else ("Data/"+k.split("/")[1].title().replace(".Esm",".esm") for k in BETHESDA)))
        if not (same and chosen):raise _Other("other_copy" if same else "other_game",_clean(g.get("gamename")),where)
        copy=where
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
    return {"manager":"mo2","where":str(ini.parent),"profile":now,"profiles":names,"copy":copy,"rows":rows,"_mods":mods,"_profile":profiles/now}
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
    found=[];level=[Path(folder)];left=4000
    for _ in range(6):  # for example Game/Content/Paks/~mods
        below=[]
        for at in level[:left]:
            try:
                for e in os.scandir(at):
                    if e.is_dir(follow_symlinks=False):
                        if not is_link(e):below.append(Path(e.path))
                    elif re.fullmatch(r"vortex\.deployment(\.[A-Za-z0-9_-]+)?\.json",e.name) and e.is_file(follow_symlinks=False):found.append(Path(e.path))
            except OSError:continue
        left-=len(level[:left]);level=sorted(below)
        if left<1 or not level:break
    found.sort(key=lambda p:(len(p.parts),p))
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

def _no_vortex(programs):
    """Without a note in this game: is Vortex on this computer, and for which games does it keep mods in its own folder? Its database is not read."""
    at=_local("APPDATA","AppData/Roaming")/"Vortex"
    if not at.is_dir() and "vortex" not in programs:return {"manager":"vortex","state":"not_found"}
    return {"manager":"vortex","state":"not_deployed","games":[p.name for p in _below(at) if (p/"mods").is_dir()][:50]}

# ---- r2modman and the Thunderstore Mod Manager

R2=(("r2modman","r2modmanPlus-local"),("tmm","Thunderstore Mod Manager/DataFolder"))
_plain=lambda v:re.sub(r"[\W_]","",(v or "").casefold())
def _yml(text):
    """The list of mods of a profile: one map for each mod, with maps and lists of one line each below it. Longer texts are left out."""
    out=[];now=key=None;clean=lambda v:(v or "").strip().strip("'\"")
    for line in text.splitlines():
        if m:=re.fullmatch(r"(- |  )(\w+):(?: (.*))?",line):
            if m[1]=="- ":now={};out.append(now)
            if now is not None:key=m[2];now[key]=clean(m[3])
        elif now is None or key is None:continue
        elif m:=re.fullmatch(r"    - (.*)",line):
            if now[key]=="":now[key]=[]
            if isinstance(now[key],list) and len(now[key])<200:now[key].append(clean(m[1]))
        elif m:=re.fullmatch(r"    (\w+): (.*)",line):
            if now[key]=="":now[key]={}
            if isinstance(now[key],dict):now[key][m[1]]=clean(m[2])
    return out
def _profiles(game):
    try:return [p for p in sorted((Path(game)/"profiles").iterdir()) if (p/"mods.yml").is_file() and not is_link(p)][:200]
    except OSError:return []
def _r2chosen(folder):
    """The folders of games and a profile that the person chose: a profile, a game, or the folder with all of them."""
    p=Path(folder);p=p.parent if p.name.casefold()=="profiles" else p
    if (p/"mods.yml").is_file() and p.parent.name.casefold()=="profiles":return [p.parent.parent],p.name,True
    return ([p],None,True) if _profiles(p) else ([g for g in _below(p) if _profiles(g)],None,False)
def _r2read(manager,game,profile):
    """One profile, else the one that was changed last. Which one the program shows now is only in its own database."""
    every=_profiles(game);use=next((p for p in every if p.name==profile),None) or max(every,key=lambda p:(p/"mods.yml").stat().st_mtime);text=_text(use/"mods.yml",64*MIB);rows=[];needs=[]
    for d in (found:=_yml(text))[:MOST]:
        name=d.get("name");n=d.get("versionNumber")
        if not isinstance(name,str) or not name or d.get("enabled") not in ("true","false"):continue
        version=".".join(str(n.get(k,"0")) for k in ("major","minor","patch")) if isinstance(n,dict) else None
        rows.append({"manager":manager,"name":_clean(d.get("displayName") if isinstance(d.get("displayName"),str) else None) or _clean(name),"state":"active" if d["enabled"]=="true" else "disabled","nexus":None,"domain":None,"site":f"thunderstore:{name}","version":_clean(version,60),"newest":None,"update":None,"priority":None,"here":True,"files":None})
        needs.append(d.get("dependencies") if isinstance(d.get("dependencies"),list) else [])
    if text.strip() not in ("","[]") and not rows:raise ValueError("The list of mods of this profile has an unknown form")
    by={r["site"].casefold():r for r in rows};lost=[]
    for r,v in zip(rows,needs):
        for x in v if r["state"]=="active" else []:
            who=re.sub(r"-\d[\w.]*$","",x);hit=by.get(f"thunderstore:{who}".casefold())
            if hit is None or hit["state"]!="active":lost.append({"plugin":r["name"],"needs":_clean(x,120),**({"why":"not_there"} if hit is None else {"why":"mod_disabled","mod":hit["name"]})})
    return {"manager":manager,"where":str(game),"profile":use.name,"profiles":[p.name for p in every],"rows":rows,"lost":lost[:200],"unread":len(found)-len(rows)}
def _r2(names,folder=None,profile=None):
    """What these two programs keep for this game. names: how the game may be called there. Returns (told, rows, missing dependencies)."""
    told=[];rows=[];lost=[]
    if folder:places=[("tmm" if "thunderstore mod manager" in str(folder).casefold() else "r2modman",*_r2chosen(folder))]
    else:places=[(k,[g for g in _below(_local("APPDATA","AppData/Roaming")/sub) if _profiles(g)],None,False) for k,sub in R2]
    for manager,games_,one,sure in places:
        if not games_:continue
        mine=[g for g in games_ if sure or _plain(g.name) in names]
        if not mine:told.append({"manager":manager,"state":"no_profile","games":[g.name for g in games_][:50]});continue
        try:r=_r2read(manager,mine[0],one or profile)
        except (OSError,ValueError) as e:told.append({"manager":manager,"state":"failed","where":str(mine[0]),"reason":str(e)[:200]});continue
        told.append({"manager":manager,"state":"read",**{k:r[k] for k in ("where","profile","profiles")},"mods":len(r["rows"]),**({"unread":r["unread"]} if r["unread"] else {})});rows+=r["rows"];lost+=r["lost"]
    return told or [{"manager":"r2modman","state":"not_found"}],rows,lost

# ---- plugins of the games of Bethesda

def masters(path):
    """The files that a plugin needs, from its own header. Nothing else of it is read."""
    with Path(path).open("rb") as f:
        head=f.read(24)
        if len(head)<24 or head[:4]!=b"TES4":raise ValueError("Not a plugin")
        size=struct.unpack_from("<I",head,4)[0];old=head[20:24]==b"HEDR"  # Oblivion has a shorter header
        return masters_in((head[20:] if old else b"")+f.read(min(size,MIB)))
def masters_in(body):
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

def read(root,game,*,folder=None,profile=None,forget=False,authorized):
    """Look now and keep the answer for this game. folder: a Mod Organizer 2 or a folder of r2modman that the person chose, kept for the next time. forget: look by itself again."""
    if not authorized:raise ValueError("Explicit permission required")
    root=projects._root(root);d=games.load(root,game);at=Path(d["folder"])
    if not at.is_dir():raise ValueError("The folder of this game is not there now")
    old=known(root,game) or {};folder=folder or (None if forget else old.get("chosen"));told=[];rows=[];overlaps=[];part=False;programs=_programs();looked=[];program=None;exe=d["exe"] or (d["profile"] or {}).get("exe");inis=_chosen(folder) if folder else [];r2=folder if folder and not inis and _r2chosen(folder)[0] else None
    names={_plain(x) for x in (d["title"],at.name,exe and re.split(r"[\\/]",exe)[-1].rsplit(".",1)[0]) if x}-{""};seen,extra,lost=_r2(names,r2,profile)
    if profile and any(profile in t.get("profiles",()) for t in seen):profile=None
    if folder and not inis and not r2:raise ValueError("Choose the folder with ModOrganizer.ini")
    if not folder or r2:inis,looked,program=_organizers(at,programs)
    fits=[]
    for ini in inis:
        try:fits.append((ini.stat().st_mtime,_organizer(ini,at,profile,exe,bool(folder and not r2))))
        except _Other as e:told.append({"manager":"mo2","state":e.args[0],"where":str(ini.parent),"game":e.args[1],"folder":e.args[2]})
        except (OSError,ValueError) as e:told.append({"manager":"mo2","state":"failed","where":str(ini.parent),"reason":str(e)[:200]})
    if folder and not r2 and not fits and not any(t["state"]=="failed" for t in told):raise ValueError("This Mod Organizer 2 is for another game")
    fits.sort(key=lambda x:-x[0]);use=fits[0][1] if fits else None  # the program writes the file when it closes, so the newest one was used last
    if use:told=[{"manager":"mo2","state":"read",**{k:use[k] for k in ("where","profile","profiles","copy")},"mods":len(use["rows"])},*({"manager":"mo2","state":"other_instance","where":x["where"],"mods":len(x["rows"])} for _,x in fits[1:]),*(t for t in told if t["state"]!="other_game")];rows+=use["rows"];overlaps,part=_overlaps(use["_mods"],use["rows"])
    if not told:told.append({"manager":"mo2","state":"no_instance" if program else "not_found",**({"where":program} if program else {})})
    try:v=_vortex(at)
    except (OSError,ValueError) as e:v=None;told.append({"manager":"vortex","state":"failed","reason":str(e)[:200]})
    else:told.append({"manager":"vortex","state":"read","where":v["where"],"deployed":v["deployed"],"mods":len(v["rows"])} if v else _no_vortex(programs))
    if v:rows+=v["rows"]
    told+=seen;rows+=extra;library={f["artifact"]:(m,f) for m in modlibrary.listing(root)["mods"] for f in m["files"]}
    told+=[{"manager":k,"state":"not_supported","installed":any(p.startswith(n) for p in programs)} for k,n in (("nexusapp","nexus mods app"),("curseforge","curseforge"))]
    for i in modinstall.listing(root,game)["installs"]:
        if i["state"]!="installed":continue
        m,f=library.get(i["file"],(None,{}));nexus=m is not None and m["provider"]=="nexus";rows.append({"manager":"studio","name":i["title"],"state":"active","nexus":m["id"] if nexus else None,"domain":m["game"] if nexus else None,"site":f"{m['provider']}:{m['id']}" if m else None,"version":f.get("version"),"newest":None,"update":None,"priority":None,"here":True,"files":i["files"]})
    try:order=_load_order(Path(use["copy"]) if use and use["copy"] else at,use and use["_profile"],use and (use["_mods"],[r["name"] for r in sorted(use["rows"],key=lambda r:-r["priority"]) if r["state"]=="active"],[r["name"] for r in use["rows"] if r["state"]!="active"]))
    except (OSError,ValueError) as e:order={"note":None,"plugins":[],"missing":[],"problem":str(e)[:200]}
    if lost:order={**(order or {"note":None,"plugins":[]}),"missing":[*(order or {"missing":[]})["missing"],*lost]}
    out={"schema_version":1,"at":int(time.time()),"chosen":str(folder) if folder else None,"managers":told,"looked":looked,"mods":rows,"overlaps":overlaps,"partial":part,"order":order}
    stores._write(root,games._path(root,game,"mods.json"),out);return out
# ---- what the loaders of the game would start

def _inside(base,*names):
    """A folder below base, whatever the case of its letters. No link is followed."""
    for n in names:
        try:base=next((Path(e.path) for e in list(os.scandir(base)) if e.name.casefold()==n.casefold() and e.is_dir(follow_symlinks=False) and not is_link(e)),None)
        except OSError:return None
        if base is None:return None
    return base
def _bepinex(at,exe):
    from .bepinex import review
    p=_inside(at,"BepInEx","plugins")
    if not p:return
    r=review(p,authorized=True,process=PurePosixPath(exe).name if exe else None);name=r["names"]
    yield {"loader":"BepInEx","folder":p,"decided":r["loader"] is not None,"starts":[name[g] for g in r["load_order"]],
        "stopped":[{"name":name[g]["name"],"why":v["reason"],"needs":[x["guid"]+(" "+x["minimum"] if x["minimum"] else "") for x in v.get("needs",())] or v.get("plugins") or v.get("processes") or []} for g,v in r["not_loaded"].items()],
        "open":[{"name":x["guid"],"why":x["reason"]} for x in r["undecided"]]+[{"name":x["guid"],"why":"several_loaders"} for x in r["bepinex_6_plugins"]]+[{"name":x["file"],"why":"unread"} for x in r["unreadable"]],"issues":[{"kind":x["kind"],"name":x.get("plugin") or x.get("file") or ""} for x in r["issues"]],"shared":len(r["overlapping_patches"])}
def _ue4ss(at):
    from .ue4ss import review
    for project in sorted(e.name for e in os.scandir(at) if e.is_dir(follow_symlinks=False) and not is_link(e)):
        for place in (("ue4ss","Mods"),("Mods",)):
            if p:=_inside(at,project,"Binaries","Win64",*place):
                r=review(p,authorized=True);mods=r["mods"]
                yield {"loader":"UE4SS","folder":p,"decided":True,"starts":[{"name":n,"version":None,"file":"/".join(mods[n]["types"])} for n in [*r["ordered"],*r["unordered"]]],"stopped":[{"name":n,"why":"not_enabled","needs":[]} for n in r["not_started"]],"open":[],"issues":[{"kind":x["kind"],"name":x.get("mod","")} for x in r["issues"]]+[{"kind":"line_ignored","name":f"mods.txt, {x['line']}"} for x in r["ignored_lines"]],"shared":0}
                break
def _skse(at):
    from .gamefind import pe_version
    from .skse_plugin import inspect
    p=_inside(at,"Data","SKSE","Plugins");vr=(at/"SkyrimVR.exe").is_file();exe=at/("SkyrimVR.exe" if vr else "SkyrimSE.exe")
    if not p or not exe.is_file():return
    try:runtime=".".join(re.findall(r"\d+",pe_version(exe)["file"])[:3]) or None
    except (OSError,ValueError,KeyError,TypeError):runtime=None
    names=[e.name for e in os.scandir(p) if e.is_file(follow_symlinks=False) and not is_link(e)][:MOST];library=runtime and any(n.casefold().startswith(tuple(f"{k}-{runtime.replace('.','-')}-" for k in ("version","versionlib"))) and n.casefold().endswith(".bin") for n in names)
    out={"loader":"SKSEVR" if vr else "SKSE64","folder":p,"decided":runtime is not None,"runtime":runtime,"starts":[],"stopped":[],"open":[],"issues":[],"shared":0}
    for n in sorted(n for n in names if n.casefold().endswith(".dll")):
        try:r=inspect(p/n,authorized=True,runtime=runtime,address_library="present" if library else "unknown")
        except (OSError,ValueError):out["open"].append({"name":n,"why":"unread"});continue
        if not any(r["exports"].values()):continue  # a library that a plugin brings along
        d=r["declared"] or {};row={"name":d.get("name") or n,"version":None,"file":n}
        if r["status"]=="declared_compatible":out["starts"].append(row)
        elif r["status"]=="declared_incompatible":out["stopped"].append({"name":row["name"],"why":r["reasons"][0],"needs":[]})
        else:out["open"].append({"name":row["name"],"why":(r["unknown"] or ["no_runtime"])[0]})
    yield out
def _godot(at,exe):
    from .godot import loader
    r=loader(at,exe)
    if r and (r["folder"].is_dir() or r["open"]):yield {"loader":"Godot Mod Loader","decided":True,"shared":0,**{k:v for k,v in r.items() if k!="godot"}}
def starts(root,game,*,authorized):
    """Which mods the loaders in the folder of this game would start, by the published rules of each loader. Nothing is run, changed or kept."""
    if not authorized:raise ValueError("Explicit permission required")
    d=games.load(projects._root(root),game);at=Path(d["folder"]);out=[]
    if not at.is_dir():raise ValueError("The folder of this game is not there now")
    exe=d["exe"] or (d["profile"] or {}).get("exe")
    notes=(known(root,game) or {}).get("managers",[]);own=[Path(m["where"])/"profiles"/m["profile"] for m in notes if m["manager"] in ("r2modman","tmm") and m["state"]=="read"]  # these two start the game with the BepInEx of the profile
    for name,find in (("BepInEx",lambda:_bepinex(at,exe)),*(("BepInEx",lambda p=p:_bepinex(p,exe)) for p in own),("UE4SS",lambda:_ue4ss(at)),("SKSE64",lambda:_skse(at)),("Godot Mod Loader",lambda:_godot(at,exe))):
        try:out+=[{**x,"folder":x["folder"].relative_to(at).as_posix() if x["folder"].is_relative_to(at) else str(x["folder"])} for x in find()]
        except (OSError,ValueError) as e:out.append({"loader":name,"problem":str(e)[:200]})
    return {"at":int(time.time()),"loaders":out,"organizer":any(r.get("manager")=="mo2" and r.get("state")=="read" for r in notes)}

def known(root,game):
    """What was read last, or None."""
    p=games._path(root,game,"mods.json")
    if not p.is_file():return None
    try:d=load_object(p,64*MIB)
    except (OSError,ValueError):return None
    return d if d.get("schema_version")==1 else None
def state(inventory,mod,game=None):
    """active, disabled, update, absent or unknown, for a mod of a search. game: the name of the game in the address of Nexus Mods. A newer version is what the manager noted, or what the search says now."""
    if not inventory:return {"state":"unknown","why":"not_read"}
    rows=inventory["mods"];provider,_,ident=mod["id"].partition(":");plain=_plain
    hit=[r for r in rows if provider=="nexus" and r["nexus"]==ident and (game is None or r["domain"] in (None,game)) or provider!="nexus" and (r.get("site") or "").casefold()==mod["id"].casefold()]
    if hit:
        r=max(hit,key=lambda r:(r["state"]=="active",r["priority"] or 0));new=r["newest"] if r["update"] else mod.get("version") if _newer(r["version"],mod.get("version")) else None
        return {"state":"disabled" if r["state"]!="active" else "update" if new or r["update"] else "active","name":r["name"],"version":r["version"],"manager":r["manager"],"newest":new}
    twin=next((r for r in rows if plain(r["name"]) and plain(r["name"])==plain(mod.get("title"))),None)
    if twin:return {"state":"unknown","why":"same_name","name":twin["name"],"manager":twin["manager"]}
    reads={"nexus":("mo2","vortex"),"thunderstore":("r2modman","tmm")}.get(provider,());read_=any(m["state"]=="read" and m["manager"] in reads for m in inventory["managers"])
    if read_ and all(r["nexus"] if provider=="nexus" else (r.get("site") or "").startswith(provider+":") for r in rows):return {"state":"absent"}
    return {"state":"unknown","why":"other_source" if not reads else "no_numbers" if read_ else "no_manager"}
def brief(inventory,most=60):
    """For agents: names, versions and states, with as few words as possible."""
    if not inventory:return None
    rows=[f"{r['name']}{' '+r['version'] if r['version'] else ''}" for r in inventory["mods"] if r["state"]=="active"];lost=(inventory["order"] or {}).get("missing",[])
    return {"active":rows[:most],**({"more_active":len(rows)-most} if len(rows)>most else {}),"disabled":sum(r["state"]!="active" for r in inventory["mods"]),**({"missing_masters":[f"{x['plugin']} needs {x['needs'] or 'itself'}" for x in lost[:20]]} if lost else {}),"read_at":time.strftime("%Y-%m-%d",time.gmtime(inventory["at"]))}
