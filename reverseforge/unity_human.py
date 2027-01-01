"""Movements of Unity for a human figure ("Humanoid"). Such a clip names no bone. It says how far each muscle is stretched, as a share of its limit, and where the middle of the mass goes.

A figure (Avatar) says which bones it has, the axes of each and the limits. With one the muscles become turnings of bones that an editor shows, and what an editor turned becomes muscles again.
How muscles turn a bone is described by ShaderMotion (MIT, lox9973 and K. S. Ernest Lee). The place of the hips follows from the middle of the mass: where the mass of a bone lies is a guess (half
way to the next one), set right at the figure's own pose of rest. On a public figure it came out 3 mm from the place that its author gave, and the turnings exactly.

Not everything that an editor can do is a movement of muscles: an elbow bends one way, and a shoulder does not twist. The parts behind such a bone keep their turning, and the rest is counted."""
import math
from . import nifmove
from .nifmove import _mul,_one
from .unity_move import Clip,mirror

LIMBS="Hips LUpLeg RUpLeg LLoLeg RLoLeg LFoot RFoot Spine Chest UpperChest Neck Head LShoulder RShoulder LUpArm RUpArm LLoArm RLoArm LHand RHand LToe RToe LEye REye Jaw".split()
# The muscles of each bone around its axes x (twist), y and z; None where it has none.
MUSCLES={"Spine":(2,1,0),"Chest":(5,4,3),"UpperChest":(8,7,6),"Neck":(11,10,9),"Head":(14,13,12),"LEye":(None,16,15),"REye":(None,18,17),"Jaw":(None,20,19),"LUpLeg":(23,22,21),"LLoLeg":(25,None,24),"LFoot":(None,27,26),"LToe":(None,None,28),"RUpLeg":(31,30,29),"RLoLeg":(33,None,32),"RFoot":(None,35,34),"RToe":(None,None,36),
    "LShoulder":(None,38,37),"LUpArm":(41,40,39),"LLoArm":(43,None,42),"LHand":(None,45,44),"RShoulder":(None,47,46),"RUpArm":(50,49,48),"RLoArm":(52,None,51),"RHand":(None,54,53),**{f"{s}{f}{j}":(None,a+4*f+1 if j==0 else None,a+4*f+(0,2,3)[j]) for s,a in (("LFinger",55),("RFinger",75)) for f in range(5) for j in range(3)}}
TWIST={"UpArm":"m_ArmTwist","LoArm":"m_ForeArmTwist","UpLeg":"m_UpperLegTwist","LoLeg":"m_LegTwist"}  # the next bone takes a part of it
CHAINS=[tuple(s+b for b in c) for s in "LR" for c in (("Shoulder","UpArm","LoArm","Hand"),("UpLeg","LoLeg","Foot","Toe"))]
NEXT={"Hips":("Spine",),"Spine":("Chest","UpperChest","Neck","Head"),"Chest":("UpperChest","Neck","Head"),"UpperChest":("Neck","Head"),"Neck":("Head",),**{s+a:(s+b,) for s in "LR" for a,b in (("UpLeg","LoLeg"),("LoLeg","Foot"),("Foot","Toe"),("Shoulder","UpArm"),("UpArm","LoArm"),("LoArm","Hand"))}}
ROOT=tuple(range(7,14));GOALS=(("LFoot",14),("RFoot",21),("LHand",28),("RHand",35));FIRST_MUSCLE=42;SAME=(0.0,0.0,0.0,1.0)
V=lambda d:tuple(float(d[k]) for k in "xyz");Q=lambda d:_one(tuple(float(d[k]) for k in "xyzw"));inv=lambda q:(-q[0],-q[1],-q[2],q[3]);add=lambda a,b:tuple(x+y for x,y in zip(a,b));sub=lambda a,b:tuple(x-y for x,y in zip(a,b));by=lambda a,s:tuple(x*s for x in a)
cross=lambda a,b:(a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def turned(q,p):v=q[:3];t=by(cross(v,p),2);return add(add(p,by(t,q[3])),cross(v,t))
around=lambda a:(math.sin(a/2),0.0,0.0,math.cos(a/2))
def swung(x,y,z):a=math.hypot(y,z);s=math.sin(a/2)/a if a>1e-12 else .5;return _mul((0.0,y*s,z*s,math.cos(a/2)),around(x))
def angles(q):
    """(x, y, z) that swung makes this turning of."""
    x=2*math.atan2(q[0],q[3]);x-=2*math.pi*round(x/(2*math.pi));_,y,z,w=_mul(q,around(-x));y,z,w=(-y,-z,-w) if w<0 else (y,z,w);n=math.hypot(y,z);k=2*math.atan2(n,w)/n if n>1e-12 else 2.0;return x,y*k,z*k
def _frame(r,u,f):
    """The turning whose axes x, y and z these are."""
    m=[(r[i],u[i],f[i]) for i in range(3)];t=m[0][0]+m[1][1]+m[2][2]
    if t>0:s=2*math.sqrt(t+1);return _one(((m[2][1]-m[1][2])/s,(m[0][2]-m[2][0])/s,(m[1][0]-m[0][1])/s,s/4))
    i=max(range(3),key=lambda i:m[i][i]);j,k=(i+1)%3,(i+2)%3;s=2*math.sqrt(max(1e-12,1+m[i][i]-m[j][j]-m[k][k]));q=[0.0]*4;q[i]=s/4;q[j]=(m[j][i]+m[i][j])/s;q[k]=(m[k][i]+m[i][k])/s;q[3]=(m[k][j]-m[j][k])/s;return _one(q)
class Figure:
    def __init__(self,tree):
        try:self._read(tree)
        except (KeyError,IndexError,TypeError,AttributeError,ZeroDivisionError) as e:raise ValueError("This figure (Avatar) is damaged, or of a version that is not read here") from e
    def _read(self,tree):
        a=tree["m_Avatar"];of=lambda x:x.get("data",x);h=of(a["m_Human"]);k=of(h["m_Skeleton"]);self.name=str(tree.get("m_Name",""));self.ids=list(k["m_ID"]);self.up=[n["m_ParentId"] for n in k["m_Node"]];n=len(self.ids)
        if not any(i>=0 for i in h["m_HumanBoneIndex"]):raise ValueError("This figure is not a human one")
        rest=of(h["m_SkeletonPose"])["m_X"];self.at=[V(x["t"]) for x in rest];self.turn=[Q(x["q"]) for x in rest];self.size=[V(x["s"])[0] for x in rest]
        limbs=LIMBS if len(h["m_HumanBoneIndex"])>=25 else [b for b in LIMBS if b!="UpperChest"];w=dict(zip(limbs,h["m_HumanBoneIndex"]));self.mass=dict(zip(limbs,h["m_HumanBoneMass"]))
        for s,hand in (("LFinger","m_LeftHand"),("RFinger","m_RightHand")):w.update({f"{s}{i//3}{i%3}":v for i,v in enumerate(of(h[hand])["m_HandBoneIndex"])} if h.get(hand) else {})
        self.where=w={b:i for b,i in w.items() if i>=0}
        if len(rest)!=n or len(self.up)!=n or any(not -1<=u<i for i,u in enumerate(self.up)) or any(i>=n for i in w.values()) or not {"Hips","LUpLeg","RUpLeg","LUpArm","RUpArm"}<=w.keys():raise ValueError("This figure (Avatar) is damaged, or of a version that is not read here")
        self.axes={}
        for b,i in w.items():
            if b in MUSCLES and (x:=k["m_Node"][i]["m_AxesId"])>=0:x=k["m_AxesArray"][x];lim=x["m_Limit"];self.axes[b]=(Q(x["m_PreQ"]),Q(x["m_PostQ"]),V(x["m_Sgn"]),V(lim["m_Min"]),V(lim["m_Max"]))
        self.share={s+b:float(h[f]) for s in "LR" for b,f in TWIST.items()};self.child={a:b for c in CHAINS for a,b in zip(c,c[1:])}
        self.mid={b:self._between(w[b],w[self.child[b]]) for b in self.axes if self.child.get(b) in w}
        self.scale=float(h["m_Scale"]);x=h["m_RootX"];self.root_turn=Q(x["q"]);self.bones=[b for b in MUSCLES if b in self.axes];self.fix=(0.0,0.0,0.0)
        if self.scale<=0:raise ValueError("This figure (Avatar) is damaged, or of a version that is not read here")
        self.hips=w["Hips"];self.still=self.place(self.turn);P,_=self.still;self.fix=turned(inv(self.frame(P)),sub(V(x["t"]),self.centre(P)))
        names=dict((i,str(v)) for i,v in tree["m_TOS"]);s=of(a["m_AvatarSkeleton"]);p=of(a["m_DefaultPose"])["m_X"];ids=s["m_ID"]
        self.parts={m:(names.get(m,"").rsplit("/",1)[-1],ids[u] if (u:=q["m_ParentId"])>=0 else None,mirror("at",V(x["t"])),mirror("turn",Q(x["q"])),V(x["s"])) for m,q,x in zip(ids,s["m_Node"],p)}
    def _between(self,a,b):
        """The turning of what stands between two bones of a limb and is no bone of it."""
        q=SAME;b=self.up[b]
        while b not in (a,-1):q=_mul(self.turn[b],q);b=self.up[b]
        return q
    def place(self,loc):
        """(places, turnings) of every part in the space of the figure, with the hips at their place of rest."""
        P=[];W=[];Z=[]
        for i,u in enumerate(self.up):
            if u<0:P.append(self.at[i]);W.append(loc[i]);Z.append(self.size[i]);continue
            P.append(add(P[u],by(turned(W[u],self.at[i]),Z[u])));W.append(_mul(W[u],loc[i]));Z.append(Z[u]*self.size[i])
        self.sizes=Z;return P,W
    def centre(self,P):
        """The middle of the mass."""
        c=(0.0,0.0,0.0);all_=0
        for b,i in self.where.items():
            m=self.mass.get(b)
            if not m:continue
            p=P[i];n=next((self.where[x] for x in NEXT.get(b,()) if x in self.where),None);c=add(c,by(p if n is None else by(add(p,P[n]),.5),m));all_+=m
        return add(by(c,1/all_),turned(self.frame(P),self.fix))
    def frame(self,P):
        """Which way the body looks: up from the legs to the arms, and to the side from the left ones to the right ones."""
        g=lambda b:P[self.where[b]];one=lambda v:by(v,1/math.sqrt(sum(x*x for x in v)));up=one(sub(add(g("LUpArm"),g("RUpArm")),add(g("LUpLeg"),g("RUpLeg"))));f=one(cross(sub(add(g("RUpLeg"),g("RUpArm")),add(g("LUpLeg"),g("LUpArm"))),up));return _frame(cross(up,f),up,f)
    def _stretch(self,b,c,v):
        _,_,sign,lo,hi=self.axes[b];return v*(hi[c] if v>=0 else -lo[c])*sign[c]
    def _share(self,b,c,a):_,_,sign,lo,hi=self.axes[b];a*=sign[c];n=hi[c] if a>=0 else -lo[c];return a/n if n>1e-6 else 0.0
    def _passed(self,b,x):"""What the next bone takes of a twist, as a turning to be undone here.""";post=self.axes[b][1];return _mul(_mul(post,around(-x*(1-self.share[b]))),inv(post))
    def _over(self,b,q):m=self.mid.get(b,SAME);return _mul(_mul(inv(m),q),m)
    def pose(self,mus):
        """The turning of every part in the one above, of {number of a muscle: share of its limit}."""
        out=list(self.turn);given={}
        for b in self.bones:
            pre,post,*_=self.axes[b];x,y,z=(self._stretch(b,c,mus.get(m,0.0)) if m is not None else 0.0 for c,m in enumerate(MUSCLES[b]));out[self.where[b]]=_mul(_mul(pre,swung(x,y,z)),inv(post))
            if b in self.share and b in self.mid:given[b]=x
        for b,x in given.items():ex=self._passed(b,x);i,j=self.where[b],self.where[self.child[b]];out[i]=_mul(out[i],ex);out[j]=_mul(inv(self._over(b,ex)),out[j])
        return out
    def told(self,loc,mus,touched):
        """The muscles that come nearest to these turnings, for the limbs of the bones in touched. mus: the ones before."""
        out=dict(mus);done=set()
        for b in touched:
            if b in done or b not in self.axes:continue
            chain=next((c for c in CHAINS if b in c),(b,));chain=[x for x in chain if x in self.axes];done|={*chain};into=more=SAME
            for b in chain:
                pre,post,*_=self.axes[b];split=lambda q,pre=pre,post=post:angles(_mul(_mul(inv(pre),q),post));need=_mul(more,loc[self.where[b]]);x,y,z=split(_mul(into,need));m=MUSCLES[b];y=y if m[1] is not None else 0.0;z=z if m[2] is not None else 0.0;f=1.0;shares=b in self.share and b in self.mid
                def real(x):return _mul(inv(into),_mul(_mul(pre,swung(x,y,z)),inv(post)))
                if m[0] is None:x=0.0
                elif shares:
                    f=self.share[b] or 1.0;old=self._stretch(b,0,mus.get(m[0],0.0));x=(x+2*math.pi*round((old*f-x)/(2*math.pi)))/f;n=self.child[b]
                    if n in self.axes:
                        # The next bone cannot do everything: an elbow bends one way, a hand does not twist. What it lacks is a twist of this one.
                        p2,q2,*_=self.axes[n];c=1 if MUSCLES[n][1] is None else 0
                        def lacks(x):a=angles(_mul(_mul(inv(p2),_mul(self._over(b,self._passed(b,x)),_mul(self._over(b,_mul(inv(real(x*f)),need)),loc[self.where[n]]))),q2))[c];return a
                        x0=x;v=lacks(x)
                        if abs(v)>1e-7:
                            a,va=x,v;x+=.01;does=abs(lacks(x)-v)/.01
                            for _ in range(12):
                                v=lacks(x)
                                if abs(v)<1e-9 or abs(v-va)<1e-12:break
                                a,va,x=x,v,max(x0-1.6,min(x0+1.6,x-v*(x-a)/(v-va)))
                            if c:w=max(0.0,min(1.0,(does-.05)/.15));x=x0+(x-x0)*w*w*(3-2*w)  # an elbow that is nearly straight does not say where it would bend to
                            if abs(lacks(x))>abs(lacks(x0)):x=x0
                made=real(x*f);more=self._over(b,_mul(inv(made),need));into=self._over(b,self._passed(b,x)) if shares else SAME
                for c,(a,k) in enumerate(zip((x,y,z),m)):
                    if k is not None:out[k]=self._share(b,c,a)
        return out
    def stand(self,loc,root=None):
        """(places, turnings, middle, way) with the hips where the middle of the mass says. root: seven numbers."""
        P,W=self.place(loc);q=self.frame(P);c=self.centre(P)
        if root is None:return P,W,c,q
        r=by(root[:3],self.scale);d=_mul(_mul(_one(root[3:]),self.root_turn),inv(q));return [add(r,turned(d,sub(p,c))) for p in P],[_mul(d,w) for w in W],r,d
    def root(self,loc,at,turn):
        """The seven numbers for hips at this place, turned this way."""
        P,W=self.place(loc);q=self.frame(P);d=_mul(turn,inv(W[self.hips]));r=sub(at,turned(d,sub(P[self.hips],self.centre(P))));return (*by(r,1/self.scale),*_one(_mul(_mul(d,q),inv(self.root_turn))))
    def below(self,at,turn):"""A place and a turning of the hips as the part above them sees it.""";P,W=self.still;u=self.up[self.hips];return (at,turn) if u<0 else (by(turned(inv(W[u]),sub(at,P[u])),1/self.sizes[u]),_mul(inv(W[u]),turn))
    def above(self,at,turn):P,W=self.still;u=self.up[self.hips];return (at,turn) if u<0 else (add(P[u],by(turned(W[u],at),self.sizes[u])),_mul(W[u],turn))
class Human(Clip):
    """A clip of muscles with the face of any other: the bones of the figure are what it moves."""
    def __init__(self,clip,figure):
        self.__dict__.update(clip.__dict__);self.figure=f=figure;self.parts=f.parts;got=self.human.keys();self.rooted=set(ROOT)<=got;bones=[b for b in f.bones if any(m is not None and m+FIRST_MUSCLE in got for m in MUSCLES[b])]
        bones=[b for b in f.bones if b in bones or any(a in bones and a in f.share and MUSCLES[a][0]+FIRST_MUSCLE in got and f.child[a]==b for a in f.mid)];self.bone={f.ids[f.where[b]]:b for b in bones};hips=f.ids[f.hips];mine=[*([(hips,"at"),(hips,"turn")] if self.rooted else []),*((m,"turn") for m in self.bone)]
        twice=[m for m in self.moves if m[:2] in mine]
        if twice:self.others["bones that muscles move too"]+=len(twice)
        self.moves=[m for m in self.moves if m not in twice]+[(*m,None,0,False) for m in mine];self.others={k:v for k,v in self.others.items() if k!=HUMAN} if all(a in ROOT+tuple(x for _,g in GOALS for x in range(g,g+7)) or a>=FIRST_MUSCLE for a in got) else self.others;self.rows=None
    def _moments(self,i,n,degrees):
        if i is not None:return super()._moments(i,n,degrees)
        out=set();jumps=set()
        for j in self.human.values():a,b=super()._moments(j,1,True);out|={*a};jumps|=b
        return sorted(out),jumps
    def _numbers(self,t,before):return {a:self.value(j,t,before) for a,j in self.human.items()}
    def _pose(self,n):
        """(turnings, place and turning of the hips below what is above them, muscles)"""
        f=self.figure;mus={a-FIRST_MUSCLE:v for a,v in n.items() if a>=FIRST_MUSCLE};loc=f.pose(mus)
        if not self.rooted:return loc,None,mus
        P,W,*_=f.stand(loc,[n[a] for a in ROOT]);return loc,f.below(P[f.hips],W[f.hips]),mus
    def line(self,move):
        if move[2] is not None:return super().line(move)
        if self.rows is None:
            self.rows=[];when,jumps=self._moments(None,0,False)
            for t in when:
                if t in jumps and self.rows:s=max((self.rows[-1][0]+t)/2,t-1e-3);self.rows.append((s,*self._pose(self._numbers(s,True))[:2]))
                self.rows.append((t,*self._pose(self._numbers(t,False))[:2]))
        mark,what=move[:2];i=self.figure.where.get(self.bone.get(mark));keys=[(t,mirror(what,loc[i] if i is not None else hips[what=="turn"])) for t,loc,hips in self.rows]
        if all((nifmove._angle(v,keys[0][1])<1e-4 if what=="turn" else math.dist(v,keys[0][1])<1e-7) for _,v in keys):keys=keys[:1]
        return False,keys
    def take(self,asked):
        """({curve: [(second, value)]}, what could not be told) of {(number of a path, what): [(second, value)]}, values as an editor has them."""
        f=self.figure;when,jumps=self._moments(None,0,False);asked={k:(False,[(t,mirror(k[1],v)) for t,v in keys]) for k,keys in asked.items()};touched=[b for m,b in self.bone.items() if (m,"turn") in asked];times=sorted({*when,*(t for _,k in asked.values() for t,_ in k)});hips=f.ids[f.hips];rows=[];worst={};last=None
        for t in times:
            for s,before in ([(max(t-1e-3,(rows[-1][0]+t)/2),True)] if t in jumps and rows else [])+[(t,False)]:
                old=self._numbers(s,before);loc,at,mus=self._pose(old);want=list(loc);new=dict(old)
                for b in touched:want[f.where[b]]=nifmove.value(asked[f.ids[f.where[b]],"turn"],s,True)
                if touched:
                    told=f.told(want,mus,touched);new.update({m+FIRST_MUSCLE:v for m,v in told.items() if m+FIRST_MUSCLE in old})
                done=f.pose({a-FIRST_MUSCLE:v for a,v in new.items() if a>=FIRST_MUSCLE}) if touched else loc
                if touched:
                    a,b_=f.place(want)[1],f.place(done)[1]
                    for b in touched:i=f.where[b];worst[b]=max(worst.get(b,0),nifmove._angle(a[i],b_[i]))
                if self.rooted:
                    place=nifmove.value(asked[hips,"at"],s,False) if (hips,"at") in asked else at[0];turn=nifmove.value(asked[hips,"turn"],s,True) if (hips,"turn") in asked else at[1];r=f.root(done,*f.above(place,turn));near=last or [old[a] for a in ROOT[3:]];r=(*r[:3],*by(r[3:],math.hypot(*(old[a] for a in ROOT[3:])) or 1))  # between two keys a stored turning is a little short, and stays so
                    if sum(x*y for x,y in zip(r[3:],near))<0:r=(*r[:3],*by(r[3:],-1))
                    last=r[3:];was=[old[a] for a in ROOT];new.update(zip(ROOT,r));P,W,c,_=f.stand(loc,was);P2,W2,c2,_=f.stand(done,r);q,q2=_one(was[3:]),_one(r[3:])
                    # Where hands and feet want to be is told from the middle of the body, so it is told again. What lies between a bone and its aim (the sole) goes along with the bone.
                    for b,g in GOALS:
                        g=range(g,g+7)
                        if b not in f.where or not all(a in old for a in g):continue
                        i=f.where[b];v=[old[a] for a in g];hold=turned(inv(W[i]),sub(add(c,by(turned(q,v[:3]),f.scale)),P[i]));aim=by(turned(inv(q2),sub(add(P2[i],turned(W2[i],hold)),c2)),1/f.scale);way=_mul(_mul(inv(q2),W2[i]),_mul(_mul(inv(W[i]),q),v[3:]))
                        if sum(x*y for x,y in zip(way,v[3:]))<0:way=by(way,-1)
                        new.update(zip(g,(*aim,*way)))
                rows.append((s,old,new))
        put={j:nifmove._thin([(t,(n[a],)) for t,_,n in rows],False) for a,j in self.human.items() if any(abs(n[a]-o[a])>2e-5 for _,o,n in rows)};put={j:[(t,v) for t,(v,) in k] for j,k in put.items()};less={b:round(v,2) for b,v in worst.items() if v>.5}
        for k,g in (("X",ROOT),("FootX",None)):
            for end,i in (("Start",0),("Stop",-1)):
                for side,g in (((("m_"+end+"X"),ROOT),) if g else ((("m_LeftFoot"+end+"X"),range(14,21)),(("m_RightFoot"+end+"X"),range(21,28)))):
                    x=self.muscle.get(side)
                    if x and all(a in self.human for a in g) and max(abs(p-q) for p,q in zip((*V(x["t"]),*(x["q"][c] for c in "xyzw")),(rows[i][1][a] for a in g)))<1e-3:n=[rows[i][2][a] for a in g];x["t"].update(zip("xyz",n));x["q"].update(zip("xyzw",n[3:]))
        return put,{"muscles":sum(a>=FIRST_MUSCLE and j in put for a,j in self.human.items()),**({"no_muscle_does_this":less,"note":"Degrees that are left between what was asked and what the muscles of these bones can do"} if less else {})}
HUMAN="muscles of a human figure"
def figures(pack,o):
    """The human figures of a bundle, first the one that plays this clip."""
    near=[];here=[];far=[];want=set()
    for x in pack.objects.values():
        if x.type.name=="Animator" and x.assets_file is o.assets_file:
            try:
                t=x.read_typetree();c=t["m_Controller"];control=next((y for y in pack.objects.values() if y.assets_file is o.assets_file and y.path_id==c["m_PathID"]),None) if not c["m_FileID"] else None
                if control and any(p["m_PathID"]==o.path_id and not p["m_FileID"] for p in control.read_typetree().get("m_AnimationClips",())) and not t["m_Avatar"]["m_FileID"]:want.add(t["m_Avatar"]["m_PathID"])
            except Exception:continue
    for x in pack.objects.values():
        if x.type.name=="Avatar":(far if x.assets_file is not o.assets_file else near if x.path_id in want else here).append(x)
    for x in near+here+far:
        try:yield Figure(x.read_typetree())
        except Exception:continue
def of(pack,o,clip):
    """The clip on the bones of a figure, when it is one of muscles and the bundle has such a figure."""
    f=next(figures(pack,o),None) if getattr(clip,"human",None) else None;return Human(clip,f) if f else clip
