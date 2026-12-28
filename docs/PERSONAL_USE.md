# Personal use and proportionate review

## Default scope

ReverseForge AI supports personal, non-commercial educational projects, authorized software analysis, independently developed alternatives, interoperability, bug fixes and game modding for enjoyment. Do not assume a commercial objective or a public release. The default output is private to the user.

Keep the workflow proportionate to what is actually being done:

| Activity | Minimum review |
| --- | --- |
| Analyze an owned or authorized target | Record target, authorization/scope, hash and objective. Keep evidence private; no unnecessary licensing questionnaire. |
| Study features, interfaces, or public mod metadata | Record source and version; verify relevant compatibility claims. Unknown license metadata does not prevent research. |
| Create an independent implementation | Use original code, assets and distinct interface; document the observed requirements and tests. No source-reuse approval needed just because functionality is similar. |
| Use an existing mod locally as a dependency | Record version, requirements and known restrictions; obtain it through the authorized distribution channel. No automatic copying or republishing. |
| Actually copy or adapt third-party source or assets | Check that the applicable terms or permission allow the intended use; retain required notices. If unclear, use an independent implementation or seek permission. |
| Share a build or publish to Nexus Mods/GitHub | Review file inventory, dependencies, original versus third-party material, required permissions, notices and credits before release. |

A missing license is an unknown, not a grant of rights. Non-commercial intent is a project preference, not blanket authorization. Avoid needless paperwork, but do not invent permissions or remove the tool's existing source-acquisition or publication safeguards.

## Workflow

1. Ask the user only for essential scope or missing input. Once an authorized personal project is defined, proceed within that scope; do not request repeated permission for ordinary research, creating original code, or offline tests.
2. Prefer official SDKs, documented interfaces, independently written implementations and separately installed compatible dependencies. Record a short ModScout outcome when working on mods.
3. Put authorized target binaries, evidence, privately obtained assets and project-specific results in a private project workspace, never the public engine repository.
4. Preserve the existing untrusted-input, network, unknown-binary execution and isolated VM rules in AGENTS.md. Do not bypass access controls or copy protected assets or proprietary source.
5. Test functionality and compatibility, and distinguish verified results from inference. Publication is a separate decision, not implied by private development.

No change to runtime authorization gates, source-fetch permission checks, or release controls is intended. These rules are operational project guidance, not a determination of legal rights for any particular file or jurisdiction.
