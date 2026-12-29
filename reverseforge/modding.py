"""Generate original, non-invasive mod-development scaffolds."""
from pathlib import Path
import json
import re
from .evidence import digest_bytes

def godot_scaffold(output, slug, *, authorized):
    """A Godot 4 editor addon skeleton; does not modify or run any game."""
    if not authorized:
        raise ValueError("Explicit permission required")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,47}",slug):
        raise ValueError("Use a lowercase addon identifier")
    output=Path(output)
    output.mkdir(parents=True,exist_ok=False)
    addon=output/"addons"/slug
    addon.mkdir(parents=True)
    files={
        f"addons/{slug}/plugin.cfg": '[plugin]\n\nname="'+slug+'"\ndescription="Original ReverseForge addon scaffold"\nauthor="Project author"\nversion="0.1.0"\nscript="plugin.gd"\n',
        f"addons/{slug}/plugin.gd": '@tool\nextends EditorPlugin\n\nfunc _enter_tree() -> void:\n\tadd_tool_menu_item("'+slug+' check", _check)\n\tprint("'+slug+' addon registered")\n\nfunc _exit_tree() -> void:\n\tremove_tool_menu_item("'+slug+' check")\n\nfunc _check() -> void:\n\tprint("'+slug+' addon is active")\n',
        "README.md": "# Original Godot 4 editor addon\n\nCopy the addon into an authorized Godot 4 source project and enable it in Project Settings > Plugins. The menu item prints an activation message. Disable the plugin to remove the item. This is a source-project editor extension, not a runtime mod for an arbitrary compiled game. Test on your own project first.\n"
    }
    for rel,content in files.items():
        (output/rel).write_text(content,encoding="utf-8",newline="\n")
    manifest={"schema_version":1,"kind":"godot4-editor-addon","slug":slug,"runtime_tested":False,
              "files":[{"path":k,"sha256":digest_bytes(v.encode())} for k,v in sorted(files.items())]}
    (output/"mod-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8",newline="\n")
    return manifest

def rules_scaffold(output, slug, *, authorized):
    """A data-only mod for the original ReverseForge scoring demo."""
    if not authorized:
        raise ValueError("Explicit permission required")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,47}",slug):
        raise ValueError("Use a lowercase mod identifier")
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    data={"schema_version":1,"target":"reverseforge-original-score-demo","id":slug,
          "coin_points":20,"enemy_points":75,"finish_bonus":120}
    (output/"rules.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8",newline="\n")
    return data

def score_demo(rules_path=None, *, coins, enemies, finished):
    """Original gameplay fixture with a deliberately small data-only mod API."""
    from .evidence import load_object
    if type(coins) is not int or type(enemies) is not int or not 0<=coins<=10000 or not 0<=enemies<=10000 or type(finished) is not bool:
        raise ValueError("Invalid fixture events")
    rules={"coin_points":10,"enemy_points":50,"finish_bonus":100}
    if rules_path is not None:
        custom=load_object(Path(rules_path),65536)
        if set(custom)!={"schema_version","target","id",*rules} or custom["schema_version"]!=1 or custom["target"]!="reverseforge-original-score-demo":
            raise ValueError("Mod schema or target mismatch")
        if not isinstance(custom["id"],str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,47}",custom["id"]):
            raise ValueError("Invalid mod ID")
        for k in rules:
            if type(custom[k]) is not int or not 0<=custom[k]<=10000:
                raise ValueError("Mod value out of range")
            rules[k]=custom[k]
    score=coins*rules["coin_points"]+enemies*rules["enemy_points"]+(rules["finish_bonus"] if finished else 0)
    return {"target":"reverseforge-original-score-demo","score":score,"rules":rules,
            "mod_loaded":rules_path is not None,"limitations":"Original fixture only; no external game or executable loaded."}

def unity_scaffold(output, slug, *, authorized):
    """Original UPM source package for an authorized Unity project."""
    if not authorized:raise ValueError("Explicit permission required")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,47}",slug):raise ValueError("Use a lowercase package identifier")
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    package="com.reverseforge."+slug.replace("_","-")
    name="ReverseForge."+slug
    files={
        "package.json":json.dumps({"name":package,"version":"0.1.0","displayName":slug,
            "description":"Original configurable scoring helper for an authorized source project"},indent=2)+"\n",
        "Runtime/ReverseForge.asmdef":json.dumps({"name":name,"rootNamespace":name,"autoReferenced":True},indent=2)+"\n",
        "Runtime/ScoreRules.cs":f"namespace {name} {{\n    public static class ScoreRules {{\n        public static int Score(int coins, int pointsPerCoin) {{\n            return System.Math.Max(0, coins) * System.Math.Max(0, pointsPerCoin);\n        }}\n    }}\n}}\n",
        "README.md":"# Original Unity source package\n\nImport locally through Unity Package Manager, in a project you own or may modify. The scoring helper is plain C# and must be called from your own gameplay code. Remove the package to uninstall. No injection, compiled game patching or runtime compatibility is implied.\n"
    }
    (output/"Runtime").mkdir()
    for rel,content in files.items():(output/rel).write_text(content,encoding="utf-8",newline="\n")
    manifest={"schema_version":1,"kind":"unity-source-package","slug":slug,"runtime_tested":False,
              "files":[{"path":k,"sha256":digest_bytes(v.encode())} for k,v in sorted(files.items())]}
    (output/"mod-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8",newline="\n")
    return manifest

def unreal_scaffold(output,slug,*,authorized):
    """Original Unreal source-project runtime plugin skeleton; no engine binaries."""
    if not authorized:raise ValueError("Explicit permission required")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,47}",slug):raise ValueError("Use a lowercase plugin identifier")
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    module="RF"+"".join(s.capitalize() for s in slug.split("_"))
    files={
        f"{slug}.uplugin":json.dumps({"FileVersion":3,"Version":1,"VersionName":"0.1.0","FriendlyName":slug,
            "Description":"Original source-project extension","CanContainContent":False,
            "Modules":[{"Name":module,"Type":"Runtime","LoadingPhase":"Default"}]},indent=2)+"\n",
        f"Source/{module}/{module}.Build.cs":f"using UnrealBuildTool;\npublic class {module} : ModuleRules {{\n    public {module}(ReadOnlyTargetRules Target) : base(Target) {{\n        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;\n        PrivateDependencyModuleNames.Add(\"Core\");\n    }}\n}}\n",
        f"Source/{module}/Private/{module}.cpp":f'#include "Modules/ModuleManager.h"\nIMPLEMENT_MODULE(FDefaultModuleImpl, {module})\n',
        "README.md":"# Original Unreal source plugin\n\nPlace in Plugins/ within an authorized Unreal source project. Build with its matching engine/toolchain and enable the plugin. Remove the plugin from the source project to uninstall. This is an empty runtime module, not a compiled-game mod or validated gameplay feature.\n"
    }
    for rel,content in files.items():
        p=output/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content,encoding="utf-8",newline="\n")
    manifest={"schema_version":1,"kind":"unreal-source-plugin","slug":slug,"runtime_tested":False,
        "files":[{"path":k,"sha256":digest_bytes(v.encode())} for k,v in sorted(files.items())]}
    (output/"mod-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8",newline="\n")
    return manifest

def _write_scaffold(output,slug,kind,files):
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    for rel,content in files.items():
        p=output/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content,encoding="utf-8",newline="\n")
    manifest={"schema_version":1,"kind":kind,"slug":slug,"runtime_tested":False,
        "files":[{"path":k,"sha256":digest_bytes(v.encode())} for k,v in sorted(files.items())]}
    (output/"mod-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8",newline="\n")
    return manifest

def ue4ss_scaffold(output,slug,*,authorized):
    """Original UE4SS Lua mod folder. Stays off until the user lists it in mods.txt."""
    if not authorized:raise ValueError("Explicit permission required")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,47}",slug):raise ValueError("Use a lowercase mod identifier")
    return _write_scaffold(output,slug,"ue4ss-lua-mod",{
        f"Mods/{slug}/scripts/main.lua":f'-- Original ReverseForge starter. Uses only documented UE4SS functions.\nlocal NAME = "{slug}"\n\nprint(string.format("[%s] loaded\\n", NAME))\n\nRegisterKeyBind(Key.F8, {{ModifierKey.CONTROL}}, function()\n    print(string.format("[%s] key pressed\\n", NAME))\nend)\n',
        "README.md":f"# Original UE4SS Lua mod\n\nFor an offline game that you may mod, with UE4SS already installed. Copy `Mods/{slug}` into the UE4SS `Mods` folder and add the line `{slug} : 1` to `mods.txt`. Ctrl+F8 prints a message. Run `reverseforge ue4ss-review` on the Mods folder to check that it would start. Set the line to 0 or delete the folder to remove the mod. Not tested in a game.\n"})

def godot_mod_scaffold(output,slug,*,authorized):
    """Original mod for a Godot game that has the Godot Mod Loader. As a ZIP it goes into the mods folder beside the game."""
    if not authorized:raise ValueError("Explicit permission required")
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,47}",slug):raise ValueError("Use a lowercase mod identifier with at least three characters")
    at=f"mods-unpacked/local_author-{slug}"
    return _write_scaffold(output,slug,"godot-mod-loader-mod",{
        f"{at}/manifest.json":json.dumps({"name":slug,"namespace":"local_author","version_number":"0.1.0","description":"Original ReverseForge starter","website_url":"","dependencies":[],"extra":{"godot":{"authors":["Mod author"],"optional_dependencies":[],"compatible_game_version":["0.0.0"],"compatible_mod_loader_version":["7.0.1"],"incompatibilities":[],"load_before":[],"tags":[],"config_schema":{},"description_rich":"","image":None}}},indent=2)+"\n",
        f"{at}/mod_main.gd":f'extends Node\n# Original ReverseForge starter. Uses only the public functions of the Godot Mod Loader.\n\nconst NAME := "local_author-{slug}"\n\nfunc _init() -> void:\n\t# To change a script of the game, write one that extends it and name it here:\n\t# ModLoaderMod.install_script_extension("res://mods-unpacked/" + NAME + "/extensions/name.gd")\n\tpass\n\nfunc _ready() -> void:\n\tModLoaderLog.info("ready", NAME)\n',
        "README.md":f"# Original mod for the Godot Mod Loader\n\nFor an offline Godot 4 game that you may mod and that has the Godot Mod Loader. Change `local_author` to your name in the folder, in `manifest.json` and in `mod_main.gd`: the folder must be called `namespace-name`. Write the version of the game in `compatible_game_version`. Pack the folder `mods-unpacked` as a ZIP and put the ZIP, not its content, into the folder `mods` beside the game. Delete the ZIP to remove the mod. The starter was loaded by Godot Mod Loader 7.0.1 in an original game, not in yours.\n"})

def skse_scaffold(output,slug,*,authorized):
    """Original SKSE64 plugin source. The builder must state the game version; none is assumed."""
    if not authorized:raise ValueError("Explicit permission required")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,47}",slug):raise ValueError("Use a lowercase plugin identifier")
    return _write_scaffold(output,slug,"skse64-plugin-source",{
        "CMakeLists.txt":f'cmake_minimum_required(VERSION 3.21)\nproject({slug} LANGUAGES CXX)\nset(GAME_RUNTIME "" CACHE STRING "Exact Skyrim version you tested, such as 1.6.1170")\nif(NOT GAME_RUNTIME MATCHES "^[0-9]+\\\\.[0-9]+\\\\.[0-9]+$")\n  message(FATAL_ERROR "Set -DGAME_RUNTIME to the exact game version you tested")\nendif()\nstring(REPLACE "." "," RF_RUNTIME "${{GAME_RUNTIME}}")\nadd_library({slug} SHARED src/plugin.cpp)\ntarget_compile_features({slug} PRIVATE cxx_std_17)\ntarget_compile_definitions({slug} PRIVATE "RF_RUNTIME=${{RF_RUNTIME}}")\n',
        "src/plugin.cpp":f'''// Original starter. Declares its data in the layout that the public SKSE64 PluginAPI.h documents.
#ifndef RF_RUNTIME
#error Define RF_RUNTIME as the game version you tested, for example 1,6,1170
#endif
using U32 = unsigned int;
constexpr U32 pack(U32 major, U32 minor, U32 build) {{ return major << 24 | minor << 16 | build << 4; }}

struct VersionData {{
    U32 dataVersion;
    U32 pluginVersion;
    char name[256];
    char author[256];
    char supportEmail[252];
    U32 versionIndependenceEx;
    U32 versionIndependence;
    U32 compatibleVersions[16];
    U32 seVersionRequired;
}};
static_assert(sizeof(U32) == 4 && sizeof(VersionData) == 848, "SKSE64 version data layout");

extern "C" {{
__declspec(dllexport) extern const VersionData SKSEPlugin_Version = {{1, 1, "{slug}", "Project author", "", 0, 0, {{pack(RF_RUNTIME)}}, 0}};

// SKSE64 calls this once at startup. Add your own code here and return false to be unloaded.
__declspec(dllexport) bool SKSEPlugin_Load(const void* skse) {{ return skse != nullptr; }}
}}
''',
        "README.md":f"# Original SKSE64 plugin source\n\nBuild with Visual Studio's x64 tools: `cmake -S . -B build -A x64 -DGAME_RUNTIME=1.6.1170`, using the exact version that you tested. The plugin does nothing yet. Check the result with `reverseforge skse-inspect {slug}.dll --runtime 1.6.1170 --authorized`. To install, copy the DLL to `Data/SKSE/Plugins`; delete it to uninstall. Contains no SKSE code. Not tested in the game.\n"})

def bepinex_scaffold(output,slug,*,authorized):
    """Original BepInEx 5 plugin source. The builder points it at the DLLs of a game they may mod; none is included."""
    if not authorized:raise ValueError("Explicit permission required")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,47}",slug):raise ValueError("Use a lowercase plugin identifier")
    guid="reverseforge."+slug;name="RF"+"".join(s.capitalize() for s in slug.split("_"))
    return _write_scaffold(output,slug,"bepinex5-plugin-source",{
        f"{slug}.csproj":f'''<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>netstandard2.0</TargetFramework>
    <AssemblyName>{slug}</AssemblyName>
    <RootNamespace>{name}</RootNamespace>
    <Version>0.1.0</Version>
  </PropertyGroup>
  <Target Name="CheckGameFolders" BeforeTargets="ResolveAssemblyReferences" Condition="!Exists('$(BepInExDir)/BepInEx.dll') Or !Exists('$(ManagedDir)/UnityEngine.dll')">
    <Error Text="Set -p:BepInExDir to the BepInEx/core folder and -p:ManagedDir to the game's Managed folder" />
  </Target>
  <ItemGroup>
    <Reference Include="BepInEx" HintPath="$(BepInExDir)/BepInEx.dll" Private="false" />
    <Reference Include="UnityEngine" HintPath="$(ManagedDir)/UnityEngine.dll" Private="false" />
    <Reference Include="UnityEngine.CoreModule" HintPath="$(ManagedDir)/UnityEngine.CoreModule.dll" Private="false" Condition="Exists('$(ManagedDir)/UnityEngine.CoreModule.dll')" />
  </ItemGroup>
</Project>
''',
        "Plugin.cs":f'''// Original starter. It only writes one line to the BepInEx log.
using BepInEx;

namespace {name}
{{
    [BepInPlugin(Id, "{slug}", "0.1.0")]
    public class Plugin : BaseUnityPlugin
    {{
        public const string Id = "{guid}";

        private void Awake()
        {{
            Logger.LogInfo(Id + " loaded");
        }}
    }}
}}
''',
        "README.md":f"# Original BepInEx 5 plugin source\n\nFor an offline Unity (Mono) game that you may mod, with BepInEx 5 already installed. Build with `dotnet build -c Release -p:BepInExDir=GAME/BepInEx/core -p:ManagedDir=GAME/GAME_Data/Managed`. Games on an old Unity version need another `TargetFramework`, such as net35 or net46. Run `reverseforge bepinex-inspect {slug}.dll --authorized` on the result. To install, copy the DLL to `BepInEx/plugins`; delete it to uninstall. IL2CPP games and BepInEx 6 need a different project. Contains no BepInEx, Unity or game files. Not tested in a game.\n"
    })

def _slug(slug,authorized,what):
    if not authorized:raise ValueError("Explicit permission required")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,47}",slug):raise ValueError(f"Use a lowercase {what} identifier")
    return "RF"+"".join(s.capitalize() for s in slug.split("_"))

def bepinex6_scaffold(output,slug,*,authorized):
    """Original BepInEx 6 plugin source for Unity games built with IL2CPP."""
    name=_slug(slug,authorized,"plugin");guid="reverseforge."+slug
    return _write_scaffold(output,slug,"bepinex6-il2cpp-plugin-source",{
        f"{slug}.csproj":f'''<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net6.0</TargetFramework>
    <AssemblyName>{slug}</AssemblyName>
    <RootNamespace>{name}</RootNamespace>
    <Version>0.1.0</Version>
  </PropertyGroup>
  <Target Name="CheckGameFolders" BeforeTargets="ResolveAssemblyReferences" Condition="!Exists('$(BepInExDir)/core/BepInEx.Unity.IL2CPP.dll')">
    <Error Text="Set -p:BepInExDir to the BepInEx folder of the game" />
  </Target>
  <ItemGroup>
    <Reference Include="$(BepInExDir)/core/*.dll" Private="false" />
    <Reference Include="$(BepInExDir)/interop/*.dll" Private="false" />
  </ItemGroup>
</Project>
''',
        "Plugin.cs":f'''// Original starter. It only writes one line to the BepInEx log.
using BepInEx;
using BepInEx.Unity.IL2CPP;

namespace {name}
{{
    [BepInPlugin(Id, "{slug}", "0.1.0")]
    public class Plugin : BasePlugin
    {{
        public const string Id = "{guid}";

        public override void Load()
        {{
            Log.LogInfo(Id + " loaded");
        }}
    }}
}}
''',
        "README.md":f"# Original BepInEx 6 plugin source (IL2CPP)\n\nFor an offline Unity game built with IL2CPP that you may mod, with BepInEx 6 for IL2CPP already installed. Start the game once first: the loader then writes stand-ins for the classes of the game to `BepInEx/interop`. Build in ReverseForge Studio, or with `dotnet build -c Release -p:BepInExDir=GAME/BepInEx`. To install, copy the DLL to `BepInEx/plugins`; delete it to uninstall. BepInEx 6 is still in development, so names can change between its builds. Contains no BepInEx, Unity or game files. Not tested in a game.\n"})

def melonloader_scaffold(output,slug,*,authorized):
    """Original MelonLoader mod source for Unity games, Mono or IL2CPP."""
    name=_slug(slug,authorized,"mod")
    return _write_scaffold(output,slug,"melonloader-mod-source",{
        "Mod.cs":f'''// Original starter. It only writes one line to the MelonLoader console.
using MelonLoader;

[assembly: MelonInfo(typeof({name}.Mod), "{slug}", "0.1.0", "Project author")]
// Without names, the mod is for any game. Put the developer and the title of the game here, as the console shows them.
[assembly: MelonGame(null, null)]

namespace {name}
{{
    public class Mod : MelonMod
    {{
        public override void OnInitializeMelon()
        {{
            LoggerInstance.Msg("loaded");
        }}
    }}
}}
''',
        "README.md":f"# Original MelonLoader mod source\n\nFor an offline Unity game that you may mod, with MelonLoader 0.5.5 or newer already installed. Build in ReverseForge Studio with the game linked: it takes the DLLs from the `MelonLoader` folder of the game and from its `Managed` folder. To install, copy the DLL to `Mods`; delete it to uninstall. Contains no MelonLoader, Unity or game files. Not tested in a game.\n"})

def fabric_scaffold(output,slug,*,authorized):
    """Original Fabric mod source. The builder states the versions; none is assumed."""
    name=_slug(slug,authorized,"mod");package="reverseforge."+slug;path=package.replace(".","/")
    return _write_scaffold(output,slug,"fabric-mod-source",{
        "settings.gradle":f"pluginManagement {{\n    repositories {{\n        maven {{ url = 'https://maven.fabricmc.net/' }}\n        gradlePluginPortal()\n    }}\n}}\nrootProject.name = '{slug}'\n",
        "gradle.properties":"# Fill in the versions for your game from https://fabricmc.net/develop/\nminecraft_version=\nyarn_mappings=\nloader_version=\nloom_version=\nmod_version=0.1.0\n",
        "build.gradle":f"plugins {{\n    id 'fabric-loom' version \"${{loom_version}}\"\n}}\n\nversion = project.mod_version\ngroup = '{package}'\n\ndependencies {{\n    minecraft \"com.mojang:minecraft:${{project.minecraft_version}}\"\n    mappings \"net.fabricmc:yarn:${{project.yarn_mappings}}:v2\"\n    modImplementation \"net.fabricmc:fabric-loader:${{project.loader_version}}\"\n}}\n\nprocessResources {{\n    inputs.property 'version', project.version\n    filesMatching('fabric.mod.json') {{ expand 'version': project.version }}\n}}\n",
        "src/main/resources/fabric.mod.json":json.dumps({"schemaVersion":1,"id":slug,"version":"${version}","name":slug,"description":"Original starter","authors":["Project author"],"environment":"*","entrypoints":{"main":[f"{package}.{name}"]},"depends":{"fabricloader":"*","minecraft":"*"}},indent=2)+"\n",
        f"src/main/java/{path}/{name}.java":f'''package {package};

import net.fabricmc.api.ModInitializer;

/** Original starter. It only writes one line to the log. */
public class {name} implements ModInitializer {{
    @Override
    public void onInitialize() {{
        System.out.println("{slug} loaded");
    }}
}}
''',
        "README.md":"# Original Fabric mod source\n\nFor Minecraft Java Edition with the Fabric Loader. Fill in `gradle.properties` with the versions of your game first: none is assumed. Before you publish, put the versions that you tested into `depends` of `fabric.mod.json`. Building needs a JDK and Gradle and downloads Minecraft and its mappings, so do it yourself: `gradle build`. The JAR is in `build/libs`; copy it to `mods`, delete it to uninstall. Contains no Minecraft or Fabric files. Not built and not tested in the game.\n"})

def reshade_scaffold(output,slug,*,authorized):
    """Original ReShade FX effect: exposure, saturation and contrast after the game has drawn its picture."""
    name=_slug(slug,authorized,"effect")
    return _write_scaffold(output,slug,"reshade-effect",{
        f"Shaders/{slug}.fx":f'''// Original starter. Works on the finished picture, so it changes no file of the game.
#include "ReShade.fxh"

uniform float Exposure <
    ui_type = "slider";
    ui_min = -2.0; ui_max = 2.0;
    ui_label = "Exposure (stops)";
> = 0.0;

uniform float Saturation <
    ui_type = "slider";
    ui_min = 0.0; ui_max = 2.0;
    ui_label = "Saturation";
> = 1.0;

uniform float Contrast <
    ui_type = "slider";
    ui_min = 0.5; ui_max = 1.5;
    ui_label = "Contrast";
> = 1.0;

float3 {name}PS(float4 position : SV_Position, float2 texcoord : TEXCOORD) : SV_Target
{{
    float3 color = tex2D(ReShade::BackBuffer, texcoord).rgb;
    color *= exp2(Exposure);
    float luma = dot(color, float3(0.2126, 0.7152, 0.0722));
    color = lerp(luma.xxx, color, Saturation);
    color = (color - 0.5) * Contrast + 0.5;
    return saturate(color);
}}

technique {name}
{{
    pass
    {{
        VertexShader = PostProcessVS;
        PixelShader = {name}PS;
    }}
}}
''',
        "README.md":f"# Original ReShade effect\n\nFor a game where you use ReShade already. Copy `Shaders/{slug}.fx` to the `reshade-shaders/Shaders` folder of the game and reload the effects. With the values that it starts with, the picture stays the same. Delete the file to remove it. Many online games do not allow ReShade: use it offline. Contains no ReShade code. Not tested in a game.\n"})

SCAFFOLDS={"godot":godot_scaffold,"godot-mod":godot_mod_scaffold,"rules-demo":rules_scaffold,"unity":unity_scaffold,"unreal":unreal_scaffold,"ue4ss-lua":ue4ss_scaffold,"skse":skse_scaffold,"bepinex":bepinex_scaffold,"bepinex6-il2cpp":bepinex6_scaffold,"melonloader":melonloader_scaffold,"fabric":fabric_scaffold,"reshade":reshade_scaffold}
COMPILED={"bepinex","bepinex6-il2cpp","melonloader"}  # modbuild.py makes a DLL of these
