"""Archives of REDengine 4 (.archive of Cyberpunk 2077), read and written. Worked out from archives of our own that WolvenKit made and from public mods; no code of it is here.

    change(path,out,{path: content})   everything that lies in the old archive stays where it is; new content goes behind it, and then a new index
    make(out,{path: content})          a small archive that holds only these files, for archive/pc/mod of the game
What is written is not packed: an archive says for each part whether it is, and public mods hold parts that are not.

The index knows a file by the FNV-1a hash of its path (small letters, \\ between folders). A name is only there when the maker of a mod left the list of names in the archive.
Most content is packed with Oodle: WolvenKit, a program of its own, takes it out, or oodle.py when its program is installed."""
import hashlib
import os
import struct
from pathlib import Path
from .uepak import _Bytes,readable
from . import oodle

PAGE=4096;HEAD=172;MAGIC=b"RDAR";FILL=b"\xd9";MOST_INDEX=256*1024*1024;MIB=1024*1024
def key(path):
    """The number by which the game finds a path."""
    h=0xcbf29ce484222325
    for c in path.replace("/","\\").strip("\\").lower().encode("utf-8"):h=((h^c)*0x100000001b3)&0xffffffffffffffff
    return h
def number(path):
    """key(), or the number itself when a list shows a path only by it."""
    a,_,b=path.replace("\\","/").rpartition("/")
    if a=="(no name)" and len(b)==16:
        try:return int(b,16)
        except ValueError:pass
    return key(path)
def _table():
    out=[]
    for c in range(256):
        for _ in range(8):c=c>>1^(0xc96c5795d7870f42 if c&1 else 0)
        out.append(c)
    return out
_T=_table()
def check(b):
    """The number that the index holds about itself (CRC-64/XZ)."""
    c=2**64-1
    for x in b:c=_T[(c^x)&255]^c>>8
    return c^2**64-1
class Pack:
    def __init__(self,path):
        self.path=Path(path);self.agrees=None;opens="Oodle" in readable();bad=ValueError("The index of this archive is damaged, or newer than this reader")
        with self.path.open("rb") as f:
            self.size=f.seek(0,2);f.seek(0);head=f.read(172)
            if head[:4]!=MAGIC or len(head)<44:raise ValueError("This is no archive of REDengine 4")
            version,at,n=struct.unpack_from("<IQI",head,4);told,extra=struct.unpack_from("<QI",head,32)
            if version!=12 or not 28<=n<=MOST_INDEX or at+n>self.size or told>self.size:raise bad
            f.seek(at);self.index=f.read(n);r=_Bytes(self.index);self.at=at;f.seek(HEAD);more=f.read(min(extra,16*MIB)) if extra else b""
        first,_,_,files,parts,needs=r.take("<IIQIII")
        if 28+files*56+parts*16+needs*8>n:raise bad
        rows=[r.take("<QqIIIII20s") for _ in range(files)];self.parts=[r.take("<QII") for _ in range(parts)];names=self._names(more);self.rows=[];known=packed=0
        # A large index would take seconds to add up, and its rows are held against the file in any case.
        if n<=4*MIB and n>=28:self.agrees=check(self.index[16:])==struct.unpack_from("<Q",self.index,8)[0]
        self.needs=list(struct.unpack_from(f"<{needs}Q",self.index,28+files*56+parts*16));self.raw=rows
        for h,_,_,a,b,_,_,_ in rows:
            name=names.get(h);known+=name is not None;why=None;own=self.parts[a:b] if a<=b<=parts and b-a<=4096 else None
            if not own or any(o+z>self.size for o,z,_ in own):why="damaged"
            elif any(z!=s for _,z,s in own):packed+=1;why=None if opens and all(z==s or z>8 and s<=oodle.MOST for _,z,s in own) else "unsupported"
            self.rows.append({"path":name or f"(no name)/{h:016x}","size":sum(s for _,_,s in own or ()),"packed":None if why=="damaged" else sum(z for _,z,_ in own),"problem":why,"named":True,"parts":own,**({} if why=="damaged" else {"store":[(o,z) for o,z,_ in own],"how":"Oodle" if any(z!=s for _,z,s in own) else None})})
        self.about={"version":version,"unnamed":files-known,"compressions":["Oodle"] if packed else []}
    def alias(self,text):
        """How this list shows a path whose name the archive does not hold."""
        return f"(no name)/{key(text):016x}"
    def _names(self,b):
        """{hash: path}. Each name is held against its own hash by being hashed here, so a list that lies names nothing."""
        if len(b)<20 or b[:4]!=b"SRXL":return {}
        _,size,packed,count=struct.unpack_from("<IIII",b,4)
        if 20+packed>len(b) or size>16*MIB:return {}
        b=b[20:20+packed]
        if size!=packed:
            if "Oodle" not in readable():return {}
            try:b=oodle.unpack(b,size)
            except ValueError:return {}
        return {key(x):x for x in b.decode("utf-8","replace").split("\0")[:count] if x}
    def pieces(self,row):
        if row["problem"]:raise ValueError("This file of the archive cannot be read")
        with self.path.open("rb") as f:
            for at,n,plain in row["parts"]:
                f.seek(at)
                if n!=plain:
                    # In front of the content stand its name for Oodle and its size.
                    b=f.read(n)
                    if len(b)!=n or b[:4]!=b"KARK" or struct.unpack_from("<I",b,4)[0]!=plain:raise ValueError("A part of this file is damaged")
                    yield oodle.unpack(b[8:],plain);continue
                while n:
                    b=f.read(min(MIB,n))
                    if not b:raise ValueError("The archive ends before this file does")
                    n-=len(b);yield b
# ---- written
def split(b):
    """(the parts that an archive keeps of a file: a resource without its buffers, then each buffer, or anything else whole; the numbers of the files that have to be there with it)"""
    if b[:4]!=b"CR2W":return [b],[]
    from . import cr2w
    f=cr2w.File(b);parts=f.parts()
    if len(parts)!=len(f.buffers)+1 or b"".join(parts)!=b:raise ValueError("This resource of REDengine does not come back as it is, so it is not put into an archive")
    return parts,[key(u) for u,_,flags in f.uses if not flags&4 and u]
def _index(rows,parts,needs):
    body=struct.pack("<III",len(rows),len(parts),len(needs))+b"".join(struct.pack("<QqIIIII20s",*r) for r in rows)+b"".join(struct.pack("<QII",*p) for p in parts)+struct.pack(f"<{len(needs)}Q",*needs)
    return struct.pack("<IIQ",8,len(body)+8,check(body))+body
def _late(at):return at+-at%PAGE
def _head(at,n,end,names):return MAGIC+struct.pack("<IQIQIQI",12,at,n,0,0,end,names)
def _row(h,time,parts,first,at,needs,content):
    """(row of the index, its parts) for content that begins at at."""
    own=[]
    for p in parts:
        if len(p)>=2**32:raise ValueError("A part of a file of an .archive cannot be larger than 4 GiB")
        own.append((at,len(p),len(p)));at+=len(p)
    return (h,time,max(0,len(parts)-2),first,first+len(parts),*needs,hashlib.sha1(content,usedforsecurity=False).digest()),own
def make(out,files):
    """A new archive. Its names go along, so that other programs can list it."""
    names={}
    for n in files:
        if names.setdefault(number(n),n)!=n:raise ValueError("The same file of the archive is named twice")
    text="".join(n.replace("/","\\").strip("\\").lower()+"\0" for _,n in sorted(names.items()) if not n.startswith("(no name)/")).encode("utf-8");count=text.count(b"\0")
    front=b"SRXL"+struct.pack("<IIII",1,len(text),len(text),count)+text if text else b"";at=HEAD+len(front);rows=[];table=[];body=[];needs=[]
    for h,n in sorted(names.items()):
        parts,more=split(files[n]);row,own=_row(h,0,parts,len(table),at,(len(needs),len(needs)+len(more)),files[n]);needs+=more;rows.append(row);table+=own;body+=parts;at+=sum(map(len,parts))
    _put(out,None,front,body,at,_index(rows,table,needs),len(front))
def change(path,out,pack,files):
    """files: {id of a row: content}."""
    with Path(path).open("rb") as f:f.seek(40);told,=struct.unpack("<I",f.read(4))
    # What lies behind the index, if anything does, stays there too.
    start=pack.at if all(o+z<=pack.at for o,z,_ in pack.parts) and _late(pack.at+len(pack.index))>=pack.size else pack.size
    rows=[];table=list(pack.parts);needs=list(pack.needs);at=start;body=[]
    for raw,r in zip(pack.raw,pack.rows):
        if (b:=files.get(id(r))) is None:rows.append(raw);continue
        parts,more=split(b);mine=raw[5:7]
        # The newer makers name no such files, and then none are named here either.
        if needs[mine[0]:mine[1]]!=more and mine[0]!=mine[1]:mine=(len(needs),len(needs)+len(more));needs+=more
        row,own=_row(raw[0],raw[1],parts,len(table),at,mine,b);rows.append(row);table+=own;body+=parts;at+=sum(map(len,parts))
    _put(out,(Path(path),start),b"",body,at,_index(rows,table,needs),told)
def _put(out,old,front,body,at,index,names):
    from .repack import _copy
    place=_late(at);end=_late(place+len(index));head=_head(place,len(index),end,names)
    with Path(out).open("xb") as g:
        if old:
            with old[0].open("rb") as f:g.write(head);_copy(f,g,len(head),old[1])
        else:g.write(head+bytes(HEAD-len(head))+front)
        g.writelines(body);g.write(FILL*(place-at)+index+FILL*(end-place-len(index)));g.flush();os.fsync(g.fileno())
