"""v4.6.0, issue 67: frame times are recorded with PresentMon from the window. PresentMon is a stand-in here, but a real other process."""
import json
import os
import shutil
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import test_v420
from reverseforge import diagnostics,framecapture,moves,studio

class Capture(test_v420.Base):
    def setUp(self):
        super().setUp();self.exe=self.base/"PresentMon-9.9.9-x64.exe";shutil.copy(HERE/"presentmon_standin.py",self.exe);real=framecapture.Captures._run;self.made=[]
        def run(s,args,**kw):self.made.append(real(s,[sys.executable,*args],**kw));return self.made[-1]
        for p in (patch.object(framecapture.Captures,"_run",run),patch.object(framecapture,"_places",lambda:[]),patch.object(framecapture,"programs",lambda folders=():{"supported":True,"programs":[{"pid":4242,"name":"jogo.exe","title":"Jogo","game":True}]}),patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"home")})):p.start();self.addCleanup(p.stop)
    def choose(self):return self.call("captures.choose",path=str(self.exe))
    def record(self,how="",wait=True,**kw):
        n=len(self.made)
        with patch.dict(os.environ,{"STANDIN":how}):
            self.assertEqual(self.call("captures.start",project=self.p,pid=4242,name_="jogo.exe",**{"seconds":10,"delay":0,**kw})["status"],"started")
            for _ in range(600):
                if (s:=self.call("captures.state"))["state"] not in ("running","stopping") or not wait and s["step"]=="record" and len(self.made)>n:return s  # the program itself has to run, with its variable
                time.sleep(.02)
        self.fail(s)
    def test_found_chosen_and_nothing_else(self):
        self.assertIsNone(self.call("captures.tools",project=self.p)["tool"]);self.assertRaisesRegex(ValueError,"PresentMon was not found",self.record);other=self.base/"PresentMonitor.exe";other.write_bytes(b"MZ");self.assertRaisesRegex(ValueError,"not the console program",self.call,"captures.choose",path=str(other))
        self.assertEqual(self.choose()["tool"],{"path":str(self.exe),"chosen":True});t=self.call("captures.tools",project=self.p);self.assertEqual((t["tool"]["path"],t["programs"][0]["name"]),(str(self.exe),"jogo.exe"));self.exe.unlink();self.assertIsNone(framecapture.tool())
    def test_a_recording_becomes_a_file_that_can_be_compared(self):
        self.choose();a=[self.record(side=s) for s in ("before","before","after")];self.assertEqual([(x["state"],Path(x["path"]).name) for x in a],[("done","jogo-antes-1.csv"),("done","jogo-antes-2.csv"),("done","jogo-depois-1.csv")]);self.assertEqual((a[0]["frames"],a[0]["early"]),(1200,False))
        r=self.call("files.frames-compare",project=self.p,before=[a[0]["file"],a[1]["file"]],after=[a[2]["file"]]);self.assertEqual((r["captures"],r["files"]["after"]),({"before":2,"after":1},[a[2]["file"]]));self.assertIsNotNone(r["metrics"]["fps_average"]);self.assertEqual(list((self.root/"private/partial").iterdir()),[])
        for bad in (([a[0]["file"]],[a[0]["file"]]),(["A-"+"0"*16],[a[0]["file"]]),([],[a[0]["file"]])):self.assertRaises(ValueError,self.call,"files.frames-compare",project=self.p,before=bad[0],after=bad[1])
    def test_a_stop_keeps_what_was_recorded(self):
        self.choose();self.record("long",wait=False);row=next(r for r in self.call("activity.now")["rows"] if r["kind"]=="capture");self.assertEqual((row["title"],row["unit"],row["total"],row["project"]),("jogo.exe","seconds",10,self.p));self.assertRaisesRegex(ValueError,"Another recording",self.record);self.call("captures.stop")
        for _ in range(600):
            if (s:=self.call("captures.state"))["state"] not in ("running","stopping"):break
            time.sleep(.02)
        self.assertEqual((s["state"],s["early"]),("done",True));self.assertFalse([r for r in self.call("activity.now")["rows"] if r["kind"]=="capture"])
    def test_what_goes_wrong_is_said(self):
        self.choose()
        for how,text in (("rights","does not let this account"),("silent","recorded nothing .exit code 3"),("short","cannot be used")):
            with self.subTest(how):s=self.record(how);self.assertEqual(s["state"],"failed");self.assertRegex(s["error"],text)
        self.assertEqual(list((self.root/"private/partial").iterdir()),[]);self.assertRaises(ValueError,self.call,"captures.start",project=self.p,pid=4242,name_="jogo.exe",seconds=5)
    def test_only_options_that_the_version_has(self):
        old=self.base/"PresentMon-1.exe";old.write_bytes(" ".join(framecapture._NEEDED).encode("utf-16-le"));c=framecapture.command(old,7,"o.csv",10,0,"S");self.assertNotIn("--session_name",c);self.assertNotIn("--no_console_stats",c);self.assertIsNone(framecapture._end(old,"S"));self.assertRaisesRegex(ValueError,"cannot wait",framecapture.command,old,7,"o.csv",10,5,"S")
        c=framecapture.command(self.exe,7,"o.csv",10,5,"S");self.assertEqual(c[1:9],["--process_id","7","--output_file","o.csv","--timed","10","--terminate_after_timed","--delay"]);self.assertEqual(framecapture._end(self.exe,"S")[1:],["--terminate_existing_session","--session_name","S"])
    def test_a_picture_of_a_removed_file_is_no_warning(self):
        """The page asked for a small picture while its file was removed, and the diagnosis showed that as a problem."""
        with patch.object(diagnostics,"log",wraps=diagnostics.log) as log:
            line=lambda m,**p:json.loads(json.dumps(studio.answer(self.s,json.dumps({"id":1,"method":m,"params":p}))));self.assertEqual(line("images.show",project=self.p,file="A-"+"0"*16)["error"]["code"],"not_found");self.assertEqual(line("files.inspect",project=self.p,file="A-"+"0"*16)["error"]["code"],"not_found")
        said={c.args[1]:c.args[0] for c in log.call_args_list if not c.args[1].endswith(".start")};self.assertEqual(said,{"images.show":"DEBUG","files.inspect":"WARNING"})
    def test_a_test_of_the_gpu_has_a_beginning_and_an_end_that_belong_together(self):
        with patch.object(diagnostics,"log",wraps=diagnostics.log) as log,patch("reverseforge.needs.facts",return_value={"gpus":[],"packages":{},"gpu_check":{"status":"usable","usable":True,"python":"3.11.9","probe":{"name":"Card","torch":"2","cuda":"12.8"}}}),patch.object(diagnostics,"failure") as bad:
            real=diagnostics.current;ops=[];log.side_effect=lambda *a,**k:ops.append((a[0],a[1],real(),k.get("data")));self.call("tools.list",probe=True)
        rows=[x for x in ops if x[1] in ("gpu.test.start","gpu.test") and x[0]=="INFO"];self.assertEqual([x[1] for x in rows],["gpu.test.start","gpu.test"]);self.assertEqual(rows[0][2],rows[1][2]);self.assertEqual(rows[1][3],{"status":"usable","device":"Card","python":"3.11.9","torch":"2","cuda":"12.8"});bad.assert_not_called()
class Long(unittest.TestCase):
    def run_(self,f,stop=False):
        class R(moves.Runner):PART="workshop";BUSY="busy"
        r=R();self.rows=[]
        with patch.object(diagnostics,"log",side_effect=lambda level,event,text=None,**k:self.rows.append((level,event,(k.get("data") or {}).get("status"),bool(k.get("error"))))):r._start("download",f);stop and r.stop();r.thread.join(10)
        return r.state()["state"]
    def test_beginning_end_failure_and_stop(self):
        """Issue 67: a long action has a row when it begins and one that says how it ended. A stop by the person is no fault."""
        begin=("INFO","workshop.download.start",None,False);self.assertEqual((self.run_(lambda tell:{}),self.rows),("done",[begin,("INFO","workshop.download","done",False)]))
        def broken(tell):raise ValueError("no")
        self.assertEqual((self.run_(broken),self.rows),("failed",[begin,("WARNING","workshop.download",None,True)]))
        def cut(tell):time.sleep(.2);raise OSError("cut off")
        self.assertEqual((self.run_(cut,True),self.rows),("stopped",[begin,("INFO","workshop.download","stopped",False)]))
class Programs(unittest.TestCase):
    def test_the_list_of_this_computer(self):
        r=framecapture.programs([str(HERE)]);self.assertEqual(r["supported"],os.name=="nt")
        for p in r["programs"]:self.assertEqual(set(p),{"pid","name","title","game"});self.assertNotIn("\\",p["name"])

if __name__=="__main__":unittest.main()
