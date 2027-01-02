"""The plan of a texture folder, carried out: a sample first, then everything that is still missing.

The plan becomes one or more files in inputs/texture-plans/, and each is a job of the queue (type texture-set). The job reads the
textures where they are and writes results with the same relative places. One damaged texture does not stop the others; what is
finished counts, also after a pause, a crash or a new version. Times are only told from results of this computer.
"""
import errno
import functools
import json
import os
import re
import shutil
import statistics
import struct
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path,PurePosixPath
from . import artifacts,filecare,flow,jobs,policy,projects,texture_sets as sets
from .artifacts import _inside
from .evidence import digest_object,load_object
from .largefiles import MIB,stream_hash

GIB=1024**3;ROWS="results.jsonl";SAMPLE=12;PART=2000;PART_BYTES=20*GIB;MOST_RUNS=200
KEPT=("no_model","map_kept","map_unnamed","map_packed","kept_original");HOW=("class","scale","backend","format");NET=("model","tones")
_BYTES={"png":3,"rgba8":5.4,"bc1":.67,"bc4":.67}

def _key(r):
    net=r["backend"]!="lanczos";return (r["sha"],*(r[k] for k in HOW),(r.get("model") or "x4plus") if net else None,(r.get("tones") or "source") if net else None)
def _out(px,format):return int(px*_BYTES.get(format,1.34))+4096
def _lines(p):
    out=[]
    with p.open(encoding="utf-8") as f:
        for x in f:
            try:r=json.loads(x)
            except ValueError:break  # the last line of a job that was cut off
            if isinstance(r,dict):out.append(r)
    return out
@functools.lru_cache(maxsize=64)
def _read(path,stamp):return _lines(Path(path))
def results(root,job):
    """Rows of a finished job, or [] if its result is not here any more."""
    p=_inside(root,f"runs/jobs/{job}/out/{ROWS}")[1]
    if not p.is_file():return []
    v=_read(str(p),p.stat().st_mtime_ns);away=filecare.gone(root,job);return [r for r in v if r.get("problem") or not away.intersection("files/"+t for t in r["to"])] if away else v
def _jobs(d):return [j for r in d.get("runs",[]) for j in r["jobs"]]
def made(root,d):
    """{key: (job, row)} of everything that is ready for this folder. What a comparison made counts only where the plan itself did not make the same."""
    return {_key(r):(j,r) for x in sorted(d.get("runs",[]),key=lambda x:not x.get("compare")) for j in x["jobs"] for r in results(root,j) if not r.get("problem")}

# ---- what is missing

def at_scale(d,k,model=None):
    """The same plan for results at 2x or 4x, without changing the one of the person. What the plan only converts (scale 1) stays that."""
    if k is None and not model:return d
    if k not in (None,2,4):raise ValueError("Scales are 2 and 4")
    less=lambda v:[r for r in ({a:b for a,b in r.items() if a!="scale" or not k or b==1} for r in v or []) if len(set(r)-{"note","alternatives"})>1];p={**d["plan"],**({"scale":k} if k else {}),"rules":less(d["plan"].get("rules"))}
    if p.get("profile"):p["profile"]={**p["profile"],"rules":less(p["profile"].get("rules"))}
    if model:p["rules"].append({"where":{"path":"**"},"model":model})
    return {**d,"plan":p}
def _wanted(root,d,ai,only=None):
    """Every different texture of the plan once, with all places where its result belongs. only: these textures and no others."""
    out={};names=set();some=only and set(only);rows=[(r,s) for r,s,_ in _all(root,d,ai) if s];end=lambda s:"."+("png" if s["format"]=="png" else "dds");own={r["path"].casefold() for r,s in rows if r["path"].casefold().endswith(end(s))}
    for r,s in rows:
        p=PurePosixPath(r["path"]);to=str(p.with_suffix(end(s)))
        # wall.png and wall.tga would both become wall.png. The one that has this name already keeps it.
        if to.casefold() in names or to.casefold() in own and to.casefold()!=r["path"].casefold():to=str(p)+end(s)
        names.add(to.casefold())
        if some and r["path"] not in some:continue
        x={"sha":r["sha"],**s};k=_key(x)
        if k in out:out[k]["to"].append(to)
        else:out[k]={"path":r["path"],**x,"pixels":r["width"]*r["height"]*s["scale"]**2,"to":[to]}
    return out
def _sample(rows):
    """Small, middle and large textures of each group: enough to see and to measure."""
    groups={}
    for r in rows:groups.setdefault(tuple(r[k] for k in HOW),[]).append(r)
    out=[];n=max(1,min(3,SAMPLE//max(1,len(groups))))
    for v in groups.values():v.sort(key=lambda r:(r["pixels"],r["path"]));out+=[v[i] for i in dict.fromkeys({1:[len(v)//2],2:[0,len(v)-1]}.get(n,[0,len(v)//2,len(v)-1]))]
    return out[:SAMPLE]
COMPARED=4
def _subjects(root,d,ai,subject,paths):
    """The textures of a test: the ones that a person chose, or a few of the folder. subject: color, or values for maps with one value for each pixel."""
    if subject not in ("color","values"):raise ValueError("Compare color or values")
    flat={**d,"plan":{**d["plan"],"off":[],"rules":[],"profile":None,"method":"classic"}};rows={}
    for r,s,_ in _all(root,flat,ai):
        if s is None or paths and r["path"] not in paths:continue
        value=s["class"]=="data" and r["map"] in sets.SCALARS and r["gray"] and not json.loads(r["told"] or "{}").get("channels")
        if paths and not (value or s["class"] in ("color","cutout")):raise ValueError(f"{r['path'][:200]}: no model of the list may make this kind of texture. Normal maps, packed channels and writing keep their original")
        if value if not paths and subject=="values" else paths or s["class"] in ("color","cutout"):rows.setdefault(r["sha"],{"sha":r["sha"],"path":r["path"],**s,"map":r["map"],"pixels":r["width"]*r["height"]*s["scale"]**2})
    v=sorted(rows.values(),key=lambda r:(r["pixels"],r["path"]))
    if paths:
        if lost:=set(paths)-{r["path"] for r in v}:raise ValueError("Not a texture of this plan, or the same picture twice: "+sorted(lost)[0][:200])
        if len(v)>COMPARED:raise ValueError(f"Compare at most {COMPARED} textures at once")
        return v
    if not v:raise ValueError("The plan has no color textures to compare" if subject=="color" else "This folder has no roughness, occlusion, height or metalness map with one value for each pixel")
    if subject=="values":first={r["map"]:r for r in reversed(v)};return [*first.values(),*(r for r in v if r not in first.values())][:COMPARED]
    n=min(COMPARED,len(v));return [v[i] for i in sorted({round(j*(len(v)-1)/max(1,n-1)) for j in range(n)})]
def _recipes(root,d,ai,control=False,chosen=None,subject="color",paths=None):
    """The same few textures, once for each model that this computer has for the scale of the plan, the ones that the owner puts first in front. chosen: only these. control: the exact method too, for its numbers. It is no remaster, so nobody has to look at it."""
    from .texture_trial import _first
    from .upscale import MODELS,backend_of,found,reads
    k=d["plan"]["scale"];here=found() if ai else []
    if k==1:raise ValueError("Choose scale 2 or 4 to compare methods")
    if chosen and (bad:=[m for m in chosen if m not in MODELS or m not in here or MODELS[m]["scale"]<k or "color" not in MODELS[m]["for"]]):raise ValueError("Not ready on this computer for colors at this scale: "+", ".join(bad)+". texture-models shows each")
    models=[m for m in chosen or sorted(MODELS,key=_first) if m in here and MODELS[m]["scale"]>=k and "color" in MODELS[m]["for"] and not (m=="x2plus" and k>2)]
    if not models:raise ValueError("The model for colors is not ready on this computer. Prepare it, or choose the classic method")
    some=_subjects(root,d,ai,subject,paths);out=[]
    for name,how in (*((("lanczos",{"backend":"lanczos","model":None,"tones":None}),) if control else ()),*((m+("" if t=="source" else "-tones"),{"backend":backend_of(m),"model":m,"tones":t}) for m in models for t in (("source","model") if m=="x4plus" else ("source",)))):
        for r in some:
            if how["model"] and not reads(how["model"],r["class"]) or name.endswith("-tones") and r["class"]=="data":continue
            p=PurePosixPath(r["path"]);out.append({**r,**how,"format":"png","to":[f"{name}/{p}.png"]})
    return out
def compared(root,ident):
    """The newest comparison: for each method its time and how well it brings back the original from a copy at the smaller size."""
    d=sets.load(root,ident);run=next((r for r in reversed(d.get("runs",[])) if r.get("compare") and any(results(root,j) for j in r["jobs"])),None)
    if run is None:return {"methods":[],"textures":[]}
    out={};files={}
    for j in run["jobs"]:
        for r in results(root,j):
            if r.get("problem"):continue
            name=r["to"][0].split("/",1)[0];m=out.setdefault(name,{"name":name,**{k:r.get(k) for k in ("backend",*NET,"device","scale")},"class":r["class"],"textures":0,"seconds":0.0,"pixels":0,"off":[],"shift":[],"unlike":[],"detail":[],"ram_peak_bytes":None,"gpu_peak_bytes":None});m["textures"]+=1;m["seconds"]+=r["seconds"];m["pixels"]+=r["pixels"]
            if x:=r.get("reference"):
                m["off"].append(x["mean_difference"])
                for k in ("unlike","detail"):m[k]+=[x[k]] if k in x else []
            if (x:=(r.get("measured") or {}).get("mean_difference_after_shrinking")) is not None:m["shift"].append(x)
            for k in ("ram_peak_bytes","gpu_peak_bytes"):m[k]=max((x for x in (m[k],r.get(k)) if x is not None),default=None)
            files.setdefault(r["path"],{})[name]={"class":r["class"],"job":j,"output":r["to"][0],"seconds":r["seconds"],"difference":(r.get("reference") or {}).get("mean_difference")}
    return {"at":run["at"],"methods":[{**{k:v for k,v in m.items() if k not in ("off","shift","seconds","pixels","unlike","detail")},"seconds_per_megapixel":round(m["seconds"]/m["pixels"]*1e6,3),"mean_difference":round(statistics.mean(m["off"]),2) if m["off"] else None,**{k:round(statistics.mean(m[k]),3) if m[k] else None for k in ("unlike","detail")},"mean_shift":round(statistics.mean(m["shift"]),2) if m["shift"] else None} for m in out.values()],"textures":[{"path":p,"results":v} for p,v in files.items()],
            "scope":"mean_difference: each texture was made smaller, enlarged again and compared with itself, 0 to 255 for each channel. Lower is closer for these textures. It does not say what looks better. unlike: whether each area has the same kind and amount of detail, wherever each grain lies; 0 is the same, lower is more alike. detail: the fine detail of the result for that of the texture; 1 is as much. mean_difference and unlike often name different methods, so look at the results. mean_shift: how far the colors of the result, made smaller again, are from the texture. The memory is the most that the job held while the method worked, with everything that was loaded."}
def _reference(u,path,kind,k,**kw):
    """Make a texture smaller, enlarge it again and compare it with itself. None if it is too small for that."""
    import numpy as np
    from PIL import Image
    from . import looks
    from .textureforge import _read
    im=_read(path)[0].convert("RGB");w,h=im.width//k*k,im.height//k*k
    if min(w,h)//k<16:return None
    im=im.crop((0,0,w,h));small=im.resize((w//k,h//k),Image.Resampling.BOX);big=np.asarray(u.enlarge(small,kind="data" if kind=="data" else "color",scale=k,**kw)[0].convert("RGB"));was=np.asarray(im);return {"mean_difference":round(float(abs(big.astype(int)-was.astype(int)).mean()),3),"size":[w//k,h//k],**{x:v for x,v in looks.both(was,big).items() if x in ("ssim","unlike","detail")}}
def kept(rows):
    """For each kind of texture, what its results kept of the original, from what was measured when each one was made. Nothing is read again."""
    out={};two=lambda v:{"mean":round(statistics.mean(v),3),"max":round(max(v),3)} if v else None
    for r in rows:
        x=out.setdefault("normal" if r["class"]=="normal-xy" else r["class"],{"textures":0,"angle":[],"angle_max":[],"value":[],"area":[],"alpha":[],"packed":[],"packed_angle":[]});f=r.get("measured") or {};d=(r.get("dds") or {}).get("measured") or {};x["textures"]+=1
        if a:=f.get("angle_after_shrinking_degrees"):x["angle"].append(a["mean"]);x["angle_max"].append(a["max"])
        if (v:=f.get("mean_difference_after_shrinking")) is not None:x["value"].append(v)
        if (v:=f.get("alpha_difference_after_shrinking")) is not None:x["alpha"].append(v)
        if a:=f.get("covered_area"):x["area"].append(100*abs(a["after"]-a["before"]))
        if a:=d.get("angle_degrees"):x["packed_angle"].append(a["mean"])
        elif d:x["packed"].append(d["mean_error"])
    return [{"class":c,"textures":x["textures"],"angle_degrees":{"mean":round(statistics.mean(x["angle"]),3),"max":max(x["angle_max"])} if x["angle"] else None,"value":two(x["value"]),"alpha":two(x["alpha"]),"area_points":two(x["area"]),"dds":two(x["packed"]),"dds_angle_degrees":two(x["packed_angle"])} for c,x in sorted(out.items())]
def _parts(rows):
    out=[[]];size=0
    for r in rows:
        b=_out(r["pixels"],r["format"])*len(r["to"])
        if out[-1] and (len(out[-1])>=PART or size+b>PART_BYTES):out.append([]);size=0
        out[-1].append(r);size+=b
    return out
def _states(root):return {r["job_id"]:r for r in jobs.Queue(root).list()} if _inside(root,"private/queue.db")[1].is_file() else {}

def begin(root,ident,*,authorized,device,ai,sample=False,compare=False,memory_percent=80,control=False,models=None,scale=None,paths=None,subject="color",precision="fp32"):
    """Queue what is missing. precision: fp32, or smaller numbers on the card: fp16, bf16, or fast (the one that each model was made for); what is ready is not made again for it. scale: 2 or 4, to have the other size too; the plan of the person stays as it is. paths: only these textures. subject: what a comparison is about. device is where the model calculates, cpu or gpu, and is never exchanged later."""
    from .upscale import refuse_precision
    if not authorized:raise ValueError("Explicit authorization required")
    if device not in ("cpu","gpu"):raise ValueError("Say where to calculate: cpu or gpu")
    refuse_precision(precision,device)
    d=d_=sets.load(root,ident)
    if not Path(d["folder"]).is_dir():raise ValueError("This folder is not there now")
    if flow.settings(root)["mode"]=="cloud":raise ValueError("A texture folder is read on this computer, and this project works only in the cloud. Change the mode of the project")
    now=_states(root)
    if any(now.get(j,{}).get("state") in ("queued","running","cancelling") for j in _jobs(d)):raise ValueError("This folder already has work in the queue")
    d=at_scale(d,scale);out_=Counter(why for _,s,why in _all(root,d,ai) if s is None) if not compare else {}
    if out_.get("no_ai"):raise ValueError("The model for colors is not ready on this computer, and an exact method is no remaster, so nothing was started. Prepare it (setup, or texture-models --download --authorized), or choose the classic method")
    if compare:rows=_recipes(root,d,ai,control,models,subject,paths)
    else:
        have=made(root,d);want=_wanted(root,d,ai,paths);rows=[r for k,r in want.items() if k not in have]
        if not want and out_.get("no_model"):raise ValueError(f"No model that this plan names is on this computer, and an exact method is no remaster. {out_['no_model']} textures keep their original. Get one with texture-models --download --authorized --only pbrify-v4, bring your own with texture-models --import, or choose the classic method")
        if not want:raise ValueError("Nothing in this plan is to be made. texture-set plan says why each texture stays as it is")
        if not rows:raise ValueError("Everything in this plan is ready")
    # One job has one scale, because a model is loaded for it.
    parts=[rows] if compare else [_sample(rows)] if sample else [rows];parts=[q for p in parts for k in sorted({r["scale"] for r in p}) for v in [[r for r in p if r["scale"]==k]] for q in ([v] if compare or sample else _parts(v))];need=sum(_out(r["pixels"],r["format"])*len(r["to"]) for p in parts for r in p)
    if shutil.disk_usage(root).free<need+GIB:raise ValueError("Not enough free disk space for the results")
    from .upscale import backend_of,found
    gone=sorted({r.get("model") or "x4plus" for p in parts for r in p if r["backend"]!="lanczos"}-set(found()))
    if gone:raise ValueError("Not on this computer: "+", ".join(gone)+". texture-models --download --authorized --only "+" ".join(gone)+" fetches it. Nothing was started, and no other model takes its place")
    refuse_precision(precision,device,sorted({r.get("model") or "x4plus" for p in parts for r in p if r["backend"]!="lanczos"}))
    place=_inside(root,"inputs/texture-plans")[1];artifacts._make(root,place);out=[];stamp=int(time.time())
    for i,p in enumerate(parts):
        plan={"schema_version":1,"kind":"texture-plan","set":ident,"folder":d["folder"],"part":[i+1,len(parts)],"made":time.time_ns(),"files":[{k:r[k] for k in ("path","sha",*HOW,*NET,"to")} for r in p],**({"reference":True} if compare else {})};name=f"{ident}-{digest_object(plan)[:12]}.json"
        (place/name).write_text(json.dumps(plan,ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n");a=artifacts.add(root,"inputs/texture-plans/"+name,authorized=True,origin="Plan of the texture folder "+"".join(c if c.isprintable() else "_" for c in d["name"])[:200])["id"]
        used=sorted({r.get("model") or "x4plus" for r in p if r["backend"]!="lanczos"});model=bool(used);params={"backend":"model" if any(backend_of(m)=="model" for m in used) else "realesrgan" if model else "lanczos",**({"models":used} if any(backend_of(m)=="model" for m in used) else {}),"scale":p[0]["scale"],"bc7":int(any(r["format"]=="bc7" for r in p)),"device":device if model else "cpu","memory_percent":memory_percent,**({"precision":precision} if model and precision!="fp32" else {})}
        size=sum(_out(r["pixels"],r["format"])*len(r["to"]) for r in p);out.append(flow.start(root,"texture-set",[a],params=params,limits={"seconds":86400,"output_bytes":max(GIB,3*size)},authorized=True)["job_id"])
    with projects._lock(root):d=sets.load(root,ident);d["runs"]=[*d.get("runs",[]),{"jobs":out,"at":stamp,"sample":sample,**({"compare":True} if compare else {}),**({"scale":scale} if scale and scale!=d_["plan"]["scale"] else {}),"files":sum(map(len,parts))}][-MOST_RUNS:];sets._save(root,d)
    return {"status":"queued","jobs":out,"files":sum(map(len,parts)),**({"keep_their_original":{k:out_[k] for k in KEPT if out_.get(k)}} if any(out_.get(k) for k in KEPT) else {})}
def receive(root,ident,rows,batch,models):
    """Queue the pictures that another program made from a batch (chainner.py). They go the way of every result: checked, written as the plan says, and kept as a job. rows: of _wanted, with given (the name in the folder) and given_sha. batch: {folder, edges, by, precision}."""
    d=sets.load(root,ident);plan={"schema_version":1,"kind":"texture-plan","set":ident,"folder":d["folder"],"part":[1,1],"made":time.time_ns(),"received":batch,"files":[{k:r[k] for k in ("path","sha",*HOW,*NET,"to","given","given_sha")} for r in rows]};check_plan(plan,root)
    place=_inside(root,"inputs/texture-plans")[1];artifacts._make(root,place);name=f"{ident}-{digest_object(plan)[:12]}.json";(place/name).write_text(json.dumps(plan,ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n")
    a=artifacts.add(root,"inputs/texture-plans/"+name,authorized=True,origin="Pictures that "+batch["by"]+" made")["id"];size=sum(_out(r["pixels"],r["format"])*len(r["to"]) for r in rows)
    if shutil.disk_usage(root).free<size+GIB:raise ValueError("Not enough free disk space for the results")
    j=flow.start(root,"texture-set",[a],params={"backend":"model" if models else "lanczos",**({"models":models} if models else {}),"scale":rows[0]["scale"],"bc7":int(any(r["format"]=="bc7" for r in rows)),"device":"cpu","received":1},limits={"seconds":86400,"output_bytes":max(GIB,3*size)},authorized=True)["job_id"]
    with projects._lock(root):d=sets.load(root,ident);d["runs"]=[*d.get("runs",[]),{"jobs":[j],"at":int(time.time()),"sample":False,"scale":rows[0]["scale"],"files":len(rows)}][-MOST_RUNS:];sets._save(root,d)
    return j
def _all(root,d,ai=True,**which):
    s,v=sets._where(**which)
    with sets.closing(sets._db(root,d["id"])) as db:return list(sets.steps(d,db.execute(f"SELECT *,{sets._KIND} is_,{sets._TRUST} trust FROM files WHERE {s} ORDER BY path",v),ai))
def _problems(root,d):return [{"path":r["path"],"problem":r["problem"]} for x in d.get("runs",[])[-1:] for j in x["jobs"] for r in results(root,j) if r.get("problem")]
def listed(root,ident,*,ai=False,only=None,limit=50,offset=0,**which):
    """Textures one by one: what they are, what the plan does with them, and every result that is still here, newest first."""
    if type(limit) is not int or not 1<=limit<=sets.AT_ONCE or type(offset) is not int or offset<0 or only not in (None,"planned","ready","missing","failed","out","hidden"):raise ValueError("Invalid search options")
    d=sets.load(root,ident);have=made(root,d);bad={x["path"]:x["problem"] for x in _problems(root,d)};by={};out=[];total=0
    for x in reversed(d.get("runs",[])):
        for j in () if x.get("compare") else reversed(x["jobs"]):
            for r in results(root,j):
                if not r.get("problem"):by.setdefault(r["sha"],[]).append((j,r))
    for r,s,why in _all(root,d,ai,**which):
        at=have.get(_key({"sha":r["sha"],**s})) if s else None;state="hidden" if why=="hidden" else "out" if s is None else "ready" if at else "failed" if r["path"] in bad else "missing"
        if state=="hidden"!=only or only and only!=state and not (only=="planned" and s) and not (only=="missing" and state=="failed"):continue
        total+=1
        if not offset<total<=offset+limit:continue
        out.append({**{k:r[k] for k in ("path","size","width","height","form","mips","alpha","trust","skip","problem","way")},"kind":r["is_"],"why":"person" if r["own"] is not None else r["why"],"state":state,"out_why":why,"plan":s,"failed":bad.get(r["path"]) if state=="failed" else None,
            "results":[{"job":j,"output":x["to"][0],"shared":len(x["to"]),"current":bool(at) and at[0]==j and at[1]["to"]==x["to"],**{k:x.get(k) for k in ("class","backend",*NET,"scale","format","width","height","seconds","device","size")}} for j,x in by.get(r["sha"],[])[:20]]})
    return {"total":total,"files":out,**({"next_offset":offset+limit} if offset+limit<total else {})}
def methods(root,ident,*,ai=False,control=False,models=None,subject="color",paths=None,scale=None):
    """What a comparison of methods would make: the methods and the textures. Nothing is made."""
    rows=_recipes(root,at_scale(sets.load(root,ident),scale),ai,control,models,subject,paths);return {"methods":list(dict.fromkeys(r["to"][0].split("/",1)[0] for r in rows)),"textures":[{k:r[k] for k in ("path","class","pixels")} for r in {r["path"]:r for r in rows}.values()]}
def pause(root,ident):
    """Stop after the piece in hand. What is finished stays, and go_on() continues there."""
    q=jobs.Queue(root);now=_states(root);v=[j for j in _jobs(sets.load(root,ident)) if now.get(j,{}).get("state") in ("queued","running")]
    if not v:raise ValueError("Nothing of this folder is in the queue")
    return {"states":[q.cancel(j) for j in reversed(v)]}
def go_on(root,ident):
    d=sets.load(root,ident);now=_states(root);last=d["runs"][-1]["jobs"] if d.get("runs") else []
    v=[j for j in last if now.get(j,{}).get("state") in ("failed","cancelled")]
    if not v:raise ValueError("Nothing of this folder waits to go on")
    q=jobs.Queue(root);return {"states":[q.retry(j) for j in v]}

# ---- how far it is, and what the rest takes

def _kind(r):return (r["backend"],r["format"],(r.get("model") or "x4plus") if r["backend"]!="lanczos" else None)
def _rates(rows):
    """{(method, format, model): seconds for a million pixels, one number for each texture}"""
    out={}
    for r in rows:
        if r.get("seconds") and r.get("pixels") and not r.get("by"):out.setdefault(_kind(r),[]).append(r["seconds"]/r["pixels"]*1e6)
    return out
def estimate(todo,done,device=None):
    """Seconds for the rest as a range, from results of this computer. Groups without a measurement are named and not guessed."""
    rates=_rates([r for r in done if device is None or r["backend"]=="lanczos" or r["device"]==device]);low=high=0;without=0;n=0
    for r in todo:
        v=rates.get(_kind(r))
        if not v:without+=1;continue
        n+=1;mid=statistics.median(v);a,b=(min(v),max(v)) if len(v)>1 else (mid*.5,mid*2);low+=a*r["pixels"]/1e6;high+=b*r["pixels"]/1e6
    return {"low_seconds":round(low,1),"high_seconds":round(high,1),"covered":n,"without":without,"measured":sum(map(len,rates.values()))}
def state(root,ident,*,ai=False,device=None):
    from . import usage
    d=sets.load(root,ident);now=_states(root);have=made(root,d);want=_wanted(root,d,ai);todo=[r for k,r in want.items() if k not in have];runs=[]
    for r in reversed(d.get("runs",[])[-20:]):
        v=[]
        for j in r["jobs"]:
            q=now.get(j) or {};rows=results(root,j);u=usage.of(root,j) or {};bad=[x for x in rows if x.get("problem")]
            v.append({"job":j,"state":q.get("state","removed" if not rows else "done"),"progress":q.get("progress"),"error":q.get("error"),"ready":len(rows)-len(bad),"failed":len(bad),"seconds":u.get("seconds"),"memory_peak_bytes":u.get("memory_peak_bytes"),"gpu_memory_peak_bytes":u.get("gpu_memory_peak_bytes")})
        runs.append({**{k:r[k] for k in ("at","sample","files")},"compare":bool(r.get("compare")),**({"scale":r["scale"]} if r.get("scale") else {}),"jobs":v})
    last=[x["state"] for x in runs[0]["jobs"]] if runs else [];failed=_problems(root,d)
    return {"wanted":len(want),"ready":len(want)-len(todo),"missing":len(todo),"runs":runs,"busy":any(s in ("queued","running","cancelling") for s in last),"paused":any(s in ("failed","cancelled") for s in last),"failed":failed[:50],"failed_count":len(failed),
            "kept":kept([have[k][1] for k in want if k in have]),"time":estimate(todo,[r for _,r in have.values()],device),"disk_bytes_at_most":sum(_out(r["pixels"],r["format"])*len(r["to"]) for r in todo)}
def pairs(root,ident,*,limit=50,offset=0):
    """Texture and result side by side, newest first."""
    d=sets.load(root,ident);v=[{"path":r["path"],"job":j,"output":r["to"][0],"class":r["class"],"backend":r["backend"],"device":r["device"],"scale":r["scale"],"format":r["format"],"width":r["width"],"height":r["height"],"seconds":r["seconds"],"kept":kept([r])[0]} for x in reversed(d.get("runs",[])) if not x.get("compare") for j in reversed(x["jobs"]) for r in results(root,j) if not r.get("problem")]
    return {"total":len(v),"results":v[offset:offset+limit]}
def export(root,ident,folder,*,authorized,ai=False,say=lambda **k:None,stop=lambda:False):
    """Copy every ready result of the plan into a new folder, with the relative places of the textures."""
    if not authorized:raise ValueError("Explicit authorization required")
    d=sets.load(root,ident);have=made(root,d);rows=[(to,*have[k]) for k,r in _wanted(root,d,ai).items() if k in have for to in r["to"]];base=Path(folder)
    if not rows:raise ValueError("Nothing of this plan is ready yet")
    if not base.is_dir():raise ValueError("Expected a real directory")
    b=base.resolve()
    if b.is_relative_to(Path(d["folder"]).resolve()) or b.is_relative_to(Path(root).resolve()):raise ValueError("Choose a folder outside of the project and of the textures")
    if shutil.disk_usage(base).free<sum(r["size"] for _,_,r in rows)+256*MIB:raise ValueError("Not enough free disk space for the copy")
    stem="".join(c if c.isalnum() or c in " -_" else "_" for c in d["name"]).strip()[:60] or "texturas";at=next(p for i in range(1000) if not (p:=base/(f"{stem}-prontas"+(f"-{i+1}" if i else ""))).exists());work=at.with_name(at.name+".part");work.mkdir();n=0
    try:
        for to,job,r in rows:
            if stop():raise ValueError("Stopped")
            src=_inside(root,f"runs/jobs/{job}/out/files/{r['to'][0]}")[1];p=work/to;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,p)
            if stream_hash(p)!={"size":r["size"],"sha256":r["output_sha"]}:raise ValueError("A result was changed: "+r["to"][0][:200])
            n+=1;say(phase="export",done=n,total=len(rows))
        os.replace(work,at)
    except BaseException:shutil.rmtree(work,ignore_errors=True);raise  # made here, a moment ago
    return {"folder":str(at),"files":n}

CLEAN=("comparisons","old","variants","packed","unfinished","previews")
def _spare(root,d,what,ai,inside=()):
    """{(job, output): (kind, row)} of the results that are only in the way. variants: what this very plan gives at the other scale; never counted as old, because packs may offer both."""
    out={};have=[(j,x,bool(r.get("compare"))) for r in d.get("runs",[]) for j in r["jobs"] for x in results(root,j) if not x.get("problem")]
    ready=made(root,d);uses=lambda p:{(ready[k][0],ready[k][1]["to"][0]) for k in _wanted(root,p,ai) if k in ready};used=uses(d)
    if "comparisons" in what:out.update({(j,x["to"][0]):("comparisons",x) for j,x,c in have if c and (j,x["to"][0]) not in used})  # one that the plan takes as its own result stays
    if {"old","variants","packed"}&set(what):
        other=set().union(*(uses(at_scale(d,k)) for k in (2,4)))-used if {"old","variants"}&set(what) else set()
        if "old" in what and any(w in ("no_ai","no_model") for _,_,w in _all(root,d,ai)):raise ValueError("The plan names models that are not on this computer now, so which results are old cannot be said")
        for j,x,c in have:
            k=(j,x["to"][0])
            if c or k in out:continue
            if "variants" in what and k in other:out[k]=("variants",x)
            elif "old" in what and k not in used and k not in other:out[k]=("old",x)
            elif "packed" in what and x.get("output_sha") in inside:out[k]=("packed",x)
    return out
def _places(root,d,now,what):
    """[(kind, folder or file, bytes, files)] that hold no finished result: the work of a job that failed or was stopped, and pages for the browser."""
    size=lambda p:[f.stat().st_size for f in p.rglob("*") if f.is_file()] if p.is_dir() else [p.stat().st_size];v=[]
    if "unfinished" in what:v+=[("unfinished",p) for j in _jobs(d) if now.get(j,{}).get("state") in ("failed","cancelled") and (p:=_inside(root,f"private/jobs/{j}/work")[1]).is_dir()]
    if "previews" in what and (at:=_inside(root,"private/previews")[1]).is_dir():v+=[("previews",p) for p in sorted(at.glob(d["id"]+"*.html"))]
    return [(k,p,sum(s),len(s)) for k,p in v for s in [size(p)] if s]
def _quiet(root,d):
    now=_states(root)
    if any(now.get(j,{}).get("state") in ("queued","running","cancelling") for j in _jobs(d)):raise ValueError("This folder has work in the queue. Wait for it, or stop it first")
    return now
def room(root,ident,*,ai=None):
    """What could be taken away from this folder and how much space each kind holds. Nothing is removed."""
    from .upscale import found
    d=sets.load(root,ident);ai=bool(found()) if ai is None else ai;now=_quiet(root,d);out={k:{"results":0,"bytes":0} for k in CLEAN if k!="packed"};note=None
    try:v=_spare(root,d,("comparisons","old","variants"),ai)
    except ValueError as e:v=_spare(root,d,("comparisons",),ai);note=str(e);out["old"]=out["variants"]=None
    for k,x in v.values():out[k]["results"]+=1;out[k]["bytes"]+=x["size"]*len(x["to"])
    for k,_,b,n in _places(root,d,now,CLEAN):out[k]["results"]+=n if k=="previews" else 1;out[k]["bytes"]+=b
    return {"kinds":out,**({"why_not":note} if note else {}),"stays":"The textures of the folder, the plan, the packs, and every result of the plan"}
def clean(root,ident,what,*,zips=(),approve=None,authorized=False):
    """Take away what is only in the way: comparisons (every finished test of methods), old (results of this folder that the plan uses at no scale), variants (those of the plan at the other scale), packed (results that lie in these ZIPs, after each ZIP was held against its manifest), unfinished (the work of stopped jobs, which then begin again) and previews (pages for the browser).
    First the list, with its sizes and a code; only the same list with that code is removed. The textures of the person and the plan never change."""
    what=list(dict.fromkeys(what))
    if not what or set(what)-set(CLEAN):raise ValueError("Say what to take away: "+", ".join(CLEAN))
    if ("packed" in what)!=bool(zips):raise ValueError("For packed, name the finished ZIPs with --zips")
    from .upscale import found
    d=sets.load(root,ident);now=_quiet(root,d);inside=set()
    if zips:
        from . import modpacks
        for p in zips:
            r=modpacks.verify(Path(p))
            if r["problems"]:raise ValueError(f"{Path(p).name} did not pass its own check, so nothing is taken away: {str(r['problems'][0])[:200]}")
            inside|={f["sha256"] for f in modpacks.manifest(Path(p))["files"]}
    spare=_spare(root,d,what,bool(found()),inside);more=_places(root,d,now,what)
    if not spare and not more:return {"status":"nothing","what":what,"remove":0,"bytes":0}
    pictures=[{"job":j,"output":"files/"+t} for (j,_),(_,x) in spare.items() for t in x["to"]];count=Counter(k for k,_ in spare.values());count.update(k for k,*_ in more);told={"what":dict(count),"results":len(spare),"stays":"The textures of the folder, the plan, the packs, and every other result"};p=filecare.plan(root,pictures=pictures) if pictures else {"bytes":0,"kept":[],"approve":None}
    base=Path(root).resolve();code=policy.ticket("texture-clean",ident,p["approve"],[[k,x.resolve().relative_to(base).as_posix(),b,n] for k,x,b,n in more]) if more else p["approve"]
    if approve is None:return {"status":"planned",**told,"bytes":p["bytes"]+sum(x[2] for x in more),"kept":p["kept"],"approve":code,"note":"Nothing was removed. The same command with --approve CODE --authorized takes exactly these away"}
    if not authorized:raise ValueError("Explicit authorization required")
    if approve!=code:raise ValueError("This list changed since it was shown. Look at it again")
    r=filecare.remove(root,pictures=pictures,approve=p["approve"],authorized=True) if p["approve"] else {"removed":[],"kept":p["kept"]};gone=sum(x["size"] for x in r["removed"])
    for _,x,b,_ in more:
        # Both lie in the private part of the project, and were measured a moment ago.
        if x.is_dir():shutil.rmtree(x,ignore_errors=True)
        else:x.unlink(missing_ok=True)
        gone+=0 if x.exists() else b
    return {"status":"removed",**told,"bytes":gone,"kept":r["kept"]}

# ---- who made what

def makers(rows):
    """Every model that really made something here, with its pinned file, and what was made by calculation. Counted from the finished textures, so a stop, another computer or a second model in the same job loses none."""
    from .upscale import known,maker
    out={}
    for r in rows:
        if r.get("problem"):continue
        m=maker(r);e=out.setdefault(m["model"] or m["name"],{**m,**({"weights_sha256":known().get(m["model"],{}).get("sha256")} if m["ai"] else {}),"textures":0,"seconds":0.0,"devices":[],"precisions":[]});e["textures"]+=1;e["seconds"]=round(e["seconds"]+(r.get("seconds") or 0),3)
        if r.get("device") not in (*e["devices"],None):e["devices"].append(r["device"])
        if r.get("precision") not in (*e["precisions"],None):e["precisions"].append(r["precision"])
    return list(out.values())
def audit(root,ident,*,deep=True):
    """Whether plan, queue, log, rows, summary and files of this folder tell the same story: the same model, the same device, and every file as it was written. deep: read every result again. Nothing is changed."""
    from .upscale import maker
    d=sets.load(root,ident);now=_states(root);out=[];seen={};twice=0
    for run in d.get("runs",[]):
        for j in run["jobs"]:
            rows=results(root,j);bad=[];say=lambda what,**k:bad.append({"what":what,**k}) if len(bad)<50 else None;base=_inside(root,f"runs/jobs/{j}/out")[1]
            if not rows:out.append({"job":j,"state":now.get(j,{}).get("state","removed"),"textures":0,"problems":[]});continue
            try:spec=jobs.Queue(root).show(j)["spec"];plan=load_object(_inside(root,spec["inputs"][0]["path"])[1],64*MIB);asked={(r["path"],r["to"][0]):r for r in plan["files"]};p=spec["params"]
            except (ValueError,OSError,KeyError,IndexError):asked=None;p={}
            for r in rows:
                if r.get("problem"):continue
                w=(asked or {}).get((r["path"],r["to"][0]));who=maker(r)
                if asked is not None and (w is None or maker(w)["model"]!=who["model"] or any(w[k]!=r[k] for k in ("class","scale","format"))):say("not what the plan asked",path=r["path"],asked=w and maker(w)["name"],made=who["name"])
                if who["ai"] and p and not r.get("reused") and r["device"]!=("chaiNNer" if p.get("received") else p.get("device")):say("another device",path=r["path"],asked=p.get("device"),used=r["device"])
                if not run.get("compare"):twice+=_key(r) in seen;seen[_key(r)]=j
                for to in r["to"]:
                    at=base/"files"/to
                    if not at.is_file():say("the file is gone",path=to)
                    elif at.stat().st_size!=r["size"] or deep and stream_hash(at)["sha256"]!=r["output_sha"]:say("the file was changed",path=to)
            names={maker(r)["model"] for r in rows if not r.get("problem") and maker(r)["ai"]}
            if p and not names<=set(p.get("models") or (["x4plus"] if p.get("backend")!="lanczos" else [])):say("the queue names other models",queue=p.get("models"),made=sorted(names))
            log=jobs.folder(root,j)/"log.txt"
            if log.is_file():
                told={x.get("id") for l in log.read_text(encoding="utf-8",errors="replace").splitlines() if l.startswith("model: {") for x in [_line(l[7:])]}
                if told-{None}-names and all(not r.get("problem") for r in rows):say("the log names other models",log=sorted(told-{None}),made=sorted(names))
            s=_inside(root,f"runs/jobs/{j}/out/summary.json")[1]
            if s.is_file() and (m:=load_object(s,MIB).get("made_by")) is not None and {x["model"] for x in m if x["ai"]}!=names:say("the summary names other models",made=sorted(names))
            out.append({"job":j,"state":now.get(j,{}).get("state","done"),"textures":sum(not r.get("problem") for r in rows),"refused":sum(bool(r.get("problem")) for r in rows),"made_by":makers(rows),"problems":bad})
    return {"kind":"texture-audit","set":ident,"ok":not any(x["problems"] for x in out),"read_again":deep,"jobs":out,"made_twice":twice,"scope":"Whether the records agree with each other and with the files. It says nothing about how a texture looks, and nothing about a game."}
def _line(t):
    try:v=json.loads(t)
    except ValueError:return {}
    return v if isinstance(v,dict) else {}

# ---- the job

def check_plan(p,root=None):
    if p.get("schema_version")!=1 or p.get("kind")!="texture-plan" or not isinstance(p.get("files"),list) or not p["files"]:raise ValueError("This is not a texture plan")
    names=set()
    for r in p["files"]:
        for n in (r["path"],*r["to"]):
            if not isinstance(n,str) or not n or len(n)>420 or "\\" in n or ":" in n or not n.isprintable() or any(x in ("",".","..") for x in n.split("/")):raise ValueError("The plan names an invalid place")
        for n in r["to"]:
            if n.casefold() in names:raise ValueError("The plan names a result twice")
            names.add(n.casefold())
    # Only a folder that the person chose in this project is read, whatever a plan says.
    if root is not None and sets.load(root,p["set"])["folder"]!=p["folder"]:raise ValueError("The plan names another folder than the one that was chosen")
    if (g:=p.get("received")) is not None:
        if not isinstance(g,dict) or set(g)-{"border"}!={"folder","edges","by","precision"} or type(g.get("border",0)) is not int or not 0<=g.get("border",0)<=64 or not isinstance(g["by"],str) or not 0<len(g["by"])<=60 or any(not isinstance(r.get("given"),str) or not re.fullmatch(r"[0-9A-Za-z._-]{1,120}\.png",r["given"]) for r in p["files"]):raise ValueError("The plan names an invalid place")
        if root is not None and g["folder"] not in [b["folder"] for b in sets.load(root,p["set"]).get("batches",[])]:raise ValueError("The plan names a folder that is no batch of these textures")
    return p
def _earlier(root,d,own):
    """Results of attempts that never ended, for example from an older version: {key: (file, row)}."""
    out={}
    for j in _jobs(d):
        base=_inside(root,f"private/jobs/{j}/work/out")[1]
        if j==own or not (base/ROWS).is_file():continue
        try:out.update({_key(r):(base/"files"/r["to"][0],r) for r in _lines(base/ROWS) if not r.get("problem")})
        except (OSError,KeyError,TypeError):continue
    return out
def _crowd(rows,free):
    """How many textures of the classic method fit side by side: processors, and half of the free memory."""
    from .textureforge import _pillow
    Image=_pillow()[0];most=1
    for r in rows:
        try:
            with Image.open(r[1]) as im:most=max(most,im.width*im.height*r[0]["scale"]**2)
        except NotImplementedError:  # a DDS number Pillow does not know: the size is in the header
            with open(r[1],"rb") as f:b=f.read(20)
            if b[:4]==b"DDS " and len(b)==20:h,w=struct.unpack_from("<2I",b,12);most=max(most,w*h*r[0]["scale"]**2)
        except (OSError,ValueError,SyntaxError):pass
    return max(1,min(8,(os.cpu_count() or 2)-1,int((free or 2*GIB)//2//(most*64))))
def run(ctx):
    from . import dds,monitor,tiles,upscale as u,usage
    from .chainner import Given
    p=ctx.params;plan=check_plan(load_object(ctx.inputs[0][0],64*MIB),ctx.root);folder=Path(plan["folder"]);rows=plan["files"];n=len(rows);old=ctx.checkpoint or {};files=ctx.out/"files";got_=plan.get("received");log=ctx.out/ROWS;tmp=ctx.work/"one";keep=ctx.work/"parts";model=limit=None;named=None;fresh=set()
    if not folder.is_dir():raise ValueError("The folder with the textures is not there now")
    files.mkdir(exist_ok=True);have=_lines(log)[:n] if log.is_file() else [];done=next((i for i,r in enumerate(have) if r.get("path")!=rows[i]["path"]),len(have));have=have[:done];log.write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in have),encoding="utf-8",newline="\n");before=_earlier(ctx.root,sets.load(ctx.root,plan["set"]),ctx.job)
    def ready(name):
        nonlocal model,limit,named
        if model and name==named:return
        if model:old.clear()  # the limits belong to one model
        model=None;named=name;model=u.Model(name,p["scale"],device=p["device"],precision=p.get("precision","fp32"));print("model:",json.dumps(model.about),flush=True)
        if model.about["device"]!=("cuda" if p["device"]=="gpu" else "cpu"):raise ValueError("The model would calculate somewhere else than was chosen")
        if plan.get("reference"):model.again()
        limit=tiles.Budget(old["tile"],old["batch"],old["events"]) if old.get("tile") else tiles.budget(model,percent=p["memory_percent"],tile=None)
    def remember(i):ctx.save({"done":i,**(limit.state() if limit else {k:old[k] for k in ("tile","batch","events") if k in old})},i,n)
    def one(i,r):
        """One texture: its row, with a problem instead of a result if it could not be done."""
        start=time.monotonic();src=folder/r["path"];place=tmp/str(i);ai=r["backend"]!="lanczos" and not got_;base={**{k:r[k] for k in ("path","sha",*HOW,"to")},**{k:r.get(k) for k in NET},**({"by":got_["by"]} if got_ else {})}
        try:
            if sets._linked(folder,r["path"]):raise ValueError("Links are not followed")
            if stream_hash(src)["sha256"]!=r["sha"]:raise ValueError("The texture changed since the plan was made. Read the folder again")
            if place.exists():shutil.rmtree(place)
            x=before.get(_key(r))
            if x and got_ and x[1].get("given_sha")!=r["given_sha"]:x=None  # another picture of the same texture, made again
            if x and x[0].is_file() and stream_hash(x[0])=={"size":x[1]["size"],"sha256":x[1]["output_sha"]}:
                place.mkdir(parents=True);shutil.copyfile(x[0],place/"image");out=place/"image";row={**x[1],**base,"reused":True}
            else:
                if keep.exists() and ai and old.get("at")!=i:shutil.rmtree(keep)
                if ai:remember_at(i)
                # What takes the place of a DDS gets the same kind of header, the same word about colors and mipmaps down to the same size.
                like=dds.as_before(src,r["format"],r["scale"]) if r["format"]!="png" and src.suffix.lower()==".dds" else {}
                fresh.add(i);given=Given(got_,r) if got_ else None;got=u.enlarge_file(src,place,**like,kind=r["class"],scale=r["scale"],model=given or (model if ai else None),edges=got_["edges"] if got_ else "mirror",limit=limit if ai else None,tones=r.get("tones") or ("model" if given and not given.ai else "source"),format=r["format"],parts=keep if ai else None,tick=lambda *_:remember_at(i) if ai else None);o=got["output"];out=place/o["file"]
                row={**base,"made_by":got["made_by"]["name"],"width":o["width"],"height":o["height"],"pixels":o["width"]*o["height"],"size":o["size"],"output_sha":o["sha256"],"device":"chaiNNer" if got_ else "gpu" if ai and p["device"]=="gpu" else "cpu",**({"precision":model.about["precision"]} if ai else {"precision":got_["precision"],"given_sha":r["given_sha"]} if got_ else {}),"seconds":round(time.monotonic()-start,3),"measured":got["measured"],**({"native_scale":got["native_scale"]} if got.get("native_scale") else {}),**({"dds":got["dds"]} if "dds" in got else {})}
                if plan.get("reference"):
                    try:x=_reference(u,src,r["class"],r["scale"],**({"model":model,"limit":limit,"tones":r.get("tones") or "source"} if ai else {}))
                    except ValueError:x=None  # the small copy of a map was refused; the result itself was not
                    if x:row["reference"]=x
            for to in r["to"][1:]:q=files/to;q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(out,q)
            q=files/r["to"][0];q.parent.mkdir(parents=True,exist_ok=True);os.replace(out,q)
        except (ValueError,OSError,SyntaxError,NotImplementedError,MemoryError,tiles.OutOfMemory) as e:
            # A full disk or a folder that went away is no fault of this texture.
            if isinstance(e,OSError) and e.errno in (errno.ENOSPC,errno.EDQUOT) or not folder.is_dir():raise OSError("No space left on the disk" if folder.is_dir() else "The folder with the textures went away") from None
            row={**base,"problem":(str(e) or type(e).__name__)[:300]}
        finally:shutil.rmtree(place,ignore_errors=True)
        return row
    def remember_at(i):old["at"]=i;ctx.save({"done":done,"at":i,**limit.state()},done,n)
    def write(v):
        with log.open("a",encoding="utf-8",newline="\n") as f:f.writelines(json.dumps(r,ensure_ascii=False)+"\n" for r in v);f.flush();os.fsync(f.fileno())
    if ctx.checkpoint is None:remember(done)  # without one, the next attempt throws away what this one finishes before its first word
    print(f"start: {done} of {n} are ready",flush=True)
    while done<n:
        held=None
        if rows[done]["backend"]!="lanczos" or got_:
            if not got_:ready(rows[done].get("model") or "x4plus")
            with usage.Held() if plan.get("reference") else nullcontext() as held:v=[one(done,rows[done])]
        else:
            part=[]
            while done+len(part)<n and len(part)<8 and rows[done+len(part)]["backend"]=="lanczos":part.append(rows[done+len(part)])
            part=part[:_crowd([(r,folder/r["path"]) for r in part],(monitor.memory() or 0)-(monitor.ram_used() or 0))]
            begun=time.monotonic()
            with ThreadPoolExecutor(len(part)) as pool,usage.Held() if plan.get("reference") else nullcontext() as held:v=list(pool.map(one,range(done,done+len(part)),part))
            # Side by side, each took longer than alone. Their shares of the real time add up to it.
            real=(time.monotonic()-begun)/max(1e-6,sum(r.get("seconds",0) for r in v))
            for r in v:
                if "seconds" in r:r["seconds"]=round(r["seconds"]*min(1,real),4)
        if held:
            for i,r in enumerate(v,done):
                if i in fresh and "seconds" in r:r.update(ram_peak_bytes=held.most,gpu_peak_bytes=model.peak() if r["backend"]!="lanczos" else None)
        write(v);have+=v;done+=len(v);old.pop("at",None);remember(done)
        for r in v:print(r["path"],"problem: "+r["problem"] if r.get("problem") else f"{r['width']} x {r['height']}, {u.maker(r)['name']}, {r['device']}",flush=True)
        if keep.exists():shutil.rmtree(keep)
    for x in (tmp,keep):
        if x.exists():shutil.rmtree(x)
    bad=[r for r in have if r.get("problem")]
    if len(bad)==n:raise ValueError("No texture could be done. The first: "+bad[0]["problem"])
    if plan.get("reference"):
        from . import texture_advice
        try:
            with sets.closing(sets._db(ctx.root,plan["set"])) as db:forms=dict(db.execute("SELECT path,form FROM files"))
            print("remembered:",texture_advice.learned(have,form_of=forms.get),"comparisons, as numbers without names",flush=True)
        except (ValueError,OSError) as e:print("not remembered:",str(e)[:200],flush=True)  # the comparison itself is done
    (ctx.out/"summary.json").write_text(json.dumps({"schema_version":1,"kind":"texture-set-result","set":plan["set"],"part":plan["part"],"ready":n-len(bad),"failed":len(bad),"model":model.about if model else None,"made_by":makers(have),"memory":limit.state() if limit else None},indent=2)+"\n",encoding="utf-8",newline="\n")
