"""Models, skeletons, materials and movements of PhyreEngine (.dae.phyre and its kin, as Final Fantasy X/X-2 HD and XII keep theirs) as .glb and back, with the same plain lists
(gltf.py) and the same care for vertices (nif.py) as the models of other games.

The file names its own classes and fields, and each stream of vertices says what it is for and which numbers it has, so nothing is guessed from a game. What is written is only the
numbers that changed, each at its old place. Another geometry, or keys at other moments, go to the old place when they fit there, and else behind what is there; only then the file grows.
Learned from two descriptions under the MIT licence, smbedit (AxBolduc) and ed8pkg2glb (uyjulian), which agree here. No code of theirs is used, and no file of a Final Fantasy was read yet."""
import math
import struct
from . import gltf,nif,nifmove,nifskin,phyre
from .phyre import File,ODD,SAMPLER,Thing

# The numbers of a stream come in groups of four: one, two, three or four of the same kind.
KINDS=(("f",None),("e",None),("I",None),("H",None),("B",None),("H",65535),("B",255),("i",None),("h",None),("b",None),("h",32767),("b",127))
USE={"Vertex":"place","SkinnableVertex":"place","Normal":"normal","SkinnableNormal":"normal","Tangent":"tangent","SkinnableTangent":"tangent","Binormal":"bi","SkinnableBinormal":"bi","Color":"color","SkinWeights":"weight","SkinIndices":"bone"}
PATH={"Translation":"at","Rotation":"turn","Scale":"scale"}
def _sure(read):
    def safe(*a):
        try:return read(*a)
        except (struct.error,IndexError,KeyError,TypeError,OverflowError) as e:raise ValueError(ODD) from e
    safe.__doc__=read.__doc__;return safe
def _matrix(t,name):
    v=struct.unpack("<16f",t.raw(name)[:64])
    if any(not abs(x)<1e9 for x in v):raise ValueError("This file of PhyreEngine is damaged")
    return list(v)
def _matrices(t,name):
    """Matrices by columns, whether the field leads to objects or keeps them behind."""
    if got:=t.to(name):out=[list(struct.unpack_from("<16f",x.data,x.at)) for x in got]
    else:
        b=t.behind(name)
        if b and b[1]+64*b[0]>len(t.data):raise ValueError("This file of PhyreEngine is damaged")
        out=[list(struct.unpack_from("<16f",t.data,b[1]+64*i)) for i in range(b[0])] if b else []
    if any(not abs(v)<1e9 for m in out for v in m):raise ValueError("This file of PhyreEngine is damaged")
    return out
def assets(f):
    """{object: the name that the file gives it}"""
    out={}
    for a in f.all("PAssetReference"):
        for t in a.to("m_asset"):out.setdefault(t.key,(a.text("m_id") or "").rsplit("#",1)[-1])
    return out
class Skeleton:
    """The bones of a mesh: all that it names, also the ones that only carry others, because a movement turns each against the one right above it."""
    def __init__(self,m):
        names=[x.text("m_buffer") or "" for x in m.items("m_matrixNames")] if m.where("m_matrixNames") else [];up=m.many("m_matrixParents","i") if m.where("m_matrixParents") else ();bind=_matrices(m,"m_skeletonMatrices") if m.where("m_skeletonMatrices") else []
        self.at=[x.get("m_hierarchyMatrixIndex") for x in m.items("m_skeletonBounds")] if bind else [];pose=_matrices(m,"m_defaultPose") if bind and m.where("m_defaultPose") else []
        if len(self.at)!=len(bind) or len(up)!=len(names) or any(i>=len(names) for i in self.at):raise ValueError(f"{ODD} (its skeleton)")
        often={}
        for n in names:often[n.casefold()]=often.get(n.casefold(),0)+1
        self.names={i:n if n and often[n.casefold()]==1 and len(n.encode())<50 and gltf.plain(n)==n and n!="neutral_bone" else f"{n[:30] or 'bone'}#{i}" for i,n in enumerate(names)};self.above={i:k for i,k in enumerate(up) if 0<=k<len(up) and k!=i};self.world=[None]*len(names) if bind else []
        for i,x in zip(self.at,bind):self.world[i]=gltf.back(x)
        # A bone that holds nothing has no matrix of its own in the skeleton. It stands where its pose puts it, below the one above it.
        def stand(i):
            way=[]
            while i is not None and self.world[i] is None:
                if i in way:raise ValueError(f"{ODD} (its skeleton goes round)")
                way.append(i);i=self.above.get(i)
            for j in reversed(way):own=pose[j] if j<len(pose) else gltf.SAME;self.world[j]=gltf.times(self.world[self.above[j]],own) if j in self.above else list(own)
        for i in range(len(self.world)):stand(i)
class Part:
    """What nif._back and nif._same ask of a shape: at, uv, normals, colors, faces, places, tangents, as_uv and put."""
    def __init__(self,model,name,s,i,skeleton):
        f=model.f;self.model=model;self.f=f;self.s=s;self.i=i;self.name=name;self.px=model.px;self.blocks=[];self.places={};self.of={};self.more=[];self.count=None;start=f.head["index_bytes"]
        for b in s.to("m_vertexData"):
            n,step,base,size=(b.get(k) for k in ("m_elementCount","m_stride","m_offsetInVertexBuffer","m_dataSize"));streams=b.items("m_streams")
            if self.count not in (None,n):raise ValueError(f"{ODD} (its streams have different lengths)")
            self.count=n;self.blocks.append((b,step,base,size))
            if base+size>f.head["vertex_bytes"]:raise ValueError("This model is damaged")
            for v in streams:
                kind,use,off,which=v.get("m_type"),v.user("m_renderDataType") or "?",v.get("m_offset"),v.get("m_streamSet",0)
                if kind>=4*len(KINDS):raise ValueError(f"{ODD} (numbers of kind {kind})")
                form,one=KINDS[kind//4];k=kind%4+1;key=f"uv{which}" if use=="ST" else USE.get(use)
                if n and off+step*(n-1)+k*struct.calcsize(form)>size:raise ValueError("This model is damaged")
                if key is None or key in self.places:self.more.append(use)
                else:self.places[key]=(start+base+off,form,step,one,k);self.of[key]=(len(self.blocks)-1,off)
        if uv:=sorted((k for k in self.places if k[:2]=="uv"),key=lambda k:int(k[2:])):self.places["uv"]=self.places.pop(uv[0]);self.of["uv"]=self.of.pop(uv[0]);self.more+=["ST"]*(len(uv)-1)
        if not self.count or self.places.get("place",(0,)*5)[4]<3:raise ValueError("This model holds no geometry that is read here")
        for k,least in (("uv",2),("normal",3),("color",3),("tangent",3),("bi",3)):
            if k in self.places and self.places[k][4]<least:self.more.append(k);del self.places[k]
        self.faces=self._faces();self.tangents=bool({"tangent","bi"}&self.places.keys());self.bones=();self.skin=None
        if skeleton and {"weight","bone"}<=self.places.keys():
            own=[x.get("m_skeletonMatrixIndex") for x in s.items("m_skinBones")] if s.where("m_skinBones") else range(len(skeleton.at))
            if any(b>=len(skeleton.at) for b in own):raise ValueError(f"{ODD} (its bones)")
            self.bones=[skeleton.at[b] for b in own];self.skin={"bones":self.bones};self.names=skeleton.names
        self.read()
    def _faces(self):
        d=self.s;n,size,at=(d.get("m_indexData."+k) for k in ("m_elementCount","m_dataSize","m_offsetInIndexBuffer"));kind=d.get("m_primitiveType")
        if at+size>self.f.head["index_bytes"] or not n or size//n not in (1,2,4):raise ValueError("This model is damaged")
        x=struct.unpack_from(f"<{n}{ {1:'B',2:'H',4:'I'}[size//n]}",self.px,at)
        if max(x)>=self.count:raise ValueError("This model is damaged")
        if kind==2 and n%3==0:return [tuple(x[i:i+3]) for i in range(0,n,3)]
        if kind==3:return [(x[i+1],x[i],x[i+2]) if i%2 else (x[i],x[i+1],x[i+2]) for i in range(n-2) if len({*x[i:i+3]})==3]
        raise ValueError("Only triangles are read here")
    def _rows(self,name):
        if name not in self.places:return []
        at,form,step,one,k=self.places[name];r=struct.Struct(f"<{k}{form}");rows=[r.unpack_from(self.px,at+step*i) for i in range(self.count)];return [tuple(v/one for v in x) for x in rows] if one else rows
    def read(self):
        self.at=[x[:3] for x in self._rows("place")];self.normals=[x[:3] for x in self._rows("normal")];self.uv=[x[:2] for x in self._rows("uv")];self.colors=[tuple(max(0,min(255,round(v*255))) if math.isfinite(v) else 0 for v in (*x,1.0)[:4]) for x in self._rows("color")]
        four=lambda rows,z:[(*x,z,z,z)[:4] for x in rows];self.joints=four(self._rows("bone"),0) if self.skin else [];self.weights=four(self._rows("weight"),0.0) if self.skin else []
        # A vertex may name a bone that its part does not have, as long as it has no weight there.
        if self.skin:
            self.joints=[tuple(int(j) if w>0 else 0 for j,w in zip(x,y)) for x,y in zip(self.joints,self.weights)]
            if any(j>=len(self.bones) for x in self.joints for j in x):raise ValueError(f"{ODD} (its bones)")
    def _put(self,name,i,v):
        at,form,step,one,k=self.places[name];at+=step*i;v=list(v)[:k]
        if one:low=0 if form in "BH" else -one;v=[max(low,min(one,round(x*one))) for x in v]
        elif form not in "fe":v=[round(x) for x in v]
        struct.pack_into(f"<{len(v)}{form}",self.px,at,*v)
    def as_uv(self,uv):
        _,form,_,one,_=self.places["uv"];return tuple(round(x*one)/one for x in uv) if one else struct.unpack(f"<2{form}",struct.pack(f"<2{form}",*uv)) if form in "fe" else tuple(uv)
    def put(self,todo,_,at=None):
        for i,x in todo.items():
            for key,name in (("at","place"),("uv","uv"),("normal","normal"),("color","color")):
                if key in x and name in self.places:self._put(name,i,x[key])
            # Which way a direction points is for the game to say, so the new one points as the old one did.
            for key,name in (("bi","tangent"),("tangent","bi")):
                if key in x and name in self.places:
                    a,form,step,one,k=self.places[name];old=struct.unpack_from("<3"+form,self.px,a+step*i);s=-1 if sum(p*q for p,q in zip(old,x[key]))<0 else 1;self._put(name,i,[s*v for v in x[key]])
    def paint(self,m):
        """Gives the same vertices the weights of m, where they are others. {} when none is."""
        if not (self.skin and m.get("held")):return {}
        was=self.weights,self.joints;todo=[]
        for i in range(self.count):
            self.weights,self.joints=[was[0][i]],[was[1][i]]
            if nifskin.moved(None,self,{"held":[m["held"][i]]},self.names):todo.append(i)
        self.weights,self.joints=was
        if not todo:return {}
        rows=nifskin.weights(self,{"at":todo,"held":[m["held"][i] for i in todo]},self.names);room=min(self.places["weight"][4],self.places["bone"][4]);cut=0
        for i,row in zip(todo,rows):cut+=self._hold(i,row,room)
        return {"weights":len(todo),**({"weights_cut":cut} if cut else {})}
    def _hold(self,i,row,room):
        best=row[:room];total=sum(w for _,w in best);w=[w/total for _,w in best]+[0.0]*(room-len(best));one=self.places["weight"][3]
        if one:w=[round(x*one) for x in w];w[0]+=one-sum(w);w=[x/one for x in w]
        self._put("bone",i,[j for j,_ in best]+[0]*(room-len(best)));self._put("weight",i,w);return len(best)<len(row)
    def anew(self,m):
        """Another geometry in the place of the old one. Each block of vertices keeps the streams that it has."""
        d=self.s;nv=len(m["at"]);faces=m["faces"];width=d.get("m_indexData.m_dataSize")//d.get("m_indexData.m_elementCount")
        if self.more:raise ValueError(f"The shape {self.name} has other vertices or faces now ({self.count} to {nv}), and it carries numbers for its old vertices that a .glb does not have ({', '.join(sorted(set(self.more)))}). Change only the vertices that are there")
        if any(self.model.often.get(b.key)!=1 for b,*_ in self.blocks):raise ValueError(f"The shape {self.name} shares its vertices with another one, so only the vertices that are there can change")
        if any(self.of[k][1]+v[4]*struct.calcsize(v[1])>self.blocks[self.of[k][0]][1] for k,v in self.places.items()):raise ValueError("This model is damaged")
        if nv>1<<8*min(width,3):raise ValueError(f"The new mesh has too many vertices: this file counts them in {8*width} bits")
        for name,key in (("uv","uv"),("normal","normals")):
            if name in self.places and not m[key]:raise ValueError(f"The new mesh has no {key}. Export them too")
        normals=[gltf._unit(x) for x in m["normals"]];paint=m["colors"] or [(1.0,)*4]*nv;held=nifskin.weights(self,m,self.names) if self.skin else None;lines=nif.tangents(m["at"],m["uv"],normals,faces) if self.tangents and m["uv"] and normals else None
        if self.tangents and not lines:raise ValueError("The new mesh needs normals and uv")
        cross=lambda a,b:(a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]);dot=lambda a,b:sum(x*y for x,y in zip(a,b));sign={};hand=1
        if lines:
            # Which way a direction points is for the game to say: the new ones point as most of the old ones do.
            before=nif.tangents(self.at,self.uv,self.normals,self.faces)
            for name,j in (("tangent",1),("bi",0)):sign[name]=-1 if sum((dot(a,b)>0)-(dot(a,b)<0) for a,b in zip(self._rows(name),before[j]))<0 else 1
            if self.places.get("tangent",(0,)*5)[4]==4:hand=-1 if sum((1 if x[3]>0 else -1)*(1 if dot(cross(n,x[:3]),v)>0 else -1) for x,n,v in zip(self._rows("tangent"),self.normals,before[0]))<0 else 1
        first={k:self._rows(k)[0] for k in self.places};full=lambda k,v:(*v,*first[k][len(v):]);old=self.places,self.px;at=0;begin=[]
        for _,step,_,_ in self.blocks:begin.append(at);at+=nv*step
        self.px=bytearray(at);self.places={k:(begin[self.of[k][0]]+self.of[k][1],*v[1:]) for k,v in self.places.items()};cut=0
        try:
            for i in range(nv):
                self._put("place",i,full("place",m["at"][i]))
                if "uv" in first:self._put("uv",i,full("uv",m["uv"][i]))
                if "normal" in first:self._put("normal",i,full("normal",normals[i]))
                if "color" in first:self._put("color",i,paint[i])
                if lines:
                    for name,j in (("tangent",1),("bi",0)):
                        if name in first:
                            v=tuple(sign[name]*x for x in lines[j][i])
                            if name=="tangent" and len(first[name])==4:v=(*v,float(hand*(1 if dot(cross(normals[i],v),lines[0][i])>0 else -1)))
                            self._put(name,i,full(name,v))
                if held:cut+=self._hold(i,held[i],min(self.places["weight"][4],self.places["bone"][4]))
            made=bytes(self.px)
        finally:self.places,self.px=old
        for (b,step,base,size),start in zip(self.blocks,begin):b.set("m_offsetInVertexBuffer",self.model.room("vertex",base,size,made[start:start+nv*step]));b.set("m_elementCount",nv);b.set("m_dataSize",nv*step)
        flat=[i for x in faces for i in x];new=struct.pack(f"<{len(flat)}{ {1:'B',2:'H',4:'I'}[width]}",*flat);name="m_indexData."
        d.set(name+"m_offsetInIndexBuffer",self.model.room("index",d.get(name+"m_offsetInIndexBuffer"),d.get(name+"m_dataSize"),new));d.set(name+"m_dataSize",len(new));d.set(name+"m_elementCount",len(flat));d.set("m_primitiveType",2)
        for k,v in (("m_minimumIndex",min(flat)),("m_maximumIndex",max(flat))):
            if d.where(name+k):d.set(name+k,v)
        return {"state":"built anew","vertices":nv,"faces":len(faces),**({"weights_cut":cut} if cut else {})}
class Model:
    def __init__(self,b):self.f=f=b if isinstance(b,File) else File(b);self._read(f)
    @_sure
    def _read(self,f):
        h=f.head;self.px=bytearray(f.pixels)
        if h["index_bytes"]+h["vertex_bytes"]>len(self.px):raise ValueError("This model is damaged")
        self.called=assets(f);self.nodes=f.all("PNode");self.number={n.key:i for i,n in enumerate(self.nodes)};self.above=[next((self.number.get(t.key) for t in n.to("m_parent")),None) for n in self.nodes];self.local=[_matrix(n,"m_localMatrix") for n in self.nodes];stands={t.key:i for i,n in enumerate(self.nodes) for t in n.to("m_worldMatrix")}
        seen={};self.parts=[];self.no=[];self.skeletons={};meshes=f.all("PMesh")
        for x in f.all("PMeshInstance"):
            for m in x.to("m_mesh")[:1]:seen.setdefault(m.key,[]).append(next((stands.get(t.key) for t in x.to("m_localToWorldMatrix")),None))
        for m in meshes:
            where=seen.get(m.key,[None]);base=(self.nodes[where[0]].text("m_name") if where[0] is not None else None) or self.called.get(m.key) or f"mesh {m.j}";k=None
            try:
                k=Skeleton(m)
                if not k.world:k=None
            except ValueError as e:self.no.append([base,str(e)])
            if k:self.skeletons[m.key]=k
            wears=m.to("m_defaultMaterials")
            for s in m.to("m_meshSegments"):
                i=len(self.parts);w=s.get("m_materialIndex",0)
                try:p=Part(self,f"{base}#{i}",s,i,k)
                except ValueError as e:self.no.append([f"{base}#{i}",str(e)]);p=None
                if p:p.node=where[0];p.often=len(where);p.mesh=m.key;p.wears=wears[w] if w<len(wears) else None
                self.parts.append(p)
        self.parts=[p for p in self.parts if p];self.often={};self.taken={"index":[],"vertex":[]}
        for s in f.all("PMeshSegment"):
            self.taken["index"].append((s.get("m_indexData.m_offsetInIndexBuffer"),s.get("m_indexData.m_dataSize")))
            for b in s.to("m_vertexData"):self.often[b.key]=self.often.get(b.key,0)+1
        for b in f.all("PDataBlock"):self.taken["vertex"].append((b.get("m_offsetInVertexBuffer"),b.get("m_dataSize")))
    def room(self,kind,at,size,b):
        """Puts numbers of the graphics card into the file and gives their place: the old one when they fit there and nobody else looks at it, or one behind all others."""
        h=self.f.head;base=0 if kind=="index" else h["index_bytes"];mine=self.taken[kind]
        if len(b)<=size and sum(p<at+size and at<p+n for p,n in mine)==1:self.px[base+at:base+at+len(b)]=b;return at
        end=h[kind+"_bytes"];new=bytes(-end%16)+b;new+=bytes(-len(new)%4);self.px[base+end:base+end]=new;h[kind+"_bytes"]+=len(new);at=end+-end%16;mine.append((at,len(b)))
        if kind=="index":
            for p in self.parts:p.places={k:(v[0]+len(new),*v[1:]) for k,v in p.places.items()}
        return at
    def __bytes__(self):self.f.pixels=bytes(self.px);return bytes(self.f)
@_sure
def materials(f):
    """{key of a material: {name of a texture in the shader: path of the texture}}"""
    far=[(x.text("m_id") or "") for x in f.all("PAssetReferenceImport")];out={}
    def path(i):
        if f.kind(i)!="PAssetReferenceImport":return None
        _,n,o=f.users[i];k=int.from_bytes(f.text[o:o+n],"big");return far[k] if k<len(far) else None
    for m in f.all("PMaterial"):
        row=out[m.key]={}
        for p in m.to("m_parameterBuffer"):
            bound=f.links()[0].get((p.i,p.j),())
            for d in p.items("m_tweakableShaderParameterDefinitions"):
                if d.get("m_parameterType") not in SAMPLER:continue
                at,size=d.get("m_bufferLoc.m_offset"),d.get("m_bufferLoc.m_size");found=next((x for place,_,t in bound if isinstance(t,int) and at<=place<at+size and (x:=path(t))),None)
                if found:row[d.text("m_name") or "?"]=found
    return out
class Track:
    """One curve of a movement."""
    def __init__(self,f,c,still,clip):
        self.c=c;self.still=still;self.kind=PATH.get(c.user("m_keyType"));name=c.text("m_name") or "";self.step=c.get("m_interp",0)==2
        if name=="m_currentPose" and not still:
            i=c.get("m_index",0);name=f"bone {i}"
            for x in c.to("m_instanceObject"):
                for m in x.to("m_mesh"):
                    all_=[y.text("m_buffer") or "" for y in m.items("m_matrixNames")]
                    if i<len(all_) and all_[i]:name=all_[i]
        self.name=name;w=4 if self.kind=="turn" else 3
        if self.kind is None:return
        if still:self.at=c.where("m_value")[0]+c.at;self.keys=[(t,struct.unpack_from(f"<{w}f",c.data,self.at)) for t in clip]
        else:
            t=c.to("m_times")
            if len(t)!=1:raise ValueError(f"{ODD} (a curve without its moments)")
            n=t[0].get("m_keyCount");times=t[0].many("m_timeKeys","f");b=c.behind("m_valueKeys")
            if not n or len(times)<n or b is None or c.get("m_keyCount",n)!=n or b[0] not in (n*w,n*4) or any(q<=p for p,q in zip(times,times[1:n])):raise ValueError(f"{ODD} (a curve)")
            self.at=b[1];self.wide=b[0]//n;self.times=t[0];self.keys=[(times[i],struct.unpack_from(f"<{w}f",c.data,self.at+4*self.wide*i)) for i in range(n)]
        if not all(math.isfinite(x) for t,v in self.keys for x in (t,*v)):raise ValueError("This movement is damaged")
        if self.kind=="turn":self.keys=[(t,nifmove._one(v)) for t,v in self.keys]
    def put(self,now):
        """Writes the new curve at the moments that the file has. Gives the keys that it needs when it bends between them."""
        turn=self.kind=="turn";v=[nifmove.value(now,t,turn) for t,_ in self.keys];new=(self.step,[(t,x) for (t,_),x in zip(self.keys,v)])
        if self.still and not nifmove._same((False,[(0,v[0])]),now,turn):raise ValueError(f"{self.name} stood still in this movement, and the file has room for one value of it only. Give it one {'turning' if turn else 'place' if self.kind=='at' else 'scale'} for the whole time")
        if not self.still and not nifmove._same(new,now,turn):
            if now[0]!=self.step:raise ValueError(f"The curve of {self.name} {'jumps from key to key in this file, and glides' if self.step else 'glides in this file, and jumps from key to key'} in the .glb. Keep the kind of the curve in the editor")
            keys=now[1] if self.step else nifmove._thin(now[1],turn);return keys if len(keys)>1 else [(self.keys[0][0],keys[0][1]),(self.keys[-1][0],keys[0][1])][:len(self.keys)]
        for i,x in enumerate(v[:1] if self.still else v):struct.pack_into(f"<{len(x)}f",self.c.data,self.at+(0 if self.still else 4*self.wide*i),*x)
class Clip:
    def __init__(self,f,c,name):
        self.name=name;span=c.get("m_constantChannelStartTime",0.0),c.get("m_constantChannelEndTime",0.0);span=span if span[1]>span[0] else (span[0],);self.tracks=[];self.others=0
        for field,still in (("m_channels",False),("m_constantChannels",True)):
            for x in c.items(field) if c.where(field) else ():
                t=Track(f,x,still,span)
                if t.kind is None:self.others+=1
                else:self.tracks.append(t)
def rekey(f,want):
    """Writes curves with other keys: [(track, keys)]. Curves that share their moments with a changed one get the values that they have at the new moments."""
    by={}
    for t,keys in want:by.setdefault(t.times.key,[]).append((t,keys))
    everyone=[x for c in clips(f) for x in c.tracks if not x.still]
    for key,rows in by.items():
        times=rows[0][0].times;new={t.c.key:keys for t,keys in rows};beside=[t for t in everyone if t.times.key==key];users=[c for c in f.all("PAnimationChannel") if any(t.key==key for t in c.to("m_times"))]
        if {c.key for c in users}!={t.c.key for t in beside}:raise ValueError(f"The curve of {rows[0][0].name} shares its moments with one that is not read here, so it gets no other keys. Change the values at its {len(rows[0][0].keys)} old keys")
        old=[t for t,_ in rows[0][0].keys];all_={t for _,keys in rows for t,_ in keys}|({*old} if len(beside)>len(rows) else {old[0],old[-1]});moments=[]
        if min(all_)<old[0]-2e-3 or max(all_)>old[-1]+2e-3:raise ValueError(f"The new curve of {rows[0][0].name} starts earlier or ends later than the movement does. Keep it between {old[0]:g} and {old[-1]:g} seconds")
        for t in sorted({old[0],old[-1],*(x for x in all_ if old[0]<x<old[-1])}):
            t=struct.unpack("<f",struct.pack("<f",t))[0]
            if moments and t-moments[-1]<1e-4:
                if t>=old[-1]:moments[-1]=t
                continue
            moments.append(t)
        for t in beside:
            turn=t.kind=="turn";line=(t.step,new.get(t.c.key,t.keys));w=4 if turn else 3;rest=struct.unpack_from(f"<{t.wide-w}f",t.c.data,t.at+4*w);n=len(moments);f.relist(t.c,"m_valueKeys",n*t.wide,struct.pack(f"<{n*t.wide}f",*(x for s in moments for x in (*nifmove.value(line,s,turn),*rest))))
            if t.c.where("m_keyCount"):t.c.set("m_keyCount",n)
        f.relist(times,"m_timeKeys",n,struct.pack(f"<{n}f",*moments));times.set("m_keyCount",n)
@_sure
def clips(f):
    called=assets(f);out=[]
    for i,c in enumerate(f.all("PAnimationClip")):
        name=called.get(c.key) or f"movement {i}"
        if any(x.name==name for x in out):name=f"{name}#{i}"
        out.append(Clip(f,c,name))
    return out
def to_glb(b,picture=lambda name:None):
    """(.glb, what is in it). picture: gives the PNG of a texture by its path in the game, or None."""
    from .purpose import PHYRE as MEANS
    f=File(b);s=Model(f);moves=clips(f)
    if not s.parts and not moves:raise ValueError("This file of PhyreEngine holds no model or movement that is read here"+(f" ({s.no[0][1]})" if s.no else ""))
    g=gltf.Glb({"model":"phyre"});d=g.d;n=d["nodes"];n.append({"name":"PhyreEngine","children":[]});shown={};said=[];used={};first=len(n);lost=0
    def unique(x):
        x=x or "node";k=x if x not in used else f"{x}#{len(n)}";used[k]=len(n);return k
    skins={}
    bones={name for k in s.skeletons.values() for name in k.names.values()}
    # The nodes of the scene stand beside the skeletons: a skeleton is bound in a pose of its own, and its bones keep their names.
    for i,x in enumerate(s.nodes):
        name=x.text("m_name") or "node";m=s.local[i];t=gltf.placed({"matrix":m});lost+=t is None;n.append({"name":unique(name+" (scene)" if name in bones else name),**({"translation":list(t[0]),"rotation":list(t[1]),"scale":list(t[2])} if t else {"matrix":m})})
    for i,up in enumerate(s.above):(n[0] if up is None or up==i else n[first+up]).setdefault("children",[]).append(first+i)
    for key,k in s.skeletons.items():
        if not any(p.mesh==key and p.skin for p in s.parts):continue
        if any(x in used for x in k.names.values()):k.names={j:f"{gltf.plain(x)}#{len(n)+j}" if x in used else x for j,x in k.names.items()}
        at=len(n);skins[key]=g.bones(k.world,k.names,k.above);used.update({x["name"]:at+j for j,x in enumerate(n[at:])})
    try:wear=materials(f)
    except ValueError:wear={}
    for p in s.parts:
        if p.skin:p.names=s.skeletons[p.mesh].names
        use=wear.get(p.wears.key,{}) if p.wears else {};mat={"name":s.called.get(p.wears.key) or f"material {p.wears.j}" if p.wears else f"part {p.i+1}","pbrMetallicRoughness":{"metallicFactor":0,"roughnessFactor":.8}}
        for k,where in (("color","baseColorTexture"),("normal","normalTexture")):
            path=next((v for name,v in use.items() if MEANS.get(name)==k),None)
            if path is None:continue
            if path not in shown:png=picture(path);shown[path]=None if png is None else g.picture(png,path.replace("\\","/").rsplit("/",1)[-1])
            if shown[path] is not None:(mat["pbrMetallicRoughness"] if k=="color" else mat)[where]={"index":shown[path]}
        body={"name":p.name,"mesh":g.mesh(p.name,at=nif._clean(p.at),faces=p.faces,uv=nif._clean(p.uv),normals=nif._clean(p.normals),colors=p.colors,material=mat,numbers=True,joints=[tuple(p.bones[j] for j in x) for x in p.joints],weights=[tuple(w/sum(x) for w in x) if sum(x)>1e-3 else (1.0,0.0,0.0,0.0) for x in p.weights])}
        if p.skin:body["skin"]=skins[p.mesh]
        (n[0] if p.skin or p.node is None else n[first+p.node]).setdefault("children",[]).append(len(n));n.append(body)
        said.append({"name":p.name,"vertices":p.count,"faces":len(p.faces),"material":mat["name"],"textures":use,**({"bones":len(s.skeletons[p.mesh].at)} if p.skin else {}),**({"stands_at":p.often} if p.often>1 else {}),**({"kept_but_not_shown":sorted(set(p.more))} if p.more else {})})
    loose=[]
    for c in moves:
        tracks=[]
        for t in c.tracks:
            if t.name not in used:loose.append(len(n));n[0]["children"].append(len(n));n.append({"name":t.name});used[t.name]=len(n)-1
            tracks.append((used[t.name],{"at":"translation","turn":"rotation","scale":"scale"}[t.kind],t.step,[a for a,_ in t.keys],[v for _,v in t.keys]))
            if not t.step and t.kind=="turn":fine=nifmove._fine(t.keys);tracks[-1]=(*tracks[-1][:3],[a for a,_ in fine],[v for _,v in fine])
        if tracks:g.motion(c.name,tracks)
    if loose:d["skins"].append({"name":"Skeleton","joints":loose})
    return bytes(g),{"shapes":said,"pictures":sum(v is not None for v in shown.values()),"nodes":len(s.nodes),**({"movements":[{"name":c.name,"curves":len(c.tracks),"seconds":round(max((t.keys[-1][0] for t in c.tracks),default=0)-min((t.keys[0][0] for t in c.tracks),default=0),4),**({"other_curves":c.others} if c.others else {})} for c in moves]} if moves else {}),**({"not_read":s.no[:50]} if s.no else {})}
def from_glb(b,new):
    """(the file, [what changed in each part]) with the geometry and the movements of a .glb that to_glb made and an editor changed."""
    f=File(b);s=Model(f);said=[];used=0
    if bytes(f)!=bytes(b):raise ValueError("This file does not come back as it was, so it is not changed")
    still=to_glb(b)[0];first={m["name"]:m for m in gltf.read(still)};all_=gltf.read(new,still)
    names={x["name"]:x for x in gltf._open(still)[0]["nodes"]};shown=iter([x for x in gltf._open(still)[0].get("skins",[]) if "inverseBindMatrices" in x]);nodes=gltf._open(still)[0]["nodes"]
    for key,k in s.skeletons.items():
        if any(p.mesh==key and p.skin for p in s.parts):k.names={j:nodes[i]["name"] for j,i in enumerate(next(shown)["joints"])}
    for p in s.parts:
        if p.skin:p.names=s.skeletons[p.mesh].names
        mine=[m for m in all_ if p.name in (gltf.plain(m["node"]),gltf.plain(m["name"]),m["node"],m["name"])]
        if len(mine)>1:raise ValueError(f"The shape {p.name} comes twice in the .glb. Join its copies, or remove one")
        if not mine:said.append({"shape":p.name,"state":"not in the .glb, stays as it was"});continue
        m=mine[0];used+=1
        if not m["at"] or not m["faces"]:raise ValueError("The new mesh is empty")
        old=nif._ball(nif._clean(p.at));whole=nif._home(p.name,m,first[p.name]["where"]);m.setdefault("loose",max(abs(v) for x in m["at"] for v in x)*4e-6);back=nif._back(p,m)
        if back is None:r=p.anew(m);now=m["at"]
        else:r=nif._same(None,p,back,None);painted=p.paint(back);r={**r,**({"state":"changed in place"} if painted else {}),**painted};p.read();now=nif._clean(p.at)
        x,y=struct.unpack("<4f",old),struct.unpack("<4f",nif._ball(now))
        said.append({"shape":p.name,**r,**({"moved_as_a_whole":True} if whole else {}),**({"note":"The model reaches further now. The box by which the game hides what is out of sight is not changed"} if math.dist(x[:3],y[:3])+y[3]>x[3]*1.01 else {})})
    come=gltf.motions(new);moved=0;want=[]
    for c in clips(f):
        theirs=come.get(c.name) or next((v for k,v in come.items() if gltf.plain(k)==c.name),None)
        if theirs is None:said.append({"movement":c.name,"state":"not in the .glb, stays as it was"});continue
        by={gltf.plain(k):v for k,v in theirs.items()}|theirs;changed=[];moved+=1
        for t in c.tracks:
            now=by.get(t.name,{"lines":{}})["lines"].get(t.kind)
            if now is None or nifmove._same((t.step,t.keys),now,t.kind=="turn"):continue
            keys=t.put(now);changed.append({"bone":t.name,"what":{"at":"place","turn":"turning","scale":"scale"}[t.kind],**({"other_keys":True} if keys else {})})
            if keys:want.append((t,keys))
        said.append({"movement":c.name,"state":"changed" if changed else "the same",**({"changed":changed[:200],"changed_lists":len(changed)} if changed else {})})
    if not used and not moved:raise ValueError("The .glb holds no mesh or movement with the name of one in this file. Keep the names in the editor")
    if want:rekey(f,want)
    if not any(x["state"].startswith(("changed","built")) for x in said):return bytes(b),said
    made=bytes(s);to_glb(made);return made,said
