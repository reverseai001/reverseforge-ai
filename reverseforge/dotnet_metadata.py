"""Bounded reader for .NET assembly metadata (ECMA-335): type names, references and custom attributes. Nothing is loaded or run."""
import struct
from pathlib import Path
from .evidence import is_link,read_bounded

MAX_ASSEMBLY=64*1024*1024
MAX_ROWS=1_000_000
# Column kinds: 2 and 4 are plain integers, S string, G GUID, B blob, a number after T a table, other letters a coded index.
_CODED={"TypeDefOrRef":(2,(2,1,27)),"HasConstant":(2,(4,8,23)),"HasCustomAttribute":(5,(6,4,1,2,8,9,10,0,14,23,20,17,26,27,32,35,38,39,40,42,44,43)),"HasFieldMarshal":(1,(4,8)),"HasDeclSecurity":(2,(2,6,32)),
        "MemberRefParent":(3,(2,1,26,6,27)),"HasSemantics":(1,(20,23)),"MethodDefOrRef":(1,(6,10)),"MemberForwarded":(1,(4,6)),"Implementation":(2,(38,35,39)),"CustomAttributeType":(3,(None,None,6,10,None)),
        "ResolutionScope":(2,(0,26,35,1)),"TypeOrMethodDef":(1,(2,6))}
_TABLES={0:("2","S","G","G","G"),1:("ResolutionScope","S","S"),2:("4","S","S","TypeDefOrRef","T4","T6"),3:("T4",),4:("2","S","B"),5:("T6",),6:("4","2","2","S","B","T8"),7:("T8",),8:("2","2","S"),9:("T2","TypeDefOrRef"),10:("MemberRefParent","S","B"),
         11:("2","HasConstant","B"),12:("HasCustomAttribute","CustomAttributeType","B"),13:("HasFieldMarshal","B"),14:("2","HasDeclSecurity","B"),15:("2","4","T2"),16:("4","T4"),17:("B",),18:("T2","T20"),19:("T20",),20:("2","S","TypeDefOrRef"),
         21:("T2","T23"),22:("T23",),23:("2","S","B"),24:("2","T6","HasSemantics"),25:("T2","MethodDefOrRef","MethodDefOrRef"),26:("S",),27:("B",),28:("2","MemberForwarded","S","T26"),29:("4","T4"),30:("4","4"),31:("4",),
         32:("4","2","2","2","2","4","B","S","S"),33:("4",),34:("4","4","4"),35:("2","2","2","2","4","B","S","S","B"),36:("4","T35"),37:("4","4","4","T35"),38:("4","S","B"),39:("4","4","S","S","Implementation"),40:("4","4","S","Implementation"),
         41:("T2","T2"),42:("2","2","TypeOrMethodDef","S"),43:("MethodDefOrRef","B"),44:("T42","TypeDefOrRef")}

def _get(form,raw,at):
    try:return struct.unpack_from("<"+form,raw,at)
    except (struct.error,OverflowError):raise ValueError("Truncated .NET metadata") from None

class NotManaged(ValueError):pass

class Assembly:
    def __init__(self,path):
        path=Path(path)
        if is_link(path) or not path.is_file():raise ValueError("Expected a regular local DLL")
        raw=self.raw=read_bounded(path,MAX_ASSEMBLY)
        if raw[:2]!=b"MZ":raise NotManaged("Not a PE file")
        pe=_get("I",raw,60)[0]
        if raw[pe:pe+4]!=b"PE\0\0":raise NotManaged("Not a PE file")
        count,optional=_get("H",raw,pe+6)[0],_get("H",raw,pe+20)[0];kind=_get("H",raw,pe+24)[0]
        if kind not in (0x10b,0x20b) or not 0<count<=96:raise ValueError("Unsupported PE header")
        head=pe+24+(92 if kind==0x10b else 108);number=_get("I",raw,head)[0]
        self.sections=[_get("IIII",raw,pe+24+optional+40*i+8) for i in range(count)]
        rva,size=_get("II",raw,head+4+8*14) if number>14 else (0,0)
        if not rva or size<72:raise NotManaged("Not a .NET assembly")
        rva,size=_get("II",raw,self.offset(rva,72)+8);self._streams(self.offset(rva,size),size)
    def offset(self,rva,size):
        for virtual,address,length,at in self.sections:
            if address<=rva and rva+size<=address+length and at+rva-address+size<=len(self.raw):return at+rva-address
        raise ValueError(".NET metadata outside file data")
    def _streams(self,at,size):
        raw=self.raw
        if raw[at:at+4]!=b"BSJB":raise ValueError("Invalid .NET metadata header")
        length=_get("I",raw,at+12)[0]
        if length>256:raise ValueError("Invalid .NET metadata header")
        p=at+16+length;n=_get("H",raw,p+2)[0];p+=4;found={}
        if n>16:raise ValueError(".NET stream cap")
        for _ in range(n):
            o,s=_get("II",raw,p);e=raw.find(b"\0",p+8,p+41)
            if e<0 or o+s>size:raise ValueError("Invalid .NET stream")
            found.setdefault(raw[p+8:e].decode("ascii",errors="replace"),raw[at+o:at+o+s]);p+=8+((e-p-8)//4+1)*4
        self.strings=found.get("#Strings",b"");self.blobs=found.get("#Blob",b"");self.texts=found.get("#US",b"");table=found.get("#~")
        if table is None:raise ValueError("Unsupported .NET table stream")
        self._tables(table)
    def _tables(self,t):
        heaps=_get("B",t,6)[0];valid=_get("Q",t,8)[0];at=24;rows={}
        for i in range(64):
            if valid>>i&1:
                if i not in _TABLES:raise ValueError("Unsupported .NET table")
                rows[i]=_get("I",t,at)[0];at+=4
                if rows[i]>MAX_ROWS:raise ValueError(".NET table cap")
        if heaps&0x40:at+=4
        def width(c):
            if c in ("2","4"):return int(c)
            if c in "SGB":return 4 if heaps&{"S":1,"G":2,"B":4}[c] else 2
            if c[0]=="T" and c[1:].isdigit():return 4 if rows.get(int(c[1:]),0)>=65536 else 2
            bits,targets=_CODED[c];return 4 if max(rows.get(x,0) for x in targets if x is not None)>=1<<16-bits else 2
        self.count=rows;self._at={};self._form={}
        for i in sorted(rows):
            form="<"+"".join({2:"H",4:"I"}[width(c)] for c in _TABLES[i]);self._at[i]=at;self._form[i]=struct.Struct(form);at+=self._form[i].size*rows[i]
        if at>len(t):raise ValueError("Truncated .NET tables")
        self._data=t
    def row(self,table,index):
        """One row, counted from 1 as metadata tokens do."""
        if not 1<=index<=self.count.get(table,0):raise ValueError(".NET row outside table")
        return self._form[table].unpack_from(self._data,self._at[table]+(index-1)*self._form[table].size)
    def rows(self,table):return (self.row(table,i) for i in range(1,self.count.get(table,0)+1))
    @staticmethod
    def coded(kind,value):
        bits,targets=_CODED[kind];tag=value&(1<<bits)-1
        if tag>=len(targets) or targets[tag] is None:raise ValueError("Invalid .NET coded index")
        return targets[tag],value>>bits
    def string(self,at):
        e=self.strings.find(b"\0",at)
        if e<0 or at>len(self.strings):raise ValueError(".NET string outside heap")
        return self.strings[at:e].decode("utf-8",errors="replace")[:1000]
    def blob(self,at):
        first=_get("B",self.blobs,at)[0]
        if first<0x80:size,at=first,at+1
        elif first<0xc0:size,at=(first&0x3f)<<8|_get("B",self.blobs,at+1)[0],at+2
        else:size,at=int.from_bytes(self.blobs[at:at+4],"big")&0x1fffffff,at+4
        if at+size>len(self.blobs):raise ValueError(".NET blob outside heap")
        return self.blobs[at:at+size]
    def type_name(self,table,index):
        """Full name of a TypeDef or TypeRef, or None for generic instances."""
        if not index:return None
        if table==1:_,n,s=self.row(1,index)
        elif table==2:_,n,s,_,_,_=self.row(2,index)
        else:return None
        name=self.string(n);space=self.string(s);return space+"."+name if space else name
    def references(self):return [{"name":self.string(r[6]),"version":".".join(map(str,r[:4]))} for r in self.rows(35)]
    def identity(self):
        if not self.count.get(32):return None
        r=self.row(32,1);return {"name":self.string(r[7]),"version":".".join(map(str,r[1:5]))}
    def attributes(self,names):
        """{(owner table, owner row): [(attribute name, fixed arguments)]} for attributes whose class name is wanted."""
        out={};owners=self._method_owners()
        for parent,kind,value in self.rows(12):
            table,index=self.coded("CustomAttributeType",kind)
            if table==10:
                p,_,signature=self.row(10,index);t,i=self.coded("MemberRefParent",p)
                if t not in (1,2):continue
            else:
                signature=self.row(6,index)[4];t,i=2,owners(index)
            name=self.type_name(t,i)
            if name not in names:continue
            try:arguments=_arguments(self.blob(signature),self.blob(value))
            except ValueError:arguments=None
            out.setdefault(self.coded("HasCustomAttribute",parent),[]).append((name,arguments))
        return out
    def _method_owners(self):
        from bisect import bisect_right
        starts=[r[5] for r in self.rows(2)]
        return lambda method:bisect_right(starts,method)
    def methods(self,index):
        """(row, name) of each method that a type defines."""
        start=self.row(2,index)[5];end=self.row(2,index+1)[5] if index<self.count[2] else self.count.get(6,0)+1
        return [(i,self.string(self.row(6,i)[3])) for i in range(start,min(end,self.count.get(6,0)+1))]

def _packed(raw,at):
    b=_get("B",raw,at)[0]
    if b<0x80:return b,at+1
    if b<0xc0:return (b&0x3f)<<8|_get("B",raw,at+1)[0],at+2
    if at+4>len(raw):raise ValueError("Truncated .NET number")
    return int.from_bytes(raw[at:at+4],"big")&0x1fffffff,at+4

def _arguments(signature,value):
    """Fixed constructor arguments. Text and System.Type become strings, enums become integers."""
    if _get("H",value,0)[0]!=1:raise ValueError("Invalid attribute value")
    count,at=_packed(signature,1);at+=1;kinds=[]
    def kind(at):
        k=_get("B",signature,at)[0];at+=1
        if k in (0x11,0x12):_,at=_packed(signature,at)
        if k==0x1d:inner,at=kind(at);return ("array",inner),at
        return k,at
    if count>32:raise ValueError("Attribute argument cap")
    for _ in range(count):k,at=kind(at);kinds.append(k)
    p=2
    def read(k):
        nonlocal p
        if isinstance(k,tuple):
            n=_get("I",value,p)[0];p+=4
            if n==0xffffffff:return None
            if n>1024:raise ValueError("Attribute array cap")
            return [read(k[1]) for _ in range(n)]
        if k in (0x0e,0x12):
            if value[p:p+1]==b"\xff":p+=1;return None
            n,p=_packed(value,p)
            if p+n>len(value):raise ValueError("Truncated attribute text")
            text=value[p:p+n].decode("utf-8",errors="replace")[:1000];p+=n;return text
        form={2:"?",3:"H",4:"b",5:"B",6:"h",7:"H",8:"i",9:"I",0x0a:"q",0x0b:"Q",0x0c:"f",0x0d:"d",0x11:"i"}.get(k)
        if form is None:raise ValueError("Unsupported attribute argument")
        v=_get(form,value,p)[0];p+=struct.calcsize(form);return v
    return [read(k) for k in kinds]
