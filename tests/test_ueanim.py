import math,struct,unittest
from reverseforge import assets,gltf,ueanim,uetex
from tests.test_assets_old import header
from tests.test_uetex import early,loaded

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
def split(content,others=()):
    """(.uasset, .uexp) as a .pak holds them, each length with its true value."""
    def make(start,size):
        top=bytearray(header("AnimSequence","AS_Walk",more=1,known=False,start=start,others=others));at,wide=assets.lists(bytes(top))[1][0][4:];struct.pack_into("<2i" if wide==4 else "<2q",top,at,size,len(top));return bytes(top)
    n=len(make(0,0));return make(n+len(content),len(content)),content+b"\xc1\x83\x2a\x9e"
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
    def test_in_the_two_files_of_a_pak(self):
        top,b=split(own());new={(4,"rotation"):[(float(i),(0,0,math.sin(i/9),math.cos(i/9))) for i in range(5)]};grow=ueanim.Apart(top);now=ueanim.put(b,new,grow=grow);self.assertGreater(len(now),len(b));self.assertEqual((grow.head,now),split(now[:-4]));self.near(ueanim.read(now)["tracks"][1]["rotation"],new[4,"rotation"])
        for bad in (top[:-70],split(own()+b"more")[0],split(own(),(("Texture2D","T",0,3),))[0]):
            with self.assertRaisesRegex(ValueError,"cannot grow"):ueanim.put(b,new,grow=ueanim.Apart(bad))
    def several(self,*parts,order=None):
        """An asset of Unreal 5.3 and later with several objects: its lists of objects are longer, and the two behind them lie further on."""
        a,_=loaded(levels=1);z=uetex._zen(a);at=z["off"][2];front=bytearray(a[:z["front"]]);row=bytes(front[at:at+72]);lists=b"";place=0;told={}
        for i in order or range(len(parts)):told[i]=(place,len(parts[i]));place+=len(parts[i])
        for i in range(len(parts)):lists+=struct.pack("<qq",*told[i])+row[16:]
        front[at:at+72]=lists;by=72*(len(parts)-1);lie=z["list"];front[lie:lie+8+32]=struct.pack("<Q",0);cut=-32
        struct.pack_into("<I",front,4,len(front));struct.pack_into("<7i",front,24,*(x+cut+(by if i>2 else 0) for i,x in enumerate(z["off"])))
        return bytes(front)+b"".join(parts[i] for i in order or range(len(parts)))+b"\xc1\x83\x2a\x9e"
    def test_other_objects_in_the_same_asset(self):
        new={(4,"rotation"):[(float(i),(0,0,math.sin(i/9),math.cos(i/9))) for i in range(5)]}
        for order in (None,(1,2,0),(2,0,1)):
            b=self.several(b"a step"*5,own(),b"a sound"*7,order=order);self.assertEqual(ueanim.put(b,{}),b);now=ueanim.put(b,new,grow=ueanim.longer);by=len(now)-len(b);self.assertGreater(by,0);self.near(ueanim.read(now)["tracks"][1]["rotation"],new[4,"rotation"])
            z=uetex._zen(now);at=z["off"][2];got=[struct.unpack_from("<qq",now,at+72*i) for i in range(3)];part=[now[z["front"]+p:z["front"]+p+n] for p,n in got];self.assertEqual(now,self.several(*part,order=order));self.assertEqual((part[0],part[2]),(b"a step"*5,b"a sound"*7));self.assertEqual(len(part[1]),len(own())+by)
            self.assertEqual(ueanim.put(b[:-4],new,grow=ueanim.longer),now[:-4])  # 5.8 has no mark at the end
            # a hole between two objects, and an object that says that it is larger than it is
            for to,n in ((0,1),(8,1)):
                bad=bytearray(b);struct.pack_into("<q",bad,at+to,got[0][to//8]+n)
                with self.assertRaisesRegex(ValueError,"cannot grow"):ueanim.put(bytes(bad),new,grow=ueanim.longer)
    def test_other_objects_in_the_two_files_of_a_pak(self):
        top,b=split(own(),(("AnimNotify","Step",1,1),));rows=assets.lists(top)[1];self.assertEqual(len(rows),2);step=b"a step"*5;new={(4,"rotation"):[(float(i),(0,0,math.sin(i/9),math.cos(i/9))) for i in range(5)]}
        def told(head,first,n):
            whole=struct.pack("<q",len(head)+len(b)-4);self.assertEqual(head.count(whole),1);a=bytearray(head.replace(whole,struct.pack("<q",len(head)+n+len(step))))
            for (*_,o,wide),(size,place) in zip(rows,((n,first),(len(step),len(head)+n if first==len(head) else len(head)))):struct.pack_into("<2i" if wide==4 else "<2q",a,o,size,place)
            return bytes(a)
        body=b[:-4]
        for before in (False,True):
            head=told(top,len(top)+(len(step) if before else 0),len(body));whole=(step+body if before else body+step)+b[-4:];grow=ueanim.Apart(head);now=ueanim.put(whole,new,grow=grow);n=len(now)-len(step)-4;self.assertGreater(n,len(body));self.assertEqual(now.startswith(step),before);self.assertEqual(grow.head,told(top,len(top)+(len(step) if before else 0),n));self.near(ueanim.read(now)["tracks"][1]["rotation"],new[4,"rotation"])
    def test_what_is_refused(self):
        for b,why in ((b"nothing"*40,"no movement"),(own().replace(b"AnimCompress_Per",b"ACL_Compress_Per",1)[:-40],"ACL")):
            with self.assertRaisesRegex(ValueError,why):ueanim.read(b)
        for new,why in (({(7,"rotation"):[(0.0,(0,0,0,1))]},"no track"),({(0,"rotation"):[(0.0,(0,0,0,0))]},"none"),({(0,"translation"):[(0.0,(math.nan,0,0))]},"none"),({(0,"translation"):[(0.0,(1,0,0)),(1.5,(1,0,0)),(4.0,(1,0,0))]},"between")):
            with self.assertRaisesRegex(ValueError,why):ueanim.put(own(),new)
        bad=asset([0],*stream([(PLACE[:-4]+bytes([0,3,2,0]),None)]))
        with self.assertRaisesRegex(ValueError,"times"):ueanim.read(bad)
        with self.assertRaisesRegex(ValueError,"damaged"):ueanim.read(asset([0],[4000,-1],[],PLACE))
    def packed(self,loops=False):
        """The same movement packed with ACL: bone 0 moves and turns, bone 4 only stands, and nothing is said of its size."""
        from reverseforge import acl
        from tests.test_acl import block
        c=acl.Clip(block(2,4 if loops else 5,flags=3<<4|1<<3|1<<2|1<<1|loops<<30));c.set("translation",0,[(float(i),2.0,3.0) for i in range(c.samples)]);c.set("rotation",0,[(0,0,math.sin(i/9),math.cos(i/9)) for i in range(c.samples)]);c.set("rotation",1,[(0,0,1,0)]);b=c.bytes()
        return b"props\x01\x01"+struct.pack("<5i",1,1234,2,0,4)+struct.pack("<i",1)+b"\x07\0\0\0\0\0\0\0"+struct.pack("<2i",len(b),0)+b+text("AnimBoneCompressionCodec_ACL_0")+text("CurveCodec_0")+struct.pack("<2i",0,5)+b"tail"*3
    def test_packed_with_acl(self):
        b=boxed(self.packed());r=ueanim.read(b);self.assertEqual((r["frames"],[t["bone"] for t in r["tracks"]],r["codec"],r["form"]),(5,[0,4],"AnimBoneCompressionCodec_ACL_0","ACL 2.1"));a,c=r["tracks"]
        self.near(a["translation"],[(i,(i,2,3)) for i in range(5)],1e-3);self.assertEqual(c["rotation"],[(0.0,(0.0,0.0,1.0,0.0))]);self.assertIsNone(c["translation"]);self.assertIsNone(a["scale"]);self.assertEqual(ueanim.put(b,{}),b)
        new={(4,"translation"):[(0.0,(1.0,0,0)),(4.0,(5.0,0,0))],(0,"scale"):[(0.0,(2.0,2.0,2.0))]};now=ueanim.put(b,new,grow=ueanim.longer);self.assertIsNotNone(uetex._early(now));x,y=ueanim.read(now)["tracks"]
        self.near(y["translation"],[(i,(1+i,0,0)) for i in range(5)],1e-3);self.assertEqual(x["scale"],[(0.0,(2.0,2.0,2.0))]);self.assertEqual(x["translation"],a["translation"]);self.assertEqual(x["rotation"],a["rotation"])
        with self.assertRaisesRegex(ValueError,"cannot grow"):ueanim.put(b,{(4,k):[(float(i),(i%3,i%2,i,1)[:4 if k=="rotation" else 3]) for i in range(5)] for k in ueanim.KINDS})
        # Something shorter fits where the old one was.
        still=ueanim.put(b,{(0,"translation"):[(0.0,(9.0,9.0,9.0))],(0,"rotation"):[(0.0,(0,0,0,1))]});self.assertEqual(len(still),len(b));self.assertEqual(ueanim.read(still)["tracks"][0]["translation"],[(0.0,(9.0,9.0,9.0))])
        g,facts=ueanim.glb(b,"Walk",self.about());self.assertEqual(facts["kept_as"],"ACL 2.1");self.assertEqual(ueanim.back(b,g),(b,ueanim.back(b,g)[1]));self.assertEqual(ueanim.back(b,g)[1]["state"],"the same")
        bad=bytearray(b);bad[b.index(b"\x11\xac\x11\xac")+30]^=1
        with self.assertRaisesRegex(ValueError,"ACL"):ueanim.read(bytes(bad))
    def test_packed_with_acl_and_ends_where_it_began(self):
        b=boxed(self.packed(True));a=ueanim.read(b);self.assertEqual((a["frames"],len(a["tracks"][0]["translation"])),(5,5));self.assertEqual(a["tracks"][0]["translation"][0][1],a["tracks"][0]["translation"][4][1])
        for last,loops in ((0.0,True),(7.0,False)):
            line=[(float(i),(float(i),0.0,0.0)) for i in range(4)]+[(4.0,(last,0.0,0.0))];now=ueanim.put(b,{(4,"translation"):line},grow=ueanim.longer);r=ueanim.read(now);self.assertEqual(r["frames"],5);self.near(r["tracks"][1]["translation"],line,1e-3);self.near(r["tracks"][0]["translation"],a["tracks"][0]["translation"],3e-3);self.assertEqual(ueanim.find(now)["acl"].loops,loops)
    def about(self,n=5):return {"seconds":2.0,"bones":[{"name":f"b{i}","parent":i-1} for i in range(n)],"rest":[{"translation":[0,0,10],"rotation":[0,0,0,1],"scale":[1,1,1]}]*n,"additive":"AAT_None"}
    def turned(self,g,change):
        """The .glb with the values of its lines changed, as an editor writes it: {(node, path): function of the value}."""
        d,_=gltf._open(g);n,=struct.unpack_from("<I",g,12);data=bytearray(g[28+n:])
        for c in d["animations"][0]["channels"]:
            f=change.get((d["nodes"][c["target"]["node"]]["name"],c["target"]["path"]))
            if f:
                a=d["accessors"][d["animations"][0]["samplers"][c["sampler"]]["output"]];v=d["bufferViews"][a["bufferView"]];w=4 if a["type"]=="VEC4" else 3
                for i in range(a["count"]):at=v.get("byteOffset",0)+4*w*i;struct.pack_into(f"<{w}f",data,at,*f(struct.unpack_from(f"<{w}f",data,at)))
        return g[:28+n]+bytes(data)
    def test_to_an_editor_and_back(self):
        b=boxed(own());g,facts=ueanim.glb(b,"Walk",self.about());self.assertEqual((facts["frames"],facts["bones"],facts["bones_moved"],facts["seconds"]),(5,5,2,2.0));self.assertNotIn("note",facts);m=gltf.motions(g)["Walk"];self.assertEqual(m["b4#4"]["parent"],"b3#3")
        self.near(m["b0#0"]["lines"]["at"][1],[(0,(.01,0,0)),(.5,(.02,0,0)),(2,(.03,0,0))]);self.assertEqual(ueanim.back(b,g)[0],b);self.assertEqual(ueanim.back(b,g)[1]["state"],"the same")
        now,said=ueanim.back(b,self.turned(g,{("b0#0","translation"):lambda v:(v[0],v[1]+1,v[2])}));self.assertEqual([(x["bone"],x["what"]) for x in said["changed"]],[(0,"place")]);a,c=ueanim.read(now)["tracks"];was=ueanim.read(b)["tracks"];self.assertEqual(a["rotation"],was[0]["rotation"]);self.assertEqual(c,was[1]);self.near(a["translation"],[(0,(1,0,100)),(1,(2,0,100)),(2,(2+1/3,0,100)),(3,(2+2/3,0,100)),(4,(3,0,100))],1e-4)
        flat=self.turned(g,{("b4#4","rotation"):lambda v:(1,0,0,0)});now,_=ueanim.back(b,flat);self.near(ueanim.read(now)["tracks"][1]["rotation"],[(0,(-1,0,0,0))])
    def test_a_root_that_is_a_hundred_times_larger(self):
        """The .glb has bones without sizes, like the one of the model, and what comes back counts in the numbers of Unreal again."""
        b=boxed(own());about=self.about();about["rest"]=[{**t,"scale":[100,100,100] if i==0 else [1,1,1.0000001]} for i,t in enumerate(about["rest"])];g,_=ueanim.glb(b,"Walk",about);d=gltf._open(g)[0];self.assertEqual(d["nodes"][0]["name"],"Unreal 2s 0x100");self.assertEqual([round(v,4) for v in d["nodes"][2]["translation"]],[0,10,0]);self.assertEqual([round(v,4) for v in d["nodes"][1]["scale"]],[1,1,1]);self.assertEqual(ueanim.back(b,g)[0],b)
        b=ueanim.put(b,{(4,"translation"):[(0.0,(1.0,0,0)),(4.0,(2.0,0,0))],(0,"scale"):[(0.0,(100.0,)*3)]},grow=ueanim.longer);g,_=ueanim.glb(b,"Walk",about);m=gltf.motions(g)["Walk"];self.near(m["b4#4"]["lines"]["at"][1],[(0,(1,0,0)),(2,(2,0,0))]);self.near(m["b0#0"]["lines"]["scale"][1],[(0,(1,1,1))]);self.assertEqual(ueanim.back(b,g)[0],b)
        now,_=ueanim.back(b,self.turned(g,{("b4#4","translation"):lambda v:(v[0]+1,0,0),("b0#0","scale"):lambda v:(2,2,2)}));a,c=ueanim.read(now)["tracks"];self.near(c["translation"],[(i,(2+i/4,0,0)) for i in range(5)],1e-5);self.near(a["scale"],[(0,(200,200,200))],1e-3)
    def test_what_does_not_come_back(self):
        b=boxed(own());g,_=ueanim.glb(b,"Walk",self.about())
        with self.assertRaisesRegex(ValueError,"fewer bones"):ueanim.glb(b,"Walk",self.about(3))
        for x,y,why in ((b"Unreal 2s",b"Elsewhere",""),(b"#0",b"_0","") ,(b"#",b"_","No bone")):
            z=g.replace(x,y)
            if x==b"#0":self.assertEqual(ueanim.back(b,z)[1]["not_in_the_glb"],1);continue
            with self.assertRaisesRegex(ValueError,why or "how long"):ueanim.back(b,z)
        long=g.replace(b"Unreal 2s",b"Unreal 1s");
        with self.assertRaisesRegex(ValueError,"longer"):ueanim.back(b,long)
        self.assertIn("note",ueanim.glb(b,"Walk",{**self.about(),"additive":"AAT_LocalSpaceBase"})[1])
if __name__=="__main__":unittest.main()
