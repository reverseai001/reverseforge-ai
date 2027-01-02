"""What has to run inside the Python of chaiNNer, where PyTorch, ONNX and TensorRT are. chainner.py starts it with -I and reads one line of JSON.

    python -I chainner_side.py probe
    python -I chainner_side.py onnx MODEL OUT.onnx SIDE        a model for pictures of one size
    python -I chainner_side.py info ENGINE                     what an engine takes, for one that somebody made before
    python -I chainner_side.py compare MODEL ENGINE OUT        the engine against the same model in fp32: picture, time and memory
    python -I chainner_side.py scene FOLDER SIDE               pictures that need several tiles, and one smaller than a tile
    python -I chainner_side.py seams MODEL FOLDER SIDE         what chaiNNer made of them, against fp32 cut in the same places
    python -I chainner_side.py speed MODEL ENGINE FOLDER NUMBERS   both ways, stage by stage: the same pictures, tiles and reduction
    python -I chainner_side.py many FOLDER SIZE,SIZE COUNT BORDER  pictures for a batch that is only timed

It imports nothing of ReverseForge, because that is another environment. The model files are only read.

Why one size: the nodes of chaiNNer export with sizes that may change. Measured on a processor, that file is right for other sizes too, also
with DAT2. But chaiNNer then cannot read from the engine how many times larger it makes a picture, and the same DAT2 has 41077 operations
in place of 17218. With the size of the tile both are solved.
"""
import json
import sys
import time

def probe():
    r={"python":sys.version.split()[0]}
    for n in ("numpy","PIL","cv2","spandrel","safetensors","chainner_ext","onnx","onnxruntime"):
        try:m=__import__(n);r[n]=str(getattr(m,"__version__","here"))
        except Exception:r[n]=None
    try:
        import torch
        r.update(torch=torch.__version__,cuda=torch.version.cuda,usable=torch.cuda.is_available())
        if r["usable"]:
            d=torch.cuda.get_device_properties(0);r.update(card=d.name,memory_mib=d.total_memory>>20,compute=f"{d.major}.{d.minor}",made_for=f"sm_{d.major}{d.minor}" in torch.cuda.get_arch_list(),bf16=torch.cuda.is_bf16_supported(),tf32_matmul=torch.backends.cuda.matmul.allow_tf32,tf32_cudnn=torch.backends.cudnn.allow_tf32)
            a=torch.arange(4096.).reshape(1,1,64,64)/4096;k=torch.ones(1,1,3,3);w=torch.nn.functional.conv2d(a,k);r["calculates"]={n:bool(abs(torch.nn.functional.conv2d(a.cuda().to(t),k.cuda().to(t)).float().cpu()-w).max()<(1e-3 if n=="fp32" else .1)) for n,t in (("fp32",torch.float32),("fp16",torch.float16),("bf16",torch.bfloat16))}
    except Exception as e:r["torch"]=r.get("torch");r["torch_problem"]=str(e)[:300]
    try:
        import tensorrt as trt
        r["tensorrt"]=trt.__version__;b=trt.Builder(trt.Logger(trt.Logger.ERROR));r["tensorrt_numbers"]=["fp32",*(["fp16"] if b.platform_has_fast_fp16 else []),*(["bf16"] if hasattr(trt.BuilderFlag,"BF16") and r.get("bf16") else [])]
    except Exception as e:r["tensorrt"]=r.get("tensorrt");r["tensorrt_problem"]=f"{type(e).__name__}: {e}"[:300]
    return r

def _load(path,device):
    from spandrel import ModelLoader
    m=ModelLoader(device).load_from_file(path);m.eval()
    for p in m.model.parameters():p.requires_grad_(False)
    return m
def onnx(model,out,side):
    import torch
    m=_load(model,"cpu");side=int(side);begun=time.time()
    if m.size_requirements.get_padding(side,side)!=(0,0):raise ValueError(f"This model does not take tiles of {side} pixels")
    class Net(torch.nn.Module):
        def __init__(self):super().__init__();self.net=m.model
        def forward(self,x):return m(x)
    torch.onnx.export(Net(),(torch.rand(1,m.input_channels,side,side),),out,opset_version=14,input_names=["input"],output_names=["output"],do_constant_folding=True)
    import onnx as o
    g=o.load(out).graph;dims=lambda v:[d.dim_value for d in v.type.tensor_type.shape.dim]
    if dims(g.input[0])!=[1,m.input_channels,side,side]:raise ValueError("The exported model does not have the size that was asked for")
    return {"seconds":round(time.time()-begun,1),"architecture":m.architecture.name,"scale":m.scale,"operations":len(g.node),"input":dims(g.input[0]),"output":dims(g.output[0])}

def pictures(side):
    """Bricks with sharp joints, cloth and soft light: made here, so that nothing of a game is in a report. RGB from 0 to 1."""
    import numpy as np
    r=np.random.default_rng(5);y,x=np.mgrid[:side,:side];out=[]
    row=y//24;t=r.uniform(.6,1.1,(side//24+2,side//40+3))[row,(x+row%2*20)//40];t=np.where((y%24<2)|((x+row%2*20)%40<2),.35,t);out.append(np.array([.62,.5,.4])*t[...,None]+r.normal(0,.02,(side,side,3)))
    out.append(np.array([.25,.35,.6])*(.75+.25*np.sin(x*np.pi/3)*np.sin(y*np.pi/3))[...,None]+r.normal(0,.015,(side,side,3)))
    out.append(np.dstack([x/side,y/side,1-x/side])*.9+.05)
    # Black, white and almost black side by side: numbers that were cut off while an engine was made would show here.
    dark=np.where(x<side//2,(y/side*.06),1-(y/side*.06))*np.where((x//16+y//16)%2,1,.97);dark[side//3:side//2,side//4:-side//4]=0;dark[side//2:side*2//3,side//4:-side//4]=1;out.append(np.repeat(dark[...,None],3,2))
    return [np.clip(a,0,1).astype(np.float32) for a in out]
def _blocks(d,n=16):
    """The worst square of a difference. A fault in one corner is nothing in a mean."""
    b=d.mean(2);h,w=(max(1,v//n) for v in b.shape);return float(b[:h*n,:w*n].reshape(h,-1,w,b[:h*n,:w*n].shape[1]//w).mean((1,3)).max())
def measure(first,second,sources,runs=7):
    """Two ways to calculate the same pictures. Each takes and gives an array (1, 3, side, side)."""
    import numpy as np
    from statistics import median
    rows=[];spent=[[],[]];shown=[]
    for a in sources:
        x=a.transpose(2,0,1)[None];both=[]
        for i,f in enumerate((first,second)):
            f(x)
            for _ in range(runs):t=time.perf_counter();y=f(x);spent[i].append(time.perf_counter()-t)
            both.append(y)
        good=bool(np.isfinite(both[1]).all());one,two=((np.clip(np.nan_to_num(v),0,1)*255).round() for v in both);d=abs(one-two);rows.append({"finite":good,"mean":round(float(d.mean()),3),"p99":float(np.percentile(d,99)),"max":float(d.max()),"worst_square":round(_blocks(d[0].transpose(1,2,0)),3),"shift_red_green_blue":[round(float(v),3) for v in (two-one).mean((0,2,3))]});shown.append((one,two,d))
    a,b=map(median,spent);return {"pictures":rows,"seconds_fp32":round(a,5),"seconds":round(b,5),"times_faster":round(a/b,2)},shown
def _open(engine,data=None):
    """(engine, facts). The node of chaiNNer exports with free sizes and then allows one: such an engine says -1, and its one size is in its profile."""
    import tensorrt as trt
    if data is None:
        with open(engine,"rb") as f:data=f.read()
    e=trt.Runtime(trt.Logger(trt.Logger.WARNING)).deserialize_cuda_engine(data)
    if e is None:raise ValueError("TensorRT does not load this engine: made for another card or another version, or the file is damaged")
    if e.num_io_tensors!=2:raise ValueError("This engine does not take one picture and give one")
    names=[e.get_tensor_name(i) for i in (0,1)];shape=[int(v) for v in e.get_tensor_shape(names[0])];free=-1 in shape
    if free:
        low,_,high=([int(v) for v in x] for x in e.get_tensor_profile_shape(names[0],0))
        if low!=high:raise ValueError(f"This engine takes sizes from {low[2:]} to {high[2:]}. Only engines of one size are used here")
        shape=low
    if len(shape)!=4 or shape[:2]!=[1,3] or shape[2]!=shape[3]:raise ValueError(f"Expected one square picture of 3 channels, and this engine takes {shape}")
    c=e.create_execution_context()
    if free and not c.set_input_shape(names[0],shape):raise ValueError("The engine refuses its own size")
    made=[int(v) for v in c.get_tensor_shape(names[1])]
    if made[1]!=3 or made[2]%shape[2] or made[2]!=made[3]:raise ValueError(f"The engine gives {made}, which is no enlarged picture")
    kind=[str(e.get_tensor_dtype(n)).rpartition(".")[2] for n in names];return e,c,names,{"side":shape[2],"scale":made[2]//shape[2],"input":shape,"output":made,"numbers_of_input_and_output":kind,"size_was_free":free}
def info(engine):return _open(engine)[3]
def compare(model,engine,out):
    import numpy as np
    import torch
    from PIL import Image
    torch.cuda.init();m=_load(model,"cuda").to(torch.float32);free=lambda:torch.cuda.mem_get_info()[0];torch.cuda.synchronize();before=free()
    def fp32(x):
        with torch.inference_mode():return m(torch.from_numpy(x).cuda()).cpu().numpy()
    e,c,names,facts=_open(engine);side=facts["side"]
    if facts["scale"]!=m.scale:raise ValueError(f"The engine enlarges {facts['scale']} times, and the model {m.scale} times")
    v=pictures(side);before=free();fp32(v[0].transpose(2,0,1)[None]);used=before-free();torch.cuda.empty_cache();before=free()
    kind={"FLOAT":torch.float32,"HALF":torch.float16,"BF16":torch.bfloat16};types=[kind[n] for n in facts["numbers_of_input_and_output"]];given=torch.empty(facts["input"],dtype=types[0],device="cuda");made=torch.empty(facts["output"],dtype=types[1],device="cuda");stream=torch.cuda.current_stream()
    for n,t in zip(names,(given,made)):c.set_tensor_address(n,t.data_ptr())
    def fast(x):
        given.copy_(torch.from_numpy(x).cuda())
        if not c.execute_async_v3(stream.cuda_stream):raise ValueError("TensorRT stopped while it calculated")
        stream.synchronize();return made.float().cpu().numpy()
    fast(v[0].transpose(2,0,1)[None]);small=before-free();r,shown=measure(fp32,fast,v);seen=numbers_seen(e,m,fast,v[0].transpose(2,0,1)[None])
    rows=[np.concatenate([p[0].transpose(1,2,0) for p in (one,two,np.clip(d*32,0,255))],1) for one,two,d in shown];Image.fromarray(np.concatenate(rows,0).astype(np.uint8)).save(out)
    return {**r,**facts,"memory_mib_fp32":used>>20,"memory_mib_beside_the_engine":small>>20,"numbers_seen":seen,"picture":"fp32, engine, difference x32"}
def layers(e):
    """{kind of number: how many outputs of layers}, or None: an engine built without "detailed" only knows the names of its layers."""
    from collections import Counter
    import tensorrt as trt
    try:v=json.loads(e.create_engine_inspector().get_engine_information(trt.LayerInformationFormat.JSON)).get("Layers",[])
    except Exception:return None
    n=Counter(str(o.get("Format/Datatype") or o.get("Datatype")) for x in v if isinstance(x,dict) for o in x.get("Outputs",[]) if o.get("Format/Datatype") or o.get("Datatype"));return dict(n) or None
def likeness(engine,fine,coarse):
    """Which numbers an engine behaves like. All three are mean distances from fp32: the engine, the model with TF32, the model in bf16. fp16 and TF32 have the same 10 bits, so they cannot be told apart."""
    if not coarse or not engine>=0:return "unknown"
    return "bf16" if engine>(max(fine,coarse/64)*coarse)**.5 else "finer than bf16: fp16, TF32 or fp32"
def numbers_seen(e,m,fast,x):
    """What can be known of the numbers of a finished engine. The type of its input and output says nothing about what is between them."""
    import numpy as np
    import torch
    net=torch.backends;was=(net.cuda.matmul.allow_tf32,net.cudnn.allow_tf32);far=lambda a,b:float(np.abs(a-b).mean());out={"layers":layers(e)}
    def one(kind,tf32):
        net.cuda.matmul.allow_tf32=net.cudnn.allow_tf32=tf32;m.to(kind)
        with torch.inference_mode():return m(torch.from_numpy(x).cuda().to(kind)).float().cpu().numpy()
    try:true=one(torch.float32,False);fine=far(one(torch.float32,True),true);coarse=far(one(torch.bfloat16,False),true);mine=far(fast(x),true);out.update(from_fp32={"engine":mine,"pytorch_tf32":fine,"pytorch_bf16":coarse},behaves_like=likeness(mine,fine,coarse))
    except Exception as x_:out.update(behaves_like="unknown",problem=f"{type(x_).__name__}: {x_}"[:200])
    finally:net.cuda.matmul.allow_tf32,net.cudnn.allow_tf32=was;m.to(torch.float32)
    return out

class Way:
    """One way to enlarge, with its stages apart. load: the file. start: gives run(tile) -> (larger tile, seconds of calculating, seconds of carrying it to the card and back)."""
    def __init__(self,load,start):
        t=time.perf_counter();x=load();self.load=time.perf_counter()-t;t=time.perf_counter();self.run=start(x);self.start=time.perf_counter()-t;self.rounds=[];self.tiles=[]
    def warm(self,x):
        t=time.perf_counter();self.run(x);self.first=time.perf_counter()-t;n=0;t=time.perf_counter()
        while n<5 or time.perf_counter()-t<.5:self.run(x);n+=1
    def batch(self,v,side,up,file):
        import numpy as np
        from PIL import Image
        s=dict.fromkeys(("inference","transfer","joining","reduction","saving"),0.);begun=time.perf_counter()
        def net(a):
            y,i,c=self.run(a.transpose(2,0,1)[None].copy());s["inference"]+=i;s["transfer"]+=c;self.tiles.append(i);return y[0].transpose(1,2,0)
        for a in v:
            t=time.perf_counter();had=s["inference"]+s["transfer"];b=tiled(a,side,up,net);now=time.perf_counter();s["joining"]+=now-t-(s["inference"]+s["transfer"]-had);k=up//2;h,w=a.shape[:2];b=(b.reshape(h*2,k,w*2,k,3).mean((1,3)).clip(0,1)*255).round().astype(np.uint8);t=time.perf_counter();s["reduction"]+=t-now;Image.fromarray(b).save(file);s["saving"]+=time.perf_counter()-t
        s["all"]=time.perf_counter()-begun;self.rounds.append(s)
    def told(self,v):
        from statistics import median
        mid={k:median(r[k] for r in self.rounds) for k in self.rounds[0]};pixels=sum(a.shape[0]*a.shape[1] for a in v)
        return {"seconds":{"loading":round(self.load,3),"starting":round(self.start,3),"first_tile":round(self.first,3)},"tile_ms":round(median(self.tiles)*1000,2),"batch_seconds":{k:round(x,3) for k,x in mid.items()},"rounds":[round(r["all"],3) for r in self.rounds],"picture_ms":round(mid["all"]/len(v)*1000,1),"megapixels_per_second":round(pixels/1e6/mid["all"],3)}
def race(ways,v,side,up,file,rounds=3):
    """After warming up, the ways take turns, so that a card that gets warm or changes its clock does so for all."""
    for w in ways.values():w.warm(v[0][:side,:side].transpose(2,0,1)[None].copy())
    for _ in range(rounds):
        for w in ways.values():w.batch(v,side,up,file)
    return {n:w.told(v) for n,w in ways.items()}
def speed(model,engine,folder,numbers):
    from pathlib import Path
    t=time.perf_counter();import torch;first=time.perf_counter()-t;t=time.perf_counter();import tensorrt;second=time.perf_counter()-t
    torch.cuda.init();kind={"fp32":torch.float32,"fp16":torch.float16}[numbers];wait=torch.cuda.synchronize;facts={};types={"FLOAT":torch.float32,"HALF":torch.float16,"BF16":torch.bfloat16}
    def clocked(carry,work,back):
        def run(x):
            a=time.perf_counter();g=carry(x);wait();b=time.perf_counter();y=work(g);wait();c=time.perf_counter();y=back(y);d=time.perf_counter();return y,c-b,b-a+d-c
        return run
    def torch_(m):
        m.to("cuda").to(kind);facts["up"]=m.scale
        def work(g):
            with torch.inference_mode():return m(g)
        wait();return clocked(lambda x:torch.from_numpy(x).cuda().to(kind),work,lambda y:y.float().cpu().numpy())
    def engine_(data):
        e,c,names,f=_open(engine,data);facts.update(side=f["side"],scale=f["scale"],keep=e);given,made=(torch.empty(f[k],dtype=types[n],device="cuda") for k,n in zip(("input","output"),f["numbers_of_input_and_output"]));stream=torch.cuda.current_stream()
        for n,x in zip(names,(given,made)):c.set_tensor_address(n,x.data_ptr())
        def work(_):
            if not c.execute_async_v3(stream.cuda_stream):raise ValueError("TensorRT stopped while it calculated")
            return made
        wait();return clocked(lambda x:given.copy_(torch.from_numpy(x).cuda()),work,lambda y:y.float().cpu().numpy())
    def file():
        with open(engine,"rb") as f:return f.read()
    ways={"tensorrt":Way(file,engine_),"pytorch":Way(lambda:_load(model,"cpu"),torch_)};side=facts["side"]
    if facts["scale"]!=facts["up"]:raise ValueError("The engine and the model do not enlarge by the same factor")
    v=[a for n in (side,2*side) for a in pictures(n)];r=race(ways,v,side,facts["scale"],Path(folder)/"one.png")
    return {"importing":{"pytorch":round(first,3),"tensorrt":round(second,3)},"ways":r,"pytorch_numbers":numbers,"side":side,"overlap":OVERLAP,"pictures":[list(a.shape[:2]) for a in v],"tiles_of_each":[len(cuts(a.shape[0],side))*len(cuts(a.shape[1],side)) for a in v],"card":torch.cuda.get_device_name(0)}
def many(folder,sizes,count,border):
    """Pictures of several sizes in one folder, each another one."""
    import numpy as np
    from pathlib import Path
    from PIL import Image
    border=int(border);out={}
    for n in map(int,sizes.split(",")):
        v=pictures(n)
        for i in range(int(count)):
            a=(np.roll(v[i%len(v)],i*7,(0,1))*255).round().astype(np.uint8);name=f"{n:05}-{i:03}";Image.fromarray(np.pad(a,((border,border),(border,border),(0,0)),"reflect")).save(Path(folder)/(name+".png"),compress_level=1);out[name]=n*n
    return {"pixels":out}

OVERLAP=16;BORDER=16  # chaiNNer cuts with 16 pixels in common; a batch brings 16 mirrored pixels around each picture
def cuts(length,side):
    """Where chaiNNer 0.26.1 ends one tile of a fixed size and begins the next: [(from, to, where its tile begins)]."""
    if length==side:return [(0,side,0)]
    out=[(0,side-OVERLAP,0)]
    while out[-1][1]<length:
        a=out[-1][1];b=a+side-2*OVERLAP;last=b+OVERLAP>=length;out.append((a,length if last else b,length-side if last else a-OVERLAP))
    return out
def tiled(a,side,up,net):
    """A picture (h, w, 3) enlarged in tiles of one size, cut and blended in the places where chaiNNer does it. net: one tile to one larger tile."""
    import numpy as np
    h,w=a.shape[:2];y,x=(max(0,side-v) for v in (h,w));a=np.pad(a,((y//2,y-y//2),(x//2,x-x//2),(0,0)),"reflect");H,W=a.shape[:2];out=np.zeros((H*up,W*up,3),np.float32);weight=np.zeros((H*up,W*up,1),np.float32)
    def part(c,n):
        at=(np.arange(side*up)+.5)/up+c[2];v=np.ones(side*up,np.float32);soft=lambda d:(np.sin(np.clip(d/OVERLAP+.5,0,1)*np.pi-np.pi/2)+1)/2
        if c[0]>0:v=v*soft(at-c[0])
        if c[1]<n:v=v*soft(c[1]-at)
        return v
    for r in cuts(H,side):
        for c in cuts(W,side):
            z=(part(r,H)[:,None]*part(c,W)[None])[...,None].astype(np.float32);where=(slice(r[2]*up,(r[2]+side)*up),slice(c[2]*up,(c[2]+side)*up));out[where]+=net(a[r[2]:r[2]+side,c[2]:c[2]+side])*z;weight[where]+=z
    return (out/weight)[y//2*up:(y//2+h)*up,x//2*up:(x//2+w)*up]
def scene(folder,side):
    import numpy as np
    from pathlib import Path
    from PIL import Image
    side=int(side);v=pictures(2*side+side//3);out={}
    for name,a,h,w in (("bricks",v[0],side+side//2+5,2*side+side//3),("cloth",v[1],side+side//2+5,2*side+side//3),("soft",v[2],side+side//2+5,2*side+side//3),("small",v[0],side//2-9,side//3+3)):
        a=np.pad((a[:h,:w]*255).round().astype(np.uint8),((BORDER,BORDER),(BORDER,BORDER),(0,0)),"reflect");Image.fromarray(a).save(Path(folder)/(name+".png"));out[name]=[w,h]
    return {"pictures":out}
def seams(model,folder,side,device=None):
    """folder/in: the pictures of scene. folder/out: what came back at 2x. folder/fp32 gets the same made here, without the border."""
    import numpy as np
    import torch
    from pathlib import Path
    from PIL import Image
    side=int(side);device=device or ("cuda" if torch.cuda.is_available() else "cpu");m=_load(model,device).to(torch.float32);folder=Path(folder);rows=[];cut=2*BORDER;(folder/"fp32").mkdir(exist_ok=True)
    def net(a):
        with torch.inference_mode():return m(torch.from_numpy(a.transpose(2,0,1)[None].copy()).to(device)).cpu().numpy()[0].transpose(1,2,0).clip(0,1)
    for p in sorted((folder/"in").glob("*.png")):
        a=np.asarray(Image.open(p).convert("RGB")).astype(np.float32)/255;b=tiled(a,side,m.scale,net);k=m.scale//2;h,w=a.shape[:2];b=(b.reshape(h*2,k,w*2,k,3).mean((1,3))*255).round()
        got=np.asarray(Image.open(folder/"out"/p.name).convert("RGB")).astype(np.float32)
        if got.shape!=b.shape:raise ValueError(f"{p.stem}: expected {b.shape[1]} x {b.shape[0]} pixels, and chaiNNer made {got.shape[1]} x {got.shape[0]}")
        rows.append({"picture":p.stem,"tiles":len(cuts(max(h,side),side))*len(cuts(max(w,side),side)),**apart(b[cut:-cut,cut:-cut],got[cut:-cut,cut:-cut])});Image.fromarray(b[cut:-cut,cut:-cut].astype(np.uint8)).save(folder/"fp32"/p.name)
    return {"pictures":rows,"side":side,"overlap":OVERLAP}
def apart(a,b):
    """Two pictures of the same: everywhere, in the worst square, along the outer edge, and the strongest step over a whole line that only the second has."""
    import numpy as np
    d=b-a;e=abs(d);n=8;edge=np.ones(d.shape[:2],bool);edge[n:-n,n:-n]=False;line=max(float(abs(np.diff(d.mean(2),axis=i).mean(1-i)).max()) for i in (0,1))
    return {"mean":round(float(e.mean()),3),"worst_square":round(_blocks(e),3),"outer_edge":round(float(e[edge].mean()),3),"line":round(line,3),"shift_red_green_blue":[round(float(v),3) for v in d.mean((0,1))]}

if __name__=="__main__":
    try:r={"probe":probe,"onnx":onnx,"info":info,"compare":compare,"scene":scene,"seams":seams,"speed":speed,"many":many}[sys.argv[1]](*sys.argv[2:])
    except Exception as e:r={"problem":f"{type(e).__name__}: {e}"[:600]}
    print("\n"+json.dumps(r))
