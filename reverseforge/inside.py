"""What lies in a ZIP or in an installer of Windows, as a list. Nothing is written to the disk, run or installed."""
import json
import re
import time
import zipfile
import zlib
import hashlib
from pathlib import Path
from . import mod_scout,msi
from .evidence import is_link

MIB=1024*1024
MOST_LISTED=2000;MOST_HASHED=256*MIB;MOST_ONE=64*MIB
FORMATS=("ZIP","APK","JAR","MSI")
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
def look(path):
    from .identify import identify
    path=Path(path)
    if is_link(path):raise ValueError("Expected regular non-link file")
    f=identify(path)
    if f["format"] not in FORMATS:raise ValueError("Only a ZIP or an installer of Windows (MSI) can be listed")
    return {"input":{k:f[k] for k in ("name","size","sha256","format")},**(msi.read(path,authorized=True) if f["format"]=="MSI" else zipped(path))}
def export(path,folder,*,authorized):
    """The list as a JSON file in a folder of the person. Nothing there is replaced."""
    if not authorized:raise ValueError("Explicit authorization required")
    folder=Path(folder)
    if not folder.is_absolute() or not folder.is_dir():raise ValueError("Choose a folder that exists")
    d=look(path);name=(re.sub(r"[^\w.-]+","_",Path(path).stem).strip("._")[:60] or "arquivo")+"-inventario";to=next((p for n in range(1,1000) if not (p:=folder/(name+(f" ({n})" if n>1 else "")+".json")).exists()),None)
    if to is None:raise ValueError("Too many copies with this name")
    with to.open("x",encoding="utf-8",newline="\n") as f:json.dump({**d,"made":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())},f,indent=1,ensure_ascii=False);f.write("\n")
    return {"status":"copied","path":str(to),"size":to.stat().st_size}
