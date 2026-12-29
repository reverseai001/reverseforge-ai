"""4.7: the whole project in a second place, and back. The place is a folder, or the stand-in for Google of test_v28."""
import contextlib
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v28
from reverseforge import artifacts,backup,jobs,policy,projects,stores,studio
from reverseforge.largefiles import MIB,stream_hash

def tree(root):
    """Every file that belongs to a version, with its SHA-256."""
    files,_=backup._names(root);return {f[0]:stream_hash(root/f[0])["sha256"] for f in files if f[0]!=backup.QUEUE}

class Base(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.base=Path(t.name).resolve();self.root=self.base/"p";projects.init(self.root,"demo","Demo",authorized=True)
        e=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"home")});e.start();self.addCleanup(e.stop);self.place=self.base/"disk";self.place.mkdir()
        self.s=studio.Service(studio.Register(self.base/"home"));self.addCleanup(self.s.close);self.pid=self.s.projects.add(self.root);self.fill()
    def fill(self):
        for name,data in {"inputs/ação/leia-me.txt":"Olá".encode(),"inputs/big.bin":os.urandom(3*MIB),"runs/agents/T/mod.cs":b"class A{}","private/agents/notes.json":b"{}","runs/jobs/J-1/out/node_modules/a.js":b"kept","docs/plan.md":b"# plan"}.items():
            p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);os.utime(p,(1_700_000_000,)*2)
        artifacts.add(self.root,"inputs/big.bin",authorized=True,origin="test")
    def call(self,method,**p):r=studio.answer(self.s,json.dumps({"id":1,"method":method,"params":{**p,"confirmed":True} if studio.METHODS[method].changes else p}));return r.get("result") or r["error"]
    def end(self):self.s.backups.thread.join(60);self.assertFalse(self.s.backups.busy());return self.call("backup.now")
    def save(self,**kw):return backup.save(self.root,str(kw.pop("place",self.place)),authorized=True,**kw)
    def back(self,name="copy",place=None,**kw):w=backup.places(str(place or self.place));self.assertEqual(len(w),1);return backup.restore(w[0],str(self.base/name),authorized=True,**kw)
    def objects(self):return {p for p in self.place.rglob("objects/*/*")}

class Folder(Base):
    def test_everything_comes_back_and_only_changes_travel(self):
        jobs.Queue(self.root).list("queued");a=self.save();self.assertEqual((a["whole"],a["left"],a["after"]),(True,[],None));n=len(self.objects());self.assertIsNone(self.save())  # nothing changed
        (self.root/"docs/plan.md").write_text("# other");b=self.save();self.assertEqual((b["after"],len(self.objects())-n),(a["id"],2));self.assertLess(b["sent"],100_000)  # one pack and one list
        r=self.back();self.assertEqual((r["id"],r["files"],r["names_refused"]),(b["id"],b["files"],[]));copy=self.base/"copy";self.assertEqual(tree(copy),tree(self.root));self.assertEqual(projects.status(copy)["project_id"],self.pid)
        self.assertEqual(int((copy/"docs/plan.md").stat().st_mtime),int((self.root/"docs/plan.md").stat().st_mtime));self.assertFalse((copy/backup.MARK).exists());c=sqlite3.connect(copy/"private/queue.db");self.assertEqual(c.execute("PRAGMA integrity_check").fetchone(),("ok",));c.close()
        old=self.back("older",ident=a["id"]);self.assertEqual((self.base/"older/docs/plan.md").read_text(),"# plan");self.assertEqual(old["id"],a["id"])
        with self.assertRaisesRegex(ValueError,"new folder"):self.back()
    def test_a_look_writes_nothing_and_knows_what_is_there(self):
        jobs.Queue(self.root).list("queued");p=backup.plan(self.root,str(self.place));self.assertEqual((p["new_files"],p["newest"],list(self.place.iterdir())),(p["files"],None,[]));self.save();self.assertEqual(backup.plan(self.root,str(self.place))["new_files"],0)
    def test_keys_links_and_caches_stay_here_and_are_told(self):
        for name,data in {".env":b"A=1",".env.example":b"A=",  "inputs/server.pem":b"x","docs/notes.txt":b"token ghp_"+b"a"*36,"docs/url.txt":b"https://me:secret99@example.org/x","runs/cache/x/y.bin":b"1","private/partial/z":b"1","runs/agents/T/node_modules/q.js":b"1"}.items():p=self.root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
        outside=self.base/"outside";outside.mkdir();(outside/"o.txt").write_text("o")
        with contextlib.suppress(OSError,NotImplementedError):os.symlink(outside,self.root/"docs/link",target_is_directory=True)
        r=self.save();left=dict(map(tuple,r["left"]));self.assertEqual({k:v for k,v in left.items() if v!="link"},{".env":"key","inputs/server.pem":"key","docs/notes.txt":"key_inside","docs/url.txt":"key_inside"})
        self.back();copy=self.base/"copy";self.assertTrue((copy/".env.example").is_file() and (copy/"runs/jobs/J-1/out/node_modules/a.js").is_file())
        for x in (*left,"runs/cache","runs/agents/T/node_modules","docs/link"):self.assertFalse((copy/x).exists(),x)
        # The whole key, because four letters also turn up by chance in the random bytes of big.bin. Small files travel compressed. With leave of the person the key is found, so this look works.
        def kept():
            for p in self.objects():
                raw=p.read_bytes();yield raw
                with contextlib.suppress(zlib.error):yield zlib.decompress(raw)
        key=b"ghp_"+b"a"*36;self.assertFalse(any(key in raw for raw in kept()))
        backup.configure(self.root,include=["docs/notes.txt"]);self.assertNotIn("docs/notes.txt",dict(map(tuple,self.save()["left"])));self.assertTrue(any(key in raw for raw in kept()))
    def test_a_cut_backup_goes_on_and_the_last_version_stays_good(self):
        a=self.save();(self.root/"inputs/more.bin").write_bytes(os.urandom(4*MIB));real=stores._copy;calls=[]
        with patch.object(stores,"PART",MIB):
            with self.assertRaises(backup.Stopped):self.save(budget=[2])
            self.assertEqual(backup.versions(backup._open(self.root,str(self.place)))["versions"][0]["id"],a["id"]);self.assertEqual(self.back("one")["id"],a["id"])
            def copy(*args):r=real(*args);calls.append((args[4],*r));return r
            with patch.object(stores,"_copy",copy):b=self.save()
        self.assertGreater(max(c[3] for c in calls if c[0]==4*MIB),0);self.back("two");self.assertEqual(tree(self.base/"two"),tree(self.root));self.assertEqual(list((self.root/"private/partial").iterdir()),[])
    def test_a_cut_restore_goes_on_and_is_no_project_before_the_end(self):
        self.save();copy=self.base/"copy"
        with patch.object(stores,"PART",MIB):
            with self.assertRaises(backup.Stopped):self.back(budget=[3])
            self.assertTrue((copy/backup.MARK).is_file());self.assertFalse((copy/"project.json").exists());self.assertRaises((ValueError,OSError),projects.status,copy);self.back()
        self.assertEqual(tree(copy),tree(self.root));self.assertFalse((copy/"private/partial").exists())
        (self.base/"mine").mkdir();(self.base/"mine/a.txt").write_text("mine")
        with self.assertRaisesRegex(ValueError,"Nothing that is there"):self.back("mine")
    def test_damage_is_found_and_never_restored(self):
        r=self.save();st=backup._open(self.root,str(self.place));self.assertEqual(backup.check(st,folder=self.base)["bad"],[])
        big=next(p for p in self.objects() if p.stat().st_size>=3*MIB);d=bytearray(big.read_bytes());d[5]^=1;big.write_bytes(d);self.assertEqual(backup.check(st,folder=self.base)["bad"],["inputs/big.bin"])
        with self.assertRaises(ValueError):self.back()
        self.assertFalse((self.base/"copy/project.json").exists());self.assertFalse((self.base/"copy/inputs/big.bin").exists())
        rec=next((self.place/f"demo-{self.pid[:8]}/backups").iterdir());rec.write_text("{broken");v=backup.versions(backup._open(self.root,str(self.place)));self.assertEqual((v["versions"],v["damaged"]),([],1))
    def test_a_list_cannot_write_outside(self):
        r=self.save();real=backup.json.loads
        for bad in ("../evil.txt","/evil.txt","a/../../evil","C:\\evil"):
            def loads(x):
                d=real(x)
                if isinstance(d,dict) and "files" in d and isinstance(d["files"],list):d["files"][0][0]=bad
                return d
            with patch.object(backup.json,"loads",loads),contextlib.suppress(ValueError):self.back("t"+str(len(bad)))
        self.assertEqual([p for p in self.base.rglob("*evil*") if p.parent==self.base],[])
    def test_two_copies_do_not_hide_each_other(self):
        self.save();self.back();copy=self.base/"copy";(copy/"docs/plan.md").write_text("from the copy");c=backup.save(copy,str(self.place),authorized=True);self.assertLess(c["sent"],100_000)
        (self.root/"docs/plan.md").write_text("from here");p=backup.plan(self.root,str(self.place));self.assertTrue(p["conflict"])
        with self.assertRaisesRegex(ValueError,"Another copy"):self.save()
        d=self.save(anyway=True);self.assertEqual(d["after"],c["id"]);self.assertEqual(len(backup.versions(backup._open(self.root,str(self.place)))["versions"]),3)
        self.back("c2",ident=c["id"]);self.assertEqual((self.base/"c2/docs/plan.md").read_text(),"from the copy")
    def test_a_file_in_use_and_a_file_that_changes(self):
        real=backup.look
        def look(*a,**k):r=real(*a,**k);(self.root/"docs/plan.md").write_text("newer than the look");return r
        with patch.object(backup,"look",look):r=self.save()
        self.assertTrue(r["whole"]);self.back();self.assertEqual((self.base/"copy/docs/plan.md").read_text(),"newer than the look")
        self.assertIsNone(self.save());(self.root/"docs/plan.md").write_text("in use");read=backup.patient
        def refuse(f,*a):
            if getattr(f,"__self__",None)==self.root/"docs/plan.md":raise PermissionError(13,"in use")
            return read(f,*a)
        with patch.object(backup,"patient",refuse):r=self.save()
        self.assertEqual((r["whole"],r["left"]),(False,[["docs/plan.md","busy"]]));self.assertTrue(self.save()["whole"])  # the next one has it

class Window(Base):
    def test_from_the_window(self):
        d=str(self.place);self.assertEqual(self.call("backup.plan",project=self.pid,place=d)["status"],"started");s=self.end();self.assertEqual(s["state"],"done",s);p=s["plan"];self.assertEqual((p["files"],p["new_files"],p["conflict"]),(p["files"],p["files"],False));self.assertGreater(p["files"],6)
        self.call("backup.save",project=self.pid,place=d);s=self.end();self.assertEqual((s["state"],s["same"],s["whole"]),("done",False,True),s);self.call("backup.settings",project=self.pid,place=d)
        o=self.call("backup.overview",project=self.pid,online=True);self.assertEqual((o["last"]["state"],o["versions"][0]["own"],o["versions"][0]["id"]),("done",True,s["id"]));self.call("backup.check",project=self.pid,place=d);self.assertEqual(self.end()["check"]["bad_count"],0)
        w=self.call("backup.places",place=d)["projects"];self.assertEqual([x["project"] for x in w],[self.pid]);v=self.call("backup.versions",place=d,source=self.pid)["versions"];self.assertEqual((v[0]["title"],v[0]["left"]),("Demo",0))
        self.assertEqual(self.call("backup.restore",place=d,source=self.pid,folder=str(self.base),name_="../x")["code"],"invalid")
        self.call("backup.restore",place=d,source=self.pid,folder=str(self.base),name_="cópia");s=self.end();self.assertEqual((s["state"],s["restored"]["opened"]),("done",False),s);self.assertEqual(self.s.projects.root(self.pid),self.root)
        self.s.projects.forget(self.pid);self.call("backup.restore",place=d,source=self.pid,folder=str(self.base),name_="b");s=self.end();self.assertTrue(s["restored"]["opened"],s);self.assertEqual(self.s.projects.root(self.pid),self.base/"b")
    def test_by_itself_only_after_a_yes_and_only_when_something_changed(self):
        turn=lambda:self.s.backups.turn(self.s.projects);self.assertIsNone(turn());self.assertEqual(self.call("backup.settings",project=self.pid,auto=True)["code"],"invalid")
        self.assertIn("local-only",self.call("backup.settings",project=self.pid,auto=True,place="gdrive:").get("message",""))
        self.call("backup.settings",project=self.pid,auto=True,place=str(self.place),every=15);self.assertEqual(turn(),self.pid);self.assertEqual(self.end()["by"],"engine");self.assertIsNone(turn())
        l=backup.last(self.root);self.assertFalse(backup.due(self.root,l["at"]+14*60));self.assertTrue(backup.due(self.root,l["at"]+15*60))
        t=self.root/"private/agents/T-1/team.json";t.parent.mkdir(parents=True);t.write_text('{"state":"paused"}');os.utime(t,(l["at"]+200,)*2);self.assertTrue(backup.due(self.root,l["at"]+300));t.write_text('{"state":"running"}');os.utime(t,(l["at"]+200,)*2);self.assertFalse(backup.due(self.root,l["at"]+300))
        (self.place).rename(self.base/"gone");backup.note(self.root,"running");self.assertEqual(turn(),self.pid);self.assertEqual(self.end()["state"],"failed");l=backup.last(self.root);self.assertEqual((l["state"],l["by"]),("failed","engine"));self.assertIn("not there",l["error"])
    def test_a_stop_keeps_the_last_version(self):
        real=stores._copy;go=threading.Event()
        def slow(*a):go.set();time.sleep(.3);return real(*a)
        with patch.object(stores,"_copy",slow):
            self.call("backup.save",project=self.pid,place=str(self.place));go.wait(10);self.assertEqual(self.call("backup.now")["phase"],"store");self.assertIn("backup",[r["kind"] for r in self.call("activity.now")["rows"]]);self.call("backup.stop");s=self.end()
        self.assertEqual((s["state"],backup.last(self.root)["state"]),("stopped","stopped"));self.call("backup.save",project=self.pid,place=str(self.place));self.assertEqual(self.end()["state"],"done")

class Drive(unittest.TestCase,test_v28.Fake):
    """The same in Google Drive, against its stand-in. This proves nothing about the real Google."""
    def setUp(self):self.google();self.connect();Base.setUp(self)
    fill=Base.fill;call=Base.call;end=Base.end;save=Base.save;back=Base.back
    def test_whole_project_over_a_bad_network(self):
        with self.assertRaisesRegex(ValueError,"local-only"):self.save(place="gdrive:")
        policy.configure(self.root,storage="manual")
        with patch.object(stores,"PART",512*1024):
            with self.assertRaises(backup.Stopped):self.save(place="gdrive:",budget=[3])
            self.assertEqual(backup.versions(backup._open(self.root,"gdrive:"))["versions"],[]);self.g.fault("PUT /upload","drop");self.g.fault("PUT /upload","lose");a=self.save(place="gdrive:")
            (self.root/"docs/plan.md").write_text("two");b=self.save(place="gdrive:");self.assertLess(b["sent"],100_000);self.assertEqual([x["id"] for x in backup.versions(backup._open(self.root,"gdrive:"))["versions"]],[b["id"],a["id"]])
            self.assertEqual(backup.check(backup._open(self.root,"gdrive:"),folder=self.base)["bad_count"],0);self.back(place="gdrive:")
        self.assertEqual(tree(self.base/"copy"),tree(self.root))
        kept=dict(self.g.files);self.assertTrue(all(not f["trashed"] for f in kept.values()))

if __name__=="__main__":unittest.main()
