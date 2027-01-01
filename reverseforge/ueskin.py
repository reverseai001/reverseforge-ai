"""Which bones hold each vertex of a model of Unreal, read out of the asset itself and written again. 4.25 and later, where a vertex may have more than eight bones.

The layout is a fact of the format, as the public readers of it show; the code is ours. Each section of a model has a short list of the bones that it uses, and a vertex counts in that
list. So a vertex can go to another bone of its own section, and to no other: for one more the list would have to grow, and with it what the game prepares for the section."""
import json
import re
import struct
from . import gltf

_TAIL=re.compile(rb"(?s)(?=\xff\xff\0{16}\xff{4})");MOST=12;FOUR=4
def _sections(b,end,count):
    """[(first vertex, number of vertices, bones, where it stands how many bones a vertex has at most)] of the level whose lists begin at end, or None. They have no cloth, and together they hold every vertex once."""
    got=None;chain=[];u=lambda at:struct.unpack_from("<I",b,at)[0]
    for m in _TAIL.finditer(b,0,end):
        at=m.start()
        if at<24:continue
        n,most=struct.unpack_from("<II",b,at-8);most&=0x7FFFFFFF
        if not 0<n<=count or not 0<most<=MOST:continue
        have=next((k for k in range(1,min(4096,(at-20)//2)) if u(at-12-2*k)==k and u(at-16-2*k)==0 and u(at-20-2*k) in ({0,chain[-1][0]+chain[-1][1]} if chain else {0})),None)
        if have is None:continue
        row=(u(at-20-2*have),n,struct.unpack_from(f"<{have}H",b,at-8-2*have),at-4);chain=[row] if not row[0] else [*chain,row]
        if chain[-1][0]+n==count:got=chain
    return got
class Weights:
    """Of one level: rows is [[(bone, weight from 0 to 1)]] for each vertex."""
    def __init__(self,b,s):
        n=s.count;at=s.end+2;no="The weights of this model do not lie in a way that is known here"
        for flags in (2,1,0):
            head=struct.unpack_from(f"<{6+flags}I",b,at)
            loose,most,total,many=head[:4];more=head[4:4+flags];one,size=head[4+flags:]
            if loose<2 and 0<most<=MOST and many==n and one==1 and all(x<2 for x in more):
                wide=1+(more[0] if flags else 0);deep=1+(more[1] if flags>1 else 0)
                if size==total*(wide+deep) and (loose or total==most*n):break
        else:raise ValueError(no)
        self.data=at+4*(6+flags);self.wide=wide;self.top=65535 if deep==2 else 255;self.sections=_sections(b,s.start,n);end=self.data+size
        if self.sections is None or end+6>len(b):raise ValueError(no)
        if loose:
            a,c,d=struct.unpack_from("<3I",b,end+2)
            if (a,c,d)!=(n,4,n):raise ValueError(no)
            self.spots=[(self.data+(x>>8),x&255) for x in struct.unpack_from(f"<{n}I",b,end+14)]
        else:self.spots=[(self.data+most*(wide+deep)*i,most) for i in range(n)]
        self.part=[k for k,x in enumerate(self.sections) for _ in range(x[1])];self.rows=[]
        for i,(spot,k) in enumerate(self.spots):
            if spot+k*(wide+deep)>end:raise ValueError(no)
            own=self.sections[self.part[i]][2];row={};j=struct.unpack_from(f"<{k}{'H' if wide==2 else 'B'}",b,spot);w=struct.unpack_from(f"<{k}{'H' if deep==2 else 'B'}",b,spot+k*wide)
            for x,y in zip(j,w):
                if y:
                    if x>=len(own):raise ValueError(no)
                    row[own[x]]=row.get(own[x],0)+y
            if not row:raise ValueError(no)
            self.rows.append(row)
    def whole(self,held,k):
        """{bone: whole number} of weights, at most k of them, together as much as the format wants."""
        top=sorted(((w,b) for b,w in held.items() if w>0),key=lambda x:(-x[0],x[1]))[:k];all_=sum(w for w,_ in top)
        if not all_>0:raise ValueError("A vertex of the new model hangs on no bone")
        out={b:round(w/all_*self.top) for w,b in top};first=top[0][1];out[first]+=self.top-sum(out.values());return {b:w for b,w in out.items() if w>0}
    def put(self,b,i,new):
        """Writes the weights of one vertex into the bytearray b."""
        first,_,own,most=self.sections[self.part[i]];spot,k=self.spots[i];rows=sorted(new.items(),key=lambda x:(-x[1],x[0]));form="H" if self.wide==2 else "B";deep="H" if self.top==65535 else "B";j=[own.index(x) for x,_ in rows]+[0]*(k-len(rows));w=[y for _,y in rows]+[0]*(k-len(rows))
        struct.pack_into(f"<{k}{form}",b,spot,*j);struct.pack_into(f"<{k}{deep}",b,spot+k*self.wide,*w);now,=struct.unpack_from("<I",b,most)
        if now&0x7FFFFFFF<len(rows):struct.pack_into("<I",b,most,now&0x80000000|len(rows))
def bone(name):
    """The number of a bone that named() wrote behind its name, or None."""
    n=gltf.plain(name).rpartition("#")[2];return int(n) if "#" in name and n.isdigit() else None
def _four(was,new):
    """was without the bones that a .glb with room for four left out, or was itself. The ones left out may not be stronger than one that stayed."""
    kept={x:was[x] for x in new if x in was};out=[w for x,w in was.items() if x not in new]
    return kept if len(new)==FOUR<len(was) and len(kept)==FOUR and max(out)<=min(kept.values()) else was
def change(b,s,held,now):
    """How many vertices hang on their bones in another way than in the asset b; they are written into now. held: {name: weight} of each vertex, or None where nothing is known."""
    if not held or all(h is None for h in held):return 0
    w=Weights(b,s);n=0
    for i,h in enumerate(held):
        if h is None or s.first[i]!=i:continue
        new={}
        for name,x in h.items():
            j=bone(name)
            if j is None:raise ValueError(f"The bone {name} has no number of this model. Keep the names of the bones in the editor")
            new[j]=new.get(j,0)+x
        k=w.spots[i][1];want=w.whole(new,k);old=_four(w.rows[i],{x:y for x,y in new.items() if y>0});was=w.whole(old,k)
        if all(abs(want.get(x,0)-was.get(x,0))<=1+(old is not w.rows[i])+w.top//5000 for x in {*want,*was}):continue
        for v in s.twins[i]:
            lost=[x for x in want if x not in w.sections[w.part[v]][2]]
            if lost:raise ValueError(f"A vertex of the new model hangs on bone number {lost[0]}, which this part of the model does not use. In an asset of Unreal a vertex can only go to bones that its part uses already")
            w.put(now,v,w.whole(new,w.spots[v][1]))
        n+=1
    return n
def agree(glb,parts):
    """Whether a .glb of another reader holds the same weights as the asset: {vertices, as_here, farthest, more_than_four: how many of them hang on more bones than such a .glb holds, where the strongest four are compared}. The .glb is one that uemesh.number() and named() made."""
    from . import uemesh
    rows=[(round(n[0]),h) for o in gltf.read(glb) for n,h in zip(o["numbers"],o["held"])];end,s=uemesh.levels(parts)[0];w=Weights(parts[end],s);far=0.0;good=many=0
    for i,h in rows:
        new={bone(k):x for k,x in h.items()};best=1.0;many+=len(w.rows[s.first[i]])>FOUR
        for v in s.twins[s.first[i]]:was=_four(w.rows[v],{k:x for k,x in new.items() if x>0});all_=sum(was.values());best=min(best,max(abs(new.get(k,0)-was.get(k,0)/all_) for k in {*new,*was}))
        far=max(far,best);good+=best<=1.5/w.top+1e-4
    return {"vertices":len(rows),"as_here":good,"farthest":far,"more_than_four":many}
def named(glb,bones):
    """The .glb with the number of each bone behind its name, so that it is known again after an editor. bones: [{name}] in the order of Unreal."""
    from .uemesh import _doc
    d,data=_doc(glb);joints={j for k in d.get("skins",[]) for j in k["joints"]};order={x["name"]:i for i,x in enumerate(bones)}
    if not joints or any(d["nodes"][j].get("name") not in order for j in joints):return glb
    for j in joints:d["nodes"][j]["name"]+=f"#{order[d['nodes'][j]['name']]}"
    j=json.dumps(d,ensure_ascii=False,separators=(",",":")).encode();j+=b" "*(-len(j)%4);data+=bytes(-len(data)%4)
    return struct.pack("<4sII",b"glTF",2,28+len(j)+len(data))+struct.pack("<I4s",len(j),b"JSON")+j+struct.pack("<I4s",len(data),b"BIN\0")+bytes(data)
