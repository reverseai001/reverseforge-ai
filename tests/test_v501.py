"""4.9: what could only be asked with a command is in the window: which mods the loaders of a linked game would start, and the limit for the cloud."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
sys.path.insert(0,str(HERE))
import test_v420
from gamesfake import program,write
from test_v20 import data,dll
from reverseforge import cloud,modbuild,modinventory
from reverseforge.skse_plugin import pack

class Loaders(test_v420.Base):
    def look(self,game=None):return self.call("games.mods-start",project=self.p,game=game or self.game)
    def linked(self,files):
        at=self.base/"Jogo";write(at,{"Jogo.exe":program((1,0,0,0)),**files});self.game=self.call("games.link",project=self.p,path=str(at),confirmed=True)["id"];return at
    def one(self,name):return next(x for x in self.look()["loaders"] if x["loader"]==name)
    def test_a_game_without_a_loader(self):
        at=self.linked({});before=self.tree(at);self.assertEqual(self.look()["loaders"],[]);self.assertEqual(self.tree(at),before)
    def test_ue4ss(self):
        mods="Space/Binaries/Win64/ue4ss/Mods/";at=self.linked({mods+"mods.txt":b"no colon\nA : 1\nGone : 1\nB : 0\n",mods+"A/Scripts/main.lua":b"x",mods+"B/Scripts/main.lua":b"x",mods+"C/enabled.txt":b"",mods+"C/Scripts/main.lua":b"x","Engine/Binaries/Win64/x.dll":b"x"});before=self.tree(at)
        x=self.one("UE4SS");self.assertEqual((x["folder"],[m["name"] for m in x["starts"]],[(m["name"],m["why"]) for m in x["stopped"]]),(mods[:-1],["A","C"],[("B","not_enabled")]));self.assertIn({"kind":"listed_but_not_installed","name":"Gone"},x["issues"]);self.assertIn({"kind":"line_ignored","name":"mods.txt, 1"},x["issues"]);self.assertEqual(self.tree(at),before)
    def test_skse_by_the_version_in_the_program(self):
        at="Data/SKSE/Plugins/";made=lambda **k:dll(data(**k));files={at+"Good.dll":made(name=b"Good",versions=[pack("1.6.1170")]),at+"Old.dll":made(name=b"Old",versions=[pack("1.5.97")]),at+"Lib.dll":made(name=b"Lib",independence=1|4),at+"helper.dll":dll(names=("Other",)),at+"broken.dll":b"MZ"}
        folder=self.linked({"SkyrimSE.exe":program((1,6,1170,0)),**files});x=self.one("SKSE64");self.assertEqual((x["runtime"],[m["name"] for m in x["starts"]],[(m["name"],m["why"]) for m in x["stopped"]]),("1.6.1170",["Good"],[("Old","runtime_not_listed")]));self.assertEqual({m["name"]:m["why"] for m in x["open"]},{"Lib":"address_library_file_for_this_runtime","broken.dll":"unread"})
        write(folder,{at+"versionlib-1-6-1170-0.bin":b"x"});self.assertEqual({m["name"] for m in self.one("SKSE64")["starts"]},{"Good","Lib"})
        write(folder,{"SkyrimSE.exe":b"MZ"});x=self.one("SKSE64");self.assertEqual((x["runtime"],x["starts"],x["stopped"]),(None,[],[]))  # no version, so nothing is claimed
    @unittest.skipUnless(modbuild.compiler(),".NET SDK")
    def test_bepinex(self):
        work=self.base/"w";work.mkdir();stub=HERE/"fixtures/bepinex/Stubs.cs";code=lambda g,extra="":f'using BepInEx; {extra}[BepInPlugin("{g}","Mod {g}","1.2.0")] public class P_{g} : BaseUnityPlugin {{ }}'
        def make(name,text=None):
            src=stub if text is None else work/(name+".cs")
            if text:src.write_text(text,encoding="utf-8")
            out=work/name;out.mkdir();modbuild.build([(src,src.name),*([(work/"BepInEx/BepInEx.dll","BepInEx.dll")] if text else [])],out,work/(name+"-w"),name=name,seconds=100);return (out/(name+".dll")).read_bytes()
        core=make("BepInEx");at=self.linked({"BepInEx/core/BepInEx.dll":core,"BepInEx/Plugins/a/One.dll":make("One",code("one")),"BepInEx/Plugins/Two.dll":make("Two",code("two",'[BepInDependency("missing")]')),"BepInEx/Plugins/native.dll":program()});before=self.tree(at)
        x=self.one("BepInEx");self.assertEqual(x["starts"],[{"name":"Mod one","version":"1.2.0","file":"a/One.dll"}]);self.assertEqual(x["stopped"],[{"name":"Mod two","why":"missing_dependency","needs":["missing"]}]);self.assertEqual(self.tree(at),before)
    def test_one_damaged_folder_does_not_hide_the_others(self):
        mods="Space/Binaries/Win64/Mods/";self.linked({mods+"A/enabled.txt":b"",mods+"A/Scripts/main.lua":b"x","BepInEx/plugins/x.dll":b"x"})
        with patch("reverseforge.bepinex.review",side_effect=ValueError("Plugin file cap")):r=self.look()["loaders"]
        self.assertEqual([(x["loader"],x.get("problem")) for x in r],[("BepInEx","Plugin file cap"),("UE4SS",None)])
    def test_every_reason_has_words(self):
        import re
        ui=(HERE.parents[0]/"studio/ui/inventory.js").read_text(encoding="utf-8");src=lambda n:(HERE.parents[0]/f"reverseforge/{n}.py").read_text(encoding="utf-8")
        for n in ("bepinex","ue4ss"):
            for k in set(re.findall(r'"kind":"([a-z_]+)"',src(n)))-{"bepinex","listed_in_another_folder","same_name_in_two_folders","bepinex-review","bepinex-plugin"}:
                with self.subTest(k):self.assertRegex(ui,rf"\b{k}: \"")

class Limit(test_v420.Base):
    def test_the_limit_is_kept_and_has_bounds(self):
        with patch.object(cloud,"_book",lambda:self.base/"cloud.json"):
            r=self.call("cloud.limit",usd=12);self.assertEqual(r["budget_usd"],12);self.assertEqual(cloud.usage()["budget_usd"],12)
            for bad in (-1,301,2.5,"5",True):
                with self.subTest(bad),self.assertRaises(ValueError):self.call("cloud.limit",usd=bad)
            self.assertEqual(cloud.usage()["budget_usd"],12)

if __name__=="__main__":unittest.main()
