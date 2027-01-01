"""Models of REDengine 4 (.mesh, a CMesh in a CR2W file) as .glb and back, with the same plain lists (gltf.py) and the same care for vertices (nif.py) as the models of other games.

The resource says for each part which numbers a vertex has, in which form and in which stream, so nothing is guessed from a version. Places are kept as 16 bits between two
corners that all parts share. The engine has z up, turns its faces the other way and starts v at the bottom; the .glb has all three as glTF wants them. What is written is only
the numbers that changed. A model names its own bones and says where each one stood when it was bound; which one hangs on which only its .rig knows: with it (hangs) the .glb has the tree, without it they stand side by side.
Axes, faces and numbers were held against the .glb that WolvenKit makes of the same model (scripts/pilot-red.py)."""
import struct
from . import cr2w,gltf,nif,nifskin
from .cr2w import Node

ODD="This model of REDengine is kept in a way that is not handled here"
SIZE={"PT_Float1":4,"PT_Float2":8,"PT_Float3":12,"PT_Float4":16,"PT_Float16_2":4,"PT_Float16_4":8,"PT_UShort1":2,"PT_UShort2":4,"PT_UShort4":8,"PT_UShort4N":8,"PT_Short1":2,"PT_Short2":4,"PT_Short4":8,"PT_Short4N":8,"PT_UInt1":4,"PT_UInt2":8,"PT_UInt3":12,"PT_UInt4":16,"PT_Int1":4,"PT_Int2":8,"PT_Int3":12,"PT_Int4":16,"PT_Color":4,"PT_UByte1":1,"PT_UByte4":4,"PT_UByte4N":4,"PT_Byte4N":4,"PT_Dec4":4}
KNOWN={("PS_Position",0):("place",("PT_Short4N",)),("PS_Normal",0):("normal",("PT_Dec4",)),("PS_Tangent",0):("tangent",("PT_Dec4",)),("PS_TexCoord",0):("uv",("PT_Float16_2",)),("PS_Color",0):("color",("PT_Color",)),("PS_SkinIndices",0):("bone",("PT_UByte4",)),("PS_SkinWeights",0):("weight",("PT_UByte4N",)),("PS_SkinIndices",1):("bone 2",("PT_UByte4",)),("PS_SkinWeights",1):("weight 2",("PT_UByte4N",))}
_AXES=[1,0,0,0,0,0,-1,0,0,1,0,0,0,0,0,1]
_out=lambda p:(p[0],p[2],-p[1]);_in=lambda p:(p[0],-p[2],p[1])
def _dec(v):return tuple((v>>s&1023)/1023*2-1 for s in (0,10,20))
def _enc(p,old):return sum(max(0,min(1023,round((x+1)/2*1023)))<<s for x,s in zip(p,(0,10,20)))|old&0xc0000000
def _sure(read):
    """A value of another kind than the engine writes there is a damaged file, and no fault of the program."""
    def safe(*a):
        try:return read(*a)
        except (TypeError,AttributeError,KeyError,IndexError,struct.error,OverflowError) as e:raise ValueError(ODD) from e
    safe.__doc__=read.__doc__;return safe
class Part:
    """What nif._back and nif._same ask of a shape: at, uv, normals, colors, faces, places, tangents, as_uv and put."""
    bones=();skin=None;weights=();joints=()
    def __init__(self,model,i,c):
        self.model=model;self.i=i;self.c=c;v=c["chunkVertices"];self.count=n=c.get("numVertices",default=0);strides=[x.v for x in v["vertexLayout"]["slotStrides"].v];starts=[x.v for x in v["byteOffsets"].v];self.places={};self.more={};self.streams={};at={};b=model.data;bad=ValueError("This model is damaged")
        for e in v["vertexLayout"]["elements"].v:
            if e.get("streamType",default="ST_PerVertex")!="ST_PerVertex":continue
            kind,use,which,s=e.get("type"),e.get("usage"),e.get("usageIndex",default=0),e.get("streamIndex",default=0)
            if kind is None:kind="PT_Float1"  # the one that is left out, as the width of its stream shows
            if kind not in SIZE or s>=len(starts) or s>=len(strides):raise ValueError(f"{ODD} ({kind})"[:200])
            off=at.get(s,0);at[s]=off+SIZE[kind];name,good=KNOWN.get((use,which),(None,()))
            if name and kind in good:self.places[name]=(starts[s]+off,kind,strides[s])
            elif name=="place":raise ValueError(f"{ODD} ({kind})"[:200])
            else:self.more[use,which]=(starts[s]+off,kind,strides[s])
            self.streams[s]=(starts[s],strides[s])
        if not n or "place" not in self.places or any(at[s]>strides[s] for s in at) or any(a+w*n>model.faces_at for a,w in self.streams.values()):raise bad
        if c.get("chunkIndices","pe",default="IBCT_IndexUInt")!="IBCT_IndexUShort":raise ValueError(f"{ODD} (indices)")
        k=c.get("numIndices",default=0);self.index=model.faces_at+c.get("chunkIndices","teOffset",default=0)
        if k%3 or self.index+2*k>len(b):raise bad
        x=struct.unpack_from(f"<{k}H",b,self.index)
        if x and max(x)>=n:raise bad
        self.faces=[(x[j+1],x[j],x[j+2]) for j in range(0,k,3)];self.read()
        self.name=f"part {i} lod {c.get('lodMask',default=0)}";self.tangents="tangent" in self.places
    def _rows(self,name,form):
        if name not in self.places:return []
        a,_,w=self.places[name];r=struct.Struct("<"+form);return [r.unpack_from(self.model.data,a+w*i) for i in range(self.count)]
    def read(self):
        s,o=self.model.scale,self.model.offset;self.at=[_out([max(-1,x/32767)*a+b for x,a,b in zip(p,s,o)]) for p in self._rows("place","3h")];self.normals=[_out(_dec(x)) for x,in self._rows("normal","I")];self.uv=[(u,1-v) for u,v in self._rows("uv","2e")];self.colors=self._rows("color","4B");self.hold()
    def hold(self):
        """The bones of each vertex. A .glb takes four; of eight, the strongest four are shown."""
        m=self.model;self.names=m.names;self.bones=();self.skin=None;self.weights=self.joints=();self.most=0;four=("bone","weight"),("bone 2","weight 2")
        if not m.names or not set(four[0])<=self.places.keys() or len(set(four[1])&self.places.keys())==1:return
        rows=[[] for _ in range(self.count)]
        for bone,weight in four:
            for row,j,w in zip(rows,self._rows(bone,"4B"),self._rows(weight,"4B")):row+=[(y/255,x) for x,y in zip(j,w) if y]
        if any(j>=len(m.names) for r in rows for _,j in r):return
        self.most=max(map(len,rows));rows=[(sorted(r,key=lambda x:-x[0])+[(0.0,0)]*4)[:4] for r in rows];self.bones=tuple(range(len(m.names)));self.skin={"bones":self.bones};self.weights=[tuple(w for w,_ in r) for r in rows];self.joints=[tuple(j for _,j in r) for r in rows]
    def as_uv(self,uv):u,v=struct.unpack("<2e",struct.pack("<2e",uv[0],1-uv[1]));return u,1-v
    def set(self,i,x):
        b=self.model.data
        def to(name):a,_,w=self.places[name];return a+w*i
        if "at" in x:struct.pack_into("<3h",b,to("place"),*self.model.small(_in(x["at"])))
        if "uv" in x:struct.pack_into("<2e",b,to("uv"),x["uv"][0],1-x["uv"][1])
        if "normal" in x:k=to("normal");struct.pack_into("<I",b,k,_enc(_in(x["normal"]),struct.unpack_from("<I",b,k)[0]))
        if "bi" in x and self.tangents:k=to("tangent");struct.pack_into("<I",b,k,_enc(_in(x["bi"]),struct.unpack_from("<I",b,k)[0]))  # kept along u, as Unity does
        if "color" in x:struct.pack_into("<4B",b,to("color"),*(max(0,min(255,round(v*255))) for v in x["color"]))
        if "held" in x:
            row=(x["held"]+[(0,0.0)]*4)[:4];w=[round(v*255) for _,v in row];w[0]+=255-sum(w);struct.pack_into("<4B",b,to("bone"),*(j for j,_ in row));struct.pack_into("<4B",b,to("weight"),*w)
            if "bone 2" in self.places:struct.pack_into("<4B",b,to("bone 2"),*bytes(4));struct.pack_into("<4B",b,to("weight 2"),*bytes(4))
    def put(self,todo,_,at=None):
        if at:self.model.room([_in(p) for p in at])
        for i,x in todo.items():self.set(i,x)
class Model:
    def __init__(self,b):
        self.f=f=cr2w.File(b).unpacked();root=f.objects[0] if f.objects else None
        if root is None or root.type!="CMesh" or root.kind!="class":raise ValueError("This resource of REDengine is no model")
        self._read(f,root)
    @_sure
    def _read(self,f,root):
        self.root=root;at=root.get("renderResourceBlob")
        if at is None:raise ValueError("This model holds no geometry of its own. It belongs to another one and only changes its materials")
        self.blob=blob=f.objects[at]
        if blob.type!="rendRenderMeshBlob" or blob.kind!="class":raise ValueError(ODD)
        self.head=h=blob["header"];self.buffer=blob.get("renderBuffer");self.data=bytearray(f.buffers[self.buffer][1]);self.faces_at=h.get("indexBufferOffset",default=0);q=lambda n,d:[h.get(n,a,default=d) for a in "XYZ"];self.scale=q("quantizationScale",1.0);self.offset=q("quantizationOffset",0.0)
        if self.faces_at+h.get("indexBufferSize",default=0)>len(self.data) or h.get("vertexBufferSize",default=0)>self.faces_at:raise ValueError("This model is damaged")
        self._bones(root);self.parts=[Part(self,i,c) for i,c in enumerate(h["renderChunkInfos"].v)]
        if not self.parts:raise ValueError("This model holds no geometry that is read here")
    def _bones(self,root):
        """names: {number of a bone: its name in the .glb}. stands: where each one stood when the model was bound to it, as glTF has it."""
        names=[str(x.v) for x in root["boneNames"].v] if "boneNames" in root.v else [];ways=root["boneRigMatrices"].v if "boneRigMatrices" in root.v else [];self.names={};self.stands=[]
        if not names or len(names)!=len(ways) or len(names)>256:return
        turn=lambda m:gltf.times(_AXES,gltf.times(m,gltf.back(_AXES)));stands=[gltf.back(turn([float(m.get(r,c,default=0.0)) for r in "XYZW" for c in "XYZW"])) for m in ways]
        if None in stands:return
        self.stands=stands;self.names={j:n if names.count(n)==1 else f"{n}#{j}" for j,n in enumerate(names)}
    def small(self,p):return [max(-32767,min(32767,round((x-o)/s*32767) if s else 0)) for x,s,o in zip(p,self.scale,self.offset)]
    def room(self,points):
        """The two corners moved apart when a point lies outside. Every place of every part is then written again."""
        if all(abs(x-o)<=s*(1+1e-6)+1e-9 for p in points for x,s,o in zip(p,self.scale,self.offset)):return
        now=[[_in(x) for x in p.at] for p in self.parts];all_=[p for r in now for p in r]+points
        for i,a in enumerate("XYZ"):
            lo,hi=min(p[i] for p in all_),max(p[i] for p in all_);self.scale[i]=max((hi-lo)/2,1e-6);self.offset[i]=(hi+lo)/2
            for name,v in (("quantizationScale",self.scale[i]),("quantizationOffset",self.offset[i])):self.head[name].v[a]=Node("Float","number",struct.unpack("<f",struct.pack("<f",v))[0]);(self.scale if name=="quantizationScale" else self.offset)[i]=self.head[name].v[a].v
        for p,r in zip(self.parts,now):
            a,_,w=p.places["place"]
            for i,x in enumerate(r):struct.pack_into("<3h",self.data,a+w*i,*self.small(x))
        self.wider=True
    wider=False
    def box(self,old):
        """The box around the model follows its points. old: the corners before."""
        box=self.root.v.get("boundingBox")
        if box is None or box.kind!="class" or not {"Min","Max"}<=box.v.keys():return
        now=self.corners();tight=all(abs(box.get(m,a,default=0.0)-old[k][i])<=1e-3*max(1,abs(old[k][i])) for k,m in enumerate(("Min","Max")) for i,a in enumerate("XYZ"))
        for k,m in enumerate(("Min","Max")):
            for i,a in enumerate("XYZ"):
                v=now[k][i] if tight else (min,max)[k](now[k][i],box.get(m,a,default=0.0));box[m].v[a]=Node("Float","number",struct.unpack("<f",struct.pack("<f",v))[0])
    def corners(self):
        p=[_in(x) for s in self.parts for x in s.at];return [[f(x[i] for x in p) for i in range(3)] for f in (min,max)]
    def anew(self,s,m):
        """Another geometry in the place of one part. The buffer is laid out again, each list at the next 16."""
        nv,nt=len(m["at"]),len(m["faces"])
        if "parameters" in self.root.v and self.root["parameters"].v or not s.skin and any(k in s.places for k in ("bone","bone 2")) or any(k[0] in ("PS_SkinIndices","PS_SkinWeights") for k in s.more):raise ValueError("Other vertices or faces are only written for a model without bones, or with bones that are read here, and without further data about its vertices. Move, or paint, the vertices that are there")
        if nv>65535:raise ValueError("A part of a model of REDengine takes 65535 vertices")
        for name,key in (("uv","uv"),("normal","normals")):
            if name in s.places and not m[key]:raise ValueError(f"The new mesh has no {key}. Export them too")
        held=nifskin.weights(s,m,self.names) if s.skin else None;fill={}
        for k,(a,kind,w) in s.more.items():
            seen={bytes(self.data[a+w*i:a+w*i+SIZE[kind]]) for i in range(s.count)}
            if len(seen)!=1:raise ValueError(f"The vertices of this model carry a number of their own ({k[0]}) that a new vertex would not have. Move, or paint, the vertices that are there")
            fill[k]=(a,w,seen.pop())
        pieces=[]
        for p in self.parts:
            for n,(a,w) in p.streams.items():pieces.append((a,w*p.count,p,n))
            pieces.append((p.index,6*len(p.faces),p,None))
        pieces.sort(key=lambda x:x[:2]);at=0
        for a,n,_,_ in pieces:
            if not 0<=a-at<16 or any(self.data[at:a]):raise ValueError(f"{ODD} (the order of its lists)")
            at=a+n
        if any(self.data[at:]) or len(self.data)-at>=16 or any(x[3] is None for x in pieces[:len(pieces)-len(self.parts)]):raise ValueError(f"{ODD} (the order of its lists)")
        self.room([_in(p) for p in m["at"]]);out=bytearray();moved={};old=bytes(self.data);first=None
        for a,n,p,k in pieces:
            out+=bytes(-len(out)%16)
            if k is None and first is None:first=len(out)
            moved[id(p),k]=len(out)
            out+=old[a:a+n] if p is not s else struct.pack(f"<{3*nt}H",*(i for x,y,z in m["faces"] for i in (y,x,z))) if k is None else (old[a:a+s.streams[k][1]]*nv)
        used=len(out);out+=bytes(-used%16);self.data=out;h=self.head;u=lambda t,v:Node(t,"number",v)
        for node,name,v in ((h,"vertexBufferSize",first),(h,"indexBufferOffset",first),(h,"indexBufferSize",len(out)-first),(s.c,"numVertices",nv),(s.c,"numIndices",3*nt)):node.v[name].v=v
        for p in self.parts:
            for k in p.streams:p.c["chunkVertices"]["byteOffsets"].v[k].v=moved[id(p),k]
            to=moved[id(p),None]-first;x=p.c["chunkIndices"]
            if to or "teOffset" in x.v:
                if "teOffset" in x.v:x.v["teOffset"].v=to
                else:x.v["teOffset"]=u("Uint32",to)
        self.faces_at=first;i=s.i;self.parts=[Part(self,j,p.c) for j,p in enumerate(self.parts)];s=self.parts[i]
        normals=[gltf._unit(x) for x in m["normals"]];tangents=nif.tangents(m["at"],m["uv"],normals,m["faces"]) if s.tangents and m["uv"] and normals else None;paint=m["colors"]
        if s.tangents and not tangents:raise ValueError("The new mesh needs normals and uv")
        for j in range(nv):s.set(j,{"at":m["at"][j],**({"held":held[j]} if held else {}),**({"uv":m["uv"][j]} if "uv" in s.places else {}),**({"normal":normals[j]} if "normal" in s.places else {}),**({"bi":tangents[1][j]} if tangents else {}),**({"color":paint[j] if paint else (1.0,)*4} if "color" in s.places else {})})
        return {"state":"built anew","vertices":nv,"faces":nt}
    def __bytes__(self):self.f.buffers[self.buffer][1:]=[bytes(self.data),len(self.data)];return bytes(self.f)
@_sure
def materials(f):
    """{name of a material of a CMesh: {name of a value: path of a texture}} of the ones that lie in the model itself, and the paths of the others under ""."""
    root=f.objects[0];out={};local=[];x=root.v.get("localMaterialBuffer")
    if x is not None and x.kind=="class" and x.get("rawData") is not None and "rawDataHeaders" in x.v:
        b=f.buffers[x.get("rawData")][1]
        for h in x["rawDataHeaders"].v:a,n=h.get("offset",default=0),h.get("size",default=0);local.append(cr2w.File(b[a:a+n]))
    far=[f.uses[n.v][0] for n in root["externalMaterials"].v if n.v is not None] if "externalMaterials" in root.v else []
    for e in root["materialEntries"].v if "materialEntries" in root.v else ():
        i,name=e.get("index",default=0),str(e.get("name"))
        if e.get("isLocalInstance",default=False):
            if i<len(local):out[name]=textures(local[i])
        elif i<len(far):out[name]={"":far[i]}
    return out
@_sure
def textures(f):
    """{name of a value: path} of the files that a material names, and its base under ""."""
    o=f.objects[0];v=o.v.get("(values)") if o.kind=="class" else None;base=o.get("baseMaterial") if o.kind=="class" else None;return {**({"":f.uses[base][0]} if base is not None else {}),**{str(k):f.uses[n.v][0] for k,n in (v.v.items() if v else ()) if n.kind=="file" and n.v is not None}}
@_sure
def _wears(s):
    """[name of the material of each part], as the first appearance says it."""
    a=s.root.v.get("appearances");o=s.f.objects[a.v[0].v] if a is not None and a.v and a.v[0].v is not None else None;x=o.v.get("chunkMaterials") if o is not None and o.kind=="class" else None;return [str(n.v) for n in x.v] if x is not None else []
def bones(b):
    """The names of the bones that a model stands on, as it writes them."""
    root=cr2w.File(b).objects[0];return [str(x.v) for x in root["boneNames"].v] if "boneNames" in root.v else []
def hangs(names,rig):
    """{number of a bone of the model: the one it hangs on}. rig: [(name, number above or -1, ...)] of a skeleton. A bone between two that the model does not have is stepped over."""
    at={n:i for i,n in enumerate(names) if names.count(n)==1};own={r[0]:i for i,r in enumerate(rig) if sum(x[0]==r[0] for x in rig)==1};out={}
    for n,j in at.items():
        i=own.get(n)
        while i is not None and (i:=rig[i][1])>=0:
            if rig[i][0] in at and own.get(rig[i][0])==i:out[j]=at[rig[i][0]];break
    return out
def to_glb(b,picture=lambda name:None,rig=None):
    """(.glb, what is in it). picture: gives the PNG of a texture by its path in the game, or None. rig: the bones of the .rig that belongs to it, as redmove.skeleton gives them: then each bone hangs on its own."""
    from .purpose import RED
    s=Model(b);g=gltf.Glb({"model":"redengine","version":s.f.version});names=_wears(s);shown={};said=[]
    try:mats=materials(s.f)
    except ValueError:mats={}
    if any(p.skin for p in s.parts):g.d["nodes"].append({"name":"Skeleton"});skin=g.bones(s.stands,s.names,above:=hangs(bones(b),rig) if rig else {})
    first=len(g.d["nodes"])
    for p in s.parts:
        name=names[p.i] if p.i<len(names) else f"part {p.i+1}";use=mats.get(name,{});mat={"name":name,"pbrMetallicRoughness":{"metallicFactor":0,"roughnessFactor":.8}};path=next((t for k,t in use.items() if RED.get(k)=="color"),None)
        if path:
            if path not in shown:png=picture(path);shown[path]=None if png is None else g.picture(png,path.replace("\\","/").rsplit("/",1)[-1])
            if shown[path] is not None:mat["pbrMetallicRoughness"]["baseColorTexture"]={"index":shown[path]}
        g.d["nodes"].append({"name":p.name,"mesh":g.mesh(p.name,at=nif._clean(p.at),faces=p.faces,uv=nif._clean(p.uv),normals=p.normals,colors=p.colors,material=mat,numbers=True,joints=p.joints,weights=[tuple(w/sum(x) for w in x) if sum(x)>1e-3 else (1.0,0.0,0.0,0.0) for x in p.weights]),**({"skin":skin} if p.skin else {})});said.append({"name":p.name,"vertices":p.count,"faces":len(p.faces),"material":name,"textures":use,**({"bones":len(p.bones),**({"more_than_four_bones":True} if p.most>4 else {})} if p.skin else {"bones":"they stay as they are and are not shown"} if "bone" in p.places or ("PS_SkinIndices",0) in p.more else {})})
    g.d["scenes"][0]["nodes"]=[*([0] if first else []),*range(first,first+len(s.parts))];return bytes(g),{"shapes":said,"pictures":sum(v is not None for v in shown.values()),**({"bones_that_hang_on_another":len(above),"bones":len(s.names)} if rig and first else {})}
def from_glb(b,new):
    """(the resource, [what changed in each part]) with the geometry of a .glb that to_glb made and an editor changed."""
    s=Model(b);old=s.corners();all_=gltf.read(new);said=[];plain=lambda x:gltf.plain(x);used=0
    for i in range(len(s.parts)):
        p=s.parts[i];mine=[m for m in all_ if p.name in (plain(m["node"]),plain(m["name"]),m["node"],m["name"])]
        if len(mine)>1:raise ValueError(f"The shape {p.name} comes twice in the .glb. Join its copies, or remove one")
        if not mine:said.append({"shape":p.name,"state":"not in the .glb, stays as it was"});continue
        m=mine[0];used+=1
        if not m["at"] or not m["faces"]:raise ValueError("The new mesh is empty")
        whole=nif._home(p.name,m,{n:gltf.SAME for n in s.names.values()} if p.skin and m.get("held") else {"":gltf.SAME});m["loose"]=max(2e-6,*((max(abs(v) for x in m["at"] for v in x)*4e-6,) if p.skin else ()),*(x*1.01/32767 for x in s.scale));back=nif._back(p,m)
        # A point that an editor wrote a little beside its step of 16 bits is the same point.
        if back is None:r=s.anew(p,m)
        else:
            r=nif._same(None,p,back,None);todo=nifskin.painted(p,back,s.names)
            for j,row in todo.items():p.set(j,{"held":row})
            if todo:r={**r,"state":"changed in place","weights":len(todo)}
        said.append({"shape":p.name,**r,**({"moved_as_a_whole":True} if whole else {})})
        for q in s.parts:q.read()
    if not used:raise ValueError("The .glb holds no mesh with the name of a part of this model. Keep the names in the editor")
    if all(x["state"] in ("the same","not in the .glb, stays as it was") for x in said):return b,said
    s.box(old);made=bytes(s);Model(made);return made,said
