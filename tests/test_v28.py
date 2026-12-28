"""v2.8: credentials, Google Drive against a local stand-in, and the cache."""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
import uuid
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
from reverseforge import artifacts,cache,cli,credentials,drive,jobs,net,policy,projects,stores,worker
from reverseforge.evidence import digest_bytes
import fake_google
import store_contract
KIB=256*1024

class Memory:
    type="memory of this test"
    def __init__(self):self.d={}
    get=lambda self,n:self.d.get(n)
    def set(self,n,v):self.d[n]=v
    def delete(self,n):self.d.pop(n,None)

class Fake:
    """Connects the engine to the stand-in. No test here reaches the network."""
    def google(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.home=Path(t.name).resolve();self.g=g=fake_google.Google();self.addCleanup(g.close);self.vault=Memory();self.waits=[]
        for p in (patch.object(drive,"API",g.url),patch.object(drive,"TOKEN",g.url+"/token"),patch.object(drive,"REVOKE",g.url+"/revoke"),patch.object(net,"ORIGINS",{g.url}),patch.object(credentials,"backend",lambda:self.vault),patch.object(drive,"_sleep",self.waits.append),patch.object(drive,"state_home",lambda:self.home),patch.dict(os.environ,{"NO_PROXY":"127.0.0.1","no_proxy":"127.0.0.1"})):p.start();self.addCleanup(p.stop)
        self.client=self.home/"client.json";self.client.write_text(json.dumps({"installed":{**fake_google.CLIENT,"token_uri":"https://evil.example/token"}}));self.folder=g.add("My private folder");self.other=g.add("tax.pdf",self.folder,b"personal")
    def browser(self,**kw):
        def show(url):threading.Thread(target=lambda:urllib.request.urlopen(self.g.browse(url,**kw),timeout=10).read(),daemon=True).start()
        return show
    def connect(self,**kw):
        kw.setdefault("show",self.browser(pick=[self.folder]));return drive.connect(self.client,timeout=10,**kw)
    def files(self,kind=None):return [f for f in self.g.files.values() if f["mine"] and (kind is None or f["appProperties"].get("rfKind")==kind)]

class DriveStoreTests(Fake,store_contract.StoreContract,unittest.TestCase):
    UNIT=KIB
    def setUp(self):super().setUp();self.google();self.connect()
    def make(self,project=store_contract.StoreContract.PROJECT):return stores.open_store({"type":"drive","path":self.folder},project)
    def damage(self,store,sha):f=next(f for f in self.g.files.values() if f["name"]==sha);f["data"]=bytes([f["data"][0]^1])+f["data"][1:]
    def ready(self):s=self.make();s.begin();return s
    def test_answers_are_lost(self):
        # A cut connection before, in the middle of and after a part, and server errors.
        s=self.ready();up="PUT .*upload_id";self.g.fault(up,None,"drop",None,("half",KIB//2),"lose",(503,"backendError"));self.assertTrue(self.put(s)[0]);self.assertEqual(len([f for f in self.g.files.values() if f["name"]==self.sha]),1);self.assertTrue(self.make().verify(self.sha,self.size));self.assertTrue(self.waits)
    def test_last_answer_is_lost(self):
        s=self.ready();self.put(s,4);self.g.fault("PUT .*upload_id",None,"lose",(503,"x"),"drop");self.assertTrue(self.put(self.make())[0]);self.assertEqual(len([f for f in self.g.files.values() if f["name"]==self.sha]),1)
        # The process ended before it saw the last answer.
        b=self.root/"b";b.write_bytes(self.data[::-1]);sha=digest_bytes(self.data[::-1]);s=self.make();s.put(b,sha,self.size,[4]);self.end_after_put(s,lambda:s.put(b,sha,self.size,[None]));self.assertEqual(s.pending(sha,self.size),self.size);self.assertEqual(s.put(b,sha,self.size,[0]),(True,0,4))
    def end_after_put(self,s,call):
        """The process ends after Google has the part and before the answer is seen."""
        real=s.s.raw
        def raw(method,url,**kw):
            a=real(method,url,**kw)
            if method=="PUT" and kw.get("body"):raise KeyboardInterrupt
            return a
        with patch.object(s.s,"raw",raw),self.assertRaises(KeyboardInterrupt):call()
    def test_damaged_record_never_removes_an_older_one(self):
        s=self.ready();s.manifest({"n":1});s.receipt("ab"*16,{"n":1});old={f["id"]:dict(f) for f in self.files() if f["appProperties"].get("rfKind") in ("manifest","receipt")};self.assertEqual(len(old),2)
        for name,call in (("manifest",lambda s:s.manifest({"n":2})),("abab",lambda s:s.receipt("ab"*16,{"n":2}))):
            for late in (0,99):  # a wrong checksum, and one that does not appear
                self.g.damage=name;self.g.checksum_delay=late;s=self.make()
                with self.subTest((name,late)),self.assertRaises((ValueError,OSError)):call(s)
                self.g.damage=None;self.g.checksum_delay=0
                for i,f in old.items():self.assertEqual({k:self.g.files[i][k] for k in ("data","name","trashed")},{k:f[k] for k in ("data","name","trashed")})
        self.assertEqual({x[0].rsplit("/",1)[1] for x in self.g.log if x[0].startswith("DELETE")}&set(old),set());self.assertEqual(self.make().current("manifest")["n"],1);s=self.make();s.manifest({"n":3});self.assertEqual(self.make().current("manifest")["n"],3)
    def test_lost_answer_to_a_record(self):
        s=self.ready();s.manifest({"n":1});self.g.fault("(POST|PATCH) /upload.*multipart","lose")
        with self.assertRaises(OSError):s.manifest({"n":2})
        self.assertEqual(self.make().current("manifest")["n"],2);n=len(self.files("manifest"));self.make().manifest({"n":2});self.assertEqual((len(self.files("manifest")),n),(2,2));self.assertFalse([x for x in self.g.log if x[0].startswith(("DELETE","PATCH"))][1:])
    def test_only_a_file_of_this_upload_is_removed(self):
        # The answer names another file. It is neither removed nor taken for the result.
        s=self.ready();self.put(s);victim=self.files("object")[0]["id"];b=self.root/"b";b.write_bytes(b"12");sha=digest_bytes(b"12");real=self.g.create
        def create(meta,data):
            r=real(meta,data)
            return (200,{},self.g.show(self.g.files[victim])) if meta["name"]==sha else r
        with patch.object(self.g,"create",create),self.assertRaisesRegex(ValueError,"Nothing was removed"):s.put(b,sha,2,[None])
        self.assertIn(victim,self.g.files)
    def test_finished_upload_of_another_store_is_not_a_success(self):
        s=self.make();s.begin();self.put(s,4);self.end_after_put(s,lambda:self.put(s))
        # The project folder was put into the trash, and a new one takes its place.
        self.g.files[s.home]["trashed"]=True;t=self.make();self.assertIsNone(t.id);t.begin();self.assertEqual(t.pending(self.sha,self.size),0);self.assertEqual(self.put(t),(True,5,0));self.assertTrue(self.make().verify(self.sha,self.size))
    def test_finished_file_that_was_moved_or_removed(self):
        for n,change in enumerate((lambda f:f.update(parents=[self.folder]),lambda f:f.update(trashed=True),lambda f:self.g.files.pop(f["id"]),lambda f:f.update(name="x"))):
            data=bytes([n])*self.size;b=self.root/"b";b.write_bytes(data);sha=digest_bytes(data);s=self.ready();s.put(b,sha,self.size,[4]);self.end_after_put(s,lambda:s.put(b,sha,self.size,[None]));f=next(f for f in self.g.files.values() if f["name"]==sha);change(f);s=self.make()
            with self.subTest(n):self.assertEqual((s.pending(sha,self.size),s.put(b,sha,self.size,[None])),(0,(True,5,0)));self.assertTrue(self.make().verify(sha,self.size))
    def test_position_beyond_what_was_sent(self):
        s=self.ready();self.put(s,2);u=next(iter(self.g.uploads.values()));u["data"]+=b"z"*KIB;self.assertEqual(s.pending(self.sha,self.size),0);self.assertEqual(self.put(self.make()),(True,5,0))
        b=self.root/"b";b.write_bytes(self.data[::-1]);sha=digest_bytes(self.data[::-1]);s=self.make();s.put(b,sha,self.size,[1]);real=s._ask;self.g.fault("PUT .*upload_id",None,"drop")
        with patch.object(s,"_ask",lambda uri,size:(3*KIB,None) if self.g.faults[-1][1]==[] else real(uri,size)),self.assertRaisesRegex(ValueError,"impossible"):s.put(b,sha,self.size,[None])
    def test_server_keeps_less_than_was_sent(self):
        with patch.object(stores,"PART",2*KIB):self.g.keep=KIB;s=self.ready();self.assertEqual(self.put(s)[0],True);self.assertTrue(self.make().verify(self.sha,self.size))
    def test_forgotten_upload_starts_again(self):
        s=self.ready();self.put(s,2);self.g.uploads.clear();s=self.make();self.assertEqual(s.pending(self.sha,self.size),0);self.assertEqual(self.put(s),(True,5,0))
        b=self.root/"b";b.write_bytes(self.data[::-1]);sha=digest_bytes(self.data[::-1]);s=self.make();s.put(b,sha,self.size,[1]);self.g.fault("PUT .*upload_id",None,(404,"notFound"))
        with self.assertRaisesRegex(OSError,"starts from the beginning"):s.put(b,sha,self.size,[None])
        self.assertEqual(s.put(b,sha,self.size,[None]),(True,5,0))
    def test_no_progress_ends(self):
        self.g.keep=0
        with self.assertRaisesRegex(OSError,"no progress"):self.put(self.ready())
    def test_source_that_changed_between_attempts(self):
        s=self.ready();self.put(s,2);self.source.write_bytes(bytes([self.data[0]^1])+self.data[1:])
        with self.assertRaisesRegex(ValueError,"recorded hash"):self.put(self.make())
        self.assertEqual((self.g.uploads,self.files("object")),({},[]));self.source.write_bytes(self.data[:-1])
        with self.assertRaises(ValueError):self.put(self.make())
        self.source.write_bytes(self.data);self.assertEqual(self.put(self.make()),(True,5,0))
    def test_wrong_and_late_checksum(self):
        s=self.ready();self.g.wrong_checksum=True
        with self.assertRaisesRegex(ValueError,"does not count"):self.put(s)
        self.assertEqual(len(self.files("object")),1);self.assertFalse(self.make().has(self.sha,self.size));self.g.wrong_checksum=False;self.g.checksum_delay=2;self.assertTrue(self.put(self.make())[0])
        self.g.checksum_delay=99;b=self.root/"b";b.write_bytes(b"12");sha=digest_bytes(b"12")
        with self.assertRaisesRegex(OSError,"no checksum yet"):self.make().put(b,sha,2,[None])
        self.assertEqual(len(self.files("object")),3);self.g.checksum_delay=0;self.assertTrue(self.make().has(sha,2))
    def test_errors_say_what_to_do(self):
        s=self.ready();self.g.limit=100
        with self.assertRaisesRegex(ValueError,"space"):s.room(self.size)
        with self.assertRaisesRegex(ValueError,"full"):self.put(s)
        self.g.limit=None;s.room(self.size);self.g.fault("GET /drive/v3/files$",*[(403,"userRateLimitExceeded")]*6);self.g.fault(r"GET /drive/v3/files\?",*[(403,"userRateLimitExceeded")]*6)
        with self.assertRaisesRegex(OSError,"limits the number"):self.make()
        self.assertTrue(self.waits==sorted(self.waits,key=int) and max(self.waits)<34);self.g.access.clear();self.make();self.g.refresh.clear();self.g.access.clear()
        with self.assertRaisesRegex(ValueError,"drive-connect again.*7 days"):self.make()
    def test_errors_and_state_keep_secrets(self):
        s=self.ready();self.put(s,1);uri=s._upload(self.sha,self.size)["uri"];self.assertIn("upload_id",uri);texts=[]
        for what in ((400,"weird"),(403,"insufficientFilePermissions"),"drop",(500,"x")):
            self.g.faults.clear();self.g.fault("PUT .*upload_id",*[what]*20)
            with self.assertRaises((ValueError,OSError)) as e:self.put(self.make())
            texts.append(str(e.exception)+repr(e.exception)+repr(e.exception.__cause__))
        for x in ("secret","upload_id","127.0.0.1","original test message"):self.assertNotIn(x,"".join(texts))
        if os.name!="nt":self.assertEqual([oct(p.stat().st_mode&0o777) for p in self.home.glob("*.json") if p!=self.client],["0o600"])
    def test_only_own_files_are_touched(self):
        s=self.ready();self.g.add("objects",self.folder);self.put(s);s=self.make();before=dict(self.g.files[self.other]);s.receipt("ab"*16,{});self.assertEqual(self.g.files[self.other],before);seen=json.dumps([x[1] for x in self.g.log])
        self.assertNotIn(self.other,seen);self.assertEqual({f["name"] for f in self.g.files.values() if f["parents"]==[self.folder] and f["mine"]},{"project (aaaaaaaa)"})
        self.assertTrue(all(len(k)+len(v)<=124 for f in self.files() for k,v in f["appProperties"].items()))
    def test_unclear_places_are_refused(self):
        s=self.ready();self.g.add("copy",self.folder,mine=True,appProperties=dict(self.g.files[s.home]["appProperties"]))
        with self.assertRaisesRegex(ValueError,"more than one"):self.make()
        self.g.files[self.folder]["trashed"]=True
        with self.assertRaisesRegex(ValueError,"trash"):self.make()
        self.g.files[self.folder].update(trashed=False,picked=False)
        with self.assertRaisesRegex(ValueError,"refused access"):self.make()
        with self.assertRaisesRegex(ValueError,"another folder"):stores.open_store({"type":"drive","path":"Z"*20},self.PROJECT)
    def test_many_files_and_begin_after_a_crash(self):
        s=self.make();self.g.fault("POST /drive/v3/files",None,"lose")
        with self.assertRaises(OSError):s.begin()
        s=self.make();ident=s.id;self.assertIsNotNone(ident);self.assertEqual(s.begin(),ident);self.assertEqual((len(self.files("store")),len(self.files("objects")),len(self.files("receipts"))),(1,1,1));self.g.page=2
        for n in range(5):p=self.root/str(n);p.write_bytes(bytes([n]));s.put(p,digest_bytes(bytes([n])),1,[None])
        s=self.make();self.assertTrue(all(s.has(digest_bytes(bytes([n])),1) for n in range(5)))
    def test_unexpected_answers(self):
        s=self.ready();real=net.request
        def other(method,url,**kw):
            a=real(method,url,**kw)
            if "uploadType=resumable" in url or (kw.get("params") or {}).get("uploadType")=="resumable":a.headers.replace_header("Location","https://evil.example/upload/")
            return a
        with patch.object(net,"request",other),self.assertRaisesRegex(ValueError,"upload address"):self.put(s)
        with patch.object(stores,"PART",1000),self.assertRaisesRegex(ValueError,"256 KiB"):self.put(s)

class ConnectTests(Fake,unittest.TestCase):
    def setUp(self):self.google()
    def test_existing_folder(self):
        r=self.connect(folder=f"https://drive.google.com/drive/folders/{self.folder}?usp=sharing");self.assertEqual((r["status"],r["folder"],r["made_by_app"]),("connected","My private folder",False));q=self.g.asked
        self.assertEqual({k:q.get(k) for k in ("scope","trigger_onepick","allow_folder_selection","file_ids","prompt","access_type","code_challenge_method","mimetypes")},{"scope":drive.SCOPE,"trigger_onepick":"true","allow_folder_selection":"true","file_ids":self.folder,"prompt":"consent","access_type":"offline","code_challenge_method":"S256","mimetypes":drive.FOLDER});self.assertTrue(q["redirect_uri"].startswith("http://127.0.0.1:"))
        self.assertEqual(self.files(),[]);self.assertNotIn("secret",json.dumps(r));self.assertNotIn(self.folder,json.dumps(r));s=drive.status();self.assertEqual((s["status"],s["folder"],s["project_folders"]),("ok","My private folder",[]));self.assertNotIn(self.folder,json.dumps(s))
        self.assertEqual(drive.disconnect()["permission_ended"],True);self.assertEqual((self.vault.d,self.g.refresh),({},{}));self.assertIn(self.other,self.g.files);self.assertEqual(drive.disconnect()["status"],"not_connected")
    def test_existing_folder_is_not_enough(self):
        self.g.writable=False
        with self.assertRaisesRegex(ValueError,"--own-folder"):self.connect()
        self.assertEqual((self.vault.d,self.files()),({},[]))
        for _ in range(2):self.assertEqual(self.connect(own=True,show=self.browser())["made_by_app"],True);self.assertNotIn("trigger_onepick",self.g.asked)
        self.assertEqual([f["name"] for f in self.files()],["ReverseForge"])
    def test_refused_sign_ins(self):
        second=self.g.add("second");doc=self.g.add("doc",None,b"x")
        for name,show,kw in (("nothing picked",self.browser(),{}),("two",self.browser(pick=[self.folder,second]),{}),("other",self.browser(pick=[second]),{"folder":self.folder}),("no folder",self.browser(pick=[doc]),{}),("denied",self.browser(deny=True),{}),("code",self.browser(pick=[self.folder],change={"code":"wrong"}),{}),("both",self.browser(),{"own":True,"folder":self.folder}),("link",self.browser(),{"folder":"https://example.com/"})):
            with self.subTest(name),self.assertRaises(ValueError):self.connect(show=show,**kw)
        self.g.scope+=" https://www.googleapis.com/auth/drive"
        with self.assertRaisesRegex(ValueError,"other permissions"):self.connect()
        self.assertEqual((self.vault.d,self.files()),({},[]))
    def test_foreign_requests_do_not_end_the_wait(self):
        def show(url):
            def go():
                good=self.g.browse(url,pick=[self.folder]);base=good.split("?")[0]
                for bad in (base+"favicon.ico",base+"?code=x&state=wrong",base+"?code=x"):
                    with contextlib.suppress(urllib.error.HTTPError):urllib.request.urlopen(bad,timeout=5)
                urllib.request.urlopen(good,timeout=5).read()
            threading.Thread(target=go,daemon=True).start()
        self.assertEqual(self.connect(show=show)["status"],"connected")
        with patch.object(drive.time,"monotonic",side_effect=[0,1,999]),self.assertRaisesRegex(ValueError,"in time"):drive.authorize(fake_google.CLIENT,pick=False,show=lambda u:None)
    def test_client_file(self):
        for d in ({"web":fake_google.CLIENT},{"installed":{"client_id":"x","client_secret":"y"*20}},{"installed":[]},{}):
            self.client.write_text(json.dumps(d))
            with self.assertRaisesRegex(ValueError,"Desktop app"):self.connect()
    def test_damaged_record(self):
        for v in ("x","{}",json.dumps({"client_id":"a","client_secret":"b","refresh_token":"c","folder":"'x","own":False})):
            self.vault.d["google-drive"]=v
            with self.assertRaisesRegex(ValueError,"damaged"):drive.connected()

class Project(Fake,unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name).resolve();self.p=self.root/"p";projects.init(self.p,"my-app","My App",authorized=True);(self.p/"inputs").mkdir(exist_ok=True);policy.configure(self.p,storage="manual")
        p=patch.object(stores,"PART",KIB);p.start();self.addCleanup(p.stop);self.google();self.connect()
    def item(self,path,data,kind="original"):p=self.p/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);return artifacts.add(self.p,path,authorized=True,origin="test",kind=kind)["id"]
    def store(self,*ids,dest="gdrive:"):r=artifacts.plan(self.p,dest,ids,authorized=True);return artifacts.run(self.p,r["plan"],authorized=True)

class TransferTests(Project):
    def test_whole_way(self):
        data=os.urandom(3*KIB+7);a=self.item("inputs/a.bin",data);b=self.item("inputs/b.bin",b"small");plan=artifacts.plan(self.p,"gdrive:",[a,b],authorized=True);self.assertEqual((plan["leaves_this_computer"],plan["cost"]["limit"],plan["parts"]),(True,0,5));text=(self.p/plan["plan"]).read_text()
        for x in ("secret","token"):self.assertNotIn(x,text)
        self.assertEqual(artifacts.run(self.p,plan["plan"],authorized=True,max_parts=2)["status"],"paused");r=artifacts.run(self.p,plan["plan"],authorized=True);self.assertEqual((r["status"],r["parts_kept"],r["parts_copied"]),("complete",2,3))
        home=self.files("store")[0];self.assertEqual((home["name"],home["parents"]),(f"my-app ({projects.status(self.p)['project_id'][:8]})",[self.folder]));m=json.loads(self.files("manifest")[-1]["data"]);self.assertEqual(sorted((f["id"],f["path"]) for f in m["files"]),sorted([(a,"inputs/a.bin"),(b,"inputs/b.bin")]));self.assertEqual(len(self.files("receipt")),1)
        r=artifacts.fetch(self.p,"gdrive:",a,authorized=True,max_parts=1);self.assertEqual(r["status"],"paused");r=artifacts.fetch(self.p,"gdrive:",a,authorized=True);self.assertEqual((r["path"],r["parts_kept"]),(f"runs/cache/{a}/a.bin",1));self.assertEqual((self.p/r["path"]).read_bytes(),data)
        c=self.item("inputs/c.bin",b"third");self.store(c);self.assertEqual([len(json.loads(f["data"])["files"]) for f in self.files("manifest")],[2,3])
    def test_plan_cannot_be_moved_to_another_provider(self):
        a=self.item("inputs/a.bin",b"abc");p=self.p/artifacts.plan(self.p,"gdrive:",[a],authorized=True)["plan"];good=json.loads(p.read_text())
        from reverseforge.evidence import digest_object
        for f in (lambda d:d["destination"].update(type="folder"),lambda d:d["destination"].update(type="s3"),lambda d:d["destination"].update(type=["drive"]),lambda d:d["destination"].update(path="' or '"),lambda d:d["cost"].update(estimate=1),lambda d:d.update(cost=stores.FolderStore.cost)):
            d=json.loads(json.dumps(good));f(d);d.pop("plan_id");d["plan_id"]=digest_object(d);q=self.p/f"private/transfers/{d['plan_id'][:16]}.json";q.write_text(json.dumps(d))
            with self.assertRaises(ValueError):artifacts.run(self.p,q.relative_to(self.p),authorized=True)
        self.assertEqual(self.files(),[])
    def test_pilot_script(self):
        s=importlib.util.spec_from_file_location("drive_pilot",HERE.parent/"scripts/drive-pilot.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);r=m.pilot(4*KIB+3,log=lambda _:None);self.assertEqual(len(r["steps"]),6);self.assertFalse(any(f["trashed"] for f in self.files("store")));m.pilot(4*KIB+3,log=lambda _:None,trash=True);self.assertEqual(sum(f["trashed"] for f in self.files("store")),1)
        # A failure says what went wrong, also if the cleanup fails too, and shows nothing private.
        lines=[];self.g.damage="manifest";self.g.fault("PATCH",*[(403,"insufficientFilePermissions")]*3)
        with self.assertRaisesRegex(ValueError,"recorded hash"):m.pilot(4*KIB+3,log=lines.append,trash=True)
        text="\n".join(lines);self.assertIn("by hand",text)
        for x in ("secret",self.folder,"My private folder","upload_id",str(self.home)):self.assertNotIn(x,text)

class CacheTests(Project):
    def setUp(self):
        super().setUp();self.a=self.item("inputs/a.bin",b"A"*100);self.job="runs/jobs/J-"+"0"*24+"/out/r.bin";self.b=self.item(self.job,b"B"*200,"derived");self.c=self.item("runs/mine/note.bin",b"C"*300,"derived");self.store(self.a,self.b,self.c);r=artifacts.fetch(self.p,"gdrive:",self.a,authorized=True);self.cache=r["path"];os.utime(self.p/self.cache,(1,1))
    def clean(self,n=0,apply=True):
        """Preview and approval in one step. Files that the preview keeps are listed too."""
        r=cache.preview(self.p,"gdrive:",max_bytes=n,authorized=True)
        if not apply or not r["approve"]:return {**r,"removed":[]}
        a=cache.apply(self.p,r["approve"],authorized=True);return {**a,"kept":r["kept"]+a["kept"],"bytes_before":r["bytes_before"],"bytes_after":r["bytes_before"]-a["bytes_removed"]}
    def there(self):return [x for x in ("inputs/a.bin",self.cache,self.job,"runs/mine/note.bin") if (self.p/x).exists()]
    def test_only_managed_files_oldest_first(self):
        r=self.clean(apply=False);self.assertEqual([x["path"] for x in r["would_remove"]],[self.cache,self.job]);self.assertEqual(len(self.there()),4);self.assertEqual(self.clean(300)["removed"],[]);r=self.clean(200);self.assertEqual((r["bytes_before"],r["bytes_after"],[x["path"] for x in r["removed"]]),(300,200,[self.cache]))
        self.assertEqual(self.clean()["status"],"ok");self.assertEqual(self.there(),["inputs/a.bin","runs/mine/note.bin"]);self.assertEqual(artifacts.fetch(self.p,"gdrive:",self.b,self.job,authorized=True)["status"],"restored");self.assertEqual((self.p/self.job).read_bytes(),b"B"*200)
        with self.assertRaises(ValueError):cache.preview(self.p,"gdrive:",max_bytes=0,authorized=False)
    def test_stored_copy_is_checked_now(self):
        for f in self.files("object"):
            if len(f["data"])==200:f["data"]=b"X"*200
        r=self.clean();self.assertEqual((r["status"],[x["path"] for x in r["kept"]]),("ok",[self.job]));self.assertIn(self.job,self.there())
        for f in self.files("object"):f["trashed"]=True
        artifacts_=self.clean();self.assertEqual(artifacts_["removed"],[])
    def test_copy_moved_in_drive_after_listing(self):
        # The content is still in Drive, but the store would not find it again.
        real=drive.DriveStore.verify
        for n,change in enumerate((lambda f:f.update(parents=[self.folder]),lambda f:f.update(name="renamed"),lambda f:f.update(appProperties={}),lambda f:f.update(trashed=True))):
            before={f["id"]:dict(f) for f in self.files("object")}
            def moved(s,sha,size):
                for f in self.files("object"):change(f)
                return real(s,sha,size)
            with self.subTest(n),patch.object(drive.DriveStore,"verify",moved):self.assertEqual(self.clean()["removed"],[]);self.assertEqual(len(self.there()),4)
            for i,f in before.items():self.g.files[i].update(f)
        self.assertEqual(len(self.clean()["removed"]),2)
    def test_copy_removed_from_drive_after_listing(self):
        real=drive.DriveStore.verify
        def gone(s,sha,size):
            for f in self.files("object"):self.g.files.pop(f["id"])
            return real(s,sha,size)
        with patch.object(drive.DriveStore,"verify",gone):self.assertEqual(self.clean()["removed"],[])
        self.assertEqual(len(self.there()),4)
    def spec(self):return jobs.describe(self.p,"inspect",[self.b],mode="local")
    def test_job_submitted_during_the_remote_check(self):
        # The submission arrives while Google is asked, and while the last look at the file happens.
        q=jobs.Queue(self.p);spec=self.spec();real=drive.DriveStore.verify
        def verify(s,sha,size):
            ok=real(s,sha,size)
            if size==200:self.assertEqual(q.submit(spec)["status"],"queued")
            return ok
        with patch.object(drive.DriveStore,"verify",verify):r=self.clean()
        self.assertEqual(([x["path"] for x in r["removed"]],[x["path"] for x in r["kept"]]),([self.cache],[self.job]));self.assertIn(self.job,self.there());self.assertIn("inputs/a.bin",self.there());self.assertEqual(worker.work(self.p,location="local",authorized=True,keep_free=0,log=lambda _:None)["status"],"ok")
    def test_submission_waits_for_the_removal(self):
        # A submission that starts between the last look and the removal gets its turn afterwards, and is refused.
        q=jobs.Queue(self.p);spec=self.spec();real=Path.unlink;got=[];threads=[]
        def submit():
            try:got.append(q.submit(spec))
            except ValueError as e:got.append(str(e))
        def unlink(p,*a,**kw):
            if p.name=="r.bin":t=threading.Thread(target=submit);threads.append(t);t.start();t.join(0.5);self.assertEqual(got,[])
            return real(p,*a,**kw)
        with patch.object(Path,"unlink",unlink):self.clean()
        for t in threads:t.join(20)
        self.assertEqual(len(got),1);self.assertIn("transfer-fetch",got[0]);self.assertEqual(q.list(),[]);self.assertNotIn(self.job,self.there());artifacts.fetch(self.p,"gdrive:",self.b,self.job,authorized=True);self.assertEqual(q.submit(spec)["status"],"queued")
    def test_retry_needs_its_input(self):
        q=jobs.Queue(self.p);spec=self.spec();q.submit(spec);q.cancel(spec["job_id"]);self.clean()
        with self.assertRaisesRegex(ValueError,"transfer-fetch"):q.retry(spec["job_id"])
        self.assertEqual(q.show(spec["job_id"])["state"],"cancelled")
    def test_preview_makes_no_queue(self):self.clean(apply=False);self.assertFalse((self.p/jobs.QUEUE).exists())
    def test_file_that_cannot_be_removed(self):
        with patch.object(Path,"unlink",side_effect=PermissionError("in use")):r=self.clean()
        self.assertEqual((r["status"],r["removed"],len(r["kept"])),("incomplete",[],2))
    def test_changed_and_used_files_stay(self):
        (self.p/self.cache).write_bytes(b"Z"*100);q=jobs.Queue(self.p);q.submit(jobs.describe(self.p,"inspect",[self.b],mode="local"));r=self.clean();self.assertEqual((r["removed"],sorted(x["reason"] for x in r["kept"])),([],["a waiting or running job reads it","it differs from the register"]));self.assertEqual(len(self.there()),4)
    def test_folder_store_works_too(self):
        d=self.root/"disk";d.mkdir();self.store(self.a,self.b,dest=d);self.assertEqual(len(cache.apply(self.p,cache.preview(self.p,d,max_bytes=0,authorized=True)["approve"],authorized=True)["removed"]),2);self.assertTrue((d/"manifest.json").is_file())
    def test_result_of_a_cleaned_job(self):
        q=jobs.Queue(self.p);spec=jobs.describe(self.p,"inspect",[self.a],mode="local");q.submit(spec);self.assertEqual(worker.work(self.p,location="local",authorized=True,keep_free=0,log=lambda _:None)["status"],"ok");out=next(x for x in (self.p/"runs/jobs"/spec["job_id"]/"out").rglob("*") if x.is_file());i=artifacts.add(self.p,out.relative_to(self.p).as_posix(),authorized=True,origin="job",kind="derived")["id"];self.store(i);self.clean();self.assertFalse(out.exists());o=io.StringIO()
        with contextlib.redirect_stdout(o):self.assertEqual(cli.main(["job-show",str(self.p),spec["job_id"]]),1)
        self.assertIn("fetched again",o.getvalue());artifacts.fetch(self.p,"gdrive:",i,out.relative_to(self.p).as_posix(),authorized=True);worker.check_result(self.p,spec["job_id"],spec)

class CredentialTests(unittest.TestCase):
    GOOD={"gemini":"original-test-key-000000000","nexus":"originaltestkey0000000000==","github":"github_pat_"+"0"*30}
    def cli(self,*a,stdin=""):
        o,e=io.StringIO(),io.StringIO()
        with contextlib.redirect_stdout(o),contextlib.redirect_stderr(e),patch.object(sys,"stdin",io.StringIO(stdin)):
            try:code=cli.main(list(a))
            except SystemExit as x:code=x.code
        return code,o.getvalue()+e.getvalue()
    def test_commands_never_show_values(self):
        m=Memory()
        with patch.object(credentials,"backend",lambda:m):
            for n,v in self.GOOD.items():code,out=self.cli("credential-set",n,"--stdin",stdin=v+"\n");self.assertEqual(code,0);self.assertNotIn(v,out)
            code,out=self.cli("credential-list");self.assertTrue(json.loads(out)["credentials"]["github"]["set"]);self.assertFalse(any(v in out for v in self.GOOD.values()))
            for n,v in (("github","ghp_"+"0"*36),("gemini","short"),("nexus","has space "*4),("github",""),("gemini","x"*3000)):
                code,out=self.cli("credential-set",n,"--stdin",stdin=v+"\n");self.assertEqual(code,2);self.assertNotIn(v or "\0",out)
            self.assertEqual(m.d,self.GOOD);self.assertEqual(self.cli("credential-delete","nexus")[0],0);self.assertNotIn("nexus",m.d)
    def test_check_asks_without_showing(self):
        m=Memory();m.d=dict(self.GOOD);asked=[]
        def request(method,url,headers=None,**kw):asked.append((method,url,headers));return net.Answer(answer,{},b"")
        with patch.object(credentials,"backend",lambda:m),patch.object(net,"request",request):
            for answer,text,code in ((200,"accepted",0),(401,"refused",1),(500,"no clear",1)):
                for n in self.GOOD:c,out=self.cli("credential-check",n,"--allow-network");self.assertEqual(c,code);self.assertIn(text,out);self.assertNotIn(m.d[n],out)
            self.assertEqual(self.cli("credential-check","gemini")[0],2)
        self.assertTrue(all(a[0]=="GET" and not any(v in a[1] for v in self.GOOD.values()) for a in asked));self.assertEqual(len(asked),9)
    def test_no_store_means_nothing_is_saved(self):
        with patch.dict(os.environ),patch.object(credentials.sys,"platform","linux"),patch.object(credentials.shutil,"which",return_value=None):
            os.environ.pop(credentials.FOLDER,None);code,out=self.cli("credential-set","nexus","--stdin",stdin=self.GOOD["nexus"]);self.assertEqual(code,2);self.assertIn("No credential store",out);self.assertIsNone(credentials.find("nexus"));self.assertIsNone(credentials.overview()["store"])
    def test_mounted_secrets_are_only_read(self):
        with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{credentials.FOLDER:t}):
            (Path(t)/"github").write_text(self.GOOD["github"]+"\n");self.assertEqual((credentials.get("github"),credentials.get("nexus")),(self.GOOD["github"],None))
            with self.assertRaisesRegex(ValueError,"only read"):credentials.put("nexus",self.GOOD["nexus"])
            with self.assertRaises(ValueError):credentials.get("../github")
            self.assertNotIn(credentials.FOLDER,worker._ENV)
    @unittest.skipIf(os.name=="nt","POSIX script")
    def test_secret_tool_gets_the_value_on_standard_input(self):
        with tempfile.TemporaryDirectory() as t:
            tool=Path(t)/"secret-tool";tool.write_text(f'#!/bin/sh\necho "$@" >> {t}/args\ncase $1 in store) cat > {t}/value;; lookup) cat {t}/value 2>/dev/null || exit 1;; clear) rm -f {t}/value;; esac\n');tool.chmod(0o755)
            with patch.dict(os.environ,{"PATH":t+os.pathsep+os.environ["PATH"]}),patch.object(credentials.sys,"platform","linux"):
                os.environ.pop(credentials.FOLDER,None);self.assertIsNone(credentials.get("nexus"));credentials.put("nexus",self.GOOD["nexus"]);self.assertEqual(credentials.get("nexus"),self.GOOD["nexus"]);self.assertNotIn(self.GOOD["nexus"],(Path(t)/"args").read_text());self.assertTrue(credentials.delete("nexus"));self.assertFalse(credentials.delete("nexus"))
    def real(self):
        """Save, read, replace and delete in the real store of this computer, under a name of its own."""
        name="test-"+uuid.uuid4().hex
        with patch.dict(os.environ),patch.dict(credentials.KNOWN,{name:("test value",None,None)}):
            os.environ.pop(credentials.FOLDER,None);self.assertIsNone(credentials.get(name))
            try:
                for v in ("a"*credentials.MAX,json.dumps({"k":"v \u00e9"},ensure_ascii=False)):credentials.put(name,v);self.assertEqual(credentials.get(name),v)
            finally:self.assertTrue(credentials.delete(name))
            self.assertIsNone(credentials.get(name))
    @unittest.skipUnless(os.name=="nt","Windows Credential Manager")
    def test_real_windows_store(self):self.real()
    @unittest.skipUnless(os.environ.get("REVERSEFORGE_TEST_KEYRING"),"needs a desktop keyring; see scripts/verify-keyring.sh")
    def test_real_linux_keyring(self):self.real()

class NetTests(unittest.TestCase):
    def test_certificates_are_checked(self):
        import ssl
        c=net._trust();self.assertEqual((c.verify_mode,c.check_hostname),(ssl.CERT_REQUIRED,True));self.assertIs(c,net._trust())
    def test_only_known_services(self):
        for u in ("http://www.googleapis.com/x","https://www.googleapis.com.evil.example/x","https://www.googleapis.com@evil.example/","https://evil.example/","file:///etc/passwd"):
            with self.subTest(u),self.assertRaisesRegex(ValueError,"not on the list"):net.request("GET",u)
    def test_redirects_and_limits(self):
        from http.server import BaseHTTPRequestHandler,HTTPServer
        hits=[]
        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                hits.append(self.path)
                if self.path=="/r":self.send_response(302);self.send_header("Location","/secret");self.send_header("Content-Length","0");self.end_headers();return
                self.send_response(200);self.send_header("Content-Length","100" if self.path=="/short" else "20");self.end_headers();self.wfile.write(b"x"*20)
            def log_message(self,*a):pass
        s=HTTPServer(("127.0.0.1",0),H);threading.Thread(target=s.serve_forever,args=(0.02,),daemon=True).start();self.addCleanup(s.server_close);self.addCleanup(s.shutdown);u=f"http://127.0.0.1:{s.server_port}"
        with patch.object(net,"ORIGINS",{u}),patch.dict(os.environ,{"NO_PROXY":"127.0.0.1","no_proxy":"127.0.0.1"}):
            self.assertEqual(net.request("GET",u+"/r").status,302);self.assertEqual(hits,["/r"]);self.assertEqual(net.request("GET",u+"/a",cap=20).body,b"x"*20)
            with self.assertRaises(ValueError):net.request("GET",u+"/a",cap=19)
            with self.assertRaises(net.Unreachable):net.request("GET",u+"/short")

if __name__=="__main__":unittest.main()
