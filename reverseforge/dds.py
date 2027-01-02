"""DDS textures with embedded mipmaps: BC1, BC3, BC4, BC5, BC7 and uncompressed.

Mipmaps follow the kind of texture (see upscale.CLASSES). Pillow compresses BC1 to BC5. BC7 needs etcpak, or texconv from
DirectXTex on Windows. Only the encoder of etcpak is used: the decoder of version 0.9.15 crashes. Every written file is read again with a separate decoder and compared.
"""
import io
import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
from .evidence import is_link,read_bounded

MAX_FILE=512*1024*1024
MAX_SIDE=16384
# DXGI numbers: linear, sRGB; bytes per block or pixel; legacy name
FORMATS={"rgba8":(28,29,4,None),"r8":(61,None,1,None),"bc1":(71,72,8,b"DXT1"),"bc3":(77,78,16,b"DXT5"),"bc4":(80,None,8,None),"bc5":(83,None,16,None),"bc7":(98,99,16,None)}
_LEGACY={b"DXT1":"bc1",b"DXT5":"bc3",b"ATI1":"bc4",b"BC4U":"bc4",b"ATI2":"bc5",b"BC5U":"bc5"}
_OLD={"bc4":b"ATI1","bc5":b"ATI2"}  # older games read these marks; they are written only when the texture before had such a header
PLAIN=("rgba8","r8")  # one pixel after the other, no blocks
ENCODERS=("etcpak","texconv")
COLORS=("color","cutout","ui")
# The release of 2025-10; the hash is of the file downloaded on 2026-12-28.
TEXCONV={"url":"https://github.com/microsoft/DirectXTex/releases/download/oct2025/texconv.exe","sha256":"2cb5703c8ec81a8135bfe40ef63912c172862838f5345062515c93c3744a9f46","size":967776}

def check(kind,format,*,header="auto",encoder="etcpak"):
    if format not in FORMATS:raise ValueError("DDS formats: "+", ".join(FORMATS))
    if header not in ("auto","legacy","dx10") or encoder not in ENCODERS:raise ValueError("Header: auto, legacy or dx10. Encoder for bc7: etcpak or texconv")
    if format=="bc5" and kind not in ("normal","normal-xy"):raise ValueError("bc5 keeps only red and green; use it for normal maps")
    if format in ("bc4","r8") and kind!="data":raise ValueError(format+" keeps only one channel; use it for data")
    if header=="legacy" and FORMATS[format][3] is None and format not in _OLD:raise ValueError("Only bc1, bc3, bc4 and bc5 have a legacy header here")

# ---- mipmaps

def _linear(v):
    import numpy as np
    v=v/255;return np.where(v<=.04045,v/12.92,((v+.055)/1.055)**2.4)
def _srgb(v):
    import numpy as np
    v=np.clip(v,0,1);return 255*np.where(v<=.0031308,v*12.92,1.055*v**(1/2.4)-.055)
def _half(a):
    import numpy as np
    from PIL import Image
    h,w=a.shape[:2];size=(max(1,w//2),max(1,h//2));return np.dstack([np.asarray(Image.fromarray(a[...,c].astype(np.float32)).resize(size,Image.Resampling.BOX)) for c in range(a.shape[2])])

def mipmaps(image,kind,*,full=True):
    """All levels as RGBA bytes, largest first. Each level is made from the exact values of the one before."""
    import numpy as np
    from .upscale import CLASSES,_bytes,_cover,_fill,_vectors
    if kind not in CLASSES:raise ValueError("Choose what the texture is: "+", ".join(CLASSES))
    a=np.asarray(image.convert("RGBA"));levels=[a]
    if not full or a.shape[0]==a.shape[1]==1:return levels
    alpha=a[...,3:].astype(np.float32);share=float((alpha>=128).mean())
    if kind in COLORS:rgb=_linear((_fill(a[...,:3],a[...,3]) if kind=="cutout" else a[...,:3]).astype(np.float32))
    elif kind in ("normal","normal-xy"):rgb=_vectors(a,kind=="normal-xy")[0]
    else:rgb=a[...,:3].astype(np.float32)
    blue=a[...,2:3].astype(np.float32)
    while max(rgb.shape[:2])>1:
        if kind=="cutout":
            # Visible pixels count more, so that hidden colors do not leak into the smaller levels.
            weight=np.maximum(alpha,.5);rgb=_half(rgb*weight)/_half(weight)
        else:rgb=_half(rgb)
        alpha,blue=_half(alpha),_half(blue);out=rgb;b=alpha
        if kind in COLORS:out=_srgb(rgb)
        elif kind in ("normal","normal-xy"):
            length=np.sqrt((rgb**2).sum(-1,keepdims=True));out=(np.where(length<1e-3,np.float32([0,0,1]),rgb/np.maximum(length,1e-3))+1)*127.5
            if kind=="normal-xy":out=np.dstack([out[...,:2],blue])
        if kind=="cutout":b=_cover(alpha,share)
        levels.append(_bytes(np.dstack([out,b])))
    return levels

# ---- blocks

def _padded(a):
    """Blocks are 4 by 4 pixels; smaller levels repeat their last row and column."""
    import numpy as np
    h,w=a.shape[:2];return np.pad(a,((0,-h%4),(0,-w%4),(0,0)),mode="edge")
def _strip(raw):return raw[148:] if raw[84:88]==b"DX10" else raw[128:]

def _values(channel,rows=256):
    """One channel as BC4 blocks: also the alpha of BC3, and each half of BC5. The writer of Pillow uses six of the eight steps and chooses them
    badly, which costs three to five times the error (docs/BENCHMARK.md, 44). Here the two ends are the smallest and the largest value with six steps
    between them; where a block holds 0 or 255 beside other values, four steps with an exact 0 and 255 are tried too, and the nearer one stays."""
    import numpy as np
    h,w=channel.shape;out=[]
    for at in range(0,h,4*rows):
        part=channel[at:at+4*rows];b=part.reshape(part.shape[0]//4,4,w//4,4).transpose(0,2,1,3).reshape(-1,16).astype(np.int16);lo,hi=b.min(1,keepdims=True),b.max(1,keepdims=True);span=np.maximum(hi-lo,1)
        t=((hi-b)*14+span)//(2*span);index=np.where(t==0,0,np.where(t==7,1,t+1));first,second=hi,lo;flat=hi==lo;index[flat[:,0]]=0
        edge=((b==0)|(b==255));some=np.flatnonzero((edge.any(1)&~edge.all(1)))
        if len(some):
            c=b[some];e=edge[some];l=np.where(e,255,c).min(1,keepdims=True);m=np.where(e,0,c).max(1,keepdims=True);s=np.maximum(m-l,1);u=np.clip(((c-l)*10+s)//(2*s),0,5);six=np.where(c==0,6,np.where(c==255,7,np.where(u==0,0,np.where(u==5,1,u+1))))
            old=abs(c-(hi[some]-(t[some]*span[some]*2+7)//14)).sum(1);new=np.where(e,0,abs(c-(l+(u*s*2+5)//10))).sum(1);take=new<old;k=some[take];first=first.copy();second=second.copy();first[k]=l[take];second[k]=m[take];index[k]=six[take]
        bits=(index.astype(np.uint64)<<(np.arange(16,dtype=np.uint64)*3)).sum(1,dtype=np.uint64);out.append((first[:,0].astype(np.uint64)|second[:,0].astype(np.uint64)<<np.uint64(8)|bits<<np.uint64(16)).astype("<u8"))
    return np.concatenate(out)

def _encode(levels,format,encoder,srgb):
    import numpy as np
    from PIL import Image
    if format=="rgba8":return [a.tobytes() for a in levels]
    if format=="r8":return [a[...,0].tobytes() for a in levels]
    if format=="bc7" and encoder=="texconv":return _texconv(levels,srgb)
    out=[]
    for a in levels:
        a=np.ascontiguousarray(_padded(a))
        if format=="bc7":
            try:import etcpak
            except ImportError:raise ValueError("bc7 needs etcpak: install the bc7 extra") from None
            # All channels count the same: the default weights are for photos and bend normal maps.
            how=etcpak.BC7CompressBlockParams();how.init_linear_weights();how.m_uber_level=1 if srgb else 4;out.append(etcpak.compress_bc7(a.tobytes(),a.shape[1],a.shape[0],how));continue
        if format=="bc4":out.append(_values(a[...,0]).tobytes());continue
        if format=="bc5":out.append(np.stack([_values(a[...,0]),_values(a[...,1])],1).tobytes());continue
        im=Image.fromarray(a if format=="bc3" else a[...,:3]);b=io.BytesIO();im.save(b,"DDS",pixel_format={"bc1":"DXT1","bc3":"DXT5"}[format]);raw=_strip(b.getvalue())
        # The first half of a BC3 block is a BC4 block of the alpha channel.
        if format=="bc3":v=np.frombuffer(raw,"<u8").reshape(-1,2).copy();v[:,0]=_values(a[...,3]);raw=v.tobytes()
        out.append(raw)
    return out

def texconv_path():
    from .upscale import models_home
    return models_home()/"texconv.exe"
def texconv_here():
    p=texconv_path()
    try:return os.name=="nt" and not is_link(p) and p.is_file() and p.stat().st_size==TEXCONV["size"]
    except OSError:return False

def _texconv(levels,srgb):
    """Compress each level with the pinned texconv. It gets only temporary files with fixed names."""
    from PIL import Image
    from .largefiles import stream_hash
    exe=texconv_path()
    if os.name!="nt":raise ValueError("texconv runs only on Windows; use encoder=etcpak")
    if not exe.is_file() or stream_hash(exe)!={k:TEXCONV[k] for k in ("size","sha256")}:raise ValueError("texconv.exe is missing or not the pinned version. Get it with texture-models --download --authorized")
    name="BC7_UNORM_SRGB" if srgb else "BC7_UNORM";out=[]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t=Path(t);run=t/"texconv.exe";shutil.copyfile(exe,run)
        for i,a in enumerate(levels):
            Image.fromarray(_padded(a)).save(t/f"{i}.png")
            # -srgb: input and output are both sRGB, so nothing is converted. -nogpu: the same result on every computer.
            p=subprocess.run([str(run),"-nologo","-y","-m","1","-nogpu","-f",name,*(["-srgb"] if srgb else []),"-dx10","-o",str(t),str(t/f"{i}.png")],cwd=t,stdin=subprocess.DEVNULL,capture_output=True,timeout=1800)
            if p.returncode or not (t/f"{i}.dds").is_file():raise ValueError("texconv failed: "+(p.stdout+p.stderr).decode(errors="replace")[-300:])
            d=parse((t/f"{i}.dds").read_bytes())
            if d["format"]!="bc7" or (d["width"],d["height"])!=_padded(a).shape[1::-1]:raise ValueError("texconv wrote another format or size")
            out.append(d["levels"][0]["data"])
    return out

# ---- files

def _size(format,w,h):
    unit=FORMATS[format][2];return w*h*unit if format in PLAIN else ((w+3)//4)*((h+3)//4)*unit

def build(levels,format,*,header="auto",encoder="etcpak",srgb=False):
    """The bytes of a DDS file."""
    h,w=levels[0].shape[:2];dx10=header=="dx10" or FORMATS[format][3] is None and not (header=="legacy" and format in _OLD);data=_encode(levels,format,encoder,srgb)
    for a,d in zip(levels,data):
        if len(d)!=_size(format,a.shape[1],a.shape[0]):raise ValueError("The encoder returned another size than expected")
    linear,s,unit,legacy=FORMATS[format];legacy=legacy or _OLD.get(format);n=len(levels);block=format not in PLAIN;flags=0x1007|(0x80000 if block else 8)|(0x20000 if n>1 else 0)
    head=struct.pack("<7I",124,flags,h,w,len(data[0]) if block else w*unit,0,n)+bytes(44)+struct.pack("<2I4s5I",32,4,b"DX10" if dx10 else legacy,0,0,0,0,0)+struct.pack("<5I",0x1000|(0x400008 if n>1 else 0),0,0,0,0)
    return b"DDS "+head+(struct.pack("<5I",s if srgb and s else linear,3,0,1,0) if dx10 else b"")+b"".join(data)

def parse(raw):
    """Read the header and cut out each level. Anything unusual is refused, not guessed."""
    def fail(why):raise ValueError("Unsupported DDS file: "+why)
    if len(raw)<128 or raw[:4]!=b"DDS " or struct.unpack_from("<I",raw,4)[0]!=124 or struct.unpack_from("<I",raw,76)[0]!=32:fail("no valid header")
    _,h,w,_,depth,n=struct.unpack_from("<6I",raw,8);kind,four=struct.unpack_from("<I4s",raw,80);caps2=struct.unpack_from("<I",raw,112)[0];n=max(1,n);start=128;srgb=None
    if not 1<=w<=MAX_SIDE or not 1<=h<=MAX_SIDE or n>max(w,h).bit_length():fail("sizes")
    if caps2&0x20FE00:fail("cube map or volume")
    if not kind&4:fail("uncompressed files without a DX10 header")
    if four==b"DX10":
        if len(raw)<148:fail("no valid header")
        dxgi,dim,misc,array,mode=struct.unpack_from("<5I",raw,128);start=148;format=next((k for k,v in FORMATS.items() if dxgi in v[:2]),None)
        if format is None:fail(f"DXGI format {dxgi}")
        if dim!=3 or misc&4 or array!=1:fail("array, cube map or volume")
        srgb=dxgi==FORMATS[format][1]
    else:
        format=_LEGACY.get(four)
        if format is None:fail("format "+four.decode("ascii","replace"))
    levels=[];at=start
    for i in range(n):
        lw,lh=max(1,w>>i),max(1,h>>i);size=_size(format,lw,lh)
        if at+size>len(raw):fail("the file is shorter than its mipmaps")
        levels.append({"width":lw,"height":lh,"data":raw[at:at+size]});at+=size
    if at!=len(raw):fail("extra bytes at the end")
    return {"format":format,"width":w,"height":h,"header":"dx10" if four==b"DX10" else "legacy","srgb":srgb,"levels":levels}

def decode(d,index=0):
    """One level as RGBA bytes, with Pillow's decoder. Channels that the format does not store are 0, and alpha 255."""
    import numpy as np
    from PIL import Image
    x=d["levels"][index];w,h=x["width"],x["height"]
    if d["format"]=="rgba8":return np.frombuffer(x["data"],np.uint8).reshape(h,w,4)
    if d["format"]=="r8":out=np.zeros((h,w,4),np.uint8);out[...,3]=255;out[...,0]=np.frombuffer(x["data"],np.uint8).reshape(h,w);return out
    # The numbers of Pillow's block decoder are the numbers of the formats.
    n=int(d["format"][2]);W,H=(w+3)//4*4,(h+3)//4*4;mode={4:"L",5:"RGB"}.get(n,"RGBA");a=np.asarray(Image.frombytes(mode,(W,H),x["data"],"bcn",n,{1:"DXT1",3:"DXT5",4:"BC4",5:"BC5",7:"BC7"}[n]))[:h,:w];out=np.zeros((h,w,4),np.uint8);out[...,3]=255
    if n==4:out[...,0]=a
    elif n==5:out[...,:2]=a[...,:2]
    else:out[...]=a
    return out

def read(path):
    p=Path(path)
    if is_link(p) or not p.is_file():raise ValueError("Expected a DDS file")
    return parse(read_bounded(p,MAX_FILE))

def as_before(path,format,scale):
    """{header, srgb, mips} for a texture that takes the place of this one: the same kind of header, the same word about colors, and mipmaps down to the same smallest size. {} when the file is no DDS that is read here."""
    try:d=read(path)
    except (ValueError,OSError):return {}
    n=len(d["levels"]);more=max(1,scale).bit_length()-1;whole=n==max(d["width"],d["height"]).bit_length();old=d["header"]=="legacy" and (FORMATS[format][3] is not None or format in _OLD)
    return {"header":"legacy" if old else "dx10","srgb":d["srgb"],"mips":True if whole else False if n==1 else n+more}

def info(path,*,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    from .largefiles import stream_hash
    d=read(path);return {**{k:d[k] for k in ("format","width","height","header","srgb")},"mipmaps":len(d["levels"]),"complete_chain":len(d["levels"])==max(d["width"],d["height"]).bit_length(),"gpu_memory_bytes":sum(len(x["data"]) for x in d["levels"]),**stream_hash(path)}

def write(image,path,*,kind,format,header="auto",encoder="etcpak",mips=True,srgb=None):
    """Write a DDS file, read it again and measure what the compression changed. mips: all of them, none, or how many at most. srgb: what a dx10 header says; without it, colors are sRGB."""
    import numpy as np
    check(kind,format,header=header,encoder=encoder);w,h=image.size;path=Path(path)
    if format not in PLAIN and (w%4 or h%4):raise ValueError(f"{w} x {h} is not a multiple of 4, which block compression needs")
    if max(w,h)>MAX_SIDE:raise ValueError("Too large for DDS here")
    a=np.asarray(image.convert("RGBA"));opaque=a[...,3].min()==255
    if format in ("bc1","bc4","bc5","r8") and not opaque:raise ValueError(format+" would lose the alpha channel; use bc3 or bc7")
    if format in ("bc4","r8") and (a[...,0]!=a[...,1]).any() | (a[...,0]!=a[...,2]).any():raise ValueError(format+" keeps one channel, but red, green and blue differ")
    levels=mipmaps(image,kind,full=bool(mips));levels=levels if type(mips) is bool else levels[:max(1,mips)];srgb=(kind in COLORS if srgb is None else srgb) and FORMATS[format][1] is not None;raw=build(levels,format,header=header,encoder=encoder,srgb=srgb)
    if len(raw)>MAX_FILE:raise ValueError("The file would be larger than 512 MiB")
    with path.open("xb") as f:f.write(raw)
    d=read(path)
    if (d["format"],d["width"],d["height"],len(d["levels"]))!=(format,w,h,len(levels)):raise ValueError("The written file is not what was asked for")
    used={"bc4":1,"r8":1,"bc5":2,"bc1":3}.get(format,4);worst=[];first=None;bad=False
    for i,x in enumerate(levels):
        off=abs(decode(d,i)[...,:used].astype(np.int16)-x[...,:used]);worst.append(round(float(off.mean()),2));first=off if i==0 else first
        # Even one flat color would be closer: wrong channel order or a damaged level, not ordinary compression.
        y=x[...,:used].astype(np.float32);bad|=off.mean()>max(8,1.5*abs(y-y.mean((0,1))).mean())
    facts={"mean_error":worst[0],"max_error":int(first.max()),"mean_error_of_each_level":worst}
    if bad:raise ValueError("The compressed file differs too much from the texture; it was not accepted")
    if kind in ("normal","normal-xy"):
        n=lambda b:_unit(b,format=="bc5" or kind=="normal-xy");angle=np.degrees(np.arccos(np.clip((n(decode(d))*n(levels[0])).sum(-1),-1,1)));facts["angle_degrees"]={"mean":round(float(angle.mean()),3),"p99":round(float(np.quantile(angle,.99)),3)}
    return {"format":format,"header":d["header"],"srgb":d["srgb"],"mipmaps":len(levels),"encoder":encoder if format=="bc7" else "none" if format in PLAIN else "own" if format in ("bc4","bc5") else "pillow","gpu_memory_bytes":sum(len(x["data"]) for x in d["levels"]),"measured":facts}

def _unit(a,xy):
    from .upscale import _vectors
    return _vectors(a,xy)[0]
