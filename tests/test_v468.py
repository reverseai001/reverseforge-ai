"""v4.6.0, issue 68: a package that is filled in from what the project knows, and its states, each on its own."""
import json
import os
import sys
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v360,test_v370
from reverseforge import artifacts,filecare,packages as pk,packdraft,releases
from reverseforge.studio import METHODS,Service,answer

GENERAL={"use":"general","language":"pt-BR","game":"","game_versions":[],"platforms":[]}
class Draft(test_v370.Packages):
    def texture(self):
        j=self.queue("texture-upscale",[self.wall],**{"class":"color"},scale=2,backend="lanczos",format="png");self.work();return next({"job":j,"output":f["path"]} for f in pk.results(self.root)["files"] if f["job"]==j)
    @unittest.skipUnless(test_v360.PICTURES,"needs Pillow and NumPy")
    def test_a_texture_brings_its_facts_and_nothing_else(self):
        d=packdraft.draft(self.root,[self.texture()]);f=d["files"][0];m=d["made"][0]
        self.assertEqual((d["kind"],f["name"],f["source"],f["picture"]["width"],d["sizes"]),("texture","parede_2x.png","parede.png",32,[{"from":[16,8],"to":[32,16]}]))
        self.assertEqual((m["method"],m["device"],m["scale"],m["type"],m["count"]),("lanczos","cpu",2,"texture-upscale",1));self.assertEqual((d["ai"],d["games"],d["before"],d["taken"],d["works"]),([],[],None,[],[]));self.assertEqual(len(d["origins"]),1)
        self.assertNotIn(str(self.base),json.dumps(d))
    def test_an_earlier_package_is_the_start_of_the_next_one(self):
        self.pack(self.entry(destination="textures/hd/a.json"),version="1.2.9");d=packdraft.draft(self.root,[{"job":self.job,"output":self.entry()["output"]}]);self.assertIsNone(d["before"])  # another name inside is another package
        self.pack({"file":self.wall,"destination":"textures/parede.png","rights":"original","provenance":"Foto minha"},version="2.0.0");b=packdraft.draft(self.root,[{"file":self.wall}])["before"]
        self.assertEqual((b["id"],b["version"],b["next"],b["folder"],b["title"],b["game"],b["installation"]["steps"]),("meu-mod","2.0.0","2.0.1","textures","Meu Mod","Jogo",["Copie."]));self.assertNotIn("human_review",b);self.assertNotIn("distribution_rights",b);self.assertNotIn("tests",b)
        (self.root/"runs/releases/meu-mod-2.0.1").mkdir();self.assertEqual(packdraft.draft(self.root,[{"file":self.wall}])["before"]["next"],"2.0.2");self.assertEqual(packdraft._next("meu-mod","3.0.0-beta",self.root),"3.0.0")
    def test_a_new_version_tells_what_is_really_different(self):
        other=self.base/"x/parede.png";other.parent.mkdir();other.write_bytes(b"other content");c=artifacts.bring(self.root,other,authorized=True);c=next(x for x in artifacts._load(self.root)["items"] if x["id"]==c["id"]);name=c["path"].rsplit("/",1)[-1]
        self.pack({"file":self.wall,"destination":"textures/"+name,"rights":"original","provenance":"Foto minha"},self.entry(destination="textures/velho.json"),version="2.0.0",summary="Texto de outros arquivos.");look=lambda *f:packdraft.draft(self.root,list(f))
        r=look({"file":c["id"]},{"job":self.job,"output":self.entry()["output"]});d=r["before"]["differs"];self.assertEqual((d["changed"],d["new"]["count"],d["gone"]["names"]),({"count":1,"names":[name]},1,["velho.json"]));self.assertFalse(any("sha256" in f for f in r["files"]))
        self.pack({"file":c["id"],"destination":"textures/"+name,"rights":"original","provenance":"Foto minha"},version="2.0.1");self.assertEqual(look({"file":c["id"]})["before"]["differs"],{"same":{"count":1,"names":[name]}})
        both=[{"file":f,"destination":f"{at}/{name}","rights":"original","provenance":"Foto minha"} for at,f in (("a",self.wall),("b",c["id"]))];self.pack(*both,version="2.0.2");self.assertEqual(look({"file":c["id"]})["before"]["differs"],{"unknown":{"count":1,"names":[name]}})  # which of the two?
    def test_games_and_agents(self):
        p=self.base/"Plugin.cs";p.write_text("class A{}");t="T-"+"1"*16;c="C-"+"2"*16;a=artifacts.bring(self.root,p,authorized=True,origin=f"made by a team of agents, {t}")["id"]
        for f,d in ((f"runs/teams/{t}/team.json",{"title":"Interface maior","chats":{"build":c}}),(f"private/agents/{c}/thread.json",{"provider":"claude"})):q=self.root/f;q.parent.mkdir(parents=True,exist_ok=True);q.write_text(json.dumps(d))
        d=packdraft.draft(self.root,[{"file":a}],[{"id":"G-1","title":"Jogo","exe":"x/Game.exe","version":{"version":"1.2"}},{"id":"G-2","title":"Outro","exe":None,"version":None}])
        self.assertEqual((d["kind"],d["works"],d["ai"]),("mod",[{"kind":"team","id":t,"title":"Interface maior","by":["Claude Code"]}],["Claude Code"]));self.assertEqual([(g["title"],g["version"],g["platform"]) for g in d["games"]],[("Jogo","1.2","Windows"),("Outro",None,None)])
        for bad in ([],[{"file":"A-"+"0"*16}],[{"job":self.job,"output":"../x"}],["x"]):
            with self.assertRaises(ValueError):packdraft.draft(self.root,bad)
    def test_general_use_needs_no_game_and_open_rights_stay_a_draft(self):
        r=self.pack(self.entry(rights="undeclared"),**GENERAL,human_review=True,tests=[{"name":"Uso","status":"passed","evidence":"Abri"}],distribution_rights="Ainda não declarado.",made=["Imagem ampliada 2×, Lanczos, CPU."]);p=Path(r["place"])
        self.assertEqual((r["status"],r["use"],r["reviewed"],r["test"],r["rights"],r["checked"]["status"]),("draft","general",True,"passed",False,"ok"));t=(p/"INSTALL_AND_RELEASE.md").read_text(encoding="utf-8")
        for x in ("Uso geral, sem um jogo definido","RASCUNHO","ainda não declarado","Lanczos, CPU","## Como instalar","Nenhuma ferramenta de IA declarada","Uso: passou"):self.assertIn(x,t)
        for x in ("Install","Game:","Versões:","Plataformas:"):self.assertNotIn(x,t)
        self.assertEqual(releases.verify(p)["status"],"integrity_passed")
        for bad in ({"use":"x"},{"language":"fr"},{"made":["x"*601]},{"made":"x"},{"use":"game","game":""}):
            with self.subTest(bad),self.assertRaises(ValueError):self.pack(**{**GENERAL,**bad},version="9.0.0")
        with self.assertRaises(ValueError):self.pack(self.entry(rights="undeclared"),version="9.0.0",channel="nexus")
    def test_states_are_apart_and_stay(self):
        r=self.pack();n=r["name"];z=Path(r["place"])/r["archives"][0]["name"];raw=z.read_bytes();self.assertEqual((r["reviewed"],r["test"],r["rights"],r["exported"]),(False,"not_tested",True,None))
        a=pk.declare(self.root,n,reviewed=True,authorized=True);self.assertEqual((a["status"],a["reviewed"],a["test"]),("draft",True,"not_tested"))
        with self.assertRaises(ValueError):pk.declare(self.root,n,test="passed",authorized=True)
        b=pk.declare(self.root,n,test="passed",evidence="Abri no jogo",authorized=True);self.assertEqual((b["status"],b["test"],b["evidence"]),("candidate_for_review","passed","Abri no jogo"));self.assertEqual(json.loads((z.parent/"release-receipt.json").read_text())["status"],"candidate_for_review");self.assertIn("candidate for human",(z.parent/"INSTALL_AND_RELEASE.md").read_text())
        self.assertEqual(z.read_bytes(),raw);self.assertEqual(pk.verify(self.root,n)["status"],"ok");c=pk.check(self.root,n);now=pk.listing(self.root)["packages"][0];self.assertEqual((now["checked"]["at"],now["checked"]["status"],now["reviewed"]),(c["at"],"ok",True))
        raw=bytearray(raw);raw[len(raw)//2]^=1;z.write_bytes(raw);pk.check(self.root,n);now=pk.listing(self.root)["packages"][0];self.assertEqual((now["checked"]["status"],now["reviewed"],now["status"]),("damaged",True,"candidate_for_review"))
        with self.assertRaisesRegex(ValueError,"damaged"):pk.declare(self.root,n,reviewed=False,authorized=True)
        p=pk.remove_plan(self.root,n);pk.remove(self.root,n,approve=p["approve"],authorized=True);self.assertEqual(pk._state(self.root)["packages"],{})
        (self.root/pk.STATE).write_text("{");self.assertEqual(self.pack()["checked"]["status"],"ok")
        with self.assertRaisesRegex(ValueError,"authorization"):pk.declare(self.root,n,reviewed=True,authorized=False)
    def test_rights_are_declared_later(self):
        n=self.pack(self.entry(rights="undeclared"),human_review=True,tests=[{"name":"Uso","status":"passed","evidence":"x"}])["name"];r=pk.declare(self.root,n,right="original",why="Fiz tudo.",authorized=True);self.assertEqual((r["rights"],r["right"],r["said"],r["status"]),(True,"original","Fiz tudo.","candidate_for_review"))
        with self.assertRaises(ValueError):pk.declare(self.root,n,right="mine",why="x",authorized=True)
    def test_the_copy_is_shown_first_and_the_zip_can_go_alone(self):
        n=self.pack()["name"];plan=pk.export_plan(self.root,n,str(self.away));self.assertEqual((len(plan["all"]["files"]),plan["all"]["to"],plan["all"]["taken"],Path(plan["zip"]["to"]).name),(5,str(self.away/n),0,n+".zip"));self.assertEqual(list(self.away.iterdir()),[])
        a=pk.export(self.root,n,self.away,authorized=True);b=pk.export(self.root,n,self.away,what="zip",authorized=True);c=pk.export(self.root,n,self.away,what="zip",authorized=True);self.assertEqual(sorted(p.name for p in self.away.iterdir()),[n,n+" (2).zip",n+".zip"]);self.assertEqual(a["files"],5)
        self.assertEqual((self.away/(n+" (2).zip")).read_bytes(),(self.away/(n+".zip")).read_bytes());self.assertTrue(zipfile.is_zipfile(b["path"]));again=pk.export_plan(self.root,n);self.assertEqual((again["why"],again["folder"],again["all"]["taken"],again["zip"]["taken"]),("last",str(self.away),1,2))
        row=pk.listing(self.root)["packages"][0];self.assertEqual((row["exports"],row["exported"]["path"],row["exported"]["what"]),(3,c["path"],"zip"))
        for bad in (self.root,Path("x"),self.base/"no"):
            with self.assertRaises(ValueError):pk.export_plan(self.root,n,bad)
        with self.assertRaises(ValueError):pk.export(self.root,n,self.away,what="x",authorized=True)
    def test_the_window_asks(self):
        with patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"h")}):
            s=Service();self.addCleanup(s.close);pid=s.project_open(str(self.root))["id"]
            def call(m,yes=True,**p):r=answer(s,json.dumps({"id":1,"method":m,"params":{"project":pid,**p,**({"confirmed":True} if METHODS[m].changes and yes else {})}}));return r.get("result",r.get("error"))
            e=self.entry();self.assertEqual(call("packages.draft",files=[{"job":e["job"],"output":e["output"]}])["kind"],"report");n=call("packages.make",manifest=test_v370.manifest(),files=[e])["name"];self.assertEqual(call("packages.declare",False,package=n,reviewed=True)["code"],"needs_confirmation");self.assertTrue(call("packages.declare",package=n,reviewed=True)["reviewed"]);self.assertEqual(call("packages.export-plan",package=n,folder=str(self.away))["why"],"chosen");self.assertEqual(call("packages.verify",package=n)["status"],"ok")
for name in [n for n in dir(test_v370.Packages) if n.startswith("test_") and n not in Draft.__dict__]:setattr(Draft,name,None)  # they ran in test_v370
del name

if __name__=="__main__":unittest.main()
