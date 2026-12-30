"""Where a graphics technology comes from, and an old index that is understood again (QA RF-09).
Programs are built byte by byte; no game and no library of a maker is used."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
from gamesfake import write
from reverseforge import engine_profile,games,modernize,projects
from test_v450 import native

class Origin(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.base=Path(t.name).resolve();self.root=self.base/"p";projects.init(self.root,"demo","Demo",authorized=True);self.lab=self.base/"Jogo"
    def linked(self,files):
        write(self.lab,files);g=games.Games();i=g.link(self.root,str(self.lab),authorized=True)["id"];games.index(self.root,i);return i
    def how(self,i):return {(x["name"],x["how"]):x["file"] for x in games.fresh(self.root,i)["profile"]["technologies"]}
    def test_each_origin_is_told_apart(self):
        i=self.linked({"SkyrimSE.exe":native(["libxess.dll","NVNGX_DLSSG.DLL"]),"Data/Skyrim.esm":b"TES4","Data/Skyrim - Textures0.bsa":b"BSA\0","Data/SKSE/Plugins/Upscaling/nvngx_dlss.dll":native(),"libxess.dll":native(),"nvngx_dlssg.dll":native(),"d3d11.dll":native(),"D3D12/D3D12Core.dll":native(),"tools/vulkan-1.dll":native()})
        self.assertEqual(self.how(i),{("NVIDIA DLSS Super Resolution","mod"):"Data/SKSE/Plugins/Upscaling/nvngx_dlss.dll",("Intel XeSS","named"):"libxess.dll",("NVIDIA DLSS Frame Generation","named"):"nvngx_dlssg.dll",("Direct3D 11","replaces"):"d3d11.dll",("DirectX 12 Agility SDK","file"):"D3D12/D3D12Core.dll",("Vulkan","file"):"tools/vulkan-1.dll"})
        p=games.fresh(self.root,i)["profile"];self.assertEqual(([a["name"] for a in p["apis"]],[e["engine"] for e in p["engines"]]),(["Direct3D 11"],["creation"]))
    def test_an_upscaler_of_a_mod_is_not_an_option_of_the_game(self):
        i=self.linked({"SkyrimSE.exe":native(),"Data/Skyrim.esm":b"TES4","Data/SKSE/Plugins/nvngx_dlss.dll":native()})
        a=next(x for x in modernize.advice(self.root,i)["areas"] if x["area"]=="upscaling");self.assertEqual((a["state"],a["why"],a["needs"]),("depends",[{"code":"mod_upscaler","names":["DLSS"]}],["test"]))
    def test_a_name_across_two_parts_of_a_program_is_found(self):
        p=self.base/"a.exe";n=8*games.MIB;p.write_bytes(b"\0"*(n-4)+b"libxess.dll"+b"\0"*10+"nvngx_dlss.dll".encode("utf-16-le"));self.assertEqual(games._names_in(p,{"libxess.dll","nvngx_dlss.dll","sl.interposer.dll"}),{"libxess.dll","nvngx_dlss.dll"})
    def test_an_index_of_an_older_version_is_understood_again(self):
        # As the 4.4 left it: the files are listed, and Creation Engine was not known yet.
        with patch.object(engine_profile,"clues",return_value=[]):i=self.linked({"SkyrimSE.exe":native(),"Data/Skyrim.esm":b"TES4"})
        d=games.load(self.root,i);self.assertEqual(d["profile"]["engines"],[]);self.assertEqual(games.fresh(self.root,i)["profile"]["engines"],[])
        for k in ("rules","technologies"):del d["profile"][k]
        games._save(self.root,d);seen=games.Games().list(self.root)["games"][0]["profile"];self.assertEqual(seen["engines"][0]["engine"],"creation");self.assertEqual({k:seen[k] for k in ("at","partial","last")},{k:d["profile"][k] for k in ("at","partial","last")});self.assertEqual(games.load(self.root,i)["profile"]["rules"],games.RULES)
        with patch.object(games,"_profile",side_effect=AssertionError):games.Games().list(self.root)
        # Away, the last words stay.
        d=games.load(self.root,i);del d["profile"]["rules"];games._save(self.root,d);self.lab.rename(self.base/"Longe");self.assertEqual(games.Games().list(self.root)["games"][0]["profile"]["engines"][0]["engine"],"creation")

if __name__=="__main__":unittest.main()
