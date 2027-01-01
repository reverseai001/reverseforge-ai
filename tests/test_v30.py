"""v3.0: the engine service of the Studio, the monitor and the import of files."""
import base64
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import artifacts,cli,jobs,monitor,projects,studio
from reverseforge.stdio import take_input
IMAGING=all(importlib.util.find_spec(x) for x in ("PIL","numpy"))

FOUND={"provider":"github","url":"https://github.com/a/b","title":"x"}

class Studio(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name).resolve();p=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.root/"home")});p.start();self.addCleanup(p.stop);self.s=studio.Service()
    def ask(self,method,confirmed=False,**params):return studio.answer(self.s,json.dumps({"id":7,"method":method,"params":{**params,**({"confirmed":True} if confirmed else {})}}))
    def ok(self,*a,**kw):r=self.ask(*a,**kw);self.assertNotIn("error",r);return r["result"]
    def bad(self,code,*a,**kw):r=self.ask(*a,**kw);self.assertEqual(r.get("error",{}).get("code"),code,r);return r["error"]["message"]
    def project(self,slug="demo",title="Demo"):return self.ok("projects.create",True,parent=str(self.root),slug=slug,title=title)["id"]
    def file(self,pid,name="a.bin",data=b"MZ"+bytes(200)):p=self.root/"away";p.mkdir(exist_ok=True);(p/name).write_bytes(data);return self.ok("files.import",True,project=pid,path=str(p/name))["id"]

class ServiceTests(Studio):
    def test_projects(self):
        self.assertEqual(self.ok("projects.list"),{"projects":[]});a=self.project();b=self.project("other","Outro projeto com ç");self.assertEqual([p["id"] for p in self.ok("projects.list")["projects"]],[b,a])
        r=self.ok("projects.show",project=a);self.assertEqual((r["title"],r["mode"],r["files"],r["worker"]),("Demo","local",0,False));self.assertEqual(self.ok("projects.forget",True,project=b)["status"],"forgotten");self.assertTrue((self.root/"other/project.json").is_file());self.bad("not_found","projects.show",project=b)
        self.assertEqual(self.ok("projects.open",True,folder=str(self.root/"other"))["id"],b);self.assertEqual(self.ok("projects.mode",True,project=a,mode="hybrid",storage="manual")["mode"],"hybrid")
        # A folder that went away or holds another project is shown as a problem and does not hide the others.
        (self.root/"other").rename(self.root/"moved");rows={p["id"]:p["state"] for p in self.ok("projects.list")["projects"]};self.assertEqual(rows,{a:"ok",b:"missing"});projects.init(self.root/"other","other","New",authorized=True);self.bad("not_found","projects.show",project=b);self.assertEqual(len(self.ok("jobs.list")["problems"]),1)
    def test_the_command_line_is_the_one_of_this_engine(self):
        here=Path(sys.executable).parent
        for found,own in ((str(here/"reverseforge"),True),(str(here/"Scripts"/"reverseforge.exe"),True),(str(self.root/"reverseforge"),False),(None,False)):
            with patch.object(studio.shutil,"which",return_value=found):c=self.ok("hello")["command"]
            self.assertEqual(c=="reverseforge",own);self.assertTrue(own or sys.executable in c and c.endswith("-m reverseforge.cli"))
    def test_changes_need_confirmation(self):
        pid=self.project();f=self.file(pid);job="J-"+"0"*24
        w={"project":pid,"work":"W-"+"0"*16};g={"project":pid,"game":"G-"+"0"*16};bk={"project":pid,"place":str(self.root)};ts={"project":pid,"set":"T-"+"0"*16};given={"workers.forget":{"project":pid},"hardware.export":{"folder":str(self.root),"minutes":5},"setup.stop":{},"tools.remove":{"ids":["jadx"],"approve":"x"},"tools.place":{"tool":"jadx"},"notices.add":{"label":"a","level":"ok","ms":1},"notices.read":{},"notices.remove":{},"workshop.built":{**w,"job":"J-"+"0"*24},"workshop.outline":{**w,"sections":{}},"workshop.frames":{**w,"before":["A-"+"0"*16],"after":["A-"+"1"*16]},"textures.add":{"project":pid,"path":str(self.root)},"textures.scan":ts,"textures.stop":ts,"textures.forget":ts,"textures.decide":{**ts,"what":"color"},"textures.settle":ts,"textures.preview":{**ts,"path":"a.png"},"textures.run":{**ts,"device":"cpu"},"textures.pause":ts,"textures.wish-take":{**ts,"text":"2x"},"textures.go-on":ts,"textures.export":{**ts,"folder":str(self.root)},"tools.try":{"tool":"java"},"projects.trash":{"project":pid,"approve":"0"*12},"projects.untrash":{"item":"0"*12},"projects.erase":{"item":"0"*12,"title":"x"},"tidy.archive":{"project":pid,"items":["W-"+"0"*16],"archived":True},"tidy.remove":{"project":pid,"items":["W-"+"0"*16],"approve":"0"*12},"jobs.clear":{"project":pid,"jobs_":["J-"+"0"*24],"approve":"0"*12},"diagnostics.clear":{"until":1},"backup.stop":{},"updates.look":{},"updates.settings":{"auto":True},"updates.get":{"sha256":"0"*64},"updates.install":{"sha256":"0"*64},"updates.stop":{},"backup.settings":{"project":pid,"auto":False},"backup.name":{"project":pid,"version":"B-"+"0"*16,"called":"x"},"backup.drop-plan":{**bk,"version":"B-"+"0"*16},"backup.drop":{**bk,"version":"B-"+"0"*16,"approve":"0"*16},"backup.plan":bk,"backup.save":bk,"backup.check":bk,"backup.places":{"place":str(self.root)},"backup.versions":{"place":str(self.root),"source":pid},"backup.restore":{"place":str(self.root),"source":pid,"folder":str(self.root),"name_":"x"},"packages.declare":{"project":pid,"package":"x-1.0.0"},"captures.choose":{"path":str(self.root/"PresentMon.exe")},"captures.start":{"project":pid,"pid":99999,"name_":"jogo.exe"},"captures.stop":{},"chats.tokens-forget":{"project":pid},"chats.tokens-export":{"project":pid,"folder":str(self.root)},**{f"teams.{k}":{"project":pid,"team":"T-"+"0"*16,**x} for k,x in {"prove":{"answer":"once"},"without":{"role":"review"},"model":{"role":"build"},"rename":{"title":"x"}}.items()},"drive.connect":{"client":str(self.root/"c.json"),"own":True},"drive.disconnect":{},"drive.stop":{},"drive.plan":{"project":pid,"files":[f]},"drive.send":{"project":pid,"plan":"private/transfers/"+"0"*16+".json"},"drive.fetch":{"project":pid,"files":[f]},"credentials.save":{"service":"steam","value":"x"},"credentials.check":{"service":"steam"},"credentials.remove":{"service":"steam"},"diagnostics.change":{"level":"DEBUG"},"diagnostics.seen":{},"diagnostics.prepare":{},"diagnostics.save":{"pack":"pack-"+"0"*12,"parts":[],"folder":str(self.root)},"games.link":{"project":pid,"path":str(self.root)},"games.set":{**g,"version":"1"},"games.again":g,"games.index":g,"games.index-stop":g,"games.unlink":g,"games.take":{**g,"names":["a"]},"games.mods-read":g,"compat.record":{**g,"result":"works","file":f},"knowledge.gather":{"project":pid},"research.look":{"project":pid,"kind":"docs","text":"a"},"mods.build":{"project":pid,"files":[f]},"files.open-package":{"project":pid,"file":f},"workshop.carry":w,"workshop.halt":w,"workshop.include":{**w,"search":"0"*24,"result":"npm:a"},"research.read":{"project":pid,"id":"npm:a"},"research.clear":{"project":pid},"files.import-folder":{"project":pid,"folder":str(self.root/"away"),"names":["a.bin"]},"mods.template":{"project":pid,"template":"godot","slug":"x"},"workshop.create":{"project":pid,"kind":"new","fields":{"name":"x"}},"workshop.update":{**w,"fields":{"name":"x"}},"workshop.start":{**w,"network":False},"workshop.stop":w,"workshop.review":{**w,"mod":"nexus:7","record":{}},"workshop.plan":{**w,"choice":"use"},"workshop.approve":{**w,"plan":"0"*16,"steps":["s1"]},"workshop.run":{**w,"step":"s1"},"workshop.close":w,"projects.create":{"parent":str(self.root),"slug":"x","title":"x"},"projects.open":{"folder":str(self.root)},"projects.forget":{"project":pid},"projects.mode":{"project":pid,"mode":"cloud"},"projects.storage":{"project":pid,"storage":"manual"},"files.import":{"project":pid,"path":str(self.root/"away/a.bin")},"files.remove":{"project":pid,"files":[f],"approve":"0"*12},"results.export":{"project":pid,"job":job,"output":"x","folder":str(self.root)},"packages.make":{"project":pid,"manifest":{},"files":[{"file":f}]},"files.inside-export":{"project":pid,"file":"A-"+"0"*16,"folder":str(self.root)},"mods.trial-export":{"project":pid,"trial":"T-"+"0"*16,"folder":str(self.root)},"packages.export":{"project":pid,"package":"x-1.0.0","folder":str(self.root)},"packages.remove":{"project":pid,"package":"x-1.0.0","approve":"0"*12},"jobs.start":{"project":pid,"type":"inspect","files":[f]},"jobs.cancel":{"project":pid,"job":job},"jobs.retry":{"project":pid,"job":job},"workers.start":{"project":pid},"teams.create":{"project":pid,"goal":"x","members":{"build":"claude","review":"codex"}},**{k:{"project":pid,"team":"T-"+"0"*16} for k in ("teams.start","teams.stop","teams.accept","teams.finish","teams.pause","teams.recover","teams.checkpoint")},**{k:{"project":pid,"team":"T-"+"0"*16,"checkpoint":"K-00001-"+"0"*8} for k in ("teams.restore","teams.forget")},"teams.compile":{"project":pid,"team":"T-"+"0"*16},"teams.hand":{"project":pid,"team":"T-"+"0"*16,"profile":"codex"},"teams.add":{"project":pid,"team":"T-"+"0"*16,"title":"x"},"teams.step":{"project":pid,"team":"T-"+"0"*16,"step":1,"what":"skip"},"teams.join":{"project":pid,"team":"T-"+"0"*16,"together":True},"agents.alert_set":{"warn":80,"stop":95},"teams.plan":{"project":pid,"team":"T-"+"0"*16,"agree":True},"teams.change":{"project":pid,"team":"T-"+"0"*16,"text":"x"},"teams.member":{"project":pid,"team":"T-"+"0"*16,"role":"build","profile":"codex"},"tools.use":{"folder":"x"},"tools.install":{"task":"texture","approve":"x"},"agents.setup":{"provider":"claude","approve":"0"*12},"notes.add":{"project":pid,"kind":"todo","text":"x"},"notes.carry":{"project":"a"*32,"binary":"b"*12,"since":"c"*12},"notes.decide":{"project":pid,"note":"N-"+"0"*12,"state":"accepted"},"setup.start":{"ghidra":False,"upscale":"none"},"cloud.limit":{"usd":5},"guide.report":{"project":pid,"file":"A-"+"0"*16},"files.unpack":{"project":pid,"file":"A-"+"0"*16},"files.native-take":{"project":pid,"file":"A-"+"0"*16,"library":"lib/arm64-v8a/x.so"},"apps.begin":{"project":pid,"file":"A-"+"0"*16,"title":"Um","package":"a.b"},"apps.save":{"project":pid,"app":"um","part":{}},"apps.take":{"project":pid,"app":"um","text":"x"},"apps.project":{"project":pid,"app":"um"},"apps.freeze":{"project":pid,"app":"um"},"apps.tasks":{"project":pid},"cloud.create":{"project":pid,"cloud_project":"example-project","commit":"c"*40,"machine":"e2-standard-2","hours":2,"approve":"0"*12},"cloud.remove":{"project":pid,"approve":"0"*12},"mods.search":{"game":"a","feature":"b","sources":["github"]},"mods.games":{"game":"a"},"mods.options":{"source":"nexus","game":"a"},"mods.find":{"game":"a","request":{"sources":{"nexus":"a"}}},"mods.picture":{"url":"https://cdn.modrinth.com/a.png"},"mods.keep":{"title":"a","game":"a","request":{"sources":{"nexus":"a"}}},"mods.drop":{"search":"0"*12},"mods.history":{"keep":True},"mods.files":{"found":FOUND},"mods.details":{"found":FOUND},"mods.download":{"project":pid,"found":FOUND,"file":"1"},"mods.download-stop":{},"library.attach":{"project":pid,"found":FOUND,"path":str(self.root/"x.zip")},"library.note":{"project":pid,"mod":"nexus:1","text":"x"},"library.forget":{"project":pid,"mod":"nexus:1"},"library.updates":{"project":pid},"library.export":{"project":pid,"folder":str(self.root)},"library.import":{"project":pid,"path":str(self.root/"x.zip")},"installs.apply":{"project":pid,"game":"G-"+"0"*16,"file":"A-"+"0"*16,"code":"0"*64},"installs.undo":{"project":pid,"install":"I-"+"0"*16},"installs.forget":{"project":pid,"install":"I-"+"0"*16},"repairs.start":{**g,"file":"A-"+"0"*16},"repairs.again":{"project":pid,"repair":"P-"+"0"*16},"repairs.work":{"project":pid,"repair":"P-"+"0"*16,"work":"W-"+"0"*16},"repairs.frames":{"project":pid,"repair":"P-"+"0"*16,"before":[],"after":[]},"repairs.forget":{"project":pid,"repair":"P-"+"0"*16},"mods.own":{"mod":"nexus:1","owned":True},"mods.versions":{"url":"https://github.com/a/b"},**{k:{"profile":"claude"} for k in ("agents.login","agents.login-cancel","agents.logout","agents.forget")},"agents.add":{"provider":"claude","title":"x"},"agents.rename":{"profile":"claude","title":"x"},"chats.archive":{"project":pid,"chats":["C-"+"0"*16],"archived":True},"chats.remove":{"project":pid,"chats":["C-"+"0"*16],"approve":"0"*12},"chats.create":{"project":pid,"profile":"claude"},"chats.consent":{"project":pid,"provider":"claude","allow":True},**{k:{"project":pid,"chat":"C-"+"0"*16,**v} for k,v in {"chats.update":{},"chats.send":{"text":"x"},"chats.answer":{"question":"q","allow":True},"chats.stop":{},"chats.keep":{"path":"a"}}.items()}}
        self.assertEqual(set(given),{k for k,m in studio.METHODS.items() if m.changes})
        for k,v in given.items():
            for c in ({},{"confirmed":1},{"confirmed":"true"}):
                with self.subTest(k,c=c):self.assertEqual(studio.answer(self.s,json.dumps({"id":1,"method":k,"params":{**v,**c}}))["error"]["code"],"needs_confirmation")
        self.assertEqual(self.ok("jobs.list")["total"],0);self.assertEqual(self.ok("projects.show",project=pid)["mode"],"local")
    def test_bad_requests(self):
        pid=self.project()
        for line in (b"",b"x",b"[]",b"{}",b'{"id":true,"method":"hello"}',b'{"id":1,"method":["hello"]}',b'{"id":1,"method":"hello","more":1}',b"["*100000,b'{"id":1,"method":"hello","params":[1]}',b'{"id":1,"method":"__init__"}',b'{"id":1,"method":"hello","params":{"x":1}}',b"\xff\xfe"):
            with self.subTest(line[:30]):self.assertEqual(studio.answer(self.s,line)["error"]["code"],"invalid")
        for m,p in (("projects.show",{}),("projects.show",{"project":"../x"}),("projects.create",{"parent":"relative","slug":"a","title":"a"}),("projects.create",{"parent":str(self.root),"slug":"../a","title":"a"}),("projects.mode",{"project":pid,"mode":"free"}),("jobs.start",{"project":pid,"type":"shell","files":["A-"+"0"*16]}),("jobs.start",{"project":pid,"type":"inspect","files":[]}),("jobs.show",{"project":pid,"job":"J-../../x"}),
                    ("images.show",{"project":pid,"job":"J-"+"0"*24}),("images.show",{"project":pid,"file":"A-"+"0"*16,"side":99999}),("images.show",{"project":pid,"file":"A-"+"0"*16,"region":[0,0,2,1]}),("jobs.start",{"project":pid,"type":"inspect","files":["A-"+"0"*16],"params":{"command":"calc"}}),("jobs.list",{"state":"x"}),("setup.plan",{"ghidra":1,"upscale":"none"}),("setup.plan",{"ghidra":False,"upscale":"--into"})):
            with self.subTest(m,**p):self.bad("invalid",m,True,**p) if studio.METHODS[m].changes else self.bad("invalid",m,**p)
        self.bad("not_found","images.show",project=pid,file="A-"+"0"*16);self.bad("not_found","projects.show",project="0"*32)
    def test_fault_in_the_engine_is_an_answer(self):
        with patch.object(studio.Service,"hello",side_effect=RuntimeError("secret detail")),contextlib.redirect_stderr(io.StringIO()):self.assertEqual(studio.answer(self.s,b'{"id":1,"method":"hello"}'),{"id":1,"error":{"code":"internal","message":"RuntimeError"}})
    def test_files_jobs_and_a_worker_that_outlives_the_window(self):
        pid=self.project();f=self.file(pid);r=self.ok("files.list",project=pid);self.assertEqual([(x["id"],x["image"],x["local"]) for x in r["files"]],[(f,False,"present")]);self.assertEqual(self.ok("files.inspect",project=pid,file=f)["size"],202)
        plan=self.ok("jobs.plan",project=pid,type="inspect",files=[f]);self.assertTrue(plan["this_computer"]["fits"]);self.assertEqual(self.ok("jobs.list")["total"],0)
        job=self.ok("jobs.start",True,project=pid,type="inspect",files=[f])["job_id"];self.assertEqual(self.ok("jobs.cancel",True,project=pid,job=job)["state"],"cancelled");self.assertEqual(self.ok("jobs.retry",True,project=pid,job=job)["state"],"queued")
        code="import sys\nsys.path.insert(0,sys.argv[1])\nfrom reverseforge import studio\nstudio.WORKER_IDLE=3\nraise SystemExit(studio.main(sys.argv[2:]))"
        real=subprocess.Popen
        made=[]
        def quick(args,**kw):
            if "--worker" not in args:return real(args,**kw)
            made.append(real([args[0],"-c",code,str(HERE.parent),*args[3:]],**kw));return made[-1]
        with patch.object(subprocess,"Popen",quick):self.assertEqual(self.ok("workers.start",True,project=pid)["status"],"started")
        self.assertTrue(self.ok("projects.show",project=pid)["worker"]);self.assertEqual(self.ok("workers.start",True,project=pid)["status"],"running");end=time.monotonic()+60
        while (s:=self.ok("jobs.show",project=pid,job=job))["state"]!="done" and time.monotonic()<end:time.sleep(.1)
        self.assertEqual(s["state"],"done",s);self.assertGreater(s["output_count"],0);self.assertIn("attempt 1",s["log"]);self.assertEqual(self.ok("jobs.list",project=pid,state="done")["counts"],{"done":1});self.assertEqual(self.ok("workers.list")["projects"][0]["history"][0]["location"],"local")
        while self.ok("projects.show",project=pid)["worker"] and time.monotonic()<end:time.sleep(.1)
        made[0].wait(30)  # the lock is free a moment before the process ends, and Windows keeps its log open until then
        self.assertFalse(studio.worker_running(self.root/"demo"));self.ok("projects.mode",True,project=pid,mode="cloud",storage="manual");self.assertIn("cloud mode",self.bad("invalid","workers.start",True,project=pid))
    @unittest.skipUnless(IMAGING,"needs Pillow and NumPy")
    def test_pictures(self):
        from PIL import Image
        im=Image.new("RGBA",(300,200),(10,20,30,255));im.paste((200,100,50,0),(150,0,300,200));b=io.BytesIO();im.save(b,"PNG");pid=self.project();f=self.file(pid,"a.png",b.getvalue())
        def show(**kw):r=self.ok("images.show",project=pid,file=f,**kw);return r,Image.open(io.BytesIO(base64.b64decode(r["png"])))
        r,p=show(side=100);self.assertEqual((r["width"],r["height"],p.size,p.mode),(300,200,(100,67),"RGBA"));r,p=show(region=[.5,0,.5,.5]);self.assertEqual((r["box"],p.size,p.getpixel((5,5))),([150,0,300,100],(150,100),(200,100,50,0)));_,p=show(channel="a");self.assertEqual((p.mode,p.getpixel((0,0)),p.getpixel((299,0))),("L",255,0))
        broken=self.file(pid,"b.png",b"\x89PNG\r\n\x1a\n"+bytes(50));self.assertIn("cannot be shown",self.bad("invalid","images.show",project=pid,file=broken));self.bad("invalid","images.show",project=pid,file=f,job="J-"+"0"*24,output="x")
    def test_setup_plan_changes_nothing(self):
        r=self.ask("setup.plan",ghidra=True,upscale="gpu")
        if "error" in r:self.assertRegex(r["error"]["message"],"x64|3.11|ASCII|letters");return
        self.assertIn("Nothing was changed",r["result"]["text"]);self.assertIn("SHA-256",r["result"]["text"]);self.assertFalse((self.root/"home").exists());self.assertEqual({k:v for k,v in self.ok("setup.status").items() if v},{})
    def test_setup_runs_apart_and_reports_its_end(self):
        script=self.root/"setup.py";script.write_text("import sys;print(sys.argv[1:]);sys.exit(3 if 'cpu' in sys.argv else 0)\n",encoding="utf-8");code="import sys;from pathlib import Path;from reverseforge import studio;studio.needs.SETUP=Path(sys.argv[1]);raise SystemExit(studio.main(sys.argv[2:]))";real=subprocess.Popen
        for kind,want in (("none","ok"),("cpu","failed")):
            with patch.object(subprocess,"Popen",lambda args,**kw:real([args[0],"-c",code,str(script),*args[3:]],**kw)):
                try:self.ok("setup.start",True,ghidra=False,upscale=kind)
                except AssertionError:self.assertEqual(kind,"cpu")  # it can fail before the first look
            end=time.monotonic()+30
            while self.ok("setup.status")["result"] is None and time.monotonic()<end:time.sleep(.05)
            r=self.ok("setup.status");self.assertEqual(r["result"],want,r);self.assertIn("--authorized",r["log"])
            log=self.root/"home/setup.log"
            while True:  # it writes the last line and ends a moment later; until then, Windows keeps the file for it
                try:log.rename(log.with_suffix(".done"));log.with_suffix(".done").unlink();break
                except PermissionError:self.assertLess(time.monotonic(),end);time.sleep(.05)

class ProcessTests(Studio):
    def test_lines_of_the_real_process(self):
        self.project();p=subprocess.Popen([sys.executable,"-m","reverseforge.studio"],cwd=HERE.parent,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        try:
            for i,m in enumerate(("hello","projects.list","hardware.sample","tools.list","textures.models")):p.stdin.write(json.dumps({"id":i,"method":m}).encode()+b"\n")
            p.stdin.write(b"x"*(studio.MAX_LINE+50)+b"\n"+b'{"id":9,"method":"hello"}\n');p.stdin.flush();got={}
            while len(got)<7:r=json.loads(p.stdout.readline());got[r["id"]]=r
            self.assertEqual(set(got),{0,1,2,3,4,9,None});self.assertEqual(got[None]["error"]["code"],"invalid");self.assertEqual(got[0]["result"]["engine"],jobs.__version__);self.assertEqual(got[1]["result"]["projects"][0]["title"],"Demo");self.assertGreater(got[2]["result"]["ram_used_bytes"],0);self.assertIn("packages",got[3]["result"])
            p.stdin.close();self.assertEqual(p.wait(30),0);self.assertEqual(p.stdout.read(),b"")
        finally:p.kill();p.wait();p.stdout.close()

class MonitorTests(unittest.TestCase):
    def test_nvidia_rows(self):
        r=monitor.parse_gpu("NVIDIA GeForce RTX 5070, 78, 8400, 12227, 61, 187.5\nOther, [N/A], [N/A], 4096, 999, [Not Supported]\nbroken\n");self.assertEqual(len(r),2);self.assertEqual((r[0]["load_percent"],r[0]["vram_used_bytes"],r[0]["temperature_c"],r[0]["power_w"]),(78,8400<<20,61,187.5));self.assertEqual([r[1][k] for k in ("load_percent","vram_used_bytes","vram_bytes","temperature_c","power_w")],[None,None,4096<<20,None,None])
    def test_this_computer(self):
        m=monitor.Monitor();sum(range(3000000));time.sleep(.1);r=m.sample();self.assertTrue(0<=r["cpu_percent"]<=100);self.assertTrue(0<r["ram_used_bytes"]);self.assertTrue(0<=r["disk_free_bytes"]<=r["disk_bytes"])

class ImportTests(Studio):
    def test_names_and_copies(self):
        pid=self.project();root=self.root/"demo";a=self.file(pid,"a.bin",b"one");self.assertEqual((root/"inputs/a.bin").read_bytes(),b"one");self.assertEqual(self.file(pid,"b.bin",b"one"),a);self.file(pid,"a.bin",b"two");names=sorted(p.name for p in (root/"inputs").iterdir());self.assertEqual(len(names),2);self.assertTrue(any(n.endswith("-a.bin") for n in names))
        with self.assertRaises(ValueError):artifacts.bring(root,self.root/"away/a.bin",authorized=False)
        with self.assertRaises(ValueError):artifacts.bring(root,self.root/"away",authorized=True)
        if os.name!="nt":
            odd=self.root/"away/x:y?.bin";odd.write_bytes(b"three");self.assertEqual(artifacts.bring(root,odd,authorized=True)["path"],"inputs/x_y_.bin");(self.root/"link").symlink_to(odd)
            with self.assertRaises(ValueError):artifacts.bring(root,self.root/"link",authorized=True)
        (root/"inputs/a.bin").unlink();self.assertEqual(self.file(pid,"a.bin",b"one"),a);self.assertEqual((root/"inputs/a.bin").read_bytes(),b"one")
    def test_commands_do_the_same(self):
        pid=self.project();f=self.root/"f.txt";f.write_bytes(b"x")
        def run(*a):
            o=io.StringIO()
            with contextlib.redirect_stdout(o):self.assertEqual(cli.main(list(map(str,a))),0)
            return json.loads(o.getvalue())
        self.assertEqual(run("studio-projects")["projects"][0]["id"],pid);self.assertEqual(run("artifact-import",self.root/"demo",f,"--authorized")["path"],"inputs/f.txt");self.assertIn("disk_free_bytes",run("monitor"));self.assertEqual(run("studio-projects","--forget",pid)["projects"],[])
        # Every method of the window has a command, so nothing exists only in the app.
        have=set(re_commands());same={"workers.forget":None,"hardware.history":None,"hardware.export":None,"files.remove-plan":"file-remove","files.remove":"file-remove","results.export":"result-export","results.list":"job-show","results.groups":"job-show","packages.make":"mod-package","packages.verify":"mod-release-verify","packages.list":None,"games.modernize":None,"packages.draft":None,"packages.declare":None,"packages.export-plan":None,"packages.open":None,"packages.export":None,"packages.remove-plan":None,"packages.remove":None,"places.open":None,"hello":"studio-engine","activity.now":None,"notices.list":"notices","notices.add":None,"notices.read":"notices","notices.remove":"notices","hardware.sample":"monitor","tools.list":"capabilities","credentials.status":"credential-list","credentials.save":"credential-set","credentials.check":"credential-check","credentials.remove":"credential-delete","drive.status":"drive-status","drive.connect":"drive-connect","drive.disconnect":"drive-disconnect","drive.now":None,"drive.stop":None,"backup.overview":"backup-list","backup.now":None,"backup.stop":None,"backup.settings":None,"backup.plan":"backup-make","backup.save":"backup-make","drive.place":"drive-place","backup.name":"backup-name","backup.drop-plan":"backup-drop","backup.drop":"backup-drop","backup.open":None,"backup.check":"backup-check","backup.places":"backup-list","backup.versions":"backup-list","backup.restore":"backup-restore","drive.files":"artifact-list","drive.plan":"transfer-plan","drive.send":"transfer-run","drive.fetch":"transfer-fetch","projects.list":"studio-projects","projects.show":"project-overview","projects.create":"project-init","projects.open":"studio-projects","projects.forget":"studio-projects","projects.mode":"project-mode","projects.storage":"project-mode","files.list":"artifact-list","files.import":"artifact-import","files.inspect":"analyze","files.apk":"apk-intake","files.frames":"frame-report","files.frames-compare":"frame-compare","captures.state":None,"captures.tools":None,"captures.choose":None,"captures.start":None,"captures.stop":None,"images.show":None,"jobs.list":"job-list","jobs.show":"job-show","jobs.plan":"job-submit","jobs.start":"job-start","jobs.cancel":"job-cancel","jobs.retry":"job-retry","setup.plan":None,"setup.start":None,"setup.status":None,"tools.plan":"tools-needs","tools.check":"tools-check","tools.environments":"tools-environments","tools.registry":"tools-list","tools.try":"tools-try","tools.use":"tools-use","tools.install":"tools-install","agents.setup-plan":None,"agents.setup":None,"workers.list":"job-list","notes.list":"note-list","notes.add":"note-add","notes.decide":"note-decide","cloud.status":"cloud-status","cloud.ready":"cloud-check","cloud.limit":"cloud-limit","games.mods-start":"bepinex-review","knowledge.browse":"knowledge-list","guide.steps":"analysis-steps","guide.look":"analysis-look","knowledge.coverage":"knowledge-coverage","guide.report":"analysis-report","files.unpack":"apk-unpack","files.parts":"apk-parts","files.native":"apk-native","files.native-take":"apk-native-take","apps.list":"app-draft","apps.show":"app-draft","apps.begin":"app-draft","apps.save":"app-draft","apps.ask":"app-draft","apps.take":"app-draft","apps.project":"app-draft","apps.freeze":"app-draft","apps.tasks":"app-tasks","cloud.plan":"cloud-plan","cloud.create":"cloud-create","cloud.remove-plan":"cloud-remove","cloud.remove":"cloud-remove","workers.start":"work-here","knowledge.overview":"knowledge-status","knowledge.search":"knowledge-search","knowledge.show":"knowledge-show","textures.versions":"texture-versions","textures.models":"texture-models",**{f"textures.{k}":"texture-set" for k in ("sets","set","plan","files","methods","add","scan","run","state")},**{f"textures.{k}":None for k in ("stop","forget","decide","settle","pause","go-on","results","export","open-copy","compared","wish","wish-take")},"mods.search":"mod-scout","mods.versions":"mod-versions",**{k:None for k in ("mods.files","mods.download","mods.download-state","mods.download-stop","library.list","library.attach","library.note","library.forget","library.updates","library.export","library.import","installs.plan","installs.apply","installs.list","installs.check","installs.undo","installs.forget")},"mods.games":"mod-games","mods.options":"mod-options","mods.find":"mod-search","mods.picture":None,"mods.details":None,"mods.saved":None,"mods.keep":None,"mods.drop":None,"mods.history":None,"mods.own":None}
        same|={"textures.preview":"texture-trial",**{"updates."+k:"updates" for k in ("overview","look","settings")},"updates.get":None,"updates.stop":None,"updates.install":None,"knowledge.gather":"knowledge-gather","knowledge.changes":"knowledge-show","notes.carry":"notes-carry","notes.ask":"notes-ask","research.look":"research","tools.areas":"tools-for","tools.choose":"tools-for","tools.installed":"tools-installed","tools.remove-plan":"tools-remove","tools.remove":"tools-remove","tools.place":"tools-place","tools.open":None,"setup.stop":None,"mods.build-plan":"mod-build","mods.build":"mod-build","files.open-package":"package-open","workshop.carry":None,"workshop.halt":None,"workshop.include":None,"research.read":"research-read","research.past":"research-list","research.clear":"research-clear","folders.survey":"engine-profile","files.facts":"analyze","files.import-folder":"artifact-import","mods.template":"mod-scaffold","mods.compare":"mod-stack-plan","mods.rehearse":"mod-stack-rehearse","mods.trials":None,"files.inside":None,"textures.kinds":None,"files.inside-export":None,"mods.trial-export":None}
        # The workshop joins these steps, and a person looks at a plan between them.
        same|={k:None for k in studio.METHODS if k.startswith(("workshop.","games.","repairs.","compat.","diagnostics.","tidy.","jobs.clear","projects.trash","projects.untrash","projects.erase"))}
        # A conversation needs a place that asks the person. In a terminal, that is the program of the agent itself.
        same|={k:None for k in studio.METHODS if k.startswith(("agents.","chats.","teams."))}
        self.assertEqual(set(same),set(studio.METHODS));self.assertEqual({v for v in same.values() if v}-have,set())  # images are files, and the setup is scripts/setup-worker.py

def re_commands():
    import re
    o=io.StringIO()
    with contextlib.redirect_stdout(o),contextlib.suppress(SystemExit):cli.main(["--help"])
    return re.search(r"\{([^}]*)\}",o.getvalue())[1].replace("\n","").replace(" ","").split(",")

if __name__=="__main__":unittest.main()
