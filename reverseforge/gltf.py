"""Models as binary glTF 2.0 (.glb), the open form that Blender and most editors read and write. It knows no game: the readers of games bring and take
the same plain lists (places, uv, normals, colors, faces, joints, weights), so one editor form serves all of them."""
import json
import math
import struct

_TYPE={"SCALAR":1,"VEC2":2,"VEC3":3,"VEC4":4,"MAT4":16};_FORM={5120:("b",127),5121:("B",255),5122:("h",32767),5123:("H",65535),5125:("I",None),5126:("f",None)}
MOST=1<<30
def turned(m):
    """A quaternion (x, y, z, w) of a turning matrix in rows."""
    a,b,c,d,e,f,g,h,i=m;t=a+e+i
    if t>0:s=math.sqrt(t+1)*2;q=((h-f)/s,(c-g)/s,(d-b)/s,s/4)
    elif a>e and a>i:s=math.sqrt(1+a-e-i)*2;q=(s/4,(b+d)/s,(c+g)/s,(h-f)/s)
    elif e>i:s=math.sqrt(1+e-a-i)*2;q=((b+d)/s,s/4,(f+h)/s,(c-g)/s)
    else:s=math.sqrt(1+i-a-e)*2;q=((c+g)/s,(f+h)/s,s/4,(d-b)/s)
    n=math.sqrt(sum(x*x for x in q)) or 1;return [x/n for x in q]
def times(a,b):return [sum(a[r+4*k]*b[k+4*c] for k in range(4)) for c in range(4) for r in range(4)]
SAME=[1.0,0,0,0,0,1.0,0,0,0,0,1.0,0,0,0,0,1.0]
def back(m):
    """The opposite of a matrix (16 numbers by columns, as in glTF) that turns, scales and moves; None when it has none."""
    a,b,c,d,e,f,g,h,i=m[0],m[4],m[8],m[1],m[5],m[9],m[2],m[6],m[10];det=a*(e*i-f*h)-b*(d*i-f*g)+c*(d*h-e*g)
    if not math.isfinite(det) or abs(det)<1e-12:return None
    n=[[(e*i-f*h)/det,(c*h-b*i)/det,(b*f-c*e)/det],[(f*g-d*i)/det,(a*i-c*g)/det,(c*d-a*f)/det],[(d*h-e*g)/det,(b*g-a*h)/det,(a*e-b*d)/det]];t=m[12:15]
    return [n[0][0],n[1][0],n[2][0],0,n[0][1],n[1][1],n[2][1],0,n[0][2],n[1][2],n[2][2],0,*(-sum(n[r][k]*t[k] for k in range(3)) for r in range(3)),1]
def dot3(m):return m[0]*(m[5]*m[10]-m[9]*m[6])-m[4]*(m[1]*m[10]-m[9]*m[2])+m[8]*(m[1]*m[6]-m[5]*m[2])
def at(m,p):return tuple(m[r]*p[0]+m[4+r]*p[1]+m[8+r]*p[2]+m[12+r] for r in range(3))
def _worlds(nodes,up):
    done={}
    def world(i):
        way=[]
        while i is not None and i not in done:
            if len(way)>len(nodes):raise ValueError("This .glb is damaged")
            way.append(i);i=up.get(i)
        m=done[i] if i is not None else SAME
        for i in reversed(way):m=done[i]=times(m,_own(nodes[i]))
        return m
    return world
def _own(node):
    if "matrix" in node:return [float(x) for x in node["matrix"]]
    x,y,z,w=node.get("rotation",(0,0,0,1));s=node.get("scale",(1,1,1));t=node.get("translation",(0,0,0))
    return [(1-2*(y*y+z*z))*s[0],2*(x*y+z*w)*s[0],2*(x*z-y*w)*s[0],0,2*(x*y-z*w)*s[1],(1-2*(x*x+z*z))*s[1],2*(y*z+x*w)*s[1],0,2*(x*z+y*w)*s[2],2*(y*z-x*w)*s[2],(1-2*(x*x+y*y))*s[2],0,*t,1]
class Glb:
    def __init__(self,about):self.d={"asset":{"version":"2.0","generator":"ReverseForge AI"},"scene":0,"scenes":[{"nodes":[0]}],"nodes":[],"meshes":[],"materials":[],"accessors":[],"bufferViews":[],"skins":[],"images":[],"textures":[],"samplers":[]};self.b=bytearray();self.d["asset"]["extras"]=about
    def _view(self,b,target=None):
        while len(self.b)%4:self.b.append(0)
        self.d["bufferViews"].append({"buffer":0,"byteOffset":len(self.b),"byteLength":len(b),**({"target":target} if target else {})});self.b+=b;return len(self.d["bufferViews"])-1
    def column(self,rows,kind,form,*,norm=False,edge=False,target=34962):
        n=_TYPE[kind];flat=[v for r in rows for v in r] if n>1 else list(rows);a={"bufferView":self._view(struct.pack(f"<{len(flat)}{_FORM[form][0]}",*flat),target),"componentType":form,"count":len(rows),"type":kind,**({"normalized":True} if norm else {})}
        if edge:a["min"]=[min(r[i] for r in rows) for i in range(n)];a["max"]=[max(r[i] for r in rows) for i in range(n)]
        self.d["accessors"].append(a);return len(self.d["accessors"])-1
    def picture(self,png,name):self.d["images"].append({"bufferView":self._view(png),"mimeType":"image/png","name":name});self.d["textures"].append({"source":len(self.d["images"])-1});return len(self.d["textures"])-1
    def mesh(self,name,*,at,faces,uv=(),normals=(),colors=(),joints=(),weights=(),material=None,numbers=False,parts=()):
        """parts: [(faces, material)] of a mesh with several materials. They share the vertices."""
        a={"POSITION":self.column([[struct.unpack("<f",struct.pack("<f",v))[0] for v in x] for x in at],"VEC3",5126,edge=True)}
        if normals:a["NORMAL"]=self.column([_unit(x) for x in normals],"VEC3",5126)
        if uv:a["TEXCOORD_0"]=self.column(uv,"VEC2",5126)
        if colors:a["COLOR_0"]=self.column(colors,"VEC4",5121,norm=True)
        if numbers:a["_RF_VERTEX"]=self.column(range(len(at)),"SCALAR",5126)
        if joints:a["JOINTS_0"]=self.column([[j if w else 0 for j,w in zip(x,y)] for x,y in zip(joints,weights)],"VEC4",5121 if max(map(max,joints))<256 else 5123);a["WEIGHTS_0"]=self.column(weights,"VEC4",5126)
        some=[]
        for faces,material in parts or ((faces,material),):
            p={"attributes":a,"indices":self.column([i for f in faces for i in f],"SCALAR",5123 if len(at)<65535 else 5125,target=34963)}
            if material is not None:self.d["materials"].append(material);p["material"]=len(self.d["materials"])-1
            if faces or not parts:some.append(p)
        self.d["meshes"].append({"name":name,"primitives":some});return len(self.d["meshes"])-1
    def motion(self,name,tracks):
        """One animation. tracks: [(number of the node, translation, rotation or scale, whether it jumps from key to key, times, values)]."""
        a={"name":name,"samplers":[],"channels":[]}
        for node,path,step,times,values in tracks:
            i=self.column(times,"SCALAR",5126,target=None);self.d["accessors"][i].update(min=[struct.unpack("<f",struct.pack("<f",min(times)))[0]],max=[struct.unpack("<f",struct.pack("<f",max(times)))[0]])
            a["samplers"].append({"input":i,"output":self.column(values,"VEC4" if path=="rotation" else "VEC3",5126,target=None),"interpolation":"STEP" if step else "LINEAR"});a["channels"].append({"sampler":len(a["samplers"])-1,"target":{"node":node,"path":path}})
        self.d.setdefault("animations",[]).append(a)
    def bones(self,world,names,above,under=0):
        """A skeleton that stands as the matrices say, each bone below the one that above names, and the others below a node. A bone gets no size, because Blender drops one at rest. Gives the
        number of the skin."""
        n=self.d["nodes"];first=len(n);world=[_own({"translation":t[0],"rotation":t[1]}) if (t:=placed({"matrix":w}) if w else None) else [*SAME[:12],*(w[12:15] if w else (0,0,0)),1] for w in world]
        for j,w in enumerate(world):
            up=above.get(j);own=times(back(world[up]),w) if up is not None else w;t=placed({"matrix":own});n.append({"name":names[j],"translation":list(t[0]),"rotation":list(t[1])})
        for j in range(len(world)):(n[first+above[j]] if j in above else n[under]).setdefault("children",[]).append(first+j)
        self.d["skins"].append({"joints":list(range(first,first+len(world))),"inverseBindMatrices":self.column([back(w) for w in world],"MAT4",5126,target=None)});return len(self.d["skins"])-1
    def __bytes__(self):
        while len(self.b)%4:self.b.append(0)
        d={k:v for k,v in self.d.items() if v!=[]};d["buffers"]=[{"byteLength":len(self.b)}];j=json.dumps(d,ensure_ascii=False,separators=(",",":")).encode();j+=b" "*(-len(j)%4)
        return struct.pack("<4sII",b"glTF",2,28+len(j)+len(self.b))+struct.pack("<I4s",len(j),b"JSON")+j+struct.pack("<I4s",len(self.b),b"BIN\0")+bytes(self.b)
def _unit(v):n=math.sqrt(sum(x*x for x in v));return [x/n for x in v] if n>1e-6 else [0.0,0.0,1.0]
def read(b,still=None):
    """[{name, node, at, faces, uv, normals, colors, numbers, held, where}] of the meshes in a .glb. held: {name of a bone: weight} of each vertex. numbers: which vertex each one was before an editor had it, when the editor kept that. where: {name of a bone, or "" for a mesh without a skin: the
    matrix that brings its points into the scene}. still: the .glb that the editor got. With it each mesh has rest too: the same as where, but with every node that an animation
    moves standing as it stood there, because an editor writes such a node in the pose of the picture that it showed."""
    try:return _read(b,still)
    except (struct.error,KeyError,IndexError,TypeError,AttributeError,json.JSONDecodeError,UnicodeDecodeError) as e:raise ValueError("This .glb is damaged, or uses something that is not read here") from e
def motions(b):
    """{name of the animation: {name of the node: {parent: its name or None, lines: {at, turn, scale: (whether it jumps, [(time, value)])}}}} of a .glb."""
    try:return _motions(b)
    except (struct.error,KeyError,IndexError,TypeError,AttributeError,ZeroDivisionError,json.JSONDecodeError,UnicodeDecodeError) as e:raise ValueError("This .glb is damaged, or uses something that is not read here") from e
def nodes(b):
    """[(name, name of what it lies in or None)] of all objects of a .glb."""
    try:n=_open(b)[0].get("nodes",[]);up={c:i for i,x in enumerate(n) for c in x.get("children",())};return [(str(x.get("name","")),str(n[up[i]].get("name","")) if i in up else None) for i,x in enumerate(n)]
    except (struct.error,KeyError,IndexError,TypeError,AttributeError,json.JSONDecodeError,UnicodeDecodeError) as e:raise ValueError("This .glb is damaged, or uses something that is not read here") from e
def _motions(b):
    d,column=_open(b);nodes=d.get("nodes",[]);up={c:i for i,x in enumerate(nodes) for c in x.get("children",())};out={}
    for number,a in enumerate(d.get("animations",[])):
        one=out.setdefault(str(a.get("name",f"animation {number}")),{})
        for c in a["channels"]:
            k={"translation":"at","rotation":"turn","scale":"scale"}.get(c["target"]["path"]);i=c["target"].get("node")
            if k is None or i is None:continue
            s=a["samplers"][c["sampler"]];times=[x[0] for x in column(s["input"])];values=column(s["output"]);way=s.get("interpolation","LINEAR")
            if any(not math.isfinite(x) for x in times) or any(not math.isfinite(x) for v in values for x in v) or any(q<=p for p,q in zip(times,times[1:])) or len(values)!=len(times)*(3 if way=="CUBICSPLINE" else 1) or not times:raise ValueError("An animation of this .glb is damaged")
            if way=="CUBICSPLINE":
                keys=[]
                for j,(p,q) in enumerate(zip(times,times[1:])):
                    n=max(1,math.ceil((q-p)*30))
                    if n>200_000:raise ValueError("An animation of this .glb is too long")
                    x,o,y,i2=values[3*j+1],values[3*j+2],values[3*j+4],values[3*j+3]
                    for e in range(n):u=e/n;t3,t2=u*u*u,u*u;keys.append((p+(q-p)*u,tuple((2*t3-3*t2+1)*m+(3*t2-2*t3)*w+(q-p)*((t3-2*t2+u)*g+(t3-t2)*h) for m,w,g,h in zip(x,y,o,i2))))
                keys.append((times[-1],values[-2]))
            else:keys=list(zip(times,values))
            if k=="turn":keys=[(t,tuple(x/(math.sqrt(sum(y*y for y in v)) or 1) for x in v)) for t,v in keys]
            one.setdefault(str(nodes[i].get("name","")),{"parent":str(nodes[up[i]].get("name","")) if i in up else None,"lines":{}})["lines"][k]=(way=="STEP",keys)
    return out
def _open(b):
    """(the description, a reader of its columns) of a .glb."""
    magic,version,size=struct.unpack_from("<4sII",b)
    if magic!=b"glTF" or version!=2 or size>len(b) or len(b)>MOST:raise ValueError("Expected a binary glTF 2.0 (.glb)")
    n,k=struct.unpack_from("<I4s",b,12)
    if k!=b"JSON":raise ValueError("Expected a binary glTF 2.0 (.glb)")
    d=json.loads(b[20:20+n]);data=b"";at=20+n
    if at+8<=size:m,k=struct.unpack_from("<I4s",b,at);data=b[at+8:at+8+m]
    if bad:=d.get("extensionsRequired"):raise ValueError("This .glb needs extensions that are not read here: "+", ".join(map(str,bad))[:200]+". Export it without compression")
    if any("uri" in x for x in d.get("buffers",[])) or len(d.get("buffers",[]))>1:raise ValueError("Everything has to lie inside the .glb")
    def column(i):
        a=d["accessors"][i]
        if "sparse" in a or "bufferView" not in a:raise ValueError("A sparse part of the .glb is not read here")
        v=d["bufferViews"][a["bufferView"]];c,top=_FORM[a["componentType"]];w=_TYPE[a["type"]];one=struct.calcsize("<"+c)*w;step=v.get("byteStride") or one;off=v.get("byteOffset",0)+a.get("byteOffset",0);count=a["count"]
        if count<0 or count>10_000_000 or count and (v.get("byteOffset",0)+v["byteLength"]>len(data) or off+step*(count-1)+one>v.get("byteOffset",0)+v["byteLength"]):raise ValueError("This .glb is damaged")
        rows=[struct.unpack_from(f"<{w}{c}",data,off+step*i) for i in range(count)]
        return [tuple(x/top for x in r) for r in rows] if a.get("normalized") and top else rows
    return d,column
def plain(x):
    """A name without the number that an editor puts behind the ones that it has twice (.001)."""
    a,_,b=x.rpartition(".");return a if a and b.isdigit() else x
def placed(node):
    """(place, turning, scale) of a node, or None when its matrix leans or mirrors."""
    if "matrix" not in node:return list(node.get("translation",(0,0,0))),list(node.get("rotation",(0,0,0,1))),list(node.get("scale",(1,1,1)))
    m=[float(x) for x in node["matrix"]];s=[math.hypot(*m[4*c:4*c+3]) for c in range(3)]
    if min(s)<1e-9 or dot3(m)<0:return None
    r=[[m[4*c+k]/s[c] for c in range(3)] for k in range(3)]
    if any(abs(sum(r[k][a]*r[k][b] for k in range(3)))>1e-4 for a,b in ((0,1),(0,2),(1,2))):return None
    return m[12:15],turned([x for y in r for x in y]),s
def _resting(d,still):
    """The nodes of d with what an animation moves put back to how it was in still."""
    old=_open(still)[0];names={};paths={}
    for i,x in enumerate(old.get("nodes",[])):names.setdefault(str(x.get("name","")),i)
    for a in old.get("animations",[]):
        for c in a["channels"]:paths.setdefault(c["target"].get("node"),set()).add(c["target"]["path"])
    out=[]
    for x in d.get("nodes",[]):
        name=str(x.get("name",""));i=names.get(name,names.get(plain(name)));move=paths.get(i);mine=placed(x) if move else None;was=placed(old["nodes"][i]) if move else None
        out.append({k:b if k in move else a for k,a,b in zip(("translation","rotation","scale"),mine,was)} if mine and was else x)
    return out
def _read(b,still=None):
    d,column=_open(b);nodes=d.get("nodes",[]);up={c:i for i,x in enumerate(nodes) for c in x.get("children",())};world=_worlds(nodes,up);rest_=_worlds(_resting(d,still),up) if still is not None else None
    out=[]
    for number,node in enumerate(nodes):
        if "mesh" not in node:continue
        m=d["meshes"][node["mesh"]];r={"name":str(m.get("name","")),"node":str(node.get("name","")),"at":[],"faces":[],"uv":[],"normals":[],"colors":[],"numbers":[],"held":[]};names=[str(nodes[j].get("name","")) for j in d["skins"][node["skin"]]["joints"]] if "skin" in node else [];parts=m["primitives"]
        for p in parts:
            if p.get("mode",4)!=4:raise ValueError("Only triangles are read here")
            a=p["attributes"];base=len(r["at"]);r["at"]+=column(a["POSITION"]);n=len(r["at"])-base
            for key,name in (("normals","NORMAL"),("uv","TEXCOORD_0"),("colors","COLOR_0"),("numbers","_RF_VERTEX")):
                if name in a:
                    c=column(a[name])
                    if len(c)!=n:raise ValueError("This .glb is damaged")
                    r[key]+=[(*x,1.0) if key=="colors" and len(x)==3 else x for x in c]
            if names:
                held=[{} for _ in range(n)]
                for k in range(8):
                    if f"JOINTS_{k}" not in a or f"WEIGHTS_{k}" not in a:break
                    x,y=column(a[f"JOINTS_{k}"]),column(a[f"WEIGHTS_{k}"])
                    if not len(x)==len(y)==n:raise ValueError("This .glb is damaged")
                    for h,js,ws in zip(held,x,y):
                        for j,w in zip(js,ws):
                            if not math.isfinite(w):raise ValueError("This .glb holds numbers that are none")
                            if w>0:h[names[j]]=h.get(names[j],0)+w
                if "JOINTS_0" in a:r["held"]+=held
            i=[x[0] for x in column(p["indices"])] if "indices" in p else list(range(n))
            if len(i)%3 or i and max(i)>=n:raise ValueError("This .glb is damaged")
            r["faces"]+=[(i[j]+base,i[j+1]+base,i[j+2]+base) for j in range(0,len(i),3)]
        for key in ("normals","uv","colors","numbers","held"):
            if r[key] and len(r[key])!=len(r["at"]):r[key]=[]
        if "skin" in node:
            k=d["skins"][node["skin"]];rest=column(k["inverseBindMatrices"]) if "inverseBindMatrices" in k else [SAME]*len(k["joints"]);put=lambda world:{str(nodes[j].get("name","")):times(world(j),m) for j,m in zip(k["joints"],rest)}
        else:put=lambda world:{"":world(number)}
        r["where"]=put(world)
        if rest_:r["rest"]=put(rest_)
        if any(not math.isfinite(v) for k in ("at","uv","normals","colors","numbers") for x in r[k] for v in x):raise ValueError("This .glb holds numbers that are none")
        out.append(r)
    return out
