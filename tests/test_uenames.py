"""Lists of properties of Unreal (.usmap), made here by hand."""
import random,struct,unittest
from reverseforge import uenames

K=uenames.KINDS.index
def usmap(version=3,classes=None,method=0):
    """classes: [(name, class above, number of places, [(place, times, property, bytes of its kind)])]"""
    words=["","E_Own","One","Two","FrameRate"];word=lambda w:words.index(w) if w in words else words.append(w) or len(words)-1;i=lambda w:struct.pack("<i",word(w));bare=lambda k:bytes([K(k)])
    if classes is None:classes=[("SkeletalMesh","StreamableRenderAsset",7,[(0,1,"Skeleton",bare("Object")),(1,1,"LODInfo",bare("Array")+bare("Struct")+i("FrameRate")),(2,1,"MinQualityLevelLOD",bare("Struct")+i("FrameRate")),(3,2,"Pair",bare("Int")),(6,1,"Sockets",bare("Map")+bare("Name")+bare("Enum")+bare("Byte")+i("E_Own"))]),
        ("StreamableRenderAsset",None,2,[(1,1,"NeverStream",bare("Bool"))]),("AnimSequenceBase",None,3,[(0,1,"SequenceLength",bare("Float")),(1,1,"bLoop",bare("Bool")),(2,1,"RawCurveData",bare("Struct")+i("FrameRate"))])]
    rows=b""
    for name,above,count,props in classes:
        rows+=i(name)+(i(above) if above else struct.pack("<i",-1))+struct.pack("<HH",count,len(props))
        for place,times,p,kind in props:rows+=struct.pack("<HB",place,times)+i(p)+kind
    enum=i("E_Own")+(struct.pack("<H",2) if version>=3 else b"\2")+b"".join((struct.pack("<Q",n) if version>=4 else b"")+i(w) for n,w in enumerate(("One","Two")))
    body=struct.pack("<I",len(words))+b"".join((struct.pack("<H",len(w)) if version>=2 else bytes([len(w)]))+w.encode() for w in words)+struct.pack("<I",1)+enum+struct.pack("<I",len(classes))+rows
    return b"\xc4\x30"+bytes([version])+(bytes(4) if version else b"")+struct.pack("<BII",method,len(body),len(body))+body
class Names(unittest.TestCase):
    def test_every_form_is_the_same_when_nothing_leaves_it(self):
        for v in range(6):
            with self.subTest(v):b=usmap(v);l=uenames.List(b);self.assertEqual(l.without({}),b);self.assertEqual([x[1] for x in l.places("SkeletalMesh")],["Skeleton","LODInfo","MinQualityLevelLOD","Pair","Pair",None,"Sockets",None,"NeverStream"]);self.assertEqual(l.places("SkeletalMesh")[6][2],"Map of Name to Enum E_Own in Byte")
    def test_a_property_leaves_and_those_behind_it_move_up(self):
        b=usmap();now=uenames.List(uenames.fitted(b,"5.1","5.0"));self.assertEqual([x[1] for x in now.places("SkeletalMesh")],["Skeleton","LODInfo","Pair","Pair",None,"Sockets",None,"NeverStream"]);self.assertEqual([x[1] for x in now.places("AnimSequenceBase")],["SequenceLength","RawCurveData"])
        two=uenames.List(uenames.List(b).without({"SkeletalMesh":["Pair"]}));self.assertEqual([x[1] for x in two.places("SkeletalMesh")][:5],["Skeleton","LODInfo","MinQualityLevelLOD",None,"Sockets"])
        self.assertEqual(uenames.fitted(b,"5.1","5.1"),b);self.assertIsNone(uenames.fitted(b,"5.4","5.0"))
        for drop in ({"SkeletalMesh":["Nothing"]},{"Nothing":["Skeleton"]}):
            with self.assertRaises(ValueError):uenames.List(b).without(drop)
    def test_damaged_lists_are_refused(self):
        b=usmap();r=random.Random(3)
        for bad,why in ((usmap(6),"newer"),(usmap(method=2),"compressed"),(b"PK"+b[2:],"no list"),(b[:-1],"damaged")):
            with self.assertRaisesRegex(ValueError,why):uenames.List(bad)
        for _ in range(600):
            x=bytearray(b);x[r.randrange(len(x))]=r.randrange(256)
            try:uenames.List(bytes(x))
            except ValueError:pass
    def test_what_an_object_fills(self):
        # two places from 0, then from 5 three with a mark for each that is zero
        b=struct.pack("<HH",2<<9,3|128|256|3<<9)+b"\x05value";self.assertEqual(uenames.filled(b,0),([0,1,5,6,7],[5,7],5))
        with self.assertRaises(struct.error):uenames.filled(b[:2],0)
