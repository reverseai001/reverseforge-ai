# v2.2: PDB files and C++ templates

Everything here reads files only. No program is started, and no symbol server is contacted.

## PDB files
A PDB holds the types and names of a Windows program built with MSVC or clang-cl. Use the one that came with the program you may analyze.
```sh
reverseforge pdb-info inputs/game.exe --authorized
reverseforge pdb-info inputs/game.exe --pdb inputs/game.pdb --authorized
reverseforge pdb-symbols inputs/game.exe --pdb inputs/game.pdb --contains player --kind function --authorized
reverseforge type-layout inputs/game.exe game::Player --pdb inputs/game.pdb --authorized > runs/player.json
reverseforge type-header inputs/game.exe game::Player --pdb inputs/game.pdb --out runs/player-draft --authorized
```
The first command shows the GUID and age of the PDB that the program needs. With `--pdb`, a PDB with another GUID or age is refused. A PDB can also be read alone, as the input; then nothing ties it to a program and the report says so.

`type-list`, `type-layout`, `type-header`, `template-list` and `template-draft` all take `--pdb`. `prepare --layout` accepts the resulting `type-layout` report.

| `pdb-info` status | Meaning |
| --- | --- |
| needs_pdb | The program names a PDB that was not given |
| no_pdb_recorded | The program names none |
| matched | Program and PDB have the same GUID and age |
| read | A PDB alone |

A PDB does not record everything that DWARF does. In drafted headers from a PDB:

- packing is inferred from offsets and written as `#pragma pack`;
- enums are written as `enum class`, because the file does not say which kind they were;
- `alignas` is not known, so gaps are filled with `rf_gap_*` members;
- `long double` looks like `double`.

## Templates
`type-header` now writes a template instance as an explicit specialization, such as `template <> struct Box<short, 5>`. Up to v2.1 it was raw bytes, and a template base was refused.

`template-draft` goes one step further and infers one template from its instances:
```sh
reverseforge template-list inputs/game --contains game:: --authorized
reverseforge template-draft inputs/game game::Box --out runs/box-draft --authorized
g++ -std=c++17 -fsyntax-only -fno-access-control -Wno-invalid-offsetof runs/box-draft/layout_check.cpp
```
It compares up to 24 instances and looks for types and numbers that follow the arguments: `T`, `N`, `N + 1`, `N * 2`. Instances with another shape become specializations.

| Status | Meaning |
| --- | --- |
| drafted | One template fits the instances in `covered` |
| no_common_shape, no_common_pattern | The instances do not share one; `reason` says why |
| too_few_instances | Two different instances are needed |

The result is always `inferred`. Many templates can produce the same instances. `open_questions` lists the places where more than one reading fits.

## Limits
- Only what the compiler recorded. A game that ships without a PDB or DWARF gives nothing here; use the Ghidra types.
- Function templates, member templates, template-template parameters and parameter packs are not reconstructed.
- `[[no_unique_address]]` is not recorded, so classes that use it, such as `std::unique_ptr` in libstdc++, can get the wrong size. `layout_check.cpp` then fails to compile.
- Some classes with virtual bases, such as the iostream ones, also fail the check.
- `/DEBUG:FASTLINK` PDBs, separate type servers (`/Zi` object files) and portable .NET PDBs are not read.
- Always compile `layout_check.cpp` for the same target. It covers sizes, offsets and bases, not bit-field positions or member types.
