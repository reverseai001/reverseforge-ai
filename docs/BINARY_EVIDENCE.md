# Binary evidence (1.3)

Only analyze authorized files. Binary input is untrusted; use isolated environments, never native execution of user binaries. Keep input/report outside public Git. Initial adapters are ELF only (angr CFG restricted to AMD64). Neither command executes the target natively or accesses external providers. Run in an isolated environment with a wall-time and resource limit (example: Linux timeout); parser and lifter bugs remain possible.

## DWARF structure evidence

```bash
python -m pip install -e '.[dwarf]'
timeout 60 reverseforge dwarf-layout inputs/authorized.elf ForgeStats --authorized > runs/layout.json
```

Reads local debug metadata only, with debug-link following disabled. Reports exact named structure declarations and DIE offsets, byte sizes, constant field offsets and unknown fields. Multiple declarations are ambiguous rather than silently selected. No debug metadata is normal for stripped release games; this feature does not infer structures from memory access patterns. Bitfields, computed locations and complex type sizes may remain unknown. Padding and ABI layouts require human review.

## Static control flow with angr

Use a separate virtual environment (Claripy's solver constraints may conflict with the standalone Z3 extra):

```bash
python -m venv .venv-angr
.venv-angr/bin/pip install -e '.[binary]'
timeout 60 .venv-angr/bin/reverseforge angr-cfg inputs/authorized.elf cap_score --authorized > runs/cfg.json
```

Named symbol with a known size is required. Reports addresses relative to the rebased symbol and observed edges between blocks; excludes unresolved indirect/external control flow. Static CFG is not proof of reachability or completeness. The first version does not recover function addresses from stripped binaries. The optional manual GitHub workflow compiles the repository's original fixture and verifies DWARF layout and static CFG. It also symbolically emulates the fixture's pure unsigned clamp function via VEX/Claripy (no native target execution), with an address boundary, path/step caps and a wall-clock cap; compares return values and checks path coverage. No arbitrary executable symbolic emulation interface is exposed. Unknown binaries require a separate controlled VM and explicit approval for dynamic analysis.

The binary extra pins bitstring 4.3.1 because PyVEX 9.2.183 uses ConstBitStream (removed in bitstring 5.0). The first cloud smoke exposed that incompatibility.
The second cloud smoke exposed a C lexer API change. Pin pycparser 2.22 and cffi 2.0.0 for the pinned angr release.

Verified cloud smoke: https://github.com/reverseai001/reverseforge-ai/actions/runs/52145136139. 109 tests passed; original ForgeStats size 12, offsets 0/4/8, stripped-debug absence correctly reported; CFG 4 blocks/4 edges; two symbolic paths covering all 32-bit inputs under the fixture model.
