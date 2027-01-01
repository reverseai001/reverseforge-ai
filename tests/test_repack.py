"""Archives of games written again, what is remembered of them, and a file changed from the picture to the archive. Every archive here is written by the tests."""
import contextlib,hashlib,io,json,os,random,struct,tempfile,unittest,zlib
from pathlib import Path
from unittest import mock
from reverseforge import assets,cli,creation,inside,lz4,memory,repack,rework,studies
from tests.test_creation import FILES,NOISE,TEXT,ba2,bsa,morrowind,seen,sums
from tests.test_packs import vbf

def texture(wide,high,mips,fill=b"\x11",code=b"DXT1"):
    unit=8 if code==b"DXT1" else 16;body=b"".join(fill*(((max(1,wide>>i)+3)//4)*((max(1,high>>i)+3)//4)*unit) for i in range(mips))
    return b"DDS "+struct.pack("<7I44x",124,0x81007,high,wide,0,0,mips)+struct.pack("<II4s5I",32,4,code,0,0,0,0,0)+struct.pack("<5I",0x1000,0,0,0,0)+body
def nif(*names):
    """The head of a model of Skyrim Special Edition and the names that it carries. The length of a name can look like a letter."""
    s=lambda b:bytes([len(b)+1])+b+b"\0"
    return b"Gamebryo File Format, Version 20.2.0.7\n"+struct.pack("<IBIII",0x14020007,1,12,1,100)+s(b"us")+s(b"")+s(b"")+struct.pack("<HI",1,18)+b"BSShaderTextureSet"+struct.pack("<H",0)+b"".join(struct.pack("<I",len(n))+n for n in names)
class Base(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name);p=mock.patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.dir/"home")});p.start();self.addCleanup(p.stop);(self.dir/"home").mkdir();self.n=0
    def put(self,b,name):p=self.dir/name;p.write_bytes(b);return p
    def new(self,end):self.n+=1;return self.dir/f"new{self.n}{end}"
ALL=[(bsa(FILES,v,**k),".bsa",FILES) for v in (103,104,105) for k in ({},{"packed":True},{"packed":True,"flip":(1,)},{"xbox":True}|({} if v==103 else {"embed":True,"packed":True}))]+[(morrowind(FILES),".bsa",FILES)]+[(ba2(FILES,v,how=h),".ba2",FILES) for v,h in ((1,None),(1,"zlib"),(7,"zlib"),(2,"zlib"),(3,"lz4"))]+[(ba2(FILES,1,names=False),".ba2",None)]+[(vbf([(n.replace("\\","/"),c) for n,c in FILES]),".vbf",FILES)]
class Lz4(unittest.TestCase):
    def test_what_is_packed_opens_again(self):
        r=random.Random(3)
        for b in (b"",b"a",b"abcd"*3,b"a"*13,b"a"*70000,TEXT,NOISE,NOISE[:300]*300,NOISE[:9]+b"q"*40+NOISE[:900]):
            self.assertEqual(bytes(lz4.block(lz4.pack(b),len(b))),b);self.assertEqual(lz4.frame(lz4.pack_frame(b),len(b)),b)
        for _ in range(300):b=bytes(r.choices(b"abc",k=r.randrange(200)));self.assertEqual(bytes(lz4.block(lz4.pack(b),len(b))),b)
        self.assertLess(len(lz4.pack(TEXT)),len(TEXT)//50)
    def test_the_checksum_of_a_header(self):
        # The published values of xxHash32 with seed 0.
        self.assertEqual([lz4.check(b) for b in (b"",b"a",b"abc")],[0x02CC5D05,0x550D7456,0x32D153FF])
class Change(Base):
    def test_one_file_changes_and_the_rest_stays_as_it_is_stored(self):
        for whole,end,files in ALL:
            p=self.put(whole,"own"+end);rows=inside.PACKS[inside.pack_kind(p)](p).rows
            for i in range(len(rows)):
                for new in (b"",b"q",NOISE[:3000]*3,NOISE*2):
                    out=self.new(end);r=repack.change(p,out,{rows[i]["path"]:new});d=inside.look(out);want={x["path"].replace("\\","/"):h for x,h in zip(rows,(hashlib.sha256(b"".join(inside.PACKS[inside.pack_kind(p)](p).pieces(x))).hexdigest() for x in rows))};want[rows[i]["path"].replace("\\","/")]=hashlib.sha256(new).hexdigest()
                    self.assertEqual(seen(d),want,(end,i,len(new)));self.assertEqual((r["files"],r["changed"]),(len(rows),1));self.assertIsNot(d["header_agrees"],False)
            self.assertEqual(p.read_bytes(),whole)
    def test_the_same_content_gives_the_same_archive_when_nothing_is_packed(self):
        for whole,end in ((bsa(FILES,104),".bsa"),(bsa(FILES,105,embed=True),".bsa"),(morrowind(FILES),".bsa"),(ba2(FILES,1,how=None),".ba2"),(vbf([("a/b",NOISE),("c",b"x")]),".vbf")):
            p=self.put(whole,"own"+end);row=inside.PACKS[inside.pack_kind(p)](p).rows[0];out,back=self.new(end),self.new(end);old=NOISE;repack.change(p,out,{row["path"]:old});self.assertEqual(out.read_bytes(),whole)
            repack.change(p,out:=self.new(end),{row["path"]:TEXT});repack.change(out,back,{row["path"]:old});self.assertEqual(back.read_bytes(),whole,"there and back")
    def test_several_at_once_and_other_spelling(self):
        for whole,end,files in ALL:
            if not files:continue
            p=self.put(whole,"own"+end);out=self.new(end);repack.change(p,out,{"MESHES/own/A.nif":b"one","textures\\c.dds":NOISE});self.assertEqual(seen(inside.look(out)),sums([(FILES[0][0],b"one"),FILES[1],(FILES[2][0],NOISE),FILES[3]]))
    def test_a_place_that_two_files_share(self):
        # The second file points at the content of the first, as some makers do to save room.
        b=bytearray(bsa([("a\\x.txt",b"shared!"),("a\\y.txt",b"1234567")],105));p=self.put(bytes(b),"own.bsa");rows=creation.Bsa(p).rows;struct.pack_into("<I",b,rows[1]["rec"]+4,rows[0]["at"]);p=self.put(bytes(b),"own.bsa")
        for one,other in (("x","y"),("y","x")):out=self.new(".bsa");repack.change(p,out,{f"a/{one}.txt":b"longer than before"});self.assertEqual(seen(inside.look(out)),sums([(f"a\\{one}.txt",b"longer than before"),(f"a\\{other}.txt",b"shared!")]))
        b=bytearray(ba2([("a\\x.txt",b"shared!"),("a\\y.txt",b"1234567")],1,how=None));b[24+36+16:24+36+24]=b[24+16:24+24];p=self.put(bytes(b),"own.ba2");out=self.new(".ba2");repack.change(p,out,{"a/y.txt":b"new"});self.assertEqual(seen(inside.look(out)),sums([("a\\x.txt",b"shared!"),("a\\y.txt",b"new")]))
        b=vbf([("x",b"shared!"),("y",b"1234567"),("z",b"end")]);h=bytearray(b[:struct.unpack_from("<I",b,4)[0]]);h[16+48+32+16:16+48+32+24]=h[16+48+16:16+48+24];p=self.put(bytes(h)+b[len(h):-16]+hashlib.md5(h).digest(),"own.vbf")
        out=self.new(".vbf");repack.change(p,out,{"y":NOISE*2});self.assertEqual(seen(inside.look(out)),sums([("x",b"shared!"),("y",NOISE*2),("z",b"end")]));self.assertTrue(inside.look(out)["header_agrees"])
    def test_textures_of_a_ba2(self):
        old=texture(1024,1024,11)[128:];p=self.put(ba2([("textures\\a.dds",old),("textures\\b.dds",old)],1,image=(1024,1024,11,71)),"own.ba2")
        for new,parts in ((texture(1024,1024,11,b"\x22"),2),(texture(2048,1024,12,b"\x23",b"DXT5"),3),(texture(256,256,1),1),(texture(1024,512,11),2)):
            out=self.new(".ba2");repack.change(p,out,{"textures/a.dds":new});x=creation.Ba2(out);self.assertEqual([len(r["parts"]) for r in x.rows],[parts,2]);got=b"".join(x.pieces(x.rows[0]));self.assertEqual(got[148:],new[128:]);self.assertEqual(repack.image(got)[:5],repack.image(new)[:5]);self.assertEqual(b"".join(x.pieces(x.rows[1]))[148:],old);self.assertTrue(x.agrees)
        for bad in (b"no texture",texture(1024,1024,11)[:-1],texture(64,64,9)):
            with self.assertRaises(ValueError):repack.change(p,self.new(".ba2"),{"textures/a.dds":bad})
    def test_what_cannot_be_written_is_refused_and_leaves_nothing(self):
        p=self.put(bsa(FILES,105),"own.bsa");before=set(self.dir.iterdir())
        for files in ({},{"no/such":b""},{"textures/c.dds":b"","TEXTURES\\c.dds":b""}):
            with self.assertRaises(ValueError):repack.change(p,self.new(".bsa"),files)
        with self.assertRaisesRegex(ValueError,"already there"):repack.change(p,p,{"textures/c.dds":b""})
        lie=self.put(bsa(FILES,105).replace(b"a.nif\0b.txt",b"a.nif\0q.txt"),"lie.bsa")
        with self.assertRaisesRegex(ValueError,"do not agree"):repack.change(lie,self.new(".bsa"),{"textures/c.dds":b""})
        from tests.test_packs import pak
        q=self.put(pak([("a/b.txt",b"x")],8),"own.pak")
        with self.assertRaisesRegex(ValueError,"not written here"):repack.change(q,self.new(".pak"),{"a/b.txt":b""})
        self.assertEqual(set(self.dir.iterdir())-before,{lie,q})
    def test_a_writer_that_errs_is_caught(self):
        p=self.put(bsa(FILES,105),"own.bsa");good=repack._write
        def bad(path,out,start,cuts,front,tail,late=b""):good(path,out,start,cuts,front,tail,late);b=bytearray(out.read_bytes());b[-5]^=1;out.write_bytes(b)
        with mock.patch.object(repack,"_write",bad),self.assertRaisesRegex(ValueError,"thrown away"):repack.change(p,out:=self.new(".bsa"),{"meshes/own/a.nif":b"x"})
        self.assertFalse(out.exists())
    def test_archives_that_lie(self):
        r=random.Random(5);small=[(n,c[:300]) for n,c in FILES]
        for whole,end in ((bsa(small,105,packed=True),".bsa"),(ba2(small,1),".ba2"),(vbf([(n,c) for n,c in small]),".vbf"),(morrowind(small),".bsa")):
            for _ in range(120):
                b=bytearray(whole);b[r.randrange(4,len(b))]=r.choice((0,1,127,128,255));p=self.put(bytes(b),"lie"+end);out=self.new(end)
                try:repack.change(p,out,{small[1][0]:b"new"})
                except ValueError:self.assertFalse(out.exists());continue
                self.assertEqual(seen(inside.look(out))[small[1][0].replace("\\","/")],hashlib.sha256(b"new").hexdigest())
class Make(Base):
    def test_each_form_opens_with_its_names(self):
        files={"textures/c.dds":texture(64,64,7),"Textures\\Sub\\d.dds":texture(1024,1024,11)}
        for form,(end,_) in repack.FORMS.items():
            for packed in (False,True):
                if packed and form.startswith(("bsa-morrowind","pak-")):continue
                out=self.new(end);repack.make(out,files,form,packed=packed);d=inside.look(out);self.assertTrue(d["header_agrees"]);self.assertEqual(set(seen(d)),{n.replace("\\","/") for n in files} if form.startswith(("pak-","vbf")) else {"textures/c.dds","textures/sub/d.dds"})
                if "textures" not in form:self.assertEqual(sorted(seen(d).values()),sorted(hashlib.sha256(b).hexdigest() for b in files.values()))
    def test_the_order_is_the_one_that_an_engine_searches(self):
        files={f"f{i%7}/n{i}.txt":bytes([i]) for i in range(200)};out=self.new(".bsa");repack.make(out,files,"bsa-105");rows=creation.Bsa(out).rows;big=lambda k:k[1]<<32|k[0];keys=[(big(creation.key4(a.encode(),True)),big(creation.key4(b.encode()))) for a,b in (r["path"].split("\\") for r in rows)];self.assertEqual(keys,sorted(keys))
        out=self.new(".bsa");repack.make(out,files,"bsa-morrowind");keys=[struct.unpack("<II",creation.key3(r["path"].encode())) for r in creation.Bsa(out).rows];self.assertEqual(keys,sorted(keys))
    def test_a_pak_is_the_one_that_repak_writes(self):
        # The digests are of files that repak 0.2.3 wrote from the same content in this order (scripts/pilot-packs.py does the same with 1,506 files).
        a,b,c,d="Own/Content/a.uasset","Own/Config/DefaultGame.ini","top.txt","Own/Content/Mapa/\u00e7\u65e5.txt";files={a:bytes(range(256))*3,b:b"[x]\ny=1\n",c:b"",d:b"n"}
        for v,order,sha in ((3,(d,a,b,c),"7e250f405e8a6079b0cd006891a948db1ca4fcdad5f57075d5ee59761709b841"),(4,(b,d,a,c),"801ad60f69270c4eec55a7527cb36ed24db4e29900003ca7dbbbbc83be500af6"),(5,(d,c,b,a),"cb668e9eadd876f3886c7c8ee4d630d57ee2db099afe42f9fceec406ceb29745"),(7,(b,d,c,a),"0a12dec8f558a64d2455243f7a7a117649d018e0daaed614c5c1955f8a35fd74"),(8,(d,b,c,a),"57083d70c3f57eea9a0b76962d7ad1583a15c2ac6662ea9c808d4201b44e0ff3"),(11,(b,a,d,c),"0d8285b886f67f01b643f22198e7efeb0944508af2edd2ea937aba8ad78afc82")):
            out=self.new(".pak");r=repack.make(out,{n:files[n] for n in order},f"pak-{v}");self.assertEqual(hashlib.sha256(out.read_bytes()).hexdigest(),sha,v);self.assertEqual((r["files"],r["names_agree"]),(4,True))
        for bad,more in (({"a/../b":b""},{}),({"a":b"","A":b""},{}),({"a":b""},{"mount":"C:/x"}),({"a":b""},{"packed":True})):
            with self.assertRaises(ValueError):repack.make(self.new(".pak"),bad,"pak-11",**more)
    def test_names_that_are_not_possible(self):
        for files in ({},{"../x":b""},{"a//b":b""},{"a/\u65e5":b""},{"a/b":b"","A\\B":b""},{"a/"+"x"*300:b""}):
            with self.assertRaises(ValueError):repack.make(self.new(".ba2"),files,"ba2-1")
        with self.assertRaises(ValueError):repack.make(self.new(".bsa"),{"top.txt":b""},"bsa-105")
        with self.assertRaises(ValueError):repack.make(self.new(".x"),{"a/b":b""},"zip")
MOD=[("meshes\\own\\a.nif",nif(b"textures\\own\\a"+b"x"*20+b".dds",b"textures\\own\\b.dds",b"textures\\gone.dds")),("textures\\own\\a"+"x"*20+".dds",texture(64,64,1)),("textures\\own\\b.dds",texture(64,64,1,b"\x33")),("scripts\\s.pex",b"\1\2")]
class Studies(Base):
    def test_names_in_a_model_are_all_found(self):
        self.assertEqual(assets.nif(MOD[0][1])["names"],["textures\\gone.dds","textures\\own\\a"+"x"*20+".dds","textures\\own\\b.dds"])
        dae=b'<?xml version="1.0"?><COLLADA><init_from>file://textures/a b.dds</init_from><p>'+b"1 2.0 "*9000+b"</p><init_from>c.png</init_from>";self.assertEqual(assets.one(dae,{})["names"],["c.png","textures/a b.dds"])
        self.assertEqual(assets.one(b"TES3"+bytes(20)+b"DATA\x09\0\0\0ground/a.dds\0",{})["names"],["ground/a.dds"])
    def test_only_what_is_new_is_opened(self):
        p=self.put(bsa(MOD,105,packed=True),"one.bsa");a=studies.study(p);self.assertEqual(a["from_memory"],{"whole":False,"files":0,"repeated":0,"unpacked":4})
        b=studies.study(p);self.assertTrue(b["from_memory"]["whole"]);self.assertEqual(b["rows"],a["rows"])
        q=self.new(".bsa");repack.change(p,q,{"textures/own/b.dds":texture(64,64,1,b"\x44")});opened=[];real=creation.Bsa.pieces
        with mock.patch.object(creation.Bsa,"pieces",lambda s,r:(opened.append(r["path"]),real(s,r))[1]):c=studies.study(q)
        self.assertEqual(opened,["textures\\own\\b.dds"]);self.assertEqual(c["from_memory"]["files"],3);n=c["near"];self.assertEqual((n["same"],n["changed"],n["added"],n["gone"]),(3,["textures/own/b.dds"],0,0))
        # What memory answers is what a reading without it says.
        strip=lambda s:[{k:v for k,v in x.items()} for x in s["rows"]];self.assertEqual(strip(c),strip(studies.study(q,fresh=True)))
    def test_an_older_analysis_does_not_count(self):
        p=self.put(bsa(MOD,105),"one.bsa");studies.study(p)
        with mock.patch.object(assets,"ANALYSIS",assets.ANALYSIS+1):self.assertEqual(studies.study(p)["from_memory"]["unpacked"],4)
    def test_a_reading_that_stopped_is_not_kept_as_whole(self):
        p=self.put(bsa(MOD,105),"one.bsa")
        with mock.patch.object(studies,"MOST_READ",0):s=studies.study(p);self.assertEqual((s["partial"],s["rows"][-1]["note"]),("read","limit"))
        s=studies.study(p);self.assertEqual((s["from_memory"]["whole"],s["from_memory"]["files"]),(False,1));self.assertNotIn("partial",s);self.assertTrue(studies.study(p)["from_memory"]["whole"])
    def test_every_kind_of_package(self):
        for i,(b,end) in enumerate(((ba2(FILES,1),".ba2"),(morrowind(FILES),".bsa"),(vbf(FILES),".vbf"))):p=self.put(b,f"k{i}{end}");self.assertEqual(studies.study(p)["files"],4);self.assertTrue(studies.study(p)["from_memory"]["whole"])
    def test_what_is_shared_with_everybody_holds_no_name(self):
        p=self.put(bsa(MOD,105),"secret-mod.bsa");studies.study(p);d=json.dumps(memory.export());self.assertIn("textures in the format BC1",d)
        for word in ("secret","xxxx","meshes","gone",".pex",studies.study(p)["sha256"]):self.assertNotIn(word,d.replace("unknown",""))
        f=[x for x in memory.look(about={"format":"BSA","technology_version":"105"},limit=20)["facts"] if "BC1" in x["text"]];self.assertEqual(f[0]["state"],"inferred")
    def test_who_uses_what(self):
        p=self.put(bsa(MOD,105),"one.bsa");l=studies.links(studies.study(p));self.assertEqual(l["used_by"]["textures/own/b.dds"],["meshes/own/a.nif"]);self.assertEqual(list(l["elsewhere"]),["textures\\gone.dds"])
class Rework(Base):
    def run_cli(self,*a):
        o=io.StringIO()
        with contextlib.redirect_stdout(o),contextlib.redirect_stderr(io.StringIO()):c=cli.main([str(x) for x in a])
        return c,json.loads(o.getvalue())
    def test_a_finished_texture_goes_in_and_comes_with_a_receipt(self):
        p=self.put(bsa(MOD,105),"one.bsa");new=self.put(texture(64,64,7,b"\x55"),"b.dds");out=self.dir/"two.bsa"
        with self.assertRaisesRegex(ValueError,"authorization"):rework.edit(p,out,{"textures/own/b.dds":new})
        plan=rework.plan(p,"textures/own/b.dds");self.assertEqual((plan["used_by"],plan["texture"]["as"],plan["texture"]["complete_mipmaps"]),(["meshes/own/a.nif"],"bc1",False))
        r=rework.edit(p,out,{"textures/own/b.dds":new},authorized=True);self.assertEqual(r["changed"][0]["differs_in"],{"mips":[1,7]});self.assertEqual(r["changed"][0]["used_by"],["meshes/own/a.nif"]);self.assertEqual(r["memory"]["after"]["unpacked"],1)
        self.assertEqual(rework.again(r["receipt"],p),{"result":True,"original":True,"files":{"textures/own/b.dds":True}});out.write_bytes(out.read_bytes()+b"x");self.assertFalse(rework.again(r["receipt"])["result"])
        self.assertEqual(rework.plan(p,"textures/own/b.dds")["earlier"]["runs"],1)
    def test_another_kind_of_file_is_refused_and_remembered(self):
        p=self.put(bsa(MOD,105),"one.bsa");bad=self.put(b"hello","b.txt")
        with self.assertRaisesRegex(ValueError,"unknown kind"):rework.edit(p,self.dir/"two.bsa",{"textures/own/b.dds":bad},authorized=True)
        self.assertFalse((self.dir/"two.bsa").exists());e=rework.plan(p,"textures/own/b.dds")["earlier"];self.assertEqual(e["failed"],1);self.assertNotIn("textures",e["last_problem"])
    def test_a_new_small_archive(self):
        for whole,end,name in ((bsa(MOD,105),".bsa","textures/own/b.dds"),(ba2([("textures\\a.dds",texture(64,64,1)[128:])],1,image=(64,64,1,71)),".ba2","textures/a.dds")):
            p=self.put(whole,"one"+end);r=rework.patch(p,self.dir/("patch"+end),{name:self.put(texture(64,64,7),"n.dds")},authorized=True);self.assertEqual(r["checks"]["files"],1);self.assertEqual(inside.look(self.dir/("patch"+end))["files"][0]["path"],name)
    def test_a_small_pak_for_unreal(self):
        from tests.test_creation import pak as newest
        from tests.test_packs import pak
        files=[("Own/Config/a.ini",b"[a]\nx=1\n"),("Own/Content/b.bin",b"b"*500)];new=self.put(b"[a]\nx=2\n","new.ini")
        for whole,want in ((pak(files,8),8),(pak(files,11),11),(newest(files,14,flat=True),11)):
            p=self.put(whole,"game.pak")
            with self.assertRaisesRegex(ValueError,"small package"):rework.edit(p,self.new(".pak"),{"Own/Config/a.ini":new},authorized=True)
            with self.assertRaisesRegex(ValueError,"_P"):rework.patch(p,self.new(".pak"),{"Own/Config/a.ini":new},authorized=True)
            self.n+=1;out=self.dir/f"mod{self.n}_P.pak";rework.patch(p,out,{"Own/Config/a.ini":new},authorized=True);d=inside.look(out);self.assertEqual((seen(d),d["about"]["version"],d["about"]["mount"]),(sums([("Own/Config/a.ini",b"[a]\nx=2\n")]),want,inside.look(p)["about"]["mount"]))
    def test_a_change_goes_into_the_next_version(self):
        old={"textures/a.dds":texture(8,8,4),"scripts/one.txt":b"first","scripts/two.txt":b"two"};made=lambda files,name:(repack.make(self.dir/name,files,"bsa-105"),self.dir/name)[1]
        p=made(old,"v1.bsa");new=self.put(b"mine","mine.txt");two=self.put(b"mine too","two.txt");out=self.new(".bsa");note=rework.edit(p,out,{"scripts/one.txt":new,"scripts/two.txt":two},authorized=True)["receipt"]
        easy=made({**old,"textures/a.dds":texture(8,8,4,b"\x33"),"more/x.txt":b"x"},"v2.bsa");self.assertEqual([x["state"] for x in rework.carry(note,easy)["files"]],["same","same"]);to=self.new(".bsa");r=rework.carry(note,easy,to,authorized=True)
        self.assertEqual(r["status"],"carried");self.assertEqual(seen(inside.look(to)),sums([("textures/a.dds",texture(8,8,4,b"\x33")),("more/x.txt",b"x"),("scripts/one.txt",b"mine"),("scripts/two.txt",b"mine too")]));self.assertEqual(rework.again(r["result"]["receipt"])["result"],True)
        hard=made({**old,"scripts/two.txt":b"fixed by the game"},"v3.bsa");to=self.new(".bsa")
        with self.assertRaisesRegex(ValueError,"scripts/two.txt"):rework.carry(note,hard,to,authorized=True)
        self.assertFalse(to.exists());r=rework.carry(note,hard,to,leave=True,authorized=True);self.assertEqual((r["fits"],r["left"]),(1,1));got=seen(inside.look(to));self.assertEqual((got["scripts/one.txt"],got["scripts/two.txt"]),tuple(hashlib.sha256(b).hexdigest() for b in (b"mine",b"fixed by the game")))
        lost=made({"scripts/other.txt":b"o"},"v4.bsa");self.assertEqual({x["state"] for x in rework.carry(note,lost)["files"]},{"gone"})
        for bad,word in ((lost,"Nothing of the change"),(p,"itself"),(out,"itself")):
            with self.assertRaisesRegex(ValueError,word):rework.carry(note,bad,self.new(".bsa"),authorized=True)
    def test_the_parts_of_an_asset_stay_together(self):
        from tests.test_uetex import asset
        b,q=asset("DXT5",64,64,7,2);c,_=asset("DXT5",64,64,7,2,seed=9);files={"T.uasset":b"names","T.uexp":b,"T.ubulk":q,"one.txt":b"1"};p=self.dir/"v1.pak";repack.make(p,files,"pak-11");img=self.dir/"n.dds"
        from reverseforge import uetex
        img.write_bytes(uetex.dds(*asset("DXT5",64,64,7,2,seed=4)));note=rework.patch(p,self.dir/"Mod_P.pak",{"T.uasset":img},authorized=True)["receipt"];same=self.dir/"v2.pak";repack.make(same,{**files,"one.txt":b"2"},"pak-11");r=rework.carry(note,same,self.dir/"Mod2_P.pak",authorized=True);self.assertEqual((r["fits"],seen(inside.look(self.dir/"Mod2_P.pak"))),(3,seen(inside.look(self.dir/"Mod_P.pak"))))
        half=self.dir/"v3.pak";repack.make(half,{**files,"T.uexp":c},"pak-11");self.assertEqual({x["path"]:x["state"] for x in rework.carry(note,half)["files"]},{"T.uasset":"same, but another part of it is not","T.ubulk":"same, but another part of it is not","T.uexp":"changed since"})
    def test_a_kin_is_found_by_its_names(self):
        files={f"scripts/{i}.txt":b"text %d "%i*50 for i in range(6)};a,b=self.new(".bsa"),self.new(".bsa");repack.make(a,files,"bsa-105");repack.make(b,files,"bsa-105",packed=True);first=studies.study(a);n=studies.study(b)["near"];self.assertEqual((n["sha256"],n["same_names"],n["by"]),(first["sha256"],6,"names only"))
    def test_a_picture_gets_the_format_of_the_old_texture(self):
        try:from PIL import Image;import numpy  # noqa: F401
        except ImportError:self.skipTest("the textures extra is not installed")
        i=Image.new("RGB",(128,128));i.putdata([(x*2,y*2,90) for y in range(128) for x in range(128)]);i.save(self.dir/"n.png")
        for code in (b"DXT1",b"DXT5"):
            p=self.put(bsa([("textures\\a.dds",texture(64,64,7,b"\x11",code))],105),"one.bsa");out=self.new(".bsa");r=rework.edit(p,out,{"textures/a.dds":self.dir/"n.png"},authorized=True);t=r["changed"][0];self.assertEqual(t["differs_in"],{"width":[64,128],"height":[64,128],"mips":[7,8]});b=rework._one(out,"textures/a.dds")[2];self.assertEqual(b[84:88],code)
        # An archive of textures keeps the exact number of the format: sRGB stays sRGB, and what was not stays so.
        for n in (71,72,77):
            size=8 if n<77 else 16;p=self.put(ba2([("textures\\a.dds",bytes(256*size))],1,image=(64,64,1,n)),"one.ba2");out=self.new(".ba2");rework.edit(p,out,{"textures/a.dds":self.dir/"n.png"},authorized=True);self.assertEqual(repack.image(rework._one(out,"textures/a.dds")[2])[:4],(128,128,1,n))
    def test_the_commands(self):
        p=self.put(bsa(MOD,105),"one.bsa");new=self.put(texture(64,64,7,b"\x55"),"b.dds");c,d=self.run_cli("pack-study",p,"--limit","2");self.assertEqual((c,d["counts"]["texture"],len(d["rows"])),(0,2,2))
        c,d=self.run_cli("pack-plan",p,"textures/own/b.dds");self.assertEqual((c,d["written"]),(0,True));c,d=self.run_cli("pack-edit",p,self.dir/"two.bsa","--put","textures/own/b.dds",new,"--authorized");self.assertEqual((c,d["checks"]["original_unchanged"]),(0,True))
        c,d=self.run_cli("pack-check",self.dir/"two.bsa.receipt.json","--original",p);self.assertEqual((c,d["result"],d["original"]),(0,True,True))
class InTheGame(unittest.TestCase):
    """The changed archive goes into a linked game on the way of every mod, with a copy of what it replaces, and comes out again."""
    def test_in_and_out_again(self):
        from tests.test_v461 import Base as Games
        class Case(Games):
            def runTest(self):pass
        c=Case();c.setUp();self.addCleanup(c.doCleanups);data=c.folder/"Data";data.mkdir();old=bsa(MOD,105);(data/"own.bsa").write_bytes(old);made=c.dir/"made";made.mkdir();(c.dir/"b.dds").write_bytes(texture(64,64,7,b"\x55"))
        with mock.patch.dict(os.environ,{"REVERSEFORGE_HOME":str(c.dir/"home")}):r=rework.edit(data/"own.bsa",made/"own.bsa",{"textures/own/b.dds":c.dir/"b.dds"},authorized=True)
        before=c.tree()
        from reverseforge import artifacts
        file=artifacts.bring(c.root,made/"own.bsa",authorized=True,origin="test")["id"];p,done=c.put(file,into="Data");self.assertEqual([(x["path"],x["action"]) for x in p["rows"]],[("Data/own.bsa","replace")])
        self.assertEqual(hashlib.sha256((data/"own.bsa").read_bytes()).hexdigest(),r["to"]["sha256"]);c.out(done["install"]);self.assertEqual(c.tree(),before);self.assertEqual((data/"own.bsa").read_bytes(),old)
class SmallVbf(Base):
    def test_a_new_vbf_is_the_one_that_the_layout_asks_for(self):
        files=[("gamedata/Own/A.dds.phyre",NOISE*3),("gamedata/b.txt",b"x"*200_000),("c",b"")];out=self.dir/"n.vbf";repack.make(out,dict(files),"vbf");self.assertEqual(out.read_bytes(),vbf(files))
        for bad in ({"../x":b"1"},{"a\\b":b"1","a/b":b"2"},{"":b"1"}):
            with self.assertRaises(ValueError):repack.make(self.dir/"bad.vbf",bad,"vbf")
            self.assertFalse((self.dir/"bad.vbf").exists())

if __name__=="__main__":unittest.main()
