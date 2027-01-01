"""Textures in cooked assets of Unreal Engine: every asset here is written by the tests, in the forms that the public samples showed."""
import io,os,random,struct,tempfile,unittest
from pathlib import Path
from unittest import mock
from reverseforge import assets,graphics,inside,repack,rework,uetex
from tests.test_assets_old import header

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
def whole(form="DXT5",w=64,h=32,levels=7,away=0,*,one=False,seed=1,pixels=None,name="T_Wall",others=()):
    """{end: content} of a whole asset of Unreal Engine 4, each length and place in it with its true value. one: everything in the .uasset, the pixels at its end (4.7)."""
    r=random.Random(seed);kind=f"PF_{form}\0".encode();rows=[(pixels or r.randbytes)(uetex.size(form,max(1,w>>i),max(1,h>>i))) for i in range(levels)];how={"form":-5,"exports":68} if one else {"more":1}
    def make(start,size,front):
        b=b"properties of it"+(struct.pack("<i",start-8) if one else struct.pack("<q",start-8))+struct.pack("<IIII",w,h,1,len(kind))+kind+struct.pack("<ii",0,levels);bulk=b"";tail=b""
        for i,d in enumerate(rows):
            x,y=max(1,w>>i),max(1,h>>i);out=i<away;b+=struct.pack("<4Iq",1,1 if one else 0x501 if out else 0x48,len(d),len(d),len(tail) if one else len(bulk)-start if out else front+len(b)+24)
            if one:tail+=d
            elif out:bulk+=d
            else:b+=d
            low=4 if uetex.FORMATS[form][0] else 1;b+=struct.pack("<III",max(low,x),max(low,y),1)[:8 if one else 12]
        b+=(b"" if one else struct.pack("<I",0))+struct.pack("<II",9,0);top=bytearray(header(name=name,known=False,start=start,others=others,**how));at,wide=assets.lists(bytes(top))[1][0][4:];struct.pack_into("<2i" if wide==4 else "<2q",top,at,size,len(top));return bytes(top),b,tail,bulk
    top,b,tail,_=make(0,0,0);start=len(top)+len(b);top,b,tail,bulk=make(start,len(b),len(top));end=b"\xc1\x83\x2a\x9e"
    return {".uasset":top+b+tail+end} if one else {".uasset":top,".uexp":b+end,**({".ubulk":bulk} if away else {})}
def loaded(form="DXT1",w=64,h=32,levels=7,away=0,*,late=False,seed=1,pixels=None,name="T_Wall",said=False):
    """(.uasset, .ubulk) as Unreal Engine 5.3 and later loads it from a container, each length and place with its true value. late: with the two places and the few bytes of 5.8. said: with the list of versions."""
    r=random.Random(seed);rows=[(pixels or r.randbytes)(uetex.size(form,max(1,w>>i),max(1,h>>i))) for i in range(levels)];words=["None",f"PF_{form}",name,"/Game/"+name];low=4 if uetex.FORMATS[form][0] else 1
    names=struct.pack("<II",len(words),sum(map(len,words)))+b"\0\0\x64\xc1\0\0\0\0"+bytes(8*len(words))+b"".join(struct.pack(">H",len(x)) for x in words)+"".join(words).encode();kind=f"PF_{form}\0".encode();bulk=b"";lie=b""
    b=b"properties"+bytes([1]*7);skip=len(b);b+=bytes(8+16)+struct.pack("<IIII",w,h,1,len(kind))+kind+struct.pack("<ii",0,levels)
    for i,d in enumerate(rows):
        b+=struct.pack("<I",i);out=i<away;lie+=struct.pack("<qqqII",len(bulk) if out else len(b),-1,len(d),0x10501 if out else 0x48,0)
        if out:bulk+=d
        else:b+=d
        b+=struct.pack("<III",max(low,w>>i,1),max(low,h>>i,1),1)
    b=bytearray(b+bytes(4));struct.pack_into("<q",b,skip,len(b)-skip);b+=bytes(12);at=52+(40 if said else 0)+(8 if late else 0);pad=-(at+len(names)+8)%8 if late else 0;first=at+len(names)+(8+pad if late else 0)+8+len(lie);off=[first,first,first+24,first+96,first+112,first+132,first+132]
    front=struct.pack("<6I7i",said,first+136,3,0,0x80002200,500+(45 if late else 44)*levels+len(name),*off)+(bytes(16)+struct.pack("<I",1)+bytes(20) if said else b"")+(struct.pack("<2i",off[4],off[4]) if late else b"")+names+(struct.pack("<Q",pad)+bytes(pad) if late else b"")+struct.pack("<Q",len(lie))+lie
    front+=bytes(24)+struct.pack("<QQIIQQQQQII",0,len(b),2,0,2**64-1,0x5b93bca796d1fa6f,2**64-1,1,7,11,0)+struct.pack("<4I",0,0,0,1)+bytes(20)+bytes(4);assert len(front)==first+136;return front+bytes(b)+b"\xc1\x83\x2a\x9e",bulk
def early(form="DXT1",w=64,h=32,levels=7,away=0,*,seed=1,pixels=None,name="T_Wall"):
    """(.uasset, .ubulk) as Unreal Engine 5.0 to 5.2 loads it from a container: a record for each level, places counted from the front that it was cooked with, and no list of pixels."""
    r=random.Random(seed);rows=[(pixels or r.randbytes)(uetex.size(form,max(1,w>>i),max(1,h>>i))) for i in range(levels)];words=["None",f"PF_{form}",name,"/Game/"+name];low=4 if uetex.FORMATS[form][0] else 1;kind=f"PF_{form}\0".encode();bulk=b""
    names=struct.pack("<II",len(words),sum(map(len,words)))+b"\0\0\x64\xc1\0\0\0\0"+bytes(8*len(words))+b"".join(struct.pack(">H",len(x)) for x in words)+"".join(words).encode();at=52+len(names);off=[at,at,at+24,at+96,at+112];front=at+132;cooked=600+len(name)
    b=b"properties"+bytes([1]*7);skip=len(b);b+=bytes(8+16)+struct.pack("<IIII",w,h,1,len(kind))+kind+struct.pack("<ii",0,levels)
    for i,d in enumerate(rows):
        out=i<away;b+=struct.pack("<IIIq",0x10501 if out else 0x48,len(d),len(d),len(bulk) if out else cooked+len(b)+20)
        if out:bulk+=d
        else:b+=d
        b+=struct.pack("<III",max(low,w>>i,1),max(low,h>>i,1),1)
    b=bytearray(b+bytes(4));struct.pack_into("<q",b,skip,len(b)-skip);b+=bytes(8)
    return struct.pack("<6I5i",0,front,3,0,0x80002200,cooked,*off)+bytes(8)+names+bytes(24)+struct.pack("<QQIIQQQQQII",cooked,len(b),2,0,2**64-1,0x5b93bca796d1fa6f,2**64-1,1,7,11,0)+struct.pack("<4I",0,0,0,1)+bytes(20)+bytes(b),bulk
def grow(p,new):
    one=".uexp" not in p;a,b,c=uetex.resize(None if one else p[".uasset"],p[".uasset" if one else ".uexp"],p.get(".ubulk",b""),new);return {".uasset":b} if one else {".uasset":a,".uexp":b,**({".ubulk":c} if c else {})}
def game(to):
    """A small game of Unreal Engine 4 with own textures: two walls, one sea, one button, and one asset that holds more than its texture."""
    soft=lambda n:(b"\x10\x84\x08\x42\0\0\0\0"*n)[:n];files={};put=lambda path,p:files.update({path+e:b for e,b in p.items()})
    put("Own/Content/Wall/T_Wall",whole("DXT1",64,64,7,2,pixels=soft));put("Own/Content/UI/T_Wall_Button",whole("DXT1",64,64,7,pixels=soft));put("Own/Content/Wall/T_Two",whole("DXT1",64,64,7,pixels=soft,others=[("BodySetup","Body",1,0)]));put("Own/Content/Sea/T_Wave",whole("DXT1",64,64,7,pixels=soft));repack.make(to,files,"pak-8")
class Larger(unittest.TestCase):
    def test_a_larger_texture_gives_the_asset_that_would_have_been_written_for_it(self):
        """The asset of the small one, grown, is byte for byte the one that is written for the large one, and the other way round."""
        for form in ("DXT1","DXT5","BC5","B8G8R8A8","G8","FloatRGBA"):
            for one,away,more in ((False,0,0),(False,2,1),(False,3,2),(True,0,0)):
                by=max(1,more);small=whole(form,away=away,one=one);large=whole(form,64<<by,32<<by,7+by,away+by if away else 0,one=one,seed=2)
                with self.subTest(form,one=one,away=away,by=by):
                    dds=lambda p:uetex.dds(p[".uasset" if one else ".uexp"],p.get(".ubulk",b""));self.assertEqual(grow(small,dds(large)),large);self.assertEqual(grow(large,dds(small)),small);self.assertEqual(grow(small,dds(small)),small)
    def test_an_asset_of_a_container_as_it_would_have_been_written(self):
        """In the form that Unreal 5.3 and later loads, the list in front grows with the levels, and every place behind it with the list."""
        for form in ("DXT1","BC5","BC7","B8G8R8A8","G8","G16","R16F","FloatRGBA"):
            for how in ({},{"late":True},{"late":True,"said":True},{"said":True}):
                for away,by in ((0,1),(2,1),(3,2)):
                    with self.subTest(form,away=away,by=by,**how):
                        small=loaded(form,away=away,**how);large=loaded(form,64<<by,32<<by,7+by,away+by if away else 0,seed=2,**how);self.assertEqual(assets.zen(small[0],{})["class"],"Texture2D")
                        self.assertEqual(uetex.resize(None,*small,uetex.dds(*large)),(None,*large));self.assertEqual(uetex.resize(None,*large,uetex.dds(*small)),(None,*small));self.assertTrue(uetex.same_front(small[0],large[0]))
                        if how.get("late"):self.assertEqual(uetex.resize(None,small[0][:-4],small[1],uetex.dds(*large)),(None,large[0][:-4],large[1]))  # games of 5.8 have no mark at the end
        # One level stays one. Another object, or a length that is not the true one, and the asset is left alone.
        one=loaded("DXT5",levels=1);self.assertEqual(uetex.resize(None,*one,uetex.dds(*loaded("DXT5",128,64,8,seed=2)))[1:],loaded("DXT5",128,64,1,seed=2));a,bulk=loaded(away=2);z=uetex._zen(a);big=uetex.dds(*loaded(w=128,h=64,levels=8,seed=2))
        for at in (z["off"][2]+8,z["list"]+8,z["list"]+8+16,z["list"]+8+32*3):
            b=bytearray(a);b[at]^=1
            with self.subTest(at=at),self.assertRaisesRegex(ValueError,"same size"):uetex.resize(None,bytes(b),bulk,big)
        b=bytearray(a);b[z["off"][1]]^=1;self.assertFalse(uetex.same_front(a,bytes(b)))
    def test_an_asset_of_unreal_5_0_as_it_would_have_been_written(self):
        for form in ("DXT1","DXT5","BC7","B8G8R8A8","G8","FloatRGBA"):
            for away,by in ((0,1),(2,1),(3,2)):
                with self.subTest(form,away=away,by=by):
                    small=early(form,away=away);large=early(form,64<<by,32<<by,7+by,away+by if away else 0,seed=2);self.assertIsNone(uetex._zen(small[0]))
                    self.assertEqual(uetex.resize(None,*small,uetex.dds(*large)),(None,*large));self.assertEqual(uetex.resize(None,*large,uetex.dds(*small)),(None,*small));self.assertTrue(uetex.same_front(small[0],large[0]))
        one=early("DXT5",levels=1);self.assertEqual(uetex.resize(None,*one,uetex.dds(*early("DXT5",128,64,8,seed=2)))[1:],early("DXT5",128,64,1,seed=2));a,bulk=early(away=2);z=uetex._early(a);big=uetex.dds(*early(w=128,h=64,levels=8,seed=2));first=a.index(b"PF_DXT1\0",z["front"])+16
        for at in (z["object"],z["object"]+8,first,first+12,first+32*2+12,z["front"]+17):  # the object, the marks of a level, a place in the .ubulk, one in the asset, and the end
            b=bytearray(a);b[at]^=1
            with self.subTest(at=at),self.assertRaisesRegex(ValueError,"same size"):uetex.resize(None,bytes(b),bulk,big)
        b=bytearray(a);b[z["object"]-8]^=1;self.assertFalse(uetex.same_front(a,bytes(b)))
    def test_colours_come_in_either_order(self):
        big=whole("B8G8R8A8",128,64,8,seed=2);d=uetex.dds(big[".uexp"]);b=bytearray(d);struct.pack_into("<I",b,128,87);b[148:]=uetex._turned(d[148:]);small=whole("B8G8R8A8");self.assertEqual(grow(small,bytes(b)),big);self.assertEqual(grow(small,d),big)
        # A texture without smaller levels gets none.
        self.assertEqual(grow(whole(levels=1),uetex.dds(whole(w=128,h=64,levels=1,seed=2)[".uexp"])),whole(w=128,h=64,levels=1,seed=2))
    def test_what_is_not_as_it_has_to_be_is_refused(self):
        p=whole();want=whole(w=128,h=64,levels=8);new=uetex.dds(want[".uexp"]);other=lambda **k:uetex.dds(whole(**{"levels":8,**k})[".uexp"])
        for bad,word in ((other(w=128,h=32),"2, 4 or more"),(other(w=96,h=48),"2, 4 or more"),(other(form="DXT1",w=128,h=64),"another format"),(other(w=128,h=64,levels=5),"5 levels"),(new[:-3],"cut off"),(b"x"*300,"another format")):
            with self.assertRaisesRegex(ValueError,word):grow(p,bad)
        two=whole(others=[("BodySetup","Body",1,0)])
        with self.assertRaisesRegex(ValueError,"more than its texture"):grow(two,new)
        at=assets.lists(p[".uasset"])[1][0][4]
        for end,o in ((".uasset",at),(".uexp",16)):  # a length that is not the one of this file
            x=bytearray(p[end]);x[o]^=1
            with self.assertRaisesRegex(ValueError,"length in this asset"):grow({**p,end:bytes(x)},new)
        r=random.Random(8)
        for _ in range(400):
            x={k:bytearray(v) for k,v in p.items()};y=x[r.choice((".uasset",".uexp"))];y[r.randrange(min(len(y),400))]=r.randrange(256)
            try:grow({k:bytes(v) for k,v in x.items()},new)
            except ValueError:pass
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
    def test_a_mask_of_one_channel_goes_out_and_back_as_a_picture(self):
        from PIL import Image
        from reverseforge import graphics,inside,repack,rework
        n="Own/Content/Wall/T_Wall_M";p=self.dir/"mask.pak";grey=lambda k:bytes(i*7%251 for i in range(k));repack.make(p,{n+e:b for e,b in whole("G8",64,64,7,pixels=grey).items()},"pak-8");out=self.dir/"mask";out.mkdir()
        q=Path(rework.picture(p,n+".uasset",out,"png",authorized=True)["path"]);i=Image.open(q);i.load();self.assertEqual((i.mode,i.tobytes()),("L",grey(4096)));i.point(lambda v:255-v).resize((128,128),0).save(out/"new.png")
        r=rework.patch(p,out/"Own_P.pak",{n+".uasset":out/"new.png"},authorized=True);self.assertEqual([(x["texture"]["format"],x["texture"]["mean_error"]) for x in r["changed"] if "texture" in x],[("R8_UNORM",0)]);k=inside.PACKS["PAK"](out/"Own_P.pak");b=next(b"".join(k.pieces(x)) for x in k.rows if x["path"].endswith(".uexp"));t=uetex.find(b);self.assertEqual((t["format"],t["width"],b[t["levels"][0][1]]),("G8",128,255))
        Image.new("RGB",(128,128),(1,2,3)).save(out/"red.png")
        with self.assertRaisesRegex(ValueError,"one channel"):rework.patch(p,out/"Red_P.pak",{n+".uasset":out/"red.png"},authorized=True)
        d=graphics.plan(p,"textures of the wall 2x",self.dir/"grow",authorized=True);self.assertEqual(d["textures"],1,d["left_out"]);self.assertTrue(graphics.run(self.dir/"grow",authorized=True)["result"]["package"])
    def test_the_plan_says_what_the_picture_needs(self):
        t=rework.plan(self.pak,"Own/T_Wall.uasset")["texture"];self.assertEqual((t["as"],t["width"],t["levels"],t["levels_in_ubulk"]),("bc3",64,7,2))
    def test_refused_and_nothing_left(self):
        out=self.dir/"Mod_P.pak"
        for files,word in (({"Own/T_Wall.uasset":self.picture((32,32))},"one of the same size"),({"Own/T_Wall.uasset":self.picture(),"Own/T_Wall.uexp":self.picture()},"named twice")):
            with self.assertRaisesRegex(ValueError,word):rework.patch(self.pak,out,files,authorized=True)
            self.assertFalse(out.exists())
    def test_a_wish_for_larger_textures(self):
        """A small package beside the one of the game, with the larger textures. What is drawn for one size, and what is not in the old form, stays."""
        g=self.dir/"old.pak";game(g)
        d=graphics.plan(g,"textures of the wall 2x",self.dir/"plan",authorized=True);self.assertEqual((d["textures"],sorted(x["why"][:30] for x in d["left_out"])),(1,["This asset holds more than its","part of the interface, which i"]));d=graphics.run(self.dir/"plan",authorized=True);out=Path(d["result"]["package"]);self.assertEqual((out.name,d["steps"][10]["state"]),("ReverseForge_P.pak","done"));self.assertIn("Copy ReverseForge_P.pak",d["result"]["install"][1])
        pack=inside.PACKS["PAK"](out);got={r["path"]:b"".join(pack.pieces(r)) for r in pack.rows};self.assertEqual(set(got),{"Own/Content/Wall/T_Wall"+e for e in (".uasset",".uexp",".ubulk")});t=uetex.find(got["Own/Content/Wall/T_Wall.uexp"],len(got["Own/Content/Wall/T_Wall.ubulk"]));self.assertEqual((t["width"],len(t["levels"]),sum(x[0]=="bulk" for x in t["levels"])),(128,8,3))
        # A thing that no file is named after is said, and not taken for all of them.
        for wish in ("textures of the teapot 2x","texturas do bule 2x"):d=graphics.plan(g,wish,self.dir/wish[-9:-3].strip(),authorized=True);self.assertEqual(d["feasible"],"no",wish);self.assertIn("has a name with",d["steps"][4]["found"]["why"])
        self.assertEqual(graphics.plan(g,"textures of the game 2x",self.dir/"all",authorized=True)["textures"],2)
        with self.assertRaisesRegex(ValueError,"pack-edit --only-changed"):graphics.plan(g,"textures 2x",self.dir/"b",put={"Own/Content/Wall/T_Wall.uasset":self.picture()},authorized=True)
        self.assertIn("2, 4 or more",rework.plan(g,"Own/Content/Wall/T_Wall.uasset")["texture"]["why"]);r=rework.patch(g,self.dir/"Big_P.pak",{"Own/Content/Sea/T_Wave.uasset":self.picture((256,256))},authorized=True);self.assertEqual(r["changed"][1]["texture"]["width"] if "texture" in r["changed"][1] else r["changed"][0]["texture"]["width"],256)
if __name__=="__main__":unittest.main()
