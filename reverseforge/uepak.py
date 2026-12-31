"""Packages of Unreal Engine 4 to 6 (.pak, versions 1 to 15), only read. Written from the layout that repak (Apache-2.0 or MIT, trumank) and, for 12 to 15, CUE4Parse (Apache-2.0) document; no code of them is here.

The end of the file says where the index is. Until version 9 the index is a list of paths, each with its entry. From 10 on it is a table of folders whose files point into packed entries. From 13 on that table may be one sorted list, where a folder tells only how it differs from the one before.
An encrypted index or file is only named as such: this reader takes no key and looks for none."""
import hashlib
import struct
import zlib
from pathlib import Path
from . import lz4,oodle

MAGIC=0x5A6F12E1;MIB=1024*1024
FLAT=b"QDFP";MOST_INDEX=256*MIB;MOST_FILES=2_000_000;MOST_BLOCK=64*MIB
# (bytes behind the magic, versions, names of compressions, size of the field that picks one)
_ENDS=((44,(1,2,3,4,5,6,7),0,4),(172,(8,),4,1),(204,(8,10,11,12,13),5,4),(205,(9,),5,4),(208,(14,),5,4),(245,(15,),5,4))
_OLD=("Zlib","Gzip","Oodle")
def footer(path):
    """What the end of the file says, or None when it is no such package."""
    with Path(path).open("rb") as f:
        size=f.seek(0,2);n=min(size,245+17);f.seek(size-n);b=f.read(n)
    for back,versions,names,slot in _ENDS:
        if n<back or struct.unpack_from("<I",b,n-back)[0]!=MAGIC:continue
        version,offset,length=struct.unpack_from("<IQQ",b,n-back+4)
        if version not in versions or n<back+(17 if version>=7 else 1 if version>=4 else 0):continue
        if offset+length>size-back:continue
        at=n-back+44+(version==9);have=[b[at+i*32:at+i*32+32].split(b"\0")[0].decode("ascii","replace") for i in range(names)] or list(_OLD)
        return {"version":version,"offset":offset,"length":length,"sha1":b[n-back+24:n-back+44],"encrypted":version>=4 and b[n-back-1]!=0,"frozen":version==9 and b[n-back+44]!=0,"compressions":have,"slot":slot,"size":size,"counter":version>=15 and b[n-back+208]==2}
    return None
def readable():
    """The compressions that are read on this computer. Oodle only with a program that its owner installed (oodle.py)."""
    return ("Zlib","Gzip","LZ4",*(("Oodle",) if oodle.here() else ()))
def unpack(b,most,how):
    """One block, as Zlib, Gzip or LZ4 left it. A block that would grow beyond its size, or that does not end, is damaged."""
    if how=="LZ4":return bytes(lz4.block(b,most))
    if how=="Oodle":return oodle.unpack(b,most)
    z=zlib.decompressobj(47 if how=="Gzip" else 15)
    try:out=z.decompress(b,most+1)
    except zlib.error as e:raise ValueError(lz4.BAD) from e
    if not z.eof:raise ValueError(lz4.BAD)
    return out
class _Bytes:
    """A place in some bytes. Whatever leaves them ends in ValueError."""
    def __init__(self,b,at=0):self.b=b;self.at=at
    def take(self,fmt):
        n=struct.calcsize(fmt)
        if self.at+n>len(self.b):raise ValueError("The index of this package is damaged")
        r=struct.unpack_from(fmt,self.b,self.at);self.at+=n;return r if len(r)>1 else r[0]
    def raw(self,n):
        if n<0 or self.at+n>len(self.b):raise ValueError("The index of this package is damaged")
        r=self.b[self.at:self.at+n];self.at+=n;return r
    def text(self):
        n=self.take("<i");b=self.raw(n if n>=0 else -n*2)
        return b.split(b"\0")[0].decode("utf-8","replace") if n>=0 else b.decode("utf-16-le","replace").split("\0")[0]
class Pack:
    def __init__(self,path):
        self.path=Path(path);self.reads=readable();f=footer(path)
        if f is None:raise ValueError("This is no package of Unreal Engine 4 or 5 that can be read here (versions 1 to 15)")
        self.f=f;self.version=f["version"];self.size=f["size"]
        if f["encrypted"]:raise ValueError("The index of this package is encrypted. Only who holds its key by right can read it, and ReverseForge looks for no key")
        if f["frozen"]:raise ValueError("This package has a frozen index (version 9), which is not read here")
        b=self._part(f["offset"],f["length"]);self.agrees=hashlib.sha1(b,usedforsecurity=False).digest()==f["sha1"];r=_Bytes(b)
        mount=r.text();count=r.take("<I")
        if count>MOST_FILES:raise ValueError("The index of this package is damaged")
        self.about={"version":self.version,"mount":mount[:300],"compressions":[x for x in f["compressions"] if x]};self.rows=[]
        if self.version<10:
            for _ in range(count):name=r.text();self._row(name,self._entry(r))
        else:self._folders(r)
        if self.version>=10 and len(self.rows)!=count:self.agrees=False
    def _part(self,at,n):
        if n>MOST_INDEX or at+n>self.size:raise ValueError("The index of this package is damaged")
        with self.path.open("rb") as f:f.seek(at);b=f.read(n)
        if len(b)!=n:raise ValueError("The index of this package is damaged")
        return b
    def _entry(self,r):
        offset,packed,size=r.take("<QQQ");slot=r.take("<B" if self.f["slot"]==1 else "<I")
        if self.version==1:r.take("<Q")
        sha1=r.raw(20);blocks=None;flags=each=0
        if self.version>=3:
            if slot:
                n=r.take("<I");raw=r.raw(n*16);blocks=[struct.unpack_from("<QQ",raw,i*16) for i in range(n)]
            flags=r.take("<B");each=r.take("<I")
        return {"offset":offset,"packed":packed,"size":size,"slot":slot,"sha1":sha1,"blocks":blocks,"flags":flags,"each":each}
    def _head(self,slot,n):return 24+(1 if self.f["slot"]==1 else 4)+(8 if self.version==1 else 0)+20+(0 if self.version<3 else 5+(4+16*n if slot else 0))
    def _short(self,r):
        """An entry in the packed form of version 10 and later."""
        bits=r.take("<I");slot=bits>>23&63;locked=bits>>22&1;n=bits>>6&0xffff;each=bits&63;each=r.take("<I") if each==63 else each<<11
        far=lambda bit:r.take("<I" if bits>>bit&1 else "<Q")
        offset=far(31);size=far(30)
        # Encryption with a counter keeps its start here.
        if locked and self.f["counter"]:r.raw(12)
        packed=far(29) if slot else size;at=self._head(slot,n);blocks=None
        if n==1 and not locked:blocks=[(at,at+packed)]
        elif n:
            blocks=[]
            for _ in range(n):
                k=r.take("<I");blocks.append((at,at+k));at+=(k+15&~15) if locked else k
        return {"offset":offset,"packed":packed,"size":size,"slot":slot,"sha1":None,"blocks":blocks,"flags":locked,"each":each}
    def _folders(self,r):
        r.take("<Q")
        if r.take("<I"):r.raw(36)
        if not r.take("<I"):raise ValueError("This package keeps no names of files, only their hashes")
        at,n=r.take("<QQ");sha1=r.raw(20);b=self._part(at,n);self.agrees&=hashlib.sha1(b,usedforsecurity=False).digest()==sha1
        short=r.raw(r.take("<I"));n=r.take("<I")
        if n>MOST_FILES:raise ValueError("The index of this package is damaged")
        full=[self._entry(r) for _ in range(n)];d=_Bytes(b);seen=0
        if self.version>=13 and b[:4]==FLAT:return self._flat(d,short,full)
        for _ in range(d.take("<I")):
            folder=d.text();folder=folder[1:] if folder.startswith("/") else folder
            for _ in range(d.take("<I")):
                name=d.text();k=d.take("<i");seen+=1
                if seen>MOST_FILES:raise ValueError("The index of this package is damaged")
                self._found(folder+name,k,short,full)
    def _found(self,name,k,short,full):
        # The smallest number means that the file was taken away.
        if k==-2**31:return
        if k<0 and -k-1>=len(full):raise ValueError("The index of this package is damaged")
        self._row(name,self._short(_Bytes(short,k)) if k>=0 else dict(full[-k-1]))
    def _flat(self,d,short,full):
        bad=ValueError("The index of this package is damaged");d.at=4;dirs,files,step,dirbytes,filebytes,hashes,_=d.take("<7I")
        if max(dirs,files,hashes)>MOST_FILES or not step:raise bad
        d.raw(hashes*12+((dirs+step-1)//step+1)*4);many=lambda n:struct.unpack(f"<{n}I",d.raw(4*n))
        starts=many(dirs+1);ends=many(files+1);places=struct.unpack(f"<{files}i",d.raw(4*files));names=_Bytes(d.raw(dirbytes));words=d.raw(filebytes);folder=b""
        if starts[0] or starts[-1]!=files or any(a>b for a,b in zip(starts,starts[1:])) or any(a>b for a,b in zip(ends,ends[1:])) or ends[-1]>filebytes:raise bad
        for i in range(dirs):
            same,more=names.take("<II")
            if same>len(folder) or same+more>4096:raise bad
            folder=folder[:same]+names.raw(more);shown=folder.decode("utf-8","replace").removeprefix("/")
            for k in range(starts[i],starts[i+1]):self._found(shown+words[ends[k]:ends[k+1]].decode("utf-8","replace"),places[k],short,full)
    def _row(self,name,e):
        kinds=self.f["compressions"];how=None if not e["slot"] else kinds[e["slot"]-1] if e["slot"]<=len(kinds) else "";head=self._head(e["slot"],len(e["blocks"] or ()));why=None
        if e["flags"]&2:why="deleted"
        elif not name or e["offset"]+head+e["packed"]>self.f["offset"] or how=="" or not how and e["packed"]!=e["size"]:why="damaged"
        elif e["flags"]&1:why="password"
        elif how is not None and how not in self.reads or how and self.version<3:why="unsupported"
        elif how and (not e["blocks"] or len(e["blocks"])>1 and not 0<e["each"]<=MOST_BLOCK or len(e["blocks"])==1 and e["size"]>MOST_BLOCK or (len(e["blocks"])-1)*e["each"]>=max(e["size"],1)):why="damaged"
        self.rows.append({**e,"path":name,"how":how,"head":head,"problem":why,"named":True})
    def pieces(self,row):
        """The content of one file. The copy of the entry in front of the data has to agree, and so has the SHA-1 of what is stored."""
        if row["problem"]:raise ValueError("This file of the package cannot be read")
        with self.path.open("rb") as f:
            f.seek(row["offset"]);e=self._entry(_Bytes(f.read(row["head"])))
            if (e["packed"],e["size"],e["slot"])!=(row["packed"],row["size"],row["slot"]) or row["sha1"] not in (None,e["sha1"]):raise ValueError("The two entries of this file do not agree")
            h=hashlib.sha1(usedforsecurity=False);start=row["offset"]+row["head"]
            if not row["how"]:
                left=row["size"]
                while left:
                    b=f.read(min(MIB,left))
                    if not b:raise ValueError("The package ends before this file does")
                    h.update(b);left-=len(b);yield b
            else:
                left=row["size"];at=start
                for a,b in row["blocks"]:
                    # Until version 4 the places count from the start of the package, later from the entry.
                    if self.version>=5:a+=row["offset"];b+=row["offset"]
                    if a!=at or b<a or b>start+row["packed"]:raise ValueError("A block of this file is damaged")
                    want=left if len(row["blocks"])==1 else min(row["each"],left);raw=f.read(b-a);h.update(raw);out=unpack(raw,want,row["how"])
                    if len(out)!=want:raise ValueError("A block of this file is damaged")
                    left-=want;at=b;yield out
                if left or at!=start+row["packed"]:raise ValueError("A block of this file is damaged")
            if any(e["sha1"]) and h.digest()!=e["sha1"]:raise ValueError("The content does not agree with its SHA-1")
