"""7z and RAR packages, opened with a program that is on this computer already and kept as a ZIP that every other part can read.

The original package stays as it is. Windows brings such a program (tar.exe, which is bsdtar); 7-Zip is used if it is there. Nothing
from the package is run. It is unpacked into a folder of its own with limits for size, number and time, links are refused, and
the names are checked again by the reader of ZIP files (mod_scout.members)."""
import contextlib
import os
import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from pathlib import Path
from . import diagnostics,projects,stores
from .artifacts import _inside,_load,add
from .evidence import is_link
from .largefiles import MIB

ENDINGS=(".7z",".rar")
MOST=10000;MOST_BYTES=8192*MIB;SECONDS=900
_LINK=re.compile(r"(?m)^(Symbolic Link|Hard Link) = \S|^Path = (/|[A-Za-z]:|\\|(.*[\\/])?\.\.([\\/]|$))")

def tools():
    """Programs on this computer that open these packages: (kind, path). They are only found."""
    out=[];nt=os.name=="nt"
    if nt and (p:=Path(os.environ.get("SystemRoot",r"C:\Windows"))/"System32/tar.exe").is_file():out.append(("bsdtar",str(p)))  # another tar in PATH can be GNU tar, which cannot do it
    if p:=shutil.which("bsdtar"):out.append(("bsdtar",p))
    found=[shutil.which(n) for n in ("7zz","7z","7za")]
    if nt:found+=[str(p) for v in ("ProgramFiles","ProgramFiles(x86)") if os.environ.get(v) and (p:=Path(os.environ[v])/"7-Zip/7z.exe").is_file()]
    return out+[("7z",p) for p in dict.fromkeys(x for x in found if x)]

def _size(folder):
    n=total=0
    for d,dirs,files in os.walk(folder):
        for x in (*dirs,*files):
            if is_link(Path(d,x)):raise ValueError("The package contains a link")
        for x in files:
            n+=1
            with contextlib.suppress(FileNotFoundError):
                s=os.lstat(os.path.join(d,x));total+=s.st_size
                if s.st_nlink>1:raise ValueError("The package contains a link")  # a second name of a file, inside or outside
    if n>MOST or total>MOST_BYTES:raise ValueError(f"The package holds too much: at most {MOST} files and {MOST_BYTES//(1024*MIB)} GB")
    return n,total

def _run(args,cwd,watch=None,seconds=SECONDS):
    """Run one of the programs without a console or a terminal, so that it cannot ask for a password. watch looks at the folder it writes."""
    extra={"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {"start_new_session":True}
    env={k:v for k,v in os.environ.items() if k.upper() in ("PATH","SYSTEMROOT","WINDIR","TEMP","TMP","TMPDIR")}
    if os.name!="nt":env["LC_ALL"]="C.UTF-8"
    with tempfile.TemporaryFile() as out:
        p=subprocess.Popen(args,cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,**extra);end=time.monotonic()+seconds
        try:
            while True:
                try:p.wait(0.5);break
                except subprocess.TimeoutExpired:
                    if watch:_size(watch)
                    if shutil.disk_usage(cwd).free<512*MIB:raise ValueError("Not enough free disk space to open this package") from None
                    if time.monotonic()>end:raise ValueError("The package could not be opened in time") from None
        finally:
            if p.poll() is None:p.kill();p.wait()
        out.seek(0);return p.returncode,out.read(4*MIB).decode("utf-8","replace")

def _unpack(kind,exe,work,name):
    to=work/"files"
    if to.exists():shutil.rmtree(to)
    to.mkdir()
    if kind=="7z":
        code,text=_run([exe,"l","-slt","-ba","-p-",name],work,seconds=120)
        if code:return text
        if _LINK.search(text):raise ValueError("The package contains a link or an unsafe path")
    code,text=_run([exe,"x","-y","-p-","-ofiles",name] if kind=="7z" else [exe,"-x","-f",name,"-C","files"],work,to)
    if code==0 and _size(to)[0]:return None
    return text or "no files"

def as_zip(root,ident,*,authorized):
    """The content of a recorded 7z or RAR package as a ZIP in the project. Asked again, the same ZIP is given."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=projects._root(root);r=next((x for x in _load(root)["items"] if x["id"]==ident),None);p=_inside(root,r["path"])[1] if r else None
    if p is None or not p.is_file():raise ValueError("Unknown file of this project")
    if p.suffix.lower() not in ENDINGS:raise ValueError("Only 7z and RAR packages are opened this way")
    rel=f"inputs/opened/{re.sub(r'[^A-Za-z0-9_.-]+','_',p.stem)[:80].strip('.') or 'package'}-{r['sha256'][:12]}.zip";to=_inside(root,rel)[1]
    if to.is_file() and (old:=next((x for x in _load(root)["items"] if x["path"]==rel),None)):return {**old,"status":"unchanged"}
    have=tools()
    if not have:raise ValueError("No program on this computer opens 7z or RAR. Windows 11 has one; 7-Zip is another")
    if shutil.disk_usage(root).free<4*r["size"]+1024*MIB:raise ValueError("Not enough free disk space to open this package")
    base=_inside(root,"private/opening")[1];stores._make(root,base);stores._make(root,to.parent);said=""
    with diagnostics.operation("package.open",part="workshop",expected=(ValueError,OSError),data={"bytes":r["size"]}),tempfile.TemporaryDirectory(prefix="p-",dir=base) as t:
        work=Path(t);name="package"+p.suffix.lower()
        try:os.link(p,work/name)
        except OSError:shutil.copyfile(p,work/name)
        for kind,exe in have:
            said=_unpack(kind,exe,work,name)
            if said is None:break
        else:raise ValueError("The package could not be opened. It may be damaged, have a password, or need a newer program: "+" ".join(said.split())[-200:])
        files=sorted(x for x in (work/"files").rglob("*") if x.is_file());made=work/"made.zip"
        with zipfile.ZipFile(made,"w",zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for f in files:
                info=zipfile.ZipInfo(f.relative_to(work/"files").as_posix(),(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o644<<16
                with f.open("rb") as a,z.open(info,"w",force_zip64=f.stat().st_size>1024*MIB) as b:shutil.copyfileobj(a,b,MIB)
        from .mod_scout import members
        members(made);os.replace(made,to)
    return {**add(root,rel,authorized=True,kind="derived",origin=f"The content of {ident} as a ZIP"),"status":"opened","files":len(files)}
