"""Movements of REDengine 4 of our own, written by tests/red_files.py without the code that is tested."""
import math,struct,unittest
from pathlib import Path
from reverseforge import assets,gltf,inside,nifmove,redarchive,redmove,rework,specialist
from tests import red_files as R
from tests.test_cr2w import Case
from tests.test_nifmove import editor
from tests.test_packs import rdar
HALF=math.sqrt(.5);ONE=(0.0,0.0,0.0,1.0);PATH="my\\body.rig"
def small(a):
    """A turning about x as the three numbers of 48 bits, worked out by hand: sin and cos of the half, where the number is sin / sqrt(1 + cos)."""
    s,c=math.sin(a/2),math.cos(a/2);return s/math.sqrt(1+abs(c)),int(c<0)
def bits(x):return round((x+1)/2*65535)
def walk(name="walk",seconds=2.0,**more):
    still=[(b,k,0,t,*v) for b in range(3) for k,v in ((0,(0.0,b,0.0)),(1,(0.0,0.0,0.0)),(2,(1.0,1.0,1.0))) if (b,k) not in ((1,1),(2,0)) for t in (0,65535)]
    return {"name":name,"seconds":seconds,"frames":5,"bones":3,"tracks":2,"raw":[(t,2,0,0,float(i),2.0,0.0) for i,t in enumerate((0,32768,65535))],"keys":[(t,1,1,small(a)[1],bits(small(a)[0]),bits(0),bits(0)) for t,a in ((0,0),(16384,1),(65535,3.5))],"still":still,"numbers":[(0,1,.25),(40000,1,.75)],"own":[(0,0,.5)],"flags":["isScaleConstant"],**more}
BODY=[("Root",-1,(0,0,1),ONE,(1,1,1)),("Arm",0,(0,1,0),(HALF,0,0,HALF),(1,1,1)),("Hand",1,(0,2,0),ONE,(1,1,1))]
class Movements(unittest.TestCase):
    def near(self,a,b,far=1e-4):
        self.assertEqual(len(a),len(b))
        for x,y in zip(a,b):self.assertAlmostEqual(x,y,delta=far)
    def test_every_list_is_read_and_goes_back_byte_for_byte(self):
        for together in (False,True):
            b=R.anims([walk(),walk("run",1.0,way="AdditiveFromRefPose")],PATH,together=together);s=redmove.Set(b);self.assertEqual(bytes(s),b);self.assertEqual((s.rig,[c.called for c in s.clips],s.odd),(PATH,["walk","run"],{}))
            l=s.clips[0].lines();self.assertEqual(l[2,"at"],(False,[(0,(0.0,2.0,0.0)),(2*32768/65535,(1.0,2.0,0.0)),(2.0,(2.0,2.0,0.0))]));self.assertEqual(l[0,"scale"],(False,[(0,(1.0,1.0,1.0))]))
            for (t,q),(u,a) in zip(l[1,"turn"][1],((0,0),(.5,1),(2,3.5))):self.near((t,*q),(u,math.sin(a/2),0,0,math.cos(a/2)))
    def test_to_an_editor_and_back(self):
        b=R.anims([walk(),walk("run",1.0)],PATH)
        for rig in (None,R.rig(BODY)):
            g,facts=redmove.to_glb(b,rig);self.assertEqual((facts["skeleton"],facts["has_skeleton"],[m["name"] for m in facts["movements"]]),(PATH,bool(rig),["walk","run"]));out,said=redmove.from_glb(b,g);self.assertEqual(out,b);self.assertEqual([x["state"] for x in said],["the same"]*2)
        self.assertEqual([n for n,_ in gltf.nodes(g)],["Z up","Root#0","Arm#1","Hand#2"]);self.assertEqual(dict(gltf.nodes(g))["Hand#2"],"Arm#1")
        out,said=redmove.from_glb(b,editor(g));self.assertEqual(out,b)
        far=lambda name,who,path,t,v:(v[0],v[1]+5,v[2]) if path=="translation" and who=="Hand#2" and name=="run" else v
        out,said=redmove.from_glb(b,editor(g,far));self.assertEqual([x["state"] for x in said],["the same","changed"]);old,new=redmove.Set(b),redmove.Set(out);self.assertEqual(old.clips[0].bytes(),new.clips[0].bytes())
        for t,w in old.clips[1].lines()[2,"at"][1]:self.near(nifmove.value(new.clips[1].lines()[2,"at"],t,False),(w[0],w[1]+5,w[2]))
        self.assertEqual([x for i,x in enumerate(new.clips[1].lists) if i!=redmove.RAW],[x for i,x in enumerate(old.clips[1].lists) if i!=redmove.RAW])
    def test_what_stood_still_may_move_and_the_other_way_round(self):
        for together in (False,True):
            b=R.anims([walk(),walk("run",1.0)],PATH,together=together);s=redmove.Set(b);c=s.clips[0];c.put({(0,"turn"):[(0,ONE),(2.0,(0,0,1.0,0.0))],(2,"at"):[(0,(9,9,9))],(1,"scale"):[(0,(1,1,1)),(1.0,(2,2,2))],(0,"at"):[(.5,(0,0,0)),(1.0,(0,0,4))]});z=redmove.Set(bytes(s));x=z.clips[0];l=x.lines()
            self.near(l[0,"turn"][1][1][1],(0,0,1,0));self.assertEqual(l[2,"at"],(False,[(0,(9.0,9.0,9.0))]));self.assertEqual([t for t,_ in l[1,"scale"][1]],[0,2*32768/65535,2.0]);self.assertEqual([t for t,_ in l[0,"at"][1]][::3],[0,2.0]);self.assertFalse(x.head.get("isScaleConstant"))
            self.assertEqual(x.lists[3:],redmove.Set(b).clips[0].lists[3:]);self.assertEqual(z.clips[1].bytes(),redmove.Set(b).clips[1].bytes());self.assertEqual(l[1,"turn"],redmove.Set(b).clips[0].lines()[1,"turn"])
            for rows in x.lists[:2]:self.assertEqual(rows,sorted(rows,key=lambda k:(k[1]&0x1fff,k[1]>>13&3,k[0])))
    def test_turnings_that_are_kept_plain_stay_plain(self):
        a=walk(flags=["isScaleConstant","hasRawRotations"],keys=[],raw=[(t,1,1,w,x,0.0,0.0) for t,(x,w) in ((0,small(0)),(65535,small(4)))],still=[(2,0,0,0,1.0,0.0,0.0)]);b=R.anims([a],PATH);s=redmove.Set(b);self.near(s.clips[0].lines()[1,"turn"][1][1][1],(math.sin(2),0,0,math.cos(2)))
        s.clips[0].put({(1,"turn"):[(0,ONE),(2.0,(HALF,0,0,-HALF))],(2,"at"):[(0,(3,0,0))]});c=redmove.Set(bytes(s)).clips[0];self.assertEqual([len(x) for x in c.lists],[0,2,1,2,1]);self.near(c.lines()[1,"turn"][1][1][1],(HALF,0,0,-HALF),1e-6)
    def test_what_is_refused(self):
        b=R.anims([walk()],PATH,simd=2);s=redmove.Set(b);self.assertEqual(s.odd,{"kept as animAnimationBufferSimd":2});self.assertEqual(bytes(s),b);g,facts=redmove.to_glb(b);self.assertEqual(facts["not_read"],s.odd)
        with self.assertRaisesRegex(ValueError,"no movement that is read here: 1 kept as animAnimationBufferSimd"):redmove.to_glb(R.anims([],PATH,simd=1))
        b=R.anims([walk()],PATH);g,_=redmove.to_glb(b,R.rig(BODY))
        with self.assertRaisesRegex(ValueError,"longer"):redmove.from_glb(b,editor(g,longer=2))
        with self.assertRaisesRegex(ValueError,"another character"):redmove.to_glb(b,R.rig(BODY[:2]))
        with self.assertRaisesRegex(ValueError,"name of one of this file"):redmove.from_glb(R.anims([walk("jump")],PATH),g)
        with self.assertRaisesRegex(ValueError,"no movements"):redmove.Set(R.rig(BODY))
        with self.assertRaisesRegex(ValueError,"no skeleton"):redmove.skeleton(b)
        for bad in (walk(raw=[(0,3,0,0,0.0,0.0,0.0)]),walk(raw=[(0,1,3,0,0.0,0.0,0.0)]),walk(numbers=[(0,2,1.0)])):self.assertEqual(redmove.Set(R.anims([bad],PATH)).odd,{"This movement is damaged":1})
        one=walk(still=[(0,1,0,0,1.0,1.0,1.0)])
        with self.assertRaisesRegex(ValueError,"damaged"):redmove.to_glb(R.anims([one],PATH))
    def test_damaged_files_end_in_a_plain_error(self):
        import random
        r=random.Random(5)
        for b,do in ((R.anims([walk(),walk("run")],PATH),redmove.to_glb),(R.rig(BODY),redmove.skeleton)):
            for _ in range(400):
                x=bytearray(b);at=r.randrange(len(x));x[at]^=1<<r.randrange(8)
                for bad in (bytes(x),b[:at]):
                    try:do(bad)
                    except ValueError:pass
class InAPackage(Case):
    def test_the_skeleton_is_found_and_a_changed_movement_goes_back(self):
        b=R.anims([walk(),walk("run",1.0)],PATH);self.assertEqual({k:v for k,v in assets.one(b,{}).items() if k in("what","movements","names")},{"what":"movement","movements":2,"names":[PATH]})
        game=self.put(rdar([("my\\walk.anims",redarchive.split(b)[0]),("my\\notes.txt",[b"words "*50])]),"game.archive");more=self.put(rdar([(PATH,[R.rig(BODY)])]),"bodies.archive")
        alone=rework.picture(game,"my/walk.anims",self.dir,"glb",authorized=True);self.assertFalse(alone["has_skeleton"]);Path(alone["path"]).unlink()
        r=rework.picture(game,"my/walk.anims",self.dir,"glb",authorized=True,beside=[more]);self.assertEqual((r["has_skeleton"],r["skeleton"]),(True,PATH));new=self.put(editor(Path(r["path"]).read_bytes(),lambda name,who,path,t,v:(v[0],v[1]+5,v[2]) if path=="translation" and who=="Hand#2" and name=="run" else v),"new.glb")
        out=self.dir/"mod.archive";d=rework.patch(game,out,{"my/walk.anims":new},authorized=True);self.assertEqual([x["state"] for x in d["changed"][0]["model"]],["the same","changed"]);self.assertTrue(rework.again(d["receipt"])["result"]);pack=inside.PACKS["RDAR"](out);now=b"".join(pack.pieces(next(x for x in pack.rows if x["path"].replace("\\","/")=="my/walk.anims")));self.assertEqual(redmove.Set(now).clips[1].lines()[2,"at"][1][-1][1],(2.0,7.0,0.0))
    def test_the_specialist_offers_movements(self):self.assertTrue(specialist._fits("movement","base\\my\\Walk.anims"))
if __name__=="__main__":unittest.main()
