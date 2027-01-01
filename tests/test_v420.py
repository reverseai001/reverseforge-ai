"""v4.2.0: installed games, their version, a link without a copy, the index, files for agents, and the four states of compatibility.
The stores are folders made by gamesfake.py; reading, index, MCP server, questions and copies are real."""
import json
import os
import sys
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import gamesfake
from gamesfake import program,unity,write
from reverseforge import compat,gamefind,games,mcp_server
from test_v330 import Team
from test_v360 import png

class Base(Team):
    def setUp(self):
        super().setUp();self.pc=self.base/"pc"
        for k,v in gamesfake.stores(self.pc).items():p=patch.object(gamefind,k,v);p.start();self.addCleanup(p.stop)
        self.lab=self.pc/"D/SteamLibrary/steamapps/common/Lab"
    def g(self,what,**kw):return self.call("games."+what,project=self.p,**kw)
    def ready(self,path=None):
        """Linked and indexed through the same calls as the window."""
        i=self.g("link",path=str(path or self.lab))["id"];self.index(i);return i
    def index(self,i):
        self.g("index",game=i);end=time.monotonic()+30
        while (v:=self.g("show",game=i))["work"]:self.assertNotEqual(v["work"]["phase"],"failed",v);self.assertLess(time.monotonic(),end);time.sleep(0.02)
        return v
    def tree(self,p):return {f.relative_to(p).as_posix():(f.stat().st_mtime_ns,f.read_bytes()) for f in Path(p).rglob("*") if f.is_file()}

class BusyTests(Base):
    def test_an_agent_reads_the_index_while_the_game_is_forgotten(self):
        """Windows refuses to move a folder with an open file. That lasts a moment, and is no error for the person."""
        from reverseforge import evidence
        i=self.ready();real=os.replace;refused=[]
        def replace(a,b):
            if ".gone-" in str(b) and len(refused)<2:refused.append(1);raise PermissionError(13,"in use")
            return real(a,b)
        with patch.object(evidence,"WINDOWS",True),patch.object(os,"replace",replace):self.assertEqual(self.g("unlink",game=i)["status"],"forgotten")
        self.assertEqual((len(refused),self.g("list")["games"]),(2,[]))

class FindTests(Base):
    def test_all_stores(self):
        r=self.call("games.installed");self.assertEqual([(g["store"],g["title"],g["store_id"],g["version"],g["build"],g["newest_build"],g["updating"]) for g in r["games"]],[("steam","Lab Game","123",None,"7001","7002",True),("gog","Old Game","1207","1.0.3 (gog)","555",None,False),("epic","Runner","abc","2.3-hotfix",None,None,False),("xbox","Space","Lab.Space","1.9.4.0",None,None,False)])
        self.assertEqual({s["store"]:(s["state"],s["games"],len(s["problems"])) for s in r["stores"]},{"steam":("read",1,1),"epic":("read",1,1),"gog":("read",1,0),"xbox":("read",1,0)})
        with patch.multiple(gamefind,steam_folders=lambda:[],epic_folder=lambda:None,registry=lambda p:{},drives=lambda:[]):self.assertEqual({s["state"] for s in self.call("games.installed")["stores"]},{"not_found"})
    def test_damaged_notes(self):
        for bad in ('"a" {','}','"a" { "b" "c" } }','{ }'):
            with self.subTest(bad),self.assertRaises(ValueError):gamefind.vdf(bad)
        for bad in (b"",b"RGBX",b"RGBX\xff\0\0\0",b"XXXX\1\0\0\0a\0\0\0"):
            with self.subTest(bad),self.assertRaises(ValueError):gamefind.gaming_root(bad)
        self.assertEqual(gamefind.gaming_root(b"RGBX\2\0\0\0"+"..\\x\0Games\0".encode("utf-16-le")),["Games"])
        out=self.base/"out";write(out,{"x.exe":program()});write(self.pc/"D/SteamLibrary",{"steamapps/appmanifest_5.acf":gamesfake.acf(5,"Way out","..\\\\..\\\\out",1)});self.assertNotIn("Way out",[g["title"] for g in self.call("games.installed")["games"]])
    def test_the_program_leads_to_the_folder(self):
        one=lambda p:(lambda g:(Path(g["folder"]),g["exe"],g["store"]))(gamefind.look(p,authorized=True));runner=self.pc/"Epic/Runner";exe="Runner/Binaries/Win64/Runner-Win64-Shipping.exe"
        self.assertEqual(one(runner/exe),(runner,exe,"epic"));self.assertEqual(one(self.lab/"Lab.exe"),(self.lab,"Lab.exe","steam"))
        mine=self.base/"Meus/Aventura";write(mine,{"Aventura/Binaries/Win64/A-Win64-Shipping.exe":program(),"Engine/x":b"x"});self.assertEqual(one(mine/"Aventura/Binaries/Win64/A-Win64-Shipping.exe"),(mine,"Aventura/Binaries/Win64/A-Win64-Shipping.exe",None))
        write(self.base/"Simples",{"bin/x64/jogo.exe":program(),"leia.txt":b"x"});self.assertEqual(one(self.base/"Simples/bin/x64/jogo.exe")[1],"x64/jogo.exe")
        for bad in (self.lab/"Lab_Data/globalgamemanagers",self.base/"none",Path(self.base.anchor)):
            with self.subTest(bad),self.assertRaises(ValueError):one(bad)
    def test_the_main_program_is_a_guess_with_reasons(self):
        self.assertEqual(gamefind.main_program([("UnityCrashHandler64.exe",9_000_000),("Lab.exe",600_000),("_CommonRedist/vc.exe",20_000_000),("unins000.exe",3_000_000)]),"Lab.exe");self.assertEqual(gamefind.main_program([("Launcher.exe",9),("G/Binaries/Win64/G-Win64-Shipping.exe",5),("G.exe",7)]),"G/Binaries/Win64/G-Win64-Shipping.exe");self.assertIsNone(gamefind.main_program([("a.txt",1)]))

class VersionTests(Base):
    def test_a_version_of_the_engine_is_not_the_version_of_the_game(self):
        v=self.g("show",game=self.ready())["version"];self.assertEqual((v["version"],v["certainty"],v["build"],v["newest_build"]),(None,"unknown","7001","7002"));self.assertEqual({(r["what"],r["value"]) for r in v["rows"]},{("build","7001"),("engine","2021.3.5f1"),("engine","2021.3.5.0")})
        v=self.g("show",game=self.ready(self.pc/"Epic/Runner"))["version"];self.assertEqual((v["version"],v["source"],v["certainty"]),("2.3-hotfix","epic","store"));self.assertIn(("engine","5.1","unreal"),{(r["what"],r["value"],r.get("engine")) for r in v["rows"]})
    def test_from_the_program(self):
        f=self.base/"Solto";write(f,{"solto.exe":program((3,1,4,0),"3.1.4 beta")});v=self.g("show",game=self.ready(f))["version"];self.assertEqual((v["version"],v["source"],v["certainty"]),("3.1.4 beta","program","metadata"))
        self.assertEqual(gamefind.pe_version(f/"solto.exe"),{"file":"3.1.4.0","product":"3.1.4.0","product_text":"3.1.4 beta","file_text":"3.1.4 beta","name":"Lab Game","company":"Lab"});raw=(f/"solto.exe").read_bytes()
        for n in range(0,len(raw),97):(f/"cut.exe").write_bytes(raw[:n]);gamefind.pe_version(f/"cut.exe")  # never raises
        write(f,{"g.pck":b"GDPC"+(2).to_bytes(4,"little")+b"".join(x.to_bytes(4,"little") for x in (4,2,1))});self.assertEqual(gamefind.engine_version(f,["g.pck"]),[("godot","4.2.1","g.pck")])
    def test_the_person_corrects_and_the_game_changes(self):
        i=self.ready();v=self.g("set",game=i,version="1.4.2")["version"];self.assertEqual((v["version"],v["certainty"],v["found"]),("1.4.2","person",None));self.assertIsNone(self.g("again",game=i)["changed"])
        write(self.pc/"D/SteamLibrary",{"steamapps/appmanifest_123.acf":gamesfake.acf(123,"Lab Game","Lab",7002)});r=self.g("again",game=i);self.assertEqual((r["changed"]["what"],r["changed"]["before"],r["version"]["version"],r["version"]["newest_build"],r["updating"]),(["build"],{"build":"7001"},"1.4.2",None,False))
        r=self.g("set",game=i,version="",seen=True);self.assertEqual((r["version"]["certainty"],r["changed"]),("unknown",None))

class LinkTests(Base):
    def test_linked_and_indexed_without_a_copy(self):
        before=self.tree(self.lab);i=self.g("link",path=str(self.lab/"Lab.exe"))["id"];v=self.index(i);p=v["profile"]
        self.assertEqual((v["title"],v["store"],v["exe"],p["files"],p["hashed"]),("Lab Game","steam","Lab.exe",9,7));self.assertEqual((p["engines"][0]["engine"],p["engines"][0]["variant"],p["architecture"],p["loaders"]),("unity","mono-candidate","x86_64",["BepInEx"]));self.assertEqual([a["name"] for a in p["apis"]],["Direct3D 11","OpenGL"])
        self.assertEqual(self.tree(self.lab),before);self.assertEqual(self.call("files.list",project=self.p)["files"],[]);self.assertEqual(self.g("link",path=str(self.lab))["id"],i);self.assertEqual(len(self.g("list")["games"]),1)
        self.g("unlink",game=i);self.assertEqual(self.g("list")["games"],[]);self.assertEqual(self.tree(self.lab),before);self.assertEqual([p.name for p in (self.root/"private/games").iterdir()],[])
    def test_a_look_that_ends_while_it_is_shown(self):
        """The answer never says that the look is over without what it found."""
        i=self.g("link",path=str(self.lab))["id"];real=games.load;once=[]
        def load(root,ident):
            d=real(root,ident)
            if not once:once.append(1);games.index(root,ident)
            return d
        with patch.object(games,"load",load),patch.object(games.Games,"_work",lambda *a:None if once else {"phase":"reading"}):v=self.g("show",game=i)
        self.assertTrue(v["work"] or v["profile"],v)
    def test_only_what_changed_is_read_again(self):
        i=self.ready();self.assertEqual(games.index(self.root,i)["read"],0);(self.lab/"BepInEx/config/settings.cfg").write_bytes(b"[Video]\nShadows = 4\n");(self.lab/"UnityCrashHandler64.exe").unlink();write(self.lab,{"novo.json":b"{}"})
        r=games.index(self.root,i);self.assertEqual({k:r[k] for k in ("files","new","changed","gone","read")},{"files":9,"new":1,"changed":1,"gone":1,"read":2});self.assertEqual(self.g("files",game=i,text="crash")["total"],0)
        stop=threading.Event();stop.set();self.assertEqual(games.index(self.root,i,stop)["status"],"stopped");self.assertEqual(self.g("files",game=i)["total"],9)
        with patch.object(games,"MOST",3):games.index(self.root,i);self.assertTrue(self.g("show",game=i)["profile"]["partial"]);self.assertEqual(self.g("files",game=i)["total"],9)  # a look at a part removes nothing
    def test_search_and_names_that_are_not_allowed(self):
        i=self.ready();self.assertEqual([f["path"] for f in self.g("files",game=i,text="config SETT")["files"]],["BepInEx/config/settings.cfg"]);self.assertEqual(self.g("files",game=i,text="100%_")["total"],0);self.assertEqual(self.g("files",game=i,kind="program",limit=1)["files"][0]["path"],"UnityCrashHandler64.exe")
        for bad in ("../../../appmanifest_123.acf","nada.txt","/etc/passwd"):
            with self.subTest(bad),self.assertRaisesRegex(ValueError,"Not in the index"):self.g("take",game=i,names=[bad])
        if os.name!="nt":os.symlink(self.base/"claude",self.lab/"atalho");self.index(i);self.assertEqual(self.g("files",game=i,text="atalho")["total"],0)
        r=self.g("take",game=i,names=["BepInEx/config/settings.cfg"])["files"];self.assertEqual(r[0]["name"],"BepInEx/config/settings.cfg");self.assertEqual(len(self.call("files.list",project=self.p)["files"]),1)
        with self.assertRaisesRegex(ValueError,"different folders"):self.g("link",path=str(self.base))
    def test_the_folder_is_away(self):
        i=self.ready();os.rename(self.lab,self.lab.with_name("Longe"));self.assertFalse(self.g("list")["games"][0]["here"])
        for what in ("again","index"):
            with self.subTest(what),self.assertRaisesRegex(ValueError,"not there now"):self.g(what,game=i)
        self.assertEqual(self.g("files",game=i)["total"],9)
    def test_the_engine_names_the_files_for_a_wish(self):
        write(self.lab,{"tex/muro.png":png(16,8)});i=self.ready();r=self.g("wanted",game=i,areas=["textures"]);self.assertEqual([(f["name"],f["why"]) for f in r["files"]],[("tex/muro.png","textures")])
        r=self.g("wanted",game=i,areas=["bugs","qol"]);self.assertEqual({(f["name"],f["why"]) for f in r["files"]},{("Lab.exe","program"),("Lab_Data/Managed/Assembly-CSharp.dll","game_code"),("BepInEx/config/settings.cfg","settings")});(self.lab/"tex/muro.png").unlink();self.index(i);self.assertEqual(self.g("wanted",game=i,areas=["textures"]),{"files":[],"bytes":0,"notes":["packed_textures"]})
    def test_a_work_takes_what_it_needs(self):
        i=self.g("link",path=str(self.lab))["id"];w=self.call("workshop.create",project=self.p,kind="new",fields={"name":"HUD","game":"Lab Game","goal":"Corrigir o menu","areas":["bugs"],"link":i,"auto":True})["id"];self.call("workshop.start",project=self.p,work=w,network=False);end=time.monotonic()+40
        while (v:=self.call("workshop.show",project=self.p,work=w))["here"]:self.assertLess(time.monotonic(),end);time.sleep(0.05)
        self.assertEqual([(s["name"],s["state"]) for s in v["steps"]],[("files","done"),("analysis","done"),("advice","done")]);self.assertEqual({f["name"] for f in v["files"]},{"Lab.exe","Lab_Data/Managed/Assembly-CSharp.dll"});a=v["analysis"];self.assertEqual((a["game"]["title"],a["game"]["build"],[x["name"] for x in a["loaders"]],v["suggested"]),("Lab Game","7001",["BepInEx"],"bepinex"))
        self.assertIn("inspect",[s.get("type") for s in self.call("workshop.plan",project=self.p,work=w,choice="original")["steps"]])

class AgentTests(Base):
    def test_an_agent_finds_asks_and_reads(self):
        write(self.lab,{"segredo.txt":b"nao pedido"});i=self.ready();self.allow()
        for who in ("claude","codex"):
            c=self.call("chats.create",project=self.p,profile=who,settings={"mode":"autonomous"})["id"];name="BepInEx/config/settings.cfg"
            self.say(c,'DATA {"game":{},"game_files":{"text":"settings"}}');row=self.log(who)[-1] if who=="claude" else next(r for r in reversed(self.log(who)) if "answers" in r)
            g=json.loads(row["answers"]["game"]);self.assertEqual((g["title"],g["version"]["build"],g["engine_version"]["version"]),("Lab Game","7001","2021.3.5f1"));self.assertEqual([f["path"] for f in json.loads(row["answers"]["game_files"])["files"]],[name]);self.assertIn("game_take",row["tools"]);self.assertNotIn(str(self.pc),json.dumps(row["answers"]))
            asked=[];e,_,_=self.follow_new(c,'TAKE '+json.dumps({"files":[name]}),lambda q:asked.append(q) or {"allow":True});self.assertEqual([(q["what"],q["title"],q["once"]) for q in asked],[("take","game_take",True)]);self.assertIn(name,asked[0]["detail"]["input"])  # asked also in the mode autonomous
            got=self.g("show",game=i)["given"];self.assertEqual([(x["name"],x["why"]) for x in got],[(name,"Preciso ler a configuração")])
            self.say(c,'DATA '+json.dumps({"file_text":{"file":got[0]["id"],"max_chars":100}}));row=next(r for r in reversed(self.log(who)) if "answers" in r);self.assertIn("Shadows = 2",json.loads(row["answers"]["file_text"])["text"])
        mine=self.g("take",game=i,names=["segredo.txt"])["files"][0]["id"];self.say(c,'DATA '+json.dumps({"file_text":{"file":mine}}));self.assertIn("only files that they got",next(r for r in reversed(self.log("codex")) if "answers" in r)["answers"]["file_text"])
    def test_a_no_copies_nothing(self):
        i=self.ready();self.allow();c=self.call("chats.create",project=self.p,profile="claude",settings={})["id"];self.follow_new(c,'TAKE {"files":["Lab.exe"]}',lambda q:{"allow":False});self.assertEqual((self.g("show",game=i)["given"],self.call("files.list",project=self.p)["files"]),([],[]))
    def test_who_only_reads_cannot_ask(self):
        self.ready();self.allow();c=self.call("chats.create",project=self.p,profile="claude",settings={"reader":True})["id"];self.say(c,'DATA {"game_take":{"files":["Lab.exe"],"reason":"x"}}');r=self.log("claude")[-1];self.assertNotIn("game_take",r["tools"]);self.assertIn("game_files",r["tools"]);self.assertIn("cannot be asked for here",r["answers"]["game_take"]);self.assertEqual(self.call("files.list",project=self.p)["files"],[])
    def test_nothing_more_without_a_game(self):
        self.allow();c=self.call("chats.create",project=self.p,profile="claude",settings={})["id"];self.say(c,'DATA {"state":{}}');r=self.log("claude")[-1];self.assertFalse({"game","game_files","game_take","file_text"}&set(r["tools"]));self.assertNotIn("installed game",self.texts("claude")[-1])
        i=self.ready();c=self.call("chats.create",project=self.p,profile="claude",settings={})["id"];self.say(c,'DATA {"state":{}}');more=self.log("claude")[-1];self.assertIn('"Lab Game", version unknown, build 7001',self.texts("claude")[-1]);self.assertLess(more["list_bytes"]-r["list_bytes"],3300)
    def follow_new(self,c,text,answers):
        """Send, and answer only the questions of this message."""
        n=len(self.call("chats.show",project=self.p,chat=c)["events"]);self.assertEqual(self.call("chats.send",project=self.p,chat=c,text=text)["status"],"started");end=time.monotonic()+40;done=set()
        while (v:=self.call("chats.show",project=self.p,chat=c))["live"]:
            for q in v["live"]["asks"]:
                if q not in done:done.add(q);self.call("chats.answer",project=self.p,chat=c,question=q,**answers(next(e for e in v["events"] if e["kind"]=="ask" and e["id"]==q)))
            self.assertLess(time.monotonic(),end);time.sleep(0.03)
        return v["events"][n:],None,None
    def say(self,c,text):return self.follow_new(c,text,lambda q:{"allow":False})

class FitTests(Base):
    def zip(self,name,files):
        p=self.base/name
        with zipfile.ZipFile(p,"w") as z:
            for n,raw in files.items():z.writestr(n,raw)
        return self.call("files.import",project=self.p,path=str(p))["id"]
    def rows(self,r):return {x["what"]:(x["state"],x["fits"]) for x in r["rows"]}
    def test_four_states(self):
        i=self.ready();self.g("set",game=i,version="1.4.2");d={"id":"nexus:1","title":"HUD","game_versions":["1.4.2"]};root=self.root
        self.assertEqual([(r["state"],r["fits"]) for r in (compat.check(root,i,found=d),compat.check(root,i,found={**d,"game_versions":["1.3"]}),compat.check(root,i,found={**d,"game_versions":[]}))],[("declared",None),("declared",False),("unknown",None)])  # declared is never "it works"
        f=self.zip("mod.zip",{"Mod/BepInEx/config/settings.cfg":b"x","Mod/manifest.json":json.dumps({"name":"x","dependencies":["denikson-BepInExPack-5.4.2100"]}).encode(),"Mod/README.md":b"x"});r=self.call("compat.check",project=self.p,game=i,file=f);self.assertEqual((r["state"],r["fits"],self.rows(r)),("inferred",None,{"version":("unknown",None),"loader":("inferred",True),"replaces":("inferred",None)}));self.assertEqual(next(x for x in r["rows"] if x["what"]=="replaces")["files"],["BepInEx/config/settings.cfg"])
        r=self.call("compat.record",project=self.p,game=i,file=f,result="works",note="Abri e joguei");self.assertEqual((r["state"],r["fits"],r["rows"][0]["note"]),("tested",True,"Abri e joguei"))
        write(self.pc/"D/SteamLibrary",{"steamapps/appmanifest_123.acf":gamesfake.acf(123,"Lab Game","Lab",7002)});self.g("again",game=i);r=self.call("compat.check",project=self.p,game=i,file=f);self.assertEqual((r["state"],r["fits"],r["rows"][0]["old"]),("inferred",None,True))  # the test was for another build
        self.assertEqual(self.call("compat.record",project=self.p,game=i,file=f,result="broken")["fits"],False)
    def test_what_does_not_fit(self):
        i=self.ready(self.pc/"GOG/Old");f=self.zip("x64.zip",{"nativo.dll":program(seed=1),"m/manifest.json":b'{"dependencies":["a-BepInExPack-1"]}'});r=self.call("compat.check",project=self.p,game=i,file=f);self.assertEqual((r["fits"],self.rows(r)["architecture"],self.rows(r)["loader"]),(False,("inferred",False),("inferred",False)))
        (self.base/"bad.zip").write_bytes(b"PK\3\4broken");b=self.call("files.import",project=self.p,path=str(self.base/"bad.zip"))["id"];self.assertRaisesRegex(ValueError,r"bad\.zip cannot be compared \(cut\)",self.call,"compat.check",project=self.p,game=i,file=b)  # named, never judged
        self.assertRaises(ValueError,self.call,"compat.check",project=self.p,game=i)

if __name__=="__main__":unittest.main()
