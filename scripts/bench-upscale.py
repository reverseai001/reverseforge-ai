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
def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("do",choices=("defects","methods"));p.add_argument("folder",type=Path);p.add_argument("--out",type=Path,required=True);p.add_argument("--many",type=int,default=12,help="Materials of each maker");p.add_argument("--maker",choices=("ambientcg","polyhaven"));p.add_argument("--side",type=int,default=512)
    a=p.parse_args();r=known(a);a.out.write_text(json.dumps(r,indent=1)+"\n",newline="\n");print(json.dumps(r,indent=1));return 0
if __name__=="__main__":sys.exit(main())
