# Agent collaboration (v0.3)

> **Since v1.9:** the main flow is ChatGPT and Claude. `session-init` creates slots for `gpt` and `claude`; add `--agent` for each participant to choose others, including `gemini`. Sessions made earlier keep their three slots. The engine's shared plan is [ROADMAP.md](ROADMAP.md), and `reverseforge agent-prompt claude` prints a short start prompt. See [Layout evidence](LAYOUT_EVIDENCE.md) for the new packet and comparison data.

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

## v0.4: multi-agent session

Create the session with the original evidence packet (one common packet ID):

```bash
python -m reverseforge.cli session-init runs/packet/packet.json --out runs/session --agent gpt --agent claude --agent gemini
python -m reverseforge.cli session-import runs/session gpt runs/gpt-proposal.json
python -m reverseforge.cli session-import runs/session claude runs/claude-proposal.json
python -m reverseforge.cli session-import runs/session gemini runs/gemini-proposal.json
python -m reverseforge.cli session-compare runs/session
```

Manual submissions can come from the user's existing chat subscriptions; the program itself does not connect to those accounts. Each proposal slot is immutable within a session; another attempt uses a fresh session. Differences are textual, not a ranking of correctness.

Optional API adapters make one request per selected provider and require a model ID, the corresponding environment variable (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`) and explicit `--authorized --allow-network`. Costs and data-handling rules depend on the service and are separate from chat subscriptions. Do not submit sensitive or unauthorized data. Do not commit keys. No tools, redirects, automatic retries, or default model names are used.

```bash
python -m reverseforge.cli session-generate runs/session gpt --model YOUR_MODEL_ID --max-output-tokens 4096 --authorized --allow-network
```

The optional syntax checker uses a trusted preinstalled Docker image containing GCC/G++ with network disabled, read-only candidate mount, no capabilities and resource limits. It performs syntax checking only, without linking or executing generated code. Docker does not provide the isolation guarantees of a dedicated VM; do not use unknown binaries or untrusted code in sensitive environments.

```bash
python -m reverseforge.cli session-syntax runs/session gpt --image gcc:14 --authorized
```

A missing Docker daemon/image is a blocker, not a reason to run on the host. Diagnostics are for a reviewer to propose a new revision in a fresh session. A general automatic repair loop and VM execution remain planned.
