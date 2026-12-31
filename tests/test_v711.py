"""Issue 76, second group: a stop that was asked for, runs and attempts, an unexpected end without an invented cause, and what a template says
about itself. Nothing here runs a program of somebody else."""
import hashlib
import io
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import test_v27
import test_v360
import test_v370
import test_v400
import test_v430
import test_v450
import msi_maker
from test_v27 import CAPS
from test_v450 import native
from reverseforge import analysis,artifacts,diagnostics as d,explore,filecare,guide,inside,jobs,modcheck,modding,msi,packages,releases,texture_names,worker,workshop
from reverseforge.identify import identify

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

class Formats(unittest.TestCase):
    """UX-001, UX-008, UX-016 and FEAT-001"""
    def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.at=Path(t.name).resolve()
    def put(self,name,raw):p=self.at/name;p.write_bytes(raw);return p
    def zip(self,name,files):
        with zipfile.ZipFile(self.at/name,"w") as z:
            for k,v in files.items():z.writestr(k,v)
        return self.at/name
    elf=staticmethod(lambda n:b"\x7fELF"+bytes([2,1,1])+bytes(9)+struct.pack("<HH",3,n)+bytes(44))
    def test_an_apk_has_no_single_processor(self):
        base={"AndroidManifest.xml":"x","classes.dex":"x"};a=identify(self.zip("um.apk",{**base,"lib/arm64-v8a/liba.so":self.elf(183),"lib/arm64-v8a/libb.so":self.elf(183)}));self.assertEqual((a["architecture"],a["abis"]),("unknown",[{"abi":"arm64-v8a","libraries":2,"machine":"AArch64","agrees":True}]))
        b=identify(self.zip("dois.apk",{**base,"lib/arm64-v8a/liba.so":self.elf(183),"lib/armeabi-v7a/liba.so":self.elf(40),"lib/x86_64/liba.so":self.elf(183),"lib/x86/liba.so":"text"}));self.assertEqual((b["architecture"],[(x["abi"],x["agrees"]) for x in b["abis"]]),("unknown",[("arm64-v8a",True),("armeabi-v7a",True),("x86",None),("x86_64",False)]))
        self.assertEqual(identify(self.zip("java.apk",base))["abis"],[]);self.assertNotIn("abis",identify(self.zip("x.zip",{"lib/x86/a.so":"x"})))
    def test_a_library_is_told_by_its_header(self):
        raw=bytearray(native());exe=identify(self.put("nome.dll",bytes(raw)));struct.pack_into("<H",raw,150,0x2022);dll=identify(self.put("nome.exe",bytes(raw)));self.assertEqual((exe["library"],dll["library"]),(False,True));self.assertIn("biblioteca do Windows (DLL)",explore._what(dll));self.assertIn("É um programa de Windows (PE)",explore._what(exe))
    def test_three_entries_are_listed_and_nothing_is_claimed(self):
        p=self.zip("tres.zip",{"Data/a.txt":"um","b.exe":"dois","./c\\d.txt":"tres"});r=inside.look(p);self.assertEqual((r["count"],r["bytes"],[(f["path"],f["size"],f["sha256"],f["note"]) for f in r["files"]]),(3,10,[(n,len(t),hashlib.sha256(t.encode()).hexdigest(),None) for n,t in (("Data/a.txt","um"),("b.exe","dois"),("c/d.txt","tres"))]))
        for x in ("architecture","kinds","managed"):self.assertNotIn(x,json.dumps(r))
        d=analysis.analyze(p,self.at/"out",authorized=True);self.assertEqual(d["inventory"]["count"],3);self.assertNotIn("Manual",d["next_step"])
    def test_limits_and_odd_entries(self):
        p=self.zip("x.zip",{"../fora.txt":"1","A.txt":"1","a.txt":"2","grande":"x"*50});r=inside.look(p);self.assertEqual([(f["path"],f["note"]) for f in r["files"]],[("fora.txt","outside"),("A.txt","repeated"),("a.txt","repeated"),("grande",None)])
        with patch.object(inside,"MOST_ONE",10),patch.object(inside,"MOST_LISTED",4):r=inside.look(p);self.assertEqual((r["files"][3]["sha256"],r["files"][3]["note"],r["without_hash"]),(None,"large",{"large":1}))
        with patch.object(inside,"MOST_LISTED",2):r=inside.look(p);self.assertEqual((len(r["files"]),r["count"]),(2,4))
        with self.assertRaises(ValueError):inside.look(self.put("x.txt",b"x"))
        self.assertEqual(inside.look(self.put("vazio.zip",b"PK\5\6"+bytes(18)))["count"],0)
    def test_an_installer_is_read_and_stays_as_it_is(self):
        for wide in (False,True):
            with self.subTest(wide):
                raw=msi_maker.installer(wide=wide);p=self.put("setup.bin",raw);self.assertEqual(identify(p)["format"],"MSI");r=msi.read(p,authorized=True);self.assertEqual(p.read_bytes(),raw)
                self.assertEqual({x["name"]:x["value"] for x in r["properties"]}["ProductName"],"Programa de teste ção");self.assertEqual(r["processor"],"x64");self.assertEqual(r["unread"],[]);self.assertEqual([(f["path"],f["size"],f["version"]) for f in r["files"]],[("[ProgramFilesFolder]/Programa de teste/teste.exe",70000,"1.2.3.0"),("[ProgramFilesFolder]/Programa de teste/dados/info.txt",12,None)])
                self.assertEqual([(a["name"],a["kind"],a["later"],a["as_system"],a["sequence"]) for a in r["actions"]],[("Preparar","dll",False,False,100),("Apagar","exe",True,True,200),("Pasta","property",False,False,None)]);self.assertEqual([(c["name"],c["condition"]) for c in r["components"]],[("Main",None),("Data","VersionNT>=600")])
                self.assertEqual((r["counts"]["files"],r["counts"]["actions"],r["cabinets"]),(2,3,[{"name":"#dados.cab","inside":True}]))
    def test_what_is_no_installer(self):
        other=self.put("a.doc",msi_maker.compound({"WordDocument":b"x"*5000}));self.assertEqual(identify(other)["format"],"CFB");self.assertRaisesRegex(ValueError,"no installer",msi.read,other,authorized=True)
        patch_=self.put("a.msp",msi_maker.compound({"x":b"y"},bytes.fromhex("86100c0000000000c000000000000046")));self.assertEqual(identify(patch_)["format"],"MSP");self.assertRaises(ValueError,msi.read,patch_,authorized=True);self.assertRaises(ValueError,msi.read,other,authorized=False)
    def test_damaged_installers_never_hang_or_crash(self):
        import random
        raw=msi_maker.installer();r=random.Random(711);told=0
        for n in range(300):
            b=bytearray(raw)
            if n%3==0:b=b[:r.randrange(8,len(b))]
            for _ in range(r.randrange(1,12)):b[r.randrange(8,len(b))]=r.randrange(256)
            p=self.put("d.msi",bytes(b));f=identify(p)
            try:msi.read(p,authorized=True);told+=1
            except ValueError:pass
            self.assertIn(f["format"],("MSI","MSP","MST","CFB","unknown"))
        self.assertGreater(told,0)
        loop=bytearray(raw);fat=struct.unpack_from("<I",raw,76)[0];d=struct.unpack_from("<I",raw,48)[0];struct.pack_into("<I",loop,512*(fat+1)+4*d,d);p=self.put("l.msi",bytes(loop));self.assertRaises(ValueError,msi.read,p,authorized=True);self.assertEqual((identify(p)["format"],"structure" in identify(p)["warning"]),("unknown",True))
    @unittest.skipUnless(os.name=="nt","Windows writes the installer")
    def test_an_installer_written_by_windows(self):
        import ctypes
        from ctypes import wintypes as w
        m=ctypes.WinDLL("msi");H=ctypes.c_ulong;p=self.at/"real.msi";db=H();ok=lambda x:self.assertEqual(x,0)
        for f,a in (("MsiOpenDatabaseW",[w.LPCWSTR,ctypes.c_void_p,ctypes.POINTER(H)]),("MsiDatabaseOpenViewW",[H,w.LPCWSTR,ctypes.POINTER(H)]),("MsiViewExecute",[H,H]),("MsiCloseHandle",[H]),("MsiDatabaseCommit",[H])):getattr(m,f).argtypes=a
        ok(m.MsiOpenDatabaseW(str(p),3,ctypes.byref(db)))
        def sql(t):v=H();ok(m.MsiDatabaseOpenViewW(db,t,ctypes.byref(v)));ok(m.MsiViewExecute(v,0));m.MsiCloseHandle(v)
        for t in ("CREATE TABLE `Property` (`Property` CHAR(72) NOT NULL, `Value` CHAR(0) NOT NULL LOCALIZABLE PRIMARY KEY `Property`)","CREATE TABLE `Directory` (`Directory` CHAR(72) NOT NULL, `Directory_Parent` CHAR(72), `DefaultDir` CHAR(255) NOT NULL LOCALIZABLE PRIMARY KEY `Directory`)","CREATE TABLE `Component` (`Component` CHAR(72) NOT NULL, `ComponentId` CHAR(38), `Directory_` CHAR(72) NOT NULL, `Attributes` SHORT NOT NULL, `Condition` CHAR(255), `KeyPath` CHAR(72) PRIMARY KEY `Component`)",
            "CREATE TABLE `File` (`File` CHAR(72) NOT NULL, `Component_` CHAR(72) NOT NULL, `FileName` CHAR(255) NOT NULL LOCALIZABLE, `FileSize` LONG NOT NULL, `Version` CHAR(72), `Language` CHAR(20), `Attributes` SHORT, `Sequence` SHORT NOT NULL PRIMARY KEY `File`)","CREATE TABLE `CustomAction` (`Action` CHAR(72) NOT NULL, `Type` SHORT NOT NULL, `Source` CHAR(72), `Target` CHAR(255) PRIMARY KEY `Action`)",
            "INSERT INTO `Property` (`Property`,`Value`) VALUES ('ProductName','Real')","INSERT INTO `Directory` (`Directory`,`DefaultDir`) VALUES ('TARGETDIR','SourceDir')","INSERT INTO `Directory` (`Directory`,`Directory_Parent`,`DefaultDir`) VALUES ('APP','TARGETDIR','APP~1|Meu app')","INSERT INTO `Component` (`Component`,`Directory_`,`Attributes`) VALUES ('C','APP',0)",
            "INSERT INTO `File` (`File`,`Component_`,`FileName`,`FileSize`,`Sequence`) VALUES ('f','C','A.EXE|app.exe',123456,1)","INSERT INTO `CustomAction` (`Action`,`Type`,`Source`,`Target`) VALUES ('Nunca',34,'APP','cmd.exe')"):sql(t)
        ok(m.MsiDatabaseCommit(db));m.MsiCloseHandle(db);r=msi.read(p,authorized=True);self.assertEqual(([x["value"] for x in r["properties"]],r["files"][0]["path"],r["files"][0]["size"],r["actions"][0]["kind"],r["unread"]),(["Real"],"[TARGETDIR]/Meu app/app.exe",123456,"exe",[]))
    def test_a_copy_of_the_list(self):
        p=self.put("Setup de teste.msi",msi_maker.installer());out=self.at/"fora";out.mkdir();a=inside.export(p,out,authorized=True);b=inside.export(p,out,authorized=True);self.assertNotEqual(a["path"],b["path"]);t=Path(a["path"]).read_text(encoding="utf-8");self.assertNotIn(str(self.at),t);self.assertEqual(json.loads(t)["input"]["format"],"MSI")
    def test_where_a_file_came_from_is_told_in_portuguese(self):
        for a,b in (("Chosen by the user: x.dll","Escolhido por você: x.dll"),("Downloaded from https://x","Baixado de https://x"),("written by Claude Code in conversation C-1","Escrito por Claude Code em uma conversa"),("Data/a.dll inside x.zip","Data/a.dll, de dentro de x.zip"),("algo novo","algo novo")):self.assertEqual(guide.origin(a),b)

class Asked(test_v450.Index):
    """What the page says about a package and about imports"""
    def look(self,file,goal="understand"):return self.ok("guide.look",project=self.pid,file=file,goal=goal)
    def test_a_package_leads_to_its_list(self):
        q=io.BytesIO()
        with zipfile.ZipFile(q,"w") as z:z.writestr("a.txt","1")
        for name,raw,say in (("x.zip",q.getvalue(),"pacote compactado"),("s.msi",msi_maker.installer(),"instalador do Windows (MSI)")):
            f=self.file(self.pid,name,raw);r=self.look(f);self.assertIn(say,r["found"][0]["text"]);self.assertEqual((r["next"]["do"],r["steps"]),("inside",[]));self.assertIn(self.ok("files.inside",project=self.pid,file=f)["kind"],("zip","msi"));t=guide.text(self.p,f);self.assertIn("não se aplica a um",t);self.assertIn("Origem informada: Escolhido por você",t)
            j=self.job("inspect",f);shown=self.ok("jobs.show",project=self.pid,job=j)["reports"][0];self.assertIn("files",shown["inside"]);self.assertIn("list of what is inside",shown["next"])
    def test_what_is_only_imported_is_a_guess(self):
        self.job("outline",self.exe);x=next(x for x in self.look(self.exe)["means"] if x.get("theme")=="graphics");self.assertEqual(x["certainty"],"hypothesis");self.assertTrue(x["text"].startswith("Talvez: "));self.assertIn("importar não prova usar",x["text"])

class Kinds(unittest.TestCase):
    """UX-005"""
    def test_names(self):
        for name,kind,role,why in (("wood_albedo.png","color","color","name"),("wood_normal.dds","normal","normal","name"),("Wood_Roughness.png","data","roughness","name"),("wood-metallic.tga","data","metallic","name"),("wood_n.png","normal","normal","name"),("WoodBaseColor.png","color","color","name"),("wood_AO.png","data","ao","name"),("wood_ORM.png","data","packed","name"),
            ("metal_albedo.png","color","color","last"),("metal_plate_normal.png","normal","normal","last"),("rough_metal.png","data","metallic","last"),("normal_metal_plate.png",None,None,"several"),("tijolo_parede.png",None,None,"nothing"),("n_wood.png",None,None,"nothing"),("001.png",None,None,"nothing"),("abnormal.png",None,None,"nothing")):
            with self.subTest(name):r=texture_names.by_name(name);self.assertEqual((r["class"],r["role"],r["why"]),(kind,role,why))
    def test_without_pixels_nothing_is_sure(self):
        self.assertEqual(texture_names.guess(Path("x_normal.png"),look=False)["trust"],"likely");self.assertEqual(texture_names.guess(Path("x.png"),look=False)["trust"],"unknown")
    @unittest.skipUnless(test_v360.PICTURES,"needs Pillow and NumPy")
    def test_the_picture_can_say_no(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as t:
            at=Path(t)
            def put(name,color):Image.new("RGB",(16,16),color).save(at/name);return texture_names.guess(at/name)
            self.assertEqual((lambda r:(r["class"],r["trust"]))(put("a_normal.png",(128,128,255))),("normal","sure"));self.assertEqual((lambda r:(r["class"],r["why"]))(put("b_normal.png",(200,30,30))),(None,"no_vectors"));self.assertEqual((lambda r:(r["class"],r["why"]))(put("c_albedo.png",(128,128,255))),(None,"looks_normal"));self.assertEqual(put("d_albedo.png",(120,90,60))["class"],"color");(at/"e_albedo.png").write_bytes(b"x");self.assertEqual(texture_names.guess(at/"e_albedo.png")["class"],"color")

if __name__=="__main__":unittest.main()
