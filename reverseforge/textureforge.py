"""Original procedural materials and explicit, bounded texture conversion.

Pillow is optional. No network, external model, game file patching or execution.
"""
from pathlib import Path
import json
import math
import random
import struct
from .evidence import is_link,digest_bytes, read_bounded

MAX_SIDE=4096
MAX_PIXELS=16_777_216
MAX_INPUT=64*1024*1024
TYPES={"PNG","JPEG","TGA","DDS","BMP","WEBP"}

def _pillow():
    try:
        from PIL import Image, __version__
    except ImportError as e:
        raise ValueError("TextureForge requires Pillow: install the textures extra on Python 3.11+") from e
    return Image,__version__

def _source(path):
    p=Path(path)
    if is_link(p) or not p.is_file() or p.stat().st_size>MAX_INPUT:
        raise ValueError("Expected a bounded regular texture file")
    return p

def _opened(raw):
    Image,_=_pillow();import io
    try:
        decoded=Image.open(io.BytesIO(raw))
    except Image.DecompressionBombError as e:
        raise ValueError("Texture dimensions exceed safe decode limit") from e
    except NotImplementedError as e:
        # Pillow does not know every number of a DX10 header, for example BC1 and BC3 with sRGB colors. The blocks are the ones of the older mark.
        from . import dds
        code=struct.unpack_from("<I",raw,128)[0] if raw[:4]==b"DDS " and raw[84:88]==b"DX10" and len(raw)>=148 else None
        form=next((k for k,v in dds.FORMATS.items() if code in v[:2] and (v[3] or k in dds._OLD)),None) if code else None
        if form is None:raise ValueError("Unsupported DDS file: "+str(e)[:200]) from None
        try:decoded=Image.open(io.BytesIO(raw[:84]+(dds.FORMATS[form][3] or dds._OLD[form])+raw[88:128]+raw[148:]))
        except NotImplementedError:raise ValueError("Unsupported DDS file: "+str(e)[:200]) from None
    return decoded
def _read(path):
    Image,version=_pillow()
    import io
    # Decode the exact bytes hashed in the receipt, not a second mutable read.
    if isinstance(path,bytes) and len(path)>MAX_INPUT:raise ValueError("Expected a bounded regular texture file")
    raw=path if isinstance(path,bytes) else read_bounded(_source(path),MAX_INPUT)
    decoded=_opened(raw)
    with decoded as im:
        if im.format not in TYPES or im.width>MAX_SIDE or im.height>MAX_SIDE or im.width*im.height>MAX_PIXELS:
            raise ValueError("Unsupported texture format or dimensions")
        if getattr(im,"n_frames",1)!=1:
            raise ValueError("Animated or multi-frame textures are unsupported")
        if im.format=="DDS":
            if len(raw)<128 or raw[:4]!=b"DDS ":raise ValueError("Invalid DDS header")
            caps2=struct.unpack_from("<I",raw,112)[0]
            if caps2 & (0x200|0x200000):raise ValueError("DDS cube/volume unsupported")
            if raw[84:88]==b"DX10":
                if len(raw)<148:raise ValueError("Invalid DX10 header")
                dimension,misc,array=struct.unpack_from("<III",raw,132)
                if dimension!=3 or misc&4 or array!=1:raise ValueError("DDS arrays/cubes/volumes unsupported")
        fmt=im.format;mode=im.mode;icc=bool(im.info.get("icc_profile"))
        if mode not in ("RGB","RGBA","L","LA","P","1"):
            raise ValueError("Unsupported texture channels; HDR/16-bit require a separate pipeline")
        im.load()
        alpha=im.mode in ("RGBA","LA") or "transparency" in im.info
        # Normalize to 8-bit; metadata not copied to outputs.
        pixels=im.convert("RGBA" if alpha else "RGB")
        report={"format":fmt,"mode":mode,"width":im.width,"height":im.height,"alpha_channel":alpha,
                "transparent_pixels":bool(alpha and pixels.getchannel("A").getextrema()[0]<255),
                "embedded_icc":icc,"sha256":digest_bytes(raw),"size":len(raw),"pillow":version}
        if fmt=="DDS":
            report["dds_mip_levels_declared"]=max(1,struct.unpack_from("<I",raw,28)[0])
            report["dds_fourcc"]=raw[84:88].decode("ascii",errors="replace").strip("\0")
    return pixels,report

def inspect(path,*,authorized):
    if not authorized:raise ValueError("Explicit permission required")
    _,r=_read(path)
    return r

def _output(path):
    p=Path(path)
    p.mkdir(parents=True,exist_ok=False)
    return p

def _file(path,role,root):
    return {"path":path.relative_to(root).as_posix(),"role":role,"sha256":digest_bytes(read_bounded(path,MAX_INPUT)),
            "size":path.stat().st_size}

def _manifest(root,doc):
    (root/"texture-manifest.json").write_text(json.dumps(doc,indent=2)+"\n",encoding="utf-8",newline="\n")
    return doc

def _clamp(v):
    return max(0,min(255,round(v)))

def _grid_noise(seed, grid, size):
    rng=random.Random(seed)
    values=[[rng.random() for _ in range(grid)] for _ in range(grid)]
    result=[]
    for y in range(size):
        sy=y*grid/size;iy=int(sy);fy=sy-iy;fy=fy*fy*(3-2*fy)
        for x in range(size):
            sx=x*grid/size;ix=int(sx);fx=sx-ix;fx=fx*fx*(3-2*fx)
            a=values[iy%grid][ix%grid]*(1-fx)+values[iy%grid][(ix+1)%grid]*fx
            b=values[(iy+1)%grid][ix%grid]*(1-fx)+values[(iy+1)%grid][(ix+1)%grid]*fx
            result.append(a*(1-fy)+b*fy)
    return result

def generate(out,*,style,size,seed,authorized):
    if not authorized:raise ValueError("Explicit permission required")
    if style not in ("stone","wood","metal") or size not in (64,128,256,512,1024) or type(seed) is not int or not 0<=seed<=2**32-1:
        raise ValueError("Invalid material style, size or seed")
    Image,version=_pillow()
    root=_output(out)
    n1=_grid_noise(seed,8,size);n2=_grid_noise(seed+1,32,size)
    h=[];color=[];rough=[];metal=[]
    for i,(a,b) in enumerate(zip(n1,n2)):
        x=i%size;y=i//size
        if style=="stone":
            v=.65*a+.35*b; rgb=(94+82*v,91+76*v,85+72*v);r=170+55*v;m=0
        elif style=="wood":
            grain=(1+math.sin(2*math.pi*(12*x/size+1.3*a)))/2
            v=.6*grain+.25*a+.15*b;rgb=(81+99*v,43+73*v,19+48*v);r=100+100*v;m=0
        else:
            grain=(1+math.sin(2*math.pi*(32*y/size+.15*a)))/2
            v=.55*grain+.35*a+.1*b;rgb=(117+78*v,124+76*v,130+73*v);r=65+95*v;m=255
        h.append(v);color.append(tuple(_clamp(c) for c in rgb));rough.append(_clamp(r));metal.append(m)
    normals=[];ao=[]
    # Periodic central differences keep wrap sampling consistent.
    for y in range(size):
        for x in range(size):
            a=h[y*size+(x-1)%size];b=h[y*size+(x+1)%size]
            c=h[((y-1)%size)*size+x];d=h[((y+1)%size)*size+x]
            nx=-(b-a)*4;ny=(d-c)*4;nz=1.0
            length=math.sqrt(nx*nx+ny*ny+nz*nz)
            normals.append(tuple(_clamp((v/length*.5+.5)*255) for v in (nx,ny,nz)))
            # Not physically baked AO: local valley approximation.
            ao.append(_clamp(255-255*max(0,(a+b+c+d)/4-h[y*size+x])*2))
    maps=[("albedo","RGB",color),("height","L",[_clamp(v*255) for v in h]),("normal","RGB",normals),
          ("roughness","L",rough),("metallic","L",metal),("ao_approx","L",ao)]
    files=[]
    for name,mode,data in maps:
        p=root/(name+".png")
        im=Image.new(mode,(size,size));im.putdata(data);im.save(p,format="PNG")
        files.append(_file(p,name,root))
    return _manifest(root,{"schema_version":1,"kind":"original-procedural-material","style":style,"seed":seed,
          "dimensions":[size,size],"pillow":version,"normal_y":"positive-up","files":files,
          "limitations":"Periodic procedural sampling; AO approximation, not physically baked. Color values intended for sRGB, other maps linear data; no game-specific material or visual validation."})

def convert(source,out,*,format,compression="none",normal_y_flip=False,authorized):
    if not authorized:raise ValueError("Explicit permission required")
    fmt=format.upper()
    if fmt not in ("PNG","TGA","DDS") or compression not in ("none","DXT1","DXT5") or (fmt!="DDS" and compression!="none"):
        raise ValueError("Unsupported output format/compression")
    image,meta=_read(source)
    if compression=="DXT1" and meta["transparent_pixels"]:raise ValueError("DXT1 would risk alpha loss; use DXT5 or uncompressed")
    if fmt=="DDS" and compression!="none" and (image.width%4 or image.height%4):
        raise ValueError("Compressed DDS requires dimensions divisible by four in this pipeline")
    if normal_y_flip:
        if meta["transparent_pixels"]:raise ValueError("Normal channel conversion requires opaque data")
        Image,_=_pillow()
        rgb=image.convert("RGB");r,g,b=rgb.split()
        image=Image.merge("RGB",(r,g.point(lambda v:255-v),b))
    root=_output(out);p=root/("texture."+fmt.lower())
    options={"pixel_format":compression} if compression!="none" else {}
    # New image data only, no source metadata carried across.
    image.info.clear()
    image.save(p,format=fmt,**options)
    _,result=_read(p)
    if (result["width"],result["height"])!=(meta["width"],meta["height"]):
        raise ValueError("Converted image dimensions changed unexpectedly")
    expected={"DXT1":"DXT1","DXT5":"DXT5"}.get(compression)
    if expected and result.get("dds_fourcc")!=expected:raise ValueError("Requested DDS compression not written")
    return _manifest(root,{"schema_version":1,"kind":"texture-conversion","input":meta,"output":result,
      "compression":compression,"normal_y_flipped":normal_y_flip,"files":[_file(p,"texture",root)],
      "limitations":"Only base image converted; no mip chain preservation, color management, cubemaps/HDR or game compatibility. Compressed DDS is lossy."})

def mipmaps(source,out,*,semantic,authorized):
    if not authorized:raise ValueError("Explicit permission required")
    if semantic not in ("color","data","normal"):raise ValueError("Choose explicit semantic")
    Image,version=_pillow();im,meta=_read(source)
    if meta["transparent_pixels"]:raise ValueError("Alpha-aware mip generation is not implemented; use a dedicated tool")
    if semantic=="color" and meta["embedded_icc"]:raise ValueError("Color profile conversion needed before sRGB mip generation")
    if max(im.size)>2048:raise ValueError("Mip pipeline is limited to 2048 pixels per side")
    if im.width&(im.width-1) or im.height&(im.height-1):
        raise ValueError("Power-of-two dimensions required for this mip pipeline")
    root=_output(out);files=[]
    im=im.convert("RGB")
    # Compute each level from the preceding one; linearize sRGB before averaging.
    def tolinear(v):
        c=v/255
        return c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4
    def tosrgb(x):
        return _clamp(255*(12.92*x if x<=.0031308 else 1.055*x**(1/2.4)-.055))
    level=0
    while True:
        p=root/f"mip-{level:02d}.png";im.save(p,format="PNG")
        row=_file(p,semantic,root);row.update(level=level,width=im.width,height=im.height);files.append(row)
        if im.size==(1,1):break
        new_size=(max(1,im.width//2),max(1,im.height//2))
        if semantic=="color":
            planes=[]
            for plane in im.split():
                f=Image.new("F",im.size);f.putdata([tolinear(x) for x in plane.get_flattened_data()])
                reduced=f.resize(new_size,Image.Resampling.BOX);channel=Image.new("L",new_size)
                channel.putdata([tosrgb(max(0,min(1,v))) for v in reduced.get_flattened_data()]);planes.append(channel)
            im=Image.merge("RGB",planes)
        elif semantic=="normal":
            reduced=im.resize(new_size,Image.Resampling.BOX);data=[]
            for rgb in reduced.get_flattened_data():
                vec=[v/127.5-1 for v in rgb];length=math.sqrt(sum(v*v for v in vec))
                data.append(tuple(_clamp((v/length*.5+.5)*255) for v in vec) if length>1e-5 else (128,128,255))
            im=Image.new("RGB",new_size);im.putdata(data)
        else:im=im.resize(new_size,Image.Resampling.BOX)
        level+=1
    return _manifest(root,{"schema_version":1,"kind":"mip-png-chain","input":meta,"semantic":semantic,"pillow":version,"files":files,
         "limitations":"Separate PNG levels, not embedded DDS mipmaps. 8-bit opaque RGB only; normal maps assume encoded XYZ and renormalize, no alpha coverage or game-specific compression."})
