"""The models that look at a texture. Each one is optional, pinned to its bytes, and turns a picture into a row of numbers (a vector): two pictures that look alike get rows that lie close.

    listed()                         every provider: licence, size, whether it is here and what it still needs
    get(id, authorized=True)         from its fixed address; a licence that binds the person is only accepted by the person
    with Eye(id) as e: e.see(...)    vectors of pictures, on the card when there is room for it, else on the processor

What the vectors are used for lies in texture_vision (the steps), texture_vectors (the store) and texture_learn (answers from examples). Nothing is sent anywhere, and no
code comes with a model: DINOv2 and DINOv3 are calculated here with PyTorch alone; SigLIP 2 needs the package transformers."""
import json
import mmap
import os
import struct
import time
from pathlib import Path
from . import texture_eye
from .evidence import is_link
from .largefiles import stream_hash

# What a person takes on with the licence of DINOv3. The text that counts is the one on the page.
DINOV3="https://ai.meta.com/resources/models-and-libraries/dinov3-license/";DINOV3_TEXT="25d122eb8f5b880fd23c736fb6ea8018ee45c12237e00b8a86d14c653904999e"
MEAN=(.485,.456,.406);STD=(.229,.224,.225);HALF=(.5,.5,.5)
def _dino2(name,rev,size,sha,width,heads,**more):
    return {"id":"dinov2-"+name,"name":"DINOv2 "+name,"family":"dinov2","maker":"Meta","license":"Apache-2.0","page":"https://huggingface.co/facebook/dinov2-"+name,"at":f"https://huggingface.co/facebook/dinov2-{name}/resolve/{rev}/","files":{"model.safetensors":(size,sha)},"packages":("torch","numpy","pillow"),"side":224,"mean":MEAN,"std":STD,"net":{"width":width,"heads":heads,"deep":12,"patch":14},"open":True,**more}
def _dino3(name,rev,size,sha,width,heads):
    # Meta hands out its own files only after a sign-in. The project timm publishes the same weights for everybody under the same licence, with its text beside them.
    page=f"timm/vit_{name}_patch16_dinov3.lvd1689m";return {"id":"dinov3-"+name,"name":"DINOv3 "+name,"family":"dinov3","maker":"Meta","license":"DINOv3 License","page":"https://huggingface.co/"+page,"at":f"https://huggingface.co/{page}/resolve/{rev}/","files":{"LICENSE.md":(7503,DINOV3_TEXT),"model.safetensors":(size,sha)},"packages":("torch","numpy","pillow"),"side":224,"mean":MEAN,"std":STD,"net":{"width":width,"heads":heads,"deep":12,"patch":16},"open":False}
EYES={e["id"]:e for e in (
    _dino2("small","ed25f3a31f01632728cabb09d1542f84ab7b0056",88249960,"ae1e99fcefd534ed978cdeb8326f08030c96e28b7a81ffcbc98a857c84d14be1",384,6),
    _dino2("base","f9e44c814b77203eaa57a6bdbbd535f21ede1415",346345912,"d73036b56966966d07975d696bde331762f37297e2f095de8cea0040c3aa0841",768,12),
    {"id":"siglip2-base","name":"SigLIP 2 base","family":"siglip2","maker":"Google","license":texture_eye.LICENSE,"page":"https://huggingface.co/"+texture_eye.REPO,"at":f"https://huggingface.co/{texture_eye.REPO}/resolve/{texture_eye.REV}/","files":texture_eye.FILES,"packages":("torch","numpy","pillow","transformers"),"side":224,"mean":HALF,"std":HALF,"net":{"width":768},"open":True},
    _dino3("small","3bf4720a82ec2066db88137180ff1f83a675cef0",86362376,"2a1ec16ae28ffa07bc0ead0241ee7df9fc26451fe6f9f839b7b3afa0a906b040",384,6),
    _dino3("base","c6a5fb7d12bbd3cf3b0079253141c3332aaed7da",342579728,"1f9ed8a2378d65e24bb710ba522ac9fa7be4e036d7aefb4384ce022833926332",768,12))}
ACCEPTED="LICENCA-ACEITA.json"
def spec(ident):
    if ident not in EYES:raise ValueError("No model that looks is called so. There are: "+", ".join(EYES))
    return EYES[ident]
def place(ident):
    from .upscale import models_home
    spec(ident);return texture_eye.place() if ident=="siglip2-base" else models_home()/"eyes"/ident
def accepted(ident):return spec(ident)["open"] or (place(ident)/ACCEPTED).is_file()
def here(ident):return all((p:=place(ident)/n).is_file() and not is_link(p) and p.stat().st_size==z for n,(z,_) in spec(ident)["files"].items()) and accepted(ident)
def version(ident):
    """What the vectors of a model hang on: its bytes and how a picture is prepared for it. Another version never meets the vectors of this one."""
    e=spec(ident);return f"{ident}@{max(e['files'].values())[1][:12]}/{e['side']}/1"
def lacking(ident):
    """Packages that are not in this Python."""
    import importlib.util
    return [p for p in spec(ident)["packages"] if importlib.util.find_spec({"pillow":"PIL"}.get(p,p)) is None]
def listed():
    return [{"id":i,"name":e["name"],"maker":e["maker"],"license":e["license"],"page":e["page"],"bytes":sum(z for z,_ in e["files"].values()),"here":here(i),"packages_missing":lacking(i),"ready":here(i) and not lacking(i),**({} if e["open"] else {"license_to_accept":DINOV3,"accepted":accepted(i)})} for i,e in EYES.items()]
def ready():return [e["id"] for e in listed() if e["ready"]]
def get(ident,*,authorized,accept=False,brought=None,stop=None):
    """accept: the person accepts a licence that binds who uses the model; nobody else can say it for them. brought: a folder with the files, for a computer without a network. Only the pinned bytes are taken, and a copy is made."""
    if not authorized:raise ValueError("Explicit authorization required")
    from . import toolbox
    import shutil
    e=spec(ident);to=place(ident)
    if not e["open"] and not accepted(ident) and not accept:raise ValueError(f"{e['name']} has a licence of its own, which binds whoever uses it: {DINOV3}. Read it. If you accept it, run this again with --accept-license")
    to.mkdir(parents=True,exist_ok=True)
    for n,(size,sha) in e["files"].items():
        if (to/n).is_file() and (to/n).stat().st_size==size:continue
        if brought:
            p=Path(brought)/n
            if is_link(p) or not p.is_file() or stream_hash(p)!={"size":size,"sha256":sha}:raise ValueError(f"{p} is not the {n} of {e['page']} that is pinned here")
            t=to/(".get-"+sha[:16]);shutil.copyfile(p,t);t.replace(to/n)
        else:toolbox.download(e["at"]+n,sha,to/n,size=size,say=toolbox._quiet,stop=stop or toolbox._never,part=to/f".get-{sha[:16]}")
    if not e["open"] and not accepted(ident):(to/ACCEPTED).write_text(json.dumps({"license":e["license"],"text":DINOV3,"accepted_at":int(time.time()),"by":"the person who ran the command"})+"\n",encoding="utf-8",newline="\n")
    return {"id":ident,"folder":str(to),"license":e["license"],"bytes":sum(z for z,_ in e["files"].values()),"packages_missing":lacking(ident)}

# ---- calculating

def _weights(path):
    """The tensors of a .safetensors file: a head in JSON and plain numbers. No code is in such a file."""
    import torch
    with open(path,"rb") as f:raw=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_COPY)
    n=struct.unpack_from("<Q",raw)[0]
    if n>100<<20:raise ValueError("This is not a file with tensors")
    head=json.loads(raw[8:8+n]);kinds={"F32":torch.float32,"F16":torch.float16,"I64":torch.int64};out={}
    for k,v in head.items():
        if k=="__metadata__":continue
        a,b=v["data_offsets"];out[k]=torch.frombuffer(raw,dtype=kinds[v["dtype"]],count=(b-a)//(2 if v["dtype"]=="F16" else 4 if v["dtype"]=="F32" else 8),offset=8+n+a).reshape(v["shape"])
    return out
class _Dino2:
    """DINOv2 as its paper describes it (arXiv 2304.07193): a transformer over squares of 14 x 14 pixels. Gives the row of the whole picture and the mean of its squares."""
    def __init__(self,w,net,device,half):
        import torch
        self.t=torch;self.net=net;self.device=device;self.w={k:v.to(device,torch.float16 if half else torch.float32,copy=True) for k,v in w.items()};self.type=torch.float16 if half else torch.float32;self.seats={}
    def _seats(self,side):
        """The places of the squares were learned for 37 x 37 of them."""
        if side not in self.seats:
            p=self.w["embeddings.position_embeddings"].float();c=p.shape[-1];n=int((p.shape[1]-1)**.5);g=self.t.nn.functional.interpolate(p[:,1:].reshape(1,n,n,c).permute(0,3,1,2),size=(side,side),mode="bicubic",align_corners=False).permute(0,2,3,1).reshape(1,side*side,c);self.seats[side]=self.t.cat([p[:,:1],g],1).to(self.type)
        return self.seats[side]
    def __call__(self,x):
        F=self.t.nn.functional;w=self.w;x=x.to(self.device,self.type);n=len(x);x=F.conv2d(x,w["embeddings.patch_embeddings.projection.weight"],w["embeddings.patch_embeddings.projection.bias"],stride=self.net["patch"]);side=x.shape[-1]
        x=self.t.cat([w["embeddings.cls_token"].expand(n,-1,-1),x.flatten(2).transpose(1,2)],1)+self._seats(side);c=x.shape[-1];h=self.net["heads"]
        for i in range(self.net["deep"]):
            k=f"encoder.layer.{i}.";lin=lambda y,m:F.linear(y,w[k+m+".weight"],w[k+m+".bias"]);y=F.layer_norm(x,(c,),w[k+"norm1.weight"],w[k+"norm1.bias"],1e-6)
            q,a,v=(lin(y,"attention.attention."+m).reshape(n,-1,h,c//h).transpose(1,2) for m in ("query","key","value"));y=F.scaled_dot_product_attention(q,a,v).transpose(1,2).reshape(n,-1,c)
            x=x+lin(y,"attention.output.dense")*w[k+"layer_scale1.lambda1"];y=F.layer_norm(x,(c,),w[k+"norm2.weight"],w[k+"norm2.bias"],1e-6);x=x+lin(F.gelu(lin(y,"mlp.fc1")),"mlp.fc2")*w[k+"layer_scale2.lambda1"]
        x=F.layer_norm(x,(c,),w["layernorm.weight"],w["layernorm.bias"],1e-6).float();return x[:,0],x[:,1:].mean(1)
class _Dino3:
    """DINOv3 as its paper describes it (arXiv 2508.10104), with the names that timm gives the weights: four more rows beside the one of the whole picture, and the place of a square turns its question and its key instead of being added."""
    def __init__(self,w,net,device,half):
        import torch
        self.t=torch;self.net=net;self.device=device;self.type=torch.float16 if half else torch.float32;self.w={k:v.to(device,self.type,copy=True) for k,v in w.items()};self.seats={}
    def _turn(self,side):
        if side not in self.seats:
            t=self.t;d=self.net["width"]//self.net["heads"];f=1/100**t.arange(0,1,4/d,dtype=t.float32);c=(t.arange(side,dtype=t.float32)+.5)/side*2-1;c=t.stack(t.meshgrid(c,c,indexing="ij"),-1).reshape(-1,2);a=(2*t.pi*c[:,:,None]*f).flatten(1).tile(2);self.seats[side]=(a.cos().to(self.device,self.type),a.sin().to(self.device,self.type))
        return self.seats[side]
    def __call__(self,x):
        t=self.t;F=t.nn.functional;w=self.w;x=x.to(self.device,self.type);n=len(x);x=F.conv2d(x,w["patch_embed.proj.weight"],w["patch_embed.proj.bias"],stride=self.net["patch"]);cos,sin=self._turn(x.shape[-1]);h=self.net["heads"]
        x=t.cat([w["cls_token"].expand(n,-1,-1),w["reg_token"].expand(n,-1,-1),x.flatten(2).transpose(1,2)],1);c=x.shape[-1]
        def turned(y):
            a,b=y[:,:,:5],y[:,:,5:];u,v=b.chunk(2,-1);return t.cat([a,b*cos+t.cat([-v,u],-1)*sin],2)
        for i in range(self.net["deep"]):
            k=f"blocks.{i}.";lin=lambda y,m:F.linear(y,w[k+m+".weight"],w.get(k+m+".bias"));y=F.layer_norm(x,(c,),w[k+"norm1.weight"],w[k+"norm1.bias"],1e-5)
            q,a,v=lin(y,"attn.qkv").reshape(n,-1,3,h,c//h).permute(2,0,3,1,4);y=F.scaled_dot_product_attention(turned(q),turned(a),v).transpose(1,2).reshape(n,-1,c)
            x=x+lin(y,"attn.proj")*w[k+"gamma_1"];y=F.layer_norm(x,(c,),w[k+"norm2.weight"],w[k+"norm2.bias"],1e-5);x=x+lin(F.gelu(lin(y,"mlp.fc1")),"mlp.fc2")*w[k+"gamma_2"]
        x=F.layer_norm(x,(c,),w["norm.weight"],w["norm.bias"],1e-5).float();return x[:,0],x[:,5:].mean(1)
class _Siglip2:
    """The model that the engine already had (texture_eye), here for its vectors. What its sentences say is read from the same vectors, so a picture is looked at once."""
    def __init__(self,device,half):
        import torch
        self.eye=texture_eye.Eye();self.device=device;self.type=torch.float16 if half else torch.float32;self.net=self.eye.net.to(device,self.type)
    def __call__(self,x):return (self.net.get_image_features(pixel_values=x.to(self.device,self.type)).float(),)
def unit(a):
    import numpy as np
    a=np.asarray(a,np.float32);return a/np.maximum(np.linalg.norm(a,axis=-1,keepdims=True),1e-9)
def prepared(image,side):
    """A picture as every model here gets it: on its whole, without its alpha, in a square. uint8."""
    import numpy as np
    from PIL import Image
    image=image.convert("RGB")
    # Large pictures are made smaller by the mean of their pixels first, which is fast and does not flicker.
    f=min(image.size)//(2*side)
    if f>1:image=image.reduce(f)
    return np.asarray(image.resize((side,side),Image.Resampling.BICUBIC))
def words(rows):
    """What SigLIP 2 says with its measured sentences, from vectors that are already there: [(name or None, distance)]. The sentences are kept beside the model, so the model is not loaded for them."""
    import numpy as np
    p=place("siglip2-base")/"sentences-1.npy"
    if not p.is_file():return None
    w=np.load(p,allow_pickle=False).astype(np.float32);names=[k for k,v in (*texture_eye.SAY.items(),(None,texture_eye.ELSE)) for _ in v]
    return None if len(w)!=len(names) else [texture_eye.nearest(r,names) for r in (unit(rows)@w.T).tolist()]
class Eye:
    """One model, loaded for a while. On the card with half precision; a batch that does not fit is halved, and what it took is measured. Leaving gives the memory back."""
    NEED=1.5*2**30  # free memory of the card, below which it stays free for others
    def __init__(self,ident,*,device="auto",batch=None):
        e=spec(ident)
        if not here(ident):raise ValueError(f"{e['name']} is not on this computer: texture-vision get {ident} --authorized")
        if x:=lacking(ident):raise ValueError(f"{e['name']} needs these packages in this Python: "+", ".join(x))
        if device not in ("auto","cpu","gpu"):raise ValueError("device: auto, gpu or cpu")
        import torch
        for n,(size,sha) in e["files"].items():
            if ident!="siglip2-base" and stream_hash(place(ident)/n)!={"size":size,"sha256":sha}:raise ValueError(f"{n} does not have the pinned SHA-256; delete it and get it again")
        gpu=torch.cuda.is_available() and device!="cpu";self.why=None
        if gpu and device=="auto" and torch.cuda.mem_get_info()[0]<self.NEED:gpu=False;self.why="the card has less than 1.5 GB free"
        if device=="gpu" and not gpu:raise ValueError("The card cannot be used, and nothing is calculated on the processor instead")
        self.torch=torch;self.id=ident;self.e=e;self.device="cuda" if gpu else "cpu";self.batch=batch or (128 if gpu else 16);self.seconds=0.;self.seen=0
        if gpu:torch.cuda.reset_peak_memory_stats()
        f=place(ident)/"model.safetensors";self.net=_Dino2(_weights(f),e["net"],self.device,gpu) if e["family"]=="dinov2" else _Dino3(_weights(f),e["net"],self.device,gpu) if e["family"]=="dinov3" else _Siglip2(self.device,gpu)
        if e["family"]=="siglip2" and not (p:=place(ident)/"sentences-1.npy").is_file():
            import numpy as np
            t=p.with_name(".sentences.npy");np.save(t,self.net.eye.words.float().cpu().numpy());t.replace(p)
    def __enter__(self):return self
    def __exit__(self,*_):self.close()
    def close(self):
        self.net=None
        if self.device=="cuda":
            import gc
            gc.collect();self.torch.cuda.empty_cache()
    def see(self,pictures):
        """pictures: what prepared() gives. One row of numbers for each, of length one."""
        import numpy as np
        t=self.torch;out=[];i=0;at=time.perf_counter()
        while i<len(pictures):
            x=t.from_numpy(np.stack(pictures[i:i+self.batch])).permute(0,3,1,2).float()/255;x=(x-t.tensor(self.e["mean"]).view(1,3,1,1))/t.tensor(self.e["std"]).view(1,3,1,1)
            try:
                with t.inference_mode():rows=[r.float().cpu().numpy() for r in self.net(x)]
            except t.OutOfMemoryError:
                if self.batch==1:raise ValueError("The card has no room even for one picture. Close what uses it, or choose --device cpu") from None
                self.batch//=2;t.cuda.empty_cache();continue
            out.append(unit(np.concatenate([unit(r) for r in rows],1)));i+=len(x)
        self.seconds+=time.perf_counter()-at;self.seen+=len(pictures);return np.concatenate(out) if out else np.zeros((0,1),np.float32)
    def report(self):
        """What it cost: for the record of the store and for the person."""
        return {"eye":self.id,"device":self.torch.cuda.get_device_name(0) if self.device=="cuda" else "cpu","precision":"fp16" if self.device=="cuda" else "fp32","batch":self.batch,"pictures":self.seen,"seconds":round(self.seconds,2),"pictures_per_second":round(self.seen/self.seconds,1) if self.seconds else None,"card_memory_peak_mb":round(self.torch.cuda.max_memory_allocated()/2**20) if self.device=="cuda" else None,**({"why_not_the_card":self.why} if self.why else {})}
