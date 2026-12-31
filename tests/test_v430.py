"""v4.3.0: the one log, what it hides, unexpected ends, packages. Processes, locks and files are real; a crash is a process that really dies."""
import json
import os
import subprocess
import sys
import threading
import time
import unittest
import zipfile
import tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
from reverseforge import diagnostics as d
REPO=Path(__file__).resolve().parents[1]

class Base(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.base=Path(t.name).resolve();p=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"home")});p.start();self.addCleanup(p.stop);hooks=(sys.excepthook,threading.excepthook)
        def back():d.end();sys.excepthook,threading.excepthook=hooks
        self.addCleanup(back);d._cache["at"]=-9.0
    def rows(self,**kw):return d.search(**{"level":"TRACE",**kw})["rows"]
    def run_(self,code,wait=True,**env):
        p=subprocess.Popen([sys.executable,"-c","import os,sys,time,threading\nfrom reverseforge import diagnostics as d\n"+code],cwd=REPO,env={**os.environ,**env},stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        if wait:out,err=p.communicate(timeout=30);return p.returncode,out,err
        return p

class HideTests(unittest.TestCase):
    def test_secrets_go_and_facts_stay(self):
        t=json.loads((REPO/"tests/data/redaction.json").read_text(encoding="utf-8"))
        for text,gone in t["hide"]:
            with self.subTest(text):
                v=d.clean(text)
                for x in gone:self.assertNotIn(x,v)
                self.assertEqual(d.clean(v),v)  # again changes nothing
        for text in t["keep"]:
            with self.subTest(text):self.assertEqual(d.clean(text),text)
    def test_the_own_home_folder(self):
        with patch.object(Path,"home",lambda:Path("/srv/people/ana")):self.assertEqual(d.clean("at /srv/people/ana/x and /srv/people/anabel"),"at ~/x and /srv/people/anabel")
        with patch.object(Path,"home",lambda:Path("/")):self.assertEqual(d.clean("a/b"),"a/b")
    def test_it_stays_fast(self):
        t=time.monotonic();d.clean(("a"*200+" b=c; "+"x@"*50+"eyJ"*30+"\n")*3000);self.assertLess(time.monotonic()-t,5)

class LogTests(Base):
    def test_rows_levels_and_correlation(self):
        d.log("ERROR","nobody");self.assertFalse((self.base/"home").exists())  # as a library, nothing is written
        d.begin("engine")
        with d.operation("jobs.submit",part="worker",project="P-1",task="J-1") as more:more["files"]=3;d.log("INFO","inside",data={"token":"abc","n":2});d.log("DEBUG","quiet")
        with self.assertRaises(ValueError),d.operation("files.import"):raise ValueError("password=hunter2 in /home/ana/x")
        with self.assertRaises(ZeroDivisionError),d.operation("broken"):1/0
        r={x["e"]:x for x in self.rows()};self.assertEqual(set(r),{"start","jobs.submit","inside","files.import","broken"});self.assertEqual((r["jobs.submit"]["p"],r["jobs.submit"]["project"],r["jobs.submit"]["task"],r["jobs.submit"]["data"]),("worker","P-1","J-1",{"files":3}));self.assertEqual(r["inside"]["op"],r["jobs.submit"]["op"]);self.assertNotEqual(r["broken"]["op"],r["jobs.submit"]["op"]);self.assertIn("ms",r["broken"])
        self.assertEqual((r["files.import"]["l"],r["files.import"]["error"]),("WARNING",{"type":"ValueError","text":"password=<oculto> in /home/<usuário>/x"}));self.assertEqual(r["broken"]["l"],"ERROR");self.assertIn("ZeroDivisionError",r["broken"]["error"]["stack"])
        self.assertEqual([x["e"] for x in self.rows(level="ERROR")],["broken"]);self.assertEqual([x["e"] for x in self.rows(part="worker")],["jobs.submit"]);self.assertEqual({x["e"] for x in self.rows(op=r["inside"]["op"])},{"inside","jobs.submit"});self.assertEqual([x["e"] for x in self.rows(text="usuário files")],["files.import"]);self.assertEqual(self.rows(until=1),[]);self.assertEqual([x["e"] for x in self.rows(level="WARNING",exactly=True)],["files.import"])
        a=d.search(level="TRACE",limit=2);b=d.search(level="TRACE",limit=9,before=a["next"]);self.assertEqual([x["ref"] for x in a["rows"]+b["rows"]],[x["ref"] for x in self.rows()]);self.assertNotIn("next",b)
        c=d.around(r["broken"]["ref"]);self.assertEqual([x["e"] for x in c["before"]],["start","inside","jobs.submit","files.import"])
        for bad in ("x","../a:1","S-20260101-000000-engine-1-abcd:7"):
            with self.subTest(bad),self.assertRaises(ValueError):d.around(bad)
    def test_detail_for_a_while(self):
        d.begin("engine");d.log("DEBUG","a");v=d.change(level="TRACE",minutes=1);self.assertEqual(v["level"],"TRACE");d.log("TRACE","b");self.assertEqual([x["e"] for x in self.rows(level="TRACE",exactly=True)],["b"]);self.assertEqual(d.change(level="INFO")["level"],None);d.log("DEBUG","c");self.assertNotIn("c",[x["e"] for x in self.rows()])
        d.change(level="DEBUG",minutes=1);later=time.time()+90;d._cache["at"]=-9.0
        with patch.object(d.time,"time",lambda:later):self.assertIsNone(d.settings()["level"])
        for bad in (5,2000,"50"):
            with self.subTest(bad),self.assertRaises(ValueError):d.change(limit_mb=bad)
        (self.base/"home/diagnostics.json").write_text("{broken");d._cache["at"]=-9.0;self.assertEqual(d.settings(),d.STANDARD)
    def test_rotation_and_the_limit(self):
        with patch.object(d,"PIECE",20000):
            d.begin("engine")
            for i in range(300):d.log("INFO","row",f"{i} "+"y"*200)
            pieces=d._files()[d.session()];self.assertGreater(len(pieces),3);self.assertEqual(len([x for x in self.rows(limit=1000) if x["e"]=="row"]),300);self.assertTrue(all(p.stat().st_size<=20000 for _,p in pieces))
        with patch.object(d,"MIB",3000):d.prune()  # 50 MB of a small size
        self.assertLess(d.usage()["bytes"],175_000)
        with patch.object(d,"MIB",1):d.prune()
        left=d._files()[d.session()];self.assertEqual(left,[pieces[-1]]);d.log("INFO","after");self.assertEqual(self.rows()[0]["e"],"after")  # the piece in use stays
    def test_a_full_disk_does_not_disturb(self):
        d.begin("engine");real=d._s.f
        class Full:
            def write(self,b):real.write(b[:9]);raise OSError(28,"No space left on device")
            def truncate(self,n):raise OSError(28,"x")
            def tell(self):return 0
            def close(self):real.close()
        d._s.f=Full()
        with d.operation("work"):pass
        d.log("INFO","also lost");d._s.f=real;d._s.retry=0;real.write(b"\n");d.log("INFO","again");r=self.rows();self.assertEqual([x["e"] for x in r],["again","start"]);self.assertEqual(r[0]["lost"],2)
    def test_many_threads(self):
        d.begin("engine")
        def work(k):
            for i in range(100):d.log("INFO","t",str(k))
        v=[threading.Thread(target=work,args=(k,)) for k in range(8)];[t.start() for t in v];[t.join() for t in v];r=[x for x in self.rows(limit=2000) if x["e"]=="t"];self.assertEqual(len(r),800);self.assertEqual(len({x["n"] for x in r}),800)

class CrashTests(Base):
    def test_a_process_that_dies_is_reported_once(self):
        self.assertEqual(self.run_("d.begin('worker');d.log('INFO','job.start','J-1');os._exit(7)")[0],7);self.assertEqual(self.run_("d.begin('worker');d.end()")[0],0);self.assertEqual(self.run_("d.begin('mcp');os._exit(1)")[0],1)
        d.begin("engine");new=d.notice();self.assertEqual([(r["part"],r["why"],r["rows"][-1]["e"]) for r in new],[("worker","unknown","job.start")]);self.assertEqual(d.notice(),[]);c=d.crashes();self.assertEqual((len(c),c[0]["seen"],c[0]["step"]),(1,False,"job.start: J-1"));d.seen();self.assertTrue(d.crashes()[0]["seen"])
        self.assertIn("job.start",[x["e"] for x in self.rows()])  # the records of before are still there
    def test_a_fault_in_native_code_and_an_exception(self):
        self.assertNotEqual(self.run_("d.begin('engine')\nimport faulthandler;faulthandler._sigsegv()")[0],0);self.assertNotEqual(self.run_("d.begin('worker')\nthreading.Thread(target=lambda:{}['key']).start();time.sleep(0.3)\nraise RuntimeError('token=abc')")[0],0);r={x["part"]:x for x in d.notice()};self.assertEqual({k:v["why"] for k,v in r.items()},{"engine":"fault","worker":"fault"});self.assertRegex(r["engine"]["fault"],"(?i)segmentation|access violation")
        e=self.rows(level="ERROR");self.assertEqual({x["error"]["type"] for x in e},{"KeyError","RuntimeError"});self.assertNotIn("abc",json.dumps(e))
    def test_the_first_page_waits_until_the_engine_has_looked(self):
        from reverseforge import studio
        self.run_("d.begin('engine');os._exit(1)");real=d.notice
        def slow():time.sleep(0.4);return real()
        d.looked.clear()
        with patch.object(d,"notice",slow):threading.Thread(target=d.first_look).start();r=studio.Service().diagnostics_overview();self.assertEqual(len(r["crashes"]),1)
    def test_looking_twice_at_the_same_time_takes_no_dead_process_for_a_living_one(self):
        # The engine cleans the logs and looks for crashes at the same moment, and each look holds the lock for an instant.
        from concurrent.futures import ThreadPoolExecutor
        from reverseforge.projects import lock_file
        self.run_("d.begin('engine');os._exit(1)");name=next(iter(d._files()))
        with ThreadPoolExecutor(8) as pool:self.assertEqual(set(pool.map(lambda _:d.alive(name),range(1500))),{False})
        fd=os.open(d.folder()/(name+".lock"),os.O_RDWR);self.assertTrue(lock_file(fd,wait=False));timer=threading.Timer(0.015,os.close,[fd]);timer.start()  # another process that looks
        self.assertFalse(d.alive(name));timer.join();self.assertEqual(len(d.notice()),1)
    def test_a_program_starts_although_somebody_looks_whether_it_runs(self):
        from reverseforge import cloud,projects,studio
        def probe():
            fd=os.open(p,os.O_RDWR);self.assertTrue(projects.lock_file(fd,wait=False));t=threading.Timer(0.05,os.close,[fd]);t.start();self.addCleanup(t.join)
        home=self.base/"home";home.mkdir(exist_ok=True);p=home/studio.SETUP_LOCK;os.close(projects.open_lock(p));probe()
        with patch.object(studio.subprocess,"run") as run,patch("builtins.print"):run.return_value.returncode=0;studio.run_setup("no","no")
        self.assertEqual(run.call_count,1)
        p=cloud._book().with_name("cloud-work.lock");p.parent.mkdir(parents=True,exist_ok=True);os.close(projects.open_lock(p));probe()
        with cloud._alone():self.assertTrue(cloud.working())
        fd=projects.open_lock(p);self.assertTrue(projects.lock_file(fd,wait=False))  # and who really has it keeps it
        try:
            with self.assertRaises(ValueError),cloud._alone():pass
        finally:os.close(fd)
    def test_a_living_process_is_no_crash_and_a_restart_is_told(self):
        p=self.run_("d.begin('worker');print('on',flush=True);time.sleep(30)",wait=False);self.assertEqual(p.stdout.readline(),"on\n");self.assertEqual(d.notice(),[]);p.kill();p.communicate()
        with patch.object(d,"_booted",lambda:time.time()+5):self.assertEqual([(r["why"],r["restarted"]) for r in d.notice()],[("unknown",True)])  # a restart afterwards is no cause
    def test_a_cut_line_is_left_out(self):
        self.run_("d.begin('worker');d.log('INFO','a');os._exit(1)");p=next(iter(d._files().values()))[0][1]
        with p.open("ab") as f:f.write(b'{"n":9,"t":1,"l":"INFO"')
        self.assertEqual([x["e"] for x in self.rows()],["a","start"]);self.assertEqual(len(d.notice()),1)

class PackageTests(Base):
    def test_shown_and_saved_are_the_same(self):
        self.run_("d.begin('worker');d.log('INFO','job.start','J-1');os._exit(7)");d.begin("engine");d.notice()
        with self.assertRaises(ZeroDivisionError),d.operation("textures.scale",project="P-1",task="J-1"):1/0
        ref=self.rows(level="ERROR")[0]["ref"];(d.folder()/"engine-errors.log").write_bytes(b"Traceback api_key=abcdef\n")
        k=d.prepare(ref=ref,system={"Versão":"4.3.0","hardware":{"cpus":8}},config={"limit_mb":50},extra=[("jobs/J-1.log","Log","Bearer abcdefgh12345 ok",False),("empty.log","x","",True)]);self.assertEqual([(f["name"],f["on"]) for f in k["files"]],[("SUMMARY.md",True),("events.jsonl",True),("crashes.json",True),("system.json",True),("engine-errors.log",True),("jobs/J-1.log",False)])
        t=d.look(k["id"],"SUMMARY.md")["text"]
        for x in ("ZeroDivisionError: division by zero","### Stack trace","### Etapas antes do erro","textures.scale","## Desempenho","worker","parou de registrar",'"cpus": 8','"limit_mb": 50',"- Versão: 4.3.0"):self.assertIn(x,t)
        self.assertNotIn("abcdef",d.look(k["id"],"engine-errors.log")["text"]);self.assertEqual(d.look(k["id"],"jobs/J-1.log",limit=6),{"text":"Bearer","chars":18,"next":6});out=self.base/"out";out.mkdir();shown=d.look(k["id"],"events.jsonl",limit=10**7)["text"]
        r=d.save(k["id"],["events.jsonl","jobs/J-1.log"],out)
        with zipfile.ZipFile(r["path"]) as z:self.assertEqual(z.namelist(),["SUMMARY.md","events.jsonl","jobs/J-1.log"]);self.assertEqual(z.read("events.jsonl").decode(),shown);self.assertIn("## Arquivos deste pacote",z.read("SUMMARY.md").decode());self.assertIsNone(z.testzip())
        self.assertEqual([p.name for p in out.iterdir()],[r["name"]])
        for bad in (lambda:d.look(k["id"],"SUMMARY.md"),lambda:d.look("pack-../../etc","x"),lambda:d.prepare(ref="S-20260101-000000-engine-1-abcd:1")):self.assertRaises(ValueError,bad)
    def test_a_stop_while_saving_leaves_no_half_package(self):
        d.begin("engine");k=d.prepare();out=self.base/"out";out.mkdir()
        with patch.object(zipfile.ZipFile,"writestr",side_effect=OSError(28,"full")),self.assertRaises(OSError):d.save(k["id"],[],out)
        self.assertEqual(list(out.iterdir()),[]);self.assertEqual(d.save(k["id"],[],out)["files"],["SUMMARY.md"])
        with self.assertRaises(ValueError):d.save(d.prepare()["id"],["x"],self.base/"nowhere")

class EngineTests(Base):
    """The engine of the window, answered line by line as the window asks."""
    def setUp(self):
        super().setUp();from reverseforge import studio
        self.studio=studio;self.s=studio.Service();self.addCleanup(self.s.close);d.begin("engine");self.pid=self.ok("projects.create",parent=str(self.base),slug="p",title="P")["id"]
    def ask(self,m,**p):return self.studio.answer(self.s,json.dumps({"id":1,"method":m,"params":{**p,**({"confirmed":True} if self.studio.METHODS[m].changes else {})}}))
    def ok(self,m,**p):
        r=self.ask(m,**p);self.assertIn("result",r,r.get("error"));return r["result"]
    def test_requests_are_told_without_their_parameters(self):
        self.assertEqual(self.ask("notes.add",project=self.pid,kind="fact",text="a private sentence")["id"],1);self.ask("projects.show",project="0"*32)
        with patch.object(self.studio.Service,"tools",side_effect=RuntimeError("token=abc")),open(os.devnull,"w") as out,patch("sys.stderr",out):e=self.ask("tools.list")["error"]
        r={x["e"]:x for x in self.rows()};self.assertNotIn("private sentence",json.dumps(r));self.assertEqual((r["projects.create"]["l"],r["notes.add"]["p"],r["notes.add"]["project"]),("INFO","agents",self.pid));self.assertEqual(r["projects.show"]["l"],"WARNING")
        x=r["tools.list"];self.assertEqual((x["l"],x["p"],x["op"],x["error"]["text"]),("ERROR","tools",e["op"],"token=<oculto>"));self.assertIn("RuntimeError",x["error"]["stack"]);self.assertEqual([y["e"] for y in self.ok("diagnostics.search",op=e["op"])["rows"]],["tools.list"])
        v=self.ok("diagnostics.overview");self.assertEqual(v["summary"]["levels"]["ERROR"],1);self.assertEqual(v["summary"]["errors"][0]["ref"],x["ref"]);self.assertGreater(v["bytes"],100);self.assertEqual(self.ok("diagnostics.around",ref=x["ref"])["row"]["e"],"tools.list")
    def test_a_job_and_its_failure_in_another_process(self):
        a=self.base/"a.png";a.write_bytes(b"\x89PNG\r\n\x1a\nnot a picture");f=self.ok("files.import",project=self.pid,path=str(a))["id"]
        from reverseforge import jobs,worker
        root=self.s.projects.root(self.pid);j=self.queue(root,f);worker.work(root,location="local",authorized=True,log=lambda *_:None)
        r=[x for x in self.rows(task=j)];self.assertEqual([x["e"] for x in r],["job.end","job.start"]*3);self.assertEqual((r[0]["p"],r[0]["l"],r[0]["data"]["state"],r[0]["op"]),("worker","ERROR","failed",r[1]["op"]));self.assertTrue(r[0]["error"]["text"])
        k=self.ok("diagnostics.prepare",ref=r[0]["ref"],project=self.pid);have={x["name"]:x["on"] for x in k["files"]};e=[json.loads(x)["e"] for x in self.ok("diagnostics.look",pack=k["id"],part="events.jsonl")["text"].splitlines()];self.assertIn("start",e);self.assertIn("projects.create",e);self.assertTrue(have[f"jobs/{j}.log"]);t=self.ok("diagnostics.look",pack=k["id"],part="SUMMARY.md")["text"]
        for x in ("Versão do Studio e do motor","Sistema",'"python"','"hardware"','"mode": "local"',"job.start"):self.assertIn(x,t)
        self.assertNotIn(str(Path.home())+os.sep,t);out=self.base/"out";out.mkdir();self.assertTrue(Path(self.ok("diagnostics.save",pack=k["id"],parts=["events.jsonl"],folder=str(out))["path"]).is_file())
    def queue(self,root,f):
        from reverseforge import jobs
        s=jobs.describe(root,"texture-2x",[f],params={},mode="local",limits=None,share_private=False);jobs.Queue(root).submit(s);return s["job_id"]
    def test_faults_of_the_page_and_shortages(self):
        for i in range(40):s=self.ok("diagnostics.report",error={"type":"TypeError","text":"x is null","stack":"at chat.js:1","where":"click","page":"chat"})["status"]
        self.assertEqual(s,"too_many");r=self.rows(part="window",level="ERROR");self.assertEqual((len(r),r[0]["error"]["type"],r[0]["data"]["page"]),(30,"TypeError","chat"))
        g={"load_percent":1,"vram_used_bytes":99,"vram_bytes":100,"temperature_c":50};h={"cpu_percent":1,"ram_used_bytes":1,"ram_bytes":100,"disk_free_bytes":10,"gpus":[g]}
        for _ in range(3):self.s._watch(h)
        self.assertEqual([x["e"] for x in self.rows(part="hardware")],["gpu.memory.full","disk.low","sample"])
    def test_the_engine_as_a_process(self):
        p=subprocess.run([sys.executable,"-m","reverseforge.studio"],input='{"id":1,"method":"hello"}\n',cwd=REPO,env=dict(os.environ),capture_output=True,text=True,timeout=30);self.assertEqual(json.loads(p.stdout)["id"],1);self.assertEqual([x["e"] for x in self.rows() if x["ref"].split("-")[4]!=str(os.getpid())],["end","start"]);self.assertEqual(d.notice(),[])

if __name__=="__main__":unittest.main()
