import base64
import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from reverseforge import cli,mod_scout,modsearch as m

DAY=86400
def nexus(n,**more):return {"modId":n,"name":f"HUD {n}","summary":"Shows\nhealth","author":"Ana","version":"1.2","downloads":100*n,"endorsements":n,"fileSize":2048,"createdAt":"2026-01-01T00:00:00Z","updatedAt":"2026-02-01T00:00:00Z","status":"published","adultContent":False,"thumbnailUrl":"https://staticdelivery.nexusmods.com/a.png","modCategory":{"name":"User Interface"},"uploader":{"name":"ana"},"tags":[{"name":"English"}],"modRequirements":{"nexusRequirements":{"totalCount":n%2}},**more}
def mods(*rows,total=None):return {"mods":{"totalCount":len(rows) if total is None else total,"nodes":list(rows)}}
def thunder(n,**more):return {"namespace":"Team","name":f"HUD_{n}","description":"d","download_count":n,"rating_count":1,"size":10,"last_updated":"2026-12-01T00:00:00Z","datetime_created":"2026-01-01T00:00:00Z","is_nsfw":False,"is_deprecated":False,"categories":[{"id":"658","name":"Mods"}],"icon_url":"https://evil.example/x.png",**more}

class Search(unittest.TestCase):
    def setUp(self):m._cache.clear()
    def find(self,post=None,get=None,**q):
        with patch.object(m,"_post",side_effect=post or AssertionError("no question to Nexus expected")) as a,patch.object(mod_scout,"_get",side_effect=get or AssertionError("no request expected")) as b:
            r=m.search({"sources":{"nexus":"game"},**q},allow_network=True);self.asked=a.call_args_list;self.got=b.call_args_list;return r
    def filters(self,**q):self.find([mods()],**q);return self.asked[0].args[1]["f"]

    def test_nexus_searches_all_mods_of_the_game(self):
        r=self.find([mods(nexus(1),nexus(2),total=322)],text="hud",sort="downloads",page=3,per_page=10);v=self.asked[0].args[1];s=r["sources"][0]
        self.assertEqual((v["o"],v["c"],v["s"]),(20,10,[{"downloads":{"direction":"DESC"}}]));self.assertEqual(v["f"]["gameDomainName"],[{"value":"game","op":"EQUALS"}])
        words=v["f"]["filter"][0];self.assertEqual((words["op"],[list(x)[0] for x in words["filter"]]),("OR",["nameStemmed","name"]))
        self.assertEqual((s["status"],s["total"],s["more"],s["coverage"],s["filters"]),("ok",322,True,"all",{"adult":"server","deprecated":"none","text":"server"}))
        a=r["results"][1];self.assertEqual({k:a[k] for k in ("id","url","author","summary","downloads","likes","size","dependencies","license","deprecated","updated")},{"id":"1","url":"https://www.nexusmods.com/game/mods/1","author":"Ana","summary":"Showshealth","downloads":100,"likes":1,"size":2048*1024,"dependencies":1,"license":None,"deprecated":None,"updated":1769904000})
    def test_pages_by_relevance_repeat_and_lose_nothing(self):
        # The real site: at most 80 in one answer, and equal questions by relevance get one of two orders in turn.
        every=[nexus(i) for i in range(1,201)];orders=[every,[*every[60:140],*every[:60],*every[140:]]];turn=[]
        def site(query,v):
            if "relevance" in v["s"][0]:turn.append(v["o"]);rows=orders[len(turn)%2]
            else:self.assertEqual(v["s"],[{"downloads":{"direction":"DESC"}}]);rows=every[::-1]
            return mods(*rows[v["o"]:v["o"]+min(80,v["c"])],total=200)
        with patch.object(m,"_post",side_effect=site) as post:
            pages=[m.search({"sources":{"nexus":"game"},"text":"hud","page":n},allow_network=True) for n in range(1,12)]
        ids=[x["id"] for r in pages for x in r["results"]];self.assertEqual((len(ids),len(set(ids))),(200,200));self.assertEqual(ids[:80],[str(x["modId"]) for x in orders[1][:80]])
        self.assertEqual((turn,post.call_count),([0],4));self.assertEqual([r["sources"][0]["more"] for r in pages],[True]*9+[False]*2);self.assertEqual(pages[0]["sources"][0]["relevant"],80)
        m._cache.clear();self.assertIsNone(self.find([mods(nexus(1))],text="hud")["sources"][0]["relevant"])
    def test_unpublished_and_broken_rows_are_left_out(self):
        r=self.find([mods(nexus(1),nexus(2,status="hidden"),nexus(3,name=None),{**nexus(4),"modId":"4"},nexus(5,thumbnailUrl="https://evil.example/a.png"))]);self.assertEqual({x["id"]:x["image"] is not None for x in r["results"]},{"1":True,"5":False})
    def test_every_filter_reaches_nexus(self):
        f=self.filters(text="big hud*",fields=["name","description"],author="ana",categories={"nexus":["A","B"]},without_categories={"nexus":["C"]},tags=["T"],without_tags=["U"],language="English",min_downloads=5,min_likes=6,min_size=2048,max_size=1,period={"of":"created","from":10,"to":20})["filter"]
        one=lambda k,v,op="EQUALS":{k:[{"value":v,"op":op}]}
        self.assertEqual(f,[{"op":"OR","filter":[one("nameStemmed","big hud"),one("name","big hud","WILDCARD"),one("description","big hud","MATCHES")]},{"op":"OR","filter":[one("author","ana","WILDCARD"),one("uploader","ana","WILDCARD")]},{"op":"OR","filter":[one("categoryName","A"),one("categoryName","B")]},one("categoryName","C","NOT_EQUALS"),one("tag","T"),one("tag","U","NOT_EQUALS"),
            one("createdAt","10","GTE"),one("createdAt","20","LTE"),one("languageName","English"),one("downloads",5,"GTE"),one("endorsements",6,"GTE"),one("fileSize",2,"GTE"),one("fileSize",1,"LTE"),one("adultContent",False)])
        m._cache.clear();self.assertNotIn("adultContent",json.dumps(self.filters(adult=True)))
    def test_last_days_are_seconds(self):
        # With an ISO date the site finds nothing and gives no error.
        with patch.object(m.time,"time",return_value=100*DAY):f=self.filters(period={"of":"updated","days":7})["filter"]
        self.assertEqual(f[0],{"updatedAt":[{"value":str(93*DAY),"op":"GTE"}]})
    def test_a_filter_of_one_page_is_no_complete_search(self):
        r=self.find([mods(nexus(1),nexus(3),total=80)],dependencies="without");s=r["sources"][0];self.assertEqual((r["results"],s["received"],s["total"],s["more"],s["coverage"],s["filters"]["dependencies"]),([],2,80,True,"page","local"))
        m._cache.clear();s=self.find([mods(nexus(1),nexus(2))],dependencies="without")["sources"][0];self.assertEqual((s["count"],s["coverage"]),(1,"all"))
    def test_wrong_requests_send_nothing(self):
        for bad in ({"sources":{}},{"sources":{"steam":"1"}},{"sources":{"nexus":"../x"}},{"sources":{"gamebanana":"x"}},{"sources":{"modrinth":"skyrim"}},{"sort":"x"},{"page":0},{"page":99},{"per_page":500},{"text":"a\nb"},{"text":"x"*121},{"tags":"x"},{"tags":["x"]*21},{"min_downloads":-1},{"min_downloads":True},{"period":{"of":"x"}},{"period":{"of":"updated","days":7,"from":1}},{"categories":{"nexus":"x"}},{"adult":"no"},{"more":1},{"dependencies":"x"},{"fields":[]}):
            with self.subTest(bad),self.assertRaises(ValueError):self.find(**bad)
        with self.assertRaises(ValueError):m.search({"sources":{"nexus":"game"}})
        with self.assertRaises(ValueError):m.games("Game")
        with self.assertRaises(ValueError):m.options("nexus","game")
    def test_one_failed_source_keeps_the_others(self):
        def get(p,*a):raise mod_scout.RateLimited(30)
        r=self.find([mods(nexus(1))],get,sources={"nexus":"game","github":"Game","gamebanana":"5"},text="h");s={x["provider"]:x for x in r["sources"]}
        self.assertEqual((s["github"]["status"],s["github"]["retry_after_seconds"],s["gamebanana"]["status"],s["nexus"]["status"],len(r["results"])),("rate_limited",30,"unavailable","ok",1));self.assertIn("two letters",s["gamebanana"]["reason"])
        m._cache.clear();r=self.find([KeyError("secret detail")]);self.assertEqual((r["sources"][0]["status"],r["results"]),("unavailable",[]));self.assertNotIn("secret",json.dumps(r))
    def test_the_same_question_is_sent_once(self):
        with patch.object(m,"_post",return_value=mods(nexus(1))) as post:
            for _ in range(3):m.search({"sources":{"nexus":"game"},"text":"hud"},allow_network=True)
            self.assertEqual(post.call_count,1);m.search({"sources":{"nexus":"game"},"text":"map"},allow_network=True);self.assertEqual(post.call_count,2)
        m._cache.clear()
        with patch.object(m,"_post",side_effect=[ValueError("HTTP 500; x"),mods(nexus(1))]):self.assertEqual([m.search({"sources":{"nexus":"game"}},allow_network=True)["sources"][0]["status"] for _ in range(2)],["unavailable","ok"])
    def test_thunderstore(self):
        def get(p,path,params):return {"package_categories":[{"id":"658","name":"Mods"},{"id":"7","name":"Audio"}]} if path.endswith("/filters/") else {"count":60,"next":"x","results":[thunder(5),thunder(500),{**thunder(1),"name":"../x"}]}
        q=dict(sources={"thunderstore":"some-game"},text="hud",categories={"thunderstore":["Mods"]},without_tags=["Audio","Unknown"],min_downloads=100,sort="likes");r=self.find(get=get,**q);p=self.got[-1].args[2];s=r["sources"][0]
        self.assertEqual([v for v in p if v[0] in ("included_categories","excluded_categories","ordering","nsfw","deprecated")],[("ordering","top-rated"),("nsfw","false"),("deprecated","false"),("included_categories","658"),("excluded_categories","7")])
        self.assertEqual([(x["title"],x["image"]) for x in r["results"]],[("HUD 500",None)]);self.assertEqual((s["coverage"],s["filters"]["min_downloads"],s["filters"]["categories"]),("page","local","server"))
        r=self.find(get=get,**{**q,"tags":["Unknown"]});self.assertEqual((r["results"],r["sources"][0]["total"]),([],0))
    def test_modrinth(self):
        hit={"project_id":"P","slug":"hud","project_type":"resourcepack","title":"HUD","author":"a","description":"d","categories":["fabric","512x+"],"versions":["1.21"],"downloads":3,"follows":2,"date_created":"2026-01-01T00:00:00Z","date_modified":"2026-01-02T00:00:00Z","license":"MIT","icon_url":"https://cdn.modrinth.com/a.webp"}
        r=self.find(get=[{"hits":[hit,{**hit,"slug":"../x"}],"total_hits":2}],sources={"modrinth":"minecraft"},kind="textures",categories={"modrinth":["512x+","256x"]},game_version='1.21"]',loader="Fabric",license="MIT",author="a",without_tags=["Magic"],period={"of":"created","from":5},page=2)
        p=self.got[0].args[2];self.assertEqual(json.loads(p["facets"]),[["project_type:resourcepack"],["categories:512x+","categories:256x"],["categories!=magic"],["author:a"],["versions:1.21"],["categories:fabric"],["license:MIT"],["created_timestamp>=5"]]);self.assertEqual(p["offset"],20)
        x=r["results"][0];self.assertEqual((len(r["results"]),x["url"],x["loaders"],x["categories"],x["license"],x["adult"]),(1,"https://modrinth.com/resourcepack/hud",["fabric"],["512x+"],"MIT",None))
    def test_github_and_gamebanana(self):
        repo={"full_name":"a/hud","name":"hud","description":None,"topics":["mod"],"stargazers_count":4,"created_at":"2026-01-01T00:00:00Z","pushed_at":"2026-01-02T00:00:00Z","license":{"spdx_id":"NOASSERTION"},"archived":False}
        self.find(get=[{"items":[repo],"total_count":1}],sources={"github":"My Game stars:>1"},text="hud user:x",author="a b",license="mit",tags=["User Interface"]);q=self.got[0].args[2]["q"]
        self.assertTrue(q.startswith("My Game stars  1 hud user x in:name,description,topics"),q);self.assertIn("topic:user-interface user:ab license:\"mit\" archived:false",q)
        row=lambda i,**k:{"_idRow":i,"_sModelName":"Mod","_sName":f"M{i}","_aSubmitter":{"_sName":"Z"},"_aGame":{"_idRow":5},"_aRootCategory":{"_sName":"GUIs"},"_tsDateAdded":1,"_tsDateModified":2,"_nLikeCount":3,"_sInitialVisibility":"show","_aPreviewMedia":{"_aImages":[{"_sBaseUrl":"https://images.gamebanana.com/img","_sFile220":"a.jpg"}]},**k}
        r=self.find(get=[{"_aMetadata":{"_nRecordCount":40,"_nPerpage":15},"_aRecords":[row(1),row(2,_sInitialVisibility="warn"),row(3,_aGame={"_idRow":6}),row(4,_aSubmitter={"_sName":"Other"})]}],sources={"gamebanana":"5"},text="hud",author="z")
        self.assertEqual([(x["id"],x["image"],x["downloads"]) for x in r["results"]],[("1","https://images.gamebanana.com/img/a.jpg",None)]);self.assertEqual((r["sources"][0]["coverage"],r["sources"][0]["more"]),("page",True))
    def test_sources_are_merged_and_equal_titles_marked(self):
        ts=lambda *a:{"count":2,"next":None,"results":[thunder(1),thunder(150)]};q=dict(sources={"nexus":"game","thunderstore":"some-game"});filters={"package_categories":[]}
        get=lambda p,path,params:filters if path.endswith("/filters/") else ts();r=self.find([mods(nexus(1),nexus(2))],get,sort="downloads",**q);self.assertEqual([(x["provider"],x["downloads"]) for x in r["results"]],[("nexus",200),("thunderstore",150),("nexus",100),("thunderstore",1)])
        self.assertEqual([len(x["same_title"]) for x in r["results"]],[0,0,1,1]);self.assertEqual(r["results"][2]["same_title"],[{"provider":"thunderstore","url":"https://thunderstore.io/c/some-game/p/Team/HUD_1/"}])
        self.assertEqual([x["provider"] for x in self.find([mods(nexus(1),nexus(2))],get,**q)["results"]],["nexus","thunderstore"]*2)
    def test_games_and_what_can_be_chosen(self):
        def get(p,path,params):return {"results":[]} if p=="thunderstore" else {"_aRecords":[{"_idRow":1,"_sName":"The Gáme"},{"_idRow":2,"_sName":"Game 2"}]}
        with patch.object(m,"_post",return_value={"games":{"nodes":[{"name":"Game","domainName":"game","modCount":7},{"name":"Bad","domainName":"../x","modCount":1},{"name":"Game Two","domainName":"game2","modCount":1}]}}),patch.object(mod_scout,"_get",side_effect=get):s={x["provider"]:x for x in m.games("Game",allow_network=True)["sources"]}
        self.assertEqual({k:(v["match"],len(v["games"])) for k,v in s.items()},{"nexus":("game",2),"thunderstore":(None,0),"modrinth":(None,0),"github":("Game",1),"gamebanana":(None,2)})
        with patch.object(m,"_post",return_value={"mods":{"facetsData":{"categoryName":{"UI":5,"x\n":1},"tag":{"T":2},"languageName":{}}}}):o=m.options("nexus","game",allow_network=True)
        self.assertEqual((o["categories"],o["tags"],o["can"]["local"]),([{"name":"UI","count":5}],[{"name":"T","count":2}],["dependencies"]))
        tags={"category":[{"name":"512x+","project_type":"resourcepack","header":"resolutions"},{"name":"food","project_type":"mod","header":"categories"}],"loader":[{"name":"fabric","supported_project_types":["mod"]}],"game_version":[{"version":"1.21","version_type":"release"},{"version":"24w1a","version_type":"snapshot"}]}
        with patch.object(mod_scout,"_get",side_effect=lambda p,path,params:tags[path.split("/")[-1]]):o=m.options("modrinth","minecraft","textures",allow_network=True)
        self.assertEqual(([x["name"] for x in o["categories"]],o["loaders"],[x["name"] for x in o["game_versions"]]),(["512x+"],[],["1.21"]))

class Post(unittest.TestCase):
    def answer(self,body=b"{}",error=None):
        class Reply(io.BytesIO):headers={}
        o=type("Opener",(),{})()
        def go(req,timeout):
            self.req=req
            if error:raise error
            return Reply(body)
        o.open=go
        with patch.object(m,"build_opener",return_value=o):return m._post("q",{"a":1})
    def test_no_key_is_sent(self):
        with patch.dict("os.environ",{"NEXUS_API_KEY":"dummy-test-key"}):self.assertEqual(self.answer(b'{"data":{"x":1}}'),{"x":1})
        h={k.lower():v for k,v in self.req.header_items()};self.assertEqual((self.req.full_url,h["application-name"]),("https://api.nexusmods.com/v2/graphql","ReverseForge AI"));self.assertNotIn("apikey",h);self.assertNotIn("dummy",str(h))
    def test_faults(self):
        for body in (b'{"errors":[{"message":"secret"}]}',b"[]",b'{"data":null}',b"x"):
            with self.subTest(body),self.assertRaises(ValueError) as e:self.answer(body)
            self.assertNotIn("secret",str(e.exception))
        with self.assertRaises(mod_scout.RateLimited) as e:self.answer(error=HTTPError("u",429,"x",{"Retry-After":"9"},None))
        self.assertEqual(e.exception.seconds,9)

class Scout(unittest.TestCase):
    """The earlier command: it only read the list of recently updated mods, so an empty answer looked like no mods."""
    def setUp(self):m._cache.clear()
    def scout(self,*answers,**kw):
        with patch.object(m,"_post",side_effect=answers) as post:r=mod_scout.discover("Game","hud",providers=["nexus"],nexus_domain="game",allow_network=True,**kw);self.calls=post.call_args_list;return r
    def test_all_mods_and_pages(self):
        r=self.scout(mods(nexus(1),nexus(2,status="hidden"),*(nexus(i) for i in range(3,31))),limit=15,pages=2);s=r["provider_status"][0];self.assertEqual((s["status"],s["count"],s["total"],s["pages"],s["more"]),("ok",29,30,2,False))
        self.assertEqual([(c.args[1]["o"],c.args[1]["c"]) for c in self.calls],[(0,80)]);self.assertEqual((r["results"][0]["mod_version"],r["results"][0]["declared_game_versions"],r["results"][0]["compatibility"]),("1.2",[],"unverified"));self.assertIn("all public mods",s["coverage"])
    def test_a_site_that_fails(self):
        s=self.scout(mod_scout.RateLimited(5))["provider_status"][0];self.assertEqual((s["status"],s["retry_after_seconds"]),("rate_limited",5))
        self.assertEqual(self.scout(ValueError("HTTP 500; x"))["provider_status"][0]["status"],"unavailable")

class Pictures(unittest.TestCase):
    def test_only_known_servers_and_drawn_again(self):
        from PIL import Image
        m._cache.clear();b=io.BytesIO();Image.new("RGB",(900,300),"red").save(b,"JPEG")
        class Opener:open=staticmethod(lambda req,timeout:io.BytesIO(b.getvalue()))
        for bad in ("http://cdn.modrinth.com/a.png","https://cdn.modrinth.com.evil.example/a","https://u@cdn.modrinth.com/a","https://cdn.modrinth.com:81/a","file:///etc/passwd",None):
            with self.subTest(bad),patch.object(m,"build_opener",side_effect=AssertionError),self.assertRaises(ValueError):m.image(bad)
        with patch.object(m,"build_opener",return_value=Opener()):im=Image.open(io.BytesIO(base64.b64decode(m.image("https://cdn.modrinth.com/a.jpg")["png"])));self.assertEqual((im.format,im.size),("PNG",(320,107)))
        Opener.open=staticmethod(lambda req,timeout:io.BytesIO(b"<svg onload=x>"))
        with patch.object(m,"build_opener",return_value=Opener()),self.assertRaises(ValueError):m.image("https://cdn.modrinth.com/b.svg")

class Kept(unittest.TestCase):
    def test_favorites_history_and_marks(self):
        with tempfile.TemporaryDirectory() as t:
            s=m.Saved(Path(t)/"home");self.assertEqual(s.read(),{"favorites":[],"history":[],"keep":True,"owned":[]});q={"sources":{"nexus":"game"},"text":"hud","page":4}
            f=s.add("My search","Game",q)["favorites"][0];self.assertEqual((f["name"],f["request"]["page"],f["request"]["adult"]),("My search",1,False));self.assertEqual(m.check(f["request"]),f["request"])
            for _ in range(2):s.note("Game",q)
            for i in range(40):s.note("Game",{**q,"text":f"t{i}"})
            d=s.note("Game",q);self.assertEqual((len(d["history"]),d["history"][0]["request"]["text"],len(d["favorites"])),(30,"hud",1))
            d=s.history(False);self.assertEqual((d["history"],s.note("Game",q)["history"],len(s.read()["favorites"])),([],[],1));self.assertEqual(s.own("nexus:1",True)["owned"],["nexus:1"]);self.assertEqual(s.own("nexus:1",False)["owned"],[]);self.assertEqual(s.remove(f["id"])["favorites"],[])
            with self.assertRaises(ValueError):s.add("x","Game",{"sources":{"nexus":"../x"}})
            s.path.write_text("broken");self.assertEqual(s.read()["favorites"],[])

class Commands(unittest.TestCase):
    def test_request_from_the_command_line(self):
        out=io.StringIO()
        with patch.object(m,"search",return_value={"results":[]}) as f,contextlib.redirect_stdout(out):cli.main(["mod-search","hud","--in","nexus=game","--in","thunderstore=some-game","--category","nexus=User Interface","--without-tag","X","--days","30","--sort","likes","--allow-network"])
        q=m.check(f.call_args.args[0]);self.assertEqual((q["sources"],q["categories"],q["without_tags"],q["period"],q["sort"],q["adult"]),({"nexus":"game","thunderstore":"some-game"},{"nexus":["User Interface"]},["X"],{"of":"updated","days":30},"likes",False));self.assertTrue(f.call_args.kwargs["allow_network"])
        for bad in (["mod-search","--in","nexus"],["mod-search","--in","nexus=game"],["mod-games","Game"]):
            with self.subTest(bad),contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit) as e:cli.main(bad)
            self.assertEqual(e.exception.code,2)
    def test_the_window_knows_the_same_filters(self):
        s=Path("studio/ui/mods.js").read_text(encoding="utf-8");t=json.loads(re.search(r"const CAN_SITE = (.+);\n",s).group(1));self.assertEqual(t,json.loads(json.dumps(m.CAN)))

class Version(unittest.TestCase):
    def test_engine_window_and_installer_have_one_version(self):
        # The installer stayed at 3.0.0 for all versions until 3.8.0, so Windows and the settings page could not tell them apart.
        from reverseforge import __version__ as v
        one=lambda f,r:re.search(r,Path(f).read_text(encoding="utf-8"),re.M).group(1)
        self.assertEqual({one("pyproject.toml",r'^version = "(.+)"'),one("studio/src-tauri/Cargo.toml",r'^version = "(.+)"'),one("studio/src-tauri/Cargo.lock",r'name = "reverseforge-studio"\nversion = "(.+)"'),one("studio/ui/app.js",r'^  version: "(.+?)"'),json.loads(Path("studio/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))["version"]},{v})

if __name__=="__main__":unittest.main()
