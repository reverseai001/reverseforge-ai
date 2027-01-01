"""What a folder or a file is, from names and headers: engine, loaders, graphics libraries, kinds of files. Nothing is run or copied.

    folder(path)      a game or program where it is installed: only names and sizes are read
    facts(path,name)  one file that is already in the project: headers and declarations are read"""
import hashlib
import os
from pathlib import Path,PurePosixPath
from . import engine_profile,mod_scout
from .evidence import is_link
from .largefiles import MIB

MOST=200000;DEEP=12;SHOWN=1000
PROGRAM={".exe",".dll",".so",".dylib",".sys",".asi",".jar",".apk",".dex",".wasm"}
ARCHIVE={".zip",".7z",".rar",".pak",".ucas",".utoc",".assets",".bundle",".bsa",".ba2",".pck",".vpk",".rpf",".arc",".vbf",".archive",".unity3d",".assetbundle"}
IMAGE={".png",".jpg",".jpeg",".tga",".dds",".bmp",".webp"}
LANGUAGE={".c":"C",".h":"C/C++",".cpp":"C++",".hpp":"C++",".cs":"C#",".java":"Java",".kt":"Kotlin",".lua":"Lua",".py":"Python",".js":"JavaScript",".ts":"TypeScript",".gd":"GDScript",".rs":"Rust",".psc":"Papyrus",".hlsl":"HLSL",".hlsli":"HLSL",".glsl":"GLSL",".vert":"GLSL",".frag":"GLSL",".fx":"ReShade FX/HLSL",".fxh":"ReShade FX/HLSL",".shader":"ShaderLab",".usf":"Unreal shader",".ush":"Unreal shader"}
CODE={*LANGUAGE,*mod_scout.CODE,".txt",".md",".cfg",".csproj",".sln",".gradle",".uproject",".uplugin",".asmdef",".properties"}
KINDS=("program","archive","image","code","other")
def kind(name):s=PurePosixPath(name.casefold()).suffix;return "program" if s in PROGRAM else "archive" if s in ARCHIVE else "image" if s in IMAGE else "code" if s in CODE else "other"

# What a file name says. A name can be wrong, so these are inferences.
_LOADER={"bepinex/core/":"BepInEx","melonloader/":"MelonLoader","ue4ss.dll":"UE4SS","skse64_loader.exe":"SKSE64","sksevr_loader.exe":"SKSEVR","skse_loader.exe":"SKSE","f4se_loader.exe":"F4SE","scripthookv.dll":"Script Hook V","reshade.ini":"ReShade","fabric.mod.json":"Fabric","modengine2_launcher.exe":"Mod Engine 2"}
_GRAPHICS={"nvngx_dlss.dll":"NVIDIA DLSS Super Resolution","nvngx_dlssg.dll":"NVIDIA DLSS Frame Generation","nvngx_dlssd.dll":"NVIDIA DLSS Ray Reconstruction","sl.interposer.dll":"NVIDIA Streamline","amd_fidelityfx_dx12.dll":"AMD FidelityFX (DirectX 12)","amd_fidelityfx_vk.dll":"AMD FidelityFX (Vulkan)","ffx_fsr2_api_x64.dll":"AMD FSR 2","libxess.dll":"Intel XeSS","d3d12core.dll":"DirectX 12 Agility SDK","dxcompiler.dll":"DirectX Shader Compiler","vulkan-1.dll":"Vulkan"}
_GUARD={"easyanticheat":"Easy Anti-Cheat","battleye":"BattlEye","vanguard":"Riot Vanguard"}
def markers(names,most=5):
    """Loaders, graphics libraries and anti-cheat programs, each with the names that point to them."""
    def find(table,part=False):
        out={}
        for n in names:
            low=n.casefold();last=low.rsplit("/",1)[-1]
            for k,what in table.items():
                if (k in low) if part or k.endswith("/") else last==k:
                    if len(v:=out.setdefault(what,[]))<most:v.append(n)
        return [{"name":k,"paths":v} for k,v in sorted(out.items())]
    return {"loaders":find(_LOADER),"graphics":find(_GRAPHICS),"anticheat":find(_GUARD,True)}

def folder(path,*,authorized):
    if not authorized:raise ValueError("Explicit permission required")
    root=Path(path)
    if is_link(root) or not root.is_dir():raise ValueError("Expected a real directory")
    rows=[];seen=0;partial=False;closed=0;stack=[(root,0)]
    while stack and seen<MOST:
        at,depth=stack.pop()
        try:entries=sorted(os.scandir(at),key=lambda e:e.name)
        except OSError:closed+=1;continue
        for e in entries:
            seen+=1
            if seen>MOST:partial=True;break
            try:
                if is_link(e):continue
                if e.is_dir(follow_symlinks=False):
                    if depth<DEEP and e.name not in (".git","node_modules","__pycache__"):stack.append((Path(e.path),depth+1))
                    else:partial=True
                elif e.is_file(follow_symlinks=False):rows.append((Path(e.path).relative_to(root).as_posix(),e.stat(follow_symlinks=False).st_size))
            except OSError:closed+=1
    names=sorted(n for n,_ in rows);groups={k:{"count":0,"bytes":0,"files":[]} for k in KINDS}
    for n,size in sorted(rows,key=lambda r:(r[0].count("/"),r[0])):
        g=groups[kind(n)];g["count"]+=1;g["bytes"]+=size
        if len(g["files"])<SHOWN and n.isprintable() and "\\" not in n:g["files"].append({"name":n,"size":size})
    del groups["other"]["files"]
    return {"folder":str(root),"name":root.name,"files":len(rows),"bytes":sum(s for _,s in rows),"partial":partial or bool(stack),"unreadable":closed,"groups":groups,"engines":engine_profile.clues(names),**markers(names),
        "scope":"Only names and sizes were read. A name is a clue and no proof. No file was opened, copied or run."}

def facts(path,name,*,sha=False):
    """What one file says about itself. Never raises for a damaged file: then the reason is in the answer. sha: also its SHA-256."""
    from .filecare import picture_facts
    from .identify import identify
    path=Path(path);k=kind(name);out={"kind":k,"size":path.stat().st_size};end=PurePosixPath(name.casefold()).suffix;inside=[]
    try:
        if k=="image":out["picture"]=picture_facts(path)
        elif k in ("program","archive"):
            e=identify(path);out.update({x:e[x] for x in ("format","architecture","bits","managed",*(["sha256"] if sha else []),*(x for x in ("library","abis") if x in e))})
            if e["format"] in ("ZIP","JAR","APK"):
                rows,total=mod_scout.members(path);inside=[r["name"] for r in rows];count={x:sum(kind(n)==x for n in inside) for x in KINDS}
                out["inside"]={"files":len(rows),"bytes":total,"kinds":{x:n for x,n in count.items() if n},"license":[r["name"] for r in rows if r["kind"]=="license_candidate"][:5]}
            elif e["format"]=="PE" and e["managed"] and end==".dll":
                from .bepinex import read
                r=read(path)
                if r["plugins"]:out["plugin"]={"loader":"BepInEx "+(r["generation"] or "?"),"plugins":[{x:p[x] for x in ("guid","name","version")}|{"needs":[d["guid"] for d in p["dependencies"] if d["hard"]]} for p in r["plugins"][:10]],"patches":len(r["patches"])}
            elif e["format"]=="PE" and end==".dll" and out["size"]<=64*MIB:
                from .skse_plugin import inspect
                r=inspect(path,authorized=True)
                if r["declared"]:out["plugin"]={"loader":"SKSE64","plugins":[{"guid":None,"name":r["declared"]["name"],"version":None,"needs":[]}],"runtimes":[x["version"] for x in r["declared"]["compatible_runtimes"]]}
        elif k=="code" and out["size"]<=2*MIB:
            raw=path.read_bytes();out.update(language=LANGUAGE.get(end),lines=raw.count(b"\n")+1 if b"\0" not in raw else None)
            if sha:out["sha256"]=hashlib.sha256(raw).hexdigest()
    except (ValueError,OSError,KeyError,IndexError,TypeError) as e:out["problem"]=str(e)[:200]
    return out,inside
