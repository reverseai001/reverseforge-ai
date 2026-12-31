"""Archives of Bethesda's engines, LZ4, the newest packages of Unreal Engine and what an asset is. Every file here is written by this test from the public layouts: no game and no mod is needed."""
import contextlib,hashlib,io,json,random,struct,tempfile,unittest,zlib
from pathlib import Path
from reverseforge import assets,cli,creation,inside,lz4
from reverseforge.identify import identify

NOISE=random.Random(4).randbytes(70_003);TEXT=b"written by us, again and again\n"*4000
FILES=[("meshes\\own\\a.nif",NOISE),("meshes\\own\\b.txt",TEXT),("textures\\c.dds",b"x"*9),("scripts\\d.pex",b"")]
def lz(b):
    """A small LZ4 packer: finds what came before by its first four bytes."""
    out=bytearray();seen={};i=start=0
    def put(a,e,back,n):
        k=e-a;m=n-4 if n else 0;out.append(min(k,15)<<4|min(m,15))
        for v in ((k,) if k>=15 else ()):
            v-=15
            while v>=255:out.append(255);v-=255
            out.append(v)
        out.extend(b[a:e])
        if n:
            out.extend(struct.pack("<H",back))
            if m>=15:
                m-=15
                while m>=255:out.append(255);m-=255
                out.append(m)
    while i<len(b)-12:
        j=seen.get(b[i:i+4]);seen[b[i:i+4]]=i
        if j is None or i-j>65535:i+=1;continue
        n=4
        while i+n<len(b)-5 and b[j+n]==b[i+n]:n+=1
        put(start,i,i-j,n);i+=n;start=i
    put(start,len(b),0,0);return bytes(out)
def frame(b,linked=False):
    out=b"\x04\x22\x4d\x18"+bytes([0x48|(0 if linked else 0x20),0x40])+struct.pack("<Q",len(b))+b"\0"
    for i in range(0,len(b),65536):
        z=lz(b[i:i+65536]);p=b[i:i+65536];out+=struct.pack("<I",len(z))+z if len(z)<len(p) else struct.pack("<I",len(p)|1<<31)+p
    return out+bytes(4)
def bsa(files,version,*,packed=False,embed=False,xbox=False,names=True,flip=()):
    """Versions 103 to 105. flip: numbers of the files that are stored the other way than the archive says."""
    folders={}
    for i,(n,c) in enumerate(files):d,_,leaf=n.rpartition("\\");folders.setdefault(d.encode(),[]).append((leaf.encode(),n.encode(),c,i))
    order=">I" if xbox else "<I";key=lambda k:struct.pack("<I",k[0])+struct.pack(order,k[1]);each=24 if version==105 else 16
    flags=1|2*names|4*packed|64*xbox|256*embed;words=b"".join(l+b"\0" for v in folders.values() for l,_,_,_ in v);letters=sum(len(d)+1 for d in folders)
    at=36+len(folders)*each+letters+len(folders)+16*len(files)+(len(words) if names else 0);heads=blocks=data=b""
    for d,v in folders.items():
        off=36+len(folders)*each+len(blocks)+len(words);heads+=key(creation.key4(d,True))+(struct.pack("<IIQ",len(v),0,off) if each==24 else struct.pack("<II",len(v),off));blocks+=bytes([len(d)+1])+d+b"\0"
        for leaf,whole,c,i in v:
            how=packed!=(i in flip);b=(bytes([len(whole)])+whole if embed else b"")+(struct.pack("<I",len(c))+(frame(c) if version==105 else zlib.compress(c)) if how else c)
            blocks+=key(creation.key4(leaf))+struct.pack("<II",len(b)|(0x40000000 if i in flip else 0),at+len(data));data+=b
    return b"BSA\0"+struct.pack("<8I",version,36,flags,len(folders),len(files),letters,len(words) if names else 0,0)+heads+blocks+(words if names else b"")+data
def morrowind(files):
    n=len(files);words=b"".join(x.encode()+b"\0" for x,_ in files);index=offs=b"";at=k=0
    for x,c in files:index+=struct.pack("<II",len(c),at);offs+=struct.pack("<I",k);at+=len(c);k+=len(x)+1
    return struct.pack("<III",256,12*n+len(words),n)+index+offs+words+b"".join(creation.key3(x.encode()) for x,_ in files)+b"".join(c for _,c in files)
def ba2(files,version,*,how="zlib",names=True,image=None):
    """files: [(path, content)]; with image=(wide, high, mips, format) each file is a texture in two chunks."""
    head={1:24,7:24,8:24,2:32,3:36}[version];each=36 if not image else 24+48;at=head+each*len(files);rec=data=b""
    pack=lambda b:b if how is None else zlib.compress(b) if how=="zlib" else lz(b)
    for n,c in files:
        a,e,d=creation.key5(n.encode());own=struct.pack("<I4sI",a,e,d);parts=[c] if not image else [c[:len(c)//2],c[len(c)//2:]];rec+=own+(struct.pack("<BBH",0,1,16) if not image else struct.pack("<BBHHHBBBB",0,2,24,image[1],image[0],image[2],image[3],0,8))
        for p in parts:z=pack(p);rec+=struct.pack("<QII",at+len(data),0 if how is None else len(z),len(p))+(struct.pack("<HH",0,0) if image else b"")+struct.pack("<I",0xbaadf00d);data+=z
    extra={2:struct.pack("<Q",1),3:struct.pack("<QI",1,3 if how=="lz4" else 0)}.get(version,b"")
    return b"BTDX"+struct.pack("<I4sIQ",version,b"DX10" if image else b"GNRL",len(files),at+len(data) if names else 0)+extra+rec+data+(b"".join(struct.pack("<H",len(n))+n.encode() for n,_ in files) if names else b"")
class Base(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name)
    def put(self,b,name):p=self.dir/name;p.write_bytes(b);return p
def seen(d):return {x["path"]:x["sha256"] for x in d["files"]}
def sums(files):return {n.replace("\\","/"):hashlib.sha256(c).hexdigest() for n,c in files}
class Lz4(unittest.TestCase):
    def test_a_block_by_hand(self):
        # "abc", then nine more from three back, then "xyzxy": written by hand from the description of the format.
        self.assertEqual(bytes(lz4.block(b"\x35abc\x03\x00\x50xyzxy",17)),b"abcabcabcabcxyzxy")
        for b,most in ((b"\x35abc\x03\x00\x50xyzxy",16),(b"\x35abc\x04\x00\x50xyzxy",99),(b"\x35abc\0\0\x50xyzxy",99),(b"\x35abc\x03\x00",99),(b"\xf0\xff",99),(b"",9)):
            with self.assertRaises(ValueError):lz4.block(b,most)
    def test_blocks_and_frames(self):
        for b in (b"",b"a",TEXT,NOISE,NOISE[:300]*300):
            self.assertEqual(bytes(lz4.block(lz(b),len(b))),b);self.assertEqual(lz4.frame(frame(b),len(b)),b)
            with self.assertRaises(ValueError):lz4.frame(frame(b)[:-5],len(b))
        # A block that looks back into the one before it.
        two=b"\x04\x22\x4d\x18\x40\x40\0"+struct.pack("<I",9)+b"\x80abcdefgh"+struct.pack("<I",9)+b"\x04\x08\x00\x50vwxyz"+bytes(4);self.assertEqual(lz4.frame(two,99),b"abcdefghabcdefghvwxyz")
        with self.assertRaises(ValueError):lz4.frame(two.replace(b"\x18\x40\x40",b"\x18\x60\x40"),99)
class Bethesda(Base):
    def test_the_hashes_are_the_ones_of_the_games(self):
        # Numbers that archives of others hold: the tests of bsa-rs and Mutagen.
        self.assertEqual(creation.key4(b"misc",True),(0x6d047363,0x69));self.assertEqual(creation.key4(b"tiles",True),(0x74056573,0x00691a43));self.assertEqual(creation.key4(b"share",True),(0x73057265,0x006819f9))
        self.assertEqual(creation.key5(b"misc\\example.txt"),(0xf38044e1,b"txt\0",0x5ee3c5a6));self.assertEqual(creation.key3(b"share\\license.txt").hex(),"16340d1b0ef3d5f5")
        self.assertEqual(creation.key5(b"MISC/Example.TXT"),creation.key5(b"misc\\example.txt"))
    def test_every_file_is_read_to_its_end(self):
        for v in (103,104,105):
            for k in ({},{"packed":True},{"packed":True,"flip":(1,)},{"flip":(0,)},{"xbox":True}|({} if v==103 else {"embed":True,"packed":True})):
                p=self.put(bsa(FILES,v,**k),"own.bsa");self.assertEqual(identify(p)["format"],"BSA");d=inside.look(p);self.assertEqual(seen(d),sums(FILES),(v,k));self.assertEqual((d["header_agrees"],d["about"]["version"]),(True,v),k)
        p=self.put(morrowind(FILES),"own.bsa");d=inside.look(p);self.assertEqual((seen(d),d["header_agrees"],identify(p)["format"]),(sums(FILES),True,"BSA"))
        for v in (1,7,8,2,3):
            for how in (None,"zlib","lz4") if v==3 else (None,"zlib"):
                p=self.put(ba2(FILES,v,how=how),"own.ba2");self.assertEqual(identify(p)["format"],"BA2");d=inside.look(p);self.assertEqual(seen(d),sums(FILES),(v,how));self.assertTrue(d["header_agrees"])
        d=inside.look(self.put(bsa(FILES,105,names=False),"own.bsa"));self.assertEqual((d["about"]["unnamed"],d["header_agrees"]),(4,True));self.assertTrue(all(x["path"].startswith("(no name)/") for x in d["files"]))
        d=inside.look(self.put(ba2(FILES,1,names=False),"own.ba2"));self.assertEqual((d["about"]["unnamed"],d["header_agrees"]),(4,None))
    def test_a_name_that_is_not_the_one_of_its_hash_is_told(self):
        b=bsa(FILES,105);self.assertFalse(inside.look(self.put(b.replace(b"a.nif\0b.txt",b"a.nif\0q.txt"),"own.bsa"))["header_agrees"])
        b=ba2(FILES,1);self.assertFalse(inside.look(self.put(b[:-20]+b[-20:].replace(b"d.pex",b"e.pex"),"own.ba2"))["header_agrees"])
    def test_a_texture_gets_its_header_back(self):
        body=NOISE[:43_704];p=self.put(ba2([("textures\\own.dds",body)],1,image=(256,128,9,98)),"own.ba2");d=inside.look(p);self.assertEqual((d["about"]["images"],d["files"][0]["size"]),({"BC7_UNORM":1},148+len(body)))
        to=self.dir/"out";to.mkdir();inside.take(p,"textures\\own.dds",to,authorized=True);b=(to/"own.dds").read_bytes();self.assertEqual(b[148:],body);x=assets.dds(b);self.assertEqual((x["format"],x["width"],x["height"],x["mips"]),("BC7_UNORM",256,128,9))
        self.assertEqual(struct.unpack_from("<I",b,20)[0],256*128)
        r=assets.survey(p);self.assertEqual((r["counts"],r["textures"]),({"texture":1},{"BC7_UNORM":1}))
    def test_what_is_not_read_is_named(self):
        b=bytearray(bsa(FILES,104,packed=True));b[12:16]=struct.pack("<I",struct.unpack_from("<I",b,12)[0]|512);self.assertEqual({x["note"] for x in inside.look(self.put(bytes(b),"x.bsa"))["files"]},{"unsupported"})
        with self.assertRaisesRegex(ValueError,"PlayStation"):inside.look(self.put(ba2(FILES,1).replace(b"GNRL",b"GNMF"),"x.ba2"))
        # A font begins like an archive of Morrowind.
        self.assertEqual(identify(self.put(b"\0\1\0\0\0\x12\1\0\0\4\0\x20"+bytes(400),"x.ttf"))["format"],"unknown")
    def test_an_archive_that_lies(self):
        r=random.Random(8);small=[(n,c[:400]) for n,c in FILES];good=set(sums(small).values())
        for whole,end,sure in ((bsa(small,104,packed=True),"bsa",True),(bsa(small,105,packed=True,embed=True),"bsa",False),(morrowind(small),"bsa",False),(ba2(small,1),"ba2",True),(ba2([("a.dds",NOISE[:400])],3,how="lz4",image=(16,16,1,71)),"ba2",False)):
            n=0
            for i in range(250):
                b=bytearray(whole);b[r.randrange(4,len(b))]=r.choice((0,1,127,128,255));b=bytes(b) if i%5 else whole[:r.randrange(len(whole))]
                try:d=inside.look(self.put(b,"lie."+end))
                except ValueError:n+=1;continue
                self.assertLessEqual(len(d["files"]),len(small))
            self.assertGreater(n,10)
def pak(files,version,*,flat):
    """Versions 12 to 15, with the list of folders of 13."""
    text=lambda v:struct.pack("<i",len(v.encode())+1)+v.encode()+b"\0";data=packed=b"";folders={}
    for n,c in files:
        d,_,leaf=n.rpartition("/");folders.setdefault("/"+d+"/" if d else "/",[]).append((leaf,len(packed)));packed+=struct.pack("<III",7<<29,len(data),len(c));data+=struct.pack("<QQQI",0,len(c),len(c),0)+hashlib.sha1(c).digest()+bytes(5)+c
    if flat:
        order=sorted(folders);dirs=words=b"";before=b"";starts=[0];ends=[0];places=[]
        for d in order:
            b=d.encode();k=0
            while k<min(len(b),len(before)) and b[k]==before[k]:k+=1
            dirs+=struct.pack("<II",k,len(b)-k)+b[k:];before=b
            for leaf,o in folders[d]:words+=leaf.encode();ends.append(len(words));places.append(o)
            starts.append(len(places))
        n=len(files);extra=b"QDFP"+struct.pack("<7I",len(order),n,16,len(dirs),len(words),n,0)+bytes(12*n)+bytes(4*((len(order)+15)//16+1))+struct.pack(f"<{len(starts)}I",*starts)+struct.pack(f"<{n+1}I",*ends)+struct.pack(f"<{n}i",*places)+dirs+words
    else:extra=struct.pack("<I",len(folders))+b"".join(text(d)+struct.pack("<I",len(v))+b"".join(text(x)+struct.pack("<i",o) for x,o in v) for d,v in folders.items())
    make=lambda at:text("../../../")+struct.pack("<IQII",len(files),0,0,1)+struct.pack("<QQ",at,len(extra))+hashlib.sha1(extra).digest()+struct.pack("<I",len(packed))+packed+struct.pack("<I",0)
    body=make(len(data)+len(make(0)));return data+body+extra+bytes(17)+struct.pack("<IIQQ",0x5A6F12E1,version,len(data),len(body))+hashlib.sha1(body).digest()+bytes(160)+(struct.pack("<i",-1) if version>=14 else b"")+(bytes([1])+bytes(36) if version>=15 else b"")
class Newest(Base):
    def test_the_packages_of_unreal_5_8_and_6(self):
        files=[("Own/Content/a.uasset",NOISE),("Own/Content/Maps/\u65e5.umap",TEXT),("Own/Config/c.ini",b"x"),("top.txt",b"two")]
        for v in (12,13,14,15):
            for flat in (False,True)[:1+(v>12)]:
                p=self.put(pak(files,v,flat=flat),"own.pak");self.assertEqual(identify(p)["format"],"PAK",v);d=inside.look(p);self.assertEqual(seen(d),sums(files),(v,flat));self.assertTrue(d["header_agrees"])
        whole=pak(files,15,flat=True);r=random.Random(2);good=set(sums(files).values());at=whole.index(b"QDFP")
        for _ in range(200):
            b=bytearray(whole);b[r.randrange(at,len(b))]=r.choice((0,1,127,128,255))
            try:d=inside.look(self.put(bytes(b),"own.pak"))
            except ValueError:continue
            self.assertLessEqual({x["sha256"] for x in d["files"]}-{None},good)
def names(words):return struct.pack("<II",len(words),sum(map(len,words)))+b"\0\0\x64\xc1\0\0\0\0"+bytes(8*len(words))+b"".join(struct.pack(">H",len(w)) for w in words)+b"".join(w.encode() for w in words)
def zen(name,kind,*,needs=(),body=b"",newest=True):
    """The header that Unreal Engine 5 loads, with one object."""
    words=["None",name,"/Game/Own/"+name];lead=(struct.pack("<IIIII",3,522,1018,0,1)+bytes(20)+bytes(8)) if newest else b"";front=52 if newest else 44;n=lead+names(words);at=front+len(n);bundle=at+72;tail=(names(list(needs))+bytes(4*len(needs)) if needs else struct.pack("<I",0)) if newest else b"";end=bundle+len(tail)
    offs=(at,at,at,bundle,bundle,bundle,bundle) if newest else (at,at,at,bundle,bundle)
    return struct.pack("<IIIIII",int(newest),end,2,0,0,0)+struct.pack(f"<{len(offs)}i",*offs)+n+struct.pack("<QQIIQQQQQII",0,len(body),1,0,2**64-1,kind,2**64-1,0,0,0,0)+tail+body
def dxbc(part,model,stage):return b"DXBC"+bytes(16)+struct.pack("<III",1,36+8+8,1)+struct.pack("<I",36)+part+struct.pack("<II",8,stage<<16|model)+bytes(4)
class Assets(Base):
    kind={v:k for k,v in assets.CLASSES.items()}
    def test_an_asset_of_unreal(self):
        t=struct.pack("<IIII",512,256,1,8)+b"PF_DXT5\0"+struct.pack("<ii",0,10)
        for newest in (True,False):x=assets.one(zen("T_Own",self.kind["Texture2D"],body=b"??"+t,newest=newest),{});self.assertEqual((x["what"],x["class"],x["format"],x["width"],x["height"],x["mips"]),("texture","Texture2D","DXT5",512,256,10))
        x=assets.one(zen("M_Own",self.kind["Material"],needs=("/Game/Own/T_Own","/Script/Engine")),{});self.assertEqual((x["what"],x["needs"]),("material",["/Game/Own/T_Own"]))
        x=assets.one(zen("Odd",77),{77:"SkeletalMesh"});self.assertEqual((x["what"],x["class"]),("model","SkeletalMesh"));self.assertIsNone(assets.one(zen("Odd",77),{})["class"])
    def test_shaders(self):
        x=assets.shader(b"\x01\x02"+dxbc(b"SHEX",0x50,5));self.assertEqual((x["api"],x["model"],x["stage"]),("DirectX 11 or 12","5.0","compute"));x=assets.shader(dxbc(b"DXIL",0x66,13));self.assertEqual((x["api"],x["model"],x["stage"]),("DirectX 12","6.6","mesh"))
        self.assertEqual(assets.shader(struct.pack("<5I",0x07230203,0x00010500,0,9,0))["version"],"SPIR-V 1.5");self.assertIsNone(assets.shader(b"DXBC"+bytes(40)))
        word=lambda *a:struct.pack(f"<{len(a)}I",*a);head=word(0x07230203,0x10300,0,9,0,2<<16|17,1);entry=lambda s:word(5<<16|15,s,2,0x6e69616d,0);end=word(5<<16|54,1,2,3,4)
        self.assertEqual(assets.shader(head+entry(4)+end+entry(5))["stage"],"pixel");self.assertEqual(assets.shader(head+entry(4)+entry(0))["stage"],["pixel","vertex"]);self.assertNotIn("stage",assets.shader(head+word(0,0,0)+entry(4)))
        # Behind the mark of Oodle nothing is read, whatever it looks like.
        self.assertEqual(assets.one(b"\x8c\x0a"+dxbc(b"SHEX",0x50,5),{},"(no name)/"+"0"*22+"09")["note"],"packed with Oodle")
    def test_a_model_names_its_textures(self):
        s=lambda t:struct.pack("<I",len(t))+t;kinds=[b"BSFadeNode",b"BSShaderTextureSet"];b=b"Gamebryo File Format, Version 20.2.0.7\n"+struct.pack("<IBIII",0x14020007,1,12,3,100)+b"\1\0"*3+struct.pack("<H",2)+b"".join(map(s,kinds))+struct.pack("<3H",0,1,1)+bytes(12)+s(b"textures\\own\\a_n.dds")+s(b"Textures\\own\\a.dds")
        x=assets.one(b,{});self.assertEqual((x["game"],x["parts"],x["names"]),("Skyrim Special Edition",{"BSShaderTextureSet":2,"BSFadeNode":1},["Textures\\own\\a.dds","textures\\own\\a_n.dds"]))
        self.assertIn("note",assets.one(b[:70],{}))
    def test_the_command_and_bytes_that_lie(self):
        p=self.put(bsa([("textures\\c.dds",b"DDS "+bytes(200)),("m\\a.txt",TEXT)],105,packed=True),"own.bsa");o=io.StringIO()
        with contextlib.redirect_stdout(o):cli.main(["pack-assets",str(p),"--limit","5"])
        r=json.loads(o.getvalue());self.assertEqual((r["files"],r["looked_at"],r["counts"]),(2,2,{"not recognised":2}))
        r=random.Random(6)
        for whole in (zen("T",self.kind["Texture2D"],needs=("/Game/a",),body=TEXT[:90]),dxbc(b"SHEX",0x50,0),b"Gamebryo File Format, Version 20.2.0.7\n"+struct.pack("<IBIII",0x14020007,1,12,3,100)+bytes(90)):
            for _ in range(400):
                b=bytearray(whole)
                for _ in range(3):b[r.randrange(len(b))]=r.randrange(256)
                try:assets.one(bytes(b[:r.randrange(20,len(b))]),{})
                except (ValueError,struct.error):pass
if __name__=="__main__":unittest.main()
