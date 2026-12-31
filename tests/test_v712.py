"""Issue 76, third group: equal tasks are told apart, a worker that waits is not shown as working, the backup of the library of mods is told
from a mod, and the size of a texture result is told apart from the space that is reserved."""
import json
import sys
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import test_v27
import test_v460
import test_v690
from reverseforge import artifacts,modlibrary,projects,studio,worker

class Tasks(test_v27.Jobs):
    """UX-003"""
    def test_a_list_names_the_files_of_each_task(self):
        ids=[self.id]
        for n in ("b","c","d"):(self.p/f"inputs/{n}.bin").write_bytes(b"MZ"+n.encode());ids.append(artifacts.add(self.p,f"inputs/{n}.bin",authorized=True,origin="made for this test")["id"])
        from reverseforge import jobs
        one=self.add(n=1);s=jobs.describe(self.p,"fake",ids,params={"what":"steps","n":1},mode="local");self.q.submit(s);rows={r["job_id"]:r["about"] for r in self.q.list()}
        self.assertEqual(rows[one],{"count":1,"names":["a.bin"]});self.assertEqual((rows[s["job_id"]]["count"],rows[s["job_id"]]["names"]),(4,["a.bin","b.bin","c.bin"]));self.assertNotIn(str(self.root),json.dumps(rows))

class Workers(test_v27.Jobs):
    """UX-012"""
    def test_a_worker_tells_when_it_works_and_when_it_waits(self):
        told=[];self.add(n=1);end=time.time();self.work(idle_seconds=1,tell=told.append)
        self.assertIsNone(told[0]);self.assertEqual(len(told),2);self.assertGreater(told[1],end)  # said once for each time of waiting
        told.clear();self.work(tell=told.append);self.assertEqual(told,[])  # who does not wait has nothing to say
    def test_states(self):
        say=lambda **k:studio.worker_state(self.p,**k);self.assertEqual(say(),{"state":"off","stops_in":None})
        studio._note_start(self.p,state="started",python="3",executable="x");self.assertEqual(say(running=True)["state"],"on")  # an older engine does not say it
        at=studio.last_start(self.p)["at"];studio._note_idle(self.p,time.time()+300);self.assertEqual(say(running=True),{"state":"idle","stops_in":300});self.assertEqual(studio.last_start(self.p)["at"],at)  # the start stays the start
        self.assertEqual(say(running=True,busy=True)["state"],"busy");self.assertEqual(say(running=False)["state"],"off")
        studio._note_idle(self.p,None);self.assertEqual(say(running=True)["state"],"busy")  # also a job that only the shared queue knows
        for old in (time.time()-5,time.time()+99999):studio._note_idle(self.p,old);self.assertEqual(say(running=True),{"state":"on","stops_in":None})
        studio._note_start(self.p,state="failed",python="3",executable="x");studio._note_idle(self.p,time.time()+300);self.assertNotIn("idle_until",studio.last_start(self.p))
    def test_the_queue_wins_over_an_old_note(self):
        self.add(n=1);studio._note_start(self.p,state="started",python="3",executable="x");studio._note_idle(self.p,time.time()+300);self.assertEqual(studio.worker_state(self.p,True)["state"],"idle")
        self.assertIsNotNone(self.q.claim("w","local",test_v27.CAPS,disk_free=10**12,reserve=0));self.assertEqual(studio.worker_state(self.p,True),{"state":"busy","stops_in":None})

class Backups(test_v460.Library):
    """UX-018"""
    def bring(self,name,raw):
        p=self.dir/name;p.write_bytes(raw) if isinstance(raw,bytes) else self.pack(p,raw);before=(self.call("library.list",project=self.oid)["mods"],artifacts._load(self.place_())["items"])
        r=self.call("library.import",project=self.oid,path=str(p));r=self.wait() if r.get("status")=="started" else {"error":r["message"]}
        self.assertEqual((self.call("library.list",project=self.oid)["mods"],artifacts._load(self.place_())["items"]),before);return r["error"]
    def place_(self):return self.s.projects.root(self.oid)
    def pack(self,p,files):
        with zipfile.ZipFile(p,"w") as z:
            for n,b in files.items():z.writestr(n,b)
    def test_each_wrong_file_is_named_with_its_reason(self):
        self.assertRegex(self.bring("hud.zip",{"mod/hud.dll":b"x"}),r"^hud\.zip is not a copy of a mod library \(no_list\)");self.assertRegex(self.bring("cut.zip",b"PK\3\4xxxx"),r"^cut\.zip is not a copy of a mod library \(cut\)")
        self.assertRegex(self.bring("a.txt",b"hello there"),r"\(not_zip\)");self.assertRegex(self.bring("none.zip",b""),r"\(empty\)")
        self.assertRegex(self.bring("new.zip",{"library.json":json.dumps({"schema_version":2,"kind":"mod-library","mods":[]})}),"newer Studio .format 2");self.assertRegex(self.bring("bad.zip",{"library.json":"{"}),"in bad.zip is damaged")
    def test_a_bad_file_after_a_good_one_leaves_nothing(self):
        self.get();out=self.dir/"out";out.mkdir();self.call("library.export",project=self.pid,folder=str(out));z=Path(self.wait()["path"])
        with zipfile.ZipFile(z) as f:sheet=json.loads(f.read("library.json"));good={n:f.read(n) for n in f.namelist() if n!="library.json"}
        mod=sheet["mods"][0];mod["files"].append({**mod["files"][0],"sha256":"1"*64,"name":"second.jar"});self.assertIn("damaged",self.bring("two.zip",{"library.json":json.dumps(sheet),**good,"files/"+"1"*64:b"other bytes"}))

class Estimates(test_v690.Look):
    """UX-007"""
    def test_the_result_has_a_size_of_its_own(self):
        one=self.look();self.assertGreater(one["output_bytes"],0);two=self.look(places=[self.small,self.small]);self.assertEqual(two["output_bytes"],2*one["output_bytes"])

# Only what is new runs here; the tests of the bases run in their own files.
def load_tests(loader,tests,pattern):
    out=unittest.TestSuite()
    for c in (Tasks,Workers,Backups,Estimates):out.addTests(c(n) for n in loader.getTestCaseNames(c) if n in vars(c))
    return out
if __name__=="__main__":unittest.main()
