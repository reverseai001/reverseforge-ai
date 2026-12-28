# v1.9 — Layout evidence, source comparison and tool versions

## Structure layouts in packets
```sh
reverseforge dwarf-layout inputs/demo ForgeStats --authorized > runs/layout.json
reverseforge prepare runs/ghidra-demo --layout runs/layout.json --authorized --out runs/packet
```
`--layout` is repeatable, up to 32. Each report must have exactly one complete match and the same SHA-256 as the analyzed binary. Entries get IDs `L0001`, `L0002`, and proposals cite them like function evidence. A packet without `--layout` keeps the v1.8 format.

## Checking a proposed structure
```sh
reverseforge layout-assertions runs/packet/packet.json --header types.h --out runs/check.c
reverseforge session-syntax runs/session claude --image gcc:14 --layout-header types.h --authorized
```
The first command writes C11 or C++17 static assertions for the size of each structure and the offset and size of each named member. The second adds that file to the existing isolated Docker syntax check, so a wrong layout fails to compile with the evidence ID in the message. Nothing is linked or run.

Limits: the structure and member names in the header must match the evidence. Bit-fields, anonymous members and unknown offsets are listed as skipped. Pointer width is asserted; machine and byte order are not, so use an image for the evidence ABI. Field types and signedness are not checked. `dwarf-layout` reads C-style structures only; for classes, base classes, unions and nested members see [type layouts](TYPE_LAYOUTS.md).

## Comparing proposals beyond text
`session-compare` keeps its existing fields and adds `pairs` for each file:

| Form | Meaning |
| --- | --- |
| identical_text | Same characters |
| identical_tokens | Only comments or spacing differ |
| consistent_renaming | Same tokens after a one-to-one renaming, which is listed |
| different_structure | Anything else |
| not_compared | Not C/C++, or raw string literals |

Top-level functions are also compared one by one, so a reviewer sees which ones differ. This describes form, not behavior: a renamed call can reach a different function, and different code can behave the same. Use `symbolic-compare`, reviewed test observations or the [isolated comparison](BEHAVIOR_COMPARISON.md) for behavior.

## Tool versions
Reports from readelf, objdump, javap, ILSpy, JADX, rabin2 and wasm-objdump include `tool_version`, the first line the installed tool reports. Ghidra's comes from its `application.properties`. The value is null when the tool does not report one.
