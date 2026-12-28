"""v3.1.2: accounts change only between answers, and usage belongs to who is signed in. The two programs are stand-ins."""
import json
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v311
from reverseforge import agents
from reverseforge.studio import Service

class AccountTests(test_v311.Case):
    def setUp(self):
        super().setUp();p=patch("webbrowser.open",return_value=True);p.start();self.addCleanup(p.stop)
    def until(self,f,most=20):
        end=time.monotonic()+most
        while not f():self.assertLess(time.monotonic(),end);time.sleep(0.02)
    def login(self,p):self.call("agents.login",profile=p);self.until(lambda:self.call("agents.login-state",profile=p)["state"]!="waiting");self.assertEqual(self.call("agents.login-state",profile=p)["state"],"done")
    def state(self,p):return next(a["state"] for a in self.call("agents.list",again=True)["accounts"] if a["id"]==p)
    def become(self,p,who):(self.states[p]/"who").write_text(who)
    def numbers(self,p,**kw):return [(w["minutes"],w["used_percent"]) for w in self.call("agents.usage",profile=p,**kw)["windows"]]
    def other(self):s=Service();self.addCleanup(s.close);return s
    def test_no_change_during_an_answer(self):
        for p in ("claude","codex"):
            with self.subTest(p):
                c=self.chat(p);self.say(c,"SLOW");self.until_text(c)
                for s in (self.s,self.other()):
                    for f in (s.agent_logout,s.agent_login):
                        with self.assertRaisesRegex(ValueError,"answering now"):f(p)
                self.assertEqual(self.state(p),"subscription");self.assertEqual(self.call("chats.show",project=self.p,chat=c)["chat"]["state"],"running");self.call("chats.stop",project=self.p,chat=c);self.follow(c);self.assertEqual(self.call("agents.logout",profile=p)["state"],"signed_out")
        a=self.call("agents.add",provider="claude",title="Outra")["id"];Path(self.s.chats.profiles.get(a)["folder"],"account").write_text("claude.ai");c=self.call("chats.create",project=self.p,profile=a)["id"];self.call("chats.consent",project=self.p,provider="claude",allow=True);self.say(c,"SLOW")
        with self.assertRaisesRegex(ValueError,"answering now"):self.call("agents.forget",profile=a)
        self.call("chats.stop",project=self.p,chat=c);self.follow(c);self.call("agents.forget",profile=a)
    def test_no_answer_during_a_change(self):
        for p in ("claude","codex"):
            with self.subTest(p):
                c=self.chat(p);(self.states[p]/"slow").touch();self.call("agents.login",profile=p);self.until(lambda:any("login" in x for x in self.log(p)))
                for s in (self.s,self.other()):
                    with self.assertRaisesRegex(ValueError,"signing in or out"):s.chat_send(self.p,c,"never sent")
                r=self.call("chats.show",project=self.p,chat=c);self.assertEqual((r["events"],r["live"],r["chat"]["state"]),([],None,"new"));self.assertNotIn("never sent",json.dumps(self.log(p)))
                with self.assertRaisesRegex(ValueError,"answering now, or another window"):self.other().agent_logout(p)
                # Signing out ends the sign-in that waits, which then cannot sign in later.
                t=time.monotonic();self.assertEqual(self.call("agents.logout",profile=p)["state"],"signed_out");self.assertLess(time.monotonic()-t,12);(self.states[p]/"slow").unlink();time.sleep(0.5);self.assertEqual(self.state(p),"signed_out");self.assertEqual(self.call("agents.login-state",profile=p)["state"],None)
                self.login(p);self.assertEqual(self.say(c,"oi")["status"],"started");self.assertEqual(self.follow(c)[2]["state"],"done")
    def test_a_sign_in_that_is_cancelled_or_fails_frees_the_account(self):
        for p in ("claude","codex"):
            c=self.chat(p);(self.states[p]/"slow").touch();self.call("agents.login",profile=p);self.assertEqual(self.call("agents.login",profile=p)["state"],"waiting");self.call("agents.login-cancel",profile=p);x=self.s.logins[p];self.assertTrue(x.done.wait(10));(self.states[p]/"slow").unlink();self.assertEqual(self.call("agents.login-state",profile=p)["state"],"cancelled");self.say(c,"oi");self.follow(c)
        with patch("webbrowser.open",return_value=False),self.assertRaises(ValueError):self.call("agents.login",profile="codex")
        self.say(c,"oi");self.assertEqual(self.follow(c)[2]["state"],"done")
    def test_at_the_same_moment_only_one_wins(self):
        for p in ("claude","codex"):
            for n in range(6):
                (self.states[p]/"account").write_text("claude.ai" if p=="claude" else "chatgpt");c=self.chat(p);go=threading.Barrier(2);got={}
                def run(name,f,wait):
                    go.wait();time.sleep(wait)
                    try:f();got[name]=True
                    except ValueError as e:got[name]=str(e)
                t=[threading.Thread(target=run,args=("send",lambda:self.say(c,"SLOW"),0)),threading.Thread(target=run,args=("logout",lambda:self.call("agents.logout",profile=p),n*0.01-0.01 if n else 0))];[x.start() for x in t];[x.join(30) for x in t]
                e=self.call("chats.show",project=self.p,chat=c)
                if got["logout"] is True:  # first out, then a message: it is refused, or the program finds nobody signed in
                    if got["send"] is True:end=self.follow(c)[0][-1];self.assertEqual((end["state"],end["code"]),("failed","signed_out"))
                    else:self.assertRegex(got["send"],"signing in or out");self.assertEqual(e["events"],[])
                else:self.assertRegex(got["logout"],"answering now");self.assertIs(got["send"],True);self.assertEqual(self.state(p),"subscription");self.call("chats.stop",project=self.p,chat=c);self.follow(c)
    def test_usage_of_one_person_is_never_shown_for_another(self):
        for p,first in (("claude",[(300,42.0)]),("codex",[(300,37),(10080,12)])):
            with self.subTest(p):
                self.become(p,"a@example.com");c=self.chat(p);self.say(c,"oi");self.follow(c);self.assertEqual(self.numbers(p),first)
                self.call("agents.logout",profile=p);self.assertEqual(self.numbers(p),[]);self.become(p,"b@example.com");self.login(p);self.assertEqual(self.numbers(p),[]);self.assertNotIn(p,self.s.chats.usage.read())
                self.say(c,"oi");self.follow(c);self.assertEqual(self.numbers(p),first)
                # Changed in a terminal, so the Studio is not told: the numbers still belong to the one before.
                self.become(p,"c@example.com");self.call("agents.list",again=True);self.assertEqual(self.numbers(p),[]);self.s.chats._seen(p,"somebody",{"windows":[{"name":None,"minutes":60,"used_percent":1,"resets_at":None}],"plan":None,"reached":False,"observed_at":1});self.assertEqual(self.numbers(p),[])
        kept="".join(f.read_text(errors="replace") for f in (self.base/"home/agents").iterdir() if f.is_file());self.assertNotIn("example.com",kept);self.assertNotIn("who",json.dumps(self.call("agents.list")))
    def test_an_answer_that_comes_late_is_not_kept(self):
        real=agents.account;inside=threading.Event();go=threading.Event()
        def late(p):r=real(p);inside.set();go.wait(10);return r
        with patch.object(agents,"account",late):t=threading.Thread(target=self.s._account,args=(self.s.chats.profiles.get("claude"),True));t.start();inside.wait(10)
        self.call("agents.logout",profile="claude");go.set();t.join(10);self.assertEqual(next(a["state"] for a in self.call("agents.list")["accounts"] if a["id"]=="claude"),"signed_out")
    def test_a_limit_ends_with_its_window(self):
        c=self.chat();self.say(c,"LIMIT");self.assertEqual(self.follow(c)[2]["state"],"limit");u=self.call("agents.usage",profile="claude");self.assertTrue(u["reached"]);self.assertEqual(u["windows"][0]["resets_at"],1900000000)
        self.assertTrue(agents.current(u,1899999999)["reached"]);self.assertFalse(agents.current(u,1900000000)["reached"])
        # Another window that is fine does not hide the one that is full.
        who=agents.account(self.s.chats.profiles.get("claude"))["who"];self.s.chats._seen("claude",who,{**agents.claude_limit({"rate_limit_info":{"status":"allowed","rateLimitType":"seven_day","resetsAt":1900500000}})});self.assertTrue(self.call("agents.usage",profile="claude")["reached"])
        self.s.chats._seen("claude",who,agents.claude_limit({"rate_limit_info":{"status":"allowed","rateLimitType":"five_hour","resetsAt":1900000000}}));self.assertFalse(self.call("agents.usage",profile="claude")["reached"])
        x=agents.codex_limits({"rateLimits":{"rateLimitReachedType":"x","primary":{"usedPercent":100,"resetsAt":50},"secondary":{"usedPercent":10,"resetsAt":900}}});self.assertEqual([w.get("reached") for w in x["windows"]],[True,None]);self.assertEqual([agents.current(x,t)["reached"] for t in (49,50)],[True,False])
    def test_jobs_have_the_same_permission_for_both(self):
        for p in ("claude","codex"):
            with self.subTest(p):
                for more,asks in (({"jobs":["inspect"]},["job"]),({"mode":"autonomous","jobs":["inspect"]},["job"]),({"mode":"autonomous","jobs":["inspect"],"ask_jobs":False,"commands":True},["command"])):
                    c=self.chat(p,**more);self.say(c,"JOB SHELL");e,_,s=self.follow(c,lambda q:{"allow":False});self.assertEqual([x["what"] for x in e if x["kind"]=="ask"],asks);self.assertEqual(self.call("chats.files",project=self.p,chat=c)["files"],[])

if __name__=="__main__":unittest.main()
