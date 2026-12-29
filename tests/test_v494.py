"""4.8: conversations of no project, in a folder of their own. The two programs are stand-ins, see fake_agent.py."""
import json
import sys
import threading
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import test_v311
from reverseforge import needs,projects
from reverseforge.studio import METHODS,Register

class NoProject(test_v311.Case):
    def setUp(self):super().setUp();self.lab=self.p;self.p="general";self.folder=self.base/"home/general"
    def test_a_conversation_works_without_a_project(self):
        self.call("projects.forget",project=self.lab);self.assertFalse(self.folder.exists());self.assertEqual(self.call("chats.list",project="general")["chats"],[]);self.assertEqual(self.call("projects.list")["projects"],[])
        c=self.chat("claude");out,_,chat=self.follow(self.say(c,"Olá")["chat"]);self.assertEqual((chat["state"],chat["settings"]["engine"],chat["settings"]["jobs"]),("done",False,[]));self.assertIn("message",self.kinds(out))
        sent=json.dumps(self.log("claude")[-1],ensure_ascii=False);self.assertIn("conversation of no project",sent);self.assertNotIn(str(self.root),sent);self.assertEqual(projects.status(self.folder)["slug"],"general");self.assertEqual([x.name for x in (self.base/"home").glob(".general-*")],[])
    def test_what_is_asked_for_does_not_open_the_index_or_the_queue(self):
        c=self.chat("claude",engine=True,jobs=["inspect"]);s=self.call("chats.update",project="general",chat=c,settings={"engine":True,"jobs":["inspect"],"mode":"autonomous","ask_jobs":False})["settings"];self.assertEqual((s["engine"],s["jobs"],s["mode"]),(False,[],"autonomous"))
        # In a project the same wish still counts.
        self.call("chats.consent",project=self.lab,provider="claude",allow=True);d=self.call("chats.create",project=self.lab,profile="claude",settings={"jobs":["inspect"]});self.assertEqual((d["settings"]["engine"],d["settings"]["jobs"]),(True,["inspect"]))
    def test_the_agent_reads_nothing_of_a_project(self):
        f=self.base/"segredo.txt";f.write_text("x",encoding="utf-8");self.call("files.import",project=self.lab,path=str(f));c=self.chat("claude");self.say(c,'DATA {"files":{},"jobs":{}}');self.follow(c);a=next(x["answers"] for x in reversed(self.log("claude")) if x.get("answers"));self.assertNotIn("segredo",json.dumps(a));self.assertNotIn(self.lab,json.dumps(a))
        with self.assertRaises(ValueError):self.call("chats.show",project="general",chat=self.call("chats.create",project=self.lab,profile="claude")["id"])
    def test_a_permission_is_not_the_one_of_a_project(self):
        self.call("chats.consent",project=self.lab,provider="claude",allow=True);c=self.call("chats.create",project="general",profile="claude",settings={})["id"];self.assertEqual(self.say(c,"Olá")["status"],"needs_consent");self.assertEqual(self.log("claude"),[])
    def test_an_attached_file_and_the_view_of_what_works(self):
        f=self.base/"nota.txt";f.write_text("uma nota",encoding="utf-8");i=self.call("files.import",project="general",path=str(f))["id"];self.assertEqual([x["id"] for x in self.call("files.list",project="general")["files"]],[i]);self.assertEqual(self.call("files.list",project=self.lab)["files"],[])
        c=self.chat("claude");self.say(c,"SLOW",files=[i]);self.until_text(c);r=[x for x in self.call("activity.now")["rows"] if x["kind"]=="chat"];self.assertEqual([(x["id"],x["project"]) for x in r],[(c,"general")]);self.call("chats.stop",project="general",chat=c);self.follow(c)
    def test_only_conversations_know_this_name(self):
        for m,more in (("projects.show",{}),("projects.forget",{}),("projects.trash-plan",{}),("files.remove-plan",{}),("workers.start",{}),("teams.list",{}),("workshop.list",{})):
            with self.subTest(m),self.assertRaisesRegex(ValueError,"Invalid project ID"):self.call(m,project="general",**more)
        named={k for k,m in METHODS.items() if "project" in m.params and self._takes(m.params["project"])};self.assertEqual({k for k in named if not k.startswith("chats.")},{"files.list","files.import","places.open"})
    @staticmethod
    def _takes(check):
        try:return check("general")=="general"
        except ValueError:return False
    def test_two_windows_at_once_make_one_folder(self):
        made=[];r=[Register(self.base/"home") for _ in range(6)];t=[threading.Thread(target=lambda x=x:made.append(projects.status(x.general())["project_id"])) for x in r]
        for x in t:x.start()
        for x in t:x.join()
        self.assertEqual((len(made),len(set(made))),(6,1));self.assertTrue(needs.no_project(self.folder.resolve()));self.assertFalse(needs.no_project(self.root))

if __name__=="__main__":unittest.main()
