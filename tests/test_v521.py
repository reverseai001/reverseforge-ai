"""5.0: what can be modernized in a linked game. The games are folders of gamesfake.py; the index and the rules are real."""
import re
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
from gamesfake import program,write
from test_v360 import png
from test_v420 import Base
from reverseforge import modernize

UI=Path(__file__).resolve().parents[1]/"studio/ui/games.js"
class Modern(Base):
    def look(self,path=None):
        i=self.ready(path);r=self.g("modernize",game=i);self.areas={a["area"]:a for a in r["areas"]};return r
    def why(self,area):return [w["code"] for w in self.areas[area]["why"]]
    def state(self,area):return self.areas[area]["state"]
    def made(self,name,files):f=self.base/name;write(f,files);return f
    def test_a_unity_game_with_loose_textures(self):
        write(self.lab,{"tex/muro.png":png(16,8)});before=self.tree(self.lab);r=self.look();self.assertEqual(self.tree(self.lab),before);self.assertEqual(r["game"]["title"],"Lab Game")
        self.assertEqual((self.state("textures"),self.areas["textures"]["why"][0]["files"]),("possible",["tex/muro.png"]));self.assertEqual((self.state("interface"),self.why("interface")),("possible",["unity_mono","loader"]));self.assertEqual(self.state("upscaling"),"depends");self.assertIn("motion_vectors",self.areas["upscaling"]["needs"])
        self.assertEqual(self.state("port"),"no")
    def test_an_old_game_gets_no_promise(self):
        self.look(self.pc/"GOG/Old");self.assertEqual((self.state("upscaling"),self.why("upscaling")),("no",["api","old_api"]));self.assertIn("bits32",self.why("performance"));self.assertEqual([self.state(a) for a in ("textures","interface","resolution")],["unknown"]*3)
    def test_nothing_known_is_called_unknown(self):
        self.look(self.made("Vazio",{"jogo.exe":program(),"dados.bin":b"x"}));self.assertEqual({a:self.state(a) for a in self.areas if self.state(a)!="unknown"},{"performance":"depends","port":"no"})
    def test_what_the_game_brings_already(self):
        f=self.made("Novo",{"Novo/Binaries/Win64/Novo-Win64-Shipping.exe":program(dlls=("d3d12.dll",)),"Novo/Content/Paks/a.pak":b"x"*9,"Engine/nvngx_dlss.dll":b"x","libxess.dll":b"x","reshade.ini":b"","EasyAntiCheat/x.exe":program(seed=3),"Engine/xinput1_3.dll":b"x"})
        r=self.look(f);self.assertEqual((self.state("upscaling"),self.areas["upscaling"]["why"][0]["names"]),("possible",["DLSS","XeSS"]));self.assertEqual((self.state("textures"),self.why("textures")),("depends",["packed"]));self.assertEqual((self.state("light"),self.areas["light"]["needs"][0]),("possible","screen_only"));self.assertIn("pads",self.why("controls"));self.assertEqual((r["warnings"],r["anticheat"]),(["anticheat"],["Easy Anti-Cheat"]))
    def test_a_project_with_its_source(self):
        self.look(self.made("Fonte",{"project.godot":b"[application]\n","a.png":png(8,8),"b.glsl":b"void main(){}"}));self.assertEqual([self.state(a) for a in ("port","interface","textures","light")],["possible","possible","possible","depends"])
    def test_before_the_index(self):
        i=self.g("link",path=str(self.lab))["id"]
        with self.assertRaisesRegex(ValueError,"not indexed"):self.g("modernize",game=i)
    def test_the_window_has_words_for_every_code(self):
        code=Path(modernize.__file__).read_text();ui=UI.read_text(encoding="utf-8")
        def keys(name):return set(re.findall(r"(?:[{,] )(\w+): ",re.search(r"const "+name+r" = (\{.*\});",ui)[1]))
        self.assertEqual(set(re.findall(r'saw\("(\w+)"',code))-keys("MODERN_WHY"),set());self.assertEqual(set(re.findall(r'area\("(\w+)"',code)),keys("MODERN"));self.assertEqual(set(modernize.STATES),keys("CAN"))
        needs={n for l in code.splitlines() for x in re.findall(r"(?<![\w\])])\[((?:\"\w+\",?)+)\]",l.split('"why"')[0]) for n in re.findall(r'"(\w+)"',x)}-{"anticheat","partial","changed"};self.assertEqual(needs-keys("MODERN_NEEDS"),set());self.assertGreater(len(needs),12)

if __name__=="__main__":unittest.main()
