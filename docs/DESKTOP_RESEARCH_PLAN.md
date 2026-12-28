# Desktop reverse engineering: research integration plan

Research input: Gemini Neon High report supplied by project owner (not Deep Research). GPT architecture review; implementation pending. Companion to MOBILE_PLAN.md; do not restart v2.3 or change mobile/modding priorities. This document is a proposal, not a release or validation result.

## Baseline (v2.2)
Already implemented: format/header inventory, optional rabin2, Ghidra headless and bounded call/data references, ILSpy/JADX/JVM adapters, evidence packs and autonomous project ledgers, DWARF/PDB/Ghidra layout evidence, template drafts, Z3 optional, isolated candidate behavior comparisons and VM oracle kit/import. Some have real fixture cloud checks; consult STATUS.md for exact limits (269/269 v2.2 cloud tests; actual Windows VM pending). Do not replace these with a second framework. No actual third-party application reconstruction or game mod claim.

## D1 — persistent per-project knowledge index (next desktop increment after current v2.3 scope)
- Build on existing report and evidence formats, rather than duplicate parsers. Local SQLite index (optional FTS5 with deterministic fallback); one index per authorized project and binary SHA-256, schema version, tool version, export hash and analysis configuration. Index functions, existing reference edges, types, strings/imports if available. Preserve observed/inferred/unknown and evidence IDs; reject mismatched binary identities.
- Incremental import and cache keyed by input and configuration, bounded pagination and deterministic ordering; atomic rebuild/recovery, no raw binaries or private database in public Git. No vector DB, web service, or provider required for MVP.
- CLI search and neighborhood queries, context packs by feature/function and byte/token *estimate* budget. Preserve uncertainty, original evidence and missing/truncated markers, cycle-safe graph traversal (SCCs or bounded traversal). Treat imported text as data, not instructions; never silently delete compiler/error behavior to shorten pseudo-code.
- Acceptance: original compiled C/C++ and managed fixtures; deterministic repeat import, malformed reports and project-crossing rejected, cycle/large synthetic graph tests, bounded export, context retrieval against known tasks. Report time, RAM, estimated tokens, recall and omissions vs existing packets, not promised savings.

## D2 — format-specific routing and quality improvements
- Extend existing triage results into an explainable plan; native PE/ELF -> existing Ghidra; managed .NET -> existing ILSpy; Electron -> evaluate official ASAR metadata/inventory adapter, and Qt/Go/Rust -> inspect metadata when useful. Distinguish detection confidence, absent tool and unsupported format. No unpack-and-execute workflow.
- Evaluate Detect It Easy/LIEF as optional static adapters only if they improve current header inventory. Ghidra PyGhidra is an optional integration, not an automatic replacement of validated headless scripts. Evaluate function identification to label known libraries, never silently discard ambiguous matches.
- Acceptance: original representative fixtures, wrong/missing format detection, bounded output, tool versions and coverage. Document actual framework-specific limitations rather than arbitrary percentages.

## D3 — independent functional reconstruction pilot
- Finish existing v2.3 VM oracle and end-to-end scope first. Use small original CLI utility, built with and without symbols; analyze, create independent functional spec and new implementation, then compare outputs on held-out cases, edge cases, and regressions using existing oracle/behavior tools. Original target execution only in separately authorized disposable isolated environment, never by routine GitHub Actions or on the development host. New GUI design for GUI pilots.
- Optional further research: bounded user-authorized coverage import from isolated original fixtures, version comparison/diff using BinExport/BinDiff offline data; cache reuse only with verified matches. No automated equivalence claims, no access-control bypass. Limit tests to benign functional behavior; no credential or secret capture.
- Acceptance: reproduce command-line output/features on chosen test suite, report misses and limits; passing finite cases is not general equivalence.

## D4 — research backlog (not mandatory runtime)
- LLM4Decompile and academic benchmarks on original small functions: compare compilation and behavioral correctness, inference costs and privacy with existing models. No mandatory GPU or third-party API; opt-in only. Test provenance and availability before adopting weights or dependencies.
- RTTI/vtable evidence and class inference on original C++ fixtures when existing type readers lack symbols; mark inferred types and incomplete coverage. Evaluate external tools case by case.
- Optional semantic search/embeddings, model-independent context query server (MCP) and version matching after deterministic CLI proves useful. Use explicit per-project access; read-only by default. No assumptions that GUI or cloud chat can connect directly.
- Optional commercial adapters only with available authorized licenses, not core dependencies. Avoid adding heavy databases, multiple container stacks and new orchestration framework prematurely.

## Corrections to research assumptions
- Reported reconstruction percentages, token savings, GPU estimates, runner memory and 16-week schedule are not measured in this project. Treat them as hypotheses, not commitments. Measure workflows on actual fixtures and record hardware; no universal recovery percentage or free cloud guarantee.
- No automatic claim that all third-party projects listed have permissive licenses or that every vendor/version supports headless automation. Check actual candidate version/license and API before integration. Use existing personal-use guidance.
- Ordinary call graphs can contain cycles; simple topological ordering is insufficient. Preserve evidence, use bounded or SCC-aware ordering.
- SQLite is chiefly a private local artifact, not a Git collaboration format; export bounded redacted Markdown/JSON via existing ledger/receipts. Use per-project identity and private authorized storage.

## Reference documentation (checked selected fundamentals)
- Ghidra Headless: https://github.com/NationalSecurityAgency/ghidra/blob/master/Ghidra/RuntimeScripts/support/analyzeHeadlessREADME.md
- PyGhidra: https://github.com/NationalSecurityAgency/ghidra/blob/master/Ghidra/Features/PyGhidra/src/main/py/README.md
- ILSpy CLI: https://github.com/icsharpcode/ILSpy/blob/master/ICSharpCode.ILSpyCmd/README.md
- SQLite FTS5: https://www.sqlite.org/fts5.html
- Candidate research references (not independently validated in runtime): https://github.com/albertan017/LLM4Decompile ; https://github.com/google/bindiff ; https://github.com/horsicq/Detect-It-Easy ; https://github.com/lief-project/LIEF

Implementation agent: finish current branch and submit for review; reconcile D1–D4 with docs/roadmap.json in the next available desktop milestone, avoiding duplicate tasks and collisions with the Android milestones. Keep docs/STATUS.md factual and CI manual by default. Keep mods active as a separate track.
