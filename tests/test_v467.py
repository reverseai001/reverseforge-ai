"""v4.6.0: the same game in every source, sources that the person chooses, evidence that can be checked, the engine of sold games,
and the mods that the mod managers of the person wrote down. The answers of the sites are the ones of 2026-12-29, shortened."""
import json
import os
import struct
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import test_v400,test_v420
from reverseforge import credentials,engine_profile,gamefind,modinventory,mod_scout,modsearch as m,research,workshop

STORE="The Elder Scrolls V: Skyrim Special Edition"
NEXUS={"skyrimspecialedition":"Skyrim Special Edition","skyrim":"Skyrim","skyrimnintendoswitch":"Skyrim (Switch)","witcher3":"The Witcher 3: Wild Hunt","fallout4":"Fallout 4","deusex":"Deus Ex: Human Revolution"}
BANANA={"4724":"The Elder Scrolls V: Skyrim","25134":"Skyrim Special Edition","5518":"Fallout 4"}

class GameNames(unittest.TestCase):
    def setUp(self):
        self.asked=[];m._cache.clear();self.addCleanup(m._cache.clear);self.down=set()
        def nexus(q,v):
            self.asked.append(("nexus",v["v"]))
            if "nexus" in self.down:raise ValueError("HTTP 503; no automatic retries or access bypass")
            return {"games":{"nodes":[{"name":n,"domainName":i,"modCount":1} for i,n in NEXUS.items() if v["v"].casefold() in n.casefold()]}}
        def get(p,path,params):
            self.asked.append((p,params.get("search") or params.get("_sName")));return {"results":[]} if p=="thunderstore" else {"_aRecords":[{"_idRow":int(i),"_sName":n} for i,n in BANANA.items() if params["_sName"].casefold() in n.casefold()]}
        for t,a,f in ((m,"_post",nexus),(mod_scout,"_get",get),(credentials,"saved",lambda p:False)):p=patch.object(t,a,side_effect=f);p.start();self.addCleanup(p.stop)
    def of(self,name):return {s["provider"]:(s["match"],s["how"]) for s in m.games(name,allow_network=True)["sources"]}
    def test_the_title_of_a_store_finds_the_game_of_every_site(self):
        """Only GitHub was searched before, because no other site writes the whole title."""
        self.assertEqual(self.of(STORE),{"nexus":("skyrimspecialedition","part"),"gamebanana":("25134","part"),"github":("Skyrim Special Edition","words"),"thunderstore":(None,None),"modrinth":(None,None)})
        self.assertEqual(self.of("Skyrim Special Edition")["nexus"],("skyrimspecialedition","same"));self.assertEqual(self.of("Skyrim")["gamebanana"],("4724","part"));self.assertEqual(self.of("The Witcher 3: Wild Hunt Game of the Year Edition")["nexus"],("witcher3","edition"));self.assertEqual(self.of("Fallout\u00ae 4")["nexus"],("fallout4","same"))
    def test_another_game_is_never_taken_by_a_word(self):
        s={x["provider"]:x for x in m.games("Portal: Revolution",allow_network=True)["sources"]};self.assertEqual((s["nexus"]["match"],s["nexus"]["games"]),(None,[]))
        s={x["provider"]:x for x in m.games("Elder Scrolls",allow_network=True)["sources"]};self.assertEqual((s["nexus"]["match"],s["gamebanana"]["how"]),(None,"only"))
        self.assertEqual(m.same_game("Origins",[{"name":"Foo: Origins"},{"name":"Bar: Origins"}]),(None,None));self.assertEqual(m.same_game("Foo: Origins",[{"name":"Bar: Origins"}]),(None,None));self.assertEqual(m.same_game("Skyrim",[{"name":"Skyrim Special Edition"}]),(None,None))
    def test_a_site_that_does_not_answer_is_no_missing_game(self):
        self.down={"nexus"};s={x["provider"]:x for x in m.games(STORE,allow_network=True)["sources"]};self.assertEqual((s["nexus"]["status"],s["nexus"]["match"],s["gamebanana"]["match"]),("unavailable",None,"25134"))
    def test_the_words_for_a_search_without_games(self):
        for name,want in ((STORE,"Skyrim Special Edition"),("The Witcher 3: Wild Hunt","The Witcher 3"),("Half-Life: Alyx","Half-Life: Alyx"),("Cyberpunk 2077: Ultimate Edition","Cyberpunk 2077")):self.assertEqual(m._words_of(name)[0],want)
    def test_manual_automatic_and_agents_ask_the_same(self):
        with patch.object(m,"search",return_value={"results":[],"sources":[]}) as s:research._mods({"game":STORE,"text":"hud","version":None,"page":1})
        self.assertEqual(s.call_args[0][0]["sources"],{"nexus":"skyrimspecialedition","github":"Skyrim Special Edition","gamebanana":"25134"})

class Sources(test_v400.Work):
    """Which sources a work asks, and what it tells about the others."""
    def rows(self,v):return {s["provider"]:s["state"] for s in v["research"]["sites"]}
    def test_all_when_nothing_is_chosen(self):
        v=self.look(self.new(areas=["qol"]));self.assertEqual(self.rows(v),{"nexus":"consulted","thunderstore":"unclear_game","modrinth":"no_game","github":"consulted","gamebanana":"no_game","curseforge":"needs_key","modio":"needs_key","steam":"needs_key"});n=v["research"]["sites"][0];self.assertEqual((n["asked"],n["answered"],n["total"],n["shown"]),(1,1,2,1))
    def test_only_the_chosen_ones(self):
        v=self.look(self.new(areas=["qol"],sources=["nexus"]));self.assertEqual(self.asked[0]["sources"],{"nexus":"game"});r=self.rows(v);self.assertEqual((r["nexus"],{r[k] for k in r if k!="nexus"},v["research"]["chosen"]),("consulted",{"not_chosen"},["nexus"]))
        v=self.look(self.new(areas=["qol"],sources=["github","nexus"]));self.assertEqual(self.asked[-1]["sources"],{"nexus":"game","github":"Jogo"})
    def test_a_chosen_one_that_cannot_be_asked_is_told_and_no_other_takes_its_place(self):
        for source,state in (("thunderstore","unclear_game"),("curseforge","needs_key"),("gamebanana","no_game")):
            v=self.look(self.new(areas=["qol"],sources=[source]));self.assertEqual((self.asked,self.rows(v)[source],v["steps"][0]["state"],v["advice"]["why"]),([],state,"failed","not_searched"));self.assertIn("chosen sources",v["steps"][0]["note"])
    def test_a_game_that_the_person_names_for_one_site(self):
        w=self.new(areas=["qol"]);self.w("update",work=w,fields={"sites":{"thunderstore":"b"}});v=self.look(w);self.assertEqual(self.asked[0]["sources"]["thunderstore"],"b");self.assertEqual(next(s["how"] for s in v["research"]["sites"] if s["provider"]=="thunderstore"),"person")
    def test_a_site_that_fails_in_the_middle(self):
        self.search.side_effect=lambda q,*,allow_network:{"results":[],"sources":[{"provider":"nexus","status":"ok" if q["text"]=="UI" else "unavailable","total":0,"reason":None if q["text"]=="UI" else "HTTP 500"},{"provider":"github","status":"rate_limited","total":None,"reason":"HTTP 429"}]}
        v=self.look(self.new(areas=["textures","interface"]));r={s["provider"]:s for s in v["research"]["sites"]};self.assertEqual((r["nexus"]["state"],r["nexus"]["answered"],r["nexus"]["reason"],r["github"]["state"]),("partial",1,"HTTP 500","failed"))
    def test_found_mods_that_name_other_versions_are_not_nothing(self):
        self.search.side_effect=lambda q,*,allow_network:{"results":[{**test_v400.CLOSED,"game_versions":["1.0"]},{**test_v400.OWN,"title":"HUD VR","game_versions":[]}],"sources":[{"provider":p,"status":"ok","total":1} for p in q["sources"]]}
        v=self.look(self.new(areas=["qol"],version="1.2"));self.assertEqual((v["advice"]["choice"],v["advice"]["why"],v["advice"]["uses"]),("use","other_versions",["nexus:7"]));self.assertEqual([f.get("aimed") for f in v["research"]["found"]],[None,"VR"])
    def test_wrong_sources(self):
        for bad in (["nexus","x"],"nexus",[1]):
            with self.assertRaises(ValueError):self.new(sources=bad)
    def test_versions_and_other_editions(self):
        self.assertEqual(workshop._version({"game_versions":["1.6.1170"]},"1.6.1170.0"),"declared");self.assertEqual(workshop._version({"game_versions":["1.5.97"]},"1.6.1170.0"),"not_declared")
        self.assertEqual([workshop.aimed(t,g) for t,g in (("SkyUI VR",STORE),("SkyUI VR","Skyrim VR"),("VRAM Fix",STORE),("SkyUI",STORE))],["VR",None,None,None])

class Evidence(unittest.TestCase):
    """All evidence of a real search was shown as a hypothesis, because it was about the game and not about a mod."""
    def advice(self,*rows):
        d={"game":STORE,"files":[{"id":"A-1","name":"mod/main.lua"}],"research":{"found":[{"id":"nexus:7","title":"Big HUD","url":"https://www.nexusmods.com/lab/mods/7"}]},"analysis":{"loaders":[],"graphics":[],"anticheat":[],"engines":[{"engine":"creation","variant":"packaged"}],"game":{"title":STORE,"loaders":["SKSE64"],"graphics":["NVIDIA DLSS Super Resolution"],"apis":[{"name":"Direct3D 11","file":"a"}],"plugins":[{"guid":None,"name":"EngineFixes","version":"6"}]}}}
        return workshop.Workshop._advice(None,d,{"choice":"original","why":"x","evidence":[{"about":a,"kind":k,"text":"t"} for a,k in rows]})["evidence"]
    def test_what_the_engine_knows_keeps_its_class(self):
        rows=self.advice(("nexus:7","observed"),("Big HUD","inferred"),("https://www.nexusmods.com/lab/mods/7","observed"),("main.lua","observed"),("game","observed"),(STORE,"inferred"),("Skyrim Special Edition 1.6.1170","observed"),("SKSE64","observed"),("SKSE64 2.2.6","inferred"),("Direct3D 11","observed"),("creation","inferred"),("enginefixes","observed"))
        self.assertEqual([(r["of"],r["kind"]) for r in rows],[("mod","observed"),("mod","inferred"),("mod","observed"),("file","observed"),("game","observed"),("game","inferred"),("game","observed"),("installed","observed"),("installed","inferred"),("installed","observed"),("installed","inferred"),("installed","observed")]);self.assertEqual(rows[2]["about"],"nexus:7")
    def test_what_nobody_can_check_is_a_hypothesis_and_says_what_was_claimed(self):
        rows=self.advice(("nexus:404","observed"),("https://example.invalid/x","observed"),("ENB","inferred"),(None,"hypothesis"),("nexus:7","certain"),({},"observed"))
        self.assertEqual([(r["about"],r["kind"],r.get("claimed"),r.get("said")) for r in rows],[(None,"hypothesis","observed","nexus:404"),(None,"hypothesis","observed","https://example.invalid/x"),(None,"hypothesis","inferred","ENB"),(None,"hypothesis",None,None),("nexus:7","hypothesis",None,None),(None,"hypothesis","observed",None)])

class Engines(unittest.TestCase):
    def test_games_as_they_are_sold(self):
        for names,want in ((["SkyrimSE.exe","Data/Skyrim.esm","Data/Skyrim - Textures0.bsa"],"creation"),(["Runner/Content/Paks/pakchunk0-WindowsNoEditor.pak"],"unreal"),(["bin/x64/Cyberpunk2077.exe","archive/pc/content/basegame_1_engine.archive"],"redengine"),(["data.win","Game.exe"],"gamemaker"),(["game/csgo/gameinfo.gi"],"source2"),(["eldenring.exe","regulation.bin"],"fromsoft")):self.assertEqual([(c["engine"],c["variant"],c["confirmed"]) for c in engine_profile.clues(names)],[(want,"packaged",False)])
        self.assertEqual(engine_profile.clues(["Game.exe","Data/readme.txt"]),[]);self.assertEqual({c["engine"] for c in engine_profile.clues(["UnityPlayer.dll","data.win","x_Data/Managed/Assembly-CSharp.dll"])},{"unity"})

def plugin(*needs,old=False):
    body=b"HEDR"+struct.pack("<H",12)+b"\0"*12
    for n in needs:body+=b"MAST"+struct.pack("<H",len(n)+1)+n.encode()+b"\0"+b"DATA"+struct.pack("<H",8)+b"\0"*8
    return b"TES4"+struct.pack("<I",len(body))+b"\0"*(12 if old else 16)+body
class Managers(test_v420.Base):
    """The notes of the managers are written here in their documented forms; no manager ran."""
    def setUp(self):
        super().setUp();self.skyrim=self.base/"Skyrim";test_v420.write(self.skyrim,{"SkyrimSE.exe":b"MZ","Data/Skyrim.esm":plugin(),"Data/Update.esm":plugin("Skyrim.esm")});self.local=self.base/"AppData";self.keys={};self.disks=[]
        for p in (patch.dict(os.environ,{"LOCALAPPDATA":str(self.local),"APPDATA":str(self.base/"Roaming")}),patch.object(gamefind,"registry",side_effect=lambda k:self.keys.get(k,{})),patch.object(gamefind,"drives",side_effect=lambda:self.disks)):p.start();self.addCleanup(p.stop)
        self.id=self.call("games.link",project=self.p,path=str(self.skyrim))["id"]
    def organizer(self,at,folder=None,profile="Default"):
        path=str(folder or self.skyrim).replace("\\","\\\\");test_v420.write(at,{"ModOrganizer.ini":f"[General]\ngameName=Skyrim Special Edition\ngamePath=@ByteArray({path})\nselected_profile=@ByteArray({profile})\n\n[Settings]\nstyle=x\n".encode(),
            "profiles/Default/modlist.txt":"# This file was automatically generated\n+Unofficial Patch\n+SkyUI\n-Old Mod\n+Trees_separator\n+Sem número\n*DLC: Dawnguard\n".encode(),"profiles/Default/plugins.txt":b"# x\r\n*unofficial.esp\r\n*skyui.esp\r\n*gone.esp\r\noff.esp\r\n","profiles/Outro/modlist.txt":b"-SkyUI\n",
            "mods/SkyUI/meta.ini":b"[General]\ngameName=SkyrimSE\nmodid=12604\nversion=5.2.0.0\nnewestVersion=5.3\nrepository=Nexus\n","mods/SkyUI/skyui.esp":plugin("Skyrim.esm"),"mods/SkyUI/interface/map.swf":b"a","mods/Unofficial Patch/meta.ini":b"[General]\ngameName=SkyrimSE\nmodid=266\nversion=4.3.2\nnewestVersion=4.3.2.0\n","mods/Unofficial Patch/unofficial.esp":plugin("Skyrim.esm","off.esp","never.esm"),"mods/Unofficial Patch/Interface/Map.swf":b"b","mods/Old Mod/off.esp":plugin(),"mods/Old Mod/meta.ini":b"[General]\nmodid=5\n","mods/Sem n\u00famero/x.txt".encode().decode():b"x"})
    def read(self,**kw):return self.call("games.mods-read",project=self.p,game=self.id,**kw)["inventory"]
    def test_mod_organizer(self):
        self.organizer(self.local/"ModOrganizer/Skyrim");before={p:p.read_bytes() for p in self.local.rglob("*") if p.is_file()};d=self.read();self.assertEqual([(x["manager"],x["state"]) for x in d["managers"]],[("mo2","read"),("vortex","not_found"),("r2modman","not_found"),("nexusapp","not_supported"),("curseforge","not_supported")])
        self.assertEqual([(r["name"],r["state"],r["nexus"],r["version"],r["update"]) for r in d["mods"]],[("Unofficial Patch","active","266","4.3.2",False),("SkyUI","active","12604","5.2.0.0",True),("Old Mod","disabled","5",None,None),("Sem número","active",None,None,None)])
        self.assertEqual(d["overlaps"],[{"winner":"Unofficial Patch","other":"SkyUI","count":1,"files":["interface/map.swf"]}]);self.assertEqual({(x["plugin"],x["needs"],x["why"]) for x in d["order"]["missing"]},{("unofficial.esp","off.esp","mod_disabled"),("unofficial.esp","never.esm","not_there"),("gone.esp",None,"not_there")})
        see=lambda i,t="x":modinventory.state(d,{"id":i,"title":t},"skyrimspecialedition");self.assertEqual([see("nexus:12604")["state"],see("nexus:266")["state"],see("nexus:5")["state"],see("nexus:999"),see("github:a/b"),see("github:a/skyui","SkyUI")["why"]],["update","active","disabled",{"state":"unknown","why":"no_numbers"},{"state":"unknown","why":"other_source"},"same_name"])
        self.assertEqual(modinventory.state(d,{"id":"nexus:12604","title":"x"},"fallout4")["state"],"unknown")  # the same number in another game is another mod
        d["mods"]=[r for r in d["mods"] if r["nexus"]];self.assertEqual(see("nexus:999"),{"state":"absent"});self.assertEqual(self.call("games.mods",project=self.p,game=self.id)["inventory"]["mods"][0]["name"],"Unofficial Patch");self.assertEqual([r["state"] for r in self.read(profile="Outro")["mods"]],["disabled"])
        self.assertEqual(before,{p:p.read_bytes() for p in self.local.rglob("*") if p.is_file()})
        x=modinventory.brief(self.read());self.assertEqual((x["active"],x["disabled"]),(["Unofficial Patch 4.3.2","SkyUI 5.2.0.0","Sem número"],1));self.assertIn("gone.esp needs itself",x["missing_masters"])
    def test_a_portable_one_and_one_of_another_game(self):
        self.organizer(self.local/"ModOrganizer/Outro",folder=self.base);self.assertEqual(self.read()["managers"][0]["state"],"other_game");at=self.base/"portátil";self.organizer(at);self.assertEqual(len(self.read(folder=str(at))["mods"]),4);self.assertEqual(self.read()["chosen"],str(at))
        self.assertRaisesRegex(ValueError,"another game",self.read,folder=str(self.local/"ModOrganizer/Outro"));self.assertRaisesRegex(ValueError,"ModOrganizer.ini",self.read,folder=str(self.skyrim))
        (at/"profiles/Default/modlist.txt").unlink();self.assertEqual(self.read()["managers"][0]["state"],"failed")
    def mo2(self,**kw):return next(x for x in self.read(**kw)["managers"] if x["manager"]=="mo2")
    def test_a_portable_one_is_found_by_the_links_the_programs_and_the_usual_folders(self):
        """The owner had one that was "not found": only the folder of the named instances was read."""
        link=r"Software\Classes\nxm\shell\open\command";installed=r"Software\Microsoft\Windows\CurrentVersion\Uninstall";at=self.base/"Meus programas/Organizador";self.organizer(at)
        d=self.read();self.assertEqual(d["managers"][0]["state"],"not_found");self.assertEqual([(x["how"],x["found"]) for x in d["looked"]],[("instances",0),("links",0),("installed",0),("usual",0)])
        for key,value in ((link,{"":{"":f'"{at/"nxmhandler.exe"}" "%1"'}}),(installed,{"MO":{"displayname":"Mod Organizer 2","installlocation":str(at)}})):
            self.keys={key:value};x=self.mo2();self.assertEqual((x["state"],x["where"]),("read",str(at)))
        self.keys={link:{"":{"":'"C:\\other\\browser.exe" "%1"'}}};self.assertEqual(self.mo2()["state"],"not_found")
        self.keys={};test_v420.write(self.local/"ModOrganizer",{"nxmhandler.ini":f"[handlers]\n1\\games=skyrimse\n1\\executable={at/'ModOrganizer.exe'}\n".encode()});self.assertEqual(self.mo2()["where"],str(at));(self.local/"ModOrganizer/nxmhandler.ini").unlink()
        self.disks=[self.base/"disco"];usual=self.base/"disco/Modding/MO2";self.organizer(usual);self.assertEqual(self.mo2()["where"],str(usual))
    def test_no_disk_is_searched(self):
        self.disks=[self.base];self.organizer(self.base/"a/b/MO2");self.assertEqual(self.mo2()["state"],"not_found")
    def test_the_program_without_an_instance_and_a_wrong_game_say_so(self):
        at=self.base/"MO2";test_v420.write(at,{"ModOrganizer.exe":b"MZ"});self.disks=[self.base];self.assertEqual({k:v for k,v in self.mo2().items() if k!="manager"},{"state":"no_instance","where":str(at)})
        self.organizer(at,folder=self.base);x=self.mo2();self.assertEqual((x["state"],x["game"],x["folder"]),("other_game","Skyrim Special Edition",str(self.base)))
    def test_another_folder_of_the_same_game_is_read_only_when_chosen(self):
        copy=self.base/"Stock Game";exe=self.call("games.show",project=self.p,game=self.id)["exe"] or "SkyrimSE.exe";test_v420.write(copy,{exe:b"MZ","Data/Skyrim.esm":plugin()});at=self.base/"lista";self.organizer(at,folder=copy);self.keys={r"Software\Microsoft\Windows\CurrentVersion\Uninstall":{"x":{"displayname":"Mod Organizer","installlocation":str(at)}}}
        d=self.read();self.assertEqual((d["managers"][0]["state"],d["managers"][0]["folder"],d["mods"]),("other_copy",str(copy),[]));d=self.read(folder=str(at));self.assertEqual((d["managers"][0]["state"],d["managers"][0]["copy"],len(d["mods"])),("read",str(copy),4))
    def test_the_last_used_of_two_is_read_and_the_other_is_named(self):
        a=self.local/"ModOrganizer/Velho";b=self.base/"MO2";self.disks=[self.base];self.organizer(a);self.organizer(b,profile="Outro");os.utime(a/"ModOrganizer.ini",(1000,1000));d=self.read();self.assertEqual([(x["state"],x["where"]) for x in d["managers"] if x["manager"]=="mo2"],[("read",str(b)),("other_instance",str(a))]);self.assertEqual(len(d["mods"]),1);self.assertEqual(len(self.read(folder=str(a))["mods"]),4)
        self.assertEqual(self.read()["chosen"],str(a));self.assertEqual((self.read(forget=True)["chosen"],self.mo2()["where"]),(None,str(b)))
    def test_what_can_be_chosen(self):
        at=self.base/"x/MO2";self.organizer(at)
        for p in (at,at.parent,at/"mods",at/"profiles"):self.assertEqual(self.mo2(folder=str(p))["where"],str(at))
        only=self.base/"programa";test_v420.write(only,{"ModOrganizer.exe":b"MZ"});self.organizer(self.local/"ModOrganizer/Skyrim");self.assertEqual(self.mo2(folder=str(only))["where"],str(self.local/"ModOrganizer/Skyrim"))
    def test_vortex_for_other_games_and_deep_folders(self):
        self.assertEqual(self.vortex(),{"manager":"vortex","state":"not_found"});(self.base/"Roaming/Vortex/finalfantasy12/mods").mkdir(parents=True);(self.base/"Roaming/Vortex/plugins").mkdir();self.assertEqual(self.vortex(),{"manager":"vortex","state":"not_deployed","games":["finalfantasy12"]})
        test_v420.write(self.skyrim,{"Game/Content/Paks/~mods/vortex.deployment.json":json.dumps({"deploymentTime":1790000000000,"files":[{"source":"Um","relPath":"a"}]}).encode()});self.assertEqual((self.vortex()["state"],self.vortex()["mods"]),("read",1))
    def vortex(self):return next(x for x in self.read()["managers"] if x["manager"]=="vortex")
    def test_vortex(self):
        stage=self.base/"staging";name="SkyUI_5_2_SE-12604-5-2SE-1541888088"
        for n in (name,"Outro-7-1-0-1600000000","Feito em casa"):(stage/n).mkdir(parents=True)
        files=[{"relPath":f"a{i}","source":name,"target":"","time":1} for i in range(3)]+[{"relPath":"b","source":"Feito em casa","target":"","time":1}];(self.skyrim/"Data/vortex.deployment.json").write_text(json.dumps({"instance":"x","version":1,"deploymentMethod":"hardlink_activator","deploymentTime":1790000000000,"stagingPath":str(stage),"targetPath":str(self.skyrim/"Data"),"files":files}),encoding="utf-8",newline="\n")
        d=self.read();self.assertEqual([(r["name"],r["state"],r["nexus"],r["version"],r["files"]) for r in d["mods"]],[("Feito em casa","active",None,None,1),("SkyUI 5 2 SE","active","12604","5.2SE",3),("Outro","disabled","7","1.0",None)]);self.assertEqual(next(x["deployed"] for x in d["managers"] if x["manager"]=="vortex"),1790000000);self.assertEqual(modinventory.state(d,{"id":"nexus:12604","title":"x"},"skyrimspecialedition")["state"],"active")
        (self.skyrim/"Data/vortex.deployment.json").write_text("{",encoding="utf-8",newline="\n");self.assertEqual(next(x["state"] for x in self.read()["managers"] if x["manager"]=="vortex"),"failed")
    def test_without_a_manager_nothing_is_claimed(self):
        d=self.read();self.assertEqual((d["mods"],modinventory.state(d,{"id":"nexus:1","title":"x"},"skyrimspecialedition")),([],{"state":"unknown","why":"no_manager"}));self.assertEqual(modinventory.state(None,{"id":"nexus:1"})["why"],"not_read")
    def test_older_headers(self):
        p=self.base/"o.esp";p.write_bytes(plugin("Oblivion.esm",old=True));self.assertEqual(modinventory.masters(p),["Oblivion.esm"]);p.write_bytes(b"x"*30);self.assertRaises(ValueError,modinventory.masters,p)
if __name__=="__main__":unittest.main()
