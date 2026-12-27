import json
import shutil
import tempfile
import unittest
from pathlib import Path
from reverseforge.callgraph import graph
from reverseforge.bugforge import review,demo
from reverseforge.evidence import digest_bytes,prepare

class GraphTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.run=self.root/"run";self.run.mkdir()
        self.rows=[
            {"name":"main","address":"1000","status":"ok","pseudo_c":"int main(){return 1;}","xrefs":[
                {"kind":"call","site":"1002","target":"2000","target_name":"helper"},
                {"kind":"data","site":"1005","target":"3000","target_name":""},
                {"kind":"unresolved_call","site":"1008","target":None,"target_name":""}],"xref_partial":False},
            {"name":"helper","address":"2000","status":"ok","pseudo_c":"int helper(){return 1;}","xrefs":[],"xref_partial":False}]
        self.write()
    def write(self):
        raw="".join(json.dumps(r)+"\n" for r in self.rows).encode()
        (self.run/"functions.jsonl").write_bytes(raw)
        (self.run/"ghidra-run.json").write_text(json.dumps({"schema_version":1,"functions_sha256":digest_bytes(raw),
            "input":{"sha256":"0"*64,"format":"ELF","architecture":"x86_64"},"status":"ok","limit_reached":False}))
    def test_graph(self):
        r=graph(self.run,self.root/"graph",authorized=True)
        self.assertEqual(r["counts"],{"call":1,"data":1,"unresolved_call":1})
        self.assertEqual(r["nodes"][1]["incoming_calls"],1)
        self.assertEqual(r["edges"][0]["target_status"],"exported_function")
        self.assertIn("n0 -> n1",(self.root/"graph/calls.dot").read_text())
    def test_hash_mismatch(self):
        with (self.run/"functions.jsonl").open("ab") as f:f.write(b" ")
        with self.assertRaises(ValueError):graph(self.run,self.root/"graph",authorized=True)
    def test_legacy(self):
        self.rows[0].pop("xrefs");self.rows[0].pop("xref_partial");self.write()
        r=graph(self.run,self.root/"graph",authorized=True)
        self.assertTrue(r["partial"])
        self.assertEqual(r["missing_xref_functions"],1)
    def test_bad_reference(self):
        self.rows[0]["xrefs"][0]["kind"]="invented";self.write()
        with self.assertRaises(ValueError):graph(self.run,self.root/"graph",authorized=True)
    def test_packet_xrefs(self):
        p=prepare(self.run,self.root/"packet",authorized=True)
        self.assertEqual(p["selected_functions"][0]["xrefs"][0]["target"],"2000")
        self.assertFalse(p["selected_functions"][0]["xref_partial"])
    def test_cap_and_outside_export(self):
        self.rows[0]["xrefs"][0]["target"]="9999";self.rows[0]["xref_partial"]=True;self.write()
        r=graph(self.run,self.root/"graph",authorized=True)
        self.assertTrue(r["partial"])
        self.assertEqual(r["edges"][0]["target_status"],"outside_export")

class BugTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
    def make(self,label,expect,observe):
        d={"schema_version":1,"source_sha256":("0" if label=="before" else "1")*64,"cases":[]}
        for i,(e,o) in enumerate(zip(expect,observe)):
            d["cases"].append({"id":str(i),"args":[str(i)],"expected":{"exit":0,"stdout":e,"stderr":""},"observed":{"exit":0,"stdout":o,"stderr":""}})
        p=self.root/(label+".json");p.write_text(json.dumps(d));return p
    def test_fixed(self):
        a=self.make("before",["1","2"],["0","2"]);b=self.make("after",["1","2"],["1","2"])
        r=review(a,b,self.root/"review",authorized=True)
        self.assertEqual(r["status"],"candidate_fix")
        self.assertEqual(r["fixed"],1)
    def test_regression(self):
        a=self.make("before",["1","2"],["0","2"]);b=self.make("after",["1","2"],["1","0"])
        r=review(a,b,self.root/"review",authorized=True)
        self.assertEqual(r["status"],"needs_revision")
        self.assertEqual(r["regressions"],1)
        self.assertEqual(len(json.loads((self.root/"review/feedback.json").read_text())["issues"]),1)
    def test_changed_expectation_rejected(self):
        a=self.make("before",["1"],["0"]);b=self.make("after",["0"],["0"])
        with self.assertRaises(ValueError):review(a,b,self.root/"review",authorized=True)
    @unittest.skipUnless(shutil.which("gcc"),"GCC not available")
    def test_original_bug_demo(self):
        r=demo(self.root/"demo")
        self.assertEqual(r["fixed"],1)
        self.assertEqual(r["passed_after"],5)
        self.assertEqual(r["regressions"],0)
