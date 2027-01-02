"""The sample of a real game that a person labels, and the count of what was right. The package and its pictures are made here; that the numbers of a real game are good is for its owner to measure."""
import csv,json,unittest
from pathlib import Path
from unittest.mock import patch
from reverseforge import chainner,projects,texture_kinds as kinds,texture_sample as sample,texture_sets as sets
from tests.test_modpacks import Base
from tests.test_packs import vbf

H="0123456789abcdef"*2+"1f";M="gamedata/d3d11/artdata/shared/map/"
class Counting(unittest.TestCase):
    def rows(self):return [{"caminho":f"{M}{k}{i}.dds","final":e,"mapa":m,"material":"Revisar"} for k,e,m,n in (("a","","Desconhecido",400),("b","_n","Normal",300),("c","_spec","Specular",300),("d","","Diffuse/albedo",3)) for i in range(n)]
    def test_every_part_is_looked_at_and_the_same_seed_gives_the_same(self):
        r=self.rows();a,p=sample.choose(r,40);self.assertEqual((40,a),(len(a),sample.choose(r,40)[0]));self.assertEqual(2,min(x["taken"] for x in p.values()),"also of the smallest part");self.assertNotEqual(a,sample.choose(r,40,seed=2)[0]);self.assertEqual(1003,len(sample.choose(r,5000)[0]));self.assertEqual([1,1,1,0],[x["taken"] for x in sample.choose(r,3)[1].values()],"too few for every part: the largest first")
    def test_a_rate_says_how_little_it_knows(self):
        self.assertIsNone(sample.wilson(0,0));a,b=sample.wilson(3,3);self.assertLess(a,45);self.assertEqual(100,b);self.assertLess(sample.wilson(0,100)[1],4)
    def test_a_place_with_a_number_is_no_place(self):
        f=lambda c:sample.stratum({"caminho":c,"final":"","mapa":"Normal","material":"Pedra"}).split(" | ")[0];self.assertEqual(["shared/map","map/tex","chr/npc"],[f("gamedata/d3d11/artdata/"+x) for x in ("shared/map/a.dds","map/rbn01/rbn0104/tex/a.dds","chr/npc/n10/n1033/a.dds")])

class Sample(Base):
    def setUp(self):
        super().setUp();files={}
        for i in range(4):files[f"aircon_{i:02}"]=self.phyre(i+1);files[f"aircon_{i:02}_n"]=self.phyre(0,kind="normal");files[f"aircon_{i:02}_spec"]=self.phyre(i+40)
        files["lone_00"]=self.packed();files["stonewall_00"]=self.phyre(90);files["Stone_wall_01"]=self.phyre(91)
        self.game=self.base/"own.vbf";self.game.write_bytes(vbf([(f"{M}{k}_{H}.dds.phyre".lower(),v) for k,v in files.items()]));self.out=self.base/"amostra"
    def packed(self):
        """Three pictures in three channels, under a name without an ending: nobody may take it for a color."""
        import numpy as np
        from PIL import Image
        from reverseforge import assets,dds
        from tests.phyre_files import texture
        a=np.random.default_rng(5).integers(20,230,(8,8,4)).astype(np.uint8);a[...,3]=255;p=self.base/"made/packed.dds";dds.write(Image.fromarray(np.kron(a,np.ones((4,4,1),np.uint8))),p,kind="color",format="bc3",header="legacy",mips=True);b=p.read_bytes();x=assets.dds(b);return texture("DXT5",x["width"],x["height"],x["mips"],b[128:])
    def label(self,f):
        p=self.out/sample.TABLE;rows=list(csv.DictReader(p.read_text(encoding="utf-8-sig").splitlines(),delimiter=";"));d=json.loads((self.out/sample.RECORD).read_text(encoding="utf-8"));by={r["number"]:r["path"].rsplit("/",1)[-1] for r in d["files"]}
        for r in rows:r.update(f(by[int(r["numero"])]))
        with p.open("w",encoding="cp1252",newline="") as o:w=csv.DictWriter(o,list(rows[0]),delimiter=";");w.writeheader();w.writerows(rows)
    def draw(self,**k):return sample.draw(self.game,self.root,self.out,game="ffxii",authorized=True,**k)
    def test_from_the_package_to_the_numbers(self):
        with self.assertRaisesRegex(ValueError,"authorization"):sample.draw(self.game,self.root,self.out,game="ffxii",authorized=False)
        r=self.draw();self.assertEqual((15,15,0),(r["textures"],r["taken"],r["parts_not_in_the_sample"]));self.assertEqual(1,len(list((self.out/"folhas").glob("*.png"))));table=(self.out/sample.TABLE).read_text(encoding="utf-8-sig");self.assertNotIn("aircon",table,"neither a name nor an answer leads the person");self.assertNotIn("Normal",table)
        self.assertEqual(4,r["pixels_against_names"]["normal"]["unit_vectors"]);self.assertEqual(0,r["pixels_against_names"]["specular"]["goes_to_a_color_model"])
        s=sample.score(self.out);self.assertEqual((0,None),(s["labelled"],s["with_pixels"]["map"]["precision"]["percent"]),"without labels there is no precision");self.assertGreater(s["with_pixels"]["map"]["coverage_percent"],80)
        self.label(lambda n:{"mapa":"Normal" if "_n_" in n else "Specular" if "_spec_" in n else "não sei" if "lone" in n else "Diffuse","material":"Pedra" if "wall" in n else "Madeira" if "aircon_00" in n else ""})
        s=sample.score(self.out);self.assertEqual((15,1),(s["labelled"],s["person_could_not_say"]["map"]));m=s["with_pixels"]["map"];self.assertEqual((14,14,100),(m["precision"]["right"],m["precision"]["of"],m["precision"]["percent_for_the_whole_package"]));self.assertFalse(m["enough"]);self.assertEqual([],s["safety"]["and_are_no_color"])
        self.assertNotIn("aircon",json.dumps(s),"the numbers can be shown, names stay here")
    def test_a_color_model_near_a_map_is_found(self):
        self.draw();self.label(lambda n:{"mapa":"Roughness" if n.startswith("aircon_01_0") else "Diffuse"});s=sample.score(self.out);self.assertEqual(1,len(s["safety"]["and_are_no_color"]));self.assertEqual(4,s["with_pixels"]["map"]["wrong"]["said normal, is color"])
    def test_an_unknown_word_is_no_guess(self):
        self.draw(count=3);self.label(lambda n:{"mapa":"colorido"})
        with self.assertRaisesRegex(ValueError,"colorido"):sample.score(self.out)
    def test_labels_become_corrections_only_when_asked(self):
        r=self.draw();self.label(lambda n:{"material":"Metal"} if n.startswith("aircon_0") and n[9]=="_" and n[10:12]=="01" else {});before=kinds.listed(self.root,r["set"],limit=100)["files"];sample.score(self.out);self.assertEqual(before,kinds.listed(self.root,r["set"],limit=100)["files"])
        with self.assertRaisesRegex(ValueError,"authorization"):sample.score(self.out,learn=True)
        s=sample.score(self.out,learn=True,authorized=True);self.assertEqual(4,s["learned"]["textures"]);i=chainner.inventory(self.game,game="ffxii");self.assertEqual(12,i["materiais"]["Metal"],"a word of two materials speaks for the package, and for the other maps")
    def test_what_nobody_knows_never_gets_a_model_for_colors(self):
        from reverseforge import upscale
        r=self.draw();i=r["set"];k={x["path"].rsplit("/",1)[-1]:x["kind"] for x in sets.files(self.root,i)["files"]};self.assertIsNone(next(v for n,v in k.items() if n.startswith("lone")));self.assertNotIn("color",{v for n,v in k.items() if "_n_" in n or "_spec_" in n})
        sets.settle(self.root,i,scale=2,goal="remaster",model="auto")
        with patch("reverseforge.upscale.found",return_value=["ultrasharp-v2","pbrify-v4"]),patch("reverseforge.chainner._model",lambda n:self.base/"modelos"/upscale.MODELS[n]["file"]),patch("reverseforge.chainner.program",return_value=None):chainner.prepare(self.root,i,out=self.base/"lotes",authorized=True)
        d=json.loads(next((self.base/"lotes").rglob("lote.json")).read_text(encoding="utf-8"));v=[x["path"].rsplit("/",1)[-1] for x in d["files"]];self.assertTrue(v);self.assertFalse([n for n in v if "_n_" in n or "_spec_" in n or n.startswith("lone")],v)

if __name__=="__main__":unittest.main()
