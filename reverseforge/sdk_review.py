"""Static SDK scaffold checks and disposable install/remove rehearsal; no engines run."""
from pathlib import Path
import configparser
import json
import os
import re
import tempfile
from .evidence import is_link,digest_bytes,digest_object,read_bounded,load_object
from . import modplan
from .releases import _path,_source

def _read(root):
    root=Path(root)
    if is_link(root) or not root.is_dir():raise ValueError("Expected non-link scaffold directory")
    manifest=load_object(_source(root,"mod-manifest.json"),65536)
    slug=manifest.get("slug");kind=manifest.get("kind")
    if manifest.get("schema_version")!=1 or not isinstance(slug,str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,47}",slug) or kind not in ("godot4-editor-addon","unity-source-package","unreal-source-plugin","ue4ss-lua-mod","godot-mod-loader-mod","skse64-plugin-source","bepinex5-plugin-source","bepinex6-il2cpp-plugin-source","melonloader-mod-source","fabric-mod-source","reshade-effect"):
        raise ValueError("Unsupported scaffold manifest")
    rows=manifest.get("files");files={}
    if not isinstance(rows,list) or not 1<=len(rows)<=64:raise ValueError("Invalid file allowlist")
    for row in rows:
        if not isinstance(row,dict):raise ValueError("Invalid file record")
        rel=_path(row.get("path"))
        if rel=="mod-manifest.json" or Path(rel).suffix.lower() not in (".gd",".cfg",".json",".asmdef",".cs",".csproj",".cpp",".h",".uplugin",".md",".lua",".txt",".fx",".java",".gradle",".properties") or any(rel.casefold()==x.casefold() or rel.casefold().startswith(x.casefold()+"/") or x.casefold().startswith(rel.casefold()+"/") for x in files):
            raise ValueError("Unexpected or conflicting scaffold path")
        data=read_bounded(_source(root,rel),256*1024)
        if digest_bytes(data)!=row.get("sha256"):raise ValueError("Scaffold hash mismatch")
        data.decode("utf-8");files[rel]=data
    # Reject extra files, directory symlinks, and oversized trees; no automatic execution.
    seen=set();count=0
    for folder,ds,fs in os.walk(root,followlinks=False):
        for name in ds+fs:
            count+=1
            if count>256 or is_link(Path(folder)/name):raise ValueError("Unsafe or oversized scaffold tree")
        for name in fs:
            p=Path(folder)/name
            if not p.is_file():raise ValueError("Non-regular scaffold member")
            seen.add(p.relative_to(root).as_posix())
    if seen!=set(files)|{"mod-manifest.json"}:raise ValueError("Unlisted files in scaffold")
    return manifest,files

def _descriptor(m,files):
    kind=m["kind"];slug=m["slug"];issues=[];deps={};files={k:v for k,v in files.items() if k!=modplan.NAME}  # the plan of the workshop is no part of the mod
    def doc(path):return json.loads(files[path])
    def require(ok,msg):
        if not ok:issues.append(msg)
    try:
        if kind=="godot4-editor-addon":
            prefix=f"addons/{slug}/";cfg=configparser.ConfigParser(interpolation=None);cfg.read_string(files[prefix+"plugin.cfg"].decode())
            script=cfg["plugin"]["script"].strip('"')
            require(script=="plugin.gd" and prefix+script in files,"Missing or unsupported plugin entry script")
            require(all(p.startswith(prefix) or p=="README.md" for p in files),"Files outside addon scope")
            deps={"engine":"Godot 4 (exact minor version unverified)"}
            destinations={p:p for p in files if p.startswith(prefix)}
        elif kind=="unity-source-package":
            d=doc("package.json");name="com.reverseforge."+slug.replace("_","-")
            require(d.get("name")==name,"Unexpected package name")
            require(isinstance(d.get("version"),str) and bool(re.fullmatch(r"\d+\.\d+\.\d+",d["version"])),"Invalid package version")
            asm=doc("Runtime/ReverseForge.asmdef")
            require(asm.get("name")=="ReverseForge."+slug,"Unexpected assembly name")
            require(any(p.startswith("Runtime/") and p.endswith(".cs") for p in files),"Runtime source missing")
            deps=d.get("dependencies",{})
            require(isinstance(deps,dict) and all(isinstance(k,str) and isinstance(v,str) and bool(re.fullmatch(r"\d+\.\d+\.\d+",v)) for k,v in deps.items()),"Only exact declared package versions supported")
            destinations={p:"Packages/"+name+"/"+p for p in files}
        elif kind=="ue4ss-lua-mod":
            require(set(files)=={f"Mods/{slug}/scripts/main.lua","README.md"},"Unexpected UE4SS mod files")
            deps={"loader":"UE4SS (exact version unverified)"}
            destinations={p:p for p in files if p.startswith("Mods/")}
        elif kind=="godot-mod-loader-mod":
            from .godot import manifest
            at=next((p.rsplit("/",1)[0] for p in files if p.count("/")==2 and p.startswith("mods-unpacked/") and p.endswith("/mod_main.gd")),"");said,why=manifest(files.get(at+"/manifest.json",b""))
            require(bool(at) and all(p=="README.md" or p.startswith(at+"/") for p in files),"Unexpected Godot mod files");require(why is None and at=="mods-unpacked/"+said["id"],"The Godot Mod Loader would refuse this manifest or folder")
            deps={"loader":"Godot Mod Loader 7 (the game brings it)"}
            destinations={p:f"mods/{slug}.zip/{p}" for p in files if p!="README.md"}
        elif kind=="skse64-plugin-source":
            require(set(files)=={"CMakeLists.txt","src/plugin.cpp","README.md"},"Unexpected SKSE64 source files")
            require(b"SKSEPlugin_Version" in files.get("src/plugin.cpp",b"") and b"SKSEPlugin_Load" in files.get("src/plugin.cpp",b""),"SKSE64 exports missing")
            deps={"loader":"SKSE64 (exact version unverified)","build":"64-bit Windows C++ compiler; the game version is chosen at build time"}
            destinations={p:f"{slug}/{p}" for p in files}
        elif kind=="bepinex5-plugin-source":
            source=files.get("Plugin.cs",b"").decode()
            require(set(files)=={slug+".csproj","Plugin.cs","README.md"},"Unexpected BepInEx source files")
            require("[BepInPlugin(" in source and ": BaseUnityPlugin" in source,"BepInEx plugin class missing")
            deps={"loader":"BepInEx 5 for Unity Mono (exact version unverified)","build":".NET SDK, plus BepInEx and Unity DLLs from an authorized game folder"}
            destinations={p:f"{slug}/{p}" for p in files}
        elif kind=="bepinex6-il2cpp-plugin-source":
            source=files.get("Plugin.cs",b"").decode()
            require(set(files)=={slug+".csproj","Plugin.cs","README.md"},"Unexpected BepInEx source files")
            require("[BepInPlugin(" in source and ": BasePlugin" in source,"BepInEx plugin class missing")
            deps={"loader":"BepInEx 6 for Unity IL2CPP (exact build unverified)","build":".NET SDK, plus BepInEx and interop DLLs from an authorized game folder"}
            destinations={p:f"{slug}/{p}" for p in files}
        elif kind=="melonloader-mod-source":
            source=files.get("Mod.cs",b"").decode()
            require(set(files)=={"Mod.cs","README.md"},"Unexpected MelonLoader source files")
            require("[assembly: MelonInfo(" in source and ": MelonMod" in source,"MelonLoader mod class missing")
            deps={"loader":"MelonLoader 0.5.5 or newer (exact version unverified)","build":".NET SDK, plus MelonLoader and Unity DLLs from an authorized game folder"}
            destinations={p:f"{slug}/{p}" for p in files}
        elif kind=="fabric-mod-source":
            d=doc("src/main/resources/fabric.mod.json");entry=d["entrypoints"]["main"][0]
            require(d.get("schemaVersion")==1 and d.get("id")==slug,"Unexpected Fabric mod description")
            require("src/main/java/"+entry.replace(".","/")+".java" in files and {"build.gradle","settings.gradle","gradle.properties"}<=set(files),"Missing entry class or build files")
            deps={"loader":"Fabric Loader (version chosen by the builder)","build":"JDK and Gradle; the versions in gradle.properties are empty until the builder states them"}
            destinations={p:f"{slug}/{p}" for p in files}
        elif kind=="reshade-effect":
            source=files.get(f"Shaders/{slug}.fx",b"").decode()
            require(set(files)=={f"Shaders/{slug}.fx","README.md"},"Unexpected ReShade files")
            require("technique " in source and '#include "ReShade.fxh"' in source,"ReShade technique missing")
            deps={"loader":"ReShade (exact version unverified)"}
            destinations={p:p for p in files if p.startswith("Shaders/")}
        else:
            d=doc(slug+".uplugin");modules=d.get("Modules")
            require(d.get("FileVersion")==3 and isinstance(modules,list) and len(modules)==1,"Unsupported plugin descriptor")
            module=modules[0]["Name"]
            require(isinstance(module,str) and bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,100}",module)),"Invalid module identifier")
            require(modules[0].get("Type")=="Runtime","Expected runtime module")
            require(f"Source/{module}/{module}.Build.cs" in files and f"Source/{module}/Private/{module}.cpp" in files,"Missing module source/build rule")
            deps={"engine":"Unreal Engine source project (exact version unverified)","module":"Core (scaffold expectation, not parsed from arbitrary build rules)"}
            destinations={p:f"Plugins/{slug}/{p}" for p in files}
    except (KeyError,ValueError,TypeError,AttributeError,IndexError,configparser.Error):
        return ["Invalid or missing engine descriptor"],{},{}
    return issues,deps,destinations

def review(root,*,authorized,rehearse=False):
    if not authorized:raise ValueError("Explicit permission required")
    m,files=_read(root);issues,deps,destinations=_descriptor(m,files)
    out={"schema_version":1,"kind":m["kind"],"slug":m["slug"],"manifest_id":digest_object(m),"issues":issues,
         "dependencies":deps,"destinations":destinations,"status":"invalid" if issues else "descriptor_checked",
         "rehearsal":None,"scope":"Static descriptor checks and optional disposable file copy/removal only. No engine import, compilation, gameplay, dependency resolution or modification of real game files."}
    if rehearse and not issues:
        with tempfile.TemporaryDirectory(prefix="rf-sdk-rehearsal-") as t:
            project=Path(t);sentinel=project/"original-project.txt";sentinel.write_bytes(b"original project fixture")
            before={sentinel.name:digest_bytes(sentinel.read_bytes())}
            for source,rel in destinations.items():
                p=project/_path(rel);p.parent.mkdir(parents=True,exist_ok=True)
                with p.open("xb") as f:f.write(files[source])
            installed=all(digest_bytes((project/rel).read_bytes())==digest_bytes(files[src]) for src,rel in destinations.items())
            for rel in destinations.values():
                p=project/rel;p.unlink()
                while p.parent!=project:
                    p=p.parent
                    try:p.rmdir()
                    except OSError:break
            after={p.relative_to(project).as_posix():digest_bytes(p.read_bytes()) for p in project.rglob("*") if p.is_file()}
            restored=after==before and not any(p.is_dir() for p in project.iterdir())
            out["rehearsal"]={"installed_hashes_match":installed,"uninstall_restored_initial_tree":restored,"files":len(destinations)}
            out["status"]="rehearsal_passed" if installed and restored else "rehearsal_failed"
    out["report_id"]=digest_object(out);return out
