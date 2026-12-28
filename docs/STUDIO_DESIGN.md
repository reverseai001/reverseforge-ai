# ReverseForge Studio — visual direction

Design reference commissioned by the owner. The [offline interactive HTML prototype](studio-preview.html) is the visual baseline, not the production app. All its job, storage and hardware telemetry is illustrative; no API calls or actual tasks occur. The procedural texture is not an AI upscale result. No new service or cost is authorized.

## Visual system

- Original technical workstation, dark default, restrained violet accents with teal for healthy/running status; amber for waiting, red for errors. Do not imitate a proprietary interface.
- Colors: background #090C12, panels #111722 / #151D2A, borders #263143, primary text #ECF1FC, muted text #8B99AE, violet #A99AFF, teal #55DFD1, amber #FFCC85, error #FF8D9B.
- Typography: Segoe UI or an offline system font, 14px body, 12–13px labels, 30px section heading. Use actual icons from an appropriately licensed bundled icon set; prototype uses Unicode placeholders. Keep text labels next to navigation icons.
- Spacing scale 4/8/12/16/24/32px, cards radius 14px, quiet shadows and a subtle accent glow on the primary action. No neon overload, noisy gradients, redundant labels, or gratuitous animation.
- Responsive layout: persistent left sidebar on desktop, compact menu on narrow screens, top execution mode selector and scrollable content. Primary target 2560×1440 Windows display, usable at 1280×720, 1440×900 and 150–200% Windows scaling. Keep light theme optional; honor reduced motion and keyboard navigation. Status is conveyed through labels as well as colors.

## Screen contract

1. Overview: active projects, job counts, available workers, verified storage, progress and worker assignments, local hardware telemetry, recent projects and Drive/cache.
2. Projects: list/search/filter, create with separate private project root, project-specific artifacts and context, task ownership, proposals and review history. Clear distinction between observed/inferred/untested evidence. Switch project without mixing contexts.
3. Queue: job status, worker, mode, progress/checkpoint, time estimates only when measured, filter, cancel/retry/inspect logs. Detail drawer with timestamps and failure reasons. No arbitrary command execution.
4. Engineering reverse: inspect formats and architecture, evidence explorer, function search, independent implementation specifications, comparisons and test outcomes.
5. Android: APK metadata, permissions, framework detection, evidence tree, independent project generation and build/test.
6. Mods: ModScout discovery with source/version/reuse permission, loaders and dependencies, conflicts, installation requirements and packaging. Include permitted quality-of-life, offline gameplay adjustments, fixes and compatibility.
7. Texture lab: import own/authorized samples, thumbnails, before/after slider, zoom/pan with synchronized views, 1:1 preview, alpha/normal-map awareness, output resolution/format/model, worker selector, tiled batches/resume, VRAM/disk estimate only when available, preview and batch queue. Clearly distinguish originals from processed output.
8. Graphics/GPU: live CPU, GPU, temperatures, RAM, VRAM, disk budget and capabilities when supported; unsupported features show unavailable rather than invented numbers. Diagnostic workflow and SDK compatibility, never promise universal DLSS/Ray Reconstruction integration.
9. Builds/releases: tests, hashes, manifests, ZIP or appropriate formats, private Drive output and user-approved release publication.
10. Workers: local/remote health and capabilities, availability, job lease, connection setup; show what runs where before submitting. Cloud-only works with PC off where suitable infrastructure is available.
11. Storage/credentials: private Drive folder selection, sync integrity, cache size and safe cleanup preview; credential status with masked values only. First-run setup guides the user to OS vault and official OAuth. Never store secrets in frontend, logs, jobs or public repo.
12. Settings: tool versions, language PT-BR, themes, accessibility, execution defaults. Cloud cost estimate and confirmation before provisioning, never automatically enable billing.

## Implementation and acceptance

- Honor AGENTS.md, HYBRID_PLAN.md, roadmaps, existing job contracts, and project isolation. Keep actual engine independent of UI. Choose PySide6 or Tauri after a measurable spike; this file does not mandate a production framework.
- Start read-only: projects, jobs, worker and capability state; add actions behind typed local IPC/API with validation, then Drive and texture interactions. Window crash must not kill a worker.
- Use the prototype as visual reference, preserve hierarchy, palette, layout and the high-value interactions; refine actual components and do not ship invented metrics, fake buttons or demo data as real.
- Implement empty/loading/offline/error/permission-required states. No optimistic completion before verified engine response. Never display proprietary material or credentials in a public dashboard.
- For remote work, use outbound workers with typed jobs and per-project authorization, not a public shell or broad remote control. No user PC required to develop the UI.
- Test keyboard focus, contrast, long project names, 1280×720/1440×900/2560×1440 and Windows DPI; screenshot dashboard and texture lab and attach to the PR. Test navigation, project filtering, mode selection, cancellation, reconnection, and actual error states against mocked and then real engine interfaces. Record what has actually been tested.
- Offline prototype requires only a browser; all assets are inline and original. Open the HTML file locally. The production GUI is not implemented by this design-only branch.

Next action for Claude: incorporate the design reference into step G, preserve steps D–F and other roadmap tasks, create a separate implementation PR and include screenshots for review. No change to any existing implementation status is asserted here.
