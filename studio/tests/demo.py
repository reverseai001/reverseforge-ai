"""Projects with generated pictures for the interface tests. Usage: python demo.py FOLDER"""
import json
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
base=Path(sys.argv[1]).resolve();base.mkdir(parents=True,exist_ok=True);os.environ["REVERSEFORGE_HOME"]=str(base/"home")
import numpy as np
from PIL import Image
from reverseforge import flow
from reverseforge.studio import Service

def pattern(kind,n=256):
    """Original pictures: bricks, stones and wood, made from formulas."""
    y,x=np.mgrid[0:n,0:n].astype(float);r=np.random.default_rng(len(kind));grain=r.normal(0,1,(n,n))
    if kind=="tijolo":
        row=y//32;px=(x+16*(row%2)*2)%64;edge=(px<4)|(y%32<4);tone=r.random((9,6))[(row%9).astype(int),(((x+32*(row%2))//64)%6).astype(int)];c=np.stack([150+50*tone,72+24*tone,54+18*tone],-1)+grain[...,None]*9;c[edge]=np.array([150,143,132])+grain[edge][:,None]*8
    elif kind=="pedra":
        p=r.random((60,2))*n;d=np.sort(np.stack([np.hypot((x-a+n/2)%n-n/2,(y-b+n/2)%n-n/2) for a,b in p]),0);near=np.stack([np.hypot((x-a+n/2)%n-n/2,(y-b+n/2)%n-n/2) for a,b in p]).argmin(0);gap=np.clip((d[1]-d[0])/7,0,1);c=(np.array([118,121,128])*(.72+.45*r.random(60)[near])[...,None]+grain[...,None]*7)*(.35+.65*gap)[...,None]
    else:
        rings=np.sin((x+9*np.sin(y*.021)+4*np.sin(y*.07))*.33)+.5*np.sin(x*.9+np.sin(y*.03)*3);c=np.array([134,92,56])+rings[...,None]*np.array([20,15,10])+grain[...,None]*6;c[(x%64)<2]*=.45
    return Image.fromarray(np.clip(c,0,255).astype("uint8"))

s=Service();ids={}
for slug,title in (("desktop-lab","Desktop Lab"),("android-lab","Android Lab"),("texture-lab","Texture Lab")):ids[slug]=s.project_create(str(base),slug,title)["id"]
src=base/"src";src.mkdir();files=[]
for n in ("tijolo","pedra","madeira"):pattern(n).save(src/f"{n}_parede.png");files.append(s.file_import(ids["texture-lab"],str(src/f"{n}_parede.png"))["id"])
(src/"exemplo.dll").write_bytes(b"MZ"+bytes(58)+(128).to_bytes(4,"little")+bytes(64)+b"PE\0\0"+bytes.fromhex("6486")+bytes(200));dll=s.file_import(ids["desktop-lab"],str(src/"exemplo.dll"))["id"]
done=s.job_start(ids["texture-lab"],"texture-upscale",files,{"class":"color","scale":2})["job_id"];flow.here(base/"texture-lab",authorized=True,keep_free=0,log=lambda _:None)
waiting=s.job_start(ids["texture-lab"],"texture-upscale",files,{"class":"color","scale":4,"format":"bc7"})["job_id"];s.job_start(ids["desktop-lab"],"inspect",[dll])
print(json.dumps({"base":str(base),"ids":ids,"files":files,"done":done,"waiting":waiting}))
