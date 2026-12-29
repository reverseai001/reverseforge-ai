"""4.7: what a person clears, archives and deletes, and what must stay. Processes, locks and files are real."""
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
from reverseforge import diagnostics as d,flow,tidy
from test_v330 import OK
from test_v400 import Work
from test_v430 import Base

class Logs(Base):
    def events(self,**kw):return [r["e"] for r in self.rows(**kw)]
    def test_by_filter_and_the_rest_stays(self):
        d.begin("engine");d.log("INFO","a.one",part="games",project="p"*32);d.log("ERROR","a.two",part="games");d.log("INFO","a.three",part="drive");ref=self.rows(part="drive")[0]["ref"]
        p=d.clear_plan(level="INFO",part="games");self.assertEqual((p["rows"],p["parts"]),(2,{"games":2}));self.assertGreater(p["bytes"],100);self.assertEqual(len(self.events(part="games")),2)  # a look changes nothing
        time.sleep(.005);d.log("INFO","a.later",part="games");r=d.clear(until=p["until"],level="INFO",part="games");self.assertEqual((r["rows"],r["waiting"]),(2,False));self.assertEqual(self.events(part="games"),["a.later"])  # what came after the look was not chosen
        self.assertEqual(d.around(ref)["row"]["e"],"a.three");self.assertNotIn("a.two",json.dumps(d.summary(0)));self.assertIn("logs.cleared",self.events());self.assertFalse((d.folder()/"cleared.json").exists());self.assertNotIn(b"a.two",b"".join(p.read_bytes() for p in d.folder().glob("*.jsonl")))
        d.log("INFO","a.after");self.assertIn("a.after",self.events());self.assertEqual(d.clear_plan(text="a.three")["rows"],1);self.assertEqual(d.clear_plan(project="p"*32)["rows"],0)
    def test_all_and_old_ones(self):
        d.begin("engine");d.log("INFO","old.one");d.end();f=next(d.folder().glob("*.jsonl"));rows=[json.loads(x) for x in f.read_text().splitlines()]
        for r in rows:r["t"]-=10*86400
        f.write_text("".join(json.dumps(r)+"\n" for r in rows)+'{"broken');d.begin("engine");d.log("INFO","new.one");p=d.clear_plan(older=7*86400);self.assertEqual(p["rows"],len(rows));d.clear(until=p["until"],older=7*86400);self.assertNotIn("old.one",self.events());self.assertIn("new.one",self.events())
        d.clear(until=time.time());self.assertEqual(self.events(),["logs.cleared"]);self.assertEqual(d.summary(0)["levels"],{"INFO":1})
    def test_another_program_that_still_writes(self):
        p=subprocess.Popen([sys.executable,"-c","import sys\nfrom reverseforge import diagnostics as d\nd.begin('worker');d.log('INFO','w.one');print('up',flush=True)\nfor l in sys.stdin:\n    d.log('INFO','w.'+l.strip());print('ok',flush=True)\nd.end()"],cwd=Path(__file__).resolve().parents[1],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True);self.addCleanup(p.stdout.close);self.assertEqual(p.stdout.readline(),"up\n")
        d.begin("engine");r=d.clear(until=time.time());self.assertTrue(r["waiting"]);self.assertNotIn("w.one",self.events());p.stdin.write("two\n");p.stdin.flush();p.stdout.readline();self.assertIn("w.two",self.events());self.assertNotIn("w.one",self.events());self.assertNotIn("w.one",json.dumps(d.summary(0)))
        raw=lambda:b"".join(x.read_bytes() for x in d.folder().glob("*.jsonl"));self.assertIn(b"w.one",raw());p.stdin.close();p.wait(10);d.sweep();self.assertNotIn(b"w.one",raw());self.assertIn(b"w.two",raw());self.assertFalse((d.folder()/"cleared.json").exists());self.assertIn("w.two",self.events())
    def test_a_report_does_not_come_back(self):
        self.run_("d.begin('worker');d.log('INFO','w.last');os._exit(3)");d.begin("engine");d.notice();self.assertEqual(len(d.crashes()),1);self.assertEqual(d.clear_plan(text="w.last")["reports"],0);p=d.clear_plan(part="worker",since=time.time()-60);self.assertEqual(p["reports"],1)
        d.clear(until=p["until"],part="worker",since=time.time()-60);self.assertEqual((d.crashes(),d.notice(),d.crashes()),([],[],[]))
        self.run_("d.begin('worker');d.log('INFO','w.new');os._exit(3)");self.assertEqual(len(d.notice()),1)
    def test_nothing_is_lost_while_others_write_and_when_a_file_is_held(self):
        d.begin("engine");stop=threading.Event();n=[0]
        def write():
            while not stop.is_set():d.log("INFO","keep.it",part="drive",data={"i":n[0]});n[0]+=1;time.sleep(.001)
        t=threading.Thread(target=write);t.start()
        for _ in range(10):d.log("INFO","go.away",part="games");d.clear(until=time.time(),part="games")
        stop.set();t.join();self.assertEqual(sorted(r["data"]["i"] for r in d.search(part="drive",limit=10**6)["rows"]),list(range(n[0])));self.assertEqual(self.events(part="games"),[])
        d.log("INFO","held.one",part="games")
        with patch.object(d.os,"replace",side_effect=self.held()):r=d.clear(until=time.time(),part="games")
        self.assertTrue(r["waiting"]);self.assertEqual(self.events(part="games"),[]);d.sweep();self.assertFalse((d.folder()/"cleared.json").exists())
    @staticmethod
    def held():
        real=os.replace
        def f(a,b):
            if str(b).endswith(".jsonl"):raise PermissionError(13,"held")
            return real(a,b)
        return f

class Tasks(Work):
    """Searches of mods, teams, conversations and the queue: archived or deleted by the person, one or many."""
    def clear(self,items,**kw):
        p=self.call("tidy.plan",project=self.p,items=items,**kw);return p,self.call("tidy.remove",project=self.p,items=items,approve=p["approve"],**kw)
    def done(self):
        self.allow();self.script("codex",OK);t=self.make();self.assertEqual(self.go(t)["state"],"ready");self.do("accept",t);return t
    def talks(self):return {c["id"] for c in self.call("chats.list",project=self.p)["chats"]}
    def names(self):return {t["id"] for t in self.call("teams.list",project=self.p)["teams"]},{w["id"] for w in self.w("list")["works"]}
    def test_a_team_goes_and_the_rest_is_a_choice(self):
        a,b=self.done(),self.done();chats=set(self.s.teams.chats_of(self.root,a));before=self.call("chats.tokens",project=self.p);files=self.call("files.list",project=self.p)["files"]
        p,r=self.clear([a]);self.assertEqual((p["remove"][0]["checkpoints"]>0,p["chats"]["count"],p["chats"]["goes"],p["chats"]["written"],p["chats"]["written_bytes"]),(True,2,[],2,4));self.assertEqual((r["removed"],r["chats"],r["kept"],r["left"]),([a],[],[],0))
        self.assertEqual(self.names()[0],{b});self.assertFalse((self.root/"private/agents"/a).exists());self.assertLessEqual(chats,self.talks());self.assertEqual(self.call("files.list",project=self.p)["files"],files)  # what entered the project stays
        self.assertRaisesRegex(ValueError,"Unknown team",self.do,"show",a);self.assertEqual(self.call("teams.list",project=self.p)["damaged"],0);after=self.call("chats.tokens",project=self.p);self.assertEqual([(x["id"],x["answers"]) for x in after["tasks"]],[(x["id"],x["answers"]) for x in before["tasks"]])
        mine=self.s.teams.chats_of(self.root,b);work=[self.root/"runs/agents"/c for c in mine];p,r=self.clear([b],chats=True);self.assertEqual(set(r["chats"]),set(mine));self.assertTrue(any(w.is_dir() for w in work));self.assertFalse(self.talks()&set(mine))
        c=self.done();mine=self.s.teams.chats_of(self.root,c);p,r=self.clear([c],chats=True,written=True);self.assertFalse(any((self.root/"runs/agents"/x).exists() for x in mine));self.assertEqual(r["left"],0);self.assertRaisesRegex(ValueError,"only together",self.call,"tidy.plan",project=self.p,items=[c],written=True)
    def test_what_works_or_is_needed_stays(self):
        self.allow();t=self.make(goal="SLOW");self.do("start",t);self.busy_(t);self.addCleanup(lambda:self.wait(t));self.addCleanup(lambda:self.do("stop",t));p=self.call("tidy.plan",project=self.p,items=[t]);self.assertEqual((p["remove"],p["kept"][0]["why"],p["approve"]),([],"running",None))
        self.assertEqual(self.call("tidy.archive",project=self.p,items=[t],archived=True)["kept"][0]["why"],"running")
        u=self.done();w=self.new();d=self.s.workshop._load(self.root,w);d["runs"]=[{"kind":"team","team":u,"step":"s1","plan":"x"},{"kind":"job","job":"J-"+"0"*24,"queue":"local","type":"inspect","step":"s2","plan":"x"}];self.s.workshop._save(self.root,d)
        p=self.call("tidy.plan",project=self.p,items=[u]);self.assertEqual([(k["why"],k["of"]) for k in p["kept"]],[("work","Meu HUD")]);self.w("close",work=w);p,r=self.clear([u]);self.assertEqual(r["removed"],[u]);self.assertEqual([x["state"] for x in self.shown(w)["runs"]],["deleted","deleted"])
        stale=self.call("tidy.plan",project=self.p,items=[w]);self.call("workshop.create",project=self.p,kind="new",fields={"name":"x","goal":"y"});(self.root/"private/workshop"/w/"more.txt").write_text("new");self.assertRaisesRegex(ValueError,"list changed",self.call,"tidy.remove",project=self.p,items=[w],approve=stale["approve"])
    def busy_(self,t):
        end=time.monotonic()+20
        while not self.texts("claude"):self.assertLess(time.monotonic(),end);time.sleep(.02)
    def test_searches_in_one_go_and_archive(self):
        a,b,c=self.new(),self.new(name="Dois"),self.new(name="Tres");self.look(a);self.assertEqual(self.call("tidy.archive",project=self.p,items=[a,c],archived=True)["changed"],2);self.assertEqual({w["id"]:w["archived"] for w in self.w("list")["works"]},{a:True,b:False,c:True});self.call("tidy.archive",project=self.p,items=[c],archived=False)
        p,r=self.clear([a,b]);self.assertEqual({x["id"]:x["found"] for x in p["remove"]},{a:2,b:0});self.assertEqual((set(r["removed"]),self.names()[1]),({a,b},{c}));self.assertEqual(self.w("list")["damaged"],0);self.assertRaisesRegex(ValueError,"Unknown work",self.shown,a)
    def test_an_archived_task_does_not_ask(self):
        self.allow();self.script("codex",OK);t=self.make();self.go(t);rows=lambda:[r["id"] for r in self.call("activity.now")["rows"]];self.assertIn(t,rows());self.call("tidy.archive",project=self.p,items=[t],archived=True);self.assertNotIn(t,rows());self.do("change",t,text="more");self.script("codex",OK);self.go(t);self.assertFalse(self.see(t)["archived"])
    def test_an_open_file_and_a_restart(self):
        w=self.new();f=self.root/"private/workshop"/w;real=tidy.shutil.rmtree
        with patch.object(tidy.shutil,"rmtree",side_effect=PermissionError(13,"open")):_,r=self.clear([w])
        self.assertEqual((r["removed"],r["left"],self.names()[1],self.w("list")["damaged"]),([w],1,set(),0));self.assertTrue(f.exists());v=self.new(name="Dois");self.clear([v]);self.assertFalse(f.exists())
        w=self.new()
        with patch.object(tidy.os,"replace",side_effect=PermissionError(13,"open")):_,r=self.clear([w])
        self.assertEqual((r["removed"],r["kept"][0]["why"],self.names()[1]),([],"open",{w}))
    def test_a_link_is_not_followed(self):
        w=self.new();out=self.base/"mine";out.mkdir();(out/"keep.txt").write_text("k")
        try:os.symlink(out,self.root/"private/workshop"/w/"link",target_is_directory=True)
        except OSError:self.skipTest("no links here")
        self.clear([w]);self.assertEqual((out/"keep.txt").read_text(),"k");self.assertFalse((self.root/"private/workshop"/w).exists())
    def test_the_queue(self):
        f=self.bring("Jogo.exe","UnityPlayer.dll","tex/parede.png");mk=lambda i:self.call("jobs.start",project=self.p,type="inspect",files=[f[i]["id"]])["job_id"];a=mk(0);flow.here(self.root,authorized=True,keep_free=0,log=lambda _:None);b=mk(1);self.call("jobs.cancel",project=self.p,job=b);c=mk(2);log=self.root/"private/jobs"/b;log.mkdir(parents=True,exist_ok=True);(log/"log.txt").write_text("x"*50)
        ids=lambda:{j["job_id"] for j in self.call("jobs.list",project=self.p)["jobs"]};p=self.call("jobs.clear-plan",project=self.p,jobs_=[a,b,c]);self.assertEqual(({r["id"] for r in p["clear"]},[(k["id"],k["why"]) for k in p["kept"]],p["results"]["count"],p["results"]["remove"]),({a,b},[(c,"queued")],1,[]));self.assertGreater(p["results"]["bytes"],0)
        r=self.call("jobs.clear",project=self.p,jobs_=[a,b,c],approve=p["approve"]);self.assertEqual((set(r["cleared"]),r["results"],ids()),({a,b},[],{c}));self.assertFalse(log.exists());self.assertTrue((self.root/"runs/jobs"/a/"job.json").is_file());self.assertEqual(self.call("jobs.show",project=self.p,job=a)["state"],"done");self.assertRaisesRegex(ValueError,"Unknown job",self.call,"jobs.show",project=self.p,job=b)
        self.assertEqual(mk(0),a);self.assertEqual(ids(),{a,c});self.assertEqual(mk(1),b);self.assertEqual(ids(),{a,b,c})  # asked for again
        p=self.call("jobs.clear-plan",project=self.p,jobs_=[a],results=True);self.assertEqual(len(p["results"]["remove"]),1);r=self.call("jobs.clear",project=self.p,jobs_=[a],approve=p["approve"],results=True);self.assertEqual((r["results"],ids()),([a],{b,c}));self.assertFalse((self.root/"runs/jobs"/a).exists());self.assertRaisesRegex(ValueError,"Unknown job",self.call,"jobs.show",project=self.p,job=a)
        self.assertTrue(all((self.root/x["path"]).is_file() for x in self.call("files.list",project=self.p)["files"]))

if __name__=="__main__":unittest.main()
