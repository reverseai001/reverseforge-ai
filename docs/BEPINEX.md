# v2.2: BepInEx plugins

These commands read .NET metadata only. They never load a DLL or start a game.
```sh
reverseforge bepinex-inspect runs/MyPlugin.dll --authorized
reverseforge bepinex-review runs/plugins --process Game.exe --authorized
```
`bepinex-inspect` shows what one DLL declares: GUID, version, dependencies, processes, incompatibilities and the Harmony patches written as attributes.

`bepinex-review` applies the start rules of BepInEx 5 or, since v2.3, BepInEx 6 to a plugins folder. `loader` says which one:

- `load_order` lists the plugins that would load, in order;
- `not_loaded` gives a reason for each of the others, such as `missing_dependency` or `other_process`;
- `issues` lists older copies, invalid GUIDs, forgotten attributes and dependency cycles;
- `overlapping_patches` lists game methods that two or more plugins patch. It is a place to look, not proof of a conflict.

| Status | Meaning |
| --- | --- |
| consistent | Every plugin would load |
| issues_found | At least one would not, or a file has a problem |
| unknown | Several kinds of BepInEx 6 plugin in one folder, a version range that is not understood, or a base class in another file |

## Starter
`mod-scaffold --kind bepinex` writes a C# project that logs one line. It includes no BepInEx, Unity or game files: you point the build at the DLLs of a game that you may mod.

## Limits
- A folder that mixes BepInEx 5 with 6, or two kinds of BepInEx 6 plugin, is not fully decided.
- Patches made with code, and patch targets computed at run time, are not visible. A target type declared on an outer class is not carried to a nested patch class.
- The BepInEx 6 rules matched the real 6.0.0-be.794 chainloader on 400 random folders of original plugins: `scripts/verify-bepinex6.py`. It ran without Unity. The BepInEx 5 rules come from its public source and were not compared with a running loader. No published plugin was tested.
