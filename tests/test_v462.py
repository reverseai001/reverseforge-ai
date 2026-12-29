"""v4.6.0: the engine compiles what an agent of a team wrote, gives the errors back, and keeps the DLL of an accepted result.
The agents are stand-ins (fake_agent.py). The compiler is real where a .NET SDK is installed; the rules are also tested without one."""
import json
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import test_v420,test_v450
from reverseforge import modbuild,teams
from test_v330 import BAD,OK

class Compiling(test_v420.Base):
    def writes(self,*rows):
        """What the builder has in its folder after each answer."""
        rows=list(rows);send=self.s.chats.send
        def go(root,chat,text,files=(),handed=(),**kw):
            r=send(root,chat,text,files,handed=handed,**kw)
            if chat==self.s.teams._load(root,self.t)["chats"].get("build") and rows:
                for n,x in rows.pop(0).items():
                    p=root/"runs/agents"/chat/n;p.parent.mkdir(parents=True,exist_ok=True)
                    if x is None:p.unlink()
                    else:p.write_text(x,encoding="utf-8")
            return r
        p=patch.object(self.s.chats,"send",go);p.start();self.addCleanup(p.stop)
    def task(self,**kw):self.allow();self.t=self.make(goal="A mod",compile=self.game,**kw);return self.t

class Flow(Compiling):
    """With a stand-in for the compiler: a source with BAD does not compile."""
    def setUp(self):
        super().setUp();write=test_v420.write;write(self.lab,{"Lab_Data/Managed/Assembly-CSharp.dll":b"MZ"});self.game=self.ready();self.calls=[]
        def one(root,folder,files,game,out,*,dlls=(),stop=None,seconds=300):
            text="".join((root/folder/f).read_text() for f in files if modbuild.is_source(f));self.calls.append((game,[n for _,n in dlls]));out.mkdir(parents=True)
            if "MISSING" in text:raise ValueError("The .NET SDK is not installed on this computer")
            if "WAIT" in text:
                while not stop():time.sleep(0.02)
                raise modbuild.Stopped
            if "BAD" in text:raise modbuild.SourceError("two",["A.cs, line 1: CS0117 no Sped","A.cs, line 2: CS1002 ; expected"])
            (out/"Mod.dll").write_bytes(text.encode());return {"name":"Mod","warnings":["A.cs, line 3: CS0168 unused"],"loader":{"name":"BepInEx 5"}}
        p=patch.object(modbuild,"in_folder",one);p.start();self.addCleanup(p.stop)
    def test_errors_go_back_before_anybody_reviews(self):
        t=self.task();self.writes({"A.cs":"BAD"},{"A.cs":"good"});self.script("claude","Wrote it.","Fixed the name.");self.script("codex",OK);v=self.go(t)
        self.assertEqual((v["state"],v["problem"],v["round"],v["fixes"],v["built"]["result"],v["built"]["count"]),("ready",None,1,0,"ok",1));self.assertEqual([r["what"] for r in self.rows(t)],["created","started","step","built","compile_errors","step","built","compiled","step","verdict"])
        one,two=self.texts("claude");self.assertIn(teams._COMPILES,one);self.assertNotIn(teams._COMPILES,two);self.assertIn("- A.cs, line 1: CS0117 no Sped",two);review,=self.texts("codex")
        for x in ("Wrote it.","After the errors of the compiler:\n","Fixed the name.","no errors, 1 warning.","CS0168 unused","not that it works"):self.assertIn(x,review)
        self.assertEqual(self.calls,[(self.game,[])]*2);r=self.do("accept",t);self.assertEqual([f["path"] for f in r["files"]],["A.cs","Mod.dll"]);row=next(f for f in self.call("files.list",project=self.p)["files"] if f["id"]==r["built"]["id"]);self.assertEqual((self.root/row["path"]).read_bytes(),b"good")
    def test_after_three_corrections_the_person_decides(self):
        t=self.task();self.writes(*({"A.cs":f"BAD {i}"} for i in range(4)));v=self.go(t);self.assertEqual((v["state"],v["reason"],v["built"]["result"],v["fixes"]),("paused","compile","errors",4));self.assertEqual((len(self.texts("claude")),self.texts("codex")),(4,[]))
        # On without the compiler: the reviewer is told that it has errors.
        self.script("codex",OK);v=self.do("compile",t);self.assertEqual((v["compile"],v["next"]),(None,"review"));v=self.go(t);self.assertEqual(v["state"],"ready");self.assertIn("it has errors. The person wants the review anyway",self.texts("codex")[0]);self.assertIsNone(self.do("accept",t)["built"])
    def test_the_same_source_again_costs_no_more_answers(self):
        t=self.task();self.writes({"A.cs":"BAD"});v=self.go(t);self.assertEqual((v["reason"],len(self.texts("claude"))),("compile",2));v=self.go(t);self.assertEqual((v["reason"],len(self.texts("claude"))),("compile",3))
        self.writes({"A.cs":"good"});self.script("codex",OK);self.assertEqual(self.go(t)["state"],"ready")
    def test_what_is_missing_here_is_no_fault_of_the_builder(self):
        t=self.task();self.writes({"A.cs":"MISSING"});self.script("codex",OK);v=self.go(t);self.assertEqual((v["state"],v["built"]["result"],len(self.texts("claude"))),("ready","none",1));self.assertIn("could not compile the C# source here: The .NET SDK is not installed",self.texts("codex")[0]);self.assertIsNone(self.do("accept",t)["built"])
    def test_a_result_without_source_is_not_compiled(self):
        t=self.task();self.writes({"notes.md":"x"});self.script("codex",OK);v=self.go(t);self.assertEqual((v["state"],v["built"],self.calls),("ready",None,[]))
    def test_without_a_game_nothing_is_compiled(self):
        self.allow();self.t=t=self.make();self.writes({"A.cs":"BAD"});self.script("codex",OK);v=self.go(t);self.assertEqual((v["state"],self.calls),("ready",[]));self.assertNotIn("compiles all .cs",self.texts("claude")[0]);self.assertRaises(ValueError,self.make,compile="G-"+"0"*16)
    def test_stop_and_go_on_with_the_compiler(self):
        t=self.task();self.writes({"A.cs":"WAIT"});self.do("start",t);end=time.monotonic()+20
        while not self.see(t)["compiling"]:self.assertLess(time.monotonic(),end);time.sleep(0.02)
        self.do("stop",t);v=self.wait(t);self.assertEqual((v["state"],v["reason"],v["next"]),("paused","stopped","review"))
        (self.root/"runs/agents"/v["chats"]["build"]/"A.cs").write_text("good");self.script("codex",OK);v=self.go(t);self.assertEqual((v["state"],v["built"]["result"],len(self.texts("claude"))),("ready","ok",1))  # the builder was not asked again
    def test_the_dll_belongs_to_what_was_approved(self):
        t=self.task();self.writes({"A.cs":"good"},{"A.cs":"better"});self.script("codex",BAD,OK);v=self.go(t);self.assertEqual((v["state"],v["round"],len(self.calls)),("ready",2,2));folder=self.root/"private/agents"/t/"builds";self.assertEqual(len(list(folder.iterdir())),1)
        next(folder.rglob("Mod.dll")).write_bytes(b"other");self.assertIsNone(self.do("accept",t)["built"])
    def test_a_step_is_compiled_before_its_review(self):
        t=self.task(steps=[{"title":"First"},{"title":"Second","after":[1]}]);self.writes({"A.cs":"good"},{"B.cs":"BAD"},{"B.cs":"fine"});self.script("codex",OK,OK);v=self.go(t);self.assertEqual((v["state"],[s["state"] for s in v["steps"]]),("ready",["done"]*2))
        self.assertEqual([(r["what"],r.get("step")) for r in self.rows(t) if r["what"].startswith("compile")],[("compiled",1),("compile_errors",2),("compiled",2)]);self.assertEqual([f["path"] for f in self.do("accept",t)["files"]],["A.cs","B.cs","Mod.dll"])
    def test_a_wish_of_the_person_starts_the_count_again(self):
        t=self.task();self.writes(*({"A.cs":f"BAD {i}"} for i in range(4)));self.go(t);self.do("change",t,text="Make it smaller");self.writes({"A.cs":"BAD x"},{"A.cs":"good"});self.script("claude","One","Two");self.script("codex",OK);v=self.go(t);self.assertEqual((v["state"],v["fixes"]),("ready",0));self.assertRegex(self.texts("codex")[0],r"<answer>\n[^<]*One\n\nAfter the errors of the compiler:\n[^<]*Two\n</answer>")

@unittest.skipUnless(modbuild.compiler(),".NET SDK")
class Real(Compiling):
    def setUp(self):super().setUp();test_v450.game_with_dlls(self);self.game=self.ready()
    def test_an_agent_corrects_its_mod_from_the_errors(self):
        before=self.tree(self.lab);t=self.task();src=test_v450.Build.PLUGIN;self.writes({"src/Meu.cs":src%"Sped","obj/x.cs":"broken"},{"src/Meu.cs":src%"Speed","obj/x.cs":None});self.script("codex",OK);v=self.go(t)
        self.assertEqual((v["state"],v["problem"],v["built"]["result"],v["built"]["name"],v["built"]["loader"]),("ready",None,"ok","Meu","BepInEx 5"));self.assertRegex(self.texts("claude")[1],r"1 error:\n- src/Meu\.cs, line 1: CS0117 .*Sped")
        r=self.do("accept",t);row=next(f for f in self.call("files.list",project=self.p)["files"] if f["id"]==r["built"]["id"]);self.assertEqual(modbuild._loader(self.root/row["path"])["plugins"][0]["guid"],"meu.mod")
        self.assertEqual(self.tree(self.lab),before);self.assertFalse((self.root/"inputs/references").exists());self.assertEqual([p.name for p in (self.root/"private/agents"/t/"builds").iterdir()],[Path(v["built"]["folder"]).name])  # no work folder stays
    def test_who_can_change_what_is_wrong(self):
        t=self.task();src=test_v450.Build.PLUGIN;go=lambda files,**kw:[(self.root/"w"/n).parent.mkdir(exist_ok=True) or (self.root/"w"/n).write_text(x) for n,x in files.items()] and modbuild.in_folder(self.root,"w",list(files),self.game,self.root/"private/out",**kw)
        with self.assertRaisesRegex(modbuild.SourceError,"several"):go({"a.csproj":"<Project/>","b.csproj":"<Project/>","A.cs":""})
        with self.assertRaises(ValueError) as e:go({"A.cs":"using MelonLoader; class A{}"})
        self.assertNotIsInstance(e.exception,modbuild.SourceError);self.assertIn("loader",str(e.exception))
        with self.assertRaises(modbuild.Stopped):go({"A.cs":src%"Speed"},stop=lambda:True)
        with patch.object(modbuild,"compiler",lambda:None),self.assertRaisesRegex(ValueError,"SDK"):go({"A.cs":src%"Speed"})
        self.assertEqual([p.name for p in (self.root/"private").glob("out*")],[])
if __name__=="__main__":unittest.main()
