"""What can be modernized in one linked game, before anybody promises something.

Only the index of the game is read (games.py): names, sizes, headers. No file is opened, no model is asked, nothing changes.
Each area gets a state, the reasons for it, and what would be needed. "possible" means that this Studio has a way that fits what was
found. It never means that the result will be good, or that the game accepts it: that needs a test in the game.
"""
from . import games
from .survey import LANGUAGE

STATES=("possible","depends","no","unknown")
SHADER=[k for k,v in LANGUAGE.items() if v in ("HLSL","GLSL","ShaderLab","Unreal shader")]
UPSCALERS={"NVIDIA DLSS Super Resolution":"DLSS","NVIDIA Streamline":"DLSS","AMD FSR 2":"FSR","AMD FidelityFX (DirectX 12)":"FSR","AMD FidelityFX (Vulkan)":"FSR","Intel XeSS":"XeSS"}
NEW={"Direct3D 11","Direct3D 12","Vulkan"}  # what the SDKs of the makers are written for
CODE={"BepInEx":"bepinex","MelonLoader":"melonloader","UE4SS":"ue4ss","SKSE64":"skse","F4SE":"f4se","Script Hook V":"scripthook","Fabric":"fabric"}
_PADS="path LIKE '%xinput%.dll' OR path LIKE '%SDL2.dll' OR path LIKE '%SDL3.dll' OR path LIKE '%Rewired%.dll' OR path LIKE '%InputSystem.dll'"
_SETTINGS="ext IN ('.ini','.cfg','.json','.xml','.toml') AND ("+" OR ".join(f"path LIKE '%{x}%'" for x in ("settings","engine.ini","options","graphics","video"))+") AND path NOT LIKE '%BepInEx/%'"

def advice(root,game):
    """{game, areas: [{area, state, why: [{code, …}], needs: [codes]}], warnings}. why holds only what the index shows."""
    d=games.fresh(root,game);p=d["profile"]
    if not p:raise ValueError("The files of this game are not indexed yet")
    with games._db(root,game) as c:
        def find(where,most=5):
            n=c.execute(f"SELECT COUNT(*) FROM files WHERE {where}").fetchone()[0];return n,[r[0] for r in c.execute(f"SELECT path FROM files WHERE {where} ORDER BY length(path),path LIMIT ?",(most,))]
        images=find("kind='image'");packs=find("kind='archive'");shaders=find("ext IN ("+",".join(f"'{x}'" for x in SHADER)+")");settings=find(_SETTINGS);pads=find(_PADS)
    saw=lambda code,found=None,**more:{"code":code,**({"count":found[0],"files":found[1]} if found else {}),**more}
    apis=[a["name"] for a in p["apis"]];engines={e["engine"] for e in p["engines"]};variants={e["variant"] for e in p["engines"]};loaders=[CODE[x] for x in p["loaders"] if x in CODE];source="source-project" in variants
    api=[saw("api",names=apis)] if apis else [saw("api_unknown")];out=[]
    def area(name,state,why,needs=()):out.append({"area":name,"state":state,"why":why,"needs":list(needs)})

    loose=[saw("loose_textures",images)] if images[0] else [];packed=[saw("packed",packs)] if packs[0] else []
    area("textures",*(("possible",loose+packed,["test"]) if loose else ("depends",packed,["unpack","rights"]) if packed else ("unknown",[saw("no_textures")],["unpack"])))
    # A normal or roughness map only does something if a shader of the game reads it.
    area("materials","depends" if loose or source else "unknown",loose or [saw("no_textures")],["shader_reads","test"])
    if "ReShade" in p["loaders"]:area("light","possible",[saw("reshade"),*api],["screen_only","test"])
    elif shaders[0]:area("light","depends",[saw("shader_sources",shaders),*api],["game_loads_them","test"])
    else:area("light","depends" if apis else "unknown",api,["screen_tool","screen_only"] if apis else ["game_mod"])
    tech=p.get("technologies") or [{"name":x,"how":"file"} for x in p["graphics"]];have=sorted({UPSCALERS[x["name"]] for x in tech if x["name"] in UPSCALERS and x["how"]!="mod"});added=sorted({UPSCALERS[x["name"]] for x in tech if x["name"] in UPSCALERS and x["how"]=="mod"}-set(have))
    if have:area("upscaling","possible",[saw("has_upscaler",names=have)],["use_game_option"])
    elif added:area("upscaling","depends",[saw("mod_upscaler",names=added)],["test"])
    elif source:area("upscaling","depends",[saw("source"),*api],["engine_plugin","test"])
    elif apis and not NEW&set(apis):area("upscaling","no",api+[saw("old_api")],["spatial_only"])
    else:area("upscaling","depends" if apis else "unknown",api,["motion_vectors","game_mod"])
    area("resolution","depends" if settings[0] else "unknown",[saw("settings",settings)] if settings[0] else [saw("no_settings")],["read_settings","game_mod"])
    mono=bool(variants&{"mono-candidate","managed-candidate"});plugins=[saw("loader",names=[x for x in p["loaders"] if x in CODE])] if loaders else []
    if source:code=("possible",[saw("source")],["test"])
    elif mono and "bepinex" in loaders:code=("possible",[saw("unity_mono"),*plugins],["test"])
    elif mono:code=("depends",[saw("unity_mono")],["loader","test"])
    elif loaders:code=("depends",plugins,["loader_api","test"])
    elif engines:code=("depends",[saw("engine",names=sorted(engines))],["loader","analysis"])
    else:code=("unknown",[saw("engine_unknown")],["analysis"])
    area("interface",*code);area("controls",code[0],code[1]+([saw("pads",pads)] if pads[0] else [saw("no_pads")]),code[2])
    # A .NET program can carry the header of x86 and still run as 64 bits, so there nothing is said.
    area("performance","depends",[*([saw("bits32")] if p.get("architecture")=="x86" and not p.get("managed") else []),*api],["measure","find_cause"])
    area("stability",*code)
    area("port","possible" if source else "no",[saw("source") if source else saw("no_source")],["test"] if source else ["rebuild","rights"])
    return {"game":{"id":d["id"],"title":d["title"]},"areas":out,"warnings":[*(["anticheat"] if p["anticheat"] else []),*(["partial"] if p.get("partial") else []),*(["changed"] if d["changed"] else [])],"anticheat":p["anticheat"]}
