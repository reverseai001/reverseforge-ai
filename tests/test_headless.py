"""The engine without a window: who made each texture is told the same everywhere, a stopped batch loses nothing, and the computer is asked by trying it. The model here is a stand-in; real ones are run by scripts/verify-engine.py."""
import hashlib,json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge import dds,doctor,jobs,modpacks,needs,projects,texture_runs as runs,texture_sets as sets,tiles,upscale,worker
from tests.test_v510 import flat,noise,np
from tests.test_texture_studio import Base,Net
if np is not None:from PIL import Image
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()

def fake(made):
    class Fake(Net):
        """Writes down what it was asked to load, as the real one says it."""
        def __init__(self,name,scale,device="cpu",**k):super().__init__(scale);made.append(name);self.about={"id":name,"model":upscale.MODELS[name]["name"],"device":"cpu","precision":"fp32","weights_sha256":upscale.MODELS[name]["sha256"]};self.backend=upscale.backend_of(name)
        def free(self):return None
        def peak(self):return None
    return Fake

@unittest.skipIf(np is None,"needs Pillow and numpy")
class Work(Base):
    def setUp(self):
        super().setUp();self.game=self.four();self.ident=sets.add(self.root,self.game,authorized=True)["id"];sets.scan(self.root,self.ident,authorized=True)
        from reverseforge import texture_kinds
        texture_kinds.sort(self.root,self.ident);p=patch("reverseforge.upscale.found",return_value=["ultrasharp-v2","pbrify-v4","pbrify-span-v4","realistic-rescaler"]);p.start();self.addCleanup(p.stop);self.loaded=[]
    def start(self,**k):return runs.begin(self.root,self.ident,authorized=True,device="cpu",ai=True,**k)["jobs"][0]
    def context(self,j):
        base=jobs.folder(self.root,j);base.mkdir(parents=True,exist_ok=True);return worker.Context(self.root,base,jobs.Queue(self.root).show(j)["spec"])
    def publish(self,j,log=""):
        base=jobs.folder(self.root,j);done=self.root/"runs/jobs"/j;done.parent.mkdir(parents=True,exist_ok=True);(base/"work").rename(done);(base/"log.txt").write_text(log,encoding="utf-8");jobs.Queue(self.root).cancel(j);return done/"out"
    def make(self,j):
        import contextlib,io
        out=io.StringIO()
        with patch.object(upscale,"Model",fake(self.loaded)),patch.object(tiles,"budget",lambda *a,**k:tiles.Budget(64,1)),contextlib.redirect_stdout(out):runs.run(self.context(j))
        return out.getvalue()
    def test_every_record_names_the_same_models(self):
        j=self.start();about=next(r for r in jobs.Queue(self.root).list() if r["job_id"]==j)["about"];log=self.make(j);out=self.publish(j,log);rows=runs.results(self.root,j);used={r["model"] for r in rows if r["model"]}
        self.assertGreater(len(used),1,"the profile of the owner takes another model for another material");self.assertTrue(about["ai"]);self.assertEqual(used,set(about["models"]));s=json.loads((out/"summary.json").read_text());self.assertEqual(used,{x["model"] for x in s["made_by"]});self.assertEqual(len(rows),sum(x["textures"] for x in s["made_by"]))
        for r in rows:
            self.assertIn(upscale.MODELS[r["model"]]["name"],r["made_by"]);self.assertIn(f"{r['path']} {r['width']} x {r['height']}, {upscale.MODELS[r['model']]['name']}, cpu",log)
        a=runs.audit(self.root,self.ident);self.assertTrue(a["ok"],a);self.assertEqual(0,a["made_twice"])
    def test_a_record_that_tells_something_else_is_found(self):
        j=self.start();out=self.publish(j,self.make(j));p=out/"files"/runs.results(self.root,j)[0]["to"][0];p.write_bytes(p.read_bytes()+b"x");s=out/"summary.json";d=json.loads(s.read_text());d["made_by"]=d["made_by"][:1];s.write_text(json.dumps(d))
        a=runs.audit(self.root,self.ident);self.assertFalse(a["ok"]);self.assertEqual({"the file was changed","the summary names other models"},{x["what"] for x in a["jobs"][0]["problems"]})
        rows=(out/runs.ROWS).read_text().splitlines();r=json.loads(rows[0]);r["model"]="x4plus";(out/runs.ROWS).write_text("\n".join([json.dumps(r),*rows[1:]])+"\n");self.assertIn("not what the plan asked",{x["what"] for x in runs.audit(self.root,self.ident)["jobs"][0]["problems"]})
    def test_a_calculation_is_never_called_by_the_name_of_another(self):
        self.assertEqual("calculation without AI: bicubic, each channel",upscale.maker({"backend":"lanczos","class":"data","scale":2})["name"]);self.assertIn("vectors",upscale.maker({"backend":"lanczos","class":"normal","scale":2})["name"]);self.assertIsNone(upscale.maker({"backend":"lanczos","class":"color","scale":1})["model"])
        self.assertEqual("x4plus",upscale.maker({"backend":"realesrgan","class":"color","scale":2})["model"]);self.assertEqual({"ai":False},jobs._nets({"backend":"lanczos","model":"x4plus"}));self.assertEqual({},jobs._nets({"deepen":"no"}));self.assertEqual({"ai":True,"models":["x4plus"]},jobs._nets({"backend":"realesrgan"}))
    def test_a_batch_with_models_that_is_cut_goes_on_and_touches_nothing_that_is_ready(self):
        j=self.start();whole=upscale.enlarge_file;calls=[]
        def cut(src,*a,**k):
            if len(calls)==2:raise KeyboardInterrupt  # the computer went off inside the third texture
            calls.append(Path(src).name);return whole(src,*a,**k)
        with patch.object(upscale,"enlarge_file",cut),self.assertRaises(KeyboardInterrupt):self.make(j)
        base=jobs.folder(self.root,j);files=sorted((base/"work/out/files").rglob("*.png"));self.assertEqual(2,len(files));was={p:(sha(p),p.stat().st_mtime_ns) for p in files};calls.clear()
        with patch.object(upscale,"enlarge_file",lambda src,*a,**k:(calls.append(Path(src).name),whole(src,*a,**k))[1]):self.make(j)
        n=len(runs._lines(base/"work/out"/runs.ROWS));self.assertEqual(n-2,len(calls));self.assertEqual(was,{p:(sha(p),p.stat().st_mtime_ns) for p in files});self.assertEqual(n,sum(x["textures"] for x in json.loads((base/"work/out/summary.json").read_text())["made_by"]))
        self.publish(j)
        with self.assertRaisesRegex(ValueError,"is ready"):self.start()
        k=self.start(scale=4);self.assertEqual(n,len(json.loads((self.root/jobs.Queue(self.root).show(k)["spec"]["inputs"][0]["path"]).read_text())["files"]),"the other size is other work, and the finished one stays")
    def test_a_pack_says_calculation_where_no_model_was(self):
        m=modpacks._models([{"row":{"backend":"lanczos","class":"data","scale":2}},{"row":{"backend":"model","model":"pbrify-v4"}}]);self.assertEqual(["Calculation without AI","PBRify Upscaler V4"],[x["name"] for x in m.values()])

@unittest.skipIf(np is None,"needs Pillow and numpy")
class Words(Base):
    """What the person corrects teaches words of names, in the same game only, and a word that fits two things teaches nothing."""
    def take(self,name,files,game="ffxii"):
        from reverseforge import texture_kinds as k
        f=self.base/name
        for i,n in enumerate(files):noise(f/f"{n}_albedo.png",sum(map(ord,n))+i,(16,16))
        i=sets.add(self.root,f,authorized=True)["id"];sets.scan(self.root,i,authorized=True);k.sort(self.root,i,game=game);return i
    def said(self,i):
        from reverseforge import texture_kinds as k
        return {Path(r["path"]).stem.removesuffix("_albedo"):(r["object"]["value"],r["object"]["by"]) for r in k.listed(self.root,i)["files"]}
    def test_two_things_with_one_word_are_a_hint_for_the_third(self):
        from reverseforge import texture_kinds as k
        i=self.take("a",["zorblat_one","zorblat_two","zorblat_three","quimble_four"]);self.assertEqual({None},{v for v,_ in self.said(i).values()})
        k.correct(self.root,i,{"object":"weapons"},paths=["zorblat_one_albedo.png"]);self.assertIsNone(self.said(i)["zorblat_three"][0],"one is not enough")
        k.correct(self.root,i,{"object":"weapons"},paths=["zorblat_two_albedo.png"]);self.assertEqual(("weapons","same-word"),self.said(i)["zorblat_three"]);self.assertIsNone(self.said(i)["quimble_four"][0])
        j=self.take("b",["zorblat_nine"]);self.assertEqual(("weapons","same-word"),self.said(j)["zorblat_nine"],"also in the next folder of this game");self.assertIsNone(self.said(self.take("c",["zorblat_ten"],"skyrim"))["zorblat_ten"][0],"and in no other game")
        k.correct(self.root,i,{"object":"auto"},paths=["zorblat_one_albedo.png"]);self.assertIsNone(self.said(i)["zorblat_three"][0],"taken back")
    def test_one_that_is_something_else_takes_the_word_away(self):
        from reverseforge import texture_kinds as k
        i=self.take("a",["old_alpha","old_beta","old_gamma","old_house"]);k.correct(self.root,i,{"object":"weapons"},paths=["old_alpha_albedo.png","old_beta_albedo.png"]);v=self.said(i);self.assertEqual("architecture",v["old_house"][0]);self.assertIsNone(v["old_gamma"][0])

@unittest.skipIf(np is None,"needs Pillow and numpy")
class Blocks(unittest.TestCase):
    def off(self,g):
        h,w=g.shape;o=np.asarray(Image.frombytes("L",(w,h),dds._values(g).tobytes(),"bcn",4)).astype(int);return float(abs(o-g).mean())
    def best(self,g):
        b=g.reshape(g.shape[0]//4,4,-1,4).transpose(0,2,1,3).reshape(-1,16).astype(float);lo,hi=b.min(1,keepdims=True),b.max(1,keepdims=True);return float(abs(b[:,:,None]-(lo+(hi-lo)*np.arange(8)/7)[:,None,:]).min(2).mean())
    def test_one_channel_is_as_near_as_the_format_lets_it(self):
        """Read by Pillow, which did not write it. Its own writer was three to five times farther away."""
        r=np.random.default_rng(1);y,x=np.mgrid[:64,:64]
        for name,g in (("noise",r.integers(0,256,(64,64))),("slope",x*4+y//8),("bricks",doctor._picture()[...,0])):
            with self.subTest(name):g=np.clip(g,0,255).astype(np.uint8);self.assertLess(self.off(g),self.best(g)*1.1+.1)
    def test_ends_and_flat_blocks_are_exact(self):
        for g in (np.full((8,8),77),np.tile([0,255],(8,4)),np.zeros((8,8)),np.full((8,8),255),np.tile([0,120,120,255],(8,2))):self.assertEqual(0,self.off(g.astype(np.uint8)))
        a=np.full((4,4),100);a[0]=0;a[1]=[90,95,105,110];self.assertLess(self.off(a.astype(np.uint8)),1.5,"a hole beside near values does not spread the steps over everything")
    def test_strips_of_a_large_picture_meet(self):
        g=np.random.default_rng(2).integers(0,256,(64,16),np.uint8);self.assertEqual(dds._values(g).tolist(),dds._values(g,rows=3).tolist())

class Doctor(unittest.TestCase):
    def home(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);h=Path(t.name).resolve()/"rf";p=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(h),"REVERSEFORGE_MODELS":str(h/"models")});p.start();self.addCleanup(p.stop);return h
    def env(self,folder,**packages):
        subprocess.run([sys.executable,"-m","venv","--without-pip",str(folder)],check=True,stdin=subprocess.DEVNULL);site=needs._site(folder)
        for n,v in packages.items():self.record(site,n,v)
        return folder
    def record(self,site,n,v):d=site/f"{n}-{v}.dist-info";d.mkdir(parents=True);(d/"METADATA").write_text(f"Metadata-Version: 2.1\nName: {n}\nVersion: {v}\n")
    def test_the_worker_gets_only_what_it_lacks(self):
        h=self.home();w=self.env(h/"venv",pillow="12.0.0",numpy="2.2.6",capstone="5.0.9",torch="2.9.1+cu128",spandrel="0.4.1");other=self.env(h.parent/"lab",etcpak="0.9.15",pillow="12.0.0");d=doctor.align(also=[other]);self.assertEqual(["etcpak==0.9.15"],d["add"]);self.assertEqual("missing",d["status"])
        lab=next(r for r in d["environments"] if not r["worker"]);self.assertEqual(["etcpak"],lab["has_what_the_worker_lacks"]);self.assertEqual({"here":"12.0.0","tested":"13.0.0"},d["environments"][0]["other_version"]["pillow"])
        with self.assertRaisesRegex(ValueError,"authorization"):doctor.align(approve=d["code"])
        with self.assertRaisesRegex(ValueError,"not approved"):doctor.align(approve="no",authorized=True)
        asked=[];site=needs._site(w)
        def pip(python,args):
            asked.append(args)
            if args[0]=="install":self.record(site,"etcpak","0.9.15")
            else:
                import shutil
                shutil.rmtree(site/"etcpak-0.9.15.dist-info")
        good={"formats":[{"format":"bc7","encoder":"etcpak","ok":True}],"models":[]}
        with patch.object(doctor,"_pip",pip),patch.object(doctor,"ask",return_value={"formats":[{"format":"bc7","ok":False,"why":"broken"}],"models":[]}),self.assertRaisesRegex(ValueError,"Nothing stays added"):doctor.align(approve=d["code"],authorized=True)
        self.assertEqual("uninstall",asked[-1][0]);self.assertNotIn("etcpak",needs.versions(w))
        with patch.object(doctor,"_pip",pip),patch.object(doctor,"ask",return_value=good):r=doctor.align(approve=d["code"],authorized=True)
        self.assertEqual({"etcpak":"0.9.15"},r["added"]);self.assertEqual(["--no-deps","--only-binary=:all:"],asked[-1][1:3]);self.assertEqual("aligned",doctor.align()["status"]);self.assertEqual("12.0.0",needs.versions(w)["pillow"],"another version is told and not replaced")
    def test_without_an_environment_nothing_is_changed(self):
        self.home()
        with self.assertRaisesRegex(ValueError,"no environment"):doctor.align()
    @unittest.skipIf(np is None,"needs Pillow and numpy")
    def test_the_answer_says_what_is_wrong_and_what_repairs_it(self):
        self.home();d=doctor.diagnose(device="cpu");self.assertFalse(d["ready"]);self.assertEqual(4,sum(p["what"]=="model" for p in d["problems"]));self.assertEqual({"rgba8","bc1","bc3","bc4","bc5"},{r["format"] for r in d["formats"] if r["ok"]}-{"bc7"});self.assertNotIn(str(Path.home())+os.sep,json.dumps(d["environments"]));take={r["work"]:r["ok"] for r in d["worker"]["takes"]};self.assertTrue(take["calculation"]);self.assertFalse(any(v for k,v in take.items() if "card" in k and not d["cards"]))
        with self.assertRaisesRegex(ValueError,"Unknown model"):doctor.diagnose(infer=["nobody"])
if __name__=="__main__":unittest.main()
