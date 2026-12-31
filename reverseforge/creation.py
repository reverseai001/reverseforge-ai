"""Archives of Bethesda's engines, only read: .bsa (Morrowind; Oblivion to Skyrim Special Edition, versions 103, 104 and 105) and .ba2 (Fallout 4, versions 1, 7 and 8; Starfield, 2 and 3).

Written from the public descriptions of the formats by UESP and the community. The tests of bsa-rs (0BSD, Ryan McKenzie) and mods of others are what it was held against; no code of them is here.
An index knows a file by a hash of its path. Where the names are there too, each is hashed here, and the list says whether all of them agree."""
import struct
import zlib
from pathlib import Path
from . import lz4
from .uepak import _Bytes

MIB=1024*1024;MOST_INDEX=256*MIB;MOST_FILES=2_000_000;MOST_FILE=1024*MIB
DAMAGED="The index of this archive is damaged, or newer than this reader"
_text=lambda b:b.decode("cp1252","replace")
def kind(head,size):
    """BSA, BA2 or None, from the first bytes. The one of Morrowind has no signature that others do not share, so its numbers have to fit too."""
    if head[:4]==b"BSA\0" and len(head)>=8 and struct.unpack_from("<I",head,4)[0] in (103,104,105):return "BSA"
    if head[:4]==b"BTDX":return "BA2"
    if head[:4]==b"\0\1\0\0" and len(head)>=12:
        hashes,n=struct.unpack_from("<II",head,4)
        if 0<n<=MOST_FILES and hashes>=n*14 and 12+hashes+8*n<=size:return "BSA"
    return None
def _low(s):return bytes(c+32 if 65<=c<=90 else c for c in s.replace(b"/",b"\\"))
def key3(path):
    """The hash of Morrowind, as the eight bytes of the file."""
    s=_low(path);half=len(s)//2;a=b=0
    for i,c in enumerate(s[:half]):a^=c<<(i*8&31)&0xffffffff
    for i,c in enumerate(s[half:]):
        t=c<<(i*8&31)&0xffffffff;b^=t;n=t&31;b=(b>>n|b<<32-n)&0xffffffff
    return struct.pack("<II",a,b)
def _roll(s):
    h=0
    for c in s:h=(h*0x1003f+c)&0xffffffff
    return h
def key4(name,folder=False):
    """The hash of Oblivion and later: (first number, second number). A folder has no ending of its own."""
    s=_low(name);dot=-1 if folder else s.rfind(b".");stem,end=(s,b"") if dot<0 else (s[:dot],s[dot:])
    if not stem:return 0,_roll(end)
    a=stem[-1]|(stem[-2]<<8 if len(stem)>2 else 0)|(len(stem)&255)<<16|stem[0]<<24;b=_roll(stem[1:-2])+_roll(end)
    a|={b".kf":0x80,b".nif":0x8000,b".dds":0x8080,b".wav":0x80000000}.get(end,0)
    return a,b&0xffffffff
def _crc(b):return zlib.crc32(b,0xffffffff)^0xffffffff
def key5(path):
    """The hashes of Fallout 4 and Starfield: (stem, ending, folder)."""
    s=_low(path);folder,_,name=s.rpartition(b"\\");dot=name.rfind(b".");stem,end=(name,b"") if dot<0 else (name[:dot],name[dot+1:])
    return _crc(stem),end[:4].ljust(4,b"\0"),_crc(folder)
class Bsa:
    def __init__(self,path):
        self.path=Path(path);self.agrees=None;self.rows=[]
        with self.path.open("rb") as f:
            self.size=f.seek(0,2);f.seek(0);head=f.read(36)
            if kind(head,self.size)!="BSA":raise ValueError("This is no .bsa archive that can be read here")
            if head[:4]!=b"BSA\0":return self._morrowind(f,*struct.unpack_from("<II",head,4))
            if len(head)<36:raise ValueError(DAMAGED)
            version,at,flags,folders,files,letters,names=struct.unpack_from("<7I",head,4);each=24 if version==105 else 16
            # Every folder name has its length in front, which the header does not count.
            n=folders*each+(letters+folders if flags&1 else 0)+files*16+(names if flags&2 else 0)
            if at!=36 or max(folders,files)>MOST_FILES or n>MOST_INDEX or at+n>self.size:raise ValueError(DAMAGED)
            self._index(_Bytes(f.read(n)),f,version,flags,folders,files,names,each)
    def _index(self,r,f,version,flags,folders,files,names,each):
        dirs=[r.take("<IIIIQ" if each==24 else "<IIII") for _ in range(folders)];found=[];good=True;named=bool(flags&1);xbox=">I" if flags&64 else "<I"
        turn=lambda h:struct.unpack("<I",struct.pack(xbox,h))[0]
        if sum(d[2] for d in dirs)!=files:raise ValueError(DAMAGED)
        for d in dirs:
            folder=None
            if named:folder=r.raw(r.take("<B")).split(b"\0")[0];good&=key4(folder,True)==(d[0],turn(d[1]))
            found+=[(folder,d,(*r.take("<IIII"),36+r.at-8)) for _ in range(d[2])]
        words=r.raw(names).split(b"\0") if flags&2 else [];self.packed=bool(flags&4);self.embed=version>103 and bool(flags&256);self.version=version;self.xmem=bool(flags&512)
        if flags&2 and len(words)<files:raise ValueError(DAMAGED)
        self.end=36+r.at
        for i,(folder,d,(a,c,size,at,rec)) in enumerate(found):
            name=words[i] if words else None
            if name is not None:good&=key4(name)==(a,turn(c))
            whole=folder is not None and name is not None;shown=(_text(folder)+"\\" if folder not in (None,b"",b".") else "")+_text(name) if whole else None
            self._row(f,shown or f"(no name)/{d[0]:08x}{turn(d[1]):08x}/{a:08x}{turn(c):08x}",at,size&0x3fffffff,self.packed!=bool(size&0x40000000),rec)
        self.agrees=good if words or named else None;plain=not any(x["how"] for x in self.rows)
        self.flags=flags;self.about={"version":version,"unnamed":0 if named and words else files,"compressions":[] if plain else ["XMem" if self.xmem else "LZ4" if version==105 else "Zlib"],"console":"Xbox 360" if flags&64 else None}
    def _morrowind(self,f,hashes,n):
        f.seek(12);b=f.read(min(hashes+8*n,MOST_INDEX))
        if len(b)!=hashes+8*n:raise ValueError(DAMAGED)
        start=self.end=12+len(b);self.version=256;self.packed=self.embed=self.xmem=False;good=True;names=b[n*12:hashes]
        for i in range(n):
            size,at=struct.unpack_from("<II",b,i*8);k=struct.unpack_from("<I",b,n*8+i*4)[0];end=names.find(b"\0",k)
            if k>=len(names) or end<0:raise ValueError(DAMAGED)
            good&=key3(names[k:end])==b[hashes+i*8:hashes+i*8+8];self._row(f,_text(names[k:end]),start+at,size,False,12+i*8)
        self.agrees=good;self.about={"version":"Morrowind","unnamed":0,"compressions":[],"console":None}
    def _row(self,f,name,at,size,how,rec):
        """The size of a packed file, and a name in front of the content, are only told beside the content itself."""
        why="damaged" if at+size>self.size else None;plain=size;store=[(at,size)];front=b""
        if why is None and (self.embed or how):
            f.seek(at);b=f.read(min(size,260));skip=1+b[0] if self.embed and b else 0;front=b[:skip]
            if skip>size or how and skip+4>size:why="damaged"
            else:
                at+=skip;size-=skip;plain=size
                if how:plain=struct.unpack_from("<I",b,skip)[0];at+=4;size-=4
        if why is None and how:why="unsupported" if self.xmem else "damaged" if plain>MOST_FILE else None
        self.rows.append({"path":name,"size":plain if why!="damaged" else 0,"packed":None if why=="damaged" else size,"problem":why,"named":True,"at":at,"how":how,"store":store,"rec":rec,"embed":front})
    def pieces(self,row):
        if row["problem"]:raise ValueError("This file of the archive cannot be read")
        yield from _content(self.path,row["at"],row["packed"],row["size"],row["how"] and ("frame" if self.version==105 else "zlib"))
def _content(path,at,packed,size,how):
    with path.open("rb") as f:
        f.seek(at)
        if how:
            b=f.read(packed)
            if len(b)!=packed:raise ValueError("The archive ends before this file does")
            if how=="zlib":
                d=zlib.decompressobj()
                try:out=d.decompress(b,size+1)
                except zlib.error as e:raise ValueError(lz4.BAD) from e
                if not d.eof and not (len(out)==size and not d.decompress(d.unconsumed_tail,1) and d.eof):raise ValueError(lz4.BAD)
            else:out=lz4.frame(b,size) if how=="frame" else bytes(lz4.block(b,size))
            if len(out)!=size:raise ValueError(lz4.BAD)
            yield out;return
        left=size
        while left:
            b=f.read(min(MIB,left))
            if not b:raise ValueError("The archive ends before this file does")
            left-=len(b);yield b
class Ba2:
    def __init__(self,path):
        self.path=Path(path);self.rows=[];self.agrees=None
        with self.path.open("rb") as f:
            self.size=f.seek(0,2);f.seek(0);head=f.read(36)
            if head[:4]!=b"BTDX" or len(head)<24:raise ValueError("This is no .ba2 archive")
            version,what,files,names=struct.unpack_from("<I4sIQ",head,4);start={1:24,7:24,8:24,2:32,3:36}.get(version);self.kind=_text(what)
            if start is None or files>MOST_FILES:raise ValueError(DAMAGED)
            if self.kind not in ("GNRL","DX10"):raise ValueError("This kind of .ba2 archive is not read here"+(" (textures of a PlayStation)" if self.kind=="GNMF" else ""))
            self.how="zlib"
            if version==3:
                n=struct.unpack_from("<I",head,32)[0] if len(head)==36 else None
                self.how={0:"zlib",3:"block"}.get(n)
            f.seek(start);end=names or self.size
            if not start<=end<=self.size or files*(36 if self.kind=="GNRL" else 24)>end-start:raise ValueError(DAMAGED)
            self.start=start;self.names=names;self.version=version;records=self._records(f,files,min(end,start+MOST_INDEX));self.end=f.tell();words=None
            if names:
                f.seek(names);b=f.read(MOST_INDEX);r=_Bytes(b);words=[r.raw(r.take("<H")) for _ in range(files)]
        good=True;seen={}
        for i,(own,image,parts) in enumerate(records):
            name=words[i] if words else None
            if name is not None:good&=key5(name)==own
            shown=_text(name) if name else f"(no name)/{own[2]:08x}/{own[0]:08x}.{_text(own[1].split(bytes(1))[0])}";why=None
            if any(at+(z or n)>self.size for at,z,n in parts) or sum(n for _,_,n in parts)>MOST_FILE:why="damaged"
            elif self.how is None and any(z for _,z,_ in parts):why="unsupported"
            front=b""
            if image:
                label=FORMATS.get(image[3],str(image[3]));seen[label]=seen.get(label,0)+1;front=_dds(*image)
            row={"path":shown,"size":len(front)+sum(n for _,_,n in parts) if why!="damaged" else 0,"packed":None if why=="damaged" else sum(z or n for _,z,n in parts),"problem":why,"named":True,"parts":parts,"front":front,"store":[(at,z or n) for at,z,n in parts],"rec":i}
            if image:row["image"]={"width":image[0],"height":image[1],"mips":image[2],"format":label,"cube":image[4]}
            self.rows.append(row)
        self.agrees=good if words else None;packed=any(z for _,_,p in records for _,z,_ in p)
        self.about={"version":version,"contents":"textures" if self.kind=="DX10" else "files","unnamed":0 if words else files,"compressions":[] if not packed else [{"zlib":"Zlib","block":"LZ4"}.get(self.how,"unknown")]}
        if self.kind=="DX10":self.about|={"images":seen,"form":"The archive keeps textures without the header of their .dds. The one that comes with them here is made from the index"}
    def _records(self,f,files,end):
        out=[];take=lambda n:self._some(f,n,end)
        if self.kind=="GNRL":
            b=take(files*36)
            for i in range(files):
                a,e,d,_,chunks,length,at,z,n,mark=struct.unpack_from("<I4sIBBHQIII",b,i*36)
                if chunks!=1 or length!=16 or mark!=0xbaadf00d:raise ValueError(DAMAGED)
                out.append(((a,e,d),None,[(at,z,n)]))
            return out
        for _ in range(files):
            a,e,d,_,chunks,length,high,wide,mips,form,cube,_=struct.unpack("<I4sIBBHHHBBBB",take(24));parts=[]
            if length!=24:raise ValueError(DAMAGED)
            for at,z,n,_,_,mark in struct.iter_unpack("<QIIHHI",take(chunks*24)):
                if mark!=0xbaadf00d:raise ValueError(DAMAGED)
                parts.append((at,z,n))
            out.append(((a,e,d),(wide,high,mips,form,bool(cube&1)),parts))
        return out
    def _some(self,f,n,end):
        if f.tell()+n>end:raise ValueError(DAMAGED)
        b=f.read(n)
        if len(b)!=n:raise ValueError(DAMAGED)
        return b
    def pieces(self,row):
        if row["problem"]:raise ValueError("This file of the archive cannot be read")
        if row["front"]:yield row["front"]
        for at,z,n in row["parts"]:yield from _content(self.path,at,z or n,n,z and self.how)
# The numbers of DXGI_FORMAT that textures of games use, by their public names.
FORMATS={2:"R32G32B32A32_FLOAT",10:"R16G16B16A16_FLOAT",11:"R16G16B16A16_UNORM",24:"R10G10B10A2_UNORM",26:"R11G11B10_FLOAT",28:"R8G8B8A8_UNORM",29:"R8G8B8A8_UNORM_SRGB",31:"R8G8B8A8_SNORM",34:"R16G16_FLOAT",41:"R32_FLOAT",49:"R8G8_UNORM",51:"R8G8_SNORM",54:"R16_FLOAT",56:"R16_UNORM",61:"R8_UNORM",65:"A8_UNORM",67:"R9G9B9E5_SHAREDEXP",71:"BC1_UNORM",72:"BC1_UNORM_SRGB",74:"BC2_UNORM",75:"BC2_UNORM_SRGB",77:"BC3_UNORM",78:"BC3_UNORM_SRGB",80:"BC4_UNORM",81:"BC4_SNORM",83:"BC5_UNORM",84:"BC5_SNORM",85:"B5G6R5_UNORM",86:"B5G5R5A1_UNORM",87:"B8G8R8A8_UNORM",88:"B8G8R8X8_UNORM",91:"B8G8R8A8_UNORM_SRGB",93:"B8G8R8X8_UNORM_SRGB",95:"BC6H_UF16",96:"BC6H_SF16",98:"BC7_UNORM",99:"BC7_UNORM_SRGB",115:"B4G4R4A4_UNORM"}
_BITS={2:128,10:64,11:64,34:32,41:32,49:16,51:16,54:16,56:16,61:8,65:8,85:16,86:16,115:16}
def _dds(wide,high,mips,form,cube):
    """The header of a .dds with the part that DirectX 10 added, so that every format has one way to be told."""
    small=form in (71,72,80,81);blocks=71<=form<=84 or 95<=form<=99;line=max(1,(wide+3)//4)*(8 if small else 16) if blocks else (wide*_BITS.get(form,32)+7)//8
    size=line*max(1,(high+3)//4) if blocks else line
    return b"DDS "+struct.pack("<7I44x",124,0x1007|0x20000|(0x80000 if blocks else 8),high,wide,size&0xffffffff,0,mips)+struct.pack("<II4s5I",32,4,b"DX10",0,0,0,0,0)+struct.pack("<5I",0x1000|(0x400008 if mips>1 or cube else 0),0xfe00 if cube else 0,0,0,0)+struct.pack("<5I",form,3,4 if cube else 0,1,0)
