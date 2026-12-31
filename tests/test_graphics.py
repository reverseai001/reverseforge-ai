"""From a wish to a changed package, step by step. The packages are written by the tests; whether a game shows one is not tested here."""
import contextlib,hashlib,io,json,unittest
from unittest import mock
from reverseforge import cli,graphics,inside,memory,rework,studies
from tests.test_creation import bsa
from tests.test_nif import plain
from tests.test_packs import vbf
from tests.test_purpose import paint,pillow
from tests.test_repack import Base,texture

def files(d):
    """Two textures of one model, one of the interface, one that is used by nothing, and a text."""
    old=texture(64,64,7);color,_=rework.texture(paint(d/"c.png","color"),old,"textures/own/a.dds",use="color");normal,_=rework.texture(paint(d/"n.png","vectors"),old,"textures/own/a_n.dds",use="normal")
    return [("meshes\\own\\sheet.nif",plain()),("textures\\own\\a.dds",color),("textures\\own\\a_n.dds",normal),("textures\\own\\lone_big.dds",color),("textures\\interface\\map.dds",color),("notes\\own.txt",b"text")]
state=lambda r:{x["step"]:x["state"] for x in r["steps"]}
@unittest.skipUnless(pillow(),"needs Pillow and NumPy")
class Flow(Base):
    def setUp(self):super().setUp();self.all=files(self.dir);self.p=self.put(bsa(self.all,105),"own.bsa")
    def plan(self,wish="texturas 2x",name="work",p=None,**k):return graphics.plan(p or self.p,wish,self.dir/name,authorized=True,**k)
    def test_every_step_names_a_part_that_exists(self):
        import importlib
        for n,by in graphics.STEPS:
            for x in by.split(", "):m,f=x.split(".");self.assertTrue(hasattr(importlib.import_module("reverseforge."+m),f),x)
        self.assertEqual(len(graphics.STEPS),13)
    def test_from_the_wish_to_the_package(self):
        before=self.p.read_bytes();r=self.plan();self.assertEqual((r["textures"],r["feasible"]),(3,"part"));self.assertEqual({x["why"]:x["such_as"] for x in r["left_out"]},{"part of the interface, which is drawn for one size":["textures/interface/map.dds"]})
        self.assertEqual({t["path"].split("/")[-1]:(t["class"],t["trust"]) for t in r["examples"]}|{"lone_big.dds":0},{"a.dds":("cutout","sure"),"a_n.dds":("normal","sure"),"lone_big.dds":0});self.assertEqual([state(r)[k] for k in ("plan","extract","learn")],["done","waiting","waiting"]);self.assertFalse((self.dir/"work"/"result").exists());self.assertIn("closer to the original",r["steps"][5]["found"]["known"][0]["text"])
        r=graphics.run(self.dir/"work",authorized=True);self.assertEqual({v for k,v in state(r).items() if k!="feasible"},{"done"});self.assertEqual(self.p.read_bytes(),before);self.assertFalse(r["result"]["done_in_the_game"])
        new={x["path"]:x for x in studies.study(r["result"]["package"])["rows"]};self.assertEqual([(new["textures/"+n]["is"]["width"],new["textures/"+n]["is"]["format"]) for n in ("own/a.dds","own/a_n.dds","own/lone_big.dds","interface/map.dds")],[(128,"BC1"),(128,"BC1"),(128,"BC1"),(64,"BC1")])
        k=inside.PACKS["BSA"](__import__("pathlib").Path(r["result"]["package"]));got={x["path"].replace("\\","/"):b"".join(k.pieces(x)) for x in k.rows}
        for n in (0,4,5):self.assertEqual(got[self.all[n][0].replace("\\","/")],self.all[n][1])
        self.assertEqual(memory.expect("graphics","enlarge",size=len(before),format="BSA")["runs"],1);self.assertEqual(graphics.run(self.dir/"work",authorized=True),r);self.assertEqual(graphics.show(self.dir/"work"),r)
        # What was learned is there for the next plan, and holds no name.
        self.assertIn("earlier",self.plan(name="next")["steps"][1]["found"])
    def test_a_package_helps_another_one_without_an_equal_file(self):
        """The first one has models that say what its textures are. The second one has only textures, under other names and with other bytes."""
        named=lambda w:plain().replace(b"\\a.dds",b"\\"+w+b".dds").replace(b"\\a_n.dds",b"\\"+w+b"_q.dds");first=self.put(bsa([(f"meshes\\own\\{w}.nif",named(w.encode())) for w in "bcd"]+[("textures\\own\\b.dds",self.all[1][1])],105),"first.bsa")
        look=lambda name:{t["path"].split("/")[-1]:(t["class"],t["trust"],t["by"]) for t in graphics.load(self.dir/name)["textures"]};b=bytearray(self.all[2][1]);b[200]^=1;second=self.put(bsa([("textures\\other\\stone.dds",bytes(b)),("textures\\other\\stone_q.dds",bytes(b[:300])+b"\7"*(len(b)-300))],105),"second.bsa")
        self.plan(p=second,name="before");self.assertEqual({k:v[1] for k,v in look("before").items()},{"stone.dds":"likely","stone_q.dds":"unknown"});r=self.plan(p=first,name="one");self.assertEqual(r["steps"][3]["found"]["names_learned_from"],6)
        self.plan(p=second,name="after");self.assertEqual(look("after"),{"stone.dds":("color","likely",["name: a plain one, which is one thing in this engine","name: the plain one of its family"]),"stone_q.dds":("normal","likely",["name: q"])});self.assertEqual(studies.study(second)["from_memory"]["files"],2)
        with memory._open() as db:kept=json.dumps([dict(x) for x in db.execute("SELECT * FROM runs")])
        for x in ("own.bsa","textures/","a_n",str(self.dir)):self.assertNotIn(x,kept)
    def test_a_stopped_run_goes_on(self):
        self.plan();n=iter((False,True));r=graphics.run(self.dir/"work",authorized=True,stop=lambda:next(n));self.assertEqual((r["ready"],state(r)["change"],"result" in r),(1,"stopped",False));made=[]
        from reverseforge import upscale
        real=upscale.enlarge
        with mock.patch.object(upscale,"enlarge",lambda *a,**k:(made.append(1),real(*a,**k))[1]):r=graphics.run(self.dir/"work",authorized=True)
        self.assertEqual((len(made),r["ready"],state(r)["check"]),(2,3,"done"))
    def test_one_texture_that_fails_is_named_and_the_run_is_not_whole(self):
        from reverseforge import upscale
        self.plan();real=upscale.enlarge
        def enlarge(im,*,kind,**k):
            if kind=="normal":raise ValueError("does not work")
            return real(im,kind=kind,**k)
        with mock.patch.object(upscale,"enlarge",enlarge):r=graphics.run(self.dir/"work",authorized=True)
        self.assertEqual((state(r)["change"],r["ready"],r["failed"]),("part",2,[{"path":"textures/own/a_n.dds","problem":"does not work"}]))
        self.plan(name="b")
        with mock.patch.object(upscale,"enlarge",side_effect=ValueError("no")),self.assertRaisesRegex(ValueError,"No texture could be done"):graphics.run(self.dir/"b",authorized=True)
        self.assertEqual(state(graphics.show(self.dir/"b"))["change"],"failed")
    def test_what_is_not_possible_is_said_with_a_way_out(self):
        r=self.plan("melhore a iluminação e os shaders");self.assertEqual((r["feasible"],r["textures"]),("no",0));self.assertEqual({x["what"] for x in r["not_possible"]},{"light","shaders"});self.assertTrue(all(x["instead"] for x in r["not_possible"]));self.assertEqual({v for k,v in list(state(r).items())[5:]},{"not possible"})
        with self.assertRaisesRegex(ValueError,"cannot be carried out"):graphics.run(self.dir/"work",authorized=True)
        r=self.plan("texturas 2x com ia e DLSS","b");self.assertEqual({x["what"] for x in r["not_possible"]},{"upscaler","model"});self.assertEqual(r["textures"],3)
        self.assertIn("understood",self.plan("bom dia","c")["steps"][4]["found"]["why"]);self.assertEqual(self.plan(name="d",most=64)["feasible"],"no")
        v=self.put(vbf([(n.replace("\\","/"),c) for n,c in self.all]),"own.vbf")
        with mock.patch.object(graphics.repack,"WRITES",()):r=self.plan(name="e",p=v)
        self.assertEqual(r["feasible"],"no");self.assertIn("not written here",r["steps"][4]["found"]["why"])
    def test_what_changed_meanwhile_is_not_used(self):
        self.plan();f=self.dir/"work"/graphics.PLAN;t=f.read_text(encoding="utf-8");f.write_text(t.replace('"scale": 2','"scale": 4'),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"changed by hand"):graphics.run(self.dir/"work",authorized=True)
        f.write_text(t,encoding="utf-8",newline="\n");self.p.write_bytes(self.p.read_bytes()+b"x")
        with self.assertRaisesRegex(ValueError,"not the one of the plan"):graphics.run(self.dir/"work",authorized=True)
        for a in ({"authorized":False},{"authorized":True,"most":1}):
            with self.assertRaises(ValueError):graphics.plan(self.p,"2x",self.dir/"z",**a)
        with self.assertRaisesRegex(ValueError,"new folder"):self.plan()
        with self.assertRaisesRegex(ValueError,"no plan"):graphics.show(self.dir)
    def test_the_commands(self):
        def go(*a):
            with contextlib.redirect_stdout(io.StringIO()) as o:self.assertEqual(cli.main([str(x) for x in a]),0)
            return json.loads(o.getvalue())
        f=self.dir/"work";self.assertEqual(go("graphics-plan",self.p,"texturas 2x",f,"--authorized")["textures"],3);r=go("graphics-run",f,"--device","cpu","--authorized");self.assertEqual(r["ready"],3);self.assertEqual(go("graphics-show",f),r)
if __name__=="__main__":unittest.main()
