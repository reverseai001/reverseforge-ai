"""How deep to read a program, and how far it has been read."""
import json
import tempfile
import unittest
from pathlib import Path
from reverseforge import knowledge,mcp_server,projects,projectview,readers,worker,jobs,artifacts
from reverseforge.evidence import digest_bytes
from tests import test_v713
from tests.test_v714 import row

NATIVE={"format":"PE","architecture":"x86_64"}
class Plan(unittest.TestCase):
    def test_each_depth_is_a_job_that_exists(self):
        for facts in (NATIVE,{"format":"ELF","architecture":"ARM"},{"format":"PE","architecture":"x86","managed":True},{"format":"APK"}):
            for d in readers.DEPTHS:
                kind,params,why=readers.plan(d,facts);self.assertIn(kind,worker.TYPES);self.assertTrue(why)
        kind=lambda d,f:readers.plan(d,f)[:2]
        self.assertEqual([kind(d,NATIVE) for d in readers.DEPTHS],[("map",{}),("map",{"deepen":"auto"}),("decompile",{}),("decompile",{"max_functions":20000})])
        self.assertEqual([kind(d,{"format":"ELF","architecture":"ARM"})[0] for d in readers.DEPTHS],["outline","decompile","decompile","decompile"])
        self.assertEqual([kind(d,{"format":"PE","managed":True})[0] for d in readers.DEPTHS],["outline","source","source","source"])
        for bad in (("best",NATIVE),("deep",{"format":"unknown"})):
            with self.assertRaises(ValueError):readers.plan(*bad)

class Standing(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)/"p";projects.init(self.root,"demo","Demo",authorized=True);self.raw=test_v713.windows();self.sha=digest_bytes(self.raw)
    def run_(self,name,kind,rows,**meta):
        d=self.root/"runs"/name;d.mkdir(parents=True);body="".join(json.dumps(r)+"\n" for r in rows).encode();(d/"functions.jsonl").write_bytes(body)
        (d/f"{kind}-run.json").write_text(json.dumps({"status":"ok","tool":"x","tool_version":"1","limit_reached":False,"input":{"sha256":self.sha,"format":"PE","architecture":"x86_64"},"functions_sha256":digest_bytes(body),**meta}));knowledge.add(self.root,d,authorized=True)
        return readers.standing(self.root,self.sha)
    def test_a_partial_reading_never_looks_complete(self):
        code=lambda *a:[row("FUN_"+x,x) for x in a];blank=lambda *a:[{**row("FUN_"+x,x),"status":"map","pseudo_c":""} for x in a]
        r=self.run_("m","map",blank("140001000","140001040","140001080"));self.assertEqual((r["depth"],r["functions"],r["with_code"],r["whole"]),("quick",3,0,False));self.assertIn({"what":"without_code","count":3},r["open"])
        r=self.run_("s","ghidra",code("140001000"),only=1,limit_reached=True);self.assertEqual((r["depth"],r["with_code"],r["whole"]),("targeted",1,False))
        r=self.run_("g","ghidra",code("140001000","140001040"),limit_reached=True,cut_by_time=["reading"]);self.assertEqual((r["depth"],r["with_code"],r["without_code"],r["whole"]),("deep",2,1,False));self.assertIn({"what":"limit"},r["open"])
        r=self.run_("h","ghidra",code("140001000","140001040","140001080"));self.assertEqual((r["depth"],r["whole"],r["open"]),("complete",True,[]))
        s=projectview.state(self.root)["index_of_programs"]["programs"];self.assertEqual([(x["binary"],x["depth"]) for x in s],[(self.sha[:16],"complete")])
    def test_a_stopped_analysis_is_not_complete(self):
        r=self.run_("g","ghidra",[row("FUN_140001000","140001000")],status="incomplete",limit_reached=True,cut_by_time=["export"]);self.assertEqual((r["depth"],r["whole"]),("deep",False));self.assertIn({"what":"not_finished"},r["open"])
    def test_nothing_indexed(self):
        with self.assertRaises(ValueError):readers.standing(self.root,self.sha)
    def test_an_agent_asks_for_a_depth(self):
        (self.root/"inputs/a.exe").write_bytes(self.raw);i=artifacts.add(self.root,"inputs/a.exe",authorized=True,origin="made for this test")["id"]
        r=mcp_server._submit(self.root,["map"],"targeted",[i]);self.assertEqual(jobs.Queue(self.root).show(r["job_id"])["spec"]["params"],{"deepen":"auto"})
        with self.assertRaisesRegex(ValueError,"allows here only"):mcp_server._submit(self.root,["map"],"deep",[i])
        with self.assertRaises(ValueError):mcp_server._submit(self.root,["map"],"quick",[i,i])
if __name__=="__main__":unittest.main()
