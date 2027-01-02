"""A model that looks at a texture and says what it is made of. Optional, the weakest word of all, and silent when it is not sure.

    download(authorized=True)     SigLIP 2 base (Google, Apache-2.0), 1.5 GB, from its fixed address on Hugging Face
    look(root, set)               {path: {"stuff": (value, share)}} for the color textures of a folder

Measured on 164 public textures whose makers named the material (benchmarks/results/material-eyes-1.json, docs/BENCHMARK.md, 40), also small and stored as in an old
game. Above the limit here, of two makers, 92 and 96 of 100 answers were right, for about a third of the textures. That held for stone and wood. Metal and ground were often
wrong and of fabric there were too few, so those answers are not given. Nothing is sent: the model runs on this computer."""
from pathlib import Path
from . import texture_sets as sets
from .evidence import is_link
from .largefiles import stream_hash

REPO="google/siglip2-base-patch16-224";REV="75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2";LICENSE="Apache-2.0"
FILES={"config.json":(253,"fe8b5fe6d5734360678fd71c11c21e1ea3364bd8598d34295d9206335973ffd7"),
    "model.safetensors":(1500800904,"612923381c76ec5a9bed335d1c48827e3f2e506ac31b044b63b2031fadee6a0b"),
    "preprocessor_config.json":(394,"9b36b57ebaf20f09bf4c22100ccc21877ea6bfe5aead0c00c59f8af8ccefacfc"),
    "special_tokens_map.json":(636,"baec30ea10906f16adb8c18af7a34023002c1746542612b8b41c9f09e1351351"),
    "tokenizer.json":(34363039,"cb9140fae3ac5122c972d37adf83e1248471a38147ad76f8215c8872c6fd8322"),
    "tokenizer.model":(4241003,"61a7b147390c64585d6c3543dd6fc636906c9af3865a5548f27f31aee1d4c8e2"),
    "tokenizer_config.json":(47164,"14afe629fe4959b9e0d51e1852b8d9f7ad074f90a1a7125a4fcdd17f06e78fc8")}
# The sentences that were measured. A picture of something else than a surface gets its own, so that a face does not become a stone.
SAY={"stone":("stone","rock","bricks","concrete","plaster wall","stone tiles","marble","asphalt","roof tiles"),"ground":("grass","sand","soil","snow","mud","gravel ground","fallen leaves on the ground"),"wood":("wood planks","tree bark","wood grain","wooden floor"),"fabric":("fabric","leather","carpet","knitted cloth"),"metal":("metal","rusty metal","metal plate","brushed steel")}
ELSE=("a human face","clothes and armor of a game character laid flat","text and icons of a menu","a cloudy sky","an animal")
ANSWERS=("stone","wood");SURE=.025  # how much nearer the best sentence is than the best of another material
def place():
    from .upscale import models_home
    return models_home()/"siglip2-base"
def here():return all((p:=place()/n).is_file() and not is_link(p) and p.stat().st_size==z for n,(z,_) in FILES.items())
def download(*,authorized,stop=None):
    if not authorized:raise ValueError("Explicit authorization required")
    from . import toolbox
    at=place();at.mkdir(parents=True,exist_ok=True)
    for n,(size,sha) in FILES.items():
        if not ((at/n).is_file() and (at/n).stat().st_size==size):toolbox.download(f"https://huggingface.co/{REPO}/resolve/{REV}/{n}",sha,at/n,size=size,say=toolbox._quiet,stop=stop or toolbox._never,part=at/f".get-{sha[:16]}")
    return {"folder":str(at),"license":LICENSE,"bytes":sum(z for z,_ in FILES.values())}
class Eye:
    def __init__(self):
        if not here():raise ValueError("The model that looks is not on this computer: texture-kinds eye --authorized gets it (1.5 GB, Apache-2.0)")
        for n,(size,sha) in FILES.items():
            if stream_hash(place()/n)!={"size":size,"sha256":sha}:raise ValueError(f"{n} does not have the pinned SHA-256; delete it and get it again")
        try:
            import torch
            from transformers import AutoImageProcessor,AutoModel,AutoTokenizer
        except ImportError:raise ValueError("Looking needs PyTorch and transformers: pip install -e \".[eyes]\" in the environment that has PyTorch") from None
        o={"local_files_only":True,"trust_remote_code":False};self.torch=torch;self.net=AutoModel.from_pretrained(place(),use_safetensors=True,**o).eval();self.eyes=AutoImageProcessor.from_pretrained(place(),**o);words=AutoTokenizer.from_pretrained(place(),**o);self.names=[];rows=[]
        for k,v in (*SAY.items(),(None,ELSE)):
            self.names+=[k]*len(v);rows+=[f"a seamless texture of {w}" if k else w for w in v]
        with torch.inference_mode():self.words=self._unit(self.net.get_text_features(**words(rows,padding="max_length",max_length=64,return_tensors="pt")))
    def _unit(self,x):return x/x.norm(dim=-1,keepdim=True)
    def see(self,pictures):
        """[(name or None, distance to the next one)]"""
        with self.torch.inference_mode():return [nearest(r.tolist(),self.names) for r in self._unit(self.net.get_image_features(**self.eyes(images=pictures,return_tensors="pt")))@self.words.T]
def nearest(values,names):
    """The best sentence of each material, and how far the winner is before the next."""
    best={}
    for v,n in zip(values,names):best[n]=max(v,best.get(n,-9.))
    o=sorted(best.items(),key=lambda x:-x[1]);return (o[0][0],o[0][1]-o[1][1])
def answer(name,lead):return name if name in ANSWERS and lead>=SURE else None
def look(root,ident,*,eye=None,say=lambda n,of:None):
    from PIL import Image
    from .textureforge import _read
    folder=Path(sets.load(root,ident)["folder"])
    with sets.closing(sets._db(root,ident)) as db:rows=[dict(r) for r in db.execute("SELECT path,sha FROM files WHERE looked=1 AND problem IS NULL AND skip=0 AND COALESCE(own,kind) IN ('color','cutout') AND min(width,height)>=32 ORDER BY path")]
    eye=eye or Eye();out={};same={}
    for r in rows:same.setdefault(r["sha"],[]).append(r["path"])
    todo=list(same.values())
    for i in range(0,len(todo),16):
        pictures=[];paths=[]
        for v in todo[i:i+16]:
            try:
                if sets._linked(folder,v[0]):continue
                pictures.append(_read(folder/v[0])[0].convert("RGB").resize((224,224),Image.Resampling.BOX));paths.append(v)
            except (ValueError,OSError,SyntaxError,MemoryError):continue
        for v,(name,lead) in zip(paths,eye.see(pictures) if pictures else ()):
            if k:=answer(name,lead):out.update({p:{"stuff":(k,round(lead,3))} for p in v})
        say(min(i+16,len(todo)),len(todo))
    return out
