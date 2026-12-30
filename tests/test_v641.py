"""QA 6.13, 6.27 and issue 69: a question that the records of the project answer needs no model, and a small question asks for no team."""
import json,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
from reverseforge import guide,knowledge,localask,mcp_server,notes,outline,projects,artifacts
from tests.test_v311 import Case
from tests.test_v502 import GuideTests as _Guide
OWNER="Liste, em até cinco linhas, a evidência de engenharia reversa já registrada neste projeto, com o arquivo e a função citada. Use apenas a memória existente, sem consultar arquivos, sem pesquisar na internet, sem executar tarefas ou comandos e sem alterar nada."
BOTH=[{"id":"claude","provider":"claude"},{"id":"codex","provider":"codex"}]

class ReadTests(unittest.TestCase):
    def see(self,t):r=localask.look(t);return r["intent"],r["about"]
    def test_the_question_of_the_owner(self):
        r=localask.look(OWNER);self.assertEqual((r["intent"],r["about"],r["limits"],r["only"],r["most"],r["names"],r["unread"]),("lookup","notes",["change","files","internet","run"],"notes",5,[],[]))
    def test_what_is_only_a_look(self):
        for t,about in (("Quais tarefas falharam?","jobs"),("Quantos arquivos tem o projeto?","files"),("Liste os arquivos .dll","files"),("Quais são as pendências? Não use a internet.","notes"),("what notes do we have?","notes"),("O que já sabemos sobre InflateState? Mostre as notas","notes"),("sem consultar arquivos, internet ou comandos, mostre as decisões","notes")):
            with self.subTest(t):self.assertEqual(self.see(t),("lookup",about))
    def test_what_needs_more_is_never_called_a_look(self):
        for t,intent in (("Explique o que a função faz","question"),("Liste as evidências e explique qual importa","question"),("Quais evidências não foram aceitas?","question"),("Quais arquivos são texturas?","question"),("Por que o jogo trava?","question"),("Analise o executável e descubra como ele salva","investigate"),("Quais funções ainda não foram analisadas?","investigate"),("Liste os arquivos .dll e remova os repetidos","do"),("Criar duas notas curtas","do"),("Corrija o erro sem alterar a janela","do"),("Fazer:\n1. a\n2. b\n3. c\n4. d","do"),("Olá","do")):
            with self.subTest(t):self.assertEqual(self.see(t)[0],intent)
    def test_limits_of_the_person(self):
        for t,limits in (("Liste as notas sem usar IA",["ai"]),("Corrija o bug, sem alterar a interface e sem usar a internet",["change","internet"]),("List the notes without opening files, do not run commands",["files","run"]),("Não quero perder nada. Liste as notas",[])):
            with self.subTest(t):self.assertEqual(localask.look(t)["limits"],limits)

class AnswerTests(_Guide):
    def noted(self):self.indexed();self.e=self.entry("demo.Player");return guide.note(self.root,"observed","jump takes a number and a text",self.e)
    def test_every_row_says_where_it_comes_from(self):
        n=self.noted();r=localask.answer(self.root,OWNER);row=r["rows"][0];self.assertEqual((r["local"],r["total"],r["of"],r["several"],r["waiting"]),(True,1,1,[],0))
        self.assertEqual({k:row[k] for k in ("id","text","name","program","entry","index","run","place")},{"id":n["id"],"text":"jump takes a number and a text","name":"demo.Player","program":"mod.jar","entry":self.e,"index":n["source"]["index"],"run":n["source"]["run"],"place":"ok"})
    def test_no_evidence_is_an_answer(self):
        notes.add(self.root,"decision","BC7 for color");r=localask.answer(self.root,OWNER);self.assertEqual((r["local"],r["total"],r["rows"]),(True,0,[]));self.assertEqual(localask.answer(self.root,"Quais decisões temos?")["total"],1)
    def test_several_notes_about_one_place_are_pointed_out(self):
        a=self.noted();b=guide.note(self.root,"inferred","jump takes nothing",self.e);notes.add(self.root,"observed","no place");r=localask.answer(self.root,OWNER);self.assertEqual(r["total"],3);self.assertEqual([sorted(x) for x in r["several"]],[sorted([a["id"],b["id"]])]);self.assertEqual({x["text"]:x["place"] for x in r["rows"]}["no place"],"none")
    def test_a_place_that_is_gone_and_a_note_that_waits(self):
        self.noted();notes.propose(self.root,"NOTE (observed): only proposed",by="codex",source=None)
        for p in knowledge._indexes(self.root):p.unlink()
        r=localask.answer(self.root,OWNER);self.assertEqual((r["total"],r["rows"][0]["place"],r["waiting"]),(1,"gone",1));self.assertEqual(localask.answer(self.root,"Mostre as evidências propostas")["rows"][0]["text"],"only proposed")
    def test_a_name_and_the_most_rows(self):
        self.noted()
        for i in range(7):notes.add(self.root,"observed",f"fact {i} of inflate_fast")
        r=localask.answer(self.root,OWNER);self.assertEqual((r["total"],len(r["rows"])),(8,5));self.assertEqual(localask.answer(self.root,"Quais evidências temos sobre inflate_fast?")["total"],7);r=localask.answer(self.root,"Quais evidências temos sobre outra_coisa?");self.assertEqual((r["total"],r["of"]),(0,8))
    def test_files_and_jobs(self):
        self.put("mod.jar");self.put("game.exe",b"MZ");self.assertEqual(localask.answer(self.root,"Quantos arquivos tem o projeto?")["total"],2);self.assertEqual([x["name"] for x in localask.answer(self.root,"Liste os arquivos .exe")["rows"]],["game.exe"]);self.assertEqual(localask.answer(self.root,"Quais tarefas falharam?")["rows"],[])
    def test_nothing_is_written(self):
        self.noted();look=lambda:sorted((str(p),p.stat().st_mtime_ns) for p in self.root.rglob("*") if p.is_file());was=look();localask.answer(self.root,OWNER);localask.pack(self.root,OWNER,1500);self.assertEqual(was,look())
    def test_agents_learn_the_function_and_the_file_without_a_tool(self):
        n=self.noted();line=f"(index entry {self.e} of {n['source']['index']}, run {n['source']['run']}: demo.Player in mod.jar)";self.assertIn(line,notes.told(self.root));self.assertIn(line,mcp_server._told(self.root)[0]["text"])
    def test_the_pack_has_a_limit_and_says_what_is_left(self):
        for i in range(30):notes.add(self.root,"observed",f"{i} "+"x"*400)
        t,here,every=localask.pack(self.root,OWNER,1500);self.assertEqual((here<30,every),(True,30));self.assertLess(len(t),1500+len(localask.PACK)+200);self.assertIn(f'shown="{here}" of="30"',t)
for _n in dir(_Guide):  # only the helpers of the other tests, not the tests
    if _n.startswith("test_") and _n not in vars(AnswerTests):setattr(AnswerTests,_n,None)
del _Guide

class SendTests(Case):
    def texts(self):return [r["text"] for r in self.log("claude") if "text" in r]
    def test_the_window_asks_and_nobody_is_called(self):
        notes.add(self.root,"observed","Header has 128 bytes");r=self.call("notes.ask",project=self.p,text=OWNER);self.assertEqual((r["local"],r["rows"][0]["text"]),(True,"Header has 128 bytes"));self.assertEqual(self.log("claude"),[]);self.assertFalse(self.call("notes.ask",project=self.p,text="Oi")["local"])
    def test_an_agent_that_gets_only_the_notes_has_no_tool(self):
        notes.add(self.root,"observed","Header has 128 bytes");c=self.chat();started=[]
        from reverseforge import agents
        real=agents.Turn.__init__
        def seen(self,profile,s,*a,**k):started.append(s);real(self,profile,s,*a,**k)
        with patch.object(agents.Turn,"__init__",seen):
            self.say(c,OWNER,only="notes");e,_,_=self.follow(c);self.assertEqual(e[0]["only"],"notes");first=self.texts()[0];self.assertEqual(first.count("Header has 128 bytes"),1);self.assertIn("<records shown=\"1\" of=\"1\">",first);self.assertNotIn("The tools named reverseforge",first)
            self.assertEqual({k:started[0][k] for k in ("mode","project","jobs","commands")},{"mode":"chat","project":None,"jobs":[],"commands":False})
            self.say(c,"Oi");self.follow(c);self.assertIsNotNone(started[1]["project"]);self.assertIn("The tools named reverseforge",self.texts()[1])  # the settings of the conversation stayed, and now it learns them
            self.say(c,"Oi");self.follow(c);self.assertNotIn("<reverseforge>",self.texts()[2])
    def test_only_the_notes_goes_with_nothing_else(self):
        c=self.chat()
        with self.assertRaises(ValueError):self.say(c,"Oi",only="files")
        with self.assertRaisesRegex(ValueError,"without files"):self.s.chats.send(self.root,c,"Oi",["A-"+"0"*16],only="notes")

class TeamTests(Case):
    def ask(self,goal,files=()):return self.s.teams.propose(self.root,goal,list(files),BOTH)
    def test_a_question_needs_one_agent_once(self):
        r=self.ask(OWNER);self.assertEqual((r["local"],r["intent"],r["members"],r["rounds"],r["minutes"],r["answers"],r["tokens"]),(True,"lookup",{"build":"claude"},1,15,{"least":1,"most":1},50000));self.assertEqual(r["limits"],["change","files","internet","run"])
        r=self.ask("Por que o jogo trava quando abro o inventário?");self.assertEqual((r["local"],r["members"],r["rounds"]),(False,{"build":"claude"},1));self.assertFalse(self.ask(OWNER,["A-"+"0"*16])["local"])
    def test_work_keeps_its_team(self):
        r=self.ask("Faça duas coisas:\n- ler o arquivo\n- escrever o resumo");self.assertEqual((r["local"],r["intent"],r["members"],r["tokens"]),(False,"do",{"build":"claude","review":"codex"},None))
if __name__=="__main__":unittest.main()
