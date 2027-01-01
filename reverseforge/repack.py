"""Packages of games written again: files inside a .bsa, .ba2 or .vbf changed, or a new archive made from a list of files.

    change(path,out,{path in the archive: new content})   everything else stays byte for byte, still packed as its maker packed it
    make(out,files,form)                                  a new archive, in the order that the engine looks for
    agree(before,after,changed)                           the written archive read again and held against the old one

The archive of the person is only read: the result is always a new file. What cannot be written here is refused before anything is written.
An archive of a game that is encrypted, or packed with a compression that is only listed, is never written."""
import bisect
import hashlib
import os
import re
import struct
import zlib
from pathlib import Path
from . import creation,lz4,vbf
from .creation import Ba2,Bsa,key3,key4,key5
from .evidence import is_link

MIB=1024*1024;MOST_BSA=2**31-1
FORMS={"bsa-103":(".bsa","Oblivion"),"bsa-104":(".bsa","Fallout 3, New Vegas and Skyrim of 2011"),"bsa-105":(".bsa","Skyrim Special Edition"),"bsa-morrowind":(".bsa","Morrowind and OpenMW"),"ba2-1":(".ba2","Fallout 4, files"),"ba2-1-textures":(".ba2","Fallout 4, textures"),"archive-12":(".archive","Cyberpunk 2077"),"vbf":(".vbf","FINAL FANTASY X/X-2 HD and XII The Zodiac Age"),
       **{f"pak-{v}":(".pak","Unreal Engine "+n) for v,n in ((3,"4.3 to 4.15"),(4,"4.16 to 4.19"),(5,"4.20"),(7,"4.21"),(8,"4.23 to 4.24"),(11,"4.27 to 5.7"))}}
WRITES=("BSA","BA2","VBF","UNITYFS","RDAR");MAKES=("BSA","BA2","VBF","PAK","UTOC","RDAR")  # a file inside changed; and a new archive
_fold=lambda s:s.replace("/","\\").casefold()

# ---- one file as an archive keeps it

def _kept(pack,row,b):
    """The new content of a row of a .bsa, in the way that its maker chose for it: the name in front, the size and the packing."""
    if row["how"]:b=struct.pack("<I",len(b))+(lz4.pack_frame(b) if pack.version==105 else zlib.compress(b,9))
    return row["embed"]+b
def _squeezed(how,b):
    z=zlib.compress(b,9) if how=="zlib" else lz4.pack(b);return z if len(z)<len(b) else None
def image(b):
    """(wide, high, mips, DXGI number, cube, place of the pixels) of a .dds, as the index of a .ba2 needs it."""
    if len(b)<128 or b[:4]!=b"DDS ":raise ValueError("This archive keeps textures: the new content has to be a .dds")
    high,wide=struct.unpack_from("<II",b,12);mips=max(1,struct.unpack_from("<I",b,28)[0]);code=b[84:88];cube=bool(struct.unpack_from("<I",b,112)[0]&0x200)
    if code==b"DX10" and len(b)>=148:n,_,misc,count,_=struct.unpack_from("<5I",b,128);cube|=bool(misc&4);at=148
    else:n={b"DXT1":71,b"DXT3":74,b"DXT5":77,b"ATI1":80,b"BC4U":80,b"ATI2":83,b"BC5U":83}.get(code);count=1;at=128
    if n is None or n not in creation.FORMATS or n>255 or count!=1:raise ValueError("A texture of this form cannot be put into a .ba2")
    if not 0<wide<65536 or not 0<high<65536 or mips>max(wide,high).bit_length():raise ValueError("The sizes of this texture are not possible")
    if at+sum(_levels(wide,high,mips,n))*(6 if cube else 1)!=len(b):raise ValueError("This .dds is shorter or longer than its header says")
    return wide,high,mips,n,cube,at
def _levels(wide,high,mips,n):
    out=[]
    for i in range(mips):
        w,h=max(1,wide>>i),max(1,high>>i);out.append(((w+3)//4)*((h+3)//4)*(8 if n in (71,72,80,81) else 16) if 71<=n<=84 or 95<=n<=99 else (w*creation._BITS.get(n,32)+7)//8*h)
    return out
def _chunks(wide,high,mips,n,cube):
    """[(first level, last level, bytes)]: large levels alone, so that the engine can load the small ones first. At most four, as the tools of the game do."""
    sizes=_levels(wide,high,mips,n)
    if cube:return [(0,mips-1,sum(sizes)*6)]
    out=[];i=0
    while i<mips-1 and len(out)<3 and min(wide>>i,high>>i)>=512:out.append((i,i,sizes[i]));i+=1
    out.append((i,mips-1,sum(sizes[i:])));return out

# ---- change

def _open(path,change=True):
    from .inside import PACKS,pack_kind
    kind=pack_kind(path)
    if kind not in (WRITES if change else MAKES):raise ValueError(f"A package of this kind ({kind}) can be read, but not written here")
    pack=PACKS[kind](path)
    if pack.agrees is False:raise ValueError("The names of this archive do not agree with its index, so it is not written again")
    return kind,pack
def _rows(pack,names):
    """{path as asked: its row}. A path has to be there exactly once."""
    by={}
    for r in pack.rows:by.setdefault(_fold(r["path"]),[]).append(r)
    out={}
    for n in names:
        hits=by.get(_fold(n),[])
        if len(hits)!=1:raise ValueError(f"The archive holds no file with this path: {n}"[:300] if not hits else f"The archive holds this path more than once: {n}"[:300])
        if hits[0]["problem"]:raise ValueError(f"This file of the archive cannot be read, so it is not changed: {n}"[:300])
        out[n]=hits[0]
    return out
def _extents(pack):
    """Every place of content once, in order. Two files may share one place, but never a part of one."""
    out=sorted({s for r in pack.rows for s in r["store"] if s[1]});
    if any(a[0]+a[1]>b[0] for a,b in zip(out,out[1:])) or any(r["problem"]=="damaged" for r in pack.rows) or out and out[0][0]<(pack.length if isinstance(pack,vbf.Pack) else pack.end):raise ValueError("Files of this archive lie over each other, so it cannot be written again safely")
    return out
def _write(path,out,start,cuts,front,tail,late=b""):
    """The old file from start on, behind a new index, with each cut (place, length, new bytes) put in. late goes in front of what begins at tail."""
    with path.open("rb") as f,out.open("xb") as g:
        g.write(front);at=start
        for a,n,b in cuts:_copy(f,g,at,a);g.write(b);at=a+n
        _copy(f,g,at,tail);g.write(late);_copy(f,g,tail,f.seek(0,2));g.flush();os.fsync(g.fileno())
def _copy(f,g,a,b):
    f.seek(a)
    while a<b:
        x=f.read(min(MIB,b-a))
        if not x:raise ValueError("The archive ends before its content does")
        g.write(x);a+=len(x)
def change(path,out,files):
    """A new archive with other content for some files. Names, order, flags and every other file stay as they are."""
    path,out=Path(path),Path(out)
    if not files:raise ValueError("Say which files change")
    if is_link(out) or out.exists():raise ValueError("The result needs a new name: a file with this name is already there")
    kind,pack=_open(path);rows=_rows(pack,files)
    if len({id(r) for r in rows.values()})!=len(rows):raise ValueError("The same file of the archive is named twice")
    if kind=="UNITYFS":
        from . import unity
        try:return unity.change(path,out,{rows[n]["path"]:b for n,b in files.items()})
        except BaseException:
            out.unlink(missing_ok=True);raise
    if kind=="RDAR":
        from . import redarchive
        try:redarchive.change(path,out,pack,{id(rows[n]):b for n,b in files.items()});return agree(path,out,files)
        except BaseException:
            out.unlink(missing_ok=True);raise
    _extents(pack);used={}
    for r in pack.rows:
        for s in r["store"]:used[s]=used.get(s,0)+1
    try:{"BSA":_change_bsa,"BA2":_change_ba2,"VBF":_change_vbf}[kind](path,out,pack,{id(rows[n]):b for n,b in files.items()},used);return agree(path,out,files)
    except BaseException:
        out.unlink(missing_ok=True);raise
def _moved(cuts):
    """old place -> new place. The start of a changed place itself does not move by its own change."""
    ats=[a for a,_,_ in cuts];sums=[0]
    for _,n,b in cuts:sums.append(sums[-1]+len(b)-n)
    return lambda at:at+sums[bisect.bisect_left(ats,at)]
def _split(new,used):
    """(cuts, the rows that keep their place). A place that another file uses too stays as it is, and the new content goes behind everything."""
    cuts=[];stay=set()
    for r,b in new:
        s=[x for x in r["store"] if x[1]]
        if s and all(used[x]==1 for x in s) and all(a[0]+a[1]==c[0] for a,c in zip(s,s[1:])):cuts.append((s[0][0],sum(x[1] for x in s),b));stay.add(id(r))
    cuts.sort(key=lambda x:x[0]);return cuts,stay
def _change_bsa(path,out,pack,files,used):
    new=[(r,_kept(pack,r,files[id(r)])) for r in pack.rows if id(r) in files]
    if any(len(b)>0x3fffffff for _,b in new):raise ValueError("A file of a .bsa cannot be larger than 1 GiB")
    cuts,stay=_split(new,used);move=_moved(cuts);end=move(pack.size);late=b"";fresh={id(r):b for r,b in new}
    with path.open("rb") as f:head=bytearray(f.read(pack.end))
    for r in pack.rows:
        (at,n),=r["store"];to=move(at)
        if (b:=fresh.get(id(r))) is not None:
            n=len(b)
            if id(r) not in stay:to=end+len(late);late+=b
        if to+n>MOST_BSA:raise ValueError("A .bsa cannot be larger than 2 GiB")
        if pack.version==256:struct.pack_into("<II",head,r["rec"],n,to-pack.end)
        else:struct.pack_into("<II",head,r["rec"],struct.unpack_from("<I",head,r["rec"])[0]&0xc0000000|n,to)
    _write(path,out,pack.end,cuts,bytes(head),pack.size,late)
def _change_ba2(path,out,pack,files,used):
    """Names lie behind the content here, so whatever goes behind everything goes in front of them. A texture of another size can need another number of parts, and then the index grows."""
    if pack.how is None:raise ValueError("This .ba2 is packed in a way that is not written here")
    textures=pack.kind=="DX10";new=[];parts={};recs=[];at=pack.start
    with path.open("rb") as f:
        head=bytearray(f.read(pack.start))
        for r in pack.rows:recs.append(bytearray(f.read(24+24*len(r["parts"]) if textures else 36)))
    for r,rec in zip(pack.rows,recs):
        if (b:=files.get(id(r))) is None:continue
        spans=[(None,len(b))]
        if textures:
            wide,high,mips,n,cube,skip=image(b);b=b[skip:];told=struct.unpack_from("<HHBB",rec,16)
            if told==(high,wide,mips,n) and bool(rec[22]&1)==cube:spans=[(struct.unpack_from("<HH",rec,40+24*k),p[2]) for k,p in enumerate(r["parts"])]
            else:spans=[((x,y),z) for x,y,z in _chunks(wide,high,mips,n,cube)]
            rec[13]=len(spans);struct.pack_into("<HHBBB",rec,16,high,wide,mips,n,rec[22]&0xfe|cube)
        done=[];k=0;packs=any(z for _,z,_ in r["parts"])
        for span,n in spans:p=b[k:k+n];k+=n;z=_squeezed(pack.how,p) if packs else None;done.append((span,p if z is None else z,0 if z is None else len(z),n))
        parts[id(r)]=done;new.append((r,b"".join(x[1] for x in done)))
    cuts,stay=_split(new,used);move=_moved(cuts);tail=pack.names or pack.size;late=b"";grow=24*sum(len(parts[id(r)])-len(r["parts"]) for r,_ in new) if textures else 0;end=move(tail)+grow
    for r,rec in zip(pack.rows,recs):
        if (mine:=parts.get(id(r))) is None:
            for k,(at,_,_) in enumerate(r["parts"]):struct.pack_into("<Q",rec,(24+24*k if textures else 16),move(at)+grow)
            continue
        if id(r) in stay:to=move(next(x[0] for x in r["store"] if x[1]))+grow
        else:to=end+len(late);late+=b"".join(x[1] for x in mine)
        if textures:del rec[24:]
        for span,b,z,n in mine:
            if textures:rec+=struct.pack("<QIIHHI",to,z,n,*span,0xbaadf00d)
            else:struct.pack_into("<QII",rec,16,to,z,n)
            to+=len(b)
    if pack.names:struct.pack_into("<Q",head,16,end+len(late))
    _write(path,out,pack.end,cuts,bytes(head)+b"".join(recs),tail,late)

def _change_vbf(path,out,pack,files,used):
    """Content lies in blocks of 64 KiB, and the header holds the size of each one. So the header can grow, and its MD5 behind everything is made again."""
    new=[];mine={}
    for r in pack.rows:
        if (b:=files.get(id(r))) is None:continue
        blocks=[]
        for i in range(0,len(b),vbf.BLOCK):x=b[i:i+vbf.BLOCK];z=zlib.compress(x,9);blocks.append(z if len(z)<len(x) else x)
        mine[id(r)]=blocks;new.append((r,b"".join(blocks)))
    with path.open("rb") as f:h=f.read(pack.length)
    cuts,stay=_split(new,used);move=_moved(cuts);tail=pack.end;late=b"";count=lambda n:(n+vbf.BLOCK-1)//vbf.BLOCK
    # The list of sizes gets its cuts too: a file has its sizes one behind the other, and the ones of a file that others share go to the end.
    listed=[];moved=[];at=0;ends=[]
    for r in sorted((r for r in pack.rows if id(r) in stay),key=lambda r:r["first"]):
        if r["first"]<at:raise ValueError("Files of this archive share their list of blocks, so it cannot be written again safely")
        listed+=[*pack.blocks[at:r["first"]]]+[len(b)%65536 for b in mine[id(r)]];at=r["first"]+count(r["size"]);ends.append(r["first"]);moved.append((moved[-1] if moved else 0)+len(mine[id(r)])-count(r["size"]))
    listed+=pack.blocks[at:];head=bytearray(h[:pack.length-2*len(pack.blocks)])
    for r in pack.rows:
        if id(r) in mine and id(r) not in stay:listed+=[len(b)%65536 for b in mine[id(r)]]
    grow=2*(len(listed)-len(pack.blocks));end=move(tail)+grow;behind=len(listed)-sum(len(mine[k]) for k in mine if k not in stay)
    for r in pack.rows:
        size,k=r["size"],bisect.bisect_left(ends,r["first"]);first=r["first"]+(moved[k-1] if k else 0);to=move(r["offset"])+grow
        if id(r) in mine:
            size=len(files[id(r)])
            if id(r) not in stay:first=behind;behind+=len(mine[id(r)]);to=end+len(late);late+=b"".join(mine[id(r)])
        elif not size and not pack.length<=r["offset"]<=pack.end:continue  # empty, and its entry names no real place: it stays as it is
        struct.pack_into("<I",head,r["rec"],first);struct.pack_into("<QQ",head,r["rec"]+8,size,to)
    struct.pack_into("<I",head,4,pack.length+grow);head+=struct.pack(f"<{len(listed)}H",*listed)
    _write(path,out,pack.length,cuts,bytes(head),tail,late)
    if pack.agrees:
        with out.open("r+b") as g:g.seek(-16,2);g.write(hashlib.md5(head,usedforsecurity=False).digest())

# ---- make

def make(out,files,form,*,packed=False,mount="../../../"):
    """A new archive of these files: {path in the archive: content}. The order and the hashes are the ones that the engines look for. packed: squeeze what gets smaller.
    mount: only for a .pak, the folder that its paths start from."""
    if form not in FORMS:raise ValueError("Forms that can be written: "+", ".join(FORMS))
    out=Path(out);names={}
    if is_link(out) or out.exists():raise ValueError("The result needs a new name: a file with this name is already there")
    if not files:raise ValueError("An archive needs at least one file")
    if form=="archive-12":
        from . import redarchive
        try:redarchive.make(out,files);return agree(None,out,files)
        except BaseException:
            out.unlink(missing_ok=True);raise
    if form=="vbf":return _put(out,_make_vbf(files),files)
    if form[:3]=="pak":return _make_pak(out,files,int(form[4:]),packed,mount)
    for n,b in files.items():
        x=n.replace("/","\\").strip("\\").lower()
        try:raw=x.encode("cp1252")
        except UnicodeEncodeError as e:raise ValueError(f"This name cannot be written into such an archive: {n}"[:300]) from e
        if not all(p and p not in (".","..") for p in x.split("\\")) or b"\0" in raw or len(raw)>255 or raw in names:raise ValueError(f"This name is not possible, or there twice: {n}"[:300])
        names[raw]=b
    whole=_make_morrowind(names,packed) if form=="bsa-morrowind" else _make_bsa(names,int(form[4:]),packed) if form[:3]=="bsa" else _make_ba2(names,form.endswith("textures"),packed)
    if form[:3]=="bsa" and sum(map(len,whole))>MOST_BSA:raise ValueError("A .bsa cannot be larger than 2 GiB")
    return _put(out,whole,{n.decode("cp1252"):b for n,b in names.items()})
def _make_vbf(files):
    """The paths as they are given, because the game finds a file by the MD5 of its path."""
    names=b"";hashes=[];rows=[];sizes=[];data=[];at=0;seen=set()
    for n,b in files.items():
        raw=n.replace("\\","/").encode()
        if not raw or b"\0" in raw or not all(p and p not in (".","..") for p in n.replace("\\","/").split("/")) or raw in seen:raise ValueError(f"This name is not possible, or there twice: {n}"[:300])
        seen.add(raw);hashes.append(hashlib.md5(raw,usedforsecurity=False).digest());rows.append((len(sizes),len(b),at,len(names)));names+=raw+b"\0"
        for i in range(0,len(b),vbf.BLOCK):x=b[i:i+vbf.BLOCK];z=zlib.compress(x,9);x=z if len(z)<len(x) else x;sizes.append(len(x)%65536);data.append(x);at+=len(x)
    head=16+48*len(rows)+4+len(names)+2*len(sizes);h=b"SRYK"+struct.pack("<IQ",head,len(rows))+b"".join(hashes)+b"".join(struct.pack("<IIQQQ",f,0,n,head+o,w) for f,n,o,w in rows)+struct.pack("<I",len(names)+4)+names+struct.pack(f"<{len(sizes)}H",*sizes)
    return [h,*data,hashlib.md5(h,usedforsecurity=False).digest()]
def _put(out,whole,files):
    try:
        with out.open("xb") as g:
            for b in whole:g.write(b)
            g.flush();os.fsync(g.fileno())
        return agree(None,out,files)
    except BaseException:
        out.unlink(missing_ok=True);raise
def _make_morrowind(names,packed):
    if packed:raise ValueError("The archive of Morrowind packs nothing")
    # Sorted by the hash, the first half before the second, as the games of that engine search it.
    order=sorted(names,key=lambda n:struct.unpack("<II",key3(n)));index=offs=words=b"";at=0
    for n in order:index+=struct.pack("<II",len(names[n]),at);offs+=struct.pack("<I",len(words));words+=n+b"\0";at+=len(names[n])
    return [struct.pack("<III",256,12*len(order)+len(words),len(order))+index+offs+words+b"".join(map(key3,order)),*(names[n] for n in order)]
# What an archive tells about its content, with the marks that the tool of the game sets beside it (seen in mods of others, benchmarks/samples.json).
_WHAT=((1,(b"meshes",)),(2,(b"textures",)),(4,(b"menus",b"interface")),(8,(b"sound",b"music")),(32,(b"shaders",b"shadersfx")),(64,(b"trees",)),(128,(b"fonts",)))
def _make_bsa(names,version,packed):
    folders={};kinds=0;big=lambda k:k[1]<<32|k[0]
    for n in names:
        d,_,leaf=n.rpartition(b"\\")
        if not d:raise ValueError("Every file of a .bsa lies in a folder")
        folders.setdefault(d,[]).append(leaf)
        kinds|=sum(k for k,v in _WHAT if d.split(b"\\",1)[0] in v)
    each=24 if version==105 else 16;order=[(d,sorted(folders[d],key=lambda x:big(key4(x)))) for d in sorted(folders,key=lambda x:big(key4(x,True)))]
    letters=sum(len(d)+1 for d in folders);words=b"".join(x+b"\0" for _,v in order for x in v);at=36+len(order)*each+letters+len(order)+16*len(names)+len(words);heads=blocks=b"";data=[]
    for d,v in order:
        off=36+len(order)*each+len(blocks)+len(words);heads+=struct.pack("<II",*key4(d,True))+(struct.pack("<IIQ",len(v),0,off) if each==24 else struct.pack("<II",len(v),off));blocks+=bytes([len(d)+1])+d+b"\0"
        for leaf in v:
            b=names[d+b"\\"+leaf]
            if len(b)>0x3fffff00:raise ValueError("A file of a .bsa cannot be larger than 1 GiB")
            z=struct.pack("<I",len(b))+(lz4.pack_frame(b) if version==105 else zlib.compress(b,9)) if packed else b;turn=0
            if packed and len(z)>=len(b):z=b;turn=0x40000000
            blocks+=struct.pack("<II",*key4(leaf))+struct.pack("<II",len(z)|turn,at);data.append(z);at+=len(z)
    return [b"BSA\0"+struct.pack("<8I",version,36,3|4*packed|(0x80 if kinds&1 else 0)|(0x10 if kinds&8 else 0),len(order),len(names),letters,len(words),kinds or 256)+heads+blocks+words,*data]
def _make_ba2(names,textures,packed):
    if textures and any(not n.endswith(b".dds") for n in names):raise ValueError("An archive of textures holds only .dds files")
    rows=[];size=24
    for n,b in names.items():
        a,e,d=key5(n);own=struct.pack("<I4sI",a,e,d);spans=[(None,len(b))]
        if textures:wide,high,mips,k,cube,skip=image(b);b=b[skip:];spans=[((x,y),z) for x,y,z in _chunks(wide,high,mips,k,cube)];own+=struct.pack("<BBHHHBBBB",0,len(spans),24,high,wide,mips,k,cube,8)
        else:own+=struct.pack("<BBH",0,1,16)
        parts=[];i=0
        for span,k in spans:p=b[i:i+k];i+=k;z=_squeezed("zlib",p) if packed else None;parts.append((span,p if z is None else z,0 if z is None else len(z),k))
        rows.append((own,parts));size+=len(own)+sum(24 if textures else 20 for _ in parts)
    at=size;index=b"";data=[]
    for own,parts in rows:
        index+=own
        for span,b,z,n in parts:index+=struct.pack("<QII",at,z,n)+(struct.pack("<HH",*span) if textures else b"")+struct.pack("<I",0xbaadf00d);data.append(b);at+=len(b)
    return [b"BTDX"+struct.pack("<I4sIQ",1,b"DX10" if textures else b"GNRL",len(rows),at)+index,*data,b"".join(struct.pack("<H",len(n))+n for n in names)]

def _fnv(path,seed=0):
    """The hash by which Unreal Engine finds a path since version 11: FNV-1a with 64 bits over the small letters in UTF-16."""
    h=0xcbf29ce484222325+seed&2**64-1
    for c in path.lower().encode("utf-16-le"):h=(h^c)*0x100000001b3&2**64-1
    return h
def _make_pak(out,files,version,packed,mount):
    """A .pak as Unreal Engine writes it, without compression and without a lock. An engine that asks for signed packages takes none that others made."""
    if packed:raise ValueError("A .pak is written without compression here")
    text=lambda v:struct.pack("<i",len(v)+1)+v.encode()+b"\0" if v.isascii() else struct.pack("<i",-len(v.encode("utf-16-le"))//2-1)+v.encode("utf-16-le")+b"\0\0";sha=lambda b:hashlib.sha1(b,usedforsecurity=False).digest();clean={}
    for n,b in files.items():
        x=n.replace("\\","/").strip("/")
        if not x.isprintable() or len(x)>400 or not all(p and p not in (".","..") for p in x.split("/")) or x.casefold() in {k.casefold() for k in clean}:raise ValueError(f"This name is not possible, or there twice: {n}"[:300])
        clean[x]=b
    if not re.fullmatch(r"(\.\./)*([\w .-]+/)*",mount):raise ValueError("The folder that the paths of a .pak start from is not possible")
    order=list(clean);at=0;data=[];places=[]
    for n in order:
        b=clean[n];rest=struct.pack("<QQI",len(b),len(b),0)+sha(b)+bytes(5);data+=[struct.pack("<Q",0)+rest,b];places.append((at,struct.pack("<Q",at)+rest));at+=53+len(b)
    # The content lies in the order that was given, and the index in the order of the names.
    more=b"";listed=sorted(zip(order,places))
    if version<10:index=text(mount)+struct.pack("<I",len(order))+b"".join(text(n)+e for n,(_,e) in listed)
    else:
        short=b"";found=b"";folders={"/":{}} if order else {}
        for n,(o,_) in listed:
            k=len(short);size=len(clean[n]);short+=struct.pack("<I",(o<2**32)<<31|(size<2**32)<<30|1<<29)+struct.pack("<I" if o<2**32 else "<Q",o)+struct.pack("<I" if size<2**32 else "<Q",size);found+=struct.pack("<Qi",_fnv(n),k);d,_,leaf=n.rpartition("/")
            parts=d.split("/") if d else []
            for i in range(len(parts)):folders.setdefault("/".join(parts[:i+1])+"/",{})
            folders[d+"/" if d else "/"][leaf]=k
        found=struct.pack("<I",len(order))+found+bytes(4);full=struct.pack("<I",len(folders))+b"".join(text(d)+struct.pack("<I",len(v))+b"".join(text(n)+struct.pack("<i",k) for n,k in sorted(v.items())) for d,v in sorted(folders.items()))
        head=lambda a:text(mount)+struct.pack("<IQ",len(order),0)+struct.pack("<IQQ",1,a,len(found))+sha(found)+struct.pack("<IQQ",1,a+len(found),len(full))+sha(full)+struct.pack("<I",len(short))+short+bytes(4)
        index=head(at+len(head(0)));more=found+full
    end=(bytes(16) if version>=7 else b"")+(b"\0" if version>=4 else b"")+struct.pack("<IIQQ",0x5A6F12E1,version,at,len(index))+sha(index)+(bytes(160) if version>=8 else b"")
    return _put(out,[*data,index,more,end],clean)

# ---- held against the old one

def _stored(path,row):
    """What the archive holds for a file, packed as it is. The same bytes and the same way of packing open to the same content."""
    h=hashlib.sha256(repr((row["size"],row.get("how"),[bool(z) for _,z,_ in row.get("parts",())])).encode())
    with Path(path).open("rb") as f:
        for at,n in row["store"]:
            f.seek(at)
            while n:
                b=f.read(min(MIB,n))
                if not b:raise ValueError("The archive ends before its content does")
                h.update(b);n-=len(b)
    return h.digest()
def agree(before,after,changed):
    """The written archive opened again as if it came from anybody: names against hashes, the changed files against what was wanted, every other file against the old archive."""
    _,new=_open(after,False);want={_fold(n):b for n,b in changed.items()};bad=[]
    if before is not None:
        _,old=_open(before)
        if [r["path"] for r in old.rows]!=[r["path"] for r in new.rows]:raise ValueError("The written archive does not have the same files. It was thrown away")
    for i,r in enumerate(new.rows):
        b=want.pop(_fold(r["path"]),None)
        if b is not None:
            # The header of a .dds comes out of the index of a .ba2, so there its sizes and its pixels are what has to agree.
            got=b"" if r["problem"] else b"".join(new.pieces(r));ok=not r["problem"] and (got==b or bool(r.get("front")) and image(got)[:5]==image(b)[:5] and got[image(got)[5]:]==b[image(b)[5]:])
        else:ok=before is not None and old.rows[i]["problem"]==r["problem"] and _stored(before,old.rows[i])==_stored(after,r)
        if not ok:bad.append(r["path"])
    if bad or want:raise ValueError("The written archive does not hold what it should. It was thrown away: "+", ".join((bad or list(want))[:5]))
    return {"files":len(new.rows),"changed":len(changed),"size":new.size,"names_agree":new.agrees}
