"""The skin of a shape of Skyrim (2011 and Special Edition) and of Fallout 4 for other vertices and faces: which bone holds which vertex, in the three places that keep it.

NiSkinData has the vertices of each bone, with a ball around them; NiSkinPartition parts the faces, each part with a table of its own bones and vertices; a BSDismemberSkinInstance says
what piece of the body each part is, so that a helmet can hide the hair. An editor knows the weights, but not the parts. So every new face goes to the part of the old face that lies nearest.

Fallout 4 keeps the weights with the vertices alone. Its parts are segments, which the faces follow in order, and a segment may be cut into smaller ones."""
import math
import struct

BONES={83:60,100:80}  # as many as one part may use
def read(n,i):
    """The parts of a NiSkinPartition: bones, faces with the numbers of the whole mesh, and the two bytes behind them. None when it does not end where it should."""
    from .nif import R
    r=R(n.blocks[i]);out=[]
    try:
        count=r.one("I");front=None
        if n.stream==100:size,step,desc=r("IIQ");r.raw(size);front=step,desc
        for _ in range(count):
            nv,nt,nb,ns,nw=r("5H");p={"bones":r.many("H",nb)};own=r.many("H",nv) if r.one("B") else list(range(nv))
            if r.one("B"):r.raw(4*nv*nw)
            long=r.many("H",ns);faces=[]
            if r.one("B"):
                if ns:
                    for k in long:x=r.many("H",k);faces+=[(x[j],x[j+1],x[j+2]) if j%2==0 else (x[j+1],x[j],x[j+2]) for j in range(k-2)]
                else:faces=[r("3H") for _ in range(nt)]
            p["faces"]=[tuple(own[v] for v in f) for f in faces if len(set(f))==3]
            if r.one("B"):r.raw(nv*nw)
            p["more"]=r.raw(2)
            if n.stream==100:p["desc"]=r.one("Q");p["faces"]=[r("3H") for _ in range(nt)]
            out.append(p)
        return (front,out) if r.at==len(r.b) else None
    except (struct.error,IndexError,ValueError):return None
def weights(s,m,names):
    """[[(number of the bone, weight)]] of the new vertices, four at most and together 1."""
    where={names[b]:j for j,b in reversed(list(enumerate(s.skin["bones"]))) if b in names};held=m.get("held") or []
    if len(held)!=len(m["at"]):raise ValueError(f"The new shape {s.name} has other vertices, and no weights for its bones. Export it together with its skeleton")
    out=[];strange=set();bare=0
    for x in held:
        row={}
        for name,w in x.items():
            if w<1e-4 or name=="neutral_bone" and name not in where:continue  # an editor makes one for vertices without weights, and some models were written with it
            j=where.get(name)
            if j is None:strange.add(name);continue
            row[j]=row.get(j,0)+w
        best=sorted(row.items(),key=lambda q:(-q[1],q[0]))[:4];total=sum(w for _,w in best);bare+=total<=0;out.append([(j,w/total) for j,w in best] if total>0 else [])
    if strange:raise ValueError(f"The shape {s.name} hangs on bones now that it did not have: {', '.join(sorted(strange)[:5])}. A new bone is not written here; give those vertices to the bones of the old shape")
    if bare:raise ValueError(f"{bare} vertices of the shape {s.name} hang on no bone. Give them a weight in the editor, or the game would leave them behind")
    return out
def moved(n,s,m,names):
    """How many of the same vertices hang otherwise on the bones now. What no vertex of the .glb speaks of gets its old weights. An editor computes, so less than two parts of a hundred are no change."""
    if not (m.get("held") and s.bones and s.weights):return 0
    bones=[names.get(b,"") for b in s.skin["bones"]];count=0
    for i,(w,j) in enumerate(zip(s.weights,s.joints)):
        total=sum(w);was={}
        if not math.isfinite(total):continue
        if total<=1e-3:w=(1.0,);total=1.0  # on no bone: a .glb shows it on the first one
        for x,y in zip(w,j):
            if y<len(bones):was[bones[y]]=was.get(bones[y],0)+x/total
        new=m["held"][i]
        if new is None:m["held"][i]=was;continue
        count+=any(abs(new.get(k,0)-was.get(k,0))>.02 for k in new.keys()|was.keys())
    return count
def painted(s,m,names):
    """{vertex: [(number of the bone, weight)]} of the same vertices that hang otherwise on the bones now."""
    if not (s.skin and m.get("held")):return {}
    was=s.weights,s.joints;todo=[]
    try:
        for i in range(len(was[0])):
            s.weights,s.joints=[was[0][i]],[was[1][i]]
            if moved(None,s,{"held":[m["held"][i]]},names):todo.append(i)
    finally:s.weights,s.joints=was
    return dict(zip(todo,weights(s,{"at":todo,"held":[m["held"][i] for i in todo]},names))) if todo else {}
def _near(p,a,b,c):
    """The distance from a point to a triangle, squared."""
    sub=lambda x,y:(x[0]-y[0],x[1]-y[1],x[2]-y[2]);dot=lambda x,y:x[0]*y[0]+x[1]*y[1]+x[2]*y[2]
    u,v,w=sub(b,a),sub(c,a),sub(p,a);d1,d2=dot(u,w),dot(v,w);uu,uv,vv=dot(u,u),dot(u,v),dot(v,v);k=uu*vv-uv*uv
    if k>1e-18:
        s,t=(vv*d1-uv*d2)/k,(uu*d2-uv*d1)/k
        if s>=0 and t>=0 and s+t<=1:q=(w[0]-s*u[0]-t*v[0],w[1]-s*u[1]-t*v[1],w[2]-s*u[2]-t*v[2]);return dot(q,q)
    def line(x,y):e=sub(y,x);f=sub(p,x);l=dot(e,e);t=max(0,min(1,dot(e,f)/l)) if l else 0;q=(f[0]-t*e[0],f[1]-t*e[1],f[2]-t*e[2]);return dot(q,q)
    return min(line(a,b),line(b,c),line(c,a))
def _way(a,b,c):
    u=[y-x for x,y in zip(a,b)];v=[y-x for x,y in zip(a,c)];return (u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
def nearest(at,parts,new,faces):
    """For each new face the number of the part whose old face lies nearest to its middle. Of two that lie equally near, the one that looks the same way."""
    if len(parts)==1:return [0]*len(faces)
    old=[(k,[at[i] for i in f]) for k,p in enumerate(parts) for f in p["faces"]];box=lambda f:([min(p[i] for p in f) for i in range(3)],[max(p[i] for p in f) for i in range(3)])
    sizes=sorted(max(h-l for l,h in zip(*box(f))) for _,f in old);cell=max(sizes[len(sizes)//2]*1.5,max(sizes)/20,1e-6);table={};no=lambda v:math.floor(v/cell)
    for x in old:
        lo,hi=box(x[1])
        for a in range(no(lo[0]),no(hi[0])+1):
            for b in range(no(lo[1]),no(hi[1])+1):
                for c in range(no(lo[2]),no(hi[2])+1):table.setdefault((a,b,c),[]).append(x)
    def best(p,way,some):
        def key(x):w=_way(*x[1]);return (round(_near(p,*x[1])/(cell*cell),6),-sum(a*b for a,b in zip(w,way)))
        return min(((*key(x),x[0]) for x in some),default=None)
    out=[]
    for f in faces:
        q=[new[i] for i in f];p=[sum(v[i] for v in q)/3 for i in range(3)];way=_way(*q);c=[no(v) for v in p];found=None
        for ring in range(4):
            some=[x for a in range(-ring,ring+1) for b in range(-ring,ring+1) for d in range(-ring,ring+1) if max(abs(a),abs(b),abs(d))==ring for x in table.get((c[0]+a,c[1]+b,c[2]+d),())];one=best(p,way,some)
            if one and (found is None or one<found):found=one
            if found and found[0]<=ring*ring:break  # nothing in a wider ring can lie nearer
        out.append((found or best(p,way,old))[2])
    return out
def parts(n,s,m,held,blocks):
    """(the faces in the order of their parts, what to say, a writer of the partition that takes the bytes of the vertices). It writes the piece of the body at once."""
    i=s.skin["partition"];said={}
    if i<0 and n.stream<100:return m["faces"],said,lambda data:None
    was=read(n,i)
    if not was or not was[1] or any(v>=len(s.at) for p in was[1] for f in p["faces"] for v in f):raise ValueError(f"The parts of the skin of {s.name} are not read here")
    front,old=was;here=nearest(s.at,[p if p["faces"] else {"faces":[]} for p in old],m["at"],m["faces"]);groups=[[] for _ in old]
    for f,k in zip(m["faces"],here):groups[k].append(f)
    keep=[k for k,g in enumerate(groups) if g];body=s.skin.get("body")
    if len(keep)<len(old):
        if body is not None:
            if len(body)!=len(old):raise ValueError(f"The parts of the skin of {s.name} are not read here")
            x=[list(body[k]) for k in keep];x[0][0]|=256;b=blocks[s.part["skin"]];blocks[s.part["skin"]]=b[:-4*len(body)-4]+struct.pack("<I",len(x))+b"".join(struct.pack("<2H",*q) for q in x)
        said["parts_gone"]=[body[k][1] if body else k for k in range(len(old)) if k not in keep]
    said["parts"]=[{**({"body":body[k][1]} if body and len(body)==len(old) else {}),"faces":len(groups[k])} for k in keep];out=[]
    for k in keep:
        p=old[k];own=sorted({v for f in groups[k] for v in f});no={v:j for j,v in enumerate(own)};used={j for v in own for j,_ in held[v]};bones=[j for j in dict.fromkeys(p["bones"]) if j in used];bones+=sorted(used-set(bones))
        if len(bones)>BONES[n.stream]:raise ValueError(f"A part of the shape {s.name} hangs on {len(bones)} bones now. The game takes {BONES[n.stream]}")
        at={j:q for q,j in enumerate(bones)};four=[(held[v]+[(None,0.0)]*4)[:4] for v in own]
        x=struct.pack("<5H",len(own),len(groups[k]),len(bones),0,4)+struct.pack(f"<{len(bones)}H",*bones)+struct.pack(f"<B{len(own)}H",1,*own)+b"\1"+b"".join(struct.pack("<4f",*(w for _,w in r)) for r in four)+b"\1"+b"".join(struct.pack("<3H",*(no[v] for v in f)) for f in groups[k])+b"\1"+bytes(at.get(j,0) for r in four for j,_ in r)+p["more"]
        if n.stream==100:x+=struct.pack("<Q",p["desc"])+b"".join(struct.pack("<3H",*f) for f in groups[k])
        out.append(x)
    def write(data):blocks[i]=struct.pack("<I",len(out))+(struct.pack("<IIQ",len(data),*front)+data if front else b"")+b"".join(out)
    return [f for k in keep for f in groups[k]],said,write
def segments(n,s):
    """[[(number of its first face, how many)]] of each segment of a BSSubIndexTriShape, one or its smaller ones, and where each stands in the bytes. None when they do not follow each other without a gap."""
    from .nif import R
    r=R(n.blocks[s.i],s.part["tail_at"])
    try:
        total,count,all_=r("3I");out=[];next_=0
        if total!=len(s.faces):return None
        for _ in range(count):
            at=r.at;first,many,_,inner=r("4I");small=[]
            for _ in range(inner):small.append((r.at,*r("4I")[:2]))
            if first!=3*next_:return None
            mine=next_
            for _,f,k in small:
                if f!=3*mine:return None
                mine+=k
            if small and mine!=next_+many:return None
            next_+=many;out.append((at,[(p,f//3,k) for p,f,k in small] or [(None,first//3,many)]))
        return out if next_==total and all_==count+sum(len(x) for _,x in out if x[0][0] is not None) else None
    except (struct.error,IndexError,ValueError):return None
def cut(n,s,m):
    """(the faces in the order of the segments, what to say, the bytes behind them)."""
    old=segments(n,s);start=s.part["tail_at"];tail=bytearray(n.blocks[s.i][start:]);leaves=[x for _,some in old for x in some];groups=[[] for _ in leaves]
    for f,k in zip(m["faces"],nearest(s.at,[{"faces":s.faces[a:a+k]} for _,a,k in leaves],m["at"],m["faces"])):groups[k].append(f)
    struct.pack_into("<I",tail,0,len(m["faces"]));at=0;g=iter(groups);said=[]
    for where,some in old:
        first=at
        for p,_,_ in some:
            k=len(next(g))
            if p is not None:struct.pack_into("<2I",tail,p-start,3*at,k)
            at+=k
        struct.pack_into("<2I",tail,where-start,3*first,at-first);said.append(at-first)
    return [f for x in groups for f in x],{"segments":said},bytes(tail)
def balls(n,s,m,held,blocks):
    """The ball around the vertices of each bone and, for Skyrim, the list of these vertices."""
    if n.stream<=100:return _bones(s,m,held,blocks)
    i=s.skin["bind"];b=bytearray(blocks[i]);by=[[] for _ in s.bones]
    for v,x in enumerate(held):
        for j,_ in x:by[j].append((v,0))
    for j,(q,mine) in enumerate(zip(s.bind["bones"],by)):
        if q["ball"][3]>0 and mine:b[4+68*j:20+68*j]=_ball(q,m,mine)
    blocks[i]=bytes(b)
def _ball(q,m,mine):
    """Around these vertices, in the space of the bone."""
    t,z,o=q["turn"],q["scale"],q["at"];there=[tuple(sum(t[3*r+c]*m["at"][v][c] for c in range(3))*z+o[r] for r in range(3)) for v,_ in mine];lo=[min(p[r] for p in there) for r in range(3)];hi=[max(p[r] for p in there) for r in range(3)];c=[(x+y)/2 for x,y in zip(lo,hi)];return struct.pack("<4f",*c,max(.01,*(math.dist(p,c) for p in there)))
def _bones(s,m,held,blocks):
    """NiSkinData: the vertices of every bone, when the old one had them, and the balls."""
    i=s.skin["bind"];b=blocks[i];n,has=struct.unpack_from("<IB",b,52);listed=has and any(q["weights"] for q in s.bind["bones"]);by=[[] for _ in range(n)];out=[b[:57]];at=57
    for v,x in enumerate(held):
        for j,w in x:by[j].append((v,w))
    for q,mine in zip(s.bind["bones"],by):
        count,=struct.unpack_from("<H",b,at+68);ball=b[at+52:at+68]
        if q["ball"][3]>0 and mine:ball=_ball(q,m,mine)
        out.append(b[at:at+52]+ball+struct.pack("<H",len(mine) if listed or count and not has else 0)+(b"".join(struct.pack("<Hf",*x) for x in mine) if listed else b""));at+=70+(6*count if has else 0)
    blocks[i]=b"".join(out)
