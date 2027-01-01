"""The class of an asset in the form of Unreal Engine 4. The headers are written here as two public games and the samples of CUE4Parse showed them."""
import random,struct,unittest
from reverseforge import assets

def header(cls="Texture2D",name="T_Wall",*,form=-7,more=0,imports=28,exports=104,others=(),known=True,flags=3,folder="None",start=0):
    """A .uasset of one asset (and others: (class, name, outer, marks)), with its lists one behind the other."""
    words=["None","Class","Package","/Script/Engine","/Game/Own/M_Wall",name];rows=[(cls,name,0,flags),*others];words+=[w for r in rows for w in r[:2] if w not in words];words=[*dict.fromkeys(words)];n=words.index;text=lambda s:struct.pack("<i",len(s)+1)+s.encode()+b"\0"
    names=b"".join(text(w)+(b"HASH" if form<-5 else b"") for w in words);classes=[*dict.fromkeys(r[0] for r in rows)];brought=[("Package","/Script/Engine"),("Package","/Game/Own/M_Wall"),*(("Class",c) for c in classes)]
    def make(at):
        b=b"\xc1\x83\x2a\x9e"+struct.pack("<3i",form,864 if known else 0,522 if known else 0)+(struct.pack("<i",1018) if form<=-8 else b"")+struct.pack("<i",0)+(b"H"*20+struct.pack("<i",999) if form<=-9 else b"")+struct.pack("<i",1 if known else 0)+((b"G"*16+struct.pack("<i",3)+(text("Own") if form==-5 else b"")) if known else b"")+(struct.pack("<i",999) if form>-9 else b"")+text(folder)
        a=at+len(names);e=a+imports*len(brought);b+=struct.pack("<I2i",0x80000000,len(words),at)+struct.pack("<2i",0,0)*more+struct.pack("<5i",len(rows),e,len(brought),a,e+exports*len(rows))+b"\0"*24+struct.pack("<q",start)+b"\0"*8
        return b
    b=make(len(make(0)))+names
    for k,w in brought:b+=struct.pack("<7i",n("/Script/Engine"),0,n(k),0,-1,n(w),0).ljust(imports,b"\0")
    late=b"\0"*4 if exports>72 else b""
    for c,w,outer,marks in rows:b+=(struct.pack("<2i",-3-classes.index(c),0)+late+struct.pack("<3iI",outer,n(w),0,marks)).ljust(exports,b"\0")
    return b+b"\0"*64
class Old(unittest.TestCase):
    def test_every_form_names_its_class(self):
        for form,how in ((-5,{"exports":68}),(-6,{}),(-7,{"more":1}),(-8,{"more":2,"imports":32,"exports":96}),(-9,{"more":2,"imports":32,"exports":112})):
            for known in (True,False):
                for cls,what in (("Texture2D","texture"),("StaticMesh","model"),("SkeletalMesh","model"),("Material","material"),("DataTable","asset"),("World","map")):
                    with self.subTest(form,known=known,cls=cls):d=assets.one(header(cls,form=form,known=known,**how),{});self.assertEqual((d["what"],d["class"],d["objects"],d["needs"]),(what,cls,1,["/Game/Own/M_Wall"]))
    def test_the_asset_among_its_parts(self):
        self.assertEqual(assets.old(header("StaticMesh",others=[("BodySetup","Body",1,0),("NavCollision","Nav",1,0)]))["class"],"StaticMesh");self.assertEqual(assets.old(header("Thing",flags=0,others=[("StaticMesh","SM",0,3)]))["class"],"StaticMesh")
        self.assertEqual(assets.old(header("Thing_C",flags=0,others=[("BlueprintGeneratedClass","Thing_C",0,1)]))["class"],"BlueprintGeneratedClass");self.assertIsNone(assets.old(header("A",flags=0,others=[("B","B",0,0)]))["class"])
    def test_damaged_headers_end_quietly(self):
        b=header();self.assertIsNone(assets.old(b[:40]));self.assertIn("not read here",assets.one(b[:40],{})["note"]);self.assertIsNone(assets.old(b"x"*400));r=random.Random(4)
        for _ in range(1500):
            x=bytearray(b[:r.randrange(20,len(b))] if r.random()<.3 else b)
            for _ in range(r.randrange(1,5)):x[r.randrange(len(x))]=r.randrange(256)
            assets.old(bytes(x))
if __name__=="__main__":unittest.main()
