"""Textures of REDengine 4 (.xbm, a CBitmapTexture in a CR2W file): found, taken out as a DDS, and put back, also in another size.

The resource says its format by two names (how it is compressed, and what a pixel is when it is not), and tells for each level where it lies in the one buffer, how long a row is and
how large the level is. Nothing is taken on trust: every level has to have exactly the size that format, width and height give, one behind the other, up to the end of the buffer.
The first row of the pixels is the bottom one of the picture, as in Unity: a .png gets turned on its way out and in, a .dds stays as the game keeps it.
What the file leaves out has the value that the engine gives it (no compression, colours of 8 bits). Which name is which format was held against WolvenKit (scripts/pilot-red.py)."""
import struct
from . import cr2w
from .cr2w import Node
from .uetex import header

# name of the compression -> (bytes of a block, name in dds.py or None, DXGI number, the same for sRGB, what Microsoft calls it)
PACKED={"TCM_DXTNoAlpha":(8,"bc1",71,72,"BC1"),"TCM_DXTAlpha":(16,"bc3",77,78,"BC3"),"TCM_QualityR":(8,"bc4",80,80,"BC4"),"TCM_QualityRG":(16,"bc5",83,83,"BC5"),"TCM_Normalmap":(16,"bc5",83,83,"BC5"),"TCM_QualityColor":(16,"bc7",98,99,"BC7"),"TCM_HalfHDR_Unsigned":(16,None,95,95,"BC6H")}
# name of the pixel -> (bytes, name in dds.py or None, DXGI number, the same for sRGB, what Microsoft calls it)
PLAIN={"TRF_TrueColor":(4,"rgba8",28,29,"RGBA8"),"TRF_Grayscale":(1,None,61,61,"R8"),"TRF_HDRHalf":(8,None,10,10,"RGBA16F"),"TRF_HDRFloat":(16,None,2,2,"RGBA32F")}
ODD="This texture of REDengine is kept in a way that is not handled here"
def _form(f):
    """(what stands in PACKED or PLAIN, whether it is a block format, whether its colours are sRGB)"""
    root=f.objects[0];how=root.get("setup","compression",default="TCM_None");raw=root.get("setup","rawFormat",default="TRF_TrueColor");gamma=bool(root.get("setup","isGamma",default=False))
    if how!="TCM_None":
        if how not in PACKED:raise ValueError(f"{ODD} ({how})"[:200])
        return PACKED[how],True,gamma
    if raw not in PLAIN:raise ValueError(f"{ODD} ({raw})"[:200])
    return PLAIN[raw],False,gamma
def _level(form,blocks,w,h):
    """(bytes of a row, bytes of the level)"""
    if blocks:row=(w+3)//4*form[0];return row,row*((h+3)//4)
    return w*form[0],w*h*form[0]
def _blob(f):
    if not f.objects or f.objects[0].type!="CBitmapTexture" or f.objects[0].kind!="class":raise ValueError("This resource of REDengine is no texture")
    at=f.objects[0].get("renderTextureResource","renderResourceBlobPC");blob=f.objects[at] if at is not None and at<len(f.objects) else None
    if blob is None or blob.kind!="class" or blob.type!="rendRenderTextureBlobPC":raise ValueError(ODD)
    return blob
def find(f):
    """Where the texture lies in a cr2w.File. Everything is held against the rest before it is believed."""
    try:return _find(f)
    except (TypeError,AttributeError,KeyError) as e:raise ValueError(ODD) from e  # a value of another kind than the engine writes there
def _find(f):
    blob=_blob(f);form,blocks,gamma=_form(f);h=blob["header"] if "header" in blob.v else None;g=lambda *p,d=0:blob.get("header",*p,default=d)
    if h is None or h.kind!="class" or g("mipMapInfo") is None:raise ValueError(ODD)
    w,high=g("sizeInfo","width",d=1),g("sizeInfo","height",d=1);mips=g("textureInfo","mipCount",d=0);kind=g("textureInfo","type",d="TEXTYPE_2D")
    if kind!="TEXTYPE_2D" or g("textureInfo","sliceCount",d=0)!=1 or g("sizeInfo","depth",d=1)!=1:raise ValueError(f"{ODD}: it is no single picture")
    at=blob.get("textureData");size=g("textureInfo","textureDataSize");levels=[];to=0
    listed=blob["header"]["mipMapInfo"]
    if at is None or at>=len(f.buffers) or listed.kind!="list" or len(listed.v)!=mips or not 0<mips<=max(w,high).bit_length() or (f.objects[0].get("width",default=w),f.objects[0].get("height",default=high))!=(w,high):raise ValueError(ODD)
    for i,x in enumerate(listed.v):
        a,b=max(1,w>>i),max(1,high>>i);row,n=_level(form,blocks,a,b);o=x.get("placement","offset",default=0)
        if (x.get("layout","rowPitch",default=0),x.get("layout","slicePitch",default=0),x.get("placement","size",default=0))!=(row,n,n) or o!=to:raise ValueError(ODD)
        levels.append((o,n,a,b));to+=n
    if size!=to or g("textureInfo","sliceSize")!=to or f.buffers[at][2]!=to:raise ValueError(ODD)
    return {"format":form[4],"form":form,"blocks":blocks,"srgb":gamma,"width":w,"height":high,"levels":levels,"buffer":at}
def dds(f):
    """The texture as a DDS with all its levels."""
    t=find(f);f.unpacked();form=t["form"];b=f.buffers[t["buffer"]][1]
    if b is None or len(b)!=t["levels"][-1][0]+t["levels"][-1][1]:raise ValueError("The pixels of this texture are not in this file")
    return header(form[3 if t["srgb"] else 2],t["width"],t["height"],len(t["levels"]),t["levels"][0][1] if t["blocks"] else t["width"]*form[0],t["blocks"])+b
def _class(type,**v):return Node(type,"class",v)
def put(f,new):
    """The resource with the pixels of a DDS of the same format. Another size or number of levels is written into every place that tells it."""
    t=find(f);f.unpacked();form=t["form"]
    if new[:4]!=b"DDS " or len(new)<128:raise ValueError("Expected a .dds")
    code=new[84:88];ten=code==b"DX10" and len(new)>=148;what=struct.unpack_from("<I",new,128)[0] if ten else {b"DXT1":71,b"DXT5":77,b"ATI1":80,b"BC4U":80,b"ATI2":83,b"BC5U":83}.get(code)
    if what not in form[2:4]:raise ValueError(f"The new texture has another format than the old one ({form[4]})")
    if ten and ((d:=struct.unpack_from("<3I",new,132))[::2]!=(3,1) or d[1]&4) or struct.unpack_from("<I",new,112)[0]&0x200200:raise ValueError("Only a single picture can be put into this texture")
    high,w=struct.unpack_from("<II",new,12);mips=max(1,struct.unpack_from("<I",new,28)[0]);b=new[148 if ten else 128:]
    if not 0<w<=16384 or not 0<high<=16384 or mips>max(w,high).bit_length():raise ValueError("The sizes of this texture are not possible")
    if t["blocks"] and (w%4 or high%4):raise ValueError("The width and height of a compressed texture have to be multiples of 4")
    rows=[];to=0;blob=_blob(f);head=blob["header"];u=lambda v:Node("Uint32","number",v)
    for i in range(mips):
        row,n=_level(form,t["blocks"],max(1,w>>i),max(1,high>>i))
        place=_class("rendRenderTextureBlobPlacement",**({"offset":u(to)} if to else {}),size=u(n))
        rows.append(_class("rendRenderTextureBlobMipMapInfo",layout=_class("rendRenderTextureBlobMemoryLayout",rowPitch=u(row),slicePitch=u(n)),placement=place));to+=n
    if len(b)!=to:raise ValueError("This .dds is shorter or longer than its header says")
    f.buffers[t["buffer"]][1:]=[b,to]
    if (w,high,mips)!=(t["width"],t["height"],len(t["levels"])):
        head["mipMapInfo"].v=rows
        for node,name,v in ((f.objects[0],"width",w),(f.objects[0],"height",high),(head["sizeInfo"],"width",w),(head["sizeInfo"],"height",high),(head["textureInfo"],"textureDataSize",to),(head["textureInfo"],"sliceSize",to),(head["textureInfo"],"mipCount",mips)):
            # A value of 1 is the one that the file may leave out.
            if name in node.v:node.v[name].v=v
            elif v!=1:raise ValueError(ODD)
    find(f);return f
def what(f):
    """For a list: format, size and levels, or only that it is a texture."""
    try:t=find(f)
    except ValueError as e:return {"note":str(e)}
    from .creation import FORMATS
    return {"format":FORMATS.get(t["form"][3 if t["srgb"] else 2],t["format"]),"width":t["width"],"height":t["height"],"mips":len(t["levels"]),"cube":False}
