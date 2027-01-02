"""The five faults that the owner's validation of 2027-01-01 found, each with its test, and what came with them: profiles, models that a person brings, DDS as before, and taking results away. All pictures and files are made here."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge import jobs,projects,texture_kinds as kinds,texture_names as names,texture_profiles as profiles,texture_runs as runs,texture_sets as sets,upscale,worker
from tests.test_v510 import flat,noise,np

class Names(unittest.TestCase):
    def one(self,*paths):return {p:x["material"] for p,x in names.groups(paths).items()}
    def test_maps_of_one_material_stand_together(self):
        for v in (("stone/albedo.png","stone/ao_approx.png","stone/height.png","stone/metallic.png","stone/normal.png","stone/roughness.png"),("a/Bricks001_1K-JPG_Color.jpg","a/Bricks001_1K-JPG_NormalGL.jpg","a/Bricks001_1K-JPG_AmbientOcclusion.jpg","a/Bricks001_1K-JPG.png"),
                ("b/brick_wall_001_diffuse_1k.jpg","b/brick_wall_001_nor_gl_1k.png","b/brick_wall_001_arm_1k.png"),("T_Rock_D.png","T_Rock_N.png","T_Rock_R.png","T_Rock_ORM.png"),("wood.png","wood_base_color.png","wood_ambient_occlusion.png","wood_metallicRoughness.png"),("c1004_01.dds","c1004_01_n.dds")):
            with self.subTest(v[0]):self.assertEqual(1,len(set(self.one(*v).values())),self.one(*v))
    def test_different_things_stay_apart(self):
        for v in (("a_01_d.png","a_02_d.png"),("metal.png","wood.png","stone.png"),("n.png","d.png"),("x/albedo.png","y/albedo.png"),("man_m.png","man_f.png"),("rock_diffuse_1k.png","rock_diffuse_2k.png")):
            with self.subTest(v[0]):self.assertEqual(len(v),len(set(self.one(*v).values())),self.one(*v))
    def test_what_a_map_is_and_what_lies_in_its_channels(self):
        f=lambda n:(lambda x:(x["map"],x["as"]))(names.part(n));self.assertEqual([("roughness","roughness"),("metallic","metalness"),("ao","ambient occlusion"),("height","height"),("color","albedo"),("color","diffuse"),("normal","normal, green down (DirectX)"),("emissive","emissive"),("opacity","opacity"),("roughness","gloss")],[f("x_"+w+".png") for w in ("rough","Metalness","ao","height","albedo","diff","NormalDX","emissive","opacity","gloss")])
        self.assertEqual({"r":"ao","g":"roughness","b":"metallic"},names.part("x_orm.dds")["channels"]);self.assertEqual({"g":"roughness","b":"metallic"},names.part("x_metallicRoughness.png")["channels"])
        for n in ("x_m.png","x_b.png","x_s.png"):self.assertIsNone(names.part(n)["map"],"makers use this letter for several maps")

@unittest.skipIf(np is None,"needs Pillow and numpy")
class Work(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.base=Path(t.name).resolve();p=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"home"),"REVERSEFORGE_MODELS":str(self.base/"models")});p.start();self.addCleanup(p.stop);self.root=self.base/"p";projects.init(self.root,"um","Um",authorized=True)
    def material(self,folder=None,side=16):
        f=folder or self.base/"stone_wall";noise(f/"albedo.png",1,(side,side));flat(f/"normal.png",(128,128,255),(side,side))
        for i,n in enumerate(("roughness","metallic","height","ao_approx")):flat(f/f"{n}.png",(40+i,)*3,(side,side))
        return f
    def take(self,f):i=self.ident=sets.add(self.root,f,authorized=True)["id"];sets.scan(self.root,i,authorized=True);return i
    def here(self,*v):return patch("reverseforge.upscale.found",lambda:list(v))
    def plan(self,*here,ai=True):
        with self.here(*here):return sets.plan(self.root,self.ident,ai=ai)
    def test_fault_1_each_map_keeps_its_own_kind(self):
        f=self.material();want={"albedo.png":"color","normal.png":"normal","roughness.png":"roughness","metallic.png":"metallic","height.png":"height","ao_approx.png":"ao"};r=upscale.classify(f,authorized=True);self.assertEqual(want,{x["path"]:x["map"]["value"] for x in r["files"]});self.assertEqual({"data"},{x["class"] for x in r["files"] if x["path"] not in ("albedo.png","normal.png")},"how it is made is another question")
        i=self.take(f);v={x["path"]:x for x in kinds.listed(self.root,i)["files"]};self.assertEqual(want,{k:x["map"]["value"] for k,x in v.items()});self.assertEqual(("metalness","albedo"),(v["metallic.png"]["as"],v["albedo.png"]["as"]))
        self.assertEqual(["metallic.png"],[x["path"] for x in kinds.listed(self.root,i,map="metalness")["files"]]);self.assertEqual([1,0],[kinds.listed(self.root,i,map=m)["total"] for m in ("albedo","diffuse")]);sets.settle(self.root,i,maps="exact");g=next(x for x in self.plan()["groups"] if x["class"]=="data");self.assertEqual({"roughness":1,"metalness":1,"height":1,"ambient occlusion":1},g["maps"])
    def test_fault_2_six_maps_are_one_material(self):
        f=self.material();self.assertEqual([6],[x["maps"] for x in upscale.classify(f,authorized=True)["materials"]]);i=self.take(f)
        with sets.closing(sets._db(self.root,i)) as db:self.assertEqual([6],[n for n, in db.execute("SELECT count(*) FROM files GROUP BY material")]);db.execute("UPDATE files SET material=path");db.commit()
        sets.scan(self.root,i,authorized=True)  # a list of an earlier version is put right, without looking at a picture again
        with sets.closing(sets._db(self.root,i)) as db:self.assertEqual([6],[n for n, in db.execute("SELECT count(*) FROM files GROUP BY material")])
        kinds.correct(self.root,i,{"object":"walls","stuff":"stone"},paths=["albedo.png"]);self.assertEqual({("walls","stone")},{(x["object"]["value"],x["stuff"]["value"]) for x in kinds.listed(self.root,i)["files"]},"what is said of one map holds for the others")
    def test_three_answers_do_not_depend_on_each_other(self):
        f=self.base/"g";noise(f/"stone_wall_diffuse.png",1);noise(f/"wood_floor_albedo.png",2);noise(f/"rusty_metal.png",3);v={x["path"]:x for x in upscale.classify(f,authorized=True)["files"]};a=v["stone_wall_diffuse.png"];self.assertEqual(("color","stone","walls"),tuple(a[k]["value"] for k in ("map","stuff","object")));self.assertEqual(("color","wood","ground"),tuple(v["wood_floor_albedo.png"][k]["value"] for k in ("map","stuff","object")))
        self.assertEqual((None,"metal"),(v["rusty_metal.png"]["class"],v["rusty_metal.png"]["stuff"]["value"]),"a colored picture of rust is no metalness map")
    def test_fault_3_no_plan_takes_real_esrgan_by_itself(self):
        i=self.take(self.material());p=sets.load(self.root,i)["plan"];self.assertEqual(("auto","remaster","keep"),(p["model"],p["goal"],p["maps"]));self.assertNotIn("x4plus",json.dumps(p))
        p=self.plan("x4plus","x2plus");self.assertEqual([],p["groups"]);self.assertEqual({"no_model":1,"map_kept":5},{x["why"]:x["files"] for x in p["left_out"]})
        with self.here("x4plus"),self.assertRaisesRegex(ValueError,"keep their original"):runs.begin(self.root,i,authorized=True,device="cpu",ai=True)
        self.assertEqual(["pbrify-span-v4"],[g["model"] for g in self.plan("x4plus","pbrify-span-v4")["groups"]]);g,=self.plan("realistic-rescaler","x4plus")["groups"];self.assertEqual(("realistic-rescaler",4,2),(g["model"],g["native_scale"],g["scale"]));self.assertIn("then reduced to 2x",g["by"])
        sets.settle(self.root,i,model="x4plus");self.assertEqual(["x4plus"],[g["model"] for g in self.plan("x4plus")["groups"]],"who names it gets it");sets.settle(self.root,i,model="x2plus",scale=4);self.assertEqual([],self.plan("x2plus","x4plus")["groups"],"and it is not exchanged at 4x")
    def test_plans_of_earlier_versions_stay_as_they_were(self):
        i=self.take(self.material());d=sets.load(self.root,i);d["plan"]={"scale":2,"method":"best","format":"same","off":[],"model":"x4plus","tones":"source"};sets._save(self.root,d);self.assertEqual({"color":"x4plus","normal":None,"data":None},{g["class"]:g["model"] for g in self.plan("x4plus")["groups"]})
    def test_fault_4_the_four_models_stand_in_one_flow(self):
        r=upscale.models();self.assertEqual({"ultrasharp-v2","pbrify-v4","pbrify-span-v4","realistic-rescaler"},{m["id"] for m in r["models"][:4]});self.assertEqual([1,2,3,4],[m["first"] for m in r["models"][:4]]);g=next(m for m in r["models"] if m["id"]=="pbrify-normal-v3");self.assertEqual("makes a map",g["group"])
        for m in r["first"]:
            with self.subTest(m):self.assertTrue(profiles.fits(m,"color",4) and profiles.fits(m,"cutout",2));self.assertEqual([m],[g["model"] for g in (self.take(self.material()),self.plan(m,"x4plus"))[1]["groups"]])
        with self.assertRaisesRegex(ValueError,"enlarges nothing"):profiles.edit("meu",models=["pbrify-normal-v3"])
    def test_fault_5_lanczos_is_beside_the_models_only_when_asked(self):
        i=self.take(self.material())
        with self.here("x4plus","pbrify-v4","ultrasharp-v2"):
            self.assertEqual(["ultrasharp-v2","pbrify-v4","x4plus","x4plus-tones"],runs.methods(self.root,i,ai=True)["methods"]);self.assertEqual(["lanczos","pbrify-v4"],runs.methods(self.root,i,ai=True,control=True,models=["pbrify-v4"])["methods"])
            with self.assertRaisesRegex(ValueError,"hdcube"):runs.methods(self.root,i,ai=True,models=["hdcube"])
    def test_a_person_brings_a_model(self):
        f=self.base/"4x_RealisticRescaler_mine.pth";f.write_bytes(b"own bytes");bring=lambda **k:upscale.bring(f,**{"authorized":True,**k});self.addCleanup(upscale.found)
        for k,why in (({"authorized":False},"authorization"),({},"license"),({"license":"only for me"},"--scale")):
            with self.subTest(why),self.assertRaisesRegex(ValueError,why):bring(**k)
        r=bring(license="only for me",scale=4);self.assertEqual("realistic-rescaler",r["stands_for"]);self.assertIn(r["id"],upscale.found());self.assertEqual(b"own bytes",upscale.weights(r["id"]).read_bytes());self.take(self.material());g,=sets.plan(self.root,self.ident,ai=True)["groups"];self.assertEqual(r["id"],g["model"])
        (self.base/"models"/f.name).write_bytes(b"OTHERbyte");self.assertRaisesRegex(ValueError,"SHA-256",upscale.weights,r["id"])
        # One of the list is known by its bytes, whatever its name is.
        m={**upscale.MODELS["ultrasharp-v2"],"size":4,"sha256":hashlib.sha256(b"four").hexdigest()};g=self.base/"any.safetensors";g.write_bytes(b"four")
        with patch.dict(upscale.MODELS,{"ultrasharp-v2":m}):r=upscale.bring(g,authorized=True);self.assertEqual(("known","ultrasharp-v2","CC-BY-NC-SA-4.0"),(r["status"],r["id"],r["license"]));self.assertTrue((self.base/"models"/m["file"]).is_file())
        with self.assertRaises(ValueError):upscale.bring(self.base/"none.exe",authorized=True)
        (self.base/"models"/upscale.OWN).write_text("{broken",encoding="utf-8");upscale.found();self.assertFalse([k for k in upscale.MODELS if k.startswith("own-")])
    def test_the_eyes_of_a_person_decide(self):
        f=self.base/"casa";noise(f/"stone_wall_albedo.png",1);noise(f/"wood_floor_albedo.png",2);noise(f/"npc_face_d.png",3)
        profiles.edit("remaster",where={"object":"walls","stuff":"stone"},rule={"models":["realistic-rescaler","pbrify-v4"],"note":"melhor na pedra"});profiles.edit("remaster",where={"object":"ground"},rule={"scale":4});profiles.edit("remaster",where={"object":"skin"},rule={"keep":True});self.take(f)
        p=self.plan("ultrasharp-v2","pbrify-v4","realistic-rescaler");got={g["examples"][0]:(g["model"],g["scale"]) for g in p["groups"]};self.assertEqual({"stone_wall_albedo.png":("realistic-rescaler",2),"wood_floor_albedo.png":("pbrify-v4",4)},got,"the view of the owner for wood stands below the rules of the person, and the scale of one meets the model of the other");self.assertEqual({"kept_original":1},{x["why"]:x["files"] for x in p["left_out"]})
        p=self.plan("ultrasharp-v2");self.assertEqual(1,next(x["files"] for x in p["left_out"] if x["why"]=="no_model"),"the order names two, and a third never takes their place")
        profiles.edit("remaster",where={"object":"ground"},rule={"scale":2});n=len(profiles._engine()["remaster"]["rules"]);self.assertEqual(n+3,len(profiles.get("remaster")["rules"]));self.assertEqual({2,4},{g["scale"] for g in self.plan("ultrasharp-v2","pbrify-v4")["groups"]},"the plan holds what it was given");sets.settle(self.root,self.ident,profile="remaster");self.assertEqual({2},{g["scale"] for g in self.plan("ultrasharp-v2","pbrify-v4")["groups"]})
        self.assertEqual(n+2,len(profiles.drop("remaster",n+1)["rules"]));self.assertEqual("the one of the engine",profiles.remove("remaster")["now"]);self.assertEqual(n,len(profiles.get("remaster")["rules"]))
        for bad in (dict(models=["x"]),dict(scale=3),dict(goal="best"),dict(where={"object":"castle"},rule={"scale":4}),dict(where={"object":"sky"}),dict(where={"object":"sky"},rule={"model":"auto","models":["pbrify-v4"]})):
            with self.subTest(str(bad)),self.assertRaises(ValueError):profiles.edit("meu",**bad)
        profiles._file().write_text("{",encoding="utf-8")
        with self.assertRaises(ValueError):profiles.profiles()
        self.assertEqual("remaster",sets._profile("remaster")["profile"]["id"],"a damaged file stops no new folder")
    def test_dds_takes_the_place_of_the_one_before(self):
        from PIL import Image
        from reverseforge import dds
        f=self.base/"dds";f.mkdir();a=Image.fromarray(np.random.default_rng(1).integers(90,120,(32,32,3),np.uint8));n=Image.new("RGB",(32,32),(128,128,255))
        dds.write(a,f/"a_albedo.dds",kind="color",format="bc1",header="legacy",mips=False);dds.write(a,f/"b_albedo.dds",kind="color",format="bc3",header="dx10",srgb=False);dds.write(a,f/"c_albedo.dds",kind="color",format="bc3",header="dx10",mips=4);dds.write(n,f/"d_n.dds",kind="normal",format="bc5",header="legacy")
        self.assertEqual(("legacy","bc5"),tuple(dds.read(f/"d_n.dds")[k] for k in ("header","format")));i=self.take(f);sets.settle(self.root,i,method="classic");j=runs.begin(self.root,i,authorized=True,device="cpu",ai=False)["jobs"][0];worker.work(self.root,location="local",authorized=True,max_jobs=5,keep_free=1);self.assertEqual("done",jobs.Queue(self.root).show(j)["state"],jobs.Queue(self.root).show(j)["error"]);rows=runs.results(self.root,j);self.assertFalse([r for r in rows if r.get("problem")],rows)
        got={p.stem:(d["format"],d["header"],d["srgb"],len(d["levels"])) for p in (self.root/"runs/jobs"/j/"out/files").iterdir() for d in [dds.read(p)]};self.assertEqual({"a_albedo":("bc1","legacy",None,1),"b_albedo":("bc3","dx10",False,7),"c_albedo":("bc3","dx10",True,5),"d_n":("bc5","legacy",None,7)},got)
    def test_a_solid_leaf_stays_solid(self):
        from PIL import Image
        from reverseforge import dds
        y,x=np.mgrid[:256,:256]*2*np.pi/256;leaf=np.hypot((x-np.pi)/2.6,(y-np.pi)/1.5)+.12*np.sin(x*9)<1;a=np.dstack([np.full((256,256,3),90,np.uint8),np.where(leaf,255,0).astype(np.uint8)])
        for k in (2,4):
            with self.subTest(k):
                big,f=upscale.enlarge(Image.fromarray(a),kind="cutout",scale=k);b=np.asarray(big)[...,3];far=leaf
                for _ in range(4):far=far&np.roll(far,1,0)&np.roll(far,-1,0)&np.roll(far,1,1)&np.roll(far,-1,1)
                solid=np.kron(far,np.ones((k,k),bool));self.assertGreater(int(b[solid].min()),250);self.assertAlmostEqual(f["covered_area"]["before"],f["covered_area"]["after"],delta=.002)
        for level in dds.mipmaps(Image.fromarray(a),"cutout")[1:4]:self.assertGreater(int(np.asarray(level)[...,3].max()),250)
    def test_two_programs_open_a_new_list_at_once(self):
        from concurrent.futures import ThreadPoolExecutor
        for n in range(8):
            with self.subTest(n):
                f=self.base/f"n{n}";noise(f/"a.png",n);i=sets.add(self.root,f,authorized=True)["id"];p=sets._home(self.root,i,"files.db");p.unlink(missing_ok=True)
                with ThreadPoolExecutor(6) as x:self.assertEqual([None]*6,list(x.map(lambda _:sets._db(self.root,i).close(),range(6))))
    def test_results_are_taken_away_only_from_a_list_that_was_seen(self):
        f=self.material();before={p.name:p.read_bytes() for p in f.iterdir()};i=self.take(f);sets.settle(self.root,i,method="classic");go=lambda:(runs.begin(self.root,i,authorized=True,device="cpu",ai=False),worker.work(self.root,location="local",authorized=True,max_jobs=5,keep_free=1));go();self.assertEqual("nothing",runs.clean(self.root,i,["old"])["status"]);sets.settle(self.root,i,scale=4);go()
        self.assertEqual("nothing",runs.clean(self.root,i,["old","comparisons"])["status"],"the other size of this plan is no old result: packs may offer both");p=runs.clean(self.root,i,["variants","comparisons"]);self.assertEqual(("planned",6,{"variants":6}),(p["status"],p["results"],p["what"]));self.assertEqual(12,runs.pairs(self.root,i)["total"],"a list removes nothing")
        for bad in (dict(approve="x",authorized=True),dict(approve=p["approve"])):
            with self.subTest(str(bad)),self.assertRaises(ValueError):runs.clean(self.root,i,["variants","comparisons"],**bad)
        r=runs.clean(self.root,i,["variants","comparisons"],approve=p["approve"],authorized=True);self.assertEqual("removed",r["status"]);self.assertGreater(r["bytes"],0);self.assertEqual({4},{x["scale"] for x in runs.pairs(self.root,i)["results"]});self.assertEqual(0,runs.state(self.root,i)["missing"]);self.assertEqual(before,{p.name:p.read_bytes() for p in f.iterdir()})
        for bad in ((["all"],()),(["packed"],()),([],())):
            with self.assertRaises(ValueError):runs.clean(self.root,i,bad[0],zips=bad[1])
        from reverseforge import modpacks
        out=self.base/"zips";modpacks.build(self.root,i,out,by="all",authorized=True);z=sorted(out.glob("*.zip"));p=runs.clean(self.root,i,["packed"],zips=z);self.assertEqual({"packed":6},p["what"]);raw=z[0].read_bytes();z[0].write_bytes(raw[:len(raw)//2])
        with self.assertRaises(Exception):runs.clean(self.root,i,["packed"],zips=z,approve=p["approve"],authorized=True)
        self.assertEqual(6,runs.pairs(self.root,i)["total"],"a damaged pack takes nothing away")

if __name__=="__main__":unittest.main()
