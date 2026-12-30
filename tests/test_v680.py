"""The updater: what GitHub publishes, the versions between, the download with its checks, and the way to the installer. No network, no real installer."""
import hashlib
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_v652
from reverseforge import net,needs,studio,toolbox,updater

HERE=Path(__file__).resolve().parents[1]
def release(v,data=b"installer",**more):
    name=more.pop("name",f"ReverseForge.Studio_{v}_x64-setup.exe");a={"name":name,"size":len(data),"digest":"sha256:"+hashlib.sha256(data).hexdigest(),"browser_download_url":updater.FILES+f"v{v}/{name}",**more.pop("asset",{})}
    return {"tag_name":"v"+v,"name":"Versão "+v,"draft":False,"prerelease":False,"published_at":"2027-01-02T10:00:00Z","body":f"## Novo\n- Coisa da {v}","assets":[a],**more}

class Base(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.home=Path(t.name).resolve()/"home";e=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.home)});e.start();self.addCleanup(e.stop)
        p=patch.object(updater,"__version__","5.1.0");p.start();self.addCleanup(p.stop);self.status=200;self.rows=[];self.asked=[]
        p=patch.object(net,"request",self.answer);p.start();self.addCleanup(p.stop);self.web=test_v652.Net(self)
    def answer(self,method,url,**k):self.asked.append((method,url));return SimpleNamespace(status=self.status,body=self.rows if isinstance(self.rows,bytes) else json.dumps(self.rows).encode())
    def look(self,*rows):self.rows=list(rows);return updater.look()
    def put(self,v="5.2.0",size=300000):
        data=os.urandom(size);r=self.look(release(v,data));got=r["newest"]["installer"];self.web.files[got["url"]]=data;return data,got

class LookTests(Base):
    def test_nothing_is_asked_by_itself(self):
        r=updater.overview();self.assertEqual((r["state"],r["settings"]),("unknown",{"auto":False,"early":False}));self.assertEqual(self.asked,[]);self.assertFalse(self.home.exists())
    def test_order_of_versions(self):
        v=["5.2.0-rc.2","5.2.0-rc.10","5.2.0","5.10.0","10.0.0"];self.assertEqual(sorted(reversed(v),key=updater.order),v)
        for bad in ("5.2","v5.2.0","5.2.0 ","latest","",None,"5.2.0-"):self.assertIsNone(updater.order(bad),bad)
    def test_none_current_and_available(self):
        self.assertEqual(self.look()["state"],"none");self.assertEqual(self.look(release("5.1.0"),release("5.0.0"))["state"],"current");self.assertEqual(self.look(release("5.0.0"))["state"],"current")
        r=self.look(release("5.0.0"),release("5.3.0"),release("5.1.0"),release("5.2.0"),release("9.0.0",draft=True),{"tag_name":"nightly"},7);self.assertEqual((r["state"],r["newest"]["version"],[x["version"] for x in r["versions"]]),("available","5.3.0",["5.3.0","5.2.0"]));self.assertEqual(r["newest"]["published"],"2027-01-02");self.assertIn("Coisa da 5.3.0",r["newest"]["notes"])
        self.assertEqual(updater.overview(),r);self.assertEqual({u for _,u in self.asked},{updater.ASK})  # it is kept, and the same address each time
    def test_versions_for_testing_only_when_wanted(self):
        r=self.look(release("5.3.0",prerelease=True),release("5.2.1-rc.1"),release("5.2.0"));self.assertEqual(r["newest"]["version"],"5.2.0");self.assertEqual(updater.configure(early=True)["newest"]["version"],"5.3.0");self.assertFalse(updater.configure(early=False)["newest"]["early"])
        for bad in ({"auto":1},{"other":True}):
            with self.assertRaises(ValueError):updater.configure(**bad)
    def test_an_installer_that_cannot_be_trusted_is_not_offered(self):
        for change,why in (({"digest":None},"no_checksum"),({"digest":"md5:1"},"no_checksum"),({"browser_download_url":"https://github.com/other/repo/releases/download/v5.2.0/x.exe"},"unexpected"),({"browser_download_url":updater.FILES+"../../x.exe"},"unexpected"),({"size":0},"unexpected"),({"size":True},"unexpected"),({"name":"ReverseForge.Studio_5.3.0_x64-setup.exe"},"no_installer")):
            r=self.look(release("5.2.0",asset=change))["newest"];self.assertIsNone(r["installer"],change);self.assertEqual(r["without"],why)
        self.assertEqual(self.look(release("5.2.0",assets=None))["newest"]["without"],"no_installer")
    def test_errors_change_nothing(self):
        before=self.look(release("5.2.0"));self.rows=b"<html>"
        with self.assertRaisesRegex(ValueError,"unexpected answer"):updater.look()
        self.status=403
        with self.assertRaisesRegex(ValueError,"no more questions"):updater.look()
        self.status=500
        with self.assertRaisesRegex(ValueError,"500"):updater.look()
        self.assertEqual(updater.overview(),before);(self.home/"updates/state.json").write_text("{",newline="\n");self.assertEqual(updater.overview()["state"],"unknown")

class FetchTests(Base):
    def test_a_whole_one_and_an_interrupted_one(self):
        data,got=self.put();p=updater.fetch(got["sha256"]);self.assertEqual(p.read_bytes(),data);self.assertTrue(updater.overview()["fetched"]);n=len(self.web.asked);updater.fetch(got["sha256"]);self.assertEqual(len(self.web.asked),n)
        data,got=self.put("5.3.0");self.web.cut=100000;q=updater.fetch(got["sha256"]);self.assertEqual(q.read_bytes(),data);self.assertEqual([a for u,a in self.web.asked if u==got["url"]],[0,100000,200000]);self.assertFalse(p.exists())  # the one of the older version is gone
    def test_a_wrong_file_is_never_kept(self):
        data,got=self.put();self.web.files[got["url"]]=data[:-1]+bytes([data[-1]^1])
        with self.assertRaisesRegex(ValueError,"pinned SHA-256"):updater.fetch(got["sha256"])
        self.assertEqual([x.name for x in (self.home/"updates").glob("*setup*")],[]);self.assertFalse(updater.overview()["fetched"])
        with self.assertRaisesRegex(ValueError,"last look"):updater.fetch("0"*64)
    def test_no_connection_and_no_space(self):
        data,got=self.put();self.web.open=lambda *a,**k:(_ for _ in ()).throw(OSError("no route"))
        with patch("urllib.request.urlopen",self.web.open),self.assertRaisesRegex(ValueError,"Download failed"):updater.fetch(got["sha256"])
        with patch.object(updater.shutil,"disk_usage",lambda p:SimpleNamespace(free=10)),self.assertRaisesRegex(ValueError,"disk space"):updater.fetch(got["sha256"])
    def test_stopping(self):
        data,got=self.put();gate=threading.Event();real=self.web.open
        def slow(q,timeout=None):
            a=real(q);read=a.read
            def step(n=-1):gate.wait(10);return read(1000)
            a.read=step;return a
        with patch("urllib.request.urlopen",slow):
            f=updater.Fetching();f.start(got["sha256"])
            with self.assertRaisesRegex(ValueError,"already"):f.start(got["sha256"])
            self.assertEqual(f.stop(),{"status":"stopping"});gate.set();f.thread.join(10)
        self.assertEqual(f.state()["state"],"stopped");f.start(got["sha256"]);f.thread.join(10);self.assertEqual((f.state()["state"],f.state()["bytes_done"]),("done",len(data)));self.assertGreater(self.web.asked[-1][1],0)  # it went on

class InstallTests(Base):
    def setUp(self):
        super().setUp();self.opened=[];p=patch.object(updater,"_open",self.opened.append);p.start();self.addCleanup(p.stop);real=os.name;p=patch.object(updater,"os",SimpleNamespace(name="nt",environ=os.environ));p.start();self.addCleanup(p.stop)
    def test_only_the_checked_file_and_only_with_a_yes(self):
        data,got=self.put()
        with self.assertRaisesRegex(ValueError,"not whole"):updater.install(got["sha256"],authorized=True)
        p=updater.fetch(got["sha256"])
        with self.assertRaisesRegex(ValueError,"authorization"):updater.install(got["sha256"],authorized=False)
        self.assertEqual(updater.install(got["sha256"],authorized=True),{"status":"opened","version":"5.2.0"});self.assertEqual(self.opened,[p]);self.assertTrue(updater.leaving());updater.stay();self.assertFalse(updater.leaving())
        b=bytearray(data);b[5]^=1;p.write_bytes(b)
        with self.assertRaisesRegex(ValueError,"not whole"):updater.install(got["sha256"],authorized=True)
        self.assertFalse(p.exists());self.assertEqual(len(self.opened),1)
    def test_a_worker_that_does_not_end(self):
        _,got=self.put();updater.fetch(got["sha256"]);left=[3]
        def one():left[0]-=1;return left[0]>0
        with self.assertRaisesRegex(ValueError,"still runs"):updater.install(got["sha256"],authorized=True,workers=lambda:True,wait=.3)
        self.assertFalse(updater.leaving());self.assertEqual(self.opened,[]);updater.install(got["sha256"],authorized=True,workers=one);self.assertEqual(len(self.opened),1)
        with patch.object(updater,"_open",side_effect=OSError("no")),self.assertRaises(OSError):updater.install(got["sha256"],authorized=True)
        self.assertFalse(updater.leaving())
    def test_other_systems(self):
        _,got=self.put();updater.fetch(got["sha256"])
        with patch.object(updater,"os",SimpleNamespace(name="posix")),self.assertRaisesRegex(ValueError,"for Windows"):updater.install(got["sha256"],authorized=True)

class WindowTests(Base):
    def call(self,m,**p):
        a=studio.answer(self.s,json.dumps({"id":1,"method":m,"params":{**p,**({"confirmed":True} if studio.METHODS[m].changes else {})}}).encode());return a.get("result",a.get("error"))
    def setUp(self):super().setUp();self.s=studio.Service();self.addCleanup(self.s.close)
    def test_the_way_of_the_window(self):
        data,got=self.put();self.assertEqual(self.call("updates.overview")["download"]["state"],"idle");self.assertTrue(self.call("updates.settings",auto=True)["settings"]["auto"]);self.assertEqual(self.call("updates.get",sha256=got["sha256"]),{"status":"started"});self.s.fetching.thread.join(10)
        r=self.call("updates.overview");self.assertTrue(r["fetched"]);self.call("activity.now");self.assertEqual([(x["kind"],x["level"]) for x in self.call("notices.list")["rows"]],[("update","ok")])
        self.assertEqual(studio.answer(self.s,json.dumps({"id":1,"method":"updates.install","params":{"sha256":got["sha256"]}}).encode())["error"]["code"],"needs_confirmation")
    def test_it_does_not_interrupt(self):
        _,got=self.put();updater.fetch(got["sha256"]);opened=[]
        with patch.object(updater,"_open",opened.append),patch.object(self.s.activity,"now",lambda:{"rows":[{"state":"working"}]}):self.assertIn("still works",self.call("updates.install",sha256=got["sha256"])["message"])
        self.assertEqual(opened,[])
    def test_a_worker_without_work_leaves(self):
        pid=self.call("projects.create",parent=str(self.home.parent),slug="um",title="Um")["id"];root=self.s.projects.root(pid);self.call("jobs.start-worker",project=pid) if "jobs.start-worker" in studio.METHODS else studio.start_worker(root)
        self.assertTrue(studio.worker_running(root));(self.home/"updates").mkdir(parents=True,exist_ok=True);(self.home/"updates/leaving").write_text("x",newline="\n");end=time.monotonic()+20
        while studio.worker_running(root) and time.monotonic()<end:time.sleep(.1)
        self.assertFalse(studio.worker_running(root))
    def test_the_news_name_this_version(self):
        v=re.search(r'version: "([^"]+)"',(HERE/"studio/ui/app.js").read_text(encoding="utf-8"))[1];first=re.search(r'const NEWS = \{\s+"([^"]+)"',(HERE/"studio/ui/updates.js").read_text(encoding="utf-8"))[1];self.assertEqual(first,v)

if __name__=="__main__":unittest.main()
