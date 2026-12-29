"""4.8, issue 67: what a job really used of the computer. The loads are known, so the numbers can be compared with them."""
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v27
from reverseforge import jobs,monitor,usage,worker

MB=1_000_000
class Measured(test_v27.Jobs):
    def test_a_known_load(self):
        job=self.add("load",n=2);self.work();self.assertEqual(self.state(job),"done");u=usage.of(self.p,job);self.assertTrue(u["over"]);self.assertEqual((u["attempt"],u["cpus"],u["cards"],u["gpu_memory_peak_bytes"]),(1,os.cpu_count(),[],None))
        self.assertGreaterEqual(u["seconds"],2);self.assertTrue(1.9<=u["cpu_seconds"]<=8,u);self.assertTrue(200*MB<=u["memory_peak_bytes"]<=900*MB,u)
        if os.name=="nt" or sys.platform.startswith("linux"):self.assertTrue(30*MB<=u["written_bytes"]<=60*MB,u);self.assertGreater(u["read_bytes"],0)
        self.assertFalse((jobs.folder(self.p,job)/usage.OWN).exists());self.assertNotIn("usage.json",[p.name for p in worker._result(self.p,job).iterdir()])
    def test_a_job_that_fails_is_measured_too_and_the_last_attempt_counts(self):
        a=self.add("crash");self.work();u=usage.of(self.p,a);self.assertTrue(u["over"]);self.assertGreater(u["attempt"],0)
        b=self.add("flaky");self.work();self.assertEqual((self.state(b),usage.of(self.p,b)["attempt"]),("done",2))
    def test_unknown_stays_unknown(self):
        job=self.add("steps",n=1);self.assertIsNone(usage.of(self.p,job));self.work();p=jobs.folder(self.p,job)/usage.FILE
        for bad in ("{","[]",'{"schema_version":2}','{"schema_version":1}'):p.write_text(bad);self.assertIsNone(usage.of(self.p,job))
        with self.assertRaises(ValueError):usage.of(self.p,"../x")
    def test_measuring_is_never_a_reason_to_fail(self):
        def bad(*a):raise OSError("no")
        with patch.object(usage,"tree",bad),patch.object(usage,"load_object",bad):job=self.add("steps",n=1);self.work();self.assertEqual(self.state(job),"done")
class Card(unittest.TestCase):
    def test_the_whole_card(self):
        """The card is a stand-in. Nothing here ran on a real one."""
        got=[];row=lambda load,vram,power,heat:{"name":"RTX 5070","load_percent":load,"vram_used_bytes":vram,"vram_bytes":12*MB,"temperature_c":heat,"power_w":power};seen=[[row(80,7*MB,200,60)],[row(100,9*MB,None,70)],[]]
        with patch.object(usage,"CARD",0.01),patch.object(monitor,"gpus",lambda:seen.pop(0) if seen else []):
            g=usage.Gauge(Path("."),None,1,lambda p,d:got.append(d),None,True,[row(3,1*MB,20,40)])
            while seen:pass
            g.end();g.thread.join(5)
        c,=got[-1]["cards"];self.assertEqual({k:c[k] for k in c if k!="looks"},{"name":"RTX 5070","vram_bytes":12*MB,"vram_before_bytes":1*MB,"vram_peak_bytes":9*MB,"load_mean":90.0,"load_peak":100,"power_mean":200.0,"temperature_peak":70});self.assertEqual(c["looks"],2);self.assertIsNone(got[-1]["cpu_seconds"])
    def test_only_a_model_on_the_card_is_watched(self):self.assertIsNone(usage.Gauge(Path("."),None,1,lambda *a:None).thread)
    def test_memory_that_the_job_took_on_the_card(self):
        class Cuda:is_initialized=staticmethod(lambda:True);max_memory_reserved=staticmethod(lambda:5*MB)
        with patch.dict(sys.modules,torch=type("Torch",(),{"cuda":Cuda})):self.assertEqual(usage.own()["gpu_memory_peak_bytes"],5*MB)
@unittest.skipUnless(os.name=="nt","job objects are part of Windows")
class Group(unittest.TestCase):
    def test_windows_counts_what_has_ended(self):
        from reverseforge import winjob
        j=winjob.Job();p=j.start([sys.executable,"-c","import time\nb=bytearray(100_000_000)\nend=time.process_time()+1\nwhile time.process_time()<end:pass"],stdin=subprocess.DEVNULL);p.wait();u=j.used();j.close();self.assertGreaterEqual(u["cpu_seconds"],0.9);self.assertGreaterEqual(u["memory_peak_bytes"],100*MB);self.assertIsNone(j.used())


if __name__=="__main__":unittest.main()
