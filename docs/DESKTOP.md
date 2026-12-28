# Desktop programs: from an authorized file to an independent new program

This flow describes what a Windows or Linux command-line program does, and tests a new program against results recorded from the original. ReverseForge never runs the original.

## Steps

```bash
rf="python3 -m reverseforge.cli"; P=projects/my-app; D=$P/private/work      # P made with project-init
$rf desktop-route $P/inputs/tool.exe --ghidra-home "$GHIDRA_HOME" --authorized
$rf decompile $P/inputs/tool.exe --ghidra-home "$GHIDRA_HOME" --max-functions 2000 --out $P/runs/tool --authorized
$rf knowledge-import $P $P/runs/tool --authorized
$rf knowledge-pack $P --search "break" --authorized                          # one pack for each question
$rf oracle-request PACK inputs-only.json --out $D/kit --authorized           # run the kit in a separate VM
$rf oracle-import $D/kit/request.json observations.json --newlines lf --out $D/all.json --authorized
$rf desktop-cases-split $D/all.json --examples $D/ex.json --held-out $D/held.json --authorized
$rf desktop-spec-init --packet PACK --packet PACK2 --examples $D/ex.json --held-out $D/held.json --out $D/spec.json --authorized
$rf desktop-spec-check $D/spec.json --packet PACK --packet PACK2
$rf desktop-brief $D/spec.json --packet PACK --packet PACK2 --examples $D/ex.json --held-out $D/held.json --out $D/brief --authorized
$rf desktop-verify $D/spec.json new-source/ --packet PACK --packet PACK2 --examples $D/ex.json --held-out $D/held.json --image gcc:14 --out $D/report.json --authorized --allow-execution
```

`desktop-tasks` adds the same steps to a project ledger. The VM kit is explained in [Behavior comparison](BEHAVIOR_COMPARISON.md).

## Routing

`desktop-route` reads headers and searches fixed markers. It names each clue with its basis and confidence, says whether symbols or a PDB are present, and lists the fitting adapters with their tools.

| Found | Result |
|---|---|
| native PE or ELF, also Go, Rust and Qt | Ghidra, with a note on what it reads poorly |
| managed .NET | ILSpy |
| `.asar` archive of an Electron app | list of files; no adapter for its JavaScript |
| PyInstaller, single-file .NET | only the native loader is supported |
| UPX, Inno Setup, NSIS | reported and not unpacked |

A marker is only text in a file, so it can be missing or misleading.

## Specification

Each requirement is a sentence in your own words, with evidence IDs from the packets. Requirements marked `original` are your improvements; each needs a case of its own in `original_cases`. Statements with decompiler names are refused. Improvements must add something, such as a new option. A change to existing behavior counts as a miss.

## Independence

The brief holds requirements and examples, but no decompiled code, evidence IDs or held-out cases. Give only the brief to whoever writes the new program. ReverseForge cannot check what else they saw. The report also lists evidence functions that share 40 tokens in a row with the new source, ignoring names. That is a hint for a person, not proof either way.

## Verification

`desktop-verify` compiles C11 or C++17 sources without other libraries and runs every case at least twice in the same locked-down containers as `session-behavior`. Exit code, output and error text must match exactly, and each miss shows its first differing line.

| Status | Meaning |
|---|---|
| `all_met` | examples, held-out cases and new features all match |
| `held_out_missed` | only held-out cases differ: the examples did not show everything |
| `missed` | an example or a new feature differs |
| `inconclusive`, `build_failed` | no clean run |

Matching the cases is evidence for those inputs only. Programs with windows, files, network or time-dependent output do not fit yet.

## Pilot

`scripts/verify-desktop.py` runs the whole flow on `examples/desktop/timesheet.c`, an original program of 25 cited functions, for Linux and Windows, with and without symbols. The new program in `examples/desktop/rewrite` is written in C++ with another structure and two new reports. A deliberately wrong rule must be found. The same author wrote the original, the specification and the new program, so the pilot tests the tools, not independence. 

It passed for all four builds in [Actions run 52223197653](https://github.com/reverseai001/reverseforge-ai/actions/runs/52223197653): 19 of 19 examples, 13 of 13 held-out cases and 2 of 2 new features. The Windows program recorded its results on a hosted Windows runner, which is a disposable VM but has a network. The wrong rule was found each time.
