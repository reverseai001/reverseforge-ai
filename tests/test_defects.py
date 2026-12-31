"""Defects of an enlargement: put in on purpose, in pictures that the test draws."""
import unittest
try:
    import numpy as np
    from PIL import Image,ImageFilter
except ImportError:np=None
from reverseforge import defects,upscale

def grain(side=96,seed=4):
    """A texture that repeats, with large and small shapes."""
    y,x=np.mgrid[0:side,0:side]*2*np.pi/side;r=np.random.default_rng(seed);a=np.zeros((side,side,3))
    for n in range(1,14):a+=r.normal(size=3)*np.sin(r.integers(-n,n+1)*x+r.integers(-n,n+1)*y+r.random()*6)[...,None]*9
    return np.clip(a+128+r.normal(0,3,(side,side,1)),20,235).astype(np.uint8)
@unittest.skipUnless(np,"needs NumPy and Pillow")
class DefectTests(unittest.TestCase):
    def names(self,s,b,kind="color"):return {d["defect"] for d in defects.look(s,b,kind)}
    def big(self,s,kind="color",k=2):return np.asarray(upscale.enlarge(Image.fromarray(s),kind=kind,scale=k,edges="wrap")[0]).copy()
    def test_a_clean_one_has_none(self):
        s=grain()
        for kind in ("color","data","normal","normal-xy"):
            for k in (2,4):self.assertEqual(self.names(s,self.big(s,kind,k),kind),set(),(kind,k))
    def test_each_defect_is_named(self):
        s=grain();b=self.big(s);f=b.astype(int);put=lambda a:np.clip(a,0,255).astype(np.uint8);seam=f.copy();seam[70:]+=6;blank=f.copy();blank[64:96,48:80]=0
        self.assertIn("colors",self.names(s,put(f+[9,0,0])));self.assertIn("seam",self.names(s,put(seam)));self.assertIn("seam",self.names(s.transpose(1,0,2),put(seam).transpose(1,0,2)));self.assertIn("blank",self.names(s,put(blank)))
        self.assertIn("blur",self.names(s,np.asarray(Image.fromarray(b).filter(ImageFilter.GaussianBlur(5)))));self.assertIn("halo",self.names(s,np.asarray(Image.fromarray(b).filter(ImageFilter.UnsharpMask(4,400,0)))))
        self.assertIn("edge",self.names(s,np.asarray(Image.fromarray(b).crop((9,9,188,188)).resize((192,192)))))
        flat=s.copy();flat[20:60,20:60]=90;b=self.big(flat);noisy=b.astype(int);noisy[50:110,50:110]+=np.random.default_rng(1).choice((-12,12),(60,60,1));self.assertNotIn("invented",self.names(flat,b));self.assertIn("invented",self.names(flat,put(noisy)))
    def test_a_normal_map_that_runs_the_other_way(self):
        s=grain();b=self.big(s,"normal");b[...,1]=255-b[...,1];self.assertIn("turned",self.names(s,b,"normal"))
        # Only the direction counts: the length of the vectors may be another.
        b=self.big(s,"normal");half=((b.astype(float)-127.5)*.8+127.5).round().astype(np.uint8);self.assertEqual(self.names(s,half,"normal"),set())
    def test_alpha(self):
        s=np.dstack([grain(),grain(seed=9)[...,0]]);b=self.big(s,"cutout");self.assertEqual(self.names(s,b,"cutout"),set());b[...,3]=np.where(b[...,3]>170,b[...,3],0);self.assertIn("holes",self.names(s,b,"cutout"))
        b=self.big(s);b[...,3]=np.minimum(b[...,3].astype(int)+12,255);self.assertIn("alpha",self.names(s,b))
        s[...,3]=0;self.assertEqual(self.names(s,self.big(s,"cutout"),"cutout"),set())
    def test_a_large_one_is_looked_at_in_parts(self):
        s=np.tile(grain(128),(6,7,1));b=self.big(s);self.assertEqual(self.names(s,b),set());b[-90:-40,-90:-40]=0;self.assertIn("blank",self.names(s,b))
    def test_what_the_format_loses_is_no_defect(self):
        # A slope of 8 values inside of one block: BC1 may keep one color of it.
        s=np.full((64,64,3),100,np.uint8);s[8:16,8:16]+=(np.arange(8)[:,None,None]).astype(np.uint8)*2;b=self.big(s);b[16:32,16:32]=106;look=lambda **k:{d["defect"] for d in defects.look(s,b,"color",**k)};self.assertIn("blank",look());self.assertNotIn("blank",look(packed=True));s=grain();b=np.full((s.shape[0]*2,s.shape[1]*2,3),106,np.uint8);self.assertIn("blank",look(packed=True))
    def test_what_is_no_enlargement(self):
        s=grain()
        for b in (s,self.big(s)[:-1],self.big(s)[...,:2],self.big(s).astype(float)):
            with self.assertRaises(ValueError):defects.look(s,b)
    def test_the_receipt_names_them(self):
        class Bad:
            scale=2;device="cpu";about={}
            def infer(self,p):return np.zeros((len(p),p.shape[1]*2,p.shape[2]*2,3),np.uint8)
            def free(self):return None
            def cost(self,side):return None
        from reverseforge import tiles
        m=Bad();_,facts=upscale.enlarge(Image.fromarray(grain()),kind="color",scale=2,model=m,limit=tiles.budget(m),tones="model");self.assertLessEqual({"blank","colors"},{d["defect"] for d in facts["defects"]})
        self.assertNotIn("defects",upscale.enlarge(Image.fromarray(grain()),kind="color",scale=2)[1])
if __name__=="__main__":unittest.main()
