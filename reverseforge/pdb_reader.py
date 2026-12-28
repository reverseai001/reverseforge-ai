"""Bounded Microsoft PDB 7.0 reader using only the standard library. Types, symbols and identity; nothing is loaded or run.

Record layouts follow Microsoft's public cvinfo.h and the LLVM PDB file format documentation.
"""
import mmap
import re
import struct
import uuid
from array import array
from pathlib import Path
from .evidence import is_link
from .template_args import cut

MAGIC=b"Microsoft C/C++ MSF 7.00\r\n\x1aDS\0\0\0"
MAX_FILE=2*1024**3
MAX_STREAM=1024**3
MAX_TYPES=8_000_000
MAX_NAMED=2_000_000
MAX_FIELDS=200_000
MACHINES={0x14c:("EM_386",32),0x8664:("EM_X86_64",64),0xaa64:("EM_AARCH64",64)}
_RECORDS={0x1504:"class",0x1505:"structure",0x1506:"union",0x1519:"structure"}
_ACCESS={1:3,2:2,3:1}
# Basic types from cvinfo.h: (name, bytes). Pointer forms keep the same low byte and set the mode bits.
_BASIC={0x10:("signed char",1),0x20:("unsigned char",1),0x68:("signed char",1),0x69:("unsigned char",1),0x70:("char",1),0x71:("wchar_t",2),0x7a:("char16_t",2),0x7b:("char32_t",4),0x7c:("char8_t",1),
        0x11:("short",2),0x21:("unsigned short",2),0x72:("short",2),0x73:("unsigned short",2),0x12:("long",4),0x22:("unsigned long",4),0x74:("int",4),0x75:("unsigned int",4),0x08:("long",4),
        0x13:("long long",8),0x23:("unsigned long long",8),0x76:("long long",8),0x77:("unsigned long long",8),0x30:("bool",1),0x40:("float",4),0x41:("double",8)}
_POINTERS={1:2,2:4,3:4,4:4,5:6,6:8,7:16}
_UNIT={"version":5,"space":"pdb"}
_FUNCTIONS={0x110f:False,0x1110:True,0x1146:False,0x1147:True}
_DATA={0x110c:False,0x110d:True,0x1112:False,0x1113:True}

def _get(form,raw,at):
    try:return struct.unpack_from("<"+form,raw,at)
    except (struct.error,OverflowError):raise ValueError("Truncated PDB record") from None

def _text(raw,at):
    end=raw.find(b"\0",at)
    if end<0:raise ValueError("Unterminated PDB name")
    return raw[at:end].decode("utf-8",errors="replace"),end+1

def _number(raw,at):
    v=_get("H",raw,at)[0]
    if v<0x8000:return v,at+2
    form={0x8000:"b",0x8001:"h",0x8002:"H",0x8003:"i",0x8004:"I",0x8009:"q",0x800a:"Q"}.get(v)
    if form is None:raise ValueError("Unsupported PDB number")
    return _get(form,raw,at+2)[0],at+2+struct.calcsize("<"+form)

def is_pdb(path):
    with Path(path).open("rb") as f:head=f.read(32)
    if head[:4]==b"BSJB":raise ValueError("Portable .NET PDB files hold no C++ types")
    if head.startswith(b"Microsoft C/C++ ") and head!=MAGIC or head[:4]==b"MSFZ":raise ValueError("Unsupported PDB container version")
    return head==MAGIC

def codeview_identity(path):
    """GUID, age and PDB file name that a linker stored in a PE file, or None. The recorded folder is dropped because it can hold a user name."""
    path=Path(path)
    if is_link(path) or not path.is_file() or path.stat().st_size<64:raise ValueError("Expected a regular PE file")
    with path.open("rb") as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as raw:
        if raw[:2]!=b"MZ":raise ValueError("Expected a PE file next to the PDB")
        pe=_get("I",raw,60)[0]
        if raw[pe:pe+4]!=b"PE\0\0":raise ValueError("Expected a PE file next to the PDB")
        machine,count,_,_,_,optional=_get("HHIIIH",raw,pe+4);head=pe+24;kind=_get("H",raw,head)[0]
        if kind not in (0x10b,0x20b) or not 0<count<=96:raise ValueError("Unsupported PE header")
        at=head+(92 if kind==0x10b else 108)
        if _get("I",raw,at)[0]<=6:return None
        rva,size=_get("II",raw,at+4+48);sections=[_get("IIII",raw,head+optional+40*i+8) for i in range(count)]
        where=next((r+rva-a for v,a,s,r in sections if a<=rva and rva+size<=a+s),None)
        if not rva or where is None:return None
        for i in range(min(size//28,64)):
            type_,length,_,data=_get("IIII",raw,where+28*i+12)
            if type_==2 and 24<length<=4096 and raw[data:data+4]==b"RSDS":
                name=raw[data+24:data+length].split(b"\0")[0].decode("utf-8",errors="replace")
                return {"guid":str(uuid.UUID(bytes_le=raw[data+4:data+20])),"age":_get("I",raw,data+20)[0],"name":re.split(r"[\\/]",name)[-1][:200]}
    return None

class PdbEntry:
    """Same shape as dwarf_reader.Entry, with children read only when asked for."""
    __slots__=("offset","tag","attrs","parent","unit","_make","_children")
    def __init__(self,offset,tag,attrs,parent=None,make=None):self.offset=offset;self.tag=tag;self.attrs=attrs;self.parent=parent;self.unit=_UNIT;self._make=make;self._children=None
    def get(self,name,default=None):return self.attrs.get(name,default)
    @property
    def name(self):
        v=self.attrs.get("name");return v if type(v) is str and v else None
    @property
    def children(self):
        if self._children is None:self._children=self._make(self) if self._make else []
        return self._children

class Pdb:
    """Container, identity, module list and section table."""
    def __init__(self,path):
        path=Path(path)
        if is_link(path) or not path.is_file() or not 0<path.stat().st_size<=MAX_FILE:raise ValueError("Expected a regular PDB file up to 2 GiB")
        if not is_pdb(path):raise ValueError("Expected a PDB 7.0 file")
        with path.open("rb") as f:self._map=mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)
        try:self._open()
        except BaseException:self._raw=b"";self.close();raise
    def close(self):self._map.close()
    def _open(self):
        self.block,_,self.blocks,size,_,where=_get("6I",self._map,32)
        if self.block not in (512,1024,2048,4096,8192,16384,32768) or self.blocks*self.block>len(self._map) or size>64*1024*1024:raise ValueError("Invalid PDB header")
        count=-(-size//self.block)
        directory=self._join(_get(f"{count}I",self._map,self._at(where)),size);n=_get("I",directory,0)[0]
        if n>1_000_000:raise ValueError("PDB stream cap")
        self.sizes=[0 if s==0xffffffff else s for s in _get(f"{n}I",directory,4)];self._lists=[];at=4+4*n
        for s in self.sizes:
            k=-(-s//self.block);self._lists.append((at,k));at+=4*k
        if at>len(directory):raise ValueError("Truncated PDB directory")
        self._directory=directory
        info=self.stream(1);self.version,self.signature,self.info_age=_get("3I",info,0)
        if len(info)<28 or self.version<20000404:raise ValueError("Unsupported PDB version")
        self.guid=str(uuid.UUID(bytes_le=info[12:28]));self._read_dbi()
    def _at(self,block):
        if not 0<block<self.blocks:raise ValueError("PDB block outside file")
        return block*self.block
    def _join(self,blocks,size):
        if size>MAX_STREAM or len(blocks)>self.blocks:raise ValueError("PDB stream exceeds size cap")
        return b"".join(self._map[(p:=self._at(b)):p+self.block] for b in blocks)[:size]
    def stream(self,index):
        if not 0<=index<len(self.sizes):raise ValueError("Missing PDB stream")
        at,k=self._lists[index]
        if k>self.blocks:raise ValueError("PDB stream exceeds size cap")
        return self._join(_get(f"{k}I",self._directory,at),self.sizes[index])
    def _read_dbi(self):
        self.modules=[];self.sections=[];raw=self.stream(3) if len(self.sizes)>3 else b""
        if len(raw)<64 or _get("i",raw,0)[0]!=-1:raise ValueError("PDB has no debug information header")
        # The image stores this age. The one in stream 1 can grow on its own when a tool rewrites the PDB.
        self.age=_get("I",raw,8)[0]
        self.symbol_stream=_get("H",raw,20)[0];sizes=_get("5i",raw,24);debug,ec=_get("ii",raw,48);self.flags,machine=_get("HH",raw,56)
        if machine not in MACHINES or any(s<0 for s in (*sizes,debug,ec)):raise ValueError("Unsupported PDB machine or header")
        self.abi={"machine":MACHINES[machine][0],"class":MACHINES[machine][1],"little_endian":True}
        at=64;end=64+sizes[0]
        if end>len(raw):raise ValueError("Truncated PDB module list")
        while at+64<=end:
            stream,size=_get("HI",raw,at+34);name,nxt=_text(raw,at+64);_,nxt=_text(raw,nxt)
            self.modules.append((name,None if stream==0xffff else stream,size));at=(nxt+3)&~3
        where=64+sum(sizes)+ec
        if debug>=12:
            stream=_get("H",raw,where+10)[0]
            if stream!=0xffff:
                table=self.stream(stream);self.sections=[_get("8sII",table,i) for i in range(0,len(table)-39,40)]
    def rva(self,segment,offset):
        """Address relative to the image base, or None for absolute symbols and unknown sections."""
        if not 1<=segment<=len(self.sections):return None
        _,size,start=self.sections[segment-1];return start+offset if offset<max(size,1) else None
    def type_index(self,stream=2):
        """(raw, first index, record offsets) of the TPI stream (2) or the ID stream (4)."""
        raw=self.stream(stream)
        _,head,first,last,size=_get("5I",raw,0);rows=array("I");at=head;end=head+size
        if first!=0x1000 or last<first or last-first>MAX_TYPES or end>len(raw):raise ValueError("Invalid PDB type header")
        while at+4<=end:
            step=int.from_bytes(raw[at:at+2],"little")
            if step<2:raise ValueError("Damaged PDB type stream")
            rows.append(at);at+=2+step
        if len(rows)!=last-first or at!=end:raise ValueError("Damaged PDB type stream")
        return raw,first,rows

class PdbTypes(Pdb):
    """Type records with the interface that type_layout expects from debug entries."""
    format="PDB"
    def _open(self):
        super()._open();self.present=len(self.sizes)>2 and self.sizes[2]>0;self.partial=False;self.split=False;self.versions=set();self.entries={}
        self._raw,self._first,self._rows=self.type_index() if self.present else (b"",0x1000,array("I"))
        self._spaces={};self._definitions={};self._names={};self._named()
        self.present=bool(self._rows)
    def close(self):self._raw=b"";super().close()
    def _record(self,index):
        """(kind, start of the body, end of the record)."""
        i=index-self._first
        if not 0<=i<len(self._rows):raise ValueError("PDB type index outside stream")
        at=self._rows[i];size,kind=_get("HH",self._raw,at);return kind,at+4,at+2+size
    def _head(self,kind,at,end):
        """(properties, field list, size, underlying type, name, unique name) of a class, union or enum record."""
        raw=self._raw[at:end];_,flags=_get("HH",raw,0);under=None
        if kind==0x1507:under,fields=_get("II",raw,4);size=None;at=12
        else:
            fields=_get("I",raw,4)[0];size,at=_number(raw,8 if kind==0x1506 else 16)
        name,at=_text(raw,at);unique=_text(raw,at)[0] if flags&0x200 and at<len(raw) else None
        return flags,fields,size,under,name,unique
    def _named(self):
        rows=[]
        for i,at in enumerate(self._rows):
            kind=int.from_bytes(self._raw[at+2:at+4],"little")
            if kind not in _RECORDS and kind!=0x1507:continue
            if len(rows)>=MAX_NAMED:self.partial=True;break
            index=self._first+i;kind,start,end=self._record(index);head=self._head(kind,start,end);rows.append((index,kind,head))
            if not head[0]&0x80:self._definitions.setdefault(head[5] or head[4],index);self._names.setdefault(head[4],index)
        for index,kind,head in rows:
            flags,fields,size,under,name,unique=head;attrs={};path=cut(name,"::");last=path[-1]
            if not re.match(r"<(unnamed|anonymous)[-_ ]",last):attrs["name"]=last
            if flags&0x80:
                if (unique or name) in self._definitions:continue
                attrs["declaration"]=True
            elif size is not None:attrs["byte_size"]=size
            if under is not None:
                attrs["type"]=("ref",("tpi",under));n=self._size(under)
                if n:attrs["byte_size"]=n
            self.entries[("tpi",index)]=PdbEntry(("tpi",index),_RECORDS.get(kind,"enum"),attrs,make=(lambda e,k=kind,f=fields:self._fields(e,f)) if fields else None)
        # Parents need every definition first, because a class can be listed before its outer class.
        for index,kind,head in rows:
            e=self.entries.get(("tpi",index))
            if e is not None:e.parent=PdbEntry(("local",index),"subprogram",{}) if head[0]&0x100 else self._space(cut(head[4],"::")[:-1])
    def _space(self,path):
        """Outer class when one has this exact name, else a namespace."""
        if not path:return None
        key="::".join(path)
        if key not in self._spaces:
            if len(path)>64:raise ValueError("PDB scope too deep")
            index=self._names.get(key);last=path[-1]
            if index is not None and ("tpi",index) in self.entries:self._spaces[key]=self.entries[("tpi",index)]
            # MSVC writes types of a function as f::`2'::T or f::__l2::T.
            elif re.fullmatch(r"`[0-9]+'|__l[0-9]+",last) or "(" in last:self._spaces[key]=PdbEntry(("local",key),"subprogram",{})
            else:
                known="anonymous" in last and last[:1] in "`<?" or last.startswith("?A0x");self._spaces[key]=PdbEntry(("scope",key),"namespace",{} if known else {"name":last},self._space(path[:-1]))
        return self._spaces[key]
    def ref(self,entry,name="type"):
        v=entry.get(name)
        if type(v) is not tuple or v[0]!="ref":return None
        return self.entry(v[1][1]) if v[1][0]=="tpi" else self.entries.get(v[1])
    def _link(self,index):return ("ref",("tpi",index))
    def _add(self,where,tag,make=None,**attrs):
        e=self.entries[where]=PdbEntry(where,tag,attrs,make=make);return e
    def entry(self,index):
        """Entry of a type index. None means void or no type."""
        where=("tpi",index);e=self.entries.get(where)
        if e is not None:return e
        if index<0x1000:return self._basic(index,where)
        kind,at,end=self._record(index);raw=self._raw[at:end]
        if kind in _RECORDS or kind==0x1507:
            head=self._head(kind,at,end);known=self._definitions.get(head[5] or head[4])
            if known is None or ("tpi",known) not in self.entries:raise ValueError("PDB type list is incomplete")
            e=self.entries[where]=self.entries[("tpi",known)];return e
        if kind==0x1001:
            target,flags=_get("IH",raw,0);link=self._link(target)
            for bit,tag in ((2,"volatile"),(1,"const")):
                if flags&bit:self._add((tag,index),tag,type=link);link=("ref",(tag,index))
            if link==self._link(target):return self._add(where,"restrict",type=link)
            e=self.entries[where]=self.entries[link[1]];return e
        if kind==0x1002:
            target,flags=_get("II",raw,0);mode=flags>>5&7;size=flags>>13&63
            attrs={"type":self._link(target),"byte_size":size or self.abi["class"]//8}
            if mode in (2,3):
                owner,shape=_get("IH",raw,8);attrs["containing_type"]=self._link(owner)
                # The size of a member pointer depends on how its class inherits.
                model={1:"single",2:"multiple",3:"virtual",5:"single",6:"multiple",7:"virtual"}.get(shape)
                if model:attrs["inheritance"]=model
            tag={0:"pointer",1:"reference",2:"ptr_to_member",3:"ptr_to_member",4:"rvalue_reference"}.get(mode)
            if tag is None:raise ValueError("Unsupported PDB pointer")
            place=where;todo=[t for bit,t in ((0x200,"volatile"),(0x400,"const")) if flags&bit]
            if todo:place=("plain",index)
            self._add(place,tag,**attrs)
            for i,t in enumerate(todo):
                new=where if i==len(todo)-1 else (t,index);self._add(new,t,type=("ref",place));place=new
            return self.entries[where]
        if kind in (0x1008,0x1009):
            if kind==0x1008:result,_,_,_,args=_get("IBBHI",raw,0);this=0
            else:result,_,this,_,_,_,args=_get("IIIBBHI",raw,0)
            return self._add(where,"subroutine",make=lambda e:self._parameters(args,this),type=self._link(result))
        if kind==0x1503:
            element,_=_get("II",raw,0);size,_=_number(raw,8);one=self._size(element)
            count=size//one if one and size%one==0 else None;e=self._add(where,"array",type=self._link(element),byte_size=size)
            e._children=[PdbEntry(("range",index),"subrange",{} if count is None else {"count":count},e)];return e
        return self._add(where,"unspecified",name=f"record {kind:#x}")
    def _basic(self,index,where):
        mode=index>>8&7;kind=index&255
        if index==0x103:return self._add(where,"unspecified",name="decltype(nullptr)",byte_size=self.abi["class"]//8)
        if mode:return self._add(where,"pointer",type=self._link(kind),byte_size=_POINTERS[mode])
        if kind in (0,3):return None
        if kind not in _BASIC:return self._add(where,"unspecified",name=f"basic type {kind:#x}")
        name,size=_BASIC[kind];return self._add(where,"base",name=name,byte_size=size,encoding=2 if name=="bool" else 4 if name in ("float","double") else 6 if name in ("char","signed char") else 8 if name=="unsigned char" else 7 if name.startswith(("unsigned","char","wchar")) else 5)
    def _size(self,index,depth=0):
        """Bytes of a type without building entries, because this also runs while the name table is being filled."""
        if depth>32:raise ValueError("PDB type chain too long")
        if index<0x1000:return _POINTERS.get(index>>8&7) or _BASIC.get(index&255,(None,None))[1]
        kind,at,end=self._record(index);raw=self._raw[at:end]
        if kind==0x1001:return self._size(_get("I",raw,0)[0],depth+1)
        if kind==0x1002:return _get("I",raw,4)[0]>>13&63 or self.abi["class"]//8
        if kind==0x1503:return _number(raw,8)[0]
        if kind in _RECORDS or kind==0x1507:
            head=self._head(kind,at,end)
            if head[0]&0x80:
                known=self._definitions.get(head[5] or head[4])
                if known is None:return None
                k,a,z=self._record(known);head=self._head(k,a,z)
                if head[0]&0x80:return None
            return head[2] if head[3] is None else self._size(head[3],depth+1)
        return None
    def _parameters(self,args,this):
        out=[PdbEntry(("this",this),"parameter",{"type":self._link(this),"artificial":True})] if this else []
        if not args:return out
        kind,at,end=self._record(args)
        if kind!=0x1201:raise ValueError("Invalid PDB argument list")
        n=_get("I",self._raw,at)[0]
        if n>1024 or at+4+4*n>end:raise ValueError("Invalid PDB argument list")
        for i,index in enumerate(_get(f"{n}I",self._raw,at+4)):
            out.append(PdbEntry(("argument",args,i),"parameter",{"type":self._link(index)}) if index else PdbEntry(("argument",args,i),"varargs",{}))
        return out
    def _method(self,parent,where,name,flags,index,slot):
        kind=flags>>2&7;attrs={"name":name,"accessibility":_ACCESS.get(flags&3),"virtuality":2 if kind in (5,6) else 1 if kind in (1,4) else None}
        if slot is not None:attrs["vtable_elem_location"]=slot//(self.abi["class"]//8)
        if flags&0x120 or name.startswith("__vecDelDtor") or name.startswith("`"):attrs["artificial"]=True
        k,at,_=self._record(index);this=args=0
        if k==0x1009:result,_,this,_,_,_,args=_get("IIIBBHI",self._raw,at)
        elif k==0x1008:result,_,_,_,args=_get("IBBHI",self._raw,at)
        else:raise ValueError("Invalid PDB member function")
        attrs["type"]=self._link(result);return PdbEntry(where,"subprogram",{k:v for k,v in attrs.items() if v is not None},parent,lambda e:self._parameters(args,this))
    def _fields(self,parent,index):
        out=[];seen=set()
        while index:
            if index in seen or len(seen)>4096:raise ValueError("Damaged PDB field list")
            seen.add(index);kind,at,end=self._record(index);raw=self._raw[at:end];list_=index;at=0;index=0
            if kind!=0x1203:raise ValueError("Invalid PDB field list")
            while at+2<=len(raw):
                if raw[at]>=0xf0:at+=max(1,raw[at]&15);continue
                if len(out)>=MAX_FIELDS:raise ValueError("PDB field cap")
                k,flags=_get("HH",raw,at);where=("field",list_,at);access=_ACCESS.get(flags&3);attrs={} if access is None else {"accessibility":access}
                if k==0x1404:index=_get("I",raw,at+4)[0];break
                if k in (0x1400,0x151a):
                    target=_get("I",raw,at+4)[0];place,at=_number(raw,at+8);out.append(PdbEntry(where,"inheritance",{**attrs,"type":self._link(target),"data_member_location":place},parent))
                elif k in (0x1401,0x1402):
                    target=_get("I",raw,at+4)[0];_,at=_number(raw,at+12);_,at=_number(raw,at)
                    if k==0x1401:out.append(PdbEntry(where,"inheritance",{**attrs,"type":self._link(target),"virtuality":1},parent))
                elif k==0x1502:
                    value,at=_number(raw,at+4);name,at=_text(raw,at);out.append(PdbEntry(where,"enumerator",{"name":name,"const_value":value},parent))
                elif k==0x1409:out.append(PdbEntry(where,"member",{"name":"_vptr$","artificial":True,"type":self._link(_get("I",raw,at+4)[0]),"data_member_location":0},parent));at+=8
                elif k==0x150d:
                    target=_get("I",raw,at+4)[0];place,at=_number(raw,at+8);name,at=_text(raw,at);attrs.update(name=name,type=self._link(target),data_member_location=place)
                    if target>=0x1000:
                        b,start,_=self._record(target)
                        if b==0x1205:target,width,shift=_get("IBB",self._raw,start);attrs.update(type=self._link(target),bit_size=width,data_bit_offset=8*place+shift)
                    out.append(PdbEntry(where,"member",attrs,parent))
                elif k==0x150e:name,nxt=_text(raw,at+8);out.append(PdbEntry(where,"member",{**attrs,"name":name,"type":self._link(_get("I",raw,at+4)[0]),"external":True,"declaration":True},parent));at=nxt
                elif k==0x1511:
                    target=_get("I",raw,at+4)[0];first=flags>>2&7 in (4,6);slot=_get("I",raw,at+8)[0] if first else None;name,at=_text(raw,at+(12 if first else 8));out.append(self._method(parent,where,name,flags,target,slot))
                elif k==0x150f:
                    list2=_get("I",raw,at+4)[0];name,at=_text(raw,at+8);m,a,z=self._record(list2)
                    if m!=0x1206:raise ValueError("Invalid PDB method list")
                    while a+8<=z:
                        flags,_,target=_get("HHI",self._raw,a);place=("method",list2,a);a+=8;slot=None
                        if flags>>2&7 in (4,6):slot=_get("I",self._raw,a)[0];a+=4
                        out.append(self._method(parent,place,name,flags,target,slot))
                elif k in (0x1510,0x1512):_,at=_text(raw,at+8)
                elif k in (0x140a,0x140b):at+=8
                elif k==0x140c:at+=12
                else:raise ValueError(f"Unsupported PDB field record {k:#x}")
        return out
    def symbol_records(self,stream,start,end):
        """(kind, body) of each CodeView symbol in one stream."""
        raw=self.stream(stream);end=min(end,len(raw));at=start
        while at+4<=end:
            size,kind=_get("HH",raw,at)
            if size<2 or at+2+size>end:raise ValueError("Damaged PDB symbol stream")
            yield kind,raw[at+4:at+2+size];at+=2+size
    def symbols(self):
        """Functions, data and public names. Dictionaries with the section address already turned into an RVA."""
        def row(kind,name,segment,offset,index,external,where,size=None):return {"kind":kind,"name":name,"rva":self.rva(segment,offset),"size_bytes":size,"external":external,"module":where,"type_index":index}
        for name,stream,size in self.modules:
            if stream is None or size<=4:continue
            where=re.split(r"[\\/]",name)[-1][:200]
            for k,b in self.symbol_records(stream,4,size):
                if k in _FUNCTIONS:
                    length=_get("I",b,12)[0];index,offset,segment=_get("IIH",b,24);yield row("function",_text(b,35)[0],segment,offset,index if k<0x1140 else None,_FUNCTIONS[k],where,length)
                elif k in _DATA:index,offset,segment=_get("IIH",b,0);yield row("data",_text(b,10)[0],segment,offset,index,_DATA[k],where)
        if self.symbol_stream!=0xffff:
            for k,b in self.symbol_records(self.symbol_stream,0,2**32):
                if k==0x110e:flags,offset,segment=_get("IIH",b,0);yield row("public",_text(b,10)[0],segment,offset,None,True,None)
                elif k in _DATA:index,offset,segment=_get("IIH",b,0);yield row("data",_text(b,10)[0],segment,offset,index,_DATA[k],None)
    def aliases(self):
        """Typedef names of unnamed records, which C code uses instead of a tag."""
        if self.symbol_stream==0xffff:return
        for k,b in self.symbol_records(self.symbol_stream,0,2**32):
            if k==0x1108:
                index=_get("I",b,0)[0];name=_text(b,4)[0]
                if index>=0x1000:
                    e=self.entries.get(("tpi",index))
                    if e is not None and e.tag in ("class","structure","union") and e.name is None and "<" not in name:yield name,e
