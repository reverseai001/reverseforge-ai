"""v3.1.1: conversations of a project. The two programs are stand-ins, see fake_agent.py."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import agents,artifacts,chats,projects
from reverseforge.studio import METHODS,Service,answer

class Case(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.base=Path(t.name).resolve();self.states={}
        for p in ("claude","codex"):self.states[p]=self.base/p;self.states[p].mkdir();(self.states[p]/"account").write_text("claude.ai" if p=="claude" else "chatgpt")
        for p in (patch.object(agents,"find",lambda p:[sys.executable,str(HERE/"fake_agent.py"),p,str(self.states[p])]),patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"home")})):p.start();self.addCleanup(p.stop)
        self.s=Service();self.addCleanup(self.s.close);self.p=self.s.project_create(str(self.base),"lab","Lab")["id"];self.root=self.base/"lab"
    def call(self,method,**p):
        r=answer(self.s,json.dumps({"id":1,"method":method,"params":{**p,**({"confirmed":True} if METHODS[method].changes else {})}}))
        if "error" in r:raise ValueError(r["error"]["message"])
        return r["result"]
    def chat(self,profile="claude",**settings):
        self.call("chats.consent",project=self.p,provider=profile,allow=True);return self.call("chats.create",project=self.p,profile=profile,settings=settings)["id"]
    def say(self,c,text,**kw):return self.call("chats.send",project=self.p,chat=c,text=text,**kw)
    def follow(self,c,answers=None,most=40):
        """Reads like the window does, until the answer is complete."""
        since=0;rev=None;out=[];texts=[];end=time.monotonic()+most;done=set()
        while time.monotonic()<end:
            r=self.call("chats.show",project=self.p,chat=c,since=since,wait=5,**({"rev":rev} if rev else {}));out+=r["events"];since=out[-1]["n"] if out else 0;rev=r["live"]["rev"] if r["live"] else None
            if r["live"] and r["live"]["text"]:texts.append(r["live"]["text"])
            for i in r["live"]["asks"] if r["live"] else []:
                if answers and i not in done:done.add(i);self.call("chats.answer",project=self.p,chat=c,question=i,**answers(next(e for e in out if e["kind"]=="ask" and e["id"]==i)))
            if r["live"] is None:return out,texts,r["chat"]
        self.fail("no end")
    def until_text(self,c):
        end=time.monotonic()+20
        while "message" not in self.kinds(self.call("chats.show",project=self.p,chat=c)["events"]):self.assertLess(time.monotonic(),end);time.sleep(0.05)
    def kinds(self,events):return [e["kind"] for e in events]
    def log(self,p):f=self.states[p]/"log.jsonl";return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []

class ChatTests(Case):
    def test_nothing_is_sent_before_the_provider_is_allowed(self):
        for p in ("claude","codex"):
            c=self.call("chats.create",project=self.p,profile=p)["id"];self.assertEqual(self.say(c,"oi"),{"status":"needs_consent","provider":p});self.assertEqual(self.log(p),[]);self.assertEqual(self.call("chats.show",project=self.p,chat=c)["events"],[])
        self.call("chats.consent",project=self.p,provider="claude",allow=True);self.assertEqual(self.say(c,"oi")["status"],"needs_consent")
    def test_a_conversation_is_kept_and_goes_on(self):
        for p in ("claude","codex"):
            c=self.chat(p);self.assertEqual(self.say(c,"  Analise   isto\npor favor ")["status"],"started");e,texts,s=self.follow(c)
            self.assertEqual((s["state"],s["title"],s["started"]),("done","Analise isto por favor",True));self.assertEqual([x["text"] for x in e if x["kind"]=="message"][0],"Olá, mundo.");self.assertEqual([x["n"] for x in e],list(range(1,len(e)+1)))
            self.s=Service();self.say(c,"mais");e2,_,s=self.follow(c);self.assertEqual(s["state"],"done");self.assertEqual(self.kinds(e2).count("user"),2)  # after a restart
            first,second=[x for x in self.log(p) if "text" in x or x.get("method")=="turn/start"][-2:];t=lambda x:x.get("text") or x["params"]["input"][0]["text"];self.assertIn("<reverseforge>",t(first));self.assertEqual(t(second),"mais")
        self.assertEqual(len(self.call("chats.list",project=self.p)["chats"]),2)
    def test_a_change_waits_for_the_person(self):
        for p in ("claude","codex"):
            c=self.chat(p);self.say(c,"WRITE");e,_,s=self.follow(c,lambda q:{"allow":q["title"]=="note0.txt"});self.assertEqual([x["allow"] for x in e if x["kind"]=="asked"],[True,False])
            f=self.call("chats.files",project=self.p,chat=c)["files"];self.assertEqual([x["path"] for x in f],["note0.txt"]);r=self.call("chats.keep",project=self.p,chat=c,path="note0.txt");self.assertTrue((self.root/r["path"]).is_file())
            for bad in ("../../../project.json","../thread.json","nothing.txt"):
                with self.assertRaises(ValueError):self.call("chats.keep",project=self.p,chat=c,path=bad)
    def test_stop_and_only_one_answer_at_a_time(self):
        c=self.chat();self.say(c,"SLOW")
        for f in (lambda:self.say(c,"x"),lambda:self.call("chats.update",project=self.p,chat=c,settings={"mode":"chat"})):
            with self.assertRaises(ValueError):f()
        other=chats.Chats();self.assertEqual(other.list(self.root)["chats"][0]["state"],"elsewhere")
        with self.assertRaisesRegex(ValueError,"another window"):other.send(self.root,c,"x")
        self.until_text(c)
        self.call("chats.stop",project=self.p,chat=c);_,_,s=self.follow(c);self.assertEqual(s["state"],"stopped");self.say(c,"de novo");self.assertEqual(self.follow(c)[2]["state"],"done")
        with self.assertRaises(ValueError):self.call("chats.stop",project=self.p,chat=c)
    def test_attachments(self):
        from PIL import Image
        src=self.base/"src";src.mkdir();Image.new("RGB",(8,8),"red").save(src/"a.png");Image.new("RGB",(8,8),"red").save(src/"b.bmp");(src/"n.txt").write_text("linha é",encoding="utf-8");(src/"x.dll").write_bytes(b"MZ\0\0")
        ids=[self.call("files.import",project=self.p,path=str(src/n))["id"] for n in ("a.png","b.bmp","n.txt","x.dll")]
        for p in ("claude","codex"):
            c=self.chat(p);self.say(c,"veja",files=ids);e,_,_=self.follow(c);self.assertEqual([f["as"] for f in e[0]["files"]],["image","image","text","other"]);x=self.log(p)[-1]
            text=x.get("text") or x["params"]["input"][0]["text"];self.assertEqual(x["pictures"],2 if p=="claude" else [True,True]);self.assertIn("n.txt: attachments/",text);self.assertIn("x.dll: 4 bytes",text);self.assertNotIn("linha",text);self.assertEqual(len(list((self.root/f"runs/agents/{c}/attachments").iterdir())),1)
            c=self.chat(p,mode="chat");self.say(c,"veja",files=ids[2:3]);self.follow(c);x=self.log(p)[-1];self.assertIn("linha é",x.get("text") or x["params"]["input"][0]["text"])
        with self.assertRaises(ValueError):self.say(c,"veja",files=["A-"+"0"*16])
    def test_the_permission_for_jobs_belongs_to_one_conversation(self):
        c=self.chat(jobs=["inspect"]);self.say(c,"JOB");e,_,_=self.follow(c,lambda q:{"allow":False});self.assertEqual([x["what"] for x in e if x["kind"]=="ask"],["job"]);d=json.loads((self.root/f"private/agents/{c}/mcp.json").read_text());self.assertEqual(d["projects"][0]["allow"],["queries","job:inspect"]);self.assertFalse((self.base/"home/mcp.json").exists())
        c=self.chat(engine=False);self.say(c,"oi");self.follow(c);self.assertFalse((self.root/f"private/agents/{c}/mcp.json").exists());self.assertNotIn("mcp__reverseforge",str(self.log("claude")[-1]["args"]))
        c=self.chat(mode="autonomous",jobs=["inspect"],ask_jobs=False);self.say(c,"JOB");e,_,_=self.follow(c);self.assertNotIn("ask",self.kinds(e))
    def test_the_account_stays_with_the_conversation(self):
        c=self.chat("claude",model="opus");r=self.call("chats.update",project=self.p,chat=c,profile="codex");self.assertEqual((r["provider"],r["settings"]["model"]),("codex",None));self.call("chats.consent",project=self.p,provider="codex",allow=True);self.say(c,"oi");self.follow(c)
        with self.assertRaisesRegex(ValueError,"stays with its account"):self.call("chats.update",project=self.p,chat=c,profile="claude")
        self.assertTrue(self.call("chats.update",project=self.p,chat=c,archived=True,title="Outro")["archived"])
    def test_wrong_settings_are_refused(self):
        for s in ({"mode":"root"},{"minutes":0},{"steps":True},{"jobs":["shell"]},{"commands":"yes"},{"model":"--x"},{"unknown":1},{"effort":"HIGH!"}):
            with self.assertRaises(ValueError,msg=str(s)):self.call("chats.create",project=self.p,profile="claude",settings=s)
    def test_an_engine_that_ended_leaves_a_readable_conversation(self):
        c=self.chat();self.say(c,"oi");self.follow(c);f=self.root/f"private/agents/{c}";d=json.loads((f/"thread.json").read_text());d["state"]="running";(f/"thread.json").write_text(json.dumps(d))
        with (f/"events.jsonl").open("ab") as x:x.write(b'{"kind":"mess')
        r=self.call("chats.show",project=self.p,chat=c);self.assertEqual((r["chat"]["state"],r["live"]),("interrupted",None));n=r["total"];self.say(c,"segue");e,_,s=self.follow(c);self.assertEqual(s["state"],"done");self.assertEqual([x["text"] for x in e if x["kind"]=="user"],["oi","segue"]);self.assertEqual(e[n]["n"],n+1)
    def test_usage_keeps_the_time_of_each_window(self):
        self.s.chats._seen("claude",{"windows":[{"name":None,"minutes":10080,"used_percent":5,"resets_at":1}],"plan":None,"reached":False,"observed_at":10});c=self.chat();self.say(c,"oi");self.follow(c);w={x["minutes"]:x for x in self.s.chats.usage.read()["claude"]["windows"]};self.assertEqual((w[10080]["observed_at"],w[300]["used_percent"]),(10,42.0));self.assertGreater(w[300]["observed_at"],10)
    def test_accounts_without_an_address(self):
        r=self.call("agents.list")["accounts"];self.assertEqual([(x["id"],x["state"]) for x in r],[("claude","subscription"),("codex","subscription")]);self.assertNotIn("@",json.dumps(r));(self.states["claude"]/"account").write_text("none");self.assertEqual(self.call("agents.list",again=True)["accounts"][0]["state"],"signed_out")
        with patch.object(agents,"find",lambda p:None):self.assertEqual([x["state"] for x in self.call("agents.list",again=True)["accounts"]],["missing","missing"])
    def test_accounts_change_only_by_hand(self):
        with self.assertRaises(ValueError):self.call("agents.forget",profile="claude")
        a=self.call("agents.add",provider="codex",title="Outra")["id"];self.assertEqual([x["state"] for x in self.call("agents.list")["accounts"]],["subscription","subscription","signed_out"])
        with patch("webbrowser.open",return_value=True) as page:self.call("agents.login",profile=a)
        self.assertTrue(page.call_args[0][0].startswith("https://auth.openai.com/"));end=time.monotonic()+15
        while self.call("agents.login-state",profile=a)["state"]=="waiting":self.assertLess(time.monotonic(),end);time.sleep(0.05)
        u=self.call("agents.usage",profile=a,ask=True);self.assertEqual([(w["minutes"],w["used_percent"]) for w in u["windows"]],[(300,37),(10080,12)]);self.assertEqual(self.call("agents.usage",profile="codex")["windows"],[]);self.assertEqual(self.call("agents.usage",profile=a)["windows"][0]["used_percent"],37)
        c=self.chat();self.say(c,"SLOW")
        for m in ("agents.logout",):
            with self.assertRaisesRegex(ValueError,"answering"):self.call(m,profile="claude")
        self.call("chats.stop",project=self.p,chat=c);self.follow(c);self.assertEqual(self.call("agents.logout",profile=a)["state"],"signed_out");kept=self.call("agents.forget",profile=a)["kept_folder"];self.assertTrue(Path(kept).is_dir());c=self.chat();self.say(c,"LIMIT");self.assertEqual(self.follow(c)[2]["state"],"limit");self.assertEqual(self.call("chats.show",project=self.p,chat=c)["chat"]["profile"],"claude")
    def test_never_runs_with_older_permissions(self):
        c=self.chat(mode="autonomous");attach=self.s.chats._attach
        def late(*a):self.call("chats.update",project=self.p,chat=c,settings={"mode":"assisted"});return attach(*a)
        with patch.object(self.s.chats,"_attach",late),self.assertRaisesRegex(ValueError,"changed just now"):self.say(c,"WRITE")
        self.assertEqual(self.call("chats.show",project=self.p,chat=c)["events"],[]);self.say(c,"oi");self.follow(c)
    def test_closing_the_window_ends_the_program(self):
        c=self.chat();self.say(c,"SLOW")
        self.until_text(c)
        t=time.monotonic();run=next(iter(self.s.chats.runs.values()));self.s.close();self.assertLess(time.monotonic()-t,3);self.assertIsNotNone(run.turn.p.poll());self.assertEqual(self.call("chats.show",project=self.p,chat=c)["chat"]["state"],"stopped")

if __name__=="__main__":unittest.main()
