"""v2.9: enlarging textures. The model is a stand-in with a memory limit; scripts/verify-upscale.py uses the real one."""
import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v19 as v19
from reverseforge import artifacts,capabilities,cli,jobs,projects,tiles,upscale as u,worker
try:
    import numpy as np
    from PIL import Image
except ImportError:np=None

class Fake:
    """Repeats pixels, needs memory for each pixel, and can fail at a chosen step."""
    about={"model":"fake"}
    def __init__(self,scale=2,limit=None,free=None,stop=None):self.scale=scale;self.limit=limit;self.room=free;self.stop=stop;self.calls=[]
    def infer(self,p):
        if self.stop is not None and len(self.calls)>=self.stop:raise KeyboardInterrupt
        self.calls.append(p.shape)
        if self.limit and p.shape[0]*p.shape[1]*p.shape[2]>self.limit:raise tiles.OutOfMemory
        return p.repeat(self.scale,1).repeat(self.scale,2)
    def free(self):return self.room
    def cost(self,side):return side*side*100
    def peak(self):return None

@unittest.skipIf(np is None,"needs Pillow and NumPy")
class Base(v19.Base):
    def noise(self,h,w,c=3):return np.random.default_rng(h*w).integers(0,256,(h,w,c),np.uint8)
    def big(self,a,k):return a.repeat(k,0).repeat(k,1)

class TileTests(Base):
    def join(self,a,b,limit,**kw):return np.concatenate([r for _,_,r in tiles.strips(a,b,limit,**kw)])
    def test_tiles_join_exactly(self):
        for h,w in ((1,1),(7,300),(64,64),(131,97),(200,33)):
            for k in (2,4):
                for edges in ("mirror","wrap"):
                    a=self.noise(h,w)
                    with self.subTest(size=(h,w),k=k,edges=edges):self.assertTrue((self.join(a,Fake(k),tiles.Budget(64,3),edges=edges)==self.big(a,k)).all())
    def test_small_images_use_small_tiles(self):
        f=Fake();self.join(self.noise(20,20),f,tiles.Budget(512,4));self.assertEqual(f.calls,[(1,24+2*tiles.PAD,24+2*tiles.PAD,3)])
    def test_edges_continue(self):
        a=self.noise(5,6);p=tiles.extend(a,9,9,"wrap");self.assertTrue((p[9:14,0:6]==a[:,[3,4,5,0,1,2]]).all());self.assertTrue((tiles.extend(a,2,2,"mirror")[2:7,:2]==a[:,[1,0]]).all())
    def test_out_of_memory_lowers_batch_then_tile(self):
        a=self.noise(300,300);side=lambda t:(t+2*tiles.PAD)**2;b=tiles.Budget(128,4);self.assertTrue((self.join(a,Fake(limit=2*side(64)),b)==self.big(a,2)).all());self.assertEqual(b.events,[{"tile":128,"batch":1},{"tile":96,"batch":1}])  # three tiles, then one
        with self.assertRaisesRegex(ValueError,"smallest tile"):self.join(a,Fake(limit=10),tiles.Budget(64,2))
    def test_finished_strips_stay_after_out_of_memory(self):
        a=self.noise(256,64);f=Fake();b=tiles.Budget(64,1);rows=[]
        for first,end,_ in tiles.strips(a,f,b):
            rows.append((first,end))
            if len(rows)==1:f.limit=(32+2*tiles.PAD)**2
        self.assertEqual(rows[0],(0,64));self.assertEqual(rows[1],(64,96));self.assertEqual(b.tile,32)
    def test_budget_from_free_memory(self):
        g=1<<30;b=tiles.budget(Fake(free=g));self.assertEqual((b.tile,b.batch),(512,16));b=tiles.budget(Fake(free=100*(256+64)**2*10//8+1000));self.assertEqual((b.tile,b.batch),(256,1));self.assertEqual(tiles.budget(Fake(free=1000)).tile,32)
        self.assertEqual(tiles.budget(Fake(free=g),tile=96).tile,96);self.assertLess(tiles.budget(Fake(free=g//10),percent=20).batch,tiles.budget(Fake(free=g//10)).batch);self.assertEqual(tiles.budget(Fake()).state(),{"tile":192,"batch":1,"events":[]})
        for bad in ({"percent":5},{"percent":True},{"tile":100}):
            with self.assertRaises(ValueError):tiles.budget(Fake(),**bad)

class PixelTests(Base):
    def test_model_only_for_colors(self):
        a=Image.fromarray(self.noise(16,16))
        for k in ("normal","normal-xy","data","ui"):
            with self.subTest(k),self.assertRaisesRegex(ValueError,"model"):u.enlarge(a,kind=k,scale=2,model=Fake(),limit=tiles.Budget(64,1))
        for kw in ({"kind":"photo","scale":2},{"kind":"color","scale":3},{"kind":"color","scale":2,"edges":"x"}):
            with self.assertRaises(ValueError):u.enlarge(a,**kw)
        with self.assertRaisesRegex(ValueError,"larger"):u.enlarge(Image.new("RGB",(4096,4)),kind="color",scale=4)
    def test_normals_stay_unit_vectors(self):
        rng=np.random.default_rng(2);v=np.dstack([rng.normal(0,.3,(32,32,2)),np.ones((32,32))]);v/=np.sqrt((v**2).sum(-1,keepdims=True));a=np.rint((v+1)*127.5).astype(np.uint8);a[0,0]=(128,127,128)
        for k in (2,4):
            out,f=u.enlarge(Image.fromarray(a),kind="normal",scale=k);w=np.asarray(out)/127.5-1;self.assertLess(abs(np.sqrt((w**2).sum(-1))-1).max(),0.02);self.assertEqual(f["pixels_without_direction"],1);self.assertLess(f["angle_after_shrinking_degrees"]["mean"],8)
        a[...,2]=0;out,_=u.enlarge(Image.fromarray(a),kind="normal-xy",scale=2);o=np.asarray(out);self.assertEqual(o[...,2].max(),0);w=o[...,:2]/127.5-1;self.assertLess((w**2).sum(-1).max(),1.02)
    def test_channels_of_data_are_independent(self):
        a=np.full((16,16,4),(10,200,90,128),np.uint8);a[4:8,4:8,1]=0;o=np.asarray(u.enlarge(Image.fromarray(a),kind="data",scale=2)[0]);self.assertEqual({tuple(x) for x in o[...,[0,2,3]].reshape(-1,3)},{(10,90,128)});self.assertGreater(np.ptp(o[...,1]),150)
    def test_cutout_keeps_area_and_has_no_dark_border(self):
        y,x=np.mgrid[:64,:64];hole=((x%16-8)**2+(y%16-8)**2)<30;a=np.zeros((64,64,4),np.uint8);a[~hole]=(40,180,60,255)
        out,f=u.enlarge(Image.fromarray(a),kind="cutout",scale=4);o=np.asarray(out);self.assertAlmostEqual(f["covered_area"]["before"],f["covered_area"]["after"],delta=0.01);self.assertLess(abs(o[o[...,3]>0][:,:3].astype(int)-(40,180,60)).max(),3)
    def test_color_alpha_and_seamless_edges(self):
        a=self.noise(32,32,4);o=np.asarray(u.enlarge(Image.fromarray(a),kind="color",scale=2,model=Fake(),limit=tiles.Budget(64,1))[0]);self.assertTrue((o[...,:3]==self.big(a[...,:3],2)).all());self.assertGreater(np.ptp(o[...,3]),200)
        x=np.arange(32);s=np.rint(127+100*np.sin(2*np.pi*x/32)).astype(np.uint8);a=np.repeat(np.tile(s,(32,1))[...,None],3,2);gap=lambda e:abs(int((r:=np.asarray(u.enlarge(Image.fromarray(a),kind="data",scale=4,edges=e)[0]))[8,0,0])-int(r[8,-1,0]));self.assertLess(gap("wrap"),gap("mirror"))
    def test_tones_of_the_source_come_back(self):
        class Colorful(Fake):
            def infer(self,p):return np.clip(super().infer(p).astype(int)+(40,-30,20),0,255).astype(np.uint8)
        a=np.full((37,50,3),(100,120,90),np.uint8);a[10:12]=30;go=lambda **kw:u.enlarge(Image.fromarray(a),kind="color",scale=2,model=Colorful(),limit=tiles.Budget(64,1),**kw)
        o,f=go();self.assertLess(f["mean_difference_after_shrinking"],1);self.assertGreater(f["before_tones"],20);self.assertGreater(abs(np.asarray(o)[21].astype(int)-np.asarray(o)[60]).min(),50);o,f=go(tones="model");self.assertNotIn("before_tones",f);self.assertEqual(tuple(np.asarray(o)[60,60]),(140,90,110))
    def test_interrupted_image_continues(self):
        a=self.noise(256,64);im=Image.fromarray(a);parts=self.root/"parts";limit=tiles.Budget(64,1);go=lambda f:u.enlarge(im,kind="color",scale=2,model=f,limit=limit,parts=parts)[0]
        with self.assertRaises(KeyboardInterrupt):go(Fake(stop=2))
        self.assertEqual(len(list(parts.glob("*.npy"))),2);f=Fake();self.assertTrue((np.asarray(go(f))==self.big(a,2)).all());self.assertEqual(len(f.calls),2)
        # A damaged strip and everything after it is calculated again.
        p=sorted(parts.glob("*.npy"))[1];p.write_bytes(p.read_bytes()[:200]);f=Fake();self.assertTrue((np.asarray(go(f))==self.big(a,2)).all());self.assertEqual(len(f.calls),3)

class CheckScriptTests(unittest.TestCase):
    def test_the_check_lowers_the_limit_until_memory_runs_out(self):
        """A card with 12 GiB, of which 0.125 are taken. The real one needed less than the first limit, and the check stopped there."""
        import importlib.util
        spec=importlib.util.spec_from_file_location("verify_upscale",Path(__file__).parents[1]/"scripts/verify-upscale.py");m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        class Cuda:
            share=1
            def empty_cache(self):pass
            def memory_reserved(self):return 2**27
            def mem_get_info(self):return 0,12*2**30
            def set_per_process_memory_fraction(self,f):self.share=f
        for need in (2,.8,.3):
            c=Cuda()
            def run(limit):
                while c.share*12-.125<need*(limit.tile/512)**2*limit.batch/4:limit.lower(limit.tile,limit.batch)
                return True
            limit,room=m.recover(c,run);self.assertTrue(limit.events);self.assertLess(room,need);self.assertEqual(c.share,1)
        with self.assertRaisesRegex(AssertionError,"recovery stays untested"):m.recover(c:=Cuda(),lambda limit:True)  # never reached: still a failure
        self.assertEqual(c.share,1)
        with self.assertRaises(AssertionError):m.recover(c:=Cuda(),lambda limit:limit.lower(limit.tile,limit.batch))  # reached, but no whole image
        self.assertEqual(c.share,1)

class SuggestTests(Base):
    def test_suggestions(self):
        d=self.root/"t";d.mkdir();n=np.full((8,8,3),(128,128,255),np.uint8);xy=n.copy();xy[...,2]=0;c=self.noise(8,8);cut=np.dstack([c,np.where(c[...,0]>99,255,0).astype(np.uint8)]);soft=np.dstack([c,c[...,1]])
        want={"rock_n.png":(n,"normal"),"RockNormal.png":(xy,"normal-xy"),"brick_normal.png":(c,None),"brick_albedo.png":(c,"color"),"leaf_diffuse.png":(cut,"cutout"),"glass_d.png":(soft,"color"),"wall_roughness.png":(c,"data"),"stuff.png":(c,None),"mystery.png":(n,None),"ui_color.png":(c,None),"d_thing.png":(c,None)}
        for k,(a,_) in want.items():Image.fromarray(a).save(d/k)
        (d/"broken_d.png").write_bytes(b"x");r=u.classify(d,authorized=True);self.assertEqual({f["path"]:f["class"] for f in r["files"]},{**{k:v[1] for k,v in want.items()},"broken_d.png":None});self.assertEqual(r["undecided"],6)
        with self.assertRaises(ValueError):u.classify(d,authorized=False)

class ModelTests(Base):
    def test_only_the_pinned_file_is_loaded(self):
        with patch.dict(os.environ,{"REVERSEFORGE_MODELS":str(self.root)}):
            self.assertEqual(u.found(),[]);self.assertRaisesRegex(ValueError,"--download",u.weights,"x2plus")
            with (self.root/u.MODELS["x2plus"]["file"]).open("wb") as f:f.truncate(u.MODELS["x2plus"]["size"])
            self.assertEqual(u.found(),["x2plus"]);self.assertIn("x2plus",capabilities.discover()["tools"]);self.assertRaisesRegex(ValueError,"SHA-256",u.weights,"x2plus")
    def test_download_is_checked(self):
        class R(io.BytesIO):
            def geturl(self):return "https://x"
        with patch.dict(os.environ,{"REVERSEFORGE_MODELS":str(self.root/"m")}),patch("urllib.request.urlopen",return_value=R(b"other")):
            with self.assertRaisesRegex(ValueError,"SHA-256"):u.download(authorized=True)
            self.assertEqual(list((self.root/"m").iterdir()),[]);self.assertRaises(ValueError,u.download,authorized=False)
    def test_same_pins_as_the_older_runner(self):self.assertIn(u.MODELS["x2plus"]["sha256"],(Path(__file__).parents[1]/"scripts/realesrgan-x2.py").read_text())

class JobTests(Base):
    def setUp(self):
        super().setUp();self.p=self.root/"p";projects.init(self.p,"demo","Demo",authorized=True);self.ids=[]
        for i in range(3):Image.fromarray(self.noise(80,64+i)).save(self.p/f"inputs/{i}.png");self.ids.append(artifacts.add(self.p,f"inputs/{i}.png",authorized=True,origin="made for this test")["id"])
    def spec(self,limits=None,**params):return jobs.describe(self.p,"texture-upscale",self.ids,params={"class":"color",**params},mode="local",limits=limits)
    def test_parameters(self):
        self.assertEqual(self.spec()["needs"]["packages"],["pillow","numpy"]);s=self.spec(backend="realesrgan",scale=4,device="gpu");self.assertEqual(s["needs"]["tools"],["x4plus"]);self.assertGreater(s["needs"]["vram_bytes"],0);s=self.spec(backend="realesrgan",model="x2plus");self.assertEqual((s["needs"]["vram_bytes"],s["needs"]["tools"]),(0,["x2plus"]))
        for bad in ({"class":"x"},{"class":None},{"scale":3},{"scale":True},{"class":"normal","backend":"realesrgan"},{"precision":"fp16"},{"tile":100},{"tile":False},{"memory_percent":99},{"weights":"x"},{"scale":4,"model":"x2plus"}):
            with self.subTest(bad),self.assertRaises(ValueError):self.spec(**bad)
    def test_libraries_load_while_a_thread_waits_for_input(self):
        """On Windows, NumPy hung here as long as the thread read from descriptor 0."""
        code="import os,threading,time\nfrom reverseforge.stdio import take_input\nfd=take_input();threading.Thread(target=lambda:os.read(fd,1),daemon=True).start();time.sleep(.3)\nimport numpy;print(int((numpy.ones((9,9))@numpy.ones((9,9)))[0,0]),flush=True);os._exit(0)"
        p=subprocess.Popen([sys.executable,"-c",code],cwd=Path(__file__).parents[1],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        try:p.wait(60);self.assertEqual(p.stdout.read().strip(),b"9")  # standard input stays open on purpose
        finally:p.kill();p.wait();p.stdin.close();p.stdout.close()
    def test_real_job_process(self):
        s=self.spec(scale=4,limits={"seconds":120});q=jobs.Queue(self.p);q.submit(s);r=worker.work(self.p,location="local",authorized=True,keep_free=0,log=lambda _:None);self.assertEqual(r["status"],"ok",q.show(s["job_id"]));out=self.p/"runs/jobs"/s["job_id"]/"out";self.assertEqual({x.name for x in out.iterdir()},set(self.ids))
        r=json.loads((out/self.ids[0]/"receipt.json").read_text());self.assertEqual((r["output"]["width"],r["output"]["height"],r["backend"]),(256,320,"lanczos"))
    def context(self,spec):
        base=self.root/"job";base.mkdir(exist_ok=True);return worker.Context(self.p,base,spec)
    def test_continues_with_strip_and_lowered_memory(self):
        s=self.spec(backend="realesrgan");first=Fake(limit=(64+2*tiles.PAD)**2,free=1<<30,stop=9)
        with contextlib.redirect_stdout(io.StringIO()):
            with patch.object(u,"Model",return_value=first),self.assertRaises(KeyboardInterrupt):worker.Upscale.run(self.context(s))
            second=Fake(limit=first.limit,free=1<<30);c=self.context(s);self.assertEqual(c.checkpoint["tile"],64)
            with patch.object(u,"Model",return_value=second):worker.Upscale.run(c)
        self.assertEqual(sorted(x.name for x in c.work.iterdir()),["out"])
        for i,n in enumerate(self.ids):self.assertTrue((np.asarray(Image.open(io.BytesIO((c.out/n/"image.png").read_bytes())))==self.big(self.noise(80,64+i),2)).all())
        self.assertLess(len(second.calls),len(first.calls)+3)

class CommandTests(Base):
    def test_commands(self):
        Image.fromarray(self.noise(16,16)).save(self.root/"a_d.png");out=io.StringIO()
        with contextlib.redirect_stdout(out):self.assertEqual(cli.main(["texture-upscale",str(self.root/"a_d.png"),"--out",str(self.root/"o"),"--class","color","--scale","4","--authorized"]),0);cli.main(["texture-models"])
        self.assertEqual(Image.open(io.BytesIO((self.root/"o/image.png").read_bytes())).size,(64,64))
        for bad in (["--class","color"],["--class","bad","--authorized"],["--class","color","--authorized","--out",str(self.root/"o")]):
            with contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):cli.main(["texture-upscale",str(self.root/"a_d.png"),"--out",str(self.root/"n"),*bad])
if __name__=="__main__":unittest.main()
