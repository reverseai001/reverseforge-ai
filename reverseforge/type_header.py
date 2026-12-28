"""Draft a C++ header for one observed class with everything it holds by value, plus its layout checks. A draft, not recovered source."""
import re
from .layout_evidence import assertions,type_entry
from .template_args import arguments,bare,cut,is_instance
from .type_layout import RECORDS,_IDENT,Session,read_layout,valid_name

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

_POP="\0"  # Stands for the end of a packing region until the closing semicolon is written.

def _finish(text):return text.replace(_POP+";",";\n#pragma pack(pop)\n")

def arrange(rows,union=False):
    """Turn a flat list of overlapping members back into unnamed unions and structs, as PDB files list them.

    `rows` holds (start bit, end bit) in declaration order. The result nests indices: 3, ("union", [...]), ("struct", [...])."""
    def alternatives(items):
        low=min(rows[i][0] for i in items);out=[]
        for i in items:
            if rows[i][0]==low or not out:out.append([])
            out[-1].append(i)
        return out
    def level(items,depth):
        if depth>8:raise Unsupported("overlapping members nested too deep")
        out=[]
        for i in items:
            group=[i]
            # Pull back every earlier neighbour that this member shares storage with.
            while out and any(rows[a][0]<rows[b][1] and rows[b][0]<rows[a][1] for a in out[-1] for b in group):group=out.pop()+group
            while out and any(rows[a][0]<rows[b][1] and rows[b][0]<rows[a][1] for o in out for a in o for b in group):group=out.pop()+group
            out.append(group)
        done=[]
        for group in out:
            if len(group)==1:done.append(group[0]);continue
            parts=alternatives(group)
            if len(parts)==1:raise Unsupported("overlapping members without a common start")
            done.append(("union",[wrap(x,depth+1) for x in parts]))
        return done
    def wrap(items,depth):return items[0] if len(items)==1 else ("struct",level(items,depth))
    everything=list(range(len(rows)))
    return [wrap(x,0) for x in alternatives(everything)] if union and rows else level(everything,0)

def _literal(v):return "(-9223372036854775807ll - 1)" if v==-2**63 else str(v)+("ull" if v>=2**63 else "ll" if not -2**31<=v<2**31 else "")

class _Writer:
    def __init__(self,types):self.t=types;self.d=types.d;self.records={};self.enums={};self.forward={};self.notes=[];self.opaque=0;self.raw=set();self.templates={};self.rows={};self.inside=0;self.models={};self.refused={}
    def note(self,where,why):
        row={"where":where,"reason":why}
        if row not in self.notes:self.notes.append(row)
    def spelled(self,e):
        """Qualified name if every part can be written: plain identifiers, or a namespace-level template with known arguments."""
        n=self.t.scope(e)
        if n is None:raise Unsupported("unnamed or function-local type")
        self.written(e);return n
    def written(self,e):
        """C++ text for a named type. Template arguments are spelled again from their own entries."""
        n=self.t.scope(e)
        if n is None:raise Unsupported("unnamed or function-local type")
        p=self.t.parent(e)
        if e.tag in RECORDS and is_instance(self.t._named(e)):
            if self.nested(e):raise Unsupported("member template")
            path=cut(n,"::")[:-1];name=bare(self.name(e))
        elif self.nested(e):return self.written(self.t.complete(p))+"::"+_word(self.name(e))
        else:
            for part in cut(n,"::"):_word(part)
            return n
        for part in (*path,name):_word(part)
        key="::".join((*path,name));rows=self.arguments(e);known=self.templates.setdefault(key,{})
        if known and not self.alike(next(iter(known.values())),rows):raise Unsupported("template with different parameter kinds")
        known[n]=rows
        return key+"<"+", ".join(self.argument(r) for r in rows if r.kind!="pack" or r.items)+">"
    @staticmethod
    def alike(a,b):
        """Same parameter kinds. Names alone do not show a parameter pack, so a longer list of one kind also fits there."""
        a,b=sorted(([r.kind for r in a],[r.kind for r in b]),key=len) if all(r.guessed for r in (*a,*b)) else ([r.kind for r in a],[r.kind for r in b])
        return a==b[:len(a)] and (len(a)==len(b) or len(set(b[len(a):]))==1)
    def arguments(self,e):
        n=self.t.scope(e)
        if n not in self.rows:self.rows[n]=arguments(self.t,e)
        if self.rows[n] is None:raise Unsupported("template arguments not understood: "+str(n)[:120])
        return self.rows[n]
    def argument(self,r):
        if r.kind=="pack":return ", ".join(self.argument(x) for x in r.items)
        if r.kind=="template":raise Unsupported("template template argument")
        self.inside+=1
        try:
            if self.inside>16:raise Unsupported("template nesting cap")
            if r.kind=="type":return self.declare(r.type,"")
            return self.constant(r)
        finally:self.inside-=1
    def constant(self,r):
        x=self.t.strip(r.type)
        if x is not None and x.tag=="pointer" and r.value==0:return "nullptr"
        if x is None or x.tag not in ("base","enum") or type(r.value) is not int:raise Unsupported("template argument without a plain constant")
        if x.tag=="base" and x.name in ("bool","_Bool"):return "true" if r.value else "false"
        if x.tag=="base" and x.name in ("float","double","long double"):raise Unsupported("floating-point template argument")
        return _literal(r.value) if x.tag=="base" and x.name=="int" else f"static_cast<{self.declare(x,'')}>({_literal(r.value)})"
    def parameter_names(self,key):
        """Recorded parameter names, or P1, P2... where one is missing, repeated or not usable."""
        rows=list(self.templates[key].values());out=[]
        for i,r in enumerate(min(rows,key=len)):
            n=r.name if r.name and _IDENT.fullmatch(r.name) and r.name not in _KEYWORDS and r.name not in out and r.name!=key.split("::")[-1] else f"P{i+1}"
            out.append(n)
        return out
    def parameter_list(self,key):
        instances=list(self.templates[key].values());names=self.parameter_names(key);out=[]
        def common(rows,name,upto):
            """One declared type for a constant parameter, an earlier type parameter it follows, or auto."""
            labels=[self.t.label(self.t.strip(r.type)) for r in rows]
            if len(set(labels))==1:
                self.inside+=1
                try:return self.declare(self.t.strip(rows[0].type),name)
                finally:self.inside-=1
            for i in range(upto):
                if len(rows)==len(instances) and all(x[i].kind=="type" and self.t.label(self.t.strip(x[i].type))==l for x,l in zip(instances,labels)):return names[i]+" "+name
            return "auto "+name
        for i,name in enumerate(names):
            rows=[x[i] for x in instances]
            if rows[0].kind=="type":out.append("class "+name)
            elif rows[0].kind=="value":out.append(common(rows,name,i))
            else:
                items=[y for r in rows for y in r.items];kinds={y.kind for y in items}
                if len(kinds)>1 or kinds-{"type","value"}:raise Unsupported("mixed parameter pack")
                out.append("class... "+name if kinds!={"value"} else common(items,"... "+name,0) if len({self.t.label(self.t.strip(y.type)) for y in items})==1 else "auto... "+name)
        rest={r.kind for x in instances for r in x[len(names):]}
        if len(rest)>1 or rest-{"type","value"}:raise Unsupported("mixed parameter pack")
        if rest:out.append("class... Rest" if rest=={"type"} else "auto... Rest")
        return "template <"+", ".join(out)+">"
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
            except Unsupported as why:self.records=saved;self.refused[b["type"]]=str(why)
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
            except Unsupported as why:self.records=saved;self.refused[self.t.scope(e)]=str(why)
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
            if e.get("inheritance"):self.models[self.t.scope(owner)]=e.get("inheritance")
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
        if e.tag=="unspecified" and e.name=="decltype(nullptr)":return ("decltype(nullptr) "+name).rstrip()
        if e.tag=="base":
            if e.name not in _BASE:raise Unsupported("base type "+re.sub(r"[^A-Za-z0-9_ ]","?",str(e.name))[:40])
            return (_BASE[e.name]+" "+name).rstrip()
        if e.tag=="enum":
            n=self.t.scope(e)
            if self.inside:
                if self.nested(e):raise Unsupported("argument type nested in a class")
                self.enum(e)
            if n in self.enums:return ("::"+self.written(e)+" "+name).rstrip()
            if self.inside:raise Unsupported("enum argument that cannot be written")
            size=self.t.size(e)
            if size not in (1,2,4,8):raise Unsupported("enum size")
            if e.name:self.note(n or e.name[:80],"enum written as an integer")
            return (f"std::int{size*8}_t "+name).rstrip()
        if e.tag in RECORDS:
            if self.name(e) is None:
                if e.get("declaration"):raise Unsupported("incomplete unnamed type")
                return ({"structure":"struct"}.get(e.tag,e.tag)+" {\n"+self.body(e,None)+"} "+name).rstrip()
            if self.inside and self.nested(e):raise Unsupported("argument type nested in a class")
            n=self.spelled(e)
            if n not in self.records:
                owner=self.outer(e)
                if owner is not e and self.t.scope(owner) not in self.records:raise Unsupported("nested type of a class that is not written")
                if owner is not e and self.t.scope(self.t.parent(e)) not in self.records:raise Unsupported("nested type of a class that is not written")
            self.forward[n]=e
            return ("::"+self.written(e)+" "+name).rstrip()
        raise Unsupported((e.tag or "unknown")+" type")
    def parameters(self,e,depth=0,skip=0):
        rows=[c for c in e.children if c.tag in ("parameter","varargs")][skip:]
        return ", ".join("..." if c.tag=="varargs" else self.declare(self.d.ref(c),"",depth) for c in rows)
    def blob(self,name,size,align):
        if type(size) is not int or size<1:raise Unsupported("unknown size")
        return f"alignas({align}) unsigned char {name}[{size}]"
    def method(self,m,cls):
        cls=bare(cls);c=m["_die"];rows=[x for x in c.children if x.tag in ("parameter","varargs")];this=bool(rows and rows[0].get("artificial"))
        # MSVC repeats the template arguments in constructor and destructor names.
        plain=bare(m["name"])
        if plain.lstrip("~")==cls:text=plain+"("+self.parameters(c,0,sum(bool(x.get("artificial")) for x in rows))+")"
        else:
            if m["name"] not in _OPERATORS:_word(m["name"])
            text=self.declare(self.d.ref(c),m["name"]+"("+self.parameters(c,0,int(this))+")")
        if this:
            p=self.t.strip(self.d.ref(rows[0]));q=self.d.ref(p) if p is not None and p.tag=="pointer" else None
            while q is not None and q.tag in ("const","volatile"):text+=" "+q.tag;q=self.d.ref(q)
        if c.get("reference"):text+=" &"
        if c.get("rvalue_reference"):text+=" &&"
        # A PDB lists const pointers to the object as the only sign of a const member function.
        tail=" = delete" if c.get("deleted") else " = 0" if m["pure"] else " = default" if c.get("defaulted")==1 else ""
        return ("virtual " if m["virtual"] else "static " if not this and m["static"] and plain.lstrip("~")!=cls else "")+text+tail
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
            try:
                text=self.method(m,self.name(e))
                # A PDB stores long double as double, so two overloads can end up with one spelling.
                if text+";\n" in out:raise Unsupported("same signature recorded twice")
                put(m["access"],text)
            except Unsupported as why:
                self.note(where,"method left out: "+str(why))
                if m["virtual"]:self.opaque+=1;put(m["access"],f"virtual void rf_virtual_{self.opaque}()")
        for m in r["static_members"] if name is not None else ():
            row=next((c for c in e.children if c.tag in ("member","variable") and c.name==m["name"]),None)
            try:put(m["access"],"static "+self.declare(self.d.ref(row),_word(m["name"])))
            except Unsupported as why:self.note(where,"static member left out: "+str(why))
        for access,text in self.layout_members(e,r,name,where):put(access,text)
        return "".join(out)
    def span(self,m):
        """(start bit, end bit) of one member. Unknown and zero sizes take no room."""
        if m["bit_size"] is not None:return m["bit_offset"] or 0,(m["bit_offset"] or 0)+m["bit_size"]
        at=8*(m["offset_bytes"] or 0);return at,at+8*(m["size_bytes"] or 0)
    def tree(self,e,r):
        """Member order with unnamed unions restored. Only PDB files flatten them."""
        if self.d.format!="PDB":return list(range(len(r["members"])))
        return arrange([self.span(m) for m in r["members"]],e.tag=="union")
    def layout_members(self,e,r,name,where):
        """(access, declaration) of each top-level member, plus filler where a PDB shows a gap that natural alignment does not explain."""
        rows=r["members"];pdb=self.d.format=="PDB"
        try:tree=self.tree(e,r)
        except Unsupported as why:
            if name is None:raise
            raise Unsupported(f"{where}: {why}") from None
        if tree!=list(range(len(rows))):self.note(where,"unnamed unions inferred from overlapping members")
        def flat(x):return [x] if type(x) is int else [i for y in x[1] for i in flat(y)]
        def text(x,depth=0):
            if type(x) is int:return self.member(e,rows[x],name,where)
            kind,parts=x
            if kind=="struct":return "struct {\n"+"".join(t+";\n" for _,t in self.filled(parts,rows,text,flat,self.span(rows[flat(x)[0]])[0]//8))+"}"
            return "union {\n"+"".join(text(y)+";\n" for y in parts)+"}"
        if not pdb or e.tag=="union":return [(rows[flat(x)[0]]["access"],text(x)) for x in tree]
        if any(b["virtual"] for b in r["bases"]):self.note(where,"padding not checked: virtual bases");return [(rows[flat(x)[0]]["access"],text(x)) for x in tree]
        def room(b):return (self.t.size(b["_entry"]) or 0) if not self.empty(b["_entry"]) else 0
        start=max([b["offset_bytes"]+room(b) for b in r["bases"] if b["offset_bytes"] is not None]+[0])
        own=r["vtable_pointer_offset"] is not None and not any(self.t.polymorphic(b["_entry"]) for b in r["bases"])
        # MSVC keeps the vtable pointer in front and starts the members at the alignment of the whole class.
        if own:start=max(start,self.t.pointer,self.align(e))
        if any(self.t.polymorphic(b["_entry"]) for b in r["bases"]):start=max(start,self.t.pointer)
        return self.filled(tree,rows,text,flat,start,r["size_bytes"],where,self.packing(r),self.align(e))
    def filled(self,parts,rows,text,flat,start,size=None,where=None,pack=0,whole=1):
        """Declarations in order with explicit filler bytes and bit gaps."""
        out=[];cursor=start;unit=None;origin=start if size is None else 0
        for x in parts:
            members=[rows[i] for i in flat(x)];m=members[0];access=m["access"]
            if m["bit_size"] is not None:
                place=m["_die"].get("data_member_location",0);width=self.t.size(m["_entry"]) or 1;used=m["bit_offset"]-8*place
                if unit is None or unit[:2]!=(place,width):
                    self.fill(out,access,cursor,place,min(width,pack or width),where);unit=(place,width,0)
                if used>unit[2]:out.append((access,self.declare(m["_entry"],"")+f" : {used-unit[2]}"))
                unit=(place,width,used+m["bit_size"]);cursor=max(cursor,place+width);out.append((access,text(x)));continue
            unit=None;at=min(self.span(y)[0] for y in members)//8;end=max(self.span(y)[1] for y in members)//8;align=max(self.align(y["_entry"]) for y in members)
            align=min(align,pack or align);self.fill(out,access,cursor,at,align,where)
            out.append((access,text(x)));cursor=max(end,at) if type(x) is int else -(-end//align)*align
        if size is not None and out and size>-(-cursor//whole)*whole:self.fill(out,"private",cursor,size,1,where)
        return out
    def fill(self,out,access,cursor,at,align,where):
        if at>-(-cursor//align)*align:
            out.append((access,f"unsigned char rf_gap_{cursor:x}[{at-cursor}]"))
            if where:self.note(where,"gap filled with bytes: padding, explicit alignment or data that the PDB does not name")
    def empty(self,e,depth=0):
        """No data of its own or inherited, so it takes no room as a base class."""
        r=self.t.read(self.t.complete(e))
        return depth<16 and not r["members"] and r["vtable_pointer_offset"] is None and not self.t.polymorphic(e) and all(not b["virtual"] and self.empty(b["_entry"],depth+1) for b in r["bases"])
    def packing(self,r):
        """Largest packing that explains the offsets, or 0 when natural alignment does."""
        rows=[(m["offset_bytes"],self.align(m["_entry"])) for m in r["members"] if m["offset_bytes"] is not None]
        if r["size_bytes"]:rows+=[(r["size_bytes"],a) for _,a in list(rows)]
        if all(at%a==0 for at,a in rows):return 0
        return next(p for p in (8,4,2,1) if all(at%min(a,p)==0 for at,a in rows))
    def member(self,e,m,name,where):
        try:word=_word(m["name"]) if m["name"] is not None else ""
        except Unsupported:word=f"rf_field_{m['offset_bytes'] or 0:x}";self.note(where,f"member at {m['offset_bytes']} renamed")
        try:
            target=self.t.complete(self.t.strip(m["_entry"]))
            while target is not None and target.tag=="array":target=self.t.complete(self.t.strip(self.d.ref(target)))
            if target is not None and target.tag in RECORDS and self.name(target) is not None and self.t.scope(target) not in self.records:raise Unsupported("type cannot be written: "+self.refused.get(self.t.scope(target),"unknown reason")[:160])
            if name is not None and target is not None and target.tag in RECORDS and (name+"::").startswith(str(self.t.scope(target))+"::"):raise Unsupported("a nested class holds its outer class")
            text=self.declare(m["_entry"],word)
            if m["bit_size"] is not None:text+=f" : {m['bit_size']}"
            explicit=m["_die"].get("alignment")
            if type(explicit) is int and 0<explicit<=4096 and explicit&(explicit-1)==0:text=f"alignas({explicit}) "+text
        except Unsupported as why:
            if m["bit_size"] is not None or not word:raise
            self.note(f"{where}.{word}","raw bytes: "+str(why));text=self.blob(word,m["size_bytes"],self.align(m["_entry"]));self.raw.add(m["_die"].offset)
        return text
    def enum_text(self,e):
        size=self.t.size(e);base=self.d.ref(e)
        if size not in (1,2,4,8):raise Unsupported("enum size")
        rows=[(c.name,c.get("const_value")) for c in e.children if c.tag=="enumerator"][:4096]
        try:under=self.declare(base,"") if base is not None else f"std::{'' if any(type(v) is int and v<0 for _,v in rows) else 'u'}int{size*8}_t"
        except Unsupported:under=f"std::uint{size*8}_t"
        values=[]
        for n,v in rows:
            if type(v) is not int or not _IDENT.fullmatch(n or "") or n in _KEYWORDS:self.note(self.t.scope(e),"enumerator left out");continue
            values.append(f"{n} = static_cast<{under}>({v}{'ull' if v>=2**63 else 'll'})" if v!=-2**63 else f"{n} = static_cast<{under}>(-9223372036854775807ll - 1)")
        return f"enum {'class ' if e.get('enum_class') or self.d.format=='PDB' else ''}{_word(self.name(e))} : {under} {{ {', '.join(values)} }}"
    def record(self,e):
        n=self.t.scope(e);r=self.t.read(e);bases=[]
        for b in r["bases"]:
            bn=b["type"]
            if bn not in self.records:raise Unsupported(f"base class {re.sub(r'[^A-Za-z0-9_:<>, ]','?',str(bn))[:80]} cannot be written: {self.refused.get(bn,'unknown reason')}")
            bases.append((b["access"] or "public")+(" virtual" if b["virtual"] else "")+" ::"+self.written(b["_entry"]))
        packed=self.packing(r)
        if packed:self.note(n,"packed attribute inferred from offsets")
        return self.heading(e,packed)+(' : '+', '.join(bases) if bases else '')+" {\n"+self.body(e,n)+"}"+self.closing(packed)
    def attribute(self,packed):
        """GCC and Clang spell full packing as an attribute. Other values, and MSVC targets, need the pragma."""
        return packed==1 and self.d.format!="PDB"
    def closing(self,packed):return _POP if packed and not self.attribute(packed) else ""
    def heading(self,e,packed):
        """Everything before the base list."""
        a=self.t.read(e)["alignment"];key={"structure":"struct"}.get(e.tag,e.tag)
        pragma=f"\n#pragma pack(push, {packed})\n" if packed and not self.attribute(packed) else "";packed=self.attribute(packed)
        attr=(" __attribute__((packed))" if packed else "")+(f" alignas({a})" if a and 0<a<=4096 and a&(a-1)==0 else "")
        if packed and a:attr=f" __attribute__((packed, aligned({a})))"
        return pragma+self.introduce(e,key+attr)
    def introduce(self,e,key):
        if not is_instance(self.t._named(e)):return f"{key} {_word(self.name(e))}"
        return f"template <> {key} {cut(self.written(e),'::')[-1]}"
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
    def begin(self):
        """Called before each of the two writing passes."""
    def definition(self,n):return self.record(self.records[n])
    def source(self,root):
        self.collect(root);return self.write()
    def write(self):
        top=lambda table:{n:e for n,e in table.items() if not self.nested(e)}
        def spaced(n,text):
            path=cut(n,"::")[:-1]
            return "".join(f"namespace {p} {{ " for p in path)+text+";"+" }"*len(path)+"\n"
        order=self.order(top(self.records))
        # The first pass only finds which pointers and nested types need a declaration.
        for _ in range(2):
            self.notes=[];self.opaque=0;self.begin();bodies=[spaced(n,x) for n in order for x in [self.definition(n)] if x is not None]
        first=[spaced(n,self.enum_text(e)) for n,e in top(self.enums).items()]
        word=lambda e:{"structure":"struct"}.get(e.tag,e.tag);named=top({**self.forward,**self.records});plain={n:e for n,e in named.items() if not is_instance(self.t._named(e))}
        model=lambda n:f" __{self.models[n]}_inheritance" if n in self.models else ""
        first+=[spaced(n,word(e)+model(n)+" "+self.name(e)) for n,e in sorted(plain.items())]
        if self.templates:
            # A primary template comes before every use of its name, and inner arguments before outer ones.
            kinds={}
            for n,e in named.items():
                if n not in plain:kinds.setdefault("::".join((*cut(n,"::")[:-1],bare(self.name(e)))),word(e))
            first+=[spaced(k,self.parameter_list(k)+" "+kinds.get(k,"struct")+" "+k.split("::")[-1]) for k in sorted(self.templates)]
            first+=[spaced(n,self.introduce(e,word(e)+model(n))) for n,e in sorted(named.items(),key=lambda x:(x[0].count("<"),len(x[0]),x[0])) if n not in plain and not self.replaced(n)]
            if any(k.split("::")[0]=="std" for k in self.templates):self.note("std","library templates are declared here from debug information; do not include the real library headers with this draft")
        return _finish("".join(first)+"\n"+"\n".join(bodies))
    def replaced(self,name):
        """True when a primary template, not its own specialization, defines this instance."""
        return False

def checked(w,session,name,text,filename):
    """Layout checks for everything the writer defined, read again from the debug information."""
    reports=[]
    for n in sorted(w.records):
        if not valid_name(n):w.note(n[:200],"not checked: name");continue
        one=read_layout(session,n)
        if one["status"]=="found":
            one["matches"][0]["fields"]=[f for f in w.t.fields(w.records[n],w.raw)[0]]
            reports.append(type_entry(one,len(reports)+1))
        else:w.note(n,"not checked: "+one["status"])
    # The requested type is always among the checked ones.
    reports.sort(key=lambda x:bare(x["type_name"])!=bare(name))
    checks=assertions({"layouts":reports[:32]},filename,"cpp")
    for x in reports[32:]:w.note(x["type_name"],"not checked: cap")
    head=f"// Drafted by ReverseForge from debug information of {session.input['sha256']}.\n// Declarations only. Compile the generated checks before using it.\n#pragma once\n#include <cstdint>\n\n"
    return head+text,checks.pop("source"),checks

def header(path,name,filename,*,authorized,pdb=None):
    if not authorized:raise ValueError("Explicit permission required")
    if not valid_name(name):raise ValueError("Use an exact type name such as Player or game::Player")
    with Session(path,pdb) as s:return _header(s,name,filename)

def _header(session,name,filename):
    t=session.types;r=read_layout(session,name)
    if r["status"]!="found":return {"status":r["status"],"report":r,"header":None,"checks":None}
    rows,spelling=t.find(name)
    if spelling!="tag":raise ValueError("Choose the named type itself; this name is a typedef of an unnamed one")
    w=_Writer(t)
    try:text=w.source(rows[0])
    except Unsupported as why:raise ValueError("This type cannot be written as a header: "+str(why)) from None
    text,source,checks=checked(w,session,name,text,filename)
    return {"status":"drafted","type_name":name,"input":session.input,**session.extra,"abi":r["abi"],"types":sorted(w.records),"enums":sorted(w.enums),"templates":sorted(w.templates),"notes":w.notes,"header":text,"checks":source,"check_summary":checks,
            "scope":"A declaration draft from compiler debug information, not original source. Template instances are written as explicit specializations of an undefined template. Function bodies, comments, macros, typedef names and default arguments are not recovered. Trust the layout only after the checks compile for the same ABI."}
