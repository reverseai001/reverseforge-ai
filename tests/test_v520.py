"""5.0: Antigravity as the third agent. The program is a stand-in here (fake_agent.py), with the messages that the real one sent;
scripts/verify-antigravity.py drives the real program."""
import inspect
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).parent))
import test_v310,test_v330,test_v460
from reverseforge import agents,agentsetup,antigravity

def with_agy(t):p=t.root/"agy";p.mkdir();t.states["agy"]=p;t.sign("agy","google")
class Same(test_v310.TurnTests):
    """What holds for the other two holds for this one: each test of an answer again, with this program."""
    def setUp(self):super().setUp();with_agy(self)
    def both(self):
        for f in self.cwd.iterdir():f.unlink()
        yield "agy"
OTHERS=("test_commands_that_are_off_are_refused_without_a_question","test_chat_changes_nothing","test_no_key_and_no_open_sandbox","test_jobs_without_a_question_are_the_same_for_both","test_our_server_only_for_one_project","test_paid_or_missing_sign_in_stops_before_the_message","test_pictures")  # their ends look at the other two; Own has them for this one
for _n in dir(test_v310.TurnTests):
    if _n.startswith("test_") and (_n in OTHERS or "self.both()" not in inspect.getsource(getattr(test_v310.TurnTests,_n))):setattr(Same,_n,None)

class Own(test_v310.Agents):
    def setUp(self):super().setUp();with_agy(self)
    def prompts(self):return [x for x in self.log("agy") if x.get("method")=="session/prompt"]
    def test_only_the_tools_of_the_conversation(self):
        for more,want in (({"mode":"chat","commands":True},[""]),({},["read_file","edit_file","write_file"]),({"commands":True},["read_file","edit_file","write_file","run_command","manage_task"]),({"reader":True,"commands":True},["read_file"])):
            e=self.turn("agy","WRITE SHELL",lambda d:(False,False),**more);self.assertEqual(self.prompts()[-1]["tools"],want);self.assertEqual(self.files(),[]);self.assertEqual([x["what"] for x in self.of(e,"ask")],["edit","edit"]*("write_file" in want)+["command"]*("run_command" in want))
    def test_the_settings_make_the_program_ask_and_are_written_once(self):
        self.turn("agy","oi");base=antigravity.folder();s=json.loads((base/"antigravity-cli/settings.json").read_text());self.assertFalse(s["useG1Credits"] or s["allowNonWorkspaceAccess"])
        self.assertTrue({"write_file(*)","command(*)"}<=set(s["permissions"]["ask"]));self.assertEqual({x for x in s["permissions"]["allow"]},{f"mcp(reverseforge/{t})" for t in agents.READING})
        before={p:p.stat().st_mtime_ns for p in base.rglob("*") if p.is_file()};self.turn("agy","oi");self.assertEqual({p:p.stat().st_mtime_ns for p in base.rglob("*") if p.is_file()},before)
        (base/"antigravity-cli/settings.json").write_text("{}");self.turn("agy","oi");self.assertEqual(json.loads((base/"antigravity-cli/settings.json").read_text()),s)
    def test_settings_that_start_programs_stop_the_answer(self):
        for n in antigravity.THEIRS:(self.cwd/n).mkdir();e=self.end(self.turn("agy","oi"));self.assertEqual(e["code"],"foreign");self.assertIn(n,e["text"]);(self.cwd/n).rmdir()
        (self.root/".git").mkdir();(self.root/".agents").mkdir();self.assertEqual(self.end(self.turn("agy","oi"))["code"],"foreign");(self.cwd/".git").mkdir();self.assertEqual(self.end(self.turn("agy","oi"))["state"],"done")
        (self.cwd/".git").rmdir();(self.root/".git").rmdir();self.assertEqual(self.end(self.turn("agy","oi"))["state"],"done")  # above, but no repository: the program does not look there
        for mode in ("assisted","autonomous"):e=self.turn("agy","HOOKS",lambda d:(True,False),mode=mode);self.assertEqual((self.of(e,"ask"),self.of(e,"asked")[0]["why"],(self.cwd/".agents").exists()),([],"unclear",False))
        for bad in ("a/.agents/x",r"C:\w\.AGENTS.\x",r"C:\w\_agent \x",r"C:\w\.agent::$DATA"):self.assertTrue(antigravity._touches([bad]),bad)
        for good in ("agents/x","my.agents/x",r"C:\w\_agency\x",None):self.assertFalse(antigravity._touches([good]),good)
    def test_no_key_and_no_switch_that_opens_everything(self):
        with patch.dict(os.environ,{k:"private" for k in ("GEMINI_API_KEY","GOOGLE_API_KEY","GOOGLE_GEMINI_BASE_URL","GOOGLE_APPLICATION_CREDENTIALS","AGY_TOKEN","ANTIGRAVITY_X","ANTHROPIC_API_KEY","REVERSEFORGE_SECRETS_DIR")}):self.turn("agy","oi",mode="autonomous",commands=True)
        for x in self.log("agy"):self.assertEqual([k for k in x.get("env",()) if k.startswith(("GEMINI","GOOGLE","AGY","ANTIGRAVITY","ANTHROPIC","REVERSEFORGE_SECRETS"))],[]);self.assertNotIn("dangerously",json.dumps(x))
    def test_signed_out_stops_before_the_message(self):
        self.sign("agy","none");self.assertEqual(self.end(self.turn("agy","oi"))["code"],"signed_out");self.assertEqual(self.prompts(),[])
    def test_model_and_effort_every_time(self):
        for s in (None,"again"):
            e=self.turn("agy","oi",session=s and self.of(first,"session")[0]["id"],model="m-1",effort="low");first=e;self.assertEqual(self.of(e,"session")[0]["model"],"m-1")
            self.assertEqual([(x["params"]["configId"],x["params"]["value"]) for x in self.log("agy") if x.get("method")=="session/set_config_option"][-2:],[("model","m-1"),("thought_level","low")])
        self.assertEqual(self.end(self.turn("agy","oi",model="unknown-1"))["state"],"failed")
    def test_tokens_pictures_and_jobs(self):
        e=self.turn("agy","oi",pictures=[("image/png",b"\x89PNG")]);t=self.of(e,"tokens")[-1];self.assertEqual([t[k] for k in ("input","cached","written","output","calls","window")],[100,90,0,7,1,200000]);self.assertEqual(self.prompts()[-1]["pictures"],1)
        e=self.turn("agy","JOB",lambda d:(True,False),project="a"*32);self.assertEqual([(x["what"],x["title"],json.loads(x["detail"]["input"])["type"]) for x in self.of(e,"ask")],[("job","job_submit","inspect")])
        e=self.turn("agy","JOB SHELL WRITE",lambda d:(False,False),project="a"*32,jobs=("job_submit",),commands=True);self.assertEqual([x["what"] for x in self.of(e,"ask")],["edit","edit","command"])
        s=[x for x in self.log("agy") if x.get("method")=="session/new"][-1]["params"]["mcpServers"];self.assertEqual([(x["name"],x["args"][1:]) for x in s],[("reverseforge",["mcp","a"*32])])
    def test_an_error_that_comes_as_text_is_not_an_answer(self):
        e=self.end(self.turn("agy","SAYLIMIT"));self.assertEqual(e["state"],"limit");self.assertIn("quota",e["text"])
    def test_a_question_shows_all_that_a_change_does(self):
        e=self.turn("agy","ODD",lambda d:(True,False),commands=True);a=self.of(e,"ask");self.assertEqual([x["what"] for x in a],["edit","command"]);self.assertEqual((a[0]["detail"]["before"],a[0]["detail"]["after"]),("[1] a\n[2] c","[1] b\n[2] d"))
        self.assertIn("AllowMultiple",a[0]["detail"]["places"]);self.assertIn("IsDaemon",a[1]["detail"]["more"]);self.assertNotIn("\u202e",a[1]["title"]);self.assertNotIn("bad",self.files())
    def test_account_models_and_sign_in(self):
        p=self.profiles.get("agy");self.assertEqual(agents.account(p),{"state":"subscription","method":"Google","plan":None,"who":None});self.assertEqual([(m["id"],m["default"],m["efforts"]) for m in agents.options(p)["models"]],[("gemini-fake",True,["low","high"]),("m-1",False,["low","high"])])
        agents.logout(p);self.assertEqual(agents.account(p)["state"],"signed_out");self.assertRaises(agents.Unavailable,agents.options,p)
        opened=[];over=[];x=agents.Login(p,opened.append,lambda:over.append(1));self.assertTrue(x.done.wait(20));self.assertEqual((x.state,opened,over),("done",[],[1]));self.assertEqual(agents.account(p)["state"],"subscription")
        (self.states["agy"]/"slow").touch();self.sign("agy","none");x=agents.Login(p,opened.append);time.sleep(.5);self.assertEqual(x.state,"waiting");x.cancel();self.assertTrue(x.done.wait(20));self.assertNotEqual(x.state,"done")
    def test_one_account_and_no_invented_numbers(self):
        with self.assertRaisesRegex(ValueError,"one account of Antigravity"):self.profiles.add("agy","Outra")
        u=agents.usage(self.profiles.get("agy"));self.assertEqual((u["windows"],u["plan"]),([],None));self.assertTrue(agents.USAGE_PAGE["agy"].startswith("https://antigravity.google/"))
    def test_an_older_program_is_named(self):
        old=self.root/"old.py";old.write_text("import sys\nprint('agy 1.0.0' if '--version' in sys.argv else '--agent')")
        with patch.object(agents,"find",return_value=[sys.executable,str(old)]),self.assertRaisesRegex(agents.Unavailable,"Antigravity 1.0.0.*--gemini-dir"):agents.program("agy")

class InTheStudio(test_v330.Team):
    def setUp(self):super().setUp();p=self.base/"agy";p.mkdir();self.states["agy"]=p;(p/"account").write_text("google")
    def test_a_conversation_reads_the_project_after_a_yes(self):
        c=self.call("chats.create",project=self.p,profile="agy",settings={})["id"];self.assertEqual(self.say(c,"oi")["status"],"needs_consent");self.call("chats.consent",project=self.p,provider="agy",allow=True)
        self.assertEqual(self.say(c,'DATA {"state":{"project":"lab"}}')["status"],"started");e,_,d=self.follow(c);self.assertEqual((e[-1]["kind"],e[-1]["state"]),("end","done"));r=next(x for x in self.log("agy") if "answers" in x);self.assertIn("Lab",r["answers"]["state"])
        n=len(self.log("agy"));self.say(c,"mais");self.follow(c);self.assertIn("session/resume",[x.get("method") for x in self.log("agy")[n:]])
        self.say(c,"SLOW");self.until_text(c);self.call("chats.consent",project=self.p,provider="agy",allow=False);self.assertEqual(self.follow(c,most=15)[2]["state"],"revoked")
    def test_the_account_and_its_limits(self):
        a=self.call("agents.list")["accounts"][2];self.assertEqual((a["id"],a["name"],a["state"],a["plan"],a["own"]),("agy","Antigravity","subscription",None,True))
        n=len(self.log("agy"));u=self.call("agents.usage",profile="agy",ask=True);self.assertEqual((u["windows"],u["problem"],u["provider"]),([],None,"agy"));self.assertEqual(len(self.log("claude")),0);self.assertFalse(any(x.get("method")=="session/prompt" for x in self.log("agy")[n:]))
        self.assertEqual(self.call("agents.options",profile="agy")["models"][0]["id"],"gemini-fake");self.call("agents.logout",profile="agy");self.assertEqual(self.call("agents.list")["accounts"][2]["state"],"signed_out")
    def test_a_team_with_it_as_the_reviewer(self):
        self.allow("claude","agy");self.script("agy",test_v330.BAD,test_v330.OK);self.script("claude","Wrote them.","Added.");t=self.make(members={"build":"claude","review":"agy"});v=self.go(t);self.assertEqual((v["state"],v["round"],v["problem"]),("ready",2,None));self.assertTrue(v["other_provider"])
        self.assertEqual({tuple(x["tools"]) for x in self.log("agy") if x.get("method")=="session/prompt"},{("read_file",)})
        # And as the one that writes.
        self.script("agy","Wrote them.");self.script("claude",test_v330.OK);v=self.go(self.make(members={"build":"agy","review":"claude"}));self.assertEqual((v["state"],[f["path"] for f in v["result"]]),("ready",["note0.txt","note1.txt"]))

class Setup(unittest.TestCase):
    setUp0=test_v460.AgentSetup.setUp;SCRIPT=test_v460.AgentSetup.SCRIPT
    def setUp(self):
        self.setUp0();g=agentsetup.GOOGLE;url=agentsetup.PACKAGES+"antigravity-cli/1.6.5-1/windows-x64/cli_windows_x64.exe";self.manifest=g+"/windows_amd64.json"
        self.sites.update({self.manifest:json.dumps({"version":"1.6.5","url":url,"sha512":"0"*128}).encode(),url:(200,"","334714944"),"https://antigravity.google/cli/install.ps1":self.SCRIPT})
    def test_the_first_time_its_installer_and_then_the_program_itself(self):
        d=agentsetup.plan("agy");self.assertEqual((d["version"],d["download_bytes"],d["updates_itself"],d["installer"]["host"],d["installer"]["checked"]),("1.6.5",334714944,False,"antigravity.google",False));agentsetup.install("agy",approve=d["code"],authorized=True,log=lambda m:None);self.assertEqual(self.ran.pop()[0],self.SCRIPT)
        d=agentsetup.plan("agy");self.assertTrue(d["updates_itself"]);calls=[]
        def run(args,**kw):calls.append((args,kw["env"]));return subprocess.CompletedProcess(args,0,b"up to date")
        with patch.object(agentsetup.subprocess,"run",run),patch.dict("os.environ",{"GEMINI_API_KEY":"secret-1"}):agentsetup.install("agy",approve=d["code"],authorized=True,log=lambda m:None)
        self.assertEqual((calls[0][0],self.ran),(["claude.exe","update"],[]));self.assertNotIn("GEMINI_API_KEY",calls[0][1]);self.assertFalse(agentsetup.plan("claude")["updates_itself"])
    def test_another_place_is_refused(self):
        for bad in (b"{}",b"[]",json.dumps({"version":"1.6.5","url":"https://example.com/x.exe"}).encode(),json.dumps({"version":"../x","url":agentsetup.PACKAGES+"x"}).encode()):
            self.sites[self.manifest]=bad
            with self.assertRaisesRegex(ValueError,"unexpected answer"):agentsetup.plan("agy")
