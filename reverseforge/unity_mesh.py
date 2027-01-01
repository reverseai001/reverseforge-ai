"""A mesh of Unity as .glb and back, with the same plain lists (gltf.py) and the same care for vertices (nif.py) as the models of other games.

Unity counts x to the other side, turns its faces the other way and starts v at the bottom; the .glb has all three as glTF wants them. What is written is the bytes of the
object: only the numbers of a vertex that changed, so weights, shape keys and channels that nobody edits stay. The object then carries its vertices itself, also when they
were streamed from a file beside it: that is how Unity keeps a mesh that is not streamed, and the old ones stay where they are.

A mesh with bones comes with its skeleton, each bone where the mesh was bound to it. Weights that were painted go back, and another geometry brings its own. The bones themselves
and the matrices that bind them are never written: the objects that move them belong to the scene."""
import copy
import math
import struct
from . import gltf,nif,nifskin,unity

# number of a format -> (letter of struct, what 1.0 is)
_NEW={0:("f",None),1:("e",None),2:("B",255),3:("b",127),4:("H",65535),5:("h",32767),6:("B",1),7:("b",1),8:("H",1),9:("h",1),10:("I",1),11:("i",1)}
_OLD={0:("f",None),1:("e",None),2:("B",255),3:("B",255),4:("b",127),5:("H",65535),6:("h",32767),7:("B",1),8:("b",1),9:("H",1),10:("h",1),11:("I",1),12:("i",1)}
_ORDER={"new":{0:"place",1:"normal",2:"tangent",3:"color",4:"uv"},"old":{0:"place",1:"normal",2:"color",3:"uv",7:"tangent"}}
NAME="Mesh/";SKIN={12:"weight",13:"bone"};MOST=2_000_000

class Mesh:
    """What nif._back and nif._same ask of a shape: at, uv, normals, colors, faces, places, tangents, as_uv and put."""
    bones=();skin=None;weights=();joints=();many=False
    def __init__(self,o,env):
        d=self.d=unity._safe(o.read);v=d.m_VertexData;year=o.version[0]
        if year<2017 or v is None or v.m_Channels is None:raise ValueError("Meshes of Unity before 2017 are not read here")
        if d.m_MeshCompression and d.m_CompressedMesh.m_Vertices.m_NumItems:raise ValueError("This mesh is kept in the packed form of Unity, which is not read here")
        self.count=n=v.m_VertexCount;self.data=bytearray(unity._pixels(_Streamed(d),env));table=_NEW if year>=2019 else _OLD;order=_ORDER["new" if year>=2018 else "old"];self.places={};self.more=set()
        if not 0<n<=MOST:raise ValueError("This mesh holds no vertices, or too many")
        steps={}
        for i,c in enumerate(v.m_Channels):
            if year<2018 and i==2 and c.format==2:c.dimension=4  # four bytes that count as one
            if k:=c.dimension&15:
                if c.format not in table:raise ValueError("This mesh holds numbers of a kind that is not read here")
                steps[c.stream]=steps.get(c.stream,0)+k*struct.calcsize(table[c.format][0])
        starts={};at=0;seen=d if year>=2018 else unity._safe(o.read);self.d=seen  # the channels are written back as they were
        for s in range(max(steps,default=-1)+1):starts[s]=at;at=at+n*steps.get(s,0)+15&~15
        for i,c in enumerate(v.m_Channels):
            if not (k:=c.dimension&15):continue
            letter,one=table[c.format];off=starts[c.stream]+c.offset;step=steps[c.stream]
            if off+step*(n-1)+k*struct.calcsize(letter)>len(self.data):raise ValueError("This mesh is damaged")
            if i in order or year>=2018 and i in SKIN:self.places[order.get(i) or SKIN[i]]=(off,f"{k}{letter}",step,one,k)
            else:self.more.add(i)
        if self.places.get("place",(0,"",0,1,0))[1] not in ("3f","3e","4e"):raise ValueError("This mesh keeps its places in a form that is not read here")
        turn=lambda p:(-p[0],p[1],p[2]);self.at=[turn(p) for p in self._column("place")];self.normals=[turn(p) for p in self._column("normal")];self.uv=[(p[0],1-p[1]) for p in self._column("uv")];self.colors=[tuple(max(0,min(255,round(x*255))) for x in (*p,1.0)[:4]) for p in self._column("color")];self.tangents="tangent" in self.places
        wide=(d.m_IndexFormat or 0)==1 if d.m_IndexFormat is not None else not d.m_Use16BitIndices;b=bytes(d.m_IndexBuffer);size=4 if wide else 2;index=struct.unpack(f"<{len(b)//size}{'I' if wide else 'H'}",b[:len(b)//size*size]);self.parts=[]
        for s in d.m_SubMeshes:
            if s.topology:raise ValueError("This mesh is not made of triangles alone")
            a=s.firstByte//size;x=index[a:a+s.indexCount];base=s.baseVertex or 0
            if len(x)!=s.indexCount or len(x)%3 or x and max(x)+base>=n:raise ValueError("This mesh is damaged")
            self.parts.append([(x[i+2]+base,x[i+1]+base,x[i]+base) for i in range(0,len(x),3)])
        self.faces=[f for p in self.parts for f in p];self.wide=wide;self._skin()
    def _skin(self):
        """Which bone holds which vertex: in the channels of the vertices since 2018, in a list of its own before."""
        d=self.d;n=len(d.m_BindPose or ());old=d.m_Skin or ();self.most=4
        if not n:return
        if "bone" in self.places:
            self.most=self.places["bone"][4];joints=[tuple(map(round,x)) for x in self._column("bone")]
            if "weight" not in self.places:self.most=1
            weights=self._column("weight") or [(1.0,)]*self.count
        elif len(old)==self.count:joints=[tuple(getattr(x,f"boneIndex_{i}_") for i in range(4)) for x in old];weights=[tuple(getattr(x,f"weight_{i}_") for i in range(4)) for x in old]
        else:return
        full=lambda x:(*x,0,0,0,0)[:4];self.joints=[full(x) for x in joints];self.weights=[tuple(float(w) for w in full(x)) for x in weights]
        if any(w and not 0<=j<n for x,y in zip(self.joints,self.weights) for j,w in zip(x,y)):raise ValueError("This mesh is damaged")
        self.bones=tuple(range(n));self.skin={"bones":self.bones};self.many=bool(getattr(d.m_VariableBoneCountWeights,"m_Data",None));self.names={j:f"bone {j}" for j in self.bones};self.above={}
    def hold(self,held):
        """The weights of the vertices: {number: [(bone, weight)]}. As many bones as the mesh has room for, the strongest first. Gives how many vertices lost one."""
        cut=0
        if self.many:raise ValueError("This mesh has vertices on more than four bones, kept in a list of its own. Its weights, vertices and faces have to stay. Places, uv, normals and colors can change")
        for i,row in held.items():
            best=row[:self.most];cut+=len(best)<len(row);total=sum(w for _,w in best);best=[(j,w/total) for j,w in best]+[(0,0.0)]*(4-len(best))
            if "bone" not in self.places:
                for k,(j,w) in enumerate(best):setattr(self.d.m_Skin[i],f"boneIndex_{k}_",j);setattr(self.d.m_Skin[i],f"weight_{k}_",w)
                continue
            off,form,step,_,k=self.places["bone"];struct.pack_into("<"+form,self.data,off+step*i,*(j for j,_ in best[:k]))
            if "weight" not in self.places:continue
            off,form,step,one,k=self.places["weight"];w=[w for _,w in best[:k]]
            if one:w=[round(x*one) for x in w];w[0]+=one-sum(w)  # together exactly 1, or the vertex shrinks
            struct.pack_into("<"+form,self.data,off+step*i,*w)
        return cut
    def paint(self,m):
        """Gives the same vertices the weights of m, where they are others. {} when none is."""
        if not (self.bones and m.get("held")):return {}
        todo=[];was=self.weights,self.joints
        for i in range(self.count):
            self.weights,self.joints=[was[0][i]],[was[1][i]]
            if nifskin.moved(None,self,{"held":[m["held"][i]]},self.names):todo.append(i)
        self.weights,self.joints=map(list,was)
        if not todo:return {}
        held=dict(zip(todo,nifskin.weights(self,{"at":todo,"held":[m["held"][i] for i in todo]},self.names)));cut=self.hold(held);self._now(m["at"],held);return {"weights":len(todo),**({"weights_cut":cut} if cut else {})}
    def _now(self,at,held):
        """What the boxes of the bones are counted from, after a change."""
        self.at=at
        for i,x in held.items():x=x[:self.most]+[(0,0.0)]*(4-len(x[:self.most]));self.joints[i]=tuple(j for j,_ in x);self.weights[i]=tuple(w for _,w in x)
        self._reach()
    def _reach(self):
        """The box around what each bone holds, seen from the bone: Unity reads from it where a moving mesh is."""
        boxes=self.d.m_BonesAABB
        if not boxes or len(boxes)!=len(self.bones):return
        ways=[bind(m) for m in self.d.m_BindPose];seen=[[] for _ in self.bones]
        for p,x,y in zip(self.at,self.joints,self.weights):
            for j,w in zip(x,y):
                if w>0:seen[j].append(p)
        for b,m,points in zip(boxes,ways,seen):
            points=[gltf.at(m,p) for p in points]
            if not points:continue
            for i,a in enumerate("xyz"):
                v=[-p[0] if i==0 else p[i] for p in points];setattr(b.m_Min,a,min(v));setattr(b.m_Max,a,max(v))
    def _column(self,name):
        if name not in self.places:return []
        off,form,step,one,_=self.places[name];r=struct.Struct("<"+form);rows=(r.unpack_from(self.data,off+step*i) for i in range(self.count));return [tuple(max(-1.0,x/one) for x in p) for p in rows] if one else list(rows)
    def _put(self,name,i,values,data=None):
        """The first numbers of a channel of one vertex. The rest of the channel stays."""
        off,form,step,one,k=self.places[name];n=min(k,len(values));letter=form[-1];top={"B":255,"H":65535}.get(letter);low=0 if top else -(one or 0)
        struct.pack_into(f"<{n}{letter}",self.data if data is None else data,off+step*i,*([max(low,min(one,round(x*one))) for x in values[:n]] if one else values[:n]))
    def as_uv(self,uv):
        off,form,step,one,k=self.places["uv"];r=struct.Struct(f"<2{form[-1]}")
        x=(uv[0],1-uv[1]);x=[max(0 if form[-1] in "BH" else -one,min(one,round(v*one))) for v in x] if one else x;y=r.unpack(r.pack(*x));y=[v/one for v in y] if one else y;return (y[0],1-y[1])
    def put(self,todo,_,at=None):
        turn=lambda p:(-p[0],p[1],p[2])
        for i,x in todo.items():
            if "at" in x:self._put("place",i,turn(x["at"]))
            if "uv" in x:self._put("uv",i,(x["uv"][0],1-x["uv"][1]))
            if "normal" in x:self._put("normal",i,turn(x["normal"]))
            if "tangent" in x:self._put("tangent",i,turn(x["bi"]))  # Unity keeps the direction of u; the sign behind it stays
            if "color" in x:self._put("color",i,x["color"])
        if at:self.at=list(at);self._reach()
        if at:self._boxes([turn(p) for p in at],[sorted({i for f in p for i in f}) for p in self.parts])
    def _boxes(self,at,used):
        def box(b,points):
            if points:
                for i,axis in enumerate("xyz"):
                    lo=min(p[i] for p in points);hi=max(p[i] for p in points);setattr(b.m_Center,axis,(lo+hi)/2);setattr(b.m_Extent,axis,(hi-lo)/2)
        box(self.d.m_LocalAABB,at)
        for s,u in zip(self.d.m_SubMeshes,used):box(s.localAABB,[at[i] for i in u])
    def anew(self,m):
        """Another geometry in the place of the old one, when the mesh holds nothing that hangs on its old vertices."""
        d=self.d;nv=len(m["at"]);shapes=d.m_Shapes
        if self.more or getattr(shapes,"channels",None) or (d.m_BindPose or d.m_Skin) and not self.bones:raise ValueError("Other vertices or faces are only written for a mesh without shape keys, further channels and bones that hold nothing. Move, or paint, the vertices that are there")
        held=nifskin.weights(self,m,self.names) if self.bones else None
        if len(self.parts)!=1:raise ValueError("Other vertices or faces are only written for a mesh with one material")
        if d.m_BakedConvexCollisionMesh or d.m_BakedTriangleCollisionMesh:raise ValueError("This mesh carries a baked shape for collisions, which would no longer fit")
        for name,key in (("uv","uv"),("normal","normals")):
            if name in self.places and not m[key]:raise ValueError(f"The new mesh has no {key}. Export them too")
        if nv>MOST:raise ValueError("The new mesh has too many vertices")
        normals=[gltf._unit(x) for x in m["normals"]];paint=m["colors"] or [(1.0,)*4]*nv;tangents=nif.tangents(m["at"],m["uv"],normals,m["faces"]) if self.tangents and m["uv"] and normals else None
        if self.tangents and not tangents:raise ValueError("The new mesh needs normals and uv")
        old=self.places;ranks={};at=0
        for name,(off,form,step,one,k) in old.items():ranks.setdefault(self._stream(off),[]).append(name)
        new={}
        for s in sorted(ranks):
            for name in ranks[s]:off,form,step,one,k=old[name];new[name]=(at+off-self._start(off),form,step,one,k)
            at=at+nv*old[ranks[s][0]][2]+15&~15
        self.places=new;self.count=nv;self.data=bytearray(at);cross=lambda a,b:(a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]);turn=lambda p:(-p[0],p[1],p[2])
        for i in range(nv):
            self._put("place",i,(*turn(m["at"][i]),1.0))
            if "uv" in new:self._put("uv",i,(m["uv"][i][0],1-m["uv"][i][1]))
            if "normal" in new:self._put("normal",i,(*turn(normals[i]),0.0))
            if "color" in new:self._put("color",i,paint[i])
            if tangents:
                down,along=tangents[0][i],tangents[1][i];side=sum(x*y for x,y in zip(cross(normals[i],along),down));self._put("tangent",i,(*turn(along),-1.0 if side<0 else 1.0))
        more={}
        if held:
            if "bone" not in new:d.m_Skin=[copy.copy(d.m_Skin[0]) for _ in range(nv)]
            if cut:=self.hold(dict(enumerate(held))):more["weights_cut"]=cut
            self.joints=[()]*nv;self.weights=[()]*nv;self._now(m["at"],dict(enumerate(held)))
        faces=[(c,b,a) for a,b,c in m["faces"]];wide=nv>65535;d.m_IndexBuffer=list(struct.pack(f"<{3*len(faces)}{'I' if wide else 'H'}",*(i for f in faces for i in f)))
        if d.m_IndexFormat is not None:d.m_IndexFormat=int(wide)
        elif wide:raise ValueError("This version of Unity takes 65535 vertices")
        s=d.m_SubMeshes[0];s.firstByte=0;s.firstVertex=0;s.indexCount=3*len(faces);s.vertexCount=nv
        if s.baseVertex is not None:s.baseVertex=0
        self.parts=[m["faces"]];self._boxes([turn(p) for p in m["at"]],[range(nv)]);return {"state":"built anew","vertices":nv,"faces":len(faces),**more}
    def _start(self,off):return max(x for x in self._starts() if x<=off)
    def _stream(self,off):return self._starts().index(self._start(off))
    def _starts(self):
        """Where each stream of vertices begins: a new one at the next 16 behind all rows of the one before."""
        out=[];at=0
        for off,step in sorted({(o,s) for o,_,s,_,_ in self.places.values()}):
            if off>=at:out.append(at);at=at+self.count*step+15&~15
        return out
class _Streamed:
    """The vertices of a mesh in the words of a texture, so that one reader finds both."""
    def __init__(self,d):self.image_data=None if d.m_StreamData and d.m_StreamData.path else d.m_VertexData.m_DataSize;self.m_StreamData=d.m_StreamData
def _open(pack,row):
    o=pack.objects[row["path"]]
    if o.type.name!="Mesh":raise ValueError("This object is no mesh")
    try:
        s=Mesh(o,pack.env);s.name=row["path"][len(NAME):].rsplit(".",1)[0]
        if s.bones:s.names,s.above=skeleton(pack,o,len(s.bones))
        return s
    except ValueError as e:
        if str(e) in ("elsewhere","damaged"):raise ValueError("The vertices of this mesh lie in a file that is not in the bundle" if str(e)=="elsewhere" else "This mesh is damaged") from e
        raise
def bind(m):
    """The matrix that brings a point of the mesh to a bone, as the .glb has it: column after column, with x to the other side."""
    return [float(getattr(m,f"e{r}{c}"))*(-1 if (r==0)!=(c==0) else 1) for c in range(4) for r in range(4)]
def skeleton(pack,o,count):
    """({number of a bone: a name that comes once}, {number: that of the bone above it}), from the first object of the bundle that shows the mesh. Without one, the bones have only numbers."""
    for x in pack.objects.values():
        if x.type.name!="SkinnedMeshRenderer" or x.assets_file is not o.assets_file:continue
        try:
            d=x.read()
            if d.m_Mesh.m_FileID or d.m_Mesh.m_PathID!=o.path_id or len(d.m_Bones)!=count:continue
            ids=[p.m_PathID if p.m_FileID==0 else 0 for p in d.m_Bones];parts={i:pack.objects[pack.by_id[o.assets_file.name,i]].read() for i in {*ids} if (o.assets_file.name,i) in pack.by_id};plain=[str(pack.objects[pack.by_id[o.assets_file.name,parts[i].m_GameObject.m_PathID]].peek_name() or "") if i in parts else "" for i in ids]
        except Exception:continue
        many={};[many.__setitem__(n.casefold(),many.get(n.casefold(),0)+1) for n in plain]
        names={j:n if n and many[n.casefold()]==1 and len(n.encode())<50 and gltf.plain(n)==n and n!="neutral_bone" else f"{n[:30] or 'bone'}#{j}" for j,n in enumerate(plain)};above={};at={i:j for j,i in reversed(list(enumerate(ids))) if i}
        for j,i in enumerate(ids):
            seen=set();up=i
            while up and up not in seen and len(seen)<500:
                seen.add(up);t=parts.get(up)
                if t is None:
                    if (k:=pack.by_id.get((o.assets_file.name,up))) is None:break
                    try:t=pack.objects[k].read()
                    except Exception:break
                up=t.m_Father.m_PathID if t.m_Father.m_FileID==0 else 0
                if up in at and at[up]!=j:above[j]=at[up];break
        return names,above
    return {j:f"bone {j}" for j in range(count)},{}
def _bones(g,s):
    """The skeleton in the pose that the mesh was bound in. A bone gets no size, because Blender drops one at rest. Gives the number of the skin."""
    n=g.d["nodes"];first=len(n);world=[]
    for m in s.d.m_BindPose:
        w=gltf.back(bind(m));t=gltf.placed({"matrix":w}) if w else None;world.append(gltf._own({"translation":t[0],"rotation":t[1]}) if t else [*gltf.SAME[:12],*(w[12:15] if w else (0,0,0)),1])
    for j,w in enumerate(world):
        up=s.above.get(j);own=gltf.times(gltf.back(world[up]),w) if up is not None else w;t=gltf.placed({"matrix":own});n.append({"name":s.names[j],"translation":list(t[0]),"rotation":list(t[1])})
    for j in range(len(world)):(n[first+s.above[j]] if j in s.above else n[0]).setdefault("children",[]).append(first+j)
    g.d["skins"].append({"joints":list(range(first,first+len(world))),"inverseBindMatrices":g.column([gltf.back(w) for w in world],"MAT4",5126,target=None)});return len(g.d["skins"])-1
def wears(pack,row):
    """[path of the material or None] of the first object of this bundle that shows the mesh, one for each of its parts."""
    o=pack.objects[row["path"]];here=(o.assets_file.name,o.path_id);where={};first=None
    for x in pack.objects.values():
        if x.type.name in ("MeshFilter","SkinnedMeshRenderer","MeshRenderer") and x.assets_file is o.assets_file:
            try:d=x.read()
            except Exception:continue
            if x.type.name!="MeshFilter":where[d.m_GameObject.m_PathID]=[p.m_PathID if p.m_FileID==0 else 0 for p in d.m_Materials]
            if x.type.name!="MeshRenderer" and d.m_Mesh.m_FileID==0 and d.m_Mesh.m_PathID==o.path_id and first is None:first=d.m_GameObject.m_PathID
    return [pack.by_id.get((here[0],i)) for i in where.get(first,())]
def to_glb(pack,row,picture=lambda name:None):
    """(.glb, what is in it). picture: gives the PNG of a texture by its path in the bundle, or None."""
    from .purpose import UNITY
    s=_open(pack,row);key=row["path"][len(NAME):].rsplit(".",1)[0];g=gltf.Glb({"model":"unity","version":pack.version});shown={};said=[];mats=[]
    for i,path in enumerate(wears(pack,row)[:len(s.parts)] or [None]*len(s.parts)):
        mat={"name":path.split("/",1)[1].rsplit(".",1)[0] if path else f"part {i+1}","pbrMetallicRoughness":{"metallicFactor":0,"roughnessFactor":.8}};use=pack.wears(path) if path else {}
        for k,where in (("color","baseColorTexture"),("normal","normalTexture")):
            name=use.get(k)
            if name is None:continue
            if name not in shown:png=picture(name);shown[name]=None if png is None else g.picture(png,name.rsplit("/",1)[-1])
            if shown[name] is not None:(mat["pbrMetallicRoughness"] if k=="color" else mat)[where]={"index":shown[name]}
        mats.append(mat);said.append({"material":mat["name"],"textures":use})
    while len(mats)<len(s.parts):mats.append({"name":f"part {len(mats)+1}"})
    good=bool(s.bones);root={"name":key};body=root
    if good:body={"name":key};root["name"]="Unity";root["children"]=[1]
    g.d["nodes"].append(root)
    if good:g.d["nodes"].append(body);body["skin"]=_bones(g,s)
    body["mesh"]=g.mesh(key,at=nif._clean(s.at),faces=s.faces,parts=list(zip(s.parts,mats)),uv=nif._clean(s.uv),normals=s.normals,colors=s.colors,numbers=True,joints=s.joints,weights=[tuple(w/sum(x) for w in x) if sum(x)>1e-3 else (1.0,0.0,0.0,0.0) for x in s.weights])
    return bytes(g),{"shapes":[{"name":key,"vertices":s.count,"faces":len(s.faces),"parts":said,"bones":len(s.d.m_BindPose or ()),**({"more_than_four_bones":True} if s.many else {})}],"pictures":sum(v is not None for v in shown.values())}
def from_glb(pack,row,new):
    """(the bytes of the object, what changed) with the geometry of a .glb that to_glb made and an editor changed."""
    s=_open(pack,row);o=pack.objects[row["path"]];d=s.d;key=row["path"][len(NAME):].rsplit(".",1)[0];raw=bytes(o.get_raw_data());all_=gltf.read(new);mine=[m for m in all_ if any(x==key or x.rpartition(".")[0]==key and x.rpartition(".")[2].isdigit() for x in (m["node"],m["name"]))]
    if len(mine)!=1:raise ValueError("The .glb holds no mesh with the name of this one. Keep the name in the editor" if not mine else "The mesh comes twice in the .glb. Join its copies, or remove one")
    m=mine[0];kept=o.data
    if not m["at"] or not m["faces"]:raise ValueError("The new mesh is empty")
    try:
        unity._safe(d.save)
        if o.data!=raw:raise ValueError("UnityPy does not write this mesh back as it was, so it is not changed")
        whole=nif._home(key,m,{n:gltf.SAME for n in s.names.values()} if s.bones else {"":gltf.SAME});m["loose"]=max(abs(v) for p in m["at"] for v in p)*4e-6  # meters: a small thing moves by little
        back=nif._back(s,m);r=s.anew(m) if back is None else nif._same(None,s,back,None)
        if back is not None and (painted:=s.paint(back)):r={**r,"state":"changed in place",**painted}
        if r["state"]=="the same":return raw,{**r,"left_out":len(all_)-1}
        v=d.m_VertexData;v.m_VertexCount=s.count;v.m_DataSize=bytes(s.data)
        if d.m_StreamData:d.m_StreamData.path="";d.m_StreamData.offset=0;d.m_StreamData.size=0
        unity._safe(d.save);return bytes(o.data),{**r,"left_out":len(all_)-1,**({"moved_as_a_whole":True} if whole else {})}
    finally:o.data=kept
