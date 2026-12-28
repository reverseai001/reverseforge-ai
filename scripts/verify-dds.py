"""Write original textures in every DDS format with every encoder of this computer, and compare the results.

    python scripts/verify-dds.py
"""
import sys
import tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
import numpy as np
from PIL import Image
from reverseforge import capabilities,dds
from reverseforge.textureforge import generate

def main():
    caps=capabilities.discover();encoders=[e for e in dds.ENCODERS if e in caps["packages"] or e in caps["tools"]];print("bc7 encoders here:",", ".join(encoders) or "none")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t=Path(t);generate(t/"m",style="stone",size=256,seed=11,authorized=True)
        def load(n):
            with Image.open(t/"m"/(n+".png")) as im:return im.convert("RGB")
        y,x=np.mgrid[:256,:256];a=np.dstack([np.asarray(load("albedo")),np.where((x%32-16)**2+(y%32-16)**2<120,0,255).astype(np.uint8)]);n=0
        for kind,format,im in (("color","bc1",load("albedo")),("cutout","bc3",Image.fromarray(a)),("data","bc4",load("roughness")),("normal","bc5",load("normal")),("color","rgba8",load("albedo")),*((k,"bc7",i) for k,i in (("color",load("albedo")),("cutout",Image.fromarray(a)),("normal",load("normal"))))):
            for e in encoders if format=="bc7" else ["etcpak"]:
                n+=1;r=dds.write(im,t/f"{n}.dds",kind=kind,format=format,encoder=e);m=r["measured"];print(f"{kind:7} {format:5} {r['encoder']:8} mean error {m['mean_error']:.2f}, largest {m['max_error']}"+(f", angle {m['angle_degrees']}" if "angle_degrees" in m else ""));assert r["mipmaps"]==9 and m["mean_error"]<(0.01 if format=="rgba8" else 4)
                with Image.open(t/f"{n}.dds") as again:assert again.size==(256,256)
    if sys.platform=="win32" and "--need-texconv" in sys.argv:assert "texconv" in encoders
    print("DDS_OK")
main()
