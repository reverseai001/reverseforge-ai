"""Models of REDengine 4 with bones, of our own: written by tests/red_files.py without the code that is tested."""
import unittest
from reverseforge import cr2w,gltf,redmesh
from tests import red_files as R
from tests.test_cr2w import SQUARE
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
if __name__=="__main__":unittest.main()
