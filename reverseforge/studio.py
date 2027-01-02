"""The engine as a service for ReverseForge Studio: one JSON object per line on standard input and output.

There is no network port. Every method is listed in METHODS with the type of each parameter; there is none that runs a
command. Methods that change something need confirmed=true, which the window sends only after the user pressed a button.
The window names projects by ID. Only folders that the user opened in the Studio are known.
"""
import contextlib
import base64
import importlib.util
import inspect
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from . import __version__,activity,agents,agentsetup,android_app,artifacts,backup,capabilities,chats,choice,cloud,credentials,diagnostics,drive,explore,filecare,flow,forecast,framecapture,games,guide,jobs,knowledge,localask,modinstall,modinventory,modrepair,modlibrary,moves,needs,notes,notices,packages,packdraft,policy,projects,quota,registry,research,stores,teams,texture_runs,texture_sets,tidy,toolbox,trash,updater,usage,usagelog,worker,workshop
from .artifacts import _inside,_load
from .evidence import is_link,load_object,patient
from .largefiles import MIB
from .monitor import History,Monitor
from .stdio import take_input

PROTOCOL=1
MAX_LINE=MIB
MAX_PROJECTS=200
WORKER_IDLE=600
IMAGES=filecare.IMAGES

class NeedsConfirmation(ValueError):pass
class NotFound(ValueError):pass

# ---- projects of this computer

home=needs.home;GENERAL=needs.GENERAL

class Register:
    """Folders of the projects that were opened here."""
    def __init__(self,folder=None):self.path=Path(folder or home())/"studio.json";self.lock=threading.RLock()
    def _read(self):
        if not self.path.exists():return []
        d=load_object(self.path,MIB)
        if set(d)!={"schema_version","projects"} or d["schema_version"]!=1 or not isinstance(d["projects"],list) or len(d["projects"])>MAX_PROJECTS or any(not isinstance(x,dict) or set(x)!={"id","root"} or not isinstance(x["id"],str) or not isinstance(x["root"],str) for x in d["projects"]):raise ValueError(f"Invalid list of projects: {self.path}")
        return d["projects"]
    def rows(self):
        with self.lock:return self._read()
    def _change(self,ident,first):
        self.path.parent.mkdir(parents=True,exist_ok=True);base=self.path.parent.resolve()
        with self.lock,projects._lock(base):  # two windows can be open
            rows=[*first,*(x for x in self._read() if x["id"]!=ident)]
            if len(rows)>MAX_PROJECTS:raise ValueError("Too many projects in the Studio")
            stores._write(base,base/self.path.name,{"schema_version":1,"projects":rows})
    def add(self,root):
        root=projects._root(root);ident=projects.status(root)["project_id"];self._change(ident,[{"id":ident,"root":str(root)}]);return ident
    def forget(self,ident):self._change(ident,[])
    def general(self,make=True):
        """The folder of conversations that belong to no project. It is never in the list, and only what a conversation needs can name it. None if it is not there and must not be made."""
        base=self.path.parent;root=base/GENERAL
        if not root.exists():
            if not make:return None
            base.mkdir(parents=True,exist_ok=True)
            with self.lock,projects._lock(base.resolve()):  # two windows can ask at once; a half made folder never gets the name
                if not root.exists():new=base/f".{GENERAL}-{uuid.uuid4().hex[:8]}";projects.init(new,GENERAL,"No project",authorized=True);os.rename(new,root)
        return projects._root(root)
    def root(self,ident):
        if ident==GENERAL:return self.general()
        row=next((x for x in self.rows() if x["id"]==ident),None)
        if row is None:raise NotFound("This project is not open in the Studio")
        root=projects._root(row["root"])
        if projects.status(root)["project_id"]!=ident:raise NotFound("The folder now holds a different project")
        return root

# ---- parameter types: each returns the value or raises ValueError

def _match(pattern,what):
    def check(v):
        if not isinstance(v,str) or not re.fullmatch(pattern,v):raise ValueError("Invalid "+what)
        return v
    return check
def _text(limit,what="text"):
    def check(v):
        if not isinstance(v,str) or not 0<len(v.strip())<=limit or not v.isprintable():raise ValueError("Invalid "+what)
        return v.strip()
    return check
def _whole(low,high):
    def check(v):
        if type(v) is not int or not low<=v<=high:raise ValueError(f"Expected a whole number from {low} to {high}")
        return v
    return check
def _moment(v):
    if type(v) not in (int,float) or not 0<=v<=10**11:raise ValueError("Expected a time")
    return v
def _one(*options):
    def check(v):
        if v not in options or isinstance(v,bool):raise ValueError("Expected one of: "+", ".join(map(str,options)))
        return v
    return check
def _flag(v):
    if type(v) is not bool:raise ValueError("Expected true or false")
    return v
def _path(v):
    if not isinstance(v,str) or not 0<len(v)<=4000 or "\0" in v or not os.path.isabs(v):raise ValueError("Expected the full path of a file or folder")
    return v
def _ids(v):
    if not isinstance(v,list) or not 1<=len(v)<=1000:raise ValueError("Choose 1 to 1000 files")
    return [ARTIFACT(x) for x in v]
def _options(v):
    put=lambda k,x:k=="put" and isinstance(x,dict) and len(x)<=200 and all(isinstance(a,str) and len(a)<=300 and isinstance(b,str) and len(b)<=20 for a,b in x.items())
    if not isinstance(v,dict) or len(v)>40 or any(not isinstance(k,str) or not put(k,x) and type(x) not in (str,int,bool) or isinstance(x,str) and len(x)>300 for k,x in v.items()):raise ValueError("Invalid job parameters")
    return v  # worker.TYPES checks names and values
def _region(v):
    if not isinstance(v,list) or len(v)!=4 or any(type(x) not in (int,float) or not 0<=x<=1 for x in v) or v[2]<=0 or v[3]<=0 or v[0]+v[2]>1.000001 or v[1]+v[3]>1.000001:raise ValueError("Invalid region")
    return v
PROJECT=_match("[0-9a-f]{32}","project ID");JOB=_match("J-[0-9a-f]{24}","job ID");ARTIFACT=_match("A-[0-9a-f]{16}","file ID");BINARY=_match("[0-9a-f]{4,64}","program")
def PLACE(v):return v if v==GENERAL else PROJECT(v)  # where a conversation is: a project, or the folder of none

# ---- service

def _command():
    """How a person starts the command line of this engine. The installed app has no command on the PATH."""
    found=shutil.which("reverseforge");here=Path(sys.executable).parent
    if found and Path(found).parent in (here,here/"Scripts"):return "reverseforge"  # another one on the PATH can have another version
    return f'& "{sys.executable}" -m reverseforge.cli' if os.name=="nt" else f'"{sys.executable}" -m reverseforge.cli'

class Service:
    def __init__(self,register=None):self.projects=register or Register();self.write=threading.RLock();self.options={};self.watch=None;self.seen=History();self.told_hw={};self.reports=[];self.watched=threading.Lock();self.caps=None;self.chats=chats.Chats();self.chats.offered=self.offered;self.teams=teams.Teams(self.chats);self.teams.fresh=lambda p:self.agent_usage(p,True);self.usage_no={};self.usage_ok={};self.workshop=workshop.Workshop(self.chats,self.teams,self.tools,start_worker);self.games=games.Games();self.sets=texture_sets.Sets();self.moves=moves.Moves();self.backups=moves.Backups();self.downloads=modlibrary.Downloads();self.captures=framecapture.Captures();self.fetching=updater.Fetching();self.logins={};self.activity=activity.Activity(self);self.notices=notices.Notices();self.accounts={};self.changing=threading.Lock();self.opening={};self.opening_lock=threading.Lock()
    def close(self):
        for x in self.logins.values():x.cancel()
        self.moves.close();self.backups.close();self.captures.close();self.downloads.close();self.fetching.close();self.games.close();self.sets.close();self.workshop.close();self.teams.close();self.chats.close()

    # -- general
    def hello(self):return {"protocol":PROTOCOL,"engine":__version__,"python":".".join(map(str,sys.version_info[:3])),"platform":"windows" if os.name=="nt" else sys.platform,"command":_command(),"methods":{k:{"changes":m.changes} for k,m in METHODS.items()}}
    def hardware(self):
        with self.watched:
            if self.watch is None:self.watch=Monitor();time.sleep(0.2)
            r=self.watch.sample(Path.home())
        self.seen.add(r);self._watch(r);return r
    def hardware_history(self,minutes):
        """What was seen in the last minutes, and the tasks of all projects that ran then. One does not prove that the other caused it."""
        out=self.seen.look(minutes);ran=[]
        for x in self.projects.rows():
            try:
                q=jobs.Queue(self.projects.root(x["id"]));ran+=[{"type":r["type"],"state":r["state"],"began":r["began"],"ended":r["ended"]} for r in q.ended(out["from"]) if r["began"]]+[{"type":r["type"],"state":"running","began":r["started"],"ended":None} for r in q.list("running") if r["started"]]
            except (ValueError,OSError):continue
        return {**out,"jobs":sorted(ran,key=lambda r:r["began"])[-40:]}
    def hardware_export(self,folder,minutes):return self.seen.export(folder,minutes,authorized=True)
    def _watch(self,r):
        """Every sample at TRACE, one in five minutes at INFO, and a warning for each kind of shortage at most once in an hour."""
        now=time.monotonic();old=self.told_hw;full=lambda a,b:bool(a and b and a/b>0.96);facts={"cpu_percent":r["cpu_percent"],"ram_used_mb":(r["ram_used_bytes"] or 0)//MIB,"disk_free_mb":r["disk_free_bytes"]//MIB,"gpus":[{k:g[k] for k in ("load_percent","vram_used_bytes","vram_bytes","temperature_c")} for g in r["gpus"]]}
        usual=now-old.get("sample",-1e9)>300;diagnostics.log("INFO" if usual else "TRACE","sample",part="hardware",data=facts)
        if usual:old["sample"]=now
        for what,bad in (("disk.low",r["disk_free_bytes"]<5*1024*MIB),("memory.full",full(r["ram_used_bytes"],r["ram_bytes"])),("gpu.memory.full",any(full(g["vram_used_bytes"],g["vram_bytes"]) for g in r["gpus"]))):
            if bad and now-old.get(what,-1e9)>3600:old[what]=now;diagnostics.log("WARNING",what,part="hardware",data=facts)
    def tools(self,again=False,probe=False):
        """What a worker of this computer can do. It can use another Python than this service, see needs.worker_python."""
        if again or probe or self.caps is None:
            python=needs.worker_python();caps=self._probe(python) if probe else needs.facts(False,python);card=lambda c:[(g["name"],g.get("driver")) for g in c["gpus"]]
            # A calculation that this Python did on this card still counts after another look.
            if not probe and self.caps and self.caps["gpu_check"] and self.python==python and card(self.caps)==card(caps) and self.caps["packages"]==caps["packages"]:caps["gpu_check"]=self.caps["gpu_check"]
            self.caps=caps;self.python=python
        return self.caps
    def _probe(self,python):
        """A new calculation on the GPU, with a beginning and an end in the log that belong together."""
        with diagnostics.operation("gpu.test",begin="INFO",part="hardware",expected=(ValueError,OSError,subprocess.SubprocessError)) as seen:
            r=needs.facts(True,python);g=r["gpu_check"] or {};p=g.get("probe") or {};seen.update({"status":str(g.get("status") or "unknown"),**{k:str(v) for k,v in (("device",p.get("name")),("python",g.get("python")),("torch",p.get("torch")),("cuda",p.get("cuda"))) if v}});return r
    def credential_status(self):return credentials.overview()
    def credential_save(self,service,value):return {"status":"saved","saved_in":credentials.put(service,value)}
    def credential_check(self,service):return credentials.probe(service)
    def credential_remove(self,service):return {"status":"removed" if credentials.delete(service) else "was_not_set"}
    def drive(self,online=False):
        if not flow.connected():return {"connected":False}
        if not online:return {"connected":True}
        from . import drive
        return {"connected":True,**drive.status()}
    # Drive in the background of the engine: at most one sign-in or transfer at a time
    def drive_connect(self,client,own):return self.moves.connect(client,own)
    def drive_disconnect(self):return self.moves.disconnect()
    def drive_now(self,project=None):return {**self.moves.state(),"unfinished":self.moves.last(self.projects.root(project),project) if project else None}
    def drive_stop(self):return self.moves.stop()
    def drive_files(self,project,online=False):return moves.files(self.projects.root(project),online=online)
    def drive_place(self,project=None):return drive.place(projects.status(self.projects.root(project))["project_id"] if project else None)
    def drive_plan(self,project,files):return artifacts.plan(self.projects.root(project),"gdrive:",files,authorized=True,max_bytes=artifacts.MAX_BYTES)
    def drive_send(self,project,plan):return self.moves.send(self.projects.root(project),project,plan)
    def drive_fetch(self,project,files):return self.moves.fetch(self.projects.root(project),project,files)

    # -- backups of whole projects
    def backup_overview(self,project,online=False):return backup.overview(self.projects.root(project),online=online)
    def backup_now(self):return self.backups.state()
    def backup_stop(self):return self.backups.stop()
    def backup_settings(self,project,auto=None,place=None,every=None,include=None):
        with self.write:return backup.configure(self.projects.root(project),**{k:v for k,v in {"auto":auto,"place":place,"every":every,"include":include}.items() if v is not None})
    def backup_plan(self,project,place,include=None):return self.backups.plan(self.projects.root(project),project,place,include)
    def backup_save(self,project,place,anyway=False,called=""):return self.backups.save(self.projects.root(project),project,place,anyway,name=called)
    def backup_name(self,project,version,called):
        with self.write:return backup.name(self.projects.root(project),version,called)
    def backup_drop_plan(self,project,place,version):return self.backups.drop_plan(self.projects.root(project),project,place,version)
    def backup_drop(self,project,place,version,approve):return self.backups.drop(self.projects.root(project),project,place,version,approve)
    def backup_open(self,project,show=True):
        """Where the backups of this project are: a folder of this computer is opened, one of the Drive is an address for the browser."""
        root=self.projects.root(project);place=backup.settings(root)["place"]
        if place is None:raise ValueError("Choose where the backups go first")
        if place=="gdrive:":return {"kind":"drive",**self.drive_place(project)}
        p=Path(backup._open(root,place).path);p=p if p.is_dir() else p.parent
        if show:filecare.show(p)
        return {"kind":"folder","path":str(p)}
    def backup_check(self,project,place,version=None):return self.backups.check(self.projects.root(project),project,place,version)
    def _backup_place(self,place,source):
        r=next((x for x in backup.places(place) if x["project"]==source),None)
        if r is None:raise ValueError("There is no backup in this place")
        return r
    def backup_places(self,place):return {"projects":[{"project":x["project"],"name":x["name"]} for x in backup.places(place)]}
    def backup_versions(self,place,source):
        x=self._backup_place(place,source);v=backup.versions(stores.open_store(x["place"],source));return {"versions":[{k:r.get(k) for k in ("id","at","title","slug","files","bytes","engine","whole")}|{"left":len(r.get("left") or []),"name":backup.title(r)} for r in v["versions"]],"more":v["more"],"damaged":v["damaged"]}
    def backup_restore(self,place,source,folder,name_,version=None):
        """Into a new folder. A copy whose original is still open here is not put in its place without a yes of its own."""
        def done(r):
            old=next((x for x in self.projects.rows() if x["id"]==r["project"]),None);there=old is not None and Path(old["root"]).is_dir()
            if not there:self.projects.add(r["folder"])
            return {"opened":not there}
        return self.backups.restore(self._backup_place(place,source),str(Path(folder)/name_),version,done)

    # -- projects
    def _summary(self,row):
        try:
            root=self.projects.root(row["id"]);o=flow.overview(root);p=projects.status(root);b=backup.last(root)
            return {"id":row["id"],"folder":str(root),"state":"ok","title":o["title"],"slug":o["slug"],"mode":o["settings"]["mode"],"storage":o["settings"]["storage"],"store":None if o["settings"]["store"] is None else "drive" if o["settings"]["store"]=="gdrive:" else "folder","notice":bool(o["notice"]),"files":o["files"],"bytes":o["bytes"],"stored_bytes":o["stored_bytes"],"cache_bytes":o["cache_bytes"],"cache_limit":o["settings"]["cache_bytes"],"jobs":o["local_jobs"],"results":o["results"],"tasks":p["counts"],"worker":(live:=worker_running(root)),"worker_does":worker_state(root,live,bool(o["local_jobs"].get("running"))),"backup":b and {"at":b.get("stored_at"),"failed":b["state"]=="failed"}}
        except (ValueError,OSError,KeyError,TypeError) as e:return {"id":row["id"],"folder":row["root"],"state":"missing" if not Path(row["root"]).is_dir() else "error","title":Path(row["root"]).name,"problem":str(e)[:300]}
    def project_list(self):return {"projects":[self._summary(x) for x in self.projects.rows()]}
    def project_create(self,parent,slug,title):
        root=Path(parent)/slug;projects.init(root,slug,title,authorized=True);return {"id":self.projects.add(root)}
    def project_open(self,folder):return {"id":self.projects.add(folder)}
    def project_forget(self,project):
        try:root=self.projects.root(project)
        except (OSError,ValueError,KeyError,TypeError):root=None  # the folder is gone or damaged: only the entry goes
        if root and self._active(project,root):raise ValueError("Something still works in this project. Stop it first")
        self.projects.forget(project);return {"status":"forgotten","note":"No file was changed."}
    def _active(self,project,root):
        """What works in a project now, also from another window or on another worker: {what, title}."""
        out=[];here=str(root);add=lambda what,title=None:out.append({"what":what,"title":title})
        for t in self.teams.list(root)["teams"]:
            if t["state"]=="running" or (here,t["id"]) in self.teams.active:add("team",t["title"])
        for c in self.chats.list(root)["chats"]:
            if c["state"] in ("running","elsewhere"):add("chat",c["title"])
        for w in self.workshop.list(root)["works"]:
            if w["state"]=="working" or (here,w["id"]) in self.workshop.active or (here,w["id"]) in self.workshop.carried:add("work",w["name"])
        if any(r==here for r,_ in list(self.games.active)):add("index")
        if any(r==here for r,_ in list(self.sets.active)):add("textures")
        for what,x in (("drive",self.moves.state()),("download",self.downloads.state()),("backup",self.backups.state()),("capture",self.captures.state())):
            if x["state"] in ("running","stopping") and x.get("project") in (project,None):add(what)
        if worker_running(root):add("worker")
        if _inside(root,"private/queue.db")[1].is_file():out+=[{"what":"job","title":r["type"]} for r in jobs.Queue(root).list() if r["state"] in ("running","cancelling")]
        return out
    @property
    def trash(self):return trash.Trash(self.projects,self._active)
    def project_trash_plan(self,project):return self.trash.plan(project)
    def project_trash(self,project,approve):
        with self.write:return self.trash.put(project,approve)
    def project_trashed(self):return self.trash.list()
    def project_untrash(self,item,folder=None,name_=None):
        """At another place, the programs of the agents do not know their sessions, so conversations go on with an extract."""
        if (folder is None)!=(name_ is None):raise ValueError("Give the folder and the name of the project folder")
        with self.write:r=self.trash.restore(item,str(Path(folder)/name_) if folder else None)
        if not r["same"]:root=self.projects.root(r["project"]);self.chats.moved(root);self.teams.moved(root)
        return r
    def project_erase(self,item,title):
        with self.write:return self.trash.erase(item,title)
    def project_show(self,project):
        root=self.projects.root(project);p=projects.status(root);keys=("id","title","status","priority","depends","owner","round")
        return {**self._summary({"id":project,"root":str(root)}),"settings":flow.settings(root),"revision":p["revision"],"next_available":p["next_available"],"ledger":[{k:t[k] for k in keys} for t in p["tasks"]][:500]}
    def project_mode(self,project,mode,share_private=None,storage=None):return self._configure(project,mode=mode,share_private=share_private,storage=storage)
    def project_storage(self,project,storage,cache_bytes=None):return self._configure(project,storage=storage,cache_bytes=cache_bytes)
    def _configure(self,project,**changes):
        with self.write:return flow.configure(self.projects.root(project),**{k:v for k,v in changes.items() if v is not None})

    # -- files
    def files(self,project):
        o=artifacts.overview(self.projects.root(project));rows=o["artifacts"]
        root=self.projects.root(project)
        return {"files":[{**r,"image":Path(r["path"]).suffix.lower() in IMAGES,"role":filecare.role(r),"made":filecare.origin(root,r["path"]),"place":str(root/r["path"])} for r in rows[-1000:][::-1]],"total":len(rows),"total_bytes":o["total_bytes"],"counts":o["counts"]}
    def texture_kinds(self,project,files):
        """A suggestion for each picture. Pixels are read for a small choice only, so that the answer comes at once."""
        from . import texture_names as t
        root=self.projects.root(project);rows=[self._artifact(root,f) for f in files];return {"kinds":[{"file":r["id"],**t.guess(p,look=len(rows)<=t.MOST_LOOKED)} for r,p in rows]}
    def file_import(self,project,path):
        with self.write:return artifacts.bring(self.projects.root(project),path,authorized=True)
    def file_remove_plan(self,project,files=None,results=None,textures=None):return filecare.plan(self.projects.root(project),files or [],results or [],textures or [])
    def file_remove(self,project,approve,files=None,results=None,textures=None):
        with self.write:return filecare.remove(self.projects.root(project),files or [],results or [],pictures=textures or [],approve=approve,authorized=True)
    def place_open(self,project,file=None,job=None,output=None,reveal=False):
        """Only the project, its recorded files and its results can be named, never a path."""
        p=filecare.place(self.projects.root(project),file=file,job=job,output=output);filecare.show(p,reveal);return {"path":str(p)}
    # -- all results, and packages made of them
    def result_list(self,project,text=None,limit=100,offset=0):return packages.results(self.projects.root(project),text=text,limit=limit,offset=offset)
    def result_groups(self,project,by="job",text=None,type=None,use=None,sort="new",limit=30,offset=0,group=None):return packages.groups(self.projects.root(project),by=by,text=text,type=type,use=use,sort=sort,limit=limit,offset=offset,group=group)
    def package_list(self,project):return packages.listing(self.projects.root(project))
    def package_make(self,project,manifest,files):
        with self.write:return packages.pack(self.projects.root(project),manifest,files,authorized=True)
    def package_draft(self,project,files):return packdraft.draft(self.projects.root(project),files,self.games.list(self.projects.root(project))["games"])
    def package_declare(self,project,package,reviewed=None,test=None,evidence=None,right=None,why=None):
        with self.write:return packages.declare(self.projects.root(project),package,reviewed=reviewed,test=test,evidence=evidence,right=right,why=why,authorized=True)
    def package_export_plan(self,project,package,folder=None):return packages.export_plan(self.projects.root(project),package,folder)
    def package_verify(self,project,package):return packages.check(self.projects.root(project),package)
    def package_open(self,project,package=None,file=None,reveal=False):p=packages.place(self.projects.root(project),package,file);filecare.show(p,reveal);return {"path":str(p)}
    def package_export(self,project,package,folder,what="all"):return packages.export(self.projects.root(project),package,folder,what=what,authorized=True)
    def package_remove_plan(self,project,package):return packages.remove_plan(self.projects.root(project),package)
    def package_remove(self,project,package,approve):
        with self.write:return packages.remove(self.projects.root(project),package,approve=approve,authorized=True)
    def result_export(self,project,job,output,folder):return filecare.export(self.projects.root(project),job,output,folder,authorized=True)
    def file_inspect(self,project,file):
        from .identify import identify
        root=self.projects.root(project);return identify(self._artifact(root,file)[1])
    def file_inside(self,project,file):
        from . import inside
        return inside.look(self._artifact(self.projects.root(project),file)[1])
    def file_inside_export(self,project,file,folder):
        from . import inside
        return inside.export(self._artifact(self.projects.root(project),file)[1],folder,authorized=True)
    def apk(self,project,file):
        from .android_apk import intake
        return intake(self._artifact(self.projects.root(project),file)[1],authorized=True)
    def apk_unpack(self,project,file):
        with self.write:return android_app.unpack(self.projects.root(project),file,authorized=True)
    def apk_parts(self,project,file):
        from .android_set import whole
        return whole(self._artifact(self.projects.root(project),file)[1],authorized=True)
    def apk_native(self,project,file):
        from .android_native import libraries
        return libraries(self._artifact(self.projects.root(project),file)[1],authorized=True,limit=60)
    def apk_native_take(self,project,file,library):
        from .android_native import take
        with self.write:return take(self.projects.root(project),file,library,authorized=True)
    # -- an original app, from the notes about a program to a build
    def apps(self,project):return {"apps":android_app.listing(self.projects.root(project))}
    def app(self,project,app):return android_app.show(self.projects.root(project),app)
    def app_begin(self,project,file,title,package):return android_app.begin(self.projects.root(project),file,title,package,authorized=True)
    def app_save(self,project,app,part):return android_app.save(self.projects.root(project),app,part)
    def app_ask(self,project,app,what):return {"text":android_app.ask(self.projects.root(project),app,what)}
    def app_take(self,project,app,text):return android_app.take(self.projects.root(project),app,text)
    def app_project(self,project,app):return android_app.project(self.projects.root(project),app,authorized=True)
    def app_freeze(self,project,app):
        with self.write:return android_app.freeze(self.projects.root(project),app,authorized=True)
    def app_tasks(self,project):
        from .cli_android import tasks
        return tasks(self.projects.root(project),authorized=True)
    def frames(self,project,file):
        from .presentmon import report
        r=report(self._artifact(self.projects.root(project),file)[1]);return {k:v for k,v in r.items() if k!="definitions"}
    def frames_compare(self,project,before,after):return modrepair.captures(self.projects.root(project),before,after)
    def capture_state(self):return self.captures.state()
    def capture_tools(self,project):
        rows=self.games.list(self.projects.root(project))["games"];return {"tool":framecapture.tool(),**framecapture.programs([g["folder"] for g in rows if g["here"]])}
    def capture_choose(self,path):return {"tool":framecapture.choose(path)}
    def capture_start(self,project,pid,name_,seconds=60,delay=5,side="other"):return self.captures.start(self.projects.root(project),project,pid,name_,seconds,delay,side,authorized=True)
    def capture_stop(self):return self.captures.stop()
    def _artifact(self,root,ident):
        row=next((r for r in _load(root)["items"] if r["id"]==ident),None)
        if row is None:raise NotFound("Unknown file")
        p=_inside(root,row["path"])[1]
        if not p.is_file():raise NotFound("This file is not on this computer now")
        return row,p
    def image(self,project,file=None,job=None,output=None,side=1024,region=None,channel=None,set=None,path=None):
        """A PNG of a recorded image, of one output of a finished job, or of one texture of a folder that the person chose."""
        root=self.projects.root(project)
        if set is not None and path is not None and file is job is output is None:return picture(texture_sets.place(root,set,path),side,region,channel)
        if set is not None or path is not None or (file is None)==(job is None) or (job is None)!=(output is None):raise ValueError("Name a file, or a job with one of its outputs")
        if file is not None:p=self._artifact(root,file)[1]
        else:
            if output not in {f["path"] for f in self._outputs(root,job)}:raise NotFound("Unknown output of this job")
            p=_inside(root,f"runs/jobs/{job}/out/{output}")[1]
        return picture(p,side,region,channel)
    def _outputs(self,root,job):
        return filecare.outputs(root,job)

    # -- queue
    def job_list(self,project=None,state=None):
        out=[];problems=[]
        for x in self.projects.rows():
            if project not in (None,x["id"]):continue
            try:
                root=self.projects.root(x["id"]);title=projects.status(root)["title"];q=jobs.Queue(root);running=worker_running(root);failed=None if running else (s["why"] if (s:=last_start(root)) and s["state"]=="failed" else None)
                out+=[{**r,"project":x["id"],"project_title":title,"worker_running":running,"worker_failed":failed,"place":str(root/"runs/jobs"/r["job_id"]/"out") if r["state"]=="done" else None} for r in q.list(state,away=False)]
                self.notices.jobs(x["id"],q,lambda r:self._less(root,r))
            except (ValueError,OSError) as e:problems.append({"project":x["id"],"problem":str(e)[:300]})
        rank={"running":0,"cancelling":0,"queued":1};out.sort(key=lambda r:rank.get(r["state"],2));n={}
        for r in out:n[r["state"]]=n.get(r["state"],0)+1
        return {"jobs":out[:500],"total":len(out),"counts":n,"problems":problems}
    def _less(self,root,r):
        """What a finished result does not hold, as a code with numbers for the window: a job that ended is not yet a complete result."""
        out=f"runs/jobs/{r['job_id']}/out/";n=r["progress"] or {}
        with contextlib.suppress(OSError,ValueError,KeyError,TypeError):
            if r["type"]=="decompile":
                if not load_object(_inside(root,out+"ghidra-run.json")[1],MIB).get("limit_reached"):return None
                return f"part {n['done']} {n['total']}" if n.get("total") and n["done"]<n["total"] else "limit"
            if r["type"]=="texture-set":bad=load_object(_inside(root,out+"summary.json")[1],MIB)["failed"];return f"failed {bad}" if bad else None
            if r["type"] in ("outline","map") and len(r["files"])>1:
                bad=len(r["files"])-len({f["path"].split("/")[0] for f in filecare.outputs(root,r["job_id"])});return f"failed {bad}" if bad>0 else None
        return None
    def job_show(self,project,job):
        root=self.projects.root(project);r=jobs.Queue(root).show(job);names={x["id"]:x["path"] for x in _load(root)["items"]};log=jobs.folder(root,job)/"log.txt";text=""
        if log.is_file() and not is_link(log):
            with log.open("rb") as f:f.seek(max(0,log.stat().st_size-20000));text=f.read().decode(errors="replace")
        spec=r.pop("spec");outputs=filecare.outputs(root,job);made=filecare.used(root,job)
        return {**r,"params":spec["params"],"limits":spec["limits"],"inputs":[{"id":x["id"],"path":names.get(x["id"],x["path"]),"size":x["size"]} for x in spec["inputs"][:200]],"input_count":len(spec["inputs"]),"used":made,"reports":explore.result(root,job,outputs) if r["state"]=="done" else [],"usage":usage.of(root,job),"place":str(root/"runs/jobs"/job/"out") if outputs else None,"outputs":[{**f,"image":Path(f["path"]).suffix.lower() in IMAGES,"picture":filecare.picture_facts(f["place"]) if f["here"] and f["path"].lower().endswith((".png",".dds")) else None} for f in outputs[:1000]],"output_count":len(outputs),"log":text}
    def job_plan(self,project,type,files,params=None):
        """What would be queued, and which known workers fit. Nothing is queued."""
        root=self.projects.root(project);mode=flow.settings(root)["mode"];spec=jobs.describe(root,type,files,params=params,mode="local");caps=self.tools();why=jobs.why_not(spec,caps,"local")
        p=spec["params"];ai=p.get("backend") in ("realesrgan","model")
        if ai and p["device"]!="cpu" and caps["gpus"] and "torch" in caps["packages"] and not caps["gpu_check"]:caps=self.tools(probe=True);why=jobs.why_not(spec,caps,"local")
        where=needs.device(caps,p["device"],ai) if type=="texture-upscale" else None
        # The project first, then others of this computer: what a method needs does not depend on the project.
        roots=[root,*(x for r in self.projects.rows()[:8] if (x:=Path(r["root"]))!=root and x.is_dir())] if where and where["use"] else []
        return {"needs":spec["needs"],"task":needs.for_job(type,spec["params"],spec["needs"]["tools"]),"params":spec["params"],"limits":spec["limits"],"project_mode":mode,"this_computer":{"fits":not why,"reasons":why},"device":where,"forecast":forecast.look(roots,[root/x["path"] for x in spec["inputs"]],p,where["use"]) if roots else None}
    def job_start(self,project,type,files,params=None,priority=3,approve=None):
        """For cloud workers, the first answer is the list of files that would leave this computer, with a code to approve it."""
        with self.write:
            root=self.projects.root(project);r=flow.start(root,type,files,params=params,priority=priority,approve=approve,authorized=True)
            # The same job is known and was stopped or failed. Who asks for it again wants it to go on, from its last checkpoint.
            if r["queue"]=="local" and r["status"]=="unchanged" and r["state"] in ("cancelled","failed"):r={**r,"status":"queued","state":jobs.Queue(root).retry(r["job_id"]),"again":True}
            return r
    def job_cancel(self,project,job):return {"state":jobs.Queue(self.projects.root(project)).cancel(job)}
    def job_retry(self,project,job):return {"state":jobs.Queue(self.projects.root(project)).retry(job)}

    # -- searching for what exists. A search is a click of the person, or a tool that they allowed to an agent
    def research_look(self,project,kind,text,game=None,place=None,version=None,page=1,again=False):return research.look(self.projects.root(project),kind,text,game=game,place=place,version=version,page=page,again=again,allow_network=True)
    def research_read(self,project,id,offset=0):return research.read(self.projects.root(project),id,offset=offset,max_chars=20000,allow_network=True)
    def research_past(self,project):return research.history(self.projects.root(project))
    def research_clear(self,project):return research.clear(self.projects.root(project),authorized=True)

    # -- mods: public pages about existing mods. Both ask the network, so the window sends a click of the person
    def mod_search(self,game,feature,sources,version=None,community=None,gamebanana_id=None,pages=1):
        from . import mod_scout
        r=mod_scout.discover(game,feature,version=version,providers=sources,thunderstore_community=community,gamebanana_id=gamebanana_id,pages=pages,allow_network=True)
        return {k:r[k] for k in ("results","provider_status","observed_at")}|{"searches":[{"provider":x["provider"],"url":x["url"]} for x in r["searches"]]}
    def mod_games(self,game):
        from . import modsearch
        return modsearch.games(game,installed=True,allow_network=True)
    def mod_options(self,source,game,kind="mod"):
        from . import modsearch
        return modsearch.options(source,game,kind,allow_network=True)
    def mod_find(self,game,request,project=None,linked=None):
        from . import mod_scout,modsearch
        r=modsearch.search(request,allow_network=True);kept=self._searches()
        if request.get("page",1)==1:kept.note(game,request)
        # Searches in a browser are links and no results.
        if project and linked and (inv:=modinventory.known(self.projects.root(project),linked)):r["results"]=[{**m,"have":modinventory.state(inv,{"id":f"{m['provider']}:{m['id']}","title":m["title"],"version":m["version"]},request["sources"].get("nexus"))} for m in r["results"]]
        links=mod_scout.search_plan(game,request.get("text") or "mods",version=request.get("game_version"))["searches"]
        return {**r,"read":bool(project and linked and inv),"browser":[{"provider":x["provider"],"url":x["url"]} for x in links],"owned":[x for x in kept.read()["owned"] if x in {f"{m['provider']}:{m['id']}" for m in r["results"]}]}
    def mod_picture(self,url,large=False):
        from . import modsearch
        return modsearch.image(url,1100 if large else 320)
    def mod_details(self,found):
        from . import moddetails
        return moddetails.details(found["provider"],found["url"],found.get("id"),found.get("game"))
    def _searches(self):
        from . import modsearch
        return modsearch.Saved(self.projects.path.parent)
    def mod_saved(self):return self._searches().read()
    def mod_keep(self,title,game,request):return self._searches().add(title,game,request)
    def mod_drop(self,search):return self._searches().remove(search)
    def mod_history(self,keep):return self._searches().history(keep)
    def mod_own(self,mod,owned):self._searches().own(mod,owned);return {}
    def mod_versions(self,url,version=None,loader=None):
        from . import mod_scout
        return mod_scout.versions(url,game_version=version,loader=loader,allow_network=True)

    # -- files of found mods, and the library of a project, see modlibrary.py
    def mod_files(self,found):return modlibrary.files(found["provider"],found["url"],found.get("id"),found.get("game"))
    def mod_download(self,project,found,file):return self.downloads.start(self.projects.root(project),project,found,file)
    def mod_download_state(self):return self.downloads.state()
    def mod_download_stop(self):return self.downloads.stop()
    def library_list(self,project):return modlibrary.listing(self.projects.root(project))
    def library_attach(self,project,found,path):return modlibrary.attach(self.projects.root(project),found,path)
    def library_note(self,project,mod,text):modlibrary.note(self.projects.root(project),mod,text);return {}
    def library_forget(self,project,mod):return modlibrary.forget(self.projects.root(project),mod)
    def library_updates(self,project,mods=None):return modlibrary.updates(self.projects.root(project),mods)
    def library_export(self,project,folder,with_files=True):return self.downloads.export(self.projects.root(project),project,folder,with_files)
    def library_import(self,project,path):return self.downloads.bring_in(self.projects.root(project),project,path)

    # -- mods in the folder of a linked game, see modinstall.py
    def install_plan(self,project,game,file,way=None,into=None):return {k:v for k,v in modinstall.plan(self.projects.root(project),game,file,way,into).items() if k!="_rows"}
    def install_apply(self,project,game,file,code,way=None,into=None):
        root=self.projects.root(project);p=modinstall.plan(root,game,file,way,into);d=self.downloads
        if p["code"]!=code:raise ValueError("The list changed since it was approved. Look at it again")
        def work(tell):
            r=modinstall.apply(root,game,file,code,way,into,authorized=True,stop=d.end.is_set,tell=tell,count=d._count);self._index_again(root,game);return r
        return d._start("install",work,project=project,game=game,title=p["title"],name=p["name"],step=None,bytes_total=2*p["bytes"]+p["backup_bytes"],bytes_done=0)
    def _index_again(self,root,game):
        try:self.games.start(root,game)
        except (ValueError,OSError):pass  # the person can do it on the page
    def install_list(self,project,game=None):return modinstall.listing(self.projects.root(project),game)
    def install_check(self,project,install):return modinstall.check(self.projects.root(project),install)
    def install_undo(self,project,install,changed="keep"):
        root=self.projects.root(project);r=modinstall.load(root,install);d=self.downloads
        def work(tell):x=modinstall.undo(root,install,changed,authorized=True,tell=tell,count=d._count);self._index_again(root,r["game"]);return x
        return d._start("undo",work,project=project,game=r["game"],title=r["game_title"],name=r["title"],step=None,bytes_total=sum(x["size"] for x in r["rows"]),bytes_done=0)
    def install_forget(self,project,install):return modinstall.forget(self.projects.root(project),install,authorized=True)

    # -- what is wrong with a mod, before and after a repair, see modrepair.py
    def repair_list(self,project):return modrepair.listing(self.projects.root(project))
    def repair_show(self,project,repair):return modrepair.show(self.projects.root(project),repair)
    def repair_start(self,project,game,file=None,install=None):return modrepair.start(self.projects.root(project),game,file=file,install=install)
    def repair_again(self,project,repair,file=None,install=None):return modrepair.again(self.projects.root(project),repair,file=file,install=install)
    def repair_work(self,project,repair,work):return modrepair.work(self.projects.root(project),repair,work)
    def repair_frames(self,project,repair,before,after):return modrepair.frames(self.projects.root(project),repair,before,after)
    def repair_forget(self,project,repair):return modrepair.forget(self.projects.root(project),repair,authorized=True)

    # -- the workshop: a mod from the wish to the result, see workshop.py
    # -- installed games. They stay where they are; a project only knows them.
    def game_installed(self):
        from . import gamefind
        r=gamefind.installed(authorized=True);return r
    def game_link(self,project,path):return self.games.link(self.projects.root(project),path,authorized=True)
    def game_list(self,project):return self.games.list(self.projects.root(project))
    def game_show(self,project,game):return self.games.show(self.projects.root(project),game)
    def game_set(self,project,game,title=None,version=None,seen=False):return self.games.set(self.projects.root(project),game,title=title,own_version=version,seen=seen)
    def game_again(self,project,game):return self.games.again(self.projects.root(project),game)
    def game_index(self,project,game):return self.games.start(self.projects.root(project),game)
    def game_index_stop(self,project,game):return self.games.stop(self.projects.root(project),game)
    def game_unlink(self,project,game):return self.games.unlink(self.projects.root(project),game)
    def game_files(self,project,game,text=None,kind=None,limit=50,offset=0):return self.games.files(self.projects.root(project),game,text,kind,limit,offset)
    def game_mods(self,project,game):return {"inventory":modinventory.known(self.projects.root(project),game)}
    def game_mods_read(self,project,game,folder=None,profile=None,forget=False):return {"inventory":modinventory.read(self.projects.root(project),game,folder=folder,profile=profile,forget=forget,authorized=True)}
    def game_mods_start(self,project,game):return modinventory.starts(self.projects.root(project),game,authorized=True)
    def game_modernize(self,project,game):
        from . import modernize
        return modernize.advice(self.projects.root(project),game)
    def game_wanted(self,project,game,areas=None):return games.wanted(self.projects.root(project),game,areas or [])
    def game_take(self,project,game,names):
        with self.write:return games.take(self.projects.root(project),game,names,authorized=True)
    def _found(self,root,work,mod):
        d=self.workshop.show(root,work);f=next((f for f in (d["research"] or {"found":[]})["found"] if f["id"]==mod),None)
        if f is None:raise ValueError("Unknown mod")
        return f
    def compat_check(self,project,game,file=None,work=None,mod=None):
        from . import compat
        root=self.projects.root(project);return compat.check(root,game,file=file,found=self._found(root,work,mod) if work and mod else None)
    def compat_record(self,project,game,result,note="",file=None,work=None,mod=None):
        from . import compat
        root=self.projects.root(project);return compat.record(root,game,result,note,file=file,found=self._found(root,work,mod) if work and mod else None)
    def folder_survey(self,folder):
        from . import survey
        return survey.folder(folder,authorized=True)
    def folder_import(self,project,folder,names):
        with self.write:return workshop.bring(self.projects.root(project),folder,names,authorized=True)
    def file_facts(self,project,file):
        from . import survey
        row,p=self._artifact(self.projects.root(project),file);r,inside=survey.facts(p,p.name)
        return {"file":file,"name":p.name,**r,**survey.markers(inside or [p.name]),"names":inside[:300]}
    def work_list(self,project):return self.workshop.list(self.projects.root(project))
    def work_library(self):
        """Works and finished packages of all projects that are open here, and the mods that the person marked as installed."""
        works=[];made=[];problems=[]
        for x in self.projects.rows():
            try:
                root=self.projects.root(x["id"]);title=projects.status(root)["title"];more={"project":x["id"],"project_title":title}
                works+=[{**w,**more} for w in self.workshop.list(root)["works"]];made+=[{**p,**more} for p in packages.listing(root)["packages"]]
            except (ValueError,OSError,KeyError,TypeError) as e:problems.append({"project":x["id"],"problem":str(e)[:300]})
        works.sort(key=lambda w:-w["updated"]);return {"works":works[:300],"packages":made[:300],"installed":self._searches().read()["owned"],"problems":problems}
    def work_show(self,project,work):return self.workshop.show(self.projects.root(project),work)
    def work_create(self,project,kind,fields):return self.workshop.create(self.projects.root(project),kind,fields,authorized=True)
    def work_update(self,project,work,fields):return self.workshop.update(self.projects.root(project),work,fields)
    def work_start(self,project,work,network):return self.workshop.start(self.projects.root(project),work,network=network)
    def work_stop(self,project,work):return self.workshop.stop(self.projects.root(project),work)
    def work_review(self,project,work,mod,record):return self.workshop.review(self.projects.root(project),work,mod,record)
    def work_plan(self,project,work,choice,uses=None,template=None):return self.workshop.plan(self.projects.root(project),work,choice,uses or [],template,self.tools())
    def work_outline(self,project,work,sections=None):return self.workshop.outline(self.projects.root(project),work,sections)
    def work_templates(self,project,game=None):return workshop.templates(self.projects.root(project),game)
    def work_approve(self,project,work,plan,steps):return self.workshop.approve(self.projects.root(project),work,plan,steps)
    def work_run(self,project,work,step,approve=None):
        with self.write:return self.workshop.run(self.projects.root(project),work,step,approve)
    def work_carry(self,project,work):return self.workshop.carry(self.projects.root(project),work)
    def work_halt(self,project,work):return self.workshop.halt(self.projects.root(project),work)
    def work_include(self,project,work,search,result):return self.workshop.include(self.projects.root(project),work,search,result)
    def work_built(self,project,work,job):return self.workshop.built(self.projects.root(project),work,job)
    def work_frames(self,project,work,before,after):return self.workshop.frames(self.projects.root(project),work,before,after)
    def work_close(self,project,work):return self.workshop.close_work(self.projects.root(project),work)
    def mod_template(self,project,template,slug):
        with self.write:return workshop.template(self.projects.root(project),template,slug,authorized=True)
    def mod_build_plan(self,project,files,game=None):
        """What a build of this C# source would use, and why it cannot start yet. Nothing is changed."""
        from . import modbuild
        return modbuild.plan(self.projects.root(project),files,game,self.tools())
    def mod_build(self,project,files,game=None,title=None,approve=None):
        from . import modbuild
        with self.write:return modbuild.start(self.projects.root(project),files,game=game,name=title,approve=approve,authorized=True)
    def archive_open(self,project,file):
        """A 7z or RAR package as a ZIP in the project. Long work, so it does not hold the lock for changes; each file has its own name."""
        from concurrent.futures import Future
        from . import archives
        root=self.projects.root(project);key=(str(root),file)
        def work(f):
            try:f.set_result(archives.as_zip(root,file,authorized=True))
            except Exception as e:f.set_exception(e)
        with self.opening_lock:
            f=self.opening.get(key)
            if f is None:f=self.opening[key]=Future();threading.Thread(target=work,args=(f,),daemon=True).start()
        # The window waits two minutes for an answer. A large package takes longer, so it asks again.
        try:r=f.result(45)
        except TimeoutError:
            if not f.done():return {"status":"opening"}
            r=None
        except Exception:
            with self.opening_lock:self.opening.pop(key,None)
            raise
        with self.opening_lock:self.opening.pop(key,None)
        return r or f.result()
    def mod_compare(self,project,files,winners=None):
        from . import modcheck
        return modcheck.compare(self.projects.root(project),files,winners,authorized=True)
    def mod_rehearse(self,project,files,winners=None):
        from . import modcheck
        return modcheck.rehearse(self.projects.root(project),files,winners,authorized=True)
    def mod_trials(self,project):
        from . import modcheck
        return modcheck.trials(self.projects.root(project))
    def mod_trial_export(self,project,trial,folder):
        from . import modcheck
        return modcheck.export(self.projects.root(project),trial,folder,authorized=True)

    # -- agents: Claude Code, Codex and Antigravity with the sign-in of the person, see docs/AGENTS_STUDIO.md
    def _account(self,p,again):
        """What the program says, or why it cannot be used. Asking takes a moment, so the answer is kept for a minute."""
        old=self.accounts.get(p["id"]);before=self.chats.profiles.mark(p["id"]);who=None
        if old and not again and time.monotonic()-old[0]<60 and old[3]==before:return {**old[1],"name":p["name"]}
        r={"id":p["id"],"provider":p["provider"],"name":p["name"],"own":p["folder"] is None,"state":"error","plan":None,"method":None,"version":None,"problem":None}
        try:r["version"]=agents.program(p["provider"])["version"];a=agents.account(p);who=a.pop("who");r.update(a)
        except agents.Unavailable as e:r.update(state=e.code if e.code in ("missing","old") else "error",problem=str(e)[:300])
        except (OSError,ValueError,subprocess.SubprocessError) as e:r["problem"]=f"{type(e).__name__}: {e}"[:300]
        self.accounts[p["id"]]=(time.monotonic(),r,who,before)  # of no use if somebody signed in or out meanwhile, in any window
        return r
    def _another(self,profile):
        """Who is signed in may be different now: nothing that is known about the account counts any more, in any window. First the mark, then the numbers."""
        self.chats.profiles.new_mark(profile);self.accounts.pop(profile,None);self.usage_no.pop(profile,None)
        try:self.chats.usage.drop(profile)
        except (OSError,ValueError):pass  # the numbers also carry who they belong to
    def _give_back(self,profile,held):
        """The mark is new before the change, for who asks later, and after it, for who asked meanwhile."""
        try:self._another(profile)
        finally:self.chats.profiles.release(held)
    def _end_login(self,profile):
        x=self.logins.get(profile)
        if x is None:return
        x.cancel()
        if not x.done.wait(15):raise ValueError("The sign-in did not stop yet. Try again")
        self.logins.pop(profile,None)
    def agent_list(self,again=False):
        rows=self.chats.profiles.list()
        with ThreadPoolExecutor(4) as pool:found=list(pool.map(lambda p:self._account(p,again),rows))
        return {"accounts":[{**r,"login":self.logins[r["id"]].state if r["id"] in self.logins else None} for r in found]}
    def agent_add(self,provider,title):r=self.chats.profiles.add(provider,title);return {"id":r["id"]}
    def agent_forget(self,profile):
        with self.changing:
            self._end_login(profile);held=self.chats.profiles.for_change(profile)
            try:self._another(profile);return self.chats.profiles.forget(profile)
            finally:self._give_back(profile,held)
    def agent_logout(self,profile):
        """In the program itself. For its own account, the program is also signed out outside of the Studio. A sign-in that waits is ended first."""
        with self.changing:
            self._end_login(profile);held=self.chats.profiles.for_change(profile)
            try:self._another(profile);r=agents.logout(self.chats.profiles.get(profile));r.pop("who");return r
            finally:self._give_back(profile,held)
    def agent_usage(self,profile,ask=False):
        """Official numbers with their time, source and worth, only of who is signed in now. ask=true asks the program with its documented question, at most once a minute. That never calls a model."""
        return quota.told(self._agent_usage(profile,ask))
    def _agent_usage(self,profile,ask):
        p=self.chats.profiles.get(profile);before=self.chats.profiles.mark(profile)
        def same():
            if self.chats.profiles.mark(profile)!=before:raise ValueError("Somebody signed in or out meanwhile. Ask again")
        problem=None;kept=self.chats.usage.read().get(profile) or {}
        if ask and self.usage_ok.get(profile)==(before,kept.get("who")) and kept.get("source") in ("account/rateLimits/read",agents.USAGE_ASK) and 0<=time.time()-(kept.get("observed_at") or 0)<60:ask=False
        r=None
        if ask and p["provider"]=="codex":r=agents.usage(p)
        elif p["provider"]!="claude":pass  # Antigravity tells no numbers over the interface that is used here
        elif ask and self.usage_no.get(profile,0)<time.monotonic():
            try:r=agents.claude_usage(p)
            except agents.Unavailable as e:
                if e.code!="old":raise
                problem="old"
            except (OSError,ValueError) as e:
                problem="failed";self.usage_no[profile]=float("inf") if "with a model" in str(e) else time.monotonic()+300
                diagnostics.log("warning","agents.limits_unknown",str(e)[:300],part="agents")
            same()
        elif ask:problem="failed"
        if r:
            who=r.pop("who");r["windows"]=[{**w,"observed_at":r["observed_at"],"source":r["source"]} for w in r["windows"]]
            # With a sign-in or sign-out in any window, either it is seen here, or it removes what is kept here.
            try:self.chats.usage.keep(profile,who,{k:r[k] for k in ("windows","plan","reached","observed_at","source","credits") if k in r},same);self.usage_ok[profile]=(before,who)
            except (OSError,ValueError):pass
            same();return agents.current(r)
        state=self._account(p,False)["state"];x=self.accounts.get(profile)
        if x and self.chats.usage.read().get(profile,{}).get("who",x[2])!=x[2]:state=self._account(p,True)["state"];x=self.accounts.get(profile)  # an answer saw somebody else: ask again
        seen=self.chats.usage.get(profile,x[2]) if x and state=="subscription" else None;same()
        r=agents.usage({**p,"provider":"claude"},seen);return agents.current({**r,"source":(seen or {}).get("source") or r["source"],"problem":problem,"provider":p["provider"],"page":agents.USAGE_PAGE[p["provider"]]})
    def agent_rename(self,profile,title):r=self.chats.profiles.rename(profile,title);return {"id":r["id"],"name":r["name"]}
    def agent_marks(self):
        """For a page that is open: what it shows about an account is old when its mark is another one. No program is asked."""
        rows=self.chats.profiles.list();return {"marks":{p["id"]:self.chats.profiles.mark(p["id"]) for p in rows},"names":{p["id"]:p["name"] for p in rows}}
    def agent_options(self,profile):
        """What the program lists for this account. The list is kept for ten minutes, and never after somebody else signed in."""
        old=self.options.get(profile);p=self.chats.profiles.get(profile);mark=self.chats.profiles.mark(profile)
        if old and time.monotonic()-old[0]<600 and old[1]==mark:return old[2]
        r={**agents.options(p),"at":int(time.time())};self.options[profile]=(time.monotonic(),mark,r);return r
    def agent_advise(self,profile,goal,roles,files=0):
        """Which model and effort fit this wish. Nothing is changed and no model is asked."""
        from . import modeladvice
        _,size,_,asks=teams.measure(goal,files);return {**modeladvice.advise(self.chats.profiles.get(profile)["provider"],self.agent_options(profile),roles,size,asks),"size":size,"asks":asks}
    def offered(self,profile,model,effort):
        """Refuse a chosen model or effort that the program does not list for the account. Without a list the program itself answers."""
        from . import modeladvice
        if not model and not effort:return
        try:r=self.agent_options(profile)
        except (agents.Unavailable,OSError,subprocess.SubprocessError):return
        if why:=modeladvice.refused(r,model,effort):self.options.pop(profile,None);raise ValueError(why)
    def agent_login(self,profile):
        """The provider's own page opens in the browser. The answer goes to the provider's program."""
        import webbrowser
        p=self.chats.profiles.get(profile)
        with self.changing:
            old=self.logins.get(profile)
            if old and old.state=="waiting":return {"state":"waiting"}
            self._end_login(profile);held=self.chats.profiles.for_change(profile)
            def show(url):
                if not webbrowser.open(url):raise ValueError("No browser could be opened")
            def over():self._give_back(profile,held)
            try:self._another(profile);self.logins[profile]=agents.Login(p,show,over)
            except BaseException:over();raise
            return {"state":"waiting"}
    def agent_login_state(self,profile):
        x=self.logins.get(profile)
        if x is None:return {"state":None,"error":None}
        return {"state":x.state,"error":x.error}
    def agent_login_cancel(self,profile):
        if profile in self.logins:self.logins[profile].cancel()
        return self.agent_login_state(profile)

    # -- conversations
    def chat_list(self,project):return self.chats.list(self.projects.root(project))
    def chat_show(self,project,chat,since=None,before=None,rev=None,wait=0):return self.chats.show(self.projects.root(project),chat,since,before,rev,wait)
    def chat_create(self,project,profile,settings=None,before=None):return self.chats.create(self.projects.root(project),profile,self._outside(project,settings or {}),before)
    @staticmethod
    def _outside(project,settings):
        """A conversation of no project has no index of programs and no queue, whatever is asked."""
        return settings if project!=GENERAL or settings is None else {**settings,"engine":False,"jobs":[]}
    def chat_tokens(self,project):root=self.projects.root(project);return self.chats.tokens(root,self._tasks_of(root))
    def chat_tokens_forget(self,project):return self.chats.tokens_forget(self.projects.root(project),authorized=True)
    def chat_tokens_export(self,project,folder):root=self.projects.root(project);self.chat_tokens(project);return usagelog.export(root,folder,time.strftime("consumo-%Y-%m-%d"),authorized=True)
    def _tasks_of(self,root):
        """Which conversation belongs to which task: (ID, kind, title, conversations)."""
        tasks=[]
        for t in self.teams.list(root)["teams"]:tasks.append((t["id"],"team",t["title"],self.teams.chats_of(root,t["id"])))
        for w in self.workshop.list(root)["works"]:
            if c:=self.workshop._load(root,w["id"]).get("chat"):tasks.append((w["id"],"work",w["name"],[c]))
        return tasks
    def chat_update(self,project,chat,title=None,archived=None,settings=None,profile=None):return self.chats.update(self.projects.root(project),chat,title,archived,self._outside(project,settings),profile)
    def chat_search(self,project,text):return self.chats.search(self.projects.root(project),text)
    def chat_archive(self,project,chats,archived):return self.chats.archive(self.projects.root(project),chats,archived)
    def chat_remove_plan(self,project,chats):root=self.projects.root(project);return self.chats.remove_plan(root,chats,self.teams.holding(root))
    def chat_remove(self,project,chats,approve):root=self.projects.root(project);return self.chats.remove(root,chats,approve,self.teams.holding(root),tasks={m:i for i,_,_,v in self._tasks_of(root) for m in v},authorized=True)
    def chat_consent(self,project,provider,allow):return self.chats.allow(self.projects.root(project),provider,allow)
    def chat_send(self,project,chat,text,files=None,only=None):return self.chats.send(self.projects.root(project),chat,text,files or [],only=only)
    def chat_answer(self,project,chat,question,allow,rest=False):return self.chats.answer(self.projects.root(project),chat,question,allow,rest)
    def chat_stop(self,project,chat):return self.chats.stop(self.projects.root(project),chat)
    def chat_files(self,project,chat):return self.chats.files(self.projects.root(project),chat)
    def chat_keep(self,project,chat,path):
        with self.write:return self.chats.keep(self.projects.root(project),chat,path)

    # -- workers
    def worker_list(self):
        out=[]
        for x in self.projects.rows():
            try:
                root=self.projects.root(x["id"]);title=projects.status(root)["title"];running=worker_running(root);start=last_start(root);does=worker_state(root,running)
                known=[]
                # A worker has a new name in each start, so one computer leaves many records. They are one line here, with the newest facts.
                for w in jobs.Queue(root).workers():
                    seen=max(0,time.time()-w["seen"]);row={"id":w["id"],"location":w["location"],"seen_seconds":round(seen),"recent":seen<=jobs.SEEN,"starts":1,**{k:w["caps"].get(k) for k in ("engine","os","python","cpus","ram_bytes","tools","packages")},"gpus":[g["name"] for g in w["caps"].get("gpus",[])]}
                    same=next((k for k in known if all(k[x]==row[x] for x in ("location","os","cpus","gpus")) and abs((k["ram_bytes"] or 0)-(row["ram_bytes"] or 0))<2**30),None)
                    if same:same["starts"]+=1
                    else:known.append(row)
                out.append({"project":x["id"],"title":title,"mode":flow.settings(root)["mode"],"running":running,"does":does,"history":known,"start":start})
            except (ValueError,OSError,KeyError) as e:out.append({"project":x["id"],"title":Path(x["root"]).name,"running":False,"history":[],"problem":str(e)[:300]})
        return {"projects":out}
    def worker_forget(self,project):
        with self.write:return {"forgotten":jobs.Queue(self.projects.root(project)).forget_workers()}
    def worker_start(self,project):
        with self.write:return start_worker(self.projects.root(project))

    # -- several agents on one task, and what all of them should know
    def team_list(self,project):return self.teams.list(self.projects.root(project))
    def team_show(self,project,team):return self.teams.show(self.projects.root(project),team)
    def team_create(self,project,goal,members,files=None,mode="assisted",rounds=3,minutes=60,jobs=None,steps=None,web="ask",compile=None,prove="ask",models=None,tokens=None):
        for r,x in (models or {}).items():
            if r in members:self.offered(members[r],x.get("model"),x.get("effort"))
        return self.teams.create(self.projects.root(project),goal,members,files=files or [],mode=mode,rounds=rounds,minutes=minutes,jobs=jobs or [],steps=steps or [],web=web,compile=compile,prove=prove,models=models,tokens=tokens)
    def team_propose(self,project,goal,files=None):
        root=self.projects.root(project);v=[a for a in self.agent_list()["accounts"] if a["state"]=="subscription"];return {**self.teams.propose(root,goal,files or [],v),"accounts":len(v)}
    def team_prove(self,project,team,answer):return self.teams.prove(self.projects.root(project),team,answer)
    def team_without(self,project,team,role):return self.teams.without(self.projects.root(project),team,role)
    def team_model(self,project,team,role,model=None,effort=None):
        root=self.projects.root(project);self.offered(self.teams.show(root,team)["team"]["members"].get(role),model,effort);return self.teams.model(root,team,role,model,effort)
    def team_rename(self,project,team,title):return self.teams.rename(self.projects.root(project),team,title)
    def team_compile(self,project,team,game=None):return self.teams.compile(self.projects.root(project),team,game)
    def team_start(self,project,team,rounds=0,minutes=0,anyway=False,tokens=0):return self.teams.start(self.projects.root(project),team,rounds=rounds,minutes=minutes,tokens=tokens,anyway=anyway)
    def team_pause(self,project,team):return self.teams.pause(self.projects.root(project),team)
    def team_hand(self,project,team,profile,step=0,text=""):return self.teams.hand(self.projects.root(project),team,profile,step,text)
    def team_add(self,project,team,title,check="",after=None,parts=None):return self.teams.add(self.projects.root(project),team,title,check,after or [],parts or [])
    def team_step(self,project,team,step,what,text=""):return self.teams.step(self.projects.root(project),team,step,what,text)
    def team_join(self,project,team,together):return self.teams.join(self.projects.root(project),team,together)
    def team_checkpoint(self,project,team,title=""):return self.teams.checkpoint(self.projects.root(project),team,title)
    def team_checkpoints(self,project,team):return self.teams.checkpoints(self.projects.root(project),team)
    def team_verify(self,project,team,checkpoint):return self.teams.verify(self.projects.root(project),team,checkpoint)
    def team_forget(self,project,team,checkpoint):return self.teams.forget(self.projects.root(project),team,checkpoint)
    def team_restore(self,project,team,checkpoint):return self.teams.restore(self.projects.root(project),team,checkpoint)
    def team_recover(self,project,team):return self.teams.recover(self.projects.root(project),team)
    def team_compare(self,project,team,before,after="now"):return self.teams.compare(self.projects.root(project),team,before,after)
    def team_diff(self,project,team,before,after,path,whole=None):return self.teams.diff(self.projects.root(project),team,before,after,path,whole)
    def agent_alerts(self):return quota.settings(self.chats.usage.base)
    def agent_alert_set(self,warn=None,stop=None):return quota.change(self.chats.usage.base,warn,stop)
    def team_stop(self,project,team):return self.teams.stop(self.projects.root(project),team)
    def team_plan(self,project,team,agree,text=""):return self.teams.plan(self.projects.root(project),team,agree,text)
    def team_change(self,project,team,text):return self.teams.change(self.projects.root(project),team,text)
    def team_member(self,project,team,role,profile):return self.teams.member(self.projects.root(project),team,role,profile)
    def team_accept(self,project,team):
        with self.write:return self.teams.accept(self.projects.root(project),team)
    # -- put away and delete what is over
    def _tidy(self):return tidy.Tidy(self.chats,self.teams,self.workshop)
    def tidy_archive(self,project,items,archived):return self._tidy().archive(self.projects.root(project),items,archived)
    def tidy_plan(self,project,items,chats=False,written=False):return self._tidy().plan(self.projects.root(project),items,chats,written)
    def tidy_remove(self,project,items,approve,chats=False,written=False):
        root=self.projects.root(project)
        with self.write:return self._tidy().remove(root,items,approve,chats,written,tasks=self._tasks_of(root),authorized=True)
    def job_clear_plan(self,project,jobs_,results=False):return self._tidy().jobs_plan(self.projects.root(project),jobs_,results)
    def job_clear(self,project,jobs_,approve,results=False):
        with self.write:return self._tidy().jobs_clear(self.projects.root(project),jobs_,approve,results,authorized=True)
    def team_finish(self,project,team):return self.teams.finish(self.projects.root(project),team)
    def note_list(self,project):return notes.show(self.projects.root(project))
    def note_ask(self,project,text):return localask.answer(self.projects.root(project),text)
    def note_add(self,project,kind,text,entry=None,binary=None,run=None):root=self.projects.root(project);return guide.note(root,kind,text,entry,binary,run) if entry else notes.add(root,kind,text)
    def note_decide(self,project,note,state):return notes.decide(self.projects.root(project),note,state)

    # -- a temporary worker in the owner's Google Cloud project
    def cloud_status(self,project,online=False):
        root=self.projects.root(project);log=home()/"cloud.log";busy=cloud.working()
        return {**cloud.status(root,online=online and not busy),"busy":busy,"log":log.read_text(encoding="utf-8",errors="replace")[-3000:] if log.is_file() and not is_link(log) else ""}
    def cloud_ready(self,project,cloud_project=None,machine="e2-standard-2",online=False):return cloud.ready(self.projects.root(project),cloud_project,machine,ask=online)
    def cloud_plan(self,project,cloud_project,machine,hours):return cloud.plan(self.projects.root(project),cloud_project,cloud.newest(),machine,hours)
    def cloud_create(self,project,cloud_project,commit,machine,hours,approve):return self._cloud("create",self.projects.root(project),{"cloud":cloud_project,"commit":commit,"machine":machine,"hours":hours,"disk":30,"zone":"us-central1-a"},approve)
    def cloud_limit(self,usd):return cloud.limit(usd)
    def cloud_remove_plan(self,project):return cloud.remove(self.projects.root(project),authorized=True)
    def cloud_remove(self,project,approve):return self._cloud("remove",self.projects.root(project),{},approve)
    def _cloud(self,what,root,want,approve):
        with self.write:
            if cloud.working():return {"status":"running"}
            home().mkdir(parents=True,exist_ok=True);_detached(["--cloud",what,str(root),json.dumps(want),approve],home()/"cloud.log",cloud.working,"cloud command");return {"status":"started"}

    # -- setup
    def setup_plan(self,ghidra,upscale):
        """What the setup would download, from where, with sizes. Nothing is changed."""
        p=subprocess.run(needs.setup_command(ghidra=ghidra,upscale=upscale),stdin=subprocess.DEVNULL,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=60)
        if p.returncode:raise ValueError(p.stderr.strip()[-500:] or "The setup cannot run here")
        return {"folder":str(home()),"text":p.stdout[-5000:]}
    def setup_start(self,ghidra,upscale):
        with self.write:
            if setup_running():return {"status":"running"}
            home().mkdir(parents=True,exist_ok=True)
            _detached(["--setup","ghidra" if ghidra else "no-ghidra",upscale],home()/"setup.log",setup_running,"setup");return {"status":"started"}
    def tools_plan(self,task=None,device=None,parts=None,again=False):
        """What a task or a choice of tools needs, what is there and what would be downloaded. Nothing is changed. again: to repair or renew."""
        return needs.plan(task,self.tools(again=True),device=device,parts=parts,again=again)
    def tools_areas(self,goal):return {"areas":[{"area":a,"word":w} for a,w in choice.areas(goal).items()]}
    def tools_choose(self,project,goal,files=None):return choice.look(self.projects.root(project),goal,files=files,caps=self.tools())
    def tools_check(self,task,device=None):caps=self.tools(again=True);return needs.check(task,caps,needs.plan(task,caps,device=device))
    def tools_registry(self):
        """Every outside tool: what this program does with it, license, version, and the newest proof that it works here."""
        return registry.look(self.tools(),[(x["id"],x["root"]) for x in self.projects.rows() if Path(x["root"]).is_dir()])
    def tools_try(self,tool):
        if setup_running():raise ValueError("The setup is running")
        return registry.check(tool,self.tools(again=True),authorized=True)
    def tools_environments(self):return {"environments":needs.environments(),"own":needs.chosen() is None}
    def tools_use(self,folder=None):
        if setup_running():raise ValueError("The setup is running")
        r=needs.use(folder,authorized=True);self.tools(probe="torch" in r["packages"],again=True);return r
    def tools_install(self,approve,task=None,device=None,parts=None,again=False):
        """The separate process makes the plan again and stops if it is not the approved one."""
        with self.write:
            if setup_running():return {"status":"running"}
            if needs.plan(task,self.tools(again=True),device=device,parts=parts,again=again)["code"]!=approve:raise ValueError("The list changed or was not approved. Look at the plan again")
            if again:self._tools_free(parts)
            home().mkdir(parents=True,exist_ok=True)
            _detached(["--install",json.dumps({"task":task,"device":device,"parts":parts,"again":again}),approve],home()/"setup.log",setup_running,"setup");return {"status":"started"}
    def tools_installed(self):
        """What ReverseForge itself put on this computer, with real sizes."""
        return needs.installed()
    def _tools_free(self,ids):
        """A program is not taken away from under a job, and a Python environment not from under a worker."""
        for x in self.projects.rows():
            try:root=self.projects.root(x["id"]);on=worker_running(root);busy=on and jobs.Queue(root).list("running")
            except (OSError,ValueError,KeyError):continue
            if busy:raise ValueError("A job is running on this computer. Wait until it has ended, or stop it")
            if on and {"venv","torch"}&set(ids):raise ValueError("A worker still uses this Python environment. It ends by itself after ten minutes without work")
    def tools_remove_plan(self,ids):return needs.remove_plan(ids,self.tools(again=True))
    def tools_remove(self,ids,approve):
        """Only what ReverseForge installed, and only what the approved list names. The separate process looks again."""
        with self.write:
            if setup_running():return {"status":"running"}
            if needs.remove_plan(ids,self.tools(again=True))["code"]!=approve:raise ValueError("The list changed or was not approved. Look at the plan again")
            self._tools_free(ids);_detached(["--uninstall",json.dumps(ids),approve],home()/"setup.log",setup_running,"setup");return {"status":"started"}
    def tools_place(self,tool,folder=None):
        """Use a program that the person already has in a folder of its own. Without a folder, forget it again."""
        if setup_running():raise ValueError("The setup is running")
        r=needs.show(tool,folder,authorized=True);self.tools(again=True);return r
    def tools_open(self):
        p=home()/"tools";p=p if p.is_dir() else home()
        if not p.is_dir():raise ValueError("Nothing was installed yet")
        filecare.show(p,False);return {"path":str(p)}
    def setup_stop(self):
        """What was already downloaded stays for the next try. A program that is only half there never gets its name."""
        if not setup_running():return {"status":"not_running"}
        (home()/needs.STOP).write_text("stop",encoding="ascii",newline="\n");return {"status":"stopping"}
    def agent_setup_plan(self,provider):return agentsetup.plan(provider)
    def agent_setup(self,provider,approve):
        """The separate process looks again and stops if it is not what was approved."""
        with self.write:
            if setup_running():return {"status":"running"}
            home().mkdir(parents=True,exist_ok=True);_detached(["--agent",provider,approve],home()/"setup.log",setup_running,"setup");return {"status":"started"}
    def setup_since(self):
        """When the setup that runs now began, or None."""
        return int((home()/SETUP_LOCK).stat().st_mtime) if setup_running() else None
    def activity_now(self):return self.activity.now()
    # -- a newer Studio
    def updates_overview(self):return {**updater.overview(),"download":self.fetching.state()}
    def updates_look(self):updater.look();return self.updates_overview()
    def updates_settings(self,auto=None,early=None):updater.configure(**{k:v for k,v in {"auto":auto,"early":early}.items() if v is not None});return self.updates_overview()
    def updates_get(self,sha256):return self.fetching.start(sha256)
    def updates_stop(self):return self.fetching.stop()
    def _roots(self):
        for x in self.projects.rows():
            with contextlib.suppress(OSError,ValueError,KeyError):yield self.projects.root(x["id"])
    def updates_install(self,sha256):
        """Nothing is interrupted for it: while anything works, it says no."""
        if any(r["state"] in ("working","stopping") for r in self.activity.now()["rows"]) or any(worker_running(r) and jobs.Queue(r).list("running") for r in self._roots()):raise ValueError("Something still works in the Studio. Wait until it has ended, or stop it, and install then")
        return updater.install(sha256,authorized=True,workers=lambda:any(worker_running(r) for r in self._roots()))
    def notice_list(self):
        """What ended, and for each row whether the thing itself is still there: `gone` is "project" or "target"."""
        r=self.notices.list();roots={};known={GENERAL,*(x["id"] for x in self.projects.rows())}
        def gone(x):
            p,i=x["project"],x["ref"]
            if p is None:return None
            if p not in known:return "project"
            if p not in roots:
                try:roots[p]=self.projects.root(p)
                except (OSError,ValueError,KeyError):roots[p]=None
            root=roots[p]
            if root is None:return "project"
            f={"job":lambda:jobs.Queue(root).show(i),"team":lambda:self.teams._load(root,i),"chat":lambda:self.chats._load(root,i),"work":lambda:self.workshop._load(root,i),"index":lambda:games.load(root,i),"textures":lambda:texture_sets.load(root,i)}.get(x["kind"])
            if f:
                try:f()
                except (OSError,ValueError,KeyError,TypeError):return "target"
            return None
        return {**r,"rows":[{**x,"gone":gone(x)} for x in r["rows"]]}
    def notice_add(self,label,level,ms,text=None,verdict=False,page=None,project=None):
        """An operation of the window itself. verdict: it ended, and level is what it found out, for example a test that failed."""
        now=time.time();return {"id":self.notices.add("own",level,at=now,since=now-ms/1000,project=project,ref=page,what=label,title="verdict" if verdict else None,text=text,read=level=="ok")}
    def notice_read(self,ids=None,read=True):return self.notices.read(ids,read)
    def notice_remove(self,ids=None,before=None):return self.notices.remove(ids,before)
    def setup_status(self):
        """step: how far the current tool is, only with numbers that were counted. ended: what each tool came to so far."""
        log=home()/"setup.log";text="";running=setup_running()
        if log.is_file() and not is_link(log):text=diagnostics.tail(log,2*MIB)
        text,step,ended=toolbox.read_steps(text);m=re.search(r"SETUP_ENDED (-?\d+)\s*$",text)
        result=None if running or not text and not step else "interrupted" if not m else {"0":"ok","77":"stopped"}.get(m[1],"failed")
        return {"running":running,"result":result,"log":text[-5000:],"step":step,"ended":ended,"can_stop":bool(running and step),"stopping":running and (home()/needs.STOP).exists(),"since":self.setup_since()}

    # -- diagnostics
    def diagnostics_overview(self,hours=24):
        diagnostics.looked.wait(5)  # the first page asks while the engine still looks for what ended before
        since=time.time()-hours*3600;return {**diagnostics.usage(),"settings":diagnostics.settings(),"limits":list(diagnostics.LIMITS),"parts":list(diagnostics.PARTS),"levels":list(diagnostics.LEVELS),"crashes":diagnostics.crashes()[:20],"summary":diagnostics.summary(since)}
    def diagnostics_search(self,level="INFO",part=None,project=None,task=None,op=None,text=None,hours=None,before=None,limit=100):return diagnostics.search(level=level,part=part,project=project,task=task,op=op,text=text,since=time.time()-hours*3600 if hours else None,before=before,limit=limit)
    def diagnostics_around(self,ref):return diagnostics.around(ref)
    def diagnostics_crash(self,crash):
        r=next((r for r in diagnostics.crashes(True) if r["id"]==crash),None)
        if r is None:raise NotFound("This report is not here any more")
        return r
    def diagnostics_change(self,limit_mb=None,level=None,minutes=None):return diagnostics.change(limit_mb=limit_mb,level=level,minutes=minutes)
    @staticmethod
    def _chosen(level,part,project,op,text,hours,older):return {"level":level,"part":part,"project":project,"op":op,"text":text,"since":time.time()-hours*3600 if hours else None,"older":older*3600 if older else None}
    def diagnostics_clear_plan(self,level="TRACE",part=None,project=None,op=None,text=None,hours=None,older=None):return diagnostics.clear_plan(**self._chosen(level,part,project,op,text,hours,older))
    def diagnostics_clear(self,until,level="TRACE",part=None,project=None,op=None,text=None,hours=None,older=None):return diagnostics.clear(until=until,**self._chosen(level,part,project,op,text,hours,older))
    def diagnostics_seen(self):diagnostics.seen();return {"status":"seen"}
    def diagnostics_open(self):p=diagnostics.folder();p.mkdir(parents=True,exist_ok=True);filecare.show(p);return {"path":str(p)}
    def diagnostics_report(self,error):
        """A fault in the page of the window. A page that fails again and again must not fill the log."""
        now=time.monotonic();self.reports=[t for t in self.reports if now-t<60]
        if len(self.reports)>=30:return {"status":"too_many"}
        self.reports.append(now);diagnostics.log("ERROR","page",error.get("where"),part="window",error={k:str(error.get(k) or "") for k in ("type","text","stack")},data={"page":str(error.get("page") or "")[:40]});return {"status":"kept"}
    def diagnostics_prepare(self,ref=None,hours=24,project=None):
        """The parts of a package for the person to look at. Logs of jobs and of the worker are offered, but only chosen by the person."""
        import importlib.metadata as md
        import platform
        root=self.projects.root(project) if project else None;row=diagnostics.around(ref)["row"] if ref else {};extra=[];have={}
        for n in ("Pillow","numpy","torch","capstone","pefile"):
            try:have[n]=md.version(n)
            except md.PackageNotFoundError:pass
        def may(f):
            try:return f()
            except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:return f"{type(e).__name__}: {e}"
        system={"Versão do Studio e do motor":__version__,"Python":platform.python_version(),"Sistema":platform.platform(),"dependencies":{"python":have,"tools":may(lambda:self.tools())},"hardware":may(self.hardware)}
        config={"diagnostics":diagnostics.settings(),"google_drive_connected":may(lambda:self.drive()["connected"]),"worker_running":None,"project":None}
        if root:config.update(project=may(lambda:flow.settings(root)),worker_running=may(lambda:worker_running(root)));extra.append(("worker.log","Últimas linhas do worker deste projeto",diagnostics.tail(_inside(root,"private/studio-worker.log")[1],MIB),False))
        if root and re.fullmatch("J-[0-9a-f]{24}",job:=str(row.get("task"))):extra.append((f"jobs/{job}.log","Log da tarefa do erro",diagnostics.tail(jobs.folder(root,job)/"log.txt",MIB),True))
        for n,about in (("setup","Instalação de ferramentas"),("cloud","Recursos na nuvem")):extra.append((n+".log",about,diagnostics.tail(home()/(n+".log"),MIB),False))
        return diagnostics.prepare(ref=ref,hours=hours,project=project,system=system,config=config,extra=extra)
    def diagnostics_look(self,pack,part,offset=0):return diagnostics.look(pack,part,offset=offset)
    def diagnostics_save(self,pack,parts,folder):return diagnostics.save(pack,parts,folder)

    # -- knowledge
    def knowledge(self,project):
        root=self.projects.root(project);r=knowledge.overview(root);return {**r,"waiting":[x for x in knowledge.results(root) if not x["indexed"]]}
    def search(self,project,text,offset=0,kind=None,binary=None,run=None):return knowledge.find(self.projects.root(project),text,limit=30,offset=offset,kind=kind,binary=binary,run=run,runs=True)
    def browse(self,project,kind=None,offset=0,binary=None,run=None):return knowledge.browse(self.projects.root(project),limit=30,offset=offset,kind=kind,binary=binary,run=run,runs=True)
    def guide_steps(self,project,file):return guide.steps(self.projects.root(project),file,self.tools())
    def guide_look(self,project,file,goal,subject=""):return explore.look(self.projects.root(project),file,goal,subject,self.tools())
    def coverage(self,project,binary,run=None):return explore.coverage(self.projects.root(project),binary,run)
    def guide_report(self,project,file):
        with self.write:return guide.report(self.projects.root(project),file)
    def entry(self,project,id,binary=None,run=None,since=None,offset=0):return knowledge.show(self.projects.root(project),id,max_chars=20000,offset=offset,binary=binary,run=run,since=since)
    def changes(self,project,binary,since,offset=0):
        """What is not the same as in an earlier version of a program, and which notes can follow."""
        root=self.projects.root(project);r=knowledge.show(root,"changes",max_chars=6000,binary=binary,since=since,offset=offset);return r if offset else {**r,"notes":guide.carry(root,since,binary)}
    def note_carry(self,project,binary,since):return guide.carry(self.projects.root(project),since,binary,write=True)
    def gather(self,project,job=None):
        with self.write:return knowledge.gather(self.projects.root(project),job,authorized=True)

    # -- textures
    # -- a whole folder of textures
    def _ai(self):
        """Can the model run in the Python that does the jobs? The plan says so; it never goes to the classic method without a word."""
        from . import upscale
        c=self.tools();return upscale.ready(c["packages"],c["tools"])
    def texture_sets(self,project):
        root=self.projects.root(project);r=texture_sets.listing(root);return {**r,"sets":[{**x,"work":self.sets.work(root,x["id"])} for x in r["sets"]]}
    def texture_set(self,project,set):root=self.projects.root(project);return {**texture_sets.show(root,set),"work":self.sets.work(root,set),"ready":{"look":{"pillow","numpy"}<={*self.tools()["packages"]},"ai":self._ai()}}
    def texture_set_plan(self,project,set):return texture_sets.plan(self.projects.root(project),set,ai=self._ai())
    def texture_set_files(self,project,set,limit=50,offset=0,only=None,find=None,kind=None,trust=None,by=None,value=None,paths=None):return texture_runs.listed(self.projects.root(project),set,ai=self._ai(),only=only,limit=limit,offset=offset,find=find,kind=kind,trust=trust,by=by,value=value,paths=paths)
    def texture_set_methods(self,project,set,subject="color",paths=None,models=None,scale=None):return texture_runs.methods(self.projects.root(project),set,ai=self._ai(),subject=subject,paths=paths,models=models,scale=scale)
    def texture_versions(self,project):return filecare.versions(self.projects.root(project))
    def texture_set_preview(self,project,set,path,results=False):
        """A page with every method of the comparison, or the original and every ready result, on a lit surface, in the browser of the person."""
        from . import texture_trial
        p=texture_trial.of_set(self.projects.root(project),set,path,results=results);filecare.show(p,page=True);return {"path":str(p)}
    def texture_set_open(self,project,set):
        """The folder of the last copy. Only the engine knows it, so no path is taken."""
        w=self.sets.work(self.projects.root(project),set) or {}
        if w.get("phase") not in ("exported","packed") or not Path(w["folder"]).is_dir():raise ValueError("The folder of the copy is not there now")
        filecare.show(Path(w["folder"]));return {"path":w["folder"]}
    def texture_set_run(self,project,set,device,sample=False,compare=False,control=False,scale=None,paths=None,subject="color",models=None):
        """Queue what is missing in the plan. The device is a choice of the person and is never exchanged."""
        with self.write:return texture_runs.begin(self.projects.root(project),set,authorized=True,device=device,ai=self._ai(),sample=sample,compare=compare,control=control,scale=scale,paths=paths,subject=subject,models=models)
    def texture_set_compared(self,project,set):return texture_runs.compared(self.projects.root(project),set)
    def texture_set_state(self,project,set,device=None):
        c=self.tools();return {**texture_runs.state(self.projects.root(project),set,ai=self._ai(),device=device),"device":needs.device(c,"auto",True),"export":self.sets.work(self.projects.root(project),set)}
    def texture_set_pause(self,project,set):return texture_runs.pause(self.projects.root(project),set)
    def texture_set_go_on(self,project,set):return texture_runs.go_on(self.projects.root(project),set)
    def texture_set_results(self,project,set,limit=50,offset=0):return texture_runs.pairs(self.projects.root(project),set,limit=limit,offset=offset)
    def texture_set_export(self,project,set,folder):return self.sets.export(self.projects.root(project),set,folder,self._ai())
    def texture_set_add(self,project,path):
        root=self.projects.root(project)
        with self.write:r=texture_sets.add(root,path,authorized=True)
        return {**r,"scan":self.sets.start(root,r["id"])["status"]}
    def texture_set_scan(self,project,set):return self.sets.start(self.projects.root(project),set)
    def texture_set_stop(self,project,set):return self.sets.stop(self.projects.root(project),set)
    def texture_set_forget(self,project,set):return self.sets.forget(self.projects.root(project),set)
    def texture_set_decide(self,project,set,what,kind=None,trust=None,by=None,value=None,paths=None):return texture_sets.decide(self.projects.root(project),set,what,kind=kind,trust=trust,by=by,value=value,paths=paths)
    def texture_set_wish(self,project,set,text):return texture_sets.wish(self.projects.root(project),set,text)
    def texture_set_wish_take(self,project,set,text):return texture_sets.wish(self.projects.root(project),set,text,apply=True)
    def texture_set_settle(self,project,set,scale=None,method=None,format=None,off=None,model=None,tones=None,normal_model=None,maps=None,goal=None,profile=None):return texture_sets.settle(self.projects.root(project),set,scale=scale,method=method,format=format,off=off,model=model,tones=tones,normal_model=normal_model,maps=maps,goal=goal,profile=profile)
    def texture_models(self):
        from . import upscale
        m=upscale.models();return {"models":[{**{k:x[k] for k in ("id","does","for","scale","name","present","size","license","made_for","page")},**{k:x[k] for k in ("at","own","first") if k in x}} for x in m["models"]],"classes":upscale.CLASSES,"folder":m["folder"],"folders":m["folders"]}
    def texture_model_folder(self,path,away=False):
        """Use the models of a folder where they lie, or stop using them. Nothing is copied or downloaded."""
        from . import upscale
        with self.write:r=upscale.folder(path,authorized=True,away=away)
        self.tools(again=True);return r
    def texture_model_bring(self,path,license=None,scale=None,title=None):
        """One model file of the person, used where it lies."""
        from . import upscale
        with self.write:r=upscale.bring(path,authorized=True,license=license,scale=scale,name=title,stay=True)
        self.tools(again=True);return r
    def texture_profiles(self):
        from . import texture_advice,texture_profiles as t
        return {"profiles":[{"id":k,**v} for k,v in t.profiles().items()],"goals":list(texture_advice.GOALS)}
    def texture_profile_copy(self,profile,title):
        from . import texture_profiles as t
        with self.write:return t.copy(profile,title)
    def texture_profile_save(self,profile,title=None,goal=None,scale=None,models=None,maps=None,note=None):
        from . import texture_profiles as t
        with self.write:return t.edit(profile,name=title,goal=goal,scale=scale,models=models,maps=maps,note=note)
    def texture_profile_rule(self,profile,where=None,rule=None,number=None):
        """Add a rule, put one in the place of another, or with a number alone take it out."""
        from . import texture_profiles as t
        with self.write:return t.drop(profile,number) if rule is None else t.edit(profile,where=where,rule=rule,number=number)
    def texture_profile_remove(self,profile):
        from . import texture_profiles as t
        with self.write:return t.remove(profile)
    def texture_set_rule(self,project,set,where,rule=None):
        with self.write:return texture_sets.plan_rule(self.projects.root(project),set,where,rule)
    def texture_set_answers(self,project,set):
        """What the textures show, which maps they are and what they are made of, counted, with the knowledge packs there are."""
        from . import texture_kinds as t
        root=self.projects.root(project);return {**t.overview(root,set),"asks":{k:list(v) for k,v in t.ASKS.items()},"game":texture_sets.load(root,set).get("game"),"games":[{"id":k,"name":d["name"]} for k,d in t.packs().items()]}
    def texture_set_sorted(self,project,set,object=None,map=None,stuff=None,find=None,limit=50,offset=0):
        from . import texture_kinds as t
        return t.listed(self.projects.root(project),set,limit=limit,offset=offset,find=find,**{k:v for k,v in (("object",object),("map",map),("stuff",stuff)) if v is not None})
    def texture_set_correct(self,project,set,answers,paths=None,choice=None,learn=True,together=False):
        from . import texture_kinds as t
        with self.write:return t.correct(self.projects.root(project),set,answers,paths=paths,choice=choice,learn=learn,together=together)
    def texture_set_sort(self,project,set,game=None):
        from . import texture_kinds as t
        with self.write:return t.sort(self.projects.root(project),set,game=game)
    def texture_set_packs(self,project,set,by="category",scales=None,maps=None,only=None,game=None,base=None,package=None):
        from . import modpacks
        return modpacks.plan(self.projects.root(project),set,by=by,scales=scales,maps=maps,only=only,game=game,base=base,package=package,ai=self._ai())
    def texture_set_pack(self,project,set,folder,title=None,version="1.0.0",partial=False,fomod=False,by="category",scales=None,maps=None,only=None,game=None,base=None,package=None):
        """Write the packs into a new folder inside the one that the person chose."""
        from . import modpacks
        root=self.projects.root(project);name=modpacks.slug(title or texture_sets.load(root,set)["name"])
        if not name:raise ValueError("Give the mod a title with letters")
        at=Path(folder)
        if not at.is_dir():raise ValueError("Expected a real directory")
        out=next(p for i in range(1000) if not (p:=at/(f"{name}-pacotes"+(f"-{i+1}" if i else ""))).exists());return self.sets.pack(root,set,out,title=title,version=version,partial=partial,fomod=fomod,by=by,scales=scales,maps=maps,only=only,game=game,base=base,package=package,ai=self._ai())
    def texture_packs_check(self,project,set,paths,game=None):
        """ZIPs against their manifests, each other and the folder of a game. Large ones take long, so the state of the folder tells the end."""
        from . import modpacks
        return self.sets.later(self.projects.root(project),set,"check",lambda stop,say:modpacks.check(paths,game=game),"checked")
    def texture_set_room(self,project,set):return texture_runs.room(self.projects.root(project),set,ai=self._ai())
    def texture_set_clean_plan(self,project,set,what,zips=None):return texture_runs.clean(self.projects.root(project),set,what,zips=zips or ())
    def texture_set_clean(self,project,set,what,approve,zips=None):
        with self.write:return texture_runs.clean(self.projects.root(project),set,what,zips=zips or (),approve=approve,authorized=True)

def picture(path,side,region=None,channel=None):
    try:from PIL import Image
    except ImportError:raise ValueError("Pillow is not installed for this engine") from None
    with Path(path).open("rb") as f:
        try:
            try:im=Image.open(f);width,height=im.size
            except NotImplementedError:  # a DDS number Pillow does not know
                from .textureforge import _opened
                if Path(path).stat().st_size>256*1024*1024:raise ValueError("too large") from None
                f.seek(0);im=_opened(f.read());width,height=im.size
        except (OSError,ValueError,SyntaxError,NotImplementedError):raise ValueError("This image cannot be shown") from None
        if width*height>16384*16384//2:raise ValueError("This image is too large for a preview")
        mode=im.mode;form=im.format
        try:im=im.convert("RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB")
        except (OSError,ValueError,SyntaxError,NotImplementedError):raise ValueError("This image cannot be shown") from None
    if channel:
        names=dict(zip("rgba",im.split()));im=names.get(channel) or Image.new("L",im.size,255)  # no alpha means opaque
    box=(0,0,width,height)
    if region:
        x,y,w,h=region;box=(min(width-1,int(x*width)),min(height-1,int(y*height)),0,0);box=(box[0],box[1],min(width,max(box[0]+1,round((x+w)*width))),min(height,max(box[1]+1,round((y+h)*height))));im=im.crop(box)
    im.thumbnail((side,side),Image.Resampling.LANCZOS);out=io.BytesIO();im.save(out,"PNG",compress_level=1)
    return {"width":width,"height":height,"mode":mode,"format":form,"shown":list(im.size),"box":list(box),"png":base64.b64encode(out.getvalue()).decode()}

# ---- a worker that outlives the window

LOCK="private/studio-worker.lock";STARTED="private/studio-worker-start.json"

class Ended(ValueError):
    """A process that this module started was over at once, or did not come up."""
    def __init__(self,what,code,log):super().__init__(f"The {what} did not start in time" if code is None else f"The {what} ended at once: "+log[-500:]);self.code=code;self.log=log
class WorkerFailed(ValueError):pass

def last_start(root):
    """How the last start of a worker went and in which Python, or None. It stays until the next start, so that a closed message is not the end of it."""
    try:r=load_object(_inside(root,STARTED)[1],64*1024)
    except (OSError,ValueError):return None
    return r if r.get("schema_version")==1 and r.get("state") in ("starting","started","failed") else None
def _note_start(root,**row):
    p=_inside(root,STARTED)[1];p.parent.mkdir(mode=0o700,exist_ok=True);new=p.with_name(p.name+f".{os.getpid()}.new");new.write_text(json.dumps({"schema_version":1,"at":round(time.time(),3),**row},ensure_ascii=False)+"\n",encoding="utf-8",newline="\n");patient(os.replace,new,p)  # the window may just be reading it

def _note_idle(root,until):
    """What the worker does now: None is a job, a time is when it ends if nothing comes. It is only told; a file that is in use for a moment stops no work."""
    r=last_start(root)
    if r and r["state"]=="started":
        with contextlib.suppress(OSError):_note_start(root,**{k:v for k,v in r.items() if k!="schema_version"}|{"idle_until":until and round(until,3)})
def worker_state(root,running=None,busy=None):
    """{state, stops_in}: off, busy (a job runs), idle (it waits and ends in so many seconds) or on (it does not say, as with an older engine). The lock says that it lives, the queue and the worker itself what it does."""
    if not (worker_running(root) if running is None else running):return {"state":"off","stops_in":None}
    if busy is None:busy=(root/"private/queue.db").is_file() and bool(jobs.Queue(root).list("running"))
    s=last_start(root) or {};until=s.get("idle_until",0)
    if busy or until is None:return {"state":"busy","stops_in":None}
    left=until-time.time() if isinstance(until,(int,float)) else -1
    return {"state":"idle","stops_in":-(-left//60)*60} if s["state"]=="started" and 0<=left<=WORKER_IDLE else {"state":"on","stops_in":None}
def worker_running(root):
    """A worker that the Studio started holds this lock. It is free again even after a crash."""
    p=_inside(root,LOCK)[1]
    if not p.exists():return False
    fd=projects.open_lock(p)
    try:return not projects.lock_file(fd,wait=False)
    finally:os.close(fd)

def start_worker(root):
    if worker_running(root):return {"status":"running"}
    if flow.settings(root)["mode"]=="cloud":raise ValueError("In cloud mode, jobs run only on cloud workers. Change the mode to hybrid or local to work on this computer")
    log=_inside(root,"private/studio-worker.log")[1];log.parent.mkdir(mode=0o700,exist_ok=True)
    python=needs.worker_python();begun=time.monotonic();_note_start(root,state="starting",python=None,executable=python)
    # The lock alone says only that a process came up. It writes "started" when it is about to look at the queue.
    try:_detached(["--worker",str(root)],log,lambda:worker_running(root) and (last_start(root) or {}).get("state")=="started","worker",python,needs.worker_env())
    except (Ended,OSError) as e:
        # The jobs stay in the queue as they are. A Python that cannot start this program is told with the file and the line.
        seen=needs.starts(python);said=getattr(e,"log","");why=needs.why_not(seen) if not seen["ok"] else diagnostics.clean(next((x for x in reversed(said.splitlines()) if x.strip()),str(e)))[:300];ms=round(1000*(time.monotonic()-begun));code=getattr(e,"code",None)
        _note_start(root,state="failed",python=seen["python"],executable=python,code=code,ms=ms,why=why,ready=seen["ok"],log=diagnostics.clean(said[-4000:]))
        diagnostics.log("ERROR","worker.start",why,part="worker",project=projects.status(root)["project_id"],ms=ms,error={"type":"WorkerFailed","text":why,"stack":said[-4000:]},data={"python":seen["python"],"executable":python,"code":code})
        raise WorkerFailed(f"The worker could not start in Python {seen['python'] or '?'}: {why}") from None
    return {"status":"started"}

def _detached(args,log,running,what,python=None,env=None):
    """Start this module as a process that outlives the window, and wait until it holds its lock."""
    code=Path(__file__).resolve().parents[1]
    extra={"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {"start_new_session":True}
    with log.open("wb") as f:p=subprocess.Popen([python or sys.executable,"-m","reverseforge.studio",*args],cwd=code,env=env or {**os.environ,"PYTHONPATH":str(code),"PYTHONUTF8":"1","PYTHONUNBUFFERED":"1"},stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,close_fds=True,**extra)
    threading.Thread(target=p.wait,daemon=True).start();end=time.monotonic()+20
    while time.monotonic()<end:
        if running():return
        if p.poll() is not None:
            if p.returncode==0:return  # it had nothing to do
            raise Ended(what,p.returncode,log.read_text(encoding="utf-8",errors="replace")[-8000:])
        time.sleep(0.05)
    raise Ended(what,None,log.read_text(encoding="utf-8",errors="replace")[-8000:])

def run_worker(root):
    """Entry of the separate process. It ends by itself after ten minutes without work."""
    root=projects._root(root);fd=projects.open_lock(_inside(root,LOCK)[1])
    if not projects.take_lock(fd):print("Another worker of the Studio is running");return 0
    _note_start(root,state="started",python=platform.python_version(),executable=sys.executable);print(f"Python {platform.python_version()}: {sys.executable}",flush=True)
    mine=needs.worker_python();changed=lambda:needs.worker_python()!=mine;over=lambda:changed() or updater.leaving()
    # A card counts only after a calculation, and without PyTorch there is nothing to calculate with.
    try:print(json.dumps(flow.here(root,authorized=True,idle_seconds=WORKER_IDLE,probe=importlib.util.find_spec("torch") is not None,until=over,log=lambda m:print(m,flush=True),tell=lambda until:_note_idle(root,until))),flush=True)
    except Exception as e:
        # It ended later than at its start. The window tells it in the same place, and the lock is free for the next try.
        _note_start(root,state="failed",python=platform.python_version(),executable=sys.executable,code=1,ms=None,why=diagnostics.clean(f"{type(e).__name__}: {e}")[:300],ready=True,log=diagnostics.clean(traceback.format_exc()[-4000:]));raise
    finally:os.close(fd)
    if changed():start_worker(root)  # the person chose another Python: go on with that one
    return 0

# ---- setup of this computer, with the reviewed script of the repository

SETUP_LOCK=".studio-setup.lock"

def setup_running():
    p=home()/SETUP_LOCK
    if not p.exists():return False
    fd=projects.open_lock(p)
    try:return not projects.lock_file(fd,wait=False)
    finally:os.close(fd)

def run_setup(ghidra,upscale):
    """Entry of the separate process. The last line of the log says how it ended."""
    home().mkdir(parents=True,exist_ok=True);fd=projects.open_lock(home()/SETUP_LOCK)
    if not projects.take_lock(fd):return 0
    try:
        os.utime(home()/SETUP_LOCK)  # since when it runs
        code=subprocess.run([*needs.setup_command(ghidra=ghidra=="ghidra",upscale=upscale),"--authorized"],stdin=subprocess.DEVNULL).returncode;print("SETUP_ENDED",code,flush=True);return code
    finally:os.close(fd)

def run_agent(provider,approve):return _setup(lambda log:agentsetup.install(provider,approve=approve,authorized=True,log=log))
def _stopping():return (home()/needs.STOP).exists()
def run_install(what,approve):
    w=json.loads(what);return _setup(lambda log:needs.install(w["task"],device=w["device"],parts=w["parts"],again=w["again"],approve=approve,authorized=True,log=log,stop=_stopping))
def run_uninstall(what,approve):return _setup(lambda log:needs.remove(json.loads(what),approve=approve,authorized=True,log=log,stop=_stopping))
def _setup(work):
    home().mkdir(parents=True,exist_ok=True);fd=projects.open_lock(home()/SETUP_LOCK)
    if not projects.take_lock(fd):return 0
    os.utime(home()/SETUP_LOCK);(home()/needs.STOP).unlink(missing_ok=True);code=1
    try:code=int(work(lambda m:print(m,flush=True))["status"]=="failed")
    except toolbox.Stopped:code=77;print("Stopped. What was already downloaded stays, and the next try goes on from it",flush=True)
    except (ValueError,OSError) as e:print("Error:",e,flush=True)
    finally:print("SETUP_ENDED",code,flush=True);(home()/needs.STOP).unlink(missing_ok=True);os.close(fd)
    return code

def run_cloud(what,root,want,approve):
    """Entry of the separate process: a closed window must not leave half of the parts in the cloud. The code is checked again there."""
    log=lambda m:print(m,flush=True)
    try:r=cloud.create(root,json.loads(want),approve,authorized=True,log=log) if what=="create" else cloud.remove(root,approve,authorized=True,log=log)
    except (ValueError,OSError,KeyError) as e:print("CLOUD_FAILED",e,flush=True);return 1
    print(json.dumps(r,ensure_ascii=False),flush=True);return 0

# ---- methods

class Method:
    def __init__(self,name,changes=False,**params):
        self.name=name;self.changes=changes;self.params=params;self.needed={k for k,p in inspect.signature(getattr(Service,name)).parameters.items() if k!="self" and p.default is p.empty}
        assert set(params)==set(inspect.signature(getattr(Service,name)).parameters)-{"self"}
    def call(self,service,given):
        if not isinstance(given,dict):raise ValueError("Parameters must be an object")
        given=dict(given);confirmed=given.pop("confirmed",False)
        if set(given)-set(self.params):raise ValueError("Unknown parameter: "+str(sorted(set(given)-set(self.params))[0])[:40])
        if self.needed-set(given):raise ValueError("Missing parameter: "+sorted(self.needed-set(given))[0])
        args={k:self.params[k](v) for k,v in given.items() if v is not None or k in self.needed}
        if self.changes and confirmed is not True:raise NeedsConfirmation("This changes something and needs a confirmation")
        return getattr(service,self.name)(**args)

def _message(v):
    if not isinstance(v,str) or not 0<len(v.strip())<=chats.MOST_TEXT or "\0" in v:raise ValueError(f"A message has 1 to {chats.MOST_TEXT} characters")
    return v
APP=_match(android_app.SLUG.pattern,"app")
def _answer(v):
    if not isinstance(v,str) or not 0<len(v.strip())<=2**20 or "\0" in v:raise ValueError("Paste the answer with its block")
    return v
def _part(v):
    if not isinstance(v,dict):raise ValueError("Unknown part of the specification")
    return v
PACKAGE=_match(packages.NAME.pattern,"package")
def _chats(v):
    if not isinstance(v,list) or not 1<=len(v)<=1000:raise ValueError("Choose 1 to 1000 conversations")
    return [CHAT(x) for x in v]
def _work(v):return _object(v,700000)  # with the names of up to 1000 files
def _object(v,most=200000):
    if not isinstance(v,dict) or len(json.dumps(v))>most:raise ValueError("Expected an object")
    return v
def _entries(v):
    if not isinstance(v,list) or not 1<=len(v)<=2000 or any(not isinstance(x,dict) or any(not isinstance(y,str) or len(y)>1000 for y in x.values()) for x in v):raise ValueError("Choose 1 to 2000 files")
    return v
def _some(v):return [] if v==[] else _ids(v)
def _said(v):
    if not isinstance(v,str) or len(v)>4000:raise ValueError("Invalid text")
    return v
def _notices(v):
    if not isinstance(v,list) or not 1<=len(v)<=notices.MOST or any(not isinstance(x,str) or not re.fullmatch("N-[0-9a-f]{16}",x) for x in v):raise ValueError("Choose at least one notice")
    return v
def _results(v):
    if not isinstance(v,list) or len(v)>500:raise ValueError("Choose at most 500 results")
    return [JOB(x) for x in v]
def _pictures(v):
    if not isinstance(v,list) or len(v)>1000 or any(not isinstance(x,dict) or set(x)!={"job","output"} for x in v):raise ValueError("Choose at most 1000 textures")
    return [{"job":JOB(x["job"]),"output":_text(500,"output")(x["output"])} for x in v]
def _settings(v):
    chats.check(v);return v
PROFILE=_match("claude|codex|agy|P-[0-9a-f]{12}","account");CHAT=_match("C-[0-9a-f]{16}","conversation");CLOUD=_match("[a-z][a-z0-9-]{4,28}[a-z0-9]","Google Cloud project")
TEAM=_match("T-[0-9a-f]{16}","team task")
MARK=_match("K-[0-9]{5}-[0-9a-f]{8}","checkpoint")
def _tasks(v):
    if not isinstance(v,list) or not 1<=len(v)<=500 or any(not isinstance(x,str) or not re.fullmatch("[TW]-[0-9a-f]{16}",x) for x in v):raise ValueError("Choose 1 to 500 tasks")
    return v
def _side(v):return v if v in ("now","start") else MARK(v)
def _numbers(v):
    if not isinstance(v,list) or len(v)>teams.MOST_STEPS or any(type(x) is not int or not 1<=x<=999 for x in v):raise ValueError("Expected numbers of steps")
    return v
def _short(v):
    if not isinstance(v,list) or len(v)>teams.MOST_PARTS or any(not isinstance(x,str) or not 0<len(x.strip())<=200 or "\0" in x for x in v):raise ValueError(f"At most {teams.MOST_PARTS} parts with 1 to 200 characters")
    return v
def _plan_steps(v):
    if not isinstance(v,list) or len(v)>teams.MOST_STEPS or any(not isinstance(x,dict) or set(x)-{"title","check","after","parts"} or "title" not in x for x in v):raise ValueError("Expected steps with a title")
    return [{"title":_text(200,"step")(x["title"]),"check":_maybe(x.get("check","")),"after":_numbers(x.get("after",[])),"parts":_short(x.get("parts",[]))} for x in v]
def _maybe(v):return v if v=="" else _message(v)
def _members(v):
    if not isinstance(v,dict) or set(v)-set(teams.ROLES):raise ValueError("Expected an account for each role")
    return {k:PROFILE(x) for k,x in v.items()}
def _models(v):
    if not isinstance(v,dict) or set(v)-set(teams.ROLES) or any(not isinstance(x,dict) or set(x)-{"model","effort"} for x in v.values()):raise ValueError("Expected a model for each role")
    return v
def _roles(v):
    if not isinstance(v,list) or not v or set(v)-{*teams.ROLES,"chat"}:raise ValueError("Expected roles")
    return v
def _kinds(v):
    if not isinstance(v,list) or any(not isinstance(x,str) or x not in worker.TYPES for x in v):raise ValueError("Unknown job type")
    return v
REF=_match(r"[A-Za-z0-9-]{8,80}:[0-9]{1,9}","row of the log");PACK=_match(diagnostics.PACK.pattern,"package")
SERVICE=_one(*(k for k in credentials.KNOWN if k!="google-drive"))  # Google Drive has its own sign-in
GAME=_match("G-[0-9a-f]{16}","game");WORK=_match("W-[0-9a-f]{16}","work");MOD=_match(r"(nexus|thunderstore|modrinth|github|gamebanana|curseforge|modio|steam):[^\x00-\x20]{1,200}","mod")
def _several(check,most):
    def f(v):
        if not isinstance(v,list) or len(v)>most:raise ValueError(f"Choose at most {most}")
        return [check(x) for x in v]
    return f
def _net(kind,*also):
    """A model of the list for this kind, asked each time, because a person can bring one while the window is open."""
    def f(v):
        from .upscale import MODELS,known
        known()
        if v not in also and not (v in MODELS and kind in MODELS[v]["for"]):raise ValueError("Unknown model for these textures")
        return v
    return f
def _kinds_of(ask):
    """One answer or some of one question of texture_kinds; the engine checks the words."""
    return lambda v:[_text(40,ask)(x) for x in v] if isinstance(v,list) and 0<len(v)<=30 else _text(40,ask)(v)
TSET=_match("T-[0-9a-f]{16}","texture folder");TPROFILE=_match("[a-z0-9][a-z0-9-]{0,40}","profile");_GOAL=_one("faithful","detailed","fast","remaster","creative");_MAPS=_one("keep","exact","ai");_CLEAN=_one("comparisons","old","variants","packed","unfinished","previews")
_CLASS=("color","cutout","data","normal","normal-xy","ui");_WHICH={"kind":_one(*_CLASS,"unknown"),"trust":_one("sure","likely","unknown","unreadable"),"by":_one("word","folder"),"value":lambda v:v if v=="" else _text(400,"value")(v),"paths":_several(_text(400,"name"),200)}
def _folder(v):
    """A folder inside a game. Empty means the folder of the game itself."""
    if not isinstance(v,str) or len(v)>200 or not v.isprintable():raise ValueError("Invalid folder")
    return v.strip()
_TRIAL={"subject":_one("color","values"),"paths":_several(_text(400,"name"),200),"models":_several(_net("color"),9),"scale":_one(2,4)}
_PACKS={"by":_one("category","object","map","stuff","group","scale","all"),"scales":_several(_one(2,4),2),"maps":_several(_text(40,"map"),20),"only":_several(_match("[a-z0-9-]{1,80}","pack"),200),"game":_match("[a-z0-9][a-z0-9-]{0,40}","game"),"base":_folder,"package":_path}
def _found(v):
    """A mod as the search told it. modlibrary.py checks the address and the parts again."""
    if not isinstance(v,dict) or not {"provider","url","title"}<=set(v)<={"provider","url","title","id","game"} or v["provider"] not in modlibrary.HOSTS and v["provider"]!="steam":raise ValueError("Invalid mod")
    return {k:_text(1500 if k=="url" else 200,k)(x) for k,x in v.items() if x is not None}
INSTALL=_match("I-[0-9a-f]{16}","installation");REPAIR=_match("P-[0-9a-f]{16}","repair")
def _note(v):
    if not isinstance(v,str) or len(v)>2000 or any(ord(c)<32 and c!="\n" for c in v):raise ValueError("Invalid text")
    return v.strip()
def _label(v):
    if not isinstance(v,str) or len(v)>80 or v and not v.isprintable():raise ValueError("Invalid name")
    return v.strip()
MANY=_several(ARTIFACT,artifacts.MAX_ITEMS)  # one result can have many files
def _winners(v):
    if not isinstance(v,dict) or len(v)>300 or any(len(k)>400 for k in v):raise ValueError("Choose a mod for each file")
    return {k:ARTIFACT(x) for k,x in v.items()}
def _state(v):return _one(*jobs.STATES)(v)
_types=lambda v:_one(*worker.TYPES)(v)
def _sources(v):
    known=("thunderstore","modrinth","github","gamebanana")
    if not isinstance(v,list) or not v or any(x not in known for x in v) or len(set(v))!=len(v):raise ValueError("Choose sources: "+", ".join(known))
    return v
VERSION=_match("B-[0-9a-f]{16}","backup")
def _place(v):return v if v=="gdrive:" else _path(v)
def _paths(v):
    if not isinstance(v,list) or len(v)>1000 or any(not isinstance(x,str) or not 0<len(x)<=500 for x in v):raise ValueError("Invalid list of files")
    return v
METHODS={
    "hello":Method("hello"),"activity.now":Method("activity_now"),"notices.list":Method("notice_list"),"notices.add":Method("notice_add",True,label=_text(200),level=_one(*notices.LEVELS),ms=_whole(0,10**10),text=_said,verdict=_flag,page=_match("[a-z]{1,20}","page"),project=PROJECT),"notices.read":Method("notice_read",True,ids=_notices,read=_flag),"notices.remove":Method("notice_remove",True,ids=_notices,before=_whole(0,10**11)),"hardware.sample":Method("hardware"),"hardware.history":Method("hardware_history",minutes=_one(2,5,15,60)),"hardware.export":Method("hardware_export",True,folder=_path,minutes=_one(2,5,15,60)),"tools.list":Method("tools",again=_flag,probe=_flag),"credentials.status":Method("credential_status"),"credentials.save":Method("credential_save",True,service=SERVICE,value=_text(2400,"key")),"credentials.check":Method("credential_check",True,service=SERVICE),"credentials.remove":Method("credential_remove",True,service=SERVICE),"drive.status":Method("drive",online=_flag),
    "drive.connect":Method("drive_connect",True,client=_path,own=_flag),"drive.disconnect":Method("drive_disconnect",True),"drive.now":Method("drive_now",project=PROJECT),"drive.stop":Method("drive_stop",True),"drive.files":Method("drive_files",project=PROJECT,online=_flag),"drive.place":Method("drive_place",project=PROJECT),"drive.plan":Method("drive_plan",True,project=PROJECT,files=MANY),"drive.send":Method("drive_send",True,project=PROJECT,plan=_match(moves.PLAN,"plan")),"drive.fetch":Method("drive_fetch",True,project=PROJECT,files=MANY),
    "updates.overview":Method("updates_overview"),"updates.look":Method("updates_look",True),"updates.settings":Method("updates_settings",True,auto=_flag,early=_flag),**{f"updates.{k}":Method(f"updates_{k}",True,sha256=_match("[0-9a-f]{64}","SHA-256")) for k in ("get","install")},"updates.stop":Method("updates_stop",True),
    "backup.overview":Method("backup_overview",project=PROJECT,online=_flag),"backup.now":Method("backup_now"),"backup.stop":Method("backup_stop",True),"backup.settings":Method("backup_settings",True,project=PROJECT,auto=_flag,place=_place,every=_one(*backup.EVERY),include=_paths),
    "backup.plan":Method("backup_plan",True,project=PROJECT,place=_place,include=_paths),"backup.save":Method("backup_save",True,project=PROJECT,place=_place,anyway=_flag,called=_label),"backup.name":Method("backup_name",True,project=PROJECT,version=VERSION,called=_label),"backup.drop-plan":Method("backup_drop_plan",True,project=PROJECT,place=_place,version=VERSION),"backup.drop":Method("backup_drop",True,project=PROJECT,place=_place,version=VERSION,approve=_match("[0-9a-f]{16}","approval")),"backup.open":Method("backup_open",project=PROJECT,show=_flag),"backup.check":Method("backup_check",True,project=PROJECT,place=_place,version=VERSION),
    "backup.places":Method("backup_places",True,place=_place),"backup.versions":Method("backup_versions",True,place=_place,source=PROJECT),"backup.restore":Method("backup_restore",True,place=_place,source=PROJECT,folder=_path,name_=_match(r"(?![. ])[^\x00-\x1f<>:\"/\\|?*]{1,80}(?<![. ])","folder name"),version=VERSION),
    "projects.list":Method("project_list"),"projects.show":Method("project_show",project=PROJECT),"projects.create":Method("project_create",True,parent=_path,slug=projects._slug,title=_text(150,"title")),"projects.open":Method("project_open",True,folder=_path),"projects.forget":Method("project_forget",True,project=PROJECT),"projects.trash-plan":Method("project_trash_plan",project=PROJECT),"projects.trash":Method("project_trash",True,project=PROJECT,approve=_match("[0-9a-f]{12}","approval")),"projects.trashed":Method("project_trashed"),"projects.untrash":Method("project_untrash",True,item=_match("[0-9a-f]{12}","entry"),folder=_path,name_=projects._slug),"projects.erase":Method("project_erase",True,item=_match("[0-9a-f]{12}","entry"),title=_text(150,"title")),"projects.mode":Method("project_mode",True,project=PROJECT,mode=_one(*jobs.MODES),share_private=_flag,storage=_one(*policy.POLICIES)),"projects.storage":Method("project_storage",True,project=PROJECT,storage=_one(*policy.POLICIES),cache_bytes=_whole(0,1<<50)),
    "files.list":Method("files",project=PLACE),"captures.state":Method("capture_state"),"captures.tools":Method("capture_tools",project=PROJECT),"captures.choose":Method("capture_choose",True,path=_path),"captures.start":Method("capture_start",True,project=PROJECT,pid=_whole(5,2**31),name_=_text(120,"name"),seconds=_whole(10,600),delay=_whole(0,60),side=_one(*framecapture.SIDES)),"captures.stop":Method("capture_stop",True),"files.frames-compare":Method("frames_compare",project=PROJECT,before=_some,after=_some),"files.import":Method("file_import",True,project=PLACE,path=_path),"files.remove-plan":Method("file_remove_plan",project=PROJECT,files=_some,results=_results,textures=_pictures),"files.remove":Method("file_remove",True,project=PROJECT,approve=_match("[0-9a-f]{12}","approval"),files=_some,results=_results,textures=_pictures),"places.open":Method("place_open",project=PLACE,file=ARTIFACT,job=JOB,output=_text(500,"output"),reveal=_flag),"results.list":Method("result_list",project=PROJECT,text=_text(100,"text"),limit=_whole(1,200),offset=_whole(0,100000)),
    "packages.list":Method("package_list",project=PROJECT),"packages.make":Method("package_make",True,project=PROJECT,manifest=_object,files=_entries),"packages.draft":Method("package_draft",project=PROJECT,files=_entries),"packages.declare":Method("package_declare",True,project=PROJECT,package=PACKAGE,reviewed=_flag,test=_text(20,"test"),evidence=_text(3000,"evidence"),right=_text(20,"right"),why=_text(3000,"reason")),"packages.export-plan":Method("package_export_plan",project=PROJECT,package=PACKAGE,folder=_path),"packages.verify":Method("package_verify",project=PROJECT,package=PACKAGE),"packages.open":Method("package_open",project=PROJECT,package=PACKAGE,file=_text(240,"file"),reveal=_flag),"packages.export":Method("package_export",True,project=PROJECT,package=PACKAGE,folder=_path,what=_text(10,"what")),"packages.remove-plan":Method("package_remove_plan",project=PROJECT,package=PACKAGE),"packages.remove":Method("package_remove",True,project=PROJECT,package=PACKAGE,approve=_match("[0-9a-f]{12}","approval")),
    "results.groups":Method("result_groups",project=PROJECT,by=_one("job","source"),text=_text(200),type=_types,use=_one("ready","report","record"),sort=_one(*packages.SORTS),limit=_whole(1,100),offset=_whole(0,1000000),group=_match("[AJ]-[0-9a-f]{16,24}","group")),
    "results.export":Method("result_export",True,project=PROJECT,job=JOB,output=_text(500,"output"),folder=_path),"files.inspect":Method("file_inspect",project=PROJECT,file=ARTIFACT),"textures.kinds":Method("texture_kinds",project=PROJECT,files=_ids),"files.inside":Method("file_inside",project=PROJECT,file=ARTIFACT),"files.inside-export":Method("file_inside_export",True,project=PROJECT,file=ARTIFACT,folder=_path),"files.apk":Method("apk",project=PROJECT,file=ARTIFACT),"files.frames":Method("frames",project=PROJECT,file=ARTIFACT),"images.show":Method("image",project=PROJECT,file=ARTIFACT,job=JOB,output=_text(500,"output"),side=_whole(16,2048),region=_region,channel=_one(*"rgba"),set=TSET,path=_text(400,"name")),
    "jobs.list":Method("job_list",project=PROJECT,state=_state),"jobs.show":Method("job_show",project=PROJECT,job=JOB),"jobs.plan":Method("job_plan",project=PROJECT,type=_types,files=_ids,params=_options),"jobs.start":Method("job_start",True,project=PROJECT,type=_types,files=_ids,params=_options,priority=_whole(1,5),approve=_match("[0-9a-f]{12}","approval")),"jobs.cancel":Method("job_cancel",True,project=PROJECT,job=JOB),"jobs.retry":Method("job_retry",True,project=PROJECT,job=JOB),
    "setup.plan":Method("setup_plan",ghidra=_flag,upscale=_one("none","cpu","gpu")),"setup.start":Method("setup_start",True,ghidra=_flag,upscale=_one("none","cpu","gpu")),"setup.status":Method("setup_status"),"setup.stop":Method("setup_stop",True),
    "tools.plan":Method("tools_plan",task=_one(*needs.TASKS),device=_one("gpu","cpu"),parts=_several(_one(*needs.PARTS),len(needs.PARTS)),again=_flag),"tools.areas":Method("tools_areas",goal=_message),"tools.choose":Method("tools_choose",project=PROJECT,goal=_message,files=_some),"tools.check":Method("tools_check",task=_one(*needs.TASKS),device=_one("gpu","cpu")),"tools.registry":Method("tools_registry"),"tools.try":Method("tools_try",True,tool=_one(*registry.ROWS)),"tools.environments":Method("tools_environments"),"tools.use":Method("tools_use",True,folder=_message),"tools.install":Method("tools_install",True,task=_one(*needs.TASKS),device=_one("gpu","cpu"),parts=_several(_one(*needs.PARTS),len(needs.PARTS)),again=_flag,approve=_message),"tools.installed":Method("tools_installed"),"tools.remove-plan":Method("tools_remove_plan",ids=_several(_one(*needs.PARTS,"venv","downloads"),len(needs.PARTS))),"tools.remove":Method("tools_remove",True,ids=_several(_one(*needs.PARTS,"venv","downloads"),len(needs.PARTS)),approve=_message),"tools.place":Method("tools_place",True,tool=_one(*needs.SHOWN),folder=_path),"tools.open":Method("tools_open"),
    "research.look":Method("research_look",True,project=PROJECT,kind=_one(*research.KINDS),text=_text(200),game=_text(120,"game"),place=_one(*research.PLACES),version=_text(40,"version"),page=_whole(1,5),again=_flag),"research.read":Method("research_read",True,project=PROJECT,id=_text(300,"id"),offset=_whole(0,1000000)),"research.past":Method("research_past",project=PROJECT),"research.clear":Method("research_clear",True,project=PROJECT),
    "mods.files":Method("mod_files",True,found=_found),"mods.download":Method("mod_download",True,project=PROJECT,file=_match(r"[A-Za-z0-9_.+-]{1,100}","file"),found=_found),"mods.download-state":Method("mod_download_state"),"mods.download-stop":Method("mod_download_stop",True),
    "library.list":Method("library_list",project=PROJECT),"library.attach":Method("library_attach",True,project=PROJECT,path=_path,found=_found),"library.note":Method("library_note",True,project=PROJECT,mod=MOD,text=_note),"library.forget":Method("library_forget",True,project=PROJECT,mod=MOD),"library.updates":Method("library_updates",True,project=PROJECT,mods=_several(MOD,200)),"library.export":Method("library_export",True,project=PROJECT,folder=_path,with_files=_flag),"library.import":Method("library_import",True,project=PROJECT,path=_path),
    "installs.plan":Method("install_plan",project=PROJECT,game=GAME,file=ARTIFACT,way=_match("[a-z]{1,12}(-[0-9])?","place"),into=_folder),"installs.apply":Method("install_apply",True,project=PROJECT,game=GAME,file=ARTIFACT,code=_match("[0-9a-f]{64}","code"),way=_match("[a-z]{1,12}(-[0-9])?","place"),into=_folder),
    "installs.list":Method("install_list",project=PROJECT,game=GAME),"installs.check":Method("install_check",project=PROJECT,install=INSTALL),"installs.undo":Method("install_undo",True,project=PROJECT,install=INSTALL,changed=_one("keep","restore")),"installs.forget":Method("install_forget",True,project=PROJECT,install=INSTALL),
    "repairs.list":Method("repair_list",project=PROJECT),"repairs.show":Method("repair_show",project=PROJECT,repair=REPAIR),"repairs.start":Method("repair_start",True,project=PROJECT,game=GAME,file=ARTIFACT,install=INSTALL),"repairs.again":Method("repair_again",True,project=PROJECT,repair=REPAIR,file=ARTIFACT,install=INSTALL),"repairs.work":Method("repair_work",True,project=PROJECT,repair=REPAIR,work=WORK),"repairs.frames":Method("repair_frames",True,project=PROJECT,repair=REPAIR,before=_some,after=_some),"repairs.forget":Method("repair_forget",True,project=PROJECT,repair=REPAIR),
    "mods.search":Method("mod_search",True,game=_text(120,"game"),feature=_text(120),sources=_sources,version=_text(64,"version"),community=_match("[a-z0-9-]{1,64}","community"),gamebanana_id=_whole(1,999999999),pages=_whole(1,3)),"mods.games":Method("mod_games",True,game=_text(120,"game")),"mods.options":Method("mod_options",True,source=_one("nexus","thunderstore","modrinth","github","gamebanana"),game=_text(120,"game"),kind=_one("mod","textures","shaders")),"mods.find":Method("mod_find",True,game=_text(120,"game"),request=_object,project=PROJECT,linked=GAME),"mods.picture":Method("mod_picture",True,url=_text(600,"address"),large=_flag),"mods.details":Method("mod_details",True,found=_found),
    "mods.saved":Method("mod_saved"),"mods.keep":Method("mod_keep",True,title=_text(80,"name"),game=_text(120,"game"),request=_object),"mods.drop":Method("mod_drop",True,search=_match("[0-9a-f]{12}","search")),"mods.history":Method("mod_history",True,keep=_flag),"mods.own":Method("mod_own",True,mod=_text(200,"mod"),owned=_flag),
    "mods.versions":Method("mod_versions",True,url=_text(1500,"address"),version=_text(64,"version"),loader=_text(40,"loader")),
    "games.installed":Method("game_installed"),"games.link":Method("game_link",True,project=PROJECT,path=_path),"games.list":Method("game_list",project=PROJECT),"games.show":Method("game_show",project=PROJECT,game=GAME),
    "games.set":Method("game_set",True,project=PROJECT,game=GAME,title=_text(120,"title"),version=lambda v:v if v=="" else _text(64,"version")(v),seen=_flag),"games.again":Method("game_again",True,project=PROJECT,game=GAME),"games.index":Method("game_index",True,project=PROJECT,game=GAME),"games.index-stop":Method("game_index_stop",True,project=PROJECT,game=GAME),"games.unlink":Method("game_unlink",True,project=PROJECT,game=GAME),
    "games.mods":Method("game_mods",project=PROJECT,game=GAME),"games.mods-start":Method("game_mods_start",project=PROJECT,game=GAME),"games.modernize":Method("game_modernize",project=PROJECT,game=GAME),"games.mods-read":Method("game_mods_read",True,project=PROJECT,game=GAME,folder=_path,profile=_text(120,"profile"),forget=_flag),
    "games.files":Method("game_files",project=PROJECT,game=GAME,text=_text(200,"words"),kind=_one("program","archive","image","code","other"),limit=_whole(1,200),offset=_whole(0,400000)),"games.wanted":Method("game_wanted",project=PROJECT,game=GAME,areas=_several(_one(*workshop.AREAS),20)),"games.take":Method("game_take",True,project=PROJECT,game=GAME,names=_several(_text(400,"name"),games.MOST_TAKEN)),
    "compat.check":Method("compat_check",project=PROJECT,game=GAME,file=ARTIFACT,work=WORK,mod=MOD),"compat.record":Method("compat_record",True,project=PROJECT,game=GAME,result=_one("works","broken"),note=_text(500),file=ARTIFACT,work=WORK,mod=MOD),
    "folders.survey":Method("folder_survey",folder=_path),"files.import-folder":Method("folder_import",True,project=PROJECT,folder=_path,names=_several(_text(400,"name"),workshop.AT_ONCE)),"files.facts":Method("file_facts",project=PROJECT,file=ARTIFACT),
    "workshop.list":Method("work_list",project=PROJECT),"workshop.library":Method("work_library"),"workshop.show":Method("work_show",project=PROJECT,work=WORK),"workshop.create":Method("work_create",True,project=PROJECT,kind=_one(*workshop.KINDS),fields=_work),"workshop.update":Method("work_update",True,project=PROJECT,work=WORK,fields=_work),
    "workshop.built":Method("work_built",True,project=PROJECT,work=WORK,job=JOB),"workshop.frames":Method("work_frames",True,project=PROJECT,work=WORK,before=_some,after=_some),"workshop.start":Method("work_start",True,project=PROJECT,work=WORK,network=_flag),"workshop.stop":Method("work_stop",True,project=PROJECT,work=WORK),"workshop.review":Method("work_review",True,project=PROJECT,work=WORK,mod=MOD,record=_object),
    "workshop.plan":Method("work_plan",True,project=PROJECT,work=WORK,choice=_one(*workshop.CHOICES),uses=_several(MOD,8),template=_one(*workshop.modding.SCAFFOLDS)),"workshop.outline":Method("work_outline",True,project=PROJECT,work=WORK,sections=_object),"workshop.templates":Method("work_templates",project=PROJECT,game=GAME),"workshop.approve":Method("work_approve",True,project=PROJECT,work=WORK,plan=_match("[0-9a-f]{16}","plan"),steps=_several(_match("s[0-9]{1,3}","step"),100)),
    "workshop.run":Method("work_run",True,project=PROJECT,work=WORK,step=_match("s[0-9]{1,3}","step"),approve=_match("[0-9a-f]{1,64}","approval")),"workshop.carry":Method("work_carry",True,project=PROJECT,work=WORK),"workshop.halt":Method("work_halt",True,project=PROJECT,work=WORK),"workshop.include":Method("work_include",True,project=PROJECT,work=WORK,search=_match("[0-9a-f]{24}","search"),result=_text(300,"result")),"workshop.close":Method("work_close",True,project=PROJECT,work=WORK),
    "mods.build-plan":Method("mod_build_plan",project=PROJECT,files=_ids,game=GAME),"mods.build":Method("mod_build",True,project=PROJECT,files=_ids,game=GAME,title=_match("[A-Za-z_][A-Za-z0-9_.-]{0,63}","name"),approve=_match("[0-9a-f]{12}","approval")),"files.open-package":Method("archive_open",True,project=PROJECT,file=ARTIFACT),
    "mods.template":Method("mod_template",True,project=PROJECT,template=_one(*workshop.modding.SCAFFOLDS),slug=_match("[a-z][a-z0-9_]{0,39}","name")),"mods.compare":Method("mod_compare",project=PROJECT,files=_several(ARTIFACT,20),winners=_winners),"mods.rehearse":Method("mod_rehearse",project=PROJECT,files=_several(ARTIFACT,20),winners=_winners),"mods.trials":Method("mod_trials",project=PROJECT),"mods.trial-export":Method("mod_trial_export",True,project=PROJECT,trial=_match("T-[0-9a-f]{16}","trial"),folder=_path),
    "agents.list":Method("agent_list",again=_flag),"agents.setup-plan":Method("agent_setup_plan",provider=_one(*agents.PROVIDERS)),"agents.setup":Method("agent_setup",True,provider=_one(*agents.PROVIDERS),approve=_match("[0-9a-f]{12}","approval")),"agents.add":Method("agent_add",True,provider=_one(*agents.PROVIDERS),title=_text(60,"name")),"agents.rename":Method("agent_rename",True,profile=PROFILE,title=_text(60,"name")),"agents.forget":Method("agent_forget",True,profile=PROFILE),"agents.logout":Method("agent_logout",True,profile=PROFILE),"agents.marks":Method("agent_marks",False),"agents.usage":Method("agent_usage",profile=PROFILE,ask=_flag),
    "agents.options":Method("agent_options",profile=PROFILE),"agents.advise":Method("agent_advise",profile=PROFILE,goal=_message,roles=_roles,files=_whole(0,1000)),"agents.login":Method("agent_login",True,profile=PROFILE),"agents.login-state":Method("agent_login_state",profile=PROFILE),"agents.login-cancel":Method("agent_login_cancel",True,profile=PROFILE),
    "chats.list":Method("chat_list",project=PLACE),"chats.show":Method("chat_show",project=PLACE,chat=CHAT,since=_whole(0,10**9),before=_whole(1,10**9),rev=_whole(0,10**12),wait=_whole(0,20)),"chats.create":Method("chat_create",True,project=PLACE,profile=PROFILE,settings=_settings,before=CHAT),"chats.tokens":Method("chat_tokens",project=PLACE),"chats.tokens-forget":Method("chat_tokens_forget",True,project=PLACE),"chats.tokens-export":Method("chat_tokens_export",True,project=PLACE,folder=_path),
    "chats.update":Method("chat_update",True,project=PLACE,chat=CHAT,title=_text(150,"title"),archived=_flag,settings=_settings,profile=PROFILE),"chats.search":Method("chat_search",project=PLACE,text=_text(200,"text")),"chats.archive":Method("chat_archive",True,project=PLACE,chats=_chats,archived=_flag),"chats.remove-plan":Method("chat_remove_plan",project=PLACE,chats=_chats),"chats.remove":Method("chat_remove",True,project=PLACE,chats=_chats,approve=_match("[0-9a-f]{12}","approval")),
    "chats.consent":Method("chat_consent",True,project=PLACE,provider=_one(*agents.PROVIDERS),allow=_flag),
    "chats.send":Method("chat_send",True,project=PLACE,chat=CHAT,text=_message,files=_some,only=_one("notes")),"chats.answer":Method("chat_answer",True,project=PLACE,chat=CHAT,question=_match("[A-Za-z0-9_-]{1,80}","question"),allow=_flag,rest=_flag),"chats.stop":Method("chat_stop",True,project=PLACE,chat=CHAT),
    "chats.files":Method("chat_files",project=PLACE,chat=CHAT),"chats.keep":Method("chat_keep",True,project=PLACE,chat=CHAT,path=_text(500,"path")),
    "tidy.archive":Method("tidy_archive",True,project=PROJECT,items=_tasks,archived=_flag),"tidy.plan":Method("tidy_plan",project=PROJECT,items=_tasks,chats=_flag,written=_flag),"tidy.remove":Method("tidy_remove",True,project=PROJECT,items=_tasks,approve=_match("[0-9a-f]{12}","approval"),chats=_flag,written=_flag),
    "jobs.clear-plan":Method("job_clear_plan",project=PROJECT,jobs_=_results,results=_flag),"jobs.clear":Method("job_clear",True,project=PROJECT,jobs_=_results,approve=_match("[0-9a-f]{12}","approval"),results=_flag),
    "teams.list":Method("team_list",project=PROJECT),"teams.show":Method("team_show",project=PROJECT,team=TEAM),"teams.propose":Method("team_propose",project=PROJECT,goal=_message,files=_some),"teams.create":Method("team_create",True,project=PROJECT,goal=_message,members=_members,files=_some,mode=_one("assisted","autonomous"),rounds=_whole(1,6),minutes=_whole(5,480),jobs=_kinds,steps=_plan_steps,web=_one("off","ask","auto"),compile=GAME,prove=_one(*teams.PROVE),models=_models,tokens=_whole(5000,10**8)),"teams.prove":Method("team_prove",True,project=PROJECT,team=TEAM,answer=_one("once","always","never","ask","skip","waive","keep")),"teams.without":Method("team_without",True,project=PROJECT,team=TEAM,role=_one("review","check")),"teams.model":Method("team_model",True,project=PROJECT,team=TEAM,role=_one(*teams.ROLES),model=_match(agents.MODEL.pattern,"model"),effort=_match(agents.EFFORT.pattern,"effort")),"teams.rename":Method("team_rename",True,project=PROJECT,team=TEAM,title=_text(80,"name")),"teams.compile":Method("team_compile",True,project=PROJECT,team=TEAM,game=GAME),"teams.start":Method("team_start",True,project=PROJECT,team=TEAM,tokens=_whole(0,10**8),rounds=_whole(0,6),minutes=_whole(0,480),anyway=_flag),
    "teams.pause":Method("team_pause",True,project=PROJECT,team=TEAM),"teams.hand":Method("team_hand",True,project=PROJECT,team=TEAM,profile=PROFILE,step=_whole(0,999),text=_maybe),"teams.add":Method("team_add",True,project=PROJECT,team=TEAM,title=_text(200,"step"),check=_maybe,after=_numbers,parts=_short),"teams.step":Method("team_step",True,project=PROJECT,team=TEAM,step=_whole(1,999),what=_one("repeat","skip","fail"),text=_maybe),"teams.join":Method("team_join",True,project=PROJECT,team=TEAM,together=_flag),
    "teams.checkpoint":Method("team_checkpoint",True,project=PROJECT,team=TEAM,title=_maybe),"teams.checkpoints":Method("team_checkpoints",project=PROJECT,team=TEAM),"teams.verify":Method("team_verify",project=PROJECT,team=TEAM,checkpoint=MARK),"teams.forget":Method("team_forget",True,project=PROJECT,team=TEAM,checkpoint=MARK),"teams.restore":Method("team_restore",True,project=PROJECT,team=TEAM,checkpoint=MARK),"teams.recover":Method("team_recover",True,project=PROJECT,team=TEAM),"teams.compare":Method("team_compare",project=PROJECT,team=TEAM,before=_side,after=_side),"teams.diff":Method("team_diff",project=PROJECT,team=TEAM,before=_side,after=_side,path=_message,whole=_one("before","after")),
    "agents.alerts":Method("agent_alerts"),"agents.alert_set":Method("agent_alert_set",True,warn=_whole(10,100),stop=_whole(10,100)),
    "teams.stop":Method("team_stop",True,project=PROJECT,team=TEAM),"teams.plan":Method("team_plan",True,project=PROJECT,team=TEAM,agree=_flag,text=_maybe),"teams.change":Method("team_change",True,project=PROJECT,team=TEAM,text=_message),"teams.member":Method("team_member",True,project=PROJECT,team=TEAM,role=_one(*teams.ROLES),profile=PROFILE),"teams.accept":Method("team_accept",True,project=PROJECT,team=TEAM),"teams.finish":Method("team_finish",True,project=PROJECT,team=TEAM),
    "notes.list":Method("note_list",project=PROJECT),"notes.ask":Method("note_ask",project=PROJECT,text=_message),"notes.add":Method("note_add",True,project=PROJECT,kind=_one(*notes.KINDS),text=_text(notes.LONG,"note"),entry=_match("[ -~]{1,80}","entry"),binary=BINARY,run=BINARY),"notes.decide":Method("note_decide",True,project=PROJECT,note=_match("N-[0-9a-f]{12}","note"),state=_one("accepted","dropped")),
    "workers.list":Method("worker_list"),"workers.start":Method("worker_start",True,project=PROJECT),"workers.forget":Method("worker_forget",True,project=PROJECT),
    "cloud.status":Method("cloud_status",project=PROJECT,online=_flag),"cloud.limit":Method("cloud_limit",True,usd=_whole(0,300)),"cloud.ready":Method("cloud_ready",project=PROJECT,cloud_project=CLOUD,machine=_one(*cloud.HOUR),online=_flag),"cloud.plan":Method("cloud_plan",project=PROJECT,cloud_project=CLOUD,machine=_one(*cloud.HOUR),hours=_whole(1,12)),"cloud.create":Method("cloud_create",True,project=PROJECT,cloud_project=CLOUD,commit=_match("[0-9a-f]{40}","commit"),machine=_one(*cloud.HOUR),hours=_whole(1,12),approve=_match("[0-9a-f]{12}","approval")),"cloud.remove-plan":Method("cloud_remove_plan",project=PROJECT),"cloud.remove":Method("cloud_remove",True,project=PROJECT,approve=_match("[0-9a-f]{12}","approval")),
    "knowledge.overview":Method("knowledge",project=PROJECT),"knowledge.search":Method("search",project=PROJECT,text=_text(200),offset=_whole(0,100000),kind=_one("function","class","type","fact"),binary=BINARY,run=BINARY),"knowledge.browse":Method("browse",project=PROJECT,kind=_one("function","class","type","fact"),offset=_whole(0,10**7),binary=BINARY,run=BINARY),"apps.list":Method("apps",project=PROJECT),"apps.show":Method("app",project=PROJECT,app=APP),"apps.begin":Method("app_begin",True,project=PROJECT,file=ARTIFACT,title=_text(40,"name"),package=_text(120,"package")),"apps.save":Method("app_save",True,project=PROJECT,app=APP,part=_part),"apps.ask":Method("app_ask",project=PROJECT,app=APP,what=_one("functions","logic")),"apps.take":Method("app_take",True,project=PROJECT,app=APP,text=_answer),"apps.project":Method("app_project",True,project=PROJECT,app=APP),"apps.freeze":Method("app_freeze",True,project=PROJECT,app=APP),"apps.tasks":Method("app_tasks",True,project=PROJECT),"files.unpack":Method("apk_unpack",True,project=PROJECT,file=ARTIFACT),"files.parts":Method("apk_parts",project=PROJECT,file=ARTIFACT),"files.native":Method("apk_native",project=PROJECT,file=ARTIFACT),"files.native-take":Method("apk_native_take",True,project=PROJECT,file=ARTIFACT,library=_text(300)),
    "guide.steps":Method("guide_steps",project=PROJECT,file=ARTIFACT),"guide.look":Method("guide_look",project=PROJECT,file=ARTIFACT,goal=_one(*explore.GOALS),subject=_text(200)),"knowledge.coverage":Method("coverage",project=PROJECT,binary=BINARY,run=BINARY),"guide.report":Method("guide_report",True,project=PROJECT,file=ARTIFACT),"knowledge.show":Method("entry",project=PROJECT,id=_match("[ -~]{1,80}","entry"),binary=BINARY,run=BINARY,since=BINARY,offset=_whole(0,10**8)),"knowledge.changes":Method("changes",project=PROJECT,binary=BINARY,since=BINARY,offset=_whole(0,10**6)),"notes.carry":Method("note_carry",True,project=PROJECT,binary=BINARY,since=BINARY),"knowledge.gather":Method("gather",True,project=PROJECT,job=JOB),
    "textures.models":Method("texture_models"),"textures.model-folder":Method("texture_model_folder",True,path=_path,away=_flag),"textures.model-bring":Method("texture_model_bring",True,path=_path,license=_text(300,"license"),scale=_one(2,4),title=_text(80,"name")),
    "textures.profiles":Method("texture_profiles"),"textures.profile-copy":Method("texture_profile_copy",True,profile=TPROFILE,title=_text(80,"name")),"textures.profile-save":Method("texture_profile_save",True,profile=TPROFILE,title=_text(80,"name"),goal=_GOAL,scale=_one(2,4),models=_several(_net("color"),20),maps=_MAPS,note=_note),"textures.profile-rule":Method("texture_profile_rule",True,profile=TPROFILE,where=_object,rule=_object,number=_whole(1,200)),"textures.profile-remove":Method("texture_profile_remove",True,profile=TPROFILE),
    "textures.rule":Method("texture_set_rule",True,project=PROJECT,set=TSET,where=_object,rule=_object),"textures.answers":Method("texture_set_answers",project=PROJECT,set=TSET),"textures.sorted":Method("texture_set_sorted",project=PROJECT,set=TSET,object=_kinds_of("object"),map=_kinds_of("map"),stuff=_kinds_of("stuff"),find=_text(200),limit=_whole(1,200),offset=_whole(0,10**6)),"textures.correct":Method("texture_set_correct",True,project=PROJECT,set=TSET,answers=_object,paths=_several(_text(400,"name"),200),choice=_object,learn=_flag,together=_flag),"textures.sort":Method("texture_set_sort",True,project=PROJECT,set=TSET,game=_match("[a-z0-9][a-z0-9-]{0,40}","game")),
    "textures.packs":Method("texture_set_packs",project=PROJECT,set=TSET,**_PACKS),"textures.pack":Method("texture_set_pack",True,project=PROJECT,set=TSET,folder=_path,title=_text(120,"title"),version=_text(40,"version"),partial=_flag,fomod=_flag,**_PACKS),"textures.pack-check":Method("texture_packs_check",project=PROJECT,set=TSET,paths=_several(_path,50),game=_path),
    "textures.room":Method("texture_set_room",project=PROJECT,set=TSET),"textures.clean-plan":Method("texture_set_clean_plan",project=PROJECT,set=TSET,what=_several(_CLEAN,6),zips=_several(_path,50)),"textures.clean":Method("texture_set_clean",True,project=PROJECT,set=TSET,what=_several(_CLEAN,6),approve=_match("[0-9a-f]{12}","approval"),zips=_several(_path,50)),
    "textures.sets":Method("texture_sets",project=PROJECT),"textures.set":Method("texture_set",project=PROJECT,set=TSET),"textures.plan":Method("texture_set_plan",project=PROJECT,set=TSET),"textures.files":Method("texture_set_files",project=PROJECT,set=TSET,limit=_whole(1,200),offset=_whole(0,10**6),only=_one("planned","ready","missing","failed","out","hidden"),find=_text(200),**_WHICH),
    "textures.preview":Method("texture_set_preview",True,project=PROJECT,set=TSET,path=_text(400,"name"),results=_flag),"textures.state":Method("texture_set_state",project=PROJECT,set=TSET,device=_one("cpu","gpu")),"textures.results":Method("texture_set_results",project=PROJECT,set=TSET,limit=_whole(1,200),offset=_whole(0,10**6)),"textures.run":Method("texture_set_run",True,project=PROJECT,set=TSET,device=_one("cpu","gpu"),sample=_flag,compare=_flag,control=_flag,**_TRIAL),"textures.wish":Method("texture_set_wish",project=PROJECT,set=TSET,text=_text(500)),"textures.wish-take":Method("texture_set_wish_take",True,project=PROJECT,set=TSET,text=_text(500)),"textures.versions":Method("texture_versions",project=PROJECT),"textures.methods":Method("texture_set_methods",project=PROJECT,set=TSET,**_TRIAL),"textures.open-copy":Method("texture_set_open",project=PROJECT,set=TSET),"textures.compared":Method("texture_set_compared",project=PROJECT,set=TSET),"textures.pause":Method("texture_set_pause",True,project=PROJECT,set=TSET),"textures.go-on":Method("texture_set_go_on",True,project=PROJECT,set=TSET),"textures.export":Method("texture_set_export",True,project=PROJECT,set=TSET,folder=_path),"textures.add":Method("texture_set_add",True,project=PROJECT,path=_path),"textures.scan":Method("texture_set_scan",True,project=PROJECT,set=TSET),"textures.stop":Method("texture_set_stop",True,project=PROJECT,set=TSET),"textures.forget":Method("texture_set_forget",True,project=PROJECT,set=TSET),
    "textures.decide":Method("texture_set_decide",True,project=PROJECT,set=TSET,what=_one(*_CLASS,"skip","back","hide","auto","classic","plan"),**_WHICH),"textures.settle":Method("texture_set_settle",True,project=PROJECT,set=TSET,scale=_one(1,2,4),method=_one("best","classic"),format=_one("same","png","dds"),off=_several(_one(*_CLASS),6),maps=_MAPS,goal=_GOAL,profile=TPROFILE,model=_net("color","auto"),tones=_one("source","model"),normal_model=_net("normal","none")),
    "diagnostics.overview":Method("diagnostics_overview",hours=_whole(1,720)),"diagnostics.search":Method("diagnostics_search",level=_one(*diagnostics.LEVELS),part=_one(*diagnostics.PARTS),project=PROJECT,task=_match("[A-Za-z0-9-]{1,60}","task"),op=_match("[0-9a-f]{12}","operation"),text=_text(200),hours=_whole(1,8760),before=_match(r"[0-9.]{1,20}@[A-Za-z0-9-]{8,80}:[0-9]{1,9}","place"),limit=_whole(1,500)),
    "diagnostics.around":Method("diagnostics_around",ref=REF),"diagnostics.crash":Method("diagnostics_crash",crash=_match("S-[0-9]{8}-[0-9]{6}-[a-z]+-[0-9]+-[0-9a-f]{4}","report")),"diagnostics.report":Method("diagnostics_report",error=lambda v:_object(v,40000)),"diagnostics.open":Method("diagnostics_open"),
    **{f"diagnostics.{n}":Method(f"diagnostics_{n.replace('-','_')}",n=="clear",**({"until":_moment} if n=="clear" else {}),level=_one(*diagnostics.LEVELS),part=_one(*diagnostics.PARTS),project=PROJECT,op=_match("[0-9a-f]{12}","operation"),text=_text(200),hours=_whole(1,8760),older=_whole(1,87600)) for n in ("clear-plan","clear")},
    "diagnostics.change":Method("diagnostics_change",True,limit_mb=_whole(*diagnostics.LIMITS),level=_one("INFO","DEBUG","TRACE"),minutes=_whole(1,1440)),"diagnostics.seen":Method("diagnostics_seen",True),
    "diagnostics.prepare":Method("diagnostics_prepare",True,ref=REF,hours=_whole(1,8760),project=PROJECT),"diagnostics.look":Method("diagnostics_look",pack=PACK,part=_text(120,"part"),offset=_whole(0,10**8)),"diagnostics.save":Method("diagnostics_save",True,pack=PACK,parts=_several(_text(120,"part"),20),folder=_path),
}

_PART={"chats":"agents","agents":"agents","teams":"agents","notes":"agents","games":"games","compat":"games","mods":"workshop","workshop":"workshop","packages":"builds","drive":"drive","backup":"backup","results":"drive","cloud":"cloud","jobs":"worker","workers":"worker","tools":"tools","setup":"setup","hardware":"hardware"}
_OFTEN={"activity.now","updates.overview","notices.list","notices.add","captures.state","hardware.sample","hardware.history","drive.now","backup.now","mods.download-state","projects.list","jobs.list","chats.show","teams.show","workshop.show","diagnostics.search","diagnostics.overview","diagnostics.report"}  # asked again and again by the open page
def _told(name,m,service,params):
    """One request with its duration in the log: what changes something always, what only reads when it is slow or fails. Never its parameters."""
    p=params if isinstance(params,dict) else {};task=next((p[k] for k in ("job","work","chat","team","game") if isinstance(p.get(k),str)),None);who={"part":_PART.get(name.partition(".")[0],"engine"),"project":p.get("project") if isinstance(p.get("project"),str) else None}
    with diagnostics.operation(name,level="INFO" if m.changes else "TRACE" if name in _OFTEN else "DEBUG",slow=None if name=="chats.show" else 3,quiet=(NotFound,) if name=="images.show" else (),task=task,**who) as seen:  # a small picture can be asked for while its file is being removed
        r=m.call(service,params)
        if isinstance(r,dict):seen.update({k:r[k] for k in ("status","total") if isinstance(r.get(k),(str,int))});new=r.get("job_id") or r.get("chat") or r.get("id");seen.update({"task":new} if task is None and isinstance(new,str) and re.fullmatch("[A-Z]-[0-9a-f]{16,24}",new) else {})
        return r
def answer(service,line):
    """One answer for one line. Never raises for bad input."""
    ident=None;op=[]
    try:
        try:d=json.loads(line)
        except (ValueError,RecursionError):raise ValueError("Expected one JSON object per line") from None
        if not isinstance(d,dict) or set(d)-{"id","method","params"} or type(d.get("id")) is not int:raise ValueError("Expected id, method and params")
        ident=d["id"];m=METHODS.get(d.get("method")) if isinstance(d.get("method"),str) else None
        if m is None:raise ValueError("Unknown method")
        op.append(uuid.uuid4().hex[:12])
        with diagnostics.within(op[0]):return {"id":ident,"result":_told(d["method"],m,service,d.get("params") or {})}
    except NeedsConfirmation as e:code,text="needs_confirmation",e
    except WorkerFailed as e:code,text="system",e
    except NotFound as e:code,text="not_found",e
    except credentials.NoStore as e:code,text="no_store",e
    except ValueError as e:code,text="invalid",e
    except (OSError,subprocess.SubprocessError) as e:code,text="system",f"{type(e).__name__}: {getattr(e,'strerror',None) or e}"
    except Exception as e:  # a fault in the engine must not end the window
        print(f"studio: {type(e).__name__}: {e}",file=sys.stderr,flush=True);code,text="internal",type(e).__name__
    # The window offers the way to the log for what is not the fault of the person.
    return {"id":ident,"error":{"code":code,"message":str(text)[:1000],**({"op":op[0]} if op and code in ("system","internal") and diagnostics.session() else {})}}

def serve(source,target,service=None):
    """Answer until the input ends. Answers can come in another order than the questions."""
    if service is None:service=Service();service.backups.watch(service.projects);updater.stay()
    lock=threading.Lock();pool=ThreadPoolExecutor(8)  # one can wait for the next part of an answer
    def work(line):
        data=(json.dumps(answer(service,line),ensure_ascii=True)+"\n").encode()
        with lock:
            try:target.write(data);target.flush()
            except (OSError,ValueError):pass  # the window is gone
    while line:=source.readline(MAX_LINE+1):
        if len(line)>MAX_LINE:
            while line and not line.endswith(b"\n"):line=source.readline(MAX_LINE+1)
            work(b"");continue
        if line.strip():pool.submit(work,line)
    if hasattr(service,"close"):service.close()
    pool.shutdown(wait=True,cancel_futures=True)

def main(args):
    part={"--worker":"worker","--cloud":"cloud","--install":"setup","--uninstall":"setup","--setup":"setup","--agent":"setup"}.get(args[0]) if args else "engine";code=None
    if part:diagnostics.begin(part)
    try:
        if part=="engine":diagnostics.looked.clear();threading.Thread(target=diagnostics.first_look,daemon=True).start()
        code=_main(args);return code
    finally:
        if code is not None:diagnostics.end(code)  # after an exception, the missing end is the crash
def _main(args):
    if len(args)==2 and args[0]=="--worker":return run_worker(args[1])
    if len(args)==5 and args[0]=="--cloud" and args[1] in ("create","remove"):return run_cloud(*args[1:])
    if len(args)==3 and args[0]=="--install":return run_install(*args[1:])
    if len(args)==3 and args[0]=="--uninstall":return run_uninstall(*args[1:])
    if len(args)==3 and args[0]=="--agent" and args[1] in agents.PROVIDERS and re.fullmatch("[0-9a-f]{12}",args[2]):return run_agent(*args[1:])
    if len(args)==3 and args[0]=="--setup" and args[1] in ("ghidra","no-ghidra") and args[2] in ("none","cpu","gpu"):return run_setup(*args[1:])
    if args:print("Use reverseforge studio-engine",file=sys.stderr);return 2
    out=sys.stdout.buffer;sys.stdout=sys.stderr  # nothing else may write between the answers
    serve(os.fdopen(take_input(),"rb"),out);return 0

if __name__=="__main__":raise SystemExit(main(sys.argv[1:]))
