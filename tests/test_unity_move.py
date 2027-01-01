"""Movements of Unity. The clips are written here, with the three kinds of curves that a built clip has. UnityPy is only needed for the ones in a bundle."""
import copy,math,struct,unittest,zlib
from reverseforge import gltf,nifmove,unity_move
from reverseforge.unity_move import FIRST

mark=lambda p:zlib.crc32(p.encode())
def stream(curves):
    rows={}
    for i,c in enumerate(curves):
        for t,p in c:rows.setdefault(t,[]).append((i,p))
    b=b"".join(struct.pack("<fI",t,len(rows[t]))+b"".join(struct.pack("<I4f",i,*p) for i,p in rows[t]) for t in sorted(rows))+struct.pack("<fI",math.inf,0);return list(struct.unpack(f"<{len(b)//4}I",b))
def clip(curves,dense,still,binds,*,stop=1.0,rate=30.0,**more):
    """binds: [(path, attribute, kind of object, custom type)]"""
    n=len(dense[0]) if dense else 0;k=len(curves)+len(dense)+len(still)
    return {"m_Name":"walk","m_Legacy":False,"m_SampleRate":rate,"m_MuscleClipSize":4000,"m_MuscleClip":{"m_Clip":{"data":{"m_StreamedClip":{"data":stream(curves),"curveCount":len(curves)},"m_DenseClip":{"m_FrameCount":n,"m_CurveCount":len(dense),"m_SampleRate":rate,"m_BeginTime":0.0,"m_SampleArray":[c[j] for j in range(n) for c in dense]},"m_ConstantClip":{"data":list(still)}}},"m_StartTime":0.0,"m_StopTime":stop,"m_ValueArrayDelta":[{"m_Start":0.0,"m_Stop":0.0} for _ in range(k)]},
        "m_ClipBindingConstant":{"genericBindings":[{"path":mark(p),"attribute":a,"typeID":kind,"customType":c,"isPPtrCurve":0,"script":{"m_FileID":0,"m_PathID":0}} for p,a,kind,c in binds],"pptrCurveMapping":[]},**more}
def own():
    """box goes from x 0 to 2 in a curve and its y jumps at .5; box/lid goes round twice in degrees; box/foot has a place for every picture; box/hand stands still; and a light is switched."""
    flat=lambda v:[(FIRST,(0,0,0,v)),(0.0,(0,0,0,v))];x=[(FIRST,(0,0,0,0)),(0.0,(-4.0,6.0,0,0)),(1.0,(0,0,0,2))];y=[(FIRST,(0,0,0,1)),(0.5,(0,0,0,3))];turn=[(FIRST,(0,0,0,0)),(0.0,(0,0,720.0,0)),(1.0,(0,0,0,720))]
    return clip([x,y,flat(5),flat(0),turn,flat(0),[(FIRST,(0,0,0,1)),(.5,(0,0,0,0))]],[[i/32 for i in range(31)],[0.0]*31,[0.0]*31],[7.0,8.0,9.0,1.0,1.0,1.0],[("box",1,4,0),("box/lid",4,4,4),("lamp",5,1,0),("box/foot",1,4,0),("box/hand",1,4,0),("box/hand",3,4,0)])
def world():
    """The object that plays the clip, with box (lid, foot, hand) and a second lid beside it."""
    ref=lambda i:{"m_FileID":0,"m_PathID":i};v=lambda *a:dict(zip("xyzw",a));out={};tree={1:("player",0,(2,6)),2:("box",1,(3,4,5)),3:("lid",2,()),4:("foot",2,()),5:("hand",2,()),6:("lid",1,())}
    for i,(name,up,kids) in tree.items():out[i]=("Transform",{"m_GameObject":ref(100+i),"m_Father":ref(up),"m_Children":[ref(c) for c in kids],"m_LocalPosition":v(float(i),0.,0.),"m_LocalRotation":v(0.,0.,0.,1.),"m_LocalScale":v(1.,1.,1.)});out[100+i]=("GameObject",{"m_Name":name})
    out[50]=("Animator",{"m_GameObject":ref(101)});return out
def made():c=unity_move.Clip(own());p=unity_move.below(world(),c);g,d=unity_move.glb(c,"walk",p);return c,p,g,d
def moved(g,change):
    """The .glb as an editor would write it again. change: {(name of the object, at, turn or scale): a function of (second, value)}"""
    come=gltf.motions(g)["walk"];out=gltf.Glb({});tracks=[]
    for i,(name,x) in enumerate(come.items()):
        out.d["nodes"].append({"name":name})
        for k,(step,keys) in x["lines"].items():f=change.get((name.split("#")[0],k),lambda t,v:v);tracks.append((i,unity_move.WAY[k],step,[t for t,_ in keys],[f(t,v) for t,v in keys]))
    out.motion("walk",tracks);return bytes(out)
class Move(unittest.TestCase):
    def test_what_is_in_it(self):
        c,p,g,d=made();self.assertEqual((d["objects"],d["curves"],d["seconds"],d["also_changes"]),(4,16,1.0,{"switches":1}));self.assertNotIn("not_found_in_the_bundle",d);self.assertEqual(c.words(),own()["m_MuscleClip"]["m_Clip"]["data"]["m_StreamedClip"]["data"])
        m=gltf.motions(g)["walk"];lid=next(k for k in m if k.startswith("lid#"));self.assertEqual(set(m),{"box","foot","hand",lid});self.assertEqual((m["box"]["parent"],m[lid]["parent"]),("player","box"))
        at=m["box"]["lines"]["at"];v=nifmove.value(at,.5,False);self.assertAlmostEqual(v[0],-1.0,4);self.assertEqual((nifmove.value(at,.49,False)[1],v[1]),(1.0,3.0));self.assertAlmostEqual(nifmove.value(at,.2,False)[0],-(-4*.2**3+6*.2**2),4);self.assertEqual(m["hand"]["lines"]["at"][1],[(0.0,(-7.0,8.0,9.0))])
        # Twice round is not lost between two keys.
        t=m[lid]["lines"]["turn"];self.assertLess(max(nifmove._angle(a,b) for (_,a),(_,b) in zip(t[1],t[1][1:])),45);self.assertLess(nifmove._angle(nifmove.value(t,.125,True),nifmove._about(1,-math.pi/2)),.1)
    def test_untouched_it_stays(self):
        c,p,g,_=made();self.assertEqual(unity_move.back(c,p,g)[0],False);self.assertEqual(c.tree,own());self.assertEqual(unity_move.back(c,p,moved(g,{}))[1],{"state":"the same","objects":4})
    def test_only_the_changed_curves_are_written(self):
        c,p,g,_=made();yes,said=unity_move.back(c,p,moved(g,{("box","at"):lambda t,v:(v[0],v[1]+2*t,v[2])}));self.assertEqual((yes,said["changed_lists"],said["changed"][0]["object"]),(True,1,"box"));z=unity_move.Clip(c.tree);old=unity_move.Clip(own())
        self.assertEqual([i for i in range(16) if z.curves[i]!=old.curves[i]],[1]);self.assertAlmostEqual(z.value(1,1.0),5.0,4);self.assertAlmostEqual(z.value(1,.25),1.5,4);self.assertAlmostEqual(z.value(1,.75),4.5,4);self.assertGreaterEqual(c.tree["m_MuscleClipSize"],4000)
        a=c.tree["m_MuscleClip"]["m_ValueArrayDelta"][1];self.assertAlmostEqual(a["m_Start"],1,4);self.assertAlmostEqual(a["m_Stop"],5,4)
    def test_degrees_keep_going_round(self):
        c,p,g,_=made();q=nifmove._about(0,math.radians(10));unity_move.back(c,p,moved(g,{("lid","turn"):lambda t,v:nifmove._mul(v,q)}));z=unity_move.Clip(c.tree);self.assertAlmostEqual(z.value(4,1.0),720,2);self.assertAlmostEqual(z.value(3,.3),10,2);self.assertAlmostEqual(z.value(5,.6),0,2)
    def test_an_object_without_size_has_no_turning(self):
        """It is nothing until .5. Whatever turning an editor writes there says nothing, and a real one later counts."""
        flat=lambda v:[(FIRST,(0,0,0,v))];size=[(FIRST,(0,0,0,0)),(.5,(0,0,0,1))];t=clip([flat(0),flat(0),[(FIRST,(0,0,0,0)),(0.0,(0,0,90.0,0)),(1.0,(0,0,0,90))],size,size,size],[],[],[("box",4,4,4),("box",3,4,0)])
        for after,yes in (((0.,0.,0.,1.),False),(None,True)):
            c=unity_move.Clip(copy.deepcopy(t));g,_=unity_move.glb(c,"walk",{});name=next(iter(gltf.motions(g)["walk"]));G=gltf.Glb({});G.d["nodes"].append({"name":name})
            lines=gltf.motions(g)["walk"][name]["lines"];G.motion("walk",[(0,unity_move.WAY[k],False,[a for a,_ in keys],[((0.,0.,0.,1.) if a<.498 or yes and k=="turn" else v) if k=="turn" else v for a,v in keys]) for k,(_,keys) in lines.items()]);self.assertEqual(unity_move.back(c,{},bytes(G))[0],yes)
    def test_below_an_object_without_size_nothing_has_a_place(self):
        """The lid hangs on the box. While the box is nothing, an editor gives the lid any place and turning."""
        flat=lambda v:[(FIRST,(0,0,0,v))];size=[(FIRST,(0,0,0,0)),(.5,(0,0,0,1))];t=clip([flat(1),flat(2),[(FIRST,(0,0,0,3)),(0.0,(1.0,0,0,3)),(1.0,(0,0,0,4))],size,size,size],[],[],[("box/lid",1,4,0),("box",3,4,0)])
        for limit,yes in ((.498,False),(.8,True)):
            c=unity_move.Clip(copy.deepcopy(t));p=unity_move.below(world(),c);g,_=unity_move.glb(c,"walk",p);self.assertEqual(unity_move.back(c,p,moved(g,{("lid","at"):lambda t,v:(0.,0.,0.) if t<limit else v}))[0],yes)
    def test_a_jump_stays_a_jump(self):
        """An editor gives one value for each thirtieth of a second. y goes from 1 to 3 at .5, and not on the way from the picture before."""
        c,p,g,_=made();line=gltf.motions(g)["walk"]["box"]["lines"]["at"];G=gltf.Glb({});G.d["nodes"].append({"name":"box"});when=[i/30 for i in range(31)];G.motion("walk",[(0,"translation",False,when,[(v[0],v[1]+1,v[2]) for v in (nifmove.value(line,t,False) for t in when)])])
        self.assertTrue(unity_move.back(c,p,bytes(G))[0]);z=unity_move.Clip(c.tree)
        for t,y in ((.48,2),(.498,2),(.5,4),(.6,4)):self.assertAlmostEqual(z.value(1,t),y,3,msg=t)
    def test_curves_behind_the_stream_move_into_it(self):
        """What a curve moves is told by its number alone, so none may change its number."""
        old=unity_move.Clip(own())
        for name,i,streamed,dense,still in (("foot",8,9,1,6),("hand",11,12,0,4)):
            c,p,g,_=made();unity_move.back(c,p,moved(g,{(name,"at"):lambda t,v:(v[0],v[1]+1,v[2])}));z=unity_move.Clip(c.tree);self.assertEqual((z.streamed,z.dense["m_CurveCount"],len(z.still),len(z.curves)),(streamed,dense,still,16))
            for j in range(16):
                for t in (0.0,.2,.49,.5,.77,1.0):self.assertAlmostEqual(z.value(j,t),old.value(j,t)+(j==i),4,msg=f"{name} {j} {t}")
    def test_what_is_refused(self):
        c,p,g,_=made()
        for change,why in (({**own(),"m_Legacy":True},"legacy"),(clip([],[],[1.0],[("a",1,4,0)]),"more, or fewer"),(clip([[(FIRST,(0,0,0,math.nan))]],[],[],[("a",5,1,0)]),"damaged"),({},"damaged")):
            with self.assertRaisesRegex(ValueError,why):unity_move.Clip(change)
        t=own();t["m_MuscleClip"]["m_Clip"]["data"]["m_StreamedClip"]["data"].pop()
        with self.assertRaisesRegex(ValueError,"damaged"):unity_move.Clip(t)
        s=clip([],[],[1.0],[("a",5,1,0)])
        with self.assertRaisesRegex(ValueError,"only switches"):unity_move.glb(unity_move.Clip(s),"x",{})
        long=gltf.Glb({});long.d["nodes"].append({"name":"box"});long.motion("walk",[(0,"translation",False,[0.0,3.0],[(0,0,0),(1,0,0)])])
        with self.assertRaisesRegex(ValueError,"longer"):unity_move.back(c,p,bytes(long))
        long.d["nodes"][0]["name"]="other"
        with self.assertRaisesRegex(ValueError,"has the name"):unity_move.back(c,p,bytes(long))
    def test_without_its_objects(self):
        c=unity_move.Clip(own());self.assertEqual(unity_move.below({},c),{});g,d=unity_move.glb(c,"walk",{});self.assertEqual(d["not_found_in_the_bundle"],4);self.assertEqual(unity_move.back(c,{},g)[0],False)
    def test_angles_near_the_pole(self):
        for e in ((90,10,0),(89.99,10,0),(-90,10,5),(270,40,0),(89.6,0,-20),(450,-30,0),(12,200,-170)):
            q=unity_move._turned(e);d=unity_move._degrees(q,e);self.assertLess(nifmove._angle(q,unity_move._turned(d)),.01,e);self.assertLess(max(abs(a-b) for a,b in zip(d,e)),.05,e)
if __name__=="__main__":unittest.main()
