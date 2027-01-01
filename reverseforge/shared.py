"""A queue in the connected Google Drive, shared by workers in the cloud and on the owner's computer.

Nothing listens for connections: every side only asks Google. Drive has no transactions, but it creates a file with a
given ID only once. Two decisions use that:

- Each attempt of a job has one ID, chosen when the job is submitted. Who creates that file has the attempt.
- Each job has one ID for its outcome. The first file with it decides: done, failed or cancelled. So a job that was
  cancelled is never published, and a job never has two results.

Times are Google's, taken from its answers, so a wrong clock on one computer does no harm. See docs/WORKERS.md.
"""
import json
import os
import re
import time
import uuid
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from . import policy,projects,stores
from .artifacts import REGISTER,_inside,_load
from .drive import NotReachable,_FID,state_home
from .evidence import digest_bytes
from .jobs import LOCATIONS,LostLease,Queue,check,why_not
from .largefiles import MIB

LEASE=600
BEAT=60
MARGIN=120  # without any answer from Google, a worker gives up this long before its lease ends
HAS=("ghidra","java","jdk17","jadx","apktool","ilspycmd","texconv","gcc","cmake","dotnet","pillow","torch","spandrel","numpy","x2plus","x4plus","etcpak","capstone")  # what a worker tells about itself
NETS=("ultrasharp-v2","pbrify-v4","pbrify-span-v4","realistic-rescaler")  # a mark of their own: one property of Drive holds 124 bytes
SEEN=300
SPARE=10    # attempts that were given back do not count, but use an ID
POLL=30
_CLOSED=("done","failed","cancelled")

class _Pulse(list):
    """A budget for stores.put and get without a limit, which calls tick before each part."""
    def __init__(self,tick):super().__init__([None]);self.tick=tick
    def __getitem__(self,i):self.tick();return None

def _clip(key,text):
    """Text that fits into one private property of a Drive file."""
    b=" ".join(str(text).split()).encode()[:120-len(key)];return b.decode(errors="ignore")

def _identity():
    """A random name for this computer, the same each time. Kept outside of projects."""
    p=state_home()/"worker.json"
    try:i=json.loads(p.read_text()).get("id","")
    except (OSError,ValueError,AttributeError):i=""
    if not isinstance(i,str) or not re.fullmatch(r"[0-9a-f]{12}",i):i=uuid.uuid4().hex[:12];p.write_text(json.dumps({"id":i})+"\n",encoding="utf-8",newline="\n")
    return i

def _number(v):return int(v) if isinstance(v,str) and re.fullmatch(r"[0-9]{1,12}",v) else None

# ---- the page for people

_TYPES={"inspect":"Inspecionar","outline":"Mapear classes e dependências","map":"Mapear funções e chamadas","source":"Gerar código-fonte","decompile":"Descompilar","compile":"Compilar mod em C#","android-build":"Compilar app Android","texture-2x":"Ampliar texturas 2x","texture-upscale":"Ampliar texturas","texture-set":"Processar pasta de texturas","package-study":"Estudar pacote de jogo","package-change":"Trocar arquivos em um pacote de jogo","package-graphics":"Melhorar os gráficos de um pacote de jogo"}
_STATES={"queued":"na fila","running":"em execução","done":"concluída","failed":"falhou","cancelled":"cancelada"}
def progress_text(title,rows,workers,now):
    """Plain text in Portuguese. It names no file of the project, unless the reason of a failure does."""
    at=time.strftime("%d/%m/%Y %H:%M",time.gmtime(now-3*3600));n={s:sum(r["state"]==s for r in rows) for s in _STATES};on=[w for w in workers if w["on"]]
    out=["ReverseForge AI: "+title,f"Atualizado em {at} (horário de Brasília)","","Tarefas: "+", ".join(f"{n[s]} {t}" for s,t in _STATES.items()),"Workers ativos: "+(", ".join(f"{sum(w['location']==k for w in on)} {t}" for k,t in (("cloud","na nuvem"),("local","em computador próprio"))) if on else "nenhum"),""]
    for r in sorted(rows,key=lambda r:list(_STATES).index(r["state"]) if r["state"]!="running" else -1)[:100]:
        p=r["progress"];out.append(f"- {_TYPES.get(r['type'],r['type'] or 'Tarefa')} ({r['job_id'][:10]}): {_STATES[r['state']]}"+(f", {p['done']} de {p['total']}" if p and r["state"]=="running" else "")+(f". Motivo: {r['error']}" if r["error"] and r["state"]=="failed" else ""))
    return "\n".join(out+["","Esta página é escrita pelos workers cerca de uma vez por minuto. Se o horário acima parou, nenhum worker está ativo. Mudar este texto não muda nenhuma tarefa."])+"\n"

# ---- a project on another computer

def _manifest(store):
    m=store.current("manifest")
    if m is None:raise ValueError("The store has no manifest yet. Store a file of this project first with transfer-run")
    if m.get("kind")!="store-manifest" or m.get("schema_version")!=1 or m.get("project_id")!=store.project or m.get("store_id")!=store.id or not isinstance(m.get("files"),list):raise ValueError("The manifest does not belong to this project")
    return m

def _merge(root,store):
    """Add the files of the manifest that the register does not know. Contents are not fetched."""
    m=_manifest(store);keys={"id","path","size","sha256","kind","origin","sensitivity"}
    with projects._lock(root):
        d=_load(root);known={r["id"] for r in d["items"]};old=len(d["items"])
        for f in m["files"]:
            if not isinstance(f,dict) or set(f)!=keys:raise ValueError("Damaged manifest")
            if f["id"] not in known:d["items"].append({**f,"added":date.today().isoformat(),"keep_until":None,"stored":[store.id]});known.add(f["id"])
        if len(d["items"])!=old:
            # Checked like any other register before it takes the place of the old one.
            p=root/REGISTER;before=p.read_bytes() if p.exists() else None;stores._write(root,p,d)
            try:_load(root)
            except (ValueError,KeyError,TypeError):
                if before is None:p.unlink()
                else:p.write_bytes(before)
                raise ValueError("Damaged manifest") from None
    return len(d["items"])-old

def available():
    """Projects in the connected folder: ID and folder name."""
    place=stores.place("gdrive:");s=stores.provider("drive")(place["path"],"0"*32).open()
    return [{"project_id":(f.get("appProperties") or {}).get("rfProject"),"folder":f.get("name")} for f in s._projects()]

def rebuild(folder,project=None,*,authorized):
    """Make a project folder on this computer from the manifest in Drive. Files come later, one by one, when needed."""
    if not authorized:raise ValueError("Explicit authorization required")
    if project is None:
        rows=available()
        if len(rows)!=1:raise ValueError("Choose a project with --project: "+(", ".join(f"{r['project_id']} ({r['folder']})" for r in rows) or "none is stored yet"))
        project=rows[0]["project_id"]
    if not isinstance(project,str) or not re.fullmatch(r"[0-9a-f]{32}",project):raise ValueError("Invalid project ID")
    store=stores.open_store(stores.place("gdrive:"),project)
    if store.id is None:raise ValueError("This project is not in the connected Drive folder")
    m=_manifest(store);folder=Path(folder);slug=m.get("slug") if isinstance(m.get("slug"),str) else "rebuilt"
    projects.restore(folder,project,slug,m.get("title") if isinstance(m.get("title"),str) else "Rebuilt project",authorized=True);policy.configure(folder,storage="manual")  # its files are in Drive already
    n=_merge(projects._root(folder),store);return {"status":"rebuilt","project_id":project,"files_known":n,"note":"The task history stays in the original project. Bring a file here with transfer-fetch."}

# ---- queue

class SharedQueue:
    """The methods of jobs.Queue that a worker uses, over Google Drive."""
    poll=POLL
    def __init__(self,root,log=print):
        self.root=projects._root(root);self.project=projects.status(self.root)["project_id"];self.log=log;self.me=self.seat=None;self.said=self.wrote=-1e9;self.store=stores.open_store(policy.allow(self.root,stores.place("gdrive:")),self.project,self.root);self.held=None;self.docs={}
        if self.store.id is None:raise ValueError("This project is not in Google Drive yet. Store its files first with transfer-plan and transfer-run")
        self.s=self.store.s;self.place=None;self._find()
    # ---- files of the queue
    def _find(self):
        rows=self.store._mine(self.store.home,"queue");self.place=rows[0]["id"] if rows else None
    def _rows(self):
        """Jobs with their attempts and outcome, as Google lists them now."""
        if self.place is None:self._find()  # a worker can start before the first job
        if self.place is None:return {}
        out={};claims=[];ends=[]
        for f in self.s.list(f"'{self.place}' in parents",fields="id,name,size,sha256Checksum,appProperties"):
            p=f.get("appProperties") or {};kind=p.get("rfKind")
            if kind=="job" and re.fullmatch(r"J-[0-9a-f]{24}",p.get("rfJob","")) and _number(p.get("rfRound")) and _number(p.get("rfPriority")) and _number(p.get("rfAt")) is not None and f.get("sha256Checksum") and f["sha256Checksum"]==p.get("rfSha"):out[f["id"]]={"file":f,"job":p["rfJob"],"round":int(p["rfRound"]),"priority":int(p["rfPriority"]),"at":int(p["rfAt"]),"claims":{},"end":None}
            elif kind=="claim":claims.append(p)
            elif kind=="outcome":ends.append(p)
        for p in claims:
            if p.get("rfJobFile") in out and _number(p.get("rfSlot")) is not None:out[p["rfJobFile"]]["claims"][int(p["rfSlot"])]=p
        for p in ends:
            if p.get("rfJobFile") in out and p.get("rfState") in _CLOSED:out[p["rfJobFile"]]["end"]=p
        return out
    def _latest(self):
        """The current round of each job. If two computers submitted the same round, both see the same one as valid."""
        best={}
        for i,r in self._rows().items():
            o=best.get(r["job"])
            if o is None or (-r["round"],i)<(-o["round"],o["file"]["id"]):best[r["job"]]=r
        return best
    def _doc(self,row):
        """The content of a job file: its description and the IDs that decide who runs it and how it ends."""
        i=row["file"]["id"]
        if i not in self.docs:
            size=int(row["file"].get("size") or 0)
            if not 0<size<=16*MIB:raise ValueError("Damaged job")
            b=self.s.read(i,0,size-1)
            if digest_bytes(b)!=row["file"]["sha256Checksum"]:raise ValueError("The job arrived damaged")
            d=json.loads(b);ids=[*d["claims"],d["outcome"]] if isinstance(d,dict) and set(d)=={"schema_version","kind","round","spec","claims","outcome"} and isinstance(d["claims"],list) else []
            if len(ids)<2 or d["schema_version"]!=1 or d["kind"]!="shared-job" or d["round"]!=row["round"] or any(not isinstance(x,str) or not _FID.fullmatch(x) for x in ids) or len(set(ids))!=len(ids) or not isinstance(d["spec"],dict) or d["spec"].get("job_id")!=row["job"]:raise ValueError("Damaged job")
            self.docs[i]=d
        return self.docs[i]
    def _mark(self,ident,name,props):
        """Create a file with this ID. Returns False if somebody else did. A repeated request after a lost answer is recognized."""
        nonce=uuid.uuid4().hex;p={**props,"rfNonce":nonce}
        if self.s.once(ident,name,self.place,p):return nonce
        m=self._look(ident);return nonce if m and (m.get("appProperties") or {}).get("rfNonce")==nonce else False
    def _look(self,ident):
        """A file of the queue by ID, or None if it does not exist. Anything unclear raises."""
        return self.s.maybe(ident)
    def _alive(self,claim):return claim.get("rfState")=="held" and self.s.now()-(_number(claim.get("rfAt")) or 0)<=LEASE
    @staticmethod
    def _used(claims):return sum(p.get("rfState")!="released" for p in claims.values())
    def _end(self,row,doc,state,**props):
        """Decide the job. Returns the state that counts, which another side may have set first."""
        if self._mark(doc["outcome"],f"{row['job']}-{row['round']}-outcome",{"rfKind":"outcome","rfJobFile":row["file"]["id"],"rfState":state,**props}):return state
        m=self._look(doc["outcome"]);s=((m or {}).get("appProperties") or {}).get("rfState")
        if s not in _CLOSED:raise ValueError("The outcome of this job in Drive is damaged")
        return s
    # ---- owner
    def submit(self,spec,*,priority=3):
        if type(priority) is not int or not 1<=priority<=5:raise ValueError("Use a priority from 1 (first) to 5")
        check(self.root,spec)
        with self._alone():
            row=self._latest().get(spec["job_id"])
            if row:return {"status":"unchanged","job_id":row["job"],"state":self._state(row)}
            return self._post(spec,priority,1)
    @contextmanager
    def _alone(self):
        """One process of this project folder at a time looks and then posts. Two computers can still post the same round; _latest then picks one for all."""
        p=_inside(self.root,"private/shared-submit.lock")[1];p.parent.mkdir(mode=0o700,exist_ok=True);fd=projects.open_lock(p)
        try:projects.lock_file(fd);yield
        finally:os.close(fd)
    def _post(self,spec,priority,n):
        for x in spec["inputs"]:
            if not self.store.has(x["sha256"],x["size"]) or not self.store.verify(x["sha256"],x["size"]):raise ValueError(f"{x['id']} is not in Google Drive. Store it first with transfer-plan and transfer-run")
        if self.place is None:self._find()
        if self.place is None:self.place=self.s.folder("queue",self.store.home,{"rfKind":"queue"})
        ids=self.s.ids(spec["limits"]["attempts"]+SPARE+1);b=json.dumps({"schema_version":1,"kind":"shared-job","round":n,"spec":spec,"claims":ids[1:],"outcome":ids[0]},ensure_ascii=False).encode()
        self.s.small(f"{spec['job_id']}-{n}.json",self.place,b,{"rfKind":"job","rfJob":spec["job_id"],"rfType":spec["type"],"rfRound":str(n),"rfPriority":str(priority),"rfAt":str(int(self.s.now())),"rfSha":digest_bytes(b)})
        return {"status":"queued","job_id":spec["job_id"],"state":"queued"}
    def _one(self,job):
        row=self._latest().get(job)
        if row is None:raise ValueError("Unknown job in the shared queue")
        return row
    def cancel(self,job):
        row=self._one(job);return self._end(row,self._doc(row),"cancelled")
    def retry(self,job):
        with self._alone():
            row=self._one(job)
            if (row["end"] or {}).get("rfState") not in ("failed","cancelled"):raise ValueError("Only failed or cancelled jobs can be repeated")
            spec=self._doc(row)["spec"];check(self.root,spec);return self._post(spec,row["priority"],row["round"]+1)["state"]
    def _state(self,row):
        if row["end"]:return row["end"]["rfState"]
        c=row["claims"];return "running" if c and self._alive(c[max(c)]) else "queued"
    def _show(self,row):
        c=row["claims"];last=c[max(c)] if c else {};e=row["end"] or {};done,_,total=last.get("rfProgress","").partition("/")
        kind=(row["file"].get("appProperties") or {}).get("rfType");return {"job_id":row["job"],"type":kind if isinstance(kind,str) and re.fullmatch(r"[a-z0-9-]{1,40}",kind) else None,"state":self._state(row),"round":row["round"],"priority":row["priority"],"attempt":self._used(c),"worker":last.get("rfWorker"),"progress":{"done":int(done),"total":int(total)} if done.isdigit() and total.isdigit() else None,"error":e.get("rfError") or (last.get("rfError") if not e else None)}
    def list(self,state=None):return [r for r in (self._show(x) for x in sorted(self._latest().values(),key=lambda r:(-r["at"],r["job"]))) if state in (None,r["state"])]
    def show(self,job):row=self._one(job);return {**self._show(row),"spec":self._doc(row)["spec"]}
    def waiting(self,caps,location,**room):
        out=[]
        for r in self._latest().values():
            if self._state(r)=="queued":
                try:why=why_not(self._doc(r)["spec"],caps,location,**room)
                except (ValueError,KeyError,TypeError) as e:why=[str(e)]
                if why:out.append({"job_id":r["job"],"reasons":why})
        return out
    def fetch(self,job):
        """Bring the checked result of a finished job into runs/jobs/ of this project."""
        from . import worker
        row=self._one(job);doc=self._doc(row);spec=doc["spec"];check(self.root,spec);final=worker._result(self.root,job)
        if (row["end"] or {}).get("rfState")!="done":raise ValueError("This job is not done")
        if final.exists():worker.check_result(self.root,job,spec);return {"status":"unchanged","job_id":job,"path":f"runs/jobs/{job}"}
        m=self._look(row["end"].get("rfRecord",""));p=(m or {}).get("appProperties") or {}
        if not m or m.get("parents")!=[self.place] or p.get("rfKind")!="result" or p.get("rfJobFile")!=row["file"]["id"] or not m.get("sha256Checksum") or not 0<int(m.get("size") or 0)<=64*MIB:raise ValueError("The result record in Drive is missing or damaged")
        raw=self.s.read(m["id"],0,int(m["size"])-1)
        if digest_bytes(raw)!=m["sha256Checksum"]:raise ValueError("The result record arrived damaged")
        stage=_inside(self.root,f"private/shared/{job}")[1];d=json.loads(raw);files=worker.check_record(d,job,spec);self.store.open()
        if d["bytes"]>spec["limits"]["output_bytes"]:raise ValueError("The result is larger than the job allows")
        stores._room(self.root,d["bytes"]);stores._make(self.root,stage/"out");partial=_inside(self.root,"private/partial")[1]
        for f in files:
            p=_inside(stage/"out",f["path"])[1]
            if not p.is_file():self.store.get(f["sha256"],f["size"],self.root,p,partial,[None])
        worker._put(stage/"job.json",d);worker.check_result(self.root,job,spec,place=stage);stores._make(self.root,final.parent)
        os.replace(stage,final);return {"status":"fetched","job_id":job,"path":f"runs/jobs/{job}","files":len(files),"bytes":d["bytes"]}
    # ---- worker
    def seen(self,worker,location,caps):
        """Tell the other side that a worker runs here, and what it can do. Only fixed words and numbers, no name of the computer."""
        self.me=(location,caps);self._present()
    def _present(self,state="on"):
        if getattr(self,"me",None) is None or state=="on" and time.monotonic()-self.said<BEAT:return
        try:
            location,caps=self.me;gpu=(caps.get("gpu_check") or {});vram=(gpu.get("probe") or {}).get("total_bytes") or 0 if gpu.get("usable") else 0
            p={"rfKind":"worker","rfId":_identity(),"rfLocation":location,"rfState":state,"rfAt":str(int(self.s.now())),"rfOs":caps["os"] if caps["os"] in ("windows","linux") else "other","rfHas":",".join(x for x in HAS if x in caps["tools"] or x in caps["packages"]),"rfNets":",".join(x for x in NETS if x in caps["tools"]),"rfRam":str((caps["ram_bytes"] or 0)//MIB),"rfVram":str(vram//MIB),"rfDisk":str(caps["disk_free_bytes"]//MIB),"rfEngine":caps["engine"]}
            if self.place is None:self._find()
            if self.place is None:return
            if self.seat is None:self.seat=next((f["id"] for f in self._seats() if f["appProperties"].get("rfId")==p["rfId"]),None)
            if self.seat:self.s.props(self.seat,p)
            else:i=self.s.ids(1)[0];self._mark(i,"worker-"+p["rfId"],p);self.seat=i
            self.said=time.monotonic()
        except (OSError,ValueError) as e:self.log(f"This worker could not be announced: {e}")
    def board(self,force=False):
        """A page for people in the folder of the project, so that a phone shows the progress while the own computer is off."""
        if not force and time.monotonic()-self.wrote<BEAT:return
        self.wrote=time.monotonic()
        try:
            b=progress_text(projects.status(self.root)["title"],self.list(),self.workers(),self.s.now()).encode();old=next(iter(self.store._mine(self.store.home,"board")),None)
            if old:self.s.page(old["id"],b)
            else:self.s.small("Andamento.txt",self.store.home,b,{"rfKind":"board"})
        except (OSError,ValueError) as e:self.log(f"The progress page could not be written: {e}")
    def _seats(self):return self.s.list(f"'{self.place}' in parents and appProperties has {{ key='rfKind' and value='worker' }}",fields="id,name,appProperties") if self.place else []
    def gone(self):self._present("off");self.board(True)
    def workers(self):
        """Workers that used this queue in the last week, as they described themselves."""
        if self.place is None:self._find()
        out=[]
        for f in self._seats():
            p=f.get("appProperties") or {};at=_number(p.get("rfAt"));has=[x for x in p.get("rfHas","").split(",") if x in HAS]+[x for x in p.get("rfNets","").split(",") if x in NETS];n={k:_number(p.get(k)) for k in ("rfRam","rfVram","rfDisk")}
            if at is None or None in n.values() or p.get("rfLocation") not in LOCATIONS or not re.fullmatch(r"[0-9a-f]{12}",p.get("rfId","")) or self.s.now()-at>7*86400:continue
            vram=n["rfVram"]*MIB;out.append({"id":p["rfId"],"location":p["rfLocation"],"on":p.get("rfState")=="on" and self.s.now()-at<=SEEN,"seen":at-self.s.now()+time.time(),"caps":{"engine":p.get("rfEngine",""),"os":p.get("rfOs"),"tools":has,"packages":has,"ram_bytes":n["rfRam"]*MIB,"disk_free_bytes":n["rfDisk"]*MIB,"gpu_check":{"usable":True,"probe":{"total_bytes":vram}} if vram else None}})
        return sorted(out,key=lambda w:-w["seen"])
    def claim(self,worker,location,caps,*,disk_free=None,reserve=0):
        """The next job this worker can run, or None. Problems with one job do not stop the others."""
        self._present();self.board()
        try:rows=self._latest()
        except OSError as e:self.log(f"Google Drive cannot be reached now: {e}");return None
        for row in self._order(rows.values()):
            if row["end"]:continue
            try:
                got=self._try(row,worker,location,caps,disk_free,reserve)
                if got:return got
            except (ValueError,KeyError,TypeError,OSError) as e:self.log(f"{row['job']}: skipped: {e}")
        return None
    def _order(self,rows):
        """By priority. Within one priority, a worker first takes what no other worker here now could do, such as work for the only graphics card."""
        rows=sorted((r for r in rows if not r["end"]),key=lambda r:(r["priority"],r["at"],r["job"]))
        if len(rows)<2:return rows
        try:others=[w for w in self.workers() if w["on"] and w["id"]!=_identity()]
        except (OSError,ValueError):others=[]
        def shared(r):
            try:spec=self._doc(r)["spec"];return any(not why_not(spec,w["caps"],w["location"],disk_free=w["caps"]["disk_free_bytes"]) for w in others)
            except (OSError,ValueError,KeyError,TypeError):return True
        return sorted(rows,key=lambda r:(r["priority"],shared(r))) if others else rows
    def _try(self,row,worker,location,caps,disk_free,reserve):
        c=row["claims"];last=max(c) if c else -1
        if c and self._alive(c[last]):return None
        doc=self._doc(row);spec=doc["spec"]
        if spec.get("engine")!=caps["engine"] or not isinstance(spec.get("needs"),dict) or why_not(spec,caps,location,disk_free=disk_free,reserve=reserve):return None
        if self._look(doc["outcome"]):return None
        if c:
            # The list can be a little old, so ask for this one file.
            m=self._look(doc["claims"][last]);c={**c,last:(m or {}).get("appProperties") or {}}
            if m and self._alive(c[last]):return None
        used=self._used(c);slot=last+1
        if used>=spec["limits"]["attempts"] or slot>=len(doc["claims"]):self._end(row,doc,"failed",rfError=_clip("rfError",c[last].get("rfError") or "The worker stopped answering in the last attempt"));return None
        known={r["id"] for r in _load(self.root)["items"]}
        if any(x.get("id") not in known for x in spec["inputs"]):_merge(self.root,self.store)
        check(self.root,spec)
        props={"rfKind":"claim","rfJobFile":row["file"]["id"],"rfSlot":str(slot),"rfState":"held","rfWorker":_clip("rfWorker",f"{location} {worker}"),"rfAt":str(int(self.s.now()))};t=time.monotonic();lease=self._mark(doc["claims"][slot],f"{row['job']}-{row['round']}-attempt-{slot}",props)
        if not lease:return None
        # t is from before the request: the lease must not look longer here than it does to others.
        self.held={"job":row["job"],"lease":lease,"row":row,"doc":doc,"slot":slot,"at":int(props["rfAt"]),"last":t,"cancel":False,"used":used+1}
        if self._look(doc["outcome"]):self.held=None;return None
        return {"spec":spec,"lease":lease,"attempt":used+1}
    def _drop(self):
        """This worker no longer has a job."""
        if self.held:Queue(self.root).unpin(self.held["lease"])
        self.held=None
    def _mine(self,job,lease):
        h=self.held
        if h is None or h["job"]!=job or h["lease"]!=lease:raise LostLease(job)
        return h
    def _confirm(self,job,lease):
        """Ask Google whether this worker still has the job. Returns True if it was cancelled."""
        h=self._mine(job,lease);m=self._look(h["doc"]["outcome"])
        if m:
            if (m.get("appProperties") or {}).get("rfState")=="cancelled":h["cancel"]=True;return True
            self._drop();raise LostLease(job)
        ids=h["doc"]["claims"]
        if self.s.now()-h["at"]>LEASE or h["slot"]+1<len(ids) and self._look(ids[h["slot"]+1]):self._drop();raise LostLease(job)
        return False
    def _beat(self,job,lease,progress=None,**props):
        h=self._mine(job,lease);at=int(self.s.now())
        if progress and all(type(progress.get(k)) is int for k in ("done","total")):props["rfProgress"]=f"{progress['done']}/{progress['total']}"
        self.s.props(h["doc"]["claims"][h["slot"]],{"rfAt":str(at),**props});h["at"]=at;h["last"]=time.monotonic()
        self._present();self.board()
    def heartbeat(self,job,lease,progress=None,now=False):
        h=self._mine(job,lease)
        if h["cancel"]:return True
        if not now and time.monotonic()-h["last"]<BEAT:return False
        try:
            if self._confirm(job,lease):return True
            self._beat(job,lease,progress)
        except NotReachable:self._drop();raise LostLease(job) from None
        except OSError:
            if time.monotonic()-h["last"]>LEASE-MARGIN:self._drop();raise LostLease(job) from None
        return False
    def cancelled(self,job):return bool(self.held and self.held["job"]==job and self.held["cancel"])
    def prepare(self,spec,alive):
        """Fetch the files that this job reads and that are not here. cache-clean leaves them alone until the job ends."""
        Queue(self.root).pin(self.held["lease"],[x["path"] for x in spec["inputs"]],spec["limits"]["seconds"]+86400)
        partial=_inside(self.root,"private/partial")[1]
        for x in spec["inputs"]:
            p=_inside(self.root,x["path"])[1]
            if not p.exists():
                stores._room(self.root,x["size"]);self.store.get(x["sha256"],x["size"],self.root,p,partial,_Pulse(alive))
    def finish(self,job,lease,publish):
        """Upload the result and then decide the job. The result counts only if its outcome is the first."""
        from . import worker
        class Stop(Exception):pass
        def tick():
            if self.heartbeat(job,lease):raise Stop
        h=self._mine(job,lease)
        try:
            if self.heartbeat(job,lease,now=True):raise Stop
            publish();final=worker._result(self.root,job);raw=(final/"job.json").read_bytes();d=json.loads(raw);self.store.open()
            with self.store.lock():
                self.store.begin()
                for f in d["files"]:
                    if not self.store.has(f["sha256"],f["size"]):self.store.put(_inside(final/"out",f["path"])[1],f["sha256"],f["size"],_Pulse(tick))
            record=self.s.small(f"{job}-{h['row']['round']}-result.json",self.place,raw,{"rfKind":"result","rfJobFile":h["row"]["file"]["id"]})
            if self.heartbeat(job,lease,now=True):raise Stop
        except Stop:self._drop();return "cancelled"
        state=self._end(h["row"],h["doc"],"done",rfRecord=record["id"],rfSlot=str(h["slot"]));self._drop()
        return state
    def fail(self,job,lease,error,*,again):
        h=self._mine(job,lease)
        try:
            if h["cancel"] or self._confirm(job,lease):state="cancelled"
            elif again and h["used"]<h["doc"]["spec"]["limits"]["attempts"] and h["slot"]+1<len(h["doc"]["claims"]):self._beat(job,lease,rfState="failed",rfError=_clip("rfError",error));state="queued"
            else:state=self._end(h["row"],h["doc"],"failed",rfError=_clip("rfError",error))
        except (OSError,NotReachable) as e:self.log(f"{job}: could not report the end: {e}");raise LostLease(job) from None
        finally:self._drop()
        return state
    def release(self,job,lease):
        try:
            if not self._confirm(job,lease):self._beat(job,lease,rfState="released")
        except (OSError,NotReachable):raise LostLease(job) from None
        finally:self._drop()
