"""Files of PhyreEngine written by the tests, by the same rules that the reader goes by. Nothing of a game lies in them."""
import struct
from reverseforge import phyre

CLASSES=[("PBase",0,0,[]),("PAssetReference",1,6,[("m_id","PString",0,1),("m_asset","PBase",1,1),("m_assetType","PClassDescriptor",5,1)]),("PTextureCommonBase",1,14,[("m_format","PTextureFormatBase",0,1),("m_memoryType","PUInt8",1,1),("m_mipmapCount","PUInt32",2,4),("m_maxMipLevel","PUInt32",6,4),("m_textureFlags","PUInt32",10,4)]),("PTexture2DBase",3,22,[("m_width","PUInt32",14,4),("m_height","PUInt32",18,4)]),("PTexture2DD3D11",4,22,[]),("PTexture2D",5,22,[]),("PClassDescriptor",1,1,[]),("PMesh",1,8,[("m_count","PUInt32",0,4)])]
TYPES=["PChar","PInt32","PTextureFormatBase","PUInt32","PUInt8"]
def names():
    text=bytearray();at={}
    def put(n):
        if n not in at:at[n]=len(text);text.extend(n.encode()+b"\0")
        return at[n]
    types=b"".join(struct.pack("<I",put(n)) for n in TYPES);index={n:i+1+len(TYPES) for i,(n,*_) in enumerate(CLASSES)};known=lambda n:TYPES.index(n) if n in TYPES else index.get(n,0)
    rows=b"".join(struct.pack("<9I",up,3<<28|size,put(n),len(m),0,0,0,0,0) for n,up,size,m in CLASSES);fields=b"".join(struct.pack("<6I",put(n),known(t),o,z,0,0) for *_,m in CLASSES for n,t,o,z in m)
    while len(text)%4:text.append(0)
    return struct.pack("<8I",0x01020304,32+len(types)+len(rows)+len(fields)+len(text),len(TYPES),len(CLASSES),sum(len(m) for *_,m in CLASSES),len(text),0,0)+types+rows+fields+bytes(text),index
def texture(form,w,h,n,pixels,*,whole=True,path="own/picture.dds",platform=b"11XD",kind="PTexture2D",last=None,more=()):
    """One texture with its name. whole: the header tells the size of all levels, as in Secret of Mana, or of the first one, as in Super Mega Baseball."""
    table,index=names();cls=lambda k:index[k]-len(TYPES);name=path.encode()+b"\0"
    ref=bytes(6)+name;body=struct.pack("<BBIIIII",0,1,n-1,(n-1 if n>1 else max(w,h).bit_length()-1) if last is None else last,0,w,h)
    lists=[(cls("PAssetReference"),1,ref,6,len(name),1,2,0),(cls(kind),1,body,len(body),0,0,1,0),*((cls(k),1,bytes(z),z,0,0,0,0) for k,z in more)];text=b"PTexture2D\0"+form.encode()+b"\0"
    users=struct.pack("<3I",index["PClassDescriptor"],11,0)+struct.pack("<3I",TYPES.index("PTextureFormatBase"),len(form)+1,11)
    # Pointers: the asset points at the texture, and its type and the format of the texture at the two texts. One string: the name of the asset.
    pointers=bytes([0x08|0x10|0x40|5,3,1])+bytes([0,1])+bytes([0x08|0x40|5,11,1,1])+bytes([0x08|0x40|5,1,1,2]);array=bytes([0x08|5,1,1,0])
    head=dict.fromkeys(phyre.HEAD,0)|{"size":84,"classes_size":len(table),"platform":struct.unpack("<I",platform)[0],"lists":len(lists),"array_size":len(array),"arrays":1,"pointer_size":len(pointers),"pointers":3,"users":2,"user_size":len(text),"data_size":sum(len(x[2]) for x in lists),"texture_bytes":phyre._chain(form,w,h,n if whole else 1)}
    return phyre.MAGIC+struct.pack("<20I",*(head[k] for k in phyre.HEAD))+table+b"".join(struct.pack("<9I",c,k,len(d),o,a,0,s,p,q) for c,k,d,o,a,s,p,q in lists)+b"".join(x[2] for x in lists)+text+users+pointers+array+pixels
