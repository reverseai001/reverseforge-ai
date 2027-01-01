"""Every model of reverseforge/texture_models.json on public textures (CC0, scripts/textures.py get FOLDER), through the engine itself, beside the exact methods.

    python scripts/bench-texture-ai.py enlarge FOLDER --net pbrify-v4 --out pbrify-v4.json     one method: lanczos, bicubic, or a model of the list
    python scripts/bench-texture-ai.py maps FOLDER --out maps.json                             normal, roughness and height made from color, against the real maps
    python scripts/bench-texture-ai.py green FOLDER --out green.json                           which way the green of a normal map points, asked of maps that are all OpenGL
    python scripts/bench-texture-ai.py control FOLDER --out control.json                       the originals themselves, looked at for faults as if a method had made them
    python scripts/bench-texture-ai.py table RESULT.json ... --out table.json                  one table from the parts
    python scripts/bench-texture-ai.py package RESULT.json ... --made DAY --out FILE           the numbers that the engine carries for texture-advice

The texture is made smaller, stored as a game stores it (BC1, BC3, BC7, or 256 colors), enlarged, and held against the original in two ways that stay apart: fidelity and
likeness (looks.py). Each result is also stored as BC7 with its mipmaps, because that is what a game shows. All methods get the same steps behind them, and the exact ones too.
--new: only materials published after --after; models were trained on older ones of the same two sites. --judges asks LPIPS and DISTS as well. Nothing is called the best looking one."""
import argparse,json,statistics,sys,time
from collections import Counter,defaultdict
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import dds,defects,looks,tiles,upscale
AFTER="2025-05-19"  # the day of the newest model that was trained on these two sites
def groups(a,need="color"):
    """(name, materials): new ones, and half as many that a model may have seen. With --families only new ones of these materials."""
    return [("new",materials(a.folder,a.many,True,a.after,need,a.families))]+([] if a.families else [("old",materials(a.folder,a.many//2,False,a.after,need))])
def materials(folder,many,new,after=AFTER,need="color",families=None):
    """Evenly from both makers by name, only published before or after that day."""
    from reverseforge.texture_advice import family
    d=json.loads((ROOT/"benchmarks/textures.json").read_text(encoding="utf-8"))["makers"];rows=[folder/k/m["id"] for k,v in sorted(d.items()) for m in v["materials"] if (m["published"]>after)==new and need in m["sha256"] and (not families or family(m["id"]) in families)]
    rows=[p for p in rows if (p/f"{need}.jpg").is_file()];many=min(many,len(rows));return [rows[i*len(rows)//many] for i in range(many)]
def mine(rows,part):i,n=map(int,part.split("/"));return rows[i::n]
def load(p,what,side):
    with Image.open(p/f"{what}.jpg") as im:return np.asarray(im.convert("RGB").resize((side,side),Image.Resampling.BOX))
def straight(a):return upscale._bytes((upscale._vectors(a,False)[0]+1)*127.5)
def stored(a,how,kind="color"):
    if how=="raw":return a
    if how=="pal8":return np.asarray(Image.fromarray(a).quantize(256,dither=Image.Dither.FLOYDSTEINBERG).convert("RGB"))
    out=dds.decode(dds.parse(dds.build([np.dstack([a,np.full(a.shape[:2],255,np.uint8)])],how)))[...,:3].copy()
    return straight(np.dstack([out[...,:2],upscale._bytes((upscale._vectors(out,True)[0][...,2:]+1)*127.5)])) if how=="bc5" else out
def shown(a,kind):
    """What the game gets: BC7 with every level. The first one, and the one of a quarter of the side."""
    d=dds.parse(dds.build(dds.mipmaps(Image.fromarray(a),kind),"bc7"));return [dds.decode(d,i)[...,:3] for i in (0,2)]
class Judges:
    def __init__(self):
        import lpips
        from DISTS_pytorch import DISTS
        self.a=lpips.LPIPS(net="alex",verbose=False).eval();self.b=DISTS().eval()
    def __call__(self,o,r):
        import torch
        t=lambda a:torch.from_numpy(a.copy()).permute(2,0,1)[None].float()/255
        with torch.inference_mode():x,y=t(o),t(r);return {"lpips":round(float(self.a(x*2-1,y*2-1)),4),"dists":round(float(self.b(x,y)),4)}
class Method:
    def __init__(self,name,k,device):
        self.name=name;self.net=upscale.Model(name,k,device=device) if name in upscale.MODELS else None;self.limit=tiles.budget(self.net) if self.net else None
    def __call__(self,a,kind,k,tones="source",edges="wrap"):
        t=time.monotonic()
        if self.name=="bicubic":b=upscale._bytes(upscale._resize(a.astype(np.float32),k,edges,"BICUBIC"))
        else:b=np.asarray(upscale.enlarge(Image.fromarray(a),kind=kind,scale=k,edges=edges,tones=tones,model=self.net,limit=self.limit)[0])
        return b,time.monotonic()-t
def atlas(parts,n):
    """Four textures side by side, as in a sheet of an old game: nothing repeats and each has its own border."""
    a=[p[:n,:n] for p in parts];return np.concatenate([np.concatenate(a[:2],1),np.concatenate(a[2:4],1)])
def enlarge(a):
    upscale._card  # the engine's own model is used: pinned bytes, tiles, colors of the source
    rows=[];start=time.monotonic();judge=Judges() if a.judges else None;spent=Counter();made=Counter();gpu=a.device=="gpu";top=None
    normal=a.net in upscale.MODELS and "normal" in upscale.MODELS[a.net]["for"];kinds=["normal"] if normal else ["color"] if a.net in upscale.MODELS or a.net=="bicubic" else ["color","normal"]
    own=upscale.MODELS[a.net]["scale"] if a.net in upscale.MODELS else 4
    def note(group,material,kind,k,how,tones,o,s,r,sec):
        row={"group":group,"material":material,"kind":kind,"scale":k,"stored":how,"method":a.net,**({"tones":tones} if own and kind=="color" else {}),**looks.both(o,r),"defects":[x["defect"] for x in defects.look(s,r,kind)]}
        if kind=="normal":row|=looks.angles(o,r)
        if judge and kind=="color":row|=judge(o,r)
        big,small=shown(r,kind);far=dds.mipmaps(Image.fromarray(o),kind)[2][...,:3];row["in_bc7"]=looks.likeness(o,big)["unlike"];row["far_error"]=looks.fidelity(far,small)["error"]
        spent[k]+=sec;made[k]+=r.shape[0]*r.shape[1];rows.append(row)
    for k in sorted({2,own} if a.net in upscale.MODELS else {2,4}):
        f=Method(a.net,k,a.device)
        for group,some in ((g,mine(v,a.part)) for g,v in groups(a)):
            for kind in kinds:
                plan=(("raw","bc5","bc7","bc1") if k==4 else ("bc7",)) if kind=="normal" else ("raw","bc1","pal8") if k==4 and group=="new" else ("bc1",)
                for p in some:
                    if not (p/f"{kind}.jpg").is_file():continue
                    o=load(p,kind,a.side);o=straight(o) if kind=="normal" else o;small=load(p,kind,a.side//k);small=straight(small) if kind=="normal" else small
                    for how in plan:
                        s=stored(small,how,kind);r,sec=f(s,kind,k);note(group,p.parent.name+"/"+p.name,kind,k,how,"source",o,s,r,sec)
                        if f.net and kind=="color" and how=="bc1" and group=="new" and k==own:r,sec=f(s,kind,k,"model");note(group,p.parent.name+"/"+p.name,kind,k,how,"model",o,s,r,sec)
        if k==own and "color" in kinds and not a.families:
            some=materials(a.folder,8,True,a.after);n=a.side//4
            for i in (0,4)[int(a.part[0])::int(a.part[2])]:
                small=[load(p,"color",a.side//k) for p in some[i:i+4]];s=stored(atlas(small,n//2),"bc1");o=atlas([load(p,"color",a.side) for p in some[i:i+4]],n//2*k);r,sec=f(s,"color",k,edges="mirror");d=np.abs(o.astype(float)-r).mean(2);c=d.shape[0]//2;near=np.zeros(d.shape,bool);near[c-2*k:c+2*k]=near[:,c-2*k:c+2*k]=True
                rows.append({"group":"atlas","material":f"sheet {i//4+1}","kind":"color","scale":k,"stored":"bc1","method":a.net,"error_at_the_borders":round(float(d[near].mean()),3),"error_inside":round(float(d[~near].mean()),3),"defects":[x["defect"] for x in defects.look(s,r,"color")]})
        if gpu and f.net:top=max(top or 0,f.net.peak() or 0)
    import resource
    return {"schema_version":1,"kind":"texture-ai","method":a.net,**({"untimed":True} if a.untimed else {}),"device":(f.net.about["gpu"] if f.net else None) or "cpu","side":a.side,"after":a.after,"seconds":round(time.monotonic()-start,1),"seconds_for_a_megapixel":{f"x{k}":round(s/made[k]*1e6,2) for k,s in spent.items()},"memory_bytes":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,"gpu_memory_bytes":top,"rows":rows}
def control(a):
    """A real texture has detail that its small copy has not, and the look for faults holds a result against that copy. So the original itself is looked at in the same way:
    what it has too is no fault of a method."""
    rows=[]
    for kind in ("color","normal"):
        for group,some in groups(a,kind):
            for p in some:
                for k in (2,4):
                    o=load(p,kind,a.side);s=load(p,kind,a.side//k)
                    if kind=="normal":o,s=straight(o),straight(s)
                    for how in (("raw","bc5","bc7","bc1") if k==4 else ("bc7",)) if kind=="normal" else ("raw","bc1","pal8") if k==4 and group=="new" else ("bc1",):rows.append({"group":group,"material":p.parent.name+"/"+p.name,"kind":kind,"scale":k,"stored":how,"defects":[x["defect"] for x in defects.look(stored(s,how,kind),o,kind)]})
    return {"schema_version":1,"kind":"texture-ai-control","side":a.side,"after":a.after,"rows":rows}
def slopes(h):return np.diff(h,axis=1)[:-1],np.diff(h,axis=0)[:,:-1]
def same(x,y):
    """How much two fields go up and down together: 1 always, 0 not at all."""
    x,y=x-x.mean(),y-y.mean();return float((x*y).mean()/max(float(x.std()*y.std()),1e-6))
def maps(a):
    """What a model makes from color alone, against the map of the maker. Beside it the plain ways: brightness as height, its slopes as a normal map, and one middle value."""
    rows=[];start=time.monotonic();net={m["does"]:upscale.Model(k,1,device=a.device) for k,m in upscale.MAPS.items()};gray=lambda c:c.astype(np.float32)@np.array([.299,.587,.114],np.float32)
    def run(what,c):
        f=net[what];n=tiles.PAD;out=np.empty(c.shape,np.uint8)
        for first,end,part in tiles.strips(c,f,tiles.budget(f),edges="wrap"):out[first:end]=part
        return out
    for group,new in (("new",True),("old",False)):
        some=mine(materials(a.folder,a.many if new else a.many//2,new,a.after),a.part);rough=[float(load(p,"roughness",64).mean()) for p in materials(a.folder,24,False,"2024-04-01","roughness")];middle=statistics.mean(rough)
        for p in some:
            for how in ("raw","bc1"):
                c=stored(load(p,"color",a.side),how);name=p.parent.name+"/"+p.name;g=gray(c);head={"group":group,"material":name,"stored":how}
                if (p/"normal.jpg").is_file():
                    o=straight(load(p,"normal",a.side));v=upscale._vectors(o,False)[0]
                    dx=(np.roll(g,-1,1)-np.roll(g,1,1))/2;dy=(np.roll(g,-1,0)-np.roll(g,1,0))/2;plain=np.dstack([-dx,dy,np.full(g.shape,255/2.0)]);plain/=np.sqrt((plain**2).sum(2,keepdims=True))
                    made=run("normal",c).copy();made[...,1]=255-made[...,1]  # it writes the green of DirectX, and the maps here have the one of OpenGL
                    for m,r in (("pbrify-normal-v3",made),("slopes of brightness",upscale._bytes((plain+1)*127.5)),("flat",np.full(c.shape,(128,128,255),np.uint8))):
                        w=upscale._vectors(r,False)[0];rows.append({**head,"map":"normal","method":m,"degrees":looks.angles(o,r)["degrees"],"same_x":round(same(w[...,0],v[...,0]),3),"same_y":round(same(w[...,1],v[...,1]),3),"strength":round(float(np.hypot(w[...,0],w[...,1]).mean()/max(1e-3,np.hypot(v[...,0],v[...,1]).mean())),3)})
                if (p/"roughness.jpg").is_file():
                    o=gray(load(p,"roughness",a.side))
                    for m,r in (("pbrify-roughness-v2",gray(run("roughness",c))),("brightness turned round",255-g),("middle value",np.full(g.shape,middle,np.float32))):rows.append({**head,"map":"roughness","method":m,"error":round(float(np.abs(r-o).mean()),2),"level_off":round(float(r.mean()-o.mean()),2),"same":round(same(r,o),3)})
                if (p/"height.jpg").is_file():
                    o=gray(load(p,"height",a.side));off=lambda x:(x-x.mean())/max(float(x.std()),1e-3)
                    for m,r in (("pbrify-height",gray(run("height",c))),("brightness",g)):rows.append({**head,"map":"height","method":m,"same":round(same(r,o),3),"same_slopes":round(statistics.mean(same(x,y) for x,y in zip(slopes(off(r)),slopes(off(o)))),3)})
    return {"schema_version":1,"kind":"texture-maps","side":a.side,"after":a.after,"seconds":round(time.monotonic()-start,1),"table":of_maps(rows),"rows":rows}
def of_maps(rows):
    table=[];keys=dict.fromkeys((r["group"],r["map"],r["stored"],r["method"]) for r in rows)
    for k in keys:
        v=[r for r in rows if (r["group"],r["map"],r["stored"],r["method"])==k];table.append({"group":k[0],"map":k[1],"stored":k[2],"method":k[3],"textures":len(v),**{x:round(statistics.mean(r[x] for r in v),3) for x in v[0] if isinstance(v[0][x],float)}})
    return table
def _lean(p):
    from reverseforge import texture_maps
    with Image.open(p/"normal.jpg") as im:im=im.convert("RGB");whole=np.asarray(im);half=np.asarray(im.resize((512,512),Image.Resampling.BOX));small=np.asarray(im.resize((128,128),Image.Resampling.BOX))
    return {"material":p.parent.name+"/"+p.name,**{k:texture_maps.green(a) for k,a in (("as published",whole),("512",half),("512 in BC5",dds.decode(dds.parse(dds.build([np.dstack([half,np.full(half.shape[:2],255,np.uint8)])],"bc5")))),("128",small))}}
def green(a):
    from multiprocessing import Pool
    with Pool(3) as q:rows=q.map(_lean,sorted(p.parent for p in a.folder.glob("*/*/normal.jpg")))
    return {"schema_version":1,"kind":"texture-green","maps":len(rows),"table":[{"size":k,"said":sum(r[k]["points"] is not None for r in rows),"against_their_maker":[r["material"] for r in rows if r[k]["points"]=="down"]} for k in ("as published","512","512 in BC5","128")],"rows":[{"material":r["material"],**{k:v["lean"] for k,v in r.items() if k!="material"}} for r in rows]}
CASE=("material","kind","scale","stored")
def parts_of(a):
    """(the parts of the methods, {case: what the original itself shows}). Each row gets its faults: what the original does not show. Without a control they are not told."""
    all_=[json.loads(p.read_text(encoding="utf-8")) for p in a.files];real={tuple(r[c] for c in CASE):r["defects"] for p in all_ if p["kind"]=="texture-ai-control" for r in p["rows"]};parts=[p for p in all_ if p["kind"]=="texture-ai"]
    done=set()
    for p in parts:
        p["rows"]=[r for r in p["rows"] if (k:=(p["method"],r.get("tones"),*(r[c] for c in CASE))) not in done and not done.add(k)]  # two runs may share a material
        for r in p["rows"]:
            if (own:=real.get(tuple(r[c] for c in CASE))) is not None:r["faults"]=[d for d in r["defects"] if d not in own]
    return parts,real
def table(a):
    all_=[json.loads(p.read_text(encoding="utf-8")) for p in a.files]
    if all(p["kind"]=="texture-maps" for p in all_):return {**all_[0],"kind":"texture-maps-table","seconds":sum(p["seconds"] for p in all_),"table":of_maps([r for p in all_ for r in p["rows"]]),"rows":[r for p in all_ for r in p["rows"]]}
    parts,real=parts_of(a);rows=[r for p in parts for r in p["rows"]];out=[];NUM=("error","psnr","ssim","unlike","detail","in_bc7","far_error","lpips","dists","degrees","worst_hundredth","error_at_the_borders","error_inside")
    for k in sorted({(r["kind"],r["scale"],r["stored"],r["group"],r.get("tones") or "",r["method"]) for r in rows}):
        v=[r for r in rows if (r["kind"],r["scale"],r["stored"],r["group"],r.get("tones") or "",r["method"])==k];out.append({**dict(zip(("kind","scale","stored","group","tones","method"),k)),"textures":len(v),**{n:round(statistics.mean(r[n] for r in v),4) for n in NUM if n in v[0]},"with_a_defect":sum(bool(r["defects"]) for r in v),"defects":dict(Counter(d for r in v for d in r["defects"])),**({"that_the_original_does_not_show":dict(Counter(d for r in v for d in r["faults"]))} if all("faults" in r for r in v) else {})})
    # Does our own number agree with the ones that were made from what people say? Ranks of the methods, one texture at a time.
    agree={};rank=lambda v:np.argsort(np.argsort(v)).astype(float);cases=defaultdict(list)
    for r in rows:
        if "lpips" in r:cases[r["material"],r["scale"],r["stored"],r.get("tones")].append(r)
    for judge in ("lpips","dists"):
        for own,sign in (("error",1),("ssim",-1),("unlike",1)):
            c=[np.corrcoef(rank([sign*r[own] for r in v]),rank([r[judge] for r in v]))[0,1] for v in cases.values() if len(v)>=6]
            if c:agree[f"{own} and {judge}"]=round(float(np.mean(c)),3)
    return {"schema_version":1,"kind":"texture-ai-table","side":parts[0]["side"],"after":parts[0]["after"],"methods":costs(parts),"agreement_of_ranks":agree,"the_originals_themselves":[{"kind":k,"scale":s,"stored":h,"textures":len(v),"defects":dict(Counter(d for x in v for d in x))} for k,s,h in sorted({c[1:] for c in real}) if (v:=[d for c,d in real.items() if c[1:]==(k,s,h)])],"table":out,
        "scope":"error, psnr, ssim: fidelity. unlike, detail, lpips, dists: kind of surface; lower is closer, detail 1 is as much as the original. in_bc7: unlike after BC7. far_error: error at a quarter of the side. No number here says what a person prefers."}
def costs(parts):
    """Time and memory of each method, over its parts. The computers of the parts are not all the same, so the time is a middle value and no race."""
    out={}
    for m in dict.fromkeys(p["method"] for p in parts):
        v=[p for p in parts if p["method"]==m];most=lambda k:max((p[k] for p in v if p[k]),default=None);out[m]={"device":v[0]["device"],"seconds_for_a_megapixel":{k:round(statistics.median(p["seconds_for_a_megapixel"][k] for p in v if not p.get("untimed")),2) for k in v[0]["seconds_for_a_megapixel"]},"memory_bytes":most("memory_bytes"),"gpu_memory_bytes":most("gpu_memory_bytes")}
    return out
def package(a):
    """What the engine carries for its advice (reverseforge/texture_results.json): only materials that no model of the list was trained on, by family too."""
    from reverseforge.texture_advice import family
    parts,_=parts_of(a);rows=[r for p in parts for r in p["rows"] if r["group"]=="new"];out=[];exact={(r["material"],r["kind"],r["scale"],r["stored"]):r for r in rows if r["method"]=="lanczos"}
    for r in rows:r["family"]=family(r["material"].split("/")[-1])
    # A mean over half of the materials cannot stand beside one over all of them.
    whole={k:{r["material"] for r in rows if (r["kind"],r["scale"],r["stored"])==k} for k in {(r["kind"],r["scale"],r["stored"]) for r in rows}};lacks=sorted({(r["method"],*k) for k,v in whole.items() for r in rows if (r["kind"],r["scale"],r["stored"])==k and {x["material"] for x in rows if (x["kind"],x["scale"],x["stored"],x["method"])==(*k,r["method"])}!=v})
    if lacks:raise SystemExit(f"Not every method has every material: {lacks}")
    for k in sorted({(r["kind"],r["scale"],r["stored"],r.get("tones") or "source",r["method"]) for r in rows}):
        v=[r for r in rows if (r["kind"],r["scale"],r["stored"],r.get("tones") or "source",r["method"])==k];by="degrees" if k[0]=="normal" else "unlike"
        for f in ("all",*sorted({r["family"] for r in v if r["family"]})) if k[3]=="source" else ("all",):
            w=[r for r in v if f in ("all",r["family"])];n=len(w);pairs=[(r[by],x[by]) for r in w if (x:=exact.get((r["material"],*k[:3])))]
            out.append({**dict(zip(("kind","scale","stored","tones","method"),k)),"family":f,"textures":n,**{x:round(statistics.mean(r[x] for r in w),4) for x in ("error","ssim","unlike","detail","in_bc7","far_error","lpips","dists","degrees") if x in w[0]},"closer":round(sum(a<b for a,b in pairs)/len(pairs),2) if pairs and k[4]!="lanczos" else None,"faults":{d:round(c/n,2) for d,c in sorted(Counter(d for r in w for d in r["faults"]).items())}})
    return {"schema_version":1,"kind":"texture-results","made":a.made,"side":parts[0]["side"],"published_after":parts[0]["after"],"materials":len({r["material"] for r in rows}),"methods":costs(parts),"maps":[{k:v for k,v in x.items() if k not in ("group","stored")} for x in of_maps([r for d in (json.loads(p.read_text(encoding="utf-8")) for p in a.files) if d["kind"].startswith("texture-maps") for r in d["rows"]]) if x["group"]=="new" and x["stored"]=="raw"],"rows":out}
def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("do",choices=("enlarge","maps","green","control","table","package"));p.add_argument("files",type=Path,nargs="+");p.add_argument("--net",default="lanczos",choices=("lanczos","bicubic",*upscale.MODELS));p.add_argument("--out",type=Path,required=True);p.add_argument("--many",type=int,default=12);p.add_argument("--side",type=int,default=512)
    p.add_argument("--part",default="0/1",help="Which share of the materials: 0/2 and 1/2 for two computers");p.add_argument("--after",default=AFTER);p.add_argument("--families",nargs="+",help="Only new materials of these families: wood fabric ground masonry metal");p.add_argument("--made",default="",help="package: the day of the run");p.add_argument("--judges",action="store_true");p.add_argument("--untimed",action="store_true",help="This computer is busy or another one than that of the other parts: its time does not count");p.add_argument("--device",choices=("cpu","gpu"),default="cpu");a=p.parse_args();a.folder=a.files[0]
    r={"enlarge":enlarge,"maps":maps,"green":green,"control":control,"table":table,"package":package}[a.do](a);a.out.write_text((json.dumps(r,indent=1) if a.do!="package" else json.dumps({**r,"rows":0},indent=1).replace('"rows": 0','"rows": [\n  '+",\n  ".join(map(json.dumps,r["rows"]))+"\n ]"))+"\n",encoding="utf-8",newline="\n")
    for x in r.get("table",[])[:80]:print(json.dumps(x))
    print({k:v for k,v in r.items() if k not in ("rows","table","methods")});return 0
if __name__=="__main__":sys.exit(main())
