"""Propose one primary template from several observed instances. The result is an inference, checked by compiling it against every instance."""
from .template_args import Names,bare,cut,is_instance
from .type_header import MAX_TYPES,Unsupported,_Writer,_literal,_word,checked
from .type_layout import RECORDS,Session,valid_name

MAX_INSTANCES=24
_SKIP=("typedef","restrict")

def families(types):
    """{qualified template name: {instance name: entry}} for every complete class template instance outside other classes."""
    out={}
    for name,entries in types.records.items():
        e=entries[0];p=types.parent(e)
        if not is_instance(types._named(e)) or p is not None and p.tag in RECORDS:continue
        out.setdefault("::".join((*cut(name,"::")[:-1],bare(types._named(e).name))),{})[name]=entries
    return out

class _Pattern(_Writer):
    """Writes the chosen instances as one primary template. Every member must follow the parameters in all of them."""
    def __init__(self,types,key,group):
        super().__init__(types);self.key=key;self.group=group;self.done=False;self.found=[];self.own=[];self.title=None
    def introduce(self,e,key):
        return f"{key} {self.title}" if self.title else super().introduce(e,key)
    def replaced(self,name):return name in self.group
    def definition(self,n):
        if n not in self.group:return self.record(self.records[n])
        if self.done:return None
        self.done=True;return self.primary()
    def begin(self):self.done=False;self.found=[]
    def identity(self,e,depth=0):
        """Comparable type text without typedef names."""
        e=self.t.strip(e,_SKIP)
        if e is None:return "void"
        if depth>16:raise Unsupported("type too deep")
        go=lambda x:self.identity(self.d.ref(x),depth+1)
        if e.tag in ("const","volatile","pointer","reference","rvalue_reference","atomic"):return e.tag+"("+go(e)+")"
        if e.tag=="array":return f"array{self.t.dims(e)}({go(e)})"
        if e.tag=="subroutine":return f"function({go(e)};{self.signature(e,depth)})"
        if e.tag=="ptr_to_member":return f"member({self.identity(self.d.ref(e,'containing_type'),depth+1)};{go(e)})"
        return f"{e.tag} "+(self.t.scope(e) or e.name or str(e.offset))
    def signature(self,e,depth):return ",".join("..." if c.tag=="varargs" else self.identity(self.d.ref(c),depth+1) for c in e.children if c.tag in ("parameter","varargs"))
    def number(self,values):
        """Constant, a parameter, a parameter plus a constant, or a parameter times a constant."""
        if len(set(values))==1:return str(values[0])
        fits=[]
        for i,name in enumerate(self.names):
            p=[r[i].value for r in self.args]
            if self.args[0][i].kind!="value" or any(type(x) is not int for x in p):continue
            if p==values:return name
            step={v-x for v,x in zip(values,p)}
            if len(step)==1:k=step.pop();fits.append(f"{name} {'+' if k>0 else '-'} {abs(k)}");continue
            if all(x>0 and v%x==0 for v,x in zip(values,p)) and len({v//x for v,x in zip(values,p)})==1:fits.append(f"{name} * {values[0]//p[0]}")
        if not fits:raise Unsupported("a number does not follow the parameters")
        if len(fits)>1:self.found.append({"kind":"ambiguous_number","chosen":fits[0],"also":fits[1:4]})
        return fits[0]
    def many(self,types,name,depth=0):
        """One declarator that stands for the same position in every instance."""
        if depth>24:raise Unsupported("type too deep")
        ids=[self.identity(e) for e in types]
        fit=[n for i,n in enumerate(self.names) if self.args[0][i].kind=="type" and all(self.identity(r[i].type)==x for r,x in zip(self.args,ids))]
        if len(set(ids))==1:
            if fit:self.found.append({"kind":"undetermined","type":self.t.label(types[0])[:128],"parameters":fit,"reason":"same in every instance, so it may be fixed or a parameter"})
            return self.declare(types[0],name)
        if fit:
            if len(fit)>1:self.found.append({"kind":"ambiguous_parameter","chosen":fit[0],"also":fit[1:]})
            return (fit[0]+" "+name).rstrip()
        rows=[self.t.strip(e,_SKIP) for e in types]
        if None in rows or len({e.tag for e in rows})!=1:raise Unsupported("a type does not follow the parameters")
        tag=rows[0].tag;inner=[self.d.ref(e) for e in rows]
        if tag in ("const","volatile"):
            solid={getattr(self.t.strip(e,(*_SKIP,"const","volatile")),"tag",None) for e in inner}
            if solid=={"pointer"}:return self.many(inner,(tag+" "+name).rstrip(),depth+1)
            return tag+" "+self.many(inner,name,depth+1)
        if tag in ("pointer","reference","rvalue_reference"):
            mark={"pointer":"*","reference":"&","rvalue_reference":"&&"}[tag]+name;solid={getattr(self.t.strip(e,_SKIP),"tag",None) for e in inner}
            follows=any(self.args[0][i].kind=="type" and all(self.identity(r[i].type)==self.identity(e) for r,e in zip(self.args,inner)) for i in range(len(self.names)))
            return self.many(inner,"("+mark+")" if solid<={"array","subroutine"} and not follows else mark,depth+1)
        if tag=="array":
            dims=[self.t.dims(e) for e in rows]
            if len({len(d) for d in dims})!=1 or any(None in d for d in dims) or not dims[0]:raise Unsupported("arrays with different shapes")
            return self.many(inner,name+"".join(f"[{self.number([d[i] for d in dims])}]" for i in range(len(dims[0]))),depth+1)
        if tag=="subroutine":return self.many(inner,name+"("+self.shared(rows,depth+1)+")",depth+1)
        if tag in RECORDS or tag=="enum":return (self.shared_name(rows,depth+1)+" "+name).rstrip()
        raise Unsupported("a type does not follow the parameters")
    def shared(self,rows,depth,skip=0):
        """Parameter list of matching functions."""
        lists=[[c for c in e.children if c.tag in ("parameter","varargs")][skip:] for e in rows]
        if len({tuple(c.tag for c in l) for l in lists})!=1:raise Unsupported("functions with different parameters")
        return ", ".join("..." if group[0].tag=="varargs" else self.many([self.d.ref(c) for c in group],"",depth) for group in zip(*lists))
    def shared_name(self,rows,depth=0):
        for own,name in self.own:
            if [e.offset for e in own]==[self.t.complete(e).offset for e in rows]:return name
        if all(self.t.complete(e).offset==i.offset for e,i in zip(rows,self.instances)):return "::"+self.key+"<"+", ".join(self.names)+">"
        if rows[0].tag=="enum" or any(self.nested(e) or not is_instance(self.t._named(e)) for e in rows):raise Unsupported("a type does not follow the parameters")
        keys={"::".join((*cut(self.t.scope(e) or "?","::")[:-1],bare(self.name(e)))) for e in rows}
        if len(keys)!=1:raise Unsupported("a type does not follow the parameters")
        for e in rows:
            n=self.spelled(e)
            if n not in self.group:self.forward[n]=e
        args=[self.arguments(e) for e in rows];out=[]
        if len({tuple(r.kind for r in a) for a in args})!=1:raise Unsupported("template with different parameter kinds")
        for group in zip(*args):
            if group[0].kind=="type":
                self.inside+=1
                try:out.append(self.many([r.type for r in group],"",depth+1))
                finally:self.inside-=1
            elif group[0].kind=="value":
                if any(type(r.value) is not int for r in group):raise Unsupported("template argument without a plain constant")
                out.append(self.argument(group[0]) if len({r.value for r in group})==1 else self.number([r.value for r in group]))
            else:raise Unsupported("a parameter pack inside another template")
        return "::"+keys.pop()+"<"+", ".join(out)+">"
    def primary(self):
        rows=list(self.group.values());self.instances=rows;self.args=[self.arguments(e) for e in rows];self.names=self.parameter_names(self.key);self.own=[]
        if any(r.kind not in ("type","value") for r in self.args[0]) or len({len(r) for r in self.templates[self.key].values()})!=1:raise Unsupported("a template with a parameter pack or template parameter")
        return self.parameter_list(self.key)+" "+self.shape(rows,self.key.split("::")[-1])
    def shape(self,rows,name):
        reads=[self.t.read(e) for e in rows];first=reads[0];bases=[]
        if len({len(r["bases"]) for r in reads})!=1:raise Unsupported("instances with different base classes")
        for group in zip(*(r["bases"] for r in reads)):
            if len({(b["access"],b["virtual"]) for b in group})!=1 or any(b["_entry"] is None for b in group):raise Unsupported("instances with different base classes")
            if any(b["type"] not in self.records for b in group):raise Unsupported("a base class cannot be written")
            text=self.many([b["_entry"] for b in group],"");bases.append((group[0]["access"] or "public")+(" virtual " if group[0]["virtual"] else " ")+text)
        packed={self.packing(r) for r in reads}
        if len(packed)!=1:raise Unsupported("instances with different packing")
        packed=packed.pop()
        if packed:self.note(self.key,"packed attribute inferred from offsets")
        aligned={r["alignment"] for r in reads}
        if len(aligned)!=1:raise Unsupported("instances with different explicit alignment")
        self.title=name
        try:head=self.heading(rows[0],packed)
        finally:self.title=None
        return head+(" : "+", ".join(bases) if bases else "")+" {\n"+self.members_of(rows,reads,name)+"}"+self.closing(packed)
    def nested_types(self,rows,put):
        """Nested classes and enums that exist in every instance, declared first and defined when their members follow the parameters."""
        table=[{c.name:c for c in e.children if c.tag in (*RECORDS,"enum") and c.name and (not c.get("declaration") or c.tag=="enum" and c.get("byte_size"))} for e in rows]
        shared=[n for n in table[0] if all(n in t and t[n].tag==table[0][n].tag for t in table)];left=[]
        for n in shared:
            group=[t[n] for t in table]
            if group[0].tag=="enum":
                if len({(self.t.size(e),tuple((c.name,c.get("const_value")) for c in e.children)) for e in group})!=1:continue
                put("public",self.enum_text(group[0]))
                if group[0].get("declaration"):self.note(self.key+"::"+n,"enumerators not recorded")
            else:put("public",{"structure":"struct"}.get(group[0].tag,group[0].tag)+" "+_word(n));left.append((n,group))
            self.own.append((group,n))
        while left:
            before=len(left)
            for n,group in list(left):
                held=self.held(group[0]);waiting={x.offset for m,g in left for x in g if m!=n}
                if held&waiting:continue
                put("public",self.shape(group,_word(n)));left.remove((n,group))
            if len(left)==before:raise Unsupported("nested types depend on each other by value")
    def held(self,e):
        out=set()
        for m in self.t.read(e)["members"]:
            x=self.t.strip(m["_entry"])
            while x is not None and x.tag=="array":x=self.t.strip(self.d.ref(x))
            if x is not None and x.tag in RECORDS:
                out.add(x.offset)
                if self.name(x) is None:out|=self.held(x)
        return out
    def members_of(self,rows,reads,name):
        out=[];level=None;union=rows[0].tag=="union";kept=len(self.own)
        def put(access,text):
            nonlocal level
            access=access or "public"
            if access!=level and not union and name is not None:out.append(access+":\n");level=access
            out.append(text+";\n")
        if name is not None:
            self.nested_types(rows,put)
            lists=[[m for m in r["methods"] if not m["artificial"]] for r in reads]
            if len({tuple((bare(m["name"]),m["virtual"]) for m in l) for l in lists})!=1:
                if any(m["virtual"] for l in lists for m in l):raise Unsupported("instances with different virtual functions")
                self.note(self.key,"member functions left out: they differ between instances")
            else:
                for group in zip(*lists):
                    try:
                        text=self.shared_method(group,name)
                        if text+";\n" in out:raise Unsupported("same signature recorded twice")
                        put(group[0]["access"],text)
                    except Unsupported as why:
                        self.note(self.key,"method left out: "+str(why))
                        if group[0]["virtual"]:self.opaque+=1;put(group[0]["access"],f"virtual void rf_virtual_{self.opaque}()")
            if any(r["static_members"] for r in reads):self.note(self.key,"static members left out")
        if len({tuple((m["name"],m["access"],m["bit_size"] is None) for m in r["members"]) for r in reads})!=1:raise Unsupported("instances with different members")
        trees=[self.tree(e,r) for e,r in zip(rows,reads)]
        if any(t!=trees[0] for t in trees):raise Unsupported("instances with different overlapping members")
        columns=list(zip(*(r["members"] for r in reads)))
        if trees[0]!=list(range(len(columns))):self.note(self.key,"unnamed unions inferred from overlapping members")
        def place(x):
            if type(x) is int:return columns[x][0]["access"],self.shared_member(columns[x])
            parts=[place(y) for y in x[1]];return parts[0][0],x[0]+" {\n"+"".join(t+";\n" for _,t in parts)+"}"
        for x in trees[0]:put(*place(x))
        del self.own[kept if name is not None else len(self.own):];return "".join(out)
    def shared_member(self,group):
        word=_word(group[0]["name"]) if group[0]["name"] is not None else "";targets=[]
        for m in group:
            x=self.t.complete(self.t.strip(m["_entry"]))
            while x is not None and x.tag=="array":x=self.t.complete(self.t.strip(self.d.ref(x)))
            targets.append(x)
            if x is not None and x.tag in RECORDS and self.name(x) is not None and self.t.scope(x) not in self.records and not any(x.offset in [e.offset for e in own] for own,_ in self.own):raise Unsupported(f"member {word}: its type cannot be written: "+self.refused.get(self.t.scope(x),"unknown reason")[:160])
        try:
            if word=="" or all(x is not None and x.tag in RECORDS and self.name(x) is None for x in targets):
                if any(x is None or x.tag not in RECORDS for x in targets) or any(self.t.strip(m["_entry"]).tag=="array" for m in group):raise Unsupported("unnamed member type")
                text={"structure":"struct"}.get(targets[0].tag,targets[0].tag)+" {\n"+self.members_of(targets,[self.t.read(x) for x in targets],None)+"} "+word
            else:text=self.many([m["_entry"] for m in group],word)
            if group[0]["bit_size"] is not None:text+=" : "+self.number([m["bit_size"] for m in group])
            explicit={m["_die"].get("alignment") for m in group}
            if explicit!={None}:
                a=explicit.pop()
                if explicit or type(a) is not int or not 0<a<=4096 or a&(a-1):raise Unsupported("different explicit alignment")
                text=f"alignas({a}) "+text
        except Unsupported as why:
            raise Unsupported(str(why) if str(why).startswith("member ") else f"member {word or '(unnamed)'}: {why}") from None
        return text.rstrip()
    def shared_method(self,group,name):
        m=group[0];dies=[x["_die"] for x in group];rows=[[c for c in d.children if c.tag in ("parameter","varargs")] for d in dies];first=dies[0]
        if len({len([c for c in r if c.get("artificial")]) for r in rows})!=1:raise Unsupported("functions with different parameters")
        this=bool(rows[0] and rows[0][0].get("artificial"));plain=bare(m["name"])
        if plain.lstrip("~")==name:text=plain+"("+self.shared(dies,0,sum(bool(c.get("artificial")) for c in rows[0]))+")"
        else:
            from .type_header import _OPERATORS
            if m["name"] not in _OPERATORS:_word(m["name"])
            text=self.many([self.d.ref(d) for d in dies],m["name"]+"("+self.shared(dies,0,int(this))+")")
        if this:
            p=self.t.strip(self.d.ref(rows[0][0]));q=self.d.ref(p) if p is not None and p.tag=="pointer" else None
            while q is not None and q.tag in ("const","volatile"):text+=" "+q.tag;q=self.d.ref(q)
        text+=" &" if first.get("reference") else " &&" if first.get("rvalue_reference") else ""
        tail=" = delete" if first.get("deleted") else " = 0" if m["pure"] else " = default" if first.get("defaulted")==1 else ""
        return ("virtual " if m["virtual"] else "static " if not this and m["static"] and plain.lstrip("~")!=name else "")+text+tail

def _shape(types,e):
    r=types.read(e);return (e.tag,tuple((m["name"],m["access"],m["bit_size"] is None) for m in r["members"]),tuple((b["access"],b["virtual"]) for b in r["bases"]))

def inventory(path,*,authorized,contains=None,limit=200,pdb=None):
    if not authorized:raise ValueError("Explicit permission required")
    if type(limit) is not int or not 1<=limit<=2000:raise ValueError("Use a limit from 1 to 2000")
    with Session(path,pdb) as s:
        t=s.types;before=s.input;found=[(n,g) for n,g in sorted(families(t).items()) if not contains or contains.casefold() in n.casefold()];total=len(found)
        rows=[{"template":n,"instances":len(g),"member_shapes":len({_shape(t,entries[0]) for entries in g.values()}),"examples":[x[:200] for x in sorted(g)[:5]]} for n,g in found[:limit]]
    return {"schema_version":1,"kind":"template-inventory","classification":"observed","input":before,**s.extra,"status":"no_debug_info" if not t.d.present else "partial" if t.d.partial or t.d.split or total>limit else "listed","total":total,"templates":rows,
            "scope":"Complete class template instances named in this file's debug information, grouped by template. Function templates and member templates are left out."}

def draft(path,name,filename,*,authorized,pdb=None):
    """Primary template that reproduces the largest group of same-shaped instances, with the rest as specializations."""
    if not authorized:raise ValueError("Explicit permission required")
    if not valid_name(name) or "<" in name:raise ValueError("Use the template name without arguments, such as game::Box")
    with Session(path,pdb) as s:return _draft(s,name,filename)

def _draft(session,name,filename):
    t=session.types;group=families(t).get(name)
    base={"schema_version":1,"kind":"template-draft","classification":"inferred","template":name,"input":session.input,**session.extra,"abi":t.d.abi}
    def stop(status,**kw):return {**base,"status":status,**kw,"header":None,"checks":None}
    if not t.d.present:return stop("no_debug_info")
    if not group:return stop("not_found")
    rows={};left=[]
    for n,entries in sorted(group.items()):
        shapes={repr((t.read(e)["size_bytes"],[(m["name"],m["offset_bytes"],m["bit_offset"]) for m in t.read(e)["members"]])) for e in entries}
        if len(shapes)>1:left.append({"instance":n[:200],"reason":"different definitions in one file"})
        elif len(rows)>=MAX_INSTANCES:left.append({"instance":n[:200],"reason":"instance cap"})
        else:rows[n]=entries[0]
    if len(rows)<2:return stop("too_few_instances",instances=sorted(rows),excluded=left)
    shapes={}
    for n,e in rows.items():shapes.setdefault(_shape(t,e),{})[n]=e
    chosen=max(shapes.values(),key=lambda g:(len(g),sorted(g)))
    if len(chosen)<2:return stop("no_common_shape",instances=sorted(rows),excluded=left)
    w=_Pattern(t,name,chosen)
    try:
        for e in rows.values():w.collect(e)
        text=w.write();arguments_=[w.arguments(e) for e in chosen.values()]
    except Unsupported as why:return stop("no_common_pattern",reason=str(why),instances=sorted(rows),excluded=left)
    header,source,checks=checked(w,session,name,text,filename)
    names=w.parameter_names(name);varied=[len({w.identity(r[i].type) if r[i].kind=="type" else r[i].value for r in arguments_})>1 for i in range(len(names))]
    notes=[]
    for x in w.found:
        if x not in notes:notes.append(x)
    return {**base,"status":"drafted","parameters":[{"name":n,"kind":r.kind,"name_recorded":r.name==n,"varies":v} for n,r,v in zip(names,arguments_[0],varied)],"covered":sorted(chosen),"specializations":sorted(set(rows)-set(chosen)),"excluded":left,"open_questions":notes[:64],
            "types":sorted(w.records),"templates":sorted(w.templates),"notes":w.notes,"header":header.replace("// Drafted by","// Inferred draft by",1),"checks":source,"check_summary":checks,
            "scope":"A hypothesis that fits the listed instances, not the original template. Other templates can produce the same instances. Constraints, default arguments, partial specializations, static members and function bodies are not recovered. It is supported only after layout_check.cpp compiles for the same ABI, and then only for the listed instances."}
