"""v6.5.2: programs that ReverseForge gets, repairs, renews and takes away by itself. Small packages made here stand for the real ones."""
import contextlib
import hashlib
import io
import json
import os
import re
import tarfile
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest.mock import patch
from reverseforge import android_build,capabilities,modbuild,needs,studio,toolbox,worker

def packed(files,kind="zip"):
    b=io.BytesIO()
    if kind=="zip":
        with zipfile.ZipFile(b,"w",zipfile.ZIP_DEFLATED) as z:
            for n,v in files.items():i=zipfile.ZipInfo(n);i.external_attr=0o755<<16;z.writestr(i,v)
    else:
        with tarfile.open(fileobj=b,mode="w:gz") as t:
            for n,v in files.items():i=tarfile.TarInfo(n);i.size=len(v);i.mode=0o755;t.addfile(i,io.BytesIO(v))
    return b.getvalue()
class Net:
    """Answers with parts of the packages, like the real servers. cut: this many bytes of each answer arrive before the line breaks."""
    def __init__(self,test):self.files={};self.asked=[];self.cut=None;self.ranges=True;p=patch("urllib.request.urlopen",self.open);p.start();test.addCleanup(p.stop);p=patch.object(toolbox.time,"sleep",lambda s:None);p.start();test.addCleanup(p.stop)
    def open(self,q,timeout=None):
        url=q.full_url;at=int((re.fullmatch(r"bytes=(\d+)-",q.get_header("Range") or "") or [0,0])[1]) if self.ranges else 0;self.asked.append((url,at));data=self.files[url][at:];whole=len(data)
        if self.cut is not None:data=data[:self.cut]
        class Answer(io.BytesIO):status=206 if at else 200;geturl=lambda s:url;headers={"Content-Length":str(whole)}
        return Answer(data)

class Case(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.base=Path(t.name).resolve();self.home=self.base/"home";self.tools=self.home/"tools";self.tools.mkdir(parents=True)
        e=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.home),"REVERSEFORGE_MODELS":str(self.home/"models")});e.start();self.addCleanup(e.stop)
        for k in ("JAVA_HOME","GHIDRA_HOME","GHIDRA_INSTALL_DIR","DOTNET_ROOT","ANDROID_HOME","ANDROID_SDK_ROOT"):os.environ.pop(k,None)
        self.net=Net(self);self.recipes=patch.dict(toolbox.RECIPES);self.recipes.start();self.addCleanup(self.recipes.stop)
    def recipe(self,k,version,files=None,**more):
        """A small package with the real shape: the program file of the recipe and a bit more."""
        r=toolbox.RECIPES[k];top="" if not r["top"] else "any/";data=packed(files or {top+r["exe"]:b"#!"+version.encode(),top+"data/big.bin":os.urandom(3000)});url=f"https://example.invalid/{k}-{version}.zip";self.net.files[url]=data
        toolbox.RECIPES[k]={**r,"version":version,"folder":r["family"]+version,"get":(url,hashlib.sha256(data).hexdigest(),len(data),9000),"more":[],**more};return data
    def get(self,*ids,**k):self.log=[];toolbox.install(self.tools,ids,out=self.log.append,**k)
    def names(self):return sorted(p.name for p in self.tools.iterdir())

class RecipeTests(unittest.TestCase):
    def test_every_recipe_is_pinned_and_official(self):
        hosts={"github.com","services.gradle.org","builds.dotnet.microsoft.com","api.nuget.org"}
        for k,r in toolbox.RECIPES.items():
            for g in [r["get"],*r["more"]]:
                if g is None:self.assertEqual((k,os.name),("gcc","posix"));continue
                self.assertIn(g[0].split("/")[2],hosts);self.assertRegex(g[1],"^[0-9a-f]{64}$");self.assertIn(r["version"].split(".")[0],g[0]+r["page"]+k if k!="csc" else r["version"]);self.assertGreater(g[3],g[2]//2);self.assertLess(g[2],toolbox.CAP)
            self.assertTrue(r["folder"].startswith(r["family"]) and r["license"] and r["page"].startswith("https://"));self.assertLessEqual(set(r["needs"]),set(toolbox.RECIPES))
        self.assertEqual([k for k in toolbox.RECIPES if needs.PARTS[k]["how"]=="tools"],list(toolbox.MINE))
    def test_what_the_window_may_open(self):
        """Every official page of a tool is on the short list of the shell."""
        from reverseforge import registry
        t=(Path(__file__).parents[1]/"studio/src-tauri/src/main.rs").read_text(encoding="utf-8");sites=set(re.findall('"([^"]+)"',re.search(r"SITES: \[&str; \d+\] = \[(.*?)\];",t)[1]))
        self.assertLessEqual({x.split("/")[2] for x in (*(p["source"] for p in needs.PARTS.values()),*(r["source"] for r in registry.ROWS.values() if r["source"]),*(r["page"] for r in toolbox.RECIPES.values()))},sites)

class DownloadTests(Case):
    def test_an_interrupted_download_goes_on(self):
        self.recipe("cmake","5.0",{"any/"+toolbox.RECIPES["cmake"]["exe"]:os.urandom(5000)});self.net.cut=1000
        self.get("cmake");self.assertEqual([a for _,a in self.net.asked][:3],[0,1000,2000]);self.assertEqual(self.names(),["cmake-5.0"])
    def test_a_server_that_begins_again(self):
        data=self.recipe("cmake","5.0");part=toolbox._part(self.tools,toolbox.RECIPES["cmake"]["get"][1]);part.write_bytes(data[:100]);self.net.ranges=False;self.get("cmake");self.assertEqual(self.names(),["cmake-5.0"])
    def test_no_progress_ends_it_and_the_part_stays(self):
        data=self.recipe("cmake","5.0");part=toolbox._part(self.tools,toolbox.RECIPES["cmake"]["get"][1]);part.write_bytes(data[:100]);self.net.cut=0
        with self.assertRaisesRegex(ValueError,"goes on from it"):self.get("cmake")
        self.assertEqual(len(self.net.asked),3);self.assertEqual(part.read_bytes(),data[:100]);self.assertEqual(json.loads(self.log[-1][len(toolbox.STEP):])["stage"],"failed")
        self.assertEqual([p.name for p in toolbox.leftovers(self.tools)],[part.name]);self.net.cut=None;self.get("cmake");self.assertEqual(self.net.asked[-1][1],100);self.assertEqual(self.names(),["cmake-5.0"])
    def test_a_whole_answer_of_another_size_is_not_asked_again(self):
        self.recipe("cmake","5.0");self.net.files[toolbox.RECIPES["cmake"]["get"][0]]=b"<html>moved</html>"
        with self.assertRaisesRegex(ValueError,"SHA-256"):self.get("cmake")
        self.assertEqual(len(self.net.asked),1);self.assertEqual(self.names(),[]);self.assertEqual(toolbox.leftovers(self.tools),[])
    def test_a_wrong_file_is_never_unpacked(self):
        data=self.recipe("cmake","5.0");url=toolbox.RECIPES["cmake"]["get"][0]
        for wrong in (data[:-1]+b"?",data+b"?"):
            self.net.files[url]=wrong
            with self.assertRaisesRegex(ValueError,"pinned SHA-256"):self.get("cmake")
            self.assertEqual(self.names(),[])
    def test_only_https(self):
        with patch.object(Net,"open",lambda *a,**k:type("A",(io.BytesIO,),{"geturl":lambda s:"http://example.invalid/x"})(b"x")):
            p=patch("urllib.request.urlopen",self.net.open);p.start();self.addCleanup(p.stop)
            with self.assertRaisesRegex(ValueError,"left HTTPS"):toolbox.download("https://example.invalid/x","0"*64,self.tools/"x")
    def test_nothing_leaves_the_folder(self):
        for kind in ("zip","tar.gz"):
            data=packed({"any/../../../out.txt":b"x","any/bin/x":b"y"},"zip" if kind=="zip" else "tar");url="https://example.invalid/x."+kind;self.net.files[url]=data
            with contextlib.suppress(ValueError,OSError,tarfile.TarError):toolbox.put(self.tools,"x",url,hashlib.sha256(data).hexdigest(),len(data),top=False)
            self.assertFalse(any((d/"out.txt").exists() for d in (self.base,self.home,self.base.parent)))
    def test_stop(self):
        self.recipe("cmake","5.0");self.assertRaises(toolbox.Stopped,self.get,"cmake",stop=lambda:True);self.assertEqual([x for x in self.names() if not x.startswith(".get-")],[])

class ToolTests(Case):
    def test_steps_say_only_what_was_counted(self):
        now=[0.];out=[]
        with patch.object(toolbox.time,"monotonic",lambda:now[0]):
            say=toolbox.Teller("jadx","JADX",2,3,out.append)
            for i in range(21):say("download",i*500,20000);now[0]+=.5
            say("unpack");say("done")
        rows=[json.loads(x[len(toolbox.STEP):]) for x in out];self.assertEqual(len(rows),13);self.assertEqual((rows[0]["speed"],rows[0]["left"]),(None,None));last=rows[10];self.assertEqual((last["speed"],last["done"],last["left"],last["index"],last["of"]),(1000,10000,11,2,3));self.assertNotIn("done",rows[11])
        text,step,ended=toolbox.read_steps("hello\n"+"\n".join(out)+"\nRF_STEP {broken\nend\n");self.assertEqual((text,step["stage"],ended),("hello\nend\n","done",[{"tool":"jadx","name":"JADX","stage":"done"}]))
    def test_repair_renew_and_remove(self):
        self.recipe("jadx","1.0");self.get("jadx");old=toolbox.find(self.tools,"jadx");self.assertEqual(old.name,"jadx-1.0");(old/"data/big.bin").unlink();(old/"mine.txt").write_text("x")
        self.get("jadx");self.assertFalse((old/"data/big.bin").exists());self.get("jadx",again=True);self.assertTrue((old/"data/big.bin").exists());self.assertFalse((old/"mine.txt").exists())
        self.recipe("jadx","1.1");r=toolbox.installed(self.tools);self.assertEqual([(x["version"],x["old"],x["newest"]) for x in r],[("1.0",True,"1.1")]);self.assertEqual(toolbox.find(self.tools,"jadx"),old)  # still used until the new one is there
        self.get("jadx");self.assertEqual(self.names(),["jadx-1.1"]);r=toolbox.installed(self.tools)[0];self.assertEqual((r["old"],r["bytes"]),(False,sum(p.stat().st_size for p in (self.tools/"jadx-1.1").rglob("*") if p.is_file())))
        for bad in ("../home","jadx-1.1/bin","other","","."):self.assertRaises((ValueError,OSError),toolbox.remove,self.tools,bad)
        toolbox.remove(self.tools,"jadx-1.1");self.assertEqual(self.names(),[])
    def test_a_failed_repair_keeps_the_old_one(self):
        self.recipe("jadx","1.0");self.get("jadx");p=self.tools/"jadx-1.0";real=os.rename
        def rename(a,b):
            if Path(b).name=="jadx-1.0" and ".new-" in str(a):raise OSError("disk")
            return real(a,b)
        with patch.object(toolbox.os,"rename",rename):self.assertRaises(OSError,self.get,"jadx",again=True)
        self.assertTrue((p/toolbox.RECIPES["jadx"]["exe"]).is_file())
        def busy(a,b):raise PermissionError(13,"used")
        with patch.object(toolbox.os,"rename",busy),self.assertRaisesRegex(ValueError,"in use"):toolbox.remove(self.tools,"jadx-1.0")
        self.assertTrue((p/toolbox.RECIPES["jadx"]["exe"]).is_file());self.assertEqual(self.names(),["jadx-1.0"])
    def test_a_package_with_another_content(self):
        self.recipe("jadx","1.0",{"readme.txt":b"x"})
        with self.assertRaisesRegex(ValueError,"Unexpected content"):self.get("jadx")
        self.assertEqual(self.names(),[])
    def test_net_gets_the_classes_for_mods(self):
        """Seen with the real .NET 10 on 2026-12-29: it compiles, but a mod for Unity had nothing to be compiled against."""
        m=packed({"ref/netstandard2.1/netstandard.dll":b"MZ"});url="https://example.invalid/ref.nupkg";self.net.files[url]=m;exe=toolbox.RECIPES["csc"]["exe"]
        self.recipe("csc","10.0.1",{exe:b"x","sdk/10.0.1/Roslyn/bincore/csc.dll":b"x"},more=[(url,hashlib.sha256(m).hexdigest(),len(m),100,"packs/NETStandard.Library.Ref/2.1.0")]);self.get("csc")
        with patch.dict(os.environ,{"PATH":""}):
            c=modbuild.compiler();self.assertEqual((c["version"],c["base"].parts[-4:]),("10.0.1",("NETStandard.Library.Ref","2.1.0","ref","netstandard2.1")))
            # The .NET of the computer compiles, and what it lacks comes from this one.
            own=self.base/"dotnet";(own/"sdk/10.0.9/Roslyn/bincore").mkdir(parents=True);(own/"sdk/10.0.9/Roslyn/bincore/csc.dll").write_bytes(b"");(own/exe).write_bytes(b"");os.environ["DOTNET_ROOT"]=str(own);c=modbuild.compiler();self.assertEqual((c["version"],bool(c["base"])),("10.0.9",True))
        caps={"tools":["csc"],"packages":[],"gpus":[],"gpu_check":None,"python":"3.13","versions":{"dotnet":10,"dotnet_base":False}};p=needs.plan("dotnet-build",caps);self.assertEqual((p["parts"][0]["why"],p["steps"]),("without_base_classes",[{"do":"tools","parts":["csc"]}]))
    @unittest.skipIf(os.name=="nt","a script stands for GCC")
    def test_gcc_below_a_folder_with_a_space(self):
        """The real linker of GCC 16.2 cut the way to one of its files at the space, so no program could be built for a person like Ana Silva."""
        at=self.tools/"gcc-1";lib=at/"lib/gcc/x86_64-w64-mingw32/1";lib.mkdir(parents=True);(lib/"libgcc.a").write_bytes(b"");exe=at/toolbox.RECIPES["gcc"]["exe"];exe.parent.mkdir();exe.write_text("#!/bin/sh\necho '*endfile:'\necho 'a%{!shared:%:if-exists(default-manifest.o%s)} crtend.o%s'\n",encoding="ascii",newline="\n");exe.chmod(0o755)
        toolbox._finish("gcc",at,Path("/home/ana/tools/gcc-1"));self.assertFalse((lib/"specs").exists())
        toolbox._finish("gcc",at,Path("/home/Ana Silva/tools/gcc-1"));self.assertEqual((lib/"specs").read_text(encoding="utf-8"),"*endfile:\na%{!shared:default-manifest.o%s} crtend.o%s\n")
        exe.write_text("#!/bin/sh\nexit 1\n",encoding="ascii",newline="\n");self.assertRaisesRegex(ValueError,"GCC does not start",toolbox._finish,"gcc",at,Path("/home/Ana Silva/tools/gcc-1"))
    def test_the_start_file_of_ilspy(self):
        self.recipe("ilspycmd","1.0",{"tools/net10.0/any/ilspycmd.dll":b"x"});self.get("ilspycmd");p=toolbox.find(self.tools,"ilspycmd")/toolbox.RECIPES["ilspycmd"]["exe"];t=p.read_text();self.assertIn(toolbox.RECIPES["csc"]["folder"],t);self.assertNotIn(str(self.home),t)
        if os.name!="nt":self.assertTrue(os.access(p,os.X_OK))

class PlaceTests(Case):
    def jdk(self,at,version):
        p=Path(at);(p/"bin").mkdir(parents=True);exe=p/toolbox.RECIPES["java"]["exe"];exe.write_bytes(b"");exe.chmod(0o755);(p/"release").write_text(f'IMPLEMENTOR="x"\nJAVA_VERSION="{version}"\n');return p
    def test_which_java(self):
        a=self.jdk(self.base/"a","17.0.2");b=self.jdk(self.tools/toolbox.RECIPES["java"]["folder"],"25.0.5");self.assertEqual([toolbox.java_major(x) for x in (a,b,self.base)],[17,25,None])
        with patch.dict(os.environ,{"JAVA_HOME":str(a),"PATH":str(a/"bin")}):
            e=needs.worker_env();self.assertEqual(e["JAVA_HOME"],str(b));self.assertEqual(e["PATH"].split(os.pathsep)[0],str(b/"bin"))  # too old for Ghidra
            self.assertEqual(needs.gradle_java(e),a)  # and right for Gradle
            (self.base/"build").mkdir();v=android_build.environment(self.base/"build","sdk");self.assertEqual((v["JAVA_HOME"],v["PATH"].split(os.pathsep)[0]),(str(a),str(a/"bin")))
        new=self.jdk(self.base/"new","24.0.1")
        with patch.dict(os.environ,{"JAVA_HOME":str(new),"PATH":str(new/"bin")}):self.assertEqual(needs.worker_env()["JAVA_HOME"],str(new));self.assertEqual(needs.outside("java"),str(new))
        old=dict(tools=["java","ghidra"],packages=[],gpus=[],gpu_check=None,python="3.13",versions={"java":17});p=needs.plan("decompile",old);self.assertEqual((p["parts"][0]["why"],p["steps"]),("too_old_for_ghidra",[{"do":"tools","parts":["java"]}]))
    def test_the_programs_of_the_computer_come_first(self):
        self.recipe("jadx","1.0");self.get("jadx");own=self.base/"own";own.mkdir()
        with patch.dict(os.environ,{"PATH":str(own)}):e=needs.worker_env();self.assertEqual(e["PATH"].split(os.pathsep),[str(own),str(self.tools/"jadx-1.0/bin")])
    def test_a_program_is_shown_by_its_folder(self):
        g=self.base/"ghidra";(g/"support").mkdir(parents=True);self.assertRaisesRegex(ValueError,"analyzeHeadless.* is missing",needs.show,"ghidra",g,authorized=True);(g/toolbox.RECIPES["ghidra"]["exe"]).write_bytes(b"")
        self.assertRaises(ValueError,needs.show,"ghidra",g,authorized=False);self.assertRaises(ValueError,needs.show,"nvidia",g,authorized=True)
        self.assertEqual(needs.show("ghidra",g/"support",authorized=True)["folder"],str(g));self.assertEqual(needs.worker_env()["GHIDRA_HOME"],str(g))
        a=self.jdk(self.base/"a","17.0.2");self.assertRaisesRegex(ValueError,"This is Java 17",needs.show,"java",a,authorized=True);needs.show("jdk17",a,authorized=True);self.assertEqual(needs.gradle_java({}),a)
        needs.show("ghidra",None,authorized=True);self.assertEqual(needs.places(),{"jdk17":a});self.assertTrue((g/"support").is_dir());(self.home/needs.PLACES).write_text("[1");self.assertEqual(needs.places(),{})

class ManageTests(Case):
    CAPS={"tools":["java","jadx"],"packages":[],"gpus":[],"gpu_check":None,"python":"3.13","versions":{"java":25}}
    def test_choice_of_tools(self):
        p=needs.plan(None,self.CAPS,parts=["gradle","jadx"]);self.assertEqual((p["steps"],p["asked"]),([{"do":"tools","parts":["jdk17","gradle"]}],["gradle","jadx"]))
        q=needs.plan(None,self.CAPS,parts=["jadx"],again=True);self.assertEqual(q["steps"],[{"do":"tools","parts":["jadx"],"again":True}]);self.assertNotEqual(p["code"],q["code"]);self.assertIsNone(needs.plan(None,self.CAPS,parts=["jadx"])["code"])
        for a in (dict(parts=[]),dict(parts=["x"]),dict(parts=["jadx","jadx"]),dict(parts=["nvidia"],again=True),dict(parts=None)):self.assertRaises(ValueError,needs.plan,None,self.CAPS,**a)
        self.assertRaises(ValueError,needs.plan,"decompile",self.CAPS,parts=["jadx"])
    def test_install_and_check(self):
        self.recipe("cmake","5.0");state=lambda *a,**k:{**self.CAPS,"tools":["java"]+(["cmake"] if toolbox.find(self.tools,"cmake") else [])};log=[]
        with patch.object(needs,"facts",state),patch.object(needs,"starts",lambda *a:{"ok":True,"python":"3","failed":[]}),patch("reverseforge.registry.check",lambda k,c,authorized:{"ok":False,"version":None,"note":"broken"}):
            p=needs.plan(None,state(),parts=["cmake"]);r=needs.install(None,parts=["cmake"],approve=p["code"],authorized=True,log=log.append);self.assertEqual(r["status"],"failed");self.assertIn("failed  CMake broken",log)
            r=needs.installed();self.assertEqual([(x["id"],x["version"]) for x in r["rows"]],[("cmake","5.0")]);self.assertEqual(r["bytes"],r["rows"][0]["bytes"])
            self.assertRaisesRegex(ValueError,"not something",needs.remove_plan,["jadx"],state());p=needs.remove_plan(["cmake"],state());self.assertRaisesRegex(ValueError,"not approved",needs.remove,["cmake"],approve="x",authorized=True)
            self.assertEqual(needs.remove(["cmake"],approve=p["code"],authorized=True,log=log.append)["status"],"removed");self.assertEqual(self.names(),[])
    def test_what_removing_a_tool_stops(self):
        self.recipe("java","25.9");self.recipe("jadx","1.0");self.get("java","jadx")
        with patch.dict(os.environ,{"PATH":""}):p=needs.remove_plan(["java"],self.CAPS)
        self.assertEqual((p["stops"],p["needed_by"],p["rows"][0]["outside"]),(["android-read"],["JADX"],None))
    def test_models_and_unfinished_downloads(self):
        from reverseforge import upscale
        (self.home/"models").mkdir();m=upscale.MODELS["x4plus"];f=self.home/"models"/m["file"];f.write_bytes(b"");os.truncate(f,m["size"]);(self.tools/(".get-"+"a"*16)).write_bytes(b"123");(self.tools/".get-mine").write_bytes(b"1");(self.home/"models/mine.pth").write_bytes(b"1")
        self.assertEqual([(x["id"],x["bytes"]) for x in needs.installed()["rows"]],[("x4plus",m["size"]),("downloads",3)])
        with patch.object(needs,"facts",lambda *a:self.CAPS):p=needs.remove_plan(["x4plus","downloads"],self.CAPS);needs.remove(["x4plus","downloads"],approve=p["code"],authorized=True,log=lambda m:None)
        self.assertEqual((self.names(),[x.name for x in (self.home/"models").iterdir()]),([".get-mine"],["mine.pth"]))
    def test_the_python_of_the_engine_stays(self):
        import venv
        venv.create(self.home/"venv");self.assertEqual([x["id"] for x in needs.installed()["rows"]],["venv"])
        with patch.object(needs,"engine_python",lambda:str(needs._python(self.home/"venv"))):self.assertRaisesRegex(ValueError,"itself runs",needs.remove_plan,["venv"],self.CAPS)
        with patch.object(needs,"facts",lambda *a:self.CAPS):p=needs.remove_plan(["venv"],self.CAPS);self.assertEqual(needs.remove(["venv"],approve=p["code"],authorized=True,log=lambda m:None)["status"],"removed")
        self.assertFalse((self.home/"venv").exists());self.assertEqual(needs.worker_python(),needs.engine_python())
    def test_in_the_window(self):
        s=studio.Service();self.addCleanup(s.close)
        def ask(m,**p):return studio.answer(s,json.dumps({"id":1,"method":m,"params":p}))
        self.assertEqual(ask("setup.stop",confirmed=True)["result"]["status"],"not_running");self.assertEqual(ask("tools.installed")["result"]["rows"],[])
        out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(studio._setup(lambda log:self.stop(log)),77)
        (self.home/"setup.log").write_text(out.getvalue(),encoding="utf-8");r=ask("setup.status")["result"];self.assertEqual((r["result"],r["step"]["tool"],r["running"]),("stopped","jadx",False));self.assertNotIn("RF_STEP",r["log"]);self.assertFalse((self.home/needs.STOP).exists())
        (self.home/"setup.log").write_text(out.getvalue().split("Stopped.")[0],encoding="utf-8");self.assertEqual(ask("setup.status")["result"]["result"],"interrupted")
        self.recipe("jadx","1.0");self.get("jadx");p=ask("tools.remove-plan",ids=["jadx"])["result"]
        with patch.object(studio.Service,"_tools_free",side_effect=ValueError("A job is running on this computer")):self.assertIn("A job is running",ask("tools.remove",ids=["jadx"],approve=p["code"],confirmed=True)["error"]["message"])
        self.assertTrue(toolbox.find(self.tools,"jadx"))
    def stop(self,log):toolbox.Teller("jadx","JADX",out=log)("download",1,2);raise toolbox.Stopped()

if __name__=="__main__":unittest.main()
