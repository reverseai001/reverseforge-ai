import os,signal,subprocess,sys,tempfile,time,unittest
from pathlib import Path
from unittest import mock
from reverseforge import scratch
ROOT=Path(__file__).resolve().parents[1]
class Scratch(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name);p=mock.patch.object(tempfile,"tempdir",str(self.dir));p.start();self.addCleanup(p.stop)
    def old(self,d):os.utime(d/scratch.MARK,(1,1))
    def test_what_a_killed_program_left_goes_and_nothing_else(self):
        code=f"import sys,tempfile;sys.path.insert(0,{str(ROOT)!r});tempfile.tempdir={str(self.dir)!r}\nfrom reverseforge import scratch\nwith scratch.folder('rf-x-') as t:open(t+'/big','w').write('x');print(t,flush=True);sys.stdin.read()"
        with subprocess.Popen([sys.executable,"-c",code],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as p:
            left=Path(p.stdout.readline().strip());self.old(left);self.assertEqual(scratch.sweep("rf-x-"),0,"it still runs");self.assertTrue(left.is_dir());p.kill();p.wait()
        self.assertTrue(left.is_dir());other=self.dir/"rf-x-other";other.mkdir();(other/"notes").write_text("not ours")
        young=self.dir/"rf-x-young";young.mkdir();(young/scratch.MARK).touch()
        with scratch.folder("rf-x-") as t:self.assertFalse(left.exists());self.assertTrue(Path(t).is_dir())
        self.assertFalse(Path(t).exists());self.assertEqual(sorted(x.name for x in self.dir.iterdir()),["rf-x-other","rf-x-young"])
if __name__=="__main__":unittest.main()
