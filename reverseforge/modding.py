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
        "README.md":'''# Extensão do editor Godot 4 (estrutura inicial)

Para um projeto Godot 4 **seu**. Não é um mod para um jogo já compilado.

1. Copie a pasta `addons` para o projeto.
2. Ative em Project Settings > Plugins. O item de menu novo só mostra uma mensagem.
3. Para tirar, desative e apague a pasta.

Teste primeiro em uma cópia do projeto. Ainda não foi testada no seu projeto.
'''
    }
    for rel,content in files.items():
        (output/rel).write_text(content,encoding="utf-8",newline="\n")
    manifest={"schema_version":1,"kind":"godot4-editor-addon","slug":slug,"runtime_tested":False,
              "files":[{"path":k,"sha256":digest_bytes(v.encode())} for k,v in sorted(files.items())]}
    (output/"mod-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8",newline="\n")
    return manifest

DEMO_TEXT='''# Demonstração: regras de pontuação

Um arquivo de regras para o jogo de teste do ReverseForge. Não é um mod para um jogo real, e não há o que compilar nem instalar.

## Configurar
Mude os números em `rules.json`, de 0 a 10000:
- `coin_points`: pontos por moeda. O original é 10.
- `enemy_points`: pontos por inimigo. O original é 50.
- `finish_bonus`: pontos por terminar a fase. O original é 100.

Não mude `schema_version` nem `target`: eles dizem para que o arquivo serve.

## Conferir
O Studio confere o arquivo quando o cria. Para calcular uma partida, na pasta deste arquivo:

    reverseforge mod-demo --rules rules.json --coins 3 --enemies 2 --finished

O resultado é moedas × `coin_points` + inimigos × `enemy_points`, mais `finish_bonus` se a fase terminou.

## Desfazer
Sem `--rules rules.json`, a pontuação volta à original. Para descartar tudo, apague esta pasta.
'''

def rules_scaffold(output, slug, *, authorized):
    """A data-only mod for the original ReverseForge scoring demo."""
    if not authorized:
        raise ValueError("Explicit permission required")
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,47}",slug):
        raise ValueError("Use a lowercase mod identifier")
    output=Path(output);output.mkdir(parents=True,exist_ok=False)
    data={"schema_version":1,"target":"reverseforge-original-score-demo","id":slug,
          "coin_points":20,"enemy_points":75,"finish_bonus":120}
    (output/"README.md").write_text(DEMO_TEXT,encoding="utf-8",newline="\n")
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
        "README.md":'''# Pacote para Unity (estrutura inicial)

Para um projeto Unity **seu** ou que você pode alterar. Não é um mod para um jogo já compilado.

1. No Package Manager, escolha instalar do disco e aponte para `package.json`.
2. A conta de pontos é C# comum: chame-a do seu próprio código.
3. Para tirar, remova o pacote no Package Manager.

Compilação e funcionamento no seu projeto ainda não foram testados.
'''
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
        "README.md":'''# Plugin para Unreal (estrutura inicial)

Para um projeto Unreal **seu**, com o código-fonte. É um módulo vazio, não um mod para um jogo já compilado.

1. Copie esta pasta para `Plugins/` do projeto.
2. Compile com a versão do motor e o compilador que o projeto usa, e ative o plugin.
3. Para tirar, apague a pasta do plugin.

Compilação e funcionamento ainda não foram testados.
'''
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
        "README.md":f'''# Mod em Lua para UE4SS (estrutura inicial)

**O que faz hoje:** Ctrl+F8 escreve uma mensagem. O que você quer do mod ainda precisa ser escrito em `main.lua`.

## Precisa de
Um jogo Unreal offline que você pode modificar, com o UE4SS já instalado. Não há nada para compilar.

## Instalar e testar
1. Copie `Mods/{slug}` para a pasta `Mods` do UE4SS.
2. Acrescente a linha `{slug} : 1` no `mods.txt`.
3. Antes de abrir o jogo, confira se ele iniciaria: Mods & jogos > Mods no seu jogo, ou `reverseforge ue4ss-review`.

## Desfazer
Troque a linha para `{slug} : 0`, ou apague a pasta.

Ainda não foi testado em um jogo.
'''})

def godot_mod_scaffold(output,slug,*,authorized):
    """Original mod for a Godot game that has the Godot Mod Loader. As a ZIP it goes into the mods folder beside the game."""
    if not authorized:raise ValueError("Explicit permission required")
    if not re.fullmatch(r"[a-z][a-z0-9_]{2,47}",slug):raise ValueError("Use a lowercase mod identifier with at least three characters")
    at=f"mods-unpacked/local_author-{slug}"
    return _write_scaffold(output,slug,"godot-mod-loader-mod",{
        f"{at}/manifest.json":json.dumps({"name":slug,"namespace":"local_author","version_number":"0.1.0","description":"Original ReverseForge starter","website_url":"","dependencies":[],"extra":{"godot":{"authors":["Mod author"],"optional_dependencies":[],"compatible_game_version":["0.0.0"],"compatible_mod_loader_version":["7.0.1"],"incompatibilities":[],"load_before":[],"tags":[],"config_schema":{},"description_rich":"","image":None}}},indent=2)+"\n",
        f"{at}/mod_main.gd":f'extends Node\n# Original ReverseForge starter. Uses only the public functions of the Godot Mod Loader.\n\nconst NAME := "local_author-{slug}"\n\nfunc _init() -> void:\n\t# To change a script of the game, write one that extends it and name it here:\n\t# ModLoaderMod.install_script_extension("res://mods-unpacked/" + NAME + "/extensions/name.gd")\n\tpass\n\nfunc _ready() -> void:\n\tModLoaderLog.info("ready", NAME)\n',
        "README.md":'''# Mod para o Godot Mod Loader (estrutura inicial)

**O que faz hoje:** carrega e escreve uma linha no log. O que você quer do mod ainda precisa ser escrito em `mod_main.gd`.

## Precisa de
Um jogo Godot 4 offline que você pode modificar e que tem o Godot Mod Loader. Não há nada para compilar.

## Preparar
1. Troque `local_author` pelo seu nome na pasta, no `manifest.json` e no `mod_main.gd`. A pasta precisa se chamar `autor-nome`.
2. Escreva a versão do jogo em `compatible_game_version`.
3. Compacte a pasta `mods-unpacked` em um ZIP. Este README e o plano ficam fora dele.

## Instalar e desfazer
Ponha o ZIP, sem extrair, na pasta `mods` ao lado do jogo. Para tirar, apague o ZIP.

Esta estrutura foi carregada pelo Godot Mod Loader 7.0.1 em um jogo original de teste, não no seu.
'''})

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
        "README.md":f'''# Plugin C++ para SKSE64 (estrutura inicial)

**O que faz hoje:** nada, além de ser reconhecido pelo SKSE64. O que você quer do mod ainda precisa ser escrito em `src/plugin.cpp`.

## Precisa de
- Windows com Visual Studio ou Build Tools, com "Desenvolvimento para desktop com C++" (x64)
- CMake 3.21 ou mais novo
- Skyrim com o SKSE64 da mesma versão. Nos comandos, troque `1.6.1170` pela versão exata do seu jogo
- Para ler dados do jogo ou mostrar algo na tela: as interfaces do SKSE64 ou uma biblioteca feita sobre elas. Esta pasta não traz nenhuma. Confira a licença antes de usar

## Compilar
Abra o terminal nesta pasta. O primeiro comando só prepara o projeto; o segundo compila.

```
cmake -S . -B build -A x64 -DGAME_RUNTIME=1.6.1170
cmake --build build --config Release
```

O resultado é `build/Release/{slug}.dll`. O Studio ainda não compila C++.

## Conferir sem abrir o jogo
```
reverseforge skse-inspect build/Release/{slug}.dll --runtime 1.6.1170 --authorized
```

## Instalar, testar e desfazer
Copie a DLL para `Data/SKSE/Plugins`. Teste com uma cópia do save. Para tirar, feche o jogo e apague a DLL.

Não contém código do SKSE64. Ainda não foi compilado neste computador nem testado no jogo.
'''})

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
        "README.md":f'''# Plugin C# para BepInEx 5 (estrutura inicial)

**O que faz hoje:** escreve uma linha no log. O que você quer do mod ainda precisa ser escrito em `Plugin.cs`.

## Precisa de
- Um jogo Unity (Mono) offline que você pode modificar, com o BepInEx 5 já instalado
- SDK do .NET

Jogos em IL2CPP e o BepInEx 6 usam outro modelo.

## Compilar
No Studio, com o jogo vinculado: Compilar. Ou no terminal, nesta pasta, trocando `JOGO` pela pasta do jogo:

```
dotnet build -c Release -p:BepInExDir=JOGO/BepInEx/core -p:ManagedDir=JOGO/JOGO_Data/Managed
```

O resultado é `{slug}.dll`, em `bin/Release`. Jogos com Unity antigo podem pedir outro `TargetFramework`, como net35 ou net46.

## Conferir, instalar e desfazer
Confira sem abrir o jogo: `reverseforge bepinex-inspect {slug}.dll --authorized`. Copie a DLL para `BepInEx/plugins`. Para tirar, apague a DLL.

Não contém arquivos do BepInEx, da Unity ou do jogo. Ainda não foi testado em um jogo.
'''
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
        "README.md":'''# Plugin C# para BepInEx 6, IL2CPP (estrutura inicial)

**O que faz hoje:** escreve uma linha no log. O que você quer do mod ainda precisa ser escrito em `Plugin.cs`.

## Precisa de
- Um jogo Unity em IL2CPP, offline, que você pode modificar, com o BepInEx 6 para IL2CPP já instalado
- O jogo aberto uma vez antes: o BepInEx cria em `BepInEx/interop` as classes que o código usa
- SDK do .NET

## Compilar
No Studio, com o jogo vinculado: Compilar. Ou no terminal, nesta pasta, trocando `JOGO` pela pasta do jogo:

```
dotnet build -c Release -p:BepInExDir=JOGO/BepInEx
```

## Instalar e desfazer
Copie a DLL para `BepInEx/plugins`. Para tirar, apague a DLL.

O BepInEx 6 ainda está em desenvolvimento, e nomes podem mudar entre versões. Não contém arquivos do BepInEx, da Unity ou do jogo. Ainda não foi testado em um jogo.
'''})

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
        "README.md":'''# Mod C# para MelonLoader (estrutura inicial)

**O que faz hoje:** escreve uma linha no log. O que você quer do mod ainda precisa ser escrito em `Mod.cs`.

## Precisa de
- Um jogo Unity offline que você pode modificar, com o MelonLoader 0.5.5 ou mais novo, aberto uma vez
- SDK do .NET

## Compilar
No Studio, com o jogo vinculado: Compilar. Ele usa as DLLs da pasta `MelonLoader` e da pasta `Managed` do jogo.

## Instalar e desfazer
Copie a DLL para `Mods`. Para tirar, apague a DLL.

Não contém arquivos do MelonLoader, da Unity ou do jogo. Ainda não foi testado em um jogo.
'''})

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
        "README.md":'''# Mod Java para Fabric (estrutura inicial)

**O que faz hoje:** escreve uma linha no log. O que você quer do mod ainda precisa ser escrito no arquivo `.java`.

## Precisa de
- Minecraft Java Edition com o Fabric Loader
- JDK e Gradle
- As versões do seu jogo em `gradle.properties`: nenhuma foi suposta

## Compilar
O Studio não compila este modelo, porque o Gradle baixa o Minecraft e os mapeamentos. No terminal, nesta pasta:

```
gradle build
```

O JAR fica em `build/libs`.

## Instalar e desfazer
Copie o JAR para `mods`. Para tirar, apague o JAR. Antes de publicar, escreva em `depends`, no `fabric.mod.json`, as versões que você testou.

Não contém arquivos do Minecraft ou do Fabric. Ainda não foi compilado nem testado no jogo.
'''})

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
        "README.md":f'''# Efeito para ReShade (estrutura inicial)

**O que faz hoje:** com os valores iniciais, a imagem fica igual. Mude exposição, saturação e contraste no menu do ReShade.

## Precisa de
Um jogo em que você já usa o ReShade. Não há nada para compilar.

## Instalar e desfazer
Copie `Shaders/{slug}.fx` para `reshade-shaders/Shaders` do jogo e recarregue os efeitos. Para tirar, apague o arquivo.

Muitos jogos online não permitem o ReShade: use offline. Não contém código do ReShade. Ainda não foi testado em um jogo.
'''})

SCAFFOLDS={"godot":godot_scaffold,"godot-mod":godot_mod_scaffold,"rules-demo":rules_scaffold,"unity":unity_scaffold,"unreal":unreal_scaffold,"ue4ss-lua":ue4ss_scaffold,"skse":skse_scaffold,"bepinex":bepinex_scaffold,"bepinex6-il2cpp":bepinex6_scaffold,"melonloader":melonloader_scaffold,"fabric":fabric_scaffold,"reshade":reshade_scaffold}
COMPILED={"bepinex","bepinex6-il2cpp","melonloader"}  # modbuild.py makes a DLL of these
