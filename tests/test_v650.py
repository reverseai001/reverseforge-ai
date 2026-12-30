"""Textures of a result one by one: their history, removing only some, and the list of a texture folder. With the real queue, worker and job process."""
import tempfile
import unittest
from pathlib import Path
from reverseforge import artifacts,filecare,flow,jobs,projects,texture_runs as runs,texture_sets as sets,worker
from tests.test_v510 import flat,noise,np

@unittest.skipIf(np is None,"needs Pillow and numpy")
class TextureHistoryTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);base=self.base=Path(t.name).resolve();self.root=base/"p";projects.init(self.root,"alvo","Alvo",authorized=True)
    def work(self):return worker.work(self.root,location="local",authorized=True,max_jobs=5,keep_free=1)
    def take(self,textures=(),results=(),files=()):
        p=filecare.plan(self.root,files,results,textures);return p,filecare.remove(self.root,files,results,pictures=textures,approve=p["approve"],authorized=True)
    def names(self,job):return sorted(f["path"] for f in filecare.outputs(self.root,job))

    def single(self,n=2,scale=2):
        if not hasattr(self,"ids"):
            self.ids=[]
            for i in range(n):noise(self.root/f"inputs/pedra{i}.png",i,(16,16));self.ids.append(artifacts.add(self.root,f"inputs/pedra{i}.png",authorized=True,origin="t")["id"])
        j=flow.start(self.root,"texture-upscale",self.ids,params={"class":"color","scale":scale,"backend":"lanczos"},authorized=True)["job_id"];self.work();return j
    def test_two_versions_of_one_original_and_only_one_goes(self):
        a=self.single();b=self.single(scale=4);v=filecare.versions(self.root);self.assertEqual(4,v["total"]);one=next(x for x in v["versions"] if x["job"]==a and x["file"]==self.ids[0])
        self.assertEqual(("lanczos","cpu",[16,16],2,True),(one["method"],one["device"],one["from"],one["params"]["scale"],one["original_here"]));self.assertEqual((32,32),(one["picture"]["width"],one["picture"]["height"]));self.assertEqual("inputs/pedra0.png",one["original"])
        before=(self.root/"inputs/pedra0.png").read_bytes();p,r=self.take([{"job":a,"output":one["output"]}]);self.assertEqual([self.ids[0]+"/image.png"],p["remove"][0]["names"]);self.assertIn(self.ids[0]+"/receipt.json",p["remove"][0]["outputs"]);self.assertFalse(p["remove"][0].get("whole"));self.assertEqual(p["bytes"],r["bytes"])
        self.assertFalse(Path(one["place"]).exists());self.assertFalse(Path(one["place"]).parent.exists());self.assertEqual(before,(self.root/"inputs/pedra0.png").read_bytes())
        v=filecare.versions(self.root)["versions"];self.assertEqual({(a,self.ids[1]),(b,self.ids[0]),(b,self.ids[1])},{(x["job"],x["file"]) for x in v});self.assertTrue(all(Path(x["place"]).is_file() for x in v))
        self.assertEqual("done",jobs.Queue(self.root).show(a)["state"]);worker.check_result(self.root,a);self.assertIn(a,flow._results(self.root))
        with self.assertRaisesRegex(ValueError,"Unknown output"):filecare.plan(self.root,pictures=[{"job":a,"output":one["output"]}])
        with self.assertRaises(ValueError):filecare.place(self.root,job=a,output=one["output"])
    def test_the_last_texture_takes_the_whole_result_and_can_be_made_again(self):
        a=self.single();self.take([{"job":a,"output":self.ids[0]+"/image.png"}]);p,_=self.take([{"job":a,"output":self.ids[1]+"/image.png"}]);self.assertTrue(p["remove"][0]["whole"])
        self.assertFalse((self.root/"runs/jobs"/a).exists());self.assertEqual("removed",jobs.Queue(self.root).show(a)["state"]);self.assertEqual(0,filecare.versions(self.root)["total"]);self.assertEqual(a,self.single());self.assertEqual(2,filecare.versions(self.root)["total"])
    def test_what_is_protected_changed_or_shown_differently_stays(self):
        a=self.single();one=[{"job":a,"output":self.ids[0]+"/image.png"}];code=filecare.plan(self.root,pictures=one)["approve"]
        with self.assertRaisesRegex(ValueError,"list changed"):filecare.remove(self.root,pictures=[{"job":a,"output":self.ids[1]+"/image.png"}],approve=code,authorized=True)
        with self.assertRaises(ValueError):filecare.remove(self.root,pictures=one,approve=code,authorized=False)
        for bad in ([{"job":a}],[{"job":"../x","output":"a"}],[{"job":a,"output":"../../job.json"}],[{"job":a,"output":"summary.json"}]):
            with self.assertRaises((ValueError,KeyError)):filecare.plan(self.root,pictures=bad)
        (self.root/"runs/jobs"/a/"out/meu.txt").write_text("x");p=filecare.plan(self.root,pictures=one);self.assertEqual(([],"changed"),(p["remove"],p["kept"][0]["reason"]))
    def test_a_removal_that_was_cut_off_is_finished_by_the_next(self):
        a=self.single();b=self.single(scale=4);base=self.root/"runs/jobs"/a;keep=(base/"out"/self.ids[0]/"image.png").read_bytes();self.take([{"job":a,"output":self.ids[0]+"/image.png"}]);(base/"out"/self.ids[0]).mkdir();(base/"out"/self.ids[0]/"image.png").write_bytes(keep)
        self.assertEqual([x for x in self.names(a) if x.startswith(self.ids[0])],[]);self.take(results=[b]);self.assertFalse((base/"out"/self.ids[0]).exists())
    def test_a_recorded_result_forgets_only_what_is_gone(self):
        a=self.single();flow.keep(self.root,authorized=True);rows=lambda:{r["path"] for r in artifacts._load(self.root)["items"]};path=f"runs/jobs/{a}/out/{self.ids[0]}/image.png";self.assertIn(path,rows());self.take([{"job":a,"output":self.ids[0]+"/image.png"}]);self.assertNotIn(path,rows());self.assertIn(path.replace(self.ids[0],self.ids[1]),rows());flow.keep(self.root,authorized=True);self.assertNotIn(path,rows())

    def folder(self):
        f=self.base/"texturas"
        for i in range(4):noise(f/f"casa/parede{i}_albedo.png",i,(16,16))
        flat(f/"casa/parede0_n.png",(128,128,255));self.ident=sets.add(self.root,f,authorized=True)["id"];sets.scan(self.root,self.ident,authorized=True);sets.settle(self.root,self.ident,method="classic");return f
    def listed(self,**kw):return runs.listed(self.root,self.ident,**kw)
    def test_a_folder_is_listed_one_by_one_and_only_chosen_results_go(self):
        f=self.folder();before={p.name:p.read_bytes() for p in f.rglob("*.png")};a="casa/parede0_albedo.png";b="casa/parede1_albedo.png"
        sets.decide(self.root,self.ident,"skip",paths=[a]);r={x["path"]:x for x in self.listed()["files"]};self.assertEqual(("out","left_out",None),(r[a]["state"],r[a]["out_why"],r[a]["plan"]));self.assertEqual(4,self.listed(only="planned")["total"]);self.assertEqual(("missing",2),(r[b]["state"],r[b]["plan"]["scale"]))
        runs.begin(self.root,self.ident,authorized=True,device="cpu",ai=False);self.work();s=runs.state(self.root,self.ident);self.assertEqual((4,4,0),(s["wanted"],s["ready"],s["missing"]))
        x=self.listed(find="parede1 albedo")["files"][0];self.assertEqual(("ready",b,1),(x["state"],x["path"],len(x["results"])));got=x["results"][0];self.assertTrue(got["current"]);self.assertEqual((32,32,"lanczos","cpu"),(got["width"],got["height"],got["backend"],got["device"]))
        self.take([{"job":got["job"],"output":"files/"+got["output"]}]);s=runs.state(self.root,self.ident);self.assertEqual((4,3,1),(s["wanted"],s["ready"],s["missing"]));self.assertEqual([b],[x["path"] for x in self.listed(only="missing")["files"]]);self.assertEqual(3,runs.pairs(self.root,self.ident)["total"]);worker.check_result(self.root,got["job"])
        self.assertEqual(before,{p.name:p.read_bytes() for p in f.rglob("*.png")});sets.decide(self.root,self.ident,"back",paths=[a]);self.assertEqual(2,runs.begin(self.root,self.ident,authorized=True,device="cpu",ai=False)["files"]);self.work();self.assertEqual(5,self.listed(only="ready")["total"])
        d=self.base/"copia";d.mkdir();self.assertEqual(5,runs.export(self.root,self.ident,d,authorized=True)["files"])
    def test_taken_from_the_list_is_not_erased_and_comes_back(self):
        f=self.folder();a="casa/parede0_albedo.png";sets.decide(self.root,self.ident,"data",paths=[a]);sets.decide(self.root,self.ident,"hide",paths=[a]);self.assertEqual((4,1),(self.listed()["total"],self.listed(only="hidden")["total"]));s=sets.show(self.root,self.ident);self.assertEqual((1,4),(s["hidden"],sum(k["files"] for k in s["kinds"])));self.assertEqual([],sets.plan(self.root,self.ident)["left_out"]);self.assertTrue((f/a).is_file())
        sets.scan(self.root,self.ident,authorized=True);self.assertEqual(1,self.listed(only="hidden")["total"]);sets.decide(self.root,self.ident,"back",paths=[a]);x=next(x for x in self.listed()["files"] if x["path"]==a);self.assertEqual(("data","person"),(x["kind"],x["why"]),"the answer of the person is kept")
    def test_words_find_places_and_signs_are_only_signs(self):
        self.folder();self.assertEqual(4,self.listed(find="CASA albedo")["total"]);self.assertEqual(0,self.listed(find="%")["total"]);self.assertEqual(5,self.listed(find="_")["total"]);self.assertEqual((2,2),(len(self.listed(limit=2)["files"]),self.listed(limit=2)["next_offset"]))
        with self.assertRaises(ValueError):self.listed(only="other")
    def test_a_texture_that_is_png_already_keeps_its_name(self):
        f=self.base/"nomes";noise(f/"muro.bmp",1,(16,16));noise(f/"muro.png",2,(16,16));noise(f/"muro.tga",3,(16,16));i=sets.add(self.root,f,authorized=True)["id"];sets.scan(self.root,i,authorized=True);sets.decide(self.root,i,"color",paths=["muro.bmp","muro.png","muro.tga"]);sets.settle(self.root,i,method="classic",format="png")
        got={r["path"]:r["to"] for r in runs._wanted(self.root,sets.load(self.root,i),False).values()};self.assertEqual({"muro.bmp":["muro.bmp.png"],"muro.png":["muro.png"],"muro.tga":["muro.tga.png"]},got)

if __name__=="__main__":unittest.main()
