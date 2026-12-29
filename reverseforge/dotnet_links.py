"""Does a .NET library still find what it uses? Its references are compared with the libraries of a game as they are now.

After an update of a game, a mod often fails because a class, method or field that it calls is gone or takes something else. That
stands in the file, so it can be read before anybody starts the game. Nothing is loaded or run. Calls that a mod looks up by name
while it runs (reflection), and everything that depends on what a method does, cannot be seen here."""
from .dotnet_metadata import Assembly,_packed

MOST_ROWS=200_000;DEEP=40
_OBJECT={"ToString","Equals","GetHashCode","GetType","ReferenceEquals","MemberwiseClone","Finalize",".ctor"}
_SIMPLE={1:"void",2:"bool",3:"char",4:"sbyte",5:"byte",6:"short",7:"ushort",8:"int",9:"uint",10:"long",11:"ulong",12:"float",13:"double",14:"string",0x16:"typedref",0x18:"nint",0x19:"nuint",0x1c:"object"}
_FRAMEWORK=("mscorlib","netstandard","system","microsoft.csharp","microsoft.win32","windowsbase","microsoft.extensions")

class Library:
    """One assembly with the names of its types, read when they are asked for."""
    def __init__(self,path):
        self.a=a=Assembly(path);self.name=(a.identity() or {"name":""})["name"];self.outer={r[0]:r[1] for r in a.rows(41)};self.types={};self.moved={}
        for i in range(1,a.count.get(2,0)+1):self.types.setdefault(self.full(i),i)
        for _,_,n,s,i in a.rows(39):
            t,row=a.coded("Implementation",i)
            if t==35:self.moved[(a.string(s)+"." if a.string(s) else "")+a.string(n)]=a.string(a.row(35,row)[6])
        self._members={};self._faces=None
    def full(self,i,depth=0):
        name=self.a.type_name(2,i);out=self.outer.get(i);return name if not out or depth>DEEP else self.full(out,depth+1)+"/"+name
    def members(self,i):
        """name → (signatures of methods, signatures of fields) of one type."""
        if i not in self._members:
            a=self.a;out={};last=i>=a.count[2];r=a.row(2,i);n=None if last else a.row(2,i+1)
            for k,table,at in ((0,6,5),(1,4,4)):
                for j in range(r[at],a.count.get(table,0)+1 if last else min(n[at],a.count.get(table,0)+1)):
                    x=a.row(table,j);name,sig=(x[3],x[4]) if table==6 else (x[1],x[2]);out.setdefault(a.string(name),([],[]))[k].append(sig)
            self._members[i]=out
        return self._members[i]
    def parents(self,i):
        """(table, row) of the base class, and for an interface those that it brings."""
        p=self.a.row(2,i)[3];out=[self.a.coded("TypeDefOrRef",p)] if p>>2 else []
        if self.a.row(2,i)[0]&0x20:
            if self._faces is None:
                self._faces={}
                for c,f in self.a.rows(9):self._faces.setdefault(c,[]).append(f)
            out+=[self.a.coded("TypeDefOrRef",f) for f in self._faces.get(i,[])]
        return out
    def scope(self,ref,depth=0):
        """(library name or None for this one, full name) of a TypeRef."""
        s,_,_=self.a.row(1,ref);name=self.a.type_name(1,ref)
        if not s>>2:return None,name
        t,i=self.a.coded("ResolutionScope",s)
        if t==35:return self.a.string(self.a.row(35,i)[6]),name
        if t==1 and depth<DEEP:lib,out=self.scope(i,depth+1);return lib,out+"/"+name
        return None,name
    def named(self,table,row):
        """(library, full name) of a type token, or None for one that has no name of its own, such as an array."""
        if table==2:return None,self.full(row)
        if table==1:return self.scope(row)
        raw=self.a.blob(self.a.row(27,row)[0])
        if raw[:1]!=b"\x15" or raw[1:2] not in (b"\x11",b"\x12"):return None
        v,_=_packed(raw,2);return self.named(*self.a.coded("TypeDefOrRef",v))
    def signature(self,at):
        """A signature with names instead of row numbers, so that two libraries can be compared. (count of parameters or None for a field, text or None)"""
        raw=self.a.blob(at);kind=raw[0]
        if kind&0xf==6:text,_=self._type(raw,1);return None,text
        p=1
        if kind&0x10:_,p=_packed(raw,p)
        n,p=_packed(raw,p);out=[]
        for _ in range(min(n,1000)+1):
            t,p=self._type(raw,p)
            if t is None or p>=len(raw) and len(out)<n:
                if t is None:return n,None
            out.append(t)
        return n,f"{'static ' if not kind&0x20 else ''}{out[0]}({','.join(out[1:])})"
    def _type(self,raw,p,depth=0):
        if depth>DEEP or p>=len(raw):return None,p
        k=raw[p];p+=1
        if k in _SIMPLE:return _SIMPLE[k],p
        if k in (0x11,0x12):
            v,p=_packed(raw,p);n=self.named(*self.a.coded("TypeDefOrRef",v));return (n[1] if n else None),p
        if k in (0x0f,0x10,0x1d,0x45):t,p=self._type(raw,p,depth+1);return (None if t is None else t+{0x0f:"*",0x10:"&",0x1d:"[]",0x45:""}[k]),p
        if k in (0x13,0x1e):n,p=_packed(raw,p);return ("!" if k==0x13 else "!!")+str(n),p
        if k in (0x1f,0x20):_,p=_packed(raw,p);return self._type(raw,p,depth+1)
        if k==0x15:
            t,p=self._type(raw,p,depth+1);n,p=_packed(raw,p);inner=[]
            for _ in range(min(n,100)):x,p=self._type(raw,p,depth+1);inner.append(x)
            return (None if t is None or None in inner else f"{t}<{','.join(inner)}>"),p
        if k==0x14:
            t,p=self._type(raw,p,depth+1);rank,p=_packed(raw,p)
            for _ in range(2):
                n,p=_packed(raw,p)
                for _ in range(min(n,100)):_,p=_packed(raw,p)
            return (None if t is None else f"{t}[{rank}]"),p
        return None,p  # a pointer to a function, or something newer

class World:
    """The libraries that a mod meets in a game. paths: name without .dll → file. The first one with a name counts, as for the loader."""
    def __init__(self,paths):self.paths={k.casefold():v for k,v in paths.items()};self.loaded={};self.unread={}
    def get(self,name):
        k=name.casefold()
        if k not in self.loaded:
            self.loaded[k]=None
            if k in self.paths:
                try:self.loaded[k]=Library(self.paths[k])
                except (ValueError,OSError) as e:self.unread[name]=str(e)[:200]
        return self.loaded[k]
    def find(self,lib,name,depth=0):
        """(library, row) of a type, also when it moved to another library. None: it is not there. False: that cannot be said."""
        l=self.get(lib)
        if l is None:return False
        if name in l.types:return l,l.types[name]
        to=l.moved.get(name.split("/")[0]);return self.find(to,name,depth+1) if to and depth<DEEP else None
    def member(self,l,i,name,depth=0,seen=None):
        """[(library, signature row, is a field)] with this name in a type and what it comes from. None: a part of that is not here, so nothing can be said."""
        seen=set() if seen is None else seen
        if (l.name,i) in seen or depth>DEEP:return []
        seen.add((l.name,i));m=l.members(i).get(name,([],[]));out=[(l,x,False) for x in m[0]]+[(l,x,True) for x in m[1]];unknown=False
        for t,r in l.parents(i):
            n=l.named(t,r);at=None if n is None else (l,l.types.get(n[1])) if n[0] is None else self.find(n[0],n[1])
            up=self.member(*at,name,depth+1,seen) if at and at[1] else None
            if up is None:unknown=unknown or n is None or n[1] not in ("System.Object","System.ValueType") or name in _OBJECT  # what every class has is known, also without the library of .NET
            else:out+=up
        return out if out or not unknown else None

def framework(name):n=name.casefold();return n.startswith(_FRAMEWORK)
def check(mod,world):
    """What a library uses and does not find. mod: a Library. Only what is certain is reported; the rest is counted as open."""
    a=mod.a;missing=[];types={};open_=0;used=0;libraries=[]
    for r in a.references():
        if world.get(r["name"]) is None and not framework(r["name"]):libraries.append({**r,"unread":world.unread.get(r["name"])})
    if a.count.get(1,0)+a.count.get(10,0)>MOST_ROWS:raise ValueError("This library uses more than can be compared")
    for i in range(1,a.count.get(1,0)+1):
        lib,name=mod.scope(i)
        if lib is None:continue
        used+=1;at=world.find(lib,name);types[i]=at
        if at is None and not framework(lib):missing.append({"what":"type","library":lib,"type":name,"member":None})
        elif not at:open_+=1
    for parent,n,sig in a.rows(10):
        t,row=a.coded("MemberRefParent",parent)
        if t==27:
            raw=a.blob(a.row(27,row)[0])
            if raw[:1]!=b"\x15":continue
            t,row=a.coded("TypeDefOrRef",_packed(raw,2)[0])
        if t!=1 or not types.get(row):continue  # its own types, and those that were named above already
        used+=1;l,at=types[row];lib,name=mod.scope(row);member=a.string(n);rows=world.member(l,at,member)
        if rows is None:open_+=1;continue
        count,want=mod.signature(sig);field=count is None;same=[x for x in rows if x[2]==field]
        if framework(lib):continue
        if not same:missing.append({"what":"field" if field else "method","library":lib,"type":name,"member":member});continue
        have=[x[0].signature(x[1]) for x in same]
        if any(h[1]==want or (h[1] is None or want is None) and h[0]==count for h in have):continue
        missing.append({"what":"field_changed" if field else "method_changed","library":lib,"type":name,"member":member,"wants":want,"has":[h[1] for h in have if h[1]][:5]})
    return {"used":used,"open":open_,"libraries":libraries,"missing":missing}
