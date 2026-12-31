"""Animations of the characters of Skyrim (.hkx of Havok 2010.2) and Fallout 4 (2014.1): which bones move and when, for an editor, and the changed movement put back.

Such a file is a memory image: objects with places for pointers, and tables that say where each pointer leads and of which class an object is. Skyrim of 2011 has pointers of
4 bytes, Special Edition and Fallout 4 of 8. The frames of an animation lie plain, or packed as splines. Both are read. In Skyrim what goes back is plain, a form that public mods bring to the
game as well. For Fallout 4 no public file of that form was found, so there it goes back as splines, and a bone that nobody changed keeps its own bytes.
A file whose movement nobody changed stays byte by byte, and so does every other object of a changed one (words at moments, the binding to the bones).

An animation knows its bones by number and mostly by name, but not which hangs on which: that is in skeleton.hkx. Without it the bones come side by side. Nothing of the kit of
Havok is needed or used, and no code of others is here: the layout was worked out from public files, and other readers are held against it from outside (scripts/pilot-hkx.py)."""
import math
import struct
from . import gltf,nifmove

MARK=b"\x57\xe0\xe0\x57\x10\xc0\xc0\x10";PLAIN="hkaInterleavedUncompressedAnimation";SPLINE="hkaSplineCompressedAnimation";SIGNS={PLAIN:0x930af031};MOST=20_000_000
class Pack:
    """objects: [(place, class)]; to(place) is where the pointer at a place leads, or None. All places count from the start of the data."""
    def __init__(self,b):
        try:self._read(b)
        except (struct.error,IndexError,KeyError,UnicodeDecodeError) as e:raise ValueError("This .hkx is damaged") from e
    def _read(self,b):
        if b[:8]!=MARK:raise ValueError("This is no .hkx of Havok as Skyrim has it")
        version,=struct.unpack_from("<I",b,12);self.wide,little=b[16],b[17];name=b[40:56].split(b"\0")[0].decode("latin-1")
        self.new=(version,name[:9])==(11,"hk_2014.1")
        if not self.new and (version!=8 or not name.startswith("hk_2010.2")):raise ValueError(f"This .hkx is of another version of Havok ({name or version}). Only the ones of Skyrim and Fallout 4 are read here")
        self.first,self.row=(64+struct.unpack_from("<H",b,62)[0],64) if self.new else (64,48)  # where the heads of the parts begin, and how long one is
        if self.wide not in (4,8) or little!=1:raise ValueError("This .hkx is for another kind of machine")
        n,=struct.unpack_from("<I",b,20);self.b=b;self.sections={}
        if n!=3:raise ValueError("This .hkx is damaged")
        for i in range(n):
            at=self.first+self.row*i;x=struct.unpack_from("<7I",b,at+20);self.sections[b[at:at+19].split(b"\0")[0].decode("latin-1")]=(at,x)
            if any(v>x[6] for v in x[1:]) or x[0]+x[6]>len(b) or list(x[1:])!=sorted(x[1:]):raise ValueError("This .hkx is damaged")
        if set(self.sections)!={"__classnames__","__types__","__data__"}:raise ValueError("This .hkx is damaged")
        self.names_at,names=self.sections["__classnames__"];self.head,(self.start,local,shared,kinds,out,_,end)=self.sections["__data__"];self.names=b[names[0]:names[0]+names[1]];self.data=b[self.start:self.start+local]
        rows=lambda a,z,k:[r for r in struct.iter_unpack(f"<{k}I",b[self.start+a:self.start+a+(z-a)//(4*k)*4*k]) if r[0]!=0xffffffff]
        self.local=dict(rows(local,shared,2));self.shared=rows(shared,kinds,3);self.kinds=rows(kinds,out,3);self._to={**self.local,**{a:c for a,_,c in self.shared}};called=lambda at:self.names[at:self.names.index(b"\0",at)].decode("latin-1")
        self.objects=[(a,called(c)) for a,_,c in self.kinds]
        if any(max(a,c)>len(self.data) for a,c in self._to.items()):raise ValueError("This .hkx is damaged")
        self.p="<I" if self.wide==4 else "<Q"
    def to(self,at):return self._to.get(at)
    def text(self,at):
        i=self.to(at);return None if i is None else self.data[i:self.data.index(b"\0",i)].decode("utf-8","replace")
    def many(self,at,size):
        """(place, number) of a list whose head stands at a place."""
        n,=struct.unpack_from("<i",self.data,at+self.wide);i=self.to(at)
        if not n:return 0,0
        if n<0 or i is None or i+n*size>len(self.data):raise ValueError("This .hkx is damaged")
        return i,n
    def all(self,at,form):s=struct.calcsize("<"+form);i,n=self.many(at,s);return [x if len(x)>1 else x[0] for x in struct.iter_unpack("<"+form,self.data[i:i+n*s])]
class Skeleton:
    def __init__(self,p,at):
        w=p.wide;h=2*w if w==8 else 8;a=w+8;self.name=p.text(at+h);self.parents=p.all(at+h+w,"h");i,n=p.many(at+h+w+a,2*w);self.bones=[p.text(i+2*w*k) or f"bone {k}" for k in range(n)];self.rest=[_row(x) for x in p.all(at+h+w+2*a,"12f")]
        if not n or len(self.parents)!=n or len(self.rest)!=n or any(not -1<=x<i for i,x in enumerate(self.parents)):raise ValueError("The skeleton of this .hkx is damaged")
def _row(x):return {"at":x[:3],"turn":nifmove._one(x[4:8]),"scale":x[8:11]}
def skeletons(b):
    p=Pack(b)
    try:return [Skeleton(p,at) for at,k in p.objects if k=="hkaSkeleton"]
    except (struct.error,IndexError) as e:raise ValueError("The skeleton of this .hkx is damaged") from e
# ---- splines
def _point(p,knots,points,t):
    """The value of a spline of the degree p at a moment."""
    n=len(points)-1;t=min(max(t,knots[p]),knots[n+1]);lo,hi=p,n+1
    while hi-lo>1:
        m=(lo+hi)//2
        if knots[m]<=t:lo=m
        else:hi=m
    k=lo;d=[points[k-p+i] for i in range(p+1)]
    for r in range(1,p+1):
        for j in range(p,r-1,-1):
            a,b=knots[j+k-p],knots[j+1+k-r];u=(t-a)/(b-a) if b>a else 0.0;d[j]=tuple(x+(y-x)*u for x,y in zip(d[j-1],d[j]))
    return d[p]
_FIFTH=.000345436;_SIXTH=.000043161
def _spread(three,where,minus):
    rest=max(0.0,1-sum(x*x for x in three));four=list(three);four.insert(where,-math.sqrt(rest) if minus else math.sqrt(rest));return tuple(four)
def _polar(b,at):
    v,=struct.unpack_from("<I",b,at);r=((v>>18)&1023)/1023;r=1-r*r;p=float(v&0x3ffff);phi=math.floor(math.sqrt(p));theta=0.0
    if phi:theta=math.pi/4*(p-phi*phi)/phi;phi*=math.pi/2/511
    m=math.sqrt(max(0,1-r*r));q=(math.sin(phi)*math.cos(theta)*m,math.sin(phi)*math.sin(theta)*m,math.cos(phi)*m,r);return tuple(-x if v>>(28+i)&1 else x for i,x in enumerate(q))
def _turn40(b,at):v=int.from_bytes(b[at:at+5],"little");return _spread([((v>>12*i&4095)-2047)*_FIFTH for i in range(3)],v>>36&3,v>>38&1)
def _turn48(b,at):x,y,z=struct.unpack_from("<3H",b,at);return _spread([((v&0x7fff)-0x3fff)*_SIXTH for v in (x,y,z)],(x>>15)|(y>>15)<<1,z>>15)
def _whole(b,at):return struct.unpack_from("<4f",b,at)
_TURNS={0:(_polar,4,4),1:(_turn40,5,1),2:(_turn48,6,2),5:(_whole,16,4)}
class _Block:
    """Some seconds of a movement: for each bone what stays, and splines for what moves."""
    def __init__(self,b,at,tracks,floats):
        self.b=b;self.base=self.at=at;masks=[b[at+4*i:at+4*i+4] for i in range(tracks)]
        if any(len(m)!=4 for m in masks):raise ValueError("This .hkx is damaged")
        self.at+=4*tracks+floats;self.even(4);self.tracks=[];self.own=[]
        for q,a,t,s in masks:
            start=self.at;x=self.vector(a,q&3,0.0);self.even(4);y=self.turns(t,q>>2&15);self.even(4);z=self.vector(s,q>>6,1.0);self.even(4);self.tracks.append((x,y,z));self.own.append((bytes((q,a,t,s)),bytes(b[start:self.at]).ljust(self.at-start,b"\0")))
    def even(self,n):self.at=self.base+-(-(self.at-self.base)//n)*n
    def take(self,form):v=struct.unpack_from("<"+form,self.b,self.at);self.at+=struct.calcsize("<"+form);return v
    def knots(self):
        n,p=self.take("HB");k=self.take(f"{n+p+2}B")
        if not 0<p<8 or n<p or any(a>b for a,b in zip(k,k[1:])):raise ValueError("This .hkx is damaged")
        return n,p,k
    def vector(self,flags,packed,empty):
        """A function of the frame, and whether it stays the same."""
        spline=flags>>4&7
        if not spline:v=tuple(self.take("f")[0] if flags>>i&1 else empty for i in range(3));return lambda t:v
        if packed>1:raise ValueError("The splines of this .hkx are packed in a way that is not read here")
        n,p,k=self.knots();self.even(4);axes=[]
        for i in range(3):axes.append(self.take("2f") if spline>>i&1 else self.take("f")*2 if flags>>i&1 else (empty,empty))
        moving=[i for i in range(3) if spline>>i&1];w=len(moving);top=65535 if packed else 255;self.even(2 if packed else 1);raw=self.take(f"{(n+1)*w}{'H' if packed else 'B'}");rows=[]
        for j in range(n+1):
            v=[lo for lo,_ in axes]
            for c,i in enumerate(moving):v[i]=axes[i][0]+(axes[i][1]-axes[i][0])*raw[j*w+c]/top
            rows.append(tuple(v))
        return lambda t:_point(p,k,rows,t)
    def turns(self,flags,packed):
        if not flags&255:return lambda t:(0.0,0.0,0.0,1.0)
        if packed not in _TURNS:raise ValueError("The turns of this .hkx are packed in a way that is not read here")
        get,size,edge=_TURNS[packed]
        if flags&0xf0:n,p,k=self.knots()
        else:n,p,k=0,0,()
        self.even(edge);rows=[nifmove._one(get(self.b,self.at+size*i)) for i in range(n+1) if self.at+size*(i+1)<=len(self.b)];self.at+=size*(n+1)
        if len(rows)!=n+1:raise ValueError("This .hkx is damaged")
        return (lambda t:rows[0]) if not flags&0xf0 else lambda t:nifmove._one(_point(p,k,rows,t))
def _pack40(q):
    k=max(range(4),key=lambda i:abs(q[i]));v=0
    for i,x in enumerate(x for j,x in enumerate(q) if j!=k):v|=min(4095,max(0,round(x/_FIFTH)+2047))<<12*i
    return (v|k<<36|(q[k]<0)<<38).to_bytes(5,"little")
def _curve(keys):n=len(keys)-1;f=[t for t,_ in keys];return struct.pack(f"<HB{n+3}B",n,1,f[0],*f,f[-1])
def _bone(frames):
    """(mask, bytes) of one bone in one block, out of [{at, turn, scale}]: straight splines, or one value where nothing moves."""
    even=lambda b,n:b+bytes(-len(b)%n);out=b"";flags=[]
    for k,empty in (("at",0.0),("turn",None),("scale",1.0)):
        v=[f[k] for f in frames]
        if k=="turn":
            v=[nifmove._one(x) for x in v]
            for i in range(1,len(v)):
                if sum(a*b for a,b in zip(v[i-1],v[i]))<0:v[i]=tuple(-x for x in v[i])
        keys=nifmove._thin(list(enumerate(v)),k=="turn") if len(v)>1 else [(0,v[0])]
        if all(nifmove._angle(x,v[0])<.005 if k=="turn" else x==v[0] for _,x in keys):
            if k=="turn":flags.append(0x0f);out+=_pack40(v[0])
            else:own=[i for i in range(3) if v[0][i]!=empty];flags.append(sum(1<<i for i in own));out+=struct.pack(f"<{len(own)}f",*(v[0][i] for i in own))
        elif k=="turn":flags.append(0xf0);out+=_curve(keys)+b"".join(_pack40(x) for _,x in keys)
        else:
            ends=[(min(c),max(c)) for c in zip(*(x for _,x in keys))];moving=[i for i,(lo,hi) in enumerate(ends) if hi>lo];flags.append(sum((16 if i in moving else 1)<<i for i in range(3) if i in moving or ends[i][0]!=empty));out=even(out+_curve(keys),4)
            for i,(lo,hi) in enumerate(ends):out+=struct.pack("<2f",lo,hi) if i in moving else struct.pack("<f",lo) if lo!=empty else b""
            out+=b"".join(struct.pack("<H",round((x[i]-ends[i][0])/(ends[i][1]-ends[i][0])*65535)) for _,x in keys for i in moving)
        out=even(out,4)
    return bytes((1|1<<2|1<<6,*flags)),out
# ---- the animation
class Animation:
    """rows[frame][track] = {at, turn, scale}; names of the tracks; seconds; words = [(second, word)]."""
    def __init__(self,b):
        try:self._read(b)
        except (struct.error,IndexError,OverflowError) as e:raise ValueError("This .hkx is damaged") from e
    def _read(self,b):
        self.p=p=Pack(b);found=[(at,k) for at,k in p.objects if k.startswith("hka") and k.endswith("Animation")]
        if not found:raise ValueError("This .hkx holds no animation"+(", but a skeleton" if any(k=="hkaSkeleton" for _,k in p.objects) else ", but "+", ".join(sorted({k for _,k in p.objects}))[:120]))
        self.at,self.kind=found[0]
        if self.kind not in (PLAIN,SPLINE):raise ValueError(f"Animations of the kind {self.kind} are not read here")
        w=p.wide;h=2*w if w==8 else 8;d=p.data;self.type_at=self.at+h;_,self.seconds,self.tracks,self.floats=struct.unpack_from("<ifii",d,self.type_at);self.own=self.at+h+16;self.travels=p.to(self.own) is not None;notes=self.own+w;self.body=notes+w+8;self.words=[];self.names=[];s=3*w if w==8 else 16
        if not 0<self.tracks<=5000 or self.floats<0 or not math.isfinite(self.seconds) or not 0<=self.seconds<36000:raise ValueError("This .hkx is damaged")
        i,n=p.many(notes,s);seen=set()
        for k in range(n):
            self.names.append((p.text(i+s*k) or "").strip());j,m=p.many(i+s*k+w,2*w)
            for x in range(m):
                word=(round(struct.unpack_from("<f",d,j+2*w*x)[0],4),p.text(j+2*w*x+w) or "")
                if word not in seen:seen.add(word);self.words.append(word)
        self.words.sort();bind=next((at for at,k in p.objects if k=="hkaAnimationBinding" and p.to(at+h+w)==self.at),None);self.skeleton=p.text(bind+h) if bind is not None else None;self.bones=p.all(bind+h+2*w,"h") if bind is not None else [];self.adds=bind is not None and d[bind+h+2*w+(3 if p.new else 2)*(w+8)]!=0
        self.rows=self._plain() if self.kind==PLAIN else self._splines();self.frames=len(self.rows);self.step=self.seconds/(self.frames-1) if self.frames>1 else 0
        if any(not math.isfinite(x) for r in self.rows for t in r for v in t.values() for x in v):raise ValueError("This .hkx holds numbers that are none")
    def _plain(self):
        p=self.p;self.lists,n=p.many(self.body,48)
        if n%self.tracks or not n:raise ValueError("This .hkx is damaged")
        rows=[_row(x) for x in struct.iter_unpack("<12f",p.data[self.lists:self.lists+48*n])];return [rows[i:i+self.tracks] for i in range(0,n,self.tracks)]
    def _splines(self):
        p=self.p;w=p.wide;frames,blocks,most,size=struct.unpack_from("<4i",p.data,self.body);at=self.body+(32 if w==8 else 28);step=w+8;starts=p.all(at,"I");i,n=p.many(at+4*step,1);b=p.data[i:i+n]
        if not 0<frames<=1_000_000//self.tracks+1 or not 1<most<=256 or blocks!=len(starts) or blocks<math.ceil((frames-1)/(most-1)):raise ValueError("This .hkx is damaged")
        self.blocks=parts=[_Block(b,x,self.tracks,self.floats) for x in starts];self.most=most;self.ends=[(x.at,(starts+[None])[i+1] if i+1<len(starts) else None) for i,x in enumerate(parts)];out=[]
        for f in range(frames):
            k=min(f//(most-1),blocks-1);t=f-k*(most-1);out.append([{"at":x(t),"turn":y(t),"scale":z(t)} for x,y,z in parts[k].tracks])
        return out
    def lines(self):
        """[{at, turn, scale: (False, [(second, value)])}] of each track; a list that stays the same has one key."""
        out=[]
        for t in range(self.tracks):
            x={}
            for k in ("at","turn","scale"):
                v=[r[t][k] for r in self.rows];same=all((nifmove._angle(a,v[0])<1e-3 if k=="turn" else max(abs(i-j) for i,j in zip(a,v[0]))<1e-6) for a in v[1:]);x[k]=(False,[(0.0,v[0])] if same else [(i*self.step,a) for i,a in enumerate(v)])
            out.append(x)
        return out
    def called(self,skeleton=None):
        """The name of each track. Where the file itself has no name for it, or has it twice, its number stands behind: by that it finds its way back without the skeleton."""
        out=[]
        for i in range(self.tracks):
            j=self.bones[i] if i<len(self.bones) else i;own=self.names[i] if i<len(self.names) else "";name=skeleton.bones[j] if skeleton and 0<=j<len(skeleton.bones) else own or "track";out.append(name if name==own and self.names.count(own)==1 else f"{name}#{i}")
        return out
    def facts(self):
        moving=[n for n,x in zip(self.called(),self.lines()) if any(len(l[1])>1 for l in x.values())]
        return {"kind":"animation of Havok","packed":"splines" if self.kind==SPLINE else "plain","seconds":round(self.seconds,4),"frames":self.frames,"frames_each_second":round(1/self.step,3) if self.step else None,"bones":self.tracks,"moving":len(moving),"words":self.words[:200],**({"adds_to_another_movement":True} if self.adds else {}),**({"travels":True} if self.travels else {}),**({"numbers_beside_the_bones":self.floats} if self.floats else {})}
def what(b):
    """In few words what a .hkx is, without its frames."""
    out={"what":"havok","by":"the header of the .hkx"}
    try:p=Pack(b)
    except ValueError:return {**out,"note":"of another version, or damaged"}
    kinds={k for _,k in p.objects};out["pointers"]=8*p.wide
    if any(k=="hkaSkeleton" for k in kinds):out["holds"]="skeleton"
    elif any(k.startswith("hkb") for k in kinds):out["holds"]="behaviour"
    elif k:=next((x for x in p.objects if x[1].startswith("hka") and x[1].endswith("Animation")),None):
        try:_,seconds,tracks,_=struct.unpack_from("<ifii",p.data,k[0]+(16 if p.wide==8 else 8));out.update(holds="animation",packed={PLAIN:"plain",SPLINE:"splines"}.get(k[1],k[1]),seconds=round(seconds,3),bones=tracks)
        except (struct.error,ValueError,OverflowError):out["note"]="damaged"
    return out
NAME="Movement"
def to_glb(b,skeleton=None):
    """(.glb, what is in it). skeleton: the content of the skeleton.hkx of the same character."""
    a=Animation(b);bones=None
    if skeleton is not None:
        have=skeletons(skeleton);bones=next((s for s in have if s.name==a.skeleton),None) or max(have,key=lambda s:len(s.bones),default=None)
        if bones is None:raise ValueError("The file given as skeleton holds none")
        if max(a.bones or [a.tracks-1])>=len(bones.bones):raise ValueError(f"This skeleton has {len(bones.bones)} bones, and the animation asks for more. It is the one of another character")
    names=a.called(bones);lines=a.lines();g=gltf.Glb({"model":"hkx"});d=g.d;d["nodes"].append({"name":"Z up","rotation":[-math.sqrt(.5),0,0,math.sqrt(.5)],"children":[]})
    if bones:
        base=len(d["nodes"]);node={t:base+(a.bones[t] if t<len(a.bones) else t) for t in range(a.tracks)};given={v:names[t] for t,v in node.items()};seen={}
        for i,name in enumerate(bones.bones):
            name=given.get(base+i,name);seen[name]=seen.get(name,0)+1;r=bones.rest[i];d["nodes"].append({"name":name if seen[name]==1 else f"{name} ({seen[name]})","translation":list(r["at"]),"rotation":list(r["turn"]),"scale":list(r["scale"])});up=bones.parents[i];(d["nodes"][0] if up<0 else d["nodes"][base+up]).setdefault("children",[]).append(base+i)
    else:
        node={}
        for t,x in enumerate(lines):r={k:v[1][0][1] for k,v in x.items()};node[t]=len(d["nodes"]);d["nodes"][0]["children"].append(node[t]);d["nodes"].append({"name":names[t],"translation":list(r["at"]),"rotation":list(r["turn"]),"scale":list(r["scale"])})
    # The list of joints makes them bones for an editor, even with no body around them.
    if bones:d["skins"].append({"name":"Skeleton","joints":list(range(base,base+len(bones.bones)))})
    g.motion(NAME,[(node[t],{"at":"translation","turn":"rotation","scale":"scale"}[k],False,[s for s,_ in keys],[v for _,v in keys]) for t,x in enumerate(lines) for k,(_,keys) in ((k,(v[0],nifmove._fine(v[1]) if k=="turn" else v[1])) for k,v in x.items())])
    return bytes(g),{**a.facts(),"skeleton":bool(bones),**({} if bones else {"note":"Without the skeleton the bones come side by side. Give the package that holds skeleton.hkx to see the character"})}
def from_glb(b,new):
    """(.hkx, what changed) with the movement of a .glb that to_glb made and an editor changed."""
    a=Animation(b);come=gltf.motions(new);plain=lambda x:x.rpartition(".")[0] if x.rpartition(".")[2].isdigit() and x.rpartition(".")[0] else x
    if not come:raise ValueError("The .glb holds no animation. Export it with its animations")
    theirs=come.get(NAME) or next((v for k,v in come.items() if plain(k)==NAME),None) or (next(iter(come.values())) if len(come)==1 else None)
    if theirs is None:raise ValueError(f"The .glb holds several animations, and none is called {NAME}")
    by={};tail={}
    for k,v in theirs.items():
        by.setdefault(k,v);k=plain(k);by.setdefault(k,v);n=k.rpartition("#")[2]
        if "#" in k and n.isdigit():tail[int(n)]=k
    names=[tail[i] if i in tail else n for i,n in enumerate(a.called())]
    if not any(n in by for n in names):raise ValueError("No bone of the .glb has the name of a bone of this animation")
    lines=a.lines();put={};changed=[];end=0;missing=[n for n in names if n not in by]
    for t,(name,old) in enumerate(zip(names,lines)):
        for k,now in by.get(name,{"lines":{}})["lines"].items():
            if nifmove._same(old[k],now,k=="turn"):continue
            put[t,k]=now;end=max(end,now[1][-1][0]);changed.append({"bone":name,"what":{"at":"place","turn":"turning","scale":"scale"}[k],"keys":len(now[1])})
    said={"movement":NAME,"state":"changed" if put else "the same","bones":a.tracks,**({"not_in_the_glb":len(missing)} if missing else {})}
    if not put:return b,said
    seconds=a.seconds
    if abs(end-a.seconds)>.5*(a.step or 1/30) and end>a.seconds:
        if a.travels:raise ValueError("This animation carries the way that the character walks, and it is longer now. Only a change within the same time can go back")
        seconds=end;said["seconds"]=[round(a.seconds,4),round(end,4)];said["note"]="The game keeps the length of some movements in its lists of animation data too. They are not changed here"
    step=a.step or 1/30;count=max(2 if seconds else 1,round(seconds/step)+1)
    if count*a.tracks*48>MOST*8:raise ValueError("The new movement is too long")
    if a.floats and (a.kind!=PLAIN or count!=a.frames):raise ValueError("This animation moves more than bones (numbers of its own), and that would be lost")
    times=[seconds*i/(count-1) if count>1 else 0 for i in range(count)];rows=[];want=[]
    for i,s in enumerate(times):
        for t in range(a.tracks):
            v={k:nifmove.value(put.get((t,k),lines[t][k]) if (t,k) in put or count!=a.frames else (False,[(0,a.rows[i][t][k])]),s,k=="turn") for k in ("at","turn","scale")};want.append(v);rows.append(struct.pack("<12f",*v["at"],0,*v["turn"],*v["scale"],0))
    out=_splined(a,[want[i:i+a.tracks] for i in range(0,len(want),a.tracks)],seconds,{t for t,_ in put}) if a.p.new and a.kind==SPLINE else _written(a,b"".join(rows),len(rows),seconds);z=Animation(out)
    if (z.frames,z.tracks,z.words,z.bones,z.names)!=(count,a.tracks,a.words,a.bones,a.names):raise ValueError("The new animation does not read back as it was written")
    if a.p.new and any(nifmove._angle(x["turn"],y["turn"])>.15 or max(abs(m-n) for k in ("at","scale") for m,n in zip(x[k],y[k]))>1e-3+2e-4*max(1,*(abs(m) for m in x["at"])) for q,r in zip(z.rows,[want[i:i+a.tracks] for i in range(0,len(want),a.tracks)]) for x,y in zip(q,r)):raise ValueError("The packed animation goes too far away from the one that was asked for")
    said.update(changed=changed[:200],changed_lists=len(changed),frames=[a.frames,count]);return out,said
def _written(a,rows,n,seconds):
    """The file with plain frames. They go behind all other data; the object of the animation stays at its place and becomes one of the plain kind."""
    p=a.p;w=p.wide;data=bytearray(p.data);local=dict(p.local);names=p.names;kinds=list(p.kinds)
    if a.kind==PLAIN and len(rows)==48*sum(len(r) for r in a.rows):data[a.lists:a.lists+len(rows)]=rows
    else:
        size=2*(w+8);body=a.body;whole=size if a.kind==PLAIN else (32 if w==8 else 28)+5*(w+8)+8
        for at in [x for x in local if body<=x<body+whole]:del local[at]
        data[body:body+whole]=bytes(whole);data+=bytes(-len(data)%16);local[body]=len(data);data+=rows;struct.pack_into("<iI",data,body+w,n,n|0x80000000);struct.pack_into("<iI",data,body+w+8+w,0,0x80000000)
        if a.kind!=PLAIN:
            key=b"\x09"+PLAIN.encode()+b"\0";i=names.find(key)
            if i<0:names=names.rstrip(b"\xff");i=len(names)+4;names+=struct.pack("<I",SIGNS[PLAIN])+key;names+=b"\xff"*(-len(names)%16)
            kinds=[(x,s,i+1 if x==a.at else c) for x,s,c in kinds]
    struct.pack_into("<if",data,a.type_at,1,seconds);return _file(p,data,local,names,kinds)
def _splined(a,rows,seconds,changed):
    """The file with new splines behind all other data. With as many frames as before, a bone that did not change keeps its bytes."""
    p=a.p;w=p.wide;data=bytearray(p.data);local=dict(p.local);most=a.most;n=len(rows);step=seconds/(n-1) if n>1 else 1/30;starts=[];ends=[];b=b"";even=lambda x,k:x+bytes(-len(x)%k)
    for k in range(max(1,math.ceil((n-1)/(most-1)))):
        part=rows[k*(most-1):k*(most-1)+most];old=a.blocks[k].own if n==a.frames else None
        own=[old[t] if old and t not in changed and old[t][0][0]>>2&15 in (0,1,2) else _bone([f[t] for f in part]) for t in range(a.tracks)]
        x=b"".join(m for m,_ in own)+b"".join(y for _,y in own);b=even(b,16);starts.append(len(b));ends.append(len(x));b+=x
    data+=bytes(-len(data)%16);lists=a.body+(32 if w==8 else 28);struct.pack_into("<4i3f",data,a.body,n,len(starts),most,4*a.tracks,(most-1)*step,1/((most-1)*step),step);struct.pack_into("<f",data,a.type_at+4,seconds)
    for i,x,count in ((0,struct.pack(f"<{len(starts)}I",*starts),len(starts)),(1,struct.pack(f"<{len(ends)}I",*ends),len(ends)),(4,even(b,16),len(even(b,16)))):data+=bytes(-len(data)%16);at=lists+i*(w+8);local[at]=len(data);struct.pack_into("<iI",data,at+w,count,count|0x80000000);data+=x
    return _file(p,data,local,p.names,list(p.kinds))
def _file(p,data,local,names,kinds):
    data+=bytes(-len(data)%16)
    full=lambda b:b+b"\xff"*(-len(b)%16);tables=[full(b"".join(struct.pack("<2I",*x) for x in sorted(local.items()))),full(b"".join(struct.pack("<3I",*x) for x in p.shared)),full(b"".join(struct.pack("<3I",*x) for x in kinds))];head=bytearray(p.b[:p.first+p.row*3]);at=len(head);types=p.sections["__types__"]
    struct.pack_into("<7I",head,p.names_at+20,at,*[len(names)]*6);at+=len(names);struct.pack_into("<I",head,types[0]+20,at);ends=[len(data)]
    for t in tables:ends.append(ends[-1]+len(t))
    struct.pack_into("<7I",head,p.head+20,at,*ends,ends[-1],ends[-1]);return bytes(head)+names+bytes(data)+b"".join(tables)
