"""v3.8.0: conversations are found, put away and deleted; every account has a name of its own. The programs are stand-ins."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v311
from reverseforge import agents,artifacts,chats,projects
from reverseforge.studio import Service

class Base(test_v311.Case):
    def made(self,title,said="Olá",profile="claude",**kw):
        c=self.chat(profile);self.say(c,said,**kw);self.follow(c);self.call("chats.update",project=self.p,chat=c,title=title);return c
    def plan(self,*ids):return self.call("chats.remove-plan",project=self.p,chats=list(ids))
    def remove(self,*ids,approve=None):return self.call("chats.remove",project=self.p,chats=list(ids),approve=approve or self.plan(*ids)["approve"])
    def ids(self):return {c["id"] for c in self.call("chats.list",project=self.p)["chats"]}
    def folders(self,c):return self.root/"private/agents"/c,self.root/"runs/agents"/c
    def tree(self,*skip):return {p.relative_to(self.base).as_posix():p.read_bytes() for p in self.base.rglob("*") if p.is_file() and not any(s in p.as_posix() for s in (*skip,".lock","log.jsonl","private/usage/"))}

class Remove(Base):
    def test_only_the_history_and_its_copies_go(self):
        f=self.base/"nota.txt";f.write_text("texto anexado");i=self.call("files.import",project=self.p,path=str(f))["id"];a=self.made("Primeira",files=[i]);b=self.made("Segunda",files=[i]);private,work=self.folders(a)
        self.assertEqual(len(list((work/"attachments").rglob("*.txt"))),1);p=self.plan(a);self.assertEqual((p["remove"][0]["attachments"],p["remove"][0]["title"],p["kept"]),(1,"Primeira",[]));self.assertGreater(p["bytes"],100);before=self.tree(a)
        r=self.remove(a);self.assertEqual((r["removed"],r["kept"],r["unfinished"]),([a],[],[]));self.assertFalse(private.exists());self.assertFalse(work.exists());self.assertEqual(self.ids(),{b});self.assertEqual(self.tree(a),before);self.assertEqual(f.read_text(),"texto anexado")
        with self.assertRaisesRegex(ValueError,"Unknown conversation"):self.say(a,"x")
    def test_what_the_agent_wrote_stays(self):
        a=self.made("Uma");w=self.folders(a)[1];(w/"sub").mkdir(parents=True,exist_ok=True);(w/"sub/resultado.md").write_text("meu");p=self.plan(a)["remove"][0];self.assertEqual((p["written"],Path(p["folder"])),(1,w));self.remove(a);self.assertEqual((w/"sub/resultado.md").read_text(),"meu");self.assertEqual(self.ids(),set())
    def test_the_list_must_be_the_one_that_was_shown(self):
        a=self.made("Uma");p=self.plan(a)["approve"];b=self.made("Outra")
        for ids,approve in (([a],"0"*12),([a,b],p),([b],p)):
            with self.assertRaisesRegex(ValueError,"list changed"):self.remove(*ids,approve=approve)
        self.say(a,"mais");self.follow(a)
        with self.assertRaisesRegex(ValueError,"list changed"):self.remove(a,approve=p)
        self.assertEqual(self.ids(),{a,b});self.assertEqual(len(self.remove(a,b)["removed"]),2)
        with self.assertRaises(ValueError):self.s.chats.remove(self.root,[a],p,authorized=False)
        for bad in (["../x"],[],["C-"+"0"*16]):
            with self.assertRaises(ValueError):self.call("chats.remove-plan",project=self.p,chats=bad)
    def test_not_while_it_answers_here_or_in_another_window(self):
        a=self.made("Uma");p=self.plan(a)["approve"];fd=projects.open_lock(self.folders(a)[0]/"turn.lock");self.assertTrue(projects.lock_file(fd,wait=False))
        try:r=self.remove(a,approve=p);self.assertEqual((r["removed"],r["kept"][0]["why"]),([],"running"))
        finally:os.close(fd)
        c=self.chat();self.say(c,"SLOW");x=self.plan(c,a);self.assertEqual([(k["id"],k["why"]) for k in x["kept"]],[(c,"running")]);self.assertEqual([k["id"] for k in x["remove"]],[a]);self.assertIsNone(self.plan(c)["approve"]);self.call("chats.stop",project=self.p,chat=c);self.follow(c);self.assertEqual(self.remove(c)["removed"],[c]);self.assertEqual(self.ids(),{a})
    def test_a_team_that_has_not_ended_keeps_its_conversations(self):
        a=self.made("Execução")
        with patch.object(type(self.s.teams),"holding",return_value={a}):self.assertEqual(self.plan(a)["kept"][0]["why"],"team")
        t=self.root/"private/agents"/("T-"+"0"*16);t.mkdir()
        for state,held in (("paused",{a}),("ready",{a}),("accepted",set()),("closed",set())):
            with self.subTest(state),patch.object(self.s.teams,"_load",return_value={"state":state,"chats":{"build":a,"review":None}}):self.assertEqual(self.s.teams.holding(self.root),held)
    def test_an_interrupted_removal_is_finished_by_the_next_one(self):
        a=self.made("Uma");b=self.made("Outra");own=self.s.chats._clear
        with patch.object(self.s.chats,"_clear",return_value=False):self.assertEqual(self.remove(a)["unfinished"],[a])
        self.assertEqual(self.ids(),{b});self.assertEqual(self.call("chats.list",project=self.p)["damaged"],0);self.assertTrue(self.folders(a)[0].exists());self.assertEqual(self.remove(b)["unfinished"],[]);self.assertFalse(self.folders(a)[0].exists())
    @unittest.skipIf(os.name=="nt","links need rights on Windows")
    def test_a_link_is_not_followed(self):
        a=self.made("Uma");out=self.base/"fora";out.mkdir();(out/"x").write_text("fica");private,work=self.folders(a);work.mkdir(parents=True,exist_ok=True);os.symlink(out,work/"attachments");os.symlink(out,private/"atalho");self.remove(a);self.assertEqual((out/"x").read_text(),"fica");self.assertTrue((work/"attachments").is_symlink());self.assertFalse(private.exists())

class Find(Base):
    def search(self,t):return self.call("chats.search",project=self.p,text=t)
    def test_title_and_words_without_accents(self):
        a=self.made("Compressão BC7",'A "Ação" do motor com barra \\ e linha\nnova');b=self.made("Outra","nada aqui")
        for t in ("compressao","COMPRESSÃO","acao","AÇÃO",'"ação"',"barra \\ e"):
            with self.subTest(t):self.assertEqual(set(self.search(t)["found"]),{a})
        r=self.search("motor com")["found"][a];self.assertEqual(r["in"],"text");self.assertIn("do motor com barra",r["text"]);self.assertEqual(self.search("kind")["found"],{});self.assertEqual(self.search("zzz"),{"found":{},"partial":False})
        with patch.object(self.s.chats,"SEARCH_SECONDS",-1):self.assertTrue(self.search("motor")["partial"])
        with self.assertRaises(ValueError):self.search("  ")
        self.call("chats.archive",project=self.p,chats=[a],archived=True);self.assertEqual(set(self.search("acao")["found"]),{a})
    def test_many_at_once(self):
        a,b,c=(self.made(x) for x in "abc");self.assertEqual(self.call("chats.archive",project=self.p,chats=[a,b],archived=True),{"changed":2});at=lambda:{x["id"] for x in self.call("chats.list",project=self.p)["chats"] if x["archived"]};self.assertEqual(at(),{a,b});self.call("chats.archive",project=self.p,chats=[a],archived=False);self.assertEqual(at(),{b})
        with self.assertRaises(ValueError):self.call("chats.archive",project=self.p,chats=[c,"C-"+"0"*16],archived=True)
        self.assertEqual(at(),{b})

class Names(Base):
    def names(self,s=None):return {a["id"]:a["name"] for a in (s or self.s).agent_list()["accounts"]}
    def test_every_account_can_be_renamed(self):
        more=self.call("agents.add",provider="codex",title="Pessoal")["id"];c=self.made("Conversa");before=self.tree("home/agents/names.json","home/agents/profiles.json");marks=self.call("agents.marks")
        old=next(a for a in self.s.agent_list()["accounts"] if a["id"]=="claude")
        for i,n in (("claude","Conta do trabalho"),("codex","ChatGPT Plus"),(more,"  Minha   conta ")):self.call("agents.rename",profile=i,title=n)
        want={"claude":"Conta do trabalho","codex":"ChatGPT Plus","agy":"Antigravity",more:"Minha conta"};self.assertEqual(self.names(),want);self.assertEqual(self.tree("home/agents/names.json","home/agents/profiles.json"),before);now=self.call("agents.marks");self.assertEqual(now["marks"],marks["marks"]);self.assertNotEqual(now["names"],marks["names"])
        new=next(a for a in self.s.agent_list()["accounts"] if a["id"]=="claude");self.assertEqual({**old,"name":None},{**new,"name":None});self.assertEqual(self.call("chats.list",project=self.p)["chats"][0]["account"],"Conta do trabalho");self.assertEqual(self.call("chats.list",project=self.p)["consent"]["claude"] is None,False)
        again=Service();self.addCleanup(again.close);self.assertEqual(self.names(again),want);self.say(c,"continua");self.assertEqual(self.follow(c)[2]["state"],"done")
    def test_names_that_cannot_be(self):
        for i,n in (("claude","   "),("claude","codex"),("P-"+"0"*12,"x"),("claude","x"*61),("other","x")):
            with self.subTest(n=n,i=i),self.assertRaises(ValueError):self.call("agents.rename",profile=i,title=n)
        self.call("agents.rename",profile="claude",title="X");self.call("agents.rename",profile="claude",title="Claude Code");self.assertEqual(json.loads((self.base/"home/agents/names.json").read_text()),{})
        (self.base/"home/agents/names.json").write_text("{");self.assertEqual(self.names()["claude"],"Claude Code");self.call("agents.rename",profile="codex",title="Y");self.assertEqual(self.names()["codex"],"Y")
    def test_the_list_of_an_older_studio_still_reads(self):
        i=self.call("agents.add",provider="claude",title="Um")["id"];self.call("agents.rename",profile="claude",title="Principal");self.call("agents.rename",profile=i,title="Dois");d=json.loads((self.base/"home/agents/profiles.json").read_text());self.assertEqual(d,{"schema_version":1,"profiles":[{"id":i,"provider":"claude","name":"Dois"}]})

if __name__=="__main__":unittest.main()
