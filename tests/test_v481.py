"""4.7: work goes on after a restore in another folder, after a killed process, and with another agent. The programs of the agents are stand-ins (fake_agent.py); the engine, its files and the ends of processes are real."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
from reverseforge import artifacts,backup,jobs,projects,teams
from reverseforge.evidence import bytes_of
from reverseforge.largefiles import MIB
from test_v330 import BAD,OK
from test_v440 import PLAN,Dev
from test_v480 import tree

class Continue(Dev):
    def away(self,name="second"):
        """Backup, then back into a second folder, which takes the place of the first one."""
        place=self.base/"disk";place.mkdir(exist_ok=True);backup.save(self.root,str(place),authorized=True,anyway=True);r=backup.restore(backup.places(str(place))[0],str(self.base/name),authorized=True)
        old=self.root;self.root=self.base/name;self.call("projects.open",folder=str(self.root));return old,r
    def test_an_open_task_goes_on_in_a_second_folder(self):
        self.allow();self.script("codex",PLAN,OK,OK);self.script("claude","Done.\nPART 1: done\nPART 2: done","Summary");t=self.make(goal="Notes",members={"plan":"codex","build":"claude","review":"codex"});self.go(t);self.do("plan",t,agree=True)
        real=self.s.teams._step;n=[0]
        def once(root,d,run):
            r=real(root,d,run);n[0]+=1
            if n[0]==2:run["pause"].set()
            return r
        self.s.teams._step=once;v=self.go(t);self.assertEqual((v["state"],[s["state"] for s in v["steps"]]),("paused",["done","todo"]));self.s.teams._step=real;before=tree(self.root);marks=len(self.marks(t))
        old,r=self.away();self.assertEqual((r["tasks"],r["left"]),(1,[]));self.assertGreaterEqual(r["conversations"],2);v=self.see(t);self.assertEqual([s["state"] for s in v["steps"]],["done","todo"]);self.assertEqual(len(self.marks(t)),marks)
        asked=len(self.texts("claude"));v=self.go(t);self.assertEqual((v["state"],v["problem"],[s["state"] for s in v["steps"]]),("ready",None,["done","done"]));self.assertEqual(len(self.texts("claude")),asked+1)  # the first step was not made again
        self.assertIn("<task>",self.texts("claude")[-1]);self.assertIn("Step 2",self.texts("claude")[-1]);self.assertEqual(len(self.do("accept",t)["files"]),2);self.assertEqual(tree(old),before)  # the first folder is as it was
    def test_an_answer_that_was_cut_and_another_agent(self):
        self.allow();self.script("claude",BAD);self.script("codex","Written by the other",OK);t=self.make(goal="WRITE notes",steps=[{"title":"WRITE notes"}]);d=json.loads(self.state(t).read_text());d.update(state="running",cut=False);self.state(t).write_text(json.dumps(d))  # as an engine leaves it that ended in the middle
        self.away();v=self.see(t);self.assertEqual((v["state"],v["reason"]),("paused","recovered"));self.do("hand",t,profile="codex",text="Go on");v=self.go(t);self.assertEqual(self.texts("claude"),[]);self.assertEqual((v["members"]["build"],v["state"],v["problem"]),("codex","ready",None))
    def test_a_lost_connection_and_a_limit_repeat_no_finished_step(self):
        for word,reason in (("BREAK","failed"),("LIMIT","limit")):
            with self.subTest(word):
                self.allow();self.script("codex",OK,OK);t=self.make(goal="Two",steps=[{"title":"WRITE notes"},{"title":"Second","check":word,"after":[1]}]);n=len(self.texts("claude"));v=self.go(t);self.assertEqual((v["state"],v["reason"],[s["state"] for s in v["steps"]]),("paused",reason,["done","doing"]));self.assertEqual(v["saved"]["error"],None);self.assertTrue(all(k["ok"] for k in self.marks(t)))
                f=self.state(t);d=json.loads(f.read_text(encoding="utf-8"));d["steps"][1]["check"]="Fine";f.write_text(json.dumps(d),encoding="utf-8",newline="\n");v=self.go(t,anyway=True);self.assertEqual((v["state"],[s["rounds"] for s in v["steps"]]),("ready",[1,1]));self.assertEqual(len(self.texts("claude"))-n,3)  # the first step, the cut answer, and the second one
    def test_a_conversation_knows_what_was_said(self):
        self.allow("claude");c=self.call("chats.create",project=self.p,profile="claude")["id"]
        def say(text):
            self.call("chats.send",project=self.p,chat=c,text=text);end=time.monotonic()+20
            while self.s.chats.runs.get((str(self.root),c)):self.assertLess(time.monotonic(),end);time.sleep(.02)
        say("Remember the colour blue");self.away();say("Which colour?");x=self.texts("claude")[-1];self.assertIn("Remember the colour blue",x);self.assertIn("<earlier>",x);self.assertIn("Which colour?",x)
        n=sum(e["kind"]=="user" for e in self.call("chats.show",project=self.p,chat=c)["events"]);self.assertEqual(n,2)
    def test_a_waiting_job_is_there_once(self):
        f=self.root/"inputs/a.txt";f.write_text("x");a=artifacts.add(self.root,"inputs/a.txt",authorized=True,origin="test");job=self.call("jobs.start",project=self.p,type="inspect",files=[a["id"]]);old,r=self.away()
        self.assertEqual([j["job_id"] for j in jobs.Queue(self.root).list()],[job["job_id"]]);self.assertEqual(self.call("jobs.start",project=self.p,type=job.get("type","inspect"),files=[a["id"]])["job_id"],job["job_id"]);self.assertEqual(len(jobs.Queue(self.root).list()),1)

class Live(Dev):
    """While an answer is not over: what lies in the folder of the agent is kept when it rests."""
    def setUp(self):super().setUp();p=patch.dict(teams.LIVE,{"look":.1,"quiet":.3,"every":.5});p.start();self.addCleanup(p.stop)
    def until(self,f):
        end=time.monotonic()+20
        while not f():self.assertLess(time.monotonic(),end);time.sleep(.05)
    def lives(self,t):return [k for k in self.marks(t) if k["why"]=="live"]
    def test_long_work_is_kept_before_the_answer_ends(self):
        self.allow();t=self.make(goal="SLOW");self.do("start",t);self.busy(t);time.sleep(1.2);self.assertEqual(self.lives(t),[])  # nothing was written
        self.file(t,"half.txt","one");self.until(lambda:self.lives(t));time.sleep(1);self.assertEqual(len(self.lives(t)),1);v=self.see(t);self.assertEqual((v["state"],v["saved"]["why"],v["saved"]["error"]),("running","live",None))
        self.file(t,"half.txt","one two");self.until(lambda:len(self.lives(t))==2);first=self.lives(t)[1];self.do("stop",t);self.assertEqual(self.wait(t)["reason"],"stopped")
        k=teams.checkpoints.load(self.root,t,first["id"]);self.assertTrue(k["team"]["cut"]);v=self.do("restore",t,checkpoint=first["id"]);self.assertEqual((v["state"],v["reason"],(self.folder(t)/"half.txt").read_text()),("paused","restored","one"))
    def test_files_that_move_wait_and_a_full_disk_is_told_once(self):
        self.allow();t=self.make(goal="SLOW");self.do("start",t);self.busy(t);end=time.monotonic()+1.5;n=0
        while time.monotonic()<end:n+=1;self.file(t,"log.txt","x"*n);time.sleep(.05)
        self.assertEqual(self.lives(t),[])
        with patch.object(teams.checkpoints,"save",side_effect=OSError(28,"No space left")):self.until(lambda:(self.see(t)["saved"] or {}).get("error"));time.sleep(1);self.assertEqual(len(self.rows(t,"no_checkpoint")),1)
        self.until(lambda:self.lives(t));self.until(lambda:self.see(t)["saved"]["error"] is None);self.do("stop",t);self.wait(t)
    def test_the_list_can_be_read_while_a_checkpoint_is_written(self):
        # Found by the hosted run of 4.8.0 on Windows: a part file got its real name between two looks of the list.
        self.allow();t=self.make(goal="WRITE");self.go(t);n=self.do("checkpoints",t)["bytes"];self.assertGreater(n,0);real=Path.is_file
        part=self.root/f"private/agents/{t}/checkpoints/objects/.x.part"
        def gone(p,**kw):
            r=real(p,**kw)
            if p.name==part.name and r:p.unlink()
            return r
        part.write_text("half");self.assertEqual(self.do("checkpoints",t)["bytes"],n+4)
        with patch.object(Path,"is_file",gone):self.assertIn(self.do("checkpoints",t)["bytes"],(n,n+4))
        part.unlink(missing_ok=True);self.assertEqual(bytes_of([part,part.parent]),0)
    def test_a_killed_engine_leaves_the_last_one(self):
        self.allow();t=self.make(goal="SLOW")
        code="import sys;sys.path[:0]=[%r,%r]\nimport json,time\nfrom pathlib import Path\nfrom reverseforge import agents,studio,teams\nteams.LIVE.update(look=.1,quiet=.3,every=.5)\nagents.find=lambda p:[sys.executable,%r,p,str(Path(%r)/p)]\ns=studio.Service()\nprint(json.dumps(studio.METHODS['teams.start'].call(s,{'project':%r,'team':%r,'confirmed':True})),flush=True)\ntime.sleep(60)"%(str(Path(__file__).parent.parent),str(Path(__file__).parent),str(Path(__file__).parent/"fake_agent.py"),str(self.base),self.p,t)
        p=subprocess.Popen([sys.executable,"-c",code],stdout=subprocess.PIPE);self.addCleanup(p.stdout.close);self.assertIn(b"started",p.stdout.readline());self.busy(t);self.file(t,"half.txt","kept");self.until(lambda:self.lives(t));p.kill();p.wait()
        v=self.see(t);self.assertEqual((v["state"],v["saved"]["why"]),("interrupted","live"));k=self.lives(t)[0];self.assertEqual((k["ok"],k["files"],self.do("verify",t,checkpoint=k["id"])["bad"]),(True,1,[]))
        if os.name!="nt":os.killpg(self.log("claude")[-1]["pid"],9)

class Killed(unittest.TestCase):
    """The process ends without a word, as after a power cut."""
    def test_in_the_middle_of_a_backup_and_of_a_restore(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            base=Path(t).resolve();root=base/"p";place=base/"disk";place.mkdir();projects.init(root,"demo","Demo",authorized=True);(root/"inputs/a.txt").write_text("one");first=backup.save(root,str(place),authorized=True)
            for n in range(3):(root/f"inputs/big{n}.bin").write_bytes(os.urandom(9*MIB))
            code="import sys,time\nfrom reverseforge import backup,stores\nreal=stores._copy;n=[0]\ndef slow(*a):\n    n[0]+=1\n    if n[0]>1:print('half',flush=True);a=(*a[:-1],[1]);real(*a);time.sleep(60)\n    return real(*a)\nstores._copy=slow\n"
            def kill(more):
                p=subprocess.Popen([sys.executable,"-c",code+more,str(root),str(place),str(base/"copy")],cwd=Path(__file__).resolve().parents[1],stdout=subprocess.PIPE);self.assertEqual(p.stdout.readline().strip(),b"half");time.sleep(1);p.kill();p.wait();p.stdout.close()
            kill("backup.save(sys.argv[1],sys.argv[2],authorized=True)");st=backup._open(root,str(place));self.assertEqual([v["id"] for v in backup.versions(st)["versions"]],[first["id"]]);self.assertEqual(backup.check(st,folder=base)["bad_count"],0)
            second=backup.save(root,str(place),authorized=True);self.assertLess(second["sent"],2*9*MIB+MIB)  # what had arrived was not sent again
            kill("backup.restore(backup.places(sys.argv[2])[0],sys.argv[3],authorized=True)");copy=base/"copy";self.assertFalse((copy/"project.json").exists());r=backup.restore(backup.places(str(place))[0],str(copy),authorized=True);self.assertEqual(r["id"],second["id"]);self.assertEqual(tree(copy),tree(root))

if __name__=="__main__":unittest.main()
