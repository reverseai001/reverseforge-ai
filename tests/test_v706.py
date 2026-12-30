"""One found mod in full: text, pictures, needed mods, permissions and links of each site. The answers are short originals with the shape of the real ones."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
from reverseforge import credentials,moddetails as d,modlibrary as l,mod_scout as ms,modsearch as m

NX={"provider":"nexus","url":"https://www.nexusmods.com/lab/mods/7"}
class Details(unittest.TestCase):
    def setUp(self):
        m._cache.clear();self.addCleanup(m._cache.clear);self.asked=[];self.site={}
        def get(p,path,params,headers=None):
            self.asked.append((p,path))
            if path not in self.site:raise ValueError("HTTP 404")
            return self.site[path]
        def post(q,v):self.asked.append(("nexus",q[:40]));return self.graph(q,v)
        for x in (patch.object(ms,"_get",get),patch.object(m,"_post",post),patch.object(m,"_keyed",lambda p,path,params:get(p,path,params))):x.start();self.addCleanup(x.stop)
    def test_words_only(self):
        page='<h2>Title</h2><p>One <b>two</b> &amp; three</p><script>window.x=1</script><style>a{}</style><ul><li>first</li><li>sec<br>ond</li></ul><img src="https://cdn.modrinth.com/a.png"><img src="https://evil.example/t.png"><p>a\u202eb\u200bc\x07</p><p>***</p>'
        rows,images,cut=d._html(page);self.assertEqual(rows,[["h","Title"],["p","One two & three"],["li","first"],["li","sec"],["li","ond"],["p","abc"]]);self.assertEqual((len(images),cut),(2,False))
        self.assertEqual(d._html("<p>open <b>never closed")[0],[["p","open never closed"]]);self.assertEqual(d._html(None),([],[],False))
        rows,_,cut=d._html("<p>"+"x"*3000+"</p>"+("<p>"+"y"*3000+"</p>")*9);self.assertTrue(cut);self.assertEqual(sum(len(t) for _,t in rows),d.MOST_TEXT)
        self.assertEqual(len(d._html("<p>a</p>"*900)[0]),d.MOST_BLOCKS);self.assertEqual(d._html("- one<br>• two<br>-3 stays")[0],[["li","one"],["li","two"],["p","-3 stays"]])
    def test_other_ways_to_write(self):
        s="# Big **one**\n\nSome *soft* and _low_ snake_case_name [here](https://a.example/x) text\nsame line\n\n- item `a`\n- item b\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n```\n<b>code</b>\n```\n![p](https://cdn.modrinth.com/p.png)\n<details><summary>More</summary>inside</details>"
        rows,images,_=d._html(d._markdown(s));self.assertEqual(rows,[["h","Big one"],["p","Some soft and low snake_case_name here text same line"],["li","item a"],["li","item b"],["p","a · b"],["p","1 · 2"],["p","<b>code</b>"],["p","More"],["p","inside"]]);self.assertEqual(images,["https://cdn.modrinth.com/p.png"])
        rows,images,_=d._html(d._bbcode("[center][b]Hi[/b][/center]\n<br />[list]\n<br />[*]one[/*]\n<br />[*][url=https://a.example]two[/url][/list][img]https://staticdelivery.nexusmods.com/a.png[/img][youtube]abc[/youtube][h1]End[/h1]"));self.assertEqual(rows,[["p","Hi"],["li","one"],["li","two"],["h","End"]]);self.assertEqual(images,["https://staticdelivery.nexusmods.com/a.png"])
    def test_links(self):
        for good in ("https://github.com/a/b?x=1#y","https://a.example/"):self.assertEqual(d._link(good),good)
        for bad in ("http://a.example/","https://u:p@a.example/","https://a.example:8443/","javascript:alert(1)","https://localhost/","https://a.example/\n","https://a.example/é",5,None):self.assertIsNone(d._link(bad))
    def test_nexus_needs_no_key(self):
        need=lambda **k:{"modId":"30","gameId":"17","modName":"Base","notes":"","url":"","externalRequirement":False,**k}
        self.graph=lambda q,v:{"legacyModsByDomain":{"nodes":[{"modId":7,"gameId":17,"name":"Hud","author":"Ana","summary":"It&#39;s small","description":"[b]Text[/b]","pictureUrl":"https://staticdelivery.nexusmods.com/mods/1/a.png","version":"2.0","updatedAt":"2026-01-02T00:00:00Z","downloads":5,"supportsVortex":True,
            "modRequirements":{"nexusRequirements":{"totalCount":5,"nodes":[need(),need(modName="Out",externalRequirement=True,url="https://github.com/a/b",notes="only for the menu"),need(modName="Other game",gameId="9"),need(modName="Bad",modId="0",url="javascript:x")]}}}]}}
        r=d.details(**NX);self.assertEqual((r["title"],r["summary"],r["text"],r["facts"]["version"],r["manager"],r["more_needs"]),("Hud","It's small",[["p","Text"]],"2.0",True,1))
        self.assertEqual([(n["title"],n["provider"],n["url"]) for n in r["needs"]],[("Base","nexus","https://www.nexusmods.com/lab/mods/30"),("Out","github","https://github.com/a/b"),("Other game",None,None),("Bad",None,None)]);self.assertEqual(r["needs"][1]["note"],"only for the menu")
        self.assertEqual((r["unknown"],r["license"]),(["license","permissions","links"],None));n=len(self.asked);d.details(**NX);self.assertEqual(len(self.asked),n)  # the same mod again asks nothing
        m._cache.clear();self.graph=lambda q,v:{"legacyModsByDomain":{"nodes":[]}}
        with self.assertRaisesRegex(ValueError,"no longer has this mod"):d.details(**NX)
    def test_nexus_files_without_a_key(self):
        row=lambda i,**k:{"fileId":i,"name":"Hud","version":"1","category":"MAIN","date":i,"sizeInBytes":"600","uri":f"hud-{i}.zip","scannedV2":"VERIFIED",**k}
        self.graph=lambda q,v:{"legacyModsByDomain":{"nodes":[{"gameId":17}]}} if "legacyMods" in q else (self.assertEqual(v,{"mod":"7","game":"17"}),{"modFiles":[row(1,category="OLD_VERSION"),row(2,scannedV2="QUARANTINED"),row(3,category="ARCHIVED"),row(4,uri="5c/f1/x",scannedV2="QUEUED",sizeInBytes=None)]})[1]
        with patch.object(credentials,"saved",lambda k:None):r=l.files(**NX)
        self.assertEqual((r["why"],[(f["id"],f["name"],f["size"],f["channel"],f["scan"],f["direct"]) for f in r["files"]]),("key",[("4","Hud",None,"release","pending",False),("2","hud-2.zip",600,"release","warned",False),("1","hud-1.zip",600,"old","clean",False)]))
    def test_modrinth(self):
        self.site={"/v2/project/hud":{"title":"Hud","description":"Small","body":"# A\n![x](https://cdn.modrinth.com/in.png)","gallery":[{"url":"https://cdn.modrinth.com/s.webp","raw_url":"https://cdn.modrinth.com/b.webp","title":"Menu"},{"url":"https://evil.example/x.png"}],"license":{"id":"MIT","name":"","url":"https://a.example/l"},"source_url":"https://github.com/a/b","discord_url":"http://a.example","client_side":"required","server_side":"odd","game_versions":["1.20","1.21"],"loaders":["fabric"],"downloads":9,"followers":2,"updated":"2026-01-02T00:00:00Z"},
            "/v2/project/hud/version":[{"id":"v1","version_number":"3","files":[{"filename":"h.jar","url":"https://cdn.modrinth.com/h.jar"}],"dependencies":[{"project_id":"LIB","dependency_type":"optional"}]}],"/v2/projects":[{"id":"LIB","title":"Lib","slug":"lib"}]}
        r=d.details("modrinth","https://modrinth.com/mod/hud");self.assertEqual([p["title"] for p in r["pictures"]],["Menu",""]);self.assertEqual(r["pictures"][0]["full"],"https://cdn.modrinth.com/b.webp");self.assertEqual(r["needs"],[{"provider":"modrinth","id":"LIB","title":"Lib","url":"https://modrinth.com/mod/lib","kind":"optional","note":None}])
        self.assertEqual((r["license"],r["links"],r["runs"],r["facts"]["game_versions"],r["needs_of"],r["unknown"]),({"name":"MIT","url":"https://a.example/l"},[{"kind":"source","url":"https://github.com/a/b"}],{"client":"required"},["1.20","1.21"],"3",["permissions"]))
    def test_gamebanana(self):
        self.site={"/apiv11/Mod/5/ProfilePage":{"_sName":"Skin","_aSubmitter":{"_sName":"Bo"},"_sText":"Hello<br>you","_sLicense":'<a href="http://creativecommons.org/licenses/by/4.0/">x</a><br />CC BY 4.0','_aLicenseChecklist':{"yes":["Download and install this Mod"],"ask":["Something new"],"no":[]},"_aRequirements":[["Tool","https://github.com/a/b"],["Mod","https://gamebanana.com/mods/9"],["Plain",""],"odd"],
            "_aPreviewMedia":{"_aImages":[{"_sBaseUrl":"https://images.gamebanana.com/img/ss/mods","_sFile":"a.jpg","_sFile220":"220-a.jpg","_sFile800":"800-a.jpg","_sCaption":"Front"}]},"_sVersion":"","_nDownloadCount":3,"_tsDateAdded":10}}
        r=d.details("gamebanana","https://gamebanana.com/mods/5");self.assertEqual([(n["title"],n["provider"],n["id"]) for n in r["needs"]],[("Tool","github","a/b"),("Mod","gamebanana","9"),("Plain",None,None)]);self.assertEqual(r["permissions"],[{"what":"Download and install this Mod","answer":"yes"},{"what":"Something new","answer":"ask"}])
        self.assertEqual((r["license"]["url"],r["pictures"][0]["full"],r["text"],r["facts"]["version"]),("https://creativecommons.org/licenses/by/4.0/","https://images.gamebanana.com/img/ss/mods/800-a.jpg",[["p","Hello"],["p","you"]],None))
        m._cache.clear();self.site["/apiv11/Mod/5/ProfilePage"]={"_sName":"Skin"};r=d.details("gamebanana","https://gamebanana.com/mods/5");self.assertEqual((r["needs"],r["permissions"]),([],[]));self.assertIn("permissions",r["unknown"])
    def test_thunderstore_and_github(self):
        at="/api/experimental/package/Team/Hud/";self.site={at:{"name":"Hud","namespace":"Team","total_downloads":4,"latest":{"version_number":"1.0.0","description":"Small","icon":"https://gcdn.thunderstore.io/i.png","website_url":"https://a.example","dependencies":["BepInEx-Pack-5.4.21"]}},at+"1.0.0/readme/":{"markdown":"# Hi"}};u="https://thunderstore.io/c/lab/p/Team/Hud/"
        r=d.details("thunderstore",u);self.assertEqual((r["text"],r["needs"][0]["id"],r["needs"][0]["url"],r["links"]),([["h","Hi"]],"BepInEx-Pack","https://thunderstore.io/c/lab/p/BepInEx/Pack/",[{"kind":"site","url":"https://a.example"}]))
        m._cache.clear();del self.site[at+"1.0.0/readme/"];r=d.details("thunderstore",u);self.assertIn("text",r["unknown"]);self.assertEqual(r["title"],"Hud")  # without the text, the rest is still there
        self.site={"/repos/a/b":{"name":"b","owner":{"login":"a"},"license":{"spdx_id":"NOASSERTION","name":"Other"},"has_issues":True,"stargazers_count":2}};r=d.details("github","https://github.com/a/b");self.assertEqual((r["license"]["name"],r["unknown"]),("Other",["text","pictures","needs","permissions"]))
    def test_sites_with_a_key(self):
        self.site={"/v1/mods/8":{"data":{"name":"C","authors":[{"name":"Al"}],"links":{"sourceUrl":"https://github.com/a/b"},"allowModDistribution":False,"screenshots":[{"thumbnailUrl":"https://media.forgecdn.net/t.png","url":"https://media.forgecdn.net/b.png"}],"latestFiles":[{"fileDate":"2025","dependencies":[]},{"fileDate":"2026","displayName":"c 2","dependencies":[{"modId":9,"relationType":5},{"modId":10,"relationType":3}]}]}},"/v1/mods/8/description":{"data":"<p>Hey</p>"},"/v1/mods/9":{"data":{"name":"Nine","links":{"websiteUrl":"https://www.curseforge.com/x/y/nine"}}}}
        r=d.details("curseforge","https://www.curseforge.com/minecraft/mc-mods/c","8","432");self.assertEqual([(n["title"],n["kind"]) for n in r["needs"]],[("Nine","incompatible"),("CurseForge 10","required")]);self.assertEqual((r["permissions"],r["text"],r["needs_of"]),([{"what":"Download with other programs","answer":"no"}],[["p","Hey"]],"c 2"))
        self.site={"/v1/games/3/mods/8":{"name":"M","description":"<p>Yo</p>","dependencies":True,"homepage_url":None},"/v1/games/3/mods/8/dependencies":{"data":[{"mod_id":4,"name":"Four"}]}};r=d.details("modio","https://mod.io/g/lab/m/m","8","3");self.assertEqual((r["needs"][0]["title"],r["needs"][0]["url"]),("Four",None))
        self.site={"/IPublishedFileService/GetDetails/v1/":{"response":{"publishedfiledetails":[{"publishedfileid":"5","title":"W","file_description":"[h1]A[/h1]\nb","children":[{"publishedfileid":"5"}],"preview_url":"https://images.steamusercontent.com/a"}]}}};r=d.details("steam","https://steamcommunity.com/sharedfiles/filedetails/?id=5");self.assertEqual((r["text"],r["needs"][0]["url"]),([["h","A"],["p","b"]],"https://steamcommunity.com/sharedfiles/filedetails/?id=5"))
    def test_odd_answers_are_said(self):
        for bad in ([],{"latest":None},None,"x"):
            with self.subTest(bad),self.assertRaises(ValueError):m._cache.clear();self.site={"/api/experimental/package/Team/Hud/":bad};d.details("thunderstore","https://thunderstore.io/c/lab/p/Team/Hud/")
        with self.assertRaisesRegex(ValueError,"known site"):d.details("nexus","https://github.com/a/b")
        self.assertNotIn("https://evil",json.dumps(d._ASK and [d._picture("https://evil.example/a.png")]))

if __name__=="__main__":unittest.main()
