"""A job that waited while the Studio was updated is done by the new engine. The old engine is a stand-in: only its number is changed, as an
installed 5.1.0 would have written it. The real case, a queue of 5.1.0 with a real Ghidra, is in docs/STATUS.md."""
import json
import sys
import unittest
from pathlib import Path
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import jobs
from reverseforge.evidence import digest_object
import test_v27
from test_v27 import CAPS

class OlderJobs(test_v27.Jobs):
    def old(self,job,engine="5.1.0",change=lambda s:None,seal=True):
        """The same job as another engine would have written it."""
        s=self.q.show(job)["spec"];s["engine"]=engine;change(s)
        if seal:s.pop("job_id");s["job_id"]="J-"+digest_object(s)[:24]
        self.edit("UPDATE jobs SET spec=?,id=? WHERE id=?",json.dumps(s),s["job_id"],job);return s["job_id"]
    def test_it_runs_after_the_update(self):
        job=self.old(self.add(n=2));self.assertEqual(self.q.waiting(CAPS,"local"),[]);r=self.work(max_jobs=1)
        self.assertEqual((r["jobs"],r["not_for_this_worker"]),([{"job_id":job,"state":"done"}],[]));self.assertTrue((self.p/f"runs/jobs/{job}/out/1.txt").is_file())
        r=self.q.show(job);self.assertEqual(r["spec"]["engine"],"5.1.0");self.assertIn(f"made by engine 5.1.0, done by {jobs.__version__}",next(e["detail"] for e in r["events"] if e["event"]=="started"))
    def test_a_failed_one_can_be_repeated(self):
        job=self.old(self.add(n=2));self.q.cancel(job);self.assertEqual(self.q.retry(job),"queued");self.work(max_jobs=1);self.assertEqual(self.state(job),"done")
    def test_what_is_new_in_the_choices_and_needs_comes_from_this_engine(self):
        job=self.old(self.add(n=2),change=lambda s:(s["params"].pop("n"),s["needs"].update(ram_bytes=1)));r=self.q.claim("w","local",CAPS);self.assertEqual(r["spec"]["job_id"],job)
        does=jobs.check(self.p,r["spec"],older=True);self.assertEqual((does["params"]["n"],does["needs"]),(4,self.spec()["needs"]))
        job=self.old(self.add(what="tool"),change=lambda s:s["needs"].update(tools=[]));self.assertIsNone(self.q.claim("w","local",CAPS));self.assertEqual(self.state(job),"queued")  # what it needs now is missing here
    def test_a_job_that_is_read_differently_ends_with_a_reason(self):
        job=self.old(self.add(n=2),change=lambda s:s["params"].update(gone=True));self.assertIsNone(self.q.claim("w","local",CAPS));self.assertEqual(self.state(job),"failed")
        job=self.old(self.add(n=3),change=lambda s:s.update(mode="hybrid"));self.assertIsNone(self.q.claim("w","local",CAPS));self.assertEqual(self.state(job),"failed")  # private files, and nobody agreed
        job=self.old(self.add(n=5),change=lambda s:s["params"].update(n=99),seal=False);self.assertIsNone(self.q.claim("w","local",CAPS));self.assertEqual(self.state(job),"failed")
    def test_a_newer_or_unknown_engine_waits(self):
        for n,v in enumerate(("99.0.0","","x",None)):
            job=self.old(self.add(n=10+n),engine=v)
            with self.subTest(v):self.assertIsNone(self.q.claim("w","local",CAPS));self.assertEqual(self.state(job),"queued")
        self.assertEqual(len(self.q.waiting(CAPS,"local")),4)
    def test_an_older_worker_leaves_the_new_jobs(self):
        job=self.add(n=2);self.assertIsNone(self.q.claim("w","local",{**CAPS,"engine":"5.1.0"}));self.assertEqual(self.state(job),"queued")

if __name__=="__main__":unittest.main()
