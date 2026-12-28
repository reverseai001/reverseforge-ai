# Roadmap

Generated from `docs/roadmap.json` with `reverseforge roadmap --markdown`. Edit the JSON, not this page.

| Role | Work |
| --- | --- |
| claude | Implementation, technical research and local tests. Delivers a patch and pull-request.md. |
| gpt | Coordination, review, extra tests, GitHub integration and cloud validation. |

## reverse

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **behavior-comparison**: Compare two proposals on the same bounded inputs in isolated containers | done | 1 | claude | 2.1 | source-form-comparison | Docker 29.4.2 gcc:14 original fixtures passed including six isolation probes. Use disposable VM for proposals. |
| **dwarf-classes**: DWARF classes, base classes, unions and nested members | done | 1 | claude | 2.1 | layout-evidence | Local original C++ compiler checks; cloud reader matched pyelftools for original ForgeStats. Templates, PDB and .dwo not covered. |
| **ghidra-types-live**: Run the type export in a real Ghidra and compare it with debug data | done | 1 | gpt | 2.1 | layout-ghidra-types | Ghidra 12.2 real export and pyelftools 0.32 comparison passed in cloud on original ForgeStats. |
| **layout-evidence**: Structure layouts in evidence packets and compile-time layout checks | done | 1 | claude | 1.9 | - | Real DWARF fixture checked in cloud: seven assertions; reordered header rejected. Docker pending. |
| **source-form-comparison**: Compare proposals by tokens, renaming and function | done | 1 | claude | 1.9 | - | Synthetic tests passed; form only, not behavior. |
| **behavior-oracle**: Import expected results from an authorized run of the original in a separate VM | done | 2 | claude | 2.2 | behavior-comparison | Cloud original kit import and real Docker comparison passed; actual isolated Windows VM still pending. |
| **layout-ghidra-types**: Export Ghidra data types as layout evidence for binaries without DWARF | done | 2 | claude | 2.1 | layout-evidence | Ghidra 12.2 real export on original ELF: inferred agreement with DWARF. Always inferred. |
| **pdb-types**: Read class layouts from PDB files | done | 2 | claude | 2.2 | dwarf-classes | Cloud original fixtures for x64, x86 and ARM64 passed; Claude reports public PDB oracle comparison. No game PDB tested. |
| **template-types**: Write template instances in draft headers | done | 2 | claude | 2.2 | dwarf-classes | Cloud Clang 21 regression fixed; original C++ and template tests pass. Parameter packs and member templates remain out of scope. |
| **tool-versions**: Record analysis tool versions in reports | done | 2 | claude | 1.9 | - | Reviewed and tested; live Ghidra pending. |
| **oracle-vm**: Run the oracle kit in a real Windows VM with an original program | blocked | 2 | - | 2.3 | behavior-oracle | Needs a disposable Windows VM with a snapshot and no network. None was available in v2.3 or v2.4. |

## mods

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **loader-oracles**: Compare Quilt and NeoForge results with the official loader APIs in the cloud | todo | 1 | gpt | 2.1 | loader-catalog | Same method as scripts/verify-fabric-ranges.py. |
| **bepinex-5-oracle**: Compare the BepInEx 5 rules with its real loader | todo | 4 | - | later | bepinex-review | Its chainloader needs Unity assemblies from an authorized project. |
| **bepinex-6**: Decide BepInEx 6 load rules and compare them with the real loader | review | 3 | claude | 2.3 | bepinex-review | Matched the real 6.0.0-be.794 chainloader on 400 random folders, without Unity. Awaiting review. |
| **loader-catalog**: Fabric aliases and bundled JARs, plus Quilt, Forge, NeoForge and Thunderstore metadata | done | 1 | claude | 1.9 | - | Offline fixtures passed; official Quilt/NeoForge API comparisons and real runtime pending. |
| **bepinex-review**: Review BepInEx 5 plugin folders and write a plugin starter | done | 2 | claude | 2.2 | - | Cloud original .NET plugins/starter tests passed; real loaders and published plugins not tested. |
| **jarjar-metadata**: Read Forge and NeoForge jarjar bundles | done | 2 | claude | 2.0 | loader-catalog | Static original fixtures passed; loader/runtime comparison pending. |
| **mod-starters**: UE4SS Lua and SKSE64 starters checked by the existing readers | done | 2 | claude | 2.1 | skse-metadata, ue4ss-layout | Static scaffold checks passed; Claude reports a local SKSE linker test; cloud linker tests skipped. No runtime. |
| **skse-metadata**: Static SKSE plugin version data from PE exports | done | 2 | claude | 2.0 | - | Synthetic PE fixtures passed; real linker test skipped on cloud runner; actual SKSE runtime pending. |
| **ue4ss-folders**: Extra UE4SS Mods folders and controlling list | done | 3 | claude | 2.2 | ue4ss-layout | Static original fixture checks passed; duplicates remain undecided; no runtime. |
| **ue4ss-layout**: UE4SS mod folder and enablement checks | done | 3 | claude | 2.0 | - | Static fixtures passed; extra Mods folders and runtime not checked. |
| **graphics-sdk**: DLSS, Ray Reconstruction and Blackwell integration | blocked | 3 | - | later | - | Needs an authorized SDK, project and supported GPU to validate. |

## mobile

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **mobile-native**: Native library evidence through the existing Ghidra adapter | todo | 2 | - | 2.5 | mobile-pilot | Includes the ELF segment alignment check. |
| **mobile-robolectric**: Screen tests of generated apps with Robolectric | todo | 2 | - | 2.6 | mobile-pilot | - |
| **mobile-ui-state**: Generated apps with several screens and saved data | todo | 2 | - | 2.6 | mobile-pilot | - |
| **mobile-backend**: Independent backend from a documented data contract | todo | 3 | - | 2.6 | mobile-ui-state | - |
| **mobile-flutter**: Flutter evidence for compatible Dart AOT versions | todo | 3 | - | 2.5 | mobile-pilot | - |
| **mobile-hermes**: React Native evidence: Hermes bytecode and plain bundles | todo | 3 | - | 2.5 | mobile-pilot | - |
| **mobile-splits**: Read AAB, APKS and XAPK packages as complete apps | todo | 3 | - | 2.5 | mobile-intake | - |
| **mobile-unity**: Unity Android profile, Mono and IL2CPP | todo | 3 | - | 2.5 | mobile-pilot | - |
| **mobile-query**: Read-only evidence queries, possibly over MCP | todo | 4 | - | later | mobile-native | - |
| **mobile-build**: Generate, build and verify an original Kotlin app | review | 1 | claude | 2.4 | mobile-spec | Debug APK only. Tests run on a Java VM, not on a device. |
| **mobile-evidence**: Evidence runs from apkanalyzer or JADX for selected classes | review | 1 | claude | 2.4 | mobile-intake | - |
| **mobile-intake**: Static APK intake: contents, manifest, classes and framework clues | review | 1 | claude | 2.4 | - | 64 open-source APKs agree with aapt2, dexdump and apksigner. Split, AAB and XAPK files are recognized only. |
| **mobile-pilot**: Whole path on two original apps | review | 1 | claude | 2.4 | mobile-build | Passed locally. The manual GitHub Actions run can start once the workflow is on main. |
| **mobile-spec**: App specification tied to evidence, with testable examples | review | 1 | claude | 2.4 | mobile-evidence | - |
| **mobile-emulator**: Emulator tests in a disposable environment | blocked | 2 | - | 2.6 | mobile-robolectric | Needs a machine with hardware virtualization. |

## collaboration

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **cli-split**: Split cli.py into one registration per module | todo | 3 | - | 2.2 | - | Continued: v2.1 and v2.2 commands live in cli_types.py. The older ones still share cli.py. |
| **two-agent-flow**: Two-agent sessions by default, shared roadmap and short start prompts | done | 1 | claude | 1.9 | - | Two-agent default and roadmap tests passed. |
