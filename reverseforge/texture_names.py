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
