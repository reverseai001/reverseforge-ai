# v1.6 — compare observed layouts and rehearse SDK packages

## Native reverse engineering
```sh
reverseforge layout-compare inputs/target.elf inputs/reconstructed.o ForgeStats ForgeStats --authorized
```
Use an authorized target with DWARF and a reconstruction object independently built with debug info in a safe environment. Optional `--mapping fields.json` maps every named target member to a distinct candidate name (manual hypothesis). Both ELF architectures, class and endianness must agree. Compares total size, byte offsets and byte sizes; unmatched fields are differences. Bitfields, missing declarations and unknown offsets remain inconclusive. Matching observed bytes does not prove ABI, type, semantic or runtime equivalence. Do not run unknown objects. Install the optional dwarf extra separately if needed.

## SDK mod scaffolds
```sh
reverseforge mod-scaffold --kind unreal --slug my_plugin --out runs/plugin --authorized
reverseforge mod-sdk-review runs/plugin --rehearse --authorized
```
Same review for `--kind godot` and `--kind unity`. Validates local scaffold manifest, hashes, descriptor fields, declared source/entry point and scope. The disposable rehearsal verifies destination file contents and restoration of the initial fixture tree. It never installs into a game, executes scripts or resolves dependencies. Original Unreal runtime module is empty; engine builds and game compatibility not claimed. For actual SDKs, pin game and loader version, confirm official documentation and modding permissions, and validate separately. Create Nexus/common release drafts using the existing mod-package tools only after testing.

Cloud smoke confirmed the original generated addon registers in the official Godot 4.4.1 headless editor. That is an editor activation test, not a runtime game mod. Unity and Unreal have only disposable filesystem rehearsal in this version. Godot archive reference: https://godotengine.org/download/archive/4.4.1-stable/; headless invocation documentation: https://docs.godotengine.org/en/4.4/tutorials/editor/command_line_tutorial.html.
