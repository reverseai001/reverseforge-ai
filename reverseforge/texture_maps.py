"""The maps of a material: which way their green points, how engines pack them, and maps that a model makes from a color texture.

    green(array)                    which way the green of one normal map points, from its pixels alone
    convention(files)               the same for many maps of a game: every clear one has a vote
    make(color, what, ...)          a normal, roughness or height map made from color. It is a guess of a model and is called one
    pack(maps, layout)              the channels together, as an engine wants them

A surface has one height at each place, so the slopes of a right normal map fit together when one walks around a point, and with the green turned round they do not. That
decides without any knowledge of the game. 200 public maps of two makers: docs/BENCHMARK.md, section 39. Needs NumPy."""
from pathlib import Path

CLEAR=.05;VOTES=5
# What the public papers of each engine say: the green of a normal map ("up" is OpenGL, "down" is DirectX) and where the other values lie. A game can do it otherwise, so its own maps are asked first.
ENGINES={
    "unreal":{"green":"down","layout":"orm","source":"https://dev.epicgames.com/documentation/en-us/unreal-engine/normal-maps-in-unreal-engine"},
    "unity":{"green":"up","layout":"unity","source":"https://docs.unity3d.com/Manual/StandardShaderMaterialParameterNormalMap.html"},
    "unity-hdrp":{"green":"up","layout":"unity-mask","source":"https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@17.0/manual/Mask-Map-and-Detail-Map.html"},
    "godot":{"green":"up","layout":"orm","source":"https://docs.godotengine.org/en/stable/tutorials/3d/standard_material_3d.html"},
    "gltf":{"green":"up","layout":"orm","source":"https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html"},
    "creation":{"green":"down","layout":None,"source":None},
}
# channel: (what, turned round). None is filled with the plain value behind it.
LAYOUTS={"orm":(("ao",0),("roughness",0),("metallic",0)),"unity":(("metallic",0),("metallic",0),("metallic",0),("roughness",1)),"unity-mask":(("metallic",0),("ao",0),(None,0),("roughness",1))}
PLAIN={"ao":255,"roughness":128,"metallic":0,None:0}
DOES={"normal":"pbrify-normal-v3","roughness":"pbrify-roughness-v2","height":"pbrify-height"}

def green(a):
    """{points, lean}. points: up, down, or None when the map does not say it clearly. lean goes from -1 (down) to 1 (up)."""
    import numpy as np
    a=np.asarray(a)
    if a.ndim!=3 or a.shape[2]<2 or min(a.shape[:2])<8:return {"points":None,"lean":0.0}
    v=a[...,:2].astype(np.float32)/127.5-1;z=np.sqrt(np.clip(1-(v*v).sum(2),.01,1));x,y=-v[...,0]/z,v[...,1]/z;down=(x[1:,:-1]-x[:-1,:-1]+x[1:,1:]-x[:-1,1:])/2;side=(y[:-1,1:]-y[:-1,:-1]+y[1:,1:]-y[1:,:-1])/2
    up=float(((down-side)**2).mean());turned=float(((down+side)**2).mean());lean=(turned-up)/(turned+up) if turned+up>1e-9 else 0.0
    return {"points":"up" if lean>CLEAR else "down" if lean<-CLEAR else None,"lean":round(lean,3)}
def vote(rows):
    """rows: answers of green(). One map in fifty says the wrong thing, so a few must agree before a game is said to have a convention."""
    up=sum(r["points"]=="up" for r in rows);down=sum(r["points"]=="down" for r in rows);n=up+down;most=max(up,down);points="up" if up>down else "down"
    sure=n>=VOTES and most>=.8*n;return {"green":points if sure else None,"up":up,"down":down,"unclear":len(rows)-n,"classification":"observed" if sure else "unknown","named":{"up":"OpenGL","down":"DirectX"}[points] if sure else None,**({} if sure else {"why":f"At least {VOTES} clear maps must agree four to one"})}
def convention(files,*,authorized):
    if not authorized:raise ValueError("Explicit authorization required")
    import numpy as np
    from .textureforge import _read
    rows=[];bad=0
    for p in files:
        try:rows.append({"file":Path(p).name,**green(np.asarray(_read(Path(p))[0].convert("RGBA"))[...,:3])})
        except (ValueError,OSError,SyntaxError):bad+=1
    return {"schema_version":1,"kind":"normal-convention",**vote(rows),"not_read":bad,"maps":rows[:200],"scope":"From the pixels of these maps alone. What the shaders of the game do with them was not looked at."}

def make(color,what,*,net,limit=None,engine=None,points=None,edges="mirror"):
    """A map of the same size as the color texture (H,W,3 bytes). points: up or down; without it the one of the engine."""
    import numpy as np
    from . import tiles,upscale
    if what not in DOES:raise ValueError("Maps that can be made: "+", ".join(DOES))
    points=points or (ENGINES[engine]["green"] if engine in ENGINES else None)
    if what=="normal" and points not in ("up","down"):raise ValueError("Say which way the green of this game points: up (OpenGL) or down (DirectX). normal-convention finds it in its own maps")
    a=np.asarray(color)[...,:3];out=np.empty(a.shape,np.uint8)
    for first,end,rows in tiles.strips(a,net,limit or tiles.budget(net),edges=edges):out[first:end]=rows
    if what!="normal":return np.repeat(upscale._bytes(out.astype(np.float32).mean(2,keepdims=True)),3,2)
    v,_=upscale._vectors(out,False);v=v.copy()
    if points=="up":v[...,1]=-v[...,1]  # the model writes the green of DirectX
    return upscale._bytes((v+1)*127.5)

def pack(maps,layout):
    """Gray maps (H,W or H,W,n) in the channels of one picture. A channel without a map gets the value that changes nothing, and that is told."""
    import numpy as np
    if layout not in LAYOUTS:raise ValueError("Known layouts: "+", ".join(LAYOUTS))
    flat={k:(np.asarray(a) if np.asarray(a).ndim==2 else np.asarray(a)[...,0]).astype(np.uint8) for k,a in maps.items()};shapes={a.shape for a in flat.values()}
    if len(shapes)!=1:raise ValueError("The maps need the same size, and at least one")
    out=[];filled=[]
    for name,turned in LAYOUTS[layout]:
        a=flat.get(name)
        if a is None:a=np.full(next(iter(shapes)),255-PLAIN[name] if turned else PLAIN[name],np.uint8);filled+=[name] if name else []
        elif turned:a=255-a
        out.append(a)
    return np.dstack(out),{"layout":layout,"channels":[("1 - " if t else "")+n if n else "empty" for n,t in LAYOUTS[layout]],"filled_with_a_plain_value":list(dict.fromkeys(filled))}
