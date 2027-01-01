"""Resources of REDengine 4 (CR2W: textures, meshes, materials, entities of Cyberpunk 2077), read by the types that each file names itself, and written back.

A file holds a table of names, the other files that it uses, its objects and its buffers. Every property says its name, its type and its size, so nothing here needs a list of the
classes of the game. What is not understood stays as its bytes, and a value only counts as read when it ends exactly where the file says. Written from the bytes of public
mods; no code of others is here. WolvenKit (GPL-3.0), a program of its own, only judges (scripts/pilot-red.py)."""
import struct
import zlib

MAGIC=b"CR2W";MOST=512*1024*1024;DEEP=64
_NUM={"Bool":"?","Uint8":"B","Int8":"b","Uint16":"H","Int16":"h","Uint32":"I","Int32":"i","Uint64":"Q","Int64":"q","Float":"f","Double":"d","CRUID":"Q","TweakDBID":"Q","CDateTime":"Q","gamedataLocKeyWrapper":"Q"}
def ready(b):
    """A resource with its buffers as an archive gives them, and with its table telling just that. Refused when it does not come back as it is."""
    f=File(b)
    if not f.same(bytes(b)):raise ValueError("This resource of REDengine does not come back as it is, so it is not written")
    return bytes(f.unpacked())
def what(b):
    """For a list: the class, the files that it names, and the format of a texture."""
    f=File(b);kind=f.objects[0].type if f.objects else None;out={"what":"asset","by":"the names and types that the resource tells","class":kind,"names":sorted({u for u,_,_ in f.uses if u})}
    if kind=="CBitmapTexture":
        from . import redtex
        out.update(redtex.what(f));out["what"]="texture"
    elif kind=="CMesh":
        # The materials that lie in the model name their textures themselves.
        from . import redmesh
        out["what"]="model"
        try:out["names"]=sorted({*out["names"],*(t for m in redmesh.materials(f.unpacked()).values() for t in m.values() if t)})
        except ValueError:pass
    elif kind in ("CMaterialInstance","CMaterialTemplate"):out["what"]="material"
    elif kind=="animAnimSet":n=sum(o.type=="animAnimation" for o in f.objects);out.update(what="movement",movements=n)
    return out
class Odd(ValueError):pass
class Name(str):
    """A name and its place in the table, where some makers write the same one twice."""
    __slots__=("at",)
    def __new__(cls,s,at):x=super().__new__(cls,s);x.at=at;return x
class Node:
    """A value with its type. kind: number, name (one of the table), names (several), text, object (an index into the objects, or None), file (an index into the uses, or None), buffer (an index, or None), list, class
    or raw. v: the value; for a list its Nodes, for a class {name: Node} in the order of the file, for raw the bytes."""
    __slots__=("type","kind","v","more")
    def __init__(self,type,kind,v,more=None):self.type=type;self.kind=kind;self.v=v;self.more=more
    def __getitem__(self,k):return self.v[k]
    def get(self,*path,default=None):
        """The plain value behind some names, one class deeper with each."""
        n=self
        for k in path:
            n=n.v.get(k) if isinstance(n,Node) and n.kind=="class" else None
            if n is None:return default
        return n.v if n.kind not in ("class","list") else n
    def plain(self):
        if self.kind=="values":return {k:n.plain() for k,n in self.v.items()}
        if self.kind=="class":return {"$type":self.type,**{k:n.plain() for k,n in self.v.items()}}
        if self.kind=="list":return [n.plain() for n in self.v]
        return self.v.hex() if self.kind in ("raw","bytes") else self.v
def _hash(b):
    h=0xcbf29ce484222325
    for c in b:h=((h^c)*0x100000001b3)&0xffffffffffffffff
    return h
def name_hash(s):h=_hash(s.encode("latin-1"));return (h^h>>32)&0xffffffff if s else 0
def _split(t):
    """(what stands around, the type inside) of array:X, static:4,X and [4]X."""
    if t.startswith("array:"):return "array",t[6:]
    if t.startswith("static:") and "," in t:return "static",t.split(",",1)[1]
    if t.startswith("[") and "]" in t:return "static",t.split("]",1)[1]
    return None,t
class File:
    """names, uses [[path, class, flags]], objects [Node of a class], buffers [[flags, bytes as they are kept, size in memory]], embedded files as they are. bytes(self) is the file again."""
    def __init__(self,b):
        try:self._read(bytes(b))
        except (struct.error,IndexError,UnicodeDecodeError) as e:raise ValueError("This resource of REDengine is damaged, or newer than this reader") from e
    def _read(self,b):
        bad=ValueError("This resource of REDengine is damaged, or newer than this reader")
        if b[:4]!=MAGIC or len(b)<160 or len(b)>MOST:raise ValueError("This is no resource of REDengine (CR2W)")
        self.version,self.flags,self.time,self.build,end,_,_,self.count=struct.unpack_from("<IIQIIIII",b,4)
        if self.version not in (195,):raise ValueError(f"Resources of the version {self.version} are not read here, only those of REDengine 4")
        table=[struct.unpack_from("<III",b,40+12*i) for i in range(10)];wide=(1,8,8,16,24,24,16)
        if any(n for _,n,_ in table[7:]) or any(n and (at+n*w>len(b)) for (at,n,_),w in zip(table,wide)):raise bad
        rows=lambda i,f:[struct.unpack_from("<"+f,b,table[i][0]+wide[i]*k) for k in range(table[i][1])];s=b[table[0][0]:table[0][0]+table[0][1]];text=lambda o:s[o:s.index(b"\0",o)].decode("latin-1")
        self._strings=s;self._names=rows(1,"II");self.names=[text(o) for o,_ in self._names];self._uses=rows(2,"IHH");self.uses=[[text(o),self.names[c],f] for o,c,f in self._uses];self._props=rows(3,"4HQ");exports=rows(4,"HHIIIII");kept=rows(5,"6I");self._embeds=rows(6,"IIQ")
        self.objects=[];self.about=[]
        for c,f,up,size,at,template,_ in exports:
            if at+size>len(b):raise bad
            self.objects.append(self._whole(self._name(c),b[at:at+size]));self.about.append([f,up,template])
        self.buffers=[];self._kept=kept
        # An archive that was unpacked gives every buffer in its full size, while the table still tells the packed ones.
        if len(b)==end+sum(k[4] for k in kept)!=end+sum(k[3] for k in kept):
            at=end;now=[]
            for f,i,_,_,mem,c in kept:now.append((f,i,at,mem,mem,c));at+=mem
            kept=now
        for f,i,at,disk,mem,_ in kept:
            if at+disk>len(b) and len(b)>end:raise bad
            self.buffers.append([f,b[at:at+disk] if at+disk<=len(b) else None,mem])
        self._end=end
    def unpacked(self):
        """The same with no buffer packed any more. Only needs ooz when one is."""
        from . import oodle
        for k in self.buffers:
            b,mem=k[1:]
            if b is not None and len(b)!=mem:
                if b[:4]!=b"KARK" or len(b)<8 or struct.unpack_from("<I",b,4)[0]!=mem:raise ValueError("A buffer of this resource is damaged")
                k[1]=oodle.unpack(b[8:],mem)
        return self
    def same(self,b):
        """Whether writing it gives b again, apart from the numbers that tell how large the buffers are kept."""
        a=bytes(self);n=self._end;t=160+len(self._strings)+8*len(self._names)+8*len(self._uses)+16*len(self._props)+24*len(self.objects);k=24*len(self._kept)
        return len(a)==len(b) and a[:20]==b[:20] and a[40:100]==b[40:100] and a[112:t]==b[112:t] and a[t+k:]==b[t+k:] and [x[:2]+x[4:5] for x in struct.iter_unpack("<6I",a[t:t+k])]==[x[:2]+x[4:5] for x in struct.iter_unpack("<6I",b[t:t+k])]
    # ---- values
    def _name(self,i):
        if i>=len(self.names):raise Odd
        return Name(self.names[i],i)
    def _whole(self,type,b):
        try:
            n,at=self._class(type,b,0,0)
            if at<len(b):n.more=b[at:]
            if type=="CMaterialInstance" and n.more:
                # Behind the properties stand the values of the material, each one with its size, name and type.
                try:
                    count,=struct.unpack_from("<I",b,at);at+=4;v={}
                    for _ in range(count):
                        size,k,k2=struct.unpack_from("<IHH",b,at);k=self._name(k)
                        if size<8 or at+size>len(b) or k in v:raise Odd
                        v[k]=self._value(self._name(k2),b[at+8:at+size],1);at+=size
                    if at==len(b):n.more=None;n.v["(values)"]=Node("(values)","values",v)
                except (Odd,struct.error):pass
            return n
        except (Odd,struct.error,IndexError,ValueError,RecursionError):return Node(type,"raw",b)
    def _class(self,type,b,at,deep):
        """A class: a zero, then name, type, size and value of each property, then a zero of two bytes."""
        if deep>DEEP or b[at]!=0:raise Odd
        at+=1;v={}
        while True:
            k,=struct.unpack_from("<H",b,at);at+=2
            if not k:return Node(type,"class",v),at
            t,n=struct.unpack_from("<HI",b,at);k=self._name(k);t=self._name(t)
            if n<4 or at+2+n>len(b) or k in v or not t:raise Odd
            v[k]=self._value(t,b[at+6:at+2+n],deep+1);at+=2+n
    def _value(self,type,b,deep):
        try:
            n,at=self._one(type,b,0,deep,len(b))
            if at==len(b):return n
        except (Odd,struct.error,IndexError,UnicodeDecodeError):pass
        return Node(type,"raw",b)
    def _text(self,b,at):
        """A length in groups of bits, with its sign saying which letters, then the text."""
        x=b[at];at+=1;n=x&63;go=x&64;shift=6
        while go:
            y=b[at];at+=1;n|=(y&127)<<shift;go=y&128;shift+=7
            if shift>40:raise Odd
        if x&128:return b[at:at+n].decode("utf-8","strict"),at+n,True
        return b[at:at+2*n].decode("utf-16-le"),at+2*n,False
    def _one(self,t,b,at,deep,size):
        """One value that starts at at. size: how many bytes it may take, when that is known, or None inside a list."""
        if deep>DEEP:raise Odd
        if t in _NUM:f="<"+_NUM[t];v,=struct.unpack_from(f,b,at);return Node(t,"number",v,b[at] if t=="Bool" and b[at]>1 else None),at+struct.calcsize(f)
        if t=="CName":return Node(t,"name",self._name(struct.unpack_from("<H",b,at)[0])),at+2
        if t in ("String","NodeRef","CString"):
            v,to,small=self._text(b,at)
            if to>len(b) or _text(v,small)!=b[at:to]:raise Odd
            return Node(t,"text",v,small),to
        if t.startswith(("handle:","whandle:")):
            v,=struct.unpack_from("<i",b,at)
            if v<0 or v>=1<<24:raise Odd
            return Node(t,"object",v-1 if v else None),at+4
        if t.startswith(("rRef:","raRef:")):
            v,=struct.unpack_from("<H",b,at)
            if v>len(self.uses):raise Odd
            return Node(t,"file",v-1 if v else None),at+2
        if t in ("serializationDeferredDataBuffer",):v,=struct.unpack_from("<H",b,at);return Node(t,"buffer",v-1 if v else None),at+2
        around,inner=_split(t)
        if around:
            n,=struct.unpack_from("<I",b,at);at+=4
            if n>(len(b)-at)*1:raise Odd
            out=[]
            left=(size-4)/n if size is not None and n else None
            for _ in range(n):
                x,at=self._one(inner,b,at,deep+1,left if left and left==int(left) else None);out.append(x)
            return Node(t,"list",out),at
        if t in ("DataBuffer","SharedDataBuffer"):
            v,=struct.unpack_from("<I",b,at);at+=4
            if v>>31:return Node(t,"buffer",(v&0x7fffffff)-1 if v&0x7fffffff else None,True),at
            if at+v>len(b):raise Odd
            return Node(t,"bytes",b[at:at+v]),at+v
        if t in ("Variant","CGUID","LocalizationString","MultiChannelCurve") or t.startswith(("curveData:","multiChannelCurve:")):raise Odd
        # A class, or else a value of an enumeration, which is the name of it. Flags are several names and then none.
        if b[at]==0 and size!=2:
            try:return self._class(t,b,at,deep)
            except (Odd,struct.error,IndexError):
                if size is None:raise
        if size==2 or size is None:return Node(t,"name",self._name(struct.unpack_from("<H",b,at)[0])),at+2
        if size%2 or size<2:raise Odd
        k=struct.unpack_from(f"<{int(size)//2}H",b,at)
        if k[-1] or 0 in k[:-1]:raise Odd
        return Node(t,"names",[self._name(x) for x in k[:-1]]),at+int(size)
    # ---- back
    def number(self,s):
        """The place of a name in the table. A new one is added behind the others."""
        if isinstance(s,Name) and s.at<len(self.names) and self.names[s.at]==s:return s.at
        if s not in self._at:self._at[s]=len(self.names);self.names.append(s)
        return self._at[s]
    def _bytes(self,n):
        k,v,t=n.kind,n.v,n.type
        if k=="raw":return v
        if k=="number":return bytes([n.more]) if n.more is not None and bool(v) else struct.pack("<"+_NUM[t],v)
        if k=="name":return struct.pack("<H",self.number(v))
        if k=="names":return struct.pack(f"<{len(v)+1}H",*map(self.number,v),0)
        if k=="text":return _text(v,n.more)
        if k=="object":return struct.pack("<i",0 if v is None else v+1)
        if k=="buffer" and n.more:return struct.pack("<I",1<<31|(0 if v is None else v+1))
        if k=="bytes":return struct.pack("<I",len(v))+v
        if k in ("file","buffer"):return struct.pack("<H",0 if v is None else v+1)
        if k=="list":return struct.pack("<I",len(v))+b"".join(map(self._bytes,v))
        out=[b"\0"]
        for name,x in v.items():
            if x.kind=="values":continue
            head=struct.pack("<HH",self.number(name),self.number(x.type));y=self._bytes(x);out.append(head+struct.pack("<I",len(y)+4)+y)
        out.append(b"\0\0")
        if x:=v.get("(values)"):
            out.append(struct.pack("<I",len(x.v)))
            for name,y in x.v.items():z=self._bytes(y);out.append(struct.pack("<IHH",len(z)+8,self.number(name),self.number(y.type))+z)
        return b"".join(out)+(n.more or b"")
    def __bytes__(self):return b"".join(self.parts())
    def parts(self):
        """[the file without its buffers, each buffer]: an archive keeps them apart."""
        self._at={}
        for i,s in enumerate(self.names):self._at.setdefault(s,i)
        old=len(self.names);body=[self._bytes(n) for n in self.objects];classes=[self.number(n.type) for n in self.objects];fresh=[(0,self.number(k),0) for _,k,_ in self.uses[len(self._uses):]];strings=self._strings;names=list(self._names)
        for s in self.names[old:]:names.append((len(strings),name_hash(s)));strings+=s.encode("latin-1")+b"\0"
        uses=[]
        for (path,kind,f),(o,c,_) in zip(self.uses,[*self._uses,*fresh]):
            if strings[o:strings.index(b"\0",o)].decode("latin-1")!=path:o=len(strings);strings+=path.encode("latin-1")+b"\0"
            uses.append((o,c,f))
        pack=lambda f,rows:b"".join(struct.pack("<"+f,*r) for r in rows);at=160+len(strings);table=[(160,len(strings),zlib.crc32(strings))];out=[strings];later=[]
        sizes=[(names,"II"),(uses,"IHH"),(self._props,"4HQ"),(self.objects,"HHIIIII"),(self.buffers,"6I"),(self._embeds,"IIQ")];start=at
        for rows,f in sizes:start+=len(rows)*struct.calcsize("<"+f)
        exports=[]
        for (f,up,template),b,c in zip(self.about,body,classes):exports.append((c,f,up,len(b),start,template,0));start+=len(b)
        end=start;kept=[]
        for (f,b,mem),(_,i,_,disk,_,crc) in zip(self.buffers,self._kept):
            size=disk if b is None else len(b);kept.append((f,i,start,size,mem,crc if b is None else zlib.crc32(b)));start+=size
        for rows,f in ((names,"II"),(uses,"IHH"),(self._props,"4HQ"),(exports,"HHIIIII"),(kept,"6I"),(self._embeds,"IIQ")):
            b=pack(f,rows);table.append((at if rows else 0,len(rows),zlib.crc32(b) if rows else 0));out.append(b);at+=len(b)
        table+=[(0,0,0)]*3;head=lambda crc:MAGIC+struct.pack("<IIQIIIII",self.version,self.flags,self.time,self.build,end,start,crc,self.count)+pack("III",table)
        return [b"".join([head(zlib.crc32(head(0xDEADBEEF))),*out,*body]),*(b for _,b,_ in self.buffers if b is not None)]
# ---- as JSON, for a person or an agent
FORM="reverseforge-cr2w-1"
def tree(f):
    """Everything that a resource says, as values that JSON can hold. Files by their path, other objects by their number, buffers by number and size."""
    def one(n):
        k,v=n.kind,n.v
        if k in ("class","values"):return {**({"$type":n.type} if k=="class" else {}),**{str(a):one(x) for a,x in v.items()}}
        if k=="list":return [one(x) for x in v]
        if k=="file":return None if v is None else f.uses[v][0]
        if k=="object":return None if v is None else {"$object":v}
        if k=="buffer":return None if v is None else {"$buffer":v,"size":f.buffers[v][2]}
        if k in ("bytes","raw"):return {"$bytes":v.hex()}
        if k=="number" and v!=v or v in (float("inf"),float("-inf")):return {"$number":str(v)}
        return [str(x) for x in v] if k=="names" else str(v) if k in ("name","text") else v
    return {"form":FORM,"objects":[one(o) for o in f.objects]}
def plant(f,new):
    """The values of a changed tree() put into the resource. Returns [[where, before, now]]. What has no place in the file is refused by name.

    A property that the file leaves out, because it has the value of the engine, is added with its type behind the name: "roughness:Float": 0.4. A list may get longer (each new entry starts as a
    copy of the last one) or shorter."""
    said=[]
    if not isinstance(new,dict) or new.get("form")!=FORM or not isinstance(new.get("objects"),list) or len(new["objects"])!=len(f.objects):raise ValueError("This is no JSON that came from this resource")
    def walk(n):
        if n.kind=="file" and n.v is not None:held[n.v]=held.get(n.v,0)+1
        for x in n.v.values() if n.kind in ("class","values") else n.v if n.kind=="list" else ():walk(x)
    held={}
    for o in f.objects:walk(o)
    def copy(n):return Node(n.type,n.kind,{k:copy(x) for k,x in n.v.items()} if n.kind in ("class","values") else [copy(x) for x in n.v] if n.kind=="list" else list(n.v) if n.kind=="names" else n.v,n.more)
    def no(where,why):raise ValueError(f"{where}: {why}"[:400])
    def put(n,j,at,deep=0):
        k=n.kind;old=n.v
        if deep>DEEP:no(at,"too deep")
        if k in ("class","values"):
            if not isinstance(j,dict) or k=="class" and j.get("$type",n.type)!=n.type:no(at,f"expected {n.type} with its properties")
            if gone:=[a for a in old if a not in j]:no(at,f"{gone[0]} is missing. Set a value instead of taking it out")
            for a,x in j.items():
                if a=="$type":continue
                if a in old:put(old[a],x,f"{at}/{a}",deep+1);continue
                name,_,t=a.partition(":");simple=t in _NUM or t in ("CName","String") or t.startswith(("rRef:","raRef:")) or t[:1]=="E" and t.isidentifier()
                if not t or not name or name in old:no(at,f"{a} is not in the file. To add a value, write its type behind the name, as in \"{name}:Float\"")
                if not simple:no(at,f"a value of the type {t} is not added here")
                m=Node(t,"number",0) if t in _NUM else Node(t,"file",None) if t.startswith(("rRef:","raRef:")) else Node(t,"text","",True) if t=="String" else Node(t,"name","");put(m,x,f"{at}/{name}",deep+1);old[name]=m
                if k=="class" and "(values)" in old:old["(values)"]=old.pop("(values)")
            return
        if k=="list":
            if not isinstance(j,list):no(at,"expected a list")
            if len(j)!=len(old):
                if _split(n.type)[0]!="array":no(at,f"this list always has {len(old)} entries")
                if len(j)>len(old) and not old:no(at,"this list is empty, so there is no entry to start from")
                said.append([at,f"{len(old)} entries",f"{len(j)} entries"]);del old[len(j):]
                while len(old)<len(j):old.append(copy(old[-1]))
            for i,(x,y) in enumerate(zip(old,j)):put(x,y,f"{at}[{i}]",deep+1)
            return
        before=None
        if k=="number":
            if isinstance(j,dict) and set(j)=={"$number"}:
                try:j=float(j["$number"])
                except (TypeError,ValueError):no(at,"expected a number")
                if j!=j and old!=old:return
            real=n.type in ("Float","Double")
            if n.type=="Bool" and not isinstance(j,bool) or n.type!="Bool" and (isinstance(j,bool) or not isinstance(j,(int,float) if real else int)):no(at,f"expected a value of the type {n.type}")
            if j==old:return
            try:now,=struct.unpack("<"+_NUM[n.type],struct.pack("<"+_NUM[n.type],j))
            except (struct.error,OverflowError):no(at,f"{j} does not fit into {n.type}")
            if now==old:return
            before,n.v,n.more=old,now,None
        elif k=="name":
            if not isinstance(j,str):no(at,"expected a name")
            if j==old:return
            before,n.v=str(old),j
        elif k=="text":
            if not isinstance(j,str):no(at,"expected a text")
            if j==old:return
            before,n.v=old,j
        elif k=="names":
            if not isinstance(j,list) or not all(isinstance(x,str) and x for x in j):no(at,"expected a list of names")
            if j==[str(x) for x in old]:return
            before,n.v=[str(x) for x in old],j
        elif k=="file":
            was=None if old is None else f.uses[old][0]
            if j is not None and (not isinstance(j,str) or not j):no(at,"expected the path of a file, or null")
            j=j and j.replace("/","\\")
            if j==was:return
            before=was or "nothing"
            if j is None:n.v=None
            elif old is not None and held[old]==1:f.uses[old][0]=j
            else:
                kind,flags=f.uses[old][1:] if old is not None else ("",4)
                try:n.v=f.uses.index([j,kind,flags])
                except ValueError:f.uses.append([j,kind,flags]);n.v=len(f.uses)-1
                held[n.v]=held.get(n.v,0)+1
                if old is not None:held[old]-=1
        else:
            if j!=(None if old is None else {"$object":old} if k=="object" else {"$buffer":old,"size":f.buffers[old][2]} if k=="buffer" else {"$bytes":old.hex()}):no(at,"this kind of value cannot be changed here")
            return
        for s in ([n.v] if k=="name" else n.v if k=="names" else [j] if k=="file" and j else ()):
            try:s.encode("latin-1")
            except UnicodeEncodeError:no(at,"a name or path of this format takes no such letters")
            if "\0" in s:no(at,"a name holds no zero")
        said.append([at,before if before is not None else "nothing",n.v if k!="file" else j])
    for i,(o,j) in enumerate(zip(f.objects,new["objects"])):
        if o.kind=="raw":
            if j!={"$bytes":o.v.hex()}:no(f"{i}","this object is not understood, so it stays as it is")
        else:put(o,j,f"{i} {o.type}")
    return said
def _text(s,small):
    if small:
        b=s.encode("utf-8");n=len(b);sign=128
    else:b=s.encode("utf-16-le");n=len(b)//2;sign=0
    if not n:return b"\x80" if small else b"\0"
    out=[sign|n&63|(64 if n>63 else 0)];n>>=6
    while n:out.append(n&127|(128 if n>127 else 0));n>>=7
    return bytes(out)+b
