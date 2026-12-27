import json
import tempfile
import unittest
import importlib.util
from pathlib import Path
from unittest.mock import patch
from reverseforge.largefiles import inventory,package_parts,verify_parts,stream_hash
from reverseforge.texture_batch import init,run,status
from reverseforge.mod_profiles import plan,practice_demo

class V10Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.payload=self.root/"payload";self.payload.mkdir()
    def manifest(self):
        d=json.loads(Path("examples/releases/score-nexus.json").read_text())
        d["files"]=[{"source":p.name,"destination":"data/"+p.name,"rights":"original","provenance":"Generated fixture"} for p in self.payload.iterdir()]
        p=self.root/"release.json";p.write_text(json.dumps(d));return p
    def test_inventory_streaming(self):
        p=self.payload/"large.bin"
        with p.open("wb") as f:f.truncate(3*1024*1024)
        r=inventory(self.payload,authorized=True)
        self.assertEqual(r["total_bytes"],3*1024*1024)
        self.assertEqual(r["files"][0]["sha256"],stream_hash(p)["sha256"])
        with self.assertRaises(ValueError):inventory(self.payload,authorized=False)
    def test_parts_and_integrity(self):
        for i in range(3):(self.payload/f"{i}.dat").write_bytes(bytes([i])*750000)
        r=package_parts(self.manifest(),self.payload,self.root/"parts",part_mib=1,authorized=True)
        self.assertEqual(len(r["parts"]),3)
        self.assertTrue(all(p["size"]<=1024*1024 for p in r["parts"]))
        self.assertEqual(verify_parts(self.root/"parts")["files"],3)
        p=self.root/"parts"/r["parts"][0]["archive"]
        with p.open("ab") as f:f.write(b"x")
        with self.assertRaises(ValueError):verify_parts(self.root/"parts")
    def test_single_large_file_and_disk(self):
        (self.payload/"one.dat").write_bytes(b"a"*1024*1024)
        with self.assertRaises(ValueError):package_parts(self.manifest(),self.payload,self.root/"parts",part_mib=1,authorized=True)
        self.assertFalse((self.root/"parts").exists())
    def test_multipart_reproducible(self):
        (self.payload/"one.dat").write_bytes(b"123")
        m=self.manifest()
        a=package_parts(m,self.payload,self.root/"a",part_mib=1,authorized=True)
        b=package_parts(m,self.payload,self.root/"b",part_mib=1,authorized=True)
        self.assertEqual(a["parts"],b["parts"])
    def test_mod_profile(self):
        r=plan("ray-reconstruction",authorized=True)
        self.assertEqual(r["status"],"planning")
        self.assertIn("motion vectors and linear depth",r["requirements"])
        with self.assertRaises(ValueError):plan("blackwell",authorized=False)
    def test_practice_fixture(self):
        self.assertEqual(practice_demo(damage=30)["health"],70)
        self.assertEqual(practice_demo(damage=30,practice=True,qol=True)["health"],100)
        self.assertTrue(practice_demo(damage=30,qol=True)["qol_skip_repeated_tutorial"])
        with self.assertRaises(ValueError):practice_demo(damage=30,practice=True,offline=False)

@unittest.skipUnless(importlib.util.find_spec("PIL"),"Pillow extra absent")
class BatchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.source=self.root/"source";self.source.mkdir()
        from PIL import Image
        self.Image=Image
        for name in ("one.png","two.png","three.png"):Image.new("RGB",(8,8),(100,120,140)).save(self.source/name)
        self.out=self.root/"batch"
    def test_resume_and_receipt(self):
        init(self.source,self.out,backend="lanczos",authorized=True)
        a=run(self.source,self.out,limit=1,authorized=True)
        self.assertEqual(a["completed"],1)
        b=run(self.source,self.out,limit=2,authorized=True)
        self.assertEqual(b["completed"],3)
        self.assertEqual(run(self.source,self.out,authorized=True)["processed_this_run"],0)
        for p in (self.out/"items").glob("*/image.png"):
            with self.Image.open(p) as im:self.assertEqual(im.size,(16,16))
    def test_changed_source(self):
        init(self.source,self.out,backend="lanczos",authorized=True)
        self.Image.new("RGB",(8,8),(1,2,3)).save(self.source/"one.png")
        with self.assertRaises(ValueError):run(self.source,self.out,authorized=True)
    def test_corrupt_receipt(self):
        init(self.source,self.out,backend="lanczos",authorized=True)
        run(self.source,self.out,limit=1,authorized=True)
        p=next((self.out/"items").glob("*/image.png"));p.write_bytes(b"changed")
        self.assertEqual(len(status(self.out)["invalid"]),1)
        with self.assertRaises(ValueError):run(self.source,self.out,authorized=True)
    @patch("reverseforge.texture_batch.subprocess.run")
    def test_esrgan_adapter_mock(self,proc):
        script=self.root/"inference.py";script.write_text("# mock")
        weights=self.root/"model.pth";weights.write_bytes(b"mock")
        def fake(args,**kw):
            from types import SimpleNamespace
            self.assertIn("RealESRGAN_x2plus",args)
            self.assertIn("--fp32",args)
            folder=Path(args[args.index("--output")+1])
            self.Image.new("RGB",(16,16),(12,13,14)).save(folder/"source_rf.png")
            return SimpleNamespace(returncode=0)
        proc.side_effect=fake
        init(self.source,self.out,backend="realesrgan",authorized=True,script=script,weights=weights)
        r=run(self.source,self.out,limit=1,authorized=True,script=script,weights=weights)
        self.assertEqual(r["completed"],1)
        weights.write_bytes(b"changed")
        with self.assertRaises(ValueError):run(self.source,self.out,authorized=True,script=script,weights=weights)
