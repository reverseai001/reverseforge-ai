"""Draws the icon of the Studio: the letter R on the violet mark of docs/STUDIO_DESIGN.md. Needs Pillow."""
from pathlib import Path
from PIL import Image,ImageDraw

def mark(n):
    s=n*4;a,b=(193,181,255),(118,92,228);im=Image.new("RGB",(s,s));px=im.load()
    for y in range(s):
        for x in range(s):t=(x+y)/(2*s-2);px[x,y]=tuple(round(p+(q-p)*t) for p,q in zip(a,b))
    m=Image.new("L",(s,s));ImageDraw.Draw(m).rounded_rectangle((0,0,s-1,s-1),s*.28,fill=255);im.putalpha(m);d=ImageDraw.Draw(im);u=s/100;ink=(25,17,44,255)
    d.rectangle((30*u,24*u,42*u,76*u),fill=ink);d.rounded_rectangle((30*u,24*u,71*u,57*u),16*u,fill=ink);d.rounded_rectangle((42*u,35*u,59*u,46*u),5.5*u,fill=im.getpixel((int(50*u),int(20*u))))
    d.polygon([(47*u,55*u),(60*u,55*u),(73*u,76*u),(59*u,76*u)],fill=ink);return im.resize((n,n),Image.Resampling.LANCZOS)

if __name__=="__main__":
    out=Path(__file__).parent/"src-tauri/icons";out.mkdir(parents=True,exist_ok=True);mark(256).save(out/"icon.png");mark(256).save(out/"icon.ico",sizes=[(n,n) for n in (16,24,32,48,64,128,256)])
