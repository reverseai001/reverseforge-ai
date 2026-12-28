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
    def test_an_account_without_a_name_gets_no_kept_numbers(self):
        for p in ("claude","codex"):
            with self.subTest(p):
                self.become(p,"");self.assertIsNone(agents.account(self.s.chats.profiles.get(p))["who"])
                with patch.object(agents,"_mark",lambda *_:None):
                    self.s.chats.usage.keep(p,"old",{"windows":[{"name":None,"minutes":60,"used_percent":9,"resets_at":None}],"plan":None,"reached":False,"observed_at":1});c=self.chat(p);self.say(c,"oi");self.follow(c);self.call("agents.list",again=True)
                    self.assertEqual(self.numbers(p),[]);self.assertNotIn(p,self.s.chats.usage.read())
                    if p=="codex":r=self.call("agents.usage",profile=p,ask=True);self.assertEqual((len(r["windows"]),r["source"]),(2,"account/rateLimits/read"));self.assertNotIn(p,self.s.chats.usage.read());self.assertEqual(self.numbers(p),[])
        (self.s.chats.usage.path).write_text(json.dumps({"codex":{"windows":[],"who":None}}));self.assertIsNone(self.s.chats.usage.get("codex",None))
    def test_usage_that_comes_after_a_change_is_not_shown(self):
        c=self.chat("claude");self.say(c,"oi");self.follow(c)
        for p,name,ask in (("codex","usage",True),("claude","usage",False)):
            with self.subTest(p):
                real=getattr(agents,name);inside=threading.Event();go=threading.Event();out=[]
                if ask:late=lambda *a:(r:=real(*a),inside.set(),go.wait(20))[0];where=(agents,name)
                else:
                    kept=self.s.chats.usage.get;late=lambda *a:(r:=kept(*a),inside.set(),go.wait(20))[0];where=(self.s.chats.usage,"get")
                def run():
                    try:out.append(self.call("agents.usage",profile=p,ask=ask))
                    except ValueError as e:out.append(str(e))
                with patch.object(*where,late):
                    t=threading.Thread(target=run);t.start();self.assertTrue(inside.wait(20));self.call("agents.logout",profile=p);self.become(p,"b@example.com");go.set();t.join(20)
                self.assertRegex(str(out[0]),"meanwhile");self.assertNotIn(p,self.s.chats.usage.read())
    def test_two_studios_never_show_usage_of_somebody_who_left(self):
        """Each has its own memory. Nothing is asked again by hand here, and the minute of the kept answer has not passed."""
        other=self.other();other.project_open(str(self.root));a,b=self.s,other
        for p,first in (("claude",[(300,42.0)]),("codex",[(300,37),(10080,12)])):
            for who in ("b@example.com",None,"b@example.com"):
                with self.subTest((p,who)):
                    self.become(p,"a@example.com");(self.states[p]/"account").write_text("claude.ai" if p=="claude" else "chatgpt");b._another(p);c=self.chat(p);self.say(c,"oi");self.follow(c)
                    seen=lambda s:[(w["minutes"],w["used_percent"]) for w in s.agent_usage(p)["windows"]];state=lambda s:next(x["state"] for x in s.agent_list()["accounts"] if x["id"]==p)
                    self.assertEqual((seen(a),seen(b),state(a),state(b)),(first,first,"subscription","subscription"));marks=a.agent_marks()["marks"]
                    b.agent_logout(p);self.assertEqual((state(a),state(b),seen(a),seen(b)),("signed_out","signed_out",[],[]));self.assertNotEqual(a.agent_marks()["marks"][p],marks[p]);self.assertEqual({k:v for k,v in a.agent_marks()["marks"].items() if k!=p},{k:v for k,v in marks.items() if k!=p})
                    if who:
                        self.become(p,who);b.agent_login(p);self.until(lambda:b.agent_login_state(p)["state"]=="done");self.assertEqual((state(a),state(b),seen(a),seen(b)),("subscription","subscription",[],[]))
                    a,b=b,a
    def test_an_answer_on_the_way_when_the_other_studio_changes_the_account(self):
        other=self.other();real=agents.usage;real_account=agents.account
        for again in (False,True):
            with self.subTest(signed_in_again=again):
                (self.states["codex"]/"account").write_text("chatgpt");self.become("codex","a@example.com");inside=threading.Event();go=threading.Event();out=[]
                def late(*a):r=real(*a);inside.set();go.wait(20);return r
                def run():
                    try:out.append(self.s.agent_usage("codex",True))
                    except ValueError as e:out.append(str(e))
                with patch.object(agents,"usage",late):
                    t=threading.Thread(target=run);t.start();self.assertTrue(inside.wait(20));other.agent_logout("codex")
                    if again:self.become("codex","b@example.com");other.agent_login("codex");self.until(lambda:other.agent_login_state("codex")["state"]=="done")
                    go.set();t.join(20)
                self.assertRegex(str(out[0]),"meanwhile");self.assertNotIn("codex",self.s.chats.usage.read())
        # The same for who is signed in: what comes late is not used for the next question.
        (self.states["claude"]/"account").write_text("claude.ai");inside=threading.Event();go=threading.Event()
        def late(p):r=real_account(p);inside.set();go.wait(20);return r
        with patch.object(agents,"account",late):
            t=threading.Thread(target=self.s.agent_list,kwargs={"again":True});t.start();inside.wait(20);time.sleep(0.3)
        other.agent_logout("claude");go.set();t.join(20);self.assertEqual(next(x["state"] for x in self.s.agent_list()["accounts"] if x["id"]=="claude"),"signed_out")
    def test_the_account_is_free_even_if_the_mark_cannot_be_written(self):
        with patch.object(agents.Profiles,"new_mark",side_effect=OSError("disk full")):
            with self.assertRaises(OSError):self.s.agent_logout("claude")
        self.assertEqual(self.state("claude"),"subscription");self.assertEqual(self.other().agent_logout("claude")["state"],"signed_out")
    def test_the_pilot_for_real_programs(self):
        """With the stand-ins, so this checks the pilot and not the programs."""
        import importlib.util
        spec=importlib.util.spec_from_file_location("pilot",Path(__file__).parents[1]/"scripts/agents-pilot.py");m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);texts={"hello":"PILOT","again":"PILOT","write":"PILOTFILE","long":"SLOW"}
        for p in ("claude","codex"):
            with self.subTest(p):
                self.become(p,"a@example.com");said=[];m.pilot(p,texts,said.append);out="\n".join(said)
                for x in ("signed in","in parts","went on","a no stops","a yes allows","every program had ended","official window of 300 minutes"):self.assertIn(x,out)
                self.assertNotIn("example.com",out);(self.states[p]/"account").write_text("none")
                with self.assertRaisesRegex(ValueError,"Sign in"):m.pilot(p,texts,said.append)
    def test_a_full_disk_at_the_end_frees_the_account(self):
        """In both windows, while the disk is still full."""
        other=self.other();other.project_open(str(self.root));full=test_v311.Full(self)
        for p in ("claude","codex"):
            for rows,thread in ((("message","end"),True),(("end",),False)):
                with self.subTest((p,rows)):
                    full.room();self.become(p,"a@example.com");(self.states[p]/"account").write_text("claude.ai" if p=="claude" else "chatgpt");c=self.chat(p);real=self.s.chats._finish
                    def late(*a):full.rows=rows;full.thread=thread;return real(*a)
                    with patch.object(self.s.chats,"_finish",late):self.say(c,"oi");e,_,s=self.follow(c)
                    self.assertGreater(full.hits,0);self.assertEqual((s["state"],e[-1]["code"]),("failed","storage"));self.assertIn(other.chat_show(self.p,c)["chat"]["state"],("interrupted","failed"))
                    self.assertEqual(other.agent_logout(p)["state"],"signed_out");self.login(p);full.room()
                    self.assertEqual(other.chat_send(self.p,c,"mais")["status"],"started");self.until(lambda:other.chat_show(self.p,c)["live"] is None);self.assertEqual(other.chat_show(self.p,c)["chat"]["state"],"done")
                    self.assertEqual(self.say(c,"outra")["status"],"started");self.assertEqual(self.follow(c)[2]["state"],"done");self.assertEqual(self.s.chats.unsaved,{})  # what was kept here is saved, although the other window went on
    def test_the_account_is_free_only_when_the_program_has_ended(self):
        real=agents._end;other=self.other();other.project_open(str(self.root))
        for p in ("claude","codex"):
            for text in ("oi","BREAK","SLOW"):
                with self.subTest((p,text)):
                    (self.states[p]/"account").write_text("claude.ai" if p=="claude" else "chatgpt");c=self.chat(p);hold=threading.Event();inside=threading.Event();turns=[]
                    def end(q,*a):
                        if turns and q is turns[0].p:inside.set();hold.wait(30)
                        real(q,*a)
                    make=agents.Turn
                    def turn(*a):turns.append(make(*a));return turns[0]
                    with patch.object(agents,"_end",end),patch.object(agents,"Turn",turn):
                        self.say(c,text)
                        if text=="SLOW":self.until_text(c);self.call("chats.stop",project=self.p,chat=c)
                        self.assertTrue(inside.wait(20));time.sleep(0.1)
                        for s in (self.s,other):
                            for f in (s.agent_logout,s.agent_login):
                                with self.assertRaisesRegex(ValueError,"answering now"):f(p)
                            with self.assertRaisesRegex(ValueError,"still answering"):s.chats.send(self.root,c,"x")
                        self.assertEqual(self.call("chats.show",project=self.p,chat=c)["chat"]["state"],"running");hold.set();self.follow(c)
                    self.assertIsNotNone(turns[0].p.poll());self.assertEqual(other.agent_logout(p)["state"],"signed_out")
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
