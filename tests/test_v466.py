"""Issue 67: what works and what waits for the person, in one place for every page. Agents are stand-ins, the engine is real."""
import json
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import projects,studio
import test_v330
from test_v330 import OK

class Now(test_v330.Team):
    def rows(self,kind=None):return [r for r in self.call("activity.now")["rows"] if kind in (None,r["kind"])]
    def until(self,f,most=20):
        end=time.monotonic()+most
        while not (r:=f()):self.assertLess(time.monotonic(),end);time.sleep(0.05)
        return r
    def test_nothing(self):self.assertEqual(self.rows(),[])
    def test_an_answer_works_and_waits(self):
        c=self.chat("claude");self.say(c,"WRITE it");r=self.until(lambda:[x for x in self.rows("chat") if x["asks"]])[0];self.assertEqual((r["id"],r["state"],r["reason"],r["provider"],r["project"],self.rows()[0]["state"]),(c,"waits","asks","claude",self.p,"waits"));self.assertLess(abs(time.time()-r["since"]),30);self.assertGreaterEqual(r["quiet"],0)
        time.sleep(1.1);self.assertGreaterEqual(self.rows("chat")[0]["waited"],1);self.call("chats.stop",project=self.p,chat=c);self.until(lambda:not self.rows())
    def test_a_team_works_and_then_waits_for_a_decision(self):
        self.allow();self.script("codex","SLOW");t=self.make(goal="SLOW work");self.do("start",t);r=self.until(lambda:[x for x in self.rows("team") if x["provider"]])[0];self.assertEqual((r["id"],r["state"],r["what"],r["round"],self.rows("chat")),(t,"working","build",1,[]));self.do("stop",t);self.wait(t);self.assertEqual(self.rows(),[])  # stopped by the person: nothing waits
        self.script("codex",OK);t=self.make();self.go(t);r=self.rows("team")[0];self.assertEqual((r["state"],r["reason"],r["id"]),("waits","ready",t));self.do("accept",t);self.assertEqual(self.rows(),[])
        self.script("codex","All good!");t=self.make();self.go(t);self.assertEqual(self.rows("team")[0]["reason"],"unclear")
        # A window that opens later sees it too.
        other=studio.Service();self.addCleanup(other.close);self.assertEqual([x["reason"] for x in other.activity_now()["rows"]],["unclear"])
    def test_files_are_read_again_only_after_a_change(self):
        self.allow();self.script("codex","All good!");t=self.make();self.go(t);self.rows();load=self.s.teams._load
        with patch.object(self.s.teams,"_load",side_effect=load) as m:self.rows();self.rows();self.assertEqual(m.call_count,0)
    def test_the_setup_and_a_transfer(self):
        home=studio.home();home.mkdir(parents=True,exist_ok=True);fd=projects.open_lock(home/studio.SETUP_LOCK);self.assertTrue(projects.lock_file(fd,wait=False));r=self.rows()[0];self.assertEqual((r["kind"],r["state"]),("setup","working"))
        import os;os.close(fd);self.assertEqual(self.rows(),[])
        with patch.object(self.s.moves,"state",lambda:{"what":"send","state":"running","started":5,"bytes_done":3,"bytes_total":9}):r,=self.rows();self.assertEqual((r["kind"],r["what"],r["done"],r["total"]),("drive","send",3,9))
    def test_a_project_that_is_gone_hides_nothing(self):
        self.allow();self.script("codex","All good!");t=self.make();self.go(t);b=self.s.project_create(str(self.base),"b","B")["id"];(self.base/"b").rename(self.base/"c");self.assertEqual([x["id"] for x in self.rows()],[t])
if __name__=="__main__":unittest.main()
