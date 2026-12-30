"""5.2: how long a job waited and worked, and the records of workers that are gone."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge import artifacts,evidence,jobs,projects,studio

GB=2**30;CAPS={"engine":jobs.__version__,"os":"windows","arch":"amd64","python":"3.11.9","cpus":16,"ram_bytes":32*GB,"gpus":[],"tools":[],"packages":[],"disk_free_bytes":10**12}

class Records(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);base=Path(t.name);p=patch.dict("os.environ",{"REVERSEFORGE_HOME":str(base/"home")});p.start();self.addCleanup(p.stop)
        self.s=studio.Service();self.addCleanup(self.s.close);self.pid=self.s.project_create(str(base),"p","P")["id"];self.root=self.s.projects.root(self.pid)
        self.base=base;self.q=jobs.Queue(self.root);self.now=1_000_000.0
        c=patch.object(jobs,"_now",lambda:self.now);c.start();self.addCleanup(c.stop)
    def add(self,name="a"):
        f=self.base/(name+".txt");f.write_text(name,encoding="utf-8",newline="\n");s=jobs.describe(self.root,"inspect",[artifacts.bring(self.root,f,authorized=True)["id"]],mode="local");self.q.submit(s);return s["job_id"]
    def times(self,j):t=self.q.show(j)["times"];return t["waited"],t["worked"]
    def test_waiting_and_work_are_apart(self):
        j=self.add();self.now+=5;self.assertEqual(self.times(j),(5,None));got=self.q.claim("w","local",CAPS);self.assertEqual(self.times(j),(5,0));self.now+=.25;self.assertEqual(self.times(j),(5,.25))
        self.q.fail(j,got["lease"],"no",again=False);self.now+=60;t=self.times(j);self.assertEqual(t[0],5);self.assertEqual(t[1],.25)  # what ended does not grow
        self.q.retry(j);self.now+=2;self.assertEqual(self.times(j),(2,None))  # a new try has times of its own
    def test_a_start_is_noted_while_the_window_reads_the_note(self):
        # On Windows a file cannot be replaced while somebody reads it. Seen on GitHub on 30/12/2026: the worker did not start for that.
        import os
        real=os.replace;busy=[1,1,1]
        def replace(a,b):
            if busy:busy.pop();raise PermissionError(13,"Access is denied")
            return real(a,b)
        with patch.object(evidence,"WINDOWS",True),patch.object(os,"replace",replace):studio._note_start(self.root,state="starting",python=None,executable="x")
        self.assertEqual((busy,studio.last_start(self.root)["state"]),([],"starting"))
    def test_a_job_that_never_began_did_not_work(self):
        j=self.add();self.now+=3;self.q.cancel(j);self.now+=50;self.assertEqual(self.times(j),(3,None))
    def test_starts_of_one_computer_are_one_line(self):
        for i in range(8):self.q.seen(f"w{i}","local",CAPS);self.now+=1000
        self.q.seen("other","local",{**CAPS,"os":"linux"});self.q.seen("cloud","cloud",CAPS)
        with patch.object(studio.time,"time",lambda:self.now):h=self.s.worker_list()["projects"][0]["history"]
        self.assertEqual({(x["location"],x["os"],x["starts"],x["recent"]) for x in h},{("local","windows",8,False),("local","linux",1,True),("cloud","windows",1,True)});old=next(x for x in h if x["starts"]==8);self.assertEqual((old["id"],old["seen_seconds"]),("w7",1000))
    def test_only_records_that_do_not_answer_leave_and_nothing_else(self):
        j=self.add();self.q.seen("old","local",CAPS);got=self.q.claim("old","local",CAPS);self.q.finish(j,got["lease"],lambda:None);k=self.add("b");self.now+=10_000
        self.q.seen("here","local",CAPS);r=self.s.worker_forget(self.pid);self.assertEqual((r,[w["id"] for w in self.q.workers()]),({"forgotten":1},["here"]));self.assertEqual(self.s.worker_forget(self.pid),{"forgotten":0})
        self.assertEqual([(x["job_id"],x["state"]) for x in sorted(self.q.list(),key=lambda x:x["state"])],[(j,"done"),(k,"queued")]);self.assertEqual([x[0] for x in self.q.done_here()],[j])  # what is known of a finished job stays
        self.q.seen("old","local",CAPS);self.assertEqual({w["id"] for w in self.q.workers()},{"old","here"})  # one that comes back is listed again
    def test_a_worker_with_a_job_stays(self):
        j=self.add();self.q.seen("busy","local",CAPS);self.now+=1;got=self.q.claim("busy","local",CAPS)
        with patch.object(jobs,"LEASE",10_000):self.q.heartbeat(j,got["lease"])
        with self.q._tx() as c:c.execute("UPDATE workers SET seen=?",(self.now-5000,))
        self.assertEqual(self.s.worker_forget(self.pid),{"forgotten":0})

if __name__=="__main__":unittest.main()
