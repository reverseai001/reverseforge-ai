# Status

## 0.1.0 — implemented
- Standard-library Python CLI; SHA-256 and header-based ELF, PE/.NET, ZIP/APK/JAR, Mach-O candidate, Wasm identification.
- Optional readelf/objdump commands; no target execution.
- JSON report with format, architecture, tool outputs and limitations.
- Original C fixture and independently written equivalent to illustrate behavioral test harness.
- Shared agent instructions for Codex, Claude Code and Gemini CLI.
- Manual-only GitHub Actions test workflow.
- Codespaces devcontainer configuration added; not yet built on GitHub.
- Experimental Ghidra export adapter implemented but not tested against real Ghidra; installation missing in the development environment.

## Planned (not implemented)
1. Install a pinned Ghidra distribution and validate the experimental adapter against the original fixture.
2. ILSpy/JADX adapters, each separately validated and enabled only if installed.
3. Evidence-backed function reconstruction, compiler diagnostics, byte/behavior comparison, bounded repair loop.
4. Restricted dynamic analysis using isolated VM workers and explicit per-project permission.
5. Modding adapters organized by game engine, prioritizing official SDKs and original mods.
6. Agent orchestration, local or external models, provider configuration and budgets. No provider APIs connected yet.
7. Web UI and export. Validate on original/authorized binaries before expanding.

## Next task
Install and test Ghidra adapter against the original C fixture, documenting its version, install command and output schema. Review before adding more tools.

## 0.2.0 — cloud smoke validated
- Ghidra 12.2 official release URL and SHA-256 pinned; JDK 25 in Codespaces configuration.
- User-space install script and fixture-only Ghidra smoke test.
- Ghidra GitHub Actions smoke run completed successfully; the one-time PR trigger was removed afterward, restoring manual-only runs.
- Ghidra reporting distinguishes healthy functions, failed exports, empty output and cap reached.
- Fixture-only reproducible behavioral comparison CLI.
- Unit tests include mocked Ghidra export. Mock tests do not prove real Ghidra integration.
- Cloud evidence: https://github.com/reverseai001/reverseforge-ai/actions/runs/52121121293 (tested commit 35b3b30f1ec366bb8015efacd9547aa846eeb14b). 10 unit tests passed, upstream ZIP SHA-256 matched, 19 functions exported and 19 successful, including main and transform.
- Codespaces container build not yet tested.
- Next: build evidence packets for reconstruction agents and add tool-specific analysis adapters.

## 0.3.0 — cloud smoke validated
- Input/export hashes recorded by Ghidra adapter.
- Bounded model-independent reconstruction packet, integrity ID, task guide, and JSON proposal template.
- Proposal validation checks references, safe relative source paths and claim classes; it does not execute or compile arbitrary proposed code.
- 17 tests passed locally and on GitHub Actions, including tampered input and invalid references.
- [Cloud smoke](https://github.com/reverseai001/reverseforge-ai/actions/runs/52127002055) executed on commit 0c1614da562ade874ef5a2e9516fa00223276f69: 19/19 functions exported, 19 selected in packet, target/export hashes checked, original fixture proposal ready for human review with 2 evidence references and 108/108 behavioral comparisons passed. One-time branch trigger removed afterward.
- Automated LLM API orchestration and general isolated compilation/repair remain pending.

## 0.4.0 — cloud smoke validated
- Multi-agent session and three immutable candidate slots with origin receipts and evidence-bound proposal checks.
- Textual comparison for matching paths; no correctness ranking.
- Optional single-call GPT/Claude/Gemini HTTP adapters (mocked tests, no real network calls), explicit authorization and per-request output limit.
- Opt-in Docker syntax checker, no host fallback, no candidate execution.
- Extended Ghidra smoke session to import and compare three original fixture proposals, not real AI outputs.
- 27 local tests passed; general compilation, semantic comparison and automated repair pending.

- Cloud smoke: https://github.com/reverseai001/reverseforge-ai/actions/runs/52129183526 (tested commit 90e43a8d9dbe0fc26c55b32fefe2be47f12a8d13). All steps succeeded: 27 tests, Ghidra 19/19 functions exported and selected, 108/108 original fixture comparisons, three manual proposals compared, and real Docker GCC syntax check passed (exit 0, no diagnostics).
- Docker check uses official gcc:14 tag (not digest-pinned); syntax only, no linking, execution, or semantics. Codespaces build and actual provider API calls remain untested.
- One-time public PR trigger removed after the run; workflow is manual only. GitHub runner warned about deprecated Node.js runtime in existing action versions; update actions separately.
- Next: bounded revision history and diagnostic feedback with human approval; isolated semantic harness for original fixtures.

## 0.5.0 — cloud checks validated
- Independent project directories and identity-bound revision ledger, local locking, priority/dependencies, exclusive claim, submission, independent review and human approval.
- Up to three submission rounds per task; feedback preserved in history. Offline CLI and reusable manual cross-platform prompt.
- No remote project creation, automated AI calls, automatic repair or actual identity authentication. Private Git coordination requires PR review and synchronization.
- 39 unit tests passed locally and on GitHub Actions (12 new tests, including CLI roundtrip and concurrent local claim). Cloud run: https://github.com/reverseai001/reverseforge-ai/actions/runs/52132870358 (tested commit be3dcbffcf04ed58b42c8203c6bf6c8c45c07b23). One-time trigger removed. Ghidra smoke not rerun; v0.4 integration unchanged.
- Next: bind authorized session/diagnostic receipts to project tasks and add fixture-only isolated semantic verification.

## 0.6.0 — cloud checks validated
- Tool plan distinguishes integrated tools, optional adapters, scaffolds and recommendations. Added javap, wasm-objdump and ilspycmd adapters; original JVM fixture passed a real javap smoke check; other adapters unvalidated on real targets.
- Original Godot 4 editor addon scaffold with file hashes, runtime untested; original data-only score demo accepts bounded validated mod rules (230 baseline, 330 modified).
- Project ledger can attach local run artifacts to active owned tasks and verify file hashes; receipts do not establish provenance or correctness.
- 49 local and cloud tests passed; real JDK 17 compiled the original Java fixture and javap disassembled its bonus method including imul, with no target execution. Cloud run: https://github.com/reverseai001/reverseforge-ai/actions/runs/52135441992 (tested commit 30d87d2a07a67d7af24ad8d927628ecfe11551b7). One-time trigger removed; Ghidra unchanged and not rerun. no private inputs or external game assets used. Next: integrate more adapters and concrete authorized SDK-specific mod builds.

## 0.7.0 — cloud checks validated
- Bounded engine marker inventory; distinguishes Mono and IL2CPP hypotheses, no target execution or metadata decoding.
- Static ELF/PE dependency name reporting; tested on original ELF fixture locally.
- Single-class JADX adapter for JAR/APK/DEX. Real cloud checks passed for JADX JAR and ILSpy managed assembly only; Android APK/DEX actual execution of parser and WABT remain unvalidated.
- Original Unity source package scaffold and existing Godot/score-demo; Unity runtime not tested.
- 60 local and cloud tests passed. JDK 17 compiled original JAR; JADX 1.5.3 returned source with bonus method; .NET 8 compiled original C# fixture and generated Unity package helper; ILSpy 9.1.0.7988 decompiled Bonus. No target execution. Cloud run https://github.com/reverseai001/reverseforge-ai/actions/runs/52137342948 (tested commit 6d00ebafc462b1cf12f425902cf6bcb8a0d458cc). One-time trigger removed. Next: validate remaining adapters and SDK-specific workflows on an authorized project, add evidence-oriented review feedback.

## 0.8.0 — cloud checks validated
- Common and Nexus release profiles: explicit payload mapping, compatibility/dependencies, requirements, install/uninstall, changelog, tests, rights/credits and AI disclosure/permission preferences. Nexus draft only; no upload.
- Reproducible ZIP, size limits, path collision/traversal/symlink rejection, receipt and integrity verifier; no malware test or compatibility guarantee. Original data-only scoring mod package demo (330 expected).
- Added opt-in rabin2 static header/section/import/symbol command (mock test only); WABT real smoke passed for original WAT fixture (wat2wasm and wasm-objdump).
- 72 local and cloud tests passed; CLI mod packaging and ZIP receipt verification passed; WABT disassembled score fixture without execution. Cloud: https://github.com/reverseai001/reverseforge-ai/actions/runs/52138440424 (tested commit a7d23101bc98e496c5aee29fee7d47b171fc994f). WABT installed from signed Ubuntu package repository, not version-pinned. One-time trigger removed. Next: actual SDK-specific install/uninstall validation, call graph/evidence mapping, semantic review and diagnostic feedback.

## 0.9.0 — cloud checks validated
- TextureForge original procedural stone/wood/metal material generator, six PNG maps with periodic sampling and hash manifest. AO approximate, not physically baked.
- Bounded texture inspection/conversion PNG/TGA/DDS incl. DXT1/DXT5 with alpha checks, optional normal Y flip; separate opaque PNG mipmaps linearized sRGB or renormalized XYZ. No mip chain embedded in DDS.
- Optional Pillow 13.0.0 extra on Python 3.11+, Codespaces post-create installation; actual Codespaces rebuild not tested. No external image models, Blender or texture tools integrated.
- 83 local and cloud tests passed; original material, DXT1 conversion/readback, normal mip chain and draft Nexus ZIP checked on GitHub Actions with Pillow 13.0.0. Cloud run https://github.com/reverseai001/reverseforge-ai/actions/runs/52139966523 (tested commit 58cbce83101bc8452abd115830785ba21e682a96). One-time trigger removed. Next: game-specific packaging/SDK validation, analysis call graph and feedback loop.

## 1.0.0 — cloud checks validated
- Streaming inventory and multipart ZIP_STORED packaging/verification, 1–1536 MiB independent parts (default 1024 MiB), up to 10,000 explicit entries. A single oversized file requires alternate authorized distribution, not split automatically. Legacy small ZIP stays available.
- Resumable per-image 2x color batch and receipts; Lanczos baseline real, Real-ESRGAN x2plus optional external adapter mocked only, no model download or inference. Image dimension limits still apply.
- Planning profiles for QoL, offline practice/cheats, bugfix, DLSS, RR and Blackwell. Original practice demo. No third-party game mods, GPU integration or engine-specific patching tested.
- 93 local and cloud tests passed, 192 MiB synthetic package into three independent ZIPs verified, and 2x Lanczos batch resumed in two invocations. Cloud run https://github.com/reverseai001/reverseforge-ai/actions/runs/52141480130 (tested commit 43965b445bcea8d15c411ae1af2de1a1cdb1b277); one-time trigger removed. No multi-GiB real target, Real-ESRGAN inference or NVIDIA runtime tested. Next: actual installed Real-ESRGAN validation, authorized game/SDK-specific testing, render profiling and review loop.

## 1.1.0 — cloud Ghidra validated
- Ghidra export includes bounded static call and data references per function; graph JSON/DOT, incoming/outgoing counts, missing/truncated and out-of-export states. Evidence packets include bounded reference context. Real Ghidra 12.2 smoke passed on original C fixture: main → transform direct call and data references observed.
- BugForge compares identical expected test cases before/after, categorizes fixes/regressions, emits evidence-linked feedback, and original C demo reproduces a negative-score bug and verifies fix.
- 103 local and cloud tests passed; real Ghidra graph and original regression fixture verified, one failure fixed, five passing after, zero regressions. Previous 108-case comparison and Docker syntax smoke passed. Cloud run https://github.com/reverseai001/reverseforge-ai/actions/runs/52142862906 (tested commit d029f54e76f212a4820d397263cfc8e1d71951bd). One-time trigger removed. No arbitrary proposal execution, automatic repair, actual LLM calls, Real-ESRGAN inference or dynamic analysis. Next: validated isolated semantic harness and actual Real-ESRGAN integration.

## 1.2.0 — cloud smoke validated
- Optional Z3 bit-vector AST comparison with counterexamples, bounded solver time and model-only equivalence. No arbitrary binary symbolic execution.
- Original x2plus runner for the existing resumable adapter; pinned official weights hash, restricted PyTorch loading, FP32 tiled RGB inference and separately resampled alpha. GPU auto-selection, but GPU and game compatibility are unverified.
- Local tests: 107 discovered, 104 passed and 3 optional Z3 tests skipped. Cloud: all 107 tests passed including actual Z3 counterexample, wraparound equivalence and malformed AST rejection. Official x2 weights SHA-256 verified. Real CPU inference with PyTorch 2.8.0+cpu and Spandrel 0.4.1: original 32x32 RGBA -> 64x64, transparency preserved, RGB differs from Lanczos and batch restart does not reprocess. No game assets or model weights committed.
- Evidence: https://github.com/reverseai001/reverseforge-ai/actions/runs/52143876679 (tested commit eab64afdf20c2f5a74358d346af888980d183975); one-time PR trigger removed afterward.
- Next: structure layout evidence, symbolic lifters (including angr evaluation on original fixture), and isolated proposal compilation only after review.

## 1.3.0 — cloud binary evidence validated
- Optional pyelftools DWARF structure metadata (named ELF structures, constant field offsets and sizes, explicit ambiguity/missing debug data); no recovered guesses claimed as facts.
- Optional angr CFGFast named AMD64 ELF symbol graph, bounded file/symbol/graph limits, no indirect jump resolution or external libraries. Original pure function symbolic emulation smoke, not a general execution adapter.
- All 109 cloud Python tests passed. Real pyelftools recovered 12-byte original ForgeStats, 3 fields at offsets 0, 4, 8; a stripped-debug copy correctly reported no debug information. Real angr 9.2.183 CFGFast observed 4 blocks and 4 edges; bounded VEX/Claripy emulation returned 2 paths, checked complete path coverage and 32-bit model equivalence for original cap_score. Separate environment for angr because Claripy has its own Z3 constraints. First two runs revealed bitstring/pycparser compatibility problems; fixed explicit dependency pins. No real third-party binary or stripped structure reconstruction tested.
- Cloud evidence: https://github.com/reverseai001/reverseforge-ai/actions/runs/52145136139 (tested commit f06ca68553533a22b988515d536bea2f9e7fb957); one-time PR trigger removed.
- Next: compare observed field accesses and layout hypotheses, then isolate proposal compilation and semantic checks.

## 1.4.0 — ModScout cloud metadata validated
- Reprioritized requested existing-mod discovery before proposal compilation. Eight platform search plans, optional public GitHub/GameBanana/Modrinth metadata and Nexus recent-only API with user's personal/test key. Offline mock coverage; genuine cloud search returned 3 results each from GitHub, Modrinth and GameBanana (3 result cap), no download. Nexus key adapter tested with mocks only; other four platforms are manual query links. Explicit selected GitHub text-source acquisition at reviewed pinned commit with file hash receipts; mock-tested. No automatic archive/binary downloads or copying.
- Exact game version must be verified with official evidence; mod release version distinct. Manual permission/compatibility review, safe local ZIP directory inventory and hash, project-specific private handoff. No claim of current game build or runtime compatibility.
- Cloud all 119 tests passed; local 119 discovered, 116 passed, 3 optional Z3 skipped. Live public metadata evidence: https://github.com/reverseai001/reverseforge-ai/actions/runs/52146680463 (tested commit a455f66995eecb75a8a19af72015d0b75491b173); one-time trigger removed. No third-party mod source fetch/live Nexus credential test or game runtime test.
- Next: add isolated approved proposal compilation and semantic feedback (deferred from v1.4), source-evidence comparison, authorized engine SDK builds.

## 1.5.0 — validation and Nexus metadata correction
- Authenticated Nexus live request in Codespaces succeeded: ten recent records, initial keyword search returned zero because recent entries lacked names; first three names were null. Updated adapter resolves ID-only items through bounded individual metadata requests (offline mock validation; corrected live search not yet verified). No full catalog search, download or compatibility validation. Key held in private Codespaces secret, not Git.
- Opt-in C/C++ isolated compile/link in trusted local Docker image pinned to local image ID; no candidate execution or export. Imported semantic contracts and observations bound to evidence/candidate/build hashes; exact test-ID coverage; reports distinguish imported test results from equivalence. Failed build/review can create a new three-provider session, preserving parent feedback, up to three local-chain revisions.
- Local tests: 128 discovered, 125 passed, 3 optional Z3 skipped. Real Docker not available in local executor. Cloud smoke workflow added, manual by default.
- Next: live Nexus detail retest, source-evidence comparison, authorized SDK-specific mod integration and independently isolated test harness. No actual LLM API calls or real third-party game tested.
- Cloud verified: all 128 Python tests passed (including optional Z3). Real Docker GCC 14 linked the original valid fixture and rejected the original invalid fixture with an undefined-reference diagnostic; revision receipt verified. Image ID sha256:5a07fd96b737548c7e4a006560bbec0b7b9ee49903d23b25d0241def7d372567. No generated executable run. Cloud evidence: https://github.com/reverseai001/reverseforge-ai/actions/runs/52161519178 (tested commit 21ed31f1b8ed24e64002223014d8ecd68fb5426a). Scoped one-time PR trigger removed. Codespace disconnected before live detail retest; stopped to preserve usage.

## 1.6.0 — layout and SDK review
- New layout-compare reads two authorized ELF files via DWARF and compares same-architecture named struct sizes, direct byte member offsets and sizes. Explicit full rename map supported as a reviewer hypothesis; missing debug info, ambiguous names, ABI marker mismatch and unknown offsets produce inconclusive reports. Not stripped binary recovery, full ABI or equivalence.
- Added original Unreal source plugin scaffold (empty runtime module, no proprietary code) and static descriptor checks for Unity UPM, Godot editor addon and Unreal plugin. Manifest file hashes, bounded allowlist, no symlinks/undeclared files. Optional install/remove rehearsal operates only in disposable synthetic folder, not a real game or editor; no engine loading, SDK compile or dependency resolution.
- Local 139 tests discovered; 136 passed and 3 optional Z3 skipped. Cloud workflow is manual by default. Live Nexus individual detail retest still pending; Codespace remains stopped.
- Next: real Godot editor loading, Unity/Unreal official SDK build when available, exact loader dependency and conflict checking, further source/behavior comparison on authorized projects.
- Cloud verified all 139 Python tests. Compiled original ELF fixture matched seven layout measurements; reordered source caused size 12 -> 8 and three member-offset mismatches (0 -> 4, 4 -> 0, 8 -> 6). Disposable SDK install/remove rehearsal passed for Godot (2 mapped files), Unity (4) and Unreal (4). Actual Godot 4.4.1 official headless editor activated original rf_smoke addon (registered marker, no script/parse error); no gameplay tested. Official version archive observed SHA-256 d6e382fb531019f85630c1f485a561a0d20c4a2344b6c3847735cfee7da812aa, pinned for future smoke runs (not independently vendor-verified). Unity/Unreal engine runtime not tested. Evidence: https://github.com/reverseai001/reverseforge-ai/actions/runs/52162724678 (tested commit 579aeb1d78a23f21145fe9c9edf1f8b4befc7544). One-time PR trigger removed. Next: official SDK builds/loader dependency and conflict checks; live Nexus retest remains pending.

## 1.7.0 — dependency/conflict planner and rollback rehearsal
- Offline reviewer-curated catalog with exact game/edition/version and installed loader constraints; bounded backtracking across candidate versions, transitive requirements, declared conflicts and deterministic dependency-first installation/reverse removal. Explicit override winner for different-byte same-path conflicts; shared identical bytes reported; casing, path-prefix and dependency/override cycles blocked. Version ranges, API-derived catalogs, semantic conflicts and runtime compatibility not claimed.
- Imports verified single/multipart release file inventories (256 file cap); disposable fixture installs hash-verified files and restores previous bytes/chained overrides on reverse removal. No game directories modified; no executable/loader or actual installer invoked. File byte/path restoration only (not filesystem metadata/empty directories).
- Local: 154 tests discovered, 151 pass, 3 optional Z3 skips. Original synthetic stack demo passes real disposable copy/rollback, detects conflicting bytes and incompatible loader; manual cloud workflow added.
- Manual authenticated Nexus smoke command added; live detail retest still pending. Next: loader-specific metadata adapters and version constraints plus validated project-specific install mappings and compatibility review, not automatic third-party download.
- Live Nexus retest: corrected v1.5 adapter originally returned partial; authenticated direct metadata confirmed recent list contains both published/available and not_published/unavailable entries, with the latter missing names even in individual detail. Known public mod 12604 returned same domain/ID, published/available and title present. Fixed skip behavior and added two offline tests; actual corrected end-to-end discover not yet rerun live. Codespace stopped. Local total now 156 discovered, 153 pass, 3 optional skips.
- Cloud all 156 Python tests passed, including Nexus unavailable-record regressions and original mod stack demo. First run 154 tests also passed. Original demo blocked conflicting bytes, rejected addon 2.0 due to incompatible installed loader, selected core 1.0 then addon 1.0 after explicit override, verified intermediate file hashes and restored original file contents in reverse order. No real game/loader executed. Evidence: https://github.com/reverseai001/reverseforge-ai/actions/runs/52164285504 (tested commit ca2a230593a8790cd8b53575eceb76f16f0e4414); previous run https://github.com/reverseai001/reverseforge-ai/actions/runs/52163852550. Scoped PR trigger removed, manual only.

## 1.8.0 — Fabric metadata adapter (Claude contribution, GPT review)
- New `mod-fabric-catalog` command and `fabric_metadata.py`: reads fabric.mod.json from authorized local JARs, evaluates Fabric version ranges for one target and writes the v1.7 stack catalog. `mod_stack.py`, its schema and existing commands are unchanged.
- Closes the Fabric part of the v1.7 next step "loader-specific metadata adapters and version constraints".
- Observed locally: 168 tests discovered, 165 passed, 3 optional Z3 skips; 12 tests are new. Baseline on main was 156 discovered with the same 3 skips. One new test runs intake, existing planner and disposable rehearsal end to end on original generated JARs.
- Not tested: cloud workflow, a real third-party mod, the real Fabric loader or a game. Initial contribution derived range rules from public loader source; subsequent API-only comparison recorded below.
- Independent architecture review (inferred from reading the code, not measured):
  1. Reconstruction: function evidence, call graph and DWARF layout are separate reports. `evidence.prepare` packs pseudo-C and xrefs only, so agents never see layout evidence.
  2. Reconstruction: `session-compare` compares file text only; two equivalent candidates always read as different.
  3. Tools: `run_tool` reports do not record adapter tool versions consistently, though AGENTS.md asks for them.
  4. Collaboration: ledger actor labels are not authentication and there is no machine-readable task list for this engine itself, so two agents can pick the same roadmap item.
  5. Maintenance: `cli.py` holds every parser and dispatch branch in one function, a likely merge-conflict point for parallel agent branches.
- Next: resolve bundled JARs and `provides` aliases, then add NeoForge/Quilt metadata readers that emit the same catalog. Reviewers: please check the range table in tests/test_v18.py against the loader source.
- GPT integration review: independently replicated Claude's 168 local tests (165 pass, 3 optional skips). Hardened JAR reading with pre-hash size and central-directory cap, actual Fabric ID validation and self-break handling; adjusted synthetic ID fixtures and added 2 regressions (170 discovered, 167 pass, 3 optional skips). Added manual cloud smoke using an original Java API-only harness against official Fabric Loader 0.19.4; no mod/game execution. Source and contribution credited to Claude; no user assets committed.
- Cloud verification: 170/170 Python tests passed; Java 17 original oracle compared 30 exact/range pairs with public VersionPredicate API of official Fabric Loader 0.19.4, zero differences. Original disposable stack rehearsal succeeded. No full Fabric runtime/game/mod test or universal range-equivalence claim; older loader versions can differ. Downloaded official Maven JAR observed SHA-256 e8918f8384f550da82023abc8e805ddf57bdda32472a44fced4b1b050bfdb84b, pinned for future workflow (not independently vendor-verified). Evidence https://github.com/reverseai001/reverseforge-ai/actions/runs/52169893045 (tested commit 50dd5c7a8588240832b9f5d2c445a314eb07f81f); one-time trigger removed, manual CI only.
- Next: address Claude's layout-evidence packet integration gap and make two-agent review the default, then expand loader adapters and safely resolve bundled JARs/aliases.

## 1.9.0 — layout evidence, loader catalog and two-agent flow (local checks only, awaiting review)
- Packets accept `dwarf-layout` reports of the same binary as citable `L` evidence. `layout-assertions` and `session-syntax --layout-header` turn them into compile-time checks of a proposed header.
- `session-compare` adds token, renaming and per-function comparison for C/C++. It describes form, not behavior.
- Static tool reports and Ghidra runs record the version the tool itself reports.
- `mod-loader-catalog` reads Fabric, Quilt, Forge, NeoForge and Thunderstore metadata into the unchanged v1.7 stack schema. Fabric and Quilt aliases and nested JARs now resolve. `mod-fabric-catalog` still works.
- Sessions default to `gpt` and `claude`; `--agent` selects others and older sessions still open. Added a validated shared roadmap and `agent-prompt`.
- Observed locally: 200 tests discovered on Python 3.13, 197 passed, 3 optional Z3 skips. Python 3.11 and 3.12 passed 182 and also skipped 15 texture tests, because Pillow is absent there. 30 tests are new. The layout test compiles the matching original header and rejects a reordered one with GCC.
- Observed locally: 23,696 version and range pairs matched the installed maven-artifact 3.9.11, zero differences. The v1.7 stack demo still passes.
- Two existing tests changed on purpose: `test_v04.py` now asks for three agents, and the v1.8 alias test expects the alias to resolve. `scripts/verify-ghidra.sh` asks for three agents.
- Report change for reviewers: Fabric evidence replaces `provides_not_resolved` with `provides`, `bundled` and `notes`.
- Not tested: real DWARF extraction (pyelftools absent here), Docker, Ghidra, Python 3.10, real mods, any loader, any game, and the new workflow. `scripts/verify-layout-evidence.py` is written but was not run to completion.
- Quilt, Forge, NeoForge and Thunderstore rules come from their documentation, not from comparing with the loaders.
- Not started: SKSE and UE4SS readers, behavior comparison, ModScout and texture changes, and graphics SDK work, which needs an authorized SDK and GPU. See docs/ROADMAP.md.
- Next: run the manual v19 smoke workflow, compare Quilt and NeoForge results with official loader APIs, then add DWARF classes and Forge/NeoForge jarjar bundles.

## 2.0.0 — SKSE, UE4SS and Forge/NeoForge bundles (local checks only, built on the unreviewed 1.9.0 patch)
- `skse-inspect` reads declared version data from an SKSE64 DLL and applies the published compatibility checks. `ue4ss-review` reports which mods a UE4SS Mods folder would start, and why others would not.
- `mod-loader-catalog` reads Forge and NeoForge `jarjar` metadata: bundled mods resolve like Fabric's nested JARs, and artifacts with no version that fits every range are reported.
- Observed locally: 212 tests discovered on Python 3.13, 209 passed, 3 optional Z3 skips. Python 3.11 and 3.12 passed 194 and skipped 18, because Z3 and Pillow are absent there. 12 tests are new.
- One new test builds an original DLL with clang and lld-link and reads it. The others use a small PE writer in the test. A truncated-file test found a crash in the new reader, fixed in this version.
- Rules come from reading the public SKSE64, UE4SS and NeoForged JarJar sources. Results were not compared with those programs.
- Not tested: a published plugin or mod, SKSE, UE4SS, any loader or game, and everything still open in 1.9.0.
- Next: DWARF classes, loader comparisons in the cloud and behavior comparison in an isolated VM. See docs/ROADMAP.md.

- GPT integration review: both patches applied cleanly to v1.8.0. Local Python 3.12: 213 tests, 209 passed, 4 skipped (optional Z3 and unavailable clang/lld-link). Hardened SKSE pre-hash file limit and PE bounds, nested JAR byte/entry limits and layout evidence identity checks. No real game or third-party mod executed. Cloud verification pending.
- Cloud review: 213 tests discovered, 212 passed and 1 skipped (clang/lld-link). All Z3 tests ran. Real original ELF DWARF fixture with pyelftools 0.32 yielded seven assertions; correct header passed and reordered header failed as expected. Maven public API oracle: 23,696 tested pairs, zero differences. No real game or mod was run. Evidence: https://github.com/reverseai001/reverseforge-ai/actions/runs/52181805442 (tested commit 3cf6a8bab76cb982374473dacca4e8c28e4e3210). One-time PR trigger removed; manual workflow only. Roadmap marks completed implementation scopes done, with limitations and further validation called out. Next Claude task: DWARF C++ classes, inheritance, unions and nested members, tested on original compiled fixtures.
- After cloud review, updated two negative roadmap test mutations to explicitly create invalid states instead of depending on old review statuses; final local suite passed (213 discovered, 209 passed, 4 optional skips). No engine code changed after cloud validation.

## 2.1.0 — C++ classes, Ghidra types and isolated behavior comparison (local checks only, awaiting review)
- `type-layout`, `type-list` and `type-header` read classes, base classes, unions, nested and anonymous members and bit-fields from DWARF 2 to 5 in ELF and PE, using only the standard library. The header is a draft with its own compile-time checks.
- `decompile` also exports Ghidra's structures and unions. `ghidra-type` turns one into evidence that is always inferred, with `G` IDs that cannot support an observed claim on their own. `type-compare` compares two reports by position.
- `session-behavior` compiles and runs two reviewed proposals on the same inputs, one fresh container per run, with no network and only after `--allow-execution`. The analyzed program is never run.
- `mod-scaffold` adds UE4SS Lua and SKSE64 starters that the v2.0 readers accept. New commands live in `cli_types.py`.
- Observed locally: 235 tests discovered on Python 3.13, 232 passed, 3 optional Z3 skips. Python 3.11 and 3.12 passed 217 and skipped 18, because Z3 and Pillow are absent there. 22 tests are new.
- Observed locally: 220 checks generated from debug data compiled against the original source with GCC 13 and Clang 18, for 20 compiler and format combinations. Drafted headers, compiled again, gave the same layout for the classes that can be written.
- Observed locally: `scripts/verify-behavior.py` passed with Docker 29.10.2 and an image built from this machine's own GCC, not `gcc:14`. It found the one differing case, and a probe confirmed no network, no root and nothing writable outside `/tmp`. The v1.5 build check and the v1.9 layout check also ran with real Docker for the first time.
- Observed locally: thousands of randomly damaged files gave a result or a clean error. Early rounds exposed two uncaught errors, one of them in classes defined outside their parent. Both are fixed in this version.
- Existing code changed: helpers in `validation.py` are shared with the new runner, `assertions` returns two more keys, and one roadmap test no longer depends on a task's current status.
- Not tested: a real Ghidra type export (only small stand-ins), pyelftools against the new reader, the `gcc:14` image, a disposable VM, Python 3.10, UE4SS, SKSE, any game, and the new workflow.
- Not supported: template instances as base classes in drafted headers, PDB, `.dwo` files and members behind virtual bases.
- Next: run the manual v21 workflow, then template types, PDB layouts and expected results imported from an authorized VM. See docs/ROADMAP.md.

- GPT review: applied to v2.0.0 without conflict. Local 236 tests discovered, 229 passed and 7 optional/tool skips. Hardened behavior case validation (null and invalid UTF-8 rejected before execution), and container cleanup on interrupt/exception. No external program, game or third-party mod executed. Cloud validation pending.
- Cloud review: 236 tests discovered, 234 passed, 2 skipped (clang/lld-link). Docker 29.4.2 with gcc:14 (observed digest sha256:5a07fd96b737548c7e4a006560bbec0b7b9ee49903d23b25d0241def7d372567): all original fixture smoke cases passed, including matching and differing outputs, six isolation probes, nondeterminism, timeout/output limit and compilation failure. Real Ghidra 12.2 exported ForgeStats from original ELF; inferred agreement with standard-library DWARF report; three fields matched pyelftools 0.32. Neither arbitrary proposal safety nor equivalence proven, no real game/mod executed. Evidence: https://github.com/reverseai001/reverseforge-ai/actions/runs/52200136764 (tested commit 756ebf3f614ebf45303dac4892faf8b137f77ca7). One-time PR trigger removed; manual CI only. Next: PDB layouts, template types, imported authorized VM oracle results and Quilt/NeoForge loader oracle.

## 2.2.0 — PDB files, C++ templates, imported results and BepInEx (local checks only, awaiting review)
- `type-layout`, `type-list` and `type-header` accept `--pdb`, or a PDB as input. `pdb-info` checks GUID and age against the program; `pdb-symbols` lists functions, data and public names. Standard library only.
- `type-header` writes template instances as explicit specializations instead of raw bytes. `template-draft` infers one template from its instances, always classified as inferred. `template-list` shows what is available.
- `oracle-request` writes a kit for a separate VM and `oracle-import` turns the recorded results into expected results. `session-behavior` reports which proposal meets them. ReverseForge never starts the kit or the program.
- `bepinex-inspect` and `bepinex-review` read .NET metadata and apply the public BepInEx 5 start rules, including shared Harmony patch targets. `mod-scaffold --kind bepinex` is new. `ue4ss-review` accepts extra Mods folders and a controlling list.
- Observed locally: 267 tests on Python 3.11.18, 3.12.3 and 3.13.18, all passed with no skips (Pillow 13.0.0, z3 4.15.4, GCC 13, Clang 18, lld-link and .NET SDK 8.0.134 installed). 31 tests are new.
- Observed locally: original PDB fixture for x64, x86 and ARM64 built with clang and lld-link. 30 types and 314 checks compiled against the original header on each. Drafted headers compiled for all three.
- Observed locally: three PDBs made by Microsoft's compiler, from the public Microsoft.googletest 1.8.1.8 package, were read as data only. 2,542 classes and 4,273 fields matched llvm-pdbutil with zero differences. Of 510 sampled drafted headers, 495 passed their own checks, 10 failed them and 5 were refused. The failures are mostly iostream classes with virtual bases.
- Observed locally: `scripts/verify-behavior.py` passed with Docker 29.10.2 and `gcc:14` (sha256:5a07fd96b737548c7e4a006560bbec0b7b9ee49903d23b25d0241def7d372567). A new step records an original fixture with the kit's runner, on this machine and not in a VM, imports it and finds the one wrong proposal.
- Observed locally: about 150,000 calls on randomly damaged PDB and .NET files gave a result or a clean error. This exposed one uncaught error in the BepInEx reader, fixed in this version.
- Observed locally: the BepInEx starter built with the .NET SDK for netstandard2.0 against original stand-ins in `tests/fixtures/bepinex`, not the real BepInEx or Unity DLLs.
- Existing behavior changed: one v2.1 test expected raw bytes for a template member and now expects a specialization. `session-behavior` exits with 1 when imported results are missed. The behavior report gains `oracle` only when results were imported.
- Not tested: any game, a published mod or plugin, BepInEx, UE4SS, a real VM or Windows run of the kit, PDBs from `/Zi` with a type server, Python 3.10, and the new workflow.
- Not supported: parameter packs, function and member templates, `[[no_unique_address]]`, `/DEBUG:FASTLINK` and portable PDBs, BepInEx 6 decisions, and patches made with code. Imported results are not authenticated.
- Next: review, run the manual v22 workflow, then try the kit in a real Windows VM with an original program. See docs/ROADMAP.md.

- GPT integration review: incorporated Claude branch into current main while preserving personal-use guidance. Local 268 tests discovered, 252 passed, 16 optional/tool skips. Hardened VM kit and import request schema, checksum, Unicode and bounded execution parameters before any execution. Reviewed original fixture tests only. Cloud verification pending.
- Cloud failure fixed: [run 52208210130](https://github.com/reverseai001/reverseforge-ai/actions/runs/52208210130) failed `test_instance_as_base_in_a_header` on ubuntu-26.04 with Clang 21. Clang 21 records the virtual table as an artificial static member, `_vtable$`, in every polymorphic class; Clang 20 and older do not. The DWARF reader reported it as a static member of the source, so `type-layout` listed it and `type-header` added a note. The reader now skips static members marked artificial. Reproduced locally with Clang 21.1.8 before the fix. A new test adds the entry by hand, so older compilers cover it too. No test was relaxed.
- Observed locally after the fix: 269 tests passed with no skips on Python 3.11, 3.12 and 3.13 with GCC 13 and Clang 21, and on Python 3.12 with Clang 18. The class, template and PDB tests also passed with GCC 12 and 14 and Clang 16 and 20. GCC 15 was not tested here. The cloud run on the fixed commit is still pending.

- GPT final cloud review: confirmed the Claude fix for synthetic static members emitted by Clang 21, with its new regression and the original test unchanged. 269/269 tests passed in GitHub Actions, including PDB fixtures and .NET/BepInEx fixtures. Real gcc:14 Docker isolation smoke passed; imported original fixture results matched one proposal on all three cases and found the other proposal different on one. The kit was not tested in a real Windows VM; no third-party game or mod was run. Evidence: https://github.com/reverseai001/reverseforge-ai/actions/runs/52209425220 (tested 4c9982ca1c1ee32155db4a9eaf5f21106d6df757). Manual-only CI restored; personal-use guidance preserved. Next: real isolated Windows VM oracle, BepInEx 6, and practical end-to-end program reconstruction workflow.
- After marking roadmap scopes done, adjusted the existing availability test to reopen dependent tasks in its synthetic scenario. The test still checks availability and no engine code changed after cloud validation.

## 2.3.0 — BepInEx 6 load rules (local checks only, awaiting review)
- Implemented: `bepinex-review` decides folders of BepInEx 6 plugins with semantic versions and version ranges (`semver.py`). Folders that mix loaders stay undecided.
- Tested: `scripts/verify-bepinex6.py` ran the real BepInEx 6.0.0-be.794 chainloader on 400 random folders of original plugins. Load order and dependency cycles matched in every folder (872 plugins, 83 cycles), and 576 version range answers matched its library. It ran on .NET 8 without Unity.
- Not done: `oracle-vm` is blocked, because no disposable Windows VM is available here. BepInEx 5 was not compared with its real loader, which needs Unity. The older commands were not moved out of `cli.py`.

## 2.4.0 — Android path, first complete version (local checks only, awaiting review)
Implemented:
- `apk-intake` and `apk-classes`: standard-library readers for the package, its binary manifest and its class tables, with framework hypotheses.
- `apk-evidence`: up to 20 selected classes through the SDK's `apkanalyzer` or JADX. The run feeds the existing packets, sessions and proposals. Package facts have A-numbered IDs, and inferred ones cannot support an observed claim.
- `app-spec-init` and `app-spec-check`: requirements tied to evidence, with exact examples for each function.
- `app-scaffold`, `app-build` and `app-verify`: an original Kotlin project, a debug build in a temporary copy, and an independent check of the APK. `app-tasks` adds the steps to the private ledger.
- The roadmap has a `mobile` area. The desktop and mod tasks are unchanged.

Tested:
- `scripts/verify-android.py` ran the whole path with two original apps (`examples/android/`): APK built, read, specified, second app built, 9 of 9 examples passed, 12 verification checks passed. A wrong `Logic.kt` failed its examples and a swapped APK failed verification. Versions: Gradle 8.14.9, Android Gradle Plugin 8.13.2, Kotlin 2.2.21, SDK 36, Java 21, JADX 1.5.3.
- 64 open-source APKs from F-Droid, read as data and never run: identity, SDK levels, permissions, class names, method names and signature schemes agreed with `aapt2`, `dexdump` and `apksigner` (175,022 classes; at most 5,000 names and 3,000 method lists per app). The only difference is a permission that Android implies and the manifest does not declare. No APK is in the repository.
- Framework clues matched the files of real Flutter, React Native with Hermes, Godot, libGDX, Cordova and Capacitor apps. Unity, plain-JavaScript React Native, Unreal and .NET were not checked on a real app.
- `tests/test_v24.py` runs offline, including damaged manifests, DEX files and archives.

Not tested: any device or emulator, so the generated screen was compiled but never opened. A Robolectric check of it could not start, because Maven Central refused the download (HTTP 429). Also not tested: the new workflow, Java 17, Windows or macOS, a private or commercial APK.

Planned only: complete split packages, Flutter, Hermes, Unity and native library evidence, apps with several screens or saved data, Robolectric and emulator tests in the project, a backend and a query API. See docs/ROADMAP.md.

- For the reviewer: AGENTS.md now names `app-build` as a command that runs project code without isolation. See the review fixes below.
- Next: review, run `v24-android-smoke.yml` once it is on main, then choose between native library evidence and apps with several screens.

### 2.4.0 — fixes from the preliminary review (PR #26, awaiting review)
Implemented:
- Generated projects: the whole specification is validated again at build and verification time, before any field reaches a path or a build script. Before this, a rewritten `spec.json` with a matching manifest could put code into `build.gradle.kts`; reproduced, then fixed. The manifest is compared with a regenerated one, records the evidence packet separately, and `--packet` checks against the packet itself. Copied files must stay inside the staging folder.
- Builds: `--trusted-build` is required for every build, because compiling is not isolated either. The build gets its own home, temporary, Android and Gradle folders, and no inherited tokens, proxy, Gradle or Java options. Gradle homes and installations with init scripts are refused. The APK is set aside before tests run. Remaining limits are in docs/ANDROID.md.
- Readers: caps for each string, all manifest text, DEX text and members, class listings, package size and packet facts. String offsets must stay inside their pool. A 72 KB manifest that repeated one string used 86 MiB before and 4 MiB after.
- Test results: class and test names must match the specification exactly. Missing, repeated or unexpected results give `tests_incomplete`. Reports call themselves local receipts, not authenticated proof.

Tested:
- 306 tests on Python 3.11, 3.12 and 3.13. All earlier test names are kept; the build test was adapted to the new confirmation.
- The Android pilot passed again with Gradle 8.14.9 and a copied cache without settings: 9 of 9 examples, 13 checks, wrong logic and wrong APK rejected.
- The 64 open-source APKs gave the same results as before under the new caps.

Blocked, not passed: the pilot with an empty Gradle cache. Maven Central answered HTTP 429, and the script reported it as blocked (exit code 3). The Robolectric check of the generated screen is blocked for the same reason.

Not tested: a GitHub Actions run of the pilot, any device or emulator, Java 17, Windows or macOS.

## Roadmap after the research plans (planning only)
The tasks of MOBILE_PLAN, DESKTOP_RESEARCH_PLAN, MODDING_RESEARCH_PLAN, GRAPHICS_RESEARCH_PLAN and CLOUD_RESEARCH_PLAN are in docs/roadmap.json. Each note names its plan section. No task was removed, and finished work keeps its status. Nothing in this list is implemented yet.

| Version | Scope | Needs hardware or access |
|---|---|---|
| 2.5 | Knowledge index per project, queries, context packs with a size budget | nothing |
| 2.6 | Complete desktop flow on an original command-line tool; private artifact manifest, transfer plan and resumable local transfer | an isolated environment to run the original; a Windows VM for `oracle-vm` |
| 2.7 | Android: native libraries, several screens, Robolectric; manual checks on free runners, context pack export | virtualization for the emulator |
| 2.8 | Mods: game profile, real loaders, conflicts, ModScout; S3 transfer against a fake server | Unity or Unreal project; Nexus key for the live retest |
| 2.9 | Textures and frame metrics; job limits and an optional GPU worker, tested on a CPU | a GPU and Windows only for real captures and speed tests |

Cloud work starts free and offline. No account, credential, paid service or upload was set up. `storage-live` and `texture-gpu` stay blocked until the owner chooses a provider and a spending limit, or has a supported GPU.

The plan names "Mobile 2.5" and "Mobile 2.6" are sections of that plan, not versions of the engine.

## v2.3 and v2.4 — review completed
- PR #26 was reviewed by GPT and merged into main as 1259608. GPT checked the fixes by reading the code and ran the suite independently on Python 3.12: 306 tests found, 290 passed, 16 optional skips, no failures. GPT did not rerun the Gradle pilot or the BepInEx loader comparison; those results remain Claude's.
- Android pilot in GitHub Actions: [run 52217144755](https://github.com/reverseai001/reverseforge-ai/actions/runs/52217144755) on 1259608 passed, started by hand. It used an empty Gradle cache, Java 17 and Gradle 8.14.3: 31 Android tests, 9 of 9 examples, 13 checks, wrong logic and wrong APK rejected. This settles the empty-cache and Java 17 gaps from the local runs.
- Still not tested: the generated screen, any device or emulator, Windows and macOS.

## 2.5.0 — knowledge index and context packs (local checks only, awaiting review)
Implemented:
- `knowledge-import`, `-rebuild`, `-status`, `-search`, `-show`, `-neighbors` and `-pack`, with one private SQLite index for each project and binary. See docs/KNOWLEDGE.md.
- `prepare` can take a selection of functions and a size limit. Packs reuse it, so sessions and proposals work on them. Normal packets are unchanged.
- Repeated imports and repeated pack requests are recognized and reused.

Tested:
- `tests/test_v25.py`: project and binary mix-ups, damaged and edited indexes, interrupted imports, changed runs, cycles, size limits and cache checks, all offline.
- `scripts/verify-knowledge.py` with real Ghidra 12.2 on one original program and eight questions written beforehand. With symbols, packs held all 34 needed functions in 4.4 kB on average; the packet with all functions needs 88.2 kB, or 65.9 kB without indentation. Without symbols they held 25 of 34 in 13.0 kB, and only 4 of 8 questions were complete.

Fixed after the first review (PR #28):
- GPT found that an edited pack with a new `packet_id`, or a pack whose run had changed, was still returned from the cache. Both were reproduced and fixed: each request rebuilds the packet from the checked run and compares every file. The selection no longer depends on the stored index, symlinks are refused, and answers from the index are labeled.
- Eight regression tests were added. Before the fix, seven of them failed; the eighth holds the hashes of an ordinary v2.4 packet, which did not change. The measured packs kept their contents and sizes.

Not tested: a large or third-party program, the new workflow, and whether an agent answers better with a pack.

Planned only: everything else in docs/ROADMAP.md. No paid service was enabled.

## v2.5 — review completed
- PR #28 was reviewed by GPT and merged into main as 5750f88. GPT reproduced both cache problems, confirmed the fixes and ran the suite: 330 tests, 314 passed, 16 optional skips, no failures. GPT did not rerun the Ghidra measurement.
- `v25-knowledge-smoke.yml` on main passed: [run 52219434379](https://github.com/reverseai001/reverseforge-ai/actions/runs/52219434379), 24 tests and the measurement with Ghidra 12.2. Without symbols it included 24 of 34 needed functions, one fewer than locally, with another compiler version.

## 2.6.0 — desktop flow and private artifacts
Implemented:
- `desktop-route`, `desktop-cases-split`, `desktop-spec-init`, `-spec-check`, `desktop-brief`, `desktop-verify` and `desktop-tasks`. See docs/DESKTOP.md.
- Ghidra export: up to 5,000 functions instead of 500, strings and functions in tables, and functions that are only used through their address. Before this, `main` of a stripped Linux program was missing from the evidence.
- Context packs also add direct callers by default. This makes packs larger; `--direction callees` gives the old selection. One v2.5 test now asks for it explicitly.
- `artifact-add`, `artifact-list`, `transfer-plan`, `transfer-run` and `transfer-fetch`: a private register and resumable copies to a private folder. No network code. See docs/ARTIFACTS.md.

Tested:
- 359 tests on Python 3.11, 3.12 and 3.13, offline.
- [Run 52223197653](https://github.com/reverseai001/reverseforge-ai/actions/runs/52223197653) on the v2.6 branch: four builds of one original program went through the whole flow. The originals ran on Linux and on a hosted Windows runner, the new program ran in containers. All 34 cases matched, and a deliberately wrong rule was found each time.
- Context packs on a second program: 38 of 38 needed functions with symbols, 32 of 38 without them on Linux. The table and its limits are in docs/KNOWLEDGE.md.

Fixed after the first review (PR #30):
- GPT found that a linked `receipts` folder let a receipt be written outside the store, and that a plan could copy more than its limit when a stored file had disappeared. Both were reproduced and fixed. The whole store is checked for links before anything is written, and files, sizes, limit and free space are checked again when the plan runs.
- Every field of a plan and every path in the register is checked. `artifact-list` no longer reports `ok` when a file is missing or when nothing was read.
- Six regression tests were added. All six failed before the fix.
- The first cloud run after the fix failed in the measurement script, because two first starts of Ghidra competed for its settings folder. The first start now runs alone, and [run 52225343247](https://github.com/reverseai001/reverseforge-ai/actions/runs/52225343247) passed in all four jobs with the same results as before.

Not tested: third-party or large programs, programs with windows or files, a new program written by someone who had not seen the original, transfers of many gigabytes, and `desktop-route` on real Go, Rust, Qt, Electron or installer files. Its tests use small handmade files.

Planned only: remote storage, cloud workers and everything else in docs/ROADMAP.md. No paid service was enabled.

## v2.6 — review completed
- PR #30 was reviewed by GPT, approved at a1f10ec and merged into main as 944da77 at the owner's request. GPT checked the fixes by reading the code and confirmed the cloud run. It did not rerun the tests, Ghidra or Docker; those results remain Claude's.

## 2.7.0 — hybrid foundations (review completed, PR #31)
The owner set a new direction: cloud, local and hybrid modes, Google Drive as permanent storage, and a desktop app later. The plan, checked limits of the Google services and the order of work are in docs/HYBRID_PLAN.md. The roadmap got 25 new tasks, including the proposals of issue #29. No task was removed. This version is step A.

Implemented:
- Jobs, a private queue and workers: `capabilities`, `job-submit`, `job-list`, `job-show`, `job-route`, `job-cancel`, `job-retry`, `worker-run`. See docs/JOBS.md.
- One contract for storage providers. The folder store was moved behind it, without a change in behavior.
- Windows: project commands could not start there, because the lock used a Linux module. The first run on Windows also found short folder names taken for places outside the project, files written with other line ends than the ones that were hashed, a class path check that refused every drive letter, damaged PDB files that stayed open, and the wrong Ghidra start file. All are fixed.

Tested on real computers ([run 52234581993](https://github.com/reverseai001/reverseforge-ai/actions/runs/52234581993), started by hand):
- 407 tests on hosted Linux and hosted Windows Server; 13 and 27 were skipped, mostly because a compiler or tool is missing. Also on Python 3.11, 3.12 and 3.13 locally.
- `scripts/verify-jobs.py` on both systems with real Ghidra 12.2 and an original program. A worker was killed while Ghidra ran, and a second worker finished the same job. Its result went into the knowledge index. The Windows computer stood in for the owner's.
- The desktop flow and the context pack measurement of v2.6 gave the same results as before ([run 52231947777](https://github.com/reverseai001/reverseforge-ai/actions/runs/52231947777)).

Fixed after the first review (PR #31):
- GPT showed that a cancelled job could still be published, that a worker could renew or use a lease that had already ended, and that an incomplete result was accepted after a crash. All three were reproduced and fixed inside the transaction of the queue or in the full check of a result.
- A job process now runs only the job it was started for, and long final checks keep the lease and notice a cancellation.
- Windows junctions are refused like symlinks in private folders.
- Eleven tests were added, one of them for real Windows junctions. That one also showed that a linked job folder stopped the whole worker; now only that job fails.

Tested with recorded answers or stand-ins only:
- GPU detection and every verdict of `--probe-gpu`. No NVIDIA card was available.
- Routing to a worker with enough GPU memory.

Needs the owner's RTX 5070: any statement that PyTorch, CUDA or a texture model works on that card, and its speed.
Needs credentials: Google Drive, Google Cloud, Gemini and the live Nexus retest.
Not tested: Windows 10 or 11 on a personal computer, a full disk during a job, and many workers on one queue.

Not done yet: Google Drive, credentials, a queue shared by cloud and local workers, GPU jobs, the Studio and MCP. No account was used, no credential was requested and nothing was provisioned.
- Next: review, then `credentials` and `drive-provider` (steps B and C) against a fake server.

## 2.8.0 — Google Drive, credentials and cache (review completed, PR #32)
Steps B and C of docs/HYBRID_PLAN.md.

Implemented:
- Google Drive as a store: `drive-connect`, `drive-status`, `drive-disconnect`, and `gdrive:` in the transfer commands. Scope `drive.file` only, one folder that the owner selects, one subfolder for each project. An own folder is used only on request. See docs/DRIVE.md.
- Credentials: `credential-list`, `credential-set`, `credential-delete`, `credential-check` for Gemini, Nexus and GitHub. They are kept in Windows Credential Manager or the Linux keyring. `mod-scout` can use the saved Nexus key.
- `cache-clean` removes fetched copies and job results after the stored copy was checked. `transfer-fetch` can pause and has a default place.
- Steps for the owner in docs/CONFIGURACAO.md, and a pilot with random data in `scripts/drive-pilot.py`.

Tested on real computers ([run 52241058388](https://github.com/reverseai001/reverseforge-ai/actions/runs/52241058388), started by hand):
- 464 tests on hosted Linux and hosted Windows Server; 15 and 29 were skipped, mostly because a compiler or tool is missing. Also on Python 3.11, 3.12 and 3.13 locally.
- Saving, reading and deleting a test value in the real Windows Credential Manager and in a real GNOME keyring (`scripts/verify-keyring.sh`).
- An encrypted request to the real Drive API without a sign-in, which was refused as expected (401).
- The job pilot with real Ghidra on both systems, and the desktop flow of v2.6 with the same results ([run 52236490077](https://github.com/reverseai001/reverseforge-ai/actions/runs/52236490077)).

Fixed after the first review (PR #32):
- GPT showed that `cache-clean` could remove a file that a new job had just begun to need, and that a wrong checksum after a replaced manifest deleted the older file in Drive. Both were reproduced with tests first.
- The last look and the removal now happen inside the transaction of the queue, and a job is queued or repeated only if its files are here.
- Manifests and receipts are versions that are never replaced. After a failed check, only a file with the random mark of that same upload is removed.
- An unfinished upload counts only for the same store and folder, and a finished one only if the file is still in its place. Google cannot have more than was sent.
- Eleven tests were added.

Simulated only: everything about Google. `tests/fake_google.py` stands in for the sign-in and the Drive API and was written from Google's documentation. It cannot show how the real service behaves.
Needs the owner's sign-in: whether `drive.file` on the picked folder allows subfolders there, real speed, real limits, and the pilot.
Needs the owner's keys: `credential-check` against Gemini, Nexus and GitHub. Tested with recorded answers.
Not tested: files of many gigabytes, a full disk during a download, two computers on one project.
- Next: review and the real pilot. Then step D, workers for Windows and cloud, and step E, the shared queue.

## 2.8.1 — ready for the first real use of Google Drive (awaiting review)
- GPT showed that a stored copy still counted as intact when it had been moved or renamed in Drive after the listing. `cache-clean` now also checks its name, folder and mark at that moment. Reproduced with a test first.
- The pilot also checks that the project folder is inside the selected folder and that the manifest can be read. A failed cleanup no longer hides the reason of a failure.
- docs/CONFIGURACAO.md has the preparation on Windows and what to do about each expected error.
- 465 tests on hosted Linux and Windows ([run 52242481198](https://github.com/reverseai001/reverseforge-ai/actions/runs/52242481198), started by hand); 15 and 29 were skipped.
- Still simulated only. The sign-in and the pilot need the owner: `drive-live`.
- Next: the pilot by the owner, then steps D and E.

## 2.8.2 — setup of workers and a queue shared through Google Drive
- **Step D:** `scripts/setup-worker.py` prepares Windows or Linux in one folder: JDK 25, Ghidra 12.2 with pinned hashes, and a Python environment. No administrator, service or automatic start. `scripts/worker.Dockerfile` is the same as a container.
- **Step E:** `--shared` uses a queue in the connected Drive. Each attempt and each outcome has one file ID that Google creates only once, so one worker gets a job and a cancelled job gets no result. Firestore is not needed. New: `job-fetch`, `project-rebuild`, `credential-pipe`. See [WORKERS.md](WORKERS.md).
- `scripts/gcp-plan.py` prints the exact resources, estimate and commands for a temporary Google Cloud machine. It runs nothing. **No resource was created.**
- Existing commands keep the local queue unless `--shared` is given.
- [Run 52245471954](https://github.com/reverseai001/reverseforge-ai/actions/runs/52245471954), started by hand: 497 tests on hosted Linux and Windows (15 and 29 skipped). The setup ran from nothing on both, and its Ghidra finished a job after a worker was killed. The container decompiled a program without network.
- Found on hosted Windows: Ghidra 12.2 does not start if the folder of the JDK has a letter like ã. The setup refuses such a folder. Projects may be in one.
- Simulated only: everything with Google Drive. Not tested: Google Cloud, a real Drive account, a Windows 10/11 computer, the RTX 5070.

## 2.8.3 — modes, saved results and a cache limit
- `project-mode` sets CLOUD, LOCAL or HYBRID for a project. `job-start` and `work-here` follow it. Private files stay on this computer in HYBRID unless that is allowed.
- Finished results are copied to the store of the project and checked; then the local cache is brought below its limit. `results-restore` brings them back.
- Workers of the shared queue announce what they can do, so both sides see each other.
- The manifest in Drive keeps files that another computer stored.
- **Pending:** the first real test with Google Drive. On 2026-12-28 the owner finished the settings in Google Cloud (Drive API, desktop client, `drive.file`, test user), but is away from the computer. All Drive tests are still simulated.
- [Run 52251269252](https://github.com/reverseai001/reverseforge-ai/actions/runs/52251269252) on `f7e97b0`: all six jobs passed on hosted Linux and Windows. In review as PR #36, on top of #34 and #33.

## 2.9.0 — enlarging textures (in main)
- New job type `texture-upscale` and the commands `texture-upscale`, `texture-classify` and `texture-models`, see [TEXTURE_UPSCALE.md](TEXTURE_UPSCALE.md). Real-ESRGAN only for colors; own rules for alpha, holes, normal maps and data.
- **Implemented and tested with the real models, on a CPU:** 2 and 4 times, tiles, halved `x4plus`, a job, pinned weights.
- **Simulated only:** out-of-memory errors, choice of tiles from free GPU memory.
- **Not tested:** the RTX 5070, `fp16`, speed. `scripts/verify-upscale.py --device gpu` is ready for the owner. No statement about GPU speed or compatibility is made.
- Found: `x2plus` changes colors and contrast clearly, and its result depends on the tile size. `x4plus` halved was closer to the original in all four checked materials, so it is the default. On these computed materials Lanczos was closer still; the model invents details.

## 2.9.1 — DDS with mipmaps (in main)
- `texture-dds`, `texture-dds-info` and the `format` parameter of `texture-upscale` jobs: BC1, BC3, BC4, BC5, BC7 and uncompressed, see [DDS.md](DDS.md). Mipmaps follow the kind of texture.
- Tested with original textures and two separate decoders. BC7 with etcpak on Linux; texconv runs only on Windows and is checked by the cloud run.
- Not tested: any game or engine, very large files.

## 2.9.2 — frame times from PresentMon (in main)
- `frame-report` and `frame-compare`, see [FRAME_METRICS.md](FRAME_METRICS.md). A difference counts only if at least three runs on each side do not overlap.
- Tested with synthetic files in the three documented column sets. A real capture needs the owner's Windows computer and a game.

## 3.0.0 — ReverseForge Studio (in main)
- A Tauri window in Brazilian Portuguese over the engine, see [STUDIO.md](STUDIO.md): decision between Tauri and PySide6 with measurements, state of each page and the parts. New commands: `studio-engine`, `studio-projects`, `monitor`, `artifact-import`.
- The setup assistant for Windows uses `scripts/setup-worker.py` and shows its plan first.
- **Tested:** 13 checks of the interface in a browser with the real engine and with a stand-in: six window sizes and scales, contrast, keyboard, lost engine, empty and failed answers, text that looks like HTML. The window itself on Linux.
- **Tested on hosted Windows Server** ([run 52263351522](https://github.com/reverseai001/reverseforge-ai/actions/runs/52263351522)): the installer (22 MB, 101 MB installed), and the installed window with its own Python. Its first start took 8 seconds there.
- **Simulated only:** everything about an NVIDIA graphics card in the interface, and Google Drive.
- **Not tested:** a normal Windows 11 computer, an OLED screen, screen readers.
- Found by the hosted Windows run and fixed in 2.9.0: loading NumPy could hang forever while a thread waited on the standard input. All eight jobs of 2.9.0 ([run 52259102184](https://github.com/reverseai001/reverseforge-ai/actions/runs/52259102184)) and 2.9.2 with 2.9.1 ([run 52259104791](https://github.com/reverseai001/reverseforge-ai/actions/runs/52259104791)) then passed on Linux and Windows.
- Open for the owner, as before: real Google Drive, RTX 5070, a real PresentMon capture.

## 3.0.1 — read-only questions through MCP (in main)
- `mcp-allow`, `mcp-deny`, `mcp-list` and `mcp-serve`, see [MCP.md](MCP.md). Four tools read the knowledge index of projects that the owner allowed. No port, no path, no change.
- Tested with the official Python client 2.4.1, in the current protocol and in the older one with `initialize`.
- Not tested: a conversation of a real agent through it.

## 3.0.2 — known jobs through MCP (in main)
- `mcp-allow --jobs TYPE,TYPE` lets an agent queue only those types, with recorded files and checked parameters, see [MCP.md](MCP.md). Only the queue on this computer; the owner starts the worker.
- Tested: a job queued through the server and finished by a real worker process; refused types, files, parameters, cloud mode and a full queue; the official Python client.
- Not tested: a conversation of a real agent through it. Jobs through the shared queue in Google Drive are refused on purpose.
- **Fixed after review:** the limit of 20 waiting jobs could be passed by several agents at once (21 of 20 in a test with 8 processes). Looking and inserting are now one transaction. Two processes could also post the same job twice to the shared queue in Drive; one lock per project folder stops that. Two computers can still do it; then every side picks the same file. `tests/test_races.py` has both, with real processes for the first.

## 3.0.3 — research of existing mods (in main)
- `mod-scout` also searches Thunderstore, reads up to three pages per source and reports rate limits. New: `mod-versions`, the releases of one mod and what they declare about a game version, see [MOD_SCOUT.md](MOD_SCOUT.md).
- Fixed: the GitHub search sorted by date and also matched READMEs, so it returned unrelated repositories. Now the best match comes first.
- Real requests on 2026-12-28: Thunderstore, Modrinth and the GitHub search. **Mock only:** GitHub releases (this environment refused the request), rate limits. **Open:** Nexus with the owner's key.
- The page **Mods & jogos** of the Studio has this search now. Checked with real answers of Thunderstore and GitHub.

## 3.0.4 — Windows junctions (in main)
- Commands that read single files or mod folders now refuse Windows junctions like symlinks: 59 checks in 30 files use the one check that private project folders already used. A test keeps the weaker check out.
- `bepinex-review` no longer walks into a junction on Python before 3.12.

## Owner direction — Agent Workspace and storage policy (planning only)
- 18 tasks added to the roadmap on top of v2.9.2; every prior task, state, owner and dependency preserved. The generated Markdown matches the original renderer. See [AGENT_WORKSPACE_PLAN.md](AGENT_WORKSPACE_PLAN.md).
- Immediate correction: local-only default, manual transfer or explicitly enabled sync retaining local copies; no automatic deletion from Drive or project files. Existing v2.8.3 automatic save/cleanup is recorded above as historical implementation, not owner approval. Implement and regression-test storage-policy and storage-retention before real use.
- Plan official provider integration, interactive chat, manual account profiles, actual quota windows and alerts, bounded autonomy, on-demand dependencies, asset mapping and texture benchmarking. No live credentials, API calls, software installs or cloud provisioned by this planning change.
- Next: preserve pending PRs #33–39; incorporate visual reference #35, merge the planning PR in stack order and implement the storage policy correction first. Drive/GPU pilots still await the owner. Full engine suite not rerun; roadmap validation and regeneration checked.

## 3.0.5 — storage policy and protected files (in main)
- Corrects 2.8.3 as the owner asked, see [STORAGE.md](STORAGE.md). A project is `local-only` until its owner chooses `manual` or `sync-keep-local`. Every upload shows its exact list first and needs the code of that list.
- Nothing is removed by itself, here or in Drive. `cache-clean` lost `--apply`: it now needs the code of a preview, which works once. New: `artifact-pin`. A full disk budget pauses work.
- Projects with older settings start local, with a notice of what was set before.
- The Studio has the policy, the budget and the list before an upload.
- **Tested, with a stand-in for Google Drive:** no request at all in `local-only`, no removal request in a whole working day of a project, stale and reused approvals, files that changed after a preview, damaged copies, pins, older settings. **Not tested:** real Google Drive.
- The two requirements of #40 before real use (`storage-policy`, `storage-retention`) are ready for review. Please do not use 2.8.3 to 3.0.4 with real projects and a connected Drive.
- All 10 hosted jobs passed on Linux and Windows: [run 52266109662](https://github.com/reverseai001/reverseforge-ai/actions/runs/52266109662).
- Two changes of the settings at once no longer undo each other (`tests/test_races.py`).

## Look of the Studio is fixed (in main)
- The owner approved the interface of PR #41 as permanent. The rule is in AGENTS.md, and `studio/tests/visual.test.js` checks it: exact values, the navigation, and pictures of 12 pages.
- The interface of PR #41 itself was checked against the new baseline: the same, except for the new content on two pages. Three small changes made on purpose were all found.
- After review: bright and dark parts that changed places inside of a block were not seen, because only the mean color was compared. Now the pixels count too. No picture of the baseline was changed for this.

## 3.1.0 — Claude Code and Codex as installed programs (in main)
- `reverseforge/agents.py` starts the programs of the makers with the sign-in that they already have, see [AGENTS_STUDIO.md](AGENTS_STUDIO.md). No key or token is read, stored or passed on; a sign-in that is not a subscription is refused before a message is sent.
- Three modes, questions before changes and commands, limits of time and steps, a clean stop, pictures, more accounts in separate folders, official usage numbers. The MCP server can be limited to one project.
- Found with the real Claude Code and fixed: its mode `acceptEdits` also ran a command without a question. The Studio now gives every yes itself.
- **Simulated:** both programs (42 tests). **Real:** Claude Code 2.1.358 on Linux against a stand-in for its service (`studio/tests/real-claude.py`). **Not tested:** any real sign-in, subscription, limit or Codex.
- There is no window for it yet; that is the next change.
- After review: long commands and changes were cut in a question while the yes allowed all of them. Now a question is whole or refused. Also fixed: a wrong answer used up the question; a file that Codex moves out of the folder counted as a change inside; options such as "replace all" were not shown; jobs from Codex were asked without their content. A decision could be missing in the list when the program ended at once. Six new tests fail with the old code. Second review: the end of an answer was told while the program was still ending, and a Codex that did not answer held a stop for up to a minute; both are fixed and tested. On Windows, a helper could outlive a program that ended by itself: each program now starts inside a Windows job object, which ends as a whole, also if the engine itself ends. A browser that a sign-in opened stays open. Windows also refused to replace a small file of the project while another part read it, which could make a change fail now and then; reading and writing now wait for each other for a moment. Still simulated for Codex.

## 3.1.1 — chat with Claude Code and Codex in the Studio (in main)
- New page **Chat com IA**, made of the existing parts: text as it is written, history per project, attachments, model and effort, stop and go on, cards that ask before a change or a command, and the files that the agent wrote. See [AGENTS_STUDIO.md](AGENTS_STUDIO.md).
- Nothing goes to a provider before the person allowed it for the project. An official sign-in can be started from the page.
- The look of the other 12 pages is unchanged; the visual tests found and stopped one accidental change. The chat page is a new picture in the baseline.
- **Simulated:** both agents are stand-ins in all tests of the page and of the conversations. **Not tested:** real accounts and answers.
- Open: accounts page, usage of the subscription, jobs that an agent may queue, longer autonomous work.
- After review: taking back the permission now stops a running answer, also in another window; attached text is copied anew and checked by SHA-256 for each message, after the turn is reserved; a question shows every line. Found on the way: a message sent right after a change of the permissions could run with the older ones. All four are reproduced by tests that fail with the old code. Second review: another window could change the settings while the files of a message were prepared; the end of an answer was reported without being confirmed; a new permission right after taking it back could revive an older answer. All three are fixed, with tests for a Codex that hangs. Third review: a full disk at the end of an answer kept the conversation and its account busy. Now the locks are always given back, the page says that the answer was not saved completely, and what is missing is kept in the window and saved before the next message or when it closes. **Simulated:** the full disk is injected, in the middle of a line and for both agents. No picture of the 12 existing pages changed.

## 3.1.2 — accounts, usage and jobs of agents (in main)
- New page **Contas de IA**: official sign-in and sign-out, more accounts in separate folders, and the five-hour and weekly windows as far as the program tells them, with source, time and reset. Nothing is estimated and no account changes by itself.
- In a chat, the person chooses the types of job that an agent may queue through MCP. The autonomous mode can queue them without a question only if that is chosen too. Never through Google Drive or a cloud worker.
- **Simulated:** both programs. **Not tested:** real accounts and their limits.
- Open: `agent-autonomy` has limits, permissions and a stop, but not yet several agents that plan, build and review in turns.
- After review: signing in, signing out, forgetting and answering now exclude each other for each account, also between two windows; usage belongs to who was signed in; a limit ends with its window; a job needs the same permission with Claude Code and Codex. Seven of the eight new tests in `tests/test_v312.py` fail with the old code; the eighth guards the change of 3.1.0. Second review: an account was free while the program of an answer was still ending; numbers of two accounts without a name could be mixed; usage that came after a sign-out was still shown. All three are fixed and tested with the real order of events held back.
- The owner approved the two new pages as part of the permanent look on 2026-12-28.
- **First real result on the owner's RTX 5070 (2026-12-28, from a screenshot of the output):** `capabilities --probe-gpu` of 2.8.0 on Windows with Python 3.11.9, PyTorch 2.9.1+cu128 and driver 621.47. A matrix product and a convolution on the card match the CPU; `bf16` is there. This validates detection and basic calculation, not the texture models, their speed, memory or `fp16`. PyTorch 2.9.1 is newer than the pinned 2.8.0; the real models pass `verify-upscale.py --device cpu` with it on Linux.
- **Real, later the same day, `verify-upscale.py --device gpu` on that card:** `x2plus` enlarged 512 to 1024 pixels in 0.4 s with a peak of 1.94 GiB; the card differs from the CPU by at most 2 of 255; `fp16` took 0.2 s with a mean difference of 0.085. Then the check itself stopped: it allowed 1.2 GiB to force a lack of memory, and the model needed less. It now allows less until that happens, and still fails if it never does. The correlation with the original was 0.966 and steps at tile borders 1.03. NumPy 2.3.5 in that environment conflicts with an OpenCV 4.12 of the owner, which needs less than 2.3; with NumPy 2.2.6, Pillow 12.0.0 and that OpenCV, the models give the same numbers on a CPU. **Still open on the card:** that recovery, both runs of `x4plus`, a job, and `UPSCALE_OK (gpu)`.
- A second Studio did not notice that the first one signed out: it kept the old state for up to a minute, and an answer on the way could bring the old numbers back. Now both notice, also a page that is only open. Tested with two engines as separate programs. **Prepared, not run:** `scripts/agents-pilot.py` for the real programs, and [TESTES_REAIS.md](TESTES_REAIS.md) with all real tests for 20 to 30 GB of free space.

## Integration of 2.8.1 to 3.1.2 (2026-12-28)
- The owner asked for the integration after the last fix was checked. PRs #33, #34, #36 to #39 and #41 to #50 are in `main`, in order, with merge commits. #35 (reference pictures) and #40 (plan) stay open.
- `main` at `9bbde5e` has exactly the files of `f771c6b`, where all ten hosted jobs passed ([run 52360415311](https://github.com/reverseai001/reverseforge-ai/actions/runs/52360415311)). The Windows installer of that run has the SHA-256 `3e6b82135b0c8bd3dc7dd187adb514a1749752537ee265623b6146784721a56f` and is kept until 2027-01-04.
- The reviewer had not yet looked at the last fix (locks after a full disk, in #49 and #50) when it was integrated. That review is still welcome; findings go into a new PR.
- **Still untested for real:** the installer on a normal Windows 11, real answers and limits of Claude Code and Codex, Google Drive. The steps are in docs/TESTES_REAIS.md. (The texture check on the RTX 5070 was still open at that time; see the next section.)

## The texture models on the RTX 5070 (2026-12-28, real)
The owner ran `scripts/verify-upscale.py --device gpu --authorized` to its end: **`UPSCALE_OK (gpu)`**. Reported by the owner, not repeated by an agent.
- **Computer:** Windows 11 x64, GeForce RTX 5070 with 12 GB, driver 621.47, about 32 GB of memory, 12 logical processors. Python 3.11.9, PyTorch 2.9.1+cu128, Torchvision 0.24.1+cu128, NumPy 2.2.6, Spandrel 0.4.1. `pip check`: no broken requirements.

| Model, scale | Size | `fp32` | `fp16` | Peak memory |
| --- | --- | --- | --- | --- |
| `x2plus`, 2x | 512 to 1024 | 0.4 s | 0.2 s | 1.94 GiB |
| `x4plus`, 2x | 512 to 1024 | 1.2 s | 0.5 s | 6.20 GiB |
| `x4plus`, 4x | 512 to 2048 | 2.1 s | 0.7 s | 5.26 GiB |

- **Validated on the card:** the results agree with the CPU, smaller tiles and batches when memory is short, recovery after a lack of memory, and a whole job with a real model.
- **Not validated by this:** textures of a real project or game, large batches, looks, long runs, and work while a game uses the card. The pictures of the check are computed. These belong to `texture-game-validation`, `texture-model-benchmark` and `texture-sample-review`.
- The environment is complete. PyTorch does not have to be installed again, and the CUDA Toolkit is not needed: PyTorch brings its own CUDA libraries.

## Continuation after 3.1.2
- `main` at `9bbde5e`: all ten hosted jobs passed ([run 52362188551](https://github.com/reverseai001/reverseforge-ai/actions/runs/52362188551)). There is no review finding after the last fix of #49 and #50.
- The changes of the plan PR #40 are already in `main`, commit by commit. #35 stays as the visual reference.
- Roadmap: no task was removed. Tasks whose code is in `main` and does not wait for a real test are `done`. What waits for the real Google Drive, a real account of an agent or a game stays in `review` or `blocked`. New: `cloud-provision`, `cloud-watch`, `gpu-remote`, `agent-teams`, `agent-shared-context`, `tool-needs`, `texture-request`.
- **Next:** `cloud-provision` and `cloud-watch`, then `agent-teams`, then `tool-needs` and `tool-manager`. The owner tests the installer, the accounts and Google Drive meanwhile.

## 3.2.0 — temporary workers in Google Cloud (simulated only, awaiting review)
**No resource was created and no real account was used.** The first real run is `gcp-pilot`, after the owner approves the exact list.
- `cloud-plan`, `cloud-create`, `cloud-status`, `cloud-log`, `cloud-remove`, `cloud-limit`, and the same in the Studio page Workers, with its existing parts. A code stands for exactly one list. gcloud gets fixed arguments, never a shell or text from outside. The Drive connection goes through standard input.
- A creation that stops can be continued: each part is looked for first. An error is never taken for "not there". A removal looks again and says `incomplete` if a part is left or cannot be checked.
- The machine deletes itself after 15 minutes without a job and after any failure of its start. Google deletes it at the fixed end if that does not work. Before, an idle machine stayed on until its end.
- Workers write `Andamento.txt` in the project's Drive folder. A worker first takes jobs that no other active worker could do.
- The engine stops planning above a limit of the owner, counted from estimates. It is not a limit of the bill.
- **Tested:** `tests/test_v320.py` with a `gcloud` stand-in that is started as a program (on Windows as `gcloud.cmd`), and the whole way in the Studio window. `scripts/verify-gcloud.py` checked all 19 commands with the static checker of Google Cloud CLI 594, without an account.
- **Not tested:** real permissions, the deletion by the machine itself, the time of the installation there, prices on a bill.

## 3.3.0 — several agents on one task (stand-ins only, awaiting review)
**Not tested with the real Claude Code or Codex and no real account.** See docs/AGENT_TEAMS.md (Portuguese).
- Page **Equipe de IA**: plan, build, review and check in turns, with limits of rounds and time. The person agrees to the plan and decides on the result. One agent writes; the others cannot change files, run commands or queue jobs (`reader` in `chats.py`).
- A review counts for exact bytes: the list with SHA-256 is compared after the review and before the files enter the project. Only an exact last line is a verdict; anything else pauses.
- At the limit of a subscription the task waits. Another account is only chosen by hand and gets the files made so far.
- Notes of a project: agents propose, the person accepts, new conversations get the accepted ones as data. Also `note-list`, `note-add`, `note-decide` and the MCP tool `notes`.
- Text files attached for Codex without commands are now part of the message, next to the copy in its folder: Codex then has no tool to read files (inferred from its documented tools, not seen with the real program).
- **Tested:** `tests/test_v330.py` and one whole task in the Studio window, both with stand-ins.

## Real tests of the owner with the installed Studio 3.1.2 (2026-12-28)
Reported by the owner, not repeated by an agent.
- **Works on a normal Windows 11:** the installer, all 14 pages, the engine, live values of CPU, GPU, VRAM, RAM, temperature and disk, a new local project, and the window "Preparar este computador".
- **Problems found:** the window offered another 7 GB although a complete environment was there; "Testar agora" said that PyTorch is not in this engine; Texturas IA reported `torch` and `spandrel` as missing; imported textures cannot be removed; the choice of the device does not explain itself; Claude Code and Codex are shown as not installed; Google Drive needs the command line; several pages still name commands.
- **Cause of the first three:** the installed Studio has its own Python 3.13, and 3.1.2 looked for packages only there and in `ReverseForge/venv`.

## 3.4.0 — what a task needs, and environments that are already there (awaiting review, on top of 3.3.0)
- "Preparar este computador" shows for each task what is needed, what is there, sizes and free space, and installs only the rest after approval of the exact list. Commands: `tools-needs`, `tools-install`, `tools-check`, `tools-environments`, `tools-use`. See docs/FERRAMENTAS.md (Portuguese).
- **The engine keeps its own Python; jobs and the GPU test run in the environment that the person chose.** It is checked with a real calculation and never changed. `place()` in `main.rs` therefore stays as it is.
- Found while preparing the owner's case, all fixed with tests:
  - The owner's `venv-texturas` was made with `--system-site-packages`, and its PyTorch is in the Python that made it. The first version read only the folder of the environment and would not have offered it.
  - A worker started by the Studio never tested the card, so a job for the GPU waited forever, with any environment. Now it tests, and the plan of a job does too.
  - A running worker kept the old Python after another one was chosen. Now it finishes its job and goes on with the new one.
- The button that changed 3.2% of the picture of Texturas IA is gone. No reference picture changed.
- **Tested:** `tests/test_v340.py`, the window with a stand-in for the owner's computer, and here on Linux a whole job: engine without PyTorch, a chosen environment with PyTorch 2.9.1 on a CPU, real `x2plus`. Also an engine on Python 3.13 with a worker on 3.11.
- **Not tested:** the owner's environment and card through the installed Studio. That is the next real test.
- **#54:** its last hosted failure was the compiler of the demo comparison, stopped after 20 seconds on a cold Windows machine. It now gets 90, and the test shows the reason.
- **Next:** removal of imported files and the choice of CPU or GPU, then assistants for Claude Code, Codex and Google Drive.

## 3.4.1 — the divider of the texture comparison (awaiting review, on top of 3.4.0)
Found by the owner in the real test on Windows: after zooming in, the divider was stuck until "Ajustar" was pressed. Reproduced here with a real mouse.
- **Cause 1:** the sign on the handle was text that could be selected, by a double click or by a drag that ended outside. The next drag then became a drag of the browser, which took the pointer away: the divider stopped after one step. Pressing "Ajustar" only helped because a click there ends the selection. The zoom itself was not the reason.
- **Cause 2:** only the round handle, 34 pixels, moved the divider. A drag on the line moved the picture.
- **Now:** the divider and the picture have separate drags; the whole line can be taken; nothing in the view can be selected; the position is measured without the border and from the point where the divider was taken. The canvas has whole pixels at 125% of Windows. Nothing looks different: no reference picture changed.
- **Tested** in a browser at fit, 100%, 200% and 400%, at 100% and 125% of the system: 0 to 100%, the line and the handle, with selected text, panning without moving the divider, zoom without moving it, and both sides aligned. The test fails with the old code. **Not tested:** the installed window on the owner's computer.

## 3.5.0 — files, results and the device (awaiting review, on top of 3.4.1)
Asked by the owner after the real test on Windows.
- **Remove imported files:** trash can, right click, the key Delete, one or all selected, on Texturas IA, Engenharia reversa, Android, Gráficos & GPU and in the page of a project. The engine first shows the exact list and what stays and why; only that list can be approved. Only copies inside `inputs/` go away. The file they came from is unknown to the engine. A copy in a store stays, and so does its entry.
- **Not removed:** files that a waiting or running job reads, pinned files, files with a date, records of tasks, files recorded where they were (`artifact-add`), and files that were changed.
- **Results:** open the file, show it in the Explorer, copy its full path, copy out one or all, remove a whole result. Name, size in pixels, format, bytes and path are shown. In Texturas IA, in every job of the queue and in Builds & releases. The paths come from the records of the engine; the window cannot name a path itself. Programs are never opened, only pictures and text.
- **After a removal,** the job stays in the history as "Resultado excluído" and can be made again. If another result has the same content, the register points there. A single file of a result cannot be removed, because the record of the result covers all of its files.
- **Device:** Automático, GPU, CPU. The classic method runs on the processor only, and now says so; before, `device=gpu` was accepted there without an effect. A GPU that was asked for is never replaced: the job is refused or fails with the reason. Automático uses the GPU only after a calculation on it was right. The log has a line `device:` with what was asked, what was used and why; the receipt, the comparison and the job show the device that really worked.
- **Commands:** `file-remove`, `result-export`.
- **Tested:** `tests/test_v350.py` (26 tests), 5 new tests of the window with a real browser and the real engine. No reference picture changed. **Simulated:** the GPU, and what Windows does when a file is open. **Not tested:** the Explorer, and the RTX 5070 with this version.

## 3.6.0 — agents can read the project itself (awaiting review, on top of 3.5.0)
Found by the owner with the real Claude Code 2.1.358 on Windows: the chat works, but every question about files, jobs or textures ended with "Nothing is indexed for this project".
- **Cause:** the server for agents knew only the index of analyzed programs. The tools for files and jobs were hidden unless the agent was allowed to queue jobs, and results, logs and workers had no tool.
- **New tools that only read:** `state`, `files`, `jobs`, `results`, `log`, `workers`. See [MCP.md](MCP.md). They read what is recorded; the queue is opened read-only.
- **Permission:** separate from the index. In a conversation it is the mark "Dados do projeto". The earlier permission to send did not name this data, so the person is asked once more, for each project and provider. Teams too. Other MCP clients get it only with `mcp-allow --data`.
- **Isolation:** the server of a conversation serves one project and takes no path. No content of files, no folder and no name of the user is told.
- **Context:** tools that cannot answer are not listed, so the usual conversation about textures pays about the same for its list as before. Numbers in MCP.md.
- **Tested:** `tests/test_v360.py` (16 tests), one new test of the window. Both agents are stand-ins, but they start the real server, which reads a real queue and real results. **Not tested:** the real Claude Code and Codex with these tools.

## 3.7.0 — Builds & releases as a complete page (awaiting review, on top of 3.6.0)
- **Results:** every file that a finished job made, with small picture, name, pixels, format and bytes. Open, find, copy the path, export and remove, for one file or many. Removal takes whole results and shows the list first, as in 3.5.0.
- **Packages:** `reverseforge/packages.py` packs chosen results with `releases.package` or, for large ones, `largefiles.package_parts`. Bytes are compared with the recorded hash first. Checking, copying out and removal are in the window. Textures made with AI need the AI declared. Nothing is published.
- **Job window:** "O que foi pedido" is apart from "Como foi feito" (method, model, device, precision, sizes before and after, duration, all from the receipts). Names are in Portuguese; settings without effect for the method are left out. The log keeps the names of the engine.
- The commands stay under "Opção avançada".
- **Look:** same cards, rows and colors, but the content of this page is new, so 11.4% of its blocks differed from the old reference picture. The owner approved the new page on 2026-12-28, and only the picture "releases" was replaced.
- **Tested:** `tests/test_v370.py` (10 tests) and a test of the window with the real engine on Linux. **Not tested:** the page in the installed window on Windows, and a package in a game.

## 3.8.0 — conversations are managed, accounts have names (awaiting review, on top of 3.7.0)
- **Conversations:** rename, archive, restore, delete for good, search in title and text, filters, and work with many at once. See [AGENTS_STUDIO.md](AGENTS_STUDIO.md).
- **Deleting:** list with sizes first, then approval of exactly this list. Only the history and the attached copies go. Under the lock of the conversation, `thread.json` is renamed first, so no window can start an answer in it. Links are not followed.
- **Names:** every account, also Claude Code and Codex themselves. Sign-in, ID, history, permissions and usage are not touched; a test compares all other files byte by byte.
- **Tested:** `tests/test_v380.py` (12 tests) and two tests of the window with the real engine and stand-ins for both agents, on Linux. **Not tested:** the installed window on Windows and the real agents.

## Later real tests of the owner, with the installed engine 3.1.2 and Studio 3.0.0 (reported 2026-12-28)
Reported by the owner, not repeated by an agent. Everything after 3.1.2 is not yet tested installed on that computer.
- **Works:** local project, import of pictures, local worker, Lanczos from 512 to 1024 pixels, texture comparison, everything still there after a restart, the monitor with the RTX 5070, real answers of Claude Code (two Claude Pro accounts) and Codex with subscriptions, sign-in to Google Drive and its free space, the Nexus key in the Windows store with `credential-check nexus` accepted.
- **Did not work:** Claude saw the project, but no files, jobs or results (answered by 3.6.0), and the Nexus search found nothing although mods exist (answered by 3.9.0).
- **Still open for the owner:** Real-ESRGAN on the RTX 5070 through the current Studio (the check of PR #52 was the models alone), decompilation through the Studio, real transfers with Google Drive, real agents working together, and the new page of mods.

## 3.9.0 — search of mods with filters (awaiting review, on top of 3.8.0)
Started in `claude/v390-mod-search` by a session that ended at its limit; finished in `claude/wonderful-galileo-402xrb`, which contains it.
- **Cause of the empty Nexus answers:** the old way read only the list of recently updated mods. Now the search of the site itself looks through all mods of the game, without a key. See [MOD_SCOUT.md](MOD_SCOUT.md).
- Five sites at once with filters, orders, pages, pictures, list or cards, kept searches and history. For each site the window says what the site filtered, what only this page saw, and what the site does not tell. CurseForge, mod.io, Steam Workshop and ModDB open in the browser.
- **Found by the live check and fixed:** by relevance, Nexus answers equal questions in two different orders. Page 2 repeated mods, and only 288 of 322 could be reached. Now 322 of 322, each once.
- **One version:** the window and the installer were 3.0.0 in all versions, so Windows and Configurações could not tell them apart. They now carry the version of the engine, and a test keeps it so.
- Tests of the old Nexus way in `test_v14`, `test_v15` and `test_v17` went away with that code; `tests/test_v390.py` covers the new one.
- The hosted job compares the look last, so an open approval no longer hides the installer.
- **Tested:** see [HANDOFF.md](HANDOFF.md) for numbers and runs. **Real:** `scripts/verify-nexus-live.py --others` against all five sites, and the page with the real engine and real answers, on Linux.
- **Not tested:** the page in the installed window on the owner's Windows.
- **Look:** the page is new, so 11.7% of its blocks differed from the old reference picture. The owner approved the new page on 2026-12-28, and only the picture `mods` was replaced.
- New permanent pages: [VISION.md](VISION.md), [FUNCIONALIDADES.md](FUNCIONALIDADES.md), [HANDOFF.md](HANDOFF.md).

## 4.0.0 — Mods & jogos is a workshop (awaiting review, on top of 3.9.0)
- **Asked by the owner:** the automatic search of 4.0 and the first working workshop of 4.2 together. The search of 3.9.0 is unchanged inside *Explorar mods*.
- **Eight sections:** new mod, import, analyse, explore, automatic search, library, tools, tests and compatibility.
- **One flow:** files with permission, goal, analysis, search, recommendation, plan, approval of exactly that plan, a real job, results. State in `private/workshop/W-…/work.json`. See `reverseforge/workshop.py`.
- **Agents have no network.** They name searches, the engine asks the sites, and answers go back as data. A mod may be changed only with an open license or a permission that the person wrote down.
- **Rehearsal:** several mods are installed one after the other into a copy that is thrown away. It compares files. It does not run a game, so it proves no compatibility.
- **Tested:** `tests/test_v400.py` (17 tests) and tests of the window with the real engine, stand-ins for the agents and for the sites. **Not tested:** the installed window on Windows, and the flow with real agents.
- **Look:** the page is new, so 28% of its blocks differed from the old reference picture. The owner approved the new page on 2026-12-28, and only the picture `mods` was replaced.

## 4.1.0 — fewer tokens, and where they go (awaiting review, on top of 4.0.0)
- **Asked by the owner** as a priority, with permanent requirements that are now in [VISION.md](VISION.md). Measurements and limits: [TOKENS.md](TOKENS.md).
- **Found:** nearly all of a first message to Codex is Codex itself. The Studio showed only the last call of Codex, but all calls of Claude; both are sums now.
- **Codex:** the first request with project data went from 38,329 to 25,241 bytes. **Claude** was already small and did not get smaller.
- Profiles, a limit for each answer, use by conversation, account, task and project, warnings, and going on in a new conversation with an extract made here.
- **Found by the regression and fixed:** with a full disk, the new row of tokens kept the end of an answer from being told.
- **Tested:** `tests/test_v410.py` (11 tests), a test of the window, and the real programs against a local stand-in server on Linux. **Not tested:** quality and real tokens with an account, and Windows.

## 4.2.0 — the Studio finds the game (awaiting review, on top of 4.1.0)
- **Asked by the owner** as permanent requirements 1 and 2, and compatibility in four states.
- **Find:** notes of Steam (`libraryfolders.vdf`, `appmanifest_*.acf`), Epic (`.item`), GOG (registry) and Xbox (`.GamingRoot`, `appxmanifest.xml`), or a folder or program that the person picks. `reverseforge/gamefind.py`.
- **Link:** the game stays where it is. `private/games/G-…` holds its record and an index of names, sizes, times, kinds and, for programs and texts, SHA-256 and headers. Only what changed is read again. `reverseforge/games.py`.
- **Version:** store, then program, each statement with its source. The version of the engine is never shown as the version of the game. The person can correct it, and unknown is a valid answer. A later change of build, version or program is told.
- **Agents** search the index and ask for copies with a reason; the person sees each name. They read only texts that came this way.
- **Workshop:** a work can be about a linked game, and the engine picks the files that its areas need.
- **Compatibility:** declared, inferred, unknown, tested. A test of the person counts for the game as it was then. `reverseforge/compat.py`.
- **Tested:** `tests/test_v420.py` (19 tests) with folders of all four stores made by `tests/gamesfake.py`, and one test of the window through the whole flow. **Not tested:** real installations of the stores; that needs the owner's Windows, step 5f of [TESTES_REAIS.md](TESTES_REAIS.md).
- **New permanent requirements** of the owner, 7 to 12 in [VISION.md](VISION.md): diagnostics (4.3) and development that belongs to the project (4.4).

## 4.3.0 — one local log, and help when something fails (awaiting review, on top of 4.2.0)
- **Asked by the owner** as permanent requirement 7.
- **Log:** every process writes its own file below `HOME/logs`: window, engine, workers, setup, cloud, MCP server. A row has time, level, part, event, operation, project, task, duration, error with stack trace, and small facts. Files are cut at 2 MB, the oldest go when all exceed the limit (50 MB, 10 to 1000). Details can be switched on for a while. `reverseforge/diagnostics.py`.
- **Never in it:** parameters, contents of files, prompts and answers. Keys, passwords, tokens, e-mail addresses, the query of an address and the name of the user are hidden before a row is written, and again before it leaves. Python and Rust have the same rules, tested with the same file, `tests/data/redaction.json`.
- **Unexpected ends:** a process holds a lock as long as it lives. A log without an end and with a free lock is a crash, and the next engine keeps a report with the last steps and what Python wrote when it died.
- **Page Diagnóstico:** search, filters, one error with the steps before it, repeated problems, slow operations, limits, folder, copy. An error message of the engine leads to its place in the log.
- **Package:** the parts are made and shown first; the ZIP holds the same bytes. `SUMMARY.md` is for people and agents.
- **Without the engine:** the window keeps its own log and the error output of the engine, which was thrown away until now. The banner, and `reverseforge-studio --diagnostics FOLDER`, make a package with neither Python nor the page. `studio/src-tauri/src/rescue.rs`.
- **Limits:** the hiding uses rules and can miss something, so every part is shown before it is saved. The log of a worker on another computer stays there; here only the outcome of its jobs is seen. A window that dies leaves its log, but no report. GPU, memory and disk are sampled only while the window is open.
- **Tested:** `tests/test_v430.py` (18 tests; processes really die), four Rust tests, one test of the window through the whole flow. The real window on Linux had its engine killed and made the package.

## 4.4.0 — a development that belongs to the project (awaiting review, on top of 4.3.0)
- **Asked by the owner** as permanent requirements 8 to 12. The team of 3.3.0 was extended, not replaced; its older tasks still open.
- **Steps:** the planner can write steps with dependencies, a check and parts. Each is built and reviewed by itself, and a reviewer gets only files that are new or changed since the last approval. Steps can be added, repeated, skipped, or left for later. `reverseforge/teams.py`.
- **Checkpoints:** the state and the files, after each answer, before each risk, and by hand. Each content is stored once, and everything has a SHA-256. A damaged one is told and never used. To restore copies the files into a new conversation and keeps the state of now as a checkpoint. A task whose own state is damaged is recovered from the newest whole one. `reverseforge/checkpoints.py`.
- **Control:** pause after the answer that is being written, stop at once, go on, hand over one step or everything. The next agent starts its own conversation with the goal, the plan, what was approved, tests, remarks and a copy of the files. No login and no session is copied.
- **Same file twice:** each agent writes only in its own folder. If two tasks made the same file differently, the later one cannot enter the project until the builder joined them, with a new review, or the person keeps both. On Linux, a program that outlives a killed engine keeps the lock of its conversation; on Windows it ends with the engine.
- **Limits:** a warning and a stop, in percent, from the numbers that the programs tell anyway. A team pauses between two answers with a checkpoint. Going on needs a yes, and no account is ever changed by itself. `reverseforge/quota.py`.
- **Dashboard:** "Abrir painel" in Equipe de IA. Progress is the number of approved steps; there is no percentage. `studio/ui/develop.js`.
- **Limits of this version:** one agent works at a time. Tests are what the agents tell. After the renewal of a subscription the person goes on by hand. The workshop has its own flow and starts a team at its end.
- **Tested:** `tests/test_v440.py` (25 tests; an engine is really killed) and one test of the window through the whole flow, with stand-ins for the two agents. **Not tested:** the real Claude Code and Codex in a handover, and a real limit; step 5h of [TESTES_REAIS.md](TESTES_REAIS.md).

### Final validation of 4.4.0 (2026-12-29)
Commit `1d2145ec87af4f548978ae195a477d22e93e5588`, [run 52416435588](https://github.com/reverseai001/reverseforge-ai/actions/runs/52416435588): 10 of 10 jobs passed on Linux and Windows, with 942 engine tests on each. On Windows the installer was built, installed and opened, the engine killed, and the package made without it. Locally on Linux: 942 engine tests (9 skipped), 49 of the window, 14 pages compared.

What failed on the way, and why:

| Run | Failure | Cause and correction |
| --- | --- | --- |
| 52408797074 (`1ccf183`) | Windows: forgetting a game | Windows refuses to rename a folder while an agent reads its index. Now it waits a moment, `48f7517` |
| 52408797074 (`1ccf183`) | Windows: text of a crash | Only the test: Windows words it differently, `6323b69` |
| 52409913775 (`48f7517`) | Linux: number in the menu after a crash | The page asked before the engine had finished looking. Now it waits, `6323b69` |
| 52410870335 (`6323b69`) | Both: which conversations a team still needs | Teams of older versions have no list of earlier conversations, `e05da45` |
| 52412008213 (`e05da45`) | Both: length of the start prompt for an agent | It named every task in review, and there were too many. Now 20 and a pointer, `d3899dd` |
| 52413453412 (`d3899dd`) | none, 10 of 10 jobs passed | |

**The intermittent failure** (test of the page Diagnóstico, 1 of 77 local runs) was a real error of the engine, not of the test. To see whether a process lives, its lock is taken for an instant. At the start, the clean-up of the logs and the search for crashes did that at the same moment, so a dead engine could be taken for a living one, and its report came only one start later. A measurement lost a report in 3 of 150 runs before the correction and in none of 1200 after it. Starting a local worker, the setup and work in the cloud had the same weakness: if a page looked at just that moment, they could end without having started. No such case was seen. Both are corrected in `1d2145e`, with tests that fail without the correction. The test of the page then passed 60 of 60 times.

## 4.5.0 — final validation (2026-12-29)
Commit `47cce6f80c43d6cec4ad2cc1e008fcf5206f974b`, [run 52430424169](https://github.com/reverseai001/reverseforge-ai/actions/runs/52430424169): 10 of 10 jobs passed on Linux and Windows, the installer included. Installer SHA-256 `b2c2b5852835e1a319251a0287563f383492f98a6f5ec0c1ffdcfa5ef1521071`.

| Run | Failure | Cause and correction |
| --- | --- | --- |
| 52427367607 (`870199d`) | none, 10 of 10 jobs passed | |
| 52428868262 (`e72a08a`) | Windows: a chat that asks before it shares | A message sent right after the permission was taken back was lost, because the window said so before it was ready. A real error, corrected in `47cce6f`; the new test fails with the old code |
| 52430424169 (`47cce6f`) | none, 10 of 10 jobs passed | |

One test of the end of a worker hung once in a local run and never again in 222 tries. The end is now also a flag that the loop reads, not only an interrupt; the cause of that one time is not proven.

## 4.5.0 — from a wish to a built mod (awaiting review, on top of 4.4.0)
Six tasks of the roadmap: `studio-knowledge-import`, `research-wide`, `mod-search-mcp`, `tool-choice`, `direct-development`, `mod-workshop-more`. The jobs, teams, index and search of earlier versions were extended, not replaced.
- **Index:** every finished analysis enters it by itself. The new job `outline` reads classes, members, calls, texts and dependencies of .NET, Java, Android, PE and ELF from their own tables, without another program. `source` adds the code from ILSpy or JADX. `reverseforge/outline.py`, `knowledge.py`.
- **Search:** mods, projects, packages, documentation, answers and known problems, each with its terms of use. Answers are kept in the project and shared by the person and all agents. Agents use the MCP tool `research`; each conversation says off, ask, or by itself. `reverseforge/research.py`, [MOD_SCOUT.md](MOD_SCOUT.md).
- **Choice of tools:** rules read the wish, files, engine, computer and earlier results, and give a reason for each tool. What the engine cannot do becomes a search. `reverseforge/choice.py`.
- **Workshop:** direct, search first, or the person searches. An approved plan is carried out in order; it stops when a step needs an answer, and what was done is not repeated. The team gets the results and the template.
- **Build:** the job `compile` for C# mods, against the DLLs of the linked game, with only the compiler. 7z and RAR are opened as a ZIP. Templates for BepInEx 6 (IL2CPP), MelonLoader, Fabric and ReShade. Folders up to 200,000 files. `reverseforge/modbuild.py`, `archives.py`, [MODDING_AND_TOOLS.md](MODDING_AND_TOOLS.md).
- **Limits:** the choice of tools can misunderstand a wish. The map of a native program has no functions; those need Ghidra. Packages from NuGet are not fetched for a build. An agent cannot compile what it writes yet (`team-build`). GitHub, Stack Exchange and others limit questions without an account.
- **Tested with real tools on Linux:** the C# compiler of SDK 8.0.428, ILSpy 9.1.0.7988, JADX 1.5.3, bsdtar 3.7.2 and 7-Zip 23.01, and the search against the real services. **With stand-ins:** the agents, and the game, whose DLLs were compiled for the test. **Not tested:** a real game, a mod running in one, the real agents, and the installed window on the owner's Windows; step 5i of [TESTES_REAIS.md](TESTES_REAIS.md).

## 4.6.0 — integrations, mods in and out of a game, guided repair
Branch `claude/v460-integrations`, on top of 4.5.0. The run on GitHub and the installer are in [HANDOFF.md](HANDOFF.md).
- **Page Integrações e APIs** (`studio-integrations`): add, test, replace and remove the keys of GitHub, Nexus Mods, CurseForge, mod.io, Steam and Gemini, with the official page of each and what the key is for. A key goes once from the window to the engine and into the store of the system; no answer, log or file has it. A test is one free request, only after a click. The limits of GitHub and Nexus are shown as the service tells them. `studio/ui/integrations.js`, `reverseforge/credentials.py`.
- **Three more sources** in the search of mods (`mod-search-sources`), only with a key. `reverseforge/modsearch.py`, [MOD_SCOUT.md](MOD_SCOUT.md).
- **The GitHub token is used now**, in the search of mods, projects and known problems, and only for public repositories.
- **Google Drive in the window** (`studio-drive-setup`): sign-in with the client file and a folder chosen on Google's page, an exact list before each upload, progress, speed, pause and going on after a stop, a failure or a closed Studio, a check of what Google has now, bringing back files that are missing here, the space of ReverseForge apart from the whole account, and disconnecting. One action at a time, in the background of the engine. Nothing in Drive is changed or removed. `reverseforge/moves.py`, `studio/ui/drive.js`, [DRIVE.md](DRIVE.md).
- **Install or update Claude Code and Codex from the window** (`studio-agent-setup`), in Contas de IA and the chat: version, size, address, folders and checksum first, then the maker's own installer, only if it is the approved one. Windows only; other systems get the official command. `reverseforge/agentsetup.py`. **Real check:** the hosted job `agent-setup` installed Claude Code 2.1.358 and Codex 0.180.0 on Windows, and the engine found and read both without a restart ([run](https://github.com/reverseai001/reverseforge-ai/actions/runs/52430996212)). The sign-in was not part of it.
- **Download of mods** (`mod-downloads`) and **library of mods of a project** (`mod-library`): `reverseforge/modlibrary.py`, `studio/ui/library.js`, [MOD_SCOUT.md](MOD_SCOUT.md#files-of-a-found-mod-and-the-library-460). **Real check:** one file each from Modrinth, Thunderstore and GameBanana; the other sites only with stand-ins.
- **A mod in the folder of a game, and out again** (`mod-install`): `reverseforge/modinstall.py`, `studio/ui/installs.js`, [MOD_INSTALL.md](MOD_INSTALL.md). Tested with real files in a folder made for the test, not in a real game.
- **Agents of a team compile what they wrote** (`team-build`): after each answer the engine compiles the C# files of the builder against the DLLs of the linked game and returns the errors before a review. The DLL enters the project with the accepted result, only if it comes from exactly the approved source. On for a team that the workshop starts for a game with C# DLLs, a choice for others. `reverseforge/teams.py`, `reverseforge/modbuild.py`, [AGENT_TEAMS.md](AGENT_TEAMS.md). The compiler in the tests is real, the agents are stand-ins.
- **What is wrong with a mod, before and after a repair** (`mod-repair`): the classes, methods and fields that a .NET mod uses are compared with the libraries of the game as they are now; Harmony targets, missing dependencies, changed files, errors in the log of the loader and captures of PresentMon come along. `reverseforge/modrepair.py`, `reverseforge/dotnet_links.py`. **Real check:** no false finding in 28,465 references of ILSpy's and 28,584 of the C# compiler's own libraries.
- **The guided repair in the window** (`studio/ui/repairs.js`, [MOD_INSTALL.md](MOD_INSTALL.md#repair-a-mod-460)): findings with their evidence, what can be done, the work of the agents, the same check on the new file with what was solved, what stays and what is new, installation with backup, return, and speed. `tests/test_v463.py` and one test of the window with DLLs that the real C# compiler made. **Not tested:** a real mod in a real game.
- **Recording frame times from the window** (issue 67): `reverseforge/framecapture.py`, [FRAME_METRICS.md](FRAME_METRICS.md). `tests/test_v470.py`. PresentMon is a stand-in in the tests, but a real other process; **no real recording was made**.
- **Smaller parts of issue 67:** the last two minutes of CPU, RAM, GPU, VRAM, temperature and power with units; a test of the GPU has a beginning and an end in the log that belong together, with the card, Python, PyTorch and CUDA; an entry that is no error is exported as a record, not as an error; a small picture of a file that was just removed is no warning any more. Downloads, Google Drive, installations and recordings have a row when they begin and one when they end, and a stop by the person is written as a stop, not as a fault.
- **A model stays with its program** (issue 63): a model chosen for Claude Code stayed when the role went to Codex, which does not know it. Now the choice ends with the change of the program, and what the earlier program told about its model is forgotten.
- **An update keeps what is there** (issue 66): `scripts/verify-update.py`. The engines of 3.1.2, 4.4.0 and 4.5.0 made projects, files, a waiting job, accounts, a conversation, a team, a work, notes and limits; the engine of 4.6.0 found all of it and left the files as they were. The job `update` of the checks does the same with two real installers on Windows.
- **Workers and Python 3.11** (issue 65): `filecare.py` had an f-string that only 3.12 can read, so a worker of 3.11 ended before its first job. Testing an environment starts the program in it, a failed start says why and stays in the project (`reverseforge/startup.py`), and the hosted checks run on 3.11 and 3.13, also mixed.
- **Tests of an agent run in the engine** (issue 63): `reverseforge/proof.py`, `proof_run.py`. A copy, one process, no network, no programs, limits, exit code, time and output, after a yes of the person. No round without new evidence: a blocked review and the same objection to unchanged files end in a decision of the person.
- **Teams of one agent, model and effort for each role**, a name that can be changed, a clock without the time that waits for the person, and both versions of a file beside each other.
- **What works and what waits, on every page** (issue 67): `reverseforge/activity.py`, `studio/ui/activity.js`. Real time, a count only where one exists, never a made-up percentage.
- **The delegated search asks the right sources** (issue 64). The title of a shop ("The Elder Scrolls V: Skyrim Special Edition") finds the shorter name of a catalog, and the answer says how it was recognised. One or more sources can be chosen; without a choice all that know the game are asked. Every search tells which sources were consulted, answered in part, failed, were not chosen, need a key or do not know the game. `modsearch.same_game`, `workshop._sites`. **Real check:** the catalogs of Nexus Mods, GameBanana and GitHub with that title.
- **Evidence says what it stands on**: a found mod, a file, the game or an installed mod. A claim about something that is not here is shown as a hypothesis, with what the agent said. Mods for VR or a console are marked, and a mod that names other versions of the game is not the same as nothing found.
- **Mods of a linked game** (`reverseforge/modinventory.py`, `studio/ui/inventory.js`, [MOD_SCOUT.md](MOD_SCOUT.md#mods-that-are-already-in-a-game-460)): Mod Organizer 2 and Vortex, read only. The search marks what is active, disabled or older, and agents get a short list. Tested with files in the form of those programs, **not with a real installation of them**.
- **More engines are recognised in sold games**: packaged Unreal, Creation Engine, REDengine, Source, RE Engine, RAGE, FromSoftware, CryEngine, GameMaker, RPG Maker, Ren'Py. By names of files only.
- **A package is filled in from what the project knows** (issue 68): `reverseforge/packdraft.py`, `packages.py`, `studio/ui/releases.js`, [MOD_RELEASES.md](MOD_RELEASES.md). Name, free version, summary, steps, origin, method, scale and device come from receipts and records, without a model. General use needs no game. Rights, tests and reviews are never filled in, and files without declared rights stay a draft. Review, integrity and export are three states with their own time; a later declaration writes the texts again and leaves the ZIP as it is. The copy is shown first, whole or only the ZIP. `tests/test_v468.py` (8 tests). **Not tested:** the new form on the owner's Windows.
- **The use of tokens stays, without the words** (issue 69): `reverseforge/usagelog.py`, [TOKENS.md](TOKENS.md#the-history-of-the-use-460). By phase, model, agent, task, conversation and day, also of deleted conversations; export as a table; the history can be deleted; a limit for a whole task. **Not measured:** real tokens before and after, which needs the accounts of the owner.
- **Tested for issue 64:** `tests/test_v467.py` (21 tests) and one test of the window that goes from a linked game to a recommendation. Sites are stand-ins there.
- **Tested:** `tests/test_v460.py` (35 tests), `tests/test_v461.py` (10 tests), `tests/test_v462.py` (12 tests), `tests/test_v463.py` (8 tests) and seven tests of the window. Agents and services are stand-ins. Real services answered to false keys: all five that need one refused them. **Not tested:** any real key, a real upload or download with Google Drive, and the page on the owner's Windows.
- The new page has no approved picture; the pages with one did not change beyond the limit.
- **The hosted run [52448272462](https://github.com/reverseai001/reverseforge-ai/actions/runs/52448272462) failed on Windows** in three tests. Two did not stand the load of four modules at once: a fight for one file, and a folder that was removed while its worker still ended. In the third the page of the chat did not show a conversation. A real weakness was found and corrected there: when the list came without a conversation for a moment, the page forgot it and opened an empty one. The screen of that run was not kept, so this is **not proved** to be the cause; a failed test now leaves its screen and its last requests.
- **The final run [52452215545](https://github.com/reverseai001/reverseforge-ai/actions/runs/52452215545) passed in every job** (Linux and Windows, Python 3.11, 3.12 and 3.13, window, look, installer). The run before it, 52450315896, failed in one test of the engine that removed a folder while its own process still ended; only the test was changed. The installer of the final run was put over 4.5.0 in [52453666908](https://github.com/reverseai001/reverseforge-ai/actions/runs/52453666908): projects, files, conversations, team, accounts and settings stayed.

### What the owner saw in 4.4.0 on Windows (29 December 2026)
Reported by the owner, with screenshots, in the issues [63 to 69](https://github.com/reverseai001/reverseforge-ai/issues/66).
| Seen | Result |
| --- | --- |
| Update over the older version | worked, the project stayed |
| Steam and the installed game | recognised |
| Chat with Claude Code and with Codex | worked |
| Manual search on Nexus Mods | worked |
| Diagnosis, export, and the view of changes | worked |
| Package, ZIP and its hashes, single files and the whole package copied to a folder | worked; the hashes of the copied files were not calculated again, and a folder that is already taken was not tried |
| Team with `calculadora.py` | **stopped twice**, because no agent could run the test: issue 63 |
| Worker with Python 3.11 on the RTX 5070 | **did not start**: issue 65 |
| Delegated search for a mod | **asked the wrong sources**: issue 64 |

The three failures are corrected in 4.6.0 with tests. **None of the corrections was seen on the owner's computer yet**, and the RTX 5070 has not enlarged a texture through the Studio.

## 4.7.0 — continuity, backups, clearing and limits
Issues 71, 73 and the first part of 69. All stages wait for the test of the owner.

- **Backup of a whole project** (`project-backup`, `backup-automatic`): `reverseforge/backup.py`, `Backups` in `moves.py`, `studio/ui/backup.js`, [STORAGE.md](STORAGE.md#backup-of-a-whole-project). Versions in a folder or Google Drive, only new contents are copied, restored into another folder with each file checked. Off by itself until the person turns it on. `tests/test_v480.py`.
- **Checkpoint while an agent still writes** (`checkpoint-live`) and **proofs of continuity** (`continuity-proof`): `teams.py`, `checkpoints.py`, `tests/test_v481.py`. An engine that is killed leaves the newest checkpoint, and the task goes on from it, also with another agent, without a step done twice. Text that never arrived and the inner reasoning of a model cannot be brought back.
- **Records, tasks, queue and projects can be cleared** (`lifecycle-logs`, `lifecycle-tasks`, `lifecycle-projects`): `diagnostics.py`, `tidy.py`, `trash.py`, `studio/ui/tidy.js`, [STORAGE.md](STORAGE.md#remove-a-project-a-task-or-a-job). What would go is shown first; results stay unless the person chooses otherwise. `tests/test_v482.py`, `tests/test_v483.py`.
- **Limits of an account say where they come from** (`quota-sources`): `agents.claude_usage`, `quota.told`, `tests/test_v484.py`. Each window has its source, its time, and one state: now, old, over (its reset passed, so the use is unknown) or unknown. Claude Code 2.1.273 or newer is asked with its own `/usage`. The engine looks at the answer: if a model had answered, it never asks that account again. **Real check:** Claude Code 2.1.358 with a false key and a local server answered in 0.1 s with no request to a model and no tokens. **Not tested:** the numbers of a real subscription.
- **Approved pictures of two more pages:** the owner approved the look of **Diagnóstico** and of the panel of a development on 29 December 2026. `studio/tests/visual/diagnostics.webp` and `develop.webp` are new; they always get the same data from `pages.json`. No older picture was replaced. Dialogs and drawers have no picture.
- **Found by the hosted run [52459388654](https://github.com/reverseai001/reverseforge-ai/actions/runs/52459388654) on Windows:** a task that was killed between a checkpoint and the note about it did not name that checkpoint (corrected); a test looked too early (the test waits now); and one test of the window did not reach the page Chat after a click. The last one passed 6 of 6 times here, and its screen shows no cause. A real defect that fits was found: a button that was drawn again between press and release got no click. Now that part of the page waits for the release, with a test that failed before. That this was the cause on Windows is **likely, not proved**.
- **More found by the hosted run [52463407231](https://github.com/reverseai001/reverseforge-ai/actions/runs/52463407231):** in the first five minutes after a computer is turned on, a team did not ask for the limits, because that clock starts with the computer (corrected); a test filled the disk also for the end of a program at the same moment (the test was corrected); the two new pictures did not stand the wider font of the hosted computers (the test keeps the height of those lines now; the pictures did not change).
- **The final run [52464408253](https://github.com/reverseai001/reverseforge-ai/actions/runs/52464408253) passed in every job**, one of them in the second attempt: the C compiler of the hosted Windows did not answer in 30 seconds in the first. The installer was put over 4.6.0 in [52466594922](https://github.com/reverseai001/reverseforge-ai/actions/runs/52466594922).

## 4.8.0 — teams, context, measures, cloud and the window
Issues 63, 69, 67 and 66. All stages wait for the test of the owner.

- **One simple path for a team** (`team-simple`, issue 63): the person writes the goal, and the engine proposes who works, the limits, the number of answers, and what tasks with the same team used in this project, or that there is no measure yet. Plain rules, no model. All choices of before are under "Ajustar". The task shows its way, who is next, the round, the last checkpoint and the last event; the rest of the history is folded. `teams.propose`, `studio/ui/teams.js`, `tests/test_v490.py`. **Not tested:** real accounts, and whether the proposal suits real tasks.
- **A team does not read the same thing twice** (`context-economy`, issue 69): later rounds get only what is new; in doubt everything is sent whole. The same made task with three rounds: 140,150 bytes before, 52,882 after, with the same files at the end; one round: no change. Details in [TOKENS.md](TOKENS.md). The index of files, the paging of answers and the notes of the project were there before and were not made again. `tests/test_v491.py`, `scripts/measure-team.py`. **Not tested:** real models, so neither real tokens nor the quality of a review.
- **What a task really used** (`measure-by-task`, issue 67): time, time of the processors, largest memory, bytes read and written, for the job and everything it started; with a model on the graphics card also the memory that the job took there, and load, memory, power and temperature of the **whole** card, whoever used it. Shown in the task and in Diagnóstico, also for a task that failed. What the computer does not tell is left out. On Windows a job object counts, and its memory is what the programs reserved; on Linux it is `/proc`. A task that ran on another computer has no numbers here. `usage.py`, `tests/test_v492.py`, with a load of known size. **Not tested:** a real NVIDIA card; its numbers in the tests are made up.
- **Size and width of the window** (`studio-scale`): **Configurações → Aparência**, or Ctrl with +, - and 0: 90 to 150%, by the zoom of the web view itself (new command `zoom` in `main.rs`, 0.5 to 2 only), and the full width on large monitors. Without a choice nothing changes, so the approved pictures stay. All pages fit at 960 × 600 and 3440 × 1440. **Not tested:** the zoom in the real window on Windows; the UI test sees that the window is asked for it.
- **Found by the hosted run [52513088581](https://github.com/reverseai001/reverseforge-ai/actions/runs/52513088581):** the tests of `context-economy` compared text with the line ends of Linux and failed on Windows. The program was right; a test with both line ends was added. A UI test needed a finished job that earlier tests had cleaned up. The C compiler of the hosted Windows again did not answer in 30 seconds; the test now waits 120.
- **A conversation of no project** (`agent-general-chat`): **Sem projeto** on the page Chat. The agent works in a folder of its own and gets no file, index, note or queue of any project; permissions, limits and counts are the same, and the yes for a provider is its own. `tests/test_v494.py`, [AGENTS_STUDIO.md](AGENTS_STUDIO.md). **Not tested:** real accounts. **Limit:** not part of a project backup.
- **A cloud worker is explained before it is made** (`cloud-explained`, issue 66): **Planejar worker** shows what is ready and what is missing (mode, Google Drive, gcloud, its sign-in), which waiting tasks such a machine could do and why not, and the estimate for each size and time. It says what Local, Cloud and Hybrid mean, and that the ID of the project in Google Cloud is not Google Drive. **Conferir com o Google** is a click of its own: it reads the project, its billing and the rights, and changes nothing. A right that is not seen is called unknown. `cloud.ready`, `cloud-check`, `tests/test_v493.py`. **Limit:** a worker still needs the version of `main`, which is 3.1.2, so today the check says that the versions differ and nothing can be created. **Not tested:** a real account.
- **A large project and a window at rest** (`studio-large-projects`, issue 69): `scripts/measure-studio.py`, on the same computer before and after, with 5000 files, 600 finished jobs, 80 conversations and 20 teams.

| Measured on Linux with Python 3.13 | Before | After |
| --- | --- | --- |
| `projects.list`, median | 346 ms | 62 ms |
| `files.list`, median | 217 ms | 62 ms |
| Processor of the engine while the window waits | 6.3% of one core | 1.4% |
| Memory of the engine | 43 MB | 42 MB |

  The register of files checked each folder again for each file; now each folder once and each file always, with the same rule. A window that nobody touched for a minute, while nothing works, also asks every 10 seconds instead of 2; that is not in the table. **Not measured:** Windows, and the processor and memory of the window itself.

**Found by the hosted run [52515839547](https://github.com/reverseai001/reverseforge-ai/actions/runs/52515839547), and corrected:**
- On Windows, the list of checkpoints failed once while a checkpoint was being written: a part file got its real name between two looks. The page would have shown an error for a moment; no checkpoint was lost. `evidence.bytes_of` now skips a file that is gone, also for the size of the logs. A test holds this case and fails with the old code.
- A test of the window clicked the activity pill, which held the word "Conversa" at that moment. The program was right; the test now looks inside the page.

**The final run [52517775237](https://github.com/reverseai001/reverseforge-ai/actions/runs/52517775237) passed in every job** (Linux and Windows, Python 3.11, 3.12 and 3.13, window with 77 tests, look, installer). The installer was put over 4.7.0 in [52520513608](https://github.com/reverseai001/reverseforge-ai/actions/runs/52520513608), and nothing was lost. This installer also holds the first stage of 4.9, `tool-registry`.

## 4.9.0 — outside tools, reverse engineering, Android and texture folders step by step
Issues 74 and 72. All stages wait for the test of the owner.

- **One list of the outside tools** (`tool-registry`): `reverseforge/registry.py`, 25 rows that join `capabilities.py`, `needs.py` and the job types: what this engine really does with each, files, license, what it may touch, version, and the newest proof on this computer. Page Workers, **Ver ferramentas**; commands `tools-list` and `tools-try`; methods `tools.registry` and `tools.try`. A proof is a finished job or a real run on a small program of our own whose answer is known (JADX, ILSpy, C# compiler); "told its version" and "was loaded" are shown as less. A proof belongs to one version of the tool. **Real, on Linux:** JADX 1.5.3 and ILSpy 9.1.0.7988 wrote the right source, the compiler of .NET SDK 8.0.428 made a right DLL, Java, CMake and Gradle told their versions. **Not tested:** any of them on Windows through this list; Ghidra, texconv, Visual C++ and the Android SDK have no check of their own. Apktool is listed as known only: nothing uses it.
- **What still named a command is in the window** (`studio-cli-parity`): **Mods & jogos → Biblioteca de mods → Ver quais iniciariam** reads the folders of BepInEx, UE4SS and SKSE in a linked game and says what would start, what would not and why, by the reviews that existed as commands (`modinventory.starts`, method `games.mods-start`). It reads the version of Skyrim from the program and claims nothing without it. **Workers → Mudar limite** sets the limit for the cloud (`cloud.limit`). Builds & releases lost three commands that buttons already did. Only the page Android still shows commands; they go with `android-guided`. **Tested** with DLLs that the real C# compiler made and with folders of our own. **Not tested:** a real game with real mods, and mods that Mod Organizer 2 adds only when it starts the game; the window says the second.
- **Reverse engineering goes step by step** (`reverse-guided`, #74): one card says what a file is, which analyses fit it, with the tool, the reason, what is missing and the progress, and then how to read, note and report (`reverseforge/guide.py`, `studio/ui/guide.js`; methods `guide.steps`, `guide.report`, `knowledge.browse`). It joins what existed: header, choice of tools, registry, queue, index and notes. New: **Ver todos** lists the whole index in pages; **Guardar como evidência** ties an observed, inferred or guessed note to one entry; **Gerar relatório** writes a Markdown file with these kinds apart; **Perguntar a um agente** puts one excerpt of at most 4,000 letters in the text field of the chat, and nothing is sent until the person sends it. What this computer lacks can wait in the queue for another one. **Tested** with own JAR and PE files and a real worker, on Linux. **Not tested:** the owner's own programs, and an answer of a real agent.
- **Android step by step** (`android-guided`, #74): the page Android uses the same steps, and no command is named any more. An `.apks` or `.xapk` is taken apart into files of the project, and the base is named. **Criar um app original** turns the observed and inferred notes about an APK into requirements; functions with examples come from a small form or from an answer of an agent that the person pastes; the logic comes from the specification alone, and the text for the agent does not hold code of the analyzed program. **Gerar projeto** writes the Gradle project; **Compilar e testar** is a job (`android-build`) that builds, runs the examples as tests and checks the APK, after a confirmation that Gradle runs as the user. New: `reverseforge/android_app.py`, `studio/ui/androidapp.js`, `tests/test_v503.py`. Specification, project and build are the ones of 2.4. **Tested** with an own APK and the real engine and worker in the window; the answers of the agent were written by the test. **Not here:** a device or emulator (the page says so), Apktool, and splits joined into one program.
- **Android, found by the real build:** the job process gets only a fixed list of variables, and `ANDROID_HOME` was not in it, so the build of the page failed unless the SDK was in its usual folder. Fixed, with a test that uses the real queue, worker and job process. The run [52521660574](https://github.com/reverseai001/reverseforge-ai/actions/runs/52521660574) then went the whole way of the window with a real SDK and Gradle 8.14.3: notes, app, queue, worker, 9 examples as tests, 13 checks. No device or emulator was used.
- **A whole folder of textures** (`texture-folder`, #72): page Texturas IA, **Usar uma pasta inteira**. The folder is only read, with subfolders, by the Python that does the jobs. Each texture gets a class with its certainty: sure (name and pixels agree, or the person said it), likely (name, format or neighbours) or unknown. Unknown ones are settled as a group, with pictures. The plan shows each group, what stays out and why, and the disk it takes at most. Data and normal maps never go to a model, and a missing model is said, not replaced. New: `reverseforge/texture_sets.py`, `studio/ui/texturesets.js`, `tests/test_v510.py`; command `texture-set`. 3,000 small pictures were read in 3.9 s here, and in 0.3 s the second time.
- **The plan is done as a batch that goes on** (`texture-batch`, #72): job type `texture-set`, `reverseforge/texture_runs.py`, `tests/test_v511.py`. **Fazer uma amostra** makes up to three textures of each group, and the rest gets a time as a range, from results of this computer only; what was not measured is named and not guessed. Every texture is a step: a pause, a crash or a new version goes on after it, with the model even inside a texture; one failure does not stop the others, and only what is missing is made again. A full disk or a folder that went away stops the job. The person chooses CPU or GPU, and the job never exchanges it. **Comparar** shows both sides, and **Copiar para uma pasta** keeps the relative places. **Tested** with computed pictures, a real queue and worker, and a stand-in for the model; `scripts/verify-upscale.py` does the same with the real model. **Not tested:** the RTX of the owner with a folder, a folder of a real game, thousands of large textures.

**Found by the hosted runs of 4.9.0, and corrected:** the look at a texture folder never ended on Windows, because a thread waited for the input while NumPy was loading; the chat showed the conversations of the place before until the new list came; a package told two times for one check.

**The final run [52529314269](https://github.com/reverseai001/reverseforge-ai/actions/runs/52529314269) passed in every job** (Linux and Windows, 1280 tests of the engine, window with 82 tests, look, installer). The installer was put over 4.8.0 in [52531972420](https://github.com/reverseai001/reverseforge-ai/actions/runs/52531972420), and nothing was lost. It also holds the texture parts of 5.0 below, not Antigravity.

## 5.0.0 — textures: methods, single decisions, a sentence; Antigravity; what can be modernized
Issue 72, the wish for a third agent, and what can be modernized in a game. All stages wait for the test of the owner.

**Local regression of 5.0.0:** 1316 engine tests in 86 modules, 15 skipped (Windows or tools that are not here), 83 tests of the window, look within the limit (android 11.15%, reverse 8.41%, accounts 7.59%, no reference replaced).

**The hosted run [52533627446](https://github.com/reverseai001/reverseforge-ai/actions/runs/52533627446) passed in every job**, commit `f4a9039` (window with 83 tests, android 12.18%, reverse 10.37%, accounts 10.01%). Installer until 2027-01-05, SHA-256 `35a66707ad72dfc6b8e8529b0e47bcdb6bec398070a3a9146b64c697f3912444`. Put over 4.9.0 in [52536147663](https://github.com/reverseai001/reverseforge-ai/actions/runs/52536147663), and nothing was lost. The first try failed because the check wanted the same list of accounts, and 5.0 brings Antigravity; it now wants every account from before as it was.

- **Compare methods** (`texture-model-benchmark`): **Testar métodos** makes up to four color textures of the folder with each method that this computer has: Lanczos, `x4plus` with the colors of the original or its own, and `x2plus`. The window shows them side by side, the seconds for a megapixel, and the difference to the original after a texture was made smaller and enlarged again. The numbers say what they measure, nothing is called the best, and **Usar este** puts a method into the plan. What the comparison made is not calculated twice.
- **Decide single textures** (`texture-sample-review`): in the comparison, **Refazer com o clássico** or **Deixar de fora**. The rest of the batch starts only by a click.
- **Say what you want** (`texture-request`): "só os personagens, o dobro do tamanho, em DDS" becomes a proposal from fixed words in Portuguese or English. No model is asked and no tokens are used. The person sees what was understood, how many textures go in or stay out, and examples, before anything changes. Subjects come from the names of folders and files only, so they are called likely.
- **Other tools** (`texture-tool-adapters`): [TEXTURE_TOOLS.md](TEXTURE_TOOLS.md). texconv is in use; Blender was really run without a window here; chaiNNer and ComfyUI are known from their documents only. No adapter was built.
- **Tested** with computed pictures, a stand-in for the models and the window. `scripts/verify-upscale.py` compares the real models on a CPU in the hosted run. **Not tested:** the RTX of the owner, textures of a real game.
- **What can be modernized in a game** (`modernization-advice`): button on a linked game, `reverseforge/modernize.py`, method `games.modernize`, `tests/test_v521.py`. Ten areas (textures, materials, light, upscalers, resolution, interface, controls, performance, stability, another system), each as "there is a way", "depends", "no known way" or "unknown", with what was seen in the index and what is still needed. Fixed rules over names, sizes and headers: no file is opened, no model is asked. "There is a way" is never a promise of a result. Tested with made game folders, **not** with a real game.
- **Antigravity as the third agent** (`agent-antigravity`): `reverseforge/antigravity.py`, `tests/test_v520.py`, `scripts/verify-antigravity.py`. Chat, models, effort, answers in parts, the tools of the project, teams, permissions, stop, time and steps, tokens, sign-in and installation, on the pages that existed. It uses the documented Agent Client Protocol of the unchanged program; the Studio never sees the sign-in. The real program asked for nothing with its usual settings and wrote outside of the folder, so it gets settings of its own. Decisions, limits and Gemini CLI: [AGENTS_STUDIO.md](AGENTS_STUDIO.md#antigravity). Installed for real on a [hosted Windows](https://github.com/reverseai001/reverseforge-ai/actions/runs/52533305732), where the 20 checks with the stand-in model passed too. **Not tested:** a real Google account, the real models and their limits. Limits of the plan are shown as unknown.

## 5.1.0 — one work, one next step
**Local regression of 5.1.0:** 1330 engine tests in 87 modules, 15 skipped, 84 tests of the window, look within the limit.

**From a wish to the package** (`central-flow`): `reverseforge/workroad.py`, field `road` of `workshop.show`, methods `workshop.built` and `workshop.frames`, `tests/test_v530.py`, a UI test of the whole way. A work of the workshop shows what comes next with one button, and the way so far: analysis, search, plan, steps, file of the mod, installation, test in the game, speed, package. Nothing is stored twice: a step is done because a file, an installation, a test of the person or a package is recorded. The buttons open the parts that existed, for exactly this file.

- A compiled template is not called a mod, because it does nothing yet. A newer file starts installation and test again. A test of another version of the game is shown as old. A failed test leads to the diagnosis.
- What the person compiles for a work joins its results. A recorded test fills in the package, and can be changed.
- "Works" only ever comes from the person. The Studio never starts the game.

**Tested:** real compiler, queue, installation, return and package, with a game made for the tests. **Not tested:** a real game, and real agents on the whole way. A wish without a linked game, or textures alone, ends in the package without the steps in a game.

**The final run [52539638456](https://github.com/reverseai001/reverseforge-ai/actions/runs/52539638456) passed in every job**, commit `97af48b`: 1322 engine tests on Linux and Windows, 84 tests of the window, look within the limit (android 12.18%, reverse 10.37%, accounts 10.01%), installer until 2027-01-05, SHA-256 `e518588b1d5218f7b0ef480f0c4e3a97bbc4094ff4d6785da041689f9acd05fd`. A run before it failed on Windows, because a folder of a test had the name of the project folder with a capital letter. The installer was put over 5.0.0 ([52542500254](https://github.com/reverseai001/reverseforge-ai/actions/runs/52542500254)) and over 4.8.0 ([52542535607](https://github.com/reverseai001/reverseforge-ai/actions/runs/52542535607)), and nothing was lost.

## 5.2.0 — engine cycle and the findings of the owner
- Repeatable benchmark on open-source programs, with the baseline of 5.1.0 saved before the engine changed. Method and numbers: [BENCHMARK.md](BENCHMARK.md).
- Ghidra export: function starts from `.eh_frame` and from gaps, up to 1024 references for each function without stack slots, tail calls, and `found_by`.
- `match-runs` compares two runs with BSim signatures, strings and calls, and can write a copy with inferred names.
- **Evidence for one function at a time** (`evidence-ir`): `detail.py`, tests v550. Assembly, blocks, data flow, tables and data. The agents ask with `show`.
- **Structures, classes, known libraries** (`struct-recovery`, `class-inference`, `library-functions`): `structures.py`, `classes.py`, `libraries.py`. All of it is inferred and marked.
- **Pseudo-C that stands alone as a C file** (`pseudo-compile`): `pseudo.py`, tests v560. That it compiles does not prove that it does the same; both are measured, and each function tells its doubts.
- **What changed between two analyses** (`index-incremental`): `changes.py`, `since` for the agents, and the window: page Engenharia reversa, two programs, the counts, only the changed lines of a function, and the notes that can follow. Checked in the window with written runs, and in the engine with real programs.
- **Native libraries of an APK** and **APKS, XAPK and AAB as one app** (`mobile-native`, `mobile-splits`): `android_native.py`, `android_set.py`, tests v580 and v600, also on the Android page. Checked with aapt2, bundletool, d8, readelf and nm on original examples, not with an app of a store.
- **Conflicts of mods field by field** (`mod-conflicts`, partial): `mod_merge.py`, tests v590. Written examples only.
- **A mod in a real loader** (`loader-runtime`, Godot part): `godot.py` reads the list of files in a PCK (formats 1 to 3, beside the program or inside it) and follows the rules of Godot Mod Loader 7.0.1; tests v620. `scripts/verify-godot-mod.py` exports an original game with the real Godot 4.5.1, installs two mods through the Studio, the real loader starts them and the game counts 80 points and not 40; taken out, every file is as before. In 150 random sets with 699 mods, good and broken, the Studio said the same as the loader: which start, which not, and the order by importance. Not read: the profile of the player, which can turn mods off, and the version that the game declares. No game of others was used, and the program ran on Linux.
- **Found by the hosted run [52576764169](https://github.com/reverseai001/reverseforge-ai/actions/runs/52576764169), and corrected:** a test of the credentials looked for four letters in random bytes and found them by chance. The program was right.
- **The hosted run [52579274687](https://github.com/reverseai001/reverseforge-ai/actions/runs/52579274687) passed in every job** on Linux and Windows, and the real Ghidra in [52579278166](https://github.com/reverseai001/reverseforge-ai/actions/runs/52579278166), both on commit `232184a`.
- **Found by the hosted run [52583441708](https://github.com/reverseai001/reverseforge-ai/actions/runs/52583441708), and corrected:** pseudo-C of a Linux program used a word that the compilers of Windows do not know, and a test read a file that was still being written.
- **The hosted run [52585661526](https://github.com/reverseai001/reverseforge-ai/actions/runs/52585661526) passed in every job**, commit `24bb473`: 1406 engine tests in 94 modules on Linux (22 skipped) and Windows (38 skipped), and the window on both. The real Ghidra and the Android check with aapt2 and bundletool passed in [52585665226](https://github.com/reverseai001/reverseforge-ai/actions/runs/52585665226).
- **Full measure of the cycle** (33 builds of six programs, libraries, versions): [BENCHMARK.md](BENCHMARK.md), sections 5 to 9. The weak points are there too: C++ with symbols in the pseudo-C, more time than 5.1.0, 14 to 29%. Section 10 has every program before and now, with the wrong answers.
- **Packets for questions:** 65 to 82% of the needed functions with the development programs, and 52 to 78% with lz4 and pugixml, measured once and never used to tune. Two got worse: Lua for Windows, and one question about zlib. Tests v610.
- **The hosted run [52590990856](https://github.com/reverseai001/reverseforge-ai/actions/runs/52590990856) passed in every job**, commit `252b18e`, and the real Ghidra and Android in [52590993720](https://github.com/reverseai001/reverseforge-ai/actions/runs/52590993720).
- **Pseudo-C, last round:** 99.8% of the functions of the development programs compile (before 99.1%); lz4 and pugixml went from 2773 to 2777 of 3210, with the same behaviour. A silent error of `inflate_table` was found by running it in place, and is now a doubt.
- **An analysis that goes on** (`index-incremental`): `decompile --project` and `--after`, large jobs in steps, tests v630, `scripts/verify-continue.py` with the real Ghidra. The default export did not change: of 3 builds that differed once in one function, one varies in Ghidra itself and two did not differ again, cause not known. Not finished: a program of 8 MB.
- **The hosted run [52600228921](https://github.com/reverseai001/reverseforge-ai/actions/runs/52600228921) passed in every job**, commit `d939418`, and the real Ghidra, Android and Godot in [52600232065](https://github.com/reverseai001/reverseforge-ai/actions/runs/52600232065). The runs of `d160e72`, 52605923146 and 52605926526, passed too.
- **Speed and time left of a transfer** (RF-48): the samples were thrown away with each file, and small files took three requests on new connections. Now one request for up to 5 MiB on one connection; tests v640 with a simulated Drive. Not tried with the real one since.
- **Questions that the records answer** (RF-27, issue #69): `localask.py`, `notes-ask`, tests v641. No agent for a list of notes, files or jobs; one call without tools for only the notes; one agent and one round in place of a team for a question. Stand-ins only: tokens with a real account were not measured.
- **Mod Organizer 2 is found where it really is** (6.40, 6.41): portable ones too, from the notes of Windows and of the program, with the places that were looked at and the reason when it is not used; tests v467. The folders of the tests are written by hand.
- **A plan of a mod that is about the wish** (6.35 to 6.39): `modplan.py`, tests v643. Rules, no agent: behaviour, tests, open questions, limits, files, tools and undo, in three phases, each line can be changed and goes with the files as `PLANO.md`. The starting points say in Portuguese what to install and how to build, and that they are not the mod yet. The rules do not understand the wish; nobody has judged the plans with real wishes.
- **An entry belongs to its analysis** (RF-62): lists, references, notes and comparisons of the window carry the run, and earlier analyses of a program can be opened; tests v642.
- **A package never takes over the description of another one** (RF-42): the person says whether it is new or a new version, the summary comes from the files, and the changes from the hashes; tests v468.
- **Every result of a texture by itself** (RF-43, RF-44, part of RF-45): `filecare.versions` and `filecare.remove` with one output of a job, `texture-versions`, `texture-set files` with search and state, take out of the plan, out of the list, or remove the result, tests v650. A removed output is written down, so a finished job stays finished. Memory for each method and a measure for normals, masks and alpha are not done. Generated pictures only.
- **What ended is kept** (RF-52): `notices.py`, `notices.list/add/read/remove`, command `notices`, tests v651 and three tests of the window. The bell is always there; the history survives a restart, tells a good end from an end with a warning and from a failure, and a check that ran but did not pass is not green. To clear it touches no job. The window also had two elements with one id, so the button of the navigation did nothing in a narrow window; a test now refuses that, and a name declared twice. Not tried on Windows; no notification of the system and no pause.
- **Tools are installed, followed, repaired and removed** (RF-56 to RF-59): `toolbox.py` with pinned official packages, `needs.install/remove/show`, `studio/ui/tools.js`, commands `tools-installed`, `tools-remove`, `tools-place`, tests v652 and a test of the window. A download goes on after a stop; a repair that fails keeps the old folder; only folders that this program made are removed. Real packages on Linux with `scripts/verify-tools.py`: install, start, stop, resume, repair, remove. The real check found that .NET SDK 10 has no `netstandard2.1` classes any more, so the official package of them comes along. Not tried on the computer of the owner.
- **On this machine, code of `d160e72`:** 1439 engine tests in 97 modules, 34 skipped; one failure in test_v340, corrected and passed by itself, and the whole suite was not run again. 86 tests of the window passed.
- **Before that:** 1420 engine tests in 95 modules, 34 skipped, and 86 tests of the window. Before the packets changed, 1406 engine tests, 34 skipped, `scripts/verify-ghidra.sh` with the real Ghidra 12.2, and both Android checks. test_v21 and test_v22 first failed because `clang++` had no C++ library here; with it they passed.
- No installer contains this work, and the owner has not tested it. Answers of a real model were not measured.
- Guided analysis (QA RF-60, RF-61, directive 6.20): `explore.py` goes from a goal to a plan, findings, meaning, gaps and one next step, by rules and without a model; `knowledge.coverage` keeps apart a job that ended, a limit that was reached and a program that was read whole; reports of jobs, code, facts and structures can be read in the window. Real Ghidra 12.2 on a program of our own; the window with made-up runs. Not tested on the computer of the owner.
- **Drive and backups that can be understood** (RF-47, 49, 50, 51): files in two groups with what made them, filters, search and the link of the real folder (`drive.place`); versions of a backup with a name, a check that is kept, and the removal of one version that leaves the others whole (`backup.drop_plan`, `backup.drop`); panels with a way back. Tests v670 and two tests of the window. Real folders; Google Drive only as a stand-in. No small pictures in the list.
- **The engine was measured with large programs** (BENCHMARK, section 11), and a question written as a sentence now finds what its words find: linking words are dropped only when no entry has all words. Tests v610.
- **The Studio can look for a newer version of itself** (RF-54): `updater.py`, `updates.*`, command `updates`, tests v680 and a test of the window. One source, GitHub releases; an installer only with the SHA-256 that GitHub gives; look, download and install are separate clicks. A stand-in for GitHub and for the installer: nothing is published, so the real way has never run. The real page was asked once and answered that there is no release.
- On this machine, with the updater: 1590 engine tests in 107 modules, 35 skipped, no failure.
- **Memory is foreseen from what was used** (RF-46): `forecast.py`, tests v690, BENCHMARK section 12. The numbers for a processor were measured here; the one for a graphics card is a single job of the owner. The history of the computer goes from 2 minutes to an hour (`monitor.History`, `hardware.history`, `hardware.export`), only in memory, with the jobs that ran and a CSV table.
- On GitHub: `55ab93f` passed everything ([52643543785](https://github.com/reverseai001/reverseforge-ai/actions/runs/52643543785), [52643546335](https://github.com/reverseai001/reverseforge-ai/actions/runs/52643546335)). `fed99e3` failed in one test of the window, on Linux and Windows: the test counted a panel that was still closing. The test waits now. `a72e626` failed in one test of the window for a real reason: the new button of the version had the CSS class of the rows of the texture history. It has its own class now.
- On this machine: 1597 engine tests in 108 modules, 35 skipped; 98 tests of the window; the look unchanged.
- `177147a` passed everything on GitHub ([52650662226](https://github.com/reverseai001/reverseforge-ai/actions/runs/52650662226), [52650665774](https://github.com/reverseai001/reverseforge-ai/actions/runs/52650665774)).
- **Where a graphics technology comes from** (RF-09): loaded by the program, named by it, a file in the place of the one of Windows, brought by a mod, or only a file. None says that it is on. Creation Engine was known since 4.6; the owner saw an index made before that, which was kept for ever. Now an old index is understood again without reading the game (`games.fresh`). Tests v700.
- **Editions of a game** (RF-08): `editions.py` compares the form and header version of plugins, the version of BSA archives and the data of SKSE libraries with the edition of the game; the plugins that a mod needs are looked for too. Words only warn. Before, a library of SKSE that is free of the version was said not to fit when the version was missing in its list. Tests v701. Files made for the tests; no real mod. The rule for a missing master is only as good as the index and the list of the manager.
- On this machine: 1608 engine tests in 110 modules, 35 skipped; 99 tests of the window; the look unchanged. One test of the window failed first, because another one killed a second engine in the same folder and so left a real report; that one closes it now.
- **Workers, times and movement** (RF-53, RF-55, `7b63600`): one line for each computer, waiting and work apart, own sentences for 401, 403, 404, 429 and 5xx, and movement only for what happens. Tests v702 and two tests of the window. On this machine: 1613 engine tests in 111 modules, 35 skipped; 101 tests of the window; the look unchanged.
- **Results in groups** (6.18, 6.19): `packages.groups` and `results.groups` by job, source or tool, with search, filters and order. `filecare.what` and `filecare.origin` say what a file is; the page and the lists for agents name it. Records of the engine stay apart, and a package asks before it takes reports. Tests v703.
- **Whole files in a difference** (RF-36): `checkpoints.whole`, `teams.diff` with `whole`, line numbers, search and a larger view.
- **Areas of a wish** (6.34): `choice.areas` leaves out what the wish rules out, and "I want to understand the options" is no reverse engineering. The form of the workshop shows the words that decided. These are still rules over words.
- **A model for each part of a task** (RF-25): `modeladvice.py` joins the pages of the providers, read on 2026-12-30, with the models of the account; `agents.advise` names one, a lighter and a stronger one, and the reason. `chats.send` refuses a chosen model that the program no longer lists. Tests v704 with stand-ins; no real account was asked.
- **The state of a found mod** (RF-05, RF-06): `modinventory` also reads the profiles of r2modman and the Thunderstore Mod Manager, and keeps the site of what the Studio installed. `state` gives active, disabled, update, absent or unknown with the reason, never without a list that was read. Tests v705 with notes written for the test; neither program ran.
- **A found mod in full** (RF-11, RF-12): `moddetails` reads the page of one mod from eight sites as plain text, with pictures, named needs, licence, permissions and links, and says what a site does not tell. Files of Nexus are listed without a key from its public list; the file itself still needs the site. The window compares up to four mods, clears filters and prepares a translation that the person sends. Tests v706 and one window test with simulated answers; read for real without a key: Nexus, Modrinth, GameBanana, Thunderstore. GitHub, CurseForge, mod.io and Steam only simulated.
- **What each method uses and what each result keeps** (RF-45), **and pictures in the list of the Drive** (RF-47): a comparison of methods records the most memory of the job and of the card while each method worked, and how far it moved the colors. `state` and `pairs` tell by kind the angle of normals, the values of masks, the covered area, alpha and the loss of DDS, from what was measured when the texture was made. `drive.files` names the picture of a row that is on this computer. Tests v707, v511, v670 and three window tests. The memory of a card was only tested with a stand-in.
- **One panel for a task** (RF-34): the plan and the result are decided in the panel, and the conversations and the logs of the task open beside it. `chatLines` and `chatNow` in `chat.js` are shared by both places. `teams.prove` with `keep` takes the files that were reviewed when the rounds are over or the reviewer repeats itself: no agent is called, only the exact files of the review count, and the log says that the person decided. `teams.list` names the conversations of each task. An open point (`todo`) that an agent tells belongs to its task until the person keeps it, and the same point in other words is not told twice. Tests v708 and three window tests, with stand-in agents.
- **Jobs that waited while the Studio was updated** run again: until now a job in the queue of this computer kept the number of the engine that made it, and the next version left it waiting for ever. `jobs.check(older=True)` builds it again with this engine from the same type, files, choices, place, limits and permissions; what it needs comes from this engine. A job that this engine reads differently ends with a reason, and one of a newer engine waits. A decompilation that was half done by an older engine begins again, so that one result has one engine. The queue on Google Drive still wants the same version on every computer. Tests v709; also done for real on Linux with Ghidra 12.2: a decompilation that waited in a queue of 5.1.0, and one that 5.1.0 was doing when it was killed, both done by 5.2.0 (63 functions).
- **The update test keeps more** (`scripts/verify-update.py`): also games, a texture folder, a team checkpoint and the settings of the backup, and it ends with a worker that does the job that waited.
- **Small files on Windows**: a note that the window is just reading is replaced after a short wait. Seen on GitHub on 2026-12-30: a worker did not start for that.

**Validation**, commit `48479743e1ea857e6808d23249c052ebb828280a`: 1661 tests in 118 modules, 35 skipped, none failed on Linux, 104 tests of the window, look within the limit. On GitHub every job passed: [52676788045](https://github.com/reverseai001/reverseforge-ai/actions/runs/52676788045) and [52676790931](https://github.com/reverseai001/reverseforge-ai/actions/runs/52676790931). The installer over the one of 5.1.0, on a real Windows of GitHub: [52679207673](https://github.com/reverseai001/reverseforge-ai/actions/runs/52679207673), nothing lost, and the job that waited was done. Installer until 06/01/2027, SHA-256 `911d06e66c386b5b582050d9f79fa3fe219ac32beb70f50098aeee3fe78f16d2`. Not tested: the computer of the owner, real subscriptions, a real Drive, a mod in a game, going back to 5.1.0.

## Issue #76, etapa P1 (31/12/2026, branch `claude/qa-520-p1`, sem número de versão novo)
Arquivos criados para o teste: uma cabeça de instalador MSI, bytes sem formato, um PE cortado, extensões trocadas e programas próprios. Nenhum programa analisado foi executado e nenhum jogo foi aberto.

| Achado | Causa | Mudança | Prova |
| --- | --- | --- | --- |
| BUG-003 | A regra de gráficos aceitava qualquer nome começado por `gl`, sem olhar maiúsculas: `GlobalMemoryStatusEx` entrava | Nomes de OpenGL, Vulkan e EGL com a grafia deles; tema novo “Memória e sistema”; o que só foi importado é hipótese, o que uma função chama é inferência | `tests/test_v710.py`, `WhatAnImportIs` |
| BUG-004 | O plano só comparava a tarefa idêntica e só relia a fila em alguns casos; pedir de novo uma tarefa cancelada não fazia nada | O plano conhece toda tarefa ativa que lê o arquivo; a tarefa cancelada ou que falhou continua a mesma, do último checkpoint; a tela relê quando a fila discorda dela | `AJobThatWasStopped` e um teste da janela |
| BUG-001 | A frase de segurança também falava do trabalho (“Nada foi iniciado”) | Uma linha para a situação das análises e outra para o que nunca acontece com o arquivo | O mesmo teste da janela |
| BUG-002 | Todo formato desconhecido recebia “programa … nativo” | Só o cabeçalho decide; desconhecido, cortado ou compactado é dito assim e não recebe análise. Importação, tamanho e SHA-256 continuam | `WhatAFileIs` e o teste da janela |
| BUG-006 | O trabalho recebia os arquivos do modelo, mas não que eles eram um modelo | O registro do projeto diz a estrutura, também depois de reiniciar e em projetos antigos; nada é criado de novo; uma parte solta é mostrada como anexo | `AStructureThatExists` e um teste da janela, com o motor reiniciado |
| UX-015 | A proibição só era vista no começo da frase, os textos eram cortados e os testes supunham um jogo | O texto inteiro fica; o que o pedido proíbe aparece antes da aprovação e nos resultados; na dúvida, o Studio pergunta; testes em um jogo só com um jogo | `WhatIsRuledOut` e dois testes da janela |
| UX-019 | A Biblioteca chamava todo pacote de pronto | O motor diz a situação (rascunho, revisado, pronto, danificado) para as duas telas; a integridade é outra marca; filtros e um botão que leva ao preparo | `HowFarAPackageIs` e um teste da janela |

Na VM, com o motor: 1.686 testes em 119 módulos, 48 ignorados, nenhuma falha; depois disso entrou mais um teste do motor, que passou com o seu módulo. Janela: 107 testes e a comparação visual aprovados, sem referência nova. No GitHub: [motor no Linux](https://github.com/reverseai001/reverseforge-ai/actions/runs/52881548107), [motor no Windows](https://github.com/reverseai001/reverseforge-ai/actions/runs/52881543499) e [janela, instalador e visual no Windows](https://github.com/reverseai001/reverseforge-ai/actions/runs/52882749302), instalador de teste até 07/01/2027, SHA-256 `a8d9fc09d4fcf6c9e102ede278e6946aadac4519792752db85b46ad626fa7cb9`. Não testado: a janela instalada no computador do dono, um MSI real completo (só a cabeça do formato) e a retomada de uma decompilação real do Ghidra por estas telas.

## Issue #76, etapa P2 (31/12/2026, branch `claude/qa-520-p2`, sem número de versão novo)
Só arquivos criados para o teste. Nenhum instalador, mod ou jogo foi executado.

| Achado | Causa | Mudança | Prova |
| --- | --- | --- | --- |
| BUG-005 | Cancelar passava pelo mesmo caminho de uma falha e guardava o erro | A tarefa cancelada não tem erro, o registro é informativo e o histórico diz que foi a pessoa; vale também para as antigas | `tests/test_v711.py`, `Stops`, e um teste da janela |
| UX-009 | A tela só mostrava o número da tentativa, que volta a 1 a cada pedido | Execuções (pedidas pela pessoa) e tentativas (feitas pela fila) separadas, com horários e se continuou de um ponto guardado, também no log | `Stops` e o mesmo teste da janela |
| INVEST-001 | Um reinício do computador depois do fim era tratado como causa | Última atividade, detecção, reinício e eventos do Windows são fatos; só uma falha daquele mesmo processo é causa. Os relatórios antigos continuam | `Ends`, com um teste que pergunta ao Windows real, e um teste da janela |
| BUG-007 | O texto prometia um README.md que o modelo de demonstração não criava | O modelo tem README.md próprio: configurar, conferir e desfazer, sem compilar | `Templates` |
| UX-020 | O ZIP só levava o conteúdo, e as instruções eram sempre as de um mod | Kit completo ao lado do ZIP simples: o ZIP intacto, instruções, manifesto e recibo; relatório não tem instalação | `Packed` e um teste da janela |
| UX-011 | A lista não olhava o tamanho nem o conteúdo dos resultados | Arquivo útil primeiro, vazio por último e com o motivo, quando o registro ao lado o diz | `Packed` e um teste da janela |
| UX-013 | O botão aceitava escolhas incompletas sem dizer nada | Botão desligado com quantas escolhas faltam; mudar os mods tira a resposta antiga | Um teste da janela |
| UX-014 | Comparações e ensaios só existiam na tela | Guardados no projeto com SHA-256, escolhas, ordem, passos e a pasta antes e depois; dizem quando não valem mais, reabrem e são exportados sem caminhos | `Trials` e um teste da janela com o motor reiniciado |
| UX-017 | Qualquer ZIP ilegível virava o mesmo erro | Nome do arquivo e o motivo comprovado (vazio, não é ZIP, cortado, danificado, com senha, caminho perigoso); tirar ou trocar ali mesmo; nenhuma compatibilidade é calculada | `Trials`, `tests/test_v420.py`, `tests/test_v701.py` e um teste da janela |
| UX-001 | A inspeção só olhava o começo do arquivo | Processadores do APK pelas pastas `lib/` e pelos cabeçalhos dentro delas, com a origem; nunca um só para vários | `Formats` e um teste da janela |
| UX-016 | Um ZIP só recebia “identificação manual” | Lista de entradas com caminho, tamanho e SHA-256, com limites ditos | `Formats` e um teste da janela |
| FEAT-001 | Não existia | `msi.py` lê o CFB e as tabelas do MSI: propriedades, arquivos, componentes e ações; exporta a lista; nada é aberto nem executado | `Formats`; no Windows do GitHub, um MSI escrito pelo próprio `msi.dll` |
| UX-008 | Origem gravada em inglês e “programa” para toda DLL | Origem e próximos passos em português; DLL pelo cabeçalho; o que só foi importado é hipótese | `Asked` e um teste da janela |
| UX-005 | Um só tipo para todas as texturas marcadas | Sugestão por arquivo, pelo nome e pelos pixels, que a pessoa muda; aviso de mistura; uma tarefa por tipo | `Kinds` e um teste da janela |

Três testes antigos mudaram de propósito: um arquivo que não é ZIP é recusado pelo nome, em vez de “desconhecido” (v420, v701), e o log diz a execução além da tentativa (v282). No GitHub, no commit `b803695`: [motor no Linux](https://github.com/reverseai001/reverseforge-ai/actions/runs/52894416443) e [motor no Windows](https://github.com/reverseai001/reverseforge-ai/actions/runs/52894418883) aprovados. A janela passou no Linux e falhou em dois testes no Windows ([execução](https://github.com/reverseai001/reverseforge-ai/actions/runs/52894421316)), por isso não há instalador só da P2; as duas causas foram corrigidas na P3.

## Issue #76, etapa P3 (31/12/2026, branch `claude/qa-520-p3`, sem número de versão novo)

| Achado | Causa | Mudança | Prova |
| --- | --- | --- | --- |
| UX-002 | Os botões de página ficavam só no fim | Os mesmos controles em cima e embaixo, também na busca, com o total e o filtro mantidos; os de baixo levam ao começo da página nova | Um teste da janela, com 75 itens e um filtro |
| UX-003 | A lista não recebia as entradas da tarefa | Nome do arquivo, ou quantos e quais; em texturas, tipo, escala, método e formato; também em Limpar fila | `tests/test_v712.py`, `Tasks`, e um teste da janela |
| UX-004 | O diálogo não recebia uma pasta inicial, então o sistema escolhia. **O comportamento no Windows real não foi visto por nós** | Novo projeto e Abrir pasta começam ao lado do último projeto, se a pasta existir; senão, tudo como antes | Teste em Rust da regra e um teste da janela do que é pedido. O diálogo real só na máquina do dono |
| UX-006 | Um resultado novo entrava na lista sem aviso | Faixa com os nomes e **Ver resultado** ou **Ver o próximo**, marca “Novo”; a comparação só muda com um clique | Um teste da janela com um worker real |
| UX-007 | Modelo, escala, reserva e resultado estavam na mesma frase | Escala do modelo e da saída separadas; tamanho previsto do resultado; a reserva dita como reserva; tempo igual vira um só valor, e tarefa com várias texturas diz o total | `Estimates` e um teste da janela |
| UX-010 | A lista misturava entradas e tudo o que as tarefas criaram | Entradas primeiro, Resultados e Detalhes técnicos a um clique, busca por nome e origem | Um teste da janela, com 40 registros internos |
| UX-012 | “Ligado” era mostrado como “Trabalhando” | O worker diz quando começa e quando espera, e até que hora; a fila tem a última palavra. Estados: executando, ativo e aguardando, ativo (um motor antigo não diz), parado | `Workers` e um teste da janela com um worker real. O fim dos dez minutos não foi esperado |
| UX-018 | “Ler uma cópia” não dizia do quê | **Restaurar backup da biblioteca**, com o formato explicado e **Adicionar um mod** ao lado; cada recusa diz o arquivo e o motivo. Achado junto: um backup com um arquivo ruim depois de um bom deixava o bom no projeto; agora tudo é conferido antes | `Backups` e um teste da janela |

Três defeitos fora da lista, achados na máquina lenta do GitHub e repetindo os testes da janela com respostas atrasadas:
- **Plano parado em “Na fila”** (`c764d8b`): quando a lista da fila chegava atrasada e depois ficava certa com as mesmas palavras, o plano não era relido. Vem da correção do BUG-004; **o instalador da etapa P1 ainda tem isto**.
- **Conversa vazia** (`32414d2`): abrir de novo a mesma conversa antes da primeira resposta limpava a tela e não escrevia nada. É anterior a este trabalho. As mensagens nunca foram apagadas, só deixavam de aparecer.
- **Painel parado em “Em pausa”** (`26a81c9`): permitir os testes de uma tarefa da Equipe por outra página e abrir o painel antes de ela recomeçar deixava o painel parado, embora o trabalho seguisse. Também é anterior.

Cada um tem um teste da janela que falha com o código de antes.

Na VM: 1.751 testes do motor em 121 módulos, 50 ignorados, nenhuma falha (o Python não mudou depois de `6fd7a20`); 113 testes da janela em `26a81c9`; visual aprovado, sem referência nova. Um projeto criado pela versão da `main` abre no motor novo, com a textura e a tarefa cancelada no lugar. No GitHub: [motor no Linux](https://github.com/reverseai001/reverseforge-ai/actions/runs/52896165461), [motor no Windows](https://github.com/reverseai001/reverseforge-ai/actions/runs/52896167570) e [janela (113 testes), instalador e visual, no Linux e no Windows](https://github.com/reverseai001/reverseforge-ai/actions/runs/52901352105); artefato `studio-installer-windows`, commit `26a81c9`, até 07/01/2027, SHA-256 `c6f229a6f60e68f597a928e821165d89fa87cf082bec906b28e6b3cc2ffc8c89`. Depois dele só mudaram um teste e estes documentos. Execuções anteriores da janela falharam por testes que liam a tela cedo demais; cada um agora espera o que confere, e nenhum foi pulado.

Não testado: o Studio instalado no computador do dono, um MSI de loja, a pasta inicial do diálogo real do Windows (UX-004), os dez minutos inteiros até o worker parar, uma GPU real e a retomada de uma decompilação real do Ghidra por estas telas.

## Motor avançado, Etapas A e B, primeiro piloto (31/12/2026, branch `claude/advanced-engine-a`, sem número de versão novo)

| Entrega | O que é | Prova |
| --- | --- | --- |
| Auditoria e arquitetura | [ARQUITETURA.md](ARQUITETURA.md): camadas, conhecimento por tecnologia, nuvem e computador do dono, o que existe e o que falta | Leitura do código e das páginas oficiais |
| Matriz de ferramentas (79 no primeiro checkpoint, 80 com o rz-ghidra) | [INTEGRACOES.md](INTEGRACOES.md), feita de `docs/integrations.json`. O código recusa um estado sem prova | `tests/test_v713.py`, `Integrations`. 63 estão **só pesquisadas** |
| Mapa rápido | `quickmap.py`, tarefa `map`: funções, chamadas e textos de um programa nativo, em segundos, com o Capstone 5.0.9 | [BENCHMARK.md](BENCHMARK.md), seção 13; `tests/test_v713.py` |
| Pacote de evidências para agentes | Medido e **não** oferecido: não traz mais evidência pelos mesmos bytes | BENCHMARK, seção 14 |
| Visão | Itens 13 a 17, pedidos pelo dono | [VISION.md](VISION.md) |

- **Caminho completo, sem a janela:** um pedido pelo MCP, um worker real, o índice e uma busca, com o `python3.12` da VM (8 MB): 9 s da tarefa à resposta, e 834 bytes de busca.
- **Defeito antigo achado nesse caminho:** um texto como `-0x%x` dentro de um programa impedia o programa inteiro de entrar no índice, também depois de uma análise do Ghidra. Corrigido em `knowledge._terms`, com um teste que falha sem a correção.
- **Mudou no ambiente:** o Capstone entra na preparação dos workers (`setup-worker.py`) e nos testes do GitHub. **Não** entra ainda no instalador do Studio para Windows: lá a tarefa diz que ele falta.
- **Na janela:** só os nomes da tarefa e da ferramenta nova. Os testes da janela rodaram em três partes; um falhou porque contava 26 ferramentas, agora são 27, e passou depois de atualizado. O visual foi aprovado, sem referência nova.

Não testado: programas do Visual C++, chamadas em programas do Windows, um programa ou jogo do dono, e um agente real usando o mapa.

## Motor com vários leitores (31/12/2026, mesma branch)
Pedido do dono, complementar ao piloto: o Ghidra continua sendo a análise profunda, o Rizin não é descartado por uma medida de velocidade, o rz-ghidra é avaliado, e o motor escolhe, aprofunda e confere sozinho.

| Entrega | O que é | Prova |
| --- | --- | --- |
| Escolha do leitor | `readers.py`: por formato, processador, objetivo, tamanho e firmeza do mapa, sempre com o motivo | `tests/test_v714.py` |
| Do mapa ao código, sozinho | `map` com `deepen`: o programa inteiro ou até 40 funções, e `escalation.json` com a decisão | `tests/test_v714.py`; caminho completo abaixo |
| Só as funções escolhidas | `decompile` com `functions`: o Ghidra lê até 300 endereços, com os inícios vindos do mapa | BENCHMARK, seção 15; `spots-1.json` |
| Validação cruzada | `crosscheck.py`: `show` avisa quando o Ghidra e o mapa divergem, `show differences` lista tudo | `crosscheck-1.json`, 13 compilações |
| Rizin | Candidato para ARM de 32 bits: 71% das funções com o Ghidra, 81% com os dois | `second-1.json` |
| rz-ghidra | Medido e não integrado: mesmo descompilador do Ghidra, mais leve e menos exato | `decompile-1.json` |

- **Caminho completo com o Ghidra 12.2 real:** `map` com `deepen` pedido pelo MCP, um worker e o índice, com o `python3.12` da VM (8 MB, 11.423 funções): 136 s, 40 funções com código. A busca por “object is not callable” leva à função do mapa, e `show` diz que o código do Ghidra existe e onde. Com a zlib (140 funções no mapa), o motor escolheu o programa inteiro: 35 s, e nenhuma divergência entre os dois.
- **Defeito achado nesse caminho e corrigido:** depois de uma leitura escolhida, `show differences` dizia que só uma ferramenta tinha lido o programa. Agora explica por que não há lista: os inícios vieram do próprio mapa, então o Ghidra não é uma segunda testemunha ali.
- **Na VM:** 1.791 testes do motor em 123 módulos, 50 ignorados, nenhuma falha; 113 testes da janela em três partes; visual aprovado, sem referência nova. Depois disso só mudou a mensagem acima, e o seu módulo de testes passou.
- **Não mudou:** nenhuma ferramenta nova no MCP, nenhuma dependência nova, nenhuma integração retirada.
- **Não testado:** programas do Visual C++, um programa ou jogo do dono, um agente real usando estas opções, e as opções novas pela janela, que ainda não as oferece por um botão.

## Issue #78: motor otimizado, multiprovedor e com memória (desde 31/12/2026)
Referência: [issue #78](https://github.com/reverseai001/reverseforge-ai/issues/78). O estado de cada parte fica no [roadmap](ROADMAP.md), o ponto de retomada em [HANDOFF.md](HANDOFF.md), e o que falhou em [EXPERIMENTOS.md](EXPERIMENTOS.md). As entregas entram abaixo, cada uma com commit e prova.

- **Ghidra em programas grandes** (`4e0acba`, `9ab9bd3`): Python 3.12, 5.000 funções em 10 min 24 s, onde 30 minutos não bastavam. Nenhum analisador desligado. BENCHMARK 16.
- **Visual C++** (`9ab9bd3`): sete programas em x64 e x86, com funções, chamadas e tabelas de classe. Só código aberto e pequeno, nenhum jogo. BENCHMARK 18.
- **Pacotes de jogos** (`447880e`): VBF, PAK, UTOC e ARCHIVE, listar e copiar um arquivo por vez. Depois, BSA e BA2 (Bethesda), a Unreal 5.8 e 6.0, e `pack-assets`, que diz o que é textura, material, modelo e shader. Conferidos com 123 amostras públicas de terceiros (BENCHMARK 19). **Nenhum jogo comercial foi aberto**; o VBF só tem arquivos nossos. [PACOTES.md](PACOTES.md).
- **Da leitura à modificação** (`1db217b`, `1b31212`): trocar um arquivo dentro de BSA, BA2 e VBF, com quem o usa, recibo e volta; para a Unreal, um pacote pequeno (PAK ou UTOC) só com o que mudou, igual ao do repak byte a byte, também com uma textura trocada por uma imagem. Um motor aberto mostrou a troca. O estudo de um pacote consulta a memória antes. [MODIFICACAO.md](MODIFICACAO.md), BENCHMARK 20. **Nenhum jogo comercial foi testado.**
- **Modelos** (`15e03ac` a `0b6d53c`; Skyrim de 2011 em `069994c`): os do Skyrim e do Fallout 4 saem em GLB, passam pelo Blender e voltam, com o que não é conhecido intacto. Desde `78b77c7`, peças com ossos também ganham e perdem vértices (no Fallout 4, desde `857c13d`). BENCHMARK 21. **Nenhum jogo mostrou o resultado.**
- **Unity** (`f723c45` a `8276696`): texturas e malhas (`5c3aede`, `50b5500`) de um pacote da Unity pelo mesmo caminho dos outros, com o UnityPy opcional. Desde `9cf23b0`, também as animações: 76 clipes públicos de sete autores voltam aos mesmos bytes e mudam como pedido. Desde `1194018`, também as de figuras humanas (*Humanoid*): oito clipes de uma figura, comparados com o arquivo do Blender do autor. Os clipes antigos (*Legacy*, `f55241c`) só têm prova com arquivos nossos. BENCHMARK 28. **Nem a Unity nem um jogo abriu o resultado.**
- **REDengine 4** (`7c0926b` a `a4d7ffd`): pacotes `.archive`, recursos, texturas e modelos lidos, mudados e gravados pelo motor. Oito mods públicos voltam byte a byte, e o WolvenKit lê o que gravamos sem nenhuma diferença, no Linux e no Windows (BENCHMARK 33). **O Cyberpunk 2077 não abriu o resultado.**
- **Um jogo ensina o seguinte** (01/01/2027): o que deu certo e o que foi recusado ao devolver modelos, movimentos e imagens aparece antes do trabalho no próximo jogo com o mesmo tipo de pacote, sem nomes ([MEMORIA.md](MEMORIA.md)). Provado com dois pacotes nossos. **Nenhum jogo comercial ensinou nada ainda.**
- **Modelos da REDengine 4 com ossos** (`6534722` a `3dac28c`, 01/01/2027): esqueleto e pesos vão ao Blender e voltam, também com vértices novos. O WolvenKit lê 125 modelos, públicos e nossos, como pedido. Três defeitos achados e corrigidos, dois deles comuns a todos os jogos (BENCHMARK 33). No fluxo gráfico, um só pedido põe uma textura maior, um modelo repintado e um movimento mudado no mesmo pacote novo (teste com um pacote nosso). **O Cyberpunk 2077 não abriu o resultado.**
- **Movimentos da REDengine 4** (`ce7b1ed` a `8d9c48d`, 01/01/2027): os `.anims` vão ao Blender e voltam. 207 movimentos públicos voltam byte a byte e mudam como pedido. O WolvenKit lê 48 arquivos nossos sem diferença, e achou um erro na ordem das chaves, já corrigido (BENCHMARK 33). **O Cyberpunk 2077 não abriu o resultado.**
- **Malhas da Unity com ossos** (`afa7765`): esqueleto no GLB, pesos pintados e vértices novos de volta; 28 malhas públicas, da Unity 2018 à 6 (BENCHMARK 28). Desde `ffb5dd6`, também as malhas compactadas: 215 de 215 malhas públicas são lidas. **Nem a Unity nem um jogo abriu o resultado.**
- **Especialista guiado:** do jogo e do pedido em palavras até a pessoa ver a mudança, um passo por vez, com o caso em arquivo ([MODIFICACAO.md](MODIFICACAO.md)). Em três jogos públicos da Unreal ele foi do pedido ao pacote conferido (BENCHMARK 35). **Nenhum foi aberto, e nenhum jogo comercial passou por ele.**
- **Unreal 4** (`f430db2`, `dac0580`, `e94a157`): a documentação prometia texturas que não abriam (0 de 627 em dois jogos públicos). Agora 623 abrem e voltam iguais, um modelo mudado é lido pelo CUE4Parse, e texturas de outro tamanho saem em um PAK pequeno, por comando, tarefa ou Studio: o CUE4Parse lê 545 de 545 como pedido. Na Unreal 5, também em um contêiner pequeno, pelos mesmos três caminhos (BENCHMARK 35; da 5.0 à 5.2 desde `919622b`). **Nenhum motor da Unreal abriu o resultado.**
- **Movimentos em ACL e jogos reais da Unreal** (`2b4361b` a `5719ad2`, 01/01/2027): leitor e gravador próprio da compactação ACL, conferido pela própria ACL em 300 movimentos feitos por ela e nos 782 de um jogo público da 5.5 (31.476.736 valores). Os 782 foram mudados e a ACL abriu todos. O CUE4Parse confirma uma amostra de 14 e mais 20 de outros dois jogos (5.4 e 5.5). Um movimento agora cresce também com outros objetos no mesmo arquivo e na 5.8. Na 5.8 falta um segundo leitor. BENCHMARK 37. **Nenhum motor da Unreal abriu o resultado.**
- **Modelos da Unreal com ossos** (`b580f22`, `a3baab7`): em um jogo público da 5.0 sem o programa, o motor usa a lista de propriedades de outro jogo, ajustada à versão. Quatro modelos com ossos e seis movimentos são lidos; três modelos foram mudados, e o CUE4Parse os lê como pedido (o quarto é Nanite). Texturas em cinza (`G8`) entram e saem em PNG (`593067a`). BENCHMARK 36. Desde `c56c145`, os pesos dos ossos e os movimentos também são conferidos com o CUE4Parse e voltam mudados (21.318 vértices, 3.431 chaves; BENCHMARK 37). **Nenhum motor da Unreal abriu o resultado.**
- **PhyreEngine** (`12bdc7b` a `678ca96`): texturas, modelos, esqueletos, materiais e movimentos lidos, mudados e gravados, **só com arquivos nossos**. O smbedit, de outro autor, concorda em 1.404 conferências, e o ed8pkg2glb, de um terceiro, em 115.794 sobre ossos, pesos e movimentos (BENCHMARK 34). Do FFXII de verdade só há provas parciais do dono, na linha seguinte.
- **FINAL FANTASY XII do dono, provas parciais** (relatadas em 01/01/2027): 89.415 entradas do VBF lidas, 26 sem explicação ainda; 49 de 50 texturas reconhecidas na busca `crystal`; texturas da PhyreEngine trocadas por fora do pacote, e uma BC3 de 1024 para 2048 com 12 níveis, vistas no jogo. **Não validado no jogo:** VBF regravado pelo motor, modelos, esqueletos e movimentos. `pack-odd` diz o motivo das 26 e da textura que faltou ([TESTES_REAIS.md](TESTES_REAIS.md), 6n).
- **Texturas com IA: lista, medida e escolha** (`63d8232` em diante, 01/01/2027): 22 modelos com autor, licença e hash, todos pelo mesmo caminho em tarefas, planos e pacotes. Fidelidade e aparência são duas notas; o que a textura original também mostra não conta como defeito. `texture-advice` diz se a resposta é medida aqui, deduzida ou hipótese. Prévia 3D com todos os métodos, testada em navegador real no Linux e no Windows. Mapas feitos só da cor foram medidos e **não** são oferecidos sozinhos. BENCHMARK 38 e 39. **Na RTX do dono rodaram o Real-ESRGAN, o PBRify V4 e o SPAN V4; os outros, ainda não.**
- **Texturas por categoria, com regras e mods separados** (`6f02a10`, `0c6dcd6` e seguintes, 01/01/2027): o motor diz o que cada textura mostra, que mapa é e de que material, com confiança e motivo; escala e modelo mudam por categoria; os resultados saem em ZIPs com manifesto, somas, licenças e volta. Caminho inteiro testado com um VBF nosso e o UltraSharpV2 real no processador. Reconhecer o material só olhando é fraco (BENCHMARK 40). **Nenhum jogo comercial abriu um pacote destes** (TESTES_REAIS 6r).
- **Validação independente e as cinco falhas** (pedido K, `7ce1f33` a `be3ce8d`, 01/01/2027): o GPT conferiu os arquivos que o dono fez na RTX 5070 e achou cinco falhas.
  - **Corrigido, com teste de regressão:** a finalidade de cada mapa não vira mais `data`; seis mapas são um material; nenhum plano toma `x4plus` sozinho; os quatro modelos prioritários estão no mesmo fluxo, também trazidos do disco; o Lanczos só entra na comparação com `--control`.
  - **Novo:** perfis editáveis, original preservado quando falta modelo, DDS gravado como o de antes (cabeçalho, sRGB, mipmaps), exclusão seletiva e um comando só para conferir tudo (`scripts/verify-textures-local.py`).
  - **Achado no caminho:** um DDS com cor sRGB em cabeçalho DX10 (BC1 ou BC3) parava a leitura da pasta inteira; dois programas que abriam uma lista nova ao mesmo tempo se derrubavam, o que o teste no Windows mostrou; em 2x, a parte opaca de uma folha ou grade ficava levemente transparente (255 virava cerca de 237), o que o comando novo mostrou. No Studio, um campo perdia o teclado quando a tela em volta era redesenhada, e o que se digitava naquele instante sumia (`90c7acc`; um teste de tela falhou duas vezes no Linux por isso).
  - **No processador da VM**, os quatro modelos passam nos 15 pontos do comando novo com imagens de 64 px; o SPAN V4 também com 512 px.
  - **Falta:** a correção na placa do dono, um jogo, e as notas do laboratório do dono. Parte por parte: [TESTES_REAIS.md](TESTES_REAIS.md), 7.
- **FFXII com arquivos soltos** (01/01/2027): o especialista, `graphics-plan --loose` e `pack-edit --only-changed` entregam só o que mudou, com as pastas do jogo, para um carregador como o External File Loader. Antes o motor regravava o VBF inteiro, de dezenas de GB. Testado do pedido ao “vi no jogo” com um pacote nosso. **No FFXII de verdade, não testado** (TESTES_REAIS 6q).
- **Hierarquia dos ossos na REDengine 4** (`76024e6`, 01/01/2027): a árvore vem do `.rig`; 148 de 148 ossos certos na ida e volta pelo Blender, 5 deles de um modelo público (BENCHMARK 33). As animações em `animAnimationBufferSimd` continuam sem amostra com licença.
- **Modelos da Unreal** (`a6f4cd9`): `pack-take --as glb` entrega modelos da Unreal 5, com o CUE4Parse e o marauder instalados pelo dono. O executável do jogo é lido parado. 929 de 929 pacotes de um projeto público, 192 modelos iguais aos números da Unreal e cinco iguais ao STL original, no Linux e no Windows do GitHub (BENCHMARK 29). Desde `d81bcd1` o modelo mudado volta em um pacote pequeno, com os mesmos vértices (BENCHMARK 30). **Nenhum motor da Unreal abriu o resultado.**
- **Movimentos** (`50abb31` a `0e1cd43`): os de dentro dos `.nif` e as animações de personagem do Skyrim e do Fallout 4 (`.hkx`; três amostras) vão ao Blender e voltam; só a lista que mudou é gravada. 85 modelos e 139 animações públicas, conferidos por leitores de outros (BENCHMARK 31 e 32). **Nenhum jogo mostrou o resultado.**
- **Uso das texturas e shaders:** o uso vem do material, e o que um projeto ensina ajuda outro sem arquivo igual, provado também com mods de sete autores: de 77% para 96% de acertos, com um erro (BENCHMARK 22); os shaders da Unreal 5 são contados por etapa e ligados ao material pelo índice, sem abrir o código (BENCHMARK 23).
- **Shaders abertos** (`426f442`, `b0ab5a8`, `5d2fd9b`): a causa era a compactação Oodle. Com o `ooz`, que o dono instala se quiser, 12.433 de 12.433 shaders de um projeto público são reconhecidos. O mesmo leitor abre as texturas e os outros arquivos da Unreal 5 e da REDengine. BENCHMARK 24. Nenhum shader é modificado.
- **Defeitos de uma ampliação** (`3cd7b96`, `ca417ba`): o recibo diz quais há. BENCHMARK 25.
- **De um pedido a um pacote conferido** (`6e09311`): 13 passos, cada um feito por uma parte real do motor, por comando, por tarefa ou no Studio (Texturas IA, **Pacote de jogo**), testado na janela com um pacote nosso. Só texturas maiores, por enquanto. [MODIFICACAO.md](MODIFICACAO.md). **Nenhum jogo mostrou o resultado.**
- **Memória do motor** (`4e0acba`) e o que ela poupa a um agente (`1a0dc6b`). [MEMORIA.md](MEMORIA.md), [TOKENS.md](TOKENS.md).
- **Pacote de passagem** (`e1fe603`): uma etapa feita por uma pessoa em outro computador, conferida na volta. [JOBS.md](JOBS.md).

## 5.2.0 — checkpoint local de texturas, 01/01/2027 (review GPT)
- Validado em Windows/RTX 5070: 4/4 inferências nativas PBRify DAT/SPAN em 2x/4x, 6 DDS BC3 com cadeias completas, 6 originais com hashes iguais, inventário amplo 6/6 e prévia 3D independente aberta pelo dono.
- Benchmark representativo e escolhas visuais concluídos; não repetir. Evidência e tabela de preferências: [TESTES_REAIS, checkpoint 6p](TESTES_REAIS.md#checkpoint-6p--01012027-rtx-5070-modelos-preferidos-e-classificação).
- Em aberto **naquele dia** (o agrupamento, os papéis escalares, o `x4plus` e os dois modelos foram corrigidos de `7ce1f33` a `28a9b1f`): agrupamento de mapas irmãos (seis IDs para um material), papéis escalares colapsados em data, plano padrão x4plus, UltraSharp V2 opt-in local, RealisticRescaler nativo Windows, lote e exportação modular. O Studio completo, jogo e FPS não foram validados por este ZIP.
- Roadmap: benchmark encerrado; marcos locais de CUDA, prévia e scan encerrados separadamente; classificação avançada, política de modelos e fluxo completo continuam abertos. Próximo: corrigir `texture-semantic-groups` e `texture-profile-local` antes de executar lote. Nenhum release ou merge na main.

## Texturas de ponta a ponta no Studio (02/01/2027, branch `claude/advanced-engine-a`, sem número de versão novo)
- Pedido L do dono ([DIRETRIZES.md](DIRETRIZES.md)). No Studio, sem PowerShell: os quatro modelos, pastas de modelos sem cópia, 2x e 4x, perfis e regras, classificação e correção, teste de modelos em texturas escolhidas, comparação 2D e 3D, lote com pausa, ZIPs por categoria com conferência, e espaço recuperável.
- Mapas de um canal com IA, a pedido, presos aos valores do original. Mapas empacotados são recusados; normais ficam à parte.
- Testes: suíte local com 168 módulos e 2.326 testes, 67 pulados por falta de programas opcionais, sem falha (`5a0fbbc`). No GitHub: motor no Windows (`b35c125`) e janela inteira, 118 de 118 no Linux e no Windows, com visual e instalador (`6fe8da3`). Três testes da janela são novos e fazem o fluxo inteiro, com imagens nossas.
- **Não validado:** o Studio na RTX 5070 (TESTES_REAIS 6s e 6t) e qualquer pacote dentro de um jogo (6q, 6r). Os testes da janela não carregam modelos; os modelos reais rodaram pelo motor, no processador.

## Motor independente da janela (02/01/2027, branch `claude/advanced-engine-a`, sem número de versão novo)
- Pedido M do dono ([DIRETRIZES.md](DIRETRIZES.md)). O Studio passa a ser um cliente opcional. Comandos novos: `doctor`, `tools-align`, `texture-pipeline`, `texture-set check`, `pause` e `continue`; no MCP, `texture_work`, só com `mcp-allow --work`.
- **Ambientes:** o acerto só acrescenta o pacote pequeno que falta, na versão testada, e nunca copia PyTorch ou modelos.
- **Nome do modelo:** a janela chamava de Lanczos uma tarefa de IA, porque lia o modo e não o modelo. Agora fila, log, recibo, resumo e manifesto dizem o modelo que fez cada textura, e um comando os compara.
- **Achado pelo diagnóstico:** BC4, BC5 e o alfa de BC3 saíam com erro maior que o do formato. Corrigido (BENCHMARK 44).
- **Achados pelos testes do GitHub:** o relatório de uma passada podia sobrescrever o de outra no mesmo segundo, e todo comando carregava o pipeline ao começar. Corrigidos.
- **Conferência por etapas** (`scripts/verify-engine.py`, `505f88d`): 9 de 9 no Linux e no Windows do GitHub, com o PBRify SPAN V4 real no processador, incluindo pausa e processo derrubado. Na máquina do projeto, os quatro modelos reais passaram em 2x e 4x, também no processador ([execução 53240745437](https://github.com/reverseai001/reverseforge-ai/actions/runs/53240745437)).
- **Não validado:** nada deste pedido rodou na RTX 5070 nem em um jogo. Um lote pausado na placa, o `venv-texturas` do dono e o VBF do FFXII esperam a etapa 6u de [TESTES_REAIS.md](TESTES_REAIS.md).

## Auditoria do reconhecimento de texturas (02/01/2027, branch `claude/advanced-engine-a`)
O primeiro inventário real do dono (33.792 texturas) deu 4,39% de materiais e chamou de cor cerca de 6.000 normais e speculars. Causa, evidências e comparação: [RECONHECIMENTO.md](RECONHECIMENTO.md).
- **Causa:** o inventário do pacote não usava o classificador, e uma regra transformava toda falha em "cor".
- **Feito:** um só classificador (`texture_kinds.judge`) para pasta e pacote; finais antes dos hashes; tabelas e materiais do próprio jogo (`texture_proof.py`); cor sem final só com prova; cobertura, confiança e desconhecidas separadas; amostra para rotular e medir a precisão (`texture_sample.py`).
- **Aberto:** nada disso rodou no FFXII real. A cobertura de materiais deve continuar baixa sem rótulos ou modelo visual.

## Modelos que olham texturas (02/01/2027, branch `claude/advanced-engine-a`)
Pedido T do dono ([DIRETRIZES.md](DIRETRIZES.md)). Uso, regras e limites: [RECONHECIMENTO.md](RECONHECIMENTO.md), 8.
- **Implementado:** DINOv2, DINOv3 e SigLIP 2 como fontes do classificador único; vetores guardados por hash, com retomada; escolha de poucas figuras, propagação com travas e amostra separada; Qwen3-VL só como sugestão. Ligado a inventário, `sort`, amostra, receita, `produzir.ps1` e, por eles, ao MCP. Nenhuma tela nova.
- **Testes automáticos:** `tests/test_texture_vision.py`, e a validação de duas rodadas com o DINOv2 real no Windows do GitHub, com um pacote nosso.
- **Benchmarks públicos:** BENCHMARK 50 e 51, só no processador.
- **Achados pelos ensaios:** um segundo modelo calava os rótulos do primeiro; um material sem exemplo virava o mais parecido; limites de um autor só não valiam em um jogo; a pergunta antes da imagem piorava o Qwen3-VL. Corrigidos.
- **Não validado naquele momento:** nada tinha rodado na RTX 5070 nem no FFXII. Etapa 6w de [TESTES_REAIS.md](TESTES_REAIS.md); a primeira rodada está abaixo.

## Da validação ao primeiro lote (02/01/2027, branch `claude/advanced-engine-a`)
Pedido U do dono. Roteiro: etapa 6x de [TESTES_REAIS.md](TESTES_REAIS.md). O classificador não foi alterado.
- **Conferido:** o que é ensinado e visto na 6w vale em outro projeto. Os bytes de uma textura são os mesmos no pacote, na amostra e na pasta de produção. Nenhuma figura é olhada de novo, e tabelas e modelos do pacote não são relidos. Teste automático e ensaio com 204 texturas nossas, DINOv2 e DINOv3 reais.
- **Corrigido:** o plano ignorava uma cor dita pela pessoa quando o nome não dizia nada (36 de 40 no ensaio ficavam com o original); `produzir.ps1` perdia `-Onde` ao usar `-Primeiro`, e usava modelos visuais que a 6w não mede.
- **Novo:** refazer uma textura, trocar o modelo de uma textura ou deixar o original, e folhas de original e resultado.
- **Conhecido, à espera do resultado da 6w:** o submaterial ensinado fica guardado, mas não é lido de volta por conteúdo igual em outro projeto. Não muda mapa nem modelo.
- **Não validado:** nada disto rodou na RTX 5070 nem no FFXII.

## ReverseForge + chaiNNer, mods de textura 2x (02/01/2027, branch `claude/advanced-engine-a`, sem número de versão novo)
- Pedidos do dono de 02/01/2027 ([DIRETRIZES.md](DIRETRIZES.md)). Uso, ambiente e limites: [CHAINNER.md](CHAINNER.md). Comando novo: `chainner`. Nenhuma tela.
- **Precisão:** `fp32`, `fp16` e `bf16` pelo nome. A volta automática para `fp32` saiu: números inválidos viram o problema daquela textura, e cada resultado diz a precisão usada.
- **Lotes:** uma categoria de chain e um modelo por vez, só 2x, com modelo, hash, configuração e resultado em `lote.json`. O que volta é conferido antes de virar resultado do projeto.
- **TensorRT:** cada modelo convertido uma vez, comparado com FP32 e reutilizado. Um modelo que não converte, ou que muda a imagem demais, é dito pelo nome e não é usado.
- **Com o chaiNNer 0.26.1 real:** as cinco chains, a volta, os ZIPs por categoria e a limpeza passaram no Linux e no Windows do GitHub, sem placa, com o PBRify SPAN V4 e sete imagens nossas ([execução 53248011210](https://github.com/reverseai001/reverseforge-ai/actions/runs/53248011210)). Os outros três modelos não passaram por ele.
- **Achados com o programa real:** um valor do nó Save Image estava errado, e o chaiNNer fica parado depois de um erro em vez de encerrar. O motor agora lê o que ele diz e encerra.
- **Sequência inteira:** `chainner go` e `scripts/produzir.ps1`. Param e continuam, registram progresso, tempo, erros e faltantes, e só limpam o que um lote completo gravou.
- **Engines do dono:** `chainner adopt` usa o arquivo onde ele está, depois de comparar com FP32, com tiles, bordas e emendas.
- **PyTorch é o padrão.** `chainner speed` separa carga, início, cálculo e gravação, e mede lotes; `--engine auto` escolhe por modelo só com medição deste computador.
- **Medido pelo dono na RTX 5070:** uma engine do PBRify V4 em BF16 compilada em 18 min 31 s (81,1 MiB). Uma imagem de 256×256: 11 s no TensorRT, cerca de 1 s no PyTorch.
- **Não validado:** a diferença em números dessa engine, a precisão que ela usa, o tempo em lote, um lote do FFXII e o jogo. Etapa 6v de [TESTES_REAIS.md](TESTES_REAIS.md).

## 02/01/2027 — primeira rodada da 6w no FFXII real, e o tempo por etapa
- **Medido pelo dono na RTX 5070:** DINOv2 small, 9.128 imagens a 1.206,8 por segundo, pico de 366 MB; DINOv3 small, 1.289,2 por segundo, 298 MB; lote 128, PyTorch 2.9.1+cu128 ([BENCHMARK 52](BENCHMARK.md)). O acerto ainda não foi medido: faltam os rótulos.
- **Decisão do dono:** TensorRT não é prioridade no reconhecimento. PyTorch fica.
- **Novo, fora do fluxo:** `scripts/bench-eyes.py` separa leitura, decodificação, preparo, modelo e armazenamento; `texture_fast.py` lê cada textura uma vez para todos os modelos. Só testado no processador da VM. Etapa 6y, opcional.
- **Corrigido:** um lote interrompido depois do primeiro resultado e antes do primeiro checkpoint apagava e refazia o que estava pronto.
- **Não mudou:** classificador, modelos, `eyes.db` e a chave dos vetores.
