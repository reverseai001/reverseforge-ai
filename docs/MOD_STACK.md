# v1.7 — Mod stack planning and disposable restoration

Use private projects only. Research each candidate via ModScout first; verify the game build, edition, loader, actual mod file version, license/permission and published dependency/conflict information. This engine consumes an explicit reviewer-curated catalog, not a live package registry.

```sh
reverseforge mod-stack-release-files runs/release --authorized
reverseforge mod-stack-plan runs/stack.json --authorized
reverseforge mod-stack-rehearse runs/stack.json runs/fixture --authorized
```

## Input schema
JSON with schema_version 1; target {game, edition, version, loaders: {loader_id: exact_installed_version}}; requested [{id, versions: [exact_acceptable_versions]}]; catalog of candidates; optional overrides {relative_destination_path: winning_mod_id}. A candidate has id, version, game, edition, game_versions, loaders (each loader maps to an array of exact accepted versions), requires and conflicts (same format as requested), and files [{path, size, sha256}]. Explicit empty loader and dependency maps/lists mean no requirements declared, not verified absence. File destinations must be mapped according to the real loader instructions before planning; release receipt utility verifies single or multipart ZIPs and returns up to 256 file hashes (no extraction).

Version matching is exact, not inferred semantic-version ranges. Catalog order is reviewer preference: not an automatic newest-version ranking. Backtracking considers required transitive dependencies, exact installed loader versions and declared conflicts. Bound: 128 candidates / 64 IDs / 8 versions per ID / 2,048 catalog files / 5,000 search states. Search-limit is inconclusive. Dependencies install first; reverse order for removal. Same-byte identical shared files are reported, different bytes block unless the reviewer explicitly chooses a winning mod path. Winner installs after all other owners. Cycles, case-folding and file/directory collisions are blocked; no override for those. Unused overrides also block. Rejected attempts are diagnostics, not necessarily blockers of final chosen plan.

## Disposable file rehearsal
Fixture structure: base/ (initial original test files), payloads/MOD_ID/VERSION/DESTINATION (explicit reviewed payload). Validate each selected file against size and SHA-256, then use a fresh temporary copy. Record hashes after each installation; reverse writes in uninstall order, restoring earlier bytes and checking the initial file tree. Up to 16 MiB per file, 64 MiB combined source bytes, 512 snapshot entries. No modifications outside disposable temp folder; no script, executable, game, mod manager or real loader invoked. Empty directories, timestamps and permissions are not part of restoration evidence. No auto-download or release publication. Actual semantic conflicts, loader ordering rules, save compatibility, archive routing and runtime tests remain game-specific.

Run the original generated demonstration with `python scripts/verify-stack.py` after installing the engine. For a manual Nexus authenticated recent-metadata check from Codespaces with NEXUS_API_KEY already in environment, see `python scripts/verify-nexus-live.py --game "Skyrim Special Edition" --domain skyrimspecialedition --allow-network`. Never store the key in the public repo or print it. This check is not full-search or a mod compatibility test.
