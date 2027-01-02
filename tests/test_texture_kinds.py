"""What textures show, what map they are and what they are made of: packs of knowledge, words, corrections, and rules for some of them. All pictures are made here."""
import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge import projects,texture_kinds as kinds,texture_sets as sets
try:
    import numpy as np
    from PIL import Image
except ImportError:np=None

def noise(p,seed=1,size=(16,16)):p.parent.mkdir(parents=True,exist_ok=True);Image.fromarray(np.random.default_rng(seed).integers(0,255,(size[1],size[0],3),np.uint8)).save(p);return p
def flat(p,color=(128,128,255)):p.parent.mkdir(parents=True,exist_ok=True);Image.new("RGB",(16,16),color).save(p);return p
def photo(p,seed):
    """As a photograph: light and shade in all channels at once."""
    a=np.random.default_rng(seed).integers(60,250,(16,16,1))*np.array([1,.8,.6]);p.parent.mkdir(parents=True,exist_ok=True);Image.fromarray(a.astype(np.uint8)).save(p);return p
ART="gamedata/d3d11/artdata/"

class Patterns(unittest.TestCase):
    def test_patterns_are_no_expressions(self):
        for path,g,yes in (("a/b/c.dds","a/**",1),("a/b/c.dds","**/c.dds",1),("c.dds","**/c.dds",1),("a/b/c.dds","*/c.dds",0),("chr/m1007/x.dds","**/m####/**",1),("chr/m107/x.dds","**/m####/**",0),("A/B.dds","a/b.*",1),("a/b.dds","a/b.dds/**",0),("x/[1].dds","**/[1].dds",1),("x/a1.dds","x/a?.dds",1),("x/a12.dds","x/a?.dds",0)):self.assertEqual(bool(yes),kinds.fits(path,g),(path,g))
        self.assertFalse(kinds.fits("/".join(["a"]*200),"/".join(["**","a"]*15+["b"])),"and it ends at once")
    def test_the_packs_of_the_engine_are_whole_and_name_their_sources(self):
        p=kinds.packs();self.assertLessEqual({"ffxii","skyrim"},set(p));notes=(kinds.PLACE/"LICENSES.txt").read_text(encoding="utf-8");self.assertIn("Copyright (c) 2026 StyuDEV",notes);self.assertIn("without restriction",notes)
        for d in p.values():
            for s in d["sources"]:self.assertTrue(s["license"] and s["use"] and s["url"].startswith("https://"))
    def test_a_pack_of_a_stranger_is_only_data(self):
        good={"schema_version":1,"kind":"texture-pack","id":"own-game","name":"Own","sources":[{"what":"me","license":"CC0-1.0"}],"rules":[{"path":"**/houses/**","object":"architecture","trust":"sure"}],"endings":{"_x":"normal"}};kinds.check_pack(good)
        for bad in ({"id":"../x"},{"sources":[]},{"rules":[{"path":"**/a/**","object":"castle"}]},{"rules":[{"path":"../../x","object":"sky"}]},{"rules":[{"path":"*"*40,"object":"sky"}]},{"rules":[{"path":"**/a/**"}]},{"endings":{"_x":"nothing"}},{"install":{"from":["a"],"to":"../..","files":"dds"}},{"install":{"from":["a"],"to":"C:/x","files":"dds"}},{"kind":"x"}):
            with self.assertRaises(ValueError,msg=str(bad)):kinds.check_pack({**good,**bad})
        with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{"REVERSEFORGE_HOME":t}):
            f=Path(t)/"p.json";f.write_text(json.dumps(good),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"authorization"):kinds.bring(f,authorized=False)
            self.assertEqual("added",kinds.bring(f,authorized=True)["status"]);self.assertEqual("person",kinds.packs()["own-game"]["from"]);self.assertEqual(("architecture","sure"),tuple(kinds.tell("x/houses/a.png",game="own-game")["object"][k] for k in ("value","trust")))
            f.write_text(json.dumps({**good,"id":"ffxii"}),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"another one"):kinds.bring(f,authorized=True)
    def test_one_path(self):
        r=kinds.tell(ART+"chr/chara/m10/m1007/body_n.dds",game="ffxii");self.assertEqual(("creatures","sure","Malboro","monster","normal"),(r["object"]["value"],r["object"]["trust"],r["what"],r["group"],r["map"]["value"]))
        r=kinds.tell(ART+"map/sav01/sav0101/tex/a01_spec.dds",game="ffxii");self.assertEqual((None,"unknown","specular"),(r["object"]["value"],r["object"]["trust"],r["map"]["value"]),"the place of a map does not say what the picture shows")
        r=kinds.tell("textures/landscape/trees/bark_n.dds",game="skyrim");self.assertEqual(("vegetation","normal"),(r["object"]["value"],r["map"]["value"]))
        r=kinds.tell("base/x/wall_n01.png",game="redengine");self.assertEqual("normal",r["map"]["value"]);self.assertEqual("color",kinds.tell("a/em01_ALBM.png",game="reengine")["map"]["value"])
        for g,n,m in (("hedgehog2","chr_body_abd.dds","color"),("hedgehog2","chr_body_prm.dds","packed"),("source2","wall_selfillum.png","emissive"),("source2","wall_trans.png","opacity"),("unreal","T_Wall_ARM.png","packed"),("unreal","T_Wall_S.png","specular")):
            with self.subTest(n):self.assertEqual(m,kinds.tell("a/"+n,game=g)["map"]["value"])
        self.assertNotEqual("sure",kinds.tell("a/T_Wall_M.png",game="unreal")["map"]["trust"],"a mask for some, metallic for others")
        r=kinds.tell("stuff/door_water.png");self.assertIsNone(r["object"]["value"],"two words that disagree leave it open")
        r=kinds.tell("env/wood_floor.png");self.assertEqual(("ground","wood","likely"),(r["object"]["value"],r["stuff"]["value"],r["stuff"]["trust"]))

class Eye(unittest.TestCase):
    """The model itself is measured by scripts/bench-material-eyes.py. Here: when it may speak."""
    def test_it_is_silent_when_it_is_not_sure(self):
        from reverseforge import texture_eye as e
        self.assertEqual("wood",e.nearest([.1,.2,.3],["stone","stone","wood"])[0]);self.assertAlmostEqual(.1,e.nearest([.1,.2,.3],["stone","stone","wood"])[1])
        self.assertEqual(("wood",None,None,None),(e.answer("wood",.03),e.answer("wood",.01),e.answer("metal",.2),e.answer(None,.2)))
        with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{"REVERSEFORGE_MODELS":t}):
            self.assertFalse(e.here())
            with self.assertRaisesRegex(ValueError,"authorization"):e.download(authorized=False)
            with self.assertRaisesRegex(ValueError,"not on this computer"):e.Eye()

class Decisions(unittest.TestCase):
    def test_who_is_heard(self):
        s=lambda v,t,b:kinds._say(v,t,b,"x")
        r=kinds.decide([s("sky","likely","name"),s("water","sure","person"),s("ground","sure","pack:a")]);self.assertEqual(("water",2),(r["value"],len(r["against"])))
        r=kinds.decide([s("sky","likely","name"),s("water","likely","folder")]);self.assertIsNone(r["value"]);self.assertEqual(2,len(r["against"]))
        self.assertEqual("sky",kinds.decide([s("sky","likely","name"),s("water","likely","eye")])["value"],"a model that looks is the weakest");self.assertEqual("unknown",kinds.decide([])["trust"])

class Wearers(unittest.TestCase):
    """Which models use a texture, and when that is an answer."""
    def test_names_are_written_in_one_way(self):
        from reverseforge import texture_users as u
        for a,b in (("Textures\\Own\\A.dds","textures/own/a"),("own/skin.dds.phyre","own/skin"),("a/b/../c.png","a/c"),("./x.tga","x"),("base/x.xbm","base/x")):self.assertEqual(b,u.plain(a))
        self.assertEqual({"q/a.png":{"textures/q/a"}},dict(u.match(["q/a.png","r/b.png"],"game/textures",["textures/q/a","textures/none","zz/b"])))
        self.assertEqual({},dict(u.match(["x/a.png","y/a.png"],"",["a"])),"a name that fits two fits none")
    def test_one_model_is_no_answer_and_neither_are_two_that_disagree(self):
        from reverseforge import texture_users as u
        self.assertIsNone(u.voice({"a":"weapons"}));self.assertEqual("weapons",u.voice({"a":"weapons","b":"weapons"})[0]);self.assertIsNone(u.voice({"a":"weapons","b":"effects"}));self.assertIsNone(u.voice({"a":"sky","b":"sky","c":None,"d":None,"e":None}))
        self.assertEqual("sky",u.voice({**{str(i):"sky" for i in range(4)},"x":"water"})[0])
    def test_a_folder_of_models_follows_the_one_of_textures_only_where_the_pack_says_so(self):
        from reverseforge import texture_users as u
        p=kinds.packs();self.assertEqual("architecture",u.kind("data/meshes/architecture/q/x01.nif",p["skyrim"])[0]);self.assertIsNone(u.kind("data/meshes/q/x01.nif",p["skyrim"]));self.assertEqual("weapons",u.kind("any/sword01.glb")[0])
        with self.assertRaises(ValueError):kinds.check_pack({**p["skyrim"],"models":["../x","y"]})

@unittest.skipIf(np is None,"needs Pillow and numpy")
class Folder(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.base=Path(t.name).resolve();p=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"home")});p.start();self.addCleanup(p.stop);self.ident=self.take("um",self.game(self.base/"um/jogo"))
    def game(self,f):
        noise=photo;noise(f/ART/"chr/chara/c10/c1004/body.png",1);flat(f/ART/"chr/chara/c10/c1004/body_n.png");noise(f/ART/"chr/chara/m10/m1007/skin.png",2);noise(f/ART/"map/sav01/sav0101/a01.png",3);noise(f/ART/"map/sav01/sav0101/a01_dir.png",4);noise(f/ART/"map/sav01/sav0101/a02.png",5);noise(f/ART/"map/sav01/sav0102/a07.png",6);noise(f/ART/"map/sav01/sav0102/a08.png",7);return f
    def take(self,name,folder):
        self.root=self.base/("p"+name);projects.init(self.root,name,name,authorized=True);i=sets.add(self.root,folder,authorized=True)["id"];sets.scan(self.root,i,authorized=True);return i
    def rows(self,**k):return {r["path"].removeprefix(ART):r for r in kinds.listed(self.root,self.ident,limit=200,**k)["files"]}
    def test_the_game_is_known_by_its_folders_and_surer_when_said(self):
        r=kinds.sort(self.root,self.ident);self.assertEqual(("ffxii","the paths"),(r["pack"],r["pack_by"]));v=self.rows();self.assertEqual(("characters","likely"),(v["chr/chara/c10/c1004/body.png"]["object"]["value"],v["chr/chara/c10/c1004/body.png"]["object"]["trust"]))
        r=kinds.sort(self.root,self.ident,game="ffxii");self.assertEqual("you",r["pack_by"]);v=self.rows();self.assertEqual("sure",v["chr/chara/c10/c1004/body.png"]["object"]["trust"]);self.assertEqual("Vaan",v["chr/chara/c10/c1004/body.png"]["what"]);self.assertEqual("unknown",v["map/sav01/sav0101/a01.png"]["object"]["trust"])
        self.assertEqual(5,r["kinds"]["object"]["unknown"]["files"]);self.assertEqual("normal",v["chr/chara/c10/c1004/body_n.png"]["map"]["value"]);k={x["path"].removeprefix(ART):(x["kind"],x["why"]) for x in sets.files(self.root,self.ident)["files"]};self.assertEqual(("data","pack"),k["map/sav01/sav0101/a01_dir.png"],"what the pack knows decides how it is made")
        sets.scan(self.root,self.ident,authorized=True);self.assertEqual("ffxii",kinds.sort(self.root,self.ident)["pack"]);self.assertIsNone(kinds.sort(self.root,self.ident,game="none")["pack"])
        with self.assertRaisesRegex(ValueError,"Unknown knowledge pack"):kinds.sort(self.root,self.ident,game="gta")
    @patch.object(kinds,"_mixed",lambda *a:False)  # folders of maps hold things of every kind (test_texture_proof); here they stand for folders that do not
    def test_a_correction_counts_here_for_the_same_bytes_and_as_a_hint_for_the_neighbours(self):
        kinds.sort(self.root,self.ident,game="ffxii");r=kinds.correct(self.root,self.ident,{"object":"ground","stuff":"stone"},choice={"path":"**/sav0101/a0#.png"});self.assertEqual(2,r["changed"]);v=self.rows();a=v["map/sav01/sav0101/a01.png"];self.assertEqual(("ground","sure","person"),tuple(a["object"][k] for k in ("value","trust","by")))
        self.assertIsNone(v["map/sav01/sav0102/a07.png"]["object"]["value"],"two are not yet a habit");kinds.correct(self.root,self.ident,{"object":"ground"},paths=[ART+"map/sav01/sav0102/a08.png"]);b=self.rows()["map/sav01/sav0102/a07.png"]["object"];self.assertEqual(("ground","likely","same-folder"),tuple(b[k] for k in ("value","trust","by")))
        # Another project with the same game, and then another game with one of the same pictures.
        self.ident=self.take("dois",self.game(self.base/"dois/outro"));kinds.sort(self.root,self.ident,game="ffxii");v=self.rows();self.assertEqual(("sure","same-bytes"),tuple(v["map/sav01/sav0101/a01.png"]["object"][k] for k in ("trust","by")));self.assertEqual("likely",v["map/sav01/sav0102/a07.png"]["object"]["trust"])
        f=self.base/"tres/x";photo(f/"q.png",3);photo(f/"z.png",99);self.ident=self.take("tres",f);kinds.sort(self.root,self.ident);v=self.rows();self.assertEqual("ground",v["q.png"]["object"]["value"]);self.assertIsNone(v["z.png"]["object"]["value"],"a habit of one game is no rule for another")
        kinds.correct(self.root,self.ident,{"object":"auto"},paths=["q.png"]);self.assertIsNone(self.rows()["q.png"]["object"]["value"],"and it can be taken back")
        kinds.correct(self.root,self.ident,{"object":"sky"},paths=["z.png"],learn=False);self.ident=self.take("quatro",self.copy(f));kinds.sort(self.root,self.ident);self.assertIsNone(self.rows()["z.png"]["object"]["value"])
        for bad in (dict(answers={"object":"castle"},paths=["z.png"]),dict(answers={},paths=["z.png"]),dict(answers={"object":"sky"}),dict(answers={"object":"sky"},paths=["no.png"]),dict(answers={"object":"sky"},choice={"colour":"x"})):
            with self.assertRaises(ValueError):kinds.correct(self.root,self.ident,**bad)
    def test_an_agent_sees_counts_and_no_path(self):
        from reverseforge import projectview
        kinds.sort(self.root,self.ident,game="ffxii");r=projectview.state(self.root,"ampliar as texturas")["texture_folders"];self.assertEqual([({"characters":2,"creatures":1},5)],[(x["objects"],x["object_open"]) for x in r]);self.assertNotIn("artdata",json.dumps(r));self.assertLess(len(json.dumps(r)),400);self.assertNotIn("texture_folders",projectview.state(self.root,"decompile a program"))
    def copy(self,f):import shutil;to=self.base/"cinco"/f.name;shutil.copytree(f,to);return to
    def test_what_models_and_the_eye_said_stays_after_a_correction(self):
        from reverseforge import texture_users as u
        from .test_nif import plain
        game=self.base/"sete/Data";noise(game/"textures/own/a.png",11);noise(game/"textures/own/b.png",12);noise(game/"textures/own/other.png",13)
        for to,t in (("weapons/a.nif",b"a"),("weapons/b.nif",b"a"),("weapons/c.nif",b"b")):p=game/"meshes"/to;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(plain().replace(b"own\\a",b"own\\"+t))
        (game/"meshes/weapons/bad.nif").write_bytes(b"no model");self.ident=self.take("sete",game/"textures")
        with self.assertRaisesRegex(ValueError,"authorization"):u.look(self.root,self.ident,[game],authorized=False)
        v,n=u.look(self.root,self.ident,[game],game="skyrim",authorized=True);self.assertEqual({"models":3,"unread":1,"no_kind":0,"textures_named":4,"answers":1},n);self.assertEqual(["own/a.png"],list(v))
        kinds.sort(self.root,self.ident,game="skyrim",users=v,eye={"own/other.png":{"stuff":("wood",.05)}})
        for _ in range(2):
            r=self.rows();self.assertEqual(("weapons","likely","model"),tuple(r["own/a.png"]["object"][k] for k in ("value","trust","by")));self.assertIn("2 of 2 models",r["own/a.png"]["object"]["why"]);self.assertIsNone(r["own/b.png"]["object"]["value"]);self.assertEqual("eye",r["own/other.png"]["stuff"]["by"])
            kinds.correct(self.root,self.ident,{"object":"ground"},paths=["own/other.png"])
        kinds.sort(self.root,self.ident,users={});self.assertIsNone(self.rows()["own/a.png"]["object"]["value"],"and new models take the place of the old ones")
    def test_an_agent_suggests_and_the_person_decides(self):
        from reverseforge import mcp_server as m
        kinds.sort(self.root,self.ident,game="ffxii");g=m.Grants(self.base/"g");only=lambda:m.Grants(self.base/"g",only=g.rows()[0]["id"]);ask=lambda **a:(lambda r:(json.loads(r["content"][0]["text"]) if not r["isError"] else r["content"][0]["text"]))(m._call(only(),{"name":"textures","arguments":a}))
        g.allow(self.root,index=False,data=True,authorized=True);t=next(x for x in m._listed(only()) if x["name"]=="textures");self.assertLess(len(json.dumps(t)),1500)
        r=ask();self.assertEqual((5,[("gamedata/d#d##/artdata/map/sav##/sav####/*",5)]),(r["textures"],[(x["path"],x["files"]) for x in r["folders"]]));self.assertLess(len(json.dumps(r)),500);self.assertNotIn(str(self.base),json.dumps(r));where=r["folders"][0]["path"]
        self.assertIn("only to read",ask(say={where:{"object":"ground"}}));g.allow(self.root,index=False,data=True,types=("texture-set",),authorized=True);before=sets.load(self.root,self.ident)["plan"]
        r=ask(say={where:{"object":"architecture","stuff":"stone"},"**/none/**":{"object":"sky"}});self.assertEqual((2,["**/none/**"],0),(r["kept"],r["fit_no_texture"],r["still_open"]));v=self.rows()["map/sav01/sav0101/a01.png"]["object"];self.assertEqual(("architecture","likely","agent"),tuple(v[k] for k in ("value","trust","by")))
        self.assertIn("rule",ask(propose={"rules":[{"where":{"object":"castle"},"scale":4}]})+ask(propose={"rules":[{"scale":4}]}));self.assertIn("Propose",ask(propose={"run":True}));plan={"scale":2,"goal":"remaster","model":"auto","rules":[{"where":{"object":"architecture"},"scale":4}]};self.assertEqual(plan,ask(propose=plan)["proposed"]);self.assertEqual(before,sets.load(self.root,self.ident)["plan"],"nothing is changed yet");self.assertEqual(plan,ask()["your_proposal"])
        # The person: another answer, and the plan.
        kinds.correct(self.root,self.ident,{"object":"ground"},choice={"path":"**/a01.png"});self.assertEqual(("ground","person"),tuple(self.rows()["map/sav01/sav0101/a01.png"]["object"][k] for k in ("value","by")));p=sets.accept(self.root,self.ident);self.assertEqual((2,"remaster","auto",1),(p["scale"],p["goal"],p["model"],len(p["rules"])))
        with self.assertRaisesRegex(ValueError,"No agent"):sets.accept(self.root,self.ident)
        self.assertEqual(1,ask(say={where:None})["kept"]);self.assertIsNone(self.rows()["map/sav01/sav0101/a02.png"]["object"]["value"]);other=self.base/"leer";projects.init(other,"leer","leer",authorized=True);g.deny(g.rows()[0]["id"]);g.allow(other,index=False,data=True,authorized=True);self.assertNotIn("textures",[x["name"] for x in m._listed(only())],"no folder, no tool")
    def test_a_smaller_copy_shows_the_same(self):
        from reverseforge import texture_same as same
        def picture(seed,side):return Image.fromarray(np.random.default_rng(seed).integers(0,255,(8,8,3),np.uint8)).resize((side,side),Image.Resampling.BICUBIC)
        f=self.base/"oito/x";f.mkdir(parents=True)
        for name,seed,side in (("aaa/q1.png",1,128),("bbb/q2.png",1,32),("ccc/q3.png",2,128),("ddd/door9.png",3,64),("eee/q9.png",3,32)):p=f/name;p.parent.mkdir();picture(seed,side).save(p)
        flat(f/"fff.png",(90,90,90));flat(f/"ggg.png",(90,90,90)).write_bytes((f/"fff.png").read_bytes()+b"x");self.ident=self.take("oito",f);r=kinds.sort(self.root,self.ident);self.assertEqual(2,r["copies_in_another_size"],"an even picture is never a copy");v=self.rows();self.assertEqual("aaa/q1.png",v["bbb/q2.png"]["copy_of"]);self.assertNotIn("copy_of",v["ccc/q3.png"])
        self.assertEqual(("architecture","same-picture"),tuple(v["eee/q9.png"]["object"][k] for k in ("value","by")))
        kinds.correct(self.root,self.ident,{"object":"sky"},paths=["bbb/q2.png"]);v=self.rows();self.assertEqual(("sky","likely","same-picture"),tuple(v["aaa/q1.png"]["object"][k] for k in ("value","trust","by")));self.assertIsNone(v["ccc/q3.png"]["object"]["value"]);self.assertEqual({},same.groups([]))
        self.assertEqual({},same.groups([("a",64,64,same.mark(picture(5,64))),("b",64,32,same.mark(picture(5,64)))]),"another shape is another picture")
    def test_rules_for_some_textures(self):
        kinds.sort(self.root,self.ident,game="ffxii");sets.settle(self.root,self.ident,scale=2,model="auto",goal="remaster",maps="exact",rules=[{"where":{"object":"characters"},"scale":4,"model":"pbrify-v4"},{"where":{"group":"map"},"keep":True},{"where":{"path":"**/a02.png"},"keep":False,"model":"none"}])
        with patch("reverseforge.upscale.found",lambda:["pbrify-v4","pbrify-span-v4"]):p=sets.plan(self.root,self.ident,ai=True)
        got={(g["class"],g["scale"],g["model"]):(g["files"],g.get("native_scale")) for g in p["groups"]};self.assertEqual({("color",4,"pbrify-v4"):(1,4),("normal",4,None):(1,None),("color",2,"pbrify-v4"):(1,4),("color",2,None):(1,None)},got);self.assertEqual(4,next(x["files"] for x in p["left_out"] if x["why"]=="kept_original"))
        from reverseforge import texture_runs
        with patch("reverseforge.upscale.found",lambda:[]),self.assertRaisesRegex(ValueError,"no other model takes its place"):texture_runs.begin(self.root,self.ident,authorized=True,device="cpu",ai=True)
        for bad in ([{"scale":4}],[{"where":{"object":"castle"},"scale":4}],[{"where":{"object":"sky"},"scale":3}],[{"where":{"object":"sky"},"model":"x"}],[{"where":{"object":"sky"}}],[{"where":{},"keep":True}],{"a":1}):
            with self.assertRaises(ValueError,msg=str(bad)):sets.settle(self.root,self.ident,rules=bad)

if __name__=="__main__":unittest.main()
