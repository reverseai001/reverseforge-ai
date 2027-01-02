"""What kind of texture a picture may be, for each file of a choice: a suggestion that the person can change.

The name is read first. Where Pillow is there and the picture is not huge, its pixels are asked too. A name proves nothing, so the answer
always says what it rests on, and a file whose name says nothing or two things stays without a kind."""
import re
from pathlib import Path
from .upscale import _NAMES

ROLES={"color":{"albedo","diffuse","diff","dif","d","basecolor","base","color","colour","col"},"normal":_NAMES["normal"],"roughness":{"rough","roughness","rgh"},"metallic":{"metal","metallic","metalness","mtl"},"ao":{"ao","occlusion","ambientocclusion"},"height":{"height","disp","displacement","bump"},"gloss":{"gloss","glossiness"},"specular":{"specular","spec"},"packed":{"orm","rma","arm","mra"},"mask":{"mask","opacity"},"ui":_NAMES["ui"]}
CLASS={"color":"color","normal":"normal","ui":"ui"}  # everything else is data
MOST_PIXELS=4096*4096;MOST_LOOKED=40
def words(name):return [w.lower() for w in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+",Path(name).stem)]
def by_name(name):
    """{class, role, why}. why: name; last (several words fit, and the last one is taken as makers of textures do); several or nothing, both without a kind."""
    v=words(name);found=[(i,r) for i,w in enumerate(v) for r,s in ROLES.items() if w in s and (len(w)>1 or i==len(v)-1)];roles=list(dict.fromkeys(r for _,r in found));none=lambda why:{"class":None,"role":None,"why":why}
    if not found:return none("nothing")
    role=found[-1][1];why="name"
    if len({CLASS.get(r,"data") for r in roles})>1 or len(roles)>1:
        if found[-1][0]!=len(v)-1:return none("several")
        why="last"
    return {"class":CLASS.get(role,"data"),"role":role,"why":why}
_seen={}
def _pixels(path):
    """What the pixels say, or None when they were not looked at."""
    from .filecare import picture_facts
    from .upscale import suggest
    s=path.stat();key=(str(path),s.st_size,s.st_mtime_ns)
    if key not in _seen:
        if len(_seen)>2000:_seen.clear()
        f=picture_facts(path)
        if not f or f["width"]*f["height"]>MOST_PIXELS:return None
        try:r=suggest(path);_seen[key]={"class":r["class"],"reason":r["reason"]}
        except (ValueError,OSError,SyntaxError,MemoryError,ImportError):return None
    return _seen[key]
def guess(path,look=True):
    """The kind for one file: {class, role, why, trust}. trust: sure only when the name and the pixels agree."""
    r=by_name(path.name);p=_pixels(path) if look else None;r["trust"]="likely" if r["class"] else "unknown"
    if p is None:return r
    if r["class"]=="normal":
        if p["class"] in ("normal","normal-xy"):r.update({"class":p["class"],"why":"agrees","trust":"sure"})
        elif "not unit vectors" in p["reason"]:r.update({"class":None,"why":"no_vectors","trust":"unknown"})
    elif "look like a normal map" in p["reason"]:r.update({"class":None,"why":"looks_normal","trust":"unknown"})
    elif r["class"]=="color" and p["class"]=="cutout":r["class"]="cutout"
    return r

# ---- which maps belong to one material

# What the end of a name says: (kind of map, its exact name, which value lies in which channel of a packed map). Letters are written without _ - . and capitals.
def _fine(t):return {w:(m,a,c) for m,a,c,v in t for w in v.split()}
_ORM={"r":"ao","g":"roughness","b":"metallic"}
FINE=_fine((("color","albedo",None,"albedo alb"),("color","diffuse",None,"diffuse diff dif d diffusemap"),("color","base color",None,"basecolor basecolour basecol bc color colour col colormap"),
    ("normal","normal",None,"normal normals normalmap nrm norm nor nml nmap n"),("normal","normal, green up (OpenGL)",None,"normalgl norgl nrmgl normalogl normalopengl"),("normal","normal, green down (DirectX)",None,"normaldx nordx nrmdx normaldirectx"),
    ("roughness","roughness",None,"roughness rough rgh roughnessmap"),("roughness","gloss",None,"gloss glossiness glossmap smoothness"),("metallic","metalness",None,"metalness metallic metal mtl metalnessmap metallicmap"),
    ("ao","ambient occlusion",None,"ao ambientocclusion occlusion aomap aoapprox ambocc"),("height","height",None,"height heightmap"),("height","displacement",None,"displacement disp displace displacementmap"),("height","bump",None,"bump bumpmap"),
    ("specular","specular",None,"specular spec specularmap"),("emissive","emissive",None,"emissive emission emit emissivemap emissioncolor selfillum illum"),("opacity","opacity",None,"opacity transparency translucency trans alphamask"),("mask","mask",None,"mask msk"),("subsurface","subsurface",None,"subsurface sss thickness"),
    ("packed","ORM",_ORM,"orm occlusionroughnessmetallic aoroughnessmetallic"),("packed","ARM",_ORM,"arm"),("packed","RMA",{"r":"roughness","g":"metallic","b":"ao"},"rma"),("packed","MRA",{"r":"metallic","g":"roughness","b":"ao"},"mra"),
    ("packed","metallic and roughness (glTF)",{"g":"roughness","b":"metallic"},"metallicroughness metalroughness metalrough roughnessmetallic"),("packed","metallic and smoothness (Unity)",{"r":"metallic","a":"smoothness"},"metallicsmoothness metallicgloss"),("packed","mask map (Unity HDRP)",{"r":"metallic","g":"ao","b":"detail mask","a":"smoothness"},"maskmap")))
# Words that are things or materials too: metal.png may be a metal. They need a neighbour, or gray pixels, before they count as a map.
WEAK={"metal","base","color","colour","col","mask","spec","bump","trans","arm","norm","diff","thickness","illum","mtl","smoothness","emission","msk","alb","d","n","bc","gloss","rough","orm","rma","mra","disp"}
# Ends that makers use in several ways. They join the material of their neighbours, and what they mean stays open.
_JOINS={"m","s","e","h","r","o","t","f","g","k","sm","ms","mr","prm","srm","rmse","arme","orme","bsm","fal","alp","ems","abd","flw","ref","off","lin","lym","srgb","msn","sk","em","bl","p"}
_LETTER={"r":"roughness","h":"height","o":"ao","e":"emissive"}  # only beside another map of the same material
_SIZE=re.compile(r"(?i)[ _.-](\d{1,2}k|256|512|1024|2048|4096|8192)(?:[ _-](?:png|jpe?g|tga|exr|tiff?|dds))?$")
_SPLIT=re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
def part(rel):
    """{base, tail, map, as, channels, bare}: the name without its end, and what the end says. bare: the whole name is such a word, so the folder is the material."""
    stem=Path(rel).stem;size=_SIZE.search(stem);cut=stem[:size.start()] if size else stem;tag="@"+size[1].lower() if size else "";v=list(_SPLIT.finditer(cut));none={"base":cut+tag,"tail":"","map":None,"as":None,"channels":None,"bare":False,"open":False}
    for n in range(min(4,len(v)),0,-1):  # the longest end that is known: base_color before color, metallicRoughness before roughness
        w="".join(x[0] for x in v[-n:]).lower()
        if w not in FINE or cut[v[-1].end():].strip(" _-.)"):continue
        rest=cut[:v[-n].start()].rstrip(" _.-(");m,a,c=FINE[w]
        if not size and (size:=_SIZE.search(rest)):rest=rest[:size.start()];tag="@"+size[1].lower()  # Bricks001_1K-JPG_Color
        if not rest and len(w)==1:break  # n.png is a letter
        return {"base":rest+tag,"tail":w,"map":m,"as":a,"channels":c,"bare":not rest,"open":False}
    w=v[-1][0].lower() if len(v)>1 else ""
    return {**none,"tail":"" if w.isdigit() else w,"open":w in _JOINS and bool(re.search(r"[ _.-]$",cut[:v[-1].start()])),"base":cut+tag}
def without_hashes(rel):
    """aircon_00_n_<hash><hash><number>.dds -> aircon_00_n.dds, only for reading: the file keeps its name. At least 16 digits of 0-9 a-f, in parts of 8 or more with a shorter one at the very end at most, after a name."""
    at=Path(rel);stem=at.name
    for end in (".phyre",".dds",".png",".tga"):
        if stem.lower().endswith(end):stem=stem[:-len(end)]
    v=list(re.finditer(r"[0-9A-Za-z]+",stem));long=lambda m:len(m[0])>=8 and re.fullmatch(r"[0-9a-fA-F]+",m[0]);i=len(v)
    if i>1 and not long(v[-1]) and re.fullmatch(r"[0-9a-fA-F]{1,7}",v[-1][0]) and long(v[-2]):i-=1
    while i>1 and long(v[i-1]):i-=1
    tail="".join(m[0] for m in v[i:])
    if len(tail)<16 or not re.search(r"\d",tail) or not (base:=stem[:v[i].start()].rstrip(" _.-[(")):return rel
    return rel[:len(rel)-len(at.name)]+base+at.name[len(stem):]
def groups(paths):
    """{path: {material, tail, map, as, channels}} of a whole folder. Names of one folder are read together: albedo.png beside normal.png makes the folder the material."""
    got={p:part(p) for p in paths};at=lambda p:Path(p).parent.as_posix()+"/";by={}
    for p,x in got.items():
        if x["bare"]:by.setdefault(at(p),set()).add(x["tail"])
    strong={f for f,w in by.items() if len({FINE[x][0] for x in w})>1 and w-WEAK};out={}
    for p,x in got.items():
        f=at(p)
        # A single metal.png or base.png in a folder of other things is the name of a thing.
        if x["bare"] and f not in strong and x["tail"] in WEAK:x={**x,"base":Path(p).stem,"map":None,"as":None,"channels":None,"tail":""}
        out[p]={**x,"material":(f+x["base"]).casefold()}
    maps={}
    for x in out.values():
        if x["map"]:maps.setdefault(x["material"],set()).add(x["map"])
    for p,x in out.items():
        if x["open"] and x["material"] not in maps:
            near=(at(p)+re.sub(r"[ _.-]+[A-Za-z]+(@|$)",r"\1",x["base"],count=1)).casefold()
            if near!=x["material"] and near in maps:x.update(material=near,hint=_LETTER.get(x["tail"]))
    return out
