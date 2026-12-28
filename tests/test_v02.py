import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import shutil
from reverseforge.ghidra import decompile
from reverseforge.verify import compare_demo

class V02Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.target=self.root/"target"
        self.target.write_bytes(b"original fixture")
        self.home=self.root/"ghidra"
        (self.home/"support").mkdir(parents=True)
        (self.home/"support/analyzeHeadless").touch();(self.home/"support/analyzeHeadless.bat").touch()
    def tearDown(self):
        self.tmp.cleanup()
    def fake(self, rows):
        def run(args,timeout):
            at=args.index("-postScript")+2
            Path(args[at]).write_text("".join(json.dumps(x)+"\n" for x in rows))
            return {"status":"ok","returncode":0}
        return run
    def test_mock_export(self):
        rows=[{"name":"main","status":"ok","pseudo_c":"int main(){return 0;}","address":"001000"}]
        with patch("reverseforge.ghidra.run_tool",side_effect=self.fake(rows)):
            r=decompile(self.target,self.root/"out",self.home,authorized=True,max_functions=1)
        self.assertEqual(r["functions_ok"],1)
        self.assertTrue(r["limit_reached"])
        self.assertEqual(r["status"],"ok")
    def test_empty_export_not_success(self):
        with patch("reverseforge.ghidra.run_tool",side_effect=self.fake([])):
            r=decompile(self.target,self.root/"out",self.home,authorized=True)
        self.assertEqual(r["status"],"incomplete")
    def test_failed_export_not_success(self):
        with patch("reverseforge.ghidra.run_tool",side_effect=self.fake([{"name":"f","status":"error","pseudo_c":""}])):
            r=decompile(self.target,self.root/"out",self.home,authorized=True)
        self.assertEqual(r["status"],"incomplete")
    def test_seed_bounds(self):
        with self.assertRaises(ValueError): compare_demo(self.root/"reports",random_cases=1001)
    @unittest.skipUnless(shutil.which("gcc"),"gcc not installed")
    def test_demo_comparison(self):
        r=compare_demo(self.root/"reports",seed=123,random_cases=20)
        self.assertEqual(r["status"],"passed",r["builds"])
        self.assertEqual(r["passed"],28)
        self.assertEqual(r["failed"],0)
        with self.assertRaises(ValueError): compare_demo(self.root/"reports")
