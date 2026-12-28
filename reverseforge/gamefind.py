"""Which games are installed on this computer, and which version. Only lists, manifests and headers are read. Nothing is run or changed.

    installed()            Steam, Epic Games, GOG and Xbox, from what each store wrote down on this computer
    look(path)             one folder or one program that the person chose
    versions(folder,exe)   what the files say about their version and their engine

A store can leave old notes behind, so a game counts only if its folder is there. What is not known stays unknown."""
import json
import os
import re
import struct
import sys
import xml.etree.ElementTree
from pathlib import Path
from .evidence import is_link
from .largefiles import MIB

STORES=("steam","epic","gog","xbox")
MOST=2000
def _text(v,most=200):return " ".join("".join(c if c.isprintable() else " " for c in v).split())[:most] if isinstance(v,str) else ""
def _read(p,most=4*MIB):
    p=Path(p)
    if is_link(p) or not p.is_file() or p.stat().st_size>most:raise ValueError("Unreadable: "+p.name)
    return p.read_bytes()

# ---- what differs between computers. Tests put their own answers here.

def registry(path):
    """{name of a key below path: {value: text}} of the 32 and 64 bit registry, and "" for the values of path itself."""
    if sys.platform!="win32":return {}
    import winreg
    def values(k):
        out={}
        for i in range(200):
            try:n,v,_=winreg.EnumValue(k,i)
            except OSError:break
            if isinstance(v,(str,int)):out[n.casefold()]=str(v)
        return out
    out={}
    for hive in (winreg.HKEY_LOCAL_MACHINE,winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_32KEY,winreg.KEY_WOW64_64KEY):
            try:k=winreg.OpenKey(hive,path,0,winreg.KEY_READ|view)
            except OSError:continue
            with k:
                out.setdefault("",{}).update(values(k))
                for i in range(MOST):
                    try:n=winreg.EnumKey(k,i)
                    except OSError:break
                    try:
                        with winreg.OpenKey(k,n,0,winreg.KEY_READ|view) as s:out.setdefault(n,{}).update(values(s))
                    except OSError:continue
    return out
def drives():return [Path(f"{c}:\\") for c in "CDEFGHIJKLMNOPQRSTUVWXYZAB" if os.path.isdir(f"{c}:\\")] if sys.platform=="win32" else []
def steam_folders():
    v=registry(r"Software\Valve\Steam").get("",{});home=Path.home()
    return [Path(x) for x in (v.get("steampath"),v.get("installpath")) if x]+([Path(os.environ.get("ProgramFiles(x86)",r"C:\Program Files (x86)"))/"Steam"] if sys.platform=="win32" else [home/".local/share/Steam",home/".steam/steam",home/"Library/Application Support/Steam"])
def epic_folder():return Path(os.environ.get("ProgramData",r"C:\ProgramData"))/"Epic/EpicGamesLauncher/Data/Manifests" if sys.platform=="win32" else None

# ---- the stores

def vdf(text):
    """The key and value text of Valve: {name: text or {…}}. Names in small letters."""
    root={};stack=[root];key=None
    for m in re.finditer(r'"((?:[^"\\]|\\.)*)"|([{}])|//[^\n]*',text):
        if m[2]=="{":
            if key is None or len(stack)>30:raise ValueError("Unreadable file of Steam")
            stack[-1][key]=new={};stack.append(new);key=None
        elif m[2]=="}":
            if len(stack)<2:raise ValueError("Unreadable file of Steam")
            stack.pop();key=None
        elif m[1] is not None:
            v=re.sub(r"\\(.)",r"\1",m[1])
            if key is None:key=v.casefold()
            else:stack[-1][key]=v;key=None
    if len(stack)!=1:raise ValueError("Unreadable file of Steam")
    return root
def _game(store,ident,title,folder,**more):return {"store":store,"store_id":_text(str(ident),120) or None,"title":_text(title) or Path(folder).name,"folder":str(folder),"exe":None,"version":None,"build":None,"newest_build":None,"updating":False,**more}
def _digits(v):return v if isinstance(v,str) and re.fullmatch("[0-9]{1,20}",v) and int(v) else None
def _steam(bad):
    seen=set();libraries=[]
    for home in steam_folders():
        if not (home/"steamapps").is_dir():continue
        libraries.append(home)
        try:
            for v in vdf(_read(home/"steamapps/libraryfolders.vdf").decode("utf-8","replace")).get("libraryfolders",{}).values():
                p=v.get("path") if isinstance(v,dict) else v if isinstance(v,str) and re.search(r"[\\/]",v) else None
                if p:libraries.append(Path(p))
        except (OSError,ValueError) as e:bad.append(str(e)[:200])
    if not libraries:return None
    out=[]
    for lib in libraries:
        apps=lib/"steamapps"
        if not apps.is_dir() or (real:=os.path.normcase(os.path.realpath(apps))) in seen:continue
        seen.add(real)
        for f in sorted(apps.glob("appmanifest_*.acf"))[:MOST]:
            try:
                d=vdf(_read(f).decode("utf-8","replace")).get("appstate",{});name=d.get("installdir")
                if not isinstance(name,str) or not name or re.search(r"[\\/]|^\.+$",name):raise ValueError("Unreadable: "+f.name)
                folder=apps/"common"/name
                # 4: installed, 2: an update waits. What is only being downloaded for the first time is no game yet.
                flags=int(d.get("stateflags") or 0);build=_digits(d.get("buildid"));target=_digits(d.get("targetbuildid"))
                if d.get("appid")=="228980" or not flags&4 or not folder.is_dir():continue  # 228980: shared runtimes, not a game
                out.append(_game("steam",d.get("appid"),d.get("name"),folder,build=build,newest_build=target if target and target!=build else None,updating=bool(flags&~4)))
            except (OSError,ValueError,AttributeError) as e:bad.append(str(e)[:200])
    return out
def _epic(bad):
    at=epic_folder()
    if at is None or not at.is_dir():return None
    out=[]
    for f in sorted(at.glob("*.item"))[:MOST]:
        try:
            d=json.loads(_read(f).decode("utf-8-sig"));folder=Path(d["InstallLocation"])
            if d.get("bIsIncompleteInstall") or d.get("AppCategories") and "games" not in d["AppCategories"] or not folder.is_dir():continue
            out.append(_game("epic",d.get("AppName") or "",d.get("DisplayName") or "",folder,exe=_inner(folder,d.get("LaunchExecutable")),version=_text(d.get("AppVersionString"),100) or None))
        except (OSError,ValueError,KeyError,TypeError) as e:bad.append((str(e) if isinstance(e,ValueError) and "Unreadable" in str(e) else "Unreadable: "+f.name)[:200])
    return out
def _gog(bad):
    keys={k:v for k,v in registry(r"SOFTWARE\GOG.com\Games").items() if k}
    if not keys:return None
    out=[]
    for k,v in list(keys.items())[:MOST]:
        if v.get("dependson") or not v.get("path") or not Path(v["path"]).is_dir():continue  # what depends on a game is an extra for it
        folder=Path(v["path"]);out.append(_game("gog",v.get("gameid") or k,v.get("gamename") or "",folder,exe=_inner(folder,v.get("exe")),version=_text(v.get("ver"),100) or None,build=_digits(v.get("buildid"))))
    return out
def gaming_root(raw):
    """Folders that the Xbox app wrote into .GamingRoot of a drive: RGBX, a count, and names that end with a zero, in UTF-16."""
    if raw[:4]!=b"RGBX" or len(raw)<8:raise ValueError("Unreadable: .GamingRoot")
    n,=struct.unpack_from("<I",raw,4);names=raw[8:len(raw)-len(raw)%2].decode("utf-16-le","replace").split("\0")
    if not 0<n<255 or len(names)<n:raise ValueError("Unreadable: .GamingRoot")
    return [x for x in names[:n] if x and ".." not in x and ":" not in x]
def _package(folder,bad):
    for at in (folder,folder/"Content"):
        f=at/"appxmanifest.xml"
        if not f.is_file():continue
        raw=_read(f)
        if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:raise ValueError("Unreadable: appxmanifest.xml")
        r=xml.etree.ElementTree.fromstring(raw);find=lambda name:next((e for e in r.iter() if e.tag.rsplit("}",1)[-1]==name),None);who=find("Identity");name=find("DisplayName");app=find("Application")
        if who is None:raise ValueError("Unreadable: appxmanifest.xml")
        title=name.text if name is not None and name.text and not name.text.startswith("ms-resource:") else folder.name;exe=_inner(at,app.get("Executable")) if app is not None else None
        # The Xbox app starts its games through a small helper, which is not the game.
        return _game("xbox",who.get("Name"),title,at,exe=None if exe and exe.casefold().endswith("gamelaunchhelper.exe") else exe,version=_text(who.get("Version"),60) or None)
def _xbox(bad):
    out=[];any_=False
    for d in drives():
        places=[d/"Program Files/ModifiableWindowsApps"]
        try:
            if (d/".GamingRoot").is_file():places+=[d/x.strip("\\/").replace("\\","/") for x in gaming_root(_read(d/".GamingRoot",65536))]
        except (OSError,ValueError) as e:bad.append(str(e)[:200])
        for p in places:
            if not p.is_dir():continue
            any_=True
            for folder in sorted(p.iterdir())[:MOST]:
                try:
                    if folder.is_dir() and not is_link(folder) and (g:=_package(folder,bad)):out.append(g)
                except (OSError,ValueError,xml.etree.ElementTree.ParseError):bad.append("Unreadable: "+folder.name[:150])
    return out if any_ else None
_READ={"steam":_steam,"epic":_epic,"gog":_gog,"xbox":_xbox}

def installed(*,authorized):
    """Every game that a store on this computer knows and whose folder is there."""
    if not authorized:raise ValueError("Explicit permission required")
    out=[];stores=[];seen=set()
    for s in STORES:
        bad=[]
        try:rows=_READ[s](bad)
        except (OSError,ValueError) as e:rows=[];bad.append(str(e)[:200])
        for g in rows or []:
            if (at:=(s,os.path.normcase(os.path.realpath(g["folder"])))) not in seen:seen.add(at);out.append(g)
        stores.append({"store":s,"state":"not_found" if rows is None else "read","games":sum(g["store"]==s for g in out),"problems":bad[:20]})
    return {"games":sorted(out,key=lambda g:(g["title"].casefold(),g["store"]))[:MOST],"stores":stores,"scope":"From the notes of each store on this computer. A game without a store is added by its folder or program."}

# ---- one folder or program

_SIDE=re.compile(r"(?i)(unins|setup|install|redist|vcredist|dxsetup|dotnet|crash|report|helper|launcher|updater|update|touchup|cleanup|config|settings|easyanticheat|battleye|beservice|cefprocess|subprocess|steamworks|epicwebhelper|unitycrashhandler|ue4prereq|ueprereq|benchmark|server|editor|loader)")
def _inner(folder,name):
    """A name from a manifest as a path inside this folder, or None."""
    if not isinstance(name,str) or not name.strip():return None
    try:p=Path(folder,name.replace("\\","/") if os.sep=="/" else name).resolve();r=p.relative_to(Path(folder).resolve())
    except (OSError,ValueError,RuntimeError):return None
    return r.as_posix() if p.is_file() else None
def main_program(rows):
    """The most likely program of a game among (path, size). A guess: the person can choose another."""
    best=None
    for name,size in rows:
        low=name.casefold()
        if not low.endswith(".exe"):continue
        last=low.rsplit("/",1)[-1];score=(3 if last.endswith("-shipping.exe") else 0)-(6 if _SIDE.search(last) else 0)-(4 if re.search(r"(^|/)(_?commonredist|redist|tools|support|engine/extras|__installer)/",low) else 0)-min(low.count("/"),6)*0.3
        key=(score,size,name)
        if best is None or key>best[0]:best=(key,name)
    return best and best[1]
def home_of(program):
    """The folder of a game, from its program. It never goes up to a drive or to a folder that holds other programs."""
    p=Path(program);at=p.parent;parts=[x.casefold() for x in at.parts]
    if parts[-2:-1]==["binaries"] and len(parts)>4:
        at=at.parents[1]  # Unreal: Game/Name/Binaries/Win64/Name-Win64-Shipping.exe
        if (at.parent/"Engine").is_dir():at=at.parent
    elif parts[-1:] and parts[-1] in ("bin","x64","x86","win64","win32","binaries") and len(parts)>3:at=at.parent
    return at
def look(path,*,authorized):
    """A folder, or a program in it. If a store knows this folder, its facts come along."""
    if not authorized:raise ValueError("Explicit permission required")
    p=Path(path)
    if is_link(p) or not (p.is_dir() or p.is_file()):raise ValueError("Choose the folder of a game or its program")
    p=p.resolve();exe=None
    if p.is_file() and p.suffix.casefold()!=".exe":raise ValueError("Choose the folder of a game or its program (.exe)")
    known=[g for g in installed(authorized=True)["games"]];same=lambda a,b:os.path.normcase(os.path.realpath(a))==os.path.normcase(os.path.realpath(b))
    mine=max((g for g in known if p.is_relative_to(Path(g["folder"]).resolve())),key=lambda g:len(g["folder"]),default=None) if p.is_file() else next((g for g in known if same(g["folder"],p)),None)
    folder=Path(mine["folder"]) if mine else p if p.is_dir() else home_of(p)
    if folder.resolve()==Path(folder.resolve().anchor) or folder.name.casefold() in ("windows","program files","program files (x86)","programdata","users") or same(folder,Path.home()):raise ValueError("This folder is too general. Choose the folder of one game")
    if p.is_file():exe=p.relative_to(folder.resolve()).as_posix()
    g=dict(mine) if mine else _game(None,"",folder.name,folder);g["exe"]=exe or g["exe"];return g

# ---- versions in files

def pe_version(path):
    """FileVersion, ProductVersion and the texts of a Windows program, from its resources. {} if it has none."""
    path=Path(path);size=path.stat().st_size
    with path.open("rb") as f:
        def at(p,n):
            if p<0 or p+n>size:raise ValueError
            f.seek(p);return f.read(n)
        try:
            if at(0,2)!=b"MZ":return {}
            off,=struct.unpack("<I",at(60,4));h=at(off,24)
            if h[:4]!=b"PE\0\0":return {}
            count,length=struct.unpack_from("<H",h,6)[0],struct.unpack_from("<H",h,20)[0];opt=at(off+24,length);base=96 if opt[:2]==b"\x0b\x01" else 112
            if struct.unpack_from("<I",opt,base-4)[0]<3:return {}
            rva,_=struct.unpack_from("<II",opt,base+16);raw=at(off+24+length,40*min(count,96))
            if not rva:return {}
            sections=[struct.unpack_from("<IIII",raw,i*40+8) for i in range(len(raw)//40)]
            def place(v):return next(ra+v-va for vs,va,rs,ra in sections if va<=v<va+max(vs,rs))
            start=place(rva)
            def entries(p):
                named,ids=struct.unpack_from("<HH",at(p,16),12);n=min(named+ids,256);d=at(p+16,8*n);return [struct.unpack_from("<II",d,8*i) for i in range(n)]
            p=next(v for k,v in entries(start) if k==16)
            for _ in range(2):
                if not p&1<<31:raise ValueError
                p=entries(start+(p&0x7fffffff))[0][1]
            data,n=struct.unpack("<II",at(start+p,8));block=at(place(data),min(n,65536))
        except (StopIteration,ValueError,IndexError,struct.error):return {}
    out={};i=block.find(b"\xbd\x04\xef\xfe")
    if 0<=i and i+24<=len(block):
        _,a,b,c,d=struct.unpack_from("<IIIII",block,i+4);dots=lambda hi,lo:f"{hi>>16}.{hi&0xffff}.{lo>>16}.{lo&0xffff}"
        if a|b:out["file"]=dots(a,b)
        if c|d:out["product"]=dots(c,d)
    text=block.decode("utf-16-le","replace")
    for key,name in (("ProductVersion","product_text"),("FileVersion","file_text"),("ProductName","name"),("CompanyName","company")):
        m=re.search(key+"\0+([^\0]{1,200})\0",text)
        if m and (v:=_text(m[1])):out[name]=v
    return out
_UNITY=re.compile(rb"(?<![0-9.])((?:20[1-9][0-9]|[3-9]|[1-9][0-9]{3})\.[0-9]{1,4}\.[0-9]{1,3}[abfpx][0-9]{1,3})")
def engine_version(folder,names):
    """[(engine, version, file)] from the places where an engine writes its own version."""
    out=[]
    for n in names:
        low=n.casefold();last=low.rsplit("/",1)[-1]
        if len(out)>=3:break
        try:
            if "_data/" in low and last in ("globalgamemanagers","data.unity3d","mainData".casefold()):
                with Path(folder,n).open("rb") as f:m=_UNITY.search(f.read(512))
                if m:out.append(("unity",m[1].decode(),n))
            elif last.endswith(".pck"):
                with Path(folder,n).open("rb") as f:h=f.read(20)
                if h[:4]==b"GDPC" and len(h)==20:out.append(("godot",".".join(map(str,struct.unpack_from("<III",h,8))),n))
        except OSError:continue
    return out
def versions(folder,exe,names=(),store=None):
    """Every statement about the version with its source, and what follows from them. certainty: store > metadata > none."""
    rows=[];folder=Path(folder);add=lambda source,what,value,certainty,**more:rows.append({"source":source,"what":what,"value":value,"certainty":certainty,**more})
    if store and store["store"]:
        if store["version"]:add(store["store"],"version",store["version"],"store")
        if store["build"]:add(store["store"],"build",store["build"],"store")
    engines=engine_version(folder,names);info={}
    if exe:
        try:info=pe_version(folder/exe)
        except OSError:pass
    for e,v,f in engines:add("file","engine",v,"metadata",engine=e,file=f)
    texts=" ".join(info.get(k,"") for k in ("product_text","file_text"));unreal=re.search(r"\+\+UE[0-9]\+Release-([0-9]+\.[0-9]+(?:\.[0-9]+)?)",texts)
    if unreal:add("file","engine",unreal[1],"metadata",engine="unreal",file=exe)
    known=[x["value"] for x in rows if x["what"]=="engine"]
    for value in dict.fromkeys(v for v in (info.get("product_text"),info.get("product"),info.get("file")) if v):
        plain=re.sub(r"[a-z].*$","",value.replace(", ",".").casefold())
        if value.startswith("++UE") or plain.strip(".0 ")=="":continue
        # Unity and Unreal put the version of the engine into the program of the game unless its maker writes another one.
        same=any(plain==(k:=re.sub(r"[a-z].*$","",x)) or plain.startswith(k+".") for x in known);add("program","engine" if same else "version",value,"metadata",file=exe,**({"engine":next(x["engine"] for x in rows if x["what"]=="engine")} if same else {}))
    best=next((x for c in ("store","metadata") for x in rows if x["what"]=="version" and x["certainty"]==c),None)
    return {"version":best and best["value"],"source":best and best["source"],"certainty":best["certainty"] if best else "unknown","build":store["build"] if store else None,"newest_build":store["newest_build"] if store else None,"rows":rows,"program":info.get("name")}
