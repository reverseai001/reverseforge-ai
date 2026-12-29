"""v4.6.0: what is wrong with a mod in the linked game, a repair that is kept, and the same check afterwards.
Game, loader and mods are compiled here where a .NET SDK is installed, so the names in the files are real. No game and no loader runs."""
import json
import os
import re
import shutil
import sys
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import test_v420
from reverseforge import dotnet_links,modbuild,modrepair
from test_v450 import STUBS
from test_v420 import write

OLD="""public class Thing { public int Weight; public virtual void Drop(int n){} }
public class Bag<T> { public T Take(int n){ return default(T); } }
public class Item : Thing { public class Tag { public string Text; } }
public class Player { public static int Speed = 5; public int Life; public string Name { get; set; } public void Hit(int n){} public void Move(float x){} public void Update(){} }
public class Shop { public void Open(){} }"""
# What an update of the game changed: a class, a method and a field are gone, one method takes more, one field has another type.
NEW="""public class Thing { public int Weight; public virtual void Drop(int n){} }
public class Bag<T> { public T Take(int n){ return default(T); } }
public class Item : Thing { public class Tag { public string Text; } }
public class Player { public static int Speed = 5; public float Life; public string Name { get; set; } public void Hit(int n, bool hard){} public void Update(){} }"""
MOD="""using System; using BepInEx; using HarmonyLib;
[BepInPlugin("meu.mod","Meu Mod","1.0.0")] public class Plugin : BaseUnityPlugin {
 void Awake(){ var p=new Player(); p.Hit(3); p.Life=2; Player.Speed=9; var i=new Item(); i.Drop(1); i.Weight=2; new Bag<Item>().Take(1); new Item.Tag().Text="x"; Console.WriteLine(p.Name); }
 void Update(){ } }
[HarmonyPatch(typeof(Player),"Move")] class A { [HarmonyPostfix] static void Go(){} }
[HarmonyPatch(typeof(Player),"Name")] class B { [HarmonyPostfix] static void Go(){} }
[HarmonyPatch(typeof(Player),"Update")] class C { [HarmonyPostfix] static void Go(){} }
class D { void X(){ new Shop().Open(); } }"""
OTHER="""using BepInEx; using HarmonyLib; [BepInPlugin("outro.mod","Outro","2.0.0")] public class Outro : BaseUnityPlugin {} [HarmonyPatch(typeof(Player),"Update")] class C { [HarmonyPostfix] static void Go(){} }"""
FIXED=MOD.replace("p.Hit(3)","p.Hit(3,false)").replace('"Move"','"Hit"').replace("new Shop().Open();","").replace("1.0.0","1.1.0")

class Window(unittest.TestCase):
    def test_no_script_of_the_window_takes_the_name_of_another(self):
        """All scripts share their top names. A second const with the same name stops a whole file, and nothing says so."""
        ui=HERE.parent/"studio/ui";seen={}
        for p in sorted(ui.glob("*.js")):
            for line in p.read_text(encoding="utf-8").splitlines():
                m=re.match(r"(?:const|let) (.*)",line);n=re.match(r"(?:async )?function (\w+)",line)
                names=[n[1]] if n else [m[1].split("=",1)[0].strip()] if m and re.match(r"\w+ *=",m[1]) else []
                for x in names:self.assertNotIn(x,seen,p.name);seen[x]=p.name
        self.assertGreater(len(seen),200);page=(ui/"index.html").read_text(encoding="utf-8")
        for p in ui.glob("*.js"):self.assertIn(f'<script src="{p.name}">',page)
@unittest.skipUnless(modbuild.compiler(),".NET SDK")
class Repair(test_v420.Base):
    def setUp(self):
        super().setUp();place=self.base/"Jogos/Lab";shutil.copytree(self.lab,place);self.lab=place;self.w=self.base/"dll";self.w.mkdir();self.old=self.dll("Assembly-CSharp",OLD);self.loader=self.dll("BepInEx",STUBS.read_text(encoding="utf-8"));write(self.lab,{"Lab_Data/Managed/Assembly-CSharp.dll":self.old,"BepInEx/core/BepInEx.dll":self.loader})
        self.mod=self.dll("Meu",MOD);self.new=self.dll("Assembly-CSharp",NEW)
    def dll(self,name,text,*more):
        n=len(list(self.w.iterdir()));src=self.w/f"{n}.cs";src.write_text(text,encoding="utf-8");out=self.w/f"o{n}";out.mkdir();refs=getattr(self,"refs",[]);modbuild.build([(src,name+".cs"),*((p,p.name) for p in refs if p.name!=name+".dll")],out,self.w/f"w{n}",name=name,seconds=100,quiet=True);p=out/f"{name}.dll"
        if name in ("BepInEx","Assembly-CSharp"):self.refs=[*(x for x in refs if x.name!=p.name),p]
        return p.read_bytes()
    def update(self,**more):write(self.lab,{"Lab_Data/Managed/Assembly-CSharp.dll":self.new,**more})
    def bring(self,name,raw):p=self.base/name;p.write_bytes(raw);return self.call("files.import",project=self.p,path=str(p))["id"]
    def r(self,what,**kw):return self.call("repairs."+what,project=self.p,**kw)
    def kinds(self,look,*levels):return sorted((x["kind"],x.get("member") or x.get("type") or x.get("name") or x.get("file")) for x in look["rows"] if x["level"] in (levels or ("bad","warn")))
    BROKEN=[("field_changed","Life"),("method_changed","Hit"),("patch_method","Move"),("type","Shop")]
    def test_a_mod_that_fits_and_the_same_one_after_an_update(self):
        i=self.ready();f=self.bring("Meu.dll",self.mod);d=self.r("start",game=i,file=f);self.assertEqual((self.kinds(d["before"]),d["before"]["read"]["libraries"],d["after"],d["result"]),([],1,None,None));self.assertGreater(d["before"]["read"]["used"],20)
        self.assertEqual([(x["kind"],x["names"]) for x in d["before"]["rows"]],[("each_frame",["Player.Update (C)","Plugin.Update"])])
        self.update();self.index(i);d=self.r("again",repair=d["id"]);self.assertEqual(self.kinds(d["after"]),self.BROKEN);x=next(x for x in d["after"]["rows"] if x["kind"]=="method_changed");self.assertEqual((x["wants"],x["has"],x["library"]),("void(int)",["void(int,bool)"],"Assembly-CSharp"));self.assertEqual(len(d["result"]["new"]),4)
    def test_a_repair_shows_what_is_solved(self):
        i=self.ready();f=self.bring("Meu.dll",self.mod);self.update();self.index(i);d=self.r("start",game=i,file=f);self.assertEqual(self.kinds(d["before"]),self.BROKEN)
        g=self.bring("Meu-1.1.dll",self.dll("Meu",FIXED));d=self.r("again",repair=d["id"],file=g);self.assertEqual((self.kinds(d["after"]),len(d["result"]["solved"]),d["result"]["still"],d["result"]["new"]),([],4,[],[]));self.assertEqual(d["before"]["title"],"Meu.dll")
        row,=self.r("list")["repairs"];self.assertEqual((row["before"]["bad"],row["after"]["bad"],row["title"]),(4,0,"Meu.dll"));w="W-"+"a"*16;self.assertEqual(self.r("work",repair=d["id"],work=w)["work"],w)
        self.assertEqual(self.r("forget",repair=d["id"]),{});self.assertEqual(self.r("list")["repairs"],[]);self.assertTrue((self.root/next(x for x in self.call("files.list",project=self.p)["files"] if x["id"]==f)["path"]).is_file());self.assertRaisesRegex(ValueError,"Unknown repair",self.r,"show",repair=d["id"])
    def test_a_package_brings_its_own_libraries(self):
        lib=self.dll("Ajuda","public class Ajuda { public static void Faz(){} }");self.refs=[*self.refs,next(self.w.rglob("Ajuda.dll"))];mod=self.dll("Usa","using BepInEx; [BepInPlugin(\"usa.mod\",\"Usa\",\"1.0.0\")] public class U : BaseUnityPlugin { void Awake(){ Ajuda.Faz(); } }");i=self.ready()
        def pack(name,files):
            p=self.base/name
            with zipfile.ZipFile(p,"w") as z:
                for n,x in files.items():z.writestr(n,x)
            return self.call("files.import",project=self.p,path=str(p))["id"]
        self.assertEqual(self.kinds(self.r("start",game=i,file=pack("all.zip",{"plugins/Usa.dll":mod,"plugins/Ajuda.dll":lib,"readme.md":"x"}))["before"]),[]);self.assertEqual(self.kinds(self.r("start",game=i,file=pack("half.zip",{"plugins/Usa.dll":mod}))["before"]),[("library","Ajuda")])
        self.assertEqual([p for p in Path(__import__("tempfile").gettempdir()).glob("rf-repair-*")],[])
    def installed(self,i):
        f=self.bring("Meu.dll",self.mod);p=self.call("installs.plan",project=self.p,game=i,file=f);self.call("installs.apply",project=self.p,game=i,file=f,code=p["code"]);end=time.monotonic()+30
        while self.call("mods.download-state")["state"] in ("waiting","running","working","stopping"):self.assertLess(time.monotonic(),end);time.sleep(0.05)
        x,=self.call("installs.list",project=self.p)["installs"];self.assertEqual(x["state"],"installed");return x["id"],p["rows"][0]["path"]
    def test_an_installed_mod_with_the_log_and_other_mods(self):
        write(self.lab,{"BepInEx/plugins/outro/Outro.dll":self.dll("Outro",OTHER),"BepInEx/plugins/velho/Meu.dll":self.mod});i=self.ready();ident,path=self.installed(i);log=self.lab/"BepInEx/LogOutput.log";home=str(self.base/"casa/dono")
        log.write_text(f"[Message:   BepInEx] BepInEx 5.4.22\n[Info   :   BepInEx] Loading [Meu Mod 1.0.0]\n[Error  :   Meu Mod] Falhou 12\n[Error  :   Meu Mod] Falhou 13\n[Error  : Unity Log] MissingMethodException: Method not found\nStack trace:\nPlugin.Awake () (at {home}/x)\nMeu.Coisa ()\n[Error  :     Outro] nada a ver\n[Warning:   Meu Mod] aviso\n[Info   :   Meu Mod] ok\n",encoding="utf-8")
        
        with patch.object(Path,"home",classmethod(lambda c:Path(home))):d=self.r("start",game=i,install=ident)
        b=d["before"];kinds=[(x["kind"],x.get("count")) for x in b["rows"] if x["kind"]!="each_frame"]
        self.assertEqual(sorted(k for k,_ in kinds),["log_error","log_error","log_warning","same_method","twice"]);texts=[x["text"] for x in b["rows"] if x["kind"]=="log_error"];self.assertIn(("log_error",2),kinds);self.assertTrue(any("MissingMethodException" in x and "Meu.Coisa" in x for x in texts));self.assertFalse(any(home in x for x in texts))
        self.assertEqual({x["who"] for x in b["rows"] if x["kind"]=="same_method"},{"Outro"});self.assertEqual(b["log"]["file"],"BepInEx/LogOutput.log")
        # Something changed the file. A log from before cannot tell whether an error is solved.
        (self.lab/path).write_bytes(b"MZ other");log.write_text("[Info   :   BepInEx] x\n");os.utime(log,(b["log"]["at"]-50,)*2);d=self.r("again",repair=d["id"]);self.assertIn(("file_other",path),self.kinds(d["after"]));self.assertEqual((len(d["result"]["unsure"]),[k for k in d["result"]["solved"] if k.startswith("log")]),(3,[]))
        os.utime(log,(b["log"]["at"]+50,)*2);d=self.r("again",repair=d["id"]);self.assertEqual((len(d["result"]["unsure"]),len([k for k in d["result"]["solved"] if k.startswith("log")])),(0,3))
    def test_the_game_is_only_read(self):
        i=self.ready();f=self.bring("Meu.dll",self.mod);self.update();self.index(i);before=self.tree(self.lab);self.r("start",game=i,file=f);self.assertEqual(self.tree(self.lab),before)
    def test_the_log_of_melonloader(self):
        write(self.lab,{"MelonLoader/Latest.log":b"[10:00:00.123] [Meu Mod] [ERROR] Falhou aqui\n   at X\n[10:00:00.200] [Outro] [ERROR] nada\n[10:00:00.300] [WARNING] Some warning about meu.mod today\n"});log,rows=modrepair._log(self.lab,{"meu.mod"},{"Meu Mod"});self.assertEqual([(x["kind"],x["text"]) for x in rows],[("log_error","Falhou aqui\n   at X"),("log_warning","Some warning about meu.mod today")])

class Rules(test_v420.Base):
    def test_frames_before_and_after(self):
        i=self.ready();ids=[]
        for n in range(6):
            p=self.base/f"c{n}.csv";p.write_text("Application,ProcessID,SwapChainAddress,PresentMode,TimeInSeconds,MsBetweenPresents\n"+"".join(f"Lab.exe,1,0x1,Hardware: Independent Flip,{k*0.01},{(10 if n<3 else 20)+n%3*0.1}\n" for k in range(60)));ids.append(self.call("files.import",project=self.p,path=str(p))["id"])
        d=self.call("repairs.start",project=self.p,game=i,file=self.any("a.zip"));go=lambda b,a:self.call("repairs.frames",project=self.p,repair=d["id"],before=b,after=a);r=go(ids[3:],ids[:3])["frames"];self.assertTrue(any(v and v["result"]=="better" for v in r["metrics"].values()),r);self.assertEqual(r["files"]["before"],ids[3:]);self.assertRaisesRegex(ValueError,"one side",go,ids[:2],ids[1:3]);self.assertRaises(ValueError,go,[],ids)
    def any(self,name):
        p=self.base/name
        with zipfile.ZipFile(p,"w") as z:z.writestr("x.txt","x")
        return self.call("files.import",project=self.p,path=str(p))["id"]
    def test_what_cannot_be_checked(self):
        i=self.g("link",path=str(self.lab))["id"];f=self.any("a.zip");s=lambda **k:self.call("repairs.start",project=self.p,game=i,**k);self.assertRaisesRegex(ValueError,"not indexed",s,file=f);self.index(i);self.assertRaisesRegex(ValueError,"one mod",s);self.assertRaises(ValueError,s,install="I-"+"0"*16);t=self.base/"x.txt";t.write_text("x");self.assertRaisesRegex(ValueError,"takes a",s,file=self.call("files.import",project=self.p,path=str(t))["id"])
        bad=self.base/"bad.zip";bad.write_bytes(b"PK\3\4broken");self.assertRaisesRegex(ValueError,"damaged",s,file=self.call("files.import",project=self.p,path=str(bad))["id"]);d=s(file=f);self.assertEqual((d["before"]["counts"]["bad"],d["before"]["read"]["libraries"]),(0,0))
        p=self.root/"private/repairs"/d["id"]/"repair.json";x=json.loads(p.read_text());x["schema_version"]=9;p.write_text(json.dumps(x));self.assertRaisesRegex(ValueError,"damaged",self.call,"repairs.show",project=self.p,repair=d["id"])
if __name__=="__main__":unittest.main()
