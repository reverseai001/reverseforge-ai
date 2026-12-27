import tempfile
import unittest
import json
from pathlib import Path
from reverseforge.layout_review import compare_reports
from reverseforge.modding import godot_scaffold,unity_scaffold,unreal_scaffold
from reverseforge.sdk_review import review

def report(offset=4,field="score",size=8,abi=None):
    return {"status":"found","abi":abi or {"machine":"EM_X86_64","class":64,"little_endian":True},"matches":[{"size_bytes":size,"fields":[{"name":field,"offset_bytes":offset,"size_bytes":4}]}]}

class LayoutTests(unittest.TestCase):
    def test_equal(self):
        self.assertEqual(compare_reports(report(),report())["status"],"observed_layout_match")
    def test_different(self):
        r=compare_reports(report(),report(offset=0))
        self.assertEqual(r["status"],"layout_mismatch")
        self.assertEqual(r["differences"][0]["item"],"score.offset_bytes")
    def test_rename_map(self):
        self.assertEqual(compare_reports(report(),report(field="value"),{"score":"value"})["status"],"observed_layout_match")
        self.assertEqual(compare_reports(report(),report(field="value"))["status"],"layout_mismatch")
        with self.assertRaises(ValueError):compare_reports(report(),report(),{})
    def test_unknown(self):
        self.assertEqual(compare_reports(report(),report(offset=None))["status"],"inconclusive")
        self.assertEqual(compare_reports(report(),{"status":"no_debug_info"})["status"],"inconclusive")
        self.assertEqual(compare_reports(report(),report(abi={"machine":"EM_ARM"}))["status"],"inconclusive")
    def test_duplicate(self):
        a=report();a["matches"][0]["fields"]*=2
        self.assertEqual(compare_reports(a,report())["status"],"inconclusive")

class SDKTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name)
    def test_all_engines(self):
        for f in (godot_scaffold,unity_scaffold,unreal_scaffold):
            p=self.root/f.__name__;f(p,"score_rules",authorized=True)
            r=review(p,authorized=True,rehearse=True)
            self.assertEqual(r["status"],"rehearsal_passed",r)
            self.assertTrue(r["rehearsal"]["uninstall_restored_initial_tree"])
    def test_hash_tamper(self):
        p=self.root/"godot";godot_scaffold(p,"test",authorized=True)
        (p/"addons/test/plugin.gd").write_text("altered")
        with self.assertRaisesRegex(ValueError,"hash"):review(p,authorized=True)
    def test_extra(self):
        p=self.root/"unity";unity_scaffold(p,"test",authorized=True)
        (p/"extra.cs").write_text("// unlisted")
        with self.assertRaisesRegex(ValueError,"Unlisted"):review(p,authorized=True)
    def test_symlink(self):
        p=self.root/"unity";unity_scaffold(p,"test",authorized=True)
        (p/"other").symlink_to(p/"Runtime",target_is_directory=True)
        with self.assertRaises(ValueError):review(p,authorized=True)
    def test_descriptor_missing_with_valid_hash(self):
        from reverseforge.evidence import digest_bytes
        p=self.root/"unreal";unreal_scaffold(p,"test",authorized=True)
        m=json.loads((p/"mod-manifest.json").read_text())
        file=p/"test.uplugin";raw=b'{"FileVersion":3,"Modules":[]}';file.write_bytes(raw)
        for row in m["files"]:
            if row["path"]=="test.uplugin":row["sha256"]=digest_bytes(raw)
        (p/"mod-manifest.json").write_text(json.dumps(m))
        self.assertEqual(review(p,authorized=True)["status"],"invalid")
    def test_auth(self):
        with self.assertRaises(ValueError):review(self.root,authorized=False)
