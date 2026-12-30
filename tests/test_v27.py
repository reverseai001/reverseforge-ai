import json
import os
import signal
import sqlite3
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v19 as v19
import job_child
from store_contract import FolderTests  # noqa: F401 - collected here
from reverseforge import artifacts,capabilities,jobs,projects,worker
from reverseforge.evidence import digest_object

HERE=Path(__file__).parent
CAPS={"engine":jobs.__version__,"tools":[],"packages":[],"ram_bytes":8<<30,"disk_free_bytes":1<<40,"gpus":[],"gpu_check":None}

class Jobs(v19.Base):
    def setUp(self):
        super().setUp();p=patch.object(worker,"ENTRY",(str(HERE/"job_child.py"),));p.start();self.addCleanup(p.stop)
        self.p=self.root/"p";projects.init(self.p,"demo","Demo",authorized=True);self.f=self.p/"inputs/a.bin";self.f.write_bytes(b"MZ original test bytes");self.id=artifacts.add(self.p,"inputs/a.bin",authorized=True,origin="made for this test")["id"];self.q=jobs.Queue(self.p)
    def spec(self,what="steps",kind="fake",mode="local",limits=None,share=False,**params):return jobs.describe(self.p,kind,[self.id],params={"what":what,**params} if kind=="fake" else params,mode=mode,limits=limits,share_private=share)
    def add(self,*a,**kw):s=self.spec(*a,**kw);self.q.submit(s);return s["job_id"]
    def work(self,location="local",**kw):return worker.work(self.p,location=location,authorized=True,keep_free=0,log=lambda _:None,**kw)
    def state(self,job):return self.q.show(job)["state"]
    def edit(self,sql,*a):
        c=sqlite3.connect(self.p/jobs.QUEUE);c.execute(sql,a);c.commit();c.close()

class SpecTests(Jobs):
    def test_description(self):
        a=self.spec();self.assertEqual(a,self.spec());self.assertEqual(jobs.check(self.p,a),a);self.assertEqual(a["limits"]["cost"],0)
        self.assertEqual(len({a["job_id"],self.spec(n=5)["job_id"],self.spec(limits={"seconds":11})["job_id"],self.spec(mode="cloud",share=True)["job_id"]}),4)
        self.assertNotIn(str(self.root),json.dumps(a))
    def test_refused(self):
        for kw in ({"kind":"shell"},{"mode":"any"},{"n":-1},{"n":True},{"command":"ls"},{"limits":{"cost":5}},{"limits":{"seconds":0}},{"limits":{"seconds":True}},{"kind":"decompile","max_functions":99999},{"kind":"texture-2x"}):
            with self.subTest(kw),self.assertRaises(ValueError):self.spec(**kw)
        for ids in ([],["A-0"]):
            with self.assertRaises(ValueError):jobs.describe(self.p,"inspect",ids)
    def test_private_files_need_consent(self):
        for mode in ("cloud","hybrid"):
            with self.assertRaisesRegex(ValueError,"share-private"):self.spec(mode=mode)
            self.assertTrue(self.spec(mode=mode,share=True)["share_private"])
        (self.p/"inputs/b").write_text("b");i=artifacts.add(self.p,"inputs/b",authorized=True,origin="x",sensitivity="shareable")["id"];self.assertFalse(jobs.describe(self.p,"inspect",[i],mode="cloud")["share_private"])
    def test_edited_jobs_do_not_run(self):
        def change(f,seal=True):
            job=self.add(n=self.n);self.n+=1;s=self.q.show(job)["spec"];f(s)
            if seal:s.pop("job_id");s["job_id"]="J-"+digest_object(s)[:24]
            self.edit("UPDATE jobs SET spec=?,id=? WHERE id=?",json.dumps(s),s["job_id"],job);return s["job_id"]
        self.n=10
        for f in (lambda s:s["inputs"][0].update(path="project.json"),lambda s:s.update(type="shell"),lambda s:s["limits"].update(seconds=10**9),lambda s:s["limits"].update(cost=5),lambda s:s.update(mode="hybrid"),lambda s:s["needs"].update(ram_bytes=1),lambda s:s.update(extra=1),lambda s:s.update(project_id="b"*32)):
            job=change(f);self.assertIsNone(self.q.claim("w","local",CAPS));self.assertEqual(self.state(job),"failed")
        job=change(lambda s:s["params"].update(n=99),seal=False);self.assertIsNone(self.q.claim("w","local",CAPS));self.assertEqual(self.state(job),"failed")

class RoutingTests(Jobs):
    def test_reasons(self):
        s=self.spec();self.assertEqual(jobs.why_not(s,CAPS,"local"),[])
        gpu={**CAPS,"gpu_check":{"usable":True,"probe":{"total_bytes":100}}}
        for spec,caps,where,text in ((s,CAPS,"cloud","local workers only"),(self.spec("tool"),CAPS,"local","missing no-such-tool"),(self.spec("gpu",n=50),{**CAPS,"gpus":[{"name":"x"}]},"local","probe-gpu"),(self.spec("gpu",n=101),gpu,"local","GPU memory"),(s,{**CAPS,"engine":"1"},"local","engine 1"),(s,{**CAPS,"disk_free_bytes":-1},"local","disk")):
            with self.subTest(text):self.assertIn(text," ".join(jobs.why_not(spec,caps,where)))
        self.assertEqual(jobs.why_not(self.spec("gpu",n=100),gpu,"local"),[])
    def test_modes(self):
        c,l,h=(self.add(mode=m,share=m!="local",n=i) for i,m in enumerate(("cloud","local","hybrid")));got=lambda where:[self.q.claim("w","%s"%where,CAPS) for _ in range(3)]
        self.assertEqual([x and x["spec"]["job_id"] for x in got("local")],[l,h,None]);self.assertEqual([x and x["spec"]["job_id"] for x in got("cloud")],[c,None,None])
    def test_own_computer_is_needed_only_without_a_cloud_worker(self):
        s=self.spec(mode="hybrid",share=True);self.assertEqual((jobs.route(self.p,s)["best"],jobs.route(self.p,s)["needs_own_computer"]),(None,False))
        self.q.seen("home","local",CAPS);self.assertTrue(jobs.route(self.p,s)["needs_own_computer"]);self.q.seen("sky","cloud",CAPS);r=jobs.route(self.p,s);self.assertEqual((r["best"],r["needs_own_computer"]),("sky",False))
        self.assertTrue(jobs.route(self.p,self.spec())["needs_own_computer"])

class QueueTests(Jobs):
    def test_lease(self):
        job=self.add();now=[1000.0]
        with patch.object(jobs,"_now",side_effect=lambda:now[0]):
            a=self.q.claim("a","local",CAPS);self.assertIsNone(self.q.claim("b","local",CAPS));now[0]+=50;self.assertFalse(self.q.heartbeat(job,a["lease"],{"done":1}));now[0]+=50;self.assertIsNone(self.q.claim("b","local",CAPS));now[0]+=20
            b=self.q.claim("b","local",CAPS);self.assertEqual(b["attempt"],2);published=[]
            for f in (lambda:self.q.heartbeat(job,a["lease"]),lambda:self.q.finish(job,a["lease"],lambda:published.append(1)),lambda:self.q.fail(job,a["lease"],"x",again=True),lambda:self.q.release(job,a["lease"])):
                with self.assertRaises(jobs.LostLease):f()
            self.assertEqual(published,[]);now[0]+=61;self.q.claim("c","local",CAPS);now[0]+=61;self.assertIsNone(self.q.claim("d","local",CAPS));self.assertEqual(self.state(job),"failed")
    def test_one_worker_gets_each_job(self):
        ids={self.add(n=i) for i in range(12)};got=[]
        def take():
            while (c:=self.q.claim("w","local",CAPS)):got.append(c["spec"]["job_id"])
        t=[threading.Thread(target=take) for _ in range(4)];[x.start() for x in t];[x.join() for x in t];self.assertEqual((len(got),set(got)),(12,ids))
    def test_order_repeat_and_other_project(self):
        late=self.spec(n=1);first=self.spec(n=2);self.q.submit(late);self.q.submit(first,priority=1);self.assertEqual(self.q.submit(late)["status"],"unchanged");self.assertEqual(self.q.claim("w","local",CAPS)["spec"]["job_id"],first["job_id"])
        projects.init(self.root/"o","other","Other",authorized=True);(self.root/"o/private/queue.db").write_bytes((self.p/jobs.QUEUE).read_bytes())
        with self.assertRaisesRegex(ValueError,"different project"):jobs.Queue(self.root/"o")
        (self.root/"o/private/queue.db").write_bytes(b"damaged"*99)
        with self.assertRaises(ValueError):jobs.Queue(self.root/"o")
    def test_publish_error_keeps_the_job(self):
        job=self.add();c=self.q.claim("w","local",CAPS)
        def bad():raise OSError("disk")
        with self.assertRaises(OSError):self.q.finish(job,c["lease"],bad)
        self.assertEqual(self.state(job),"running")

class WorkerTests(Jobs):
    def test_result(self):
        with patch.dict(os.environ,{"MY_API_KEY":"secret-value"}):
            job=self.add(n=2);r=self.work()
        self.assertEqual((r["status"],r["jobs"]),("ok",[{"job_id":job,"state":"done"}]));d=worker.check_result(self.p,job);self.assertEqual([f["path"] for f in d["files"]],["0.txt","1.txt"]);self.assertEqual(self.q.show(job)["progress"],{"done":2,"total":2})
        log=(jobs.folder(self.p,job)/"log.txt").read_text();self.assertIn("PATH",log);self.assertNotIn("MY_API_KEY",log);self.assertFalse((jobs.folder(self.p,job)/"work").exists())
        (self.p/"runs/jobs"/job/"out/0.txt").write_text("y")
        with self.assertRaises(ValueError):worker.check_result(self.p,job)
    def test_failures(self):
        cases={"bad":("failed",1,"not possible"),"crash":("failed",2,"code 5"),"flaky":("done",2,None),"big":("failed",1,"Output limit")}
        ids={w:self.add(w,n=5000,limits={"attempts":2,"output_bytes":4000}) for w in cases};link=self.add("link") if os.name!="nt" else None;self.work()
        for w,(state,attempt,error) in cases.items():
            r=self.q.show(ids[w])
            with self.subTest(w):self.assertEqual((r["state"],r["attempt"]),(state,attempt));self.assertIn(error or "",r["error"] or "")
            if state!="done":self.assertFalse((self.p/"runs/jobs"/ids[w]).exists())
        if link:self.assertIn("link",self.q.show(link)["error"])
    def test_changed_input(self):
        job=self.add();self.f.write_bytes(b"MZ another test bytes!");self.work();self.assertIn("missing or changed",self.q.show(job)["error"])
    def test_log_limit(self):
        with patch.object(worker,"LOG_CAP",5000):job=self.add("noise",n=3_000_000);self.assertEqual(self.work()["status"],"ok")
        self.assertLess((jobs.folder(self.p,job)/"log.txt").stat().st_size,5200)
    def alive(self,pid):
        if os.name=="nt":return str(pid) in subprocess.run(["tasklist","/FI",f"PID eq {pid}"],capture_output=True,text=True).stdout
        try:return Path(f"/proc/{pid}/stat").read_text().rsplit(")",1)[1].split()[0]!="Z"
        except OSError:return False
    def gone(self,job):
        end=time.monotonic()+10;pids=(jobs.folder(self.p,job)/"pids").read_text().split()
        while any(map(self.alive,pids)) and time.monotonic()<end:time.sleep(0.1)
        return not any(map(self.alive,pids))
    def wait(self,test):
        end=time.monotonic()+20
        while not test():
            if time.monotonic()>end:self.fail("timeout")
            time.sleep(0.05)
    def test_time_limit_and_cancel(self):
        job=self.add("hang",limits={"seconds":2});self.work()
        self.assertIn("Time limit",self.q.show(job)["error"]);self.assertTrue(self.gone(job))
        job=self.add("hang",n=1);t=threading.Thread(target=self.work);t.start();self.wait(lambda:(jobs.folder(self.p,job)/"pids").exists());self.assertEqual(self.q.cancel(job),"cancelling");t.join(20);self.assertEqual(self.state(job),"cancelled");self.assertTrue(self.gone(job))
        job=self.add("steps",n=7);self.assertEqual(self.q.cancel(job),"cancelled");self.assertEqual(self.work()["jobs"],[])
    def test_cancel_keeps_the_checkpoint(self):
        job=self.add(n=30);t=threading.Thread(target=self.work);t.start();done=self.p/"private/jobs"/job/"work/out/2.txt";self.wait(lambda:done.exists() and done.read_text());self.q.cancel(job);t.join(20);first=done.read_text();self.assertEqual(self.q.retry(job),"queued");self.work()
        out=self.p/"runs/jobs"/job/"out";self.assertEqual((len(list(out.iterdir())),(out/"2.txt").read_text()),(30,first));self.assertNotEqual((out/"29.txt").read_text(),first)
    def start(self,*extra):
        code=f"import sys;sys.path[:0]={[str(HERE.parent),str(HERE)]!r};import job_child;from reverseforge import worker,jobs;worker.ENTRY=({str(HERE/'job_child.py')!r},);jobs.LEASE=2;worker.BEAT=0.5;print(worker.work({str(self.p)!r},location='local',authorized=True,keep_free=0))"
        return subprocess.Popen([sys.executable,"-c",code],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    def test_killed_worker(self):
        job=self.add("hang");p=self.start();self.wait(lambda:(jobs.folder(self.p,job)/"pids").exists());p.kill();p.communicate();self.assertTrue(self.gone(job))
        job2=self.add(n=20);self.q.cancel(job);self.wait(lambda:self.q.list("cancelled"));p=self.start();done=self.p/"private/jobs"/job2/"work/out/2.txt";self.wait(lambda:done.exists() and done.read_text());p.kill();p.communicate();first=done.read_text();time.sleep(2.2)
        self.assertEqual(self.work()["jobs"],[{"job_id":job2,"state":"done"}]);r=self.q.show(job2);self.assertEqual(r["attempt"],2);self.assertEqual((self.p/"runs/jobs"/job2/"out/2.txt").read_text(),first)
    @unittest.skipIf(os.name=="nt","no SIGTERM on Windows")
    def test_shutdown_gives_the_job_back(self):
        job=self.add("hang");p=self.start();self.wait(lambda:(jobs.folder(self.p,job)/"pids").exists());p.send_signal(signal.SIGTERM);out=p.communicate(timeout=20)[0].decode();self.assertIn("'stopped'",out);r=self.q.show(job);self.assertEqual((r["state"],r["attempt"]),("queued",0));self.assertTrue(self.gone(job))
    def test_crash_after_publishing(self):
        job=self.add(n=1);self.work();self.edit("UPDATE jobs SET state='running',lease='x',expires=1 WHERE id=?",job);self.assertEqual(self.work()["jobs"],[{"job_id":job,"state":"done"}])
        (self.p/"runs/jobs"/job/"out/0.txt").write_text("changed");self.edit("UPDATE jobs SET state='queued' WHERE id=?",job);self.assertEqual(self.work()["status"],"failed");self.assertEqual((self.p/"runs/jobs"/job/"out/0.txt").read_text(),"changed")
    def test_disk_reserve(self):
        self.add();r=worker.work(self.p,location="local",authorized=True,keep_free=1<<62);self.assertEqual(r["jobs"],[]);self.assertIn("disk",r["not_for_this_worker"][0]["reasons"][0])

class ReviewTests(Jobs):
    """The cases of the first review of PR #31."""
    def claim(self,job):c=self.q.claim("w","local",CAPS);self.assertEqual(c["spec"]["job_id"],job);return c
    def final(self,job):return self.p/"runs/jobs"/job
    def test_cancel_wins_over_publishing(self):
        job=self.add();c=self.claim(job);self.assertEqual(self.q.cancel(job),"cancelling");published=[];self.assertEqual(self.q.finish(job,c["lease"],lambda:published.append(1)),"cancelled");self.assertEqual((published,self.state(job)),([],"cancelled"))
        self.assertEqual(self.q.retry(job),"queued");c=self.claim(job);self.assertEqual(self.q.finish(job,c["lease"],lambda:published.append(1)),"done");self.assertEqual((published,self.q.cancel(job)),([1],"done"))
    def test_cancel_during_the_final_steps(self):
        # Cancelled while the result is hashed, and in the last moment before publishing.
        real_hash,real_finish=worker.stream_hash,jobs.Queue.finish
        for n,where in enumerate(("hash","finish")):
            job=self.add(n=2+n)
            def hashing(p,*a,**kw):
                if where=="hash" and "out" in Path(p).parts:self.q.cancel(job)
                return real_hash(p,*a,**kw)
            def finishing(q,*a):
                if where=="finish":self.q.cancel(job)
                return real_finish(q,*a)
            with self.subTest(where):
                with patch.object(worker,"stream_hash",hashing),patch.object(jobs.Queue,"finish",finishing):self.assertEqual(self.work()["jobs"],[{"job_id":job,"state":"cancelled"}])
                self.assertFalse(self.final(job).exists());self.assertTrue((jobs.folder(self.p,job)/"checkpoint.json").exists());first=(jobs.folder(self.p,job)/"work/out/0.txt").read_text()
                self.q.retry(job);self.assertEqual(self.work()["jobs"],[{"job_id":job,"state":"done"}]);self.assertEqual((self.final(job)/"out/0.txt").read_text(),first)
    def test_cancel_during_recovery(self):
        job=self.add(n=1);self.work();self.edit("UPDATE jobs SET state='queued' WHERE id=?",job);real=worker.check_result
        def checking(*a,**kw):self.q.cancel(job);return real(*a,**kw)
        with patch.object(worker,"check_result",checking):self.assertEqual(self.work()["jobs"],[{"job_id":job,"state":"cancelled"}])
        self.assertTrue(self.final(job).exists());self.q.retry(job);self.assertEqual(self.work()["jobs"],[{"job_id":job,"state":"done"}])
    def test_expired_lease_is_over(self):
        now=[1000.0]
        with patch.object(jobs,"_now",side_effect=lambda:now[0]):
            for n,f in enumerate((lambda j,l,p:self.q.heartbeat(j,l),lambda j,l,p:self.q.finish(j,l,lambda:p.append(1)),lambda j,l,p:self.q.fail(j,l,"x",again=False),lambda j,l,p:self.q.release(j,l))):
                now[0]=1000.0;job=self.add(n=n);c=self.claim(job);published=[];now[0]=1061.0
                with self.subTest(n):
                    with self.assertRaises(jobs.LostLease):f(job,c["lease"],published)
                    self.assertEqual((published,self.state(job)),([],"queued"));again=self.claim(job);self.assertEqual(again["attempt"],2);self.assertEqual(self.q.finish(job,again["lease"],lambda:None),"done")
            now[0]=1000.0;job=self.add(n=9);c=self.claim(job);now[0]=1060.0;self.assertFalse(self.q.heartbeat(job,c["lease"]));now[0]=1120.0;self.assertEqual(self.q.finish(job,c["lease"],lambda:None),"done")
            now[0]=1000.0;job=self.add(n=10,limits={"attempts":1});self.claim(job);now[0]=1061.0;self.assertEqual(self.state(job),"failed");job=self.add(n=11);self.claim(job);now[0]=1200.0;self.assertEqual(self.q.cancel(job),"cancelled")
    def test_long_final_check_keeps_the_lease(self):
        job=self.add(n=3);clock=[0.0];real_now,real_mono,real_hash=jobs._now,time.monotonic,worker.stream_hash
        def slow(p,*a,**kw):
            if "out" in Path(p).parts:clock[0]+=40
            return real_hash(p,*a,**kw)
        with patch.object(worker,"stream_hash",slow),patch.object(jobs,"_now",lambda:real_now()+clock[0]),patch.object(worker.time,"monotonic",lambda:real_mono()+clock[0]):self.assertEqual(self.work()["jobs"],[{"job_id":job,"state":"done"}])
        self.assertEqual(self.q.show(job)["attempt"],1)
    def test_results_are_checked_completely(self):
        job=self.add(n=2);self.work();other=self.add(n=3);self.work();place=self.final(job);good=(place/"job.json").read_bytes();worker.check_result(self.p,job,self.q.show(job)["spec"]);foreign=(self.final(other)/"job.json").read_bytes()
        def edit(f):d=json.loads(good);f(d);return json.dumps(d).encode()
        def refused(name):
            self.edit("UPDATE jobs SET state='queued',attempt=0,error=NULL WHERE id=?",job)
            with self.subTest(name):
                with self.assertRaises((ValueError,OSError)):worker.check_result(self.p,job)
                self.assertEqual(self.work()["jobs"],[{"job_id":job,"state":"failed"}])
        bad={"minimal":json.dumps({"job_id":job,"files":[]}).encode(),"foreign":foreign,"foreign spec":edit(lambda d:d.update(spec=json.loads(foreign)["spec"])),"renamed foreign":json.dumps({**json.loads(foreign),"job_id":job}).encode(),"list":b"[]","damaged":good[:-9]}
        for k,f in {"schema":lambda d:d.update(schema_version=True),"kind":lambda d:d.update(kind="x"),"extra":lambda d:d.update(x=1),"no spec":lambda d:d.pop("spec"),"empty":lambda d:d.update(files=[],bytes=0),"bytes":lambda d:d.update(bytes=d["bytes"]+1),"size":lambda d:d["files"][0].update(size=1),"type":lambda d:d["files"][0].update(size="1"),"twice":lambda d:d["files"].append(d["files"][0]),"outside":lambda d:d["files"][0].update(path="../job.json"),"files":lambda d:d.update(files={"a":1}),"row":lambda d:d.update(files=[1]),"attempt":lambda d:d.update(attempt=0),"seconds":lambda d:d.update(seconds="1"),"location":lambda d:d.update(location="x")}.items():bad[k]=edit(f)
        for name,raw in bad.items():(place/"job.json").write_bytes(raw);refused(name)
        (place/"job.json").write_bytes(good);(place/"more.txt").write_text("x");refused("extra file");(place/"more.txt").unlink();(place/"out/more.txt").write_text("x");refused("extra output");(place/"out/more.txt").unlink()
        (place/"out").rename(self.root/"out");refused("no out");(place/"job.json").write_bytes(bad["minimal"]);refused("minimal without out");(place/"job.json").write_bytes(good);(place/"out").symlink_to(self.root/"out",target_is_directory=True);refused("linked out");(place/"out").unlink();(place/"out").write_text("x");refused("file as out");(place/"out").unlink()
        (self.root/"out").rename(place/"out");self.edit("UPDATE jobs SET state='queued',attempt=0 WHERE id=?",job);self.assertEqual(self.work()["jobs"],[{"job_id":job,"state":"done"}])
    def test_no_output_is_a_failure(self):
        job=self.add(n=0);self.work();self.assertIn("no files",self.q.show(job)["error"]);self.assertFalse(self.final(job).exists())
    def test_job_process_runs_only_its_own_job(self):
        a,b=self.spec(n=1),self.spec(n=2);base=jobs.folder(self.p,a["job_id"]);base.mkdir(parents=True);(base/"spec.json").write_text(json.dumps(b))
        p=subprocess.Popen([sys.executable,str(HERE/"job_child.py"),str(self.p),a["job_id"]],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        out=p.stdout.read().decode();p.wait();p.stdin.close();p.stdout.close();self.assertEqual(p.returncode,1);self.assertIn("another job",out);self.assertFalse((base/"work").exists())

class LinkTests(Jobs):
    def test_reparse_tags(self):
        from types import SimpleNamespace as N
        for mode,tag,link in ((0o120777,0,True),(0o40755,0xA0000003,True),(0o40755,0xA000000C,True),(0o100644,0x9000001A,False),(0o40755,0,False)):
            with self.subTest(hex(tag)),patch.object(projects.os,"lstat",return_value=N(st_mode=mode,st_reparse_tag=tag)):self.assertEqual(projects.is_link("x"),link)
        self.assertFalse(projects.is_link(self.root/"missing"))
    def test_linked_job_folders_do_not_stop_the_worker(self):
        outside=self.root/"outside";outside.mkdir();a,b,c=(self.add(n=n) for n in (1,2,3))
        for at in (self.p/"private/jobs"/a,self.p/"runs/jobs"/b):at.parent.mkdir(parents=True,exist_ok=True);at.symlink_to(outside,target_is_directory=True)
        self.assertEqual({x["job_id"]:x["state"] for x in self.work()["jobs"]},{a:"failed",b:"failed",c:"done"});self.assertEqual(list(outside.iterdir()),[]);self.assertIn("link",self.q.show(a)["error"])
    @unittest.skipUnless(os.name=="nt","Windows junctions")
    def test_junctions(self):
        import _winapi
        outside=self.root/"outside";outside.mkdir();(outside/"a.bin").write_bytes(b"x")
        def junction(at,target=outside):at.parent.mkdir(parents=True,exist_ok=True);_winapi.CreateJunction(str(target),str(at));self.addCleanup(lambda:os.path.lexists(at) and os.rmdir(at));return at
        junction(self.p/"inputs/j")
        with self.assertRaises(ValueError):artifacts.add(self.p,"inputs/j/a.bin",authorized=True,origin="x")
        with self.assertRaises(ValueError):artifacts.overview(junction(self.root/"root",self.p))
        store=self.root/"store";store.mkdir();j=junction(store/"receipts")
        with self.assertRaises(ValueError):artifacts.plan(self.p,store,[self.id],authorized=True)
        os.rmdir(j);job=self.add("junction");self.work();self.assertIn("link",self.q.show(job)["error"]);self.assertFalse((self.p/"runs/jobs"/job).exists())
        job=self.add(n=1);self.work();place=self.p/"runs/jobs"/job;(place/"out").rename(outside/"out");junction(place/"out",outside/"out");self.edit("UPDATE jobs SET state='queued' WHERE id=?",job);self.assertEqual(self.work()["jobs"],[{"job_id":job,"state":"failed"}])
        job=self.add(n=2);junction(self.p/"private/jobs"/job);self.work();self.assertEqual(sorted(x.name for x in outside.iterdir()),["a.bin","out"])

class RealTypeTests(Jobs):
    def test_inspect(self):
        job=self.add(kind="inspect");self.assertEqual(self.work()["status"],"ok");self.assertEqual(json.loads((self.p/"runs/jobs"/job/"out"/self.id/"report.json").read_text(encoding="utf-8"))["input"]["size"],self.f.stat().st_size)
    @unittest.skipUnless("pillow" in capabilities.discover()["packages"],"Pillow")
    def test_textures(self):
        from PIL import Image
        ids=[]
        for i in range(3):Image.new("RGBA",(8,6),(i*40,90,20,128)).save(self.p/f"inputs/{i}.png");ids.append(artifacts.add(self.p,f"inputs/{i}.png",authorized=True,origin="made here")["id"])
        s=jobs.describe(self.p,"texture-2x",ids,mode="local");self.q.submit(s);self.assertEqual(self.work()["status"],"ok");images=[p for p in (self.p/"runs/jobs"/s["job_id"]).rglob("image.png")];sizes=[]
        for p in images:
            with Image.open(p) as im:sizes.append(im.size)
        self.assertEqual(sizes,[(16,12)]*3)
    def test_cli(self):
        self.assertEqual(v19.cli("job-submit",self.p,"inspect","--id",self.id,"--dry-run","--authorized")[0],0);self.assertEqual(self.q.list(),[])
        self.assertEqual(v19.cli("job-submit",self.p,"inspect","--id",self.id,"--authorized")[0],0);job=self.q.list()[0]["job_id"]
        for c in (("job-list",self.p),("job-route",self.p,job),("worker-run",self.p,"--location","local","--keep-free","0","--authorized"),("job-show",self.p,job)):self.assertEqual(v19.cli(*c)[0],0)
        for c in (("job-submit",self.p,"inspect","--id",self.id),("job-retry",self.p,job),("job-show",self.p,"x"),("worker-run",self.p,"--location","local")):
            with self.assertRaises(SystemExit):v19.cli(*c)

class PortabilityTests(Jobs):
    def test_another_spelling_of_the_project_folder(self):
        # On Windows, a short folder name such as RUNNER~1 leads to the same place. A link stands in for it here.
        other=self.root/"other";other.symlink_to(self.p,target_is_directory=True);self.assertEqual(artifacts.add(self.p,other/"inputs/a.bin",authorized=True,origin="x")["status"],"unchanged")
        (self.p/"inputs/loop").symlink_to(self.p,target_is_directory=True)
        for bad in (other/"inputs/loop/inputs/a.bin",self.root/"outside.bin",other/"../outside.bin",self.p/"inputs/loop/inputs/a.bin"):
            with self.assertRaises(ValueError):artifacts.add(self.p,bad,authorized=True,origin="x")
    def test_text_files_have_the_same_line_ends_everywhere(self):
        for p in (HERE.parent/"reverseforge").glob("*.py"):
            for n,line in enumerate(p.read_text(encoding="utf-8").splitlines(),1):
                if 'open("x"' in line:self.assertIn("newline=",line,f"{p.name}:{n}")
            text=p.read_text(encoding="utf-8");self.assertLessEqual(text.count(".write_text("),text.count("newline="),p.name)
    def test_lock(self):
        a=projects.open_lock(self.root/"l");b=projects.open_lock(self.root/"l");self.assertTrue(projects.lock_file(a));self.assertFalse(projects.lock_file(b,wait=False));os.close(a);self.assertTrue(projects.lock_file(b,wait=False));os.close(b)

class CapabilityTests(unittest.TestCase):
    def test_facts(self):
        r=capabilities.discover();self.assertGreater(r["ram_bytes"],1<<28);text=json.dumps(r);import getpass,platform
        self.assertNotIn(str(Path.home()),text);self.assertNotIn(platform.node() or "?",text)
    def test_nvidia_smi(self):
        r=capabilities.parse_nvidia_smi("NVIDIA GeForce RTX 5070, 591.44, 12227, 10911, 12.0\nTesla T4, 550.1, 15360, [N/A], 7.5\nOld, 1, 5, 5, [N/A]\nbroken line\n");self.assertEqual([(g["compute_capability"],(g["family"] or "")[:9]) for g in r],[("12.0","Blackwell"),("7.5","Volta or "),(None,"")]);self.assertEqual((r[0]["vram_bytes"],r[1]["vram_free_bytes"]),(12227*1024**2,None))
    def test_probe_verdicts(self):
        ok={"torch":"2.9.0+cu128","cuda":"12.8","available":True,"capability":"12.0","arch_list":["sm_90","sm_120"],"error":1e-5,"conv_error":1e-6,"total_bytes":1}
        for change,status in (({},"usable"),({"arch_list":["sm_80","sm_90"],"failed":"RuntimeError: no kernel image"},"unsupported_architecture"),({"capability":"8.6","arch_list":["sm_80"]},"usable"),({"capability":"8.0","arch_list":["sm_86"]},"unsupported_architecture"),({"available":False},"no_device"),({"cuda":None},"cpu_build"),({"error":3.0},"wrong_result"),({"error":float("nan")},"wrong_result"),({"failed":"OutOfMemoryError"},"failed")):
            with self.subTest(change):self.assertEqual(capabilities.judge_probe({**ok,**change})["status"],status)
        self.assertIn("12.8",capabilities.judge_probe({**ok,"arch_list":["sm_90"]})["reason"]);self.assertEqual([capabilities.judge_probe(x)["status"] for x in (None,{},{"missing":True})],["failed","failed","no_torch"])

if __name__=="__main__":unittest.main()
