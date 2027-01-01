"""Models of Unreal. The program that reads them is not here: a small one of the tests stands in its place, so this is about what the engine does around it.
What the real one reads out of public projects is measured by scripts/pilot-unreal-models.py."""
import contextlib,io,json,struct,sys,unittest
from pathlib import Path
from unittest import mock
from reverseforge import cli,gltf,repack,rework,unreal_models as um
from tests.test_repack import Base

NAME="Game/Content/Meshes/SM_Box.uasset"
def glb(at=((0,0,0),(1,0,0),(0,2,0),(0,0,3)),faces=((0,1,2),(0,2,3))):
    g=gltf.Glb({});m=g.mesh("SM_Box",at=at,faces=faces);g.d["nodes"].append({"mesh":m,"name":"SM_Box"});return bytes(g)
# the box of those points for Unreal: centimetres, z up
ABOUT={"bounds":{"origin":[50,150,100],"extent":[50,150,100]},"materials":["Paint"],"levels":[{"vertices":4,"triangles":2,"sections":1,"kept":True}]}
FAKE='''import json,sys
from pathlib import Path
a=sys.argv[1:];o=Path(a[a.index("--out")+1]);j=json.loads(Path(__file__).with_name("say.json").read_text());Path(__file__).with_name("asked.json").write_text(json.dumps(a))
if j.get("needs_list") and "--mappings" not in a:j.update(models=[],not_read=[{"path":"x","error":"MappingException: Package has unversioned properties"}])
if "--mappings" in a:Path(__file__).with_name("given.usmap").write_bytes(Path(a[a.index("--mappings")+1]).read_bytes())
if j.get("glb"):(o/"m.glb").write_bytes(bytes.fromhex(j["glb"]))
(o/"models.json").write_text(json.dumps({"models":j["models"],"not_read":j.get("not_read",[])}))'''
NAMES='''import json,sys
from pathlib import Path
a=sys.argv[1:];w=lambda n,t:Path(a[a.index(n)+1]).write_text(t);n=Path(__file__).with_name("count");n.write_text(str(int(n.read_text() if n.exists() else 0)+1))
w("-o","usmap");w("--report",json.dumps({"engineVersion":"5.3"}))'''
class Models(Base):
    def setUp(self):
        super().setUp();game=self.dir/"Game";self.paks=game/"Content/Paks";self.paks.mkdir(parents=True);self.pak=self.paks/"pakchunk0-Windows.pak";repack.make(self.pak,{NAME:b"asset"},"pak-11")
        self.exe=game/"Binaries/Win64/Game-Win64-Shipping.exe";self.exe.parent.mkdir(parents=True);self.exe.write_bytes(b"MZ"+bytes(99)+b"++UE5+Release-5.1\0");self.at=self.dir/"tool";self.at.mkdir();(self.at/"fake.py").write_text(FAKE);(self.at/"names.py").write_text(NAMES);self.out=self.dir/"out";self.out.mkdir();self.say()
        for n,v in (("here",lambda:self.at/"fake.py"),("_command",lambda tool:[sys.executable,str(tool)]),("_marauder",lambda:[sys.executable,str(self.at/"names.py")])):p=mock.patch.object(um,n,v);p.start();self.addCleanup(p.stop)
    def say(self,b=None,about=ABOUT,error=None,**more):(self.at/"say.json").write_text(json.dumps({"glb":(b or glb()).hex(),"models":[{"path":NAME,"name":"SM_Box","kind":"StaticMesh","about":about,"files":["m.glb"],"error":error}],**more}))
    def asked(self):return json.loads((self.at/"asked.json").read_text())
    def test_a_model_comes_out(self):
        r=rework.picture(self.pak,NAME,self.out,"glb",authorized=True);a=self.asked();self.assertEqual((r["triangles"],r["engine"],r["levels"],r["materials"]),(2,"5.1",1,["Paint"]));self.assertEqual(Path(r["path"]).read_bytes(),glb())
        self.assertEqual((a[0],a[a.index("--game")+1],a[a.index("--exact")+1],a[a.index("--container")+1]),(str(self.paks),"GAME_UE5_1",NAME,str(self.pak)));self.assertIn("marauder",r["names_of_properties"])
    def test_a_movement_comes_out_and_goes_back(self):
        from reverseforge import ueanim
        from tests import test_ueanim as T
        b=T.own();name="Game/Content/Moves/A_Walk.uasset";box=self.paks/"moves.pak";repack.make(box,{name:b"front","Game/Content/Moves/A_Walk.uexp":b},"pak-11");r=ueanim.read(b);keys=[{"bone":t["bone"],**{k:[v for _,v in t[k] or [(0,(0,0,0,1) if k=="rotation" else (0,0,0))]] for k in ueanim.KINDS}} for t in r["tracks"]]
        bones=[{"name":f"b{i}","parent":i-1} for i in range(5)];about={"frames":5,"seconds":2.0,"additive":"AAT_None","skeleton":"/Game/S","bones":bones,"rest":[{"translation":[0,0,0],"rotation":[0,0,0,1],"scale":[1,1,1]}]*5,"keys":keys}
        say=lambda a:(self.at/"say.json").write_text(json.dumps({"models":[{"path":name,"name":"A_Walk","kind":"AnimSequence","about":a,"files":[],"error":None}]}))
        say(about);x=rework.picture(box,name,self.out,"glb",authorized=True);self.assertEqual((x["movement"],x["bones_moved"],x["goes_back"]),("A_Walk",2,True));g=Path(x["path"]);place=next(n for n in gltf.motions(g.read_bytes())["A_Walk"] if n=="b0#0")
        from tests.test_ueanim import Movement
        g.write_bytes(Movement.turned(None,g.read_bytes(),{(place,"translation"):lambda v:(.5,0,0)}));out=self.dir/"mine_P.pak";z=rework.patch(box,out,{name:g},authorized=True)
        from reverseforge import inside
        pack=inside.PACKS["PAK"](out);now=next(b"".join(pack.pieces(q)) for q in pack.rows if q["path"].endswith(".uexp"));self.assertEqual(ueanim.read(now)["tracks"][0]["translation"],[(0.0,(50.0,0.0,0.0))]);self.assertEqual(ueanim.read(now)["tracks"][1],r["tracks"][1])
        say({**about,"keys":None});self.assertIn("alone",um.to_glb(box,name,content=lambda:b)[1]["read_by"]);keys[0]["translation"][0]=(5,0,0);say(about)
        with self.assertRaisesRegex(ValueError,"differently"):rework.picture(box,name,self.dir,"glb",authorized=True)
    def test_the_place_that_the_paths_start_from_is_told(self):
        deep=self.paks/"deep.pak";repack.make(deep,{"Meshes/SM_Box.uasset":b"asset"},"pak-11",mount="../../../Game/Content/");rework.picture(deep,"Meshes/SM_Box.uasset",self.out,"glb",authorized=True);a=self.asked();self.assertEqual(a[a.index("--exact")+1],NAME)
    def test_the_names_are_read_once_for_a_version_of_the_game(self):
        for _ in range(3):um.to_glb(self.pak,NAME)
        self.assertEqual((self.at/"count").read_text(),"1");self.exe.write_bytes(self.exe.read_bytes()+b"update");um.to_glb(self.pak,NAME);self.assertEqual((self.at/"count").read_text(),"2")
        kept=self.dir/"home/unreal-names";self.assertEqual(len(list(kept.iterdir())),4);self.assertNotIn("Game","".join(p.name+p.read_text() for p in kept.iterdir()))
    def test_what_does_not_agree_with_unreal_is_not_given_out(self):
        for about,why in (({**ABOUT,"levels":[{**ABOUT["levels"][0],"triangles":3}]},"2 triangles, and Unreal says 3"),({**ABOUT,"bounds":{"origin":[50,100,150],"extent":[50,100,150]}},"size")):
            self.say(about=about)
            with self.assertRaisesRegex(ValueError,why):rework.picture(self.pak,NAME,self.out,"glb",authorized=True)
        self.assertEqual(list(self.out.iterdir()),[])
    def test_the_box_of_a_model_with_bones_is_not_held_against_it(self):
        self.say(about={**ABOUT,"bounds":{"origin":[0,0,0],"extent":[1,1,1]},"bones":[{"name":"root","parent":-1}]});self.assertEqual(um.to_glb(self.pak,NAME)[1]["bones"],1)
    def test_every_failure_says_why(self):
        for more,why in (({"models":[],"not_read":[{"path":NAME,"error":"MappingException: Package has unversioned properties"}]},"marauder"),({"models":[],"not_read":[{"path":NAME,"error":"Failed to decompress Oodle data"}]},"ooz"),({"models":[]},"no model"),({"error":"Exception: Static mesh has no LODs"},"no LODs")):
            self.say(**more)
            with self.assertRaisesRegex(ValueError,why):um.to_glb(self.pak,NAME)
        (self.at/"fake.py").write_text("raise SystemExit('broken')")
        with self.assertRaisesRegex(ValueError,"broken"):um.to_glb(self.pak,NAME)
        with mock.patch.object(um,"here",lambda:None),self.assertRaisesRegex(ValueError,"PACOTES"):um.to_glb(self.pak,NAME)
    def test_the_version_of_the_engine(self):
        for b,want in ((b"++UE4+Release-4.27",  "4.27"),("++UE5+Release-5.4\0".encode("utf-16-le"),"5.4"),("++UE4+Release-4.26-CL".encode("utf-16-le"),"4.26"),(b"++UE5+Release-4.27",None),(b"nothing",None),(b"",None)):
            p=self.put(b,"x.exe");self.assertEqual(um.version(p),want,b)
        self.exe.write_bytes(b"MZ own build");self.assertEqual(um.to_glb(self.pak,NAME)[1]["engine"],"5.3");self.assertEqual(um.to_glb(self.pak,NAME,engine="5.2")[1]["engine"],"5.2")
        self.exe.unlink()
        with self.assertRaisesRegex(ValueError,"Which version"):um.to_glb(self.pak,NAME)
        with self.assertRaisesRegex(ValueError,"like 4.27"):um.to_glb(self.pak,NAME,engine="5.1 --out /")
        self.assertIn("in the files",um.to_glb(self.pak,NAME,engine="5.1")[1]["names_of_properties"])
    def test_a_game_without_its_program_borrows_the_list_of_another(self):
        """The list of the same version as it is, that of a measured one without what came later, and no other."""
        from reverseforge import uenames
        from tests.test_uenames import usmap
        self.exe.unlink();self.say(needs_list=True);keep=self.dir/"home/unreal-names";keep.mkdir(parents=True);b=usmap()
        with self.assertRaisesRegex(ValueError,"marauder"):um.to_glb(self.pak,NAME,engine="5.0")
        (keep/"aa.usmap").write_bytes(b);(keep/"aa.json").write_text(json.dumps({"engine":"5.1","by":"marauder"}));(keep/"bb.json").write_text("[]")
        r=um.to_glb(self.pak,NAME,engine="5.0")[1];self.assertIn("another game of Unreal 5.1 on this computer, without what 5.0",r["names_of_properties"]);self.assertEqual((self.at/"given.usmap").read_bytes(),uenames.List(b).without(uenames.LATER["5.1","5.0"]))
        r=um.to_glb(self.pak,NAME,engine="5.1")[1];self.assertEqual((r["names_of_properties"],(self.at/"given.usmap").read_bytes()),("from another game of Unreal 5.1 on this computer",b))
        with self.assertRaisesRegex(ValueError,"marauder"):um.to_glb(self.pak,NAME,engine="5.4")
        self.say(about={**ABOUT,"levels":[{**ABOUT["levels"][0],"triangles":3}]},needs_list=True)
        with self.assertRaisesRegex(ValueError,"Unreal says 3"):um.to_glb(self.pak,NAME,engine="5.0")
    def test_two_programs_are_no_guess(self):
        self.assertEqual(um.program(self.pak),self.exe);(self.exe.parent/"Other-Win64-Shipping.exe").write_bytes(b"MZ");self.assertIsNone(um.program(self.pak));self.assertIsNone(um.program(self.dir/"lose.pak"))
    def test_the_line_of_the_program(self):
        s=io.StringIO()
        with contextlib.redirect_stdout(s):cli.main(["pack-take",str(self.pak),NAME,str(self.out),"--as","glb","--engine","5.1","--authorized"])
        self.assertEqual(json.loads(s.getvalue())["triangles"],2)
if __name__=="__main__":unittest.main()
