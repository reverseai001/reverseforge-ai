"""Several tools read one program: every reading stays, and what they say differently is told with its origin."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v713
from reverseforge import artifacts,choice,crosscheck,evidence,ghidra,jobs,knowledge,projects,readers,worker

def row(name,address,calls=(),**more):
    return {"name":name,"address":address,"status":"ok","pseudo_c":f"void {name}(void)\n{{\n}}\n","xrefs":[{"kind":"call","site":address,"target":t,"target_name":""} for t in calls],"xref_partial":False,**more}

@unittest.skipUnless(test_v713.capstone,test_v713.MISSING)
class Readings(test_v713.test_v450.Index):
    """The map of the little program holds 1000 (calls 1040), 1040, 1060 and 1080 (calls 1040)."""
    for n in dir(test_v713.test_v450.Index):
        if n.startswith("test"):locals()[n]=None  # they run where they are written
    def setUp(self):super().setUp();self.exe=self.file(self.pid,"engine.exe",test_v713.windows());self.job("map",self.exe);self.sha=next(r["binary"] for r in knowledge.overview(self.p)["runs"] if r["kind"]=="map")
    def ghidra(self,*rows,limit=False,n="g"):
        d=self.p/"runs"/n;d.mkdir(parents=True);raw=b"".join(json.dumps(r).encode()+b"\n" for r in rows);(d/"functions.jsonl").write_bytes(raw)
        (d/"ghidra-run.json").write_text(json.dumps({"status":"ok","tool_version":"12.2","input":{"sha256":self.sha,"format":"PE"},"functions_sha256":evidence.digest_bytes(raw),"limit_reached":limit}));knowledge.add(self.p,d,authorized=True)
    def test_one_reading_has_nothing_to_compare(self):
        self.assertIsNone(crosscheck.compare(self.p,self.sha));self.assertNotIn("other_tool",knowledge.show(self.p,"F0001",binary=self.sha))
        with self.assertRaisesRegex(ValueError,"Only one tool"):knowledge.show(self.p,"differences",binary=self.sha)
    def test_differences_name_both_sides(self):
        self.ghidra(row("entry","140001000",["140001040"]),row("FUN_1040","140001040",["140001060"]),row("FUN_1060","140001060"),row("FUN_1090","140001090",found_by="gap"))
        d=knowledge.show(self.p,"differences",binary=self.sha);self.assertEqual((d["functions_in_both"],d["differences"]),(3,{"start":2,"calls":1}));self.assertEqual([(r["address"],r["what"],r["only"]) for r in d["rows"]],[("140001040","calls",{"ghidra":["140001060"]}),("140001080","start","map"),("140001090","start","ghidra")])
        self.assertEqual({k:v["tool"] for k,v in d["tools"].items()},{"ghidra":"Ghidra","map":"quick map"});self.assertEqual(d["rows"][2]["certainty"],"inferred");self.assertNotIn("not_finished",d)
        x=knowledge.show(self.p,"F0002",binary=self.sha);self.assertEqual((x["name"],x["other_tool"]["calls_only_here"]),("FUN_1040",["140001060"]));self.assertEqual(knowledge.show(self.p,x["other_tool"]["id"],binary=self.sha,run=x["other_tool"]["run"])["address"],"140001040")
        self.assertEqual(knowledge.show(self.p,"F0004",binary=self.sha)["other_tool"]["start"],"not seen");self.assertNotIn("other_tool",knowledge.show(self.p,"F0001",binary=self.sha))  # the same in both costs no word
        self.assertEqual({r["kind"] for r in knowledge.overview(self.p)["runs"]},{"ghidra","map"})
    def test_a_guess_is_confirmed_by_another_way_to_find_it(self):
        self.ghidra(row("FUN_1000","140001000",["140001040"]),row("FUN_1040","140001040"),row("FUN_1060","140001060",found_by="gap"),row("FUN_1080","140001080",["140001040"]))
        x=knowledge.show(self.p,"F0003",binary=self.sha);self.assertEqual((x["certainty"],x["other_tool"]["start"],x["other_tool"]["tool"]),("inferred","confirmed","quick map"));self.assertEqual(knowledge.show(self.p,"differences",binary=self.sha)["rows"],[])
    def test_a_reading_that_ended_early_is_not_held_against_the_other(self):
        self.ghidra(row("entry","140001000",["140001040"]),limit=True);d=knowledge.show(self.p,"differences",binary=self.sha);self.assertEqual((d["rows"],d["not_finished"]),([],["ghidra"]))
        m=next(r["run"] for r in knowledge.overview(self.p)["runs"] if r["kind"]=="map");self.assertNotIn("other_tool",knowledge.show(self.p,"F0002",binary=self.sha,run=m));self.assertEqual(knowledge.show(self.p,"F0001",binary=self.sha,run=m)["other_tool"]["code"],"there")
    def test_a_reading_of_chosen_functions_stays_beside_the_map(self):
        d=self.p/"runs/s";d.mkdir(parents=True);raw=json.dumps(row("FUN_1080","140001080",["140001040"])).encode()+b"\n";(d/"functions.jsonl").write_bytes(raw)
        (d/"ghidra-run.json").write_text(json.dumps({"status":"ok","tool_version":"12.2","input":{"sha256":self.sha,"format":"PE"},"functions_sha256":evidence.digest_bytes(raw),"limit_reached":True,"only":1}));knowledge.add(self.p,d,authorized=True)
        self.assertEqual({r["kind"] for r in knowledge.overview(self.p)["runs"]},{"map","spot"});self.assertEqual(knowledge.coverage(self.p,self.sha)["kind"],"map")  # what shows all stays the default
        self.assertIsNone(crosscheck.compare(self.p,self.sha));x=knowledge.show(self.p,"F0004",binary=self.sha)["other_tool"];self.assertEqual((x["code"],x["tool"]),("there","Ghidra"));self.assertIn("void FUN_1080",knowledge.show(self.p,x["id"],binary=self.sha,run=x["run"])["text"]);self.assertNotIn("other_tool",knowledge.show(self.p,"F0001",binary=self.sha))
        with self.assertRaisesRegex(ValueError,"only chosen functions"):knowledge.show(self.p,"differences",binary=self.sha)
    def test_pages(self):
        self.ghidra(row("entry","140001000",["140001040"]));a=crosscheck.listing(self.p,self.sha,0,2);b=crosscheck.listing(self.p,self.sha,a["next_offset"],2);self.assertEqual([r["address"][-4:] for r in a["rows"]+b["rows"]],["1040","1060","1080"]);self.assertNotIn("next_offset",b)
    def test_the_same_engine_twice_is_one_witness(self):
        self.assertTrue(crosscheck.independent("ghidra","map","starts"));self.assertFalse(crosscheck.independent("ghidra","map","code"));self.assertFalse(crosscheck.independent("ghidra","ghidra","code"))

PE={"format":"PE","architecture":"x86_64","managed":False,"size":1000}
class Choice(unittest.TestCase):
    """Which reader for which program, and which functions of a map need the deeper one."""
    def way(self,goal="understand",**more):return [(x["reader"],x["state"]) for x in readers.route({**PE,**more},goal)]
    def test_the_program_decides(self):
        self.assertEqual(self.way(),[("map","open"),("outline","open"),("ghidra","open")]);self.assertEqual(self.way(format="ELF",architecture="MIPS"),[("map","not_measured"),("outline","open"),("ghidra","open")])
        self.assertEqual(self.way(managed=True),[("outline","open"),("source","open")]);self.assertEqual(self.way(format="APK",architecture=None),[("outline","open"),("source","open")]);self.assertEqual(self.way(format="unknown"),[])
        self.assertIn({"what":"map_cannot"},readers.route({**PE,"architecture":"ARM"})[-1]["why"])
    def test_the_goal_decides(self):
        self.assertEqual(self.way("map"),[("map","open"),("outline","open")]);self.assertEqual(self.way("code"),[("ghidra","open")]);self.assertEqual(self.way("check"),[("map","open"),("ghidra","open")]);self.assertRaises(ValueError,self.way,"best")
        self.assertEqual([x["state"] for x in readers.route(PE,"check",have=("map",))],["done","open"])
    def test_every_reader_runs_as_a_job(self):
        for r in readers.READERS.values():self.assertIn(r["job"],worker.TYPES);self.assertIn(r["depth"],readers.DEPTH.values())
    def rows(self,*how):return [{"name":f"f{i}","address":f"{0x1000+i*64:08x}","size":64,"found_by":h,"strings":[],"xrefs":[]} for i,h in enumerate(how)]
    def test_doubts_come_first_and_the_reasons_stay(self):
        rows=self.rows(*["unwind"]*60,"gap");rows[5]["xrefs"]=[{"kind":"call","target":rows[9]["address"],"target_name":""}]*1;rows[7]["strings"]=[{"text":"damage"}]*3
        d=readers.escalate(rows,{"status":"ok"},most=4,small=0);self.assertEqual(d["decision"],"some");self.assertEqual(len(d["read"]),4);self.assertLessEqual({rows[i]["address"] for i in (60,7,9)},set(d["read"]));self.assertEqual([w["what"] for w in d["why"]],["guessed_starts","central_functions"])
        self.assertEqual(readers.near(rows,[rows[5]["address"]]),[rows[9]["address"]]);self.assertEqual(readers.near(rows,[rows[5]["address"],rows[9]["address"]]),[])
    def test_a_map_of_guesses_asks_for_the_whole_analysis(self):
        self.assertEqual(readers.escalate(self.rows("unwind","gap","gap"),{"status":"ok"},small=0)["decision"],"whole");self.assertEqual(readers.escalate(self.rows("unwind"),{"status":"partial"},small=0)["why"],[{"what":"map_not_finished"}])
        small=self.rows("unwind");small[0]["size"]=4;self.assertEqual(readers.escalate(small,{"status":"ok"},small=0),{"decision":"none","why":[],"read":[]})

class Plan(unittest.TestCase):
    """The plan for a wish names the readers in the order of their depth, and never fewer than before."""
    def jobs(self,wish,tools=("ghidra","java"),raw=None):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);p=root/"p";projects.init(p,"demo","Demo",authorized=True);f=root/"game.exe";f.write_bytes(raw or test_v713.windows());artifacts.bring(p,f,authorized=True)
            caps={"engine":jobs.__version__,"tools":list(tools),"packages":["capstone"],"ram_bytes":8<<30,"disk_free_bytes":1<<40,"gpus":[],"gpu_check":None};return {x["job"]:x for x in choice.look(p,wish,caps=caps)["tools"]}
    def test_a_bug_gets_the_map_that_goes_deeper(self):
        x=self.jobs("corrigir um bug que trava o jogo");self.assertEqual((x["map"]["on"],x["map"]["params"],x["decompile"]["on"]),(True,{"deepen":"auto"},False));self.assertEqual([w["what"] for w in x["map"]["why"]][-2:],["triage","deepen"]);self.assertEqual(self.jobs("corrigir um bug",tools=())["map"]["params"],{})
    def test_reverse_engineering_keeps_the_whole_analysis(self):
        x=self.jobs("engenharia reversa do programa");self.assertEqual((x["map"]["on"],x["map"]["params"],x["decompile"]["on"]),(True,{},True))
    def test_what_the_map_cannot_read(self):
        raw=bytearray(test_v713.windows());raw[132:134]=b"\xc4\x01";x=self.jobs("engenharia reversa",raw=bytes(raw));self.assertNotIn("map",x);self.assertIn("no_map",[w["what"] for w in x["decompile"]["why"]])

class Deeper(unittest.TestCase):
    """Ghidra reads functions that another tool chose. The program below stands in for Ghidra and keeps what it was asked."""
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.asked=[];self.home=self.root/"ghidra";(self.home/"support").mkdir(parents=True)
        for n in ("analyzeHeadless","analyzeHeadless.bat"):(self.home/"support"/n).touch()
        self.target=self.root/"a.exe";self.target.write_bytes(test_v713.windows())
    def run_tool(self,args,timeout):
        at=args.index("RFExport.java");lines=Path(args[at+5]).read_text().split("\n")[:-1] if len(args)>at+5 and args[at+5].endswith("spots.txt") else None;self.asked.append((args,lines))
        Path(args[at+1]).write_text("".join(json.dumps(row("FUN_"+a,a))+"\n" for a in ([l.split()[0] for l in lines if l.endswith(" 1")] if lines else ["140001000"])));return {"status":"ok"}
    def job(self,kind,params):
        work=self.root/"work";(work/"out").mkdir(parents=True);t=worker.TYPES[kind];data={"id":"A-"+"0"*16,"size":self.target.stat().st_size,"sha256":evidence.digest_bytes(self.target.read_bytes())}
        ctx=SimpleNamespace(work=work,out=work/"out",params=t.check(params,[data]),seconds=600,checkpoint=None,inputs=[(self.target,data)],save=lambda *a:None)
        with patch.object(ghidra,"run_tool",side_effect=self.run_tool),patch.object(worker.capabilities,"ghidra_home",return_value=self.home),contextlib.redirect_stdout(io.StringIO()):t.run(ctx)
        return work/"out"
    def test_only_the_chosen_functions(self):
        r=None
        with patch.object(ghidra,"run_tool",side_effect=self.run_tool):r=ghidra.decompile(self.target,self.root/"o",self.home,authorized=True,spots={"read":["140001000"],"near":["140001040"]})
        args,lines=self.asked[0];self.assertEqual(lines,["140001000 1","140001040 0"]);self.assertIn("-noanalysis",args);self.assertNotIn("RFSign.java",args);self.assertEqual((r["only"],r["limit_reached"],r["functions_exported"]),(1,True,1))
        for bad in ({"read":[]},{"read":["zz"]},{"read":["1;x"]},{"read":["1"]*301}):
            with self.assertRaises(ValueError):ghidra.decompile(self.target,self.root/"p",self.home,authorized=True,spots=bad)
        with self.assertRaises(ValueError):ghidra.decompile(self.target,self.root/"p",self.home,authorized=True,spots={"read":["1"]},project=self.root/"k")
    def test_options(self):
        c=worker.Decompile.check;self.assertEqual(c({"functions":["20","10","10"]},[{}]),{"functions":["10","20"]})
        for bad in ({"functions":[]},{"functions":["0x10"]},{"functions":"10"},{"functions":["10"],"max_functions":5},{"functions":[["10"]]}):self.assertRaises(ValueError,c,bad,[{}])
        m=worker.Map.check;self.assertEqual((m({},[{},{}]),m({"deepen":"no"},[{}]),m({"deepen":"auto"},[{}])),({},{},{"deepen":"auto"}))  # an old job keeps its ID
        self.assertRaises(ValueError,m,{"deepen":"auto"},[{},{}]);self.assertEqual(worker.Map.needs({"deepen":"auto"},[{"size":1}])["tools"],["ghidra"]);self.assertEqual(worker.Map.needs({},[{"size":1}])["tools"],[])
    @unittest.skipUnless(test_v713.capstone,test_v713.MISSING)
    def test_a_job_reads_chosen_functions_with_the_starts_of_the_map(self):
        out=self.job("decompile",{"functions":["140001080"]});self.assertEqual(self.asked[0][1],["140001080 1","140001040 0"]);self.assertEqual(json.loads((out/"ghidra-run.json").read_text())["only"],1)
    @unittest.skipUnless(test_v713.capstone,test_v713.MISSING)
    def test_a_map_goes_deeper_by_itself(self):
        with patch.object(readers,"SMALL",0):out=self.job("map",{"deepen":"auto"})
        e=json.loads((out/"escalation.json").read_text());self.assertEqual((e["decision"],e["from"],e["to"],e["read"]),("some","map","ghidra",["140001000","140001040","140001060"]));self.assertTrue((out/"map-run.json").is_file());self.assertTrue((out/("A-"+"0"*16)/"ghidra-run.json").is_file())
    @unittest.skipUnless(test_v713.capstone,test_v713.MISSING)
    def test_a_small_program_is_analyzed_as_a_whole(self):
        out=self.job("map",{"deepen":"auto"});e=json.loads((out/"escalation.json").read_text());self.assertEqual((e["decision"],e["from"],[w["what"] for w in e["why"]]),("whole","map",["small_program"]));self.assertIsNone(self.asked[0][1]);self.assertTrue((out/"map-run.json").is_file());self.assertNotIn("only",json.loads((out/("A-"+"0"*16)/"ghidra-run.json").read_text()))
    @unittest.skipUnless(test_v713.capstone,test_v713.MISSING)
    def test_what_the_map_cannot_read_goes_to_ghidra_whole(self):
        raw=bytearray(test_v713.linux());raw[18]=8;self.target.write_bytes(raw);out=self.job("map",{"deepen":"auto"});e=json.loads((out/"escalation.json").read_text());self.assertEqual((e["decision"],e["from"],e["why"][0]["what"]),("whole",None,"map_cannot"));self.assertFalse((out/"map-run.json").exists());self.assertIsNone(self.asked[0][1])
    def failing(self,times):
        real=self.run_tool
        def run(args,timeout):
            r=real(args,timeout)
            if len(self.asked)<=times:Path(args[args.index("RFExport.java")+1]).unlink();return {"status":"error","stderr":"no memory"}
            return r
        self.run_tool=run;out=self.job("map",{"deepen":"auto"});return out,json.loads((out/"escalation.json").read_text())
    @unittest.skipUnless(test_v713.capstone,test_v713.MISSING)
    def test_when_the_whole_analysis_fails_the_chosen_functions_are_read(self):
        out,e=self.failing(1);self.assertEqual((e["decision"],e["why"][-1]["what"],[x["decision"] for x in e["failed"]]),("some","whole_failed",["whole"]));self.assertEqual(self.asked[1][1][0],"140001000 1");self.assertIn("only",json.loads((out/("A-"+"0"*16)/"ghidra-run.json").read_text()))
    @unittest.skipUnless(test_v713.capstone,test_v713.MISSING)
    def test_when_ghidra_fails_twice_the_map_stays_and_says_so(self):
        out,e=self.failing(2);self.assertEqual((e["decision"],e["to"],e["why"][-1]["what"],len(e["failed"])),("none",None,"only_the_map",2));self.assertTrue((out/"functions.jsonl").is_file());self.assertFalse((out/("A-"+"0"*16)).exists());self.assertEqual([p.name for p in (self.root/"work").iterdir()],["out"])
    def test_what_earlier_analyses_needed_changes_the_choice(self):
        rows=[{**row("FUN_1","1000"),"found_by":"unwind","size":64,"xrefs":[],"strings":[]}];say={"decision":"whole","why":[{"what":"small_program","count":1}],"read":[]};e=lambda **k:{"runs":2,"failed":0,"seconds":None,**k}
        for expect,left,what in ((e(seconds=[900,1200]),600,"longer_than_the_time"),(e(failed=2),600,"failed_before")):
            d=readers.within(say,rows,expect,left);self.assertEqual((d["decision"],d["why"][-1]["what"],d["read"]),("some",what,["1000"]))
        for expect in (e(seconds=[300,500]),e(runs=1,failed=1),e(runs=0),e(failed=1)):self.assertEqual(readers.within(say,rows,expect,600),say)
        self.assertEqual(readers.within(say,[],e(failed=2),600),say)  # no map: only Ghidra can answer
    @unittest.skipUnless(test_v713.capstone,test_v713.MISSING)
    def test_a_damaged_program_is_no_reason_to_escalate(self):
        self.target.write_bytes(b"MZ nothing")
        with self.assertRaises(ValueError):self.job("map",{"deepen":"auto"})
        self.assertEqual(self.asked,[])
    def test_addresses_on_the_command_line(self):
        from reverseforge.cli_jobs import _params
        self.assertEqual(_params(["functions=0x401000,140001A20"]),{"functions":["401000","140001a20"]});self.assertEqual(_params(["functions=401000"]),{"functions":["401000"]});self.assertEqual(_params(["max_functions=1500","deepen=auto"]),{"max_functions":1500,"deepen":"auto"})

if __name__=="__main__":unittest.main()
