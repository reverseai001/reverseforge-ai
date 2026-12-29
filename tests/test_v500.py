"""4.9: the list of outside tools. What is found, what was really tried, and what a finished job proves are told apart."""
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import artifacts,jobs,needs,projects,registry,worker

CAPS={"tools":[],"packages":[],"gpus":[]}
class Registry(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.base=Path(t.name).resolve();self.bin=self.base/"bin";self.bin.mkdir()
        p=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"home"),"PATH":str(self.bin)});p.start();self.addCleanup(p.stop)
    def tool(self,name,says,code=0):
        """A stand-in that only prints. It is no proof about the real tool."""
        if os.name=="nt":p=self.bin/(name+".cmd");p.write_text(f"@echo off\r\necho {says}\r\nexit /b {code}\r\n",encoding="utf-8",newline="")
        else:p=self.bin/name;p.write_text(f"#!/bin/sh\necho '{says}'\nexit {code}\n",encoding="utf-8");p.chmod(0o755)
        return p
    def row(self,ident,caps=CAPS,roots=()):return next(r for r in registry.look(caps,roots)["tools"] if r["id"]==ident)
    def test_the_list_agrees_with_what_the_engine_does(self):
        # What the jobs ask for is in the list as used by jobs, and nothing else claims it.
        from reverseforge.outline import tool_for
        asked=set(re.findall(r'tools=\("([a-z-]+)"',(HERE.parents[0]/"reverseforge/worker.py").read_text(encoding="utf-8")))|{tool_for("a.dll"),tool_for("a.jar"),"java"};self.assertEqual(asked-{"csc","ghidra","ilspycmd","jadx","java"},set())
        rows=registry.ROWS
        for k,r in rows.items():
            with self.subTest(k):
                self.assertIn(r["use"],("job","command","window","none"));self.assertEqual(bool(r["jobs"]),r["use"]=="job");self.assertLessEqual(set(r["jobs"]),set(worker.TYPES));self.assertTrue(r["source"] or needs.PARTS[k]["source"]);self.assertIn(r["check"],(None,"run","hash","import","version"))
                if r["check"]=="version":self.assertIn(k,registry._VERSION)
        self.assertLessEqual(asked|{"pillow","numpy","torch","spandrel","etcpak"},{k for k,r in rows.items() if r["use"]=="job"})
        ui=(HERE.parents[0]/"studio/ui/pages.js").read_text(encoding="utf-8");told=ui[ui.index("const TOOL_DOES"):ui.index("const TOOL_GROUP")]
        for k in rows:self.assertRegex(told,rf'"?{re.escape(k)}"?: "')
    def test_found_is_not_tested(self):
        self.assertEqual((self.row("cmake")["state"],self.row("cmake")["here"]),("missing",False))
        p=self.tool("cmake","cmake version 3.28.3");caps={**CAPS,"tools":["cmake"]};r=self.row("cmake",caps);self.assertEqual((r["state"],r["version"],r["check"]),("found",None,None));self.assertFalse((self.base/"home").exists())
        c=registry.check("cmake",caps,authorized=True);self.assertEqual((c["ok"],c["version"],c["how"]),(True,"3.28.3","version"));r=self.row("cmake",caps);self.assertEqual((r["state"],r["version"]),("starts","3.28.3"))  # it told its version, no more
        # Another file with this name needs a new proof.
        p=self.tool("cmake","cmake version 3.29.10");r=self.row("cmake",caps);self.assertEqual((r["state"],r["version"],r["check"]["old"]),("found",None,True))
        self.tool("cmake","broken",3);c=registry.check("cmake",caps,authorized=True);self.assertFalse(c["ok"]);self.assertIn("code 3",c["note"]);self.assertEqual(self.row("cmake",caps)["state"],"failed")
    def test_a_tool_that_answers_wrong_does_not_pass(self):
        # It ends without an error and writes nothing, so a version alone would have passed.
        self.tool("ilspycmd","ilspycmd: 9.1.0.7988");caps={**CAPS,"tools":["ilspycmd"]};c=registry.check("ilspycmd",caps,authorized=True);self.assertFalse(c["ok"]);self.assertIn("wrote no source code",c["note"]);self.assertEqual(self.row("ilspycmd",caps)["state"],"failed")
    def test_refusals_change_nothing(self):
        for a,kw in ((("cmake",CAPS),{"authorized":True}),(("texconv",{**CAPS,"tools":["texconv"]}),{"authorized":True}),(("rm",CAPS),{"authorized":True}),(("cmake",{**CAPS,"tools":["cmake"]}),{"authorized":False})):
            with self.subTest(a[0]),self.assertRaises(ValueError):registry.check(*a,**kw)
        self.assertFalse((self.base/"home").exists())
    def test_a_finished_job_is_a_proof_until_the_tool_changes(self):
        from PIL import Image
        root=self.base/"p";projects.init(root,"p","P",authorized=True);(root/"inputs").mkdir(exist_ok=True);Image.new("RGB",(8,8)).save(root/"inputs/a.png");i=artifacts.add(root,"inputs/a.png",authorized=True,origin="x",sensitivity="shareable")["id"]
        q=jobs.Queue(root);job=q.submit(jobs.describe(root,"texture-2x",[i],mode="local"))["job_id"];caps={**CAPS,"packages":["pillow"]};self.assertIsNone(self.row("pillow",caps,[("x",root)])["job"])
        r=worker.work(root,location="local",authorized=True,max_jobs=1,keep_free=0,log=lambda m:None);self.assertEqual(q.show(job)["state"],"done",r)
        r=self.row("pillow",caps,[("x",root),("gone",self.base/"none")]);self.assertEqual((r["state"],r["job"]["job"],r["job"]["project"]),("works",job,"x"))
        # That it can be loaded says less than the job, so it does not take the proof away. Another version, put here later, does.
        self.assertTrue(registry.check("pillow",caps,authorized=True)["ok"]);self.assertEqual(self.row("pillow",caps,[("x",root)])["state"],"works")
        with patch.object(registry,"_since",lambda *a:int(time.time())+60):self.assertEqual(self.row("pillow",caps,[("x",root)])["state"],"starts")
        # The same for a tool with a file: only a job after that file counts.
        f=self.tool("gcc","gcc 13.2.0");caps={**CAPS,"tools":["gcc"]}
        for at,state in ((time.time()+60,"works"),(time.time()-3600,"found")):
            with self.subTest(state),patch.object(registry,"used",lambda roots:{"gcc":{"at":int(at),"project":"x","job":job}}):self.assertEqual(self.row("gcc",caps)["state"],state)
    def test_a_damaged_record_is_no_proof(self):
        (self.base/"home").mkdir();f=self.base/"home"/registry.KEPT;self.tool("cmake","cmake version 3.28.3")
        for text in ("{","[]",'{"checks":[]}','{"checks":{"cmake":{"ok":"yes"}}}','{"checks":{"cmake":5}}'):
            f.write_text(text,encoding="utf-8")
            with self.subTest(text):self.assertEqual(self.row("cmake",{**CAPS,"tools":["cmake"]})["state"],"found")

class Real(unittest.TestCase):
    """The tools of this computer, on our own small programs."""
    def go(self,ident):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            if registry._path(ident,os.environ) is None:self.skipTest(ident+" is not here")
            version,note=registry._run(ident,Path(t).resolve());self.assertRegex(version or "",r"^\d+\.\d+");self.assertIn("right",note)
    def test_jadx(self):self.go("jadx")
    def test_ilspy(self):self.go("ilspycmd")
    def test_csc(self):self.go("csc")

if __name__=="__main__":unittest.main()
