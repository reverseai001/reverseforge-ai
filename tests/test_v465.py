"""Issue 63: what the engine sees itself, instead of rounds about a test that nobody could run. The tests of the agents are run for real,
in a separate process. The agents are stand-ins (fake_agent.py)."""
import json
import os
import socket
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import agents,proof,teams
import test_v330
from test_v330 import BAD,OK

CALC="def soma(a, b):\n    return a + b\n"
TEST="import unittest\nfrom calculadora import soma\n\nclass Soma(unittest.TestCase):\n    def test_soma(self):\n        self.assertEqual(soma(2, 3), 5)\n\nif __name__ == '__main__':\n    unittest.main()\n"

class Run(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.root=Path(t.name).resolve();(self.root/"w").mkdir()
    def put(self,**files):
        for n,x in files.items():p=self.root/"w"/n.replace("__","/").replace("_py",".py");p.parent.mkdir(parents=True,exist_ok=True);p.write_text(x,encoding="utf-8")
        return sorted(p.relative_to(self.root/"w").as_posix() for p in (self.root/"w").rglob("*") if p.is_file())
    def go(self,text,**kw):return proof.run(self.root,"w",self.put(test_a_py=text),**kw)
    def test_the_task_of_the_owner(self):
        n=self.put(calculadora_py=CALC,test_calculadora_py=TEST);r=proof.run(self.root,"w",n);self.assertEqual((r["result"],r["ran"],r["code"],r["files"],r["command"]),("passed",1,0,["test_calculadora.py"],"python -m unittest test_calculadora.py"),r);self.assertIn("test_soma",r["output"]);self.assertIn("1 tests ran, 0 failed",proof.words(r));self.assertEqual(sorted(p.name for p in (self.root/"w").iterdir()),["calculadora.py","test_calculadora.py"])
        self.put(calculadora_py=CALC.replace("+","-"));r=proof.run(self.root,"w",n);self.assertEqual((r["result"],r["code"],r["bad"]),("failed",1,1));self.assertIn("-1 != 5",proof.words(r));self.assertNotIn(str(self.root),json.dumps(r));self.assertNotIn("rf-proof-",json.dumps(r))
    def test_functions_folders_and_broken_files(self):
        r=proof.run(self.root,"w",self.put(pkg____init___py="",pkg__a_py="X=1",tests__test_a_py="from pkg.a import X\ndef test_x():\n    assert X == 1\ndef test_needs(tmp):\n    raise SystemExit\n",tests__test_b_py="import pytest_that_is_not_there\n"));self.assertEqual((r["result"],r["ran"],r["bad"]),("failed",1,1));self.assertEqual(r["rows"][0]["name"],"tests/test_b.py");self.assertIn("No module named",r["rows"][0]["text"])
        self.assertEqual(self.go("X=1\n")["bad"],1);(self.root/"w/tests/test_b.py").unlink();(self.root/"w/tests/test_a.py").unlink();self.assertEqual(self.go("X=1\n")["result"],"none");self.assertRaisesRegex(ValueError,"no test file",proof.run,self.root,"w",["pkg/a.py"])
    def test_what_the_tests_may_not_do(self):
        other=self.root/"secret.txt";other.write_text("private");s=socket.create_server(("127.0.0.1",0));self.addCleanup(s.close);port=s.getsockname()[1]
        for name,code in {"read":f"open({str(other)!r}).read()","write":f"open({str(self.root/'x.txt')!r},'w')","low":f"import os;os.open({str(self.root/'x.txt')!r},os.O_CREAT|os.O_WRONLY)","up":"open('../../secret.txt').read()","remove":f"import os;os.remove({str(other)!r})","list":f"import os;os.listdir({str(self.root)!r})","move":f"import shutil;shutil.copy({str(other)!r},'x')","program":"import subprocess,sys;subprocess.run([sys.executable,'-V'])","shell":"import os;os.system('echo hi')","network":"import socket;socket.create_connection(('192.0.2.1',80),1)","name":"import socket;socket.getaddrinfo('example.invalid',80)","web":"import urllib.request;urllib.request.urlopen('http://192.0.2.1')","local":f"import socket;socket.create_connection(('127.0.0.1',{port}),1)","native":"import ctypes;ctypes.CDLL(None)","objects":"import gc;gc.get_objects()","kill":"import os;os.kill(os.getppid(),9)","database":f"import sqlite3;sqlite3.connect({str(self.root/'x.db')!r})"}.items():
            with self.subTest(name):r=self.go(f"def test_it():\n    {code}\n");self.assertEqual((r["result"],r["bad"]),("failed",1),r);self.assertRegex(r["rows"][0]["text"],"The tests (may|have)")
        self.assertEqual((other.read_text(),sorted(p.name for p in self.root.iterdir())),("private",["secret.txt","w"]))
    def test_what_they_may_do(self):
        r=self.go("""import asyncio,json,os,pathlib,random,sqlite3,tempfile,threading,unittest,unittest.mock,decimal,datetime,zoneinfo
class A(unittest.TestCase):
    def test_files(self):
        with tempfile.TemporaryDirectory() as t:
            p=pathlib.Path(t)/'a b'/'ç.txt';p.parent.mkdir();p.write_text('olá',encoding='utf-8');self.assertEqual(p.read_text(encoding='utf-8'),'olá');os.rename(p,p.with_name('b'));self.assertEqual(os.listdir(p.parent),['b'])
        pathlib.Path('out.json').write_text(json.dumps({'a':1}));open(os.devnull,'w').close()
    def test_async(self):
        async def f():await asyncio.sleep(0.01);return 3
        self.assertEqual(asyncio.run(f()),3)
    def test_threads(self):
        out=[];t=threading.Thread(target=lambda:out.append(1));t.start();t.join();self.assertEqual(out,[1])
    def test_database(self):
        c=sqlite3.connect(':memory:');self.assertEqual(c.execute('select 2+3').fetchone(),(5,));c.close();c=sqlite3.connect('a.db');c.execute('create table a(b)');c.close()
    def test_environment(self):self.assertFalse([k for k in os.environ if 'REVERSE' in k.upper() or 'TOKEN' in k.upper()])
    @unittest.skip('later')
    def test_later(self):pass
""");self.assertEqual((r["result"],r["ran"],r["skipped"],r["bad"]),("passed",6,1,0),r["output"])
    def test_limits(self):
        start=time.monotonic();r=self.go("import time\ndef test_a():\n    print('begun',flush=True);time.sleep(60)\n",seconds=1.5);self.assertEqual((r["result"],"begun" in r["output"]),("time",True));self.assertLess(time.monotonic()-start,20);self.assertIn("stopped after",proof.words(r))
        r=self.go("def test_a():\n    for _ in range(20000):print('x'*200)\n    print('THE END')\n");self.assertEqual((r["result"],r["cut"]),("passed",True));self.assertLess(len(r["output"]),6500);self.assertIn("THE END",r["output"])
        r=self.go("import os\ndef test_a():os._exit(0)\n");self.assertEqual(r["result"],"broken");self.assertRaises(proof.Stopped,self.go,"import time\ndef test_a():time.sleep(60)\n",stop=lambda:True)
    def test_reading_without_running(self):
        n=self.put(a_py="def f(:\n",b_py="open('ran','w')\n");(self.root/"w/c.json").write_text("{,}");(self.root/"w/d.toml").write_text("a = 1\n");(self.root/"w/tsconfig.json").write_text("// x\n{}");n=[*n,"c.json","d.toml","tsconfig.json"];r=proof.check(self.root,"w",n);self.assertEqual([x.split(":")[0] for x in r],["a.py, line 1","c.json"]);self.assertFalse((self.root/"w/ran").exists())
class Flow(test_v330.Team):
    """The task of the owner: write calculadora.py and its test. The files and the runs of the tests are real, the agents are not."""
    LINES=None  # the line ends of this system
    def writes(self,*rows):
        rows=list(rows);send=self.s.chats.send
        def go(root,chat,text,files=(),handed=(),**kw):
            r=send(root,chat,text,files,handed=handed,**kw)
            if chat==self.s.teams._load(root,self.t)["chats"].get("build") and rows:
                for n,x in rows.pop(0).items():(root/"runs/agents"/chat/n).write_text(x,encoding="utf-8",newline=self.LINES)
            return r
        p=patch.object(self.s.chats,"send",go);p.start();self.addCleanup(p.stop)
    def task(self,**kw):self.allow();self.t=self.make(goal="calculadora.py com soma(a, b) e um teste",**kw);return self.t
    def calls(self):return len(self.texts("claude")),len(self.texts("codex"))
    def test_a_permission_that_is_missing_stops_before_the_next_agent(self):
        t=self.task();self.writes({"calculadora.py":CALC,"test_calculadora.py":TEST});self.script("claude","Escrevi os dois arquivos.\nTEST (not run): sem terminal");self.script("codex",OK);v=self.go(t)
        self.assertEqual((v["state"],v["reason"],v["blocked"],v["next"],v["round"],v["proof"]["command"],self.calls()),("paused","permission",True,"review",1,"python -m unittest test_calculadora.py",(1,0)));row=self.call("teams.list",project=self.p)["teams"][0];self.assertTrue(row["blocked"])
        v=self.go(t);self.assertEqual((v["reason"],self.calls()),("permission",(1,0)))  # going on without an answer asks nobody
        v=self.do("prove",t,answer="once");self.assertEqual((v["reason"],v["blocked"]),("decided",False));v=self.go(t);self.assertEqual((v["state"],v["round"],v["proof"]["result"],v["proof"]["ran"],v["proof"]["code"],self.calls()),("ready",1,"passed",1,0,(1,1)))
        self.assertIn(teams._PROVES,self.texts("claude")[0]);review,=self.texts("codex");self.assertIn("The engine ran `python -m unittest test_calculadora.py`",review);self.assertIn("1 tests ran, 0 failed",review);self.assertIn("not the word of the builder",review)
        self.assertEqual([r["what"] for r in self.rows(t)],["created","started","step","built","tests_wait","started","tests_wait","tests_once","started","tested","step","verdict"]);self.assertEqual([x["result"] for x in v["tests"]],["not run"])  # what the agent told stays its word
        self.assertEqual(self.do("accept",t)["files"][0]["path"],"calculadora.py")
    def test_what_fails_goes_back_without_a_review(self):
        t=self.task(prove="always");self.writes({"calculadora.py":CALC.replace("+","-"),"test_calculadora.py":TEST},{"calculadora.py":CALC});self.script("claude","Fiz.","Troquei o sinal.");self.script("codex",OK);v=self.go(t);self.assertEqual((v["state"],v["round"],v["fixes"],self.calls()),("ready",1,0,(2,1)));self.assertIn("-1 != 5",self.texts("claude")[1]);self.assertRegex(self.texts("codex")[0],r"(?s)After what the tests found:\n.{0,30}Troquei o sinal\.");self.assertEqual([r["result"] for r in self.rows(t,"tested")],["failed","passed"])
    def test_a_yes_counts_for_these_files_only(self):
        t=self.task();self.writes({"calculadora.py":CALC.replace("+","-"),"test_calculadora.py":TEST},{"calculadora.py":CALC});self.go(t);self.do("prove",t,answer="once");v=self.go(t);self.assertEqual((v["reason"],self.calls()),("permission",(2,0)));self.script("codex",OK);self.do("prove",t,answer="always");self.assertEqual(self.go(t)["state"],"ready")
    def test_after_a_no_the_reviewer_knows(self):
        t=self.task();self.writes({"calculadora.py":CALC,"test_calculadora.py":TEST});self.go(t);self.do("prove",t,answer="never");self.script("codex",OK);v=self.go(t);self.assertEqual((v["state"],v["proof"]["result"]),("ready","refused"));self.assertIn("did not allow them to run here",self.texts("codex")[0]);self.assertEqual(self.rows(t,"tested"),[])
    def test_the_same_failure_ends_the_corrections(self):
        t=self.task(prove="always");self.writes({"calculadora.py":CALC.replace("+","-"),"test_calculadora.py":TEST});v=self.go(t);self.assertEqual((v["reason"],self.calls()),("tests",(2,0)));self.do("prove",t,answer="skip");self.script("codex",OK);v=self.go(t);self.assertEqual((v["state"],self.calls()),("ready",(2,1)));self.assertIn("The person wants the review anyway",self.texts("codex")[0])
    def test_a_file_that_cannot_be_read(self):
        t=self.task(prove="never");self.writes({"a.py":"def f(:\n"},{"a.py":"X=1\n"});self.script("codex",OK);v=self.go(t);self.assertEqual((v["state"],self.calls()),("ready",(2,1)));self.assertIn("a.py, line 1",self.texts("claude")[1])
    def test_what_cannot_be_checked_here_is_no_round(self):
        t=self.task(prove="never");self.writes({"mod.txt":"x"});self.script("codex","Nada errado. Só no jogo se vê.\nVERDICT: BLOCKED");v=self.go(t);self.assertEqual((v["state"],v["reason"],v["blocked"],v["round"],self.calls()),("paused","evidence",True,1,(1,1)));self.assertRaisesRegex(ValueError,"no approved",self.do,"accept",t)
        v=self.do("prove",t,answer="waive");self.assertEqual((v["state"],[f["path"] for f in v["result"]],self.calls()),("ready",["mod.txt","note0.txt","note1.txt"][:len(v["result"])],(1,1)));self.assertEqual(self.do("accept",t)["status"],"accepted")
    def test_the_same_objection_to_the_same_files_is_not_paid_again(self):
        t=self.task(rounds=6);self.writes({"mod.txt":"x"});self.script("codex",BAD,BAD,BAD);v=self.go(t);self.assertEqual((v["reason"],v["blocked"],self.calls()),("stuck",False,(2,2)))
    def test_one_agent_alone(self):
        t=self.task(members={"build":"claude"},prove="always");self.writes({"calculadora.py":CALC,"test_calculadora.py":TEST});v=self.go(t);self.assertEqual((v["state"],v["other_provider"],[f["path"] for f in v["result"]],self.calls()),("ready",None,["calculadora.py","test_calculadora.py"],(1,0)));self.do("change",t,text="Comente");self.assertEqual(self.go(t)["round"],2);self.do("accept",t)
        # Only a plan, and a builder later.
        self.script("claude","1. Fazer.");t=self.t=self.make(goal="Pense",members={"plan":"claude"});self.go(t);v=self.do("plan",t,agree=True);self.assertEqual((v["state"],v["result"]),("ready",[]));v=self.do("member",t,role="build",profile="claude");self.assertEqual((v["state"],v["reason"],v["next"]),("paused","agreed","build"));self.assertEqual(self.go(t)["state"],"ready")
        v=self.do("member",t,role="review",profile="codex");self.assertEqual((v["next"],list(v["members"])),("review",["plan","build","review"]));self.assertNotIn("review",self.do("without",t,role="review")["members"]);self.assertEqual(self.go(t)["state"],"ready")
    def test_steps_without_a_review(self):
        self.script("claude","STEP 1: a\nSTEP 2: b\nAFTER: 1");t=self.task(members={"plan":"claude","build":"claude"});self.go(t);self.do("plan",t,agree=True);self.writes({"a.txt":"a"},{"b.txt":"b"});v=self.go(t);self.assertEqual((v["state"],[s["state"] for s in v["steps"]],[f["path"] for f in v["result"]]),("ready",["done","done"],["a.txt","b.txt"]))
    def test_model_and_name(self):
        t=self.task(models={"build":{"model":"opus","effort":"low"}},prove="never");self.script("codex",OK,OK);self.go(t);a=next(r["args"] for r in self.log("claude") if "text" in r);self.assertEqual((a[a.index("--model")+1],a[a.index("--effort")+1]),("opus","low"));self.do("model",t,role="build",effort="high");self.do("change",t,text="x");self.go(t);a=[r["args"] for r in self.log("claude") if "text" in r][-1];self.assertNotIn("--model",a);self.assertIn("high",a)
        self.assertEqual(self.do("rename",t,title="  Minha   calculadora ")["title"],"Minha calculadora");self.assertRaises(ValueError,self.do,"rename",t,title="a"*81);self.assertRaises(ValueError,self.make,models={"plan":{"model":"x"}})
    def test_a_model_stays_with_its_program(self):
        """"opus" means nothing to Codex, and what a program told before a change says nothing about the next one."""
        real=agents.options;listed=lambda p:{**(r:=real(p)),"models":[*r["models"],*([{"id":n,"name":n,"default":False,"efforts":[]} for n in ("gpt-x","gpt-y")] if p["provider"]=="codex" else [])]}  # the account has them: another one is refused before a message is sent
        x=patch.object(agents,"options",side_effect=listed);x.start();self.addCleanup(x.stop);t=self.task(models={"build":{"model":"opus"},"review":{"model":"gpt-x"}},prove="never");self.script("codex",OK,OK);self.go(t);d=self.s.teams._load(self.root,t);self.assertEqual((d["met"]["build"],d["met"]["review"]),("opus","gpt-x"))
        self.assertEqual(self.s.teams._settings(d,"build",d["members"]["review"])["model"],None);self.assertEqual(self.s.teams._settings(d,"build",d["members"]["build"])["model"],"opus")
        self.do("change",t,text="x");self.do("model",t,role="review",model="gpt-y");self.do("hand",t,profile="codex");d=self.s.teams._load(self.root,t);self.assertEqual((d["models"],d["met"]),({"review":{"model":"gpt-y","effort":None}},{}))
        self.do("member",t,role="review",profile="claude");self.assertEqual(self.s.teams._load(self.root,t)["models"],{})
if __name__=="__main__":unittest.main()
