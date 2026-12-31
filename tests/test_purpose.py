"""What a texture is for. The projects here are written by the tests: no file of one is in another."""
import contextlib,io,json,unittest
from unittest import mock
from reverseforge import cli,memory,purpose,rework,texture_sets
from tests.test_creation import bsa
from tests.test_nif import plain
from tests.test_repack import Base,texture

def unity(root,rows):
    """rows: [(material, slot, name of the picture)]"""
    root.mkdir(parents=True);ids={}
    for i,n in enumerate(dict.fromkeys(n for _,_,n in rows)):ids[n]=f"{i:032x}";(root/(n+".meta")).write_text(f"fileFormatVersion: 2\nguid: {ids[n]}\nTextureImporter:\n  textureType: 0\n")
    for m in dict.fromkeys(m for m,_,_ in rows):(root/(m+".mat")).write_text("%YAML 1.1\nMaterial:\n  m_SavedProperties:\n    m_TexEnvs:\n"+"".join(f"    - _{s}:\n        m_Texture: {{fileID: 2800000, guid: {ids[n]}, type: 3}}\n        m_Scale: {{x: 1, y: 1}}\n" for q,s,n in rows if q==m)+"    - _Empty:\n        m_Texture: {fileID: 0}\n")
    return root
def paint(p,how):
    from PIL import Image
    f={"color":lambda x,y:(x*3%256,(y*5+40)%256,90),"gray":lambda x,y:((x*7+y)%256,)*3,"vectors":lambda x,y:(120+x%16,124+y%8,250),"flat":lambda x,y:(9,9,9)}[how];i=Image.new("RGB",(64,64));i.putdata([f(x,y) for y in range(64) for x in range(64)]);i.save(p);return p
def pillow():
    try:import numpy,PIL  # noqa: F401
    except ImportError:return False
    return True
class Purpose(Base):
    def run_(self,*a):
        with contextlib.redirect_stdout(io.StringIO()) as o:self.assertEqual(cli.main([str(x) for x in a]),0)
        return json.loads(o.getvalue())
    def test_what_materials_say(self):
        u=unity(self.dir/"u",[("Wall","MainTex","wall.png"),("Wall","NormalMap0","wall_x.png"),("Wall","MaskMap","wall_y.png"),("Floor","MainTex","two.png"),("Floor","BumpMap","two.png")]);d,two=purpose.slots(u);self.assertEqual({n:v for (_,n),v in d.items()},{"wall.png":("color","unity"),"wall_x.png":("normal","unity"),"wall_y.png":("packed","unity")});self.assertEqual(two,1)
        g=self.dir/"g";g.mkdir();(g/"a.gltf").write_text(json.dumps({"images":[{"uri":"a%20b.png"},{"uri":"orm.png"},{"uri":"data:x"}],"textures":[{"source":0},{"source":1},{"source":2},{}],"materials":[{"pbrMetallicRoughness":{"baseColorTexture":{"index":0},"metallicRoughnessTexture":{"index":1}},"occlusionTexture":{"index":1},"normalTexture":{"index":2},"emissiveTexture":{"index":9}}]}))
        (g/"bad.gltf").write_text("{");(g/"b.tscn").write_text('[gd_scene]\n[ext_resource type="Texture2D" uid="uid://x" path="res://art/h.png" id="3_ab"]\n[sub_resource type="StandardMaterial3D" id="1"]\nnormal_texture = ExtResource("3_ab")\nheightmap_texture = ExtResource("9")\n');(g/"s.nif").write_bytes(plain())
        self.assertEqual({n:v[0] for (_,n),v in purpose.slots(g)[0].items()},{"a b.png":"color","orm.png":"packed","h.png":"normal","a.dds":"color","a_n.dds":"normal"})
        with self.assertRaisesRegex(ValueError,"folder"):purpose.slots(g/"none")
    def test_one_project_helps_another_without_a_file_in_common(self):
        ask=lambda n,**k:purpose.tell(n,**k);self.assertIsNone(ask("Door_zq.png")["treat"]);before=ask("Door_zq.png",engine="unity")
        first=unity(self.dir/"first",[(f"M{i}",s,f"{w}_{e}.png") for i,w in enumerate(("tree","rock","car","roof","lamp","sofa","ship","vase")) for s,e in (("BumpMap","zq"),("MainTex","kk"),("MaskMap","pp"))]);r=self.run_("texture-learn",first,"--authorized");self.assertEqual((r["textures"],r["purposes"]),(24,{"normal":8,"color":8,"packed":8}))
        now=ask("Door_zq.png",engine="unity");self.assertEqual((now["purpose"],now["treat"],now["trust"],now["by"]),("normal","normal","likely",["name: zq"]));self.assertIsNone(before["purpose"]);self.assertEqual(ask("Other_pp.tga",engine="unity")["treat"],"data")
        # Learned twice is known once, and what is kept has no name of a thing.
        share=now["share"];self.run_("texture-learn",first,"--authorized");self.assertEqual(ask("Door_zq.png",engine="unity")["share"],share)
        with memory._open() as db:self.assertEqual({r["word"] for r in db.execute("SELECT word FROM habits")},{"zq","kk","pp",""});self.assertNotIn(str(self.dir),json.dumps([dict(r) for r in db.execute("SELECT * FROM habits")]))
        # To another computer, and taken back.
        e=memory.export()
        with mock.patch.dict("os.environ",{"REVERSEFORGE_HOME":str(self.dir/"other")}):
            (self.dir/"other").mkdir();self.assertIsNone(ask("Door_zq.png",engine="unity")["purpose"]);self.assertEqual(memory.bring(e)["habits_new"],6);self.assertEqual(ask("Door_zq.png",engine="unity")["purpose"],"normal")
        self.assertEqual(self.run_("texture-forget",r["source"],"it was a test")["status"],"not used any more");self.assertIsNone(ask("Door_zq.png",engine="unity")["purpose"])
        with self.assertRaisesRegex(ValueError,"not known"):purpose.forget("S-0","x")
        with self.assertRaisesRegex(ValueError,"authorization"):purpose.learn(first,authorized=False)
        with self.assertRaisesRegex(ValueError,"No material"):(self.dir/"empty").mkdir();purpose.learn(self.dir/"empty",authorized=True)
    def test_hints_are_weighed_and_differences_said(self):
        w=[purpose.words()];t=lambda n,**k:purpose.tell(n,known=w,**k)
        self.assertEqual({k:t("wall_albedo.png",shows="vectors")[k] for k in ("purpose","trust","against")},{"purpose":"normal","trust":"guess","against":["name: albedo"]})
        self.assertEqual(t("wall_normal.png",shows="vectors")["trust"],"likely");self.assertEqual(t("x.dds",format="bc5")["treat"],"normal")
        s=t("wall_n.png",slot="color",shows="vectors");self.assertEqual((s["purpose"],s["trust"],s["against"]),("color","likely",["pixels: vectors"]));self.assertEqual(t("q",slot="ao",shows="gray")["trust"],"sure")
        a=t("Wall_Roughness.png",shows="gray");self.assertEqual((a["purpose"],a["treat"]),("roughness","data"));self.assertEqual(t("Thing.png")["trust"],"unknown")
    def test_the_plain_name_of_a_family_is_the_color(self):
        w=[purpose.words()];k=purpose.families(["Textures\\own\\Door01.dds","textures/own/door01_n.dds","textures/own/lamp_d.dds","textures/own/lamp.dds","x/door01_big.dds","textures/a_n"],w);self.assertEqual(k,{"textures/own/door01","textures/a"})
        a=purpose.tell("Door01.dds",known=w,family=True);self.assertEqual((a["purpose"],a["trust"],a["by"]),("color","likely",["name: the plain one of its family"]));self.assertIsNone(purpose.tell("Door01.dds",known=w)["purpose"])
        self.assertEqual(purpose.tell("Door01_n.dds",known=w,family=True)["purpose"],"normal");self.assertIn("name: the plain one of its family",purpose.tell("Door01.dds",known=w,family=True,format="bc5")["against"]);self.assertNotEqual(purpose.tell("Door01.dds",known=w,family=True,format="bc5")["trust"],"likely")
    def test_a_package_teaches_too(self):
        p=self.put(bsa([("meshes\\own\\sheet.nif",plain())],105),"own.bsa");self.assertEqual({n:v for (_,n),v in purpose.slots(p)[0].items()},{"a.dds":("color","creation"),"a_n.dds":("normal","creation")});r=self.run_("texture-learn",p,"--authorized");self.assertEqual((r["textures"],r["engines"]),(2,["creation"]))
        self.assertEqual(purpose.slots(self.dir)[0],purpose.slots(p)[0]);self.put(b"BSA\0"+bytes(40),"bad.bsa");self.assertEqual(len(purpose.slots(self.dir)[0]),2)
        with self.assertRaisesRegex(ValueError,"No material"):purpose.learn(self.dir/"bad.bsa",authorized=True)
    def test_a_plain_name_counts_only_where_an_engine_has_that_habit(self):
        """In mods for the Creation Engine the name without an ending is the color. Four authors have to say so; in other engines, and with a short ending that nobody knows, nothing is told."""
        rows=[("red wall.dds","color"),("old door.dds","color"),("big chair.dds","color"),("wall_n.dds","normal"),("lamp_g.dds","emissive")];h=purpose.habits(rows);self.assertEqual(dict(h[("plain","")]),{"color":3});one=("creation",h);say=lambda n,k,e="creation":purpose.tell(n,engine=e,known=[purpose.words(),*k])
        t=say("green bench.dds",[one]*4);self.assertEqual((t["purpose"],t["trust"]),("color","likely"));self.assertIn("plain",t["by"][0])
        self.assertEqual([say(*a)["purpose"] for a in (("green bench.dds",[one]*3),("bench_q.dds",[one]*4),("green bench.dds",[one]*4,"unity"),("green bench.dds",[one]*4,None))],[None]*4)
        odd=("creation",purpose.habits([(f"{w} thing.dds","mask") for w in ("a red","a blue","an old")]));self.assertIsNone(say("green bench.dds",[one]*3+[odd])["purpose"])
        self.assertEqual(purpose.tell("green bench.dds",engine="creation",format="bc5",known=[purpose.words()]+[one]*4)["against"],["name: a plain one, which is one thing in this engine"])
    def test_the_file_that_comes_with_the_engine(self):
        d=json.loads(purpose.SEED.read_text(encoding="utf-8"));self.assertEqual((len(d["sources"]),sum(x["engine"]=="creation" for x in d["sources"])),(16,7))
        for x in d["sources"]:
            for s,c in x["signs"].items():self.assertIn(s.split("|")[0],("end","in","none","plain"));self.assertLessEqual(set(c),set(purpose.PURPOSES))
    def test_a_plan_asks_the_model_that_uses_the_texture(self):
        p=self.put(bsa([("meshes\\own\\sheet.nif",plain()),("textures\\own\\a.dds",texture(8,8,4)),("textures\\own\\a_n.dds",texture(8,8,4)),("textures\\own\\lone.dds",texture(8,8,4))],105),"own.bsa");get=lambda n:rework.plan(p,"textures/own/"+n)["texture"]["purpose"]
        self.assertEqual(get("a.dds"),{"purpose":"color","trust":"sure","by":["material"]});self.assertEqual(get("a_n.dds")["purpose"],"normal");self.assertNotEqual(get("lone.dds").get("trust"),"sure")
@unittest.skipUnless(pillow(),"needs Pillow and NumPy")
class Pixels(Base):
    def test_what_pixels_show(self):
        from PIL import Image
        for how,want in (("color","colored"),("gray","gray"),("vectors","vectors"),("flat","flat")):
            with Image.open(paint(self.dir/(how+".png"),how)) as i:self.assertEqual(purpose.look(i),want)
        with Image.new("I;16",(40,40),30000) as i:self.assertEqual(purpose.look(i),"flat")
        with Image.new("RGB",(3,2),(128,128,255)) as i:self.assertEqual(purpose.look(i),"vectors")
    def test_a_folder_with_its_materials(self):
        u=unity(self.dir/"game",[("Wall","MainTex","one.png"),("Wall","MaskMap","two.png"),("Wall","BumpMap","three.png")])
        for n,how in (("one","color"),("two","color"),("three","vectors"),("four_kk","color"),("odd","color")):paint(u/(n+".png"),how)
        r=purpose.one(u/"two.png",materials=u);self.assertEqual((r["purpose"],r["trust"],r["pixels"]),("packed","sure","colored"))
        from reverseforge import projects
        root=self.dir/"p";projects.init(root,"alvo","Alvo",authorized=True);first=unity(self.dir/"first",[(f"M{i}","MainTex",f"{w}_kk.png") for i,w in enumerate(("tree","rock","car","roof","lamp","sofa"))]);purpose.learn(first,authorized=True)
        i=texture_sets.add(root,u,authorized=True)["id"];rows=lambda:(texture_sets.scan(root,i,authorized=True),{r["path"]:(r["kind"],r["trust"],r["why"]) for r in texture_sets.files(root,i)["files"]})[1];got=rows()
        self.assertEqual(got["one.png"],("color","sure","material"));self.assertEqual(got["two.png"],("data","sure","material"));self.assertEqual(got["three.png"][0],"normal");self.assertEqual(got["four_kk.png"],("color","likely","habit"));self.assertEqual(got["odd.png"][1],"unknown");self.assertEqual(rows(),got)
        (u/"Wall.mat").unlink();self.assertEqual(rows()["two.png"][1],"unknown")
if __name__=="__main__":unittest.main()
