"""Can a model that runs on this computer say what a texture is made of? Measured on public CC0 materials whose makers named them.

    python scripts/bench-material-eyes.py TEXTURES MODELS --out FILE        TEXTURES: of scripts/textures.py get. MODELS: a cache of Hugging Face with the models

Three ways: words (the picture is held against a sentence for each material; nothing is learned), neighbours (the nearest pictures of the other maker vote) and both makers
of the textures take turns, so no maker is its own proof. Each texture is seen clean and as an old game has it: 128 pixels, stored as BC1. A guess below a limit is no answer:
what counts is how often an answer is right, and how often there is one. The name of a material is only the truth here and never an input."""
import argparse,json,sys,time
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from reverseforge import dds  # noqa: E402
from reverseforge.texture_advice import family  # noqa: E402
SAY={"masonry":("stone","rock","bricks","concrete","plaster wall","stone tiles","marble","asphalt","roof tiles"),"ground":("grass","sand","soil","snow","mud","gravel ground","fallen leaves on the ground"),"wood":("wood planks","tree bark","wood grain","wooden floor"),"fabric":("fabric","leather","carpet","knitted cloth"),"metal":("metal","rusty metal","metal plate","brushed steel")}
EYES={"siglip2":"google/siglip2-base-patch16-224","clip":"laion/CLIP-ViT-B-32-laion2B-s34B-b79K","dinov2":"facebook/dinov2-small"}
def old(im):
    a=np.asarray(im.resize((128,128),Image.Resampling.BOX));d=dds.parse(dds.build([a],"bc1"));return Image.fromarray(dds.decode(d,0)[...,:3])
def see(name,cache,pictures):
    import torch
    from transformers import AutoImageProcessor,AutoModel,AutoTokenizer
    repo=EYES[name];m=AutoModel.from_pretrained(repo,cache_dir=cache,local_files_only=True).eval();p=AutoImageProcessor.from_pretrained(repo,cache_dir=cache,local_files_only=True);unit=lambda x:(x/x.norm(dim=-1,keepdim=True)).numpy();out=[];t=time.monotonic()
    with torch.inference_mode():
        for i in range(0,len(pictures),16):
            x=p(images=pictures[i:i+16],return_tensors="pt");out.append(unit(m(**x).last_hidden_state[:,0] if name=="dinov2" else m.get_image_features(**x)))
        spent=(time.monotonic()-t)/len(pictures);words=None
        if name!="dinov2":
            k=AutoTokenizer.from_pretrained(repo,cache_dir=cache,local_files_only=True);words={f:unit(m.get_text_features(**k([f"a seamless texture of {w}" for w in v],padding="max_length",max_length=64 if name=="siglip2" else 77,return_tensors="pt"))) for f,v in SAY.items()}
    return np.concatenate(out),words,spent
def told(x,words):
    s=np.stack([(x@w.T).max(1) for w in words.values()],1);o=np.sort(s,1);return [list(words)[i] for i in s.argmax(1)],o[:,-1]-o[:,-2]
def near(x,y,makers,k=7):
    """Each texture is judged by textures of the other maker only. A rare material weighs as much as a common one."""
    who=[];sure=[]
    for v,m in zip(x,makers):
        o=[i for i,n in enumerate(makers) if n!=m];c=Counter(y[i] for i in o);d=x[o]@v;best=np.argsort(-d)[:k];s=Counter()
        for i in best:s[y[o[i]]]+=float(np.exp(10*d[i]))/c[y[o[i]]]**.5
        t=s.most_common(2);who.append(t[0][0]);sure.append(t[0][1]/sum(s.values()))
    return who,np.array(sure)
def score(said,sure,y):
    ok=np.array([a==b for a,b in zip(said,y)]);o=np.argsort(-sure);r={"right":round(float(ok.mean()),3),"right_by_material":{f:round(float(ok[[b==f for b in y]].mean()),2) for f in SAY}}
    for share in (.75,.5,.25):r[f"right_in_the_surest_{int(share*100)}"]=round(float(ok[o[:int(len(o)*share)]].mean()),3)
    return r
def main():
    p=argparse.ArgumentParser();p.add_argument("folder",type=Path);p.add_argument("models",type=Path);p.add_argument("--out",type=Path,required=True);a=p.parse_args();rows=[(f,x) for x in sorted(a.folder.glob("*/*/color.jpg")) if (f:=family(x.parent.name))];y=[f for f,_ in rows];makers=[x.parent.parent.name for _,x in rows]
    clean=[Image.open(x).convert("RGB").resize((448,448),Image.Resampling.BOX) for _,x in rows];out=[]
    for how,pictures in (("clean",clean),("128 pixels, BC1",[old(i) for i in clean])):
        for eye in EYES:
            x,words,spent=see(eye,a.models,pictures)
            for way,(said,sure) in {**({"words":told(x,words)} if words else {}),"neighbours":near(x,y,makers)}.items():out.append({"model":EYES[eye],"way":way,"seen":how,**score(said,sure,y),"seconds_a_picture":round(spent,3)});print(json.dumps(out[-1]),flush=True)
    r={"schema_version":1,"kind":"material-eyes","textures":len(y),"materials":dict(Counter(y)),"always_the_commonest":round(max(Counter(y).values())/len(y),3),"rows":out};a.out.write_text(json.dumps(r,indent=1)+"\n",encoding="utf-8",newline="\n");print({k:v for k,v in r.items() if k!="rows"})
if __name__=="__main__":main()
