"""Which functions of a new version are still the old ones. The little program of test_v713 is the old version."""
import contextlib
import io
import json
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from reverseforge import artifacts,evidence,ghidra,jobs,knowledge,projects,readers,versions,worker
from tests import test_v713
from tests.test_v714 import row

A="140001000 140001040 140001060 140001080".split()
def changed(*edits):
    b=bytearray(test_v713.windows())
    for at,raw in edits:b[at:at+len(raw)]=raw
    return bytes(b)
CODE=lambda at:0x400+at-0x1000;DATA=lambda at:0x600+at-0x2000
@unittest.skipUnless(test_v713.capstone,test_v713.MISSING)
class Compare(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
    def go(self,new,old=None):(self.root/"a").write_bytes(old or test_v713.windows());(self.root/"b").write_bytes(new);return versions.compare(self.root/"a",self.root/"b")
    def test_the_same_program(self):
        r=self.go(test_v713.windows());self.assertEqual((r["same"],r["changed"],r["new_ones"],r["removed"]),([(a,a) for a in A],[],[],[]))
    def test_a_changed_instruction(self):
        r=self.go(changed((CODE(0x1060),b"\xb0\x01\xc3")));self.assertEqual((r["same"],r["changed"]),([(a,a) for a in A if a!=A[2]],[(A[2],A[2])]))
    def test_a_changed_text_changes_who_uses_it(self):
        r=self.go(changed((DATA(0x2200),b"Shadow quality is top\0")));self.assertNotIn((A[0],A[0]),r["same"]);self.assertIn((A[1],A[1]),r["same"]+r["changed"])
    def test_a_function_that_moved_is_the_same_and_its_callers_too(self):
        rel=lambda site,to:struct.pack("<i",to-site-5);r=self.go(changed((CODE(0x1040),b"\xcc"*4),(CODE(0x1030),b"\x8d\x41\x01\xc3"),(CODE(0x100b),b"\xe8"+rel(0x100b,0x1030)),(CODE(0x1084),b"\xe8"+rel(0x1084,0x1030))))
        self.assertIn((A[1],"140001030"),r["same"]);self.assertIn((A[0],A[0]),r["same"]);self.assertEqual((r["new_ones"],r["removed"]),([],[]))
    def test_a_call_to_another_function_is_a_change(self):
        r=self.go(changed((CODE(0x1084),b"\xe8"+struct.pack("<i",0x1060-0x1084-5))));self.assertNotIn((A[3],A[3]),r["same"])
    def test_other_processors_are_refused(self):
        with self.assertRaisesRegex(ValueError,"different systems"):self.go(test_v713.linux())

@unittest.skipUnless(test_v713.capstone,test_v713.MISSING)
class Job(unittest.TestCase):
    """The job, and what an agent then sees about a function of the new version. A stand-in answers for Ghidra."""
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.root=Path(t.name).resolve()/"p";projects.init(self.root,"demo","Demo",authorized=True);self.raw={"old":test_v713.windows(),"new":changed((CODE(0x1060),b"\xb0\x01\xc3"))};self.id={}
        for n,b in self.raw.items():(self.root/f"inputs/{n}.exe").write_bytes(b);self.id[n]=artifacts.add(self.root,f"inputs/{n}.exe",authorized=True,origin="made for this test")["id"]
    def test_options(self):
        c=lambda p,ids:jobs.describe(self.root,"map",ids,params=p,mode="local")["params"];o,n=self.id["old"],self.id["new"]
        self.assertEqual(c({"since":o,"deepen":"auto"},[n,o]),{"since":o,"deepen":"auto"});self.assertEqual(c({"since":o},[n,o]),{"since":o});self.assertEqual(c({},[n]),{})
        for p,ids in (({"since":n},[n,o]),({"since":o},[n]),({"since":"x"},[n,o]),({"deepen":"auto"},[n,o])):
            with self.subTest(p),self.assertRaises(ValueError):c(p,ids)
    def test_only_what_changed_is_read_again(self):
        asked=[];home=self.root/"ghidra";(home/"support").mkdir(parents=True)
        for n in ("analyzeHeadless","analyzeHeadless.bat"):(home/"support"/n).touch()
        def tool(args,timeout):
            at=args.index("RFExport.java");lines=Path(args[at+5]).read_text().split("\n")[:-1];asked.append(lines);Path(args[at+1]).write_text("".join(json.dumps(row("FUN_"+l[:-2],l[:-2]))+"\n" for l in lines if l.endswith(" 1")));return {"status":"ok"}
        spec=jobs.describe(self.root,"map",[self.id["new"],self.id["old"]],params={"since":self.id["old"],"deepen":"auto"},mode="local");work=self.root/"runs/jobs"/spec["job_id"];(work/"out").mkdir(parents=True)
        ctx=SimpleNamespace(work=work,out=work/"out",params=spec["params"],seconds=600,checkpoint=None,inputs=[(self.root/x["path"],x) for x in spec["inputs"]],save=lambda *a:None)
        with patch.object(ghidra,"run_tool",side_effect=tool),patch.object(worker.capabilities,"ghidra_home",return_value=home),contextlib.redirect_stdout(io.StringIO()):worker.TYPES["map"].run(ctx)
        self.assertEqual([l for l in asked[0] if l.endswith(" 1")],[A[2]+" 1"]);e=json.loads((work/"out/escalation.json").read_text());self.assertEqual((e["why"][0],e["read"]),({"what":"changed_since","count":1,"of":4},[A[2]]))
        # The old program is in the index with code; the new one gets its map, and what both versions share.
        old=evidence.digest_bytes(self.raw["old"]);new=evidence.digest_bytes(self.raw["new"]);d=self.root/"runs/old";d.mkdir();body="".join(json.dumps(row("FUN_"+a,a))+"\n" for a in A).encode();(d/"functions.jsonl").write_bytes(body)
        (d/"ghidra-run.json").write_text(json.dumps({"status":"ok","tool_version":"12.2","input":{"sha256":old,"format":"PE"},"functions_sha256":evidence.digest_bytes(body),"limit_reached":False}));knowledge.add(self.root,d,authorized=True);knowledge.add(self.root,work/"out",authorized=True);versions.keep(self.root,spec["job_id"])
        said=lambda i:knowledge.show(self.root,i,binary=new).get("older_version")
        self.assertEqual({k:said("F0001")[k] for k in ("code_is","binary","id")},{"code_is":"same","binary":old[:16],"id":"F0001"});self.assertEqual(said("F0003")["code_is"],"changed");self.assertNotIn("older_version",knowledge.show(self.root,"F0001",binary=old))
        self.assertEqual(readers.standing(self.root,new)["since"],[{"binary":old[:16],"same":3,"changed":1,"new":0,"removed":0}])
if __name__=="__main__":unittest.main()
