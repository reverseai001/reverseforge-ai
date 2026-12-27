import contextlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from reverseforge.cli import main
from reverseforge.fabric_metadata import Version,catalog,compare,matches,parse_range
from reverseforge.mod_stack import plan,rehearse

def jar(path,mid,version,**extra):
    doc={"schemaVersion":1,"id":mid,"version":version,**extra}
    with zipfile.ZipFile(path,"w") as z:z.writestr("fabric.mod.json",json.dumps(doc));z.writestr("original.txt",mid+version)

class RangeTests(unittest.TestCase):
    def test_ranges(self):
        # Expected values derived by reading fabric-loader's public parser and operators.
        yes=[("1.2.3","*"),("1.2.3",""),("1.2.3","1.2.3"),("1.2.3+mc1.20","=1.2.3"),("1.2","1.2.0"),("1.20.1",">=1.20 <1.21"),
             ("1.2.9","~1.2.3"),("1.9.0","^1.2.3"),("1.2.9","1.2.x"),("1.2.3.7","1.2.3.x"),("1.21-rc.1","<1.21"),
             ("1.21-rc.1",">=1.21-"),("1.0-beta.10",">1.0-beta.2"),("1.0-beta",">1.0-9"),("release-a","release-a"),("release-a",">=release-a"),("1.3-alpha","1.x")]
        no=[("1.2.4","1.2.3"),("1.21",">=1.20 <1.21"),("1.3.0","~1.2.3"),("2.0.0","^1.2.3"),("1.3.0","1.2.x"),("1.2.4.0","1.2.3.x"),
            ("1.21-rc.1","<1.21-"),("1.21-rc.1",">=1.21"),("1.2.2","~1.2.3"),("release-b",">=release-a"),("release-a",">=1.0"),("2.0-alpha","1.x")]
        for v,r in yes:self.assertTrue(matches(v,[parse_range(r)]),(v,r))
        for v,r in no:self.assertFalse(matches(v,[parse_range(r)]),(v,r))
    def test_alternatives(self):
        self.assertTrue(matches("2.1",[parse_range("1.x"),parse_range("2.x")]))
    def test_order_is_consistent(self):
        ordered=["1.0-","1.0-1","1.0-2","1.0-10","1.0-alpha","1.0-alpha.1","1.0-beta","1.0","1.0.1","1.10"]
        for i,a in enumerate(ordered):
            for j,b in enumerate(ordered):self.assertEqual(compare(Version(a),Version(b)),(i>j)-(i<j),(a,b))
    def test_invalid_ranges(self):
        for r in (">=1.x",">release-a",">=","x"*600,7):
            with self.assertRaises(ValueError):parse_range(r)

class CatalogTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.jars=self.root/"jars";self.jars.mkdir();self.p=self.root/"intake.json"
    def intake(self,names,requested,**target):
        s={"schema_version":1,"target":{"game":"Original fixture","edition":"Java","version":"1.20.1","side":"client","loaders":{"fabricloader":"0.15.11","java":"17"},**target},"jars":names,"requested":requested}
        self.p.write_text(json.dumps(s));return s
    def go(self,names,requested,**target):
        self.intake(names,requested,**target);return catalog(self.p,self.jars,authorized=True)
    def reasons(self,r):return [x for e in r["excluded"] for x in e["reasons"]]
    def test_end_to_end_with_existing_planner(self):
        jar(self.jars/"core-1.jar","core","1.0.0")
        jar(self.jars/"core-2.jar","core","2.0.0")
        jar(self.jars/"addon.jar","addon","3.1.0+1.20.1",depends={"core":"^1.0.0","minecraft":"~1.20","fabricloader":">=0.15","java":">=17"})
        self.intake(["core-2.jar","core-1.jar","addon.jar"],[{"id":"addon"}]);out=self.root/"stack.json"
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(main(["mod-fabric-catalog",str(self.p),str(self.jars),"--authorized","--out",str(out)]),0)
        r=plan(out,authorized=True);self.assertEqual(r["status"],"plan_ready");self.assertEqual(r["install_order"],["core","addon"]);self.assertEqual(r["selected"][0]["version"],"1.0.0")
        fixture=self.root/"fixture";(fixture/"base").mkdir(parents=True);(fixture/"base/keep.txt").write_bytes(b"keep")
        for name,mid,v in (("core-1.jar","core","1.0.0"),("addon.jar","addon","3.1.0+1.20.1")):
            d=fixture/"payloads"/mid/v/"mods";d.mkdir(parents=True);(d/name).write_bytes((self.jars/name).read_bytes())
        self.assertEqual(rehearse(out,fixture,authorized=True)["status"],"rehearsal_passed")
    def test_breaks_becomes_conflict(self):
        jar(self.jars/"a.jar","aa","1.0",breaks={"bb":"<2"});jar(self.jars/"b.jar","bb","1.5")
        r=self.go(["a.jar","b.jar"],[{"id":"aa"},{"id":"bb"}]);self.assertEqual(r["status"],"catalog_ready")
        out=self.root/"s.json";out.write_text(json.dumps(r["stack_spec"]));self.assertEqual(plan(out,authorized=True)["status"],"blocked")
    def test_environment_exclusions(self):
        cases=[({"depends":{"minecraft":">=1.21"}},"environment_mismatch:minecraft"),({"depends":{"fabricloader":">=0.16"}},"environment_mismatch:fabricloader"),
               ({"breaks":{"minecraft":"1.20.x"}},"breaks_environment:minecraft"),({"environment":"server"},"wrong_side:server"),({"depends":{"absent":"*"}},"missing_dependency:absent")]
        for i,(extra,reason) in enumerate(cases):
            name=f"m{i}.jar";jar(self.jars/name,"mod","1.0",**extra);r=self.go([name],[{"id":"mod"}])
            self.assertEqual((r["status"],r["stack_spec"]),("blocked",None));self.assertIn(reason,self.reasons(r))
    def test_undeclared_java_is_not_assumed(self):
        jar(self.jars/"m.jar","mm","1.0",depends={"java":">=17"})
        self.assertIn("undeclared_environment:java",self.reasons(self.go(["m.jar"],[{"id":"mm"}],loaders={"fabricloader":"0.15.11"})))
    def test_alias_and_bundled_are_reported(self):
        jar(self.jars/"api.jar","api","1.0",provides=["old-api"],jars=[{"file":"META-INF/jars/x.jar"}]);jar(self.jars/"m.jar","mm","1.0",depends={"old-api":"*"})
        r=self.go(["api.jar","m.jar"],[{"id":"mm"}]);self.assertEqual(r["status"],"catalog_partial")
        # Since v1.9 the alias resolves to its provider; the declared bundle is absent here, so it stays reported.
        self.assertEqual(r["excluded"],[]);self.assertEqual(r["stack_spec"]["catalog"][1]["requires"],[{"id":"api","versions":["1.0"]}]);self.assertEqual(r["evidence"][0]["bundled_jars_not_inspected"],1)
    def test_bad_metadata_does_not_hide(self):
        jar(self.jars/"ok.jar","ok","1.0");(self.jars/"bad.jar").write_bytes(b"not a zip");jar(self.jars/"tpl.jar","tpl","${version}")
        with zipfile.ZipFile(self.jars/"dup.jar","w") as z:z.writestr("fabric.mod.json",'{"schemaVersion":1,"id":"aa","id":"bb","version":"1"}')
        r=self.go(["ok.jar","bad.jar","tpl.jar","dup.jar"],[{"id":"ok"}]);self.assertEqual(r["status"],"catalog_partial");self.assertEqual(len(r["excluded"]),3)
    def test_gates(self):
        jar(self.jars/"a.jar","aa","1.0");self.intake(["a.jar"],[{"id":"aa"}])
        with self.assertRaises(ValueError):catalog(self.p,self.jars,authorized=False)
        with self.assertRaises(ValueError):self.go(["../a.jar"],[{"id":"aa"}])
        with self.assertRaises(ValueError):self.go(["a.jar"],[{"id":"aa"}],side="both")
        jar(self.jars/"b.jar","aa","1.0")
        with self.assertRaises(ValueError):self.go(["a.jar","b.jar"],[{"id":"aa"}])
    def test_invalid_id_and_self_conflict(self):
        jar(self.jars/"bad.jar","X","1.0")
        jar(self.jars/"self.jar","selfmod","1.0",breaks={"selfmod":"*"})
        r=self.go(["bad.jar","self.jar"],[{"id":"selfmod"}])
        self.assertEqual(r["status"],"blocked")
        self.assertTrue(any("Invalid Fabric mod identifier" in x for x in self.reasons(r)))
        self.assertIn("breaks_self",self.reasons(r))
    def test_zip_directory_cap_before_parse(self):
        import struct
        from unittest.mock import patch
        from reverseforge.fabric_metadata import read_jar
        p=self.jars/"bad.jar";p.write_bytes(struct.pack("<4s4H2LH",b"PK\x05\x06",0,0,20001,20001,0,0,0))
        with patch("reverseforge.fabric_metadata.zipfile.ZipFile") as z:
            with self.assertRaisesRegex(ValueError,"central directory"):read_jar(p)
            z.assert_not_called()

    def test_deterministic_and_unmodified(self):
        jar(self.jars/"a.jar","aa","1.0");before=(self.jars/"a.jar").read_bytes()
        self.assertEqual(self.go(["a.jar"],[{"id":"aa"}]),self.go(["a.jar"],[{"id":"aa"}]));self.assertEqual(before,(self.jars/"a.jar").read_bytes())

if __name__=="__main__":unittest.main()
