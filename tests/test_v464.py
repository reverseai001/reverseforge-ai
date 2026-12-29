"""Issue 65: a worker that runs in another Python than the engine. It has to start there, and a start that fails has to say so.
The owner's computer had an engine of Python 3.13 and a worker of 3.11, and nothing had tried the second one."""
import ast
import io
import json
import os
import shutil
import subprocess
import sys
import time
import tokenize
import unittest
import venv
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import diagnostics,filecare,needs,startup,studio
from test_v311 import Case
ROOT=HERE.parent
OTHER=os.environ.get("REVERSEFORGE_TEST_PYTHON") or shutil.which("python3.11")

def newer(text):
    """Places in f-strings that Python 3.11 cannot read: a backslash, a comment, the same quotes or a line break within the braces."""
    out=[];open_=[]
    for t in tokenize.generate_tokens(io.StringIO(text).readline):
        kind=tokenize.tok_name[t.type]
        if kind=="FSTRING_START":
            if open_ and open_[-1][1] and t.string.lstrip("fFrRbBuU")==open_[-1][0]:out.append(t.start[0])
            open_.append([t.string.lstrip("fFrRbBuU"),0])
        elif kind=="FSTRING_END":open_.pop()
        elif open_ and kind=="OP" and t.string in "{}":open_[-1][1]+=1 if t.string=="{" else -1
        elif open_ and open_[-1][1] and kind!="FSTRING_MIDDLE" and ("\\" in t.string or kind=="COMMENT" or kind in ("NL","NEWLINE") and len(open_[-1][0])==1 or kind=="STRING" and t.string.lstrip("fFrRbBuU").startswith(open_[-1][0]) and len(open_[-1][0])==1):out.append(t.start[0])
    return out

class Reads(unittest.TestCase):
    @unittest.skipIf(sys.version_info<(3,12),"this Python reads the files as 3.11 does")
    def test_what_3_11_cannot_read_is_noticed(self):
        for bad in ('f"{r"a"}"','f\'{"a\\n"}\'','f"{x}" f"{y["a"]}"','f"""{x  # y\n}"""'):
            with self.subTest(bad):self.assertTrue(newer(bad+"\n"))
        for good in ('f"{x}\\n{y[\'a\']}"','f"\\\\{x!r:>10}"','f"""{x["a"]}\n{y}"""','f"{f\'{x}\'}"','r"\\d"','f"{{}}\\n"'):
            with self.subTest(good):self.assertEqual(newer(good+"\n"),[])
    @unittest.skipIf(sys.version_info<(3,12),"this Python reads the files as 3.11 does")
    def test_every_file_can_be_read_by_3_11(self):
        for d in ("reverseforge","scripts","tests"):
            for p in sorted((ROOT/d).glob("*.py")):
                with self.subTest(p.name):text=p.read_text(encoding="utf-8");ast.parse(text,feature_version=(3,11));self.assertEqual(newer(text),[])
    def test_every_module_starts_here(self):
        p=subprocess.run([sys.executable,"-m","reverseforge.startup","--all"],cwd=ROOT,capture_output=True,timeout=120);r=json.loads(p.stdout);self.assertEqual((p.returncode,r["ok"],r["failed"]),(0,True,[]),r);self.assertGreater(r["checked"],120)
    def test_an_old_python_is_told(self):
        with patch.object(startup.sys,"version_info",(3,9,1)):r=startup.check()
        self.assertEqual((r["ok"],r["failed"][0]["type"]),(False,"TooOld"))
    def test_explorer_gets_folders_with_spaces_and_accents(self):
        class Windows:  # the real module, with another name of the system
            name="nt";environ={"SystemRoot":"C:\\Windows"}
            def __getattr__(self,k):return getattr(os,k)
        p=Path(self.enterContext(__import__("tempfile").TemporaryDirectory()))/"Área de testes";p.mkdir();f=p/"foto 1.png";f.write_bytes(b"x")
        with patch.object(filecare,"os",Windows()),patch.object(filecare.subprocess,"Popen") as run:filecare.show(f,reveal=True)
        said=run.call_args.args[0];self.assertTrue(said.endswith(f'explorer.exe" /select,"{f}"'),said);self.assertTrue(said.startswith('"C:\\Windows'),said)

class Start(Case):
    def setUp(self):
        super().setUp();p=self.base/"a.bin";p.write_bytes(b"MZ"+bytes(300));self.file=self.call("files.import",project=self.p,path=str(p))["id"]
        diagnostics.begin("engine");self.addCleanup(diagnostics.end)
        # The same start, with less waiting for more work at its end.
        code="import sys\nfrom reverseforge import studio\nstudio.WORKER_IDLE=2\nraise SystemExit(studio.main(sys.argv[1:]))";real=subprocess.Popen
        p=patch.object(subprocess,"Popen",lambda args,**kw:real([args[0],"-c",code,*args[3:]],**kw) if "--worker" in args else real(args,**kw));p.start();self.addCleanup(p.stop);self.addCleanup(self.quiet)
    def quiet(self):
        end=time.monotonic()+20
        while studio.worker_running(self.root) and time.monotonic()<end:time.sleep(0.1)
    def job(self):return self.call("jobs.start",project=self.p,type="inspect",files=[self.file])["job_id"]
    def state(self,job):return self.call("jobs.show",project=self.p,job=job)["state"]
    def done(self,job):
        end=time.monotonic()+60
        while self.state(job) in ("queued","running"):self.assertLess(time.monotonic(),end);time.sleep(0.1)
        return self.state(job)
    def broken(self):
        """This program with one file that this Python cannot read."""
        to=self.base/"copy";shutil.copytree(ROOT/"reverseforge",to/"reverseforge",ignore=shutil.ignore_patterns("__pycache__"));p=to/"reverseforge/filecare.py";p.write_text("import os\nx = = 1\n"+p.read_text(encoding="utf-8"),encoding="utf-8")
        return patch.object(studio,"__file__",str(to/"reverseforge/studio.py")),patch.object(needs,"__file__",str(to/"reverseforge/needs.py"))
    def test_a_start_that_fails_is_told_and_the_job_stays(self):
        job=self.job();a,b=self.broken()
        with a,b:
            r=studio.answer(self.s,json.dumps({"id":1,"method":"workers.start","params":{"project":self.p,"confirmed":True}}))["error"];self.assertEqual(r["code"],"system");self.assertRegex(r["message"],rf"could not start in Python {sys.version_info[0]}\.\d+\.\d+: SyntaxError in reverseforge/filecare.py, line 2");self.assertIn("op",r)
        start=self.call("workers.list")["projects"][0]["start"];self.assertEqual((start["state"],start["code"],start["executable"]),("failed",1,needs.worker_python()));self.assertIn("SyntaxError",start["log"]);self.assertNotIn(str(Path.home())+os.sep,start["log"])
        row,=self.call("jobs.list")["jobs"];self.assertEqual((row["job_id"],row["state"],row["worker_running"],row["attempt"]),(job,"queued",False,0));self.assertIn("filecare.py, line 2",row["worker_failed"])
        hit=[x for x in self.call("diagnostics.search",level="ERROR")["rows"] if x["e"]=="worker.start"];self.assertEqual([(x["p"],x["project"],x["op"],x["error"]["type"]) for x in hit],[("worker",self.p,r["op"],"WorkerFailed")]);self.assertEqual(hit[0]["data"]["code"],1)
        # The same job goes on once the program is right. Nothing is made again.
        self.assertEqual(self.call("workers.start",project=self.p)["status"],"started");self.assertEqual(self.done(job),"done");row,=self.call("jobs.list")["jobs"];self.assertEqual((row["job_id"],row["worker_failed"],row["attempt"]),(job,None,1))
        w=self.call("workers.list")["projects"][0];self.assertEqual((w["start"]["state"],w["start"]["python"],w["history"][0]["python"]),("started",sys.version.split()[0],sys.version.split()[0]))
    def test_an_environment_in_which_it_does_not_start_is_not_ready(self):
        d=self.base/"env";venv.create(d,symlinks=os.name!="nt");a,b=self.broken()
        with a,b:
            self.assertRaisesRegex(ValueError,"does not start in this environment",needs.use,d,authorized=True);self.assertIsNone(needs.chosen())
            r=self.call("tools.check",task="inspect");self.assertEqual((r["ok"],r["worker"]["ok"],r["worker"]["failed"][0]["line"]),(False,False,2));self.assertFalse(self.call("tools.list",again=True)["worker"]["ok"])
        self.assertTrue(self.call("tools.check",task="inspect")["ok"])
    def test_a_python_that_is_no_python(self):
        p=self.base/"none"/("python.exe" if os.name=="nt" else "python");r=needs.starts(str(p));self.assertEqual((r["ok"],r["python"]),(False,None));self.assertRegex(needs.why_not(r),"FileNotFoundError|NoAnswer")
        with patch.object(needs,"worker_python",lambda:str(p)):self.assertRaisesRegex(ValueError,"could not start in Python \\?",self.call,"workers.start",project=self.p)
    def test_a_worker_that_dies_after_it_came_up_is_no_start(self):
        """It held its lock for a moment, and the window said that it works."""
        root=self.root;real=studio.flow.here
        with patch.object(studio.flow,"here",lambda *a,**k:(_ for _ in ()).throw(RuntimeError("queue is broken"))),patch("builtins.print"):self.assertRaises(RuntimeError,studio.run_worker,root)
        s=studio.last_start(root);self.assertEqual((s["state"],s["why"]),("failed","RuntimeError: queue is broken"));self.assertFalse(studio.worker_running(root));self.assertIs(studio.flow.here,real)
        to=self.base/"copy";shutil.copytree(ROOT/"reverseforge",to/"reverseforge",ignore=shutil.ignore_patterns("__pycache__"));p=to/"reverseforge/studio.py";p.write_text(p.read_text(encoding="utf-8").replace("    root=projects._root(root);fd=projects.open_lock(_inside(root,LOCK)[1])\n    if not projects.take_lock(fd):print(\"Another","    root=projects._root(root);fd=projects.open_lock(_inside(root,LOCK)[1]);projects.take_lock(fd);time.sleep(0.5);raise RuntimeError('after the lock')\n    if not projects.take_lock(fd):print(\"Another",1),encoding="utf-8")
        with patch.object(studio,"__file__",str(p)),patch.object(needs,"__file__",str(to/"reverseforge/needs.py")):self.assertRaisesRegex(ValueError,"after the lock",self.call,"workers.start",project=self.p)
    @unittest.skipUnless(OTHER,"another Python")
    def test_the_case_of_the_owner(self):
        """An engine of this Python, and a worker in an environment of another one."""
        d=self.base/"home/venv-texturas";d.parent.mkdir(exist_ok=True);subprocess.run([OTHER,"-m","venv","--without-pip",str(d)],check=True,timeout=100);v=subprocess.run([str(needs._python(d)),"-c","import platform;print(platform.python_version())"],capture_output=True,text=True,timeout=60).stdout.strip()
        needs.use(d,authorized=True);self.assertEqual(needs.facts()["worker"],{**needs.starts(),"ok":True,"python":v});job=self.job();self.call("workers.start",project=self.p);self.assertEqual(self.done(job),"done");w=self.call("workers.list")["projects"][0];self.assertEqual((w["start"]["python"],w["history"][0]["python"]),(v,v));print(f"worker of Python {v}, engine of {sys.version.split()[0]}",file=sys.stderr)
if __name__=="__main__":unittest.main()
