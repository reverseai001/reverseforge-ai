"""VBF packages (FINAL FANTASY X/X-2 HD Remaster and XII The Zodiac Age), only read. Written from the layout that vbf-fs (BSD-3-Clause, michivi) documents; no code of it is here.

"SRYK", u32 length of the header, u64 files, MD5 of each path, 32 bytes per file (first block, 0, size, offset, name), u32 length of the names and the names, u16 per block of 64 KiB.
After the data comes the MD5 of the header. A block is zlib, or plain when its size is the one of the content; 0 is a plain block of 64 KiB."""
import hashlib
import struct
import zlib
from pathlib import Path

MAGIC=b"SRYK";BLOCK=65536;MIB=1024*1024
MOST_HEADER=256*MIB;MOST_FILES=1_000_000
class Pack:
    """The checked header of one package. Everything in it is a claim of the file, so each value is held against the size of the file before use."""
    def __init__(self,path):
        self.path=Path(path)
        with self.path.open("rb") as f:
            self.size=f.seek(0,2);f.seek(0);head=f.read(16)
            if len(head)<16 or head[:4]!=MAGIC:raise ValueError("This is no VBF package")
            length,count=struct.unpack_from("<IQ",head,4)
            if not 20<=length<=min(MOST_HEADER,self.size) or count>MOST_FILES or 16+count*48+4>length:raise ValueError("The header of this VBF package is damaged")
            f.seek(0);h=f.read(length);f.seek(max(length,self.size-16));tail=f.read(16)
        if len(h)!=length:raise ValueError("The header of this VBF package is damaged")
        self.length=length;self.agrees=len(tail)==16 and hashlib.md5(h,usedforsecurity=False).digest()==tail
        at=16+count*48;names=struct.unpack_from("<I",h,at)[0]
        if names<4 or at+names>length or (length-at-names)%2:raise ValueError("The names of this VBF package are damaged")
        text=h[at+4:at+names];self.blocks=struct.unpack_from(f"<{(length-at-names)//2}H",h,at+names)
        # Where the data ends: the MD5 behind it belongs to no file.
        self.end=self.size-16 if self.agrees else self.size;self.about={};self.rows=[]
        busy=8*len(self.blocks)
        for i in range(count):
            first,_,size,offset,name=struct.unpack_from("<IIQQQ",h,16+count*16+i*32);stop=text.find(b"\0",name) if name<len(text) else -1
            raw=text[name:stop] if stop>=0 else b"";n=(size+BLOCK-1)//BLOCK;why=None
            if not raw:why="damaged"
            elif first+n>len(self.blocks) or not length<=offset<=self.end:why="damaged"
            else:
                # Files that share blocks again and again would keep the reader busy for hours.
                busy-=n
                if busy<0:raise ValueError("The header of this VBF package is damaged")
                packed=sum(self._stored(first+k,size-k*BLOCK) for k in range(n))
                if offset+packed>self.end:why="damaged"
            # The game finds a file by the MD5 of its path, so another path than the hashed one would never be found.
            self.rows.append({"path":raw.decode("utf-8","replace"),"size":size,"packed":None if why else packed,"offset":offset,"first":first,"problem":why,"store":[] if why else [(offset,packed)],"rec":16+count*16+i*32,"named":hashlib.md5(raw,usedforsecurity=False).digest()==h[16+i*16:32+i*16]})
    def _stored(self,block,left):
        n=self.blocks[block];return n or min(BLOCK,left)
    def pieces(self,row):
        """The content of one file, a block at a time. A block that does not open to its exact size ends it with ValueError."""
        if row["problem"]:raise ValueError("This file of the package cannot be read")
        with self.path.open("rb") as f:
            f.seek(row["offset"]);left=row["size"];k=row["first"]
            while left:
                want=min(BLOCK,left);n=self._stored(k,left);b=f.read(n)
                if len(b)!=n:raise ValueError("The package ends before this file does")
                if n!=want:
                    z=zlib.decompressobj()
                    try:b=z.decompress(b,want+1)
                    except zlib.error as e:raise ValueError("A block of this file is damaged") from e
                    if len(b)!=want or not z.eof:raise ValueError("A block of this file is damaged")
                yield b;left-=want;k+=1
