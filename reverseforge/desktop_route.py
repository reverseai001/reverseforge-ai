"""Which existing adapter fits a desktop program, from its headers and a few fixed markers. Nothing is executed or unpacked."""
import json
import re
import shutil
import struct
from pathlib import Path
from .identify import identify
from .evidence import is_link,read_bounded

MAX_SCAN=512*1024*1024
# (marker, clue, how sure). A marker is text in a file: anyone can put it there, and a stripped build can lack it.
MARKERS=((b"\xff Go buildinf:","go","likely"),(b"/rustc/","rust","likely"),(b"UPX!","upx","likely"),(b"MEI\x0c\x0b\x0a\x0b\x0e","pyinstaller","likely"),(b"Inno Setup Setup Data","inno-setup","likely"),(b"NullsoftInst","nsis","likely"),(b"Electron/","electron","possible"))
# The .NET host ends its bundle header offset with this fixed signature. An offset of zero means a plain host without a bundle.
BUNDLE=bytes.fromhex("8b1202b96a612038727b930214d7a03213f5b9e6efae3318ee3b2dce24b36aae")

def _elf(f,size):
    f.seek(0);h=f.read(64)
    if len(h)<52:return {}
    wide=h[4]==2;e="<" if h[5]==1 else ">"
    if wide and len(h)<64:return {}
    off,=struct.unpack_from(e+("Q" if wide else "I"),h,40 if wide else 32);each,count,names=struct.unpack_from(e+"HHH",h,58 if wide else 46);need=64 if wide else 40
    if not off or each!=need or not 0<count<=4096 or names>=count or off+each*count>size:return {"sections":None}
    f.seek(off);raw=f.read(each*count);row=lambda i:struct.unpack_from(e+("IIQQQQ" if wide else "IIIIII"),raw,i*each)
    _,_,_,_,at,length=row(names)
    if at+length>size or length>1<<20:return {"sections":None}
    f.seek(at);table=f.read(length);found=[]
    for i in range(count):
        n=row(i)[0];found.append(table[n:table.find(b"\0",n)].decode("ascii","replace")[:64] if n<len(table) else "")
    return {"sections":found}

def _pe(f,size):
    f.seek(60);off,=struct.unpack("<I",f.read(4))
    if off+24>size:return {}
    f.seek(off);h=f.read(24)
    if h[:4]!=b"PE\0\0":return {}
    count,_,symbols,_,length,_=struct.unpack_from("<HIIIHH",h,6);opt=f.read(length);raw=f.read(40*min(count,96));sections=[]
    if len(opt)<2:return {}
    for i in range(len(raw)//40):
        name=raw[i*40:i*40+8].rstrip(b"\0").decode("ascii","replace");vs,va,rs,ra=struct.unpack_from("<IIII",raw,i*40+8);sections.append((name,va,max(vs,rs),ra,rs))
    def at(rva):return next((ra+rva-va for _,va,vs,ra,rs in sections if va<=rva<va+rs),None)
    base=96 if opt[:2]==b"\x0b\x01" else 112
    def directory(i):return struct.unpack_from("<II",opt,base+8*i) if len(opt)>=base+8*i+8 and struct.unpack_from("<I",opt,base-4)[0]>i else (0,0)
    def read(rva,n):
        p=at(rva)
        if p is None or p>=size:return b""
        f.seek(p);return f.read(n)
    dlls=[];rva,_=directory(1)
    for i in range(256 if rva else 0):
        d=read(rva+20*i,20)
        if len(d)<20 or not any(d):break
        name=read(struct.unpack_from("<I",d,12)[0],128).split(b"\0")[0].decode("ascii","replace")
        if name:dlls.append(name)
    pdb=None;rva,length=directory(6)
    for i in range(min(length//28,32) if rva else 0):
        d=read(rva+28*i,28)
        if len(d)==28 and struct.unpack_from("<I",d,12)[0]==2:
            n,_,where=struct.unpack_from("<III",d,16)
            if where<size:
                f.seek(where);cv=f.read(min(n,1024))
                # The stored path can hold a user name, so keep the file name only.
                if cv[:4]==b"RSDS":pdb=re.split(r"[\\/]",cv[24:].split(b"\0")[0].decode("utf-8","replace"))[-1][:120] or None
    return {"sections":[s[0] for s in sections],"imports":dlls,"pdb":pdb,"coff_symbols":bool(symbols)}

def _scan(f,size):
    """Fixed markers anywhere in the file, in bounded memory."""
    found=set();bundle=False;keep=64;f.seek(0);tail=b"";done=0
    while done<min(size,MAX_SCAN):
        part=f.read(1<<20)
        if not part:break
        done+=len(part);data=tail+part
        for mark,clue,_ in MARKERS:
            if clue not in found and mark in data:found.add(clue)
        i=data.find(BUNDLE)
        if i>=8 and struct.unpack_from("<q",data,i-8)[0]>0:bundle=True
        tail=data[-keep:]
    return found,bundle,done<size

def asar(path):
    """Names and sizes from the header of an Electron archive. File contents are not read."""
    path=Path(path);size=path.stat().st_size
    with path.open("rb") as f:
        head=f.read(16)
        if len(head)<16:raise ValueError("Not an ASAR archive")
        four,outer,inner,length=struct.unpack("<IIII",head)
        if four!=4 or not 0<length<=inner<=outer<=size-8 or length>32*1024*1024:raise ValueError("Not an ASAR archive")
        try:tree=json.loads(f.read(length).decode("utf-8"))
        except (ValueError,RecursionError):raise ValueError("Malformed ASAR header") from None
    rows=[];stack=[("",tree)];total=0
    while stack:
        prefix,node=stack.pop();files=node.get("files") if isinstance(node,dict) else None
        if not isinstance(files,dict):raise ValueError("Malformed ASAR header")
        for name,x in files.items():
            if not isinstance(x,dict) or not name or "/" in name or "\\" in name or name in (".",".."):raise ValueError("Malformed ASAR header")
            total+=1
            if total>200000 or len(prefix)>2000:raise ValueError("ASAR file count cap")
            if "files" in x:stack.append((prefix+name+"/",x))
            else:rows.append({"path":(prefix+name)[:500],"size":x.get("size") if type(x.get("size")) is int else None,"outside_archive":bool(x.get("unpacked"))})
    return sorted(rows,key=lambda r:r["path"])

def route(path,*,authorized,ghidra_home=None):
    """Clues with their basis, then ordered steps with the adapter, whether its tool is here, and what it cannot do."""
    if not authorized:raise ValueError("Explicit authorization required")
    path=Path(path)
    if is_link(path) or not path.is_file():raise ValueError("Expected a regular file, not a link")
    size=path.stat().st_size;what=identify(path);clues=[];steps=[];limits=[]
    def clue(name,sure,basis):clues.append({"clue":name,"confidence":sure,"basis":basis})
    def step(adapter,command,tool,why):steps.append({"adapter":adapter,"command":command,"tool":tool,"tool_found":None if tool is None else bool(ghidra_home and (Path(ghidra_home)/"support/analyzeHeadless").is_file()) if tool=="ghidra" else bool(shutil.which(tool)),"why":why})
    if path.suffix.lower()==".asar":
        rows=asar(path);clue("electron","certain","ASAR header")
        return {"schema_version":1,"kind":"desktop-route","status":"partly_supported","input":what,"clues":clues,"symbols":None,"steps":[],"asar":{"files":len(rows),"listed":rows[:200]},"limits":["The archive is listed, not unpacked. There is no adapter for its JavaScript yet."]}
    info={};fmt=what["format"]
    with path.open("rb") as f:
        try:info=_elf(f,size) if fmt=="ELF" else _pe(f,size) if fmt=="PE" else {}
        except struct.error:info={}
        if info.get("sections") is None and fmt in ("ELF","PE"):limits.append("The section table is missing or damaged, so format clues are incomplete.")
        markers,bundle,cut=_scan(f,size) if fmt in ("ELF","PE") else (set(),False,False)
    if cut:limits.append("Only the first 512 MiB were searched for markers.")
    sections=set(info.get("sections") or ());imports=[d.lower() for d in info.get("imports",[])]
    for mark,name,sure in MARKERS:
        if name in markers and (name!="upx" or any(s.startswith("UPX") for s in sections) or fmt=="ELF"):clue(name,sure,"marker text in the file")
    if ".go.buildinfo" in sections and "go" not in markers:clue("go","likely","section name")
    if any(re.match(r"(lib)?qt[56]",d) for d in imports) or ".qtmetadata" in sections or ".qtmimed" in sections:clue("qt","likely","imports or section names")
    if any((path.parent/"resources"/n).exists() for n in ("app.asar","app")) and "electron" not in {c["clue"] for c in clues}:clue("electron","likely","resources folder next to the program")
    if bundle:clue("dotnet-bundle","certain","bundle signature with an offset")
    if what.get("managed"):clue("dotnet","certain","CLR header")
    names={c["clue"] for c in clues}
    symbols=None
    if fmt=="ELF":symbols={"function_names":".symtab" in sections,"debug_info":any(s.startswith((".debug_info",".zdebug_info")) for s in sections),"pdb":None}
    elif fmt=="PE":
        beside=bool(info.get("pdb")) and (path.parent/info["pdb"]).is_file();symbols={"function_names":info.get("coff_symbols",False) or beside,"debug_info":".debug_info" in sections or beside,"pdb":info.get("pdb"),"pdb_beside_program":beside}
        if beside:limits.append("Ghidra reads the PDB next to the program. Move the program to its own folder to study it without symbols.")
    if "upx" in names:limits.append("The program looks packed. Its real code is not visible to static tools, and ReverseForge does not unpack it.")
    if names&{"inno-setup","nsis"}:limits.append("This looks like an installer. Analyze the installed program instead; ReverseForge does not unpack or run installers.")
    if "pyinstaller" in names:limits.append("The Python code of a PyInstaller program is stored apart from the native loader, and there is no adapter for it.")
    if "electron" in names:limits.append("The logic is usually JavaScript in resources/app.asar. Run desktop-route on that file to list it.")
    if "dotnet-bundle" in names:limits.append("The managed code is inside a single-file bundle, and there is no adapter to extract it.")
    if names&{"go","rust"}:limits.append("Go and Rust programs contain their runtime, and Ghidra reads their strings and calls poorly. Expect many library functions.")
    if "qt" in names:limits.append("Qt connects many functions by name at run time. Those links are missing from the call graph.")
    if what.get("managed"):step("ILSpy",f"tool-inspect {path.name} --tool ilspycmd --out REPORT --authorized","ilspycmd","Managed .NET code decompiles to C# with real names")
    elif fmt in ("ELF","PE"):
        step("Ghidra",f"decompile {path.name} --ghidra-home GHIDRA --max-functions 2000 --out PROJECT/runs/NAME --authorized","ghidra","Native code")
        step("Knowledge index","knowledge-import PROJECT PROJECT/runs/NAME --authorized",None,"Search first, then read small packs")
        if symbols["debug_info"]:step("Type layouts",f"type-list {path.name} --authorized",None,"The file has debug information, so structures can be read instead of guessed")
    elif fmt in ("APK","DEX"):step("Android","apk-intake",None,"This is an Android package; see docs/ANDROID.md")
    elif fmt in ("JAR","WebAssembly"):
        tool={"JAR":"javap","WebAssembly":"wasm-objdump"}[fmt];step(tool,f"tool-inspect {path.name} --tool {tool} --out REPORT --authorized",tool,"Existing static adapter")
    blocked=names&{"upx","inno-setup","nsis"};status="unsupported" if not steps else "not_useful_as_is" if blocked else "partly_supported" if names&{"electron","pyinstaller","dotnet-bundle"} else "supported"
    if not steps:limits.append("No adapter fits this format.")
    return {"schema_version":1,"kind":"desktop-route","status":status,"input":what,"clues":clues,"symbols":symbols,"steps":steps,"limits":limits}
