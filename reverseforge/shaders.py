"""Which shaders a game brings, for which stage, and which material uses them, from the index that Unreal Engine 5 keeps beside the code.

    library(b)          a shader library (.ushaderbytecode of an IoStore container): maps, shaders, stages, groups and sizes
    header(b)           the header of a container: which package uses which shader maps
    survey(path)        both, joined: for each library its stages, for each material its shaders
    take(path, folder)  the shaders of one material as files, for a program that takes shaders apart (dxc -dumpbin, vkd3d-compiler)

The code itself lies in groups that are usually packed with Oodle: it only opens with the program of oodle.py. The index is not packed, so stages, sizes, variants and the material
are known although no instruction can be read. Written from the public description of the format and checked on a public project: every table has to end where the file
ends, and every number has to point inside its table. Older libraries, with the code behind the index, are named as not read."""
import struct
from collections import Counter,defaultdict
from pathlib import Path

STAGES=("vertex","mesh","amplification","pixel","geometry","compute","ray generation","ray miss","ray hit","ray callable")
MOST=64<<20
def library(b):
    """{maps: {hash: [shaders]}, shaders: [(stage, group, place in the group)], groups: [(id, shaders, plain size, packed size)]}"""
    at=4;tables=[]
    if len(b)<32 or struct.unpack_from("<I",b)[0]!=1:raise ValueError("This form of a shader library is not read here")
    for wide in (20,20,12,8,8,16,4):
        if at+4>len(b):raise ValueError("This form of a shader library is not read here")
        n=struct.unpack_from("<I",b,at)[0];at+=4
        if at+n*wide>len(b):raise ValueError("This form of a shader library is not read here")
        tables.append(b[at:at+n*wide]);at+=n*wide
    maps,names,ids,uses,codes,packs,order=tables;count=[len(t)//w for t,w in zip(tables,(20,20,12,8,8,16,4))]
    if at!=len(b) or count[0]!=count[3] or count[1]!=count[4] or count[2]!=count[5]:raise ValueError("This form of a shader library is not read here")
    order=struct.unpack(f"<{count[6]}I",order);shaders=[(x&15,x>>4&(1<<30)-1,x>>34) for x, in struct.iter_unpack("<Q",codes)];groups=[(ids[i*12:i*12+12].hex(),n,plain,packed) for i,(first,n,plain,packed) in enumerate(struct.iter_unpack("<4I",packs))]
    if any(s>=len(STAGES) or g>=len(groups) for s,g,_ in shaders) or order and max(order)>=len(shaders):raise ValueError("This shader library is damaged")
    out={}
    for i,(first,n) in enumerate(struct.iter_unpack("<II",uses)):
        if first+n>len(order):raise ValueError("This shader library is damaged")
        out[maps[i*20:i*20+20]]=order[first:first+n]
    return {"maps":out,"shaders":shaders,"groups":groups}
def header(b):
    """{number of a package: [hash of a shader map]}. Empty when this container has another form of header."""
    if b[:4]!=b"nCoI" or len(b)<24:return {}
    wide={2:24,3:16,4:16}.get(struct.unpack_from("<I",b,4)[0])  # up to version 2 an entry begins with two counts of exports
    if not wide:return {}
    n=struct.unpack_from("<I",b,16)[0];at=20+8*n
    if at+4>len(b):return {}
    size=struct.unpack_from("<I",b,at)[0];at+=4;out={}
    if at+size>len(b) or n*wide>size:return {}
    for i in range(n):
        here=at+wide*i+wide-8;count,off=struct.unpack_from("<II",b,here)
        if count and (here+off+20*count>at+size or here+off<at+wide*n):return {}
        if count:out[struct.unpack_from("<Q",b,20+8*i)[0]]=[b[here+off+20*k:here+off+20*k+20] for k in range(count)]
    return out
def _read(path):
    """(the container, [(path, library)], [what was not read], {package: maps}, {package: path})"""
    from . import inside
    path=Path(path);kind=inside.pack_kind(path)
    if kind!="UTOC":raise ValueError("Shader libraries are read in containers of Unreal Engine 5 (.utoc). In other packages, pack-assets names the shaders that lie open")
    pack=inside.PACKS[kind](path);libs=[];no=[];uses={};where={}
    for r in pack.rows:
        low=r["path"].lower();ident=pack.ids[12*r["piece"]:12*r["piece"]+12]
        if low.endswith(".ushaderbytecode"):
            try:
                if r["problem"] or r["size"]>MOST:raise ValueError(f"It cannot be read ({r['problem'] or 'too large'})")
                libs.append((r["path"],library(b"".join(pack.pieces(r)))))
            except ValueError as e:no.append({"path":r["path"],"why":str(e)})
        elif low.startswith("(no name)/") and r["size"]<MOST and not r["problem"] and low.endswith("06"):uses|=header(b"".join(pack.pieces(r)))
        elif low.endswith((".uasset",".umap")):where[struct.unpack_from("<Q",ident)[0]]=r["path"]
    return pack,libs,no,uses,where
def take(path,folder,*,find,authorized,library=None,most=200):
    """Writes the shaders of the one package whose path holds this text. Each is held against the stage that the index names."""
    from . import assets,oodle
    folder=Path(folder)
    if not authorized:raise ValueError("Explicit authorization required")
    if not folder.is_dir():raise ValueError("Choose a folder that exists")
    pack,libs,_,uses,where=_read(path);name=lambda i:where.get(i,f"(no name)/{i:016x}");hits=[i for i in uses if find.casefold() in name(i).casefold()];exact=[i for i in hits if name(i).casefold()==find.casefold()];hits=exact or hits
    if len(hits)!=1:raise ValueError("No material here has this text in its path" if not hits else f"{len(hits)} have this text in their path, such as {', '.join(sorted(map(name,hits))[:3])}. Say more of it")
    by={r["path"].split("/")[-1]:r for r in pack.rows if r["path"].startswith("(no name)/")};out=[];shut=0;left=0
    for p,lib in libs:
        leaf=p.rsplit("/",1)[-1].removesuffix(".ushaderbytecode");leaf="".join(c if c.isalnum() or c in "-_." else "_" for c in leaf)[:100]
        if library and library.casefold() not in leaf.casefold():continue
        want=sorted({i for h in uses[hits[0]] for i in lib["maps"].get(h,())});opened={};ends={}
        for i in want:
            if len(out)>=most:left+=1;continue
            stage,g,at=lib["shaders"][i];ident,_,plain,packed=lib["groups"][g]
            if g not in opened:
                r=by.get(ident);b=None
                if r and not r["problem"] and 0<plain<=MOST:
                    b=b"".join(pack.pieces(r))
                    if packed!=plain:b=oodle.unpack(b,plain) if oodle.here() else None
                opened={g:b if b and len(b)==plain else None}  # one group at a time: they can be large
            b=opened[g]
            if b is None:shut+=1;continue
            if not ends:
                for _,k,place in lib["shaders"]:ends.setdefault(k,set()).add(place)
            code=b[at:min((x for x in ends[g] if x>at),default=len(b))];start=code.find(b"DXBC",0,1024);is_=assets.shader(code)
            # What the engine writes behind the shader is left out: programs of others take it for damage.
            if is_ and start>=0:code=code[start:start+struct.unpack_from("<I",code,start+24)[0]]
            kind="spv" if is_ and is_["api"]=="Vulkan" else "bin" if not is_ else "dxil" if "DXIL" in is_["parts"] else "dxbc";to=folder/leaf/f"{i:06d}-{STAGES[stage].replace(' ','-')}.{kind}";to.parent.mkdir(exist_ok=True)
            with to.open("xb") as f:f.write(code)
            out.append({"file":to.relative_to(folder).as_posix(),"size":len(code),"stage":STAGES[stage],**({"model":is_["model"]} if is_ and "model" in is_ else {}),"agrees":bool(is_) and is_.get("stage")==("library" if STAGES[stage].startswith("ray ") else STAGES[stage])})
    if shut and not out:raise ValueError("The code of these shaders is packed with Oodle. It opens when ooz is installed on this computer: docs/PACOTES.md says how")
    return {"schema_version":1,"kind":"shaders-taken","classification":"observed","material":name(hits[0]),"files":out,"not_opened":shut,"left_out":left,"next":"dxc -dumpbin FILE for .dxil, vkd3d-compiler -x dxbc-tpf -b d3d-asm FILE for .dxbc"}
def survey(path,*,find=None,most=30):
    """What a container says about its shaders. Only the index is opened, no code."""
    pack,libs,no,uses,where=_read(path);kind="UTOC"
    rows=[];told=[];open_={r["path"].split("/")[-1] for r in pack.rows if r["path"].startswith("(no name)/") and r["path"].endswith("09") and not r["problem"] and r["size"]>1 and next(pack.pieces(r))[:1]!=b"\x8c"} if libs else set()
    count=lambda lib,which:dict(Counter(STAGES[lib["shaders"][i][0]] for i in which).most_common())
    for p,lib in libs:
        used={i for h in {h for v in uses.values() for h in v} if h in lib["maps"] for i in lib["maps"][h]}
        rows.append({"path":p,"shader_maps":len(lib["maps"]),"shaders":len(lib["shaders"]),"stages":count(lib,range(len(lib["shaders"]))),"groups":len(lib["groups"]),"groups_open":sum(g[0] in open_ for g in lib["groups"]),"bytes":sum(g[2] for g in lib["groups"]),"packed":sum(g[3] for g in lib["groups"]),"used_by_packages_here":len(used)})
    for ident,maps in uses.items():
        name=where.get(ident,f"(no name)/{ident:016x}")
        if find and find.casefold() not in name.casefold():continue
        per={p.rsplit("/",1)[-1].removesuffix(".ushaderbytecode"):{"variants":len(w),"stages":count(lib,w),"in_groups":len({lib["shaders"][i][1] for i in w})} for p,lib in libs if (w:=sorted({i for h in maps for i in lib["maps"].get(h,())}))};told.append({"path":name,"shader_maps":len(maps),"libraries":per})
    told.sort(key=lambda x:(-sum(v["variants"] for v in x["libraries"].values()),x["path"]));shared=Counter(h for v in uses.values() for h in v)
    return {"schema_version":1,"kind":"shaders","classification":"observed","package":kind,"libraries":rows,**({"not_read":no} if no else {}),"materials":told[:most],"materials_in_all":len(told),"shader_maps_shared":sum(n>1 for n in shared.values()),"scope":"Stages, variants and sizes are from the index of the engine. The code of a group that is packed with Oodle was not read, so nothing is said about what a shader computes."}
