"""v3.7.0: all results as a list, and packages that are made, checked, copied out and removed in the window."""
import json
import os
import sys
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v360
from reverseforge import filecare,flow,jobs,largefiles,packages as pk,releases
from reverseforge.studio import METHODS,Service,answer

def manifest(**more):
    return {"schema_version":1,"id":"meu-mod","title":"Meu Mod","version":"1.0.0","channel":"common","game":"Jogo","game_versions":["1.6"],"platforms":["Windows"],"summary":"Texturas.","distribution_rights":"Fiz tudo.","dependencies":[],"installation":{"method":"manual","steps":["Copie."],"uninstall":["Apague."],"load_order":"not specified","conflicts":"not tested"},
        "changelog":["Primeira versão."],"tests":[{"name":"Jogo","status":"not_tested","evidence":""}],"ai":{"tags":[],"tools":[],"outputs":[],"history":""},"nexus":{"ai_permission":"ask-me","fork_permission":"ask-me","credits":[]},"human_review":False,**more}

class Packages(test_v360.Data):
    def setUp(self):
        super().setUp();self.job=self.queue("inspect",[self.wall]);self.two=self.queue("inspect",[self.tool_]);self.work();self.away=self.base/"away";self.away.mkdir()
    def entry(self,job=None,destination="textures/a.json",**more):job=job or self.job;return {"job":job,"output":filecare.outputs(self.root,job)[0]["path"],"destination":destination,"rights":"original","provenance":"Meu projeto",**more}
    def pack(self,*entries,**more):return pk.pack(self.root,manifest(**more),list(entries) or [self.entry()],authorized=True)

    def test_results(self):
        r=pk.results(self.root);self.assertEqual((r["total"],{x["job"] for x in r["files"]}),(2,{self.job,self.two}));self.assertTrue(all(Path(x["place"]).is_file() and x["here"] and x["type"]=="inspect" and x["size"]>0 for x in r["files"]))
        self.assertEqual([len(pk.results(self.root,limit=1,offset=n)["files"]) for n in (0,1,2)],[1,1,0]);self.assertEqual(pk.results(self.root,text="no such name")["total"],0)
        (self.root/f"runs/jobs/{self.two}/job.json").write_text("{");self.assertEqual(pk.results(self.root)["damaged"],[self.two])
    @unittest.skipUnless(test_v360.PICTURES,"needs Pillow and NumPy")
    def test_a_texture_has_its_name_and_size(self):
        j=self.queue("texture-upscale",[self.wall],**{"class":"color"},scale=2,backend="lanczos",format="png");self.work();f=next(x for x in pk.results(self.root)["files"] if x["job"]==j)
        self.assertEqual((f["name"],f["picture"]["width"],f["picture"]["height"],f["method"]),("parede_2x.png",32,16,"lanczos"));self.assertEqual(filecare.used(self.root,j)["sizes"],[{"from":[16,8],"to":[32,16]}])
    def test_pack_check_and_what_is_inside(self):
        before={x["place"]:Path(x["place"]).read_bytes() for x in pk.results(self.root)["files"]};r=self.pack(self.entry(),self.entry(self.two,"b.json"),{"file":self.wall,"destination":"parede.png","rights":"original","provenance":"Foto minha"})
        self.assertEqual((r["name"],r["title"],r["files"],r["status"],r["archives"][0]["name"]),("meu-mod-1.0.0","Meu Mod",3,"draft","meu-mod-1.0.0.zip"));folder=self.root/"runs/releases/meu-mod-1.0.0"
        with zipfile.ZipFile(folder/"meu-mod-1.0.0.zip") as z:self.assertEqual(sorted(z.namelist()),["b.json","parede.png","textures/a.json"]);self.assertEqual(z.read("parede.png"),(self.root/"inputs/parede.png").read_bytes())
        self.assertEqual(releases.verify(folder)["status"],"integrity_passed");self.assertEqual(pk.verify(self.root,r["name"])["status"],"ok");self.assertEqual(before,{p:Path(p).read_bytes() for p in before});self.assertEqual(list((self.root/"private").glob("pack-*")),[])
        text="".join(p.read_text(encoding="utf-8") for p in folder.iterdir() if p.suffix in (".md",".json"));self.assertNotIn(str(self.base),text);self.assertIn("Primeira versão.",text)
        with self.assertRaisesRegex(ValueError,"exists already"):self.pack()
        self.assertEqual(self.pack(version="1.0.1",human_review=True,tests=[{"name":"Jogo","status":"passed","evidence":"Joguei"}])["status"],"candidate_for_review");self.assertEqual(pk.listing(self.root)["total"],2)
    def test_a_large_package_has_parts(self):
        with patch.object(releases,"MAX_TOTAL",100):r=self.pack(self.entry(),self.entry(self.two,"b.json"))
        self.assertEqual(r["archives"][0]["name"],"meu-mod-1.0.0-part001.zip");self.assertEqual(pk.verify(self.root,r["name"]),{"status":"ok","files":2,"archives":1,"problem":None});self.assertEqual(largefiles.verify_parts(Path(r["place"]))["files"],2)
    def test_what_cannot_be_packed(self):
        other=self.entry()
        for e in ({**other,"destination":"../x"},{**other,"destination":"key.pem"},{**other,"destination":""},{**other,"output":"../../x"},{**other,"rights":"none"},{**other,"provenance":""},{**other,"path":"/etc/passwd"},{"file":"A-"+"0"*16,"destination":"a","rights":"original","provenance":"x"}):
            with self.subTest(e),self.assertRaises(ValueError):self.pack(e)
        for m in ({"id":"../x"},{"version":"1"},{"title":""},{"changelog":[]},{"game":None}):
            with self.subTest(m),self.assertRaises(ValueError):self.pack(**m)
        with self.assertRaisesRegex(ValueError,"Conflicting"):self.pack(other,{**self.entry(self.two),"destination":"TEXTURES/A.json"})
        with patch.object(pk,"MOST",10),self.assertRaisesRegex(ValueError,"mod-package-parts"):self.pack()
        with patch.object(pk,"_ai",return_value=True):
            with self.assertRaisesRegex(ValueError,"declare the AI"):self.pack()
            self.pack(ai={"tags":["AI Assisted"],"tools":["Real-ESRGAN"],"outputs":["1"],"history":"x"},version="2.0.0")
        Path(pk.results(self.root)["files"][0]["place"]).write_text("changed")
        with self.assertRaisesRegex(ValueError,"changed"):self.pack(self.entry(),self.entry(self.two,"b.json"))
        self.assertEqual([p.name for p in (self.root/"runs/releases").iterdir()],["meu-mod-2.0.0"]);self.assertEqual(list((self.root/"private").glob("pack-*")),[])
        with self.assertRaisesRegex(ValueError,"authorization"):pk.pack(self.root,manifest(),[other],authorized=False)
    def test_damage_is_found_and_not_copied_out(self):
        r=self.pack();z=Path(r["place"])/r["archives"][0]["name"];raw=bytearray(z.read_bytes());raw[len(raw)//2]^=1;z.write_bytes(raw);v=pk.verify(self.root,r["name"]);self.assertEqual(v["status"],"damaged");self.assertTrue(v["problem"])
        with self.assertRaisesRegex(ValueError,"damaged"):pk.export(self.root,r["name"],self.away,authorized=True)
        z.unlink();self.assertEqual(pk.verify(self.root,r["name"])["status"],"damaged");(Path(r["place"])/"release-receipt.json").write_text("{");self.assertTrue(pk.listing(self.root)["packages"][0]["damaged"]);self.assertEqual(pk.verify(self.root,r["name"])["status"],"damaged");self.assertEqual(list(self.away.iterdir()),[])
    def test_copy_out_replaces_nothing(self):
        r=self.pack();a=pk.export(self.root,r["name"],self.away,authorized=True);b=pk.export(self.root,r["name"],self.away,authorized=True);self.assertEqual([Path(x["path"]).name for x in (a,b)],["meu-mod-1.0.0","meu-mod-1.0.0 (2)"]);self.assertEqual(releases.verify(a["path"])["files"],1);self.assertEqual(len(list(self.away.iterdir())),2)
        for bad in (self.root,self.root/"runs",Path("x"),self.base/"no"):
            with self.assertRaises(ValueError):pk.export(self.root,r["name"],bad,authorized=True)
    def test_removal_needs_the_list(self):
        r=self.pack();p=pk.remove_plan(self.root,r["name"]);self.assertIn("meu-mod-1.0.0.zip",[x["path"] for x in p["remove"]])
        with self.assertRaisesRegex(ValueError,"list changed"):pk.remove(self.root,r["name"],approve="0"*12,authorized=True)
        mine=Path(r["place"])/"minhas-notas.txt";mine.write_text("x");self.assertEqual((pk.remove_plan(self.root,r["name"])["kept"],pk.remove_plan(self.root,r["name"])["approve"]),("changed",None))
        with self.assertRaises(ValueError):pk.remove(self.root,r["name"],approve=p["approve"],authorized=True)
        mine.unlink();pk.remove(self.root,r["name"],approve=p["approve"],authorized=True);self.assertEqual(list((self.root/"runs/releases").iterdir()),[]);self.assertEqual(pk.results(self.root)["total"],2);self.assertTrue((self.root/"inputs/parede.png").is_file())
        for bad in ("..","../jobs","x","meu-mod-1.0.0/../..",".removed-"+"0"*32):
            with self.subTest(bad),self.assertRaises(ValueError):pk.remove_plan(self.root,bad)
    def test_places(self):
        r=self.pack();self.assertEqual(pk.place(self.root,r["name"],"INSTALL_AND_RELEASE.md").name,"INSTALL_AND_RELEASE.md")
        for bad in ("../../project.json","other.txt"):
            with self.assertRaises(ValueError):pk.place(self.root,r["name"],bad)
        if os.name!="nt":
            os.symlink(self.away,self.root/"runs/releases/evil-1.0.0");self.assertEqual(pk.listing(self.root)["total"],1)
            with self.assertRaises(ValueError):pk.remove_plan(self.root,"evil-1.0.0")
    def test_through_the_window(self):
        with patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"h")}):
            s=Service();self.addCleanup(s.close);pid=s.project_open(str(self.root))["id"]
            def call(m,yes=True,**p):r=answer(s,json.dumps({"id":1,"method":m,"params":{"project":pid,**p,**({"confirmed":True} if METHODS[m].changes and yes else {})}}));return r.get("result",r.get("error"))
            self.assertEqual(call("results.list")["total"],2);self.assertEqual(call("packages.make",False,manifest=manifest(),files=[self.entry()])["code"],"needs_confirmation");n=call("packages.make",manifest=manifest(),files=[self.entry()])["name"]
            self.assertEqual(call("packages.verify",package=n)["status"],"ok");self.assertEqual(call("packages.export",package=n,folder=str(self.away))["status"],"copied");p=call("packages.remove-plan",package=n)
            with patch.object(filecare,"show") as shown:call("packages.open",package=n);self.assertEqual(shown.call_args[0][0].name,n)
            self.assertEqual(call("packages.remove",package=n,approve=p["approve"])["status"],"ok");self.assertEqual(call("packages.list")["total"],0);self.assertEqual(call("packages.verify",package="../x")["code"],"invalid")
for name in [n for n in dir(test_v360.Data) if n.startswith("test_")]:setattr(Packages,name,None)  # they ran in test_v360
del name

if __name__=="__main__":unittest.main()
