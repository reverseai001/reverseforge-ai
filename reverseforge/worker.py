"""Workers take jobs from the private queue of a project and run them in a separate process.

The same worker runs on the user's computer and in a cloud environment. It opens no port. The job process gets no
credentials: only a short list of environment variables is passed on.
"""
import contextlib
import _thread
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path,PurePosixPath
from . import __version__,capabilities,diagnostics,jobs,memory,monitor,usage,versions,winjob
from .artifacts import _inside
from .evidence import MAX_FUNCTIONS,MOST_SPOTS,canonical,digest_object,is_link,load_object
from .largefiles import MIB,stream_hash
from .projects import _root,lock_file,open_lock
from .stdio import take_input
from .stores import _make

GIB=1024**3
LOG_CAP=MIB
MAX_FILES=100_000
BEAT=10
POLL=0.2
ENTRY=("-m","reverseforge.worker")
_ENV=("PATH","PATHEXT","HOME","USERPROFILE","TMPDIR","TEMP","TMP","SYSTEMROOT","SYSTEMDRIVE","COMSPEC","WINDIR","PROGRAMDATA","PROGRAMFILES","APPDATA","LOCALAPPDATA","XDG_CONFIG_HOME","XDG_CACHE_HOME","NUMBER_OF_PROCESSORS","PROCESSOR_ARCHITECTURE","LANG","LC_ALL","JAVA_HOME","ANDROID_HOME","ANDROID_SDK_ROOT","DOTNET_ROOT","DOTNET_CLI_TELEMETRY_OPTOUT","GHIDRA_HOME","GHIDRA_INSTALL_DIR","GHIDRA_HEADLESS_MAXMEM","REVERSEFORGE_MODELS","REVERSEFORGE_HOME","LD_LIBRARY_PATH","CUDA_VISIBLE_DEVICES")

# ---- job types: check, needs, run, and may_be_empty if success without any file is possible

def _needs(tools=(),packages=(),ram=0,vram=0,disk=0):return {"tools":list(tools),"packages":list(packages),"ram_bytes":ram,"vram_bytes":vram,"disk_bytes":disk}
def _options(params,rules):
    """Known parameters only, with defaults. A rule is (default, test)."""
    if not isinstance(params,dict) or set(params)-set(rules):raise ValueError("Unknown job parameter. Known: "+(", ".join(sorted(rules)) or "none"))
    out={k:params.get(k,d) for k,(d,_) in rules.items()}
    for k,(_,ok) in rules.items():
        if not ok(out[k]):raise ValueError("Invalid job parameter: "+k)
    return out
def _whole(low,high):return lambda v:type(v) is int and low<=v<=high

class Inspect:
    """Format, headers and suggested next step for each file."""
    may_be_empty=False
    @staticmethod
    def check(params,inputs):return _options(params,{})
    @staticmethod
    def needs(params,inputs):return _needs(disk=64*MIB)
    @staticmethod
    def run(ctx):
        from .analysis import analyze
        for i,(path,row) in enumerate(ctx.inputs):
            if i<(ctx.checkpoint or {}).get("done",0):continue
            analyze(path,ctx.out/row["id"],authorized=True);ctx.save({"done":i+1},i+1,len(ctx.inputs))

class Decompile:
    """Ghidra export of one program, as with the decompile command. A large program is read in steps from one Ghidra project: an interruption
    costs one step, and when the time ends, the functions of the finished steps are the result."""
    may_be_empty=False
    FIRST=1000;STEP=2500  # the first step also carries the analysis of Ghidra itself
    USUAL=6000;SMALL=64*MIB  # without a number: three steps, a few minutes each. A larger file keeps to one step, because the steps need more disk
    @staticmethod
    def check(params,inputs):
        if len(inputs)!=1:raise ValueError("Use one program for each decompile job")
        if isinstance(params,dict) and "functions" in params:
            v=params["functions"]
            if set(params)!={"functions"} or not isinstance(v,list) or not 1<=len(v)<=MOST_SPOTS or any(not isinstance(a,str) or not re.fullmatch("[0-9a-f]{1,16}",a) for a in v):raise ValueError(f"functions is a list of 1 to {MOST_SPOTS} addresses, as show and search give them, and goes without other options")
            return {"functions":sorted(set(v))}
        return _options(params,{"max_functions":(Decompile.USUAL if inputs[0].get("size",0)<=Decompile.SMALL else Decompile.FIRST,_whole(1,MAX_FUNCTIONS)),"max_types":(500,_whole(0,5000))})
    @staticmethod
    def needs(params,inputs):return _needs(tools=("ghidra",),ram=3*GIB,disk=GIB+(20 if params.get("max_functions",0)<=Decompile.FIRST else 60)*inputs[0]["size"])
    @staticmethod
    def run(ctx):
        if "functions" in ctx.params:_spots(ctx,ctx.params["functions"],ctx.out,_starts(ctx,ctx.params["functions"]))
        else:Decompile.whole(ctx,ctx.params,ctx.out)
    @staticmethod
    def whole(ctx,params,out,seconds=None):
        from .ghidra import decompile
        most=params["max_functions"];end=time.monotonic()+(ctx.seconds if seconds is None else seconds)-5;kept=ctx.work/"project" if most>Decompile.FIRST else None
        fresh={"steps":0,"functions":0,"more":True,"engine":__version__};state=ctx.checkpoint or fresh;at=lambda n:ctx.work/f"step-{n}"
        if state.get("engine")!=__version__:state=fresh  # one result is never read by two versions of the engine
        if state["steps"] and not at(state["steps"]).is_dir():
            if (out/"ghidra-run.json").is_file():return  # only the end was interrupted
            state=fresh
        if not state["steps"] and kept and kept.exists():shutil.rmtree(kept)
        taken=not state["steps"] and kept and _take_project(ctx,kept,at(1),most);whole=True
        if taken:state={**fresh,"steps":1,"functions":taken};ctx.save(state,taken,most);print(f"Going on from an earlier analysis with {taken} functions")
        while state["more"] and state["functions"]<most:
            n=state["steps"];left=end-time.monotonic()
            if n and left<60:print("The time of the job ends; the result holds the functions so far");break
            if at(n+1).exists():shutil.rmtree(at(n+1))
            if kept:
                for x in kept.glob("*.lock*"):x.unlink()  # of a step that was interrupted; the lock of the job keeps two attempts apart
            try:r=decompile(ctx.inputs[0][0],at(n+1),capabilities.ghidra_home(),authorized=True,max_functions=min(Decompile.STEP if n else Decompile.FIRST,most-state["functions"]) if kept else most,max_types=params["max_types"],timeout=int(max(30,min(1800,left))),project=kept,after=at(n) if n else None)
            except (ValueError,OSError) as e:
                if not n:raise
                r={"status":"error","stderr":str(e)}
            if taken and n==1 and r.get("status")!="ok":  # what was kept does not fit any more: from the beginning, as without it
                print("The earlier analysis cannot be used: "+(r.get("stderr") or "")[-300:]);taken=None;state=fresh;ctx.save(state,0,most);shutil.rmtree(at(1),ignore_errors=True);shutil.rmtree(kept,ignore_errors=True);continue
            half=r.get("status")=="incomplete" and bool(r.get("cut_by_time")) and bool(r.get("functions_ok"))  # Ghidra was stopped by the time, after it wrote these
            if r.get("status")!="ok" and not (half and not n):
                print((r.get("stderr") or "")[-4000:])
                if not n:raise ValueError((f"Ghidra ended with status {r.get('status')}. "+r.get("hint","")).strip())
                print(f"Step {n+1} did not finish; the result holds the functions so far");whole=False;break
            state={"steps":n+1,"functions":r["functions_exported"],"more":not half and bool(r.get("more_to_read",r["limit_reached"])),"engine":__version__};ctx.save(state,state["functions"] if state["more"] else most,most)
            if n:shutil.rmtree(at(n))
        if out.exists():shutil.rmtree(out)
        at(state["steps"]).rename(out)
        if kept and whole and state["more"]:_leave_project(ctx,kept,out)
        if kept:shutil.rmtree(kept,ignore_errors=True)

# The analyzed program of Ghidra after a job that did not read every function. A later job for more functions goes on from it and analyzes nothing again.
PROJECTS="private/ghidra";MOST_PROJECTS=3
def _leave_project(ctx,kept,out):
    """Never a reason to lose the result: without the project the next job begins from the start."""
    if getattr(ctx,"root",None) is None:return
    try:
        about=load_object(out/"ghidra-run.json");place=_inside(ctx.root,f"{PROJECTS}/{about['input']['sha256'][:16]}")[1]
        if about.get("status")!="ok" or "analysis" in (about.get("cut_by_time") or ()):return  # an analysis that was cut is better done again, with more time
        _make(ctx.root,place.parent)
        if place.exists():shutil.rmtree(place)
        place.mkdir();os.replace(kept,place/"project")
        _put(place/"kept.json",{"schema_version":1,"sha256":about["input"]["sha256"],"engine":__version__,"ghidra":about["tool_version"],"functions":about["functions_exported"],"functions_sha256":about["functions_sha256"],"run":f"runs/jobs/{ctx.job}/"+PurePosixPath("out",out.relative_to(ctx.out).as_posix()).as_posix()})
        for old in sorted((p for p in place.parent.iterdir() if p.is_dir() and not is_link(p)),key=lambda p:p.stat().st_mtime,reverse=True)[MOST_PROJECTS:]:shutil.rmtree(old,ignore_errors=True)
    except (ValueError,OSError,KeyError,TypeError) as e:print("The Ghidra project was not kept:",str(e)[:200])
def _take_project(ctx,kept,step,most):
    """Bring the project and the result of the earlier job into this one. The number of functions that are there, or None."""
    if getattr(ctx,"root",None) is None:return None
    try:
        place=_inside(ctx.root,f"{PROJECTS}/{ctx.inputs[0][1]['sha256'][:16]}")[1];d=load_object(place/"kept.json");run=_inside(ctx.root,d["run"])[1]
        if d["sha256"]!=ctx.inputs[0][1]["sha256"] or d["engine"]!=__version__ or not 0<d["functions"]<most or stream_hash(run/"functions.jsonl")["sha256"]!=d["functions_sha256"]:return None
        if step.exists():shutil.rmtree(step)
        shutil.copytree(run,step);os.replace(place/"project",kept);shutil.rmtree(place,ignore_errors=True);return d["functions"]
    except (ValueError,OSError,KeyError,TypeError):return None

def _starts(ctx,read):
    """What the chosen functions call, from the quick map where it reads this program. Without it Ghidra follows the calls alone."""
    from . import readers
    from .quickmap import read as mapped
    try:rows=mapped(ctx.inputs[0][0],seconds=max(30,ctx.seconds//4))["rows"]
    except ValueError as e:print("No map:",e,flush=True);return []
    return readers.near(rows,read)
def _spots(ctx,read,out,near,seconds=None):
    from .ghidra import decompile
    if out.exists():shutil.rmtree(out)
    r=decompile(ctx.inputs[0][0],out,capabilities.ghidra_home(),authorized=True,timeout=int(max(30,min(1800,(ctx.seconds if seconds is None else seconds)-60))),spots={"read":read,"near":near})
    if r.get("status")!="ok":print((r.get("stderr") or "")[-4000:]);raise ValueError((f"Ghidra ended with status {r.get('status')}. "+r.get("hint","")).strip())

class Texture:
    """Color textures at twice the size with the existing resumable batch, on the CPU."""
    may_be_empty=False
    @staticmethod
    def check(params,inputs):
        from .texture_batch import EXT
        if any(Path(r["path"]).suffix.lower() not in EXT for r in inputs):raise ValueError("Use image files: "+", ".join(sorted(EXT)))
        return _options(params,{"backend":("lanczos",lambda v:v=="lanczos")})
    @staticmethod
    def needs(params,inputs):return _needs(packages=("pillow",),ram=GIB,disk=256*MIB+20*sum(r["size"] for r in inputs))
    @staticmethod
    def run(ctx):
        from . import texture_batch as t
        source=ctx.work/"source";batch=ctx.out/"batch"
        if not (batch/"batch.json").is_file():
            for p in (source,batch):
                if p.exists():shutil.rmtree(p)
            source.mkdir()
            for path,row in ctx.inputs:shutil.copyfile(path,source/(row["id"]+path.suffix.lower()))
            t.init(source,batch,backend=ctx.params["backend"],authorized=True)
        while True:
            r=t.run(source,batch,authorized=True,limit=1);ctx.save({"done":r["completed"]},r["completed"],r["total"])
            if r["invalid"]:raise ValueError("A finished image was changed")
            if not r["pending"]:break
        shutil.rmtree(source)

class Upscale:
    """Textures of one kind at 2 or 4 times the size, as PNG or DDS. Colors can use a model of the list on the GPU or CPU, and normal maps one that was made for them."""
    may_be_empty=False
    @staticmethod
    def check(params,inputs):
        from . import upscale as u
        from .texture_batch import EXT
        from .tiles import SIDES
        if any(Path(r["path"]).suffix.lower() not in EXT for r in inputs):raise ValueError("Use image files: "+", ".join(sorted(EXT)))
        p=_options(params,{"class":(None,lambda v:v in u.CLASSES),"scale":(2,lambda v:type(v) is int and v in (1,2,4)),"backend":("lanczos",lambda v:v in ("lanczos",*u.NETS)),"edges":("mirror",lambda v:v in ("mirror","wrap")),
                           "model":("x4plus",lambda v:v in u.MODELS),"tones":("source",lambda v:v in ("source","model")),"device":("auto",lambda v:v in ("auto","cpu","gpu")),"precision":("fp32",lambda v:v in u.PRECISIONS),"tile":(0,lambda v:type(v) is int and v in (0,*SIDES)),"memory_percent":(80,_whole(10,95)),
                           "format":("png",lambda v:isinstance(v,str)),"header":("auto",lambda v:isinstance(v,str)),"encoder":("etcpak",lambda v:isinstance(v,str)),"mipmaps":(1,_whole(0,1))})
        u.check(p["class"],p["scale"],p["backend"],p["edges"],p["format"],model=p["model"] if p["backend"] in u.NETS else None,header=p["header"],encoder=p["encoder"])
        if p["scale"]!=1:u.match(p["model"],p["scale"])
        if p["backend"]=="lanczos" and p["device"]=="gpu":raise ValueError("The classic method calculates on the processor only. Use device=cpu or auto, or a backend with a model")
        if p["precision"]!="fp32" and p["device"]!="gpu":raise ValueError(p["precision"]+" needs device=gpu")
        return p
    @staticmethod
    def needs(params,inputs):
        ai=params["backend"]!="lanczos";bc7=params["encoder"] if params["format"]=="bc7" else None;return _needs(tools=(*((params["model"],) if ai else ()),*(("texconv",) if bc7=="texconv" else ())),packages=("pillow","numpy",*(("torch","spandrel") if ai else ()),*(("etcpak",) if bc7=="etcpak" else ())),ram=4*GIB,vram=3*GIB if ai and params["device"]=="gpu" else 0,disk=GIB+20*params["scale"]**2*sum(r["size"] for r in inputs))
    @staticmethod
    def run(ctx):
        from . import tiles,upscale as u
        p=ctx.params;old=ctx.checkpoint or {};model=limit=None;keep=ctx.work/"parts"
        if p["backend"] in u.NETS:
            model=u.Model(p["model"],p["scale"],device=p["device"],precision=p["precision"]);print("model:",json.dumps(model.about))
            if old.get("device") not in (None,model.about.get("device")) and keep.exists():shutil.rmtree(keep)  # no texture from two devices
            # Limits that an earlier attempt had to lower stay lowered.
            limit=tiles.Budget(old["tile"],old["batch"],old["events"]) if old.get("tile") else tiles.budget(model,percent=p["memory_percent"],tile=p["tile"] or None);print("start:",json.dumps(limit.state()),flush=True)
        print("device:",json.dumps({"asked":p["device"],"used":"gpu" if model and model.about.get("device")=="cuda" else "cpu","name":model.about.get("gpu") if model else None,"reason":getattr(model,"note",None) if model else "the classic method calculates on the processor only"}),flush=True)
        if model:keep.mkdir(exist_ok=True)
        n=len(ctx.inputs);state=lambda i:{"done":i,**({**limit.state(),"device":model.about.get("device")} if limit else {})}
        for i,(path,row) in enumerate(ctx.inputs):
            if i<old.get("done",0):continue
            folder=ctx.out/row["id"];parts=keep/row["id"]
            if folder.exists():shutil.rmtree(folder)
            if model:ctx.save(state(i),i,n)
            r=u.enlarge_file(path,folder,kind=p["class"],scale=p["scale"],edges=p["edges"],tones=p["tones"],model=model,limit=limit,format=p["format"],mips=bool(p["mipmaps"]),**({} if p["format"]=="png" else {"header":p["header"],"encoder":p["encoder"]}),parts=parts if model else None,tick=lambda done,total,i=i:ctx.save(state(i),i,n))
            ctx.save(state(i+1),i+1,n);print(row["id"],r["output"]["width"],"x",r["output"]["height"],json.dumps(r["measured"]),flush=True)
            if parts.exists():shutil.rmtree(parts)
        if keep.exists():shutil.rmtree(keep)

class TextureSet:
    """The plan of a whole texture folder. Every texture is its own step: one that fails does not stop the others."""
    may_be_empty=False
    @staticmethod
    def check(params,inputs):
        if len(inputs)!=1 or not inputs[0]["path"].startswith("inputs/texture-plans/"):raise ValueError("Use the plan of one texture folder")
        from .upscale import MODELS,NETS,PRECISIONS,backend_of,refuse_precision
        p=_options(params,{"backend":("lanczos",lambda v:v in ("lanczos",*NETS)),"models":([],lambda v:isinstance(v,list) and len(set(map(str,v)))==len(v)<=len(MODELS) and all(isinstance(x,str) and x in MODELS for x in v)),"scale":(2,lambda v:type(v) is int and v in (1,2,4)),"bc7":(0,_whole(0,1)),"device":("cpu",lambda v:v in ("cpu","gpu")),"memory_percent":(80,_whole(10,95)),"precision":("fp32",lambda v:v in PRECISIONS),"received":(0,_whole(0,1))})
        ai=p["backend"]!="lanczos"
        if ai and p["scale"]==1 or not ai and (p["device"]=="gpu" or p["models"]) or p["backend"]=="model" and not any(backend_of(x)=="model" for x in p["models"]):raise ValueError("This plan does not fit its method")
        refuse_precision(p["precision"],p["device"],p["models"] or ["x4plus"])
        if p["precision"]=="fp32":del p["precision"]
        if p["received"] and (p["device"]!="cpu" or p.get("precision")):raise ValueError("What another program made needs no device here")
        if not p["received"]:del p["received"]
        if not p["models"]:del p["models"]  # a plan with Real-ESRGAN stays the same job as before
        return p
    @staticmethod
    def needs(params,inputs):
        ai=params["backend"]!="lanczos" and not params.get("received");return _needs(tools=tuple(params.get("models") or ("x4plus",)) if ai else (),packages=("pillow","numpy",*(("torch","spandrel") if ai else ()),*(("etcpak",) if params["bc7"] else ())),ram=4*GIB,vram=3*GIB if ai and params["device"]=="gpu" else 0,disk=2*GIB)
    @staticmethod
    def run(ctx):
        from .texture_runs import run
        run(ctx)

def _each(ctx,write):
    """One result for each file. A file that cannot be read does not cost the others; with a single file it is the result of the job."""
    done=(ctx.checkpoint or {}).get("done",0);bad=(ctx.checkpoint or {}).get("bad",0);n=len(ctx.inputs)
    for i,(path,row) in enumerate(ctx.inputs):
        if i<done:continue
        try:print(row["id"],json.dumps(write(path,ctx.out if n==1 else ctx.out/row["id"])),flush=True)
        except ValueError as e:
            if n==1:raise
            bad+=1;print(row["id"],"not read:",e,flush=True)
        ctx.save({"done":i+1,"bad":bad},i+1,n)
    if bad==n:raise ValueError("None of these files could be read")

class Outline:
    """Classes, members, calls, texts and dependencies of programs, read by this engine. No other tool is needed."""
    may_be_empty=False
    @staticmethod
    def check(params,inputs):return _options(params,{})
    @staticmethod
    def needs(params,inputs):return _needs(ram=GIB,disk=256*MIB)
    @staticmethod
    def run(ctx):
        from .outline import write
        _each(ctx,write)

class Map:
    """Functions, calls and used texts of native programs in seconds, from their own tables and instructions. No code is written; decompile does that.

    deepen "auto": Ghidra then reads what the map leaves open (readers.escalate), in the same job. The map stays, the deeper reading lies beside it,
    and escalation.json says what was decided and why.

    since: the id of an older version of the program, which is the second file. versions.json then says which functions are the same (versions.py), and with
    deepen Ghidra reads only what changed or is new."""
    may_be_empty=False
    @staticmethod
    def check(params,inputs):
        r=_options(params,{"deepen":("no",lambda v:v in ("no","auto")),"since":(None,lambda v:v is None or isinstance(v,str) and re.fullmatch("A-[0-9a-f]{16}",v) is not None)})
        if r["since"] is not None:
            if len(inputs)!=2 or inputs[1].get("id")!=r["since"]:raise ValueError("since goes with two files: the new version first, then the old one, whose id it is")
        elif r["deepen"]=="auto" and len(inputs)!=1:raise ValueError("deepen reads one program in each job")
        return {k:v for k,v in r.items() if v not in ("no",None)}
    @staticmethod
    def needs(params,inputs):
        most=sum(r["size"] for r in inputs)
        return _needs(tools=("ghidra",),packages=("capstone",),ram=3*GIB,disk=GIB+20*most) if params.get("deepen")=="auto" else _needs(packages=("capstone",),ram=GIB,disk=256*MIB+8*most)
    @staticmethod
    def run(ctx):
        from .quickmap import write
        if "since" in ctx.params:return Map.since(ctx)
        if ctx.params.get("deepen")!="auto":return _each(ctx,lambda path,out:write(path,out,seconds=max(30,ctx.seconds-60)))
        from . import readers
        from .identify import identify
        path,row=ctx.inputs[0];deep=ctx.out/row["id"];end=time.monotonic()+ctx.seconds
        try:write(path,ctx.out,seconds=max(30,ctx.seconds//4));rows=[json.loads(l) for l in (ctx.out/"functions.jsonl").read_text(encoding="utf-8").splitlines()];say=readers.escalate(rows,load_object(ctx.out/"map-run.json"))
        except ValueError as e:
            if readers.reads("map",identify(path))!="unmeasured":raise
            rows=[];say={"decision":"whole","why":[{"what":"map_cannot","says":str(e)[:200]}],"read":[]}
        with contextlib.suppress(ValueError,OSError):say=readers.within(say,rows,memory.expect("ghidra","decompile",size=row["size"],**{k:v for k,v in identify(path).items() if k in ("format","architecture")}),end-time.monotonic())  # without the memory the map alone decides
        print("Escalation:",say["decision"],json.dumps(say["why"]),flush=True);failed=[]
        while say["decision"]!="none":
            try:
                if say["decision"]=="whole":Decompile.whole(ctx,{"max_functions":Decompile.USUAL if row["size"]<=Decompile.SMALL else Decompile.FIRST,"max_types":500},deep,end-time.monotonic())
                else:_spots(ctx,say["read"],deep,readers.near(rows,say["read"]),end-time.monotonic())
                break
            except ValueError as e:
                failed.append({"reader":"ghidra","decision":say["decision"],"said":str(e)[:300]});print("Ghidra did not do it:",failed[-1]["said"],flush=True)
                for p in (deep,ctx.work/"project",*ctx.work.glob("step-*")):
                    if p.exists():shutil.rmtree(p)
                if not rows:raise  # there is no other reader for this program
                ctx.save({},0,1);say=readers.instead(say,rows,end-time.monotonic())
        (ctx.out/"escalation.json").write_text(json.dumps({"schema_version":1,"kind":"escalation","input":{"sha256":row["sha256"]},"from":"map" if rows else None,"to":"ghidra" if say["decision"]!="none" else None,**say,**({"failed":failed} if failed else {})},indent=1)+"\n",encoding="utf-8",newline="\n")

    @staticmethod
    def since(ctx):
        from . import readers,versions
        from .quickmap import write
        end=time.monotonic()+ctx.seconds;(path,row),(old,_)=ctx.inputs;deep=ctx.out/row["id"];write(path,ctx.out,seconds=max(30,ctx.seconds//4));rows=[json.loads(l) for l in (ctx.out/"functions.jsonl").read_text(encoding="utf-8").splitlines()]
        r=versions.compare(old,path,seconds=max(30,ctx.seconds//3));open_=[y for _,y in r["changed"]]+r["new_ones"];(ctx.out/versions.FILE).write_text(json.dumps({"schema_version":1,"kind":"versions",**r})+"\n",encoding="utf-8",newline="\n")
        print(f"Of {r['functions']['new']} functions, {len(r['same'])} are the same as before, {len(r['changed'])} changed and {len(r['new_ones'])} are new",flush=True)
        if ctx.params.get("deepen")!="auto" or not open_:return ctx.save({},1,1)
        if deep.exists():shutil.rmtree(deep)
        want=set(open_);say=readers.escalate([x for x in rows if x["address"] in want],{"status":"ok"},most=MOST_SPOTS,small=0);read=say["read"] or sorted(open_)[:MOST_SPOTS];_spots(ctx,read,deep,readers.near(rows,read),end-time.monotonic())
        (ctx.out/"escalation.json").write_text(json.dumps({"schema_version":1,"kind":"escalation","input":{"sha256":row["sha256"]},"from":"versions","to":"ghidra","decision":"some","why":[{"what":"changed_since","count":len(open_),"of":len(rows)},*([{"what":"left_for_later","count":len(open_)-len(read)}] if len(open_)>len(read) else [])],"read":read},indent=1)+"\n",encoding="utf-8",newline="\n")

class Source:
    """Source code of a .NET, Java or Android program, written by ILSpy or JADX."""
    may_be_empty=False
    @staticmethod
    def check(params,inputs):
        from .outline import tool_for
        if len(inputs)!=1 or tool_for(inputs[0]["path"]) is None:raise ValueError("Use one .dll, .exe, .jar, .apk or .dex file for each source job")
        return _options(params,{})
    @staticmethod
    def needs(params,inputs):
        from .outline import tool_for
        t=tool_for(inputs[0]["path"]);return _needs(tools=(t,"java") if t=="jadx" else (t,),ram=2*GIB,disk=512*MIB+30*inputs[0]["size"])
    @staticmethod
    def run(ctx):
        from .outline import source
        work=ctx.work/"tool"
        for p in (work,ctx.out):
            if p.exists():shutil.rmtree(p)
        work.mkdir();ctx.out.mkdir();print(json.dumps(source(ctx.inputs[0][0],ctx.out,work,seconds=max(30,min(3000,ctx.seconds-15)))),flush=True);ctx.save({},1,1)

class Compile:
    """A C# mod as a DLL, compiled against the DLLs of the game. Only the compiler of an installed .NET SDK runs."""
    may_be_empty=False
    @staticmethod
    def check(params,inputs):
        from . import modbuild as m
        ends=[Path(r["path"]).suffix.lower() for r in inputs]
        if any(e not in m.ENDINGS for e in ends) or not {".cs",".zip"}&set(ends):raise ValueError("Use .cs files or a .zip with them, with .csproj, .dll and .zip files as help")
        return _options(params,{"name":("mod",lambda v:isinstance(v,str) and bool(m.NAME.fullmatch(v)))})
    @staticmethod
    def needs(params,inputs):return _needs(tools=("csc",),ram=GIB,disk=256*MIB+8*sum(r["size"] for r in inputs))
    @staticmethod
    def run(ctx):
        from .modbuild import build
        work=ctx.work/"build"
        for p in (work,ctx.out):
            if p.exists():shutil.rmtree(p)
        ctx.out.mkdir();print(json.dumps(build([(p,Path(r["path"]).name) for p,r in ctx.inputs],ctx.out,work,name=ctx.params["name"],seconds=max(30,min(1200,ctx.seconds-15))),ensure_ascii=False)[:4000],flush=True);shutil.rmtree(work);ctx.save({},1,1)

class AndroidBuild:
    """An original Android app from its specification, evidence packet and logic: project, Gradle, examples as tests, checks of the APK."""
    may_be_empty=False
    @staticmethod
    def check(params,inputs):
        if sorted(Path(r["path"]).name for r in inputs)!=["Logic.kt","packet.json","spec.json"]:raise ValueError("Use spec.json, packet.json and Logic.kt of one app")
        p=_options(params,{"trusted":(False,lambda v:type(v) is bool)})
        if not p["trusted"]:raise ValueError("Gradle, its plugins and the tests run as you, without isolation, and Gradle downloads its libraries. Confirm this first")
        return p
    @staticmethod
    def needs(params,inputs):return _needs(tools=("jdk17","gradle","android-sdk"),ram=3*GIB,disk=3*GIB)
    @staticmethod
    def run(ctx):
        from .android_app import make
        from .needs import sdk
        if ctx.out.exists():shutil.rmtree(ctx.out)
        ctx.out.mkdir();print(json.dumps(make([(p,r["path"]) for p,r in ctx.inputs],ctx.out,ctx.work,sdk=sdk(),seconds=ctx.seconds-60)),flush=True);ctx.save({},1,1)

UNITY=(".bundle",".unity3d",".assetbundle");PACKAGES=(".bsa",".ba2",".vbf",".pak",".utoc",".archive",*UNITY);PLUGINS=(".esm",".esp",".esl",".omwaddon")
def _own(r):return re.sub(r"^[0-9a-f]{12}-","",Path(r["path"]).name)  # an imported file whose name was taken got this in front
def _boxes(inputs):
    """{id of a .utoc: {name beside it: id}} of the files that only make one container together: each .ucas, and the small .pak of the same name."""
    boxes={r["id"]:(Path(_own(r)).stem,{}) for r in inputs if r["path"].lower().endswith(".utoc")}
    for r in inputs:
        name=_own(r);stem,end=Path(name).stem,Path(name).suffix.lower()
        if end not in (".ucas",".pak"):continue
        of=[i for i,(s,_) in boxes.items() if s.casefold()==(re.sub(r"_s\d+$","",stem) if end==".ucas" and stem.casefold()!=s.casefold() else stem).casefold()]
        if end==".pak" and not of:continue
        if len(of)!=1 or name in boxes[of[0]][1]:raise ValueError(f"It is not clear to which .utoc this file belongs: {name}"[:300])
        boxes[of[0]][1][name]=r["id"]
    for i,(s,x) in boxes.items():
        if s.casefold()+".ucas" not in {n.casefold() for n in x}:raise ValueError(f"The content of {s}.utoc lies in {s}.ucas beside it. Use both files, and each {s}_s1.ucas and so on, if there is one"[:300])
    return {i:x for i,(_,x) in boxes.items()}
LAID="containers"
def _sides(inputs):return {i for x in _boxes(inputs).values() for i in x.values()}
def _laid(ctx):
    """The inputs as (path, row) without the files that belong to a container. Its files lie together under their own names, because that is how they are found; nothing is copied where a second name will do."""
    at={r["id"]:(p,r) for p,r in ctx.inputs};boxes=_boxes([r for _,r in ctx.inputs]);beside={i for x in boxes.values() for i in x.values()};out=[]
    for p,r in ctx.inputs:
        if r["id"] in beside:continue
        if r["id"] in boxes:
            to=ctx.work/LAID/r["id"];to.mkdir(parents=True,exist_ok=True)
            for name,i in {_own(r):r["id"],**boxes[r["id"]]}.items():
                if not (to/name).exists():
                    try:os.link(at[i][0],to/name)
                    except OSError:shutil.copyfile(at[i][0],to/name)
            p=to/_own(r)
        out.append((p,r))
    return out
def _reader(inputs):
    """The Python package that a bundle of Unity needs to be opened, when there is one among the files."""
    return ("unitypy",) if any(Path(r["path"]).suffix.lower() in UNITY for r in inputs) else ()
def _package(inputs,others):
    """(id of the one package, the other inputs), or a clear error."""
    end=lambda r:Path(r["path"]).suffix.lower();sides=_sides(inputs);inputs=[r for r in inputs if r["id"] not in sides];packs=[r for r in inputs if end(r) in PACKAGES];rest=[r for r in inputs if end(r) not in PACKAGES]
    if len(packs)!=1 or others and any(end(r) not in others for r in rest):raise ValueError("Use one package of a game ("+", ".join(PACKAGES)+")"+(" and, as help, plugins that name its files ("+", ".join(others)+")" if others else " and the new files"))
    return packs[0]["id"],rest
def _puts(v):return isinstance(v,dict) and len(v)<=200 and all(_inner(k) and isinstance(x,str) for k,x in v.items())
def _inner(v):return isinstance(v,str) and 0<len(v)<=300 and v.isprintable()

class PackageStudy:
    """What lies in one package of a game, what each file is and who uses it, with what was read before. Chosen files come out as copies."""
    may_be_empty=False
    @staticmethod
    def check(params,inputs):
        _package(inputs,PLUGINS);p=_options(params,{"find":("",lambda v:v=="" or _inner(v)),"limit":(200,_whole(1,2000)),"take":([],lambda v:isinstance(v,list) and len(v)<=20 and all(map(_inner,v))),"as":("",lambda v:v in ("","png","dds","glb","json"))})
        return {**p,"take":sorted(set(p["take"]))}
    @staticmethod
    def needs(params,inputs):return _needs(packages=(*(("pillow",) if params.get("as") in ("png","glb") else ()),*_reader(inputs)),ram=GIB,disk=256*MIB+(sum(r["size"] for r in inputs) if params.get("take") else 0))
    @staticmethod
    def run(ctx):
        from . import inside,rework,studies
        if ctx.out.exists():shutil.rmtree(ctx.out)
        ctx.out.mkdir();files=_laid(ctx);pack=next(p for p,r in files if p.suffix.lower() in PACKAGES);beside=[p for p,_ in files if p!=pack]
        d=studies.short(studies.study(pack,seconds=max(10,ctx.seconds-30)),find=ctx.params["find"] or None,most=ctx.params["limit"],beside=beside);taken=[]
        if ctx.params["take"]:
            rows=inside.PACKS[inside.pack_kind(pack)](pack).rows
            for i,name in enumerate(ctx.params["take"]):
                hits=[r["path"] for r in rows if studies.plain(r["path"])==studies.plain(name)]
                if len(hits)!=1:raise ValueError(f"The package holds no file with this path, or more than one: {name}")
                to=ctx.out/"files"/f"{i+1:02}";to.mkdir(parents=True);r=rework.picture(pack,hits[0],to,ctx.params["as"],authorized=True) if ctx.params["as"] else inside.take(pack,hits[0],to,authorized=True);taken.append({"path":name,"file":Path(r["path"]).relative_to(ctx.out).as_posix(),"size":r["size"],"sha256":r["sha256"]})
        (ctx.out/"study.json").write_text(json.dumps({**d,**({"taken":taken} if taken else {})},indent=1,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n")
        # The log is what an agent reads: the rows first, each on its line, and the sums at the end, where the tool begins.
        for x in d["rows"][:100]:print(json.dumps(x,ensure_ascii=False,separators=(",",":"))[:600])
        print(json.dumps({**{k:v for k,v in d.items() if k!="rows"},**({"taken":taken} if taken else {})},ensure_ascii=False,separators=(",",":")),flush=True);ctx.save({},1,1)

class PackageChange:
    """A new package with changed files, and its receipt. The package that was imported is only read, and no game is touched: putting the result into a game is a separate step of the person."""
    may_be_empty=False
    @staticmethod
    def check(params,inputs):
        pack,rest=_package(inputs,None);p=_options(params,{"put":(None,lambda v:_puts(v) and len(v)>0),"only_changed":(False,lambda v:type(v) is bool),"mipmaps":("keep",lambda v:v in ("keep","all","none")),"use":("",lambda v:v in ("","color","cutout","normal","normal-xy","data")),"name":("",lambda v:v=="" or isinstance(v,str) and bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}",v)))})
        if set(p["put"].values())!={r["id"] for r in rest}:raise ValueError("put says for each path in the package which of the other files goes there, by its id, and every file has a place")
        own=next(r for r in inputs if r["id"]==pack);own=_own(own) if own["path"].lower().endswith(".utoc") else Path(own["path"]).name;end=Path(own).suffix
        if not p["name"]:p["name"]=Path(own).stem[:60]+("_mod_P" if end.lower() in (".pak",".utoc") else "_mod")+end if p["only_changed"] else own
        if Path(p["name"]).suffix.lower()!=end.lower():raise ValueError(f"The name of the new package ends with {end}")
        return p
    @staticmethod
    def needs(params,inputs):return _needs(packages=(*(("pillow","numpy") if any(Path(r["path"]).suffix.lower() in (".png",".tif",".tiff",".tga",".bmp") for r in inputs) else ()),*_reader(inputs)),ram=GIB,disk=256*MIB+2*sum(r["size"] for r in inputs))
    @staticmethod
    def run(ctx):
        from . import rework
        if ctx.out.exists():shutil.rmtree(ctx.out)
        ctx.out.mkdir();files=_laid(ctx);at={r["id"]:p for p,r in files};pack=next(p for p,_ in files if p.suffix.lower() in PACKAGES);p=ctx.params
        r=(rework.patch if p["only_changed"] else rework.edit)(pack,ctx.out/p["name"],{k:at[i] for k,i in p["put"].items()},use=p["use"] or None,mips={"keep":None,"all":True,"none":False}[p["mipmaps"]],authorized=True)
        for x in r["changed"][:100]:print(json.dumps({k:v for k,v in x.items() if k!="used_by" or v},ensure_ascii=False,separators=(",",":"))[:900])
        print(json.dumps({k:r[k] for k in ("job","from","to","checks","undo","scope","seconds")},ensure_ascii=False,separators=(",",":")),flush=True);ctx.save({},1,1)

def _color_nets():
    from .upscale import MODELS
    return [k for k,m in MODELS.items() if "color" in m["for"]]
class PackageGraphics:
    """From a wish to a changed package (graphics.py): the plan alone, or also the work. The wish is only compared with fixed words; it is never run and reaches no model. A stopped job goes on with the textures that are finished."""
    may_be_empty=False
    @staticmethod
    def check(params,inputs):
        sides=_sides(inputs);inputs=[r for r in inputs if r["id"] not in sides];packs=[r for r in inputs if Path(r["path"]).suffix.lower() in PACKAGES]
        p=_options(params,{"wish":(None,_inner),"package":("",lambda v:isinstance(v,str)),"change":(False,lambda v:type(v) is bool),"device":("auto",lambda v:v in ("auto","cpu","gpu")),"largest":(4096,_whole(64,8192)),"put":({},_puts),"model":("",lambda v:v=="" or v in _color_nets()),"goal":("detailed",lambda v:v in ("faithful","detailed","fast")),"loose":(False,lambda v:type(v) is bool)})
        if not 1<=len(packs)<=8 or set(p["put"].values())!={r["id"] for r in inputs if r not in packs}:raise ValueError("Use packages of a game ("+", ".join(PACKAGES)+"), and for each other file say in put to which path of the package it goes")
        for k,plain in (("put",{}),("model",""),("goal","detailed"),("loose",False)):
            if p[k]==plain:del p[k]  # the same task as before there was such a choice
        if not p["package"] and len(packs)==1:p["package"]=packs[0]["id"]
        if p["package"] not in {r["id"] for r in packs}:raise ValueError("package says which of the files is changed, by its id. The models in the others only tell what a texture is for")
        return p
    @staticmethod
    def needs(params,inputs):return _needs(packages=("pillow","numpy",*_reader(inputs)),ram=4*GIB,vram=3*GIB if params["change"] and params["device"]=="gpu" else 0,disk=GIB+(4*GIB if params["change"] else 0)+sum(r["size"] for r in inputs))
    @staticmethod
    def run(ctx):
        from . import graphics
        files=_laid(ctx);p=ctx.params;put=p.get("put",{});plan=ctx.work/"graphics"
        if ctx.checkpoint is None or not (plan/graphics.PLAN).is_file():
            if plan.exists():shutil.rmtree(plan)
            pack=next(q for q,r in files if r["id"]==p["package"]);d=graphics.plan(pack,p["wish"],plan,beside=[q for q,r in files if r["id"]!=p["package"] and r["id"] not in put.values()],put={k:next(q for q,r in files if r["id"]==i) for k,i in put.items()},authorized=True,most=p["largest"],model=p.get("model"),goal=p.get("goal","detailed"),loose=p.get("loose",False));ctx.save({"planned":True},0,max(1,d["textures"]))
        else:d=graphics.show(plan)
        if p["change"] and d["feasible"]!="no":d=graphics.run(plan,authorized=True,device=p["device"],say=lambda done,total:ctx.save({"planned":True},done,total))
        if ctx.out.exists() and "result" not in d:shutil.rmtree(ctx.out)
        ctx.out.mkdir(exist_ok=True)
        if "result" in d:
            at=Path(d["result"]["package"]).parent
            for k in ("package","receipt"):d["result"][k]=Path(d["result"][k]).name
            for n in (d["result"]["package"],*d["result"].get("with",()),d["result"]["receipt"]):
                if (at/n).is_file():os.replace(at/n,ctx.out/n)  # an attempt that ended here has moved it already
            if (at/"open").is_dir():os.replace(at/"open",ctx.out/"open")
        (ctx.out/"graphics.json").write_text(json.dumps(d,indent=1,ensure_ascii=False)+"\n",encoding="utf-8",newline="\n");shutil.rmtree(plan)
        for x in d["steps"]:print(json.dumps(x,ensure_ascii=False,separators=(",",":"))[:900])
        print(json.dumps({k:v for k,v in d.items() if k not in ("steps","wish")},ensure_ascii=False,separators=(",",":")),flush=True);ctx.save({"planned":True},1,1)

TYPES={"package-study":PackageStudy,"package-change":PackageChange,"package-graphics":PackageGraphics,"inspect":Inspect,"outline":Outline,"map":Map,"source":Source,"decompile":Decompile,"compile":Compile,"android-build":AndroidBuild,"texture-2x":Texture,"texture-upscale":Upscale,"texture-set":TextureSet}

# ---- job process

def _put(path,obj):
    tmp=path.with_suffix(".tmp");tmp.write_text(json.dumps(obj),encoding="utf-8",newline="\n")
    for n in range(50):
        try:os.replace(tmp,path);return
        except PermissionError:  # Windows, while the worker reads the old file
            if n==49:raise
            time.sleep(0.02)

def _get(path):
    try:return json.loads(path.read_text(encoding="utf-8"))
    except (OSError,ValueError):return None

class Context:
    def __init__(self,root,base,spec):
        self.root=root;self.job=spec["job_id"];self.base=base;self.work=base/"work";self.out=self.work/"out";self.params=spec["params"];self.seconds=spec["limits"]["seconds"];self.checkpoint=_get(base/"checkpoint.json");self.inputs=[]
        for x in spec["inputs"]:
            p=_inside(root,x["path"])[1]
            if stream_hash(p)!={"size":x["size"],"sha256":x["sha256"]}:raise ValueError(f"{x['id']} is missing or changed; record it again")
            self.inputs.append((p,x))
        if self.checkpoint is None and self.work.exists():shutil.rmtree(self.work)
        self.out.mkdir(parents=True,exist_ok=True)
    def save(self,state,done,total):
        """Remember finished work. After an interruption the next attempt gets state as checkpoint."""
        self.checkpoint=state;_put(self.base/"checkpoint.json",state);_put(self.base/"progress.json",{"done":done,"total":total})

def _end_tree(pid,own=False):
    """Stop a job process and everything it started."""
    if os.name=="nt":subprocess.run(["taskkill","/PID",str(pid),"/T","/F"],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    else:
        try:os.killpg(pid,signal.SIGKILL)
        except (ProcessLookupError,PermissionError):pass

def child(root,job):
    """Entry of the job process. It ends with its worker, and a lock keeps two attempts apart."""
    source=take_input()
    def watch():
        try:
            while os.read(source,1):pass
        except OSError:pass
        _end_tree(os.getpid());os._exit(9)
    threading.Thread(target=watch,daemon=True).start()
    root=_root(root);base=jobs.folder(root,job);fd=open_lock(base/"lock");end=time.monotonic()+20
    while not lock_file(fd,wait=False):
        if time.monotonic()>end:print("An earlier attempt is still running");os._exit(3)
        time.sleep(0.2)
    code=0
    try:
        spec=jobs.check(root,load_object(base/"spec.json",16*MIB),older=True)
        if spec["job_id"]!=job:raise ValueError("spec.json describes another job")
        ctx=Context(root,base,spec);TYPES[spec["type"]].run(ctx)
        if (ctx.work/LAID).is_dir():shutil.rmtree(ctx.work/LAID)  # second names of the inputs, or copies
    except (ValueError,OSError,KeyError,TypeError) as e:
        _put(base/"error.json",{"error":f"{e}"[:500],"again":isinstance(e,OSError)});print("Error:",e);code=1
    except BaseException:
        import traceback
        traceback.print_exc();code=2
    with contextlib.suppress(Exception):_put(base/usage.OWN,usage.own())  # a number that is missing is no fault of the job
    sys.stdout.flush();sys.stderr.flush();os._exit(code)

# ---- worker

def _measure(folder):
    """Files below a folder and their total size. Links are refused."""
    rows=[];total=0
    for d,dirs,files in os.walk(folder):
        for n in (*dirs,*files):
            if is_link(Path(d,n)):raise ValueError("The result contains a link")
        for n in files:
            p=Path(d,n)
            try:size=p.stat().st_size
            except FileNotFoundError:continue
            rows.append(p);total+=size
    return rows,total

def _log(pipe,path):
    """Copy output to a file up to a limit, and keep reading so that the job never blocks."""
    left=LOG_CAP
    with path.open("ab") as f:
        while True:
            b=pipe.read1(65536)
            if not b:break
            if left>0:
                f.write(b[:left]);left-=len(b)
                if left<=0:f.write(b"\n[log limit reached]\n")
                f.flush()

def _result(root,job):return _inside(root,f"runs/jobs/{job}")[1]

def check_record(d,job,spec=None):
    """The fields of job.json alone. Returns its file list; paths are plain names below out/."""
    def fail(why):raise ValueError("Invalid result: "+why)
    whole=lambda v,low:type(v) is int and v>=low
    if not isinstance(d,dict) or set(d)!={"schema_version","kind","job_id","spec","location","attempt","seconds","files","bytes"} or not whole(d["schema_version"],1) or d["schema_version"]!=1 or d["kind"]!="job-result":fail("unknown record")
    own=d["spec"]
    if d["job_id"]!=job or not isinstance(own,dict) or own.get("job_id")!=job or "J-"+digest_object({k:v for k,v in own.items() if k!="job_id"})[:24]!=job or spec is not None and canonical(own)!=canonical(spec):fail("it belongs to another job")
    if own.get("type") not in TYPES or d["location"] not in jobs.LOCATIONS or not whole(d["attempt"],1) or type(d["seconds"]) not in (int,float) or not 0<=d["seconds"]<1e9 or not whole(d["bytes"],0):fail("damaged record")
    files=d["files"]
    if not isinstance(files,list) or len(files)>MAX_FILES or any(not isinstance(f,dict) or set(f)!={"path","size","sha256"} or not isinstance(f["path"],str) or not isinstance(f["sha256"],str) or not re.fullmatch("[0-9a-f]{64}",f["sha256"]) or not whole(f["size"],0) for f in files):fail("damaged file list")
    if any(PurePosixPath(f["path"]).as_posix()!=f["path"] or f["path"].startswith("/") or re.search(r"(^|/)\.\.?(/|$)|[\x00-\x1f\\:]",f["path"]) for f in files):fail("unsafe path")
    if not files and not TYPES[own["type"]].may_be_empty:fail("no files")
    if len({f["path"] for f in files})!=len(files) or sum(f["size"] for f in files)!=d["bytes"]:fail("damaged file list")
    return files

def check_result(root,job,spec=None,tick=None,place=None):
    """Read a finished job and compare all of it with its record. spec is the job as the queue has it."""
    def fail(why):raise ValueError("Invalid result: "+why)
    from .filecare import GONE,gone
    root=_root(root);jobs.folder(root,job);away=gone(root,job) if place is None else frozenset();place=place or _result(root,job);out=place/"out"
    if is_link(place) or not place.is_dir() or {p.name for p in place.iterdir()}-({GONE} if away else set())!={"out","job.json"}:fail("expected exactly job.json and out")
    if is_link(out) or not out.is_dir() or is_link(place/"job.json"):fail("out must be a real folder and job.json a real file")
    d=load_object(place/"job.json",64*MIB);listed={f["path"]:f for f in check_record(d,job,spec) if f["path"] not in away};rows,total=_measure(out);found={p.relative_to(out).as_posix():p for p in rows}
    if set(found)!=set(listed) or total!=sum(f["size"] for f in listed.values()):fail("other files than recorded")
    for k,p in found.items():
        if stream_hash(p,tick)!={x:listed[k][x] for x in ("size","sha256")}:fail("a file was changed")
    return d

class _Cancelled(Exception):pass

def _run(q,claimed,location,log=print):
    """One attempt, told in the log."""
    spec=claimed["spec"];job=spec["job_id"];start=time.monotonic();who={"part":"worker","task":job,"op":diagnostics.current() or uuid.uuid4().hex[:12]}
    diagnostics.log("INFO","job.start",data={"type":spec["type"],"location":location,"attempt":claimed["attempt"],"files":len(spec.get("inputs") or ())},**who)
    with diagnostics.within(who["op"]):
        try:state=_attempt(q,claimed,location,log)
        except BaseException as e:diagnostics.failure("job.end",e,level="WARNING" if isinstance(e,KeyboardInterrupt) else "ERROR",stack=isinstance(e,Exception),ms=1000*(time.monotonic()-start),**who);raise
    # What a failed job said, and its last lines when the fault was in the engine itself.
    why=None
    if state not in ("done","cancelled"):
        e={};end=""
        with contextlib.suppress(ValueError,OSError):base=jobs.folder(q.root,job);e=_get(base/"error.json") or {};end=diagnostics.tail(base/"log.txt")
        why={"type":"job","text":e.get("error") or str(state),**({"stack":end[end.rfind("Traceback (most"):]} if "Traceback (most" in end else {})}
    used={}
    with contextlib.suppress(ValueError,OSError):used={k:v for k,v in (usage.of(q.root,job) or {}).items() if k in usage.NUMBERS and v is not None}
    diagnostics.log("INFO" if state in ("done","cancelled") else "WARNING" if state in (None,"queued") else "ERROR","job.end",ms=1000*(time.monotonic()-start),error=why,data={"type":spec["type"],"state":state,**used},**who)
    if spec["type"] in memory.TOOL:memory.after(q.root,spec,state,why=why and why["text"],used=used,seconds=used.pop("seconds",None) or time.monotonic()-start)
    if state=="done" and location=="local":_remember(q.root,job,who)
    return state
def _remember(root,job,who):
    """What a program holds is found by agents and in the window only after it is in the index, so that happens without being asked."""
    from . import knowledge
    try:
        if not any(r["job"]==job for r in knowledge.results(root)):return
        with diagnostics.operation("index",expected=(ValueError,OSError),**{k:v for k,v in who.items() if k!="op"}) as seen:
            r=knowledge.gather(root,job,authorized=True);seen["added"]=len(r["added"]);versions.keep(root,job)
            if r["problems"]:raise ValueError(r["problems"][0]["problem"])
    except (ValueError,OSError,KeyError,TypeError):pass  # told in the log; the window offers it again
def _attempt(q,claimed,location,log=print):
    """One attempt. Returns the state the job has afterwards, or None if the lease was lost."""
    spec,lease=claimed["spec"],claimed["lease"];job=spec["job_id"];root=q.root;limit=spec["limits"];p=group=gauge=None;start=last=time.monotonic()
    def alive():
        """Keep the lease during long checks, and stop them when the job is cancelled."""
        nonlocal last
        if time.monotonic()-last>=BEAT:
            last=time.monotonic()
            if q.heartbeat(job,lease):raise _Cancelled
    try:
        base=jobs.folder(root,job);final=_result(root,job);_make(root,base)
        if final.exists():
            # A crash after publishing: accept the result only if it is complete.
            try:check_result(root,job,spec,alive)
            except (ValueError,OSError,KeyError,TypeError):return q.fail(job,lease,f"runs/jobs/{job} exists and is not a valid result; look at it and move it away",again=False)
            return q.finish(job,lease,lambda:None)
        q.prepare(spec,alive)
        for n in ("error.json","progress.json",usage.FILE,usage.OWN):(base/n).unlink(missing_ok=True)
        _put(base/"spec.json",spec);env={k:v for k,v in os.environ.items() if k.upper() in _ENV};env.update(PYTHONPATH=os.pathsep.join(x for x in sys.path if x),PYTHONUTF8="1",PYTHONDONTWRITEBYTECODE="1")
        with (base/"log.txt").open("ab") as f:f.write(f"--- run {claimed.get('run',1)}, attempt {claimed['attempt']}, {location}, {time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}\n".encode())
        extra={"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP} if os.name=="nt" else {"start_new_session":True}
        args=[sys.executable,*ENTRY,str(root),job];extra.update(cwd=Path(__file__).parents[1],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT);card=spec["params"].get("backend") in ("realesrgan","model") and spec["params"].get("device")!="cpu";before=monitor.gpus() if card else None
        if os.name=="nt":
            try:group=winjob.Job();p=group.start(args,**extra)
            except OSError:  # without its group a job works as before, and is not measured
                if group is not None:group.close();group=None
        if p is None:p=subprocess.Popen(args,**extra)
        gauge=usage.Gauge(base,p,claimed["attempt"],_put,group,card,before)
        reader=threading.Thread(target=_log,args=(p.stdout,base/"log.txt"),daemon=True);reader.start();beat=0;asked=measured=time.monotonic();stop=None
        while p.poll() is None and stop is None:
            time.sleep(POLL);now=time.monotonic();gauge.look()
            if now-beat>=BEAT or beat==0:
                beat=now
                if q.heartbeat(job,lease,_get(base/"progress.json")):stop=(jobs.STOPPED,False)
            elif now-asked>=1 and (asked:=now) and q.cancelled(job):stop=(jobs.STOPPED,False)
            if now-start>limit["seconds"]:stop=(f"Time limit of {limit['seconds']} seconds reached",False)
            if now-measured>=2:
                measured=now
                if _measure(base/"work")[1]>limit["output_bytes"]:stop=(f"Output limit of {limit['output_bytes']} bytes reached",False)
        if stop:
            _end_tree(p.pid);p.wait();reader.join(5);return q.fail(job,lease,*stop[:1],again=stop[1])
        reader.join(5);last=time.monotonic()
        if q.heartbeat(job,lease,_get(base/"progress.json")):raise _Cancelled
        if p.returncode:
            e=_get(base/"error.json") or {"error":f"The job process ended with code {p.returncode}","again":True};return q.fail(job,lease,str(e.get("error")),again=e.get("again") is True)
        rows,total=_measure(base/"work"/"out")
        if total>limit["output_bytes"]:return q.fail(job,lease,f"Output limit of {limit['output_bytes']} bytes reached",again=False)
        if not rows and not TYPES[spec["type"]].may_be_empty or len(rows)>MAX_FILES:return q.fail(job,lease,"The job left no files" if not rows else "The job left too many files",again=False)
        files=sorted(({"path":x.relative_to(base/"work"/"out").as_posix(),**stream_hash(x,alive)} for x in rows),key=lambda r:r["path"])
        _put(base/"work"/"job.json",{"schema_version":1,"kind":"job-result","job_id":job,"spec":spec,"location":location,"attempt":claimed["attempt"],"seconds":round(time.monotonic()-start,1),"files":files,"bytes":total})
        for x in (base/"work").iterdir():
            if x.name not in ("out","job.json"):raise ValueError("The job left an unexpected file: "+x.name[:80])
        _make(root,final.parent);state=q.finish(job,lease,lambda:os.replace(base/"work",final))
        if state=="done":(base/"checkpoint.json").unlink(missing_ok=True)
        return state
    except _Cancelled:
        try:return q.fail(job,lease,jobs.STOPPED,again=False)
        except jobs.LostLease:return None
    except jobs.LostLease:
        log(f"{job}: the lease has ended or the job was closed");return None
    except KeyboardInterrupt:
        if p is not None and p.poll() is None:_end_tree(p.pid);p.wait()
        try:q.release(job,lease)
        except jobs.LostLease:pass
        raise
    except (ValueError,OSError) as e:
        try:return q.fail(job,lease,f"{e}",again=isinstance(e,OSError))
        except jobs.LostLease:return None
    finally:
        if p is not None and p.poll() is None:_end_tree(p.pid);p.wait()
        if gauge is not None:gauge.end()
        if group is not None:group.close()
        if p is not None:p.stdin.close();p.stdout.close()

def _follow():
    """Stop this worker properly when the program that started it closes standard input. Works the same on Windows and Linux.
    Python drops an interrupt that arrives in some places, such as a destructor. The event stays, so the worker still stops before its next step."""
    source=take_input();closed=threading.Event()
    def watch():
        try:
            while os.read(source,1):pass
        except OSError:pass
        closed.set();_thread.interrupt_main()
    threading.Thread(target=watch,daemon=True).start();return closed

def work(root,*,location,authorized,max_jobs=None,idle_seconds=0,probe=False,keep_free=5*GIB,log=print,queue=None,follow_stdin=False,until=None,tell=lambda idle_until:None):
    """Run jobs until the queue has none that fit, or until() is true between two jobs. There is no service: the worker ends by itself.

    tell() hears None when a job begins, and the time at which the worker will end when it begins to wait."""
    if not authorized:raise ValueError("Explicit authorization required")
    if location not in jobs.LOCATIONS:raise ValueError("Say where this worker runs: local or cloud")
    if max_jobs is not None and (type(max_jobs) is not int or max_jobs<1) or type(idle_seconds) is not int or not 0<=idle_seconds<=86400 or type(keep_free) is not int or keep_free<0:raise ValueError("Invalid worker limits")
    q=queue or jobs.Queue(root);caps=capabilities.discover(q.root,probe=probe);me=uuid.uuid4().hex[:12];done=[];idle=time.monotonic();ended="queue_empty";waits=False;q.seen(me,location,caps)
    def stop(*_):raise KeyboardInterrupt
    old=signal.signal(signal.SIGTERM,stop) if threading.current_thread() is threading.main_thread() else None
    closed=_follow() if follow_stdin else threading.Event()
    try:
        while max_jobs is None or len(done)<max_jobs:
            if closed.is_set():ended="stopped";break
            if until and until():ended="changed";break
            claimed=q.claim(me,location,caps,disk_free=shutil.disk_usage(q.root).free,reserve=keep_free)
            if claimed is None:
                if getattr(q,"pause",None):ended="paused";break
                if time.monotonic()-idle>=idle_seconds:break
                if not waits:waits=True;tell(time.time()+idle_seconds-(time.monotonic()-idle))
                wake=time.monotonic()+min(q.poll,max(0.1,idle_seconds/10))
                while not closed.is_set() and (left:=wake-time.monotonic())>0:time.sleep(min(0.5,left))  # short steps, so that a stop is noticed
                continue
            waits=False;tell(None);done.append({"job_id":claimed["spec"]["job_id"],"state":_run(q,claimed,location,log)});idle=time.monotonic()
        else:ended="job_limit"
    except KeyboardInterrupt:ended="stopped"
    finally:
        q.gone()
        if old is not None:signal.signal(signal.SIGTERM,old)
    waiting=q.waiting(caps,location,disk_free=shutil.disk_usage(q.root).free,reserve=keep_free)
    return {"status":"failed" if any(d["state"]=="failed" for d in done) else "ok","ended":ended,"worker":me,"location":location,"jobs":done,"not_for_this_worker":waiting}

if __name__=="__main__":child(sys.argv[1],sys.argv[2])
