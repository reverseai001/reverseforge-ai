import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import test_v19 as v19
import test_v22 as v22
from reverseforge import bepinex
from reverseforge.semver import parse,satisfies

class SemverTests(unittest.TestCase):
    def test_order(self):
        rows=["1.0.0-alpha","1.0.0-alpha.1","1.0.0-alpha.beta","1.0.0-beta","1.0.0-beta.2","1.0.0-beta.11","1.0.0-rc.1","1.0.0","1.0.1","1.10.0"];keys=[parse(r) for r in rows];self.assertEqual(keys,sorted(keys));self.assertEqual(len(set(keys)),len(keys))
        self.assertEqual(parse("1.2"),parse("1.2.0"));self.assertEqual(parse("1.2.3.4"),parse("1.2.3"));self.assertEqual([parse(x) for x in ("1","1.2.x","1.2.3-01","-1.2.3",None)],[None]*5)
    def test_ranges(self):
        # Each answer was given by the SemanticVersioning library that BepInEx 6 ships.
        for text,yes,no in (("^1.2.3","1.3.0","2.0.0"),("^0.2.3","0.2.9","0.3.0"),("~1.2","1.2.9","1.3.0"),("1.0 - 2","2.4.0","3.0.0"),(">1.2","1.3.0","1.2.9"),("1.0.0 || 2.0.0","2.0.0","1.5.0"),(">= 1.2.3","2.0.0","1.2.2"),(">=1.2.3-beta","1.2.3-beta.2","1.2.4-alpha"),("*","1.0.0","1.0.0-rc")):
            self.assertEqual((satisfies(yes,text),satisfies(no,text)),(True,False),text)
        self.assertEqual([satisfies("1.0.0",t) for t in ("foo","~>1.2","1.2.3.4",None)],[None]*4)

class BepInEx6Tests(v19.Base):
    BASE="BepInEx.Unity.Mono.BaseUnityPlugin"
    def put(self,file,guid,version="1.0.0",*marks,base=None):
        p=self.root/"plugins"/file;p.parent.mkdir(exist_ok=True);p.write_bytes(v22.managed([("Plugin",1,base or self.BASE,[v22.attribute("BepInPlugin",guid,guid,version),*marks])],references=(("BepInEx.Core",(6,0,0,0)),)))
    def go(self):return bepinex.review(self.root/"plugins",authorized=True)
    def test_ranges_decide(self):
        need=lambda r:v22.attribute("BepInDependency","rf.lib",r);self.put("lib.dll","rf.lib","1.4.0-beta");self.put("a.dll","rf.a","1.0.0",need("^1.4.0-beta"));self.put("b.dll","rf.b","1.0.0",need("^1.0.0"))
        r=self.go();self.assertEqual((r["loader"],r["load_order"],r["not_loaded"]["rf.b"]["reason"]),("6",["rf.lib","rf.a"],"missing_dependency"))
    def test_unsupported_range_stays_undecided(self):
        self.put("a.dll","rf.a","1.0.0",v22.attribute("BepInDependency","rf.b","~>1.2"));r=self.go();self.assertEqual((r["status"],r["load_order"],r["undecided"][0]["reason"]),("unknown",[],"unsupported_version_range"))
    def test_mixed_kinds_stay_undecided(self):
        self.put("a.dll","rf.a");self.put("b.dll","rf.b",base="BepInEx.Unity.IL2CPP.BasePlugin");r=self.go();self.assertEqual((r["status"],r["loader"],len(r["bepinex_6_plugins"])),("unknown",None,2))
    def test_invalid_version(self):
        self.put("a.dll","rf.a","1.x");self.assertEqual(self.go()["issues"][0]["reason"],"invalid_version")

if __name__=="__main__":unittest.main()
