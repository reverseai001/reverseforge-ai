"""A step that a person does on another computer: packet, answer, and what is refused."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from reverseforge import artifacts,cli,handover as h,projects

class Handover(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.t=Path(t.name).resolve();self.root=self.t/"p";projects.init(self.root,"demo","Demo",authorized=True);(self.root/"inputs/own.pak").write_bytes(b"own bytes, secret")
        self.id=artifacts.add(self.root,"inputs/own.pak",authorized=True,origin="made for this test")["id"];self.a=self.t/"in";self.b=self.t/"out";self.a.mkdir();self.b.mkdir();(self.a/"own.pak").write_bytes(b"own bytes, secret")
        self.say=dict(next="Open the file and export the list.",tool="Example",version="1.2",page="https://example.org/tool",expect=["list.txt"],good="The list has one line for each file.",undo="Delete the output folder.",authorized=True)
    def make(self,**more):return h.make(self.root,[self.id],**{**self.say,**more})
    def go(self,**k):r=self.make();p=self.root/r["packet"];return r,p,(lambda **x:h.check(p,self.a,self.b,**{**dict(worked=True),**k,**x}))
    def keep(self,a):p=self.t/"answer.json";p.write_text(json.dumps(a));return h.back(self.root,p,authorized=True)
    def test_there_and_back(self):
        r,p,check=self.go();self.assertNotIn("secret",p.read_text());self.assertNotIn(str(self.t),p.read_text());(self.b/"list.txt").write_text("own")
        self.assertEqual(h.listing(self.root)[0]["state"],"open");self.assertEqual(self.keep(check())["state"],"worked");self.assertEqual(h.listing(self.root)[0]["state"],"worked")
        self.assertEqual(h.show(self.root,r["id"])["answer"]["outputs"][0]["name"],"list.txt");self.assertIn("next",self.make(after=r["id"],next="The next step.") and h.show(self.root,r["id"]))
        with self.assertRaisesRegex(ValueError,"worked already"):self.keep(check(worked=False,note="It broke."))
    def test_the_next_step_waits(self):
        r,_,check=self.go()
        with self.assertRaisesRegex(ValueError,"not finished: open"):self.make(after=r["id"])
        self.assertEqual(self.keep(check())["state"],"incomplete")
        with self.assertRaisesRegex(ValueError,"not finished: incomplete"):self.make(after=r["id"])
        self.assertEqual(self.keep(check(worked=False,note="It broke."))["state"],"failed");(self.b/"list.txt").write_text("own");self.assertEqual(self.keep(check())["state"],"worked")
    def test_other_files_than_those_of_the_packet(self):
        _,_,check=self.go();(self.b/"list.txt").write_text("own");(self.a/"own.pak").write_bytes(b"other");r=check();self.assertEqual((r["state"],r["inputs_wrong"]),("other_files",[{"name":"own.pak","what":"changed"}]))
        (self.a/"own.pak").unlink();self.assertEqual(check()["inputs_wrong"][0]["what"],"missing")
        with self.assertRaisesRegex(ValueError,"another one"):h.check(self.root/self.make()["packet"],self.a,self.a,worked=True)
    def test_an_empty_result_is_no_result(self):_,_,check=self.go();(self.b/"list.txt").touch();self.assertEqual(check()["state"],"incomplete")
    def test_what_is_refused(self):
        for k,v in (("next","Open C:\\Users\\me\\game"),("good","see /home/me/x"),("page","http://example.org"),("page","https://example.org/a b"),("expect",["../x"]),("expect",[]),("undo",""),("authorized",False),("after","H-0")):
            with self.subTest(k,v=v),self.assertRaises(ValueError):self.make(**{k:v})
        with self.assertRaisesRegex(ValueError,"Not imported"):h.make(self.root,["A-0"],**self.say)
        _,_,check=self.go()
        with self.assertRaisesRegex(ValueError,"what happened"):check(worked=False)
    def test_a_changed_packet_or_answer(self):
        r,p,check=self.go();a=check()
        for change in ({"state":"worked"},{"missing":[]},{"outputs":[{"name":"../list.txt","size":1,"sha256":"0"*64}]},{"id":"H-"+"0"*16},{"id":"../x"},{"more":1},{"worked":"yes"},{"inputs_wrong":[{"name":"x","what":"missing"}]}):
            with self.subTest(change),self.assertRaises(ValueError):self.keep({**a,**change})
        self.assertEqual(h.listing(self.root)[0]["state"],"open");d=json.loads(p.read_text());d["tool"]["page"]="https://example.com/other";p.write_text(json.dumps(d))
        with self.assertRaisesRegex(ValueError,"changed after"):check()
    def test_commands(self):
        def run(*a):
            with contextlib.redirect_stdout(io.StringIO()) as o:self.assertEqual(cli.main([str(x) for x in a]),0)
            return json.loads(o.getvalue())
        r=run("handover-make",self.root,self.id,"--next","Do it.","--tool","Example","--version","1","--page","https://example.org","--expect","list.txt","--good","It is there.","--undo","Delete it.","--out",self.t,"--authorized")
        page=(self.t/f"{r['id']}.md").read_text(encoding="utf-8");self.assertIn("https://example.org",page);self.assertIn("handover-check",page);(self.b/"list.txt").write_text("own")
        self.assertEqual(run("handover-check",self.t/f"{r['id']}.json",self.a,self.b,"--worked","yes","--out",self.t/"back.json")["state"],"worked")
        self.assertEqual(run("handover-back",self.root,self.t/"back.json","--authorized")["state"],"worked");self.assertEqual(run("handover-list",self.root)["steps"][0]["state"],"worked")
if __name__=="__main__":unittest.main()
