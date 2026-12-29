"""What is inside a program: classes with their members, who uses whom, texts, dependencies. Read by this engine from the program's own tables.

    read(path)              .NET, JAR, APK, DEX, PE and ELF, with no other tool. Nothing is run.
    write(path,out)         the same as a run that knowledge.py can index
    source(path,out,work)   a run with the code that ILSpy or JADX writes, with the users and texts of read()

Names, signatures and calls of managed programs come from tables that the program itself needs, so they are observed. For native
programs only what they import and export is there; their functions need Ghidra. A name says nothing about what the code does.
"""
import functools
import json
import re
import shutil
import struct
import zipfile
from pathlib import Path
from .android_apk import _DEX,_members,_read
from .android_binary import Dex,_uleb
from .dotnet_metadata import Assembly,_get,_packed
from .evidence import digest_bytes,is_link
from .identify import identify
from .largefiles import MIB,stream_hash

MOST=20000        # classes of one program
METHODS=400       # shown for one class
NEAR=12           # calls and texts shown for one method
LINE=100
SOURCE=200_000    # characters of one source file
EXPORT=60*MIB
OUTLINE,CODE="outline-run.json","code-run.json"
_LIBRARY=re.compile(r"(?:android|androidx|kotlin|kotlinx|java|javax|com\.google|com\.android|okhttp3|okio|org\.jetbrains|System|Microsoft|Mono|Unity|UnityEngine|TMPro|Newtonsoft)\.")
def _clean(v,most=LINE):v="".join(c if c.isprintable() else " " for c in v[:4*most]);v=" ".join(v.split());return v if len(v)<=most else v[:most]+"…"

class Class:
    """One class while it is read. uses: other classes and what of them; texts: strings in its code."""
    __slots__=("name","head","fields","methods","uses","outside","total","closed")
    def __init__(self,name,head):self.name=name;self.head=head;self.fields=[];self.methods=[];self.uses=set();self.outside=set();self.total=0;self.closed=0
    def method(self,line,calls=(),texts=()):
        self.total+=1
        if len(self.methods)<METHODS:self.methods.append((line,list(dict.fromkeys(calls)),list(dict.fromkeys(t for t in map(_clean,texts) if len(t)>1))))
    def text(self):
        out=[self.head,*("  "+f for f in self.fields[:METHODS])]
        for line,calls,texts in self.methods:
            out.append("  "+line)
            if calls:out.append("    calls "+", ".join(calls[:NEAR])+(f", and {len(calls)-NEAR} more" if len(calls)>NEAR else ""))
            if texts:out.append("    texts "+", ".join(json.dumps(t,ensure_ascii=False) for t in texts[:NEAR]))
        if self.total>len(self.methods) or len(self.fields)>METHODS:out.append(f"  … {self.total} methods and {len(self.fields)} fields in all")
        return "\n".join(out)
    def cut(self):return self.total>len(self.methods) or len(self.fields)>METHODS or self.closed>0

# ---- .NET

_BASIC={1:"void",2:"bool",3:"char",4:"sbyte",5:"byte",6:"short",7:"ushort",8:"int",9:"uint",10:"long",11:"ulong",12:"float",13:"double",14:"string",22:"typedref",24:"nint",25:"nuint",28:"object"}
# Bytes after an instruction: ECMA-335, partition III. What is not here has none; 0x45 is a table of jumps.
_IL={**{c:1 for c in (*range(0x0e,0x14),0x1f,*range(0x2b,0x38),0xde)},**{c:4 for c in (0x20,0x22,0x27,0x28,0x29,*range(0x38,0x45),0x6f,0x70,0x71,0x72,0x73,0x74,0x75,0x79,*range(0x7b,0x82),0x8c,0x8d,0x8f,0xa3,0xa4,0xa5,0xc2,0xc6,0xd0,0xdd)},0x21:8,0x23:8}
_IL2={**{c:2 for c in range(0x09,0x0f)},0x06:4,0x07:4,0x12:1,0x15:4,0x16:4,0x19:1,0x1c:4}
_CALLS={0x27,0x28,0x6f,0x73};_FIELDS=set(range(0x7b,0x81));_TYPES={0x74,0x75,0x79,0x8c,0x8d,0xa5,0xd0}
_MADE=re.compile(r"(^|/)<")

class Net(Assembly):
    def __init__(self,path):
        super().__init__(path);self.outer={n:o for n,o in self.rows(41)};self.whole=functools.lru_cache(None)(self._whole);self.member=functools.lru_cache(None)(self._member);self.of_method=self._method_owners()
        starts=[r[4] for r in self.rows(2)]
        from bisect import bisect_right
        self.of_field=lambda f:bisect_right(starts,f)
    def _whole(self,table,index,depth=0):
        """Name with the classes around it, as Outer/Inner."""
        if depth>8:raise ValueError("Invalid nesting of .NET types")
        name=self.type_name(table,index)
        if table==2 and index in self.outer:return self._whole(2,self.outer[index],depth+1)+"/"+name
        if table==1:
            t,i=self.coded("ResolutionScope",self.row(1,index)[0])
            if t==1 and i:return self._whole(1,i,depth+1)+"/"+name
        return name or "?"
    def named(self,token,depth=0):
        """A coded type: the class itself, without its arguments."""
        t,i=self.coded("TypeDefOrRef",token)
        if t==27:return self.shape(self.blob(self.row(27,i)[0]),0,depth+1)[0]
        return self.whole(t,i) if i else None
    def shape(self,b,p,depth=0):
        """One type of a signature, and where the next one starts."""
        if depth>16:raise ValueError("Invalid .NET signature")
        k=_get("B",b,p)[0];p+=1;go=lambda q:self.shape(b,q,depth+1)
        if k in _BASIC:return _BASIC[k],p
        if k in (15,16,29,69):
            t,p=go(p);return {15:t+"*",16:"ref "+t,29:t+"[]",69:t}[k],p
        if k in (17,18):n,p=_packed(b,p);return self.named(n,depth) or "?",p
        if k in (19,30):n,p=_packed(b,p);return ("T" if k==19 else "M")+str(n),p
        if k in (31,32):_,p=_packed(b,p);return go(p)
        if k==20:
            t,p=go(p);rank,p=_packed(b,p)
            for _ in range(2):
                n,p=_packed(b,p)
                for _ in range(n):_,p=_packed(b,p)
            return t+"["+","*(rank-1)+"]",p
        if k==21:
            t,p=go(p);n,p=_packed(b,p);a=[]
            for _ in range(n):x,p=go(p);a.append(x)
            return re.sub(r"`\d+","",t)+"<"+", ".join(a)+">",p
        if k==27:
            _,args,p=self.signature(b,p,depth+1);return "delegate*",p
        raise ValueError("Unknown .NET signature")
    def signature(self,b,p=0,depth=0):
        how=_get("B",b,p)[0];p+=1
        if how&0x10:_,p=_packed(b,p)
        n,p=_packed(b,p);back,p=self.shape(b,p,depth);args=[]
        for _ in range(min(n,256)):
            if b[p:p+1]==b"\x41":p+=1
            a,p=self.shape(b,p,depth);args.append(a)
        return back,args,p
    def _member(self,token):
        """(class, member, is it of this program) of a token in code."""
        t,i=token>>24,token&0xffffff
        if t==0x2b:t,i=self.coded("MethodDefOrRef",self.row(43,i)[0])
        if t==6:return self.whole(2,self.of_method(i)),self.string(self.row(6,i)[3]),True
        if t==4:return self.whole(2,self.of_field(i)),self.string(self.row(4,i)[1]),True
        if t==10:
            p,n,_=self.row(10,i);kind,j=self.coded("MemberRefParent",p);name=self.string(n)
            if kind==6:return self.whole(2,self.of_method(j)),name,True
            if kind==27:where=self.shape(self.blob(self.row(27,j)[0]),0)[0].split("<",1)[0]
            else:where=self.whole(kind,j) if kind in (1,2) else "?"
            return where,name,kind==2
        if t in (1,2,27):return ((self.whole(t,i) if t!=27 else self.shape(self.blob(self.row(27,i)[0]),0)[0]),None,t==2)
        return None,None,False
    def texts_at(self,at):
        try:
            n,p=_packed(self.texts,at);return self.texts[p:p+(n&~1)].decode("utf-16-le","replace")
        except ValueError:return ""
    def code(self,rva):
        """Where the instructions of a method are."""
        at=self.offset(rva,1);first=self.raw[at]
        if first&3==2:return at+1,first>>2
        if first&3!=3:raise ValueError("Unknown .NET method body")
        flags,=_get("H",self.raw,self.offset(rva,12));size,=_get("I",self.raw,at+4);return at+4*(flags>>12),size
    def body(self,rva):
        """Tokens in the code of one method: (kind, token)."""
        at,size=self.code(rva);raw=self.raw;end=at+size
        if end>len(raw):raise ValueError("Truncated .NET method")
        while at<end:
            op=raw[at];at+=1
            if op==0xfe:
                op=raw[at];at+=1;n=_IL2.get(op,0)
                if op in (6,7):yield "call",struct.unpack_from("<I",raw,at)[0]
            elif op==0x45:n=4+4*struct.unpack_from("<I",raw,at)[0]
            else:
                n=_IL.get(op,0)
                if op==0x72:yield "text",struct.unpack_from("<I",raw,at)[0]&0xffffff
                elif op in _CALLS:yield "call",struct.unpack_from("<I",raw,at)[0]
                elif op in _FIELDS:yield "field",struct.unpack_from("<I",raw,at)[0]
                elif op in _TYPES:yield "type",struct.unpack_from("<I",raw,at)[0]
            at+=n
        if at!=end:raise ValueError("Invalid .NET code")

_SEEN={0:"private",1:"private",2:"private protected",3:"internal",4:"protected",5:"protected internal",6:"public"}
def _dotnet(path):
    a=Net(path);out={};bad=0;count=a.count.get(2,0);fields=a.count.get(4,0);parents={}
    for c,i in a.rows(9):parents.setdefault(c,[]).append(a.named(i) or "?")
    for i in range(1,count+1):
        name=a.whole(2,i)
        if name=="<Module>" or name.startswith("<PrivateImplementationDetails>"):continue
        flags,_,_,base,first,_=a.row(2,i);made=bool(_MADE.search(name));top=re.split(r"/<",name,maxsplit=1)[0] if made else name
        base=a.named(base) if base else None;kind="interface" if flags&0x20 else {"System.Enum":"enum","System.ValueType":"struct","System.MulticastDelegate":"delegate"}.get(base,"class")
        c=out.get(top)
        if c is None or not made:
            mine=[x for x in ([base] if base not in (None,"System.Object","System.Enum","System.ValueType","System.MulticastDelegate") else [])+parents.get(i,[])]
            new=Class(top,f"{'public ' if flags&7 in (1,2) else ''}{'static ' if flags&0x180==0x180 else 'abstract ' if flags&0x80 and kind=='class' else ''}{kind} {top}"+(" : "+", ".join(mine) if mine else ""))
            if c:new.uses|=c.uses;new.outside|=c.outside;new.methods+=c.methods;new.total=c.total
            c=out[top]=new;c.uses|=set(mine)
        last=a.row(2,i+1)[4] if i<count else fields+1
        for f in range(first,min(last,fields+1)) if not made else ():
            how,n,sig=a.row(4,f);n=a.string(n)
            if n.startswith("<") or n=="value__":continue
            try:kind_=a.shape(a.blob(sig),1)[0]
            except ValueError:kind_="?";bad+=1
            c.fields.append(f"field {_SEEN.get(how&7,'private')} {'const ' if how&0x40 else 'static ' if how&0x10 else ''}{kind_} {n}")
        for m,n in a.methods(i):
            rva,_,how,_,sig,named=a.row(6,m);calls=[];texts=[]
            try:back,args,_=a.signature(a.blob(sig))
            except ValueError:back,args="?",["?"];bad+=1
            end=a.row(6,m+1)[5] if m<a.count.get(6,0) else a.count.get(8,0)+1;name_of={j:a.string(w) for _,j,w in (a.row(8,x) for x in range(named,min(end,a.count.get(8,0)+1)))}
            if rva:
                try:
                    for what,token in a.body(rva):
                        if what=="text":texts.append(a.texts_at(token));continue
                        try:where,member,_=a.member(token)
                        except ValueError:continue
                        if not where:continue
                        c.uses.add(where)
                        if what=="call" and member and not _MADE.search(where):calls.append(f"{where}.{member}")
                except (ValueError,struct.error,IndexError):bad+=1;c.closed+=1
            c.outside|=set(calls)
            if made or n.startswith("<"):c.method(f"inner {name.rsplit('/',1)[-1] if made else ''}.{n}".replace(" .",""),calls,texts) if calls or texts else None
            else:c.method(f"method {_SEEN.get(how&7,'private')} {'static ' if how&0x10 else 'virtual ' if how&0x40 else ''}{back} {n}({', '.join(' '.join(x for x in (t,name_of.get(j)) if x) for j,t in enumerate(args,1))})",calls,texts)
    who=a.identity() or {};more=[("identity",{"name":who.get("name"),"version":who.get("version"),"classes":len(out)},"observed"),("dependencies",[f"{r['name']} {r['version']}" for r in a.references()],"observed")]
    natives=sorted({a.string(r[0]) for r in a.rows(26)})
    if natives:more.append(("native libraries",natives,"observed"))
    return list(out.values()),more,bad

# ---- Java: class files and DEX

_JAVA={"B":"byte","C":"char","D":"double","F":"float","I":"int","J":"long","S":"short","Z":"boolean","V":"void"}
def _java_type(d,p=0):
    n=0
    while d[p:p+1]=="[":n+=1;p+=1
    if d[p:p+1]=="L":e=d.index(";",p);return d[p+1:e].replace("/",".")+"[]"*n,e+1
    return _JAVA.get(d[p:p+1],"?")+"[]"*n,p+1
def _java_method(d):
    """(return type, arguments) of a descriptor such as (ILjava/lang/String;)V."""
    p=1;args=[]
    while d[p:p+1] not in (")",""):a,p=_java_type(d,p);args.append(a)
    return _java_type(d,p+1)[0],args
def _java_flags(f):return ("public " if f&1 else "private " if f&2 else "protected " if f&4 else "")+("static " if f&8 else "")
_CONST={3:4,4:4,5:8,6:8,7:2,8:2,9:4,10:4,11:4,12:4,15:3,16:2,17:4,18:4,19:2,20:2}
def _class_file(raw):
    """One class file. Its calls are known for the class, not for each method."""
    if raw[:4]!=b"\xca\xfe\xba\xbe":raise ValueError("Not a class file")
    count,=struct.unpack_from(">H",raw,8);p=10;pool=[None]*count;i=1
    while i<count:
        k=raw[p];p+=1
        if k==1:n,=struct.unpack_from(">H",raw,p);pool[i]=(1,raw[p+2:p+2+n].decode("utf-8","replace"));p+=2+n
        elif k in _CONST:
            n=_CONST[k];pool[i]=(k,struct.unpack_from(">HH",raw,p) if n==4 and k not in (3,4) else struct.unpack_from(">H",raw,p)) if k not in (3,4,5,6,15) else (k,());p+=n
        else:raise ValueError("Unknown entry in a class file")
        i+=2 if k in (5,6) else 1
    text=lambda i:pool[i][1] if 0<i<count and pool[i] and pool[i][0]==1 else "?";klass=lambda i:text(pool[i][1][0]).replace("/",".") if 0<i<count and pool[i] and pool[i][0]==7 else "?"
    flags,me,base,n=struct.unpack_from(">4H",raw,p);p+=8;faces=[klass(x) for x in struct.unpack_from(f">{n}H",raw,p)];p+=2*n;name=klass(me);base=klass(base) if base else None
    mine=[x for x in [base,*faces] if x and x!="java.lang.Object"];c=Class(name,f"{'public ' if flags&1 else ''}{'interface' if flags&0x200 else 'enum' if flags&0x4000 else 'class'} {name}"+(" : "+", ".join(mine) if mine else ""));c.uses|=set(mine)
    for what in ("field","method"):
        n,=struct.unpack_from(">H",raw,p);p+=2
        for _ in range(n):
            f,a,d,k=struct.unpack_from(">4H",raw,p);p+=8
            for _ in range(k):p+=6+struct.unpack_from(">I",raw,p+2)[0]
            try:
                if what=="field":c.fields.append(f"field {_java_flags(f)}{_java_type(text(d))[0]} {text(a)}")
                else:back,args=_java_method(text(d));c.method(f"method {_java_flags(f)}{back} {text(a)}({', '.join(args)})")
            except ValueError:c.closed+=1
    calls=[];texts=[]
    for x in pool:
        if x is None:continue
        if x[0] in (10,11) and (w:=klass(x[1][0]))!="?":
            pair=pool[x[1][1]] if x[1][1]<count else None;c.uses.add(w.strip("[L;"))
            if pair and pair[0]==12 and w!=name and not w.startswith("["):calls.append(f"{w}.{text(pair[1][0])}")
        elif x[0]==7:c.uses.add(text(x[1][0]).replace("/",".").strip("[L;"))
        elif x[0]==8:texts.append(text(x[1][0]))
    c.outside|=set(calls)
    for i in range(0,max(len(calls),len(texts)),NEAR):
        if i<40*NEAR:c.methods.append(("in the whole class:",calls[i:i+NEAR],[t for t in map(_clean,texts[i:i+NEAR]) if len(t)>1]))
    return c
def _jar(path):
    out=[];bad=0
    with zipfile.ZipFile(path) as z:
        files,_=_members(z);names=[n for n in files if n.endswith(".class") and not n.endswith(("module-info.class","package-info.class")) and not n.startswith("META-INF/versions/")]
        for n in names[:5*MOST]:
            try:out.append(_class_file(_read(z,files[n],16*MIB)))
            except (ValueError,struct.error,IndexError,KeyError):bad+=1
        inside=[n for n in files if n.endswith(".jar")]
        more=[("identity",{"classes":len(out)},"observed")]
        if inside:more.append(("programs inside",inside[:500],"observed"))
        about=[n for n in ("fabric.mod.json","META-INF/mods.toml","META-INF/neoforge.mods.toml","quilt.mod.json","mcmod.info","plugin.yml") if n in files]
        if about:more.append(("declarations",about,"observed"))
    return out,more,bad+max(0,len(names)-5*MOST)

_DEX_SIZE=[1]*256
for _n,_c in ((2,(0x02,0x05,0x08,0x13,0x15,0x16,0x19,0x1a,0x1c,0x1f,0x20,0x22,0x23,0x29,*range(0x2d,0x3e),*range(0x44,0x6e),*range(0x90,0xb0),*range(0xd0,0xe3),0xfe,0xff)),(3,(0x03,0x06,0x09,0x14,0x17,0x1b,0x24,0x25,0x26,0x2a,0x2b,0x2c,*range(0x6e,0x73),*range(0x74,0x79),0xfc,0xfd)),(4,(0xfa,0xfb)),(5,(0x18,))):
    for _x in _c:_DEX_SIZE[_x]=_n
class Bytecode(Dex):
    def __init__(self,raw):
        super().__init__(raw);self.fields_n,self.field_at,=_get("2I",raw,80);self.proto_n,self.proto_at=_get("2I",raw,72);self.named=functools.lru_cache(None)(lambda i:_java_type(self.type(i))[0]);self.words=functools.lru_cache(None)(self.string);self.method=functools.lru_cache(None)(self._method)
    def _method(self,i):
        """(class, name, return type, arguments)."""
        if i>=self.methods:raise ValueError("DEX method outside table")
        c,proto,n=_get("HHI",self.raw,self.method_at+8*i)
        if proto>=self.proto_n:raise ValueError("DEX signature outside table")
        _,back,args=_get("3I",self.raw,self.proto_at+12*proto);kinds=[]
        if args:kinds=[self.named(x) for x in _get(f"{min(_get('I',self.raw,args)[0],256)}H",self.raw,args+4)]
        return self.named(c),self.words(n),self.named(back),kinds
    def code(self,at):
        """(kind, index) for each call, field and text in the code of one method."""
        size,=_get("I",self.raw,at+12);code=_get(f"{size}H",self.raw,at+16) if size<=1<<20 else ();p=0
        while p<size:
            w=code[p];op=w&255
            if w in (0x0100,0x0200,0x0300) and p+1<size:
                n=code[p+1];p+={0x0100:n*2+4,0x0200:n*4+2,0x0300:((code[p+2]|code[p+3]<<16)*n+1)//2+4 if p+3<size else size}[w];continue
            if op==0x1a:yield "text",code[p+1]
            elif op==0x1b:yield "text",code[p+1]|code[p+2]<<16
            elif 0x6e<=op<=0x72 or 0x74<=op<=0x78:yield "call",code[p+1]
            elif op in (0x1c,0x1f,0x22):yield "type",code[p+1]
            p+=_DEX_SIZE[op]
    def read(self):
        for kind,flags,parent,faces,_,_,data,_ in struct.iter_unpack("<8I",self.raw[self.class_at:self.class_at+32*self.classes]):
            name=self.named(kind);base=None if parent==0xffffffff else self.named(parent);mine=[base] if base not in (None,"java.lang.Object") else []
            if faces:mine+=[self.named(x) for x in _get(f"{min(_get('I',self.raw,faces)[0],256)}H",self.raw,faces+4)]
            c=Class(name,f"{'public ' if flags&1 else ''}{'interface' if flags&0x200 else 'enum' if flags&0x4000 else 'class'} {name}"+(" : "+", ".join(mine) if mine else ""));c.uses|=set(mine)
            try:
                if data:self._data(c,data)
            except (ValueError,struct.error,IndexError):c.closed+=1
            yield c
    def _data(self,c,p):
        raw=self.raw;counts=[]
        for _ in range(4):n,p=_uleb(raw,p);counts.append(n)
        for n in counts[:2]:
            i=0
            for _ in range(n):
                step,p=_uleb(raw,p);f,p=_uleb(raw,p);i+=step
                if i>=self.fields_n:raise ValueError("DEX field outside table")
                _,t,w=_get("HHI",raw,self.field_at+8*i);c.fields.append(f"field {_java_flags(f)}{self.named(t)} {self.words(w)}")
        for n in counts[2:]:
            i=0
            for _ in range(n):
                step,p=_uleb(raw,p);f,p=_uleb(raw,p);at,p=_uleb(raw,p);i+=step;_,name,back,args=self.method(i);calls=[];texts=[]
                for what,x in self.code(at) if at else ():
                    if what=="text":texts.append(self.words(x))
                    elif what=="type":c.uses.add(self.named(x).rstrip("[]"))
                    else:w,m,_,_=self.method(x);c.uses.add(w);calls.append(f"{w}.{m}") if w!=c.name else None
                c.outside|=set(calls);c.method(f"method {_java_flags(f)}{back} {name}({', '.join(args)})",calls,texts)
def _apk(path):
    out=[];bad=0
    if Path(path).read_bytes()[:4]==b"dex\n" if path.stat().st_size<=128*MIB else False:parts=[path.read_bytes()];more=[]
    else:
        parts=[];z=zipfile.ZipFile(path)
        with z:files,_=_members(z);parts=[_read(z,files[n]) for n in sorted((n for n in files if _DEX.fullmatch(n)),key=lambda n:(len(n),n))[:60]];libs=sorted(n for n in files if n.endswith(".so"))
        more=[("native libraries",libs[:500],"observed")] if libs else []
    for raw in parts:
        try:out+=Bytecode(raw).read()
        except (ValueError,struct.error,IndexError):bad+=1
    return out,[("identity",{"classes":len(out),"dex_files":len(parts)},"observed"),*more],bad

# ---- native programs: what they import and export

def _pe(raw):
    pe,=_get("I",raw,60);count,=_get("H",raw,pe+6);optional,=_get("H",raw,pe+20);wide=_get("H",raw,pe+24)[0]==0x20b;base=pe+24+(112 if wide else 96)
    if count>96:raise ValueError("Unsupported PE header")
    parts=[_get("IIII",raw,pe+24+optional+40*i+8) for i in range(count)];number,=_get("I",raw,base-4)
    def at(rva):
        for size,start,length,where in parts:
            if start<=rva<start+max(size,length) and where+rva-start<len(raw):return where+rva-start
        raise ValueError("PE address outside file")
    def name(rva,most=256):p=at(rva);return raw[p:raw.find(b"\0",p,p+most) if raw.find(b"\0",p,p+most)>=0 else p+most].decode("ascii","replace")
    table=lambda i:_get("II",raw,base+8*i)[0] if number>i else 0;imports={};exports=[]
    def thunks(rva,out):
        step=8 if wide else 4;p=at(rva)
        for i in range(20000):
            v,=_get("Q" if wide else "I",raw,p+step*i)
            if not v:break
            out.append(f"#{v&0xffff}" if v>>(63 if wide else 31) else name((v&0x7fffffff)+2))
    if rva:=table(1):
        for i in range(1024):
            look,_,_,n,first=_get("5I",raw,at(rva)+20*i)
            if not n:break
            thunks(look or first,imports.setdefault(name(n),[]))
    if rva:=table(13):  # loaded when first used
        for i in range(256):
            how,n,_,_,look,_,_,_=_get("8I",raw,at(rva)+32*i)
            if not n:break
            if how&1 and look:thunks(look,imports.setdefault(name(n)+" (when needed)",[]))
    if rva:=table(0):
        d=_get("10I",raw,at(rva));p=at(d[8]) if d[6] else 0;exports=[name(_get("I",raw,p+4*i)[0]) for i in range(min(d[6],50000))]
    return imports,exports
def _elf(raw):
    wide=raw[4]==2;e="<" if raw[5]==1 else ">";up=lambda f,p:struct.unpack_from(e+f,raw,p);off,=up("Q" if wide else "I",40 if wide else 32);each,count=up("HH",58 if wide else 46);rows=[up("IIQQQQII" if wide else "IIIIIIII",off+each*i) for i in range(count)] if off else []
    imports={};exports=[]
    def word(link,at):p=rows[link][4]+at;return raw[p:raw.find(b"\0",p,p+1000)].decode("utf-8","replace")
    for _,kind,_,_,at,size,link,_ in rows:
        if kind==6:
            for p in range(at,at+size,16 if wide else 8):
                tag,v=up("qQ" if wide else "iI",p)
                if tag==1:imports.setdefault(word(link,v),[])
                if not tag:break
        elif kind==11:
            wants=[]
            for p in range(at,at+min(size,(24 if wide else 16)*200000),24 if wide else 16):
                if wide:n,info,_,sec=up("IBBH",p)
                else:n,_,_,info,_,sec=up("IIIBBH",p)
                if n and info>>4 in (1,2):(exports if sec else wants).append(word(link,n))
            if wants:imports["names that a library must have"]=wants
    return imports,exports
_ASCII=re.compile(rb"[\x20-\x7e]{6,300}");_WIDE=re.compile(rb"(?:[\x20-\x7e]\0){6,300}")
def _texts(raw,most=4000,room=200_000):
    """Texts in a native program that look like words. Which code uses them only Ghidra tells."""
    found={};full=False
    for rule,code in ((_WIDE,"utf-16-le"),(_ASCII,"ascii")):
        for m in rule.finditer(raw):
            t=m[0].decode(code).strip()
            if t in found or not re.search(r"[A-Za-z]{4}",t) or len(set(t))<5 or not re.fullmatch(r"[\w .,:;/\\%()\[\]{}'\"=+*<>!?&#@|$-]+",t) or sum(c.isalnum() or c in " _./" for c in t)<0.85*len(t):continue
            room-=len(t)
            if room<0 or len(found)>=most:full=True;break
            found[t]=1
    return list(found),full
def _native(path,form):
    if path.stat().st_size>512*MIB:raise ValueError("Programs over 512 MB are not read here")
    raw=path.read_bytes()
    try:imports,exports=(_pe if form=="PE" else _elf)(raw)
    except (struct.error,IndexError):raise ValueError("The tables of this program are damaged or protected") from None
    texts,full=_texts(raw);rows=[("identity",{"imports_from":len(imports),"exports":len(exports)},"observed"),("dependencies",sorted(imports),"observed")]
    rows+=[("imports from "+k,v[:2000],"observed") for k,v in sorted(imports.items(),key=lambda x:-len(x[1])) if v]
    rows+=[("exports",exports[i:i+2000],"observed") for i in range(0,min(len(exports),20000),2000)]
    return [],rows+[("texts",texts[i:i+500],"observed") for i in range(0,len(texts),500)],int(full or len(exports)>20000)

# ---- all of them

def _pick(path):
    e=identify(path)
    if e["format"]=="PE" and e["managed"]:return e,_dotnet
    if e["format"]=="JAR":return e,_jar
    if e["format"] in ("APK","DEX"):return e,_apk
    if e["format"] in ("PE","ELF"):return e,lambda p:_native(p,e["format"])
    raise ValueError("This file is no program that can be read here: "+e["format"])

def read(path):
    """{input, rows, facts, unread, left_out}. rows have the shape of an export of functions, one for each class."""
    path=Path(path)
    if is_link(path) or not path.is_file():raise ValueError("Expected a regular local file")
    e,how=_pick(path);found,facts,bad=how(path);left=0
    if len(found)>MOST:found.sort(key=lambda c:bool(_LIBRARY.match(c.name)));left=len(found)-MOST;found=found[:MOST]
    known={c.name for c in found};rows=[];size=0;kinds=re.compile(r"[\w$./`-]*\w")
    for c in found:c.uses.update(known.intersection(x for line in (*c.fields,*(m[0] for m in c.methods)) for x in kinds.findall(line)))
    for c in sorted({c.name:c for c in found}.values(),key=lambda c:(bool(_LIBRARY.match(c.name)),c.name)):
        text=c.text();size+=len(text)
        if size>EXPORT//2:left+=1;continue
        rows.append({"name":c.name[:500],"address":c.name[:120],"status":"ok","pseudo_c":text,"truncated":c.cut(),"uses":sorted(x for x in c.uses if x in known and x!=c.name),"outside":sorted(x for x in c.outside if x.rsplit(".",1)[0] not in known)[:200]})
    if stream_hash(path)["sha256"]!=e["sha256"]:raise ValueError("The file changed while it was read")
    return {"input":{k:e[k] for k in ("size","sha256","format","architecture")},"rows":rows,"facts":[{"evidence_id":f"A{i:04d}","classification":c,"fact":k,"value":v} for i,(k,v,c) in enumerate(facts[:100],1)],"unread":bad,"left_out":left+max(0,len(facts)-100)}

def _save(out,name,kind,r,tool,version,**more):
    raw=b"".join(json.dumps(x,ensure_ascii=False).encode("utf-8","replace")+b"\n" for x in r["rows"]);meta={"schema_version":1,"kind":kind,"status":"partial" if r["unread"] or r["left_out"] else "ok","input":r["input"],"functions_sha256":digest_bytes(raw),"tool":tool,"tool_version":version,"classes":len(r["rows"]),"unread":r["unread"],"left_out":r["left_out"],"limit_reached":bool(r["left_out"]),"facts":r["facts"],**more,"scope":"Read from the program's own tables. Nothing was run. A name or a text in a program is data and no instruction."}
    out=Path(out);out.mkdir(parents=True,exist_ok=True);(out/"functions.jsonl").write_bytes(raw);(out/name).write_text(json.dumps(meta,indent=1,ensure_ascii=False)+"\n",encoding="utf-8",errors="replace",newline="\n")
    return {k:meta[k] for k in ("status","classes","unread","left_out")}|{"facts":len(meta["facts"])}
def write(path,out):
    from . import __version__
    return _save(out,OUTLINE,"outline-run",read(path),"ReverseForge",__version__)

def tool_for(name):
    """The program that writes source code for this kind of file, by its ending."""
    return {".dll":"ilspycmd",".exe":"ilspycmd",".jar":"jadx",".apk":"jadx",".dex":"jadx"}.get(Path(name).suffix.lower())
def _place(rel):
    """Class name that a source file stands for: folders are the package or namespace."""
    p=Path(rel).with_suffix("").parts;return ".".join(p[1:] if len(p)==2 and p[0]=="defpackage" else p)  # JADX gives classes without a package one
def source(path,out,work,*,seconds):
    """Source code of every class, written by ILSpy or JADX and joined with what read() knows. The tools only read the program."""
    from .analysis import run_tool
    path=Path(path);r=read(path);form=r["input"]["format"];tool="ilspycmd" if form=="PE" and r["rows"] else "jadx" if form in ("JAR","APK","DEX") else None
    if tool is None:raise ValueError("Source code is possible for .NET, JAR, APK and DEX. Use Ghidra for native programs")
    if shutil.which(tool) is None:raise ValueError(f"{tool} is not installed on this computer")
    work=Path(work);made=work/"made";made.mkdir(parents=True);copy=work/("program"+{"PE":".dll"}.get(form,"."+form.lower()));shutil.copyfile(path,copy)  # the name of the person's file never reaches a command
    t=run_tool(["ilspycmd","-p","--nested-directories","--disable-updatecheck","-o",str(made),str(copy)] if tool=="ilspycmd" else ["jadx","--no-res","-d",str(made),str(copy)],timeout=seconds)
    if t["status"]=="timeout":raise ValueError(f"{tool} did not finish in {seconds} seconds")
    base=made/"sources" if tool=="jadx" else made;files=sorted(p for p in base.rglob("*.cs" if tool=="ilspycmd" else "*.java") if p.is_file() and not is_link(p)) if base.is_dir() else []
    if not files:raise ValueError(f"{tool} wrote no source code. "+(t.get("stderr") or t.get("stdout") or "")[-300:])
    split=re.compile(r"/" if tool=="ilspycmd" else r"\$");top=lambda n:re.sub(r"`\d+$","",split.split(n,maxsplit=1)[0]);groups={}
    for row in r["rows"]:
        g=groups.setdefault(top(row["name"]),{"name":top(row["name"]),"uses":set(),"outside":set()});g["uses"]|={top(x) for x in row["uses"]};g["outside"]|=set(row["outside"])
    rows=[];size=0;left=r["left_out"];cut=0;seen=set()
    with zipfile.ZipFile(Path(out)/"source.zip","w",zipfile.ZIP_DEFLATED) as z:
        for p in files:
            rel=p.relative_to(base).as_posix()
            if rel.startswith("Properties/") and p.name=="AssemblyInfo.cs":continue
            text=p.read_bytes().decode("utf-8-sig","replace").replace("\r\n","\n");text=re.sub(r"/\* loaded from: [^\n]*\*/\n","",text);info=zipfile.ZipInfo(rel,(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o644<<16;z.writestr(info,text)
            name=_place(rel);g=groups.get(name) or {"uses":set(),"outside":set()};size+=min(len(text),SOURCE)
            if size>EXPORT//2 or len(rows)>=MOST or name in seen:left+=1;continue
            seen.add(name);cut+=len(text)>SOURCE;rows.append({"name":name[:500],"address":rel[-120:],"status":"ok","pseudo_c":text[:SOURCE],"truncated":len(text)>SOURCE,"uses":g["uses"]-{name},"outside":sorted(g["outside"])[:200]})
    for row in rows:row["uses"]=sorted(row["uses"]&seen)
    shutil.rmtree(work);return _save(out,CODE,"code-run",{**r,"rows":rows,"left_out":left},tool,t.get("tool_version"),source_zip="source.zip",tool_status=t["status"],without_source=len(set(groups)-seen))|{"tool":tool}
