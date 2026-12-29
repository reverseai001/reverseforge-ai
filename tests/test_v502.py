import tempfile,unittest
from pathlib import Path
from reverseforge import artifacts,capabilities,guide,knowledge,notes,outline,projects
from tests.test_v450 import jar,native

class GuideTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.root=Path(t.name).resolve()/"p";projects.init(self.root,"alvo","Alvo",authorized=True);self.caps=capabilities.discover()
    def put(self,name,data=None):
        p=self.root/"inputs"/name;p.parent.mkdir(exist_ok=True)
        if data is None:jar(p)
        else:p.write_bytes(data)
        return artifacts.add(self.root,f"inputs/{name}",authorized=True,origin="own test file")["id"]
    def indexed(self,name="mod.jar"):
        a=self.put(name);run=self.root/"runs"/("outline-"+name);outline.write(self.root/"inputs"/name,run);knowledge.add(self.root,run,authorized=True);return a
    def entry(self,name):return next(x["id"] for x in knowledge.browse(self.root)["results"] if x["name"]==name)
    def test_the_steps_give_a_reason_a_tool_and_a_state(self):
        r=guide.steps(self.root,self.put("mod.jar"),self.caps);jobs={t["job"]:t for t in r["analyses"]};self.assertLessEqual({"inspect","outline","source"},set(jobs));self.assertNotIn("decompile",jobs);self.assertEqual("jadx",jobs["source"]["tool"]["id"]);self.assertIsNone(jobs["outline"]["tool"])
        self.assertFalse([w for t in jobs.values() for w in t['why'] if w['what']=='area'])
        for t in jobs.values():self.assertTrue(t["why"]);self.assertIn(t["status"],("ready","missing"))
        r=guide.steps(self.root,self.put("game.exe",native(["Shadow of a demo"])),self.caps);jobs={t["job"]:t for t in r["analyses"]};self.assertNotIn("source",jobs);self.assertEqual("ghidra",jobs["decompile"]["tool"]["id"]);self.assertEqual("PE",r["facts"]["format"])
    def test_a_file_that_nothing_knows_gets_no_analysis(self):
        self.assertEqual([],guide.steps(self.root,self.put("texto.bin",b"nothing"),self.caps)["analyses"])
        with self.assertRaises(ValueError):guide.steps(self.root,"A-"+"0"*16,self.caps)
    def test_every_entry_can_be_read_in_pages(self):
        self.indexed();every=knowledge.browse(self.root,limit=100);self.assertEqual(every["total"],len(every["results"]));self.assertEqual(3,every["kinds"]["class"]);got=[];at=0
        while at is not None:r=knowledge.browse(self.root,limit=2,offset=at);got+=r["results"];at=r.get("next_offset")
        self.assertEqual(every["results"],got);self.assertEqual(3,knowledge.browse(self.root,kind="class")["total"]);self.assertEqual(0,knowledge.browse(self.root,kind="function")["total"])
    def test_pages_go_over_two_programs(self):
        self.indexed();jar(self.root/"inputs"/"b.jar");d=self.root/"inputs"/"b.jar"
        import zipfile
        with zipfile.ZipFile(d,"a") as z:z.writestr("more.txt","x")
        artifacts.add(self.root,"inputs/b.jar",authorized=True,origin="own test file");run=self.root/"runs"/"b";outline.write(d,run);knowledge.add(self.root,run,authorized=True)
        every=knowledge.browse(self.root,limit=100)["results"];self.assertEqual({"mod.jar","b.jar"},{x["program"] for x in every});got=[];at=0
        while at is not None:r=knowledge.browse(self.root,limit=2,offset=at);got+=r["results"];at=r.get("next_offset")
        self.assertEqual(every,got)
    def test_evidence_names_its_place_and_agents_are_told(self):
        self.indexed();e=self.entry("demo.Player");n=guide.note(self.root,"observed","jump takes a number and a text",e);self.assertEqual("demo.Player",n["source"]["name"]);self.assertIn(f"(index entry {e} of ",notes.told(self.root))
        with self.assertRaises(ValueError):guide.note(self.root,"observed","x","no-such-entry")
        self.assertEqual(1,len(notes.show(self.root)["notes"]))
    def test_the_report_keeps_guesses_apart_and_older_ones(self):
        a=self.indexed();self.assertIn("Nenhuma ainda",guide.text(self.root,a));e=self.entry("demo.Player");guide.note(self.root,"observed","one *star* <b>",e);guide.note(self.root,"hypothesis","maybe the jump",e);other=self.put("game.exe",native(["x"]))
        r=guide.report(self.root,a);t=r["text"];self.assertLess(t.index("### Observado"),t.index("### Hipóteses"));self.assertIn(r"one \*star\* \<b\>",t);self.assertIn("Mapa do programa, com",t);self.assertIn("3 classes",t);self.assertEqual(t,(self.root/r["path"]).read_text(encoding="utf-8"));self.assertNotEqual(r["path"],guide.report(self.root,a)["path"])
        self.assertNotIn("maybe the jump",guide.text(self.root,other))
        kind=next(x["kind"] for x in artifacts._load(self.root)["items"] if x["id"]==r["id"]);self.assertEqual("derived",kind)

if __name__=="__main__":unittest.main()
