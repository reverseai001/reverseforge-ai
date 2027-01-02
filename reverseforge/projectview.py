"""What an agent may read about a project itself: its files, jobs, results, logs and workers.

This is not the index of analyzed programs (knowledge.py). Everything here only reads what is recorded: nothing is
started, measured again or written. Answers are short, name no folder, and a list that is too long ends with next_offset.
"""
import json
import re
import shutil
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from . import filecare,flow,jobs,memory,projects,readers
from .artifacts import _inside,_load
from .evidence import is_link,load_object
from .largefiles import MIB
from .worker import check_record

MOST=12000  # bytes of rows in one answer; an agent pays for every one of them
KINDS={"picture":{".png",".jpg",".jpeg",".tga",".dds",".bmp",".webp",".gif",".tif",".tiff"},"program":{".exe",".dll",".so",".sys",".ocx",".bin",".elf",".o",".obj",".lib",".a",".pyd",".apk",".xapk",".apks",".aab",".dex",".jar",".wasm"},"archive":{".zip",".7z",".rar",".tar",".gz",".xz",".pak",".bsa",".ba2"},"text":{".txt",".md",".json",".xml",".ini",".cfg",".csv",".log",".yaml",".yml",".c",".h",".cpp",".cs",".java",".py",".lua",".toml",".hlsl",".glsl",".frag",".vert"}}
def kind(path):return next((k for k,v in KINDS.items() if Path(path).suffix.lower() in v),"other")
def _day(t):return time.strftime("%Y-%m-%dT%H:%MZ",time.gmtime(t))
def _pixels(f):return {"pixels":f"{f['width']}x{f['height']}","format":f["format"]} if f else {}

_PERSON=re.compile(r"(?i)([a-z]:[\\/]+users[\\/]+|/home/|/users/)[^\\/\"'<>|\r\n:]+")
def clean(root,text):
    """Without the folders of this computer and the name in them."""
    for p,to in ((Path(root),"PROJECT"),(Path(root).resolve(),"PROJECT"),(Path.home(),"HOME")):
        for s in {str(p),p.as_posix(),str(p).replace("\\","\\\\")}:
            if len(s)>3:text=re.sub(re.escape(s),to,text,flags=re.I)
    return _PERSON.sub("HOME",text)

def fit(rows,offset,total,**more):
    """As many rows as one answer should hold, and where the next one starts."""
    out=[];size=0
    for r in rows:
        size+=len(json.dumps(r,ensure_ascii=False,separators=(",",":")).encode("utf-8","replace"))+1
        if out and size>MOST:break
        out.append(r)
    end=offset+len(out);return {"total":total,**more,"rows":out,**({"next_offset":end} if end<total else {})}

def _queue(root):
    """Rows of the queue and its workers, read without changing anything: not even an ended lease."""
    p=_inside(root,jobs.QUEUE)[1]
    if not p.is_file():return [],[]
    try:
        with closing(sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True,timeout=10)) as c:
            c.row_factory=sqlite3.Row;names={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"meta","jobs","workers","events"}<=names:return [],[]
            owner=c.execute("SELECT value FROM meta WHERE key='project'").fetchone()
            if not owner or owner[0]!=projects.status(root)["project_id"]:raise ValueError("This queue belongs to a different project")
            return [dict(r) for r in c.execute("SELECT * FROM jobs ORDER BY created DESC,id LIMIT 5000")],[dict(r) for r in c.execute("SELECT location,caps,seen FROM workers ORDER BY seen DESC LIMIT 20")]
    except sqlite3.DatabaseError:raise ValueError("The queue cannot be read now. Try again") from None
def _state(r):
    if r["state"]!="running":return r["state"]
    return "cancelling" if r["cancel"] else "worker stopped answering" if r["expires"] is not None and r["expires"]<time.time() else "running"

def _folders(root,goal):
    """For a wish about textures: what the folders of this project hold, by kind of object, and what is open. Counts only, and no path."""
    import re
    if not re.search(r"(?i)textur|upscal|ampli|remaster|material",goal):return []
    from . import texture_kinds,texture_sets
    out=[]
    for d in texture_sets.listing(root)["sets"][:3]:
        try:x=texture_kinds.overview(root,d["id"]);k=x["kinds"]["object"];p=texture_sets.load(root,d["id"])["plan"]
        except (ValueError,OSError):continue
        out.append({"id":d["id"],"textures":x["files"],"objects":{n:v["files"] for n,v in list(k.items())[:6] if n!="unknown"},"object_open":k.get("unknown",{}).get("files",0),"scale":p["scale"],"model":p.get("model"),"rules":len(p.get("rules") or []),"partial":d["partial"]})
    return out
def state(root,goal=None):
    """The project in one short answer. goal: also which tools fit this wish."""
    if goal is not None:
        from . import choice
        r=choice.look(root,goal)
        try:known=memory.look(" ".join((goal,*(x["engine"] for x in r["engines"]))),limit=3,topics=True)["facts"]
        except ValueError:known=[]
        way=_way(root,goal)
        return {**choice.brief(r),**({"engine_memory":[{k:f[k] for k in ("id","state","text")} for f in known]} if known else {}),**({"in_the_game":way} if way else {}),**({"texture_folders":v} if (v:=_folders(root,goal)) else {})}
    p=projects.status(root);s=flow.settings(root);items=_load(root)["items"];rows,_=_queue(root);n={};k={}
    for r in rows:n[_state(r)]=n.get(_state(r),0)+1
    mine=[x for x in items if x["kind"]!="derived"]
    for x in mine:k[kind(x["path"])]=k.get(kind(x["path"]),0)+1
    from . import knowledge
    from .studio import worker_running
    from . import games
    try:linked=games._all(root)[0]
    except (OSError,ValueError):linked=[]
    try:runs=knowledge.overview(root)["runs"];index={"runs":len(runs),**({"newest":[{"binary":r["binary"][:16],"run":r["run"],"kind":r["kind"],"entries":r["entries"]} for r in runs[-5:]],"programs":[_far(root,b) for b in list(dict.fromkeys(r["binary"] for r in runs[::-1]))[:5]]} if runs else {})}
    except (ValueError,OSError):index={"problem":"The index cannot be read"}
    return {"title":p["title"],"mode":s["mode"],"storage":s["storage"],"files":{"count":len(mine),"bytes":sum(x["size"] for x in mine),"kinds":k},"results":{"files":len(items)-len(mine),"bytes":sum(x["size"] for x in items if x["kind"]=="derived")},
        **({"games":[{"id":d["id"],"title":d["title"],"version":games.version(d)["version"]} for d in linked]} if linked else {}),"jobs":n,"worker_running":worker_running(root),"disk_free_bytes":shutil.disk_usage(root).free,"index_of_programs":index}

def _way(root,goal):
    """What the guided specialist says about this wish and the linked game, or None."""
    from . import games,specialist
    try:
        linked=games._all(root)[0]
        if len(linked)!=1 or not (d:=linked[0])["profile"] or not Path(d["folder"]).is_dir():return None
        return specialist.advice(d["folder"],[(r["path"],r["bytes"]) for r in games.rows(root,d["id"],kind="archive",limit=3000)[1]],goal,guard=[x["name"] for x in d["profile"].get("anticheat",())])
    except (OSError,ValueError,KeyError):return None

def _far(root,binary):
    """How far one program is read. An index that does not answer hides no other program."""
    try:return {"binary":binary[:16],**readers.standing(root,binary)}
    except (ValueError,OSError,KeyError,TypeError):return {"binary":binary[:16],"problem":"How far it is read cannot be told"}

def files(root,*,file=None,text=None,kind_=None,limit=30,offset=0):
    """Imported files, newest first, with format and size of pictures from their headers. With file, everything about one."""
    items=[x for x in _load(root)["items"] if x["kind"]!="derived"][::-1]
    def look(x):
        at=_inside(root,x["path"])[1];here=at.is_file();return {"id":x["id"],"name":Path(x["path"]).name,"kind":kind(x["path"]),"bytes":x["size"],**_pixels(filecare.picture_facts(at) if here else None),**({} if here else {"missing":True})}
    if file:
        x=next((x for x in items if x["id"]==file),None)
        if x is None:raise ValueError("No such imported file. Results are in the tool results")
        used=[{"job":r["id"],"type":(d:=json.loads(r["spec"]))["type"],"state":_state(r)} for r in _queue(root)[0] if any(i["id"]==file for i in json.loads(r["spec"])["inputs"])]
        f=filecare.picture_facts(_inside(root,x["path"])[1]) or {}
        return {**look(x),**{k:v for k,v in f.items() if k not in ("format","width","height")},"sha256":x["sha256"],"added":x["added"],"private":x["sensitivity"]=="private","copy_in_store":bool(x["stored"]),"jobs":used[:20]}
    if text:items=[x for x in items if text.lower() in Path(x["path"]).name.lower()]
    if kind_:items=[x for x in items if kind(x["path"])==kind_]
    return fit((look(x) for x in items[offset:offset+limit]),offset,len(items))

def _spec(r):return json.loads(r["spec"])
def _names(root):return {x["id"]:Path(x["path"]).name for x in _load(root)["items"]}
def _made(root,job):
    """The checked record of a finished result, or None if it is not here."""
    p=_inside(root,f"runs/jobs/{job}/job.json")[1]
    if not p.is_file():return None,[]
    d=load_object(p,64*MIB);return d,check_record(d,job)

def _told(root,job,kind,made):
    """What a job on a package of a game found or made, in a few words: without it an agent sees the names of its files and has to ask the person what came out."""
    name={"package-study":"study.json","package-graphics":"graphics.json"}.get(kind) or next((f["path"] for f in made if f["path"].endswith(".receipt.json")),None)
    if not kind.startswith("package-") or not any(f["path"]==name for f in made):return None
    try:
        d=load_object(_inside(root,f"runs/jobs/{job}/out/{name}")[1],64*MIB);few=lambda v,n=8:[str(x)[:160] for x in v[:n]]
        if kind=="package-study":return {"files":d["files"],"counts":dict(list(d["counts"].items())[:12]),"shown":d["shown"],"first":few([x["path"] for x in d["rows"]]),**({"taken":few([x["path"] for x in d["taken"]])} if d.get("taken") else {})}
        if kind=="package-graphics":r=d.get("result") or {};return {"feasible":d["feasible"],"textures":d.get("textures",0),"ready":d.get("ready",0),**({"not_possible":[{k:str(x[k])[:200] for k in ("what","why") if k in x} for x in d["not_possible"][:4]]} if d.get("not_possible") else {}),**({"why":str(w)[:300]} if (w:=next((x.get("found",{}).get("why") for x in d["steps"] if x["n"]==5),None)) else {}),**{k:[{"why":str(x.get("why") or x["problem"])[:200],"files":x.get("files",1)} for x in d[k][:4]] for k in ("left_out","failed") if d.get(k)},**{k:r[k] for k in ("package","with","beside") if r.get(k)},**({"install":few(r["install"],5)} if r.get("install") else {}),**({"seen_in_the_game":False} if r else {})}
        return {"changed":len(d["changed"]),"first":few([x["path"] for x in d["changed"]]),"checks":d["checks"],"undo":d["undo"],"scope":d["scope"]}
    except (ValueError,OSError,KeyError,TypeError,AttributeError):return None
def job_list(root,*,job=None,state=None,limit=20,offset=0):
    rows,_=_queue(root)
    if job:
        r=next((r for r in rows if r["id"]==job),None)
        if r is None:raise ValueError("No such job")
        s=_spec(r);names=_names(root);d,made=_made(root,job) if r["state"]=="done" else (None,[])
        return {"job":job,"type":s["type"],"state":_state(r),"attempt":r["attempt"],"created":_day(r["created"]),"updated":_day(r["updated"]),"asked":s["params"],"inputs":[{"id":x["id"],"name":names.get(x["id"],Path(x["path"]).name)} for x in s["inputs"][:30]],"input_count":len(s["inputs"]),
            **({"progress":json.loads(r["progress"])} if r["progress"] and r["state"]=="running" else {}),**({"error":clean(root,r["error"])[:1500]} if r["error"] else {}),**({"seconds":d["seconds"],"really_used":(u:=filecare.used(root,job) or {}).get("runs",[]),"sizes":u.get("sizes",[])[:10],"output_files":len(made),**({"outcome":o} if (o:=_told(root,job,s["type"],made)) else {})} if d else {})}
    rows=[r for r in rows if state in (None,_state(r),r["state"])]
    def line(r):
        s=_spec(r);return {"job":r["id"],"type":s["type"],"state":_state(r),"files":len(s["inputs"]),"updated":_day(r["updated"]),**({"error":clean(root,r["error"])[:160]} if r["error"] else {})}
    return fit((line(r) for r in rows[offset:offset+limit]),offset,len(rows))

def results(root,*,job=None,file=None,limit=30,offset=0):
    """One row for each file that a finished job made. For textures: the size before and after, and what really made it."""
    names=_names(root);jobs_=[r for r in _queue(root)[0] if r["state"]=="done" and job in (None,r["id"]) and (file is None or any(x["id"]==file for x in _spec(r)["inputs"]))]
    if job and not jobs_:raise ValueError("This job has no result here. See the tool jobs")
    out=[];left=[];texture=lambda d:d["spec"]["type"]=="texture-upscale"
    for r in jobs_:
        try:d,made=_made(root,r["id"])
        except (ValueError,OSError):left.append(r["id"]);continue
        if d is None:left.append(r["id"]);continue
        out+=[(d,f) for f in made if not (texture(d) and f["path"].endswith("/receipt.json")) and (file is None or f["path"].startswith(file+"/"))]
    def line(d,f):
        base=f"runs/jobs/{d['job_id']}/out/";at=_inside(root,base+f["path"])[1];source,_,name=f["path"].partition("/");row={"job":d["job_id"],"from":names.get(source,source),"name":name or source,"bytes":f["size"]}
        if not at.is_file():row["missing"]=True
        elif (facts:=filecare.picture_facts(at)):row.update(_pixels(facts))
        if texture(d):
            try:
                t=load_object(_inside(root,f"{base}{source}/receipt.json")[1],MIB);row.update({"from_pixels":f"{t['input']['width']}x{t['input']['height']}","method":t["backend"],**({"model":t["runtime"].get("model")} if t["backend"]!="lanczos" else {}),"device":"gpu" if t["runtime"].get("device")=="cuda" else "cpu" if t["runtime"].get("device")=="cpu" or t["backend"]=="lanczos" else "not recorded"})
            except (ValueError,OSError,KeyError,TypeError,AttributeError):pass
        else:row["type"]=d["spec"]["type"]
        return row
    return fit((line(*x) for x in out[offset:offset+limit]),offset,len(out),**({"not_here":left[:20]} if left else {}))

def log(root,job,*,lines=40):
    """The end of the log of one job."""
    p=jobs.folder(root,job)/"log.txt"
    if is_link(p) or not p.is_file():raise ValueError("This job has no log here. See its state in the tool jobs")
    with p.open("rb") as f:size=p.stat().st_size;f.seek(max(0,size-64*1024));text=f.read().decode("utf-8","replace")
    rows=[x[:400] for x in clean(root,text).splitlines()]
    if size>64*1024:rows=rows[1:]
    out=rows[-lines:]
    while len(out)>1 and sum(len(x.encode("utf-8","replace"))+4 for x in out)>MOST:out=out[1:]
    return {"job":job,"lines":out,"earlier_lines":len(out)<len(rows) or size>64*1024}

def workers(root):
    """What each worker of this project told about its computer when it last ran."""
    from .studio import worker_running
    out=[]
    for w in _queue(root)[1][:5]:
        c=json.loads(w["caps"]);check=c.get("gpu_check");out.append({"place":w["location"],"last_seen":_day(w["seen"]),**{k:c.get(k) for k in ("engine","os","cpus","ram_bytes","disk_free_bytes","tools","packages")},"gpus":[{k:g[k] for k in ("name","vram_bytes") if k in g} for g in c.get("gpus",[]) if isinstance(g,dict)],"gpu_passed_calculation":None if check is None else bool(check.get("usable"))})
    return {"worker_running_here":worker_running(root),"workers":out,**({} if out else {"note":"No worker has run for this project yet. Its abilities are recorded when the person starts one."})}
