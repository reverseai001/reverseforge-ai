import json
import tempfile
import unittest
from pathlib import Path
from reverseforge.evidence import digest_bytes
from reverseforge.mod_stack import plan,rehearse,release_files

def file(path="Data/config.ini",raw=b"original mod fixture"):
    return {"path":path,"size":len(raw),"sha256":digest_bytes(raw)}

def row(mid,version="1.0",files=None,requires=None,conflicts=None,loaders=None,game_versions=None):
    return {"id":mid,"version":version,"game":"Original fixture","edition":"PC","game_versions":game_versions or ["1.0"],"loaders":loaders or {"demo-loader":["1.0"]},
            "requires":requires or [],"conflicts":conflicts or [],"files":files or [file("Data/"+mid+".ini")]}

def req(mid,*versions):return {"id":mid,"versions":list(versions or ("1.0",))}

def spec(rows,requested,overrides=None):
    return {"schema_version":1,"target":{"game":"Original fixture","edition":"PC","version":"1.0","loaders":{"demo-loader":"1.0"}},"catalog":rows,"requested":requested,"overrides":overrides or {}}

class StackTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name);self.p=self.root/"spec.json"
    def go(self,s):
        self.p.write_text(json.dumps(s));return plan(self.p,authorized=True)
    def test_dependency_order(self):
        r=self.go(spec([row("addon",requires=[req("core")]),row("core")],[req("addon")]))
        self.assertEqual(r["status"],"plan_ready");self.assertEqual(r["install_order"],["core","addon"]);self.assertEqual(r["uninstall_order"],["addon","core"])
    def test_backtracking(self):
        r=self.go(spec([row("a","2.0",requires=[req("core","2.0")]),row("a"),row("core")],[req("a","2.0","1.0"),req("core")]))
        self.assertEqual(r["status"],"plan_ready");self.assertEqual({m["id"]:m["version"] for m in r["selected"]}["a"],"1.0")
    def test_missing_loader(self):
        r=self.go(spec([row("a",loaders={"demo-loader":["2.0"]})],[req("a")]))
        self.assertEqual(r["status"],"blocked");self.assertIn("loader_mismatch:demo-loader",r["rejected_candidates"][0]["reasons"])
    def test_game_mismatch(self):
        self.assertEqual(self.go(spec([row("a",game_versions=["2.0"])],[req("a")]))["status"],"blocked")
    def test_declared_conflict(self):
        r=self.go(spec([row("a",conflicts=[req("b")]),row("b")],[req("a"),req("b")]))
        self.assertIn("declared_conflict",[x["kind"] for x in r["attempt_diagnostics"]]);self.assertEqual(r["status"],"blocked")
    def test_cycle(self):
        r=self.go(spec([row("a",requires=[req("b")]),row("b",requires=[req("a")])],[req("a")]))
        self.assertEqual(r["status"],"blocked");self.assertIn("dependency_or_override_cycle",[x["kind"] for x in r["attempt_diagnostics"]])
    def test_identical(self):
        r=self.go(spec([row("a",files=[file()]),row("b",files=[file()])],[req("a"),req("b")]))
        self.assertEqual(r["status"],"plan_ready");self.assertEqual(r["collisions"][0]["kind"],"identical_shared_file")
    def test_different_file_needs_override(self):
        s=spec([row("a",files=[file()]),row("b",files=[file(raw=b"new")])],[req("a"),req("b")])
        self.assertEqual(self.go(s)["status"],"blocked")
        s["overrides"]={"Data/config.ini":"a"}
        r=self.go(s);self.assertEqual(r["install_order"],["b","a"]);self.assertEqual(r["collisions"][0]["winner"],"a")
    def test_override_cycle(self):
        s=spec([row("a",files=[file()]),row("b",files=[file(raw=b"x")],requires=[req("a")])],[req("b")],{"Data/config.ini":"a"})
        self.assertEqual(self.go(s)["status"],"blocked")
    def test_file_directory_case(self):
        for path in ("data/config.ini","Data/config.ini/inside","data/other.ini"):
            r=self.go(spec([row("a",files=[file()]),row("b",files=[file(path)])],[req("a"),req("b")]))
            self.assertEqual(r["status"],"blocked",r)
    def test_invalid_path_gate(self):
        with self.assertRaises(ValueError):self.go(spec([row("a",files=[file("../unsafe")])],[req("a")]))
        with self.assertRaises(ValueError):plan(self.p,authorized=False)
    def _fixture(self):
        s=spec([row("a",files=[file(raw=b"core")]),row("b",files=[file(raw=b"addon")],requires=[req("a")])],[req("b")],{"Data/config.ini":"b"})
        self.go(s);fixture=self.root/"fixture"
        for rel,raw in (("base/Data/config.ini",b"base"),("base/other.txt",b"untouched"),("payloads/a/1.0/Data/config.ini",b"core"),("payloads/b/1.0/Data/config.ini",b"addon")):
            dst=fixture/rel;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(raw)
        return fixture
    def test_install_restore(self):
        f=self._fixture();r=rehearse(self.p,f,authorized=True)
        self.assertEqual(r["status"],"rehearsal_passed");self.assertEqual(r["initial_tree_id"],r["restored_tree_id"])
        self.assertNotEqual(r["installed_tree_id"],r["initial_tree_id"]);self.assertEqual([s["mod"] for s in r["steps"]],["a","b","b","a"])
        self.assertEqual((f/"base/Data/config.ini").read_bytes(),b"base")
    def test_payload_tamper(self):
        f=self._fixture();(f/"payloads/b/1.0/Data/config.ini").write_bytes(b"tamper")
        with self.assertRaisesRegex(ValueError,"hash"):rehearse(self.p,f,authorized=True)
    def test_baseline_symlink(self):
        f=self._fixture();(f/"base/link").symlink_to(f/"base/other.txt")
        with self.assertRaises(ValueError):rehearse(self.p,f,authorized=True)
    def test_release_inventory(self):
        from reverseforge.releases import package
        payload=self.root/"payload";payload.mkdir();(payload/"rules.json").write_text("{}")
        m=json.loads(Path("examples/releases/score-nexus.json").read_text())
        m["files"]=[{"source":"rules.json","destination":"rules.json","rights":"original","provenance":"original test fixture"}]
        manifest=self.root/"release.json";manifest.write_text(json.dumps(m))
        dest=self.root/"release";package(manifest,payload,dest,authorized=True)
        r=release_files(dest,authorized=True)
        self.assertEqual(r["files"],[file("rules.json",b"{}")])

class NexusAvailabilityTest(unittest.TestCase):
    def test_skips_unpublished_without_detail_query(self):
        from unittest.mock import patch
        from reverseforge.mod_scout import discover
        rows=[{"mod_id":10,"available":False,"status":"not_published"},{"mod_id":11,"name":"HUD public","available":True,"status":"published"}]
        with patch.dict("os.environ",{"NEXUS_API_KEY":"fake"}),patch("reverseforge.mod_scout._get",return_value=rows) as get:
            r=discover("Original","hud",providers=["nexus"],nexus_domain="original",allow_network=True)
            self.assertEqual(get.call_count,1)
            self.assertEqual(r["provider_status"][0]["skipped_unavailable"],1)
            self.assertEqual(r["results"][0]["title"],"HUD public")
    def test_detail_unpublished_keeps_scanning(self):
        from unittest.mock import patch
        from reverseforge.mod_scout import discover
        recent=[{"mod_id":10},{"mod_id":11,"name":"HUD public","available":True,"status":"published"}]
        detail={"mod_id":10,"domain_name":"original","available":False,"status":"not_published"}
        with patch.dict("os.environ",{"NEXUS_API_KEY":"fake"}),patch("reverseforge.mod_scout._get",side_effect=[recent,detail]):
            r=discover("Original","hud",providers=["nexus"],nexus_domain="original",allow_network=True)
            self.assertEqual(r["provider_status"][0]["status"],"ok")
            self.assertEqual(r["provider_status"][0]["skipped_unavailable"],1)
            self.assertEqual(r["results"][0]["id"],"11")
