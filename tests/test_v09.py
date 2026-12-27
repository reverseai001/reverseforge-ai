import importlib.util
import tempfile
import unittest
from pathlib import Path
from reverseforge.textureforge import generate,inspect,convert,mipmaps
from reverseforge.evidence import digest_bytes

@unittest.skipUnless(importlib.util.find_spec("PIL"),"Pillow textures extra not installed")
class V09Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        from PIL import Image
        self.Image=Image
    def gen(self,name="material",style="stone",seed=2026):
        return generate(self.root/name,style=style,size=64,seed=seed,authorized=True)
    def test_original_material_and_hashes(self):
        r=self.gen()
        self.assertEqual({f["role"] for f in r["files"]},{"albedo","height","normal","roughness","metallic","ao_approx"})
        for f in r["files"]:
            p=self.root/"material"/f["path"]
            self.assertEqual(digest_bytes(p.read_bytes()),f["sha256"])
            self.assertEqual(inspect(p,authorized=True)["width"],64)
    def test_reproducible_seed_and_variation(self):
        a=self.gen("a");b=self.gen("b");c=self.gen("c",seed=9)
        self.assertEqual(a["files"],b["files"])
        self.assertNotEqual(a["files"][0]["sha256"],c["files"][0]["sha256"])
    def test_styles(self):
        for style in ("wood","metal"):
            self.gen(style,style)
        with self.Image.open(self.root/"metal/metallic.png") as im:self.assertEqual(im.getextrema(),(255,255))
        with self.Image.open(self.root/"wood/metallic.png") as im:self.assertEqual(im.getextrema(),(0,0))
    def test_dds_dxt1_roundtrip(self):
        self.gen()
        r=convert(self.root/"material/albedo.png",self.root/"dds",format="dds",compression="DXT1",authorized=True)
        self.assertEqual(r["output"]["dds_fourcc"],"DXT1")
        self.assertEqual(r["output"]["dds_mip_levels_declared"],1)
        out=convert(self.root/"dds/texture.dds",self.root/"png",format="png",authorized=True)
        self.assertEqual(out["output"]["width"],64)
    def test_alpha_dxt5_and_reject_dxt1(self):
        p=self.root/"rgba.png";self.Image.new("RGBA",(8,8),(1,2,3,100)).save(p)
        with self.assertRaises(ValueError):convert(p,self.root/"bad",format="dds",compression="DXT1",authorized=True)
        r=convert(p,self.root/"rgba",format="dds",compression="DXT5",authorized=True)
        self.assertEqual(r["output"]["dds_fourcc"],"DXT5")
        self.assertTrue(r["output"]["transparent_pixels"])
    def test_normal_flip(self):
        p=self.root/"n.png";self.Image.new("RGB",(4,4),(128,200,255)).save(p)
        convert(p,self.root/"flipped",format="tga",normal_y_flip=True,authorized=True)
        with self.Image.open(self.root/"flipped/texture.tga") as im:self.assertEqual(im.getpixel((0,0)),(128,55,255))
    def test_linear_color_mip(self):
        p=self.root/"c.png";im=self.Image.new("RGB",(2,2));im.putdata([(0,0,0),(255,255,255)]*2);im.save(p)
        r=mipmaps(p,self.root/"mips",semantic="color",authorized=True)
        self.assertEqual([(f["width"],f["height"]) for f in r["files"]],[(2,2),(1,1)])
        with self.Image.open(self.root/"mips/mip-01.png") as im:self.assertEqual(im.getpixel((0,0)),(188,188,188))
    def test_normal_mip_renormalized(self):
        p=self.root/"n.png";self.Image.new("RGB",(4,4),(128,128,230)).save(p)
        r=mipmaps(p,self.root/"mips",semantic="normal",authorized=True)
        self.assertEqual(len(r["files"]),3)
        with self.Image.open(self.root/"mips/mip-02.png") as im:self.assertGreaterEqual(im.getpixel((0,0))[2],254)
    def test_size_and_auth(self):
        with self.assertRaises(ValueError):generate(self.root/"bad",style="stone",size=8192,seed=0,authorized=True)
        with self.assertRaises(ValueError):generate(self.root/"bad",style="stone",size=64,seed=0,authorized=False)
        self.gen()
        with self.assertRaises(FileExistsError):self.gen()
        with self.assertRaises(ValueError):inspect(self.root/"material/albedo.png",authorized=False)
    def test_unsupported_mip(self):
        p=self.root/"x.png";self.Image.new("RGBA",(3,4),(1,2,3,10)).save(p)
        with self.assertRaises(ValueError):mipmaps(p,self.root/"bad",semantic="color",authorized=True)
    def test_package_original_maps(self):
        from reverseforge.releases import package,verify
        import json
        m=self.gen()
        d=json.loads(Path("examples/releases/score-nexus.json").read_text())
        d.update(id="texture-demo",channel="common",title="Original material fixture",game="demonstration",summary="Original maps")
        d["files"]=[{"source":f["path"],"destination":"textures/"+f["path"],"rights":"original","provenance":"Procedural fixture"} for f in m["files"]]
        p=self.root/"release.json";p.write_text(json.dumps(d))
        out=self.root/"release"
        self.assertEqual(package(p,self.root/"material",out,authorized=True)["status"],"draft")
        self.assertEqual(verify(out)["files"],6)
