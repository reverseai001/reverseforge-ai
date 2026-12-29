"""3.5.0: removing imported files and results, opening and copying out results, and the device that really worked."""
import hashlib
import io
import json
import os
import struct
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from datetime import date
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reverseforge import artifacts,cache,cli,filecare,flow,jobs,needs,projects,studio,upscale,worker
from reverseforge.evidence import digest_object

def png(w=4,h=4,tone=80):
    import zlib
    raw=b"".join(b"\0"+bytes([tone])*3*w for _ in range(h));part=lambda k,d:struct.pack(">I",len(d))+k+d+struct.pack(">I",zlib.crc32(k+d))
    return b"\x89PNG\r\n\x1a\n"+part(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+part(b"IDAT",zlib.compress(raw))+part(b"IEND",b"")

class Base(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.base=Path(t.name).resolve();e=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"home")});e.start();self.addCleanup(e.stop)
        self.s=studio.Service();self.pid=self.s.project_create(str(self.base),"demo","Demo")["id"];self.root=self.base/"demo";self.away=self.base/"away";self.away.mkdir()
    def bring(self,name,data):
        p=self.away/name;p.write_bytes(data);return self.s.file_import(self.pid,str(p))["id"]
    def finish(self,ids,params=None,files=None,run=None,record=True):
        """A result as the worker leaves it, without calculating anything."""
        spec=jobs.describe(self.root,"texture-upscale",ids,params={"class":"color","scale":2,**(params or {})},mode="local");q=jobs.Queue(self.root);q.submit(spec);claimed=q.claim("w","local",self.caps());job=spec["job_id"]
        out=self.root/"runs/jobs"/job/"out";rows=[]
        for i in ids:
            (out/i).mkdir(parents=True);data=(files or {}).get(i,png(8,8,len(rows)+1));(out/i/"image.png").write_bytes(data);(out/i/"receipt.json").write_text(json.dumps({"backend":spec["params"]["backend"],"input":i,"runtime":run or {"device":"cpu"}}))
            for n in ("image.png","receipt.json"):b=(out/i/n).read_bytes();rows.append({"path":f"{i}/{n}","size":len(b),"sha256":hashlib.sha256(b).hexdigest()})
        rows.sort(key=lambda r:r["path"]);d={"schema_version":1,"kind":"job-result","job_id":job,"spec":spec,"location":"local","attempt":1,"seconds":1.5,"files":rows,"bytes":sum(r["size"] for r in rows)}
        q.finish(job,claimed["lease"],lambda:(out.parent/"job.json").write_text(json.dumps(d)))
        if record:flow.keep(self.root,authorized=True,log=lambda _:None)
        return job
    def caps(self):return {"engine":__import__("reverseforge").__version__,"os":"linux","tools":["x4plus","x2plus"],"packages":{k:"1" for k in ("pillow","numpy","torch","spandrel","etcpak")},"ram_bytes":1<<36,"disk_free_bytes":1<<40,"gpus":[],"gpu_check":None}
    def rows(self):return {r["id"]:r for r in artifacts._load(self.root)["items"]}
    def take(self,files=(),results=()):
        p=self.s.file_remove_plan(self.pid,list(files),list(results));return p,self.s.file_remove(self.pid,p["approve"],list(files),list(results))

class RemoveFileTests(Base):
    def test_only_the_copy_goes_away(self):
        a,b=self.bring("a.png",png(tone=1)),self.bring("b.png",png(tone=2));before=self.s.files(self.pid)["total_bytes"];p=self.s.file_remove_plan(self.pid,[a,b])
        self.assertEqual([x["path"] for x in p["remove"]],["inputs/a.png","inputs/b.png"]);self.assertTrue((self.root/"inputs/a.png").is_file());self.assertEqual(p["bytes"],before)
        r=self.s.file_remove(self.pid,p["approve"],[a,b]);self.assertEqual((r["status"],r["bytes"]),("ok",before));self.assertEqual(list((self.root/"inputs").iterdir()),[]);self.assertEqual(self.s.files(self.pid)["total"],0)
        self.assertEqual((self.away/"a.png").read_bytes(),png(tone=1));self.assertEqual((self.away/"b.png").read_bytes(),png(tone=2));self.assertEqual(self.s.project_show(self.pid)["files"],0)
        self.assertEqual(self.bring("a.png",png(tone=1)),a)  # it can come back
    def test_the_approval_is_for_one_list(self):
        a,b=self.bring("a.png",png(tone=1)),self.bring("b.png",png(tone=2));code=self.s.file_remove_plan(self.pid,[a])["approve"]
        for files,c in (([a,b],code),([b],code),([a],"0"*12),([a],None)):
            with self.subTest(files=files,c=c),self.assertRaises(ValueError):self.s.file_remove(self.pid,c,files)
        self.assertEqual(len(self.rows()),2)
        with self.assertRaises(ValueError):filecare.remove(self.root,[a],approve=code,authorized=False)
    def test_what_stays_and_why(self):
        ids={n:self.bring(n+".png",png(tone=i+1)) for i,n in enumerate(("queued","pinned","dated","changed","inplace","named"))}
        spec=jobs.describe(self.root,"texture-upscale",[ids["queued"]],params={"class":"color"},mode="local");jobs.Queue(self.root).submit(spec);cache.pin(self.root,ids["pinned"],authorized=True)
        reg=json.loads((self.root/artifacts.REGISTER).read_text())
        for r in reg["items"]:
            if r["id"]==ids["dated"]:r["keep_until"]=date.max.isoformat()
            if r["id"]==ids["inplace"]:r["origin"]="recorded where it was"
        (self.root/artifacts.REGISTER).write_text(json.dumps(reg));(self.root/"inputs/changed.png").write_bytes(png(9,9))
        with patch.object(filecare,"_ledger",lambda root:{"inputs/named.png"}):p=self.s.file_remove_plan(self.pid,list(ids.values()))
        self.assertEqual({Path(x["path"]).stem:x["reason"] for x in p["kept"]},{"queued":"in_use","pinned":"pinned","dated":"date","changed":"changed","inplace":"only_copy","named":"task"});self.assertEqual((p["remove"],p["approve"]),([],None))
    def test_a_change_of_the_same_size_is_seen_before_the_removal(self):
        a=self.bring("a.bin",b"one");p=self.s.file_remove_plan(self.pid,[a]);(self.root/"inputs/a.bin").write_bytes(b"two");r=self.s.file_remove(self.pid,p["approve"],[a]);self.assertEqual((r["status"],r["kept"][0]["reason"]),("incomplete","changed"));self.assertIn(a,self.rows())
    def test_a_file_that_another_program_holds_stays_recorded(self):
        a,b=self.bring("a.bin",b"one"),self.bring("b.bin",b"two");p=self.s.file_remove_plan(self.pid,[a,b]);real=Path.unlink
        def held(self,*x,**k):
            if self.name=="a.bin":raise PermissionError(13,"in use")
            return real(self,*x,**k)
        with patch.object(Path,"unlink",held):r=self.s.file_remove(self.pid,p["approve"],[a,b])
        self.assertEqual(([x["id"] for x in r["removed"]],r["kept"][0]["reason"]),([b],"open"));self.assertEqual(set(self.rows()),{a})
    def test_a_copy_in_a_store_stays_known(self):
        a=self.bring("a.bin",b"one");store=self.base/"store";store.mkdir();flow.save(self.root,[a],str(store));self.assertTrue(self.rows()[a]["stored"])
        _,r=self.take([a]);self.assertEqual(r["status"],"ok");self.assertFalse((self.root/"inputs/a.bin").exists());self.assertTrue(self.rows()[a]["stored"]);self.assertTrue(any(p.is_file() and p.read_bytes()==b"one" for p in store.rglob("*")))
        self.assertEqual(self.s.file_remove_plan(self.pid,[a])["kept"][0]["reason"],"stored")
    def test_a_file_that_is_gone_can_leave_the_list(self):
        a=self.bring("a.bin",b"one");(self.root/"inputs/a.bin").unlink();_,r=self.take([a]);self.assertEqual(r["status"],"ok");self.assertEqual(self.rows(),{})

class ResultTests(Base):
    def test_a_result_goes_away_and_can_be_made_again(self):
        a=self.bring("wall.png",png());job=self.finish([a]);self.assertGreater(self.s.project_show(self.pid)["cache_bytes"],0);q=jobs.Queue(self.root)
        p,r=self.take(results=[job]);self.assertEqual((r["status"],r["left"],p["remove"][0]["files"]),("ok",0,3));self.assertEqual(list((self.root/"runs/jobs").iterdir()),[]);self.assertEqual(self.s.project_show(self.pid)["cache_bytes"],0)
        self.assertEqual(set(self.rows()),{a});self.assertTrue((self.root/"inputs/wall.png").is_file());j=self.s.job_show(self.pid,job);self.assertEqual((j["state"],j["output_count"],j["used"]),("removed",0,None))
        self.assertEqual(self.s.job_list()["counts"],{"removed":1});self.assertEqual(flow.keep(self.root,authorized=True,log=lambda _:None)["recorded"],[])
        self.assertEqual(q.submit(jobs.describe(self.root,"texture-upscale",[a],params={"class":"color","scale":2},mode="local"))["status"],"queued");self.assertEqual(q.show(job)["state"],"queued")
    def test_retry_after_a_removal(self):
        a=self.bring("wall.png",png());job=self.finish([a]);self.take(results=[job]);self.assertEqual(self.s.job_retry(self.pid,job)["state"],"queued")
    def test_what_stays(self):
        a=self.bring("wall.png",png());job=self.finish([a]);why=lambda:self.s.file_remove_plan(self.pid,[],[job])["kept"][0]["reason"];cache.pin(self.root,job,authorized=True);self.assertEqual(why(),"pinned");cache.pin(self.root,job,authorized=True,off=True)
        with patch.object(filecare,"_ledger",lambda root:{f"runs/jobs/{job}/job.json"}):self.assertEqual(why(),"task")
        mine=self.root/"runs/jobs"/job/"out"/"mine.png";mine.write_bytes(b"work of a person");self.assertEqual(why(),"changed");mine.unlink()
        out=next(i for i,r in self.rows().items() if r["path"].endswith("image.png"));spec=jobs.describe(self.root,"texture-upscale",[out],params={"class":"color","scale":2},mode="local");jobs.Queue(self.root).submit(spec);self.assertEqual(why(),"in_use")
        self.assertEqual(self.s.file_remove_plan(self.pid,[out],[])["kept"][0]["reason"],"not_imported");self.assertEqual(self.s.file_remove_plan(self.pid,[],["J-"+"0"*24])["kept"][0]["reason"],"missing")
    def test_a_folder_that_another_program_holds(self):
        a=self.bring("wall.png",png());job=self.finish([a]);p=self.s.file_remove_plan(self.pid,[],[job])
        with patch.object(filecare.os,"rename",side_effect=PermissionError(13,"in use")):r=self.s.file_remove(self.pid,p["approve"],[],[job])
        self.assertEqual(r["kept"][0]["reason"],"open");self.assertEqual(self.s.job_show(self.pid,job)["state"],"done");self.assertEqual(self.s.job_show(self.pid,job)["output_count"],2)
    def test_the_same_content_in_two_results(self):
        a,b=self.bring("a.png",png(tone=1)),self.bring("b.png",png(tone=2));same=png(8,8,9);one=self.finish([a],files={a:same});two=self.finish([a,b],files={a:same});i=next(i for i,r in self.rows().items() if r["path"]==f"runs/jobs/{one}/out/{a}/image.png")
        self.take(results=[one]);self.assertEqual(self.rows()[i]["path"],f"runs/jobs/{two}/out/{a}/image.png");self.assertEqual(self.s.files(self.pid)["counts"]["missing"],0);self.take(results=[two]);self.assertEqual(set(self.rows()),{a,b})
    def test_an_interrupted_removal_is_finished_by_the_next(self):
        a,b=self.bring("a.png",png(tone=1)),self.bring("b.png",png(tone=2));job=self.finish([a]);real=filecare.shutil.rmtree
        with patch.object(filecare.shutil,"rmtree",lambda *x,**k:None):r=self.take(results=[job])[1]
        self.assertEqual((r["status"],r["left"]),("incomplete",1));self.take([b]);self.assertEqual(list((self.root/"runs/jobs").iterdir()),[])
    def test_facts_and_real_paths(self):
        a=self.bring("wall.png",png());job=self.finish([a],{"backend":"realesrgan","device":"auto"},run={"device":"cuda","gpu":"Card","model":"RealESRGAN","precision":"fp32"});j=self.s.job_show(self.pid,job);f=next(f for f in j["outputs"] if f["image"])
        self.assertEqual(f["picture"],{"format":"PNG","width":8,"height":8,"bits_per_channel":8,"channels":"RGB"});self.assertEqual(Path(f["place"]),self.root/"runs/jobs"/job/"out"/a/"image.png");self.assertTrue(f["here"]);self.assertEqual(j["used"]["runs"],[{"method":"realesrgan","device":"gpu","name":"Card","model":"RealESRGAN","precision":"fp32"}]);self.assertEqual(j["used"]["seconds"],1.5)
        self.assertEqual(self.s.job_list()["jobs"][0]["place"],str(self.root/"runs/jobs"/job/"out"));self.assertEqual(self.s.files(self.pid)["files"][-1]["place"],str(self.root/"inputs/wall.png"))
    def test_header_of_a_dds(self):
        raw=bytearray(148);raw[:4]=b"DDS ";struct.pack_into("<II",raw,12,32,64);raw[84:88]=b"DX10";struct.pack_into("<I",raw,128,99);p=self.away/"x.dds";p.write_bytes(raw);self.assertEqual(filecare.picture_facts(p),{"format":"DDS BC7","width":64,"height":32,"mipmaps":1})
        for bad in (b"",b"DDS ",b"\x89PNG\r\n\x1a\n",b"text"):p.write_bytes(bad);self.assertIsNone(filecare.picture_facts(p))

class ExportTests(Base):
    def test_names_that_a_person_knows_and_nothing_replaced(self):
        a=self.bring("Parede antiga.png",png());job=self.finish([a]);to=self.base/"Saída";to.mkdir();get=lambda:self.s.result_export(self.pid,job,f"{a}/image.png",str(to));r=get();self.assertEqual((r["status"],Path(r["path"]).name),("copied","Parede antiga_2x.png"));self.assertEqual(get()["status"],"unchanged")
        (to/"Parede antiga_2x.png").write_bytes(b"mine");self.assertEqual(Path(get()["path"]).name,"Parede antiga_2x (2).png");self.assertEqual((to/"Parede antiga_2x.png").read_bytes(),b"mine");self.assertEqual(len(list(to.iterdir())),2);self.assertTrue((self.root/"runs/jobs"/job/"out"/a/"image.png").is_file())
    def test_refused(self):
        a=self.bring("a.png",png());job=self.finish([a]);to=self.base/"to";to.mkdir()
        for output,folder in ((f"{a}/image.png",self.root/"inputs"),(f"{a}/image.png",self.base/"none"),("../job.json",to),("x",to)):
            with self.subTest(output=output,folder=folder),self.assertRaises(ValueError):self.s.result_export(self.pid,job,output,str(folder))
        (self.root/"runs/jobs"/job/"out"/a/"image.png").write_bytes(png(8,8,99))
        with self.assertRaises(ValueError):self.s.result_export(self.pid,job,f"{a}/image.png",str(to))
        self.assertEqual(list(to.iterdir()),[])
    def test_commands(self):
        a=self.bring("a.png",png());job=self.finish([a]);to=self.base/"to";to.mkdir()
        def run(*x):
            o=io.StringIO()
            with redirect_stdout(o):self.assertEqual(cli.main(list(map(str,x))),0)
            return json.loads(o.getvalue())
        self.assertEqual(len(run("result-export",self.root,job,to,"--authorized")["files"]),2);p=run("file-remove",self.root,"--id",a,"--result",job);self.assertEqual(len(p["remove"]),2);self.assertEqual(run("file-remove",self.root,"--id",a,"--result",job,"--approve",p["approve"],"--authorized")["status"],"ok")

class OpenTests(Base):
    def test_only_known_places(self):
        a=self.bring("a.png",png());x=self.bring("tool.exe",b"MZ");job=self.finish([a]);seen=[]
        with patch.object(filecare,"show",lambda p,reveal=False:seen.append((p,reveal))):
            self.s.place_open(self.pid);self.s.place_open(self.pid,file=a);self.s.place_open(self.pid,job=job);self.s.place_open(self.pid,job=job,output=f"{a}/image.png",reveal=True)
            for bad in ({"file":"A-"+"0"*16},{"job":job,"output":"../job.json"},{"job":job,"output":"x"},{"job":"J-"+"0"*24},{"output":"x"},{"file":a,"job":job}):
                with self.subTest(**bad),self.assertRaises(ValueError):self.s.place_open(self.pid,**bad)
        out=self.root/"runs/jobs"/job/"out";self.assertEqual(seen,[(self.root,False),(self.root/"inputs/a.png",False),(out,False),(out/a/"image.png",True)])
        with patch.object(filecare.subprocess,"Popen") as run,self.assertRaises(ValueError):self.s.place_open(self.pid,file=x)
        run.assert_not_called()
    @unittest.skipUnless(os.name=="nt","Windows")
    def test_windows(self):
        a=self.bring("a.png",png())
        with patch.object(os,"startfile",create=True) as start,patch.object(filecare.subprocess,"Popen") as run:
            self.s.place_open(self.pid);self.s.place_open(self.pid,file=a);self.s.place_open(self.pid,file=a,reveal=True)
        self.assertEqual([c.args[0] for c in start.call_args_list],[str(self.root),str(self.root/"inputs/a.png")]);self.assertIn(f'explorer.exe" /select,"{self.root/"inputs/a.png"}"',run.call_args.args[0])
    @unittest.skipIf(os.name=="nt","not Windows")
    def test_elsewhere(self):
        a=self.bring("a.png",png())
        with patch.object(filecare.shutil,"which",lambda n:"/bin/open"),patch.object(filecare.subprocess,"Popen") as run:self.s.place_open(self.pid,file=a);self.s.place_open(self.pid,file=a,reveal=True)
        self.assertEqual([c.args[0][1] for c in run.call_args_list],[str(self.root/"inputs/a.png"),str(self.root/"inputs")])

class DeviceTests(Base):
    def test_the_classic_method_never_takes_a_gpu_silently(self):
        a=self.bring("a.png",png())
        with self.assertRaisesRegex(ValueError,"processor only"):jobs.describe(self.root,"texture-upscale",[a],params={"class":"color","device":"gpu"},mode="local")
        for d in ("auto","cpu"):jobs.describe(self.root,"texture-upscale",[a],params={"class":"color","device":d},mode="local")
    def test_where_it_would_calculate(self):
        c=self.caps();ok={"usable":True,"status":"usable","reason":"","probe":{"name":"RTX"}};bad={"usable":False,"status":"cpu_build","reason":"no CUDA","probe":{}};card=[{"name":"Card"}]
        for caps,asked,ai,use,why in ((c,"auto",True,"cpu","no_card"),(c,"gpu",True,None,"no_card"),(c,"cpu",True,"cpu","no_card"),({**c,"gpus":card},"gpu",True,None,"not_tested"),({**c,"gpus":card,"packages":{}},"gpu",True,None,"no_torch"),({**c,"gpus":card,"gpu_check":bad},"gpu",True,None,"cpu_build"),({**c,"gpus":card,"gpu_check":bad},"auto",True,"cpu","cpu_build"),({**c,"gpus":card,"gpu_check":ok},"auto",True,"gpu",None),({**c,"gpus":card,"gpu_check":ok},"cpu",True,"cpu",None),({**c,"gpus":card,"gpu_check":ok},"auto",False,"cpu","method")):
            with self.subTest(asked=asked,ai=ai,why=why):r=needs.device(caps,asked,ai);self.assertEqual((r["use"],r["gpu_problem"]),(use,why));self.assertEqual(r["name"],"RTX" if use=="gpu" else None)
    def test_the_plan_tests_the_card_also_for_automatic(self):
        a=self.bring("a.png",png());probes=[]
        def facts(probe,python):
            probes.append(probe);return {**self.caps(),"gpus":[{"name":"Card"}],"gpu_check":{"usable":True,"status":"usable","reason":"","probe":{"name":"Card","total_bytes":1<<34}} if probe else None}
        with patch.object(needs,"facts",facts):
            r=self.s.job_plan(self.pid,"texture-upscale",[a],{"class":"color","backend":"realesrgan"});self.assertEqual((r["device"]["use"],r["device"]["name"],probes),("gpu","Card",[False,True]));self.assertEqual(self.s.job_plan(self.pid,"texture-upscale",[a],{"class":"color"})["device"]["gpu_problem"],"method")
    def test_strips_of_another_device_are_not_used(self):
        seen=[]
        for before,left in (("cuda",[]),("cpu",["0-8.npy"])):
            work=self.base/before;(work/"parts").mkdir(parents=True);(work/"parts/0-8.npy").write_bytes(b"x");(work/"out").mkdir()
            model=types.SimpleNamespace(about={"device":"cpu","gpu":None},note="PyTorch finds no usable NVIDIA GPU");limit=types.SimpleNamespace(state=lambda:{"tile":128,"batch":1,"events":[]})
            ctx=types.SimpleNamespace(params=worker.Upscale.check({"class":"color","backend":"realesrgan"},[]),checkpoint={"done":0,"tile":128,"batch":1,"events":[],"device":before},work=work,out=work/"out",inputs=[(self.base/"a.png",{"id":"A-1"})],save=lambda state,*_:seen.append(state["device"]))
            def enlarge(*_,**k):self.assertEqual([p.name for p in (work/"parts").iterdir()],left);return {"output":{"width":1,"height":1},"measured":{}}
            with patch.object(upscale,"Model",lambda *_,**k:model),patch("reverseforge.tiles.Budget",lambda *_:limit),patch.object(upscale,"enlarge_file",enlarge),redirect_stdout(io.StringIO()) as log:worker.Upscale.run(ctx)
            self.assertIn('device: {"asked": "auto", "used": "cpu", "name": null, "reason": "PyTorch finds no usable NVIDIA GPU"}',log.getvalue())
        self.assertEqual(set(seen),{"cpu"})
    def test_a_card_that_does_not_calculate(self):
        class Torch:
            def __init__(self,there,fail=None):self.cuda=types.SimpleNamespace(is_available=lambda:there);self.fail=fail
            def inference_mode(self):return patch.dict({})
            def arange(self,_):raise RuntimeError(self.fail)
        self.assertEqual(upscale._card(Torch(False))[0],False);ok,why=upscale._card(Torch(True,"no kernel image is available\nmore"));self.assertFalse(ok);self.assertIn("no kernel image",why);self.assertNotIn("more",why)

if __name__=="__main__":unittest.main()
