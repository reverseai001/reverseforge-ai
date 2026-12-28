import sys
import json
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from reverseforge.identify import identify
from reverseforge.analysis import analyze,route
from reverseforge.ghidra import decompile

ROOT=Path(__file__).resolve().parents[1]

class StaticTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
    def tearDown(self):
        self.tmp.cleanup()
    def test_elf(self):
        h=bytearray(64);h[:4]=b"\x7fELF";h[4:6]=b"\x02\x01";struct.pack_into("<H",h,18,62)
        p=self.root/"test file";p.write_bytes(h)
        r=analyze(p,self.root/"out",authorized=True)
        self.assertEqual(r["input"]["architecture"],"x86_64")
        self.assertEqual(r["input"]["bits"],64)
        self.assertEqual(json.loads((self.root/"out/report.json").read_text()),r)
    def test_pe(self):
        h=bytearray(400);h[:2]=b"MZ";struct.pack_into("<I",h,60,64)
        h[64:68]=b"PE\0\0";struct.pack_into("<H",h,68,0x8664)
        struct.pack_into("<H",h,84,240);struct.pack_into("<H",h,88,0x20b)
        struct.pack_into("<I",h,64+24+108,16)
        struct.pack_into("<I",h,64+24+112+14*8,1)
        p=self.root/"test.exe";p.write_bytes(h)
        r=identify(p)
        self.assertEqual(r["format"],"PE");self.assertTrue(r["managed"])
        self.assertIn("ILSpy",route(r))
    def test_unknown_and_authorization(self):
        p=self.root/"short";p.write_bytes(b"MZ")
        self.assertEqual(identify(p)["format"],"unknown")
        with self.assertRaises(ValueError): analyze(p,self.root/"out",authorized=False)
    def test_ghidra_requires_installation(self):
        p=self.root/"target";p.write_bytes(b"demo")
        with self.assertRaisesRegex(ValueError,"installation not found"):
            decompile(p,self.root/"output",self.root/"none",authorized=True)
    @unittest.skipUnless(shutil.which("gcc"),"gcc not installed")
    @unittest.skipIf(sys.platform=="win32","builds an ELF program")
    def test_original_fixture(self):
        a=self.root/"fixture";b=self.root/"candidate"
        for source, dest in (("demo.c",a),("reconstruction.c",b)):
            subprocess.run(["gcc","-O2",str(ROOT/"examples"/source),"-o",str(dest)],check=True,timeout=15)
        r=analyze(a,self.root/"out",authorized=True,external_tools=True)
        self.assertEqual(r["input"]["format"],"ELF")
        for args in ([],["-9"],["0"],["1"],["33"],["10000"],["10001"]):
            results=[subprocess.run([str(x),*args],capture_output=True,timeout=2) for x in (a,b)]
            self.assertEqual((results[0].returncode,results[0].stdout,results[0].stderr),
                             (results[1].returncode,results[1].stdout,results[1].stderr))
if __name__=="__main__": unittest.main()
