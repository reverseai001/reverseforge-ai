"""Files of PhyreEngine, the textures of Final Fantasy X/X-2 HD and XII among them. No file of a game was read here."""
import json,struct,unittest
from pathlib import Path
from reverseforge import assets,dds,graphics,inside,phyre,rework,studies
from tests.phyre_files import texture
from tests.test_packs import vbf
from tests.test_purpose import paint,pillow
from tests.test_repack import Base

def some(form,w,h,n,seed=1):return bytes((i*7+seed)%251 for i in range(phyre._chain(form,w,h,n)))
class Files(Base):
    def test_every_format_goes_out_and_back(self):
        for form in phyre.FORMATS:
            for n,whole in ((1,True),(6,True),(6,False)):
                with self.subTest(form,n=n,whole=whole):
                    px=some(form,32,16,n);b=texture(form,32,16,n,px,whole=whole);f=phyre.File(b);self.assertEqual(bytes(f),b);d=phyre.dds(f);x=assets.dds(d);self.assertEqual((x["width"],x["height"],x["mips"]),(32,16,n));self.assertEqual(bytes(phyre.put(phyre.File(b),d)),b)
                    self.assertEqual(f.holds(),{"PAssetReference":1,"PTexture2D":1});self.assertEqual({k:v for k,v in assets.one(b,{}).items() if k in ("what","width","height","mips")},{"what":"texture","width":32,"height":16,"mips":n})
        self.assertEqual(phyre.dds(phyre.File(texture("ARGB8",1,1,1,b"\1\2\3\4")))[-4:],b"\3\2\1\4")
    def test_another_size_is_told_where_the_old_one_was(self):
        for whole in (True,False):
            b=texture("DXT5",32,16,6,some("DXT5",32,16,6),whole=whole);big=phyre.dds(phyre.File(texture("DXT5",64,32,7,px:=some("DXT5",64,32,7,3))));new=bytes(phyre.put(phyre.File(b),big));self.assertEqual(new,texture("DXT5",64,32,7,px,whole=whole));self.assertEqual(phyre.File(new).head["texture_bytes"],phyre._chain("DXT5",64,32,7 if whole else 1))
        one=texture("DXT1",32,32,1,some("DXT1",32,32,1));self.assertEqual(phyre.find(phyre.put(phyre.File(one),phyre.dds(phyre.File(texture("DXT1",64,64,1,some("DXT1",64,64,1))))))["last"],6)
        for make,why in ((lambda:phyre.put(phyre.File(one),phyre.dds(phyre.File(texture("DXT1",32,32,6,some("DXT1",32,32,6))))),"one level"),(lambda:phyre.put(phyre.File(texture("DXT1",32,32,6,some("DXT1",32,32,6),last=9)),phyre.dds(phyre.File(one))),"has to stay|have to stay"),
            (lambda:phyre.put(phyre.File(one),phyre.dds(phyre.File(texture("DXT5",32,32,1,some("DXT5",32,32,1))))),"another format"),(lambda:phyre.put(phyre.File(one),phyre.dds(phyre.File(one))[:-1]),"shorter or longer")):
            with self.assertRaisesRegex(ValueError,why):make()
    def test_what_is_refused(self):
        px=some("DXT1",32,32,6);good=texture("DXT1",32,32,6,px)
        for b,why in ((b"PHYR"+good[4:],"console"),(texture("DXT1",32,32,6,px,platform=b"\0MNG"),"another system"),(good[:-1],"not handled"),(good+b"\0","not handled"),(good[:200],"damaged|not handled"),(b"RYHP","damaged"),(texture("DXT1",32,32,6,px,more=(("PTexture2D",22),)),"no single")):
            with self.assertRaisesRegex(ValueError,why):phyre.dds(phyre.File(b))
            self.assertNotIn("width",assets.one(b,{}))
        self.assertEqual(assets.one(texture("DXT1",32,32,6,px,more=(("PMesh",8),)),{})["what"],"model")
        for i in range(0,len(good)-len(px)):
            bad=good[:i]+bytes([good[i]^255])+good[i+1:]
            try:phyre.dds(phyre.File(bad))
            except ValueError:pass
class InAPackage(Base):
    @unittest.skipUnless(pillow(),"needs Pillow and NumPy")
    def test_why_some_are_no_texture_is_told_in_counts(self):
        px=some("DXT5",32,16,6);p=self.put(vbf([("a/secret_crystal.dds.phyre",texture("DXT5",32,16,6,px)),("a/crystal2.dds.phyre",texture("DXT5",32,16,6,px,platform=b"\0MNG")),("a/crystal.dae.phyre",texture("DXT5",32,16,6,px,more=(("PTexture2D",22),))),("a/other.dds.phyre",b"RYHP")]),"odd.vbf")
        from reverseforge import vbf as v
        d=v.odd(p,look="crystal")["phyre"];self.assertEqual((d["found"],d["looked_at"],d["textures_read"],d["formats"],sorted(sum(x.values()) for x in d["others"].values())),(3,3,1,{"DXT5":1},[1,1]));self.assertNotIn("secret",json.dumps(d));self.assertIn(".dds.phyre",json.dumps(d["others"]));self.assertNotIn("phyre",v.odd(p))
    def test_from_a_vbf_to_a_picture_and_back(self):
        from PIL import Image
        t=Path(self.dir/"t.dds");dds.write(Image.open(paint(self.dir/"c.png","color")).convert("RGBA"),t,kind="color",format="bc3",header="legacy",mips=True);d=t.read_bytes();x=assets.dds(d);px=d[128:];b=texture("DXT5",x["width"],x["height"],x["mips"],px);name="gamedata/ps3data/own/picture.dds.phyre";p=self.put(vbf([(name,b),("own/other.txt",b"words")]),"own.vbf")
        plan=rework.plan(p,name);self.assertEqual((plan["file"]["what"],plan["texture"]["as"],plan["written"]),("texture","bc3",True));r=rework.picture(p,name,self.dir,authorized=True);self.assertEqual((r["width"],r["height"]),(x["width"],x["height"]))
        out=self.dir/"new.vbf";r=rework.edit(p,out,{name:Path(r["path"])},authorized=True);self.assertEqual(r["changed"][0]["differs_in"],{});self.assertEqual(rework._one(out,"own/other.txt")[2],b"words");new=phyre.File(rework._one(out,name)[2]);self.assertEqual(phyre.find(new)["levels"],x["mips"])
        g=graphics.plan(p,"2x todas as texturas",self.dir/"work",authorized=True);self.assertEqual([y["path"] for y in g["examples"]],[name]);r=graphics.run(self.dir/"work",authorized=True);y=next(y for y in studies.study(Path(r["result"]["package"]))["rows"] if y["path"]==name)["is"];self.assertEqual((y["width"],y["height"],y["mips"]),(2*x["width"],2*x["height"],x["mips"]+1))
    def test_the_check_on_the_computer_of_the_owner_counts_and_names_nothing(self):
        import importlib.util
        m=importlib.util.spec_from_file_location("local_games",Path(__file__).resolve().parents[1]/"scripts/local-games.py");g=importlib.util.module_from_spec(m);m.loader.exec_module(g);px=some("DXT5",32,16,6)
        p=self.put(vbf([("a/secret.dds.phyre",texture("DXT5",32,16,6,px)),("a/b.dds.phyre",texture("DXT5",32,16,6,px,whole=False)),("a/c.dae.phyre",texture("DXT1",4,4,1,some("DXT1",4,4,1),more=(("PMesh",8),))),("a/d.dds.phyre",b"PHYR"+bytes(99)),("a/e.txt",b"x")]),"own.vbf");r=g.phyres([(p,"VBF")])
        self.assertEqual((r["models"]["files"],r["models"]["parts"]),(1,0));self.assertEqual((r["listed"],r["looked_at"],r["same_bytes"],r["textures_back"],dict(r["formats"]),dict(r["size_told_as"]),sum(r["not_read"].values())),(4,4,3,2,{"DXT5":2},{"all levels":1,"first level":1},2));self.assertNotIn("secret",str(r))
if __name__=="__main__":unittest.main()
