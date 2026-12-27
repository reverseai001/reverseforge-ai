# v1.9 — Loader metadata to mod-stack catalog

`mod-loader-catalog` extends the v1.8 Fabric adapter to more loaders and feeds the same planner.

```sh
reverseforge mod-loader-catalog runs/intake.json runs/files --loader neoforge --authorized --out runs/stack.json
reverseforge mod-stack-plan runs/stack.json --authorized
```

The intake format is the one in [Fabric metadata](FABRIC_METADATA.md). `mod-fabric-catalog` still works and equals `--loader fabric`.

| Loader | File read | Required in `target.loaders` | Version rules |
| --- | --- | --- | --- |
| fabric | `fabric.mod.json` | `fabricloader` | Fabric ranges |
| quilt | `quilt.mod.json`, or `fabric.mod.json` without it | `quilt_loader` | [Quilt RFC 0002](https://github.com/QuiltMC/rfcs/blob/main/specification/0002-quilt.mod.json.md) |
| forge | `META-INF/mods.toml` | `forge` | Maven ranges, `mandatory` |
| neoforge | `META-INF/neoforge.mods.toml` | `neoforge` | Maven ranges, [`type`](https://docs.neoforged.net/docs/gettingstarted/modfiles/) |
| thunderstore | `manifest.json` in a ZIP | none | Exact, or newer with `accept_newer` |

Thunderstore covers BepInEx and MelonLoader packages published in [that format](https://wiki.thunderstore.io/mods/creating-a-package). The manifest does not name its team, so the intake adds `"teams": {"mod.zip": "Team"}`. IDs are `Team-Package`. List an installed loader as `"BepInEx-BepInExPack": "5.4.2305"`. `accept_newer` is a reviewer's choice, because the page read does not say whether a newer version satisfies a dependency.

Forge and NeoForge need Python 3.11 or newer for the standard TOML reader. The other loaders work on 3.10.

## Aliases and bundled JARs
- An alias (`provides`) resolves to the mod that declares it. The real mod and the alias provider conflict.
- Fabric and Quilt nested JARs are read in memory, up to 3 levels, 256 files, 32 MiB each and 256 MiB in total. A dependency met inside the same file needs nothing else; one met inside another supplied mod resolves to that mod.
- A bundled mod that cannot run on the target is not used as a provider.
- Two different providers for one ID exclude the dependent mod as `ambiguous_provider`, because the planner stores one ID per requirement.

`notes` lists what remains open, such as `bundled_version_choice` when files bundle different versions of one mod. Any open note makes the status `catalog_partial`.

## Mapping
Required dependencies become `requires`. `breaks` and `incompatible` become `conflicts`. An optional dependency adds a conflict only with supplied versions outside its range. A bare Maven version such as `1.0` accepts any version, as Maven does, and is listed as advisory.

## Limits
- Quilt `unless` conditions and grouped alternatives exclude the mod, with the reason.
- Forge and NeoForge `jarjar` files are read since v2.0 through `META-INF/jarjar/metadata.json`. Mods inside count like Fabric's nested JARs; plain libraries are listed in `bundled_libraries`. When no bundled version satisfies every declared range, the note is `jarjar_no_common_version`. JARs missing from that file are only counted. `loaderVersion` is reported, not enforced. NeoForge files that only have the older `mods.toml` are excluded.
- Thunderstore packages are planned as whole ZIPs, so file conflicts inside them are not detected.
- The planner still blocks dependency cycles, even where a loader allows them.
- SKSE and UE4SS have no dependency metadata to plan with. See [SKSE and UE4SS](SKSE_UE4SS.md) for their own checks.
- No loader, mod or game was run. Metadata is the author's declaration, not proof of compatibility or permission to redistribute.

Maven rules were compared with maven-artifact 3.9.11 through `scripts/verify-maven-ranges.py`. Quilt, Forge, NeoForge and Thunderstore results come from their documentation and were not compared with the loaders.
