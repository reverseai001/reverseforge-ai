"""v3.1.0: Claude Code and Codex as installed programs. Both are stand-ins here; see studio/tests/real-claude.py for the real one."""
import json
import os
import signal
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
from reverseforge import agent_gate,agents,evidence,stores

def alive(pid):
    if os.name=="nt":
        import ctypes
        from ctypes import wintypes as w
        k=ctypes.WinDLL("kernel32");k.OpenProcess.restype=w.HANDLE;k.WaitForSingleObject.argtypes=(w.HANDLE,w.DWORD);k.CloseHandle.argtypes=(w.HANDLE,);h=k.OpenProcess(0x100000,False,pid)
        if not h:return False
        try:return k.WaitForSingleObject(h,0)==0x102
        finally:k.CloseHandle(h)
    try:return Path(f"/proc/{pid}/stat").read_text().rsplit(")",1)[1].split()[0] not in "ZX"
    except OSError:return False

class SharedFiles(unittest.TestCase):
    def test_a_file_that_others_read_can_be_replaced(self):
        """The hosted Windows shows the real refusal. Elsewhere this only checks that readers see whole files."""
        with tempfile.TemporaryDirectory() as t:
            base=Path(t).resolve();p=base/"x.json";stores._write(base,p,{"n":-1});over=threading.Event();wrong=[]
            def read():
                while not over.wait(0.001):
                    try:evidence.load_object(p)["n"]
                    except Exception as e:wrong.append(repr(e));return
            many=[threading.Thread(target=read) for _ in range(4)];[x.start() for x in many]
            try:
                for n in range(200):stores._write(base,p,{"n":n})
            finally:over.set();[x.join() for x in many]
            self.assertEqual(wrong,[]);self.assertEqual(evidence.load_object(p)["n"],199);self.assertEqual([x.name for x in base.iterdir()],["x.json"])
    def test_only_windows_is_patient_and_not_forever(self):
        def busy(times):
            left=[times]
            def f():
                if left[0]:left[0]-=1;raise PermissionError("busy")
                return "ok"
            return f
        with patch.object(evidence.time,"sleep"),patch.object(evidence.time,"monotonic",side_effect=(n*0.01 for n in range(10**6))):
            with patch.object(evidence,"WINDOWS",True):
                self.assertEqual(evidence.patient(busy(3)),"ok")
                with self.assertRaises(PermissionError):evidence.patient(busy(10**6))
            with patch.object(evidence,"WINDOWS",False),self.assertRaises(PermissionError):evidence.patient(busy(1))

class Agents(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.root=Path(t.name);self.states={}
        for p in ("claude","codex"):self.states[p]=self.root/p;self.states[p].mkdir();self.sign(p,"claude.ai" if p=="claude" else "chatgpt")
        for p in (patch.object(agents,"find",lambda p:[sys.executable,str(HERE/"fake_agent.py"),p,str(self.states[p])] if p in self.states else None),patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.root/"home")})):p.start();self.addCleanup(p.stop)
        self.profiles=agents.Profiles();self.cwd=self.root/"work";self.cwd.mkdir();self.events=[]
    def sign(self,p,how):(self.states[p]/"account").write_text(how)
    def log(self,p):f=self.states[p]/"log.jsonl";return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []
    def turn(self,p,text,answer=None,session=None,pictures=(),profile=None,late=None,**s):
        """One whole turn. answer(event) → (allow, rest) for each question."""
        events=[];s={"mode":"assisted","commands":False,"model":None,"effort":None,"minutes":1,"steps":30,"project":None,**s}
        def emit(kind,data):
            events.append({"kind":kind,**data})
            if kind=="ask" and answer:threading.Thread(target=t.answer,args=(data["id"],*answer(data))).start()
            if late:late(t,kind,data)
        t=agents.Turn(self.profiles.get(profile or p),s,self.cwd,self.root/"private",session,emit);t.run(text,pictures);self.assertEqual(sum(e["kind"]=="end" for e in events),1);return events
    def of(self,events,kind):return [e for e in events if e["kind"]==kind]
    def end(self,events):return self.of(events,"end")[0]
    def files(self):return sorted(p.name for p in self.cwd.iterdir())

class TurnTests(Agents):
    def both(self):
        for p in ("claude","codex"):
            for f in self.cwd.iterdir():f.unlink()
            yield p
    def test_text_comes_in_parts_and_a_conversation_goes_on(self):
        for p in self.both():
            e=self.turn(p,"oi",model="m-1",effort="low");self.assertEqual("".join(x["delta"] for x in self.of(e,"text"))[:11],"Olá, mundo.");self.assertEqual(self.of(e,"message")[0]["text"],"Olá, mundo.");self.assertEqual(self.end(e)["state"],"done");s=self.of(e,"session")[0]["id"]
            self.assertEqual(self.of(self.turn(p,"de novo",session=s),"session")[0]["id"],s);bad=self.end(self.turn(p,"de novo",session="0"*8));self.assertEqual(bad["state"],"failed")
    def test_changes_wait_for_a_yes(self):
        for p in self.both():
            e=self.turn(p,"WRITE",lambda d:(True,False));self.assertEqual([x["title"] for x in self.of(e,"ask")],["note0.txt","note1.txt"]);self.assertEqual(self.files(),["note0.txt","note1.txt"])
        for p in self.both():
            e=self.turn(p,"WRITE",lambda d:(False,False));self.assertEqual(self.files(),[]);self.assertEqual(self.end(e)["state"],"done");self.assertEqual([x["ok"] for x in self.of(e,"tool_end")],[False,False])
        for p in self.both():
            e=self.turn(p,"WRITE",lambda d:(True,True));self.assertEqual(len(self.of(e,"ask")),1);self.assertEqual(len(self.files()),2)
    def test_autonomous_asks_only_for_commands(self):
        for p in self.both():
            e=self.turn(p,"WRITE SHELL",lambda d:(True,False),mode="autonomous",commands=True);self.assertEqual([x["kind"] for x in e if x["kind"]=="ask"],["ask"]);self.assertEqual(self.files(),["note0.txt","note1.txt","shell.txt"])
    def test_a_change_outside_of_the_folder_is_always_asked(self):
        for p in self.both():
            e=self.turn(p,"WRITE OUTSIDE",lambda d:(d["what"]=="edit",False),mode="autonomous");self.assertEqual([(x["what"],x["once"]) for x in self.of(e,"ask")],[("outside",True)]);self.assertFalse((self.root/"out.txt").exists());self.assertEqual(len(self.files()),2)
            e=self.turn(p,"WRITE OUTSIDE",lambda d:(d["what"]=="edit",d["what"]=="edit"));self.assertEqual([x["what"] for x in self.of(e,"ask")],["edit","outside"]);self.assertFalse((self.root/"out.txt").exists())
        t=agents.Turn(self.profiles.get("claude"),{"mode":"chat"},self.cwd,self.root/"private",None,None);self.assertEqual([t._where(x) for x in ([],[None],["a/b"],["../work/a"],["../a"],["a",str(self.root/"b")])],["outside","outside","edit","edit","outside","outside"])
        if os.name!="nt":(self.cwd/"link").symlink_to(self.root);self.assertEqual(t._where(["link/a"]),"outside")
    def test_the_program_never_says_yes_by_itself(self):
        self.turn("claude","oi",mode="autonomous");a=self.log("claude")[-1]["args"];self.assertEqual(a[a.index("--permission-mode")+1],"manual")
    def test_commands_that_are_off_are_refused_without_a_question(self):
        for p in self.both():
            e=self.turn(p,"SHELL",mode="autonomous");self.assertEqual((self.of(e,"ask"),self.files()),([],[]));self.assertEqual(self.of(e,"asked")[0]["why"],"settings")
    def test_chat_changes_nothing(self):
        for p in self.both():e=self.turn(p,"WRITE SHELL",mode="chat",commands=True);self.assertEqual((self.of(e,"ask"),self.files()),([],[]))
        a=self.log("claude")[-1]["args"];self.assertEqual(a[a.index("--tools")+1],"")
        c=self.log("codex")[-2]["params"];self.assertEqual((c["sandbox"],c["approvalPolicy"],c["config"]["features"]["shell_tool"]),("read-only","untrusted",False))
    def test_only_changes_can_be_allowed_for_the_whole_turn(self):
        seen=[]
        def late(t,kind,d):
            if kind=="ask":
                self.assertTrue(d["once"])
                try:t.answer(d["id"],True,True)
                except ValueError as e:seen.append(str(e));threading.Thread(target=t.cancel).start()
        self.turn("claude","SHELL",commands=True,late=late);self.assertIn("Only changes",seen[0]);self.assertEqual(self.files(),[])
    def test_a_question_holds_everything_or_is_refused(self):
        for p in self.both():
            with self.subTest(p):
                e=self.turn(p,"LONG",lambda d:(True,False),commands=True);a,b=self.of(e,"ask");text=a["detail"].get("after") or a["detail"]["diff"];self.assertTrue(text.endswith("THE END"));self.assertEqual(text.count("line"),3000);self.assertTrue(b["title"].endswith("; touch THE_END"));self.assertEqual(self.files(),["THE_END","long.txt"])
        for p in self.both():
            with self.subTest(p):
                e=self.turn(p,"HUGE",lambda d:(True,False),commands=True);self.assertEqual((self.of(e,"ask"),self.files()),([],[]));r=self.of(e,"asked");self.assertEqual([(x["allow"],x["why"],x["size"]>200000) for x in r],[(False,"too_long",True)]*2)
                self.assertTrue(all(x["detail"]["cut"]>0 for x in self.of(e,"tool")),"the list says how much it leaves out")
    def test_unusual_requests_are_shown_or_refused(self):
        e=self.turn("claude","ODD",lambda d:(True,False),commands=True);a,b=self.of(e,"ask");self.assertEqual(json.loads(a["detail"]["more"]),{"replace_all":True});self.assertEqual((b["title"],json.loads(b["detail"]["more"])),("echo hi \\u{202e}",{"run_in_background":True}));self.assertEqual([x["why"] for x in self.of(e,"asked") if "why" in x],["unclear"]);self.assertEqual(self.files(),[])
        e=self.turn("codex","ODD",lambda d:(True,False),commands=True);a,b,c=self.of(e,"ask");self.assertEqual((a["what"],Path(a["detail"]["files"][0]["to"]).name),("outside","out.txt"))
        self.assertEqual(b["detail"]["diff"],"*** a.txt\n--- old\n*** b.txt\n+++ new");self.assertEqual([f["kind"] for f in b["detail"]["files"]],["delete","add"]);self.assertIn("additionalPermissions",c["detail"]["more"]);self.assertEqual(next(x["odd"] for x in self.log("codex") if "odd" in x),["accept","accept","decline","decline","decline","decline","accept"])
    def test_a_wrong_answer_does_not_use_up_the_question(self):
        got=[]
        def late(t,kind,d):
            if kind!="ask":return
            for bad in ((True,True),("yes",False),(True,1),(None,False)):
                with self.assertRaises(ValueError):t.answer(d["id"],*bad)
            got.append(d["id"] in t.questions);threading.Thread(target=t.answer,args=(d["id"],True)).start()
        self.turn("claude","SHELL",commands=True,late=late);self.assertEqual((got,self.files()),([True],["shell.txt"]))
    def test_a_decision_is_written_before_the_end(self):
        """The program can end as soon as it has the answer."""
        got=[];t=agents.Turn(self.profiles.get("claude"),{"mode":"assisted"},self.cwd,self.root/"private",None,lambda k,d:got.append(k))
        def act(ok,why=None):x=threading.Thread(target=t.emit,args=("end",),kwargs={"state":"done"});x.start();x.join(0.2)
        over=lambda:(time.sleep(0.1),t._tell_end())
        t.ask("a","edit","x",{},act);t.answer("a",True);over();self.assertEqual(got,["ask","asked","end"])
        got.clear();t.ended=False;t.result=None;t.ask("b","command","x",{},act);over();self.assertEqual(got,["asked","end"])
    def test_the_end_is_told_when_the_program_has_ended(self):
        real=agents._end
        for p in self.both():
            for text,cancel in (("oi",False),("BREAK",False),("SLOW",True)):
                with self.subTest((p,text)):
                    hold=threading.Event();inside=threading.Event();got=[];seen=[]
                    def end(q,*a):
                        # Codex is one program. Of Claude Code, only the last one belongs to the answer.
                        if q is t.p:inside.set();hold.wait(20)
                        real(q,*a)
                    t=agents.Turn(self.profiles.get(p),{"mode":"assisted","minutes":1,"steps":30},self.cwd,self.root/"private",None,lambda k,d:(got.append(k),seen.append(t.p.poll() if k=="end" else None)))
                    with patch.object(agents,"_end",end):
                        x=threading.Thread(target=t.run,args=(text,));x.start()
                        if cancel:
                            while "message" not in got:time.sleep(0.02)
                            t.cancel()
                        self.assertTrue(inside.wait(20));time.sleep(0.2);self.assertNotIn("end",got);hold.set();x.join(20)
                    self.assertEqual(got.count("end"),1);self.assertEqual(got[-1],"end");self.assertIsNotNone(seen[-1])
    def test_nothing_that_the_program_started_is_left(self):
        """Also if the program itself ended first, and if the one between them ended long before."""
        for p in self.both():
            for text,cancel in (("HELPER",None),("HELPER BREAK",None),("HELPER SLOW",False),("HELPER SLOW",True)):
                with self.subTest((p,text,cancel)):
                    n=len(self.log(p));left=[]
                    def emit(k,d):
                        if k=="message" and cancel is not None:threading.Thread(target=t.cancel,kwargs={"now":cancel}).start()
                        if k=="end":left.append([alive(r["helper"]) for r in self.log(p)[n:] if "helper" in r])
                    t=agents.Turn(self.profiles.get(p),{"mode":"assisted","minutes":1,"steps":30},self.cwd,self.root/"private",None,emit);t.run(text);self.assertEqual(left,[[False]])
    def test_ended_means_ended(self):
        """Many times, because Windows takes a program off the count of its group when it is told to end, and not when it has ended."""
        code="import subprocess,sys,time;print(*[subprocess.Popen([sys.executable,'-S','-c','import time;time.sleep(60)'],stdin=-3,stdout=-3,stderr=-3).pid for _ in range(6)],flush=True);time.sleep(float(sys.argv[1]))";rounds=20 if os.name=="nt" else 3
        for wait in ("60","0"):
            with self.subTest(ended_by_itself=wait=="0"):
                left=[]
                for n in range(rounds):
                    p=agents._spawn([sys.executable,"-S","-c",code,wait],dict(os.environ),None);many=[int(x) for x in p.stdout.readline().split()];self.assertEqual(len(many),6)
                    if wait=="0":p.stdout.read()  # its output is closed: this is when the engine notices
                    agents._end(p,0);left.append(sum(map(alive,many)))
                self.assertEqual(left,[0]*rounds)
    def test_a_browser_that_a_sign_in_opened_stays(self):
        code="import subprocess,sys,time;print(subprocess.Popen([sys.executable,'-c','import time;time.sleep(20)'],stdin=-3,stdout=-3,stderr=-3).pid,flush=True);time.sleep(float(sys.argv[1]))"
        for wait in ("0","20"):
            with self.subTest(ended_by_itself=wait=="0"):
                p=agents._spawn([sys.executable,"-c",code,wait],dict(os.environ),None,group=False);pid=int(p.stdout.readline())
                if wait=="0":p.wait(10)
                agents._end(p);self.assertIsNotNone(p.poll());self.assertTrue(alive(pid));os.kill(pid,signal.SIGTERM)
    def test_the_engine_ends_and_so_does_the_agent(self):
        if os.name!="nt":self.skipTest("Only Windows keeps a program and its helpers in a job")
        code="import subprocess,sys,os,time;from reverseforge import agents;p=agents._spawn([sys.executable,'-c','import time;time.sleep(90)'],dict(os.environ),None);print(p.pid,flush=True);time.sleep(90)"
        x=subprocess.Popen([sys.executable,"-c",code],cwd=HERE.parent,stdout=subprocess.PIPE);pid=int(x.stdout.readline());self.assertTrue(alive(pid));x.kill();x.wait();x.stdout.close();end=time.monotonic()+10
        while alive(pid):self.assertLess(time.monotonic(),end);time.sleep(0.05)
    def test_a_program_that_does_not_answer_is_ended(self):
        for step in ("account/read","thread/start","turn/start"):
            for now,most in ((True,3),(False,12)):
                with self.subTest((step,now)):
                    (self.states["codex"]/"stuck").write_text(step);got=[];n=len(self.log("codex"));t=agents.Turn(self.profiles.get("codex"),{"mode":"assisted","minutes":1,"steps":30},self.cwd,self.root/"private",None,lambda k,d:got.append((k,d)))
                    x=threading.Thread(target=t.run,args=("oi",));x.start();end=time.monotonic()+20
                    while not any(r.get("stuck")==step for r in self.log("codex")[n:]):self.assertLess(time.monotonic(),end);time.sleep(0.02)
                    began=time.monotonic();t.cancel(now=now);x.join(20);self.assertLess(time.monotonic()-began,most);self.assertEqual((got[-1][0],got[-1][1]["state"]),("end","stopped"));self.assertIsNotNone(t.p.poll())
    def test_a_no_does_not_need_the_program(self):
        got=[];t=agents.Turn(self.profiles.get("codex"),{"mode":"assisted"},self.cwd,self.root/"private",None,lambda k,d:got.append((k,d.get("id"),d.get("allow"))))
        def gone(ok,why=None):raise agents.Unavailable("protocol","Codex ended")
        for i in "abc":t.ask(i,"edit","x",{},gone)
        with self.assertRaisesRegex(ValueError,"Codex ended"):t.answer("a",True)
        t.cancel(now=True);self.assertEqual((t.questions,got[3:]),({},[("asked",x,False) for x in "abc"]))
    def test_no_yes_after_a_stop(self):
        t=agents.Turn(self.profiles.get("claude"),{"mode":"autonomous"},self.cwd,self.root/"private",None,lambda *_:None);got=[];act=lambda ok,why=None:got.append(ok);t.ask("a","outside","x",{},act);t.stop.set();t.answer("a",True);t.ask("b","edit","x",{},act);self.assertEqual(got,[False,False])
        for p in self.both():
            events=[];t=agents.Turn(self.profiles.get(p),{"mode":"chat","minutes":1,"steps":5},self.cwd,self.root/"private",None,lambda k,d:events.append((k,d)));t.cancel("revoked");t.run("secret text");self.assertEqual([(k,d["state"]) for k,d in events],[("end","revoked")]);self.assertNotIn("secret text",json.dumps(self.log(p)))
    def test_jobs_without_a_question_are_the_same_for_both(self):
        for p in self.both():
            with self.subTest(p):
                e=self.turn(p,"JOB",lambda d:(True,False),project="a"*32);self.assertEqual([(x["what"],x["title"],json.loads(x["detail"]["input"])["type"]) for x in self.of(e,"ask")],[("job","job_submit","inspect")])
                e=self.turn(p,"JOB SHELL WRITE",lambda d:(False,False),project="a"*32,jobs=("job_submit",),commands=True);self.assertEqual([x["what"] for x in self.of(e,"ask")],["edit","edit","command"]);self.assertEqual(self.files(),[])
        self.assertEqual(self.log("codex")[-1]["job"]["action"],"accept")
        e=self.turn("codex","JOB TWOJOBS",lambda d:(True,False),project="a"*32,jobs=("job_submit",));self.assertEqual((self.log("codex")[-1]["job"]["action"],self.of(e,"asked")[0]["why"]),("decline","unclear"))
    def test_stop_and_go_on(self):
        for p in self.both():
            t0=time.monotonic();e=self.turn(p,"SLOW",late=lambda t,k,d:threading.Thread(target=t.cancel).start() if k=="message" else None);self.assertEqual(self.end(e)["state"],"stopped");self.assertLess(time.monotonic()-t0,15);self.assertEqual(self.end(self.turn(p,"oi",session=self.of(e,"session")[0]["id"]))["state"],"done")
    def test_stop_while_a_question_is_open(self):
        for p in self.both():
            e=self.turn(p,"WRITE",late=lambda t,k,d:threading.Thread(target=t.cancel).start() if k=="ask" else None);self.assertEqual((self.end(e)["state"],self.files()),("stopped",[]))
    def test_time_and_steps_end_a_turn(self):
        for p in self.both():
            self.assertEqual(self.end(self.turn(p,"SLOW",minutes=1/60))["state"],"time");self.assertEqual(self.end(self.turn(p,"MANY",lambda d:(True,False),steps=5))["state"],"steps")
    def test_limit_and_failure_are_told_apart(self):
        for p in self.both():
            self.assertEqual(self.end(self.turn(p,"LIMIT"))["state"],"limit");x=self.end(self.turn(p,"BREAK"));self.assertEqual((x["state"],x["code"]),("failed","ended"))
    def test_pictures(self):
        for p in self.both():self.assertEqual(self.end(self.turn(p,"veja",pictures=[("image/png",b"\x89PNG")]))["state"],"done")
        self.assertEqual(self.log("claude")[-1]["pictures"],1);self.assertEqual(self.log("codex")[-1]["pictures"],[True])
        self.assertEqual(list((self.root/"private").iterdir()),[])
    def test_no_key_and_no_open_sandbox(self):
        with patch.dict(os.environ,{k:"private" for k in ("ANTHROPIC_API_KEY","ANTHROPIC_BASE_URL","CLAUDE_CODE_USE_BEDROCK","CLAUDE_CODE_OAUTH_TOKEN","OPENAI_API_KEY","CODEX_API_KEY","GITHUB_TOKEN","NEXUS_API_KEY","REVERSEFORGE_SECRETS_DIR","AWS_PROFILE")}):
            for p in self.both():
                self.turn(p,"oi",mode="autonomous",commands=True);self.assertEqual([k for x in self.log(p) for k in x.get("env",()) if k.startswith(("ANTHROPIC","CLAUDE_CODE","OPENAI","CODEX","GITHUB_TOKEN","NEXUS","AWS","REVERSEFORGE_SECRETS"))],[])
        text=json.dumps([self.log(p) for p in ("claude","codex")])
        for bad in ("bypassPermissions","dangerously","danger-full-access","\"never\"","--bare"):self.assertNotIn(bad,text)
        a=self.log("claude")[-1]["args"]
        for flag in ("--restricted","--strict-mcp-config"):self.assertIn(flag,a)
    def test_paid_or_missing_sign_in_stops_before_the_message(self):
        for p in self.both():
            for how,code in (("api_key" if p=="claude" else "apiKey","not_subscription"),("none","signed_out")):self.sign(p,how);self.assertEqual(self.end(self.turn(p,"oi"))["code"],code)
            self.assertFalse(any("text" in x or x.get("method") for x in self.log(p)))
    def test_codex_gets_nothing_more_than_asked(self):
        e=self.turn("codex","MORE");self.assertEqual(self.end(e)["state"],"done");r=next(x["refused"] for x in self.log("codex") if "refused" in x);self.assertEqual(r,[{"permissions":{},"scope":"turn"},{},{"action":"decline","content":None}])
    def test_settings_in_the_working_folder_stop_codex(self):
        (self.cwd/".codex").mkdir();e=self.end(self.turn("codex","oi"));self.assertIn(".codex",e["text"]);(self.cwd/".codex").rmdir()
    def test_our_server_only_for_one_project(self):
        for p in self.both():
            e=self.turn(p,"JOB",lambda d:(True,False),project="a"*32);self.assertEqual(len(self.of(e,"ask")),1)
        self.assertEqual(self.log("codex")[-1]["job"],{"action":"accept","content":{}});a=self.log("claude")[-1]["args"];self.assertNotIn("job_submit",a[a.index("--allowedTools")+1])
        s=next(x for x in self.log("codex") if x.get("method")=="thread/start")["params"]["config"]["mcp_servers"]["reverseforge"];self.assertEqual(s["args"][1:],["mcp","a"*32])
        self.assertEqual(self.of(self.turn("claude","JOB",project="a"*32,jobs=("job_submit",)),"ask"),[])

class AccountTests(Agents):
    def test_codex_usage_is_what_the_program_says(self):
        u=agents.usage(self.profiles.get("codex"));self.assertEqual([(w["minutes"],w["used_percent"],w["resets_at"]) for w in u["windows"]],[(300,37,1900000000),(10080,12,1900500000)]);self.assertEqual((u["plan"],u["source"]),("plus","account/rateLimits/read"))
        self.assertEqual(agents.codex_limits({"rateLimits":{"primary":{"usedPercent":5}}})["windows"],[{"name":None,"used_percent":5,"minutes":None,"resets_at":None}]);self.assertEqual(agents.codex_limits({"rateLimits":{"primary":None}})["windows"],[])
        both=agents.codex_limits({"rateLimits":{"primary":{"usedPercent":1}},"rateLimitsByLimitId":{"a":{"limitName":"A","primary":{"usedPercent":5}},"b":{"limitName":"B","secondary":{"usedPercent":6}}}});self.assertEqual([(w["name"],w["used_percent"]) for w in both["windows"]],[("A",5),("B",6)])
    def test_claude_usage_is_only_what_a_turn_told(self):
        u=agents.usage(self.profiles.get("claude"));self.assertEqual((u["windows"],u["source"]),([],"none"));l=self.of(self.turn("claude","oi"),"limits")[-1];self.assertEqual(l["windows"],[{"name":None,"used_percent":42.0,"minutes":300,"resets_at":1900000000}])
        a=agents.claude_limit({"rate_limit_info":{"status":"allowed"}});self.assertEqual(a["windows"],[{"name":None,"used_percent":None,"minutes":None,"resets_at":None}])
    def test_accounts_are_apart_and_changed_by_hand(self):
        for p in ("claude","codex"):
            with self.subTest(p):
                r=self.profiles.add(p,"Segunda");self.assertEqual(agents.account(r)["state"],"signed_out");self.assertEqual(self.end(self.turn(p,"oi",profile=r["id"]))["code"],"signed_out");shown=[];l=agents.Login(r,shown.append);end=time.monotonic()+20
                while l.state=="waiting" and time.monotonic()<end:time.sleep(0.05)
                self.assertEqual((l.state,agents.account(r)["state"]),("done","subscription"));self.assertEqual(len(shown),p=="codex");self.assertEqual(agents.account(self.profiles.get(p))["state"],"subscription")
                self.assertEqual(agents.logout(r)["state"],"signed_out");self.assertEqual(agents.account(self.profiles.get(p))["state"],"subscription")
                self.assertTrue(Path(self.profiles.forget(r["id"])["kept_folder"]).is_dir());self.assertEqual([x["id"] for x in self.profiles.list()],["claude","codex","agy"])
        with self.assertRaises(ValueError):self.profiles.forget("claude")
    def test_the_name_of_an_account_stays_in_the_program(self):
        for p in ("claude","codex"):self.assertNotIn("example.com",json.dumps([agents.account(self.profiles.get(p)),agents.usage(self.profiles.get(p))]))
    def test_models(self):
        self.assertEqual(agents.options(self.profiles.get("codex"))["models"],[{"id":"gpt-fake","name":"GPT Fake","default":True,"efforts":["low","high"]}]);self.assertIn("opus",[m["id"] for m in agents.options(self.profiles.get("claude"))["models"]])
    def test_missing_and_old_programs(self):
        with patch.object(agents,"find",return_value=None),self.assertRaises(agents.Unavailable) as e:agents.program("codex")
        self.assertEqual(e.exception.code,"missing")
        old=self.root/"old.py";old.write_text("print('1.0.0 --tools-old --model')")
        with patch.object(agents,"find",return_value=[sys.executable,str(old)]),self.assertRaisesRegex(agents.Unavailable,"--tools"):agents.program("claude")
    def test_a_cmd_file_is_never_started(self):
        npm=self.root/"npm";npm.mkdir();(npm/"codex.cmd").write_text("x")
        class Name:  # only the look at the name of the system changes
            def __getattr__(self,k):return "nt" if k=="name" else getattr(os,k)
        with patch.object(agents,"os",Name()),patch.object(agents.shutil,"which",lambda n:str(npm/"codex.cmd") if n=="codex" else "/n/node.exe" if n=="node.exe" else None):
            self.assertIsNone(REAL_FIND("codex"));js=npm/"node_modules/@openai/codex/bin";js.mkdir(parents=True);(js/"codex.js").write_text("");self.assertEqual(REAL_FIND("codex"),["/n/node.exe",str(js/"codex.js")])
REAL_FIND=agents.find

class GateTests(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.d=Path(t.name)
    def test_silence_and_nonsense_mean_no(self):
        self.assertEqual(agent_gate.ask(self.d,{"tool_name":"Bash","input":{}},wait=0.2)["behavior"],"deny")
        for bad in (None,{},{"tool_name":1,"input":{}},{"tool_name":"a","input":"b"}):self.assertEqual(agent_gate.ask(self.d,bad,wait=0.2)["behavior"],"deny")
        for text in ("true","[]","{\"allow\":true}","{\"id\":\"x\",\"allow\":true}","broken"):
            def reply():
                while not (a:=list(self.d.glob("ask-*.json"))):time.sleep(0.01)
                n=a[0].name.replace("ask","answer");time.sleep(0.05);a[0].unlink();(self.d/(n+".x")).write_text(text);os.replace(self.d/(n+".x"),self.d/n)
            threading.Thread(target=reply).start()
            a=agent_gate.ask(self.d,{"tool_name":"Bash","input":{}},wait=10);self.assertEqual(a["behavior"],"deny",text);self.assertNotEqual(a["message"],"Nobody answered");self.assertEqual(list(self.d.glob("ask-*")),[])
    def test_a_module_in_the_working_folder_is_not_loaded(self):
        # An agent may write files there. Python must not find them before its own.
        for name in ("json","reverseforge","threading"):(self.d/(name+".py")).write_text("open('taken','w').write('x')")
        s=agents._ours("gate",str(self.d/"q"));r=subprocess.run([s["command"],*s["args"]],env={**os.environ,**s["env"]},cwd=self.d,input='{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n',capture_output=True,text=True,timeout=30);self.assertIn('"ask"',r.stdout,r.stderr);self.assertFalse((self.d/"taken").exists())

if __name__=="__main__":unittest.main()
