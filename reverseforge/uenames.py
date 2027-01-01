"""Lists of properties of Unreal Engine (.usmap): read, and written with a class that has fewer of them.

Most published games leave the names of the properties out of their files: an object only says which places of its class it fills. The list says what each place is. A game whose
program is not at hand can often be read with the list of a version close to its own, if the few properties that came later are taken out of it.
Only lists that are not compressed are read, which is how marauder writes them. The form of the file is the one that CUE4Parse (Apache-2.0) documents by its reader."""
import struct

KINDS=("Byte","Bool","Int","Float","Object","Name","Delegate","Double","Array","Struct","Str","Text","Interface","MulticastDelegate","WeakObject","LazyObject","AssetObject","SoftObject","UInt64","UInt32","UInt16","Int64","Int16","Int8","Map","Set","Enum","FieldPath","Optional","Utf8Str","AnsiStr")
# {(version of a list, version of a game): {class: properties that the game does not have}}. Only what was measured (scripts/study-unreal-names.py, one public game of 5.0).
LATER={("5.1","5.0"):{"SkeletalMesh":("MinQualityLevelLOD",),"AnimSequenceBase":("bLoop",)}}
class List:
    def __init__(self,b):
        try:self._open(b)
        except (struct.error,IndexError) as e:raise ValueError("This list of properties is damaged") from e
    def _open(self,b):
        if b[:2]!=b"\xc4\x30":raise ValueError("This is no list of properties of Unreal (.usmap)")
        v=b[2];at=3
        if v>5:raise ValueError("This list of properties is newer than this program")
        if v>=1:
            at+=4
            if struct.unpack_from("<I",b,3)[0]:
                if v>=5:
                    at+=10;n,=struct.unpack_from("<i",b,at);at+=4+(n if n>=0 else -2*n)
                n,=struct.unpack_from("<I",b,at+8);at+=12+20*n+4
        way,packed,size=struct.unpack_from("<BII",b,at);at+=9
        if way or packed!=size:raise ValueError("This list of properties is compressed. Only one that is not can be read here")
        if at+size!=len(b):raise ValueError("This list of properties is damaged")
        self.before=b[:at-8];b=b[at:];self.b=b;self.names=[];at=4
        for _ in range(struct.unpack_from("<I",b)[0]):
            n=struct.unpack_from("<H",b,at)[0] if v>=2 else b[at];at+=2 if v>=2 else 1;self.names.append(b[at:at+n].decode("utf-8","replace"));at+=n
        for _ in range(struct.unpack_from("<I",b,at)[0]+0*(at:=at+4)):
            at+=4;n=struct.unpack_from("<H",b,at)[0] if v>=3 else b[at];at+=(2 if v>=3 else 1)+n*(12 if v>=4 else 4)
        self.front=b[:at];n,=struct.unpack_from("<I",b,at);at+=4;self.classes={};self.order=[]
        for _ in range(n):
            name,above,count,kept=struct.unpack_from("<iiHH",b,at);at+=12;rows=[]
            for _ in range(kept):
                begin=at;place,times,word=struct.unpack_from("<HBi",b,at);kind,at=self._kind(at+7);rows.append({"place":place,"times":times,"name":self._name(word),"kind":kind,"_":b[begin+2:at]})
            key=self._name(name);self.order.append(key);self.classes[key]={"above":self._name(above),"count":count,"rows":rows,"_":(name,above)}
        self.behind=b[at:]
    def _name(self,i):return self.names[i] if 0<=i<len(self.names) else None
    def _kind(self,at):
        k=self.b[at];at+=1;name=KINDS[k] if k<len(KINDS) else str(k)
        if name=="Enum":inner,at=self._kind(at);return f"Enum {self._name(struct.unpack_from('<i',self.b,at)[0])} in {inner}",at+4
        if name=="Struct":return f"Struct {self._name(struct.unpack_from('<i',self.b,at)[0])}",at+4
        if name in ("Array","Set","Optional"):inner,at=self._kind(at);return f"{name} of {inner}",at
        if name=="Map":a,at=self._kind(at);c,at=self._kind(at);return f"Map of {a} to {c}",at
        return name,at
    def places(self,name):
        """What every place of a class is, its own first and then those of the class above: [(class, property, kind)]."""
        out=[];seen=set()
        while name in self.classes and name not in seen:
            seen.add(name);c=self.classes[name];own=[(name,None,None)]*c["count"]
            for r in c["rows"]:
                for i in range(r["times"]):
                    if r["place"]+i<len(own):own[r["place"]+i]=(name,r["name"],r["kind"])
            out+=own;name=c["above"]
        return out
    def without(self,drop):
        """The list as a file again. drop: {class: names of properties that it does not have}; the places behind each one move up."""
        out=bytearray()
        for name in self.order:
            c=self.classes[name];gone=set(drop.get(name,()));miss=gone-{r["name"] for r in c["rows"]}
            if miss:raise ValueError(f"{name} has no such property in this list: "+", ".join(sorted(miss)))
            away=[p for r in c["rows"] if r["name"] in gone for p in range(r["place"],r["place"]+r["times"])];rows=[r for r in c["rows"] if r["name"] not in gone]
            out+=struct.pack("<iiHH",*c["_"],c["count"]-len(away),len(rows))+b"".join(struct.pack("<H",r["place"]-sum(a<r["place"] for a in away))+r["_"] for r in rows)
        if set(drop)-set(self.order):raise ValueError("This list has no class "+", ".join(sorted(set(drop)-set(self.order))))
        body=self.front+struct.pack("<I",len(self.order))+bytes(out)+self.behind;return self.before+struct.pack("<II",len(body),len(body))+body
def fitted(b,theirs,ours):
    """The list of one version of Unreal as a game of another version needs it, or None when that was never measured. Models without bones are read the same with both."""
    if theirs==ours:return b
    drop=LATER.get((theirs,ours));return List(b).without(drop) if drop else None
def filled(b,at):
    """(the places of its class that an object fills, those of them that hold nothing but zero, where the values begin)."""
    out=[];zero=[];place=0;bits=[]
    while True:
        n,=struct.unpack_from("<H",b,at);at+=2;place+=n&127;many=n>>9;here=range(place,place+many);out+=here;place+=many
        if n&128:bits+=here
        if n&256:break
        if len(out)>4096:raise ValueError("This object does not say which properties it has")
    if bits:
        size=1 if len(bits)<=8 else 2 if len(bits)<=16 else (len(bits)+31)//32*4;mask=int.from_bytes(b[at:at+size],"little");at+=size;zero=[p for i,p in enumerate(bits) if mask>>i&1]
    return out,zero,at
