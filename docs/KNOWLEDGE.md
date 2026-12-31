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

**In the Studio (4.5.0)** nothing has to be imported: when an analysis ends, its result enters the index. `knowledge-gather P --authorized` does the same for jobs that were finished before.

| Job | Reads | Needs |
|---|---|---|
| `map` | functions, who calls whom, and the texts and outside functions that each uses, of a PE (x86, x64) or ELF (x64, ARM64) program, in seconds and without code; see [BENCHMARK.md](BENCHMARK.md), section 13 | Capstone |
| `outline` | classes with members, who uses whom, texts, dependencies of .NET, JAR, APK, DEX, PE and ELF, from the program's own tables. For native programs only imports, exports and texts | nothing |
| `source` | the same with source code | ILSpy or JADX |
| `decompile` | functions of native programs; with `functions`, only the chosen ones, kept as an own kind of reading that never replaces a whole one | Ghidra |

With `since`, `map` also compares the new version with an older file ([MEMORIA.md](MEMORIA.md)). `knowledge-show` then says of a function that it is the same in the older version, and where its code and notes are.

A search without `--binary` looks through every program of the project.

The run must be inside the project's `runs/` folder. Ghidra runs and Android runs from `apk-evidence` can be imported. When several binaries are indexed, choose one with `--binary` and the first characters of its hash.

| Command | Answer |
|---|---|
| `knowledge-search` | names, sizes and one matching line; every word must match, also as a prefix |
| `knowledge-list` | every entry by name, in pages |
| `analysis-steps FILE` | what a file of the project is, and which analyses fit it and why |
| `analysis-report FILE --authorized` | a Markdown report: facts, analyses and notes, with observed, inferred and guessed apart |
| `knowledge-show` | one function, type or fact, with direct callers and callees |
| `knowledge-neighbors` | names and distances around a function, without code |
| `knowledge-pack` | an evidence packet for one question |
| `knowledge-status --verify` | whether index and run files still agree |
| `knowledge-rebuild` | new indexes from all runs in the project, for example after damage |

## Context packs

A pack starts with the functions you name with `--id`, or with the best search matches. It adds their callees, nearest first, up to `--depth` (3 by default). Then it adds who calls the starting functions, and what those callers use directly, unless a starting function has more than four callers. `--direction callees`, `callers` or `both` choose otherwise. Whole functions are left out when `packet.json` would exceed `--max-bytes`; only the first one may be shortened. `selection.omitted` names up to 30 functions left out and why: `size`, `depth`, `library_stub`, `no_code` or `function_cap`.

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

`scripts/verify-knowledge.py` builds two original programs, runs Ghidra 12.2 on them and asks eight questions about each. The questions were written before the first measurement of that program. For each question it is known which functions a reader needs.

Needed functions included, questions complete, and average packet size:

| Program | All functions (up to 100) | Pack, v2.5 | Pack, v2.6 |
|---|---|---|---|
| greenhouse, Linux | 34 of 34, 8 of 8, 88.2 kB | 34 of 34, 8 of 8, 4.4 kB | 34 of 34, 8 of 8, 8.8 kB |
| greenhouse, no symbols | 34 of 34, 8 of 8, 87.9 kB | 25 of 34, 4 of 8, 13.0 kB | 25 of 34, 4 of 8, 20.8 kB |
| timesheet, Linux | 38 of 38, 8 of 8, 59.4 kB | 29 of 38, 3 of 8, 3.8 kB | 38 of 38, 8 of 8, 9.0 kB |
| timesheet, Linux, no symbols | 38 of 38, 8 of 8, 58.5 kB | 19 of 38, 3 of 8, 3.0 kB | 32 of 38, 6 of 8, 7.9 kB |
| timesheet, Windows | 38 of 38, 8 of 8, 147.4 kB | 29 of 38, 3 of 8, 4.7 kB | 38 of 38, 8 of 8, 12.8 kB |
| timesheet, Windows, no symbols | 38 of 38, 8 of 8, 148.4 kB | 28 of 38, 4 of 8, 9.0 kB | 36 of 38, 7 of 8, 17.5 kB |

- The packs of v2.6 are larger, because `around` adds callers. On greenhouse that brought nothing. Use `--direction callees` for the smaller pack.
- The questions for timesheet came first, but its output was used to improve the tool: tables of strings and functions, `main` in stripped Linux programs, and searching 540 and 0x21c as one number. The timesheet numbers of v2.6 are therefore not an independent test.
- The Windows rows use a build made with Zig. With GCC in [Actions run 52223197653](https://github.com/reverseai001/reverseforge-ai/actions/runs/52223197653) v2.6 included 38 of 38 with symbols and 32 of 38 without them, in 14.7 and 15.9 kB.
- "All functions" packets are indented, which makes up about a quarter of their size. On Windows even 30 functions covered every question, because the program's own code comes first in the file.
- These are two small programs with one search for each question. They do not predict results for other programs.

## Limits

- Without symbols, only strings, numbers and library calls can be searched. One search often starts too far from the answer; follow `knowledge-neighbors` and make a second pack by ID.
- The index cannot find what the decompiler lost. In the test program Ghidra dropped the checksum constant from its output, so searching for that number finds nothing.
- Strings are found when they appear in the code, or when a function reaches them through data: directly or through a table of up to 24 pointers or offsets. Finding a table is a guess from its shape. Variables that two functions share are not followed.
- A compiler can change a number: `> 540` may be stored as `>= 541`, and then 540 is not found.
- Ghidra exports up to 5,000 functions for each run (`--max-functions`), and packs hold at most 100.
- Indexes made with v2.5 need `knowledge-rebuild`. Decompile again to get strings and functions from tables.
- Android runs have no call references, so their packs contain only the chosen classes.
- ILSpy, JADX and javap reports from `tool-inspect` cannot be imported yet.
- The cache saves reading, not computing: a repeated request does the same work. In a test with 5,000 made-up functions it took 0.2 seconds by ID and 0.8 seconds by search.
- Token counts are estimates of one token for each three bytes, not the count of any model.
- The project lock works on one Linux or macOS computer. Do not put the index on a shared or synchronized drive.
