# v1.8 — Fabric metadata to mod-stack catalog

`mod-stack-plan` (v1.7) needs exact versions that a reviewer types by hand. This adapter reads the `fabric.mod.json` that mod authors already ship in their JARs, expands the declared ranges to the exact versions you supplied, and writes that catalog. The planner and its schema are unchanged.

```sh
reverseforge mod-fabric-catalog runs/intake.json runs/jars --authorized --out runs/stack.json
reverseforge mod-stack-plan runs/stack.json --authorized
```

## Intake
```json
{"schema_version": 1,
 "target": {"game": "Original fixture", "edition": "Java", "version": "1.20.1", "side": "client",
            "loaders": {"fabricloader": "0.15.11", "java": "17"}},
 "jars": ["core.jar", "addon.jar"],
 "requested": [{"id": "addon", "ranges": ["^3.0"]}],
 "overrides": {}}
```
JAR names are relative to the JAR folder and their order is the reviewer's preference, as in v1.7. `side`, the game version and the `fabricloader` version are required. `java` is needed only when a mod declares it; an undeclared environment value is never assumed.

## What it does
- `depends` on another mod becomes `requires` with the matching supplied versions; `breaks` becomes `conflicts`.
- `depends`/`breaks` on `minecraft`, `fabricloader` and `java` are checked against the target.
- A candidate that cannot be satisfied is listed in `excluded` with its reasons, never dropped silently.
- Each JAR is recorded with its size and SHA-256, plus the SHA-256 of its metadata.
- Status: `catalog_ready`, `catalog_partial` (something was excluded, or bundled JARs/aliases were not resolved) or `blocked` (a requested mod cannot be expressed; no stack file is written).

Range syntax: `*`, exact, `=`, `>=`, `<=`, `>`, `<`, `~`, `^` and a trailing `.x`. Spaces mean AND, array items mean OR. Rules were derived by reading fabric-loader's public [VersionPredicateParser](https://github.com/FabricMC/fabric-loader/blob/master/src/main/java/net/fabricmc/loader/impl/util/version/VersionPredicateParser.java) and SemanticVersionImpl. Contributor's implementation was derived independently; GPT review tested 30 version/range pairs against the public API of Fabric Loader 0.19.4 with no differences. No actual mod loader launch or game test.

## Limits
- Fabric schemaVersion 1 only. Forge, NeoForge and Quilt metadata are not read.
- Bundled JARs (`jars`) and `provides` aliases are reported, not resolved. A dependency met only that way shows as missing or unsupported.
- `recommends`, `suggests` and `conflicts` are advisory in Fabric and are listed, not enforced.
- Up to 64 JARs, 512 MiB each and 256 KiB of metadata. Strict JSON; duplicate keys are rejected.
- The planner's `game_versions` and `loaders` fields mean "satisfied on this target", so build a new catalog for another target.
- Author-declared metadata is untrusted and is not proof of compatibility or permission to redistribute. Nothing is extracted, loaded or run.

Integration review: ordinary ZIP containers only (ZIP64/multi-disk rejected), bounded central directory before opening the archive, Fabric lowercase identifier syntax, and self-break declarations treated as conflicts. The catalog remains a reviewer-supplied bounded plan, not the Fabric resolver. In particular, the stack planner conservatively rejects dependency cycles and aliases/bundles are not resolved. Consult the [official metadata specification](https://docs.fabricmc.net/develop/loader/fabric-mod-json) and loader version-specific behavior; older versions may differ (e.g. multi-component wildcard predicates). A manual smoke workflow tests the official 0.19.4 version API only, not game loading.
