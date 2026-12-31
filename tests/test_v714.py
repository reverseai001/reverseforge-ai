"""Several tools read one program: every reading stays, and what they say differently is told with its origin."""
import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import test_v713
from reverseforge import crosscheck,evidence,knowledge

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
        m=next(r["run"] for r in knowledge.overview(self.p)["runs"] if r["kind"]=="map");self.assertNotIn("other_tool",knowledge.show(self.p,"F0002",binary=self.sha,run=m))
    def test_pages(self):
        self.ghidra(row("entry","140001000",["140001040"]));a=crosscheck.listing(self.p,self.sha,0,2);b=crosscheck.listing(self.p,self.sha,a["next_offset"],2);self.assertEqual([r["address"][-4:] for r in a["rows"]+b["rows"]],["1040","1060","1080"]);self.assertNotIn("next_offset",b)
    def test_the_same_engine_twice_is_one_witness(self):
        self.assertTrue(crosscheck.independent("ghidra","map","starts"));self.assertFalse(crosscheck.independent("ghidra","map","code"));self.assertFalse(crosscheck.independent("ghidra","ghidra","code"))

if __name__=="__main__":unittest.main()
