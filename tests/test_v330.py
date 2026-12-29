"""v3.3.0: several agents on one task, and the notes of a project. The two programs are stand-ins, see fake_agent.py."""
import contextlib
import io
import json
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import cli,mcp_server,notes,teams
from test_v311 import Case

class Team(Case):
    MEMBERS={"build":"claude","review":"codex"}
    def allow(self,*who):
        for p in who or ("claude","codex"):self.call("chats.consent",project=self.p,provider=p,allow=True)
    def script(self,p,*rows):(self.states[p]/"answers.json").write_text(json.dumps(rows),encoding="utf-8")
    def make(self,goal="WRITE two notes",**kw):kw.setdefault("members",self.MEMBERS);kw.setdefault("mode","autonomous");return self.call("teams.create",project=self.p,goal=goal,**kw)["id"]
    def do(self,what,t,**kw):return self.call("teams."+what,project=self.p,team=t,**kw)
    def see(self,t):return self.do("show",t)["team"]
    def wait(self,t,most=60):
        end=time.monotonic()+most
        while (v:=self.see(t))["here"] or v["state"]=="running":self.assertLess(time.monotonic(),end,v);time.sleep(0.05)
        return v
    def go(self,t,**kw):self.assertEqual(self.do("start",t,**kw)["status"],"started");return self.wait(t)
    def rows(self,t,what=None):return [r for r in self.do("show",t)["log"] if what in (None,r["what"])]
    def texts(self,p):return [r["text"] if p=="claude" else r["params"]["input"][0]["text"] for r in self.log(p) if ("text" in r if p=="claude" else r.get("method")=="turn/start")]
OK="Nothing wrong found.\nVERDICT: APPROVE";BAD="note1.txt has no title.\n\nVERDICT: CHANGES"

class FlowTests(Team):
    def test_plan_build_review_check_accept(self):
        self.allow();self.script("codex","1. Write the notes.\nNOTE (hypothesis): Two notes are enough.",BAD,OK,OK);self.script("claude","Wrote note0.txt and note1.txt.","Added what was missing.");t=self.make(members={"plan":"codex","build":"claude","review":"codex","check":"codex"});v=self.go(t)
        self.assertEqual((v["state"],v["next"]),("plan_ready","plan"));self.assertIn("1. Write the notes.",v["plan"]);self.assertRaisesRegex(ValueError,"decision",self.do,"start",t);self.assertEqual(self.texts("claude"),[])
        self.do("plan",t,agree=True,text="Keep them short");v=self.go(t);self.assertEqual((v["state"],v["round"],v["problem"]),("ready",2,None));self.assertTrue(v["other_provider"]);self.assertEqual([f["path"] for f in v["result"]],["note0.txt","note1.txt"])
        self.assertEqual([r["what"] for r in self.rows(t)],["created","started","step","plan","plan_agreed","started","step","built","step","verdict","step","built","step","verdict","step","verdict"])
        one,two=self.texts("claude");self.assertIn("Keep them short",one);self.assertIn("<findings>\nOl",two.replace("Olá, mundo.\n\n","Ol"));self.assertIn("note1.txt has no title",two)
        review=self.texts("codex")[1];self.assertIn("<file name=\"note0.txt\"",review);self.assertIn("Wrote note0.txt",review)
        # The reviewer was asked to WRITE too, as the task says so. It may not, and nobody was asked.
        self.assertEqual([p.name for c,p in ((r,self.root/"runs/agents"/v["chats"][r]) for r in ("review","check","plan")) for p in p.iterdir()],[])
        r=self.do("accept",t);self.assertEqual([f["path"] for f in r["files"]],["note0.txt","note1.txt"]);self.assertTrue(any(f["path"].startswith("inputs/note") for f in self.call("files.list",project=self.p)["files"]));self.assertEqual(self.see(t)["state"],"accepted");self.assertRaises(ValueError,self.do,"start",t)
        n=self.call("notes.list",project=self.p)["notes"];self.assertEqual([(x["kind"],x["text"],x["state"],x["by"]) for x in n],[("hypothesis","Two notes are enough.","proposed","codex")])
    def test_only_a_clear_verdict_counts(self):
        for text,v in (("VERDICT: APPROVE","approve"),("ok\n**VERDICT: CHANGES**\n\n","changes"),("VERDICT: APPROVE\nBut one thing is open.","unclear"),("I would say VERDICT: APPROVE","unclear"),("VERDICT: APPROVE or VERDICT: CHANGES","unclear"),("approve","unclear"),("","unclear")):self.assertEqual(teams.verdict(text),v,text)
        self.allow();self.script("codex","All good!");v=self.go(self.make());self.assertEqual((v["state"],v["reason"],v["next"]),("paused","unclear","review"));self.assertRaisesRegex(ValueError,"no approved",self.do,"accept",v["id"])
        self.script("codex",OK);self.assertEqual(self.go(v["id"])["state"],"ready");self.assertEqual(len(self.texts("claude")),1)
    def test_rounds_end(self):
        self.allow();self.script("codex",*[BAD]*3);t=self.make(rounds=1);v=self.go(t);self.assertEqual((v["state"],v["reason"],v["round"]),("paused","rounds",2));self.assertRaisesRegex(ValueError,"another one",self.do,"start",t);v=self.go(t,rounds=1);self.assertEqual((v["reason"],v["round"]),("rounds",3))
    def test_time_ends(self):
        self.allow();self.script("codex",BAD,OK);t=self.make(minutes=5);real=teams.time.time;jump=[0]
        def later():return real()+jump[0]
        send=self.s.chats.send
        def slow(*a,**k):r=send(*a,**k);jump[0]+=200;return r
        with patch.object(teams.time,"time",later),patch.object(self.s.chats,"send",slow):v=self.go(t)
        self.assertEqual((v["state"],v["reason"]),("paused","time"));self.assertGreaterEqual(v["used_seconds"],300);self.assertEqual(self.go(t,minutes=30)["state"],"ready")
    def test_the_person_wants_something_else(self):
        self.allow();self.script("codex",OK,OK);t=self.make();self.assertEqual(self.go(t)["state"],"ready");self.do("change",t,text="Say hello in both");self.assertRaises(ValueError,self.do,"accept",t);self.assertEqual(self.go(t)["round"],2);self.assertIn("Say hello in both",self.texts("claude")[1]);self.do("finish",t);self.assertRaises(ValueError,self.do,"start",t);self.assertEqual(self.do("show",t)["team"]["state"],"closed")
    def test_another_plan(self):
        self.allow();self.script("claude","Plan A","Plan B");t=self.make(goal="Think",members={**self.MEMBERS,"plan":"claude"});self.go(t);self.assertRaisesRegex(ValueError,"differently",self.do,"plan",t,agree=False);self.do("plan",t,agree=False,text="Smaller");v=self.go(t);self.assertIn("Plan B",v["plan"]);self.assertIn("Smaller",self.texts("claude")[1])

class SafetyTests(Team):
    def test_a_file_that_changed_after_the_review(self):
        self.allow();self.script("codex",OK);t=self.make();v=self.go(t);p=self.root/"runs/agents"/v["chats"]["build"]/"note1.txt";p.write_text("other");self.assertRaisesRegex(ValueError,"changed after the review",self.do,"accept",t);self.assertEqual(self.call("files.list",project=self.p)["files"],[]);self.assertEqual(self.see(t)["state"],"ready")
    def test_a_file_that_changed_during_the_review(self):
        self.allow();self.script("codex",OK);t=self.make();send=self.s.chats.send
        def change(root,chat,text,files=(),handed=(),**kw):
            r=send(root,chat,text,files,handed=handed,**kw)
            if handed:handed[0][1].write_text("later")
            return r
        with patch.object(self.s.chats,"send",change):v=self.go(t)
        self.assertEqual((v["state"],v["reason"],v["next"]),("paused","changed","review"))
    def test_files_that_a_reviewer_cannot_see(self):
        self.allow();self.script("codex",OK);t=self.make();hand=self.s.teams._hand
        def more(root,chat):(root/"runs/agents"/chat/"a.bin").write_bytes(b"\0\1");return hand(root,chat)
        with patch.object(self.s.teams,"_hand",more):v=self.go(t)
        self.assertIn("a.bin",self.texts("codex")[0]);self.assertNotIn("a.bin",[f["path"] for f in v["result"]]);self.assertEqual(self.do("accept",t)["left_out"],["a.bin"])
    def test_an_older_permission_is_asked_again(self):
        self.allow();p=self.root/"private/agents/consent.json";d=json.loads(p.read_text());d["data"]=["claude"];p.write_text(json.dumps(d));r=self.do("start",self.make());self.assertEqual((r["status"],r["provider"],r["what"]),("needs_consent","codex","data"));self.assertEqual(self.log("claude"),[])
    def test_an_end_between_two_looks_is_not_an_interruption(self):
        self.allow();self.script("codex",OK);t=self.make();self.go(t);load=self.s.teams._load;first=[1]
        def early(root,ident):
            d=load(root,ident);return {**d,"state":"running"} if first and first.pop() else d  # read just before the work ended
        with patch.object(self.s.teams,"_load",early):self.assertEqual(self.see(t)["state"],"ready")
        c=self.see(t)["chats"]["build"];load=self.s.chats._load;first.append(1)
        def early(root,ident):
            d=load(root,ident);return {**d,"state":"running"} if first and first.pop() else d
        with patch.object(self.s.chats,"_load",early):self.assertEqual(self.call("chats.show",project=self.p,chat=c)["chat"]["state"],"done")
    def test_consent_comes_first(self):
        self.allow("claude");t=self.make();r=self.do("start",t);self.assertEqual((r["status"],r["provider"]),("needs_consent","codex"));self.assertEqual((self.log("claude"),self.see(t)["state"]),([],"new"))
        self.allow();self.script("codex",OK)
        send=self.s.chats.send
        def gone(root,chat,text,files=(),handed=(),**kw):
            if handed:self.call("chats.consent",project=self.p,provider="codex",allow=False)
            return send(root,chat,text,files,handed=handed,**kw)
        with patch.object(self.s.chats,"send",gone):v=self.go(t)
        self.assertEqual((v["state"],v["reason"]),("paused","consent"));self.assertEqual(self.texts("codex"),[])
    def test_limit_of_a_subscription_changes_no_account(self):
        self.allow();t=self.make(goal="LIMIT");v=self.go(t);self.assertEqual((v["state"],v["reason"],v["next"]),("paused","limit","build"));self.assertEqual(self.log("codex"),[]);self.assertEqual(v["members"],self.MEMBERS)
        # By hand, another agent goes on and gets the files made so far.
        (self.root/"runs/agents"/v["chats"]["build"]/"half.txt").write_text("half done");self.do("member",t,role="build",profile="codex");self.assertFalse(self.see(t)["other_provider"]);v=self.go(t);self.assertEqual(v["reason"],"limit");self.assertIn("half done",self.texts("codex")[0])
    def test_stop_and_close(self):
        self.allow();t=self.make(goal="SLOW");self.do("start",t);end=time.monotonic()+20
        while not self.texts("claude"):self.assertLess(time.monotonic(),end);time.sleep(0.05)
        for f in (lambda:self.do("finish",t),lambda:self.do("start",t),lambda:self.do("member",t,role="review",profile="claude")):self.assertRaisesRegex(ValueError,"working",f)
        self.do("stop",t);v=self.wait(t);self.assertEqual((v["state"],v["reason"]),("paused","stopped"));self.assertEqual(self.log("codex"),[]);self.do("start",t);time.sleep(0.5);self.s.close();v=self.wait(t);self.assertEqual(v["state"],"paused");self.assertRaisesRegex(ValueError,"closing",self.do,"start",t)
    def test_an_engine_that_ended_in_the_middle(self):
        self.allow();self.script("codex",OK);t=self.make();p=self.root/"private/agents"/t/"team.json";d=json.loads(p.read_text());d["state"]="running";p.write_text(json.dumps(d));self.assertEqual(self.see(t)["state"],"interrupted");self.assertEqual(self.go(t)["state"],"ready")
    def test_changes_of_the_builder_are_asked_in_assisted_mode(self):
        self.allow();self.script("codex",OK);t=self.make(mode="assisted");self.do("start",t);end=time.monotonic()+30;seen=0
        while self.see(t)["here"]:
            v=self.see(t);self.assertLess(time.monotonic(),end)
            if v["asks"]:
                c=v["chats"]["build"];live=self.call("chats.show",project=self.p,chat=c)["live"]
                for q in live["asks"] if live else []:seen+=1;self.call("chats.answer",project=self.p,chat=c,question=q,allow=True)
            time.sleep(0.05)
        self.assertEqual((seen,self.see(t)["state"]),(2,"ready"))
    def test_wrong_values(self):
        for kw in ({"goal":" "},{"members":{"review":"claude"}},{"members":{"build":"claude","review":"P-000000000000"}},{"members":{"build":"claude","review":"codex","boss":"codex"}},{"rounds":7},{"minutes":1},{"mode":"chat"},{"jobs":["rm"]},{"files":["A-"+"0"*16]}):
            with self.subTest(kw),self.assertRaises(ValueError):self.make(**kw)
        self.assertRaises(ValueError,self.see,"T-"+"0"*16)

class NoteTests(Team):
    def test_a_person_decides(self):
        a=self.call("notes.add",project=self.p,kind="decision",text="Only  BC7 for color")["id"];n=notes.propose(self.root,"x\nNOTE (observed): Header has 128 bytes.\n- NOTE (todo): Test mipmaps\nNOTE (order): no\nNOTE (todo): "+"y"*600,by="codex",source="T-1");self.assertEqual(len(n),2);self.assertEqual(notes.told(self.root),"- decision: Only BC7 for color")
        self.call("notes.decide",project=self.p,note=n[0],state="accepted");self.call("notes.decide",project=self.p,note=n[1],state="dropped");self.assertIn("observed: Header",notes.told(self.root));self.assertEqual(notes.propose(self.root,"NOTE (todo): Test mipmaps",by="claude",source="T-2"),[n[1]]);self.assertNotIn("mipmaps",notes.told(self.root));self.assertEqual(len(notes.show(self.root)["notes"]),3)
        # Every new conversation gets the accepted ones.
        c=self.chat();self.say(c,"hello");self.follow(c);self.assertIn("<notes>",self.texts("claude")[0]);self.assertIn("Only BC7 for color",self.texts("claude")[0])
        self.call("notes.decide",project=self.p,note=a,state="dropped");self.assertRaises(ValueError,self.call,"notes.decide",project=self.p,note="N-"+"0"*12,state="dropped")
    def test_told_has_a_limit(self):
        for i in range(30):notes.add(self.root,"todo",f"{i} "+"x"*400)
        t=notes.told(self.root);self.assertLessEqual(len(t),notes.TOLD);self.assertTrue(t.startswith("- todo: 29 "))
    def test_mcp_and_commands(self):
        g=mcp_server.Grants();g.allow(self.root,authorized=True);names=lambda:[t["name"] for t in mcp_server._listed(g)];self.assertNotIn("notes",names())
        def run(*a):
            o=io.StringIO()
            with contextlib.redirect_stdout(o):self.assertEqual(cli.main([str(x) for x in a]),0)
            return json.loads(o.getvalue())
        n=run("note-add",self.root,"decision","Keep alpha");self.assertIn("notes",names());r=mcp_server._call(g,{"name":"notes","arguments":{"project":self.p}});self.assertEqual(json.loads(r["content"][0]["text"]),{"notes":[{"kind":"decision","text":"Keep alpha"}]});self.assertEqual(len(run("note-list",self.root,"--state","accepted")["notes"]),1);run("note-decide",self.root,n["id"],"dropped");self.assertNotIn("notes",names())

if __name__=="__main__":unittest.main()
