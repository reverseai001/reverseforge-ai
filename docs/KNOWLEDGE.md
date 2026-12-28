# Knowledge index and context packs

A packet with every function of a program is large, and an agent pays for all of it with every question. The knowledge index keeps what was already exported in a small local database, so an agent can search first and then read only the functions that matter.

Each project has its own index in `private/knowledge/`, with one SQLite file for each analyzed binary. Nothing leaves the computer, and no service or extra package is needed. The folder is ignored by Git.

## Use

```bash
rf="python3 -m reverseforge.cli"; P=projects/my-app        # made with project-init
$rf decompile $P/inputs/tool --ghidra-home "$GHIDRA_HOME" --out $P/runs/ghidra --authorized
$rf knowledge-import $P $P/runs/ghidra --authorized
$rf knowledge-search $P "event check"
$rf knowledge-show $P F0040
$rf knowledge-neighbors $P F0040 --depth 2 --direction both
$rf knowledge-pack $P --search "event check" --max-bytes 32000 --authorized
```

The run must be inside the project's `runs/` folder. Ghidra runs and Android runs from `apk-evidence` can be imported. When several binaries are indexed, choose one with `--binary` and the first characters of its hash.

| Command | Answer |
|---|---|
| `knowledge-search` | names, sizes and one matching line; every word must match, also as a prefix |
| `knowledge-show` | one function, type or fact, with direct callers and callees |
| `knowledge-neighbors` | names and distances around a function, without code |
| `knowledge-pack` | an evidence packet for one question |
| `knowledge-status --verify` | whether index and run files still agree |
| `knowledge-rebuild` | new indexes from all runs in the project, for example after damage |

## Context packs

A pack starts with the functions you name with `--id`, or with the best search matches. It adds their callees, nearest first, up to `--depth` (3 by default). Whole functions are left out when `packet.json` would exceed `--max-bytes`; only the first one may be shortened. `selection.omitted` names up to 30 functions left out and why: `size`, `depth`, `library_stub`, `no_code` or `function_cap`.

A pack is a normal evidence packet with the usual evidence IDs, so sessions, proposals and reviews work on it. It is stored in `runs/packs/`. The same request returns the same pack and packet ID, so an agent that already has it does not need to read it again.

## Trust

- Answers from `knowledge-search`, `-show` and `-neighbors` carry `"basis":"index"`. They are hints from the stored index and are not checked against the run each time. Cite evidence from a pack.
- Every `knowledge-pack` request checks and reads the run again, selects the functions from it and builds the packet from it. A changed index cannot change the code, the selection or the names of omitted functions.
- A stored pack is used only when all its files are byte for byte what was just built. A valid `packet_id` is not enough, because anyone who edits a packet can compute a new one. A pack that differs is refused and left in place for review.
- When the run, its settings or a layout report changed, the old pack is not returned.
- Symlinks are refused in runs, packs and the knowledge folder.
- These checks protect against mixed-up, stale and edited copies. They cannot help if someone replaces the run itself, with matching hashes, and imports it again.
- An index copied from another project or binary is refused.
- Importing the same run again changes nothing. A new export, tool version or setting is stored as another run, and the newest run is the default.
- Importing a known run compares it with the stored entries and reports a difference.
- An import happens completely or not at all. A rebuild replaces the old index only when it is finished.
- Code that Ghidra exported is marked `observed`, types are `inferred`, and functions that failed are `unknown`. Calls are Ghidra's inference; missing or cut references are marked.

## Measured

`scripts/verify-knowledge.py` compiles an original program of about 80 functions, runs Ghidra 12.2 on it, and asks eight questions that were written before the first measurement. For each question it is known which functions a reader needs.

| Build | Evidence | Needed functions included | Questions complete | Average size |
|---|---|---|---|---|
| with symbols | current packet, 30 functions | 16 of 34 | 2 of 8 | 25.7 kB |
| with symbols | current packet, all functions | 34 of 34 | 8 of 8 | 88.2 kB |
| with symbols | context pack, depth 3 | 34 of 34 | 8 of 8 | 4.4 kB |
| without symbols | current packet, 30 functions | 16 of 34 | 2 of 8 | 25.1 kB |
| without symbols | current packet, all functions | 34 of 34 | 8 of 8 | 85.9 kB |
| without symbols | context pack, depth 3 | 25 of 34 | 4 of 8 | 13.0 kB |

Part of the saving is only formatting: the current packets are indented, and without that the four sizes would be 19.1, 65.9, 18.8 and 64.4 kB. Packs also leave out references to stack slots.

The default depth was changed from 2 to 3 after the first measurement, so the table is not an independent test of that choice. It covers one small program with one search for each question. It does not predict savings for other programs.

## Limits

- Without symbols, only strings, numbers and library calls can be searched. One search often starts too far from the answer; follow `knowledge-neighbors` and make a second pack by ID.
- The index cannot find what the decompiler lost. In the test program Ghidra dropped the checksum constant from its output, so searching for that number finds nothing.
- Strings and imports are found only where they appear in exported code or calls. There is no separate string table, and references to data are not followed.
- Ghidra exports at most 500 functions for each run, and packs hold at most 100.
- Android runs have no call references, so their packs contain only the chosen classes.
- ILSpy, JADX and javap reports from `tool-inspect` cannot be imported yet.
- The cache saves reading, not computing: a repeated request does the same work. In a test with 5,000 made-up functions it took 0.2 seconds by ID and 0.8 seconds by search.
- Token counts are estimates of one token for each three bytes, not the count of any model.
- The project lock works on one Linux or macOS computer. Do not put the index on a shared or synchronized drive.
