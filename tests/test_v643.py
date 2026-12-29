"""6.34 to 6.39: a plan for a mod that says something about the wish, without an agent, and starting points that say what they are not."""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from reverseforge import artifacts,modding,modplan,sdk_review,skse_plugin,workshop
from tests.test_v400 import Work
from tests.test_v530 import step

WISH="Quero um aviso quando o peso do inventário estiver perto do limite. Quero poder desligar.\n- Sem mudar o save"

class Words(unittest.TestCase):
    def test_the_draft_is_about_the_wish(self):
        d=modplan.draft(WISH,template="skse",slug="aviso",game="Skyrim SE",version="1.6.1170");text=json.dumps(d,ensure_ascii=False);self.assertEqual(modplan.check(d),d);self.assertEqual(list(d),list(modplan.SECTIONS))
        self.assertEqual((d["behaviour"],d["limits"][0]),(["Quero um aviso quando o peso do inventário estiver perto do limite.","Quero poder desligar."],"Sem mudar o save"))
        for x in ("Um pouco abaixo do limite","Exatamente no limite","Acima do limite","Desligado","não se repete sem parar","versão 1.6.1170","CMake 3.21","build/Release/aviso.dll","src/plugin.cpp: o código","Data/SKSE/Plugins/aviso.dll","O pedido não diz um número","Papyrus","Ninguém pesquisou","Nenhuma equipe de IA"):self.assertIn(x,text)
        self.assertNotIn("O pedido não fala em desligar",text)
    def test_what_the_wish_says_is_not_asked(self):
        d=modplan.draft("Avise com um som acima de 90% do peso",version="1.0",team=True,searched=True);self.assertIn("Começa em 90%",d["settings"][0]);self.assertFalse([x for x in d["open"] if re.search("Qual é|som, ou|pesquisou|equipe",x)]);self.assertTrue([x for x in d["open"] if "desligar" in x])
        self.assertNotIn("Começa",str(modplan.draft("Aviso perto do limite na versão 1.6.1170",version="1.6.1170")["settings"]))  # the version is no limit
    def test_other_wishes_get_other_tests(self):
        a,b,c=(modplan.draft(x)["tests"] for x in ("Corrigir o crash ao abrir o mapa","Dobrar a velocidade do cavalo","Trocar a cor do HUD"));self.assertIn("defeito aparece",a[0]);self.assertTrue([x for x in b if "valor novo" in x]);self.assertTrue([x for x in c if "se lê bem" in x]);self.assertFalse([x for x in [*a,*b,*c] if "limite" in x])
    def test_nothing_is_too_long(self):
        for goal in ("","x"*8000,"\n".join(f"faz {i} aviso limite tecla nova cor corrige aumenta" for i in range(900))):
            for t in (None,*modding.SCAFFOLDS):modplan.check(modplan.draft(goal,template=t,own=["a"*600]*50))
    def test_what_a_person_writes_is_checked(self):
        d=modplan.draft(WISH)
        for bad in ({},{**d,"more":[]},{**d,"tests":"x"},{**d,"tests":["x"*401]},{**d,"tests":["x"]*16},{**d,"tests":["a\nb"]},{**d,"behaviour":[" "]}):
            with self.assertRaises(ValueError):modplan.check(bad)
    def test_the_templates_for_a_game(self):
        f=lambda title="",loaders=(),engines=():modplan.fitting({"loaders":[{"name":x} for x in loaders],"engines":[{"engine":e,"variant":v} for e,v in engines],"game":{"title":title}})
        self.assertEqual((f("The Elder Scrolls V: Skyrim Special Edition"),f("",["SKSE64"]),f("Minecraft"),f("Outro")),(["skse","reshade"],["skse","reshade"],["fabric","reshade"],[]));self.assertEqual(f("",["BepInEx"],[("unity","mono-candidate")])[0],"bepinex");self.assertIn("unity",f("",(),[("unity","source-project")]))

class Files(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.at=Path(t.name)
    def test_every_starting_point_explains_itself(self):
        for k,make in modding.SCAFFOLDS.items():
            if k=="rules-demo":continue
            with self.subTest(k):
                make(self.at/k,"meu_mod",authorized=True);t=(self.at/k/"README.md").read_text(encoding="utf-8");self.assertIn("estrutura inicial",t);self.assertRegex(t,"(?i)ainda não foi|ainda não foram|não no seu");self.assertRegex(t,"(?i)para tirar|desfazer");self.assertNotIn("{slug}",t);self.assertEqual(sdk_review.review(self.at/k,authorized=True)["status"],"descriptor_checked")
    @unittest.skipUnless(shutil.which("cmake") and __import__("os").name=="nt","needs CMake and the compiler of Visual Studio")
    def test_the_commands_of_the_readme_build_the_plugin(self):
        a=self.at/"p";modding.skse_scaffold(a,"meu_mod",authorized=True);lines=[x for x in (a/"README.md").read_text(encoding="utf-8").splitlines() if x.startswith("cmake ")];self.assertEqual(len(lines),2)
        for x in lines:r=subprocess.run(x.split(),cwd=a,capture_output=True,text=True,errors="replace",timeout=300);self.assertEqual(r.returncode,0,r.stdout[-3000:]+r.stderr[-3000:])
        r=skse_plugin.inspect(a/"build/Release/meu_mod.dll",runtime="1.6.1170",authorized=True);self.assertEqual((r["declared"]["name"],[x["version"] for x in r["declared"]["compatible_runtimes"]]),("meu_mod",["1.6.1170"]))

class Plans(Work):
    def planned(self,template="skse",**kw):
        w=self.new(goal=WISH,name="Aviso de peso",way="direct",**kw);v=self.look(w,network=False);return w,self.w("plan",work=w,choice="original",**({"template":template} if template else {}))
    def test_the_plan_goes_with_the_files(self):
        w,p=self.planned();o=self.shown(w)["outline"];self.assertEqual((o["edited"],o["template"],[t["name"] for t in o["tools"]]),([],"skse",["CMake","Compilador C++ da Microsoft"]));self.assertIsNone(o["tools"][1]["found"])
        rows={**o["sections"],"settings":["Limite em porcentagem, começa em 90%"]};r=self.w("outline",work=w,sections=rows);self.assertEqual(r["edited"],["settings"]);self.assertNotEqual(r["plan_id"],p["plan_id"])
        ids=[s["id"] for s in p["steps"]];self.assertRaisesRegex(ValueError,"plan changed",self.w,"approve",work=w,plan=p["plan_id"],steps=ids);self.w("approve",work=w,plan=r["plan_id"],steps=ids);self.w("run",work=w,step=ids[-1]);self.assertRaisesRegex(ValueError,"waits for approval",self.w,"outline",work=w,sections=rows)
        v=self.shown(w);run=v["runs"][-1];at=self.root/run["folder"];t=(at/"PLANO.md").read_text(encoding="utf-8")
        for x in ("# Aviso de peso","> Quero um aviso","Limite em porcentagem, começa em 90%","Você mudou partes dele","Código do pedido: não escrito","Compilação: não testada","Teste no jogo: não feito"):self.assertIn(x,t)
        m=json.loads((at/"mod-manifest.json").read_text(encoding="utf-8"));self.assertEqual((m["runtime_tested"],m["plan"],m["status"]["implementation"],m["status"]["compiled"]),(False,"PLANO.md","not_written","not_tested"));self.assertTrue(all(t["passed"] for t in run["tests"]));self.assertEqual(sdk_review.review(at,authorized=True)["status"],"descriptor_checked")
        self.assertEqual((step(v,"research")["why"],step(v,"file")["why"],step(v,"file")["template"],v["road"]["next"]),("not_searched","only_template","skse","file"))
        made=self.w("templates")["made"];self.assertEqual([(x["folder"],x["template"]) for x in made],[(run["folder"],"skse")]);self.assertIn("PLANO.md",[f["path"] for f in made[0]["files"]])
    def test_own_words_stay_with_a_new_plan_of_the_same_wish(self):
        w,p=self.planned();o=self.shown(w)["outline"]["sections"];self.w("outline",work=w,sections={**o,"tests":["Só este"],"needs":["Nada"]});self.w("plan",work=w,choice="original",template="reshade");n=self.shown(w)["outline"];self.assertEqual((n["sections"]["tests"],n["edited"]),(["Só este"],["tests"]));self.assertIn("ReShade",str(n["sections"]["needs"]))
        self.assertEqual(self.w("outline",work=w)["edited"],[]);self.assertNotEqual(self.shown(w)["outline"]["sections"]["tests"],["Só este"])
        self.w("outline",work=w,sections={**o,"tests":["Só este"]});self.w("update",work=w,fields={"goal":"Outra coisa"});self.look(w,network=False);self.w("plan",work=w,choice="original");self.assertEqual(self.shown(w)["outline"]["sections"]["behaviour"],["Outra coisa"]);self.assertEqual(self.shown(w)["outline"]["edited"],[])
    def test_a_plan_that_nobody_carries_out_says_so(self):
        w,p=self.planned(None,files=self.bring("Jogo.exe"));v=self.shown(w);self.assertEqual((step(v,"file")["why"],step(v,"research")["why"],v["advice"]["unknown"][0]),("not_planned","not_searched","goal_rules"));self.w("approve",work=w,plan=p["plan_id"],steps=[s["id"] for s in p["steps"]][:1]);self.w("run",work=w,step=p["steps"][0]["id"])
        v=self.shown(w);self.assertEqual((step(v,"file")["why"],step(v,"file")["state"]),("nobody_writes","todo"))
    def test_a_mod_that_exists_needs_no_such_plan(self):
        w=self.new(files=self.bring("tex/parede.png"),areas=["textures"],version="1.2");v=self.look(w);self.w("plan",work=w,choice="use",uses=["github:ana/hud"]);self.assertIsNone(self.shown(w)["outline"])
    def test_the_team_gets_the_plan_once(self):
        w,_=self.planned();d=self.shown(w);t=workshop.team_goal(d);self.assertEqual(t.count("Um pouco abaixo do limite"),1);self.assertLess(len(modplan.brief(d["outline"])),2500)
    def test_the_templates_start_with_the_linked_game(self):
        r=self.w("templates");self.assertEqual((r["suggested"],r["fitting"],r["made"]),(None,[],[]))

if __name__=="__main__":unittest.main()
