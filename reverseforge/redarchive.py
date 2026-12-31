"""Archives of REDengine 4 (.archive of Cyberpunk 2077), only listed. Written from archives of our own that WolvenKit made; no code of it is here.

The index knows a file by the FNV-1a hash of its path (small letters, \\ between folders). A name is only there when the maker of a mod left the list of names in the archive.
Most content is packed with Oodle: WolvenKit, a program of its own, takes it out, or oodle.py when its program is installed."""
import struct
from pathlib import Path
from .uepak import _Bytes,readable
from . import oodle

MAGIC=b"RDAR";MOST_INDEX=256*1024*1024;MIB=1024*1024
def key(path):
    """The number by which the game finds a path."""
    h=0xcbf29ce484222325
    for c in path.replace("/","\\").strip("\\").lower().encode("utf-8"):h=((h^c)*0x100000001b3)&0xffffffffffffffff
    return h
class Pack:
    def __init__(self,path):
        self.path=Path(path);self.agrees=None;opens="Oodle" in readable();bad=ValueError("The index of this archive is damaged, or newer than this reader")
        with self.path.open("rb") as f:
            self.size=f.seek(0,2);f.seek(0);head=f.read(172)
            if head[:4]!=MAGIC or len(head)<44:raise ValueError("This is no archive of REDengine 4")
            version,at,n=struct.unpack_from("<IQI",head,4);told,extra=struct.unpack_from("<QI",head,32)
            if version!=12 or not 28<=n<=MOST_INDEX or at+n>self.size or told>self.size:raise bad
            f.seek(at);r=_Bytes(f.read(n));f.seek(172);more=f.read(min(extra,16*MIB)) if extra else b""
        first,_,_,files,parts,needs=r.take("<IIQIII")
        if 28+files*56+parts*16+needs*8>n:raise bad
        rows=[r.take("<QqIIIII20s") for _ in range(files)];self.parts=[r.take("<QII") for _ in range(parts)];names=self._names(more);self.rows=[];known=packed=0
        for h,_,_,a,b,_,_,_ in rows:
            name=names.get(h);known+=name is not None;why=None;own=self.parts[a:b] if a<=b<=parts and b-a<=4096 else None
            if not own or any(o+z>self.size for o,z,_ in own):why="damaged"
            elif any(z!=s for _,z,s in own):packed+=1;why=None if opens and all(z==s or z>8 and s<=oodle.MOST for _,z,s in own) else "unsupported"
            self.rows.append({"path":name or f"(no name)/{h:016x}","size":sum(s for _,_,s in own or ()),"packed":None if why=="damaged" else sum(z for _,z,_ in own),"problem":why,"named":True,"parts":own})
        self.about={"version":version,"unnamed":files-known,"compressions":["Oodle"] if packed else []}
    def alias(self,text):
        """How this list shows a path whose name the archive does not hold."""
        return f"(no name)/{key(text):016x}"
    def _names(self,b):
        """{hash: path}. Each name is held against its own hash by being hashed here, so a list that lies names nothing."""
        if len(b)<20 or b[:4]!=b"SRXL":return {}
        _,size,packed,count=struct.unpack_from("<IIII",b,4)
        if size!=packed or 20+size>len(b):return {}
        return {key(x):x for x in b[20:20+size].decode("utf-8","replace").split("\0")[:count] if x}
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
