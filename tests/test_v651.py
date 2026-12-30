"""RF-52: what ended stays in one list for all projects, also after a restart, and clearing it touches nothing else."""
import contextlib
import io
import json
import re
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import cli,jobs,notices,projects,studio
import test_v30,test_v330
from test_v330 import OK

class Base(test_v30.Studio):
    def rows(self,s=None):return (s or self.s).notice_list()["rows"]
    def end(self,pid,job,state="done",error=None,progress=None):
        """As a worker ends it; the time moves, because two ends are never at the same moment."""
        q=jobs.Queue(self.root/"demo")
        with q._tx() as c:q._set(c,job,"started",state="running");q._set(c,job,state,error or "",state=state,error=error,progress=json.dumps(progress) if progress else None)
    def job(self,pid,name="a.bin"):i=self.file(pid,name,b"MZ"+name.encode()+bytes(200));return self.ok("jobs.start",True,project=pid,type="inspect",files=[i])["job_id"]

class List(Base):
    def test_a_job_that_ended_while_no_window_was_open(self):
        with patch.object(studio,"start_worker",lambda *a,**k:None):
            pid=self.project();old=self.job(pid,"old.bin");self.end(pid,old);self.ok("jobs.list");self.assertEqual(self.rows(),[])  # what was there before the first look floods nobody
            j=self.job(pid,"novo.bin");bad=self.job(pid,"mau.bin");self.ok("jobs.list");self.assertEqual(self.rows(),[])
        self.s.close();self.end(pid,j);self.end(pid,bad,"failed","Unknown format")
        s=studio.Service();self.addCleanup(s.close);s.job_list();s.job_list();v=self.rows(s)
        self.assertEqual([(x["kind"],x["level"],x["what"],x["title"],x["text"],x["project"],x["ref"],x["read"],x["gone"]) for x in v],[("job","error","inspect","mau.bin","Unknown format",pid,bad,False,None),("job","ok","inspect","novo.bin",None,pid,j,False,None)])
        self.assertTrue(all(x["since"] and x["since"]<=x["at"] for x in v));n=s.activity_now()["notices"];self.assertEqual((n["unread"],n["level"],n["total"]),(2,"error",2))
        s.notice_read([v[0]["id"]]);self.assertEqual(s.activity_now()["notices"]["unread"],1);s.notice_read([v[0]["id"]],read=False);s.notice_read();self.assertEqual(s.activity_now()["notices"]["unread"],0)
        # To clear the list removes notices only, and they do not come back.
        self.assertEqual(s.notice_remove([v[0]["id"]])["notices"],1);self.assertEqual(s.notice_remove()["notices"],1);s.job_list();self.assertEqual(self.rows(s),[]);self.assertEqual({x["job_id"]:x["state"] for x in jobs.Queue(self.root/"demo").list()},{old:"done",j:"done",bad:"failed"})
    def test_a_finished_job_is_not_always_a_whole_result(self):
        with patch.object(studio,"start_worker",lambda *a,**k:None):pid=self.project();self.ok("jobs.list");j=self.job(pid)
        root=self.root/"demo";r={"job_id":j,"type":"decompile","progress":{"done":1000,"total":5000},"files":["inputs/a"]};out=root/"runs/jobs"/j/"out";out.mkdir(parents=True);(out/"ghidra-run.json").write_text('{"limit_reached":true}')
        self.assertEqual(self.s._less(root,r),"part 1000 5000");self.assertEqual(self.s._less(root,{**r,"progress":{"done":5000,"total":5000}}),"limit");(out/"ghidra-run.json").write_text('{"limit_reached":false}');self.assertIsNone(self.s._less(root,r))
        (out/"summary.json").write_text('{"failed":3}');self.assertEqual(self.s._less(root,{**r,"type":"texture-set"}),"failed 3");self.assertIsNone(self.s._less(root,{**r,"type":"inspect"}))
        with patch.object(self.s,"_less",lambda root,r:"limit"):self.end(pid,j);self.ok("jobs.list")
        self.assertEqual([(x["level"],x["text"]) for x in self.rows()],[("warning","limit")])
    def test_a_target_that_is_gone_is_said(self):
        with patch.object(studio,"start_worker",lambda *a,**k:None):pid=self.project();self.ok("jobs.list");j=self.job(pid)
        self.end(pid,j,"failed","x");self.ok("jobs.list");self.assertIsNone(self.rows()[0]["gone"]);jobs.Queue(self.root/"demo").put_away([j]);self.assertEqual(self.rows()[0]["gone"],"target");self.ok("projects.forget",True,project=pid);self.assertEqual(self.rows()[0]["gone"],"project")
    def test_operations_of_the_window(self):
        add=lambda **k:self.ok("notices.add",True,**{"label":"Testar a GPU","level":"error","ms":2500,"text":"TimeoutExpired",**k})
        add();add();v=self.rows();self.assertEqual([(x["count"],x["level"],x["read"],x["at"]-x["since"]) for x in v][0][:3],(2,"error",False))
        add(level="ok",text=None,verdict=True);add(level="warning",text="2 itens",verdict=True);v=self.rows();self.assertEqual({(x["level"],x["title"],x["read"]) for x in v},{("error",None,False),("ok","verdict",True),("warning","verdict",False)})
        self.bad("needs_confirmation","notices.add",label="a",level="ok",ms=1);self.bad("invalid","notices.add",True,label="a",level="great",ms=1);self.bad("invalid","notices.read",True,ids=["x"])
        add(label="Falar",text="api_key=abcdefabcdefabcdef");self.assertNotIn("abcdefabcdefabcdef",(studio.home()/"notices.json").read_text())
    def test_only_what_was_seen_is_cleared(self):
        n=self.s.notices;n.add("own","error",what="a",at=100);n.add("own","error",what="b",at=200);self.assertEqual(self.ok("notices.remove",True,before=150)["notices"],1);self.assertEqual([x["what"] for x in self.rows()],["b"])
    def test_the_list_has_an_end_and_survives_damage(self):
        n=notices.Notices(self.root/"n.json")
        with patch.object(notices,"MOST",5):
            for i in range(8):n.add("own","error",what=str(i),at=i+1)
            self.assertEqual([x["what"] for x in n.list()["rows"]],["7","6","5","4","3"])
        (self.root/"n.json").write_text("{");self.assertEqual(n.list()["rows"],[]);self.assertTrue((self.root/"notices-damaged.json").is_file());self.assertTrue(n.add("own","ok",what="x"));self.assertEqual(len(notices.Notices(self.root/"n.json").list()["rows"]),1)
        with patch.object(notices.stores,"_write",side_effect=OSError("full")):self.assertIsNone(n.add("own","ok",what="y"))  # a full disk disturbs no work
    def test_long_actions_tell_their_end_once(self):
        x={"what":"save","state":"failed","started":5,"error":"No space","project":None,"by":"engine"}
        with patch.object(self.s.backups,"state",lambda:x):self.ok("activity.now");self.ok("activity.now")
        v=self.rows();self.assertEqual([(r["kind"],r["level"],r["what"],r["text"],r["count"],r["read"]) for r in v],[("backup","error","save","No space",1,False)])
        with patch.object(self.s.backups,"state",lambda:{**x,"state":"done","started":9,"error":None}):self.assertEqual(self.ok("activity.now")["notices"]["unread"],1)  # a backup that went well by itself asks for nobody
    def test_command(self):
        self.s.notices.add("own","error",what="a")
        def run(*a):
            o=io.StringIO()
            with contextlib.redirect_stdout(o):self.assertEqual(cli.main(["notices",*a]),0)
            return json.loads(o.getvalue())
        self.assertEqual(run()["rows"][0]["what"],"a");run("--read");self.assertTrue(run()["rows"][0]["read"]);self.assertEqual(run("--clear")["notices"],1);self.assertEqual(run()["rows"],[])

class Window(unittest.TestCase):
    def test_no_name_is_declared_twice(self):
        """The scripts of the window share one scope. A second `const` with the same name stops the whole file that has it."""
        ui=Path(__file__).parents[1]/"studio/ui";seen={}
        for f in re.findall(r'<script src="([a-z]+\.js)"',(ui/"index.html").read_text(encoding="utf-8")):
            for line in (ui/f).read_text(encoding="utf-8").splitlines():
                m=re.match(r"(?:const|let|class|(?:async )?function) ([A-Za-z_$][\w$]*)",line)
                if m:seen.setdefault(m[1],[]).append(f)
        self.assertGreater(len(seen),200);self.assertEqual({k:v for k,v in seen.items() if len(v)>1},{})
    def test_ids_are_used_once(self):
        ids=re.findall(r'\bid="([^"]+)"',(Path(__file__).parents[1]/"studio/ui/index.html").read_text(encoding="utf-8"));self.assertEqual({x for x in ids if ids.count(x)>1},set())

class Agents(test_v330.Team):
    def rows(self):return self.call("notices.list")["rows"]
    def until(self,f,most=20):
        end=time.monotonic()+most
        while not (r:=f()):self.assertLess(time.monotonic(),end);time.sleep(0.05)
        return r
    def test_an_answer_and_a_team_leave_a_row(self):
        c=self.chat("claude");self.say(c,"SLOW");self.until(lambda:[x for x in self.call("activity.now")["rows"] if x["kind"]=="chat"]);self.call("chats.stop",project=self.p,chat=c);self.until(lambda:not self.call("activity.now")["rows"]);r=self.until(self.rows)[0]
        self.assertEqual((r["kind"],r["level"],r["what"],r["ref"],r["project"],r["gone"]),("chat","info","stopped",c,self.p,None))
        self.allow();self.script("codex","SLOW");t=self.make(goal="SLOW work");self.do("start",t);self.until(lambda:[x for x in self.call("activity.now")["rows"] if x["kind"]=="team" and "chat" in x]);self.do("stop",t);self.until(lambda:not [x for x in self.call("activity.now")["rows"] if x["kind"]=="team" and "chat" in x])
        r=self.until(lambda:[x for x in self.rows() if x["kind"]=="team"])[0];self.assertEqual((r["level"],r["what"],r["ref"]),("info","stopped",t));self.assertEqual(sum(x["kind"]=="chat" for x in self.rows()),1)
if __name__=="__main__":unittest.main()
