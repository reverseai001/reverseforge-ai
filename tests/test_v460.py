"""Version 4.6: keys of services, saved by the window, and the sources of mods that need one. Every service here is a stand-in."""
import contextlib
import io
import json
import contextlib
import hashlib
import io
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs,urlsplit
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from reverseforge import agentsetup,artifacts,credentials,drive,gamefind,mod_scout,modsearch as m,moves,net,projects,research,stores,studio
import test_v28
KEYS={"curseforge":"$2a$10$"+"Abc./def"*6,"modio":"0a"*16,"steam":"0A"*16,"nexus":"nexuskey"*8,"github":"github_pat_"+"a"*40}
class Store:
    type="Test Store"
    def __init__(self,**v):self.v=dict(v);self.asked=0
    def get(self,k):self.asked+=1;return self.v.get(k)
    def set(self,k,v):self.v[k]=v
    def delete(self,k):del self.v[k]

class Base(unittest.TestCase):
    def setUp(self):
        self.store=Store();self.sent=[];credentials._kept.clear();mod_scout._public.clear();m._cache.clear()
        for p in (patch.object(credentials,"backend",lambda:self.store),patch.object(mod_scout,"build_opener",lambda *_:SimpleNamespace(open=self.open))):p.start();self.addCleanup(p.stop)
        self.addCleanup(credentials._kept.clear);self.addCleanup(mod_scout._public.clear);self.addCleanup(m._cache.clear)
    def open(self,req,timeout=None):
        u=urlsplit(req.full_url);self.sent.append(SimpleNamespace(host=u.hostname,path=u.path,q={k:v[0] for k,v in parse_qs(u.query).items()},head={k.lower():v for k,v in req.header_items()}));a=self.answer(self.sent[-1])
        if isinstance(a,int):raise HTTPError(req.full_url,a,"no",{},io.BytesIO(b"{}"))
        return contextlib.closing(io.BytesIO(json.dumps(a).encode()))
    def find(self,answer,source,game,**q):self.answer=answer;return m.search({"sources":{source:game},**q},allow_network=True)

CF={"id":7,"name":"HUD plus","slug":"hud","links":{"websiteUrl":"https://www.curseforge.com/minecraft/mc-mods/hud"},"summary":"Shows health","downloadCount":90,"thumbsUpCount":4,"categories":[{"name":"Map"}],"authors":[{"name":"Ana"}],"logo":{"thumbnailUrl":"https://media.forgecdn.net/a.png"},"dateCreated":"2026-01-01T00:00:00Z","dateModified":"2026-02-01T00:00:00Z","latestFilesIndexes":[{"gameVersion":"1.21","modLoader":4},{"gameVersion":"1.21","modLoader":6},{"gameVersion":"1.20"}]}
class Sources(Base):
    def test_without_a_key_nothing_is_asked(self):
        for p,g in (("curseforge","432"),("modio","1"),("steam","4000")):
            r=self.find(None,p,g);self.assertEqual((r["results"],r["sources"][0]["status"]),([],"needs_key"))
        self.assertEqual(self.sent,[])
    def test_curseforge(self):
        self.store.v=dict(KEYS)
        def site(x):
            if x.path=="/v1/categories":return {"data":[{"id":6,"name":"Mods","isClass":True},{"id":420,"name":"Map","isClass":False}]}
            return {"data":[CF,{**CF,"id":8,"links":{"websiteUrl":"https://evil.example/a"}},{**CF,"id":9,"isAvailable":False},{**CF,"id":10,"latestFilesIndexes":[]}],"pagination":{"totalCount":300}}
        r=self.find(site,"curseforge","432",text="hud",game_version="1.21",loader="fabric",categories={"curseforge":["Map"]},page=2,per_page=10,sort="downloads");a=self.sent[-1];s=r["sources"][0]
        self.assertEqual((a.host,a.path,a.q),("api.curseforge.com","/v1/mods/search",{"gameId":"432","index":"10","pageSize":"10","sortField":"6","sortOrder":"desc","searchFilter":"hud","gameVersion":"1.21","categoryIds":"[420]"}));self.assertEqual(a.head["x-api-key"],KEYS["curseforge"])
        self.assertEqual([(x["id"],x["author"],x["downloads"],x["game_versions"],x["loaders"],x["license"]) for x in r["results"]],[("7","Ana",90,["1.21","1.20"],["fabric","neoforge"],None)])
        self.assertEqual((s["status"],s["total"],s["more"],s["filters"]["loader"],s["filters"]["categories"],s["coverage"]),("ok",300,True,"local","server","page"))
        n=len(self.sent);self.assertEqual(self.find(site,"curseforge","432",categories={"curseforge":["Nothing"]})["results"],[]);self.assertEqual(len(self.sent),n)
    def test_modio(self):
        self.store.v=dict(KEYS);row={"id":5,"name":"HUD","profile_url":"https://mod.io/g/some/m/hud","summary":"s","submitted_by":{"username":"Ana"},"logo":{"thumb_320x180":"https://thumb.modcdn.io/a.png"},"tags":[{"name":"UI"}],"stats":{"downloads_total":9,"subscribers_total":3,"ratings_positive":2},"date_live":5,"date_updated":6,"modfile":{"version":"1.0","filesize":77},"maturity_option":0}
        r=self.find(lambda x:{"data":[row,{**row,"id":6,"maturity_option":2},{**row,"id":7,"profile_url":None}],"result_total":3},"modio","12",text="hud",sort="updated",period={"of":"updated","from":3});a=self.sent[0]
        self.assertEqual((a.host,a.path,a.q),("api.mod.io","/v1/games/12/mods",{"_limit":"20","_offset":"0","_sort":"-date_updated","_q":"hud","date_updated-min":"3","api_key":KEYS["modio"]}))
        self.assertEqual([(x["id"],x["downloads"],x["subscribers"],x["likes"],x["size"],x["tags"]) for x in r["results"]],[("5",9,3,2,77,["UI"])])
    def test_steam_counts_subscribers_and_not_downloads(self):
        self.store.v=dict(KEYS);row={"publishedfileid":"123","title":"HUD","short_description":"s","preview_url":"https://images.steamusercontent.com/ugc/1/","tags":[{"tag":"ui","display_name":"UI"}],"subscriptions":50,"vote_data":{"votes_up":5},"time_created":1,"time_updated":2,"file_size":"4096"}
        r=self.find(lambda x:{"response":{"total":1,"publishedfiledetails":[row,{**row,"publishedfileid":"../x"},{**row,"banned":True}]}},"steam","4000",text="hud");a=self.sent[0];x,=r["results"]
        self.assertEqual((a.host,a.q["query_type"],a.q["search_text"],a.q["appid"],a.head["x-webapi-key"]),("api.steampowered.com","12","hud","4000",KEYS["steam"]));self.assertNotIn("key",a.q)
        self.assertEqual((x["url"],x["downloads"],x["subscribers"],x["likes"],x["size"]),("https://steamcommunity.com/sharedfiles/filedetails/?id=123",None,50,5,4096))
        self.assertEqual(self.find(lambda x:{"response":{"total":0}},"steam","4001")["sources"][0]["status"],"ok")
    def test_a_refused_key_is_named_and_never_shown(self):
        self.store.v=dict(KEYS)
        for p in m.KEYED:
            for code in (401,403):
                m._cache.clear();s=self.find(lambda x:code,p,"5")["sources"][0];self.assertEqual(s["status"],"key_refused");self.assertNotIn(KEYS[p],json.dumps(s))
            self.assertEqual(self.find(lambda x:{"data":7},p,"6")["sources"][0]["status"],"unavailable")
    def test_games(self):
        def site(x):
            if x.host=="api.curseforge.com":i=int(x.q["index"]);return {"data":[{"id":1000+i+n,"name":f"Game {i+n}"} for n in range(50)] if i==0 else [{"id":432,"name":"Minecraft"}]}
            if x.host=="api.mod.io":return {"data":[{"id":3,"name":"Minecraft"}]}
            return 500
        self.answer=site;own={"games":[{"store":"steam","store_id":"77","title":"Minecraft Dungeons"},{"store":"gog","store_id":"78","title":"Minecraft"}]}
        with patch.object(m,"_post",side_effect=ValueError("HTTP 500; no")),patch.object(gamefind,"installed",return_value=own) as local:
            r=m.games("Minecraft",allow_network=True);self.assertEqual(r["needs_key"],["curseforge","modio","steam"]);self.assertEqual({s["provider"] for s in r["sources"]},set(m.SOURCES)-set(m.KEYED));credentials._kept.clear();self.store.v=dict(KEYS)
            r={s["provider"]:s for s in m.games("Minecraft",allow_network=True)["sources"]};self.assertEqual((r["curseforge"]["match"],r["modio"]["match"],r["steam"]["games"]),("432","3",[]));local.assert_not_called();m._cache.clear()
            r={s["provider"]:s for s in m.games("Minecraft",installed=True,allow_network=True)["sources"]};self.assertEqual(r["steam"]["match"],"77")
    def test_the_words_for_the_person_name_where_a_search_goes(self):
        self.assertNotIn("CurseForge",research.places("mods"));credentials._kept.clear();self.store.v=dict(KEYS);self.assertEqual(research.places("mods")[-3:],["CurseForge","mod.io","Steam Workshop"])

class GitHub(Base):
    """The token of the person gives more requests. It never opens what only this person can see."""
    def test_searches_stay_public(self):
        self.answer=lambda x:{"total_count":0,"items":[]};self.find(self.answer,"github","Some Game",text="hud");self.assertNotIn("authorization",self.sent[0].head);self.assertNotIn("is:public",self.sent[0].q["q"]);credentials._kept.clear();m._cache.clear();self.store.v=dict(KEYS)
        self.find(self.answer,"github","Some Game",text="hud");self.assertEqual(self.sent[1].head["authorization"],"Bearer "+KEYS["github"]);self.assertTrue(self.sent[1].q["q"].endswith(" is:public"))
    def test_a_private_repository_is_asked_without_the_token(self):
        self.store.v=dict(KEYS);asked=[]
        def request(method,url,**kw):asked.append(url);return net.Answer(200,{},json.dumps({"private":url.endswith("secret")}).encode()) if hasattr(net,"Answer") else SimpleNamespace(status=200,headers={},body=json.dumps({"private":url.endswith("secret")}).encode())
        with patch.object(net,"request",request):
            self.assertEqual(mod_scout.github("/repos/me/secret/releases")[1],{});self.assertIn("Authorization",mod_scout.github("/repos/a/open/readme")[1]);mod_scout.github("/repos/a/open");self.assertEqual(len(asked),2);self.assertEqual(mod_scout.github("/user/repos")[1],{})
        with patch.object(net,"request",side_effect=OSError("x")):self.assertEqual(mod_scout.github("/repos/b/c")[1],{})
    def test_research_uses_the_same_rule(self):
        self.store.v=dict(KEYS);seen=[]
        def request(method,url,params=None,headers=None,**kw):seen.append((url,params,headers));return SimpleNamespace(status=401,headers={},body=b"{}")
        with patch.object(net,"request",request),self.assertRaisesRegex(ValueError,"does not accept the saved key"):research._get("api.github.com","/search/repositories",{"q":"a"})
        self.assertEqual((seen[0][1],seen[0][2]["Authorization"]),({"q":"a is:public"},"Bearer "+KEYS["github"]))
        with patch.object(net,"request",request),self.assertRaisesRegex(ValueError,"HTTP 401$"):research._get("pypi.org","/a")
        self.assertNotIn("Authorization",seen[-1][2])

class Keys(Base):
    def call(self,method,**p):return studio.answer(self.s,json.dumps({"id":1,"method":method,"params":{**p,"confirmed":True} if studio.METHODS[method].changes else p}))
    def setUp(self):
        super().setUp();t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.home=Path(t.name);p=patch.dict("os.environ",{"REVERSEFORGE_HOME":t.name});p.start();self.addCleanup(p.stop);self.s=studio.Service(self.home)
    def test_a_key_goes_in_and_never_out(self):
        out=[]
        for k,v in KEYS.items():
            out+=[self.call("credentials.save",service=k,value=v)];self.assertEqual(out[-1]["result"],{"status":"saved","saved_in":"Test Store"});self.assertEqual(self.store.v[k],v)
        out+=[self.call("credentials.status"),self.call("credentials.save",service="modio",value=KEYS["steam"]+"!"),self.call("credentials.save",service="google-drive",value="x"),self.call("credentials.save",service="steam",value="a\nb")]
        self.assertEqual([x["error"]["code"] for x in out[-3:]],["invalid"]*3);self.assertTrue(out[-4]["result"]["credentials"]["steam"]["set"])
        def refuse(method,url,params=None,headers=None,**kw):self.sent.append((url,params,headers));return SimpleNamespace(status=403,headers={},body=b"{}")
        with patch.object(net,"request",refuse):
            for k in KEYS:out.append(self.call("credentials.check",service=k));self.assertEqual(out[-1]["result"],{"status":"refused","limits":[]})
        with patch.object(net,"request",side_effect=OSError(5,"broken")):out.append(self.call("credentials.check",service="modio"));self.assertEqual(out[-1]["error"]["code"],"system")
        out+=[self.call("credentials.remove",service="steam"),self.call("credentials.remove",service="steam")];self.assertEqual([x["result"]["status"] for x in out[-2:]],["removed","was_not_set"])
        text=json.dumps(out)+"".join(p.read_text(encoding="utf-8",errors="replace") for p in self.home.rglob("*") if p.is_file())
        for v in KEYS.values():self.assertNotIn(v,text);self.assertNotIn(json.dumps(v)[1:-1],text)
    def test_limits_are_only_what_the_service_says(self):
        self.store.v=dict(KEYS);say=lambda body,**head:patch.object(net,"request",return_value=SimpleNamespace(status=200,headers=head,body=body))
        with say(json.dumps({"resources":{"search":{"limit":30,"remaining":29,"reset":1800000000},"core":{"limit":5000}}}).encode()):self.assertEqual(credentials.probe("github"),{"status":"accepted","limits":[{"what":"search","limit":30,"left":29,"reset":1800000000}]})
        with say(b'{"is_premium":false}',**{"x-rl-daily-limit":"20000","x-rl-daily-remaining":"19999","x-rl-daily-reset":"2026-12-30"}):self.assertEqual(credentials.probe("nexus"),{"status":"accepted","limits":[{"what":"daily","limit":20000,"left":19999,"reset":"2026-12-30"}],"premium":False})
        for body in (b"[]",b"x",b'{"resources":7}'):
            with say(body):self.assertEqual(credentials.probe("github"),{"status":"accepted","limits":[]})
    def test_a_search_does_not_ask_the_store_each_time(self):
        self.store.v=dict(KEYS);[credentials.saved("github") for _ in range(9)];self.assertEqual(self.store.asked,1);credentials.put("github","github_pat_"+"b"*40);self.assertEqual(credentials.saved("github"),"github_pat_"+"b"*40);credentials.delete("github");self.assertIsNone(credentials.saved("github"))
        def none():raise credentials.NoStore("no")
        credentials._kept.clear()
        with patch.object(credentials,"backend",none):self.assertIsNone(credentials.saved("github"))
    def test_the_window_knows_each_service_and_its_page_opens(self):
        js=(HERE.parent/"studio/ui/integrations.js").read_text(encoding="utf-8");rust=(HERE.parent/"studio/src-tauri/src/main.rs").read_text(encoding="utf-8");n,sites=re.search(r"const SITES: \[&str; (\d+)\] = (\[.+?\]);",rust).groups();sites=json.loads(sites);self.assertEqual(int(n),len(sites))
        self.assertEqual(set(re.findall(r"^  (\w+): \{ title:",js,re.M)),set(credentials.KNOWN)-{"google-drive"})
        for u in re.findall(r'page: "([^"]+)"',js):self.assertIn(urlsplit(u).hostname,sites)
        for u in ("https://steamcommunity.com/sharedfiles/filedetails/?id=1","https://www.curseforge.com/minecraft/mc-mods/hud","https://mod.io/g/a/m/b"):self.assertEqual(mod_scout._safe_url(u),u);self.assertIn(urlsplit(u).hostname,sites)
        for u in ("https://steamcommunity.com/sharedfiles/filedetails/?id=1&a=b","https://steamcommunity.com/openid/login?x=1"):
            with self.assertRaises(ValueError):mod_scout._safe_url(u)

class Drive(unittest.TestCase,test_v28.Fake):
    """The window's way to Drive, against the stand-in for Google of test_v28."""
    PART=256*1024
    def setUp(self):
        self.google();p=patch.object(stores,"PART",self.PART);p.start();self.addCleanup(p.stop);t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name).resolve()/"p";projects.init(self.root,"demo","Demo",authorized=True)
        with patch.dict("os.environ",{"REVERSEFORGE_HOME":str(self.home)}):self.s=studio.Service(studio.Register(self.home/"home"));self.pid=self.s.projects.add(self.root)
        self.addCleanup(self.s.close);self.m=self.s.moves
    def call(self,method,**p):r=studio.answer(self.s,json.dumps({"id":1,"method":method,"params":{**p,"confirmed":True} if studio.METHODS[method].changes else p}));return r.get("result") or r["error"]
    def wait(self):
        self.m.thread.join(30);self.assertFalse(self.m.busy());return self.call("drive.now",project=self.pid)
    def file(self,name="a.bin",parts=4):
        p=self.root/"inputs"/name;p.parent.mkdir(exist_ok=True);n=parts*self.PART;p.write_bytes((name.encode()*n)[:n]);return artifacts.add(self.root,f"inputs/{name}",authorized=True,origin="test")["id"]
    def sign_in(self,show=None,own=True):
        with patch.object(moves.webbrowser,"open",show or self.browser(pick=[] if own else [self.folder])):r=self.call("drive.connect",client=str(self.client),own=own);self.assertEqual(r,{"status":"started"});return self.wait()
    def ready(self):self.sign_in();self.call("projects.storage",project=self.pid,storage="manual")
    def objects(self):return [f for f in self.g.files.values() if f["appProperties"].get("rfKind")=="object"]
    def test_sign_in(self):
        self.assertEqual(self.call("drive.now"),{"what":None,"state":"idle","unfinished":None});self.assertEqual(self.call("drive.connect",client=str(self.root/"project.json"),own=True)["code"],"invalid");self.assertIsNone(self.m.thread)
        r=self.sign_in(own=False);self.assertEqual((r["state"],r["folder"],r["made_by_app"],r["url"]),("done","My private folder",False,None));self.assertTrue(self.call("drive.status")["connected"]);self.assertNotIn("refresh",json.dumps(r))
        self.assertEqual(self.call("drive.disconnect")["status"],"disconnected");self.assertFalse(self.call("drive.status")["connected"]);self.assertTrue(self.g.files[self.folder])
    def test_sign_in_refused_or_given_up(self):
        r=self.sign_in(show=self.browser(deny=True));self.assertEqual(r["state"],"failed");self.assertIn("Nothing was saved",r["error"])
        # The browser does not open: the window shows the address, and the person gives up.
        self.assertEqual(self.m.connect(str(self.client),True,lambda u:False)["status"],"started");end=time.monotonic()+10
        while not (n:=self.call("drive.now")).get("url") and time.monotonic()<end:time.sleep(.01)
        self.assertTrue(n["url"].startswith(drive.AUTH));self.assertEqual(self.call("drive.connect",client=str(self.client),own=True)["code"],"invalid");self.assertEqual(self.call("drive.disconnect")["code"],"invalid")
        self.assertEqual(self.call("drive.stop")["status"],"stopping");self.assertEqual(self.wait()["state"],"stopped");self.assertEqual(self.call("drive.stop")["status"],"nothing_to_stop");self.assertEqual(self.vault.d,{})
    def test_exact_list_then_progress_and_no_second_copy(self):
        self.sign_in();a,b=self.file(),self.file("b.bin",2);self.assertIn("local-only",self.call("drive.plan",project=self.pid,files=[a])["message"]);self.call("projects.storage",project=self.pid,storage="manual");self.assertEqual(self.objects(),[])
        p=self.call("drive.plan",project=self.pid,files=[a,b]);self.assertEqual((p["to_copy"],p["private_files"],p["leaves_this_computer"]),([a,b],2,True));self.assertEqual(self.objects(),[]);self.assertIsNone(self.call("drive.now",project=self.pid)["unfinished"])
        self.assertEqual(self.call("drive.send",project=self.pid,plan=p["plan"])["status"],"started");r=self.wait();size=p["bytes_to_copy"];self.assertEqual((r["state"],r["files_done"],r["bytes_done"],r["bytes_total"],r["unfinished"]),("done",2,size,size,None));self.assertEqual(len(self.objects()),2)
        p=self.call("drive.plan",project=self.pid,files=[a,b]);self.assertEqual((p["to_copy"],p["already_stored"]),([],2));self.call("drive.send",project=self.pid,plan=p["plan"]);self.assertEqual(self.wait()["state"],"done");self.assertEqual(len(self.objects()),2)
        s=self.call("drive.status",online=True);self.assertEqual(s["own_bytes"],sum(len(f["data"]) for f in self.files() if f["data"] is not None));self.assertGreater(s["used_bytes"],s["own_bytes"])
        for bad in ("private/transfers/../x.json","project.json",p["plan"]+"x"):self.assertEqual(self.call("drive.send",project=self.pid,plan=bad)["code"],"invalid")
    def test_stop_go_on_and_a_lost_engine(self):
        self.ready();a=self.file(parts=6);p=self.call("drive.plan",project=self.pid,files=[a]);real=stores._tell
        def tell(budget,sha,at):
            real(budget,sha,at)
            if at==3*self.PART:self.m.stop()
        with patch.object(stores,"_tell",tell):self.call("drive.send",project=self.pid,plan=p["plan"]);r=self.wait()
        self.assertEqual((r["state"],r["bytes_done"],r["error"]),("stopped",3*self.PART,None));self.assertEqual((r["unfinished"]["plan"],r["unfinished"]["state"]),(p["plan"],"stopped"));self.assertEqual(self.objects(),[])
        # Another engine later: it knows the unfinished transfer, and Google gets only the other parts.
        self.m._note(self.root,p["plan"],"running");self.s.moves=self.m=moves.Moves();self.assertEqual(self.call("drive.now",project=self.pid)["unfinished"]["state"],"cut_off");seen=[]
        def tell(budget,sha,at):real(budget,sha,at);seen.append((at//self.PART,self.m.now["bytes_done"]//self.PART))
        with patch.object(stores,"_tell",tell):self.call("drive.send",project=self.pid,plan=p["plan"]);self.assertEqual(self.wait()["state"],"done")
        self.assertEqual(seen,[(i,i) for i in (3,4,5,6)]);self.assertEqual(len(self.objects()),1)
    def test_what_an_earlier_try_sent_counts(self):
        self.ready();a,b=self.file(parts=2),self.file("b.bin",4);p=self.call("drive.plan",project=self.pid,files=[a,b]);real=stores._tell;sums=[]
        def tell(budget,sha,at):
            real(budget,sha,at);sums.append(self.m.now["bytes_done"]//self.PART)
            if len(sums)==5:self.m.stop()
        with patch.object(stores,"_tell",tell):
            self.call("drive.send",project=self.pid,plan=p["plan"]);self.assertEqual(self.wait()["state"],"stopped");self.assertEqual(sums,[0,1,2,2,3]);self.call("drive.send",project=self.pid,plan=p["plan"]);self.assertEqual(self.wait()["state"],"done")
        self.assertEqual(sums[5:],[2,3,4,5,6])
        # Two files with the same content are one object, and the bar still ends full.
        (self.root/"inputs/c.bin").write_bytes(b"same"*99);(self.root/"inputs/d.bin").write_bytes(b"same"*99);two=[artifacts.add(self.root,f"inputs/{n}.bin",authorized=True,origin="test")["id"] for n in "cd"];p=self.call("drive.plan",project=self.pid,files=two);self.call("drive.send",project=self.pid,plan=p["plan"]);r=self.wait();self.assertEqual((r["state"],r["bytes_done"]),("done",r["bytes_total"]));self.assertEqual(len(self.objects()),3)
    def test_a_failure_is_told_and_can_be_repeated(self):
        self.ready();a=self.file(parts=2);p=self.call("drive.plan",project=self.pid,files=[a])
        with patch.object(drive.DriveStore,"put",side_effect=OSError("Google Drive: storageQuotaExceeded")):self.call("drive.send",project=self.pid,plan=p["plan"]);r=self.wait()
        self.assertEqual((r["state"],r["error"],r["unfinished"]["state"]),("failed","Google Drive: storageQuotaExceeded","failed"));self.call("drive.send",project=self.pid,plan=p["plan"]);self.assertEqual(self.wait()["state"],"done")
        # The plan no longer fits the files: it is not offered again.
        self.m._note(self.root,p["plan"],"failed");self.assertTrue(self.m.last(self.root,self.pid));d=json.loads((self.root/p["plan"]).read_text());d["files"][0]["size"]+=1;(self.root/p["plan"]).write_text(json.dumps(d));self.assertIsNone(self.m.last(self.root,self.pid))
    def test_bring_back_what_is_missing(self):
        self.ready();a,b=self.file(parts=3),self.file("b.bin",2);p=self.call("drive.plan",project=self.pid,files=[a,b]);self.call("drive.send",project=self.pid,plan=p["plan"]);self.wait();data=(self.root/"inputs/a.bin").read_bytes()
        self.assertEqual(self.call("drive.fetch",project=self.pid,files=[a])["code"],"invalid");(self.root/"inputs/a.bin").unlink()
        rows={x["name"]:x for x in self.call("drive.files",project=self.pid)["files"]};self.assertEqual((rows["inputs/a.bin"]["here"],rows["inputs/a.bin"]["stored"],rows["inputs/a.bin"]["missing"],rows["inputs/b.bin"]["missing"]),(False,True,[a],[]))
        self.call("drive.fetch",project=self.pid,files=[a]);r=self.wait();self.assertEqual((r["state"],r["files_done"],r["bytes_done"]),("done",1,len(data)));self.assertEqual((self.root/"inputs/a.bin").read_bytes(),data)
        # Drive lost a file, also if the register still names it. A file that another computer stored is counted.
        next(f for f in self.objects() if f["data"]==data)["trashed"]=True;r=self.call("drive.files",project=self.pid,online=True);self.assertEqual({x["name"]:x["stored"] for x in r["files"]},{"inputs/a.bin":False,"inputs/b.bin":True});self.assertEqual((r["checked"],r["elsewhere"]),(True,0))
        d=artifacts._load(self.root);d["items"]=[x for x in d["items"] if x["id"]!=b];artifacts._write(self.root,self.root/artifacts.REGISTER,d);self.assertEqual(self.call("drive.files",project=self.pid,online=True)["elsewhere"],1)
    def test_a_download_does_not_hold_up_the_project(self):
        self.ready();a=self.file(parts=3);p=self.call("drive.plan",project=self.pid,files=[a]);self.call("drive.send",project=self.pid,plan=p["plan"]);self.wait();(self.root/"inputs/a.bin").unlink();real=stores._tell;added=[]
        def tell(budget,sha,at):
            real(budget,sha,at)
            if at==self.PART:t=threading.Thread(target=lambda:added.append(self.file("c.bin",1)));t.start();t.join(10)
        with patch.object(stores,"_tell",tell):self.call("drive.fetch",project=self.pid,files=[a]);self.assertEqual(self.wait()["state"],"done")
        self.assertEqual(len(added),1)

class AgentSetup(unittest.TestCase):
    """The makers' sites are stand-ins; the installer is replaced at the last step."""
    SCRIPT=b"Write-Output 1\n"
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.home=Path(t.name);self.sites={};self.ran=[];self.there=None
        d=hashlib.sha256(self.SCRIPT).hexdigest();A,B=agentsetup.CLAUDE,agentsetup.CODEX
        self.sites={A+"/latest":b"2.1.0\n",A+"/2.1.0/manifest.json":json.dumps({"platforms":{"win32-x64":{"size":300}}}).encode(),"https://claude.ai/install.ps1":(302,A+"/bootstrap.ps1"),A+"/bootstrap.ps1":self.SCRIPT,
            B+"/channels/latest":json.dumps({"tag_name":"rust-v0.9.0","assets":[{"name":"install.ps1","digest":"sha256:"+d}]}).encode(),B+"/releases/0.9.0/codex-package-x86_64-pc-windows-msvc.tar.gz":(200,"","200"),B+"/releases/0.9.0/install.ps1":self.SCRIPT}
        def request(method,url,*,origins,**kw):
            self.assertIn("/".join(url.split("/")[:3]),origins);v=self.sites.get(url,(404,""))
            return net.Answer(200,{},v) if isinstance(v,bytes) else net.Answer(v[0],{"Location":v[1],"Content-Length":v[2] if len(v)>2 else "0"},b"")
        def run(path,env):self.ran.append((Path(path).read_bytes(),env));self.there="2.1.0";return self.ends
        self.ends=0;program=lambda p:{"command":["claude.exe"],"version":self.there}
        for p in (patch.object(agentsetup.net,"request",request),patch.object(agentsetup,"_windows",lambda:True),patch.object(agentsetup,"_arch",lambda:"x64"),patch.object(agentsetup,"_run",run),patch.object(agentsetup.agents,"find",lambda p:["claude.exe"] if self.there else None),patch.object(agentsetup.agents,"program",program)):p.start();self.addCleanup(p.stop)
    def test_what_is_seen_is_what_runs(self):
        for p,v,n,checked in (("claude","2.1.0",300,False),("codex","0.9.0",200,True)):
            d=agentsetup.plan(p);self.assertEqual((d["version"],d["download_bytes"],d["installer"]["checked"],d["installed"],d["reason"]),(v,n,checked,None,None));self.assertEqual(self.ran,[])
            with self.assertRaises(ValueError):agentsetup.install(p,approve=d["code"],authorized=False)
            with self.assertRaisesRegex(ValueError,"changed or was not approved"):agentsetup.install(p,approve="0"*12,authorized=True)
            self.assertEqual(self.ran,[]);lines=[]
            with patch.dict("os.environ",{"ANTHROPIC_API_KEY":"secret-1","CODEX_HOME":"x","CLAUDE_CONFIG_DIR":"y","PSModulePath":"z"}):r=agentsetup.install(p,approve=d["code"],authorized=True,log=lines.append)
            script,env=self.ran.pop();self.assertEqual((r["status"],script,env["CODEX_NON_INTERACTIVE"]),("installed",self.SCRIPT,"1"));self.assertFalse({"ANTHROPIC_API_KEY","CODEX_HOME","CLAUDE_CONFIG_DIR"}&set(env)|{k for k in env if k.upper()=="PSMODULEPATH"});self.assertNotIn("secret-1","".join(lines));self.there=None
    def test_a_changed_or_wrong_installer_does_not_run(self):
        c=agentsetup.plan("claude")["code"];self.sites[agentsetup.CLAUDE+"/bootstrap.ps1"]=b"other"
        with self.assertRaisesRegex(ValueError,"changed or was not approved"):agentsetup.install("claude",approve=c,authorized=True)
        self.sites[agentsetup.CODEX+"/releases/0.9.0/install.ps1"]=b"other"
        with self.assertRaisesRegex(ValueError,"checksum"):agentsetup.plan("codex")
        self.sites["https://claude.ai/install.ps1"]=(302,"https://downloads.claude.ai.example/x")
        with self.assertRaisesRegex(ValueError,"moved"):agentsetup.plan("claude")
        for bad in (b"<html>",b"{}",b"[1]"):
            self.sites[agentsetup.CODEX+"/channels/latest"]=bad
            with self.assertRaisesRegex(ValueError,"unexpected answer"):agentsetup.plan("codex")
        self.assertEqual(self.ran,[])
    def test_failure_space_and_other_systems(self):
        c=agentsetup.plan("claude")["code"];self.ends=3
        with self.assertRaisesRegex(ValueError,r"error \(3\)"):agentsetup.install("claude",approve=c,authorized=True)
        self.ran.clear()
        with patch.object(agentsetup.shutil,"disk_usage",lambda p:type("D",(),{"free":10**9})):
            self.assertEqual(agentsetup.plan("claude")["reason"],"space")
            with self.assertRaisesRegex(ValueError,"free disk"):agentsetup.install("claude",approve=c,authorized=True)
        with patch.object(agentsetup,"_windows",lambda:False):
            d=agentsetup.plan("codex");self.assertEqual((d["code"],d["reason"]),(None,"system"));self.assertIn("install.sh",d["command"])
            with self.assertRaisesRegex(ValueError,"64-bit Windows"):agentsetup.install("codex",approve="0"*12,authorized=True)
        self.assertEqual(self.ran,[])
    def test_the_separate_process_tells_how_it_ended(self):
        with patch.dict("os.environ",{"REVERSEFORGE_HOME":str(self.home/"h")}):
            for code,want in ((agentsetup.plan("claude")["code"],"SETUP_ENDED 0"),("0"*12,"SETUP_ENDED 1")):
                out=io.StringIO()
                with contextlib.redirect_stdout(out):r=studio._main(["--agent","claude",code])
                self.assertEqual((out.getvalue().strip().splitlines()[-1],r),(want,int(want[-1])))

if __name__=="__main__":unittest.main()
