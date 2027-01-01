"""Movements in files of their own (.kf). The files are written here, byte by byte: a character of four bones of our own that waves."""
import json,math,struct,tempfile,unittest
from pathlib import Path
from reverseforge import assets,gltf,kf,nif,nifmove,rework
from tests.test_nif import model,placed
from tests.test_nifmove import NO,data,editor,f,interpolator

WORDS=[b"Wave",b"Hip",b"Arm",b"Hand",b"NiTransformController",b"start",b"end",b"Lamp",b"NiFloatController"]
def sequence(rows,stream=34,stop=1.0,keys=-1,cycle=0):
    """rows: [(name of the node, interpolator, kind)]"""
    return struct.pack("<iII",0,len(rows),1)+b"".join(struct.pack("<iiB5i",i,-1,30,who,-1,kind,-1,-1) for who,i,kind in rows)+struct.pack("<fiIfffii",1,keys,cycle,1,0,stop,-1,1)+(struct.pack("<H",0) if stream>28 else b"")
def bent(t):return (4*t*t*t-3*t,2*t*(1-t),1+t)
TURNS=[(math.cos(a),0,0,math.sin(a)) for a in (0,.05,.2,.35,.4,.3,.1,0)]
def spline(points,turns,packed,start=0.0,stop=1.0):
    """(the interpolator, the points) of a smooth curve with a place and a turning. packed: in steps of 16 bits."""
    flat=[x for p in points for x in p]+[x for q in turns for x in q];n=3*len(points);put=(0,n,0xffff)
    if not packed:return struct.pack("<2f2i",start,stop,3,4)+f(NO,NO,NO,NO,NO,NO,NO,2.0)+struct.pack("<3I",*put),struct.pack(f"<I{len(flat)}fI",len(flat),*flat,0)
    half=lambda v:(max(map(abs,v)) or 1);a,b=half(flat[:n]),half(flat[n:]);row=[round(x/(a if i<n else b)*32767) for i,x in enumerate(flat)]
    return struct.pack("<2f2i",start,stop,3,4)+f(NO,NO,NO,NO,NO,NO,NO,2.0)+struct.pack("<3I",*put)+f(0,a,0,b,0,1),struct.pack(f"<II{len(row)}h",0,len(row),*row)
POINTS=[(0,0,0),(1,0,2),(3,1,2),(5,2,1),(4,4,0),(2,5,0),(1,5,1),(0,6,1)]
def wave(packed=True,stream=34):
    """0 the movement, 1 the smooth curve of the arm, 2 the pose of the hip, 3 and 4 the points, 5 the words, 6 and 7 the keys of the hand, 8 a light."""
    a,b=spline(POINTS,TURNS,packed);hand=data(at=[(0,(0,0,1)),(1,(0,0,3))])
    return model([("NiControllerSequence",sequence([(2,1,4),(1,2,4),(3,6,4),(7,8,8)],stream,keys=5)),("NiBSplineCompTransformInterpolator" if packed else "NiBSplineTransformInterpolator",a),("NiTransformInterpolator",interpolator(at=(1,2,3))),("NiBSplineData",b),("NiBSplineBasisData",struct.pack("<I",len(POINTS))),
        ("NiTextKeyExtraData",struct.pack("<iIfifi",-1,2,0,5,1,6)),("NiTransformInterpolator",interpolator(7,turn=(1,0,0,0))),("NiTransformData",hand),("NiFloatInterpolator",struct.pack("<fi",0,-1))],WORDS,stream=stream)
def skeleton(stream=34):
    """Root, hip, arm, hand, one below the other. Up to Fallout 3 a node names its properties too."""
    def node(name,children,at):b=placed(name,at);return b[:-4]+(struct.pack("<I",0) if stream<=34 else b"")+b[-4:]+struct.pack(f"<I{len(children)}iI",len(children),*children,0)
    return model([("NiNode",node(0,(1,),(0,0,0))),("NiNode",node(1,(2,),(0,0,10))),("NiNode",node(2,(3,),(0,0,5))),("NiNode",node(3,(),(0,0,4)))],[b"Root",b"Hip",b"Arm",b"Hand"],stream=stream)
def smooth(points,t):
    """The same curve by its definition (Cox and de Boor), to hold the reader against."""
    n=len(points);top=n-3;knots=[0]*3+list(range(top+1))+[top]*3;u=min(t*top,top-1e-12)
    def b(i,k):
        if k==0:return 1.0 if knots[i]<=u<knots[i+1] else 0.0
        x,y=knots[i+k]-knots[i],knots[i+k+1]-knots[i+1];return ((u-knots[i])/x*b(i,k-1) if x else 0)+((knots[i+k+1]-u)/y*b(i+1,k-1) if y else 0)
    w=[b(i,3) for i in range(n)];return tuple(sum(a*p[j] for a,p in zip(w,points)) for j in range(len(points[0])))
class Waves(unittest.TestCase):
    def test_what_is_in_it(self):
        for packed in (True,False):
            g,d=kf.to_glb(wave(packed),skeleton());m,=d["movements"];self.assertEqual((m["name"],m["nodes"],m["stop"],m["cycle"],m["events"],d["of"],d["skeleton"],d["moves_but_not_read"]),("Wave",3,1.0,"loop",[(0.0,"start"),(1.0,"end")],"Fallout 3 or New Vegas",True,{"NiFloatController":1}));x=gltf.motions(g)["Wave"]
            self.assertEqual((x["Arm"]["parent"],x["Hand"]["parent"]),("Hip","Arm"));self.assertEqual(x["Hip"]["lines"]["at"][1],[(0.0,(1.0,2.0,3.0))])
            for t in (0,.1,.37,.5,.8,1):
                self.assertLess(math.dist(nifmove.value(x["Arm"]["lines"]["at"],t,False),smooth(POINTS,t)),.03);w,*q=smooth(TURNS,t);self.assertLess(nifmove._angle(nifmove.value(x["Arm"]["lines"]["turn"],t,True),(*q,w)),.1)
            self.assertEqual(x["Arm"]["lines"]["scale"][1],[(0.0,(2.0,)*3)])
    def test_without_a_skeleton_the_bones_come_side_by_side(self):
        g,d=kf.to_glb(wave());self.assertEqual((d["skeleton"],"side by side" in d["note"]),(False,True));self.assertEqual({x["parent"] for x in gltf.motions(g)["Wave"].values()},{"Z up"});self.assertFalse(any("skeleton.nif" in str(x) for x in [kf.to_glb(wave(),skeleton())[1]]))
    def test_nothing_done_is_nothing_changed(self):
        for stream in (34,83,100):
            for bones in (None,skeleton(stream)):
                b=wave(stream=stream);g=kf.to_glb(b,bones)[0]
                for new in (g,editor(g),editor(g,rate=30),editor(g,names=lambda x:x+".001")):r,said=kf.from_glb(b,new);self.assertEqual((r,[x["state"] for x in said]),(b,["the same"]))
    def test_a_smooth_curve_becomes_keys_when_it_changes(self):
        for packed in (True,False):
            b=wave(packed);g=kf.to_glb(b,skeleton())[0];r,said=kf.from_glb(b,editor(g,lambda name,who,path,t,v:(v[0],v[1],v[2]+10*t) if (who,path)==("Arm","translation") else v,rate=60));self.assertEqual([(c["node"],c["what"]) for c in said[0]["changed"]],[("Arm","place")])
            old,now=kf.Kf(b),kf.Kf(r);self.assertEqual((now.kinds[1],now.kinds[-1],len(now.kinds)-len(old.kinds)),("NiTransformInterpolator","NiTransformData",1));self.assertEqual([i for i,(p,q) in enumerate(zip(old.blocks,now.blocks)) if p!=q],[1]);x=gltf.motions(kf.to_glb(r)[0])["Wave"]["Arm"]["lines"]
            for t in (0,.25,.5,.9,1):
                p=smooth(POINTS,t);self.assertLess(math.dist(nifmove.value(x["at"],t,False),(p[0],p[1],p[2]+10*t)),.05);w,*q=smooth(TURNS,t);self.assertLess(nifmove._angle(nifmove.value(x["turn"],t,True),(*q,w)),.1)
            self.assertEqual(x["scale"][1],[(0.0,(2.0,)*3)]);self.assertEqual(kf.from_glb(r,kf.to_glb(r)[0])[0],r)
    def test_one_that_stood_still_can_move_and_a_list_stays_a_list(self):
        b=wave();g=gltf.Glb({});g.d["nodes"]+=[{"name":"Hip"},{"name":"Hand"}];g.motion("Wave",[(0,"translation",False,[0,2],[(1,2,3),(3,2,3)]),(1,"translation",False,[0,2],[(0,0,1),(0,4,3)])]);r,said=kf.from_glb(b,bytes(g));now=kf.Kf(r);old=kf.Kf(b)
        self.assertEqual(said[0]["stop"],[1.0,2.0]);self.assertEqual([(now.kinds[i],now.blocks[i]==old.blocks[i]) for i in (2,6,7)],[("NiTransformInterpolator",False),("NiTransformInterpolator",True),("NiTransformData",False)]);self.assertEqual(now.kinds[9:],["NiTransformData"]);x=gltf.motions(kf.to_glb(r)[0])["Wave"]
        self.assertEqual(nifmove.value(x["Hip"]["lines"]["at"],1,False),(2,2,3));self.assertEqual(nifmove.value(x["Hand"]["lines"]["at"],1,False),(0,2,2))
    def test_what_is_no_movement(self):
        self.assertTrue(kf.is_(wave()));self.assertFalse(kf.is_(skeleton()));self.assertFalse(kf.is_(b"x"));self.assertEqual(assets.nif(wave())["holds"],"movement");self.assertNotIn("holds",assets.nif(skeleton()))
        with self.assertRaisesRegex(ValueError,"stream 34"):nif.Nif(wave())  # models of Fallout 3 stay out
        with self.assertRaisesRegex(ValueError,"no movement"):kf.to_glb(skeleton())
        with self.assertRaisesRegex(ValueError,"no animation"):kf.from_glb(wave(),bytes(gltf.Glb({})))
        b=wave();short=bytearray(b);at=b.index(struct.pack("<I",len(POINTS)),len(b)-400);struct.pack_into("<I",short,at,50);g,d=kf.to_glb(bytes(short));self.assertEqual(d["moves_but_not_read"]["NiBSplineCompTransformInterpolator (not read)"],1)
    def test_out_of_a_package_with_the_nearest_skeleton(self):
        from tests.test_creation import bsa
        with tempfile.TemporaryDirectory() as t:
            t=Path(t);p=t/"own.bsa";p.write_bytes(bsa(list({"meshes\\chars\\man\\idle\\wave.kf":wave(),"meshes\\chars\\man\\skeleton.nif":skeleton(),"meshes\\chars\\skeleton.nif":b"another one","meshes\\chars\\dog\\skeleton.nif":b"no"}.items()),104));r=rework.picture(p,"meshes/chars/man/idle/wave.kf",t,"glb",authorized=True);self.assertTrue(r["skeleton"]);g=Path(r["path"]).read_bytes();self.assertEqual(gltf.motions(g)["Wave"]["Hand"]["parent"],"Arm")
            (t/"again").mkdir();new=t/"new.glb";new.write_bytes(editor(g,lambda name,who,path,t,v:(v[0]+t,*v[1:]) if (who,path)==("Hand","translation") else v));r=rework.edit(p,t/"new.bsa",{"meshes/chars/man/idle/wave.kf":new},authorized=True);x=gltf.motions(Path(rework.picture(t/"new.bsa","meshes/chars/man/idle/wave.kf",t/"again","glb",authorized=True)["path"]).read_bytes())
            self.assertAlmostEqual(nifmove.value(x["Wave"]["Hand"]["lines"]["at"],1,False)[0],1,4)
    def test_in_the_plan_from_a_wish_to_a_package(self):
        from reverseforge import graphics
        from tests.test_creation import bsa
        with tempfile.TemporaryDirectory() as t:
            t=Path(t);p=t/"own.bsa";p.write_bytes(bsa([("meshes\\own\\wave.kf",wave())],104));g=t/"mine.glb";g.write_bytes(editor(kf.to_glb(wave())[0],lambda name,who,path,t,v:(v[0]+t,*v[1:]) if (who,path)==("Hand","translation") else v))
            r=graphics.plan(p,"animações melhores",t/"plan",put={"meshes/own/wave.kf":g},authorized=True);self.assertEqual((r["not_possible"],r["given"][0]["changed"]),([],True));r=graphics.run(t/"plan",authorized=True);made=Path(r["result"]["package"]);(t/"out").mkdir()
            x=gltf.motions(Path(rework.picture(made,"meshes/own/wave.kf",t/"out","glb",authorized=True)["path"]).read_bytes())["Wave"]["Hand"]["lines"]["at"];self.assertAlmostEqual(nifmove.value(x,1,False)[0],1,4)
if __name__=="__main__":unittest.main()
