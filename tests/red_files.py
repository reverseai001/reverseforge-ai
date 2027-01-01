"""Resources and archives of REDengine 4 of our own, written here without the code that is tested."""
import struct
import zlib

def fnv(b):
    h=0xcbf29ce484222325
    for c in b:h=((h^c)*0x100000001b3)%2**64
    return h
class Made:
    """obj(type,{name: (type, bytes)}) gives the bytes of a class; the names go into the table on the way."""
    def __init__(self):self.names=[""]
    def n(self,s):
        if s not in self.names:self.names.append(s)
        return struct.pack("<H",self.names.index(s))
    def obj(self,props):return b"\0"+b"".join(self.n(k)+self.n(t)+struct.pack("<I",len(b)+4)+b for k,(t,b) in props.items())+b"\0\0"
    def file(self,objects,uses=(),buffers=(),stale=None):
        """objects: [(class, bytes)]; uses: [(path, class, flags)]; buffers: [content]. stale: the packed sizes that the table tells although the buffers are whole."""
        for c,_ in objects:self.n(c)
        for _,c,_ in uses:self.n(c)
        text=b"";at=[]
        for s in [*self.names,*(u[0] for u in uses)]:at.append(len(text));text+=s.encode()+b"\0"
        h=lambda s:(lambda x:(x^x>>32)&0xffffffff if s else 0)(fnv(s.encode()));k=len(self.names);a=160+len(text);rows=[b"".join(struct.pack("<II",o,h(s)) for o,s in zip(at,self.names)),b"".join(struct.pack("<IHH",o,self.names.index(c),f) for o,(_,c,f) in zip(at[k:],uses)),struct.pack("<4HQ",0,0,0,0,0)]
        begin=a+sum(map(len,rows))+24*len(objects)+24*len(buffers);e=b""
        for c,b in objects:e+=struct.pack("<HHIIIII",self.names.index(c),0,0,len(b),begin,0,0);begin+=len(b)
        end=begin;kept=b""
        for i,b in enumerate(buffers):n=stale[i] if stale else len(b);kept+=struct.pack("<6I",131072,i,begin,n,len(b),zlib.crc32(b));begin+=n
        rows+=[e,kept,b""];table=struct.pack("<III",160,len(text),zlib.crc32(text))
        for b,w in zip(rows,(8,8,16,24,24,16)):table+=struct.pack("<III",a if b else 0,len(b)//w,zlib.crc32(b) if b else 0);a+=len(b)
        head=lambda crc:b"CR2W"+struct.pack("<IIQIIIII",195,0,0,0,end,begin,crc,6)+table+bytes(36);return head(zlib.crc32(head(0xdeadbeef)))+text+b"".join(rows)+b"".join(b for _,b in objects)+b"".join(buffers)
u32=lambda v:("Uint32",struct.pack("<I",v))
def texture(pixels,w,h,levels,*,compression=None,raw=None,gamma=False,slices=1,kind=None,stale=None,alignment=8):
    """levels: [(row, size)]."""
    m=Made();name=lambda t,s:(t,m.n(s));c=lambda t,p:(t,m.obj(p));rows=b"";at=0
    for row,n in levels:rows+=m.obj({"layout":c("rendRenderTextureBlobMemoryLayout",{"rowPitch":u32(row),"slicePitch":u32(n)}),"placement":c("rendRenderTextureBlobPlacement",{**({"offset":u32(at)} if at else {}),"size":u32(n)})});at+=n
    setup={**({"compression":name("ETextureCompression",compression)} if compression else {}),**({"rawFormat":name("ETextureRawFormat",raw)} if raw else {}),**({"isGamma":("Bool",b"\1")} if gamma else {})}
    root=m.obj({"cookingPlatform":name("ECookingPlatform","PLATFORM_PC"),"width":u32(w),"height":u32(h),**({"setup":c("STextureGroupSetup",setup)} if setup else {}),"renderTextureResource":c("rendRenderTextureResource",{"renderResourceBlobPC":("handle:IRenderResourceBlob",struct.pack("<i",2))})})
    info={**({"type":name("GpuWrapApieTextureType",kind)} if kind else {}),"textureDataSize":u32(len(pixels)),"sliceSize":u32(len(pixels)//slices),"dataAlignment":u32(alignment),"sliceCount":("Uint16",struct.pack("<H",slices)),"mipCount":("Uint8",bytes([len(levels)]))}
    blob=m.obj({"header":c("rendRenderTextureBlobHeader",{"version":u32(2),"sizeInfo":c("rendRenderTextureBlobSizeInfo",{"width":("Uint16",struct.pack("<H",w)),"height":("Uint16",struct.pack("<H",h))}),"textureInfo":c("rendRenderTextureBlobTextureInfo",info),"mipMapInfo":("array:rendRenderTextureBlobMipMapInfo",struct.pack("<I",len(levels))+rows)}),"textureData":("serializationDeferredDataBuffer",struct.pack("<H",1))})
    return m.file([("CBitmapTexture",root),("rendRenderTextureBlobPC",blob)],buffers=[pixels],stale=stale)
def material(textures):
    """textures: {name of the value: path}"""
    m=Made();root=m.obj({"cookingPlatform":("ECookingPlatform",m.n("PLATFORM_PC")),"baseMaterial":("rRef:IMaterial",struct.pack("<H",1))});uses=[("base\\metal.mt","IMaterial",0)];rows=b""
    for k,p in textures.items():uses.append((p,"ITexture",4));rows+=struct.pack("<I",10)+m.n(k)+m.n("rRef:ITexture")+struct.pack("<H",len(uses))
    return m.file([("CMaterialInstance",root+struct.pack("<I",len(textures))+rows)],uses)
def mesh(parts,*,bones=False,parameters=False,own=(),held=(),eight=False,stretch=None):
    """parts: [(places between -1 and 1, uv, faces)]. Two corners of -2 to 2, x 1 to 3. own: the files of the materials inside.
    bones: [(name, 16 numbers by rows: the opposite of where it stood)], held: for each part [[(bone, weight of 255)]] of its vertices, four or eight of them. stretch: [(size, offset)] of x, y and z."""
    sets=2 if eight else 1
    m=Made();name=lambda t,s:(t,m.n(s));c=lambda t,p:(t,m.obj(p));f=lambda v:("Float",struct.pack("<f",v));four=lambda *v:c("Vector4",dict(zip("XYZW",map(f,v))));many=lambda t,rows:("array:"+t,struct.pack("<I",len(rows))+b"".join(rows));raw=b"";chunks=[];spots=[]
    def e(kind,use,stream,index=0,per=None):return m.obj({"type":name("GpuWrapApiVertexPackingePackingType",kind),"usage":name("GpuWrapApiVertexPackingePackingUsage",use),**({"usageIndex":("Uint8",bytes([index]))} if index else {}),**({"streamIndex":("Uint8",bytes([stream]))} if stream else {}),**({"streamType":name("GpuWrapApiVertexPackingEStreamType",per)} if per else {})})
    chunks_=[]
    for at,uv,faces in parts:
        n=len(at);starts=[len(raw)];raw+=b"".join(struct.pack("<4h",*(round(v*32767) for v in p),32767)+((bytes(j for j,_ in x)+bytes(w for _,w in x) if held else b"\1\0\0\0\xff\0\0\0") if bones else b"") for p,x in zip(at,held[len(chunks_)] if held else at));raw+=bytes(-len(raw)%16)
        for row in ([struct.pack("<2e",*p) for p in uv],[struct.pack("<II",1023<<20|512<<10|512|1<<30,1023|512<<10|512<<20) for _ in at],[bytes([9,8,7,255])+bytes(4) for _ in at]):starts.append(len(raw));raw+=b"".join(row);raw+=bytes(-len(raw)%16)
        spots.append([*starts,0]);chunks_.append(n)
    begin=len(raw);later=b"";at_=[]
    for _,_,faces in parts:at_.append(len(raw)-begin);raw+=struct.pack(f"<{3*len(faces)}H",*(i for x in faces for i in x));raw+=bytes(-len(raw)%16)
    for (at,_,faces),s,t in zip(parts,spots,at_):
        layout=c("GpuWrapApiVertexLayoutDesc",{"elements":("static:32,GpuWrapApiVertexPackingPackingElement",many("GpuWrapApiVertexPackingPackingElement",[e("PT_Short4N","PS_Position",0),*([e(t,u,0,k) for t,u in (("PT_UByte4","PS_SkinIndices"),("PT_UByte4N","PS_SkinWeights")) for k in range(sets)] if bones else []),e("PT_Float16_2","PS_TexCoord",1),e("PT_Dec4","PS_Normal",2),e("PT_Dec4","PS_Tangent",2),e("PT_Color","PS_Color",3),e("PT_Float16_2","PS_TexCoord",3,1),e("PT_Float4","PS_InstanceTransform",7,per="ST_PerInstance")])[1]),"slotStrides":("static:8,Uint8",struct.pack("<I",8)+bytes([8+8*sets if bones else 8,4,8,8,0,0,0,16]))})
        chunks.append(m.obj({"chunkVertices":c("rendVertexBufferChunk",{"vertexLayout":layout,"byteOffsets":("static:5,Uint32",struct.pack("<I5I",5,*s))}),"chunkIndices":c("rendIndexBufferChunk",{"pe":name("GpuWrapApieIndexBufferChunkType","IBCT_IndexUShort"),**({"teOffset":u32(t)} if t else {})}),"numVertices":("Uint16",struct.pack("<H",len(at))),"numIndices":u32(3*len(faces)),"lodMask":("Uint8",b"\1")}))
    look=m.obj({"chunkMaterials":many("CName",[m.n("skin"),m.n("far")])});head=c("rendRenderMeshBlobHeader",{"version":u32(18),"renderLODs":("array:Float",struct.pack("<If",1,0)),"renderChunkInfos":many("rendChunk",chunks),"quantizationScale":four(*((a for a,_ in stretch) if stretch else (1,2,.5)),0),"quantizationOffset":four(*((a for _,a in stretch) if stretch else (2,0,.5)),1),**({"bonePositions":many("Vector4",[four(0,0,0,1)[1]]*len(bones))} if bones and bones is not True else {}),"vertexBufferSize":u32(begin),"indexBufferSize":u32(len(raw)-begin),"indexBufferOffset":u32(begin)})
    entry=lambda n,i,local:m.obj({"name":name("CName",n),**({"index":("Uint16",struct.pack("<H",i))} if i else {}),**({"isLocalInstance":("Bool",b"\1")} if local else {})});rows=b"";mats=[]
    for b in own:mats.append(m.obj({**({"offset":u32(len(rows))} if rows else {}),"size":u32(len(b))}));rows+=b
    root=m.obj({"boundingBox":c("Box",{"Min":four(1,-2,0,1),"Max":four(3,2,1,1)}),"materialEntries":many("CMeshMaterialEntry",[entry("skin",0,True),entry("far",0,False)]),"externalMaterials":many("raRef:IMaterial",[struct.pack("<H",1)]),"localMaterialBuffer":c("meshMeshMaterialBuffer",{"rawData":("DataBuffer",struct.pack("<I",1<<31|1)),"rawDataHeaders":many("meshLocalMaterialHeader",mats)}),"appearances":many("handle:meshMeshAppearance",[struct.pack("<i",2)]),"renderResourceBlob":("handle:IRenderResourceBlob",struct.pack("<i",3)),**({"boneNames":many("CName",[m.n(x) for x,_ in bones]),"boneRigMatrices":many("Matrix",[m.obj({k:four(*w[4*i:4*i+4]) for i,k in enumerate("XYZW")}) for _,w in bones])} if bones and bones is not True else {}),**({"parameters":many("handle:meshMeshParameter",[struct.pack("<i",2)])} if parameters else {})})
    return m.file([("CMesh",root),("meshMeshAppearance",look),("rendRenderMeshBlob",m.obj({"header":head,"renderBuffer":("DataBuffer",struct.pack("<I",1<<31|2))}))],[("base\\far.mi","IMaterial",4)],[rows,raw])
def rig(bones):
    """bones: [(name, number of the one above or -1, place, turning, scale)]."""
    m=Made();root=m.obj({"cookingPlatform":("ECookingPlatform",m.n("PLATFORM_PC")),"boneNames":("array:CName",struct.pack("<I",len(bones))+b"".join(m.n(b[0]) for b in bones))})
    return m.file([("animRig",root+struct.pack(f"<{len(bones)}h",*(b[1] for b in bones))+b"".join(struct.pack("<12f",*p,0,*q,*s,0) for _,_,p,q,s in bones))])
def anims(clips,path,*,together=False,simd=0):
    """clips: [{name, seconds, frames, bones, tracks, raw, keys, still, numbers, own, flags}]: raw [(moment, bone, kind, minus, x, y, z)], keys the same with numbers of 16 bits, still [(bone, kind, minus, moment, x, y, z)],
    numbers [(moment, track, value)], own [(track, moment, value)]. together: all in one buffer, one behind the other. simd: so many more in the form that is not read."""
    m=Made();name=lambda t,s:(t,m.n(s));objects=[];data=[];where=[];handle=lambda t,i:("handle:"+t,struct.pack("<i",i))
    for c in clips:
        b=b"".join(struct.pack("<5H",t,bone|kind<<13|w<<15,*v) for t,bone,kind,w,*v in c.get("keys",()))+b"".join(struct.pack("<2H3f",t,bone|kind<<13|w<<15,*v) for t,bone,kind,w,*v in c.get("raw",()))+b"".join(struct.pack("<2H3f",bone|kind<<13|w<<15,t,*v) for bone,kind,w,t,*v in c.get("still",()))+b"".join(struct.pack("<2Hf",*x) for x in c.get("numbers",()))+b"".join(struct.pack("<2Hf",*x) for x in c.get("own",()))
        if together and data:where.append((0,len(data[0]),len(b)));data[0]+=b
        else:where.append((len(data),0,len(b)));data.append(b)
    n=len(clips)+simd
    for i in range(n):
        c=clips[i] if i<len(clips) else {"name":f"packed {i}","seconds":1,"frames":2,"bones":1};at=2+3*i;short=lambda v:("Uint16",struct.pack("<H",v));real=("Float",struct.pack("<f",c["seconds"]))
        objects.append(("animAnimSetEntry",m.obj({"animation":handle("animAnimation",at+1),"events":handle("animEventsContainer",0)})))
        objects.append(("animAnimation",m.obj({"name":name("CName",c["name"]),"duration":real,**({"animationType":name("animAnimationType",c["way"])} if "way" in c else {}),"animBuffer":handle("animIAnimationBuffer",at+2)})))
        many={k:u32(len(c[w])) for k,w in (("numAnimKeysRaw","raw"),("numAnimKeys","keys"),("numConstAnimKeys","still"),("numTrackKeys","numbers"),("numConstTrackKeys","own")) if c.get(w)}
        if i<len(clips):k,o,size=where[i];place={"dataAddress":("animAnimDataAddress",m.obj({"unkIndex":u32(k),"fsetInBytes":u32(o),"zeInBytes":u32(size)}))}
        else:place={}
        objects.append(("animAnimationBufferCompressed" if i<len(clips) else "animAnimationBufferSimd",m.obj({"duration":real,"numFrames":u32(c["frames"]),"numJoints":short(c["bones"]),**({"numTracks":short(c["tracks"])} if c.get("tracks") else {}),**many,**{k:("Bool",b"\1") for k in c.get("flags",())},**place})))
    root=m.obj({"cookingPlatform":name("ECookingPlatform","PLATFORM_PC"),"animations":("array:handle:animAnimSetEntry",struct.pack("<I",n)+b"".join(struct.pack("<i",2+3*i) for i in range(n))),"animationDataChunks":("array:animAnimDataChunk",struct.pack("<I",len(data))+b"".join(m.obj({"buffer":("serializationDeferredDataBuffer",struct.pack("<H",i+1))}) for i in range(len(data)))),"rig":("rRef:animRig",struct.pack("<H",1))})
    return m.file([("animAnimSet",root),*objects],[(path,"animRig",0)],data)
