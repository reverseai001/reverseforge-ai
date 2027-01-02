"""Whether this computer can really make textures, asked and answered without a window: Python environments, the card, DDS formats, models and what a worker would take.

    rf doctor --device gpu --infer          everything, with a small picture through each model
    rf tools-align                          what the Python of the worker lacks, and what other environments have

Nothing is believed because it is installed: each DDS format is written, read again and compared, the card calculates beside the
processor, and with --infer every model enlarges a small picture. Nothing is downloaded and nothing is changed here. align() is
the only exception: it adds small packages with fixed versions to the environment of the worker, after an approval, and takes them
out again if they do not work. It never touches a package that is there, PyTorch or a model.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from . import needs,policy
from .evidence import digest_object

LIGHT=("pillow","numpy","etcpak","capstone")  # no package of their own behind them, and small
MARK="RF_DOCTOR"
# format: (kind of picture, most mean difference after writing and reading, 0 to 255)
FORMATS={"rgba8":("color",0),"bc1":("color",6),"bc3":("color",6),"bc4":("data",3),"bc5":("normal",3),"bc7":("color",3)}
FOUR=needs.NETS

# ---- asked inside the Python of the worker

def _picture(size=64):
    """Bricks of one color with sharp joints and a little grain. Not a soft picture: a model takes that for a blurred one and draws new edges, which is its work and no fault."""
    import numpy as np
    y,x=np.mgrid[:size,:size];row=y//16;tone=np.random.default_rng(5).uniform(.8,1.15,(size//16+1,size//16+2))[row,(x+row%2*12)//24];tone=np.where((y%16<2)|((x+row%2*12)%24<2),.55,tone);a=np.array([150,128,104])*tone[...,None];return np.clip(a+np.random.default_rng(3).normal(0,3,a.shape),0,255).astype(np.uint8)
def _formats():
    """Each DDS format written, read again here and by Pillow, and compared with what went in."""
    import numpy as np
    from PIL import Image
    from . import dds
    a=_picture();v=(a/127.5-1)*.4;v[...,2]=1;v/=np.linalg.norm(v,axis=2,keepdims=True);kinds={"color":a,"data":np.dstack([a[...,0]]*3),"normal":np.round(v*127.5+127.5).astype(np.uint8)};out=[]
    with tempfile.TemporaryDirectory() as t:
        for f,(kind,most) in FORMATS.items():
            for encoder in ("etcpak","texconv") if f=="bc7" else ("etcpak",):
                if encoder=="texconv" and not dds.texconv_here():continue
                row={"format":f,**({"encoder":encoder} if f=="bc7" else {})};p=Path(t)/f"{f}-{encoder}.dds"
                try:
                    dds.write(Image.fromarray(kinds[kind]),p,kind=kind,format=f,encoder=encoder);d=dds.read(p);two=2 if f=="bc5" else 1 if f=="bc4" else 3;was=kinds[kind][...,:two].astype(int);off=float(abs(dds.decode(d,0)[...,:two].astype(int)-was).mean())
                    with Image.open(p) as im:other=im.size
                    ok=off<=most and len(d["levels"])==7 and other==(64,64);row.update(ok=ok,mean_difference=round(off,3),levels=len(d["levels"]),**({} if ok else {"why":"What was read is not what was written"}))
                except ImportError as e:row.update(ok=False,why="missing Python package "+str(e.name))
                except (ValueError,OSError,KeyError,NotImplementedError,RuntimeError) as e:row.update(ok=False,why=(str(e) or type(e).__name__)[:300])
                out.append(row)
    return out
def _models(names,device,scales=(2,4)):
    """A small picture through each model at each size. made smaller again it must still be the picture; on a card also what the processor says."""
    import numpy as np
    from . import tiles,upscale as u
    a=_picture();n_=len(a);out=[];here=u.found()
    for n in names:
        row={"model":n,"name":u.MODELS[n]["name"]}
        if n not in here:out.append({**row,"ok":None,"why":"not on this computer"});continue
        try:
            row["sizes"]={}
            for k in scales:
                if k>u.MODELS[n]["scale"]:continue
                start=time.monotonic();m=u.Model(n,k,device=device);loaded=time.monotonic();big=m.infer(a[None])[0];end=time.monotonic();small=big.reshape(n_,k,n_,k,3).astype(float).mean((1,3));off=float(abs(small-a).mean())
                r={"size":list(big.shape[:2]),"difference_made_smaller":round(off,2),"load_seconds":round(loaded-start,2),"seconds":round(end-loaded,3),"device":m.about["device"],"card":m.about["gpu"],"gpu_peak_bytes":m.peak()};ok=big.shape==(n_*k,n_*k,3) and off<12
                if device=="gpu":d=float(abs(u.Model(n,k,device="cpu").infer(a[None])[0].astype(int)-big.astype(int)).mean());r["difference_to_processor"]=round(d,3);ok=ok and d<1
                row["sizes"][f"{k}x"]={**r,"ok":ok}
            row["weights_sha256"]=u.known()[n]["sha256"];row["ok"]=all(x["ok"] for x in row["sizes"].values())
        except tiles.OutOfMemory:row.update(ok=False,why="not enough memory on the card")
        except (ValueError,OSError,RuntimeError) as e:row.update(ok=False,why=(str(e) or type(e).__name__)[:300])
        out.append(row)
    return out
def inside(ask):
    """The answers of this Python. Each part by itself, so that one that breaks does not hide the others."""
    out={}
    for name,run in (("formats",_formats),("models",lambda:_models(ask["models"],ask["device"]) if ask["models"] else [])):
        try:out[name]=run()
        except ImportError as e:out[name]=None;out.setdefault("missing",[]).append(str(e.name))
    return out

# ---- environments

def _short(p):
    """A path without the name of the person. PowerShell and sh both know $HOME."""
    s=str(p);h=str(Path.home());return "$HOME"+s[len(h):] if s==h or s.startswith(h+os.sep) else s
def _worker():
    """The folder of the environment that a worker runs in, or None if it is only the Python of the engine."""
    return Path(needs.chosen() or needs.home()/"venv") if needs._python(needs.chosen() or needs.home()/"venv").is_file() else None
def _pins():return {p["package"]:x.split("==") for p in needs.PARTS.values() if "pin" in p for x in p["pin"].split()[:1]}
def _heavy(folder):
    """Bytes that PyTorch takes in an environment of its own: the part that nobody wants twice."""
    site=needs._site(folder);n=0
    for d in ("torch","nvidia"):
        for base,_,names in os.walk(site/d):
            for x in names:
                try:n+=os.stat(os.path.join(base,x),follow_symlinks=False).st_size
                except OSError:pass
    return n
def compare(also=()):
    """Every environment beside the one of the worker: what one has and the other lacks. Only installed records are read; no Python is started."""
    now=_worker();rows={r["folder"]:r for r in needs.environments()}
    for p in also:
        p=Path(p).expanduser().resolve();e=needs._environment(p) or needs._environment(p.parent)
        if not e:raise ValueError("This folder has no Python environment: "+_short(p))
        rows.setdefault(e["folder"],{**e,"in_use":False})
    mine=next((r["packages"] for r in rows.values() if now and Path(r["folder"])==now),{});pins=_pins();out=[]
    for r in rows.values():
        p=r["packages"];used=bool(now) and Path(r["folder"])==now
        out.append({"folder":_short(r["folder"]),"worker":used,"python":r["python"],"too_old":r["too_old"],"packages":p,"missing":[k for k in pins if k not in p],"other_version":{k:{"here":p[k],"tested":pins[k][1]} for k in pins if k in p and p[k].split("+")[0]!=pins[k][1]},"torch_bytes":_heavy(r["folder"]),
                    **({} if used else {"has_what_the_worker_lacks":sorted(set(p)-set(mine)),"lacks_what_the_worker_has":sorted(set(mine)-set(p))})})
    out.sort(key=lambda r:(not r["worker"],r["folder"]));twice=[r["folder"] for r in out if r["torch_bytes"]]
    return {"environments":out,"worker":_short(now) if now else None,"torch_twice":twice if len(twice)>1 else [],"models":_short(_models_home()),"scope":"Another version than the tested one is no error by itself: doctor tries it."}
def _models_home():
    from .upscale import models_home
    return models_home()
def _pip(python,args):
    p=subprocess.run([python,"-m","pip",*args],env={**os.environ,"PIP_DISABLE_PIP_VERSION_CHECK":"1","PIP_NO_INPUT":"1"},stdin=subprocess.DEVNULL,capture_output=True,timeout=900)
    if p.returncode:raise ValueError("pip: "+(p.stderr or p.stdout).decode(errors="replace").strip()[-400:])
def align(*,also=(),approve=None,authorized=False):
    """What the environment of the worker lacks of the small packages, and with the code of that list, adding exactly these. Nothing that is there gets another version."""
    c=compare(also);now=_worker()
    if now is None:raise ValueError("There is no environment for the worker yet. Use one that you have with tools-use FOLDER --authorized, or make one with scripts/setup-worker.py")
    if needs._config(now) is None:raise ValueError("The worker uses an installation of Python, not an environment. Packages are not added to it by this program")
    here=needs.versions(now);want=[k for k in LIGHT if needs.PARTS[k]["package"] not in here];pins=[needs.PARTS[k]["pin"] for k in want];code=policy.ticket("align",str(now),pins,digest_object(here)) if want else None
    heavy=[k for k in ("torch","spandrel") if needs.PARTS[k]["package"] not in here];full=[r["folder"] for r in c["environments"] if not r["worker"] and not r["too_old"] and not r["missing"]]
    d={**c,"add":pins,"download_bytes":sum(needs.PARTS[k]["download"] for k in want),"stays_missing":heavy,"has_everything":full,"code":code}
    if approve is None:return {"status":"aligned" if not want and not heavy else "missing",**d}
    if not authorized:raise ValueError("Explicit authorization required")
    if not want:return {"status":"aligned" if not heavy else "missing",**d}
    if approve!=code:raise ValueError("The list changed or was not approved. Look at it again without --approve")
    python=str(needs._python(now))
    try:
        _pip(python,["install","--no-deps","--only-binary=:all:","-q",*pins]);after=needs.versions(now)
        if other:=sorted(k for k,v in here.items() if after.get(k)!=v):raise ValueError("Other packages changed: "+", ".join(other))
        said=ask(python,[]);bad=[r for r in said.get("formats") or [] if not r["ok"] and r.get("encoder")!="texconv"] if "etcpak" in want else []
        if said.get("missing") or bad:raise ValueError("The new packages do not work here: "+(", ".join(said["missing"]) if said.get("missing") else bad[0]["format"]+": "+bad[0]["why"]))
    except (ValueError,OSError,subprocess.TimeoutExpired) as e:
        new=[needs.PARTS[k]["package"] for k in want if needs.PARTS[k]["package"] in needs.versions(now)]
        if new:_pip(python,["uninstall","-y","-q",*new])
        raise ValueError(f"Nothing stays added. {e}") from None
    return {"status":"aligned" if not heavy else "missing","added":{k:after[k] for k in after if k not in here},"worker":c["worker"],"stays_missing":heavy,"tried":said}

# ---- the whole question

def ask(python,models,device="cpu",timeout=1800):
    raw=needs._run(python,["-m","reverseforge.doctor",json.dumps({"models":list(models),"device":device})],timeout)
    try:return json.loads(raw.decode("utf-8","replace").rsplit(MARK,1)[1])
    except (ValueError,IndexError):raise ValueError("The Python of the worker gave no usable answer") from None
def _able(caps):
    """What a worker would take from the queue now, asked with the same rule as the queue."""
    from . import jobs
    from .worker import TYPES
    from .upscale import MODELS
    n=TYPES["texture-set"].needs;base={"backend":"lanczos","scale":2,"bc7":0,"device":"cpu","memory_percent":80};rows=[("calculation",{}),("calculation, BC7",{"bc7":1}),*((f"{MODELS[m]['name']} on the {'card' if d=='gpu' else 'processor'}",{"backend":"model","models":[m],"device":d}) for d in ("gpu","cpu") for m in FOUR)]
    return [{"work":name,"ok":not why,**({"why":why} if why else {})} for name,more in rows for why in [jobs.why_not({"mode":"local","engine":caps["engine"],"needs":n({**base,**more},[])},caps,"local")]]
def _eyes():
    """Optional models that recognise textures (texture_vision). None of them is no problem: names, tables and pixels answer without."""
    try:from . import texture_eyes
    except ImportError:return {"ready":[],"why":"numpy and Pillow are not in this Python"}
    return {"ready":[x["id"] for x in texture_eyes.listed() if x["ready"]],"lacking":{x["id"]:x["packages_missing"] or ["the model: texture-vision get "+x["id"]] for x in texture_eyes.listed() if not x["ready"]}}
def diagnose(*,device=None,infer=(),also=()):
    """One structured answer. ready: whether the four models and every DDS format work in the Python of the worker on the device that was asked for."""
    if device not in (None,"gpu","cpu"):raise ValueError("Choose gpu or cpu")
    from .upscale import MODELS
    if bad:=[m for m in infer if m not in MODELS]:raise ValueError("Unknown model: "+", ".join(bad))
    python=needs.worker_python();caps=needs.facts(True,python);device=device or ("gpu" if caps["gpus"] else "cpu");envs=compare(also);g=caps["gpu_check"] or {};problems=[];repair=[]
    def bad(what,why,fix=None):
        problems.append({"what":what,"why":why})
        if fix and fix not in repair:repair.append(fix)
    if not caps["worker"]["ok"]:bad("worker",needs.why_not(caps["worker"]))
    said=ask(python,infer if caps["worker"]["ok"] else (),device) if caps["worker"]["ok"] else {"formats":None,"models":[]};lost=[k for k in LIGHT if k not in caps["packages"]]
    if lost:bad("packages","missing in the Python of the worker: "+", ".join(lost),"tools-align")
    for k in ("torch","spandrel"):
        if k not in caps["packages"]:bad("packages",f"missing in the Python of the worker: {k}","tools-needs texture-ai")
    if device=="gpu" and not g.get("usable"):bad("card",g.get("reason") or "no answer","tools-needs texture-ai --device gpu")
    for r in said["formats"] or []:
        if not r["ok"]:bad("DDS "+r["format"]+(f" with {r['encoder']}" if "encoder" in r else ""),r["why"])
    models=[{"model":m,"name":MODELS[m]["name"],"here":m in caps["tools"],"native_scale":MODELS[m]["scale"],"license":MODELS[m]["license"]} for m in FOUR]
    for m in models:
        if not m["here"]:bad("model",m["name"]+" is not on this computer, and is not fetched by this command","texture-models --folder FOLDER --authorized")
    for r in said["models"]:
        if r["ok"] is False:bad("model",r["name"]+": "+(r.get("why") or "its picture is not what it should be"))
    return {"schema_version":1,"kind":"doctor","at":int(time.time()),"engine":caps["engine"],"ready":not problems,"device":device,"python":{"engine":sys.version.split()[0],"worker":caps["python"],"same":Path(python)==Path(needs.engine_python())},"system":{k:caps[k] for k in ("os","arch","cpus","ram_bytes","disk_free_bytes")},"cards":caps["gpus"],"card_check":g,
            "environments":envs,"formats":said["formats"],"models":models,"tried_models":said["models"],"models_that_look":_eyes(),"worker":{"starts":{**caps["worker"],"executable":_short(python)},"takes":_able(caps)},"problems":problems,"repair":repair,
            "scope":"Small pictures made here. It says what works on this computer, and nothing about how a texture looks or about a game."}
def main(args):
    if args.command=="tools-align":return align(also=args.also or (),approve=args.approve,authorized=args.authorized)
    return diagnose(device=args.device,infer=FOUR if args.infer==[] else args.infer or (),also=args.also or ())
if __name__=="__main__":print(MARK+json.dumps(inside(json.loads(sys.argv[1]))))
