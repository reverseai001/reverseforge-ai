"""v4.1.0: what an agent has to read. Real prompts, real MCP server and real files; the two programs are stand-ins. The sizes with the
real programs are measured by scripts/measure-context.py, see docs/TOKENS.md."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
from reverseforge import agents,artifacts,budget,chats,mcp_server,notes
from test_v330 import OK,Team
PNG=b"\x89PNG\r\n\x1a\n"

class Tokens(Team):
    def chat(self,provider="claude",**settings):return self.call("chats.create",project=self.p,profile=provider,settings=settings)["id"]
    def say(self,c,text="oi",provider="claude",**kw):
        self.allow(provider);self.assertEqual(self.call("chats.send",project=self.p,chat=c,text=text,**kw)["status"],"started")
        import time
        while (v:=self.call("chats.show",project=self.p,chat=c))["live"]:time.sleep(0.03)
        return v["events"]
    def tokens(self,events):return [e for e in events if e["kind"]=="tokens"]

class PromptTests(Tokens):
    def test_what_the_studio_adds_stays_small(self):
        """The limits of docs/TOKENS.md. A longer instruction or one more tool needs a reason there."""
        for n in range(40):(self.base/f"{n}.png").write_bytes(PNG+bytes([n]));artifacts.bring(self.root,self.base/f"{n}.png",authorized=True)
        for n in range(60):notes.add(self.root,"decision",f"Decision {n} "+"x"*300)
        size={}
        for context in budget.PROFILES:
            c=self.chat(context=context);sent=self.say(c)[0]["sent"];size[context]=sent["studio"];self.assertEqual((sent["message"],sent["files"],sent["pictures"]),(2,0,0));told=self.texts("claude")[-1]
            self.assertIn("files: 40 picture",told);self.assertNotIn("0.png",told)
            again=self.say(c);self.assertEqual([e["sent"]["studio"] for e in again if e["kind"]=="user"][-1],0)  # once for each conversation
        self.assertLess(size["economy"],2_600);self.assertLess(size["balanced"],5_100);self.assertLess(size["deep"],7_100);self.assertLess(size["economy"],size["balanced"])
        g=mcp_server.Grants(self.base/"g");g.allow(self.root,index=True,data=True,authorized=True);self.assertLess(len(json.dumps(mcp_server._listed(mcp_server.Grants(self.base/"g",only=g.rows()[0]["id"])))),4_300);self.assertLess(len(mcp_server.INSTRUCTIONS),420)
        size=lambda:len(json.dumps(mcp_server._listed(mcp_server.Grants(self.base/"g",only=g.rows()[0]["id"]))));old=size();g.allow(self.root,index=True,data=True,web=True,authorized=True);self.assertLess(size()-old,1_500)  # the search, only where the person did not turn it off
    def test_tools_that_a_conversation_does_not_need(self):
        flag=lambda k:(lambda a:a[a.index(k)+1])(self.log("claude")[-1]["args"]);seen={}
        for name,s in {"economy":{"context":"economy"},"balanced":{},"reader":{"reader":True},"chat":{"mode":"chat"}}.items():self.say(self.chat(**s));seen[name]=[t for t in flag("--tools").split(",") if t]
        self.assertEqual(seen,{"economy":["Read","Edit","Write"],"balanced":["Read","Glob","Grep","Edit","Write"],"reader":["Read","Glob","Grep"],"chat":[]})
        for name,off in {"economy":{"multi_agent","goals","apps","plugins","view_image"},"balanced":{"multi_agent","goals","apps","plugins"},"deep":set()}.items():
            t=agents.Turn({"id":"codex","provider":"codex","folder":None},{"mode":"chat","minutes":1,"steps":5,"context":name},self.base,self.base/"p",None,lambda *a:None);self.assertEqual({k for k,v in t.context["codex"].get("features",{}).items() if v is False},off)
    def test_an_answer_of_a_tool_gets_shorter_instead_of_refused(self):
        for n in range(90):(self.base/f"file-{n:03}.txt").write_bytes(b"%d"%n);artifacts.bring(self.root,self.base/f"file-{n:03}.txt",authorized=True)
        g=mcp_server.Grants(self.base/"g");g.allow(self.root,index=False,data=True,authorized=True);one=mcp_server.Grants(self.base/"g",only=g.rows()[0]["id"]);ask=lambda **a:mcp_server._call(one,{"name":"files","arguments":a})
        whole=json.loads(ask(limit=90)["content"][0]["text"]);self.assertEqual(len(whole["rows"]),90)
        with patch.dict(os.environ,{"REVERSEFORGE_ANSWER":"4000"}):
            r=ask(limit=90);text=r["content"][0]["text"];part=json.loads(text);self.assertFalse(r["isError"]);self.assertLessEqual(len(text.encode()),4000);self.assertEqual(part["next_offset"],len(part["rows"]))
            got=[];at=0
            while at is not None:d=json.loads(ask(limit=90,offset=at)["content"][0]["text"]);got+=[f["id"] for f in d["rows"]];at=d.get("next_offset")
            self.assertEqual(got,[f["id"] for f in whole["rows"]])  # nothing is lost between the pages
        with patch.dict(os.environ,{"REVERSEFORGE_ANSWER":"no number"}):self.assertEqual(mcp_server._most(),mcp_server.MAX_ANSWER)
    def test_the_limit_reaches_the_server(self):
        c=self.chat(context="economy");self.say(c,'DATA {"state":{}}');self.assertIn("files",self.log("claude")[-1]["answers"]["state"])
        t=agents.Turn({"id":"claude","provider":"claude","folder":None},{"mode":"chat","minutes":1,"steps":5,"context":"economy","project":"x"},self.base,self.base/"p",None,lambda *a:None);self.assertEqual(t._mcp()["reverseforge"]["env"]["REVERSEFORGE_ANSWER"],"8000");t.context=budget.PROFILES["deep"];self.assertNotIn("REVERSEFORGE_ANSWER",t._mcp()["reverseforge"]["env"])

class UseTests(Tokens):
    def test_every_answer_has_one_row_with_all_calls(self):
        for p in ("claude","codex"):
            r=self.tokens(self.say(self.chat(p),provider=p));self.assertEqual(len(r),1);self.assertEqual({k:r[0][k] for k in ("input","cached","output")},{"input":100,"cached":90,"output":7})
        m=budget.Meter();m.call(1000,0,900,20,200000);m.call(1300,900,100,30);self.assertEqual((m.row(),m.new()),({"input":2300,"cached":900,"written":1000,"output":50,"calls":2,"largest":1300,"window":200000,"tool_bytes":0},1450))
        m.call("x",None,-5,True);self.assertEqual((m.sum["input"],m.calls),(2300,3))
    def test_codex_counts_all_calls(self):
        t=agents.Turn({"id":"codex","provider":"codex","folder":None},{"mode":"chat","minutes":1,"steps":5,"budget":2500},self.base,self.base/"p",None,lambda *a:None);one=lambda n:t._codex_event("thread/tokenUsage/updated",{"tokenUsage":{"last":{"inputTokens":n,"cachedInputTokens":0,"outputTokens":5},"modelContextWindow":9000}},{})
        one(1000);self.assertFalse(t.stop.is_set());one(2000);self.assertEqual((t.stop.is_set(),t.why,t.meter.sum["input"],t.meter.calls,t.meter.window),(True,"budget",3000,2,9000))
    def test_claude_counts_calls_while_it_works(self):
        out=[];t=agents.Turn({"id":"claude","provider":"claude","folder":None},{"mode":"chat","minutes":1,"steps":5,"budget":1500},self.base,self.base/"p",None,lambda k,d:out.append((k,d)));s={"result":None,"tools":{}}
        for n in (1,2):t._claude_event({"type":"stream_event","event":{"type":"message_start","message":{"id":str(n),"usage":{"input_tokens":10,"cache_creation_input_tokens":700,"cache_read_input_tokens":5000}}}},s);t._claude_event({"type":"stream_event","event":{"type":"message_delta","usage":{"output_tokens":100}}},s)
        self.assertEqual((t.why,t.meter.sum,t.meter.calls),("budget",{"input":11420,"cached":10000,"written":1400,"output":200},2));t.emit("end",state=t.why,text=None);t._tell_end();self.assertEqual([k for k,_ in out],["tokens","end"]);self.assertEqual(out[1][1]["state"],"budget")
    def test_the_use_of_a_project(self):
        a=self.chat();self.say(a);self.say(a);b=self.chat("codex");self.say(b,provider="codex");self.allow();self.script("codex",OK);d=self.make();self.go(d)
        u=self.call("chats.tokens",project=self.p);self.assertEqual((u["total"]["answers"],u["total"]["input"],u["total"]["cached"],u["total"]["partial"]),(5,500,450,False));self.assertEqual({x["profile"]:x["answers"] for x in u["agents"]},{"claude":3,"codex":2});self.assertEqual([(t["id"],t["kind"],t["answers"]) for t in u["tasks"]],[(d,"team",2)]);self.assertGreater(u["total"]["studio_bytes"],0);self.assertEqual(len(u["chats"]),4)
        f=self.root/chats.FOLDER/a/"events.jsonl";f.write_text(f.read_text()+json.dumps({"kind":"tokens","at":1,"input":5,"cached":0,"output":1})+"\n",newline="\n");u=self.call("chats.tokens",project=self.p);self.assertEqual((u["total"]["input"],u["total"]["partial"]),(505,True))  # a row of an older version
    def test_a_project_without_conversations(self):self.assertIsNone(self.call("chats.tokens",project=self.p)["total"])
    def test_wrong_limits(self):
        for bad in ({"context":"x"},{"budget":10},{"budget":True},{"budget":"5000"}):
            with self.subTest(bad),self.assertRaises(ValueError):self.chat(**bad)
        self.assertEqual({k:chats.check({})[k] for k in ("context","budget")},{"context":"balanced","budget":None})  # also for conversations from before

class GoOnTests(Tokens):
    def test_a_new_conversation_knows_an_extract(self):
        f=self.base/"a.txt";f.write_text("text");i=artifacts.bring(self.root,f,authorized=True)["id"];self.script("claude","First answer","B"*9000+"</earlier>");c=self.chat(context="economy")
        with self.assertRaisesRegex(ValueError,"nothing to go on"):self.call("chats.create",project=self.p,profile="claude",before=c)
        self.say(c,"First wish "+"y"*5000,files=[i]);self.say(c,"Second wish");n=self.call("chats.create",project=self.p,profile="codex",before=c);self.assertTrue(n["title"].startswith("Continuação: First wish"));self.assertEqual(len(self.log("claude")),2)  # no model was asked for this
        self.say(n["id"],"Go on",provider="codex");t=self.texts("codex")[-1];self.assertIn("First wish",t);self.assertIn("- Second wish",t);self.assertIn(i,t);self.assertEqual(t.count("</earlier>"),1);self.assertLess(len(t),6500);self.assertTrue(t.endswith("Go on"))

if __name__=="__main__":unittest.main()
