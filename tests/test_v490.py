"""v4.8.0, issue 63: a team is proposed by plain rules and by what this project measured, without asking a model."""
import tempfile
import unittest
from pathlib import Path
from reverseforge import artifacts,projects
from tests import test_v440 as base

BOTH=[{"id":"claude","provider":"claude"},{"id":"codex","provider":"codex"}]
class ProposeTests(base.Dev):
    def ask(self,goal,files=(),accounts=BOTH):return self.s.teams.propose(self.root,goal,list(files),accounts)
    def test_the_size_decides_the_team(self):
        r=self.ask("Troque o título da janela");self.assertEqual((r["size"],r["members"],r["answers"]),("small",{"build":"claude"},{"least":1,"most":2}))
        r=self.ask("Faça duas coisas:\n- ler o arquivo\n- escrever o resumo");self.assertEqual((r["size"],r["members"],r["other_provider"]),("medium",{"build":"claude","review":"codex"},True))
        r=self.ask("Faça:\n1. a\n2. b\n3) c\n* d");self.assertEqual((r["size"],r["parts"],r["members"]),("large",4,{"plan":"codex","build":"claude","review":"codex"}));self.assertIsNone(r["answers"]["most"])
        self.assertEqual(self.ask("Leia tudo",["F"]*9)["size"],"large")
    def test_only_accounts_that_are_signed_in(self):
        r=self.ask("Texto longo. "*20,accounts=BOTH[1:]);self.assertEqual((r["members"],r["other_provider"]),({"build":"codex","review":"codex"},False))
        r=self.ask("Oi",accounts=[]);self.assertEqual((r["members"],r["past"],r["other_provider"]),({},None,None))
        for bad in ("","  ",None,"x"*20001):
            with self.assertRaises(ValueError):self.ask(bad)
    def test_the_estimate_is_what_was_measured_or_nothing(self):
        self.assertIsNone(self.ask("Oi")["past"])
        def past(members,tokens,state):
            d=self.s.teams.create(self.root,"Antes",members);p=self.s.teams._load(self.root,d["id"]);p.update(state=state,used_tokens=tokens,used_seconds=tokens/100)
            with projects._lock(self.root):self.s.teams._save(self.root,p)
        for n,state in ((900,"accepted"),(300,"ready"),(500,"accepted"),(9999,"closed"),(0,"accepted")):past({"build":"claude"},n,state)
        past({"build":"claude","review":"codex"},7000,"accepted")
        self.assertEqual(self.ask("Oi")["past"],{"tasks":3,"tokens":[300,900],"seconds":5.0})
        self.assertEqual(self.ask("Faça:\n- a\n- b")["past"]["tokens"],[7000,7000])
    def test_nothing_is_created_and_nobody_is_called(self):
        before=sorted(p.name for p in self.root.rglob("*"));self.ask("Oi");self.assertEqual(before,sorted(p.name for p in self.root.rglob("*")))
class RegisterTests(base.Dev):
    def test_the_quick_check_has_the_rule_of_the_slow_one(self):
        (self.root/"inputs/a").mkdir(parents=True,exist_ok=True);(self.root/"inputs/a/f.bin").write_bytes(b"x");folders=set()
        for ok in ("inputs/a/f.bin","inputs/a/not there.bin","runs/jobs/x/out/ã.png"):artifacts._recorded(self.root,ok,folders);self.assertEqual(artifacts._file(self.root,ok)[0],ok)
        for bad in ("","inputs","private/a","inputs//a","inputs/./a","inputs/../a","/inputs/a","inputs/a/","inputs\\a","inputs/a\nb",None,7,"inputs/"+"x"*500):
            with self.subTest(bad),self.assertRaises(ValueError):artifacts._recorded(self.root,bad,folders)
    def test_a_link_is_seen_as_a_folder_and_as_a_file(self):
        import os
        try:os.symlink(self.root/"private",self.root/"inputs/link",target_is_directory=True);os.symlink(self.root/"project.json",self.root/"inputs/file.json")
        except OSError:self.skipTest("links are not allowed here")
        for bad in ("inputs/link/x","inputs/file.json"):
            with self.subTest(bad),self.assertRaisesRegex(ValueError,"Symlinks"):artifacts._recorded(self.root,bad,set())
if __name__=="__main__":unittest.main()
