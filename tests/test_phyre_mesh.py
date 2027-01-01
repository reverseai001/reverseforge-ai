"""Models, skeletons, materials and movements of PhyreEngine. Every file is written by phyre_files.py; no file of a game was read here."""
import json,math,struct,unittest
from pathlib import Path
from reverseforge import assets,gltf,phyre,phyre_mesh,purpose,rework,studies
from tests.phyre_files import Cluster,model,movement,texture,rig
from tests.test_packs import vbf
from tests.test_phyre import some
from tests.test_purpose import pillow
from tests.test_repack import Base

def edit(glb,change):
    """The .glb with the numbers of its columns changed. change(mesh or animation, what, rows) gives the new rows, or None."""
    d,column=gltf._open(glb);n=struct.unpack_from("<I",glb,12)[0];b=bytearray(glb)
    def put(i,name,what):
        a=d["accessors"][i];v=d["bufferViews"][a["bufferView"]];raw=gltf._FORM[a["componentType"]][0];new=change(name,what,[list(x) for x in column(i)])
        if new is None:return
        at=28+n+v["byteOffset"]
        for r in new:
            top=gltf._FORM[a["componentType"]][1] if a.get("normalized") else None;r=[round(x*top) for x in r] if top else r;struct.pack_into(f"<{len(r)}{raw}",b,at,*r);at+=struct.calcsize(f"<{len(r)}{raw}")
    for m in d["meshes"]:
        for k,i in m["primitives"][0]["attributes"].items():put(i,m["name"],k)
    for a in d.get("animations",()):
        for c in a["channels"]:put(a["samplers"][c["sampler"]]["output"],d["nodes"][c["target"]["node"]]["name"],c["target"]["path"])
    return bytes(b)
def remade(glb,shapes={},curves={}):
    """The .glb as an editor writes it with another geometry or other keys. shapes: {name: changes the mesh that gltf.read gives}. curves: {(node, path): (whether it jumps, [(time, value)])}."""
    d,_=gltf._open(glb);n=struct.unpack_from("<I",glb,12)[0];g=gltf.Glb({});empty=g.d;g.d={**empty,**d};g.b=bytearray(glb[28+n:]);names=[x["name"] for x in d["nodes"]];pad=lambda x,z:(*x,z,z,z,z)[:4]
    for m in gltf.read(glb):
        if m["node"] not in shapes:continue
        shapes[m["node"]](m);node=next(x for x in d["nodes"] if x["name"]==m["node"]);more={}
        if m.get("held"):bones=[names[i] for i in d["skins"][node["skin"]]["joints"]];held=[sorted(h.items(),key=lambda x:-x[1]) for h in m["held"]];more={"joints":[pad([bones.index(k) for k,_ in h],0) for h in held],"weights":[pad([w for _,w in h],0.0) for h in held]}
        node["mesh"]=g.mesh(m["node"],at=m["at"],faces=m["faces"],uv=m["uv"],normals=m["normals"],colors=[[round(255*c) for c in x] for x in m["colors"]],**more)
    for (name,path),(step,keys) in curves.items():
        for a in g.d["animations"]:
            c=next(c for c in a["channels"] if names[c["target"]["node"]]==name and c["target"]["path"]==path);was=g.d["animations"];g.motion("x",[(c["target"]["node"],path,step,[t for t,_ in keys],[v for _,v in keys])]);a["samplers"].append(was.pop()["samplers"][0]);c["sampler"]=len(a["samplers"])-1
    return bytes(g)
def taller(m):
    """Another ring of points on a pole, between the second and the third, and the four sides that it takes."""
    for k in ("at","uv","normals","held"):m[k]=list(m[k])
    m["at"]+=[(x,1.5,z) for x,y,z in m["at"][:4]];m["uv"]+=[(u,.75) for u,_ in m["uv"][:4]];m["normals"]+=m["normals"][:4]
    if m["held"]:m["held"]+=[{"Lower":.25,"Upper":.75}]*4
    m["faces"]=[f for a,b in ((0,4),(4,12),(12,8)) for k in range(4) for p,q in ((k,(k+1)%4),) for f in ((a+p,a+q,b+q),(a+p,b+q,b+p))]
def cornered(m):
    for k in ("at","uv","normals","colors"):m[k]=list(m[k])[:3]
    m["at"][2]=(.5,2,0);m["faces"]=[(0,1,2)]
WAYS=((0,),(1,),(2,),(3,),(4,),(5,),(6,),(1,4,2,6,3))
class Models(unittest.TestCase):
    def test_bones_of_a_part_in_each_form_that_files_keep_them(self):
        # As objects, as numbers behind the part, and with fields bound by number and the head told as classes: the same model.
        want=phyre_mesh.to_glb(model())[0]
        for more in ({"inline":True},{"heads":True},{"heads":True,"inline":True}):
            for ways in ((0,),(1,),(5,),(1,4,2,6,3)):
                b=model(ways=ways,**more);self.assertEqual(phyre_mesh.to_glb(b)[0],want);self.assertEqual(phyre_mesh.from_glb(b,want)[0],b)
    def test_a_tree_of_many_bones(self):
        for heads,form in ((False,(2,0x13)),(True,(3,15)),(True,(3,0x13))):
            b=rig(7,heads=heads,form=form);g,said=phyre_mesh.to_glb(b);self.assertEqual([x["bones"] for x in said["shapes"]],[21,21]);self.assertEqual(phyre_mesh.from_glb(b,g)[0],b);m=phyre_mesh.Model(b);self.assertNotEqual(m.parts[0].bones,m.parts[1].bones)
    def test_every_way_to_bind_objects_goes_out_and_back_as_it_was(self):
        for ways in WAYS:
            for more in ({},{"together":True,"form":(3,15)},{"strip":True,"bones":False},{"moves":False},{"flagged":True,"wide":True}):
                with self.subTest(ways=ways,**more):
                    b=model(ways=ways,**more);self.assertEqual(bytes(phyre.File(b)),b);g,said=phyre_mesh.to_glb(b);self.assertEqual([(x["name"],x["vertices"],x["faces"]) for x in said["shapes"]],[("Board#0",4,2),("Pole#1",12,16)]);self.assertNotIn("not_read",said)
                    back,r=phyre_mesh.from_glb(b,g);self.assertEqual(back,b);self.assertEqual({x["state"] for x in r},{"the same"})
    def test_what_a_model_says(self):
        g,said=phyre_mesh.to_glb(model());self.assertEqual([x["textures"] for x in said["shapes"]],[{"DiffuseMapSampler":"own/other.dds"},{"DiffuseMapSampler":"own/skin.dds"}]);self.assertEqual([x["material"] for x in said["shapes"]],["Plain","Skin"]);self.assertEqual(said["movements"],[{"name":"Wave","curves":3,"seconds":2.0,"other_curves":1}])
        m={x["name"]:x for x in gltf.read(g)};board=m["Board#0"];world=board["where"][""];self.assertEqual([tuple(round(v,5) for v in gltf.at(world,p)) for p in board["at"]],[(2,1,0),(2,1,-1),(2,2,-1),(2,2,0)]);self.assertEqual(board["colors"][1],(1.0,128/255,0.0,1.0))
        pole=m["Pole#1"];self.assertEqual([pole["held"][i] for i in (0,4,8)],[{"Lower":1.0},{"Lower":.5,"Upper":.5},{"Upper":1.0}]);d=gltf._open(g)[0];up=next(x for x in d["nodes"] if x["name"]=="Upper");self.assertEqual(up["translation"],[0,1,0]);lower=next(x for x in d["nodes"] if x["name"]=="Lower");self.assertIn(d["nodes"].index(up),lower["children"]);self.assertIn(d["nodes"].index(lower),next(x for x in d["nodes"] if x["name"]=="Armature")["children"])  # also a bone that holds nothing
        lines=gltf.motions(g)["Wave"];self.assertEqual(set(lines),{"Upper","Board","Pole"});self.assertTrue(lines["Board"]["lines"]["at"][0]);self.assertEqual([round(math.degrees(2*math.asin(v[2]))) for t,v in lines["Upper"]["lines"]["turn"][1] if t in (0,.5,1,2)],[0,40,-20,0])
        is_=assets.one(model(),{});self.assertEqual((is_["what"],is_["names"]),("model",["own/other.dds.phyre","own/skin.dds.phyre"]));self.assertEqual(purpose.worn(model()),[("own/other.dds","color"),("own/skin.dds","color")]);self.assertIsNone(purpose.worn(texture("DXT1",4,4,1,bytes(8))))
    def test_only_what_changed_is_written(self):
        for more in ({},{"together":True,"form":(3,15)},{"form":(3,0x13)}):
            b=model(**more);g=phyre_mesh.to_glb(b)[0]
            def change(name,what,rows):
                if name=="Pole#1" and what=="POSITION":rows[9][0]+=.5;return rows
                if name=="Board#0" and what=="TEXCOORD_0":rows[2]=[.25,.75];return rows
                if name=="Board#0" and what=="COLOR_0":rows[0]=[0,1,0,1];return rows
                if name=="Pole#1" and what=="WEIGHTS_0":rows[5]=[.2,.8,0,0];return rows
                if name=="Upper" and what=="rotation":return [[0,math.sin(.2),0,math.cos(.2)]]*len(rows)
            with self.subTest(**more):
                new,said=phyre_mesh.from_glb(b,edit(g,change));self.assertEqual(len(new),len(b));self.assertEqual([x["state"] for x in said],["changed in place"]*2+["changed"]);self.assertEqual((said[0]["uv"],said[0]["colors"],said[1]["moved"],said[1]["weights"]),(1,1,1,1));self.assertIn("note",said[1])
                s=phyre_mesh.Model(new);old=phyre_mesh.Model(b);self.assertEqual([i for i,(p,q) in enumerate(zip(s.parts[1].at,old.parts[1].at)) if p!=q],[9]);self.assertEqual(s.parts[0].uv[2],(.25,.75));self.assertEqual(s.parts[0].colors[0],(0,255,0,255));self.assertEqual([round(x,2) for x in s.parts[1].weights[5]],[.8,.2,0,0] if s.parts[1].joints[5][0]!=old.parts[1].joints[5][0] else [.2,.8,0,0])
                t=phyre_mesh.clips(phyre.File(new))[0].tracks;self.assertEqual(len(t[0].keys),4);self.assertTrue(all(abs(v[1]-math.sin(.2))<1e-5 for _,v in t[0].keys));self.assertEqual([x.keys for x in t[1:]],[x.keys for x in phyre_mesh.clips(phyre.File(b))[0].tracks[1:]]);self.assertTrue(all(x["state"]=="the same" for x in phyre_mesh.from_glb(new,phyre_mesh.to_glb(new)[0])[1]))
    def test_another_geometry_goes_back(self):
        for ways in ((0,),(5,),(1,4,2,6,3)):
            for more in ({},{"together":True,"form":(3,15)},{"wide":True,"paint":3},{"strip":True,"bones":False}):
                with self.subTest(ways=ways,**more):
                    b=model(ways=ways,**more);g=phyre_mesh.to_glb(b)[0];new,said=phyre_mesh.from_glb(b,remade(g,{"Board#0":cornered,"Pole#1":taller}));self.assertEqual([(x["state"],x["vertices"],x["faces"]) for x in said[:2]],[("built anew",3,1),("built anew",16,24)]);f=phyre.File(new);self.assertEqual(bytes(f),new);h=f.head;self.assertEqual(len(f.pixels),h["index_bytes"]+h["vertex_bytes"])
                    want={};[want.__setitem__(m["node"],m) for m in gltf.read(remade(g,{"Board#0":cornered,"Pole#1":taller}))];s=phyre_mesh.Model(new);self.assertEqual(s.no,[])
                    for p in s.parts:
                        m=want[p.name];self.assertEqual(p.faces,[tuple(x) for x in m["faces"]]);self.assertEqual([tuple(round(v,5) for v in x) for x in p.at],[tuple(round(v,5)+0 for v in x) for x in m["at"]]);self.assertEqual([tuple(round(v,5) for v in x) for x in p.uv],[tuple(round(v,5) for v in x) for x in m["uv"]]);self.assertLess(max(abs(a-c) for x,y in zip(p.normals,m["normals"]) for a,c in zip(x,y)),1e-5)
                        if p.skin:
                            k=s.skeletons[p.mesh].names
                            for x,y,z in zip(p.joints,p.weights,m["held"]):self.assertTrue(all(abs(w-z.get(k[p.bones[j]],0))<5e-3 for j,w in zip(x,y) if w))
                        size=p.s.get("m_indexData.m_maximumIndex");self.assertEqual(size,p.count-1)
                    self.assertEqual({x["state"] for x in phyre_mesh.from_glb(new,phyre_mesh.to_glb(new)[0])[1]},{"the same"})
                    # What nobody touched keeps its numbers, and a smaller shape stays at its old place.
                    only,_=phyre_mesh.from_glb(b,remade(g,{"Board#0":cornered}));self.assertEqual(len(only),len(b));p,q=(phyre_mesh.Model(x).parts[1] for x in (b,only));self.assertEqual((p.at,p.uv,p.weights,p.faces),(q.at,q.uv,q.weights,q.faces))
    def test_directions_of_a_new_geometry_point_as_the_old_ones(self):
        for lines in (1,-1):
            b=model(lines=lines);was=phyre_mesh.Model(b).parts[1];new,_=phyre_mesh.from_glb(b,remade(phyre_mesh.to_glb(b)[0],{"Pole#1":taller}));now=phyre_mesh.Model(new).parts[1];self.assertEqual(now.count,16)
            for k in ("tangent","bi"):
                for i,(x,y) in enumerate(zip(was._rows(k),now._rows(k))):self.assertGreater(sum(p*q for p,q in zip(x[:3],y[:3])),.9,(k,i));self.assertEqual(x[3:],y[3:])
    def test_other_keys_go_back(self):
        turn=lambda d:(0,0,math.sin(math.radians(d)/2),math.cos(math.radians(d)/2));new_keys=[(0,0),(.25,30),(.5,-10),(.8,35),(1.0,5),(1.7,-40),(2.0,0)]
        for ways in WAYS:
            with self.subTest(ways=ways):
                b=model(ways=ways);g=phyre_mesh.to_glb(b)[0];new,said=phyre_mesh.from_glb(b,remade(g,curves={("Upper","rotation"):(False,[(t,turn(d)) for t,d in new_keys])}));self.assertEqual(said[-1]["changed"],[{"bone":"Upper","what":"turning","other_keys":True}]);f=phyre.File(new);self.assertEqual(bytes(f),new);a,c=(phyre_mesh.clips(phyre.File(x))[0].tracks for x in (b,new))
                self.assertEqual([round(t,5) for t,_ in c[0].keys],[t for t,_ in new_keys]);self.assertEqual([round(math.degrees(2*math.asin(v[2])),3) for _,v in c[0].keys],[d for _,d in new_keys]);self.assertEqual([x.keys for x in a[1:]],[x.keys for x in c[1:]]);self.assertEqual({x["state"] for x in phyre_mesh.from_glb(new,phyre_mesh.to_glb(new)[0])[1]},{"the same"})
                # Fewer keys stay at the old place, and a second change goes to the file of the first.
                less,_=phyre_mesh.from_glb(new,remade(phyre_mesh.to_glb(new)[0],curves={("Upper","rotation"):(False,[(0,turn(0)),(1.2,turn(50)),(2,turn(0))])}));t=phyre_mesh.clips(phyre.File(less))[0].tracks;self.assertEqual([round(x,5) for x,_ in t[0].keys],[0,1.2,2]);self.assertEqual(len(less),len(new))
    def test_curves_that_share_their_moments(self):
        c=Cluster();movement(c);r=c.rows["PAnimationChannel"];r[2][0]["m_keyType"]=("user","PAnimationKeyDataType","Scale");r[2][0]["m_valueKeys"]=("list","f",[1,1,1,3,1,1]);r[2][0]["m_interp"]=0;b=c.make();g=phyre_mesh.to_glb(b)[0]
        new,_=phyre_mesh.from_glb(b,remade(g,curves={("Board","translation"):(True,[(0,(2,0,0)),(1,(5,0,0)),(2,(3,0,0))])}));t={(x.name,x.kind):x.keys for x in phyre_mesh.clips(phyre.File(new))[0].tracks};self.assertEqual(t["Board","at"],[(0,(2,0,0)),(1,(5,0,0)),(2,(3,0,0))]);self.assertEqual(t["Board","scale"],[(0,(1,1,1)),(1,(2,1,1)),(2,(3,1,1))])
    def test_what_is_refused(self):
        b=model();g=phyre_mesh.to_glb(b)[0]
        def still(name,what,rows):
            if name=="Pole" and what=="scale":return [[1,1,1],[3,1,1]]
        for how,why in ((still,"stood still"),):
            with self.assertRaisesRegex(ValueError,why):phyre_mesh.from_glb(b,edit(g,how))
        turn=lambda *t:(False,[(x,(0,0,math.sin(.3*i),math.cos(.3*i))) for i,x in enumerate(t)])
        for curves,why in (({("Board","translation"):(True,[(0,(2,0,0)),(1,(5,0,0)),(2,(3,0,0))])},"not read here"),({("Upper","rotation"):turn(0,1,3)},"ends later"),({("Upper","rotation"):(True,turn(0,.7,2)[1])},"glides in this file")):
            with self.assertRaisesRegex(ValueError,why):phyre_mesh.from_glb(b,remade(g,curves=curves))
        def bare(m):cornered(m);m["normals"]=[]
        with self.assertRaisesRegex(ValueError,"no normals"):phyre_mesh.from_glb(b,remade(g,{"Board#0":bare}))
        none=gltf.Glb({});none.d["nodes"].append({"name":"x","mesh":none.mesh("x",at=[(0,0,0),(1,0,0),(0,1,0)],faces=[(0,1,2)])})
        with self.assertRaisesRegex(ValueError,"no mesh or movement"):phyre_mesh.from_glb(b,bytes(none))
        with self.assertRaisesRegex(ValueError,"no model or movement"):phyre_mesh.to_glb(texture("DXT1",4,4,1,bytes(8)))
    def test_a_damaged_file_is_said_to_be_one(self):
        good=model(ways=(1,4,2,6,3));end=len(good);step=max(1,end//1500)
        for i in [*range(84,end,step)]:
            bad=good[:i]+bytes([good[i]^255])+good[i+1:]
            try:phyre_mesh.to_glb(bad)
            except ValueError:pass
            assets.one(bad,{})
    def test_a_movement_alone(self):
        c=Cluster();movement(c);b=c.make();g,said=phyre_mesh.to_glb(b);self.assertEqual(said["movements"][0]["curves"],3);self.assertEqual(set(gltf.motions(g)["Wave"]),{"Upper","Board","Pole"});self.assertEqual(assets.one(b,{})["what"],"movement");self.assertEqual(phyre_mesh.from_glb(b,g)[0],b)
class InAPackage(Base):
    def test_from_a_vbf_to_an_editor_and_back(self):
        root="gamedata/ps3data/";b=model();px=some("DXT1",8,8,1);p=self.put(vbf([(root+"chr/own.dae.phyre",b),(root+"own/skin.dds.phyre",texture("DXT1",8,8,1,px)),(root+"own/free.dds.phyre",texture("DXT1",8,8,1,px)),("own/other.txt",b"words")]),"own.vbf")
        l=studies.links(studies.study(p));self.assertEqual(l["used_by"],{root+"own/skin.dds.phyre":[root+"chr/own.dae.phyre"]});self.assertEqual(list(l["elsewhere"]),["own/other.dds.phyre"])
        r=rework.picture(p,root+"chr/own.dae.phyre",self.dir,"glb",authorized=True);self.assertEqual(r["pictures"],1 if pillow() else 0);self.assertIn("own/other.dds",r["textures_missing"]);g=Path(r["path"]).read_bytes()
        def up(name,what,rows):
            if name=="Board#0" and what=="POSITION":rows[2][1]=1.5;return rows
        (self.dir/"new.glb").write_bytes(edit(g,up));out=self.dir/"new.vbf";r=rework.edit(p,out,{root+"chr/own.dae.phyre":self.dir/"new.glb"},authorized=True);self.assertEqual(r["changed"][0]["model"][0],{"shape":"Board#0","state":"changed in place","vertices":4,"moved":1,"note":"The model reaches further now. The box by which the game hides what is out of sight is not changed"})
        self.assertEqual(phyre_mesh.Model(rework._one(out,root+"chr/own.dae.phyre")[2]).parts[0].at[2],(1,1.5,0));self.assertEqual(rework._one(out,"own/other.txt")[2],b"words")
    def test_the_flow_for_graphics_hears_what_the_materials_say(self):
        from reverseforge import graphics
        p=self.put(vbf([("x/chr/own.dae.phyre",model()),("x/own/skin.dds.phyre",texture("DXT1",8,8,1,some("DXT1",8,8,1)))]),"own.vbf");out,read,left=graphics._uses(p,());self.assertEqual((out,read,left),({"x/own/skin.dds.phyre":[{"color"},False]},1,0))
    def test_the_check_on_the_computer_of_the_owner_counts_models(self):
        import importlib.util
        m=importlib.util.spec_from_file_location("local_games",Path(__file__).resolve().parents[1]/"scripts/local-games.py");g=importlib.util.module_from_spec(m);m.loader.exec_module(g);r=g.phyres([(self.put(vbf([("a/secret.dae.phyre",model())]),"own.vbf"),"VBF")])
        self.assertEqual(dict(r["models"]),{"files":1,"parts":2,"parts_with_bones":1,"parts_not_read":0,"movements":1,"curves":3,"other_curves":1,"came_back_the_same":1});self.assertEqual(dict(r["samplers"]),{"DiffuseMapSampler":2});self.assertEqual(r["streams"]["SkinIndices 19"],1);self.assertFalse(r["not_read"])
        for name in ("secret","skin","Board","Upper","Wave"):self.assertNotIn(name,str(r))
if __name__=="__main__":unittest.main()
