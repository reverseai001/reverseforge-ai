# Status

## 0.1.0 — implemented
- Standard-library Python CLI; SHA-256 and header-based ELF, PE/.NET, ZIP/APK/JAR, Mach-O candidate, Wasm identification.
- Optional readelf/objdump commands; no target execution.
- JSON report with format, architecture, tool outputs and limitations.
- Original C fixture and independently written equivalent to illustrate behavioral test harness.
- Shared agent instructions for Codex, Claude Code and Gemini CLI.
- Manual-only GitHub Actions test workflow.
- Codespaces devcontainer configuration added; not yet built on GitHub.
- Experimental Ghidra export adapter implemented but not tested against real Ghidra; installation missing in the development environment.

## Planned (not implemented)
1. Install a pinned Ghidra distribution and validate the experimental adapter against the original fixture.
2. ILSpy/JADX adapters, each separately validated and enabled only if installed.
3. Evidence-backed function reconstruction, compiler diagnostics, byte/behavior comparison, bounded repair loop.
4. Restricted dynamic analysis using isolated VM workers and explicit per-project permission.
5. Modding adapters organized by game engine, prioritizing official SDKs and original mods.
6. Agent orchestration, local or external models, provider configuration and budgets. No provider APIs connected yet.
7. Web UI and export. Validate on original/authorized binaries before expanding.

## Next task
Install and test Ghidra adapter against the original C fixture, documenting its version, install command and output schema. Review before adding more tools.
