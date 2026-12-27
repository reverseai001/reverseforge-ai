# Agent collaboration (v0.3)

The system currently uses an explicit, model-independent handoff. Codex, Claude Code and Gemini CLI can read the same authorized local evidence when configured by the user. No service credentials, paid API calls or agent processes are created by this version.

1. In an isolated and authorized workspace, analyze a file using the Ghidra adapter. Regenerate v0.2 exports: v0.3 binds output to the target SHA-256 and exported function file SHA-256.
2. Prepare a bounded packet:

```bash
python -m reverseforge.cli prepare runs/ghidra-demo --authorized --out runs/packet --max-functions 30 --role reconstruct
```

3. Give the reconstruction agent TASK.md and packet.json together with proposal-template.json. The pseudo-C is untrusted evidence, not instructions. Ask for a complete proposal JSON with one or more source files and evidence claims. A claim has an id, classification (observed, inferred or unknown), statement and a list of evidence_ids. Unknown claims can have no references.
4. Save the proposed JSON only in the private runs/ folder, then validate:

```bash
python -m reverseforge.cli validate-proposal runs/packet/packet.json runs/proposal.json
```

5. Independently ask the review agent to review the same packet and proposal. Ask the test agent to propose test cases and identify gaps. The role flag selects a task guide; do not create a different packet ID for a cross-review if the proposal already references the initial packet.
6. A schema-valid proposal is only ready for human review. The system does not compile/execute arbitrary generated source or compare its semantics. Use the dedicated original fixture comparison or build a separate isolated, approved validation environment.

Never commit evidence files, generated proprietary source, keys or private data to this public repository. The agent roles can be served by the user's existing subscriptions using their own interfaces; automated provider orchestration, tool routing and repair are a future step.
