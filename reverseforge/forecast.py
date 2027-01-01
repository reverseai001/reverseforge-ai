"""What a texture task will use, told before it runs.

First from what the same method really used on this computer. Without that, from a rule that was measured elsewhere
(docs/BENCHMARK.md, section 12), and the answer says which of both it is. Nothing here decides or refuses anything:
the needs of a job stay the least that a worker must have."""
from . import filecare,jobs,monitor,usage
from .artifacts import _inside

# Bytes of memory for each pixel of the largest result, rounded up from 13 measurements with results of 4096 and 8192 pixels.
PER_PIXEL={("lanczos","png"):50,("lanczos","dds"):72,("realesrgan","png"):62,("realesrgan","dds"):100}
# What the method needs before the size of the picture counts. gpu: one task of the owner on Windows, which counts what CUDA reserves.
# Another model of the list is told with the numbers of Real-ESRGAN until this computer has measured it.
BASE={("lanczos","cpu"):80_000_000,("realesrgan","cpu"):1_100_000_000,("realesrgan","gpu"):8_600_000_000}
MOST=60  # finished tasks that are looked at

def _like(b):return "realesrgan" if b=="model" else b
def _rate(p):return PER_PIXEL[_like(p["backend"]),"png" if p["format"]=="png" else "dds"]
def samples(root):
    """What finished texture tasks of a project used: only those that ran on this computer and still have their numbers."""
    out=[]
    if not (root/"private/queue.db").is_file():return out
    q=jobs.Queue(root)
    for r in [x for x in q.list("done") if x["type"]=="texture-upscale"][:MOST]:
        u=usage.of(root,r["job_id"])
        if not u or not u.get("memory_peak_bytes"):continue
        spec=q.show(r["job_id"])["spec"];p=spec["params"];pixels=[];device=model=None
        for x in spec["inputs"]:
            f=_inside(root,f"runs/jobs/{r['job_id']}/out/{x['id']}/receipt.json")[1]
            try:made=filecare._receipt(str(f),f.stat().st_mtime_ns)
            except OSError:continue  # the person removed this result
            if made.get("from"):pixels.append(made["from"][0]*made["from"][1]*p["scale"]**2);device=made["device"];model=made["model"]
        if len(pixels)==len(spec["inputs"]) and device:out.append({"backend":p["backend"],"model":model,"device":device,"format":p["format"],"rate":_rate(p),"largest":max(pixels),"pixels":sum(pixels),"ram":u["memory_peak_bytes"],"vram":u.get("gpu_memory_peak_bytes"),"seconds":u.get("seconds")})
    return out

def look(roots,places,params,device,gpus=None,ram=None):
    """places: the pictures. device: where it would calculate. gpus and ram: what this computer has now."""
    from .upscale import MODELS
    p=params;sizes=[(f["width"]*f["height"]*p["scale"]**2,[f["width"]*p["scale"],f["height"]*p["scale"]]) for f in map(filecare.picture_facts,places) if f and f.get("width") and f.get("height")]
    largest=max(sizes,default=None);model=MODELS[p["model"]]["name"] if p["backend"]!="lanczos" else None
    same=[s for r in roots for s in samples(r) if (s["backend"],s["model"],s["device"])==(p["backend"],model,device)]
    out={"device":device,"largest":largest and largest[1],"unknown":len(places)-len(sizes),"measured":len(same),"ram_bytes":None,"ram_free_bytes":None,"vram":None,"seconds":None,"output_bytes":None,"tight":[]}
    if largest:
        from .texture_runs import _out
        if not out["unknown"]:out["output_bytes"]=sum(_out(x,p["format"]) for x,_ in sizes)  # at most, for all pictures together
        # The part of the picture is taken off each measurement, so a small texture tells something about a large one too.
        base=max((max(0,s["ram"]-s["rate"]*s["largest"]) for s in same),default=BASE[_like(p["backend"]),device]);out["ram_bytes"]=int(base+_rate(p)*largest[0])
        total=sum(x for x,_ in sizes);near=[s["seconds"]/s["pixels"]*total for s in same if s["seconds"] and s["format"]==p["format"] and total/4<=s["pixels"]<=total*4]
        if near and not out["unknown"]:out["seconds"]=[round(min(near)*(.5 if len(near)==1 else .8),1),round(max(near)*(2 if len(near)==1 else 1.25),1)]
    ram=ram or (monitor.memory(),monitor.ram_used())
    if ram[0] and ram[1] is not None:
        out["ram_free_bytes"]=ram[0]-ram[1]
        if out["ram_bytes"] and out["ram_bytes"]>out["ram_free_bytes"]:out["tight"].append("ram")
    if device=="gpu":
        g=next(iter(monitor.gpus() if gpus is None else gpus),None);free=g["vram_bytes"]-g["vram_used_bytes"] if g and g.get("vram_used_bytes") is not None and g.get("vram_bytes") else None
        # The method measures a small piece first and then takes what fits into the allowed share, so more free memory means more used.
        out["vram"]={"free_bytes":free,"percent":p["memory_percent"],"most_bytes":None if free is None else free*p["memory_percent"]//100,"last_bytes":max((s["vram"] for s in same if s["vram"]),default=None)}
        if out["vram"]["most_bytes"] is not None and out["vram"]["most_bytes"]<2*1024**3:out["tight"].append("vram")
    return out
