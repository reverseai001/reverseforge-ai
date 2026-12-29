"""4.8, issue 69: an agent of a team gets what is new to it. What it has read already is not sent again, unless that is in doubt."""
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import test_v465
from reverseforge import teams

BIG="\n".join(f"value_{n} = {n}  # a line of a made file" for n in range(200))+"\n";OK="Fine.\nVERDICT: APPROVE";BAD="big.py: wrong.\n\nVERDICT: CHANGES"
class Less(test_v465.Flow):
    def rounds(self,*files,reviews=(BAD,OK),between=None,**kw):
        """Two rounds with one reviewer. between: what happens to the task before the second review."""
        t=self.task(prove="never",**kw);self.writes(*files);self.script("claude",*["Done."]*len(files));self.script("codex",*reviews)
        if between:
            real=self.s.teams._step
            def step(root,d,run):
                if d["next"]=="review" and d["round"]==2:between(root,d)
                return real(root,d,run)
            self.s.teams._step=step
        v=self.go(t);self.assertEqual(v["state"],"ready",v);return t,[x.replace("\r\n","\n") for x in self.texts("codex")]  # Windows writes other line ends
    def whole(self,text):self.assertIn(BIG.strip(),text);self.assertNotIn("<changes",text);self.assertNotIn("Unchanged since",text)
    def test_only_what_is_new(self):
        t,(a,b)=self.rounds({"big.py":BIG,"same.py":BIG,"gone.py":"x=1\n"},{"big.py":BIG.replace("value_7 = 7 ","value_7 = 70 "),"new.py":"y=2\n"})
        self.whole(a);self.assertIn("<task>",a);self.assertNotIn("<task>",b);self.assertIn("same as in your first message",b);self.assertIn("+value_7 = 70 ",b);self.assertIn("-value_7 = 7 ",b);self.assertNotIn("value_100 =",b);self.assertIn("y=2",b)
        self.assertIn("Unchanged since you saw them, so not sent again: gone.py, same.py",b);self.assertLess(len(b),3000)
        self.assertEqual({f["path"] for f in self.see(t)["result"]},{"big.py","same.py","gone.py","new.py"});self.do("accept",t)  # the approval is still for all of them
    def test_the_line_ends_of_windows_change_nothing(self):
        self.LINES="\r\n";self.test_only_what_is_new()
        self.assertIn("\r\n",self.texts("codex")[0])
    def test_the_builder_is_not_told_the_task_again(self):
        self.rounds({"big.py":BIG},{"big.py":BIG+"z=1\n"});a,b=self.texts("claude");self.assertIn("<task>",a);self.assertNotIn("<task>",b);self.assertIn("big.py: wrong",b)
    def test_a_file_that_went_is_named(self):
        gone=lambda root,d:(root/"runs/agents"/d["chats"]["build"]/"old.py").unlink()
        _,(_,b)=self.rounds({"big.py":BIG,"old.py":"x=1\n"},{},between=gone);self.assertIn("Not there any more: old.py",b)
    def test_a_file_that_changed_a_lot_is_sent_whole(self):
        other=BIG.replace("made","new");_,(_,b)=self.rounds({"big.py":BIG},{"big.py":other});self.assertIn(other.strip(),b);self.assertNotIn("<changes",b)
    def test_in_doubt_everything_is_sent(self):
        new=BIG+"z=1\n"
        def cut(root,d):d["cut"]=True
        def full(root,d):d["shown"]["review"]["full"]=True
        def session(root,d):d["shown"]["review"]["memory"]="another"
        for name,change in (("cut",cut),("full",full),("session",session)):
            with self.subTest(name):_,b=self.rounds({"big.py":BIG},{"big.py":new},between=change);self.whole(b[-1]);self.assertIn("<task>",b[-1])
    def test_without_the_old_version_the_file_is_whole(self):
        def lose(root,d):
            for p in (root/f"private/agents/{d['id']}/checkpoints/objects").iterdir():p.unlink()
        _,(_,b)=self.rounds({"big.py":BIG},{"big.py":BIG+"z=1\n"},between=lose);self.whole(b)
    def test_a_long_plan_in_steps(self):
        """A step gets a short form of a long plan. The last look at everything gets the whole plan once."""
        plan="STEP 1: One\nCHECK: a\nSTEP 2: Two\nAFTER: 1\n"+"Detail of the plan. "*600+"THE END";t=self.task(prove="never",members={"plan":"claude","build":"claude","review":"codex"});self.writes({"big.py":BIG},{"b.py":"y=1\n"},{});self.script("claude",plan,"Done.","Done.","Done.");self.script("codex",OK,OK,OK);self.go(t);self.do("plan",t,agree=True)
        v=self.see(t) if self.see(t)["state"]!="running" else self.wait(t);v=self.go(t) if v["state"]=="paused" else v;self.assertEqual(v["state"],"ready",v);self.assertEqual(len(self.texts("codex")),2);self.do("change",t,text="A title too");self.assertEqual(self.go(t)["state"],"ready");a,_,b=self.texts("codex");self.assertNotIn("THE END",a);self.assertIn("THE END",b);self.assertIn("Unchanged since you saw them, so not sent again: b.py, big.py",b)
    def test_the_words_without_a_past(self):
        self.assertEqual(teams._files_words([1],None),"The files are below, whole.");self.assertIn("no files",teams._files_words([],None))
for name in [n for n in dir(test_v465.Flow) if n.startswith("test_")]:setattr(Less,name,None)
del name

if __name__=="__main__":unittest.main()
