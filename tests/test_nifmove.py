"""Animations inside models: a door of our own that opens and closes, in every form that the keys may have, to an editor and back."""
import json,math,struct,unittest
from reverseforge import gltf,nif,nifmove
from tests.test_nif import model,node,placed,plain,shape

NO=-3.4028234663852886e38
f=lambda *v:struct.pack(f"<{len(v)}f",*v)
def controller(target,interp,next=-1,stop=1.0):return struct.pack("<iH4fii",next,76,1,0,0,stop,target,interp)
def interpolator(data=-1,at=(NO,)*3,turn=(NO,)*4,scale=NO):return f(*at,*turn,scale)+struct.pack("<i",data)
def group(keys,form=1):return struct.pack("<I",len(keys))+(struct.pack("<I",form)+b"".join(f(t,*sum(map(tuple,v),())) for t,*v in keys) if keys else b"")
def data(turn=(),at=(),scale=(),forms=(1,1,1),xyz=None):
    return (struct.pack("<II",1,4)+b"".join(group([(t,(v,)) for t,v in k]) for k in xyz) if xyz else group(turn,forms[0]))+group(at,forms[1])+group(scale,forms[2])
def sequence(name,blocks,manager,stop=1.0,keys=-1,cycle=2):
    return struct.pack("<iII",name,len(blocks),1)+b"".join(struct.pack("<iiB5i",i,c,30,who,-1,kind,-1,-1) for who,i,c,kind in blocks)+struct.pack("<fiIfffii",1,keys,cycle,1,0,stop,manager,0)+struct.pack("<H",0)
half=math.sqrt(.5)
OPEN=data(xyz=([],[],[(0,0.0),(1,math.pi/2)]),at=[(0,(0,0,0),(0,0,0),(0,0,0)),(1,(0,0,8),(0,0,0),(0,0,0))],forms=(1,2,1))
CLOSE=data(turn=[(0,(half,0,0,half)),(1,(1,0,0,0))],scale=[(0,(1,)),(.5,(2,))],forms=(1,1,5))
def door(open=OPEN,close=CLOSE,own=None):
    """0 the frame, 1 the door, 2 its sheet, 3 the manager with 4 Open and 5 Close, 6 and 7 what they lead to, 8 and 9 the keys, 10 the words, 11 a pose of the sheet, 12 a light."""
    root=bytearray(node(0,(1,)));struct.pack_into("<i",root,8,3);kind=[(1,6,-1,5),(2,11,-1,5),(1,12,-1,6)]
    b=[("BSFadeNode",bytes(root)),("NiNode",node(1,(2,))),("BSTriShape",shape(2)),("NiControllerManager",struct.pack("<iH4fi",-1,76,1,0,0,1,0)+struct.pack("<BI2ii",0,2,4,5,-1)),
        ("NiControllerSequence",sequence(3,kind,3,keys=10)),("NiControllerSequence",sequence(4,[(1,7,-1,5)],3)),("NiTransformInterpolator",interpolator(8)),("NiTransformInterpolator",interpolator(9)),("NiTransformData",open),("NiTransformData",close),
        ("NiTextKeyExtraData",struct.pack("<iIfifi",-1,2,0,7,1,8)),("NiTransformInterpolator",interpolator(at=(1,2,3))),("NiFloatInterpolator",struct.pack("<fi",0,-1))]
    return model(b,[b"Frame",b"Door",b"Sheet",b"Open",b"Close",b"NiTransformController",b"NiFloatController",b"start",b"end"])
def editor(b,change=lambda name,node,path,t,v:v,rate=24,names=lambda x:x,longer=1,pose=None):
    """What an editor does: it writes one value for each of its pictures, and numbers the names that it has twice. With pose, what moves stands in the .glb as it does at that moment, as Blender writes it."""
    n,=struct.unpack_from("<I",b,12);d=json.loads(b[20:20+n]);old=gltf.motions(b);g=gltf.Glb({});g.d.update({k:v for k,v in d.items() if k not in ("animations","asset")});g.b=bytearray(b[28+n:]);at={x["name"]:i for i,x in enumerate(d["nodes"])}
    for name,nodes in old.items():
        rows=[]
        for who,x in nodes.items():
            for k,line in x["lines"].items():
                end=line[1][-1][0]*longer;times=[i/rate for i in range(math.ceil(end*rate-1e-6)+1)];path={"at":"translation","turn":"rotation","scale":"scale"}[k];rows.append((at[who],path,False,times,[change(name,who,path,t,nifmove.value(line,t/longer,k=="turn")) for t in times]))
        g.motion(names(name),rows)
    for name,nodes in old.items() if pose is not None else ():
        for who,x in nodes.items():
            i=g.d["nodes"][at[who]];t,q,z=gltf.placed(i);i.pop("matrix",None);i.update({"translation":t,"rotation":q,"scale":z})
            for k,line in x["lines"].items():i[{"at":"translation","turn":"rotation","scale":"scale"}[k]]=list(nifmove.value(line,pose,k=="turn"))
    for i in g.d["nodes"]:i["name"]=names(i["name"]) if i["name"]!="Z up" else i["name"]
    return bytes(g)
class Moves(unittest.TestCase):
    def test_what_moves_and_what_is_only_named(self):
        g,d=nif.to_glb(door());a,b=d["movements"];self.assertEqual((a["name"],a["nodes"],a["stop"],a["cycle"],a["events"]),("Open",2,1.0,"stop",[(0.0,"start"),(1.0,"end")]));self.assertEqual((b["name"],b["nodes"]),("Close",1));self.assertEqual(d["moves_but_not_read"],{"NiFloatController":1})
        m=gltf.motions(g);at=lambda name,who,k,t:nifmove.value(m[name][who]["lines"][k],t,k=="turn")
        for t,z in ((0,0),(.25,1.25),(.5,4),(1,8)):self.assertAlmostEqual(at("Open","Door","at",t)[2],z,1)  # flat at both ends
        for t in (0,.3,.5,1):self.assertLess(nifmove._angle(at("Open","Door","turn",t),nifmove._about(2,t*math.pi/2)),.01);self.assertLess(nifmove._angle(at("Close","Door","turn",t),nifmove._about(2,(1-t)*math.pi/2)),.01)
        self.assertEqual((at("Close","Door","scale",.4)[0],at("Close","Door","scale",.5)[0]),(1,2));self.assertEqual(at("Open","Sheet#2","at",.5),(1,2,3))
    def test_nothing_done_is_nothing_changed(self):
        b=door();g=nif.to_glb(b)[0]
        for new in (g,editor(g),editor(g,rate=30),editor(g,names=lambda x:x+".001")):r,said=nif.from_glb(b,new);self.assertEqual([x["state"] for x in said if "movement" in x],["the same"]*2);self.assertEqual(r,b)
        r,said=nif.from_glb(plain(),nif.to_glb(plain())[0]);self.assertFalse(any("movement" in x for x in said))
    def test_the_picture_that_the_editor_showed_is_no_change(self):
        # Blender writes a node that moves as it stands in the shown picture: turned, elsewhere, or as small as nothing.
        gone=data(at=[(0,(5,0,0)),(1,(0,0,8))],scale=[(0,(0,)),(1,(1,))])
        for b in (door(),door(open=gone,close=gone)):
            g=nif.to_glb(b)[0]
            for t in (0,.4,1):r,said=nif.from_glb(b,editor(g,pose=t));self.assertEqual([x["state"] for x in said],["the same"]*3);self.assertEqual(r,b)
        # What stands still by the animation and was moved by the person is a change.
        n,=struct.unpack_from("<I",g,12);d=json.loads(g[20:20+n]);new=gltf.Glb({});new.d.update({k:v for k,v in d.items() if k!="asset"});new.b=bytearray(g[28+n:]);next(x for x in new.d["nodes"] if x["name"]=="Door")["rotation"]=[0,0,half,half]
        r,said=nif.from_glb(b,bytes(new));self.assertTrue(next(x for x in said if x.get("shape"))["moved_as_a_whole"])
    def test_a_part_of_no_size_has_no_turning_to_lose(self):
        # Where a part shrinks to nothing, Blender writes no turning. That is no wish of the person.
        c=data(turn=[(0,(half,0,0,half)),(1,(1,0,0,0))],scale=[(0,(1,)),(.5,(0,)),(1,(0,))]);b=door(close=c);g=nif.to_glb(b)[0];lost=lambda name,who,path,t,v:(0,0,0,1) if (name,path)==("Close","rotation") and t>=.5 else v
        r,said=nif.from_glb(b,editor(g,lost));self.assertEqual(r,b);r,said=nif.from_glb(b,editor(g,lambda *a:nifmove._mul(nifmove._about(0,.5),a[4]) if a[0]=="Close" and a[2]=="rotation" and a[3]<.5 else lost(*a)));q=gltf.motions(nif.to_glb(r)[0])["Close"]["Door"]["lines"]["turn"]
        self.assertLess(nifmove._angle(nifmove.value(q,.3,True),nifmove._mul(nifmove._about(0,.5),nifmove._about(2,.7*math.pi/2))),.1)
    def test_rounding_far_away_or_in_a_tiny_part_is_no_move(self):
        b=model([("NiNode",node(0,(1,))),("NiNode",node(1,(2,),at=(0,16,-187.25))),("BSTriShape",shape(2,scale=.001))],[b"Frame",b"Door",b"Sheet"]);g=nif.to_glb(b)[0];n,=struct.unpack_from("<I",g,12)
        def moved(by):d=json.loads(g[20:20+n]);new=gltf.Glb({});new.d.update({k:v for k,v in d.items() if k!="asset"});new.b=bytearray(g[28+n:]);x=next(x for x in new.d["nodes"] if x["name"]=="Door");x["translation"][1]+=by;return nif.from_glb(b,bytes(new))
        r,said=moved(1e-4);self.assertEqual((r,said[0]["state"]),(b,"the same"));r,said=moved(.01);self.assertTrue(said[0]["moved_as_a_whole"])
    def test_two_nodes_of_one_name_do_not_mix(self):
        b=model([("NiNode",node(0,(1,2))),("NiNode",self._own(1,(),3)),("NiNode",self._own(1,(),4)),("NiTransformController",controller(1,5)),("NiTransformController",controller(2,6)),("NiTransformInterpolator",interpolator(7)),("NiTransformInterpolator",interpolator(8)),*[("NiTransformData",data(at=[(0,(0,0,0)),(1,(0,0,z))])) for z in (1,2)]],[b"Frame",b"Door"])
        g,_=nif.to_glb(b);self.assertEqual(set(gltf.motions(g)[nifmove.ITSELF]),{"Door#1","Door#2"});r,_=nif.from_glb(b,editor(g,lambda name,who,path,t,v:(v[0]+3,*v[1:]) if who=="Door#2" else v));self.assertEqual([i for i,(p,q) in enumerate(zip(nif.Nif(b).blocks,nif.Nif(r).blocks)) if p!=q],[8])
    def test_a_template_that_hangs_on_no_root_can_be_changed(self):
        b=model([("NiNode",node(0)),("NiNode",node(1,(2,))),("BSTriShape",self._own_shape(3)),("NiTransformController",controller(2,4)),("NiTransformInterpolator",interpolator(5)),("NiTransformData",data(at=[(0,(0,0,0)),(1,(0,0,1))]))],[b"Frame",b"Holder",b"Sheet"])
        g,_=nif.to_glb(b);self.assertEqual(nif.from_glb(b,editor(g))[0],b);r,said=nif.from_glb(b,editor(g,lambda name,who,path,t,v:(v[0]+3,*v[1:])));self.assertEqual(next(x for x in said if "movement" in x)["state"],"changed")
    def _own_shape(self,at):b=bytearray(shape(2));struct.pack_into("<i",b,8,at);return bytes(b)
    def test_how_many_frames_each_second_a_movement_needs(self):
        rate=lambda *times:nif.to_glb(door(open=data(at=[(t,(i%2*9,0,0)) for i,t in enumerate(times)])))[1]["movements"][0]
        self.assertEqual([rate(*t)["frames_each_second"] for t in ((0,1),(0,.5,1),(0,1/30,1),(0,1/60,1),(0,1/120,1))],[24,24,30,60,120]);self.assertNotIn("faster_than_any_editor_shows",rate(0,1));self.assertTrue(rate(0,.001,.002)["faster_than_any_editor_shows"])
    def test_a_track_or_a_movement_that_the_model_has_not_is_said(self):
        b=door();g=nif.to_glb(b)[0];n,=struct.unpack_from("<I",g,12);d=json.loads(g[20:20+n]);new=gltf.Glb({});new.d.update({k:v for k,v in d.items() if k!="asset"});new.b=bytearray(g[28+n:]);at=next(i for i,x in enumerate(d["nodes"]) if x["name"]=="Frame")
        i=len(new.d["animations"]);new.motion("x",[(at,"translation",False,[0,1],[(0,0,0),(5,0,0)])]);x=new.d["animations"].pop(i);a=next(a for a in new.d["animations"] if a["name"]=="Open");a["samplers"].append(x["samplers"][0]);a["channels"].append({"sampler":len(a["samplers"])-1,"target":{"node":at,"path":"translation"}});new.motion("Jump",[(at,"translation",False,[0,1],[(0,0,0),(5,0,0)])])
        r,said=nif.from_glb(b,bytes(new));self.assertEqual(r,b);x=next(x for x in said if x.get("movement")=="Open");self.assertEqual((x["state"],x["not_possible"][0]["node"]),("not possible","Frame"));self.assertIn("left out",next(x for x in said if x.get("movement")=="Jump")["state"])
    def test_a_change_touches_only_its_own_list(self):
        b=door();g=nif.to_glb(b)[0];new=editor(g,lambda name,who,path,t,v:(v[0]+5*t,*v[1:]) if (name,who,path)==("Open","Door","translation") else v)
        r,said=nif.from_glb(b,new);x=next(x for x in said if x.get("movement")=="Open");self.assertEqual((x["state"],[(c["node"],c["what"]) for c in x["changed"]]),("changed",[("Door","place")]));old,now=nif.Nif(b),nif.Nif(r);self.assertEqual([i for i,(p,q) in enumerate(zip(old.blocks,now.blocks)) if p!=q],[8])
        self.assertEqual(now.blocks[8][:32],OPEN[:32]);m=gltf.motions(nif.to_glb(r)[0])["Open"]["Door"]["lines"]["at"]
        for t in (0,.25,.5,1):v=nifmove.value(m,t,False);self.assertAlmostEqual(v[0],5*t,2);self.assertAlmostEqual(v[2],8*(3*t*t-2*t**3),1)
        self.assertEqual(nif.from_glb(r,nif.to_glb(r)[0])[0],r)
    def test_turning_poses_and_a_longer_time(self):
        b=door();g=nif.to_glb(b)[0];r,said=nif.from_glb(b,editor(g,lambda name,who,path,t,v:nifmove._mul(nifmove._about(0,.5),v) if path=="rotation" and name=="Close" else (4,5,6) if who=="Sheet#2" else v));now=nif.Nif(r)
        self.assertEqual([i for i,(p,q) in enumerate(zip(nif.Nif(b).blocks,now.blocks)) if p!=q],[9,11]);self.assertEqual(struct.unpack_from("<3f",now.blocks[11]),(4,5,6));q=gltf.motions(nif.to_glb(r)[0])["Close"]["Door"]["lines"]["turn"]
        for t in (0,.5,1):self.assertLess(nifmove._angle(nifmove.value(q,t,True),nifmove._mul(nifmove._about(0,.5),nifmove._about(2,(1-t)*math.pi/2))),.1)
        r,said=nif.from_glb(b,editor(g,longer=2));x=next(x for x in said if x.get("movement")=="Open");self.assertEqual(x["stop"],[1.0,2.0]);self.assertEqual(nif.to_glb(r)[1]["movements"][0]["stop"],2.0)
    def test_what_cannot_go_back_says_why(self):
        b=door();g=nif.to_glb(b)[0]
        n,=struct.unpack_from("<I",g,12);moving=gltf.Glb({});moving.d["nodes"]=json.loads(g[20:20+n])["nodes"];[x.pop("mesh",None) for x in moving.d["nodes"]];moving.motion("Open",[(next(i for i,x in enumerate(moving.d["nodes"]) if x["name"]=="Sheet#2"),"translation",False,[0,1],[(1,2,3),(9,2,3)])])
        # What stood still gets a list of keys of its own, in a part behind all others.
        x=nif.Nif(b);blocks=list(x.blocks);said=nifmove.back(x,blocks,bytes(moving));x.blocks=blocks;r=bytes(x);now=nif.Nif(r);self.assertEqual((said[0]["changed"][0]["node"],now.kinds[11],now.kinds[13:],now.blocks[:11],now.blocks[12]),("Sheet#2","NiTransformInterpolator",["NiTransformData"],nif.Nif(b).blocks[:11],nif.Nif(b).blocks[12]))
        self.assertEqual([round(nifmove.value(gltf.motions(nif.to_glb(r)[0])["Open"]["Sheet#2"]["lines"]["at"],t,False)[0],3) for t in (0,.5,1)],[1,5,9])
        still=lambda name,who,path,t,v:(v[0],v[1],v[2]*2) if path=="scale" else v;x=next(x for x in nif.from_glb(b,editor(g,still))[1] if x.get("movement")=="Close");self.assertIn("one number",x["not_possible"][0]["why"])
        shared=model([("NiNode",self._own(0,(1,2),3)),("NiNode",self._own(1,(),4)),("BSTriShape",shape(2)),("NiTransformController",controller(0,5)),("NiTransformController",controller(1,5)),("NiTransformInterpolator",interpolator(6)),("NiTransformData",data(at=[(0,(0,0,0)),(1,(0,0,1))]))],[b"Frame",b"Door",b"Sheet"])
        g,d=nif.to_glb(shared);self.assertEqual((d["movements"][0]["name"],d["movements"][0]["nodes"]),(nifmove.ITSELF,2))
        with self.assertRaisesRegex(ValueError,"shared"):nif.from_glb(shared,editor(g,lambda name,who,path,t,v:(v[0]+(1 if who=="Door" else 2),*v[1:])))
        r,_=nif.from_glb(shared,editor(g,lambda name,who,path,t,v:(v[0]+1,*v[1:]),longer=3));self.assertEqual([struct.unpack_from("<f",nif.Nif(r).blocks[i],18)[0] for i in (3,4)],[3,3])
    def _own(self,name,children,at):b=bytearray(node(name,children));struct.pack_into("<i",b,8,at);return bytes(b)
    def test_keys_with_tension(self):
        # Without tension, bias and continuity the way through the middle key is the one between its neighbours.
        line=nifmove._line([(0,(0.0,),(0,0,0)),(1,(1.0,),(0,0,0)),(2,(0.0,),(0,0,0))],3);self.assertAlmostEqual(nifmove.value(line,1,False)[0],1);self.assertAlmostEqual(nifmove.value(line,.5,False)[0],nifmove.value(line,1.5,False)[0],5);stiff=nifmove._line([(0,(0.0,),(1,0,0)),(1,(1.0,),(1,0,0))],3);self.assertAlmostEqual(nifmove.value(stiff,.25,False)[0],.15625,3)
    def test_damage_is_a_reason_and_no_crash(self):
        b=door();g=nif.to_glb(b)[0]
        for i in range(60,len(b),7):
            for x in (0,255):
                c=bytearray(b);c[i]=x
                try:nif.from_glb(bytes(c),nif.to_glb(bytes(c))[0])
                except ValueError:pass
        for i in range(12,len(g),11):
            c=bytearray(g);c[i]^=255
            try:nif.from_glb(b,bytes(c))
            except ValueError:pass
if __name__=="__main__":unittest.main()
