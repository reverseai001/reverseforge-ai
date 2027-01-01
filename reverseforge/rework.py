"""A file inside a package of a game changed, from the question to the finished archive: what is known, what it is, who uses it, the new one, and the proof.

    plan(path,name)                 what the file is, who names it, how it would be written, and what is known about archives like this
    edit(path,out,{name: file})     a new archive with these files changed. The old one is only read, so going back is using it again
    patch(path,out,{name: file})    a new small archive with only the changed files, for engines that load several
    picture(path,name,folder,form)  a texture as a picture or a .dds, to look at it or to change it
    carry(receipt,path,out)         the same change in a newer version of the package, where the files under it are still the same
    again(receipt)                  the archives and the changed files held against the receipt that edit and patch leave beside the result

A picture (PNG, TIFF, TGA, BMP) becomes a texture in the format of the one that it replaces. A model (.glb) that picture() made and an editor changed
goes back into the .nif, the animation (.hkx), the mesh of Unity or the asset of Unreal that it came from, whose other parts stay as they were. Any other file goes in as it is, after its kind was compared.
A finished archive is right as an archive. That the game shows it is another question, and only the running game answers it."""
import hashlib
import io
import json
import os
import re
import struct
import tempfile
import time
from pathlib import Path
from . import assets,cr2w,dds,gltf,hkx,inside,kf,memory,nif,phyre,phyre_mesh,purpose,redmesh,redmove,redtex,repack,studies,ueanim,uemesh,uesmall,uetex,unity_mesh,unity_move,unreal_models
from .evidence import digest_object,is_link,load_object
from .largefiles import MIB,stream_hash

PICTURES=(".png",".tif",".tiff",".tga",".bmp");MOST_FILE=1024*MIB
# DXGI number and old four letters -> the name in dds.py; the texture gets back exactly the mark that the old one had.
_DXGI={71:"bc1",72:"bc1",77:"bc3",78:"bc3",80:"bc4",83:"bc5",98:"bc7",99:"bc7",28:"rgba8",29:"rgba8",61:"r8"};_OLD={b"DXT1":"bc1",b"DXT5":"bc3",b"ATI1":"bc4",b"BC4U":"bc4",b"ATI2":"bc5",b"BC5U":"bc5"}
SCOPE="The archive was opened again and holds what it should. Whether the game loads and shows it is only known from the running game."

def _one(path,name):
    """(kind of the package, its row, the content now)"""
    path=Path(path);kind=inside.pack_kind(path);pack=inside.PACKS[kind](path);hits=[r for r in pack.rows if studies.plain(r["path"])==studies.plain(name)]
    if len(hits)!=1:raise ValueError(f"The package holds no file with this path: {name}"[:300] if not hits else f"The package holds this path more than once: {name}"[:300])
    if hits[0]["problem"]:raise ValueError(f"This file of the package cannot be read ({hits[0]['problem']})")
    if hits[0]["size"]>MOST_FILE:raise ValueError("This file is too large to be changed here")
    return kind,hits[0],b"".join(pack.pieces(hits[0]))
_PARTS=(".uasset",".uexp",".ubulk")
def parts_of(pack):
    """{name without its end: rows} of the assets of an Unreal package, for who asks for many of them."""
    out={}
    for r in pack.rows:
        a,_,e=studies.plain(r["path"]).rpartition(".")
        if e in ("uasset","uexp","ubulk","uptnl"):out.setdefault(a,[]).append(r)
    return out
def _unreal(path,name,pack=None,known=None):
    """{end: (path in the package, content)} of the files that make one asset of Unreal Engine, or None when the name is no such file."""
    stem,end=studies.plain(name).rpartition(".")[::2]
    if "."+end not in _PARTS:return None
    pack=pack or inside.PACKS[inside.pack_kind(path)](Path(path));out={}
    for r in pack.rows if known is None else known.get(stem,()):
        a,_,e=studies.plain(r["path"]).rpartition(".")
        if a!=stem or e not in ("uasset","uexp","ubulk","uptnl"):continue
        if e=="uptnl":raise ValueError("A texture with optional levels (.uptnl) is not handled here")
        if r["problem"] or r["size"]>MOST_FILE or "."+e in out:raise ValueError(f"A part of this asset cannot be read (.{e}: {r['problem'] or 'twice or too large'})")
        out["."+e]=(r["path"],b"".join(pack.pieces(r)))
    return out if ".uasset" in out else None
def _pixels(parts):
    """(end of the file with the texture, its content, the .ubulk)"""
    end=".uexp" if ".uexp" in parts else ".uasset";return end,parts[end][1],parts.get(".ubulk",("",b""))[1]
def _dds(b):
    """A texture as a .dds, also one that lies in a resource of REDengine or in a file of PhyreEngine."""
    return redtex.dds(cr2w.File(b)) if b[:4]==cr2w.MAGIC else phyre.dds(phyre.File(b)) if b[:4]==phyre.MAGIC else b
def _kept(old,new):
    """The file that old is, with the pixels of a .dds."""
    return bytes(redtex.put(cr2w.File(old),new)) if old[:4]==cr2w.MAGIC else bytes(phyre.put(phyre.File(old),new)) if old[:4]==phyre.MAGIC else new
def _turned(row,b):
    """Whether the first row of this texture is the bottom one of the picture."""
    return bool(row.get("flip")) or b[:4]==cr2w.MAGIC
def _grey(b):return b[84:88]==b"DX10" and struct.unpack_from("<I",b,128)[0]==61  # a .dds of one channel without blocks, which Pillow does not open
def _png(b,flip=False):
    """The largest level of a .dds as a PNG. flip: the first row of the texture is the bottom one, as in Unity."""
    from PIL import Image
    is_=assets.dds(b)
    if is_ is None or is_["format"].startswith("BC6") or is_["cube"]:raise ValueError("This texture does not fit into a PNG. Take it as dds")
    try:
        if _grey(b):
            d=dds.parse(b);x=d["levels"][0];i=Image.frombytes("L",(x["width"],x["height"]),x["data"]);out=io.BytesIO();(i.transpose(Image.Transpose.FLIP_TOP_BOTTOM) if flip else i).save(out,"PNG");return out.getvalue()
        with Image.open(io.BytesIO(b),formats=("DDS",)) as i:i.load();out=io.BytesIO();i=i if i.mode in ("L","RGB","RGBA") else i.convert("RGBA");(i.transpose(Image.Transpose.FLIP_TOP_BOTTOM) if flip else i).save(out,"PNG")
    except (OSError,NotImplementedError,ValueError) as e:raise ValueError("This texture cannot be turned into a PNG here. Take it as dds") from e
    return out.getvalue()
def _model(path,name,folder,beside,**unreal):
    """A model as a new .glb for an editor. pack-edit takes a changed .glb back."""
    kind,row,b=_one(path,name);packs=[]
    if kind=="UNITYFS" and row["path"].startswith(unity_mesh.NAME):
        pack=inside.PACKS[kind](Path(path));rows={r["path"]:r for r in pack.rows};missing=[]
        def own(texture):
            try:return _png(b"".join(pack.pieces(rows[texture])),True)
            except ValueError:missing.append(texture);return None
        out,facts=unity_mesh.to_glb(pack,row,own);return row,out,{**facts,"textures_missing":missing}
    if kind=="UNITYFS" and row["path"].startswith(unity_move.NAME):return row,*unity_move.to_glb(inside.PACKS[kind](Path(path)),row)
    if kind in ("UTOC","PAK") and row["path"].lower().endswith(".uasset"):
        shared=next((Path(p) for p in beside if Path(p).name.casefold()=="global.utoc"),None);root=inside.PACKS[kind](Path(path)).about["mount"].removeprefix("../../../");out,facts=unreal_models.to_glb(path,root+row["path"],shared=shared,content=lambda:_pixels(_unreal(path,row["path"]))[1],**unreal);return row,*_numbered(path,row["path"],out,facts)
    if any(unreal.values()):raise ValueError("The version of the engine and the names of properties are only for models of Unreal")
    if b[:8]==hkx.MARK:return row,*hkx.to_glb(b,_skeleton(path,row["path"],beside))
    if row["path"].lower().endswith(".kf") and kf.is_(b):return row,*kf.to_glb(b,_bones(path,row["path"],beside))
    red=b[:4]==cr2w.MAGIC;own=b[:4]==phyre.MAGIC
    if not red and not own and not b.startswith(b"Gamebryo File Format"):raise ValueError("This file is no model that is read here")
    for p in (path,*beside):pack=inside.PACKS[inside.pack_kind(p)](Path(p));packs.append((pack,{studies.plain(r["path"]):r for r in pack.rows if not r["problem"] and r["size"]<=64*MIB},phyre.finder(r["path"] for r in pack.rows) if own else None))
    if red and redmove.is_(b):
        want=redmove.Set(b).rig;rig=None
        for pack,rows,_ in packs if want else ():
            if r:=rows.get(studies.plain(want)) or hasattr(pack,"alias") and rows.get(studies.plain(pack.alias(want))):rig=b"".join(pack.pieces(r));break
        return row,*redmove.to_glb(b,rig)
    missing=[]
    def look(texture):
        want=studies.plain(texture)
        for pack,rows,far in packs:
            if own:want=studies.plain(far(texture) or "")
            if r:=rows.get(want) or rows.get("textures/"+want) or red and hasattr(pack,"alias") and rows.get(studies.plain(pack.alias(texture))):
                try:t=b"".join(pack.pieces(r));return _png(_dds(t),_turned(r,t))
                except ValueError:break
        missing.append(texture);return None
    if red:
        rig,told=_hung(b,packs,row["path"]);out,facts=redmesh.to_glb(b,look,rig);return row,out,{**facts,**told,"textures_missing":missing}
    out,facts=(phyre_mesh if own else nif).to_glb(b,look);return row,out,{**facts,"textures_missing":missing}
def _hung(b,packs,name,most=400):
    """The skeleton for a model of REDengine, which does not name it: the .rig that has the most of its bones. Two that fit as well but hang them in other ways say nothing."""
    names=set(redmesh.bones(b));best=(0,);ways=[];looked=0
    if len(names)<2:return None,{}
    for pack,rows,_ in packs:
        # Those that lie nearer to the model come first, for a game has hundreds of them.
        for p in sorted((p for p in rows if p.endswith(".rig") and rows[p]["size"]<=4*MIB),key=lambda p:(-len(os.path.commonprefix((p,studies.plain(name)))),p))[:most-looked]:
            looked+=1
            try:rig=redmove.skeleton(b"".join(pack.pieces(rows[p])))
            except ValueError:continue
            n=len(names&{x[0] for x in rig})
            if n>1 and n>=best[0]:
                way=redmesh.hangs(sorted(names),rig)
                if n>best[0]:best=(n,p,rig);ways=[way]
                elif way not in ways:ways.append(way)
    if not ways:return None,{"skeleton":None,"note":"No .rig in these packages has its bones, so they stand side by side. Name the package with the .rig as beside"}
    if len(ways)>1:return None,{"skeleton":None,"note":f"{len(ways)} skeletons have {best[0]} of its bones and hang them in other ways, so they stand side by side"}
    return best[2],{"skeleton":best[1],"bones_found_in_it":best[0]}
def _skeleton(path,name,beside):
    """The skeleton of the character whose folder an animation lies in, out of this package or one beside it, or None."""
    plain=lambda p:p.replace("\\","/").lower();m=re.search(r"(?:^|/)(actors/[^/]+/)",plain(name))
    if m is None:return None
    last=None
    for p in (path,*beside):
        pack=inside.PACKS[inside.pack_kind(p)](Path(p));female="/female/" in plain(name)
        for r in sorted((r for r in pack.rows if not r["problem"] and r["size"]<=64*MIB and m[1] in plain(r["path"]) and re.search(r"/skeleton[^/]*\.hkx$",plain(r["path"]))),key=lambda r:("female" in plain(r["path"]))!=female):
            b=b"".join(pack.pieces(r))
            try:
                if hkx.skeletons(b):return b
            except ValueError as e:last=e
    return None
def _bones(path,name,beside):
    """The skeleton.nif nearest above the folder of a .kf, out of this package or one beside it, or None."""
    plain=lambda p:p.replace("\\","/").lower();here=plain(name).rpartition("/")[0]+"/";best=None
    for p in (path,*beside):
        pack=inside.PACKS[inside.pack_kind(p)](Path(p))
        for r in pack.rows:
            home,_,leaf=plain(r["path"]).rpartition("/")
            if leaf=="skeleton.nif" and not r["problem"] and r["size"]<=64*MIB and here.startswith(home+"/") and (best is None or len(home)>best[0]):best=(len(home),pack,r)
    return b"".join(best[1].pieces(best[2])) if best else None
def _numbered(path,name,glb,facts):
    """The .glb of a model of Unreal with the numbers of its vertices, by which it finds its way back, or why it cannot go back."""
    try:
        if "movement" in facts:
            b=_pixels(_unreal(path,name))[1]
            if ueanim.back(b,glb)[1]["state"]!="the same":raise ValueError("This movement does not come back as it was, so it is not changed")
            return glb,{**facts,"goes_back":True}
        parts={k:b for k,(_,b) in _unreal(path,name).items()}
        if any(uemesh.nanite(b) for b in parts.values()):raise ValueError(uemesh.NANITE)
        b=uemesh.number(glb,parts)
        if b is None or uemesh.put(parts,b)[0]!=parts:raise ValueError("The vertices of this model do not lie in a way that is known here")
        return b,{**facts,"goes_back":True}
    except ValueError as e:return glb,{**facts,"goes_back":False,"why_not":str(e)}
def _place(folder,row,form,b):
    leaf=re.sub(r"[^\w-]+","_",Path(row["path"].replace("\\","/")).stem).strip("_")[:100] or "arquivo";to=folder/f"{leaf}.{form}"
    try:
        with to.open("xb") as f:f.write(b)
    except FileExistsError as e:raise ValueError("This folder already has a file with this name") from e
    return {"status":"copied","path":str(to),"size":len(b),"sha256":hashlib.sha256(b).hexdigest(),"from":row["path"]}
def picture(path,name,folder,form="png",*,authorized,beside=(),engine=None,names=None):
    """One texture of a package as a new .png (its largest level) or .dds (all levels), or a model as a .glb, in a folder of the person."""
    if not authorized:raise ValueError("Explicit authorization required")
    folder=Path(folder)
    if form=="glb" and folder.is_absolute() and folder.is_dir():row,b,facts=_model(path,name,folder,beside,engine=engine,mappings=names);return {**_place(folder,row,form,b),**facts}
    if form not in ("png","dds","json") or not folder.is_absolute() or not folder.is_dir():raise ValueError("Choose png, dds, glb or json, and a folder that exists")
    _,row,b=_one(path,name)
    if form=="json":
        if b[:4]!=cr2w.MAGIC:raise ValueError("Only resources of REDengine 4 become JSON here")
        f=cr2w.File(b);return {**_place(folder,row,form,(json.dumps(cr2w.tree(f),indent=1,ensure_ascii=False)+"\n").encode()),"class":f.objects[0].type if f.objects else None,"objects":len(f.objects)}
    flip=_turned(row,b);b=_dds(b)
    if b[:4]!=b"DDS ":
        parts=_unreal(path,name)
        if parts is None:raise ValueError("This file is no texture that is read here")
        _,b,bulk=_pixels(parts);b=uetex.dds(b,bulk)
    is_=assets.dds(b)
    if is_ is None:raise ValueError("This file is no texture that is read here")
    if form=="png":b=_png(b,flip)
    return {**_place(folder,row,form,b),**{k:is_[k] for k in ("format","width","height","mips")}}
def _form(b):
    """(name in dds.py, header, DXGI number or None, the four letters) of a texture, or None when it cannot be written here."""
    code=b[84:88]
    if code==b"DX10":n=struct.unpack_from("<I",b,128)[0];return (_DXGI[n],"dx10",n,code) if n in _DXGI else None
    return (_OLD[code],"legacy",None,code) if struct.unpack_from("<I",b,80)[0]&4 and code in _OLD else None
def _slot(path,name,users):
    """What the models of this package that name the texture use it for, or None when none is read here or two do not agree."""
    said=set();want=studies.plain(name)
    for u in users[:20]:
        if u.lower().endswith(".nif"):
            try:said|={purpose.NIF.get(k) for s in nif.shapes(nif.Nif(_one(path,u)[2]))[0] for k,t in s.material().get("textures",{}).items() if studies.plain(t) in (want,want.removeprefix("textures/"))}
            except ValueError:pass
    said.discard(None);return said.pop() if len(said)==1 else None
def _said(use,row):
    """The purpose that materials of Unity agree on. The mark that Unity sets on a normal map says it too."""
    if row.get("normals"):return "normal"
    said=(use[0] if use else set())-{None};return said.pop() if len(said)==1 else None
def guess(name,form):
    """What a texture is for, from its format and its name. A guess that the person can overrule."""
    stem=Path(name.replace("\\","/")).stem.casefold()
    if form=="bc5" or stem.endswith(("_n","_normal","_msn")):return "normal"
    return "data" if form in ("bc4","r8") or stem.endswith(("_m","_s","_spec","_g","_p","_r","_l")) else "color"
def plan(path,name,*,beside=(),shared=None):
    """What there is to know before anything is changed. The study comes from memory when this package was read before."""
    path=Path(path);s=studies.study(path,shared=shared);kind,row,b=_one(path,name);is_=next((x.get("is") or {} for x in s["rows"] if studies.plain(x["path"])==studies.plain(name)),{});l=studies.links(s,beside);shown=row["path"].replace("\\","/")
    about={"format":kind,"technology_version":s["version"],"size":s["size"]};known=memory.look(about=about,limit=8)["facts"];went=memory.expect("repack","edit",size=s["size"],format=kind)
    out={"kind":"rework-plan","classification":"observed","package":{k:s[k] for k in ("package","version","files","size","sha256","from_memory","seconds")},"file":{"path":shown,"size":len(b),"sha256":hashlib.sha256(b).hexdigest(),**is_},
        "used_by":l["used_by"].get(shown,[]),"needs":[{"name":n,"here":not n in l["elsewhere"]} for n in is_.get("names",[])],"written":kind in repack.WRITES,"known":[{k:f[k] for k in ("id","state","text")} for f in known]}
    if went["runs"]:out["earlier"]={k:v for k,v in went.items() if v}
    if came:=memory.came("rework",kind).get(is_.get("what")):out["earlier_changes"]=came
    if not out["written"]:out["why_not"]=f"Packages of this kind ({kind}) are read, but not written here"+(". A new small package with only the changed files can be made (--only-changed)" if kind in repack.MAKES else "")
    if row.get("fixed"):out["written"]=False;out["why_not"]="This texture is not changed: "+row["fixed"]
    if row.get("same_size"):out["same_size"]=row["same_size"]
    if is_.get("what")=="texture" and not studies.plain(name).endswith(_PARTS):
        f=_form(b) if b[:4]==b"DDS " else None
        if b[:4] in (cr2w.MAGIC,phyre.MAGIC):
            try:f=_form(_dds(b))
            except ValueError:pass
        out["texture"]={"as":f[0],"header":f[1],"for":_swapped(row) or guess(name,f[0]),"complete_mipmaps":is_["mips"]>=max(is_["width"],is_["height"]).bit_length()} if f else {"as":None,"why":"A picture cannot be turned into this format here. A finished .dds can be put in"}
    elif parts:=_unreal(path,name):
        try:end,a,bulk=_pixels(parts);t=uetex.find(a,len(bulk));out["texture"]={"as":uetex.FORMATS[t["format"]][1],"format":t["format"],"width":t["width"],"height":t["height"],"levels":len(t["levels"]),"levels_in_ubulk":sum(x[0]=="bulk" for x in t["levels"]),"for":guess(name,uetex.FORMATS[t["format"]][1]),"why":_sizes(parts,end,a,bulk)}
        except ValueError as e:out["texture"]={"as":None,"why":str(e)}
    if "texture" in out:
        slot=_slot(path,name,out["used_by"]) if kind!="UNITYFS" else _said(inside.PACKS[kind](path).uses().get(row["path"]),row);names=purpose.sources();kin=purpose.families((x["path"] for x in s["rows"]),names);a=purpose.tell(shown,slot=slot,known=names,family=purpose.plain(shown) in kin,format=out["texture"].get("as"),engine={"BSA":"creation","BA2":"creation","UNITYFS":"unity","RDAR":"redengine"}.get(kind));out["texture"]["purpose"]={k:a[k] for k in ("purpose","trust","by","against") if a[k]}
    if not out["used_by"]:out["note"]="No file of this package names it in a way that is read here. That is no proof that nothing uses it: plugins, the game itself or another package may."
    return out
def _sizes(parts,end,b,bulk):
    try:uetex.resize(parts[".uasset"][1] if end==".uexp" else None,b,bulk,uetex.dds(b,bulk));return "The new picture needs the same width and height, or 2, 4 or more times both"
    except ValueError:return "The new picture needs the same width and height"
def small(version):
    """The form of repack for a small package beside one of this version of Unreal, or None."""
    form="pak-"+("11" if version in ("11","12","13","14","15") else version);return form if form in repack.FORMS else None
def texture(source,old,name,*,use=None,mips=None,flip=False):
    """(bytes of a .dds, facts) of a picture, in the format, the header and the marks of the texture that it replaces."""
    f=_form(old)
    if f is None:raise ValueError("A picture cannot be turned into the format of this texture here. Put in a finished .dds")
    form,header,n,code=f;use=use or guess(name,form);is_=assets.dds(old)
    if is_["cube"]:raise ValueError("This texture is a cube map. Put in a finished .dds")
    image=_picture(source,flip);full=(is_["mips"]>1 if mips is None else mips)
    if form in ("bc1","bc4","bc5","r8") and image.mode in ("RGBA","LA") and image.getextrema()[-1][0]==255:image=image.convert("RGB")
    with tempfile.TemporaryDirectory(prefix="reverseforge-") as t:
        out=Path(t)/"new.dds";facts=dds.write(image,out,kind=use,format=form,header="dx10" if header=="dx10" or dds.FORMATS[form][3] is None else "legacy",mips=full);b=bytearray(out.read_bytes())
    if header=="dx10":struct.pack_into("<I",b,128,n)
    elif b[84:88]==b"DX10":b[84:88]=code;del b[128:148]
    b=bytes(b);now=assets.dds(b)
    if now["format"]!=is_["format"]:raise ValueError("The new texture did not get the format of the old one")
    return b,{"use":use,"format":now["format"],"width":now["width"],"height":now["height"],"mips":now["mips"],"mean_error":facts["measured"]["mean_error"],"encoder":facts["encoder"]}
def _picture(p,flip=False):
    from PIL import Image
    p=Path(p)
    if is_link(p) or not p.is_file() or p.stat().st_size>MOST_FILE:raise ValueError("Expected a picture")
    with Image.open(p,formats=("PNG","TIFF","TGA","BMP")) as i:
        if max(i.size)>dds.MAX_SIDE:raise ValueError("This picture is too large")
        i.load();i=i.convert("RGBA");return i.transpose(Image.Transpose.FLIP_TOP_BOTTOM) if flip else i
def _swapped(row):return "data" if row.get("normals")=="green and alpha" else None  # a normal map of Unity whose x lies in alpha: each channel by itself
def _new(path,files,use,mips,at=None):
    """{name: new content} and what each one was and is. at: a list that holds the name and the source of the file that is worked on, for whoever wants to know which one was refused."""
    at=[] if at is None else at
    if not files:raise ValueError("Say which file of the package changes, and into what")
    new={};rows=[]
    for name,source in files.items():
        source=Path(source);at[:]=[name,source];facts={};unreal=source.suffix.lower() in (*PICTURES,".dds",".glb") and _unreal(path,name)
        if unreal:
            if is_link(source) or not source.is_file() or source.stat().st_size>MOST_FILE:raise ValueError(f"The new file is not there: {source.name}"[:300])
            for p,was,b,facts in _asset(unreal,source,name,use,mips):
                if p in new:raise ValueError("The same file of the package is named twice")
                new[p]=b;rows.append({"path":p,"what":facts.get("what","texture") if facts else "part of the asset","before":{"size":len(was),"sha256":hashlib.sha256(was).hexdigest()},"after":{"size":len(b),"sha256":hashlib.sha256(b).hexdigest()},"differs_in":{},**({"model":[facts["model"]]} if facts and "model" in facts else {"texture":facts} if facts else {"note":"changed with the rest of it" if was!=b else "unchanged, goes along so that the asset stays whole"})})
            continue
        kind,row,old=_one(path,name)
        if is_link(source) or not source.is_file() or source.stat().st_size>MOST_FILE:raise ValueError(f"The new file is not there: {source.name}"[:300])
        was=assets.one(old,{}) or {};shaped={}
        if source.suffix.lower() in PICTURES and was.get("what")=="texture":
            b,facts=texture(source,_dds(old),name,use=(use.get(name) if isinstance(use,dict) else use) or _swapped(row),mips=mips,flip=_turned(row,old))
            b=_kept(old,b)
        elif source.suffix.lower()==".glb" and old.startswith(b"Gamebryo File Format"):b,said=(kf if kf.is_(old) else nif).from_glb(old,source.read_bytes());shaped={"model":said}
        elif source.suffix.lower()==".glb" and old[:4]==cr2w.MAGIC:b,said=(redmove if redmove.is_(old) else redmesh).from_glb(old,source.read_bytes());shaped={"model":said}
        elif source.suffix.lower()==".glb" and old[:4]==phyre.MAGIC:b,said=phyre_mesh.from_glb(old,source.read_bytes());shaped={"model":said}
        elif source.suffix.lower()==".glb" and old[:8]==hkx.MARK:b,said=hkx.from_glb(old,source.read_bytes());shaped={"model":[said]}
        elif source.suffix.lower()==".glb" and kind=="UNITYFS":b,said=(unity_move if row["path"].startswith(unity_move.NAME) else unity_mesh).from_glb(inside.PACKS[kind](Path(path)),row,source.read_bytes());shaped={"model":[said]}
        elif old[:4]==cr2w.MAGIC and source.suffix.lower()==".json" and source.stat().st_size<=256*MIB and source.read_bytes()[:4]!=cr2w.MAGIC:
            f=cr2w.File(cr2w.ready(old));said=cr2w.plant(f,load_object(source,256*MIB));b=bytes(f);shaped={"values":said[:200],**({"values_more":len(said)-200} if len(said)>200 else {})}
        elif old[:4] in (cr2w.MAGIC,phyre.MAGIC) and was.get("what")=="texture" and source.suffix.lower()==".dds":b=_kept(old,source.read_bytes())
        else:b=source.read_bytes();b=cr2w.ready(b) if kind=="RDAR" and b[:4]==cr2w.MAGIC else b
        now=assets.one(b,{}) or {}
        if was.get("what")!=now.get("what"):raise ValueError(f"{name} is {was.get('what','a file of an unknown kind')}, and the new file is {now.get('what','of an unknown kind')}. Nothing was written"[:300])
        said=[k for k in ("format","width","height","mips","cube","version","stream","model","stage") if was.get(k)!=now.get(k)];lost=sorted(set(now.get("names",()))-set(was.get("names",())))
        rows.append({"path":row["path"].replace("\\","/"),"what":was.get("what") or row.get("is",{}).get("what"),"before":{"size":len(old),"sha256":hashlib.sha256(old).hexdigest()},"after":{"size":len(b),"sha256":hashlib.sha256(b).hexdigest()},"differs_in":{k:[was.get(k),now.get(k)] for k in said},**({"names_new":lost} if lost else {}),**({"texture":facts} if facts else {}),**shaped})
        if row["path"] in new:raise ValueError("The same file of the package is named twice")
        new[row["path"]]=b
    at.clear();return new,rows
def _nameless(why,at):
    """A reason without the names of the file, of its parts and of its bones: the memory is there for every project."""
    if not at:return why
    name,source=at;source=Path(source);names={studies.plain(name).rsplit("/",1)[-1],str(name),source.name}
    try:
        if source.suffix.lower()==".glb":
            for n,_ in gltf.nodes(source.read_bytes()):names|={n,gltf.plain(n)}
    except (ValueError,OSError):pass
    for n in sorted(names-{""},key=len,reverse=True):why=re.sub(rf"(?<!\w){re.escape(n)}(?!\w)","…",why)
    return why
def learn(path,*,rows=(),at=(),why=None):
    """What came of a changed model, movement or picture, for the next project with such a package: the kind of it, its size, and why it was refused. Names of files, parts and bones stay out."""
    try:
        kind=inside.pack_kind(Path(path));tell=lambda what,size,state,why=None,**x:memory.ran(tool="rework",job=what,size=size,settings=x,state=state,format=kind,why=why)
        for r in rows:
            if ("model" in r or "texture" in r) and r["what"] and r["before"]!=r["after"]:tell(r["what"],r["before"]["size"],"done",**({"built_anew":True} if any(x.get("state")=="built anew" for x in r.get("model",())) else {}))
        if not at or not Path(at[1]).is_file() or Path(at[1]).suffix.lower() not in (*PICTURES,".dds",".glb"):return
        name,source=at;glb=Path(source).suffix.lower()==".glb";parts=_unreal(path,name)
        if parts:old=_pixels(parts)[1];what=("movement" if ueanim.find(old) else "model") if glb else "texture"
        else:_,row,old=_one(path,name);what=(assets.one(old,{}) or {}).get("what") or row.get("is",{}).get("what")
        if not what:return
        tell(what,len(old),"failed",_nameless(why,at))
    except (ValueError,OSError,KeyError):pass  # what was asked for counts, and not whether it is remembered
def _asset(parts,source,name,use,mips):
    """[(path, content before, content now, facts of the texture or None)] of an asset of Unreal Engine whose texture changes. Its format stays, and its size too unless the asset is in the form of Unreal 4. A model keeps its vertices."""
    if source.suffix.lower()==".glb" and ueanim.find(_pixels(parts)[1]):
        end,b,_=_pixels(parts);grow=ueanim.Apart(parts[".uasset"][1]) if end==".uexp" else ueanim.longer;now,said=ueanim.back(b,source.read_bytes(),grow=grow);return [(p,was,now if e==end else grow.head if end==".uexp" and e==".uasset" else was,{"what":"movement","model":said} if e==end else None) for e,(p,was) in sorted(parts.items())]
    if source.suffix.lower()==".glb":
        now,said=uemesh.put({k:b for k,(_,b) in parts.items()},source.read_bytes());end=".uexp" if ".uexp" in parts else ".uasset";return [(p,was,now[e],{"what":"model","model":said} if e==end else None) for e,(p,was) in sorted(parts.items())]
    end,b,bulk=_pixels(parts);old=uetex.dds(b,bulk);is_=assets.dds(old)
    if source.suffix.lower()==".dds":new=source.read_bytes();facts={}
    else:new,facts=texture(source,old,name,use=use,mips=True if is_["mips"]>1 else False)
    size=assets.dds(new) or {};grown=(size.get("width"),size.get("height"))!=(is_["width"],is_["height"])
    if grown:
        head,a,c=uetex.resize(parts[".uasset"][1] if end==".uexp" else None,b,bulk,new);now={end:a,".ubulk":c,**({".uasset":head} if head is not None else {})};is_=assets.dds(uetex.dds(a,c))
    else:now=dict(zip((end,".ubulk"),uetex.put(b,bulk,new)))
    facts={**facts,**{k:is_[k] for k in ("format","width","height","mips")}}
    return [(p,was,now.get(e,was),facts if e==end else None) for e,(p,was) in sorted(parts.items())]
def _run(job,path,out,files,use,mips,authorized,write,shared=None):
    if not authorized:raise ValueError("Explicit authorization required")
    path=Path(path);out=Path(out).absolute();note=out.with_name(out.name+".receipt.json")
    if out.exists() or note.exists():raise ValueError("The result needs a new name: a file with this name is already there")
    if not out.parent.is_dir():raise ValueError("Choose a folder that exists")
    began=time.monotonic();made=False;at=[];kind=inside.pack_kind(path);before=studies.study(path,shared=shared);size=before["size"];mark=stream_hash(path)["sha256"] if kind=="UTOC" else before["sha256"]
    if kind not in (repack.WRITES if job=="edit" else repack.MAKES):raise ValueError(f"A package of this kind ({kind}) can be read, but not written here"+(". A new small package with only the changed files can be made" if kind in repack.MAKES else ""))
    try:
        new,rows=_new(path,files,use,mips,at);proof=write(path,out,new,before);made=True
        after=studies.study(out);l=studies.links(before)["used_by"]
        for r in rows:r["used_by"]=l.get(r["path"],[])[:50]
        want=len(before["rows"]) if job=="edit" else len(rows)
        # The list of packages that a container of Unreal carries along has no name.
        have=sum(not x["path"].startswith("(no name)/") for x in after["rows"]) if kind=="UTOC" else after["files"]
        if have!=want or stream_hash(path)["sha256"]!=mark:raise ValueError("The result is not what was asked for")
        d={"schema_version":1,"kind":"rework","job":job,"from":{"name":path.name,"size":size,"sha256":mark,"package":kind,"version":before["version"]},"to":{"name":out.name,"size":out.stat().st_size,"sha256":stream_hash(out)["sha256"],**({"with":[{"name":p.name,"size":p.stat().st_size,"sha256":stream_hash(p)["sha256"]} for p in uesmall.beside(out)[1:]]} if kind=="UTOC" else {})},"changed":rows,"checks":{**proof,"original_unchanged":True},"memory":{"before":before["from_memory"],"after":after["from_memory"]},"made":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"undo":"The old package was not changed. Put it back in the place of the new one" if job=="edit" else "Take the new archive out of the game"+(", with the two files that belong to it" if kind=="UTOC" else ""),"scope":SCOPE}
        with note.open("x",encoding="utf-8",newline="\n") as f:json.dump({**d,"sha256":digest_object(d)},f,indent=1,ensure_ascii=False);f.write("\n")
    except (ValueError,OSError) as e:
        for p in uesmall.beside(out) if kind=="UTOC" and made else [out]:p.unlink(missing_ok=True)
        _went(job,kind,size,files,began,"failed",_nameless(str(e),at));learn(path,at=at,why=str(e));raise
    _went(job,kind,size,files,began,"done");learn(path,rows=rows);return {**d,"receipt":str(note),"path":str(out),"seconds":round(time.monotonic()-began,2)}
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
    if s["package"]=="UTOC":return uesmall.make(path,out,new)
    if s["package"]=="PAK":
        # Engines read the older versions too. Version 11 is the last one that repak writes, so the last one that could be held against it byte by byte.
        if (form:=small(v)) is None:raise ValueError(f"A new package of version {v} is not written here")
        if not out.stem.endswith("_P"):raise ValueError("The name of a package that goes before the ones of the game ends with _P, for example Meu_mod_P.pak")
        return repack.make(out,new,form,mount=inside.PACKS["PAK"](path).about["mount"])
    if s["package"]=="RDAR":return repack.make(out,new,"archive-12")
    if s["package"]=="VBF":return repack.make(out,new,"vbf")
    form={"Morrowind":"bsa-morrowind","103":"bsa-103","104":"bsa-104","105":"bsa-105"}.get(v) if s["package"]=="BSA" else "ba2-1" if v=="1" else None
    if form is None:raise ValueError("A new archive of this version is not written here. edit can change the archive itself")
    if form=="ba2-1" and s["rows"] and all(x.get("is",{}).get("what")=="texture" for x in s["rows"]):form="ba2-1-textures"
    return repack.make(out,new,form)
def patch(path,out,files,*,use=None,mips=None,authorized=False):
    return _run("patch",path,out,files,use,mips,authorized,_patch)
def lay(receipt,folder):
    """The changed files of a small package as open files, in the folders that they have in the game: for a loader that reads those before the package. folder must not exist yet."""
    receipt=Path(receipt);folder=Path(folder);r=again(receipt)
    if folder.exists() or not r["result"] or not all(r["files"].values()):raise ValueError("Name a new folder, and the receipt of a package that is as it was made")
    d=load_object(receipt,16*MIB);pack=inside.PACKS[inside.pack_kind(p:=receipt.with_name(d["to"]["name"]))](p);by={x["path"].replace("\\","/"):x for x in pack.rows};rows=[]
    for x in d["changed"]:
        n,odd=inside._clean(x["path"])
        if odd or n!=x["path"].replace("\\","/"):raise ValueError("A file of this package has a path that is not written outside of it")
        rows.append((n,b"".join(pack.pieces(by[n]))))
    for n,b in rows:to=folder/n;to.parent.mkdir(parents=True,exist_ok=True);to.write_bytes(b)
    return [{"path":n,"size":len(b),"sha256":hashlib.sha256(b).hexdigest()} for n,b in rows]
def again(receipt,original=None):
    """Whether the result, and the original when it is given, are still the ones of the receipt."""
    receipt=Path(receipt);d=load_object(receipt,16*MIB)
    if d.get("kind")!="rework" or d.get("sha256")!=digest_object({k:v for k,v in d.items() if k!="sha256"}):raise ValueError("This is no whole receipt of a changed package")
    out=receipt.with_name(d["to"]["name"]);same=lambda p,x:p.is_file() and not is_link(p) and stream_hash(p)["sha256"]==x["sha256"]
    r={"result":same(out,d["to"]) and all(same(receipt.with_name(Path(x["name"]).name),x) for x in d["to"].get("with",())),"original":None if original is None else same(Path(original),d["from"])}
    if r["result"]:r["files"]={x["path"]:hashlib.sha256(_one(out,x["path"])[2]).hexdigest()==x["after"]["sha256"] for x in d["changed"]}
    return r
def carry(receipt,path,out=None,*,leave=False,authorized=False):
    """A change made before, in a newer version of the package. Without out it only says what still fits.

    A file is put in again when the new version holds exactly what lay there before the change. Where the game changed it too, our file would take that away,
    so the change stops there; leave=True goes on without those files. The parts of one asset of Unreal Engine go together or not at all."""
    receipt=Path(receipt);path=Path(path)
    if again(receipt)["result"] is not True:raise ValueError("The changed package of this receipt is not there any more, or was changed since")
    d=load_object(receipt,16*MIB);kind=inside.pack_kind(path);made=receipt.with_name(d["to"]["name"]);rows=[]
    if kind!=d["from"]["package"]:raise ValueError(f"The receipt is about a package of the kind {d['from']['package']}, and this is {kind}")
    if stream_hash(path)["sha256"] in (d["from"]["sha256"],d["to"]["sha256"]):raise ValueError("This is the package of the receipt itself, not a newer version")
    pack=inside.PACKS[kind](path);have={}
    for r in pack.rows:have.setdefault(studies.plain(r["path"]),[]).append(r)
    for x in d["changed"]:
        hits=have.get(studies.plain(x["path"]),[]);now=None
        if len(hits)==1 and not hits[0]["problem"]:
            h=hashlib.sha256()
            for b in pack.pieces(hits[0]):h.update(b)
            now=h.hexdigest()
        rows.append({"path":x["path"],"what":x["what"],"state":"gone" if not hits else "cannot be read" if now is None else "same" if now==x["before"]["sha256"] else "already there" if now==x["after"]["sha256"] else "changed since"})
    whole=lambda p:studies.plain(p).rpartition(".")[0] if p.lower().endswith(_PARTS) else studies.plain(p)
    bad={whole(x["path"]) for x in rows if x["state"] not in ("same","already there")};fits=[]
    for x in rows:
        if x["state"]=="same" and whole(x["path"]) in bad:x["state"]="same, but another part of it is not"
        elif x["state"]=="same" or x["state"]=="already there" and whole(x["path"]) not in bad and x["path"].lower().endswith(_PARTS):fits.append(x["path"])
    said={"kind":"rework-carry","from":d["from"],"new_version":{"name":path.name,"size":path.stat().st_size},"files":rows,"fits":len(fits),"left":sum(whole(x["path"]) in bad for x in rows)}
    if out is None:return {**said,"status":"looked"}
    if not authorized:raise ValueError("Explicit authorization required")
    if not fits:raise ValueError("Nothing of the change can be carried over: "+", ".join(sorted({x["state"] for x in rows})))
    if bad and not leave:raise ValueError("The new version changed, lost or hides files under this change: "+", ".join(x["path"] for x in rows if x["state"] not in ("same","already there"))[:600]+". Look at them first, or leave them out")
    with tempfile.TemporaryDirectory(prefix="reverseforge-") as t:
        files={}
        for i,n in enumerate(fits):p=Path(t)/f"{i}{Path(n).suffix}";p.write_bytes(_one(made,n)[2]);files[n]=p
        r=(edit if d["job"]=="edit" else patch)(path,out,files,authorized=True)
    return {**said,"status":"carried","result":{k:r[k] for k in ("path","receipt","to","checks","seconds")},"scope":SCOPE}
def check(what,original=None,program=None):
    """again() for a receipt, and what another program says about the package when one is asked for: program is a path, or "" to look for it."""
    what=Path(what);receipt=what.suffix.lower()==".json"
    if not receipt and (program is None or original is not None):raise ValueError("Give the receipt of a changed package, or a package together with --witness")
    r=again(what,original) if receipt else {"package":what.name}
    if program is None:return r
    from . import witness
    d=load_object(what,16*MIB) if receipt else {"changed":[]};path=what.with_name(d["to"]["name"]) if receipt else what
    if receipt and not r["result"]:return {**r,"witness":None,"why_no_witness":"The package is not the one of the receipt"}
    w=witness.ask(path,program=program or None,names=[x["path"] for x in d["changed"]]);return {**r,"witness":w,**({} if w else {"why_no_witness":"No program for this kind of package was found (repak for PAK, retoc for UTOC, bsatool for BSA)"})}
