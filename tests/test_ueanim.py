import math,struct,unittest
from reverseforge import ueanim,uetex
from tests.test_uetex import early

def text(s):return struct.pack("<i",len(s)+1)+s.encode()+b"\0"
def stream(tracks,scales=()):
    """(places, sizes, keys) of pieces that are packed each on its own."""
    s=b"";places=[];sizes=[]
    def put(to,x):
        nonlocal s
        to.append(-1 if x is None else len(s));s+=(x or b"")+bytes(-len(x or b"")%4)
    for i,t in enumerate(tracks):
        for x in t:put(places,x)
        if scales:put(sizes,scales[i])
    return places,sizes,s
def asset(bones,places,sizes,s,frames=5,key=2,kinds=(6,6,6),codec="AnimCompress_PerTrackCompression_0",curves=1,strip=1,after=b"tail"*3):
    """The content of a movement as 4.25 to 5.2 keeps it: what lies in front, the bones, names of curves, the keys, two names, how long all is."""
    body=struct.pack(f"<{len(places)+len(sizes)}i",*places,*sizes)+s
    return b"props\x01\x01"+struct.pack("<4i",1,1234,len(bones),*bones[:1])+struct.pack(f"<{len(bones)-1}i",*bones[1:])+struct.pack("<i",curves)+b"\x07\0\0\0\0\0\0\0"*curves+struct.pack("<2i",len(body),0)+body+text(codec)+text("CurveCodec_0")+struct.pack("<i",3)+b"cur"+struct.pack("<i4B4i",frames,key,*kinds,len(s),len(places),len(sizes),strip)+after
def head(form,mask,n,times=False):return struct.pack("<I",form<<28|(mask|8*times)<<24|n)
def boxed(content):
    a,_=early(levels=1);z=uetex._early(a);b=bytearray(a[:z["front"]]+content);struct.pack_into("<Q",b,z["object"]+8,len(content));return bytes(b)
HALF=math.sqrt(.5);TURN=head(1,7,2)+struct.pack("<6f",0,0,0,HALF,0,0);PLACE=head(1,1,3,True)+struct.pack("<3f",1,2,3)+bytes([0,1,4,0])
def own():return asset([0,4],*stream([(PLACE,TURN),(None,head(2,2,2)+struct.pack("<2H",32767,65534))]))
class Movement(unittest.TestCase):
    def near(self,a,b,far=1e-6):
        self.assertEqual(len(a),len(b))
        for (t,x),(u,y) in zip(a,b):
            self.assertAlmostEqual(t,u)
            for p,q in zip(x,y):self.assertAlmostEqual(p,q,delta=far)
    def test_each_track_on_its_own(self):
        r=ueanim.read(own());self.assertEqual((r["frames"],[t["bone"] for t in r["tracks"]],r["codec"]),(5,[0,4],"AnimCompress_PerTrackCompression_0"));a,b=r["tracks"]
        self.assertEqual(a["translation"],[(0.0,(1.0,0.0,0.0)),(1.0,(2.0,0.0,0.0)),(4.0,(3.0,0.0,0.0))]);self.near(a["rotation"],[(0,(0,0,0,1)),(4,(HALF,0,0,HALF))]);self.assertIsNone(a["scale"]);self.assertIsNone(b["translation"]);self.near(b["rotation"],[(0,(0,0,0,1)),(4,(0,1,0,0))])
    def test_every_form_of_a_number(self):
        word=(1023+512)<<21|1023<<10|511;part=head(3,1,1)+struct.pack("<2f",.25,.5)+struct.pack("<I",word)
        for piece,turn,want in ((head(4,7,1)+struct.pack("<I",word),True,(512/1023,0,0)),(part,True,(.25+.5*512/1023,0,0)),(head(3,4,1)+struct.pack("<2f",10,20)+struct.pack("<I",word),False,(0,0,10+20*512/1023)),(head(2,7,1)+struct.pack("<3H",256,255,0),False,(1,0,-255)),(head(6,7,1),False,(0,0,0)),
                (head(5,7,1)+struct.pack("<I",((3<<7|64)<<21)|(1<<10|3<<7)<<10|(3<<6)),True,(1.5/2**1*.5,-.25*1,.25))):
            r=ueanim.read(asset([1],*stream([((None,piece) if turn else (piece,None))])))["tracks"][0]["rotation" if turn else "translation"]
            if piece[3]>>4==5:want=(1.5*2**(126-127),-2.0**(126-127),2.0**(126-127))
            for x,y in zip(r[0][1],want):self.assertAlmostEqual(x,y,places=6)
    def test_steps_and_own_times_for_all(self):
        rot=struct.pack("<6H",32767,32767,32767,65534,32767,32767);place=struct.pack("<3f",5,6,7)
        for key,more in ((0,b""),(1,bytes([0,4,0,0]))):
            s=place+rot+more;b=asset([3],[0,1,12,2],[],s,key=key,kinds=(1,2,0),strip=2,codec="AnimCompress_BitwiseCompressOnly_0");t=ueanim.read(b)["tracks"][0];self.assertEqual(t["bone"],3);self.assertEqual(t["translation"],[(0.0,(5.0,6.0,7.0))]);self.near(t["rotation"],[(0,(0,0,0,1)),(4,(1,0,0,0))])
            now=ueanim.put(boxed(b),{(3,"translation"):[(0.0,(1,2,3))]},grow=ueanim.longer);u=ueanim.read(now)["tracks"][0];self.assertEqual(u["translation"],[(0.0,(1.0,2.0,3.0))]);self.near(u["rotation"],t["rotation"])
    def test_a_change_leaves_the_rest(self):
        b=own();new=[(0.0,(9.0,8.0,7.0))];now=ueanim.put(b,{(0,"translation"):new});self.assertEqual(len(now),len(b));a=ueanim.read(now);was=ueanim.read(b);self.assertEqual(a["tracks"][0]["translation"],new);self.assertEqual(a["tracks"][0]["rotation"],was["tracks"][0]["rotation"]);self.assertEqual(a["tracks"][1],was["tracks"][1]);self.assertEqual(ueanim.put(b,{}),b);self.assertTrue(now.endswith(b"tail"*3))
    def test_more_keys_make_the_asset_longer(self):
        many=[(float(i),(0,0,math.sin(i/9),-math.cos(i/9))) for i in range(5)];new={(4,"rotation"):many,(4,"translation"):[(float(i),(i,0,0)) for i in range(5)],(0,"scale"):[(0.0,(2,2,2))]};b=boxed(own())
        with self.assertRaisesRegex(ValueError,"cannot grow"):ueanim.put(own(),new)
        now=ueanim.put(b,new,grow=ueanim.longer);self.assertGreater(len(now),len(b));z=uetex._early(now);self.assertIsNotNone(z);a,c=ueanim.read(now)["tracks"];self.near(c["rotation"],[(t,tuple(x*(-1 if v[3]<0 else 1) for x in v)) for t,v in many]);self.assertEqual(c["translation"][4],(4.0,(4.0,0.0,0.0)));self.assertEqual(a["scale"],[(0.0,(2.0,2.0,2.0))]);self.assertIsNone(c["scale"]);self.assertEqual(a["translation"],ueanim.read(b)["tracks"][0]["translation"])
    def test_what_is_refused(self):
        for b,why in ((b"nothing"*40,"no movement"),(own().replace(b"AnimCompress_Per",b"ACL_Compress_Per",1)[:-40],"ACL")):
            with self.assertRaisesRegex(ValueError,why):ueanim.read(b)
        for new,why in (({(7,"rotation"):[(0.0,(0,0,0,1))]},"no track"),({(0,"rotation"):[(0.0,(0,0,0,0))]},"none"),({(0,"translation"):[(0.0,(math.nan,0,0))]},"none"),({(0,"translation"):[(0.0,(1,0,0)),(1.5,(1,0,0)),(4.0,(1,0,0))]},"between")):
            with self.assertRaisesRegex(ValueError,why):ueanim.put(own(),new)
        bad=asset([0],*stream([(PLACE[:-4]+bytes([0,3,2,0]),None)]))
        with self.assertRaisesRegex(ValueError,"times"):ueanim.read(bad)
        with self.assertRaisesRegex(ValueError,"damaged"):ueanim.read(asset([0],[4000,-1],[],PLACE))
if __name__=="__main__":unittest.main()
