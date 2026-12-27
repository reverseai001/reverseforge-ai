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
        (output/rel).write_text(content,encoding="utf-8")
    manifest={"schema_version":1,"kind":"godot4-editor-addon","slug":slug,"runtime_tested":False,
              "files":[{"path":k,"sha256":digest_bytes(v.encode())} for k,v in sorted(files.items())]}
    (output/"mod-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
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
    (output/"rules.json").write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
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
    for rel,content in files.items():(output/rel).write_text(content,encoding="utf-8")
    manifest={"schema_version":1,"kind":"unity-source-package","slug":slug,"runtime_tested":False,
              "files":[{"path":k,"sha256":digest_bytes(v.encode())} for k,v in sorted(files.items())]}
    (output/"mod-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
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
        p=output/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content,encoding="utf-8")
    manifest={"schema_version":1,"kind":"unreal-source-plugin","slug":slug,"runtime_tested":False,
        "files":[{"path":k,"sha256":digest_bytes(v.encode())} for k,v in sorted(files.items())]}
    (output/"mod-manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    return manifest
