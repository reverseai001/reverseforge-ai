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
def editor(b,change=lambda name,node,path,t,v:v,rate=24,names=lambda x:x,longer=1):
    """What an editor does: it writes one value for each of its pictures, and numbers the names that it has twice."""
    n,=struct.unpack_from("<I",b,12);d=json.loads(b[20:20+n]);old=gltf.motions(b);g=gltf.Glb({});g.d.update({k:v for k,v in d.items() if k not in ("animations","asset")});g.b=bytearray(b[28+n:]);at={x["name"]:i for i,x in enumerate(d["nodes"])}
    for name,nodes in old.items():
        rows=[]
        for who,x in nodes.items():
            for k,line in x["lines"].items():
                end=line[1][-1][0]*longer;times=[i/rate for i in range(math.ceil(end*rate-1e-6)+1)];path={"at":"translation","turn":"rotation","scale":"scale"}[k];rows.append((at[who],path,False,times,[change(name,who,path,t,nifmove.value(line,t/longer,k=="turn")) for t in times]))
        g.motion(names(name),rows)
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
        self.assertIn("no list of keys",nifmove.back(nif.Nif(b),list(nif.Nif(b).blocks),bytes(moving))[0]["not_possible"][0]["why"])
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
