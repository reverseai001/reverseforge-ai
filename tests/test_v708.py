"""RF-34: a task is decided in one place. Files that a reviewer sent back can be taken without paying another round, an open point is told once,
and a conversation leads back to its task. The agents are stand-ins (fake_agent.py)."""
import sys
import unittest
from pathlib import Path
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import notes
import test_v330
from test_v330 import BAD,OK

class KeepTests(test_v330.Team):
    def test_the_rounds_are_over(self):
        self.allow();self.script("codex",BAD);t=self.make(rounds=1);v=self.go(t);self.assertEqual((v["state"],v["reason"]),("paused","rounds"));calls=[len(self.texts(p)) for p in ("claude","codex")];self.do("prove",t,answer="keep");v=self.see(t);self.assertEqual((v["state"],v["problem"],[f["path"] for f in v["result"]]),("ready",None,["note0.txt","note1.txt"]))
        self.assertEqual([len(self.texts(p)) for p in ("claude","codex")],calls);self.assertEqual([(r["by"],r["role"]) for r in self.rows(t,"kept")],[("person","review")]);self.assertEqual(self.rows(t,"waived"),[]);self.do("accept",t);self.assertEqual(self.see(t)["state"],"accepted")
    def test_the_same_objection_again(self):
        self.allow();self.script("codex",BAD,BAD);t=self.make(rounds=6);v=self.go(t);self.assertEqual(v["reason"],"stuck");self.do("prove",t,answer="keep");self.assertEqual(self.see(t)["state"],"ready")
    def test_files_that_nobody_reviewed_do_not_count(self):
        self.allow();self.script("codex",BAD,OK);t=self.make(rounds=1);v=self.go(t);p=self.root/"runs/agents"/v["chats"]["build"]/"note1.txt";old=p.read_bytes();p.write_text("other");self.assertRaisesRegex(ValueError,"not the ones that were reviewed",self.do,"prove",t,answer="keep");self.assertEqual((self.see(t)["reason"],self.rows(t,"kept")),("rounds",[]))
        p.write_bytes(old);self.do("prove",t,answer="keep");self.assertRaisesRegex(ValueError,"Nothing waits",self.do,"prove",t,answer="keep")
    def test_only_where_a_review_stands(self):
        self.allow();self.script("codex","I like it.",OK);t=self.make();self.assertRaisesRegex(ValueError,"Nothing waits",self.do,"prove",t,answer="keep");self.assertEqual(self.go(t)["reason"],"unclear");self.assertRaisesRegex(ValueError,"Nothing waits",self.do,"prove",t,answer="keep");self.assertEqual(self.go(t)["state"],"ready");self.assertRaisesRegex(ValueError,"Nothing waits",self.do,"prove",t,answer="keep")
    def test_a_step_goes_on_to_the_next_one(self):
        self.allow();self.script("codex","Two parts.\nSTEP 1: Notes\nAFTER: none\nSTEP 2: Summary\nAFTER: 1",BAD,OK);t=self.make(members={"plan":"codex","build":"claude","review":"codex"},rounds=1);self.go(t);self.do("plan",t,agree=True);self.assertEqual(self.go(t)["reason"],"rounds");self.do("prove",t,answer="keep");v=self.see(t)
        self.assertEqual((v["steps"][0]["shown"],v["problem"],v["state"]),("done",None,"paused"));self.assertNotEqual(self.go(t)["reason"],"changed")
    def test_the_conversations_of_a_task_are_known(self):
        self.allow();self.script("codex",OK);t=self.make();self.assertEqual(self.call("teams.list",project=self.p)["teams"][0]["chats"],[]);v=self.go(t);self.assertEqual(sorted(self.call("teams.list",project=self.p)["teams"][0]["chats"]),sorted(v["chats"].values()))

class PointTests(test_v330.Team):
    def points(self,*texts,source="T-1"):return [notes.propose(self.root,"NOTE (todo): "+x,by="codex",source=source)[0] for x in texts]
    def shown(self):return [n["text"] for n in notes.show(self.root)["notes"]]
    def test_told_again_in_other_words(self):
        a,b,c=self.points("Executar o unittest e confirmar OK.","Rodar `python -m unittest` para confirmar que tudo passa.","Falta executar pytest de verdade.");self.assertEqual(a,b);self.assertNotEqual(a,c);self.assertEqual(sorted(self.shown()),["Falta executar pytest de verdade.","Rodar `python -m unittest` para confirmar que tudo passa."])
    def test_what_is_another_point(self):
        rows=self.points("Conferir o texto de note1.txt","Conferir o texto de note2.txt","Executar unittest em test_a.py","Executar unittest em test_b.py","Testar no jogo agora");self.assertEqual(len(set(rows)),5)
        self.assertNotIn(self.points("Testar no jogo agora mesmo",source="T-2")[0],rows)
    def test_what_the_person_decided_stays(self):
        [a]=self.points("Executar o unittest e confirmar OK.");self.call("notes.decide",project=self.p,note=a,state="dropped");self.assertEqual(self.points("Falta executar o unittest."),[a]);self.assertEqual([(n["state"],n["text"]) for n in notes.show(self.root)["notes"]],[("dropped","Executar o unittest e confirmar OK.")])
        self.assertNotEqual(self.call("notes.add",project=self.p,kind="todo",text="Executar o unittest sempre")["id"],a)

if __name__=="__main__":unittest.main()
