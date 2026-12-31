"""Animations of characters (.hkx): the files are written here from the description of the form, for both widths of pointers, plain and packed as splines."""
import json,math,struct,unittest
from reverseforge import assets,gltf,hkx,nifmove,repack,rework
from tests.test_nifmove import editor
from tests.test_repack import Base

class Image:
    """A memory image as Havok writes it: objects, lists behind them, and the tables of pointers."""
    def __init__(self,wide=8,new=False):self.w=wide;self.new=new;self.d=bytearray();self.local=[];self.far=[];self.kinds=[];self.p="<Q" if wide==8 else "<I"
    def even(self,n=16):self.d+=bytes(-len(self.d)%n);return len(self.d)
    def put(self,b,n=16):at=self.even(n);self.d+=b;return at
    def object(self,kind,body):at=self.put((bytes(16) if self.w==8 else bytes(8))+body if kind!="hkRootLevelContainer" else body);self.kinds.append((at,kind));return at
    def word(self,at,s):self.local.append((at,self.put(s.encode()+b"\0",2)))
    def list(self,at,b,n):struct.pack_into("<iI",self.d,at+self.w,n,n|0x80000000);self.local.append((at,self.put(b))) if n else None;return self.local[-1][1] if n else 0
    def file(self):
        names=b"";where={}
        for i,k in enumerate(dict.fromkeys(["hkClass",*(k for _,k in self.kinds)])):names+=struct.pack("<I",0x1000+i)+b"\x09";where[k]=len(names);names+=k.encode()+b"\0"
        names+=b"\xff"*(-len(names)%16);self.even();full=lambda b:b+b"\xff"*(-len(b)%16);t=[full(b"".join(struct.pack("<2I",*x) for x in self.local)),full(b"".join(struct.pack("<3I",a,2,b) for a,b in self.far)),full(b"".join(struct.pack("<3I",a,0,where[k]) for a,k in self.kinds))]
        ends=[len(self.d)]
        for x in t:ends.append(ends[-1]+len(x))
        section=lambda name,at,e:name.ljust(19,b"\0")+b"\xff"+struct.pack("<7I",at,*e)+(b"\xff"*16 if self.new else b"");a=64+(16+192 if self.new else 144)
        if self.new:return hkx.MARK+struct.pack("<II4B5i",0,11,8,1,0,1,3,2,0,0,0x4b)+b"hk_2014.1.0-r1\0\xff"+struct.pack("<IHH",0,21,16)+struct.pack("<IIII",20,0,0,0)+section(b"__classnames__",a,[len(names)]*6)+section(b"__types__",a+len(names),[0]*6)+section(b"__data__",a+len(names),[*ends,ends[-1],ends[-1]])+names+bytes(self.d)+b"".join(t)
        return hkx.MARK+struct.pack("<II4B5i",0,8,self.w,1,0,1,3,2,0,0,0x4b)+b"hk_2010.2.0-r1\0\xff"+struct.pack("<Ii",0,-1)+section(b"__classnames__",a,[len(names)]*6)+section(b"__types__",a+len(names),[0]*6)+section(b"__data__",a+len(names),[*ends,ends[-1],ends[-1]])+names+bytes(self.d)+b"".join(t)
def animation(rows=None,packed=None,wide=8,names=("Root","Hip","Hand"),seconds=1.0,bones=(0,2,3),words=((.5,"FootLeft"),),floats=0,frames=0,most=0,starts=(),new=False):
    """rows[frame][track]=(at, turn, scale); or packed: the bytes of the blocks."""
    m=Image(wide,new);w=wide;a=w+8;n=len(names);m.object("hkRootLevelContainer",bytes(a));spline=packed is not None;head=struct.pack("<ifii",3 if spline else 1,seconds,n,floats)+bytes(w);own=len(head)+(16 if w==8 else 8)
    body=(struct.pack("<iiii3f",frames,len(starts),most,4*n,0,0,0).ljust(32 if w==8 else 28,b"\0")+bytes(5*a+8)) if spline else bytes(2*a);at=m.object("hkaSplineCompressedAnimation" if spline else "hkaInterleavedUncompressedAnimation",head+bytes(a)+body);s=3*w if w==8 else 16
    notes=m.list(at+own,bytes(s*n),n)
    for i,x in enumerate(names):
        if x:m.word(notes+s*i,x)
        if i==0 and words:
            j=m.list(notes+s*i+w,b"".join(struct.pack("<f",t).ljust(2*w,b"\0") for t,_ in words),len(words))
            for k,(_,x) in enumerate(words):m.word(j+2*w*k+w,x)
    b=at+own+a
    if spline:lists=b+(32 if w==8 else 28);m.list(lists,b"".join(struct.pack("<I",x) for x in starts),len(starts));m.list(lists+4*a,packed,len(packed))
    else:m.list(b,b"".join(struct.pack("<12f",*p,0,*q,*z,0) for r in rows for p,q,z in r),n*len(rows))
    k=m.object("hkaAnimationBinding",bytes(2*w+(3 if new else 2)*a+8));h=k+(16 if w==8 else 8);m.word(h,"Own skeleton");m.far.append((h+w,at));m.list(h+2*w,struct.pack(f"<{len(bones)}h",*bones),len(bones));return m.file()
def skeleton(bones=(("Root",-1),("Spine",0),("Hip",1),("Hand",2)),wide=8):
    m=Image(wide);w=wide;a=w+8;n=len(bones);m.object("hkRootLevelContainer",bytes(a));at=m.object("hkaSkeleton",bytes(w+6*a))+(16 if w==8 else 8);m.word(at,"Own skeleton");m.list(at+w,struct.pack(f"<{n}h",*(p for _,p in bones)),n);j=m.list(at+w+a,bytes(2*w*n),n)
    for i,(x,_) in enumerate(bones):m.word(j+2*w*i,x)
    m.list(at+w+2*a,struct.pack("<12f",0,0,5,0,0,0,0,1,1,1,1,0)*n,n);return m.file()
ONE=(1.0,1.0,1.0);STILL=(0.0,0.0,0.0,1.0);FRAMES=31
ROWS=[[((0.0,0.0,0.0),STILL,ONE),((0.0,i/10,3.0),nifmove._about(2,i/20),ONE),((1.0,2.0,math.sin(i/5)),STILL,ONE)] for i in range(FRAMES)]
def pack48(q):
    k=max(range(4),key=lambda i:abs(q[i]));x=[round(v/.000043161)+0x3fff for i,v in enumerate(q) if i!=k];return struct.pack("<3H",x[0]|(k&1)<<15,x[1]|(k>>1)<<15,x[2]|(q[k]<0)<<15)
def pack40(q):
    k=max(range(4),key=lambda i:abs(q[i]));x=[round(v/.000345436)+2047 for i,v in enumerate(q) if i!=k];return (x[0]|x[1]<<12|x[2]<<24|k<<36|(q[k]<0)<<38).to_bytes(5,"little")
def splines():
    """Two blocks of three frames, which share the third. The hip moves by straight splines, the hand by one of the third degree."""
    even=lambda b,n=4:b+bytes(-len(b)%n);out=b"";starts=[]
    for part in (0,2):
        y=[(part+i)/4 for i in range(3)];starts.append(len(out));b=bytes([1|1<<2|1<<6,0,0,0, 1|2<<2|1<<6,0x20|0x4,0x10,0, 1<<2,0x40|1,0x0f,2])
        b+=struct.pack("<HB5B",2,1,0,0,1,2,2);b=even(b)+struct.pack("<4f",0,1,9,0)[:12]  # x is empty; y runs from 0 to 1; z stays 9
        b=even(b,2)+struct.pack("<3H",*(round(v*65535) for v in y));b=even(b)+struct.pack("<HB5B",2,1,0,0,1,2,2);b=even(b,2)+b"".join(pack48(nifmove._about(0,v)) for v in y);b=even(b)
        b+=struct.pack("<HB8B",3,3,0,0,0,0,2,2,2,2);b=even(b)+struct.pack("<3f",7,-1,1)+bytes([0,85,170,255]);b=even(b)+pack40(nifmove._about(1,1));b=even(b)+struct.pack("<f",2);out+=even(b,16)
    return out,starts
class Read(unittest.TestCase):
    def test_plain_frames(self):
        for wide in (4,8):
            a=hkx.Animation(animation(ROWS,wide=wide));self.assertEqual((a.tracks,a.frames,a.seconds,a.names,a.words,a.skeleton),(3,FRAMES,1.0,["Root","Hip","Hand"],[(.5,"FootLeft")],"Own skeleton"))
            for r,want in zip(a.rows,ROWS):
                for x,(p,q,z) in zip(r,want):[self.assertAlmostEqual(u,v,5) for k,w in (("at",p),("turn",q),("scale",z)) for u,v in zip(x[k],w)]
            self.assertEqual(assets.one(animation(ROWS,wide=wide),{})["holds"],"animation");s,=hkx.skeletons(skeleton(wide=wide));self.assertEqual((s.bones,s.parents,s.rest[2]["at"]),(["Root","Spine","Hip","Hand"],[-1,0,1,2],(0,0,5)))
    def test_splines_in_two_blocks(self):
        b,starts=splines()
        for wide in (4,8):
            a=hkx.Animation(animation(packed=b,wide=wide,frames=5,most=3,starts=starts));self.assertEqual((a.frames,a.kind),(5,hkx.SPLINE))
            for i,r in enumerate(a.rows):
                self.assertEqual(r[0],{"at":(0,0,0),"turn":STILL,"scale":ONE});[self.assertAlmostEqual(u,v,4) for u,v in zip(r[1]["at"],(0,i/4,9))];self.assertLess(nifmove._angle(r[1]["turn"],nifmove._about(0,i/4)),.02)
                self.assertAlmostEqual(r[2]["at"][2],(-1,0,-1,0,1)[i],2);self.assertEqual((r[2]["at"][0],r[2]["scale"]),(7,(1,2,1)));self.assertLess(nifmove._angle(r[2]["turn"],nifmove._about(1,1)),.05)
    def test_other_ways_of_packing_a_turn(self):
        for q in (nifmove._one((.1,.2,-.3,.9)),nifmove._one((-.8,.2,.1,.1)),nifmove._one((.1,-.9,.2,.1)),nifmove._one((.3,.1,.9,-.2))):self.assertLess(nifmove._angle(hkx._turn48(pack48(q),0),q),.02);self.assertLess(nifmove._angle(hkx._turn40(pack40(q),0),q),.1)
        self.assertEqual([round(x,3) for x in hkx._polar(struct.pack("<I",1023<<18),0)],[0,0,1,0])
class Back(unittest.TestCase):
    def test_nothing_done_is_the_same_file(self):
        for b in (animation(ROWS),animation(packed=splines()[0],frames=5,most=3,starts=splines()[1]),animation(ROWS,names=("","",""),wide=4)):
            for bones in (None,skeleton()):
                g,d=hkx.to_glb(b,bones);self.assertEqual(d["skeleton"],bones is not None)
                for new in (g,editor(g),editor(g,rate=30,names=lambda x:x+".001" if x!=hkx.NAME else x)):r,said=hkx.from_glb(b,new);self.assertEqual((said["state"],r==b),("the same",True))
    def test_a_change_goes_back_plain(self):
        for wide in (4,8):
            for b in (animation(ROWS,wide=wide),animation(packed=splines()[0],frames=5,most=3,starts=splines()[1],wide=wide,seconds=4/24)):
                g,_=hkx.to_glb(b,skeleton());r,said=hkx.from_glb(b,editor(g,lambda name,who,path,t,v:(v[0]+4,*v[1:]) if (who,path)==("Hand","translation") else v));self.assertEqual([(c["bone"],c["what"]) for c in said["changed"]],[("Hand","place")]);old,new=hkx.Animation(b),hkx.Animation(r)
                self.assertEqual((new.kind,new.seconds,new.names,new.words,new.skeleton,new.frames),(hkx.PLAIN,old.seconds,old.names,old.words,old.skeleton,old.frames))
                for x,y in zip(old.rows,new.rows):
                    self.assertLess(max(abs(p-q) for t in (0,1) for k in ("at","turn","scale") for p,q in zip(x[t][k],y[t][k])),1e-5);self.assertAlmostEqual(y[2]["at"][0],x[2]["at"][0]+4,4)
                self.assertEqual(hkx.from_glb(r,hkx.to_glb(r)[0])[0],r)
    def test_names_that_only_the_skeleton_knows(self):
        b=animation(ROWS,names=("","",""),bones=(0,2,3));g,_=hkx.to_glb(b,skeleton());self.assertEqual(set(gltf.motions(g)[hkx.NAME]),{"Root#0","Hip#1","Hand#2"});self.assertEqual(gltf.motions(g)[hkx.NAME]["Hip#1"]["parent"],"Spine")
        r,said=hkx.from_glb(b,editor(g,lambda name,who,path,t,v:(9,9,9) if (who,path)==("Hip#1","translation") else v));self.assertEqual(hkx.Animation(r).rows[7][1]["at"],(9,9,9))
    def test_a_longer_movement(self):
        b=animation(ROWS);r,said=hkx.from_glb(b,editor(hkx.to_glb(b)[0],longer=2));a=hkx.Animation(r);self.assertEqual((round(a.seconds,3),a.frames),(2,61));self.assertAlmostEqual(a.rows[30][1]["at"][1],1.5,2);self.assertIn("lists of animation data",said["note"])
    def test_fallout_4_goes_back_as_splines(self):
        """300 frames in two blocks that share one. The bone that was changed is packed anew, the others keep their bytes."""
        rows=[[{"at":(0.0,0.0,0.0),"turn":STILL,"scale":ONE},{"at":(0.0,i/10,3.0),"turn":nifmove._about(2,math.sin(i/9)),"scale":ONE},{"at":(1.0,2.0,math.sin(i/5)),"turn":STILL,"scale":(1.0,1.0,1+i/300)}] for i in range(300)];blocks=[];starts=[]
        for k in (0,255):
            own=[hkx._bone([r[t] for r in rows[k:k+256]]) for t in range(3)];starts.append(sum(map(len,blocks)));x=b"".join(m for m,_ in own)+b"".join(y for _,y in own);blocks.append(x+bytes(-len(x)%16))
        b=animation(packed=b"".join(blocks),frames=300,most=256,starts=starts,seconds=299/30,new=True);a=hkx.Animation(b);self.assertEqual((a.frames,a.words,a.bones,a.adds,hkx.what(b)["holds"]),(300,[(.5,"FootLeft")],[0,2,3],False,"animation"))
        far=lambda x,want:max(max(nifmove._angle(p[t]["turn"],q[t]["turn"]),*(math.dist(p[t][k],q[t][k]) for k in ("at","scale"))) for p,q in zip(x.rows,want) for t in range(3));self.assertLess(far(a,rows),.08)
        glb,said=hkx.to_glb(b);self.assertEqual((said["frames"],hkx.from_glb(b,glb)[0]),(300,b))
        for r in rows:r[1]["turn"]=nifmove._mul(nifmove._about(0,.4),r[1]["turn"])
        new,said=hkx.from_glb(b,editor(glb,lambda name,who,path,t,v:nifmove._mul(nifmove._about(0,.4),v) if who.startswith("Hip") and path=="rotation" else v,rate=30));z=hkx.Animation(new);self.assertEqual((said["changed_lists"],z.kind,z.p.new,z.words,z.names),(1,hkx.SPLINE,True,a.words,a.names));self.assertLess(far(z,rows),.15)
        self.assertEqual([[x.own[t] for t in (0,2)] for x in z.blocks],[[x.own[t] for t in (0,2)] for x in a.blocks]);self.assertNotEqual(z.blocks[0].own[1],a.blocks[0].own[1])
    def test_reasons(self):
        b=animation(ROWS)
        for bad,why in ((b"\0"*300,"no .hkx"),(b[:40]+b"hk_2014.1.0-r1\0"+b[55:],"another version"),(skeleton(),"but a skeleton"),(b[:16]+b"\x08\0"+b[18:],"another kind of machine")):
            with self.assertRaisesRegex(ValueError,why):hkx.Animation(bad)
        with self.assertRaisesRegex(ValueError,"another character"):hkx.to_glb(animation(ROWS,bones=(0,2,90)),skeleton())
        g=gltf.Glb({});g.d["nodes"].append({"name":"x"})
        with self.assertRaisesRegex(ValueError,"no animation"):hkx.from_glb(b,bytes(g))
        f=animation(ROWS,floats=2);new=editor(hkx.to_glb(f)[0],lambda name,who,path,t,v:(5,5,5) if path=="translation" else v);self.assertEqual(hkx.Animation(hkx.from_glb(f,new)[0]).floats,2);new=editor(hkx.to_glb(f)[0],longer=2)
        with self.assertRaisesRegex(ValueError,"numbers of its own"):hkx.from_glb(f,new)
    def test_damage_is_a_reason_and_no_crash(self):
        g=hkx.to_glb(animation(ROWS[:3]))[0]
        for b in (animation(ROWS[:3]),animation(packed=splines()[0],frames=5,most=3,starts=splines()[1],wide=4),skeleton()):
            for i in range(0,len(b),3):
                for x in (0,1,127,255):
                    c=bytearray(b);c[i]=x
                    for do in (lambda:hkx.from_glb(bytes(c),g),lambda:hkx.skeletons(bytes(c)),lambda:hkx.what(bytes(c))):
                        try:do()
                        except ValueError:pass
class Packages(Base):
    def test_through_a_package(self):
        files={"meshes/actors/own/animations/walk.hkx":animation(ROWS,names=("","","")),"meshes/actors/other/skeleton.hkx":skeleton((("No",-1),)),"docs/readme.txt":b"own"};p=self.dir/"Own.bsa";repack.make(p,files,"bsa-105");bones=self.dir/"Game.bsa";repack.make(bones,{"meshes/actors/own/character assets/skeleton.hkx":skeleton()},"bsa-105");name="meshes/actors/own/animations/walk.hkx"
        r=rework.picture(p,name,self.dir,"glb",authorized=True,beside=[bones]);self.assertEqual((r["skeleton"],r["bones"],r["moving"],r["words"]),(True,3,2,[(.5,"FootLeft")]))
        new=self.put(editor((self.dir/"walk.glb").read_bytes(),lambda n,who,path,t,v:(8,8,8) if (who,path)==("Hand#2","translation") else v),"new.glb");out=self.dir/"New.bsa";d=rework.edit(p,out,{name:new},authorized=True);self.assertEqual(d["changed"][0]["model"][0]["state"],"changed");self.assertEqual(hkx.Animation(rework._one(out,name)[2]).rows[3][2]["at"],(8,8,8))
if __name__=="__main__":unittest.main()
