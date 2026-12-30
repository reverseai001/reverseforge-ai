"""Bounded readers for Android's binary manifest (AXML) and DEX class tables. Nothing is loaded or run."""
import struct

MAX_STRINGS=200_000
# Offsets may repeat, so a small file could ask for the same long text many times. The totals below stop that.
MAX_TEXT=65536
MAX_POOL_TEXT=8*1024*1024
MAX_DEX_TEXT=64*1024*1024
MAX_DEX_MEMBERS=262144
# Attribute names can be stripped from a manifest; their public resource IDs cannot.
_ATTRS={0x01010001:"label",0x01010003:"name",0x01010006:"permission",0x01010009:"protectionLevel",0x0101000f:"debuggable",0x01010010:"exported",0x01010018:"authorities",
        0x0101020c:"minSdkVersion",0x0101021b:"versionCode",0x0101021c:"versionName",0x01010270:"targetSdkVersion",0x01010271:"maxSdkVersion",0x01010280:"allowBackup",0x010104ea:"extractNativeLibs"}

def _get(form,raw,at):
    try:return struct.unpack_from("<"+form,raw,at)
    except (struct.error,OverflowError):raise ValueError("Truncated Android data") from None

def _pool(raw,at):
    _,head,size,count,_,flags,start,_=_get("HHIIIIII",raw,at)
    end=at+size
    if count>MAX_STRINGS or head<28 or end>len(raw) or (count and not head+4*count<=start<size):raise ValueError("Invalid string pool")
    out=[];total=0
    for i in range(count):
        p=at+start+_get("I",raw,at+head+4*i)[0]
        if p>=end:raise ValueError("String outside its pool")
        if flags&0x100:
            for _ in range(2):
                n=_get("B",raw,p)[0];p+=1
                if n&0x80:n=(n&0x7f)<<8|_get("B",raw,p)[0];p+=1
            code="utf-8"
        else:
            n=_get("H",raw,p)[0];p+=2
            if n&0x8000:n=(n&0x7fff)<<16|_get("H",raw,p)[0];p+=2
            n*=2;code="utf-16-le"
        total+=n
        if n>MAX_TEXT or total>MAX_POOL_TEXT:raise ValueError("Manifest text cap")
        if p+n>end:raise ValueError("String outside its pool")
        out.append(raw[p:p+n].decode(code,errors="replace"))
    return out

def elements(raw):
    """Manifest elements in order: (depth, tag, {attribute: value}). References stay as @0x… text."""
    kind,head,size=_get("HHI",raw,0)
    if kind!=3 or size>len(raw):raise ValueError("Not a binary Android manifest")
    at=head;strings=None;ids=[];depth=0;out=[]
    text=lambda i:strings[i] if strings and i<len(strings) else None
    while at+8<=size:
        kind,head,length=_get("HHI",raw,at)
        if length<8 or at+length>size:raise ValueError("Invalid manifest chunk")
        if kind==1:
            if strings is not None:raise ValueError("Repeated string pool")
            strings=_pool(raw,at)
        elif kind==0x180:ids=list(_get(f"{min((length-head)//4,100000)}I",raw,at+head))
        elif kind==0x102:
            p=at+head;_,name,start,width,count=_get("IIHHH",raw,p);attrs={}
            if width<20 or p+start+width*count>at+length:raise ValueError("Invalid manifest element")
            for i in range(count):
                _,key,value,_,_,form,data=_get("IIIHBBI",raw,p+start+width*i)
                label=_ATTRS.get(ids[key]) if key<len(ids) else None
                label=label or text(key) or (f"0x{ids[key]:08x}" if key<len(ids) else f"attribute-{key}")
                attrs.setdefault(label,(text(value) if value!=0xffffffff else text(data)) if form==3 else bool(data) if form==0x12 else f"@0x{data:08x}" if form in (1,2) else data-2**32 if form==0x10 and data>=2**31 else data)
            out.append((depth,text(name) or "",attrs));depth+=1
            if len(out)>50000 or depth>64:raise ValueError("Manifest element cap")
        elif kind==0x103:depth=max(0,depth-1)
        at+=length
    return out

def manifest(raw,rows=None):
    """Identity, SDK levels, permissions and components that the manifest declares."""
    rows=elements(raw) if rows is None else rows
    if not rows or rows[0][1]!="manifest":raise ValueError("Manifest root missing")
    top=rows[0][2];clip=lambda v:v[:500] if isinstance(v,str) else v
    r={"package":clip(top.get("package")),"version_code":top.get("versionCode"),"version_name":clip(top.get("versionName")),"split":clip(top.get("split")),"min_sdk":None,"target_sdk":None,"debuggable":False,"permissions":[],"declared_permissions":[],"components":[]}
    component=None
    for depth,tag,a in rows[1:]:
        name=clip(a.get("name"))
        if depth==1 and tag=="uses-sdk":r["min_sdk"]=a.get("minSdkVersion");r["target_sdk"]=a.get("targetSdkVersion")
        elif depth==1 and tag in ("uses-permission","uses-permission-sdk-23"):r["permissions"].append(name)
        elif depth==1 and tag=="permission":r["declared_permissions"].append(name)
        elif depth==1 and tag=="application":r["debuggable"]=a.get("debuggable") is True;r["application"]=name;r["label"]=clip(a.get("label"))
        elif depth==2 and tag in ("activity","activity-alias","service","receiver","provider"):component={"kind":tag,"name":name,"exported":a.get("exported"),"permission":clip(a.get("permission")),"actions":[]};r["components"].append(component)
        elif depth==4 and tag=="action" and component is not None:component["actions"].append(name)
        elif depth<=2:component=None
    if sum(len(v) for c in r["components"] for v in [c["name"],c["permission"],*c["actions"]] if isinstance(v,str))+sum(len(v) for k in ("permissions","declared_permissions") for v in r[k] if isinstance(v,str))>MAX_POOL_TEXT//4 or len(r["components"])>10000:raise ValueError("Manifest output cap")
    r["permissions"]=sorted({p for p in r["permissions"] if p})
    return r

def _uleb(raw,p):
    v=shift=0
    while shift<35:
        b=_get("B",raw,p)[0];p+=1;v|=(b&0x7f)<<shift;shift+=7
        if b<0x80:return v,p
    raise ValueError("Invalid DEX number")

def java_name(descriptor):return descriptor[1:-1].replace("/",".") if descriptor[:1]=="L" and descriptor[-1:]==";" else descriptor

class Dex:
    def __init__(self,raw):
        if raw[:4]!=b"dex\n" or _get("I",raw,40)[0]!=0x12345678:raise ValueError("Unsupported DEX file")
        self.raw=raw;self.version=raw[4:7].decode("ascii",errors="replace")
        self.strings,self.string_at,self.types,self.type_at,_,_,_,_,self.methods,self.method_at,self.classes,self.class_at=_get("12I",raw,56)
        if self.string_at+4*self.strings>len(raw) or self.type_at+4*self.types>len(raw) or self.method_at+8*self.methods>len(raw) or self.class_at+32*self.classes>len(raw) or self.classes>200000:raise ValueError("Invalid DEX table")
        self.text=0;self.members=0
    def string(self,i):
        if i>=self.strings:raise ValueError("DEX string outside table")
        _,p=_uleb(self.raw,_get("I",self.raw,self.string_at+4*i)[0]);e=self.raw.find(b"\0",p,p+MAX_TEXT+1)
        if e<0:raise ValueError("DEX string cap")
        self.text+=e-p
        if self.text>MAX_DEX_TEXT:raise ValueError("DEX text cap")
        return self.raw[p:e].decode("utf-8",errors="replace")
    def type(self,i):
        if i>=self.types:raise ValueError("DEX type outside table")
        return self.string(_get("I",self.raw,self.type_at+4*i)[0])
    def class_rows(self):
        """(class name, parent name, offset of member data)."""
        for i in range(self.classes):
            kind,_,parent,_,_,_,data,_=_get("8I",self.raw,self.class_at+32*i);yield java_name(self.type(kind)),None if parent==0xffffffff else java_name(self.type(parent)),data
    def method_names(self,data):
        if not data:return []
        p=data;counts=[]
        for _ in range(4):n,p=_uleb(self.raw,p);counts.append(n)
        self.members+=sum(counts)
        if self.members>MAX_DEX_MEMBERS:raise ValueError("DEX member cap")
        for _ in range(counts[0]+counts[1]):_,p=_uleb(self.raw,p);_,p=_uleb(self.raw,p)
        out=[]
        for n in counts[2:]:
            index=0
            for _ in range(n):
                step,p=_uleb(self.raw,p);_,p=_uleb(self.raw,p);_,p=_uleb(self.raw,p);index+=step
                if index>=self.methods:raise ValueError("DEX method outside table")
                out.append(self.string(_get("I",self.raw,self.method_at+8*index+4)[0]))
        return out
