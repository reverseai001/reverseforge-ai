"""The vertices of a model inside a cooked asset of Unreal Engine 4.19 and later: found, numbered for an editor, and put back in the same places.

An asset keeps each level of a model as lists that tell their own length: places, then normals with tangents, then uv, and the numbers of the faces in front of them or behind.
As with textures (uetex.py) nothing is guessed from a version: a list has to close where the next one begins, or it is not taken. What goes back has the same vertices and faces,
so no table of the asset changes. Unreal counts centimetres with z up, a .glb metres with y up.

A model of Nanite is refused: what the game shows of it are clusters packed in another place, and these lists are only its stand-in. The layout was worked out from the bytes
of public samples; CUE4Parse (Apache-2.0) reads the same lists and is held against this from outside. No code of it is here."""
import json
import math
import re
import struct
from . import gltf,nif,ueskin

_LIST=re.compile(rb"(?s)(?=\x0c\0\0\0(....)\x0c\0\0\0\1)");MOST=3_000_000
_two=lambda b,at:struct.unpack_from("<II",b,at)
NANITE="This model is one of Nanite. The game shows its packed clusters, and only the stand-in could be changed here"
def _index(b,at):
    """(faces, the end) of the numbers behind the lists of a static mesh: colors that may be there, then the numbers."""
    step,count=_two(b,at+2);at+=10
    if count:
        size,n=_two(b,at)
        if size!=4 or n!=count or step!=4:return None
        at+=8+4*n
    wide,one,n=struct.unpack_from("<3I",b,at);return _faces(b,at+12,n,4 if wide else 2) if wide<2 and one==1 else None
def _faces(b,at,n,size):
    count=n//size
    return struct.unpack_from(f"<{count}{'I' if size==4 else 'H'}",b,at) if n and not n%size and not count%3 and at+n<=len(b) else None
def _before(b,end):
    """The numbers in front of the places, as a mesh with bones has them: size, size, count, numbers."""
    for size in (2,4):
        for n in range(3,min(3*MOST,(end-9)//size)+1,3):
            at=end-size*n
            if b[at-4:at]==n.to_bytes(4,"little") and b[at-9:at-4]==bytes([size,size,0,0,0]):return _faces(b,at,size*n,size)
    return None
class Level:
    """One level of the model. What nif._back and nif._same ask of a shape: at, uv, normals, faces, tangents, as_uv and put; places in metres with y up."""
    bones=();skin=None;colors=();places={"place":(0,"3f")}
    def __init__(self,b,at):
        self.count=n=_two(b,at+4)[0];self.start=at;self.place=at+16;at=self.place+12*n
        if not 3<=n<=MOST or at+34>len(b):raise ValueError("no list")
        self.sets,again,full,high=struct.unpack_from("<4I",b,at+2);size,many=_two(b,at+18);self.wide=16 if high else 8;self.turn=at+26
        if again!=n or not 1<=self.sets<=8 or full>1 or high>1 or size!=self.wide or many!=n:raise ValueError("no list")
        at=self.turn+n*size;size,many=_two(b,at);self.map=at+8;self.whole=full
        # An odd number of sets may get one more vertex.
        if size!=(8 if full else 4) or many not in (n*self.sets,(n+1)*self.sets):raise ValueError("no list")
        at=self.end=self.map+size*many
        if at+22>len(b):raise ValueError("no list")
        self.step=size*self.sets;numbers=_index(b,at) or _before(b,self.start)
        if not numbers or max(numbers)>=n:raise ValueError("no faces")
        raw=list(struct.iter_unpack("<3f",b[self.place:self.place+12*n]));self.box=_box(raw);self.at=[_out(p) for p in raw];form=self._form="<4h" if high else "<4b";top=self._top=32767 if high else 127;half=self.wide//2;t=b[self.turn:self.turn+n*self.wide]
        both=list(struct.iter_unpack(form,t));self.old=False
        far=lambda rows:sum(abs(math.hypot(*x[:3])/top-1)>.05 for x in rows)
        if far(both[1::2])>n//50:
            # Up to 4.19 the numbers ran from 0 to 255.
            if high:raise ValueError("no normals")
            both=[tuple(x-128 for x in p) for p in struct.iter_unpack("<4B",t)];self.old=True
            if far(both[1::2])>n//50:raise ValueError("no normals")
        self.normals=[gltf._unit((x[0],x[2],x[1])) for x in both[1::2]];self.tangents=both[0::2];self.sign=[x[3] for x in both[1::2]];self.uv=[struct.unpack_from("<2f" if full else "<2e",b,self.map+i*self.step) for i in range(n)]
        # An editor sees vertices with the same place, normal and uv as one: the first of them stands for all. What else they differ in, such as a second uv, stays with each.
        # The reader that writes the .glb keeps 8 bits of each number of a normal, so what differs in finer steps is one there. A zero may carry a sign, which nobody sees.
        first={};self.twins={};keep=[];self.seen=[tuple((v if top==127 else int((v+32768)/257))+(128 if top==127 else 0) for v in x[:3]) for x in both[1::2]]
        for i in range(n):
            j=first.setdefault((tuple(raw[i]),self.seen[i],tuple(0.0 if v!=v else v for v in self.uv[i])),i);keep.append(j);self.twins.setdefault(j,[]).append(i)
        self.seen=[gltf._unit((x/127.5-1,z/127.5-1,y/127.5-1)) for x,y,z in self.seen]
        self.faces=[tuple(keep[i] for i in numbers[k:k+3]) for k in range(0,len(numbers),3)];self.first=keep;self.half=half
    def as_uv(self,v):f="<2f" if self.whole else "<2e";return struct.unpack(f,struct.pack(f,*v))
    def put(self,todo,b,at=None):
        for i,x in todo.items():
            for i in self.twins.get(i,()):
                if "at" in x:struct.pack_into("<3f",b,self.place+12*i,*_in(x["at"]))
                if "uv" in x:struct.pack_into("<2f" if self.whole else "<2e",b,self.map+self.step*i,*x["uv"])
                spot=self.turn+self.wide*i
                if "normal" in x:self._pack(b,spot+self.half,x["normal"])
                if "tangent" in x and any(self.tangents[i][:3]):
                    self._pack(b,spot,x["bi"]);n=x.get("normal") or self.normals[i];u,v=x["bi"],x["tangent"]
                    # Which side the third direction points to stands behind the normal. y and z are exchanged here, and with them the side.
                    side=(n[1]*u[2]-n[2]*u[1])*v[0]+(n[2]*u[0]-n[0]*u[2])*v[1]+(n[0]*u[1]-n[1]*u[0])*v[2];last=-self._top if side>0 else self._top
                    if abs(side)>.1:struct.pack_into("<h" if self.wide==16 else "<B" if self.old else "<b",b,spot+self.wide-self.half//4,last+(128 if self.old else 0))
    def _pack(self,b,at,v):
        x=[max(-self._top,min(self._top,round(c*self._top))) for c in (v[0],v[2],v[1])]
        struct.pack_into("<3h" if self.wide==16 else "<3B" if self.old else "<3b",b,at,*([c+128 for c in x] if self.old else x))
_out=lambda p:(p[0]/100,p[2]/100,p[1]/100);_in=lambda p:(p[0]*100,p[2]*100,p[1]*100)
def _box(rows):
    lo=[min(p[i] for p in rows) for i in range(3)];hi=[max(p[i] for p in rows) for i in range(3)];return [(a+b)/2 for a,b in zip(lo,hi)]+[(b-a)/2 for a,b in zip(lo,hi)]
def nanite(b):
    """Whether pages of Nanite lie in this asset: a length, and then the mark with which its first page begins."""
    return any(m.start()>=4 and 256<=(n:=_two(b,m.start()-4)[0]) and m.start()+n<=len(b) for m in re.finditer(rb"NF",b[:-4]))
def levels(parts):
    """[(end of the file, Level)] of an asset: {end: content}."""
    out=[]
    for end in (".uasset",".uexp",".ubulk"):
        b=parts.get(end,b"");at=0
        while m:=_LIST.search(b,at):
            at=m.start()+1
            try:x=Level(b,m.start())
            except (ValueError,struct.error,OverflowError):continue
            out.append((end,x));at=x.map
    return out
def _doc(glb):n,=struct.unpack_from("<I",glb,12);return json.loads(glb[20:20+n]),bytearray(glb[28+n:])
def _unsized(d,data):
    """Bones without a size of their own, each where it stood and turned as it was. Unreal often keeps a root that is a hundred times larger; Blender drops the size of a bone at rest, and the
    whole model would shrink around it. What a skin does to a point stays the same."""
    nodes=d.get("nodes",[]);up={c:i for i,x in enumerate(nodes) for c in x.get("children",())};joints={j for k in d.get("skins",[]) for j in k["joints"]}
    if not any(abs(v-1)>1e-4 for j in joints for v in nodes[j].get("scale",(1,1,1))) and not any("matrix" in nodes[j] for j in joints):return
    world=gltf._worlds(nodes,up);old=[world(i) for i in range(len(nodes))];now=list(old);new={}
    for j in joints:
        t=gltf.placed({"matrix":old[j]})
        if t is None:return  # mirrored or bent: nothing that a turn and a place can say
        now[j]=gltf._own({"translation":t[0],"rotation":t[1]})
    for i in range(len(nodes)):
        if i not in joints and up.get(i) not in joints:continue
        t=gltf.placed({"matrix":gltf.times(gltf.back(now[up[i]]),now[i]) if i in up else now[i]})
        if t is None or i in joints and any(abs(v-1)>1e-3 for v in t[2]):return
        new[i]={"translation":list(t[0]),"rotation":list(t[1]),**({} if i in joints else {"scale":list(t[2])})}
    for k in d["skins"]:
        i=k.get("inverseBindMatrices");rest=[gltf.SAME]*len(k["joints"])
        if i is not None:a=d["accessors"][i];v=d["bufferViews"][a["bufferView"]];off=v.get("byteOffset",0)+a.get("byteOffset",0);step=v.get("byteStride") or 64;rest=[struct.unpack_from("<16f",data,off+step*n) for n in range(a["count"])]
        fresh=b"".join(struct.pack("<16f",*gltf.times(gltf.back(now[j]),gltf.times(old[j],m))) for j,m in zip(k["joints"],rest));data+=bytes(-len(data)%4);d["bufferViews"].append({"buffer":0,"byteOffset":len(data),"byteLength":len(fresh)});data+=fresh;d["accessors"].append({"bufferView":len(d["bufferViews"])-1,"componentType":5126,"count":len(k["joints"]),"type":"MAT4"});k["inverseBindMatrices"]=len(d["accessors"])-1
    for i,x in new.items():
        for key in ("matrix","translation","rotation","scale"):nodes[i].pop(key,None)
        nodes[i].update(x)
def number(glb,parts):
    """The same .glb, and beside each vertex its number in the asset. None when not every vertex is found in one level of it."""
    d,data=_doc(glb);rows=[];_unsized(d,data)
    for m in d.get("meshes",[]):rows+=[p["attributes"] for p in m["primitives"] if p["attributes"] not in rows]
    whose=[(p,rows.index(p["attributes"])) for m in d.get("meshes",[]) for p in m["primitives"]]
    def column(i,k):
        a=d["accessors"][i];v=d["bufferViews"][a["bufferView"]];step=v.get("byteStride") or 4*k;off=v.get("byteOffset",0)+a.get("byteOffset",0)
        if a["componentType"]!=5126:raise ValueError("Numbers of another kind in this .glb")
        return [struct.unpack_from(f"<{k}f",data,off+step*i) for i in range(a["count"])]
    want=[(column(a["POSITION"],3),column(a["TEXCOORD_0"],2) if "TEXCOORD_0" in a else None,column(a["NORMAL"],3) if "NORMAL" in a else None) for a in rows];faces=sum(d["accessors"][p["indices"]]["count"]//3 for m in d["meshes"] for p in m["primitives"])
    for _,s in levels(parts):
        if abs(len(s.faces)-faces)>len(s.faces)//10:continue
        by={};said=[]
        for i,p in enumerate(s.at):
            if s.first[i]==i:by.setdefault(tuple(round(v,5) for v in p),[]).append(i)
        for at,uv,normals in want:
            mine=[]
            for k,p in enumerate(at):
                best=None
                # A number may lie on the edge of rounding: then it is in the cell beside it.
                for key in {tuple(round(v+e*4e-6,5) for v,e in zip(p,(x,y,z))) for x in (0,1,-1) for y in (0,1,-1) for z in (0,1,-1)}:
                    for i in by.get(key,()):
                        far=math.dist(p,s.at[i])+(math.dist(uv[k],s.uv[i]) if uv else 0)*4+(math.dist(normals[k],s.seen[i])*.1 if normals else 0)
                        if best is None or far<best[0]:best=(far,i)
                if best is None or best[0]>.02:mine=None;break
                mine.append(best[1])
            if mine is None:break
            said.append(mine)
        else:
            for a,mine in zip(rows,said):
                data+=bytes(-len(data)%4);d["bufferViews"].append({"buffer":0,"byteOffset":len(data),"byteLength":4*len(mine),"target":34962});data+=struct.pack(f"<{len(mine)}f",*mine)
                d["accessors"].append({"bufferView":len(d["bufferViews"])-1,"componentType":5126,"count":len(mine),"type":"SCALAR"});a["_RF_VERTEX"]=len(d["accessors"])-1
                if "NORMAL" in a:
                    # The normals as the asset has them: the reader before this one rounded them, and that would come back as a change.
                    d["bufferViews"].append({"buffer":0,"byteOffset":len(data),"byteLength":12*len(mine),"target":34962});data+=b"".join(struct.pack("<3f",*s.normals[i]) for i in mine)
                    d["accessors"].append({"bufferView":len(d["bufferViews"])-1,"componentType":5126,"count":len(mine),"type":"VEC3"});a["NORMAL"]=len(d["accessors"])-1
            for p,k in whose:p["attributes"]=rows[k]
            data+=bytes(-len(data)%4);d["buffers"]=[{"byteLength":len(data)}];j=json.dumps(d,ensure_ascii=False,separators=(",",":")).encode();j+=b" "*(-len(j)%4)
            return struct.pack("<4sII",b"glTF",2,28+len(j)+len(data))+struct.pack("<I4s",len(j),b"JSON")+j+struct.pack("<I4s",len(data),b"BIN\0")+bytes(data)
    return None
def _boxes(b,old,new,lists=()):
    """How often the size of the model stands in the asset; each one is made as large as it has to be now. lists: where the vertices lie, which are no sizes.

    The size is a middle, half of each side and a radius. Among the named values of an asset of Unreal 5 a middle of zero is left out, and 01 05 in front of the
    rest says so: what lies before it belongs to others, even if it reads as a number near zero. No room is there for another middle, so such a box grows to both sides."""
    import numpy as np
    n=0;size=max(old[3:]);tight=2e-6*size
    for form,w in (("<f8",8),("<f4",4)):
        kind=form[1:].replace("f8","d").replace("f4","f")
        for phase in range(w):
            a=np.frombuffer(bytes(b),form,(len(b)-phase)//w,phase)
            if len(a)<4:continue
            with np.errstate(all="ignore"):
                fits=np.ones(len(a)-3,bool)
                for i,v in enumerate(old[3:]):fits&=np.abs(a[i:len(a)-3+i]-v)<=1e-4*size
                r=a[3:];fits&=(r>=size*.999)&(r<=math.hypot(*old[3:])*1.001)
            for i in np.nonzero(fits)[0].tolist():
                at=phase+w*i;radius=float(a[i+3])
                if any(s<=at<e for s,e in lists):continue
                if w==8 and b[at-2:at]==b"\x01\x05":
                    if any(abs(v)>1e-4*size for v in old[:3]):continue
                    half=[abs(m)+h for m,h in zip(new[:3],new[3:])] if new else None
                    if new:struct.pack_into("<4d",b,at,*half,max(radius,math.hypot(*half)))
                elif at>=3*w and all(abs(x-v)<=(1e-4*size if abs(v)>1e-3*size else tight) for x,v in zip(struct.unpack_from("<3"+kind,b,at-3*w),old)):
                    if new:struct.pack_into("<7"+kind,b,at-3*w,*new,max(radius,math.hypot(*new[3:])))
                else:continue
                n+=1
    # Values that carry their names stand apart, each behind its own size: 24 bytes for the middle and the sides, 8 for the radius.
    tag=b"\x18\0\0\0\x08";at=-1
    while (at:=b.find(tag,at+1))>=0:
        if at+29>len(b) or any(abs(x-v)>1e-4*size for x,v in zip(struct.unpack_from("<3d",b,at+5),old[3:])):continue
        o=b.rfind(tag,max(0,at-90),at-23);mid=o>=0 and all(abs(x-v)<=1e-4*size for x,v in zip(struct.unpack_from("<3d",b,o+5),old));r=next((k for k in range(at+34,min(at+90,len(b)-8)) if b[k-5:k-1]==b"\x08\0\0\0" and size*.999<=struct.unpack_from("<d",b,k)[0]<=math.hypot(*old[3:])*1.001),None)
        if r is None or not mid and any(abs(v)>1e-4*size for v in old[:3]):continue
        if new:
            half=list(new[3:]) if mid else [abs(m)+h for m,h in zip(new[:3],new[3:])];struct.pack_into("<3d",b,at+5,*half);struct.pack_into("<d",b,r,max(struct.unpack_from("<d",b,r)[0],math.hypot(*half)))
            if mid:struct.pack_into("<3d",b,o+5,*new[:3])
        n+=1
    return n
def _follow(far,old,new,moved):
    """The new places of another level: each vertex goes the way of the nearest one of the first level."""
    size=max(max(p[i] for p in old)-min(p[i] for p in old) for i in range(3)) or 1;cell=size/max(4,min(64,round(len(old)**(1/3))*2));key=lambda p:tuple(int(v//cell) for v in p);grid={}
    for i,p in enumerate(old):grid.setdefault(key(p),[]).append(i)
    out={}
    for i,p in enumerate(far):
        c=key(p);best=None
        for ring in range(130):
            for x in range(-ring,ring+1):
                for y in range(-ring,ring+1):
                    for z in ((-ring,ring) if max(abs(x),abs(y))<ring else range(-ring,ring+1)):
                        for j in grid.get((c[0]+x,c[1]+y,c[2]+z),()):
                            if best is None or (d:=math.dist(p,old[j]))<best[0]:best=(math.dist(p,old[j]),j)
            if best and best[0]<=ring*cell:break
        if best and best[1] in moved:out[i]=tuple(a+b-c for a,b,c in zip(p,new[best[1]],old[best[1]]))
    return out
def put(parts,new):
    """({end: content}, what changed) of an asset with the geometry of a .glb that number() made and an editor changed."""
    if any(nanite(b) for b in parts.values()):raise ValueError(NANITE)
    all_=levels(parts)
    if not all_:raise ValueError("The vertices of this model do not lie in a way that is known here")
    come=gltf.read(new);m={k:[] for k in ("at","uv","normals","colors","numbers","faces","held")};wide=[len(x["at"]) for x in come]
    if not come:raise ValueError("The .glb holds no model")
    # Editors part a model into one mesh for each material. Its vertices know where they belong.
    for k in ("uv","normals","numbers","held"):
        if any(len(x[k])!=n for x,n in zip(come,wide)):
            for x in come:x[k]=[]
    if not come[0]["numbers"]:raise ValueError("The .glb lost the numbers of its vertices (_RF_VERTEX). Export it with its attributes; in Blender: Data, Mesh, Attributes")
    for x in come:
        # In its rest pose every bone says the same about where the model lies. Unreal keeps it unturned.
        ways=list(x["where"].values());size=max(1,*(abs(v) for w in ways for v in w)) if ways else 1
        if any(abs(a-b)>1e-3*size for w in ways[1:] for a,b in zip(ways[0],w)):raise ValueError("The bones of the model stand in another pose than before. Export the model in its rest pose")
        if ways:x["where"]={"":ways[0]};nif._home("model",x,{"":gltf.SAME})
        base=len(m["at"]);m["faces"]+=[tuple(i+base for i in f) for f in x["faces"]]
        for k in ("at","uv","normals","numbers","held"):m[k]+=x[k]
    if not m["at"] or not m["faces"]:raise ValueError("The new model is empty")
    m["loose"]=max(abs(v) for p in m["at"] for v in p)*4e-6;hits=[(end,s,back) for end,s in all_ if (back:=nif._back(s,m)) is not None]
    if not hits:raise ValueError("The new model has other vertices or faces. In an asset of Unreal only the places, uv and normals of the same vertices can change here")
    end,s,back=hits[0];now={k:bytearray(b) for k,b in parts.items()};r=nif._same(None,s,back,now[end])
    try:w=ueskin.change(parts[end],s,back.get("held"),now[end])
    except ValueError as e:
        if "do not lie" not in str(e):raise
        w=0;r["weights_left_out"]=str(e)
    if w:r={**r,"state":"changed in place","weights":w,**({"weights_of_other_levels":"kept as they were"} if len(all_)>1 else {})}
    if r["state"]=="the same":return dict(parts),r
    moved={i for i in range(s.count) if s.first[i]==i and back["at"][i]!=s.at[i]};old=s.at;rows=[back["at"][s.first[i]] for i in range(s.count)];far=[]
    for where,x in all_:
        if x is s or not moved:continue
        if _two(parts[where],x.start+4)[0]==s.count and x.at==s.at:todo={i:rows[i] for i in range(s.count) if s.first[i] in moved}
        else:todo=_follow(x.at,[old[i] for i in s.twins],[rows[i] for i in s.twins],{k for k,i in enumerate(s.twins) if i in moved})
        for i,p in todo.items():struct.pack_into("<3f",now[where],x.place+12*i,*_in(p))
        far.append({"vertices":x.count,"moved":len(todo)})
    if far:r["other_levels"]=far
    if moved:
        a=s.box;c=_box([_in(p) for p in rows]);lo=[min(a[i]-a[i+3],c[i]-c[i+3]) for i in range(3)];hi=[max(a[i]+a[i+3],c[i]+c[i+3]) for i in range(3)];grown=any(l<a[i]-a[i+3]-1e-3 or h>a[i]+a[i+3]+1e-3 for i,(l,h) in enumerate(zip(lo,hi)))
        if grown:
            size=[(l+h)/2 for l,h in zip(lo,hi)]+[(h-l)/2 for l,h in zip(lo,hi)];n=sum(_boxes(now[k],a,size,[(x.start,x.map+x.step*x.count) for e,x in all_ if e==k]) for k in now if k!=".ubulk");r["size_written"]=n
            if not n:r["note"]="The model is larger than the size that the game knows of it, and that number was not found. It may vanish at the edge of the picture"
    now={k:bytes(b) for k,b in now.items()}
    if [(e,x.start,x.count,x.faces) for e,x in _again(now,all_)]!=[(e,x.start,x.count,x.faces) for e,x in all_]:raise ValueError("The new model does not read back as it was written")
    return now,{**r,"stays":"what bodies bump into, soft shadows from afar and colors of the vertices"}
def _again(parts,old):
    # Vertices that were equal stay equal, but others may have become equal now, so the faces are compared by the old numbers.
    out=[]
    for e,x in levels(parts):
        k=next((y for f,y in old if f==e and y.start==x.start),None)
        if k and all(x.first[a]==x.first[b] for a,b in enumerate(k.first)) and [tuple(x.first[i] for i in f) for f in k.faces]==x.faces:x.faces=k.faces
        out.append((e,x))
    return out
