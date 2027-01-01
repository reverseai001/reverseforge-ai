"""Movements of Gamebryo that lie in a file of their own (.kf 20.2.0.7: Fallout 3, New Vegas, and what tools export for Skyrim), to an editor and back.

Such a file has the form of a .nif whose roots are sequences instead of a model. It names the nodes that it moves, and they stand in another file, the skeleton.nif of the character. With it
the editor shows the bones as they hang together, without it side by side. The keys are the ones of nifmove.py, and so is what comes back: only a list that differs is written.
Smooth curves (B-splines) become lists of keys when they change, and others stay as they are. Oblivion (20.0.0.5) and Morrowind keep their files in an older form, which is not read."""
import math
from . import gltf,nif,nifmove

GAMES={**nif.STREAMS,34:"Fallout 3 or New Vegas"};AWAY=10_000_000
class _Names(dict):
    """Each name that a sequence moves gets a number, as if a node stood there."""
    def get(self,name,default=None):return self.setdefault(name,[AWAY+len(self)]) if name else ()
class _Moves(nifmove._File):
    def __init__(self,n):
        self.n=n;self.moves=[];self.other=nifmove.Counter();self.names=_Names()
        for i,k in enumerate(n.kinds):
            if k!="NiControllerSequence":continue
            try:self._sequence(i,self.names)
            except (ValueError,nifmove.struct.error):self.other["NiControllerSequence (not read)"]+=1
        n.who={i:name for name,(i,) in self.names.items()}
class Kf(nif.Nif):
    streams=GAMES;mover=_Moves
def is_(b):
    """Whether this is a file of movements, and no model that has some."""
    try:n=Kf(b)
    except ValueError:return False
    return any(0<=r<len(n.kinds) and n.kinds[r]=="NiControllerSequence" for r in n.roots)
def _hang(b,d):
    """Puts the nodes of a skeleton.nif into the scene. {name: place in the list}"""
    n=Kf(b);at={};seen={};stack=[(r,0) for r in reversed(n.roots)];met=set()
    while stack:
        i,up=stack.pop();p=n.part(i)
        if p is None or i in met or "turn" not in p:continue
        met.add(i);k=len(d["nodes"]);seen[p["name"]]=c=seen.get(p["name"],0)+1;at.setdefault(p["name"],k);d["nodes"].append({"name":p["name"] if c==1 else f"{p['name']} ({c})","translation":list(p["at"]),"rotation":gltf.turned(p["turn"]),"scale":[p["scale"]]*3});d["nodes"][up].setdefault("children",[]).append(k);stack+=[(x,k) for x in reversed(p.get("children",()))]
    return at
def to_glb(b,skeleton=None):
    """(.glb, what is in it). skeleton: the content of the skeleton.nif of the same character."""
    n=Kf(b);f=_Moves(n)
    if not any(t["lines"] for m in f.moves for t in m["tracks"].values()):raise ValueError("This file holds no movement of nodes that is read here"+(f" ({', '.join(f.other)})" if f.other else ""))
    g=gltf.Glb({"model":"kf","stream":n.stream});d=g.d;d["nodes"].append({"name":"Z up","rotation":[-math.sqrt(.5),0,0,math.sqrt(.5)],"children":[]});have=_hang(skeleton,d) if skeleton is not None else {};bones=len(d["nodes"]);at={};alone=0
    for name,(i,) in f.names.items():
        if name in have:at[i]=have[name];continue
        lines=next((m["tracks"][i]["lines"] for m in f.moves if i in m["tracks"]),{});at[i]=len(d["nodes"]);alone+=1;d["nodes"][0]["children"].append(at[i]);d["nodes"].append({"name":name,**{w:list(lines[k][1][0][1])*(3 if k=="scale" else 1) for k,w in (("at","translation"),("turn","rotation"),("scale","scale")) if k in lines}})
    if bones>1:d["skins"].append({"name":"Skeleton","joints":list(range(1,bones))})
    said=nifmove.add(n,g,at);return bytes(g),{"kind":"movement","of":GAMES[n.stream],**said,"skeleton":bool(have),**({"not_in_the_skeleton":alone} if have and alone else {}),**({} if have else {"note":"Without the skeleton the bones come side by side. Give the package that holds skeleton.nif to see the character"})}
def from_glb(b,new):
    """(.kf, what changed) with the movement of a .glb that to_glb made and an editor changed."""
    n=Kf(b);_Moves(n);blocks=list(n.blocks);said=nifmove.back(n,blocks,new)
    if not gltf.motions(new):raise ValueError("The .glb holds no animation. Export it with its animations")
    if blocks==n.blocks:return b,said
    n.blocks=blocks;out=bytes(n);z=Kf(out)
    if z.blocks!=blocks or z.kinds!=n.kinds:raise ValueError("The new movement does not read back as it was written")
    return out,said
