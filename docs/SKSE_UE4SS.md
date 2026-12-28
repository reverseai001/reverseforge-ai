# v2.0 — SKSE64 plugins and UE4SS folders

Both commands only read files. They never load a DLL, run a script or start a game.

## SKSE64
```sh
reverseforge skse-inspect runs/plugin.dll --runtime 1.6.1170 --skse 2.2.6 --address-library present --authorized
```
Reads the `SKSEPlugin_Version` structure from the PE export table and applies the checks SKSE64 publishes in [PluginManager.cpp](https://github.com/ianpatt/skse64/blob/master/skse64/PluginManager.cpp). Without `--runtime` it only shows what the plugin declares. Use `--store gog` or `--store epic` for those builds.

| Status | Meaning |
| --- | --- |
| inspected | No runtime was given |
| declared_compatible | The declaration passes every check |
| declared_incompatible | `reasons` says which check fails |
| unknown | `unknown` says what is missing, such as whether the Address Library file exists |

Before 1.6.317, SKSE asks the plugin at run time, so the answer is always `unknown`. The support email in the file is left out of the report, because SKSE's header says it is not for showing to users.

The checks follow the current public source. The rule for the 1.7.99 Address Library format is applied from that game version on. SKSE's list of known bad plugins was empty in the source read and is not consulted. A plugin can still refuse to load by itself.

## UE4SS
```sh
reverseforge ue4ss-review runs/Mods --authorized
```
Follows the start rules in [UE4SSProgram.cpp](https://github.com/UE4SS-RE/RE-UE4SS/blob/main/UE4SS/src/UE4SSProgram.cpp): entries of `mods.txt` in order, then folders with `enabled.txt`. It reports `ordered`, `unordered` and `not_started`, and problems such as:

- a listed mod that is not installed, or whose name differs only in upper and lower case
- a missing `scripts/main.lua` or `dlls/main.dll`
- `enabled.txt` starting a mod that `mods.txt` turns off
- a dot in the folder name, because UE4SS drops the last part of the name
- a space in the folder name, because `mods.txt` entries lose their spaces

Lua and C++ mods start in separate passes, so the order holds within each type.

Since v2.2 you can add the folders from `ModsFolderPaths` and the list from `ControllingModsTxt`:
```sh
reverseforge ue4ss-review runs/Mods --extra-mods runs/SharedMods --controlling-list runs/mods.txt --authorized
```
With a controlling list, it is the only list used, as the [UE4SS guide](https://docs.ue4ss.com/dev/installation-guide.html) says. Without one, each folder follows its own `mods.txt`. The guide does not say which copy wins when two folders hold the same mod, or whether a list can start a mod from another folder, so those mods are reported as `undecided`. `UE4SS-settings.ini` itself is not read.

## Starters (v2.1)
`mod-scaffold --kind ue4ss-lua` writes a Lua mod folder that `ue4ss-review` accepts once you list it in `mods.txt`. `mod-scaffold --kind skse` writes plugin source with a CMake file that refuses to build until you state the exact game version; `skse-inspect` reads the built DLL. Both are original code with no SKSE or UE4SS files, and neither was loaded in a game.
