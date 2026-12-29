"""v4.5.0: programs read into the index, tools that fit the wish, a search for every agent, and work without a manual search.
Programs here are built byte by byte, or by a compiler of this computer. No tool for source code is needed: a stand-in writes the files."""
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import test_v311
import test_v360
import test_v400
from reverseforge import choice,diagnostics,flow,jobs,knowledge,mcp_server,modsearch,net,outline,projects,research,workshop
from reverseforge.dotnet_metadata import NotManaged
from test_v22 import managed
from test_v24 import DEX,dex
from test_v30 import Studio
from test_v330 import OK
from test_v360 import png
from webfake import PAGES,answers

def java(name,base="java/lang/Object",*,methods=(),calls=(),texts=()):
    """A class file with signatures and a pool, but no code."""
    pool=[];at={}
    def add(k,raw):
        if (k,raw) not in at:pool.append(bytes([k])+raw);at[k,raw]=len(pool)
        return at[k,raw]
    word=lambda s:add(1,struct.pack(">H",len(s.encode()))+s.encode());klass=lambda s:add(7,struct.pack(">H",word(s)));me,up=klass(name),klass(base);rows=b"".join(struct.pack(">4H",1,word(n),word(d),0) for n,d in methods)
    for c,m,d in calls:add(10,struct.pack(">HH",klass(c),add(12,struct.pack(">HH",word(m),word(d)))))
    for t in texts:add(8,struct.pack(">H",word(t)))
    return b"\xca\xfe\xba\xbe"+struct.pack(">HHH",0,52,len(pool)+1)+b"".join(pool)+struct.pack(">5H",0x21,me,up,0,0)+struct.pack(">H",len(methods))+rows+struct.pack(">H",0)
JAR={"demo/Player.class":java("demo/Player","demo/Actor",methods=[("jump","(ILjava/lang/String;)Z")],calls=[("demo/World","gravity","()F"),("java/util/List","add","(Ljava/lang/Object;)Z")],texts=["Player jumped"]),"demo/Actor.class":java("demo/Actor"),"demo/World.class":java("demo/World",methods=[("gravity","()F")]),"fabric.mod.json":b"{}"}
def jar(p,files=JAR):
    with zipfile.ZipFile(p,"w") as z:
        z.writestr("META-INF/MANIFEST.MF","Manifest-Version: 1.0\n")
        for n,raw in files.items():z.writestr(n,raw)
    return p
def native(texts=()):
    """A PE with an import table and an export table. It is no program that can run."""
    b=bytearray(0x800);b[:2]=b"MZ";struct.pack_into("<I",b,60,128);b[128:132]=b"PE\0\0";struct.pack_into("<HH",b,132,0x8664,1);struct.pack_into("<H",b,148,240);struct.pack_into("<H",b,152,0x20b);struct.pack_into("<I",b,152+108,16);struct.pack_into("<IIII",b,152+112,0x600,40,0x400,40)
    struct.pack_into("<8sIIII",b,152+240,b".rdata",0x600,0x200,0x600,0x200)
    def put(at,raw):b[at:at+len(raw)]=raw
    struct.pack_into("<5I",b,0x400,0x440,0,0,0x480,0x440);put(0x480,b"d3d11.dll\0");struct.pack_into("<3Q",b,0x440,0x4a0,1<<63|7,0);put(0x4a2,b"D3D11CreateDevice\0")
    struct.pack_into("<10I",b,0x600,0,0,0,0,1,1,1,0,0x640,0);struct.pack_into("<I",b,0x640,0x660);put(0x660,b"StartGame\0");put(0x700,b"\0".join(t.encode() for t in texts)+b"\0");return bytes(b)
def rows(r):return {x["name"]:x for x in r["rows"]}
def facts(r):return {x["fact"]:x["value"] for x in r["facts"]}

class Reading(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name).resolve()
    def put(self,name,raw):p=self.root/name;p.write_bytes(raw);return p
    def test_java(self):
        r=outline.read(jar(self.root/"mod.jar"));x=rows(r)["demo.Player"];self.assertEqual(set(rows(r)),{"demo.Player","demo.Actor","demo.World"});self.assertEqual((r["unread"],r["left_out"]),(0,0))
        self.assertIn("public class demo.Player : demo.Actor",x["pseudo_c"]);self.assertIn("method public boolean jump(int, java.lang.String)",x["pseudo_c"]);self.assertIn('"Player jumped"',x["pseudo_c"]);self.assertEqual(x["uses"],["demo.Actor","demo.World"]);self.assertEqual(x["outside"],["java.util.List.add"]);self.assertEqual(facts(r)["declarations"],["fabric.mod.json"])
    def test_a_damaged_class_is_counted(self):
        r=outline.read(jar(self.root/"mod.jar",{**JAR,"demo/Bad.class":b"\xca\xfe\xba\xbe\0\0\0\x34\0\x09\x07"}));self.assertEqual((len(r["rows"]),r["unread"]),(3,1))
    def test_dex(self):
        r=outline.read(self.put("classes.dex",DEX));self.assertEqual(set(rows(r)),{"org.example.app.Main","org.example.app.a"});self.assertIn(": android.app.Activity",rows(r)["org.example.app.Main"]["pseudo_c"])
    def test_dotnet(self):
        r=outline.read(self.put("a.dll",managed([("Plugin",1,"BepInEx.BaseUnityPlugin",[]),("Tool",0,"Plugin",[])])));self.assertEqual(set(rows(r)),{"Plugin","Tool"});self.assertIn("public class Plugin : BepInEx.BaseUnityPlugin",rows(r)["Plugin"]["pseudo_c"]);self.assertEqual(facts(r)["dependencies"],["BepInEx 5.4.22.0"])
    def test_instructions_of_dotnet(self):
        """ldarg.0, ldstr, call, a table of jumps, a two byte instruction, ldfld, ret."""
        n=outline.Net.__new__(outline.Net);code=b"\x02\x72\5\0\0\x70\x28\7\0\0\x0a\x45\2\0\0\0"+bytes(8)+b"\xfe\x06\3\0\0\6\x7b\1\0\0\4\x2a";n.raw=code;n.code=lambda rva:(0,len(code))
        self.assertEqual(list(n.body(1)),[("text",5),("call",0x0a000007),("call",0x06000003),("field",0x04000001)]);n.raw=code[:-6];self.assertRaises(ValueError,list,n.body(1))
        n.code=lambda rva:(0,len(code)-3);n.raw=code;self.assertRaises(ValueError,list,n.body(1))
    def test_native(self):
        r=outline.read(self.put("game.exe",native(["Shadow quality is low"])));f=facts(r);self.assertEqual((r["rows"],f["dependencies"],f["imports from d3d11.dll"],f["exports"]),([],["d3d11.dll"],["D3D11CreateDevice","#7"],["StartGame"]));self.assertIn("Shadow quality is low",f["texts"])
    @unittest.skipUnless(sys.platform=="linux","ELF")
    def test_a_program_of_this_computer(self):
        f=facts(outline.read(Path("/bin/ls").resolve()));self.assertTrue(any(x.startswith("libc.") for x in f["dependencies"]));self.assertGreater(len(f["texts"]),20)
    @unittest.skipUnless(shutil.which("javac"),"Java compiler")
    def test_against_a_real_compiler(self):
        shutil.copy(HERE.parent/"examples/java/ForgeFixture.java",self.root);subprocess.run([shutil.which("javac"),"-d",str(self.root),str(self.root/"ForgeFixture.java")],check=True,capture_output=True);r=outline.read(jar(self.root/"f.jar",{"ForgeFixture.class":(self.root/"ForgeFixture.class").read_bytes()}))
        x=rows(r)["ForgeFixture"];self.assertIn("method public static int bonus(int)",x["pseudo_c"]);self.assertEqual(x["outside"],["java.lang.Math.max","java.lang.Object.<init>"])
    def test_damaged_files_fail_cleanly(self):
        import random
        rng=random.Random(4);seen=0;start=time.monotonic()
        for name,raw in (("a.dll",managed([("Plugin",1,"BepInEx.BaseUnityPlugin",[]),("Tool",0,"Plugin",[])])),("b.dex",DEX),("c.exe",native(["Shadow quality"]))):
            for i in range(400):
                d=bytearray(raw)
                for _ in range(rng.choice((1,3,12))):d[rng.randrange(8,len(d))]=rng.randrange(256)
                p=self.put(name,bytes(d[:rng.randrange(64,len(d))] if i%7==0 else d))
                try:outline.read(p);seen+=1
                except ValueError:pass  # NotManaged is one too
        self.assertGreater(seen,100);self.assertLess(time.monotonic()-start,60);self.assertTrue(issubclass(NotManaged,ValueError))
    def test_what_is_no_program(self):
        self.assertRaisesRegex(ValueError,"no program",outline.read,self.put("a.txt",b"hello"));self.assertRaises(ValueError,outline.read,self.root)

def writes(files,**more):
    """Stands in for ILSpy or JADX: it writes what they would write into the folder that they are given."""
    def run(command,timeout=30):
        at=Path(command[command.index("-o" if command[0]=="ilspycmd" else "-d")+1]);at=at/"sources" if command[0]=="jadx" else at
        for n,t in files.items():p=at/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(t,encoding="utf-8",newline="\n")
        return {"status":"ok","tool":command[0],"tool_version":"1.0","stdout":"","stderr":"","truncated":False,**more}
    return run
CODE={"demo/Player.java":"/* loaded from: /home/someone/mod.jar */\npackage demo;\npublic class Player extends Actor {\n  boolean jump(int force) { return World.gravity() < force; }\n}\n","demo/World.java":"package demo;\npublic class World { static float gravity() { return 9.8f; } }\n"}
class Sources(unittest.TestCase):
    setUp=Reading.setUp;put=Reading.put
    def go(self,p,files=CODE,**more):
        out=self.root/"out";shutil.rmtree(out,True);shutil.rmtree(self.root/"w",True);out.mkdir()
        with patch.object(outline.shutil,"which",return_value="x"),patch("reverseforge.analysis.run_tool",writes(files,**more)):r=outline.source(p,out,self.root/"w",seconds=30)
        return r,{x["name"]:x for x in map(json.loads,(out/"functions.jsonl").read_text(encoding="utf-8").splitlines())}
    def test_code_and_who_uses_whom(self):
        r,x=self.go(jar(self.root/"mod.jar"));self.assertEqual((r["classes"],r["tool"]),(2,"jadx"));self.assertIn("World.gravity()",x["demo.Player"]["pseudo_c"]);self.assertEqual(x["demo.Player"]["uses"],["demo.World"]);self.assertFalse((self.root/"w").exists())
        self.assertNotIn("someone",json.dumps(x));self.assertEqual(sorted(zipfile.ZipFile(self.root/"out/source.zip").namelist()),sorted(CODE));self.assertEqual(json.loads((self.root/"out/code-run.json").read_text())["without_source"],1)
    def test_no_code_is_an_error(self):
        with self.assertRaisesRegex(ValueError,"wrote no source code. it broke"):self.go(jar(self.root/"mod.jar"),{},stderr="it broke")
        with self.assertRaisesRegex(ValueError,"did not finish"):self.go(jar(self.root/"mod.jar"),status="timeout")
        with self.assertRaisesRegex(ValueError,"Ghidra for native"):self.go(self.put("g.exe",native()))
    def test_a_missing_tool_is_named(self):
        with patch.object(outline.shutil,"which",return_value=None),self.assertRaisesRegex(ValueError,"jadx is not installed"):outline.source(jar(self.root/"mod.jar"),self.root,self.root/"w",seconds=30)
    def test_the_tool_follows_the_file(self):self.assertEqual([outline.tool_for(n) for n in ("A.DLL","x.exe","m.jar","a.apk","c.dex","a.so","b.txt")],["ilspycmd"]*2+["jadx"]*3+[None]*2)

class Index(Studio):
    def setUp(self):
        super().setUp();self.pid=self.project();self.p=self.root/"demo";away=self.root/"away";away.mkdir();self.jar=self.file(self.pid,"mod.jar",jar(away/"x.jar").read_bytes());self.exe=self.file(self.pid,"game.exe",native(["Shadow quality is low"]))
    def job(self,kind,*files,work=True):
        r=jobs.Queue(self.p).submit(jobs.describe(self.p,kind,list(files),mode="local"))
        if work:self.done=flow.here(self.p,authorized=True,keep_free=0,log=lambda _:None)
        return r["job_id"]
    def search(self,text,**kw):return self.ok("knowledge.search",project=self.pid,text=text,**kw)
    def test_a_finished_job_is_in_the_index(self):
        self.job("outline",self.jar);self.assertEqual(self.done["status"],"ok");o=self.ok("knowledge.overview",project=self.pid);self.assertEqual([(r["name"],r["kind"],r["entries"]["function"]) for r in o["runs"]],[("mod.jar","outline",3)]);self.assertEqual(o["waiting"],[])
        r=self.search("gravity");self.assertEqual({(x["name"],x["kind"]) for x in r["results"]},{("demo.World","class"),("demo.Player","class")});player=next(x for x in r["results"] if x["name"]=="demo.Player");e=self.ok("knowledge.show",project=self.pid,id=player["id"])
        self.assertEqual(e["kind"],"class");self.assertEqual({x["name"] for x in e["calls"]},{"demo.Actor","demo.World","java.util.List.add"});world=next(x["id"] for x in e["calls"] if x["name"]=="demo.World");self.assertEqual([x["name"] for x in self.ok("knowledge.show",project=self.pid,id=world)["callers"]],["demo.Player"])
        self.assertEqual(self.search("jump",kind="function")["total"],0);self.assertEqual(self.search("jump",kind="class")["total"],1)
    def test_many_files_and_many_programs(self):
        self.job("outline",self.jar,self.exe);r=self.search("quality");self.assertEqual([(x["program"],x["kind"]) for x in r["results"]],[("game.exe","fact")]);self.assertEqual(r["programs"],2);self.assertIn("Shadow quality",r["results"][0]["line"])
        self.assertEqual(self.search("d3d11")["results"][0]["program"],"game.exe");x=self.search("gravity")["results"][0];self.assertEqual(self.ok("knowledge.show",project=self.pid,id=x["id"],binary=x["binary"])["name"],x["name"]);self.assertIn("Several",self.bad("invalid","knowledge.show",project=self.pid,id=x["id"]))
        self.assertEqual(self.search("jumped",binary=x["binary"])["total"],1)
    def test_one_bad_file_does_not_cost_the_others(self):
        bad=self.file(self.pid,"nota.txt",b"hello");self.job("outline",bad,self.jar);self.assertEqual(self.done["status"],"ok");self.assertEqual(self.search("gravity")["total"],2)
        self.job("outline",self.file(self.pid,"n2.txt",b"hi"));self.assertEqual(self.done["status"],"failed")
    def test_what_is_not_there_is_offered_again(self):
        hooks=sys.excepthook,threading.excepthook;diagnostics.begin("engine")
        def back():diagnostics.end();sys.excepthook,threading.excepthook=hooks
        self.addCleanup(back)
        with patch.object(knowledge,"add",side_effect=ValueError("The index is locked")):self.job("outline",self.jar);self.assertEqual(self.done["status"],"ok");self.assertIn("locked",self.ok("knowledge.gather",True,project=self.pid)["problems"][0]["problem"])
        self.assertEqual([x["name"] for x in self.ok("knowledge.overview",project=self.pid)["waiting"]],["mod.jar"]);self.assertEqual(len(self.ok("knowledge.gather",True,project=self.pid)["added"]),1);self.assertEqual(self.ok("knowledge.gather",True,project=self.pid)["added"],[]);self.assertEqual(self.search("gravity")["total"],2)
        self.assertIn("The index is locked",[r["error"]["text"] for r in diagnostics.search(level="WARNING")["rows"] if r["e"]=="index"])
    def test_code_is_shown_before_an_outline(self):
        out=self.p/"runs/code";out.mkdir(parents=True)
        with patch.object(outline.shutil,"which",return_value="x"),patch("reverseforge.analysis.run_tool",writes(CODE)):outline.source(self.p/"inputs/mod.jar",out,self.root/"w",seconds=30)
        knowledge.add(self.p,out,authorized=True);self.job("outline",self.jar);r=self.search("force",kind="class");self.assertEqual([x["name"] for x in r["results"]],["demo.Player"]);self.assertEqual(self.ok("knowledge.overview",project=self.pid)["status"],"ok");self.assertEqual(knowledge.overview(self.p,verify=True)["status"],"ok")
        k=knowledge.pack(self.p,authorized=True,ids=[r["results"][0]["id"]],depth=1);self.assertIn("jump(int force)",(self.p/k["packet"]).read_text(encoding="utf-8") if "packet" in k else json.dumps(k),k)
    def test_the_tool_of_a_source_job(self):
        a=self.file(self.pid,"a.dll",managed([("P",1,None,[])]))
        for f,t in ((a,"dotnet"),(self.jar,"android-read")):self.assertEqual(self.ok("jobs.plan",project=self.pid,type="source",files=[f])["task"],t)
        self.assertIn(".dll",self.bad("invalid","jobs.plan",project=self.pid,type="source",files=[self.jar,a]))

class Agents(unittest.TestCase):
    setUp,bring,only,rpc,ask,queue,work=(getattr(test_v360.Data,n) for n in ("setUp","bring","only","rpc","ask","queue","work"))
    def test_agents_search_every_program(self):
        a=self.bring("mod.jar",jar(self.base/"x.jar").read_bytes());b=self.bring("game.exe",native(["Shadow of a demo"]));self.queue("outline",[a,b]);self.work();self.g.allow(self.root,authorized=True);self.only()
        r=self.ask("search",text="demo");self.assertEqual({x["program"] for x in r["results"]},{"mod.jar","game.exe"});x=self.ask("search",text="jumped")["results"][0];self.assertEqual(self.ask("show",ident=x["id"],binary=x["binary"])["kind"],"class")

REQUEST=net.request
class Research(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.root=Path(t.name).resolve()/"lab";projects.init(self.root,"lab","Lab",authorized=True);self.web=[]
        p=patch.object(net,"request",answers(self.web));p.start();self.addCleanup(p.stop)
    def look(self,kind="projects",text="il2cpp dumper",**kw):return research.look(self.root,kind,text,allow_network=True,**kw)
    def test_every_kind(self):
        for kind,ids in (("projects",["github:ana/dumper"]),("issues",["issue:ana/dumper#3"]),("packages",["nuget:Lib.Harmony","npm:@a/frida","maven:org.ow2.asm:asm","crates:goblin","pypi:lief"]),("docs",["learn:/en-us/windows/win32/present"]),("answers",["stackoverflow:5","reverseengineering:5"])):
            r=self.look(kind,"lief");self.assertEqual(([x["id"] for x in r["results"]],r["status"],r["kept"]),(ids,"ok",False),kind)
            for x in r["results"]:self.assertTrue(x["url"].startswith("https://"));self.assertIn(x["terms"],research.RANK)
        self.assertEqual({x["source"]:x["terms"] for x in self.look("packages","lief")["results"]},{"nuget":"unknown","npm":"weak","maven":"unknown","crates":"unknown","pypi":"open"});self.assertEqual([x["id"] for x in self.look("packages","harmony",place="nuget")["results"]],["nuget:Lib.Harmony"])
    def test_the_same_question_is_sent_once(self):
        self.look();n=len(self.web);a=self.look(text="IL2CPP  dumper",by="agent");self.assertEqual((len(self.web),a["kept"],a["by"]),(n,True,"person"));self.look(again=True);self.assertEqual(len(self.web),n+1);self.look(page=2);self.assertEqual(len(self.web),n+2)
        with ThreadPoolExecutor(6) as pool:list(pool.map(lambda _:self.look(text="new words"),range(6)))
        self.assertEqual(len(self.web),n+3);self.assertEqual(research.history(self.root)["total"],3);self.assertEqual(research.clear(self.root,authorized=True)["removed"],3);self.assertEqual(research.history(self.root)["total"],0);self.assertRaises(ValueError,research.look,self.root,"projects","il2cpp")
        with patch.object(research.time,"time",return_value=time.time()+30*86400):self.look();self.look()
        self.assertEqual(len(self.web),n+4)  # the second time finds the first one still fresh
    def test_a_service_that_asks_for_a_pause_gets_it(self):
        with patch.dict(PAGES,{"2.3/search":net.Answer(400,{},b'{"error_id":502,"error_message":"too many requests from this IP, more requests available in 893 seconds","error_name":"throttle_violation"}'),"search/repositories":net.Answer(403,{"X-RateLimit-Remaining":"0","X-RateLimit-Reset":str(int(time.time())+90)},b"{}")}):
            r=self.look("answers");self.assertEqual((r["status"],[s["status"] for s in r["sources"]],r["sources"][0]["wait"]),("failed",["paused"]*2,893));n=len(self.web);self.assertEqual(self.look("answers","other words")["status"],"failed");self.assertEqual(len(self.web),n)  # nothing is sent during a pause
            self.assertRaisesRegex(ValueError,"limits requests now",research.read,self.root,"reverseengineering:5",allow_network=True);self.assertLessEqual(self.look()["sources"][0]["wait"],90)
        self.assertEqual(research.history(self.root)["total"],0)
    def test_one_failure_does_not_hide_the_others(self):
        with patch.dict(PAGES,{"/-/v1/search":net.Answer(500,{},b""),"solrsearch":{"odd":1}}):r=self.look("packages","lief");self.assertEqual((r["status"],{s["source"] for s in r["sources"] if s["status"]=="failed"}),("partial",{"npm","maven"}));self.assertEqual(len(r["results"]),3)
        with patch.object(research.time,"time",return_value=time.time()+700):self.assertEqual(self.look("packages","lief")["status"],"ok")  # asked again soon
    def test_what_never_leaves(self):
        for bad in ("mail ana@example.com",r"C:\Users\ana\game crash","token ghp_"+"a"*36,"","x"*201):
            with self.subTest(bad[:20]),self.assertRaises(ValueError):self.look(text=bad)
        self.assertEqual(self.web,[]);self.assertRaises(ValueError,self.look,"docs",place="npm");self.assertRaises(ValueError,self.look,"mods")
        with self.assertRaisesRegex(ValueError,"not on the list"):REQUEST("GET","https://evil.test/a",origins=research.HOSTS)
    def test_reading(self):
        r=research.read(self.root,"github:ana/dumper",max_chars=1000,allow_network=True);self.assertEqual((r["license"],r["terms"],r["archived"],r["next_offset"]),("MIT","open",True,1000));n=len(self.web);self.assertEqual(len(research.read(self.root,"github:ana/dumper",offset=9000)["text"]),9);self.assertEqual(len(self.web),n)
        t=research.read(self.root,"stackoverflow:5",allow_network=True)["text"];self.assertIn("Use `Present`",t);self.assertIn("a  b",t);self.assertNotIn("bad()",t);self.assertIn("accepted",t);self.assertIn("Shows",research.read(self.root,"learn:/en-us/windows/win32/present",allow_network=True)["text"])
        for bad in ("nexus:7","github:../../x","learn:/en-us/../api","file:/etc/passwd","https://evil.test","npm:../x"):
            with self.subTest(bad),self.assertRaises(ValueError):research.read(self.root,bad,allow_network=True)
        self.assertRaisesRegex(ValueError,"HTTP 404",research.read,self.root,"github:no/repo",allow_network=True)
    def test_licenses(self):
        for name,t in {"MIT":"open","MIT/Apache-2.0":"open","GPL-3.0 OR MIT":"open","MIT AND GPL-3.0-only":"strong","LGPL-2.1-or-later":"weak","AGPL-3.0":"strong","CC BY-SA 4.0":"strong","CC-BY-NC-4.0":"limited","LicenseRef-Polyform-Shield-1.0.0":"limited","All rights reserved":"unknown","":"unknown",None:"unknown","Apache License, Version 2.0":"open"}.items():
            with self.subTest(name):self.assertEqual(research.terms(name),t)
        self.assertEqual(research.may("GPL-3.0"),{"depend":"same","study":"yes","change":"same","share":"same"})
    def test_mods_say_which_game_they_mean(self):
        sites=[{"provider":"nexus","status":"ok","games":[{"id":"valheim","name":"Valheim","mods":1}],"match":"valheim"},{"provider":"thunderstore","status":"ok","games":[{"id":"a","name":"A"},{"id":"b","name":"B"}],"match":None},{"provider":"modrinth","status":"ok","games":[],"match":None}];row={"provider":"nexus","id":"7","title":"HUD","url":"https://www.nexusmods.com/valheim/mods/7","author":"ana","summary":"s","version":"1","license":None,"updated":1700000000,"downloads":3,"likes":1,"game_versions":[]}
        with patch.object(modsearch,"games",return_value={"sources":sites}),patch.object(modsearch,"search",return_value={"results":[row],"sources":[{"provider":"nexus","status":"ok","count":1,"total":1}]}) as s:r=self.look("mods","hud",game="Valheim")
        self.assertEqual(s.call_args[0][0]["sources"],{"nexus":"valheim"});self.assertEqual([(x["source"],x["status"]) for x in r["sources"]],[("thunderstore","unclear_game"),("modrinth","no_game"),("nexus","ok")]);self.assertEqual(r["results"][0]["updated"],"2023-11-14")

class Asking(test_v311.Case):
    """An agent searches: the person allows it, or let it do so before, and all agents share the answers."""
    def setUp(self):
        super().setUp()  # the server of the agents is another process, so what it finds has to be there already
        with patch.object(net,"request",answers([])):research.look(self.root,"projects","il2cpp dumper",allow_network=True)
    def seen(self,p):return [x for x in self.log(p) if "answers" in x][-1]
    FIND='FIND {"kind":"projects","text":"il2cpp dumper"}'
    def test_it_asks_first(self):
        for who in ("claude","codex"):
            for more in ({},{"reader":True},{"mode":"chat"}):
                with self.subTest(who,**more):
                    c=self.chat(who,**more);asked=[];self.say(c,self.FIND);e,_,s=self.follow(c,lambda q:asked.append(q) or {"allow":True});self.assertEqual([(q["what"],q["once"]) for q in asked],[("web",False)]);self.assertIn("il2cpp dumper",asked[0]["detail"]["input"]);self.assertIn("github:ana/dumper",self.seen(who)["answers"]["research"])
    def test_it_can_be_left_alone_or_off(self):
        for who in ("claude","codex"):
            c=self.chat(who,web="auto");asked=[];self.say(c,self.FIND);self.follow(c,lambda q:asked.append(q) or {"allow":False});self.assertEqual(asked,[]);self.assertIn("github:ana/dumper",self.seen(who)["answers"]["research"])
            c=self.chat(who,web="off");self.say(c,'DATA {"research":{"kind":"projects","text":"il2cpp dumper"}}');self.follow(c);r=self.seen(who);self.assertNotIn("research",r["tools"]);self.assertIn("has not allowed",r["answers"]["research"])
        told=[x["text"] for x in self.log("claude") if "text" in x];self.assertIn("research finds mods",told[0]);self.assertNotIn("research finds mods",told[-1])

class Choice(Studio):
    """Tools chosen by rules: the words of the wish, the kind of each file, the engine, what this computer has, what is known already."""
    def setUp(self):super().setUp();self.pid=self.project();self.p=self.root/"demo"
    CAPS={"engine":None,"tools":{"ilspycmd":"x"},"packages":{},"ram_bytes":2**36,"disk_free_bytes":2**40,"gpu_check":None,"gpus":[]}
    def look(self,goal,caps=False,**kw):
        from reverseforge import __version__
        r=choice.look(self.p,goal,caps={**self.CAPS,"engine":__version__} if caps else None,**kw);return r,{t["job"]:t for t in r["tools"]}
    def test_the_words_name_the_areas(self):
        self.assertEqual(set(choice.WORDS),set(workshop.AREAS))
        for text,want in {"Quero corrigir o crash do menu":{"bugs","interface"},"TEXTURAS melhores em 4K":{"textures","graphics"},"Atualizar para a versão nova":{"compatibility"},"faster loading, fix stutter":{"bugs","performance"},"entender o formato dos saves":{"reverse"},"oi":set(),"escreva um guia":set(),"armário, portanto luvas":set(),"o código fonte da porta":{"reverse"}}.items():
            with self.subTest(text):self.assertEqual(set(choice.areas(text)),want)
    def test_files_and_wish_decide(self):
        own=self.file(self.pid,"Assembly-CSharp.dll",managed([("P",1,None,[])]));lib=self.file(self.pid,"UnityEngine.UI.dll",managed([("Q",1,None,[])]));exe=self.file(self.pid,"game.exe",native(["x"]));self.file(self.pid,"parede.png",png(16,8))
        r,t=self.look("Mudar a velocidade do personagem",caps=True);self.assertEqual((t["source"]["files"],t["source"]["on"],t["source"]["left_out"],t["source"]["status"]),([own],True,1,"ready"));self.assertNotIn(lib,t["outline"]["files"]);self.assertIn(exe,t["outline"]["files"]);self.assertNotIn("texture-upscale",t)
        self.assertIn({"what":"area","area":"gameplay","word":"velocidade"},t["source"]["why"]);self.assertEqual((t["decompile"]["status"],t["decompile"]["on"],t["decompile"]["task"]),("missing",False,"decompile"));self.assertTrue(t["decompile"]["reasons"])
        r,t=self.look("texturas melhores");self.assertEqual((t["texture-upscale"]["params"]["class"],t["texture-upscale"]["on"]),("color",True));self.assertNotIn("source",t);self.assertEqual(self.look("texturas",files=[lib])[1]["outline"]["files"],[lib])  # what the person names is taken
        self.assertRaises(ValueError,choice.look,self.p,"x",files=["A-"+"0"*16]);self.assertEqual(self.ok("tools.choose",project=self.pid,goal="velocidade")["areas"],[{"area":"gameplay","word":"velocidade"}])
    def test_what_is_known_is_not_done_again(self):
        jar_=self.file(self.pid,"mod.jar",jar(self.root/"x.jar").read_bytes());i=jobs.Queue(self.p).submit(jobs.describe(self.p,"outline",[jar_],mode="local"))["job_id"];self.assertEqual(self.look("entender o mod")[1]["outline"]["status"],"queued");flow.here(self.p,authorized=True,keep_free=0,log=lambda _:None)
        t=self.look("entender o mod")[1]["outline"];self.assertEqual((t["status"],t["task_id"],t["on"]),("done",i,False))
    def test_what_another_program_does_becomes_a_search(self):
        f=lambda names,engines,goal,loaders=():[(x["why"],x["find"]["text"]) for x in choice._others(names,engines,loaders,set(choice.areas(goal)))]
        self.assertEqual(f(["a_Data/il2cpp_data/Metadata/global-metadata.dat"],{("unity","il2cpp-candidate")},"mudar a velocidade"),[("il2cpp","il2cpp dumper"),("no_loader","unity mod loader")]);self.assertEqual(f(["x.pak"],set(),"texturas"),[]);self.assertEqual(f(["x.pak"],{("unreal","packaged")},"texturas"),[("unreal_pak","unreal engine pak unpack")]);self.assertEqual(f([],{("unity","mono-candidate")},"velocidade",{"BepInEx"}),[])
    def test_agents_ask_with_a_wish(self):
        self.file(self.pid,"Assembly-CSharp.dll",managed([("P",1,None,[])]));g=mcp_server.Grants(self.root/"g");g.allow(self.p,data=True,authorized=True);r=mcp_server.TOOLS["state"]["call"](g,project="demo",goal="corrigir um bug");self.assertEqual([x["type"] for x in r["jobs"]],["inspect","outline","source"]);self.assertIn("bugs",r["jobs"][2]["why"]);self.assertLess(len(json.dumps(r)),1500)

class Direct(test_v400.Work):
    """From a wish to work without a search by the person, and a plan that is carried out in order."""
    def finish(self,w,most=60):
        end=time.monotonic()+most
        while (c:=self.shown(w)["carry"]) and c["state"]=="running":self.assertLess(time.monotonic(),end,c);time.sleep(0.05)
        return c
    def works(self,ok=True):self.s.workshop.worker=lambda root:flow.here(root,authorized=True,keep_free=0,log=lambda _:None) if ok else None
    def test_only_a_wish(self):
        w=self.w("create",kind="new",fields={"goal":"Quero corrigir o menu do jogo","way":"direct","files":self.bring()});self.assertEqual((w["name"],w["way"],w["web"]),("Quero corrigir o menu do jogo","direct","ask"));v=self.look(w["id"],network=True)
        self.assertEqual((v["state"],v["areas"],[(s["name"],s["state"]) for s in v["steps"]],self.asked,v["advice"]["why"]),("planned",["bugs","interface"],[("analysis","done"),("plan","done")],[],"direct"));p=v["plan"]
        self.assertEqual((p["choice"],p["template"],[s.get("type") or s["kind"] for s in p["steps"]][:3],[s["template"] for s in p["steps"] if s["kind"]=="template"]),("original","bepinex",["inspect","outline","source"],["bepinex"]));self.assertEqual([x["why"] for x in v["analysis"]["others"]],[])
        v=self.w("update",work=w["id"],fields={"goal":"texturas melhores"});self.assertEqual((v["areas"],v["plan"]),([],None));self.assertEqual(self.look(w["id"])["areas"],["textures"])
    def test_a_plan_is_carried_out_in_order(self):
        self.works();self.script("claude","Wrote note0.txt and note1.txt.");self.script("codex",OK);self.allow("claude")
        w=self.new(files=self.bring("Jogo.exe","mod/main.lua"),agents={"build":"claude","review":"codex"},mode="autonomous",goal="WRITE a HUD",way="direct");p=self.look(w)["plan"];self.assertEqual([s.get("type") or s["kind"] for s in p["steps"] if s["on"]],["inspect","outline","team"])
        self.w("approve",work=w,plan=p["plan_id"],steps=[s["id"] for s in p["steps"] if s["on"]]);r=self.w("carry",work=w);self.assertEqual((r["status"],r["provider"]),("needs_consent","codex"));self.assertEqual(self.shown(w)["runs"],[]);self.allow("codex")
        self.assertEqual(self.w("carry",work=w),{"status":"started"});c=self.finish(w);self.assertEqual(c["state"],"done",c);v=self.shown(w);self.assertEqual([(r["kind"],r["state"]) for r in v["runs"][:2]],[("job","done")]*2);t=v["runs"][2]["team"];self.assertEqual(self.wait(t)["state"],"ready")
        goal=self.texts("claude")[0];self.assertIn("Done before you started",goal);self.assertIn('"did": "outline"',goal);self.assertIn("Nothing was searched before",goal);self.assertEqual(self.call("teams.show",project=self.p,team=t)["team"]["web"],"ask")
        n=len(self.log("claude"));self.w("carry",work=w);self.assertEqual(self.finish(w)["state"],"done");self.assertEqual((len(self.shown(w)["runs"]),len(self.log("claude"))),(3,n))  # nothing twice
    def test_it_stops_waits_and_says_when_it_was_cut_off(self):
        self.works(False);w=self.new(files=self.bring("Jogo.exe"),way="direct");p=self.look(w)["plan"];self.w("approve",work=w,plan=p["plan_id"],steps=["s1"]);self.assertEqual(self.w("carry",work=w),{"status":"started"});end=time.monotonic()+20
        while not self.shown(w)["carry"].get("waits"):self.assertLess(time.monotonic(),end);time.sleep(0.05)
        self.assertEqual(self.w("carry",work=w),{"status":"running"});self.assertRaisesRegex(ValueError,"being carried out",self.w,"update",work=w,fields={"goal":"x"});self.assertRaisesRegex(ValueError,"being carried out",self.w,"plan",work=w,choice="original");self.w("halt",work=w);self.assertEqual(self.finish(w)["state"],"stopped")
        self.w("carry",work=w);self.s.workshop.close();end=time.monotonic()+20
        while self.s.workshop.carried:self.assertLess(time.monotonic(),end);time.sleep(0.05)
        self.assertEqual(self.shown(w)["carry"]["state"],"interrupted");self.s.workshop.closing=False;self.works();self.w("carry",work=w);self.assertEqual(self.finish(w)["state"],"done");self.assertEqual([r["state"] for r in self.shown(w)["runs"]],["done"])
    def test_no_worker_is_told(self):
        self.works(False);w=self.new(files=self.bring("Jogo.exe"),way="direct");p=self.look(w)["plan"];self.w("approve",work=w,plan=p["plan_id"],steps=["s1"])
        with patch.object(workshop,"PATIENCE",0):self.w("carry",work=w);c=self.finish(w)
        self.assertEqual(c["state"],"failed");self.assertIn("no worker takes them",c["note"])
    def test_own_results_join_the_decision(self):
        with patch.object(net,"request",answers([])):r=research.look(self.root,"projects","il2cpp dumper",allow_network=True)
        w=self.new(way="manual");v=self.look(w,network=False);self.assertEqual((v["state"],v["advice"]["why"]),("advised","not_searched"));self.w("include",work=w,search=r["search"],result="github:ana/dumper");self.assertEqual(self.w("include",work=w,search=r["search"],result="github:ana/dumper"),{"status":"unchanged"});f=self.shown(w)["research"]["found"][0];self.assertEqual((f["title"],f["allowed"],f["game_version"]),("dumper","open",None))
        self.assertEqual(self.w("plan",work=w,choice="adapt",uses=["github:ana/dumper"])["uses"],["github:ana/dumper"]);self.assertRaisesRegex(ValueError,"Search again",self.w,"include",work=w,search="0"*24,result="github:ana/dumper")
    def test_searches_are_kept_and_programs_are_found_too(self):
        g=self.game/"Jogo_Data/il2cpp_data/Metadata/global-metadata.dat";g.parent.mkdir(parents=True);g.write_bytes(b"x");(self.game/"GameAssembly.dll").write_bytes(test_v400.pe(seed=9))
        with patch.object(net,"request",answers([])):w=self.new(files=self.bring("Jogo.exe","GameAssembly.dll","UnityPlayer.dll","Jogo_Data/il2cpp_data/Metadata/global-metadata.dat"),areas=["gameplay"]);v=self.look(w);n=len(self.asked);self.look(w)
        h=v["research"]["help"];self.assertEqual((h[0]["why"],[x["id"] for x in h[0]["results"]]),("il2cpp",["github:ana/dumper"]));self.assertEqual(len(self.asked),n)

if __name__=="__main__":unittest.main()
