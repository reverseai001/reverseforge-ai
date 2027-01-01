"""Files of PhyreEngine written by the tests, by the same rules that the reader goes by. Nothing of a game lies in them."""
import math,struct
from reverseforge import nif,phyre

CLASSES=[("PBase",0,0,[]),("PAssetReference",1,6,[("m_id","PString",0,1),("m_asset","PBase",1,1),("m_assetType","PClassDescriptor",5,1)]),("PTextureCommonBase",1,14,[("m_format","PTextureFormatBase",0,1),("m_memoryType","PUInt8",1,1),("m_mipmapCount","PUInt32",2,4),("m_maxMipLevel","PUInt32",6,4),("m_textureFlags","PUInt32",10,4)]),("PTexture2DBase",3,22,[("m_width","PUInt32",14,4),("m_height","PUInt32",18,4)]),("PTexture2DD3D11",4,22,[]),("PTexture2D",5,22,[]),("PClassDescriptor",1,1,[]),("PMesh",1,8,[("m_count","PUInt32",0,4)])]
TYPES=["PChar","PInt32","PTextureFormatBase","PUInt32","PUInt8"]
def names(CLASSES=CLASSES,TYPES=TYPES):
    text=bytearray();at={}
    def put(n):
        if n not in at:at[n]=len(text);text.extend(n.encode()+b"\0")
        return at[n]
    types=b"".join(struct.pack("<I",put(n)) for n in TYPES);index={n:i+1+len(TYPES) for i,(n,*_) in enumerate(CLASSES)};known=lambda n:TYPES.index(n) if n in TYPES else index.get(n,0)
    rows=b"".join(struct.pack("<9I",up,3<<28|size,put(n),len(m),0,0,0,0,0) for n,up,size,m in CLASSES);fields=b"".join(struct.pack("<6I",put(n),known(t),o,z,0,z//4 if t=="float" and z>4 else 0) for *_,m in CLASSES for n,t,o,z in m)
    while len(text)%4:text.append(0)
    return struct.pack("<8I",0x01020304,32+len(types)+len(rows)+len(fields)+len(text),len(TYPES),len(CLASSES),sum(len(m) for *_,m in CLASSES),len(text),0,0)+types+rows+fields+bytes(text),index
def texture(form,w,h,n,pixels,*,whole=True,path="own/picture.dds",platform=b"11XD",kind="PTexture2D",last=None,more=()):
    """One texture with its name. whole: the header tells the size of all levels, as in Secret of Mana, or of the first one, as in Super Mega Baseball."""
    table,index=names();cls=lambda k:index[k]-len(TYPES);name=path.encode()+b"\0"
    ref=bytes(6)+name;body=struct.pack("<BBIIIII",0,1,n-1,(n-1 if n>1 else max(w,h).bit_length()-1) if last is None else last,0,w,h)
    lists=[(cls("PAssetReference"),1,ref,6,len(name),1,2,0),(cls(kind),1,body,len(body),0,0,1,0),*((cls(k),1,bytes(z),z,0,0,0,0) for k,z in more)];text=b"PTexture2D\0"+form.encode()+b"\0"
    users=struct.pack("<3I",index["PClassDescriptor"],11,0)+struct.pack("<3I",TYPES.index("PTextureFormatBase"),len(form)+1,11)
    # Pointers: the asset points at the texture, and its type and the format of the texture at the two texts. One string: the name of the asset.
    pointers=bytes([0x08|0x10|0x40|5,3,1])+bytes([0,1])+bytes([0x08|0x40|5,11,1,1])+bytes([0x08|0x40|5,1,1,2]);array=bytes([0x08,1,0])
    head=dict.fromkeys(phyre.HEAD,0)|{"size":84,"classes_size":len(table),"platform":struct.unpack("<I",platform)[0],"lists":len(lists),"array_size":len(array),"arrays":1,"pointer_size":len(pointers),"pointers":3,"users":2,"user_size":len(text),"data_size":sum(len(x[2]) for x in lists),"texture_bytes":phyre._chain(form,w,h,n if whole else 1)}
    return phyre.MAGIC+struct.pack("<20I",*(head[k] for k in phyre.HEAD))+table+b"".join(struct.pack("<9I",c,k,len(d),o,a,0,s,p,q) for c,k,d,o,a,s,p,q in lists)+b"".join(x[2] for x in lists)+text+users+pointers+array+pixels

# ---- models and movements
_A=lambda inner:(f"PArray<{inner}>",0,5,[("m_count","PUInt32",0,4),("m_els",inner,4,1)])
_S=lambda inner:(f"PSharray<{inner} *>",0,5,[("m_count","PUInt32",0,4),("m_u",inner,4,1)])
def _row(name,up,*fields):
    """Fields one behind the other: (name, type, size), or (name, type, size, place)."""
    out=[];at=0
    for n,t,z,*p in fields:at=p[0] if p else at;out.append((n,t,at,z));at+=z
    return (name,up,at,out)
U,I,F="PUInt32","PInt32","float"
MODEL=[_row("PBase",0),_row("PString",0,("m_buffer","PChar",1)),_row("PMatrix4",0,("m_elements",F,64)),_row("PWorldMatrix",1,("m_matrix","PMatrix4",64)),_row("PClassDescriptor",1,("m_x","PUInt8",1)),
    _A("PMeshSegment"),_A("PMatrix4"),_A("PSkeletonJointBounds"),_A("PString"),_A("PInt32"),_A("PDataBlock"),_A("PVertexStream"),_A("PSkinBoneRemap"),_A("float"),_A("PAnimationChannel"),_A("PAnimationConstantChannel"),_A("PShaderParameterDefinition"),_S("PMaterial"),_S("PAnimationClip"),
    _row("PAssetReference",1,("m_id","PString",1),("m_asset","PBase",1),("m_assetType","PClassDescriptor",1,5)),_row("PAssetReferenceImport",1,("m_targetAssetType","PClassDescriptor",1),("m_id","PString",1)),
    _row("PNode",1,("m_firstChild","PNode",1),("m_parent","PNode",1),("m_next","PNode",1),("m_worldMatrix","PWorldMatrix",1),("m_localMatrix","PMatrix4",64),("m_name","PString",1)),
    _row("PMaterialSet",0,("m_materials","PSharray<PMaterial *>",5)),_row("PSkeletonJointBounds",0,("m_min",F,12),("m_hierarchyMatrixIndex",U,4),("m_size",F,12)),_row("PSkinBoneRemap",0,("m_skeletonMatrixIndex","PUInt16",2),("m_hierarchyMatrixIndex","PUInt16",2)),
    _row("PMesh",1,("m_meshSegments","PArray<PMeshSegment>",5),("m_skeletonMatrices","PArray<PMatrix4>",5),("m_skeletonBounds","PArray<PSkeletonJointBounds>",5),("m_matrixNames","PArray<PString>",5),("m_matrixParents","PArray<PInt32>",5),("m_defaultPose","PArray<PMatrix4>",5),("m_defaultMaterials","PMaterialSet",5)),
    _row("PMeshInstance",1,("m_mesh","PMesh",1),("m_localToWorldMatrix","PWorldMatrix",1)),
    _row("PIndexBlock",0,("m_minimumIndex",U,4),("m_maximumIndex",U,4),("m_elementCount",U,4),("m_type","PUInt8",1),("m_offsetInIndexBuffer",U,4,0x13),("m_dataSize",U,4)),
    _row("PMeshSegment",1,("m_materialIndex",U,4),("m_matrixIndex",I,4),("m_primitiveType",I,4,0xd),("m_vertexData","PArray<PDataBlock>",5),("m_indexData","PIndexBlock",0x1b),("m_skinBones","PArray<PSkinBoneRemap>",5)),
    _row("PDataBlock",1,("m_stride",U,4),("m_elementCount",U,4),("m_streams","PArray<PVertexStream>",5),("m_offsetInVertexBuffer",U,4,0x13),("m_dataSize",U,4)),
    _row("PVertexStream",1,("m_offset",U,4),("m_renderDataType","PRenderDataType",1),("m_type","PUInt8",1),("m_streamSet","PUInt8",1)),
    _row("PMaterial",1,("m_effectVariant","PBase",1),("m_parameterBuffer","PParameterBuffer",1)),_row("PParameterBuffer",1,("m_parameterBufferSize",U,4),("m_tweakableShaderParameterDefinitions","PArray<PShaderParameterDefinition>",5,0x10),("m_end","PUInt8",1,31)),
    _row("PShaderParameterBufferLocation",0,("m_offset","PUInt16",2),("m_size","PUInt16",2)),_row("PShaderParameterDefinition",1,("m_contextSwitch","PUInt8",2),("m_parameterType","PUInt8",1),("m_arraySize","PUInt8",1),("m_name","PString",1),("m_bufferLoc","PShaderParameterBufferLocation",4)),
    _row("PAnimationChannelTimes",1,("m_keyCount",U,4),("m_timeKeys","PArray<float>",5)),_row("PAnimationChannel",1,("m_name","PString",1),("m_keyType","PAnimationKeyDataType",1),("m_index",U,4),("m_interp",U,4),("m_keyCount",U,4),("m_times","PAnimationChannelTimes",1),("m_valueKeys","PArray<float>",5),("m_instanceObjectType","PClassDescriptor",1),("m_instanceObject","PBase",1)),
    _row("PAnimationConstantChannel",1,("m_name","PString",1),("m_keyType","PAnimationKeyDataType",1),("m_index",U,4),("m_interp",U,4),("m_value",F,16)),_row("PAnimationClip",1,("m_channels","PArray<PAnimationChannel>",5),("m_constantChannels","PArray<PAnimationConstantChannel>",5),("m_constantChannelStartTime",F,4),("m_constantChannelEndTime",F,4)),_row("PAnimationSet",1,("m_animationClips","PSharray<PAnimationClip *>",5))]
def _leb(v):
    out=bytearray()
    while v>127:out.append(v&127|128);v>>=7
    return bytes(out+bytes([v]))
def _group(rows,n,way,lead,entry):
    """One field of the objects of a list, in one of the ways that the format has to say which objects have it. way asks for one; what does not fit takes the plainest that does."""
    have=[i for i,_ in rows];one=(lambda i:bytes([i])) if n<=256 else _leb;gap=have[1]-have[0] if len(have)>1 else 1;even=all(b-a==gap for a,b in zip(have,have[1:]))
    if way==0 and have!=list(range(n)) or way==6 and not even or way==1 and have!=list(range(n)):way=5
    body=b"".join(entry(e) for _,e in rows);bits=lambda some:bytes(sum(1<<k for k in range(8) if 8*b+k in some) for b in range((n+7)//8))
    if way==0:return 0,lead+body
    if way==2:return 2,lead+_leb(len(have))+b"".join(map(one,have))+body
    if way==3:no=[i for i in range(n) if i not in have];return 3,lead+_leb(len(no))+b"".join(map(one,no))+body
    if way==4:return 4,lead+bits(have)+body
    if way==5:return 5,lead+_leb(len(rows))+b"".join((_leb(i) if n>1 else b"")+entry(e) for i,e in rows)
    if way==6:return 6,lead+one(have[0])+one(gap)+one(len(have))+body
    same={}
    for i,e in rows:same.setdefault(entry(e),[]).append(i)
    return 1,lead+b"".join(bytes([4])+e+bits(some) if k%2 else bytes([2])+e+_leb(len(some))+b"".join(map(one,some)) for k,(e,some) in enumerate(same.items()))
# The head of the file and of a list, told as classes. A game may tell them; ed8pkg2glb (MIT) reads both by these words.
HEADS=[("PClusterHeader",0,84,[(n,U,4*i,4) for i,n in enumerate(("m_phyreMarker","m_size","m_packedNamespaceSize","m_platformID","m_instanceListCount","m_arrayFixupSize","m_arrayFixupCount","m_pointerFixupSize","m_pointerFixupCount","m_pointerArrayFixupSize","m_pointerArrayFixupCount","m_pointersInArraysCount","m_userFixupCount","m_userFixupDataSize","m_totalDataSize","m_headerClassInstanceCount","m_headerClassChildCount","m_physicsEngineID","m_indexBufferSize","m_vertexBufferSize","m_maxTextureBufferSize"))]),
    ("PInstanceListHeader",0,36,[(n,U,4*i,4) for i,n in enumerate(("m_classID","m_count","m_size","m_objectsSize","m_arraysSize","m_pointersInArraysCount","m_arrayFixupCount","m_pointerFixupCount","m_pointerArrayFixupCount"))])]
# What it reads besides: each part of a body in the scene tells how a shader takes its streams.
FULL=[_row("PMeshInstance",1,("m_mesh","PMesh",1),("m_localToWorldMatrix","PWorldMatrix",1),("m_segmentContext","PArray<PMeshInstanceSegmentContext>",5)) if c[0]=="PMeshInstance" else c for c in MODEL]+HEADS+[_A("PMeshInstanceSegmentContext"),_S("PMeshInstanceSegmentStreamBinding"),_row("PMeshInstanceSegmentContext",1,("m_streamBindings","PSharray<PMeshInstanceSegmentStreamBinding *>",5)),_row("PMeshInstanceSegmentStreamBinding",1,("m_renderDataType","PRenderDataType",1),("m_name","PString",1),("m_nameHash","PUInt16",2),("m_inputSet","PUInt8",1))]
class Cluster:
    """Objects by class. add() gives (list, object). A field is a number, numbers, a text, ("to", target, how many), ("each", [targets]), ("user", type, text or bytes) or ("list", form, numbers)."""
    def __init__(self,ways=(0,),classes=MODEL,flagged=False,numbered=False):
        self.flagged=flagged;self.numbered=numbered  # numbered: words and single objects are bound to the number of a field, not to its place
        self.ways=ways;self.classes=classes;self.rows={};self.order=[]
    def add(self,cls,tail=b"",**fields):
        if cls not in self.rows:self.rows[cls]=[];self.order.append(cls)
        self.rows[cls].append((fields,tail));return self.order.index(cls),len(self.rows[cls])-1
    def ahead(self,cls):self.rows[cls]=[];self.order.append(cls)  # names come before what they name
    def make(self,index=b"",vertex=b""):
        types=sorted({t for *_,m in self.classes for _,t,_,_ in m}-{c[0] for c in self.classes});table,number=names(self.classes,types);cls={c[0]:c for c in self.classes};form={"PUInt32":"I","PInt32":"i","PUInt16":"H","PUInt8":"B","float":"f"};place=[];lists=b"";data=b"";streams=[b"",b"",b""];counts=[0,0,0];users=[];text=b"";turn=iter(self.ways*10000)
        for c in self.classes:place+=[(c[0],*m) for m in c[3]]
        def fields(name):up=cls[name][1];return (fields(self.classes[up-1][0]) if up else {})|{n:(t,o,z) for n,t,o,z in cls[name][3]}
        up=lambda n:[n]+(up(self.classes[cls[n][1]-1][0]) if cls[n][1] else [])
        for name in self.order:
            rows=self.rows[name];name=name.split("#")[0];size=cls[name][2];body=b"";behind=bytearray();found=({},{},{})
            def keep(b,step):
                behind.extend(bytes(-len(behind)%step));at=len(behind);behind.extend(b);return at
            for j,(row,tail) in enumerate(rows):
                b=bytearray(size)+tail
                for path,v in row.items():
                    at=0;here=name;kind=None
                    if path[0]=="@":at,kind,here=int(path[1:]),"",None  # behind what the class tells
                    else:
                        for k in path.split("__"):kind,o,z=fields(here)[k];at+=o;here=kind if kind in cls else None
                    field=lambda:at if not self.numbered or path[0]=="@" or "__" in path or kind[:3] in ("PAr","PSh") else ~next(i for i,m in enumerate(place) if m[1]==path and m[0] in up(name))
                    if here and kind[:3] in ("PAr","PSh") and isinstance(v,tuple):struct.pack_into("<I",b,at,v[2] if v[0]=="to" else len(v[1]) if v[0]=="each" else len(v[2])//len(v[1]));at+=4
                    elif here=="PMaterialSet":struct.pack_into("<I",b,at,len(v[1]));at+=4
                    if isinstance(v,str):found[2].setdefault((at,True),[]).append((j,(keep(v.encode()+b"\0",2),)))
                    elif isinstance(v,tuple) and v[0]=="to":found[1].setdefault((field(),v[1][0],v[2]!=1 or kind[:3]=="PAr",False),[]).append((j,(v[1][1],v[2])))
                    elif isinstance(v,tuple) and v[0]=="each":
                        if len(v[1])==1 and here=="PMaterialSet":
                            # Beside objects with a list in the same field, smbedit expects the step (0) and the other reader goes by the flag: with the step and no flag, both read it.
                            beside=any(isinstance(w,tuple) and w[0]=="each" and len(w[1])>1 for w in (r.get(path) for r,_ in rows));found[1].setdefault((at,v[1][0][0],beside and not self.flagged,False),[]).append((j,(v[1][0][1],0 if beside and not self.flagged else 1)));continue
                        found[0].setdefault((at,),[]).append((j,(len(v[1]),keep(bytes(4*len(v[1])),4))))
                        for k,t in enumerate(v[1]):found[1].setdefault((at,t[0],True,k),[]).append((j,(t[1],k)))
                    elif isinstance(v,tuple) and v[0]=="user":
                        raw=v[2] if isinstance(v[2],bytes) else v[2].encode()+b"\0";users.append((number[v[1]] if v[1] in number else types.index(v[1]),len(raw),len(text)));text+=raw;found[1].setdefault((field(),None,False,False),[]).append((j,(len(users),)))
                    elif isinstance(v,tuple) and v[0]=="list":found[2].setdefault((at,False),[]).append((j,(len(v[2])//len(v[1]),keep(struct.pack("<"+v[1]*(len(v[2])//len(v[1])),*v[2]),4))))
                    elif isinstance(v,bytes):b[at:at+len(v)]=v
                    else:v=v if isinstance(v,(list,tuple)) else [v];f=form.get(kind,"f");struct.pack_into(f"<{len(v)}{f}",b,at,*v)
                body+=b
            mine=[0,0,0]
            for s,groups in enumerate(found):
                for key,some in groups.items():
                    lead=_leb(key[0]<<1|1 if key[0]>=0 else ~key[0]<<1);flag=0;entry=lambda e:b"".join(map(_leb,e))
                    if s==1:
                        flag=0x48 if key[1] is None else 0x10|0x20|0x40|(0 if key[2] else 8);lead+=_leb(key[1]) if key[1] is not None else b""
                        if key[1] is not None and not key[2]:entry=lambda e:_leb(e[0])
                    elif s==2 and key[1]:flag=8
                    kind,b=_group(some,len(rows),next(turn),lead,entry);streams[s]+=bytes([flag|kind])+b;mine[s]+=len(some)
            behind.extend(bytes(-(len(body)+len(behind))%8));lists+=struct.pack("<9I",number[name]-len(types),len(rows),len(body)+len(behind),len(body),len(behind),0,mine[2],mine[1],mine[0]);data+=body+behind;counts=[a+b for a,b in zip(counts,mine)]
        a,p,s=streams;head=dict.fromkeys(phyre.HEAD,0)|{"size":84,"classes_size":len(table),"platform":struct.unpack("<I",b"11XD")[0],"lists":len(self.order),"array_size":len(s),"arrays":counts[2],"pointer_size":len(p),"pointers":counts[1],"pointer_array_size":len(a),"pointer_arrays":counts[0],"users":len(users),"user_size":len(text),"data_size":len(data),"index_bytes":len(index),"vertex_bytes":len(vertex)}
        return phyre.MAGIC+struct.pack("<20I",*(head[k] for k in phyre.HEAD))+table+lists+data+text+b"".join(struct.pack("<3I",*u) for u in users)+a+p+s+index+vertex
ONE=[1.0,0,0,0,0,1.0,0,0,0,0,1.0,0,0,0,0,1.0]
def moved(x,y,z):return ONE[:12]+[x,y,z,1.0]
def model(*,bones=True,moves=True,ways=(0,),together=False,form=(2,0x13),strip=False,picture="own/skin.dds",paint=4,flagged=False,wide=False,lines=0,heads=False,inline=False):
    """Two bodies under two nodes: a plain square that stands aside, and a pole of three rings on two bones, with a movement. together: the streams of a vertex lie side by side, as others keep them.
    inline: the bones of a part lie behind it as numbers; else each is an object, as ed8pkg2glb (MIT) finds them in other games."""
    c=Cluster(ways,FULL if heads else MODEL,flagged=flagged,numbered=heads);index=b"";heads and c.ahead("PAssetReference");vertex=b"";path=c.add("PAssetReferenceImport",m_targetAssetType=("user","PClassDescriptor","PTexture2D"),m_id="own/other.dds");c.add("PAssetReferenceImport",m_targetAssetType=("user","PClassDescriptor","PTexture2D"),m_id=picture)
    w=[c.add("PWorldMatrix") for _ in range(3)];top=c.add("PNode",m_worldMatrix=("to",w[0],1),m_localMatrix=moved(0,1,0),m_name="Root");side=c.add("PNode",m_parent=("to",top,1),m_worldMatrix=("to",w[1],1),m_localMatrix=[0,0,-1.0,0,0,1.0,0,0,1.0,0,0,0,2,0,0,1.0],m_name="Board");pole=c.add("PNode",m_parent=("to",top,1),m_worldMatrix=("to",w[2],1),m_localMatrix=ONE,m_name="Pole")
    if bones:lower=c.add("PNode",m_parent=("to",pole,1),m_worldMatrix=("to",c.add("PWorldMatrix"),1),m_localMatrix=ONE,m_name="Lower");c.add("PNode",m_parent=("to",lower,1),m_worldMatrix=("to",c.add("PWorldMatrix"),1),m_localMatrix=moved(0,1,0),m_name="Upper")
    mats=[]
    for k,n in enumerate(("Plain","Skin")):
        # A buffer of parameters holds more than its class says, so each lies in a list of its own.
        d=[c.add("PShaderParameterDefinition",m_parameterType=t,m_name=x,m_bufferLoc__m_offset=o,m_bufferLoc__m_size=z) for t,x,o,z in ((3,"MaterialColour",32,16),(66,"DiffuseMapSampler",48,20))]
        buffer=c.add(f"PParameterBuffer#{k}",struct.pack("<4f",1,.5,.25,1)+bytes(20),m_parameterBufferSize=68,m_tweakableShaderParameterDefinitions=("to",d[0],2),**{"@64":("user","PAssetReferenceImport",bytes([0,k]))});mats.append(c.add("PMaterial",m_effectVariant=("user","PAssetReferenceImport",b"\0\0"),m_parameterBuffer=("to",buffer,1)))
    def body(points,normals,uvs,faces,colors=None,held=None,material=0,remap=None):
        nonlocal index,vertex
        n=len(points);rows=[("SkinnableVertex" if held else "Vertex",2,"3f",points),("SkinnableNormal" if held else "Normal",2,"3f",normals),("ST",2,"3f",[(*x,0) for x in uvs]) if wide else ("ST",1,"2f",uvs)]
        if lines:
            # As one game may keep them: along u the other way round (lines -1), and the sign of the third direction behind the first.
            a,o=nif.tangents(points,uvs,normals,faces if not strip else [(0,1,2)])[::-1];cross=lambda p,q:(p[1]*q[2]-p[2]*q[1],p[2]*q[0]-p[0]*q[2],p[0]*q[1]-p[1]*q[0]);a=[tuple(lines*x for x in v) for v in a];rows+=[("Tangent",3,"4f",[(*v,1.0 if sum(x*y for x,y in zip(cross(n_,v),w))>0 else -1.0) for v,n_,w in zip(a,normals,o)]),("Binormal",2,"3f",o)]
        if colors:rows.append(("Color",paint-1,f"{paint}f",[x[:paint] for x in colors]))
        if held:weights,joints=held;wk,jk=form;rows+=[("SkinWeights",3,"4f",weights) if wk==2 else ("SkinWeights",0x1b,"4B",[[round(x*255) for x in y] for y in weights]),("SkinIndices",jk,"4B" if jk==0x13 else "4H",joints)]
        first=None;blocks=0
        if together:
            at=0;step=sum(struct.calcsize("<"+f) for _,_,f,_ in rows);b=b"".join(struct.pack("<"+f,*r[i]) for i in range(n) for _,_,f,r in rows);streams=[]
            for use,kind,f,_ in rows:streams.append(c.add("PVertexStream",m_offset=at,m_renderDataType=("user","PRenderDataType",use),m_type=kind,m_streamSet=0));at+=struct.calcsize("<"+f)
            first=c.add("PDataBlock",m_stride=step,m_elementCount=n,m_streams=("to",streams[0],len(streams)),m_offsetInVertexBuffer=len(vertex),m_dataSize=len(b));blocks=1;vertex+=b
        else:
            for use,kind,f,r in rows:
                s=c.add("PVertexStream",m_offset=0,m_renderDataType=("user","PRenderDataType",use),m_type=kind,m_streamSet=0);b=b"".join(struct.pack("<"+f,*x) for x in r);d=c.add("PDataBlock",m_stride=struct.calcsize("<"+f),m_elementCount=n,m_streams=("to",s,1),m_offsetInVertexBuffer=len(vertex),m_dataSize=len(b));first=first or d;blocks+=1;vertex+=b+bytes(-len(b)%16)
        flat=[i for f in faces for i in f];b=struct.pack(f"<{len(flat)}H",*flat);more={}
        if remap and inline:more["m_skinBones"]=("list","HH",[x for r in remap for x in r])
        elif remap:some=[c.add("PSkinBoneRemap",m_skeletonMatrixIndex=x,m_hierarchyMatrixIndex=y) for x,y in remap];more["m_skinBones"]=("to",some[0],len(some))
        s=c.add("PMeshSegment",m_materialIndex=material,m_matrixIndex=-1,m_primitiveType=3 if strip and len(faces)==1 else 2,m_vertexData=("to",first,blocks),m_indexData__m_maximumIndex=n-1,m_indexData__m_elementCount=len(flat),m_indexData__m_type=12,m_indexData__m_offsetInIndexBuffer=len(index),m_indexData__m_dataSize=len(b),**more);index+=b+bytes(-len(b)%4);return s
    square=body([(0,0,0),(1,0,0),(1,1,0),(0,1,0)],[(0,0,1)]*4,[(0,1),(1,1),(1,0),(0,0)],[(0,1,3,2)] if strip else [(0,1,2),(0,2,3)],[(1,1,1,1),(1,.5,0,1),(0,0,1,1),(.2,.4,.6,1)])
    ring=[(x,y,z) for y in (0,1,2) for x,z in ((-.2,-.2),(.2,-.2),(.2,.2),(-.2,.2))];sides=[f for r in (0,4) for k in range(4) for a,b in ((r+k,r+(k+1)%4),) for f in ((a,b,b+4),(a,b+4,a+4))]
    if bones:held=[(1.0,0,0,0)]*4+[(.5,.5,0,0)]*4+[(1.0,0,0,0)]*4,[(1,0,0,0)]*4+[(1,0,0,0)]*4+[(0,0,0,0)]*4
    tall=body(ring,[(x/math.hypot(x,z),0,z/math.hypot(x,z)) for x,y,z in ring],[(x+.5,y/2) for x,y,z in ring],sides,None,held if bones else None,1 if not bones else 0,((1,2),(0,1)) if bones else None)
    flat=c.add("PMesh",m_meshSegments=("to",square,1),m_defaultMaterials=("each",[mats[0]]));more={}
    if bones:
        # Three places in the skeleton, two of them hold vertices: the first is only there to hang the others on.
        m=[c.add("PMatrix4",m_elements=x) for x in (ONE,moved(0,-1,0))];n=[c.add("PString",m_buffer=x) for x in ("Armature","Lower","Upper")];s=[c.add("PSkeletonJointBounds",m_hierarchyMatrixIndex=i) for i in (1,2)];rest=[c.add("PMatrix4",m_elements=x) for x in (ONE,ONE,moved(0,1,0))]
        more={"m_skeletonMatrices":("to",m[0],2),"m_skeletonBounds":("to",s[0],2),"m_matrixNames":("to",n[0],3),"m_matrixParents":("list","i",[-1,0,1]),"m_defaultPose":("to",rest[0],3)}
    body_=c.add("PMesh",m_meshSegments=("to",tall,1),m_defaultMaterials=("each",mats[::-1]),**more);far=lambda:{"m_segmentContext":("to",c.add("PMeshInstanceSegmentContext"),1)} if heads else {}
    a=c.add("PMeshInstance",m_mesh=("to",flat,1),m_localToWorldMatrix=("to",w[1],1),**far());b=c.add("PMeshInstance",m_mesh=("to",body_,1),m_localToWorldMatrix=("to",w[2],1),**far())
    for t,n in ((flat,"own.dae#BoardShape"),(body_,"own.dae#PoleShape"),(mats[0],"own.dae#Plain"),(mats[1],"own.dae#Skin")):c.add("PAssetReference",m_id=n,m_asset=("to",t,1),m_assetType=("user","PClassDescriptor","PMaterial" if t in mats else "PMesh"))
    if moves:movement(c,b if bones else None)
    return c.make(index,vertex)
def rig(seed,*,bones=24,ways=(0,),heads=False,form=(2,0x13),points=60,keys=9):
    """A body of two parts on a tree of many bones, each bone turned and moved in its own way, each part with its own choice of bones in an order of its own, and a movement of every bone."""
    import random;r=random.Random(seed);c=Cluster(ways,FULL if heads else MODEL,numbered=heads);heads and c.ahead("PAssetReference");index=b"";vertex=b"";names_=[f"Bone {i}" for i in range(bones)];up=[-1]+[r.randrange(max(0,i-4),i) for i in range(1,bones)]
    def turned():
        v=[r.gauss(0,1) for _ in range(4)];n=math.sqrt(sum(x*x for x in v));return [x/n for x in v]
    def matrix(t,q,k):x,y,z,w=q;return [k*(1-2*(y*y+z*z)),k*2*(x*y+z*w),k*2*(x*z-y*w),0,k*2*(x*y-z*w),k*(1-2*(x*x+z*z)),k*2*(y*z+x*w),0,k*2*(x*z+y*w),k*2*(y*z-x*w),k*(1-2*(x*x+y*y)),0,*t,1.0]
    from reverseforge import gltf
    local=[matrix([r.uniform(-1,1) for _ in range(3)],turned(),r.choice((1,1,.5,1.25))) for _ in names_];world=[]
    for i,m in enumerate(local):world.append(m if up[i]<0 else gltf.times(world[up[i]],m))
    w=[c.add("PWorldMatrix") for _ in range(bones+1)];body=c.add("PNode",m_worldMatrix=("to",w[bones],1),m_localMatrix=ONE,m_name="Body");nodes=[]
    for i,n in enumerate(names_):nodes.append(c.add("PNode",m_parent=("to",body if up[i]<0 else nodes[up[i]],1),m_worldMatrix=("to",w[i],1),m_localMatrix=local[i],m_name=n))
    bound=sorted(r.sample(range(bones),bones-3));parts=[]
    for k in range(2):
        own=r.sample(range(len(bound)),len(bound)//2+k);at=[[r.uniform(-2,2) for _ in range(3)] for _ in range(points)];held=[(lambda some:(some,[x/sum(v) for x in v]))(r.sample(range(len(own)),4)) for _ in at for v in ([r.choice((0,1,2,5)) for _ in range(3)]+[1],)];first=None
        wk,jk=form;rows=[("SkinnableVertex",2,"3f",at),("SkinnableNormal",2,"3f",[(0,1.0,0)]*points),("ST",1,"2f",[(x,y) for x,y,_ in at]),("SkinWeights",3,"4f",[h[1] for h in held]) if wk==2 else ("SkinWeights",0x1b,"4B",[[round(255*x) for x in h[1]] for h in held]),("SkinIndices",jk,"4B" if jk==0x13 else "4H",[h[0] for h in held])]
        for use,kind,f,v in rows:
            s=c.add("PVertexStream",m_offset=0,m_renderDataType=("user","PRenderDataType",use),m_type=kind,m_streamSet=0);b=b"".join(struct.pack("<"+f,*x) for x in v);d=c.add("PDataBlock",m_stride=struct.calcsize("<"+f),m_elementCount=points,m_streams=("to",s,1),m_offsetInVertexBuffer=len(vertex),m_dataSize=len(b));first=first or d;vertex+=b+bytes(-len(b)%16)
        flat=[x for _ in range(points) for x in r.sample(range(points),3)];b=struct.pack(f"<{len(flat)}H",*flat);some=[c.add("PSkinBoneRemap",m_skeletonMatrixIndex=x,m_hierarchyMatrixIndex=bound[x]) for x in own]
        parts.append(dict(m_materialIndex=0,m_matrixIndex=-1,m_primitiveType=2,m_vertexData=("to",first,len(rows)),m_indexData__m_maximumIndex=points-1,m_indexData__m_elementCount=len(flat),m_indexData__m_type=12,m_indexData__m_offsetInIndexBuffer=len(index),m_indexData__m_dataSize=len(b),m_skinBones=("to",some[0],len(some))));index+=b+bytes(-len(b)%4)
    seg=[c.add("PMeshSegment",**x) for x in parts];bind=[c.add("PMatrix4",m_elements=gltf.back(world[i])) for i in bound];called=[c.add("PString",m_buffer=n) for n in names_];hold=[c.add("PSkeletonJointBounds",m_hierarchyMatrixIndex=i) for i in bound];rest=[c.add("PMatrix4",m_elements=m) for m in local];wear=c.add("PMaterial",m_parameterBuffer=("to",c.add("PParameterBuffer"),1))
    mesh=c.add("PMesh",m_meshSegments=("to",seg[0],2),m_defaultMaterials=("each",[wear]),m_skeletonMatrices=("to",bind[0],len(bind)),m_skeletonBounds=("to",hold[0],len(hold)),m_matrixNames=("to",called[0],bones),m_matrixParents=("list","i",up),m_defaultPose=("to",rest[0],bones))
    if heads:far=[c.add("PMeshInstanceSegmentContext") for _ in parts]
    b=c.add("PMeshInstance",m_mesh=("to",mesh,1),m_localToWorldMatrix=("to",w[bones],1),**({"m_segmentContext":("to",far[0],2)} if heads else {}))
    for t,n,k in ((mesh,"own.dae#RigShape","PMesh"),(wear,"own.dae#Plain","PMaterial")):c.add("PAssetReference",m_id=n,m_asset=("to",t,1),m_assetType=("user","PClassDescriptor",k))
    todo=[]
    for i in range(bones):
        t=sorted({0.0,2.0,*(round(r.uniform(0,2),3) for _ in range(r.randrange(keys)))});times=c.add("PAnimationChannelTimes",m_keyCount=len(t),m_timeKeys=("list","f",t))
        for kind,f in (("Rotation",turned),("Translation",lambda:[r.uniform(-1,1) for _ in range(3)]),("Scale",lambda:[r.choice((.5,1,2)) for _ in range(3)]))[:1+i%3]:todo.append(dict(m_name="m_currentPose",m_index=i,m_instanceObjectType=("user","PClassDescriptor","PMeshInstance"),m_instanceObject=("to",b,1),m_keyType=("user","PAnimationKeyDataType",kind),m_interp=2 if r.random()<.2 else 0,m_keyCount=len(t),m_times=("to",times,1),m_valueKeys=("list","f",[x for _ in t for x in f()])))
    a=[c.add("PAnimationChannel",**x) for x in todo];still=c.add("PAnimationConstantChannel",m_name="Body",m_keyType=("user","PAnimationKeyDataType","Translation"),m_value=[1,2,3,0])
    clip=c.add("PAnimationClip",m_channels=("to",a[0],len(a)),m_constantChannels=("to",still,1),m_constantChannelStartTime=0.0,m_constantChannelEndTime=2.0);c.add("PAnimationSet",m_animationClips=("each",[clip]));c.add("PAssetReference",m_id="own.dae#All",m_asset=("to",clip,1),m_assetType=("user","PClassDescriptor","PAnimationClip"));return c.make(index,vertex)
def movement(c,instance=None,name="own.dae#Wave"):
    times=[c.add("PAnimationChannelTimes",m_keyCount=len(t),m_timeKeys=("list","f",t)) for t in ((0,.5,1.0,2.0),(0,2.0))];turn=lambda d:(0,0,math.sin(math.radians(d)/2),math.cos(math.radians(d)/2));flat=lambda rows:[x for r in rows for x in r]
    far={"m_instanceObjectType":("user","PClassDescriptor","PNode")};bone=far if instance is None else {"m_instanceObjectType":("user","PClassDescriptor","PMeshInstance"),"m_instanceObject":("to",instance,1),"m_index":2};key=lambda k:("user","PAnimationKeyDataType",k)
    a=c.add("PAnimationChannel",m_name="Upper" if instance is None else "m_currentPose",m_keyType=key("Rotation"),m_interp=0,m_keyCount=4,m_times=("to",times[0],1),m_valueKeys=("list","f",flat(map(turn,(0,40,-20,0)))),**bone);c.add("PAnimationChannel",m_name="Board",m_keyType=key("Translation"),m_interp=2,m_keyCount=2,m_times=("to",times[1],1),m_valueKeys=("list","f",[2,0,0,3,0,0]),**far);c.add("PAnimationChannel",m_name="Board",m_keyType=key("Visibility"),m_interp=2,m_keyCount=2,m_times=("to",times[1],1),m_valueKeys=("list","f",[1,0]),**far)
    s=c.add("PAnimationConstantChannel",m_name="Pole",m_keyType=key("Scale"),m_value=[1,1,1,0]);clip=c.add("PAnimationClip",m_channels=("to",a,3),m_constantChannels=("to",s,1),m_constantChannelStartTime=0.0,m_constantChannelEndTime=2.0);c.add("PAnimationSet",m_animationClips=("each",[clip]));c.add("PAssetReference",m_id=name,m_asset=("to",clip,1),m_assetType=("user","PClassDescriptor","PAnimationClip"))
