"""The packed form in which Unity keeps some meshes ("Mesh Compression" in its import settings), put into the plain form of the same object.

Every number is kept in as few bits as the author chose, as a share of a range. Of a normal only x and y are there, with the side of z apart. The bones of a vertex come as long as
their weights, counted in 31 parts, do not add up to one. What is lost when Unity packs is lost: the plain form holds exactly what a game sees after it unpacks the mesh.

There is no way back into the packed form here. A mesh that was changed is kept plain, as Unity keeps one that is not packed, and takes more room."""
import math
import struct

NO="This mesh is damaged, or packed in a way that is not read here";PARTS=("m_Vertices","m_UV","m_Normals","m_Tangents","m_Weights","m_NormalSigns","m_TangentSigns","m_FloatColors","m_BoneIndices","m_Triangles");MOST=40_000_000
def whole(v):
    """The whole numbers of one list, the lowest bit first."""
    n,k=v.m_NumItems,v.m_BitSize;b=bytes(v.m_Data)
    if not 0<=n<=MOST or not 0<=k<=32 or (n*k+7)//8>len(b):raise ValueError(NO)
    if not k:return [0]*n
    out=[];mask=(1<<k)-1;b+=bytes(k)
    for at in range(0,(n+7)//8*k,k):  # eight numbers fill k bytes
        x=int.from_bytes(b[at:at+k],"little")
        for _ in range(8):out.append(x&mask);x>>=k
    return out[:n]
def parts(v):
    """The same list as shares of its range."""
    size,low=v.m_Range,v.m_Start;top=(1<<v.m_BitSize)-1 or 1
    if not (math.isfinite(size) and math.isfinite(low)):raise ValueError(NO)
    return [x/top*size+low for x in whole(v)]
def rows(x,k,n):
    if len(x)!=k*n:raise ValueError(NO)
    return list(zip(*(iter(x),)*k))
def sided(xy,signs):
    """Directions of length one from x and y. signs: whether z looks forward."""
    out=[]
    for (x,y),s in zip(xy,signs):
        z=1-x*x-y*y
        if z>=0:z=math.sqrt(z)
        else:q=math.hypot(x,y);x,y,z=x/q,y/q,0.0
        out.append((x,y,z if s else -z))
    return out
def held(weights,bones,n):
    """[(four weights, four bones)] of n vertices."""
    out=[];w=[];j=[];bones=iter(bones);total=0
    for x in weights:
        w.append(x);j.append(next(bones,None));total+=x
        if total<31 and len(w)==3:w.append(31-total);j.append(next(bones,None));total=31
        if total>=31:out.append((tuple(v/31 for v in (*w,0,0,0)[:4]),(*j,0,0,0)[:4]));w=[];j=[];total=0
    if w or len(out)!=n or next(bones,None) is not None or any(x is None for _,y in out for x in y):raise ValueError(NO)
    return out
def packed(d):return bool(d.m_MeshCompression and d.m_CompressedMesh is not None and d.m_CompressedMesh.m_Vertices.m_NumItems)
def plain(d,year):
    """Puts the mesh d, as UnityPy gives it, into the plain form, in place."""
    c=d.m_CompressedMesh;v=d.m_VertexData;n,odd=divmod(c.m_Vertices.m_NumItems,3)
    if odd or not n or v is None or len(v.m_Channels or ())<(14 if year>=2018 else 8):raise ValueError(NO)
    here=lambda k:getattr(c,k,None) is not None and getattr(c,k).m_NumItems;new=year>=2018;order={"normal":1,"tangent":2 if new else 7,"color":3 if new else 2,"uv":4 if new else 3};lists={0:("3f",rows(parts(c.m_Vertices),3,n))}
    if here("m_Normals"):lists[order["normal"]]=("3f",sided(rows(parts(c.m_Normals),2,n),[s for s, in rows(whole(c.m_NormalSigns),1,n)]))
    if here("m_Tangents"):s=rows(whole(c.m_TangentSigns),2,n);lists[order["tangent"]]=("4f",[(*p,1.0 if b else -1.0) for p,(_,b) in zip(sided(rows(parts(c.m_Tangents),2,n),[a for a,_ in s]),s)])
    if here("m_FloatColors"):
        x=rows(parts(c.m_FloatColors),4,n);byte=all(-.002<=q<=1.002 for p in x for q in p);lists[order["color"]]=("4B",[tuple(max(0,min(255,round(255*q))) for q in p) for p in x]) if byte else ("4f",x)
    if here("m_UV"):
        x=parts(c.m_UV);info=getattr(c,"m_UVInfo",None) or 0;wide=[(i,1+(info>>4*i&3)) for i in range(8) if info>>4*i&4] if info else [(i,2) for i in range(len(x)//(2*n))];at=0
        if sum(k for _,k in wide)*n!=len(x) or any(i==0 and k<2 or order["uv"]+i>(11 if new else 6) for i,k in wide):raise ValueError(NO)
        for i,k in wide:lists[order["uv"]+i]=(f"{k}f",rows(x[at:at+k*n],k,n));at+=k*n
    bones=here("m_Weights") or here("m_BoneIndices")
    if bones:
        if not new:raise ValueError("This mesh has bones and is kept in the packed form of Unity 2017, which is not read here")
        x=held(whole(c.m_Weights),whole(c.m_BoneIndices),n);lists[12]=("4f",[a for a,_ in x]);lists[13]=("4I",[b for _,b in x])
    # The places that Unity gives them itself: what moves with the bones first, then what does not, then the bones.
    where=lambda i:0 if not bones or i in (0,1,2) else 2 if i>11 else 1;used=sorted({*map(where,lists)});body=b""
    for x in v.m_Channels:x.stream=x.offset=x.format=x.dimension=0
    for s in used:
        mine=sorted(i for i in lists if where(i)==s);body+=bytes(-len(body)%16);at=0;form=struct.Struct("<"+"".join(lists[i][0] for i in mine))
        for i in mine:
            f=lists[i][0];x=v.m_Channels[i];x.stream=used.index(s);x.offset=at;at+=struct.calcsize(f);x.format={"f":0,"B":2,"I":10 if year>=2019 else 11}[f[1]];x.dimension=1 if f=="4B" and not new else int(f[0])
        body+=b"".join(form.pack(*(q for p in r for q in p)) for r in zip(*(lists[i][1] for i in mine)))
    faces=whole(c.m_Triangles);wide=(d.m_IndexFormat or 0)==1 if d.m_IndexFormat is not None else not d.m_Use16BitIndices
    if len(faces)%3 or any(i>=n for i in faces):raise ValueError(NO)
    d.m_IndexBuffer=list(struct.pack(f"<{len(faces)}{'I' if wide else 'H'}",*faces));v.m_VertexCount=n;v.m_DataSize=body;d.m_MeshCompression=0
    for k in PARTS:
        x=getattr(c,k,None)
        if x is None:continue
        x.m_NumItems=x.m_BitSize=0;x.m_Data=type(x.m_Data)()
        if getattr(x,"m_Range",None) is not None:x.m_Range=x.m_Start=0.0
    if getattr(c,"m_UVInfo",None) is not None:c.m_UVInfo=0
    return d
