import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from reverseforge.releases import template,package,verify
from reverseforge.toolkit import inspect
from reverseforge.modding import rules_scaffold,score_demo

class V08Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.payload=self.root/"payload"
        rules_scaffold(self.payload,"example_mod",authorized=True)
        self.manifest=self.root/"release.json"
        self.data=template(self.manifest,"example-mod","nexus")
        self.data.update(title="Original score mod",game="ReverseForge original score demo",
                         game_versions=["0.8.0"],platforms=["Python"],summary="Original data-only score rules.",
                         distribution_rights="Original fixture for authorized demonstration",changelog=["Initial demo"])
        self.data["installation"].update(steps=["Select rules.json with mod-demo --rules"],uninstall=["Omit --rules"],load_order="Single mod",conflicts="Other rules not loaded")
        self.data["ai"].update(tools=["ChatGPT"],outputs=["Original rules JSON and draft release notes"],history="Original example repository")
        self.data["dependencies"]=[{"name":"ReverseForge","version":"0.8.0","url":"https://github.com/reverseai001/reverseforge-ai","notes":"Original demo CLI","required":True}]
        self.data["files"]=[{"source":"rules.json","destination":"rules.json","rights":"original","provenance":"Original fixture generated in this project"}]
        self.write()
    def write(self):self.manifest.write_text(json.dumps(self.data))
    def pack(self,name="out"):return package(self.manifest,self.payload,self.root/name,authorized=True)
    def test_nexus_draft(self):
        r=self.pack()
        self.assertEqual(r["status"],"draft")
        out=self.root/"out"
        self.assertEqual(verify(out)["status"],"integrity_passed")
        self.assertIn("AI-Generated Content",(out/"NEXUS_DRAFT.md").read_text())
        self.assertIn("required",(out/"NEXUS_DRAFT.md").read_text())
        with zipfile.ZipFile(out/r["archive"]) as z:self.assertEqual(z.namelist(),["rules.json"])
    def test_common_and_reproducible(self):
        self.data["channel"]="common";self.write()
        a=self.pack("one");b=self.pack("two")
        self.assertEqual(a["archive_sha256"],b["archive_sha256"])
        self.assertFalse((self.root/"one/NEXUS_DRAFT.md").exists())
    def test_candidate_and_end_to_end(self):
        actual=score_demo(self.payload/"rules.json",coins=3,enemies=2,finished=True)
        self.assertEqual(actual["score"],330)
        self.data["tests"]=[{"name":"Original score test","status":"passed","evidence":"330 observed"}];self.data["human_review"]=True;self.write()
        self.assertEqual(self.pack()["status"],"candidate_for_review")
    def test_explicit_permissions(self):
        with self.assertRaises(ValueError):package(self.manifest,self.payload,self.root/"out",authorized=False)
        self.data["files"][0]["rights"]="unknown";self.write()
        with self.assertRaises(ValueError):self.pack()
    def test_path_traversal(self):
        for path in ("../escape","/absolute","C:/bad","Data/../file","Data/CON.txt","Data/file."):
            self.data["files"][0]["destination"]=path;self.write()
            with self.assertRaises(ValueError):self.pack()
    def test_collision_and_secret(self):
        self.data["files"].append(dict(self.data["files"][0],destination="RULES.JSON"));self.write()
        with self.assertRaises(ValueError):self.pack()
        self.data["files"].pop();self.data["files"][0]["source"]=".env";self.write()
        with self.assertRaises(ValueError):self.pack()
    def test_symlink(self):
        (self.payload/"link.json").symlink_to(self.manifest)
        self.data["files"][0]["source"]="link.json";self.write()
        with self.assertRaises(ValueError):self.pack()
    def test_bad_dependency_and_ai(self):
        self.data["dependencies"][0]["url"]="file:///bad";self.write()
        with self.assertRaises(ValueError):self.pack()
        self.data["dependencies"]=[];self.data["ai"]["outputs"]=[];self.write()
        with self.assertRaises(ValueError):self.pack()
    def test_modified_zip(self):
        r=self.pack();p=self.root/"out"/r["archive"]
        with p.open("ab") as f:f.write(b"changed")
        with self.assertRaises(ValueError):verify(self.root/"out")
    def test_cannot_overwrite(self):
        self.pack()
        with self.assertRaises(ValueError):self.pack()
    @patch("reverseforge.toolkit.run_tool",return_value={"status":"ok","stdout":"{}"})
    def test_rabin2_adapter(self,run):
        p=self.root/"elf";p.write_bytes(b"\x7fELF\x02\x01"+b"\x00"*12+b"\x3e\x00")
        self.assertEqual(inspect(p,self.root/"analysis","rabin2",authorized=True)["result"]["status"],"ok")
        self.assertEqual(run.call_args.args[0],["rabin2","-ISisj",str(p.resolve())])

    def test_nexus_credits_required(self):
        self.data["files"][0]["rights"]="permission";self.write()
        with self.assertRaises(ValueError):self.pack()
        self.data["nexus"]["credits"]=[{"name":"Original author","url":"https://example.com/mod","permission_ref":"Written permission reference"}];self.write()
        self.assertEqual(self.pack()["status"],"draft")
