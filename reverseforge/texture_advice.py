"""Which method for which texture: what was measured on public textures, and on textures of this computer, told with how sure it is.

    advise(kind, scale, ...)        one answer: the method, why, the numbers of the others, and what nobody measured
    learned(rows)                   a finished comparison of methods becomes part of the memory of the engine: numbers and words, no name of a file
    family(name)                    masonry, ground, wood, fabric or metal, when the name of a texture says it

Different wishes lead to different methods, so the wish is asked and never guessed from a number:
    faithful   of the models, the one that changes the values least
    detailed   a surface that looks like one of this size. Grains may lie elsewhere than in any original
    fast       the cheapest model that is clearly nearer to such a surface than an exact method
    remaster   the models that the eyes of a person put first (texture_models.json, preferred), with their license
    creative   the most fine detail, also where it is not the one of the original. Noise is detail too, so only of the models nearer to a real surface than an exact method
An exact method (Lanczos) adds nothing that was not there. For colors it is the control that every number stands beside, and no remaster; it is the answer only
for data, for writing and signs (ui) and for normal maps whose directions count. Where no model for colors is on this computer, the answer is that the original stays.
`confirmed` is measured for this case here. `inferred` was measured on public textures of the same kind. `hypothesis` comes from the nearest case that was measured.
No number here is a taste: the closest two or three belong before the eyes of a person, and compare (texture-set) makes exactly that."""
import json
import statistics
from functools import lru_cache
from pathlib import Path
from . import memory
from .evidence import load_object
from .largefiles import MIB
from .texture_names import words

RESULTS=Path(__file__).with_name("texture_results.json");PREFERRED=load_object(Path(__file__).with_name("texture_models.json"),4*MIB)["preferred"];GOALS=("faithful","detailed","fast","remaster","creative");JOB="texture-compare"
FAMILIES={"masonry":"brick stone rock cobblestone pebble concrete plaster wall tile marble asphalt road paving pavement roof facade cliff travertine onyx","ground":"ground grass sand snow soil mud moon dirt gravel terrain earth leaf moss","wood":"wood wooden oak veneer timber plank bark rosewood",
    "fabric":"denim hessian suede velvet velour fabric cloth leather carpet wool linen","metal":"metal rust steel iron copper bronze gold brass"}
_FAMILY={w:k for k,v in FAMILIES.items() for w in v.split()}
# A method that moves the values this much more than an exact one, or leaves a fault in more than this part of its textures, changes the texture and is not proposed.
MOST_ERROR=1.35;MOST_FAULTS=.34;EVEN=.006;ENOUGH=4;OFTEN=.6  # a mean can hang on two textures: nearer than the exact method in most of them, too
FAULTS=("seam","halo","colors","invented","size","holes","edge","turned")  # of those that the original itself does not show when it is looked at in the same way

def family(name):
    found=[_FAMILY[w] for x in words(name) for w in (x,x.removesuffix("s")) if w in _FAMILY]
    return found[0] if found and len(set(found))==1 else None
@lru_cache(maxsize=1)
def results():return load_object(RESULTS,4*MIB)
def stored(form):
    """How the texture lies in the game, in the words of the benchmark, and whether that very form was measured."""
    f=(form or "").lower().replace("dds","").replace("dxt1","bc1").replace("dxt5","bc3").replace("dxt3","bc2").strip().split("_")[0].split(" ")[0]
    if f in ("bc1","bc5","bc7","pal8","raw"):return f,True
    if f in ("bc2","bc3"):return "bc1",True  # their color blocks are the ones of BC1
    return ("raw",True) if not f or f in ("png","tga","bmp","rgba8","r8g8b8a8","b8g8r8a8") else ("raw",False)
def known(method):
    """What was measured of one model on public textures that it was not trained on, each time beside the exact method. Empty: nobody measured it here."""
    d=results();out=[]
    for r in d["rows"]:
        if r["method"]!=method or r["family"]!="all" or r.get("tones","source")!="source":continue
        base=next((x for x in d["rows"] if x["method"]=="lanczos" and all(x[k]==r[k] for k in ("kind","scale","stored","family"))),{})
        out.append({**{k:r[k] for k in ("kind","scale","stored","textures")},**{k:[r[k],base.get(k)] for k in ("error","unlike","detail","degrees") if r.get(k) is not None},"faults":r.get("faults",{})})
    for m in d.get("maps",[]):
        if m["method"]==method:out.append({**m,"beside_it":[x for x in d["maps"] if x["map"]==m["map"] and x is not m]})
    return out
def _here(kind,scale,form):
    """Comparisons that were finished on this computer, in any project: {method: [numbers]}."""
    out={}
    for r in memory.of_job(JOB,form):
        s=json.loads(r["settings"])
        if s.get("kind")==kind and s.get("scale")==scale:out.setdefault(r["tool"],[]).append({**s,"seconds":r["seconds"],"size":r["size"]})
    return out
def learned(rows,*,form_of):
    """rows: results of a comparison of texture_runs. form_of(path): the format of the texture before. Returns how many were kept."""
    n=0
    for r in rows:
        x=r.get("reference")
        if r.get("problem") or not x or "unlike" not in x or r.get("class","color") not in ("color","cutout"):continue
        memory.ran(tool=r.get("model") or "lanczos",job=JOB,size=r["pixels"],format=stored(form_of(r["path"]))[0],settings={"kind":"color","scale":r["scale"],"tones":r.get("tones"),"family":family(Path(r["path"]).name),"device":r.get("device"),**{k:x[k] for k in ("mean_difference","ssim","unlike","detail")}},state="done",seconds=r.get("seconds"),memory=r.get("gpu_peak_bytes") or r.get("ram_peak_bytes"));n+=1
    return n
def chosen(method,scale):
    """A person saw the methods side by side and took this one. That is the only word about taste that the memory has."""
    memory.ran(tool=method,job="texture-chosen",size=0,settings={"scale":scale},state="done")
def _taken():
    out={}
    for r in memory.of_job("texture-chosen"):out[r["tool"]]=out.get(r["tool"],0)+1
    return sorted(out.items(),key=lambda x:-x[1])
def _faults(r):return sum(v for k,v in r.get("faults",{}).items() if k in FAULTS)
def _public(kind,scale,form,fam):
    """The rows for this case, or the nearest one: another form of storage first, then the other scale. Only textures that no model of the list was trained on."""
    rows=[r for r in results()["rows"] if r["kind"]==kind];far=[]
    def pick(s,f,g):return [r for r in rows if (r["scale"],r["stored"],r["family"])==(s,f,g)]
    for s in (scale,4 if scale==2 else 2):
        for f in dict.fromkeys((form,"bc1","bc7","raw")):
            v=pick(s,f,"all")
            if len(v)<2:continue
            near=[x for x,ok in ((f"stored as {f}, not {form}",f==form),(f"at {s}x, not {scale}x",s==scale)) if not ok];own=[r for r in pick(s,f,fam) if r["textures"]>=ENOUGH] if fam else []
            return (own if len(own)>1 else v),near,bool(len(own)>1)
    return [],["nothing like it was measured"],False

def advise(kind,*,scale=2,form=None,goal="detailed",device="cpu",name=None,here=(),pixels=None,only_here=False):
    """kind: a class of upscale.CLASSES. here: ids of the models that are on this computer. pixels: of the texture, for a time on this processor."""
    from .upscale import CLASSES,FIRST,MODELS,backend_of
    if kind not in CLASSES or scale not in (2,4) or goal not in GOALS or device not in ("cpu","gpu"):raise ValueError("Say what the texture is ("+", ".join(CLASSES)+"), scale 2 or 4, a goal ("+", ".join(GOALS)+") and cpu or gpu")
    way,exact_form=stored(form);fam=family(name) if name else None;kind_="normal" if kind=="normal-xy" else "color" if kind=="cutout" else kind;notes=[]
    exact={"method":"lanczos","model":None,"backend":"lanczos"};stays={"method":None,"model":None,"backend":None,"keep_original":True}
    if kind_ not in ("color","normal"):return {"kind":"texture-advice","class":kind,"scale":scale,"goal":goal,**exact,"state":"confirmed","why":"The values of this texture mean something, and every model of the list was made for pictures. It would invent wrong values","numbers":[],"notes":[]}
    public,near,own_family=_public(kind_,scale,way,fam);mine=_here(kind_,scale,way) if kind_=="color" else {}
    if not exact_form:near.insert(0,f"{form} was not measured")
    seen={r["family"]:r["textures"] for r in results()["rows"] if r["kind"]==kind_ and r["family"]!="all"}
    if public and fam and fam not in seen:near.append(f"no {fam} was among the textures that were measured, only "+" and ".join(f"{f} ({n})" for f,n in sorted(seen.items(),key=lambda x:-x[1])))
    elif public and not fam and seen:notes.append("Measured on "+" and ".join(f"{f} ({n})" for f,n in sorted(seen.items(),key=lambda x:-x[1]))+". The name of this texture does not say its material")
    def fits(m):return m=="lanczos" or m in MODELS and kind in MODELS[m]["for"] and MODELS[m]["scale"]>=scale and (not only_here or m in here) and (goal!="remaster" or m not in FIRST)  # Real-ESRGAN came last before the eyes of the owner: only by its name
    table=[{"method":r["method"],**{k:r.get(k) for k in ("textures","error","ssim","unlike","detail","degrees","closer")},"faults":round(_faults(r),2),"seconds_a_megapixel":results()["methods"][r["method"]]["seconds_for_a_megapixel"].get(f"x{r['scale']}")} for r in public if fits(r["method"]) and r.get("tones","source")=="source"];by="public textures"
    if "lanczos" in mine and sum(len(v)>=ENOUGH for v in mine.values())>1:
        mean=lambda v,k:round(statistics.mean(x[k] for x in v),4);base={x["size"]:x["unlike"] for x in mine["lanczos"]}
        seen={r["method"]:r for r in table};table=[{"method":m,"textures":len(v),"error":mean(v,"mean_difference"),"ssim":mean(v,"ssim"),"unlike":mean(v,"unlike"),"detail":mean(v,"detail"),"degrees":None,"closer":None,"faults":seen.get(m,{}).get("faults",0.0),"seconds_a_megapixel":round(statistics.median(x["seconds"]/x["size"]*1e6 for x in v),2)} for m,v in mine.items() if len(v)>=ENOUGH and fits(m)];by="comparisons on this computer";near=[]
    base=next((r for r in table if r["method"]=="lanczos"),None);state="confirmed" if by!="public textures" else "hypothesis" if near else "inferred"
    if kind_=="color" and (v:=_taken()):notes.append("After comparisons on this computer you took: "+", ".join(f"{MODELS[m]['name'] if m in MODELS else m} ({n}x)" for m,n in v[:3]))
    def out(r,why):
        m=r["method"];net=m!="lanczos"
        if net and m not in here:notes.append(f"{MODELS[m]['name']} is not on this computer: texture-models --download --authorized --only {m}")
        if net and "-NC" in MODELS[m]["license"]:notes.append(f"{MODELS[m]['license']}: not for anything that earns money, and whoever passes results on names the author and the license. Whether that reaches the pictures it makes is for the author to say")
        if net and MODELS[m]["origin"]!="stated":notes.append("Its maker does not say what it was trained on")
        t=r.get("seconds_a_megapixel");made=pixels*scale*scale/1e6 if pixels else None
        return {"kind":"texture-advice","class":kind,"scale":scale,"goal":goal,"method":m,"model":m if net else None,"backend":backend_of(m) if net else "lanczos",**({"license":MODELS[m]["license"]} if net else {}),"state":state,"measured_on":by,**({"family":fam} if own_family or fam and by!="public textures" else {}),"why":why,**({"seconds_on_a_processor":round(t*made,1)} if t and made and by=="public textures" else {}),"far":near,"numbers":sorted(table,key=lambda x:(x["degrees"] if kind_=="normal" else x["unlike"]))[:6]+([base] if base and base not in sorted(table,key=lambda x:(x["degrees"] if kind_=="normal" else x["unlike"]))[:6] else []),"notes":[*notes,*(["How fast it is on your card was not measured here"] if device=="gpu" and net and by=="public textures" else [])]}
    if base is None and kind_=="color" and not (goal=="remaster" and any(fits(m) for m in PREFERRED["models"])):return {"kind":"texture-advice","class":kind,"scale":scale,"goal":goal,**stays,"state":"hypothesis","why":"Nothing like it was measured, and no model is named for it: the original stays","far":near,"numbers":table,"notes":[]}
    if base is None and kind_!="color":return {"kind":"texture-advice","class":kind,"scale":scale,"goal":goal,**exact,"state":"hypothesis","why":"Nothing like it was measured, so the exact method stays","far":near,"numbers":table,"notes":[]}
    if kind_=="normal" and goal in ("faithful","remaster"):
        best=min(table,key=lambda r:r["degrees"])
        if best["degrees"]<base["degrees"]*.97:return out(best,f"Its directions are {best['degrees']} degrees from the real map, those of the exact method {base['degrees']}")
        return out(base,f"No model comes nearer to the real directions: {base['degrees']} degrees, the best model {min((r['degrees'] for r in table if r['method']!='lanczos'),default=None)}")
    nets=[r for r in table if r["method"]!="lanczos"]
    if kind_=="color":
        if goal=="remaster":
            from .texture_profiles import pick
            base=base or {"method":"lanczos","unlike":None,"error":float("inf")};first=[m for m in PREFERRED["models"] if fits(m)];own=pick(PREFERRED["models"],kind,scale,here)
            if only_here and not first and own:first=[own]
            if not first:return {"kind":"texture-advice","class":kind,"scale":scale,"goal":goal,**stays,"state":"confirmed","why":"None of the models that a person put first is on this computer, so the original stays: "+", ".join(MODELS[m]["name"] for m in PREFERRED["models"])+". texture-models shows how to get them","numbers":[],"notes":[]}
            if first:
                m=next((m for m in first if m in here),first[0]);r=next((r for r in table if r["method"]==m),None)
                if r is None:state="hypothesis";notes.append("Nobody measured it for this case here")
                elif r["faults"]>MOST_FAULTS or r["error"]>base["error"]*MOST_ERROR:notes.append("In the measurements it left faults or moved colors more often than others: look at the results")
                if m!=PREFERRED["models"][0]:notes.append(f"First of that list is {MODELS[PREFERRED['models'][0]]['name']}")
                return {**out(r or {"method":m},"A person put it first by eye, and that is the word that counts for how it looks"+(f"; measured: {r['unlike']} from a real surface, the exact method {base['unlike']}" if r and base["unlike"] is not None else "")),"chosen_by":PREFERRED["by"]}
        if not nets:return {"kind":"texture-advice","class":kind,"scale":scale,"goal":goal,**stays,"state":"confirmed","why":"No model for this is on this computer, so the original stays. An exact method is a control and no remaster","numbers":[],"notes":[]}
        whole=[r for r in nets if r["faults"]<=MOST_FAULTS] or nets
        if goal in ("faithful","remaster"):best=min(whole,key=lambda r:r["error"]);return out(best,f"Of the models, it changes the values least: {best['error']} on average, and the exact method {base['error']}, which adds no detail")
        if goal=="creative":best=max([r for r in whole if r["unlike"]<base["unlike"]] or whole,key=lambda r:r["detail"]);notes.append("It makes up more than the others: what it adds was not in the original");return out(best,f"The most fine detail: {round(best['detail']*100)}% of a real surface of this size, the exact method {round(base['detail']*100)}%")
    good=[r for r in table if r["method"]!="lanczos" and r["unlike"]<base["unlike"]-EVEN and (r["degrees"]<=base["degrees"]*MOST_ERROR if kind_=="normal" else r["error"]<=base["error"]*MOST_ERROR) and r["faults"]<=MOST_FAULTS and (r.get("closer") is None or kind_=="normal" or r["closer"]>=OFTEN)]
    if not good and kind_=="color":state="hypothesis";best=min(whole,key=lambda r:r["unlike"]);return out(best,"The least unlike a real surface among the models, but none of them is clearly better than the exact method here: compare some textures first")
    if not good:return out(base,"No model is nearer to a surface of this size without changing its colors or leaving faults")
    top=min(r["unlike"] for r in good);cost=lambda r:r["seconds_a_megapixel"] or 1e9
    if goal=="fast":r=min(good,key=lambda r:(cost(r),r["unlike"]));return out(r,f"The cheapest that is clearly nearer to a real surface than the exact method ({r['unlike']} against {base['unlike']})")
    if kind_=="normal":notes.append("Finer bumps, but its directions are less exact than those of the exact method. How good a likeness looks was held against other judges on colors only")
    even=[r for r in good if r["unlike"]<=top+EVEN];r=min(even,key=lambda r:(r["method"] not in here,cost(r)));also=[x["method"] for x in even if x is not r]
    return out(r,f"Nearest to a real surface of this size: {r['unlike']}, the exact method {base['unlike']}, with {round(r['detail']*100)}% of the fine detail instead of {round(base['detail']*100)}%"+(f". Even with it: {', '.join(also[:4])}" if also else ""))
