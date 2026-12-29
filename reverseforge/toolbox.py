"""The outside programs that this one can install, renew and remove by itself, each from its official page with a pinned SHA-256.

One program is one folder below the tools folder of ReverseForge. Nothing else of the computer changes: no administrator, no PATH, no
registry. A folder gets its name only when everything in it is there, and a download that was interrupted goes on where it stopped.
Only the standard library is used, because scripts/setup-worker.py runs this before anything is installed.
"""
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from .evidence import is_link

WINDOWS=os.name=="nt"
CAP=2*1024**3
STEP="RF_STEP "
class Stopped(Exception):"""The person stopped it."""

# ---- recipes

_GH="https://github.com/"
def _tool(name,version,folder,family,exe,license,page,win=None,linux=None,needs=(),top=True,more=()):
    """exe: the file that must be there, for Windows and Linux. top: the package holds one folder. win and linux: address, SHA-256, size of the package, size on disk. more: smaller packages that go into a folder of it, same order."""
    return {"name":name,"version":version,"folder":folder,"family":family,"exe":exe[0 if WINDOWS else 1],"license":license,"page":page,"get":win if WINDOWS else linux,"needs":list(needs),"top":top,"more":list(more)}
# The sums were compared on 2026-12-29 with the ones that each project publishes, where it does. Disk sizes were measured after unpacking.
RECIPES={
    "java":_tool("JDK (Temurin)","25.0.5.1","jdk-25.0.5.1","jdk-25",("bin/java.exe","bin/java"),"GPL-2.0 with Classpath Exception","https://adoptium.net/",
        (_GH+"adoptium/temurin25-binaries/releases/download/jdk-25.0.5.1%2B2/OpenJDK25U-jdk_x64_windows_hotspot_25.0.5.1_2.zip","849d380ab0a64d9098e7d3a2de28beb73841c3b255c8284f019ccd8748c5eb5b",141295462,303*10**6),
        (_GH+"adoptium/temurin25-binaries/releases/download/jdk-25.0.5.1%2B2/OpenJDK25U-jdk_x64_linux_hotspot_25.0.5.1_2.tar.gz","760f91b22c3efc9bd1b64ff950598231be82928cc807e30691a0e7a2995a62c0",141362230,303*10**6)),
    # Gradle 8.14 does not run on Java 25, and Ghidra needs at least 21.
    "jdk17":_tool("JDK 17 (Temurin)","17.0.21.1","jdk-17.0.21.1","jdk-17",("bin/java.exe","bin/java"),"GPL-2.0 with Classpath Exception","https://adoptium.net/",
        (_GH+"adoptium/temurin17-binaries/releases/download/jdk-17.0.21.1%2B2/OpenJDK17U-jdk_x64_windows_hotspot_17.0.21.1_2.zip","eafba0944f777abdc74d5aad16049c9b5a1275b6ce99e2939ba9f7f3e6f08c87",191150540,318*10**6),
        (_GH+"adoptium/temurin17-binaries/releases/download/jdk-17.0.21.1%2B2/OpenJDK17U-jdk_x64_linux_hotspot_17.0.21.1_2.tar.gz","0b0ac5eab6db6abaec68c9913bcddb31321e5da411c45073d520d9c125e6f7b4",193630735,333*10**6)),
    "ghidra":_tool("Ghidra","12.2","ghidra_12.2_PUBLIC","ghidra_",("support/analyzeHeadless.bat","support/analyzeHeadless"),"Apache-2.0",_GH+"NationalSecurityAgency/ghidra",
        *[(_GH+"NationalSecurityAgency/ghidra/releases/download/Ghidra_12.2_build/ghidra_12.2_PUBLIC_20261016.zip","2c2cd776db3c1f6a097ba418922378ac3649cadd5e844a6f5f088ae628a7be67",569712708,885*10**6)]*2,needs=("java",)),
    "jadx":_tool("JADX","1.5.3","jadx-1.5.3","jadx-",("bin/jadx.bat","bin/jadx"),"Apache-2.0",_GH+"skylot/jadx",
        *[(_GH+"skylot/jadx/releases/download/v1.5.3/jadx-1.5.3.zip","8280f3799c0273fe797a2bcd90258c943e451fd195f13d05400de5e6451d15ec",116608944,127*10**6)]*2,needs=("java",),top=False),
    "gradle":_tool("Gradle","8.14","gradle-8.14","gradle-",("bin/gradle.bat","bin/gradle"),"Apache-2.0","https://gradle.org/releases/",
        *[("https://services.gradle.org/distributions/gradle-8.14-bin.zip","61ad310d3c7d3e5da131b76bbf22b5a4c0786e9d892dae8c1658d4b484de3caa",137391539,152*10**6)]*2,needs=("jdk17",)),
    # .NET 10 does not bring the classes that mods for Unity and Mono are compiled against, older ones did.
    "csc":_tool(".NET SDK","10.0.405","dotnet-sdk-10.0.405","dotnet-sdk-",("dotnet.exe","dotnet"),"MIT","https://dotnet.microsoft.com/download",
        ("https://builds.dotnet.microsoft.com/dotnet/Sdk/10.0.405/dotnet-sdk-10.0.405-win-x64.zip","d88229e853e254122027af63a802d62bbc70e3e83779b1a7adfebb00def9c794",303609984,812*10**6),
        ("https://builds.dotnet.microsoft.com/dotnet/Sdk/10.0.405/dotnet-sdk-10.0.405-linux-x64.tar.gz","503f51433c556f1e9c7dacfd2f30d0c77fa4a4d0d9fb0d80859255a15f7fd56f",243163691,645*10**6),top=False,
        more=[("https://api.nuget.org/v3-flatcontainer/netstandard.library.ref/2.1.0/netstandard.library.ref.2.1.0.nupkg","46ea2fcbd10a817685b85af7ce0c397d12944bdc81209e272de1e05efd33c78a",2955681,21*10**6,"packs/NETStandard.Library.Ref/2.1.0")]),
    "ilspycmd":_tool("ILSpy (ilspycmd)","10.1.1.8388","ilspycmd-10.1.1.8388","ilspycmd-",("bin/ilspycmd.cmd","bin/ilspycmd"),"MIT",_GH+"icsharpcode/ILSpy",
        *[("https://api.nuget.org/v3-flatcontainer/ilspycmd/10.1.1.8388/ilspycmd.10.1.1.8388.nupkg","17a8baf571c889516bf8c268e3089156ba4cdfc2192a814206a3233581c9ae77",4359891,11*10**6)]*2,needs=("csc",),top=False),
    "cmake":_tool("CMake","4.1.2","cmake-4.1.2","cmake-",("bin/cmake.exe","bin/cmake"),"BSD-3-Clause","https://cmake.org/download/",
        (_GH+"Kitware/CMake/releases/download/v4.1.2/cmake-4.1.2-windows-x86_64.zip","82730741149681597510a4bc7095da1460b472dac24eaf9c23ad7440f47753ab",48615221,127*10**6),
        (_GH+"Kitware/CMake/releases/download/v4.1.2/cmake-4.1.2-linux-x86_64.tar.gz","773cc679c3a7395413bd096523f8e5d6c39f8718af4e12eb4e4195f72f35e4ab",56422378,164*10**6)),
    "gcc":_tool("GCC (WinLibs)","16.2.0","gcc-16.2.0","gcc-",("bin/gcc.exe","bin/gcc"),"GPL-3.0-or-later","https://winlibs.com/",
        (_GH+"brechtsanders/winlibs_mingw/releases/download/16.2.0posix-14.0.0-ucrt-r2/winlibs-x86_64-posix-seh-gcc-16.2.0-mingw-w64ucrt-14.0.0-r2.zip","d5dbafc4a170e762ca6143151ec918fb9e2c72736fb14cd704abebc6bdd5276a",273613326,960*10**6)),
}
MINE=tuple(k for k,r in RECIPES.items() if r["get"])  # that this system can install
def sizes(k):
    """(download, on disk) in bytes."""
    rows=[RECIPES[k]["get"],*RECIPES[k]["more"]];return sum(r[2] for r in rows),sum(r[3] for r in rows)

# ---- telling how far it is

class Teller:
    """Lines of the log for the window: each new stage, and at most one a second inside it. The speed is the one of the last ten seconds."""
    def __init__(self,tool,name,index=1,of=1,out=print):self.head={"tool":tool,"name":name,"index":index,"of":of};self.out=out;self.stage=None;self.last=0;self.marks=[]
    def __call__(self,stage,done=None,total=None,**more):
        now=time.monotonic()
        if stage!=self.stage:self.stage=stage;self.marks=[]
        elif now-self.last<1:return
        self.last=now;r={**self.head,"stage":stage,"at":int(time.time())}
        if done is not None:
            self.marks=[m for m in self.marks if now-m[0]<=10]+[(now,done)];a,b=self.marks[0];speed=(done-b)/(now-a) if now-a>=1 and done>b else None
            r.update(done=done,total=total,speed=speed and int(speed),left=int((total-done)/speed)+1 if speed and total and total>=done else None)
        self.out(STEP+json.dumps({**r,**more}))

def read_steps(text):
    """The log without those lines, the newest step, and what each tool came to."""
    rows=[];last=None;ended={}
    for line in text.splitlines():
        if not line.startswith(STEP):rows.append(line);continue
        try:r=json.loads(line[len(STEP):])
        except ValueError:continue
        if type(r) is not dict or not isinstance(r.get("tool"),str):continue
        k=r["tool"];ended.pop(k,None)
        if r.get("stage") in ("done","failed"):ended[k]={"tool":k,"name":str(r.get("name") or k),"stage":"removed" if r["stage"]=="done" and last and last["tool"]==k and last.get("stage")=="remove" else r["stage"]}
        last=r
    return "\n".join(rows)+("\n" if rows else ""),last,list(ended.values())

# ---- getting a package

def _quiet(*a,**k):pass
def _never():return False
def long(p):
    """Ghidra has long paths, which Windows accepts only in this form."""
    return Path("\\\\?\\"+str(p)) if WINDOWS and not str(p).startswith("\\\\") else Path(p)

def download(url,sha,target,*,size=None,say=_quiet,stop=_never,part=None):
    """Three tries without any progress end it. `part` stays when it is interrupted, and the next call goes on from there."""
    part=part or target.with_name(target.name+".part");h=hashlib.sha256();have=0;bad=0
    if is_link(part):raise ValueError("Unsafe link in the folder of the tools")
    if part.is_file():
        with part.open("rb") as f:
            while b:=f.read(1<<20):h.update(b);have+=len(b)
    if have>(size or CAP):part.unlink();h=hashlib.sha256();have=0
    if have:say("download",have,size)
    while size is None or have<size:
        before=have
        try:
            q=urllib.request.Request(url,headers={"User-Agent":"ReverseForge","Accept-Encoding":"identity",**({"Range":f"bytes={have}-"} if have else {})})
            with urllib.request.urlopen(q,timeout=60) as r,part.open("ab") as f:
                if not r.geturl().startswith("https://"):raise ValueError("The download left HTTPS")
                if have and getattr(r,"status",200)!=206:f.truncate(0);h=hashlib.sha256();have=before=0  # this server begins again
                said=(getattr(r,"headers",None) or {}).get("Content-Length");first=have
                while b:=r.read(1<<18):
                    have+=len(b);h.update(b);f.write(b);say("download",have,size)
                    if have>(size or CAP):raise ValueError("The download is larger than expected, so it does not have the pinned SHA-256; nothing was installed")
                    if stop():raise Stopped()
            if size is None or have==size:break
            if said is None or have-first>=int(said):raise ValueError("The whole answer has another size, so it does not have the pinned SHA-256; nothing was installed")
            raise OSError("the connection ended early")
        except OSError as e:
            if isinstance(e,urllib.error.HTTPError) and e.code==416:part.unlink(missing_ok=True);h=hashlib.sha256();have=0
            bad=1 if have>before else bad+1
            if bad>=3:raise ValueError(f"Download failed: {e}. The part that is here stays, and the next try goes on from it") from None
            for _ in range(30*bad):
                if stop():raise Stopped() from None
                time.sleep(0.1)
        except ValueError:part.unlink(missing_ok=True);raise
    say("verify")
    if h.hexdigest()!=sha:part.unlink();raise ValueError("The download does not have the pinned SHA-256; nothing was installed")
    os.replace(part,target)

def extract(archive,into,say=_quiet,stop=_never):
    """Only called for a file with the pinned hash. Both formats still refuse paths outside the folder."""
    if archive.suffix==".zip":
        with zipfile.ZipFile(archive) as z:
            rows=z.infolist();total=sum(i.file_size for i in rows);done=0
            for i in rows:
                if stop():raise Stopped()
                p=z.extract(i,into);done+=i.file_size;say("unpack",done,total)
                if not WINDOWS and i.external_attr>>16&0o111 and not i.is_dir():os.chmod(p,0o755)
    else:
        safe={"filter":"data"} if hasattr(tarfile,"data_filter") else {}  # Debian 12 may lack it
        def watched(rows,f,total):
            for m in rows:
                if stop():raise Stopped()
                say("unpack",min(f.tell(),total),total);yield m
        with archive.open("rb") as f,tarfile.open(fileobj=f) as t:t.extractall(into,members=watched(t,f,archive.stat().st_size),**safe)

# ILSpy is a program for .NET. This starts it with the .NET SDK that is beside it, else with the one of the computer.
_CMD='@echo off\r\nsetlocal\r\nset "RF_DOTNET=dotnet"\r\nif exist "%~dp0..\\..\\{sdk}\\dotnet.exe" set "RF_DOTNET=%~dp0..\\..\\{sdk}\\dotnet.exe"\r\n"%RF_DOTNET%" "%~dp0..\\tools\\net10.0\\any\\ilspycmd.dll" %*\r\nexit /b %errorlevel%\r\n'
_SH='#!/bin/sh\nhere=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd) || exit 1\ndotnet="$here/../{sdk}/dotnet"; [ -x "$dotnet" ] || dotnet=dotnet\nexport DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1\nexec "$dotnet" "$here/tools/net10.0/any/ilspycmd.dll" "$@"\n'
# GCC cuts the way to this one file at a space when it links, so nothing could be built below a folder like "Ana Silva". Its own specs file, in the
# place where it looks for one, names the file in the way that it handles well. Everything else in it is what this GCC says about itself.
_CUT,_WHOLE="%:if-exists(default-manifest.o%s)","default-manifest.o%s"
def _spaces(folder,exe):
    q=subprocess.run([str(exe).removeprefix("\\\\?\\"),"-dumpspecs"],stdin=subprocess.DEVNULL,capture_output=True,timeout=120);t=q.stdout.decode("utf-8","replace").replace("\r\n","\n");at=list(folder.glob("lib/gcc/*/*/libgcc.a"))
    if q.returncode or len(at)!=1:raise ValueError("GCC does not start, so it was not installed")
    if _CUT in t:(at[0].parent/"specs").write_text(t.replace(_CUT,_WHOLE),encoding="utf-8",newline="\n")
def _finish(ident,folder,dest):
    if ident=="gcc" and " " in str(dest):_spaces(folder,folder/RECIPES[ident]["exe"])
    if ident=="ilspycmd":
        (folder/"bin").mkdir(exist_ok=True);sdk=RECIPES["csc"]["folder"];p=folder/RECIPES[ident]["exe"];p.write_text((_CMD if WINDOWS else _SH).replace("{sdk}",sdk),encoding="ascii",newline="");p.chmod(0o755)

def _rename(a,b):
    for n in range(20):
        try:return os.rename(long(a),long(b))
        except PermissionError:  # Windows, while a virus scanner reads the new files or a program still uses the old ones
            if n==19:raise ValueError(f"{Path(a).name} is in use. Close what uses it and try again") from None
            time.sleep(0.5)

def _aside(p,tools):
    """Take the name from a folder, so nothing starts from it while it goes away. Returns where it is now."""
    old=Path(tempfile.mkdtemp(prefix=".old-",dir=tools))/"x"
    try:_rename(p,old)
    except (ValueError,OSError):
        with contextlib.suppress(OSError):old.parent.rmdir()
        raise
    return old

def _wipe(p):
    """A folder that has already lost its name. What Windows still holds goes away the next time."""
    def writable(f,path,_):
        with contextlib.suppress(OSError):os.chmod(path,0o700);f(path)
    shutil.rmtree(long(p),**({"onexc":writable} if sys.version_info>=(3,12) else {"onerror":writable}))

def _part(tools,sha):return Path(tools)/f".get-{sha[:16]}"
_LEFT=re.compile(r"\.(?:get-[0-9a-f]{16}|new-\w+|old-\w+)")
def leftovers(tools):
    """What an interrupted download, unpacking or removal left behind. Only names that this module makes."""
    try:return [p for p in Path(tools).iterdir() if _LEFT.fullmatch(p.name) and not is_link(p)]
    except OSError:return []

def put(tools,name,url,sha,size=None,*,ident=None,top=True,again=False,say=_quiet,stop=_never):
    """One package becomes one folder. The last step is one rename, so an interrupted setup leaves no half tool."""
    tools=Path(tools);dest=tools/name
    if is_link(dest):raise ValueError("Unsafe link in the folder of the tools")
    if dest.is_dir() and not again:return dest
    part=_part(tools,sha)
    with tempfile.TemporaryDirectory(prefix=".new-",dir=tools,ignore_cleanup_errors=True) as t:
        t=Path(t);a=t/("a.tar.gz" if url.endswith(".tar.gz") else "a.zip");part.exists() or say("download",0,size);download(url,sha,a,size=size,say=say,stop=stop,part=part);out=long(t)/"x";out.mkdir();say("unpack",0,None);extract(a,out,say,stop);a.unlink();inner=list(out.iterdir())
        if top and (len(inner)!=1 or not inner[0].is_dir()) or not inner:raise ValueError("Unexpected content of "+name)
        new=inner[0] if top else out
        for u,s,n,_,into in RECIPES[ident]["more"] if ident else ():a=t/"b.zip";say("download",0,n);download(u,s,a,size=n,say=say,stop=stop,part=_part(tools,s));extract(a,new/into,stop=stop);a.unlink()
        _finish(ident,new,dest);say("place")
        if ident and not (new/RECIPES[ident]["exe"]).is_file():raise ValueError("Unexpected content of "+name)
        old=_aside(dest,tools) if dest.is_dir() else None
        try:_rename(new,dest)
        except (OSError,ValueError):
            if old:_rename(old,dest);old.parent.rmdir()
            raise
        if old:_wipe(old.parent)
    return dest

def refuse(tools,idents):
    if WINDOWS and {"java","ghidra"}&set(idents) and not str(tools).isascii():raise ValueError("Ghidra does not start on Windows if the folder of the JDK has letters like \u00e3 or \u00e7. Choose another one, for example --into C:\\ReverseForge. Your projects can stay where they are")

def install(tools,idents,*,again=False,stop=_never,out=print,index=0,of=None):
    """Get these programs one after the other. An older version of the same program goes away once the new one is there."""
    tools=Path(tools);refuse(tools,idents);tools.mkdir(parents=True,exist_ok=True)
    for n,k in enumerate(idents,1):
        r=RECIPES[k]
        if not r["get"]:raise ValueError(f"{r['name']} is not installed by this program on this system")
        say=Teller(k,r["name"],index+n,of or index+len(idents),out);url,sha,size,_=r["get"];whole=sum(sizes(k))+300*10**6
        if shutil.disk_usage(tools).free<whole:raise ValueError(f"Not enough free disk space for {r['name']}: {whole//10**6} MB are needed")
        out(f"{r['name']} {r['version']}: {url}")
        try:put(tools,r["folder"],url,sha,size,ident=k,top=r["top"],again=again,say=say,stop=stop)
        except (ValueError,OSError):say("failed");raise
        for p in older(tools,k):remove(tools,p.name)
        say("done")
    for p in leftovers(tools):
        if not p.name.startswith(".get-"):_wipe(p)

# ---- what is here

def _here(tools,k):
    """Folders of this program below the tools folder that really have it, the pinned version first, then the newest."""
    r=RECIPES[k];tools=Path(tools);key=lambda p:(p.name==r["folder"],[int(x) for x in re.findall(r"\d+",p.name)])
    try:return sorted((p for p in tools.iterdir() if p.name.startswith(r["family"]) and p.is_dir() and not is_link(p) and (p/r["exe"]).is_file()),key=key,reverse=True)
    except OSError:return []
def find(tools,k):return next(iter(_here(tools,k)),None) if k in RECIPES else None
def older(tools,k):return [p for p in _here(tools,k) if p.name!=RECIPES[k]["folder"]]
def size(p):
    n=0
    for d,_,files in os.walk(long(p)):
        for f in files:
            with contextlib.suppress(OSError):n+=os.lstat(os.path.join(d,f)).st_size
    return n
def installed(tools):
    """Every program that is here, with its real size. `old`: there is a newer pinned version."""
    out=[]
    for k,r in RECIPES.items():
        for p in _here(tools,k):out.append({"id":k,"name":r["name"],"folder":str(p),"version":r["version"] if p.name==r["folder"] else p.name[len(r["family"]):].strip("-_") or p.name,"old":p.name!=r["folder"],"newest":r["version"],"bytes":size(p),"license":r["license"],"page":r["page"],"address":r["get"][0] if r["get"] else None,"sha256":r["get"][1] if r["get"] else None,"since":int(p.stat().st_mtime)})
    return out

def remove(tools,name):
    """Take one folder of a known program away. First it loses its name, so nothing starts from a half removed folder."""
    tools=Path(tools);p=tools/name
    if Path(name).name!=name or not any(name.startswith(r["family"]) for r in RECIPES.values()) or is_link(p) or not p.is_dir():raise ValueError("This is not a program that ReverseForge installed")
    _wipe(_aside(p,tools).parent)

# ---- Java versions, read from the file that every JDK carries

def java_major(home):
    """17 for a JDK 17, or None when the folder does not say."""
    try:m=re.search(r'^JAVA_VERSION="(?:1\.)?(\d+)',(Path(home)/"release").read_text(encoding="utf-8",errors="replace")[:20000],re.M)
    except (OSError,TypeError):return None
    return int(m[1]) if m else None
