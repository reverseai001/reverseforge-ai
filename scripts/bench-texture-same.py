"""Does the engine find the same picture in another size and compression, and does it join pictures that are not the same? On public CC0 textures.

    python scripts/bench-texture-same.py TEXTURES --out FILE        TEXTURES: of scripts/textures.py get"""
import argparse,json,sys
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import dds,texture_same as same

def small(im,k,bc1):
    w=im.width//k;s=im.resize((w,w),Image.Resampling.LANCZOS)
    return Image.fromarray(dds.decode(dds.parse(dds.build([np.dstack([np.asarray(s),np.full((w,w),255,np.uint8)])],"bc1")))[...,:3].copy()) if bc1 else s
def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);p.add_argument("textures",type=Path);p.add_argument("--out",type=Path,required=True);a=p.parse_args();big=[];ways={"half":(2,0),"quarter":(4,0),"half, BC1":(2,1),"quarter, BC1":(4,1),"an eighth, BC1":(8,1)};less={w:[] for w in ways}
    for f in sorted(a.textures.glob("*/*/color.jpg")):
        with Image.open(f) as i:im=i.convert("RGB").resize((512,512),Image.Resampling.BOX)
        name=f"{f.parent.parent.name}/{f.parent.name}";big.append((name,512,512,same.mark(im)))
        for w,(k,b) in ways.items():less[w].append((name+"#",512//k,512//k,same.mark(small(im,k,b))))
    rows=[];even=int((same._read([x[3] for x in big])[1]<same.EVEN).sum())
    for w,v in less.items():g=same.groups(big+v);got=[(k,t) for k,t in g.items() if k.endswith("#")];rows.append({"copy":w,"found":sum(k[:-1]==t for k,t in got),"wrong":sum(k[:-1]!=t for k,t in got)})
    r={"schema_version":1,"kind":"texture-same","textures":len(big),"too_even_to_say":even,"different_ones_joined":len(same.groups(big)),"rows":rows,"alike":same.ALIKE};a.out.write_text(json.dumps(r,indent=1)+"\n",encoding="utf-8",newline="\n");print(json.dumps(r,indent=1))
if __name__=="__main__":main()
