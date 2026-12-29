"""v3.2.0: a temporary worker in Google Cloud, against a stand-in for gcloud, and the progress page in Drive."""
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import cli,cloud,drive,net,policy,projects,shared,studio
import fake_gcloud
from test_v28 import Project
from test_v282 import Shared
WANT={"cloud":"example-project","commit":"c"*40,"machine":"e2-standard-2","hours":2,"disk":30,"zone":"us-central1-a"}

class Cloud(Project):
    def setUp(self):
        super().setUp();env=patch.dict(os.environ);env.start();self.addCleanup(env.stop);fake_gcloud.install(self.root/"gc loud");w=patch.object(cloud,"WAIT",0);w.start();self.addCleanup(w.stop);self.mode("hybrid")
    def mode(self,m):policy.configure(self.p,mode=m)
    def plan(self,**kw):return cloud.plan(self.p,**{**WANT,**kw})
    def create(self,approve=None,**kw):w={**WANT,**kw};return cloud.create(self.p,w,approve or cloud.plan(self.p,**w)["approve"],authorized=True)
    def fault(self,match,what="The service is not available"):d=fake_gcloud.load();d["faults"].append([match,what]);fake_gcloud.save(d)
    def things(self):return sorted(k.split("/")[0].split()[-1] for k in fake_gcloud.load()["things"])
    def changed(self):return [c for c in fake_gcloud.load()["calls"] if any(x in c for x in ("create","delete","enable","add","add-iam-policy-binding"))]
    def remove(self):return cloud.remove(self.p,cloud.remove(self.p,authorized=True)["approve"],authorized=True)
ALL=["instances","networks","secrets","service-accounts","subnets"]

class CreateTests(Cloud):
    def test_plan_only_shows(self):
        p=self.plan();self.assertEqual((p["status"],p["estimate_usd"],p["budget_usd"]),("needs_approval",0.15,5.0));self.assertEqual(fake_gcloud.load()["calls"],[]);self.assertEqual(cloud.ledger()["runs"],[]);self.assertTrue(any("1 machine e2-standard-2" in x for x in p["resources"]))
        text="\n".join(p["commands"])
        for bad in ("firewall","accelerator","windows","billing","quota"):self.assertNotIn(bad,text)
        # What is run is what was shown, in the same order, and nothing else.
        self.create();self.assertEqual([cloud.show(c[:-1]) for c in self.changed()],p["commands"])
    def test_approval_belongs_to_one_list(self):
        code=self.plan()["approve"]
        for kw in ({"hours":3},{"machine":"e2-standard-4"},{"commit":"d"*40},{"zone":"us-central1-b"},{"disk":31}):
            with self.subTest(kw),self.assertRaisesRegex(ValueError,"another list"):self.create(code,**kw)
        with self.assertRaisesRegex(ValueError,"authorization"):cloud.create(self.p,WANT,code,authorized=False)
        self.assertEqual(self.changed(),[])
    def test_strange_values(self):
        for k,v in (("cloud","x; rm -rf /"),("cloud","a&calc-aaaa"),("commit","main"),("machine","a2-highgpu-1g"),("hours",13),("hours",True),("disk",5000),("zone","us-central1-a --x"),("zone",None)):
            with self.subTest(k,v=v),self.assertRaises(ValueError):self.plan(**{k:v})
    def test_whole_way(self):
        r=self.create();self.assertEqual(r["status"],"created");self.assertEqual(self.things(),ALL);d=fake_gcloud.load();m=next(v for k,v in d["things"].items() if "instances" in k)["flags"]
        self.assertEqual((m["max-run-duration"],m["instance-termination-action"]),("2h","DELETE"));self.assertEqual(d["inputs"],[self.vault.get("google-drive")]);self.assertNotIn("refresh",json.dumps(d["calls"]));self.assertNotIn("refresh",json.dumps(cloud.ledger()))
        s=cloud.status(self.p);self.assertEqual((s["machine"]["state"],s["machine"]["checked"]),("expected",False));s=cloud.status(self.p,online=True);self.assertEqual(s["machine"]["state"],"running");self.assertLess(s["spent_usd"],0.01);self.assertIn("RF: ENDING",cloud.console(self.p)["lines"])
        self.assertIn("already has a machine",self.plan()["problems"][0])
        with self.assertRaisesRegex(ValueError,"already has a machine"):self.create("0"*12)
        # The machine deleted itself; the rest is still there and is taken away.
        d=fake_gcloud.load();d["things"]={k:v for k,v in d["things"].items() if "instances" not in k};fake_gcloud.save(d);self.assertEqual(cloud.status(self.p,online=True)["machine"]["state"],"gone")
        r=self.remove();self.assertEqual((r["status"],len(r["checked"])),("removed",5));self.assertEqual(self.things(),[]);self.assertEqual(cloud.status(self.p)["machine"]["state"],"ended");self.assertEqual(cloud.remove(self.p,authorized=True)["status"],"nothing");self.assertEqual(self.plan()["problems"],[])
    def test_stops_and_continues(self):
        for at in ("services enable","service-accounts create","secrets create","add-iam-policy-binding rf-","networks create","subnets create","instances create"):
            for how in ("Quota was reached for someone@example.com","lose"):
                with self.subTest(at,how=how):
                    self.fault(at,how)
                    with self.assertRaises(cloud.Failed) as e:self.create()
                    self.assertNotIn("someone@",str(e.exception)+json.dumps(cloud.ledger()));self.assertEqual(cloud.status(self.p,online=True)["machine"]["state"] in ("incomplete","running"),True)
                    p=self.plan();self.assertTrue(p["continues"]);self.assertEqual(p["problems"],[]);self.assertEqual(self.create()["status"],"created");self.assertEqual(self.things(),ALL);self.assertEqual(len([r for r in cloud.ledger()["runs"] if not r["ended_at"]]),1);self.assertEqual(self.remove()["status"],"removed");self.assertEqual(self.things(),[])
    def test_unclear_answer_is_not_an_absence(self):
        self.fault("instances describe","Permission denied")
        with self.assertRaises(cloud.Failed):self.create()
        self.assertNotIn("instances",self.things());self.create();self.fault("instances describe","Permission denied")
        with self.assertRaises(cloud.Failed):cloud.status(self.p,online=True)
        self.fault("instances describe","Permission denied");r=self.remove();self.assertEqual(r["status"],"incomplete");self.assertIn("instances",self.things());self.assertTrue(cloud.status(self.p)["machine"]["needs_cleanup"]);self.assertEqual(self.remove()["status"],"removed");self.assertEqual(self.things(),[])
    def test_a_continued_creation_keeps_its_settings(self):
        self.fault("add-iam-policy-binding rf-");self.assertRaises(cloud.Failed,self.create);self.assertIn("other settings",self.plan(zone="us-central1-b")["problems"][0]);self.assertEqual(self.plan(hours=1)["problems"],[])
        self.fault("instances add-iam");self.assertRaises(cloud.Failed,self.create);self.assertIn("other settings",self.plan(hours=1)["problems"][0]);cloud.limit(0.1);self.assertIn("limit",self.plan()["problems"][0])
    def test_new_service_account_needs_time(self):
        for _ in range(3):self.fault("add-iam-policy-binding rf-","INVALID_ARGUMENT: Service account rf-x@example-project.iam.gserviceaccount.com does not exist.")
        self.assertEqual(self.create()["status"],"created")
    def test_foreign_machine_stays(self):
        n=self.plan()["name"];d=fake_gcloud.load();d["things"]["compute instances/"+n]={"name":n,"status":"RUNNING","labels":{}};fake_gcloud.save(d)
        with self.assertRaisesRegex(cloud.Failed,"did not create"):self.create()
        self.assertEqual(self.remove()["status"],"incomplete");self.assertIn("instances",self.things())
    def test_what_has_to_be_ready(self):
        self.mode("local");self.assertIn("mode local",self.plan()["problems"][0]);self.assertRaises(ValueError,self.create);self.mode("cloud");d=fake_gcloud.load();d["signed_in"]=False;fake_gcloud.save(d)
        with self.assertRaisesRegex(ValueError,"not signed in"):self.create()
        self.vault.delete("google-drive")
        with self.assertRaisesRegex(ValueError,"Drive is not connected"):self.create()
        with patch.object(cloud.shutil,"which",return_value=None),self.assertRaisesRegex(ValueError,"PATH"):cloud.gcloud(["x"])
        self.assertEqual((self.changed(),cloud.ledger()["runs"]),([],[]))
    def test_limit_and_estimate(self):
        cloud.limit(0.2);self.assertEqual(self.plan()["problems"],[]);self.assertIn("limit",self.plan(hours=4)["problems"][0]);self.create();later=time.time()+3*3600
        with patch.object(cloud.time,"time",return_value=later):
            # Google deleted the machine at its end. The whole time counts, and no more.
            s=cloud.status(self.p);self.assertEqual((s["machine"]["state"],s["spent_usd"]),("over",0.15));self.assertIn("limit",self.plan(hours=1)["problems"][0])
        for bad in (-1,301,"5",True,float("nan")):self.assertRaises(ValueError,cloud.limit,bad)
    def test_one_at_a_time(self):
        self.assertFalse(cloud.working())
        with cloud._alone():
            self.assertTrue(cloud.working())
            with self.assertRaisesRegex(ValueError,"Another window"):self.create()
        self.assertFalse(cloud.working())
    def test_same_version_on_both_sides(self):
        def web(version):
            def request(method,url,**kw):
                class A:status=200;body=b"a"*40 if "api.github" in url else f'__version__ = "{version}"'.encode()
                return A
            return request
        with patch.object(net,"request",web(cloud.__version__)):self.assertEqual(cloud.newest(),"a"*40)
        with patch.object(net,"request",web("9.9.9")),self.assertRaisesRegex(ValueError,"9.9.9"):cloud.newest()
    def test_commands(self):
        def run(*a):
            o=io.StringIO()
            with contextlib.redirect_stdout(o),contextlib.redirect_stderr(io.StringIO()):code=cli.main([str(x) for x in a])
            return code,json.loads(o.getvalue())
        a=(self.p,"--cloud-project","example-project","--commit","c"*40);code,p=run("cloud-plan",*a);self.assertEqual(code,0);self.assertEqual(run("cloud-create",*a,"--approve",p["approve"],"--authorized")[1]["status"],"created");self.assertEqual(run("cloud-plan",*a)[0],1);self.assertEqual(run("cloud-status",self.p,"--online")[1]["machine"]["state"],"running");self.assertTrue(run("cloud-log",self.p)[1]["lines"])
        r=run("cloud-remove",self.p,"--authorized")[1];self.assertEqual(self.things(),ALL);self.assertEqual(run("cloud-remove",self.p,"--approve",r["approve"],"--authorized")[1]["status"],"removed");self.assertEqual(run("cloud-limit","--usd","7")[1]["budget_usd"],7)
    def test_startup_script(self):
        self.assertIn(cloud.SCRIPT.name,(HERE.parent/"studio/build-engine.py").read_text())  # the installed Studio has it too
        with patch.object(cloud,"SCRIPT",self.root/"missing"),self.assertRaisesRegex(ValueError,"start script"):self.create()
        self.assertEqual(self.changed(),[])
        s=cloud.SCRIPT.read_text();self.assertLess(s.index("trap goodbye EXIT"),s.index("apt-get"));self.assertIn("rf-secret",s);self.assertNotIn("poweroff",s)
        for code in re.findall(r"<<'PY'.*?\n(.*?)\nPY\n",s,re.S):compile(code,"startup","exec")
        if os.name!="nt":subprocess.run(["bash","-n",str(cloud.SCRIPT)],check=True)
    @unittest.skipIf(os.name=="nt","the machine has Linux")
    def test_the_machine_deletes_itself_after_a_failure(self):
        # The real script with stand-ins for curl and python3: an installation that fails still ends in the deletion.
        b=self.root/"bin";b.mkdir();log=self.root/"log"
        for n,t in (("curl",'case "$*" in *rf-commit*) printf %040d 0;; *rf-project*) printf %032d 0;; *rf-idle*) echo 900;; *rf-secret*) echo rf-000000000000;; esac'),("apt-get","exit 7"),("sync",":"),("python3",f'cat >> "{log}"')):p=b/n;p.write_text("#!/bin/sh\n"+t+"\n");p.chmod(0o755)
        p=subprocess.run(["bash",str(cloud.SCRIPT)],env={"PATH":f"{b}:/usr/bin:/bin"},capture_output=True,text=True,timeout=30);self.assertEqual(p.returncode,7,p.stderr);self.assertIn("RF: ENDING",p.stdout);self.assertIn('"DELETE")',log.read_text())

class StudioTests(Cloud):
    def setUp(self):
        super().setUp();secrets=self.root/"secrets";secrets.mkdir();(secrets/"google-drive").write_text(self.vault.get("google-drive"));local=str(self.root/"local");os.environ.update(REVERSEFORGE_HOME=str(self.root/"home"),REVERSEFORGE_SECRETS_DIR=str(secrets),XDG_STATE_HOME=local,LOCALAPPDATA=local)
        # The separate process sees the real folders of these variables, so this one has to use the same.
        p=patch.object(drive,"state_home",REAL_HOME);p.start();self.addCleanup(p.stop);n=patch.object(cloud,"newest",lambda:"c"*40);n.start();self.addCleanup(n.stop);self.s=studio.Service();self.pid=self.ok("projects.open",True,folder=str(self.p))["id"]
        # A process of its own frees its lock a moment before it ends. Windows keeps its log open until then, so the folder waits.
        real=subprocess.Popen;made=[]
        def start(*args,**kw):made.append(real(*args,**kw));return made[-1]
        o=patch.object(subprocess,"Popen",start);o.start();self.addCleanup(lambda:[x.wait(30) for x in made]);self.addCleanup(o.stop)
    def ok(self,m,confirmed=False,**p):r=studio.answer(self.s,json.dumps({"id":1,"method":m,"params":{**p,**({"confirmed":True} if confirmed else {})}}));self.assertNotIn("error",r);return r["result"]
    def end(self):
        for _ in range(600):
            r=self.ok("cloud.status",project=self.pid)
            if not r["busy"]:return r
            time.sleep(0.05)
        self.fail(r)
    def test_from_the_window(self):
        a={"project":self.pid,"cloud_project":"example-project","machine":"e2-standard-2","hours":2};p=self.ok("cloud.plan",**a);self.ok("cloud.create",True,commit=p["want"]["commit"],approve=p["approve"],**a);r=self.end();self.assertEqual(r["machine"]["state"],"expected",r["log"]);self.assertIn('"status": "created"',r["log"]);self.assertEqual(self.things(),ALL);self.assertEqual(self.ok("cloud.status",project=self.pid,online=True)["machine"]["state"],"running")
        p=self.ok("cloud.remove-plan",project=self.pid);self.ok("cloud.remove",True,project=self.pid,approve=p["approve"]);r=self.end();self.assertEqual(r["machine"]["state"],"ended",r["log"]);self.assertEqual(self.things(),[])
REAL_HOME=drive.state_home

class ProgressTests(Shared):
    def page(self):f=self.files("board");self.assertLessEqual(len(f),1);return f[0]["data"].decode() if f else None
    def test_page_in_the_folder_of_the_project(self):
        job=self.add();self.work(self.queue(self.away()));t=self.page();self.assertIn("1 concluída",t);self.assertIn(job[:10],t);self.assertIn("horário de Brasília",t);self.assertNotIn("a.bin",t);self.assertEqual(self.files("board")[0]["parents"],self.files("job")[0]["parents"] and self.files("manifest")[0]["parents"])
        self.add(n=4);self.work(self.queue());self.assertIn("2 concluída",self.page())
        # Nobody can use this to write over another file.
        with self.assertRaisesRegex(ValueError,"progress page"):self.q.s.page(self.files("job")[0]["id"],b"x")
    def test_a_page_that_fails_stops_no_job(self):
        self.add();q=self.queue();said=[];q.log=said.append
        with patch.object(shared,"progress_text",side_effect=OSError("no")):self.assertEqual(self.work(q)["jobs"][0]["state"],"done")
        self.assertTrue(any("progress page" in x for x in said))
    def test_text_of_the_page(self):
        r=lambda **k:{"job_id":"J-"+"1"*24,"type":None,"state":"queued","progress":None,"error":None,**k};t=shared.progress_text("Meu jogo",[r(),r(state="running",type="texture-2x",progress={"done":3,"total":9}),r(state="failed",type="inspect",error="disco cheio")],[{"on":True,"location":"cloud"},{"on":False,"location":"local"}],1766966400)
        for x in ("Meu jogo","28/12/2025 21:00","1 em execução","Workers ativos: 1 na nuvem","Ampliar texturas 2x","3 de 9","Motivo: disco cheio"):self.assertIn(x,t)
        self.assertLess(t.index("3 de 9"),t.index("(J-11111111): na fila"))

class ShareTests(Shared):
    def test_a_worker_takes_first_what_only_it_can_do(self):
        # The computer with the graphics card leaves common work to the other worker.
        common=self.add(n=1);special=self.add(n=2)
        own=self.queue();rows=[{"id":"x","on":True,"location":"cloud","caps":{"disk_free_bytes":10**12}}]
        with patch.object(own,"workers",return_value=rows),patch.object(shared,"_identity",return_value="me"),patch.object(shared,"why_not",side_effect=lambda spec,*a,**k:"no graphics card" if spec["job_id"]==special else None):
            self.assertEqual([r["job"] for r in own._order(own._latest().values())],[special,common])
        with patch.object(own,"workers",return_value=[]):self.assertEqual({r["job"] for r in own._order(own._latest().values())},{special,common})

if __name__=="__main__":unittest.main()
