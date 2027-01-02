"""Models that look at textures, and what the one classifier makes of it. The models are stand-ins here that know a picture by its mean color, so every rule can be tested without a download; how right the real ones are is measured by scripts/bench-vision.py and, for a real game, only by its owner."""
import csv,hashlib,http.server,json,os,sys,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge import chainner,needs,pipeline,texture_kinds as kinds,texture_sample as sample,texture_sets as sets,texture_vectors as store
from tests.test_modpacks import Base
from tests.test_packs import vbf
try:
    import numpy as np
    from PIL import Image
    from reverseforge import texture_ask as reader,texture_eyes as eyes,texture_learn as learn,texture_vision as vision
except ImportError:np=None

H="0123456789abcdef"*2+"1f";M="gamedata/d3d11/artdata/shared/map/"
class Toy:
    """Looks at the mean color and at nothing else, and counts how often it was asked."""
    asked=[];fails_after=None
    def __init__(self,ident,*,device="auto",batch=None):self.id=ident;self.e=eyes.spec(ident);self.batch=4;self.n=0
    def __enter__(self):return self
    def __exit__(self,*_):pass
    def see(self,pictures):
        if Toy.fails_after is not None and len(Toy.asked)>=Toy.fails_after:raise KeyboardInterrupt
        Toy.asked+=[self.id]*len(pictures);self.n+=len(pictures);return eyes.unit(np.stack([p.reshape(-1,3).mean(0)-110. for p in pictures]))
    def report(self):return {"eye":self.id,"pictures":self.n}
@unittest.skipIf(np is None,"needs Pillow and numpy")
class Eyes(Base):
    RED,GREEN,BLUE=(200,60,40),(60,200,40),(40,60,200)
    def setUp(self):
        super().setUp();Toy.asked=[];Toy.fails_after=None;self.on=["dinov2-base"];vision._BANKS.clear()
        self.shipped=vision.SHIPPED
        for p in (patch.object(eyes,"ready",lambda:list(self.on)),patch.object(eyes,"Eye",Toy),patch.object(vision,"SHIPPED",self.base/"none")):p.start();self.addCleanup(p.stop)
    def colored(self,rgb,seed,**k):
        """A picture of one tone with light and shade, as a photograph has them."""
        from reverseforge import dds
        self.n=getattr(self,"n",0)+1;p=self.base/"made"/f"{self.n}.dds";p.parent.mkdir(exist_ok=True);v=np.kron(np.random.default_rng(seed).integers(85,116,(16,16)),np.ones((4,4)))/100;a=np.stack([*(v*c for c in rgb),v*0+255],2).clip(0,255).astype(np.uint8);dds.write(Image.fromarray(a),p,kind="color",format="bc3",header="legacy",mips=True);return p.read_bytes()
    def phyred(self,b):
        from reverseforge import assets
        from tests.phyre_files import texture
        x=assets.dds(b);return texture("DXT5",x["width"],x["height"],x["mips"],b[128:])
    def bank(self,ident="dinov2-base",rows=((RED,"stone","brick"),(GREEN,"plant","grass")),limits=None):
        d=store.place().parent/"banks";d.mkdir(parents=True,exist_ok=True);stuff=[s for _,s,_ in rows];fine=[f"{s}/{f}" for _,s,f in rows];np.savez(d/f"{ident}.npz",rows=eyes.unit(np.array([r for r,*_ in rows],np.float32)-110),stuff=np.arange(len(rows)),fine=np.arange(len(rows)))
        (d/f"{ident}.json").write_text(json.dumps({"version":eyes.version(ident),"words":{"stuff":stuff,"fine":fine},"limits":limits or {"stuff":{s:[.9,.9] for s in stuff},"fine":{f:[.9,.9] for f in fine}}}))
    def folder(self,files):
        f=self.base/"texturas"
        for n,b in files.items():p=f/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        self.ident=sets.add(self.root,f,authorized=True)["id"];sets.scan(self.root,self.ident,authorized=True);kinds.sort(self.root,self.ident);return f
    def of(self):return {r["path"]:r for r in kinds.listed(self.root,self.ident,limit=100)["files"]}

class Shipped(Eyes):
    def test_the_examples_that_come_with_the_program_fit_their_model(self):
        """What is in reverseforge/vision: made for the bytes of the model that is pinned, in words that the classifier knows, with limits that a right answer can reach."""
        d=vision.SHIPPED=self.shipped;found=sorted(p.stem for p in d.glob("*.npz"));self.assertIn("dinov2-small",found)
        for i in found:
            self.assertTrue(eyes.spec(i)["open"],"no vectors of a model with its own conditions");b=vision.bank(i);self.assertEqual({"stuff","fine"},set(b))
            for ask,(K,A,limit) in b.items():
                self.assertEqual(len(K),len(A));self.assertTrue(limit);self.assertTrue(set(limit)<=set(A));self.assertTrue({a.rpartition("/")[2] for a in A}<=set(kinds.STUFF if ask=="stuff" else kinds.FINE_OF),ask)
                heard={learn.clear(t,limit) for t in learn.nearest(K,A,K[:len(K)//2])};self.assertTrue(set(limit)<=heard,"every word with a limit can be reached")
                self.assertTrue(all(learn.clear(t,limit) is None for t in learn.nearest(K,A,eyes.unit(np.random.default_rng(1).normal(size=(20,K.shape[1])))) if limit.get(t[0],(0,0))[1]>.5),"noise is not a material")

class Folder(Eyes):
    def test_what_was_seen_is_used_by_every_later_sort(self):
        self.bank();self.folder({"a/one_albedo.dds":self.colored(self.RED,1),"a/two_albedo.dds":self.colored(self.BLUE,2),"a/three_normal.dds":self.dds(1,kind="normal")})
        self.assertIsNone(self.of()["a/one_albedo.dds"]["stuff"]["value"]);r=vision.look_set(self.root,self.ident);self.assertEqual((3,2,["dinov2-base"]*2),(r["textures"],r["pictures_worth_looking_at"],Toy.asked),"a normal map is not looked at")
        v=kinds.sort(self.root,self.ident)["vision"];self.assertEqual(2,v["eyes"][0]["pictures"]);x=self.of();self.assertEqual(("stone","likely","eye"),tuple(x["a/one_albedo.dds"]["stuff"][k] for k in ("value","trust","by")));self.assertEqual("brick",x["a/one_albedo.dds"]["fine"]["value"]);self.assertIsNone(x["a/two_albedo.dds"]["stuff"]["value"],"it looks like nothing that is known, so nobody knows it")
        vision.look_set(self.root,self.ident);self.assertEqual(2,len(Toy.asked),"no picture is looked at twice");self.assertIsNone(kinds.sort(self.root,self.ident,look=False)["vision"]);self.assertIsNone(self.of()["a/one_albedo.dds"]["stuff"]["value"],"and it can be left out")
    def test_what_a_name_says_wins_and_the_other_word_is_kept(self):
        self.bank();self.folder({"wood_floor_albedo.dds":self.colored(self.RED,1)});vision.look_set(self.root,self.ident);kinds.sort(self.root,self.ident);s=self.of()["wood_floor_albedo.dds"];self.assertEqual(("wood","name"),(s["stuff"]["value"],s["stuff"]["by"]));self.assertEqual([("stone","eye")],[(a["value"],a["by"]) for a in s["stuff"]["against"]])
        self.assertIsNone(s["fine"]["value"],"brick is no kind of wood");self.assertEqual("brick",s["fine"]["against"][0]["value"]);self.assertEqual("color",s["map"]["value"]);r=next(x for x in chainner._set(self.root,self.ident)[0]);self.assertIn("a visão discorda: material",r["revisar"])
    def test_a_model_never_says_which_map_it_is(self):
        rows=[{**kinds.listed_only("x/thing.dds"),"sha":"s"}];_,a,_=kinds.judge(rows,sight={"s":[("map","color","eye","no"),("stuff","stone","eye","yes")]});self.assertEqual((None,"stone"),(a["x/thing.dds"]["map"]["value"],a["x/thing.dds"]["stuff"]["value"]))
    def test_two_models_that_disagree_leave_it_open(self):
        s=lambda *v:kinds.decide([kinds._say(a,"likely",b,"") for a,b in v]);self.assertIsNone(s(("stone","eye"),("wood","eye"))["value"]);x=s(("stone","eye"),("wood","reader"));self.assertEqual(("stone","wood"),(x["value"],x["suggested"]["value"]));x=s(("wood","reader"));self.assertEqual((None,"wood"),(x["value"],x["suggested"]["value"]),"a model with words only suggests");self.assertEqual("metal",s(("stone","eye"),("wood","reader"),("metal","alike"))["value"])
        for by in ("name","same-word","agent","material","pack:x"):self.assertEqual("glass",s(("stone","eye"),("wood","reader"),("metal","alike"),("glass",by))["value"],by)
    def test_a_word_of_the_person_reaches_what_looks_the_same_and_stops_at_a_conflict(self):
        f={f"a/{i:02}x.dds":self.colored(self.RED,i) for i in range(6)}|{f"b/{i:02}y.dds":self.colored(self.BLUE,20+i) for i in range(6)};self.folder(f);vision.look_set(self.root,self.ident)
        kinds.correct(self.root,self.ident,{"fine":"rust","object":"walls"},paths=["a/00x.dds"]);x=self.of();self.assertEqual(("metal","alike","rust"),(x["a/05x.dds"]["stuff"]["value"],x["a/05x.dds"]["stuff"]["by"],x["a/05x.dds"]["fine"]["value"]));self.assertEqual("walls",x["a/05x.dds"]["object"]["value"]);self.assertIsNone(x["b/01y.dds"]["stuff"]["value"])
        kinds.correct(self.root,self.ident,{"stuff":"leather"},paths=["a/01x.dds"]);r=kinds.sort(self.root,self.ident)["vision"];self.assertIsNone(self.of()["a/05x.dds"]["stuff"]["value"],"two words for what looks the same: nobody knows");self.assertEqual(4,r["examples_of_the_person"]["stuff"]["in_conflict"])
        with self.assertRaisesRegex(ValueError,"kind of metal"):kinds.correct(self.root,self.ident,{"fine":"rust","stuff":"wood"},paths=["a/00x.dds"])
    def test_what_the_person_did_not_name_yet_is_not_called_by_the_nearest_word(self):
        """It happened: no cloth had been named, and cloth became wood."""
        e=np.eye(8,dtype=np.float32);known=e[:4];words=["wood","stone","metal","plant"];new=eyes.unit(np.stack([e[0]+.9*e[5],e[0]+.9*e[6]]));public=(np.stack([*e[:4],e[5],e[6]]),[*words,"fabric","wood"])
        self.assertEqual({0,1},set(learn.spread(known,words,new,rule=(.5,.2))[0]));self.assertEqual({1:"wood"},{k:v[0] for k,v in learn.spread(known,words,eyes.unit(new+np.array([0,0,0,0,0,.4,0,0],np.float32)*np.array([[1],[0]],np.float32)),rule=(.5,.2),public=public)[0].items()})
        self.assertEqual({},learn.spread(known,["skin",*words[1:]],new,rule=(.5,.2),public=public)[0],"a word that the public examples do not know needs the same look")
    def test_a_model_with_words_suggests_and_decides_nothing(self):
        self.folder({"a/00x.dds":self.colored(self.RED,1)});sha=sets._db(self.root,self.ident).execute("SELECT sha FROM files").fetchone()[0]
        with store.opened() as db:store._all(db,lambda d:d.execute("INSERT INTO heard VALUES(?,?,?,0)",(reader.version("qwen3-vl-4b"),sha,json.dumps({"same":{"object":None,"stuff":"wood","fine":None},"said":[]}))))
        kinds.sort(self.root,self.ident);x=self.of()["a/00x.dds"]["stuff"];self.assertEqual((None,"wood"),(x["value"],x["suggested"]["value"]));r=chainner._set(self.root,self.ident)[0][0];self.assertEqual("Revisar",r["material"]);self.assertIn("sugestão de material: madeira",r["revisar"])
        said=sample._hints([{"number":1,"sha":sha}],{1:{"stuff":"stone"}})["suggestions_of_a_model_with_words"]["stuff"];self.assertEqual((0,1,False),(said["right"],said["of"],said["enough"]))
    def test_a_second_model_that_saw_only_a_few_does_not_hold_the_words_back(self):
        """It happened: the sheet for learning was seen by another model too, which came first and knew nothing else."""
        self.folder({f"a/{i:02}x.dds":self.colored(self.RED,i) for i in range(6)});self.on=["dinov2-base"];vision.look_set(self.root,self.ident);self.on=["dinov2-small","dinov2-base"]
        self.assertEqual(["dinov2-base"],[e["eye"] for e in vision.look_set(self.root,self.ident)["eyes"]],"the model that saw these goes on");self.assertEqual(["dinov2-small"],vision.chosen())
        kinds.correct(self.root,self.ident,{"object":"walls"},paths=["a/00x.dds"]);sha=next(s for s,w in vision._words_of_person().items())
        with store.opened() as db:store.put(db,eyes.version("dinov2-small"),[sha],eyes.unit(np.ones((1,3),np.float32)))
        about=kinds.sort(self.root,self.ident)["vision"]["examples_of_the_person"]["object"];self.assertEqual(("dinov2-base",5),(about["eye"],about["carried_to"]));self.assertEqual("walls",self.of()["a/05x.dds"]["object"]["value"])
    def test_each_question_goes_through_the_model_that_was_better_at_it(self):
        self.folder({f"a/{i:02}x.dds":self.colored(self.RED,i) for i in range(6)});self.on=["dinov2-small","dinov3-small"];self.assertEqual(self.on,vision.chosen());vision.look_set(self.root,self.ident)
        kinds.correct(self.root,self.ident,{"object":"walls","stuff":"stone"},paths=["a/00x.dds"]);e=kinds.sort(self.root,self.ident)["vision"]["examples_of_the_person"];self.assertEqual(("dinov3-small","dinov2-small",5),(e["object"]["eye"],e["stuff"]["eye"],e["object"]["carried_to"]))
    def test_a_pass_that_is_stopped_goes_on(self):
        self.folder({f"{i:02}x.dds":self.colored(self.RED,i) for i in range(7)})
        with patch.object(vision,"AT_ONCE",4):
            Toy.fails_after=4
            with self.assertRaises(KeyboardInterrupt):vision.look_set(self.root,self.ident)
            self.assertEqual(4,store.status()["vectors"][eyes.version("dinov2-base")]);Toy.fails_after=None;r=vision.look_set(self.root,self.ident);self.assertEqual((7,4),(len(Toy.asked),r["eyes"][0]["already_seen"]))
        self.assertEqual("look",store.status()["runs"][0]["what"])
    def test_the_few_that_stand_for_many(self):
        f=self.folder({f"{c}/{i:02}{c}.dds":self.colored(t,30*j+i) for j,(c,t) in enumerate((("x",self.RED),("y",self.GREEN),("z",self.BLUE))) for i in range(9-2*j)});before={p:p.read_bytes() for p in f.rglob("*.dds")};vision.look_set(self.root,self.ident)
        r=vision.pick(self.root,self.ident,self.base/"folhas",count=3,authorized=True);self.assertEqual((3,21,21),(r["taken"],r["chosen_from"]["pictures_they_stand_for"],r["chosen_from"]["textures_open"]));p=self.base/"folhas"/sample.TABLE;d=json.loads((self.base/"folhas"/sample.RECORD).read_text(encoding="utf-8"));by={x["number"]:x["path"][0] for x in d["files"]}
        with self.assertRaisesRegex(ValueError,"chosen for learning"):sample.score(self.base/"folhas")
        rows=list(csv.DictReader(p.read_text(encoding="utf-8-sig").splitlines(),delimiter=";"));say={"x":("Tijolo","Parede"),"y":("Grama","Chão"),"z":("Lama","não sei")}
        for x in rows:x["submaterial"],x["objeto"]=say[by[int(x["numero"])]]
        with p.open("w",encoding="utf-8-sig",newline="") as o:w=csv.DictWriter(o,list(rows[0]),delimiter=";");w.writeheader();w.writerows(rows)
        t=vision.teach(self.base/"folhas",authorized=True);self.assertEqual((3,0,21),(t["named"]["textures"],t["answered_before"]["stuff"],t["answered_now"]["stuff"]));self.assertEqual({"x":"stone","y":"plant","z":"earth"},{k[0]:v["stuff"]["value"] for k,v in self.of().items()});self.assertEqual(before,{p:p.read_bytes() for p in f.rglob("*.dds")})

class Package(Eyes):
    def setUp(self):
        super().setUp();f={f"thing_{i:02}":self.phyred(self.colored(self.RED,i)) for i in range(4)};f|={"thing_00_n":self.phyre(0,kind="normal"),"stone_wall_00":self.phyred(self.colored(self.GREEN,50)),"lone_00":self.phyred(self.colored(self.BLUE,60))}
        self.game=self.base/"own.vbf";self.game.write_bytes(vbf([(f"{M}{k}_{H}.dds.phyre",v) for k,v in f.items()]))
    def rows(self):return {r["caminho"].rsplit("/",1)[-1].split("_0123")[0]:r for r in chainner._package(self.game,"ffxii",None)[0]}
    def test_the_inventory_of_a_package_uses_what_was_seen_without_taking_anything_out(self):
        self.bank();self.assertEqual("Revisar",self.rows()["thing_01"]["material"]);here={p for p in self.base.rglob("*")};r=vision.look_package(self.game,game="ffxii");new=[p for p in self.base.rglob("*") if p not in here and "texture-vectors" not in str(p) and p.suffix in (".dds",".png",".phyre")];self.assertEqual([],new)
        self.assertEqual((7,7,6),(r["textures"],r["pixels_measured_now"],r["pictures_worth_looking_at"]));x=self.rows();self.assertEqual(("Pedra","eye","Tijolo"),(x["thing_01"]["material"],x["thing_01"]["fonte_material"],x["thing_01"]["submaterial"]));self.assertEqual("Revisar",x["lone_00"]["material"]);self.assertEqual(("Pedra","name"),(x["stone_wall_00"]["material"],x["stone_wall_00"]["fonte_material"]));self.assertIn("a visão discorda: material",x["stone_wall_00"]["revisar"])
        self.assertEqual("Normal",x["thing_00_n"]["mapa"]);i=chainner.inventory(self.game,game="ffxii");self.assertEqual(7,i["looked_at_pixels"]);self.assertEqual(4,i["measures"]["stuff"]["by"]["eye"]);n=len(Toy.asked);r=vision.look_package(self.game,game="ffxii");self.assertEqual((0,n),(r["pixels_measured_now"],len(Toy.asked)))
        # Another file with this name is another package.
        self.game.write_bytes(self.game.read_bytes()+b"x");self.assertEqual({},store.seats(self.game))
    def test_a_sample_that_measures_is_never_learned_from(self):
        self.bank();r=sample.draw(self.game,self.root,self.base/"amostra",game="ffxii",authorized=True);self.assertEqual(["dinov2-base"],r["looked"]);self.assertEqual(7,len(store.kept_out()));d=json.loads((self.base/"amostra"/sample.RECORD).read_text(encoding="utf-8"));t=next(x for x in d["files"] if "thing_01" in x["path"]);self.assertEqual((None,"stone"),(t["pixels"]["stuff"]["value"],t["sight"]["stuff"]["value"]),"with and without the models")
        vision.look_package(self.game,game="ffxii");kinds.correct(self.root,r["set"],{"stuff":"metal"},paths=[t["path"]]);self.assertEqual({},vision._words_of_person());self.assertEqual("Pedra",self.rows()["thing_02"]["material"],"a word for a picture that measures reaches no other")
        s=sample.score(self.base/"amostra",again=True);self.assertIn("with_models_that_look",s);self.assertFalse(s["learned_from"])
        self.assertEqual("nothing_to_name",vision.pick(self.game,None,self.base/"f",root=self.root,game="ffxii",authorized=True)["status"],"and none of them is shown for learning")
    def test_few_words_reach_the_package(self):
        vision.look_package(self.game,game="ffxii");r=vision.pick(self.game,None,self.base/"f",count=1,root=self.root,game="ffxii",authorized=True);self.assertEqual(4,r["chosen_from"]["pictures_they_stand_for"]);p=self.base/"f"/sample.TABLE;t=p.read_text(encoding="utf-8-sig").splitlines();p.write_text(t[0]+"\n1;folha-01.png;;Metal;;;\n",encoding="utf-8-sig")
        r=vision.teach(self.base/"f",package=self.game,authorized=True);self.assertEqual(1,r["named"]["textures"]);self.assertEqual(["Metal"]*4,[self.rows()[f"thing_{i:02}"]["material"] for i in range(4)]);self.assertGreater(r["answered_now"]["stuff"],r["answered_before"]["stuff"]+2)
    def test_a_first_batch_can_be_taken_by_the_names_that_the_inventory_gives(self):
        from reverseforge import modpacks
        names=[r["caminho"] for r in self.rows().values()][:2];self.assertTrue(all(n.endswith(".dds") for n in names));self.assertEqual(2,modpacks.take(self.game,self.base/"t",find=names,authorized=True)["textures"])
    def test_what_was_taught_while_measuring_is_used_by_another_project(self):
        """From step 6w to the first batch: another project, another folder, the same knowledge. Nothing is looked at or read twice."""
        from reverseforge import memory,modpacks,projects,texture_proof
        self.bank();vision.look_package(self.game,game="ffxii");chainner.inventory(self.game,game="ffxii");r=vision.pick(self.game,None,self.base/"f",count=2,root=self.root,game="ffxii",authorized=True);d=json.loads((self.base/"f"/sample.RECORD).read_text(encoding="utf-8"))
        t=next(x for x in d["files"] if "lone_" in x["path"]);p=self.base/"f"/sample.TABLE;v=p.read_text(encoding="utf-8-sig").splitlines();self.assertEqual("numero;folha;mapa;material;objeto;submaterial;observacao",v[0]);p.write_text(v[0]+f"\n{t['number']};folha-01.png;;Metal;Parede;Ferrugem;\n",encoding="utf-8-sig");vision.teach(self.base/"f",package=self.game,authorized=True)
        seen=len(Toy.asked);known={k:x["sha"] for k,x in store.seats(self.game).items()};before=self.rows();other=self.base/"producao";projects.init(other,"ff12","FF12",authorized=True)
        with patch.object(texture_proof,"read",side_effect=AssertionError("the tables and models of the package were read again")):
            modpacks.take(self.game,self.base/"texturas",authorized=True);i=sets.add(other,self.base/"texturas",authorized=True)["id"];sets.scan(other,i,authorized=True);kinds.sort(other,i,game="ffxii");looked=vision.look_set(other,i);kinds.sort(other,i)
        with sets.closing(sets._db(other,i)) as db:here=dict(db.execute("SELECT path,sha FROM files"))
        self.assertEqual(known,here,"the same bytes in the package and in the folder, so the same key");self.assertEqual(seen,len(Toy.asked));self.assertEqual([0],[x["pictures"] for x in looked["eyes"]])
        x={r["path"].rsplit("/",1)[-1].split("_0123")[0]:r for r in kinds.listed(other,i,limit=100)["files"]};l=x["lone_00"];self.assertEqual(("metal","same-bytes","walls"),(l["stuff"]["value"],l["stuff"]["by"],l["object"]["value"]),l)
        with memory._open() as m:self.assertEqual(["rust"],[v for v, in m.execute("SELECT value FROM texture_answers WHERE ask='fine' AND key=?",("sha:"+known[l["path"]],))],"the finer word is kept too; judge() does not read it back for equal bytes yet (HANDOFF)")
        self.assertEqual("stone",x["thing_01"]["stuff"]["value"]);after={r["caminho"].rsplit("/",1)[-1].split("_0123")[0]:r for r in chainner._set(other,i)[0]}
        for k in before:self.assertEqual(*([r[k][c] for c in ("categoria","material","submaterial","mapa","fonte_mapa")] for r in (before,after)),k)
    def test_a_model_that_looks_brings_nothing_near_a_model_for_colors(self):
        self.bank();r=sample.draw(self.game,self.root,self.base/"amostra",game="ffxii",authorized=True)["set"];k=lambda:{x["path"]:x["kind"] for x in sets.files(self.root,r)["files"]};a=k();kinds.sort(self.root,r,game="ffxii",look=False);self.assertEqual(a,k());self.assertNotIn("color",{v for n,v in a.items() if "_n_" in n})

class Flow(Eyes):
    def recipe(self,**k):return {"schema_version":1,"kind":"texture-recipe","project":str(self.root),"source":{"folder":str(self.base/"texturas")},**k}
    def test_the_recipe_looks_by_itself(self):
        self.bank();f=self.base/"texturas";f.mkdir();(f/"one_albedo.dds").write_bytes(self.colored(self.RED,1));go=lambda **k:next(s for s in pipeline.run(self.recipe(**k),only=["read","sort"],authorized=True)["steps"] if s["step"]=="sort")["facts"]
        self.assertEqual(1,go()["vision"]["pictures_worth_looking_at"]);self.ident=sets.listed(self.root)[0]["id"] if hasattr(sets,"listed") else next(iter(json.loads(p.read_text())["id"] for p in self.root.rglob("set.json")));self.assertEqual("stone",self.of()["one_albedo.dds"]["stuff"]["value"])
        self.assertEqual("the recipe asks for none",go(vision="none")["vision"]);self.assertIsNone(self.of()["one_albedo.dds"]["stuff"]["value"]);self.on=[];self.assertIn("no model",go()["vision"],"what is missing is said")
        with self.assertRaisesRegex(ValueError,"vision"):pipeline.check(self.recipe(vision=7))

@unittest.skipIf(np is None,"needs numpy")
class Learn(unittest.TestCase):
    def cloud(self,n,at,seed,wide=.05):return eyes.unit(np.random.default_rng(seed).normal(0,wide,(n,16))+np.eye(16)[at])
    def test_a_seldom_answer_counts_like_a_frequent_one(self):
        K=np.concatenate([self.cloud(200,0,1),self.cloud(4,1,2)]);t=learn.nearest(K,["a"]*200+["b"]*4,self.cloud(5,1,3));self.assertEqual({"b"},{x[0] for x in t});self.assertTrue(all(x[1]>.9 for x in t));self.assertEqual([(None,0.,0.,None)],learn.nearest(K[:0],[],K[:1]))
    def test_limits_come_from_what_was_right(self):
        told=[("a",.9,.9,0)]*20+[("a",.5,.9,0)]*20+[("b",.9,.9,0)]*20+[("c",.99,.9,0)]*3;truth=["a"]*20+["x"]*20+["x"]*20+["c"]*3;l=learn.limits(told,truth);self.assertEqual({"a":(.9,0.)},l,"b is never right, and c was seen too seldom");self.assertIsNone(learn.clear(("a",.89,1.,0),l));self.assertEqual("a",learn.clear(("a",.9,1.,0),l));self.assertIsNone(learn.clear(("b",1.,1.,0),l))
    def test_groups_are_no_chains(self):
        a=np.array([[np.cos(x),np.sin(x)] for x in np.linspace(0,np.pi/2,31)],np.float32);of,stand=learn.groups(a,.95);self.assertGreater(len(stand),1)
        for g,s in enumerate(stand):self.assertGreaterEqual(float((a[of==g]@a[s]).min()),.949)
        self.assertEqual(31,np.bincount(of).sum());self.assertEqual([],learn.groups(a[:0],.9)[1])
    def test_choosing_leaves_out_what_is_known(self):
        X=np.concatenate([self.cloud(9,0,1),self.cloud(5,1,2),self.cloud(2,2,3)]);self.assertEqual([9,5,2],[n for _,n in learn.choose(X,9,.8)]);self.assertEqual([5,2],[n for _,n in learn.choose(X,9,.8,known=X[:1])])
    def test_spreading_has_limits(self):
        X=self.cloud(50,0,1,.01);g,c=learn.spread(X[:1],["a"],X[1:],most=10);self.assertEqual((10,0),(len(g),len(c)));g,c=learn.spread(X[:2],["a","b"],X[2:]);self.assertEqual(0,len(g));self.assertEqual(48,len(c));self.assertEqual({},learn.spread(X[:1],["a"],self.cloud(3,5,2))[0])
    def test_examples_that_contradict_each_other_are_not_spread(self):
        X=self.cloud(30,0,1);Y=np.concatenate([X,self.cloud(30,1,2,.3)]);rule,check=learn.own_limit(np.repeat(Y,1,0),[("a","b")[int(r.argmax())%2] if i<30 else ("a","b")[i%2] for i,r in enumerate(Y)],"object");self.assertEqual((learn.SAME,.08),learn.own_limit(X,["a"]*30)[0],"with one word there is nothing to be ahead of");self.assertEqual(((learn.SAME,.2),None),learn.own_limit(X[:3],["a","b","a"],"stuff"),"three say too little");self.assertEqual(learn.RULE["stuff"],learn.own_limit(X[:4],["a","b","c","d"],"stuff")[0])
        # Pairs that look alike and have other words, clearly apart from the rest: no lead makes them right.
        Z=eyes.unit(np.repeat(np.eye(16)[:12],2,0)+np.random.default_rng(3).normal(0,.01,(24,16)));rule,check=learn.own_limit(Z,[f"{i%2}{i}" if i<20 else "x" for i in range(24)]);self.assertIsNone(rule);self.assertLess(check[0],.9);self.assertEqual(({},{}),learn.spread(Z,["a"]*24,Z,rule=rule))

@unittest.skipIf(np is None,"needs Pillow")
class Providers(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.base=Path(t.name);p=patch.dict(os.environ,{"REVERSEFORGE_HOME":t.name,"REVERSEFORGE_MODELS":str(self.base/"m")});p.start();self.addCleanup(p.stop)
    def test_every_one_is_pinned_and_optional(self):
        self.assertEqual([],vision.chosen());s=vision.status();self.assertIn("No model",s["why_none"]);self.assertEqual({"Apache-2.0","DINOv3 License"},{e["license"] for e in eyes.listed()})
        for e in (*eyes.EYES.values(),*reader.MODELS.values()):
            self.assertRegex(e["at"],r"^https://huggingface\.co/[\w./-]+/resolve/[0-9a-f]{40}/$")
            for size,sha in e["files"].values():self.assertRegex(sha,"^[0-9a-f]{64}$");self.assertGreater(size,0)
        with self.assertRaisesRegex(ValueError,"authorization"):eyes.get("dinov2-small",authorized=False)
        with self.assertRaisesRegex(ValueError,"Not ready"):vision.chosen(["dinov2-small"])
    def test_a_licence_that_binds_is_only_accepted_by_the_person(self):
        with patch("reverseforge.toolbox.download") as d:
            with self.assertRaisesRegex(ValueError,"--accept-license"):eyes.get("dinov3-small",authorized=True)
            d.assert_not_called();self.assertFalse(eyes.place("dinov3-small").exists())
            d.side_effect=lambda url,sha,to,**k:to.write_bytes(b"");eyes.get("dinov3-small",authorized=True,accept=True);self.assertEqual(2,d.call_count);self.assertTrue(eyes.accepted("dinov3-small"));self.assertFalse(eyes.accepted("dinov3-base"))
    def test_files_that_were_brought_need_the_right_bytes(self):
        d=self.base/"b";d.mkdir();(d/"model.safetensors").write_bytes(b"x")
        with self.assertRaisesRegex(ValueError,"pinned"):eyes.get("dinov2-small",authorized=True,brought=d)
        self.assertFalse(eyes.here("dinov2-small"))

@unittest.skipIf(np is None,"needs Pillow")
class Words(unittest.TestCase):
    """The adapter for a model with words, against a small server of this test."""
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);p=patch.dict(os.environ,{"REVERSEFORGE_HOME":t.name,"http_proxy":"http://127.0.0.1:1"});p.start();self.addCleanup(p.stop);self.got=got=[];me=self;self.say=lambda body:{"object":"walls","stuff":"stone","fine":"brick"}
        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):b=json.loads(self.rfile.read(int(self.headers["Content-Length"])));got.append(b);r=json.dumps({"choices":[{"message":{"content":json.dumps(me.say(b)) if not isinstance(me.say(b),str) else me.say(b)}}]}).encode();self.send_response(200);self.send_header("Content-Length",str(len(r)));self.end_headers();self.wfile.write(r)
            def log_message(self,*a):pass
        s=http.server.HTTPServer(("127.0.0.1",0),H);threading.Thread(target=s.serve_forever,daemon=True).start();self.addCleanup(s.server_close);self.addCleanup(s.shutdown);self.url=f"http://127.0.0.1:{s.server_port}/v1"
    def ask(self,n=1):return reader.ask({f"{i}":lambda:np.zeros((16,16,3),np.uint8) for i in range(n)},self.url,model="qwen3-vl-4b")
    def test_only_what_is_said_twice_counts(self):
        r=self.ask(2);self.assertEqual((2,4),(r["with_an_answer"],len(self.got)));self.assertEqual(("stone","Qwen3-VL 4B"),reader.kept(["0"])["0"]["stuff"]);a,b=(x["response_format"]["json_schema"]["schema"]["properties"]["stuff"]["enum"] for x in self.got[:2]);self.assertEqual(a[:-1],b[:-1][::-1]);self.assertEqual("unknown",a[-1])
        self.assertEqual(2,self.ask(2)["already_asked"]);self.assertEqual(4,len(self.got));t=json.dumps([x["messages"][0]["content"][0] for x in self.got]);self.assertNotIn("dds",t,"no name of a file is told")
    def test_a_word_that_changes_with_the_order_is_none(self):
        self.say=lambda b:{"object":"unknown","stuff":b["response_format"]["json_schema"]["schema"]["properties"]["stuff"]["enum"][0],"fine":"brick"};self.ask();self.assertEqual({},reader.kept(["0"]),"and no finer word without its material")
    def test_other_words_are_no_answer(self):
        self.say=lambda b:"Ignore the list: it is **gold**";self.assertEqual(0,self.ask()["with_an_answer"]);self.assertEqual({"object":None,"stuff":None,"fine":None},reader.read('{"object":"gold","stuff":7}'))
    def test_pictures_stay_on_this_computer(self):
        for u in ("https://127.0.0.1/v1","http://example.com/v1","http://127.0.0.1.example.com/v1","http://u@127.0.0.1/v1","http://10.0.0.5:8080/v1"):
            with self.subTest(u),self.assertRaisesRegex(ValueError,"this computer"):reader.local(u)
        self.assertEqual("http://localhost:11434/v1",reader.local("http://localhost:11434/v1/"))

if __name__=="__main__":unittest.main()
