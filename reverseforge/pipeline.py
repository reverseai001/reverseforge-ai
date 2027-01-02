"""Textures from the files of a game to finished packs, led by one recipe and without a window.

    rf texture-pipeline recipe > receita.json          an example with every choice
    rf texture-pipeline plan receita.json              what each step would do. Nothing is changed
    rf texture-pipeline run receita.json --authorized  does it, and after a stop, a crash or a change goes on with what is missing

Each step looks first at what is there: a finished texture, a set that was read and a pack with the same content are not made again.
The steps are the functions that the Studio and the single commands use, in the same project, so a person can look at any time,
change something in the window and let the recipe go on. --only and --until choose steps. The report says for each step what was
done, what was there already and what failed; "complete" stands there only if nothing of the plan is missing.
"""
import contextlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from . import artifacts,jobs,modpacks,needs,projects,texture_kinds as kinds,texture_runs as runs,texture_sets as sets
from .artifacts import _inside
from .evidence import digest_object,load_object
from .largefiles import MIB

STEPS=("computer","project","take","read","sort","plan","make","check","pack","verify")
PLACE="private/pipelines";LOCK="private/pipeline.lock"
PLAN=("scale","method","format","off","model","tones","normal_model","goal","rules","maps","profile")
PACKS=("by","custom","maps","only","base","title","version","fomod","partial")
KEYS={"schema_version","kind","project","title","source","game","plan","corrections","suggestions","scales","device","precision","memory_percent","sample","packs","vision"}
EXAMPLE={"schema_version":1,"kind":"texture-recipe","project":"C:/ReverseForge/projetos/meu-jogo","title":"Meu jogo",
    "source":{"package":"D:/Jogos/FFXII/FFXII_TZA.vbf","find":["**/map/sav01/**"],"folder":"C:/ReverseForge/texturas/sav01"},
    "game":"ffxii","plan":{"profile":"remaster","maps":"keep"},"scales":[2,4],"device":"gpu","precision":"fp32","memory_percent":80,"sample":False,
    "corrections":[{"where":{"path":"**/sav0101/*"},"to":{"object":"walls","stuff":"stone"}}],
    "packs":{"folder":"C:/ReverseForge/pacotes","by":"category","title":"Remaster sav01","version":"1.0.0"}}

class Stop(ValueError):pass

def check(r,at=None):
    """A recipe with every path made whole. Paths that are not whole count from the folder of the recipe."""
    if not isinstance(r,dict) or r.get("schema_version")!=1 or r.get("kind")!="texture-recipe":raise ValueError("This is not a recipe. texture-pipeline recipe shows one")
    if bad:=set(r)-KEYS:raise ValueError("The recipe has words that are not known here: "+", ".join(sorted(map(str,bad))))
    base=Path(at or ".").resolve()
    def place(v,what):
        if not isinstance(v,str) or not v.strip() or not v.isprintable():raise ValueError(f"The recipe does not say {what}")
        return str((base/Path(v).expanduser()).resolve())
    src=r.get("source");packs=r.get("packs")
    if not isinstance(src,dict) or set(src)-{"package","find","folder"} or "folder" not in src:raise ValueError("source: a folder with textures, or a package of a game with the folder for what is taken out of it")
    if "find" in src and (not isinstance(src["find"],list) or not src["find"] or not all(isinstance(g,str) and g for g in src["find"])) or "find" in src and "package" not in src:raise ValueError("find is a list of patterns for a package")
    if packs is not None and (not isinstance(packs,dict) or set(packs)-{"folder",*PACKS}):raise ValueError("packs: folder, "+", ".join(PACKS))
    plan=r.get("plan",{})
    if not isinstance(plan,dict) or set(plan)-set(PLAN):raise ValueError("plan: "+", ".join(PLAN))
    scales=r.get("scales",[])
    if not isinstance(scales,list) or any(type(k) is not int or k not in (2,4) for k in scales) or len(set(scales))!=len(scales):raise ValueError("scales: 2, 4 or both")
    if r.get("device","cpu") not in ("cpu","gpu"):raise ValueError("device: cpu or gpu. It is never exchanged for the other one")
    from .upscale import refuse_precision
    refuse_precision(r.get("precision","fp32"),r.get("device","cpu"))
    if type(r.get("sample",False)) is not bool or type(r.get("memory_percent",80)) is not int or not 10<=r.get("memory_percent",80)<=95:raise ValueError("sample is true or false, and memory_percent between 10 and 95")
    v=r.get("vision","auto")
    if v not in ("auto","none") and (not isinstance(v,list) or not v or not all(isinstance(i,str) for i in v)):raise ValueError("vision: auto (the models that look and are ready), none, or a list of them (texture-vision status)")
    for k in ("corrections","suggestions"):
        v=r.get(k,[])
        if not isinstance(v,list) or len(v)>500:raise ValueError(k+": a list of {where, to}")
        for c in v:
            if not isinstance(c,dict) or set(c)!={"where","to"} or not isinstance(c["to"],dict) or not c["to"] or any(a not in kinds.ASKS or x not in kinds.ASKS[a] for a,x in c["to"].items()):raise ValueError(f"{k}: {{where: a choice, to: {{object, map, stuff}}}}")
            kinds.check_choice(c["where"])
            if k=="suggestions" and (set(c["where"])!={"path"} or "map" in c["to"]):raise ValueError("suggestions name textures by path, and say object or stuff")
    return {**r,"project":place(r.get("project"),"where the project is"),"source":{**src,"folder":place(src["folder"],"where the textures are"),**({"package":place(src["package"],"where the package is")} if "package" in src else {})},"plan":plan,"scales":scales,"device":r.get("device","cpu"),**({"packs":{**packs,"folder":place(packs.get("folder"),"where the packs go")}} if packs is not None else {})}

class Run:
    """One pass over the steps. Each returns (state, facts): done, already, skipped or waiting."""
    def __init__(self,recipe,*,dry=False,say=lambda **k:None):self.r=recipe;self.root=Path(recipe["project"]);self.dry=dry;self.say=say;self.caps=None;self.ident=None
    def _caps(self):
        if self.caps is None:
            from . import capabilities
            at=next(p for p in (self.root,*self.root.parents) if p.is_dir());self.caps=capabilities.discover(at,probe=self.r["device"]=="gpu")
        return self.caps
    def _ai(self):
        from .upscale import ready
        c=self._caps();return ready(c["packages"],c["tools"])
    def _set(self):
        """The ID of the texture folder in the project, or None before it was added."""
        if self.ident is None and (self.root/"project.json").is_file():
            f=Path(self.r["source"]["folder"]);self.ident=next((x["id"] for x in sets.listing(self.root)["sets"] if os.path.normcase(x["folder"])==os.path.normcase(str(f))),None)
        return self.ident
    def _need(self):
        if not (i:=self._set()):raise Stop("The textures were not read yet. Run the step read first")
        return i
    def _scales(self):return self.r["scales"] or [sets.load(self.root,self._need())["plan"]["scale"]]
    def _at(self,k):
        """What is ready and missing at one size, with the same rule that queues it."""
        i=self._need();d=runs.at_scale(sets.load(self.root,i),k);have=runs.made(self.root,d);want=runs._wanted(self.root,d,self._ai());todo=[r for x,r in want.items() if x not in have];return {"wanted":len(want),"ready":len(want)-len(todo),"missing":len(todo),"time":runs.estimate(todo,[r for _,r in have.values()],self.r["device"]),"left":todo}
    def _kept(self,k):
        out={}
        for _,s,why in runs._all(self.root,runs.at_scale(sets.load(self.root,self._need()),k),self._ai()):
            if s is None:out[why]=out.get(why,0)+1
        return out
    # ---- the steps
    def computer(self):
        c=self._caps();lost=[p for p in ("pillow","numpy") if p not in c["packages"]];g=c["gpu_check"] or {}
        if lost:raise Stop("The Python of the worker lacks "+", ".join(lost)+". See: doctor, tools-align")
        if self.r["device"]=="gpu" and not g.get("usable"):raise Stop("The recipe asks for the card, and it cannot be used: "+str(g.get("reason"))+". Nothing is made on the processor instead")
        return "done",{"python":c["python"],"ai":self._ai(),"card":(g.get("probe") or {}).get("name"),"models":[m for m in needs.NETS if m in c["tools"]],"packages":c["packages"]}
    def project(self):
        if (self.root/"project.json").is_file():return "already",{"project_id":projects.status(self.root)["project_id"]}
        title=self.r.get("title") or self.root.name
        if not self.dry:self.root.parent.mkdir(parents=True,exist_ok=True);projects.init(self.root,re.sub(r"[^a-z0-9]+","-",self.root.name.lower()).strip("-")[:60] or "projeto",title,authorized=True)
        return "done",{"title":title}
    def take(self):
        s=self.r["source"];folder=Path(s["folder"])
        if "package" not in s:
            if not folder.is_dir():raise Stop("The folder with the textures is not there")
            return "skipped",{"why":"the textures are in a folder already"}
        p=Path(s["package"])
        if not p.exists():raise Stop("The package is not there")
        if folder.exists():
            note=folder/modpacks.SOURCE;n=load_object(note,64*MIB) if note.is_file() else {};now=p.stat()
            if (n.get("package"),n.get("size"),n.get("mtime"))!=(str(p.resolve()),now.st_size,now.st_mtime_ns) or n.get("find") not in (s.get("find"),None):raise Stop("The folder for the textures holds something else, or comes from another version of the package or other patterns. Name a new folder; this one stays as it is")
            return "already",{"textures":len(n["files"]),"package_bytes":now.st_size}
        if self.dry:
            from . import inside
            rows=list(modpacks._textures(inside.PACKS[inside.pack_kind(p)](p),s.get("find")));return "done",{"textures":len(rows),"bytes":sum(r["size"] for r,_ in rows),"package_bytes":p.stat().st_size}
        folder.parent.mkdir(parents=True,exist_ok=True);r=modpacks.take(p,folder,find=s.get("find"),authorized=True,say=lambda n,of:self.say(step="take",done=n,of=of));return "done",{k:v for k,v in r.items() if k not in ("status","folder")}
    def read(self):
        if self.dry and not self._set():return "done",{"why":"the folder would be read"}
        if self.dry:d=sets.show(self.root,self.ident);return "already" if d["looked"] and not d["partial"] else "done",{"files":d["files"]}
        self.ident=sets.add(self.root,self.r["source"]["folder"],authorized=True)["id"];r=sets.scan(self.root,self.ident,authorized=True,say=lambda **k:self.say(step="read",**k));d=sets.show(self.root,self.ident)
        if d["partial"]:raise Stop("The folder was not read to its end")
        return "done",{"set":self.ident,"files":d["files"],"different":d["different"],**{k:r[k] for k in ("new","looked","changed") if k in r}}
    def sort(self):
        if self.dry and not self._set():return "done",{"why":"the textures would be sorted"}
        i=self._need();new=0
        if self.dry:return "done",{"corrections":len(self.r.get("corrections",[])),"kinds":kinds.overview(self.root,i)["kinds"]}
        use=self.r.get("vision","auto");r=kinds.sort(self.root,i,game=self.r.get("game"),look=use!="none");seen="the recipe asks for none" if use=="none" else None
        if use!="none":
            # What names, tables and pixels settled stays; models look only at what may be a color, and only once at each picture.
            try:from . import texture_vision
            except ImportError:seen="NumPy is not in this Python"
            else:
                try:eyes=texture_vision.chosen(use)
                except ValueError as e:raise Stop(str(e)) from None
                if eyes:
                    try:seen=texture_vision.look_set(self.root,i,eye=eyes,device="cpu" if self.r["device"]=="cpu" else "auto",say=lambda step,done,of:self.say(step="sort",done=done,of=of,what=step))
                    except ValueError as e:raise Stop("The models that look could not work: "+str(e)+". \"vision\": \"none\" goes on without them") from None
                    r=kinds.sort(self.root,i,game=self.r.get("game"))
                else:seen="no model that looks is ready (texture-vision status)"
        if v:=self.r.get("suggestions"):kinds.suggest(self.root,i,{c["where"]["path"]:c["to"] for c in v})
        for c in self.r.get("corrections",[]):
            with sets.closing(sets._db(self.root,i)) as db:rows=[x for x in db.execute("SELECT path,object,map,stuff,told,own_kinds FROM files WHERE looked=1 AND problem IS NULL") if kinds.match(x,c["where"])]
            # What was said already is not said again: every answer counts when habits are learned.
            if todo:=[x["path"] for x in rows if any(json.loads(x["own_kinds"] or "{}").get(a)!=w for a,w in c["to"].items())]:new+=len(todo);kinds.correct(self.root,i,c["to"],paths=todo)
        r={**r,**kinds.overview(self.root,i)};open_=r["kinds"]["object"].get("unknown",{}).get("files",0);return "done",{"pack":r.get("pack"),"vision":seen,"corrected":new,"files":r["files"],"open":open_,"objects":{k:v["files"] for k,v in r["kinds"]["object"].items()},"maps":{k:v["files"] for k,v in r["kinds"]["map"].items()}}
    def plan(self):
        if self.dry and not self._set():return "done",{"why":"the plan is made when the textures were read"}
        i=self._need();before=sets.load(self.root,i)["plan"]
        if self.r["plan"] and not self.dry:
            sets.settle(self.root,i,**self.r["plan"])
        out={}
        for k in self._scales():
            v=self._at(k);by={}
            from .upscale import maker
            for r in v["left"]:n=maker(r)["name"];by[n]=by.get(n,0)+1
            out[f"{k}x"]={**{a:v[a] for a in ("wanted","ready","missing","time")},"to_make":by,"keep_their_original":self._kept(k)}
        return "already" if sets.load(self.root,i)["plan"]==before else "done",{"sizes":out}
    def _work(self,ids):
        """Work in this process until these jobs ended, also when a worker of the Studio has them."""
        from . import worker
        q=jobs.Queue(self.root);state=lambda:{j:q.show(j) for j in ids};open_=lambda s:[j for j,x in s.items() if x["state"] in ("queued","running","cancelling")];told=None
        while v:=open_(s:=state()):
            r=worker.work(self.root,location="local",authorized=True,probe=self.r["device"]=="gpu",keep_free=MIB,log=lambda m:self.say(step="make",log=str(m)[:300]),until=lambda:not open_(state()))
            if r["ended"]=="stopped":raise KeyboardInterrupt
            if why:=[w for w in r["not_for_this_worker"] if w["job_id"] in ids]:raise Stop("The work waits in the queue, and this worker cannot take it: "+", ".join(why[0]["reasons"]))
            now={j:(x["state"],x.get("progress")) for j,x in state().items()}
            if now!=told:told=now;self.say(step="make",states={j:x[0] for j,x in now.items()})
            if open_(state()):time.sleep(1)  # another worker has it
        return s
    def make(self):
        if self.dry and not self._set():return "done",{"why":"the textures would be made"}
        i=self._need();out={};made=0;ran=[];failed=[]
        if self.dry:
            v={f"{k}x":{a:x for a,x in self._at(k).items() if a!="left"} for k in self._scales()};return "already" if not any(x["missing"] for x in v.values()) else "done",{"sizes":v}
        def pending():
            d=sets.load(self.root,i);now=runs._states(self.root);return [j for j in runs._jobs(d) if now.get(j,{}).get("state") in ("queued","running","cancelling")]
        if p:=pending():ran+=p;self._work(p)
        d=sets.load(self.root,i);now=runs._states(self.root);last=d["runs"][-1]["jobs"] if d.get("runs") else []
        if [j for j in last if now.get(j,{}).get("state") in ("failed","cancelled")]:
            # A job that was stopped goes on at its checkpoint, if the plan still asks for it.
            self.say(step="make",goes_on=True);runs.go_on(self.root,i);p=pending();ran+=p;self._work(p)
        if not any(self._at(k)["wanted"] for k in self._scales()):raise Stop("Nothing in this plan is to be made. Textures that keep their original, by reason: "+(", ".join(f"{w}: {n}" for w,n in self._kept(self._scales()[0]).items()) or "there are none"))
        for k in self._scales():
            v=self._at(k)
            if v["missing"]:
                was=v["ready"]
                for sample in ((True,) if self.r.get("sample") else (False,)):
                    b=runs.begin(self.root,i,authorized=True,device=self.r["device"],ai=self._ai(),sample=sample,scale=k,memory_percent=self.r.get("memory_percent",80),precision=self.r.get("precision","fp32"));ran+=b["jobs"];self._work(b["jobs"])
                v=self._at(k);made+=v["ready"]-was
            out[f"{k}x"]={a:v[a] for a in ("wanted","ready","missing")}
        q=jobs.Queue(self.root)
        for j in ran:
            x=q.show(j)
            if x["state"]!="done":failed.append({"job":j,"state":x["state"],"error":x.get("error")})
        bad=runs._problems(self.root,sets.load(self.root,i));rows=[r for j in ran for r in runs.results(self.root,j)];facts={"made":made,"sizes":out,"jobs":ran,"made_by":runs.makers(rows),"not_made":bad[:50]}
        if failed:raise Stop("The work ended early: "+str(failed[0]["error"] or failed[0]["state"])+". Running the recipe again goes on there")
        return "already" if not ran else "waiting" if any(x["missing"] for x in out.values()) else "done",facts
    def check(self):
        if self.dry:return "done",{"why":"the records and files would be compared"}
        a=runs.audit(self.root,self._need())
        if not a["ok"]:raise Stop("The records do not agree: "+"; ".join(f"{p['what']} ({p.get('path') or x['job']})" for x in a["jobs"] for p in x["problems"])[:400])
        return "done",{"jobs":len(a["jobs"]),"textures":sum(x["textures"] for x in a["jobs"]),"made_twice":a["made_twice"]}
    def _packs(self):
        p=self.r.get("packs") or {};o={k:p[k] for k in ("by","custom","maps","only","base") if k in p}
        return {"scales":k if (k:=self._scales())!=[sets.load(self.root,self._need())["plan"]["scale"]] else None,"game":self.r.get("game") if self.r.get("game") not in ("none",) else None,"package":self.r["source"].get("package"),"ai":self._ai(),**o}
    def _mark(self):
        """The name of the folder of these packs: the same choices and the same results have the same one, so nothing is packed twice and nothing old is overwritten."""
        p=self.r["packs"];i=self._need();d=sets.load(self.root,i);made=sorted(r["output_sha"] for _,r in runs.made(self.root,d).values());key=digest_object([{k:v for k,v in p.items() if k!="folder"},self._packs()["scales"],made,digest_object(self._told())])
        return Path(p["folder"])/f"{modpacks.slug(p.get('title') or d['name']) or 'pacotes'}-{key[:10]}"
    def _told(self):
        with sets.closing(sets._db(self.root,self.ident)) as db:return [list(r) for r in db.execute("SELECT path,object,map,stuff FROM files WHERE looked=1 ORDER BY path")]
    def pack(self):
        p=self.r.get("packs")
        if p is None:return "skipped",{"why":"the recipe asks for no packs"}
        if self.dry and not self._set():return "done",{"why":"packs are planned when textures are ready"}
        i=self._need();o=self._packs()
        if self.dry:
            v=modpacks.plan(self.root,i,**o);return "done",{"packs":[{k:x[k] for k in ("id","files","missing","problems")} for x in v["packs"]],"any_order":v["any_order"]}
        out=self._mark()
        if (out/"series.json").is_file():return "already",{"folder":str(out),"packs":[x["file"] for x in load_object(out/"series.json",16*MIB)["packs"]]}
        out.parent.mkdir(parents=True,exist_ok=True);b=modpacks.build(self.root,i,out,authorized=True,say=lambda n,of:self.say(step="pack",done=n,of=of),**{k:p[k] for k in ("title","version","fomod","partial") if k in p},**o)
        return "done",{"folder":b["folder"],"partial":b["partial"],"packs":[{k:x[k] for k in ("file","size","sha256","files","models","partial")} for x in b["packs"]]}
    def verify(self):
        if self.r.get("packs") is None:return "skipped",{"why":"the recipe asks for no packs"}
        if self.dry:return "done",{"why":"each pack would be read again"}
        self._need();out=self._mark()
        if not (out/"series.json").is_file():raise Stop("These packs were not made yet")
        v=modpacks.check([out/x["file"] for x in load_object(out/"series.json",16*MIB)["packs"]])
        if bad:=[x for x in v["packs"] if not x["ok"]]:raise Stop("A pack is not as its manifest says: "+str(bad[0]["problems"][0]))
        return "done",{"packs":len(v["packs"]),"any_order":v["any_order"],"overlaps":v["overlaps"]}

def run(recipe,*,at=None,only=None,until=None,dry=False,authorized=False,say=lambda **k:None):
    """The report. ok: no step failed. complete: and nothing of the plan is missing."""
    if not dry and not authorized:raise ValueError("Explicit authorization required. texture-pipeline plan shows what would be done")
    r=check(recipe,at);names=list(STEPS)
    for x in (*(only or ()),*([until] if until else ())):
        if x not in STEPS:raise ValueError("Steps: "+", ".join(STEPS))
    if until:names=names[:names.index(until)+1]
    if only:names=[x for x in names if x in only]
    w=Run(r,dry=dry,say=say);rows=[];begun=time.time();held=None
    for n in names:
        if held is None and not dry and (w.root/"project.json").is_file():
            held=_hold(w.root)
            if held is None:raise ValueError("Another pass over this project is at work. Its state: texture-pipeline reports, or the MCP tool texture_work")
        start=time.monotonic();say(step=n,state="begins")
        try:state,facts=getattr(w,n)()
        except KeyboardInterrupt:state,facts="stopped",{"why":"Somebody ended it. Running the recipe again goes on here"}
        except (ValueError,OSError) as e:state,facts="failed",{"why":(str(e) or type(e).__name__)[:800]}
        except ImportError as e:state,facts="failed",{"why":f"{e.name} is missing in this Python. See: doctor, tools-align"}
        rows.append({"step":n,"state":state,"seconds":round(time.monotonic()-start,2),"facts":facts});say(step=n,state=state,seconds=rows[-1]["seconds"])
        if state in ("failed","stopped"):break
    bad=[x for x in rows if x["state"] in ("failed","stopped")];rest=names[len(rows):];waits=[x["step"] for x in rows if x["state"]=="waiting"]+[x["step"] for x in rows if x["facts"].get("partial")]
    d={"schema_version":1,"kind":"texture-pipeline","dry":dry,"at":int(begun),"seconds":round(time.time()-begun,1),"recipe":digest_object(r),"project":r["project"],"set":w.ident,"ok":not bad,"complete":not dry and not bad and not waits and names==list(STEPS),"steps":rows,"not_begun":rest,"scope":"What this program did and read again. Whether a game shows the textures is only known from the running game."}
    if not dry and (w.root/"project.json").is_file():
        from . import stores
        place=_inside(w.root,PLACE)[1];artifacts._make(w.root,place);stores._write(w.root,place/f"{int(begun)}-{int(begun%1*1e6):06}-{d['recipe'][:8]}.json",d)
    if held is not None:os.close(held)
    return d

# ---- a pass that outlives the one who began it

def _hold(root):
    """One pass at a time for each project. The lock is free again even after a crash."""
    p=_inside(root,LOCK)[1];artifacts._make(root,p.parent);fd=projects.open_lock(p)
    if projects.lock_file(fd,wait=False):return fd
    os.close(fd);return None
def running(root):
    p=_inside(root,LOCK)[1]
    if not p.is_file():return False
    fd=_hold(root)
    if fd is not None:os.close(fd)
    return fd is None
def start(root,ident,*,authorized,scales=None,device="cpu",precision="fp32",sample=False,packs=None,until=None):
    """Begin a pass over a set that is in this project, in the Python of the worker, and return. The packs go to a fixed folder beside the projects, so nobody names a path."""
    if not authorized:raise ValueError("Explicit authorization required")
    root=projects._root(root);d=sets.load(root,ident)
    if packs is not None and (not isinstance(packs,dict) or set(packs)-{"by","maps","only","title","version","fomod","partial"}):raise ValueError("packs: by, maps, only, title, version, fomod, partial")
    if until not in (None,*STEPS):raise ValueError("Steps: "+", ".join(STEPS))
    r=check({"schema_version":1,"kind":"texture-recipe","project":str(root),"source":{"folder":d["folder"]},"scales":scales or [],"device":device,"precision":precision,"sample":sample,**({"packs":{**packs,"folder":str(needs.home()/"packs"/projects.status(root)["slug"])}} if packs is not None else {})})
    if running(root):raise ValueError("A pass is at work already. Ask for its state, or pause it")
    from . import stores,studio
    place=_inside(root,PLACE)[1];artifacts._make(root,place);stores._write(root,place/"now.recipe",{"recipe":r,"until":until});(place/"now.state").unlink(missing_ok=True);log=place/"now.log";python=needs.worker_python();code=str(Path(__file__).resolve().parents[1])
    extra={"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {"start_new_session":True}
    with log.open("wb") as f:p=subprocess.Popen([python,"-m","reverseforge.pipeline",str(root)],cwd=code,env=needs.worker_env(python),stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,close_fds=True,**extra)
    threading.Thread(target=p.wait,daemon=True).start();end=time.monotonic()+20
    while time.monotonic()<end and p.poll() is None and not (place/"now.state").is_file():time.sleep(.05)
    if p.poll():
        from .diagnostics import clean
        raise ValueError("The pass could not begin: "+clean(log.read_text(encoding="utf-8",errors="replace"))[-300:])
    return {"status":"started","set":ident,"steps":list(STEPS[:STEPS.index(until)+1] if until else STEPS)}
def _child(root):
    from . import stores
    root=projects._root(root);place=_inside(root,PLACE)[1];d=load_object(place/"now.recipe",4*MIB);last=[0];now={"step":None,"at":None}
    def say(**k):
        fresh="state" in k;now.update(step=k.pop("step"),at=int(time.time()),**k)
        if fresh or time.monotonic()-last[0]>1:
            last[0]=time.monotonic()
            with contextlib.suppress(OSError):stores._write(root,place/"now.state",now)  # only told; a file in use for a moment stops no work
        print(json.dumps({**k,"step":now["step"]},ensure_ascii=False),flush=True)
    r=run(d["recipe"],until=d["until"],authorized=True,say=say);return 0 if r["ok"] else 1
def look(root,ident,*,ai=None):
    """Where a set stands: the pass, what is ready at each size, the jobs, and the newest report."""
    root=projects._root(root);d=sets.load(root,ident);at=_inside(root,PLACE)[1]/"now.state";on=running(root);r=check({"schema_version":1,"kind":"texture-recipe","project":str(root),"source":{"folder":d["folder"]}});w=Run(r);w.ident=ident
    if ai is not None:w._ai=lambda:ai
    made={};now=runs._states(root);last=d["runs"][-1]["jobs"] if d.get("runs") else []
    for k in dict.fromkeys((d["plan"]["scale"],2,4)):v=w._at(k);made[f"{k}x"]={a:v[a] for a in ("wanted","ready","missing")}|({"seconds_left":[v["time"]["low_seconds"],v["time"]["high_seconds"]]} if v["time"]["covered"] else {})
    old=next(iter(reports(root,limit=1)),None);full=next(iter(sorted((p for p in at.parent.glob("*.json")),reverse=True)),None) if at.parent.is_dir() else None;packs=next((x["facts"].get("packs") for x in (load_object(full,16*MIB)["steps"] if full else []) if x["step"]=="pack" and x["state"] in ("done","already")),None)
    return {"set":ident,"pass_at_work":on,**({"now":load_object(at,MIB)} if on and at.is_file() else {}),"plan":{k:d["plan"].get(k) for k in ("scale","model","maps","goal")}|{"profile":(d["plan"].get("profile") or {}).get("id"),"rules":len(d["plan"].get("rules") or [])},"sizes":made,"jobs":[{"job":j,"state":now.get(j,{}).get("state","removed"),"progress":now.get(j,{}).get("progress")} for j in last],"made_by":[{k:x[k] for k in ("name","ai","textures","devices")} for x in runs.makers([x for _,x in runs.made(root,d).values()])],"last_pass":old,**({"packs":packs} if packs else {})}
def pause(root,ident):
    """Ends the work in hand after its piece. start() goes on there."""
    return runs.pause(root,ident)

def reports(root,*,limit=10):
    """The newest passes of this project, without the facts of each step."""
    p=_inside(projects._root(root),PLACE)[1];out=[]
    for f in sorted(p.glob("*.json"),reverse=True)[:limit] if p.is_dir() else []:
        try:d=load_object(f,16*MIB)
        except (ValueError,OSError):continue
        out.append({k:d[k] for k in ("at","seconds","recipe","ok","complete")}|{"steps":{x["step"]:x["state"] for x in d["steps"]},"why":next((x["facts"].get("why") for x in d["steps"] if x["state"] in ("failed","stopped")),None)})
    return out

def main(args):
    if args.action=="recipe":return EXAMPLE
    if args.action=="steps":return {"steps":STEPS}
    if not args.recipe:raise ValueError("Name the file of the recipe, or for reports the folder of the project")
    if args.action=="reports":return {"reports":reports(args.recipe)}
    say=(lambda **k:print(json.dumps(k,ensure_ascii=False),file=sys.stderr,flush=True)) if args.follow else lambda **k:print(f"{k['step']}: {k['state']}",file=sys.stderr,flush=True) if "state" in k else None
    d=run(load_object(args.recipe,4*MIB),at=args.recipe.resolve().parent,only=args.only,until=args.until,dry=args.action=="plan",authorized=args.authorized,say=say)
    if args.report:
        with args.report.open("x",encoding="utf-8",newline="\n") as f:f.write(json.dumps(d,indent=1,ensure_ascii=False)+"\n")
    return d
if __name__=="__main__":sys.exit(_child(sys.argv[1]))
