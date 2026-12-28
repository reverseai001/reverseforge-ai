import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from reverseforge.toolkit import plan, inspect
from reverseforge.modding import godot_scaffold,rules_scaffold,score_demo
from reverseforge.projects import init,change,status,verify_artifacts
from reverseforge.evidence import digest_bytes

class ToolkitTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.jar=self.root/"fixture.jar"
        with zipfile.ZipFile(self.jar,"w") as z:z.writestr("demo/Fixture.class",b"original mock class")
        self.wasm=self.root/"fixture.wasm"
        self.wasm.write_bytes(b"\0asm\1\0\0\0")
    def test_routes_distinguish_support(self):
        p=plan(self.jar,engine="fabric",authorized=True)
        self.assertEqual([(t["id"],t["support"]) for t in p["tools"]],[("fabric","recommended"),("javap","adapter"),("jadx","adapter")])
        self.assertFalse(p["engine_confirmed"])
    def test_auth_and_bad_engine(self):
        with self.assertRaises(ValueError):plan(self.jar)
        with self.assertRaises(ValueError):plan(engine="invented",authorized=True)
        with self.assertRaises(ValueError):inspect(self.jar,self.root/"out","javap",authorized=False)
    @patch("reverseforge.toolkit.run_tool",return_value={"status":"ok","stdout":"mock bytecode"})
    def test_java_adapter(self,run):
        r=inspect(self.jar,self.root/"out","javap",authorized=True,class_name="demo.Fixture")
        self.assertEqual(run.call_args.args[0],["javap","-c","-p","-classpath",str(self.jar),"demo.Fixture"])
        self.assertEqual(r["result"]["status"],"ok")
        self.assertEqual(json.loads((self.root/"out/tool-report.json").read_text())["input"]["sha256"],digest_bytes(self.jar.read_bytes()))
    @patch("reverseforge.toolkit.run_tool",return_value={"status":"unavailable"})
    def test_wasm_missing_tool(self,run):
        r=inspect(self.wasm,self.root/"out","wasm-objdump",authorized=True)
        self.assertEqual(r["result"]["status"],"unavailable")
        self.assertEqual(run.call_args.args[0],["wasm-objdump","-x","-d",str(self.wasm)])
    def test_class_and_format_validation(self):
        for class_name in ("-bad","demo.Missing","https://example.test"):
            with self.assertRaises(ValueError):inspect(self.jar,self.root/"out","javap",authorized=True,class_name=class_name)
        with self.assertRaises(ValueError):inspect(self.wasm,self.root/"out","ilspycmd",authorized=True)
    @patch("reverseforge.toolkit.run_tool")
    def test_target_change(self,run):
        def modify(*a,**kw):
            self.wasm.write_bytes(b"\0asm\1\0\0\0extra")
            return {"status":"ok"}
        run.side_effect=modify
        with self.assertRaises(ValueError):inspect(self.wasm,self.root/"out","wasm-objdump",authorized=True)
    def test_godot_original_scaffold(self):
        out=self.root/"mod"
        m=godot_scaffold(out,"fixture_tools",authorized=True)
        self.assertFalse(m["runtime_tested"])
        for f in m["files"]:
            self.assertEqual(digest_bytes((out/f["path"]).read_bytes()),f["sha256"])
        s=(out/"addons/fixture_tools/plugin.gd").read_text()
        self.assertIn("add_tool_menu_item",s)
        self.assertIn("remove_tool_menu_item",s)
        with self.assertRaises(FileExistsError):godot_scaffold(out,"fixture_tools",authorized=True)
        with self.assertRaises(ValueError):godot_scaffold(self.root/"bad","../escape",authorized=True)
    def test_artifact_project_bound(self):
        a=self.root/"a";b=self.root/"b"
        aid=init(a,"a","Original A",authorized=True)["project_id"]
        bid=init(b,"b","Original B",authorized=True)["project_id"]
        change(a,aid,0,"task","add","human","Fixture")
        change(a,aid,1,"task","claim","gpt","Claim")
        p=a/"runs/report.json";p.write_text('{"fixture":true}')
        with self.assertRaises(ValueError):change(a,bid,2,"task","attach","gpt","bad project",artifact="runs/report.json")
        with self.assertRaises(ValueError):change(a,aid,2,"task","attach","claude","not owner",artifact="runs/report.json")
        with self.assertRaises(ValueError):change(a,aid,2,"task","attach","gpt","bad path",artifact="runs/../project.json")
        change(a,aid,2,"task","attach","gpt","Report",artifact="runs/report.json")
        self.assertEqual(verify_artifacts(a)["artifacts"][0]["status"],"match")
        self.assertEqual(verify_artifacts(b)["artifacts"],[])
        p.write_text("{}")
        self.assertEqual(verify_artifacts(a)["artifacts"][0]["status"],"changed")
        p.unlink()
        self.assertEqual(verify_artifacts(a)["artifacts"][0]["status"],"missing_or_unreadable")
    def test_artifact_symlink_rejected(self):
        a=self.root/"a";aid=init(a,"a","A",authorized=True)["project_id"]
        change(a,aid,0,"task","add","human","Fixture")
        change(a,aid,1,"task","claim","gpt","Claim")
        (a/"runs/report.json").symlink_to(self.jar)
        with self.assertRaises(ValueError):change(a,aid,2,"task","attach","gpt","bad",artifact="runs/report.json")

    def test_runtime_data_mod_fixture(self):
        out=self.root/"rules"
        rules_scaffold(out,"bonus_mod",authorized=True)
        base=score_demo(coins=3,enemies=2,finished=True)
        mod=score_demo(out/"rules.json",coins=3,enemies=2,finished=True)
        self.assertEqual(base["score"],230)
        self.assertEqual(mod["score"],330)
        p=out/"rules.json";raw=json.loads(p.read_text());raw["target"]="other-game";p.write_text(json.dumps(raw))
        with self.assertRaises(ValueError):score_demo(p,coins=3,enemies=2,finished=True)
