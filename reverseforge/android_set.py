"""An Android app that comes in several parts, seen as one app: .apks, .xapk and .apkm hold APKs, an .aab holds modules. Read only; nothing is installed, signed or run."""
import contextlib
import json
import re
import tempfile
import zipfile
from pathlib import Path
from .android_apk import _DEX,_LIB,_members,_open,_read,frameworks,intake,unpack
from .android_binary import manifest
from .largefiles import stream_hash

ABIS=("arm64_v8a","armeabi_v7a","armeabi","x86_64","x86","riscv64","mips","mips64")
_DENSITY=re.compile(r"(?:x{0,3}h|l|m|tv|no|any)dpi|\d{2,3}dpi")
_MODULE=re.compile(r"([A-Za-z][A-Za-z0-9_]{0,99})/(.+)")

def _kind(split):
    """What a part is for, from the name that its manifest gives it, such as config.arm64_v8a or camera.config.de."""
    if not split:return {"kind":"base"}
    feature,sep,config=split.rpartition("config.")
    if not sep or feature and not feature.endswith("."):return {"kind":"feature","feature":split}
    key="abi" if config in ABIS else "density" if _DENSITY.fullmatch(config) else "language" if re.fullmatch(r"[a-z]{2,3}(?:[_-].{1,20})?",config) else "other"
    return {"kind":"config",key:config.replace("_","-") if key=="abi" and config!="x86_64" else config,**({"of":feature[:-1]} if feature else {})}

@contextlib.contextmanager
def sources(path,authorized):
    """(facts about the package, [(name of the part, path of an APK, its facts)], [other forms of parts]). One APK is its own only part. The parts of a set lie in a
    folder that is thrown away. bundletool also packs the whole app for old devices, and second forms of a part for other versions of Android; those are only named."""
    first=intake(path,authorized=authorized)
    if first["format"]=="app_bundle":raise ValueError("An .aab holds modules and no APK; build the APKs from it first")
    if first["format"]!="apk_set":yield first,[("",Path(path),first)],[];return
    with tempfile.TemporaryDirectory(prefix="rf-apks-") as t:
        _,_,z=_open(path,authorized)
        with z:names=sorted(n for n in _members(z)[0] if n.lower().endswith(".apk"))
        parts=[];others=[];seen={}
        for name,p in zip(names,unpack(path,t,authorized=True)):
            r=intake(p,authorized=True);split=(r.get("manifest") or {"split":name})["split"]
            if name.startswith("standalones/"):others.append({"name":name,"why":"the whole app for old devices"});continue
            if split in seen and name.startswith("splits/"):others.append({"name":name,"why":"another form of "+seen[split]});continue
            seen.setdefault(split,name);parts.append((name,p,r))
        yield first,parts,others

# ---- modules of an .aab: their manifest is a protocol buffer of aapt2
def _fields(raw):
    """(number, value) of each field; a value is an integer or bytes."""
    p=0;n=0
    def number():
        nonlocal p
        v=shift=0
        while True:
            if p>=len(raw) or shift>63:raise ValueError("Damaged manifest")
            b=raw[p];p+=1;v|=(b&127)<<shift;shift+=7
            if b<128:return v
    while p<len(raw):
        n+=1
        if n>200000:raise ValueError("Manifest cap")
        key=number();wire=key&7
        if wire==0:yield key>>3,number();continue
        size={1:8,5:4}.get(wire)
        if size is None:
            if wire!=2:raise ValueError("Damaged manifest")
            size=number()
        if p+size>len(raw):raise ValueError("Damaged manifest")
        yield key>>3,raw[p:p+size];p+=size
_NUMBERS={"versionCode","minSdkVersion","targetSdkVersion"};_YES={"exported","debuggable"}
def proto_elements(raw):
    """The rows that android_binary.elements gives for the binary form: (depth, tag, attributes)."""
    out=[]
    def text(v):
        if not isinstance(v,bytes):raise ValueError("Damaged manifest")
        return v.decode("utf-8","replace")
    def node(raw,depth):
        if depth>40 or len(out)>200000:raise ValueError("Manifest cap")
        for k,v in _fields(raw):
            if k!=1 or not isinstance(v,bytes):continue
            tag="";attrs={};inside=[]
            for k,x in _fields(v):
                if k==3:tag=text(x)
                elif k==4 and isinstance(x,bytes):
                    a={n:y for n,y in _fields(x) if n in (2,3)};name=text(a.get(2,b""));value=text(a.get(3,b""))
                    attrs[name]=int(value) if name in _NUMBERS and re.fullmatch(r"\d{1,10}",value) else value=="true" if name in _YES and value in ("true","false") else value
                elif k==5 and isinstance(x,bytes):inside.append(x)
            out.append((depth,tag,attrs))
            for x in inside:node(x,depth+1)
    node(raw,0);return out
def _bundle(path,authorized):
    _,_,z=_open(path,authorized);parts=[];problems=[]
    with z:
        files,_=_members(z);modules={}
        for n in files:
            if (m:=_MODULE.fullmatch(n)) and m[1] not in ("META-INF","BUNDLE-METADATA"):modules.setdefault(m[1],{})[m[2]]=n
        modules={k:v for k,v in modules.items() if "manifest/AndroidManifest.xml" in v};names={}
        for k in sorted(modules,key=lambda k:(k!="base",k)):
            own={(m[1] if (m:=re.fullmatch(r"dex/(.+\.dex)",n)) else n):f for n,f in modules[k].items()};row={"name":k,"kind":"base" if k=="base" else "feature","bytes":sum(files[f].file_size for f in own.values()),**_inside(own)}
            for n,f in own.items():names.setdefault(n,f)
            try:row["manifest"]=manifest(None,proto_elements(_read(z,files[own["manifest/AndroidManifest.xml"]],16*1024*1024)))
            except ValueError as e:problems.append(f"{k}: the manifest cannot be read: {e}")
            parts.append(row)
        def head(n):
            with z.open(files[names[n]]) as f:return f.read(16)
        found=frameworks(set(names),head)
    if "base" not in modules:problems.append("There is no module named base")
    return parts,found,problems
def _inside(names):
    libs={}
    for n in names:
        if m:=_LIB.fullmatch(n):libs.setdefault(m[1],[]).append(m[2])
    return {"dex_files":sum(bool(_DEX.fullmatch(n)) for n in names),"native_libraries":{k:sorted(v) for k,v in sorted(libs.items())}}

def whole(path,*,authorized):
    """All parts of one app: what each is for, what the app as a whole has, and what does not fit together."""
    path=Path(path);before=stream_hash(path) if authorized and path.is_file() else None;first=intake(path,authorized=authorized);problems=[];others=[];note={}
    if first["format"] is None:raise ValueError("This is no Android package")
    if first["format"]=="app_bundle":parts,found,problems=_bundle(path,authorized)
    else:
        with sources(path,authorized) as (_,rows,others):
            parts=[];opened=[];names={};seen={}
            for name,p,r in rows:
                m=r.get("manifest");row={"name":name or path.name,"bytes":p.stat().st_size,**_kind(m["split"] if m else None),**_inside({f"lib/{a}/{x}" for a,v in r.get("native_libraries",{}).items() for x in v}),"manifest":m,"signature_schemes":r.get("signature_schemes",[])};row["dex_files"]=len(r.get("dex_files",()))
                if m is None:problems.append(f"{row['name']}: "+(r.get("manifest_problem") or "no manifest"));row["kind"]="unread";parts.append(row);continue
                if m["split"] in seen:problems.append(f"{row['name']} and {seen[m['split']]} are the same part")
                seen[m["split"]]=row["name"];parts.append(row);z=zipfile.ZipFile(p);opened.append(z);files,_=_members(z)
                for n in files:names.setdefault(n,(z,files[n]))
            def head(n):
                z,i=names[n]
                with z.open(i) as f:return f.read(16)
            try:found=frameworks(set(names),head)
            finally:
                for z in opened:z.close()
        if first["format"]=="apk_set":note=_told(path,parts,problems)
        if not [p for p in parts if p["kind"]=="base"]:problems.append("The base of the app is not here; a part alone does not run")
    known=[p for p in parts if p.get("manifest")];main=next((p["manifest"] for p in parts if p["kind"]=="base" and p.get("manifest")),None)
    for key,what in (("package","package names"),("version_code","version codes")):
        values={p["manifest"][key] for p in known if p["manifest"][key] is not None}
        if len(values)>1:problems.append(f"The parts have different {what}: "+", ".join(sorted(map(str,values)))[:300])
    abis={a:sorted({x for p in parts for x in p["native_libraries"].get(a,())}) for a in sorted({a for p in parts for a in p["native_libraries"]})};most=max(abis.values(),key=len,default=[])
    for a,v in abis.items():
        if gone:=sorted(set(most)-set(v)):problems.append(f"{a} has no "+", ".join(gone[:5])+(" and more" if len(gone)>5 else "")+", which another processor has")
    if stream_hash(path)!=before:raise ValueError("Package changed while reading")
    for p in parts:
        if (m:=p.pop("manifest",None)) and p["kind"]!="base":p["permissions"]=len(m["permissions"]);p["components"]=len(m["components"])
    return {"schema_version":1,"kind":"apk-whole","classification":"observed","input":before,"status":"partial" if any(p["kind"]=="unread" for p in parts) or main is None else "read","format":{"app_bundle":"aab","apk_set":"apk set","apk":"apk"}[first["format"]],"manifest":main,"parts":parts,**({"other_forms":others} if others else {}),**note,
        "processors":abis,"languages":sorted({p["language"] for p in parts if "language" in p}),"densities":sorted({p["density"] for p in parts if "density" in p}),"features":sorted({p.get("feature",p["name"]) for p in parts if p["kind"]=="feature"}),"dex_files":sum(p["dex_files"] for p in parts),"frameworks":found,"findings":problems[:200],
        "scope":"Read from the files. Framework names are hypotheses. A set can lack a part on purpose, for example another language. No signature was verified and nothing was installed."}
def _told(path,parts,problems):
    """What the list inside an .xapk says, against the parts themselves."""
    _,_,z=_open(path,True)
    with z:
        files,_=_members(z);extra=sorted(n for n in files if n.lower().endswith(".obb"))
        if "manifest.json" not in files:return {"extra_data":extra} if extra else {}
        try:d=json.loads(_read(z,files["manifest.json"],4*1024*1024))
        except (ValueError,RecursionError):problems.append("manifest.json cannot be read");return {"extra_data":extra} if extra else {}
    if not isinstance(d,dict):return {}
    names={p["name"] for p in parts};listed=[x.get("file") for x in d.get("split_apks",[]) if isinstance(x,dict)] if isinstance(d.get("split_apks"),list) else []
    if gone:=[str(x)[:100] for x in listed if x not in names]:problems.append("The list names parts that are not here: "+", ".join(gone[:10]))
    main=next((p["manifest"] for p in parts if p["kind"]=="base" and p.get("manifest")),None)
    if main and d.get("package_name") not in (None,main["package"]):problems.append(f"The list names another app: {str(d['package_name'])[:200]}")
    return {"extra_data":extra} if extra else {}
