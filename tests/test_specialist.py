"""The guided specialist, from an installed game to what the person saw. The games are folders written by the tests; no game was started."""
import contextlib,io,json,shutil,unittest,unittest.mock
from pathlib import Path
from reverseforge import assets,cli,engine_profile,inside,memory,nif,phyre_mesh,repack,specialist,ueanim,unreal_models
from tests.phyre_files import model
from tests.test_creation import bsa
from tests.test_graphics import files
from tests.test_nif import AT,FACES,glb,plain
from tests.test_packs import vbf
from tests.test_phyre_mesh import remade,taller
from tests.test_purpose import pillow
from tests.test_repack import Base
from tests.test_uetex import asset

state=lambda r:{x["step"]:x["state"] for x in r["steps"]}
class Words(unittest.TestCase):
    def test_what_a_wish_asks_for(self):
        for wish,want in (("texturas do chão 2x",("larger","texture",[])),("ground textures 4x with ai",("larger","texture",[])),("trocar a textura da placa",("edit","texture",[])),("mudar o modelo 3D da espada",("edit","model",[])),("change the mesh of a sword",("edit","model",[])),("mudar a animação de andar",("edit","movement",[])),("ray tracing",("no",None,["light"])),("texturas 2x e DLSS",("larger","texture",["upscaler"])),("2x",("larger","texture",[]))):
            way,what,no=specialist.asked(wish);self.assertEqual((way,what,[x["what"] for x in no]),want,wish)
        with self.assertRaisesRegex(ValueError,"was understood"):specialist.asked("bom dia")
    def test_every_step_names_a_part_that_exists(self):
        import importlib
        for by in specialist.BY.values():
            for x in by.split(", "):m,f=x.split(".");self.assertTrue(hasattr(importlib.import_module("reverseforge."+m),f),x)
        self.assertEqual({n for v in specialist.STEPS.values() for n in v},set(specialist.TITLE));self.assertEqual(engine_profile.clues(["x64/FFXII.vbf"])[0]["engine"],"phyreengine")
@unittest.skipUnless(pillow(),"needs Pillow and NumPy")
class Cases(Base):
    def setUp(self):
        super().setUp();self.game=self.dir/"Jogo";(self.game/"Data").mkdir(parents=True);(self.game/"SkyrimSE.exe").write_bytes(b"MZ");(self.game/"Data"/"Skyrim.esm").write_bytes(b"TES4");self.all=files(self.dir);self.p=self.game/"Data"/"own.bsa";self.p.write_bytes(bsa(self.all,105));self.case=self.dir/"caso"
    def start(self,wish,game=None,name="caso"):return specialist.start(game or self.game,wish,self.dir/name,authorized=True)
    def go(self,name="caso",**k):return specialist.go(self.dir/name,authorized=True,**k)
    def copy(self):
        for x in (self.case/"mod"/"Data").rglob("*"):
            if x.is_file():to=self.game/"Data"/x.relative_to(self.case/"mod"/"Data");to.parent.mkdir(parents=True,exist_ok=True);shutil.copy(x,to)
    def test_larger_textures_up_to_the_game(self):
        before=self.p.read_bytes();r=self.start("texturas 2x");self.assertEqual((r["engine"],r["way"],r["next"]["step"],r["next"]["who"]),("creation","larger","find","engine"));self.assertEqual(r["steps"][0]["found"]["packages"],{"BSA":1});self.assertTrue(r["steps"][1]["found"]["facts"])
        # Skyrim reads open files first, so its archive is not replaced. One of them lies there already, of another mod.
        other=self.game/"Data/textures/own/a.dds";other.parent.mkdir(parents=True);other.write_bytes(b"another mod");r=self.go();self.assertEqual(r["next"]["step"],"install");self.assertIn(str(self.game),r["next"]["say"]);self.assertIn("outro mod",r["next"]["say"]);self.assertEqual((self.case/"original/Data/textures/own/a.dds").read_bytes(),b"another mod")
        self.assertEqual({k:v for k,v in state(r).items() if v!="done"},{"install":"waiting","see":"waiting","learn":"waiting"});self.assertEqual(self.p.read_bytes(),before);self.assertEqual({x["path"] for x in r["result"]["open_files"]},{"textures/own/a.dds","textures/own/a_n.dds","textures/own/lone_big.dds"})
        # Saying that it is there does not help: the files are looked at.
        self.assertEqual(self.go()["next"]["step"],"install")
        with self.assertRaisesRegex(ValueError,"nothing to tell yet"):specialist.tell(self.case,True)
        self.copy();r=self.go();self.assertEqual((r["next"]["step"],state(r)["install"]),("see","done"));r=specialist.tell(self.case,True,note="no castelo");self.assertEqual((r["next"]["step"],set(state(r).values())),(None,{"done"}));self.assertIn("apague só os arquivos",r["next"]["say"]);self.assertEqual(self.p.read_bytes(),before)
        with memory._open() as db:kept=json.dumps([dict(x) for x in db.execute("SELECT * FROM runs WHERE tool='game'")])
        self.assertIn('"done"',kept)
        for x in ("own","Jogo","castelo"):self.assertNotIn(x,kept)
        self.assertEqual(self.start("texturas 2x",name="outro")["steps"][1]["found"]["seen_in_games"],{"BSA":{"worked":1,"did_not":0}})
    def test_a_model_goes_to_an_editor_and_back(self):
        """In a game that does not take open files, the package is replaced, and its copy lies in the case."""
        (self.game/"Data"/"Skyrim.esm").rename(self.game/"Data"/"Oblivion.esm");before=self.p.read_bytes();self.start("mudar o modelo 3D");r=self.go();self.assertEqual((r["next"]["step"],r["next"]["files"]),("change",["edit/01/sheet.glb"]));self.assertEqual(self.go()["next"]["step"],"change")
        (self.case/"edit/01/sheet.glb").write_bytes(glb([("Sheet#1",{"at":[(x,y,z+1) for x,y,z in AT],"faces":FACES})],plain()));r=self.go();self.assertEqual(r["next"]["step"],"install");self.assertEqual((self.case/"original"/"own.bsa").read_bytes(),before);pack=inside.PACKS["BSA"](Path(r["result"]["package"]));got={x["path"].replace("\\","/"):b"".join(pack.pieces(x)) for x in pack.rows};self.assertEqual(nif.shapes(nif.Nif(got["meshes/own/sheet.nif"]))[0][0].at[0],(0,0,1));self.assertEqual(got["textures/own/a.dds"],self.all[1][1])
        shutil.copy(r["result"]["package"],self.p);self.go();r=specialist.tell(self.case,False,note="o jogo fechou");self.assertEqual((state(r)["see"],r["next"]["step"]),("no","see"));self.assertIn("original/own.bsa",r["next"]["say"]);self.assertEqual(self.start("mudar o modelo 3D",name="outro")["steps"][1]["found"]["seen_in_games"],{"BSA":{"worked":0,"did_not":1}})
    def test_a_picture_of_unreal_goes_into_a_small_package(self):
        g=self.dir/"Irreal";(g/"Own/Content/Paks").mkdir(parents=True);p=g/"Own/Content/Paks/pakchunk0-Windows.pak";b,q=asset("DXT5",64,64,7,2);repack.make(p,{"Own/T_Wall.uasset":b"the names","Own/T_Wall.uexp":b,"Own/T_Wall.ubulk":q,"Own/other.txt":b"x"},"pak-11");before=p.read_bytes();r=self.start("trocar a textura da parede",g);self.assertEqual((r["engine"],r["way"]),("unreal","edit"));r=self.go();self.assertEqual(r["next"]["step"],"change",r)
        from PIL import Image,ImageOps
        f=self.case/r["next"]["files"][0];i=Image.open(f);i.load();ImageOps.mirror(i).save(f);r=self.go();self.assertEqual(r["next"]["step"],"install",r);self.assertIn("ReverseForge_P.pak",r["next"]["say"]);shutil.copy(r["result"]["package"],p.parent);r=self.go();self.assertEqual(r["next"]["step"],"see");self.assertIn("apague o pacote novo",specialist.tell(self.case,True)["next"]["say"]);self.assertEqual(p.read_bytes(),before)
    def test_a_movement_of_unreal(self):
        """The reader of Unreal is a stand-in; the keys, the way back and the small package are ours."""
        from tests import test_ueanim as T
        b=T.own();name="Own/Content/Anims/AS_Walk";g=self.dir/"Irreal";(g/"Own/Content/Paks").mkdir(parents=True);p=g/"Own/Content/Paks/pakchunk0-Windows.pak";repack.make(p,{name+".uasset":b"the names",name+".uexp":b,"Own/Content/T_Wall.uasset":b"x"},"pak-11")
        def reads(container,asset,*,content=None,**k):x,facts=ueanim.glb(content(),"AS_Walk",T.Movement.about(None));return x,{"movement":"AS_Walk",**facts}
        with unittest.mock.patch.object(unreal_models,"to_glb",reads):
            self.start("mudar a animação",g);r=self.go();self.assertEqual((r["next"]["step"],r["next"]["files"]),("change",["edit/01/AS_Walk.glb"]),r);f=self.case/"edit/01/AS_Walk.glb";f.write_bytes(T.Movement.turned(None,f.read_bytes(),{("b0#0","translation"):lambda v:(.5,0,0)}));r=self.go()
        self.assertEqual(r["next"]["step"],"install",r);pack=inside.PACKS["PAK"](Path(r["result"]["package"]));now=next(b"".join(pack.pieces(x)) for x in pack.rows if x["path"].endswith(".uexp"));self.assertEqual(ueanim.read(now)["tracks"][0]["translation"],[(0.0,(50.0,0.0,0.0))])
    def test_many_files_are_for_the_person_to_choose(self):
        p=self.game/"Data"/"many.bsa";p.write_bytes(bsa([(f"meshes\\own\\m{i}.nif",plain()) for i in range(12)],105));self.start("mudar um modelo 3D");r=self.go();self.assertEqual((r["next"]["step"],len(r["next"]["choose_from"])),("take",12));self.assertEqual(self.go()["next"]["step"],"take")
        r=self.go(pick=["meshes/own/none.nif"]);self.assertEqual(r["next"]["step"],"find");r=self.go(pick=["Meshes\\own\\m7.nif"]);self.assertEqual((r["next"]["step"],r["steps"][3]["found"]["files"]),("change",[{"path":"meshes/own/m7.nif","file":"edit/01/m7.glb"}]))
        with self.assertRaisesRegex(ValueError,"already taken out"):self.go(pick=["meshes/own/m1.nif"])
    def test_in_unreal_the_class_or_the_name_says_what_a_file_is(self):
        """Every file there ends in .uasset. Found with a published game: materials were offered as models, and what is packed with Oodle was not seen at all."""
        for n,want in (("G/Content/Props/SM_Crane.uasset","model"),("G/Content/T_Wall_N.uasset","texture"),("G/Content/Textures/wall.uasset","texture"),("G/Content/Geometries/Boom-2_Mesh.uasset","model"),("G/Content/MI_Wall.uasset","material"),("G/Content/Cliff_LayerInfo.uasset","other"),("G/Content/AS_Walk.uasset","movement"),("G/Content/thing.uasset",None)):self.assertEqual(assets.called(n)[0],want,n)
        g=self.dir/"Irreal";(g/"Own/Content/Paks").mkdir(parents=True);p=g/"Own/Content/Paks/pakchunk0-Windows.pak";all={f"Own/Content/{n}.uasset":b"x" for n in ("Props/SM_Crane_01","Props/SM_Crane_02","Props/SM_Wall","Props/MI_Crane","Textures/T_Crane","Maps/Crane_LayerInfo","Stairs/SM_Step")};repack.make(p,all,"pak-11")
        def found(wish,name):self.start(wish,g,name);r=self.go(name);return r,next(s for s in r["steps"] if s["step"]=="find")
        # The name of the game lies in every path, so it is no word for anything.
        _,f=found("change the 3D model of the crane","a");self.assertEqual((f["found"]["files"],f["found"]["subjects"]["only"],f["found"]["such_as"],f["found"]["only_by_name"]),(2,["crane"],["Own/Content/Props/SM_Crane_01.uasset","Own/Content/Props/SM_Crane_02.uasset"],2))
        _,f=found("change the 3D model of the teapot","b");self.assertEqual((f["found"]["files"],f["found"]["by_words"]),(4,False));_,f=found("trocar a textura crane","c");self.assertEqual(f["found"]["such_as"],["Own/Content/Textures/T_Crane.uasset"])
        r,f=found("change an animation","d");self.assertEqual(f["state"],"no");self.assertIn("None of the packages",r["not_possible"][0]["why"])
        whole=inside.PACKS["PAK"]
        class Shut(whole):
            def __init__(self,path):
                super().__init__(path)
                for r in self.rows:r["problem"]="unsupported"
        with unittest.mock.patch.dict(inside.PACKS,{"PAK":Shut}):
            r,f=found("change the 3D model of the crane","e");self.assertEqual((f["state"],f["found"]["packed_with_oodle"]),("no",2));self.assertIn("ooz",r["not_possible"][0]["instead"][0]);self.assertEqual(len(self.go("e")["not_possible"]),1)
            self.assertIn("Oodle",specialist.advice(g,[("Own/Content/Paks/pakchunk0-Windows.pak",1)],"change the 3D model of the crane")["not_possible"][0]["why"])
        # With its reader there, the same case goes on.
        self.assertEqual(next(s for s in self.go("e")["steps"] if s["step"]=="find")["state"],"done")
    def test_a_game_with_phyreengine(self):
        g=self.dir/"Doze";g.mkdir();p=g/"FFXII.vbf";b=model();p.write_bytes(vbf([("gamedata/own/pole.dae.phyre",b),("gamedata/own/x.txt",b"x")]));r=self.start("mudar o modelo 3D",g);self.assertEqual(r["engine"],"phyreengine");r=self.go();self.assertEqual(r["next"]["step"],"change",r);f=self.case/r["next"]["files"][0];f.write_bytes(remade(f.read_bytes(),{"Pole#1":taller}));r=self.go();self.assertEqual(r["next"]["step"],"install",r)
        pack=inside.PACKS["VBF"](Path(r["result"]["package"]));got=b"".join(pack.pieces(next(x for x in pack.rows if x["path"].endswith(".phyre"))));self.assertEqual([x.count for x in phyre_mesh.Model(got).parts],[4,16])
        # Only the changed file, as an open file. The engine finds it by its hash, in whatever folder the loader reads, and no second package is made.
        self.assertEqual([x["path"] for x in r["result"]["open_files"]],["gamedata/own/pole.dae.phyre"]);self.assertEqual(len(pack.rows),1);f=self.case/"work/result/open/gamedata/own/pole.dae.phyre";self.assertEqual(f.read_bytes(),got);self.assertIn("carregador",r["next"]["say"]);before=p.read_bytes()
        self.assertEqual(self.go()["next"]["step"],"install");to=g/"mods/deploy/any/own/pole.dae.phyre";to.parent.mkdir(parents=True);to.write_bytes(b"another mod");self.assertEqual(self.go()["next"]["step"],"install");shutil.copy(f,to);r=self.go();self.assertEqual(r["next"]["step"],"see");self.assertEqual(p.read_bytes(),before)
        r=specialist.tell(self.case,True);self.assertIsNone(r["next"]["step"]);self.assertIn("result.open_files",r["next"]["say"])
    def test_what_is_not_done_is_said_with_the_reason(self):
        r=self.start("ray tracing");self.assertEqual((r["way"],r["next"]["step"],[x["step"] for x in r["steps"]]),("no","advise",["look","know","advise"]));self.assertTrue(r["steps"][2]["found"]["tools"]);self.assertEqual(self.go()["next"]["step"],"advise")
        (self.game/"EasyAntiCheat").mkdir();(self.game/"EasyAntiCheat"/"a.dll").write_bytes(b"MZ");r=self.start("texturas 2x",name="b");self.assertEqual((r["way"],r["not_possible"][0]["what"]),("no","anticheat"))
        e=self.dir/"vazio";e.mkdir();r=self.start("texturas 2x",e,"c");self.assertEqual(r["not_possible"][0]["what"],"packages")
        with self.assertRaisesRegex(ValueError,"outside of the game"):specialist.start(self.game,"2x",self.game/"caso",authorized=True)
        with self.assertRaisesRegex(ValueError,"authorization"):specialist.start(self.game,"2x",self.dir/"d")
    def test_a_case_goes_on_from_its_file_and_is_not_changed_by_hand(self):
        self.start("texturas 2x");self.assertEqual(specialist.show(self.case)["next"]["step"],"find");self.go();self.assertEqual(specialist.show(self.case),self.go());p=self.case/specialist.CASE;p.write_text(p.read_text(encoding="utf-8").replace("waiting","done"),encoding="utf-8")
        with self.assertRaisesRegex(ValueError,"changed by hand"):specialist.show(self.case)
    def test_an_agent_is_told_the_way_in_the_game_of_the_project(self):
        from reverseforge import games,projects,projectview
        root=self.dir/"P";projects.init(root,"demo","Demo",authorized=True);self.assertNotIn("in_the_game",projectview.state(root,"texturas 2x"));g=games.Games().link(root,self.game,authorized=True)["id"];games.index(root,g);r=projectview.state(root,"texturas 2x")["in_the_game"]
        self.assertEqual((r["way"],r["package"],r["kind"],r["files"],r["ask_with"],r["job"]),("larger","Data/own.bsa","BSA",4,"game_take",{"type":"package-graphics","params":{"wish":"texturas 2x"}}));self.assertLess(len(json.dumps(r)),900)
        r=projectview.state(root,"mudar o modelo 3D e ray tracing")["in_the_game"];self.assertEqual((r["job"]["params"]["put"],[x["what"] for x in r["not_possible"]]),({"PATH":"id of the changed file"},["light"]));self.assertEqual(projectview.state(root,"ray tracing")["in_the_game"]["way"],"no");self.assertNotIn("in_the_game",projectview.state(root,"descompilar o jogo"))
        self.assertEqual(specialist.advice(self.game,[("Data/own.bsa",1)],"texturas 2x",guard=["X"])["way"],"no")
    def test_an_agent_leads_a_whole_case_by_its_tools_alone(self):
        """From the wish to the checked package, with nothing but questions to the MCP server. The person links the game, gives the grant and runs the worker."""
        from reverseforge import games,jobs,mcp_server,projects,worker
        root=self.dir/"P";projects.init(root,"demo","Demo",authorized=True);games.index(root,games.Games().link(root,self.game,authorized=True)["id"]);before={p:p.read_bytes() for p in self.game.rglob("*") if p.is_file()}
        g=mcp_server.Grants(self.dir/"grants");g.allow(root,types=("package-graphics",),data=True,take=True,authorized=True);server=mcp_server.Session(g);server.answer(json.dumps({"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"1"}}}));said=[]
        def ask(tool,**a):
            r=server.answer(json.dumps({"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":tool,"arguments":a}}));r=json.loads(r) if isinstance(r,(str,bytes)) else r;t=r["result"]["content"][0]["text"];said.append(len(t));self.assertFalse(r["result"].get("isError"),t);return json.loads(t)
        name=ask("projects")["projects"][0]["id"];way=ask("state",project=name,goal="texturas 2x")["in_the_game"];self.assertEqual((way["way"],way["ask_with"]),("larger","game_take"))
        given=ask("game_take",project=name,files=[way["package"]],reason="texturas maiores")["files"];job=ask("job_submit",project=name,type=way["job"]["type"],files=[given[0]["id"]],params={**way["job"]["params"],"change":True})["job_id"]
        self.assertEqual(ask("jobs",project=name,job=job)["state"],"queued");worker.work(root,location="local",authorized=True,max_jobs=1,keep_free=1);done=ask("jobs",project=name,job=job);o=done["outcome"];self.assertEqual((done["state"],o["feasible"],o["ready"]>0,o["package"],o["seen_in_the_game"]),("done","part",True,"own.bsa",False));self.assertTrue(o["install"]);self.assertEqual((o["left_out"][0]["files"],bool(o["left_out"][0]["why"])),(1,True));self.assertLess(len(json.dumps(o)),1500)
        t=ask("results",project=name,job=job);self.assertIn("own.bsa.receipt.json",json.dumps(t));self.assertEqual({p:p.read_bytes() for p in self.game.rglob("*") if p.is_file()},before);self.assertNotIn(str(self.dir),json.dumps([done,t]));self.assertLess(sum(said),12000)
    def led(self,wish,take,change,other=None):
        """An agent with nothing but its tools, from the wish to the package. The person gives the grant, runs the worker and changes one file in an editor."""
        from reverseforge import artifacts,games,jobs,mcp_server,projects,worker
        root=self.dir/"P";projects.init(root,"demo","Demo",authorized=True);games.index(root,games.Games().link(root,self.game,authorized=True)["id"]);g=mcp_server.Grants(self.dir/"grants");g.allow(root,types=("package-study","package-graphics"),data=True,take=True,authorized=True);server=mcp_server.Session(g);server.answer(json.dumps({"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"test","version":"1"}}}));said=[]
        def ask(tool,**a):
            r=server.answer(json.dumps({"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":tool,"arguments":a}}));r=json.loads(r) if isinstance(r,(str,bytes)) else r;t=r["result"]["content"][0]["text"];said.append(t);self.assertFalse(r["result"].get("isError"),t);return json.loads(t)
        def job(x,files,**params):
            j=ask("job_submit",project=name,type=x["type"],files=files,params={**x["params"],**params})["job_id"];worker.work(root,location="local",authorized=True,max_jobs=1,keep_free=1);d=ask("jobs",project=name,job=j);self.assertEqual(d["state"],"done",d);return j,d
        before={p:p.read_bytes() for p in self.game.rglob("*") if p.is_file()};name=ask("projects")["projects"][0]["id"];way=ask("state",project=name,goal=wish)["in_the_game"];self.assertEqual((way["way"],way["take_out"]["params"]),("edit",{"take":[take],"as":"glb"}))
        pack=ask("game_take",project=name,files=[way["package"]],reason=wish)["files"][0]["id"];j,_=job(way["take_out"],[pack]);f=[x for x in ask("results",project=name,job=j)["rows"] if x["name"].endswith(".glb")];self.assertEqual(len(f),1,said[-1])
        out=root/"runs/jobs"/j/"out";glb_=next(out.rglob("*.glb"));new=root/"inputs"/"changed.glb";new.write_bytes(change(glb_.read_bytes()));changed=artifacts.add(root,"inputs/changed.glb",authorized=True,origin="Blender")["id"]
        found=[x["id"] for x in ask("files",project=name)["rows"] if x["name"]=="changed.glb"];self.assertEqual(found,[changed]);j,d=job(way["job"],[pack,changed],put={take:changed},change=True);o=d["outcome"];self.assertEqual((o["package"],o["seen_in_the_game"],bool(o["install"])),("own.bsa",False,True))
        self.assertEqual({p:p.read_bytes() for p in self.game.rglob("*") if p.is_file()},before);self.assertNotIn(str(self.dir),"".join(said));self.assertLess(sum(map(len,said)),16000);p=inside.PACKS["BSA"](root/"runs/jobs"/j/"out"/"own.bsa");return {x["path"].replace("\\","/"):b"".join(p.pieces(x)) for x in p.rows}
    def test_an_agent_leads_a_model_by_its_tools_alone(self):
        got=self.led("mudar o modelo 3D","meshes/own/sheet.nif",lambda b:glb([("Sheet#1",{"at":[(x,y,z+1) for x,y,z in AT],"faces":FACES})],plain()));self.assertEqual(nif.shapes(nif.Nif(got["meshes/own/sheet.nif"]))[0][0].at[0],(0,0,1));self.assertEqual(got["textures/own/a.dds"],self.all[1][1])
    def test_an_agent_leads_a_movement_by_its_tools_alone(self):
        from reverseforge import hkx
        from tests import test_hkx as H
        name="meshes/actors/own/animations/walk.hkx";self.p.unlink();repack.make(self.p,{name:H.animation(H.ROWS,names=("","","")),"meshes/actors/own/character assets/skeleton.hkx":H.skeleton(),"docs/readme.txt":b"own"},"bsa-105")
        got=self.led("mudar a animação de andar",name,lambda b:H.editor(b,lambda n,who,path,t,v:(8,8,8) if who.startswith("Hand") and path=="translation" else v));self.assertEqual(hkx.Animation(got[name]).rows[3][2]["at"],(8,8,8));self.assertEqual(got["docs/readme.txt"],b"own")
    def test_by_command(self):
        def run(*a):
            with contextlib.redirect_stdout(io.StringIO()) as o:self.assertEqual(cli.main([str(x) for x in a]),0)
            return json.loads(o.getvalue())
        self.assertEqual(run("specialist-start",self.game,"texturas 2x",self.case,"--authorized")["next"]["step"],"find");self.assertEqual(run("specialist-go",self.case,"--authorized")["next"]["step"],"install");self.assertEqual(run("specialist-show",self.case)["next"]["step"],"install")
        with self.assertRaises(SystemExit),contextlib.redirect_stderr(io.StringIO()):run("specialist-tell",self.case,"yes")
if __name__=="__main__":unittest.main()
