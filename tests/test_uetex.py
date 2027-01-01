"""Textures in cooked assets of Unreal Engine: every asset here is written by the tests, in the forms that the public samples showed."""
import io,os,random,struct,tempfile,unittest
from pathlib import Path
from unittest import mock
from reverseforge import inside,repack,rework,uetex

def asset(form="DXT1",w=64,h=32,levels=7,away=0,*,head=4,block=False,seed=1,front=b"name table",depth=1,end=0):
    """(.uexp, .ubulk): the first `away` levels in the .ubulk. head 4: the record of Unreal 5, 20: the one before it. block: small sizes written as 4."""
    r=random.Random(seed);name=f"PF_{form}\0".encode();b=front+struct.pack("<IIII",w,h,depth,len(name))+name+struct.pack("<ii",0,levels);bulk=b""
    for i in range(levels):
        x,y=max(1,w>>i),max(1,h>>i);d=r.randbytes(uetex.size(form,x,y));out=i<away
        b+=struct.pack("<I",i) if head==4 else struct.pack("<IIIq",0x10501 if out else 0x48,len(d),len(d),len(bulk) if out else 900)
        if out:bulk+=d
        else:b+=d
        b+=struct.pack("<III",max(4,x) if block else x,max(4,y) if block else y,1)
    return b+struct.pack("<I",end)+b"\xc1\x83\x2a\x9e",bulk
def older(form="DXT1",w=64,h=32,levels=7,away=0,*,deep=3,ends=False,block=False,seed=1,marks=0x48,off=0):
    """(asset, .ubulk) as Unreal Engine 4 wrote it, as two public games showed it. ends: all pixels at the end of the one file (4.7). deep 2: without the depth (before 4.20)."""
    r=random.Random(seed);name=f"PF_{form}\0".encode();rows=[r.randbytes(uetex.size(form,max(1,w>>i),max(1,h>>i))) for i in range(levels)];bulk=b"";tail=b"";at=0
    def make(base):
        nonlocal bulk,tail
        bulk=tail=b"";b=b"parts"+struct.pack("<q",base)+b"name table"+struct.pack("<IIII",w,h,1,len(name))+name+struct.pack("<ii",0,levels)
        for i,d in enumerate(rows):
            x,y=max(1,w>>i),max(1,h>>i);out=i<away;b+=struct.pack("<4Iq",1,1 if ends else 0x501 if out else marks,len(d),len(d),len(tail)+off*(i==1) if ends else len(bulk)-6849+off*(i==1) if out else 900)
            if ends:tail+=d
            elif out:bulk+=d
            else:b+=d
            b+=struct.pack("<III",max(4,x) if block else x,max(4,y) if block else y,1)[:4*deep]
        return b+(struct.pack("<I",0) if deep==3 else b"")+struct.pack("<II",11,0)+b"what else an asset says"
    return make(len(make(0)))+tail+b"\xc1\x83\x2a\x9e",bulk
class Levels(unittest.TestCase):
    def test_the_forms_of_unreal_4(self):
        """Found with two public games of Unreal 4, of which not one texture was read before."""
        for form in uetex.FORMATS:
            for how in ({},{"away":3},{"deep":2},{"deep":2,"away":2},{"deep":2,"ends":True},{"block":uetex.FORMATS[form][0] is not None,"away":1}):
                with self.subTest(form,**how):
                    b,q=older(form,**how);t=uetex.find(b,len(q));self.assertEqual((t["format"],t["width"],t["height"],len(t["levels"]),sum(x[0]=="bulk" for x in t["levels"])),(form,64,32,7,how.get("away",0)));self.assertEqual(uetex.put(b,q,uetex.dds(b,q)),(b,q));c,p=older(form,**how,seed=2);self.assertEqual(uetex.put(b,q,uetex.dds(c,p)),(c,p))
        b,q=older(away=2);e,_=older(deep=2,ends=True);base=len(e)-4-sum(uetex.size("DXT1",max(1,64>>i),max(1,32>>i)) for i in range(7))
        for bad,bulk in ((b,q[:-1]),(b,q+b"x"),(older(away=2,off=8)[0],q),(older(marks=0x4a)[0],b""),(older(marks=0x848)[0],b""),(older(deep=2,ends=True,off=8)[0],b""),(e+b"x",b""),(e.replace(struct.pack("<q",base),struct.pack("<q",base+1)),b"")):
            with self.assertRaises(ValueError):uetex.find(bad,len(bulk))
        r=random.Random(6)
        for _ in range(300):
            x=bytearray(e);x[r.randrange(300)]=r.randrange(256)
            try:uetex.find(bytes(x),0)
            except ValueError:pass
    def test_every_form_comes_back_to_the_same_bytes(self):
        for form in uetex.FORMATS:
            for head in (4,20):
                for away in (0,3):
                    for block in (False,True):
                        if block and uetex.FORMATS[form][0] is None:continue
                        with self.subTest(form,head=head,away=away,block=block):
                            b,q=asset(form,away=away,head=head,block=block);t=uetex.find(b,len(q));self.assertEqual((t["format"],t["width"],t["height"],len(t["levels"]),sum(x[0]=="bulk" for x in t["levels"])),(form,64,32,7,away));self.assertEqual(uetex.put(b,q,uetex.dds(b,q)),(b,q))
                            c,p=asset(form,away=away,head=head,block=block,seed=2);self.assertEqual(uetex.put(b,q,uetex.dds(c,p)),(c,p))
    def test_what_does_not_close_is_refused(self):
        b,q=asset(away=2)
        for bad,bulk in ((b,q[:-1]),(b,q+b"x"),(b,b""),(b[:-9],q),(asset(away=2,end=1)[0],q),(asset(depth=6)[0],b""),(asset()[0].replace(b"PF_DXT1",b"PF_ABCD"),b""),(b+b,q)):
            with self.assertRaises(ValueError):uetex.find(bad,len(bulk))
        r=random.Random(5)
        for _ in range(300):  # a changed byte leads to a refusal or to a texture that still closes, never to another error
            x=bytearray(b);x[r.randrange(len(x))]=r.randrange(256)
            try:t=uetex.find(bytes(x),len(q));self.assertEqual(sum(n for w,_,n,_,_ in t["levels"] if w=="bulk"),len(q))
            except ValueError:pass
    def test_only_the_same_kind_goes_in(self):
        b,q=asset();said=lambda *a,**k:uetex.dds(*asset(*a,**k))
        for new,word in ((said("DXT5"),"another format"),(said(w=32),"size has to stay"),(said(levels=3),"3 levels"),(said()[:-1],"cut off"),(b"x"*200,"Expected")):
            with self.assertRaisesRegex(ValueError,word):uetex.put(b,q,new)
class Flow(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name).resolve();p=mock.patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.dir/"home")});p.start();self.addCleanup(p.stop);(self.dir/"home").mkdir()
        b,q=asset("DXT5",64,64,7,2);self.pak=self.dir/"game.pak";self.files={"Own/T_Wall.uasset":b"the names","Own/T_Wall.uexp":b,"Own/T_Wall.ubulk":q,"Own/other.uasset":b"other"};repack.make(self.pak,self.files,"pak-11")
    def picture(self,size=(64,64)):
        from PIL import Image
        p=self.dir/f"new{size[0]}.png";Image.new("RGB",size,(200,30,40)).save(p);return p
    def test_a_picture_in_and_out(self):
        from PIL import Image
        out=self.dir/"Mod_P.pak";r=rework.patch(self.pak,out,{"own/t_wall.uasset":self.picture()},authorized=True);self.assertEqual({x["path"]:x["before"]!=x["after"] for x in r["changed"]},{"Own/T_Wall.uasset":False,"Own/T_Wall.uexp":True,"Own/T_Wall.ubulk":True});self.assertEqual({x["path"]:x["size"] for x in inside.look(out)["files"]},{k:len(v) for k,v in self.files.items() if "Wall" in k})
        to=self.dir/"to";to.mkdir();got=rework.picture(out,"Own/T_Wall.uasset",to,authorized=True)
        with Image.open(got["path"]) as i:self.assertEqual(i.size,(64,64));self.assertTrue(all(abs(a-b)<9 for a,b in zip(i.convert("RGB").getpixel((30,30)),(200,30,40))))
        rework.picture(self.pak,"Own/T_Wall.uexp",to,"dds",authorized=True);self.assertEqual((to/"T_Wall.dds").read_bytes(),uetex.dds(self.files["Own/T_Wall.uexp"],self.files["Own/T_Wall.ubulk"]))
        with self.assertRaisesRegex(ValueError,"already"):rework.picture(self.pak,"Own/T_Wall.uasset",to,"dds",authorized=True)
        with self.assertRaisesRegex(ValueError,"no texture|do not lie"):rework.picture(self.pak,"Own/other.uasset",to,authorized=True)
    def test_the_plan_says_what_the_picture_needs(self):
        t=rework.plan(self.pak,"Own/T_Wall.uasset")["texture"];self.assertEqual((t["as"],t["width"],t["levels"],t["levels_in_ubulk"]),("bc3",64,7,2))
    def test_refused_and_nothing_left(self):
        out=self.dir/"Mod_P.pak"
        for files,word in (({"Own/T_Wall.uasset":self.picture((32,32))},"size has to stay"),({"Own/T_Wall.uasset":self.picture(),"Own/T_Wall.uexp":self.picture()},"named twice")):
            with self.assertRaisesRegex(ValueError,word):rework.patch(self.pak,out,files,authorized=True)
            self.assertFalse(out.exists())
if __name__=="__main__":unittest.main()
