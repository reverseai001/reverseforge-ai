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
            raw=text[name:stop] if stop>=0 else b"";n=(size+BLOCK-1)//BLOCK;why=cause=None;packed=0
            if not raw:cause="no name"
            elif not size:pass  # an empty file needs no place: whatever its entry says of one is never read
            elif first+n>len(self.blocks):cause="blocks beyond the list"
            elif not length<=offset<=self.end:cause="no place" if not offset else "place in the header" if offset<length else "place behind the end"
            else:
                # Files that share blocks again and again would keep the reader busy for hours.
                busy-=n
                if busy<0:raise ValueError("The header of this VBF package is damaged")
                packed=sum(self._stored(first+k,size-k*BLOCK) for k in range(n))
                if offset+packed>self.end:cause="ends behind the end"
            if cause:why="damaged"
            # The game finds a file by the MD5 of its path, so another path than the hashed one would never be found.
            self.rows.append({"path":raw.decode("utf-8","replace"),"size":size,"packed":None if why else packed,"offset":offset,"first":first,"problem":why,"cause":cause,"store":[] if why or not size else [(offset,packed)],"rec":16+count*16+i*32,"named":hashlib.md5(raw,usedforsecurity=False).digest()==h[16+i*16:32+i*16]})
    def _stored(self,block,left):
        n=self.blocks[block];return n or min(BLOCK,left)
    def pieces(self,row):
        """The content of one file, a block at a time. A block that does not open to its exact size ends it with ValueError."""
        if row["problem"]:raise ValueError("This file of the package cannot be read")
        if not row["size"]:return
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
def unread(pack,words,most=500):
    """Files of PhyreEngine with these words in their path: how many are textures that are read, and the reasons of the others. Counts only."""
    from collections import Counter
    from . import phyre
    words=words.casefold().split();rows=[r for r in pack.rows if r["path"].lower().endswith(".phyre") and all(w in r["path"].casefold() for w in words)];formats=Counter();why={}
    for r in rows[:most]:
        kind="".join(Path(r["path"]).suffixes[-2:]).lower()[:20];reason=None
        try:
            if r["problem"] or r["size"]>64*MIB:raise ValueError("It cannot be taken out of the package" if r["problem"] else "It is larger than 64 MiB")
            formats[phyre.find(phyre.File(b"".join(pack.pieces(r))))["format"]]+=1
        except (ValueError,OSError) as e:reason=str(e)[:160]
        if reason:why.setdefault(reason,Counter())[kind]+=1
    return {"found":len(rows),"looked_at":min(most,len(rows)),"textures_read":sum(formats.values()),"formats":dict(formats),"others":{k:dict(v) for k,v in why.items()}}
def odd(path,*,names=False,look=None):
    """Why files of a package cannot be read, as counts that may be shown to others: no path, unless names is asked for. The bytes of the files are not read."""
    from collections import Counter
    pack=Pack(path);bad=[r for r in pack.rows if r["problem"]];paths=Counter(r["path"].casefold() for r in pack.rows);groups={}
    with pack.path.open("rb") as f:
        for r in bad:
            f.seek(r["rec"]);first,second=struct.unpack("<II",f.read(8));n=(r["size"]+BLOCK-1)//BLOCK
            g=groups.setdefault(r["cause"],{"files":0,"types":Counter(),"sizes":Counter(),"named_by_hash":0,"second_entry_with_this_path":0,"second_number_not_zero":0,"first_block_is_last_or_beyond":0,"bytes_behind_the_end":None})
            g["files"]+=1;g["types"][Path(r["path"]).suffix.lower()[:12] or "(none)"]+=1;g["sizes"]["up to 64 KiB" if n<2 else "up to 1 MiB" if r["size"]<=MIB else "larger"]+=1;g["named_by_hash"]+=r["named"];g["second_entry_with_this_path"]+=paths[r["path"].casefold()]>1;g["second_number_not_zero"]+=second!=0;g["first_block_is_last_or_beyond"]+=first>=len(pack.blocks)
            if r["cause"] in ("place behind the end","ends behind the end"):
                over=r["offset"]-pack.end+(sum(pack._stored(first+k,r["size"]-k*BLOCK) for k in range(n)));old=g["bytes_behind_the_end"];g["bytes_behind_the_end"]=[over,over] if old is None else [min(old[0],over),max(old[1],over)]
            if names:g.setdefault("paths",[]).append(r["path"])
    empty=sum(not r["size"] for r in pack.rows)
    return {"schema_version":1,"kind":"vbf-odd","files":len(pack.rows),"empty":empty,"empty_without_a_place":sum(not r["size"] and not pack.length<=r["offset"]<=pack.end for r in pack.rows),"header_agrees":pack.agrees,"blocks":len(pack.blocks),"cannot_be_read":len(bad),**({"phyre":unread(pack,look)} if look is not None else {}),"why":{k:{a:dict(b) if isinstance(b,Counter) else b for a,b in v.items()} for k,v in groups.items()},"scope":"From the index alone. An entry without a readable place says nothing about the other files, and does not prove that the package is broken."}
