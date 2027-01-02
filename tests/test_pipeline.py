"""From the package of a game to checked packs with one recipe and no window. Package and textures are made here; queue, worker and job process are the real ones."""
import json,os,signal,subprocess,sys,time,unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge import jobs,modpacks,pipeline,texture_kinds as kinds,texture_runs as runs,texture_sets as sets
from tests.test_modpacks import ART,Base
from tests.test_packs import vbf
from tests.test_texture_kinds import np
ROOT=Path(__file__).resolve().parents[1]

@unittest.skipIf(np is None,"needs Pillow and numpy")
class Way(Base):
    def setUp(self):
        super().setUp();self.files={ART+f"map/sav01/sav0101/{n}.dds.phyre":self.phyre(i+1,**({"kind":"normal"} if n.endswith("_n") else {})) for i,n in enumerate(("wall_a","wall_a_n","wall_b"))};self.game=self.base/"game.vbf";self.movie=os.urandom(24*2**20)
        self.game.write_bytes(vbf([*self.files.items(),(ART+"map/sav02/other.dds.phyre",self.phyre(9)),("movie/opening.bin",self.movie)]));self.was=(self.game.stat().st_size,self.game.stat().st_mtime_ns)
        self.recipe={"schema_version":1,"kind":"texture-recipe","project":str(self.base/"novo"),"title":"Novo","source":{"package":str(self.game),"find":["**/map/sav01/**"],"folder":str(self.base/"fora/sav01")},"game":"ffxii","plan":{"method":"classic"},"scales":[2,4],"device":"cpu","corrections":[{"where":{"path":"**/wall_a.dds"},"to":{"object":"walls","stuff":"stone"}}],"packs":{"folder":str(self.base/"pacotes"),"by":"object","title":"Meu mapa"}}
    def go(self,**k):return pipeline.run(self.recipe,authorized=True,**k)
    def steps(self,d):return {x["step"]:x["state"] for x in d["steps"]}
    def facts(self,d,n):return next(x["facts"] for x in d["steps"] if x["step"]==n)
    def test_from_a_package_to_checked_packs_and_again(self):
        d=pipeline.run(self.recipe,dry=True);self.assertTrue(d["ok"],d);self.assertFalse(d["complete"]);self.assertEqual(3,self.facts(d,"take")["textures"]);self.assertFalse((self.base/"novo").exists() or (self.base/"fora").exists(),"a plan changes nothing")
        with self.assertRaisesRegex(ValueError,"authorization"):pipeline.run(self.recipe)
        d=self.go();self.assertTrue(d["ok"] and d["complete"],json.dumps(d,indent=1)[-3000:]);t=self.facts(d,"take");self.assertEqual(3,t["textures"]);self.assertLess(t["stored_bytes_taken"]*100,t["package_bytes"]);self.assertEqual({"2x","4x"},set(self.facts(d,"make")["sizes"]));self.assertEqual(6,self.facts(d,"make")["made"]);self.assertEqual([None,None],[x["model"] for x in self.facts(d,"make")["made_by"]])
        p=self.facts(d,"pack");z=Path(p["folder"]);self.assertEqual(2,len(p["packs"]),"walls at 2x and at 4x");m=modpacks.manifest(z/p["packs"][0]["file"]);self.assertTrue(all(f["path"].endswith(".dds.phyre") for f in m["files"]));self.assertNotIn(str(self.base),json.dumps(m))
        kept={f:(f.read_bytes(),f.stat().st_mtime_ns) for f in (self.base/"novo/runs").rglob("*") if f.is_file()};n=len(jobs.Queue(self.base/"novo").list())
        d=self.go();self.assertTrue(d["complete"]);self.assertEqual({"project":"already","take":"already","make":"already","pack":"already"},{k:v for k,v in self.steps(d).items() if v=="already" and k!="plan"});self.assertEqual(kept,{f:(f.read_bytes(),f.stat().st_mtime_ns) for f in (self.base/"novo/runs").rglob("*") if f.is_file()});self.assertEqual(n,len(jobs.Queue(self.base/"novo").list()));self.assertEqual(0,self.facts(d,"sort")["corrected"],"what was said is not said twice")
        self.assertEqual([True,True],[x["complete"] for x in pipeline.reports(self.base/"novo")]);self.assertEqual(self.was,(self.game.stat().st_size,self.game.stat().st_mtime_ns))
    @unittest.skipUnless(Path("/proc/self/io").is_file(),"the system does not count what is read")
    def test_only_what_is_asked_for_is_read(self):
        read=lambda:int(next(l.split()[1] for l in Path("/proc/self/io").read_text().splitlines() if l.startswith("rchar")));a=read();r=modpacks.take(self.game,self.base/"eins",find=["**/map/sav01/**"],authorized=True);b=read()-a;self.assertEqual(3,r["textures"]);self.assertLess(b,3*2**20,"the movie of 24 MiB is not read")
    def test_steps_one_by_one_and_what_stands_in_the_way(self):
        d=self.go(only=["make"]);self.assertEqual({"make":"failed"},self.steps(d));self.assertFalse(d["complete"])
        d=self.go(until="sort");self.assertEqual(["computer","project","take","read","sort"],[x["step"] for x in d["steps"]]);self.assertTrue(d["ok"]);self.assertFalse(d["complete"],"not the whole way")
        self.recipe["source"]["find"]=["**/map/**"];d=self.go(only=["take"]);self.assertIn("Name a new folder",self.facts(d,"take")["why"]);self.assertEqual(3,len(list((self.base/"fora/sav01").rglob("*.dds"))))
        self.recipe["device"]="gpu"
        with patch("reverseforge.capabilities.probe_gpu",return_value={"usable":False,"status":"no_device","reason":"no card","probe":{}}):d=self.go()
        self.assertEqual({"computer":"failed"},self.steps(d));self.assertIn("Nothing is made on the processor instead",self.facts(d,"computer")["why"]);self.assertEqual(list(pipeline.STEPS[1:]),d["not_begun"])
    def test_nothing_to_make_is_said_and_is_no_success(self):
        from tests.test_texture_kinds import photo
        photo(self.base/"solta/a1.png",1);self.recipe.update(source={"folder":str(self.base/"solta")},corrections=[],plan={"profile":"remaster"});d=self.go();self.assertEqual("failed",self.steps(d)["make"]);self.assertIn("no_ai: 1",self.facts(d,"make")["why"]);self.assertFalse(d["ok"])
    def test_a_recipe_says_only_what_is_known(self):
        ok=pipeline.check(self.recipe);self.assertEqual(pipeline.check(ok),ok)
        self.assertEqual(str((self.base/"x/t").resolve()),pipeline.check({**self.recipe,"source":{"folder":"x/t"}},self.base)["source"]["folder"])
        for bad in ({"command":"rm"},{"scales":[3]},{"device":"auto"},{"plan":{"colour":1}},{"source":{}},{"source":{"folder":"a","find":["x"]}},{"packs":{"by":"object"}},{"corrections":[{"where":{"path":"a"},"to":{"object":"nothing"}}]},{"suggestions":[{"where":{"object":"sky"},"to":{"object":"sky"}}]},{"memory_percent":99}):
            with self.subTest(bad),self.assertRaises(ValueError):pipeline.check({**self.recipe,**bad})
        pipeline.check({**pipeline.EXAMPLE})
    def test_killed_in_the_middle_it_goes_on_and_makes_nothing_twice(self):
        """The whole group of processes is ended without a word, as when the computer goes off."""
        folder=self.base/"muitas";folder.mkdir()
        from tests.test_v510 import noise
        for i in range(40):noise(folder/f"stone{i:02}_albedo.png",i,(128,128))
        r=self.base/"r.json";self.recipe.update(source={"folder":str(folder)},scales=[4],corrections=[],game=None,packs={"folder":str(self.base/"pacotes"),"by":"all"});self.recipe.pop("game");r.write_text(json.dumps(self.recipe),encoding="utf-8");root=self.base/"novo"
        env={**os.environ,"PYTHONPATH":str(ROOT),"REVERSEFORGE_PIPELINE":"1","PYTHONUTF8":"1"};args=[sys.executable,"-m","reverseforge.cli","texture-pipeline","run",str(r),"--authorized"];extra={"start_new_session":True} if os.name!="nt" else {"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP}
        err=(self.base/"err").open("w");self.addCleanup(err.close);p=subprocess.Popen(args,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=err,**extra);end=time.monotonic()+60;part=[]
        while time.monotonic()<end and p.poll() is None and len(part)<3:part=[x for f in root.glob("private/jobs/*/work/out/results.jsonl") for x in runs._lines(f)];time.sleep(.02)
        self.assertIsNone(p.poll(),(self.base/"err").read_text());p.kill();p.wait()
        # The job process ends with its worker, on a slow Windows some seconds later. In use the lease of minutes waits for it, and below it is taken away.
        size=lambda:sum(f.stat().st_size for f in root.glob("private/jobs/*/work/out/**/*") if f.is_file());was=-1
        while was!=(now:=size()):was=now;time.sleep(3)
        ready={f:(f.read_bytes(),f.stat().st_mtime_ns) for x in runs._lines(next(root.glob("private/jobs/*/work/out/results.jsonl"))) for f in [next(root.glob("private/jobs/*/work/out/files"))/x["to"][0]]};self.assertTrue(3<=len(ready)<40,len(ready))
        q=jobs.Queue(root);j=q.list()[0]["job_id"]
        with q._tx() as c:c.execute("UPDATE jobs SET expires=0 WHERE state='running'")  # the minutes that a lost worker keeps its work
        x=subprocess.run(args,env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=110);d=json.loads(x.stdout);self.assertEqual((0,True),(x.returncode,d["complete"]),d["steps"][-1]);self.assertEqual([j],self.facts(d,"make")["jobs"],"the same job goes on")
        done=root/"runs/jobs"/j/"out/files";now={f.name:(f.read_bytes(),f.stat().st_mtime_ns) for f in done.rglob("*.png")};self.assertEqual(40,len(now));self.assertEqual({f.name:v for f,v in ready.items()},{f.name:now[f.name] for f in ready},"what was ready was neither made nor written again");self.assertEqual(0,self.facts(d,"check")["made_twice"])
    def test_fast_numbers_are_asked_for_and_never_taken_by_themselves(self):
        from reverseforge import worker
        good=json.loads(json.dumps(pipeline.EXAMPLE));good.update(project=str(self.base/"p"),source={"folder":str(self.base/"t")},packs={"folder":str(self.base/"z")});self.assertEqual("fast",pipeline.check({**good,"precision":"fast"})["precision"])
        for bad in ({"precision":"fast","device":"cpu"},{"precision":"bf16","device":"cpu"},{"precision":"half"}):
            with self.assertRaisesRegex(ValueError,"precision"):pipeline.check({**good,**bad})
        for p in ("fp16","bf16"):self.assertEqual(p,pipeline.check({**good,"precision":p})["precision"])
        d=self.go(until="plan");self.assertRaisesRegex(ValueError,"precision",runs.begin,self.base/"novo",d["set"],authorized=True,device="cpu",ai=False,precision="fast")
        said=lambda **k:worker.TextureSet.check({"backend":"model","models":["pbrify-v4"],"device":"gpu",**k},[{"path":"inputs/texture-plans/a.json"}])
        self.assertEqual("fast",said(precision="fast")["precision"]);self.assertNotIn("precision",said(precision="fp32"),"the same job as before this choice")
        with self.assertRaisesRegex(ValueError,"graphics card"):said(precision="fast",device="cpu")
        self.assertEqual("bf16",said(precision="bf16")["precision"]);self.assertEqual("fp16",said(precision="fp16",models=["pbrify-span-v4","realistic-rescaler"])["precision"])
        with self.assertRaisesRegex(ValueError,"fp16 is not for pbrify-v4"):said(precision="fp16",models=["pbrify-v4","pbrify-span-v4"])
    def test_numbers_that_run_over_end_the_texture_and_nothing_takes_their_place(self):
        """No silent way back to fp32."""
        try:import torch
        except ImportError:self.skipTest("needs PyTorch")
        from reverseforge import upscale
        m=object.__new__(upscale.Model);m.torch=torch;m.device="cpu";m.type=torch.float32;m.mixed=False;m.shrink=1;m.about={"precision":"bf16"};n=[];m.net=lambda x:n.append(1) or x/0
        with self.assertRaisesRegex(ValueError,"invalid numbers .* with bf16"):m.infer(np.ones((1,8,8,3),np.uint8))
        self.assertEqual(([1],{"precision":"bf16"}),(n,m.about))
    def test_every_pass_keeps_its_report_and_other_commands_do_not_load_this(self):
        self.go(until="sort");had=len(pipeline.reports(self.base/"novo",limit=99))
        for _ in range(4):self.go(only=["project"])
        self.assertEqual(had+4,len(pipeline.reports(self.base/"novo",limit=99)),"several passes within one second")
        code="import sys,argparse;from reverseforge import cli_textures as c,cli;s=argparse.ArgumentParser().add_subparsers();c.register(s);print(','.join(s.choices['texture-pipeline']._option_string_actions['--until'].choices),'reverseforge.pipeline' in sys.modules)"
        x=subprocess.run([sys.executable,"-c",code],cwd=Path(pipeline.__file__).parents[1],capture_output=True,text=True,timeout=60);self.assertEqual(",".join(pipeline.STEPS)+" False",x.stdout.strip(),x.stderr[-500:])
@unittest.skipIf(np is None,"needs Pillow and numpy")
class Agent(Base):
    """An agent leads the whole way over MCP, with a real server process."""
    def setUp(self):
        super().setUp();from tests.test_v510 import noise
        f=self.base/"jogo"
        for i in range(3):noise(f/f"stone_wall{i}_albedo.png",i,(32,32))
        self.ident=sets.add(self.root,f,authorized=True)["id"];sets.scan(self.root,self.ident,authorized=True);kinds.sort(self.root,self.ident);self.env={**os.environ,"PYTHONPATH":str(ROOT),"PYTHONUTF8":"1"}
    def allow(self,**k):
        from reverseforge import mcp_server
        g=mcp_server.Grants();g.allow(self.root,data=True,authorized=True,**k);return g
    def ask(self,*calls):
        rows=[{"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-11-25"}},{"jsonrpc":"2.0","id":1,"method":"tools/list"},*({"jsonrpc":"2.0","id":i+2,"method":"tools/call","params":{"name":"texture_work","arguments":{"project":"alvo",**c}}} for i,c in enumerate(calls))]
        p=subprocess.run([sys.executable,"-m","reverseforge.cli","mcp-serve"],env=self.env,input="".join(json.dumps(r)+"\n" for r in rows),capture_output=True,text=True,timeout=60);v=[json.loads(l)["result"] for l in p.stdout.splitlines()];return {t["name"] for t in v[1]["tools"]},[(r["isError"],r["content"][0]["text"] if r["isError"] else json.loads(r["content"][0]["text"])) for r in v[2:]]
    def test_it_is_not_there_until_the_owner_allows_it(self):
        self.allow();names,(r,)=self.ask({});self.assertNotIn("texture_work",names);self.assertTrue(r[0]);self.assertIn("not allowed",r[1])
        from reverseforge import mcp_server
        with self.assertRaisesRegex(ValueError,"data of the project too"):mcp_server.Grants().allow(self.root,work=True,authorized=True)
    def test_plan_start_wait_check_and_pack(self):
        self.allow(work=True);names,v=self.ask({},{"action":"plan","plan":{"maps":"keep","folder":"/etc"}},{"action":"start","make":{"packs":{"folder":"/tmp/x"}}},{"action":"start","make":{"device":"auto"}},{"action":"pause","make":{}});self.assertIn("texture_work",names);self.assertEqual([False,True,True,True,True],[x[0] for x in v]);self.assertEqual(0,v[0][1]["sizes"]["2x"]["wanted"],"no model is here, so nothing is promised")
        sets.settle(self.root,self.ident,method="classic");_,v=self.ask({"action":"plan","plan":{"scale":4}},{"action":"start","make":{"scales":[2,4],"packs":{"by":"all","title":"Pedra"}}});self.assertEqual([False,False],[x[0] for x in v],v);self.assertEqual("started",v[1][1]["status"])
        end=time.monotonic()+50
        while pipeline.running(self.root) and time.monotonic()<end:time.sleep(.2)
        _,v=self.ask({},{"action":"check"});d=v[0][1];self.assertTrue(d["last_pass"] and d["last_pass"]["complete"],d);self.assertEqual({"wanted":3,"ready":3,"missing":0},{k:d["sizes"]["4x"][k] for k in ("wanted","ready","missing")});self.assertEqual(2,len(d["packs"]));self.assertNotIn(str(self.base),json.dumps(d["packs"]));self.assertTrue(v[1][1]["ok"]);self.assertEqual(2,len(list((self.base/"home/packs/alvo").rglob("*.zip"))))
    def test_one_pass_at_a_time(self):
        fd=pipeline._hold(self.root);self.addCleanup(os.close,fd);self.assertTrue(pipeline.running(self.root))
        with self.assertRaisesRegex(ValueError,"at work already"):pipeline.start(self.root,self.ident,authorized=True)
        with self.assertRaisesRegex(ValueError,"Another pass"):pipeline.run({"schema_version":1,"kind":"texture-recipe","project":str(self.root),"source":{"folder":str(self.base/"jogo")}},authorized=True)
if __name__=="__main__":unittest.main()
