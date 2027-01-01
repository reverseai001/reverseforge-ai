"""A small container of Unreal Engine 4.25 and later (.utoc, .ucas and .pak) that holds only changed files, to lie beside the ones of the game.

Such a game finds a file by the number of its piece and not by its name, and takes the one from the container whose name ends with _P. What the engine has to know about
a package before it opens it (what it imports, which shaders it needs) stands in the container of the game: it is taken over from there. So an asset keeps
everything in front of its content, and a file its size; only a texture of Unreal Engine 5.3 and later can have another one, because its own front tells it.
The layout is the one that uestore.py reads; retoc (MIT) and packages that the tools of Epic wrote were what it was
held against. Nothing is compressed, and nothing is encrypted or signed: a game that asks for signed containers takes none that others made."""
import hashlib
import struct
from pathlib import Path
from . import blake3,repack,uetex
from .evidence import is_link
from .uestore import MAGIC,NONE,Pack

BLOCK=65536;HEAD=0x496f436e;_text=lambda v:struct.pack("<i",len(v)+1)+v.encode()+b"\0" if v.isascii() else struct.pack("<i",-len(v.encode("utf-16-le"))//2-1)+v.encode("utf-16-le")+b"\0\0"
# What a piece holds is its last byte; the numbers were given out anew with version 5 of the container.
_kinds=lambda version:{"asset":1,"bulk":(2,3),"head":6} if version>4 else {"asset":2,"bulk":(3,4),"head":10}
def beside(out):
    """The three files that make a container: the engine opens the .pak, and with it the two beside it."""
    out=Path(out);return [out,out.with_suffix(".ucas"),out.with_suffix(".pak")]
class _Header:
    """What the container of the game tells about its packages."""
    def __init__(self,b):
        u=lambda at:struct.unpack_from("<I",b,at)[0]
        try:
            self.names=b"";at=0;self.form=0
            if u(0)==HEAD:self.form=u(4);at=8
            if not 0<=self.form<=5:raise ValueError("The list of packages of this container is newer than this program")
            at+=8
            if self.form<2:at+=4
            if self.form==0:
                n=u(at);m=u(at+4+n)
                if n:raise ValueError("This container keeps names of its own, which is not written here")
                self.names=b[at:at+8+m];at+=8+m
            n=u(at);self.ids=struct.unpack_from(f"<{n}Q",b,at+4);at+=4+8*n;m=u(at);self.b=b[at+4:at+4+m];self.each={0:32,1:24,2:24}.get(self.form,16);self.first=self.each-(8 if self.form==0 else 16)
            if len(self.b)!=m or n*self.each>m or len(set(self.ids))!=n:raise ValueError("The list of packages of this container is damaged")
        except struct.error as e:raise ValueError("The list of packages of this container is damaged") from e
    def one(self,number):
        """(what stands in front of the lists, [what it imports, the hashes of its shaders])"""
        if number not in self.ids:raise ValueError("The container does not say what this package needs")
        at=self.ids.index(number)*self.each;lists=[]
        for k,size in enumerate((8,) if self.form==0 else (8,20)):
            here=at+self.first+8*k;n,off=struct.unpack_from("<II",self.b,here);x=self.b[here+off:here+off+n*size] if n else b""
            if len(x)!=n*size:raise ValueError("The list of packages of this container is damaged")
            lists.append((n,x))
        return self.b[at:at+self.first],lists
    def small(self,own,numbers):
        numbers=sorted(numbers);rows=b"";late=b""
        for i,number in enumerate(numbers):
            front,lists=self.one(number);rows+=front
            for k,(n,x) in enumerate(lists):rows+=struct.pack("<II",n,len(numbers)*self.each+len(late)-(i*self.each+self.first+8*k) if n else 0);late+=x
        out=struct.pack("<II",HEAD,self.form) if self.form else b"";out+=struct.pack("<Q",own)+(struct.pack("<I",len(numbers)) if self.form<2 else b"")+self.names
        out+=struct.pack(f"<I{len(numbers)}Q",len(numbers),*numbers)+struct.pack("<I",len(rows+late))+rows+late
        # No optional parts, no names, no other languages, no packages under a new name: the container of the game goes on saying these.
        out+=bytes({0:8,1:12}.get(self.form,20))
        if self.form==4:out+=bytes(4)
        if self.form==5:out+=struct.pack("<qqI",len(out)+16,4,0)
        return out+(bytes(-len(out)%16) if self.form<4 else b"")
def _list(b,sized):
    h=_Header(b)
    if sized and h.form==0:raise ValueError("The list of packages of this container tells how long each one is. Its files keep their size")
    return h
def _tree(names):
    """The folders with their files, as numbers of rows."""
    words={};dirs=[[NONE]*4];files=[];known={"":0};word=lambda w:words.setdefault(w,len(words))
    for i,n in enumerate(names):
        *way,leaf=n.split("/");at=0;path=""
        for w in way:
            path+=w+"/"
            if path not in known:dirs.append([word(w),NONE,dirs[at][1],NONE]);known[path]=dirs[at][1]=len(dirs)-1
            at=known[path]
        files.append((word(leaf),dirs[at][3],i));dirs[at][3]=len(files)-1
    return struct.pack("<I",len(dirs))+b"".join(struct.pack("<4I",*d) for d in dirs)+struct.pack("<I",len(files))+b"".join(struct.pack("<3I",*f) for f in files)+struct.pack("<I",len(words))+b"".join(map(_text,words))
def _length(b,version):
    """How much of an asset stands in front of its content."""
    if version<=4:return sum(struct.unpack_from("<2I",b,52))  # where the last list in front begins, and how long it is
    return struct.unpack_from("<I",b,4)[0]
def make(path,out,files):
    """files: {path in the container: content}. Returns what the written container was held against."""
    path=Path(path);out=Path(out);old=Pack(path);version=old.about["version"];kinds=_kinds(version);all_=beside(out)
    if out.suffix.lower()!=".utoc" or not out.stem.endswith("_P"):raise ValueError("The name of a container that goes before the ones of the game ends with _P, for example Meu_mod_P.utoc")
    if any(is_link(p) or p.exists() for p in all_):raise ValueError("The result needs a new name: a file with this name is already there")
    if not files:raise ValueError("A container needs at least one file")
    rows=repack._rows(old,files);pieces=[];packages=[];taken=set();sized=[]
    for n,r in rows.items():
        b=files[n];mark=old.ids[r["piece"]*12:r["piece"]*12+12];was=b"".join(old.pieces(r))
        if mark in taken:raise ValueError("The same file of the container is named twice")
        taken.add(mark)
        if mark[11]!=kinds["asset"] and mark[11] not in kinds["bulk"]:raise ValueError(f"Only assets and their .ubulk are written into a container of Unreal here: {n}"[:300])
        # Another size is possible where the list of the game tells no sizes (not in version 0 of it) and the asset itself tells them anew: a texture of Unreal Engine 5.3 and later.
        front=_length(was,version) if mark[11]==kinds["asset"] else 0
        if len(b)!=len(was) or b[:front]!=was[:front]:sized.append((r["path"],bool(front) and uetex.same_front(was,b),len(was),len(b)))
        if mark[11]==kinds["asset"]:
            if not 0<front<=len(was) or len(b)==len(was) and b[:front]!=was[:front] and not uetex.same_front(was,b):raise ValueError(f"What stands in front of the content of this asset changed, and the container of the game describes the old one: {n}"[:300])
            packages.append(struct.unpack_from("<Q",mark)[0])
        pieces.append((mark,r["path"],b))
    grown={p.rpartition(".")[0] for p,fine,*_ in sized if fine}
    for p,_,a,b in sized:
        if p.rpartition(".")[0] not in grown:raise ValueError(f"In a container of Unreal a file keeps its size, and this one had {a} bytes and has {b} now: {p}"[:300])
    own=int.from_bytes(hashlib.sha256(out.stem.casefold().encode()).digest()[:8],"little")
    if packages:
        head=[r for r in old.rows if old.ids[r["piece"]*12+11]==kinds["head"]]
        if len(head)!=1 or head[0]["problem"]:raise ValueError("The list of packages of this container cannot be read, so nothing can be written for it")
        pieces.append((struct.pack("<QHBB",own,0,0,kinds["head"]),None,_list(b"".join(old.pieces(head[0])),sized).small(own,packages)))
    ids=places=table=metas=b"";at=0
    for mark,_,b in pieces:
        ids+=mark;places+=(len(table)//12*BLOCK).to_bytes(5,"big")+len(b).to_bytes(5,"big");h=blake3.digest(b)[:20];metas+=h+(bytes(4) if version>=8 else bytes(13))
        for i in range(0,len(b),BLOCK):n=min(BLOCK,len(b)-i);table+=at.to_bytes(5,"little")+n.to_bytes(3,"little")*2+b"\0";at+=n
    named=[n for _,n,_ in pieces if n];tree=_text(old.about["mount"])+_tree(named)
    toc=MAGIC+struct.pack("<BBH9I",version,0,0,144,len(pieces),len(table)//12,12,0,32,BLOCK,len(tree),1 if version>=3 else 0)+struct.pack("<Q16sBBHIQI",own,bytes(16),8,0,0,0,2**64-1 if version>=3 else 0,0);toc+=bytes(144-len(toc))+ids+places+table+tree+metas
    try:
        for p,parts in zip(all_[:2],([toc],[b for *_,b in pieces])):
            with p.open("xb") as f:f.writelines(parts)
        beside_=path.with_suffix(".pak");known=11
        if beside_.is_file():
            from .uepak import Pack as Pak
            try:known=min(11,int(Pak(beside_).about["version"]))
            except ValueError:pass
        repack._make_pak(all_[2],{},8 if known==9 else known,False,old.about["mount"]);return agree(path,out,files)
    except BaseException:
        for p in all_:p.unlink(missing_ok=True)
        raise
def agree(before,after,files):
    """The written container opened again as if it came from anybody."""
    old,new=Pack(before),Pack(after);rows={r["path"]:r for r in new.rows if not r["path"].startswith("(no name)/")};bad=[]
    for n,r in repack._rows(old,files).items():
        x=rows.pop(r["path"],None);k=r["piece"]*12
        if x is None or x["problem"] or b"".join(new.pieces(x))!=files[n] or new.ids[x["piece"]*12:x["piece"]*12+12]!=old.ids[k:k+12]:bad.append(n)
    if bad or rows:raise ValueError("The written container does not hold what it should. It was thrown away: "+", ".join((bad or list(rows))[:5]))
    return {"files":len(files),"changed":len(files),"size":sum(p.stat().st_size for p in beside(after)),"names_agree":True,"numbers_agree":True}
