"""Static intake of an authorized Android package: contents, identity, framework clues and class list. Nothing is installed or run."""
import re
import stat
import struct
import zipfile
import zlib
from pathlib import Path
from .evidence import is_link
from .android_binary import Dex,manifest
from .largefiles import MIB,stream_hash
from .mod_scout import zip_directory

MAX_PACKAGE=2*1024**3
MAX_MEMBER=128*1024*1024
MAX_DEX_TOTAL=1024**3
MAX_LISTING=8*1024*1024
_DEX=re.compile(r"classes([2-9]|[1-9]\d+)?\.dex")
_LIB=re.compile(r"lib/([A-Za-z0-9_-]{1,32})/([^/]+\.so)")
_SCHEMES={0x7109871a:"v2",0xf05368c0:"v3",0x1b93ad61:"v3.1"}

def _members(z):
    rows=z.infolist();seen=set();total=0
    if len(rows)>65535:raise ValueError("Package member cap")
    for i in rows:
        name=i.filename.rstrip("/");parts=name.split("/")
        if not name or len(name)>1000 or name.startswith("/") or "\\" in name or any(ord(c)<32 for c in name) or any(p in ("",".","..") for p in parts):raise ValueError("Package contains an unsafe path")
        # Android paths are case-sensitive, and shrunk apps rely on that. Only an exact repeat is refused.
        if name in seen or stat.S_ISLNK(i.external_attr>>16) or i.flag_bits&1:raise ValueError("Package contains a duplicate, link or encrypted member")
        seen.add(name);total+=i.file_size
        if i.file_size>2*1024**3 or total>8*1024**3:raise ValueError("Declared expanded size limit")
    return {i.filename:i for i in rows if not i.is_dir()},total

def _read(z,item,limit=MAX_MEMBER):
    if item.file_size>limit:raise ValueError("Package member exceeds size cap: "+item.filename[:100])
    try:
        with z.open(item) as f:raw=f.read(limit+1)
    except (zipfile.BadZipFile,NotImplementedError,EOFError,OSError,RuntimeError,ValueError) as why:raise ValueError("Unreadable package member: "+item.filename[:100]) from why
    except Exception as why:  # zlib.error has no common base with the others
        if type(why).__name__!="error":raise
        raise ValueError("Unreadable package member: "+item.filename[:100]) from None
    if len(raw)>limit:raise ValueError("Package member exceeds size cap")
    return raw

def _signatures(path,start,names):
    """Signature schemes that are present. Presence is not validity: apksigner checks that."""
    out=["v1"] if any(re.fullmatch(r"META-INF/[^/]+\.(?:RSA|DSA|EC)",n) for n in names) else []
    with open(path,"rb") as f:
        if start<32:return out
        f.seek(start-24);size,magic=struct.unpack("<Q16s",f.read(24))
        if magic!=b"APK Sig Block 42" or not 24<=size<=min(start-8,64*1024*1024):return out
        f.seek(start-size);raw=f.read(size-24)
    p=0
    while p+12<=len(raw):
        n,ident=struct.unpack_from("<QI",raw,p)
        if n<4 or p+8+n>len(raw):break
        if ident in _SCHEMES:out.append(_SCHEMES[ident])
        p+=8+n
    return out

def frameworks(names,head):
    """Framework hypotheses from file names. head(name) returns the first bytes of one file."""
    libs={}
    for n in names:
        if m:=_LIB.fullmatch(n):libs.setdefault(m[2],[]).append(n)
    lib=lambda *ns:sorted(p for n in ns for p in libs.get(n,()))
    under=lambda *ps:sorted(n for n in names if n.startswith(ps))[:5]
    out=[]
    def add(name,variant,*groups):
        found=[g for g in groups if g]
        if found:out.append({"framework":name,"variant":variant,"classification":"inferred","confidence":"multiple_markers" if len(found)>1 else "marker","observed_paths":sorted({p for g in found for p in g})[:20]})
    add("flutter","aot" if lib("libapp.so") else "unknown",lib("libflutter.so"),under("assets/flutter_assets/"))
    bundle=sorted(n for n in names if re.fullmatch(r"assets/[^/]*\.(?:android\.)?bundle",n));native=lib("libreactnative.so","libreactnativejni.so","libhermes.so","libhermesvm.so","libjsc.so")
    if native:
        # Hermes bytecode starts with this fixed number.
        hermes=any(head(n)[:8]==bytes.fromhex("c61fbc03c103191f") for n in bundle);add("react-native","hermes-bytecode" if hermes else "javascript" if bundle else "unknown",native,bundle)
    il2cpp=lib("libil2cpp.so");mono=lib("libmonobdwgc-2.0.so","libmono.so")+under("assets/bin/Data/Managed/Assembly-CSharp.dll")
    if lib("libunity.so"):add("unity","il2cpp" if il2cpp else "mono" if mono else "unknown",lib("libunity.so"),il2cpp or mono,under("assets/bin/Data/"))
    add("unreal","unknown",lib("libUE4.so","libUnreal.so"));add("godot","unknown",lib("libgodot_android.so"))
    add("cordova","web",under("assets/www/cordova.js"));add("capacitor","web",under("assets/capacitor.config.json"))
    add("dotnet-android","unknown",lib("libmonodroid.so","libmonosgen-2.0.so","libassembly-store.so"),under("assemblies/"));add("libgdx","unknown",lib("libgdx.so"))
    add("jetpack-compose","native-ui",under("META-INF/androidx.compose.ui_ui.version"))
    if not [r for r in out if r["framework"]!="jetpack-compose"] and any(_DEX.fullmatch(n) for n in names):
        kotlin=under("kotlin/","META-INF/kotlin");out.append({"framework":"android-native","variant":"kotlin" if kotlin else "java-or-stripped","classification":"inferred","confidence":"no_other_markers","observed_paths":kotlin})
    return out

def _open(path,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    path=Path(path)
    if is_link(path) or not path.is_file():raise ValueError("Expected a regular local package")
    if not 0<path.stat().st_size<=MAX_PACKAGE:raise ValueError("Package size cap is 2 GiB")
    start=zip_directory(path,entries=65535,limit=32*1024*1024)
    try:return path,start,zipfile.ZipFile(path)
    except (zipfile.BadZipFile,ValueError,NotImplementedError,UnicodeError):raise ValueError("Unreadable package") from None

def intake(path,*,authorized):
    path,start,z=_open(path,authorized);before=stream_hash(path)
    with z:
        files,total=_members(z);names=set(files);dex=sorted((n for n in names if _DEX.fullmatch(n)),key=lambda n:(len(n),n));libraries={}
        for n in sorted(names):
            if m:=_LIB.fullmatch(n):libraries.setdefault(m[1],[]).append(m[2])
        base={"schema_version":1,"kind":"apk-intake","input":before}
        end={"members":len(files),"declared_uncompressed_bytes":total,"scope":"Package metadata and declarations. Framework names are hypotheses from file names. No code was run and no signature was verified."}
        if "AndroidManifest.xml" not in names:
            nested=[n for n in names if n.endswith(".apk")];kind="app_bundle" if "BundleConfig.pb" in names else "apk_set" if nested else None
            return {**base,"status":"unsupported_format" if kind else "not_an_android_package","format":kind,**end}
        try:info=manifest(_read(z,files["AndroidManifest.xml"],16*1024*1024));problem=None
        except ValueError as why:info=None;problem=str(why)
        def head(name):
            try:
                with z.open(files[name]) as f:return f.read(16)
            except Exception:return b""
        split=info["split"] if info else None
        found=frameworks(names,head)
    if stream_hash(path)!=before:raise ValueError("Package changed while reading")
    return {**base,"status":"partial" if problem else "split_only" if split else "read","format":"apk","manifest":info,**({"manifest_problem":problem} if problem else {}),"dex_files":dex,"native_libraries":libraries,"signature_schemes":_signatures(path,start,names),"frameworks":found,**end}

def unpack(path,folder,*,authorized):
    """Write the APKs of an .apks or .xapk into an empty folder, each under a plain name. Nothing else is taken out."""
    path,_,z=_open(path,authorized);folder=Path(folder);out=[];used=set()
    with z:
        files,_=_members(z);rows=[files[n] for n in sorted(files) if n.lower().endswith(".apk")]
        if not rows or len(rows)>200 or sum(i.file_size for i in rows)>MAX_PACKAGE:raise ValueError("Expected 1 to 200 APKs of at most 2 GiB together")
        for i in rows:
            stem=re.sub(r"[^A-Za-z0-9._-]+","_",i.filename[:-4].replace("/","-")).strip("._")[:80] or "apk";name=stem+".apk";n=2
            while name.casefold() in used:name=f"{stem}-{n}.apk";n+=1
            used.add(name.casefold());p=folder/name;left=i.file_size
            try:
                with z.open(i) as src,p.open("xb") as dst:
                    while b:=src.read(min(MIB,left+1)):
                        left-=len(b)
                        if left<0:raise ValueError("Unreadable package")
                        dst.write(b)
            except (zipfile.BadZipFile,NotImplementedError,EOFError,zlib.error):raise ValueError("Unreadable package") from None
            out.append(p)
    return out

def classes(path,*,authorized,contains=None,limit=500):
    """Classes defined in the package, with their method names."""
    if type(limit) is not int or not 1<=limit<=5000:raise ValueError("Use a limit from 1 to 5000")
    path,_,z=_open(path,authorized);before=stream_hash(path);rows=[];total=0;seen=0;text=0;skipped=[]
    with z:
        files,_=_members(z)
        dex=sorted((n for n in files if _DEX.fullmatch(n)),key=lambda n:(len(n),n))
        if len(dex)>500 or sum(files[n].file_size for n in dex)>MAX_DEX_TOTAL:raise ValueError("DEX size cap")
        for n in dex:
            try:
                d=Dex(_read(z,files[n]))
                for name,parent,data in d.class_rows():
                    total+=1
                    if contains and contains.casefold() not in name.casefold():continue
                    seen+=1
                    if len(rows)<limit and text<MAX_LISTING:
                        row={"name":name[:500],"parent":parent[:500] if parent else None,"dex":n,"methods":[m[:200] for m in d.method_names(data)[:200]]};rows.append(row);text+=len(name)+sum(map(len,row["methods"]))
            except ValueError as why:skipped.append({"dex":n,"reason":str(why)})
    if stream_hash(path)!=before:raise ValueError("Package changed while reading")
    return {"schema_version":1,"kind":"apk-classes","classification":"observed","input":before,"status":"partial" if skipped or seen>len(rows) else "listed","total":total,"matching":seen,"classes":rows,"unreadable":skipped,
            "scope":"Names stored in the DEX files. A shrinker may have renamed or merged them."}
