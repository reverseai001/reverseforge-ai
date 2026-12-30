"""v4.4.0: a development that goes on after anything: steps, checkpoints, pause, repeat, handover, two versions of a file, and quotas.
The two programs are stand-ins (fake_agent.py). The engine, its files, its locks and the ends of processes are real."""
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
from reverseforge import checkpoints,quota,studio,teams
from test_v330 import BAD,OK,Team

PLAN="""The work has two parts.

STEP 1: Write the notes
AFTER: none
CHECK: both files exist
PART: first note
PART: second note
STEP 2: WRITE the summary
AFTER: 1
CHECK: the summary names both
"""
class Dev(Team):
    def file(self,t,name,text,role="build"):
        p=self.root/"runs/agents"/self.see(t)["chats"][role]/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text,encoding="utf-8",newline="\n");return p
    def folder(self,t):return self.root/"runs/agents"/self.see(t)["chats"]["build"]
    def marks(self,t):return self.do("checkpoints",t)["checkpoints"]
    def state(self,t):return self.root/"private/agents"/t/"team.json"
    def busy(self,t,who="claude",n=1):
        end=time.monotonic()+20
        while len(self.texts(who))<n:self.assertLess(time.monotonic(),end);time.sleep(0.02)
    def step(self,t,n,what,text=""):return self.call("teams.step",project=self.p,team=t,step=n,what=what,text=text)
    def quota(self,used,profile="claude",**kw):
        now=int(time.time());self.s.chats.usage.keep(profile,"w",{"windows":[{"name":None,"used_percent":used,"minutes":300,"resets_at":now+3600,"observed_at":now,**kw}],"plan":None,"reached":False,"observed_at":now})

class StepTests(Dev):
    def test_a_plan_is_worked_off_step_by_step(self):
        self.allow();self.script("codex",PLAN,OK,BAD,OK);self.script("claude","Done.\nPART 1: done\nPART 2: open, no time\nTEST (passed): both files read back\nTEST (not run): on Windows","Summary","Better");t=self.make(goal="Notes",members={"plan":"codex","build":"claude","review":"codex"});self.go(t)
        v=self.do("plan",t,agree=True);self.assertEqual([(s["title"],s["after"],s["check"],[p["title"] for p in s["parts"]],s["shown"]) for s in v["steps"]],[("Write the notes",[],"both files exist",["first note","second note"],"todo"),("WRITE the summary",[1],"the summary names both",[],"waits")])
        v=self.go(t);self.assertEqual((v["state"],v["problem"],[s["state"] for s in v["steps"]]),("ready",None,["done","done"]));one,two=v["steps"]
        self.assertEqual([(p["state"],p["why"]) for p in one["parts"]],[("done",""),("open","no time")]);self.assertEqual((one["proof"]["by"],one["proof"]["round"],two["proof"]["round"],two["rounds"]),("codex",1,2,2))
        self.assertEqual([(x["result"],x["text"],x["step"],x["by"]) for x in v["tests"]],[("passed","both files read back",1,"claude"),("not run","on Windows",1,"claude")])
        self.assertEqual([f["path"] for f in v["result"]],["note0.txt","note1.txt"]);self.assertEqual(self.do("accept",t)["status"],"accepted")
        # The agent that goes on is not told again what it knows already.
        first,second,third=self.texts("claude");self.assertIn("<task>",first);self.assertIn("Step 1: Write the notes",first);self.assertNotIn("<task>",second);self.assertIn("Step 2: WRITE the summary",second);self.assertIn("note1.txt has no title",third);self.assertLess(len(second),900)
    def test_only_new_files_are_reviewed_again(self):
        self.allow();self.script("codex",OK,OK);t=self.make(goal="Two",steps=[{"title":"WRITE notes"},{"title":"More","after":[1]}]);send=self.s.chats.send
        def more(root,chat,text,files=(),handed=(),**kw):
            if "Step 2: More" in text and not handed and "reviewer" not in text and "review this step" not in text:(root/"runs/agents"/chat/"third.txt").write_text("new")
            return send(root,chat,text,files,handed=handed,**kw)
        with patch.object(self.s.chats,"send",more):v=self.go(t)
        self.assertEqual((v["state"],[f["path"] for f in v["result"]]),("ready",["note0.txt","note1.txt","third.txt"]));a,b=self.texts("codex");self.assertIn('<file name="note0.txt"',a);self.assertNotIn('<file name="note0.txt"',b);self.assertIn('<file name="third.txt"',b);self.assertIn("Unchanged since they were approved: note0.txt, note1.txt",b)
        s=v["steps"][1];self.assertEqual(self.do("compare",t,before=s["from"],after=s["to"])["files"],[{"path":"third.txt","change":"added","before":None,"after":3}])
    def test_the_last_check_sees_everything(self):
        self.allow();self.script("codex",OK,"Missing title\nVERDICT: CHANGES",OK,OK);t=self.make(goal="All",members={**self.MEMBERS,"check":"codex"},steps=[{"title":"WRITE notes"}]);v=self.go(t);self.assertEqual((v["state"],v["problem"]),("ready",None));self.assertEqual([r["role"] for r in self.rows(t,"step")],["build","review","check","build","review","check"]);self.assertEqual(len(v["result"]),2)
    def test_failed_skipped_added_and_repeated(self):
        self.allow();self.script("codex",*[BAD]*2);t=self.make(goal="X",rounds=1,steps=[{"title":"WRITE a"},{"title":"b","after":[1]},{"title":"c"}]);v=self.go(t);self.assertEqual((v["reason"],v["step"]),("rounds",1))
        v=self.step(t,1,"fail",text="Later");self.assertEqual([s["shown"] for s in v["steps"]],["failed","blocked","todo"]);self.script("codex",OK);v=self.go(t);self.assertEqual((v["state"],v["reason"],[s["shown"] for s in v["steps"]]),("paused","blocked",["failed","blocked","done"]));self.assertIn("Later",self.texts("claude")[-1])
        self.assertEqual(self.go(t)["reason"],"blocked")
        self.step(t,1,"repeat",text="Use a title");self.script("codex",OK,OK);v=self.go(t);self.assertEqual((v["state"],[s["state"] for s in v["steps"]]),("ready",["done"]*3));self.assertTrue(any("Use a title" in x for x in self.texts("claude")))
        v=self.do("add",t,title="d",check="there",after=[3],parts=["one"]);self.assertEqual((v["state"],v["steps"][3]["id"],v["steps"][3]["shown"]),("paused",4,"todo"));v=self.step(t,3,"repeat");self.assertTrue(all(s["stale"] is False for s in v["steps"]));self.step(t,4,"skip");self.script("codex",OK);v=self.go(t);self.assertEqual((v["state"],[s["state"] for s in v["steps"]]),("ready",["done","done","done","skipped"]))
        v=self.step(t,1,"repeat");self.assertEqual([s["stale"] for s in v["steps"]],[False,True,False,False])
        for n,w in ((9,"repeat"),(4,"skip"),(1,"boss")):self.assertRaises(ValueError,self.step,t,n,w)
        self.assertRaises(ValueError,self.do,"add",t,title="e",after=[9])
    def test_reading_a_plan(self):
        r=teams.parse_steps("**STEP 1: A**\nAFTER: 2, 1, 9\n### STEP 7: B\n- AFTER: 1\n- CHECK: seen\n- PART: x");self.assertEqual([(s["id"],s["title"],s["after"],s["check"],len(s["parts"])) for s in r],[(1,"A",[],"",0),(2,"B",[1],"seen",1)])
        for x in ("1. Write","STEP 1: a\nSTEP 1: b",""):self.assertEqual(teams.parse_steps(x),[])
        self.assertEqual(len(teams.parse_steps("\n".join(f"STEP {i}: x" for i in range(1,90)))),teams.MOST_STEPS)

class CheckpointTests(Dev):
    def ready(self,**kw):self.allow();self.script("codex",OK);t=self.make(**kw);self.assertEqual(self.go(t)["state"],"ready");return t
    def test_restore_keeps_everything(self):
        t=self.ready();rows=self.marks(t);self.assertEqual([r["why"] for r in rows],["reviewed","built"]);old=self.see(t)["chats"]["build"];self.file(t,"note1.txt","changed");self.file(t,"sub/new.txt","new")
        self.assertEqual({f["path"]:f["change"] for f in self.do("compare",t,before=rows[0]["id"])["files"]},{"note1.txt":"changed","sub/new.txt":"added"});d=self.do("diff",t,before=rows[0]["id"],after="now",path="note1.txt");self.assertIn("-hi\n+changed",d["text"]);self.assertIn("+new",self.do("diff",t,before=rows[0]["id"],after="now",path="sub/new.txt")["text"])
        v=self.do("restore",t,checkpoint=rows[0]["id"]);self.assertEqual(v["state"],"ready");self.assertNotEqual(v["chats"]["build"],old);self.assertEqual([x["chat"] for x in v["past"] if x["role"]=="build"],[old])
        self.assertEqual({p.name:p.read_text() for p in self.folder(t).iterdir()},{"note0.txt":"hi","note1.txt":"hi"});self.assertEqual((self.root/"runs/agents"/old/"note1.txt").read_text(),"changed");self.assertEqual(self.do("compare",t,before=rows[0]["id"])["files"],[])
        back=self.marks(t)[0];self.assertEqual(back["why"],"before_restore");self.do("restore",t,checkpoint=back["id"]);self.assertEqual((self.folder(t)/"sub/new.txt").read_text(),"new")
        self.do("restore",t,checkpoint=rows[0]["id"]);self.assertEqual(len(self.do("accept",t)["files"]),2);self.assertRaisesRegex(ValueError,"ended",self.do,"restore",t,checkpoint=rows[0]["id"])
    def test_a_whole_version_of_a_file(self):
        t=self.ready();k=self.marks(t)[0]["id"];self.file(t,"note1.txt","one\ntwo");see=lambda which,path="note1.txt",before=k:self.do("diff",t,before=before,after="now",path=path,whole=which)
        self.assertEqual(see("before"),{"path":"note1.txt","text":"hi","cut":False,"lines":1});self.assertEqual((see("after")["text"],see("after")["lines"]),("one\ntwo",2))
        self.file(t,"new.txt","x\n"*300_000);r=see("after","new.txt");self.assertEqual((r["cut"],r["lines"],r["text"].count("\n")+1),(True,300_000,200_000));self.assertRaisesRegex(ValueError,"not in this version",see,"before","new.txt")
        (self.folder(t)/"b.bin").write_bytes(b"\0\1");self.assertEqual(see("after","b.bin"),{"path":"b.bin","text":None,"cut":False,"lines":None})
    def test_go_on_from_an_older_one(self):
        t=self.ready();built=self.marks(t)[1];v=self.do("restore",t,checkpoint=built["id"]);self.assertEqual((v["state"],v["reason"],v["next"]),("paused","restored","review"));self.script("codex",OK);self.assertEqual(self.go(t)["state"],"ready")
        self.do("change",t,text="More");self.script("codex",OK);self.assertEqual(self.go(t)["state"],"ready");self.assertIn("Its files lie in your folder",self.texts("claude")[-1])
    def test_damaged_and_missing(self):
        t=self.ready();k=self.do("checkpoint",t,title="Before the test")["id"];rows=self.marks(t);self.assertEqual((rows[0]["id"],rows[0]["title"],rows[0]["by"]),(k,"Before the test","person"));base=self.root/"private/agents"/t/"checkpoints";p=base/f"{k}.json"
        p.write_text(p.read_text(encoding="utf-8").replace("Before","After"),encoding="utf-8",newline="\n");self.assertEqual(self.marks(t)[0],{"id":k,"n":3,"ok":False});self.assertRaisesRegex(ValueError,"damaged",self.do,"restore",t,checkpoint=k)
        good=rows[1]["id"];o=next((base/"objects").iterdir());o.write_bytes(b"xx");self.assertEqual(len(self.do("verify",t,checkpoint=good)["bad"]),2);before=self.see(t);self.assertRaisesRegex(ValueError,"missing or damaged",self.do,"restore",t,checkpoint=good);self.assertEqual(self.see(t),before)
        p.unlink();self.assertRaisesRegex(ValueError,"does not exist",self.do,"restore",t,checkpoint=k);p.write_text("{",encoding="utf-8",newline="\n");self.assertFalse(self.marks(t)[0]["ok"])
        # The next one repairs the content, because the file itself is still there.
        self.do("checkpoint",t);self.assertEqual(self.do("verify",t,checkpoint=good)["bad"],[])
    def test_contents_are_kept_once_and_only_a_person_deletes(self):
        t=self.ready();base=self.root/"private/agents"/t/"checkpoints/objects";self.assertEqual(len(list(base.iterdir())),1);self.file(t,"big.txt","x"*5000);k=self.do("checkpoint",t)["id"];self.assertEqual(self.do("checkpoints",t)["bytes"],5002);self.assertEqual(self.do("forget",t,checkpoint=k),{"removed":k,"freed":5000});self.assertEqual(len(list(base.iterdir())),1);self.assertRaises(ValueError,self.do,"forget",t,checkpoint=k)
    def test_an_interrupted_checkpoint_changes_nothing(self):
        t=self.ready();n=len(self.marks(t));self.file(t,"new.txt","1")
        with patch.object(checkpoints.stores,"_write",side_effect=OSError(28,"No space left")):self.assertRaisesRegex(ValueError,"No space left",self.do,"checkpoint",t)
        self.assertEqual((len(self.marks(t)),[p.name for p in (self.root/"private/agents"/t/"checkpoints/objects").iterdir() if p.name.startswith(".")]),(n,[]));self.assertEqual(self.do("verify",t,checkpoint=self.marks(t)[0]["id"])["bad"],[])
        # Work goes on when a checkpoint cannot be made, and it is told.
        self.do("change",t,text="x");self.script("codex",OK)
        with patch.object(checkpoints,"save",side_effect=OSError(28,"No space left")):self.assertEqual(self.go(t)["state"],"ready")
        self.assertIn("No space left",self.rows(t,"no_checkpoint")[0]["text"])
    def test_a_task_whose_state_is_damaged(self):
        t=self.ready();p=self.state(t);self.file(t,"after.txt","made later");p.write_text(p.read_text(encoding="utf-8")[:200],encoding="utf-8",newline="\n");l=self.call("teams.list",project=self.p);self.assertEqual((l["damaged"],l["broken"][0]["id"],l["broken"][0]["checkpoint"] is not None),(1,t,True))
        v=self.do("recover",t);self.assertEqual(v["state"],"ready");self.assertTrue((self.folder(t)/"after.txt").is_file());self.assertTrue(any("damaged-" in q.name for q in p.parent.iterdir()));self.assertRaisesRegex(ValueError,"can be read",self.do,"recover",t);self.assertEqual(self.do("accept",t)["status"],"accepted")
        u=self.make();self.state(u).unlink();self.assertRaisesRegex(ValueError,"no whole checkpoint",self.do,"recover",u)
    def test_a_task_of_an_older_version(self):
        self.allow();self.script("codex",OK);t=self.make();p=self.state(t);d=json.loads(p.read_text(encoding="utf-8"))
        for k in teams._MORE:d.pop(k)
        p.write_text(json.dumps(d),encoding="utf-8",newline="\n");self.assertEqual(self.go(t)["state"],"ready")

class ControlTests(Dev):
    def test_pause_waits_for_the_answer(self):
        self.allow();self.script("codex",OK);t=self.make();send=self.s.chats.send;got=[]
        def then(*a,**k):r=send(*a,**k);got.append(self.do("pause",t));self.assertTrue(self.see(t)["ending"]);got.append(self.do("checkpoint",t,title="Now"));return r
        with patch.object(self.s.chats,"send",then):v=self.go(t)
        self.assertEqual((v["state"],v["reason"],v["next"],[g["status"] for g in got]),("paused","paused","review",["pausing","later"]));self.assertEqual(self.rows(t,"ended"),[]);self.assertEqual({(r["why"],r["title"]) for r in self.marks(t)},{("built",""),("person","Now")});self.assertRaises(ValueError,self.do,"pause",t);self.assertEqual(self.go(t)["state"],"ready")
    def test_stop_at_once_and_go_on(self):
        self.allow();t=self.make(goal="SLOW");self.do("start",t);self.busy(t);self.do("stop",t);v=self.wait(t);self.assertEqual((v["reason"],self.marks(t)[0]["why"]),("stopped","stopped"));p=self.state(t);d=json.loads(p.read_text(encoding="utf-8"));d["goal"]="Quick";p.write_text(json.dumps(d),encoding="utf-8",newline="\n");self.script("codex",OK);self.assertEqual(self.go(t)["state"],"ready")
    def test_a_handover_between_both_programs(self):
        self.allow();self.script("codex",OK);t=self.make(goal="Two",steps=[{"title":"WRITE notes"},{"title":"Finish","check":"HALT","after":[1]}]);send=self.s.chats.send
        def first(root,chat,text,files=(),handed=(),**kw):
            if "HALT" in text:self.s.teams.active[(str(self.root),t)]["stop"].set()
            return send(root,chat,text,files,handed=handed,**kw)
        with patch.object(self.s.chats,"send",first):v=self.go(t)
        self.assertEqual((v["state"],v["step"]),("paused",2));old=v["chats"]["build"];v=self.do("hand",t,profile="codex",text="Mind the title");self.assertEqual(v["members"]["build"],"codex");self.script("codex","Finished",OK);n=len(self.texts("codex"));v=self.go(t);self.assertEqual((v["state"],v["problem"]),("ready",None))
        told=self.texts("codex")[n];self.assertTrue(all(x in told for x in ("<task>\nTwo","Step 1: WRITE notes: done, approved by codex","Step 2: Finish","work of another agent","Mind the title","note0.txt")),told);self.assertNotIn(old,told)
        self.assertEqual([x["chat"] for x in v["past"]],[old]);self.assertEqual((self.folder(t)/"note0.txt").read_text(),"hi");self.assertEqual(len(self.call("chats.show",project=self.p,chat=old)["events"])>0,True);self.assertIn(old,self.s.teams.holding(self.root))
        # And back, only for one step; the account of the others stays.
        self.step(t,2,"repeat");self.do("hand",t,profile="claude",step=2);self.script("claude","Again");self.script("codex",OK);v=self.go(t);self.assertEqual((v["state"],v["members"]["build"],len(v["past"])),("ready","codex",2));self.assertIn("work of another agent",self.texts("claude")[-1]);self.assertRaises(ValueError,self.do,"hand",t,profile="claude",step=2)
        secrets=json.dumps(json.loads(self.state(t).read_text(encoding="utf-8"))).lower();self.assertFalse(any(x in secrets for x in ("token\":","session\":","authorization")))
    def test_a_new_conversation_of_the_same_account(self):
        self.allow();t=self.make(goal="LIMIT");v=self.go(t);self.assertEqual(v["reason"],"limit");old=v["chats"]["build"];self.do("hand",t,profile="claude");v=self.go(t,anyway=True);self.assertNotEqual(v["chats"]["build"],old)
    def test_the_engine_is_killed_in_the_middle(self):
        """A real process of the engine, ended from outside while the agent answers. Another one goes on."""
        self.allow();t=self.make(goal="Kill",steps=[{"title":"WRITE notes"},{"title":"Second","check":"SLOW","after":[1]}]);self.script("codex",OK,OK)
        code="import sys;sys.path[:0]=[%r,%r]\nimport json,time\nfrom pathlib import Path\nfrom reverseforge import agents,studio\nagents.find=lambda p:[sys.executable,%r,p,str(Path(%r)/p)]\ns=studio.Service()\nprint(json.dumps(studio.METHODS['teams.start'].call(s,{'project':%r,'team':%r,'confirmed':True})),flush=True)\ntime.sleep(60)"%(str(Path(__file__).parent.parent),str(Path(__file__).parent),str(Path(__file__).parent/"fake_agent.py"),str(self.base),self.p,t)
        p=subprocess.Popen([sys.executable,"-c",code],stdout=subprocess.PIPE,env={**os.environ});self.addCleanup(p.stdout.close);self.assertIn(b"started",p.stdout.readline());self.busy(t,n=2);self.assertRaisesRegex(ValueError,"working",self.do,"start",t);p.kill();p.wait()
        v=self.see(t);self.assertEqual((v["state"],[s["state"] for s in v["steps"]],v["step"]),("interrupted",["done","doing"],2));self.assertTrue(all(r["ok"] for r in self.marks(t)));f=self.state(t);d=json.loads(f.read_text(encoding="utf-8"));d["steps"][1]["check"]="Quick";f.write_text(json.dumps(d),encoding="utf-8",newline="\n")
        # On Linux the program of the agent can live a little longer than the engine. It still has the lock of its conversation, so nobody else writes in its folder.
        if os.name!="nt":
            pid=self.log("claude")[-1]["pid"];v=self.go(t);self.assertEqual(v["state"],"paused");self.assertRegex(v["problem"],"Wait for the answer|still answering");self.assertEqual(len(self.texts("claude")),2);os.killpg(pid,9)
        end=time.monotonic()+20
        while (v:=self.go(t))["state"]!="ready":self.assertLess(time.monotonic(),end,v);time.sleep(0.2)
        self.assertIn("interrupted",[r["why"] for r in self.marks(t)]);self.assertIn("cut off",self.texts("claude")[-1])

class SameFileTests(Dev):
    def two(self):
        self.allow();self.script("codex",OK,OK);a=self.make();self.go(a);self.file(a,"note0.txt","version A");self.do("change",a,text="x");self.script("codex",OK);self.go(a);self.file(a,"note0.txt","version A")
        d=self.s.teams._load(self.root,a);d["made"]["note0.txt"]["sha256"]=checkpoints.stream_hash(self.folder(a)/"note0.txt")["sha256"];self.s.teams._save(self.root,d);b=self.make(goal="Other");self.script("codex",OK);self.go(b);self.file(b,"note0.txt","version B");self.do("change",b,text="y");self.script("codex",OK);self.go(b);return a,b
    def test_two_versions_do_not_enter_unseen(self):
        a,b=self.two();self.assertEqual(self.see(a)["conflicts"],[]);c=self.see(b)["conflicts"];self.assertEqual([(x["path"],x["team"]) for x in c],[("note0.txt",a)]);self.assertRaisesRegex(ValueError,"own version of note0.txt",self.do,"accept",b)
        v=self.do("join",b,together=True);self.assertEqual((v["state"],v["next"]),("paused","build"));self.script("codex",OK);self.script("claude","Joined");v=self.go(b);self.assertEqual((v["state"],v["problem"],v["conflicts"]),("ready",None,[]));self.assertIn("(version of the other task)",self.texts("claude")[-1]);self.assertEqual(self.do("accept",b)["status"],"accepted")
    def test_both_stay_if_the_person_says_so(self):
        a,b=self.two();self.assertEqual(self.do("join",b,together=False)["conflicts"],[]);self.assertEqual(self.do("accept",b)["status"],"accepted");self.assertRaises(ValueError,self.do,"join",b,together=False);self.assertEqual(self.rows(b,"keep_both")[0]["files"],["note0.txt"])
    def test_an_ended_task_holds_nothing(self):
        a,b=self.two();self.do("finish",a);self.assertEqual(self.see(b)["conflicts"],[])
    def test_one_at_a_time_enters_the_project(self):
        self.allow();self.script("codex",OK,OK);ts=[self.make(goal=g) for g in ("WRITE 1","WRITE 2")]
        for t in ts:self.go(t)
        inside=[0,0];real=self.s.teams.conflicts
        def look(*a):inside[0]+=1;inside[1]=max(inside);time.sleep(0.1);inside[0]-=1;return real(*a)
        with patch.object(self.s.teams,"conflicts",look):
            w=[threading.Thread(target=self.s.teams.accept,args=(self.root,t)) for t in ts];[x.start() for x in w];[x.join() for x in w]
        self.assertEqual(inside[1],1);self.assertEqual([self.see(t)["state"] for t in ts],["accepted"]*2)

class QuotaTests(Dev):
    def test_stops_before_the_limit_and_keeps_the_work(self):
        self.s.teams.fresh=lambda p:None  # only what an answer tells; the question before it is in test_v484
        self.allow();self.script("codex",OK);self.assertEqual(self.call("agents.alerts"),quota.USUAL);self.call("agents.alert_set",warn=30,stop=40);t=self.make();v=self.go(t)  # the stand-in tells 42 % while it builds
        self.assertEqual((v["state"],v["next"]),("ready","review"));self.do("change",t,text="more")
        self.assertRaisesRegex(ValueError,"at its limit",self.do,"start",t);self.assertEqual(self.call("agents.alert_set",warn=30),{"warn":30,"stop":None});self.script("codex",OK);v=self.go(t);self.assertEqual(v["state"],"ready");self.assertIn((42.0,"claude"),[(r["used_percent"],r["account"]) for r in self.rows(t,"quota_near")]);self.assertEqual(self.marks(t)[0]["why"],"reviewed")
    def test_a_run_pauses_between_two_answers(self):
        self.s.teams.fresh=lambda p:None  # only what an answer tells; the question before it is in test_v484
        self.allow();self.call("agents.alert_set",warn=30,stop=40);self.script("codex",OK,OK);t=self.make(steps=[{"title":"WRITE a"},{"title":"b"}]);v=self.go(t);self.assertEqual((v["state"],v["reason"],v["quota"]["used_percent"],v["quota"]["profile"],[s["state"] for s in v["steps"]]),("paused","quota",42.0,"claude",["done","doing"]));self.assertEqual(len(self.texts("claude")),1)
        self.assertEqual(self.go(t,anyway=True)["state"],"ready")  # the person decides, and it counts until the window starts again
    def test_a_reached_limit_starts_nothing(self):
        self.allow();self.quota(100);t=self.make();self.assertRaisesRegex(ValueError,"at its limit",self.do,"start",t);self.assertEqual(self.log("claude"),[]);self.do("hand",t,profile="codex");self.script("codex","Built",OK);self.assertEqual(self.go(t)["state"],"ready");self.assertEqual(self.log("claude"),[])
    def test_old_and_unknown_numbers_are_no_limit(self):
        now=time.time();near=lambda **w:quota.near({"windows":[{"name":None,"minutes":300,"used_percent":99,"resets_at":None,"observed_at":now,**w}],"observed_at":now},{"warn":80,"stop":95},now)
        self.assertEqual(near()["level"],"stop");self.assertEqual(near(used_percent=85)["level"],"warn");self.assertEqual(near(used_percent=None,reached=True)["level"],"reached")
        for w in ({"used_percent":None},{"resets_at":now-1},{"observed_at":now-99999},{"used_percent":10},{"minutes":None}):self.assertIsNone(near(**w),w)
        for a in ({"warn":9},{"warn":90,"stop":80},{"stop":101}):self.assertRaises(ValueError,self.call,"agents.alert_set",**a)
        p=self.s.chats.usage.base/"alerts.json";p.parent.mkdir(parents=True,exist_ok=True);p.write_text("{",encoding="utf-8",newline="\n");self.assertEqual(self.call("agents.alerts"),quota.USUAL)

if __name__=="__main__":unittest.main()
