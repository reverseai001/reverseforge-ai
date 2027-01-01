"""What the files of a package of a game are, by their own first bytes and tables: textures, materials, models, shaders and what each one names.

Nothing is judged by the ending of a name alone. Each row says on what it rests ("by"). Read from public layouts: .dds, the NIF of NetImmerse and Gamebryo,
the containers of DirectX shaders, SPIR-V, and the package header that Unreal Engine 5 loads (retoc, MIT, and CUE4Parse, Apache-2.0, document it; no code of them is here)."""
import re
import struct
from collections import Counter
from pathlib import Path
from .creation import FORMATS

ANALYSIS=10  # one more whenever one() says something else about the same bytes, so that studies.py does not trust an old answer
MOST_READ=512*1024*1024;MOST_ONE=64*1024*1024;MOST_ROWS=2000
STAGES={0:"pixel",1:"vertex",2:"geometry",3:"hull",4:"domain",5:"compute",6:"library",13:"mesh",14:"amplification"}
# The number that each game writes into its models.
NIF_GAMES={11:"Oblivion, Fallout 3 or New Vegas",34:"Fallout 3 or New Vegas",83:"Skyrim (2011)",100:"Skyrim Special Edition",130:"Fallout 4",155:"Fallout 76",172:"Starfield",173:"Starfield",175:"Starfield"}
# The numbers of common classes, which come from their paths alone. They were the same in the global containers of UE 5.1, 5.8 and 6.0 (benchmarks/samples.json), so a mod without that container can be read too.
CLASSES={0x5b93bca796d1fa6f:"Texture2D",0x61ff31428abdc8ae:"TextureCube",0x6b74936cc124e6fb:"Texture2DArray",0x6461c85f4ba3d161:"VolumeTexture",0x62ebbf4da0c22e82:"TextureCubeArray",0x4ab0c19400a47b0a:"TextureRenderTarget2D",0x69a8bd83f3bed06a:"TextureLightProfile",0x65449eb925d166da:"VirtualTexture2D",0x6fe6ca4e48506419:"LightMapTexture2D",0x5e90a76c6b6d37bf:"ShadowMapTexture2D",0x57b89c50f7286201:"CurveLinearColorAtlas",0x7d87c25136227324:"Material",0x7f7253ab5570e48f:"MaterialInstanceConstant",0x65f4e73761a89602:"MaterialFunction",0x5ee48d01909ab1d5:"MaterialFunctionInstance",0x72ac69b9508ab75b:"MaterialParameterCollection",0x65a6ae47fc37c16a:"PhysicalMaterial",0x41cde172acac1d53:"SubsurfaceProfile",0x407cde1a593e47cf:"StaticMesh",0x42d93e6acfce1861:"SkeletalMesh",0x6300bfd362d4e28b:"Skeleton",0x6ce65259da8a872c:"PhysicsAsset",0x409ec78c8b98f8fa:"AnimSequence",0x51361fdbc40aeecc:"AnimMontage",0x572b28acd87d6d7e:"BlendSpace",0x6c00f707978c8ef5:"AnimBlueprintGeneratedClass",0x592e287517be373b:"GeometryCollection",0x6bbf41996f7e51f0:"GeometryCache",0x7b1116829423f7c1:"World",0x6b62d0815847a520:"BlueprintGeneratedClass",0x7b8216c7b4301b72:"WidgetBlueprintGeneratedClass",0x44f26264628e498d:"SoundWave",0x48de456ac7d98346:"SoundCue",0x480aba6c436bcf98:"SoundClass",0x45d7f0fff13ee9be:"MetaSoundSource",0x71e24a29987bd1ed:"DataTable",0x51996983c1f0bb71:"CurveTable",0x70289fb93f770603:"StringTable",0x713733715d2f9eaa:"Font",0x43c69f95185193e3:"FontFace",0x69d2cd4f296d360f:"UserDefinedEnum",0x4882920a53c21dde:"UserDefinedStruct",0x65936d65a6572c22:"UserDefinedStruct",0x5c53005e6b2a3f46:"NiagaraSystem",0x748b5a227576230a:"NiagaraEmitter",0x7f5ea705ff713068:"ParticleSystem",0x4889cd02cf5483b0:"LevelSequence",0x4376ccf6eaa5fb6c:"MapBuildDataRegistry",0x75efc96abc5096ea:"LandscapeLayerInfoObject",0x730b96c9258c15cd:"CurveFloat",0x6505e0a8a4feb320:"PaperSprite"}
_u=lambda b,at:struct.unpack_from("<I",b,at)[0]
def dds(b):
    if b[:4]!=b"DDS " or len(b)<128 or _u(b,4)!=124:return None
    high,wide=struct.unpack_from("<II",b,12);mips=_u(b,28);code=b[84:88];cube=bool(_u(b,112)&0x200)
    if code==b"DX10" and len(b)>=148:n=_u(b,128);name=FORMATS.get(n,f"DXGI {n}");cube|=bool(_u(b,136)&4)
    elif _u(b,80)&4:name={b"DXT1":"BC1",b"DXT3":"BC2",b"DXT5":"BC3",b"ATI1":"BC4",b"BC4U":"BC4",b"ATI2":"BC5",b"BC5U":"BC5"}.get(code,code.decode("ascii","replace"))
    else:name=f"plain, {_u(b,88)} bits"
    return {"what":"texture","by":"the header of the .dds","format":name,"width":wide,"height":high,"mips":max(mips,1),"cube":cube}
def nif(b):
    """A model: which game wrote it, its parts and the textures and materials that it names."""
    end=b.find(b"\n",0,64)
    if not b.startswith((b"Gamebryo File Format, Version ",b"NetImmerse File Format, Version ")) or end<0:return None
    out={"what":"model","by":"the header of the .nif","version":b[:end].rsplit(b" ",1)[1].decode("ascii","replace")}
    try:
        version=_u(b,end+1);at=end+5
        if version<0x14000003:return out|{"names":_named(b)}
        little=b[at];_,n,stream=struct.unpack_from("<III",b,at+1);at+=13
        if version!=0x14020007 or little!=1:return out|{"names":_named(b)}
        def short():
            nonlocal at
            k=b[at];at+=1+k
        short()
        if stream>130:at+=4
        short();short()
        if stream>=130:short()
        kinds=struct.unpack_from("<H",b,at)[0];at+=2;names=[]
        for _ in range(kinds):k=_u(b,at);names.append(b[at+4:at+4+k].decode("ascii","replace"));at+=4+k
        if len(b)<at+2*n or any(not re.fullmatch(r"\w[\w:]*",x) for x in names):raise ValueError
        parts=Counter(names[x&0x7fff] for x in struct.unpack_from(f"<{n}H",b,at))
    except (struct.error,IndexError,ValueError):return out|{"names":_named(b),"note":"its table of parts cannot be read"}
    return out|{"stream":stream,"game":NIF_GAMES.get(stream),**({"holds":"movement"} if n and names[struct.unpack_from("<H",b,at)[0]&0x7fff]=="NiControllerSequence" else {}),"parts":dict(parts.most_common(12)),"names":_named(b)}
def _named(b):
    """Paths of textures and materials that lie in the bytes with their length in front. What follows a name says nothing: it can be the length of the next one, and that can look like a letter."""
    out=set()
    for m in re.finditer(rb"(?i)\.(?:dds|bgsm|bgem|mat)",b):
        e=m.end()
        for n in range(5,min(261,e-3)):
            if not 32<=b[e-n]<127:break
            if _u(b,e-n-4) in (n,n+1):out.add(b[e-n:e].decode("ascii"));break
    return sorted(out,key=str.lower)[:60]
SPIRV={0:"vertex",1:"hull",2:"domain",3:"geometry",4:"pixel",5:"compute",5267:"amplification",5268:"mesh",5313:"ray generation",5314:"ray intersection",5315:"ray any hit",5316:"ray closest hit",5317:"ray miss",5318:"ray callable",5364:"amplification",5365:"mesh"}
def _entry(b):
    """The stage of a shader of Vulkan, from the entry points at its beginning. More than one stage is told as a list."""
    at=20;out=[]
    while at+8<=len(b):
        n,op=_u(b,at)>>16,_u(b,at)&65535
        if not n or op==54:break  # functions begin here
        if op==15:out.append(SPIRV.get(_u(b,at+4),str(_u(b,at+4))))
        at+=4*n
    out=sorted(set(out));return {"stage":out[0] if len(out)==1 else out} if out else {}
def shader(b):
    """A shader of DirectX, at the start or a little behind it, as Unreal Engine keeps them; or one of Vulkan."""
    if b[:4]==b"\x03\x02\x23\x07" and len(b)>=20:return {"what":"shader","by":"the header of SPIR-V","api":"Vulkan","version":f"SPIR-V {b[6]}.{b[5]}",**_entry(b)}
    at=b.find(b"DXBC",0,1024)
    if at<0 or len(b)<at+32:return None
    one,size,n=struct.unpack_from("<III",b,at+20)
    if one!=1 or not 1<=n<=64 or at+size>len(b) or at+32+4*n>len(b):return None
    out={"what":"shader","by":"the container of DirectX"};parts=[]
    for p in struct.unpack_from(f"<{n}I",b,at+32):
        if p+12>size:return None
        k=b[at+p:at+p+4];parts.append(k.decode("ascii","replace"))
        if k in (b"SHDR",b"SHEX",b"DXIL"):
            v=_u(b,at+p+8);out|={"stage":STAGES.get(v>>16,str(v>>16)),"model":f"{v>>4&15}.{v&15}"}
    # A shader model from 6 on only runs on DirectX 12. An older one may be for DirectX 11 or 12: the shader does not say.
    out["api"]="DirectX 12" if "DXIL" in parts else "DirectX 11 or 12" if "model" in out else "DirectX";out["parts"]=parts;return out
def _batch(b,at):
    """(names, place behind them) of a list of names of Unreal Engine 5."""
    n,size=struct.unpack_from("<II",b,at);at+=8
    if not n:return [],at-4
    if n>2_000_000 or b[at:at+8]!=b"\0\0\x64\xc1\0\0\0\0":raise ValueError("no list of names")
    at+=8+8*n;heads=b[at:at+2*n];at+=2*n;out=[]
    if len(heads)!=2*n or at+size>len(b):raise ValueError("no list of names")
    for i in range(n):
        k=(heads[2*i]&127)<<8|heads[2*i+1]
        if heads[2*i]&128:at+=at&1;out.append(b[at:at+2*k].decode("utf-16-le","replace"));at+=2*k
        else:out.append(b[at:at+k].decode("utf-8","replace"));at+=k
    return out,at
def classes(path,shared=None):
    """{number: name} of the classes that the engine itself brings, from global.utoc beside a container or the one that is given. Empty when it is not there or not read."""
    from .uestore import Pack
    p=Path(shared) if shared else Path(path).with_name("global.utoc")
    if not p.is_file():return {}
    try:
        pack=Pack(p);row=next(r for r in pack.rows if r["path"].endswith("05") and r["size"]<=MOST_ONE);b=b"".join(pack.pieces(row));names,at=_batch(b,0);n=_u(b,at);out={}
        for word,_,own,_,_ in struct.iter_unpack("<IIQQQ",b[at+4:at+4+32*n]):out[own]=names[word&0x3fffffff]
        return out
    except (ValueError,OSError,StopIteration,struct.error,IndexError):return {}
def zen(b,known):
    """An asset of Unreal Engine 5 in the form that the engine loads: its class, what it needs and, for a texture, its format and size."""
    if len(b)<64 or _u(b,0)>1:return None
    size=_u(b,4)
    if not 64<=size<=len(b):return None
    for places in (7,5):
        at=24+4*places;off=struct.unpack_from(f"<{places}i",b,24)
        if any(not at<=x<=size for x in off) or list(off)!=sorted(off):continue
        if _u(b,0):at+=20+20*_u(b,at+16)
        names=None
        # Newer versions keep two more places in front of the names.
        for skip in (0,8):
            try:names,_=_batch(b,at+skip)
            except (ValueError,struct.error,IndexError):pass
            if names:break
        if names:break
    else:return None
    own=[];end=off[3]
    for i in range(off[2],end-71,72):
        name,_,outer,kind=struct.unpack_from("<IIQQ",b,i+16);own.append((names[name] if name<len(names) else "?",known.get(kind) or CLASSES.get(kind),outer))
    # The asset itself lies directly in the package and has its name; other things may lie beside it.
    leaf=names[_u(b,8)].rsplit("/",1)[-1] if _u(b,8)<len(names) else "";top=[x for x in own if x[2]==2**64-1];main=next((x for x in top if x[0].lower() in (leaf.lower(),leaf.lower()+"_c")),top[0] if len(top)==1 else None)
    out={"what":"asset","by":"the header that Unreal Engine 5 loads","class":main[1] if main else None,"objects":len(own)};needs=[]
    if places==7 and off[6]+4<=size:
        try:needs=_batch(b,off[6])[0]
        except (ValueError,struct.error):pass
    if needs:out["needs"]=[x for x in needs if not x.startswith("/Script/")][:60]
    c=out["class"] or ""
    out["what"]=_what(c)
    if out["what"]=="texture":out|=pixels(b,size) or {}
    return out
def _what(c):return "texture" if re.match(r"(Volume)?Texture|CurveLinearColorAtlas|LightMapTexture|ShadowMapTexture",c) and "Collection" not in c else "material" if c.startswith(("Material","SubsurfaceProfile")) else "model" if c in ("StaticMesh","SkeletalMesh","GeometryCollection","DynamicMesh","GeometryCache") else "movement" if c=="AnimSequence" else "map" if c=="World" else "sound" if c.startswith(("Sound","MetaSound")) else "asset"
def lists(b):
    """The lists in front of an asset in the form of Unreal Engine 4, which 5 still writes into a .pak. A published game leaves the version out, so the lists are found by how they close: each begins where the one before it ends.
    (what it brings: [(kind, name)], its objects: [(name, class, what it lies in, marks, where its size stands, in how many bytes)]), or None."""
    u=lambda o:struct.unpack_from("<i",b,o)[0]
    def text(o):
        n=u(o)
        if not -1024<=n<=1024 or o+4+abs(n)*(2 if n<0 else 1)>len(b):raise ValueError("no text")
        return (b[o+4:o+3+n].decode("utf-8","replace"),o+4+n) if n>0 else (b[o+4:o+2-2*n].decode("utf-16-le","replace"),o+4-2*n) if n else ("",o+4)
    try:
        form=u(4)
        if b[:4]!=b"\xc1\x83\x2a\x9e" or not -9<=form<=-5:return None
        at=8+4+4+(4 if form<=-8 else 0)+4+(24 if form<=-9 else 0);n=u(at);at+=4
        if not 0<=n<=500:return None
        for _ in range(n):at+=20;at=text(at)[1] if form==-5 else at
        _,at=text(at+(4 if form>-9 else 0));count,start=u(at+4),u(at+8);at+=12
        if not 0<count<=200_000 or not at<start<len(b):return None
        for i in range(at,min(at+40,len(b)-16),4):
            ours,own,theirs,far=struct.unpack_from("<4i",b,i)
            # A record of an import has 28 bytes, and up to 12 more in newer versions.
            if 0<ours<=100_000 and 0<theirs<=100_000 and start<far<own<len(b) and own-far in [theirs*k for k in (28,32,36,40)]:break
        else:return None
        long=(own-far)//theirs;ends=[(x-own)//ours for k in range(i+16,min(i+44,len(b)-4),4) if (x:=u(k))>own and x<=len(b) and not (x-own)%ours and 60<=(x-own)//ours<=140]
        if not ends:return None
        size=ends[0]
        for more in (4,0):  # the hash of each name, which came later
            names=[];o=start
            try:
                for _ in range(count):t,o=text(o);o+=more;names.append(t)
            except (ValueError,struct.error):continue
            if o<=far:break
        else:return None
        name=lambda o:names[k] if 0<=(k:=u(o))<count else "?";brought=[(name(far+j*long+8),name(far+j*long+20)) for j in range(theirs)];own_=[]
        for j in range(ours):
            e=own+j*size;late=4 if size>72 else 0;c=u(e);own_.append((name(e+12+late),brought[-c-1][1] if 0<-c<=theirs else None,u(e+8+late),u(e+20+late),e+24+late,8 if late else 4))
    except (ValueError,struct.error,IndexError):return None
    return brought,own_
def old(b):
    """An asset in the form of Unreal Engine 4: its class and what it needs."""
    if (r:=lists(b)) is None:return None
    brought,own_=r
    # What others may use (public) and what stays by itself (standalone) is the asset; its parts lie in it.
    top=[x for x in own_ if x[2]==0];main=top[0] if len(top)==1 else next((x for x in top if x[3]&3==3),None) or next((x for x in top if (x[1] or "").endswith("GeneratedClass")),None);c=main[1] if main else None
    out={"what":_what(c or ""),"by":"the lists of a .uasset of Unreal Engine 4 and 5","class":c,"objects":len(own_)};needs=[n for k,n in brought if k=="Package" and not n.startswith("/Script/")]
    if needs:out["needs"]=needs[:60]
    if out["what"]=="texture":out|=pixels(b) or {}
    return out
# How makers of Unreal name their files. Only for what is not opened: the class is the answer, a name is a guess.
_CALLED={"texture":"t tx tex","model":"sm sk skm","movement":"as anim","material":"m mi mat mf mpc mx","other":"bp wbp abp am bs s sfx cue sc mus ns p fx phat pa phys pm c crv cv dt da e f st ga ge lvl map skel rig controlrig"};_CALLED={x:k for k,v in _CALLED.items() for x in v.split()}
_ENDED={"mesh":"model","staticmesh":"model","skeletalmesh":"model","texture":"texture","tex":"texture","normal":"texture","normalmap":"texture","basecolor":"texture","albedo":"texture","diffuse":"texture","roughness":"texture","anim":"movement","animation":"movement","mat":"material","material":"material","inst":"material","skeleton":"other","physicsasset":"other","layerinfo":"other"}
_FOLDER=(("texture",r"textures?|texs?"),("model",r"(?:static|skeletal)?mesh(?:es)?|geometr(?:y|ies)|models?"),("movement",r"anim(?:s|ations?)?"),("material",r"materials?|materialfunctions?"),("other",r"blueprints?|sounds?|audio|maps?|levels?|effects|fx|physical|niagara|functions?"))
def called(path):
    """What the name of a .uasset makes it: (texture, model, movement, material or other, by what), or (None, None)."""
    *folders,leaf=path.replace("\\","/").lower().split("/");parts=leaf.rsplit(".",1)[0].split("_")
    if len(parts)>1 and parts[0] in _CALLED:return _CALLED[parts[0]],"the beginning of its name"
    if len(parts)>1 and parts[-1] in _ENDED:return _ENDED[parts[-1]],"the end of its name"
    for f in reversed(folders):
        for k,p in _FOLDER:
            if re.fullmatch(p,f):return k,"its folder"
    return None,None
def pixels(b,at=0):
    """Format, size and levels of a texture of Unreal Engine: the numbers that lie around the name of its format."""
    for m in re.finditer(rb"PF_\w{1,40}\0",b[at:]):
        i=at+m.start();e=at+m.end()
        if i<16 or e+8>len(b) or _u(b,i-4)!=len(m[0]):continue
        wide,high,more=struct.unpack_from("<III",b,i-16);e+=8 if more>>30&1 else 0
        if e+8>len(b):continue
        first,mips=struct.unpack_from("<ii",b,e)
        if 0<wide<=65536 and 0<high<=65536 and 0<=first<=20 and 0<=mips<=20:return {"format":m[0][3:-1].decode(),"width":wide,"height":high,"mips":mips,"slices":more&0x1fffffff,"cube":bool(more>>31)}
    return None
_IMAGE=re.compile(rb"(?i)\.(?:dds|png|tga|jpe?g|bmp)(?![\w.])");_EDGE=re.compile(rb"[<>\"\x00-\x1f]")
def open_model(b):
    """A model in one of the open text forms that OpenMW and others load: COLLADA, or the scene of OpenSceneGraph."""
    form="COLLADA" if b"<COLLADA" in b[:2000] else "OpenSceneGraph" if b[:12] in (b"#Ascii Scene",) else None
    if not form:return None
    # From each ending back to the edge of its text: a model has millions of numbers, and only few names.
    names={_EDGE.split(b[max(0,m.start()-250):m.end()])[-1].strip().removeprefix(b"file://").decode("utf-8","replace") for m in _IMAGE.finditer(b)}
    return {"what":"model","by":"the first lines of "+form,"version":form,"names":sorted(names,key=str.lower)[:60]}
def plugin(b):
    """The data of a game of Bethesda or of OpenMW. Only names in records that are not packed are seen, so an absent name proves nothing."""
    if b[:4] not in (b"TES3",b"TES4") or len(b)<24:return None
    found={m[0].decode("cp1252") for m in re.finditer(rb"(?i)[\x20-\x7e]{3,250}\.(?:dds|tga|nif|dae|bgsm|bgem|mat)(?=\0)",b)}
    return {"what":"game data","by":"the signature of the plugin","version":b[:4].decode(),"names":sorted(found,key=str.lower)[:2000]}
def one(b,known,name=""):
    # The last byte of a piece without a name says what it is: 8 and 9 are shaders. Oodle at its start (8C) means that what follows cannot be read.
    if name.startswith("(no name)/") and name[-2:] in ("08","09") and len(b)>20:
        r=shader(b) if b[0]!=0x8c else None
        return r or {"what":"shader","by":"the kind of the piece in the container","group":True,"note":"packed with Oodle" if b[0]==0x8c else "its form is not read here"}
    r=dds(b) or nif(b) or shader(b) or zen(b,known) or open_model(b) or plugin(b)
    if r:return r
    if b[:4]==b"\xc1\x83\x2a\x9e":return old(b) or {"what":"asset","by":"the signature of a .uasset","note":"in the form of the editor or of an older engine. Its class is not read here"}
    if b[:8]==b"\x57\xe0\xe0\x57\x10\xc0\xc0\x10":
        from . import hkx
        return hkx.what(b)
    if b[:4]==b"CR2W":
        from . import cr2w
        try:return cr2w.what(b)
        except ValueError:return {"what":"asset","by":"the signature of REDengine 4"}
    if b[:4] in (b"RYHP",b"PHYR"):
        from . import phyre
        return phyre.what(b)
    p=pixels(b)
    return {"what":"texture","by":"the name of a format of Unreal Engine with its numbers",**p} if p else None
def survey(path,*,find=None,shared=None,most=MOST_ROWS,read=MOST_READ):
    """What a package holds, with counts for the whole of what was read. partial says that a limit was reached."""
    from . import inside
    path=Path(path);kind=inside.pack_kind(path);pack=inside.PACKS[kind](path);known=classes(path,shared) if kind=="UTOC" else {};rows=[];counts=Counter();left={};total=0;looked=0;apis=Counter();forms=Counter();kinds=Counter();more=0
    for r in pack.rows:
        if find and find.casefold() not in r["path"].replace("\\","/").casefold():continue
        for m in re.findall(r"PCD3D_SM\d|SF_VULKAN_\w+|VULKAN_\w+|SF_METAL\w*|METAL_\w+",r["path"]) if r["path"].endswith(".ushaderbytecode") else ():apis["name of a shader library: "+m]+=1
        why=r["problem"] or ("large" if r["size"]>MOST_ONE else "limit" if total+r["size"]>read else None)
        if why:left[why]=left.get(why,0)+1;continue
        try:b=b"".join(pack.pieces(r));x=one(b,known,r["path"] if kind=="UTOC" else "")
        except (ValueError,OSError):left["damaged"]=left.get("damaged",0)+1;continue
        except struct.error:x=None
        total+=len(b);looked+=1
        if not x:counts["not recognised"]+=1;continue
        counts[x["what"]]+=1
        if x["what"]=="shader":apis[x.get("api","not told: ")+x["note"] if "note" in x else x["api"]+(f", shader model {x['model']}, {x['stage']}" if "model" in x else "")]+=1
        elif x["what"]=="texture" and x.get("format"):forms[x["format"]]+=1
        if x.get("class"):kinds[x["class"]]+=1
        if len(rows)<most:rows.append({"path":r["path"].replace("\\","/"),**{k:v for k,v in x.items() if v not in (None,[],{})}})
        else:more+=1
    return {"schema_version":1,"kind":"assets","classification":"observed","package":kind,"files":len(pack.rows),"looked_at":looked,"bytes_read":total,"counts":dict(counts.most_common()),"textures":dict(forms.most_common()),"classes":dict(kinds.most_common(60)),"shaders":dict(apis.most_common(40)),"without_content":left,"names_of_classes":len(known) or None,"rows":rows,"partial":bool(more or "limit" in left),"scope":"Each row rests on the bytes of the file, as \"by\" says. What was not read or not recognised is counted. That a package holds shaders of an API does not prove which one the game uses on a computer."}
