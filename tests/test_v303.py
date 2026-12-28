import io
import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from reverseforge import mod_scout as m

def pack(n,**more):return {"namespace":"Team","name":f"Mod_{n}","last_updated":"2026-01-01","download_count":5,"is_deprecated":False,"description":"Adds a HUD\n","categories":[{"name":"HUD"}],**more}
def release(number,games,loaders,**more):return {"version_number":number,"version_type":"release","date_published":"2026-01-01","game_versions":games,"loaders":loaders,"files":[{"filename":number+".jar","primary":True,"size":9,"hashes":{"sha512":"a"*128}}],"dependencies":[],**more}

class ScoutTests(unittest.TestCase):
    def find(self,answers,provider="thunderstore",game="Game",**kw):
        with patch.object(m,"_get",side_effect=answers) as get:r=m.discover(game,"hud",providers=[provider],allow_network=True,**({"thunderstore_community":"some-game"} if provider=="thunderstore" else {}),**kw)
        return r,get
    def test_thunderstore(self):
        r,get=self.find([{"results":[pack(1),pack(2,is_deprecated=True),pack("../x"),pack(3,namespace=None)],"next":None}]);a,b=r["results"]
        self.assertEqual((a["id"],a["title"],a["url"],a["downloads"],a["categories"],a["summary"],a["compatibility"]),("Team-Mod_1","Mod 1","https://thunderstore.io/c/some-game/p/Team/Mod_1/",5,["HUD"],"Adds a HUD","unverified"));self.assertTrue(b["deprecated"])
        self.assertEqual(get.call_args.args[:2],("thunderstore","/api/cyberstorm/listing/some-game/"));self.assertEqual((r["provider_status"][0]["status"],r["provider_status"][0]["more"]),("ok",False))
    def test_wrong_community(self):
        for bad in ("../x","A","a/b",""):
            with self.assertRaises(ValueError):m.discover("Game","hud",providers=["thunderstore"],thunderstore_community=bad,allow_network=True)
        with patch.object(m,"_get") as get:self.assertEqual(m.discover("Game","hud",providers=["thunderstore"],allow_network=True)["provider_status"][0]["reason"],"Supply Thunderstore community, the name after /c/ in its address");get.assert_not_called()
    def test_pages_stop_when_nothing_follows(self):
        page=lambda a,b,more=True:{"results":[pack(n) for n in range(a,b)],"next":"x" if more else None}
        r,get=self.find([page(0,20)],limit=5,pages=3);self.assertEqual((len(r["results"]),get.call_count,r["provider_status"][0]["more"]),(15,1,True))
        r,get=self.find([page(0,20),page(15,25,False)],limit=15,pages=3);self.assertEqual((len(r["results"]),get.call_count,r["provider_status"][0]["pages"]),(25,2,2))
        hits=lambda a,b:{"hits":[{"project_id":str(n),"slug":f"m{n}","title":"M"} for n in range(a,b)]}
        r,get=self.find([hits(0,5),hits(5,8)],"modrinth","Minecraft",limit=5,pages=3);self.assertEqual((len(r["results"]),[c.args[2]["offset"] for c in get.call_args_list]),(8,[0,5]))
        with self.assertRaises(ValueError):self.find([],pages=4)
    def test_rate_limit(self):
        r,get=self.find([m.RateLimited(30)]);self.assertEqual((r["provider_status"][0]["status"],r["provider_status"][0]["retry_after_seconds"],get.call_count),("rate_limited",30,1))
        r,_=self.find([{"results":[pack(1)],"next":"x"},m.RateLimited(None)],pages=2);self.assertEqual((r["provider_status"][0]["status"],len(r["results"])),("partial",1));self.assertNotIn("retry_after_seconds",r["provider_status"][0])
    def test_the_pause_is_read_from_the_answer(self):
        for headers,want in (({"Retry-After":"12"},12),({"X-RateLimit-Reset":"7"},7),({"Retry-After":"Wed, 21 Oct 2026 07:28:00 GMT"},None),({},None)):
            with patch.object(m,"build_opener") as o:
                o.return_value.open.side_effect=HTTPError("u",429,"x",headers,io.BytesIO())
                with self.assertRaises(m.RateLimited) as e:m._get("modrinth","/",{})
                self.assertEqual(e.exception.seconds,want);self.assertEqual(o.return_value.open.call_count,1)

class VersionTests(unittest.TestCase):
    ROWS=[release("3",["2.0"],["fabric"]),release("2",["1.0","1.1"],["fabric"]),release("1",["1.0"],["forge"])]
    def ask(self,answer,url="https://modrinth.com/mod/sample",**kw):
        with patch.object(m,"_get",side_effect=[answer]):return m.versions(url,allow_network=True,**kw)
    def test_declared_or_not(self):
        r=self.ask(self.ROWS,game_version="1.0",loader="Fabric");self.assertEqual((r["game_version_evidence"],[x["version"] for x in r["releases"]],r["compatibility"]),("declared",["2"],"unverified"));self.assertEqual(r["releases"][0]["sha512"],"a"*128)
        r=self.ask(self.ROWS,game_version="2.0",loader="forge");self.assertEqual((r["game_version_evidence"],r["matching"]),("not_declared",0));self.assertEqual([x["version"] for x in r["releases"]],["1"]);self.assertIsNone(self.ask(self.ROWS)["game_version_evidence"])
        self.assertEqual(self.ask(self.ROWS,game_version="1")["game_version_evidence"],"not_declared")  # 1 is not 1.0
    def test_sites_without_a_game_version(self):
        r=self.ask({"is_deprecated":True,"latest":{"version_number":"5.4","date_created":"2026","dependencies":["BepInEx-BepInExPack-5.4.2100"]}},"https://thunderstore.io/c/some-game/p/Team/Mod/",game_version="73");self.assertEqual((r["game_version_evidence"],r["releases"][0]["channel"],r["releases"][0]["dependencies"][0]["project"]),("not_stated","deprecated","BepInEx-BepInExPack-5.4.2100"))
        self.assertEqual(self.ask([{"tag_name":"v1","prerelease":True,"assets":[]}],"https://github.com/a/b")["releases"][0]["channel"],"prerelease")
    def test_only_pages_of_mods(self):
        with patch.object(m,"_get") as get:
            for u in ("https://modrinth.com/user/x","https://github.com/a","https://github.com/a/..","https://thunderstore.io/c/g/p/T/a-b/","https://example.com/mod/x","http://modrinth.com/mod/x","https://modrinth.com/mod/x?y=1","https://www.nexusmods.com/skyrim/mods/1"):
                with self.subTest(u),self.assertRaises(ValueError):m.versions(u,allow_network=True)
            with self.assertRaisesRegex(ValueError,"allow-network"):m.versions("https://modrinth.com/mod/x")
            get.assert_not_called()

class StudioTests(unittest.TestCase):
    def test_the_window_asks_the_same(self):
        from reverseforge import studio
        call=lambda method,**p:studio.answer(studio.Service(),json.dumps({"id":1,"method":method,"params":{**p,"confirmed":True}}).encode())
        with patch.object(m,"_get",return_value={"results":[pack(1)],"next":None}) as get:
            r=call("mods.search",game="Game",feature="hud",sources=["thunderstore"],community="some-game")["result"];self.assertEqual((r["results"][0]["id"],len(r["searches"])),("Team-Mod_1",9));get.reset_mock()
            for bad in ({"sources":["nexus"]},{"sources":[]},{"sources":["github","github"]},{"sources":["thunderstore"],"community":"../x"},{"sources":["github"],"pages":9}):self.assertIn("error",call("mods.search",**{"game":"Game","feature":"hud",**bad}))
            self.assertIn("error",call("mods.versions",url="https://example.com/x"));get.assert_not_called()

if __name__=="__main__":unittest.main()
