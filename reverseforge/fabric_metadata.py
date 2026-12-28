"""Turn declared Fabric mod metadata into the exact-version catalog used by mod_stack.

Reads fabric.mod.json from authorized local JARs without extracting or loading them.
Range semantics follow the public fabric-loader VersionPredicateParser and
SemanticVersionImpl; this is an independent implementation, not the loader itself.
"""
import json
import re
import struct
import zipfile
from pathlib import Path
from .evidence import is_link,digest_bytes
from .largefiles import stream_hash
from .mod_stack import _token

MAX_METADATA=256*1024
MAX_ENTRIES=20000
MAX_JAR=512*1024*1024
_PRE=re.compile(r"(?:[-0-9A-Za-z]+(?:\.[-0-9A-Za-z]+)*)?")
_NUM=re.compile(r"0|[1-9][0-9]*")
_OPS=(">=","<=",">","<","=","~","^")

class Version:
    """Fabric version: semantic when it parses, otherwise compared as plain text."""
    def __init__(self,text,wildcard=False):
        if not isinstance(text,str) or not text or len(text)>128:raise ValueError("Invalid version text")
        self.text=text;self.parts=None;self.pre=None;self.wild=False
        body,_,build=text.partition("+")
        core,dash,pre=body.partition("-")
        tokens=core.split(".")
        if dash and not _PRE.fullmatch(pre):return
        wild=wildcard and tokens[-1] in ("x","X","*")
        numbers=tokens[:-1] if wild else tokens
        if wild and (dash or not numbers):return
        if not all(re.fullmatch(r"[0-9]{1,10}",n) and int(n)<2**31 for n in numbers):return
        self.parts=[int(n) for n in numbers];self.pre=pre if dash else None;self.wild=wild
        self.text=".".join(map(str,self.parts))+("-"+pre if dash else "")+("+"+build if "+" in text else "")

    def part(self,i):return self.parts[i] if i<len(self.parts) else 0

def _semver(parts,pre=None):
    v=Version("0");v.parts=list(parts);v.pre=pre;v.text=""
    return v

def compare(a,b):
    """Order two semantic versions. Build metadata is ignored, as Fabric does."""
    for i in range(max(len(a.parts),len(b.parts))):
        if a.part(i)!=b.part(i):return -1 if a.part(i)<b.part(i) else 1
    if a.pre is None or b.pre is None:
        return 0 if a.pre is b.pre else (-1 if a.pre is not None else 1)
    left=[x for x in a.pre.split(".") if x];right=[x for x in b.pre.split(".") if x]
    for x,y in zip(left,right):
        nx=bool(_NUM.fullmatch(x));ny=bool(_NUM.fullmatch(y))
        if nx!=ny:return -1 if nx else 1
        kx=(len(x),x) if nx else (0,x);ky=(len(y),y) if ny else (0,y)
        if kx!=ky:return -1 if kx<ky else 1
    return (len(left)>len(right))-(len(left)<len(right))

def _term(version,op,bound):
    if version.parts is None or bound.parts is None:
        return op not in (">","<") and version.text==bound.text
    c=compare(version,bound)
    if op==">=":return c>=0
    if op=="<=":return c<=0
    if op==">":return c>0
    if op=="<":return c<0
    if op=="=":return c==0
    return c>=0 and version.part(0)==bound.part(0) and (op=="^" or version.part(1)==bound.part(1))

def parse_range(text):
    """One range string: space-separated terms that must all hold."""
    if not isinstance(text,str) or len(text)>512:raise ValueError("Invalid version range")
    terms=[]
    for raw in text.split(" "):
        raw=raw.strip()
        if not raw or raw=="*":continue
        op=next((o for o in _OPS if raw.startswith(o)),None)
        bound=Version(raw[len(op):] if op else raw,wildcard=True);op=op or "="
        if bound.parts is None:
            if op in (">","<"):raise ValueError("Exclusive range needs a semantic version")
            op="="
        elif bound.wild:
            if op!="=":raise ValueError("Wildcard range cannot use an operator")
            low=bound.parts
            terms.append((">=",_semver(low,"")))
            op="<";bound=_semver(low[:-1]+[low[-1]+1],"")
        terms.append((op,bound))
    return terms

def _ranges(value):
    rows=[value] if isinstance(value,str) else value
    if not isinstance(rows,list) or not 1<=len(rows)<=32:raise ValueError("Expected one or more version ranges")
    return [parse_range(x) for x in rows]

def matches(version,ranges):
    """Any range may hold; every term inside that range must."""
    v=version if isinstance(version,Version) else Version(version)
    return any(all(_term(v,op,b) for op,b in terms) for terms in ranges)

def _unique(pairs):
    out={}
    for k,v in pairs:
        if k in out:raise ValueError("Duplicate metadata key")
        out[k]=v
    return out

def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-z][a-z0-9_-]{1,63}",value):
        raise ValueError("Invalid Fabric mod identifier")
    return value

def _relations(doc,key):
    rows=doc.get(key,{})
    if not isinstance(rows,dict) or len(rows)>64:raise ValueError("Invalid "+key)
    return {_id(k):_ranges(v) for k,v in rows.items()}

def _metadata(raw):
    doc=json.loads(raw.decode("utf-8"),object_pairs_hook=_unique)
    if not isinstance(doc,dict) or type(doc.get("schemaVersion")) is not int or doc["schemaVersion"]!=1:
        raise ValueError("Only fabric.mod.json schemaVersion 1 is supported")
    env=doc.get("environment","*")
    if not isinstance(env,str) or env.lower() not in ("","*","client","server"):raise ValueError("Invalid environment")
    provides=doc.get("provides",[]);jars=doc.get("jars",[])
    if not isinstance(provides,list) or len(provides)>64 or not isinstance(jars,list) or len(jars)>256:raise ValueError("Invalid provides/jars")
    return {"id":_id(doc.get("id")),"version":_token(doc.get("version")),"environment":env.lower() or "*",
            "provides":[_id(x) for x in provides],"bundled_jars":len(jars),
            "depends":_relations(doc,"depends"),"breaks":_relations(doc,"breaks"),
            "advisory":sorted(k for k in ("recommends","suggests","conflicts") if doc.get(k))}

def check_container(path,suffixes=(".jar",)):
    """Bound an ordinary ZIP container before zipfile allocates member objects."""
    path=Path(path)
    if is_link(path) or not path.is_file() or path.suffix.casefold() not in suffixes:raise ValueError("Expected regular local JAR")
    size=path.stat().st_size
    if not 0<size<=MAX_JAR:raise ValueError("JAR exceeds size cap")
    with path.open("rb") as f:
        f.seek(max(0,size-65557));tail=f.read(65557)
    check_directory(tail,size)
    return size

def check_directory(tail,size):
    pos=tail.rfind(b"PK\x05\x06")
    if pos<0 or len(tail)-pos<22:raise ValueError("Missing ZIP end record")
    _,disk,cd_disk,entries,total,cd_bytes,cd_offset,comment=struct.unpack_from("<4s4H2LH",tail,pos)
    if disk or cd_disk or entries!=total or total>MAX_ENTRIES or cd_bytes>8*1024*1024 or cd_offset+cd_bytes>size or len(tail)-pos!=22+comment:
        raise ValueError("Unsupported ZIP64/multi-disk or central directory cap")

def member(z,name,limit=MAX_METADATA):
    rows=[e for e in z.infolist() if e.filename==name]
    if len(rows)!=1:raise ValueError("Expected exactly one "+name)
    if rows[0].flag_bits&1 or rows[0].file_size>limit:raise ValueError("Encrypted or oversized metadata")
    with z.open(rows[0]) as f:raw=f.read(limit+1)
    if len(raw)>limit:raise ValueError("Oversized metadata")
    return raw

def read_jar(path):
    path=Path(path);size=check_container(path);before=stream_hash(path)
    if before["size"]!=size:raise ValueError("JAR changed while reading")
    with zipfile.ZipFile(path) as z:
        if len(z.infolist())>MAX_ENTRIES:raise ValueError("JAR entry cap")
        raw=member(z,"fabric.mod.json")
    if stream_hash(path)!=before:raise ValueError("JAR changed while reading")
    return {**_metadata(raw),"file":before,"metadata_sha256":digest_bytes(raw)}

def catalog(intake_path,jar_root,*,authorized):
    """v1.8 entry point, now served by the shared loader catalog."""
    from .mod_loaders import catalog as build
    return build(intake_path,jar_root,loader="fabric",authorized=authorized)
