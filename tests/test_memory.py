import copy
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from reverseforge import memory
from reverseforge.evidence import digest_object

SAID=dict(evidence=[{"kind":"told","ref":"a forum"}])
class Memory(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.home=Path(t.name)
        p=mock.patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.home)});p.start();self.addCleanup(p.stop)
    def other(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);return mock.patch.dict(os.environ,{"REVERSEFORGE_HOME":t.name})

    def test_the_state_follows_the_kind_of_evidence_and_not_how_often_it_was_said(self):
        f=memory.add("technology","VBF","The header has an MD5 at its end",applies={"format":"VBF"},by="agent:a",**SAID);self.assertEqual(f["state"],"hypothesis")
        for n in range(5):f=memory.weigh(f["id"],{"kind":"told","ref":f"page {n}"},by="agent:b")
        self.assertEqual(f["state"],"hypothesis")
        self.assertEqual(memory.weigh(f["id"],{"kind":"observed","ref":"one own file"})["state"],"inferred")
        self.assertEqual(memory.weigh(f["id"],{"kind":"measured","ref":"test of the reader"})["state"],"confirmed")
        f=memory.weigh(f["id"],{"kind":"measured","ref":"another file","agrees":False});self.assertEqual(f["state"],"contradicted")
        self.assertEqual([h["now"] for h in f["history"]],["hypothesis","inferred","confirmed","contradicted"]);self.assertEqual(len(f["evidence"]),9)
    def test_the_same_fact_is_one_fact(self):
        a=memory.add("technology","PAK","Version 11 has an index of paths",**SAID);b=memory.add("technology","pak","Version 11  has an index of paths",evidence=[{"kind":"source","ref":"the public page"}])
        self.assertEqual((a["id"],b["state"],len(b["evidence"])),(b["id"],"confirmed",2))
        self.assertNotEqual(memory.add("technology","PAK","Version 11 has an index of paths",applies={"engine":"UE5"},**SAID)["id"],a["id"])
    def test_an_agent_cannot_speak_for_a_person(self):
        with self.assertRaisesRegex(ValueError,"Only a person"):memory.add("engine","x","y",evidence=[{"kind":"person","ref":"the owner"}],by="agent:a")
        f=memory.add("engine","x","y",**SAID)
        with self.assertRaisesRegex(ValueError,"Only a person"):memory.weigh(f["id"],{"kind":"person","ref":"the owner"},by="agent:a")
    def test_nothing_private_enters(self):
        for bad in ("It lies in C:\\Games\\X","See /home/someone/x","\\\\server\\share","Write to a.b@example.org"):
            with self.subTest(bad),self.assertRaisesRegex(ValueError,"shared by all projects"):memory.add("engine","x",bad,**SAID)
            with self.subTest(bad),self.assertRaises(ValueError):memory.add("engine","x","y",evidence=[{"kind":"told","ref":bad}])
        memory.add("engine","x","See https://example.org/home/page and docs/BENCHMARK.md",**SAID)
        memory.ran(tool="ghidra",job="decompile",size=5,settings={},state="failed",why="No file C:\\Games\\X")
        self.assertNotIn("C:",memory.expect("ghidra","decompile",size=5)["last_problem"])
    def test_a_fact_is_told_only_where_it_holds(self):
        ok=[{"kind":"measured","ref":"r"}]
        memory.add("engine","ghidra","sluggish on large ones",applies={"tool":"ghidra","min_size":100},evidence=ok);memory.add("engine","ghidra","only for arm",applies={"architecture":"ARM"},evidence=ok)
        said=lambda **a:{f["text"] for f in memory.look(about=a,limit=100)["facts"]}
        self.assertIn("sluggish on large ones",said(tool="ghidra",size=200));self.assertNotIn("sluggish on large ones",said(tool="ghidra",size=50));self.assertNotIn("sluggish on large ones",said(tool="rizin",size=200))
        self.assertNotIn("sluggish on large ones",said(tool="ghidra"));self.assertNotIn("only for arm",said(tool="ghidra",size=200,architecture="x86_64"));self.assertIn("only for arm",said(architecture="arm"))
        self.assertEqual(memory.look("sluggish")["facts"][0]["text"],"sluggish on large ones");self.assertEqual(memory.look("nothing-like-it")["facts"],[])
    def test_an_obsolete_fact_stays_readable_and_is_not_told(self):
        a=memory.add("engine","t","old way",**SAID);b=memory.add("engine","t","new way",evidence=[{"kind":"measured","ref":"r"}]);memory.retire(a["id"],"version 2 changed it",replaced_by=b["id"])
        self.assertEqual([f["text"] for f in memory.look("way")["facts"]],["new way"]);r=memory.show(a["id"]);self.assertEqual((r["state"],r["replaced_by"],r["history"][-1]["why"]),("obsolete",b["id"],"version 2 changed it"))
        memory.add("engine","t","old way",evidence=[{"kind":"measured","ref":"again"}]);self.assertEqual(memory.show(a["id"])["state"],"obsolete")
        with self.assertRaises(ValueError):memory.weigh(a["id"],{"kind":"told","ref":"x"})
        with self.assertRaises(ValueError):memory.retire(b["id"],"x",replaced_by=b["id"])
    def test_the_facts_of_a_new_version_of_the_engine_replace_the_old_ones_and_keep_the_rest(self):
        own=memory.add("engine","t","mine",**SAID);seed=self.home/"facts.json";d={"schema_version":1,"facts":[{"level":"engine","topic":"t","text":"first","evidence":[{"kind":"measured","ref":"r"}]}]}
        seed.write_text(json.dumps(d))
        with mock.patch.object(memory,"SEED",seed):
            one=memory.look("first")["facts"][0];d["facts"][0]["text"]="second";seed.write_text(json.dumps(d))
            self.assertEqual([f["text"] for f in memory.look("second first")["facts"]],["second"]);self.assertEqual(memory.show(one["id"])["state"],"obsolete");self.assertEqual(memory.show(own["id"])["state"],"hypothesis")
    def test_the_facts_that_come_with_the_engine_are_good(self):
        d=json.loads(memory.SEED.read_text(encoding="utf-8"));n=sum(memory.overview()["facts"].values());self.assertEqual(n,len(d["facts"]))
        for f in d["facts"]:
            for e in f["evidence"]:
                if e["ref"].startswith("docs/"):self.assertTrue((Path(__file__).parents[1]/e["ref"].split()[0]).is_file(),e["ref"])
    def test_expectations_come_from_finished_runs_of_a_like_program(self):
        run=dict(tool="ghidra",job="decompile",settings={"most":1000},format="ELF",architecture="x86_64")
        memory.ran(**run,size=1000,state="done",seconds=100,memory=7);memory.ran(**run,size=1000,state="failed",why="no memory");memory.ran(**run,size=9000,state="done",seconds=9999);memory.ran(**run,size=2000,state="done",seconds=150,cut=True)
        r=memory.expect("ghidra","decompile",size=1000,format="ELF",architecture="x86_64");self.assertEqual((r["runs"],r["failed"],r["cut"],r["last_problem"],r["memory_bytes"]),(3,1,1,"no memory",7));self.assertLessEqual(r["seconds"][0],75);self.assertGreaterEqual(r["seconds"][1],100);self.assertLess(r["seconds"][1],9999)
        self.assertEqual(memory.expect("ghidra","decompile",size=1000,format="PE",architecture="x86_64")["runs"],0);self.assertEqual(memory.overview()["runs"],4)
    def test_another_computer_joins_without_losing_a_side(self):
        a=memory.add("technology","t","one",evidence=[{"kind":"measured","ref":"here"}]);memory.ran(tool="map",job="map",size=1,settings={},state="done",seconds=1);sent=memory.export();self.assertEqual([f["text"] for f in sent["facts"]],["one"])
        with self.other():
            memory.add("technology","t","one",evidence=[{"kind":"measured","ref":"there","agrees":False}]);memory.add("technology","t","two",**SAID)
            r=memory.bring(sent);self.assertEqual((r["facts_new"],r["runs_new"],[(d["here"],d["there"]) for d in r["differ"]]),(0,1,[("contradicted","confirmed")]));self.assertEqual(len(memory.show(a["id"])["evidence"]),2)
            self.assertEqual((memory.bring(sent)["runs_new"],memory.overview()["runs"]),(0,1));back=memory.export()
        r=memory.bring(back);self.assertEqual((r["facts_new"],r["facts_changed"],memory.show(a["id"])["state"]),(1,1,"contradicted"))
        bad=copy.deepcopy(sent);bad["facts"][0]["text"]="changed"
        with self.assertRaisesRegex(ValueError,"whole export"):memory.bring(bad)
        bad["sha256"]=digest_object({k:v for k,v in bad.items() if k!="sha256"})
        with self.assertRaisesRegex(ValueError,"does not fit"):memory.bring(bad)
        self.assertFalse(memory.look("changed")["facts"])  # nothing of a bad export stays
    def test_commands(self):
        import contextlib,io
        from reverseforge.cli import main
        def say(*a):
            with contextlib.redirect_stdout(io.StringIO()) as o:self.assertEqual(main(list(a)),0)
            return json.loads(o.getvalue())
        f=say("memory-add","technology","VBF","Files are packed in blocks of 64 KiB","--for","format=VBF","--evidence","observed","--ref","an own file","--by","agent:x");self.assertEqual(f["state"],"inferred")
        self.assertIn(f["id"],[x["id"] for x in say("memory-look","--for","format=vbf")["facts"]]);self.assertEqual(say("memory-weigh",f["id"],"--evidence","measured","--ref","a test","--against")["state"],"contradicted")
        to=self.home/"out.json";self.assertEqual(say("memory-export",str(to))["facts"],1)
        with self.other():self.assertEqual(say("memory-import",str(to))["facts_new"],1)
        self.assertEqual(say("memory-retire",f["id"],"wrong")["state"],"obsolete")
        for bad in (("memory-look","--for","colour=red"),("memory-look","--for","size=big"),("memory-export",str(to))):
            with self.subTest(bad),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):main(list(bad))
    def test_an_unknown_format_is_not_touched(self):
        memory.overview();db=sqlite3.connect(self.home/"memory/engine.db");db.execute("UPDATE about SET value='9' WHERE key='schema'");db.commit();db.close()
        with self.assertRaisesRegex(ValueError,"another format"):memory.overview()

class Jobs(unittest.TestCase):
    """The memory around the jobs that read programs, with a small own program."""
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.base=Path(t.name).resolve()
        p=mock.patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"home")});p.start();self.addCleanup(p.stop)
        from reverseforge import artifacts,jobs,projects,worker
        self.jobs,self.worker=jobs,worker;self.root=self.base/"p";projects.init(self.root,"demo","Demo",authorized=True);self.program=self.root/"inputs/secret-name.exe";shutil.copyfile(sys.executable,self.program)
        self.file=artifacts.add(self.root,"inputs/secret-name.exe",authorized=True,origin="made for this test")["id"]
    def outline(self):
        spec=self.jobs.describe(self.root,"outline",[self.file],mode="local");q=self.jobs.Queue(self.root)
        if q.submit(spec)["state"]=="queued":self.worker.work(self.root,location="local",authorized=True,max_jobs=1,log=lambda *_:None)
        self.assertEqual(q.show(spec["job_id"])["state"],"done");return spec
    def test_a_finished_job_is_remembered_and_not_asked_twice(self):
        self.assertNotIn("held",memory.before(self.root,self.jobs.describe(self.root,"outline",[self.file],mode="local")))
        spec=self.outline();o=memory.overview();self.assertEqual([(t["tool"],t["runs"],t["failed"]) for t in o["tools"]],[("outline",1,0)])
        knows=memory.before(self.root,spec);self.assertEqual(knows["held"]["kind"],"outline");self.assertEqual(knows["expect"]["runs"],1);self.assertNotIn(b"secret-name",(self.base/"home/memory/engine.db").read_bytes())
        from reverseforge import mcp_server
        r=mcp_server._submit(self.root,["outline"],"outline",[self.file]);self.assertEqual((r["status"],r["held"]["kind"]),("known","outline"))
    def test_a_failure_is_remembered_without_the_name(self):
        spec=self.jobs.describe(self.root,"outline",[self.file],mode="local");memory.after(self.root,spec,"failed",why=f"{self.program.name} cannot be read",seconds=3)
        e=memory.before(self.root,spec)["expect"];self.assertEqual(e["failed"],1);self.assertNotIn("secret-name",e["last_problem"])
        memory.after(self.root,spec,"cancelled",seconds=3);self.assertEqual(memory.overview()["runs"],1)
    def test_a_memory_that_cannot_be_read_stops_nothing(self):
        (self.base/"home/memory").mkdir(parents=True);(self.base/"home/memory/engine.db").write_bytes(b"not a database, not at all, but long enough to be looked at")
        self.assertEqual(memory.before(self.root,self.jobs.describe(self.root,"outline",[self.file],mode="local")),{});self.outline()
if __name__=="__main__":unittest.main()
