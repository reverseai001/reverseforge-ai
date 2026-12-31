"""Which shaders a game brings, for which stage, and which material uses them, from the index that Unreal Engine 5 keeps beside the code.

    library(b)          a shader library (.ushaderbytecode of an IoStore container): maps, shaders, stages, groups and sizes
    header(b)           the header of a container: which package uses which shader maps
    survey(path)        both, joined: for each library its stages, for each material its shaders

The code itself lies in groups that are usually packed with Oodle, for which there is no reader here. The index is not packed, so stages, sizes, variants and the material
are known although no instruction can be read. Written from the public description of the format and checked on a public project: every table has to end where the file
ends, and every number has to point inside its table. Older libraries, with the code behind the index, are named as not read."""
import struct
from collections import Counter,defaultdict
from pathlib import Path

STAGES=("vertex","mesh","amplification","pixel","geometry","compute","ray generation","ray miss","ray hit","ray callable")
MOST=64<<20
def library(b):
    """{maps: {hash: [shaders]}, shaders: [(stage, group)], groups: [(id, shaders, plain size, packed size)]}"""
    at=4;tables=[]
    if len(b)<32 or struct.unpack_from("<I",b)[0]!=1:raise ValueError("This form of a shader library is not read here")
    for wide in (20,20,12,8,8,16,4):
        if at+4>len(b):raise ValueError("This form of a shader library is not read here")
        n=struct.unpack_from("<I",b,at)[0];at+=4
        if at+n*wide>len(b):raise ValueError("This form of a shader library is not read here")
        tables.append(b[at:at+n*wide]);at+=n*wide
    maps,names,ids,uses,codes,packs,order=tables;count=[len(t)//w for t,w in zip(tables,(20,20,12,8,8,16,4))]
    if at!=len(b) or count[0]!=count[3] or count[1]!=count[4] or count[2]!=count[5]:raise ValueError("This form of a shader library is not read here")
    order=struct.unpack(f"<{count[6]}I",order);shaders=[(x&15,x>>4&(1<<30)-1) for x, in struct.iter_unpack("<Q",codes)];groups=[(ids[i*12:i*12+12].hex(),n,plain,packed) for i,(first,n,plain,packed) in enumerate(struct.iter_unpack("<4I",packs))]
    if any(s>=len(STAGES) or g>=len(groups) for s,g in shaders) or order and max(order)>=len(shaders):raise ValueError("This shader library is damaged")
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
def survey(path,*,find=None,most=30):
    """What a container says about its shaders. Only the index is opened, no code."""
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
