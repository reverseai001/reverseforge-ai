"""What went wrong when a texture was enlarged, told by comparing it with its source. No model, no guess about beauty.

    look(source, result, kind)   [{"defect", "measured", "limit", "why"}], empty when nothing was found

The result is held against a plain bicubic enlargement of the same source: what that one loses as well is no defect of the method. The limits were set on public
textures of one maker, with defects that were put in on purpose, and tried on those of another (scripts/bench-upscale.py, docs/BENCHMARK.md).
Real detail that the small source never had looks the same as invented detail: held against its own small copy, the original itself is named for halo in 8 of 12 colors at 2x
and for a seam in 3 (scripts/bench-texture-ai.py control). To judge a method, count only what the original does not show.
A texture without a defect here can still look wrong to a person, and a named defect can be what somebody wants: it says where to look first."""
LIMIT={"colors":4.0,"blur":.88,"invented":.02,"halo":.01,"seam":8.0,"edge":1.8,"blank":0.0,"normals":2.0,"turned":.3,"holes":.02,"alpha":4.0}
WHY={"colors":"The colors moved as a whole","blur":"Detail of the source was lost","invented":"There is detail where the source is flat","halo":"Values lie outside of what is around them in the source, as a bright or dark rim",
     "seam":"A straight line runs across the whole texture that the source does not have","edge":"The source repeats without a seam, and the result does not","blank":"A block has one single value where the source has detail",
     "normals":"Directions differ from the source","turned":"A channel of the normal map runs the other way","holes":"Another share of the texture is visible","alpha":"The transparency moved as a whole"}
def _small(a,k):
    h,w=a.shape[:2];return a.reshape(h//k,k,w//k,k,-1).mean((1,3))
def _around(a,f):
    """The smallest or largest value of a pixel and its 8 neighbours."""
    import numpy as np
    p=np.pad(a,((1,1),(1,1),(0,0)),"edge");p=f(f(p[:-2],p[1:-1]),p[2:]);return f(f(p[:,:-2],p[:,1:-1]),p[:,2:])
def _large(a,k):
    import numpy as np
    return np.repeat(np.repeat(a,k,0),k,1)
def _steps(a):
    import numpy as np
    return float(np.abs(np.diff(a,axis=0)).mean()+np.abs(np.diff(a,axis=1)).mean())
def _top(a):
    """The largest channel of each pixel."""
    import numpy as np
    out=a[...,0]
    for c in range(1,a.shape[2]):out=np.maximum(out,a[...,c])
    return out
def _line(extra,plain,k):
    """The strongest straight line in what a result has more than the plain enlargement, in the noise of all lines. Where the source has a line itself, a sharper one is no seam."""
    import numpy as np
    worst=0.0
    for axis in (0,1):
        d=np.diff(extra.mean(axis=1-axis),axis=0).reshape(extra.shape[axis]-1,-1);off=np.median(np.abs(d-np.median(d,0)),0)+.06;own=np.abs(np.diff(plain.mean(axis=1-axis),axis=0)).reshape(d.shape);own=np.lib.stride_tricks.sliding_window_view(np.pad(own,((2*k,2*k),(0,0)),"edge"),4*k+1,axis=0).max(-1);z=np.maximum(np.abs(d)-own,0);z[z<1]=0;z=z/off;worst=max(worst,float(z.max()))
    return worst
def _unit(a,kind):
    """A normal map with vectors of length 1. Only the direction counts: the length differs between makers, and an enlargement may set it right."""
    import numpy as np
    v=a.astype(np.float32)/127.5-1
    if kind=="normal-xy":v=np.dstack([v[...,:2],np.sqrt(np.clip(1-v[...,0]**2-v[...,1]**2,0,1))])
    return (v/np.maximum(np.sqrt(v[...,0]**2+v[...,1]**2+v[...,2]**2),1e-3)[...,None]+1)*127.5
def _edge(s,b,k,kind):
    """How much stronger the step over a border is than in a plain enlargement that knows that the texture repeats, beside how much stronger the steps next to it are: a method that
    sharpens does so everywhere, and only a border that stands out is one. None where the source does not repeat."""
    import numpy as np
    from PIL import Image
    worst=None
    for axis in (0,1):
        x,y=(np.moveaxis(a,axis,0) for a in (s,b));n=8;around=np.concatenate([x[-n:],x[:n]]);y=np.concatenate([y[-4*k:],y[:4*k]])
        if kind.startswith("normal"):around,y=_unit(around,kind),_unit(y,kind)
        step=lambda a,i:float(np.abs(a[i].astype(np.float32)-a[i-1].astype(np.float32)).mean())
        if step(around,n)>1.3*float(np.abs(np.diff(around.astype(np.float32),axis=0)).mean())+.5:continue
        plain=np.dstack([np.asarray(Image.fromarray(np.ascontiguousarray(around[...,c]).astype(np.float32)).resize((x.shape[1]*k,2*n*k),Image.Resampling.BICUBIC)) for c in range(s.shape[2])]);v=step(y,4*k);much=lambda a,c:float(np.median(np.abs(np.diff(a[c-4*k:c+4*k].astype(np.float32),axis=0)).reshape(8*k-1,-1).mean(1)))
        if v>2 and (v:=v/(step(plain,n*k)+.5)/max(1.0,(much(y,4*k)+.5)/(much(plain,n*k)+.5)))>(worst or 0):worst=v
    return worst
MOST=640
def look(source,result,kind="color",*,packed=False):
    """source and result are Pillow images or arrays of bytes with the same channels; result is 2 or 4 times as large.

    packed: the result was already stored in a format of blocks.
    Of a large texture four parts are looked at, because the whole one would need gigabytes. The border is always looked at."""
    import numpy as np
    s,b=(np.asarray(x) for x in (source,result));s,b=(x[...,None] if x.ndim==2 else x for x in (s,b));h,w=s.shape[:2];k=b.shape[0]//h
    if k not in (2,4) or b.shape!=(h*k,w*k,s.shape[2]) or s.dtype!=np.uint8 or b.dtype!=np.uint8:raise ValueError("The result is no enlargement of this texture")
    if h*w<=MOST*MOST:found=_part(s,b,kind,k,packed)
    else:
        n=min(h,512);m=min(w,512);best={}
        for y,x in dict.fromkeys(((0,0),(0,w-m),((h-n)//2//8*8,(w-m)//2//8*8),(h-n,w-m))):
            for d in _part(s[y:y+n,x:x+m],b[y*k:(y+n)*k,x*k:(x+m)*k],kind,k,packed):
                old=best.get(d["defect"])
                if old is None or abs(d["measured"]-d["limit"])>abs(old["measured"]-d["limit"]):best[d["defect"]]=d
        found=list(best.values())
    if kind!="cutout" and min(h,w)>=16 and (v:=_edge(s[...,:3],b[...,:3],k,kind)) and v>LIMIT["edge"]:found.append({"defect":"edge","measured":round(v,3),"limit":LIMIT["edge"],"why":WHY["edge"]})
    return found
def _part(s,b,kind,k,packed=False):
    import numpy as np
    from PIL import Image
    found=[];add=lambda name,value:found.append({"defect":name,"measured":round(float(value),3),"limit":LIMIT[name],"why":WHY[name]});seen=None
    if s.shape[2]==4:
        x,y=s[...,3],b[...,3];s,b=s[...,:3],b[...,:3]
        if kind=="cutout":
            if (v:=abs(float((x>=128).mean())-float((y>=128).mean())))>LIMIT["holes"]:add("holes",v)
            # What cannot be seen may have any color.
            seen=x>=128
            if not seen.any():return found
        elif (v:=abs(float(x.mean())-float(y.mean())))>LIMIT["alpha"]:add("alpha",v)
    border=4;p=np.pad(s,((border,border),(border,border),(0,0)),"edge");plain=np.dstack([np.asarray(Image.fromarray(p[...,c]).resize((p.shape[1]*k,p.shape[0]*k),Image.Resampling.BICUBIC))[border*k:-border*k,border*k:-border*k] for c in range(s.shape[2])]).astype(np.float32)
    s,b=s.astype(np.float32),b.astype(np.float32)
    if normal:=kind.startswith("normal"):
        s,b,plain=(_unit(a,kind) for a in (s,b,plain))
    low,ref=_small(b,k),_small(plain,k);least,most=_around(s,np.minimum),_around(s,np.maximum);spread=_top(most-least);every=slice(None) if seen is None else seen
    if normal:
        own=s/127.5-1
        def angle(a):v=a/127.5-1;return float(np.degrees(np.arccos(np.clip((v*own).sum(2)/np.maximum(np.sqrt((v**2).sum(2)),1e-3),-1,1))).mean())
        if (v:=angle(low)-angle(ref))>LIMIT["normals"]:add("normals",v)
        for c in (0,1):
            x,y=s[...,c]-s[...,c].mean(),low[...,c]-low[...,c].mean()
            if x.std()>1 and (v:=float((x*y).mean()/(x.std()*max(float(y.std()),1e-3))))<LIMIT["turned"]:add("turned",v);break
    elif (v:=float(np.abs((low-ref)[every].mean(0)).max()))>LIMIT["colors"]:add("colors",v)
    if seen is None:
        if (own:=_steps(ref))>1.5 and (v:=_steps(low)/own)<LIMIT["blur"]:add("blur",v)
    else:
        inner=lambda a:float(np.abs(np.diff(a,axis=1))[seen[:,1:]&seen[:,:-1]].mean()) if (seen[:,1:]&seen[:,:-1]).any() else 0.0
        if (own:=inner(ref))>.75 and (v:=inner(low)/own)<LIMIT["blur"]:add("blur",v)
    flat=(spread<=3)&(True if seen is None else seen)
    if flat.mean()>.01:
        rough=(_top(_around(b,np.maximum)-_around(b,np.minimum))>10)
        if (v:=float(rough[_large(flat,k)].mean()))>LIMIT["invented"]:add("invented",v)
    room=6+.35*spread[...,None];up,down=_large(most+room,k),_large(least-room,k);out=lambda a:((a>up)|(a<down)).any(2);where=every if seen is None else _large(seen,k)
    if (v:=float(out(b)[where].mean())-float(out(plain)[where].mean()))>LIMIT["halo"]:add("halo",v)
    n=8*k  # near the border the plain enlargement does not know what follows
    if seen is None and min(b.shape[:2])>=64+2*n and (v:=_line((b-plain)[n:-n,n:-n],plain[n:-n,n:-n],k))>LIMIT["seam"]:add("seam",v)
    # A block of BC1 or BC3 keeps 5 bits of a color: what is smaller than two of its steps goes with the format, and is no defect of the enlargement.
    n=8*k;H,W=b.shape[0]//n,b.shape[1]//n
    if H and W:
        cut=lambda a:a[:H*n,:W*n].reshape(H,n,W,n,-1)
        if v:=float(((np.ptp(cut(b),axis=(1,3)).max(-1)<.01)&(np.ptp(cut(plain),axis=(1,3)).max(-1)>(17 if packed else 6))&(True if seen is None else seen[:H*8,:W*8].reshape(H,8,W,8).all((1,3)))).mean()):add("blank",v)
    return found
