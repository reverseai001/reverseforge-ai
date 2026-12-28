"""ReverseForge Studio: a page on this computer over the same commands as the terminal.

The server answers only on the loopback address, only to its own page, and only with the key of this start. Every
change runs a command of the command line in a separate process, so nothing exists only here, and a crash of a command
cannot stop the Studio. See docs/STUDIO.md.
"""
import collections
import hmac
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer
from . import __version__,cache,capabilities,flow,hardware,jobs,projects,stores,worker
from .artifacts import _inside,_load
from .evidence import load_object
from .largefiles import MIB

WEB=Path(__file__).parent/"studio_web"
SCRIPTS=Path(__file__).resolve().parents[1]/"scripts"
PAGES={"/":("index.html","text/html; charset=utf-8"),**{"/"+x:(x,"text/javascript; charset=utf-8") for x in ("app.js","ui.js","pages.js","textures.js","setup.js")},"/app.css":("app.css","text/css; charset=utf-8"),"/icon.svg":("icon.svg","image/svg+xml"),"/icons.svg":("icons.svg","image/svg+xml")}
HEADERS={"Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","Cache-Control":"no-store","Cross-Origin-Resource-Policy":"same-origin"}
BODY=MIB
QUIET=600  # seconds without a page and without work, after which the Studio ends
VIEW=16*MIB
IMAGE=64*MIB
IMAGES=(".png",".jpg",".jpeg",".webp",".bmp")
ROADMAP=Path(__file__).resolve().parents[1]/"docs/roadmap.json"
PROJECT=re.compile(r"[a-z0-9][a-z0-9-]{0,63}")

def workspace():return Path.home()/"ReverseForge"/"projects"

def project_list(folder):
    """Private projects directly below a folder."""
    out=[]
    for p in sorted(folder.iterdir()) if folder.is_dir() else []:
        if not (p/"project.json").is_file():continue
        try:s=projects.status(p);out.append({"name":p.name,"path":str(p),"title":s["title"],"project_id":s["project_id"]})
        except (ValueError,OSError) as e:out.append({"name":p.name,"path":str(p),"problem":str(e)[:200]})
    return out

# ---- commands. Each entry: how it runs, and the arguments of the command line for checked values.
# now: wait for the answer; task: runs in the background with a log; worker: like task, and ends when the Studio does

class Bad(ValueError):pass

def _text(low,high,pattern=None):
    def check(v):
        if not isinstance(v,str) or not low<=len(v)<=high or not v.isprintable() or v.startswith("-") or pattern and not re.fullmatch(pattern,v):raise Bad("Invalid value")
        return v
    return check
def _of(*words):
    def check(v):
        if v not in words:raise Bad("Invalid value")
        return v
    return check
def _whole(low,high):
    def check(v):
        if type(v) is not int or not low<=v<=high:raise Bad("Invalid number")
        return str(v)
    return check
def _yes(v):
    if v is not True:raise Bad("This needs your confirmation")
    return v
_count=_whole(0,10**6)
_JOB=_text(26,26,r"J-[0-9a-f]{24}");_KEY=_of("gemini","nexus","github");_FLAG=_of(True,False)
def _ids(v):
    if not isinstance(v,list) or not 1<=len(v)<=100:raise Bad("Choose at least one file")
    return [_text(18,18,r"A-[0-9a-f]{16}")(x) for x in v]
_shared=lambda a:["--shared"] if a.get("shared") else []
_script=lambda name,*a:[str(SCRIPTS/name),*a]

COMMANDS={
    # name: (kind, fields, optional fields, arguments)
    "project-init":("now",{"name":_text(1,64,PROJECT.pattern),"title":_text(1,150),"authorized":_yes},{},lambda a:["project-init",a["new"],"--slug",a["name"],"--title",a["title"],"--authorized"]),
    "project-mode":("now",{"project":1,"mode":_of(*jobs.MODES)},{"store":_of("gdrive:","none"),"cache_gb":_whole(0,4000),"share_private":_FLAG},lambda a:["project-mode",a["root"],"--mode",a["mode"],*(["--store",a["store"]] if "store" in a else []),*(["--cache-bytes",str(int(a["cache_gb"])*10**9)] if "cache_gb" in a else []),*([] if "share_private" not in a else ["--share-private"] if a["share_private"] else ["--keep-private"])]),
    # Only the owner speaks here: agents record their own steps with project-task.
    "project-task":("now",{"project":1,"task":_text(1,64,PROJECT.pattern),"action":_of("add","approve","release"),"note":_text(1,1000),"revision":_count},{"priority":_whole(1,5)},lambda a:["project-task",a["root"],a["task"],a["action"],"--project-id",projects.status(Path(a["root"]))["project_id"],"--revision",a["revision"],"--actor","human","--note",a["note"],*(["--priority",a["priority"]] if "priority" in a else [])]),
    "project-overview":("now",{"project":1},{},lambda a:["project-overview",a["root"],"--online"]),
    "project-rebuild":("task",{"name":_text(1,64,PROJECT.pattern),"authorized":_yes},{"id":_text(32,32,"[0-9a-f]{32}")},lambda a:["project-rebuild",a["new"],*(["--project",a["id"]] if "id" in a else []),"--authorized"]),
    "job-start":("now",{"project":1,"type":_of(*worker.TYPES),"ids":_ids,"authorized":_yes},{"max_functions":_whole(1,5000)},lambda a:["job-start",a["root"],a["type"],*(x for i in a["ids"] for x in ("--id",i)),*(["--param","max_functions="+a["max_functions"]] if a["type"]=="decompile" and "max_functions" in a else []),"--authorized"]),
    "job-show":("now",{"project":1,"job":_JOB},{"shared":_FLAG},lambda a:["job-show",a["root"],a["job"],*_shared(a)]),
    "job-cancel":("now",{"project":1,"job":_JOB},{"shared":_FLAG},lambda a:["job-cancel",a["root"],a["job"],*_shared(a)]),
    "job-retry":("now",{"project":1,"job":_JOB},{"shared":_FLAG},lambda a:["job-retry",a["root"],a["job"],*_shared(a)]),
    "job-fetch":("task",{"project":1,"job":_JOB},{},lambda a:["job-fetch",a["root"],a["job"]]),
    "results-save":("task",{"project":1,"authorized":_yes},{"fetch":_FLAG},lambda a:["results-save",a["root"],*(["--fetch"] if a.get("fetch") else []),"--authorized"]),
    "results-restore":("task",{"project":1,"job":_JOB,"authorized":_yes},{},lambda a:["results-restore",a["root"],a["job"],"--authorized"]),
    "work-here":("worker",{"project":1,"authorized":_yes},{},lambda a:["work-here",a["root"],"--idle-seconds","86400","--follow-stdin","--authorized"]),
    "credential-set":("now",{"name":_KEY,"value":_text(8,2400)},{},lambda a:["credential-set",a["name"],"--stdin"]),
    "credential-delete":("now",{"name":_KEY},{},lambda a:["credential-delete",a["name"]]),
    "credential-check":("now",{"name":_KEY},{},lambda a:["credential-check",a["name"],"--allow-network"]),
    "drive-connect":("task",{"client":_text(20,20000),"authorized":_yes},{"folder":_text(10,300)},lambda a:["drive-connect","--client-file",a["file"],*(["--folder",a["folder"]] if "folder" in a else ["--own-folder"]),"--allow-network"]),
    "drive-status":("now",{},{},lambda a:["drive-status","--allow-network"]),
    "drive-disconnect":("now",{},{},lambda a:["drive-disconnect","--allow-network"]),
    "drive-pilot":("task",{"authorized":_yes},{},lambda a:_script("drive-pilot.py","--mib","40","--authorized")),
    "shared-pilot":("task",{"authorized":_yes},{},lambda a:_script("shared-pilot.py","--authorized")),
    "setup-tools":("task",{"authorized":_yes},{},lambda a:_script("setup-worker.py","--into",str(capabilities.installation()),"--authorized")),
    "probe-gpu":("task",{},{},lambda a:["capabilities","--probe-gpu"]),
}
PREFS={"project":lambda v:isinstance(v,str) and bool(PROJECT.fullmatch(v)),"theme":lambda v:v in ("dark","oled"),"motion":lambda v:v in ("full","reduced"),"mode":lambda v:v in jobs.MODES,"setup":lambda v:v in ("open","done")}
READS=("project-list","capabilities","credential-list","project-status","artifact-list","job-list","project-mode","project-history","hardware","roadmap")  # what state() and project() show

def _python():
    p=Path(sys.executable);q=p.with_name("python.exe");return str(q if p.name.lower()=="pythonw.exe" and q.is_file() else p)
def _start(argv,**kw):
    env={**os.environ,**capabilities.tool_environment(),"PYTHONUTF8":"1","PYTHONUNBUFFERED":"1","PYTHONPATH":os.pathsep.join(x for x in sys.path if x)}
    extra={"creationflags":subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {"start_new_session":True}
    head=[] if argv[0].endswith(".py") else ["-m","reverseforge.cli"]
    return subprocess.Popen([_python(),*head,*argv],cwd=SCRIPTS.parent,env=env,**extra,**kw)

class Task:
    """A command in the background, with the end of its output."""
    def __init__(self,name,argv,project=None,hold=False,after=None):
        self.id=secrets.token_hex(6);self.name=name;self.project=project;self.hold=hold;self.lines=collections.deque(maxlen=300);self.state="running";self.started=time.time();self.ended=None;self.asked=False
        self.p=_start(argv,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        if not hold:self.p.stdin.close()
        def read():
            for b in iter(lambda:self.p.stdout.readline(8192),b""):self.lines.append(b.decode(errors="replace").rstrip()[:2000])
            code=self.p.wait();self.p.stdout.close()
            try:
                if after:after(code)
            finally:self.ended=time.time();self.state="stopped" if self.asked else "done" if code==0 else "failed"
        self.reader=threading.Thread(target=read,daemon=True);self.reader.start()
    def stop(self):
        """A worker gives its job back when its input closes. Everything else is ended."""
        self.asked=True
        if self.hold:
            try:self.p.stdin.close()
            except OSError:pass
        elif self.p.poll() is None:worker._end_tree(self.p.pid)
    def show(self,log=False):return {"id":self.id,"name":self.name,"project":self.project,"state":"stopping" if self.asked and self.state=="running" else self.state,"started":self.started,"ended":self.ended,"last":next((x for x in reversed(self.lines) if x.strip()),""),**({"log":list(self.lines)} if log else {})}

class Studio:
    def __init__(self,folder=None):
        self.folder=Path(folder or workspace()).expanduser().resolve();self.launch=secrets.token_urlsafe(32);self.key=None;self.lock=threading.Lock();self.writing=threading.Lock();self.tasks={};self.seen=time.monotonic();self.facts=(0,None);self.monitor=hardware.Monitor(Path.home());self.load=collections.deque(maxlen=90);self.online={};self.over=threading.Event()
    # ---- what the page shows
    def _notes(self):
        from .drive import state_home
        return state_home()/"studio.json"
    def notes(self):
        try:
            d=json.loads(self._notes().read_text(encoding="utf-8"));return {k:v for k,v in d.items() if k in ("drive-pilot","shared-pilot") and isinstance(v,str) or k in PREFS and PREFS[k](v)} if isinstance(d,dict) else {}
        except (OSError,ValueError):return {}
    def note(self,**new):
        with self.writing:p=self._notes();stores._write(p.parent,p,{**self.notes(),**new})
    def prefer(self,given):
        """Choices of the page itself. They change nothing in a project."""
        if not isinstance(given,dict) or not given or any(k not in PREFS or not PREFS[k](v) for k,v in given.items()):raise Bad("Unknown preference")
        self.note(**given);return self.notes()
    def state(self):
        with self.lock:
            at,caps=self.facts
            if caps is None or time.monotonic()-at>60:caps=self._facts();self.facts=(time.monotonic(),caps)
            caps,keys,connected=caps
            tasks=[t.show() for t in self.tasks.values()]
        ghidra="ghidra" in caps["tools"];place=capabilities.installation()
        return {"version":__version__,"workspace":str(self.folder),"projects":[self._brief(p) for p in project_list(self.folder)],"computer":caps,"drive_connected":connected,"credentials":keys,"tools":{"ghidra":ghidra,"can_install":place is not None and SCRIPTS.is_dir() and not ghidra},"pilots":SCRIPTS.is_dir(),"notes":self.notes(),"tasks":tasks}
    def _brief(self,p):
        """A project for the first page: mode, jobs, what is stored, and the work of the agents."""
        if "problem" in p:return p
        try:
            root=Path(p["path"]);s=flow.settings(root);items=_load(root)["items"];ledger=projects.status(root);online=self.online.get(p["name"]);kinds=[Path(x["path"]).suffix.lower() for x in items if x["path"].startswith("inputs/")]
            rows=[self._job(j,False) for j in jobs.Queue(root).list()] if (root/jobs.QUEUE).is_file() else []
            # A job of the shared queue that ran here is known from the other side; it never appears in both.
            rows+=[self._job(j,True) for j in (online or {}).get("jobs",[])]
            kind="android" if ".apk" in kinds else "textures" if kinds and all(k in IMAGES or k in (".dds",".tga") for k in kinds) else "desktop" if kinds else "empty"
            return {**p,"kind":kind,"mode":s["mode"],"store":s["store"],"files":len(kinds),"bytes":sum(x["size"] for x in items),"stored_bytes":sum(x["size"] for x in items if x["stored"]),"cache_bytes":sum(f.stat().st_size for _,_,f in cache._managed(root,items)),"cache_limit":s["cache_bytes"],"jobs":rows,"workers":(online or {}).get("workers",[]),"online":(online or {}).get("at"),"online_problem":(online or {}).get("problem"),"counts":ledger["counts"],"changed":(root/"project.json").stat().st_mtime}
        except (ValueError,OSError,KeyError,TypeError) as e:return {"name":p["name"],"path":p["path"],"title":p["title"],"problem":str(e)[:200]}
    @staticmethod
    def _job(j,shared):return {**{k:j.get(k) for k in ("job_id","type","mode","state","attempt","progress","error","worker","updated")},"shared":shared}
    def hardware(self):
        """The newest values and the last minutes. Measured only while a page asks."""
        with self.lock:
            if not self.load or time.time()-self.load[-1]["at"]>=1.5:self.load.append(self.monitor.sample())
            return {"now":self.load[-1],"history":[{"at":x["at"],"cpu":x["cpu"],"ram":x["ram_used"],"gpu":x["gpus"][0]["load"] if x["gpus"] else None,"vram":x["gpus"][0]["used_bytes"] if x["gpus"] else None} for x in self.load]}
    def collaboration(self,name):
        """Tasks and history of a project, as the agents and the owner recorded them."""
        root=self.root(name);s=projects.status(root);return {**{k:s[k] for k in ("tasks","counts","revision","next_available")},"events":projects.history(root)["events"][-200:]}
    def roadmap(self):
        if not ROADMAP.is_file():return {"tasks":[]}
        return {"tasks":[{k:t[k] for k in ("id","title","area","status","owner","target","note")} for t in load_object(ROADMAP,4*MIB)["tasks"]]}
    def _record(self,root,job):
        _JOB(job);base=f"runs/jobs/{job}";d=load_object(_inside(root,base+"/job.json")[1],64*MIB);return base,d,worker.check_record(d,job)
    def results(self,name):
        """Finished results by type; for textures, which picture belongs to which original."""
        root=self.root(name);items={x["id"]:x for x in _load(root)["items"]};out=[]
        for job in flow._results(root):
            try:
                base,d,files=self._record(root,job);r={"job_id":job,"type":d["spec"]["type"],"seconds":d["seconds"],"location":d["location"],"bytes":d["bytes"],"inputs":[{"id":x["id"],"path":x["path"]} for x in d["spec"]["inputs"]],"files":[{"path":f["path"],"size":f["size"],"here":_inside(root,f"{base}/out/{f['path']}")[1].is_file()} for f in files[:2000]],"pairs":[]}
                p=_inside(root,base+"/out/batch/batch.json")[1]
                if r["type"]=="texture-2x" and p.is_file():
                    have={f["path"]:f for f in r["files"]}
                    for x in load_object(p,16*MIB)["items"]:
                        f=have.get(f"batch/items/{x['id']}/image.png");o=items.get(Path(x["path"]).stem)
                        if f and o:r["pairs"].append({"id":o["id"],"name":o["path"].rsplit("/",1)[-1],"path":f["path"],"here":f["here"],"before_bytes":o["size"],"after_bytes":f["size"]})
                out.append(r)
            except (ValueError,OSError,KeyError,TypeError):continue
        return {"results":out}
    def picture(self,name,ident):
        """A recorded original, only if it is an image that a browser can show."""
        root=self.root(name);r=next((x for x in _load(root)["items"] if x["id"]==ident),None)
        if r is None or r["size"]>IMAGE or Path(r["path"]).suffix.lower() not in (*IMAGES,".dds",".tga"):raise Bad("This file cannot be shown here")
        p=_inside(root,r["path"])[1]
        if not p.is_file():raise Bad("This file is not on this computer")
        if p.suffix.lower() in IMAGES:return p.read_bytes()
        from .texture_batch import _read  # DDS and TGA: a browser does not know them
        b=io.BytesIO();_read(p)[0].save(b,format="PNG",compress_level=1);return b.getvalue()
    @staticmethod
    def _facts():
        # The JDK of the own installation counts, although this process was started without it.
        c=capabilities.discover(path=capabilities.tool_environment().get("PATH"))
        try:
            from . import credentials
            keys=credentials.overview()
        except (ValueError,OSError) as e:keys={"problem":str(e)}
        return c,keys,flow.connected()
    def root(self,name):
        if not isinstance(name,str) or not PROJECT.fullmatch(name) or not (self.folder/name/"project.json").is_file():raise Bad("Unknown project")
        return self.folder/name
    def project(self,name):
        root=self.root(name);r=flow.overview(root);r["name"]=name;r["path"]=str(root)
        r["items"]=[{**{k:x[k] for k in ("id","path","size","kind","origin","sensitivity")},"stored":bool(x["stored"]),"here":_inside(root,x["path"])[1].is_file()} for x in _load(root)["items"] if not re.match("runs/jobs/",x["path"])];return r
    def file(self,name,job,path):
        """One file of a result, only if its record names it."""
        root=self.root(name);base,_,files=self._record(root,job);f=next((x for x in files if x["path"]==path),None)
        if f is None:raise Bad("Unknown file")
        if f["size"]>(IMAGE if Path(path).suffix.lower() in IMAGES else VIEW):raise Bad("This file is too large to show here")
        p=_inside(root,f"{base}/out/{path}")[1]
        if not p.is_file():raise Bad("The cache limit removed this file. Restore the result first")
        return p.read_bytes()
    # ---- what the page can do
    def command(self,name,given):
        if name not in COMMANDS or not isinstance(given,dict):raise Bad("Unknown action")
        kind,need,may,build=COMMANDS[name];a={}
        if set(given)-set(need)-set(may) or set(need)-set(given):raise Bad("Missing or unknown value")
        for k,v in given.items():
            if k=="project":a["root"]=str(self.root(v))
            else:a[k]=(need.get(k) or may.get(k))(v)
        if name in ("project-init","project-rebuild"):
            self.folder.mkdir(parents=True,exist_ok=True);a["new"]=str(self.folder/a["name"])
        if name=="setup-tools" and (capabilities.installation() is None or not SCRIPTS.is_dir()):raise Bad("Tools can be installed from here only if the Studio was set up with the installer")
        if name.endswith("-pilot") and not SCRIPTS.is_dir():raise Bad("The pilots need the complete program folder")
        if kind=="now":
            p=_start(build(a),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:out,err=p.communicate((a["value"]+"\n").encode() if "value" in a else None,timeout=900)
            except subprocess.TimeoutExpired:worker._end_tree(p.pid);p.communicate();raise ValueError("The command took too long") from None
            try:r=json.loads(out)
            except ValueError:r=None
            if name=="project-overview" and isinstance(r,dict):self.online[given["project"]]={"at":time.time(),**(r["shared"] or {})}
            if name.startswith(("credential","drive")):self.facts=(0,None)
            if p.returncode and r is None:raise ValueError(err.decode(errors="replace").strip().removeprefix("Error: ")[-1000:] or "The command failed")
            return r
        after=None
        if name=="drive-connect":
            fd,a["file"]=tempfile.mkstemp(prefix="rf-client-",suffix=".json")  # readable only for this user
            with os.fdopen(fd,"w",encoding="utf-8",newline="\n") as f:f.write(a["client"])
            def after(code,p=Path(a["file"])):p.unlink(missing_ok=True);self.facts=(0,None)
        elif name.endswith("-pilot"):
            def after(code):
                if code==0:self.note(**{name:time.strftime("%Y-%m-%d")})
        elif name=="setup-tools":
            def after(code):self.facts=(0,None)
        project=given.get("project")
        with self.lock:
            if any(t.state=="running" and t.name==name and t.project==project for t in self.tasks.values()):
                if after and name=="drive-connect":after(1)
                raise Bad("This is already running")
            for k in [k for k,t in self.tasks.items() if t.state!="running"][:-30]:del self.tasks[k]
            try:t=Task(name,build(a),project,kind=="worker",after)
            except OSError:
                if after and name=="drive-connect":after(1)
                raise
            self.tasks[t.id]=t
        return {"task":t.id}
    def upload(self,name,file,size,read):
        """Copy a file that the user chose into inputs/ of a project. It is never started."""
        root=self.root(name)
        if not re.fullmatch(r"[^\x00-\x1f/\\:*?\"<>|]{1,150}",file) or file.strip(". ")!=file or re.match(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\.|$)",file):raise Bad("Rename the file: this name cannot be used on Windows")
        final=_inside(root,"inputs/"+file)[1]
        if final.exists():raise Bad("The project already has a file with this name")
        stores._room(root,size);stores._make(root,root/"private/partial");fd,t=tempfile.mkstemp(prefix="upload-",dir=root/"private/partial");t=Path(t)
        try:
            with os.fdopen(fd,"wb") as f:
                while size:
                    b=read(min(MIB,size))
                    if not b:raise Bad("The file did not arrive completely")
                    f.write(b);size-=len(b)
            if final.exists():raise Bad("The project already has a file with this name")
            stores._make(root,final.parent);os.replace(t,final)
        finally:t.unlink(missing_ok=True)
        return final
    def add(self,name,file,origin,private,size,read):
        _text(1,300)(origin);final=self.upload(name,file,size,read);p=_start(["artifact-add",str(self.root(name)),"inputs/"+file,"--origin",origin,"--sensitivity","private" if private else "shareable","--authorized"],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE);out,err=p.communicate()
        if p.returncode:final.unlink(missing_ok=True);raise ValueError(err.decode(errors="replace").strip()[-500:])
        return json.loads(out)
    def busy(self):return any(t.state=="running" for t in list(self.tasks.values()))
    def quit(self):
        for t in list(self.tasks.values()):
            if t.state=="running":t.stop()
        for t in list(self.tasks.values()):t.reader.join(20)
        self.over.set()

class Server(ThreadingHTTPServer):
    daemon_threads=True
    def server_bind(self):TCPServer.server_bind(self);self.server_name,self.server_port=self.server_address[:2]
    def handle_error(self,request,address):pass  # a closed page is not an error

def _page(studio):
    class Page(BaseHTTPRequestHandler):
        protocol_version="HTTP/1.1";timeout=60;server_version="ReverseForge";sys_version=""
        def log_message(self,*a):pass
        def answer(self,status,body,kind="application/json"):
            if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode()
            self.send_response(status)
            for k,v in {**HEADERS,"Content-Type":kind,"Content-Length":str(len(body))}.items():self.send_header(k,v)
            if status>=400:self.send_header("Connection","close");self.close_connection=True
            self.end_headers();self.wfile.write(body)
        def mine(self):
            """Only this address, so that another web page cannot reach the Studio through a name that points here."""
            here=f"127.0.0.1:{self.server.server_port}";return self.headers.get("Host")==here and self.headers.get("Origin") in (None,"http://"+here) and self.headers.get("Sec-Fetch-Site") in (None,"same-origin","none")
        def known(self):
            k=self.headers.get("X-RF-Key","").encode();ok=studio.key is not None and hmac.compare_digest(k,studio.key.encode())
            if ok:studio.seen=time.monotonic()
            return ok
        def do_GET(self):
            if not self.mine():return self.answer(403,{"error":"Forbidden"})
            page=PAGES.get(self.path)
            if page:return self.answer(200,(WEB/page[0]).read_bytes(),page[1])
            self.api(None)
        def do_POST(self):
            if not self.mine():return self.answer(403,{"error":"Forbidden"})
            n=self.headers.get("Content-Length","")
            if not n.isdigit() or self.headers.get("Transfer-Encoding"):return self.answer(411,{"error":"Length needed"})
            self.api(int(n))
        def api(self,size):
            u=urllib.parse.urlsplit(self.path);q={k:v[0] for k,v in urllib.parse.parse_qs(u.query).items()};path=u.path
            try:
                if path=="/api/session" and size is not None and size<=1000:
                    given=json.loads(self.rfile.read(size)).get("launch","")
                    with studio.lock:
                        # The key in the address works once. What the page uses afterwards never appears in an address.
                        if studio.launch is None or not hmac.compare_digest(str(given).encode(),studio.launch.encode()):return self.answer(403,{"error":"Forbidden"})
                        studio.launch=None;studio.key=secrets.token_urlsafe(32)
                    return self.answer(200,{"key":studio.key})
                if not self.known():return self.answer(403,{"error":"Forbidden"})
                if size is None:
                    if path=="/api/state":return self.answer(200,studio.state())
                    if path=="/api/hardware":return self.answer(200,studio.hardware())
                    if path=="/api/collaboration":return self.answer(200,studio.collaboration(q.get("name")))
                    if path=="/api/results":return self.answer(200,studio.results(q.get("name")))
                    if path=="/api/roadmap":return self.answer(200,studio.roadmap())
                    if path=="/api/picture":return self.answer(200,studio.picture(q.get("project"),q.get("id")),"application/octet-stream")
                    if path=="/api/project":return self.answer(200,studio.project(q.get("name")))
                    if path=="/api/task":
                        t=studio.tasks.get(q.get("id"))
                        return self.answer(200,t.show(True)) if t else self.answer(404,{"error":"Unknown task"})
                    if path=="/api/file":return self.answer(200,studio.file(q.get("project"),q.get("job",""),q.get("path","")),"application/octet-stream")
                    return self.answer(404,{"error":"Not found"})
                if path=="/api/upload":
                    if q.get("authorized")!="yes":raise Bad("This needs your confirmation")
                    return self.answer(200,studio.add(q.get("project"),q.get("file",""),q.get("origin",""),q.get("private")!="no",size,self.rfile.read))
                if size>BODY:return self.answer(413,{"error":"Too large"})
                d=json.loads(self.rfile.read(size) or b"{}")
                if path.startswith("/api/do/"):return self.answer(200,studio.command(path[8:],d))
                if path=="/api/prefer":return self.answer(200,studio.prefer(d))
                if path=="/api/stop":
                    t=studio.tasks.get(d.get("id"))
                    if t is None:raise Bad("Unknown task")
                    t.stop();return self.answer(200,{"status":"stopping"})
                if path=="/api/quit":
                    if studio.busy() and d.get("stop") is not True:raise Bad("Something is still running")
                    self.answer(200,{"status":"ending"});threading.Thread(target=studio.quit).start();return
                self.answer(404,{"error":"Not found"})
            except (ValueError,OSError,KeyError,TypeError,AttributeError) as e:self.answer(400,{"error":str(e)[:1000] or type(e).__name__})
    return Page

def _open(url):
    """In a window of its own if Edge or Chrome is there, otherwise in the default browser."""
    places=[Path(b)/p for b in (os.environ.get(x) for x in ("ProgramFiles(x86)","ProgramFiles","LOCALAPPDATA")) if b for p in ("Microsoft/Edge/Application/msedge.exe","Google/Chrome/Application/chrome.exe")] if os.name=="nt" else []
    exe=next((str(p) for p in places if p.is_file()),None)
    if exe:
        try:subprocess.Popen([exe,"--app="+url],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);return True
        except OSError:pass
    return webbrowser.open(url)

def serve(folder=None,*,show=_open,ready=None):
    """Run until the page asks to end, or until nobody uses it and nothing runs."""
    studio=Studio(folder)
    with Server(("127.0.0.1",0),_page(studio)) as server:
        url=f"http://127.0.0.1:{server.server_port}/#{studio.launch}";t=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":0.2},daemon=True);t.start()
        if ready:ready(studio,url)
        try:
            show(url)
            while not studio.over.wait(1):
                if studio.busy():studio.seen=max(studio.seen,time.monotonic()-QUIET/2)
                elif time.monotonic()-studio.seen>QUIET:break
        except KeyboardInterrupt:pass
        finally:studio.quit();server.shutdown();t.join(5)
