"""v4.6.0, issue 69: what agents used stays in the project without their words, by phase and model, and a task can have a limit."""
import csv
import json
import os
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import test_v330,test_v380,test_v465
from reverseforge import budget,chats,usagelog

def event(kind,**kw):return {"kind":kind,"at":100,**kw}
CHAT={"id":"C-1","provider":"codex","profile":"codex","settings":{"model":None,"effort":"high"}}
class Rows(unittest.TestCase):
    def test_one_row_for_one_answer_and_no_text(self):
        ev=[event("user",text="segredo",sent={"studio":50}),event("session",model="gpt-real"),event("tokens",input=100,cached=40,written=0,output=5,calls=2,largest=60,tool_bytes=7),{**event("end",state="done"),"at":130},
            event("user",text="x",about={"task":"T-1","phase":"build","model":"wish","effort":None}),event("tokens",input=9,cached=0,output=1),event("user",text="y"),event("tokens",input=1,cached=0,output=1,calls=1)]
        a,b,c=usagelog.of_events(CHAT,ev);self.assertEqual((a["id"],a["model"],a["wanted"],a["effort"],a["phase"],a["state"],a["ms"],a["studio_bytes"],a["partial"]),("C-1:0","gpt-real",None,"high",None,"done",30000,50,False))
        self.assertEqual((b["task"],b["phase"],b["wanted"],b["effort"],b["state"],b["partial"]),("T-1","build","wish",None,"interrupted",True));self.assertEqual(c["state"],"interrupted");self.assertEqual(len(usagelog.of_events(CHAT,ev,True)),2)
        self.assertNotIn("segredo",json.dumps([a,b,c]));self.assertEqual(set(a),set(usagelog.FIELDS))
    def test_new_is_without_the_cache(self):self.assertEqual(budget.fresh({"input":111508,"cached":86907,"output":0}),24601)
class Kept(test_v380.Base):
    def use(self):return self.call("chats.tokens",project=self.p)
    def test_the_numbers_stay_when_the_conversation_goes(self):
        a=self.made("Conversa particular");b=self.made("Outra");before=self.use();self.assertIsNone(before["removed"]);self.assertEqual(before["total"]["answers"],2)
        plan=self.call("chats.remove-plan",project=self.p,chats=[a]);self.call("chats.remove",project=self.p,chats=[a],approve=plan["approve"]);after=self.use()
        self.assertEqual(after["total"],before["total"]);self.assertEqual((after["removed"]["chats"],after["removed"]["answers"],[c["id"] for c in after["chats"]]),(1,1,[b]))
        text=(self.root/usagelog.FILE).read_text();self.assertNotIn("particular",text);self.assertEqual(self.use(),after)
        out=self.base/"out";out.mkdir();r=[self.call("chats.tokens-export",project=self.p,folder=str(out)) for _ in "ab"];self.assertEqual((r[0]["rows"],len(list(out.iterdir()))),(2,2))
        with open(r[0]["path"],encoding="utf-8-sig",newline="") as f:v=list(csv.DictReader(f))
        self.assertEqual({x["chat"] for x in v},{a,b});self.assertNotIn("particular",Path(r[0]["path"]).read_text(encoding="utf-8"))
        self.assertEqual(self.call("chats.tokens-forget",project=self.p)["removed"],1);u=self.use();self.assertEqual((u["total"]["answers"],u["removed"]),(1,None));self.assertEqual(self.call("chats.tokens-forget",project=self.p)["removed"],0)
    def test_removed_without_a_look_before(self):
        a=self.made("Nunca vista");plan=self.call("chats.remove-plan",project=self.p,chats=[a]);self.assertFalse((self.root/usagelog.FILE).exists());self.call("chats.remove",project=self.p,chats=[a],approve=plan["approve"]);self.assertEqual(self.use()["removed"]["answers"],1)
    def test_a_damaged_line_costs_only_itself(self):
        self.made("Um");self.use();p=self.root/usagelog.FILE;p.write_text(p.read_text()+'{"id":"broken',newline="\n");self.made("Dois");self.assertEqual(self.use()["total"]["answers"],2);usagelog._known.clear();usagelog._seen.clear();self.assertEqual(self.use()["total"]["answers"],2)
        with self.assertRaises(ValueError):usagelog.forget(self.root,[],authorized=False)
class Task(test_v465.Flow):
    def test_the_calculator_ends_after_three_answers(self):
        """The task that cost the owner 24,601 new and 86,907 cached tokens in rounds without a result. Here the agents are stand-ins: this counts answers, not real tokens."""
        t=self.task(prove="always",members={"plan":"claude","build":"claude","review":"codex"},mode="assisted");self.writes({"calculadora.py":test_v465.CALC,"test_calculadora.py":test_v465.TEST});self.script("claude","Plano: dois arquivos.","Fiz.");self.script("codex",test_v465.OK);v=self.go(t);self.assertEqual(v["state"],"plan_ready")
        self.do("plan",t,agree=True);v=self.wait(t) if self.see(t)["state"]=="running" else self.go(t);self.assertEqual((v["state"],v["round"]),("ready",1))
        u=self.call("chats.tokens",project=self.p);x,=u["tasks"];self.assertEqual((x["answers"],[(p["phase"],p["answers"]) for p in x["phases"]]),(3,[("plan",1),("build",1),("review",1)]));self.assertEqual({p["phase"] for p in u["phases"]},{"plan","build","review"});self.assertEqual(v["used_tokens"],budget.fresh(x))
    def test_a_limit_of_tokens_for_a_task(self):
        t=self.task(prove="always",tokens=5000);self.assertEqual(self.see(t)["limits"]["tokens"],5000);d=self.s.teams._load(self.root,t);d["used_tokens"]=5000;self.s.teams._save(self.root,d)
        with self.assertRaisesRegex(ValueError,"tokens for this task"):self.do("start",t)
        self.assertEqual(self.calls(),(0,0));self.writes({"a.txt":"x"});self.script("claude","Fiz.");self.script("codex",test_v465.OK);self.do("start",t,tokens=20000);self.assertEqual(self.wait(t)["limits"]["tokens"],25000)
        with self.assertRaises(ValueError):self.task(tokens=10)
for c,base in ((Kept,test_v380.Base),(Task,test_v465.Flow)):
    for name in [n for n in dir(base) if n.startswith("test_")]:setattr(c,name,None)
del name,c,base

if __name__=="__main__":unittest.main()
