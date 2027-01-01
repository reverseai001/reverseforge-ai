"""Results of a project as a list, and packages made of them: pack, look, check, copy out and remove.

The packing itself is releases.package and largefiles.package_parts, the same as the commands mod-package and
mod-package-parts. A package is one folder in runs/releases of the project. Nothing is sent anywhere.
"""
import hashlib
import json
import os
import re
import shutil
import time
import unicodedata
import uuid
import zipfile
from pathlib import Path
from . import filecare,jobs,largefiles,policy,projects,releases
from .artifacts import _inside,_load
from .evidence import is_link,load_object,patient
from .largefiles import MIB,stream_hash
from .projects import _lock,_root
from .stores import _make,_write

FOLDER="runs/releases"
MOST=2048*MIB  # packed while the person waits; more goes through the command mod-package-parts
MANIFEST="release-manifest.json"
STATE="private/packages.json"  # what was checked, declared and copied out, with its time. It stays when the window closes
NAME=re.compile(r"[a-z0-9][a-z0-9-]{0,63}-[0-9]+\.[0-9]+\.[0-9]+(?:-[A-Za-z0-9.-]{1,40})?")

_IMAGE=re.compile(r"A-[0-9a-f]{16}/image\.\w+")
# ---- results

def _made(root):
    """(every file that finished jobs made, jobs whose record cannot be read). Receipts are part of a result, but not listed one by one."""
    rows=[r for r in jobs.Queue(root).list("done")];out=[];bad=[]
    for r in rows:
        try:p=_inside(root,f"runs/jobs/{r['job_id']}/job.json")[1];d=load_object(p,64*MIB) if p.is_file() else None;made=filecare.outputs(root,r["job_id"]) if d else []
        except (ValueError,OSError,KeyError,TypeError):bad.append(r["job_id"]);continue
        for f in made:
            if d["spec"]["type"]=="texture-upscale" and f["path"].endswith("/receipt.json"):continue
            out.append((r["job_id"],d,f,p))
    return out,bad
def _shown(j,d,f):return filecare.shown_name(d["spec"],j,f["path"])
def _row(j,d,f,p):
    s=d["spec"];facts=filecare.picture_facts(f["place"]) if f["here"] else None;use,what=filecare.what(s["type"],f["path"])
    return {"job":j,"type":s["type"],"path":f["path"],"name":_shown(j,d,f),"title":_shown(j,d,f) if _IMAGE.fullmatch(f["path"]) else re.sub(r"^(A-[0-9a-f]{16}|files|batch)/","",f["path"]),"size":f["size"],"empty":None if f["size"] else filecare.why_empty(s["type"],f) or "unknown","place":f["place"],"here":f["here"],"picture":facts,"made":int(p.stat().st_mtime),"method":s["params"].get("backend"),"model":s["params"].get("model") if s["params"].get("backend")!="lanczos" else None,"use":use,"what":what}
def results(root,*,text=None,limit=100,offset=0):
    """Files that finished jobs made, the newest job first."""
    out,bad=_made(root:=_root(root))
    if text:out=[x for x in out if text.lower() in _shown(*x[:3]).lower()]
    return {"files":[_row(*x) for x in out[offset:offset+limit]],"total":len(out),"bytes":sum(x[2]["size"] for x in out),"damaged":bad}

SORTS={"new":lambda g:-g["made"],"old":lambda g:g["made"],"name":lambda g:(g["name"] or "~").casefold(),"size":lambda g:-g["bytes"]}
_USE={"ready":0,"report":1,"record":2}
def _parent(d,f):
    """The file that this one was made from: the folder of the result names it, or there was only one."""
    v=d["spec"]["inputs"];first=f["path"].split("/",1)[0];return next((x for x in v if x["id"]==first),None) or (v[0] if len(v)==1 else None)
def groups(root,*,by="job",text=None,type=None,use=None,sort="new",limit=30,offset=0,group=None,few=6):
    """The same files, one group for each job or for each file they were made from. The words of text can be in the name of a file, of its source or in the number of the job.
    A group brings its most useful files first, a file without any byte last, and at most `few`; group=key gives all files of one."""
    if by not in ("job","source") or sort not in SORTS:raise ValueError("Unknown order of the results")
    out,bad=_made(root:=_root(root));kinds={};uses={};got={};fold=lambda s:unicodedata.normalize("NFKD",s).encode("ascii","ignore").decode().casefold() or s.casefold();words=fold(text or "").split();base=lambda x:x["path"].rsplit("/",1)[-1]
    for x in out:
        j,d,f,p=x;t=d["spec"]["type"];u=filecare.what(t,f["path"])[0];src=_parent(d,f);names=[_shown(j,d,f),j,base(f)]+([base(src)] if src else [base(i) for i in d["spec"]["inputs"][:200]])
        if words and not all(any(w in n for n in map(fold,names)) for w in words):continue
        kinds[t]=kinds.get(t,0)+1;uses[u]=uses.get(u,0)+1
        if type and t!=type or use and u!=use:continue
        k=j if by=="job" else src["id"] if src else j
        if group and k!=group:continue
        g=got.setdefault(k,{"key":k,"rows":[],"jobs":{},"bytes":0,"made":0,"name":None,"uses":{}});g["rows"].append(((not f["size"],_USE[u]),x));g["jobs"][j]=d;g["bytes"]+=f["size"];g["made"]=max(g["made"],int(p.stat().st_mtime));g["uses"][u]=g["uses"].get(u,0)+1
        if g["name"] is None:g["name"]=base(src) if src and by=="source" else base(d["spec"]["inputs"][0]) if d["spec"]["inputs"] else None
    v=sorted(got.values(),key=SORTS[sort]);page=[]
    for g in v[offset:offset+limit]:
        rows=[x for _,x in sorted(g["rows"],key=lambda r:r[0])];d=next(iter(g["jobs"].values()));s=d["spec"];one=len(g["jobs"])==1
        page.append({"key":g["key"],"name":g["name"],"sources":len(s["inputs"]) if one else 1,"jobs":list(g["jobs"])[:100],"type":s["type"] if one else None,"params":{k:s["params"][k] for k in ("backend","model","scale","format","name") if k in s["params"]} if one else None,"location":d.get("location") if one else None,"seconds":d.get("seconds") if one else None,
            "count":len(rows),"bytes":g["bytes"],"made":g["made"],"uses":g["uses"],"files":[_row(*x) for x in rows[:1000 if group else few]]})
    return {"groups":page,"total":len(v),"files":sum(len(g["rows"]) for g in v),"bytes":sum(g["bytes"] for g in v),"all":len(out),"types":kinds,"uses":uses,"damaged":bad}

# ---- packages

def _folder(root,name):
    if not isinstance(name,str) or not NAME.fullmatch(name):raise ValueError("Unknown package")
    p=_inside(root,f"{FOLDER}/{name}")[1]
    if is_link(p) or not p.is_dir():raise ValueError("Unknown package")
    return p
def _receipt(folder):
    """What the package says about itself: (parts?, receipt)."""
    for parts,name in ((False,"release-receipt.json"),(True,"parts-receipt.json")):
        p=folder/name
        if p.is_file() and not is_link(p):return parts,load_object(p,16*MIB)
    raise ValueError("The package has no receipt")
def _archives(parts,r):return [x["archive"] for x in r["parts"]] if parts else [r["archive"]]

def _state(root):
    p=_inside(root,STATE)[1]
    try:d=load_object(p,16*MIB) if p.is_file() and not is_link(p) else {}
    except (ValueError,OSError):d={}
    return d if isinstance(d,dict) and isinstance(d.get("packages"),dict) else {"schema_version":1,"packages":{},"folder":None}
def _note(root,name,change):
    """Keep one fact about a package. A damaged or missing file never stops the work itself."""
    with _lock(root):
        d=_state(root);change(d["packages"].setdefault(name,{"checked":None,"exports":[],"declared":[]}),d);p=_inside(root,STATE)[1];_make(root,p.parent);_write(root,p,d)

def stage(p):
    """How far a package is, apart from whether its bytes are whole: damaged, draft, reviewed (a person read it, something else is missing) or ready.

    Ready takes all of it: reviewed, every test passed, the rights declared. A package that was not checked yet can be ready; one that failed the check cannot."""
    if p.get("damaged") or (p.get("checked") or {}).get("status")=="damaged" or any(a["size"] is None for a in p.get("archives",[])):return "damaged"
    if p["status"]=="candidate_for_review" and p["reviewed"] and p["test"]=="passed" and p["rights"]:return "ready"
    return "reviewed" if p["reviewed"] else "draft"
def listing(root):
    root=_root(root);base=_inside(root,FOLDER)[1];out=[];known=_state(root)["packages"]
    for p in sorted(base.iterdir(),key=lambda p:p.stat().st_mtime,reverse=True) if base.is_dir() else []:
        if not NAME.fullmatch(p.name) or is_link(p) or not p.is_dir():continue
        row={"name":p.name,"place":str(p),"made":int(p.stat().st_mtime)}
        try:
            parts,r=_receipt(p);archives=_archives(parts,r);m=load_object(p/MANIFEST,16*MIB) if (p/MANIFEST).is_file() else {}
            row.update(title=m.get("title") or p.name,version=m.get("version"),game=m.get("game"),status=r["status"],archives=[{"name":a,"size":(p/a).stat().st_size if (p/a).is_file() else None} for a in archives],files=sum(len(x["files"]) for x in r["parts"]) if parts else len(r["files"]))
            tests=[t["status"] for t in m.get("tests",[])];row.update(use=m.get("use","game"),reviewed=bool(m.get("human_review")),test="failed" if "failed" in tests else "passed" if tests and all(t=="passed" for t in tests) else "not_tested",evidence=next((t["evidence"] for t in m.get("tests",[]) if t.get("evidence")),""),rights=bool(m.get("files")) and all(f["rights"]!=releases.OPEN for f in m["files"]),right=next((f["rights"] for f in m.get("files",[])),None),said=m.get("distribution_rights"))
            k=known.get(p.name) or {};row.update(checked=k.get("checked"),exported=(k.get("exports") or [None])[-1],exports=len(k.get("exports") or []))
        except (ValueError,OSError,KeyError,TypeError):row["damaged"]=True
        row["stage"]=stage(row);out.append(row)
    return {"packages":out[:200],"total":len(out)}

def _source(root,x):
    """The file behind one chosen entry, as recorded."""
    if set(x)-{"job","output","file","destination","rights","provenance"}:raise ValueError("Invalid package entry")
    if x.get("job"):
        f=next((f for f in filecare.outputs(root,x["job"]) if f["path"]==x.get("output")),None)
        if f is None:raise ValueError("Unknown output of this job")
        return Path(f["place"]),{"size":f["size"],"sha256":f["sha256"]}
    r=next((r for r in _load(root)["items"] if r["id"]==x.get("file")),None)
    if r is None:raise ValueError("Unknown file")
    return _inside(root,r["path"])[1],{"size":r["size"],"sha256":r["sha256"]}

def _ai(root,job):
    s=load_object(_inside(root,f"runs/jobs/{job}/job.json")[1],64*MIB)["spec"];return s["params"].get("backend") in ("realesrgan","model")
def pack(root,manifest,entries,*,authorized):
    """Make a package of recorded files. manifest is the one of releases.template, without its files."""
    if not authorized:raise ValueError("Explicit redistribution authorization required")
    root=_root(root)
    if not isinstance(manifest,dict) or not isinstance(entries,list) or not 1<=len(entries)<=2000 or any(not isinstance(x,dict) for x in entries):raise ValueError("Choose 1 to 2000 files")
    found=[_source(root,x) for x in entries];total=sum(w["size"] for _,w in found)
    if total>MOST:raise ValueError("More than 2 GB. Use the command mod-package-parts")
    if any(not p.is_file() for p,_ in found):raise ValueError("A result file is not here now")
    d={**manifest,"files":[{"source":f"{n:04d}","destination":x.get("destination"),"rights":x.get("rights"),"provenance":x.get("provenance")} for n,x in enumerate(entries)]}
    if any(x.get("job") and _ai(root,x["job"]) for x in entries) and not (isinstance(d.get("ai"),dict) and d["ai"].get("tags")):raise ValueError("Some files were made with AI. Please declare the AI in the package")
    large=total>releases.MAX_TOTAL//2 or len(entries)>releases.MAX_FILES or any(w["size"]>releases.MAX_FILE for _,w in found);releases.validate(d,max_files=2000)
    name=f"{d['id']}-{d['version']}"
    if not NAME.fullmatch(name):raise ValueError("Invalid ID/version/schema")
    base=_inside(root,FOLDER)[1];_make(root,base);out=base/name
    if os.path.lexists(out):raise ValueError("A package with this name and version exists already")
    if shutil.disk_usage(root).free<2*total+256*MIB:raise ValueError("Not enough free disk space for the package")
    private=_inside(root,"private")[1];_make(root,private);stage=private/f"pack-{uuid.uuid4().hex}";(stage/"files").mkdir(parents=True);making=stage/"out";made=False
    try:
        for n,(p,want) in enumerate(found):
            to=stage/"files"/f"{n:04d}";shutil.copyfile(p,to)
            if stream_hash(to)!=want:raise ValueError("This result file is not here or was changed")
        (stage/"manifest.json").write_text(json.dumps(d,ensure_ascii=False),encoding="utf-8",newline="\n")
        if large:largefiles.package_parts(stage/"manifest.json",stage/"files",making,authorized=True);largefiles.verify_parts(making)
        else:releases.package(stage/"manifest.json",stage/"files",making,authorized=True);releases.verify(making)
        (making/MANIFEST).write_text(json.dumps({**d,"files":[{k:v for k,v in f.items() if k!="source"} for f in d["files"]]},indent=2,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
        with _lock(root):
            if os.path.lexists(out):raise ValueError("A package with this name and version exists already")
            os.rename(making,out);made=True
        verified(root,name,{"status":"ok","files":len(entries)})
    finally:shutil.rmtree(stage,ignore_errors=True)
    return next(x for x in listing(root)["packages"] if x["name"]==name) if made else None

def verified(root,name,v,at=None):_note(root,name,lambda row,d:row.update(checked={"at":int(time.time()) if at is None else at,"status":v["status"],"files":v["files"]}))
def check(root,name):
    """verify, and remember the answer and its time."""
    v=verify(root,name);at=int(time.time());verified(_root(root),name,v,at);return {**v,"at":at}
def declare(root,name,*,reviewed=None,test=None,evidence=None,right=None,why=None,authorized):
    """What the person says about a finished package: read it, tested it, may pass it on. Only the texts and the receipt are written again; the archives stay byte by byte."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);p=_folder(root,name)
    if verify(root,name)["status"]!="ok":raise ValueError("The package is damaged. Make it again")
    parts,r=_receipt(p);m=load_object(p/MANIFEST,16*MIB)
    if reviewed is not None:m["human_review"]=reviewed
    if test is not None:
        if test not in ("passed","failed","not_tested"):raise ValueError("Invalid test status")
        m["tests"]=[{**m["tests"][0],"status":test,"evidence":(evidence or "").strip() if test!="not_tested" else ""},*m["tests"][1:]]
    if right is not None:
        for f in m["files"]:f["rights"]=right
        m["distribution_rights"]=why
    releases.validate({**m,"files":[{**f,"source":f"{n:04d}"} for n,f in enumerate(m["files"])]},max_files=2000);r["status"]="candidate_for_review" if releases.eligible(m) else "draft"
    texts={**releases.documents(m,_archives(parts,r),parts),"parts-receipt.json" if parts else "release-receipt.json":json.dumps(r,indent=2)+"\n",MANIFEST:json.dumps(m,indent=2,ensure_ascii=False)+"\n"}
    with _lock(root):
        for n,text in texts.items():
            tmp=p/f".{uuid.uuid4().hex}.part"
            try:tmp.write_text(text,encoding="utf-8",newline="\n");patient(os.replace,tmp,p/n)
            except PermissionError:raise ValueError("A file of this package is open in another program") from None
            finally:tmp.unlink(missing_ok=True)
    said={k:v for k,v in (("reviewed",reviewed),("test",test),("right",right)) if v is not None};_note(root,name,lambda row,d:row.update(declared=[*row["declared"],{"at":int(time.time()),**said}][-50:]))
    return next(x for x in listing(root)["packages"] if x["name"]==name)

def verify(root,name):
    """Every byte of the archives against the receipt. Nothing is unpacked."""
    p=_folder(_root(root),name)
    try:
        parts,r=_receipt(p);v=largefiles.verify_parts(p) if parts else releases.verify(p);return {"status":"ok","files":v["files"],"archives":len(_archives(parts,r)),"problem":None}
    except (ValueError,OSError,KeyError,TypeError,NotImplementedError,RuntimeError,EOFError) as e:return {"status":"damaged","files":0,"archives":0,"problem":str(e)[:300] if isinstance(e,ValueError) else type(e).__name__}
    except Exception as e:  # zlib.error and zipfile.BadZipFile have no common parent
        if type(e).__module__ in ("zlib","zipfile"):return {"status":"damaged","files":0,"archives":0,"problem":"The archive cannot be read"}
        raise

def place(root,name=None,file=None):
    root=_root(root)
    if name is None:
        p=_inside(root,FOLDER)[1]
        if not p.is_dir():raise ValueError("This file is not on this computer now")
        return p
    p=_folder(root,name)
    if file is None:return p
    if file not in {x.name for x in _contents(p)[0]}:raise ValueError("Unknown file of this package")
    return p/file

def _contents(folder):
    """(files that a package has, everything else in the folder)"""
    try:parts,r=_receipt(folder);ours={*_archives(parts,r)}
    except (ValueError,OSError,KeyError,TypeError):ours=set()
    ours|={"release-receipt.json","parts-receipt.json",MANIFEST,"INSTALL_AND_RELEASE.md","CHANGELOG.md","NEXUS_DRAFT.md"};a=[];b=[]
    for p in sorted(folder.iterdir()):(a if p.name in ours and p.is_file() and not is_link(p) else b).append(p)
    return a,b

def _free_name(folder,name):
    """(path, number of names that were taken before)"""
    a=Path(name);zipped=a.suffix==".zip"
    for n in range(1,1000):
        to=folder/(name if n==1 else f"{a.stem} ({n}).zip" if zipped else f"{name} ({n})")
        if not os.path.lexists(to):return to,n-1
    raise ValueError("Too many folders with this name")
def _documents():
    """The folder for documents of this person, also when it was moved."""
    if os.name=="nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:p=Path(os.path.expandvars(winreg.QueryValueEx(k,"Personal")[0]))
            if p.is_absolute() and p.is_dir():return p
        except OSError:pass
    return next((p for p in (Path.home()/"Documents",Path.home()) if p.is_dir()),None)
def export_plan(root,name,folder=None):
    """What a copy would take, and where it would go. Nothing is written. Without a folder, the last one or the documents."""
    root=_root(root);p=_folder(root,name);last=_state(root)["folder"];usable=lambda x:x is not None and Path(x).is_absolute() and Path(x).is_dir() and not Path(x).resolve().is_relative_to(root.resolve())
    why="chosen" if folder else "last" if usable(last) else "documents";at=Path(folder) if folder else Path(last) if why=="last" else _documents()
    if not usable(at):
        if folder:raise ValueError("Choose a folder outside of the project" if Path(folder).is_dir() else "Choose a folder that exists")
        at=None
    parts,r=_receipt(p);zips=set(_archives(parts,r));rows=[{"name":x.name,"size":x.stat().st_size} for x in _contents(p)[0]];guide=_guide(p,name).encode();out={"folder":None if at is None else str(at),"why":why,"free":None if at is None else shutil.disk_usage(at).free}
    for what,files,target in (("all",rows,name),("kit",[{"name":GUIDE,"size":len(guide)},*rows],name+"-kit.zip"),("zip",[x for x in rows if x["name"] in zips],next(iter(zips)) if len(zips)==1 else name)):
        to,taken=_free_name(at,target) if at is not None else (None,0);out[what]={"files":files,"size":sum(x["size"] for x in files),"to":to and str(to),"taken":taken}
    return out

GUIDE="LEIA-ME.txt"
def _guide(p,name):
    """What is what in a kit, for who gets it without the Studio."""
    parts,r=_receipt(p);hashes=[(x["archive"],x["archive_sha256"]) for x in r["parts"]] if parts else [(r["archive"],r["archive_sha256"])];have={x.name for x in _contents(p)[0]};m=load_object(p/MANIFEST,16*MIB) if MANIFEST in have else {}
    kind={"report":"Relatórios de uma análise. Não há o que instalar.","texture":"Texturas.","mod":"Um mod."}.get(m.get("content"));says={"INSTALL_AND_RELEASE.md":"o que é, como usar ou instalar, como remover, direitos e testes declarados","CHANGELOG.md":"o que mudou",MANIFEST:"os dados do pacote","release-receipt.json":"o tamanho e o SHA-256 de cada arquivo","parts-receipt.json":"o tamanho e o SHA-256 de cada arquivo e de cada ZIP","NEXUS_DRAFT.md":"rascunho para o Nexus Mods; nada foi enviado"}
    return "\n".join([f"{m.get('title') or name}, versão {m.get('version') or r.get('version')}","",*([kind,""] if kind else []),"Conteúdo:",*[f"- {a}\n  SHA-256 {h}" for a,h in hashes],"","Ao lado do conteúdo:",*[f"- {n}: {t}" for n,t in says.items() if n in have],"","O ZIP do conteúdo é o mesmo que o Studio fez e conferiu, byte por byte.","O recibo mostra se um arquivo mudou. Ele não prova direitos, segurança nem compatibilidade.",""])
def _kit(p,name,to):
    """One ZIP with the ZIP of the content as it is and everything that lies beside it. The same package always gives the same bytes."""
    files=_contents(p)[0]
    with zipfile.ZipFile(to,"x",allowZip64=True) as z:
        for n,x in [(GUIDE,None),*((x.name,x) for x in files)]:
            i=zipfile.ZipInfo(n,date_time=(1980,1,1,0,0,0));i.create_system=3;i.external_attr=0o100644<<16;i.compress_type=zipfile.ZIP_STORED if n.endswith(".zip") else zipfile.ZIP_DEFLATED
            if x is None:z.writestr(i,_guide(p,name));continue
            i.file_size=x.stat().st_size
            with x.open("rb") as f,z.open(i,"w") as g:shutil.copyfileobj(f,g,MIB)
    with zipfile.ZipFile(to) as z:
        for x in files:
            h=hashlib.sha256()
            with z.open(x.name) as f:
                while b:=f.read(MIB):h.update(b)
            if h.hexdigest()!=stream_hash(x)["sha256"]:raise ValueError("The copy differs from the package")
    return len(files)+1
def export(root,name,folder,*,what="all",authorized):
    """Copy a checked package into a folder of the person: all as a folder, the kit as one ZIP, or only the ZIP of the content. Nothing there is replaced."""
    if not authorized:raise ValueError("Explicit authorization required")
    if what not in ("all","kit","zip"):raise ValueError("Copy the whole package, the kit or only the ZIP")
    root=_root(root);p=_folder(root,name);folder=Path(folder)
    if not folder.is_absolute() or not folder.is_dir():raise ValueError("Choose a folder that exists")
    if folder.resolve().is_relative_to(root.resolve()):raise ValueError("Choose a folder outside of the project")
    if (v:=verify(root,name))["status"]!="ok":raise ValueError("The package is damaged and was not copied: "+v["problem"])
    parts,r=_receipt(p);zips=set(_archives(parts,r));files=[x for x in _contents(p)[0] if what=="all" or x.name in zips];size=sum(x.stat().st_size for x in files);single=what=="zip" and len(files)==1
    if shutil.disk_usage(folder).free<size+64*MIB:raise ValueError("Not enough free disk space for the copy")
    tmp=folder/f".{uuid.uuid4().hex}.part";tmp.mkdir();count=len(files)
    try:
        if what=="kit":count=_kit(p,name,tmp/f"{name}-kit.zip");size=(tmp/f"{name}-kit.zip").stat().st_size
        else:
          for x in files:
              shutil.copyfile(x,tmp/x.name)
              if stream_hash(x)!=stream_hash(tmp/x.name):raise ValueError("The copy differs from the package")
        one=f"{name}-kit.zip" if what=="kit" else files[0].name if single else None;to,_=_free_name(folder,one or name);os.rename(tmp/one if one else tmp,to);now=int(time.time())
        def keep(row,d):row.update(exports=[*row["exports"],{"at":now,"path":str(to),"what":what,"size":size}][-50:],checked={"at":now,"status":"ok","files":v["files"]});d["folder"]=str(folder)
        _note(root,name,keep);return {"status":"copied","path":str(to),"size":size,"files":count,"what":what}
    finally:shutil.rmtree(tmp,ignore_errors=True)

def remove_plan(root,name):
    """What the removal of a package takes away. A folder with other files in it stays."""
    root=_root(root);p=_folder(root,name);ours,other=_contents(p);rows=[{"path":x.name,"size":x.stat().st_size} for x in ours]
    named=filecare._ledger(root);why="changed" if other else "task" if any(a.startswith(f"{FOLDER}/{name}/") for a in named) else None
    return {"remove":[] if why else rows,"kept":why,"bytes":0 if why else sum(x["size"] for x in rows),"approve":None if why else policy.ticket("remove-package",projects.status(root)["project_id"],name,[[x["path"],x["size"]] for x in rows])}
def remove(root,name,*,approve,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root)
    with _lock(root):
        plan=remove_plan(root,name)
        if plan["approve"] is None or plan["approve"]!=approve:raise ValueError("The list changed since it was shown. Look at the new one")
        p=_folder(root,name);to=p.with_name(".removed-"+uuid.uuid4().hex)
        try:os.rename(p,to)
        except PermissionError:raise ValueError("A file of this package is open in another program") from None
        shutil.rmtree(to,ignore_errors=True)
        for old in p.parent.glob(".removed-*"):
            if re.fullmatch(r"\.removed-[0-9a-f]{32}",old.name) and not is_link(old):shutil.rmtree(old,ignore_errors=True)
    _note(root,name,lambda row,d:d["packages"].pop(name))
    return {"status":"ok","bytes":plan["bytes"]}
