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
