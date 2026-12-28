# Roadmap

Generated from `docs/roadmap.json` with `reverseforge roadmap --markdown`. Edit the JSON, not this page.

| Role | Work |
| --- | --- |
| claude | Implementation, technical research and local tests. Delivers a patch and pull-request.md. |
| gpt | Coordination, review, extra tests, GitHub integration and cloud validation. |

## reverse

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **oracle-vm**: Run the oracle kit in a real Windows VM with an original program | todo | 2 | - | 2.3 | behavior-oracle | Needs a disposable VM with a snapshot and no network. |
| **behavior-oracle**: Import expected results from an authorized run of the original in a separate VM | review | 2 | claude | 2.2 | behavior-comparison | Kit, import and verdict checked with an original program and real Docker. No real VM run. Awaiting review. |
| **pdb-types**: Read class layouts from PDB files | review | 2 | claude | 2.2 | dwarf-classes | Matched llvm-pdbutil on original fixtures and three public MSVC PDBs. No game PDB tested. Awaiting review. |
| **template-types**: Write template instances in draft headers | review | 2 | claude | 2.2 | dwarf-classes | Local GCC, Clang and PDB checks on original fixtures. Packs and member templates not covered. Awaiting review. |
| **behavior-comparison**: Compare two proposals on the same bounded inputs in isolated containers | done | 1 | claude | 2.1 | source-form-comparison | Docker 29.4.2 gcc:14 original fixtures passed including six isolation probes. Use disposable VM for proposals. |
| **dwarf-classes**: DWARF classes, base classes, unions and nested members | done | 1 | claude | 2.1 | layout-evidence | Local original C++ compiler checks; cloud reader matched pyelftools for original ForgeStats. Templates, PDB and .dwo not covered. |
| **ghidra-types-live**: Run the type export in a real Ghidra and compare it with debug data | done | 1 | gpt | 2.1 | layout-ghidra-types | Ghidra 12.2 real export and pyelftools 0.32 comparison passed in cloud on original ForgeStats. |
| **layout-evidence**: Structure layouts in evidence packets and compile-time layout checks | done | 1 | claude | 1.9 | - | Real DWARF fixture checked in cloud: seven assertions; reordered header rejected. Docker pending. |
| **source-form-comparison**: Compare proposals by tokens, renaming and function | done | 1 | claude | 1.9 | - | Synthetic tests passed; form only, not behavior. |
| **layout-ghidra-types**: Export Ghidra data types as layout evidence for binaries without DWARF | done | 2 | claude | 2.1 | layout-evidence | Ghidra 12.2 real export on original ELF: inferred agreement with DWARF. Always inferred. |
| **tool-versions**: Record analysis tool versions in reports | done | 2 | claude | 1.9 | - | Reviewed and tested; live Ghidra pending. |

## mods

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **loader-oracles**: Compare Quilt and NeoForge results with the official loader APIs in the cloud | todo | 1 | gpt | 2.1 | loader-catalog | Same method as scripts/verify-fabric-ranges.py. |
| **bepinex-6**: Decide BepInEx 6 load rules and compare BepInEx 5 with the real loader | todo | 3 | - | 2.3 | bepinex-review | Version 6 plugins are only listed now. |
| **bepinex-review**: Review BepInEx 5 plugin folders and write a plugin starter | review | 2 | claude | 2.2 | - | Original plugins compiled with the .NET SDK. Loader, Unity and published plugins not tested. |
| **ue4ss-folders**: Extra UE4SS Mods folders and controlling list | review | 3 | claude | 2.2 | ue4ss-layout | Follows the UE4SS guide; duplicate mods stay undecided. No runtime. |
| **loader-catalog**: Fabric aliases and bundled JARs, plus Quilt, Forge, NeoForge and Thunderstore metadata | done | 1 | claude | 1.9 | - | Offline fixtures passed; official Quilt/NeoForge API comparisons and real runtime pending. |
| **jarjar-metadata**: Read Forge and NeoForge jarjar bundles | done | 2 | claude | 2.0 | loader-catalog | Static original fixtures passed; loader/runtime comparison pending. |
| **mod-starters**: UE4SS Lua and SKSE64 starters checked by the existing readers | done | 2 | claude | 2.1 | skse-metadata, ue4ss-layout | Static scaffold checks passed; Claude reports a local SKSE linker test; cloud linker tests skipped. No runtime. |
| **skse-metadata**: Static SKSE plugin version data from PE exports | done | 2 | claude | 2.0 | - | Synthetic PE fixtures passed; real linker test skipped on cloud runner; actual SKSE runtime pending. |
| **ue4ss-layout**: UE4SS mod folder and enablement checks | done | 3 | claude | 2.0 | - | Static fixtures passed; extra Mods folders and runtime not checked. |
| **graphics-sdk**: DLSS, Ray Reconstruction and Blackwell integration | blocked | 3 | - | later | - | Needs an authorized SDK, project and supported GPU to validate. |

## collaboration

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **cli-split**: Split cli.py into one registration per module | todo | 3 | - | 2.2 | - | Continued: v2.1 and v2.2 commands live in cli_types.py. The older ones still share cli.py. |
| **two-agent-flow**: Two-agent sessions by default, shared roadmap and short start prompts | done | 1 | claude | 1.9 | - | Two-agent default and roadmap tests passed. |
