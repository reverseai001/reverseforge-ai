"""Files of a project as a person handles them: where they are, opening, copying out, and removal.

Only three kinds can be removed here: copies that were imported into inputs/, whole results of finished jobs, and single
textures of a texture result. The file that a copy came from is never known to this module, so it cannot be touched, and neither can a copy in Google Drive.
A removal is first shown as an exact list with a code; only that list can be approved.
"""
import functools
import os
import re
import shutil
import struct
import subprocess
import uuid
from datetime import date
from pathlib import Path
from . import cache,dds,jobs,policy,projects,survey
from .artifacts import REGISTER,_inside,_load
from .evidence import is_link,load_object
from .largefiles import MIB,stream_hash
from .projects import _lock,_root
from .stores import _write
from .worker import _measure,check_record
IMAGES={".png",".jpg",".jpeg",".tga",".dds",".bmp",".webp"}  # what the window can show

# Origins that artifacts.bring writes: only then is the file in inputs/ a copy.
COPIED=("Chosen by the user: ","written by ","made by a team of agents, ")
OPENABLE={".png",".jpg",".jpeg",".webp",".bmp",".tga",".dds",".tif",".tiff",".gif",".json",".txt",".md",".csv",".log",".c",".h"}

# ---- facts

def picture_facts(path):
    """Format and size of a picture, from its header only. None for everything else."""
    try:
        with Path(path).open("rb") as f:raw=f.read(148)
        if raw[:8]==b"\x89PNG\r\n\x1a\n" and raw[12:16]==b"IHDR":
            w,h=struct.unpack_from(">II",raw,16);return {"format":"PNG","width":w,"height":h,"bits_per_channel":raw[24],"channels":{0:"gray",2:"RGB",3:"palette",4:"gray+alpha",6:"RGBA"}.get(raw[25],"unknown")}
        if raw[:4]==b"DDS " and len(raw)>=128:
            h,w=struct.unpack_from("<II",raw,12);four=raw[84:88];name=dds._LEGACY.get(four)
            if four==b"DX10" and len(raw)==148:
                code=struct.unpack_from("<I",raw,128)[0];name=next((k for k,v in dds.FORMATS.items() if code in v[:2]),None)
            return {"format":"DDS "+name.upper() if name else "DDS","width":w,"height":h,"mipmaps":max(1,struct.unpack_from("<I",raw,28)[0])}
        if raw[:2]==b"\xff\xd8":return _jpeg(path)
        if raw[:6] in (b"GIF87a",b"GIF89a"):w,h=struct.unpack_from("<HH",raw,6);return {"format":"GIF","width":w,"height":h}
        if raw[:2]==b"BM" and struct.unpack_from("<I",raw,14)[0]>=40:w,h=struct.unpack_from("<ii",raw,18);return {"format":"BMP","width":w,"height":abs(h),"bits_per_pixel":struct.unpack_from("<H",raw,28)[0]}
        if raw[:4]==b"RIFF" and raw[8:12]==b"WEBP":
            if raw[12:16]==b"VP8X":w,h=(1+int.from_bytes(raw[i:i+3],"little") for i in (24,27))
            elif raw[12:16]==b"VP8L":n=struct.unpack_from("<I",raw,21)[0];w,h=(n&0x3fff)+1,(n>>14&0x3fff)+1
            elif raw[12:16]==b"VP8 " and raw[23:26]==b"\x9d\x01\x2a":w,h=(x&0x3fff for x in struct.unpack_from("<HH",raw,26))
            else:return None
            return {"format":"WebP","width":w,"height":h}
        if Path(path).suffix.lower()==".tga" and len(raw)>=18 and raw[1] in (0,1) and raw[2] in (1,2,3,9,10,11) and raw[16] in (8,15,16,24,32):  # TGA has no mark of its own
            w,h=struct.unpack_from("<HH",raw,12);return {"format":"TGA","width":w,"height":h,"bits_per_pixel":raw[16]} if w and h else None
    except (OSError,struct.error,IndexError):pass
    return None

def _jpeg(path):
    with Path(path).open("rb") as f:
        f.seek(2)
        for _ in range(500):  # segments before the picture itself
            b=f.read(1)
            while b==b"\xff":b=f.read(1)
            if not b or b in (b"\xd9",b"\xda"):return None
            if b[0]==1 or 0xd0<=b[0]<=0xd7:continue
            n=struct.unpack(">H",f.read(2))[0]
            if 0xc0<=b[0]<=0xcf and b[0] not in (0xc4,0xc8,0xcc):bits,h,w,c=struct.unpack(">BHHB",f.read(6));return {"format":"JPEG","width":w,"height":h,"bits_per_pixel":bits*c}
            f.seek(n-2 if n>=2 else 0,1)
            if f.read(1)!=b"\xff":return None
    return None

GONE="removed.json"  # beside job.json: single files of the result that the person removed. The record itself never changes.
def gone(root,job):
    p=_inside(root,f"runs/jobs/{job}/{GONE}")[1]
    if not p.is_file() or is_link(p):return frozenset()
    try:v=load_object(p,16*MIB).get("paths")
    except (ValueError,OSError,AttributeError):return frozenset()
    return frozenset(x for x in v if isinstance(x,str)) if isinstance(v,list) else frozenset()
def role(row):
    """What a recorded file is for: program, image, other, or internal when the Studio made it for its own work. Only its origin and place say internal, so a file that a person brought is never taken for one."""
    if row["path"].startswith("inputs/texture-plans/") and str(row.get("origin")).startswith("Plan of the texture folder "):return "internal"
    k=survey.kind(row["path"]);return "program" if k in ("program","archive") else "image" if k=="image" else "other"
# What a file of a result is, from the kind of the job and its name: ready (the thing that was made), report (what an analysis found)
# or record (what the engine wrote about its own work). It only sorts a list; every file stays visible.
_REPORT={"functions.jsonl":"functions","types.jsonl":"types","signatures.jsonl":"signatures","report.json":"report","study.json":"study","graphics.json":"report"}
_RECORD={"job.json":"job","ghidra-run.json":"run","outline-run.json":"run","code-run.json":"run","map-run.json":"run","build.json":"build","build-report.json":"build","receipt.json":"receipt","summary.json":"summary","results.jsonl":"rows","batch.json":"batch","checkpoint.json":"batch"}
ANALYSES=("inspect","outline","map","source","decompile","package-study")
def what(type,path):
    """(use, name of the content or None) of one file that a job of this type made."""
    name=path.rsplit("/",1)[-1].lower()
    if type in ANALYSES and name in _REPORT:return "report",_REPORT[name]
    if type=="outline" and name=="outline-run.json":return "report","facts"  # what was found in a program without classes is only here
    if type=="package-graphics" and name=="graphics.json":return "report","report"
    if type=="package-study" and "/" in path:return "ready",None  # a copy of a file of the package
    if name.endswith(".receipt.json"):return "record","receipt"
    if name in _RECORD:return "record",_RECORD[name]
    if type in ANALYSES:return "report",None
    return ("record",None) if name.endswith((".json",".jsonl",".log")) else ("ready",None)
def why_empty(type,f):
    """Why a file of a result has no bytes, if the run beside it says so: no_classes or no_functions. None when that is not known."""
    if f["size"] or not f["here"] or f["path"].rsplit("/",1)[-1]!="functions.jsonl":return None
    run={"outline":"outline-run.json","decompile":"ghidra-run.json"}.get(type)
    try:d=load_object(Path(f["place"]).with_name(run),64*MIB) if run else {}
    except (ValueError,OSError):return None
    if type=="outline" and d.get("classes")==0 and not d.get("unread") and not d.get("left_out"):return "no_classes"
    return "no_functions" if type=="decompile" and d.get("status")=="ok" and d.get("functions_exported")==0 else None
@functools.lru_cache(4096)
def _origin(path,stamp):
    d=load_object(Path(path),64*MIB)["spec"];v=d["inputs"];return d["type"],{x["id"]:x["path"].rsplit("/",1)[-1] for x in v}
def origin(root,path):
    """Where a recorded file came from when a job of this project made it: the job, its type, the file it read and what the content is. None for the others."""
    m=re.fullmatch(r"runs/jobs/(J-[0-9a-f]{24})/(?:out/(.+)|job\.json)",path)
    if not m:return None
    try:
        p=_inside(root,f"runs/jobs/{m[1]}/job.json")[1]
        if is_link(p) or not p.is_file():return None
        type,names=_origin(str(p),p.stat().st_mtime_ns)
    except (ValueError,OSError,KeyError,TypeError,AttributeError):return None
    of=names.get((m[2] or "").split("/",1)[0]) or (next(iter(names.values())) if len(names)==1 else None);use,name=what(type,m[2] or "job.json")
    return {"job":m[1],"type":type,"of":of,"inputs":len(names),"use":use,"what":name}
def outputs(root,job):
    """Files of a finished result, as recorded, with where they are now. What the person removed is not among them."""
    root=_root(root);jobs.folder(root,job);p=_inside(root,f"runs/jobs/{job}/job.json")[1]
    if not p.is_file():return []
    out=[];away=gone(root,job)
    for f in check_record(load_object(p,64*MIB),job):
        if f["path"] in away:continue
        at=_inside(root,f"runs/jobs/{job}/out/{f['path']}")[1];out.append({**f,"place":str(at),"here":at.is_file()})
    return out

def used(root,job):
    """How a texture result was really made, from its receipts: method, device and program, not what was asked for."""
    root=_root(root);p=_inside(root,f"runs/jobs/{job}/job.json")[1]
    if not p.is_file():return None
    d=load_object(p,64*MIB);files=check_record(d,job);out={"seconds":d["seconds"],"location":d["location"],"attempt":d["attempt"],"runs":[],"sizes":[]}
    for f in files:
        if d["spec"]["type"]!="texture-upscale" or not re.fullmatch(r"A-[0-9a-f]{16}/receipt\.json",f["path"]):continue
        at=_inside(root,f"runs/jobs/{job}/out/{f['path']}")[1]
        if not at.is_file() or at.stat().st_size>MIB:continue
        try:r=load_object(at,MIB);t=r["runtime"];device=t.get("device") or ("cpu" if r["backend"]=="lanczos" else None);row={"method":r["backend"],"device":None if device is None else "gpu" if device=="cuda" else "cpu","name":t.get("gpu"),"model":t.get("model") if r["backend"]!="lanczos" else None,"precision":t.get("precision")}
        except (ValueError,KeyError,TypeError,AttributeError):continue
        if row not in out["runs"]:out["runs"].append(row)
        try:size={"from":[r["input"]["width"],r["input"]["height"]],"to":[r["output"]["width"],r["output"]["height"]]}
        except (KeyError,TypeError):continue  # a receipt without sizes still tells the method and the device
        if size not in out["sizes"] and len(out["sizes"])<50:out["sizes"].append(size)
    return out

@functools.lru_cache(maxsize=2000)
def _receipt(path,stamp):
    try:
        r=load_object(Path(path),MIB);t=r["runtime"];d=t.get("device") or ("cpu" if r["backend"]=="lanczos" else None)
        return {"method":r["backend"],"model":(t.get("model") if r["backend"]!="lanczos" else None),"device":None if d is None else "gpu" if d=="cuda" else "cpu","card":t.get("gpu"),"from":[r["input"]["width"],r["input"]["height"]]}
    except (ValueError,OSError,KeyError,TypeError,AttributeError):return {}
def versions(root,*,limit=300):
    """Every texture that single texture jobs made, newest first, with what it was made from and how. Folders of textures have their own list."""
    root=_root(root);names={x["id"]:x["path"] for x in _load(root)["items"]};out=[];total=0
    if not _inside(root,"private/queue.db")[1].is_file():return {"total":0,"versions":[]}
    for q in jobs.Queue(root).list("done"):
        if q["type"]!="texture-upscale":continue
        job=q["job_id"];p=_whole(root,job)
        try:d=load_object(p,64*MIB) if p.is_file() else None;files=outputs(root,job) if d else []
        except (ValueError,OSError,KeyError,TypeError):continue
        k=d["spec"]["params"] if d else {};source={x["id"]:x["path"] for x in d["spec"]["inputs"]} if d else {}
        for f in files:
            m=re.fullmatch(r"(A-[0-9a-f]{16})/image\.(png|dds)",f["path"])
            if not m:continue
            total+=1
            if len(out)>=limit:continue
            r=_inside(root,f"runs/jobs/{job}/out/{m[1]}/receipt.json")[1];made=_receipt(str(r),r.stat().st_mtime_ns) if r.is_file() else {}
            out.append({"job":job,"output":f["path"],"file":m[1],"original":names.get(m[1],source.get(m[1],m[1])),"original_here":m[1] in names,"name":shown_name(d["spec"],job,f["path"]),"size":f["size"],"here":f["here"],"place":f["place"],"picture":picture_facts(f["place"]) if f["here"] else None,
                "at":int(p.stat().st_mtime),"seconds":d["seconds"],"together":sum(x["path"].startswith("A-") and not x["path"].endswith(".json") for x in files),"params":{x:k.get(x) for x in ("class","scale","backend","format","edges","device")},**{"method":k.get("backend"),"model":None,"device":None,"card":None,"from":None,**made}})
    return {"total":total,"versions":out}

# ---- open

def place(root,*,file=None,job=None,output=None):
    """The full path of the project, of a recorded file, of the results of a job, or of one of them."""
    root=_root(root)
    if file is not None and job is not None or output is not None and job is None:raise ValueError("Name a file, or a job with one of its outputs")
    if file is not None:
        row=next((r for r in _load(root)["items"] if r["id"]==file),None)
        if row is None:raise ValueError("Unknown file")
        p=_inside(root,row["path"])[1]
    elif output is not None:
        p=next((Path(f["place"]) for f in outputs(root,job) if f["path"]==output),None)
        if p is None:raise ValueError("Unknown output of this job")
    elif job is not None:jobs.folder(root,job);p=_inside(root,f"runs/jobs/{job}/out")[1]
    else:return root
    if not p.exists():raise ValueError("This file is not on this computer now")
    return p

def show(path,reveal=False,page=False):
    """Open a folder in the file manager, or a picture or text with its usual program. No shell, and nothing that could be a program. page: a page that this engine just wrote."""
    path=Path(path);folder=path if path.is_dir() else path.parent
    if not path.is_dir() and not reveal and path.suffix.lower() not in OPENABLE and not (page and path.suffix==".html"):raise ValueError("Files of this type are not opened from here. Look at it in its folder")
    if os.name=="nt":
        if path.is_dir() or not reveal:
            try:os.startfile(str(path));return
            except OSError as e:
                if getattr(e,"winerror",0)==1155:raise ValueError("No program on this computer opens this type of file") from None
                raise
        # explorer reads its own command line; a path on Windows cannot hold a quote.
        explorer=os.path.join(os.environ.get("SystemRoot") or "C:\\Windows","explorer.exe")
        subprocess.Popen(f'"{explorer}" /select,"{path}"',stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);return
    tool=shutil.which("xdg-open") or shutil.which("open")
    if tool is None:raise ValueError("No program on this computer opens this type of file")
    subprocess.Popen([tool,str(folder if reveal else path)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)

# ---- copy out

def _name(root,job,output):return shown_name(load_object(_inside(root,f"runs/jobs/{job}/job.json")[1],64*MIB)["spec"],job,output)
def shown_name(d,job,output):
    """A name that a person knows: the texture it was made from. All results are called image.png in their own folders."""
    tail=output.rsplit("/",1)[-1];m=re.fullmatch(r"(A-[0-9a-f]{16})/image(\.\w+)",output)
    source=m and next((x["path"] for x in d["inputs"] if x["id"]==m[1]),None)
    if source:return f"{Path(source).stem}_{d['params'].get('scale',1)}x{m[2]}" if d["params"].get("scale",1)!=1 else Path(source).stem+m[2]
    return f"{job[2:8]}-{output.replace('/','-')}" if "/" in output else f"{job[2:8]}-{tail}"

def export(root,job,output,folder,*,authorized):
    """Copy one result file into a folder of the person. Nothing there is replaced; the result stays in the project."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);f=next((f for f in outputs(root,job) if f["path"]==output),None);folder=Path(folder)
    if f is None:raise ValueError("Unknown output of this job")
    if not folder.is_absolute() or not folder.is_dir():raise ValueError("Choose a folder that exists")
    if folder.resolve().is_relative_to(root.resolve()):raise ValueError("Choose a folder outside of the project")
    source=Path(f["place"]);want={"size":f["size"],"sha256":f["sha256"]}
    if not f["here"] or stream_hash(source)!=want:raise ValueError("This result file is not here or was changed")
    if shutil.disk_usage(folder).free<f["size"]+64*MIB:raise ValueError("Not enough free disk space for the copy")
    name=Path(_name(root,job,output));tmp=folder/f".{uuid.uuid4().hex}.part"
    try:
        shutil.copyfile(source,tmp)
        if stream_hash(tmp)!=want:raise ValueError("The copy differs from the result")
        for n in range(1,1000):
            to=folder/(name if n==1 else f"{name.stem} ({n}){name.suffix}")
            if os.path.lexists(to):
                if to.is_file() and to.stat().st_size==f["size"] and stream_hash(to)==want:return {"status":"unchanged","path":str(to),"size":f["size"]}
                continue
            os.rename(tmp,to);return {"status":"copied","path":str(to),"size":f["size"]}
        raise ValueError("Too many files with this name in the folder")
    finally:tmp.unlink(missing_ok=True)

# ---- remove

def _ledger(root):return {a["path"] for t in projects.status(root)["tasks"] for a in t["artifacts"]}

def _why_file(root,r,busy,pinned,named):
    """Why an imported file stays, or None."""
    p=_inside(root,r["path"])[1]
    if not r["path"].startswith("inputs/"):return "not_imported"
    if r["path"] in busy:return "in_use"
    if r["id"] in pinned:return "pinned"
    if r["keep_until"] and r["keep_until"]>=date.today().isoformat():return "date"
    if r["path"] in named:return "task"
    if not p.is_file():return "stored" if r["stored"] else None
    if r["kind"]=="derived" or not r["origin"].startswith(COPIED):return "only_copy"
    return "changed" if p.stat().st_size!=r["size"] else None

def _why_result(root,job,items,busy,pinned,named):
    base=f"runs/jobs/{job}/";folder=_inside(root,base[:-1])[1];rows=[r for r in items if r["path"].startswith(base)]
    if not (folder/"job.json").is_file():return "missing"
    if any(x.startswith(base) for x in busy):return "in_use"
    if job in pinned or any(r["id"] in pinned for r in rows):return "pinned"
    if any(r["keep_until"] and r["keep_until"]>=date.today().isoformat() for r in rows):return "date"
    if any(x.startswith(base) for x in named):return "task"
    try:
        known={"job.json",GONE,*("out/"+f["path"] for f in check_record(load_object(folder/"job.json",64*MIB),job))};sizes={"out/"+f["path"]:f["size"] for f in outputs(root,job)}
        there={p.relative_to(folder).as_posix():p.stat().st_size for p in _measure(folder)[0]}
    except (ValueError,OSError,KeyError,TypeError):return "damaged"
    # A file that a person put there or changed is not a result, and could be the only one.
    return "changed" if set(there)-known or any(sizes.get(k,v)!=v for k,v in there.items()) else None

def _whole(root,job):return _inside(root,f"runs/jobs/{job}/job.json")[1]
def _single(root,job,names):
    """Every file that belongs to these textures of a result, and whether the result would have no texture left."""
    d=load_object(_whole(root,job),64*MIB);kind=d["spec"]["type"];have=[f for f in outputs(root,job)];paths={f["path"] for f in have}
    if kind not in ("texture-upscale","texture-set"):raise ValueError("Only the textures of a result can be removed one by one")
    if kind=="texture-set":
        from .texture_runs import results as rows
        groups=[{"files/"+t for t in r["to"]} for r in rows(root,job) if not r.get("problem")]
    else:
        by={}
        for x in paths:
            if re.match(r"A-[0-9a-f]{16}/.",x):by.setdefault(x.split("/")[0],set()).add(x)
        groups=list(by.values())
    if any(not any(n in g for g in groups) for n in names):raise ValueError("Unknown output of this job")
    take=[g for g in groups if g&set(names)];return [f for f in have if any(f["path"] in g for g in take)],len(take)==len(groups)

def _look(root,files,results,pictures=()):
    results=list(results);some={}
    for x in pictures:
        if not isinstance(x,dict) or set(x)!={"job","output"} or not isinstance(x["output"],str):raise ValueError("Name a job and one of its outputs")
        jobs.folder(root,x["job"]);some.setdefault(x["job"],[]).append(x["output"])
    d=_load(root);rows={r["id"]:r for r in d["items"]};busy=cache._in_use(root);pinned=cache.pins(root);named=_ledger(root);out=[];kept=[]
    for i in dict.fromkeys(files):
        if i not in rows:raise ValueError("Unknown file")
        r=rows[i];why=_why_file(root,r,busy,pinned,named);p=_inside(root,r["path"])[1]
        if why:kept.append({"id":i,"path":r["path"],"reason":why})
        else:out.append({"id":i,"path":r["path"],"size":r["size"] if p.is_file() else 0,"files":int(p.is_file()),"stored":bool(r["stored"])})
    for j in dict.fromkeys(results):
        jobs.folder(root,j);why=_why_result(root,j,d["items"],busy,pinned,named);base=f"runs/jobs/{j}"
        if why:kept.append({"id":j,"path":base,"reason":why});continue
        ps,total=_measure(_inside(root,base)[1]);out.append({"id":j,"path":base,"size":total,"files":len(ps),"stored":any(r["stored"] for r in d["items"] if r["path"].startswith(base+"/"))})
    for j,names in some.items():
        if j in results:continue
        why=_why_result(root,j,d["items"],busy,pinned,named);base=f"runs/jobs/{j}"
        if why:kept.append({"id":j,"path":base,"reason":why});continue
        fs,every=_single(root,j,names);row={"id":j,"path":base,"size":sum(f["size"] for f in fs if f["here"]),"files":sum(f["here"] for f in fs),"stored":any(r["stored"] for r in d["items"] if r["path"] in {f"{base}/out/{f['path']}" for f in fs})}
        if every:ps,total=_measure(_inside(root,base)[1]);row.update(size=total,files=len(ps),whole=True)  # no texture would be left, so the whole result goes
        else:row["outputs"]=sorted(f["path"] for f in fs)
        row["names"]=sorted(set(names));out.append(row)
    return d,out,kept,policy.ticket("remove",d["project_id"],[[x["id"],x["path"],x["size"],x["files"],*([x["outputs"]] if "outputs" in x else [])] for x in out])

def plan(root,files=(),results=(),pictures=()):
    """What a removal would take away, and what stays and why. Nothing is removed."""
    root=_root(root)
    if not files and not results and not pictures:raise ValueError("Choose files or results")
    with _lock(root):_,out,kept,code=_look(root,files,results,pictures)
    return {"remove":out,"kept":kept,"bytes":sum(x["size"] for x in out),"approve":code if out else None}

def _elsewhere(root,gone):
    """The register names a content once. If another result has the same content, the entry goes there instead of away."""
    want={r["sha256"]:r for r in gone};found={};base=_inside(root,"runs/jobs")[1]
    if not want or not base.is_dir():return found
    for p in sorted(base.iterdir()):
        if len(found)==len(want):break
        if not re.fullmatch(r"J-[0-9a-f]{24}",p.name):continue
        try:rows=outputs(root,p.name)
        except (ValueError,OSError,KeyError,TypeError):continue
        for f in rows:
            if f["here"] and f["sha256"] in want and f["size"]==want[f["sha256"]]["size"]:found.setdefault(f["sha256"],(f"runs/jobs/{p.name}/out/{f['path']}",f"Result of {p.name}"))
    return found

def _clear(places,top):
    """Unlink files and the folders that this left empty. One that is open in another program goes with the next removal."""
    for p in places:
        try:p.unlink(missing_ok=True)
        except OSError:continue
        at=p.parent
        while at!=top and at.is_relative_to(top):
            try:at.rmdir()
            except OSError:break
            at=at.parent
def _sweep(root):
    """Finish removals that were stopped after the result was moved aside, or after its files were noted."""
    base=_inside(root,"runs/jobs")[1]
    for p in base.glob(".removed-*") if base.is_dir() else ():
        if re.fullmatch(r"\.removed-[0-9a-f]{32}",p.name) and not is_link(p):shutil.rmtree(p,ignore_errors=True)
    for p in base.glob("J-*/"+GONE) if base.is_dir() else ():
        if re.fullmatch(r"J-[0-9a-f]{24}",p.parent.name) and not is_link(p.parent):_clear([x for o in gone(root,p.parent.name) if (x:=_inside(root,f"runs/jobs/{p.parent.name}/out/{o}")[1]).is_file()],p.parent/"out")

def remove(root,files=(),results=(),*,pictures=(),approve,authorized):
    """Remove exactly the list of the plan. Each entry is checked again; what no longer fits stays."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);removed=[];q=jobs.Queue(root)
    with _lock(root):
        d,out,kept,code=_look(root,files,results,pictures)
        if not out or approve!=code:raise ValueError("The list changed since it was shown. Look at the new one")
        rows={r["id"]:r for r in d["items"]};lost=[];kept=list(kept);aside=[]
        try:
            for x in out:
                p=_inside(root,x["path"])[1]
                try:
                    if x["id"][0]=="A":
                        r=rows[x["id"]]
                        if p.is_file():
                            if stream_hash(p)!={"size":r["size"],"sha256":r["sha256"]}:kept.append({"id":x["id"],"path":x["path"],"reason":"changed"});continue
                            if not q.unless_used(r["path"],p.unlink):kept.append({"id":x["id"],"path":x["path"],"reason":"in_use"});continue
                        mine=[r]
                    elif "outputs" in x:
                        away=gone(root,x["id"])|set(x["outputs"]);places=[_inside(root,f"{x['path']}/out/{o}")[1] for o in x["outputs"]]
                        # First the note, then the files: if this stops in between, the rest is only space and goes with the next removal.
                        if not q.drop_result(x["id"],x["path"]+"/",lambda:_write(root,p/GONE,{"schema_version":1,"paths":sorted(away)}),whole=False):kept.append({"id":x["id"],"path":x["path"],"reason":"in_use"});continue
                        _clear(places,p/"out");mine=[r for r in d["items"] if r["path"] in {f"{x['path']}/out/{o}" for o in x["outputs"]}]
                    else:
                        to=p.with_name(".removed-"+uuid.uuid4().hex)
                        if not q.drop_result(x["id"],x["path"]+"/",lambda:os.rename(p,to)):kept.append({"id":x["id"],"path":x["path"],"reason":"in_use"});continue
                        aside.append(to);mine=[r for r in d["items"] if r["path"].startswith(x["path"]+"/")]
                except PermissionError:kept.append({"id":x["id"],"path":x["path"],"reason":"open"});continue
                removed.append(x);lost+=mine
        finally:
            if lost:
                # A copy in a store is still known by its entry, so that it can be fetched. Everything else is forgotten.
                there=_elsewhere(root,[r for r in lost if not r["stored"]]);drop=set()
                for r in lost:
                    if r["stored"]:r["path"]=cache.cached(r) if r["path"].startswith("runs/jobs/") else r["path"]
                    elif r["sha256"] in there:r["path"],r["origin"]=there[r["sha256"]];r["kind"]="derived"
                    else:drop.add(r["id"])
                d["items"]=[r for r in d["items"] if r["id"] not in drop];_write(root,root/REGISTER,d)
        for p in aside:shutil.rmtree(p,ignore_errors=True)
        _sweep(root);left=sum(p.exists() for p in aside)
    return {"status":"incomplete" if kept or left else "ok","removed":removed,"kept":kept,"bytes":sum(x["size"] for x in removed),"left":left}
