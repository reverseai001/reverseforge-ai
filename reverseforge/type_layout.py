"""C and C++ record layouts from DWARF: classes, base classes, unions, nested and anonymous members. Never runs the binary."""
import re
from pathlib import Path
from .dwarf_reader import Dwarf,Block,_Cursor
from .evidence import is_link,digest_object
from .largefiles import stream_hash
from .pdb_reader import PdbTypes,codeview_identity,is_pdb

MAX_MEMBERS=512
MAX_FIELDS=1024
MAX_DEPTH=8
RECORDS=("class","structure","union")
# Letters, digits, scopes and template arguments only, so a name can never close or comment out generated code.
# Template arguments add balanced parentheses, a minus sign and simple character literals, such as Flag<(Kind)1, 'a'>.
_TYPE=re.compile(r"[A-Za-z_](?:[A-Za-z0-9_:<>, *&()\[\]-]|'[A-Za-z0-9_]'){0,511}")
_IDENT=re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}")
_ACCESS={1:"public",2:"protected",3:"private"}
_WRAPPERS=("typedef","const","volatile","restrict","atomic")

def _balanced(name):
    open_=[]
    for c in name:
        if c in "<([":open_.append(c)
        elif c in ">)]":
            if not open_ or open_.pop()!={">":"<",")":"(","]":"["}[c]:return False
        elif c in "-,*&" and not open_:return False
    return not open_

def valid_name(name):
    return isinstance(name,str) and len(name)<=(512 if "<" in name else 256) and _TYPE.fullmatch(name) is not None and ":::" not in name and "(anonymous" not in name and "<lambda" not in name and _balanced(name)

def open_debug(path,pdb=None):
    """Debug entries of an ELF or PE file, of a PDB file, or of a PE file with its matching PDB."""
    path=Path(path)
    if is_link(path) or not path.is_file():raise ValueError("Expected a regular file")
    if pdb is None:return PdbTypes(path) if is_pdb(path) else Dwarf(path)
    wanted=codeview_identity(path)
    if wanted is None:raise ValueError("This PE file does not say which PDB belongs to it")
    d=PdbTypes(pdb)
    if (d.guid,d.age)!=(wanted["guid"],wanted["age"]):
        d.close();raise ValueError("This PDB belongs to a different build of the program")
    return d

class Session:
    """One parsed file with its hashes. `finish` closes it and refuses a file that changed meanwhile."""
    def __init__(self,path,pdb=None):
        self.path=Path(path);self.pdb=None if pdb is None else Path(pdb);self.input=stream_hash(self.path);self.pdb_input=None if pdb is None else stream_hash(self.pdb)
        self.types=Types(self.path,self.pdb);d=self.types.d;self.extra={}
        if d.format=="PDB":self.extra={"pdb":{**(self.pdb_input or self.input),"guid":d.guid,"age":d.age,"matched_to_binary":pdb is not None}}
        elif d.format=="PE" and not d.present:
            wanted=codeview_identity(self.path)
            if wanted:self.extra={"separate_pdb":wanted}
    def __enter__(self):return self
    def __exit__(self,*error):
        if self.types.d.format=="PDB":self.types.d.close()
        if error[0] is None and (stream_hash(self.path)!=self.input or self.pdb is not None and stream_hash(self.pdb)!=self.pdb_input):raise ValueError("File changed while reading")

class Types:
    def __init__(self,path,pdb=None):
        self.d=open_debug(path,pdb)
        try:self._collect()
        except BaseException:
            # Windows cannot replace or delete a file that is still open.
            if self.d.format=="PDB":self.d.close()
            raise
    def _collect(self):
        self.pointer=self.d.abi["class"]//8;self.records={};self.aliases={};self.declared=set()
        for e in self.d.entries.values():
            if e.tag in RECORDS:
                name=self.scope(e)
                if name and (e.get("declaration") or "signature" in e.attrs):self.declared.add(name)
                elif name:self.records.setdefault(name,[]).append(e)
            elif e.tag=="typedef":
                target=self.d.ref(e);name=self.scope(e)
                if name and target is not None and target.tag in RECORDS and target.name is None:self.aliases.setdefault(name,[]).append(target)
        if self.d.format=="PDB":
            for name,e in self.d.aliases():
                if e not in self.aliases.setdefault(name,[]):self.aliases[name].append(e)
    def _named(self,e):
        """Entry that carries the name: type units leave it on the signed definition, split definitions on the first declaration."""
        for key in ("signature","specification"):
            if e is not None and e.name is None and key in e.attrs:
                x=self.d.ref(e,key)
                if x is not None and x.name:return x
        return e
    def parent(self,e):
        """Enclosing entry, taken from the declaration when the definition sits elsewhere."""
        x=self.d.ref(e,"specification")
        return (x if x is not None else e).parent
    def scope(self,e,depth=0):
        """Qualified name, or None for unnamed types and types local to a function."""
        if depth>64:return None
        real=self.d.ref(e,"signature")
        if real is not None:return self.scope(real,depth+1)
        name=self._named(e).name or ("(anonymous namespace)" if e.tag=="namespace" else "(anonymous)" if depth else None)
        p=self.parent(e)
        if name is None:return None
        if e.tag in RECORDS and "<" not in name:name+=self.arguments(e,depth)
        if p is None or p.tag in ("compile_unit","type_unit","skeleton"):return name
        outside=self.scope(p,depth+1) if p.tag in ("namespace",*RECORDS,"enum") else None
        return None if outside is None else outside+"::"+name
    def arguments(self,e,depth=0):
        """Template arguments of an instance whose recorded name leaves them out (-gsimple-template-names)."""
        out=[];found=False
        def value(x):
            v=x.get("const_value","?");kind=self.strip(self.d.ref(x))
            if kind is not None and kind.tag=="enum":return f"({self.label(kind,depth+1)}){v}"
            return ("true" if v else "false") if kind is not None and kind.name=="bool" else str(v)
        for c in e.children:
            if c.tag not in ("template_type","template_value","template_template","template_pack"):continue
            found=True
            for x in c.children if c.tag=="template_pack" else (c,):
                out.append(self.label(self.d.ref(x),depth+1) if x.tag=="template_type" else str(x.get("template_name")) if x.tag=="template_template" else value(x))
        return "<"+", ".join(out)+">" if found else ""
    def strip(self,e,tags=_WRAPPERS):
        for _ in range(64):
            if e is not None and "signature" in e.attrs:e=self.complete(e)
            if e is None or e.tag not in tags:return e
            e=self.d.ref(e)
        raise ValueError("Type chain too long")
    def complete(self,e):
        """Definition behind a forward declaration, when the file has exactly one shape for that name."""
        if e is not None and "signature" in e.attrs:return self.d.ref(e,"signature") or e
        if e is None or e.tag not in RECORDS or not e.get("declaration"):return e
        found=self.records.get(self.scope(e) or "",[])
        return found[0] if found else e
    def dims(self,e):
        out=[]
        for c in e.children:
            if c.tag!="subrange":continue
            n=c.get("count");upper=c.get("upper_bound");low=c.get("lower_bound",0)
            if type(n) is not int and type(upper) is int and type(low) is int:n=0 if upper in (0xffffffff,0xffffffffffffffff) else upper-low+1
            out.append(n if type(n) is int and 0<=n<2**31 else None)
        return out
    def size(self,e,depth=0):
        e=self.complete(self.strip(e))
        if e is None or depth>32:return None
        n=e.get("byte_size")
        if type(n) is int:return n
        if e.tag in ("pointer","reference","rvalue_reference"):return self.pointer
        if e.tag=="ptr_to_member" and self.d.format=="ELF":
            # Itanium C++ ABI: a member function pointer also stores a this adjustment.
            target=self.strip(self.d.ref(e));return self.pointer*(2 if target is not None and target.tag=="subroutine" else 1)
        if e.tag=="array":
            one=self.size(self.d.ref(e),depth+1);dims=self.dims(e)
            if one is None or not dims or None in dims:return None
            for d in dims:one*=d
            return one
        if e.tag=="enum":return self.size(self.d.ref(e),depth+1)
        return None
    def label(self,e,depth=0):
        """Readable type, for people. Not a promise that the text compiles."""
        if e is None:return "void"
        if depth>16:return "..."
        inner=lambda:self.label(self.d.ref(e),depth+1)
        if e.tag=="typedef":return self.scope(e) or e.name or "?"
        if e.tag in ("const","volatile","restrict","atomic"):
            t=inner();return t+" "+e.tag if t.endswith("*") else e.tag+" "+t
        if e.tag in ("pointer","reference","rvalue_reference"):
            mark={"pointer":"*","reference":"&","rvalue_reference":"&&"}[e.tag];target=self.strip(self.d.ref(e),("const","volatile"))
            if target is not None and target.tag=="subroutine":
                r=self.label(self.d.ref(target),depth+1);return f"{r} ({mark})({self.parameters(target,depth+1)})"
            return inner()+mark
        if e.tag=="array":return inner()+"".join("[]" if n is None else f"[{n}]" for n in self.dims(e))
        if e.tag=="subroutine":return f"{inner()} ({self.parameters(e,depth+1)})"
        if e.tag=="ptr_to_member":return inner()+" member pointer"
        return self.scope(e) or e.name or "(anonymous "+(e.tag or "type")+")"
    def parameters(self,e,depth=0,skip_this=False):
        rows=[c for c in e.children if c.tag in ("parameter","varargs")]
        if skip_this and rows and rows[0].get("artificial"):rows=rows[1:]
        return ", ".join("..." if c.tag=="varargs" else self.label(self.d.ref(c),depth) for c in rows)
    def place(self,e):
        """Constant byte offset of a member or base, None when it needs run-time data."""
        v=e.get("data_member_location")
        if v is None:return None
        if type(v) is int:return v if 0<=v<2**31 else None
        if isinstance(v,Block) and v[:1]==b"\x23":
            c=_Cursor(v,self.d.order,1);n=c.uleb();return n if c.at==len(v) and n<2**31 else None
        return None
    def access(self,e,parent):
        """Compilers disagree on the DWARF 2 default, so an unstated access stays unknown there."""
        v=_ACCESS.get(e.get("accessibility"));return v or (None if parent.unit["version"]==2 else "private" if parent.tag=="class" else "public")
    def bits(self,e,size):
        """(width, bit offset from the start of the record). DWARF 2-3 counts from the storage unit's high end."""
        width=e.get("bit_size")
        if width is None:return None,None
        if type(width) is not int or not 0<=width<=1024:raise ValueError("Invalid bit-field width")
        at=e.get("data_bit_offset")
        if type(at) is int:return width,at
        old=e.get("bit_offset");unit=e.get("byte_size") if type(e.get("byte_size")) is int else size;byte=self.place(e)
        if type(old) is int and type(unit) is int and byte is not None:
            if old>=2**63:old-=2**64
            at=byte*8+(unit*8-old-width if self.d.abi["little_endian"] else old)
            return width,at if at>=0 else None
        return width,None
    def read(self,e):
        """One record without following nested ones."""
        kind={"structure":"struct"}.get(e.tag,e.tag);bases=[];members=[];static=[];methods=[];vtable=None
        for c in e.children:
            if len(bases)+len(members)+len(static)+len(methods)>MAX_MEMBERS:raise ValueError("Record member cap")
            target=self.d.ref(c)
            if c.tag=="inheritance":
                virtual=bool(c.get("virtuality"));base=self.complete(self.strip(target))
                bases.append({"type":self.scope(base) if base is not None else None,"offset_bytes":None if virtual else self.place(c),"virtual":virtual,"access":self.access(c,e),"_entry":base})
            elif c.tag=="member" or c.tag=="variable":
                if c.tag=="variable" or c.get("external") or c.get("declaration"):
                    # Clang 21 and later describe the virtual table as a static member, "_vtable$". The compiler made it, not the source.
                    if c.get("artificial"):continue
                    static.append({"name":c.name,"type":self.label(target),"access":self.access(c,e)});continue
                size=self.size(target);width,bit=self.bits(c,size);at=self.place(c)
                if at is None and width is None:at=0 if e.tag=="union" else None
                if at is None and width is None and c.name is None:raise ValueError("Member without a location")
                if c.get("artificial") or (c.name or "").startswith(("_vptr.","_vptr$")):
                    if (c.name or "").startswith("_vptr"):vtable=at
                    continue
                members.append({"name":c.name,"type":self.label(target),"offset_bytes":at if width is None else None,"size_bytes":size if width is None else None,
                                "bit_size":width,"bit_offset":bit,"reference":getattr(self.strip(target),"tag",None) in ("reference","rvalue_reference"),"access":self.access(c,e),"_entry":target,"_die":c})
            elif c.tag=="subprogram" and c.name:
                slot=c.get("vtable_elem_location")
                if isinstance(slot,Block) and slot[:1]==b"\x10":slot=_Cursor(slot,self.d.order,1).uleb()
                methods.append({"name":c.name,"returns":self.label(target),"parameters":self.parameters(c,skip_this=True),"virtual":bool(c.get("virtuality")),"pure":c.get("virtuality")==2,
                                "vtable_slot":slot if type(slot) is int else None,"static":c.get("object_pointer") is None and not any(x.tag=="parameter" and x.get("artificial") for x in c.children),
                                "access":self.access(c,e),"artificial":bool(c.get("artificial")),"_die":c})
        size=e.get("byte_size");align=e.get("alignment")
        return {"record":kind,"size_bytes":size if type(size) is int else None,"alignment":align if type(align) is int else None,"bases":bases,"members":members,"static_members":static,"methods":methods,"vtable_pointer_offset":vtable}
    def fields(self,e,stop=()):
        """Every reachable non-static data member as a path from the start of the record, plus what could not be placed."""
        out=[];notes=[]
        def walk(e,base,path,via,depth,hidden):
            if e is None or e.get("declaration"):notes.append({"path":path or None,"reason":"incomplete type"});return
            if depth>MAX_DEPTH:notes.append({"path":path or None,"reason":"nesting cap"});return
            r=self.read(e);own=hidden|{m["name"] for m in r["members"] if m["name"]}|{m["name"] for m in r["static_members"] if m["name"]}|{m["name"] for m in r["methods"]}
            for b in r["bases"]:
                if b["virtual"] or b["offset_bytes"] is None:notes.append({"path":path or None,"base":b["type"],"reason":"virtual base has no fixed offset"});continue
                walk(b["_entry"],base+b["offset_bytes"],path,[*via,b["type"]],depth+1,own)
            for m in r["members"]:
                target=self.complete(self.strip(m["_entry"]));record=target is not None and target.tag in RECORDS
                if m["name"] is None:
                    if record and m["offset_bytes"] is not None:walk(target,base+m["offset_bytes"],path,via,depth+1,hidden)
                    continue
                name=(path+"." if path else "")+m["name"]
                if len(out)>=MAX_FIELDS:raise ValueError("Flattened field cap")
                at=None if m["offset_bytes"] is None else base+m["offset_bytes"]
                out.append({"path":name,"offset_bytes":at,"size_bytes":m["size_bytes"],"bit_size":m["bit_size"],"bit_offset":None if m["bit_offset"] is None else base*8+m["bit_offset"],
                            "type":m["type"][:256],"reference":m["reference"],"access":m["access"],"inherited_from":via[-1] if via else None,"hidden":m["name"] in hidden})
                if record and at is not None and m["bit_size"] is None and m["_die"].offset not in stop:walk(target,at,name,[],depth+1,set())
        walk(e,0,"",[],0,set())
        # The same name through two bases is ambiguous in C++, so no single path names either of them.
        count={}
        for f in out:
            if not f["hidden"]:count[f["path"]]=count.get(f["path"],0)+1
        lost={f["path"] for f in out if f["hidden"] and f["path"] not in count}|{k for k,n in count.items() if n>1}
        for f in out:
            parts=f["path"].split(".")
            if any(".".join(parts[:i]) in lost for i in range(1,len(parts)+1)):f["hidden"]=True
        return out,notes
    def polymorphic(self,e,depth=0):
        """Has virtual functions of its own or inherited. A virtual base alone also adds a hidden pointer, but does not count."""
        e=self.complete(e)
        if e is None or depth>MAX_DEPTH:return False
        return any(c.tag=="subprogram" and c.get("virtuality") for c in e.children) or any(c.tag=="inheritance" and self.polymorphic(self.strip(self.d.ref(c)),depth+1) for c in e.children)
    def find(self,name):
        rows=self.records.get(name)
        return (rows,"tag") if rows else (self.aliases.get(name,[]),"typedef")

def _public(v):
    if isinstance(v,dict):return {k:_public(x) for k,x in v.items() if not k.startswith("_")}
    return [_public(x) for x in v] if isinstance(v,list) else v

def layout(path,name,*,authorized,pdb=None):
    if not authorized:raise ValueError("Explicit permission required")
    if not valid_name(name):raise ValueError("Use an exact type name such as Player or game::Player")
    with Session(path,pdb) as s:return read_layout(s,name)

def read_layout(session,name):
    """Report for one name from an already parsed file."""
    t=session.types;before=session.input;d=t.d;source="pdb" if d.format=="PDB" else "dwarf"
    report={"schema_version":1,"kind":"type-layout","provenance":source,"classification":"observed","input":before,"tool":f"reverseforge {source} reader","version":"1","format":d.format,"abi":d.abi,"dwarf_versions":sorted(d.versions),"type_name":name,**session.extra,"matches":[],
            "scope":"Declarations recorded by the compiler in debug information. Bit offsets count from the start of the record. Virtual bases have no fixed offset. Not a recovery from code and not proof that the program uses the type this way."}
    if not d.present:return {**report,"status":"no_debug_info"}
    rows,spelling=t.find(name);shapes={}
    for e in rows:
        body=_public(t.read(e));fields,notes=t.fields(e);m={**body,"polymorphic":t.polymorphic(e),"spelling":spelling,"fields":fields,"notes":notes}
        key=digest_object(m)
        if key in shapes:shapes[key]["definitions"]+=1
        elif len(shapes)>=32:return {**report,"status":"partial_limit"}
        else:shapes[key]={"definitions":1,"entry":hex(e.offset[1]),**m}
    report["matches"]=list(shapes.values())
    status="partial_limit" if d.partial else "found" if len(shapes)==1 else "ambiguous" if shapes else "split_debug_info" if d.split else "declaration_only" if name in t.declared else "not_found"
    return {**report,"status":status}

def inventory(path,*,authorized,contains=None,limit=500,pdb=None):
    if not authorized:raise ValueError("Explicit permission required")
    if type(limit) is not int or not 1<=limit<=5000:raise ValueError("Use a limit from 1 to 5000")
    with Session(path,pdb) as s:
        t=s.types;before=s.input;rows=[]
        found=[(name,spelling,entries) for spelling,table in (("tag",t.records),("typedef",t.aliases)) for name,entries in table.items() if not contains or contains.casefold() in name.casefold()]
        found.sort(key=lambda x:x[0]);total=len(found)
        for name,spelling,entries in found[:limit]:
            kids=[c.tag for c in entries[0].children]
            rows.append({"name":name,"record":{"structure":"struct"}.get(entries[0].tag,entries[0].tag),"spelling":spelling,"size_bytes":entries[0].get("byte_size"),"definitions":len(entries),
                         "bases":kids.count("inheritance"),"members":kids.count("member"),"polymorphic":t.polymorphic(entries[0])})
    return {"schema_version":1,"kind":"type-inventory","input":before,**s.extra,"abi":t.d.abi,"format":t.d.format,"status":"no_debug_info" if not t.d.present else "partial" if t.d.partial or t.d.split or total>limit else "listed",
            "total":total,"types":rows,"scope":"Named records in this file's debug information. Unnamed and function-local types are left out."}
