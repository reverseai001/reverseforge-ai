"""Containers of Unreal Engine 4.25 and later (.utoc with its .ucas), only read. Written from the layout that retoc (MIT, trumank) and, from version 9 on, CUE4Parse (Apache-2.0) document; no code of them is here.

The .utoc lists numbered pieces, the blocks that hold them and a tree of folders that gives names to most of them. The content is in the .ucas beside it (and _s1, _s2 ... when it is split).
What is inside is in the form that the engine loads, and not the .uasset of the editor. An encrypted container is only named as such: this reader takes no key and looks for none."""
import struct
from pathlib import Path
from .uepak import _Bytes,readable,unpack

MAGIC=b"-==--==--==--==-";MIB=1024*1024
MOST_TOC=512*MIB;MOST_FILES=4_000_000;NONE=0xffffffff
class Pack:
    def __init__(self,path):
        self.path=Path(path);self.reads=readable()
        with self.path.open("rb") as f:size=f.seek(0,2);f.seek(0);b=f.read(MOST_TOC+1)
        if b[:16]!=MAGIC or len(b)<144:raise ValueError("This is no container of Unreal Engine")
        if size>MOST_TOC:raise ValueError("The list of this container is too large to be read here")
        r=_Bytes(b,16);version=r.take("<B");r.take("<BH");head,count,blocks,each,methods,length,self.block,names,parts=r.take("<9I");r.at=80;flags=r.take("<BBH")[0];seeds,self.part,loose=r.take("<IQI")
        if not 1<=version<=12 or head!=144 or each!=12 or count>MOST_FILES or not 0<self.block<=64*MIB or length>256 or methods>64:raise ValueError("The list of this container is damaged, or newer than this reader")
        if flags&2:raise ValueError("This container is encrypted. Only who holds its key by right can read it, and ReverseForge looks for no key")
        r.at=head;ids=self.ids=r.raw(count*12);places=r.raw(count*10);r.raw(4*((seeds if version>=4 else 0)+(loose if version>=5 else 0)));self.table=r.raw(blocks*12);self.blocks=blocks
        # From 10 on, how it is encrypted has a place of its own. Only an encrypted container has anything there.
        if version>=10:r.raw(12*struct.unpack_from("<I",b,104)[0])
        self.methods=[r.raw(length).split(b"\0")[0].decode("ascii","replace") for _ in range(methods)]
        if flags&4:n=r.take("<I");r.raw(2*n+20*blocks)
        gone=r.raw(count) if version>=11 and flags&32 else b""
        tree=_Bytes(r.raw(names));self.agrees=None;self.data={};self.left=8*blocks+count
        if version<3 or self.part==0:self.part=2**64-1
        if version<3:parts=1
        if parts>4096:raise ValueError("The list of this container is damaged, or newer than this reader")
        for i in range(max(parts,1)):
            p=self.path.with_name(self.path.stem+(f"_s{i}" if i else "")+".ucas")
            if p.is_file():self.data[i]=(p,p.stat().st_size)
        named,mount=self._names(tree,count) if names else ({},"");self.rows=[];self.about={"version":version,"mount":mount[:300],"compressions":self.methods,"unnamed":count-len(named),"data":[p.name for p,_ in self.data.values()],"parts":max(parts,1),"form":"As the engine loads it, not the .uasset of the editor. No checksum of the content is read"}
        for i in range(count):
            a=int.from_bytes(places[i*10:i*10+5],"big");n=int.from_bytes(places[i*10+5:i*10+10],"big");k=ids[i*12:i*12+12].hex()
            for name in named.get(i,("(no name)/"+k,)):self.rows.append(self._row(name,a,n)|{"piece":i}|({"problem":"deleted"} if gone and gone[i]&1 else {}))
    def _names(self,t,count):
        """{number of the piece: its paths}. The tree comes from the file, so each folder and each file is visited once at most."""
        mount=t.text();bad=ValueError("The names of this container are damaged");n=t.take("<I");dirs=struct.unpack(f"<{n*4}I",t.raw(n*16));n=t.take("<I");files=struct.unpack(f"<{n*3}I",t.raw(n*12));words=[t.text() for _ in range(self._few(t.take("<I")))]
        out={};seen=set();met=set();todo=[(0,"")] if dirs else []
        while todo:
            d,above=todo.pop()
            while d!=NONE:
                if d in seen or d*4>=len(dirs):raise bad
                seen.add(d);name,child,after,f=dirs[d*4:d*4+4]
                if name!=NONE and name>=len(words):raise bad
                here=above+(words[name]+"/" if name!=NONE else "")
                if len(here)>4096:raise bad
                while f!=NONE:
                    if f in met or f*3>=len(files):raise bad
                    met.add(f);w,later,piece=files[f*3:f*3+3]
                    if w>=len(words) or piece>=count:raise bad
                    out.setdefault(piece,[]).append(here+words[w]);f=later
                if child!=NONE:todo.append((child,here))
                d=after
        return out,mount
    def _few(self,n):
        if n>MOST_FILES:raise ValueError("The names of this container are damaged")
        return n
    def _at(self,k):
        b=self.table[k*12:k*12+12];return int.from_bytes(b[:5],"little"),int.from_bytes(b[5:8],"little"),int.from_bytes(b[8:11],"little"),b[11]
    def _row(self,name,start,size):
        first=start//self.block;n=(start%self.block+size+self.block-1)//self.block if size else 0;why=None;packed=got=0
        # Pieces do not share blocks. A list where they do, again and again, would keep the reader busy for hours.
        self.left-=n
        if self.left<0:raise ValueError("The list of this container is damaged, or newer than this reader")
        if start%self.block or first+n>self.blocks:why="damaged"
        else:
            for k in range(first,first+n):
                place,z,plain,how=self._at(k);part,inner=divmod(place,self.part);packed+=z;got+=plain
                if how>len(self.methods) or not how and z<plain:why="damaged";break
                if part not in self.data:why=why or "elsewhere"
                elif inner+z>self.data[part][1]:why="damaged";break
                if how and self.methods[how-1] not in self.reads:why=why or "unsupported"
            if why!="damaged" and got<size:why="damaged"
        return {"path":name,"size":size,"packed":None if why=="damaged" else packed,"problem":why,"named":True,"first":first,"count":n}
    def pieces(self,row):
        """The content of one file, a block at a time."""
        if row["problem"]:raise ValueError("This file of the container cannot be read")
        left=row["size"]
        for k in range(row["first"],row["first"]+row["count"]):
            place,z,plain,how=self._at(k);part,inner=divmod(place,self.part)
            with self.data[part][0].open("rb") as f:f.seek(inner);b=f.read(z if how else plain)
            if how:b=unpack(b,plain,self.methods[how-1])
            if len(b)!=plain:raise ValueError("A block of this file is damaged")
            b=b[:left];left-=len(b);yield b
        if left:raise ValueError("A block of this file is damaged")
