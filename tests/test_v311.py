"""v3.1.1: conversations of a project. The two programs are stand-ins, see fake_agent.py."""
import errno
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
        for p in (patch.object(agents,"find",lambda p:[sys.executable,str(HERE/"fake_agent.py"),p,str(self.states[p])] if p in self.states else None),patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"home")})):p.start();self.addCleanup(p.stop)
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

class Full:
    """A disk that gets full. `rows` and `thread` say which writes fail; the first bytes of a row still get through."""
    def __init__(self,case,rows=(),thread=False):
        self.rows=rows;self.thread=thread;self.hits=0;opened=Path.open;write=chats.stores._write;full=self
        class Half:
            def __init__(self,f):self.f=f
            def __enter__(self):return self
            def __exit__(self,*_):self.f.close()
            def __getattr__(self,k):return getattr(self.f,k)
            def write(self,b):
                if any(f'"kind": "{k}"'.encode() in bytes(b) for k in full.rows):
                    full.hits+=1;self.f.write(bytes(b)[:9]);raise OSError(errno.ENOSPC,"No space left on device")
                return self.f.write(b)
        def open_(p,mode="r",*a,**k):f=opened(p,mode,*a,**k);return Half(f) if p.name=="events.jsonl" and "a" in mode else f
        def write_(base,path,obj):
            if full.thread and path.name=="thread.json" and (full.thread is True or full.thread in obj.items()):full.hits+=1;raise OSError(errno.ENOSPC,"No space left on device")
            return write(base,path,obj)
        for x in (patch.object(Path,"open",open_),patch.object(chats.stores,"_write",write_)):x.start();case.addCleanup(x.stop)
    def room(self):self.rows=();self.thread=False

class ChatTests(Case):
    def test_nothing_is_sent_before_the_provider_is_allowed(self):
        for p in ("claude","codex"):
            c=self.call("chats.create",project=self.p,profile=p)["id"];self.assertEqual(self.say(c,"oi"),{"status":"needs_consent","provider":p,"what":"all"});self.assertEqual(self.log(p),[]);self.assertEqual(self.call("chats.show",project=self.p,chat=c)["events"],[])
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
            text=x.get("text") or x["params"]["input"][0]["text"];self.assertEqual(x["pictures"],2 if p=="claude" else [True,True]);self.assertIn("n.txt: attachments/",text);self.assertIn("x.dll: 4 bytes",text);self.assertEqual("linha é" in text,p=="codex");self.assertEqual(len(list((self.root/f"runs/agents/{c}/attachments").iterdir())),1)
            c=self.chat(p,mode="chat");self.say(c,"veja",files=ids[2:3]);self.follow(c);x=self.log(p)[-1];self.assertIn("linha é",x.get("text") or x["params"]["input"][0]["text"])
        with self.assertRaises(ValueError):self.say(c,"veja",files=["A-"+"0"*16])
    def test_the_permission_for_jobs_belongs_to_one_conversation(self):
        c=self.chat(jobs=["inspect"]);self.say(c,"JOB");e,_,_=self.follow(c,lambda q:{"allow":False});self.assertEqual([x["what"] for x in e if x["kind"]=="ask"],["job"]);d=json.loads((self.root/f"private/agents/{c}/mcp.json").read_text());self.assertEqual(d["projects"][0]["allow"],["queries","data","take","web","job:inspect"]);self.assertFalse((self.base/"home/mcp.json").exists())
        c=self.chat(engine=False,data=False);self.say(c,"oi");self.follow(c);self.assertFalse((self.root/f"private/agents/{c}/mcp.json").exists());self.assertNotIn("mcp__reverseforge",str(self.log("claude")[-1]["args"]))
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
        self.s.chats._seen("claude",agents.account(self.s.chats.profiles.get("claude"))["who"],{"windows":[{"name":None,"minutes":10080,"used_percent":5,"resets_at":1}],"plan":None,"reached":False,"observed_at":10});c=self.chat();self.say(c,"oi");self.follow(c);w={x["minutes"]:x for x in self.s.chats.usage.read()["claude"]["windows"]};self.assertEqual((w[10080]["observed_at"],w[300]["used_percent"]),(10,42.0));self.assertGreater(w[300]["observed_at"],10)
    def test_accounts_without_an_address(self):
        r=self.call("agents.list")["accounts"];self.assertEqual([(x["id"],x["state"]) for x in r],[("claude","subscription"),("codex","subscription"),("agy","missing")]);self.assertNotIn("@",json.dumps(r));(self.states["claude"]/"account").write_text("none");self.assertEqual(self.call("agents.list",again=True)["accounts"][0]["state"],"signed_out")
        with patch.object(agents,"find",lambda p:None):self.assertEqual([x["state"] for x in self.call("agents.list",again=True)["accounts"]],["missing"]*3)
    def test_accounts_change_only_by_hand(self):
        with self.assertRaises(ValueError):self.call("agents.forget",profile="claude")
        a=self.call("agents.add",provider="codex",title="Outra")["id"];self.assertEqual([x["state"] for x in self.call("agents.list")["accounts"]],["subscription","subscription","missing","signed_out"])
        with patch("webbrowser.open",return_value=True) as page:self.call("agents.login",profile=a)
        self.assertTrue(page.call_args[0][0].startswith("https://auth.openai.com/"));end=time.monotonic()+15
        while self.call("agents.login-state",profile=a)["state"]=="waiting":self.assertLess(time.monotonic(),end);time.sleep(0.05)
        u=self.call("agents.usage",profile=a,ask=True);self.assertEqual([(w["minutes"],w["used_percent"]) for w in u["windows"]],[(300,37),(10080,12)]);self.assertEqual(self.call("agents.usage",profile="codex")["windows"],[]);self.assertEqual(self.call("agents.usage",profile=a)["windows"][0]["used_percent"],37)
        c=self.chat();self.say(c,"SLOW")
        for m in ("agents.logout",):
            with self.assertRaisesRegex(ValueError,"answering"):self.call(m,profile="claude")
        self.call("chats.stop",project=self.p,chat=c);self.follow(c);self.assertEqual(self.call("agents.logout",profile=a)["state"],"signed_out");kept=self.call("agents.forget",profile=a)["kept_folder"];self.assertTrue(Path(kept).is_dir());c=self.chat();self.say(c,"LIMIT");self.assertEqual(self.follow(c)[2]["state"],"limit");self.assertEqual(self.call("chats.show",project=self.p,chat=c)["chat"]["profile"],"claude")
    def test_never_runs_with_older_permissions(self):
        """From the moment when a turn is reserved, its settings cannot change."""
        c=self.chat(mode="autonomous");attach=self.s.chats._attach;seen=[]
        def late(*a):
            with self.assertRaisesRegex(ValueError,"Wait for the answer"):self.call("chats.update",project=self.p,chat=c,settings={"mode":"assisted"})
            seen.append(1);return attach(*a)
        with patch.object(self.s.chats,"_attach",late):self.say(c,"oi")
        self.follow(c);self.assertEqual(seen,[1])
    def allow(self,p,yes):return self.call("chats.consent",project=self.p,provider=p,allow=yes)
    def test_taking_back_the_permission_stops_the_answer(self):
        for p in ("claude","codex"):
            with self.subTest(p):
                c=self.chat(p);self.say(c,"SLOW");self.until_text(c);t=time.monotonic();r=self.allow(p,False);self.assertEqual((r["stopped"],r[p]),(1,None));self.assertLess(time.monotonic()-t,8);self.assertEqual(self.s.chats.runs,{})
                e,_,s=self.follow(c);self.assertEqual((s["state"],e[-1]["state"]),("revoked","revoked"));n=len(self.log(p));self.assertEqual(self.say(c,"mais")["status"],"needs_consent");self.assertEqual(len(self.log(p)),n)
                c=self.chat(p);self.say(c,"WRITE")  # a question is open: nobody can say yes to it any more
                end=time.monotonic()+20
                while not (live:=self.call("chats.show",project=self.p,chat=c)["live"]) or not live["asks"]:self.assertLess(time.monotonic(),end);time.sleep(0.02)
                self.allow(p,False)
                with self.assertRaises(ValueError):self.call("chats.answer",project=self.p,chat=c,question=live["asks"][0],allow=True)
                self.assertEqual(self.call("chats.files",project=self.p,chat=c)["files"],[]);self.assertEqual(self.follow(c)[2]["state"],"revoked")
                other="codex" if p=="claude" else "claude";c=self.chat(other);self.say(c,"SLOW");self.assertEqual(self.allow(p,False)["stopped"],0);self.assertEqual(self.call("chats.show",project=self.p,chat=c)["chat"]["state"],"running");self.call("chats.stop",project=self.p,chat=c);self.follow(c)
    def test_the_answers_stop_even_if_the_no_cannot_be_written(self):
        for p in ("claude","codex"):
            with self.subTest(p):
                c=self.chat(p);self.say(c,"SLOW");self.until_text(c)
                real=chats.stores._write
                def full(root,to,*a,**k):  # only the answer of the person cannot be written: the end of the program can come at the same moment
                    if to.name=="consent.json":raise OSError("disk full")
                    return real(root,to,*a,**k)
                with patch.object(chats.stores,"_write",full),self.assertRaisesRegex(ValueError,"disk full"):self.allow(p,False)
                self.assertEqual(self.follow(c,most=8)[2]["state"],"revoked")
    def lines(self,c):
        """What is really in the file: every line is whole."""
        b=(self.root/chats.FOLDER/c/"events.jsonl").read_bytes();self.assertTrue(b.endswith(b"\n") or not b);return [json.loads(x) for x in b.splitlines()]
    def free(self,c):
        """Nothing holds the conversation, here or in another window."""
        self.assertEqual(self.s.chats.runs,{});fd=chats.Chats()._reserve(self.root/chats.FOLDER/c);self.assertIsNotNone(fd);os.close(fd)
    def test_a_full_disk_at_the_end_blocks_nothing_and_loses_nothing(self):
        full=Full(self)
        for p in ("claude","codex"):
            for rows,thread in ((("end",),False),(("message","end"),False),(("message",),False),(("end",),True),((),("state","done")),((),True),(("session",),False)):
                with self.subTest((p,rows,thread)):
                    full.room();c=self.chat(p);full.rows=rows
                    if thread is True:
                        real=self.s.chats._finish
                        def late(*a):full.thread=True;return real(*a)
                        with patch.object(self.s.chats,"_finish",late):self.say(c,"oi");e,_,s=self.follow(c)
                    else:full.thread=thread;self.say(c,"oi");e,_,s=self.follow(c)
                    self.assertGreater(full.hits,0);self.assertEqual(s["state"],"failed");self.assertEqual((e[-1]["kind"],e[-1]["state"],e[-1]["code"]),("end","failed","storage"));self.assertIn("No space left",e[-1]["text"]);self.free(c);self.lines(c)
                    if rows!=("session",):self.assertEqual([x["text"] for x in e if x["kind"]=="message"][:1],["Olá, mundo."])
                    r=self.call("chats.show",project=self.p,chat=c);self.assertEqual([(x["n"],x["kind"]) for x in r["events"]],[(n,x["kind"]) for n,x in enumerate(e,1)]);self.assertEqual((r["live"],r["total"]),(None,len(e)))
                    self.assertIn(chats.Chats().show(self.root,c)["chat"]["state"],("failed","interrupted"))  # never done, never busy
                    full.room();n=len(self.log(p));self.assertEqual(self.say(c,"mais")["status"],"started");e2,_,s=self.follow(c);self.assertEqual(s["state"],"done")
                    disk=self.lines(c);self.assertEqual([x["kind"] for x in disk],[x["kind"] for x in e2]);self.assertEqual([x["kind"] for x in e2[:len(e)]],[x["kind"] for x in e]);self.assertEqual(self.s.chats.unsaved,{})
                    if p=="codex":self.assertIn("thread/resume",[x.get("method") for x in self.log(p)[n:]])  # it remembers the conversation
    def test_a_part_of_an_answer_survives_a_full_disk(self):
        def run(turn,text,pictures=()):turn.emit("session",id=None,model="x");turn.emit("text",id="1",delta="Metade da ");turn.emit("text",id="1",delta="resposta");turn.emit("end",state="stopped",text=None);turn._tell_end()
        for p in ("claude","codex"):
            c=self.chat(p);full=Full(self,("message","end"),("state","stopped"))
            with patch.object(agents.Turn,"run",run):self.say(c,"oi");e,_,s=self.follow(c)
            self.assertEqual([(x.get("text"),x.get("part")) for x in e if x["kind"]=="message"],[("Metade da resposta",True)]);self.assertEqual((s["state"],e[-1]["code"]),("failed","storage"));self.free(c);self.assertNotIn("Metade",json.dumps(self.lines(c)))
            # Still full: the next message is refused, nothing is sent and nothing is lost.
            n=len(self.log(p))
            with self.assertRaisesRegex(ValueError,"could not be saved"):self.say(c,"mais")
            self.assertEqual(len(self.log(p)),n);self.free(c);self.assertEqual(len(self.call("chats.show",project=self.p,chat=c)["events"]),len(e))
            full.room();self.s.close();self.assertIn("Metade da resposta",[x.get("text") for x in self.lines(c)])  # closing the window saves it too
    def test_room_again_before_the_end(self):
        """The answer stopped at the row that could not be saved. At the end all of it is saved, and it still counts as failed."""
        for p in ("claude","codex"):
            c=self.chat(p);full=Full(self,("message",));real=self.s.chats._finish
            def late(*a):full.room();return real(*a)
            with patch.object(self.s.chats,"_finish",late):self.say(c,"oi");e,_,s=self.follow(c)
            self.assertEqual((s["state"],e[-1]["code"]),("failed","storage"));self.assertIn("No space left",e[-1]["text"]);self.assertEqual(self.s.chats.unsaved,{});disk=self.lines(c);self.assertEqual([x["kind"] for x in disk],[x["kind"] for x in e]);self.assertIn("Olá, mundo.",[x.get("text") for x in disk]);self.free(c)
    def test_a_message_that_cannot_be_saved_is_not_sent(self):
        for rows,thread in ((("user",),False),((),("state","running"))):
            for p in ("claude","codex"):
                c=self.chat(p);full=Full(self,rows,thread)
                with self.assertRaises(ValueError):self.say(c,"oi")
                self.assertEqual((self.log(p),self.lines(c)),([],[]));self.free(c);full.room()
    def test_taking_it_back_in_another_window(self):
        for p in ("claude","codex"):c=self.chat(p);self.say(c,"SLOW");self.until_text(c);chats.Chats().allow(self.root,p,False);self.assertEqual(self.follow(c,most=8)[2]["state"],"revoked")
    def test_taking_it_back_while_a_message_starts(self):
        # Before the program has the message: nothing is sent.
        for p in ("claude","codex"):
            c=self.chat(p);attach=self.s.chats._attach;threads=[]
            def late(*a):
                t=threading.Thread(target=self.allow,args=(p,False));threads.append(t);t.start();run=next(iter(self.s.chats.runs.values()))
                self.assertTrue(run.turn.stop.wait(10));return attach(*a)
            with patch.object(self.s.chats,"_attach",late):self.say(c,"never sent")
            threads[0].join(15);self.assertEqual(self.follow(c)[2]["state"],"revoked");self.assertNotIn("never sent",json.dumps(self.log(p)))
        # At any moment: when the call is back, nothing runs and nothing more is sent.
        for n in range(8):
            c=self.chat();go=threading.Barrier(2);out=[]
            def send():
                go.wait();time.sleep(n*0.03);out.append(self.say(c,"SLOW")["status"])
            t=threading.Thread(target=send);t.start();go.wait();time.sleep(0.09);self.allow("claude",False);sent=len(self.log("claude"));t.join();self.assertIn(out[0],("started","needs_consent"));self.assertEqual(self.s.chats.runs,{});time.sleep(0.15);self.assertEqual(len(self.log("claude")),sent)
    def test_another_window_cannot_change_a_message_that_starts(self):
        """While the files are prepared, the state in the file still says that nothing runs."""
        other=Service();self.addCleanup(other.close);other.project_open(str(self.root))
        for p in ("claude","codex"):
            c=self.chat(p,mode="autonomous");attach=self.s.chats._attach;seen=[]
            def late(*a):
                for more in ({"settings":{"mode":"assisted"}},{"profile":"codex" if p=="claude" else "claude"}):
                    with self.assertRaisesRegex(ValueError,"Wait for the answer"):other.chats.update(self.root,c,**more)
                other.chats.update(self.root,c,title="Outro nome");seen.append(1);return attach(*a)  # a title is not part of an answer
            with patch.object(self.s.chats,"_attach",late):self.say(c,"oi")
            s=self.follow(c)[2];self.assertEqual((seen,s["settings"]["mode"],s["profile"],s["state"]),([1],"autonomous",p,"done"));other.chats.update(self.root,c,settings={"mode":"assisted"})
        # The other way round: a change that was saved before the message got the lock is used by it.
        c=self.chat(mode="autonomous");real=self.s.chats._reserve
        def first(folder):other.chats.update(self.root,c,settings={"mode":"assisted"});return real(folder)
        with patch.object(self.s.chats,"_reserve",first):self.say(c,"WRITE")
        e,_,_=self.follow(c,lambda q:{"allow":False});self.assertIn("ask",self.kinds(e))
    def stuck(self,step="turn/start"):
        """A Codex that hangs in the middle of a call."""
        c=self.chat("codex");(self.states["codex"]/"stuck").write_text(step);n=len(self.log("codex"));self.say(c,"oi");end=time.monotonic()+20
        while not (p:=[r["pid"] for r in self.log("codex")[n:] if r.get("stuck")==step]):self.assertLess(time.monotonic(),end);time.sleep(0.02)
        (self.states["codex"]/"stuck").unlink();return c,p[0]
    def gone(self,pid):
        if os.name=="nt":return True  # the end of the answer already waited for it
        try:os.kill(pid,0);return False
        except ProcessLookupError:return True
    def test_taking_it_back_ends_a_codex_that_hangs(self):
        for step in ("account/read","thread/start","turn/start"):
            with self.subTest(step):
                c,pid=self.stuck(step);t=time.monotonic();r=self.allow("codex",False);self.assertLess(time.monotonic()-t,5);self.assertEqual((r["stopped"],r["pending"]),(1,0));self.assertTrue(self.gone(pid));self.assertEqual(self.follow(c)[2]["state"],"revoked")
                c,pid=self.stuck(step);r=chats.Chats().allow(self.root,"codex",False);self.assertEqual((r["stopped"],r["pending"]),(1,0));self.assertTrue(self.gone(pid));self.assertEqual(self.follow(c)[2]["state"],"revoked")  # from another window
    def test_an_end_that_is_not_confirmed_is_told_as_pending(self):
        real=agents._end
        for p in ("claude","codex"):
            c=self.chat(p);self.say(c,"SLOW");self.until_text(c);turn=self.s.chats.runs[(str(self.root),c)].turn;hold=threading.Event()
            def end(q,*a):
                if q is turn.p:hold.wait(20)
                real(q,*a)
            other=chats.Chats()
            with patch.object(agents,"_end",end),patch.object(chats.Chats,"PATIENCE",0.5):
                for x in (self.s.chats,other):r=x.allow(self.root,p,False);self.assertEqual((r["stopped"],r["pending"]),(0,1))
                self.assertEqual(self.call("chats.show",project=self.p,chat=c)["chat"]["state"],"running");hold.set();self.assertEqual(self.follow(c)[2]["state"],"revoked")
            r=self.allow(p,False);self.assertEqual((r["stopped"],r["pending"]),(0,0))
    def test_a_new_permission_does_not_revive_an_older_answer(self):
        for p in ("claude","codex"):
            c=self.chat(p);self.say(c,"SLOW");self.until_text(c);other=chats.Chats()
            with patch.object(other,"PATIENCE",0):other.allow(self.root,p,False)
            other.allow(self.root,p,True);self.assertEqual(self.follow(c,most=8)[2]["state"],"revoked");self.say(c,"oi");self.assertEqual(self.follow(c)[2]["state"],"done")
            self.say(c,"SLOW");self.until_text(c);self.allow(p,True);time.sleep(1.5);self.assertEqual(self.call("chats.show",project=self.p,chat=c)["chat"]["state"],"running")  # allowed twice changes nothing
            self.call("chats.stop",project=self.p,chat=c);self.follow(c)
        c,pid=self.stuck();other=chats.Chats()
        with patch.object(other,"PATIENCE",0):self.assertEqual(other.allow(self.root,"codex",False)["pending"],1)
        other.allow(self.root,"codex",True);self.assertEqual(self.follow(c,most=8)[2]["state"],"revoked");self.assertTrue(self.gone(pid))
    def test_attachments_are_new_and_checked_for_each_message(self):
        src=self.base/"n.txt";src.write_text("o texto certo",encoding="utf-8");i=self.call("files.import",project=self.p,path=str(src))["id"];recorded=next(self.root.glob("inputs/n.txt"));c=self.chat();work=self.root/f"runs/agents/{c}/attachments"
        self.say(c,"a",files=[i]);self.follow(c);first=next(work.rglob("*.txt"));first.write_text("changed by the agent");self.say(c,"b",files=[i]);self.follow(c)
        told=self.log("claude")[-1]["text"].split("n.txt: ")[1].strip();now=self.root/f"runs/agents/{c}"/told;self.assertNotEqual(now,first);self.assertEqual(now.read_text(encoding="utf-8"),"o texto certo")
        # A second message during an answer changes nothing.
        self.say(c,"SLOW");state=lambda:(sorted(work.rglob("*")),self.kinds(self.call("chats.show",project=self.p,chat=c)["events"]).count("user"));before=state()  # the answer itself goes on writing
        for s in (self.s.chats,chats.Chats()):
            with self.assertRaisesRegex(ValueError,"still answering"):s.send(self.root,c,"x",[i])
        self.assertEqual(state(),before);self.assertEqual(before[1],3);self.call("chats.stop",project=self.p,chat=c);self.follow(c)
        # The recorded file is not what it was: refused, and the conversation is free again.
        recorded.write_text("other bytes");n=self.call("chats.show",project=self.p,chat=c)["total"]
        with self.assertRaisesRegex(ValueError,"changed after"):self.say(c,"x",files=[i])
        r=self.call("chats.show",project=self.p,chat=c);self.assertEqual((r["total"],r["live"],r["chat"]["state"]),(n,None,"stopped"));self.assertEqual(list((self.root/f"private/agents/{c}").glob("files-*")),[])
        recorded.write_text("o texto certo",encoding="utf-8")
        if os.name!="nt":
            work.rename(work.with_name("moved"));(self.base/"away").mkdir();work.symlink_to(self.base/"away")
            with self.assertRaisesRegex(ValueError,"Symlinks"):self.say(c,"x",files=[i])
            self.assertEqual(list((self.base/"away").iterdir()),[]);work.unlink()
        self.say(c,"x",files=[i]);self.assertEqual(self.follow(c)[2]["state"],"done")
    def test_closing_the_window_ends_the_program(self):
        c=self.chat();self.say(c,"SLOW")
        self.until_text(c)
        t=time.monotonic();run=next(iter(self.s.chats.runs.values()));self.s.close();self.assertLess(time.monotonic()-t,3);self.assertIsNotNone(run.turn.p.poll());self.assertEqual(self.call("chats.show",project=self.p,chat=c)["chat"]["state"],"stopped")

if __name__=="__main__":unittest.main()
