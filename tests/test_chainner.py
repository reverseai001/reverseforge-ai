"""Batches for chaiNNer. The program itself is not here: a stand-in makes the pictures. The real one runs every template in scripts/verify-chainner.py."""
import csv,hashlib,json,os,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge import chainner as ch,dds,modpacks,texture_kinds as kinds,texture_runs as runs,texture_sets as sets,upscale
from tests.test_v510 import flat,np
from tests.test_texture_studio import Base
if np is not None:from PIL import Image

def noise(p,seed=1,size=(16,16)):
    """As a photograph: light and shade in all channels at once. Channels that have nothing to do with each other are no color for the knowledge pack of FFXII."""
    r=np.random.default_rng(seed);a=r.integers(30,250,(size[1],size[0],1))*np.array([1,.85,.7])+r.integers(-4,5,(size[1],size[0],3));p.parent.mkdir(parents=True,exist_ok=True);Image.fromarray(a.clip(0,255).astype(np.uint8)).save(p);return p

class Chain(unittest.TestCase):
    def read(self,t,**k):return json.loads(ch.chain(t,source="C:/Lote Ação/entrada",out="C:/Lote Ação/saida",model=None if t in ("normal","escalar") else "C:/m/4x.pth",**k))
    def test_a_document_is_as_the_program_writes_it(self):
        for t in ch.TEMPLATES:
            with self.subTest(t):
                d=self.read(t);c=d["content"];by={n["id"]:n["data"] for n in c["nodes"]};self.assertEqual(hashlib.md5(json.dumps(c,ensure_ascii=False,separators=(",",":")).encode()).hexdigest(),d["checksum"]);self.assertEqual(("0.26.1",45),(d["version"],d["migration"]));self.assertEqual(len(c["nodes"]),len(by));taken=set()
                for e in c["edges"]:
                    self.assertEqual((e["source"],e["target"]),(e["sourceHandle"][:36],e["targetHandle"][:36]));self.assertTrue({e["source"],e["target"]}<=set(by));self.assertNotIn(e["targetHandle"],taken);taken.add(e["targetHandle"]);self.assertNotIn(e["targetHandle"][37:],by[e["target"]]["inputData"],"a value under a wire")
                for n in c["nodes"]:self.assertEqual(sorted(n["data"]["inputData"],key=int),list(n["data"]["inputData"]),"JavaScript puts numbers in order, and the sum is made of that");self.assertEqual("generator" if n["data"]["schemaId"].endswith("load_images") else "regularNode",n["type"])
    def test_no_lanczos_and_no_model_for_colors_on_maps(self):
        for t in ch.TEMPLATES:
            s=[n["data"] for n in self.read(t)["content"]["nodes"]];self.assertEqual(t not in ("normal","escalar"),any("pytorch" in x["schemaId"] for x in s))
            for x in s:
                if x["schemaId"]=="chainner:image:resize":self.assertEqual((200,3),(x["inputData"]["2"],x["inputData"]["5"]))
        with self.assertRaisesRegex(ValueError,"No model for colors"):ch.chain("normal",source="a",out="b",model="m")
        with self.assertRaisesRegex(ValueError,"needs a model"):ch.chain("albedo",source="a",out="b")
    def test_the_engine_of_tensorrt_is_halved_by_a_box(self):
        c=json.loads(ch.chain("rgba",source="a",out="b",engine="C:/e.engine"))["content"];s={n["data"]["schemaId"]:n["data"]["inputData"] for n in c["nodes"] if "transparency" not in n["data"]["schemaId"]};self.assertFalse([x for x in s if "pytorch" in x]);self.assertIn((50,4),[(n["data"]["inputData"].get("2"),n["data"]["inputData"].get("5")) for n in c["nodes"] if n["data"]["schemaId"]=="chainner:image:resize"]);self.assertEqual(len(c["nodes"]),len({x for e in c["edges"] for x in (e["source"],e["target"])}))
    def test_what_a_chain_says_is_read_back(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"a.chn";p.write_text(json.dumps(self.read("personagens",edges="wrap",tile=512)),encoding="utf-8");self.assertEqual({"model":"C:/m/4x.pth","scale":2,"tile":512,"edges":"wrap","nodes":7},ch.settings_of(p))
    def test_the_numbers_are_told_as_the_program_uses_them(self):
        on={"pytorch":{"use_fp16":True}};self.assertEqual(["fp32","fp32","fp16","fp16"],[ch.precision(m,on) for m in ("pbrify-v4","ultrasharp-v2","pbrify-span-v4","realistic-rescaler")],"DAT never, and nobody is told there")
        self.assertEqual("fp32",ch.precision("pbrify-span-v4",{"pytorch":{}}),"a switch that was never written counts as off");self.assertEqual("fp32",ch.precision("pbrify-span-v4",{"pytorch":{"use_fp16":True,"use_cpu":True}}));self.assertEqual("unknown",ch.precision("pbrify-span-v4",None))

    @unittest.skipIf(os.name=="nt","a stand-in that starts by its first line")
    def test_a_program_that_stays_after_an_error_is_ended(self):
        with tempfile.TemporaryDirectory() as t:
            x=Path(t)/"chainner";log=Path(t)/"log";code=lambda v:(x.write_text(f"#!{sys.executable}\n{v}"),x.chmod(0o755));found={"path":str(x)}
            code("print('ok')");self.assertEqual(0,ch._go(found,"a.chn",log,20));code("import time;print('Read chain file a.chn\\nBackend: Error enforcing input X',flush=True);time.sleep(60)")
            with patch("reverseforge.chainner.QUIET",(1,300)):begun=time.monotonic();self.assertIn("error inside",ch._go(found,"a.chn",log,40));self.assertLess(time.monotonic()-begun,15)
            code("import time;time.sleep(60)");self.assertIn("longest time",ch._go(found,"a.chn",log,1))

class Scripts(unittest.TestCase):
    def test_no_variable_of_a_script_takes_the_place_of_what_the_person_said(self):
        """It happened twice: PowerShell does not tell $onde from $Onde, so a helper variable wiped out a parameter."""
        import re
        for p in sorted((Path(__file__).parents[1]/"scripts").glob("*.ps1")):
            s=p.read_text(encoding="utf-8-sig")
            if not (m:=re.search(r"^param\($(.*?)^\)$",s,re.M|re.S)):continue
            said=set(re.findall(r"\]\s*\$(\w+)",m[1]));low={x.lower():x for x in said};body=s[m.end():]
            used=set(re.findall(r"\$(\w+)\s*\+?=(?!=)",body))|set(re.findall(r"foreach\s*\(\$(\w+)\s+in",body));self.assertEqual([],sorted(x for x in used if x.lower() in low and x not in said),p.name)

class Themes(unittest.TestCase):
    def test_every_texture_has_one(self):
        t=lambda p:(x:=kinds.tell(p,game="ffxii")) and kinds.theme(p,x["object"]["value"],{"object":x["object"],"group":x["group"]});a="gamedata/d3d11/artdata/"
        self.assertEqual(["personagens","npcs","monstros","monstros","armas-e-equipamentos","tesouros","objetos"],[t(a+f"chr/x/{c}1004/a.dds") for c in "cnmswtg"]);self.assertEqual("compartilhadas",t(a+"map/shared/a.dds"));self.assertEqual("nao-identificados",t(a+"map/sav01/qq.dds"),"a place says nothing about what is seen")
        self.assertEqual("arquitetura",kinds.theme("a/n1/b.dds","walls",{"group":"npc","object":{"by":"person"}}),"a person stands above a folder");self.assertEqual(set(kinds._OF_GROUP.values())|set(kinds._OF_OBJECT.values())|{"nao-identificados"},set(kinds.THEMES))
        with self.assertRaisesRegex(ValueError,"Themes"):kinds.check_choice({"theme":"carros"})

def made(batch,change=lambda a,r:a,names=None):
    """What a model does, without one: twice as large, with its own grain."""
    for r in ch.load(batch)[1]["files"]:
        if names is None or r["name"] in names:
            a=np.asarray(Image.open(Path(batch)/"entrada"/(r["name"]+".png"))).repeat(2,0).repeat(2,1).astype(int);a[...,:3]+=np.random.default_rng(1).integers(-6,7,a[...,:3].shape);Image.fromarray(np.asarray(change(np.clip(a,0,255).astype(np.uint8),r))).save(Path(batch)/"saida"/(r["name"]+".png"))

@unittest.skipIf(np is None,"needs Pillow and numpy")
class Batch(Base):
    def setUp(self):
        super().setUp();f=self.game=self.base/"jogo/gamedata/artdata"
        for i,n in enumerate(("map/sav01/stone_wall","map/sav01/stone_floor","map/sav01/fabric_flag","chr/npc/n1001/body","chr/monster/m1001/body")):noise(f/f"{n}.png",i+1,(32,24))
        a=np.asarray(Image.open(f/"map/sav01/stone_floor.png").convert("RGB"));y,x=np.mgrid[:a.shape[0],:a.shape[1]];(f/"map/gate").mkdir();Image.fromarray(np.dstack([a,np.where((x//6+y//6)%2,255,0).astype(np.uint8)])).save(f/"map/gate/iron_fence_albedo.png");flat(f/"map/sav01/stone_wall_n.png",(128,128,255),(32,24))
        (f/"map/shared").mkdir();(f/"map/shared/stone_copy.png").write_bytes((f/"map/sav01/stone_wall.png").read_bytes())
        for p in (patch("reverseforge.upscale.found",return_value=["ultrasharp-v2","pbrify-v4"]),patch("reverseforge.chainner._model",lambda n:self.base/"modelos"/upscale.MODELS[n]["file"]),patch("reverseforge.chainner.program",return_value=None)):p.start();self.addCleanup(p.stop)
        self.take(f);kinds.sort(self.root,self.ident,game="ffxii")
    def prepare(self,**k):return ch.prepare(self.root,self.ident,authorized=True,out=self.base/"lotes",**k)
    def test_the_way_from_a_folder_to_a_pack(self):
        seen=set()
        while True:
            try:b=self.prepare()
            except ValueError as e:self.assertIn("Nothing is left",str(e));break
            d=ch.load(b["batch"])[1];seen.add((b["template"],b["model"]));self.assertEqual(ch.settings_of(b["chain"])["model"],d["settings"]["model"]["file"]);self.assertEqual(64,len(d["settings"]["model"]["sha256"]));made(b["batch"]);t=ch.take(b["batch"],authorized=True);self.assertTrue(t["ok"],t)
            self.assertEqual("unknown",t["precision"],"no chaiNNer is here to ask");ch.clean(b["batch"],authorized=True);self.assertEqual(["lote.json"],[x.name for x in Path(b["batch"]).iterdir()])
        self.assertTrue({("albedo","pbrify-v4"),("albedo","ultrasharp-v2")}<=seen and {"rgba","personagens"}<={x for x,_ in seen},seen)
        rows=[r for _,r in runs.made(self.root,sets.load(self.root,self.ident)).values()];self.assertEqual({"chaiNNer 0.26.1"},{r["by"] for r in rows});self.assertEqual({"chaiNNer"},{r["device"] for r in rows});self.assertTrue(all((r["width"],r["height"])==(64,48) for r in rows));self.assertTrue(runs.audit(self.root,self.ident)["ok"])
        self.assertEqual(0,runs.state(self.root,self.ident,ai=True)["missing"]);self.assertFalse(any("normal" in r["class"] for r in rows),"a normal map keeps its original")
        out=self.base/"zips";p=modpacks.build(self.root,self.ident,out,by="theme",game="none",title="Teste",authorized=True);c=modpacks.check([out/x["file"] for x in p["packs"]]);self.assertTrue(c["any_order"]);self.assertEqual([],c["overlaps"]);ids={x["id"] for x in p["packs"]};self.assertTrue({"teste-npcs","teste-monstros","teste-compartilhadas"}<=ids,ids)
        f=modpacks.manifest(out/p["packs"][0]["file"])["files"][0];self.assertEqual(("chaiNNer 0.26.1","unknown"),(f["program"],f["precision"]))
    def test_what_is_not_this_picture_is_refused_and_the_rest_counts(self):
        b=self.prepare(where={"path":"map/sav01/stone_*"});self.assertRaisesRegex(ValueError,"One batch at a time",self.prepare);self.assertEqual(2,b["files"])
        d=ch.load(b["batch"])[1];first,second=[r["name"] for r in d["files"]];made(b["batch"],lambda a,r:a[::2,::2] if r["name"]==first else a);t=ch.take(b["batch"],authorized=True)
        self.assertEqual((False,1,1),(t["ok"],t["taken"],len(t["refused"])));self.assertIn("Expected 64 x 48",t["refused"][0]["why"]);self.assertEqual("prepared",ch.listing(self.root)["batches"][0]["state"],"not complete, and not called so")
        made(b["batch"],lambda a,r:255-a,[first]);self.assertIn("away from the original",ch.take(b["batch"],authorized=True)["refused"][0]["why"]);made(b["batch"],names=[first]);t=ch.take(b["batch"],authorized=True);self.assertEqual((True,1,2),(t["ok"],t["taken_now"],t["taken"]))
    def test_holes_are_made_apart_and_never_lost(self):
        b=self.prepare(template="rgba");self.assertEqual(1,b["files"]);made(b["batch"],lambda a,r:a[...,:3]);self.assertIn("transparency was lost",ch.take(b["batch"],authorized=True)["refused"][0]["why"])
        made(b["batch"]);self.assertTrue(ch.take(b["batch"],authorized=True)["ok"]);j,r=next(iter(runs.made(self.root,sets.load(self.root,self.ident)).values()));im=Image.open(self.root/"runs/jobs"/j/"out/files"/r["to"][0]);self.assertEqual(("RGBA",(64,48)),(im.mode,im.size));v=np.asarray(im)[...,3];self.assertAlmostEqual(.5,float((v>=128).mean()),1)
    def test_maps_only_when_they_are_named_and_without_a_model(self):
        sets.settle(self.root,self.ident,maps="exact");b=self.prepare(template="normal",maps=True);self.assertEqual(("normal",None),(b["template"],b["model"]));made(b["batch"],lambda a,r:np.full_like(a,(128,128,255)));self.assertTrue(ch.take(b["batch"],authorized=True)["ok"]);r=next(r for _,r in runs.made(self.root,sets.load(self.root,self.ident)).values());self.assertEqual(("normal","lanczos",None),(r["class"],r["backend"],r["model"]));self.assertLess(r["measured"]["angle_after_shrinking_degrees"]["max"],1)
    def test_only_own_files_are_taken_away(self):
        b=self.prepare(template="albedo");p=Path(b["batch"]);made(p);(p/"saida/minha nota.txt").write_text("x");one=next((p/"entrada").iterdir());one.write_bytes(b"mine");r=ch.clean(p);self.assertEqual("would_remove",r["status"]);self.assertTrue((p/"chain.chn").is_file())
        r=ch.clean(p,authorized=True);left={x.name for x in p.rglob("*") if x.is_file()};self.assertIn(one.name,left);self.assertIn("minha nota.txt",left)
        self.assertTrue(all((p/"saida"/(x["name"]+".png")).is_file() for x in ch.load(p)[1]["files"]),"pictures that nobody took stay");self.assertEqual("given up",ch.listing(self.root)["batches"][0]["state"]);self.prepare(template="albedo")
    def produce(self,change=lambda a,r:a,names=lambda d,n:None,**k):
        """The whole way with a stand-in that makes the pictures of a batch."""
        self.turns=0
        def go(found,chain,log,seconds,watch):
            self.turns+=1;b=Path(chain).parent;d=ch.load(b)[1];made(b,change,names(d,self.turns));Path(log).write_text("its words");watch();return 0
        with patch("reverseforge.chainner.program",return_value={"path":"c","version":"0.26.1","settings":"s","python":"p","pytorch":{}}),patch("reverseforge.chainner._go",go):return ch.go(self.root,self.ident,out=self.base/"lotes",authorized=True,**k)
    def test_one_command_goes_to_the_end_and_finds_nothing_left_the_next_time(self):
        said=[];r=self.produce(limit=2,say=said.append);self.assertEqual((True,"finished",[],[]),(r["ok"],r["state"],r["missing"],r["refused"]),r);self.assertEqual(6,r["taken"],"two files with the same picture are one piece of work");self.assertTrue(r["batches"]>=4);s=json.loads(Path(r["record"]).read_text(encoding="utf-8"));self.assertEqual("finished",s["state"]);self.assertTrue({"prepare","run","take","clean","all"}<=set(s["seconds"]));self.assertTrue(Path(s["inventory"]["csv"]).is_file());self.assertTrue(any("de 2 prontas" in x for x in said),said);self.assertIn("fora dos lotes: 1, mapa que o plano mantém como no original",said,"what was left out is named")
        v=[json.loads(x) for x in Path(r["events"]).read_text(encoding="utf-8").splitlines()];self.assertEqual(["inventory","prepare","run","take","clean"],[x["step"] for x in v[:5]]);self.assertFalse(list((self.base/"lotes").rglob("*.png")),"only what the batches wrote, and all of it is a result now");self.assertEqual(0,self.produce()["batches"])
    def test_it_stops_and_goes_on_where_it_was(self):
        r=self.produce(limit=2,batches=1);self.assertEqual(("stopped after the number of batches",1),(r["state"],r["batches"]));b=self.prepare(limit=2);made(b["batch"],names=[ch.load(b["batch"])[1]["files"][0]["name"]]);(next((Path(b["batch"])/"saida").iterdir())).write_bytes(b"half a picture")
        r=self.produce(limit=2);self.assertTrue(r["ok"],r);self.assertEqual("resume",[json.loads(x)["step"] for x in Path(r["events"]).read_text(encoding="utf-8").splitlines()][7]);self.assertEqual(0,runs.state(self.root,self.ident,ai=True)["missing"])
    def test_gaps_are_named_and_do_not_stop_the_rest(self):
        bad=lambda a,r:255-a if r["path"].endswith("stone_floor.png") else a;r=self.produce(bad);self.assertEqual((False,"finished",["map/sav01/stone_floor.png"]),(r["ok"],r["state"],[x["path"] for x in r["refused"]]));self.assertTrue(Path(r["left_as_they_are"][0],"saida").is_dir(),"to look at");n=self.turns;self.assertEqual(0,self.produce()["batches"],"the same again would fail again");self.assertEqual(1,self.produce(retry=True)["taken"])
    def test_one_that_never_comes_is_tried_twice_and_named(self):
        r=self.produce(where={"path":"map/sav01/stone_*"},names=lambda d,n:[d["files"][0]["name"]]);self.assertEqual((1,2),(len(r["missing"]),self.turns),r);self.assertEqual("finished",r["state"])
        r=self.produce(where={"stuff":"fabric"},names=lambda d,n:[]);self.assertEqual("failed",r["state"]);self.assertIn("no picture",r["errors"][-1]["error"]);self.assertTrue(ch._open(sets.load(self.root,self.ident)),"it waits for the next time")
    def test_textures_without_an_engine_wait_and_get_no_other_model(self):
        file=self.base/"x.engine";file.write_bytes(b"engine");e={"file":str(file),"sha256":"0"*64,"precision":"bf16","tile":256,"card":"RTX","compute":"12.0","tensorrt":"10"}
        def of(m,path=None,here=None):
            if m!="pbrify-v4":raise ValueError(m+" has no engine that passed")
            return e
        with patch("reverseforge.chainner._card",return_value=({},{})),patch("reverseforge.chainner.engine_of",of):r=self.produce(engine="tensorrt")
        self.assertEqual("waiting for engines",r["state"]);self.assertFalse(r["ok"]);self.assertEqual(["ultrasharp-v2"],list(r["rest"]["waiting_for_an_engine"]));self.assertEqual({"pbrify-v4"},{x["model"] for _,x in runs.made(self.root,sets.load(self.root,self.ident)).values()})
    def test_a_chain_that_was_changed_by_hand_is_run_by_hand(self):
        b=self.prepare(template="albedo");p=Path(b["chain"]);p.write_text(p.read_text(encoding="utf-8").replace('"x":0','"x":5',1),encoding="utf-8");r=self.produce();self.assertEqual("failed",r["state"]);self.assertIn("window",r["errors"][0]["error"]);made(b["batch"]);self.assertTrue(self.produce()["ok"])
    def ready(self):return {r["path"]:r for _,r in runs.made(self.root,sets.load(self.root,self.ident)).values()}
    def test_one_bad_result_is_made_again_and_nothing_else(self):
        self.assertTrue(self.produce()["ok"]);a=self.ready();self.assertRaisesRegex(ValueError,"--find",self.prepare,again=True);p="map/sav01/stone_floor.png"
        r=self.produce(find=[p],again=True);self.assertEqual((1,1,[p]),(r["batches"],r["taken"],r["same_as_before"]),"the same settings make the same picture, and it is said")
        r=self.produce(lambda a,r:np.clip(a.astype(int)+2,0,255).astype(np.uint8),find=[p],again=True,edges="wrap",limit=1);self.assertEqual((True,1,[]),(r["ok"],r["batches"],r["same_as_before"]),r);b=self.ready();self.assertEqual([p],[k for k in a if a[k]["output_sha"]!=b[k]["output_sha"]]);self.assertTrue(runs.audit(self.root,self.ident)["ok"]);self.assertFalse(list((self.base/"lotes").rglob("*.png")))
        r=self.produce(lambda a,r:255-a,find=[p],again=True);self.assertFalse(r["ok"]);self.assertEqual(b[p]["output_sha"],self.ready()[p]["output_sha"],"what was good stays until something better came");self.assertEqual(0,self.produce()["batches"])
        m=modpacks.build(self.root,self.ident,self.base/"zips",by="theme",game="none",title="Teste",version="1.0.1",authorized=True);f={f["path"]:f["sha256"] for x in m["packs"] for f in modpacks.manifest(self.base/"zips"/x["file"])["files"]};self.assertIn(b[p]["output_sha"],f.values());self.assertNotIn(a[p]["output_sha"],f.values())
    def test_a_stopped_remake_keeps_its_untaken_picture(self):
        self.produce();p="map/sav01/stone_floor.png";b=self.prepare(find=[p],again=True)["batch"];made(b);ch.clean(b,authorized=True);self.assertEqual(1,len(list((Path(b)/"saida").glob("*.png"))),"an older result is no reason to take this one away")
    def test_single_textures_get_another_model_or_keep_their_original(self):
        self.produce();a=self.ready();p="map/shared/stone_copy.png";r=sets.one(self.root,self.ident,[p],"ultrasharp-v2");self.assertEqual(["map/sav01/stone_wall.png",p],r["textures"],"the same bytes go together");r=self.produce();self.assertEqual((1,True),(r["taken"],r["ok"]));b=self.ready();self.assertEqual("ultrasharp-v2",b["map/sav01/stone_wall.png"]["model"]);self.assertNotEqual(a["map/sav01/stone_wall.png"]["model"],"ultrasharp-v2")
        sets.one(self.root,self.ident,[p],"keep");self.assertEqual(2,len(sets.load(self.root,self.ident)["plan"]["rules"]),"one rule for each, never two");self.assertEqual(0,self.produce()["taken"]);z=modpacks.build(self.root,self.ident,self.base/"z",by="theme",game="none",title="Teste",authorized=True);self.assertFalse([f for x in z["packs"] for f in modpacks.manifest(self.base/"z"/x["file"])["files"] if "stone_wall" in f["path"] or "stone_copy" in f["path"]])
        sets.one(self.root,self.ident,["map/shared/*"],"auto");self.assertEqual([],sets.load(self.root,self.ident)["plan"]["rules"])
        for paths,m,why in ((["map/sav01/stone_wall_n.png"],"pbrify-v4","Not known to be a color"),(["nada.png"],"keep","No texture"),([p],"nada","--model"),([p],None,"--model")):
            with self.subTest(why),self.assertRaisesRegex(ValueError,why):sets.one(self.root,self.ident,paths,m)
    def test_a_rule_for_a_color_ends_when_the_texture_is_another_map(self):
        p="map/sav01/stone_floor.png";sets.one(self.root,self.ident,[p],"ultrasharp-v2");kinds.correct(self.root,self.ident,{"map":"specular"},paths=[p]);r=self.produce();self.assertTrue(r["ok"],r);self.assertNotIn(p,self.ready());self.assertNotIn(p,[x["path"] for x in runs._wanted(self.root,sets.load(self.root,self.ident),True).values()])
    def test_a_color_that_the_person_named_is_made_here_and_in_the_next_project(self):
        """It happened in a rehearsal: 36 of 40 textures that were labelled as color kept their original, because their names say nothing."""
        from reverseforge import projects
        f=self.base/"sem/gamedata/d3d11/artdata/map/q01";f.mkdir(parents=True);[Image.fromarray(np.random.default_rng(n).integers(60,200,(24,32,3)).astype(np.uint8)).save(f/f"qq{n}.png") for n in (7,8)];flat(f/"qq9.png",(128,128,255),(32,24))
        def read(root):i=sets.add(root,self.base/"sem",authorized=True)["id"];sets.scan(root,i,authorized=True);kinds.sort(root,i,game="ffxii");return i,lambda:{Path(r["path"]).stem:s and (s["class"],s["model"]) for r,s,_ in runs._all(root,sets.load(root,i),True)}
        i,plan=read(self.root);p="gamedata/d3d11/artdata/map/q01/";self.assertEqual({None},set(plan().values()),"nobody knows yet what they are");kinds.correct(self.root,i,{"map":"color"},paths=[p+"qq7.png",p+"qq9.png"]);a=plan();self.assertEqual("color",a["qq7"][0]);self.assertIsNone(a["qq8"]);self.assertIsNone(a["qq9"],"its pixels are vectors: the original stays")
        other=self.base/"outro";projects.init(other,"b","B",authorized=True);_,plan=read(other);self.assertEqual(a,plan(),"the same picture in a later project")
    def test_original_and_result_are_shown_side_by_side(self):
        self.assertRaisesRegex(ValueError,"Nothing of this choice",ch.show,self.root,self.ident,self.base/"ver");self.produce();r=ch.show(self.root,self.ident,self.base/"ver");self.assertEqual((6,2),(r["textures"],r["sheets"]))
        with (self.base/"ver/conferir.csv").open(encoding="utf-8-sig",newline="") as f:v=list(csv.DictReader(f,delimiter=";"))
        self.assertEqual([str(i) for i in range(1,7)],[x["numero"] for x in v]);self.assertFalse([x for x in v if "abre" in x["olhar primeiro"]]);self.assertEqual({""},{x["sua nota"] for x in v});self.assertEqual(2,len(list((self.base/"ver").glob("folha-*.png"))));self.assertEqual(1,ch.show(self.root,self.ident,self.base/"um",find=["map/gate/**"])["textures"]);self.assertRaisesRegex(ValueError,"outside",ch.show,self.root,self.ident,Path(self.root)/"x")
    def test_two_windows_do_not_work_on_the_same(self):
        from reverseforge import projects
        (self.base/"lotes").mkdir();fd=projects.open_lock(self.base/"lotes/.lock");self.addCleanup(os.close,fd);projects.lock_file(fd);self.assertRaisesRegex(ValueError,"another window",self.produce)
    def test_running_it_asks_for_the_batch_and_writes_down_the_numbers(self):
        b=self.prepare(template="albedo");asked=[];exe=self.base/"app-0.26.1/chaiNNer.exe";exe.parent.mkdir();exe.write_bytes(b"")
        def go(found,chain,log,seconds,watch):Path(log).write_text("");asked.append(str(chain));made(b["batch"]);return 0
        self.assertRaisesRegex(ValueError,"authorization",ch.run,b["batch"],authorized=False)
        with patch("reverseforge.chainner.program",return_value={"path":str(exe),"version":"0.26.1","settings":"s","pytorch":{"use_fp16":True}}),patch("reverseforge.chainner._go",go):r=ch.run(b["batch"],authorized=True)
        self.assertEqual((True,0,"fp32",b["files"]),(r["ok"],r["code"],r["precision"],r["made"]));self.assertEqual([b["chain"]],asked);self.assertEqual("fp32",ch.take(b["batch"],authorized=True)["precision"])
    def test_another_model_in_the_window_is_found(self):
        b=self.prepare(template="albedo");p=Path(b["chain"]);made(b["batch"]);p.write_text(p.read_text(encoding="utf-8").replace("4x-","8x-"),encoding="utf-8");self.assertRaisesRegex(ValueError,"another model",ch.take,b["batch"],authorized=True)
    def test_only_folders_of_batches_are_read(self):
        with self.assertRaisesRegex(ValueError,"no batch"):runs.check_plan({"schema_version":1,"kind":"texture-plan","set":self.ident,"folder":sets.load(self.root,self.ident)["folder"],"received":{"folder":"/etc","edges":"mirror","by":"x","precision":"fp32"},"files":[{"path":"a.png","to":["a.png"],"given":"a.png"}]},self.root)
    def test_an_inventory_has_three_answers_and_says_what_is_open(self):
        to=self.base/"inventario.csv";i=ch.inventory(self.root,self.ident,to=to);self.assertEqual(1,i["categorias"]["NPCs"]);self.assertEqual(1,i["categorias"]["Texturas compartilhadas"]);self.assertEqual(1,i["mapas"]["Normal"]);self.assertGreater(i["materiais"]["Pedra"],2);self.assertGreater(i["revisar"]["motivos"]["material"],0);self.assertEqual(1,len(i["equal_files"]["across_categories"]))
        with to.open(encoding="utf-8-sig",newline="") as f:v=list(csv.DictReader(f,delimiter=";"))
        self.assertEqual(i["textures"],len(v));n=next(r for r in v if "n1001" in r["caminho"]);self.assertEqual(("NPCs","alta","Revisar","nenhuma"),(n["categoria"],n["confianca_categoria"],n["material"],n["confianca_material"]))
    def test_a_texture_in_blocks_comes_back_in_blocks(self):
        try:import etcpak  # noqa: F401
        except ImportError:self.skipTest("needs etcpak")
        f=self.base/"dds/gamedata/artdata/map/a";f.mkdir(parents=True);dds.write(Image.open(self.game/"map/sav01/stone_wall.png").convert("RGB").resize((32,32)),f/"stone_block.dds",kind="color",format="bc1");self.ident=sets.add(self.root,self.base/"dds",authorized=True)["id"];sets.scan(self.root,self.ident,authorized=True);kinds.sort(self.root,self.ident,game="ffxii");b=self.prepare();made(b["batch"]);self.assertTrue(ch.take(b["batch"],authorized=True)["ok"])
        j,r=next(iter(runs.made(self.root,sets.load(self.root,self.ident)).values()));x=dds.read(self.root/"runs/jobs"/j/"out/files"/r["to"][0]);self.assertEqual((64,64,7),(x["width"],x["height"],len(x["levels"])))

    def test_a_batch_through_tensorrt_brings_its_border_and_says_its_numbers(self):
        file=self.base/"x.engine";file.write_bytes(b"engine");e={"model":"pbrify-v4","file":str(file),"sha256":hashlib.sha256(b"engine").hexdigest(),"precision":"bf16","tile":256,"card":"RTX","compute":"12.0","tensorrt":"10"}
        with patch("reverseforge.chainner._card",return_value=({},{})),patch("reverseforge.chainner.engine_of",return_value=e):b=self.prepare(template="albedo",model="pbrify-v4",engine="tensorrt")
        d=ch.load(b["batch"])[1];r=d["files"][0];self.assertEqual(("bf16",16),(b["chaiNNer_will_use"],d["settings"]["border"]));self.assertEqual((32+32,24+32),Image.open(Path(b["batch"])/"entrada"/(r["name"]+".png")).size);self.assertEqual(str(file),ch.settings_of(b["chain"])["model"]);made(b["batch"]);t=ch.take(b["batch"],authorized=True);self.assertTrue(t["ok"],t);self.assertEqual("bf16",t["precision"])
        x=[r for _,r in runs.made(self.root,sets.load(self.root,self.ident)).values()];self.assertEqual({("chaiNNer 0.26.1 with TensorRT","bf16",64,48)},{(r["by"],r["precision"],r["width"],r["height"]) for r in x});self.assertTrue(all(r["measured"]["before_tones"]<8 for r in x),"the border is cut off at the right place")

class Engines(unittest.TestCase):
    """The card, TensorRT and chaiNNer are stand-ins here."""
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.base=Path(t.name);self.here={"usable":True,"torch":"2","onnx":"1","tensorrt":"10.15","tensorrt_numbers":["fp32","fp16","bf16"],"compute":"12.0","card":"RTX 5070"};self.asked=[];self.off=.2;self.weights=self.base/"w.pth";self.weights.write_bytes(b"w")
        def side(found,what,*a,**k):
            self.asked.append(what)
            if what=="probe":return self.here
            if what=="onnx":Path(a[1]).write_bytes(b"onnx");return {"seconds":1}
            if what=="info":return self.info
            if what=="speed":return {"ways":{}}
            Path(a[2]).write_bytes(b"png");return {"pictures":[{"finite":True,"mean":self.off,"worst_square":self.off,"shift_red_green_blue":[0,0,0]}],"times_faster":3}
        def go(found,chain,log,seconds,patient):
            self.asked.append("build");c=json.loads(Path(chain).read_text());v=next(n["data"]["inputData"] for n in c["content"]["nodes"] if n["data"]["schemaId"].endswith("save_engine"));self.numbers=next(n["data"]["inputData"] for n in c["content"]["nodes"] if n["data"]["schemaId"].endswith("build_engine"));Path(v["1"],v["2"]+".engine").write_bytes(b"engine");return 0
        self.info={"side":256,"scale":4,"size_was_free":True};self.seam={};tiles=lambda *a:self.asked.append("tiles") or {"pictures":[{"mean":.1,"worst_square":.2,"line":.1,"shift_red_green_blue":[0,0,0],"only_the_engine":[],**self.seam}]}
        for p in (patch("reverseforge.chainner.tiles",tiles),patch("reverseforge.chainner._side",side),patch("reverseforge.chainner._go",go),patch("reverseforge.chainner.home",return_value=self.base/"c"),patch("reverseforge.chainner._model",return_value=self.weights),patch("reverseforge.chainner.program",return_value={"path":str(self.base/"c.exe"),"version":"0.26.1","settings":"s","python":"p","pytorch":{}})):p.start();self.addCleanup(p.stop)
    def test_each_is_made_once_and_used_again(self):
        r=ch.engines(authorized=True);self.assertEqual([("pbrify-v4","bf16",256),("ultrasharp-v2","bf16",256),("pbrify-span-v4","fp16",512),("realistic-rescaler","fp16",512)],[(e["model"],e["precision"],e["tile"]) for e in r["engines"]]);self.assertTrue(r["ok"]);self.assertEqual(4,self.asked.count("build"));self.assertEqual(("fp16",512,512),(self.numbers["1"],self.numbers["3"],self.numbers["8"]));self.assertEqual(b"w",self.weights.read_bytes())
        self.assertFalse(list((self.base/"c/engines").glob("*.onnx")),"a file of 120 MB that nobody needs again");r=ch.engines(authorized=True);self.assertEqual(4,self.asked.count("build"));self.assertEqual({False},{e["again"] for e in r["engines"]});self.assertEqual("bf16",ch.engine_of("pbrify-v4")["precision"])
        c=ch.chains(self.base/"modelos",engine="tensorrt")["chains"];self.assertEqual([True,True,False,False,True],[str(ch.settings_of(x["file"])["model"]).endswith(".engine") for x in c])
        self.here["tensorrt"]="11";self.assertRaisesRegex(ValueError,"Make it again",ch.engine_of,"pbrify-v4")
    def test_what_cannot_be_made_or_is_different_is_named_and_not_used(self):
        self.off=3;e=ch.engines(["pbrify-v4"],authorized=True)["engines"][0];self.assertEqual("refused",e["state"]);self.assertRaisesRegex(ValueError,"no engine that passed .refused",ch.engine_of,"pbrify-v4")
        e=ch.engines(["ultrasharp-v2"],numbers="fp16",authorized=True)["engines"][0];self.assertEqual("not convertible",e["state"]);self.here["tensorrt_numbers"]=["fp32"];e=ch.engines(["pbrify-span-v4"],authorized=True)["engines"][0];self.assertIn("no fp16",e["why"]);self.assertEqual(1,self.asked.count("build"),"nothing is made in other numbers instead")
        self.here["tensorrt"]=None;self.assertRaisesRegex(ValueError,"lacks TensorRT",ch.engines,authorized=True)
    def test_one_that_the_person_made_is_compared_and_used_where_it_lies(self):
        f=self.base.resolve()/"meus/4x_BF16_256.engine";f.parent.mkdir();f.write_bytes(b"mine");bring=lambda **k:ch.adopt(f,"pbrify-v4",numbers="bf16",authorized=True,**k)
        self.assertRaisesRegex(ValueError,"does not tell",ch.adopt,f,"pbrify-v4",numbers=None,authorized=True);self.assertRaisesRegex(ValueError,"authorization",ch.adopt,f,"pbrify-v4",numbers="bf16",authorized=False)
        r=bring();self.assertEqual((True,"ready","bf16",256,"brought",str(f)),(r["ok"],r["state"],r["precision"],r["tile"],r["origin"],r["file"]));self.assertEqual(["tiles"],[x for x in self.asked if x=="tiles"]);self.assertFalse(list((self.base/"c").rglob("*.engine")),"no second copy")
        n=len(self.asked);self.assertFalse(bring()["again"]);self.assertNotIn("compare",self.asked[n:]);r=ch.engines(authorized=True);self.assertEqual([str(f)],[e["file"] for e in r["engines"] if e["model"]=="pbrify-v4"]);self.assertEqual(3,self.asked.count("build"),"eighteen minutes that nobody has to wait again");self.assertEqual(str(f),ch.engine_of("pbrify-v4")["file"])
        self.assertEqual(b"mine",f.read_bytes());f.write_bytes(b"other");self.assertRaisesRegex(ValueError,"changed",ch.engine_of,"pbrify-v4")
    def test_one_that_does_not_fit_is_kept_out_with_its_reason(self):
        f=self.base/"a.engine";f.write_bytes(b"mine");bring=lambda:ch.adopt(f,"pbrify-v4",numbers="bf16",again=True,authorized=True)
        for change,why in ((lambda:self.info.update(scale=2),"enlarges 2 times"),(lambda:(self.info.update(scale=4),setattr(self,"off",3.5)),"away from fp32"),(lambda:(setattr(self,"off",.1),self.seam.update(line=1.9)),"with several tiles, it has a line"),(lambda:self.seam.update(line=.1,only_the_engine=["seam"]),"marks that fp32 does not have: seam"),(lambda:self.info.update(problem="TensorRT does not load this engine"),"does not load")):
            change();r=bring();self.assertEqual((False,"refused"),(r["ok"],r["state"]));self.assertIn(why,r["why"]);self.assertRaisesRegex(ValueError,"no engine that passed",ch.engine_of,"pbrify-v4")
        self.assertEqual(1,len(ch._engines()));self.assertTrue(f.is_file())
    @unittest.skipIf(np is None,"needs numpy")
    def test_tiles_are_cut_where_the_program_cuts_them(self):
        from reverseforge import chainner_side as s
        self.assertEqual([(0,240,0),(240,464,224),(464,619,363)],s.cuts(619,256));self.assertEqual([(0,256,0)],s.cuts(256,256))
        for n in (257,300,480,481,1000):
            v=s.cuts(n,256);self.assertEqual((0,n),(v[0][0],v[-1][1]));self.assertTrue(all(a[1]==b[0] and b[2]<=b[0]-16 and b[2]+256<=n and b[2]+256>=b[1] for a,b in zip(v,v[1:])))
        a=s.pictures(150)[2][:90,:140];twice=lambda x:x.repeat(2,0).repeat(2,1);self.assertLess(abs(s.tiled(a,64,2,twice)-twice(a)).max(),1e-5);self.assertEqual((40,60,3),s.tiled(a[:20,:30],64,2,twice).shape);self.assertLess(abs(s.tiled(a[:20,:30],64,2,twice)-twice(a[:20,:30])).max(),1e-5,"smaller than a tile")
        b=twice(a)*255;c=b.copy();c[:,100:]+=2;self.assertEqual(0,s.apart(b,b)["line"]);self.assertGreater(s.apart(b,c)["line"],ch.LIMIT["line"]);d=b.copy();d[32:48,32:48]+=20;r=s.apart(b,d);self.assertGreater(r["worst_square"],ch.LIMIT["worst_square"]);self.assertLess(r["mean"],ch.LIMIT["mean"],"a mean does not see it")
    def timed(self,trt,auto,fixed):
        """chaiNNer as a stand-in with a given (start, seconds for each million pixels)."""
        f=self.base/"mine.engine";f.write_bytes(b"mine");ch.adopt(f,"pbrify-v4",numbers="bf16",authorized=True);r=lambda v:{"start_seconds":v[0],"seconds_per_megapixel":v[1]}
        with patch("reverseforge.chainner.paces",lambda found,ways:(self.assertEqual({"tensorrt":16,"pytorch":0,"pytorch tile 256":0},{k:b for k,(_,b) in ways.items()}),dict(zip(ways,map(r,(trt,auto,fixed)))))[1]):return ch.speed(authorized=True)["models"][0]
    def test_the_faster_way_is_taken_only_after_it_was_measured(self):
        self.assertEqual("pytorch",ch.faster("pbrify-v4",9e6)[0]);self.assertRaisesRegex(ValueError,"No engine was approved",ch.speed,authorized=True);self.assertRaisesRegex(ValueError,"authorization",ch.speed,authorized=False)
        r=self.timed((11,2.),(1,1.5),(1,1.8));self.assertEqual(("pytorch",None),(r["faster_in_a_long_batch"],r["tensorrt_pays_from_megapixels"]));w=ch.faster("pbrify-v4",500e6);self.assertEqual(("pytorch",0),w[:2]);self.assertNotIn("engine",w[2])
        r=self.timed((11,1.),(1,1.5),(1,1.8));self.assertEqual(("tensorrt",20.0,1.5),(r["faster_in_a_long_batch"],r["tensorrt_pays_from_megapixels"],r["times"]));self.assertEqual("pytorch",ch.faster("pbrify-v4",5e6)[0],"eleven seconds of loading for a small batch");way,_,why=ch.faster("pbrify-v4",50e6);self.assertEqual(("tensorrt",61.0),(way,why["seconds_expected"]["tensorrt"]));self.assertTrue(why["engine"]["file"].endswith("mine.engine"))
        self.timed((11,2.),(1,1.5),(1,1.2));self.assertEqual(("pytorch",256),ch.faster("pbrify-v4",50e6)[:2],"PyTorch with tiles may be the fastest");self.assertEqual("pytorch",ch.faster("ultrasharp-v2",50e6)[0],"what was measured of one model says nothing of another")
    @unittest.skipIf(np is None,"needs numpy")
    def test_the_stages_are_apart_and_both_ways_do_the_same_work(self):
        from reverseforge import chainner_side as s
        seen={"a":[],"b":[]}
        def way(n,ms):
            def run(x):seen[n].append(x.copy());time.sleep(ms/1000);return x.repeat(4,2).repeat(4,3),ms/1000,.0001
            return s.Way(lambda:time.sleep(.03) or 1,lambda x:time.sleep(.02) or run)
        v=s.pictures(64)[:2]+s.pictures(128)[:1]
        with patch.object(s.time,"perf_counter",time.perf_counter):r=s.race({"a":way("a",4),"b":way("b",1)},v,64,4,self.base/"one.png",rounds=2)
        for x in r.values():self.assertEqual({"loading","starting","first_tile"},set(x["seconds"]));self.assertGreaterEqual(x["seconds"]["loading"],.029);self.assertEqual({"inference","transfer","joining","reduction","saving","all"},set(x["batch_seconds"]));self.assertEqual(2,len(x["rounds"]));self.assertLessEqual(sum(y for k,y in x["batch_seconds"].items() if k!="all"),x["batch_seconds"]["all"]+.01)
        self.assertEqual((4,1),(r["a"]["tile_ms"],r["b"]["tile_ms"]));n=(1+1+9)*2;self.assertTrue(all((p==q).all() for p,q in zip(seen["a"][-n:],seen["b"][-n:])));self.assertEqual((128*2,)*2,Image.open(self.base/"one.png").size)
    def test_what_an_engine_calculates_with(self):
        from reverseforge.chainner_side import likeness
        self.assertEqual(["bf16","finer than bf16: fp16, TF32 or fp32","finer than bf16: fp16, TF32 or fp32","unknown"],[likeness(x,2e-5,1e-3) for x in (8e-4,2e-5,1e-7,float("nan"))])
    def test_invalid_numbers_and_moved_colors_do_not_pass(self):
        good={"finite":True,"mean":.1,"shift_red_green_blue":[0,0,.1]};self.assertIsNone(ch.judge({"pictures":[good]}))
        for bad in ({"finite":False},{"mean":1.5},{"shift_red_green_blue":[0,-.9,0]}):self.assertTrue(ch.judge({"pictures":[good,{**good,**bad}]}))
    @unittest.skipIf(np is None,"needs numpy")
    def test_two_ways_are_compared_by_picture_and_time(self):
        from reverseforge import chainner_side as s
        r,shown=s.measure(lambda x:x.repeat(2,2).repeat(2,3),lambda x:x.repeat(2,2).repeat(2,3)+(1/255),s.pictures(32)[:1],runs=2);self.assertAlmostEqual(1,r["pictures"][0]["mean"],1);self.assertTrue(r["pictures"][0]["finite"]);r,_=s.measure(lambda x:x,lambda x:x*np.nan,s.pictures(32)[:1],runs=1);self.assertFalse(r["pictures"][0]["finite"])
