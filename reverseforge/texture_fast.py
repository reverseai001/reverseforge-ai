"""Faster ways to the same vectors, beside texture_eyes and texture_vision. NOTHING of the engine uses this yet: scripts/bench-eyes.py measures it on the card of the person first.

    Runner(id, precision=...)     one model in fp16, bf16 or fp32; the pictures are made ready on the card
    fit(measure, free)            the smallest batch that is as fast as the best one and leaves memory to others
    stream(pack, rows, ...)       reads each texture once for all models, each model loaded once, with the card at work while the next ones are read

It writes no store and decides nothing. Its vectors are only the ones of the store (texture_eyes.version) where the numbers say so: same() holds them against each other."""
import hashlib
import threading
import time
from collections import Counter,deque
from concurrent.futures import ThreadPoolExecutor
from . import texture_eyes as eyes

PRECISIONS=("fp32","fp16","bf16");BATCHES=(8,16,32,64)
NEAR=.97       # a batch this close to the speed of the best one is as good, and the smaller one is taken
LEAVE=1<<30    # memory of the card that stays free: Windows moves what does not fit into the slow memory of the computer instead of saying so, so waiting for an error is too late
OPENS=("VBF",) # packages whose reader opens the file anew for each texture, so several threads may read

class Runner:
    """One model. The pictures go to the card as bytes and are made ready there; the numbers are the ones of texture_eyes.Eye but for the last bits."""
    def __init__(self,ident,*,precision=None,device="auto",batch=32,checked=False):
        """precision: fp16 on a card and fp32 on a processor, as Eye does it, unless one is named. checked: the SHA-256 of the file was held against the pinned one in this session already."""
        if precision not in (None,*PRECISIONS):raise ValueError("precision: "+", ".join(PRECISIONS))
        if not eyes.here(ident) or (miss:=eyes.lacking(ident)):raise ValueError(f"{ident} is not ready on this computer: "+(", ".join(miss) if eyes.here(ident) else f"texture-vision get {ident} --authorized"))
        import torch
        if device=="auto":device="cuda" if torch.cuda.is_available() else "cpu"
        if device=="cuda" and not torch.cuda.is_available():raise ValueError("The card cannot be used, and nothing is calculated on the processor instead")
        precision=precision or ("fp16" if device=="cuda" else "fp32");e=self.e=eyes.spec(ident);self.torch=t=torch;self.id=ident;self.device=device;self.precision=precision;self.batch=batch;self.took={};at=time.perf_counter()
        def lap(k):
            nonlocal at
            if device=="cuda":t.cuda.synchronize()
            now=time.perf_counter();self.took[k]=self.took.get(k,0)+now-at;at=now
        if not checked and ident!="siglip2-base":  # SigLIP 2 is checked by its own loader
            for n,(size,sha) in e["files"].items():
                if eyes.stream_hash(eyes.place(ident)/n)!={"size":size,"sha256":sha}:raise ValueError(f"{n} does not have the pinned SHA-256; delete it and get it again")
        lap("check_file");kind=self.type={"fp32":t.float32,"fp16":t.float16,"bf16":t.bfloat16}[precision];f=eyes.place(ident)/"model.safetensors"
        if e["family"]=="siglip2":self.net=eyes._Siglip2(device,precision=="fp16");self.net.net=self.net.net.to(device,kind)
        else:
            self.net=(eyes._Dino2 if e["family"]=="dinov2" else eyes._Dino3)(eyes._weights(f),e["net"],device,precision=="fp16")
            if precision=="bf16":self.net.w={k:v.to(kind) for k,v in self.net.w.items()}
        self.net.type=kind;self.mean=t.tensor(e["mean"],device=device).view(1,3,1,1);self.std=t.tensor(e["std"],device=device).view(1,3,1,1);lap("load")
    def ready(self,x):
        """uint8, pictures in rows, as prepared() gives them -> what the net takes."""
        return (x.permute(0,3,1,2).float()/255-self.mean)/self.std
    def rows(self,x):
        """The same row as Eye.see(): each part of length one, and the whole again."""
        unit=lambda v:v/v.norm(dim=-1,keepdim=True).clamp_min(1e-9);return unit(self.torch.cat([unit(v.float()) for v in self.net(x)],1))
    def see(self,pictures,batch=None):
        """pictures: an array of uint8 or a list of prepared() ones."""
        import numpy as np
        t=self.torch;n=batch or self.batch;out=[]
        with t.inference_mode():
            for i in range(0,len(pictures),n):
                v=pictures[i:i+n];x=t.from_numpy(np.stack(v) if isinstance(v,list) else np.array(v))
                if self.device=="cuda":x=x.pin_memory().to("cuda",non_blocking=True)
                out.append(self.rows(self.ready(x)).cpu().numpy())
        return np.concatenate(out) if out else np.zeros((0,1),np.float32)
    def where(self):
        """On what and with which numbers the weights lie: {"cuda:0 bfloat16": bytes}."""
        v=self.net.net.parameters() if self.e["family"]=="siglip2" else self.net.w.values();c=Counter()
        for w in v:c[f"{w.device} {str(w.dtype).rpartition('.')[2]}"]+=w.numel()*w.element_size()
        return dict(c)
    def close(self):
        self.net=None
        if self.device=="cuda":
            import gc
            gc.collect();self.torch.cuda.empty_cache()

def fit(measure,free,*,sizes=BATCHES,leave=LEAVE,near=NEAR):
    """(batch, [what was measured]). measure(n) -> (pictures per second, bytes of the card at the peak, bytes that stay without pictures); it raises MemoryError when n does not fit. free() -> bytes that are free now.
    The next size is only tried if what the last one took says that it fits. None as the batch: not even the smallest one fits."""
    seen=[];grow=0
    for n in sorted(sizes):
        if seen and free()-leave<grow*(n-seen[-1]["batch"]):seen.append({"batch":n,"skipped":"it would leave too little memory to others"});break
        try:speed,peak,rest=measure(n)
        except MemoryError:seen.append({"batch":n,"skipped":"it does not fit"});break
        seen.append({"batch":n,"pictures_per_second":round(speed,1),"peak":peak});grow=max(0,peak-rest)/n
    ok=[x for x in seen if "skipped" not in x]
    if not ok:return None,seen
    best=max(x["pictures_per_second"] for x in ok);return next(x["batch"] for x in ok if x["pictures_per_second"]>=near*best),seen

class Clock:
    """Seconds of work per stage, added over all threads: with four threads, four of them may pass in one second."""
    def __init__(self):self.spent=Counter();self.lock=threading.Lock()
    def add(self,stage,seconds):
        with self.lock:self.spent[stage]+=seconds
class _File:
    def __init__(self,f,done):self.f=f;self.done=done;self.s=0.
    def read(self,*n):
        t=time.perf_counter();b=self.f.read(*n);self.s+=time.perf_counter()-t;return b
    def seek(self,*a):return self.f.seek(*a)
    def tell(self):return self.f.tell()
    def __enter__(self):return self
    def __exit__(self,*_):self.f.close();self.done(self.s)
class _Path:
    """The path of a package whose reading is measured, apart from what is done with the bytes."""
    def __init__(self,path,done):self.path=path;self.done=done
    def __fspath__(self):return str(self.path)
    def open(self,mode="rb"):
        t=time.perf_counter();f=self.path.open(mode);s=time.perf_counter()-t;return _File(f,lambda x:self.done(s+x))

def look(raw_of,name,side,*,facts=None,clock=None,claim=lambda sha:True):
    """One texture through every step on the processor: (sha, facts, picture). facts: what measures its pixels (name, dds), or None. claim: says whether this picture is still wanted, asked once its SHA-256 is known, so that the same picture is never decoded twice."""
    from . import rework
    from .textureforge import _read
    at=time.perf_counter()
    def lap(k):
        nonlocal at
        now=time.perf_counter()
        if clock:clock.add(k,now-at)
        at=now
    b=raw_of();lap("read_and_unpack");b=rework._dds(b);lap("to_dds");sha=hashlib.sha256(b).hexdigest();lap("sha256")
    if not claim(sha):return sha,None,None
    f=facts(name,b) if facts else None
    if facts:lap("facts")
    image=_read(b)[0];lap("decode");p=eyes.prepared(image,side);lap("prepare");return sha,f,p
WRONG=(ValueError,IndexError,OSError,SyntaxError,NotImplementedError,MemoryError)
def stream(pack,rows,runners,keep,*,kind=None,workers=4,facts=None,have=None,wanted=lambda facts:True,clock=None,most=None):
    """Every texture once: read, unpacked, measured and decoded by `workers` threads in the order of the package, and given to all models in full batches while the next ones are read.

    rows: [(row of the package, name)]. runners: {id: Runner}, or anything with .batch and .see(list). keep(id, shas, rows) gets the vectors, in this thread. have: {id: pictures that model saw before}.
    wanted(facts): whether a picture is for the models at all. most: the largest file. Gives what was done; a texture that cannot be read is counted with its reason and stops nothing."""
    have={i:have.get(i,()) if have else () for i in runners};clock=clock or Clock();gate=threading.Lock();seen=set();lock=threading.Lock();done=Counter();bad=Counter();seats={};side={r.e["side"] for r in runners.values() if hasattr(r,"e")} or {224};begun=time.perf_counter()
    if len(side)>1:raise ValueError("These models take pictures of different sizes")
    side=side.pop();free=kind in OPENS
    def claim(s):
        with lock:
            if s in seen:return False
            seen.add(s);return facts is not None or any(s not in have[i] for i in runners)
    def raw(r):
        if most and r["size"]>most:raise ValueError("too large")
        if free:return b"".join(pack.pieces(r))
        with gate:return b"".join(pack.pieces(r))
    def one(x):
        try:return x[1],*look(lambda:raw(x[0]),x[1],side,facts=facts,clock=clock,claim=claim)
        except WRONG as e:return x[1],None,(str(e) or type(e).__name__)[:200],None
    wait={i:[] for i in runners}
    def see(i,n):
        v=wait[i][:n];del wait[i][:n];t=time.perf_counter();r=runners[i].see([p for _,p in v]);clock.add("model "+i,time.perf_counter()-t);keep(i,[s for s,_ in v],r);done[i]+=len(v)
    ahead=max(2*workers,2*max((r.batch for r in runners.values()),default=8));queue=deque();it=iter(rows)
    with ThreadPoolExecutor(workers) as pool:
        try:
            while True:
                while len(queue)<ahead and (x:=next(it,None)) is not None:queue.append(pool.submit(one,x))
                if not queue:break
                t=time.perf_counter();name,sha,f,p=queue.popleft().result();clock.add("model_waits_for_pictures",time.perf_counter()-t);seats[name]=sha
                if sha is None:bad[f]+=1;continue
                if p is None:done["same_picture_or_seen_before"]+=1;continue
                if f is not None and not wanted(f):done["not_for_the_models"]+=1;continue
                for i,r in runners.items():
                    if sha not in have[i]:wait[i].append((sha,p))
                    if len(wait[i])>=r.batch:see(i,r.batch)
            for i in runners:
                if wait[i]:see(i,len(wait[i]))
        finally:
            for q in queue:q.cancel()
    return {"textures":len(seats),"different_pictures":len(seen),"seen":{i:done[i] for i in runners},"same_picture_or_seen_before":done["same_picture_or_seen_before"],"not_for_the_models":done["not_for_the_models"],"could_not_be_read":dict(bad),"seconds":time.perf_counter()-begun,"seats":seats}

def same(one,two):
    """How far two sets of vectors of the same pictures, in the same order, are apart."""
    import numpy as np
    c=(eyes.unit(one)*eyes.unit(two)).sum(1);out={"pictures":len(c),"finite":bool(np.isfinite(two).all()),"cosine_least":round(float(c.min()),6),"cosine_1_of_100":round(float(np.percentile(c,1)),6),"cosine_mean":round(float(c.mean()),6)}
    if len(one)>1:
        a,b=(x@x.T for x in (eyes.unit(one),eyes.unit(two)));np.fill_diagonal(a,-2);np.fill_diagonal(b,-2);i=b.argmax(1);out["same_closest_picture_percent"]=round(100*float((a[np.arange(len(a)),i]>=a.max(1)-1e-6).mean()),2)
    return out
