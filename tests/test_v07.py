import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from reverseforge.engine_profile import profile
from reverseforge.dependencies import dependencies
from reverseforge.toolkit import inspect,plan
from reverseforge.identify import identify

class V07Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
    def touch(self,rel):
        p=self.root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b"original dummy marker");return p
    def test_mono_markers(self):
        for p in ("UnityPlayer.dll","Game_Data/Managed/Assembly-CSharp.dll","MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll"):self.touch(p)
        c=profile(self.root,authorized=True)["candidates"]
        self.assertEqual(c[0]["variant"],"mono-candidate")
        self.assertFalse(c[0]["confirmed"])
    def test_il2cpp_markers(self):
        for p in ("UnityPlayer.dll","GameAssembly.dll","Game_Data/il2cpp_data/Metadata/global-metadata.dat"):self.touch(p)
        self.assertEqual(profile(self.root,authorized=True)["candidates"][0]["variant"],"il2cpp-candidate")
    def test_source_markers(self):
        for p in ("project.godot","Sample.uproject","ProjectSettings/ProjectVersion.txt","src/main/resources/fabric.mod.json"):self.touch(p)
        self.assertEqual({c["engine"] for c in profile(self.root,authorized=True)["candidates"]},{"godot","unreal","unity","fabric"})
    def test_profile_bound_and_symlink(self):
        self.touch("a");self.touch("b")
        self.assertTrue(profile(self.root,authorized=True,max_entries=1)["partial"])
        (self.root/"project.godot").symlink_to(self.root/"a")
        self.assertEqual(profile(self.root,authorized=True)["candidates"],[])
        with self.assertRaises(ValueError):profile(self.root,authorized=False)
    def test_dex_header_route(self):
        p=self.root/"fixture.dex";p.write_bytes(b"dex\n035\0")
        self.assertEqual(identify(p)["format"],"DEX")
        self.assertEqual(plan(p,authorized=True)["tools"][0]["id"],"jadx")
    @patch("reverseforge.toolkit.run_tool")
    def test_jadx_source(self,run):
        p=self.root/"fixture.jar"
        with zipfile.ZipFile(p,"w") as z:z.writestr("Fixture.class",b"mock")
        def fake(args,timeout):
            Path(args[args.index("--single-class-output")+1]).write_text("class Fixture {}")
            return {"status":"ok"}
        run.side_effect=fake
        r=inspect(p,self.root/"out","jadx",authorized=True,class_name="Fixture")
        self.assertEqual(r["result"]["source"],"class Fixture {}")
        self.assertTrue(r["result"]["source_sha256"])
    @patch("reverseforge.toolkit.run_tool",return_value={"status":"ok"})
    def test_jadx_empty(self,run):
        p=self.root/"fixture.dex";p.write_bytes(b"dex\n035\0")
        self.assertEqual(inspect(p,self.root/"out","jadx",authorized=True,class_name="Fixture")["result"]["status"],"error")
    @patch("reverseforge.dependencies.run_tool",return_value={"status":"ok","stdout":" 0x1 (NEEDED) Shared library: [libsample.so]\n 0x1 (NEEDED) Shared library: [libsample.so]\n"})
    def test_elf_deps(self,run):
        p=self.root/"elf";p.write_bytes(b"\x7fELF\x02\x01"+b"\x00"*12+b"\x3e\x00")
        r=dependencies(p,self.root/"out",authorized=True)
        self.assertEqual(r["dependencies"],["libsample.so"])
        self.assertFalse(r["partial"])
    @patch("reverseforge.dependencies.run_tool",return_value={"status":"unavailable"})
    def test_missing_deps_tool(self,run):
        p=self.root/"elf";p.write_bytes(b"\x7fELF\x02\x01"+b"\x00"*12+b"\x3e\x00")
        self.assertTrue(dependencies(p,self.root/"out",authorized=True)["partial"])
    def test_real_native_dependencies_if_available(self):
        import shutil,subprocess
        if not shutil.which("gcc") or not shutil.which("readelf"):self.skipTest("local compiler or readelf absent")
        p=self.root/"demo.exe"  # gcc adds this ending on Windows
        subprocess.run(["gcc","examples/demo.c","-o",str(p)],check=True,capture_output=True)
        r=dependencies(p,self.root/"out",authorized=True)
        self.assertEqual(r["tool"]["status"],"ok")
        self.assertTrue(r["dependencies"])

    def test_unity_package(self):
        from reverseforge.modding import unity_scaffold
        from reverseforge.evidence import digest_bytes
        import json
        out=self.root/"unity"
        m=unity_scaffold(out,"score_rules",authorized=True)
        self.assertFalse(m["runtime_tested"])
        self.assertEqual(json.loads((out/"package.json").read_text())["name"],"com.reverseforge.score-rules")
        for f in m["files"]:self.assertEqual(digest_bytes((out/f["path"]).read_bytes()),f["sha256"])
