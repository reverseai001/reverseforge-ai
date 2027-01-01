"""How close one picture is to another, in two ways that must not be mixed, and no mark for both together.

    fidelity(original, result)   are the same values in the same places? mean error, PSNR, SSIM
    likeness(original, result)   does each area have the same kind of detail, as much of it, in the same directions? It does not ask where each grain lies

An exact enlargement wins the first and looks blurred; a model can win the second with grains that were never there. So both are told, and a person looks. likeness
was held against LPIPS and DISTS, which are made from what people say, on public textures (docs/BENCHMARK.md, section 38). Needs NumPy. Arrays of bytes, H,W,3."""
BANDS=4;AREA=16

def _plain(a):
    import numpy as np
    a=np.asarray(a);a=a[...,None].repeat(3,2) if a.ndim==2 else a[...,:3]
    return a.astype(np.float32)
def _half(a):h,w=a.shape[0]//2*2,a.shape[1]//2*2;a=a[:h,:w];return (a[::2,::2]+a[1::2,::2]+a[::2,1::2]+a[1::2,1::2])/4
def _pool(a,n):
    """The mean of each area of n pixels. What is left over at the lower and right border goes with the last whole area."""
    h,w=a.shape[:2];n=min(n,h,w);H,W=h//n,w//n;return a[:H*n,:W*n].reshape(H,n,W,n,*a.shape[2:]).mean((1,3))
def _blur(a):
    """Gauss with sigma 1.5, as SSIM wants it, without a new library."""
    import numpy as np
    k=np.exp(-np.arange(-5,6)**2/4.5).astype(np.float32);k/=k.sum()
    for axis in (0,1):
        p=np.pad(a,[(5,5) if i==axis else (0,0) for i in range(a.ndim)],"symmetric");n=a.shape[axis];take=lambda i:p[i:i+n] if axis==0 else p[:,i:i+n];a=sum(k[i]*take(i) for i in range(11))
    return a
def fidelity(a,b):
    """{error, psnr, ssim}: lower, higher and higher is closer."""
    import numpy as np
    a,b=_plain(a),_plain(b)
    if a.shape!=b.shape:raise ValueError("The two pictures have different sizes")
    d=a-b;square=float((d*d).mean());x,y=(v@np.array([.299,.587,.114],np.float32) for v in (a,b));mx,my=_blur(x),_blur(y);vx,vy,vxy=_blur(x*x)-mx*mx,_blur(y*y)-my*my,_blur(x*y)-mx*my
    s=((2*mx*my+6.5025)*(2*vxy+58.5225)/((mx*mx+my*my+6.5025)*(vx+vy+58.5225))).mean()
    return {"error":round(float(np.abs(d).mean()),4),"psnr":round(float(10*np.log10(65025/max(square,1e-3))),3),"ssim":round(float(s),4)}
def _detail(a):
    """For each size of detail, how strong it is in each area and direction. The first number of a row is the size: 1 is the finest."""
    import numpy as np
    x=a@np.array([[.299,-.169,.5],[.587,-.331,-.419],[.114,.5,-.081]],np.float32);out=[]
    for band in range(BANDS):
        if min(x.shape[:2])<8:break
        h=x[:,1:]-x[:,:-1];v=x[1:]-x[:-1];h,v=h[:-1],v[:,:-1];d=x[1:,1:]-x[:-1,:-1];e=x[1:,:-1]-x[:-1,1:];n=max(4,AREA>>band)
        out.append((1<<band,np.stack([_pool(np.abs(q),n) for q in (h,v,d*.7071,e*.7071)],-1)));x=_half(x)
    return out,x
def likeness(a,b):
    """{unlike, detail, by_size}. unlike: 0 is the same kind of surface, and a third means that the detail of most areas is half or double. detail: how much fine detail the result has for that of the original; below 1 it is softer, above 1 it has more."""
    import numpy as np
    a,b=_plain(a),_plain(b)
    if a.shape!=b.shape:raise ValueError("The two pictures have different sizes")
    (p,low),(q,other)=_detail(a),_detail(b)
    if not p:raise ValueError("The picture is too small to compare its detail")
    rows=[]
    for (size,x),(_,y) in zip(p,q):
        # Brightness counts more than color, as in the eye. What is smaller than one step of a byte is no detail.
        weight=np.array([1,.35,.35],np.float32)[:,None];off=np.abs(x-y)/(x+y+1.0);rows.append((size,float((off*weight).sum((-1,-2)).mean()/(weight.sum()*x.shape[-1])),float((y[:,:,0].mean()+.05)/(x[:,:,0].mean()+.05))))
    tone=float(np.abs(low-other).mean())/255
    return {"unlike":round(sum(r[1] for r in rows)/len(rows)+tone,4),"detail":round(rows[0][2],3),"by_size":{str(s):round(v,4) for s,v,_ in rows}}
def both(a,b):return {**fidelity(a,b),**likeness(a,b)}
def angles(a,b):
    """Degrees between the directions of two normal maps: mean, and the value that one of a hundred pixels passes."""
    import numpy as np
    def turn(v):v=_plain(v)/127.5-1;return v/np.maximum(np.sqrt((v*v).sum(2,keepdims=True)),1e-3)
    d=np.degrees(np.arccos(np.clip((turn(a)*turn(b)).sum(2),-1,1)));return {"degrees":round(float(d.mean()),3),"worst_hundredth":round(float(np.quantile(d,.99)),2)}
