"""Issue 76, second group: a stop that was asked for, runs and attempts, an unexpected end without an invented cause, and what a template says
about itself. Nothing here runs a program of somebody else."""
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import test_v27
import test_v430
from test_v27 import CAPS
from reverseforge import diagnostics as d,jobs,modding,worker,workshop,projects

class Stops(test_v27.Jobs):
    """BUG-005 and UX-009"""
    def wait(self,f,most=20):
        end=time.monotonic()+most
        while not f():self.assertLess(time.monotonic(),end);time.sleep(.02)
    def test_a_stop_is_no_error(self):
        job=self.add("hang",n=1);told=[]
        with patch.object(worker.diagnostics,"log",lambda level,event,*a,**kw:told.append((level,event,kw.get("error")))):
            t=threading.Thread(target=self.work);t.start();self.wait(lambda:(jobs.folder(self.p,job)/"pids").exists());self.q.cancel(job);t.join(20)
        r=self.q.show(job);self.assertEqual((r["state"],r["error"]),("cancelled",None));self.assertEqual([(l,e) for l,ev,e in told if ev=="job.end"],[("INFO",None)])
        self.assertEqual([(e["event"],e["detail"]) for e in r["events"]][-2:],[("cancel requested","by the person"),("cancelled","by the person")]);self.assertEqual([x["error"] for x in self.q.ended(0) if x["job_id"]==job],[None])
    def test_a_stop_in_the_queue_and_one_of_an_older_engine(self):
        job=self.add(n=3);self.q.cancel(job);self.assertEqual(self.q.show(job)["events"][-1]["detail"],"by the person");self.edit("UPDATE jobs SET error='Cancelled' WHERE id=?",job);self.assertIsNone(self.q.show(job)["error"]);self.assertIsNone(self.q.list()[0]["error"])
    def test_a_real_failure_stays_one(self):
        job=self.add(n=3);c=self.q.claim("w","local",CAPS);self.q.fail(job,c["lease"],"Time limit of 60 seconds reached",again=False);r=self.q.show(job);self.assertEqual((r["state"],r["error"]),("failed","Time limit of 60 seconds reached"))
        self.q.retry(job);c=self.q.claim("w","local",CAPS);self.q.cancel(job);self.q.fail(job,c["lease"],"The disk is full",again=False);r=self.q.show(job);self.assertEqual((r["state"],r["error"],r["events"][-1]["detail"]),("cancelled",None,"The disk is full"))
    def test_runs_of_the_person_and_attempts_of_the_queue(self):
        job=self.add(n=3);c=self.q.claim("w","local",CAPS);self.assertEqual(c["run"],1);self.q.fail(job,c["lease"],"lost",again=True);c=self.q.claim("w","local",CAPS);self.q.cancel(job);self.q.fail(job,c["lease"],jobs.STOPPED,again=False)
        jobs.folder(self.p,job).mkdir(parents=True,exist_ok=True);(jobs.folder(self.p,job)/"checkpoint.json").write_text("{}");self.q.retry(job);c=self.q.claim("w","local",CAPS);self.assertEqual((c["run"],c["attempt"]),(2,1))
        r=self.q.show(job);self.assertEqual([(x["number"],[(a["number"],a["end"],a["resumed"]) for a in x["attempts"]]) for x in r["runs"]],[(1,[(1,"requeued",False),(2,"cancelled",False)]),(2,[(1,None,True)])]);self.assertEqual((r["run"],r["attempt"],self.q.list()[0]["run"]),(2,1,2))
    def test_the_log_says_which_run_it_was(self):
        job=self.add(n=2);self.work(max_jobs=1);head=(jobs.folder(self.p,job)/"log.txt").read_text().splitlines()[0];self.assertRegex(head,r"^--- run 1, attempt 1, local, \d{4}-\d\d-\d\dT[\d:]+Z$")

def event(n,at,*data,name=None):return f"<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System><EventID>{n}</EventID><TimeCreated SystemTime='{time.strftime('%Y-%m-%dT%H:%M:%S',time.gmtime(at))}.1234567Z'/></System><EventData>"+"".join(f"<Data{' Name=%r'%name if name else ''}>{x}</Data>" for x in data)+"</EventData></Event>"

class Ends(test_v430.Base):
    """INVEST-001"""
    def dead(self,events=None,boot=None):
        self.assertEqual(self.run_("d.begin('worker');d.log('INFO','hardware.sample');os._exit(7)")[0],7)
        with patch.object(d,"_told_by_system",(lambda a,b,pid:events(pid)) if events else lambda *a:None),patch.object(d,"_booted",lambda:boot):return d.notice()[0]
    def test_the_last_activity_is_not_the_cause(self):
        r=self.dead();self.assertEqual((r["why"],r["restarted"],r["system"],r["rows"][-1]["e"]),("unknown",False,None,"hardware.sample"));self.assertGreaterEqual(r["noticed"],r["last"]);self.assertIsInstance(r["pid"],int)
    def test_a_restart_and_events_beside_it_are_facts(self):
        r=self.dead(lambda pid:[{"at":time.time(),"id":6008,"what":"unexpected","same_process":False}],time.time()+5);self.assertEqual((r["why"],r["restarted"],len(r["system"])),("unknown",True,1))
    def test_a_failure_of_this_very_process_is_a_cause(self):
        self.assertEqual(self.dead(lambda pid:[{"at":time.time(),"id":1000,"what":"program","same_process":True}])["why"],"program_error")
    def test_the_events_of_windows_are_read_without_names(self):
        now=time.time();row=["x.exe"]*8
        def read(log,a,b):return event(1074,now-5,"C:\\x","PC\\Maria")+event(41,now-2) if log=="System" else event(1000,now-9,*row,hex(4242))+event(1000,now-8,*row,"1092")+event(1000,now-7,*row,hex(99))
        v=d._told_by_system(now-60,now,4242,read);self.assertEqual([(x["id"],x["same_process"]) for x in v],[(1000,True),(1000,True),(1074,False),(41,False)]);self.assertNotIn("Maria",json.dumps(v))
        def broken(*a):raise OSError("no")
        self.assertIsNone(d._told_by_system(0,now,1,broken));self.assertIsNone(d._told_by_system(0,now,1,lambda *a:"<cut"))
    def test_a_report_of_an_older_engine(self):
        r=self.dead();p=d.folder()/f"crash-{r['id']}.json";old={k:v for k,v in r.items() if k not in ("noticed","pid","restarted","system")};p.write_text(json.dumps({**old,"why":"computer_off"}));c=d.crashes()[0];self.assertEqual((c["why"],c["restarted"],c["noticed"]),("unknown",True,None));d.seen();self.assertTrue(d.crashes()[0]["seen"])
    @unittest.skipUnless(os.name=="nt","asks Windows")
    def test_windows_answers(self):
        self.assertIsInstance(d._told_by_system(time.time()-7*86400,time.time(),None),list)

class Templates(test_v27.Jobs):
    """BUG-007"""
    def test_every_template_brings_the_text_that_is_promised(self):
        for k in modding.SCAFFOLDS:
            with self.subTest(k):
                r=workshop.template(self.p,k,"meu_mod",authorized=True);text=(self.p/r["folder"]/"README.md").read_text(encoding="utf-8");self.assertTrue(text.startswith("# "));self.assertRegex(text.lower(),"apag|desfa|desinstal|remov|desativ")
                if k=="rules-demo":
                    for x in ("## Configurar","## Conferir","## Desfazer","não há o que compilar"):self.assertIn(x,text)
                    base,loose=workshop._base(self.p,[{"id":f["id"],"name":f["path"]} for f in r["files"]]);self.assertEqual((base["template"],loose),(k,[]))
    def test_the_command_in_the_text_is_right(self):
        r=workshop.template(self.p,"rules-demo","meu_mod",authorized=True);folder=self.p/r["folder"];line=next(x for x in (folder/"README.md").read_text(encoding="utf-8").splitlines() if "mod-demo" in x).split();self.assertEqual(line[0],"reverseforge")
        p=subprocess.run([sys.executable,"-m","reverseforge.cli",*line[1:]],cwd=folder,capture_output=True,text=True,env={**os.environ,"PYTHONPATH":str(HERE.parent)});self.assertEqual(json.loads(p.stdout)["score"],3*20+2*75+120)

if __name__=="__main__":unittest.main()
