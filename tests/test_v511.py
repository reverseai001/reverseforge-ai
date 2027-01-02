"""The plan of a texture folder carried out by the real queue, worker and job process, with the classic method. The model itself is checked by scripts/verify-upscale.py."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from reverseforge import artifacts,filecare,flow,jobs,projects,texture_runs as m,texture_sets as sets,worker
from tests.test_v510 import flat,noise,np
if np is not None:from PIL import Image

@unittest.skipIf(np is None,"needs Pillow and numpy")
class RunTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);base=self.base=Path(t.name).resolve();self.root=base/"p";projects.init(self.root,"alvo","Alvo",authorized=True);f=self.folder=base/"texturas"
        for i in range(6):noise(f/f"casa/parede{i}_albedo.png",i,(16+8*i,16))
        noise(f/"casa/igual_albedo.png",0,(16,16));flat(f/"casa/parede0_n.png",(128,128,255));flat(f/"parede0_orm.png",(10,200,30));noise(f/"parede0_orm.tga",50);self.ident=sets.add(self.root,f,authorized=True)["id"];sets.scan(self.root,self.ident,authorized=True);self.before=self.files(f)
    def files(self,d):return {p.relative_to(d).as_posix():p.read_bytes() for p in Path(d).rglob("*") if p.is_file()}
    def begin(self,**kw):return m.begin(self.root,self.ident,authorized=True,**{"device":"cpu","ai":False,**kw})
    def classic(self,**kw):sets.settle(self.root,self.ident,method="classic",**kw)
    def work(self):return worker.work(self.root,location="local",authorized=True,max_jobs=5,keep_free=1)
    def out(self,job):return self.root/"runs/jobs"/job/"out"
    def test_a_sample_first_and_then_only_the_rest(self):
        self.classic();s=m.state(self.root,self.ident);self.assertEqual((9,0,9),(s["wanted"],s["ready"],s["missing"]));self.assertEqual((0,9),(s["time"]["measured"],s["time"]["without"]))
        a=self.begin(sample=True);self.assertEqual(6,a["files"],"up to three of colors, one normal map, two of data")
        with self.assertRaisesRegex(ValueError,"already has work"):self.begin()
        self.work();s=m.state(self.root,self.ident);self.assertEqual((6,3,False,False),(s["ready"],s["missing"],s["busy"],s["paused"]));self.assertEqual(0,s["time"]["without"]);self.assertGreater(s["time"]["high_seconds"],s["time"]["low_seconds"])
        b=self.begin();self.assertEqual(3,b["files"]);self.work();s=m.state(self.root,self.ident);self.assertEqual((9,0),(s["ready"],s["missing"]))
        with self.assertRaisesRegex(ValueError,"is ready"):self.begin()
        p=m.pairs(self.root,self.ident);self.assertEqual(9,p["total"]);r=next(x for x in p["results"] if x["path"]=="casa/parede5_albedo.png");self.assertEqual((112,32),(r["width"],r["height"]))
        with Image.open(self.out(r["job"])/"files"/r["output"]) as im:self.assertEqual((112,32),im.size)
        self.assertTrue(any(x["path"].endswith(".png") for x in filecare.outputs(self.root,r["job"])))
        d=self.base/"fora";d.mkdir();e=m.export(self.root,self.ident,d,authorized=True);got=self.files(e["folder"]);self.assertEqual(10,e["files"]);self.assertEqual(got["casa/igual_albedo.png"],got["casa/parede0_albedo.png"]);self.assertIn("parede0_orm.tga.png",got);self.assertNotEqual(got["parede0_orm.png"],got["parede0_orm.tga.png"]);self.assertNotEqual(e["folder"],m.export(self.root,self.ident,d,authorized=True)["folder"])
        self.assertEqual(self.before,self.files(self.folder))
        for bad in (self.folder,self.root,self.base/"nada"):
            with self.assertRaises(ValueError):m.export(self.root,self.ident,bad,authorized=True)
    def test_one_bad_texture_does_not_stop_the_others_and_is_tried_again(self):
        self.classic();p=self.folder/"casa/parede1_albedo.png";raw=p.read_bytes();p.write_bytes(b"other");self.begin();self.work();s=m.state(self.root,self.ident);self.assertEqual((8,1,1),(s["ready"],s["missing"],s["failed_count"]));self.assertEqual("casa/parede1_albedo.png",s["failed"][0]["path"]);self.assertIn("changed",s["failed"][0]["problem"])
        p.write_bytes(raw);self.assertEqual(1,self.begin()["files"]);self.work();self.assertEqual(0,m.state(self.root,self.ident)["missing"])
    def test_dds_with_the_rules_of_each_kind(self):
        self.classic(format="dds");
        try:import etcpak  # noqa: F401
        except ImportError:sets.settle(self.root,self.ident,off=["color","data"])
        j=self.begin()["jobs"][0];self.work();rows=m.results(self.root,j);self.assertFalse([r for r in rows if r.get("problem")]);n=next(r for r in rows if r["class"]=="normal");self.assertEqual("bc5",n["format"]);self.assertIn("angle_degrees",n["dds"]["measured"])
    def test_a_pause_and_a_cut_go_on_at_the_next_texture(self):
        self.classic();j=self.begin()["jobs"][0];self.assertEqual(["cancelled"],m.pause(self.root,self.ident)["states"]);self.assertTrue(m.state(self.root,self.ident)["paused"]);self.assertEqual(["queued"],m.go_on(self.root,self.ident)["states"])
        spec=jobs.Queue(self.root).show(j)["spec"];base=jobs.folder(self.root,j);base.mkdir(parents=True);ctx=worker.Context(self.root,base,spec);from reverseforge import upscale as u;calls=[];whole=u.enlarge_file
        def cut(src,*a,**kw):
            calls.append(Path(src).name)
            if len(calls)>4:raise KeyboardInterrupt  # the computer was switched off
            return whole(src,*a,**kw)
        with patch.object(m,"_crowd",return_value=1),patch.object(u,"enlarge_file",cut),self.assertRaises(KeyboardInterrupt):m.run(ctx)
        self.assertEqual(4,json.loads((base/"checkpoint.json").read_text())["done"])
        with (ctx.out/m.ROWS).open("a") as f:f.write('{"path":"half')  # a line that was cut off
        again=worker.Context(self.root,base,spec);calls.clear()
        with patch.object(u,"enlarge_file",lambda src,*a,**kw:(calls.append(Path(src).name),whole(src,*a,**kw))[1]):m.run(again)
        self.assertEqual(5,len(calls));self.assertEqual(9,len(m._lines(ctx.out/m.ROWS)));self.assertEqual({"files",m.ROWS,"summary.json"},{x.name for x in ctx.out.iterdir()});self.assertEqual(["out"],[x.name for x in ctx.work.iterdir()])
    def test_what_an_older_attempt_finished_is_taken_over(self):
        self.classic();j=self.begin()["jobs"][0];spec=jobs.Queue(self.root).show(j)["spec"];base=jobs.folder(self.root,j);base.mkdir(parents=True);m.run(worker.Context(self.root,base,spec));m.pause(self.root,self.ident)
        k=self.begin()["jobs"][0];spec=jobs.Queue(self.root).show(k)["spec"];base=jobs.folder(self.root,k);base.mkdir(parents=True);from reverseforge import upscale as u
        with patch.object(u,"enlarge_file",side_effect=AssertionError("done twice")):m.run(worker.Context(self.root,base,spec))
        self.assertEqual(9,json.loads((base/"work/out/summary.json").read_text())["ready"])
    def test_an_end_before_the_first_word_costs_no_result(self):
        """The computer goes off after the first results were written and before the checkpoint was."""
        from reverseforge import upscale as u
        self.classic();j=self.begin()["jobs"][0];spec=jobs.Queue(self.root).show(j)["spec"];base=jobs.folder(self.root,j);base.mkdir(parents=True);ctx=worker.Context(self.root,base,spec);save=ctx.save
        def off(*a):
            if (ctx.out/m.ROWS).is_file() and m._lines(ctx.out/m.ROWS):raise KeyboardInterrupt
            save(*a)
        ctx.save=off
        with self.assertRaises(KeyboardInterrupt):m.run(ctx)
        ready=m._lines(ctx.out/m.ROWS);at=[ctx.out/"files"/r["to"][0] for r in ready if not r.get("problem")];was=[(p.read_bytes(),p.stat().st_mtime_ns) for p in at];self.assertTrue(at)
        again=worker.Context(self.root,base,spec);self.assertEqual(was,[(p.read_bytes(),p.stat().st_mtime_ns) for p in at]);m.run(again);self.assertEqual(was,[(p.read_bytes(),p.stat().st_mtime_ns) for p in at]);self.assertEqual(ready,m._lines(again.out/m.ROWS)[:len(ready)])
    def test_a_full_disk_or_a_missing_folder_stops_the_job_and_not_the_texture(self):
        self.classic();j=self.begin()["jobs"][0];spec=jobs.Queue(self.root).show(j)["spec"];base=jobs.folder(self.root,j);base.mkdir(parents=True);from reverseforge import upscale as u
        with patch.object(u,"enlarge_file",side_effect=OSError(28,"full")),self.assertRaisesRegex(OSError,"No space left"):m.run(worker.Context(self.root,base,spec))
        self.assertEqual([],m._lines(base/"work/out"/m.ROWS));shutil.move(self.folder,self.base/"longe")
        with self.assertRaisesRegex(ValueError,"not there"):m.run(worker.Context(self.root,base,spec))
    def test_the_model_is_never_replaced_without_a_word(self):
        with self.assertRaisesRegex(ValueError,"not ready"):self.begin()
        sets.settle(self.root,self.ident,model="x4plus",maps="exact")
        with self.assertRaisesRegex(ValueError,"no other model takes its place"):self.begin(ai=True,sample=True)
        with patch("reverseforge.upscale.found",return_value=["x4plus"]):r=self.begin(ai=True,sample=True)
        spec=jobs.Queue(self.root).show(r["jobs"][0])["spec"];self.assertEqual(("realesrgan","cpu"),(spec["params"]["backend"],spec["params"]["device"]));self.assertIn("x4plus",spec["needs"]["tools"]);plan=json.loads((self.root/spec["inputs"][0]["path"]).read_text(encoding="utf-8"));self.assertEqual({"color":"realesrgan","normal":"lanczos","data":"lanczos"},{x["class"]:x["backend"] for x in plan["files"]})
        class Fake:
            def __init__(self,*a,**k):self.scale=2;self.about={"device":"cpu","precision":"fp32"}
            def infer(self,x):return np.repeat(np.repeat(x,2,1),2,2)
            def free(self):return None
            def peak(self):return None
        from reverseforge import upscale as u;base=jobs.folder(self.root,r["jobs"][0]);base.mkdir(parents=True)
        with patch.object(u,"Model",Fake):m.run(worker.Context(self.root,base,spec))
        rows=m._lines(base/"work/out"/m.ROWS);self.assertFalse([x for x in rows if x.get("problem")],rows);self.assertEqual({"cpu"},{x["device"] for x in rows})
        shutil.rmtree(base);base.mkdir();spec["params"]["device"]="gpu"
        with patch.object(u,"Model",Fake),self.assertRaisesRegex(ValueError,"somewhere else"):m.run(worker.Context(self.root,base,spec))
        with self.assertRaises(ValueError):self.begin(device="auto")
    def test_methods_are_compared_on_the_same_textures_and_nothing_is_called_the_best(self):
        with self.assertRaisesRegex(ValueError,"not ready"):self.begin(compare=True)
        noise(self.folder/"casa/grande_albedo.png",70,(64,64));sets.scan(self.root,self.ident,authorized=True)
        with patch("reverseforge.upscale.found",return_value=["x4plus","x2plus"]):r=self.begin(ai=True,compare=True,control=True)
        plan=json.loads((self.root/jobs.Queue(self.root).show(r["jobs"][0])["spec"]["inputs"][0]["path"]).read_text(encoding="utf-8"));self.assertEqual({"lanczos":4,"x4plus":4,"x4plus-tones":4,"x2plus":4},{k:sum(x["to"][0].startswith(k+"/") for x in plan["files"]) for k in ("lanczos","x4plus","x4plus-tones","x2plus")});self.assertEqual({"color"},{x["class"] for x in plan["files"]})
        class Fake:
            def __init__(self,name,scale,device,precision="fp32"):self.scale=scale;self.about={"device":"cpu","precision":precision};self.add=10 if name=="x2plus" else 0
            def infer(self,x):return np.repeat(np.repeat(np.clip(x.astype(int)+self.add,0,255).astype(np.uint8),2,1),2,2)
            def free(self):return None
            def peak(self):return 5000
            def again(self):seen.append(1)
        from reverseforge import upscale as u;seen=[];j=r["jobs"][0];base=jobs.folder(self.root,j);base.mkdir(parents=True)
        with patch.object(u,"Model",Fake):m.run(worker.Context(self.root,base,jobs.Queue(self.root).show(j)["spec"]))
        done=self.root/"runs/jobs"/j;done.parent.mkdir(parents=True,exist_ok=True);(base/"work").rename(done);jobs.Queue(self.root).cancel(j);c=m.compared(self.root,self.ident);self.assertEqual(["lanczos","x4plus","x4plus-tones","x2plus"],[x["name"] for x in c["methods"]]);self.assertEqual(4,len(c["textures"]));self.assertEqual(4,len(c["textures"][0]["results"]));self.assertTrue(all(x["seconds_per_megapixel"]>=0 for x in c["methods"]));self.assertNotIn("best",json.dumps(c["methods"]))
        self.assertEqual([None,5000,5000,5000],[x["gpu_peak_bytes"] for x in c["methods"]]);self.assertEqual(2,len(seen),"the memory of the card is counted anew for each model")
        for x in c["methods"]:self.assertIsInstance(x["mean_shift"],float);self.assertTrue(x["ram_peak_bytes"] is None or x["ram_peak_bytes"]>10**6)
        self.assertTrue([x for x in m._lines(done/"out"/m.ROWS) if x.get("reference")]);self.assertEqual(0,m.pairs(self.root,self.ident)["total"],"a comparison is not a result of the plan")
        from reverseforge import memory,texture_trial
        self.assertTrue(all(0<=x["unlike"]<1 and x["detail"]>0 for x in c["methods"]));kept=[r for r in memory.of_job("texture-compare")];self.assertEqual({"lanczos","x4plus","x2plus"},{r["tool"] for r in kept});self.assertNotIn("albedo",json.dumps(kept))
        t=c["textures"][0]["path"];page=texture_trial.of_set(self.root,self.ident,t).read_text(encoding="utf-8");self.assertEqual(4,page.count('"picture": "data:image/png'));self.assertNotIn(str(self.root),page)
        with self.assertRaises(ValueError):texture_trial.of_set(self.root,self.ident,"../x.png")
        sets.settle(self.root,self.ident,model="x2plus",maps="exact");s=m.state(self.root,self.ident,ai=True);self.assertEqual(4,s["ready"],"but what it made is not made twice");self.assertEqual(["x2plus"],[r["tool"] for r in memory.of_job("texture-chosen")])
    def test_single_textures_go_back_to_the_classic_method(self):
        sets.settle(self.root,self.ident,model="x4plus");sets.decide(self.root,self.ident,"classic",paths=["casa/parede1_albedo.png"]);g=lambda:{x["backend"]:x["files"] for x in sets.plan(self.root,self.ident,ai=True)["groups"] if x["class"]=="color"};self.assertEqual({"realesrgan":6,"lanczos":1},g());self.assertEqual("classic",sets.files(self.root,self.ident,paths=["casa/parede1_albedo.png"])["files"][0]["way"]);sets.decide(self.root,self.ident,"plan",kind="color");self.assertEqual({"realesrgan":7},g())
    def test_a_plan_reads_only_the_folder_of_the_person(self):
        self.classic();j=self.begin()["jobs"][0];spec=jobs.Queue(self.root).show(j)["spec"];good=json.loads((self.root/spec["inputs"][0]["path"]).read_text(encoding="utf-8"));self.assertEqual(good,m.check_plan(good,self.root));row=good["files"][0]
        for bad in ({**good,"folder":str(self.base)},{**good,"set":"T-"+"0"*16},{**good,"files":[{**row,"path":"../x.png"}]},{**good,"files":[{**row,"to":["a.png","A.png"]}]},{**good,"files":[{**row,"to":["C:/x.png"]}]},{**good,"files":[]}):
            with self.assertRaises(ValueError):m.check_plan(bad,self.root)
        p=self.root/"inputs/x.json";p.write_text(json.dumps(good));a=artifacts.add(self.root,"inputs/x.json",authorized=True,origin="t")["id"]
        with self.assertRaises(ValueError):flow.start(self.root,"texture-set",[a],authorized=True)
    def test_time_is_a_range_and_unmeasured_groups_are_not_guessed(self):
        row=lambda b,f,s=None,px=1e6,d="cpu":{"backend":b,"format":f,"pixels":px,"seconds":s,"device":d}
        self.assertEqual({"low_seconds":10.0,"high_seconds":30.0,"covered":1,"without":1,"measured":2},m.estimate([row("lanczos","png",px=1e7),row("realesrgan","png")],[row("lanczos","png",1),row("lanczos","png",3)]))
        self.assertEqual(1,m.estimate([row("realesrgan","png")],[row("realesrgan","png",5,d="cpu")],"gpu")["without"])

if __name__=="__main__":unittest.main()
