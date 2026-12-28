"""v2.8.3: modes, results in the store, the cache limit, and workers that announce themselves."""
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import artifacts,cache,cli,drive,flow,jobs,projects,shared,worker
from test_v282 import CAPS,Shared
quiet=lambda _:None

class ModeTests(Shared):
    def start(self,n=2,**kw):
        go=lambda **more:flow.start(self.p,"fake",[self.a],params={"what":"steps","n":n},authorized=True,**kw,**more);r=go()
        return go(approve=r["approve"]) if r["status"]=="needs_approval" else r
    def sync(self,**kw):flow.configure(self.p,storage="sync-keep-local",**kw)
    def here(self,root=None,**kw):return flow.here(root or self.p,authorized=True,keep_free=0,log=quiet,**kw)
    def out(self,job):return self.p/"runs/jobs"/job/"out"
    def test_settings(self):
        self.assertEqual(flow.settings(self.p),{**flow.DEFAULT,"storage":"manual"});self.assertEqual(flow.configure(self.p,mode="hybrid")["store"],"gdrive:");self.assertEqual(flow.configure(self.p,cache_bytes=5)["mode"],"hybrid")
        for bad in ({"mode":"x"},{"cache_bytes":-1},{"cache_bytes":True},{"share_private":1},{"store":"relative"},{"x":1},{"mode":"cloud","store":str(self.root)}):
            with self.subTest(bad),self.assertRaises(ValueError):flow.configure(self.p,**bad)
        self.assertEqual(flow.settings(self.p)["cache_bytes"],5)
        with self.assertRaises(ValueError):flow.start(self.p,"fake",[self.a],authorized=False)
    def test_local_mode_uses_no_network(self):
        flow.configure(self.p,mode="local");r=self.start();self.assertEqual(r["queue"],"local")
        with patch.object(drive.Session,"raw",side_effect=AssertionError("network")):self.assertEqual(self.here()["jobs"],[{"job_id":r["job_id"],"state":"done"}])
        self.assertEqual(self.files("job"),[]);self.assertTrue(self.out(r["job_id"]).is_dir())
    def test_restore_after_an_approved_cleanup(self):
        self.sync();job=self.start(n=3)["job_id"];self.here();self.assertEqual(len([x for x in self.out(job).rglob("*") if x.is_file()]),3);v=cache.preview(self.p,"gdrive:",max_bytes=0,authorized=True);cache.apply(self.p,v["approve"],authorized=True);self.assertEqual([x for x in self.out(job).rglob("*") if x.is_file()],[]);self.assertTrue((self.p/"inputs/a.bin").is_file())
        r=flow.restore(self.p,job,authorized=True);self.assertEqual((r["status"],r["files"]),("complete",3));self.assertEqual(r["restored"],3);self.assertEqual(flow.restore(self.p,job,authorized=True)["restored"],0);self.assertEqual(flow.keep(self.p,authorized=True,log=quiet)["sent"],[])
    def test_cloud_mode_runs_nothing_here(self):
        flow.configure(self.p,mode="cloud")
        with self.assertRaisesRegex(ValueError,"private"):self.start()
        flow.configure(self.p,share_private=True);r=self.start();self.assertEqual(r["queue"],"shared")
        with self.assertRaisesRegex(ValueError,"cloud mode"):self.here()
        self.work(self.queue(self.away()));r2=flow.collect(self.p,authorized=True,log=quiet);self.assertEqual((r2["status"],r2["fetched"],r2["recorded"]),("ok",[r["job_id"]],[r["job_id"]]));self.assertEqual(flow.collect(self.p,authorized=True,log=quiet)["fetched"],[])
    def test_hybrid(self):
        flow.configure(self.p,mode="hybrid");r=self.start();self.assertEqual(r["queue"],"local");self.assertIn("private",r["reason"]);flow.configure(self.p,share_private=True);b=self.start(n=4);self.assertEqual(b["queue"],"shared")
        got={x["job_id"]:x["state"] for x in self.here()["jobs"]};self.assertEqual(got,{r["job_id"]:"done",b["job_id"]:"done"});self.assertEqual(self.q.show(b["job_id"])["state"],"done")
        # The other direction: a cloud worker does a hybrid job while this computer is off.
        c=self.start(n=5);self.work(self.queue(self.away()));self.assertEqual(self.q.show(c["job_id"])["state"],"done")
    def test_hybrid_without_drive(self):
        flow.configure(self.p,mode="hybrid",share_private=True);self.sync();self.vault.d.clear();r=self.start();self.assertEqual(r["queue"],"local");self.assertIn("not connected",r["reason"]);self.assertEqual(self.here()["jobs"][0]["state"],"done");self.assertEqual(flow.keep(self.p,authorized=True,log=quiet)["status"],"waiting");self.assertTrue(any(self.out(r["job_id"]).iterdir()))
        flow.configure(self.p,mode="cloud")
        with self.assertRaisesRegex(ValueError,"connected"):self.start(n=9)
    def test_failed_upload_keeps_files(self):
        self.sync();job=self.start()["job_id"];self.g.fault("POST /upload",*[(500,"x")]*400);self.here();self.assertTrue(any(self.out(job).iterdir()));self.g.faults.clear();r=flow.keep(self.p,authorized=True,log=quiet);self.assertEqual((r["status"],r["sent"]),("ok",[job]));self.assertTrue(any(self.out(job).iterdir()))
    def test_changed_result_is_not_saved(self):
        job=self.start()["job_id"];worker.work(self.p,location="local",authorized=True,keep_free=0,log=quiet);next(self.out(job).iterdir()).write_text("other");self.sync();r=flow.keep(self.p,authorized=True,log=quiet);self.assertEqual((r["status"],r["sent"]),("incomplete",[]));self.assertTrue(any(self.out(job).iterdir()))
    def test_manifest_keeps_files_of_other_computers(self):
        away=self.away();b=self.item("inputs/b.bin",b"B");self.store(b);(away/"inputs/c.bin").write_bytes(b"C");c=artifacts.add(away,"inputs/c.bin",authorized=True,origin="x")["id"];flow.save(away,[c],"gdrive:");m=self.queue().store.current("manifest");self.assertEqual({f["id"] for f in m["files"]},{self.a,b,c})
    def test_empty_result_file(self):
        b=self.item("runs/x/empty",b"","derived");self.assertEqual(flow.save(self.p,[b],"gdrive:")["status"],"complete")

class PresenceTests(Shared):
    def test_workers_are_seen_by_the_other_side(self):
        job=self.add(mode="hybrid");q=self.queue();q.seen("w","cloud",{**CAPS,"os":"linux","tools":["ghidra","git"],"packages":["pillow"],"computer":"secret-name"});w=self.queue().workers();self.assertEqual([(x["location"],x["on"],x["caps"]["tools"]) for x in w],[("cloud",True,["ghidra","pillow"])]);self.assertNotIn("secret-name",json.dumps([f["appProperties"] for f in self.files("worker")]))
        r=jobs.route(self.p,self.q.show(job)["spec"],self.queue());self.assertFalse(r["needs_own_computer"]);self.assertEqual(r["best"],w[0]["id"])
        # The same computer keeps one entry, and a worker that vanished is off after a while.
        q2=self.queue();q2.seen("w2","cloud",CAPS);self.assertEqual(len(self.files("worker")),1);self.g.shift=shared.SEEN+60;self.assertFalse(self.queue().workers()[0]["on"]);self.g.shift=0;q2.gone();self.assertFalse(self.queue().workers()[0]["on"]);self.g.shift=8*86400;self.assertEqual(self.queue().workers(),[])
    def test_announcing_never_stops_work(self):
        self.add();q=self.queue();real=q.s.props
        def broken(i,p):
            if p.get("rfKind")=="worker":raise OSError("x")
            return real(i,p)
        with patch.object(q.s,"props",broken),patch.object(q,"_seats",side_effect=OSError("x")):self.assertEqual(self.work(q)["jobs"][0]["state"],"done")

class StopTests(Shared):
    def test_worker_stops_when_standard_input_closes(self):
        job=jobs.describe(self.p,"inspect",[self.a],mode="local");p=subprocess.Popen([sys.executable,"-m","reverseforge.cli","work-here",str(self.p),"--idle-seconds","600","--keep-free","0","--follow-stdin","--authorized"],cwd=HERE.parent,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            q=jobs.Queue(self.p);q.submit(job);end=time.monotonic()+40
            while q.show(job["job_id"])["state"]!="done":self.assertLess(time.monotonic(),end);self.assertIsNone(p.poll());time.sleep(.1)
            t=time.monotonic();out,_=p.communicate(timeout=30);self.assertLess(time.monotonic()-t,20);r=json.loads(out);self.assertEqual((r["ended"],p.returncode),("stopped",0))
        finally:
            if p.poll() is None:p.kill();p.communicate()

if __name__=="__main__":unittest.main()
