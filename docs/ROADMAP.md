# Roadmap

Generated from `docs/roadmap.json` with `reverseforge roadmap --markdown`. Edit the JSON, not this page.

| Role | Work |
| --- | --- |
| claude | Implementation, technical research and local tests. Delivers a patch and pull-request.md. |
| gpt | Coordination, review, extra tests, GitHub integration and cloud validation. |

## reverse

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **ghidra-types-live**: Run the type export in a real Ghidra and compare it with debug data | todo | 1 | gpt | 2.1 | layout-ghidra-types | scripts/verify-types.py and the manual v21 workflow. |
| **behavior-oracle**: Import expected results from an authorized run of the original in a separate VM | todo | 2 | - | 2.2 | behavior-comparison | The engine itself must not run the analyzed program. |
| **pdb-types**: Read class layouts from PDB files | todo | 2 | - | 2.2 | dwarf-classes | Most Windows games ship without DWARF. |
| **template-types**: Write template instances in draft headers | todo | 2 | - | 2.2 | dwarf-classes | Now raw bytes, and a template base is refused. |
| **behavior-comparison**: Compare two proposals on the same bounded inputs in isolated containers | review | 1 | claude | 2.1 | source-form-comparison | Ran with real Docker on original fixtures and a locally built image. Use inside a disposable VM. |
| **dwarf-classes**: DWARF classes, base classes, unions and nested members | review | 1 | claude | 2.1 | layout-evidence | 220 generated checks passed on original C++ with GCC and Clang, DWARF 2 to 5. Template bases, PDB and .dwo files not covered. |
| **layout-ghidra-types**: Export Ghidra data types as layout evidence for binaries without DWARF | review | 2 | claude | 2.1 | layout-evidence | Always inferred. Export script run only against stand-ins; a real Ghidra run is pending. |
| **layout-evidence**: Structure layouts in evidence packets and compile-time layout checks | done | 1 | claude | 1.9 | - | Real DWARF fixture checked in cloud: seven assertions; reordered header rejected. Docker pending. |
| **source-form-comparison**: Compare proposals by tokens, renaming and function | done | 1 | claude | 1.9 | - | Synthetic tests passed; form only, not behavior. |
| **tool-versions**: Record analysis tool versions in reports | done | 2 | claude | 1.9 | - | Reviewed and tested; live Ghidra pending. |

## mods

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **loader-oracles**: Compare Quilt and NeoForge results with the official loader APIs in the cloud | todo | 1 | gpt | 2.1 | loader-catalog | Same method as scripts/verify-fabric-ranges.py. |
| **mod-starters**: UE4SS Lua and SKSE64 starters checked by the existing readers | review | 2 | claude | 2.1 | skse-metadata, ue4ss-layout | SKSE64 starter built with Clang and read back. Not loaded in a game. |
| **loader-catalog**: Fabric aliases and bundled JARs, plus Quilt, Forge, NeoForge and Thunderstore metadata | done | 1 | claude | 1.9 | - | Offline fixtures passed; official Quilt/NeoForge API comparisons and real runtime pending. |
| **jarjar-metadata**: Read Forge and NeoForge jarjar bundles | done | 2 | claude | 2.0 | loader-catalog | Static original fixtures passed; loader/runtime comparison pending. |
| **skse-metadata**: Static SKSE plugin version data from PE exports | done | 2 | claude | 2.0 | - | Synthetic PE fixtures passed; real linker test skipped on cloud runner; actual SKSE runtime pending. |
| **ue4ss-layout**: UE4SS mod folder and enablement checks | done | 3 | claude | 2.0 | - | Static fixtures passed; extra Mods folders and runtime not checked. |
| **graphics-sdk**: DLSS, Ray Reconstruction and Blackwell integration | blocked | 3 | - | later | - | Needs an authorized SDK, project and supported GPU to validate. |

## collaboration

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **cli-split**: Split cli.py into one registration per module | todo | 3 | - | 2.2 | - | Started: v2.1 commands live in cli_types.py. The older ones still share cli.py. |
| **two-agent-flow**: Two-agent sessions by default, shared roadmap and short start prompts | done | 1 | claude | 1.9 | - | Two-agent default and roadmap tests passed. |
