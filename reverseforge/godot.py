"""What a Godot game holds, and which mods its Godot Mod Loader would start. The list of files in a PCK is read; nothing is unpacked or run.

The rules follow Godot Mod Loader 7.0.1. scripts/verify-godot-mod.py compares them with the real loader in the real Godot."""
import json
import re
import struct
import zipfile
from pathlib import Path,PurePosixPath
from .evidence import is_link

MOST=200000;MODS=512;TEXT=1024*1024
LOADER="addons/mod_loader/mod_loader.gd"
_WORD=re.compile(r"[A-Za-z0-9_]{3,}");_VERSION=re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
ROOT=("name","namespace","version_number","website_url","description","dependencies","extra");EXTRA=("authors","compatible_mod_loader_version","compatible_game_version")

def _start(f):
    """Where the package begins: at once, or at the end of a program that brings it along."""
    f.seek(0,2);end=f.tell();f.seek(0)
    if f.read(4)==b"GDPC":return 0,end
    if end<16:raise ValueError("No Godot package")
    f.seek(end-12);size,mark=struct.unpack("<Q4s",f.read(12))
    if mark!=b"GDPC" or size>end-12:raise ValueError("No Godot package")
    f.seek(end-12-size)
    if f.read(4)!=b"GDPC":raise ValueError("No Godot package")
    return end-12-size,end-12
def directory(path):
    """The files in a PCK of Godot 3 and 4, or in a program that has one inside: {"godot":…, "files":{path: size}}."""
    def take(f,what):
        n=struct.calcsize(what);raw=f.read(n)
        if len(raw)!=n:raise ValueError("The Godot package is cut off")
        return struct.unpack(what,raw)
    with Path(path).open("rb") as f:
        at,end=_start(f);f.seek(at+4);form,major,minor,patch=take(f,"<4I");flags=0
        if form not in (1,2,3):raise ValueError(f"Unknown format {form} of a Godot package")
        if form>1:flags,_=take(f,"<IQ")
        if form==3:
            where,=take(f,"<Q");f.seek(at+where)
            if at+where>=end:raise ValueError("The Godot package is damaged")
        else:f.seek(64,1)
        out={"format":form,"godot":f"{major}.{minor}.{patch}","encrypted":bool(flags&1),"files":{}}
        if out["encrypted"]:return out
        count,=take(f,"<I")
        if count>MOST:raise ValueError("Too many files in the Godot package")
        for _ in range(count):
            n,=take(f,"<I")
            if n>4096:raise ValueError("The Godot package is damaged")
            name=f.read(n).rstrip(b"\0").decode("utf-8","replace");_,size,_=take(f,"<QQ16s")
            if form>1:take(f,"<I")
            out["files"][name.removeprefix("res://")]=size
    return out
def package(folder,exe=None):
    """The package of a game, by the rule of Godot: beside the program with its name, or inside the program."""
    folder=Path(folder)
    p=folder/(exe or "x")
    for x in ((p.with_suffix(".pck"),p.with_name(p.name+".pck"),p) if exe else sorted(folder.glob("*.pck"))[:2]):
        if not x.is_file() or is_link(x):continue
        try:return x,directory(x)
        except (OSError,ValueError):continue
    return None

def _id(own,x):
    """What is wrong with the ID of a mod in a list, or None."""
    a=x.split("-") if isinstance(x,str) else []
    return None if x!=own and len(a)==2 and all(_WORD.fullmatch(s) for s in a) else "bad_mod_id"
def manifest(raw):
    """(what the loader reads, why it would refuse) of a manifest.json."""
    try:d=json.loads(raw.decode("utf-8-sig"))
    except (ValueError,RecursionError):return None,"bad_manifest"
    x=d.get("extra") if isinstance(d,dict) else None;g=x.get("godot") if isinstance(x,dict) else None
    if not isinstance(g,dict) or any(k not in d for k in ROOT) or any(k not in g for k in EXTRA):return None,"manifest_fields_missing"
    lists={"dependencies":d["dependencies"],**{k:g[k] if isinstance(g.get(k),list) else [] for k in ("optional_dependencies","incompatibilities","load_before")}}
    if any(not isinstance(d[k],str) for k in ("name","namespace","version_number")) or any(not isinstance(v,list) or not all(isinstance(i,str) for i in v) for v in lists.values()):return None,"bad_manifest"
    m={"id":f"{d['namespace']}-{d['name']}","version":d["version_number"],**lists};loader=g["compatible_mod_loader_version"];loader=[loader] if isinstance(loader,str) and loader else loader
    if not _WORD.fullmatch(d["name"]) or not _WORD.fullmatch(d["namespace"]):return m,"bad_name"
    if not isinstance(loader,list) or not loader or any(not isinstance(v,str) or not _VERSION.fullmatch(v) or len(v)>16 for v in (m["version"],*loader)):return m,"bad_version_data"
    if any(_id(m["id"],i) for v in lists.values() for i in v):return m,"bad_mod_id"
    pairs=(("dependencies","incompatibilities"),("optional_dependencies","dependencies"),("optional_dependencies","incompatibilities"),("load_before","dependencies"),("load_before","optional_dependencies"),("load_before","incompatibilities"))
    return m,"contradicts_itself" if any(set(lists[a])&set(lists[b]) for a,b in pairs) else None
def mod(path):
    """One mod as a ZIP: the folder in it, what the manifest says, and why the loader would refuse it."""
    try:
        with zipfile.ZipFile(path) as z:
            names=[n for n in z.namelist() if not n.endswith("/")];main=next((n for n in names if n.endswith("mod_main.gd") and n.count("/")==2),None);said=[n for n in names if n.rsplit("/",1)[-1]=="manifest.json"];folder=main.split("/")[1] if main else ""
            if not said:return folder,None,"no_manifest"
            if z.getinfo(said[-1]).file_size>TEXT:return folder,None,"unread"
            m,why=manifest(z.read(said[-1]))
    except (OSError,ValueError,RuntimeError,NotImplementedError,zipfile.BadZipFile):return "",None,"unread"
    if not {f"mods-unpacked/{folder}/mod_main.gd",f"mods-unpacked/{folder}/manifest.json"}<=set(names):return folder,m,"wrong_folders"
    return folder,m,why or ("folder_is_not_the_id" if folder!=m["id"] else None)
def review(mods):
    """What the loader does with [(name of the file, folder, manifest, why not)], in the order in which it finds them."""
    have={};issues=[];stopped=[]
    for file,folder,m,why in mods:
        if folder in have:issues.append({"kind":"same_id_twice","name":folder or file})
        have[folder]={"file":file,"folder":folder,"m":m or {"id":folder or file,"version":None,"dependencies":[],"optional_dependencies":[],"load_before":[]},"ok":not why,"why":why,"n":0,"needs":[],"missing":[]}
    for x in have.values():x["needs"]=list(x["m"]["dependencies"])
    for x in have.values():
        if x["ok"]:
            for to in x["m"]["load_before"]:
                if to in have and x["folder"] not in have[to]["needs"]:have[to]["needs"].append(x["folder"])
    def walk(x,required,chain):
        """As in the loader: a chain that comes back to itself ends the search, and each step makes the needed mod more important."""
        if x["folder"] in chain:return True
        chain.append(x["folder"])
        for i in x["needs"] if required else x["m"]["optional_dependencies"]:
            if i not in have or not have[i]["ok"]:
                if required:x["ok"]=False;x["why"]=x["why"] or "missing_dependency";x["missing"].append(i)
                continue
            have[i]["n"]+=1
            if have[i]["needs"] and walk(have[i],required,chain):return True
        return False
    for required in (False,True):
        for x in have.values():
            if x["ok"] and walk(x,required,[]):issues.append({"kind":"dependency_cycle","name":x["folder"]})
    row=lambda x:{"name":x["m"]["id"],"version":x["m"]["version"],"file":x["file"]}
    return {"starts":[row(x) for x in sorted((x for x in have.values() if x["ok"]),key=lambda x:-x["n"])],"stopped":[{"name":x["m"]["id"],"why":x["why"],"needs":sorted(set(x["missing"]))} for x in have.values() if not x["ok"]],"issues":issues}
def loader(folder,exe=None):
    """The Godot Mod Loader of a game, or None: the mods beside the program, by its rules."""
    found=package(folder,exe)
    if not found:return None
    pack,d=found;at=(Path(folder)/(exe or "x")).parent/"mods"
    if d["encrypted"]:return None  # nothing says that it has a loader
    if not any(n.startswith(LOADER) for n in d["files"]):return None
    inside=sorted({n.split("/")[1] for n in d["files"] if n.startswith("mods-unpacked/") and n.count("/")>1});files=[]
    if at.is_dir() and not is_link(at):files=sorted(p for p in at.iterdir() if p.suffix==".zip" and p.is_file() and not is_link(p))
    r=review([(p.name,*mod(p)) for p in files[:MODS]])
    return {"godot":d["godot"],"folder":at,**r,"open":[{"name":n,"why":"part_of_the_game"} for n in inside]+[{"name":p.name,"why":"unread"} for p in files[MODS:]],"issues":r["issues"]+[{"kind":"godot_profile_not_read","name":""}]}
