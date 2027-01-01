"""A movement of Unity (AnimationClip) as .glb and back. Python only: UnityPy gives the fields of the object, and takes them back.

A built clip keeps its curves in a row: first the ones in a stream of cubic pieces, then the ones with a value for every picture, then the ones that never change. A list of
bindings says what each one moves: a number made of the path of the object below the one that plays the clip, and a place (1), a turning (2, or 4 in degrees) or a scale (3).
Whatever else a clip changes (colors, switches, numbers of scripts) is counted, and stays. The .glb holds the objects below the one that plays it, each where it stands at rest.

Only the curves that changed are written again, as straight pieces. All others keep every bit. The length of a clip stays."""
import math,struct,zlib
from collections import Counter
from . import gltf,nifmove

NAME="AnimationClip/";FIRST=-3.4028234663852886e+38;MOST_KEYS=2_000_000
KIND={1:"at",2:"turn",3:"scale",4:"turn"};WAY={"at":"translation","turn":"rotation","scale":"scale"};SAYS={"at":"place","turn":"turning","scale":"scale"}
mirror=lambda k,v:(-v[0],v[1],v[2]) if k=="at" else (v[0],-v[1],-v[2],v[3]) if k=="turn" else tuple(v)  # Unity counts x to the other side; done twice it is undone
single=lambda x:struct.unpack("<f",struct.pack("<f",x))[0]
def _turned(e):
    """Degrees around x, y and z as Unity turns them: z first, then x, then y."""
    x,y,z=(nifmove._about(i,math.radians(a)) for i,a in enumerate(e));return nifmove._mul(nifmove._mul(y,x),z)
def _degrees(q,near):
    """The three angles of a turning that lie nearest to the ones given."""
    x,y,z,w=nifmove._one(q);s=2*(w*x-y*z);flat=math.hypot(2*(x*z+w*y),1-2*(x*x+y*y));a=math.atan2(s,flat)
    if flat<1e-5:c=math.radians(near[2]);b=2*math.atan2(y,w)+(c if s>0 else -c);ways=[(a,b,c)]  # two of the axes lie on each other here: z stays, y takes it all
    else:b=math.atan2(2*(x*z+w*y),1-2*(x*x+y*y));c=math.atan2(2*(x*y+w*z),1-2*(x*x+z*z));ways=[(a,b,c),(math.pi-a,b+math.pi,c+math.pi)]
    full=[tuple(v+360*round((n-v)/360) for v,n in zip(map(math.degrees,p),near)) for p in ways];return min(full,key=lambda p:math.dist(p,near))
class Clip:
    """curves[i]: [(second, (a, b, c, d))] of a stream, or a list of values, or one value. moves: [(path, what, first curve, how many, whether in degrees)]"""
    def __init__(self,tree):
        try:self._read(tree)
        except (struct.error,KeyError,IndexError,TypeError,AttributeError,OverflowError) as e:raise ValueError("This movement is damaged, or of a version that is not read here") from e
    def _read(self,t):
        self.tree=t;self.muscle=m=t["m_MuscleClip"];c=m["m_Clip"];self.clip=c=c.get("data",c);s=c["m_StreamedClip"];self.dense=d=c["m_DenseClip"];self.still=c["m_ConstantClip"]["data"];self.streamed=s["curveCount"];self.start=m["m_StartTime"];self.stop=m["m_StopTime"];self.rate=t["m_SampleRate"]
        n=self.streamed;wide=d["m_CurveCount"]
        if not (math.isfinite(self.start) and math.isfinite(self.stop) and 0<=self.stop-self.start<36000 and 0<self.rate<=1000 and n>=0 and wide>=0 and d["m_FrameCount"]*wide==len(d["m_SampleArray"])):raise ValueError("This movement is damaged")
        words=s["data"];b=struct.pack(f"<{len(words)}I",*words);at=0;self.curves=[[] for _ in range(n)];self.times=[]
        while at<len(b):
            when,k=struct.unpack_from("<fI",b,at);at+=8;self.times.append(when)
            if at+20*k>len(b):raise ValueError("This movement is damaged")
            for i,*p in struct.iter_unpack("<I4f",b[at:at+20*k]):
                if i>=n or not all(map(math.isfinite,p)):raise ValueError("This movement is damaged")
                self.curves[i].append((when,tuple(p)))
            at+=20*k
        if any(q<=p for p,q in zip(self.times,self.times[1:])) or any(not x for x in self.curves):raise ValueError("This movement is damaged")
        a=d["m_SampleArray"];self.curves+=[a[i::wide] for i in range(wide)]+list(self.still);self.moves=[];self.others=Counter();self.human={};at=0
        for g in t["m_ClipBindingConstant"]["genericBindings"]:
            kind=g.get("typeID",g.get("classID"));what=KIND.get(g["attribute"]) if kind==4 else None;k=(4 if g["attribute"]==2 else 3) if what else 1
            if what and (g["attribute"]!=4 or g["customType"]==4):self.moves.append((g["path"],what,at,k,g["attribute"]==4))
            elif kind==95 and g["customType"]==8:self.human[g["attribute"]]=at;self.others["muscles of a human figure"]+=1
            else:self.others[{4:"turnings in another order",1:"switches",23:"materials",199:"materials",114:"scripts"}.get(kind,"other values")]+=1
            at+=k
        if at!=len(self.curves):raise ValueError("This movement holds more, or fewer, curves than it names")
    names={}  # {number of a path: name}, for the form that tells paths as text
    def intact(self):return self.words()==self.clip["m_StreamedClip"]["data"]
    def value(self,i,t,before=False):
        """The value of a curve at a moment; before: as it comes to that moment, where it jumps."""
        c=self.curves[i]
        if not isinstance(c,list):return c
        if i>=self.streamed:
            x=max(0.0,min(len(c)-1,(t-self.dense["m_BeginTime"])*self.dense["m_SampleRate"]));k=min(int(x),max(0,len(c)-2));return c[k]+(c[min(k+1,len(c)-1)]-c[k])*(x-k)
        lo,hi=0,len(c)
        while hi-lo>1:
            m=(lo+hi)//2
            if c[m][0]<t or c[m][0]==t and not before:lo=m
            else:hi=m
        p,(a,b,s,d)=c[lo];u=t-p if p>FIRST else 0.0;return ((a*u+b)*u+s)*u+d
    def _moments(self,i,n,degrees):
        """When a line needs a key: where a piece begins, and every picture within a piece that is not straight."""
        out={self.start,self.stop};step=1/self.rate;jumps=set()
        for c,j in ((self.curves[j],j) for j in range(i,i+n)):
            if not isinstance(c,list):continue
            if j>=self.streamed:out|={min(self.stop,self.start+k*step) for k in range(round((self.stop-self.start)/step)+1)};continue
            for (p,(a,b,s,_)),q in zip(c,[x[0] for x in c[1:]]+[self.stop]):
                p=max(p,self.start);q=min(q,self.stop)
                if self.start<=p<=self.stop:out.add(p)
                if q<=p:continue
                if a or b or degrees and s:k=max(1,round((q-p)/step));out|={p+(q-p)*e/k for e in range(1,k)}
                if abs(self.value(j,q,True)-self.value(j,q))>1e-4:jumps.add(q)
            if len(out)>MOST_KEYS:raise ValueError("This movement is too long")
        return sorted(out),jumps
    def line(self,move):
        """(False, [(second, value)]) as an editor takes it: a turning in four numbers, x to the other side."""
        _,what,i,n,degrees=move;when,jumps=self._moments(i,n,degrees);keys=[]
        at=lambda t:[self.value(j,t) for j in range(i,i+n)]
        shape=lambda v:mirror(what,nifmove._one(_turned(v) if degrees else v) if what=="turn" else v);last=None
        for t in when:
            if t in jumps and last is not None:
                s=max(last[0]+(t-last[0])/2,t-1e-3);v=at(s);keys+=self._between(last,(s,v),degrees,shape);keys.append((s,shape(v)));last=(s,v)
            v=at(t)
            if last is not None and t not in jumps:keys+=self._between(last,(t,v),degrees,shape)
            keys.append((t,shape(v)));last=(t,v)
        if all((nifmove._angle(v,keys[0][1])<1e-4 if what=="turn" else v==keys[0][1]) for _,v in keys):keys=keys[:1]
        return False,keys
    @staticmethod
    def _between(a,b,degrees,shape):
        """Further keys where angles go round more than an editor would follow from one key to the next."""
        k=math.ceil(max(abs(x-y) for x,y in zip(a[1],b[1]))/30) if degrees else 1
        if k>20_000:raise ValueError("This movement turns too often")
        return [(a[0]+(b[0]-a[0])*e/k,shape([x+(y-x)*e/k for x,y in zip(a[1],b[1])])) for e in range(1,k)]
    def put(self,new):
        """Takes {number of a curve: [(second, value)]} in straight pieces. Curves behind the stream go into it, with the ones between, because their order says what they move."""
        for i in range(self.streamed,max(new)+1):
            c=self.curves[i]
            if i in new:continue
            if isinstance(c,list):d=self.dense;new[i]=[(d["m_BeginTime"]+k/d["m_SampleRate"],v) for k,v in enumerate(c)]
            else:new[i]=[(self.start,c)]
        count=max(self.streamed,max(new)+1);old=self.streamed;d=self.dense;wide=d["m_CurveCount"];moved=min(wide,count-old)
        for i,keys in new.items():
            keys=[(single(t),single(v)) for t,v in keys];out=[(FIRST,(0.0,0.0,0.0,keys[0][1]))]
            for (p,a),(q,b) in zip(keys,keys[1:]):
                if q>p:out.append((p,(0.0,0.0,single((b-a)/(q-p)),a)))
            out.append((keys[-1][0],(0.0,0.0,0.0,keys[-1][1])));self.curves[i]=out
        if moved:
            a=d["m_SampleArray"];d["m_SampleArray"]=[v for k in range(d["m_FrameCount"]) for v in a[k*wide+moved:(k+1)*wide]];d["m_CurveCount"]=wide-moved
        self.still=self.still[max(0,count-old-wide):];self.clip["m_ConstantClip"]["data"]=self.still;self.streamed=count
        for i in new:self.muscle["m_ValueArrayDelta"][i]={"m_Start":self.value(i,self.start),"m_Stop":self.value(i,self.stop)}
        words=self.words();s=self.clip["m_StreamedClip"];self.tree["m_MuscleClipSize"]+=max(0,4*(len(words)-len(s["data"])));s["data"]=words;s["curveCount"]=count;return self.tree
    def words(self):
        """The stream again: for every moment the pieces that begin there, in the order of the curves, and an empty moment at the end."""
        rows={}
        for i,c in enumerate(self.curves[:self.streamed]):
            for t,p in c:rows.setdefault(t,[]).append(struct.pack("<I4f",i,*p))
        b=b"".join(struct.pack("<fI",t,len(rows[t]))+b"".join(rows[t]) for t in sorted(rows))+struct.pack("<fI",math.inf,0);return list(struct.unpack(f"<{len(b)//4}I",b))

def read(tree):
    """The clip of either form."""
    from . import unity_legacy
    return (unity_legacy.Clip if isinstance(tree,dict) and tree.get("m_Legacy") else Clip)(tree)

# ---- what it moves

def below(objects,clip=None):
    """{number of a path: (name, number of the path above it, place, turning, scale)} below the object that plays the clip. objects: {id: (kind, fields)} of one file."""
    parts={i:t for i,(k,t) in objects.items() if k in ("Transform","RectTransform")};name=lambda t:str(objects.get(t["m_GameObject"]["m_PathID"],("",{}))[1].get("m_Name",""));want={m[0] for m in clip.moves} if clip else set();best=({},-1)
    plays={t["m_GameObject"]["m_PathID"] for k,t in objects.values() if k in ("Animator","Animation")}
    for i,t in sorted(parts.items(),key=lambda x:(x[1]["m_GameObject"]["m_PathID"] not in plays,x[0])):
        if t["m_GameObject"]["m_PathID"] not in plays and t["m_Father"]["m_PathID"] in parts:continue
        out={};todo=[(i,"",None)];seen=set()
        while todo:
            j,path,up=todo.pop(0);x=parts[j];mark=zlib.crc32(path.encode("utf-8","surrogateescape"))
            if j in seen:continue
            seen.add(j)
            if mark not in out:v=lambda k,a:tuple(float(x[k][c]) for c in a);out[mark]=(name(x),up,mirror("at",v("m_LocalPosition","xyz")),mirror("turn",v("m_LocalRotation","xyzw")),v("m_LocalScale","xyz"))
            todo+=[(c["m_PathID"],(path+"/" if path else "")+name(parts[c["m_PathID"]]),mark) for c in x["m_Children"] if c["m_PathID"] in parts]
        if (hit:=len(want&out.keys()))>best[1]:best=(out,hit)
    return best[0] if best[1]>0 else {}
def _names(clip,parts):
    """{number of a path: a name that comes once}. An editor cuts long names and numbers the ones that come twice."""
    all_=[*parts,*(m for m in dict.fromkeys(x[0] for x in clip.moves) if m not in parts)];plain={m:parts[m][0] if m in parts else clip.names.get(m) or "object" for m in all_};many=Counter(v.casefold() for v in plain.values())
    return {m:v if v and many[v.casefold()]==1 and len(v.encode())<50 and "#" not in v and gltf.plain(v)==v else f"{v[:30]}#{m:08x}" for m,v in plain.items()}
def _of(pack,row):
    from . import unity
    o=pack.objects[row["path"]]
    if o.type.name!="AnimationClip":raise ValueError("This object is no movement")
    from . import unity_human
    return o,unity_human.of(pack,o,read(unity._safe(o.read_typetree)))
def _world(pack,o):
    out={}
    for x in pack.objects.values():
        if x.assets_file is o.assets_file and x.type.name in ("Transform","RectTransform","GameObject","Animator","Animation"):
            try:out[x.path_id]=(x.type.name,x.read_typetree())
            except Exception:continue
    return out
def stage(pack,o,c):"""What stands around a clip: the parts of its figure, or the objects of the bundle.""";return c.parts if hasattr(c,"parts") else below(_world(pack,o),c)
def facts(c):return {"kind":"movement of Unity",**({"form":"old (legacy)"} if c.tree.get("m_Legacy") else {"form":"human (muscles)","figure":c.figure.name,"muscles":sum(a>=42 for a in c.human)} if hasattr(c,"figure") else {}),"seconds":round(c.stop-c.start,4),"frames_each_second":c.rate,"objects":len({m[0] for m in c.moves}),"curves":len(c.curves),**({"also_changes":dict(c.others)} if c.others else {})}
def glb(c,name,parts):
    """(.glb, what is in it) of a clip and the objects that it moves."""
    if not c.moves:raise ValueError("This movement moves no object: it changes only "+(", ".join(c.others) or "nothing")+". That is not shown in an editor"+(", because the bundle holds no human figure (Avatar) to show them on" if getattr(c,"human",None) else ""))
    names=_names(c,parts);lines={m:c.line(m) for m in c.moves};g=gltf.Glb({"model":"unity-movement"});n=g.d["nodes"];n.append({"name":"Unity","children":[]});at={};lost=0
    for mark,(_,up,*rest) in parts.items():
        at[mark]=len(n);n[at.get(up,0)].setdefault("children",[]).append(len(n));n.append({"name":names[mark],**dict(zip(("translation","rotation","scale"),map(list,rest)))})
    for m,(_,keys) in lines.items():
        if m[0] not in at:at[m[0]]=len(n);lost+=1;n[0]["children"].append(len(n));n.append({"name":names[m[0]]})
        if m[0] not in parts:n[at[m[0]]][WAY[m[1]]]=list(keys[0][1])
    g.motion(name,[(at[m[0]],WAY[m[1]],False,[t for t,_ in keys],[v for _,v in keys]) for m,(_,keys) in lines.items()])
    return bytes(g),{**facts(c),"keys":sum(len(k) for _,k in lines.values()),**({"not_found_in_the_bundle":lost,"note":"The objects that it moves and that are not in this bundle come side by side, with a number for a name"} if lost else {})}
def _above(mark,parts):
    out=[]
    while mark in parts and parts[mark][1] is not None and len(out)<500:mark=parts[mark][1];out.append(mark)
    return out
def _jumps(c,m,old,keys):
    """An editor writes one value for each picture, and a jump between two of them becomes a way. Where the old curve jumped, the new one waits until that moment too."""
    _,what,i,n,degrees=m;turn=what=="turn";out=list(keys)
    for t in sorted(c._moments(i,n,degrees)[1]):
        s=t-1e-3;j=next((j for j,(x,_) in enumerate(out) if x>=s-1e-5),0)
        if not j or out[j][0]<t-1e-4 or out[j][0]-out[j-1][0]>2.5/c.rate:continue
        p,v=out[j-1];a,b=nifmove.value(old,p,turn),nifmove.value(old,s,turn);hold=nifmove._one(nifmove._mul(nifmove._mul(b,(-a[0],-a[1],-a[2],a[3])),v)) if turn else tuple(x+y-z for x,y,z in zip(v,b,a))
        if s>p:out.insert(j,(s,hold))
    return out
def back(c,parts,new):
    """(whether it changed, what changed). The fields of c are changed in place."""
    come=gltf.motions(new)
    if not come:raise ValueError("The .glb holds no animation. Export it with its animations")
    names=_names(c,parts);by={}
    # An editor may give each object a movement of its own. Then they belong together as long as none names an object twice.
    for one in come.values():
        for k,v in one.items():
            to=by.setdefault(gltf.plain(k) if gltf.plain(k) in names.values() else k,{})
            for w,line in v["lines"].items():
                if w in to:raise ValueError("The .glb holds several movements of the same object. Export only the one that belongs to this clip")
                to[w]=line
    if not any(names[m[0]] in by for m in c.moves):raise ValueError("No object of the .glb has the name of one that this clip moves")
    put={};asked={};changed=[];missing=set();sizes={m[0]:c.line(m) for m in c.moves if m[1]=="scale"}
    for m in c.moves:
        mark,what,i,n,degrees=m;now=by.get(names[mark],{}).get(what)
        if now is None:missing.add(names[mark]);continue
        old=c.line(m)
        # An object that is shrunk to nothing has no turning that an editor could give back, and below it nothing has a place.
        over=[sizes[q] for q in ([mark] if what=="turn" else [])+_above(mark,parts) if q in sizes]
        if over:now=(now[0],[(t,nifmove.value(old,t,what=="turn") if any(min(map(abs,nifmove.value(z,t,False)))<1e-5 for z in over) else v) for t,v in now[1]])
        if nifmove._same(old,now,what=="turn"):continue
        if now[1][-1][0]>c.stop+1.5/c.rate:raise ValueError("The new movement is longer. Only a change within the same time can go back")
        step,keys=now;keys=[(max(c.start,min(c.stop,t)),v) for t,v in keys];keys=[k for j,k in enumerate(keys) if not j or k[0]>keys[j-1][0]]
        if step:keys=[x for j,(t,v) in enumerate(keys) for x in ([(max(keys[j-1][0],t-1e-3),keys[j-1][1])] if j and t-keys[j-1][0]>1e-3 else [])+[(t,v)]]
        if what=="turn":keys=nifmove._fine(keys)
        keys=_jumps(c,m,old,keys);rows=[];last=None
        if i is None:asked[mark,what]=keys;changed.append({"object":names[mark],"what":SAYS[what],"keys":len(now[1])});continue
        for t,v in keys:
            v=mirror(what,v)
            if degrees:was=[c.value(j,t) for j in range(i,i+3)];v=was if nifmove._angle(_turned(was),v)<.02 else _degrees(v,was if last is None else last)
            elif what=="turn" and last is not None and sum(a*b for a,b in zip(v,last))<0:v=tuple(-x for x in v)
            rows.append((t,tuple(v)));last=v
        own=0
        for j in range(n):
            line=[(t,(v[j],)) for t,v in rows];size=max(1,*(abs(v) for _,(v,) in line))
            if what!="turn" and all(abs(v-c.value(i+j,t))<1e-4+1e-5*size for t,(v,) in line):continue  # an axis that nobody touched keeps its curve
            put[i+j]=[(t,v) for t,(v,) in nifmove._thin(line,False)];own+=1
        if own:changed.append({"object":names[mark],"what":SAYS[what],"keys":len(now[1])})
    more={}
    if asked:new,more=c.take(asked);put.update(new)
    said={"state":"changed" if put else "the same","objects":len({m[0] for m in c.moves}),**({"not_in_the_glb":len(missing)} if missing else {}),**({"changed":changed[:200],"changed_lists":len(changed)} if changed else {}),**more}
    if put:c.put(put)
    return bool(put),said
def to_glb(pack,row):o,c=_of(pack,row);return glb(c,row["path"][len(NAME):].rsplit(".",1)[0],stage(pack,o,c))
def from_glb(pack,row,new):
    """(the bytes of the object, what changed) with the movement of a .glb that to_glb made and an editor changed."""
    from . import unity
    o,c=_of(pack,row);raw=bytes(o.get_raw_data());kept=o.data
    try:
        unity._safe(lambda:o.save_typetree(c.tree))
        if bytes(o.data)!=raw or not c.intact():raise ValueError("This movement does not come back as it was, so it is not changed")
        changed,said=back(c,stage(pack,o,c),new)
        if not changed:return raw,said
        unity._safe(lambda:o.save_typetree(c.tree));return bytes(o.data),said
    finally:o.data=kept
