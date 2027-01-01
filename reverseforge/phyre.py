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
SAMPLER={66,67,68,77,78,81,82,83}  # the kinds of parameters of a shader that are textures
ODD="This file of PhyreEngine is kept in a way that is not handled here"
def _chain(form,w,h,n):
    size,blocks=FORMATS[form][:2];out=0
    for i in range(n):a,b=max(1,w>>i),max(1,h>>i);out+=size*((a+3)//4)*((b+3)//4) if blocks else size*a*b
    return out
def _leb(v):
    out=bytearray()
    while v>127:out.append(v&127|128);v>>=7
    return bytes(out+bytes([v]))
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
            if not 0<r[0]<=len(self.classes) or r[3]+r[4]>r[2] or r[1]>1 and r[1]*max(1,self.classes[r[0]-1][2])>r[3]:raise ValueError("This file of PhyreEngine is damaged")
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
        self.types=[name(o) for o in struct.unpack_from(f"<{types}I",b,32)];self.classes=[];self.places=[];n=0;rows=at+36*classes
        for i in range(classes):
            up,packed,called,count=struct.unpack_from("<4I",b,at+36*i)
            if n+count>fields or up>classes:raise ValueError("This file of PhyreEngine is damaged")
            mine={}
            for j in range(n,n+count):o,kind,place,size_=struct.unpack_from("<4I",b,rows+24*j);mine[name(o)]=(place,size_,kind);self.places.append(place)
            n+=count;self.classes.append((name(called),up,packed&0xffff,mine))
    def fields(self,number):
        """{name: (place, size, number of its type)} of a class, with the ones of the classes that it is built on."""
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
        return self.called(self.users[i][0])
    def called(self,k):n=len(self.types);return self.types[k] if k<n else self.classes[k-n-1][0] if 0<=k-n-1<len(self.classes) else ""
    def links(self):
        """What the tables behind the objects bind: ({(list, object): [(place in it, step in a list of pointers, target)]}, {(list, object): [(place, how many or None for a text, where among the
        lists behind the objects)]}). A target is (list, object, how many of them) or the number of a text. The two descriptions of the tables differ in one thing, the numbers of objects in a list of
        256 and more, so the second is tried when the first does not come out even."""
        if self._links is None:
            try:self._links=self._bind(256)
            except (IndexError,ValueError):
                try:self._links=self._bind(255)
                except (IndexError,ValueError) as e:raise ValueError(f"{ODD} (its tables)") from e
        return self._links
    _links=None
    def _bind(self,small):
        h=self.head;b=self.tables[4*h["head_objects"]+16*h["head_children"]:];at=h["pointer_array_size"];parts=b[:at],b[at:at+h["pointer_size"]],b[at+h["pointer_size"]:];lists,pointers,arrays={},{},{};left=[2_000_000];self._groups=[]
        for b,column,out in zip(parts,(8,7,6),(lists,pointers,arrays)):
            p=0
            def num():
                nonlocal p
                v=s=0
                while True:
                    x=b[p];p+=1;v|=(x&127)<<s;s+=7
                    if x<128:return v
                    if s>35:raise ValueError("damaged")
            def one():
                nonlocal p
                if n>small:return num()
                p+=1;return b[p-1]
            def bits():
                nonlocal p
                x=b[p:p+(n+7)//8];p+=(n+7)//8;return [i for i in range(n) if x[i//8]>>i%8&1]
            def who(k):
                if k==0:return range(n)
                if k==2:return [one() for _ in range(num())]
                if k==3:no={one() for _ in range(num())};return [i for i in range(n) if i not in no]
                if k==4:return bits()
                if k==6:
                    a,s,c=(num(),num(),num()) if small==255 else (one(),one(),one())
                    if c>n:raise ValueError("damaged")
                    return range(a,a+s*c,s) if s else [a]*c
                raise ValueError("damaged")
            def entry():
                if column!=7:return None if column==6 and way&8 else num(),num()
                user=0 if way&16 else num()
                if user:to=user-1;step=0 if way&8 else num();return to,step
                i=num();l=shared if way&32 else num();0 if way&64 else num();c=1 if way&8 else num();return (l,i,1),c
            for number,(r,_) in enumerate(self.lists):
                n,todo=r[1],r[column]
                while todo>0:
                    start=p;way=b[p];p+=1;place=num();lead=b[start+1:p];place=place>>1 if place&1 else self.places[place>>1];shared=num() if column==7 and way&32 else None;kind=way&7;got=[]
                    if kind==5:
                        for _ in range(num()):i=num() if n>1 else 0;got.append(((i,),entry()))
                    elif kind==1:
                        done=0
                        while done<n:k=b[p];p+=1;e=entry();some=who(2 if k==5 else k);done+=n if k==3 else len(some) or n+1;got.append((some,e))
                        if done>n and k!=3:raise ValueError("damaged")
                    else:
                        for i in who(kind):got.append(((i,),entry()))
                    for some,e in got:
                        todo-=len(some);left[0]-=len(some)
                        if left[0]<0 or any(i>=n for i in some):raise ValueError("damaged")
                        for i in some:out.setdefault((number,i),[]).append((place,*e))
                    if not got:raise ValueError("damaged")
                    if column==6:self._groups.append([start,p,number,place,way,lead,got])
                if todo:raise ValueError("damaged")
            if p!=len(b):raise ValueError("damaged")
        # The number behind a pointer is its step in a list of pointers, or how many objects it leads to.
        out={}
        for k,rows in pointers.items():
            many={p for p,_,_ in lists.get(k,())};out[k]=[]
            for place,to,c in rows:
                inside=place in many
                if isinstance(to,tuple):
                    to=(*to[:2],1 if inside else c or 1)  # 0: the step of a single one whose neighbours have lists
                    if to[0]>=len(self.lists) or to[1]+to[2]>self.lists[to[0]][0][1]:raise ValueError("damaged")
                elif to>=len(self.users):raise ValueError("damaged")
                out[k].append((place,c if inside else 0,to))
        return out,arrays
    def relist(self,t,name,count,b):
        """Gives a list of numbers behind an object other numbers, also more of them. What fits goes to the old place, more goes behind the data of its class, and the table that binds it follows."""
        old=t.behind(name);w=t.where(name)
        if old is None or not old[0] or len(b)%count:raise ValueError(ODD)
        row,data=self.lists[t.i];step=len(b)//count;at=old[1]
        if count>old[0] or sum(x[1:]==(old[0],old[1]-row[3]) for (i,_),v in self.links()[1].items() if i==t.i for x in v)>1:  # another object that leads to the same numbers keeps them
            data.extend(bytes(-len(data)%16));at=len(data);data.extend(b);data.extend(bytes(-len(data)%16));self.head["data_size"]+=len(data)-row[2];row[2]=len(data);row[4]=row[2]-row[3]
        else:data[at:at+len(b)]=b
        if (count,at)!=old:
            g=next(g for g in self._groups if g[2]==t.i and w[0]<=g[3]<w[0]+w[1] and any(t.j in some for some,_ in g[6]) and not g[4]&8);start,end,_,place,way,lead,got=g
            rows=sorted((i,(count,at-row[3]) if i==t.j else e) for some,e in got for i in some);new=bytes([way&0xf8|5])+lead+_leb(len(rows))+b"".join((_leb(i) if row[1]>1 else b"")+_leb(e[0])+_leb(e[1]) for i,e in rows)
            h=self.head;far=4*h["head_objects"]+16*h["head_children"]+h["pointer_array_size"]+h["pointer_size"];self.tables=self.tables[:far+start]+new+self.tables[far+end:];h["array_size"]+=len(new)-(end-start);self._links=None
            # The object tells the length itself too, in front of the place of its list.
            if w[1]>=5 and struct.unpack_from("<I",t.data,t.at+w[0])[0]==old[0]:struct.pack_into("<I",t.data,t.at+w[0],count)
    def all(self,name):
        """Every object of a class, or of one that is built on it."""
        good={i+1 for i,(n,*_) in enumerate(self.classes) if n==name}
        for _ in self.classes:
            more={i+1 for i,(_,up,*_) in enumerate(self.classes) if up in good}-good
            if not more:break
            good|=more
        return [Thing(self,i,j) for i,(r,_) in enumerate(self.lists) if r[0] in good for j in range(r[1])]
    def __bytes__(self):return MAGIC+struct.pack("<20I",*(self.head[k] for k in HEAD))+self.names+b"".join(struct.pack("<9I",*r) for r,_ in self.lists)+b"".join(bytes(d) for _,d in self.lists)+self.text+b"".join(struct.pack("<3I",*u) for u in self.users)+self.tables+self.pixels
NUMBERS={"PUInt8":"B","PBool":"B","bool":"B","PInt8":"b","PUInt16":"H","PInt16":"h","PUInt32":"I","PInt32":"i","float":"f","PFloat":"f"}
class Thing:
    """One object, or a part of one, with its fields by name: "m_indexData.m_dataSize" is the field of a field. A pointer, a list or a text lies somewhere within the bytes of its field."""
    def __init__(self,f,i,j,cls=None,at=None,size=None,row=True):
        self.f=f;self.i=i;self.j=j;r,self.data=f.lists[i];self.cls=cls or r[0];step=f.classes[self.cls-1][2] if r[1]>1 else r[3];self.at=j*step if at is None else at;self.size=size or step;self.row=row
        if self.at+self.size>len(self.data):raise ValueError(ODD)
    key=property(lambda s:(s.i,s.j,s.at));name=property(lambda s:s.f.classes[s.cls-1][0])
    def __eq__(self,o):return isinstance(o,Thing) and self.key==o.key
    def __hash__(self):return hash(self.key)
    def where(self,name):
        """(place in the object, size, number of the type) or None."""
        at,cls,x=0,self.cls,None
        for k in name.split("."):
            x=self.f.fields(cls).get(k) if cls else None
            if x is None:return None
            at+=x[0];cls=max(0,x[2]-len(self.f.types))
        if at+x[1]>self.size:raise ValueError(ODD)
        return at,x[1],x[2]
    def raw(self,name):
        w=self.where(name)
        if w is None:raise ValueError(f"{ODD} ({self.name} has no {name})")
        return bytes(self.data[self.at+w[0]:self.at+w[0]+w[1]])
    def get(self,name,default=None):
        """A number, or several of them."""
        w=self.where(name)
        if w is None:
            if default is None:raise ValueError(f"{ODD} ({self.name} has no {name})")
            return default
        form=NUMBERS.get(self.f.called(w[2])) or {1:"B",2:"H",4:"I"}.get(w[1]);b=self.raw(name)
        if form is None or len(b)%struct.calcsize(form):raise ValueError(f"{ODD} ({self.name}.{name})")
        v=struct.unpack(f"<{len(b)//struct.calcsize(form)}{form}",b);return v[0] if len(v)==1 else v
    def set(self,name,v):
        """Writes one number."""
        w=self.where(name);form=NUMBERS.get(self.f.called(w[2])) or {1:"B",2:"H",4:"I"}.get(w[1])
        if form is None or struct.calcsize(form)!=w[1]:raise ValueError(f"{ODD} ({self.name}.{name})")
        struct.pack_into("<"+form,self.data,self.at+w[0],v)
    def _of(self,name,table):
        w=self.where(name)
        if w is None or not self.row:return []
        return [x for x in self.f.links()[table].get((self.i,self.j),()) if w[0]<=x[0]<w[0]+w[1]]
    def to(self,name):
        """The objects that a field leads to, in their order."""
        return [Thing(self.f,t[0],t[1]+k) for _,_,t in sorted((x for x in self._of(name,0) if isinstance(x[2],tuple)),key=lambda x:x[1]) for k in range(t[2])]
    def user(self,name):
        """The text that a field is bound to, such as what a stream of vertices is for."""
        return next((self.f.said(t) for _,_,t in self._of(name,0) if isinstance(t,int)),None)
    def behind(self,name):
        """(how many, where in the data of the list) of a list kept behind the objects, or None."""
        x=next((x for x in self._of(name,1) if x[1] is not None),None);return None if x is None else (x[1],self.f.lists[self.i][0][3]+x[2])
    def text(self,name):
        x=next((x for x in self._of(name,1) if x[1] is None),None)
        if x is None:return None
        at=self.f.lists[self.i][0][3]+x[2];end=self.data.find(b"\0",at)
        if at>len(self.data) or end<0:raise ValueError("This file of PhyreEngine is damaged")
        return bytes(self.data[at:end]).decode("utf-8","replace")
    def many(self,name,form):
        """The numbers of a list. () when it is empty."""
        x=self.behind(name);size=struct.calcsize(form)
        if x is None:return ()
        if x[1]+x[0]*size>len(self.data):raise ValueError("This file of PhyreEngine is damaged")
        return struct.unpack_from(f"<{x[0]}{form}",self.data,x[1])
    def items(self,name):
        """The things of a list: objects that it leads to, or ones that are kept behind the objects as they are."""
        if t:=self.to(name):return t
        x=self.behind(name);w=self.where(name)
        if x is None:return []
        if x[0]>len(self.data)-x[1]:raise ValueError("This file of PhyreEngine is damaged")
        kind=self.f.called(w[2]);inner=kind[kind.find("<")+1:kind.rfind(">")].split(",")[0].strip();cls=next((i+1 for i,c in enumerate(self.f.classes) if c[0]==inner),None)
        if cls is None:raise ValueError(f"{ODD} ({self.name}.{name})")
        size=self.f.classes[cls-1][2];return [Thing(self.f,self.i,self.j,cls,x[1]+k*size,size,False) for k in range(x[0])]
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
def finder(paths):
    """A search for the file that a model names. It names the texture as its maker had it (own/picture.dds), and the package keeps it with .phyre behind and perhaps folders before. None when no file
    fits, or more than one."""
    plain=lambda x:x.replace("\\","/").lower();by={}
    for p in paths:
        if (q:=plain(p)).endswith(".phyre"):by.setdefault(q.rsplit("/",1)[-1],[]).append((q,p))
    def find(name):
        n=plain(name).lstrip("/");n=n if n.endswith(".phyre") else n+".phyre";good=[p for q,p in by.get(n.rsplit("/",1)[-1],()) if q==n or q.endswith("/"+n)];return good[0] if len(good)==1 else None
    return find
def named(f):
    """The textures that a file asks for."""
    try:return sorted({n+".phyre" for x in f.all("PAssetReferenceImport") if (n:=x.text("m_id")) and n.lower().endswith((".dds",".png",".tga",".bmp",".tif",".psd",".jpg"))},key=str.lower)
    except ValueError:return []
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
    return {"what":kind,"by":by,**({"names":n} if (n:=named(f)) else {}),"objects":dict(sorted(has.items(),key=lambda x:(-x[1],x[0]))[:20])}
