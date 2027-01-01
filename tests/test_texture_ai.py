"""The list of models, the two ways to compare pictures, normal maps, and the advice. Needs Pillow and NumPy, no PyTorch and no model file."""
import json,re,tempfile,unittest
from pathlib import Path
from unittest import mock
try:
    import numpy as np
    from PIL import Image
except ImportError:np=None
from reverseforge import memory,texture_advice as advice,texture_maps as maps,upscale
NUMBERS=lambda error,unlike,detail,**x:{"kind":"color","scale":2,"stored":"bc1","tones":"source","family":"all","textures":20,"error":error,"ssim":.8,"unlike":unlike,"detail":detail,"closer":.9,"faults":{},**x}
def table(*rows,**speed):return {"schema_version":1,"methods":{m:{"seconds_for_a_megapixel":{"x2":s,"x4":s}} for m,s in speed.items()},"rows":[{**r,"method":m} for m,r in rows]}

class TheList(unittest.TestCase):
    def test_every_model_says_where_it_is_from_and_what_it_may_do(self):
        d=json.loads(upscale.CATALOG.read_text(encoding="utf-8"));self.assertRegex(d["version"],r"^\d{4}-\d\d-\d\d$");ids=[m["id"] for m in d["models"]];self.assertEqual(len(ids),len(set(ids)))
        for m in d["models"]:
            with self.subTest(m["id"]):
                self.assertRegex(m["sha256"],r"^[0-9a-f]{64}$");self.assertGreater(m["size"],0);self.assertTrue(m["url"].startswith("https://") and m["page"].startswith("https://"))
                self.assertIn(m["origin"],("stated","unclear","mixed"));self.assertTrue(m["license"] and m["architecture"] and m["made_for"]);self.assertEqual(m["id"] in ("ultrasharp-v2","ultrasharp-v2-lite"),bool(re.search(r"(?i)\bNC\b|non.?commercial|research only",m["license"])),"only the two that the owner asked for, and the advice says it")
                self.assertTrue(set(m["for"])<=set(upscale.CLASSES));self.assertNotIn("data",m["for"]);self.assertNotIn("ui",m["for"])
        self.assertEqual(("pbrify-v4","pbrify-span-v4"),upscale.DEFAULT);self.assertEqual({"CC0-1.0"},{upscale.MODELS[m]["license"] for m in upscale.DEFAULT},"a setup brings only what anybody may use")
        for x in d["looked_at_and_left_out"]:self.assertTrue(x["why_not"])
    def test_a_model_is_only_taken_for_what_it_was_made_for(self):
        ok=lambda kind,model,backend="model",scale=2:upscale.check(kind,scale,backend,"mirror",model=model)
        ok("color","pbrify-v4");ok("normal","normal-rg0");ok("color","x4plus","realesrgan")
        for bad in (("data","pbrify-v4"),("normal","pbrify-v4"),("color","normal-rg0"),("color","x4plus"),("color","pbrify-v4","realesrgan"),("color","no-such-model"),("color",None),("color","pbrify-normal-v3")):
            with self.subTest(bad),self.assertRaises(ValueError):ok(*bad)
        with self.assertRaises(ValueError):upscale.match("hdcube-compact",4)

@unittest.skipIf(np is None,"NumPy and Pillow are needed")
class Pictures(unittest.TestCase):
    def setUp(self):
        r=np.random.default_rng(3);a=r.normal(size=(128,128));f=np.fft.rfft2(a);y=np.fft.fftfreq(128)[:,None];x=np.fft.rfftfreq(128);self.h=np.fft.irfft2(f/(.02+np.hypot(x,y))**1.3,(128,128));self.h=(self.h-self.h.mean())/self.h.std()
        self.c=np.clip(128+40*self.h[...,None]+np.array([8,0,-8]),0,255).astype(np.uint8)
    def test_sharpness_and_sameness_are_two_things(self):
        from reverseforge import looks
        same=looks.both(self.c,self.c);self.assertEqual((0,0,1,1),(same["error"],same["unlike"],same["ssim"],same["detail"]))
        soft=np.asarray(Image.fromarray(self.c).resize((32,32),Image.Resampling.BOX).resize((128,128),Image.Resampling.BICUBIC));moved=np.roll(self.c,(9,5),(0,1));a,b=looks.both(self.c,soft),looks.both(self.c,moved)
        self.assertLess(a["error"],b["error"]);self.assertGreater(a["unlike"],b["unlike"]);self.assertLess(a["detail"],.6);self.assertAlmostEqual(1,b["detail"],1)  # the same surface elsewhere: wrong in each pixel, right as a surface
        with self.assertRaises(ValueError):looks.both(self.c,self.c[:64])
    def normal(self,up):
        y,x=np.gradient(self.h*3);v=np.dstack([-x,y if up else -y,np.ones_like(x)]);v/=np.sqrt((v**2).sum(2,keepdims=True));return np.round((v+1)*127.5).astype(np.uint8)
    def test_the_green_of_a_normal_map_is_read_from_its_pixels(self):
        self.assertEqual("up",maps.green(self.normal(True))["points"]);self.assertEqual("down",maps.green(self.normal(False))["points"]);self.assertIsNone(maps.green(np.full((64,64,3),(128,128,255),np.uint8))["points"])
        up,down=maps.green(self.normal(True)),maps.green(self.normal(False));self.assertEqual("DirectX",maps.vote([down]*9+[up])["named"]);self.assertIsNone(maps.vote([down]*3)["green"]);self.assertIsNone(maps.vote([down]*5+[up]*4)["green"])
    def test_channels_lie_as_an_engine_wants_them(self):
        g=lambda v:np.full((8,8),v,np.uint8);a,told=maps.pack({"roughness":g(200),"metallic":g(10)},"orm");self.assertEqual([255,200,10],a[0,0].tolist());self.assertEqual(["ao"],told["filled_with_a_plain_value"])
        a,_=maps.pack({"roughness":g(200),"metallic":g(10)},"unity");self.assertEqual([10,10,10,55],a[0,0].tolist())
        with self.assertRaises(ValueError):maps.pack({"roughness":g(1),"ao":np.zeros((4,4),np.uint8)},"orm")
        with self.assertRaises(ValueError):maps.make(self.c,"normal",net=None)

@unittest.skipIf(np is None,"NumPy and Pillow are needed")
class Trial(Pictures):
    def test_one_command_gives_numbers_files_and_a_page(self):
        from reverseforge import texture_trial as trial
        with tempfile.TemporaryDirectory() as t:
            t=Path(t);Image.fromarray(self.c).save(t/"my secret name.png");Image.fromarray(self.normal(False)).save(t/"n.png")
            with mock.patch.object(upscale,"found",lambda:[]):
                r=trial.run(t/"my secret name.png",t/"out",form="bc3",normal=t/"n.png",control=True,authorized=True);self.assertEqual(["lanczos"],[m["method"] for m in r["methods"]]);m=r["methods"][0];self.assertEqual(("bc3",9),(m["stored_as"],m["mipmaps"]));self.assertGreater(m["unlike"],0)
                report=(t/"out/report.json").read_text(encoding="utf-8");self.assertNotIn("secret",report);self.assertNotIn(str(t),report);html=(t/"out/preview.html").read_text(encoding="utf-8");self.assertIn('"green": "down"',html);self.assertNotRegex(html,r"(?:src|href)=.?https?:")
                for bad in ({"models":["pbrify-v4"]},{"models":["normal-rg0"]},{"authorized":False},{}):
                    with self.subTest(bad),self.assertRaises(ValueError):trial.run(t/"n.png",t/"other",**{"authorized":True,**bad})
                self.assertFalse((t/"other").exists())
            trial.page(t/"p.html",{"</script><b>":Image.new("RGB",(4,4))});self.assertNotIn("</script><b>",(t/"p.html").read_text(encoding="utf-8"))
            with self.assertRaises(ValueError):trial.page(t/"p.html",{"a":Image.new("RGB",(4,4))},normal=Image.new("RGB",(4,4)))

class Advice(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);p=mock.patch.object(memory,"home",lambda:Path(t.name));p.start();self.addCleanup(p.stop)
    def ask(self,d,*a,**k):
        with mock.patch.object(advice,"results",lambda:d):return advice.advise(*a,**k)
    def three(self):return table(("lanczos",NUMBERS(5,.20,.4)),("pbrify-v4",NUMBERS(6,.100,.9)),("pbrify-span-v4",NUMBERS(6,.104,.9)),("lsdirplus-c",NUMBERS(6.2,.15,.8)),("hdcube",NUMBERS(5.5,.05,1,faults={"halo":.5,"seam":.2})),("x4plus",NUMBERS(9,.04,1)),**{"lanczos":.1,"pbrify-v4":50,"pbrify-span-v4":2,"lsdirplus-c":1,"hdcube":20,"x4plus":20})
    def test_the_wish_decides_and_not_one_number(self):
        d=self.three();self.assertEqual("pbrify-v4",self.ask(d,"color",form="DDS BC1",goal="faithful")["method"],"an exact method is the control and no remaster");self.assertEqual((None,True),tuple(self.ask(d,"color",form="DDS BC1",goal="faithful",only_here=True)[k] for k in ("method","keep_original")),"without a model the original stays");r=self.ask(d,"color",form="DDS BC1",goal="detailed")
        self.assertEqual(("pbrify-span-v4","model","inferred","public textures"),(r["method"],r["backend"],r["state"],r["measured_on"]));self.assertIn("pbrify-v4",r["why"])  # as good, and far cheaper; the ones with faults or moved colors are not proposed
        self.assertEqual("lsdirplus-c",self.ask(d,"color",form="BC1",goal="fast")["method"]);self.assertEqual("pbrify-v4",self.ask(d,"color",form="BC1",here=("pbrify-v4",),only_here=True)["method"]);self.assertIsNone(self.ask(d,"color",form="BC1",only_here=True)["method"])
    def test_what_was_not_measured_is_a_hypothesis(self):
        d=self.three();r=self.ask(d,"color",form="BC7");self.assertEqual("hypothesis",r["state"]);self.assertIn("stored as bc1, not bc7",r["far"]);self.assertEqual("inferred",self.ask(d,"cutout",form="DXT5")["state"])
        self.assertEqual("hypothesis",self.ask(d,"normal",form="BC5")["state"])
        d["rows"]+=[{**r,"family":"masonry"} for r in d["rows"]];ask=lambda name:self.ask(d,"color",form="BC1",name=name)
        r=ask("wood_floor.dds");self.assertEqual("hypothesis",r["state"]);self.assertIn("no wood was among",str(r["far"]));self.assertEqual(("inferred",[]),(ask("brick.dds")["state"],ask("brick.dds")["far"]));self.assertIn("does not say its material",str(ask("t_0012.dds")["notes"]))
        r=self.ask(d,"color",form="BC1",goal="remaster");self.assertEqual(("ultrasharp-v2","hypothesis"),(r["method"],r["state"]),"nobody measured it in this table");self.assertIn("no measurement",r["chosen_by"]);self.assertIn("NC",str(r["notes"]))
        r=self.ask(d,"color",form="BC1",goal="remaster",here=("pbrify-span-v4",));self.assertEqual("pbrify-span-v4",r["method"]);self.assertIn("UltraSharpV2",str(r["notes"]));self.assertEqual("lanczos",self.ask(d,"ui",goal="remaster")["method"])
        r=self.ask(d,"color",form="BC1",goal="creative");self.assertIn("makes up",str(r["notes"]));self.assertNotEqual("lanczos",r["method"])
        for kind in ("data","ui"):r=self.ask(d,kind);self.assertEqual(("lanczos","confirmed"),(r["method"],r["state"]))
        for bad in (("colour",{}),("color",{"scale":3}),("color",{"goal":"best"})):
            with self.assertRaises(ValueError):self.ask(d,bad[0],**bad[1])
    def test_finer_bumps_and_exact_directions_are_two_wishes(self):
        row=lambda g,u:NUMBERS(5,u,.9,kind="normal",stored="bc5",degrees=g);d=table(("lanczos",row(5,.3)),("normal-rg0",row(5.8,.1)),("normal-rg0-bc7",row(9,.05)),**{"lanczos":.1,"normal-rg0":9,"normal-rg0-bc7":9})
        self.assertEqual("lanczos",self.ask(d,"normal",form="BC5",goal="faithful")["method"]);r=self.ask(d,"normal",form="BC5");self.assertEqual("normal-rg0",r["method"]);self.assertIn("less exact",str(r["notes"]))  # the third turns too many directions
    def test_each_model_of_the_list_tells_what_was_measured_of_it(self):
        with mock.patch.object(advice,"results",lambda:{**self.three(),"maps":[{"map":"normal","method":"pbrify-normal-v3","degrees":9.7},{"map":"normal","method":"flat","degrees":7.2}]}):
            r,=advice.known("hdcube");self.assertEqual(([.05,.20],{"halo":.5,"seam":.2}),(r["unlike"],r["faults"]));self.assertEqual(7.2,advice.known("pbrify-normal-v3")[0]["beside_it"][0]["degrees"]);self.assertEqual([],advice.known("nomosuni-dat2"))
    def test_a_comparison_teaches_every_later_game_without_names(self):
        row=lambda m,e,u,i:{"path":f"secret/stone_{i}.dds","model":None if m=="lanczos" else m,"scale":2,"pixels":4096*(i+1),"seconds":.01,"device":"gpu","tones":"source","reference":{"mean_difference":e,"ssim":.8,"unlike":u,"detail":.7}}
        rows=[row(*x,i) for i in range(4) for x in (("lanczos",5,.2),("lsdirplus-c",5.5,.08),("pbrify-span-v4",5.5,.12))];self.assertEqual(12,advice.learned([*rows,{"problem":"x"}],form_of=lambda p:"DDS BC1"))
        r=self.ask(self.three(),"color",form="BC3",name="stone_wall.dds");self.assertEqual(("lsdirplus-c","confirmed","comparisons on this computer"),(r["method"],r["state"],r["measured_on"]));self.assertEqual("pbrify-span-v4",self.ask(self.three(),"color",form="BC7")["method"])
        self.assertNotIn("secret",json.dumps(memory.export()));self.assertIn("masonry",json.dumps(memory.export()));advice.chosen("hdcube",2);self.assertIn("HDcube",str(self.ask(self.three(),"color",form="BC1")["notes"]))
    def test_a_family_comes_from_one_clear_word(self):
        self.assertEqual(["masonry","wood",None,None],[advice.family(n) for n in ("old_stone_wall_02","WoodFloor066A","metal_wood_door","face_01")])

if __name__=="__main__":unittest.main()
