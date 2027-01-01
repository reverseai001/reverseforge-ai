"""Models of REDengine 4 with bones, of our own: written by tests/red_files.py without the code that is tested."""
import os,struct,unittest
from unittest import mock
from reverseforge import cr2w,gltf,graphics,inside,memory,nifmove,redarchive,redmesh,redmove,redtex,rework
from tests import red_files as R
from tests.test_cr2w import Case,SQUARE,chain
from tests.test_nifmove import editor
from tests.test_packs import rdar
from tests.test_redmove import BODY,walk
from tests.test_phyre_mesh import edit,remade
# The opposite of where each bone stood, by rows, worked out by hand. Root stands at (2, 0, .5). Arm stands at (1, 0, 0), turned a quarter about z: x points to y, y to -x.
ROOT=("Root",[1,0,0,0, 0,1,0,0, 0,0,1,0, -2,0,-.5,1]);ARM=("Arm",[0,-1,0,0, 1,0,0,0, 0,0,1,0, 0,1,0,1]);HAND=("Hand",ROOT[1])
HELD=[[(0,255),(0,0),(0,0),(0,0)],[(1,255),(0,0),(0,0),(0,0)],[(1,128),(0,127),(0,0),(0,0)],[(0,51),(2,204),(0,0),(0,0)]]
def body(held=HELD,eight=False,bones=(ROOT,ARM,HAND),**more):return R.mesh([SQUARE,SQUARE],bones=list(bones),held=[held,HELD if not eight else held],eight=eight,**more)
def paint(rows):
    """The same .glb with other bones and weights for some vertices of the first part. rows: {vertex: [(bone, weight)]}."""
    def change(name,what,x):
        if name!="part 0 lod 1" or what not in("JOINTS_0","WEIGHTS_0"):return None
        for i,r in rows.items():x[i]=[(j if what=="JOINTS_0" else w) for j,w in (r+[(0,0.0)]*4)[:4]]
        return x
    return change
class Bones(unittest.TestCase):
    def test_a_model_stands_on_its_bones_and_comes_back_unchanged(self):
        b=body();g,said=redmesh.to_glb(b);self.assertEqual([x["bones"] for x in said["shapes"]],[3,3]);self.assertEqual(redmesh.from_glb(b,g)[0],b);a,_=gltf.read(g)
        for x,y in zip(a["held"],({"Root":1},{"Arm":1},{"Arm":128/255,"Root":127/255},{"Hand":.8,"Root":.2})):
            self.assertEqual(x.keys(),y.keys())
            for k in y:self.assertAlmostEqual(x[k],y[k],delta=1e-6)
        n={x["name"]:x for x in gltf._open(g)[0]["nodes"]};near=lambda p,q:self.assertTrue(all(abs(x-y)<1e-6 for x,y in zip(p,q)),(p,q))
        near(n["Root"]["translation"],(2,.5,0));near(n["Arm"]["translation"],(1,0,0));near([abs(x) for x in n["Arm"]["rotation"]],(0,.5**.5,0,.5**.5));self.assertGreater(n["Arm"]["rotation"][1]*n["Arm"]["rotation"][3],0)  # a quarter about the axis that is up
        for where in a["where"].values():near(where,gltf.SAME)
        for p,q in zip(a["at"],((1,.5,2),(3,.5,2),(3,.5,-2),(1,.5,-2))):near(p,q)
    def test_a_skeleton_hangs_each_bone_on_its_own(self):
        b=body();alone,_=redmesh.to_glb(b);rig=[("Root",-1),("Between",0),("Arm",1),("Extra",2),("Hand",3)];g,said=redmesh.to_glb(b,rig=rig);self.assertEqual((said["bones"],said["bones_that_hang_on_another"]),(3,2));up=dict(gltf.nodes(g));self.assertEqual((up["Arm"],up["Hand"],up["Root"]),("Root","Arm","Skeleton"))
        self.assertEqual(redmesh.from_glb(b,g)[0],b);p,q=(gltf.read(x)[0] for x in (alone,g));self.assertEqual(p["held"],q["held"])  # the same model on the same places, only the tree is another
        for x,y in zip(p["at"],q["at"]):self.assertEqual(x,y)
        for k in p["where"]:self.assertTrue(all(abs(x-y)<1e-6 for x,y in zip(p["where"][k],q["where"][k])))
        z,said=redmesh.from_glb(b,edit(g,paint({1:[(0,.25),(2,.75)]})));self.assertEqual(said[0]["state"],"changed in place");self.assertEqual(redmesh.hangs(["a","a","b"],[("a",-1),("b",0)]),{})
    def test_painted_weights_change_only_their_vertices(self):
        b=body();g,_=redmesh.to_glb(b);z,said=redmesh.from_glb(b,edit(g,paint({1:[(0,.25),(2,.75)]})));self.assertEqual([(x["state"],x.get("weights")) for x in said],[("changed in place",1),("the same",None)])
        old,new=cr2w.File(b).buffers[1][1],cr2w.File(z).buffers[1][1];self.assertEqual([i for i in range(len(old)) if old[i]!=new[i]],[24,28,29]);self.assertEqual(new[24:32],bytes([2,0,0,0,191,64,0,0]))
        self.assertEqual(redmesh.from_glb(b,edit(g,paint({1:[(1,.995),(0,.005)]})))[0],b)
    def test_of_eight_bones_four_are_shown_and_the_others_stay_until_painted(self):
        many=[[(0,100),(1,60),(2,40),(0,20),(1,15),(2,10),(0,6),(1,4)],*([*x,*[(0,0)]*4] for x in HELD[1:])];b=body(many,True);g,said=redmesh.to_glb(b);self.assertTrue(said["shapes"][0]["more_than_four_bones"]);self.assertEqual(redmesh.from_glb(b,g)[0],b)
        z,said=redmesh.from_glb(b,edit(g,paint({0:[(1,1.0)]})));self.assertEqual(said[0]["weights"],1);new=cr2w.File(z).buffers[1][1];self.assertEqual(new[8:24],bytes([1])+bytes(7)+bytes([255])+bytes(7));self.assertEqual(new[24:],cr2w.File(b).buffers[1][1][24:])
    def test_other_vertices_bring_their_weights(self):
        b=body();g,_=redmesh.to_glb(b);key="part 0 lod 1"
        def finer(m):
            for k in ("at","uv","normals","held","colors"):m[k]=list(m[k])
            m["at"].append((2.0,1.0,0.0));m["uv"].append((.5,.5));m["normals"].append((0,1,0));m["colors"]+=[m["colors"][0]] if m["colors"] else [];m["held"].append({"Hand":.5,"Arm":.5});m["faces"]=[(0,1,4),(1,2,4),(2,3,4),(3,0,4)];m["numbers"]=[]
        z,said=redmesh.from_glb(b,remade(g,{key:finer}));self.assertEqual((said[0]["state"],said[0]["vertices"],said[1]["state"]),("built anew",5,"the same"));m=gltf.read(redmesh.to_glb(z)[0])
        self.assertEqual({k:round(v,1) for k,v in m[0]["held"][4].items()},{"Hand":.5,"Arm":.5});self.assertEqual([set(x) for x in m[0]["held"][:4]],[{"Root"},{"Arm"},{"Arm","Root"},{"Hand","Root"}]);self.assertEqual(m[1]["held"],gltf.read(g)[1]["held"]);self.assertEqual(redmesh.from_glb(z,redmesh.to_glb(z)[0])[0],z)
        def strange(m):finer(m);m["held"][4]={}
        with self.assertRaisesRegex(ValueError,"hang on no bone"):redmesh.from_glb(b,remade(g,{key:strange}))
    def test_a_vertex_on_no_bone_and_a_bone_with_the_name_that_an_editor_makes(self):
        none=[[(0,0)]*4,*HELD[1:]];b=body(none,bones=(ROOT,ARM,("neutral_bone",ROOT[1])));g,_=redmesh.to_glb(b);self.assertEqual(gltf.read(g)[0]["held"][0],{"Root":1.0});self.assertEqual(redmesh.from_glb(b,g)[0],b)
        for want in ([(1,1.0)],[(2,1.0)]):
            z,said=redmesh.from_glb(b,edit(g,paint({0:want})));self.assertEqual(said[0]["weights"],1);self.assertEqual(gltf.read(redmesh.to_glb(z)[0])[0]["held"][0],{("Arm","neutral_bone")[want[0][0]-1]:1.0})
    def test_bones_that_do_not_fit_leave_the_model_as_it_was_shown_before(self):
        flat=("Flat",[0]*15+[1])
        for bones,held in (((ROOT,),HELD),((ROOT,ARM,flat),HELD)):
            b=body(held,bones=bones);g,said=redmesh.to_glb(b);self.assertIn("not shown",str(said["shapes"][0]["bones"]));self.assertEqual(gltf.read(g)[0]["held"],[]);self.assertEqual(redmesh.from_glb(b,g)[0],b)
        b=body(bones=(ROOT,("Root",ARM[1]),HAND));g,_=redmesh.to_glb(b);self.assertEqual(sorted(gltf.read(g)[0]["held"][2]),["Root#0","Root#1"]);self.assertEqual(redmesh.from_glb(b,g)[0],b)
class Flow(Case):
    def test_the_skeleton_is_looked_for_by_the_bones_of_the_model(self):
        rig=lambda *r:R.rig([(n,u,(0,0,0),(0,0,0,1),(1,1,1)) for n,u in r]);own=rig(("Root",-1),("Arm",0),("Hand",1));bent=rig(("Root",-1),("Hand",0),("Arm",1));few=rig(("Root",-1),("Other",0))
        def ask(**rigs):
            p=self.put(rdar([("my\\body.mesh",redarchive.split(body())[0]),*((f"my\\{k}.rig",[v]) for k,v in rigs.items())]),f"{len(list(self.dir.iterdir()))}.archive");to=self.dir/f"o{p.stem}";to.mkdir();return rework.picture(p,"my/body.mesh",to,"glb",authorized=True)
        r=ask(other=few,own=own);self.assertEqual((r["skeleton"],r["bones_found_in_it"],r["bones_that_hang_on_another"]),("my/own.rig",3,2));self.assertEqual(ask(d=own,c=own)["skeleton"],"my/c.rig")
        for rigs in ({},{"few":few},{"own":own,"bent":bent}):r=ask(**rigs);self.assertIsNone(r["skeleton"]);self.assertIn("side by side",r["note"])
    def test_one_wish_takes_a_larger_texture_a_painted_model_and_another_movement_into_one_new_package(self):
        l=chain(16,16,8);files={"own\\skin_d.xbm":R.texture(b"".join(struct.pack("<2HI",0xf800-(i%4<<11),0x1f,0) for i in range(sum(n for _,n in l)//8)),16,16,l,compression="TCM_DXTNoAlpha"),"own\\body.mesh":body(own=[R.material({"DiffuseTexture":"own\\skin_d.xbm"})]),"own\\walk.anims":R.anims([walk(),walk("run",1.0)],"own\\body.rig"),"own\\body.rig":R.rig(BODY),"own\\other.mi":R.material({"DiffuseTexture":"own\\skin_d.xbm"})}
        p=self.put(rdar([(k,redarchive.split(v)[0]) for k,v in files.items()]),"own.archive");before=p.read_bytes();put={}
        for name,change in (("own/body.mesh",lambda g:edit(g,paint({1:[(2,1.0)]}))),("own/walk.anims",lambda g:editor(g,lambda name,who,path,t,v:(v[0],v[1]+5,v[2]) if path=="translation" and who=="Hand#2" and name=="run" else v))):
            r=rework.picture(p,name,self.dir/name[4:8],"glb",authorized=True) if (self.dir/name[4:8]).mkdir() is None else None;f=self.dir/(name[4:8]+".glb");f.write_bytes(change(rework.Path(r["path"]).read_bytes()));put[name]=f
        r=graphics.plan(p,"texturas 2x, com os meus modelos e animações",self.dir/"w",put=put,authorized=True);self.assertEqual((r["textures"],r["not_possible"],sorted((g["path"],g["what"],g["changed"]) for g in r["given"])),(1,[],[("own/body.mesh","model",True),("own/walk.anims","movement",True)]))
        r=graphics.run(self.dir/"w",authorized=True);self.assertEqual({x["state"] for x in r["steps"]},{"done"},[x for x in r["steps"] if x["state"]!="done"]);self.assertEqual(p.read_bytes(),before)
        out=next((self.dir/"w"/"result").glob("*.archive"));k=inside.PACKS["RDAR"](out);now={x["path"].replace("\\","/"):b"".join(k.pieces(x)) for x in k.rows}
        self.assertEqual(gltf.read(redmesh.to_glb(now["own/body.mesh"])[0])[0]["held"][1],{"Hand":1.0});old,new=(redmove.Set(b).clips for b in (files["own\\walk.anims"],now["own/walk.anims"]));self.assertEqual(old[0].bytes(),new[0].bytes())
        for t,w in old[1].lines()[2,"at"][1]:self.assertTrue(all(abs(a-b)<1e-4 for a,b in zip(nifmove.value(new[1].lines()[2,"at"],t,False),(w[0],w[1]+5,w[2]))))
        t=redtex.find(cr2w.File(now["own/skin_d.xbm"]));self.assertEqual((t["width"],t["height"]) if isinstance(t,dict) else (t.width,t.height),(32,32))
        for same in ("own/body.rig","own/other.mi"):self.assertEqual(cr2w.ready(now[same]),cr2w.ready(files[same.replace("/","\\")]))
    def test_what_came_of_a_model_in_one_game_is_known_in_the_next_one_without_any_name(self):
        own=mock.patch.dict(os.environ,{"REVERSEFORGE_HOME":str(self.dir/"memory")});own.start();self.addCleanup(own.stop)
        box=lambda name,b:self.put(rdar([(k,redarchive.split(v)[0]) for k,v in b.items()]),name);secret=(("SecretSpine",ROOT[1]),ARM,HAND);a=body(bones=secret);p=box("first.archive",{"secret\\hero.mesh":a});g=redmesh.to_glb(a)[0];f=self.dir/"mine.glb"
        def strange(m):
            for k in ("at","uv","normals","held","colors"):m[k]=list(m[k])
            m["at"].append((2.0,1.0,0.0));m["uv"].append((.5,.5));m["normals"].append((0,1,0));m["colors"]+=[m["colors"][0]] if m["colors"] else [];m["held"].append({"SecretSpine":1.0});m["faces"]=[(0,1,4),(1,2,4),(2,3,4),(3,0,4)];m["numbers"]=[]
        bad=self.dir/"bad.glb";bad.write_bytes(remade(g,{"part 0 lod 1":lambda m:(strange(m),m["held"].__setitem__(4,{}))}))
        with self.assertRaisesRegex(ValueError,"hang on no bone"):rework.edit(p,self.dir/"n.archive",{"secret/hero.mesh":bad},authorized=True)
        with self.assertRaisesRegex(ValueError,"hang on no bone"):graphics.plan(p,"os meus modelos",self.dir/"p0",put={"secret/hero.mesh":bad},authorized=True)
        f.write_bytes(g);rework.edit(p,self.dir/"n0.archive",{"secret/hero.mesh":f},authorized=True)  # nothing changed, so nothing is learned
        f.write_bytes(remade(g,{"part 0 lod 1":strange}));rework.edit(p,self.dir/"n1.archive",{"secret/hero.mesh":f},authorized=True);f.write_bytes(edit(g,paint({1:[(2,1.0)]})));rework.edit(p,self.dir/"n2.archive",{"secret/hero.mesh":f},authorized=True)
        q=box("other.archive",{"elsewhere\\door.mesh":body(),"elsewhere\\door.rig":R.rig(BODY)});r=rework.plan(q,"elsewhere/door.mesh")["earlier_changes"];self.assertEqual({k:v for k,v in r.items() if k!="why"},{"worked":2,"refused":2,"built_anew":1});self.assertEqual(len(r["why"]),1);self.assertIn("hang on no bone",r["why"][0])
        d=graphics.plan(q,"texturas 2x",self.dir/"p1",authorized=True);self.assertEqual(d["steps"][1]["found"]["earlier_changes"],{"model":r});self.assertNotIn("earlier_changes",rework.plan(q,"elsewhere/door.rig"))
        every=str(memory.export()["runs"])
        for name in ("Secret","secret","hero","mine","bad.glb","part 0"):self.assertNotIn(name,every)
if __name__=="__main__":unittest.main()
