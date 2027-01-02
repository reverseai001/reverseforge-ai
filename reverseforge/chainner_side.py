"""What has to run inside the Python of chaiNNer, where PyTorch, ONNX and TensorRT are. chainner.py starts it with -I and reads one line of JSON.

    python -I chainner_side.py probe
    python -I chainner_side.py onnx MODEL OUT.onnx SIDE        a model for pictures of one size
    python -I chainner_side.py compare MODEL ENGINE SIDE OUT   the engine against the same model in fp32: picture, time and memory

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
    torch.onnx.export(Net(),(torch.rand(1,m.input_channels,side,side),),out,opset_version=17,input_names=["input"],output_names=["output"],do_constant_folding=True)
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
    return [np.clip(a,0,1).astype(np.float32) for a in out]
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
        good=bool(np.isfinite(both[1]).all());one,two=((np.clip(np.nan_to_num(v),0,1)*255).round() for v in both);d=abs(one-two);rows.append({"finite":good,"mean":round(float(d.mean()),3),"p99":float(np.percentile(d,99)),"max":float(d.max()),"shift_red_green_blue":[round(float(v),3) for v in (two-one).mean((0,2,3))]});shown.append((one,two,d))
    a,b=map(median,spent);return {"pictures":rows,"seconds_fp32":round(a,5),"seconds":round(b,5),"times_faster":round(a/b,2)},shown
def compare(model,engine,side,out):
    import numpy as np
    import tensorrt as trt
    import torch
    from PIL import Image
    side=int(side);m=_load(model,"cuda").to(torch.float32);free=lambda:torch.cuda.mem_get_info()[0];torch.cuda.synchronize();before=free()
    def fp32(x):
        with torch.inference_mode():return m(torch.from_numpy(x).cuda()).cpu().numpy()
    v=pictures(side);fp32(v[0].transpose(2,0,1)[None]);used=before-free()
    del_=lambda:torch.cuda.empty_cache();del_();before=free();runtime=trt.Runtime(trt.Logger(trt.Logger.WARNING))
    with open(engine,"rb") as f:e=runtime.deserialize_cuda_engine(f.read())
    if e is None:raise ValueError("TensorRT does not load this engine: made for another card or version")
    c=e.create_execution_context();names=[e.get_tensor_name(i) for i in (0,1)];kind={trt.DataType.FLOAT:torch.float32,trt.DataType.HALF:torch.float16,**({trt.DataType.BF16:torch.bfloat16} if hasattr(trt.DataType,"BF16") else {})};types=[kind[e.get_tensor_dtype(n)] for n in names];given=torch.empty(tuple(e.get_tensor_shape(names[0])),dtype=types[0],device="cuda");made=torch.empty(tuple(e.get_tensor_shape(names[1])),dtype=types[1],device="cuda");stream=torch.cuda.current_stream()
    for n,t in zip(names,(given,made)):c.set_tensor_address(n,t.data_ptr())
    def fast(x):
        given.copy_(torch.from_numpy(x).cuda())
        if not c.execute_async_v3(stream.cuda_stream):raise ValueError("TensorRT stopped while it calculated")
        stream.synchronize();return made.float().cpu().numpy()
    fast(v[0].transpose(2,0,1)[None]);small=before-free();r,shown=measure(fp32,fast,v)
    rows=[np.concatenate([p[0].transpose(1,2,0) for p in (one,two,np.clip(d*32,0,255))],1) for one,two,d in shown];Image.fromarray(np.concatenate(rows,0).astype(np.uint8)).save(out)
    return {**r,"memory_mib_fp32":used>>20,"memory_mib":small>>20,"picture":"fp32, engine, difference x32"}

if __name__=="__main__":
    try:r={"probe":probe,"onnx":onnx,"compare":compare}[sys.argv[1]](*sys.argv[2:])
    except Exception as e:r={"problem":f"{type(e).__name__}: {e}"[:600]}
    print("\n"+json.dumps(r))
