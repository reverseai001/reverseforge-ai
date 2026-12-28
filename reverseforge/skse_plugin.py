"""Read the version data an SKSE64 plugin declares, straight from the PE file. The DLL is never loaded."""
import re
import struct
from pathlib import Path
from .evidence import is_link,read_bounded
from .largefiles import stream_hash

MAX_DLL=128*1024*1024
STORES={"steam":0,"gog":1,"epic":2}
_DATA=struct.Struct("<II256s256s252sII16II")  # SKSEPluginVersionData, dataVersion 1
_LIBRARY,_SIGNATURES,_POST629=1,2,4
_NO_STRUCTS,_LIBRARY_V5=1,2
# SKSE treats timestamps in this window as real build times that predate the 1.7.99 Address Library.
_OLD_BUILD=(520128000,1748217600)

def pack(text,sub=0):
    m=re.fullmatch(r"([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,4})",text) if isinstance(text,str) else None
    if not m:raise ValueError("Use a version such as 1.6.1170")
    a,b,c=map(int,m.groups())
    if a>255 or b>255 or c>4095:raise ValueError("Version part out of range")
    return a<<24|b<<16|c<<4|sub

def unpack(v):
    store=next((k for k,x in STORES.items() if x==v&15),f"type {v&15}")
    return {"version":f"{v>>24}.{v>>16&255}.{v>>4&4095}","store":store}

class _Image:
    def __init__(self,raw):
        self.raw=raw
        if raw[:2]!=b"MZ" or len(raw)<64:raise ValueError("Not a PE file")
        pe=self.at("<I",60)[0]
        if raw[pe:pe+4]!=b"PE\0\0":raise ValueError("Not a PE file")
        self.machine,count,self.time,_,_,optional,self.flags=self.at("<HHIIIHH",pe+4)
        head=pe+24
        if self.at("<H",head)[0]!=0x20b or self.machine!=0x8664:raise ValueError("Expected a 64-bit x86 DLL")
        if not self.flags&0x2000 or not 1<=count<=96 or optional<120:raise ValueError("Unsupported PE layout")
        directories=self.at("<I",head+108)[0]
        self.export=self.at("<II",head+112) if directories else (0,0)
        self.sections=[self.at("<IIII",head+optional+40*i+8) for i in range(count)]
    def at(self,form,offset):
        try:return (form if isinstance(form,struct.Struct) else struct.Struct(form)).unpack_from(self.raw,offset)
        except struct.error:raise ValueError("Truncated PE file") from None
    def offset(self,rva,size):
        for virtual,address,raw_size,raw in self.sections:
            if address<=rva and rva+size<=address+min(max(virtual,1),raw_size) and raw+rva-address+size<=len(self.raw):return raw+rva-address
        raise ValueError("PE address outside file data")
    def text(self,rva):
        start=self.offset(rva,1);end=self.raw.find(b"\0",start,start+512)
        if end<0:raise ValueError("Unterminated PE name")
        return self.raw[start:end].decode("ascii",errors="replace")
    def exports(self):
        rva,size=self.export
        if not rva:return {}
        o=self.offset(rva,40);functions,names,table,name_table,ordinals=self.at("<IIIII",o+20)
        if functions>65536 or names>65536:raise ValueError("PE export cap")
        found={}
        for i in range(names):
            name=self.text(self.at("<I",self.offset(name_table+4*i,4))[0])
            index=self.at("<H",self.offset(ordinals+2*i,2))[0]
            if index>=functions:raise ValueError("Invalid PE export ordinal")
            target=self.at("<I",self.offset(table+4*index,4))[0]
            # An address inside the export directory is a forwarder, not data in this file.
            found[name]=None if rva<=target<rva+size else target
        return found

def _string(raw):return "".join(c if c.isprintable() else "?" for c in raw[:-1].split(b"\0")[0].decode("ascii",errors="replace"))

def _check(d,time,runtime,skse,library):
    """Follow the public PluginManager::CheckPluginCompatibility. Returns (reasons, unknown)."""
    if not d["data_version"]:return ["bad_version_data"],[]
    if not d["name"]:return ["no_name"],[]
    flags=d["independence"];extra=d["independence_ex"];why=[];unknown=[]
    if flags&~7:return ["unknown_independence_flags"],[]
    independent=bool(flags&(_LIBRARY|_SIGNATURES));reason="runtime_not_listed"
    if flags&_LIBRARY:
        if library=="absent":return ["address_library_missing"],[]
        if library=="unknown":unknown.append("address_library_file_for_this_runtime")
        if runtime>=pack("1.7.99") and not extra&_LIBRARY_V5 and _OLD_BUILD[0]<=time<_OLD_BUILD[1]:independent=False;reason="needs_rebuild_for_new_address_library"
    if independent and runtime>=pack("1.6.629") and not flags&_POST629 and not extra&_NO_STRUCTS:return ["only_before_1.6.629"],unknown
    if not independent and runtime not in d["compatible"]:why.append(reason)
    if skse is None:
        if d["skse_required"]:unknown.append("installed_skse_version")
    elif d["skse_required"]>skse:why.append("needs_newer_skse")
    return why,unknown

def inspect(path,*,authorized,runtime=None,store="steam",skse=None,address_library="unknown"):
    if not authorized:raise ValueError("Explicit authorization required")
    if store not in STORES or address_library not in ("present","absent","unknown"):raise ValueError("Invalid store or Address Library state")
    path=Path(path)
    if is_link(path) or not path.is_file() or path.suffix.casefold()!=".dll":raise ValueError("Expected a regular local DLL")
    target=pack(runtime,STORES[store]) if runtime is not None else None;installed=pack(skse) if skse is not None else None
    if not 0<path.stat().st_size<=MAX_DLL:raise ValueError("DLL exceeds size cap")
    before=stream_hash(path);image=_Image(read_bounded(path,MAX_DLL));exports=image.exports()
    if stream_hash(path)!=before:raise ValueError("DLL changed while reading")
    entry={k:k in exports for k in ("SKSEPlugin_Version","SKSEPlugin_Query","SKSEPlugin_Load","SKSEPlugin_Preload")}
    report={"schema_version":1,"input":before,"exports":entry,"declared":None,"target":None if target is None else {**unpack(target),"skse":skse,"address_library":address_library},
            "scope":"Data the plugin declares and the checks SKSE64 publishes. SKSE can also refuse a plugin while loading it. No DLL, SKSE or game was run, and this is not proof of compatibility."}
    if entry["SKSEPlugin_Version"]:
        rva=exports["SKSEPlugin_Version"]
        if rva is None:raise ValueError("Forwarded version data is not supported")
        f=image.at(_DATA,image.offset(rva,_DATA.size));listed=[]
        for v in f[7:23]:
            if not v:break
            listed.append(v)
        d={"data_version":f[0],"plugin_version":f[1],"name":_string(f[2]),"author":_string(f[3]),"independence_ex":f[5],"independence":f[6],"compatible":listed,"skse_required":f[23]}
        report["declared"]={**{k:v for k,v in d.items() if k not in ("compatible","skse_required")},"compatible_runtimes":[unpack(v) for v in listed],"skse_required":unpack(d["skse_required"])["version"] if d["skse_required"] else None,
            "uses":[n for n,on in (("address_library",d["independence"]&_LIBRARY),("signature_scanning",d["independence"]&_SIGNATURES),("structs_1.6.629_or_later",d["independence"]&_POST629),("no_game_structs",d["independence_ex"]&_NO_STRUCTS),("address_library_1.7.99_or_later",d["independence_ex"]&_LIBRARY_V5)) if on]}
    if target is None:status,why,unknown="inspected",[],[]
    elif target<pack("1.6.317"):status,why,unknown="unknown",[],["older_skse_asks_the_plugin_at_run_time"]
    elif report["declared"] is None:status,why,unknown="declared_incompatible",["no_version_data"],[]
    else:
        why,unknown=_check(d,image.time,target,installed,address_library)
        status="declared_incompatible" if why else "unknown" if unknown else "declared_compatible"
    if target is not None and target>=pack("1.6.317") and report["declared"] and not entry["SKSEPlugin_Load"]:why.append("no_load_export");status="declared_incompatible"
    return {**report,"status":status,"reasons":why,"unknown":unknown}
