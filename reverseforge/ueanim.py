"""Movements of Unreal (AnimSequence, 4.25 and later) as the game keeps them: one list of keys for each bone and for its place, its turn and its size. Read without the names of the
properties, and written again with other keys. Both compressions are read: the one that comes with Unreal, and ACL, which games from 5.3 on use as a rule (acl.py).

The layout is a fact of the format, as the public readers of it show; the code is ours. It knows itself: behind the keys stand two names, and behind them how long each part of the keys
is, and the sum has to be the length that was said in front."""
import math
import re
import struct
from . import acl

KINDS=("translation","rotation","scale");FORMS=("none","float96","fixed48","interval32","fixed32","float32","identity");PER_TRACK=2
ACL="This movement is packed with ACL in a way that is not read here"
NONE="This asset holds no movement in a form that is known here"
MOST=1<<20
_NAME=re.compile(rb"(?=([\x02-\xff]\0\0\0)([A-Za-z][\w.\-/ ]*)\0)")
def _u(b,at):return struct.unpack_from("<i",b,at)[0]
def _text(b,at):
    n=_u(b,at)
    if not 0<=n<=1000 or at+4+n>len(b) or n and b[at+3+n]:raise ValueError(NONE)
    return b[at+4:at+3+n].decode("latin-1") if n else "",at+4+n
def find(b):
    """Where the keys of a movement lie in the content of an asset, or None. {start, size, tail, frames, form, kinds, stream, tracks, sizes, strip, bones, codec}"""
    for m in _NAME.finditer(b):
        at=m.start()
        try:
            codec,p=_text(b,at)
            if len(codec)!=len(m[2]):continue
            curve,p=_text(b,p);n=_u(b,p);p+=4
            if not 0<=n<=len(b)-p:continue
            p+=n;frames=_u(b,p);key,*kinds=b[p+4:p+8];stream,tracks,sizes,strip=struct.unpack_from("<4i",b,p+8)
        except (ValueError,struct.error):continue
        if not 1<=frames<=MOST or key>PER_TRACK or max(kinds)>6 or min(stream,tracks,sizes)<0 or not 0<=strip<=4:continue
        size=stream+4*(tracks+sizes);start=at-size;each=2 if key==PER_TRACK else 4
        if start<16 or not tracks or tracks%each or struct.unpack_from("<2i",b,start-8)!=(size,0) or sizes not in (0,tracks//each*(1 if key==PER_TRACK else 2)):continue
        bones=_bones(b,start-8,tracks//each)
        if bones is None:continue
        return {"start":start,"size":size,"tail":p,"frames":frames,"form":key,"kinds":tuple(kinds),"stream":stream,"tracks":tracks,"sizes":sizes,"strip":strip,"bones":bones,"codec":codec,"curves":curve}
    return _acl(b)
def _acl(b):
    """The same for a movement packed with ACL: its block says itself how long it is."""
    at=0
    while (x:=acl.find(b,at)):
        start,end=x;at=start+9
        if start<16 or struct.unpack_from("<2i",b,start-8)[0]<end-start:continue
        size,apart=struct.unpack_from("<2i",b,start-8);c=acl.Clip(b[start:end]);bones=_bones(b,start-8,c.tracks)
        if apart or bones is None or start+size>len(b):continue
        m=re.search(rb"[\x02-\xff]\0\0\0([\w.]*ACL[\w.]*)\0",b);return {"start":start,"size":size,"tail":start+size,"frames":c.samples+c.loops,"bones":bones,"codec":m[1].decode() if m else "ACL","acl":c}
    return None
def _bones(b,end,n):
    """The bone of each track: its list lies in front of the names of the curves, whose number and width say where."""
    found={}
    for wide in (8,12,16,28):
        for k in range(0,2000):
            at=end-4-wide*k
            if at-4*n-12<0:break
            if _u(b,at)==k and _u(b,at-4*n-4)==n and _u(b,at-4*n-12)==1:  # before them: that the keys are there, and how long they were once
                r=struct.unpack_from(f"<{n}i",b,at-4*n)
                if all(0<=x<65536 for x in r) and len(set(r))==n:found[at]=list(r)
    return found[min(found)] if found else None  # with one bone and one curve the name of the curve looks like such a list too, but nearer
def packed(b):return b"ACL" in b and re.search(rb"[\x02-\xff]\0\0\0[\w.]*ACL[\w.]*\0",b) is not None
def _w(x,y,z):return (x,y,z,math.sqrt(max(0.0,1-x*x-y*y-z*z)))
def _small(v,low):
    """One of the ten or eleven bit numbers with an exponent of three bits."""
    part,some=(64,17) if low else (128,16);e=v//part&7;return struct.unpack("<f",struct.pack("<I",(e+123)<<23|(v&part-1)<<some|(v&part*8)<<(31-(9 if low else 10))))[0]
def _values(s,at,form,mask,n,turn,per):
    """(values, where they end) of n keys."""
    full=mask&7 or 7;on=[bool((full if form in (0,1) and not turn else mask)>>i&1) for i in range(3)];out=[]
    if form in (0,1):
        if turn and form==0 and not per:
            for i in range(n):out.append(struct.unpack_from("<4f",s,at+16*i))
            return out,at+16*n
        if turn:on=[True]*3
        k=sum(on);rows=struct.unpack_from(f"<{k*n}f",s,at);at+=4*k*n
        for i in range(n):
            r=iter(rows[k*i:k*i+k]);v=[next(r) if o else 0.0 for o in on];out.append(_w(*v) if turn else tuple(v))
    elif form==2:
        if not per:on=[True]*3
        k=sum(on);rows=struct.unpack_from(f"<{k*n}H",s,at);at+=2*k*n;size,mid=(32767.0,32767) if turn or not per else (1.0,255);more=128.0 if not turn and not per else 1.0
        for i in range(n):
            r=iter(rows[k*i:k*i+k]);v=[(next(r)-mid)/size*more if o else 0.0 for o in on];out.append(_w(*v) if turn else tuple(v))
    elif form==3:
        low=[0.0]*3;wide=[0.0]*3
        if per:
            for i in range(3):
                if on[i]:low[i],wide[i]=struct.unpack_from("<2f",s,at);at+=8
        else:low,wide=struct.unpack_from("<3f",s,at),struct.unpack_from("<3f",s,at+12);at+=24
        for x in struct.unpack_from(f"<{n}I",s,at):
            a,c,d=x>>21,x>>10&2047,x&1023;v=((a-1023)/1023,(c-1023)/1023,(d-511)/511) if turn else ((d-511)/511,(c-1023)/1023,(a-1023)/1023)
            v=[u*w+l for u,w,l in zip(v,wide,low)];out.append(_w(*v) if turn else tuple(v))
        at+=4*n
    elif form in (4,5) and turn:
        for x in struct.unpack_from(f"<{n}I",s,at):
            a,c,d=x>>21,x>>10&2047,x&1023;out.append(_w((a-1023)/1023,(c-1023)/1023,(d-511)/511) if form==4 else _w(_small(a,False),_small(c,False),_small(d,True)))
        at+=4*n
    elif form==6:out=[(0.0,0.0,0.0,1.0) if turn else (0.0,0.0,0.0)]*n
    else:raise ValueError("A key of this movement is kept in a form that is not known here")
    return out,at
def _times(s,at,n,frames,listed):
    if not listed or n<2:return [0.0] if n==1 else [i*(frames-1)/(n-1) for i in range(n)],at
    at+=-at%4;r=struct.unpack_from(f"<{n}{'B' if frames<256 else 'H'}",s,at);at+=n*(1 if frames<256 else 2)
    if any(a>=c for a,c in zip(r,r[1:])) or r[-1]>=frames:raise ValueError("The times of this movement are damaged")
    return [float(x) for x in r],at
def read(b):
    """{frames, codec, form, tracks: [{bone, translation, rotation, scale}]}; each line is [(frame, values)], or None where the movement says nothing."""
    f=find(b)
    if f is None:raise ValueError(ACL if packed(b) else NONE)
    if "acl" in f:
        c=f["acl"];one=lambda v:v and [(float(i),x) for i,x in enumerate(v+v[:1] if c.loops and len(v)>1 else v)];out=[{"bone":bone,**{k:one(c.line(k,i)) for k in KINDS}} for i,bone in enumerate(f["bones"])]
        if any(not math.isfinite(x) for t in out for k in KINDS for _,v in t[k] or () for x in v):raise ValueError("The keys of this movement are damaged")
        return {"frames":f["frames"],"codec":f["codec"],"form":"ACL "+{7:"2.0",10:"2.1"}.get(c.version,"2.1 before its release"),"tracks":out}
    return {"frames":f["frames"],"codec":f["codec"],"form":("constant steps","own times","each track its own way")[f["form"]],"tracks":[{"bone":bone,**{k:x and x[0] for k,x in t.items()}} for bone,t in zip(f["bones"],_lines(b,f))]}
def _lines(b,f):
    """For each track {kind: (line, its bytes)}. The bytes only where each track is packed on its own."""
    a=f["start"];places=struct.unpack_from(f"<{f['tracks']}i",b,a);sizes=struct.unpack_from(f"<{f['sizes']}i",b,a+4*f["tracks"]);s=b[a+4*(f["tracks"]+f["sizes"]):a+f["size"]];per=f["form"]==PER_TRACK;out=[]
    def one(kind,at,n=None):
        turn=kind=="rotation"
        if at<0 or n==0:return None
        if at%4 or at>=len(s):raise ValueError("The keys of this movement are damaged")
        if per:h,=struct.unpack_from("<I",s,at);form,mask,n,p=h>>28,h>>24&7,h&0xFFFFFF,at+4;listed=bool(h>>27&1)
        else:form,mask,p,listed=f["kinds"][KINDS.index(kind)],7,at,f["form"]==1;form=(1 if turn else 0) if n==1 else form
        if not 0<n<=MOST or form>6:raise ValueError("The keys of this movement are damaged")
        v,p=_values(s,p,form,mask,n,turn,per);t,p=_times(s,p,n,f["frames"],listed);p=min(len(s),p+-p%4)
        if any(not math.isfinite(x) for r in v for x in r):raise ValueError("The keys of this movement are damaged")
        return list(zip(t,v)),s[at:p] if per else None
    try:
        for i in range(len(f["bones"])):
            if per:x=(places[2*i],),(places[2*i+1],),((sizes[i],) if sizes else (-1,))
            else:x=places[4*i:4*i+2],places[4*i+2:4*i+4],(sizes[2*i:2*i+2] if sizes else (-1,))
            out.append({k:one(k,*y) for k,y in zip(KINDS,x)})
    except struct.error:raise ValueError("The keys of this movement are damaged") from None
    return out
def _pack(line,turn,frames,short):
    """The keys of one line. Full numbers, or for turns 16 bits for each when the room is small."""
    n=len(line);times=[t for t,_ in line];even=[0.0] if n==1 else [i*(frames-1)/(n-1) for i in range(n)];listed=n>1 and any(abs(a-c)>1e-4 for a,c in zip(times,even));form=2 if turn and short else 1
    if listed and (any(abs(t-round(t))>1e-4 for t in times) or round(times[0]) or round(times[-1])!=frames-1):raise ValueError("A key of the movement lies between two frames")
    rows=[]
    for _,v in line:
        if turn:
            q=math.sqrt(sum(x*x for x in v))
            if q<1e-6:raise ValueError("A turn of the movement is none")
            v=[x/q*(-1 if v[3]<0 else 1) for x in v[:3]]  # the fourth number is worked out by the game, and never below zero
        if any(not math.isfinite(x) or abs(x)>1e30 for x in v):raise ValueError("A number of the movement is none")
        rows+=v
    b=struct.pack("<I",form<<28|(8 if listed else 0)<<24|7<<24|n)+(struct.pack(f"<{3*n}H",*(round(x*32767)+32767 for x in rows)) if form==2 else struct.pack(f"<{3*n}f",*rows));b+=bytes(-len(b)%4)
    if listed:b+=struct.pack(f"<{n}{'B' if frames<256 else 'H'}",*(round(t) for t in times));b+=bytes(-len(b)%4)
    return b
def put(b,new,*,grow=None):
    """The asset with other keys. new: {(bone, kind): line}. What is not in it stays, byte for byte where each track is packed on its own. grow: what makes the asset longer or
    shorter, (old, start, end, bytes) -> new; without it, or when it gives None, the new keys have to fit into the room of the old ones."""
    f=find(b)
    if f is None:raise ValueError(ACL if packed(b) else NONE)
    have={(bone,k) for bone in f["bones"] for k in KINDS};wrong=[x for x in new if x not in have]
    if wrong:raise ValueError(f"The movement has no track for bone {wrong[0][0]}. Only bones that it moves already can be changed")
    if not new:return b
    if "acl" in f:return _again(b,f,new,grow)
    lines=_lines(b,f)
    sized=f["sizes"] or any(k=="scale" for _,k in new);last=None
    for short in (False,True):
        places=[];sizes=[];s=bytearray()
        for bone,t in zip(f["bones"],lines):
            for k in KINDS:
                if k=="scale" and not sized:continue
                line=new.get((bone,k));old=t[k];to=sizes if k=="scale" else places
                if line is None and old is None:to.append(-1);continue
                to.append(len(s));s+=_pack(line,k=="rotation",f["frames"],short) if line is not None else old[1] if old[1] is not None else _pack(old[0],k=="rotation",f["frames"],False)
        front=struct.pack(f"<{len(places)+len(sizes)}i",*places,*sizes);tail=b[f["start"]+f["size"]:f["tail"]];size=len(front)+len(s)
        def whole(stream):return struct.pack("<2i",len(front)+len(stream),0)+front+stream+tail+struct.pack("<i4B4i",f["frames"],PER_TRACK,6,6,6,len(stream),len(places),len(sizes),1 if sizes else f["strip"] or 1)
        a,z=f["start"]-8,f["tail"]+24
        if size<=f["size"]:out=b[:a]+whole(bytes(s)+bytes(f["size"]-size))+b[z:];break
        out=grow(b,a,z,whole(bytes(s))) if grow else None
        if out is not None:break
        last=size
    else:raise ValueError(f"The new movement needs {last-f['size']} bytes more than the old one, and this asset cannot grow here")
    g=find(out)
    if g is None or g["bones"]!=f["bones"] or g["frames"]!=f["frames"]:raise ValueError("The new movement does not read back as it was written")
    return out
def _again(b,f,new,grow):
    """put() for a movement packed with ACL: what is not in new keeps its bits."""
    from .nifmove import value
    c=f["acl"];n=f["frames"];rows={}
    for (bone,k),line in new.items():rows[bone,k]=[tuple(v) for _,v in line] if len(line)==1 else [tuple(value((False,line),float(i),k=="rotation")) for i in range(n)]
    if c.loops:
        if any(len(v)>1 and max(abs(x-y) for x,y in zip(v[0],v[-1]))>acl.CLOSE[k] and not(k=="rotation" and max(abs(x+y) for x,y in zip(v[0],v[-1]))<=acl.CLOSE[k]) for (_,k),v in rows.items()):c.open()
        else:rows={x:v[:-1] if len(v)>1 else v for x,v in rows.items()}
    at={bone:i for i,bone in enumerate(f["bones"])}
    for (bone,k),v in rows.items():c.set(k,at[bone],v)
    block=c.bytes();a=f["start"]-8;z=f["tail"]
    if len(block)<=f["size"]:out=b[:a+8]+block+bytes(f["size"]-len(block))+b[z:]
    else:
        out=grow(b,a,z,struct.pack("<2i",len(block),0)+block) if grow else None
        if out is None:raise ValueError(f"The new movement needs {len(block)-f['size']} bytes more than the old one, and this asset cannot grow here")
    g=find(out)
    if g is None or g["bones"]!=f["bones"] or g["frames"]!=n:raise ValueError("The new movement does not read back as it was written")
    return out
def _room(rows,whole,start,end):
    """Which of the objects holds the bytes from start to end, and which ones lie behind it. rows: [(place, size)]. None unless the objects fill all up to whole one behind the other, so that no byte belongs to nobody."""
    at=0;mine=None;far=[]
    for i,(place,size) in sorted(enumerate(rows),key=lambda x:x[1]):
        if place!=at or size<0:return None
        at+=size
        if mine is not None:far.append(i)
        elif place<=start<=end<=at:mine=i
    return (mine,far) if at==whole and mine is not None else None
def longer(b,start,end,new):
    """The asset of a container of Unreal 5 with one part replaced by a longer or shorter one. The objects behind it (notices of a step, for one) move as they are. Only when its objects fill all behind its front; up to 5.2, only when it holds one."""
    from . import uetex
    by=len(new)-(end-start);a=bytearray(b[:start]+new+b[end:])
    if (z:=uetex._early(b)):
        if not z["front"]<=start<=end<=len(b):return None
        struct.pack_into("<Q",a,z["object"]+8,len(a)-z["front"])
    elif (z:=uetex._zen(b)):
        front=z["front"];at=z["off"][2];n,rest=divmod(z["off"][3]-at,72)
        if z["levels"] or not n or rest:return None
        rows=[struct.unpack_from("<qq",b,at+72*i) for i in range(n)];whole=sum(size for _,size in rows)
        if uetex._less(z,b,whole) is None or (r:=_room(rows,whole,start-front,end-front)) is None:return None
        for i,to in [(r[0],8)]+[(i,0) for i in r[1]]:struct.pack_into("<q",a,at+72*i+to,struct.unpack_from("<q",b,at+72*i+to)[0]+by)
    else:return None
    a=bytes(a);return a if uetex.same_front(b,a) else None
class Apart:
    """The same for an asset of a .pak, whose lists lie in a file of their own: call it as longer(), and then take head. Only when the end of the objects is told where it has to be."""
    def __init__(self,head):self.head=head
    def __call__(self,b,start,end,new):
        from . import assets
        rows=assets.lists(self.head);front=len(self.head);whole=front+len(b)-4
        if not rows or not rows[1] or b[-4:]!=b"\xc1\x83\x2a\x9e":return None
        put=[(o,"<2q" if wide==8 else "<2i") for *_,o,wide in rows[1]];told=[struct.unpack_from(form,self.head,o) for o,form in put];hits=[m.start() for m in re.finditer(re.escape(struct.pack("<q",whole)),self.head)]
        if len(hits)!=1 or (r:=_room([(place-front,size) for size,place in told],len(b)-4,start,end)) is None:return None
        by=len(new)-(end-start);a=bytearray(self.head)
        for i in [r[0]]+r[1]:size,place=told[i];struct.pack_into(put[i][1],a,put[i][0],size+by*(i==r[0]),place+by*(i!=r[0]))
        struct.pack_into("<q",a,hits[0],whole+by);self.head=bytes(a);return b[:start]+new+b[end:]
WAY={"translation":"at","rotation":"turn","scale":"scale"};SAYS={"translation":"place","rotation":"turning","scale":"scale"};_ROOT="Unreal"
def _swap(kind,v):
    """Between the axes of Unreal (left-handed, Z up, centimetres) and those of glTF. The same way there and back, but for the hundred."""
    return (-v[0],-v[2],-v[1],v[3]) if kind=="rotation" else (v[0],v[2],v[1])
def _out(kind,v):v=_swap(kind,v);return tuple(x/100 for x in v) if kind=="translation" else v
def _in(kind,v):v=_swap(kind,v);return tuple(x*100 for x in v) if kind=="translation" else v
def _seen(r,seconds,by):
    """{(bone, kind): (False, [(second, value in glTF)])} of a movement."""
    step=seconds/max(1,r["frames"]-1);return {(t["bone"],k):(False,[(f*step,tuple(x*by(t["bone"],k) for x in _out(k,v))) for f,v in t[k]]) for t in r["tracks"] for k in KINDS if t[k]}
def _even(sizes,above):
    """Bones without a size of their own, as the model has them in its .glb (uemesh._unsized), so that both fit together in an editor. Gives what a place or a size of a bone is multiplied by."""
    def whole(i):
        k=1.0
        for _ in range(500):
            if i is None:break
            k*=sizes.get(i,1.0);i=above.get(i)
        return k
    return lambda i,kind:whole(above.get(i)) if kind=="translation" else 1/sizes.get(i,1.0) if kind=="scale" else 1.0
def glb(b,name,about):
    """(.glb, what is in it). about: {seconds, bones: [{name, parent}], rest: [{translation, rotation, scale}]} of the skeleton, as the reader of Unreal tells it."""
    from . import gltf,nifmove
    r=read(b);bones=about["bones"];rest=about["rest"];seconds=float(about["seconds"])
    if len(rest)!=len(bones) or max(t["bone"] for t in r["tracks"])>=len(bones):raise ValueError("The skeleton of this movement has fewer bones than it moves")
    if not seconds>0 and r["frames"]>1:raise ValueError("How long this movement takes is not known")
    sizes={i:t["scale"] for i,t in enumerate(rest) if any(abs(v-1)>1e-3 for v in t["scale"])}
    sizes={i:v[0] for i,v in sizes.items()} if len(sizes)<4 and all(v[0]>1e-3 and max(v)-min(v)<=1e-3*v[0] for v in sizes.values()) else {};by=_even(sizes,{i:x["parent"] for i,x in enumerate(bones) if x["parent"]>=0})
    lines=_seen(r,seconds,by);g=gltf.Glb({"model":"unreal-movement"});n=g.d["nodes"];n.append({"name":f"{_ROOT} {seconds:.9g}s"+"".join(f" {i}x{v:.6g}" for i,v in sizes.items()),"children":[]})
    for i,(x,t) in enumerate(zip(bones,rest)):
        up=x["parent"]
        if up>=i:raise ValueError("The skeleton of this movement is damaged")
        n.append({"name":f"{x['name']}#{i}",**{k:[v*by(i,k) for v in _out(k,t[k])] for k in KINDS}});n[up+1 if up>=0 else 0].setdefault("children",[]).append(i+1)
    g.d["skins"].append({"name":"Skeleton","joints":list(range(1,len(bones)+1))})
    g.motion(name,[(bone+1,k,False,[t for t,_ in keys],[v for _,v in keys]) for (bone,k),(_,keys) in ((x,(s,nifmove._fine(y) if x[1]=="rotation" else y)) for x,(s,y) in lines.items())])
    extra=about.get("additive") not in (None,"AAT_None")
    return bytes(g),{"kind":"movement of Unreal","seconds":round(seconds,4),"frames":r["frames"],"bones":len(bones),"bones_moved":len(r["tracks"]),"kept_as":r["form"],**({"note":"This movement is added to another one. In an editor it looks bent, because it holds only the difference"} if extra else {})}
def back(b,new,*,grow=longer):
    """(asset, what changed) with the movement of a .glb that glb() made and an editor changed. Only bones that the movement moves already, and only within the same time."""
    from . import gltf,nifmove
    r=read(b);come=gltf.motions(new)
    if not come:raise ValueError("The .glb holds no animation. Export it with its animations")
    by={};seconds=None
    for one in come.values():
        for k,v in one.items():
            i=gltf.plain(k).rpartition("#")[2]
            if not i.isdigit():continue
            for w,line in v["lines"].items():
                if (int(i),w) in by:raise ValueError("The .glb holds several movements of the same bone. Export only the one that belongs to this file")
                by[int(i),w]=line
    sizes={};above={};number=lambda x:int(n) if x and "#" in x and (n:=gltf.plain(x).rpartition("#")[2]).isdigit() else None
    for x,up in gltf.nodes(new):
        if (m:=re.match(_ROOT+r" ([\d.e+-]+)s((?: \d+x[\d.e+-]+)*)(\.\d+)?$",x)):seconds=float(m[1]);sizes={int(a):float(c) for a,c in (q.split("x") for q in m[2].split())}
        if number(x) is not None and number(up) is not None:above[number(x)]=number(up)
    if any(not 1e-6<v<1e9 for v in sizes.values()):raise ValueError("The .glb says an odd size for a bone")
    by_=_even(sizes,above)
    if not any(t["bone"]==i for t in r["tracks"] for i,_ in by):raise ValueError("No bone of the .glb has the name of a bone that this movement moves")
    if seconds is None:raise ValueError(f"The .glb lost the object that says how long the movement takes ({_ROOT} ...s). Keep it in the editor")
    n=r["frames"];put_={};changed=[];lines=_seen(r,seconds,by_);missing=set()
    for t in r["tracks"]:
        for k in KINDS:
            now=by.get((t["bone"],WAY[k]));turn=k=="rotation"
            if now is None:
                if t[k]:missing.add(t["bone"])
                continue
            old=lines.get((t["bone"],k))
            if old and nifmove._same(old,now,turn):continue
            if not old and len(now[1])>0 and all((nifmove._angle(v,now[1][0][1])<.1 if turn else max(abs(a-c) for a,c in zip(v,now[1][0][1]))<1e-4) for _,v in now[1]):continue  # the movement says nothing of it, and it stands still
            if now[1][-1][0]>seconds+.75*seconds/max(1,n-1)+.05:raise ValueError("The new movement is longer. Only a change within the same time can go back")
            rows=[(float(f),_in(k,tuple(x/by_(t["bone"],k) for x in nifmove.value(now,seconds*f/max(1,n-1),turn)))) for f in range(n)];first=rows[0][1]
            if all(nifmove._angle(v,first)<.005 if turn else max(abs(a-c) for a,c in zip(v,first))<(1e-3 if k=="translation" else 1e-5) for _,v in rows):rows=[(0.0,first)]
            put_[t["bone"],k]=rows;changed.append({"bone":t["bone"],"what":SAYS[k],"keys":len(rows)})
    moved={t["bone"] for t in r["tracks"]};other={i for i,_ in by if i not in moved}
    said={"state":"changed" if put_ else "the same","bones":len(moved),**({"not_in_the_glb":len(missing)} if missing else {}),**({"bones_that_it_does_not_move":len(other)} if other else {})}
    if not put_:return b,said
    return put(b,put_,grow=grow),{**said,"changed":changed[:200],"changed_lists":len(changed)}
