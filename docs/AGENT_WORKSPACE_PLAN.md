# Agent Workspace, dependency management and local-first storage

Owner requirements recorded 2026-12-28. This is planning, not implemented functionality. It extends [HYBRID_PLAN.md](HYBRID_PLAN.md), visual reference PR #35, and the current roadmap. It takes precedence over prior proposals for automatic result upload or cache eviction. Execution location and storage are separate decisions.

## Priority: protect user files before real project use

The owner has a 5 TB private Drive, limited SSD, RTX 5070 12 GB, 32 GB RAM and Ryzen 5 7600X. A project may be completely local, even when Drive is connected. Choose a local workspace and disk budget first; no upload of project files, metadata or AI evidence without authorization. Never force cloud storage just to use local tools.

| Storage policy | Behaviour |
| --- | --- |
| Local only (default) | Work and results stay on chosen local disk; no Drive network operations for the project, including queue metadata. |
| Manual transfer | Keep files locally, preview exact selected files, bytes and destination, then upload only after the owner approves. Download/restore on request. |
| Sync, keep local | Owner explicitly opts into synchronization of chosen artifacts for a project. Verified remote copies never imply permission to evict local files. |

Cloud jobs may need remote staging. Explain the precise files, destination, privacy and retention before submission; refuse a local-only job routed to cloud until the owner explicitly chooses a compatible policy. HYBRID does not itself grant upload permission. Existing projects with ambiguous settings migrate to local-first (no surprise background upload or deletion), with a clear migration notice and explicit opt-in. Preserve existing receipts, manifests and files.

No automatic trash, deletion or replacement of user files, results, inputs or persistent Google Drive artifacts. No synchronization of local deletion to Drive or vice versa. Use immutable versions/receipts; a failed temporary upload is reported for explicit cleanup, not a license to delete a previous copy. Keep the user's existing Drive folder untouched. No automatic cache eviction of project data. An explicit cleanup preview lists affected paths, sizes, verified copies and active-job references; require separate confirmation. Original inputs and pinned results are protected even then. Temporary internal scratch may be managed only under an explicit bounded policy and never include originals or finished results. On low disk space, pause/refuse with an actionable explanation; never reclaim space silently. Test interruption, stale plans, symlinks/junctions, concurrent jobs, remote rename, missing copies, conflicts, full disk, failed verification, policy migration, and zero network calls for local-only. No real project use of old automatic persistence/cleanup paths until regression tests pass.

## Agent Workspace (Studio 3.0)

A modern chat area following the original visual direction in PR #35, not a clone of a proprietary client. Project-scoped threads and history, streamed messages and tool activity, attach files/folders from local or Drive, file-change diff, optional embedded terminal, model/effort from actual provider capabilities, new/resume/interrupt session, logs, approvals, and separate stop controls for conversational turns and worker jobs. Microphone dictation is optional (3.1), explicit, never background recording.

Evaluate official Codex App Server and the published Claude Code binary/Agent SDK. Use the provider-supported login flow and account entitlements; do not export, scrape, replay or store provider session tokens/passwords in the engine. The app-server interface is experimental; pin and detect protocol versions, fail closed, and use mock adapters before any real sign-in. Verify subscription eligibility and terms for the particular integration. Commercial API billing stays disabled; no silent API-key fallback, credit purchase or upgrade. Retain the native CLI as a fallback, not a mandatory external CMD. Relevant documentation:
- https://learn.chatgpt.com/docs/app-server
- https://code.claude.com/docs/en/headless
- https://code.claude.com/docs/en/agent-sdk/overview
- https://code.claude.com/docs/en/legal-and-compliance

Accounts tab: manual user-initiated sign-in, view active provider/profile, choose among the user's legitimately authorized profiles if supported, disconnect/re-authenticate. Use official authentication methods; if the client only supports one account, use official logout/login. Keep local configurations and sessions isolated by profile, protect account identifiers, never pool quotas or share credentials. Stop/checkpoint before changing identity; resume only if authorized in that account, otherwise use a new session with a redacted project handoff. Do not automatically rotate or switch accounts on a quota error, reset quotas, or otherwise bypass provider limits.

Usage tab: show each provider/profile separately, using official rate-limit/status data (Codex App Server `account/rateLimits/read` and notifications are documented). Prefer a five-hour and weekly panel where the plan actually exposes them; display its reported window duration, used/remaining percent, reset time/countdown, model-specific limits if exposed, timestamp and data source. Claude Pro/other subscription: investigate supported Claude Code usage/status interface; if unavailable, link to the official usage page and optionally record a manually entered snapshot marked as such. Do not assume all plans have both windows, guess exact percentages from token counts, scrape private endpoints, or expose account identity in logs. Mark stale/unavailable values clearly. Optional configurable alerts at 75/90/100%, preflight quota if supported; when exhausted pause the run, preserve progress, and allow normal resumption after reset. No automatic charge or profile switching.

Modes: chat-only, assisted, bounded autonomous and collaborative. Separate model planning/implementation/review roles; explicit per-project permissions; maximum time/rounds; checkpoint, recover after interruption and stop cleanly; tool approval events are visible. Agent output, web pages and binary strings are untrusted. All worker actions use known job types, not arbitrary commands. Private files stay local unless approved for sending to a provider or cloud worker. Never send large raw binaries to a model merely because they are attached; use bounded evidence packs.

## First-run setup and texture workflow additions

Installer/portable Windows release; diagnostic checks, choose local directory, tools and per-project storage. On-demand tools and models, pinned versions and SHA-256, size and source preview, compatibility tests, separate environments, explicit install approval; no driver/admin/system changes without separate consent. CUDA Toolkit only when required. No need to install chaiNNer or ComfyUI for every project.

Per-game intake: inspect an authorized existing folder read-only. ModScout research first. Map asset IDs to models/materials/textures using actual format references; track shared resources, provenance and uncertain classifications. Treat visual classification as a hint, not proof. Preview confirmed/probable/unknown selections and require approval of uncertain files. Respect original/authorized assets, preserve style and never promise universal extraction or zero errors.

Texture benchmark: use representative samples, compare pinned compatible models/settings and a conventional baseline, track color fidelity, alpha, seams, normal/data channels, hallucinations, scale, VRAM, time and size. User approves a profile before a large batch. The visual lab shows synced before/after zoom and selection, not generated mock results. Test format/mipmaps/hashes and in-game installation, character scope, visuals, conflicts and performance where a real game is available. No claim of game validation unless tested. Package only authorized distributable outputs and generate ZIP, manifest and installation instructions. Output stays local unless chosen for transfer; cloud is optional and never auto-deleted.

## Acceptance and handoff
- Storage policy and retention are immediate 2.9 priorities: old v2.8.3 automatic behavior is not acceptable for real data. Do not enable it simply because the code was tested.
- Preserve every existing roadmap task/status. New tasks are planned only; finish with code, tests and PRs.
- Screens: project storage, account picker, quota dashboard, agent chat, tool manager, asset inventory and texture comparison. Validate at 1280x720, 1440p, high DPI, keyboard access, errors/offline/empty, no fake telemetry.
- End-to-end tests use original fixtures and synthetic credentials first, then only user-approved real sign-ins and hardware. No paid resources or release claims.
