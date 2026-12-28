# ReverseForge Mobile — reviewed architecture and staged roadmap

Status: Mobile 2.4 is implemented and awaiting review; see [ANDROID.md](ANDROID.md) and the 2.4.0 entry in [STATUS.md](STATUS.md). Everything under "Later milestones" is still planning only. Task status lives in [ROADMAP.md](ROADMAP.md).

Differences from the plan so far: the pilot ran locally and not yet in GitHub Actions; `apkanalyzer` and JADX are the only adapters (Apktool and Androguard were not needed); no native library is built, so ELF segment alignment is not checked.

## Scope and design decisions

- Personal, authorized analysis and independently written Android apps; follow AGENTS.md and PERSONAL_USE.md. Requirements and observations may inform original implementations; no copying protected source/assets, circumventing restrictions, or using another app's proprietary service/credentials. Keep input APKs, decompiled evidence, signing keys and private project data outside the public engine.
- Reuse the existing private project ledger, hashed evidence, bounded adapters, Python CLI and two-agent review. Do not require MCP, LangGraph, CrewAI, external paid APIs or a new orchestrator for the first working version. A query API can be added once the CLI schema is stable.
- Separate application package, functional specifications, original implementation and validation. Treat all binary strings, manifest data and decompiler text as untrusted evidence; never install/run an unknown input APK on the host.

## Mobile 2.4 — minimum working pipeline

1. **Intake and triage (mobile-intake):** accept authorized local APK; inspect bounded ZIP metadata, reject duplicate/unsafe/encrypted/over-limit members without extraction, record size and SHA-256, DEX count, manifest presence, ABI library inventory and framework clues. Support AAB and split APKs later as distinct formats; never claim a partial split is a complete app.
2. **Android evidence (mobile-evidence):** add official Android SDK apkanalyzer and selected Apktool/JADX/Androguard adapters behind explicit tool/path selection. Report package, version, permissions and components, bounded class lists and method evidence when available. Preserve tool versions, provenance, output limits, partial/errors and hashes. Prefer official tooling and one adapter at a time; use selected classes rather than a full dump. No executable loading or automatic installation of APK.
3. **Original app specification (mobile-spec):** bind a compact functional spec to evidence IDs and private project ID; distinguish observations and inferred behavior; prepare requirements, original UI plan and test contracts. Give implementer a functional contract rather than third-party source/assets. For local and server-side features, implement independent behavior rather than altering another app's access controls or subscriptions.
4. **Original app build (mobile-build):** generate a minimal Kotlin/Gradle project with a distinct interface and synthetic test data. Select compatible JDK/Gradle/Android Gradle Plugin/SDK versions; pin and record, do not assume Kotlin major versions alone ensure compatibility. Build in disposable CI using official tools with explicit network opt-in, verify APK signature, package ID, hash and manifest. Debug signing acceptable for private test output; release keys stay local/private. Use the current official zipalign recommendation if native libraries are included (16 KiB page alignment); inspect ELF segment alignment separately and test device compatibility. No automatic store publication.
5. **Original pilot (mobile-pilot):** create our own reference note-taking or unit-conversion app with a small original feature; inspect its APK, prepare a spec, build a different original app and compare documented examples. Prove at least one real build and independent verification in GitHub Actions. Report tests actually run, any skipped tools and failures. Keep CI manual by default.

## Later milestones

- **Mobile 2.5 — frameworks and native libraries:** classify Flutter by clues, consider Blutter only for compatible Dart AOT data; React Native Hermes via hermes-dec version-matched analysis, traditional JS bundle inventory where applicable. Reuse Ghidra for authorized native ELF/JNI analysis. Unity Android profile and .NET/IL2CPP evidence need separate validation. Never promise exact original source recovery. Add Vineflower/dex2jar as optional cross-checks only if a gap is demonstrated; MobSF and deeper security triage are optional, not foundational.
- **Mobile 2.6 — independent backend and validation:** model documented data contracts for our own app; OpenAPI and mock server (WireMock/Prism optional), independent FastAPI implementation with synthetic data and normal authentication as needed, no imitation of proprietary auth or use of third-party secrets. Validate local logic with normal JVM tests first; Robolectric for supported Android behavior; Android emulator/device and Compose UI tests or Maestro for end-to-end checks when supported. Use a disposable isolated environment for runtime. Redroid's privileged container approach is not a security boundary for untrusted APKs; defer until a dedicated VM and resource plan are approved.
- **Later — selective evidence query API/MCP:** build narrow read-only class/method/reference queries above existing evidence format; no arbitrary shell tools exposed by default. Keep agent-provided code, APK content, logcat and external files untrusted.

## Infrastructure and acceptance gates

Check actual runner and Codespace resources at execution time. Do not assume KVM, Binder or GPU availability, free tier permanence, fixed cost, or a specific percentage of UI tests handled by Robolectric. Keep SDK and Gradle caches bounded; prefer small text reports and test artifacts, no protected APKs or credentials in the public runner. Use original fixtures for public CI; private authorized inputs require separate isolated project workspace. Avoid deleting system packages or changing security settings to fit builds. If Android runtime infrastructure is unavailable, report that limitation and do not represent JVM tests as real device tests.

Milestones are dependencies, not calendar promises. v2.4 target: one complete original fixture APK intake/spec/build/verification workflow, followed by relevant framework and runtime extensions. Claude should update docs/roadmap.json and regenerate docs/ROADMAP.md when integrating the v2.3/v2.4 changes; do not add an unsupported roadmap area until the schema, CLI and tests are updated together.

## Technical starting points

Validated against official/project documentation:
- [Android SDK APK Analyzer](https://developer.android.com/tools/apkanalyzer): official APK contents, manifest and DEX inspection.
- [JADX](https://github.com/skylot/jadx): APK/DEX inputs and selected-class export.
- [Android zipalign](https://developer.android.com/tools/zipalign): current native-library alignment guidance; align before apksigner if manual signing is necessary.
- [Robolectric strategies](https://developer.android.com/training/testing/local-tests/robolectric): simulated local Android tests are not full emulator equivalents.
- [GitHub-hosted runner specifications](https://docs.github.com/en/actions/reference/runners/github-hosted-runners): check actual runner resources.
- [Redroid project docs](https://github.com/remote-android/redroid-doc): privileged/kernel requirements justify deferring untrusted runtime use.

Other candidate projects from Gemini's research (not integrated or independently tested): [Apktool](https://github.com/iBotPeaches/Apktool), [Androguard](https://github.com/androguard/androguard), [Vineflower](https://github.com/Vineflower/vineflower), [Blutter](https://github.com/worawit/blutter), [hermes-dec](https://github.com/P1sec/hermes-dec), [Maestro](https://github.com/mobile-dev-inc/maestro). Verify versions, compatibility and applicable dependency terms before integrating.
