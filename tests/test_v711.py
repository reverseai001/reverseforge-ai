"""Issue 76, second group: a stop that was asked for, runs and attempts, an unexpected end without an invented cause, and what a template says
about itself. Nothing here runs a program of somebody else."""
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import test_v27
import test_v370
import test_v400
import test_v430
from test_v27 import CAPS
from test_v450 import native
from reverseforge import artifacts,diagnostics as d,filecare,jobs,modcheck,modding,packages,releases,worker,workshop,projects

class Stops(test_v27.Jobs):
    """BUG-005 and UX-009"""
    def wait(self,f,most=20):
        end=time.monotonic()+most
        while not f():self.assertLess(time.monotonic(),end);time.sleep(.02)
    def test_a_stop_is_no_error(self):
        job=self.add("hang",n=1);told=[]
        with patch.object(worker.diagnostics,"log",lambda level,event,*a,**kw:told.append((level,event,kw.get("error")))):
            t=threading.Thread(target=self.work);t.start();self.wait(lambda:(jobs.folder(self.p,job)/"pids").exists());self.q.cancel(job);t.join(20)
        r=self.q.show(job);self.assertEqual((r["state"],r["error"]),("cancelled",None));self.assertEqual([(l,e) for l,ev,e in told if ev=="job.end"],[("INFO",None)])
        self.assertEqual([(e["event"],e["detail"]) for e in r["events"]][-2:],[("cancel requested","by the person"),("cancelled","by the person")]);self.assertEqual([x["error"] for x in self.q.ended(0) if x["job_id"]==job],[None])
    def test_a_stop_in_the_queue_and_one_of_an_older_engine(self):
        job=self.add(n=3);self.q.cancel(job);self.assertEqual(self.q.show(job)["events"][-1]["detail"],"by the person");self.edit("UPDATE jobs SET error='Cancelled' WHERE id=?",job);self.assertIsNone(self.q.show(job)["error"]);self.assertIsNone(self.q.list()[0]["error"])
    def test_a_real_failure_stays_one(self):
        job=self.add(n=3);c=self.q.claim("w","local",CAPS);self.q.fail(job,c["lease"],"Time limit of 60 seconds reached",again=False);r=self.q.show(job);self.assertEqual((r["state"],r["error"]),("failed","Time limit of 60 seconds reached"))
        self.q.retry(job);c=self.q.claim("w","local",CAPS);self.q.cancel(job);self.q.fail(job,c["lease"],"The disk is full",again=False);r=self.q.show(job);self.assertEqual((r["state"],r["error"],r["events"][-1]["detail"]),("cancelled",None,"The disk is full"))
    def test_runs_of_the_person_and_attempts_of_the_queue(self):
        job=self.add(n=3);c=self.q.claim("w","local",CAPS);self.assertEqual(c["run"],1);self.q.fail(job,c["lease"],"lost",again=True);c=self.q.claim("w","local",CAPS);self.q.cancel(job);self.q.fail(job,c["lease"],jobs.STOPPED,again=False)
        jobs.folder(self.p,job).mkdir(parents=True,exist_ok=True);(jobs.folder(self.p,job)/"checkpoint.json").write_text("{}");self.q.retry(job);c=self.q.claim("w","local",CAPS);self.assertEqual((c["run"],c["attempt"]),(2,1))
        r=self.q.show(job);self.assertEqual([(x["number"],[(a["number"],a["end"],a["resumed"]) for a in x["attempts"]]) for x in r["runs"]],[(1,[(1,"requeued",False),(2,"cancelled",False)]),(2,[(1,None,True)])]);self.assertEqual((r["run"],r["attempt"],self.q.list()[0]["run"]),(2,1,2))
    def test_the_log_says_which_run_it_was(self):
        job=self.add(n=2);self.work(max_jobs=1);head=(jobs.folder(self.p,job)/"log.txt").read_text().splitlines()[0];self.assertRegex(head,r"^--- run 1, attempt 1, local, \d{4}-\d\d-\d\dT[\d:]+Z$")

def event(n,at,*data,name=None):return f"<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System><EventID>{n}</EventID><TimeCreated SystemTime='{time.strftime('%Y-%m-%dT%H:%M:%S',time.gmtime(at))}.1234567Z'/></System><EventData>"+"".join(f"<Data{' Name=%r'%name if name else ''}>{x}</Data>" for x in data)+"</EventData></Event>"

class Ends(test_v430.Base):
    """INVEST-001"""
    def dead(self,events=None,boot=None):
        self.assertEqual(self.run_("d.begin('worker');d.log('INFO','hardware.sample');os._exit(7)")[0],7)
        with patch.object(d,"_told_by_system",(lambda a,b,pid:events(pid)) if events else lambda *a:None),patch.object(d,"_booted",lambda:boot):return d.notice()[0]
    def test_the_last_activity_is_not_the_cause(self):
        r=self.dead();self.assertEqual((r["why"],r["restarted"],r["system"],r["rows"][-1]["e"]),("unknown",False,None,"hardware.sample"));self.assertGreaterEqual(r["noticed"],r["last"]);self.assertIsInstance(r["pid"],int)
    def test_a_restart_and_events_beside_it_are_facts(self):
        r=self.dead(lambda pid:[{"at":time.time(),"id":6008,"what":"unexpected","same_process":False}],time.time()+5);self.assertEqual((r["why"],r["restarted"],len(r["system"])),("unknown",True,1))
    def test_a_failure_of_this_very_process_is_a_cause(self):
        self.assertEqual(self.dead(lambda pid:[{"at":time.time(),"id":1000,"what":"program","same_process":True}])["why"],"program_error")
    def test_the_events_of_windows_are_read_without_names(self):
        now=time.time();row=["x.exe"]*8
        def read(log,a,b):return event(1074,now-5,"C:\\x","PC\\Maria")+event(41,now-2) if log=="System" else event(1000,now-9,*row,hex(4242))+event(1000,now-8,*row,"1092")+event(1000,now-7,*row,hex(99))
        v=d._told_by_system(now-60,now,4242,read);self.assertEqual([(x["id"],x["same_process"]) for x in v],[(1000,True),(1000,True),(1074,False),(41,False)]);self.assertNotIn("Maria",json.dumps(v))
        def broken(*a):raise OSError("no")
        self.assertIsNone(d._told_by_system(0,now,1,broken));self.assertIsNone(d._told_by_system(0,now,1,lambda *a:"<cut"))
    def test_a_report_of_an_older_engine(self):
        r=self.dead();p=d.folder()/f"crash-{r['id']}.json";old={k:v for k,v in r.items() if k not in ("noticed","pid","restarted","system")};p.write_text(json.dumps({**old,"why":"computer_off"}));c=d.crashes()[0];self.assertEqual((c["why"],c["restarted"],c["noticed"]),("unknown",True,None));d.seen();self.assertTrue(d.crashes()[0]["seen"])
    @unittest.skipUnless(os.name=="nt","asks Windows")
    def test_windows_answers(self):
        self.assertIsInstance(d._told_by_system(time.time()-7*86400,time.time(),None),list)

class Templates(test_v27.Jobs):
    """BUG-007"""
    def test_every_template_brings_the_text_that_is_promised(self):
        for k in modding.SCAFFOLDS:
            with self.subTest(k):
                r=workshop.template(self.p,k,"meu_mod",authorized=True);text=(self.p/r["folder"]/"README.md").read_text(encoding="utf-8");self.assertTrue(text.startswith("# "));self.assertRegex(text.lower(),"apag|desfa|desinstal|remov|desativ")
                if k=="rules-demo":
                    for x in ("## Configurar","## Conferir","## Desfazer","não há o que compilar"):self.assertIn(x,text)
                    base,loose=workshop._base(self.p,[{"id":f["id"],"name":f["path"]} for f in r["files"]]);self.assertEqual((base["template"],loose),(k,[]))
    def test_the_command_in_the_text_is_right(self):
        r=workshop.template(self.p,"rules-demo","meu_mod",authorized=True);folder=self.p/r["folder"];line=next(x for x in (folder/"README.md").read_text(encoding="utf-8").splitlines() if "mod-demo" in x).split();self.assertEqual(line[0],"reverseforge")
        p=subprocess.run([sys.executable,"-m","reverseforge.cli",*line[1:]],cwd=folder,capture_output=True,text=True,env={**os.environ,"PYTHONPATH":str(HERE.parent)});self.assertEqual(json.loads(p.stdout)["score"],3*20+2*75+120)

class Packed(test_v370.Packages):
    """UX-020 and UX-011"""
    def test_the_kit_has_the_same_zip_and_all_its_texts(self):
        r=self.pack(content="report",language="pt-BR");n=r["name"];p=Path(r["place"]);plan=packages.export_plan(self.root,n,str(self.away))["kit"];a=packages.export(self.root,n,self.away,what="kit",authorized=True);b=packages.export(self.root,n,self.away,what="kit",authorized=True);self.assertEqual((plan["to"],a["files"],Path(b["path"]).name),(a["path"],len(plan["files"]),n+"-kit (2).zip"));self.assertEqual(Path(a["path"]).read_bytes(),Path(b["path"]).read_bytes())
        with zipfile.ZipFile(a["path"]) as z:
            self.assertIsNone(z.testzip());self.assertEqual({i.filename:i.file_size for i in z.infolist()},{f["name"]:f["size"] for f in plan["files"]});self.assertEqual(z.read(n+".zip"),(p/(n+".zip")).read_bytes());guide=z.read(packages.GUIDE).decode();rec=json.loads(z.read("release-receipt.json"))
            self.assertEqual(hashlib.sha256(z.read(n+".zip")).hexdigest(),rec["archive_sha256"]);out=self.base/"kit";z.extractall(out)
        for x in (rec["archive_sha256"],"Não há o que instalar","INSTALL_AND_RELEASE.md","release-receipt.json"):self.assertIn(x,guide)
        self.assertEqual(releases.verify(out)["status"],"integrity_passed");self.assertIn("## Como ler",(p/"INSTALL_AND_RELEASE.md").read_text(encoding="utf-8"));self.assertNotIn(str(self.base),guide)
        with zipfile.ZipFile(p/(n+".zip")) as z:self.assertNotIn("INSTALL_AND_RELEASE.md",z.namelist())
        self.assertEqual(packages.listing(self.root)["packages"][0]["exported"]["what"],"kit");(p/(n+".zip")).write_bytes(b"x")
        with self.assertRaisesRegex(ValueError,"damaged"):packages.export(self.root,n,self.away,what="kit",authorized=True)
        with self.assertRaises(ValueError):self.pack(content="x",version="9.9.9")
    def test_a_file_without_bytes_comes_last_with_its_reason(self):
        p=self.base/"nativo.exe";p.write_bytes(native(["Gold"]));f=artifacts.bring(self.root,p,authorized=True)["id"];j=self.queue("outline",[f]);self.work();g=next(g for g in packages.groups(self.root)["groups"] if g["jobs"]==[j]);self.assertEqual([(Path(x["path"]).name,x["use"],x["what"],x["empty"]) for x in g["files"]],[("outline-run.json","report","facts",None),("functions.jsonl","report","functions","no_classes")])
        run=Path(g["files"][0]["place"]);row={"size":0,"here":True,"path":"functions.jsonl","place":g["files"][1]["place"]}
        run.write_text(json.dumps({"classes":0,"unread":3}));self.assertIsNone(filecare.why_empty("outline",row));run.unlink();self.assertIsNone(filecare.why_empty("outline",row));self.assertIsNone(filecare.why_empty("source",row))
        run.with_name("ghidra-run.json").write_text(json.dumps({"status":"ok","functions_exported":0}));self.assertEqual(filecare.why_empty("decompile",row),"no_functions")

class Trials(test_v400.LookTests):
    """UX-013, UX-014 and UX-017"""
    def ask(self,m,files,**k):return self.call("mods."+m,project=self.p,files=files,**k)
    def raw(self,name,data):p=self.base/name;p.write_bytes(data);return self.call("files.import",project=self.p,path=str(p))["id"]
    def test_a_file_that_is_no_zip_is_named_with_what_is_proven(self):
        a,b=self.mods(a={"x.txt":"1"*400},b={"y.txt":"2"});good=(self.base/"a.zip").read_bytes();q=io.BytesIO()
        with zipfile.ZipFile(q,"w") as z:z.writestr("../x","1")
        crc=bytearray(good);i=crc.find(b"1"*400);crc[i]=50;locked=bytearray(good);locked[6]|=1;locked[locked.rfind(b"PK\x01\x02")+8]|=1
        for name,data,reason,extra in (("texto.zip",b"nothing",("not_zip"),None),("raro.zip",b"Rar!\x1a\x07\x00"+b"0"*40,"not_zip","RAR"),("vazio.zip",b"","empty",None),("cortado.zip",good[:-30],"cut",None),("sujo.zip",q.getvalue(),"unsafe",None),("crc.zip",bytes(crc),"damaged",None),("senha.zip",bytes(locked),"password",None)):
            with self.subTest(name):
                try:bad=self.raw(name,data)
                except ValueError:self.assertEqual(name,"vazio.zip");continue
                r=self.ask("compare",[a,b,bad]);self.assertEqual((r["status"],[(x["file"],x["name"],x["reason"],x["format"]) for x in r["invalid"]],r["order"]),("invalid",[(bad,name,reason,extra)],[]))
                self.assertRaisesRegex(ValueError,re.escape(f"{name} cannot be compared ({reason})"),self.ask,"rehearse",[a,bad]);self.assertNotIn("trial",r)
                if reason=="damaged":self.assertEqual(r["invalid"][0]["member"],"x.txt")
        self.assertEqual(self.call("mods.trials",project=self.p)["trials"],[]);self.assertEqual(self.ask("compare",[a,b])["status"],"clear")
    def test_no_compatibility_is_told_for_a_file_that_cannot_be_read(self):
        from reverseforge import compat
        i=self.raw("texto.zip",b"nothing");g=self.call("games.link",project=self.p,path=str(self.game));self.assertRaisesRegex(ValueError,r"texto\.zip cannot be compared \(not_zip\)",compat.check,self.root,g["id"],file=i)
    def test_what_was_tried_is_there_after_a_restart(self):
        a,b=self.mods(a={"x.txt":"1","a.txt":"a"},b={"x.txt":"2"});self.assertEqual(self.ask("compare",[a,b])["status"],"conflicts");self.assertRaisesRegex(ValueError,"Decide first",self.ask,"rehearse",[a,b]);w={"x.txt":a};r=self.ask("rehearse",[a,b],winners=w);self.ask("rehearse",[a,b],winners=w)
        self.assertTrue(r["cleaned"]);self.assertEqual(r["receipt"]["before"],r["receipt"]["after"]);self.assertNotEqual(r["receipt"]["before"],r["receipt"]["installed"])
        modcheck._seen.clear();t=modcheck.trials(self.root)["trials"];self.assertEqual([(x["kind"],x["status"],len(x["times"]),x["state"]) for x in t if x["kind"]=="rehearse"],[("rehearse","passed",2,"current")])
        x=next(x for x in t if x["kind"]=="rehearse");self.assertEqual((x["id"],[c["name"] for c in x["choices"]],[o["name"] for o in x["order"]],x["receipt"],[s["action"] for s in x["steps"]]),(r["trial"],["a.zip"],["b.zip","a.zip"],r["receipt"],["install","install","uninstall","uninstall"]));self.assertEqual(x["mods"][0]["sha256"],hashlib.sha256((self.base/"a.zip").read_bytes()).hexdigest())
    def test_other_choices_and_other_files_are_told(self):
        a,b=self.mods(a={"x.txt":"1"},b={"x.txt":"2"});clock=iter(range(1000,1100))
        with patch.object(modcheck.time,"time",lambda:next(clock)):r=self.ask("rehearse",[a,b],winners={"x.txt":a});self.ask("rehearse",[a,b],winners={"x.txt":b})
        look=lambda:{x["id"]:(x["state"],x["other_choices"]) for x in self.call("mods.trials",project=self.p)["trials"]};self.assertEqual(look()[r["trial"]],("current",True));self.assertEqual(sorted(look().values()),[("current",False),("current",True)])
        p=self.root/"inputs/a.zip";old=p.read_bytes();p.write_bytes(old+b"x");self.assertEqual(look()[r["trial"]][0],"changed");p.unlink();self.assertEqual(look()[r["trial"]][0],"missing");p.write_bytes(old);self.assertEqual(look()[r["trial"]][0],"current")
    def test_a_copy_of_the_record_has_no_place_of_this_computer(self):
        a,b=self.mods(a={"x.txt":"1"},b={"y.txt":"2"});r=self.ask("rehearse",[a,b]);out=self.base/"copias";out.mkdir();ask=lambda f=out:self.call("mods.trial-export",project=self.p,trial=r["trial"],folder=str(f));one,two=ask(),ask();self.assertNotEqual(one["path"],two["path"]);self.assertTrue(two["path"].endswith(" (2).json"))
        text=Path(one["path"]).read_text(encoding="utf-8");self.assertNotIn(self.base.name,text);self.assertEqual(json.loads(text)["receipt"],r["receipt"]);self.assertIn("Not that these mods work",text);self.assertRaises(ValueError,ask,self.base/"nowhere")
    def test_a_damaged_record_and_a_full_disk(self):
        a,b=self.mods(a={"x.txt":"1"},b={"y.txt":"2"});r=self.ask("compare",[a,b]);(self.root/modcheck.FOLDER/(r["trial"]+".json")).write_text("{");x=self.call("mods.trials",project=self.p);self.assertEqual((x["trials"],x["problems"]),([],1))
        with patch.object(modcheck.stores,"_write",side_effect=OSError("full")):r=self.ask("compare",[a,b]);self.assertEqual((r["status"],r["trial"]),("clear",None))

if __name__=="__main__":unittest.main()
