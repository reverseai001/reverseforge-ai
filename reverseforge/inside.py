"""What lies in a ZIP, in a package of a game or in an installer of Windows, as a list. Nothing is run or installed, and only take() writes: one chosen file, to a folder of the person."""
import json
import re
import time
import zipfile
import zlib
import hashlib
from pathlib import Path
from . import creation,mod_scout,msi,redarchive,uepak,uestore,unity,vbf
from .evidence import is_link

MIB=1024*1024
MOST_LISTED=2000;MOST_HASHED=256*MIB;MOST_ONE=64*MIB
# One reader for each package of a game: it gives rows (path, size, packed, problem, named) and the pieces of one row. A new format is one more line here and in identify.py.
PACKS={"VBF":vbf.Pack,"PAK":uepak.Pack,"UTOC":uestore.Pack,"RDAR":redarchive.Pack,"BSA":creation.Bsa,"BA2":creation.Ba2,"UNITYFS":unity.Pack}
FORMATS=("ZIP","APK","JAR","MSI",*PACKS)
def _clean(name):
    """(path with / and without . or .., whether the name would have left the folder)"""
    n=name.replace("\\","/");odd=n.startswith("/") or bool(re.match(r"[A-Za-z]:",n));parts=[]
    for x in re.sub(r"^[A-Za-z]:","",n).split("/"):
        if x in ("","."):continue
        if x=="..":odd=True;continue
        parts.append("".join(c if c.isprintable() else "\ufffd" for c in x))
    return "/".join(parts)[:400],odd
def zipped(path):
    """Every entry with its path, size and, within the limits, the SHA-256 of its content. An entry says nothing about code or a processor."""
    try:mod_scout.zip_directory(path);z=zipfile.ZipFile(path)
    except (zipfile.BadZipFile,NotImplementedError) as e:raise ValueError("The list of this ZIP cannot be read") from e
    rows=[];hashed=0;folders=0;skipped={};names={}
    with z:
        infos=z.infolist();files=[i for i in infos if not i.is_dir()];folders=len(infos)-len(files)
        for i in files[:MOST_LISTED]:
            p,odd=_clean(i.filename);r={"path":p,"size":i.file_size,"packed":i.compress_size,"sha256":None,"note":None};names[p.casefold()]=names.get(p.casefold(),0)+1
            if odd:r["note"]="outside"
            why="password" if i.flag_bits&1 else "large" if i.file_size>MOST_ONE or hashed+i.file_size>MOST_HASHED else None
            if why is None:
                try:
                    h=hashlib.sha256();n=0
                    with z.open(i) as f:
                        while (b:=f.read(MIB)) and n<=i.file_size:h.update(b);n+=len(b)
                    hashed+=n
                    if n==i.file_size:r["sha256"]=h.hexdigest()
                    else:why="damaged"
                except (zipfile.BadZipFile,zlib.error,EOFError,OSError,ValueError):why="damaged"
                except (NotImplementedError,RuntimeError):why="unsupported"
            if why:skipped[why]=skipped.get(why,0)+1;r["note"]=r["note"] or why
            rows.append(r)
    for r in rows:
        if names[r["path"].casefold()]>1:r["note"]=r["note"] or "repeated"
    return {"schema_version":1,"kind":"zip","classification":"observed","count":len(files),"folders":folders,"bytes":sum(i.file_size for i in files),"packed":sum(i.compress_size for i in files),"files":rows,"limit":MOST_LISTED,"without_hash":skipped,"limits":{"listed":MOST_LISTED,"hashed_bytes":MOST_HASHED,"hashed_file_bytes":MOST_ONE},"scope":"The names and sizes are the ones of the ZIP. Nothing was unpacked to the disk or run. A name or an ending does not prove what a file is."}
def pack_kind(path):
    """Which reader opens this file, from its first and last bytes alone: a package of a game can be far too large to hash only to name it."""
    if is_link(path) or not Path(path).is_file():raise ValueError("Expected regular non-link file")
    with Path(path).open("rb") as f:head=f.read(16)
    if head[:4]==vbf.MAGIC:return "VBF"
    if head[:4]==redarchive.MAGIC:return "RDAR"
    if head==uestore.MAGIC:return "UTOC"
    if head[:8]==unity.MAGIC:return "UNITYFS"
    k=creation.kind(head,Path(path).stat().st_size)
    if k:return k
    if uepak.footer(path):return "PAK"
    raise ValueError("This is no package of a game that can be read here (VBF, or PAK and UTOC of Unreal Engine 4 to 6, .archive of REDengine 4, BSA and BA2 of Bethesda's engines, or a bundle of Unity)")
def packed(path,kind,*,most=MOST_LISTED,find=None,hashed=MOST_HASHED):
    """The same list for a package of a game. count and bytes are always of the whole package; types says what the rows beyond the limit are."""
    pack=PACKS[kind](path);rows=[];skipped={};types={};names={};done=0;matched=0;want=(find or "").casefold();also=pack.alias(find) if find and hasattr(pack,"alias") else None
    for r in pack.rows:
        p,odd=_clean(r["path"]);end="(no name)" if p.startswith("(no name)/") else Path(p).suffix.lower()[:20] or "(none)";t=types.setdefault(end,[0,0]);t[0]+=1;t[1]+=r["size"];names[p.casefold()]=names.get(p.casefold(),0)+1
        if want not in p.casefold() and p!=also:continue
        matched+=1
        if len(rows)>=most:continue
        x={"path":p,"size":r["size"],"packed":r["packed"],"sha256":None,"note":"outside" if odd else None};why=r["problem"] if r["problem"] else "large" if r["size"]>MOST_ONE or done+r["size"]>hashed else None
        if why is None:
            h=hashlib.sha256()
            try:
                for b in pack.pieces(r):h.update(b)
                x["sha256"]=h.hexdigest();done+=r["size"]
            except (ValueError,OSError):why="damaged"
        if why:skipped[why]=skipped.get(why,0)+1;x["note"]=x["note"] or why
        elif not r["named"]:x["note"]=x["note"] or "unfound"
        rows.append(x)
    for x in rows:
        if names[x["path"].casefold()]>1:x["note"]=x["note"] or "repeated"
    bad=sum(r["problem"]=="damaged" for r in pack.rows)
    return {"schema_version":1,"kind":kind.lower(),"classification":"observed","count":len(pack.rows),"matched":matched,"folders":0,"bytes":sum(r["size"] for r in pack.rows),"packed":sum(r["packed"] for r in pack.rows if r["problem"]!="damaged"),"damaged":bad,"header_agrees":pack.agrees,**({"about":pack.about} if pack.about else {}),
        "types":[{"type":k,"files":n,"bytes":b} for k,(n,b) in sorted(types.items(),key=lambda x:(-x[1][1],x[0]))[:40]],"files":rows,"limit":most,"partial":matched>len(rows),"without_hash":skipped,"limits":{"listed":most,"hashed_bytes":hashed,"hashed_file_bytes":MOST_ONE},"scope":"The names and sizes are the ones that the package declares. Only a file with a SHA-256 was read to its end. Nothing was unpacked to the disk or run."}
def take(path,name,folder,*,authorized):
    """One file of a package of a game, as a new file in a folder of the person. Nothing there is replaced and the package is only read."""
    if not authorized:raise ValueError("Explicit authorization required")
    path=Path(path);folder=Path(folder)
    kind=pack_kind(path)
    if not folder.is_absolute() or not folder.is_dir():raise ValueError("Choose a folder that exists")
    pack=PACKS[kind](path);hits=[r for r in pack.rows if r["path"]==name]
    if len(hits)!=1:raise ValueError("The package holds no file with this path" if not hits else "The package holds this path more than once")
    leaf=re.sub(r"[^\w.-]+","_",_clean(name)[0].rsplit("/",1)[-1]).strip("._")[:120] or "arquivo"
    if re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?",leaf):leaf="_"+leaf
    to=folder/leaf;h=hashlib.sha256();size=0
    try:f=to.open("xb")
    except FileExistsError as e:raise ValueError("This folder already has a file with this name") from e
    try:
        with f:
            for b in pack.pieces(hits[0]):f.write(b);h.update(b);size+=len(b)
    except (ValueError,OSError):to.unlink(missing_ok=True);raise
    return {"status":"copied","path":str(to),"size":size,"sha256":h.hexdigest(),"from":name}
def look(path):
    from .identify import identify
    path=Path(path)
    if is_link(path):raise ValueError("Expected regular non-link file")
    f=identify(path)
    if f["format"] not in FORMATS:raise ValueError("Only a ZIP, a package of a game (VBF, PAK, UTOC, .archive, BSA, BA2, UnityFS) or an installer of Windows (MSI) can be listed")
    return {"input":{k:f[k] for k in ("name","size","sha256","format")},**(msi.read(path,authorized=True) if f["format"]=="MSI" else packed(path,f["format"]) if f["format"] in PACKS else zipped(path))}
def export(path,folder,*,authorized):
    """The list as a JSON file in a folder of the person. Nothing there is replaced."""
    if not authorized:raise ValueError("Explicit authorization required")
    folder=Path(folder)
    if not folder.is_absolute() or not folder.is_dir():raise ValueError("Choose a folder that exists")
    d=look(path);name=(re.sub(r"[^\w.-]+","_",Path(path).stem).strip("._")[:60] or "arquivo")+"-inventario";to=next((p for n in range(1,1000) if not (p:=folder/(name+(f" ({n})" if n>1 else "")+".json")).exists()),None)
    if to is None:raise ValueError("Too many copies with this name")
    with to.open("x",encoding="utf-8",newline="\n") as f:json.dump({**d,"made":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())},f,indent=1,ensure_ascii=False);f.write("\n")
    return {"status":"copied","path":str(to),"size":to.stat().st_size}
