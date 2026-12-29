# Roadmap

Generated from `docs/roadmap.json` with `reverseforge roadmap --markdown`. Edit the JSON, not this page.

| Role | Work |
| --- | --- |
| claude | Implementation, technical research and local tests. Delivers a patch and pull-request.md. |
| gpt | Coordination, review, extra tests, GitHub integration and cloud validation. |

## reverse

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **desktop-independent**: Repeat the desktop pilot with an open-source program and a second author | todo | 1 | - | 2.7 | desktop-pilot | Another agent writes the new program from the brief only. First item of issue #29: it gives the baseline for later comparisons. |
| **benchmark-suite**: Repeatable benchmark on original and open-source programs | todo | 2 | - | 2.7 | desktop-independent | Issue #29, after the method of DecompileBench: compilation, behavior on held-out cases, recall, size, time and memory. |
| **desktop-files**: Desktop cases with input and output files | todo | 2 | - | 2.7 | desktop-pilot | The kit and the containers handle only arguments and standard streams today. |
| **ghidra-bridge**: Compare Ghidra Bridge as an optional evidence source with the current export | todo | 2 | - | 2.8 | knowledge-adapters | Issue #29. Pinned version, read-only, small pilot before any adoption. |
| **knowledge-adapters**: Index ILSpy, JADX and javap reports and shared data | todo | 2 | - | 2.7 | knowledge-more-sources | Split from knowledge-more-sources. |
| **library-functions**: Label known library functions, and keep ambiguous matches visible | todo | 3 | - | later | knowledge-index | Plan D2 and issue #29. Evaluate Ghidra BSim with its H2 database, one process at a time. Measure wrong labels. Windows programs carry about 500 library functions. |
| **version-diff**: Compare two versions of a program and reuse verified matches | todo | 3 | - | later | knowledge-index | Plans D3 and M4, issue #29. Evaluate BinDiff with BinExport. A high score is a hint, not proof; nothing is carried over by score alone. |
| **class-inference**: Infer C++ classes from RTTI and virtual tables without symbols | todo | 4 | - | later | dwarf-classes | Plan D4. |
| **reagent-pilot**: Try ReAgent against the current sessions on original programs | todo | 4 | - | later | benchmark-suite | Issue #29. Its overlay is not a sandbox. No paid provider. |
| **angr-cases**: Generate harmless test cases for original functions with angr | todo | 5 | - | later | benchmark-suite | Issue #29. Limits for states, time and memory. |
| **model-research**: Evaluate decompilation models and semantic search on original functions | todo | 5 | - | later | knowledge-benchmark | Plan D4 and issue #29, for example LLM4Decompile. Optional; may need a GPU. |
| **behavior-comparison**: Compare two proposals on the same bounded inputs in isolated containers | done | 1 | claude | 2.1 | source-form-comparison | Docker 29.4.2 gcc:14 original fixtures passed including six isolation probes. Use disposable VM for proposals. |
| **dwarf-classes**: DWARF classes, base classes, unions and nested members | done | 1 | claude | 2.1 | layout-evidence | Local original C++ compiler checks; cloud reader matched pyelftools for original ForgeStats. Templates, PDB and .dwo not covered. |
| **ghidra-types-live**: Run the type export in a real Ghidra and compare it with debug data | done | 1 | gpt | 2.1 | layout-ghidra-types | Ghidra 12.2 real export and pyelftools 0.32 comparison passed in cloud on original ForgeStats. |
| **knowledge-benchmark**: Measure size, recall and omissions of context packs against current packets | done | 1 | claude | 2.5 | knowledge-query | Merged in PR #28 and passed in Actions run 52219434379. Extended in v2.6 to a second program and to Windows builds. |
| **knowledge-index**: Local SQLite index per project and binary, filled from existing evidence | done | 1 | claude | 2.5 | - | Plan D1. One private SQLite file per project and binary, from Ghidra and Android runs. |
| **knowledge-query**: Search, neighborhood queries and context packs with a size budget | done | 1 | claude | 2.5 | knowledge-index | Merged in PR #28 after a review that led to checked cache reuse. |
| **layout-evidence**: Structure layouts in evidence packets and compile-time layout checks | done | 1 | claude | 1.9 | - | Real DWARF fixture checked in cloud: seven assertions; reordered header rejected. Docker pending. |
| **source-form-comparison**: Compare proposals by tokens, renaming and function | done | 1 | claude | 1.9 | - | Synthetic tests passed; form only, not behavior. |
| **behavior-oracle**: Import expected results from an authorized run of the original in a separate VM | done | 2 | claude | 2.2 | behavior-comparison | Cloud original kit import and real Docker comparison passed; actual isolated Windows VM still pending. |
| **desktop-pilot**: Rebuild an original command-line tool from its specification and compare held-out cases | done | 2 | claude | 2.6 | knowledge-query, desktop-spec, behavior-oracle | Plan D3. Passed for Linux and Windows builds in Actions run 52223197653. One author wrote both programs. |
| **desktop-spec**: Functional specification for desktop programs, sharing the Android format | done | 2 | claude | 2.6 | mobile-spec | Plan D3. Shares the requirement rules of the Android format. |
| **format-routing**: Explain which existing adapter fits a file, and which tool is missing | done | 2 | claude | 2.6 | - | Plan D2. Headers and fixed markers only. Lists ASAR files; no JavaScript adapter. |
| **knowledge-more-sources**: Strings, callbacks and tables in the knowledge index | done | 2 | claude | 2.6 | knowledge-index | Main of stripped Linux programs is exported now. Other tools moved to knowledge-adapters. |
| **layout-ghidra-types**: Export Ghidra data types as layout evidence for binaries without DWARF | done | 2 | claude | 2.1 | layout-evidence | Ghidra 12.2 real export on original ELF: inferred agreement with DWARF. Always inferred. |
| **pdb-types**: Read class layouts from PDB files | done | 2 | claude | 2.2 | dwarf-classes | Cloud original fixtures for x64, x86 and ARM64 passed; Claude reports public PDB oracle comparison. No game PDB tested. |
| **template-types**: Write template instances in draft headers | done | 2 | claude | 2.2 | dwarf-classes | Cloud Clang 21 regression fixed; original C++ and template tests pass. Parameter packs and member templates remain out of scope. |
| **tool-versions**: Record analysis tool versions in reports | done | 2 | claude | 1.9 | - | Reviewed and tested; live Ghidra pending. |
| **oracle-vm**: Run the oracle kit in a real Windows VM with an original program | blocked | 2 | - | 2.3 | behavior-oracle | Needs a disposable Windows VM with a snapshot and no network. None was available in v2.3 or v2.4. |

## mods

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **asset-reference-map**: Game asset inventory and evidence-based model-material-texture mapping | todo | 2 | - | 2.9 | game-profile, engine-data | Start one authorized/open format at a time; track IDs, shared textures, material slots and hashes. Explicit confirmed/probable/unknown classes; uncertain items require review. |
| **texture-model-benchmark**: Compare upscale models and settings on representative texture samples | todo | 2 | - | 2.9 | texture-classes, texture-quality | Pinned model provenance, channel-aware profiles, Lanczos baseline, color/alpha/seams, VRAM/time and visual review. No universal best model claim. |
| **texture-game-validation**: Validate selected texture mods and performance in an authorized game | todo | 3 | - | 3.0 | asset-reference-map, texture-dds, frame-metrics | Check references, formats, selected characters, shared assets, installation/removal and performance. Report untested areas; live game and GPU may need owner. |
| **texture-request**: From a wish in plain words to a checked texture plan | todo | 3 | - | later | asset-reference-map, texture-model-benchmark | Example: only the characters, twice the size, same look. Confirmed, probable and unknown files; samples first, large batches after approval. Classification is never presented as certain. |
| **bepinex-5-oracle**: Compare the BepInEx 5 rules with its real loader | todo | 4 | - | 2.8 | bepinex-review | Its chainloader needs Unity assemblies from an authorized project. |
| **capture-import**: Read RenderDoc captures of original or authorized scenes | todo | 4 | - | later | frame-metrics | Plan G2. Import only. |
| **engine-data**: Data adapters for single engines, one at a time | todo | 4 | - | later | game-profile | Plan M3. Each needs a verified version, license and round trip. Unsupported is a valid result. |
| **game-profile**: Game profile with versions, evidence, unknowns and a recommended way to mod | todo | 4 | - | 2.8 | - | Plan M1. Extends the engine inventory and mod planner. Original folder fixtures only. |
| **loader-oracles**: Compare Quilt and NeoForge results with the official loader APIs in the cloud | todo | 4 | gpt | 2.8 | loader-catalog | Same method as scripts/verify-fabric-ranges.py. |
| **loader-runtime**: Build, load, check and remove original mods in real loaders | todo | 4 | - | 2.8 | game-profile, mod-starters | Plan M3. Godot can run here. Unity and Unreal need an authorized project and engine. |
| **mod-conflicts**: Find conflicting fields inside structured mod files and preview a merge | todo | 4 | - | 2.8 | - | Plan M4. Extends the existing stack rehearsal, which compares whole files. |
| **release-formats**: Thunderstore and FOMOD release drafts | todo | 4 | - | later | - | Plan M4. The common and Nexus ZIP stays the default. |
| **texture-adapters**: Optional chaiNNer and ComfyUI adapters with fixed workflows | todo | 4 | - | later | texture-jobs | Step F. Pinned versions; no workflow from untrusted sources. |
| **asset-delivery**: Private staging and modular delivery of large texture packs | todo | 5 | - | later | texture-dds, engine-data, transfer-local | Plans M5, G5 and C3. Uses the existing multipart ZIP and the shared transfer code. Never publishes by itself. |
| **graphics-advice**: Graphics profile and recommendations with their missing requirements | todo | 5 | - | later | game-profile, frame-metrics | Plans G2 and G3. Drafts only; nothing is injected into a game. |
| **modscout-providers**: Extend ModScout: Thunderstore metadata, paging, rate limits and version evidence | review | 4 | claude | 2.8 | - | Plan M2. Thunderstore, pages, rate limits and mod-versions. The corrected Nexus search still needs a live retest with the owner's key. |
| **frame-metrics**: Import and compare PresentMon captures | review | 5 | claude | 2.9 | - | Plan G2. PresentMon 1.x, 2.x and current columns. Synthetic files only. A real capture needs Windows and a GPU. |
| **loader-catalog**: Fabric aliases and bundled JARs, plus Quilt, Forge, NeoForge and Thunderstore metadata | done | 1 | claude | 1.9 | - | Offline fixtures passed; official Quilt/NeoForge API comparisons and real runtime pending. |
| **bepinex-review**: Review BepInEx 5 plugin folders and write a plugin starter | done | 2 | claude | 2.2 | - | Cloud original .NET plugins/starter tests passed; real loaders and published plugins not tested. |
| **jarjar-metadata**: Read Forge and NeoForge jarjar bundles | done | 2 | claude | 2.0 | loader-catalog | Static original fixtures passed; loader/runtime comparison pending. |
| **mod-starters**: UE4SS Lua and SKSE64 starters checked by the existing readers | done | 2 | claude | 2.1 | skse-metadata, ue4ss-layout | Static scaffold checks passed; Claude reports a local SKSE linker test; cloud linker tests skipped. No runtime. |
| **skse-metadata**: Static SKSE plugin version data from PE exports | done | 2 | claude | 2.0 | - | Synthetic PE fixtures passed; real linker test skipped on cloud runner; actual SKSE runtime pending. |
| **bepinex-6**: Decide BepInEx 6 load rules and compare them with the real loader | done | 3 | claude | 2.3 | bepinex-review | Matched the real 6.0.0-be.794 chainloader on 400 random folders, without Unity. Merged in PR #26; the comparison was not rerun by the reviewer. |
| **texture-tiles**: Tiles and batches sized by free GPU memory, with recovery after out-of-memory errors | done | 3 | claude | 2.9 | job-queue | Step F. Tested with a simulated memory limit and with the real models on a CPU. |
| **ue4ss-folders**: Extra UE4SS Mods folders and controlling list | done | 3 | claude | 2.2 | ue4ss-layout | Static original fixture checks passed; duplicates remain undecided; no runtime. |
| **ue4ss-layout**: UE4SS mod folder and enablement checks | done | 3 | claude | 2.0 | - | Static fixtures passed; extra Mods folders and runtime not checked. |
| **texture-classes**: Texture inventory with explicit classes and channel conventions | done | 5 | claude | 2.9 | - | Plan G1. texture-classify and the class parameter of texture-upscale. A class is suggested only if name and pixels agree. |
| **texture-dds**: DDS files with embedded mipmaps, BC5 and BC7 through an optional adapter | done | 5 | claude | 2.9 | texture-quality | Plan G1. BC1, BC3, BC4, BC5, BC7. etcpak, or pinned texconv on Windows. No game tested. |
| **texture-gpu**: Measure texture inference on a GPU against the CPU result | done | 5 | claude | 2.9 | texture-tiles | Real on the owner's RTX 5070 (2026-12-28): UPSCALE_OK (gpu) with x2plus and x4plus, fp16, recovery after memory errors and a whole job. Computed test pictures only; textures of real projects belong to texture-game-validation. A GPU in the cloud is gpu-remote. |
| **texture-jobs**: Resumable jobs with several stages and a cache keyed by every input | done | 5 | claude | 2.9 | texture-classes | Plan G1. Enlarge, mipmaps and DDS in one job that continues inside an image. The job ID covers files, parameters, limits and engine, so the same work is not done twice. |
| **texture-quality**: Linear-light mipmaps, alpha coverage, normal vectors and tiled inference | done | 5 | claude | 2.9 | texture-classes | Plan G1. Alpha coverage, vectors, light-correct mipmaps, tiles and a Lanczos reference. |
| **graphics-sdk**: DLSS, Ray Reconstruction and Blackwell integration | blocked | 5 | - | later | - | Plan G4. Needs an authorized SDK, project and supported GPU to validate. |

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
| **storage-workspace**: Dedicated local project folders and configurable disk reservations | todo | 2 | - | 2.9 | storage-policy | Choose disk, project root, cache and scratch budget; check free space before work. Pause when full instead of deleting. Persist only local paths. |
| **ci-profiles**: Manual checks of original fixtures on free runners, including Windows | todo | 3 | - | 2.7 | - | Plan C2. Extends the existing manual workflows. No private files, secrets or automatic triggers. |
| **context-export**: Export and import redacted context packs with receipts | todo | 3 | - | 2.7 | knowledge-query, artifact-manifest | Plan C3. Handed over by hand. No signed links or private content. |
| **gcp-exit**: Leave Google Cloud before day 90, with exported data and settings | todo | 3 | - | 2.8 | queue-shared | Dates and steps in docs/HYBRID_PLAN.md. |
| **transfer-s3**: Resumable multipart transfer to S3-compatible storage, tested with a fake server | todo | 3 | - | 2.8 | transfer-local | Plan C1. Saves the upload ID and part checksums, and cleans up abandoned uploads. No real provider. |
| **knowledge-snapshots**: Share the knowledge index as fixed snapshots, not as a live database | todo | 4 | - | later | knowledge-index, artifact-manifest | Plan C2. SQLite WAL works on one computer only. |
| **storage-policy**: Independent per-project storage policy, local-first by default | review | 1 | claude | 2.9 | storage-contract | local-only by default, manual and sync-keep-local; older settings start local. Each upload shows its exact list first. See docs/STORAGE.md. Drive is simulated only. |
| **storage-retention**: Protect local and Google Drive files; preview and approve cleanup | review | 1 | claude | 2.9 | storage-policy | No automatic removal here or in Drive. Previews with a one-time approval, pins and dates. A full disk budget pauses work. Drive is simulated only. |
| **cloud-provision**: Create and remove a temporary cloud worker from the engine, after approval of the exact list | review | 2 | claude | 3.2 | worker-setup, queue-shared | 3.2.0. A code stands for exactly one list, fixed end time, removal with a check that nothing is left. Uses the installed gcloud. Tested with a stand-in only; the real run is gcp-pilot. |
| **cloud-watch**: See machines, use, estimated cost and jobs of cloud workers, also while the own computer is off | review | 2 | claude | 3.2 | cloud-provision, storage-policy | 3.2.0. Idle machines delete themselves. Andamento.txt in the owner's Drive shows progress on a phone. Estimates are not a bill, and a budget alert is not a limit. Simulated only. |
| **drive-cache**: Local cache with a size limit, and cleanup of job files after a checked upload | review | 2 | claude | 2.8 | drive-provider | Never removes inputs/. Automatic cleanup was taken out in 3.0.5; see storage-retention. |
| **queue-shared**: Queue that cloud and local workers share, with outgoing connections only | review | 2 | claude | 2.8 | job-queue, drive-provider | Step E. Queue in Drive instead of Firestore: no new service, and it survives the end of the trial. Simulated only. |
| **work-modes**: CLOUD, LOCAL and HYBRID as a setting of each project, with saved results and a cache limit | review | 2 | claude | 2.8 | queue-shared, drive-cache | project-mode, job-start, work-here, results-save, results-restore. Drive simulated only. Automatic save and cleanup were corrected in 3.0.5 by storage-policy. |
| **worker-setup**: Worker setup for Windows and for a cloud environment | review | 2 | claude | 2.8 | job-queue, drive-provider | Step D. scripts/setup-worker.py for Windows and Linux, and a container. No service. See docs/WORKERS.md. |
| **drive-rebuild**: Rebuild a project on another computer from the Drive manifest | review | 3 | claude | 2.8 | drive-provider | project-rebuild and worker-run --shared. Without the task history. Simulated only. |
| **capabilities**: Find system, tools and GPU, with a real calculation as GPU check | done | 1 | claude | 2.7 | - | Step A. GPU verdicts tested with recorded answers only. |
| **credentials**: Credentials in the store of the operating system or cloud environment | done | 1 | claude | 2.8 | - | Step C. Never in a project, job, log or Git. No plain text fallback. |
| **drive-provider**: Google Drive provider with resumable, checked uploads | done | 1 | claude | 2.8 | storage-contract, credentials | Step B. Implemented and tested against a local stand-in only; real use is drive-live. |
| **job-queue**: Private queue and worker with leases, checkpoints, cancel, retry, logs and routing | done | 1 | claude | 2.7 | job-spec | Step A. Same worker for cloud and local. One computer per queue so far. |
| **job-spec**: Job description for optional workers, with a dry run and limits for time, bytes and cost | done | 1 | claude | 2.7 | transfer-plan | Brought forward. Known job types only, dry run, limits for time, bytes and attempts, cost always zero. See docs/JOBS.md. |
| **storage-contract**: One contract and one set of checks for all storage providers | done | 1 | claude | 2.7 | transfer-local | Step A. The folder store was moved behind it without a change in behavior. |
| **windows-core**: Private projects, artifacts and knowledge index on Windows | done | 1 | claude | 2.7 | - | The ledger could not start on Windows before. Whole test suite passes on a hosted Windows computer. |
| **artifact-manifest**: Private artifact manifest per project: hashes, origin, retention and sensitivity | done | 2 | claude | 2.6 | - | Plan C1. A register by hash with origin, date and sensitivity. Never deletes. |
| **transfer-local**: Resumable, verified transfer to a private local folder | done | 2 | claude | 2.6 | transfer-plan | Plan C1. Resume checked with a killed process. Not tested with files of many gigabytes. |
| **transfer-plan**: Transfer plan with exact files, sizes, estimated cost and a zero-cost limit | done | 2 | claude | 2.6 | artifact-manifest | Plan C1. Private local folders only; remote addresses are refused. |
| **link-checks**: Refuse Windows junctions in commands that read single files or mod folders | done | 3 | claude | 2.8 | windows-core | Private project folders already refuse them. Found in the review of PR #31. Now every command uses the same check. |
| **gpu-worker**: Optional GPU worker for textures: leases, cancel, resume and checked results | done | 5 | claude | 2.9 | job-spec, texture-jobs | Plan C2. The texture-upscale job can need a GPU with enough memory. Real GPU runs belong to texture-gpu. |
| **drive-live**: First real upload and download with the owner's Google Drive | blocked | 2 | - | 2.8 | drive-provider | PENDING: the owner configured the Drive API, desktop client, drive.file and test user, and tests it now. The storage policy of 3.0.5 is in main. Steps in docs/TESTES_REAIS.md. |
| **gcp-pilot**: Linux worker in the Google Cloud trial | blocked | 3 | - | 2.8 | worker-setup, queue-shared, cloud-provision | Needs approval of the exact list of cloud-plan, see docs/CLOUD.md, and a Drive connection that works. The trial has no GPUs and no Windows Server. No upgrade of the account. |
| **gpu-remote**: Texture jobs on a GPU in the cloud | blocked | 5 | - | later | gpu-worker, gcp-pilot | The Google Cloud trial has no GPUs. Needs another account state or provider and a spending limit chosen by the owner. The RTX 5070 does this work today. |
| **storage-live**: Try private storage with a real provider, Cloudflare R2 first | blocked | 5 | - | later | transfer-s3 | Plan C1, now an alternative to Google Drive. Needs an account, credentials and a spending limit chosen by the owner. Never set up automatically. |

## studio

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **studio-agent-setup**: Assistant to install and sign in to Claude Code and Codex | todo | 1 | - | 3.8 | agent-account-profiles | Asked by the owner. Finds existing programs, shows the official way and size before anything is installed, official sign-in only. |
| **studio-drive-setup**: Assistant to connect Google Drive | todo | 1 | - | 3.8 | drive-provider | Asked by the owner. The same steps as drive-connect, with the client file chosen in a window. Uploads stay approved one by one. |
| **studio-releases**: Builds & releases as a complete page | todo | 1 | - | 3.7 | studio-result-files | Asked by the owner. Files with thumbnails, packing and checking packages in the window, parameters in Portuguese, asked for and really used told apart. Nothing is published. |
| **agent-general-chat**: Chat with the agents without a project | todo | 2 | - | 3.9 | agent-chat-ui | Asked by the owner. A private folder of its own, no access to projects, same permissions and limits. |
| **studio-cli-parity**: Bring the operations that still name a command into the window, step by step | todo | 2 | - | 3.9 | studio-workflows | Asked by the owner. Pages: Android, Mods & jogos, Gráficos & GPU, Builds & releases, Armazenamento. |
| **studio-installer**: Windows installer and portable first-run setup | todo | 2 | - | 3.0 | studio-prototype, tool-manager | User chooses path, disk, tools and login; signed releases where feasible. No admin or global environment changes unless explicitly approved; no automatic paid installs. |
| **studio-intake**: Project file and folder intake with drag-and-drop and Drive selection | todo | 2 | - | 3.0 | studio-core, storage-policy | Inspect read-only original directories; import selected files, not whole games automatically. Display project scope, privacy and upload consent. |
| **studio-scale**: Size of the interface and better use of large monitors | todo | 2 | - | 3.9 | studio-core | Asked by the owner. A setting; the standard size keeps the approved look and its reference pictures. |
| **studio-storage**: Storage selector, file browser, transfer queue, retention controls | todo | 2 | - | 3.0 | studio-core, storage-retention, storage-workspace | Browse local/Drive, explicit file selection and resumable uploads; show verified status, bytes and conflicts. Manual cleanup previews; no background destructive sync. |
| **texture-sample-review**: Texture lab preview, synchronized zoom and batch approval | todo | 3 | - | 3.0 | studio-core, texture-model-benchmark | Show source and candidate outputs, alpha/normal previews and selection. Shared settings and receipts; queue only approved scope. No fake inference. |
| **studio-agent-voice**: Optional voice dictation and accessible conversation controls | todo | 4 | - | 3.1 | agent-chat-ui | Use OS dictation or an approved free integration; visible mic and consent. No background recording or paid fallback. |
| **agent-project-data**: Agents can read the state of a project: files, jobs, results, logs, workers | in_progress | 1 | claude | 3.6 | mcp-queries | Found by the owner with the real Claude Code 2.1.358: the chat works, but only the index of analyzed programs could be asked. Own permission, only this project, short answers. |
| **tool-manager**: On-demand dependency and model manager with versioned portable environments | in_progress | 2 | claude | 3.0 | tool-versions, capabilities, tool-needs | Detect existing tools; show download/install source, hashes, disk cost and compatibility before approval. Optional CUDA Toolkit, Python, Ghidra, Android SDK, chaiNNer, ComfyUI and texture tools. First parts: tool-needs, python-environments. Android SDK, Gradle: official pages. |
| **studio-workflows**: Analysis, Android, mods, textures with comparison view, builds and releases in the Studio | in_progress | 4 | claude | later | studio-control | Texture lab with comparison, static inspection, APK identity and one frame report work. Mods, builds, releases and frame comparison show their commands. Still wanted from the plan: asset provenance, workflow editing, quality validation and output delivery. |
| **python-environments**: Find, check and use Python environments that are already on the computer | review | 1 | claude | 3.4 | tool-needs | Asked by the owner after the real test of 3.1.2: PyTorch was there, and the Studio offered 7 GB again. The engine keeps its own Python; jobs run in the chosen one. Real test on the owner's computer is open. |
| **studio-comparison-divider**: The divider of the texture comparison works at every zoom | review | 1 | claude | 3.4 | studio-workflows | Found by the owner on Windows. Selected text turned the drag into a drag of the browser, and only the round handle could be taken. |
| **studio-device-choice**: Choose CPU or GPU for textures, with reasons and the device that really worked | review | 1 | claude | 3.5 | python-environments | Asked by the owner. Automatic, CPU, GPU. No silent change to the CPU. Results and logs name the device. 3.5.0. Real GPU with this version is open. |
| **studio-file-removal**: Remove imported files from a project in the Studio | review | 1 | claude | 3.5 | storage-policy | Asked by the owner. One or several, by trash icon and right click, on every page with imported files, after a confirmation. Only the copy inside the project; never the file it came from, never Google Drive. 3.5.0. Single files of a result stay; whole results can be removed. |
| **studio-result-files**: Open, find, copy out and remove results in the Studio | review | 1 | claude | 3.5 | studio-workflows | Asked by the owner. Real paths from the records, no fixed ones. Nothing in the target folder is replaced. |
| **agent-chat-ui**: Integrated agent chat, streaming, model/effort selectors and session control | review | 2 | claude | 3.0 | studio-core, agent-provider-spike, agent-account-profiles | Own UX, project-scoped attachments, resume/stop, tool events and approvals; available model list from provider only. No external CMD requirement; no automatic paid calls. |
| **studio-agent-usage**: Account and usage dashboard with per-account reset countdown and alerts | review | 2 | claude | 3.0 | agent-chat-ui, agent-quota-monitor | Separate 5-hour/weekly windows where exposed; official source, timestamp, stale/unavailable states, profile selection and settings links. No inferred exact percentage. |
| **tool-needs**: Say what a task really needs before anything is installed | review | 2 | claude | 3.4 | tool-versions, capabilities | 3.4.0. Per task: needed and optional parts, what is there, sizes, lighter choices, and installing only the rest after approval of the exact list. First part of tool-manager. |
| **studio-control**: Mode, workers, credentials, tools and Google Drive in the Studio | review | 4 | claude | 3.0 | studio-core, drive-cache, worker-setup | Mode, workers, credential state, tools, setup and Drive state. Signing in to Drive and saving keys stay in the command line for now. Still wanted from the plan: tool-manager and studio-storage; no automatic Drive or project deletion. |
| **studio-visual-guard**: Visual regression tests that keep the approved look of the Studio | done | 1 | claude | 3.0 | studio-core | Permanent owner requirement. Exact style values, order of the navigation and pictures of 12 pages. A new baseline needs the owner's agreement. |
| **studio-core**: Studio with projects, queue, logs and capabilities over the same engine | done | 3 | claude | 3.0 | studio-prototype | Every method of the engine has a command; a test checks it. |
| **studio-prototype**: Small prototypes to choose the interface technology of ReverseForge Studio | done | 3 | claude | 3.0 | job-queue | Step G. Measured on Linux: Tauri 3.6 MB with the web view of the system, PySide6 with its own browser 668 MB. Tauri chosen, see docs/STUDIO.md. Still wanted from the plan: agent workspace and storage screens. |

## collaboration

| Task | Status | Priority | Owner | Target | Depends on | Note |
| --- | --- | --- | --- | --- | --- | --- |
| **cli-split**: Split cli.py into one registration per module | todo | 3 | - | 2.2 | - | Continued: v2.1 and v2.2 commands live in cli_types.py. The older ones still share cli.py. |
| **agent-autonomy**: Bounded conversational, assisted, autonomous and collaboration modes | in_progress | 2 | claude | 3.0 | agent-chat-ui, mcp-jobs, agent-quota-monitor | Plan/implement/review loops with time/round limits, durable handoff, explicit project permissions and stop controls. At quota pause; never automatically switch accounts. |
| **agent-provider-spike**: Evaluate official local Codex and Claude Code integrations and subscription use | review | 1 | claude | 3.0 | two-agent-flow | Codex App Server and published Claude Code/Agent SDK. Verify capabilities, auth and billing against current provider docs; mock fixtures first. No credentials copied or paid API fallback. |
| **agent-account-profiles**: Explicit account/profile selection with official sign-in and isolation | review | 2 | claude | 3.0 | agent-provider-spike, credentials | User selects a legitimate profile manually; preserve account/session ownership and provider limits. No automatic profile rotation, quota evasion, pooled quotas or session-token extraction. |
| **agent-quota-monitor**: Read-only session and weekly usage monitor per provider/account | review | 2 | claude | 3.0 | agent-provider-spike, agent-account-profiles | Use official usage APIs/CLI status if exposed, actual window/reset timestamps; show unavailable/stale where needed. Alerts and pause at limit; never assume every plan has 5h/week windows. |
| **agent-shared-context**: Shared memory of a project for all agents: decisions, facts and open questions | review | 2 | claude | 3.3 | mcp-queries | 3.3.0. Notes of a project: agents propose, the person accepts, new conversations get them. Also by command and MCP. Tested with stand-ins only. |
| **agent-teams**: Several agents plan, build, review and check one task in turns | review | 2 | claude | 3.3 | agent-chat-ui, agent-autonomy | 3.3.0. Plan, build, review, check in turns; one writer; limits of rounds and time; a review counts for exact bytes; the person decides. Never changes accounts by itself. Tested with stand-ins only. |
| **mcp-jobs**: Submit known job types through MCP, with permission per project | review | 4 | claude | 3.0 | mcp-queries, queue-shared | Step H. Permission per project and job type, only the local queue, no tool for free commands. The shared queue stays with the owner. |
| **two-agent-flow**: Two-agent sessions by default, shared roadmap and short start prompts | done | 1 | claude | 1.9 | - | Two-agent default and roadmap tests passed. |
| **mcp-queries**: MCP server with read-only questions over the knowledge index | done | 3 | claude | 3.0 | knowledge-query | Step H and issue #29. Four reading tools, permission per project, bounded answers. Comparison with GhidrAssistMCP and REA by their documentation in docs/MCP.md. |
