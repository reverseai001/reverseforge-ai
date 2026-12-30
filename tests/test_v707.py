"""What the results of a texture folder kept of the original, and the memory of one method after another. The files are made for the test."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from reverseforge import projects,texture_runs as m,texture_sets as sets,usage
from tests.test_v510 import noise,np

class HeldTests(unittest.TestCase):
    def test_the_most_memory_of_a_block_is_seen(self):
        if usage.now() is None:self.skipTest("this system does not tell")
        with usage.Held() as a:pass
        with usage.Held() as b:x=bytearray(64*1024*1024);x[::4096]=b"x"*len(x[::4096])
        self.assertGreater(b.most,a.most+48*1024*1024)
    def test_a_system_that_does_not_tell_gives_none(self):
        with patch.object(usage,"now",return_value=None),usage.Held() as a:pass
        self.assertIsNone(a.most)
    def test_the_card_is_counted_anew_and_the_job_still_tells_the_most(self):
        calls=[];peak=[9000];c=SimpleNamespace(max_memory_reserved=lambda:peak[0],empty_cache=lambda:calls.append("empty"),reset_peak_memory_stats=lambda:peak.__setitem__(0,100),is_initialized=lambda:True);torch=SimpleNamespace(cuda=c)
        with patch.object(usage,"_most",0),patch.dict("sys.modules",{"torch":torch}):usage.card_again(torch);self.assertEqual((["empty"],100),(calls,peak[0]));self.assertEqual(9000,usage.own()["gpu_memory_peak_bytes"])

@unittest.skipIf(np is None,"needs Pillow and numpy")
class KeptTests(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.root=Path(t.name).resolve()/"p";self.folder=Path(t.name).resolve()/"f";projects.init(self.root,"alvo","Alvo",authorized=True)
    def test_normals_masks_and_alpha_are_measured_by_kind(self):
        from PIL import Image
        f=self.folder;noise(f/"a_albedo.png",1,(32,32));r=np.random.default_rng(3);y,x=np.mgrid[0:32,0:32]/32;v=np.dstack([.4*np.sin(6*x),.4*np.cos(6*y),np.ones((32,32))]);v/=np.sqrt((v**2).sum(-1,keepdims=True));Image.fromarray(np.rint((v+1)*127.5).astype(np.uint8)).save(f/"a_n.png")
        Image.fromarray(np.dstack([np.rint(255*x),np.rint(255*y),np.full((32,32),40)]).astype(np.uint8)).save(f/"a_orm.png")
        leaf=r.integers(0,255,(32,32,4),np.uint8);leaf[...,3]=np.where((x-.5)**2+(y-.5)**2<.1,255,0);Image.fromarray(leaf).save(f/"folha_albedo.png");soft=leaf.copy();soft[...,3]=np.rint(255*x);Image.fromarray(soft).save(f/"vidro_albedo.png")
        i=sets.add(self.root,f,authorized=True)["id"];sets.scan(self.root,i,authorized=True);sets.settle(self.root,i,method="classic");self.assertEqual([],m.state(self.root,i)["kept"])
        m.begin(self.root,i,authorized=True,device="cpu",ai=False);from reverseforge import worker
        worker.work(self.root,location="local",authorized=True,max_jobs=2,keep_free=1);k={x["class"]:x for x in m.state(self.root,i)["kept"]};self.assertEqual({"color","cutout","data","normal"},set(k))
        self.assertLess(k["normal"]["angle_degrees"]["mean"],3);self.assertGreaterEqual(k["normal"]["angle_degrees"]["max"],k["normal"]["angle_degrees"]["mean"]);self.assertIsNone(k["normal"]["value"])
        self.assertLess(k["data"]["value"]["max"],3);self.assertLess(k["cutout"]["area_points"]["max"],3);self.assertEqual(2,k["color"]["textures"]);self.assertLess(k["color"]["alpha"]["max"],3);self.assertIsNone(k["data"]["alpha"])
        one=next(x for x in m.pairs(self.root,i)["results"] if x["class"]=="normal");self.assertEqual(k["normal"]["angle_degrees"],one["kept"]["angle_degrees"])
    def test_a_compressed_result_tells_its_loss_apart(self):
        row={"class":"normal-xy","measured":{},"dds":{"measured":{"mean_error":2.5,"angle_degrees":{"mean":1.25,"p99":4}}}};a,b=m.kept([row,{"class":"data","measured":{"mean_difference_after_shrinking":.5},"dds":{"measured":{"mean_error":2.5}}}]);self.assertEqual("data",a["class"]);self.assertEqual({"mean":2.5,"max":2.5},a["dds"]);self.assertIsNone(a["dds_angle_degrees"]);self.assertEqual("normal",b["class"]);self.assertEqual({"mean":1.25,"max":1.25},b["dds_angle_degrees"]);self.assertIsNone(b["dds"]);self.assertIsNone(b["angle_degrees"])

if __name__=="__main__":unittest.main()
