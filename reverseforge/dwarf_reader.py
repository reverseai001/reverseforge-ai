"""Bounded DWARF 2-5 entry reader using only the standard library. The binary is parsed as data, never loaded or run."""
import struct
import zlib
from pathlib import Path
from .evidence import is_link

MAX_FILE=64*1024*1024
MAX_SECTION=128*1024*1024
MAX_ENTRIES=400000
MACHINES={3:"EM_386",8:"EM_MIPS",20:"EM_PPC",21:"EM_PPC64",40:"EM_ARM",62:"EM_X86_64",183:"EM_AARCH64",243:"EM_RISCV"}
_PE={0x14c:("EM_386",32),0x8664:("EM_X86_64",64),0xaa64:("EM_AARCH64",64)}
_SECTIONS=("debug_info","debug_abbrev","debug_str","debug_line_str","debug_str_offsets","debug_types")
# Absolute relocations only, which is all that debug sections of a relocatable file need.
_RELOCATIONS={62:{1:8,10:4},183:{257:8,258:4},3:{1:4}}

TAGS={0x01:"array",0x02:"class",0x04:"enum",0x0d:"member",0x0f:"pointer",0x10:"reference",0x11:"compile_unit",0x13:"structure",0x15:"subroutine",0x16:"typedef",
      0x17:"union",0x1c:"inheritance",0x1f:"ptr_to_member",0x21:"subrange",0x24:"base",0x26:"const",0x28:"enumerator",0x2e:"subprogram",0x05:"parameter",0x18:"varargs",
      0x34:"variable",0x35:"volatile",0x37:"restrict",0x39:"namespace",0x3b:"unspecified",0x41:"type_unit",0x42:"rvalue_reference",0x47:"atomic",0x4a:"skeleton",
      0x2f:"template_type",0x30:"template_value",0x4106:"template_template",0x4107:"template_pack"}
ATTRS={0x02:"location",0x03:"name",0x0b:"byte_size",0x0c:"bit_offset",0x0d:"bit_size",0x13:"language",0x1c:"const_value",0x1d:"containing_type",0x22:"lower_bound",0x25:"producer",0x27:"prototyped",0x2f:"upper_bound",
       0x32:"accessibility",0x34:"artificial",0x37:"count",0x38:"data_member_location",0x3c:"declaration",0x3e:"encoding",0x3f:"external",0x47:"specification",
       0x49:"type",0x4c:"virtuality",0x4d:"vtable_elem_location",0x64:"object_pointer",0x69:"signature",0x6b:"data_bit_offset",0x6d:"enum_class",0x72:"str_offsets_base",
       0x76:"dwo_name",0x2130:"dwo_name",0x88:"alignment",0x8a:"deleted",0x8b:"defaulted",0x77:"reference",0x78:"rvalue_reference",0x2110:"template_name"}

class Block(bytes):
    """A location expression, kept apart from strings and plain constants."""

class _Cursor:
    def __init__(self,raw,order,at=0,end=None):self.raw=raw;self.order=order;self.at=at;self.end=len(raw) if end is None else end
    def take(self,n):
        if n<0 or self.at+n>self.end:raise ValueError("Truncated debug data")
        v=self.raw[self.at:self.at+n];self.at+=n;return v
    def u(self,n):return int.from_bytes(self.take(n),self.order)
    def uleb(self):
        v=shift=0
        while True:
            b=self.take(1)[0];v|=(b&127)<<shift;shift+=7
            if not b&128:return v
            if shift>70:raise ValueError("Oversized LEB128 value")
    def sleb(self):
        v=shift=0
        while True:
            b=self.take(1)[0];v|=(b&127)<<shift;shift+=7
            if not b&128:return v-(1<<shift) if b&64 else v
            if shift>70:raise ValueError("Oversized LEB128 value")
    def text(self):
        e=self.raw.find(b"\0",self.at,self.end)
        if e<0:raise ValueError("Unterminated debug string")
        v=self.raw[self.at:e];self.at=e+1;return v.decode("utf-8",errors="replace")

class Entry:
    __slots__=("offset","tag","attrs","children","parent","unit")
    def __init__(self,offset,tag,attrs,parent,unit):self.offset=offset;self.tag=tag;self.attrs=attrs;self.children=[];self.parent=parent;self.unit=unit
    def get(self,name,default=None):return self.attrs.get(name,default)
    @property
    def name(self):
        v=self.attrs.get("name");return v if type(v) is str and v else None

def _unpack(form,raw,at):
    try:return struct.unpack_from(form,raw,at)
    except (struct.error,OverflowError):raise ValueError("Truncated object file") from None

def _inflate(data,size):
    if size>MAX_SECTION:raise ValueError("Debug section exceeds size cap")
    d=zlib.decompressobj()
    try:out=d.decompress(data,size+1)
    except zlib.error:raise ValueError("Damaged compressed debug section") from None
    if len(out)!=size:raise ValueError("Compressed debug section size mismatch")
    return out

def _elf(raw):
    bits=_unpack("B",raw,4)[0];little=_unpack("B",raw,5)[0]
    if bits not in (1,2) or little not in (1,2):raise ValueError("Unsupported ELF header")
    e="<" if little==1 else ">";wide=bits==2
    kind,machine=_unpack(e+"HH",raw,16)
    shoff=_unpack(e+("Q" if wide else "I"),raw,40 if wide else 32)[0]
    entry,count,names=_unpack(e+"HHH",raw,58 if wide else 46)
    head=e+("IIQQQQIIQQ" if wide else "IIIIIIIIII")
    if not shoff or entry!=struct.calcsize(head) or not 0<count<0xff00 or names>=count:raise ValueError("Unsupported ELF section table")
    rows=[_unpack(head,raw,shoff+i*entry) for i in range(count)]
    def body(r):
        if r[1]==8:return b""
        if r[4]+r[5]>len(raw):raise ValueError("ELF section outside file")
        data=raw[r[4]:r[4]+r[5]]
        if r[2]&0x800:
            method=_unpack(e+"I",data,0)[0];size=_unpack(e+("Q" if wide else "I"),data,8 if wide else 4)[0]
            if method!=1:raise ValueError("Unsupported debug section compression")
            data=_inflate(data[24 if wide else 12:],size)
        return data
    table=body(rows[names]);out={};index={}
    for i,r in enumerate(rows):
        end=table.find(b"\0",r[0]);name=table[r[0]:end].decode("latin-1") if 0<=r[0]<len(table) and end>=0 else ""
        short=name[1:] if name.startswith(".debug") else "debug"+name[7:] if name.startswith(".zdebug") else ""
        if short not in _SECTIONS or r[1]==8:continue
        data=body(r)
        if name.startswith(".z"):
            if data[:4]!=b"ZLIB" or len(data)<12:raise ValueError("Damaged compressed debug section")
            data=_inflate(data[12:],int.from_bytes(data[4:12],"big"))
        if short in out and short not in ("debug_types","debug_info"):raise ValueError("More than one "+short+" section")
        # COMDAT groups give each type its own section in relocatable files.
        out.setdefault(short,[]).append(bytearray(data));index[i]=out[short][-1]
    if kind==1:
        known=_RELOCATIONS.get(machine)
        for r in rows:
            if r[1] not in (4,9) or r[7] not in index:continue
            if known is None:raise ValueError("Relocatable files of this machine are not supported; use the linked binary")
            data=index[r[7]];rel=body(r);sym=body(rows[r[6]]) if r[6]<count else b"";addend=r[1]==4
            form=e+("QQ" if wide else "II")+(("q" if wide else "i") if addend else "");step=struct.calcsize(form)
            for at in range(0,len(rel)-step+1,step):
                v=_unpack(form,rel,at);size=known.get(v[1]&0xffffffff if wide else v[1]&255);s=v[1]>>32 if wide else v[1]>>8
                if size is None:continue
                value=_unpack(e+("Q" if wide else "I"),sym,s*24+8 if wide else s*16+4)[0]
                if v[0]+size>len(data):raise ValueError("Relocation outside debug section")
                old=int.from_bytes(data[v[0]:v[0]+size],"little" if little==1 else "big") if not addend else v[2]
                data[v[0]:v[0]+size]=((value+old)&((1<<8*size)-1)).to_bytes(size,"little" if little==1 else "big")
    sections={k:[bytes(x) for x in v] for k,v in out.items()}
    return sections,{"machine":MACHINES.get(machine,machine),"class":64 if wide else 32,"little_endian":little==1},"ELF"

def _pe(raw):
    pe=_unpack("<I",raw,60)[0]
    if raw[pe:pe+4]!=b"PE\0\0":raise ValueError("Expected an ELF or PE file")
    machine,count,_,symbols,number,optional=_unpack("<HHIIIH",raw,pe+4)
    if machine not in _PE or not 0<count<=96:raise ValueError("Unsupported PE machine or section table")
    strings=symbols+18*number;sections={}
    for i in range(count):
        name,virtual,_,size,at=_unpack("<8sIIII",raw,pe+24+optional+40*i);name=name.rstrip(b"\0")
        # MinGW keeps long section names in the COFF string table.
        if name[:1]==b"/" and name[1:].isdigit() and symbols:
            start=strings+int(name[1:]);end=raw.find(b"\0",start,start+256);name=raw[start:end] if end>=0 else b""
        short=name.decode("latin-1")[1:]
        if short not in _SECTIONS:continue
        if at+size>len(raw):raise ValueError("PE section outside file")
        sections.setdefault(short,[]).append(raw[at:at+(min(size,virtual) if virtual else size)])
    return sections,{"machine":_PE[machine][0],"class":_PE[machine][1],"little_endian":True},"PE"

class Dwarf:
    """Every entry of one file, indexed by offset. Raises ValueError on damaged data instead of guessing."""
    def __init__(self,path):
        path=Path(path)
        if is_link(path) or not path.is_file() or not 0<path.stat().st_size<=MAX_FILE:raise ValueError("Expected a regular file up to 64 MiB")
        with path.open("rb") as f:raw=f.read(MAX_FILE+1)
        if len(raw)>MAX_FILE:raise ValueError("Expected a regular file up to 64 MiB")
        if raw[:4]==b"\x7fELF":sections,self.abi,self.format=_elf(raw)
        elif raw[:2]==b"MZ":sections,self.abi,self.format=_pe(raw)
        else:raise ValueError("Expected an ELF or PE file")
        self.sections=sections;self.order="little" if self.abi["little_endian"] else "big"
        self.entries={};self.signatures={};self.units=[];self.partial=False;self.split=False;self.versions=set();self._abbrevs={};self._count=0
        self.present=bool(sections.get("debug_info"))
        for name in ("debug_info","debug_types"):
            for part,data in enumerate(sections.get(name,[])):
                space=(name,part);at=0
                while at<len(data) and not self.partial:at=self._unit(space,data,at)
    def _section(self,name):return (self.sections.get(name) or [b""])[0]
    def _string(self,name,at):
        data=self._section(name)
        if not 0<=at<len(data):raise ValueError("Debug string outside section")
        return _Cursor(data,self.order,at).text()
    def _abbrev(self,at):
        if at in self._abbrevs:return self._abbrevs[at]
        data=self._section("debug_abbrev")
        if at>=len(data):raise ValueError("Abbreviation table outside section")
        c=_Cursor(data,self.order,at);table={}
        while True:
            code=c.uleb()
            if not code:break
            tag=c.uleb();children=c.u(1);specs=[]
            while True:
                a=c.uleb();f=c.uleb();implicit=c.sleb() if f==0x21 else None
                if not a and not f:break
                specs.append((ATTRS.get(a),f,implicit))
            table[code]=(TAGS.get(tag),bool(children),specs)
        self._abbrevs[at]=table;return table
    def _unit(self,space,data,start):
        c=_Cursor(data,self.order,start);length=c.u(4);wide=4
        if length==0xffffffff:length=c.u(8);wide=8
        elif length>=0xfffffff0:raise ValueError("Reserved debug unit length")
        end=c.at+length
        if end>len(data):raise ValueError("Debug unit outside section")
        if not length:return end
        c.end=end;version=c.u(2);signature=None
        if version not in (2,3,4,5):raise ValueError(f"Unsupported DWARF version {version}")
        if version==5:
            kind=c.u(1);address=c.u(1);abbrev=c.u(wide)
            if kind in (4,5):self.split=True;c.take(8)
            elif kind in (2,6):signature=c.u(8);target=c.u(wide)
        else:
            abbrev=c.u(wide);address=c.u(1)
            if space[0]=="debug_types":signature=c.u(8);target=c.u(wide)
        if address not in (4,8):raise ValueError("Unsupported debug address size")
        self.versions.add(version)
        unit={"space":space,"start":start,"wide":wide,"version":version,"address":address,"strings":None};table=self._abbrev(abbrev);self.units.append(unit)
        parent=None;late=[]
        while c.at<end:
            offset=c.at;code=c.uleb()
            if not code:
                if parent is None:break
                parent=parent.parent;continue
            if code not in table:raise ValueError("Unknown abbreviation code")
            self._count+=1
            if self._count>MAX_ENTRIES:self.partial=True;return end
            tag,children,specs=table[code];attrs={}
            entry=Entry((space,offset),tag,attrs,parent,unit)
            for name,form,implicit in specs:
                value=self._form(c,form,implicit,unit)
                if name is None or value is None or name in attrs:continue
                attrs[name]=value
                if type(value) is tuple and value[0]=="strx":late.append((attrs,name,value[1]))
            if parent is None:unit["root"]=entry
            else:parent.children.append(entry)
            self.entries[entry.offset]=entry
            if children:parent=entry
        root=unit.get("root")
        if root is not None:
            base=root.get("str_offsets_base");unit["strings"]=base if type(base) is int else (8 if wide==4 else 16) if version==5 else 0
            if root.get("dwo_name") is not None:self.split=True
            for attrs,name,i in late:
                table_=self._section("debug_str_offsets");at=unit["strings"]+i*wide
                attrs[name]=self._string("debug_str",int.from_bytes(_Cursor(table_,self.order,at).take(wide),self.order)) if table_ else None
        if signature is not None:self.signatures[signature]=(space,start+target)
        return end
    def _form(self,c,form,implicit,unit):
        wide=unit["wide"]
        if form==0x16:return self._form(c,c.uleb(),implicit,unit)
        if form in (0x0b,0x05,0x06,0x07):return c.u({0x0b:1,0x05:2,0x06:4,0x07:8}[form])
        if form==0x0f:return c.uleb()
        if form==0x0d:return c.sleb()
        if form==0x21:return implicit
        if form==0x08:return c.text()
        if form in (0x0e,0x1f):
            at=c.u(wide);return self._string("debug_str" if form==0x0e else "debug_line_str",at)
        if form in (0x1a,0x25,0x26,0x27,0x28):return ("strx",c.uleb() if form==0x1a else c.u(form-0x24))
        if form==0x0c:return bool(c.u(1))
        if form==0x19:return True
        if form in (0x11,0x12,0x13,0x14):return ("ref",(unit["space"],unit["start"]+c.u(1<<form-0x11)))
        if form==0x15:return ("ref",(unit["space"],unit["start"]+c.uleb()))
        if form==0x10:return ("ref",(("debug_info",0),c.u(unit["address"] if unit["version"]==2 else wide)))
        if form==0x20:return ("sig",c.u(8))
        if form==0x18:return Block(c.take(c.uleb()))
        if form in (0x0a,0x03,0x04,0x09):return Block(c.take(c.uleb() if form==0x09 else c.u({0x0a:1,0x03:2,0x04:4}[form])))
        if form==0x01:c.take(unit["address"]);return None
        if form==0x17:return c.u(wide)
        if form==0x1e:c.take(16);return None
        if form in (0x1b,0x22,0x23):c.uleb();return None
        if form in (0x29,0x2a,0x2b,0x2c):c.take(form-0x28);return None
        if form in (0x1c,0x24,0x1d,0x1f20,0x1f21):c.take({0x1c:4,0x24:8}.get(form,wide));return None
        raise ValueError(f"Unsupported DWARF form {form:#x}")
    def ref(self,entry,name="type"):
        """Entry an attribute points to, or None when the file does not hold it."""
        v=entry.get(name)
        if type(v) is not tuple:return None
        where=self.signatures.get(v[1]) if v[0]=="sig" else v[1] if v[0]=="ref" else None
        return self.entries.get(where)
