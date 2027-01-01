import hashlib,importlib.util,os,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];spec=importlib.util.spec_from_file_location("apart",ROOT/"scripts"/"apart.py") if sys.platform=="linux" else None
class Apart(unittest.TestCase):
    def setUp(self):
        if spec is None or os.uname().machine!="x86_64" or os.geteuid()==0 or not Path("/usr/bin/python3").exists():self.skipTest("Linux on x86-64, not as root")
        self.apart=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.apart);t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name);self.work=self.dir/"work";self.work.mkdir();(self.dir/"secret").write_text("x")
    def tool(self,text):p=self.dir/"tool.py";p.write_text(text);return p,hashlib.sha256(p.read_bytes()).hexdigest()
    def go(self,text,*args):
        p,h=self.tool(text);r=self.apart.run(p,h,self.work,*args)
        if "too old" in r[1] or "not implemented" in r[1]or "not supported" in r[1]:self.skipTest("This kernel has no Landlock that is new enough")
        return r
    def test_works_in_its_folder_and_nowhere_else(self):
        code,said,held=self.go("import sys\nopen('out','w').write(sys.argv[1])\nfor p in ('../secret','../new'):\n    try:open(p,'w' if p=='../new' else 'r');print('OPEN',p)\n    except PermissionError:print('shut')\n","hello")
        self.assertEqual((code,said.split()),(0,["shut","shut"]));self.assertTrue(held and all(held.values()));self.assertGreaterEqual(len(held),11);self.assertEqual((self.work/"out").read_text(),"hello");self.assertFalse((self.dir/"new").exists())
    def test_another_file_does_not_start(self):
        p,_=self.tool("open('out','w')");code,said,held=self.apart.run(p,"0"*64,self.work);self.assertNotEqual(code,0);self.assertIn("not the one that was checked",said);self.assertEqual(held,{});self.assertFalse((self.work/"out").exists())
    def test_a_failure_says_where(self):
        code,said,_=self.go("def f():\n    what=41\n    raise KeyError('no')\nf()\n");self.assertNotEqual(code,0);self.assertIn("what=41",said);self.assertIn("KeyError",said)
