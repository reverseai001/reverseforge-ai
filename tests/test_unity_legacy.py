"""Movements of Unity in the old form. The clips are written here, field by field as Unity names them."""
import copy,math,random,unittest
from reverseforge import gltf,nifmove,unity_legacy,unity_move
from tests.test_unity_move import moved,world
V=lambda *a:dict(zip("xyzw",a))
def key(t,v,into=None,out=None,mode=0,w=(1/3,1/3)):
    zero=[0.0]*len(v);some=lambda x:V(*([x]*len(v)));return {"time":t,"value":V(*v),"inSlope":V(*(into or zero)),"outSlope":V(*(out or into or zero)),"weightedMode":mode,"inWeight":some(w[0]),"outWeight":some(w[1])}
def curve(path,keys):return {"curve":{"m_Curve":keys,"m_PreInfinity":2,"m_PostInfinity":2,"m_RotationOrder":4},"path":path}
def packed(path,keys):
    """keys: [(hundredths of a second, turning)], with slopes of nothing."""
    bits=at=0
    for i,(_,q) in enumerate(keys):
        gone=max(range(4),key=lambda j:abs(q[j]));x=gone|(4 if q[gone]<0 else 0);s=3
        for j in range(4):
            if j!=gone:k=9 if (gone+1)%4==j else 10;x|=round((q[j]+1)*((1<<k)-1)/2)<<s;s+=k
        bits|=x<<32*i
    times=0
    for i,(t,_) in enumerate(keys):times|=(t-at)<<7*i;at=t
    n=len(keys);return {"m_Path":path,"m_Times":{"m_NumItems":n,"m_Data":list(times.to_bytes((7*n+7)//8,"little")),"m_BitSize":7},"m_Values":{"m_NumItems":n,"m_Data":list(bits.to_bytes(4*n,"little"))},"m_Slopes":{"m_NumItems":8*n,"m_Range":0.0,"m_Start":0.0,"m_Data":[],"m_BitSize":0},"m_PreInfinity":2,"m_PostInfinity":2}
def own(**more):
    """box goes along x in a bow, and its y waits at 1 and jumps to 3; the lid turns in degrees; the hand turns in four numbers; the foot grows; a light is switched."""
    inf=math.inf;h=math.sqrt(.5)
    return {"m_Name":"old","m_Legacy":True,"m_Compressed":False,"m_SampleRate":30.0,"m_CompressedRotationCurves":[],"m_RotationCurves":[curve("box/hand",[key(0.0,(0.,0.,0.,1.)),key(1.0,(0.,0.,h,h))])],"m_EulerCurves":[curve("box/lid",[key(0.0,(0.,0.,0.),(0.,90.,0.)),key(1.0,(0.,90.,0.),(0.,90.,0.))])],
        "m_PositionCurves":[curve("box",[key(0.0,(0.,1.,0.),(0.,inf,0.)),key(.5,(2.,3.,0.),(4.,inf,0.),(-2.,0.,0.)),key(1.0,(1.,3.,0.),(0.,0.,0.))])],"m_ScaleCurves":[curve("box/foot",[key(0.0,(1.,1.,1.)),key(1.0,(2.,2.,2.))])],
        "m_FloatCurves":[{"curve":{"m_Curve":[{"time":0.0,"value":1.0,"inSlope":0.0,"outSlope":0.0}],"m_PreInfinity":2,"m_PostInfinity":2,"m_RotationOrder":4},"attribute":"m_Enabled","path":"lamp","classID":1}],"m_PPtrCurves":[],"m_MuscleClipSize":0,**more}
def made(t=None):c=unity_move.read(t or own());p=unity_move.below(world(),c);g,d=unity_move.glb(c,"walk",p);return c,p,g,d
class Legacy(unittest.TestCase):
    def test_what_is_in_it(self):
        c,p,g,d=made();self.assertIsInstance(c,unity_legacy.Clip);self.assertEqual((d["form"],d["objects"],d["seconds"],d["also_changes"]),("old (legacy)",4,1.0,{"switches":1}));self.assertNotIn("not_found_in_the_bundle",d)
        for t in (0,.1,.3,.49):u=t/.5;self.assertAlmostEqual(c.value(7,t),2*(3*u*u-2*u**3)+.5*4*(u**3-u*u),5)  # the bow between two keys
        self.assertEqual((c.value(8,.49),c.value(8,.5)),(1,3));m=gltf.motions(g)["walk"];self.assertAlmostEqual(nifmove.value(m["box"]["lines"]["at"],.5,False)[0],-2,5);self.assertEqual(nifmove.value(m["box"]["lines"]["at"],.49,False)[1],1)
        lid=next(k for k in m if k.startswith("lid#"));self.assertLess(nifmove._angle(nifmove.value(m[lid]["lines"]["turn"],.5,True),nifmove._about(1,-math.pi/4)),.1)
    def test_untouched_it_stays(self):
        c,p,g,_=made();self.assertFalse(unity_move.back(c,p,g)[0]);self.assertEqual(c.tree,own());self.assertEqual(unity_move.back(c,p,moved(g,{}))[1]["state"],"the same")
    def test_what_changed_is_written_and_nothing_else(self):
        c,p,g,_=made();yes,said=unity_move.back(c,p,moved(g,{("box","at"):lambda t,v:(v[0],v[1],v[2]+t)}));self.assertEqual((yes,said["changed_lists"]),(True,1));was=own()
        for k in was:
            if k!="m_PositionCurves":self.assertEqual(c.tree[k],was[k])
        z=unity_move.read(c.tree);old=unity_move.read(was)
        for t in (0,.05,.21,.499,.5,.73,1.0):
            for i,more in ((7,0),(8,0),(9,t)):self.assertAlmostEqual(z.value(i,t),old.value(i,t)+more,4,msg=(i,t))  # the bow and the jump of the axes beside it are still there
        self.assertEqual(c.tree["m_PositionCurves"][0]["curve"]["m_Curve"][0]["outSlope"]["y"],math.inf)
    def test_turnings_in_degrees_and_in_four_numbers(self):
        q=nifmove._about(0,math.radians(10));c,p,g,_=made();unity_move.back(c,p,moved(g,{("lid","turn"):lambda t,v:nifmove._mul(v,q),("hand","turn"):lambda t,v:nifmove._mul(v,q)}));z=unity_move.read(c.tree);self.assertEqual(len(c.tree["m_EulerCurves"][0]["curve"]["m_Curve"][0]["value"]),3)
        g2,_=unity_move.glb(z,"walk",p);a,b=(gltf.motions(x)["walk"] for x in (g,g2))
        for n in a:
            if n.startswith(("lid","hand")):
                for t in (0,.3,.8,1):self.assertLess(nifmove._angle(nifmove.value(b[n]["lines"]["turn"],t,True),nifmove._mul(nifmove.value(a[n]["lines"]["turn"],t,True),q)),.1)
    def test_packed_turnings(self):
        r=random.Random(3);rows=[(0,(0.,0.,0.,1.))]
        for t in (25,60,100):v=[r.gauss(0,1) for _ in range(4)];n=math.sqrt(sum(x*x for x in v));rows.append((t,tuple(x/n for x in v)))
        t=own(m_Compressed=True,m_CompressedRotationCurves=[packed("box/hand",rows)],m_RotationCurves=[]);c,p,g,_=made(t)
        for (a,q) in rows:i=next(m[2] for m in c.moves if m[4] is False and m[1]=="turn");self.assertLess(nifmove._angle([c.value(i+j,a/100) for j in range(4)],q),.3)
        self.assertFalse(unity_move.back(c,p,g)[0]);self.assertEqual(c.tree,own(m_Compressed=True,m_CompressedRotationCurves=[packed("box/hand",rows)],m_RotationCurves=[]))
        q=nifmove._about(0,math.radians(20));unity_move.back(c,p,moved(g,{("hand","turn"):lambda t,v:nifmove._mul(v,q)}));self.assertEqual((c.tree["m_CompressedRotationCurves"],c.tree["m_RotationCurves"][0]["path"]),([],"box/hand"))
        a,b=(gltf.motions(x)["walk"]["hand"]["lines"]["turn"] for x in (g,unity_move.glb(unity_move.read(c.tree),"walk",p)[0]))
        for t in (0,.25,.4,1):self.assertLess(nifmove._angle(nifmove.value(b,t,True),nifmove._mul(nifmove.value(a,t,True),q)),.5)
    def test_keys_with_weights(self):
        """Weights of a third are no weights. Others bend the time too: with both points near the ends the curve is steep in the middle."""
        plain=unity_legacy.pieces([(0,0,0,1,None,None),(1,1,1,0,None,None)],1/60);same=unity_legacy.pieces([(0,0,0,1,None,1/3),(1,1,1,0,1/3,None)],1/60);c=unity_legacy.Clip.__new__(unity_legacy.Clip);c.curves=[plain,same,unity_legacy.pieces([(0,0,0,0,None,.9),(1,1,0,0,.9,None)],1/60)];c.streamed=3
        for t in (0,.1,.35,.5,.8,1):self.assertAlmostEqual(c.value(0,t),c.value(1,t),3)
        self.assertAlmostEqual(c.value(2,.5),.5,3);self.assertLess(c.value(2,.3),.06);self.assertGreater(c.value(2,.7),.94)
    def test_objects_that_are_elsewhere_keep_the_name_of_their_path(self):
        c=unity_move.read(own());_,d=unity_move.glb(c,"walk",{});self.assertEqual(d["not_found_in_the_bundle"],4);self.assertIn("box",gltf.motions(_)["walk"])
    def test_damaged(self):
        for how in (lambda t:t["m_PositionCurves"][0]["curve"]["m_Curve"].reverse(),lambda t:t["m_PositionCurves"][0]["curve"]["m_Curve"][0]["value"].update(x=math.nan),lambda t:t["m_ScaleCurves"][0]["curve"]["m_Curve"][0].pop("value"),lambda t:t.update(m_SampleRate=0),lambda t:t["m_CompressedRotationCurves"].append({**packed("a",[(0,(0,0,0,1))]),"m_Times":{"m_NumItems":9**9,"m_Data":[],"m_BitSize":7}})):
            t=own();how(t)
            with self.assertRaisesRegex(ValueError,"damaged"):unity_move.read(t)
