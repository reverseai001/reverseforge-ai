"""Measures the enlargement of textures on public ones (CC0, scripts/textures.py get FOLDER).

    python scripts/bench-upscale.py defects FOLDER --out defects.json      defects put in on purpose, and clean enlargements: what does defects.py say?
    python scripts/bench-upscale.py methods FOLDER --out methods.json      each method on each kind: made smaller, enlarged again, held against the original

methods needs PyTorch and spandrel (docs/TEXTURE_UPSCALE.md). --device gpu for a graphics card, --side and --many for a longer run. Nothing is called the best looking one: no number here sees that."""
import argparse,json,statistics,sys,time
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image,ImageFilter
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import defects,upscale
KIND={"color":"color","normal":"normal","roughness":"data","height":"data","ao":"data"}
def sets(folder,many):
    out=[]
    for maker in ("ambientcg","polyhaven"):
        rows=sorted(p.parent for p in Path(folder,maker).rglob("color.*"));out+=[(maker,rows[i*len(rows)//many]) for i in range(min(many,len(rows)))]
    return out
def load(folder,what,side):
    p=next(iter(sorted(folder.glob(what+".*"))),None)
    if p is None:return None
    with Image.open(p) as im:return im.convert("RGB").resize((side,side),Image.Resampling.BOX)
def spoil(b,name,k):
    """The result with one defect. b: the clean enlargement as numbers."""
    a=b.astype(np.float32).copy();h,w=a.shape[:2];r=np.random.default_rng(5)
    if name=="colors":a[...,0]+=9
    elif name=="blur":a=np.asarray(Image.fromarray(b).filter(ImageFilter.GaussianBlur(1.6*k)),np.float32)
    elif name=="invented":a[h//4:h//2,w//4:w//2]+=r.choice((-12,12),(h//4,w//4,1))
    elif name=="halo":a=np.asarray(Image.fromarray(b).filter(ImageFilter.UnsharpMask(2*k,250,0)),np.float32)
    elif name=="seam":a[h//2+3:,:]+=5
    elif name=="edge":
        c=max(4,h//24);a=np.asarray(Image.fromarray(b).crop((c,c,w-c//2,h-c//2)).resize((w,h),Image.Resampling.BICUBIC),np.float32)
    elif name=="blank":a[h//2:h//2+16*k,w//4:w//4+16*k]=0
    elif name=="normals":a[...,1]=255-a[...,1]
    elif name=="holes":a[...,3]=np.where(a[...,3]>200,a[...,3],0)
    elif name=="alpha":a[...,3]+=12
    return np.clip(np.rint(a),0,255).astype(np.uint8)
PUT={"color":("colors","blur","invented","halo","seam","edge","blank"),"normal":("blur","seam","edge","blank","normals"),"data":("colors","blur","halo","seam","edge","blank"),"cutout":("holes","blur","halo"),"glass":("alpha",)}
def one(job):
    maker,folder,k,side=job;out=[]
    for what,kind in (*KIND.items(),("color","cutout"),("color","glass")):
        im=load(folder,what,side//k)
        if im is None:continue
        s=np.asarray(im).copy()
        if kind in ("cutout","glass"):
            h=load(folder,"height",side//k)
            if h is None:continue
            h=np.asarray(h)[...,0].astype(np.float32);h=(h-np.median(h))*(12 if kind=="cutout" else 1)+134;  # no pixel stands exactly on the limit
            s=np.dstack([s,np.clip(h,0,255).astype(np.uint8)])
        plain=s.copy()
        if kind=="color":n=len(s);plain[n//4:n//2,n//4:n//2]=plain[n//4:n//2,n//4:n//2].mean((0,1))
        named=kind if kind!="glass" else "color"
        for source,which in ((s,(None,*PUT[kind])),(plain,(None,"invented") if kind=="color" else ())):
            big=np.asarray(upscale.enlarge(Image.fromarray(source),kind=named,scale=k,edges="wrap")[0])
            for d in which:
                if d=="invented" and source is s:continue
                out.append((maker,kind,what,k,d,[(x["defect"],x["measured"]) for x in defects.look(source,big if d is None else spoil(big,d,k),named)]))
    return out
def known(a):
    start=time.monotonic();jobs=[(m,f,k,a.side) for m,f in sets(a.folder,a.many) for k in (2,4) if a.maker in (None,m)]
    with ProcessPoolExecutor(3) as pool:rows=[r for x in pool.map(one,jobs) for r in x]
    out={"schema_version":1,"kind":"defects","side":a.side,"materials_of_each_maker":a.many,"limits":defects.LIMIT,"makers":{},"seconds":round(time.monotonic()-start,1)}
    for maker in ("ambientcg","polyhaven"):
        mine=[r for r in rows if r[0]==maker];clean=[r for r in mine if r[4] is None];put=defaultdict(list)
        for r in mine:
            if r[4]:put[f"{r[1]}: {r[4]}"].append(r)
        out["makers"][maker]={"clean":len(clean),"clean_with_a_defect_named":sum(bool(r[5]) for r in clean),"named_in_clean_ones":dict(Counter(f"{r[1]}: {d}" for r in clean for d,_ in r[5]).most_common()),
            "put_in":{n:{"textures":len(v),"found":round(sum(any(d==n.split(": ")[1] or d=="turned" and n.endswith("normals") for d,_ in r[5]) for r in v)/len(v),3),"found_any":round(sum(bool(r[5]) for r in v)/len(v),3)} for n,v in sorted(put.items())}}
    return out
# Weights that ReverseForge does not offer. They are only measured here. SwinIR: Apache-2.0. Real-ESRGAN: BSD-3-Clause.
_S="https://github.com/JingyunLiang/SwinIR/releases/download/v0.0/";_R="https://github.com/xinntao/Real-ESRGAN/releases/download/"
NETS={"x2plus":(2,_R+"v0.2.1/RealESRGAN_x2plus.pth","49fafd45f8fd7aa8d31ab2a22d14d91b536c34494a5cfe31eb5d89c2fa266abb"),"x4plus":(4,_R+"v0.1.0/RealESRGAN_x4plus.pth","4fa0d38905f75ac06eb49a7951b426670021be3018265fd191d2125df9d682f1"),
"realesrnet-x4plus":(4,_R+"v0.1.1/RealESRNet_x4plus.pth","a820b9bde89a874d7599d545567308ce6c128fc8754a53208eda016d40aa81df"),"general-x4v3":(4,_R+"v0.2.5.0/realesr-general-x4v3.pth","8dc7edb9ac80ccdc30c3a5dca6616509367f05fbc184ad95b731f05bece96292"),
"swinir-s-x2":(2,_S+"002_lightweightSR_DIV2K_s64w8_SwinIR-S_x2.pth","193b229909ca89cd8b55de9c9e7fce146ae759d59dfcd78d8feb9dd1d6fa0fd7"),"swinir-s-x4":(4,_S+"002_lightweightSR_DIV2K_s64w8_SwinIR-S_x4.pth","09fad24e32ae62722e1a055efde9921328f4137981bab0a42a4a3a806306c58e"),
"swinir-m-x2":(2,_S+"001_classicalSR_DF2K_s64w8_SwinIR-M_x2.pth","2032ebf8f401dd3ce2fae5f3852117cb72101ec6ed8358faa64c2a3fa09ed4ac"),"swinir-m-x4":(4,_S+"001_classicalSR_DF2K_s64w8_SwinIR-M_x4.pth","4e78e33f22c1aa8a773db0cf4a7381bae97c2362c717f155439ebc690cbd9215")}
class Net:
    def __init__(self,name,home,device):
        import hashlib,urllib.request,torch
        from spandrel import ModelLoader
        self.scale,url,sha=NETS[name];p=home/url.rsplit("/",1)[-1]
        if not p.is_file():
            with urllib.request.urlopen(url,timeout=120) as r:b=r.read(200<<20)
            if hashlib.sha256(b).hexdigest()!=sha:raise ValueError(name+": not the bytes that the list names")
            p.write_bytes(b)
        elif hashlib.sha256(p.read_bytes()).hexdigest()!=sha:raise ValueError(name+": not the bytes that the list names")
        s=torch.load(p,map_location="cpu",weights_only=True);s=s.get("params_ema",s.get("params",s)) if isinstance(s,dict) else s
        self.torch=torch;self.device=device;self.net=ModelLoader().load_from_state_dict(s).to(device).eval()
    def __call__(self,a,k):
        """a: bytes H,W,3 of a texture that repeats. The border comes from the other side."""
        torch=self.torch;b=16;x=torch.from_numpy(np.pad(a,((b,b),(b,b),(0,0)),"wrap").copy()).permute(2,0,1)[None].float().to(self.device)/255
        with torch.inference_mode():
            y=self.net(x).clamp(0,1);y=torch.nn.functional.avg_pool2d(y,self.scale//k) if self.scale>k else y
        y=y[0].permute(1,2,0).cpu().numpy()[b*k:-b*k,b*k:-b*k];return np.clip(np.rint(y*255),0,255).astype(np.uint8)
def stored(a):
    """The texture as a game has it: written as BC1 and read back."""
    from reverseforge import dds
    return dds.decode(dds.parse(dds.build([a],"bc1")))[...,:3].copy()
def _turn(a):v=a.astype(np.float32)/127.5-1;return v/np.maximum(np.sqrt((v**2).sum(2,keepdims=True)),1e-3)
def methods(a):
    import torch
    torch.manual_seed(1);gpu=a.device=="gpu"
    if gpu and not torch.cuda.is_available():raise SystemExit("PyTorch finds no usable graphics card")
    home=a.weights or Path.home()/".cache"/"reverseforge-bench";home.mkdir(parents=True,exist_ok=True);rows=[];jobs=[(m,f) for m,f in sets(a.folder,a.many) if a.maker in (None,m)];start=time.monotonic();spent=Counter();done=Counter()
    for name in (None,*a.nets):
        net=Net(name,home,"cuda" if gpu else "cpu") if name else None
        for maker,folder in jobs:
            for what in a.what:
                kind=KIND[what];whole=load(folder,what,a.side)
                if whole is None:continue
                o=np.asarray(whole)
                for k in (2,4):
                    # Real-ESRGAN of 4 times also makes 2 times, as in upscale.py. The others only do their own scale.
                    if net and not (net.scale==k or name=="x4plus" and k==2):continue
                    s=np.asarray(load(folder,what,a.side//k));s=stored(s) if a.stored else s;t=time.monotonic()
                    if net is None:r=np.asarray(upscale.enlarge(Image.fromarray(s),kind=kind,scale=k,edges="wrap")[0])
                    else:
                        r=net(s,k)
                        if kind=="color":r=upscale._tones(r,s,k,"wrap")
                        elif kind=="data":r=np.repeat(np.clip(np.rint(r.astype(np.float32).mean(2,keepdims=True)),0,255).astype(np.uint8),3,2) if (s[...,0]==s[...,1]).all() else r
                        else:r=np.clip(np.rint((_turn(r)+1)*127.5),0,255).astype(np.uint8)
                    if gpu:torch.cuda.synchronize()
                    spent[name,k]+=time.monotonic()-t;done[name,k]+=r.shape[0]*r.shape[1]
                    e=float(np.degrees(np.arccos(np.clip((_turn(r)*_turn(o)).sum(2),-1,1))).mean()) if kind=="normal" else float(np.abs(r.astype(np.float32)-o).mean())
                    rows.append({"maker":maker,"material":folder.name if folder.name not in ("01","02","03") else folder.parent.name+"/"+folder.name,"what":what,"scale":k,"method":name or "rules","error":round(e,4),"detail":round(defects._steps(r.astype(np.float32))/max(defects._steps(o.astype(np.float32)),.05),3),"defects":[x["defect"] for x in defects.look(s,r,kind)]})
        del net
    plain={(r["maker"],r["material"],r["what"],r["scale"]):r["error"] for r in rows if r["method"]=="rules"};table=[]
    for what in ("color","normal","roughness","height"):
        for k in (2,4):
            for name in ("rules",*NETS):
                v=[r for r in rows if (r["what"],r["scale"],r["method"])==(what,k,name)]
                if v:table.append({"what":what,"scale":k,"method":name,"textures":len(v),"error":round(statistics.mean(r["error"] for r in v),3),"closer_than_rules":round(sum(r["error"]<plain[r["maker"],r["material"],what,k] for r in v)/len(v),2),"detail":round(statistics.median(r["detail"] for r in v),2),"defects":dict(Counter(d for r in v for d in r["defects"]))})
    return {"schema_version":1,"kind":"upscale-methods","device":torch.cuda.get_device_name(0) if gpu else "cpu","torch":torch.__version__,"side":a.side,"source":"stored as BC1 first" if a.stored else "as it is","seconds":round(time.monotonic()-start,1),"seconds_for_a_megapixel":{f"{n or 'rules'} x{k}":round(s/done[n,k]*1e6,2) for (n,k),s in spent.items()},"table":table,"rows":rows,
        "scope":"error: mean difference to the original, 0 to 255, or degrees for normal maps; lower is closer. detail: steps between neighbours, 1 is as much as the original. No number here says what looks better."}
def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("do",choices=("defects","methods"));p.add_argument("folder",type=Path);p.add_argument("--out",type=Path,required=True);p.add_argument("--many",type=int,default=12,help="Materials of each maker");p.add_argument("--maker",choices=("ambientcg","polyhaven"));p.add_argument("--side",type=int,default=512)
    p.add_argument("--stored",action="store_true",help="Store the smaller texture as BC1 first, as games do");p.add_argument("--what",nargs="+",choices=("color","normal","roughness","height"),default=["color","normal","roughness","height"]);p.add_argument("--nets",nargs="*",choices=tuple(NETS),default=list(NETS));p.add_argument("--device",choices=("cpu","gpu"),default="cpu");p.add_argument("--weights",type=Path,help="Where the measured models are kept");a=p.parse_args();r=known(a) if a.do=="defects" else methods(a);a.out.write_text(json.dumps(r,indent=1)+"\n",newline="\n");print(json.dumps({k:v for k,v in r.items() if k!="rows"},indent=1));return 0
if __name__=="__main__":sys.exit(main())
