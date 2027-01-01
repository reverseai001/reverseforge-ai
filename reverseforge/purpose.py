"""What a texture is for, from everything that says something about it: the slot of the material that uses it, its format, its pixels, its name.

    slots(folder)                 what the materials of an open project (Unity, Godot, glTF, .nif) say about its textures
    learn(folder)                 the habits of names in it, kept in the memory of the engine: words and counts, no name of a file or project
    tell(name, ...)               {purpose, treat, trust, by, against} for one texture
    one(file, materials)          the same for a file, with its pixels and format, and the materials of its project

A slot is an answer, everything else is a hint with a measured weight (benchmarks/results/purpose-1.json). A habit of names is learned from materials: whoever calls
the normal maps of one project `_nrm` helps the next project, in which no file is the same. Several projects count more than many files of one, a habit of the same
engine more than one of another, and a source that was wrong can be taken back. No model is trained."""
import hashlib
import itertools
import json
import re
import secrets
import time
from collections import Counter,defaultdict
from pathlib import Path
from . import memory
from .evidence import is_link,load_object
from .largefiles import MIB
from .texture_names import ROLES

PURPOSES=("color","normal","roughness","metallic","ao","height","packed","mask","emissive","specular","subsurface")
TREAT={"color":"color","emissive":"color","normal":"normal"}  # everything else is data: each channel by itself, without a model that knows photographs
PACKED=(".bsa",".ba2",".archive");PICTURES=(".png",".jpg",".jpeg",".tga",".tif",".tiff",".bmp",".dds",".psd",".exr",".hdr",".webp");SEED=Path(__file__).with_name("texture_habits.json");MOST_FILES=200_000;MOST_MODELS=20_000;MOST_TEXT=16*MIB
# How often a texture of each purpose looks like this: 1,400 textures of 5 public projects whose materials say what they are, each project with the same weight.
LOOKS={"vectors":{"normal":.93},"gray":{"color":.14,"roughness":.95,"metallic":.71,"ao":.98,"height":.98,"mask":.85,"emissive":.38,"subsurface":.56,"specular":.4},"colored":{"color":.81,"normal":.02,"metallic":.11,"packed":.97,"emissive":.49,"subsurface":.33,"specular":.5},"flat":{"color":.05,"normal":.05,"roughness":.05,"metallic":.17,"height":.02,"mask":.15,"packed":.03,"emissive":.12,"subsurface":.11,"specular":.1}}
# What a format can hold. Two channels are a normal map (or two masks), one channel is no color, and a mark for sRGB is only set on what the eye sees.
FORMATS={"bc5":{"normal":.9,"packed":.1},"bc4":{"roughness":.2,"metallic":.1,"ao":.2,"height":.2,"mask":.25,"specular":.1},"srgb":{"color":.75,"emissive":.15,"specular":.08,"packed":.02}}
KIN={"color":.95}
UNITY={"color":"MainTex BaseMap BaseColorMap BaseColor DetailAlbedoMap Albedo AlbedoMap Diffuse DiffuseMap","normal":"BumpMap NormalMap DetailNormalMap BentNormalMap NormalMapOS Normal NormalTexture","packed":"MetallicGlossMap MaskMap ChannelMap","metallic":"MetallicMap","specular":"SpecGlossMap SpecularColorMap","ao":"OcclusionMap","emissive":"EmissionMap EmissiveColorMap","height":"ParallaxMap HeightMap","mask":"DetailMask","subsurface":"ThicknessMap SubsurfaceMaskMap"};UNITY={w:k for k,v in UNITY.items() for w in v.split()}
GLTF={"baseColorTexture":"color","diffuseTexture":"color","normalTexture":"normal","clearcoatNormalTexture":"normal","metallicRoughnessTexture":"packed","occlusionTexture":"ao","emissiveTexture":"emissive","specularGlossinessTexture":"specular","specularColorTexture":"specular","specularTexture":"specular","thicknessTexture":"subsurface","transmissionTexture":"mask"}
GODOT={"albedo":"color","detail_albedo":"color","normal":"normal","detail_normal":"normal","roughness":"roughness","metallic":"metallic","ao":"ao","emission":"emissive","heightmap":"height","orm":"packed","subsurf_scatter":"subsurface"}
NIF={"color":"color","normal":"normal","glow":"emissive","height":"height","environment mask":"mask"}
# The names that materials of REDengine 4 give to their textures: the first of each row stand in public mods, the others are words of the engine that say themselves what they are.
RED={"color":"DiffuseTexture Diffuse SecondaryDiffuseAlpha BaseColor BaseColorTexture Albedo","normal":"NormalTexture Normal GlobalNormal","mask":"MaskTexture SecondaryMask AlphaMask Strand_Alpha","roughness":"Roughness RoughnessTexture","metallic":"Metalness MetalnessTexture","emissive":"Emissive EmissiveTexture"};RED={w:k for k,v in RED.items() for w in v.split()}
# PhyreEngine: the samplers that public readers of two games name. A game may call its own otherwise, and then nothing is said.
PHYRE={"DiffuseMapSampler":"color","TextureSampler":"color","DiffuseSampler":"color","NormalMapSampler":"normal","NormalSampler":"normal","SpecularMapSampler":"specular","GlowMapSampler":"emissive"}

# ---- what materials say

def _unity(files,text):
    names={}
    for p in files.get(".meta",()):
        if p.name[:-5].lower().endswith(PICTURES) and (m:=re.search(r"^guid: (\w{32})",text(p),re.M)):names[m[1]]=p.with_suffix("")
    if names:
        for p in files.get(".mat",()):
            for slot,guid in re.findall(r"- _?(\w+):\s*\n\s*m_Texture: \{fileID: -?\d+, guid: (\w{32})",text(p)):
                if guid in names and (k:=UNITY.get(re.sub(r"\d$","",slot))):yield names[guid],k,"unity"
def _gltf(files,text):
    for p in (*files.get(".gltf",()),*files.get(".glb",())):
        try:
            if p.suffix.lower()==".glb":
                with p.open("rb") as f:
                    head=f.read(20);n=int.from_bytes(head[12:16],"little")
                    if head[:4]!=b"glTF" or n>MOST_TEXT:continue
                    d=json.loads(f.read(n))
            else:d=json.loads(text(p))
            images=[x.get("uri","") for x in d.get("images",[])];shown=[images[t["source"]] if 0<=t.get("source",-1)<len(images) else "" for t in d.get("textures",[])];todo=[("",m) for m in d.get("materials",[])]
            while todo:
                key,o=todo.pop()
                if isinstance(o,list):todo+=[(key,x) for x in o]
                elif isinstance(o,dict):
                    i=o.get("index")
                    if key in GLTF and type(i) is int and 0<=i<len(shown) and shown[i] and not shown[i].startswith("data:"):yield p.parent/shown[i].replace("%20"," "),GLTF[key],"gltf"
                    todo+=list(o.items())
        except (ValueError,TypeError,AttributeError,OSError):continue
def _godot(files,text):
    for p in (*files.get(".tres",()),*files.get(".tscn",())):
        t=text(p);known={}
        for line in re.findall(r"^\[ext_resource [^\n]*\]",t,re.M):
            a=re.search(r'\bpath="([^"]+)"',line);i=re.search(r'\bid="?(\w+)',line)
            if a and i:known[i[1]]=a[1]
        for slot,i in re.findall(r'^(\w+)_texture = ExtResource\(\s*"?(\w+)',t,re.M):
            if slot in GODOT and i in known:yield Path(known[i]),GODOT[slot],"godot"
def _nif(files,text):
    from . import inside,nif
    def models():
        for p in files.get(".nif",()):yield p.read_bytes
        for p in (*files.get(".bsa",()),*files.get(".ba2",())):
            try:pack=inside.PACKS[inside.pack_kind(p)](p)
            except (ValueError,OSError):continue
            for r in pack.rows:
                if r["path"].lower().endswith(".nif") and not r["problem"] and r["size"]<=MOST_TEXT:yield lambda:b"".join(pack.pieces(r))
    for read in itertools.islice(models(),MOST_MODELS):
        try:good,_=nif.shapes(nif.Nif(read()))
        except (ValueError,IndexError,OSError):continue
        for s in good:yield from ((Path(t.replace("\\","/")),NIF[k],"creation") for k,t in s.material().get("textures",{}).items() if k in NIF)
def red(pack):
    """The content of each material and model of an .archive or of a game of PhyreEngine, and of each row without a name: its own first bytes say whether it is one."""
    for r in pack.rows:
        if (r["path"].lower().endswith((".mi",".mesh",".phyre")) and not r["path"].lower().endswith(".dds.phyre") or r["path"].startswith("(no name)/")) and not r["problem"] and r["size"]<=MOST_TEXT:
            try:yield b"".join(pack.pieces(r))
            except (ValueError,OSError):continue
def worn(b):
    """[(path of a texture, what for)] of a material of REDengine 4, on its own (.mi) or inside a model (.mesh), or of a model of PhyreEngine; None when it is none of them or cannot be read."""
    from . import cr2w,phyre,phyre_mesh,redmesh
    if b[:4]==phyre.MAGIC:
        try:f=phyre.File(b);all_=list(phyre_mesh.materials(f).values()) if f.all("PMaterial") else None
        except ValueError:return None
        return None if all_ is None else [(t.replace("\\","/"),PHYRE[k]) for use in all_ for k,t in use.items() if k in PHYRE]
    if b[:4]!=cr2w.MAGIC:return None
    try:f=cr2w.File(b);kind=f.objects[0].type if f.objects else None;all_=[redmesh.textures(f)] if kind=="CMaterialInstance" else list(redmesh.materials(f.unpacked()).values()) if kind=="CMesh" else None
    except ValueError:return None
    return None if all_ is None else [(t.replace("\\","/"),RED[k]) for use in all_ for k,t in use.items() if k in RED]
def _red(files,text):
    from . import inside
    def all_():
        for p in (*files.get(".mi",()),*files.get(".mesh",())):yield p.read_bytes()
        for p in files.get(".archive",()):
            try:yield from red(inside.PACKS[inside.pack_kind(p)](p))
            except (ValueError,OSError):continue
    for b in itertools.islice(all_(),MOST_MODELS):yield from ((Path(t),k,"redengine") for t,k in worn(b) or ())
def slots(folder):
    """{(folder in lower case, name): (purpose, engine)} of the textures that materials in this folder name in one way only, and how many are named in two."""
    folder=Path(folder);files=defaultdict(list)
    if is_link(folder) or not (folder.is_dir() or folder.is_file() and folder.suffix.lower() in PACKED):raise ValueError("Expected a folder, or a .bsa, .ba2 or .archive")
    n=0
    for p in folder.rglob("*") if folder.is_dir() else (folder,):
        n+=1
        if n>MOST_FILES:raise ValueError("This folder holds too many files")
        if p.suffix.lower() in (".meta",".mat",".gltf",".glb",".tres",".tscn",".nif",".mi",".mesh",*PACKED) and not is_link(p) and p.is_file() and (p.suffix.lower() in PACKED or p.stat().st_size<=(256*MIB if p.suffix.lower()==".glb" else MOST_TEXT)):files[p.suffix.lower()].append(p)
    text=lambda p:p.read_text(encoding="utf-8",errors="replace");said=defaultdict(set);engine={}
    for read in (_unity,_gltf,_godot,_nif,_red):
        for p,k,e in read(files,text):key=(p.parent.as_posix().casefold(),p.name);said[key].add(k);engine[key]=e
    for v in said.values():
        if v=={"ao","packed"}:v.discard("ao")  # one picture for occlusion, roughness and metal
    return {k:(next(iter(v)),engine[k]) for k,v in said.items() if len(v)==1},sum(len(v)>1 for v in said.values())

# ---- habits of names

def signs(name):
    """What a name shows, the end first: its last word, its last two, and the words before."""
    t=[w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+",re.sub(r"\.\w{2,4}$","",name.replace("\\","/").rsplit("/",1)[-1]))];t=[w for w in t if w not in ("k","jpg","png")]
    return ([("end",t[-1])] if t else [])+([("end",t[-2]+" "+t[-1])] if len(t)>1 else [])+[("in",w) for w in dict.fromkeys(t[:-1]) if len(w)>1]
def habits(rows):
    """{sign: {purpose: count}} of [(name, purpose)]. A habit repeats, and it goes with one purpose. A word that goes with all of them is the name of a thing, and that is
    nobody's business: a word in the middle only counts when it is also a habit at the end, or a common word for a purpose."""
    out=defaultdict(Counter)
    for name,k in sorted(set(rows)):
        for s in signs(name):out[s][k]+=1
        out[("none","")][k]+=1
    good=lambda v:sum(v.values())>=3 and max(v.values())>=.75*sum(v.values());ends={w for (place,w),v in out.items() if place=="end" and good(v)};common=set().union(*ROLES.values())
    top=lambda v:max(v,key=v.get);told=lambda w:" " in w and w.split()[1] in ends and top(out[("end",w.split()[1])])==top(out[("end",w)])  # "tree normal" says no more than "normal"
    keep={s:v for s,v in out.items() if s[0]=="none" or good(v) and (not told(s[1]) if s[0]=="end" else s[1] in ends|common)}
    lists=words()[1];bare=Counter(k for name,k in sorted(set(rows)) if _open(name) and not any(s in lists for s in signs(name)))
    return keep|({("plain",""):bare} if sum(bare.values())>=3 else {})
def _open(name):
    """Whether a name has no short ending, as in door_g or bear_sk: such an ending says something, also when nobody here knows what."""
    return not re.search(r"[^/ _.-][ _.-][a-z]{1,3}$",plain(name))
def _bare(known,engine):
    """What a name that shows nothing means in this engine, {purpose: share}, or None. In the Creation Engine the plain name is the color and every other map has an ending; in Unity each project does it
    in its own way. So this only counts when at least four sources of the same engine tell it, and four of five of them say the same (benchmarks/results/purpose-3.json)."""
    v=[c for e,h in known if engine and e==engine and (c:=h.get(("plain","")))]
    if len(v)<4:return None
    top=Counter(k for c in v if (k:=max(c,key=c.get)) and c[k]>=.75*sum(c.values())).most_common(1)
    if not top or top[0][1]<.8*len(v):return None
    whole=.25;p=dict.fromkeys(PURPOSES,.25/len(PURPOSES))
    for c in v:
        n=sum(c.values());w=n/(n+2);whole+=w
        for k,x in c.items():p[k]+=w*x/n
    return {k:x/whole for k,x in p.items()}
def _table(db):
    db.execute("CREATE TABLE IF NOT EXISTS habits(source TEXT NOT NULL,engine TEXT NOT NULL,place TEXT NOT NULL,word TEXT NOT NULL,purpose TEXT NOT NULL,count INTEGER NOT NULL,at INTEGER NOT NULL,state TEXT NOT NULL,PRIMARY KEY(source,engine,place,word,purpose))")
def _source(db,folder):
    """A mark for this folder that only this computer can make again, so that the same project replaces what it taught and does not count twice."""
    r=db.execute("SELECT value FROM about WHERE key='salt'").fetchone()
    if not r:r=(secrets.token_hex(16),);db.execute("INSERT INTO about VALUES('salt',?)",r)
    return "S-"+hashlib.sha256((r[0]+str(Path(folder).resolve())).encode()).hexdigest()[:16]
def learn(folder,*,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    known,two=slots(folder);by=defaultdict(list)
    for (_,name),(k,e) in known.items():by[e].append((name,k))
    if not known:raise ValueError("No material in this folder names a texture in a way that is read here (Unity, Godot, glTF, .nif)")
    s,n=keep(folder,by);return {"status":"learned","source":s,"textures":len(known),"named_two_ways":two,"purposes":dict(Counter(k for k,_ in known.values())),"engines":sorted(by),"signs":n,"kept":"words of names and counts. No path, no name of a file or of the project"}
def keep(folder,by):
    """by: {engine: [(name, purpose)]} of this folder or package, in place of what it taught before. (mark of the source, how many signs)"""
    now=int(time.time());n=0
    with memory._open() as db:
        _table(db);s=_source(db,folder);db.execute("DELETE FROM habits WHERE source=?",(s,))
        for e,rows in by.items():
            for (place,word),c in habits(rows).items():
                for k,x in c.items():db.execute("INSERT INTO habits VALUES(?,?,?,?,?,?,?,'used')",(s,e,place,word,k,x,now));n+=1
    return s,n
def forget(source,why):
    """A source that taught something wrong counts no more. Its rows stay, with the state of it, until the project is learned again."""
    with memory._open() as db:
        _table(db)
        if not db.execute("UPDATE habits SET state=? WHERE source=?",("not used: "+memory._clean(why,200),source)).rowcount:raise ValueError("This source is not known")
    return {"status":"not used any more","source":source}
def families(paths,known=None):
    """The textures that stand beside one with the same name and an ending for something else, as door.dds beside door_n.dds: paths in lower case, without their ending.
    In four public projects all 17 textures of this kind, whose name says nothing by itself, are colors (benchmarks/results/purpose-2.json)."""
    known=sources() if known is None else known;ends={}
    def other(w):
        if w not in ends:c=sum((h.get(("end",w),Counter()) for _,h in known),Counter());ends[w]=bool(c) and TREAT.get(max(c,key=c.get))!="color"
        return ends[w]
    out=set()
    for p in paths:
        m=re.fullmatch(r"(.*[^/ _.-])[ _.-]([a-z]{1,16})",plain(p))
        if m and other(m[2]):out.add(m[1])
    return out
def plain(path):return re.sub(r"\.\w{2,4}$","",path.replace("\\","/")).casefold()
def words():
    """The word lists of texture_names, as a first source of habits."""
    return "",{(place,w):Counter({"packed" if k=="gloss" else k:n}) for k,s in ROLES.items() if k!="ui" for w in s for place,n in (("end",4),("in",2)) if place=="end" or len(w)>2}
def sources():
    """[(engine, {sign: Counter})]: the word lists of texture_names, the public projects that come with the engine, and the ones of this computer."""
    out=[words()]
    for x in load_object(SEED,4*MIB)["sources"]:out.append((x["engine"],{tuple(k.split("|",1)):Counter(v) for k,v in x["signs"].items()}))
    try:
        with memory._open() as db:_table(db);rows=db.execute("SELECT * FROM habits WHERE state='used' ORDER BY source,engine").fetchall()
    except (ValueError,OSError):rows=[]
    own=defaultdict(lambda:defaultdict(Counter))
    for r in rows:own[(r["source"],r["engine"])][(r["place"],r["word"])][r["purpose"]]+=r["count"]
    return out+[(e,dict(v)) for (_,e),v in own.items()]
def _by_name(name,known,engine):
    """({purpose: share}, sign) by the clearest habit that the name shows."""
    def share(sign):
        whole=.25;p=dict.fromkeys(PURPOSES,.25/len(PURPOSES))
        for e,h in known:
            if c:=h.get(sign):
                n=sum(c.values());w=n/(n+2)*(1 if not e or e==engine else .4);whole+=w
                for k,x in c.items():p[k]+=w*x/n
        return {k:v/whole for k,v in p.items()}
    best=None
    for s in signs(name):
        if any(s in h for _,h in known) and s!=("none",""):
            p=share(s);q=max(p.values())*(1 if s[0]=="end" else .85)
            if best is None or q>best[0]:best=(q,p,s)
    if best:return best[1:]
    if _open(name) and (p:=_bare(known,engine)):return p,("plain","a plain one, which is one thing in this engine")
    p=share(("none",""));return {k:.5*v+.5/len(PURPOSES) for k,v in p.items()},None

# ---- one texture

def look(image):
    """vectors, gray, colored or flat: what the pixels show, from a picture that Pillow has open."""
    import numpy as np
    a=image.convert("RGB") if image.mode[0]!="I" else image.point(lambda v:v/256).convert("RGB");w,h=a.size;k=min(256,w,h);a=np.asarray(a.crop(((w-k)//2,(h-k)//2,(w+k)//2,(h+k)//2)),float);m=a.mean((0,1))/255;chroma=a.max(2)-a.min(2);c=float(np.percentile(chroma,95))/255
    if .38<=m[0]<=.62 and .38<=m[1]<=.62 and m[2]>=.7 and float((a[...,2]>127.5).mean())>.95 and c>.2:return "vectors"
    if a.mean(2).std()/255<.006 and chroma.std()/255<.01:return "flat"
    return "gray" if c<=.012 else "colored"
def tell(name,*,slot=None,shows=None,format=None,engine=None,known=None,family=False):
    """What one texture is for. slot: the purpose by a material. shows: what look() said. format: bc4, bc5 or srgb. family: another one has this name and an ending (families). against: what does not fit the answer."""
    known=sources() if known is None else known;p,sign=_by_name(name,known,engine);by=["name: "+sign[1]] if sign else [];hints={"name":max(p,key=p.get)} if sign else {}
    if family and (not sign or sign[0]=="plain"):p={k:v*KIN.get(k,.02) for k,v in p.items()};by.append("name: the plain one of its family");hints={"name":"color"}
    for what,table in ((shows,LOOKS),(format,FORMATS)):
        if what in table:
            t=table[what];p={k:v*max(t.get(k,0),.004) for k,v in p.items()};by.append(("pixels: " if table is LOOKS else "format: ")+what)
    whole=sum(p.values());p={k:v/whole for k,v in p.items()};best=max(p,key=p.get);against=[]
    if slot:
        if shows and LOOKS.get(shows,{}).get(slot,0)<.03:against.append("pixels: "+shows)
        if format and FORMATS.get(format,{}).get(slot,0)<.03 and format in FORMATS:against.append("format: "+format)
        return {"purpose":slot,"treat":TREAT.get(slot,"data"),"trust":"likely" if against else "sure","by":["material"],"against":against}
    treat=defaultdict(float)
    for k,v in p.items():treat[TREAT.get(k,"data")]+=v
    kind=max(treat,key=treat.get)
    if hints and hints["name"]!=best:against.append(by.pop(0))
    likely=p[best]>=.6 and bool(by) and not against
    if likely:kind=TREAT.get(best,"data")  # what the purpose needs, also when one habit alone is not enough for the sum
    return {"purpose":best if p[best]>=.6 else None,"treat":kind if likely or treat[kind]>=.8 else None,"trust":"likely" if likely else "guess" if treat[kind]>=.8 else "unknown","share":round(p[best],2),"by":by,"against":against}
def match(said,path):
    """The answer of the materials for this file, or None. Materials write paths in their own way, so the name decides, and the folders where several have it."""
    name=path.name.casefold();hits=[(k,v) for k,v in said.items() if k[1].replace("%20"," ").casefold()==name]
    if len(hits)>1:
        tail=path.parent.as_posix().casefold();near=[(k,v) for k,v in hits if (d:=k[0].replace("res://","").strip("/")) and (tail.endswith(d) or d.endswith(tail))];hits=near or hits
    return hits[0][1] if hits and len({v[0] for _,v in hits})==1 else None
def one(path,*,materials=None,known=None):
    from PIL import Image
    path=Path(path)
    if is_link(path) or not path.is_file():raise ValueError("Expected a picture")
    said=match(slots(materials)[0],path) if materials else None
    with path.open("rb") as f:head=f.read(148)
    form=None
    if head[:4]==b"DDS ":
        from . import assets
        d=int.from_bytes(head[128:132],"little") if head[84:88]==b"DX10" else 0;kind=str((assets.dds(path.read_bytes()) or {}).get("format"));form="bc5" if kind.startswith("BC5") else "bc4" if kind.startswith("BC4") else "srgb" if d in (29,72,75,78,91,99) else None
    try:
        with Image.open(path) as i:
            if i.width*i.height>8192*8192:raise ValueError("This picture is too large")
            shows=look(i)
    except (OSError,SyntaxError,NotImplementedError):shows=None
    known=sources() if known is None else known;family=plain(path.name) in families((p.name for p in path.parent.iterdir()),known)
    return {"file":path.name,**tell(path.name,family=family,slot=said and said[0],engine=said and said[1],shows=None if form=="bc5" else shows,format=form,known=known),"pixels":shows}
