"""Bundles of Unity (UnityFS), opened by UnityPy (https://github.com/K0lb3/UnityPy, MIT) when the owner of this computer installed it. Nothing for it comes with ReverseForge.

A texture shows as a .dds with the blocks and the levels that the bundle holds, so everything that works on a .dds works here. Its first row is the bottom one, as Unity keeps it:
a PNG for a person is turned over. A changed texture goes back as those blocks; the encoder of UnityPy, which leaves out the last two levels, is not used.
Every other object shows as the bytes that the bundle holds. Formats without a .dds are decoded to look at and are not written.

UnityPy gets the bytes of this one file and no way to the disk: on its own it looks for missing files in the folder where the program runs. An encrypted bundle stays closed."""
import hashlib
import importlib.util
import lzma
import re
import struct
from collections import Counter
from pathlib import Path
from . import lz4

MAGIC=b"UnityFS\0";PIN="1.25.0";MIB=1024*1024;MOST=1024*MIB;MOST_OBJECTS=200_000
MISSING=f"This is a bundle of Unity. It opens when UnityPy is installed: pip install UnityPy=={PIN}"
# number of Unity -> (bytes of a block, four letters or None for the header of DirectX 10, name in dds.py)
BLOCKS={10:(8,b"DXT1","bc1"),12:(16,b"DXT5","bc3"),25:(16,None,"bc7"),26:(8,b"BC4U","bc4"),27:(16,b"BC5U","bc5")}
# Plain pixels -> (bytes of a pixel, where red, green, blue and alpha lie; None is 255)
PLAIN={1:(1,(None,None,None,0)),3:(3,(0,1,2,None)),4:(4,(0,1,2,3)),5:(4,(1,2,3,0)),8:(3,(2,1,0,None)),14:(4,(2,1,0,3)),63:(1,(0,0,0,None))}
PLATFORMS={2,4,5,9,13,17,19,20,21,24,25,27}  # Windows, macOS, Linux, Android, iOS and the web. Consoles keep textures in an order of their own.
NAMED={"Material","Mesh","Shader","AudioClip","TextAsset","Sprite","AnimationClip","AnimatorController","Font","GameObject","Cubemap","AssetBundle","RenderTexture","Texture2DArray"}
WHAT={"Mesh":"model","AnimationClip":"movement"}
SPRITES="pictures are cut out of it by pixels, so its size has to stay"

def here():return importlib.util.find_spec("UnityPy") is not None

# ---- the file itself, before anything is unpacked

def _unlzma(b,most):
    """LZMA as Unity writes it, with an end: a small block must not fill the memory."""
    if len(b)<5 or b[0]>=225 or not 0<=most<=MOST:raise ValueError("A block of this bundle cannot be opened")
    p,d=struct.unpack_from("<BI",b);x=lzma.LZMADecompressor(lzma.FORMAT_RAW,filters=[{"id":lzma.FILTER_LZMA1,"dict_size":min(d,256*MIB),"lc":p%9,"lp":p//9%5,"pb":p//45}])
    try:out=x.decompress(b[5:],most+1)
    except lzma.LZMAError as e:raise ValueError("A block of this bundle cannot be opened") from e
    if len(out)!=most:raise ValueError("A block of this bundle has another size than it says")
    return out
def index(b):
    """{version, unpacked size, files} of a bundle, from its own index. Refuses what is too large or encrypted before anything is unpacked."""
    try:
        if b[:8]!=MAGIC:raise ValueError("This is no bundle of Unity in the form UnityFS")
        version=struct.unpack_from(">I",b,8)[0];at=12;said=[]
        for _ in range(2):end=b.index(b"\0",at,at+64);said.append(b[at:end].decode("ascii","replace"));at=end+1
        size,packed,plain,flags=struct.unpack_from(">qIII",b,at);at+=20;n=tuple(map(int,re.findall(r"\d+",said[1])[:3]))
        if size!=len(b) or plain>64*MIB:raise ValueError("This bundle is not whole, or its index is not possible")
        old=not n or n<(2020,) or (2020,)<=n<(2020,3,34) or (2021,)<=n<(2021,3,2) or (2022,)<=n<(2022,1,1)
        if flags&(0x200 if old else 0x1400):raise ValueError("This bundle is encrypted. Only who holds its key by right can read it, and ReverseForge looks for no key")
        if version>=7 or n[:1]==(2019,) and n>=(2019,4,15):at+=-at%16
        if flags&0x80:at=len(b)-packed
        x=b[at:at+packed];how=flags&63
        if how==1:x=_unlzma(x,plain)
        elif how in (2,3):x=bytes(lz4.block(x,plain))
        elif how:raise ValueError("The index of this bundle is packed in a way that is not read here")
        blocks=[struct.unpack_from(">IIH",x,20+10*i) for i in range(min(struct.unpack_from(">I",x,16)[0],1_000_000))];at=20+10*len(blocks);files=[]
        for _ in range(min(struct.unpack_from(">I",x,at)[0],10_000)):
            head=struct.unpack_from(">qqI",x,at+4 if not files else at);start=(at+4 if not files else at)+20;at=x.index(b"\0",start)+1;files.append((x[start:at-1].decode("utf-8","replace"),*head))
    except (struct.error,IndexError) as e:raise ValueError("The index of this bundle cannot be read") from e
    if (whole:=sum(k[0] for k in blocks))>MOST:raise ValueError("This bundle is too large to be opened here (1 GiB unpacked)")
    return {"version":version,"engine":said[1],"unpacked":whole,"files":files}
class _Shut:
    """A disk that holds nothing."""
    sep="/"
    def exists(self,*_):return False
    isfile=isdir=exists
    def walk(self,*_,**__):return iter(())
    def open(self,*_,**__):raise FileNotFoundError("Only the bundle itself is read")
def _load(b):
    """The bundle in UnityPy. What it raises for a damaged file can be anything."""
    if not here():raise ValueError(MISSING)
    index(b)
    try:
        import UnityPy
        from UnityPy.helpers import CompressionHelper as c
        c.DECOMPRESSION_MAP[1]=_unlzma
        env=UnityPy.Environment(fs=_Shut(),path="");env.file=env.load_file(b,name="bundle");objects=list(env.objects)
    except ValueError:raise
    except Exception as e:raise ValueError("UnityPy cannot open this bundle: "+type(e).__name__) from e
    if len(objects)>MOST_OBJECTS:raise ValueError("This bundle holds too many objects")
    return env,objects
def _safe(f):
    try:return f()
    except Exception as e:raise ValueError("UnityPy cannot read this object: "+type(e).__name__) from e

# ---- a texture

def _levels(form,w,h,n):
    out=[]
    for i in range(n):
        a,b=max(1,w>>i),max(1,h>>i);out.append((a+3)//4*((b+3)//4)*BLOCKS[form][0] if form in BLOCKS else a*b*PLAIN[form][0])
    return out
def _where(d,env):
    """The file inside the bundle that holds the pixels, or None when they lie in the object."""
    s=d.m_StreamData
    if d.image_data or not s or not s.path:return None
    f=env.get_cab(s.path.replace("\\","/").rsplit("/",1)[-1])
    if f is None or not hasattr(f,"bytes"):raise ValueError("elsewhere")
    return f
def _pixels(d,env):
    f=_where(d,env)
    if f is None:return bytes(d.image_data or b"")
    b=bytes(f.bytes[d.m_StreamData.offset:d.m_StreamData.offset+d.m_StreamData.size])
    if len(b)!=d.m_StreamData.size:raise ValueError("damaged")
    return b
def _head(w,h,n,form,srgb):
    unit,four,_=BLOCKS.get(form,(4,None,None));block=form in BLOCKS;first=_levels(form,w,h,1)[0] if block else w*4
    b=b"DDS "+struct.pack("<7I",124,0x1007|(0x80000 if block else 8)|(0x20000 if n>1 else 0),h,w,first,0,n)+bytes(44)+struct.pack("<2I4s5I",32,4,four or b"DX10",0,0,0,0,0)+struct.pack("<5I",0x1000|(0x400008 if n>1 else 0),0,0,0,0)
    return b if four else b+struct.pack("<5I",(98 if block else 28)+bool(srgb),3,0,1,0)
def _wide(form,b):
    """Plain pixels of any order as red, green, blue, alpha."""
    unit,order=PLAIN[form];out=bytearray(b"\xff"*(len(b)//unit*4))
    for i,at in enumerate(order):
        if at is not None:out[i::4]=b[at::unit]
    return bytes(out)
def _narrow(form,b):
    unit,order=PLAIN[form];out=bytearray(len(b)//4*unit)
    for i,at in enumerate(order):
        if at is not None:out[at::unit]=b[i::4]
    if _wide(form,out)!=b:raise ValueError("This texture has no place for all that the new picture holds (it keeps only "+("transparency" if form==1 else "gray, solid" if form==63 else "solid colors")+")")
    return bytes(out)
def _texture(o,env,sprites):
    """What a row says about a texture, without unpacking its pixels."""
    d=_safe(o.read);w,h=d.m_Width,d.m_Height;n=max(1,d.m_MipCount or 1);form=int(d.m_TextureFormat);row={"flip":True,"fixed":None,"problem":None,"form":form}
    if d.m_LightmapFormat==3:row["normals"]="green and alpha"  # what Unity makes of a normal map for BC3: x lies in alpha, y in green
    elif d.m_LightmapFormat in (4,10):row["normals"]="plain"
    native=form in BLOCKS or form in PLAIN
    if not native:n=1;row["fixed"]="its format is only read here"
    row["size"]=148+w*h*4 if not native else len(_head(w,h,n,form,0))+(sum(_levels(form,w,h,n)) if form in BLOCKS else sum(_levels(4,w,h,n)))
    try:
        size=len(d.image_data or b"") if _where(d,env) is None else d.m_StreamData.size
        if not size or not w or not h:row["problem"]="empty"
        elif int(o.platform) not in PLATFORMS or d.m_PlatformBlob or (d.m_ImageCount or 1)!=1 or (d.m_MipsStripped or 0):row["problem"]="unsupported"
        elif max(w,h)>16384 or n>max(w,h).bit_length() or native and size!=sum(_levels(form,w,h,n)):row["problem"]="damaged"
        row["packed"]=size
    except ValueError as e:row["problem"]=str(e);row["packed"]=0
    if row["problem"]:row["size"]=row["packed"]
    if (o.assets_file.name,o.path_id) in sprites:row["same_size"]=SPRITES
    return d.m_Name,row
def _dds(o,env):
    d=_safe(o.read);b=_pixels(d,env);w,h=d.m_Width,d.m_Height;n=max(1,d.m_MipCount or 1);form=int(d.m_TextureFormat);srgb=d.m_ColorSpace==1
    if form in BLOCKS:return _head(w,h,n,form,srgb)+b
    if form in PLAIN:return _head(w,h,n,form,srgb)+_wide(form,b)
    from UnityPy.export.Texture2DConverter import parse_image_data
    return _head(w,h,1,4,srgb)+_safe(lambda:parse_image_data(b,w,h,form,o.version,o.platform,flip=False).convert("RGBA").tobytes())

# ---- the package

_last=[None,None]
class Pack:
    """The same as every reader of inside.PACKS: rows, and the pieces of one row."""
    length=0;agrees=None;alias=None
    def __init__(self,path):
        path=Path(path);s=path.stat()
        if s.st_size>MOST:raise ValueError("This bundle is too large to be opened here")
        with path.open("rb") as f:
            if f.read(8)!=MAGIC:raise ValueError("This is no bundle of Unity in the form UnityFS")
        key=(str(path.absolute()),s.st_size,s.st_mtime_ns,s.st_ino)
        if _last[0]==key:self.__dict__.update(_last[1]);return
        self._read(path.read_bytes());_last[:]=[key,dict(self.__dict__)]
    @classmethod
    def of(cls,b):
        p=cls.__new__(cls);p._read(b);return p
    def _read(self,b):
        self.size=len(b);self.index=index(b);self.env,objects=_load(b);self.version=next((str(o.assets_file.unity_version) for o in objects),self.index["engine"]);self.objects={};self.rows=[]
        sprites=set();kinds=Counter();names=[]
        for o in objects:
            if o.type.name=="Sprite":
                try:sprites|={(o.assets_file.name,p.m_PathID) for k in ("texture","alphaTexture") if (p:=getattr(o.read().m_RD,k,None)) and p.m_FileID==0}
                except Exception:sprites|={(x.assets_file.name,x.path_id) for x in objects if x.type.name=="Texture2D"}
        for o in objects:
            kind=o.type.name;kinds[kind]+=1;name="";row={"size":o.byte_size,"packed":o.byte_size,"problem":None}
            if kind=="Texture2D":
                try:name,row=_texture(o,self.env,sprites)
                except ValueError:row["problem"]="damaged"
            elif kind in NAMED:
                try:name=o.peek_name() or ""
                except Exception:pass
            names.append((o,kind,re.sub(r"[\\/\x00-\x1f]","_",str(name))[:200],row))
        many=Counter((k,n.casefold()) for _,k,n,_ in names);seen=Counter()
        for o,kind,name,row in names:
            if not name or many[kind,name.casefold()]>1:name=f"{name} ({o.path_id})".strip()
            seen[kind,name.casefold()]+=1
            if (k:=seen[kind,name.casefold()])>1:name+=f" {k}"
            row={"path":f"{kind}/{name}"+(".dds" if kind=="Texture2D" else ".object"),"named":True,**({"is":{"what":WHAT[kind],"by":"its kind in the bundle"}} if kind in WHAT else {}),**row};self.rows.append(row);self.objects[row["path"]]=o
        self.by_id={(o.assets_file.name,o.path_id):p for p,o in self.objects.items()};self.about={"version":self.version,"objects":dict(kinds.most_common(20)),"reader":"UnityPy"}
    def pieces(self,row):
        o=self.objects[row["path"]]
        if row["problem"]:raise ValueError("This texture cannot be read: "+row["problem"])
        yield _dds(o,self.env) if row["path"].endswith(".dds") else bytes(_safe(o.get_raw_data))
    def _slots(self,o):
        """([(purpose or None, path of the texture)], whether its alpha cuts holes) of a material"""
        from .purpose import UNITY
        try:d=o.read();slots=d.m_SavedProperties.m_TexEnvs;words=d.m_ShaderKeywords or d.m_ValidKeywords or "";cut="_ALPHATEST_ON" in words or 2450<=(d.m_CustomRenderQueue or 0)<2500
        except Exception:return [],False
        return [(UNITY.get(re.sub(r"\d$","",str(getattr(slot,"name",slot)).lstrip("_"))),path) for slot,t in slots if t.m_Texture.m_FileID==0 and (path:=self.by_id.get((o.assets_file.name,t.m_Texture.m_PathID)))],cut
    def wears(self,material):
        """{purpose: path of its texture} of one material"""
        out={}
        for k,path in self._slots(self.objects[material])[0]:
            if k:out.setdefault(k,path)
        return out
    def uses(self):
        """{path of a texture: (what the materials of this bundle use it for, whether its alpha cuts holes)}"""
        out={}
        for o in self.objects.values():
            if o.type.name!="Material":continue
            slots,cut=self._slots(o)
            for k,path in slots:x=out.setdefault(path,(set(),[False]));x[0].add(k);x[1][0]|=cut and k=="color"
        return {p:(a,b[0]) for p,(a,b) in out.items()}

# ---- a texture changed

def _place(env,o,d,b):
    """Puts the new pixels where the old ones were kept: in the object, or behind the content of the file that streams them. The old ones stay there, since another object may use them."""
    f=_where(d,env)
    if f is None:d.image_data=b;return 0
    from UnityPy.streams import EndianBinaryWriter
    holder=o.assets_file.parent;name=next((n for n,x in holder.files.items() if x is f),None)
    if name is None:raise ValueError("The file with the pixels of this texture does not lie beside it")
    old=bytes(f.bytes);start=len(old)+-len(old)%16;new=EndianBinaryWriter(old+bytes(start-len(old))+b);new.flags=f.flags;new.name=name;holder.files[name]=new;env.register_cab(name,new);s=d.m_StreamData;gone=s.size;s.offset=start;s.size=len(b);return gone
def change(path,out,files):
    """A new bundle with other textures. files: {path of a row: the new .dds}. Format, name and settings stay; everything else is held against the old bundle."""
    from . import dds
    path,out=Path(path),Path(out);b=path.read_bytes();pack=Pack.of(b);left=0
    for name,new in files.items():
        o=pack.objects.get(name);row=next((r for r in pack.rows if r["path"]==name),None)
        if o is not None and o.type.name in WHAT:
            # The whole object, as unity_mesh or unity_move made it. agree() sees whether it reads back.
            o.set_raw_data(bytes(new));continue
        if o is None or o.type.name!="Texture2D":raise ValueError("Only textures, meshes and movements of a bundle of Unity are written here")
        if row["fixed"]:raise ValueError("This texture is not changed: "+row["fixed"])
        x=dds.parse(new);form=row["form"];want=BLOCKS[form][2] if form in BLOCKS else "rgba8";w,h=x["width"],x["height"];n=len(x["levels"])
        if x["format"]!=want:raise ValueError(f"The new texture has to be {want}, as the old one is")
        d=_safe(o.read);raw=bytes(o.get_raw_data())
        if (w,h)!=(d.m_Width,d.m_Height) and "same_size" in row:raise ValueError("The size of this texture cannot change: "+row["same_size"])
        if n>1 and n!=max(w,h).bit_length():raise ValueError("The new texture needs one level, or all of them")
        _safe(d.save)
        if o.data!=raw:raise ValueError("UnityPy does not write this texture back as it was, so it is not changed")
        pixels=b"".join(l["data"] if form in BLOCKS else _narrow(form,l["data"]) for l in x["levels"]);left+=_place(pack.env,o,d,pixels)
        d.m_Width=w;d.m_Height=h;d.m_CompleteImageSize=len(pixels)
        if d.m_MipCount is not None:d.m_MipCount=n
        if d.m_MipMap is not None:d.m_MipMap=n>1
        _safe(d.save)
    made=_safe(lambda:pack.env.file.save(packer="original"))
    said=agree(b,made,files)
    with out.open("xb") as f:f.write(made)
    return {**said,**({"old_pixels_left":left} if left else {})}
def _facts(pack):
    """Everything about a bundle that a change to a texture must not touch."""
    objects=[(o.assets_file.name,o.path_id,o.type.name,hashlib.sha256(o.get_raw_data()).hexdigest()) for o in pack.objects.values()]
    files={f.name:(str(f.unity_version),int(f.target_platform),[str(x.path) for x in f.externals],len(f.types),len(f.script_types)) for f in pack.env.assets}
    return objects,files,{n:bytes(f.bytes) for n,f in pack.env.file.files.items() if not hasattr(f,"objects")}
def agree(before,after,files):
    """The written bundle opened again: the changed textures against what was wanted, every other object and file against the old bundle."""
    old,new=Pack.of(before),Pack.of(after);a,b=_facts(old),_facts(new);bad=[]
    if [r["path"] for r in old.rows]!=[r["path"] for r in new.rows] or a[1]!=b[1] or a[2].keys()!=b[2].keys():raise ValueError("The written bundle does not hold the same objects. It was thrown away")
    if [(n,f) for n,_,_,f in old.index["files"]]!=[(n,f) for n,_,_,f in new.index["files"]]:raise ValueError("The written bundle does not hold the same files. It was thrown away")
    if any(b[2][n][:len(x)]!=x for n,x in a[2].items()):raise ValueError("A file in the written bundle lost content. It was thrown away")
    for i,r in enumerate(new.rows):
        p=r["path"]
        if p in files and p.startswith("Mesh/"):
            from . import unity_mesh
            ok=b"".join(new.pieces(r))==files[p] and unity_mesh._open(new,r).count>0
        elif p in files and p.startswith("AnimationClip/"):
            from . import unity_move
            ok=b"".join(new.pieces(r))==files[p] and len(unity_move._of(new,r)[1].curves)>0
        elif p in files:
            got=b"" if r["problem"] else b"".join(new.pieces(r));ok=_body(got)==_body(files[p])
        else:ok=a[0][i]==b[0][i]
        if not ok:bad.append(p)
    if bad:raise ValueError("The written bundle does not hold what it should. It was thrown away: "+", ".join(bad[:5]))
    return {"files":len(new.rows),"changed":len(files),"size":len(after),"names_agree":None}
def _body(b):
    from . import dds
    try:x=dds.parse(b)
    except ValueError:return b
    return x["format"],x["width"],x["height"],[l["data"] for l in x["levels"]]
