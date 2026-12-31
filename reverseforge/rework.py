"""A file inside a package of a game changed, from the question to the finished archive: what is known, what it is, who uses it, the new one, and the proof.

    plan(path,name)                 what the file is, who names it, how it would be written, and what is known about archives like this
    edit(path,out,{name: file})     a new archive with these files changed. The old one is only read, so going back is using it again
    patch(path,out,{name: file})    a new small archive with only the changed files, for engines that load several
    again(receipt)                  the archives and the changed files held against the receipt that edit and patch leave beside the result

A picture (PNG, TIFF, TGA, BMP) becomes a texture in the format of the one that it replaces. Any other file goes in as it is, after its kind was compared.
A finished archive is right as an archive. That the game shows it is another question, and only the running game answers it."""
import hashlib
import json
import struct
import tempfile
import time
from pathlib import Path
from . import assets,dds,inside,memory,repack,studies
from .evidence import digest_object,is_link,load_object
from .largefiles import MIB,stream_hash

PICTURES=(".png",".tif",".tiff",".tga",".bmp");MOST_FILE=1024*MIB
# DXGI number and old four letters -> the name in dds.py; the texture gets back exactly the mark that the old one had.
_DXGI={71:"bc1",72:"bc1",77:"bc3",78:"bc3",80:"bc4",83:"bc5",98:"bc7",99:"bc7",28:"rgba8",29:"rgba8"};_OLD={b"DXT1":"bc1",b"DXT5":"bc3",b"ATI1":"bc4",b"BC4U":"bc4",b"ATI2":"bc5",b"BC5U":"bc5"}
SCOPE="The archive was opened again and holds what it should. Whether the game loads and shows it is only known from the running game."

def _one(path,name):
    """(kind of the package, its row, the content now)"""
    path=Path(path);kind=inside.pack_kind(path);pack=inside.PACKS[kind](path);hits=[r for r in pack.rows if studies.plain(r["path"])==studies.plain(name)]
    if len(hits)!=1:raise ValueError(f"The package holds no file with this path: {name}"[:300] if not hits else f"The package holds this path more than once: {name}"[:300])
    if hits[0]["problem"]:raise ValueError(f"This file of the package cannot be read ({hits[0]['problem']})")
    if hits[0]["size"]>MOST_FILE:raise ValueError("This file is too large to be changed here")
    return kind,hits[0],b"".join(pack.pieces(hits[0]))
def _form(b):
    """(name in dds.py, header, DXGI number or None, the four letters) of a texture, or None when it cannot be written here."""
    code=b[84:88]
    if code==b"DX10":n=struct.unpack_from("<I",b,128)[0];return (_DXGI[n],"dx10",n,code) if n in _DXGI else None
    return (_OLD[code],"legacy",None,code) if struct.unpack_from("<I",b,80)[0]&4 and code in _OLD else None
def guess(name,form):
    """What a texture is for, from its format and its name. A guess that the person can overrule."""
    stem=Path(name.replace("\\","/")).stem.casefold()
    if form=="bc5" or stem.endswith(("_n","_normal","_msn")):return "normal"
    return "data" if form=="bc4" or stem.endswith(("_m","_s","_spec","_g","_p","_r","_l")) else "color"
def plan(path,name,*,beside=(),shared=None):
    """What there is to know before anything is changed. The study comes from memory when this package was read before."""
    path=Path(path);s=studies.study(path,shared=shared);kind,row,b=_one(path,name);is_=next((x.get("is") or {} for x in s["rows"] if studies.plain(x["path"])==studies.plain(name)),{});l=studies.links(s,beside);shown=row["path"].replace("\\","/")
    about={"format":kind,"technology_version":s["version"],"size":s["size"]};known=memory.look(about=about,limit=8)["facts"];went=memory.expect("repack","edit",size=s["size"],format=kind)
    out={"kind":"rework-plan","classification":"observed","package":{k:s[k] for k in ("package","version","files","size","sha256","from_memory","seconds")},"file":{"path":shown,"size":len(b),"sha256":hashlib.sha256(b).hexdigest(),**is_},
        "used_by":l["used_by"].get(shown,[]),"needs":[{"name":n,"here":not n in l["elsewhere"]} for n in is_.get("names",[])],"written":kind in repack.WRITES,"known":[{k:f[k] for k in ("id","state","text")} for f in known]}
    if went["runs"]:out["earlier"]={k:v for k,v in went.items() if v}
    if not out["written"]:out["why_not"]=f"Packages of this kind ({kind}) are read, but not written here"+(". A new small package with only the changed files can be made (--only-changed)" if kind in repack.MAKES else "")
    if is_.get("what")=="texture":
        f=_form(b) if b[:4]==b"DDS " else None
        out["texture"]={"as":f[0],"header":f[1],"for":guess(name,f[0]),"complete_mipmaps":is_["mips"]>=max(is_["width"],is_["height"]).bit_length()} if f else {"as":None,"why":"A picture cannot be turned into this format here. A finished .dds can be put in"}
    if not out["used_by"]:out["note"]="No file of this package names it in a way that is read here. That is no proof that nothing uses it: plugins, the game itself or another package may."
    return out
def texture(source,old,name,*,use=None,mips=None):
    """(bytes of a .dds, facts) of a picture, in the format, the header and the marks of the texture that it replaces."""
    f=_form(old)
    if f is None:raise ValueError("A picture cannot be turned into the format of this texture here. Put in a finished .dds")
    form,header,n,code=f;use=use or guess(name,form);is_=assets.dds(old)
    if is_["cube"]:raise ValueError("This texture is a cube map. Put in a finished .dds")
    image=_picture(source);full=(is_["mips"]>1 if mips is None else mips)
    if form in ("bc1","bc4","bc5") and image.mode in ("RGBA","LA") and image.getextrema()[-1][0]==255:image=image.convert("RGB")
    with tempfile.TemporaryDirectory(prefix="reverseforge-") as t:
        out=Path(t)/"new.dds";facts=dds.write(image,out,kind=use,format=form,header="dx10" if header=="dx10" or dds.FORMATS[form][3] is None else "legacy",mips=full);b=bytearray(out.read_bytes())
    if header=="dx10":struct.pack_into("<I",b,128,n)
    elif b[84:88]==b"DX10":b[84:88]=code;del b[128:148]
    b=bytes(b);now=assets.dds(b)
    if now["format"]!=is_["format"]:raise ValueError("The new texture did not get the format of the old one")
    return b,{"use":use,"format":now["format"],"width":now["width"],"height":now["height"],"mips":now["mips"],"mean_error":facts["measured"]["mean_error"],"encoder":facts["encoder"]}
def _picture(p):
    from PIL import Image
    p=Path(p)
    if is_link(p) or not p.is_file() or p.stat().st_size>MOST_FILE:raise ValueError("Expected a picture")
    with Image.open(p,formats=("PNG","TIFF","TGA","BMP")) as i:
        if max(i.size)>dds.MAX_SIDE:raise ValueError("This picture is too large")
        i.load();return i.convert("RGBA")
def _new(path,files,use,mips):
    """{name: new content} and what each one was and is."""
    if not files:raise ValueError("Say which file of the package changes, and into what")
    new={};rows=[]
    for name,source in files.items():
        kind,row,old=_one(path,name);source=Path(source);facts={}
        if is_link(source) or not source.is_file() or source.stat().st_size>MOST_FILE:raise ValueError(f"The new file is not there: {source.name}"[:300])
        was=assets.one(old,{}) or {}
        if source.suffix.lower() in PICTURES and was.get("what")=="texture":b,facts=texture(source,old,name,use=use,mips=mips)
        else:b=source.read_bytes()
        now=assets.one(b,{}) or {}
        if was.get("what")!=now.get("what"):raise ValueError(f"{name} is {was.get('what','a file of an unknown kind')}, and the new file is {now.get('what','of an unknown kind')}. Nothing was written"[:300])
        said=[k for k in ("format","width","height","mips","cube","version","stream","model","stage") if was.get(k)!=now.get(k)];lost=sorted(set(now.get("names",()))-set(was.get("names",())))
        rows.append({"path":row["path"].replace("\\","/"),"what":was.get("what"),"before":{"size":len(old),"sha256":hashlib.sha256(old).hexdigest()},"after":{"size":len(b),"sha256":hashlib.sha256(b).hexdigest()},"differs_in":{k:[was.get(k),now.get(k)] for k in said},**({"names_new":lost} if lost else {}),**({"texture":facts} if facts else {})});new[row["path"]]=b
    if len(new)!=len(files):raise ValueError("The same file of the package is named twice")
    return new,rows
def _run(job,path,out,files,use,mips,authorized,write,shared=None):
    if not authorized:raise ValueError("Explicit authorization required")
    path=Path(path);out=Path(out).absolute();note=out.with_name(out.name+".receipt.json")
    if out.exists() or note.exists():raise ValueError("The result needs a new name: a file with this name is already there")
    if not out.parent.is_dir():raise ValueError("Choose a folder that exists")
    began=time.monotonic();kind=inside.pack_kind(path);before=studies.study(path,shared=shared);size=before["size"]
    if kind not in (repack.WRITES if job=="edit" else repack.MAKES):raise ValueError(f"A package of this kind ({kind}) can be read, but not written here"+(". A new small package with only the changed files can be made" if kind in repack.MAKES else ""))
    try:
        new,rows=_new(path,files,use,mips);proof=write(path,out,new,before)
        after=studies.study(out);l=studies.links(before)["used_by"]
        for r in rows:r["used_by"]=l.get(r["path"],[])[:50]
        want=len(before["rows"]) if job=="edit" else len(rows)
        if after["files"]!=want or stream_hash(path)["sha256"]!=before["sha256"]:raise ValueError("The result is not what was asked for")
        d={"schema_version":1,"kind":"rework","job":job,"from":{"name":path.name,"size":size,"sha256":before["sha256"],"package":kind,"version":before["version"]},"to":{"name":out.name,"size":out.stat().st_size,"sha256":after["sha256"]},"changed":rows,"checks":{**proof,"original_unchanged":True},"memory":{"before":before["from_memory"],"after":after["from_memory"]},"made":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"undo":"The old package was not changed. Put it back in the place of the new one" if job=="edit" else "Take the new archive out of the game","scope":SCOPE}
        with note.open("x",encoding="utf-8",newline="\n") as f:json.dump({**d,"sha256":digest_object(d)},f,indent=1,ensure_ascii=False);f.write("\n")
    except (ValueError,OSError) as e:
        out.unlink(missing_ok=True);_went(job,kind,size,files,began,"failed",str(e));raise
    _went(job,kind,size,files,began,"done");return {**d,"receipt":str(note),"path":str(out),"seconds":round(time.monotonic()-began,2)}
def _went(job,kind,size,files,began,state,why=None):
    try:
        for n in files:why=why and why.replace(str(n),"…")
        memory.ran(tool="repack",job=job,size=size,settings={"files":len(files)},state=state,format=kind,seconds=round(time.monotonic()-began,2),why=why)
    except (ValueError,OSError):pass
def edit(path,out,files,*,use=None,mips=None,authorized=False,shared=None):
    """mips: True for all levels, False for one, None for what the old texture had."""
    return _run("edit",path,out,files,use,mips,authorized,lambda p,o,new,_:repack.change(p,o,new),shared)
def _patch(path,out,new,s):
    v=s["version"]
    if s["package"]=="PAK":
        # Engines read the older versions too. Version 11 is the last one that repak writes, so the last one that could be held against it byte by byte.
        form="pak-"+("11" if v in ("11","12","13","14","15") else v)
        if form not in repack.FORMS:raise ValueError(f"A new package of version {v} is not written here")
        if not out.stem.endswith("_P"):raise ValueError("The name of a package that goes before the ones of the game ends with _P, for example Meu_mod_P.pak")
        return repack.make(out,new,form,mount=inside.PACKS["PAK"](path).about["mount"])
    form={"Morrowind":"bsa-morrowind","103":"bsa-103","104":"bsa-104","105":"bsa-105"}.get(v) if s["package"]=="BSA" else "ba2-1" if v=="1" else None
    if form is None:raise ValueError("A new archive of this version is not written here. edit can change the archive itself")
    if form=="ba2-1" and s["rows"] and all(x.get("is",{}).get("what")=="texture" for x in s["rows"]):form="ba2-1-textures"
    return repack.make(out,new,form)
def patch(path,out,files,*,use=None,mips=None,authorized=False):
    return _run("patch",path,out,files,use,mips,authorized,_patch)
def again(receipt,original=None):
    """Whether the result, and the original when it is given, are still the ones of the receipt."""
    receipt=Path(receipt);d=load_object(receipt,16*MIB)
    if d.get("kind")!="rework" or d.get("sha256")!=digest_object({k:v for k,v in d.items() if k!="sha256"}):raise ValueError("This is no whole receipt of a changed package")
    out=receipt.with_name(d["to"]["name"]);same=lambda p,x:p.is_file() and not is_link(p) and stream_hash(p)["sha256"]==x["sha256"]
    r={"result":same(out,d["to"]),"original":None if original is None else same(Path(original),d["from"])}
    if r["result"]:r["files"]={x["path"]:hashlib.sha256(_one(out,x["path"])[2]).hexdigest()==x["after"]["sha256"] for x in d["changed"]}
    return r
def check(what,original=None,program=None):
    """again() for a receipt, and what another program says about the package when one is asked for: program is a path, or "" to look for it."""
    what=Path(what);receipt=what.suffix.lower()==".json"
    if not receipt and (program is None or original is not None):raise ValueError("Give the receipt of a changed package, or a package together with --witness")
    r=again(what,original) if receipt else {"package":what.name}
    if program is None:return r
    from . import witness
    d=load_object(what,16*MIB) if receipt else {"changed":[]};path=what.with_name(d["to"]["name"]) if receipt else what
    if receipt and not r["result"]:return {**r,"witness":None,"why_no_witness":"The package is not the one of the receipt"}
    w=witness.ask(path,program=program or None,names=[x["path"] for x in d["changed"]]);return {**r,"witness":w,**({} if w else {"why_no_witness":"No program for this kind of package was found (repak for PAK, bsatool for BSA)"})}
