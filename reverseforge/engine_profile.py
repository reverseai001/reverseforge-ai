"""Bounded filename-based engine clues. Does not open, execute or modify targets."""
from pathlib import Path
import os
from .evidence import is_link

def profile(root, *, authorized, max_entries=4000, max_depth=5):
    if not authorized:
        raise ValueError("Explicit permission required")
    if not 1<=max_entries<=10000 or not 1<=max_depth<=8:
        raise ValueError("Invalid inventory bounds")
    root=Path(root)
    if is_link(root) or not root.is_dir():
        raise ValueError("Expected a real directory")
    files=[];visited=0;partial=False
    stack=[(root,0)]
    while stack and visited<max_entries:
        folder,depth=stack.pop()
        with os.scandir(folder) as entries:
            for item in entries:
                if visited>=max_entries:
                    partial=True;break
                visited+=1
                if is_link(item):
                    continue
                if item.is_dir(follow_symlinks=False):
                    if depth<max_depth and item.name not in (".git",".godot","node_modules"):
                        stack.append((Path(item.path),depth+1))
                    else:partial=True
                elif item.is_file(follow_symlinks=False):
                    files.append(Path(item.path).relative_to(root).as_posix())
    return {"schema_version":1,"entries_visited":visited,"partial":partial or bool(stack),"candidates":clues(files),
            "limitations":"Only filenames observed; engine/backend are hypotheses, not authenticated. No version, content, metadata decoding or compatibility established."}

# Order matters: the first engine that fits is the answer, and none of these is asked when Unity, Unreal or Godot was seen.
_PACKAGED=(("creation",lambda p:p.startswith("data/") and p.count("/")==1 and p.split("/")[1] in ("skyrim.esm","fallout4.esm","starfield.esm","falloutnv.esm","fallout3.esm","oblivion.esm","morrowind.esm")),
    ("redengine",lambda p:p.startswith("archive/pc/content/") and p.endswith(".archive") or p in ("bin/x64/witcher3.exe","bin/x64_dx12/witcher3.exe") or p.startswith("content/content0/")),
    ("source2",lambda p:p.endswith("/gameinfo.gi") and p.count("/")<4),("source",lambda p:p.endswith("/gameinfo.txt") and p.count("/")==1),
    ("reengine",lambda p:p=="re_chunk_000.pak"),("rage",lambda p:p in ("common.rpf","common_0.rpf")),("fromsoft",lambda p:p in ("data0.bdt","regulation.bin","game/data0.bdt","game/regulation.bin")),
    ("phyreengine",lambda p:p.endswith(".vbf") and p.count("/")<3),("cryengine",lambda p:p in ("engine/engine.pak","engine/shaders.pak")),("gamemaker",lambda p:p=="data.win"),("rpgmaker",lambda p:p in ("www/js/rpg_core.js","js/rpg_core.js","js/rmmz_core.js") or p.count("/")<2 and p.rsplit("/",1)[-1].startswith("rgss") and p.endswith(".dll")),("renpy",lambda p:p.startswith("renpy/") and p.count("/")==1))
def clues(files):
    """Engine hypotheses from relative file names with forward slashes."""
    files=sorted(files)
    def matches(predicate):
        return [p for p in files if predicate(p.casefold())][:30]
    godot=matches(lambda p:p=="project.godot")
    unreal=matches(lambda p:p.endswith(".uproject") and "/" not in p)
    unity_source=matches(lambda p:p=="projectsettings/projectversion.txt")
    unity_player=matches(lambda p:p in ("unityplayer.dll","libunity.so") or p.endswith("/libunity.so"))
    mono=matches(lambda p:p.endswith("/managed/assembly-csharp.dll") and "_data/" in p)
    mono_runtime=matches(lambda p:p.endswith(("mono-2.0-bdwgc.dll","libmonobdwgc-2.0.so")))
    native=matches(lambda p:p in ("gameassembly.dll","libil2cpp.so") or p.endswith("/libil2cpp.so"))
    meta=matches(lambda p:p.endswith("/metadata/global-metadata.dat") or p=="global-metadata.dat")
    fabric=matches(lambda p:p in ("fabric.mod.json","src/main/resources/fabric.mod.json"))
    candidates=[]
    def add(engine,variant,evidence,confidence):
        candidates.append({"engine":engine,"variant":variant,"classification":"inferred",
            "confidence":confidence,"observed_paths":sorted(set(evidence)),"confirmed":False})
    if godot:add("godot","source-project",godot,"marker")
    if unreal:add("unreal","source-project",unreal,"marker")
    if unity_source:add("unity","source-project",unity_source,"marker")
    if unity_player and mono and mono_runtime:add("unity","mono-candidate",unity_player+mono+mono_runtime,"multiple_markers")
    elif mono:add("unity","managed-candidate",unity_player+mono,"marker")
    if unity_player and native and meta:add("unity","il2cpp-candidate",unity_player+native+meta,"multiple_markers")
    elif native or meta:add("unity","native-candidate",unity_player+native+meta,"marker")
    if unity_player and not (mono or native or meta):add("unity","unknown-backend",unity_player,"marker")
    if fabric:add("fabric","mod-project",fabric,"marker")
    # Games as they are sold. One file with a name that only this engine uses, near the top of the folder.
    if not unreal and (packed:=matches(lambda p:p.count("/")<5 and ("/content/paks/" in p and p.endswith((".pak",".utoc")) or p.endswith(("-win64-shipping.exe","-wingdk-shipping.exe"))))):add("unreal","packaged",packed,"marker")
    for engine,predicate in _PACKAGED:
        if not candidates and (hit:=matches(predicate)):add(engine,"packaged",hit,"marker")
    return candidates
