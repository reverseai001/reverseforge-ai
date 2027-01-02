"""From a package of a game to mods that go in one by one, and out again. Package, textures and game are made here; the queue, the files and the way back are real."""
import json,os,sys,tempfile,unittest,zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree as ET
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
import gamesfake
from reverseforge import artifacts,assets,games,modinstall,modpacks as m,phyre,projects,rework,texture_kinds as kinds,texture_runs as runs,texture_sets as sets,worker
from tests.phyre_files import texture
from tests.test_packs import vbf
from tests.test_texture_kinds import np
if np is not None:from PIL import Image

ART="gamedata/d3d11/artdata/"
@unittest.skipIf(np is None,"needs Pillow and numpy")
class Base(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(ignore_cleanup_errors=True);self.addCleanup(t.cleanup);self.base=Path(t.name).resolve();p=patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.base/"home")});p.start();self.addCleanup(p.stop);self.root=self.base/"p";projects.init(self.root,"alvo","Alvo",authorized=True)
    def dds(self,seed,form="bc3",kind="color",levels=True):
        from reverseforge import dds
        self.n=getattr(self,"n",0)+1;p=self.base/"made"/f"{self.n}.dds";p.parent.mkdir(exist_ok=True);v=np.kron(np.random.default_rng(seed).integers(20,230,(8,8)),np.ones((4,4)));a=np.stack([v+20,v*.8+10,v*.6,v*0+255],2).clip(0,255).astype(np.uint8)
        if kind=="normal":a[:]=(128,128,255,255)
        dds.write(Image.fromarray(a),p,kind=kind,format=form,header="legacy",mips=levels);return p.read_bytes()
    def phyre(self,seed,**k):b=self.dds(seed,**k);x=assets.dds(b);return texture("DXT5",x["width"],x["height"],x["mips"],b[128:])
    def made(self,folder,**plan):
        self.ident=sets.add(self.root,folder,authorized=True)["id"];sets.scan(self.root,self.ident,authorized=True);kinds.sort(self.root,self.ident);self.run_(**plan);return self.ident
    def run_(self,**plan):
        sets.settle(self.root,self.ident,method="classic",**plan);runs.begin(self.root,self.ident,authorized=True,device="cpu",ai=False);worker.work(self.root,location="local",authorized=True,max_jobs=5,keep_free=1)
    def build(self,name,**k):return m.build(self.root,self.ident,self.base/name,authorized=True,ai=False,**k)

class Phyre(Base):
    """The way of FINAL FANTASY XII: open files for a loader, made out of the files of the person."""
    def setUp(self):
        super().setUp();a=self.phyre(1);self.names={ART+"chr/chara/c10/c1004/body.dds.phyre":a,ART+"chr/chara/c10/c1004/body_n.dds.phyre":self.phyre(2,kind="normal"),ART+"chr/chara/m10/m1007/skin.dds.phyre":self.phyre(3),ART+"chr/chara/m10/m1008/one.dds.phyre":self.phyre(5,levels=False),ART+"map/sav01/sav0101/a01.dds.phyre":self.phyre(4)}
        self.game=self.base/"game.vbf";self.game.write_bytes(vbf([*self.names.items(),("own/words.txt",b"x"),(ART+"broken.dds.phyre",b"PHYR"+bytes(50))]));self.before=self.game.read_bytes()
    def take(self,**k):r=m.take(self.game,self.base/"texturas",authorized=True,**k);return r
    def test_from_the_package_to_mods_and_back(self):
        with self.assertRaisesRegex(ValueError,"authorization"):m.take(self.game,self.base/"texturas",authorized=False)
        r=self.take();self.assertEqual((5,1,True),(r["textures"],r["left_out"],r["partial"]));self.made(self.base/"texturas",scale=2,rules=[{"where":{"object":"characters"},"scale":4}])
        p=m.plan(self.root,self.ident,ai=False);self.assertEqual(("FINAL FANTASY XII THE ZODIAC AGE",True,True),(p["game"],p["any_order"],p["originals"]));self.assertEqual({"personagens":(2,0),"criaturas":(2,0),"nao-identificados":(1,0)},{x["id"]:(x["files"],x["missing"]) for x in p["packs"]});self.assertFalse((self.base/"out").exists())
        r=self.build("out",title="Meu FF");self.assertEqual(3,len(r["packs"]));self.assertFalse(r["partial"]);z=self.base/"out"/"meu-ff-personagens-v1.0.0.zip";n=zipfile.ZipFile(z).namelist();self.assertIn("mods/deploy/ff12data/"+ART+"chr/chara/c10/c1004/body.dds.phyre",n)
        b=zipfile.ZipFile(z).read("mods/deploy/ff12data/"+ART+"chr/chara/c10/c1004/body.dds.phyre");t=phyre.find(phyre.File(b));self.assertEqual((128,128,8),(t["width"],t["height"],t["levels"]));one=zipfile.ZipFile(self.base/"out"/"meu-ff-criaturas-v1.0.0.zip").read("mods/deploy/ff12data/"+ART+"chr/chara/m10/m1008/one.dds.phyre");t=phyre.find(phyre.File(one));self.assertEqual((64,1),(t["width"],t["levels"]),"one level stays one level")
        k=m.manifest(z);self.assertEqual((["External File Loader"],[4],False),([x["name"] for x in k["needs"]],k["scales"],k["partial"]));self.assertEqual(1,len({f["material"] for f in k["files"]}),"color and normal map are of one material");self.assertNotIn(str(self.base),json.dumps(k));text=zipfile.ZipFile(z).read("reverseforge/meu-ff-personagens/LEIA-ME.txt").decode();self.assertIn("a ordem não importa",text);self.assertIn("External File Loader",text);self.assertIn("AI-assisted",text);self.assertIn("não dá direito",text)
        self.assertEqual(self.before,self.game.read_bytes())
        with self.assertRaisesRegex(ValueError,"new folder"):self.build("out")
        self.game.rename(self.base/"away.vbf")
        with self.assertRaisesRegex(ValueError,"--package"):self.build("out2")
        self.assertEqual(3,len(self.build("out2",package=self.base/"away.vbf")["packs"]))
        # A folder with the same files does as well as the package.
        for name,b in self.names.items():p=self.base/"loose"/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        self.build("out3",package=self.base/"loose");self.assertEqual(zipfile.ZipFile(self.base/"out3"/"texturas-personagens-v1.0.0.zip").read("mods/deploy/ff12data/"+ART+"chr/chara/c10/c1004/body.dds.phyre"),zipfile.ZipFile(z).read("mods/deploy/ff12data/"+ART+"chr/chara/c10/c1004/body.dds.phyre"))
    def test_only_some(self):r=self.take(find=["**/c1004/**"]);self.assertEqual((2,False),(r["textures"],r["partial"]));self.assertRaises(ValueError,m.take,self.game,self.base/"y",find=["**/c9999/**"],authorized=True)

class Loose(Base):
    """The way of Skyrim: a folder textures/ below Data."""
    def setUp(self):
        super().setUp();f=self.folder=self.base/"mod/textures"
        for n,s,k in (("landscape/dirt01.dds",1,"color"),("landscape/dirt01_n.dds",2,"normal"),("clutter/cup.dds",3,"color"),("weapons/iron/sword.dds",4,"color"),("other/thing.dds",5,"color")):p=f/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(self.dds(s,kind=k))
        self.made(f,scale=2)
    def test_scales_are_alternatives_and_a_missing_one_is_told(self):
        p=m.plan(self.root,self.ident,scales=[2,4],ai=False);self.assertEqual({0,1,2},{x["missing"] for x in p["packs"]});self.assertTrue(p["any_order"])
        with self.assertRaisesRegex(ValueError,"Not everything"):self.build("out",scales=[2,4])
        self.assertFalse((self.base/"out").exists());self.assertEqual([],list(self.base.glob("out.part*")));self.run_(scale=4);r=self.build("out",scales=[2,4],title="Chão HD",fomod=True);self.assertEqual(8,len(r["packs"]));x=next(x for x in r["packs"] if x["id"]=="chao-hd-armas-2x");self.assertEqual(["chao-hd-armas-4x"],x["instead_of"])
        zips=[self.base/"out"/x["file"] for x in r["packs"]];c=m.check(zips);self.assertTrue(all(x["ok"] for x in c["packs"]));self.assertEqual({("Install only one of them",True)},{(o["what_to_do"],o["alternatives"]) for o in c["overlaps"]});self.assertEqual(4,len(c["overlaps"]))
        z=zipfile.ZipFile(self.base/"out"/r["with_choices"]["file"]);top=ET.fromstring(z.read("fomod/ModuleConfig.xml"));g=top.findall(".//group");self.assertEqual({"SelectExactlyOne"},{x.get("type") for x in g});self.assertEqual([3]*4,[len(x.findall("plugins/plugin")) for x in g])
        for f in top.iter("folder"):self.assertTrue(any(n.startswith(f.get("source").replace("\\","/")+"/textures/") for n in z.namelist()))
    def test_every_way_to_cut_it_holds_each_file_once(self):
        for by in ("object","map","stuff","group","scale","all"):
            r=self.build("by-"+by,by=by);c=m.check([self.base/("by-"+by)/x["file"] for x in r["packs"]]);self.assertEqual((5,True,[]),(sum(x["files"] for x in r["packs"]),c["any_order"],c["overlaps"]),by)
        r=self.build("own",custom=[{"title":"Chão e armas","parts":[{"where":{"object":["ground","weapons"]}}]},{"title":"Tudo","parts":[{"where":{"path":"**"}}]}]);self.assertEqual([3,5],[x["files"] for x in r["packs"]]);self.assertEqual(1,len(r["packs"][0]["clashes_with"]));c=m.check([self.base/"own"/x["file"] for x in r["packs"]]);self.assertEqual("The same files: any order",c["overlaps"][0]["what_to_do"])
        for bad in ([],[{"title":"x","parts":[]}],[{"title":"x","parts":[{"where":{"object":"castle"}}]}],[{"title":"x","parts":[{"scale":3}]}],[{"title":"x","parts":[{"model":"no"}]}]):
            with self.assertRaises(ValueError,msg=str(bad)):m.plan(self.root,self.ident,custom=bad,ai=False)
    def test_a_partial_one_says_so(self):
        p=self.folder/"clutter/neu.dds";p.write_bytes(self.dds(9));sets.scan(self.root,self.ident,authorized=True);kinds.sort(self.root,self.ident);r=self.build("out",partial=True);self.assertTrue(r["partial"]);x=next(x for x in r["packs"] if x["partial"]);self.assertIn("INCOMPLETO",x["file"]);self.assertIn("incompleto",zipfile.ZipFile(self.base/"out"/x["file"]).read(f"reverseforge/{x['id']}/LEIA-ME.txt").decode())
    def test_a_changed_pack_is_found(self):
        r=self.build("out",by="all");z=self.base/"out"/r["packs"][0]["file"];a=zipfile.ZipFile(z);files={n:a.read(n) for n in a.namelist()}
        def again(f,name):
            with zipfile.ZipFile(self.base/name,"w") as o:
                for n,b in f.items():o.writestr(n,b)
            return m.check([self.base/name])["packs"][0]
        one=next(n for n in files if n.endswith("cup.dds"));self.assertTrue(again(files,"same.zip")["ok"])
        for f,word in (({**files,one:files[one][:-1]+b"\x01\x02"[:1] if files[one][-1]!=1 else files[one][:-1]+b"\x02"},"Changed"),({**files,"textures/extra.dds":b"x"},"Not in the manifest"),({n:b for n,b in files.items() if n!=one},"Missing"),({n:b for n,b in files.items() if not n.endswith("manifest.json")},"no manifest")):self.assertIn(word,str(again(f,"bad.zip")["problems"]))
    def test_into_a_game_and_out_again(self):
        g=self.base/"Lab";gamesfake.unity(g);(g/"Data/textures/clutter").mkdir(parents=True);(g/"Data/textures/clutter/cup.dds").write_bytes(b"the one before");tree=lambda:{p.relative_to(g).as_posix():p.read_bytes() for p in g.rglob("*") if p.is_file()};before=tree();game=games.Games().link(self.root,g,authorized=True)["id"];games.index(self.root,game)
        r=self.build("out");zips=[self.base/"out"/x["file"] for x in r["packs"]];done=[]
        for z in reversed(zips):
            f=artifacts.bring(self.root,z,authorized=True,origin="test")["id"];p=modinstall.plan(self.root,game,f);self.assertEqual("pack_says",p["why"]);self.assertTrue(all(x["path"].startswith("Data/textures/") for x in p["rows"]));done.append(modinstall.apply(self.root,game,f,p["code"],authorized=True)["install"])
        self.assertEqual({"installed"},{x["means"] for x in m.check(zips,game=g)["in_game"]});self.assertNotEqual(b"the one before",tree()["Data/textures/clutter/cup.dds"])
        for i in done:modinstall.undo(self.root,i,authorized=True)
        self.assertEqual(before,tree());self.assertEqual({"not installed","other files lie in these places: of another mod, of an older version, or of the game itself"},{x["means"] for x in m.check(zips,game=g)["in_game"]})

if __name__=="__main__":unittest.main()
