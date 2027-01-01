"""A movement of Unity in its old form ("Legacy", played by the component Animation). It names the objects that it moves by their path, and keeps every curve as keys with slopes.

Clip has the same face as unity_move.Clip: every curve becomes cubic pieces, so that what shows a movement and takes it back does not ask which form it has. Only the lists
whose movement changed are written again, all others keep every bit. Turnings that Unity packed ("compressed") become plain ones when they change: the packed form holds
four numbers in 32 bits, and is read as AssetStudio (MIT) reads it."""
import copy
import math
import zlib
from collections import Counter
from . import unity_move
from .unity_move import FIRST,MOST_KEYS,single

LISTS=(("m_RotationCurves","turn"),("m_EulerCurves","turn"),("m_PositionCurves","at"),("m_ScaleCurves","scale"));PACKED="m_CompressedRotationCurves"
mark=lambda path:zlib.crc32(path.encode("utf-8","surrogateescape"))
def _numbers(v):return [v] if isinstance(v,(int,float)) else [v[k] for k in "xyzw" if k in v]
def _like(was,now):return now[0] if isinstance(was,(int,float)) else dict(zip((k for k in "xyzw" if k in was),now))
def _bits(data,size,count):
    x=int.from_bytes(bytes(data),"little")
    if count<0 or count>MOST_KEYS or count*size>8*len(bytes(data)):raise ValueError("damaged")
    return [x>>i*size&(1<<size)-1 for i in range(count)]
def quaternions(v):
    """Turnings of 32 bits: which of the four numbers is left out, its sign, and the other three in 10, 10 and 9 bits."""
    out=[]
    for x in _bits(v["m_Data"],32,v["m_NumItems"]):
        gone=x&3;less=x>>2&1;x>>=3;q=[0.0]*4;rest=1.0
        for j in range(4):
            if j==gone:continue
            k=9 if (gone+1)%4==j else 10;top=(1<<k)-1;q[j]=(x&top)/(top/2)-1;x>>=k;rest-=q[j]**2
        q[gone]=math.copysign(math.sqrt(max(0.0,rest)),-1 if less else 1);out.append(tuple(q))
    return out
def unpacked(c):
    """A packed curve as [(second, turning, slope before, slope behind)]."""
    t=c["m_Times"];n=t["m_NumItems"];s=c["m_Slopes"];q=quaternions(c["m_Values"]);when=[];at=0
    for step in _bits(t["m_Data"],t["m_BitSize"],n) if t["m_BitSize"] else [0]*n:at+=step;when.append(at/100)
    k=s["m_BitSize"];top=(1<<k)-1 or 1;slopes=[x/top*s["m_Range"]+s["m_Start"] for x in (_bits(s["m_Data"],k,s["m_NumItems"]) if k else [0]*s["m_NumItems"])]
    if len(q)!=n or len(slopes) not in (4*n,8*n) or not n:raise ValueError("damaged")
    row=lambda i:tuple(slopes[4*i:4*i+4]);return [(when[i],q[i],row(i),row(i if len(slopes)==4*n else n+i)) for i in range(n)]
def pieces(keys,step):
    """One number of a curve, [(second, value, slope before, slope behind, weight before, weight behind)], as [(second, (a, b, c, d))]. A weight is None where the key has none."""
    out=[(FIRST,(0.0,0.0,0.0,keys[0][1]))]
    for (p,a,_,s,_,w),(q,b,e,_,v,_) in zip(keys,keys[1:]):
        d=q-p
        if not (math.isfinite(s) and math.isfinite(e)):out.append((p,(0.0,0.0,0.0,a)));continue  # an endless slope: it waits, and jumps
        if w is None and v is None:out.append((p,_cubic(d,a,b,s,e)));continue
        # Keys with weights: a curve of Bézier, whose second and third point lie where the weights say. It is cut into pictures.
        w=1/3 if w is None else w;v=1/3 if v is None else v;y=(a,a+s*w*d,b-e*v*d,b);n=max(1,round(d/step))
        def at(x):
            lo,hi=0.0,1.0
            for _ in range(50):
                u=(lo+hi)/2;g=3*(1-u)**2*u*w+3*(1-u)*u*u*(1-v)+u**3
                if g<x:lo=u
                else:hi=u
            u=(lo+hi)/2;return (1-u)**3*y[0]+3*(1-u)**2*u*y[1]+3*(1-u)*u*u*y[2]+u**3*y[3]
        row=[at(i/n) for i in range(n+1)]
        for i in range(n):out.append((p+d*i/n,(0.0,0.0,(row[i+1]-row[i])*n/d,row[i])))
        if len(out)>MOST_KEYS:raise ValueError("This movement is too long")
    return [*out,(keys[-1][0],(0.0,0.0,0.0,keys[-1][1]))]
def _cubic(d,a,b,s,e):r=(b-a)/d;return ((s+e-2*r)/d/d,(3*r-2*s-e)/d,s,a)
class Clip(unity_move.Clip):
    def _read(self,t):
        self.tree=t;self.rate=t["m_SampleRate"];self.curves=[];self.moves=[];self.others=Counter();self.names={};self.homes=[];ends=[];seen=set()
        if not 0<self.rate<=1000:raise ValueError("This movement is damaged")
        rows=[(k,what,i,c) for k,what in LISTS for i,c in enumerate(t.get(k) or ())]+[(PACKED,"turn",i,c) for i,c in enumerate(t.get(PACKED) or ())]
        for k,what,i,c in rows:
            path=c["m_Path"] if k==PACKED else c["path"];n=3 if k=="m_EulerCurves" or what!="turn" else 4
            if k==PACKED:keys=[(a,q,s,e,0,None,None) for a,q,s,e in unpacked(c)]
            else:
                w=lambda x,name:_numbers(x[name]) if name in x else None
                keys=[(x["time"],_numbers(x["value"]),_numbers(x["inSlope"]),_numbers(x["outSlope"]),x.get("weightedMode",0),w(x,"inWeight"),w(x,"outWeight")) for x in c["curve"]["m_Curve"]]
            if not keys:continue
            if any(q[0]<p[0] for p,q in zip(keys,keys[1:])) or any(len(x[1])!=n or not all(map(math.isfinite,(x[0],*x[1]))) for x in keys):raise ValueError("This movement is damaged")
            keys=[x for x,y in zip(keys,keys[1:]) if y[0]>x[0]]+keys[-1:];ends+=[keys[0][0],keys[-1][0]]
            if (path,what) in seen or k=="m_EulerCurves" and c["curve"].get("m_RotationOrder",4)!=4:self.others["turnings in another order" if what=="turn" else "other values"]+=1;continue
            seen.add((path,what));m=mark(path);self.names[m]=path.rsplit("/",1)[-1];self.moves.append((m,what,len(self.curves),n,k=="m_EulerCurves"));self.homes.append((k,i))
            for j in range(n):self.curves.append(pieces([(x[0],x[1][j],x[2][j],x[3][j],x[5][j] if x[4]&1 and x[5] else None,x[6][j] if x[4]&2 and x[6] else None) for x in keys],1/self.rate))
        for c in t.get("m_FloatCurves") or ():
            self.others[{1:"switches",23:"materials",137:"materials",114:"scripts"}.get(c.get("classID"),"other values")]+=1;k=c["curve"]["m_Curve"];ends+=[k[0]["time"],k[-1]["time"]] if k else []
        for c in t.get("m_PPtrCurves") or ():self.others["pictures"]+=1
        self.streamed=len(self.curves);self.start=min(ends,default=0.0);self.stop=max(ends,default=0.0)
        if not 0<=self.stop-self.start<36000:raise ValueError("This movement is damaged")
    def intact(self):return True  # nothing is made anew of what nobody changed
    def _slope(self,i,t,before):
        c=self.curves[i];k=max(j for j,(p,_) in enumerate(c) if p<t or p==t and not before);p,(a,b,s,_)=c[k];u=t-p if p>FIRST else 0.0;return (3*a*u+2*b)*u+s
    def put(self,new):
        gone=set()
        for (m,what,i,n,degrees),(k,row) in zip(self.moves,self.homes):
            mine={j-i:new[j] for j in range(i,i+n) if j in new}
            if not mine:continue
            when={single(t) for keys in mine.values() for t,_ in keys}|{p for j in range(n) if j not in mine for p,_ in self.curves[i+j] if p>FIRST};when=sorted(when)
            for j,keys in mine.items():
                line=[(FIRST,(0.0,0.0,0.0,keys[0][1]))]
                for (p,a),(q,b) in zip(keys,keys[1:]):
                    if single(q)>single(p):line.append((single(p),(0.0,0.0,(b-a)/(single(q)-single(p)),a)))
                self.curves[i+j]=[*line,(single(keys[-1][0]),(0.0,0.0,0.0,keys[-1][1]))]
            keys=[]
            for t in when:
                v=[self.value(i+j,t) for j in range(n)];into=[0.0]*n;out=[0.0]*n
                for j in range(n):
                    if t>when[0]:into[j]=self._slope(i+j,t,True)
                    if t<when[-1]:out[j]=self._slope(i+j,t,False)
                if keys:
                    # Where an old curve jumps, the key before it gets an endless slope, which is how this form says so.
                    for j in range(n):
                        if abs(self.value(i+j,t,True)-v[j])>1e-4:keys[-1][3][j]=into[j]=math.inf
                keys.append([t,v,into,out])
            if k==PACKED:
                old=self.tree[PACKED][row];gone.add(row);like={"x":0.0,"y":0.0,"z":0.0,"w":0.0};some=next((c["curve"]["m_Curve"][0] for name,_ in LISTS[:1] for c in self.tree[name] if c["curve"]["m_Curve"]),None)
                one=copy.deepcopy(some) if some else {"time":0.0,"value":like,"inSlope":like,"outSlope":like,"weightedMode":0,"inWeight":{c:1/3 for c in "xyzw"},"outWeight":{c:1/3 for c in "xyzw"}}
                home={"curve":{"m_Curve":[one],"m_PreInfinity":old["m_PreInfinity"],"m_PostInfinity":old["m_PostInfinity"],"m_RotationOrder":4},"path":old["m_Path"]};self.tree["m_RotationCurves"].append(home)
            else:home=self.tree[k][row];one=home["curve"]["m_Curve"][0]
            rows=[]
            for t,v,into,out in keys:
                x=copy.deepcopy(one);x.update(time=t,value=_like(one["value"],[single(a) for a in v]),inSlope=_like(one["inSlope"],[single(a) for a in into]),outSlope=_like(one["outSlope"],[single(a) for a in out]))
                if "weightedMode" in x:x["weightedMode"]=0
                rows.append(x)
            home["curve"]["m_Curve"]=rows
        if gone:self.tree[PACKED]=[c for i,c in enumerate(self.tree[PACKED]) if i not in gone]
        return self.tree
