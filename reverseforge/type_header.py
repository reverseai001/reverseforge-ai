"""Draft a C++ header for one observed class with everything it holds by value, plus its layout checks. A draft, not recovered source."""
import re
from .layout_evidence import assertions,type_entry
from .type_layout import RECORDS,_IDENT,Types,layout

MAX_TYPES=64
_BASE={"bool":"bool","_Bool":"bool","char":"char","signed char":"signed char","unsigned char":"unsigned char","short":"short","short int":"short","unsigned short":"unsigned short","short unsigned int":"unsigned short",
       "int":"int","unsigned int":"unsigned int","long":"long","long int":"long","unsigned long":"unsigned long","long unsigned int":"unsigned long","long long":"long long","long long int":"long long",
       "unsigned long long":"unsigned long long","long long unsigned int":"unsigned long long","float":"float","double":"double","long double":"long double","wchar_t":"wchar_t","char8_t":"unsigned char",
       "char16_t":"char16_t","char32_t":"char32_t","__int128":"__int128","unsigned __int128":"unsigned __int128","__int128 unsigned":"unsigned __int128"}
_FIXED={f"{u}int{n}_t" for u in ("","u") for n in (8,16,32,64)}
_OPERATORS={"operator"+x for x in ("=","==","!=","<","<=",">",">=","+","-","*","/","%","+=","-=","*=","/=","%=","++","--","!","~","&","|","^","&&","||","<<",">>","<<=",">>=","&=","|=","^=","[]","()","->")}
_KEYWORDS=set("""alignas alignof and and_eq asm auto bitand bitor bool break case catch char char8_t char16_t char32_t class compl concept const consteval constexpr constinit const_cast continue co_await co_return
co_yield decltype default delete do double dynamic_cast else enum explicit export extern false float for friend goto if inline int long mutable namespace new noexcept not not_eq nullptr operator or or_eq private
protected public register reinterpret_cast requires return short signed sizeof static static_assert static_cast struct switch template this thread_local throw true try typedef typeid typename union unsigned
using virtual void volatile wchar_t while xor xor_eq""".split())

class Unsupported(ValueError):pass

def _word(v):
    if not isinstance(v,str) or not _IDENT.fullmatch(v) or v in _KEYWORDS:raise Unsupported("name cannot be written in C++")
    return v

class _Writer:
    def __init__(self,types):self.t=types;self.d=types.d;self.records={};self.enums={};self.forward={};self.notes=[];self.opaque=0;self.raw=set()
    def note(self,where,why):
        row={"where":where,"reason":why}
        if row not in self.notes:self.notes.append(row)
    def spelled(self,e):
        """Qualified name if it can be written as plain identifiers. Templates cannot be declared from one instance."""
        n=self.t.scope(e)
        if n is None:raise Unsupported("unnamed or function-local type")
        for part in n.split("::"):_word(part)
        return n
    def name(self,e):return self.t._named(e).name
    def outer(self,e):
        while self.nested(e):e=self.t.complete(self.t.parent(e))
        return e
    def nested(self,e):
        p=self.t.parent(e);return p is not None and p.tag in RECORDS
    def collect(self,e,depth=0):
        """Closure of records and enums that must be complete. Raises when one of them cannot be written."""
        e=self.t.complete(e);n=self.spelled(e)
        if e.get("declaration"):raise Unsupported("incomplete type")
        if n in self.records:return
        if len(self.records)>=MAX_TYPES or depth>32:raise Unsupported("type cap")
        if self.nested(e):self.collect(self.t.parent(e),depth+1)
        self.records[n]=e
        for b in self.t.read(e)["bases"]:
            if b["_entry"] is None:raise Unsupported("base class missing")
            saved=dict(self.records)
            try:self.collect(b["_entry"],depth+1)
            except Unsupported:self.records=saved
        self.members(e,depth)
    def members(self,e,depth):
        for m in self.t.read(e)["members"]:self.by_value(m["_entry"],depth+1)
    def by_value(self,e,depth):
        e=self.t.strip(e)
        while e is not None and e.tag=="array":e=self.t.strip(self.d.ref(e))
        e=self.t.complete(e)
        if e is None:return
        if e.tag in RECORDS:
            if self.name(e) is None:
                if depth>32:raise Unsupported("nesting cap")
                self.members(e,depth);return
            saved=dict(self.records)
            try:self.collect(e,depth)
            except Unsupported:self.records=saved
        elif e.tag=="enum" and self.name(e):self.enum(e)
    def enum(self,e):
        try:n=self.spelled(e)
        except Unsupported:return
        if self.nested(e) and self.t.scope(self.t.parent(e)) not in self.records:return
        self.enums.setdefault(n,e)
    def align(self,e,depth=0):
        e=self.t.complete(self.t.strip(e))
        if e is None or depth>16:return 1
        if type(e.get("alignment")) is int:return e.get("alignment")
        if e.tag=="array":return self.align(self.d.ref(e),depth+1)
        if e.tag in RECORDS:
            r=self.t.read(e);rows=[self.align(m["_entry"],depth+1) for m in r["members"]]+[self.align(b["_entry"],depth+1) for b in r["bases"]]
            return max(rows+[self.t.pointer if r["vtable_pointer_offset"] is not None else 1])
        if e.tag=="ptr_to_member":return self.t.pointer
        n=self.t.size(e) or 1;top=4 if self.d.abi["machine"]=="EM_386" and self.d.format=="ELF" else 16
        return min(n,top) if n&(n-1)==0 else 4 if n==12 else 1
    def declare(self,e,name,depth=0):
        """C++ declarator for a member, parameter or function."""
        if depth>24:raise Unsupported("type too deep")
        if e is None:return ("void "+name).rstrip()
        target=self.d.ref(e);go=lambda n,x=target:self.declare(x,n,depth+1)
        if e.tag=="typedef":return ("std::"+e.name+" "+name).rstrip() if e.name in _FIXED and self.t.scope(e) in (e.name,"std::"+e.name) else go(name)
        if e.tag in ("const","volatile"):
            inner=self.t.strip(target)
            if inner is not None and inner.tag in ("pointer",):return go((e.tag+" "+name).rstrip())
            if inner is not None and inner.tag in ("reference","rvalue_reference"):return go(name)
            if inner is not None and inner.tag=="array":
                # A qualifier on an array belongs to its elements, which usually carry it already.
                one=self.d.ref(inner);dims=self.t.dims(inner);x=one
                while x is not None and x.tag in ("typedef","volatile"):x=self.d.ref(x)
                if not dims or None in dims:raise Unsupported("array without a bound")
                text=name+"".join(f"[{n}]" for n in dims)
                if x is not None and x.tag=="const":return go(text,one)
                return go(e.tag+" "+text,one) if x is not None and x.tag=="pointer" else e.tag+" "+go(text,one)
            return e.tag+" "+go(name)
        if e.tag in ("restrict","atomic"):
            if e.tag=="atomic":raise Unsupported("atomic type")
            return go(name)
        if e.tag in ("pointer","reference","rvalue_reference"):
            mark={"pointer":"*","reference":"&","rvalue_reference":"&&"}[e.tag]+name;inner=self.t.strip(target)
            return go("("+mark+")" if inner is not None and inner.tag in ("array","subroutine") else mark)
        if e.tag=="ptr_to_member":
            owner=self.t.complete(self.t.strip(self.d.ref(e,"containing_type")));inner=self.t.strip(target)
            if owner is None or owner.tag not in RECORDS:raise Unsupported("member pointer without a class")
            mark=self.declare(owner,"",depth+1)+"::*"+name
            if inner is None or inner.tag!="subroutine":return go(mark)
            this=[c for c in inner.children if c.tag=="parameter"][:1];hidden=int(bool(this and this[0].get("artificial")))
            p=self.t.strip(self.d.ref(this[0])) if hidden else None;q=self.d.ref(p) if p is not None and p.tag=="pointer" else None;tail=""
            while q is not None and q.tag in ("const","volatile"):tail+=" "+q.tag;q=self.d.ref(q)
            return self.declare(self.d.ref(inner),"("+mark+")("+self.parameters(inner,depth+1,hidden)+")"+tail,depth+1)
        if e.tag=="array":
            dims=self.t.dims(e)
            if not dims or None in dims[1:]:raise Unsupported("array without a bound")
            return go(name+"".join("[]" if n is None else f"[{n}]" for n in dims))
        if e.tag=="subroutine":return go(name+"("+self.parameters(e,depth+1)+")")
        if e.tag=="base":
            if e.name not in _BASE:raise Unsupported("base type "+re.sub(r"[^A-Za-z0-9_ ]","?",str(e.name))[:40])
            return (_BASE[e.name]+" "+name).rstrip()
        if e.tag=="enum":
            n=self.t.scope(e)
            if n in self.enums:return ("::"+n+" "+name).rstrip()
            size=self.t.size(e)
            if size not in (1,2,4,8):raise Unsupported("enum size")
            if e.name:self.note(n or e.name[:80],"enum written as an integer")
            return (f"std::int{size*8}_t "+name).rstrip()
        if e.tag in RECORDS:
            if self.name(e) is None:
                if e.get("declaration"):raise Unsupported("incomplete unnamed type")
                return ({"structure":"struct"}.get(e.tag,e.tag)+" {\n"+self.body(e,None)+"} "+name).rstrip()
            n=self.spelled(e)
            if n not in self.records:
                owner=self.outer(e)
                if owner is not e and self.t.scope(owner) not in self.records:raise Unsupported("nested type of a class that is not written")
                if owner is not e and self.t.scope(self.t.parent(e)) not in self.records:raise Unsupported("nested type of a class that is not written")
            self.forward[n]=e
            return ("::"+n+" "+name).rstrip()
        raise Unsupported((e.tag or "unknown")+" type")
    def parameters(self,e,depth=0,skip=0):
        rows=[c for c in e.children if c.tag in ("parameter","varargs")][skip:]
        return ", ".join("..." if c.tag=="varargs" else self.declare(self.d.ref(c),"",depth) for c in rows)
    def blob(self,name,size,align):
        if type(size) is not int or size<1:raise Unsupported("unknown size")
        return f"alignas({align}) unsigned char {name}[{size}]"
    def method(self,m,cls):
        c=m["_die"];rows=[x for x in c.children if x.tag in ("parameter","varargs")];this=bool(rows and rows[0].get("artificial"))
        if m["name"].lstrip("~")==cls:text=m["name"]+"("+self.parameters(c,0,sum(bool(x.get("artificial")) for x in rows))+")"
        else:
            if m["name"] not in _OPERATORS:_word(m["name"])
            text=self.declare(self.d.ref(c),m["name"]+"("+self.parameters(c,0,int(this))+")")
        if this:
            p=self.t.strip(self.d.ref(rows[0]));q=self.d.ref(p) if p is not None and p.tag=="pointer" else None
            while q is not None and q.tag in ("const","volatile"):text+=" "+q.tag;q=self.d.ref(q)
        if c.get("reference"):text+=" &"
        if c.get("rvalue_reference"):text+=" &&"
        tail=" = delete" if c.get("deleted") else " = 0" if m["pure"] else " = default" if c.get("defaulted")==1 else ""
        return ("virtual " if m["virtual"] else "static " if not this and m["static"] and m["name"].lstrip("~")!=cls else "")+text+tail
    def body(self,e,name):
        """Member list of a record. Nested types that are needed come first so later members can use them."""
        r=self.t.read(e);out=[];level=None;where=name or "(unnamed)"
        def put(access,text):
            nonlocal level
            access=access or "public"
            if access!=level and e.tag!="union" and name is not None:out.append(access+":\n");level=access
            out.append(text+";\n")
        if name is not None:
            inside=lambda table:[(n,x) for n,x in table.items() if self.nested(x) and self.t.scope(self.t.parent(x))==name]
            for n,x in inside(self.enums):put("public",self.enum_text(x))
            for n,x in inside({**self.forward,**self.records}):put("public",{"structure":"struct"}.get(x.tag,x.tag)+" "+self.name(x))
            nested=dict(inside(self.records))
            for n in self.order(nested):put("public",self.record(nested[n]))
        for m in r["methods"] if name is not None else ():
            if m["artificial"]:continue
            try:put(m["access"],self.method(m,self.name(e)))
            except Unsupported as why:
                self.note(where,"method left out: "+str(why))
                if m["virtual"]:self.opaque+=1;put(m["access"],f"virtual void rf_virtual_{self.opaque}()")
        for m in r["static_members"] if name is not None else ():
            row=next((c for c in e.children if c.tag in ("member","variable") and c.name==m["name"]),None)
            try:put(m["access"],"static "+self.declare(self.d.ref(row),_word(m["name"])))
            except Unsupported as why:self.note(where,"static member left out: "+str(why))
        for m in r["members"]:
            try:word=_word(m["name"]) if m["name"] is not None else ""
            except Unsupported:word=f"rf_field_{m['offset_bytes'] or 0:x}";self.note(where,f"member at {m['offset_bytes']} renamed")
            try:
                target=self.t.complete(self.t.strip(m["_entry"]))
                while target is not None and target.tag=="array":target=self.t.complete(self.t.strip(self.d.ref(target)))
                if target is not None and target.tag in RECORDS and self.name(target) is not None and self.t.scope(target) not in self.records:raise Unsupported("type cannot be written")
                if name is not None and target is not None and target.tag in RECORDS and (name+"::").startswith(str(self.t.scope(target))+"::"):raise Unsupported("a nested class holds its outer class")
                text=self.declare(m["_entry"],word)
                if m["bit_size"] is not None:text+=f" : {m['bit_size']}"
                explicit=m["_die"].get("alignment")
                if type(explicit) is int and 0<explicit<=4096 and explicit&(explicit-1)==0:text=f"alignas({explicit}) "+text
            except Unsupported as why:
                if m["bit_size"] is not None or not word:raise
                self.note(f"{where}.{word}","raw bytes: "+str(why));text=self.blob(word,m["size_bytes"],self.align(m["_entry"]));self.raw.add(m["_die"].offset)
            put(m["access"],text)
        return "".join(out)
    def enum_text(self,e):
        size=self.t.size(e);base=self.d.ref(e)
        if size not in (1,2,4,8):raise Unsupported("enum size")
        rows=[(c.name,c.get("const_value")) for c in e.children if c.tag=="enumerator"][:4096]
        try:under=self.declare(base,"") if base is not None else f"std::{'' if any(type(v) is int and v<0 for _,v in rows) else 'u'}int{size*8}_t"
        except Unsupported:under=f"std::uint{size*8}_t"
        values=[]
        for n,v in rows:
            if type(v) is not int or not _IDENT.fullmatch(n or "") or n in _KEYWORDS:self.note(self.t.scope(e),"enumerator left out");continue
            values.append(f"{n} = static_cast<{under}>({v}{'ull' if v>=2**63 else 'll' if v>-2**63 else 'll - 1' })" if v!=-2**63 else f"{n} = static_cast<{under}>(-9223372036854775807ll - 1)")
        return f"enum {'class ' if e.get('enum_class') else ''}{_word(self.name(e))} : {under} {{ {', '.join(values)} }}"
    def record(self,e):
        n=self.t.scope(e);r=self.t.read(e);bases=[];packed=False
        for b in r["bases"]:
            bn=b["type"]
            if bn not in self.records:raise Unsupported(f"base class {re.sub(r'[^A-Za-z0-9_:<>, ]','?',str(bn))[:80]} cannot be written")
            bases.append((b["access"] or "public")+(" virtual" if b["virtual"] else "")+" ::"+bn)
        for m in r["members"]:
            if m["offset_bytes"] is not None and m["offset_bytes"]%self.align(m["_entry"]):packed=True
        if not packed and r["size_bytes"] and any(r["size_bytes"]%self.align(m["_entry"]) for m in r["members"]):packed=True
        if packed:self.note(n,"packed attribute inferred from offsets")
        a=r["alignment"];key={"structure":"struct"}.get(e.tag,e.tag)
        attr=(" __attribute__((packed))" if packed else "")+(f" alignas({a})" if a and 0<a<=4096 and a&(a-1)==0 else "")
        if packed and a:attr=f" __attribute__((packed, aligned({a})))"
        return f"{key}{attr} {_word(self.name(e))}{' : '+', '.join(bases) if bases else ''} {{\n{self.body(e,n)}}}"
    def order(self,rows):
        """Records of one level, each after the ones it holds by value."""
        def uses(e,found,depth=0):
            if depth>32:return found
            r=self.t.read(e);targets=[b["_entry"] for b in r["bases"]]
            for m in r["members"]:
                x=self.t.strip(m["_entry"])
                while x is not None and x.tag=="array":x=self.t.strip(self.d.ref(x))
                targets.append(x)
            for x in targets:
                x=self.t.complete(x)
                if x is None or x.tag not in RECORDS:continue
                if self.name(x) is None:uses(x,found,depth+1);continue
                p=x
                while p is not None and p.tag in RECORDS:
                    if self.t.scope(p) in rows:found.add(self.t.scope(p))
                    p=self.t.parent(p)
            for c in e.children:
                if c.tag in RECORDS and self.t.scope(c) in self.records and self.name(c) and not c.get("declaration"):uses(c,found,depth+1)
            return found
        left={n:uses(e,set())-{n} for n,e in rows.items()};out=[]
        while left:
            ready=[n for n,v in left.items() if not v]
            if not ready:raise Unsupported("types depend on each other by value")
            for n in ready:
                out.append(n);del left[n]
            for v in left.values():v.difference_update(ready)
        return out
    def source(self,root):
        self.collect(root)
        top=lambda table:{n:e for n,e in table.items() if not self.nested(e)}
        def spaced(n,text):
            path=n.split("::")[:-1]
            return "".join(f"namespace {p} {{ " for p in path)+text+";"+" }"*len(path)+"\n"
        order=self.order(top(self.records))
        # The first pass only finds which pointers and nested types need a declaration.
        for _ in range(2):
            self.notes=[];self.opaque=0;bodies=[spaced(n,self.record(self.records[n])) for n in order]
        first=[spaced(n,self.enum_text(e)) for n,e in top(self.enums).items()]
        first+=[spaced(n,{"structure":"struct"}.get(e.tag,e.tag)+" "+self.name(e)) for n,e in sorted(top({**self.forward,**self.records}).items())]
        return "".join(first)+"\n"+"\n".join(bodies)

def header(path,name,filename,*,authorized):
    r=layout(path,name,authorized=authorized)
    if r["status"]!="found":return {"status":r["status"],"report":r,"header":None,"checks":None}
    t=Types(path);rows,spelling=t.find(name)
    if spelling!="tag":raise ValueError("Choose the named type itself; this name is a typedef of an unnamed one")
    w=_Writer(t)
    try:text=w.source(rows[0])
    except Unsupported as why:raise ValueError("This type cannot be written as a header: "+str(why)) from None
    reports=[]
    for n in sorted(w.records):
        one=layout(path,n,authorized=True)
        if one["status"]=="found":
            one["matches"][0]["fields"]=[f for f in w.t.fields(w.records[n],w.raw)[0]]
            reports.append(type_entry(one,len(reports)+1))
        else:w.note(n,"not checked: "+one["status"])
    if r["input"]!=layout(path,name,authorized=True)["input"]:raise ValueError("File changed while reading")
    checks=assertions({"layouts":reports[:32]},filename,"cpp")
    for x in reports[32:]:w.note(x["type_name"],"not checked: cap")
    head=f"// Drafted by ReverseForge from debug information of {r['input']['sha256']}.\n// Declarations only. Compile the generated checks before using it.\n#pragma once\n#include <cstdint>\n\n"
    source=checks.pop("source")
    return {"status":"drafted","type_name":name,"input":r["input"],"abi":r["abi"],"types":sorted(w.records),"enums":sorted(w.enums),"notes":w.notes,"header":head+text,"checks":source,"check_summary":checks,
            "scope":"A declaration draft from compiler debug information, not original source. Function bodies, comments, macros, templates, typedef names and default arguments are not recovered. Trust the layout only after the checks compile for the same ABI."}
