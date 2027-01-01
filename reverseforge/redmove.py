"""Movements of REDengine 4 (.anims, an animAnimSet in a CR2W file) as .glb for an editor and back. One file holds many of them, all for the skeleton of one .rig.

A movement is five lists of keys in a buffer: turnings packed in 48 bits, plain keys (16 bytes), values that stay, and the same for numbers that move no bone (the face of a
person, for one). A key says its moment as a part of 65,535, its bone and what it moves. The resource tells how many keys each list has, so what was read can be held against the
size of the buffer, and nothing is guessed. Worked out from the movements that a public mod made for its own persons; no code of others is here. WolvenKit (GPL-3.0), a
program of its own, judges (scripts/pilot-redmove.py); that the packed turnings stand before the plain keys came from it, as no public movement seen here has both. The other form, animAnimationBufferSimd, is told and not read."""
import math
import struct
from . import cr2w,gltf,nifmove
from .cr2w import Node

ODD="This movement of REDengine is kept in a way that is not handled here";END=65535
KINDS=("at","turn","scale");SAYS={"at":"place","turn":"turning","scale":"scale"};MOST=4_000_000;ROOT="Z up"
# (name of the number of keys, the form of a key, whether its bone stands before its moment)
LISTS=(("numAnimKeys","<5H",False),("numAnimKeysRaw","<2H3f",False),("numConstAnimKeys","<2H3f",True),("numTrackKeys","<2Hf",False),("numConstTrackKeys","<2Hf",True));PACKED,RAW,STAYS=0,1,2
def _turn(v,minus):
    """The turning that three numbers stand for. The fourth one is one minus the sum of their squares; its sign is kept apart."""
    s=sum(x*x for x in v)
    if s>1.001:raise ValueError("This movement is damaged")
    k=math.sqrt(2-min(s,1));w=1-min(s,1);return (*(x*k for x in v),-w if minus else w)
def _three(q):
    """(three numbers, whether the fourth is below nothing) of a turning."""
    q=nifmove._one(q);w=abs(q[3]);k=1/math.sqrt(1+w);return [x*k for x in q[:3]],q[3]<0
class Clip:
    """lists: the keys as they stand there, each (moment, bone and kind, numbers...). lines(): {(bone, kind): (False, [(second, value)])}."""
    def __init__(self,f,entry,chunks):
        bad=ValueError(ODD);self.f=f;at=entry.get("animation");a=f.objects[at] if at is not None else None
        if a is None or a.kind!="class" or a.type!="animAnimation" or a.get("animBuffer") is None:raise bad
        self.about=a;self.name=str(a.get("name",default=""));self.seconds=a.get("duration",default=1.0);self.way=a.get("animationType",default="Normal");self.head=h=f.objects[a.get("animBuffer")];self.form=h.type;self.travels=a.get("motionExtraction") is not None;self.frames=h.get("numFrames",default=0);self.bones=h.get("numJoints",default=0);self.tracks=h.get("numTracks",default=0);self.lists=None
        if h.kind!="class":raise bad
        if h.type!="animAnimationBufferCompressed":return
        d=h.v.get("dataAddress");which=d.get("unkIndex") if d is not None else None;start=d.get("fsetInBytes") if d is not None else None  # a zero is written there: what is left out is no zero
        if which is None or start is None or which>=len(chunks) or chunks[which] is None or not(math.isfinite(self.seconds) and 0<=self.seconds<36000):raise bad
        self.where=chunks[which];self.start=start;self.size=d.get("zeInBytes",default=0);b=f.buffers[self.where][1];many=[h.get(n,default=0) for n,_,_ in LISTS];sizes=[struct.calcsize(form) for _,form,_ in LISTS]
        if b is None or self.start+self.size>len(b) or sum(n*s for n,s in zip(many,sizes))!=self.size or h.get("numExtraJoints",default=0) or h.get("numExtraTracks",default=0):raise bad
        self.lists=[];p=self.start
        for (name,form,first),n,size in zip(LISTS,many,sizes):
            rows=list(struct.iter_unpack(form,b[p:p+n*size]));p+=n*size;rows=[(x[1],x[0],*x[2:]) for x in rows] if first else rows;self.lists.append(rows);top=self.tracks if "Track" in name else self.bones
            if any((x[1] if "Track" in name else x[1]&0x1fff)>=top for x in rows) or "Track" not in name and any(x[1]>>13&3==3 for x in rows):raise ValueError("This movement is damaged")
    def value(self,i,x):
        if x[1]>>13&3==1:return _turn([v/END*2-1 for v in x[2:]] if i==PACKED else x[2:],x[1]>>15)
        if i==PACKED:raise ValueError(ODD)  # a place in 48 bits: no file with one was ever seen
        return x[2:]
    def lines(self):
        out={}
        for i in (RAW,PACKED,STAYS):
            for x in self.lists[i]:out.setdefault((x[1]&0x1fff,KINDS[x[1]>>13&3]),[]).append((x[0]/END*self.seconds,self.value(i,x),i))
        made={}
        for k,rows in out.items():
            rows.sort(key=lambda x:x[0]);keys=[(t,v) for j,(t,v,_) in enumerate(rows) if j+1==len(rows) or rows[j+1][0]>t];made[k]=(False,keys[:1] if all(i==STAYS for *_,i in rows) and len({v for _,v,_ in rows})==1 else keys)
        if any(not math.isfinite(x) for _,r in made.values() for _,v in r for x in v):raise ValueError("This movement is damaged")
        return made
    def put(self,new):
        """Other keys for some lines: {(bone, kind): [(second, value)]}. Every other key keeps its bytes."""
        plain=bool(self.head.get("hasRawRotations",default=False));twice=len({x[1]&0x7fff for x in self.lists[STAYS]})<len(self.lists[STAYS]);ids={bone|KINDS.index(k)<<13 for bone,k in new};fresh=[[],[],[]];old=self.lists
        for (bone,k),keys in new.items():
            code=bone|KINDS.index(k)<<13;rows=[]
            for t,v in keys:
                n=max(0,min(END,round(t/self.seconds*END))) if self.seconds else 0;three,minus=_three(v) if k=="turn" else (v,False)
                if not rows or n>rows[-1][0]:rows.append((n,code|minus<<15,*three))
            if len(rows)==1:fresh[STAYS]+=[(t,*rows[0][1:]) for t in ((0,END) if twice else (0,))];continue
            if rows[0][0]:rows.insert(0,(0,*rows[0][1:]))
            if rows[-1][0]<END:rows.append((END,*rows[-1][1:]))
            if k=="turn" and not plain:fresh[PACKED]+=[(t,c,*(max(0,min(END,round((x+1)/2*END))) for x in v)) for t,c,*v in rows]
            else:fresh[RAW]+=rows
            if k=="scale" and self.head.get("isScaleConstant",default=False):self.head.v["isScaleConstant"].v=False;self.head.v["isScaleConstant"].more=None
        ways=(lambda x:(x[1]&0x1fff,x[1]>>13&3,x[0]),lambda x:(x[1]&0x1fff,x[0],x[1]>>13&3));now=[]
        for rows,more in zip(old,fresh):
            keep=[x for x in rows if x[1]&0x7fff not in ids]
            # The new ones stand where the others of their bone would: in the order that the list has, or before the next bone when it has none.
            way=next((w for w in ways if all(w(a)<=w(b) for a,b in zip(rows,rows[1:]))),None)
            if way:keep=sorted(keep+more,key=way)
            else:
                for bone in sorted({x[1]&0x1fff for x in more}):
                    mine=sorted((x for x in more if x[1]&0x1fff==bone),key=ways[0]);at=next((i for i,x in enumerate(keep) if x[1]&0x1fff>bone),len(keep));keep[at:at]=mine
            now.append(keep)
        now+=old[3:]
        if sum(map(len,now))>MOST:raise ValueError("The new movement is too long")
        for (name,_,_),rows in zip(LISTS,now):
            if name in self.head.v:self.head.v[name].v=len(rows)
            elif rows:self.head.v[name]=Node("Uint32","number",len(rows))
        self.lists=now
    def bytes(self):return b"".join(struct.pack(form,*((x[1],x[0]) if first else x[:2]),*x[2:]) for (_,form,first),rows in zip(LISTS,self.lists) for x in rows)
def _guard(read):
    def safe(*a,**k):
        try:return read(*a,**k)
        except (TypeError,AttributeError,KeyError,IndexError,struct.error,OverflowError) as e:raise ValueError("This movement of REDengine is damaged, or kept in a way that is not known here") from e
    safe.__doc__=read.__doc__;return safe
class Set:
    """f: the resource with its buffers open; clips: its movements; rig: the path of its skeleton, or None; odd: {what is not read: how many}."""
    @_guard
    def __init__(self,b):
        self.f=f=cr2w.File(b).unpacked();root=f.objects[0] if f.objects else None
        if root is None or root.kind!="class" or root.type!="animAnimSet":raise ValueError("This resource of REDengine holds no movements")
        self.root=root;n=root.v.get("rig");self.rig=f.uses[n.v][0] if n is not None and n.kind=="file" and n.v is not None else None;chunks=root.v.get("animationDataChunks");chunks=[x.get("buffer") for x in chunks.v] if chunks is not None else [];self.clips=[];self.odd={};rows=root.v.get("animations")
        for x in rows.v if rows is not None else []:
            if x.v is None:continue
            try:c=Clip(f,f.objects[x.v],chunks)
            except ValueError as e:self.odd[str(e)]=self.odd.get(str(e),0)+1;continue
            if c.lists is None:k=f"kept as {c.form}";self.odd[k]=self.odd.get(k,0)+1
            else:self.clips.append(c)
        taken={}
        for c in self.clips:
            taken[c.name]=n=taken.get(c.name,0)+1;c.called=c.name if n==1 else f"{c.name} ({n})"
    def __bytes__(self):
        """The resource again. In a buffer whose movements got other lengths, all that lies behind moves along."""
        for where in {c.where for c in self.clips}:
            mine=sorted((c for c in self.clips if c.where==where),key=lambda c:c.start);b=self.f.buffers[where][1];out=bytearray();at=0
            if any(a.start+a.size>c.start for a,c in zip(mine,mine[1:])):raise ValueError(ODD)
            if all(c.bytes()==b[c.start:c.start+c.size] for c in mine):continue
            if self.odd:raise ValueError("This file also holds movements in a form that is not read here, and they could be lost")
            for c in mine:
                if c.size<=0:raise ValueError(ODD)
                new=c.bytes();out+=b[at:c.start];at=c.start+c.size;grown=bytes(-len(out)%4);out+=grown;c.start,c.size=len(out),len(new);out+=new
                for name,v in (("fsetInBytes",c.start),("zeInBytes",c.size)):
                    d=c.head.v["dataAddress"].v
                    if name in d:d[name].v=v
                    else:d[name]=Node("Uint32","number",v)
            out+=b[at:];self.f.buffers[where][1]=bytes(out);self.f.buffers[where][2]=len(out)
        return bytes(self.f)
@_guard
def skeleton(b):
    """[(name, number of the bone above or -1, {at, turn, scale})] of a .rig."""
    f=cr2w.File(b);root=f.objects[0] if f.objects else None;bad=ValueError("This is no skeleton of REDengine, or one that is not read here")
    if root is None or root.kind!="class" or root.type!="animRig" or root.v.get("boneNames") is None:raise bad
    names=[str(x.v) for x in root["boneNames"].v];n=len(names);rest=root.more or b""
    # Behind its properties a skeleton has the number of the bone above for each one, and its place, turning and scale in four numbers each.
    if not n or len(rest)<50*n:raise bad
    up=struct.unpack_from(f"<{n}h",rest);rows=[struct.unpack_from("<12f",rest,2*n+48*i) for i in range(n)]
    if any(not -1<=p<i for i,p in enumerate(up)) or any(not math.isfinite(v) for r in rows for v in r) or any(abs(sum(v*v for v in r[4:8])-1)>.01 for r in rows):raise bad
    return [(a or f"bone {i}",p,{"at":r[:3],"turn":nifmove._one(r[4:8]),"scale":r[8:11]}) for i,(a,p,r) in enumerate(zip(names,up,rows))]
def is_(b):
    """Whether a resource holds movements. Its buffers stay as they are kept, so this needs no ooz."""
    try:o=cr2w.File(b).objects
    except ValueError:return False
    return bool(o) and o[0].type=="animAnimSet"
def _node(x):return gltf.plain(x).rpartition("#")[2]
@_guard
def to_glb(b,rig=None,only=None):
    """(.glb, what is in it). rig: the content of the .rig. only: the names of the movements to take, or all of them."""
    s=Set(b);clips=[c for c in s.clips if only is None or c.called in only]
    if not clips:raise ValueError("This file holds no movement that is read here"+(": "+"; ".join(f"{n} {k}" for k,n in s.odd.items()) if s.odd else ""))
    bones=skeleton(rig) if rig is not None else None;most=max(c.bones for c in clips)
    if bones and len(bones)<most:raise ValueError(f"This skeleton has {len(bones)} bones, and the movement asks for {most}. It is the one of another character")
    g=gltf.Glb({"model":"redengine-movement"});n=g.d["nodes"];n.append({"name":ROOT,"rotation":[-math.sqrt(.5),0,0,math.sqrt(.5)],"children":[]});lines=[c.lines() for c in clips]
    for i in range(len(bones) if bones else most):
        name,up,r=bones[i] if bones else (f"bone {i}",-1,{k:(lines[0].get((i,k)) or (False,[(0,{"at":(0,0,0),"turn":(0,0,0,1),"scale":(1,1,1)}[k])]))[1][0][1] for k in KINDS})
        n.append({"name":f"{name}#{i}","translation":list(r["at"]),"rotation":list(r["turn"]),"scale":list(r["scale"])});n[up+1].setdefault("children",[]).append(i+1)
    g.d["skins"].append({"name":"Skeleton","joints":list(range(1,len(n)))});said=[]
    for c,l in zip(clips,lines):
        g.motion(c.called,[(bone+1,{"at":"translation","turn":"rotation","scale":"scale"}[k],False,*map(list,zip(*(nifmove._fine(keys) if k=="turn" else keys)))) for (bone,k),(_,keys) in sorted(l.items())])
        said.append({"name":c.called,"seconds":round(c.seconds,4),"frames":c.frames,"bones":c.bones,"bones_that_move":len({bone for (bone,_),(_,keys) in l.items() if len(keys)>1}),**({"numbers_of_its_own":c.tracks,"these":"They move no bone (a face, for one). They stay as they are and are not shown"} if c.tracks else {}),**({"travels":"The way that the character goes is kept apart from its bones. It stays as it is and is not shown"} if c.travels else {}),**({"note":"This movement is added to another one. In an editor it looks bent, because it holds only the difference"} if c.way!="Normal" else {})})
    return bytes(g),{"kind":"movements of REDengine","movements":said,"skeleton":s.rig,"has_skeleton":bool(bones),**({"not_read":s.odd} if s.odd else {}),**({} if bones else {"note":"Without the .rig the bones come side by side, with numbers for names"})}
@_guard
def from_glb(b,new):
    """(the resource, [what changed in each movement]) with the movements of a .glb that to_glb made and an editor changed. Only within the same time."""
    s=Set(b);come=gltf.motions(new);said=[];used=0
    if not come:raise ValueError("The .glb holds no animation. Export it with its animations")
    for c in s.clips:
        mine=[v for k,v in come.items() if c.called in (k,gltf.plain(k))]
        if len(mine)>1:raise ValueError(f"The movement {c.called} comes twice in the .glb")
        if not mine:said.append({"movement":c.called,"state":"not in the .glb, stays as it was"});continue
        used+=1;old=c.lines();put={};changed=[];seen=set()
        for name,x in mine[0].items():
            if "#" not in name or not _node(name).isdigit():continue
            bone=int(_node(name))
            if bone>=c.bones or bone in seen:raise ValueError("The .glb holds a bone twice, or one that this movement does not have")
            seen.add(bone)
            for k,now in x["lines"].items():
                was=old.get((bone,k));turn=k=="turn"
                if was and nifmove._same(was,now,turn):continue
                if now[1][-1][0]>c.seconds+.75*c.seconds/max(1,c.frames-1)+.05:raise ValueError("The new movement is longer. Only a change within the same time can go back")
                keys=nifmove._thin(now[1],turn) if len(now[1])>1 and not now[0] else now[1]
                if now[0]:  # it jumps, and a movement of this engine only slides: two moments side by side
                    keys=[p for (t,v),(u,_) in zip(now[1],now[1][1:]) for p in ((t,v),(max(t,u-2*c.seconds/END),v))]+now[1][-1:]
                if all(nifmove._angle(v,keys[0][1])<.005 if turn else max(abs(p-q) for p,q in zip(v,keys[0][1]))<1e-6 for _,v in keys):keys=keys[:1]
                put[bone,k]=keys;changed.append({"bone":bone,"what":SAYS[k],"keys":len(keys)})
        if not seen:raise ValueError(f"No bone of the movement {c.called} in the .glb has the name that it went out with")
        if put:c.put(put)
        said.append({"movement":c.called,"state":"changed" if put else "the same","bones":c.bones,**({"changed":changed[:200],"changed_lists":len(changed)} if put else {})})
    if not used:raise ValueError("The .glb holds no movement with the name of one of this file. Keep the names in the editor")
    if all("changed" not in x for x in said):return b,said
    made=bytes(s);again=Set(made)
    if [(c.name,c.seconds,c.bones,c.tracks,c.lists) for c in again.clips]!=[(c.name,c.seconds,c.bones,c.tracks,[[tuple(x) for x in r] for r in _kept(c)]) for c in s.clips]:raise ValueError("The new movement does not read back as it was written")
    return made,said
def _kept(c):
    """The lists as the file keeps them: a plain number has 32 bits there."""
    return [[(x[0],x[1],*struct.unpack(f"<{len(x)-2}f",struct.pack(f"<{len(x)-2}f",*x[2:]))) for x in r] if "f" in form else r for (_,form,_),r in zip(LISTS,c.lists)]
