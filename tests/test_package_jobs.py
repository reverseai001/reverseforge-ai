"""Packages of games in the queue: studied and changed by the real worker and its job process. Every package here is written by the tests."""
import hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest import mock
from reverseforge import artifacts,explore,filecare,inside,jobs,mcp_server,projects,repack,rework,worker
from tests.test_creation import seen
from tests.test_repack import texture

class Packages(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);base=Path(t.name).resolve();p=mock.patch.dict(os.environ,{"REVERSEFORGE_HOME":str(base/"home")});p.start();self.addCleanup(p.stop);(base/"home").mkdir();self.root=base/"p";projects.init(self.root,"alvo","Alvo",authorized=True)
        self.files={"textures/a.dds":texture(8,8,4),"textures/b.dds":texture(8,8,4,b"\x22"),"scripts/one.txt":b"first"};self.pack=self.made("Own.bsa","bsa-105")
    def add(self,name):return artifacts.add(self.root,f"inputs/{name}",authorized=True,origin="own test file")["id"]
    def put(self,name,b):(self.root/"inputs"/name).write_bytes(b);return self.add(name)
    def made(self,name,form):repack.make(self.root/"inputs"/name,self.files,form);return self.add(name)
    def run_(self,kind,files,**params):
        """(state, folder of the result, spec) after the real worker ran it."""
        spec=jobs.describe(self.root,kind,files,params=params,mode="local");jobs.Queue(self.root).submit(spec);worker.work(self.root,location="local",authorized=True,max_jobs=1,keep_free=1);row=next(x for x in jobs.Queue(self.root).list() if x["job_id"]==spec["job_id"])
        return row,self.root/"runs/jobs"/spec["job_id"]/"out",spec
    def test_a_study_with_a_copy(self):
        row,out,_=self.run_("package-study",[self.pack],find="textures",take=["scripts/one.txt"]);self.assertEqual(row["state"],"done",row);d=json.loads((out/"study.json").read_text(encoding="utf-8"))
        self.assertEqual((d["files"],d["counts"]["texture"],{x["path"] for x in d["rows"]}),(3,2,{"textures/a.dds","textures/b.dds"}));self.assertEqual((out/d["taken"][0]["file"]).read_bytes(),b"first")
        self.assertEqual([filecare.what("package-study",x) for x in ("study.json",d["taken"][0]["file"])],[("report","study"),("ready",None)])
        row,_,_=self.run_("package-study",[self.pack],take=["scripts/none.txt"]);self.assertEqual(row["state"],"failed");self.assertIn("no file with this path",json.dumps(row))
    def test_a_change_and_its_receipt(self):
        i=self.put("new.txt",b"second");before=hashlib.sha256((self.root/"inputs/Own.bsa").read_bytes()).hexdigest();row,out,spec=self.run_("package-change",[self.pack,i],put={"scripts/one.txt":i});self.assertEqual(row["state"],"done",row);self.assertEqual(spec["params"]["name"],"Own.bsa")
        want={**self.files,"scripts/one.txt":b"second"};self.assertEqual(seen(inside.look(out/"Own.bsa")),{n:hashlib.sha256(b).hexdigest() for n,b in want.items()});self.assertEqual(rework.again(out/"Own.bsa.receipt.json")["files"],{"scripts/one.txt":True})
        self.assertEqual(hashlib.sha256((self.root/"inputs/Own.bsa").read_bytes()).hexdigest(),before);self.assertEqual((filecare.what("package-change","Own.bsa"),filecare.what("package-change","Own.bsa.receipt.json")),(("ready",None),("record","receipt")))
    def test_a_bundle_of_unity_names_the_program_that_opens_it(self):
        i=self.put("own.bundle",b"UnityFS\0");p=self.put("a.png",b"x");say=lambda kind,files,**k:set(jobs.describe(self.root,kind,files,params=k,mode="local")["needs"]["packages"])
        self.assertEqual([say("package-study",[i]),say("package-change",[i,p],put={"Texture2D/a.dds":p}),say("package-graphics",[i],wish="2x"),say("package-graphics",[self.pack],wish="2x")],[{"unitypy"},{"unitypy","pillow","numpy"},{"unitypy","pillow","numpy"},{"pillow","numpy"}])
        spec=jobs.describe(self.root,"package-graphics",[i],params={"wish":"2x"},mode="local");caps={"engine":spec["engine"],"packages":["pillow","numpy"],"tools":[],"gpus":[],"gpu_check":None,"ram_bytes":1<<40,"disk_free_bytes":1<<50};self.assertIn("unitypy"," ".join(jobs.why_not(spec,caps,"local")))
    def test_a_small_pak(self):
        pak,i=self.made("Game.pak","pak-11"),self.put("new.txt",b"second");row,out,_=self.run_("package-change",[pak,i],put={"scripts/one.txt":i},only_changed=True);self.assertEqual(row["state"],"done",row);self.assertEqual(seen(inside.look(out/"Game_mod_P.pak")),{"scripts/one.txt":hashlib.sha256(b"second").hexdigest()})
    def test_larger_textures_of_unreal_4_in_a_small_pak(self):
        from tests.test_uetex import game
        game(self.root/"inputs/Game.pak");i=self.add("Game.pak");row,out,_=self.run_("package-graphics",[i],wish="textures of the wall 2x",change=True);self.assertEqual(row["state"],"done",row);self.assertEqual({p.name for p in out.iterdir()},{"graphics.json","ReverseForge_P.pak","ReverseForge_P.pak.receipt.json"})
        self.assertEqual(set(seen(inside.look(out/"ReverseForge_P.pak"))),{"Own/Content/Wall/T_Wall"+e for e in (".uasset",".uexp",".ubulk")});d=json.loads((out/"graphics.json").read_text(encoding="utf-8"));self.assertEqual((d["result"]["beside"],d["result"]["package"]),("Game.pak","ReverseForge_P.pak"))
    def test_an_agent_reads_what_came_out(self):
        from reverseforge import projectview
        told=lambda row:projectview.job_list(self.root,job=row["job_id"])["outcome"];i=self.put("new.txt",b"second");o=told(self.run_("package-study",[self.pack],find="textures",take=["scripts/one.txt"])[0]);self.assertEqual((o["files"],o["counts"]["texture"],o["first"],o["taken"]),(3,2,["textures/a.dds","textures/b.dds"],["scripts/one.txt"]))
        o=told(self.run_("package-change",[self.pack,i],put={"scripts/one.txt":i})[0]);self.assertEqual((o["changed"],o["first"],o["checks"]["original_unchanged"]),(1,["scripts/one.txt"],True));self.assertIn("only known from the running game",o["scope"])
        o=told(self.run_("package-graphics",[self.pack],wish="texturas 2x e ray tracing",change=True)[0]);self.assertEqual((o["feasible"],o["ready"],o["not_possible"][0]["what"]),("part",2,"light"))
        row,out,_=self.run_("package-graphics",[self.pack],wish="ray tracing");o=told(row);self.assertNotIn("package",o);self.assertIn("Nothing in this wish",o["why"]);(out/"graphics.json").write_text('{"kind":"other"}',encoding="utf-8");self.assertNotIn("outcome",projectview.job_list(self.root,job=row["job_id"]))
    def test_a_refused_change_leaves_no_result(self):
        i=self.put("new.txt",b"no picture");row,out,_=self.run_("package-change",[self.pack,i],put={"textures/a.dds":i});self.assertEqual(row["state"],"failed");self.assertIn("Nothing was written",json.dumps(row));self.assertFalse(out.exists())
    def test_a_model_goes_to_the_editor_and_back(self):
        """An agent takes a model out as .glb with one job, the editor moves it, and another job puts it back."""
        from reverseforge import nif
        from tests.test_nif import AT,FACES,glb,plain
        self.files["meshes/own/sheet.nif"]=plain();pack=self.made("Models.bsa","bsa-105");row,out,_=self.run_("package-study",[pack],find="meshes",take=["meshes/own/sheet.nif"],**{"as":"glb"});self.assertEqual(row["state"],"done",row);d=json.loads((out/"study.json").read_text(encoding="utf-8"));f=out/d["taken"][0]["file"];self.assertEqual(f.suffix,".glb");self.assertEqual(nif.from_glb(plain(),f.read_bytes())[0],plain())
        i=self.put("moved.glb",glb([("Sheet#1",{"at":[(x,y,z+1) for x,y,z in AT],"faces":FACES})],plain()));row,out,_=self.run_("package-change",[pack,i],put={"meshes/own/sheet.nif":i});self.assertEqual(row["state"],"done",row)
        p=inside.PACKS["BSA"](out/"Models.bsa");b=b"".join(p.pieces(next(x for x in p.rows if x["path"].endswith(".nif"))));self.assertEqual(nif.shapes(nif.Nif(b))[0][0].at[0],(0,0,1))
    def test_a_wish_is_planned_and_then_carried_out(self):
        i=[self.pack];row,out,_=self.run_("package-graphics",i,wish="texturas 2x");self.assertEqual(row["state"],"done",row);self.assertEqual([p.name for p in out.iterdir()],["graphics.json"]);d=json.loads((out/"graphics.json").read_text(encoding="utf-8"));self.assertEqual((d["textures"],d["ready"],len(d["steps"])),(2,0,13));self.assertNotIn(str(self.root),json.dumps(d))
        before=hashlib.sha256((self.root/"inputs/Own.bsa").read_bytes()).hexdigest();row,out,_=self.run_("package-graphics",i,wish="texturas 2x",change=True);self.assertEqual(row["state"],"done",row);d=json.loads((out/"graphics.json").read_text(encoding="utf-8"));self.assertEqual((d["ready"],d["result"]["package"],d["result"]["done_in_the_game"]),(2,"Own.bsa",False));self.assertNotIn(str(self.root),json.dumps(d))
        self.assertEqual(rework.again(out/"Own.bsa.receipt.json")["files"],{"textures/a.dds":True,"textures/b.dds":True});self.assertEqual(hashlib.sha256((self.root/"inputs/Own.bsa").read_bytes()).hexdigest(),before);self.assertEqual([filecare.what("package-graphics",x)[0] for x in ("Own.bsa","graphics.json","Own.bsa.receipt.json")],["ready","report","record"])
        row,out,_=self.run_("package-graphics",i,wish="ray tracing",change=True);self.assertEqual(row["state"],"done",row);d=json.loads((out/"graphics.json").read_text(encoding="utf-8"));self.assertEqual((d["feasible"],d["not_possible"][0]["what"]),("no","light"))
        shown=explore.result(self.root,row["job_id"],filecare.outputs(self.root,row["job_id"]));self.assertEqual([(x["about"],x["graphics"]) for x in shown],[("graphics",d)]);(out/"graphics.json").write_text('{"kind":"other"}',encoding="utf-8")
        self.assertEqual([x.get("problem") for x in explore.result(self.root,row["job_id"],filecare.outputs(self.root,row["job_id"]))],["unreadable"])
    def test_files_of_the_person_go_with_a_wish(self):
        """A model that was changed in an editor and larger textures end in one package, by one job."""
        from reverseforge import nif
        from tests.test_nif import AT,FACES,glb,plain
        self.files["meshes/own/sheet.nif"]=plain();pack=self.made("Models.bsa","bsa-105");i=self.put("moved.glb",glb([("Sheet#1",{"at":[(x,y,z+1) for x,y,z in AT],"faces":FACES})],plain()))
        with self.assertRaisesRegex(ValueError,"say in put"):self.run_("package-graphics",[pack,i],wish="texturas 2x")
        row,out,_=self.run_("package-graphics",[pack,i],wish="texturas 2x",put={"meshes/own/sheet.nif":i},change=True);self.assertEqual(row["state"],"done",row);t=(out/"graphics.json").read_text(encoding="utf-8");d=json.loads(t);self.assertEqual((d["ready"],[x["path"] for x in d["given"]]),(2,["meshes/own/sheet.nif"]));self.assertNotIn(str(self.root),t)
        p=inside.PACKS["BSA"](out/"Models.bsa");self.assertEqual(nif.shapes(nif.Nif(b"".join(p.pieces(next(x for x in p.rows if x["path"].endswith(".nif"))))))[0][0].at[0],(0,0,1))
    def test_what_is_not_a_job(self):
        i=self.put("new.txt",b"second");say=lambda kind,files,**p:jobs.describe(self.root,kind,files,params=p,mode="local")
        for kind,files,p in (("package-graphics",[self.pack],{}),("package-graphics",[self.pack,i],{"wish":"2x"}),("package-graphics",[self.pack],{"wish":"2x","package":i}),("package-graphics",[self.pack],{"wish":"2x\n"}),("package-study",[i],{}),("package-study",[self.pack,i],{}),("package-study",[self.pack],{"take":["a"]*21}),("package-study",[self.pack],{"command":"x"}),("package-change",[self.pack],{"put":{}}),("package-change",[self.pack,i],{}),("package-change",[self.pack,i],{"put":{"scripts/one.txt":"A-"+"0"*16}}),*(("package-change",[self.pack,i],{"put":{"scripts/one.txt":i},"name":n}) for n in ("../x.bsa","x.exe",".bsa"))):
            with self.subTest(kind,**p),self.assertRaises(ValueError):say(kind,files,**p)
        self.assertEqual(say("package-change",[self.pack,i],put={"scripts/one.txt":i})["needs"]["packages"],[]);j=self.put("a.png",b"x");self.assertEqual(say("package-change",[self.pack,j],put={"textures/a.dds":j})["needs"]["packages"],["pillow","numpy"])
    def test_an_agent_only_with_the_word_of_the_owner(self):
        i=self.put("new.txt",b"second")
        with self.assertRaisesRegex(ValueError,"allows here only"):mcp_server._submit(self.root,["package-study"],"package-change",[self.pack,i],{"put":{"scripts/one.txt":i}})
        r=mcp_server._submit(self.root,["package-change"],"package-change",[self.pack,i],{"put":{"scripts/one.txt":i}});self.assertEqual(jobs.Queue(self.root).show(r["job_id"])["state"],"queued")
if __name__=="__main__":unittest.main()
