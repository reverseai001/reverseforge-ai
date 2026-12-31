"""What happens when the time of a Ghidra analysis ends. A program of this test stands in for Ghidra."""
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from reverseforge import analysis,evidence,ghidra,quickmap,worker
from tests import test_v713
from tests.test_v714 import row

class Time(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.asked=[];self.home=self.root/"ghidra";(self.home/"support").mkdir(parents=True)
        for n in ("analyzeHeadless","analyzeHeadless.bat"):(self.home/"support"/n).touch()
        self.target=self.root/"a.exe";self.target.write_bytes(test_v713.windows())
    def tool(self,answers):
        """answers: for each start, (what the tool said, how it ended, the addresses, a torn end)."""
        def run(args,timeout):
            said,status,rows,torn=answers[len(self.asked)];self.asked.append((args,timeout));Path(args[args.index("RFExport.java")+1]).write_text("".join(json.dumps(row("FUN_"+a,a))+"\n" for a in rows)+torn);return {"status":status,**({"stdout":said} if said is not None else {})}
        return patch.object(ghidra,"run_tool",side_effect=run)
    def go(self,*answer,**more):
        with self.tool([answer]):return ghidra.decompile(self.target,self.root/"o",self.home,authorized=True,timeout=100,**more)
    def job(self,*answers,most=2000):
        work=self.root/"work";(work/"out").mkdir(parents=True);t=worker.TYPES["decompile"];data={"id":"A-"+"0"*16,"size":self.target.stat().st_size,"sha256":evidence.digest_bytes(self.target.read_bytes())}
        ctx=SimpleNamespace(work=work,out=work/"out",params=t.check({"max_functions":most},[data]),seconds=600,checkpoint=None,inputs=[(self.target,data)],save=lambda *a:None)
        with self.tool(answers),patch.object(worker.capabilities,"ghidra_home",return_value=self.home),contextlib.redirect_stdout(io.StringIO()):t.run(ctx)
        return json.loads((work/"out/ghidra-run.json").read_text())
    def test_the_time_is_shared_out(self):
        r=self.go("","ok",["140001000"],"",known_first=False);args,_=self.asked[0];at=args.index("RFOptions.java");self.assertEqual(args[at-1:at+3],["-preScript","RFOptions.java","60","100"]);self.assertLess(at,args.index("RFExport.java"));self.assertEqual(args[args.index("-analysisTimeoutPerFile")+1],"60")
        self.assertEqual((r["limit_reached"],"cut_by_time" in r),(False,False))
    @unittest.skipUnless(test_v713.capstone,test_v713.MISSING)
    def test_ghidra_begins_with_what_the_map_knows(self):
        told=[]
        def run(args,timeout):told.append(Path(args[args.index("RFOptions.java")+3]).read_text().split("\n")[:-1]);Path(args[args.index("RFExport.java")+1]).write_text(json.dumps(row("FUN_1","140001000"))+"\n");return {"status":"ok"}
        with patch.object(ghidra,"run_tool",side_effect=run):r=ghidra.decompile(self.target,self.root/"o",self.home,authorized=True,timeout=100)
        self.assertEqual(told,[["F 140001000","F 140001040","F 140001080"]]);self.assertEqual(r["known_first"],{"functions":3,"stubs":0,"jumps":0})  # 1060 is only an address in a register: a guess
    def test_what_the_map_cannot_read_goes_to_ghidra_as_before(self):
        self.target.write_bytes(b"\x7fELF"+bytes(60));self.assertNotIn("known_first",self.go("","ok",["140001000"],""));self.assertEqual(self.asked[0][0][self.asked[0][0].index("RFOptions.java")+3],"-postScript")
    def test_a_large_program_gets_less_for_each_function(self):
        with patch.object(ghidra,"LARGE",10):self.go("","ok",["140001000"],"")
        args=self.asked[0][0];self.assertEqual(args[args.index("RFOptions.java")+1],"10")
    def test_what_ghidra_did_not_finish_is_told(self):
        for said,part in (("ERROR Analysis timed out at 60 seconds. Processing not completed","analysis"),("INFO RFExport.java> ReverseForge: the time ended after 128 of 900 functions","reading")):
            with self.subTest(part):
                self.asked.clear();self.root=Path(tempfile.mkdtemp(dir=self.root));r=self.go(said,"ok",["140001000"],"");self.assertEqual((r["status"],r["cut_by_time"],r["limit_reached"],r["more_to_read"]),("ok",[part],True,part=="reading"))
    def test_a_stopped_ghidra_leaves_its_whole_functions(self):
        r=self.go(None,"timeout",["140001000","140001040"],'{"address":"1400');self.assertEqual((r["status"],r["cut_by_time"],r["functions_exported"],r["limit_reached"]),("incomplete",["export"],2,True))
    def test_too_little_memory_is_told(self):
        r=self.go("java.lang.OutOfMemoryError: Java heap space","ok",[],"");self.assertEqual(r["status"],"incomplete");self.assertIn("GHIDRA_HEADLESS_MAXMEM",r["hint"])
    def test_a_torn_line_without_a_stop_is_still_an_error(self):
        r=self.go("","ok",["140001000"],'{"address":"1400');self.assertIn("export_error",r);self.assertEqual(r["status"],"incomplete")
    def test_a_job_keeps_the_result_of_a_stopped_first_step(self):
        r=self.job((None,"timeout",["140001000"],""));self.assertEqual((r["status"],r["functions_exported"],len(self.asked)),("incomplete",1,1))
    def test_a_job_fails_when_there_is_nothing(self):
        with self.assertRaisesRegex(ValueError,"incomplete"):self.job((None,"timeout",[],""))
    def test_an_analysis_that_was_cut_stays_cut_in_the_next_steps(self):
        kept=self.root/"kept";(self.home/"Ghidra").mkdir();(self.home/"Ghidra/application.properties").write_text("application.version=12.2\n");same=dict(detail=False,project=kept)
        self.go("Analysis timed out at 5 seconds.\nReverseForge: the time ended after 1 of 5 functions","ok",["140001000"],"",**same);(self.root/"o").rename(self.root/"one");self.asked.clear()
        r=self.go("","ok",["140001040"],"",after=self.root/"one",**same);self.assertEqual((r["functions_exported"],r["cut_by_time"],r["limit_reached"],r["more_to_read"]),(2,["analysis"],True,False))
        args=self.asked[0][0];self.assertEqual(args[args.index("RFOptions.java")+1],"-")

class Stubs(unittest.TestCase):
    def test_the_stubs_that_code_calls_go_first(self):
        # Told only later that __stack_chk_fail never returns, Ghidra repaired SQLite call by call: 263 seconds instead of 0.05.
        call=lambda t,kind="call":{"kind":kind,"site":"00101000","target":t,"target_name":"x"};rows=[{"address":"00101000","found_by":"unwind","xrefs":[call("00100020"),call("00100020"),call("00101000"),call("00100030","data")]},{"address":"00101100","found_by":"pointer","xrefs":[call("00100010")]}]
        with patch.object(quickmap,"read",return_value={"full":True,"rows":rows,"shift":0x100000,"stubs":[(0x10,0x40)],"tables":[(0x1030,8,4)],"switches":[(0x1005,[0x1010,0x1020])]}):got=quickmap.known("x")
        self.assertEqual(got[:2],["S 00100010","S 00100020"]);self.assertIn("F 00101000",got);self.assertEqual(got[-1],"J 00101005 00101010 00101020");self.assertEqual(sum(x[0]=="S" for x in got),2);self.assertIn("T 00101030 8 4",got)
        script=(Path(ghidra.__file__).parent/"ghidra_scripts/RFOptions.java").read_text(encoding="utf-8");at=[script.index(x) for x in ("endless(); read(stubs)","make(stubs);","read(starts);")];self.assertEqual(at,sorted(at))

class Tree(unittest.TestCase):
    def test_nothing_that_a_tool_started_goes_on(self):
        with tempfile.TemporaryDirectory() as t:
            mark=Path(t)/"mark";inner=f"import time\nfor n in range(600):open({str(mark)!r},'w').write(str(n));time.sleep(.05)";outer=f"import subprocess,sys;subprocess.run([sys.executable,'-c',{inner!r}])"
            with patch.object(analysis,"tool_version",return_value=None):r=analysis.run_tool([sys.executable,"-c",outer],timeout=3)
            self.assertEqual(r["status"],"timeout");self.assertTrue(mark.is_file());time.sleep(.3);was=mark.read_text();time.sleep(.5);self.assertEqual(mark.read_text(),was)
if __name__=="__main__":unittest.main()
