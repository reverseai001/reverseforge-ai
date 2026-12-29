# Android: from an authorized APK to an original app

The path reads an APK that you own or may analyze, records evidence, and builds a different, original app from a written specification. The analyzed APK is never installed or started, and none of its code or assets goes into the new project.

Keep APKs, evidence and specifications in `inputs/`, `runs/` or the private project folder. They do not belong in this repository.

**In the Studio (4.9)** the page Android goes the same way step by step. Notes about classes, kept with **Guardar como evidência** in Engenharia reversa, become the requirements; functions with examples and the logic can be written there or pasted from the answer of an agent; the build is a job. On the command line this is `app-draft`; `apk-unpack` takes the APKs out of an `.apks` or `.xapk` that belongs to a project.

## What you need

| Step | Tools |
|---|---|
| `apk-intake`, `apk-classes`, specification, project files | Python only |
| `apk-evidence` | Android SDK command-line tools (`--sdk`), or JADX (`--tool jadx --jadx PATH`) |
| `app-build` | Android SDK platform 36 and build-tools 36.0.0, Gradle 8.14, Java 17 or later |
| `app-verify` | the same SDK |

Generated projects pin Android Gradle Plugin 8.13.2 and Kotlin 2.2.21.

## Commands

```bash
rf="python3 -m reverseforge.cli"; SDK=$HOME/Android/Sdk
$rf project-init projects/my-app --slug my-app --title "My app" --authorized        # private ledger; see PROJECTS.md
$rf app-tasks projects/my-app --authorized                            # adds the six steps, in order
$rf apk-intake inputs/app.apk --authorized
$rf apk-classes inputs/app.apk --contains converter --authorized
$rf apk-evidence inputs/app.apk --class org.example.Converter --sdk $SDK --out runs/app --authorized
$rf prepare runs/app --out runs/app-packet --authorized
$rf app-spec-init runs/app-packet/packet.json --out runs/spec.json --authorized
$rf app-spec-check runs/spec.json runs/app-packet/packet.json
$rf app-scaffold runs/spec.json runs/app-packet/packet.json --out projects/new-app --authorized
$rf app-build projects/new-app --sdk $SDK --trusted-build --allow-network --run-tests --out runs/build --authorized
$rf app-verify runs/build projects/new-app --sdk $SDK --authorized
```

The packet has the usual format, so sessions, proposals and reviews by two agents work on it.

## Reading results

**Intake.** `read` is a complete base APK. `split_only` is one part of a split app and cannot be used as evidence. AAB, APKS and XAPK files are named as `unsupported_format`. `signature_schemes` lists the schemes that are present; intake does not check whether they are valid. Permissions are the ones the manifest declares. Android can add implied ones.

**Frameworks.** Each entry is a hypothesis from file names, always marked `inferred`. It can miss a framework whose files were renamed.

**Evidence.** Facts about the package have IDs such as `A0001`, and classes have `F0001`. An inferred fact cannot support an observed claim or requirement. Smali from `apkanalyzer` follows the bytecode. JADX output is an approximation. Neither is the original source.

**Specification.** Write requirements in your own words. Each one is `observed`, `inferred` or `original`, and the first two need evidence. Each function needs at least two examples with exact results. The new app must have its own package name. The check covers structure, references and types; only a reviewer can tell whether a statement really follows from its evidence.

**Project.** You write `Logic.kt`; every other file is generated. Before each build and verification, the specification is validated again and every generated file is compared with a new copy, so an edited `spec.json` with a matching manifest still has to be valid. The project records the ID of its evidence packet. Add `--packet` to check the specification against the packet itself. The app is one plain form with fields, a button and a result for each function.

**Build.** `--trusted-build` is required, also when no tests run. With it you confirm that the machine is disposable, that you reviewed the project, and that you trust the SDK, Gradle and its cache. See [Build safety](#build-safety). `--run-tests` also runs `Logic.kt`; without it the status is `built_untested`.

| Status | Meaning |
|---|---|
| `built_and_tested` | every example of the specification appears once in the results and passed |
| `tests_failed` | at least one example failed |
| `tests_incomplete` | a result is missing, repeated or unexpected, or the test run ended with an error |
| `dependencies_unavailable` | Gradle could not get a plugin or library; nothing was verified |
| `build_failed` | any other failure |

**Verification.** It reads the finished APK again and compares package, versions, SDK levels, permissions, components, source and hash with the specification and the build report. It also runs `apksigner` and the 16 KiB `zipalign` check. Test results are copied from the build report. That report is a local receipt, not authenticated proof: anyone who can edit the folder can change it.

## Build safety

The temporary folder is not a sandbox. Gradle, its plugins, the compiler and the tests run as your user, and can read your files and use the network.

- `--allow-network` controls only Gradle's own downloads. Without it Gradle gets `--offline`, but other code in the build could still use the network.
- The build gets a new home, temporary, Android and Gradle folder. Tokens, proxy settings, `GRADLE_OPTS`, `JAVA_OPTS` and `JAVA_TOOL_OPTIONS` are not passed on. `--inherit-java-options` passes `JAVA_TOOL_OPTIONS`, for example for a proxy; its value is removed from the saved log.
- `--gradle-home` uses an existing cache, which an offline build needs. A folder with `gradle.properties` or init scripts is refused, and so is a Gradle installation with init scripts. The contents of the cache are not checked.
- Plugin and library versions are pinned, but their checksums are not.

## Limits

- The unit tests run on a Java VM. They are not device tests. No emulator or device was used.
- The examples show equal results for those inputs only.
- Generated apps have no storage, network, navigation or custom design yet.
- A shrunk APK has renamed classes, so finding the right one takes manual work.
- Release signing and store publication are out of scope.

`scripts/verify-android.py` runs the whole path with the two original apps in `examples/android/`.
