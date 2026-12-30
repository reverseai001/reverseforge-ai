"""v6.6.0: from a goal in plain words to findings, how far an analysis went, and what a file of a project is for. Programs and results here are made up; no tool runs."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import test_v25
import test_v450
from test_v25 import call,function
from test_v30 import Studio
from reverseforge import artifacts,explore,filecare,guide,knowledge,notes,outline
from reverseforge.evidence import digest_bytes

ROWS=[function("FUN_10","10",'int FUN_10(void){ if(FUN_20("save.dat",5)) puts("Saved"); return FUN_30("host.example"); }',[call("20","FUN_20"),call("30","FUN_30"),call("60","puts")]),
      function("FUN_20","20",'int FUN_20(char *p,int gold){ h=CreateFileA(p,0x40000000); if(!h){\n puts("Could not save the game");\n } WriteFile(h,&gold,4); }',[call("40","CreateFileA"),call("50","WriteFile"),call("60","puts")]),
      function("FUN_30","30",'int FUN_30(char *n){ s=socket(2,1,0); return connect(s,n,16); }',[call("ext1","socket","call"),call("70","connect")]),
      function("CreateFileA","40","h CreateFileA(void){ return (*IAT)(); }",[call("ext2","CreateFileA")]),
      function("WriteFile","50","b WriteFile(void){ return (*IAT)(); }",[call("ext3","WriteFile")]),
      function("puts","60","int puts(char *s){ return 0; }"),function("connect","70","int connect(void){ return (*IAT)(); }",[call("ext4","connect")])]

CAPS={"engine":None,"tools":{},"packages":{},"ram_bytes":2**36,"disk_free_bytes":2**40,"gpu_check":None,"gpus":[]}
class Guided(test_v25.Knowledge):
    def setUp(self):
        super().setUp();(self.p/"inputs").mkdir(exist_ok=True);raw=test_v450.native(["Gold saved to disk","helper.dll","GOLD: %d"]);(self.p/"inputs/shop.exe").write_bytes(raw);self.sha=digest_bytes(raw)
        artifacts.add(self.p,"inputs/shop.exe",authorized=True,origin="mine");self.file=artifacts._load(self.p)["items"][0]["id"]
    def code(self,name="one",rows=ROWS,**meta):return self.add(name,rows,sha=self.sha,**meta)
    def map(self):
        out=self.p/"runs/map";out.mkdir(parents=True);outline.write(self.p/"inputs/shop.exe",out);return knowledge.add(self.p,out,authorized=True)
    def look(self,goal,subject="",caps=CAPS):return explore.look(self.p,self.file,goal,subject,caps)
    def said(self,r,where):return " | ".join(x["text"] for x in r[where])

class LookTests(Guided):
    def test_nothing_is_made_up_before_an_analysis(self):
        for goal in explore.GOALS:
            r=self.look(goal,"salvar" if goal in explore.WORDY else "");self.assertEqual([x["text"] for x in r["found"]],["É um programa de Windows (PE), 64 bits, nativo: os nomes das funções em geral não estão no arquivo."]);self.assertEqual(r["means"],[]);self.assertIn("falta",self.said(r,"gaps"));self.assertIn(r["next"]["do"],("run","prepare"))
        self.assertEqual([t["job"] for t in self.look("depend")["steps"]],["outline"]);self.assertEqual(self.look("logic")["next"]["do"],"say")
        with self.assertRaisesRegex(ValueError,"Unknown goal"):self.look("everything")
        with self.assertRaisesRegex(ValueError,"200"):self.look("logic","a"*201)
    def test_understand_says_what_it_can_do_and_where(self):
        self.map();self.code();r=self.look("understand");found={x.get("theme"):x for x in r["found"]};self.assertTrue({"net","files"}<=set(found));self.assertNotIn("registry",found)
        self.assertEqual([x["name"] for x in found["files"]["refs"]],["FUN_20"]);self.assertEqual([x["name"] for x in found["net"]["refs"]],["FUN_30"]);self.assertTrue(all(x["certainty"]=="observed" for x in r["found"]))
        self.assertTrue(all(x["certainty"] in ("inferred","hypothesis") for x in r["means"]));self.assertEqual(r["next"]["do"],"read");e=r["next"]["ref"];self.assertEqual(knowledge.show(self.p,e["entry"],binary=e["binary"],run=e["run"])["name"],e["name"])
    def test_a_wish_in_portuguese_finds_code_in_english(self):
        self.code();r=self.look("logic","Onde o jogo salva o ouro?");self.assertEqual(r["next"]["do"],"read");best=r["next"]["ref"];self.assertEqual(best["name"],"FUN_20");self.assertNotIn(";;",best["why"]);self.assertIn("gold",self.said(r,"found"));self.assertEqual([x["certainty"] for x in r["means"]],["hypothesis"])
        r=self.look("feature","conexão com o servidor");self.assertEqual(r["next"]["ref"]["name"],"FUN_30");self.assertIn("FUN_10",[y["name"] for x in r["found"] if x["text"].startswith("Quem usa") for y in x["refs"]])
        r=self.look("logic","dragão");self.assertEqual(r["means"],[]);self.assertIn("Isso não prova que não existe",self.said(r,"gaps"));self.assertNotEqual(r["next"]["do"],"read")
        self.assertIn("comuns demais",self.said(self.look("logic","onde é que"),"gaps"))
    def test_depend_lists_libraries_and_what_is_only_named(self):
        self.map();r=self.look("depend");table=next(x["table"] for x in r["found"] if x.get("table"));self.assertEqual([(x["name"],x["kind"],x["functions"]) for x in table],[("d3d11.dll","system",2)]);self.assertIn("helper.dll",next(x["text"] for x in r["means"] if x["certainty"]=="hypothesis"))
        self.assertIn("enquanto o programa funciona",self.said(r,"gaps"));self.assertEqual(r["next"]["do"],"read")
    def test_words(self):
        w=dict(explore.wanted("Onde fica a função que calcula o preço com desconto?"));self.assertEqual(w["preço"][:3],["preço","price","cost"]);self.assertIn("discount",w["desconto"]);self.assertNotIn("Onde",w);self.assertNotIn("função",w)
    def test_kept_evidence_leads_to_the_report(self):
        self.code();guide.note(self.p,"observed","Grava o ouro","F0002",self.sha);r=self.look("understand");self.assertEqual(r["evidence"],1);t=guide.text(self.p,self.file);self.assertIn("## O que o programa usa",t);self.assertIn("`FUN_20` (entrada F0002)",t);self.assertIn("Nenhum limite foi atingido",t)

    def test_a_result_that_is_ready_but_not_in_the_index_is_brought_first(self):
        steps=explore._steps
        with patch.object(explore,"_steps",lambda goal,s:[{**t,"status":"done"} for t in steps(goal,s)]):
            self.assertEqual(self.look("depend")["next"]["do"],"gather");self.map();self.assertEqual(self.look("depend")["next"]["do"],"read")
    def test_the_same_words_about_two_functions_are_two_notes(self):
        self.code();a=guide.note(self.p,"observed","Abre o arquivo","F0002",self.sha);b=guide.note(self.p,"observed","Abre o arquivo","F0001",self.sha);again=guide.note(self.p,"observed","Abre o arquivo","F0002",self.sha)
        self.assertNotEqual(a["id"],b["id"]);self.assertEqual(again["id"],a["id"]);self.assertEqual(sorted(n["source"]["entry"] for n in notes.show(self.p)["notes"]),["F0001","F0002"])

class CoverageTests(Guided):
    def tones(self,r):return {(x["what"],x["tone"]) for x in r["lines"]}
    def test_three_answers_stay_apart(self):
        whole=[r for r in ROWS];self.code("a",whole);r=explore.coverage(self.p);self.assertEqual(self.tones(r),{("job","ok"),("limit","ok"),("whole","ok")})
        odd=[*ROWS,function("FUN_80","80","",status="error"),function("FUN_90","90","int x(void){ (*p)(); }",partial=True)]
        self.code("b",odd,limit_reached=True);r=explore.coverage(self.p);self.assertIn(("job","ok"),self.tones(r));self.assertIn(("limit","warn"),self.tones(r));self.assertIn(("whole","warn"),self.tones(r));self.assertIn(("whole","info"),self.tones(r));self.assertNotIn(("whole","ok"),self.tones(r));self.assertEqual((r["counts"]["without_code"],r["counts"]["refs_partial"]),(1,1));self.assertEqual((r["more"]["functions"],r["more"]["to"]),(len(odd),6000));self.assertIsNone(explore.coverage(self.p,self.sha,explore.knowledge.overview(self.p)["runs"][0]["run"])["more"])
        self.assertIn("O código está inteiro",next(x["text"] for x in r["lines"] if "ligações" in x["text"]))
        run=explore.knowledge.overview(self.p)["runs"][0]["run"];self.assertEqual(explore.coverage(self.p,self.sha,run)["run"],run)
    def test_a_map_of_a_native_program_has_no_functions_and_says_why(self):
        self.map();r=explore.coverage(self.p);self.assertIn("não lista funções",next(x["text"] for x in r["lines"] if x["what"]=="whole"))
    def test_outside_skips_the_door(self):
        self.code();r=knowledge.outside(self.p,self.sha,knowledge.overview(self.p)["runs"][0]["run"])
        self.assertEqual([n for _,n in r["CreateFileA"]],["FUN_20"]);self.assertEqual([n for _,n in r["socket"]],["FUN_30"])

class FileTests(unittest.TestCase):
    def test_only_what_the_studio_made_is_internal(self):
        role=lambda path,origin:filecare.role({"path":path,"origin":origin})
        self.assertEqual(role("inputs/texture-plans/a.json","Plan of the texture folder x"),"internal");self.assertEqual(role("inputs/texture-plans/a.json","chosen by the person: a.json"),"other")
        self.assertEqual(role("inputs/config.json","chosen by the person: config.json"),"other");self.assertEqual(role("inputs/a.dll",None),"program");self.assertEqual(role("inputs/a.jar",None),"program");self.assertEqual(role("inputs/a.png",None),"image")

class WindowTests(Studio):
    def test_the_window_asks_and_a_job_reports_what_it_wrote(self):
        pid=self.project();src=self.root/"shop.exe";src.write_bytes(test_v450.native(["Gold"]));f=self.ok("files.import",project=pid,path=str(src),confirmed=True)["id"];self.assertEqual(self.ok("files.list",project=pid)["files"][0]["role"],"program")
        r=self.ok("guide.look",project=pid,file=f,goal="depend");self.assertEqual(r["next"]["do"],"run");self.assertEqual(self.ask("guide.look",project=pid,file=f,goal="all")["error"]["code"],"invalid")
        root=self.s.projects.root(pid);out=root/"runs/x";out.mkdir(parents=True);outline.write(src,out);knowledge.add(root,out,authorized=True)
        self.assertEqual(self.ok("knowledge.coverage",project=pid,binary=r["binary"])["kind"],"outline");self.assertEqual(self.ok("guide.look",project=pid,file=f,goal="depend")["next"]["do"],"read")
        d=root/"report.json";d.write_text(json.dumps({"schema_version":1,"input":{"name":"shop.exe","size":5,"format":"PE"},"tools":[],"next_step":"x"}),newline="\n");rows=[{"path":"A-1/report.json","place":str(d),"here":True},{"path":"A-2/report.json","place":str(d),"here":False},{"path":"a.png","place":"","here":True}]
        v=explore.result(root,"J-"+"0"*24,rows);self.assertEqual([(x["about"],x.get("problem")) for x in v],[("inspect",None),("inspect","missing")]);self.assertEqual(v[0]["input"]["name"],"shop.exe");self.assertIn('"next_step"',v[0]["raw"])
        d.write_text("{broken",newline="\n");self.assertEqual(explore.result(root,"J-"+"0"*24,rows)[0]["problem"],"unreadable")

if __name__=="__main__":unittest.main()
