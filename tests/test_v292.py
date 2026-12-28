"""v2.9.2: PresentMon captures. All files are made here; none comes from a real game."""
import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import test_v19 as v19
from reverseforge import cli,presentmon as pm

class Frames(v19.Base):
    def file(self,name,columns,rows):p=self.root/name;p.write_text("\n".join([",".join(columns),*(",".join(map(str,r)) for r in rows)])+"\n");return p
    def v2(self,name,times,gpu=None,app="demo.exe",extra=(),shown=lambda i:"10"):
        return self.file(name,["Application","ProcessID","SwapChainAddress","PresentMode","CPUStartTime","FrameTime","CPUBusy","GPUBusy","DisplayedTime","ClickToPhotonLatency"],[*[(app,7,"0x1","Hardware: Independent Flip",i,t,2,gpu if gpu is not None else t/2,shown(i),"NA") for i,t in enumerate(times)],*extra])
    def test_numbers(self):
        r=pm.report(self.v2("a.csv",[10]*990+[50]*10,shown=lambda i:"NA" if i<5 else "10"));self.assertEqual((r["generation"],r["frames"],r["fps_average"],r["fps_low_1_percent"],r["fps_low_01_percent"]),("2.x",1000,96.15,20.0,20.0));self.assertEqual(r["frame_ms"],{"median":10,"p95":10,"p99":10,"max":50});self.assertEqual((r["frames_over_twice_the_median"],r["not_displayed"],r["gpu_busy_95_percent_of_frame"]),(10,5,0));self.assertIsNone(r["click_to_photon_ms_average"]);self.assertTrue(any("latency" in m for m in r["missing"]))
        r=pm.report(self.v2("b.csv",[10]*50,gpu=9.9));self.assertEqual(r["gpu_busy_95_percent_of_frame"],1);self.assertIsNone(r["fps_low_1_percent"])
    def test_three_versions(self):
        old=self.file("1.csv",["Application","ProcessID","SwapChainAddress","Runtime","SyncInterval","PresentFlags","Dropped","TimeInSeconds","msInPresentAPI","msBetweenPresents","msGPUActive"],[("d.exe",1,"0x1","DXGI",0,0,int(i%10==0),i/100,.1,10,8) for i in range(100)]);r=pm.report(old);self.assertEqual((r["generation"],r["fps_average"],r["not_displayed"],r["gpu_busy_ms_average"]),("1.x",100,10,8));self.assertIn("CPU times",r["missing"])
        new=self.file("3.csv",["Application","ProcessID","SwapChainAddress","FrameType","CPUStartTime","MsCPUBusy","MsGPUBusy","MsBetweenPresents"],[x for i in range(60) for x in (("d.exe",1,"0x1","Application",i,3,9,10),("d.exe",1,"0x1","AMD_AFMF",i,"NA","NA","NA"))]);r=pm.report(new);self.assertEqual((r["generation"],r["frames"],r["fps_average"],r["frames_by_type"]),("current",60,100,{"Application":60,"AMD_AFMF":60}))
    def test_choice_of_program_and_start(self):
        p=self.v2("a.csv",[10]*100,extra=[("dwm.exe",2,"0x9","Composed: Flip",i,16,1,1,"10","NA") for i in range(200)]);self.assertEqual(pm.report(p)["application"],"dwm.exe");self.assertEqual(pm.report(p,application="DEMO.exe")["frames"],100);self.assertRaisesRegex(ValueError,"demo.exe",pm.report,p,application="x");p=self.v2("s.csv",[100]*10+[10]*100);r=pm.report(p,skip_seconds=1);self.assertEqual((r["skipped"],r["frame_ms"]["max"]),(10,10))
    def test_refused(self):
        for name,text in (("a",""),("b","x,y\n1,2\n"),("c","Application,ProcessID,SwapChainAddress\n"),("d","Application,ProcessID,SwapChainAddress,CPUStartTime,CPUStartTime\n")):
            (self.root/name).write_text(text)
            with self.subTest(name),self.assertRaises(ValueError):pm.report(self.root/name)
        self.assertRaisesRegex(ValueError,"30",pm.report,self.v2("few",[10]*9))
    def test_unusable_rows_are_counted(self):
        p=self.v2("odd",[10]*40,extra=[("demo.exe",7,"0x1","m",0,t,1,1,1,"NA") for t in ("NA","inf",-1,0,"x")]+[("demo.exe",7)]);r=pm.report(p);self.assertEqual((r["frames"],r["unusable_frames"],r["incomplete_rows"]),(40,5,1))
    def test_comparison(self):
        runs=lambda n,ms:[self.v2(f"{n}{i}.csv",[m]*200) for i,m in enumerate(ms)];slow=runs("a",(10,10.2,10.1));r=pm.compare(slow,runs("b",(8,8.1,8.2)));self.assertEqual({r["metrics"][k]["result"] for k in ("fps_average","fps_low_1_percent","frame_ms_p99","gpu_busy_ms_average")},{"better"});self.assertIsNone(r["metrics"]["click_to_photon_ms_average"]);self.assertTrue(any("Generated" in n for n in r["notes"]))
        self.assertEqual(pm.compare(slow,runs("c",(10.05,9.9,10.3)))["metrics"]["fps_average"]["result"],"no clear difference");self.assertEqual(pm.compare(slow,runs("d",(12,13,14)))["metrics"]["fps_average"]["result"],"worse");r=pm.compare(slow[:1],runs("e",(5,)));self.assertEqual(r["metrics"]["fps_average"]["result"],"no clear difference")
        r=pm.compare(slow,[self.v2(f"o{i}.csv",[8]*200,app="other.exe") for i in range(3)]);self.assertTrue(any("different programs" in n for n in r["notes"]));self.assertRaises(ValueError,pm.compare,[],slow)
    def test_commands(self):
        a=str(self.v2("a.csv",[10]*100));out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(cli.main(["frame-report",a]),0)
        self.assertEqual(json.loads(out.getvalue())["fps_average"],100)
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(cli.main(["frame-compare","--before",a,"--after",a]),0)
if __name__=="__main__":unittest.main()
