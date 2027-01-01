"""Animations inside models of the Creation Engine (.nif): which nodes move, when, and new movement put back.

A node moves by a controller of its own, or by a sequence with a name (Open, Close) that a manager plays. Both lead to an interpolator and from there to lists of keys:
turning, place and scale. An editor gets them as one glTF animation for each sequence, and one for all that moves by itself. What comes back is held against the old curve
at every moment the editor wrote: only a list that really differs is written, as straight keys, and every other one stays byte by byte.

The characters of Skyrim and Fallout 4 do not move by these parts but by files of Havok (.hkx), which hkx.py reads. Lights, colors and visibility that change with time are
named and stay as they are. The layout follows the public description of the format; no code of others is here."""
import math
import struct
from collections import Counter
from . import gltf,nif

NONE=-3e38;ITSELF="(by itself)";GRID=1/30;MOST=200_000
# ---- numbers
def _mul(a,b):x,y,z,w=a;p,q,r,s=b;return (w*p+x*s+y*r-z*q,w*q-x*r+y*s+z*p,w*r+x*q-y*p+z*s,w*s-x*p-y*q-z*r)
def _one(q):n=math.sqrt(sum(x*x for x in q));return tuple(x/n for x in q) if n>1e-9 else (0.0,0.0,0.0,1.0)
def _angle(a,b):
    """Between two turns, in degrees."""
    a,b=_one(a),_one(b);s=1 if sum(x*y for x,y in zip(a,b))>=0 else -1;return math.degrees(4*math.asin(min(1,math.dist(a,[s*x for x in b])/2)))
def _between(a,b,u,turn):
    if not turn:return tuple(x+(y-x)*u for x,y in zip(a,b))
    c=sum(x*y for x,y in zip(a,b))
    if c<0:b=tuple(-x for x in b);c=-c
    if c>.9999995:return _one([x+(y-x)*u for x,y in zip(a,b)])
    w=math.acos(min(1,c));return _one([(math.sin((1-u)*w)*x+math.sin(u*w)*y)/math.sin(w) for x,y in zip(a,b)])
def value(line,t,turn):
    """The value of (step, [(time, value)]) at a moment."""
    step,keys=line;lo,hi=0,len(keys)-1
    if t<=keys[0][0]:return keys[0][1]
    if t>=keys[-1][0]:return keys[-1][1]
    while hi-lo>1:
        m=(lo+hi)//2
        if keys[m][0]<=t:lo=m
        else:hi=m
    (p,a),(q,b)=keys[lo],keys[hi];return a if step or q<=p else _between(a,b,(t-p)/(q-p),turn)
def _curve(keys,form):
    """A function of the time out of keys with tangents. Of the two that each key has, the first belongs to the way in and the second to the way out, and both count for the whole step."""
    n=len(keys);v=[k[1] for k in keys]
    if form==2:into,out=[k[2] for k in keys],[k[3] for k in keys]
    else:
        into=[];out=[]
        for i,(t,p,(s,b,c)) in enumerate(keys):
            before=tuple(x-y for x,y in zip(p,v[i-1])) if i else None;after=tuple(y-x for x,y in zip(p,v[i+1])) if i<n-1 else None;d0=before or after or (0.0,)*len(p);d1=after or d0
            l0=t-keys[i-1][0] if i else 0;l1=keys[i+1][0]-t if i<n-1 else 0;whole=l0+l1 or 1;f0=2*l0/whole if i and i<n-1 else 1;f1=2*l1/whole if i and i<n-1 else 1
            into.append(tuple(f0*((1-s)*(1-c)*(1+b)/2*x+(1-s)*(1+c)*(1-b)/2*y) for x,y in zip(d0,d1)));out.append(tuple(f1*((1-s)*(1+c)*(1+b)/2*x+(1-s)*(1-c)*(1-b)/2*y) for x,y in zip(d0,d1)))
    def at(t):
        if t<=keys[0][0]:return v[0]
        if t>=keys[-1][0]:return v[-1]
        i=next(i for i in range(1,n) if keys[i][0]>t);p,q=keys[i-1][0],keys[i][0];u=(t-p)/(q-p);a,b=u*u*u,u*u
        return tuple((2*a-3*b+1)*x+(3*b-2*a)*y+(a-2*b+u)*o+(a-b)*j for x,y,o,j in zip(v[i-1],v[i],out[i-1],into[i]))
    return at
def _times(times):
    """The moments of the keys, and between them one for each thirtieth of a second."""
    times=sorted(set(times));lo,hi=times[0],times[-1]
    if (hi-lo)/GRID>MOST:raise ValueError("too long")
    out=[]
    for p,q in zip(times,times[1:]):k=max(1,math.ceil((q-p)/GRID-1e-6));out+=[p+(q-p)*i/k for i in range(k)]
    return out+[hi]
def _line(keys,form):
    """(step, [(time, value)]) of keys that hold places or scales."""
    if len(keys)==1 or form in (1,5):return form==5,[(k[0],k[1]) for k in keys]
    at=_curve(keys,form);return False,[(t,at(t)) for t in _times(k[0] for k in keys)]
def _fine(keys):
    """Turns so near each other that it makes no difference how an editor goes from one to the next."""
    out=keys[:1]
    for (p,a),(q,b) in zip(keys,keys[1:]):
        k=max(1,math.ceil(_angle(a,b)/8));out+=[(p+(q-p)*i/k,_between(a,b,i/k,True)) for i in range(1,k)]+[(q,b)]
    return out
# ---- parts of the file
def _keys(r,width,quat=False):
    """(form, keys): (time, value), or with both tangents, or with (tension, bias, continuity)."""
    n=r.one("I");form=r.one("I") if n else 1
    if n>MOST or form not in (1,2,3,5):raise ValueError("unknown keys")
    out=[]
    for _ in range(n):
        t,v=r.one("f"),r(f"{width}f");k=(t,v)
        if form==2 and not quat:k=(t,v,r(f"{width}f"),r(f"{width}f"))
        if form==3:k=(t,v,r("3f"))
        out.append(k)
    if any(not math.isfinite(x) for k in out for v in k for x in (v if isinstance(v,tuple) else (v,))) or any(b[0]<a[0] for a,b in zip(out,out[1:])):raise ValueError("unknown keys")
    return form,out
def _data(b):
    """{turn, at, scale: (step, keys)} of the lists that hold something, and where each of the three lies."""
    r=nif.R(b);out={};n=r.one("I")
    if n:
        form=r.one("I")
        if form==4:
            axes=[_keys(r,1) for _ in range(3)];go=[(lambda t,v=k:(v[0][1])) if len(k)==1 else (lambda t:(0.0,)) if not k else _curve(k,f) if f in (2,3) else (lambda t,line=(f==5,[(x[0],x[1]) for x in k]):value(line,t,False)) for f,k in axes]
            if times:=[k[0] for _,x in axes for k in x]:
                turn=lambda t:_mul(_mul(_about(2,go[2](t)[0]),_about(1,go[1](t)[0])),_about(0,go[0](t)[0]));out["turn"]=(all(f==5 for f,k in axes if k) and len(times)>1,_fine([(t,turn(t)) for t in _times(times)]))
        else:
            r.at=0;form,keys=_keys(r,4,True);line=[(k[0],_one((*k[1][1:],k[1][0]))) for k in keys];out["turn"]=(form==5,line if form==5 else _fine(line))
    a=r.at;form,keys=_keys(r,3)
    if keys:out["at"]=_line(keys,form)
    b1=r.at;form,keys=_keys(r,1)
    if keys:out["scale"]=_line(keys,form)
    if r.at!=len(b):raise ValueError("unknown keys")
    return out,(0,a,b1,len(b))
def _about(axis,angle):q=[0.0,0.0,0.0,math.cos(angle/2)];q[axis]=math.sin(angle/2);return tuple(q)
SPLINES={"NiBSplineTransformInterpolator":60,"NiBSplineCompTransformInterpolator":84}
def _spline(n,i):
    """{what: (step, keys)} of an interpolator that keeps smooth curves: points that pull at a cubic one (B-spline), whose ends lie on the first and the last point."""
    b=n.blocks[i];start,stop,data,basis=struct.unpack_from("<2f2i",b);put=struct.unpack_from("<3I",b,48);packed=len(b)==84;many=struct.unpack_from("<6f",b,60) if packed else ()
    if not (0<=data<len(n.blocks) and 0<=basis<len(n.blocks) and n.kinds[data]=="NiBSplineData" and n.kinds[basis]=="NiBSplineBasisData" and math.isfinite(start) and math.isfinite(stop) and 0<=stop-start<36000):raise ValueError("unknown spline")
    r=nif.R(n.blocks[data]);floats=r.many("f",r.one("I"));shorts=r.many("h",r.one("I"));count,=struct.unpack_from("<I",n.blocks[basis]);out={}
    if not 4<=count<=MOST:raise ValueError("unknown spline")
    spans=count-3;first=max(1,min(256,math.ceil((stop-start)/spans/GRID)));knots=[0.0]*3+[float(x) for x in range(spans+1)]+[float(spans)]*3
    for j,(k,wide) in enumerate((("at",3),("turn",4),("scale",1))):
        if put[j]==0xffff or put[j]==0xffffffff:continue
        row=(shorts if packed else floats)[put[j]:put[j]+wide*count]
        if len(row)!=wide*count:raise ValueError("unknown spline")
        if packed:row=[many[2*j]+x/32767*many[2*j+1] for x in row]
        if not all(map(math.isfinite,row)):raise ValueError("unknown spline")
        turn=k=="turn";points=[row[x:x+wide] for x in range(0,len(row),wide)];keys=[];loose=.05 if turn else 1e-3*max(1e-3,*(max(c)-min(c) for c in zip(*points)))
        def at(s,u):
            d=[points[s+x] for x in range(4)]
            for a in range(1,4):
                for x in range(3,a-1,-1):lo,hi=knots[s+x],knots[s+x+4-a];w=(u-lo)/(hi-lo);d[x]=[(1-w)*p+w*q for p,q in zip(d[x-1],d[x])]
            return _one((*d[3][1:],d[3][0])) if turn else tuple(d[3])
        for s in range(spans):
            # An editor goes straight from key to key, so a piece that bends more gets more of them.
            each=first;line=[at(s,s+e/each) for e in range(each+1)]
            while each<256:
                # Half way is not enough: a piece that bends one way and then the other meets the straight line there.
                half=[at(s,s+(e+.5)/each) for e in range(each)];near=lambda v,p,q,w:(_angle if turn else math.dist)(v,_between(p,q,w,turn))<=loose
                if all(near(m,p,q,.5) and near(at(s,s+(e+.25)/each),p,q,.25) for e,(p,m,q) in enumerate(zip(line,half,line[1:]))):break
                line=[v for pair in zip(line,half) for v in pair]+line[-1:];each*=2
            keys+=[(start+(stop-start)*(s+e/each)/spans,v) for e,v in enumerate(line if s==spans-1 else line[:-1])]
            if len(keys)>MOST:raise ValueError("unknown spline")
        out[k]=(False,keys[:1] if stop==start else keys)
    return out
class _File:
    """What moves in a model."""
    def __init__(self,n):
        self.n=n;self.moves=[];self.other=Counter();names={};own={};self.sequences=[]
        nodes={i:p for i in range(len(n.blocks)) if (p:=n.part(i)) and "turn" in p}
        for i,p in nodes.items():names.setdefault(p["name"],[]).append(i)
        seen=set()
        for i,p in nodes.items():
            c=p["controller"]
            while 0<=c<len(n.blocks) and c not in seen:
                seen.add(c);k=n.kinds[c];b=n.blocks[c]
                if len(b)<26:break
                if k=="NiTransformController" and len(b)==30:self._track(own,i,struct.unpack_from("<i",b,26)[0])
                elif k=="NiControllerManager":self._manager(b,names)
                elif k not in ("NiMultiTargetTransformController",):self.other[k]+=1
                c,=struct.unpack_from("<i",b,0)
        for i,k in enumerate(n.kinds):
            if k.endswith("Controller") and i not in seen and k not in ("NiMultiTargetTransformController",):self.other[k]+=1
        if own:
            # Each of them has a time of its own.
            self.moves.insert(0,{"name":ITSELF,"tracks":own,"sequence":None})
    def _track(self,tracks,node,i):
        n=self.n
        if not 0<=i<len(n.blocks):return
        smooth=SPLINES.get(n.kinds[i])==len(n.blocks[i])
        if not smooth and (n.kinds[i]!="NiTransformInterpolator" or len(n.blocks[i])!=36):self.other[n.kinds[i]]+=1;return
        v=struct.unpack_from("<8fi",n.blocks[i],16 if smooth else 0);lines={};at,q,z,data=v[:3],v[3:7],v[7],-1 if smooth else v[8];spans=None
        if smooth:
            try:lines=_spline(n,i)
            except (ValueError,struct.error,OverflowError):self.other[n.kinds[i]+" (not read)"]+=1;return
        if 0<=data<len(n.blocks):
            try:
                if n.kinds[data] not in ("NiTransformData","NiKeyframeData"):raise ValueError("unknown keys")
                lines,spans=_data(n.blocks[data])
            except (ValueError,struct.error,OverflowError):self.other[n.kinds[data]+" (not read)"]+=1;return
        pose={}
        if "at" not in lines and all(math.isfinite(x) and x>NONE for x in at):pose["at"]=(False,[(0.0,tuple(at))])
        if "turn" not in lines and all(math.isfinite(x) and x>NONE for x in q) and any(q):pose["turn"]=(False,[(0.0,_one((*q[1:],q[0])))])
        if "scale" not in lines and math.isfinite(z) and z>NONE:pose["scale"]=(False,[(0.0,(z,))])
        if node in tracks:self.other["a second movement of one node"]+=1;return
        if lines or pose:tracks[node]={"lines":{**pose,**lines},"pose":set(pose),"part":i,"data":data if spans else -1,"spans":spans,"smooth":smooth}
    def _manager(self,b,names):
        r=nif.R(b,26);r.one("B");rows=r.many("i",r.one("I"))
        for i in rows:
            if not 0<=i<len(self.n.blocks) or self.n.kinds[i]!="NiControllerSequence":continue
            try:self._sequence(i,names)
            except (ValueError,struct.error):self.other["NiControllerSequence (not read)"]+=1
    def _sequence(self,i,names):
        n=self.n;r=nif.R(n.blocks[i]);name=n.name(r.one("i"));count,_=r("II");tracks={}
        for _ in range(count):
            part,_c,_p=r("iiB");node,_prop,kind,_id,_in=r("5i");node,kind=n.name(node),n.name(kind)
            if kind!="NiTransformController":self.other[kind or "?"]+=1;continue
            if len(names.get(node,()))!=1:self.other["a node that is not there, or twice"]+=1;continue
            self._track(tracks,names[node][0],part)
        r.one("f");keys=r.one("i");cycle,_f=r("If");at=r.at;start,stop=r("ff");r("ii")
        for x in ([r.one("H")] if n.stream>28 else []):r.many("i",x)
        if r.at!=len(r.b):raise ValueError("unknown sequence")
        self.moves.append({"name":name or f"sequence {i}","tracks":tracks,"sequence":i,"start":start,"stop":stop,"cycle":("loop","reverse","stop")[cycle] if cycle<3 else cycle,"events":self._events(keys),"stop_at":at+4})
    def _events(self,i):
        n=self.n
        if not 0<=i<len(n.blocks) or n.kinds[i]!="NiTextKeyExtraData":return []
        try:r=nif.R(n.blocks[i],4);return [(round(t,4),n.name(k)) for t,k in (r("fi") for _ in range(min(r.one("I"),1000)))]
        except struct.error:return []
RATES=(24,30,60,120,240)
def _rate(lines):
    """The fewest pictures in a second with which an editor keeps the bends of these curves, or None when even the most are too few."""
    for rate in RATES:
        if all(_kept(line,rate,turn) for turn,line in lines):return rate
def _kept(line,rate,turn):
    step,keys=line
    if step or len(keys)<3:return True
    size=max(max(v)-min(v) for v in zip(*(v for _,v in keys)));memo={}
    def shown(k):
        if k not in memo:memo[k]=value(line,k/rate,turn)
        return memo[k]
    for t,v in keys:
        k=math.floor(t*rate+1e-6);w=_between(shown(k),shown(k+1),min(1,max(0,t*rate-k)),turn)
        if (_angle(v,w)>.5 if turn else max(abs(a-b) for a,b in zip(v,w))>.005*size+1e-4):return False
    return True
def any_(n):return any(t["lines"] for m in _File(n).moves for t in m["tracks"].values())
def add(n,g,at):
    """Puts what moves into the .glb, where at says which node each part became, and says what there is."""
    f=getattr(n,"mover",_File)(n);out=[];d=g.d;taken=Counter()
    for m in f.moves:
        taken[m["name"]]+=1
        if taken[m["name"]]>1:m["name"]+=f" {taken[m['name']]}"
        rows=[(at[i],k,line) for i,t in m["tracks"].items() if i in at for k,line in t["lines"].items()]
        if rows:g.motion(m["name"],[(node,{"at":"translation","turn":"rotation","scale":"scale"}[k],step,[t for t,_ in keys],[v*3 if k=="scale" else v for _,v in keys]) for node,k,(step,keys) in rows])
        out.append({"name":m["name"],"nodes":len(m["tracks"]),"frames_each_second":(rate:=_rate([(k=="turn",line) for _,k,line in rows])) or RATES[-1],**({} if rate else {"faster_than_any_editor_shows":True}),**({k:round(m[k],4) if isinstance(m[k],float) else m[k] for k in ("start","stop","cycle","events") if m.get(k) not in (None,[])} if m["sequence"] is not None else {"stop":round(max((k[-1][0] for t in m["tracks"].values() for _,k in t["lines"].values()),default=0),4)})})
    return {**({"movements":out} if out else {}),**({"moves_but_not_read":dict(f.other)} if f.other else {})}
def _same(old,new,turn):
    """Whether the new curve goes the way of the old one at every moment that it names. An editor writes one value for each of its pictures, so between them it says nothing."""
    size=max(1,*(abs(x) for _,v in old[1] for x in v));near=(lambda a,b:_angle(a,b)<.1) if turn else (lambda a,b:max(abs(x-y) for x,y in zip(a,b))<2e-4+2e-5*size)
    at=lambda line,t,v:any(near(value(line,x,turn),v) for x in (t,t-2e-3,t+2e-3))
    if not all(at(old,t,v) for t,v in new[1]):return False
    # A wide gap in the new one that jumps over a bend of the old one is a change too, and so is an end that comes early.
    times=[t for t,_ in new[1]];last=old[1][-1]
    if len(old[1])>1 and not near(new[1][-1][1],last[1]) and last[0]>times[-1]+.05:return False
    for p,q in zip(times,times[1:]):
        if q-p>.1 and not all(near(value(new,t,turn),v) for t,v in old[1] if p<t<q):return False
    return True
def _thin(keys,turn):
    """Without the keys that lie on the way between their neighbours."""
    size=max(1,*(abs(x) for _,v in keys for x in v));near=(lambda a,b:_angle(a,b)<.02) if turn else (lambda a,b:max(abs(x-y) for x,y in zip(a,b))<5e-5+5e-6*size);out=[keys[0]];i=0
    while i<len(keys)-1:
        j=i+1
        while j+1<len(keys) and j-i<120 and all(near(value((False,[keys[i],keys[j+1]]),t,turn),v) for t,v in keys[i+1:j+1]):j+=1
        out.append(keys[j]);i=j
    if len(out)==2 and near(out[0][1],out[1][1]):out=out[:1]
    return out
def _up(n):
    """{part: the node that it hangs on}, for what the root of the model reaches. A template that only particles use hangs on nothing."""
    up={};todo=list(n.roots)
    while todo:
        i=todo.pop()
        for c in (n.part(i) or {}).get("children",()) if 0<=i<len(n.blocks) else ():
            if c not in up and c not in n.roots:up[c]=i;todo.append(c)
    return up
def _seen(x,old=None):
    """The turning of a node without the moments where its own scale is nothing: there an editor has no turning left to write, and gives none. None when nothing stays.
    With old, those moments get what the old curve has there."""
    step,keys=x["turn"];size=x.get("scale")
    if size is None:return x["turn"]
    out=[(t,v) if min(map(abs,value(size,t,False)))>1e-4 else (t,value(old,t,True)) if old else None for t,v in keys];out=[k for k in out if k];return (step,out) if out else None
def _list(k,line):step,keys=line;return struct.pack("<II",len(keys),5 if step else 1)+b"".join(struct.pack("<5f",a,v[3],*v[:3]) if k=="turn" else struct.pack(f"<{1+len(v)}f",a,*v) for a,v in keys)
def _plain(n,blocks,i,x):
    """The interpolator i, of smooth curves or of a pose, becomes one with lists of keys in a part of their own, behind all others. What did not change keeps its way."""
    t=next(iter(x.values()))[0];s=t["spans"];out=[];pose=list(struct.unpack_from("<8f",blocks[i],16 if t["smooth"] else 0))
    for j,k in enumerate(("turn","at","scale")):
        line=x[k][1] if k in x else t["lines"].get(k);still=k in t["pose"] and (k not in x or len(line[1])==1)
        if k in x and still:at,n_={"at":(0,3),"turn":(3,4),"scale":(7,1)}[k];v=line[1][0][1];pose[at:at+n_]=(v[3],*v[:3]) if k=="turn" else v
        out.append(struct.pack("<I",0) if line is None or still else blocks[t["data"]][s[j]:s[j+1]] if s and k not in x else _list(k,line if k in x else (line[0],_thin(line[1],k=="turn"))))
    n.kinds[i]="NiTransformInterpolator";blocks[i]=struct.pack("<8fi",*pose,len(blocks));n.kinds.append("NiTransformData");blocks.append(b"".join(out))
def back(n,blocks,new):
    """[what changed] of the movements of a .glb; blocks gets the new parts. A movement that the .glb does not have stays as it was."""
    f=getattr(n,"mover",_File)(n)
    if not f.moves:return []
    come=gltf.motions(new);said=[];todo={};stops={}
    if not come:return [{"movement":m["name"],"state":"not in the .glb, kept as it was"} for m in f.moves]
    add_names=Counter();parts={i:n.part(i) for m in f.moves for i in m["tracks"]};up=_up(n);names=getattr(n,"who",None) or nif.called(n);called=lambda i:names.get(i) or n.kinds[i]
    plain=gltf.plain;met=set()
    for m in f.moves:
        add_names[m["name"]]+=1
        if add_names[m["name"]]>1:m["name"]+=f" {add_names[m['name']]}"
        key=m["name"] if m["name"] in come else next((k for k in come if plain(k)==m["name"]),None);theirs=come.get(key);met.add(key)
        if theirs is None:said.append({"movement":m["name"],"state":"not in the .glb, kept as it was"});continue
        changed=[];no=[];stop=0;mine={called(i):t for i,t in m["tracks"].items()}
        for who,x in theirs.items():
            if "turn" in x["lines"]:
                x["raw"]=dict(x["lines"]);seen=_seen(x["lines"])
                if seen:x["lines"]["turn"]=seen
                else:del x["lines"]["turn"]
            t=mine.get(who) or mine.get(plain(who));new_=[k for k,(_,keys) in x["lines"].items() if (t is None or k not in t["lines"]) and any((_angle(v,keys[0][1])>.1 if k=="turn" else max(abs(a-b) for a,b in zip(v,keys[0][1]))>1e-3*max(1,*map(abs,v))) for _,v in keys)]
            if new_:no.append({"node":who,"why":"It has no list of keys for its "+" and ".join({"at":"place","turn":"turning","scale":"scale"}[k] for k in new_)+" in this movement, and none is added"})
        for i,t in m["tracks"].items():
            name=called(i);x=theirs.get(name) or next((v for k,v in theirs.items() if plain(k)==name),None)
            if x is None:continue
            parent=called(up[i]) if i in up else None
            for k,line in t["lines"].items():
                if k not in x["lines"]:continue
                turn=k=="turn";now=x["lines"][k]
                if k=="scale":
                    if any(max(v)-min(v)>1e-4*max(1,*map(abs,v)) for _,v in now[1]):no.append({"node":name,"why":"The scale differs by its direction. This format has one number for it"});continue
                    now=(now[0],[(a,v[:1]) for a,v in now[1]])
                if _same(line,_seen(x["raw"],line) if turn else now,turn):continue
                if parent is not None and x["parent"] is not None and plain(x["parent"])!=parent and x["parent"]!=parent:no.append({"node":name,"why":"It hangs on another node than before"});continue
                keys=now[1] if now[0] else _thin(now[1],turn)
                part=("new",t["part"]) if t["smooth"] or k in t["pose"] and len(keys)>1 else ("pose",t["part"]) if k in t["pose"] else ("data",t["data"]);had=todo.setdefault(part,{}).get(k)
                if had and had[1]!=(now[0],keys):raise ValueError(f"The movement of {name} is shared with another node or sequence, and now they differ")
                todo[part][k]=(t,(now[0],keys));stop=max(stop,keys[-1][0]);changed.append({"node":name,"what":{"at":"place","turn":"turning","scale":"scale"}[k],"keys":len(keys),"before":len(line[1])})
        r={"movement":m["name"],"state":"changed" if changed else "the same" if not no else "not possible"}
        if changed:
            r["changed"]=changed
            if m["sequence"] is not None and stop>m["stop"]+1e-3:stops[m["sequence"]]=(m["stop_at"],stop);r["stop"]=[round(m["stop"],4),round(stop,4)]
            if m["sequence"] is None:
                for i in m["tracks"]:
                    c=parts[i]["controller"];last=max(l[-1][0] for x in [m["tracks"][i]] for k,(_,l) in x["lines"].items())
                    if called(i) in {x["node"] for x in changed} and 0<=c<len(blocks) and n.kinds[c]=="NiTransformController":
                        end=max(v[1][-1][0] for v in (y[1] for part in (("data",m["tracks"][i]["data"]),("pose",m["tracks"][i]["part"]),("new",m["tracks"][i]["part"])) for y in todo.get(part,{}).values()))
                        if end>struct.unpack_from("<f",blocks[c],18)[0]+1e-3:blocks[c]=blocks[c][:18]+struct.pack("<f",end)+blocks[c][22:];r["stop"]=[round(last,4),round(end,4)]
        if no:r["not_possible"]=no
        said.append(r)
    said+=[{"movement":k,"state":"new, left out: only the movements that the model has are written"} for k in come if k not in met]
    # A part that becomes another one takes along what else changed in it.
    for what,i in [p for p in todo if p[0]=="new"]:
        for part in (("pose",i),("data",next(iter(todo["new",i].values()))[0]["data"])):
            mine={k:v for k,v in todo.get(part,{}).items() if v[0]["part"]==i}
            if mine:todo["new",i].update(mine);todo[part]={k:v for k,v in todo[part].items() if k not in mine}
    for (what,i),x in todo.items():
        b=blocks[i]
        if not x:continue
        if what=="new":_plain(n,blocks,i,x);continue
        if what=="pose":
            b=bytearray(b)
            for k,(_,(_s,keys)) in x.items():
                v=keys[0][1]
                if k=="at":struct.pack_into("<3f",b,0,*v)
                elif k=="turn":struct.pack_into("<4f",b,12,v[3],*v[:3])
                else:struct.pack_into("<f",b,28,v[0])
            blocks[i]=bytes(b);continue
        t=next(iter(x.values()))[0];s=t["spans"];blocks[i]=b"".join(_list(k,x[k][1]) if k in x else b[s[j]:s[j+1]] for j,k in enumerate(("turn","at","scale")))
    for i,(at,stop) in stops.items():blocks[i]=blocks[i][:at]+struct.pack("<f",stop)+blocks[i][at+4:]
    return said
