"""What r2modman notes about a game, and what the Studio may say about a found mod. The notes are written here in the form of that program; it never ran."""
import os
import unittest
import sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import test_v420
from reverseforge import gamefind,modinventory,modlibrary

MOD="""- manifestVersion: 1
  name: {name}
  authorName: {team}
  websiteUrl: https://example.invalid
  displayName: {shown}
  description: >-
    enabled: false
    a text over two lines
  gameVersion: '0'
  networkMode: both
  dependencies:{needs}
  versionNumber:
    major: {v[0]}
    minor: {v[1]}
    patch: {v[2]}
  enabled: {on}
  icon: C:\\x\\icon.png
"""
def notes(*rows):return "".join(MOD.format(name=n,team=n.split("-")[0],shown=n.split("-")[1],v=v,on=str(on).lower(),needs="".join(f"\n    - {x}" for x in needs) or " []") for n,v,on,needs in rows).encode()

class R2(test_v420.Base):
    def setUp(self):
        super().setUp();self.game=self.base/"Lethal Company";test_v420.write(self.game,{"Lethal Company.exe":b"MZ"});self.roaming=self.base/"Roaming"
        for p in (patch.dict(os.environ,{"LOCALAPPDATA":str(self.base/"AppData"),"APPDATA":str(self.roaming)}),patch.object(gamefind,"registry",side_effect=lambda k:{}),patch.object(gamefind,"drives",side_effect=lambda:[])):p.start();self.addCleanup(p.stop)
        self.id=self.call("games.link",project=self.p,path=str(self.game))["id"]
        self.rows=(("Team_A-HudPlus",(1,2,3),True,["BepInEx-BepInExPack-5.4.2100","Team_B-Off-1.0.0","Gone-Lib-2.0.0"]),("BepInEx-BepInExPack",(5,4,2100),True,[]),("Team_B-Off",(1,0,0),False,["Never-Asked-1.0.0"]))
    def read(self,**kw):return self.call("games.mods-read",project=self.p,game=self.id,**kw)["inventory"]
    def told(self,d,k="r2modman"):return next(x for x in d["managers"] if x["manager"]==k)
    def test_a_profile_is_read_with_its_dependencies(self):
        at=self.roaming/"r2modmanPlus-local/LethalCompany";test_v420.write(at,{"profiles/Default/mods.yml":notes(*self.rows),"profiles/Vazio/mods.yml":b"[]\n"});os.utime(at/"profiles/Vazio/mods.yml",(1000,1000));before={p:p.read_bytes() for p in self.roaming.rglob("*") if p.is_file()}
        d=self.read();m=self.told(d);self.assertEqual((m["state"],m["profile"],m["profiles"],m["mods"]),("read","Default",["Default","Vazio"],3))
        self.assertEqual([(r["name"],r["state"],r["site"],r["version"]) for r in d["mods"]],[("HudPlus","active","thunderstore:Team_A-HudPlus","1.2.3"),("BepInExPack","active","thunderstore:BepInEx-BepInExPack","5.4.2100"),("Off","disabled","thunderstore:Team_B-Off","1.0.0")])
        # Only what an active mod asks for counts, and an empty profile is no error.
        self.assertEqual(d["order"]["missing"],[{"plugin":"HudPlus","needs":"Team_B-Off-1.0.0","why":"mod_disabled","mod":"Off"},{"plugin":"HudPlus","needs":"Gone-Lib-2.0.0","why":"not_there"}]);self.assertEqual(self.read(profile="Vazio")["mods"],[]);self.assertEqual(before,{p:p.read_bytes() for p in self.roaming.rglob("*") if p.is_file()})
        self.assertIn("HudPlus needs Gone-Lib-2.0.0",modinventory.brief(d)["missing_masters"])
    def test_the_five_states_and_why_one_is_unknown(self):
        test_v420.write(self.roaming/"Thunderstore Mod Manager/DataFolder/LethalCompany",{"profiles/Default/mods.yml":notes(*self.rows)});d=self.read();self.assertEqual(self.told(d,"tmm")["state"],"read")
        see=lambda i,v=None,t="x":modinventory.state(d,{"id":i,"title":t,"version":v})
        self.assertEqual([see("thunderstore:Team_A-HudPlus")["state"],see("thunderstore:Team_A-HudPlus","1.2.3")["state"],see("thunderstore:team_a-hudplus","1.10.0"),see("thunderstore:Team_B-Off","9.0.0")["state"],see("thunderstore:Other-Mod")],["active","active",{"state":"update","name":"HudPlus","version":"1.2.3","manager":"tmm","newest":"1.10.0"},"disabled",{"state":"absent"}])
        # This program knows nothing about other sites: no list of theirs, no word about them.
        self.assertEqual([see(i)["why"] for i in ("nexus:5","modrinth:abc","github:a/b")],["no_manager","other_source","other_source"]);self.assertEqual(see("nexus:5",t="Hud Plus")["why"],"same_name");self.assertEqual(modinventory.state(None,{"id":"nexus:5"})["why"],"not_read")
    def test_an_installation_of_the_studio_keeps_the_site_of_the_file(self):
        library={"mods":[{"key":"modrinth:hud","provider":"modrinth","id":"AbC123","game":None,"files":[{"artifact":"A-1","version":"2.0"}]}]};install={"installs":[{"state":"installed","title":"Hud","file":"A-1","files":3},{"state":"removed","title":"Old","file":"A-2","files":1},{"state":"installed","title":"Próprio","file":"A-3","files":1}]}
        with patch.object(modlibrary,"listing",return_value=library),patch.object(modinventory.modinstall,"listing",return_value=install):d=self.read()
        self.assertEqual([(r["name"],r["site"],r["version"]) for r in d["mods"]],[("Hud","modrinth:AbC123","2.0"),("Próprio",None,None)]);self.assertEqual(modinventory.state(d,{"id":"modrinth:AbC123","title":"Hud","version":"2.1"})["state"],"update")
        self.assertEqual(modinventory.state(d,{"id":"modrinth:other","title":"Outro"})["why"],"other_source")
    def test_other_names_other_games_and_a_chosen_profile(self):
        at=self.base/"dados/Outro Nome";test_v420.write(at,{"profiles/Meu/mods.yml":notes(self.rows[1])});self.assertEqual(self.told(self.read())["state"],"not_found")
        test_v420.write(self.roaming/"r2modmanPlus-local/RiskOfRain2",{"profiles/Default/mods.yml":notes(self.rows[1])});m=self.told(self.read());self.assertEqual((m["state"],m["games"]),("no_profile",["RiskOfRain2"]))
        for folder in (at/"profiles/Meu",at/"profiles",at):d=self.read(folder=str(folder));self.assertEqual((self.told(d)["profile"],len(d["mods"]),d["chosen"]),("Meu",1,str(folder)))
        self.assertEqual(self.told(self.read())["state"],"read");self.assertEqual(self.told(self.read(forget=True))["state"],"no_profile");self.assertRaisesRegex(ValueError,"Choose the folder",self.read,folder=str(self.game))
        (at/"profiles/Meu/mods.yml").write_text("mods: 3\nx: y\n",encoding="utf-8",newline="\n");self.assertEqual(self.told(self.read(folder=str(at)))["state"],"failed")
    def test_what_the_profile_would_start_is_looked_at_too(self):
        at=self.roaming/"r2modmanPlus-local/LethalCompany";test_v420.write(at,{"profiles/Default/mods.yml":notes(self.rows[1]),"profiles/Default/BepInEx/plugins/x.txt":b"x"});self.read()
        r=self.call("games.mods-start",project=self.p,game=self.id);self.assertEqual([(x["loader"],x["folder"]) for x in r["loaders"]],[("BepInEx",str(at/"profiles/Default/BepInEx/plugins"))]);self.assertFalse(r["organizer"])

if __name__=="__main__":unittest.main()
