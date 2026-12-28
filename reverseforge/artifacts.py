"""Private artifact register of a project, transfer plans and resumable copies to a private folder.

Only local folders are supported. There is no network code here, so nothing can be uploaded or charged.
"""
import json
import os
import re
import shutil
import tempfile
import uuid
from datetime import date
from pathlib import Path
from .evidence import digest_bytes,digest_object,load_object
from .largefiles import MIB,stream_hash
from .projects import _lock,_root,status as ledger

REGISTER="private/artifacts.json"
KINDS=("original","derived")
SENSITIVITY=("private","shareable")
PART=8*MIB
MAX_ITEMS=5000
_SHA=re.compile(r"[0-9a-f]{64}")

def _write(path,obj):
    """Replace a small JSON file in one step."""
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix=".rf-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(obj,f,indent=1,ensure_ascii=False);f.write("\n");f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    except BaseException:
        Path(name).unlink(missing_ok=True);raise

def _inside(root,relative):
    """A path below the project without links in between."""
    p=Path(relative)
    if p.is_absolute():
        try:p=Path(os.path.normpath(p)).relative_to(root)
        except ValueError:raise ValueError("The file must be inside this project") from None
    if not p.parts or ".." in p.parts or not re.fullmatch(r"[^\x00-\x1f\\]{1,500}",p.as_posix()):raise ValueError("Invalid file path")
    q=root
    for part in p.parts:
        q=q/part
        if q.is_symlink():raise ValueError("Symlinks are not allowed in an artifact path")
    return p.as_posix(),q

def _day(v):
    try:return v is None or isinstance(v,str) and date.fromisoformat(v).isoformat()==v
    except ValueError:return False

def _load(root):
    project=ledger(root)["project_id"];_,p=_inside(root,REGISTER)
    if not p.exists():return {"schema_version":1,"project_id":project,"items":[]}
    d=load_object(p,16*MIB);rows=d.get("items")
    if d.get("schema_version")!=1 or d.get("project_id")!=project:raise ValueError("This artifact register belongs to a different project")
    if not isinstance(rows,list) or len(rows)>MAX_ITEMS:raise ValueError("Invalid artifact register")
    seen=set()
    for r in rows:
        if not isinstance(r,dict) or set(r)!={"id","path","size","sha256","kind","origin","sensitivity","added","keep_until","stored"} or not isinstance(r["sha256"],str) or not _SHA.fullmatch(r["sha256"]) or r["id"]!="A-"+r["sha256"][:16] or r["id"] in seen or type(r["size"]) is not int or r["size"]<0 or r["kind"] not in KINDS or r["sensitivity"] not in SENSITIVITY or not _day(r["added"]) or not _day(r["keep_until"]) or not isinstance(r["stored"],list) or any(not isinstance(x,str) for x in r["stored"]):raise ValueError("Invalid artifact register")
        _inside(root,r["path"]);seen.add(r["id"])
    return d

def add(root,path,*,authorized,kind="original",origin,sensitivity="private",keep_until=None):
    """Record one file by hash. The file stays where it is."""
    if not authorized:raise ValueError("Explicit authorization required")
    if kind not in KINDS or sensitivity not in SENSITIVITY or not isinstance(origin,str) or not 0<len(origin.strip())<=300 or not origin.isprintable() or not _day(keep_until):raise ValueError("Invalid artifact description or date (YYYY-MM-DD)")
    root=_root(root);rel,p=_inside(root,path)
    if rel.split("/")[0] not in ("inputs","runs"):raise ValueError("Only files below inputs/ or runs/ can be recorded")
    h=stream_hash(p);ident="A-"+h["sha256"][:16]
    with _lock(root):
        d=_load(root);old=next((r for r in d["items"] if r["id"]==ident),None)
        if old:
            if old["sha256"]!=h["sha256"]:raise ValueError("Artifact ID collision")
            return {"status":"unchanged","id":ident,"path":old["path"],"size":old["size"]}
        if len(d["items"])>=MAX_ITEMS:raise ValueError("Artifact count cap")
        d["items"].append({"id":ident,"path":rel,**h,"kind":kind,"origin":origin.strip(),"sensitivity":sensitivity,"added":date.today().isoformat(),"keep_until":keep_until,"stored":[]});_write(root/REGISTER,d)
    return {"status":"added","id":ident,"path":rel,**h}

def overview(root,*,verify=False):
    root=_root(root);rows=[];ok=True;today=date.today().isoformat()
    for r in _load(root)["items"]:
        row={k:r[k] for k in ("id","path","size","kind","origin","sensitivity","keep_until","stored")};p=root/r["path"]
        if r["keep_until"] and r["keep_until"]<today:row["expired"]=True
        if not p.is_file():row["local"]="missing"
        elif verify:
            row["local"]="match" if stream_hash(p)=={"size":r["size"],"sha256":r["sha256"]} else "changed";ok&=row["local"]=="match"
        else:row["local"]="present"
        rows.append(row)
    return {"status":"ok" if ok else "changed","artifacts":rows,"total_bytes":sum(r["size"] for r in rows),"scope":"Expired files are only marked. Nothing is deleted."}

# ---- private folder store

def _store(dest,project):
    """A checked destination: a real folder that is empty or already belongs to this project."""
    dest=Path(os.path.abspath(dest))
    if dest.is_symlink() or not dest.is_dir():raise ValueError("The destination must be an existing real folder")
    dest=dest.resolve()
    if any((p/".git").exists() for p in (dest,*dest.parents)):raise ValueError("The destination is inside a Git repository, where private files could be published")
    marker=dest/"store.json"
    if marker.is_symlink():raise ValueError("Symlinks are not allowed in a store")
    if not marker.exists():
        if any(p.name!=".rf.lock" for p in dest.iterdir()):raise ValueError("Use an empty folder, or one that already is a store of this project")
        return dest,None
    d=load_object(marker,65536)
    if d.get("kind")!="reverseforge-store" or d.get("schema_version")!=1 or not re.fullmatch(r"[0-9a-f]{32}",str(d.get("store_id"))):raise ValueError("Invalid store marker")
    if d.get("project_id")!=project:raise ValueError("This store belongs to a different project")
    return dest,d["store_id"]

def _object(store,sha):
    p=store
    for part in ("objects",sha[:2],sha):
        p=p/part
        if p.is_symlink():raise ValueError("Symlinks are not allowed in a store")
    return p

def plan(root,dest,ids,*,authorized,max_bytes=10*1024*MIB):
    """What would be copied, how much, and at what cost. Nothing is copied."""
    if not authorized:raise ValueError("Explicit authorization required")
    if re.match(r"[A-Za-z][A-Za-z0-9+.-]+://",str(dest)):raise ValueError("There is no adapter for remote storage, and its price is unknown here. Nothing was planned")
    if type(max_bytes) is not int or not 0<max_bytes<=1<<50:raise ValueError("Invalid size limit")
    root=_root(root);d=_load(root);project=d["project_id"];rows={r["id"]:r for r in d["items"]};ids=list(dict.fromkeys(ids))
    if not ids or set(ids)-set(rows):raise ValueError("Choose recorded artifacts by ID")
    dest,store=_store(dest,project)
    if root==dest or root in dest.parents or dest in root.parents:raise ValueError("The destination must be outside the project")
    files=[{k:rows[i][k] for k in ("id","path","size","sha256")} for i in ids]
    for f in files:
        _,p=_inside(root,f["path"])
        if not p.is_file() or p.stat().st_size!=f["size"]:raise ValueError(f"{f['id']} is missing or changed; record it again")
    todo=[f for f in files if not _object(dest,f["sha256"]).exists()];total=sum(f["size"] for f in todo);free=shutil.disk_usage(dest).free
    if total>max_bytes:raise ValueError(f"The plan needs {total} bytes, more than the limit of {max_bytes}")
    if total+64*MIB>free:raise ValueError("Not enough free space at the destination")
    p={"schema_version":1,"kind":"transfer-plan","project_id":project,"destination":{"type":"folder","path":str(dest),"store_id":store},"files":files,"bytes_to_copy":total,"already_stored":len(files)-len(todo),"part_bytes":PART,"parts":sum(-(-f["size"]//PART) for f in todo),"max_bytes":max_bytes,"cost":{"estimate":0,"limit":0,"basis":"A folder on this computer. No provider is used"}}
    p["plan_id"]=digest_object(p);rel=f"private/transfers/{p['plan_id'][:16]}.json";_,where=_inside(root,rel)
    if not where.exists():_write(where,p)
    return {"status":"planned","plan":rel,**{k:p[k] for k in ("plan_id","files","bytes_to_copy","already_stored","parts","cost")}}

def _read_part(f,n):
    out=bytearray()
    while len(out)<n:
        b=f.read(min(MIB,n-len(out)))
        if not b:break
        out+=b
    return bytes(out)

def _copy(source,final,partial,size,sha,budget):
    """Copy in parts with a journal. After an interruption, parts that still match their recorded hash are kept.

    budget is a one-item list with the number of parts that may still be copied, or None. Returns (done, copied, kept)."""
    data=partial/(sha+".part");journal=partial/(sha+".json");partial.mkdir(mode=0o700,parents=True,exist_ok=True)
    for p in (partial,data,journal):
        if p.is_symlink():raise ValueError("Symlinks are not allowed in a transfer")
    good=[]
    if journal.is_file() and data.is_file():
        # A crash can cut the last line. Everything before it is still checked against the data.
        rows=[]
        for line in journal.read_text(encoding="utf-8",errors="replace").splitlines():
            try:rows.append(json.loads(line))
            except ValueError:break
        if rows and rows[0]=={"sha256":sha,"size":size,"part_bytes":PART}:good=[x for x in rows[1:] if isinstance(x,str)]
    kept=0
    if good:
        with data.open("rb") as f:
            for i,h in enumerate(good):
                want=min(PART,size-i*PART)
                if want<=0:break
                part=_read_part(f,want)
                if len(part)!=want or digest_bytes(part)!=h:break
                kept+=1
    good=good[:kept];copied=0
    with journal.open("w",encoding="utf-8") as j,data.open("r+b" if data.exists() else "w+b") as t,source.open("rb") as s:
        os.chmod(data,0o600);j.write("".join(json.dumps(x)+"\n" for x in ({"sha256":sha,"size":size,"part_bytes":PART},*good)));j.flush();os.fsync(j.fileno());at=min(kept*PART,size);t.truncate(at);t.seek(at);s.seek(at)
        while at<size:
            if budget[0] is not None:
                if budget[0]<=0:return False,copied,kept
                budget[0]-=1
            part=_read_part(s,min(PART,size-at))
            if len(part)!=min(PART,size-at):break
            t.write(part);t.flush();os.fsync(t.fileno());j.write(json.dumps(digest_bytes(part))+"\n");j.flush();os.fsync(j.fileno());at+=len(part);copied+=1
    # Read back everything that was written. This also finds a source that changed between two attempts.
    if stream_hash(data)!={"size":size,"sha256":sha}:
        data.unlink();journal.unlink();raise ValueError("The copy does not match the recorded hash. The source changed or a read failed; the partial copy was removed")
    final.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    os.replace(data,final);journal.unlink();return True,copied,kept

def run(root,plan_path,*,authorized,max_parts=None):
    """Carry out a plan. Running it again continues after the last good part."""
    if not authorized:raise ValueError("Explicit authorization required")
    if max_parts is not None and (type(max_parts) is not int or max_parts<1):raise ValueError("Use at least one part")
    root=_root(root);_,where=_inside(root,plan_path);p=load_object(where,16*MIB);d=_load(root)
    if p.get("kind")!="transfer-plan" or p.get("plan_id")!=digest_object({k:v for k,v in p.items() if k!="plan_id"}):raise ValueError("The plan was changed; make a new one")
    if p["project_id"]!=d["project_id"]:raise ValueError("The plan belongs to a different project")
    if p["cost"]!={"estimate":0,"limit":0,"basis":p["cost"].get("basis")} or p["destination"]["type"]!="folder" or p["part_bytes"]!=PART:raise ValueError("Unsupported plan")
    known={r["id"]:r for r in d["items"]}
    if any(f["id"] not in known or any(known[f["id"]][k]!=f[k] for k in ("path","size","sha256")) for f in p["files"]):raise ValueError("The artifact register changed; make a new plan")
    dest,store=_store(p["destination"]["path"],p["project_id"])
    if root==dest or root in dest.parents or dest in root.parents:raise ValueError("The destination must be outside the project")
    if p["destination"]["store_id"] is not None and store!=p["destination"]["store_id"]:raise ValueError("The destination is not the store in the plan")
    done=[];left=[];copied=kept=0;budget=[max_parts]
    with _lock(dest):
        dest,store=_store(dest,p["project_id"])
        if store is None:store=uuid.uuid4().hex;_write(dest/"store.json",{"schema_version":1,"kind":"reverseforge-store","store_id":store,"project_id":p["project_id"]})
        for f in p["files"]:
            final=_object(dest,f["sha256"])
            if final.exists():
                if stream_hash(final)!={"size":f["size"],"sha256":f["sha256"]}:raise ValueError(f"The stored copy of {f['id']} is damaged; check it and remove it by hand")
                done.append(f["id"]);continue
            _,source=_inside(root,f["path"])
            if not source.is_file() or source.stat().st_size!=f["size"]:raise ValueError(f"{f['id']} is missing or changed; record it again")
            ok,c,k=_copy(source,final,dest/"partial",f["size"],f["sha256"],budget);copied+=c;kept+=k;(done if ok else left).append(f["id"])
        if not left:_write(dest/"receipts"/(p["plan_id"][:32]+".json"),{"schema_version":1,"kind":"transfer-receipt","plan_id":p["plan_id"],"project_id":p["project_id"],"store_id":store,"files":[{k:f[k] for k in ("id","size","sha256")} for f in p["files"]]})
    with _lock(root):
        d=_load(root)
        for r in d["items"]:
            if r["id"] in done and store not in r["stored"]:r["stored"].append(store)
        _write(root/REGISTER,d)
    return {"status":"paused" if left else "complete","store_id":store,"stored":done,"remaining":left,"parts_copied":copied,"parts_kept":kept,"cost":0}

def fetch(root,dest,ident,out,*,authorized):
    """Bring one stored file back to a new path below inputs/ or runs/."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=_root(root);d=_load(root);r=next((r for r in d["items"] if r["id"]==ident),None)
    if r is None:raise ValueError("Unknown artifact")
    rel,final=_inside(root,out)
    if rel.split("/")[0] not in ("inputs","runs") or final.exists():raise ValueError("Use a new path below inputs/ or runs/")
    dest,store=_store(dest,d["project_id"]);source=_object(dest,r["sha256"])
    if store is None or not source.is_file():raise ValueError("The store does not have this artifact")
    if shutil.disk_usage(root).free<r["size"]+64*MIB:raise ValueError("Not enough free space")
    with _lock(root):_,copied,kept=_copy(source,final,root/"private/partial",r["size"],r["sha256"],[None])
    return {"status":"restored","id":ident,"path":rel,"size":r["size"],"sha256":r["sha256"],"parts_copied":copied,"parts_kept":kept}
