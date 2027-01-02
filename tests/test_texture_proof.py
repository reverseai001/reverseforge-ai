"""What a package says of its own textures, and the one judge that hears it. The pattern of names is the one that the owner found in a real game: aircon_00, _n and _spec before the hashes. All files are made here."""
import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge import chainner,modpacks,projects,texture_kinds as kinds,texture_names as names,texture_proof as proof,texture_sets as sets
from tests.phyre_files import model,texture
from tests.test_packs import vbf
try:
    import numpy as np
    from PIL import Image
except ImportError:np=None

A="0123456789abcdef";B="fedcba9876543210";C="a1b2c3d4e5f60718";ROOT="gamedata/d3d11/artdata/"
def dds(w=16,h=16):return texture("DXT5",w,h,1,bytes([128]*(w*h)))
def pooled(n,a=A,b=B,x="1f"):return f"{ROOT}shared/map/{n}_{a}{b}{x}.dds.phyre"
def tables(rows):return "".join(f"/GameData/D3D11/{a}.phyre\r\nx:/build/D3D11/{b}\r\n" for a,b in rows).encode()

class Names(unittest.TestCase):
    def test_hashes_are_cut_only_for_reading(self):
        for a,b in ((f"aircon_00_{A}{B}1f.dds","aircon_00.dds"),(f"aircon_00_n_{A}{B}1f.dds","aircon_00_n.dds"),(f"aircon_00_spec_{A}_{B}_1f.dds","aircon_00_spec.dds"),(f"x/y/aircon_00_{A}{B}.dds.phyre","x/y/aircon_00.dds.phyre"),(f"wall_{A.upper()}{B}0a3.dds","wall.dds"),
                ("rbn0100_fence_00.dds",)*2,("deadbeefcafe.dds",)*2,("cafe_facade_deadbeef.dds",)*2,(f"{A}{B}.dds",)*2,("wall_20240101.dds",)*2,("n_00.dds",)*2):
            with self.subTest(a):self.assertEqual(b,names.without_hashes(a))
    def test_the_pattern_of_the_real_inventory(self):
        """3,036 of 9,529 shared textures end in _n and 3,000 in _spec before their hashes, and all were called a color."""
        v=[pooled("aircon_00")[:-6],pooled("aircon_00_n",C)[:-6],pooled("aircon_00_spec",B)[:-6],pooled("lone_00")[:-6]];r={p:kinds.tell(p,game="ffxii") for p in v}
        self.assertEqual([None,"normal","specular",None],[r[p]["map"]["value"] for p in v],"a name without an ending says nothing by itself");self.assertEqual(v,[x["path"] for x in r.values()],"and the path is the one of the file")
        e=kinds.read_names(kinds.packs()["ffxii"],v);self.assertEqual(1,len({e[p]["material"] for p in v[:3]}));self.assertEqual([True,True,True,False],[e[p]["beside"] for p in v])
        told,a,_=kinds.judge([kinds.listed_only(p) for p in v],pack=kinds.packs()["ffxii"],sure=True);self.assertEqual(["color","normal","specular",None],[a[p]["map"]["value"] for p in v]);self.assertNotIn("roughness",{a[p]["map"]["value"] for p in v})
    def test_letters_of_a_hash_are_no_ending(self):
        # Hashes that end like an ending for a map: _d, _ao ... must not speak.
        for x in ("d","bc","ad","e"):
            with self.subTest(x):self.assertIsNone(kinds.tell(f"{ROOT}shared/map/thing_{A}{B}_{x}.dds",game="ffxii")["map"]["value"])
    def test_other_games_keep_their_rules(self):
        p=f"textures/x/wall_{A}{B}_n.dds";self.assertEqual("normal",kinds.tell(p,game="skyrim")["map"]["value"]);self.assertEqual("normal",kinds.tell("textures/x/wall_n.dds",game="skyrim")["map"]["value"])
    def test_a_folder_or_a_code_of_a_place_teaches_nothing(self):
        d=kinds.packs()["ffxii"];v=[f"{ROOT}map/rbn01/rbn010{i}/tex/rbn0100_thing{chr(97+i)*3}.dds" for i in range(6)];rows=[kinds.listed_only(p) for p in v]
        for r in rows[:3]:r["own_kinds"]=json.dumps({"stuff":"stone"})
        with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{"REVERSEFORGE_HOME":t}),patch.object(kinds,"_remembered",lambda game:({},{(kinds._seat("",p),"stuff"):"stone" for p in v})):
            _,a,ends=kinds.judge(rows,pack=d,sure=True);self.assertEqual(["stone"]*3+[None]*3,[a[p]["stuff"]["value"] for p in v]);self.assertNotIn("rbn",[x["word"] for x in kinds.open_words(a,ends)])

class Package(unittest.TestCase):
    """A package with a shared folder, the two tables that name what lies there, and models."""
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.base=Path(t.name).resolve();p=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"home")});p.start();self.addCleanup(p.stop)
    def pack(self,*,bad=False,more=()):
        o="ArtData/map/own01/own0101/tex/";s="ArtData/shared/map/";h=lambda n,a=A:f"{s}{n}_{a}{B}1f.dds"
        files={h("aircon_00"):dds(),h("aircon_00_n"):dds(),h("aircon_00_spec"):dds(),h("aircon_00",C):dds(),h("aircon_00_n",C):dds(),h("lone_00"):dds(),h("StoneWall_00"):dds(),h("worn_00_n"):dds()}
        t=tables([(o+"aircon_00.dds",h("aircon_00")+".phyre"),(o+"aircon_00_n.dds",h("aircon_00_n")+".phyre"),(o+"aircon_00_spec.dds",h("aircon_00_spec")+".phyre"),(o.replace("0101","0102")+"aircon_00.dds",h("aircon_00",C)+".phyre"),(o.replace("0101","0102")+"aircon_00_n.dds",h("aircon_00_n",C)+".phyre"),(o+"OldStoneWall.dds",h("StoneWall_00")+".phyre"),(o+"worn_00_n.dds",h("worn_00_n")+".phyre")])
        ids=f"{o.replace('0101','0103')}aircon_00.dds\n{o}aircon_00.dds\n".encode()
        b=vbf([*((f"gamedata/d3d11/{k}.phyre".lower(),v) for k,v in files.items()),("gamedata/d3d11/artdata/shared/phyremaps.txt",b"one line" if bad else t),("gamedata/d3d11/artdata/shared/idmaps.txt",ids),
            ("gamedata/d3d11/artdata/map/own01/own0101/scene.dae.phyre",model(picture=o+"aircon_00.dds")),("gamedata/d3d11/artdata/map/own01/own0103/scene.dae.phyre",model(picture=o.replace("0101","0103")+"aircon_00.dds")),("gamedata/d3d11/artdata/map/own01/own0104/scene.dae.phyre",model(picture=o+"worn_00_n.dds")),("gamedata/d3d11/artdata/map/own01/bad.dae.phyre",b"no model"),*more])
        p=self.base/"own.vbf";p.write_bytes(b);self.h=lambda n,a=A:f"gamedata/d3d11/{h(n,a)}".lower();return p
    def test_the_game_names_its_shared_textures_and_says_what_they_are_for(self):
        r=proof.read(self.pack(),game="ffxii");f=r["files"];h=self.h
        self.assertEqual({"phyremaps.txt":7,"idmaps.txt":1},r["read"]["tables"]);self.assertEqual((3,1,4),(r["read"]["models"],sum(r["read"]["not_read"].values()),r["read"]["files_looked_at"]))
        a=f[h("aircon_00")];self.assertEqual("color",a["map"]);self.assertIn("2 models",a["why"],"one names it, another names a texture of another place that the table leads to this one")
        self.assertEqual(("normal","specular"),(f[h("aircon_00_n")]["map"],f[h("aircon_00_spec")]["map"]));self.assertEqual(1,len({f[h(n)]["material"] for n in ("aircon_00","aircon_00_n","aircon_00_spec")}))
        b=f[h("aircon_00",C)];self.assertNotIn("map",b,"no model names it");self.assertEqual(b["material"],f[h("aircon_00_n",C)]["material"],"two things with one name are told apart by the table");self.assertNotEqual(a["material"],b["material"])
        self.assertNotIn("map",f[h("lone_00")]);self.assertEqual("ArtData/map/own01/own0101/tex/OldStoneWall",f[h("StoneWall_00")]["home"],"with the capitals of its maker")
        self.assertEqual("color",f[h("worn_00_n")]["against"],"a model wears it as a color, its name says normal");self.assertGreater(r["read"]["named_but_not_found"],0)
    def test_it_is_read_once_and_again_after_a_change(self):
        p=self.pack();self.assertIsNone(proof.known(p));proof.read(p,game="ffxii",stop=lambda:True);self.assertIsNone(proof.known(p),"a stopped reading is no reading");proof.read(p,game="ffxii",models=False);self.assertFalse(proof.known(p)["models_read"]);proof.read(p,game="ffxii");proof.read(p,game="ffxii",models=False);self.assertTrue(proof.known(p)["models_read"],"less does not take the place of more")
        self.pack(more=[("x/y.txt",b"new")]);self.assertIsNone(proof.known(p))
    def test_a_table_of_another_form_is_said_and_not_guessed(self):
        r=proof.read(self.pack(bad=True),game="ffxii");self.assertIn("another form",r["read"]["tables"]["phyremaps.txt"]);self.assertNotIn("home",r["files"][self.h("aircon_00_n")])
    def test_the_inventory_uses_the_whole_judge(self):
        p=self.pack();csv=self.base/"i.csv";r=chainner.inventory(p,game="ffxii",to=csv,pick=3);rows={x["caminho"]:x for x in (dict(zip(t[0].split(";"),y.split(";"))) for t in [csv.read_text(encoding="utf-8-sig").splitlines()] for y in t[1:])};h=self.h
        self.assertEqual(8,r["textures"]);self.assertEqual(("Diffuse/albedo","alta","package"),tuple(rows[h("aircon_00")][k] for k in ("mapa","confianca_mapa","fonte_mapa")));self.assertEqual(("Normal","Specular"),(rows[h("aircon_00_n")]["mapa"],rows[h("aircon_00_spec")]["mapa"]))
        self.assertEqual("Desconhecido",rows[h("lone_00")]["mapa"]);self.assertEqual("Desconhecido",rows[h("worn_00_n")]["mapa"]);self.assertEqual("Pedra",rows[h("StoneWall_00")]["material"])
        m=r["measures"];self.assertEqual((8,None),(m["map"]["answered"]+m["map"]["unknown"],m["map"]["precision"]));self.assertEqual(1,m["map"]["of_these_in_conflict"]);self.assertEqual({"package":3,"pack":2},m["map"]["by"]);self.assertEqual("aircon",r["open_words"][0]["word"])
        self.assertEqual(r["mapas"],chainner.inventory(p,game="ffxii")["mapas"],"and the kept reading says the same")
        n=chainner.inventory(p,game="ffxii",models=False);self.assertEqual(3,n["measures"]["map"]["by"]["package"],"what was read before is used")
    @unittest.skipIf(np is None,"needs Pillow and numpy")
    def test_a_folder_that_was_taken_out_hears_the_package_too(self):
        p=self.pack();out=self.base/"tex";modpacks.take(p,out,authorized=True);root=self.base/"p";projects.init(root,"p","p",authorized=True);i=sets.add(root,out,authorized=True)["id"];sets.scan(root,i,authorized=True)
        self.assertFalse(kinds.sort(root,i,game="ffxii")["package_read"]);proof.read(p,game="ffxii");self.assertTrue(kinds.sort(root,i)["package_read"])
        v={r["path"]:r for r in kinds.listed(root,i,limit=100)["files"]};a=v[self.h("aircon_00")]["map"];self.assertEqual(("color","package"),(a["value"],a["by"]));self.assertIsNone(v[self.h("aircon_00_n")]["map"]["value"],"its pixels are no vectors, whatever the package says");k={r["path"]:r["kind"] for r in sets.files(root,i)["files"]};self.assertIsNone(k[self.h("aircon_00_n")]);self.assertIsNone(k[self.h("lone_00")]);self.assertIsNone(k[self.h("worn_00_n")])

if __name__=="__main__":unittest.main()
