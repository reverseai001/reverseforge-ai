# Roadmap

Generated from `docs/roadmap.json` with `reverseforge roadmap --markdown`. Edit the JSON, not this page.

| Role | Work |
| --- | --- |
| claude | Implementation, technical research and local tests. Delivers a patch and pull-request.md. |
| gpt | Coordination, review, extra tests, GitHub integration and cloud validation. |

## reverse

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **desktop-files**: Desktop cases with input and output files | todo | 2 | - | 2.7 | desktop-pilot | The kit and the containers handle only arguments and standard streams today. |
| **desktop-independent**: Repeat the desktop pilot with an open-source program and a second author | todo | 2 | - | 2.7 | desktop-pilot | Another agent writes the new program from the brief only. |
| **knowledge-adapters**: Index ILSpy, JADX and javap reports and shared data | todo | 2 | - | 2.7 | knowledge-more-sources | Split from knowledge-more-sources. |
| **class-inference**: Infer C++ classes from RTTI and virtual tables without symbols | todo | 4 | - | later | dwarf-classes | Plan D4. |
| **library-functions**: Label known library functions, and keep ambiguous matches visible | todo | 4 | - | later | knowledge-index | Plan D2. Windows programs carry about 500 library functions, so this matters more than expected. |
| **version-diff**: Compare two versions of a program and reuse verified matches | todo | 4 | - | later | knowledge-index | Plans D3 and M4. |
| **model-research**: Evaluate decompilation models and semantic search on original functions | todo | 5 | - | later | knowledge-benchmark | Plan D4. Optional; may need a GPU. |
| **desktop-pilot**: Rebuild an original command-line tool from its specification and compare held-out cases | review | 2 | claude | 2.6 | knowledge-query, desktop-spec, behavior-oracle | Plan D3. Passed for Linux and Windows builds in Actions run 52223197653. One author wrote both programs. |
| **desktop-spec**: Functional specification for desktop programs, sharing the Android format | review | 2 | claude | 2.6 | mobile-spec | Plan D3. Shares the requirement rules of the Android format. |
| **format-routing**: Explain which existing adapter fits a file, and which tool is missing | review | 2 | claude | 2.6 | - | Plan D2. Headers and fixed markers only. Lists ASAR files; no JavaScript adapter. |
| **knowledge-more-sources**: Strings, callbacks and tables in the knowledge index | review | 2 | claude | 2.6 | knowledge-index | Main of stripped Linux programs is exported now. Other tools moved to knowledge-adapters. |
| **behavior-comparison**: Compare two proposals on the same bounded inputs in isolated containers | done | 1 | claude | 2.1 | source-form-comparison | Docker 29.4.2 gcc:14 original fixtures passed including six isolation probes. Use disposable VM for proposals. |
| **dwarf-classes**: DWARF classes, base classes, unions and nested members | done | 1 | claude | 2.1 | layout-evidence | Local original C++ compiler checks; cloud reader matched pyelftools for original ForgeStats. Templates, PDB and .dwo not covered. |
| **ghidra-types-live**: Run the type export in a real Ghidra and compare it with debug data | done | 1 | gpt | 2.1 | layout-ghidra-types | Ghidra 12.2 real export and pyelftools 0.32 comparison passed in cloud on original ForgeStats. |
| **knowledge-benchmark**: Measure size, recall and omissions of context packs against current packets | done | 1 | claude | 2.5 | knowledge-query | Merged in PR #28 and passed in Actions run 52219434379. Extended in v2.6 to a second program and to Windows builds. |
| **knowledge-index**: Local SQLite index per project and binary, filled from existing evidence | done | 1 | claude | 2.5 | - | Plan D1. One private SQLite file per project and binary, from Ghidra and Android runs. |
| **knowledge-query**: Search, neighborhood queries and context packs with a size budget | done | 1 | claude | 2.5 | knowledge-index | Merged in PR #28 after a review that led to checked cache reuse. |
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
| **bepinex-5-oracle**: Compare the BepInEx 5 rules with its real loader | todo | 4 | - | 2.8 | bepinex-review | Its chainloader needs Unity assemblies from an authorized project. |
| **engine-data**: Data adapters for single engines, one at a time | todo | 4 | - | later | game-profile | Plan M3. Each needs a verified version, license and round trip. Unsupported is a valid result. |
| **game-profile**: Game profile with versions, evidence, unknowns and a recommended way to mod | todo | 4 | - | 2.8 | - | Plan M1. Extends the engine inventory and mod planner. Original folder fixtures only. |
| **loader-oracles**: Compare Quilt and NeoForge results with the official loader APIs in the cloud | todo | 4 | gpt | 2.8 | loader-catalog | Same method as scripts/verify-fabric-ranges.py. |
| **loader-runtime**: Build, load, check and remove original mods in real loaders | todo | 4 | - | 2.8 | game-profile, mod-starters | Plan M3. Godot can run here. Unity and Unreal need an authorized project and engine. |
| **mod-conflicts**: Find conflicting fields inside structured mod files and preview a merge | todo | 4 | - | 2.8 | - | Plan M4. Extends the existing stack rehearsal, which compares whole files. |
| **modscout-providers**: Extend ModScout: Thunderstore metadata, paging, rate limits and version evidence | todo | 4 | - | 2.8 | - | Plan M2. The corrected Nexus search still needs a live retest with the owner's key. |
| **release-formats**: Thunderstore and FOMOD release drafts | todo | 4 | - | later | - | Plan M4. The common and Nexus ZIP stays the default. |
| **asset-delivery**: Private staging and modular delivery of large texture packs | todo | 5 | - | later | texture-dds, engine-data, transfer-local | Plans M5, G5 and C3. Uses the existing multipart ZIP and the shared transfer code. Never publishes by itself. |
| **frame-metrics**: Import and compare PresentMon captures | todo | 5 | - | 2.9 | - | Plan G2. Offline with synthetic files. A real capture needs Windows and a GPU. |
| **graphics-advice**: Graphics profile and recommendations with their missing requirements | todo | 5 | - | later | game-profile, frame-metrics | Plans G2 and G3. Drafts only; nothing is injected into a game. |
| **texture-classes**: Texture inventory with explicit classes and channel conventions | todo | 5 | - | 2.9 | - | Plan G1. Ambiguous files need a chosen profile or are skipped. |
| **texture-dds**: DDS files with embedded mipmaps, BC5 and BC7 through an optional adapter | todo | 5 | - | 2.9 | texture-quality | Plan G1. Checked with an independent reader. BC7 only for targets that support it. |
| **texture-jobs**: Resumable jobs with several stages and a cache keyed by every input | todo | 5 | - | 2.9 | texture-classes | Plan G1. Extends the current receipts, with limits for pixels, bytes and time. |
| **texture-quality**: Linear-light mipmaps, alpha coverage, normal vectors and tiled inference | todo | 5 | - | 2.9 | texture-classes | Plan G1. Runs on a CPU with original fixtures and a Lanczos reference. |
| **loader-catalog**: Fabric aliases and bundled JARs, plus Quilt, Forge, NeoForge and Thunderstore metadata | done | 1 | claude | 1.9 | - | Offline fixtures passed; official Quilt/NeoForge API comparisons and real runtime pending. |
| **bepinex-review**: Review BepInEx 5 plugin folders and write a plugin starter | done | 2 | claude | 2.2 | - | Cloud original .NET plugins/starter tests passed; real loaders and published plugins not tested. |
| **jarjar-metadata**: Read Forge and NeoForge jarjar bundles | done | 2 | claude | 2.0 | loader-catalog | Static original fixtures passed; loader/runtime comparison pending. |
| **mod-starters**: UE4SS Lua and SKSE64 starters checked by the existing readers | done | 2 | claude | 2.1 | skse-metadata, ue4ss-layout | Static scaffold checks passed; Claude reports a local SKSE linker test; cloud linker tests skipped. No runtime. |
| **skse-metadata**: Static SKSE plugin version data from PE exports | done | 2 | claude | 2.0 | - | Synthetic PE fixtures passed; real linker test skipped on cloud runner; actual SKSE runtime pending. |
| **bepinex-6**: Decide BepInEx 6 load rules and compare them with the real loader | done | 3 | claude | 2.3 | bepinex-review | Matched the real 6.0.0-be.794 chainloader on 400 random folders, without Unity. Merged in PR #26; the comparison was not rerun by the reviewer. |
| **ue4ss-folders**: Extra UE4SS Mods folders and controlling list | done | 3 | claude | 2.2 | ue4ss-layout | Static original fixture checks passed; duplicates remain undecided; no runtime. |
| **ue4ss-layout**: UE4SS mod folder and enablement checks | done | 3 | claude | 2.0 | - | Static fixtures passed; extra Mods folders and runtime not checked. |
| **graphics-sdk**: DLSS, Ray Reconstruction and Blackwell integration | blocked | 5 | - | later | - | Plan G4. Needs an authorized SDK, project and supported GPU to validate. |
| **texture-gpu**: Measure texture inference on a GPU against the CPU result | blocked | 5 | - | later | texture-quality | Plans G4, M5 and C2. Needs a supported local GPU, or a worker account and spending limit approved by the owner. The CPU path stays. |

## mobile

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **mobile-native**: Native library evidence through the existing Ghidra adapter | todo | 3 | - | 2.7 | mobile-pilot | Plan Mobile 2.5. Includes the ELF segment alignment check. |
| **mobile-robolectric**: Screen tests of generated apps with Robolectric | todo | 3 | - | 2.7 | mobile-pilot | Plan Mobile 2.6. A first try stopped because Maven Central refused the download (HTTP 429). |
| **mobile-ui-state**: Generated apps with several screens and saved data | todo | 3 | - | 2.7 | mobile-pilot | Plan Mobile 2.6. |
| **mobile-backend**: Independent backend from a documented data contract | todo | 4 | - | later | mobile-ui-state | Plan Mobile 2.6. |
| **mobile-flutter**: Flutter evidence for compatible Dart AOT versions | todo | 4 | - | later | mobile-pilot | Plan Mobile 2.5. |
| **mobile-hermes**: React Native evidence: Hermes bytecode and plain bundles | todo | 4 | - | later | mobile-pilot | Plan Mobile 2.5. |
| **mobile-splits**: Read AAB, APKS and XAPK packages as complete apps | todo | 4 | - | later | mobile-intake | Plan Mobile 2.5. |
| **mobile-unity**: Unity Android profile, Mono and IL2CPP | todo | 4 | - | later | mobile-pilot | Plan Mobile 2.5. |
| **mobile-query**: Read-only query service over the knowledge index, possibly MCP | todo | 5 | - | later | knowledge-query | Plans Mobile and D4 ask for the same service, so this is one task. |
| **mobile-build**: Generate, build and verify an original Kotlin app | done | 1 | claude | 2.4 | mobile-spec | Debug APK only. Tests run on a Java VM, not on a device. |
| **mobile-evidence**: Evidence runs from apkanalyzer or JADX for selected classes | done | 1 | claude | 2.4 | mobile-intake | - |
| **mobile-intake**: Static APK intake: contents, manifest, classes and framework clues | done | 1 | claude | 2.4 | - | 64 open-source APKs agree with aapt2, dexdump and apksigner. Split, AAB and XAPK files are recognized only. |
| **mobile-pilot**: Whole path on two original apps | done | 1 | claude | 2.4 | mobile-build | Passed locally and in GitHub Actions run 52217144755 with an empty cache and Java 17. No device or emulator. |
| **mobile-spec**: App specification tied to evidence, with testable examples | done | 1 | claude | 2.4 | mobile-evidence | - |
| **mobile-emulator**: Emulator tests in a disposable environment | blocked | 3 | - | later | mobile-robolectric | Plans Mobile 2.6 and C2. Needs a machine with hardware virtualization. Check first whether a free hosted runner offers it. |

## cloud

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **ci-profiles**: Manual checks of original fixtures on free runners, including Windows | todo | 3 | - | 2.7 | - | Plan C2. Extends the existing manual workflows. No private files, secrets or automatic triggers. |
| **context-export**: Export and import redacted context packs with receipts | todo | 3 | - | 2.7 | knowledge-query, artifact-manifest | Plan C3. Handed over by hand. No signed links or private content. |
| **transfer-s3**: Resumable multipart transfer to S3-compatible storage, tested with a fake server | todo | 3 | - | 2.8 | transfer-local | Plan C1. Saves the upload ID and part checksums, and cleans up abandoned uploads. No real provider. |
| **job-spec**: Job description for optional workers, with a dry run and limits for time, bytes and cost | todo | 4 | - | 2.9 | transfer-plan | Plan C2. The cost limit is zero unless the owner approves another. |
| **knowledge-snapshots**: Share the knowledge index as fixed snapshots, not as a live database | todo | 4 | - | later | knowledge-index, artifact-manifest | Plan C2. SQLite WAL works on one computer only. |
| **gpu-worker**: Optional GPU worker for textures: leases, cancel, resume and checked results | todo | 5 | - | 2.9 | job-spec, texture-jobs | Plan C2. Tested on a CPU with a local stand-in. Real GPU runs belong to texture-gpu. |
| **artifact-manifest**: Private artifact manifest per project: hashes, origin, retention and sensitivity | review | 2 | claude | 2.6 | - | Plan C1. A register by hash with origin, date and sensitivity. Never deletes. |
| **transfer-local**: Resumable, verified transfer to a private local folder | review | 2 | claude | 2.6 | transfer-plan | Plan C1. Resume checked with a killed process. Not tested with files of many gigabytes. |
| **transfer-plan**: Transfer plan with exact files, sizes, estimated cost and a zero-cost limit | review | 2 | claude | 2.6 | artifact-manifest | Plan C1. Private local folders only; remote addresses are refused. |
| **storage-live**: Try private storage with a real provider, Cloudflare R2 first | blocked | 4 | - | later | transfer-s3 | Plan C1. Needs an account, credentials and a spending limit chosen by the owner. Never set up automatically. |

## collaboration

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **cli-split**: Split cli.py into one registration per module | todo | 3 | - | 2.2 | - | Continued: v2.1 and v2.2 commands live in cli_types.py. The older ones still share cli.py. |
| **two-agent-flow**: Two-agent sessions by default, shared roadmap and short start prompts | done | 1 | claude | 1.9 | - | Two-agent default and roadmap tests passed. |
