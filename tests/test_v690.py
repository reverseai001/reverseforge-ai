"""5.2: what a texture task will use, told before it runs, from what the same method used here."""
import csv
import json
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge import artifacts,forecast,jobs,monitor,projects,studio,usage,worker

GB=10**9;CARD={"name":"Card","vram_bytes":12*GB,"vram_used_bytes":4*GB}
P={"class":"color","scale":2,"backend":"lanczos","format":"png","model":"x4plus","memory_percent":80,"device":"cpu"};AI={**P,"backend":"realesrgan","device":"gpu"}

def png(w,h):
    """Only the beginning of a picture: the size is read from there."""
    return b"\x89PNG\r\n\x1a\n"+struct.pack(">I4sIIBBBBB",13,b"IHDR",w,h,8,2,0,0,0)

class Look(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.base=Path(t.name);self.small=self.base/"a.png";self.small.write_bytes(png(512,512));self.big=self.base/"b.png";self.big.write_bytes(png(2048,2048))
    def look(self,params=P,places=None,device="cpu",had=(),gpus=(),ram=(16*GB,4*GB)):
        with patch.object(forecast,"samples",lambda r:list(had)):return forecast.look([self.base],places or [self.small],params,device,gpus=list(gpus),ram=ram)
    def had(self,**kw):return {"backend":"realesrgan","model":"RealESRGAN_x4plus","device":"gpu","format":"png","rate":62,"largest":1024*1024,"pixels":1024*1024,"ram":int(8.7*GB),"vram":int(6.7*GB),"seconds":6.9,**kw}
    def test_the_rule_grows_with_the_picture_and_says_that_it_is_a_rule(self):
        a=self.look();b=self.look(places=[self.small,self.big]);self.assertEqual((a["measured"],a["largest"],b["largest"],a["seconds"],a["vram"],a["tight"]),(0,[1024,1024],[4096,4096],None,None,[]))
        self.assertEqual(b["ram_bytes"],80_000_000+50*4096*4096)  # measured: 671 MiB, 703 MB
        c=self.look({**P,"scale":4,"format":"bc7"},[self.big]);self.assertGreater(c["ram_bytes"],4480*2**20)  # measured. It is more than the 4 GiB that every task was said to need
        self.assertEqual(c["tight"],[]);self.assertEqual(self.look({**P,"scale":4,"format":"bc7"},[self.big],ram=(8*GB,5*GB))["tight"],["ram"])
    def test_the_case_of_the_owner(self):
        """RTX card, 512 to 1024, 8.7 GB of memory and 6.7 GB of the card, told before as 4 and 3."""
        a=self.look(AI,device="gpu",gpus=[CARD]);self.assertGreater(a["ram_bytes"],8.6*GB);self.assertEqual(a["vram"],{"free_bytes":8*GB,"percent":80,"most_bytes":int(6.4*GB),"last_bytes":None})
        b=self.look(AI,device="gpu",gpus=[CARD],had=[self.had()]);self.assertEqual((b["measured"],b["ram_bytes"],b["vram"]["last_bytes"]),(1,int(8.7*GB),int(6.7*GB)));self.assertTrue(b["seconds"][0]<6.9<b["seconds"][1])
        # A larger picture needs more than what was measured, and has no time from a task of another size.
        c=self.look(AI,[self.big],"gpu",had=[self.had()]);self.assertEqual(c["ram_bytes"],int(8.7*GB)+62*(4096*4096-1024*1024));self.assertIsNone(c["seconds"])
        self.assertEqual(c["vram"]["free_bytes"],None)  # no card answered
        self.assertEqual(self.look({**AI,"memory_percent":30},device="gpu",gpus=[{**CARD,"vram_used_bytes":9*GB}])["tight"],["vram"])
    def test_only_the_same_method_counts(self):
        for x in ({"device":"cpu"},{"model":"RealESRGAN_x2plus"},{"backend":"lanczos","model":None}):self.assertEqual(self.look(AI,device="gpu",had=[self.had(**x)])["measured"],0)
        self.assertEqual(self.look(AI,device="gpu",had=[self.had(ram=1000)])["ram_bytes"],62*1024*1024)  # never less than nothing for the rest
    def test_a_picture_that_cannot_be_measured_is_told(self):
        x=self.base/"c.tga";x.write_bytes(b"\0"*50);a=self.look(places=[x]);self.assertEqual((a["unknown"],a["ram_bytes"],a["largest"]),(1,None,None));self.assertEqual(self.look(places=[x,self.small])["unknown"],1)

class Hour(unittest.TestCase):
    """The history of the computer: what was seen, never what was not."""
    def sample(self,gpu=None,cpu=10.0,ram=GB):return {"cpu_percent":cpu,"ram_used_bytes":ram,"ram_bytes":16*GB,"gpus":[] if gpu is None else [{"load_percent":gpu,"vram_used_bytes":2*GB,"vram_bytes":12*GB,"temperature_c":50,"power_w":None}]}
    def test_points_are_means_with_the_largest_beside_and_a_pause_has_none(self):
        h=monitor.History();now=1_800_000_000.0
        for i in range(1800):
            if not 600<=i<900:h.add(self.sample(gpu=97 if i==1500 else 5),at=now-3600+2*i)
        a=h.look(60,now);v=a["series"]["gpu_load_percent"];self.assertEqual((a["samples"],len(a["at"])<=240,v["most"],v["least"],max(v["tops"])),(1500,True,97,5,97));self.assertLess(max(v["means"]),30)
        self.assertGreater(max(b-a for a,b in zip(a["at"],a["at"][1:])),590);self.assertIsNone(a["series"]["gpu_power_w"]);self.assertEqual(a["series"]["ram_used_bytes"]["full"],16*GB)
        self.assertEqual(h.look(2,now)["samples"],60);self.assertEqual(monitor.History().look(5)["series"]["cpu_percent"],None)
        h.add(self.sample(),at=now+3000);self.assertGreaterEqual(h.rows[0][0],now-600)  # older than an hour is gone
    def test_the_table_replaces_nothing(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);h=monitor.History()
        with self.assertRaisesRegex(ValueError,"Nothing was measured"):h.export(t.name,5,authorized=True)
        h.add(self.sample(gpu=5),at=1000);h.add(self.sample(),at=1002);a=h.export(t.name,5,authorized=True,now=1003);b=h.export(t.name,5,authorized=True,now=1003);self.assertNotEqual(a["path"],b["path"]);rows=list(csv.reader(Path(a["path"]).read_text(encoding="utf-8-sig").splitlines()))
        self.assertEqual((len(rows),rows[0][:2],rows[1][:2],rows[2][1]),(3,["time_utc","gpu_load_percent"],["1970-01-01T00:16:40Z","5"],""))
        with self.assertRaisesRegex(ValueError,"folder"):h.export("relative",5,authorized=True,now=1003)

class Real(unittest.TestCase):
    def test_a_finished_task_is_what_the_next_one_is_told_from(self):
        """The real engine and a real worker, with the classic method."""
        try:
            import numpy  # noqa: F401
            from PIL import Image
        except ImportError:self.skipTest("needs Pillow and NumPy")
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);base=Path(t.name).resolve();e=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(base/"home")});e.start();self.addCleanup(e.stop)
        root=base/"p";projects.init(root,"demo","Demo",authorized=True);s=studio.Service(studio.Register(base/"home"));self.addCleanup(s.close);pid=s.projects.add(root);Image.new("RGB",(256,256),(90,60,30)).save(root/"inputs/a.png");f=artifacts.add(root,"inputs/a.png",authorized=True,origin="test")["id"]
        ask=lambda:studio.answer(s,json.dumps({"id":1,"method":"jobs.plan","params":{"project":pid,"type":"texture-upscale","files":[f],"params":{"class":"color"}}}))["result"]["forecast"]
        a=ask();self.assertEqual((a["measured"],a["device"],a["largest"]),(0,"cpu",[512,512]));q=jobs.Queue(root);j=q.submit(jobs.describe(root,"texture-upscale",[f],params={"class":"color"},mode="local"))["job_id"]
        worker.work(root,location="local",authorized=True,max_jobs=1,keep_free=1);self.assertEqual(q.show(j)["state"],"done");u=usage.of(root,j)
        if not u["memory_peak_bytes"]:self.skipTest("this system tells no memory")
        b=ask();self.assertEqual(b["measured"],1);self.assertGreaterEqual(b["ram_bytes"],u["memory_peak_bytes"]);self.assertLess(b["ram_bytes"],u["memory_peak_bytes"]*1.2)

if __name__=="__main__":unittest.main()
