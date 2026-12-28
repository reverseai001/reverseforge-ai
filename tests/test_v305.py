"""v3.0.5: nothing leaves a computer without a choice, nothing is removed by itself."""
import contextlib
import io
import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import artifacts,cache,cli,drive,flow,jobs,policy,projects,shared,stores
from test_v282 import Shared
quiet=lambda _:None

class Store(Shared):
    def ask(self,n=2,**kw):return flow.start(self.p,"fake",[self.a],params={"what":"steps","n":n},authorized=True,**kw)
    def here(self,**kw):return flow.here(self.p,authorized=True,keep_free=0,log=quiet,**kw)
    def old(self,**kw):stores._write(self.p,self.p/policy.SETTINGS,{"schema_version":1,"project_id":projects.status(self.p)["project_id"],"mode":"local","store":None,"cache_bytes":10**9,"share_private":False,**kw})
    def done(self,n=2):job=self.ask(n)["job_id"];self.here();return job
    def tree(self):return sorted(p.relative_to(self.p).as_posix() for top in ("inputs","runs") for p in (self.p/top).rglob("*") if p.is_file())
    def cli(self,*a):
        o=io.StringIO()
        with contextlib.redirect_stdout(o),contextlib.redirect_stderr(io.StringIO()):code=cli.main([str(x) for x in a])
        return code,json.loads(o.getvalue())

class PolicyTests(Store):
    def test_a_new_project_is_local_only(self):
        p=self.root/"new";projects.init(p,"new","New",authorized=True);s=flow.settings(p);self.assertEqual((s["mode"],s["storage"],s["store"],s["share_private"]),("local","local-only",None,False));self.assertIsNone(policy.notice(p))
    def test_local_only_makes_no_request_at_all(self):
        flow.configure(self.p,storage="local-only")
        with patch.object(drive.Session,"raw",side_effect=AssertionError("network")),patch.object(drive,"Session",side_effect=AssertionError("network")):
            job=self.ask()["job_id"];self.assertEqual(self.here()["jobs"],[{"job_id":job,"state":"done"}]);self.assertIsNone(flow.overview(self.p,online=True)["shared"]);self.assertEqual(flow.keep(self.p,authorized=True,log=quiet)["sent"],[])
            for name,call in {"plan":lambda:artifacts.plan(self.p,"gdrive:",[self.a],authorized=True),"fetch":lambda:artifacts.fetch(self.p,"gdrive:",self.a,authorized=True),"clean":lambda:cache.preview(self.p,"gdrive:",max_bytes=0,authorized=True),"queue":lambda:shared.SharedQueue(self.p),"collect":lambda:flow.collect(self.p,authorized=True,log=quiet)}.items():
                with self.subTest(name),self.assertRaisesRegex(ValueError,"local-only"):call()
            for bad in ({"mode":"cloud"},{"mode":"hybrid"},{"store":"gdrive:"}):
                with self.subTest(bad),self.assertRaisesRegex(ValueError,"local-only"):flow.configure(self.p,**bad)
    def test_a_plan_from_before_does_not_get_around_the_policy(self):
        b=self.item("inputs/b.bin",b"B"*9);plan=artifacts.plan(self.p,"gdrive:",[b],authorized=True);self.assertEqual(plan["private_files"],1);self.ok=self.item(self.res(),b"R"*9,"derived");self.store(self.ok);v=cache.preview(self.p,"gdrive:",max_bytes=0,authorized=True);flow.configure(self.p,storage="local-only");n=len(self.g.files)
        with self.assertRaisesRegex(ValueError,"local-only"):artifacts.run(self.p,plan["plan"],authorized=True)
        with self.assertRaisesRegex(ValueError,"local-only"):cache.apply(self.p,v["approve"],authorized=True)
        self.assertEqual(len(self.g.files),n);self.assertTrue((self.p/self.res()).is_file())
    def res(self,n=0):return f"runs/jobs/J-{n:024x}/out/r.bin"
    def test_going_back_to_local_keeps_everything(self):
        flow.configure(self.p,mode="hybrid",share_private=True);before=self.tree(),len(self.g.files);s=flow.configure(self.p,storage="local-only");self.assertEqual((s["mode"],s["store"],s["share_private"]),("local",None,False));self.assertEqual((self.tree(),len(self.g.files)),before)
    def test_older_settings_start_local(self):
        reg=(self.p/artifacts.REGISTER).read_bytes()
        for was in ({"mode":"hybrid","store":"gdrive:","share_private":True},{"mode":"cloud","store":"gdrive:"},{"store":"gdrive:","cache_bytes":0}):
            with self.subTest(was),patch.object(drive.Session,"raw",side_effect=AssertionError("network")):
                self.old(**was);s=flow.settings(self.p);self.assertEqual((s["mode"],s["storage"],s["store"],s["share_private"]),("local","local-only",None,False));self.assertEqual(flow.overview(self.p,online=True)["notice"]["before"]["store"],"gdrive:")
        self.assertEqual((self.p/artifacts.REGISTER).read_bytes(),reg);d=self.root/"disk";d.mkdir();self.old(store=str(d));self.assertEqual(flow.settings(self.p)["store"],str(d));self.old();self.assertIsNone(policy.notice(self.p))
        self.old(mode="hybrid",store="gdrive:");s=flow.configure(self.p,storage="manual",mode="hybrid");self.assertEqual((s["mode"],s["store"]),("hybrid","gdrive:"));self.assertIsNone(policy.notice(self.p))
        for bad in ({"schema_version":True},{"schema_version":3},{"extra":1}):
            self.old(**bad)
            with self.subTest(bad),self.assertRaises(ValueError):flow.settings(self.p)
    def test_a_rebuilt_project_may_read_from_drive(self):self.assertEqual(flow.settings(self.away())["storage"],"manual")

class ConsentTests(Store):
    def test_a_job_shows_its_files_before_they_leave(self):
        b=self.item("inputs/b.bin",b"B"*50);flow.configure(self.p,mode="hybrid",share_private=True);go=lambda ids,**kw:flow.start(self.p,"fake",ids,params={"what":"steps","n":1},authorized=True,**kw)
        with patch.object(drive.Session,"raw",side_effect=AssertionError("network")):r=go([self.a,b])
        self.assertEqual(r["status"],"needs_approval");u=r["upload"];self.assertEqual((u["bytes"],u["private"],[(f["path"],f["stored"]) for f in u["files"]]),(50,2,[("inputs/a.bin",True),("inputs/b.bin",False)]));self.assertEqual(self.q.list(),[])
        for other in (lambda:go([b],approve=r["approve"]),lambda:go([self.a,b],approve="0"*12)):
            with self.assertRaisesRegex(ValueError,"approval"):other()
        self.assertEqual(self.q.list(),[]);self.assertEqual(go([self.a,b],approve=r["approve"])["status"],"queued");self.assertEqual(len(self.q.list()),1)
    def test_private_files_need_both_choices(self):flow.configure(self.p,mode="hybrid");self.assertEqual(self.ask()["queue"],"local")
    def test_results_are_sent_only_after_approval(self):
        job=self.done();n=len(self.files("object"));flow.configure(self.p,store="gdrive:")
        with patch.object(drive.Session,"raw",side_effect=AssertionError("network")):r=flow.send(self.p,authorized=True,log=quiet)
        self.assertEqual((r["status"],r["results"],len(r["files"])),("needs_approval",[job],2));self.assertEqual(len(self.files("object")),n);more=self.done(4)
        with self.assertRaisesRegex(ValueError,"changed"):flow.send(self.p,authorized=True,approve=r["approve"],log=quiet)
        self.assertEqual(len(self.files("object")),n);r=flow.send(self.p,authorized=True,log=quiet);before=self.tree();self.assertEqual(sorted(flow.send(self.p,authorized=True,approve=r["approve"],log=quiet)["sent"]),sorted([job,more]));self.assertEqual(self.tree(),before);self.assertEqual(flow.send(self.p,authorized=True,log=quiet)["status"],"nothing_to_send")
    def test_manual_never_sends_by_itself(self):flow.configure(self.p,store="gdrive:");n=len(self.g.files);self.done();self.assertEqual(len(self.g.files),n)
    def test_sync_copies_and_keeps(self):
        flow.configure(self.p,storage="sync-keep-local");job=self.done();here=[x for x in self.tree() if job in x];self.assertEqual(len(here),3);have=self.queue().store
        for r in artifacts._load(self.p)["items"]:self.assertTrue(have.has(r["sha256"],r["size"]))
        d=self.root/"disk";d.mkdir();flow.configure(self.p,store=str(d));job=self.done(5);self.assertTrue((d/"manifest.json").is_file());self.assertEqual(len([x for x in self.tree() if job in x]),6)

class RetentionTests(Store):
    def setUp(self):super().setUp();flow.configure(self.p,storage="sync-keep-local")
    def look(self,n=0):return cache.preview(self.p,"gdrive:",max_bytes=n,authorized=True)
    def test_a_full_budget_pauses_and_removes_nothing(self):
        self.done();before=self.tree();limit=flow.disk(self.p)["used"];flow.configure(self.p,cache_bytes=limit-1);job=self.ask(4)["job_id"];r=self.here();self.assertEqual((r["status"],r["ended"],r["jobs"]),("paused","paused",[]));self.assertIn("Nothing was removed",r["reason"]);self.assertEqual(self.tree(),before);self.assertEqual(jobs.Queue(self.p).show(job)["state"],"queued")
        flow.configure(self.p,cache_bytes=limit);self.assertEqual(self.here()["jobs"],[{"job_id":job,"state":"done"}])
    def test_the_budget_stops_between_jobs(self):
        flow.configure(self.p,cache_bytes=1);a=self.ask(2)["job_id"];self.ask(3);r=self.here(idle_seconds=60);self.assertEqual((r["status"],[x["job_id"] for x in r["jobs"]]),("paused",[a]))
    def test_an_approval_is_for_one_list_and_one_time(self):
        a=self.done();v=self.look();self.assertEqual(v["status"],"needs_approval");self.assertTrue(all((self.p/x["path"]).is_file() for x in v["would_remove"]));b=self.done(4);r=cache.apply(self.p,v["approve"],authorized=True);self.assertEqual({x["path"].split("/")[2] for x in r["removed"]},{a});self.assertEqual(len(list((self.p/"runs/jobs"/b/"out").iterdir())),4);flow.restore(self.p,a,authorized=True)
        for bad in (v["approve"],"0"*12,"../x",None):
            with self.subTest(bad),self.assertRaises(ValueError):cache.apply(self.p,bad,authorized=True)
        v=self.look();real=time.time
        with patch.object(cache.time,"time",lambda:real()+90000),self.assertRaisesRegex(ValueError,"too old"):cache.apply(self.p,v["approve"],authorized=True)
        self.assertEqual(len(list((self.p/"runs/jobs"/a/"out").iterdir())),2)
    def test_files_that_changed_after_the_preview_stay(self):
        job=self.done();v=self.look();x,y=(self.p/f["path"] for f in v["would_remove"][:2]);os.utime(x);x.write_bytes(b"Z"*x.stat().st_size)
        for f in self.files("object"):
            if f["name"]==next(r["sha256"] for r in artifacts._load(self.p)["items"] if r["id"]==v["would_remove"][1]["id"]):f["trashed"]=True
        r=cache.apply(self.p,v["approve"],authorized=True);self.assertEqual((r["status"],r["removed"]),("incomplete",[]));self.assertEqual([k["reason"] for k in r["kept"]],["it differs from the register","the store has no intact copy"]);self.assertTrue(x.is_file() and y.is_file() and job)
    def test_pinned_and_dated_files_stay(self):
        a=self.done();b=self.done(4);c=self.done(6);cache.pin(self.p,a,authorized=True);i=next(r for r in artifacts._load(self.p)["items"] if b in r["path"] and "/out/" in r["path"]);cache.pin(self.p,i["id"],authorized=True);v=self.look();self.assertNotIn(a,str(v["would_remove"]));self.assertNotIn(i["path"],[x["path"] for x in v["would_remove"]]);self.assertEqual({k["reason"] for k in v["kept"]},{"it is pinned"});self.assertEqual({x["path"].split("/")[2] for x in v["would_remove"]},{c})
        cache.pin(self.p,i["id"],authorized=True,off=True);r=cache.apply(self.p,v["approve"],authorized=True);self.assertTrue((self.p/i["path"]).is_file());self.assertEqual(r["status"],"ok");cache.pin(self.p,a,authorized=True,off=True);v=self.look();cache.pin(self.p,a,authorized=True);self.assertEqual(cache.apply(self.p,v["approve"],authorized=True)["removed"],[x for x in [{k:w[k] for k in ("id","path","size")} for w in v["would_remove"]] if b in x["path"]]);self.assertEqual(len(list((self.p/"runs/jobs"/a/"out").iterdir())),2)
        with self.assertRaises(ValueError):cache.pin(self.p,"A-"+"0"*16,authorized=True)
        with self.assertRaises(ValueError):cache.pin(self.p,"../x",authorized=True)
        reg=artifacts._load(self.p);[r.update(keep_until="2999-01-01") for r in reg["items"]];stores._write(self.p,self.p/artifacts.REGISTER,reg);cache.pin(self.p,a,authorized=True,off=True);v=self.look();self.assertEqual(v["would_remove"],[]);self.assertIn("2999",v["kept"][0]["reason"])
    def test_drive_keeps_everything(self):
        # Whatever a project does, no request removes a file or puts one into the trash.
        real=drive.Session.raw;seen=[]
        def raw(s,method,url,*a,**kw):seen.append((method,str(kw.get("body") or "")));return real(s,method,url,*a,**kw)
        with patch.object(drive.Session,"raw",raw):
            self.done();v=self.look();cache.apply(self.p,v["approve"],authorized=True);flow.configure(self.p,mode="hybrid",share_private=True);r=self.ask(5);self.ask(5,approve=r["approve"]);self.here();flow.collect(self.p,authorized=True,log=quiet);flow.configure(self.p,storage="local-only")
        self.assertGreater(len(seen),20);self.assertEqual([x for x in seen if x[0]=="DELETE" or "trashed" in x[1]],[])
    def test_commands(self):
        job=self.done();run=self.cli;self.assertEqual(run("project-mode",self.p)[1]["storage"],"sync-keep-local");code,v=run("cache-clean",self.p,"gdrive:","--max-bytes","0","--authorized");self.assertEqual((code,v["status"]),(0,"needs_approval"));self.assertEqual(run("artifact-pin",self.p,job,"--authorized")[1],{"pinned":[job]});code,r=run("cache-clean",self.p,"--approve",v["approve"],"--authorized");self.assertEqual((code,r["removed"]),(1,[]))
        self.assertEqual(run("project-mode",self.p,"--storage","manual","--mode","hybrid","--share-private")[1]["mode"],"hybrid");a=("job-start",self.p,"inspect","--id",self.a,"--authorized");code,r=run(*a);self.assertEqual((code,r["status"]),(0,"needs_approval"));self.assertEqual(run(*a,"--approve",r["approve"])[1]["queue"],"shared");self.done(3);self.assertEqual(run("results-save",self.p,"--authorized")[1]["status"],"needs_approval")

if __name__=="__main__":unittest.main()
