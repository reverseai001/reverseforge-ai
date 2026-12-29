"""5.1: one work from the request to the package. The compiler, the queue, the installation and the package are real; the game is a folder of the tests, and nobody opened it."""
import re
import shutil
import sys
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v400
from test_v370 import manifest
import test_v450
from reverseforge import artifacts,filecare,flow,modbuild,modlibrary,worker,workroad

def state(v):return {s["name"]:s["state"] for s in v["road"]["steps"]}
def step(v,name):return next(s for s in v["road"]["steps"] if s["name"]==name)

@unittest.skipUnless(modbuild.compiler(),".NET SDK")
class RoadTests(test_v450.Build):
    test_a_mod_against_the_dlls_of_the_game=test_source_in_a_zip_with_its_project=test_a_wish_ends_in_a_compiled_starting_point=test_loaders_and_kinds_of_unity=None  # they run in test_v450
    def setUp(self):super().setUp();to=self.base/"Jogo solto";shutil.copytree(self.lab,to);self.lab=to  # the store of the tests is updating its game, and nothing is installed then
    def show(self):return self.call("workshop.show",project=self.p,work=self.w)
    def until(self,ok,most=60):
        end=time.monotonic()+most
        while not ok(v:=self.show()):self.assertLess(time.monotonic(),end,v);time.sleep(0.05)
        return v
    def begun(self):
        self.i=self.ready();self.w=self.call("workshop.create",project=self.p,kind="new",fields={"goal":"Quero corrigir a velocidade do jogador","way":"direct","link":self.i,"auto":True})["id"];self.assertEqual(self.show()["road"]["next"],"analysis")
        self.call("workshop.start",project=self.p,work=self.w,network=False);v=self.until(lambda v:not v["here"]);self.assertEqual((v["road"]["next"],step(v,"plan")["why"],state(v)["research"]),("plan","approve","skipped"))
        self.call("workshop.approve",project=self.p,work=self.w,plan=v["plan"]["plan_id"],steps=[s["id"] for s in v["plan"]["steps"] if s["on"]]);self.assertEqual(self.show()["road"]["next"],"make")
        self.call("workshop.carry",project=self.p,work=self.w);return self.until(lambda v:v["carry"]["state"]!="running")
    def build(self,name,word):
        job=self.call("mods.build",project=self.p,files=[self.source(name+".cs",self.PLUGIN%word)],game=self.i,title=name)["job_id"];r=self.call("workshop.built",project=self.p,work=self.w,job=job);self.assertEqual(r,{"status":"added"});return job
    def test_from_the_wish_to_the_package(self):
        before=self.tree(self.lab);v=self.begun()
        # The template compiles, but it does nothing yet. That is not called a mod.
        self.assertEqual((state(v)["make"],v["road"]["next"],step(v,"file")["why"],v["road"]["file"]),("done","file","template_built",None));self.assertEqual({k:x for k,x in state(v).items() if k in ("install","test","package")},{"install":"todo","test":"todo","package":"optional"})
        job=self.build("Meu","Speed");self.assertEqual(self.call("workshop.built",project=self.p,work=self.w,job=job),{"status":"unchanged"});self.run_jobs(self.root);v=self.show();f=v["road"]["file"]
        self.assertEqual((f["name"],f["by"],v["road"]["next"]),("Meu.dll","job","install"));self.assertNotIn("_sha",str(v));self.assertEqual(self.tree(self.lab),before)
        kept=next(r for r in self.call("files.list",project=self.p)["files"] if r["id"]==f["file"])
        p=self.call("installs.plan",project=self.p,game=self.i,file=kept["id"]);self.call("installs.apply",project=self.p,game=self.i,file=kept["id"],code=p["code"]);end=time.monotonic()+30
        while self.call("mods.download-state")["state"] in ("waiting","running","working","stopping"):self.assertLess(time.monotonic(),end);time.sleep(0.05)
        v=self.show();self.assertEqual((state(v)["install"],v["road"]["next"]),("done","test"));self.assertEqual((self.lab/p["rows"][0]["path"]).read_bytes(),(self.root/kept["path"]).read_bytes())
        self.call("compat.record",project=self.p,game=self.i,file=kept["id"],result="broken",note="Nada mudou");v=self.show();self.assertEqual((state(v)["test"],v["road"]["next"],step(v,"test")["note"]),("failed","test","Nada mudou"))
        self.call("compat.record",project=self.p,game=self.i,file=kept["id"],result="works");v=self.show();self.assertEqual((state(v)["test"],state(v)["speed"],v["road"]["next"]),("done","optional","package"))
        ids=[]
        for n in range(6):
            c=self.base/f"c{n}.csv";c.write_text("Application,ProcessID,SwapChainAddress,PresentMode,TimeInSeconds,MsBetweenPresents\n"+"".join(f"Lab.exe,1,0x1,Hardware: Independent Flip,{k*0.01},{(10 if n<3 else 20)+n%3*0.1}\n" for k in range(60)));ids.append(self.call("files.import",project=self.p,path=str(c))["id"])
        self.call("workshop.frames",project=self.p,work=self.w,before=ids[:3],after=ids[3:]);self.assertEqual(state(self.show())["speed"],"done")
        name=self.call("packages.make",project=self.p,manifest=manifest(),files=[{"file":kept["id"],"destination":"Meu.dll","rights":"original","provenance":"Meu"}])["name"];v=self.show();self.assertEqual((step(v,"package")["package"],step(v,"package")["status"],v["road"]["next"]),(name,"draft",None))
        # A newer file starts the way in the game again, and the old test does not count for it.
        self.build("Meu","Speed+1");self.run_jobs(self.root);v=self.show();self.assertEqual((v["road"]["next"],state(v)["test"],state(v)["package"]),("install","todo","todo"))
        self.call("workshop.close",project=self.p,work=self.w);self.assertIsNone(self.show()["road"]["next"])
        with self.assertRaisesRegex(ValueError,"closed"):self.call("workshop.frames",project=self.p,work=self.w,before=ids[:3],after=ids[3:])
    def test_a_job_is_done_before_its_files_are_recorded(self):
        self.begun();job=self.build("Meu","Speed");worker.work(self.root,location="local",authorized=True,keep_free=0,log=lambda m:None);v=self.show();run=next(r for r in v["runs"] if r.get("job")==job)
        self.assertEqual((run["state"],run.get("settling"),v["road"]["next"]),("done",True,"file"));flow.keep(self.root,authorized=True);v=self.show();self.assertNotIn("settling",str(v["runs"]));self.assertEqual(v["road"]["next"],"install")
        with patch("reverseforge.workshop.artifacts._load",return_value={"items":[]}),patch("reverseforge.workshop.SETTLES",-1):self.assertNotIn("settling",str(self.show()["runs"]))  # a result that stays unrecorded is not awaited forever
    def test_the_game_changed_after_the_test(self):
        self.begun();self.build("Meu","Speed");self.run_jobs(self.root);kept=self.show()["road"]["file"]["file"];self.call("compat.record",project=self.p,game=self.i,file=kept,result="works")
        with patch("reverseforge.compat._mark",return_value={"build":"9999","version":None,"exe":None}):self.assertEqual(state(self.show())["test"],"old")
    def test_what_does_not_count(self):
        self.begun();r=self.call("mods.build",project=self.p,files=[self.source("Mau.cs",self.PLUGIN%"Nada")],game=self.i,title="Mau");self.call("workshop.built",project=self.p,work=self.w,job=r["job_id"]);self.run_jobs(self.root);v=self.show();self.assertEqual((v["road"]["file"],v["road"]["next"]),(None,"file"))
        other=self.call("jobs.start",project=self.p,type="inspect",files=[self.source("x.cs","class X{}")])["job_id"]
        with self.assertRaisesRegex(ValueError,"Unknown job"):self.call("workshop.built",project=self.p,work=self.w,job=other)
        job=self.build("Meu","Speed");self.run_jobs(self.root);self.assertEqual(self.show()["road"]["next"],"install")
        for f in filecare.outputs(self.root,job):Path(f["place"]).unlink()
        v=self.show();self.assertEqual((v["road"]["file"],v["road"]["next"]),(None,"file"))  # the file is away, so there is nothing to install

class OtherWays(test_v400.Work):
    def test_a_mod_that_exists_is_used(self):
        w=self.new();v=self.look(w);self.assertEqual((v["road"]["next"],step(v,"plan")["why"]),("plan","decide"));f=next(f for f in v["research"]["found"]);self.w("plan",work=w,choice="use",uses=[f["id"]]);v=self.shown(w)
        if v["plan"]["steps"]:self.w("approve",work=w,plan=v["plan"]["plan_id"],steps=[s["id"] for s in v["plan"]["steps"]]);self.assertEqual(self.shown(w)["road"]["next"],"make")
        with patch.object(self.s.workshop,"_releases",return_value={"releases":[],"tests":[]}):
            for s in v["plan"]["steps"]:
                if s["kind"]=="releases":self.w("run",work=w,step=s["id"])
                else:self.skipTest("Another step came first")
        v=self.shown(w);self.assertEqual((v["road"]["next"],step(v,"file")["why"],state(v)["package"]),("file","download","optional"))
        p=self.base/"hud.zip"
        with zipfile.ZipFile(p,"w") as z:z.writestr("hud.txt","x")
        a=artifacts.bring(self.root,p,authorized=True);mod={"provider":f["provider"],"url":f["url"],"id":f["id"].split(":",1)[1],"game":None,"title":f["title"]};modlibrary._record(self.root,mod,modlibrary._file("own","hud.zip",None),a,"attached",None)
        v=self.shown(w);self.assertEqual((v["road"]["file"]["file"],v["road"]["file"]["by"],state(v)["install"],step(v,"install")["why"],v["road"]["next"]),(a["id"],"library","optional","no_game",None))
    def test_a_search_ends_with_the_advice(self):
        v=self.look(self.new("research"));self.assertEqual(([s["name"] for s in v["road"]["steps"]],v["road"]["next"]),(["analysis","research","advice"],None))
    def test_the_window_has_words_for_every_step(self):
        ui=(Path(__file__).resolve().parents[1]/"studio/ui/workshop.js").read_text(encoding="utf-8");code=Path(workroad.__file__).read_text(encoding="utf-8");keys=lambda n:set(re.findall(r"(?:[{,] )(\w+): ",re.search(r"const "+n+r" = (\{.*\});",ui)[1]))
        self.assertLessEqual(set(re.findall(r'add\("(\w+)"',code))|{"install","test"},keys("ROAD"));self.assertEqual(set(workroad.STATES),keys("ROAD_STATE"))
        self.assertLessEqual({"decide","approve","answer","carry","running","failed","compile","only_template","download","install","again","test","broken","old","package","over"},keys("ROAD_NEXT"));self.assertLessEqual({"no_game","no_file","nothing_to_install"},keys("ROAD_WHY"))

if __name__=="__main__":unittest.main()
