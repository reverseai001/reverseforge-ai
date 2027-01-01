"""v3.4.0: what a task needs, what is there, and getting only the rest. Nothing is downloaded here."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
import venv
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
from reverseforge import __version__,needs,studio,upscale,worker
RTX={"name":"NVIDIA GeForce RTX 5070","compute_capability":"12.0"}

def caps(*have,gpu=False):
    tools={"java","jdk17","ghidra","x2plus","x4plus","texconv","jadx","ilspycmd","gcc","cl","cmake","gradle"};return {"tools":[x for x in have if x in tools],"packages":[x for x in have if x not in tools],"gpus":[RTX] if gpu else [],"gpu_check":None,"python":"3.11.9","engine":__version__,"worker":{"ok":True,"python":"3.11.9","failed":[]}}

class Case(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.home=Path(t.name).resolve()/"home";e=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.home),"REVERSEFORGE_MODELS":str(self.home/"models")});e.start();self.addCleanup(e.stop)
        for k in ("ANDROID_HOME","ANDROID_SDK_ROOT"):os.environ.pop(k,None)
    def env(self,name="venv-texturas",version="3.11.9",**packages):
        """The records of an environment, without a real Python."""
        d=self.home/name;p=needs._python(d);p.parent.mkdir(parents=True);p.write_bytes(b"");(d/"pyvenv.cfg").write_text(f"home = x\nversion = {version}\n");site=d/("Lib/site-packages" if os.name=="nt" else "lib/python3.11/site-packages");site.mkdir(parents=True)
        for k,v in packages.items():i=site/f"{k}-{v}.dist-info";i.mkdir();(i/"METADATA").write_text(f"Metadata-Version: 2.1\nName: {k}\nVersion: {v}\n")
        return d
    OWN=dict(torch="2.9.1+cu128",torchvision="0.24.1+cu128",numpy="2.2.6",spandrel="0.4.1",pillow="11.0.0")

class PlanTests(Case):
    def test_every_job_type_is_covered(self):
        cases=[("inspect",{}),("outline",{}),("map",{}),("source",{}),("decompile",{}),("compile",{}),("android-build",{}),("package-study",{}),("package-change",{}),("package-graphics",{"change":True}),("texture-2x",{}),("texture-set",{"backend":"realesrgan","bc7":0}),("texture-set",{"bc7":1}),("texture-set",{"bc7":0}),("texture-upscale",{"backend":"lanczos","format":"png"}),("texture-upscale",{"backend":"lanczos","format":"bc7","encoder":"etcpak"}),("texture-upscale",{"backend":"realesrgan","format":"png","model":"x4plus"})];self.assertEqual({t for t,_ in cases},{k for k,v in worker.TYPES.items() if v.__module__=="reverseforge.worker"})
        for t,p in cases:
            full={"encoder":"etcpak","format":"png","model":"x4plus","device":"gpu","scale":2,"backend":"lanczos",**p};n=worker.TYPES[t].needs(full,[{"size":1,"path":"a.jar"}]);task=needs.for_job(t,p,n["tools"]);have={x for g in needs.TASKS[task]["need"] for x in g}
            with self.subTest(t,**p):self.assertLessEqual({*n["tools"],*n["packages"]},have)
    def test_known_parts_and_versions_of_the_project(self):
        used={x for t in needs.TASKS.values() for g in (*t["need"],t["extra"],t.get("without",())) for x in g}|{"nvidia","cl"};self.assertEqual(used,set(needs.PARTS))
        pins={w.split(";")[0] for v in tomllib.loads((HERE.parent/"pyproject.toml").read_text(encoding="utf-8"))["project"]["optional-dependencies"].values() for w in v}
        for p in needs.PARTS.values():
            self.assertTrue(p["source"].startswith("https://"));self.assertLessEqual(set(p.get("pin","").split()),pins)
        s=importlib.util.spec_from_file_location("sw",HERE.parent/"scripts/setup-worker.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
        self.assertEqual((m.JDK[3],m.GHIDRA[3]),(needs.PARTS["java"]["download"],needs.PARTS["ghidra"]["download"]));self.assertEqual({k:v[1]*needs.GIB for k,v in m.TORCH.items()},needs.PARTS["torch"]["disk"])
    def test_only_what_is_missing(self):
        p=needs.plan("inspect",caps());self.assertTrue(p["ready"]);self.assertEqual((p["steps"],p["code"]),([],None))
        p=needs.plan("decompile",caps("java","pillow"));self.assertEqual((p["missing"],p["steps"]),(["ghidra"],[{"do":"tools","parts":["ghidra"]}]));self.assertEqual(p["download_bytes"],569712708)
        p=needs.plan("texture-ai",caps("pillow","numpy","torch","spandrel",gpu=True),found={"torch":"2.9.1+cu128"});self.assertEqual(p["steps"],[{"do":"models","parts":["pbrify-v4"]}]);self.assertEqual(p["download_bytes"],140345646)
        p=needs.plan("texture-ai",caps(gpu=True),found={});self.assertEqual(p["steps"],[{"do":"setup","tools":False,"python":True,"upscale":"gpu"}]);self.assertGreater(p["download_bytes"],3*10**9);self.assertGreater(p["space_needed_bytes"],14*needs.GIB);self.assertEqual({x["id"] for x in p["without"]},{"cuda-toolkit","comfyui","chainner"});self.assertEqual(p["lighter"],"texture")
        c=needs.plan("texture-ai",caps(gpu=True),found={},device="cpu");self.assertLess(c["download_bytes"],10**9);self.assertNotEqual(c["code"],p["code"]);self.assertNotIn("nvidia",[r["id"] for r in c["parts"]])
        p=needs.plan("texture-ai",caps(),device="gpu",found={});self.assertIsNone(p["code"]);self.assertEqual(p["download_bytes"],0)  # 3 GB for a card that is not there
        p=needs.plan("dotnet",caps());self.assertEqual(p["steps"],[{"do":"tools","parts":["csc","ilspycmd"]}])  # with the .NET that it runs on
        p=needs.plan("android-build",caps("jdk17","gradle"));self.assertIsNone(p["code"]);self.assertEqual(p["steps"][0]["do"],"own");self.assertIsNone(p["parts"][1]["download_bytes"])
        for a in (("rm -rf",caps()),("texture",caps(),"tpu")):self.assertRaises(ValueError,needs.plan,a[0],a[1],device=a[2] if len(a)>2 else None)
    def test_a_build_that_does_not_fit_the_card(self):
        have=caps("pillow","numpy","torch","spandrel","x4plus",gpu=True)
        for v,why in (("2.8.0+cpu","cpu_build"),("2.6.0+cu126","too_old_for_gpu"),("2.9.1+cu128",None),("2.9.1",None)):
            r=next(x for x in needs.plan("texture-ai",have,found={"torch":v})["parts"] if x["id"]=="torch");self.assertEqual((r["why"],r["present"],r["version"]),(why,why is None,v))
        self.assertTrue(needs.plan("texture-ai",have,device="cpu",found={"torch":"2.8.0+cpu"})["ready"])

class EnvironmentTests(Case):
    def test_an_environment_with_pytorch_is_offered_before_another_download(self):
        self.env(**self.OWN);self.env("old",version="3.9.1",**self.OWN);self.env("cpu",**{**self.OWN,"torch":"2.9.1+cpu"});(self.home/"models").mkdir();r=needs.environments();self.assertEqual([(e["name"],e["too_old"],e["in_use"]) for e in r],[("cpu",False,False),("old",True,False),("venv-texturas",False,False)]);self.assertEqual(r[2]["packages"]["torch"],"2.9.1+cu128")
        p=needs.plan("texture-ai",caps(gpu=True));self.assertEqual([e["name"] for e in p["reuse"]],["venv-texturas"]);self.assertEqual(len(needs.plan("texture-ai",caps(gpu=True),device="cpu")["reuse"]),2);self.assertEqual(needs.plan("texture",caps("pillow","numpy"))["reuse"],[])
    def test_packages_of_the_python_that_made_the_environment(self):
        """The owner's venv-texturas: made with --system-site-packages, and PyTorch is in the Python that made it."""
        base=self.home.parent/"Python311";sub="Lib/site-packages" if os.name=="nt" else "lib/python3.11/site-packages";site=base/sub;site.mkdir(parents=True)
        def record(at,**p):
            for k,v in p.items():i=at/f"{k}-{v}.dist-info";i.mkdir();(i/"METADATA").write_text(f"Metadata-Version: 2.1\nName: {k}\nVersion: {v}\n")
        record(site,torch="2.9.1+cu128",torchvision="0.24.1+cu128",numpy="2.1.0",pillow="12.0.0");home=base if os.name=="nt" else base/"bin"
        d=self.env(numpy="2.2.6",spandrel="0.4.1")
        for on,want in (("false",{"numpy":"2.2.6","spandrel":"0.4.1"}),("true",{"numpy":"2.2.6","spandrel":"0.4.1","torch":"2.9.1+cu128","torchvision":"0.24.1+cu128","pillow":"12.0.0"})):
            (d/"pyvenv.cfg").write_text(f"home = {home}\ninclude-system-site-packages = {on}\nversion = 3.11.9\n")
            with patch.dict(os.environ,{"APPDATA":str(self.home/"none")}),patch.object(Path,"home",lambda:self.home/"none"):
                e=needs.environments()[0];self.assertEqual((e["packages"],e["python"],e["too_old"]),(want,"3.11.9",False));self.assertEqual([x["name"] for x in needs.plan("texture-ai",caps(gpu=True))["reuse"]],["venv-texturas"] if on=="true" else [])
        # The installation itself can be chosen too, and says that it lacks something.
        p=base/("python.exe" if os.name=="nt" else "bin/python3");p.parent.mkdir(exist_ok=True);p.write_bytes(b"")
        if os.name=="nt":(base/"python311.dll").write_bytes(b"");(base/"python3.dll").write_bytes(b"")
        with patch.object(needs,"_installed",lambda:[base]):r=needs.environments();self.assertEqual([(x["name"],x["python"]) for x in r],[("venv-texturas","3.11.9"),("Python311","3.11")]);self.assertEqual([x["name"] for x in needs.plan("texture-ai",caps(gpu=True))["reuse"]],["venv-texturas"])
    def test_an_environment_that_would_lose_something_is_not_offered(self):
        self.env(**{k:v for k,v in self.OWN.items() if k!="pillow"});self.assertEqual(needs.plan("texture-ai",caps("pillow","numpy",gpu=True))["reuse"],[])
    def test_a_real_environment_that_inherits(self):
        d=self.home/"small";venv.create(d,system_site_packages=True);want=json.loads(subprocess.run([str(needs._python(d)),"-c","import importlib.metadata as m,json\nr={}\nfor d in m.distributions():r.setdefault((d.metadata['Name'] or '').lower(),d.version)\nprint(json.dumps(r))"],capture_output=True,text=True,check=True).stdout);have=needs.versions(d);self.assertEqual(have,{k:want.get(k) for k in have});self.assertEqual(set(have),{k for k in want if k in {"torch","torchvision","spandrel","numpy","capstone","pillow","etcpak"}})
    def test_a_folder_inside_and_a_folder_without_python(self):
        d=self.home/"small";venv.create(d);self.assertEqual(needs.use(needs._python(d).parent,authorized=True)["environment"],str(d));self.assertRaisesRegex(ValueError,"no Python environment",needs.use,self.home.parent,authorized=True)
    def test_a_chosen_environment_is_not_changed(self):
        d=self.env(**self.OWN);good={**caps("pillow","numpy","torch","spandrel",gpu=True),"gpu_check":{"usable":True,"status":"usable","reason":"ok"}}
        self.assertRaises(ValueError,needs.use,d,authorized=False);self.assertRaises(ValueError,needs.use,self.home/"none",authorized=True)
        with patch.object(needs,"facts",lambda probe,python:{**good,"gpu_check":{"usable":False,"reason":"no kernel"}}),self.assertRaisesRegex(ValueError,"no kernel"):needs.use(d,authorized=True)
        self.assertIsNone(needs.chosen());seen=[]
        with patch.object(needs,"facts",lambda probe,python:seen.append((probe,python)) or good):r=needs.use(d,authorized=True)
        self.assertEqual((r["gpu"],seen),("usable",[(True,str(needs._python(d)))]));self.assertEqual(needs.worker_python(),str(needs._python(d)))
        p=needs.plan("texture-bc7",caps("pillow","numpy"));self.assertEqual((p["steps"][0]["do"],p["code"]),("own",None));self.assertIn("etcpak==0.9.15",p["steps"][0]["command"]);self.assertEqual(p["steps"][0]["command"].split('"')[1],str(needs._python(d)))
        p=needs.plan("texture-ai",good);self.assertEqual([s["do"] for s in p["steps"]],["models"]);p=needs.plan("decompile",good);self.assertEqual(p["steps"],[{"do":"tools","parts":["java","ghidra"]}])
        needs.use(None,authorized=True);self.assertIsNone(needs.chosen());(self.home/needs.CHOICE).write_text("[1");self.assertIsNone(needs.chosen())
    def test_a_real_environment(self):
        d=self.home/"small";venv.create(d);r=needs.use(d,authorized=True);self.assertEqual(r["packages"],{});self.assertEqual(needs.facts()["packages"],[]);self.assertFalse(needs.check("texture",needs.facts())["ok"])
        # A package that is there but broken: found is not the same as working.
        site=needs._site(d);(site/"numpy").mkdir(parents=True);(site/"numpy/__init__.py").write_text("raise RuntimeError('half installed')")
        f=needs.facts();self.assertIn("numpy",f["packages"]);x={p["id"]:p for p in needs.check("texture",f)["parts"]};self.assertFalse(x["numpy"]["ok"]);self.assertIn("half installed",x["numpy"]["note"])

class StudioTests(Case):
    """The window keeps its own Python, and the work is done by the chosen one."""
    def setUp(self):
        super().setUp();self.home.mkdir();self.s=studio.Service();self.addCleanup(self.s.close)
    def card(self,python,**more):
        return {**caps("pillow","numpy","torch","spandrel","x4plus",gpu=True),"cpus":12,"ram_bytes":32*needs.GIB,"disk_free_bytes":200*needs.GIB,"os":"windows",**more}
    def test_gpu_test_and_plan_use_the_chosen_environment(self):
        d=self.env(**self.OWN);good={"usable":True,"status":"usable","reason":"ok","probe":{"total_bytes":12*needs.GIB}};asked=[]
        def facts(probe=False,python=None):
            python=python or needs.worker_python();asked.append((python==str(needs._python(d)),probe))
            if python==str(needs._python(d)):return self.card(python,gpu_check=good if probe else None)
            return {**self.card(python,gpu_check={"usable":False,"status":"no_torch","reason":"x","probe":{}} if probe else None),"packages":["numpy","pillow"]}
        with patch.object(needs,"facts",facts):
            self.assertEqual(self.s.tools(probe=True)["gpu_check"]["status"],"no_torch");self.assertEqual(self.s.tools_environments()["own"],True)
            self.s.tools_use(str(d));self.assertEqual(self.s.tools()["gpu_check"]["status"],"usable");self.assertEqual(self.s.tools_environments()["own"],False)
            self.assertEqual(self.s.tools(again=True)["gpu_check"]["status"],"usable");self.assertEqual(asked[-1],(True,False))  # another look keeps the result of this Python on this card
            self.s.tools_use(None);self.assertIsNone(self.s.tools()["gpu_check"])
    def test_the_plan_of_a_job_tests_the_card_by_itself(self):
        from reverseforge import artifacts,projects
        root=self.home/"p";projects.init(root,"p","P",authorized=True);from_=self.home/"a.png"
        from PIL import Image
        Image.new("RGB",(64,64)).save(root/"inputs/a.png");f=artifacts.add(root,"inputs/a.png",authorized=True,origin="test")["id"];pid=self.s.project_open(str(root))["id"];seen=[]
        def facts(probe=False,python=None):seen.append(probe);return self.card("",gpu_check={"usable":True,"status":"usable","reason":"ok","probe":{"total_bytes":12*needs.GIB}} if probe else None)
        with patch.object(needs,"facts",facts):r=self.s.job_plan(pid,"texture-upscale",[f],{"class":"color","backend":"realesrgan","device":"gpu","scale":2})
        self.assertEqual((r["this_computer"],seen),({"fits":True,"reasons":[]},[False,True]))
    def test_the_worker_tests_the_card_and_goes_on_with_another_python(self):
        """Before, a worker of the Studio never tested the card, so a job for it waited forever."""
        from reverseforge import projects
        root=self.home/"p";projects.init(root,"p","P",authorized=True);(root/"private").mkdir(exist_ok=True);got=[];now=["one"]
        def here(r,**k):got.append(k);self.assertFalse(k["until"]());now[0]="two";self.assertTrue(k["until"]());return {}
        for torch in (True,False):
            now[0]="one";started=[]
            with patch.object(studio.flow,"here",here),patch.object(needs,"worker_python",lambda:now[0]),patch.object(studio,"start_worker",lambda r:started.append(studio.worker_running(r))),patch.object(studio.importlib.util,"find_spec",lambda n:torch or None),contextlib.redirect_stdout(io.StringIO()):self.assertEqual(studio.run_worker(root),0)
            self.assertEqual((got[-1]["probe"],started),(torch,[False]))
    def test_the_worker_knows_the_python_of_the_engine(self):
        """In the chosen environment, sys.executable is that environment. Going back to the engine was not noticed."""
        d=self.home/"small";venv.create(d);code="from reverseforge import needs;a=needs.worker_python();needs.use(None,authorized=True);print(a);print(needs.worker_python())"
        needs.use(d,authorized=True);a,b=needs._run(needs.worker_python(),["-c",code]).decode().split("\n")[:2];self.assertEqual((a.strip(),b.strip()),(str(needs._python(d)),sys.executable))
    def test_a_worker_ends_between_two_jobs(self):
        from reverseforge import projects
        root=self.home/"p";projects.init(root,"p","P",authorized=True);r=worker.work(root,location="local",authorized=True,idle_seconds=600,until=lambda:True);self.assertEqual((r["ended"],r["jobs"]),("changed",[]))

class InstallTests(Case):
    def ready(self,data=b"model"):
        m={k:{**v,"size":len(data),"sha256":hashlib.sha256(data).hexdigest()} for k,v in upscale.MODELS.items()}
        class Answer(io.BytesIO):geturl=lambda s:"https://example.invalid/x"
        asked=[];o=patch("urllib.request.urlopen",lambda u,**k:asked.append(u) or Answer(data));return patch.dict(upscale.MODELS,m),o,asked
    def test_only_the_model_that_is_missing(self):
        a,b,asked=self.ready();state=lambda *x,**k:caps("pillow","numpy","torch","spandrel",*upscale.found());good={"pillow":[True,""],"numpy":[True,""],"torch":[True,""],"spandrel":[True,""]}
        with a,b,patch.object(needs,"facts",state),patch.object(needs,"_run",lambda *x,**k:("RF_CHECK"+json.dumps(good)).encode()):
            p=needs.plan("texture-ai",state());self.assertRaisesRegex(ValueError,"authorization",needs.install,"texture-ai",approve=p["code"],authorized=False)
            for bad in ("x",needs.plan("decompile",state())["code"]):self.assertRaisesRegex(ValueError,"not approved",needs.install,"texture-ai",approve=bad,authorized=True)
            with patch.object(needs.shutil,"disk_usage",lambda p:type("D",(),{"free":10})()),self.assertRaisesRegex(ValueError,"Not enough free disk"):needs.install("texture-ai",approve=p["code"],authorized=True)
            self.assertEqual(asked,[]);log=[];r=needs.install("texture-ai",approve=p["code"],authorized=True,log=log.append);self.assertEqual(r["status"],"ready",r);self.assertEqual(len(asked),1);self.assertEqual([x.name for x in (self.home/"models").iterdir()],["4x-PBRify_UpscalerV4.pth"])
            self.assertEqual(needs.install("texture-ai",approve="",authorized=True)["status"],"already_there");self.assertEqual(len(asked),1)
            (self.home/"models/4x-PBRify_UpscalerV4.pth").write_bytes(b"mudel");self.assertFalse(needs.check("texture-ai",state())["ok"])
    def test_the_setup_gets_only_its_part_and_a_failure_is_told(self):
        ran=[]
        class Done:
            code=0;pid=0
            def __init__(self,cmd,**k):ran.append((cmd,k["env"].get("REVERSEFORGE_STEPS")));self.returncode=self.code
            def poll(self):return self.code
        with patch.object(needs,"facts",lambda *a:caps()),patch.object(needs.subprocess,"Popen",Done):
            with patch.object(needs,"_run",lambda *a,**k:b"RF_CHECK{}"),patch.object(needs,"starts",lambda *a:{"ok":True,"python":"3","failed":[]}):p=needs.plan("texture",caps());r=needs.install("texture",approve=p["code"],authorized=True,log=lambda m:None);self.assertEqual(ran[0],([*needs.setup_command(p["steps"][0]),"--authorized"],"1"));self.assertIn("--no-ghidra",ran[0][0]);self.assertEqual(r["status"],"failed")
            Done.code=1
            with self.assertRaisesRegex(ValueError,"setup failed"):needs.install("texture",approve=p["code"],authorized=True)
        # Java and Gradle come from here, the Android SDK from the person.
        with patch.object(needs,"facts",lambda *a:caps("jdk17","gradle")):p=needs.plan("android-build",caps("jdk17","gradle"));self.assertIsNone(p["code"]);self.assertRaisesRegex(ValueError,"official pages",needs.install,"android-build",approve="x",authorized=True)
    def test_setup_script_without_python(self):
        def run(*a):return subprocess.run([sys.executable,str(needs.SETUP),"--into",str(self.home/"new"),*a],capture_output=True,text=True)
        r=run("--no-python");self.assertEqual(r.returncode,0,r.stderr);self.assertIn("ghidra",r.stdout);self.assertNotIn("Python environment",r.stdout);self.assertFalse(self.home.exists())
        for a in (("--no-python","--no-ghidra"),("--no-python","--upscale","cpu")):self.assertEqual(run(*a).returncode,1)
    def test_from_the_studio_in_a_separate_process(self):
        self.home.mkdir();s=studio.Service();self.addCleanup(s.close)
        def ask(m,**p):return studio.answer(s,json.dumps({"id":1,"method":m,"params":p}))
        p=ask("tools.plan",task="texture-ai",device="cpu");self.assertIn("result",p,p);p=p["result"];self.assertEqual(ask("tools.install",task="texture-ai",device="cpu",approve=p["code"] or "x")["error"]["code"],"needs_confirmation");self.assertIn("not approved",ask("tools.install",task="texture-ai",device="cpu",approve="x",confirmed=True)["error"]["message"])
        code="import sys;from pathlib import Path;from reverseforge import studio,needs;needs.SETUP=Path(sys.argv[1]);raise SystemExit(studio.main(sys.argv[2:]))"
        script=self.home/"s.py";script.write_text("print('setup ran');raise SystemExit(4)");e={**os.environ,"PYTHONPATH":str(HERE.parent)}
        r=subprocess.run([sys.executable,"-c",code,str(script),"--install",json.dumps({"task":"texture-ai","device":"cpu","parts":None,"again":False}),p["code"]],env=e,capture_output=True,text=True,timeout=120);self.assertEqual(r.returncode,1);self.assertIn("The setup failed",r.stdout);self.assertRegex(r.stdout,r"SETUP_ENDED 1\s*$")
    def test_commands(self):
        r=subprocess.run([sys.executable,"-m","reverseforge.cli","tools-needs","inspect"],cwd=HERE.parent,capture_output=True,text=True);self.assertEqual((r.returncode,json.loads(r.stdout)["ready"]),(0,True))
        r=subprocess.run([sys.executable,"-m","reverseforge.cli","tools-environments"],cwd=HERE.parent,capture_output=True,text=True);self.assertEqual(json.loads(r.stdout),{"environments":[]})
        r=subprocess.run([sys.executable,"-m","reverseforge.cli","tools-use","--default"],cwd=HERE.parent,capture_output=True,text=True);self.assertEqual(r.returncode,2);self.assertFalse(self.home.exists())

if __name__=="__main__":unittest.main()
