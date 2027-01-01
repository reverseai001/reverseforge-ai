"""Movements packed with ACL: blocks of our own. What ACL itself makes of them is checked by scripts/pilot-acl.py."""
import math
import random
import struct
import unittest
from reverseforge import acl

def block(tracks,samples,starts=(0,),version=10,flags=3<<4|1<<3|1<<2|1<<1|1<<9,rate=30.0):
    """A block in which every bone is at rest, made by hand."""
    n=len(starts);words=(tracks+15)//16;scale=flags&1;heads=52+(4*(n+1) if n>1 else 0);a=heads+16*n;c=a+4*words*(3 if scale else 2)
    body=struct.pack("<13I",n,0,0,0,0,0,0,0,acl.NONE,heads,a,c,c)+(struct.pack(f"<{n+1}I",*starts,acl.NONE) if n>1 else b"")+struct.pack("<4I",0,0,0,c)*n+bytes(c-a)+bytes(15)
    head=acl.TAG+struct.pack("<HBBIIfI",version,0,12,tracks,samples,rate,flags);return struct.pack("<2I",32+len(body),acl.check(head+body))+head+body
def turn(r,big=3):
    v=[r.gauss(0,1) for _ in range(4)];q=math.sqrt(sum(x*x for x in v));return tuple(x/q for x in v)
def smooth(r,n,k):
    a=[(r.uniform(.2,1),r.uniform(.01,.2),r.uniform(0,6)) for _ in range(4)]
    if k=="rotation":
        out=[]
        for i in range(n):v=[p*math.sin(f*i+s) for p,f,s in a];v[3]=1+abs(v[3]);q=math.sqrt(sum(x*x for x in v));out.append(tuple(x/q for x in v))
        return out
    return [tuple((20 if k=="translation" else .2)*p*math.sin(f*i+s)+(1 if k=="scale" else 0) for p,f,s in a[:3]) for i in range(n)]
def near(test,a,b,k,slack=3):
    test.assertEqual(len(a),len(b))
    for v,w in zip(a,b):
        if k=="rotation" and sum(x*y for x,y in zip(v,w))<0:w=tuple(-x for x in w)
        for x,y in zip(v[:3],w[:3]):test.assertLessEqual(abs(x-y),slack*acl.CLOSE[k])
        if k=="rotation":test.assertLess(abs(v[3]-w[3]),5e-3)
class Acl(unittest.TestCase):
    def test_rest(self):
        c=acl.Clip(block(5,40));self.assertEqual((c.tracks,c.samples),(5,40));self.assertEqual(c.line("rotation",4),[(0,0,0,1)]);self.assertEqual(c.line("scale",0),[(1,1,1)]);self.assertEqual(c.bytes(),block(5,40))
        self.assertIsNone(acl.Clip(block(5,40,flags=3<<4|1<<3|1<<2|1<<1)).line("translation",1))
    def test_there_and_back(self):
        r=random.Random(4)
        for version in (7,10):
            for starts in ((0,),(0,16,32,48,63)):
                for form in (3<<4|12,3<<4,2<<4,0,2<<4|8):
                    c=acl.Clip(block(19,80,starts,version,form|2|1<<9));want={}
                    for i in range(19):
                        for k in acl.KINDS:
                            how=r.random()
                            if how<.25:continue
                            want[k,i]=smooth(r,80,k) if how<.7 else [turn(r) if k=="rotation" else tuple(r.uniform(-50,50) for _ in range(3))]*(80 if how<.8 else 1);c.set(k,i,want[k,i])
                    b=c.bytes();d=acl.Clip(b);self.assertEqual(d.bytes(),b)
                    for (k,i),line in want.items():got=d.line(k,i);near(self,got*(len(line) if len(got)==1 else 1),line*(len(got) if len(line)==1 else 1),k)
                    # One line more, and every other one keeps all its bits.
                    before={(k,i):d.line(k,i) for k in acl.KINDS for i in range(19)};new=smooth(r,80,"translation");d.set("translation",7,new);e=acl.Clip(d.bytes());near(self,e.line("translation",7),new,"translation")
                    for x,v in before.items():
                        if x!=("translation",7):self.assertEqual(e.line(*x),v)
    def test_a_stretch_that_stands_still(self):
        c=acl.Clip(block(1,32,(0,16)));line=[(1.0,2.0,3.0)]*16+[(1.0+i,2.0,3.0) for i in range(16)];c.set("translation",0,line);near(self,acl.Clip(c.bytes()).line("translation",0),line,"translation")
        part=c.move["translation",0][1];part[0][:]=[0,struct.pack("<3H",0,0,0),[0]*16];near(self,acl.Clip(c.bytes()).line("translation",0),line,"translation")
    def test_pictures_left_out(self):
        b=block(2,32,(0,16));c=acl.Clip(b);line=[(float(i),2.0*(i==5),3.0) for i in range(32)]
        c.keep[0]=[0,4,5,6,15];c.keep[1]=[0,15];c.set("translation",0,line);self.assertTrue(any(len(k)<16 for k in c.keep));c.flags|=1<<10;b=c.bytes();d=acl.Clip(b);self.assertEqual(d.keep,[[0,4,5,6,15],[0,15]]);self.assertEqual(d.bytes(),b);near(self,d.line("translation",0),line,"translation")
        # A line that bends where pictures are missing brings them back, and the other line still shows the same.
        new=[(0.0,float(i%3),0.0) for i in range(32)];before=d.line("translation",0);d.set("translation",1,new);self.assertEqual([len(k) for k in d.keep],[16,16]);e=acl.Clip(d.bytes());near(self,e.line("translation",1),new,"translation");near(self,e.line("translation",0),before,"translation")
    def test_large_and_fine(self):
        c=acl.Clip(block(1,30));line=[(1e6*i,1e-3*i,-1e6*i) for i in range(30)];c.set("translation",0,line);got=acl.Clip(c.bytes()).line("translation",0)
        for v,w in zip(got,line):
            for x,y in zip(v,w):self.assertEqual(x,struct.unpack("<f",struct.pack("<f",y))[0])
    def test_found_in_an_asset(self):
        b=block(3,10);self.assertEqual(acl.find(b"abc"+acl.TAG+bytes(90)+b+b"rest"),(97,97+len(b)));self.assertIsNone(acl.find(b"abc"+b[:-1]))
    def test_refused(self):
        b=block(3,10);bad=bytearray(b);bad[60]^=1
        for x,say in ((bytes(bad),"check sum"),(b[:50],"no movement"),(block(3,10,version=13),"version"),(block(3,10,flags=3<<4|1<<8),"database"),(block(3,10,flags=5<<4),"form"),(block(3,10,(0,12)),"damaged")):
            with self.assertRaisesRegex(ValueError,say):acl.Clip(x)
        c=acl.Clip(b)
        for line,say in (([(0,0,0)]*4,"number of pictures"),([(0,0,float("nan"))],"none")):
            with self.assertRaisesRegex(ValueError,say):c.set("translation",0,line)
        with self.assertRaisesRegex(ValueError,"turn"):c.set("rotation",0,[(0,0,0,0)])
    def test_damage_is_an_error_and_nothing_else(self):
        r=random.Random(1);c=acl.Clip(block(9,40,(0,20)))
        for i in range(9):c.set("rotation",i,smooth(r,40,"rotation"));c.set("translation",i,smooth(r,40,"translation"))
        b=c.bytes()
        for _ in range(400):
            x=bytearray(b)
            for _ in range(r.randint(1,4)):x[r.randrange(8,len(x))]=r.randrange(256)
            x=bytes(x[:4])+struct.pack("<I",acl.check(x[8:]))+bytes(x[8:])
            try:d=acl.Clip(x);[d.line(k,i) for k in acl.KINDS for i in range(min(d.tracks,20))]
            except ValueError:pass
if __name__=="__main__":unittest.main()
