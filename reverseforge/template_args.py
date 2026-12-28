"""Template arguments of one C++ class instance, from debug entries or, when those are missing, from the instance name."""
import re
from .dwarf_reader import Entry

KINDS={"template_type":"type","template_value":"value","template_template":"template","template_pack":"pack"}
_NUMBER=re.compile(r"(-?[0-9]{1,20})([uUlL]{0,3})")
_ENUM=re.compile(r"\(([A-Za-z_][A-Za-z0-9_:]*)\)(-?[0-9]{1,20})")
_CLASS=re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:<.*>)?")
_SUFFIX={"":"int","u":"unsigned int","l":"long","ul":"unsigned long","ll":"long long","ull":"unsigned long long"}
_BYTES={"bool":1,"char":1,"signed char":1,"unsigned char":1,"short":2,"unsigned short":2,"int":4,"unsigned int":4,"long long":8,"unsigned long long":8,"float":4,"double":8}

def cut(text,mark):
    """Split at `mark` outside template brackets, parentheses and MSVC's `quoted' names."""
    out=[];level=0;start=i=0
    while i<len(text):
        c=text[i]
        if c=="`" and "'" in text[i:]:i=text.index("'",i)+1;continue
        if c in "<(":level+=1
        elif c in ">)":level-=1
        elif not level and text.startswith(mark,i):out.append(text[start:i]);i+=len(mark);start=i;continue
        i+=1
    return out+[text[start:]]

def bare(name):return name.split("<",1)[0].rstrip() if isinstance(name,str) else name

def is_instance(e):return "<" in (e.name or "") or any(c.tag in KINDS for c in e.children)

class Row:
    """One template parameter with the argument this instance gives it."""
    __slots__=("kind","name","type","value","items","guessed")
    def __init__(self,kind,name=None,type_=None,value=None,items=(),guessed=False):self.kind=kind;self.name=name;self.type=type_;self.value=value;self.items=list(items);self.guessed=guessed

def integer(types,e,value):
    """Constant with the sign of its type. Compilers store small negative numbers as unsigned bytes too."""
    if type(value) is bool:value=int(value)
    if type(value) is not int:return None
    x=types.strip(e);size=types.size(x)
    signed=False
    if x is not None and x.tag=="enum":
        under=types.strip(types.d.ref(x));signed=under is not None and under.get("encoding") in (5,6,0x0d) or under is None and value<0
    elif x is not None and x.tag=="base":signed=x.get("encoding") in (5,6,0x0d)
    if size not in (1,2,4,8):return value
    value&=(1<<8*size)-1
    return value-(1<<8*size) if signed and value>>(8*size-1) else value

def _row(types,c):
    kind=KINDS[c.tag]
    if kind=="pack":return Row(kind,c.name,items=[_row(types,x) for x in c.children if x.tag in KINDS])
    t=types.d.ref(c);return Row(kind,c.name,t,integer(types,t,c.get("const_value")) if kind=="value" else c.get("template_name"))

class Names:
    """Turns type names inside an instance name back into entries of the same file."""
    def __init__(self,types):
        self.t=types;self.table={};self.made=0
        for e in types.d.entries.values():
            if e.tag in ("enum","base","class","structure","union","typedef"):
                n=e.name if e.tag=="base" else types.scope(e)
                if n:self.table.setdefault(self.key(n),e)
    @staticmethod
    def key(n):return re.sub(r"\s*([<>,*&()])\s*",r"\1",n)
    def make(self,tag,**attrs):
        where=("name",self.made);self.made+=1;e=Entry(where,tag,attrs,None,{"version":5,"space":None});self.t.d.entries[where]=e;return e
    def named_only(self,text):
        """Class that the file mentions only inside other names. Its name is enough for a template argument."""
        path=cut(text,"::")
        if len(path)>16 or not all(_CLASS.fullmatch(p) for p in path) or any("<" in p for p in path[:-1]):return None,False
        parent=None
        for i in range(1,len(path)):
            known=self.table.get(self.key("::".join(path[:i])))
            if known is not None:return None,False
            parent=Entry(("name",self.key("::".join(path[:i]))),"namespace",{"name":path[i-1]},parent,{"version":5,"space":None})
        e=self.make("structure",name=path[-1],declaration=True);e.parent=parent;self.table[self.key(text)]=e;return e,True
    def type(self,text,depth=0):
        """(entry, known). A None entry that is known means void."""
        text=text.strip()
        if depth>16 or not text:return None,False
        for mark,tag in (("&&","rvalue_reference"),("&","reference"),("*","pointer")):
            if text.endswith(mark):
                e,ok=self.type(text[:-len(mark)],depth+1);return (self.make(tag,**({"type":("ref",e.offset)} if e is not None else {})),True) if ok else (None,False)
        for q in ("const","volatile"):
            inner=text[len(q)+1:] if text.startswith(q+" ") and not text.endswith("*") else text[:-len(q)] if re.search(r"[\s*&]"+q+"$",text) else None
            if inner is not None:
                e,ok=self.type(inner,depth+1);return (self.make(q,**({"type":("ref",e.offset)} if e is not None else {})),True) if ok else (None,False)
        for word in ("class ","struct ","union ","enum "):
            if text.startswith(word):text=text[len(word):]
        text={"__int64":"long long","unsigned __int64":"unsigned long long"}.get(text,text)
        if text=="void":return None,True
        found=self.table.get(self.key(text))
        if found is None:
            from .type_header import _BASE
            name=_BASE.get(text)
            if name is None:return self.named_only(text)
            size=_BYTES.get(name) or (self.t.pointer if name in ("long","unsigned long") and self.t.d.format=="ELF" else 4 if name in ("long","unsigned long") else None)
            found=self.make("base",name=name,encoding=2 if name=="bool" else 4 if name in ("float","double","long double") else 7 if name.startswith("unsigned") else 5,**({"byte_size":size} if size else {}));self.table[self.key(text)]=found
        return found,True
    def row(self,text):
        text=text.strip();m=_NUMBER.fullmatch(text)
        if m:
            suffix="".join(sorted(m[2].lower(),reverse=True))
            if suffix in _SUFFIX:return Row("value",None,self.type(_SUFFIX[suffix])[0],int(m[1]),guessed=True)
        if text in ("true","false"):return Row("value",None,self.type("bool")[0],int(text=="true"),guessed=True)
        m=re.fullmatch(r"'([A-Za-z0-9_])'",text)
        if m:return Row("value",None,self.type("char")[0],ord(m[1]),guessed=True)
        m=_ENUM.fullmatch(text)
        if m:
            e,ok=self.type(m[1])
            if ok and e is not None:return Row("value",None,e,integer(self.t,e,int(m[2])),guessed=True)
        e,ok=self.type(text);return Row("type",None,e,guessed=True) if ok else None

def arguments(types,e):
    """Rows for one instance, or None when an argument is not understood. GCC leaves defaulted arguments out of the entries but not out of the name."""
    e=types.complete(e);rows=[_row(types,c) for c in e.children if c.tag in KINDS];text=types._named(e).name or ""
    if not text.endswith(">") or "<" not in text:return rows or None
    inner=text[text.index("<")+1:-1].strip();words=cut(inner,",") if inner else []
    if rows and (any(r.kind=="pack" for r in rows) or len(words)<=len(rows)):return rows
    if not hasattr(types,"names"):types.names=Names(types)
    rows+=[types.names.row(x) for x in words[len(rows):]]
    return None if None in rows else rows
