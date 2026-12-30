"""Compile the C# source of a mod against the DLLs of the person's own game.

    plan(root,files,game)       what would be compiled, with which DLLs, and what is missing. Nothing is changed
    references(root,game,...)   one ZIP in the project with the DLLs of the game that the source needs
    build(inputs,out,work,...)  the job: only the C# compiler of an installed .NET SDK runs
    in_folder(root,folder,...)  the same for what an agent of a team wrote, before another agent reviews it

MSBuild and NuGet are not used. A project file can start commands, and a package can bring code that runs during a build. The
compiler gets sources and references only, without analyzers and generators, so no code of the mod or of the game runs here. From
a project file, a few plain settings are read. A result that compiles is not proof that the mod works in the game."""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata
import xml.etree.ElementTree
import zipfile
from pathlib import Path,PurePosixPath
from . import projects,stores
from .artifacts import _inside,_load,add
from .evidence import is_link
from .largefiles import MIB,stream_hash

MOST_SOURCES=2000;MOST_SOURCE=4*MIB;MOST_TEXT=64*MIB
MOST_REFERENCES=1000;MOST_REFERENCE=512*MIB;MOST_BYTES=2048*MIB
NAME=re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}")
ENDINGS=(".cs",".csproj",".dll",".zip")
_SKIP=re.compile(r"(?i)(^|/)(obj|bin|\.git|\.vs)/")
_ERROR=re.compile(r"^(?:(?P<file>.+?)\((?P<line>\d+),(?P<column>\d+)\): )?(?P<kind>error|warning) (?P<code>[A-Z]+\d+): (?P<text>.*)$")
_USING="global using System;global using System.Collections.Generic;global using System.IO;global using System.Linq;global using System.Net.Http;global using System.Threading;global using System.Threading.Tasks;\n"

class SourceError(ValueError):
    """Something in the source itself. Who wrote it can change it, unlike a missing program or DLL."""
    def __init__(self,text,found=()):super().__init__(text);self.found=list(found)
class Stopped(Exception):"""The person stopped it."""

# ---- the compiler

def _number(text):return tuple(int(x) for x in re.findall(r"\d+",text)[:4])
def compiler():
    """The C# compiler of an installed .NET SDK, found by its files, or None. Nothing is started."""
    from . import needs,toolbox
    places=[p] if (p:=needs.places().get("csc")) else []
    if exe:=shutil.which("dotnet"):places.append(Path(os.path.realpath(exe)).parent)
    if os.environ.get("DOTNET_ROOT"):places.append(Path(os.environ["DOTNET_ROOT"]))
    if p:=toolbox.find(needs.tools_home(),"csc"):places.append(p)
    first=None
    for p in places:
        exe=p/("dotnet.exe" if os.name=="nt" else "dotnet")
        try:sdks=sorted(p.glob("sdk/*/Roslyn/bincore/csc.dll"),key=lambda x:_number(x.parents[2].name));base=sorted(p.glob("packs/NETStandard.Library.Ref/*/ref/netstandard2.1"),key=lambda x:_number(x.parents[1].name))
        except OSError:continue
        # The first one compiles. Its base classes may come from another one, because .NET 10 does not bring them.
        if sdks and exe.is_file() and not first:first={"dotnet":exe,"csc":sdks[-1],"version":sdks[-1].parents[2].name,"base":None}
        if base and first and not first["base"]:first["base"]=base[-1]
    return first

# ---- what is compiled

def settings(raw):
    """The few settings of a project file that change how C# is read. Everything else in it is ignored, and named."""
    if len(raw)>MIB or re.search(rb"<!(DOCTYPE|ENTITY)",raw):raise SourceError("This project file cannot be read safely")
    try:tree=xml.etree.ElementTree.fromstring(raw.decode("utf-8-sig"))
    except (xml.etree.ElementTree.ParseError,UnicodeDecodeError) as e:raise SourceError("The project file is damaged: "+str(e)[:200]) from None
    said={};ignored=set()
    for e in tree.iter():
        tag=e.tag.rsplit("}",1)[-1];text=(e.text or "").strip()
        if tag in ("AssemblyName","AllowUnsafeBlocks","DefineConstants","Nullable","ImplicitUsings","TargetFramework") and "Condition" not in e.attrib:said.setdefault(tag,text)
        elif tag in ("PackageReference","ProjectReference","Exec","EmbeddedResource","COMReference","UsingTask","Import"):ignored.add(tag+(": "+e.attrib["Include"][:80] if e.attrib.get("Include") else ""))
    yes=lambda k:said.get(k,"").casefold() in ("true","enable")
    return {"name":said["AssemblyName"] if NAME.fullmatch(said.get("AssemblyName","")) else None,"unsafe":yes("AllowUnsafeBlocks"),"nullable":yes("Nullable"),"usings":yes("ImplicitUsings"),"target":said.get("TargetFramework") or None,
        "defines":[x for x in re.split(r"[;,\s]+",said.get("DefineConstants","")) if re.fullmatch(r"[A-Za-z_]\w{0,80}",x)][:50],"ignored":sorted(ignored)[:20]}

def _opens(raw):
    """True if this source makes the compiler open a file by itself: a key for a signature. The path can lead to another computer."""
    for mark,code in ((b"\xff\xfe\0\0","utf-32"),(b"\0\0\xfe\xff","utf-32"),(b"\xff\xfe","utf-16"),(b"\xfe\xff","utf-16")):
        if raw.startswith(mark):break
    else:code="utf-8"
    # C# reads escapes in a name, and skips characters that cannot be seen.
    text=re.sub(r"\\u([0-9A-Fa-f]{4})|\\U([0-9A-Fa-f]{8})",lambda m:chr(n) if (n:=int(m[1] or m[2],16))<0x110000 else m[0],raw.decode(code,"replace"));text="".join(c for c in text if c.isascii() or unicodedata.category(c)!="Cf")
    return "AssemblyKey" in re.sub(r'AssemblyKey(File|Name)(Attribute)?\s*\(\s*""\s*\)',"",text)

def _entries(path,name):
    """What one input gives: (name, size, open) of its C# files, project files and DLLs."""
    end=Path(name).suffix.lower()
    if end!=".zip":yield name,Path(path).stat().st_size,lambda:Path(path).open("rb");return
    from .mod_scout import members
    rows,_=members(path)
    with zipfile.ZipFile(path) as z:
        for r in rows:
            if PurePosixPath(r["name"]).suffix.lower() in (".cs",".csproj",".dll") and not _SKIP.search(r["name"]):yield r["name"],r["declared_bytes"],lambda n=r["name"]:z.open(n)

def _read(inputs,dll=None):
    """Sources and settings of the inputs. dll(name,size,open) gets each reference."""
    texts=[];project=[];total=0;count=0;taken=0
    for path,name in inputs:
        for n,size,get in _entries(path,name):
            end=PurePosixPath(n.replace("\\","/")).suffix.lower()
            if end==".dll":
                count+=1;taken+=size
                if count>MOST_REFERENCES or size>MOST_REFERENCE or taken>MOST_BYTES:raise ValueError("Too many or too large DLLs for one build")
                if dll:dll(n,size,get)
                continue
            total+=size
            if size>MOST_SOURCE or total>MOST_TEXT or len(texts)>=MOST_SOURCES:raise SourceError("Too much source code for one build")
            with get() as f:raw=f.read(MOST_SOURCE+1)
            if end==".csproj":project.append((n,settings(raw)))
            elif end==".cs":
                if _opens(raw):raise SourceError("This source asks the compiler to open a key file. Take AssemblyKeyFile or AssemblyKeyName out of "+n[:200])
                texts.append((n,raw))
    if not texts:raise SourceError("There is no C# source code in these files")
    if len(project)>1:raise SourceError("These files hold several C# projects. Choose the files of one: "+", ".join(n for n,_ in project)[:300])
    return texts,project[0][1] if project else None

# ---- references from the game

_FOLDERS=((re.compile(r"(?i)(^|/)[^/]+_Data/Managed/[^/]+\.dll$"),"managed"),(re.compile(r"(?i)^BepInEx/core/[^/]+\.dll$"),"bepinex"),(re.compile(r"(?i)^BepInEx/(interop|unhollowed)/[^/]+\.dll$"),"interop"),
    (re.compile(r"(?i)^MelonLoader/(net\d+/)?[^/]+\.dll$"),"melonloader"),(re.compile(r"(?i)^MelonLoader/(Il2CppAssemblies|Managed)/[^/]+\.dll$"),"interop"),(re.compile(r"(?i)^dotnet/[^/]+\.dll$"),"runtime"))
def uses(texts):
    """Loaders that the source names."""
    all_=b"\n".join(raw for _,raw in texts);return {k for k,w in (("bepinex",rb"\b(BepInEx|HarmonyLib)\b"),("melonloader",rb"\b(MelonLoader|HarmonyLib)\b")) if re.search(w,all_)}|({"melonloader-only"} if re.search(rb"\bMelonLoader\b",all_) and not re.search(rb"\bBepInEx\b",all_) else set())
def _wanted(root,game,named):
    """DLLs of the linked game that a build needs: the game's own code, the engine, and the loader that the source names."""
    from . import games
    if not games.load(root,game)["profile"]:raise ValueError("The files of this game are not indexed yet")
    groups={}
    with games._db(root,game) as c:
        for n,size in c.execute("SELECT path,size FROM files WHERE ext='.dll' ORDER BY path"):
            for r,k in _FOLDERS:
                if r.search(n):groups.setdefault(k,[]).append((n,size));break
    loader="melonloader" if "melonloader-only" in named else "bepinex" if "bepinex" in named else None
    out=[*groups.get(loader,[])] if loader else []
    # A game with IL2CPP has no Managed folder: the loader writes stand-ins for its classes the first time it runs.
    out+=groups.get("managed") or [*groups.get("interop",[]),*groups.get("runtime",[])]
    names=set();rows=[]
    for n,size in out:
        k=n.rsplit("/",1)[-1].casefold()
        if k not in names and size<=MOST_REFERENCE:names.add(k);rows.append((n,size))
    return rows,{"loader":loader,"loader_found":loader is None or bool(groups.get(loader)),"game_found":bool(groups.get("managed") or groups.get("interop"))}

def _name(texts,project):
    n=(project or {}).get("name") or re.sub(r"[^A-Za-z0-9_.-]+","_",PurePosixPath(texts[0][0]).stem)[:60];return n if NAME.fullmatch(n) else "mod"
def plan(root,files,game=None,caps=None):
    """What a build of these files would use. Reasons say why it cannot start yet."""
    root=projects._root(root);have={r["id"]:r for r in _load(root)["items"]};rows=[]
    for i in dict.fromkeys(files):
        r=have.get(i)
        if r is None or not (p:=_inside(root,r["path"])[1]).is_file():raise ValueError("Unknown file of this project")
        if p.suffix.lower() not in ENDINGS:raise ValueError("A build takes .cs, .csproj, .dll and .zip files, not "+p.name[:80])
        rows.append((p,p.name))
    own=[];texts,project=_read(rows,lambda n,size,get:own.append(n));named=uses(texts);reasons=[];ref=None
    if game:
        found,about=_wanted(root,game,named);ref={"count":len(found),"bytes":sum(s for _,s in found),"names":[n for n,_ in found[:12]],**about}
        if not about["game_found"]:reasons.append("no_game_dlls")
        if not about["loader_found"] and not any(re.search(r"(?i)bepinex|melonloader",x) for x in own):reasons.append("no_loader")
    elif not own:reasons.append("no_references")
    if caps is not None and "csc" not in caps["tools"]:reasons.append("no_compiler")
    name=_name(texts,project)
    return {"files":[i for i in dict.fromkeys(files)],"sources":len(texts),"names":[n for n,_ in texts[:12]],"own_dlls":own[:12],"project":project,"loaders":sorted(named-{"melonloader-only"}),"references":ref,"name":name,"reasons":reasons,"ready":not reasons}

def missing(root,game,template,caps=None):
    """Why a mod of this template cannot be compiled here yet, before its source is written."""
    out=["missing csc"] if caps is not None and "csc" not in caps["tools"] else []
    if not game:return [*out,"no_references"]
    try:_,about=_wanted(root,game,{"melonloader","melonloader-only"} if template=="melonloader" else {"bepinex"})
    except ValueError:return [*out,"not_indexed"]
    return [*out,*([] if about["game_found"] else ["no_game_dlls"]),*([] if about["loader_found"] else ["no_loader"])]
def references(root,game,files,*,authorized):
    """Copy the DLLs that a build needs out of the linked game into one ZIP of the project. The game is only read."""
    if not authorized:raise ValueError("Explicit authorization required")
    from . import games
    root=projects._root(root);have={r["id"]:r for r in _load(root)["items"]};texts,_=_read([(p:=_inside(root,have[i]["path"])[1],p.name) for i in files]);rows,_=_wanted(root,game,uses(texts));base=Path(games.load(root,game)["folder"])
    if not rows:raise ValueError("This game has no DLLs that a C# mod can use")
    if len(rows)>MOST_REFERENCES or sum(s for _,s in rows)>MOST_BYTES:raise ValueError("Too many or too large DLLs for one build")
    if shutil.disk_usage(root).free<sum(s for _,s in rows)+256*MIB:raise ValueError("Not enough free disk space for the copy")
    out=io.BytesIO() if sum(s for _,s in rows)<=64*MIB else None;folder=_inside(root,"inputs/references")[1];stores._make(root,folder);tmp=folder/f".{os.getpid()}-{os.urandom(4).hex()}.part"
    try:
        with zipfile.ZipFile(out if out is not None else tmp,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for n,_ in rows:
                p=base
                for part in n.split("/"):
                    p=p/part
                    if is_link(p):raise ValueError("Links are not followed: "+n[:200])
                info=zipfile.ZipInfo(n,(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o644<<16  # the same DLLs give the same file
                with p.open("rb") as f,z.open(info,"w") as t:shutil.copyfileobj(f,t,MIB)
        if out is not None:tmp.write_bytes(out.getvalue())
        sha=stream_hash(tmp)["sha256"];rel=f"inputs/references/{game}-{sha[:12]}.zip";to=_inside(root,rel)[1]
        if not to.exists():os.replace(tmp,to)
    finally:tmp.unlink(missing_ok=True)
    return {**add(root,rel,authorized=True,kind="derived",origin="DLLs of the linked game for builds"),"count":len(rows)}

def start(root,files,*,game=None,name=None,approve=None,authorized):
    """Queue the build. With a linked game, its DLLs come along in one ZIP that stays in the project for the next build."""
    from . import flow
    if not authorized:raise ValueError("Explicit authorization required")
    p=plan(root,files,game)
    if p["reasons"]:raise ValueError(SAY[p["reasons"][0]])
    ids=[*p["files"],*([references(root,game,p["files"],authorized=True)["id"]] if game else [])]
    return {**flow.start(root,"compile",ids,params={"name":name or p["name"]},approve=approve,authorized=True),"name":name or p["name"]}
SAY={"no_references":"A build needs the DLLs of the game. Link the game first","no_game_dlls":"This game has no DLLs that a C# mod can use. With IL2CPP, start the game once with the loader, then index it again","no_loader":"The loader that this source uses is not in the folder of the game. Install it first","no_compiler":"The .NET SDK is not installed on this computer"}

# ---- the job

def _quote(p):return '"'+str(p)+'"'
def errors(text,names):
    """What the compiler said, with the file names of the person."""
    out=[]
    for line in text.splitlines():
        if m:=_ERROR.match(line.strip()):
            f=re.search(r"(\d+)\.cs$",m["file"] or "");out.append({"kind":m["kind"],"code":m["code"],"text":m["text"][:400],"file":names[int(f[1])] if f and int(f[1])<len(names) else None,"line":int(m["line"]) if m["line"] else None})
    return out
def _say(e):return (f"{e['file']}, line {e['line']}: " if e["file"] else "")+f"{e['code']} {e['text']}"

def _until(args,seconds,stop):
    """The compiler, for somebody who may stop it: it ends then, and nothing of it stays."""
    with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
        p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=out,stderr=err,**({"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {}));end=time.monotonic()+seconds
        try:
            while p.poll() is None:
                if stop():raise Stopped
                if time.monotonic()>end:return {"status":"timeout"}
                time.sleep(0.05)
        finally:
            if p.poll() is None:p.kill();p.wait()
        out.seek(0);err.seek(0);return {"status":"ok" if p.returncode==0 else "error","stdout":out.read(MIB).decode(errors="replace"),"stderr":err.read(MIB).decode(errors="replace")}
def is_source(path):return PurePosixPath(path).suffix.lower() in (".cs",".csproj") and not _SKIP.search(path)
def fits(root,game):
    """Whether this game has DLLs that a C# mod can use."""
    try:return _wanted(root,game,set())[1]["game_found"]
    except (ValueError,OSError):return False
def in_folder(root,folder,files,game,out,*,dlls=(),stop=lambda:False,seconds=300):
    """Compile the C# files of a folder against the DLLs of the linked game. The DLLs are read where they are. dlls: (path, name) of others that belong to it.
    A SourceError is for who wrote the source. Any other ValueError says what this computer or the game does not have."""
    from . import games
    root=projects._root(root);own=[(_inside(root,f"{folder}/{f}")[1],f) for f in files if is_source(f)];texts,project=_read(own);have=bool(dlls)
    if compiler() is None:raise ValueError(SAY["no_compiler"])
    rows,about=_wanted(root,game,uses(texts));base=Path(games.load(root,game)["folder"]);refs=[]
    if not about["game_found"]:raise ValueError(SAY["no_game_dlls"])
    if not about["loader_found"] and not have:raise ValueError(SAY["no_loader"])
    for n,_ in rows:
        p=base
        for part in n.split("/"):
            p=p/part
            if is_link(p):raise ValueError("Links are not followed: "+n[:200])
        if not p.is_file():raise ValueError("The files of this game changed. Index it again")
        refs.append((p,n))
    out=Path(out);need=sum(s for _,s in rows)+sum(Path(p).stat().st_size for p,_ in dlls)
    if shutil.disk_usage(root).free<need+256*MIB:raise ValueError("Not enough free disk space for the copy")
    work=out.with_name(out.name+"-work");stores._make(root,out)
    try:
        try:return build([*own,*dlls,*refs],out,work,name=_name(texts,project),seconds=seconds,stop=stop,quiet=True)
        finally:shutil.rmtree(work,ignore_errors=True)
    except BaseException:shutil.rmtree(out,ignore_errors=True);raise

def build(inputs,out,work,*,name=None,seconds,stop=None,quiet=False):
    """Compile and look at the result. inputs: (path, name). Only the compiler runs."""
    from .analysis import run_tool
    from .dotnet_metadata import Assembly
    c=compiler()
    if c is None:raise ValueError("The .NET SDK is not installed on this computer")
    work=Path(work);out=Path(out);(work/"src").mkdir(parents=True);(work/"ref").mkdir();refs=[];seen={};left=[]
    def dll(n,size,get):
        last=PurePosixPath(n.replace("\\","/")).name;key=last.casefold()
        if key in seen:return
        p=work/"ref"/f"{len(refs)}.dll"
        with get() as f,p.open("wb") as t:shutil.copyfileobj(f,t,MIB)
        # A native library next to the others is no reference. The compiler would refuse all of it.
        try:Assembly(p)
        except ValueError as e:
            if type(e).__name__=="NotManaged":p.unlink();left.append(last);return
            if p.stat().st_size<=64*MIB:raise ValueError(f"{last}: {e}") from None
        seen[key]=p;refs.append((last,p))
    texts,project=_read(inputs,dll);project=project or {};names=[n for n,_ in texts];name=name or project.get("name") or "mod"
    if not NAME.fullmatch(name):raise ValueError("Invalid name for the result")
    for i,(_,raw) in enumerate(texts):(work/"src"/f"{i}.cs").write_bytes(raw)
    base="game" if {"mscorlib.dll","system.private.corelib.dll"}&set(seen) else "netstandard2.1"
    if base!="game":
        if c["base"] is None:raise ValueError("The base classes of .NET are missing: neither the game nor this SDK brings them")
        for p in sorted(c["base"].glob("*.dll")):
            if p.name.casefold() not in seen:seen[p.name.casefold()]=p;refs.append((p.name,p))
    made=out/f"{name}.dll";sources=[work/"src"/f"{i}.cs" for i in range(len(texts))]
    if project.get("usings"):(work/"src/usings.cs").write_text(_USING,encoding="utf-8",newline="\n");sources.append(work/"src/usings.cs")
    lines=["-nologo","-nostdlib+","-target:library","-optimize+","-deterministic+","-debug-","-utf8output","-preferreduilang:en-US","-langversion:latest","-nowarn:1701,1702","-out:"+_quote(made),*(["-unsafe+"] if project.get("unsafe") else []),*(["-nullable:enable"] if project.get("nullable") else []),*(["-define:"+";".join(project["defines"])] if project.get("defines") else []),*("-reference:"+_quote(p) for _,p in refs),*(_quote(p) for p in sources)]
    (work/"build.rsp").write_text("\n".join(lines)+"\n",encoding="utf-8",newline="\n");args=[str(c["dotnet"]),str(c["csc"]),"-noconfig","@"+str(work/"build.rsp")];t=run_tool(args,timeout=seconds) if stop is None else _until(args,seconds,stop)
    if t["status"]=="timeout":raise ValueError(f"The compiler did not finish in {seconds} seconds")
    said=errors((t.get("stdout") or "")+"\n"+(t.get("stderr") or ""),names);bad=[e for e in said if e["kind"]=="error"]
    for e in said[:200] if not quiet else ():print(e["kind"]+":",_say(e))
    if t["status"]!="ok" or not made.is_file():
        if not bad:raise ValueError("The compiler stopped: "+((t.get("stderr") or t.get("stdout") or t.get("error") or "no message").strip())[-300:])
        raise SourceError(f"The compiler found {len(bad)} error{'s' if len(bad)>1 else ''}. "+"; ".join(_say(e) for e in bad[:3]),[_say(e) for e in bad])
    a=Assembly(made);r={"schema_version":1,"kind":"mod-build","name":name,"assembly":a.identity(),"compiler":"C# compiler of .NET SDK "+c["version"],"base":base,"sources":[{"name":n,"sha256":hashlib.sha256(raw).hexdigest()} for n,raw in texts],"references":sorted(n for n,_ in refs)[:MOST_REFERENCES],"not_managed":left[:50],
        "uses":[x["name"] for x in a.references()][:100],"warnings":[_say(e) for e in said if e["kind"]=="warning"][:50],"ignored":project.get("ignored",[]),"loader":_loader(made),"tested_in_game":False,"scope":"The source compiles against these DLLs. No DLL, loader or game was run, so nothing here proves that the mod works."}
    (out/"build.json").write_text(json.dumps(r,indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n");return r
def _loader(path):
    """What a loader would see in the result, read from its declarations."""
    from . import bepinex
    try:r=bepinex.read(path)
    except (ValueError,OSError):return None
    names={x["name"] for x in r["references"]}
    if r["plugins"] or r["skipped"]:return {"name":"BepInEx "+(r["generation"] or "?"),"plugins":[{k:p[k] for k in ("guid","name","version")} for p in r["plugins"]],"skipped":r["skipped"][:10]}
    return {"name":"MelonLoader","plugins":[],"skipped":[]} if "MelonLoader" in names else None
