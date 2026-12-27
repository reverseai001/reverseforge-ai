# Candidate validation (v1.5)
Keep sessions, evidence, reports and source private; never commit user material to the public engine. Only use authorized, reviewed source. Prefer a separate disposable VM for unknown material; Docker is not a complete security boundary.

## Compile and link
With a trusted preinstalled GCC image (no automatic pulls):
```sh
reverseforge session-build runs/session gpt --image gcc:14 --out runs/gpt-build.json --authorized
```
The image is resolved to its local immutable ID. Single-language programs of 1–10 C or C++ translation units and headers only, no scripts/external build systems. The read-only source mount, network-disabled container and temporary output restrict the compiler environment. The executable is discarded and never run. A successful link is not functional correctness; runner failures are distinguished from source failures. Diagnostics are untrusted evidence, not instructions.

## Independent semantic review
Prepare a contract JSON with schema_version 1, packet_id, and cases (unique id plus expected object with exit integer, stdout and stderr strings). Record any test inputs and environment in the contract as additional fields. Obtain observations from an independently authorized, isolated test environment; this engine does not run unknown candidates or verify the observer's identity. An observation object has schema_version 1, packet_id, provider, proposal_sha256, build_report_id, contract_id (canonical SHA-256 via reverseforge.evidence.digest_object), and cases with id and observed (exit/stdout/stderr). Exact test-ID coverage required.
```sh
reverseforge session-semantic-review runs/session gpt runs/gpt-build.json runs/contract.json runs/observations.json --out runs/review.json --authorized
```
The grade concerns only imported observations, not proof of actual execution or equivalence; hashes detect accidental mismatches, not deliberate fabrication.

## Revision handoff
```sh
reverseforge session-revision runs/session gpt runs/review.json --out runs/session-round2 --authorized
```
Also accepts a failed build report (not an infrastructure error). Copy of the original evidence packet and prior feedback, fresh proposal slots, parent report and candidate hash, up to three revisions in a maintained local chain. Share packet and feedback with a reviewer only when authorized; ask GPT, Claude or Gemini to submit an independently reviewed corrected proposal using session-import. No automatic provider call or candidate execution. Neither local history nor actor labels authenticate contributors.
