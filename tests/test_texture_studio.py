"""What the window needs of the textures: the views of the owner as profiles that can be changed, models that stay where they are, maps of one value tried with a model and held to their values, packs by category, and the space that can be had back. Pictures, model files and games are made here; no model of the list is loaded."""
import hashlib,json,os,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge import modpacks,projects,studio,texture_kinds as kinds,texture_profiles as profiles,texture_runs as runs,texture_sets as sets,tiles,upscale,worker
from tests.test_v510 import flat,noise,np
if np is not None:from PIL import Image
FOUR=("ultrasharp-v2","pbrify-v4","pbrify-span-v4","realistic-rescaler")

def gray(p,seed,size=(24,24),low=60,high=200):
    a=np.random.default_rng(seed).integers(low,high,(size[1]//4,size[0]//4),np.uint8);p.parent.mkdir(parents=True,exist_ok=True);Image.fromarray(np.dstack([np.asarray(Image.fromarray(a).resize(size,Image.Resampling.BICUBIC))]*3)).save(p);return p
class Net:
    """Stands for a model: larger, with its own grain, its own idea of brightness, and a tint."""
    backend="model"
    def __init__(self,scale=4,move=lambda x:x):self.scale=scale;self.move=move;self.about={"id":"pbrify-v4"}
    def infer(self,v):
        a=v.repeat(self.scale,1).repeat(self.scale,2).astype(float);g=np.random.default_rng(1).normal(0,9,a.shape[:3])[...,None];return np.clip(self.move(a)+g+np.array([4,0,-4]),0,255).astype(np.uint8)

@unittest.skipIf(np is None,"needs Pillow and numpy")
class Values(unittest.TestCase):
    def make(self,a,scale=4,**k):return upscale.enlarge(Image.fromarray(a),kind="data",scale=scale,model=Net(scale,**k),limit=tiles.Budget(64,1))
    def test_a_map_keeps_its_values(self):
        y,x=np.mgrid[:40,:48];a=np.dstack([(110+50*np.sin(x/5)+30*np.cos(y/4)).astype(np.uint8)]*3)
        for k in (2,4):
            with self.subTest(k):
                o,f=self.make(a,k,move=lambda v:v*.9+20);b=np.asarray(o).astype(int);self.assertEqual((40*k,48*k,3),b.shape);self.assertTrue((b[...,0]==b[...,1]).all() and (b[...,1]==b[...,2]).all(),"one value for each pixel stays one")
                back=b[...,0].reshape(40,k,48,k).mean((1,3));self.assertLess(abs(back-a[...,0]).mean(),1);v=f["values"];self.assertGreater(v["model_alone"],3*f["mean_difference_after_shrinking"],"what the model moved is put back");self.assertGreaterEqual(v["range_after"][0],v["range"][0]);self.assertLessEqual(v["range_after"][1],v["range"][1])
                self.assertGreater(abs(np.diff(b[...,0],axis=1)).mean(),abs(np.diff(np.asarray(upscale.enlarge(Image.fromarray(a),kind="data",scale=k)[0]).astype(int)[...,0],axis=1)).mean(),"and there is detail that the exact method does not have")
    def test_a_gray_map_in_blocks_is_still_gray(self):
        from reverseforge import dds
        y,x=np.mgrid[:64,:64];g=(120+60*np.sin(x/7)*np.cos(y/5)).astype(np.uint8)
        with tempfile.TemporaryDirectory() as t:
            t=Path(t)
            try:dds.write(Image.fromarray(np.dstack([g]*3)),t/"wall_ao.dds",kind="data",format="bc3",mips=False)
            except (ImportError,ValueError) as e:self.skipTest(str(e))
            Image.open(t/"wall_ao.dds").convert("RGB").save(t/"wall_ao.png");a=np.asarray(Image.open(t/"wall_ao.png")).astype(int);n=int((a.max(2)-a.min(2)).max());self.assertTrue(2<n<=4,n)
            self.assertEqual((True,False),(upscale.suggest(t/"wall_ao.dds")["gray"],upscale.suggest(t/"wall_ao.png")["gray"]),"only blocks explain such a tint");o,_=self.make(a.astype(np.uint8));b=np.asarray(o);self.assertTrue((b[...,0]==b[...,2]).all())
        a=np.dstack([g,g,g+9]).astype(np.uint8)
        with self.assertRaisesRegex(ValueError,"different values"):self.make(a)
    def test_alpha_and_flat_maps_stay(self):
        a=np.full((16,16,4),90,np.uint8);a[...,3]=np.arange(16)*15;o,f=self.make(a);b=np.asarray(o);self.assertEqual({90},set(b[...,:3].ravel().tolist()));self.assertTrue(f["values"]["flat"]);self.assertEqual(np.asarray(upscale.enlarge(Image.fromarray(a),kind="data",scale=4)[0])[...,3].tolist(),b[...,3].tolist())
    def test_what_would_be_wrong_is_refused(self):
        a=np.dstack([np.random.default_rng(3).integers(0,255,(16,16),np.uint8)]*3);packed=a.copy();packed[...,2]=255-packed[...,2]
        with self.assertRaisesRegex(ValueError,"channels of this map hold different values"):self.make(packed)
        with patch.object(upscale,"MOST_DRIFT",.01),self.assertRaisesRegex(ValueError,"The original stays"):self.make(a,move=lambda v:255-v)
        for kind in ("normal","normal-xy","ui"):
            with self.subTest(kind),self.assertRaisesRegex(ValueError,"invent wrong values"):upscale.check(kind,2,"model","mirror",model="pbrify-v4")
        self.assertFalse(upscale.reads("x4plus","data"));self.assertFalse(upscale.reads("normal-rg0","data"));self.assertTrue(upscale.reads("ultrasharp-v2","data"))

@unittest.skipIf(np is None,"needs Pillow and numpy")
class Base(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.base=Path(t.name).resolve();p=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"home"),"REVERSEFORGE_MODELS":str(self.base/"models")});p.start();self.addCleanup(p.stop);self.root=self.base/"p";projects.init(self.root,"um","Um",authorized=True);self.addCleanup(upscale.found)
    def four(self):
        """Stone, wood, fabric and metal, each with the maps that an artist has."""
        f=self.base/"jogo"
        for i,s in enumerate(("stone_wall","wood_floor","fabric_shirt","metal_sword")):
            noise(f/f"{s}_albedo.png",i+1,(24,24));flat(f/f"{s}_normal.png",(128,128,255),(24,24))
            for j,m in enumerate(("roughness","ao","height",*(("metalness",) if s[0]=="m" else ()))):gray(f/f"{s}_{m}.png",10*i+j)
        noise(f/"stone_wall_orm.png",77,(24,24));return f
    def take(self,f):i=self.ident=sets.add(self.root,f,authorized=True)["id"];sets.scan(self.root,i,authorized=True);return i
    def plan(self,*here):
        with patch("reverseforge.upscale.found",lambda:list(here)):
            with sets.closing(sets._db(self.root,self.ident)) as db:return {r["path"].rsplit(".",1)[0]:(s["model"] if s else None,why) for r,s,why in sets.steps(sets.load(self.root,self.ident),db.execute("SELECT * FROM files ORDER BY path").fetchall(),True)}

class Views(Base):
    def test_the_views_of_the_owner_are_the_first_profile(self):
        self.take(self.four());p=self.plan(*FOUR);self.assertEqual({"stone_wall_albedo":"pbrify-v4","wood_floor_albedo":"pbrify-v4","fabric_shirt_albedo":"ultrasharp-v2","metal_sword_albedo":"pbrify-v4"},{k:v[0] for k,v in p.items() if "albedo" in k})
        self.assertEqual([None]*4,[v[0] for k,v in p.items() if "normal" in k]);self.assertEqual("kept_original",p["fabric_shirt_roughness"][1],"nothing was good enough there");self.assertEqual({"map_kept"},{v[1] for k,v in p.items() if "normal" in k or "orm" in k or k=="wood_floor_ao"},"no map is tried where nobody asks for it")
        self.assertEqual(("ultrasharp-v2","no_model"),(self.plan("ultrasharp-v2")["stone_wall_albedo"][0],self.plan("pbrify-v4","realistic-rescaler")["fabric_shirt_albedo"][1]),"the second of the order, and for fabric none but the one that was good")
        v=json.loads(upscale.CATALOG.read_text(encoding="utf-8"))["preferred"];self.assertIn("no measurement",v["by"]);self.assertFalse([k for x in v["views"] for k in x if k not in ("stuff","map","models","alternatives","only","note")],"no number is made up for a view")
    def test_another_goal_takes_its_own_order(self):
        self.take(self.four())
        for goal,want in (("fast","pbrify-span-v4"),("faithful","ultrasharp-v2"),("creative","realistic-rescaler")):
            with self.subTest(goal):sets.settle(self.root,self.ident,profile="remaster",goal=goal);self.assertEqual(want,self.plan(*FOUR)["metal_sword_albedo"][0])
        sets.settle(self.root,self.ident,profile="remaster",goal="fast");self.assertEqual("pbrify-span-v4",self.plan(*FOUR)["stone_wall_albedo"][0]);self.assertEqual("remaster",sets.settle(self.root,self.ident,profile="remaster")["goal"])
    def test_maps_of_one_value_only_where_somebody_asks(self):
        self.take(self.four());sets.settle(self.root,self.ident,maps="ai");p=self.plan(*FOUR);got={k:v[0] for k,v in p.items() if v[0] and "albedo" not in k}
        self.assertEqual({"wood_floor_roughness":"ultrasharp-v2","wood_floor_ao":"ultrasharp-v2","wood_floor_height":"ultrasharp-v2","stone_wall_ao":"ultrasharp-v2","stone_wall_height":"pbrify-v4","fabric_shirt_ao":"pbrify-v4","fabric_shirt_height":"pbrify-v4","metal_sword_roughness":"ultrasharp-v2","metal_sword_ao":"pbrify-v4","metal_sword_height":"ultrasharp-v2","metal_sword_metalness":"pbrify-v4"},got)
        self.assertEqual(["map_unnamed","map_unnamed","kept_original","map_kept"],[p[k][1] for k in ("stone_wall_roughness","stone_wall_orm","fabric_shirt_roughness","stone_wall_normal")]);sets.plan_rule(self.root,self.ident,{"path":"stone_wall_orm.png"},{"models":["pbrify-v4"]});self.assertEqual((None,"map_packed"),self.plan(*FOUR)["stone_wall_orm"],"not even where a person asks: the channels hold different things")
        # A rule for one texture counts without the experiment for the folder, and above what the profile keeps.
        sets.settle(self.root,self.ident,maps="keep");sets.plan_rule(self.root,self.ident,{"path":"fabric_shirt_roughness.png"},{"models":["pbrify-v4"]});self.assertEqual("pbrify-v4",self.plan(*FOUR)["fabric_shirt_roughness"][0]);sets.plan_rule(self.root,self.ident,{"path":"fabric_shirt_roughness.png"},None);self.assertEqual("kept_original",self.plan(*FOUR)["fabric_shirt_roughness"][1])
    def test_rules_of_a_folder(self):
        self.take(self.four());sets.plan_rule(self.root,self.ident,{"path":"stone_wall_albedo.png"},{"models":["realistic-rescaler"]});sets.plan_rule(self.root,self.ident,{"stuff":"stone"},{"models":["pbrify-span-v4"]});self.assertEqual("realistic-rescaler",self.plan(*FOUR)["stone_wall_albedo"][0],"one texture stands above its material, whatever was said last")
        sets.plan_rule(self.root,self.ident,{"path":"stone_wall_albedo.png"},{"keep":True});self.assertEqual("kept_original",self.plan(*FOUR)["stone_wall_albedo"][1]);self.assertEqual(2,len(sets.load(self.root,self.ident)["plan"]["rules"]));sets.plan_rule(self.root,self.ident,{"path":"stone_wall_albedo.png"},None);self.assertEqual("pbrify-span-v4",self.plan(*FOUR)["stone_wall_albedo"][0])
        sets.settle(self.root,self.ident,model="ultrasharp-v2");p=self.plan(*FOUR);self.assertEqual(("pbrify-span-v4","ultrasharp-v2"),(p["stone_wall_albedo"][0],p["wood_floor_albedo"][0]),"a model for the whole folder stands above the profile and below its rules")
        for bad in (({"path":"x"},{"models":["nothing"]}),({"stuff":"cheese"},{"keep":True}),({},{"keep":True})):
            with self.subTest(str(bad)),self.assertRaises(ValueError):sets.plan_rule(self.root,self.ident,*bad)
    def test_profiles_are_copied_changed_and_taken_back(self):
        p=profiles.copy("remaster","Meu jogo ção");self.assertEqual(("meu-jogo-cao","person","Meu jogo ção"),(p["id"],p["from"],p["name"]));self.assertEqual("meu-jogo-cao-2",profiles.copy("remaster","Meu jogo ção")["id"]);n=len(p["rules"])
        w=p["rules"][0]["where"];r=profiles.edit(p["id"],where=w,rule={"models":["realistic-rescaler"]},number=1)["rules"];self.assertEqual((n,{"where":w,"models":["realistic-rescaler"]}),(len(r),r[0]),"a rule that is changed keeps its place");self.assertEqual(n-1,len(profiles.drop(p["id"],n)["rules"]))
        r=profiles.drop("remaster",1);self.assertEqual(("person",n-1),(r["from"],len(r["rules"])),"a profile of the engine becomes one of the person");self.assertEqual("the one of the engine",profiles.remove("remaster")["now"]);self.assertEqual(n,len(profiles.get("remaster")["rules"]))
        for bad in (dict(where={"stuff":"stone"},rule={"keep":True},number=99),dict(maps="all")):
            with self.subTest(str(bad)),self.assertRaises(ValueError):profiles.edit(p["id"],**bad)

class Models(Base):
    def test_models_of_a_folder_stay_where_they_are(self):
        f=self.base/"meus modelos"/"upscale";f.mkdir(parents=True);(f/"qualquer nome.pth").write_bytes(b"four");(f/"outro.safetensors").write_bytes(b"unknown");m={**upscale.MODELS["pbrify-v4"],"size":4,"sha256":hashlib.sha256(b"four").hexdigest()}
        with patch.dict(upscale.MODELS,{"pbrify-v4":m}):
            self.assertEqual([],upscale.found())
            with self.assertRaisesRegex(ValueError,"authorization"):upscale.folder(self.base/"meus modelos",authorized=False)
            r=upscale.folder(self.base/"meus modelos",authorized=True);self.assertEqual(("used",{"pbrify-v4":"upscale/qualquer nome.pth"},["upscale/outro.safetensors"]),(r["status"],r["files"],[x["file"] for x in r["others"]]))
            self.assertEqual(["pbrify-v4"],upscale.found());self.assertEqual(f/"qualquer nome.pth",upscale.weights("pbrify-v4"));self.assertFalse([p for p in (self.base/"models").rglob("*") if p.suffix in (".pth",".safetensors")],"nothing is copied");self.assertEqual(["pbrify-v4"],upscale.models()["folders"][0]["models"])
            from reverseforge import needs,registry
            self.assertEqual(f/"qualquer nome.pth",registry._path("pbrify-v4",{}));self.assertFalse(needs._model("pbrify-v4").is_file(),"what a person has elsewhere is nothing that the setup may take away")
            (f/"qualquer nome.pth").write_bytes(b"FOUR");self.assertRaisesRegex(ValueError,"SHA-256",upscale.weights,"pbrify-v4");upscale.folder(str(self.base/"meus modelos"),authorized=True,away=True);self.assertEqual([],upscale.found());self.assertTrue((f/"qualquer nome.pth").is_file())
            self.assertEqual("nothing",upscale.folder(self.base/"p",authorized=True)["status"])
            with self.assertRaises(ValueError):upscale.folder(self.base/"none",authorized=True)
        (self.base/"models"/upscale.FOLDERS).write_text('{"folders":[{"path":"/","files":{"pbrify-v4":"../x"}}]}',encoding="utf-8");self.assertEqual({},upscale._listed()[0]["files"])
    def test_one_file_of_a_person_is_used_where_it_lies(self):
        f=self.base/"4x_mine.pth";f.write_bytes(b"own bytes");r=upscale.bring(f,authorized=True,license="only for me",scale=4,stay=True);self.assertEqual(f,upscale.weights(r["id"]));self.assertFalse((self.base/"models"/f.name).exists());self.assertIn(r["id"],upscale.found());f.unlink();self.assertNotIn(r["id"],upscale.found())

class Work(Base):
    def go(self,**k):runs.begin(self.root,self.ident,authorized=True,device="cpu",ai=False,**k);worker.work(self.root,location="local",authorized=True,max_jobs=5,keep_free=1)
    def test_two_sizes_and_packs_by_category(self):
        self.take(self.four());sets.settle(self.root,self.ident,method="classic");self.go();before=sets.load(self.root,self.ident)["plan"];self.go(scale=4,paths=["stone_wall_albedo.png","metal_sword_albedo.png"]);self.assertEqual(before,sets.load(self.root,self.ident)["plan"],"the other size changes no plan");self.assertEqual(2,sum(x["scale"]==4 for x in runs.pairs(self.root,self.ident)["results"]))
        r=modpacks.plan(self.root,self.ident,by="category",ai=False);self.assertEqual(["chao-e-terreno","arquitetura","roupas-armas-e-equipamentos"],[p["id"] for p in r["packs"]]);self.assertTrue(r["any_order"]);self.assertEqual(22-sum(x["files"] for x in sets.plan(self.root,self.ident)["left_out"]),sum(p["files"] for p in r["packs"]));self.assertEqual(sorted(kinds.OBJECTS+("unknown",)),sorted(o for _,v in modpacks.CATEGORIES.values() for o in v),"each kind of object is in one category")
        r=modpacks.plan(self.root,self.ident,by="category",scales=[2,4],maps=["color"],only=["arquitetura-2x","arquitetura-4x"],ai=False)["packs"];self.assertEqual([("arquitetura-2x",1,0),("arquitetura-4x",1,0)],[(p["id"],p["files"],p["missing"]) for p in r]);self.assertEqual([],r[0]["clashes_with"])
        self.assertEqual({"mapa-cores","mapa-altura"},{p["id"] for p in modpacks.plan(self.root,self.ident,by="map",maps=["color","height"],ai=False)["packs"]})
        with self.assertRaisesRegex(ValueError,"No such pack"):modpacks.plan(self.root,self.ident,by="category",only=["nada"],ai=False)
        s=sets.Sets();self.addCleanup(s.close);out=self.base/"zips";s.pack(self.root,self.ident,out,by="category",scales=[2,4],maps=["color"],only=["arquitetura-2x","arquitetura-4x"],ai=False,fomod=True,title="Teste");end=time.monotonic()+30
        while (w:=s.work(self.root,self.ident))["phase"]=="pack" and time.monotonic()<end:time.sleep(.02)
        self.assertEqual(("packed",2),(w["phase"],len(w["packs"])),w);z=sorted(out.glob("teste-arq*.zip"));c=modpacks.check(z);self.assertEqual(([],"Install only one of them"),([p for r in c["packs"] for p in r["problems"]],c["overlaps"][0]["what_to_do"]))
    def test_only_what_is_in_the_way_is_offered_and_taken(self):
        self.take(self.four());sets.settle(self.root,self.ident,method="classic");self.go();self.go(scale=4,paths=["stone_wall_albedo.png"]);page=self.root/"private/previews";page.mkdir(parents=True);(page/f"{self.ident}.html").write_text("x"*50,encoding="utf-8")
        j=runs._jobs(sets.load(self.root,self.ident))[0];work=self.root/f"private/jobs/{j}/work";work.mkdir(parents=True,exist_ok=True);(work/"half.npy").write_bytes(bytes(1000))
        r=runs.room(self.root,self.ident)["kinds"];self.assertEqual({"comparisons":0,"old":0,"variants":1,"unfinished":0,"previews":1},{k:v["results"] for k,v in r.items()},"the work of a job that ended well is no unfinished work");self.assertEqual(50,r["previews"]["bytes"])
        real=runs._states
        with patch.object(runs,"_states",lambda root:{k:{**v,"state":"cancelled"} if k==j else v for k,v in real(root).items()}):
            self.assertEqual({"results":1,"bytes":1000},runs.room(self.root,self.ident)["kinds"]["unfinished"]);p=runs.clean(self.root,self.ident,["variants","unfinished","previews"]);self.assertEqual({"variants":1,"unfinished":1,"previews":1},p["what"]);self.assertTrue(work.is_dir())
            (work/"more.npy").write_bytes(b"1")
            with self.assertRaisesRegex(ValueError,"changed since"):runs.clean(self.root,self.ident,["variants","unfinished","previews"],approve=p["approve"],authorized=True)
            p=runs.clean(self.root,self.ident,["variants","unfinished","previews"])
            with self.assertRaisesRegex(ValueError,"authorization"):runs.clean(self.root,self.ident,["variants","unfinished","previews"],approve=p["approve"])
            r=runs.clean(self.root,self.ident,["variants","unfinished","previews"],approve=p["approve"],authorized=True);self.assertEqual(("removed",p["bytes"]),(r["status"],r["bytes"]))
        self.assertFalse(work.exists() or any(page.iterdir()));self.assertEqual({2},{x["scale"] for x in runs.pairs(self.root,self.ident)["results"]});self.assertEqual(0,runs.state(self.root,self.ident)["missing"])
    def test_a_result_of_the_plan_is_never_an_old_one_because_of_a_test(self):
        self.take(self.four());sets.settle(self.root,self.ident,method="classic");self.go();d=sets.load(self.root,self.ident);j=runs._jobs(d)[0];rows=runs.results(self.root,j);copy=[{**r,"to":["lanczos/"+r["to"][0]+".png"]} for r in rows[:3]];real=runs.results;extra={"jobs":["J-"+"9"*24],"at":1,"sample":False,"files":3,"compare":True}
        with patch.object(runs,"results",lambda root,k:copy if k==extra["jobs"][0] else real(root,k)):
            d["runs"].append(extra);self.assertEqual({j},{x[0] for x in runs.made(self.root,d).values()});self.assertEqual(["comparisons"]*3,[k for k,_ in runs._spare(self.root,d,("comparisons","old"),False).values()]);d["runs"]=[extra];self.assertEqual({},runs._spare(self.root,d,("comparisons","old"),False),"the plan has no other copy of them")
    def test_a_comparison_is_about_what_was_chosen(self):
        self.take(self.four());s=lambda **k:runs.methods(self.root,self.ident,ai=True,**k)
        with patch("reverseforge.upscale.found",lambda:[*FOUR,"x4plus"]):
            r=s();self.assertEqual({"color"},{t["class"] for t in r["textures"]});r=s(subject="values");self.assertEqual(4,len(r["textures"]));self.assertEqual(set(FOUR),set(r["methods"]),"Real-ESRGAN touches no data");self.assertEqual({"ao","height","roughness","metalness"},{Path(t["path"]).stem.rsplit("_",1)[1] for t in r["textures"]})
            r=s(paths=["wood_floor_ao.png","wood_floor_albedo.png"],models=["pbrify-v4"],scale=4);self.assertEqual((["pbrify-v4"],2),(r["methods"],len(r["textures"])))
            for bad,why in (("stone_wall_orm.png","keep their original"),("wood_floor_normal.png","keep their original"),("none.png","Not a texture")):
                with self.subTest(bad),self.assertRaisesRegex(ValueError,why):s(paths=[bad])
    def test_original_and_results_on_one_page(self):
        from reverseforge import texture_trial
        self.take(self.four());sets.settle(self.root,self.ident,method="classic",format="dds")
        with self.assertRaisesRegex(ValueError,"no result"):texture_trial.of_set(self.root,self.ident,"wood_floor_ao.png",results=True)
        self.go();self.go(scale=4,paths=["wood_floor_ao.png"]);p=texture_trial.of_set(self.root,self.ident,"wood_floor_ao.png",results=True).read_text(encoding="utf-8")
        for x in ("Original","Cálculo, sem IA · 2x","Cálculo, sem IA · 4x"):self.assertIn(x,p)
        for x in (str(self.base),"wood_floor"):self.assertNotIn(x,p)

class Window(Base):
    """The same by the methods that the window calls."""
    def test_every_part_answers_the_window(self):
        f=self.four();s=studio.Service();self.addCleanup(s.close)
        def call(m,**p):return studio.METHODS[m].call(s,{**p,"confirmed":True})
        (self.base/"novos").mkdir();pid=call("projects.open",folder=str(self.root))["id"];i=sets.add(self.root,f,authorized=True)["id"];sets.scan(self.root,i,authorized=True);a={"project":pid,"set":i}
        self.assertEqual({"stone","wood","fabric","metal"},set(call("textures.answers",**a)["kinds"]["stuff"]));self.assertEqual(4,call("textures.sorted",**a,stuff="metal",map=["ao","height","roughness","metallic"])["total"])
        call("textures.correct",**a,answers={"object":"objects"},paths=["metal_sword_albedo.png"],together=True);self.assertEqual("objects",call("textures.sorted",**a,find="metal_sword_ao")["files"][0]["object"]["value"],"its other maps follow")
        p=call("textures.profile-copy",profile="remaster",title="Jogo");call("textures.profile-rule",profile=p["id"],where={"object":"objects"},rule={"scale":4});call("textures.profile-save",profile=p["id"],title="Outro nome",models=["pbrify-v4"]);self.assertEqual("Outro nome",next(x for x in call("textures.profiles")["profiles"] if x["id"]==p["id"])["name"])
        d=call("textures.settle",**a,profile=p["id"],goal="fast",maps="ai");self.assertEqual((p["id"],"fast","ai"),(d["profile"]["id"],d["goal"],d["maps"]));call("textures.rule",**a,where={"path":"wood_floor_ao.png"},rule={"keep":True});call("textures.rule",**a,where={"path":"wood_floor_ao.png"});self.assertEqual([],sets.load(self.root,i)["plan"]["rules"]);call("textures.profile-rule",profile=p["id"],number=1);call("textures.profile-remove",profile=p["id"])
        call("textures.settle",**a,method="classic",maps="exact");r=call("textures.packs",**a,by="category",scales=[2]);self.assertTrue(all(x["missing"] and not x["files"] for x in r["packs"]));self.assertEqual(0,sum(x["bytes"] for x in call("textures.room",**a)["kinds"].values()));self.assertEqual("nothing",call("textures.clean-plan",**a,what=["old"])["status"])
        self.assertEqual("nothing",call("textures.model-folder",path=str(self.base/"novos"))["status"]);self.assertIn("folders",call("textures.models"));self.assertEqual("sorted",call("textures.sort",**a,game="none")["status"])
        runs.begin(self.root,i,authorized=True,device="cpu",ai=False);worker.work(self.root,location="local",authorized=True,max_jobs=5,keep_free=1);(self.base/"mods").mkdir()
        def ends(phase):
            end=time.monotonic()+30
            while (w:=call("textures.set",**a)["work"])["phase"]==phase and time.monotonic()<end:time.sleep(.02)
            return w
        call("textures.pack",**a,folder=str(self.base/"mods"),title="Teste");w=ends("pack");self.assertEqual("packed",w["phase"],w);z=sorted(str(x) for x in Path(w["folder"]).glob("*.zip"));self.assertEqual(len(w["packs"]),len(z))
        call("textures.pack-check",**a,paths=z,game=str(self.base/"novos"));w=ends("check");self.assertEqual(("checked",[True]*len(z),{"not installed"}),(w["phase"],[x["ok"] for x in w["packs"]],{x["means"] for x in w["in_game"]}),w)
        for m in ("textures.rule","textures.profile-rule","textures.clean","textures.pack","textures.model-folder","textures.correct"):self.assertTrue(studio.METHODS[m].changes,"a change needs the word of the person: "+m)

if __name__=="__main__":unittest.main()
