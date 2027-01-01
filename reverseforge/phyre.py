"""Files of PhyreEngine (.phyre), as Final Fantasy X/X-2 HD and XII keep their textures inside a VBF: what lies in them, and a texture taken out as a DDS and put back, also in another size.

A file tells its own classes, with the name, place and size of each field, so a texture is found by names and not by fixed places. Behind them come the objects, the tables that bind them
together, and at the end the pixels. Only files for DirectX 11 on a computer are read: the ones of consoles lay out their pixels in another way.
Whether the first row of a texture is the upper or the lower one differs from game to game, and the file does not tell. So a picture comes as it is kept, and goes back the same way.

The layout was learned from three descriptions under the MIT licence: smbedit (AxBolduc), ed8pkg2glb (uyjulian) and pc-secretofmana-doc (vs-sr-dev). No code of theirs is used. How the
size of the pixels is told differs between games too: the whole chain of levels, or the first level alone. What a file does, stays."""
import struct
from .uetex import header

MAGIC=b"RYHP";MOST=100_000
# name -> (bytes of a block or of a pixel, whether blocks, DXGI number, what Microsoft calls it)
FORMATS={"DXT1":(8,True,71,"BC1"),"DXT3":(16,True,74,"BC2"),"DXT5":(16,True,77,"BC3"),"BC4":(8,True,80,"BC4"),"BC5":(16,True,83,"BC5"),"BC7":(16,True,98,"BC7"),"RGBA8":(4,False,28,"RGBA8"),"ARGB8":(4,False,28,"RGBA8"),"L8":(1,False,61,"R8"),"A8":(1,False,65,"A8")}
SAME={71:{71,72,b"DXT1"},74:{74,75,b"DXT3"},77:{77,78,b"DXT5"},80:{80,b"ATI1",b"BC4U"},83:{83,b"ATI2",b"BC5U"},98:{98,99},28:{28,29},61:{61},65:{65}}
# the numbers of the header, behind the four letters
HEAD=("size","classes_size","platform","lists","array_size","arrays","pointer_size","pointers","pointer_array_size","pointer_arrays","in_arrays","users","user_size","data_size","head_objects","head_children","physics","index_bytes","vertex_bytes","texture_bytes")
ODD="This file of PhyreEngine is kept in a way that is not handled here"
def _chain(form,w,h,n):
    size,blocks=FORMATS[form][:2];out=0
    for i in range(n):a,b=max(1,w>>i),max(1,h>>i);out+=size*((a+3)//4)*((b+3)//4) if blocks else size*a*b
    return out
class File:
    """The parts of a file. bytes() puts them together again."""
    def __init__(self,b):
        b=bytes(b)
        if b[:4]!=MAGIC:raise ValueError("This is a file of PhyreEngine for a console, which is not read here" if b[:4]==b"PHYR" else "This is no file of PhyreEngine")
        try:self._read(b)
        except (struct.error,IndexError) as e:raise ValueError("This file of PhyreEngine is damaged") from e
    def _read(self,b):
        h=self.head=dict(zip(HEAD,struct.unpack_from("<20I",b,4)));self.platform=b[12:16][::-1].decode("latin-1")
        if self.platform!="DX11":raise ValueError(f"This file of PhyreEngine is made for another system ({self.platform!r}), and is not read here")
        if h["size"]!=84 or max(h["lists"],h["users"],h["head_objects"],h["head_children"])>MOST:raise ValueError(ODD)
        at=84
        def take(n):
            nonlocal at
            if at+n>len(b):raise ValueError("This file of PhyreEngine is damaged")
            at+=n;return b[at-n:at]
        self.names=take(h["classes_size"]);self._classes();rows=[list(struct.unpack("<9I",take(36))) for _ in range(h["lists"])];self.lists=[]
        for r in rows:
            if not 0<r[0]<=len(self.classes) or r[3]+r[4]>r[2]:raise ValueError("This file of PhyreEngine is damaged")
            self.lists.append([r,bytearray(take(r[2]))])
        if sum(r[2] for r in rows)!=h["data_size"]:raise ValueError("This file of PhyreEngine is damaged")
        text=take(h["user_size"]);self.users=[]
        for _ in range(h["users"]):
            kind,n,o=struct.unpack("<3I",take(12))
            if o+n>len(text):raise ValueError("This file of PhyreEngine is damaged")
            self.users.append([kind,n,o])
        self.text=text;self.tables=take(4*h["head_objects"]+16*h["head_children"]+h["pointer_array_size"]+h["pointer_size"]+h["array_size"]);self.pixels=b[at:]
    def _classes(self):
        b=self.names;mark,size,types,classes,fields,text,_,more=struct.unpack_from("<8I",b)
        if mark!=0x01020304 or max(types,classes,fields)>MOST or 32+4*types+36*classes+24*fields+text+more!=size or size!=len(b):raise ValueError(ODD)
        at=32+4*types;words=b[32+4*types+36*classes+24*fields:][:text]
        def name(o):
            end=words.find(b"\0",o)
            if o>=len(words) or end<0:raise ValueError("This file of PhyreEngine is damaged")
            return words[o:end].decode("latin-1")
        self.types=[name(o) for o in struct.unpack_from(f"<{types}I",b,32)];self.classes=[];n=0;rows=at+36*classes
        for i in range(classes):
            up,packed,called,count=struct.unpack_from("<4I",b,at+36*i)
            if n+count>fields or up>classes:raise ValueError("This file of PhyreEngine is damaged")
            mine={}
            for j in range(n,n+count):o,kind,place,size_=struct.unpack_from("<4I",b,rows+24*j);mine[name(o)]=(place,size_)
            n+=count;self.classes.append((name(called),up,packed&0xffff,mine))
    def fields(self,number):
        """{name: (place, size)} of a class, with the ones of the classes that it is built on."""
        out={};seen=set()
        while number and number not in seen:seen.add(number);_,up,_,mine=self.classes[number-1];out={**mine,**out};number=up
        return out
    def holds(self):
        """{class: how many objects of it}"""
        out={}
        for r,_ in self.lists:k=self.classes[r[0]-1][0];out[k]=out.get(k,0)+r[1]
        return out
    def said(self,i):_,n,o=self.users[i];return self.text[o:o+n].split(b"\0",1)[0].decode("latin-1")
    def kind(self,i):
        """The name of the type of one of the texts behind the objects."""
        k=self.users[i][0];n=len(self.types);return self.types[k] if k<n else self.classes[k-n-1][0] if 0<=k-n-1<len(self.classes) else ""
    def __bytes__(self):return MAGIC+struct.pack("<20I",*(self.head[k] for k in HEAD))+self.names+b"".join(struct.pack("<9I",*r) for r,_ in self.lists)+b"".join(bytes(d) for _,d in self.lists)+self.text+b"".join(struct.pack("<3I",*u) for u in self.users)+self.tables+self.pixels
def find(f):
    """Where the one texture of a file lies, and what it is. The size that format, width, height and levels give has to be the size of what is there."""
    mine=[(r,d) for r,d in f.lists if f.classes[r[0]-1][0]=="PTexture2D"]
    if sum(r[1] for r,_ in mine)!=1:raise ValueError("This file of PhyreEngine holds no single flat texture")
    r,d=next(x for x in mine if x[0][1]);fields=f.fields(r[0]);place={}
    for k in ("m_width","m_height","m_mipmapCount","m_maxMipLevel"):
        if k not in fields or fields[k][1]!=4 or fields[k][0]+4>r[3]:raise ValueError(ODD)
        place[k]=fields[k][0]
    said=[i for i in range(len(f.users)) if f.kind(i)=="PTextureFormatBase"];form=f.said(said[0]) if len(said)==1 else None
    if form not in FORMATS:raise ValueError("The format of this texture is not handled here"+(f" ({form[:30]})" if form else ""))
    w,h,more,last=(struct.unpack_from("<I",d,place[k])[0] for k in ("m_width","m_height","m_mipmapCount","m_maxMipLevel"));n=more+1
    if not 0<w<=16384 or not 0<h<=16384 or n>max(w,h).bit_length() or _chain(form,w,h,n)!=len(f.pixels):raise ValueError(ODD)
    return {"format":form,"width":w,"height":h,"levels":n,"place":place,"data":d,"last":last}
def dds(f):
    """The texture as a DDS with all its levels."""
    t=find(f);size,blocks,number,_=FORMATS[t["format"]];b=f.pixels;return header(number,t["width"],t["height"],t["levels"],_chain(t["format"],t["width"],t["height"],1) if blocks else t["width"]*size,blocks)+(_swap(b) if t["format"]=="ARGB8" else b)
def _swap(b):b=bytearray(b);b[0::4],b[2::4]=b[2::4],b[0::4];return bytes(b)
def put(f,new):
    """The file with the pixels of a DDS of the same format. Another size or number of levels is written into every place that tells it."""
    t=find(f);form=t["format"];number=FORMATS[form][2]
    if new[:4]!=b"DDS " or len(new)<128:raise ValueError("Expected a .dds")
    code=new[84:88];ten=code==b"DX10" and len(new)>=148;what=struct.unpack_from("<I",new,128)[0] if ten else code
    if what not in SAME[number]:raise ValueError(f"The new texture has another format than the old one ({FORMATS[form][3]})")
    if ten and ((x:=struct.unpack_from("<3I",new,132))[::2]!=(3,1) or x[1]&4) or struct.unpack_from("<I",new,112)[0]&0x200200:raise ValueError("Only a single picture can be put into this texture")
    h,w=struct.unpack_from("<II",new,12);n=max(1,struct.unpack_from("<I",new,28)[0]);b=new[148 if ten else 128:];old=t["width"],t["height"],t["levels"]
    if not 0<w<=16384 or not 0<h<=16384 or n>max(w,h).bit_length():raise ValueError("The sizes of this texture are not possible")
    if FORMATS[form][1] and (w%4 or h%4) and (w,h)!=old[:2]:raise ValueError("The width and height of a compressed texture have to be multiples of 4")
    if len(b)!=_chain(form,w,h,n):raise ValueError("This .dds is shorter or longer than its header says")
    if (w,h,n)!=old:
        last=lambda w,h,n:n-1 if n>1 else max(w,h).bit_length()-1;told=f.head["texture_bytes"];ways=[m for m in (lambda *x:_chain(form,*x),lambda w,h,n:_chain(form,w,h,1)) if m(*old)==told]
        if not ways or t["last"]!=last(*old):raise ValueError("This texture tells its size in a way that is not known here, so its size and levels have to stay")
        if len(ways)==2 and n>1:raise ValueError("This texture has one level, and the file does not show how it would tell the size of several. Put in a texture with one level")
        f.head["texture_bytes"]=ways[0](w,h,n)
        for k,v in (("m_width",w),("m_height",h),("m_mipmapCount",n-1),("m_maxMipLevel",last(w,h,n))):struct.pack_into("<I",t["data"],t["place"][k],v)
    f.pixels=_swap(b) if form=="ARGB8" else bytes(b);find(f);return f
def what(b):
    """For a list: what the file is, by the objects that it holds."""
    try:f=File(b)
    except ValueError as e:return {"what":"file of PhyreEngine","by":"its first bytes","note":str(e)}
    has=f.holds();by="the classes that the file tells"
    if has.get("PTexture2D")==1 and "PMesh" not in has:
        from .creation import FORMATS as C
        try:t=find(f);return {"what":"texture","by":by,"format":C.get(FORMATS[t["format"]][2],FORMATS[t["format"]][3]),"width":t["width"],"height":t["height"],"mips":t["levels"],"cube":False}
        except ValueError as e:return {"what":"texture","by":by,"note":str(e)}
    kind=next((w for k,w in (("PMesh","model"),("PAnimationClip","movement"),("PAnimationSet","movement"),("PEffect","shader"),("PMaterial","material")) if has.get(k)),"file of PhyreEngine")
    return {"what":kind,"by":by,"objects":dict(sorted(has.items(),key=lambda x:(-x[1],x[0]))[:20])}
