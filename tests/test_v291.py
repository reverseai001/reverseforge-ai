"""v2.9.1: DDS files with embedded mipmaps."""
import contextlib
import io
import json
import os
import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
from test_v29 import Base,Fake,np
from reverseforge import artifacts,capabilities,cli,dds,jobs,projects,tiles,upscale as u,worker
try:
    from PIL import Image
except ImportError:pass
try:import etcpak
except ImportError:etcpak=None

def reference(d,format):
    """A second decoder for BC1, BC4 and BC5, written from the public description of the blocks."""
    x=d["levels"][0];w,h=x["width"],x["height"];out=np.zeros((h,w,3));size=16 if format=="bc5" else 8
    def one(b):
        p,q=b[0],b[1];t=[p,q]+([((7-i)*p+i*q)/7 for i in range(1,7)] if p>q else [((5-i)*p+i*q)/5 for i in range(1,5)]+[0,255]);bits=int.from_bytes(b[2:8],"little");return np.array([t[bits>>3*i&7] for i in range(16)]).reshape(4,4)
    for n in range(len(x["data"])//size):
        b=x["data"][n*size:(n+1)*size];Y,X=n//(w//4)*4,n%(w//4)*4;place=out[Y:Y+4,X:X+4]
        if format=="bc1":
            p,q=struct.unpack("<2H",b[:4]);c=[np.array([(v>>11)*255/31,(v>>5&63)*255/63,(v&31)*255/31]) for v in (p,q)];c+=[(2*c[0]+c[1])/3,(c[0]+2*c[1])/3] if p>q else [(c[0]+c[1])/2,np.zeros(3)];bits=int.from_bytes(b[4:],"little");place[:]=np.array([c[bits>>2*i&3] for i in range(16)]).reshape(4,4,3)
        else:
            place[...,0]=one(b[:8])
            if format=="bc5":place[...,1]=one(b[8:])
    return out

class Dds(Base):
    def soft(self,h=64,w=64,alpha=False):
        y,x=np.mgrid[:h,:w]/64;a=np.dstack([200*x%256,40+100*y%200,128+90*np.sin(5*x+2*y)]+([255*(x*y%1)] if alpha else []));return Image.fromarray(np.clip(a,0,255).astype(np.uint8))
    def normals(self,n=64):
        y,x=np.mgrid[:n,:n]*2*np.pi/n;v=np.dstack([.4*np.sin(2*x),.4*np.cos(y),np.ones((n,n))]);v/=np.sqrt((v**2).sum(-1,keepdims=True));return Image.fromarray(np.rint((v+1)*127.5).astype(np.uint8))
    def write(self,im,name="t.dds",**kw):p=self.root/name;return dds.write(im,p,**kw),p
    def test_formats_can_be_read_by_two_readers(self):
        cases=[("color","bc1",self.soft()),("color","bc3",self.soft(alpha=True)),("normal","bc5",self.normals()),("color","rgba8",self.soft(alpha=True)),("data","bc4",Image.fromarray(np.asarray(self.soft())[...,:1].repeat(3,2)))]
        if etcpak:cases+=[("color","bc7",self.soft(alpha=True)),("normal","bc7",self.normals())]
        for kind,f,im in cases:
            with self.subTest(kind=kind,format=f):
                r,p=self.write(im,f"{kind}{f}.dds",kind=kind,format=f);self.assertEqual(r["mipmaps"],7);self.assertLess(r["measured"]["mean_error"],4);i=dds.info(p,authorized=True);self.assertEqual((i["format"],i["mipmaps"],i["complete_chain"]),(f,7,True));self.assertEqual(i["size"],i["gpu_memory_bytes"]+(128 if f in ("bc1","bc3") else 148))
                with Image.open(p) as other:self.assertEqual(other.size,(64,64));got=np.asarray(other.convert("RGBA"));self.assertTrue((got[...,:1]==dds.decode(dds.read(p))[...,:1]).all())
                if f in ("bc1","bc4","bc5"):self.assertLess(abs(dds.decode(dds.read(p))[...,:3]-reference(dds.read(p),f)).max(),6)
    def test_header_and_color_space(self):
        for kind,f,h,want in (("color","bc1","auto",("legacy",None)),("color","bc1","dx10",("dx10",True)),("data","bc3","dx10",("dx10",False)),("ui","rgba8","auto",("dx10",True))):
            r,_=self.write(self.soft(),kind+f+h,kind=kind,format=f,header=h);self.assertEqual((r["header"],r["srgb"]),want)
    def test_color_levels_average_light(self):
        a=np.zeros((8,8,3),np.uint8);a[:,::2]=255;im=Image.fromarray(a);self.assertEqual([int(x[0,0,0]) for x in dds.mipmaps(im,"color")][1:],[188]*3);self.assertEqual({int(x[0,0,0]) for x in dds.mipmaps(im,"data")[1:]},{128})
    def test_normal_levels_stay_unit_vectors(self):
        for l in dds.mipmaps(self.normals(),"normal"):self.assertLess(abs(np.sqrt(((l[...,:3]/127.5-1)**2).sum(-1))-1).max(),.02)
        a=np.asarray(self.normals()).copy();a[...,2]=0;l=dds.mipmaps(Image.fromarray(a),"normal-xy");self.assertEqual({int(x[...,2].max()) for x in l},{0});self.assertLess(abs(l[-1][0,0,:2].astype(int)-128).max(),4)
    def test_cutout_levels_keep_area_and_color(self):
        y,x=np.mgrid[:128,:128];thin=(x%8<2)|(y%8<2);a=np.zeros((128,128,4),np.uint8);a[...,:3]=(255,0,255);a[thin]=(40,180,60,255);im=Image.fromarray(a);share=lambda k,i:float((dds.mipmaps(im,k)[i][...,3]>=128).mean())
        for i in (1,2):self.assertAlmostEqual(share("cutout",i),float(thin.mean()),delta=.2)
        self.assertEqual(share("data",3),0);self.assertGreater(share("cutout",3),.4);l=dds.mipmaps(im,"cutout")[2];self.assertLess(abs(l[l[...,3]>=128][:,:3].astype(int)-(40,180,60)).max(),6)
    def test_odd_sizes(self):
        l=dds.mipmaps(self.soft(20,12),"color");self.assertEqual([x.shape[:2] for x in l],[(20,12),(10,6),(5,3),(2,1),(1,1)]);r,p=self.write(self.soft(20,12),kind="color",format="bc1");self.assertEqual(r["mipmaps"],5)
        with self.assertRaisesRegex(ValueError,"multiple of 4"):self.write(self.soft(20,10),"x",kind="color",format="bc1")
        self.assertEqual(self.write(self.soft(7,5),"y",kind="color",format="rgba8")[0]["mipmaps"],3);self.assertEqual(self.write(self.soft(),"z",kind="color",format="bc1",mips=False)[0]["mipmaps"],1)
    def test_refused(self):
        for kw in ({"kind":"color","format":"bc5"},{"kind":"normal","format":"bc4"},{"kind":"data","format":"bc4"},{"kind":"color","format":"bc6h"},{"kind":"color","format":"bc7","header":"legacy"},{"kind":"color","format":"bc7","encoder":"x"}):
            with self.subTest(kw),self.assertRaises(ValueError):self.write(self.soft(),"n",**kw)
        with self.assertRaisesRegex(ValueError,"alpha"):self.write(self.soft(alpha=True),"n",kind="color",format="bc1")
        self.assertFalse((self.root/"n").exists());_,p=self.write(self.soft(),kind="color",format="bc1")
        with self.assertRaises(FileExistsError):self.write(self.soft(),kind="color",format="bc1")
    def test_bad_encoder_is_noticed(self):
        real=dds._encode
        for change in (lambda b:bytes(len(b)),lambda b:b[len(b)//2:]+b[:len(b)//2]):
            with patch.object(dds,"_encode",lambda *a:[change(b) for b in real(*a)]),self.assertRaisesRegex(ValueError,"too much"):self.write(self.soft(),os.urandom(4).hex(),kind="color",format="bc1")
        with patch.object(dds,"_encode",lambda *a:[b[:-8] for b in real(*a)]),self.assertRaisesRegex(ValueError,"another size"):self.write(self.soft(),"s",kind="color",format="bc1")
    def test_noise_is_accepted(self):self.write(Image.fromarray(self.noise(64,64)),kind="color",format="bc1")
    def test_damaged_and_unusual_files(self):
        _,p=self.write(self.soft(),kind="color",format="bc1",header="dx10");raw=p.read_bytes();put=lambda at,v:raw[:at]+struct.pack("<I",v)+raw[at+4:]
        for bad in (b"",raw[:100],raw[:-1],raw+b"x",b"X"+raw[1:],put(28,8),put(28,99),put(12,0),put(16,1<<20),put(112,0xFE00),put(112,0x200000),put(128,95),put(132,2),put(136,4),put(140,6),put(84,0x31545844+1),put(80,0x41)):
            with self.subTest(len(bad)),self.assertRaisesRegex(ValueError,"Unsupported DDS"):dds.parse(bad)
    def test_texconv_only_pinned_and_on_windows(self):
        with patch.dict(os.environ,{"REVERSEFORGE_MODELS":str(self.root)}):
            self.assertFalse(dds.texconv_here());(self.root/"texconv.exe").write_bytes(b"other")
            with self.assertRaisesRegex(ValueError,"pinned|Windows"):self.write(self.soft(),"n",kind="color",format="bc7",encoder="texconv")
    def test_upscaled_result_as_dds(self):
        p=self.root/"a.png";self.soft(alpha=True).save(p);r=u.enlarge_file(p,self.root/"o",kind="color",scale=2,model=Fake(),limit=tiles.Budget(64,1),format="bc3");self.assertEqual((r["output"]["file"],r["dds"]["mipmaps"],r["output"]["width"]),("image.dds",8,128));self.assertEqual({x.name for x in (self.root/"o").iterdir()},{"image.dds","receipt.json"})
        with self.assertRaises(ValueError):u.check("color",1,"lanczos","mirror")
    def test_job_and_commands(self):
        root=self.root/"p";projects.init(root,"demo","Demo",authorized=True);self.normals().save(root/"inputs/n.png");i=artifacts.add(root,"inputs/n.png",authorized=True,origin="made for this test")["id"];spec=lambda **p:jobs.describe(root,"texture-upscale",[i],params={"class":"normal",**p},mode="local")
        self.assertIn("etcpak",spec(format="bc7")["needs"]["packages"]);self.assertEqual(spec(format="bc7",encoder="texconv")["needs"]["tools"],["texconv"])
        for bad in ({"scale":1},{"format":"x"},{"format":"bc4"},{"format":7},{"mipmaps":2},{"scale":1,"format":"bc5","backend":"realesrgan"}):
            with self.subTest(bad),self.assertRaises(ValueError):spec(**bad)
        s=spec(scale=1,format="bc5");jobs.Queue(root).submit(s);self.assertEqual(worker.work(root,location="local",authorized=True,keep_free=0,log=lambda _:None)["status"],"ok");f=root/"runs/jobs"/s["job_id"]/"out"/i/"image.dds";self.assertEqual(dds.info(f,authorized=True)["mipmaps"],7)
        out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(cli.main(["texture-dds-info",str(f),"--png",str(self.root/"l.png"),"--level","2","--authorized"]),0);self.assertEqual(cli.main(["texture-dds",str(root/"inputs/n.png"),"--out",str(self.root/"c"),"--class","normal","--format","bc5","--authorized"]),0)
        with Image.open(self.root/"l.png") as im:self.assertEqual(im.size,(16,16))
        self.assertEqual((self.root/"c/image.dds").read_bytes(),f.read_bytes())
if __name__=="__main__":unittest.main()
