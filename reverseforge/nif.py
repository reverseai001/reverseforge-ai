"""Models of the Creation Engine (.nif 20.2.0.7): the table of parts, geometry, materials, nodes and skins, and geometry put back.

The file says the size of every part. A part that is not read here, or that does not end exactly where its reader ends, stays an unknown one:
it is named, and written back byte by byte. Only the parts that a change touches are new. Skyrim Special Edition (stream 100) is what most
public models proved; Fallout 4 (130 to 139) has the same parts with other widths. Skyrim of 2011 (83)
keeps each kind of number of its vertices in a list of its own; Old brings them into the same form. The layout follows the public description of the format; no code of others is here (Nifly and nif.xml are GPL-3.0)."""
import math
import struct
from collections import Counter
from . import gltf,nifmove,nifskin

OLD=("NiTriShape","BSLODTriShape");SHAPES=("BSTriShape","BSDynamicTriShape","BSSubIndexTriShape","BSMeshLODTriShape");NODES=("NiNode","BSFadeNode","BSLeafAnimNode","BSTreeNode","BSMultiBoundNode","NiSwitchNode","BSOrderedNode","BSValueNode","BSBlastNode","BSDamageStage","NiBillboardNode","NiLODNode")
STREAMS={83:"Skyrim of 2011",100:"Skyrim Special Edition",130:"Fallout 4",132:"Fallout 4",139:"Fallout 4"}
# What each place in a set of textures is for, by the kind of the material. The place says it, not the name of the file.
SLOTS=("color","normal","glow","height","environment","environment mask","tint or subsurface","backlight or specular")
UV,UV2,NORMAL,TANGENT,COLOR,SKIN,EYE,FULL=2,4,8,16,32,64,256,1024
class R:
    def __init__(self,b,at=0):self.b=b;self.at=at
    def __call__(self,f):v=struct.unpack_from("<"+f,self.b,self.at);self.at+=struct.calcsize("<"+f);return v
    def one(self,f):return self(f)[0]
    def raw(self,n):
        if n<0 or self.at+n>len(self.b):raise ValueError("The model ends early")
        v=self.b[self.at:self.at+n];self.at+=n;return v
    def many(self,f,n):
        if n>50_000_000 or self.at+n*struct.calcsize("<"+f)>len(self.b):raise ValueError("The model ends early")
        return list(self(f"{n}{f}"))
class Nif:
    """kinds[i], blocks[i] (bytes), strings, roots. bytes(self) is the file again. A kind may become another one, and new parts may come behind the last one."""
    streams=STREAMS
    def __init__(self,b):
        try:self._read(b)
        except (struct.error,IndexError,UnicodeDecodeError) as e:raise ValueError("This model is damaged, or newer than this reader") from e
    def _read(self,b):
        end=b.find(b"\n",0,64)
        if not b.startswith(b"Gamebryo File Format, Version 20.2.0.7") or end<0:raise ValueError("Only models of the version 20.2.0.7 are taken apart here")
        r=R(b,end+1);version,little,self.user,n,self.stream=r("IBIII")
        if version!=0x14020007 or little!=1 or n>200_000:raise ValueError("Only models of the version 20.2.0.7 are taken apart here")
        if self.stream not in self.streams:raise ValueError(f"Models of the stream {self.stream} are not taken apart here")
        self._count=end+1+9
        for i in range(4 if self.stream==130 else 3):
            r.raw(r.one("B"))
            if not i and self.stream>130:r.one("I")
        self._at=r.at;types=[r.raw(r.one("I")).decode("latin-1") for _ in range(r.one("H"))];self._types=types;self._which=r.many("H",n);self.kinds=[types[x&0x7fff] for x in self._which];self._known=list(self.kinds);self._sizes=r.at;sizes=r.many("I",n);after=r.at
        count,_=r("II");self.strings=[r.raw(r.one("I")).decode("latin-1") for _ in range(count)];r.raw(4*r.one("I"));self._front=b[:self._sizes];self._middle=b[after:r.at];self.blocks=[r.raw(x) for x in sizes];self._end=b[r.at:];self.roots=r.many("i",r.one("I"))
        if r.at!=len(b):raise ValueError("Something lies behind the end of this model")
    def _head(self):
        if self.kinds==self._known:return self._front
        types=list(dict.fromkeys([*self._types,*self.kinds]));which=[w if old==k else types.index(k) for w,old,k in zip(self._which,self._known,self.kinds)]+[types.index(k) for k in self.kinds[len(self._known):]];c=self._count;row=[x.encode("latin-1") for x in types]
        return b"".join([self._front[:c],struct.pack("<I",len(self.blocks)),self._front[c+4:self._at],struct.pack("<H",len(types)),*(struct.pack("<I",len(x))+x for x in row),struct.pack(f"<{len(which)}H",*which)])
    def __bytes__(self):return b"".join([self._head(),struct.pack(f"<{len(self.blocks)}I",*map(len,self.blocks)),self._middle,*self.blocks,self._end])
    def name(self,i):return self.strings[i] if 0<=i<len(self.strings) else ""
    # ---- parts. Each reader has to end exactly at the end of its part, or the part counts as unknown.
    def part(self,i):
        """The part i as a dictionary, or None when it is not known here."""
        if not 0<=i<len(self.blocks):return None
        k=self.kinds[i];f=_READ.get(k) or (_node if k in NODES else _shape if k in SHAPES else None)
        if f is None:return None
        r=R(self.blocks[i])
        try:d=f(self,r,k)
        except (struct.error,ValueError,IndexError):return None
        return {"kind":k,**d} if d and (r.at==len(r.b) or d.get("open")) else None
    def _object(self,r):
        name=r.one("i");extra=r.many("i",r.one("I"));return {"name":self.name(name),"extra":extra,"controller":r.one("i")}
    def _placed(self,r):
        d=self._object(r);d["flags"]=r.one("I");d["at"]=r("3f");d["turn"]=r("9f");d["scale"]=r.one("f");d["properties"]=r.many("i",r.one("I")) if self.stream<=34 else [];d["collision"]=r.one("i");return d
def _node(n,r,k):
    d=n._placed(r);d["children"]=r.many("i",r.one("I"))
    if n.stream<130:d["effects"]=r.many("i",r.one("I"))
    d["open"]=k not in ("NiNode","BSFadeNode");return d
def _shape(n,r,k):
    if n.stream<100:return None
    d=n._placed(r);d["ball_at"]=r.at;d["ball"]=r("4f");d["skin"],d["shader"],d["alpha"]=r("3i");d["desc_at"]=r.at;desc=r.one("Q");d["desc"]=desc;nt=r.one("H" if n.stream<130 else "I");nv,size=r("HI");d["vertices"],d["triangles"]=nv,nt;d["data_at"]=r.at;d["data"]=d["faces"]=b""
    if size:
        d["data"]=r.raw(nv*(desc&15)*4);d["faces"]=r.raw(nt*6)
        if len(d["data"])+len(d["faces"])!=size:raise ValueError("The sizes do not agree")
    d["tail_at"]=r.at
    if n.stream==100:
        if x:=r.one("I"):r.raw(nv*6+nv*6+nt*6 if x else 0)
    if k=="BSDynamicTriShape":
        x=r.one("I");d["moving_at"]=r.at;d["moving"]=r.raw(x)
        if x!=nv*16:raise ValueError("The sizes do not agree")
    d["open"]=k in ("BSSubIndexTriShape","BSMeshLODTriShape");return d
def _oldshape(n,r,k):
    if n.stream>100:return None
    d=n._placed(r);d["data"],d["skin"]=r("2i");m=r.one("I");r.raw(8*m);r("iB");d["shader"],d["alpha"]=r("2i")
    if k=="BSLODTriShape":r("3I")
    return d
def _olddata(n,r,k):
    """Where each list starts, and how many there are. Every vertex has three numbers for its place, normal, tangent and bitangent, four for its color and two for its uv."""
    if n.stream>100:return None
    r.one("i");nv=r.one("H");r("BB");d={"vertices":nv};take=lambda name,size:d.__setitem__(name,r.at) or r.raw(nv*size)
    if r.one("B"):take("place",12)
    d["flags_at"]=r.at;flags=r.one("H");r.one("I")
    if r.one("B"):
        take("normal",12)
        if flags&0xF000:take("tangent",12);take("bi",12)
    d["ball_at"]=r.at;d["ball"]=r("4f")
    if r.one("B"):take("color",16)
    if flags&1:take("uv",8)
    d["more_at"]=r.at;r("Hi");d["count_at"]=r.at;nt,three=r("HI");d["triangles"]=nt
    if three!=nt*3:raise ValueError("The sizes do not agree")
    if r.one("B"):d["faces"]=r.at;r.raw(nt*6)
    for _ in range(r.one("H")):r.raw(2*r.one("H"))
    return d
def _skin(n,r,k):
    d=dict(zip(("bind","partition","root"),r("3i")));d["bones"]=r.many("i",r.one("I"))
    if k=="BSDismemberSkinInstance":d["body"]=[r("HH") for _ in range(r.one("I"))]
    return d
def _bind(n,r,k):
    move=lambda:{"turn":r("9f"),"at":r("3f"),"scale":r.one("f")};d={"whole":move()};count,has=r("IB");d["bones"]=[]
    for _ in range(count):
        b=move();b["ball"]=r("4f");m=r.one("H");b["weights"]=[r("Hf") for _ in range(m)] if has else [];d["bones"].append(b)
    return d
def _split(n,r,k):
    if n.stream!=100:return None
    count,size,step,desc=r("IIIQ");d={"desc":desc,"data_at":r.at,"data":r.raw(size),"parts":[]}
    if step!=(desc&15)*4 or size%max(1,step):raise ValueError("The sizes do not agree")
    for _ in range(count):
        nv,nt,nb,ns,nw=r("5H");p={"bones":r.many("H",nb),"map":r.many("H",nv) if r.one("B") else []}
        if r.one("B"):r.raw(nv*nw*4)
        if ns:raise ValueError("Strips are not read here")
        if r.one("B"):r.raw(nt*6)
        if r.one("B"):r.raw(nv*nw)
        r("BB");r.one("Q");p["faces"]=r.raw(nt*6);d["parts"].append(p)
    return d
def _newskin(n,r,k):d=dict(zip(("root","bind"),r("2i")));d["partition"]=-1;d["bones"]=r.many("i",r.one("I"));r.raw(12*r.one("I"));return d
def _newbind(n,r,k):return {"bones":[{"ball":r("4f"),"turn":r("9f"),"at":r("3f"),"scale":r.one("f"),"weights":[]} for _ in range(r.one("I"))]}
def _textures(n,r,k):return {"textures":[r.raw(r.one("I")).decode("latin-1") for _ in range(r.one("I"))]}
def _lighting(n,r,k):
    d={"type":r.one("I"),**n._object(r)};d["flags1"],d["flags2"]=r("II");d["uv_at"]=r("2f");d["uv_scale"]=r("2f");d["set"]=r.one("i");d["open"]=True
    d["glow"]=r("3f");d["glow_by"]=r.one("f")
    if n.stream<130:d["clamp"],d["opacity"],_,d["gloss"]=r("I3f");d["shine"]=r("3f");d["shine_by"]=r.one("f")
    return d
def _effect(n,r,k):
    d=n._object(r);d["flags1"],d["flags2"]=r("II");r("4f");d["source"]=r.raw(r.one("I")).decode("latin-1");d["open"]=True;return d
def _alpha(n,r,k):d=n._object(r);d["mode"],d["threshold"]=r("HB");return d
_READ={"NiTriShape":_oldshape,"BSLODTriShape":_oldshape,"NiTriShapeData":_olddata,"NiSkinInstance":_skin,"BSDismemberSkinInstance":_skin,"NiSkinData":_bind,"NiSkinPartition":_split,"BSSkin::Instance":_newskin,"BSSkin::BoneData":_newbind,"BSShaderTextureSet":_textures,"BSLightingShaderProperty":_lighting,"BSEffectShaderProperty":_effect,"NiAlphaProperty":_alpha}

# ---- vertices

def _places(desc,stream):
    """{what: (offset in bytes, form)} of one vertex, and its length."""
    f=desc>>44;out={};at=lambda s:(desc>>s&15)*4
    if f&1:out["place"]=(0,"3f" if stream==100 or f&FULL else "3e")
    if f&UV:out["uv"]=(at(8),"2e")
    if f&NORMAL:out["normal"]=(at(16),"3B")
    if f&TANGENT:out["tangent"]=(at(20),"3B")
    if f&COLOR:out["color"]=(at(24),"4B")
    if f&SKIN:out["weights"]=(at(28),"4e");out["joints"]=(at(28)+8,"4B")
    return out,(desc&15)*4
def _column(data,step,off,form):
    n=int(form[0]);k=form[1];return [struct.unpack_from("<"+form,data,i)[:n] for i in range(off,len(data),step)] if k!="B" else [tuple(data[i:i+n]) for i in range(off,len(data),step)]
_signed=lambda v:tuple(x/127.5-1 for x in v)
def _byte(x):return max(0,min(255,round((x+1)*127.5)))
class Shape:
    """One mesh in a form that does not depend on the game: places, uv, normals, tangents, colors, faces, joints and weights."""
    def __init__(self,n,i):
        self.nif=n;self.i=i;d=self.part=n.part(i)
        if not d or d["kind"] not in SHAPES:raise ValueError("This part is no geometry that is read here")
        self.name=d["name"];self.bones=[];self.skin=n.part(d["skin"]);self.split=self.skin and n.part(self.skin["partition"]);self.bind=self.skin and n.part(self.skin["bind"]);self.in_split=not d["data"] and bool(self.split and self.split["data"])
        if d["skin"]>=0 and not (self.skin and self.split and self.bind) and n.stream==100:raise ValueError("The skin of this shape is not read here")
        desc,data=(self.split["desc"],self.split["data"]) if self.in_split else (d["desc"],d["data"]);self.places,self.step=_places(desc,n.stream);self.raw=data;self.desc=desc
        if self.in_split and not d["vertices"] and self.step:d["vertices"]=len(data)//self.step  # some makers leave the count only in the skin
        if d["vertices"] and (not self.step or len(data)!=d["vertices"]*self.step):raise ValueError("The geometry of this shape is not where it is expected")
        if any(o+struct.calcsize("<"+f)>self.step for o,f in self.places.values()):raise ValueError("The table of the vertices is damaged")
        if self.in_split:
            # The faces of a skin lie in its parts, already with the numbers of the whole mesh.
            self.faces=[x for p in self.split["parts"] for x in struct.iter_unpack("<3H",p["faces"])]
        else:self.faces=list(struct.iter_unpack("<3H",d["faces"]))
        if self.faces and max(map(max,self.faces))>=d["vertices"]:raise ValueError("A face names a vertex that is not there")
        c=lambda k:_column(data,self.step,*self.places[k]) if k in self.places else []
        self.at=c("place") or ([x[:3] for x in struct.iter_unpack("<4f",d["moving"])] if d["kind"]=="BSDynamicTriShape" else []);self.uv=c("uv");self.normals=[_signed(x) for x in c("normal")];self.tangents=[_signed(x) for x in c("tangent")];self.colors=c("color");self.weights=c("weights");self.joints=c("joints")
        if d["kind"]=="BSDynamicTriShape":self.at=[x[:3] for x in struct.iter_unpack("<4f",d["moving"])]
        if self.skin and self.bind and len(self.bind["bones"])==len(self.skin["bones"]):self.bones=[(n.part(b) or {}).get("name","") for b in self.skin["bones"]]
    def as_uv(self,v):return struct.unpack("<2e",struct.pack("<2e",*v))
    def put(self,todo,blocks,at):
        """Writes todo, {vertex: what changes}, into the blocks. at: all places, when one of them moved."""
        d=self.part;old=self.raw;raw=bytearray(old);w=self.step
        for i,x in todo.items():r=bytearray(raw[i*w:i*w+w]);_row(r,self,**x);raw[i*w:i*w+w]=r
        raw=bytes(raw)
        if raw!=old:
            for i,o in ([(self.skin["partition"],self.split["data_at"])] if self.split and self.split["data"]==old else [])+([(self.i,d["data_at"])] if d["data"]==old else []):blocks[i]=blocks[i][:o]+raw+blocks[i][o+len(raw):]
        if at:
            x=bytearray(blocks[self.i])
            if d["kind"]=="BSDynamicTriShape":
                for i,v in todo.items():
                    if "at" in v:struct.pack_into("<3f",x,d["moving_at"]+16*i,*v["at"])
            if d["ball"][3]>0:x[d["ball_at"]:d["ball_at"]+16]=_ball(at)
            blocks[self.i]=bytes(x)
    def material(self):
        """{textures by their purpose, kind of shader, transparency} of this shape."""
        s=self.nif.part(self.part["shader"]) or {};a=self.nif.part(self.part["alpha"]);out={"shader":s.get("kind"),"type":s.get("type")};t=self.nif.part(s.get("set",-1))
        if t:out["textures"]={SLOTS[i] if i<len(SLOTS) else f"place {i}":x for i,x in enumerate(t["textures"]) if x}
        elif s.get("source"):out["textures"]={"color":s["source"]}
        if s.get("name") and s["name"].lower().endswith((".bgsm",".bgem")):out["material file"]=s["name"]
        if a:out["alpha"]={"blend":bool(a["mode"]&1),"test":bool(a["mode"]&512),"threshold":a["threshold"]}
        return out
class Old(Shape):
    """The same for Skyrim of 2011. The geometry is a part of its own, and the weights stand with the bones."""
    def __init__(self,n,i):
        self.nif=n;self.i=i;d=self.part=n.part(i);g=self.lists=d and n.part(d["data"])
        if not g or g["kind"]!="NiTriShapeData" or "place" not in g:raise ValueError("The geometry of this shape is not where it is expected")
        self.name=d["name"];self.split=None;self.skin=n.part(d["skin"]);self.bind=self.skin and n.part(self.skin["bind"]);self.bones=[];self.raw=b=n.blocks[d["data"]];nv=d["vertices"]=g["vertices"];d["ball"]=g["ball"];self.step=0;self.places={k:(g[k],f) for k,f in (("place","3f"),("normal","3f"),("tangent","3f"),("bi","3f"),("color","4f"),("uv","2f")) if k in g}
        if d["skin"]>=0 and not self.bind:raise ValueError("The skin of this shape is not read here")
        c=lambda k:list(struct.iter_unpack("<"+self.places[k][1],b[g[k]:g[k]+nv*struct.calcsize(self.places[k][1])])) if k in self.places else []
        self.at=c("place");self.uv=c("uv");self.normals=c("normal");self.tangents=c("tangent");self.colors=[tuple(max(0,min(255,round(v*255))) if math.isfinite(v) else 0 for v in x) for x in c("color")];self.faces=list(struct.iter_unpack("<3H",b[g["faces"]:g["faces"]+6*g["triangles"]])) if "faces" in g else [];self.weights=[];self.joints=[]
        if self.faces and max(map(max,self.faces))>=nv:raise ValueError("A face names a vertex that is not there")
        if self.skin:
            self.bones=[(n.part(x) or {}).get("name","") for x in self.skin["bones"]];by=[[] for _ in range(nv)]
            if len(self.bind["bones"])!=len(self.bones):raise ValueError("The skin of this shape is not read here")
            for j,x in enumerate(self.bind["bones"]):
                for v,w in x["weights"]:
                    if v>=nv:raise ValueError("The skin names a vertex that is not there")
                    if w>0:by[v].append((w,j))
            if len(self.bones)<=256:
                by=[(sorted(x,reverse=True)+[(0.0,0)]*4)[:4] for x in by];self.weights=[tuple(w for w,_ in x) for x in by];self.joints=[tuple(j for _,j in x) for x in by]
    def as_uv(self,v):return struct.unpack("<2f",struct.pack("<2f",*v))
    def put(self,todo,blocks,at):
        x=bytearray(self.raw);where={"at":"place"}
        for i,v in todo.items():
            for k,q in v.items():
                k=where.get(k,k)
                if k in self.places:o,f=self.places[k];struct.pack_into("<"+f,x,o+i*struct.calcsize(f),*q)
        if at and self.lists["ball"][3]>0:o=self.lists["ball_at"];x[o:o+16]=_ball(at)
        blocks[self.part["data"]]=bytes(x)
    def anew(self,blocks,rows,m):
        """The lists for other vertices. What stands before them and between them stays; lists of vertices that share a place are left out, they are only a help."""
        g=self.lists;b=self.raw;col=lambda k:b"".join(struct.pack("<"+self.places[k][1],*x[k]) for x in rows) if k in self.places else b"";end=lambda k,size:g[k]+g["vertices"]*size
        out=b[:4]+struct.pack("<H",len(rows))+b[6:g["place"]]+col("place")+b[end("place",12):g["normal"] if "normal" in g else g["ball_at"]]+col("normal")+col("tangent")+col("bi")+_ball(m["at"])
        out+=b[g["ball_at"]+16:g["ball_at"]+17]+col("color")+col("uv")+b[g["more_at"]:g["more_at"]+6]+struct.pack("<HIB",len(m["faces"]),3*len(m["faces"]),1)+b"".join(struct.pack("<3H",*f) for f in m["faces"])+struct.pack("<H",0);blocks[self.part["data"]]=out
def shapes(n):
    """(shapes that are read, [(number, kind, why)] of geometry that is not)"""
    out=[];no=[]
    for i,k in enumerate(n.kinds):
        if k in SHAPES or k in OLD and n.stream<=100:
            try:out.append((Old if k in OLD else Shape)(n,i))
            except (ValueError,struct.error) as e:no.append((i,k,str(e)))
        elif k in (*OLD,"NiTriStrips","BSSegmentedTriShape","NiParticleSystem","BSStripParticleSystem"):no.append((i,k,"This kind of geometry is not read here"))
    return out,no

# ---- to an editor and back

def _clean(rows):
    """Numbers that are none (public models hold some) as 0, because an open form cannot carry them."""
    return [x if all(map(math.isfinite,x)) else tuple(v if math.isfinite(v) else 0.0 for v in x) for x in rows]
def _key(s):return f"{s.name or s.part['kind']}#{s.i}"
def called(n,good=None):
    """{part: the name that it has in the .glb}. An editor finds things by their name, so one that comes twice gets the number of the part too, as every shape does."""
    all_={i:p["name"] or p["kind"] for i in range(len(n.blocks)) if (p:=n.part(i)) and "turn" in p};often=Counter(all_.values());shape={s.i:_key(s) for s in (good if good is not None else shapes(n)[0])}
    return {i:shape.get(i) or (x if often[x]==1 else f"{x}#{i}") for i,x in all_.items()}
def to_glb(b,picture=lambda name:None):
    """(.glb, what is in it). picture: gives the PNG of a texture by its path in the game, or None. The nodes and the skin go along to look at; what comes back is the geometry."""
    n=Nif(b);good,no=shapes(n)
    if not good and (no or not any(k in NODES for k in n.kinds)) and not nifmove.any_(n):raise ValueError("This model holds no geometry that is read here"+(f" ({no[0][1]})" if no else ""))
    g=gltf.Glb({"model":"nif","stream":n.stream});d=g.d;d["nodes"].append({"name":"Z up","rotation":[-math.sqrt(.5),0,0,math.sqrt(.5)],"children":[]});at={};names=called(n,good);shown={}
    def put(i,seen):
        p=n.part(i)
        if p is None or i in at or len(seen)>200 or "turn" not in p:return None
        k=at[i]=len(d["nodes"]);d["nodes"].append({"name":names[i]})
        if any(p["at"]):d["nodes"][k]["translation"]=list(p["at"])
        if max(abs(a-b) for a,b in zip(p["turn"],(1,0,0,0,1,0,0,0,1)))>1e-6:d["nodes"][k]["rotation"]=gltf.turned(p["turn"])
        if p["scale"]!=1:d["nodes"][k]["scale"]=[p["scale"]]*3
        if c:=[x for x in (put(c,seen|{i}) for c in p.get("children",())) if x is not None]:d["nodes"][k]["children"]=c
        return k
    top=[x for x in (put(r,frozenset()) for r in n.roots) if x is not None]
    for s in good:
        if s.i not in at and (k:=put(s.i,frozenset())) is not None:top.append(k)
    d["nodes"][0]["children"]=top;sizes=_bound(d,good,at,not nifmove.any_(n))
    for s in good:
        m=s.material();mat={"name":_key(s),"pbrMetallicRoughness":{"metallicFactor":0,"roughnessFactor":.8},"extras":{"material":m}};t=m.get("textures",{})
        for use,where in (("color","baseColorTexture"),("normal","normalTexture")):
            name=t.get(use)
            if not name or use=="normal" and name.lower().endswith("_msn.dds"):continue  # normals of the model, not of its surface: glTF has no such thing
            if name not in shown:png=picture(name);shown[name]=None if png is None else g.picture(png,name.replace("\\","/").rsplit("/",1)[-1])
            if shown[name] is not None:(mat["pbrMetallicRoughness"] if use=="color" else mat)[where]={"index":shown[name]}
        if a:=m.get("alpha"):mat.update({"alphaMode":"MASK","alphaCutoff":a["threshold"]/255} if a["test"] and not a["blend"] else {"alphaMode":"BLEND"} if a["blend"] else {})
        skin=bool(s.bones and s.weights) and all(b in at for b in s.skin["bones"]);k=g.mesh(_key(s),at=_clean(s.at),faces=s.faces,uv=_clean(s.uv),normals=s.normals,colors=s.colors,numbers=True,joints=s.joints if skin else (),weights=[tuple(w/sum(x) for w in x) if sum(x)>1e-3 else (1.0,0.0,0.0,0.0) for x in _clean(s.weights)] if skin else (),material=mat);node=d["nodes"][at[s.i]];node["mesh"]=k
        if skin:
            d["skins"].append({"joints":[at[b] for b in s.skin["bones"]],"inverseBindMatrices":g.column([[v*(sizes.get(at[b],1) if k%4<3 else 1) for k,v in enumerate(_rest(q))] for b,q in zip(s.skin["bones"],s.bind["bones"])],"MAT4",5126,target=None)});node["skin"]=len(d["skins"])-1
    moves=nifmove.add(n,g,at)
    return bytes(g),{**moves,"shapes":[{"name":_key(s),"vertices":len(s.at),"faces":len(s.faces),"bones":len(s.bones),**s.material()} for s in good],"not_read":[{"part":i,"kind":k,"why":w} for i,k,w in no],"nodes":len(at),"pictures":sum(v is not None for v in shown.values())}
def _bound(d,good,at,plain):
    """Puts the bones where the skins were bound to them. The nodes of a part of a body often stand elsewhere, because the game brings its own skeleton, and an editor
    can keep only one pose: the one that the skins agree on.

    Blender has no size for a bone at rest: it drops it, and the whole mesh comes back larger. So (plain) a bone gets none, and its size goes into the matrix of the skin, which makes
    the same product. Gives {node: this size}. A model with movements keeps the sizes, because its movements count on them."""
    nodes=d["nodes"];up={c:i for i,x in enumerate(nodes) for c in x.get("children",())};fixed={};sizes={}
    def world(i):
        if i in fixed:return fixed[i]
        m=gltf._own(nodes[i]);return gltf.times(world(up[i]),m) if i in up else m
    for s in good:
        if not s.bones or not s.weights or not all(b in at for b in s.skin["bones"]):continue
        rest=[_rest(q) for q in s.bind["bones"]];bones=[at[b] for b in s.skin["bones"]];stand=next((gltf.times(fixed[b],[v*(sizes.get(b,1) if k%4<3 else 1) for k,v in enumerate(m)]) for b,m in zip(bones,rest) if b in fixed),None) or world(at[s.i])
        for b,m in zip(bones,rest):
            if b not in fixed and (i:=gltf.back(m)):
                w=fixed[b]=gltf.times(stand,i);z=abs(gltf.dot3(w))**(1/3)
                if plain and z>1e-6 and abs(z-1)>1e-5:sizes[b]=z;fixed[b]=[v/z if k<12 else v for k,v in enumerate(w)]
    old={i:world(i) for i in fixed}
    for i,x in enumerate(nodes):
        if i not in fixed and up.get(i) in sizes:  # what hangs on such a bone keeps its size
            z=sizes[up[i]];x["matrix"]=[v*z if k%4<3 else v for k,v in enumerate(gltf._own(x))]
            for k in ("translation","rotation","scale"):x.pop(k,None)
    for i,m in old.items():
        over=gltf.back(world(up[i])) if i in up else gltf.SAME
        if over and max(abs(a-b) for a,b in zip(gltf.times(over,m),gltf._own(nodes[i])))>1e-5:
            for k in ("translation","rotation","scale"):nodes[i].pop(k,None)
            m=gltf.times(over,m);t=gltf.placed({"matrix":m})  # what an animation moves may not stand by a matrix
            nodes[i].update({"translation":t[0],"rotation":t[1],"scale":t[2]} if t and max(abs(a-b)/max(1,abs(b)) for a,b in zip(gltf._own({"translation":t[0],"rotation":t[1],"scale":t[2]}),m))<1e-5 else {"matrix":m})
    return sizes
def _rest(q):t,z=q["turn"],q["scale"];return [t[0]*z,t[3]*z,t[6]*z,0,t[1]*z,t[4]*z,t[7]*z,0,t[2]*z,t[5]*z,t[8]*z,0,*q["at"],1]
def tangents(at,uv,normals,faces):
    """(tangents, bitangents) as these games keep them: along V, and along U, both square to the normal."""
    n=len(at);du=[[0.0]*3 for _ in range(n)];dv=[[0.0]*3 for _ in range(n)]
    for a,b,c in faces:
        p,q,r=at[a],at[b],at[c];e=[q[i]-p[i] for i in range(3)];f=[r[i]-p[i] for i in range(3)];x1,y1=uv[b][0]-uv[a][0],uv[b][1]-uv[a][1];x2,y2=uv[c][0]-uv[a][0],uv[c][1]-uv[a][1];s=1 if x1*y2-x2*y1>=0 else -1
        u=_unit([(e[i]*y2-f[i]*y1)*s for i in range(3)]);v=_unit([(f[i]*x1-e[i]*x2)*s for i in range(3)])
        for i in (a,b,c):
            for j in range(3):du[i][j]+=u[j];dv[i][j]+=v[j]
    def square(v,n):
        k=sum(a*b for a,b in zip(v,n));w=[a-k*b for a,b in zip(v,n)]
        if math.hypot(*w)<1e-6:w=[-n[1],n[0],0.0] if abs(n[2])<.9 else [0.0,-n[2],n[1]]
        return _unit(w)
    return [square(a,b) for a,b in zip(dv,normals)],[square(a,b) for a,b in zip(du,normals)]
def _unit(v):n=math.sqrt(sum(x*x for x in v));return [x/n for x in v] if n>1e-12 else [0.0]*3
def _ball(at):
    lo=[min(p[i] for p in at) for i in range(3)];hi=[max(p[i] for p in at) for i in range(3)];c=[(a+b)/2 for a,b in zip(lo,hi)];return struct.pack("<4f",*c,max(math.dist(p,c) for p in at))
def _row(row,s,at=None,uv=None,normal=None,tangent=None,bi=None,color=None,held=None):
    """Writes into the bytes of one vertex only what is given."""
    p=s.places;wide=p.get("place",(0,"3f"))[1]
    if at is not None and "place" in p:struct.pack_into("<"+wide,row,0,*at)
    if uv is not None:struct.pack_into("<2e",row,p["uv"][0],*uv)
    if normal is not None:row[p["normal"][0]:p["normal"][0]+3]=bytes(map(_byte,normal))
    if tangent is not None:
        o,q=p["tangent"][0],p["normal"][0];row[o:o+3]=bytes(map(_byte,tangent));row[q+3]=_byte(bi[1]);row[o+3]=_byte(bi[2])
        if "place" in p:struct.pack_into("<f" if wide=="3f" else "<e",row,12 if wide=="3f" else 6,bi[0])
    if held is not None:x=(held+[(0,0.0)]*4)[:4];struct.pack_into("<4e4B",row,p["weights"][0],*(w for _,w in x),*(j for j,_ in x))
    if color is not None:row[p["color"][0]:p["color"][0]+4]=bytes(max(0,min(255,round(c*255))) for c in color)
def from_glb(b,new):
    """(.nif, what changed) with the geometry of a .glb that to_glb made and an editor changed. Every part that no change touches stays byte by byte.

    An editor may number the vertices anew, or part one into several. As long as the faces are the same ones, each vertex finds its old place, and
    only what differs is written. With other faces, a mesh is built anew; one of Skyrim with a skin too, with the weights of the .glb (nifskin.py)."""
    n=Nif(b);good,_=shapes(n)
    if not good:
        blocks=list(n.blocks);said=nifmove.back(n,blocks,new)
        if not said:raise ValueError("This model holds no geometry that is read here, only bones or other parts. They can be looked at in the .glb, and a change to them is not brought back")
        n.blocks=blocks;out=bytes(n);Nif(out);return out,said
    by={_key(s):s for s in good};come={};said=[];blocks=list(n.blocks);names=called(n,good);first=to_glb(b)[0];before={x["node"]:x["where"] for x in gltf.read(first)}
    for m in gltf.read(new,first):
        k=next((k for x in (m["node"],m["name"]) for k in by if x==k or x.rpartition(".")[0]==k and x.rpartition(".")[2].isdigit()),None)
        if k is None:said.append({"shape":m["node"] or m["name"],"state":"not in this model, left out"});continue
        if k in come:raise ValueError(f"The shape {k} comes twice. Join its copies, or remove one")
        come[k]=m
    if not come:raise ValueError("No shape of the .glb has the name of a shape of this model (name#number). Keep the names in the editor")
    for k,s in by.items():
        if k not in come:said.append({"shape":k,"state":"not in the .glb, kept as it was"});continue
        m=come[k]
        if not m["at"] or not m["faces"]:raise ValueError(f"The shape {k} is empty")
        whole=_home(k,m,before[k]);back=_back(s,m);other=nifskin.moved(n,s,back,names) if back is not None else 0;fixed=other and _fixed(n,s)
        r=_anew(n,s,m,blocks) if back is None else {**_anew(n,s,back,blocks),"weights":other} if other and not fixed else {**_same(n,s,back,blocks),**({"weights_left_out":other,"why":fixed} if other else {})}
        said.append({"shape":k,**r,**({"moved_as_a_whole":True} if whole and not s.bones else {})})
    said+=nifmove.back(n,blocks,new);n.blocks=blocks;out=bytes(n);again=Nif(out)
    if again.blocks!=blocks or len(shapes(again)[0])!=len(good):raise ValueError("The new model does not read back as it was written")
    return out,said
def _home(k,m,before):
    """Brings the points of m back into the space of the old shape, and says if they were in another one.

    An editor may write a mesh in the space of its bones, and a person may move the whole object and not its points. Both show in the matrices: a point that
    nobody touched lands at the same place of the scene, by the old matrix and by the new one. A part that an animation moves is written in the pose of the picture that the
    editor showed. That is no change of the model, so there the resting pose counts."""
    if m.get("rest") not in (None,m["where"]):
        try:
            if not _way(k,m["where"],before) or _lands(m,before):return False
        except ValueError:pass
        m["where"]=m["rest"]
    way=_way(k,m["where"],before);near=8e-6 if "" not in before else 4e-6  # with bones, a point goes through the matrix of the bone and that of its skin
    if not way or _lands(m,before):return False
    i=gltf.back(way)
    if i is None or gltf.dot3(way)<0:raise ValueError(f"The shape {k} was mirrored or made flat as an object. Apply its scale in the editor first")
    m["at"]=[gltf.at(way,p) for p in m["at"]];m["normals"]=[tuple(i[4*r]*v[0]+i[4*r+1]*v[1]+i[4*r+2]*v[2] for r in range(3)) for v in m["normals"]];m["loose"]=max(max(map(abs,p)) for p in m["at"])*near+2e-4;return True
def _lands(m,before):
    """Whether every point stands in the scene where the old matrices put it, as near as an editor can count. Seen from inside a part that is a thousand times smaller, or far from
    the middle, the same rounding looks like a move."""
    for name,old in before.items():
        new=m["where"].get(name)
        if new is None:continue
        size=max(1,*(abs(x) for q in (old,new) for x in q[12:15]))
        for p in m["at"]:
            a,b=gltf.at(old,p),gltf.at(new,p);near=4e-6*max(size,*map(abs,a))
            if max(abs(x-y) for x,y in zip(a,b))>near:return False
    return bool(m["at"])
def _way(k,where,before):
    """The matrix from the new place of a shape to its old one, or None when it stands where it stood."""
    way=None
    for name,old in before.items():
        new=where.get(name)
        if new is None or (i:=gltf.back(old)) is None:continue
        w=gltf.times(i,new)
        if way is None:way=w
        elif max(abs(a-b) for a,b in zip(way,w))>1e-3*max(1,*map(abs,w)):raise ValueError(f"The bones of {k} stand in another pose than before. Export the model in its rest pose")
    if way is None:
        if where.keys()=={""}:return None  # the skin was left out: the places are taken as they are
        raise ValueError(f"The bones of {k} have other names than before")
    return None if max(abs(a-b) for a,b in zip(way,gltf.SAME))<1e-5 else way
def _all(new,old):
    """Whether these are the same faces. Of two faces with the same corners, one for each side, editors keep only one: that is no change."""
    return new<=old and {tuple(sorted(f)) for f in new}=={tuple(sorted(f)) for f in old}
def _back(s,m):
    """The new geometry in the order of the old vertices, or None when it has other faces."""
    n=len(s.at)
    if len(m["at"])==n and m["faces"]==s.faces:return m
    turn=lambda f:min((f,(f[1],f[2],f[0]),(f[2],f[0],f[1])));real=lambda faces:sorted(turn(f) for f in faces if len(set(f))==3);to=None
    if m["numbers"]:
        a=[round(x[0]) for x in m["numbers"]]
        if all(abs(x[0]-i)<1e-3 and 0<=i<n for x,i in zip(m["numbers"],a)) and _all(set(real([tuple(a[i] for i in f) for f in m["faces"]])),set(real(s.faces))):to=a
    elif len(m["faces"])==len(s.faces):
        # Without numbers: the same faces in the same order, and every corner at its old place or with its old uv.
        a={};fits=all(a.setdefault(i,k)==k for f,g in zip(m["faces"],s.faces) for i,k in zip(f,g));old_at,old_uv=_clean(s.at),_clean(s.uv)
        if fits and a and (all(math.dist(m["at"][i],old_at[k])<1e-3 for i,k in a.items()) or m["uv"] and old_uv and all(math.dist(m["uv"][i],old_uv[k])<1e-4 for i,k in a.items())):to=a
    if to is None:return None
    pairs=list(to.items()) if isinstance(to,dict) else list(enumerate(to));out={"at":_clean(s.at),"uv":_clean(s.uv) if m["uv"] else [],"normals":[gltf._unit(x) for x in s.normals] if m["normals"] else [],"colors":[tuple(c/255 for c in x) for x in s.colors] if m["colors"] else [],"faces":s.faces,"loose":m.get("loose",2e-4),"held":[None]*n if m.get("held") else []};sums={};seen={}
    for i,k in pairs:
        if k in seen:
            j=seen[k]
            if math.dist(m["at"][i],m["at"][j])>1e-4 or m["uv"] and math.dist(m["uv"][i],m["uv"][j])>1e-4:return None  # one vertex became two that differ
        seen.setdefault(k,i);out["at"][k]=m["at"][i]
        if out["uv"]:out["uv"][k]=m["uv"][i]
        if out["held"]:out["held"][k]=m["held"][i]
        if out["colors"]:out["colors"][k]=m["colors"][i]
        if out["normals"]:
            v=sums.setdefault(k,[0.0]*3)
            for x in range(3):v[x]+=m["normals"][i][x]
    for k,v in sums.items():
        if math.hypot(*v)>1e-6:out["normals"][k]=_unit(v)
    return out
def _same(n,s,m,blocks):
    f32=lambda v:struct.unpack("<3f",struct.pack("<3f",*v));count=len(s.at);old_at,old_uv=_clean(s.at),_clean(s.uv)
    # Editors compute: what comes back differs in the last places. Blender also rounds places to four decimals, and a color by one step of 255. So little is no change.
    far=lambda a,b,by:any(abs(x-y)>by*max(1,abs(y)) for x,y in zip(a,b))
    small="place" in s.places and s.places["place"][1]=="3e";place=(lambda v:struct.unpack("<3e",struct.pack("<3e",*v))) if small else f32
    try:moved=[i for i in range(count) if far(m["at"][i],old_at[i],1e-6) and math.dist(m["at"][i],old_at[i])>m.get("loose",2e-4) and place(m["at"][i])!=tuple(old_at[i])];mapped=[i for i in range(count) if far(m["uv"][i],old_uv[i],1e-6) and s.as_uv(m["uv"][i])!=tuple(old_uv[i])] if s.uv and m["uv"] else []
    except (OverflowError,struct.error) as e:raise ValueError("A number of the new geometry is too large for this format") from e
    bent=[i for i in range(count) if max(abs(a-b) for a,b in zip(gltf._unit(m["normals"][i]),gltf._unit(s.normals[i])))>4e-3] if s.normals and m["normals"] else [];paint=[i for i in range(count) if any(abs(a*255-b)>1.1 for a,b in zip(m["colors"][i],s.colors[i]))] if s.colors and m["colors"] else []
    out={"vertices":count,"moved":len(moved),"uv":len(mapped),"normals":len(bent),"colors":len(paint)};out={k:v for k,v in out.items() if v}
    if not (moved or mapped or bent or paint):return {"state":"the same","vertices":count}
    todo={}
    def note(i,**k):todo.setdefault(i,{}).update(k)
    for i in moved:note(i,at=m["at"][i])
    for i in mapped:note(i,uv=m["uv"][i])
    for i in bent:note(i,normal=_unit(m["normals"][i]))
    for i in paint:note(i,color=m["colors"][i])
    if s.tangents and (moved or mapped or bent):
        # The directions of a vertex hang on the faces around it.
        hot=set(moved)|set(mapped);near=set(bent)|{i for f in s.faces if hot&set(f) for i in f};normals=[_unit(x) for x in s.normals]
        for i in bent:normals[i]=_unit(m["normals"][i])
        t,bi=tangents(m["at"],m["uv"] or old_uv,normals,s.faces)
        for i in near:note(i,tangent=t[i],bi=bi[i])
    s.put(todo,blocks,m["at"] if moved else None)
    return {"state":"changed in place",**out}
def _fixed(n,s):
    """Why the vertices, faces or weights of this shape cannot be others, or None."""
    d=s.part;old=isinstance(s,Old)
    if d["kind"]=="BSDynamicTriShape":return "it is a part of a face, and the game moves it by other files (.tri) that count the same vertices"
    if d["skin"]>=0 and (not s.bones or len(s.bones)>256 or not old and not {"weights","normal"}<=s.places.keys()):return "it has a skin that is not built anew here"
    if not old and (d["kind"]!="BSTriShape" and not (d["kind"]=="BSSubIndexTriShape" and nifskin.segments(n,s)) or s.desc>>44&~(1|UV|NORMAL|TANGENT|COLOR|FULL|(SKIN if s.skin else 0)) or n.stream==100 and struct.unpack_from("<I",n.blocks[s.i],d["tail_at"])[0]):return "it keeps more than its geometry"
    if s.skin:
        own=lambda x:{x.part["skin"],x.skin["bind"],x.skin["partition"],*([x.part["data"]] if isinstance(x,Old) else [])}-{-1}
        if x:=next((x for x in shapes(n)[0] if x.i!=s.i and x.skin and own(s)&own(x)),None):return f"it shares its skin with {_key(x)}"
    return None
def _anew(n,s,m,blocks):
    d=s.part;nv,nt=len(m["at"]),len(m["faces"]);most=65535;old=isinstance(s,Old)
    if why:=_fixed(n,s):raise ValueError(f"The vertices or faces of the shape {_key(s)} are others now ({len(s.at)} to {nv}), and they have to stay: {why}. Only the places, uv, normals and colors of the same vertices can change")
    if nv>most or nt>most and n.stream<130:raise ValueError(f"The shape {_key(s)} has {nv} vertices and {nt} faces now. The format takes {most} vertices, and in Skyrim as many faces")
    for what,key in (("uv","uv"),("normals","normal")):
        if key in s.places and not m[what]:raise ValueError(f"The new shape {_key(s)} has no {what}. Export them too")
    normals=[_unit(x) for x in m["normals"]] if m["normals"] else [];kept={tuple(round(v,3) for v in p):tuple(c/255 for c in q) for p,q in zip(_clean(s.at),s.colors)};white=0;paint=m["colors"]
    if "color" in s.places and not paint:paint=[kept.get(tuple(round(v,3) for v in p)) for p in m["at"]];white=paint.count(None);paint=[c or (1.0,1.0,1.0,1.0) for c in paint]
    held=more=write=None;twice=lambda faces:len(faces)-len({tuple(sorted(f)) for f in faces});gone=twice(s.faces)-twice(m["faces"]) if twice(s.faces) else 0  # an editor keeps one of two faces with the same corners
    if s.skin:
        held=nifskin.weights(s,m,called(n,shapes(n)[0]));nifskin.balls(n,s,m,held,blocks)
        if n.stream<=100:faces,more,write=nifskin.parts(n,s,m,held,blocks);m={**m,"faces":faces}
    tail=b"" if old else blocks[s.i][d["tail_at"]:]
    if d["kind"]=="BSSubIndexTriShape":faces,more,tail=nifskin.cut(n,s,m);m={**m,"faces":faces}
    t,bi=tangents(m["at"],m["uv"],normals,m["faces"]) if "tangent" in s.places and "normal" in s.places and "uv" in s.places else (None,None);rows=[]
    built={"state":"built anew","vertices":nv,"before":len(s.at),"faces":nt,**({"white":white,"note":"The .glb has no colors of the vertices. Those at an old place kept theirs, the others are white"} if white else {}),**({"back_sides_gone":gone} if gone>0 else {}),**(more or {})}
    try:
        if old:s.anew(blocks,[{"place":m["at"][i],"uv":m["uv"] and m["uv"][i],"normal":normals and normals[i],"tangent":t and t[i],"bi":bi and bi[i],"color":paint and paint[i]} for i in range(nv)],m);write and write(b"");return built
        for i in range(nv):
            r=bytearray(s.step);_row(r,s,at=m["at"][i],uv=m["uv"][i] if "uv" in s.places else None,normal=normals[i] if "normal" in s.places else None,tangent=t and t[i],bi=bi and bi[i],color=paint[i] if "color" in s.places else None,held=held and held[i]);rows.append(bytes(r))
    except (OverflowError,struct.error) as e:raise ValueError("A number of the new geometry is too large for this format") from e
    points=b"".join(rows);data=b"".join([points,*(struct.pack("<3H",*f) for f in m["faces"])]);x=blocks[s.i]
    if write:write(points if s.split["data"] else b"")
    if s.in_split:data=b""
    blocks[s.i]=x[:d["ball_at"]]+_ball(m["at"])+x[d["ball_at"]+16:d["desc_at"]+8]+struct.pack("<H" if n.stream<130 else "<I",nt)+struct.pack("<HI",nv,len(data))+data+tail
    return built
