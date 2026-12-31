"""v2.8.2: the shared queue against the local stand-in, projects on a second computer, and worker setup."""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import artifacts,cache,capabilities,cli,credentials,drive,ghidra,jobs,projects,shared,stores,worker
from reverseforge.evidence import digest_bytes
import job_child
from test_v28 import KIB,Project
CAPS={"engine":jobs.__version__,"os":"test","cpu_count":4,"ram_bytes":32<<30,"disk_free_bytes":10**12,"tools":{},"packages":{},"gpus":[],"gpu_check":None}

class Shared(Project):
    def setUp(self):
        super().setUp()
        for p in (patch.dict(worker.TYPES,{"fake":job_child.Fake}),patch.object(worker,"ENTRY",(str(HERE/"job_child.py"),)),patch.object(shared,"POLL",0.05),patch.object(shared.SharedQueue,"poll",0.05)):p.start();self.addCleanup(p.stop)
        self.a=self.item("inputs/a.bin",b"A"*100);self.store(self.a);self.q=self.queue()
    def queue(self,root=None):return shared.SharedQueue(root or self.p,log=lambda _:None)
    def away(self,name="away"):p=self.root/name;shared.rebuild(p,projects.status(self.p)["project_id"],authorized=True);return p
    def spec(self,what="steps",n=2,mode="cloud",**kw):return jobs.describe(self.p,"fake",[self.a],params={"what":what,"n":n},mode=mode,share_private=True,**kw)
    def add(self,*a,**kw):s=self.spec(*a,**kw);self.assertEqual(self.q.submit(s)["status"],"queued");return s["job_id"]
    def claim(self,q,location="cloud",**caps):return q.claim("w",location,{**CAPS,**caps})
    def work(self,q,location="cloud",**kw):return worker.work(q.root,location=location,authorized=True,keep_free=0,log=lambda _:None,queue=q,**kw)
    def state(self,job):return self.q.show(job)["state"]
    def ends(self):return [f for f in self.files("outcome")]

class QueueTests(Shared):
    def test_whole_way_between_two_computers(self):
        job=self.add(n=3);self.assertEqual(self.q.submit(self.spec(n=3))["status"],"unchanged");away=self.away();self.assertFalse((away/"inputs/a.bin").exists());r=self.work(self.queue(away));self.assertEqual(r["jobs"],[{"job_id":job,"state":"done"}]);self.assertTrue((away/"inputs/a.bin").is_file())
        r=self.q.show(job);self.assertEqual((r["state"],r["attempt"],r["error"]),("done",1,None));self.assertFalse((self.p/"runs/jobs"/job).exists());r=self.q.fetch(job);self.assertEqual((r["status"],r["files"]),("fetched",3));worker.check_result(self.p,job,self.spec(n=3));self.assertEqual(self.q.fetch(job)["status"],"unchanged");self.assertEqual(self.work(self.queue(away))["jobs"],[])
    def test_only_one_worker_gets_an_attempt(self):
        # Both have the same old list, as if they asked in the same moment.
        self.add();qs=[self.queue(),*(self.queue(self.away(f"w{i}")) for i in range(3))];rows=[q._latest() for q in qs];got=[]
        def go(q,r):
            with patch.object(q,"_latest",lambda:r):got.append(q.claim("w","cloud",CAPS))
        ts=[threading.Thread(target=go,args=x) for x in zip(qs,rows)];[t.start() for t in ts];[t.join() for t in ts];self.assertEqual(sum(x is not None for x in got),1);self.assertEqual(len(self.files("claim")),1);self.assertIsNone(self.claim(self.queue()))
    def test_lost_answer_to_a_claim(self):
        self.add();self.g.fault("POST /drive/v3/files$","lose");self.g.fault(r"POST /drive/v3/files\?","lose");c=self.claim(self.q);self.assertIsNotNone(c);self.assertEqual(len(self.files("claim")),1);self.assertFalse(self.q.heartbeat(c["spec"]["job_id"],c["lease"],now=True))
    def test_cancel_and_result_exclude_each_other(self):
        job=self.add();c=self.claim(self.q);self.assertEqual(self.queue().cancel(job),"cancelled");self.assertTrue(self.q.heartbeat(job,c["lease"],now=True));self.assertEqual(self.q.finish(job,c["lease"],lambda:self.fail("published")),"cancelled");self.assertEqual(self.state(job),"cancelled")
        # Cancelled in the last moment, after the worker asked for the last time.
        job=self.add(n=5);q=self.queue();real=q._end
        def end(row,doc,state,**kw):
            if state=="done":self.assertEqual(self.queue().cancel(job),"cancelled")
            return real(row,doc,state,**kw)
        with patch.object(q,"_end",end):self.assertEqual(self.work(q)["jobs"],[{"job_id":job,"state":"cancelled"}])
        self.assertEqual(self.state(job),"cancelled")
        with self.assertRaisesRegex(ValueError,"not done"):self.q.fetch(job)
        # Repeated, the work that is already here counts.
        self.assertEqual(self.q.retry(job),"queued");self.assertEqual(self.work(self.queue())["jobs"],[{"job_id":job,"state":"done"}]);self.assertEqual((self.q.cancel(job),self.q.show(job)["round"]),("done",2))
        with self.assertRaises(ValueError):self.q.retry(job)
    def test_cancel_stops_a_running_job(self):
        job=self.add("hang");q=self.queue();real=q.heartbeat
        def beat(j,l,p=None,now=False):
            if not self.ends():self.queue().cancel(job)
            return real(j,l,p,now=True)
        with patch.object(q,"heartbeat",beat):self.assertEqual(self.work(q)["jobs"],[{"job_id":job,"state":"cancelled"}])
        self.assertIsNone(q.held)
    def test_lease_uses_the_time_of_google(self):
        job=self.add();c=self.claim(self.q);other=self.queue();self.g.shift=shared.LEASE-5;self.assertIsNone(self.claim(other));self.assertEqual(other.show(job)["state"],"running");self.g.shift+=10;self.assertEqual(self.queue().show(job)["state"],"queued")
        # Expired, although nobody else has it yet.
        with self.assertRaises(jobs.LostLease):self.q.heartbeat(job,c["lease"],now=True)
        d=self.claim(self.queue());self.assertEqual(d["attempt"],2);self.assertEqual(self.state(job),"running")
        for call in (lambda:self.q.finish(job,c["lease"],lambda:None),lambda:self.q.fail(job,c["lease"],"x",again=True)):
            with self.assertRaises(jobs.LostLease):call()
        self.assertEqual(self.ends(),[])
    def test_heartbeat_keeps_the_lease_and_shows_progress(self):
        job=self.add();c=self.claim(self.q)
        for _ in range(3):self.g.shift+=shared.LEASE-60;self.q.s.meta(self.folder);self.assertFalse(self.q.heartbeat(job,c["lease"],{"done":1,"total":4},now=True))
        self.assertIsNone(self.claim(self.queue()));self.assertEqual(self.state(job),"running");self.assertEqual(self.q.show(job)["progress"],{"done":1,"total":4})
    def test_newer_attempt_ends_the_older_one(self):
        job=self.add();c=self.claim(self.q);self.g.shift=shared.LEASE+5;q=self.queue();d=self.claim(q);self.g.shift=0;self.q.s.meta(self.folder)
        with self.assertRaises(jobs.LostLease):self.q.heartbeat(job,c["lease"],now=True)
        self.assertIsNotNone(d)
    def test_no_connection(self):
        job=self.add();c=self.claim(self.q);self.g.fault(".","drop",*["drop"]*400);self.assertFalse(self.q.heartbeat(job,c["lease"],now=True));self.q.held["last"]-=shared.LEASE
        with self.assertRaises(jobs.LostLease):self.q.heartbeat(job,c["lease"],now=True)
        q=self.q;self.assertIsNone(self.claim(q));self.g.faults.clear();self.assertEqual(self.state(job),"running")
    def test_attempts_and_reasons(self):
        job=self.add("flaky",limits={"attempts":2});self.assertEqual([x["state"] for x in self.work(self.queue())["jobs"]],["queued","done"]);self.assertEqual(self.q.show(job)["attempt"],2)
        job=self.add("bad");self.assertEqual(self.work(self.queue())["jobs"][-1]["state"],"failed");self.assertTrue(self.q.show(job)["error"])
        job=self.add(n=7,limits={"attempts":1});self.claim(self.queue());self.g.shift=shared.LEASE+5;self.assertIsNone(self.claim(self.queue()));r=self.q.show(job);self.assertEqual(r["state"],"failed");self.assertIn("stopped answering",r["error"])
    def test_worker_started_before_the_first_job(self):
        q=self.queue(self.away());self.assertIsNone(self.claim(q));job=self.add();self.assertEqual(self.claim(q)["spec"]["job_id"],job)
    def test_given_back_does_not_count(self):
        job=self.add(limits={"attempts":1})
        for _ in range(3):c=self.claim(self.q);self.q.release(job,c["lease"]);self.assertEqual(self.state(job),"queued")
        self.assertEqual(self.work(self.queue())["jobs"],[{"job_id":job,"state":"done"}])
    def test_who_may_take_what(self):
        with self.assertRaisesRegex(ValueError,"private"):jobs.describe(self.p,"fake",[self.a],params={"what":"steps","n":1},mode="hybrid")
        a=self.add(mode="local");self.assertIsNone(self.claim(self.q));self.assertIn("local",self.work(self.q)["not_for_this_worker"][0]["reasons"][0]);self.assertIsNone(self.claim(self.q,"local",engine="0.0.1"));self.assertEqual(self.claim(self.q,"local")["spec"]["job_id"],a)
        self.q.release(a,self.q.held["lease"]);b=self.add(n=4,mode="hybrid");self.assertEqual(self.claim(self.q)["spec"]["job_id"],b)
    def test_file_must_be_stored(self):
        b=self.item("inputs/b.bin",b"B");s=jobs.describe(self.p,"fake",[b],params={"what":"steps","n":1},mode="local")
        with self.assertRaisesRegex(ValueError,"Store it first"):self.q.submit(s)
        self.assertEqual(self.files("job"),[])
    def test_new_file_reaches_an_older_copy(self):
        away=self.away();b=self.item("inputs/b.bin",b"B");self.store(b);self.q=self.queue();s=jobs.describe(self.p,"fake",[b],params={"what":"steps","n":1},mode="cloud",share_private=True);self.q.submit(s);self.assertEqual(self.work(self.queue(away))["jobs"],[{"job_id":s["job_id"],"state":"done"}])
    def test_changed_files_of_the_queue(self):
        job=self.add();f=self.files("job")[0];good=f["data"]
        def attempt(d):raw=json.dumps(d).encode();f["data"]=raw;f["appProperties"]["rfSha"]=digest_bytes(raw);self.assertIsNone(self.claim(self.queue()))
        f["data"]=good[:-1]+b" ";self.assertEqual(self.queue().list(),[]);d=json.loads(good)
        for change in (lambda d:d["spec"]["limits"].update(seconds=86400),lambda d:d["spec"].update(type="shell"),lambda d:d.update(claims=[]),lambda d:d.update(outcome=d["claims"][0]),lambda d:d.update(claims=["../x",*d["claims"]]),lambda d:d["spec"]["inputs"][0].update(path="../../x"),lambda d:d.update(x=1),lambda d:d["spec"].update(job_id="J-"+"0"*24)):x=json.loads(good);change(x);attempt(x)
        self.assertEqual(self.files("claim"),[]);f["data"]=good;f["appProperties"]["rfSha"]=digest_bytes(good);self.assertIsNotNone(self.claim(self.queue()));self.assertEqual(d["spec"]["job_id"],job)
    def test_damaged_results_are_refused(self):
        job=self.add();self.work(self.queue(self.away()));r=self.files("result")[0];good=r["data"];o=self.ends()[0]
        def edit(f):d=json.loads(good);f(d);r["data"]=json.dumps(d).encode()
        for name,change in (("path",lambda d:d["files"][0].update(path="../../../x")),("drive",lambda d:d["files"][0].update(path="C:x")),("absolute",lambda d:d["files"][0].update(path="/tmp/x")),("job",lambda d:d.update(job_id="J-"+"0"*24)),("hash",lambda d:d["files"][0].update(sha256="0"*64)),("bytes",lambda d:d.update(bytes=1)),("spec",lambda d:d["spec"].update(engine="1"))):
            edit(change)
            with self.subTest(name),self.assertRaises(ValueError):self.queue().fetch(job)
        r["data"]=good;o["appProperties"]["rfRecord"]=self.files("object")[0]["id"]
        with self.assertRaisesRegex(ValueError,"record"):self.queue().fetch(job)
        self.assertFalse((self.p/"runs/jobs"/job).exists());o["appProperties"]["rfRecord"]=r["id"];self.assertEqual(self.queue().fetch(job)["status"],"fetched")
    def test_upload_of_the_result_continues(self):
        # The connection fails while the result goes up. The next attempt uses the finished work.
        job=self.add(n=3);away=self.away();self.g.fault("POST /upload.*resumable",*[(500,"x")]*6)
        with patch.object(drive,"SMALL",0):r=self.work(self.queue(away))
        self.assertEqual([x["state"] for x in r["jobs"]],["queued","done"]);self.assertEqual(len((away/"private/jobs"/job/"log.txt").read_text().split("--- run 1, attempt ")),2)
    def test_cache_leaves_inputs_of_a_running_job(self):
        r=artifacts.add;out="runs/jobs/J-"+"1"*24+"/out/r.bin";b=self.item(out,b"B"*50,"derived");self.assertIsNotNone(r);self.store(b);self.q=self.queue();s=jobs.describe(self.p,"fake",[b],params={"what":"steps","n":1},mode="local");self.q.submit(s);c=self.claim(self.q,"local");self.q.prepare(c["spec"],lambda:None);k=cache.preview(self.p,"gdrive:",max_bytes=0,authorized=True);self.assertEqual((k["would_remove"],k["kept"][0]["reason"]),([],cache.BUSY));self.q.release(s["job_id"],c["lease"]);self.assertEqual(len(cache.apply(self.p,cache.preview(self.p,"gdrive:",max_bytes=0,authorized=True)["approve"],authorized=True)["removed"]),1)
        self.assertEqual(self.work(self.queue(),"local")["jobs"][0]["state"],"done");self.assertTrue((self.p/out).is_file())
    def test_pilot_script(self):
        s=importlib.util.spec_from_file_location("shared_pilot",HERE.parent/"scripts/shared-pilot.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);lines=[];m.pilot(lines.append,trash=True);self.assertIn("cancelled job was not taken",lines);self.assertTrue(next(f for f in self.files("store") if f["name"].startswith("shared-pilot"))["trashed"])
    def test_commands(self):
        def run(*a):
            o,e=io.StringIO(),io.StringIO()
            with contextlib.redirect_stdout(o),contextlib.redirect_stderr(e):
                try:code=cli.main([str(x) for x in a])
                except SystemExit as x:code=x.code
            return code,o.getvalue()+e.getvalue()
        code,out=run("job-submit",self.p,"inspect","--id",self.a,"--shared","--authorized");self.assertEqual(code,0,out);job=json.loads(out)["job_id"];self.assertFalse((self.p/jobs.QUEUE).exists());self.assertEqual(json.loads(run("job-list",self.p,"--shared")[1])["jobs"][0]["state"],"queued")
        away=self.root/"cli";code,out=run("worker-run",away,"--shared","--project",projects.status(self.p)["project_id"],"--location","local","--keep-free",0,"--authorized");self.assertEqual(code,0,out);self.assertEqual(json.loads(run("job-show",self.p,job,"--shared")[1])["state"],"done");code,out=run("job-fetch",self.p,job);self.assertEqual((code,json.loads(out)["status"]),(0,"fetched"));self.assertEqual(json.loads(run("job-cancel",self.p,job,"--shared")[1])["state"],"done")
        self.assertEqual(run("worker-run",self.root/"none","--project","x","--location","local","--authorized")[0],2);self.assertNotIn("secret",out)

    def test_credential_pipe_command(self):
        o=io.StringIO()
        with patch.object(credentials,"get",lambda n:"original-value-1"),contextlib.redirect_stdout(o):code=cli.main(["credential-pipe","nexus","--authorized","--",sys.executable,"-c","import sys;print(len(sys.stdin.read()),sys.argv[1:])","create","--data-file=-"])
        self.assertEqual((code,o.getvalue().strip()),(0,"16 ['create', '--data-file=-']"))

class RebuildTests(Shared):
    def test_rebuilt_project(self):
        away=self.away();a,b=projects.status(self.p),projects.status(away);self.assertEqual({k:a[k] for k in ("project_id","slug","title")},{k:b[k] for k in ("project_id","slug","title")});r=artifacts.overview(away);self.assertEqual((r["status"],r["missing_without_stored_copy"]),("incomplete",[]));self.assertEqual(artifacts.fetch(away,"gdrive:",self.a,"inputs/a.bin",authorized=True)["status"],"restored");self.assertEqual(artifacts.overview(away,verify=True)["status"],"ok")
        with self.assertRaises(FileExistsError):self.away()
        self.assertEqual([x["project_id"] for x in shared.available()],[a["project_id"]]);self.assertEqual(shared.rebuild(self.root/"only",authorized=True)["files_known"],1)
    def test_refused(self):
        for kw in ({"project":"0"*32},{"project":"' or '"}):
            with self.assertRaises(ValueError):shared.rebuild(self.root/"x",authorized=True,**kw)
        with self.assertRaises(ValueError):shared.rebuild(self.root/"x",authorized=False)
        self.assertFalse((self.root/"x").exists());f=self.files("manifest")[-1];good=json.loads(f["data"])
        for n,change in enumerate((lambda d:d["files"][0].update(path="../x"),lambda d:d["files"][0].update(path="private/x"),lambda d:d["files"][0].update(size=-1),lambda d:d["files"][0].update(x=1),lambda d:d.update(project_id="0"*32))):
            d=json.loads(json.dumps(good));change(d);f["data"]=json.dumps(d).encode();f["appProperties"]["rfSha"]=digest_bytes(f["data"])
            with self.subTest(n),self.assertRaises(ValueError):shared.rebuild(self.root/f"r{n}",projects.status(self.p)["project_id"],authorized=True)

class PipeTests(unittest.TestCase):
    def test_value_goes_to_standard_input_only(self):
        secret="original-refresh-token-000";v=json.dumps({"refresh_token":secret});code="import sys;d=sys.stdin.read();print(len(d),d,sys.argv[1:])"
        with patch.object(credentials,"get",lambda n:v):r=credentials.pipe("google-drive",[sys.executable,"-c",code,"x"])
        self.assertEqual(r[0],0);self.assertIn(str(len(v)),r[1]);self.assertIn("['x']",r[1]);self.assertNotIn(secret,r[1])
        with patch.object(credentials,"get",lambda n:None),self.assertRaises(ValueError):credentials.pipe("nexus",[sys.executable])
        with patch.object(credentials,"get",lambda n:v),self.assertRaisesRegex(ValueError,"not found"):credentials.pipe("nexus",["no-such-program-here"])

def script(name):
    s=importlib.util.spec_from_file_location(name.replace("-","_"),HERE.parent/"scripts"/(name+".py"));m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

class SetupTests(unittest.TestCase):
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name).resolve();self.m=script("setup-worker")
    def test_plan_changes_nothing(self):
        r=subprocess.run([sys.executable,str(HERE.parent/"scripts/setup-worker.py"),"--into",str(self.root/"new")],capture_output=True,text=True)
        if r.returncode:self.assertIn("x64",r.stderr)
        else:self.assertIn("Nothing was changed",r.stdout)
        self.assertFalse((self.root/"new").exists());t=(HERE.parent/"scripts/install-ghidra.sh").read_text();self.assertIn(self.m.GHIDRA[2],t);self.assertIn(self.m.GHIDRA[1].rsplit("/",1)[1],t)
    def tool(self,data,sha):
        class Answer(io.BytesIO):geturl=lambda self:"https://example.invalid/x"
        with patch.object(self.m.urllib.request,"urlopen",lambda *a,**k:Answer(data)),contextlib.redirect_stdout(io.StringIO()):return self.m.tool(self.root,("tool-1","https://example.invalid/tool.zip",sha,len(data)))
    def test_only_the_pinned_file_is_installed(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:i=zipfile.ZipInfo("inner/run");i.external_attr=0o755<<16;z.writestr(i,"x");z.writestr("inner/data","y")
        with self.assertRaisesRegex(ValueError,"SHA-256"):self.tool(b.getvalue()+b"x",digest_bytes(b.getvalue()))
        self.assertEqual(list(self.root.iterdir()),[]);p=self.tool(b.getvalue(),digest_bytes(b.getvalue()));self.assertEqual({x.name for x in p.iterdir()},{"run","data"});self.assertEqual(list(self.root.iterdir()),[p])
        if os.name!="nt":self.assertTrue(os.access(p/"run",os.X_OK));self.assertFalse(os.access(p/"data",os.X_OK))
    def test_letters_that_stop_ghidra_on_windows(self):
        with patch.object(self.m,"WINDOWS",True):
            for p,g in (("C:/Users/Jo\u00e3o/ReverseForge",False),("C:/Users/My Name/ReverseForge",True)):self.m.refuse(p,g)
            with self.assertRaisesRegex(ValueError,"--into"):self.m.refuse("C:/Users/Jo\u00e3o/ReverseForge",True)
        with patch.object(ghidra.shutil,"which",lambda n:"C:/Jo\u00e3o/bin/java.exe"):self.assertEqual(bool(ghidra.java_hint()),os.name=="nt")
    def test_start_command_has_no_fixed_path(self):
        t=self.m.start_command(self.root,True).read_text();self.assertNotIn(str(self.root),t);self.assertIn("GHIDRA_HOME",t);self.assertNotIn("GHIDRA_HOME",self.m.start_command(self.root,False).read_text())

class CloudPlanTests(unittest.TestCase):
    ARGS=("example-project-1","a"*32,"b"*40)
    def test_plan(self):
        d=script("gcp-plan").plan(*self.ARGS);text="\n".join(d["create"]);self.assertIn("--max-run-duration=2h --instance-termination-action=DELETE",text)
        for bad in ("firewall","accelerator","windows","billing","quota","allow"):self.assertNotIn(bad,text)
        self.assertLess(d["cost"],0.25);self.assertEqual(len([x for x in d["create"] if " create " in x]),5);self.assertEqual(len(d["remove"]),5);self.assertTrue(all("--project=example-project-1" in x for k in ("create","remove","check") for x in d[k]))
    def test_refused(self):
        m=script("gcp-plan")
        for n,v in ((0,"x; rm"),(1,"x"),(2,"main"),(2,"b"*7)):
            a=list(self.ARGS);a[n]=v
            with self.assertRaises(ValueError):m.plan(*a)
        for kw in ({"machine":"a2-highgpu-1g"},{"hours":24},{"zone":"us-central1-a --x"},{"disk":5000}):
            with self.assertRaises(ValueError):m.plan(*self.ARGS,**kw)
    def test_scripts_only_print_or_are_valid(self):
        self.assertNotIn("subprocess",(HERE.parent/"scripts/gcp-plan.py").read_text())
        if os.name!="nt":subprocess.run(["bash","-n",str(HERE.parent/"scripts/gcp-startup.sh")],check=True)

if __name__=="__main__":unittest.main()
