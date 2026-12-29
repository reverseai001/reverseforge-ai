"""Native libraries of an authorized Android package: what they are, what Android asks of them, and which Java method each exported function belongs to.

Everything is read from the file. Nothing is loaded or run. The code itself is analyzed by the same Ghidra adapter as any other program (take puts one library into the project)."""
import re
import struct
import zipfile
from pathlib import Path
from .android_apk import _DEX,_LIB,MAX_DEX_TOTAL,_members,_open,_read
from .android_binary import Dex,_get,_uleb
from .largefiles import stream_hash

MACHINES={3:"x86",8:"mips",40:"arm",62:"x86_64",183:"arm64",243:"riscv64"}
ABI={"arm64-v8a":"arm64","armeabi-v7a":"arm","armeabi":"arm","x86":"x86","x86_64":"x86_64","riscv64":"riscv64"}
PAGE=16384  # new devices use pages of this size, and only for 64 bits
MAX_SYMBOLS=200000
MAX_NATIVE=20000

def elf(raw):
    """Header, segments and dynamic symbols of one library."""
    if raw[:4]!=b"\x7fELF" or len(raw)<64 or raw[4] not in (1,2) or raw[5] not in (1,2):raise ValueError("Not an ELF library")
    wide=raw[4]==2;order="<" if raw[5]==1 else ">"
    def at(form,p):
        try:
            if p<0:raise struct.error
            return struct.unpack_from(order+form,raw,p)
        except (struct.error,OverflowError):raise ValueError("Damaged ELF library") from None
    machine=at("H",18)[0];heads,size,count=(at("Q",32)[0],*at("HH",54)) if wide else (at("I",28)[0],*at("HH",42))
    if count>200 or size<(56 if wide else 32):raise ValueError("Damaged ELF library")
    load=[];out={"machine":MACHINES.get(machine,hex(machine)),"bits":64 if wide else 32,"executable_stack":False,"read_only_after_load":False};dynamic=None
    for i in range(count):
        p=heads+i*size
        if wide:kind,flags,offset,address,_,inside,memory,align=at("IIQQQQQQ",p)
        else:kind,offset,address,_,inside,memory,flags,align=at("IIIIIIII",p)
        if kind==1:load.append((address,offset,inside,align))
        elif kind==2:dynamic=(offset,inside)
        elif kind==0x6474e551:out["executable_stack"]=bool(flags&1)
        elif kind==0x6474e552:out["read_only_after_load"]=True
    if not load:raise ValueError("This ELF file has no segments")
    aligned=[x[3] for x in load];out["segment_alignment"]=min(aligned)
    # The place in the file and in memory have to agree within a page, or the loader cannot map the segment.
    out["pages_16k"]=all(a>=PAGE and a&(a-1)==0 and (address-offset)%a==0 for address,offset,_,a in load)
    def place(v):return next((o+v-a for a,o,n,_ in load if a<=v<a+n),None)
    tags={};needed=[]
    if dynamic:
        step=16 if wide else 8
        for p in range(dynamic[0],dynamic[0]+min(dynamic[1],step*4096),step):
            tag,v=at("qQ" if wide else "iI",p)
            if tag==0:break
            if tag==1:needed.append(v)
            else:tags.setdefault(tag,v)
    names=place(tags[5]) if 5 in tags else None;symbols=place(tags[6]) if 6 in tags else None
    def text(i):
        if names is None:return ""
        e=raw.find(b"\0",names+i,names+i+4096);return raw[names+i:e].decode("utf-8","replace") if e>=0 else ""
    out.update(name=text(tags[14])[:300] if 14 in tags else None,needs=[text(i)[:300] for i in needed[:200]],binds_at_start=bool(24 in tags or tags.get(30,0)&8 or tags.get(0x6ffffffb,0)&1));n=0
    if symbols is not None:
        if 4 in tags and (h:=place(tags[4])) is not None:n=at("II",h)[1]
        elif 0x6ffffef5 in tags and (h:=place(tags[0x6ffffef5])) is not None:
            # The GNU table tells the number of symbols only at the end of its last chain.
            buckets,first,bloom,_=at("IIII",h);b=h+16+bloom*(8 if wide else 4)
            if buckets>MAX_SYMBOLS:raise ValueError("Symbol cap")
            last=max(at(f"{buckets}I",b),default=0);n=first
            if last>=first:
                c=b+4*buckets
                while not at("I",c+4*(last-first))[0]&1:
                    last+=1
                    if last>MAX_SYMBOLS:raise ValueError("Symbol cap")
                n=last+1
        if n>MAX_SYMBOLS:raise ValueError("Symbol cap")
    functions={}
    for i in range(1,n):
        if wide:name,info,_,section,value,_=at("IBBHQQ",symbols+24*i)
        else:name,value,_,info,_,section=at("IIIBBH",symbols+16*i)
        if section and info&15 in (2,10) and info>>4 in (1,2):functions[text(name)[:1000]]=value&~1 if machine==40 else value
    out["exports"]=functions;return out

def _mangled(text):return "".join(c if c.isascii() and c.isalnum() else "_" if c=="/" else {"_":"_1",";":"_2","[":"_3"}.get(c) or "".join(f"_0{u:04x}" for u in struct.unpack(f">{len(c.encode('utf-16-be','surrogatepass'))//2}H",c.encode("utf-16-be","surrogatepass"))) for c in text)
def symbol(kind,method,arguments=None):
    """The name that Java looks for: Java_com_example_App_name, or with the arguments when one name is there several times."""
    return f"Java_{_mangled(kind.replace('.','/'))}_{_mangled(method)}"+("" if arguments is None else "__"+_mangled(arguments))

def natives(dex):
    """(class, method, descriptors of its arguments) of every method that a DEX file declares as native."""
    protos,proto_at=_get("2I",dex.raw,72);seen=0
    for name,_,data in dex.class_rows():
        if not data:continue
        p=data;counts=[]
        for _ in range(4):n,p=_uleb(dex.raw,p);counts.append(n)
        seen+=sum(counts)
        if seen>2_000_000:raise ValueError("DEX member cap")
        for _ in range(counts[0]+counts[1]):_,p=_uleb(dex.raw,p);_,p=_uleb(dex.raw,p)
        for n in counts[2:]:
            index=0
            for _ in range(n):
                step,p=_uleb(dex.raw,p);flags,p=_uleb(dex.raw,p);_,p=_uleb(dex.raw,p);index+=step
                if not flags&0x100:continue
                if index>=dex.methods:raise ValueError("DEX method outside table")
                _,proto,called=_get("HHI",dex.raw,dex.method_at+8*index)
                if proto>=protos:raise ValueError("DEX prototype outside table")
                _,_,args=_get("3I",dex.raw,proto_at+12*proto);many=_get("I",dex.raw,args)[0] if args else 0
                if many>255:raise ValueError("Invalid DEX prototype")
                yield name,dex.string(called),"".join(dex.type(t) for t in (_get(f"{many}H",dex.raw,args+4) if many else ()))

def libraries(path,*,authorized,limit=200):
    """Every native library of a package, and the Java methods that wait for native code."""
    if type(limit) is not int or not 1<=limit<=5000:raise ValueError("Use a limit from 1 to 5000")
    from .android_set import sources
    rows=[];wanted=[];skipped=[]
    with sources(path,authorized) as (_,parts,_):
        path=Path(path);before=stream_hash(path)
        for name,p,_ in parts:_gather(p,name,rows,wanted,skipped)
    if stream_hash(path)!=before:raise ValueError("Package changed while reading")
    times={}
    for c,m,_ in wanted:times[c,m]=times.get((c,m),0)+1
    links=[];open_=0;abis=sorted({r["abi"] for r in rows})
    for c,m,args in wanted:
        long=symbol(c,m,args);short=symbol(c,m);where={}
        for r in rows:
            for s in (short,long):
                if s in r.get("_",{}) and (s==long or times[c,m]==1):where[r["path"]]={"function":s,"address":hex(r["_"][s])}
        open_+=not where;links.append({"class":c,"method":m,"arguments":args,"in":where,**({"missing_for":gone} if where and (gone:=[a for a in abis if a not in {p.rsplit("lib/",1)[1].split("/")[0] for p in where}]) else {})})
    used={x["function"] for l in links for x in l["in"].values()};late=any(r.get("registers_at_load") for r in rows);doubts=[]
    for r in rows:
        names=r.pop("_",{});r["java_functions_without_method"]=sum(s.startswith("Java_") and s not in used for s in names)
        if r["status"]=="read" and r["bits"]==64:
            # A library that is stored without compression is mapped from the package itself.
            r["ready_for_16k"]=r["pages_16k"] and (not r["stored"] or r["place_in_package"]%PAGE==0)
            if not r["ready_for_16k"]:doubts.append(f"{r['path']} does not load on devices with 16 KB pages: "+(f"its segments are aligned to {r['segment_alignment']}" if not r["pages_16k"] else "it is stored in the package at a place that is no multiple of 16384"))
        if r.get("executable_stack"):doubts.append(f"{r['path']} asks for a stack that can be executed")
        if r.get("wrong_folder"):doubts.append(f"{r['path']} is for {r['machine']}, which is not what its folder says")
    if open_:doubts.append(f"{open_} native methods have no function of that name in the package"+("; a library here has JNI_OnLoad and may register them itself" if late else ""))
    links.sort(key=lambda l:(not l["in"],l["class"],l["method"]))
    return {"schema_version":1,"kind":"apk-native","classification":"observed","input":before,"status":"partial" if skipped or any(r["status"]!="read" for r in rows) else "read","abis":abis,"libraries":rows,"native_methods":len(wanted),"linked":len(wanted)-open_,"methods":links[:limit],"unreadable":skipped,"findings":doubts[:200],
            "scope":"Read from the files. A name that fits is how Java looks a function up; a library can also register its functions while it loads, and then no name tells which one belongs to which method."}

def _gather(path,part,rows,wanted,skipped):
    """The libraries and native methods of one APK. part: its name inside a set, which then stands before the names of its files."""
    path,_,z=_open(path,True);inside=part+"!" if part else ""
    with z:
        files,_=_members(z);dex=sorted(n for n in files if _DEX.fullmatch(n))
        if len(dex)>500 or sum(files[n].file_size for n in dex)>MAX_DEX_TOTAL:raise ValueError("DEX size cap")
        for n in dex:
            try:
                for x in natives(Dex(_read(z,files[n]))):
                    wanted.append(x)
                    if len(wanted)>MAX_NATIVE:raise ValueError("Native method cap")
            except ValueError as why:skipped.append({"file":inside+n,"reason":str(why)})
        for n in sorted(files):
            if not (m:=_LIB.fullmatch(n)):continue
            i=files[n];row={"path":inside+n,"abi":m[1],"bytes":i.file_size,"stored":i.compress_type==zipfile.ZIP_STORED}
            try:e=elf(_read(z,i))
            except ValueError as why:rows.append({**row,"status":"unreadable","reason":str(why)});continue
            if row["stored"]:
                with path.open("rb") as f:f.seek(i.header_offset+26);a,b=struct.unpack("<HH",f.read(4))
                row["place_in_package"]=i.header_offset+30+a+b
            exports=e.pop("exports");java={s for s in exports if s.startswith("Java_")};rows.append({**row,"status":"read",**e,"exports":len(exports),"java_functions":len(java),"registers_at_load":"JNI_OnLoad" in exports,"_":exports,**({"wrong_folder":True} if ABI.get(m[1],e["machine"])!=e["machine"] else {})})

def take(root,file,library,*,authorized):
    """Put one library of an APK of the project into the project as a file of its own, ready for Ghidra."""
    from . import artifacts,stores
    from .artifacts import _inside,_load
    if not authorized:raise ValueError("Explicit authorization required")
    r=next((x for x in _load(root)["items"] if x["id"]==file),None)
    if r is None:raise ValueError("Unknown file of this project")
    if not isinstance(library,str) or not (m:=_LIB.fullmatch(library)):raise ValueError("Name a library as it is in the package, such as lib/arm64-v8a/libapp.so")
    path=_inside(root,r["path"])[1];_,_,z=_open(path,True)
    with z:
        files,_=_members(z)
        if library not in files:raise ValueError("This package has no such library")
        raw=_read(z,files[library])
    elf(raw);stem=re.sub(r"[^A-Za-z0-9._-]+","_",path.stem).strip("._")[:60] or "app";name=re.sub(r"[^A-Za-z0-9._-]+","_",m[2]).strip("._")[:80] or "lib.so";place=f"inputs/{stem}-native/{m[1]}/{name}";p=_inside(root,place)[1]
    if p.exists():
        if p.read_bytes()!=raw:raise ValueError("Another file has this place already: "+place)
    else:stores._make(root,p.parent);p.write_bytes(raw)
    a=artifacts.add(root,place,authorized=True,origin=f"{library} inside {path.name[:200]}",sensitivity=r["sensitivity"]);return {"status":"added","id":a["id"],"path":place,"abi":m[1],"bytes":len(raw),"next":"decompile"}
