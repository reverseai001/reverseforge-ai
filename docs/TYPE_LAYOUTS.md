# v2.1: C++ classes, Ghidra types and draft headers

v2.2 adds PDB files and templates: see [PDB_AND_TEMPLATES.md](PDB_AND_TEMPLATES.md).

## Reading classes from debug information
```sh
reverseforge type-list inputs/game --contains player --authorized
reverseforge type-layout inputs/game game::Player --authorized > runs/player.json
```
`type-layout` reads one class, struct or union from an ELF file, or from a PE file that carries DWARF (MinGW and Clang builds). It needs no extra package. The report has:

- base classes with offset, access and whether they are virtual;
- every reachable member as a path with an absolute offset, such as `inner.v.y`, through nested, anonymous and inherited records;
- bit-fields as width plus bit offset from the start of the record;
- methods with virtual table slot when recorded, static members and the virtual table pointer offset.

| Status | Meaning |
| --- | --- |
| found | One shape. `definitions` counts identical copies in the file |
| ambiguous | The same name has different shapes |
| declaration_only | The compiler left the definition in another file |
| split_debug_info | The types are in separate `.dwo` files, which are not read |
| no_debug_info, not_found, partial_limit | As named |

`hidden` marks a member that a plain name cannot reach, because a derived class reuses the name or two bases share it. `dwarf-layout` and `layout-compare` keep their v1.3 and v1.6 behavior.

## Draft header
```sh
reverseforge type-header inputs/game game::Player --out runs/player-draft --authorized
g++ -std=c++17 -fsyntax-only -fno-access-control -Wno-invalid-offsetof runs/player-draft/layout_check.cpp
```
Writes `types.hpp` with the class and everything it holds by value, `layout_check.cpp` with compile-time checks, and `report.json`. Template instances become explicit specializations. A member whose type cannot be written becomes raw bytes of the same size and is listed in `notes`. The draft is not original source: bodies, macros, typedef names and default arguments are not recovered.

## Ghidra types
`decompile` now also exports up to 500 structures and unions (`--max-types`, 0 to skip) to `types.jsonl`.
```sh
reverseforge ghidra-types runs/ghidra-demo --authorized
reverseforge ghidra-type runs/ghidra-demo /auto_structs/astruct --authorized > runs/astruct.json
reverseforge type-compare runs/player.json runs/astruct.json
```
These reports are always `inferred`, even when Ghidra took the type from debug data; `origin` says where Ghidra files it. `type-compare` works by position, so a different name is listed apart from a layout difference.

## Evidence packets
`prepare --layout` accepts `dwarf-layout`, `type-layout` and `ghidra-type` reports. DWARF entries get `L` IDs, Ghidra entries get `G` IDs. A claim marked `observed` that cites only `G` entries is invalid. `layout-assertions` and `session-syntax --layout-header` skip `G` entries unless `--include-inferred` is given. Classes need `--language cpp`. Packets from v1.9 and v2.0 still load.

## Limits
- Only what the compiler recorded. Stripped files, DWARF packages and zstd-compressed sections are not read.
- Relocatable `.o` files work for x86, x86-64 and AArch64; link other machines first.
- The checks cover sizes, offsets, base classes, unions and the presence of virtual functions. Bit-field positions, member types and calling conventions are not checked at compile time.
- Virtual bases have no fixed offset, so members reached only through them are not placed.
- DWARF 2 leaves some access levels unstated; they are reported as null.
- The export script follows Ghidra's public interfaces and was compiled and run here only against small stand-ins in `tests/fixtures/ghidra_stubs`.
