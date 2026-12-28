# v2.2: BepInEx plugins

These commands read .NET metadata only. They never load a DLL or start a game.
```sh
reverseforge bepinex-inspect runs/MyPlugin.dll --authorized
reverseforge bepinex-review runs/plugins --process Game.exe --authorized
```
`bepinex-inspect` shows what one DLL declares: GUID, version, dependencies, processes, incompatibilities and the Harmony patches written as attributes.

`bepinex-review` applies the start rules of the public BepInEx 5 loader to a plugins folder:

- `load_order` lists the plugins that would load, in order;
- `not_loaded` gives a reason for each of the others, such as `missing_dependency` or `other_process`;
- `issues` lists older copies, invalid GUIDs, forgotten attributes and dependency cycles;
- `overlapping_patches` lists game methods that two or more plugins patch. It is a place to look, not proof of a conflict.

| Status | Meaning |
| --- | --- |
| consistent | Every plugin would load |
| issues_found | At least one would not, or a file has a problem |
| unknown | BepInEx 6 plugins, or a base class in another file |

## Starter
`mod-scaffold --kind bepinex` writes a C# project that logs one line. It includes no BepInEx, Unity or game files: you point the build at the DLLs of a game that you may mod.

## Limits
- BepInEx 6 plugins are listed but not decided.
- Patches made with code, and patch targets computed at run time, are not visible. A target type declared on an outer class is not carried to a nested patch class.
- The rules come from reading the public source. They were not compared with a running BepInEx, and no published plugin was tested.
