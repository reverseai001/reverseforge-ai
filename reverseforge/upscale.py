"""Enlarge textures 2 or 4 times, with rules for each kind of texture.

Colors can use a pinned Real-ESRGAN model. Normal maps and data never do: a model for photos invents details that are
wrong there. Needs Pillow and NumPy; the model also needs PyTorch and spandrel.
"""
import json
import os
import re
import tempfile
from pathlib import Path
from . import defects,tiles
from .evidence import is_link
from .largefiles import stream_hash

MAX_OUT=8192
CLASSES={"color":"colors; alpha is enlarged on its own","cutout":"colors with holes such as leaves or fences; the covered area is kept","data":"roughness, height, masks and other values for each channel; one channel of values can be tried with a model that a person names",
         "normal":"normal map with X, Y and Z","normal-xy":"normal map with only X and Y in red and green","ui":"text and symbols"}
WITH_MODEL=("color","cutout")
# Every model that may be used, with its origin, license, purpose and pinned hash. Weights are no part of the program. Before one is loaded, its bytes are checked.
CATALOG=Path(__file__).with_name("texture_models.json");_LIST=json.loads(CATALOG.read_text(encoding="utf-8"))
MODELS={m["id"]:m for m in _LIST["models"] if m["does"]=="upscale"};MAPS={m["id"]:m for m in _LIST["models"] if m["does"]!="upscale"}
def known():return {**MODELS,**MAPS}
for _m in MAPS:assert MAPS[_m]["does"] in ("normal","roughness","height")  # they make a map from a color; they never enlarge
FIRST=("x4plus","x2plus")  # Real-ESRGAN: only where a person names it
DEFAULT=("pbrify-v4","pbrify-span-v4")  # what a setup gets: both CC0-1.0; every other one only by its name
OWN="own-models.json";FOLDERS="model-folders.json"
NETS=("realesrgan","model")  # the two backends that calculate with a model: Real-ESRGAN keeps the name that older plans and receipts have
def backend_of(name):return "realesrgan" if name in FIRST else "model"
def reads(name,kind):
    """Whether a model may get this kind of texture. One made for colors may also be tried on a map with one value for each pixel, never on vectors or on channels that hold different things: _values looks at the pixels."""
    m=MODELS.get(name);return bool(m) and (kind in m["for"] or kind=="data" and "color" in m["for"] and name not in FIRST)

# ---- models

def models_home():return Path(os.environ.get("REVERSEFORGE_MODELS") or Path.home()/"ReverseForge"/"models")

def _listed():
    """Folders with models that the person already had: [{path, files: {id: place in it}}]. Nothing is copied out of them, and every file is still held against its hash before it is loaded."""
    p=models_home()/FOLDERS
    try:
        if not p.is_file() or is_link(p):return []
        d=json.loads(p.read_text(encoding="utf-8"));return [{"path":f["path"],"files":{str(k):str(v) for k,v in f["files"].items() if not Path(v).is_absolute() and ".." not in Path(v).parts}} for f in d["folders"] if isinstance(f["path"],str) and isinstance(f["files"],dict)]
    except (OSError,ValueError,KeyError,TypeError,AttributeError):return []
def _write(name,d):
    at=models_home()/name;at.parent.mkdir(parents=True,exist_ok=True);new=at.with_name(name+".new");new.write_text(json.dumps({"schema_version":1,**d},ensure_ascii=False,indent=1)+"\n",encoding="utf-8",newline="\n");os.replace(new,at)
def at(name):
    """Where the file of a model lies: in the folder of the engine, or in one that the person named."""
    m=known()[name];home=Path(m["at"]) if m.get("at") else models_home()/m["file"]
    if home.is_file() and not is_link(home) and home.stat().st_size==m["size"]:return home
    for f in _listed():
        if name in f["files"] and (p:=Path(f["path"])/f["files"][name]).is_file() and not is_link(p):return p
    return home
MOST_LOOKED=5000
def look_in(folder):
    """The model files of a folder and the ones below it: known ones by their bytes, whatever their name is, and the others by name only. Nothing is changed."""
    top=Path(folder)
    if not top.is_dir() or is_link(top):raise ValueError("Expected a real folder")
    _brought();size={};files={};others=[];n=0
    for k,m in known().items():size.setdefault(m["size"],[]).append((k,m["sha256"]))
    for where,below,names in os.walk(top):
        deep=len(Path(where).relative_to(top).parts);below[:]=sorted(d for d in below if deep<4 and not d.startswith("."))
        for x in sorted(names):
            p=Path(where)/x
            if p.suffix.lower() not in (".pth",".safetensors") or is_link(p):continue
            n+=1
            if n>MOST_LOOKED:raise ValueError("This folder holds too many model files. Choose the one with your upscalers")
            try:b=p.stat().st_size;sha=stream_hash(p)["sha256"] if b in size else None
            except OSError:continue
            hit=next((k for k,s in size.get(b,()) if s==sha),None)
            if hit:files.setdefault(hit,p.relative_to(top).as_posix())
            elif len(others)<50:others.append({"file":p.relative_to(top).as_posix(),"size":b})
    return {"path":str(top.resolve()),"files":files,"others":others}
def _remember(path,files,*,more=False):
    now=_listed();old=next((f["files"] for f in now if f["path"]==path),{})
    if len(now)>=20 and not any(f["path"]==path for f in now):raise ValueError("At most 20 folders")
    _write(FOLDERS,{"folders":[*(f for f in now if f["path"]!=path),{"path":path,"files":{**(old if more else {}),**files}}]})
def folder(path,*,authorized,away=False):
    """Use the models of a folder where they are, or stop using them. No file is copied, moved or removed."""
    if not authorized:raise ValueError("Explicit authorization required")
    now=_listed()
    if away:
        rest=[f for f in now if f["path"]!=str(path)]
        if len(rest)==len(now):raise ValueError("This folder is not in the list")
        _write(FOLDERS,{"folders":rest});return {"status":"left","path":str(path),"note":"The files stay where they are"}
    r=look_in(path)
    if not r["files"]:return {"status":"nothing",**r}
    _remember(r["path"],r["files"]);return {"status":"used",**r}

def _brought():
    """Models that the person brought from their own disk: a list beside the weights, read each time, because a worker and the window are two programs."""
    p=models_home()/OWN;v={}
    try:
        if p.is_file() and not is_link(p):
            d=json.loads(p.read_text(encoding="utf-8"))
            v={m["id"]:{**m,"own":True} for m in d["models"] if isinstance(m.get("at",""),str) and re.fullmatch(r"own-[a-z0-9-]{1,40}",m["id"]) and re.fullmatch(r"[\w .()+-]{1,120}\.(?:pth|safetensors)",m["file"]) and re.fullmatch(r"[0-9a-f]{64}",m["sha256"]) and m["scale"] in (2,4) and set(m["for"])<={"color","cutout","normal","normal-xy"} and all(isinstance(m.get(k),str) for k in ("name","license","author","page","made_for","origin","architecture"))}
    except (OSError,ValueError,KeyError,TypeError):v={}
    for k in [k for k,m in MODELS.items() if m.get("own") and k not in v]:del MODELS[k]
    MODELS.update(v)
_LIKE=(("realistic-rescaler",r"realistic.?rescaler"),("ultrasharp-v2-lite",r"ultrasharp.?v2.?lite"),("ultrasharp-v2",r"ultrasharp.?v2"),("pbrify-span-v4",r"pbrify.?upscaler.?span.?v4"),("pbrify-v4",r"pbrify.?upscaler.?v4"))
def bring(file,*,authorized,license=None,name=None,scale=None,reads=None,stay=False):
    """Take a model file that the person has. One of the list is known by its bytes. Another one gets an entry of this computer, with the license that the person names. The file is copied beside the others and goes nowhere else; with stay it is used where it is, and nothing is copied."""
    if not authorized:raise ValueError("Explicit authorization required")
    import shutil
    p=Path(file)
    if is_link(p) or not p.is_file() or p.suffix.lower() not in (".pth",".safetensors"):raise ValueError("Expected a model file: .pth or .safetensors")
    h=stream_hash(p);home=models_home();home.mkdir(parents=True,exist_ok=True);_brought();m=next((m for m in known().values() if m["sha256"]==h["sha256"]),None)
    def put(to):
        if stay:return
        if (home/to).exists() and stream_hash(home/to)==h:return
        if (home/to).exists():raise ValueError(f"Another file is called {to} there already. Rename yours")
        if shutil.disk_usage(home).free<h["size"]+256*1024*1024:raise ValueError("Not enough free disk space for this model")
        new=home/f".get-{h['sha256'][:16]}";shutil.copyfile(p,new)
        if stream_hash(new)!=h:new.unlink();raise ValueError("The copy differs from the file")
        os.replace(new,home/to)
    if m and stay:_remember(str(p.resolve().parent),{m["id"]:p.name},more=True)
    if m:put(m["file"]);return {"status":"known","id":m["id"],"name":m["name"],"license":m["license"],"page":m["page"],"note":"These are the bytes of the list, so nothing else is needed"}
    if not license or not license.strip() or len(license)>300 or not license.isprintable():raise ValueError("This file is not in the list. Say under which license you have it, with --license (for example \"CC-BY-NC-SA-4.0\", or \"only for myself\")")
    if scale not in (2,4):raise ValueError("This file is not in the list. Say how many times it enlarges, with --scale 2 or 4")
    reads=list(reads or ("color","cutout"))
    if set(reads)-{"color","cutout","normal","normal-xy"}:raise ValueError("A model reads color, cutout, normal or normal-xy")
    like=next((i for i,r in _LIKE if re.search(r,p.stem.lower()) and MODELS[i]["scale"]==scale),None);name=(name or p.stem)[:80];ident="own-"+(re.sub(r"[^a-z0-9]+","-",name.lower()).strip("-")[:30] or "model")+"-"+h["sha256"][:6]
    e={"id":ident,"name":name,"author":"not said","does":"upscale","for":reads,"scale":scale,"architecture":"read from the file","file":p.name,**h,"url":"","license":license.strip(),"page":"","origin":"unclear","made_for":"what the person who brought it says","released":None,**({"stands_for":like} if like else {}),**({"at":str(p.resolve())} if stay else {})}
    put(p.name);_write(OWN,{"models":[*({k:v for k,v in m.items() if k!="own"} for m in list(MODELS.values()) if m.get("own") and m["id"]!=ident),e]});_brought()
    if ident not in MODELS:raise ValueError("The name of this file cannot be used. Use letters, digits, spaces, dots and -")
    return {"status":"added","id":ident,"name":name,"license":e["license"],**({"stands_for":like} if like else {}),"note":"Its bytes are pinned from now on. That it calculates is known only when it is used; it stays on this computer and in no pack"}

def found():
    """IDs of the models that are here. The hash is checked when a model is loaded."""
    out=[];_brought()
    for m in known().values():
        p=at(m["id"])
        try:
            if not is_link(p) and p.is_file() and p.stat().st_size==m["size"]:out.append(m["id"])
        except OSError:pass
    return out

def ready(packages,tools=None):
    """Whether a model for colors can work here: its weights and its packages. Which one is for the plan to say. tools: what capabilities found, in place of looking again."""
    here=found()
    return {"torch","spandrel"}<=set(packages) and any(m in MODELS and "color" in MODELS[m]["for"] for m in (here if tools is None else tools))

def weights(name):
    m=known()[name];p=at(name)
    if is_link(p) or not p.is_file():raise ValueError(f"{m['name']} is not in {models_home()}. Get it with texture-models --download --authorized"+("" if name in DEFAULT else f" --only {name}")+", or bring your own copy with texture-models --import")
    if stream_hash(p)!={"size":m["size"],"sha256":m["sha256"]}:raise ValueError(f"{m['file']} does not have the pinned SHA-256; delete it and download it again")
    return p

def download(*,authorized,only=None,stop=None,out=None,index=0,of=None):
    """Fetch missing models, and texconv on Windows, from their fixed addresses. Only a file with the pinned hash gets its name."""
    if not authorized:raise ValueError("Explicit authorization required")
    from . import toolbox
    home=models_home();home.mkdir(parents=True,exist_ok=True)
    from .dds import TEXCONV,texconv_here
    if only is not None and set(only)-{*known(),"texconv"}:raise ValueError("No model of the list: "+", ".join(sorted(set(only)-{*known(),"texconv"})))
    rows=[m for m in (*known().values(),*(({**TEXCONV,"file":"texconv.exe"},) if os.name=="nt" else ())) if m.get("id","texconv") in (only if only is not None else (*DEFAULT,"texconv")) and not (m.get("id") in found() or "id" not in m and texconv_here())]
    for n,m in enumerate(rows,1):
        say=toolbox.Teller(m.get("id","texconv"),m.get("name","texconv"),index+n,of or index+len(rows),out) if out else toolbox._quiet
        try:toolbox.download(m["url"],m["sha256"],home/m["file"],size=m["size"],say=say,stop=stop or toolbox._never,part=home/f".get-{m['sha256'][:16]}")
        except (ValueError,OSError):say("failed");raise
        say("done")
    return models()

def models():
    """The upscalers, with the four that the owner puts first on top, and apart from them the ones that make a map from a color."""
    have=found();first=_LIST["preferred"]["models"];place=lambda s:first.index(s) if s in first else len(first)
    return {"folder":str(models_home()),"folders":[{"path":f["path"],"models":sorted(f["files"]),"here":Path(f["path"]).is_dir()} for f in _listed()],"list":_LIST["version"],"first":first,"maps_from_color":list(MAPS),"models":[{"id":s,"group":"makes a map" if s in MAPS else "enlarges",**({"first":first.index(s)+1} if s in first else {}),**{k:m[k] for k in ("own","stands_for") if k in m},**{k:m[k] for k in ("does","for","scale","name","architecture","size","sha256","url","license","page","origin","made_for")},"present":s in have,**({"at":str(at(s))} if s in have else {})} for s,m in sorted(known().items(),key=lambda x:(x[0] in MAPS,place(x[0])))],"looked_at_and_left_out":_LIST["looked_at_and_left_out"]}

def match(name,scale):
    """The own scale of a model, if it can produce this scale."""
    if name not in MODELS or type(scale) is not int or scale not in (2,4) or MODELS[name]["scale"]<scale:raise ValueError("No model of the list with this name reaches this scale. texture-models shows each with its own scale")
    return MODELS[name]["scale"]

def _card(torch):
    """Whether the GPU really calculates, and otherwise why not. A listed card can still lack support in this PyTorch."""
    if not torch.cuda.is_available():return False,"PyTorch finds no usable NVIDIA GPU"
    try:
        with torch.inference_mode():
            a=torch.arange(64.).reshape(1,1,8,8);k=torch.ones(1,1,3,3);ok=bool(torch.equal(torch.nn.functional.conv2d(a.cuda(),k.cuda()).cpu(),torch.nn.functional.conv2d(a,k)))
        return (True,None) if ok else (False,"the GPU calculated a wrong result")
    except RuntimeError as e:return False,"PyTorch stopped on the GPU: "+str(e).splitlines()[0][:200]

PRECISIONS=("fp32","fp16","bf16","fast")
def refuse_precision(precision,device,names=()):
    """Before anything is queued or loaded: numbers that the device or one of these models cannot use. Nothing is exchanged for something else."""
    if precision not in PRECISIONS:raise ValueError("precision: "+", ".join(PRECISIONS))
    if precision=="fp32":return
    if device!="gpu":raise ValueError(f"precision={precision} is for the graphics card (device gpu)")
    if precision=="fp16" and (bad:=[n for n in names if str(known().get(n,{}).get("architecture","")).startswith("DAT")]):raise ValueError("fp16 is not for "+", ".join(bad)+": its numbers run over there. Use bf16, or fast, which takes the one that each model was made for. Nothing was started")

class Model:
    """A pinned model of the list in PyTorch, as a backend for tiles.py. One that makes a map from a color texture has the scale 1.

    x4plus can also make a texture twice as large: its result is halved. That was closer to the original than x2plus in
    all checked materials, but takes about 3 to 4 times as long.

    precision: fp32 is exact. fp16 and bf16 are smaller numbers, for which the card has units of its own. fast takes fp16
    where the model was made for it, and bf16 otherwise. None goes back to fp32 by itself: what cannot be used is refused, and numbers that run
    over end the texture with that reason. about["precision"] says what was really used."""
    def __init__(self,name,scale,*,device="auto",precision="fp32"):
        m=known().get(name)
        if m and m["does"]!="upscale" and scale!=1:raise ValueError("This model makes a map of the same size")
        native=1 if m and m["does"]!="upscale" else match(name,scale);path=weights(name)
        try:
            import torch
            from spandrel import ImageModelDescriptor,ModelLoader
        except ImportError:raise ValueError("The model needs PyTorch and spandrel; see docs/TEXTURE_UPSCALE.md") from None
        gpu,why=_card(torch)
        # Never the processor instead of a GPU that somebody asked for.
        if device=="gpu" and not gpu:raise ValueError("The GPU was asked for, but cannot be used: "+why)
        self.note=None if gpu or device=="cpu" else why
        self.torch=torch;self.scale=scale;self.shrink=native//scale;self.device="cuda" if gpu and device!="cpu" else "cpu"
        if precision not in PRECISIONS:raise ValueError("precision: "+", ".join(PRECISIONS))
        if precision=="fp16" and self.device=="cpu":raise ValueError("fp16 needs a GPU")
        # weights_only: the file is data and cannot run code while it is read.
        import typing
        if path.suffix==".safetensors":
            from safetensors.torch import load_file
            state=load_file(str(path))
        else:
            with torch.serialization.safe_globals([typing.OrderedDict]):state=torch.load(path,map_location="cpu",weights_only=True)  # an older file names the ordered dictionary this way; it is nothing but a dictionary
        for k in ("params_ema","params","state_dict"):
            if isinstance(state,dict) and isinstance(state.get(k),dict):state=state[k];break
        m=ModelLoader().load_from_state_dict(state)
        half=name in FIRST or m.supports_half;brain=name in FIRST or m.supports_bfloat16
        if precision=="fp16" and not half or precision=="bf16" and not brain:raise ValueError("This model cannot use "+precision+". Use fp32, or fast, which takes the one that it can")
        if precision=="fast":
            if self.device=="cpu" or not (half or brain):raise ValueError("precision=fast is for a graphics card and a model that can use fp16 or bf16. Use fp32")
            precision="fp16" if half else "bf16"
        if precision=="bf16" and self.device=="cuda" and not torch.cuda.is_bf16_supported():raise ValueError("This card has no bf16. Use fp32")
        self.type=torch.float16 if precision=="fp16" else torch.float32;self.mixed=precision=="bf16"
        if not isinstance(m,ImageModelDescriptor) or m.scale!=native or (m.input_channels,m.output_channels)!=(3,3):raise ValueError("The file holds another kind of model")
        m.to(self.device,self.type).eval();self.backend=backend_of(name);self.reads=tuple(known()[name]["for"])
        self.net=m.model if name in FIRST else m  # the description of a model also fills up a piece that is smaller than it can read
        if self.mixed:self._last(torch)
        self.about={"model":known()[name]["name"],"id":name,"license":known()[name]["license"],"halved":native!=scale,"native_scale":native,"reduced_by":f"mean of {native//scale} x {native//scale} pixels" if native!=scale else None,"weights_sha256":known()[name]["sha256"],"torch":torch.__version__,"device":self.device,"precision":precision,"gpu":torch.cuda.get_device_name(0) if self.device=="cuda" else None}
    def _last(self,torch):
        """bf16 has only 8 bits for a number, as many as a picture has. So the weights stay fp32, and the last layer, which writes the picture, calculates in fp32."""
        net=self.net if isinstance(self.net,torch.nn.Module) else self.net.model;layer=[x for x in net.modules() if isinstance(x,torch.nn.Conv2d)]
        if not layer:return
        layer=layer[-1];before=layer.forward;kind=self.device
        def forward(x):
            with torch.autocast(kind,enabled=False):return before(x.float())
        layer.forward=forward
    def _run(self,patches):
        torch=self.torch;x=torch.from_numpy(patches).to(self.device).permute(0,3,1,2).to(self.type)/255
        with torch.autocast(self.device,torch.bfloat16,enabled=self.mixed):return self.net(x).float()
    def infer(self,patches):
        torch=self.torch;lost=False
        try:
            with torch.inference_mode():
                y=self._run(patches);good=bool(torch.isfinite(y).all())
                if not good:raise ValueError(f"The model returned invalid numbers (NaN or infinite) with {self.about['precision']}. Nothing was written"+("; choose precision fp32 for this texture" if self.about["precision"]!="fp32" else ""))
                y=y.clamp(0,1)
                if self.shrink>1:y=torch.nn.functional.avg_pool2d(y,self.shrink)
                return (y*255).round().to(torch.uint8).permute(0,2,3,1).contiguous().cpu().numpy()
        except torch.OutOfMemoryError:lost=True
        except RuntimeError as e:
            if not re.search("out of memory|not enough memory|can't allocate memory",str(e)):raise ValueError("PyTorch stopped: "+str(e)[:300]) from None
            lost=True
        # Outside of the handler, so that the error no longer holds the tensors.
        if lost:
            y=None
            if self.device=="cuda":torch.cuda.empty_cache()
            raise tiles.OutOfMemory
    def free(self):
        if self.device=="cpu":return None
        c=self.torch.cuda;return c.mem_get_info()[0]+c.memory_reserved()-c.memory_allocated()
    def cost(self,side):
        """Peak of one patch beyond the model itself."""
        import numpy as np
        c=self.torch.cuda;blank=np.zeros((1,side,side,3),np.uint8);self.infer(blank);c.reset_peak_memory_stats();before=c.memory_allocated();self.infer(blank);return c.max_memory_allocated()-before
    def again(self):
        """Count the memory of the card from here, for a comparison of methods."""
        if self.device!="cpu":
            from .usage import card_again
            card_again(self.torch)
    def peak(self):return None if self.device=="cpu" else self.torch.cuda.max_memory_reserved()

def maker(r):
    """Who really made a texture, in one shape for logs, receipts, queues and manifests. r: backend, model, class and scale. The backend "lanczos" is an old word for everything without a model; for most maps the calculation is another one, so nobody should show that word."""
    ai=r["backend"]!="lanczos";ident=(r.get("model") or "x4plus") if ai else None;k=r.get("class")
    return {"ai":ai,"model":ident,"name":known().get(ident,{}).get("name",ident) if ai else "another format, the same pixels" if r.get("scale")==1 else "calculation without AI: "+("vectors" if k in ("normal","normal-xy") else "bicubic, each channel" if k=="data" else "Lanczos"),**({"program":r["by"]} if r.get("by") else {})}

# ---- which kind of texture

_NAMES={"normal":{"n","nrm","norm","normal","normals","nmap","nml","normalmap"},"color":{"albedo","diffuse","diff","dif","d","basecolor","base","color","colour","col"},
        "data":{"rough","roughness","metal","metallic","metalness","ao","occlusion","height","disp","displacement","gloss","mask","orm","rma","arm","specular","spec"},"ui":{"ui","hud","icon","icons","font","logo","cursor"}}

def suggest(path,mark=False,name=None,facts=False):
    """A suggestion for the kind of a texture, only if its name and its pixels agree. Everything else is for a person to decide. name: read this one in its place. facts: also what the pixels alone say: vectors, and alike, how much the channels move together from -1 to 1 (None for a gray or a flat picture)."""
    import numpy as np
    from . import texture_names,texture_same
    from .textureforge import _read
    image,meta=_read(path);a=np.asarray(image.convert("RGBA")).reshape(-1,4);a=a[::max(1,len(a)//65536)];v=a[:,:3]/127.5-1;length=np.sqrt((v**2).sum(1));spread=(a[:,:3].max(1).astype(int)-a[:,:3].min(1)).max()
    full=float((abs(length-1)<0.1).mean())>0.9 and float((v[:,2]>0).mean())>0.95
    flat=a[:,2].min()==a[:,2].max() and int(a[0,2]) in (0,255) and float((v[:,0]**2+v[:,1]**2<=1.05).mean())>0.99 and abs(v[:,:2].mean(0)).max()<0.25
    words=[w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+",Path(name or path).stem)];end=texture_names.part(name or path)
    named=[k for k,s in _NAMES.items() if any(w in s and (len(w)>1 or i==len(words)-1) for i,w in enumerate(words))];kind=None
    # The end of a name says what the map is, whatever the thing before is called: metal_plate_diffuse is a color.
    if end["map"] and (end["tail"] not in texture_names.WEAK or len(end["tail"])==1 or len(named)>1) and "ui" not in named:named=[{"color":"color","emissive":"color","normal":"normal"}.get(end["map"],"data")]
    elif named==["data"] and int(spread)>2 and set(words)&_NAMES["data"]<={"metal","arm"}:named=[]  # a colored picture of something made of metal
    if len(named)!=1:why="the name does not say what it is" if not named else "the name fits several kinds"
    elif named==["normal"]:
        kind="normal" if full else "normal-xy" if flat else None;why="name and vectors agree" if kind else "named like a normal map, but the pixels are not unit vectors"
    elif full or flat:why="the pixels look like a normal map, the name does not"
    else:
        kind=named[0];why="by name"
        if kind=="color" and meta["transparent_pixels"] and float(((a[:,3]<=8)|(a[:,3]>=247)).mean())>0.98:kind="cutout";why="by name; alpha is almost only on or off"
    return {"class":kind,"reason":why,"width":image.width,"height":image.height,"alpha":meta["transparent_pixels"],"gray":int(spread)<=(GRAY if meta["format"]=="DDS" else 2),**({"mark":texture_same.mark(image)} if mark else {}),**({"vectors":bool(full or flat),"alike":_alike(a,spread)} if facts else {})}

def _alike(a,spread):
    """The weakest of the three agreements between two channels. Light and shade move all channels of a color at once; packed values are each their own picture."""
    import numpy as np
    v=a[:,:3].astype(np.float32)
    if int(spread)<=GRAY or (v.std(0)<2).any():return None
    c=np.corrcoef(v.T);return round(float(min(c[0,1],c[1,2],c[0,2])),3)

def classify(folder,*,authorized):
    """Every texture of a folder: its class, which says how it is made, and three answers that do not depend on each other: what it shows, which map it is and what it is made of. Maps of one material stand together."""
    from . import texture_kinds
    from .largefiles import inventory
    from .texture_batch import EXT
    inv=inventory(folder,authorized=authorized,extensions=EXT);rows=[]
    for f in inv["files"]:
        try:r=suggest(Path(folder)/f["path"])
        except (ValueError,OSError,SyntaxError,NotImplementedError) as e:r={"class":None,"reason":str(e)[:200]}
        rows.append({"path":f["path"],**r})
    for r,x in zip(rows,texture_kinds.apart(rows)):r.update(x)
    together={}
    for r in rows:together.setdefault(r["material"],[]).append(r["path"])
    return {"partial":inv["partial"],"classes":CLASSES,"files":rows,"materials":[{"material":k,"maps":len(v),"files":v} for k,v in together.items()],"undecided":sum(r["class"] is None for r in rows),"scope":"Suggestions from names and pixels. Files without a class need your decision."}

# ---- pixels

def _resize(a,k,edges,method):
    """Enlarge float channels without a model. A border avoids seams on textures that repeat."""
    import numpy as np
    from PIL import Image
    b=8;big=tiles.extend(a,b,b,edges);h,w=big.shape[:2]
    out=[np.asarray(Image.fromarray(big[...,c].astype(np.float32)).resize((w*k,h*k),getattr(Image.Resampling,method))) for c in range(a.shape[2])]
    return np.stack(out,2)[b*k:-b*k,b*k:-b*k]
def _bytes(a):
    import numpy as np
    return np.clip(np.rint(a),0,255).astype(np.uint8)
def _shrink(a,k):
    h,w=a.shape[:2];return a.reshape(h//k,k,w//k,k,-1).mean((1,3))

def _fill(rgb,alpha):
    """Give invisible pixels the colors of their visible neighbors, so that enlarging draws no dark borders around holes."""
    import numpy as np
    from PIL import Image
    if not alpha.any() or alpha.all():return rgb
    seen=(alpha>0).astype(np.float32);planes=[Image.fromarray(x) for x in (*np.moveaxis(rgb*seen[...,None],-1,0),seen)];size=full=planes[0].size;out=np.zeros(rgb.shape,np.float32);empty=np.ones(alpha.shape,bool)
    # Averages of visible pixels only, over larger and larger areas, until every pixel has one.
    while empty.any():
        size=tuple(max(1,x//2) for x in size);planes=[x.resize(size,Image.Resampling.BOX) for x in planes];r,g,b,n=(np.asarray(x) for x in planes);mean=np.dstack([r,g,b])/np.maximum(n,1e-9)[...,None]
        near=[np.asarray(Image.fromarray(x).resize(full,Image.Resampling.NEAREST)) for x in (*np.moveaxis(mean,-1,0),n)];new=empty&(near[3]>0);out[new]=np.dstack(near[:3])[new];empty&=~new
        if size==(1,1):break
    return np.where((alpha>0)[...,None],rgb,_bytes(out))

def _tones(out,source,k,edges):
    """Bring back the colors of the source, averaged over areas of 8 pixels. The model alone makes many textures more colorful and darker."""
    import numpy as np
    from PIL import Image
    h,w=source.shape[:2];b=16;d=tiles.extend(source-_shrink(out.astype(np.float32),k),b,b+7,edges);H,W=(h+2*b+7)//8,(w+2*b+7)//8;low=[]
    for c in range(3):
        x=Image.fromarray(d[:H*8,:W*8,c].astype(np.float32)).resize((W,H),Image.Resampling.BOX).resize((W*8*k,H*8*k),Image.Resampling.BICUBIC);low.append(np.asarray(x)[b*k:(b+h)*k,b*k:(b+w)*k])
    return _bytes(out+np.stack(low,2))

def _cover(alpha,share):
    """Move the edge of alpha so that about the same share of pixels reaches 128 as before. What is solid stays solid, and what is empty stays empty."""
    import numpy as np
    if not 0<share<1:return alpha
    edge=float(np.quantile(alpha,1-share,method="higher"));above=alpha[alpha>edge];options=[edge]+([float(above.min())] if above.size else [])
    # With few different values an exact share is impossible; take the nearer one.
    edge=max(1,min(options,key=lambda e:abs(float((alpha>=e).mean())-share)))
    if edge<=128:return alpha*(128/edge)
    if edge>=250:return alpha  # nothing but solid pixels is left above it
    return np.where(alpha<edge,alpha*(128/edge),128+(alpha-edge)*(127/(255-edge)))  # one factor for all would make solid pixels translucent

def _vectors(a,xy):
    """Unit vectors from bytes. Pixels without a direction become straight up."""
    import numpy as np
    v=a[...,:3].astype(np.float32)/127.5-1
    if xy:v[...,2]=np.sqrt(np.clip(1-v[...,0]**2-v[...,1]**2,0,1))
    n=np.sqrt((v**2).sum(-1,keepdims=True));none=n[...,0]<0.02;v=v/np.maximum(n,1e-6);v[none]=(0,0,1);return v,int(none.sum())

def check(kind,scale,backend,edges,format="png",model=None,**dds):
    if kind not in CLASSES:raise ValueError("Choose what the texture is: "+", ".join(CLASSES))
    if type(scale) is not int or scale not in (1,2,4):raise ValueError("Use scale 1, 2 or 4")
    if scale==1 and (format=="png" or backend in NETS):raise ValueError("Scale 1 only converts to a DDS format, without the model")
    if format!="png":
        from .dds import check as check_dds
        check_dds(kind,format,**dds)
    if edges not in ("mirror","wrap"):raise ValueError("Edges: mirror, or wrap for textures that repeat")
    if backend not in ("lanczos",*NETS):raise ValueError("Backend: lanczos, realesrgan, or model for another one of the list")
    if backend in NETS:
        if model is None and backend=="model":raise ValueError("Say which model of the list (texture-models)")
        if model is not None and (model not in MODELS or backend_of(model)!=backend):raise ValueError("This model is not in the list, or belongs to another backend: realesrgan for x4plus and x2plus, model for the others")
        if not (kind in WITH_MODEL if model is None else reads(model,kind)):raise ValueError("The model is only for "+" and ".join(WITH_MODEL if model is None else MODELS[model]["for"])+" textures. It would invent wrong values in "+kind)

def enlarge(image,*,kind,scale,edges="mirror",tones="source",model=None,limit=None,parts=None,tick=lambda done,total:None):
    """Enlarge a Pillow image in RGB or RGBA. Returns the image and measurements. parts is a folder that keeps finished strips. tones="model" leaves the colors as the model makes them."""
    import numpy as np
    from PIL import Image
    k=scale
    if k==1:return image,{}
    check(kind,k,getattr(model,"backend","realesrgan") if model else "lanczos",edges,model=model.about.get("id") if model and hasattr(model,"backend") else None)
    if max(image.size)*k>MAX_OUT:raise ValueError(f"The result would be larger than {MAX_OUT} pixels")
    a=np.asarray(image)
    if hasattr(model,"fit"):model.fit(a,kind)
    has=a.shape[2]==4;rgb,alpha=a[...,:3],a[...,3:].astype(np.float32);facts={}
    if kind in ("normal","normal-xy"):
        xy=kind=="normal-xy";v,none=_vectors(a,xy)
        if model:big,_=_vectors(_with_model(np.dstack([_bytes((v[...,:2]+1)*127.5),np.zeros(v.shape[:2],np.uint8)]),model,limit,edges,parts,tick),True)  # these models read and write X and Y, with an empty blue
        else:big,_=_vectors((_resize(v,k,edges,"BICUBIC")+1)*127.5,False)
        out=_bytes((big+1)*127.5)
        if xy:out[...,2:]=_bytes(_resize(a[...,2:3].astype(np.float32),k,edges,"BICUBIC"))
        s=_shrink(big,k);s/=np.maximum(np.sqrt((s**2).sum(-1,keepdims=True)),1e-6);angle=np.degrees(np.arccos(np.clip((s*v).sum(-1),-1,1)));facts={"angle_after_shrinking_degrees":{"mean":round(float(angle.mean()),3),"max":round(float(angle.max()),3)},"pixels_without_direction":none}
    elif kind=="data" and model and getattr(model,"ai",True):out,facts=_values(rgb,model,limit,edges,parts,tick)
    else:
        source=_fill(rgb,a[...,3]) if kind=="cutout" and has else rgb
        if model:out=_with_model(source,model,limit,edges,parts,tick)
        else:out=_bytes(_resize(source.astype(np.float32),k,edges,"BICUBIC" if kind=="data" else "LANCZOS"))
        off=lambda:round(float(abs(_shrink(out.astype(np.float32),k)-source).mean()),3);facts={"mean_difference_after_shrinking":off()}
        if model and tones=="source":out=_tones(out,source,k,edges);facts={"mean_difference_after_shrinking":off(),"before_tones":facts["mean_difference_after_shrinking"]}
    if has:
        b=given.astype(np.float32) if (given:=getattr(model,"alpha",None)) is not None else _resize(alpha,k,edges,"BICUBIC" if kind=="data" else "LANCZOS")
        if kind=="cutout":
            share=float((alpha>=128).mean())
            b=_cover(b,share)
            facts["covered_area"]={"before":round(share,4),"after":round(float((_bytes(b)>=128).mean()),4)}
        elif alpha.min()!=alpha.max():facts["alpha_difference_after_shrinking"]=round(float(abs(_shrink(_bytes(b).astype(np.float32),k)-alpha).mean()),3)
        out=np.dstack([out,_bytes(b)])
    # Without a model the rules above were measured to leave no defect, except where holes cannot be kept (docs/BENCHMARK.md).
    if model or kind=="cutout":facts["defects"]=defects.look(a,out,kind)
    return Image.fromarray(out),facts

GRAY=4  # blocks keep green finer than red and blue, so a gray map has a slight tint after BC1 or BC3: at most 4 in 406 maps of Poly Haven, while the least colored of 99 color textures there has 8
MOST_DRIFT=2.0  # of 255, after the steps below. In 27 measured cases (three models, maps of Poly Haven) the worst was 1.3, and the exact method without them 0.4 to 4.9
def _values(rgb,model,limit,edges,parts,tick):
    """An experiment that a person asked for: one value for each pixel (roughness, occlusion, height, metalness) through a model made for colors.
    The model adds only what is finer than a pixel of the map. Three times the difference from the map is put back, so each pixel keeps its value as the mean of the new ones, and no new pixel leaves the range that the map has around it. What still moved is refused, and the original stays."""
    import numpy as np
    from PIL import Image,ImageFilter
    k=model.scale;spread=int((rgb.max(2).astype(int)-rgb.min(2)).max())
    if spread>GRAY:raise ValueError("The channels of this map hold different values. A model for pictures would mix them, so the original stays")
    plane=rgb[...,1];low,high=int(plane.min()),int(plane.max());h,w=plane.shape
    if low==high:return np.full((h*k,w*k,3),low,np.uint8),{"mean_difference_after_shrinking":0.0,"values":{"flat":True}}
    small=lambda x:_shrink(x[...,None].astype(np.float32),k)[...,0];b=2;around=Image.fromarray(tiles.extend(plane[...,None],b,b,edges)[...,0]);least,most=(np.repeat(np.repeat(np.asarray(around.filter(f(2*b+1)))[b:b+h,b:b+w],k,0),k,1) for f in (ImageFilter.MinFilter,ImageFilter.MaxFilter))
    x=made=_with_model(np.dstack([plane]*3),model,limit,edges,parts,tick).astype(np.float32).mean(2)
    for _ in range(3):x=np.clip(x+_resize((plane-small(x))[...,None].astype(np.float32),k,edges,"BICUBIC")[...,0],least,most)
    out=_bytes(x);off=abs(small(out)-plane);drift=round(float(off.mean()),3)
    facts={"mean_difference_after_shrinking":drift,"values":{"range":[low,high],"range_after":[int(out.min()),int(out.max())],"mean":[round(float(plane.mean()),2),round(float(out.mean()),2)],"largest_difference":round(float(off.max()),1),"model_alone":round(float(abs(small(made)-plane).mean()),3)}}
    if drift>MOST_DRIFT:raise ValueError(f"The model moved the values of this map by {drift} of 255 on the average, more than {MOST_DRIFT}. The original stays")
    return np.dstack([out]*3),facts

def _with_model(source,model,limit,edges,parts,tick):
    import numpy as np
    if (ready:=getattr(model,"picture",None)) is not None:return ready  # another program made it from this texture (chainner.Given)
    h,w=source.shape[:2];k=model.scale;out=np.empty((h*k,w*k,3),np.uint8);y=0
    if parts is not None:
        parts.mkdir(exist_ok=True)
        for p in sorted(parts.glob("*.npy")):
            try:first,end=map(int,p.stem.split("-"));b=np.load(p,allow_pickle=False)
            except (ValueError,OSError,EOFError):break
            if first!=y or not y<end<=h or b.shape!=((end-first)*k,w*k,3) or b.dtype!=np.uint8:break
            out[first*k:end*k]=b;y=end
    for first,end,rows in tiles.strips(source,model,limit,edges=edges,start=y):
        out[first*k:end*k]=rows
        if parts is not None:
            # os.replace makes a strip appear only when it is complete.
            with (parts/"new").open("wb") as f:np.save(f,rows,allow_pickle=False)
            os.replace(parts/"new",parts/f"{first:05d}-{end:05d}.npy")
        tick(end,h)
    return out

def enlarge_file(source,folder,*,kind,scale,edges="mirror",tones="source",model=None,limit=None,parts=None,tick=lambda done,total:None,format="png",mips=True,**dds):
    """Read a texture, enlarge it, and write image.png or image.dds and receipt.json into a new folder."""
    from . import __version__
    from .textureforge import _pillow,_read
    import numpy
    from PIL import Image
    image,meta=_read(source)
    if meta["embedded_icc"]:raise ValueError("The file has a color profile. Convert it to plain sRGB first")
    out,facts=enlarge(image,kind=kind,scale=scale,edges=edges,tones=tones,model=model,limit=limit,parts=parts,tick=tick);folder=Path(folder);folder.mkdir(parents=True);name="image.png" if format=="png" else "image.dds";extra={}
    if format!="png":
        from .dds import write
        extra={"dds":write(out,folder/name,kind=kind,format=format,mips=mips,**dds)}
    else:
        out.save(folder/name,format="PNG")
        with Image.open(folder/name) as again:same= again.size==(image.width*scale,image.height*scale) and again.tobytes()==out.tobytes()
        if not same:raise ValueError("The written image differs from the result")
    r={"schema_version":1,"kind":"texture-upscale","engine":__version__,"input":meta,"class":kind,"scale":scale,"native_scale":getattr(model,"about",{}).get("native_scale",scale) if model else None,"edges":edges,"backend":getattr(model,"backend","realesrgan") if model else "lanczos","made_by":maker({"backend":"model" if model and getattr(model,"ai",True) else "lanczos","model":getattr(model,"about",{}).get("id"),"class":kind,"scale":scale}),"tones":tones if model else None,"runtime":{**(model.about if model else {"device":"cpu"}),"pillow":_pillow()[1],"numpy":numpy.__version__},"memory":{**limit.state(),"peak_bytes":model.peak()} if model and limit else None,"measured":facts,**extra,"output":{"file":name,"width":out.width,"height":out.height,**stream_hash(folder/name)}}
    (folder/"receipt.json").write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8",newline="\n");return r
