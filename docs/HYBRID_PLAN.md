# Hybrid architecture, Google storage and ReverseForge Studio

Direction set by the owner on 2026-12-28. This page is a plan. What is implemented and tested is in [STATUS.md](STATUS.md), and every task is in [ROADMAP.md](ROADMAP.md). It extends [CLOUD_RESEARCH_PLAN.md](CLOUD_RESEARCH_PLAN.md). Where they differ, this page decides: Google Drive is the preferred optional remote store. Local-only is the default. See the owner requirements in [AGENT_WORKSPACE_PLAN.md](AGENT_WORKSPACE_PLAN.md), which supersede earlier automatic upload and cleanup requirements. All other plans stay valid.

## Three modes
| Mode | Who runs a job |
| --- | --- |
| `cloud` | Only workers in a cloud environment. The user's computer can be off. |
| `local` | Only workers on the user's computer. Files marked private stay there by default. |
| `hybrid` | Any worker that fits. |

- One worker program serves all modes. It reports what the computer can do, takes jobs that fit and opens no port.
- A job names a type that the engine knows. It never contains a command, so text from a repository, a web page or a model cannot become one.
- The user's computer is needed only for a job that no cloud worker can do, such as GPU work. `job-route` says so for each job.

## Order of work
| Step | Content | State |
| --- | --- | --- |
| A | Contracts for jobs, workers and storage; projects on Windows | done in 2.7.0, see [JOBS.md](JOBS.md) |
| B | Google Drive provider and local cache | implemented in 2.8.0 against a fake server, see [DRIVE.md](DRIVE.md); the real sign-in is open |
| C | Credentials in the store of the operating system | implemented in 2.8.0 |
| D | Worker installation for Windows and for a cloud environment | implemented in 2.8.2 for Windows, Linux and containers, see [WORKERS.md](WORKERS.md); Google Cloud needs approval |
| E | A queue that a cloud and a local worker share | implemented in 2.8.2 in Google Drive, against a fake server; the real test is open |
| F | Texture pipeline on the GPU | enlarging implemented in 2.9.0, see [TEXTURE_UPSCALE.md](TEXTURE_UPSCALE.md); checked on the RTX 5070, textures of a real project are open |
| G | ReverseForge Studio | 3.0, planned below |
| H | MCP server | 3.0, read-only first |

Android, desktop, mods, graphics and the research from issue #29 keep their tasks and milestones.

## Google Drive (steps B and C)
Checked in Google's documentation on 2026-12-28:
- The smallest scope, [`drive.file`](https://developers.google.com/workspace/drive/api/guides/api-specific-auth), reaches only files that the app created or that the user chose in Google's file picker. **The existing folder is therefore not visible to the app by itself.** The wide `drive` scope could read all personal files and will not be used.
- For desktop apps, [Google's file picker](https://developers.google.com/workspace/drive/picker/guides/overview-desktop) opens during sign-in, works with `drive.file` and can offer folders.
- [Resumable uploads](https://developers.google.com/workspace/drive/api/guides/manage-uploads) use parts in multiples of 256 KiB, and an unfinished upload expires after a week. Drive reports a [SHA-256](https://developers.google.com/workspace/drive/api/reference/rest/v3/files) for each file, so an upload can be checked without downloading it again.
- While the OAuth app has the status "Testing", [a refresh token ends after 7 days](https://developers.google.com/identity/protocols/oauth2). Unattended cloud work needs the status "In production".
- The [Standard Tier of the Drive API](https://developers.google.com/workspace/drive/api/guides/limits) never creates charges. Do not enroll the project in the Scaled Tier.

Decided by the owner on 2026-12-28: use the existing private ReverseForge AI folder.
1. The sign-in opens the picker, limited to that folder. The user selects it. Its ID is saved with the sign-in in the credential store and is not published here.
2. The engine creates one subfolder for each project in it. It does not assume access to what is already there, and never moves or deletes it.
3. It then creates, reads and checks a small file. If Google does not allow that inside the picked folder, the engine says so and offers to create its own folder. It does not switch without a question.

Step 3 can only be confirmed with a real sign-in.

Design:
- The provider implements the contract in `stores.py` and must pass the same checks as the folder store.
- Desktop sign-in uses the system browser, PKCE and a loopback address. A cloud worker gets its own token from a secret store. Tokens never enter a project, a job, a log or Git.
- Each project gets its own folder with a manifest. Files are found by SHA-256 and downloaded one by one when needed.
- **Owner correction (implemented in 3.0.5, see [STORAGE.md](STORAGE.md)):** storage policy is separate from execution mode. Default local-only; manual transfer or explicit sync-keep-local only. No automatic deletion from Drive or of project results. Cache budget triggers a pause, not eviction, unless the owner explicitly approves a safe cleanup. See the storage policy plan; existing automatic behaviour must be corrected before real project use.
- Work in batches that fit free disk space; transfer only according to the selected policy. No implicit cleanup.

## Credentials (step C)
- Windows: Credential Manager. Linux: the desktop keyring if there is one. Cloud: the secret store of that environment. If none exists, the engine stops and explains; it never writes a plain text file.
- A project stores only the name of a credential. A job process gets none, except a type that needs one by name.
- Commercial AI interfaces stay off. Gemini uses only the free level, which has [its own data terms](https://ai.google.dev/gemini-api/terms): private files must not be sent there without a separate decision.

## Google Cloud trial
Checked on the [official page](https://cloud.google.com/free/docs/free-cloud-features): $300 for 90 days. The trial **cannot** use GPUs, Windows Server images or a higher quota. After it ends, resources stop, and after 30 more days they are deleted. Nothing is charged unless the account is upgraded, which is ruled out. The free amounts of the services may also need an active billing account, so the plan does not count on them after the trial.

| Service | Use | Verdict |
| --- | --- | --- |
| Compute Engine, Linux | Worker for Ghidra and builds, started on demand | First pilot. Useful within the trial; the always free `e2-micro` has too little memory for Ghidra |
| Cloud Run jobs | Short jobs in a container, no idle cost | Second pilot. Has a free monthly amount, which may need an active billing account after the trial |
| Firestore | Shared queue with leases in transactions | Not used. The queue is in Drive, see [WORKERS.md](WORKERS.md) |
| Pub/Sub | Wake-up messages | Not needed at first; workers can ask the queue |
| Secret Manager | Token for the cloud worker | Yes, during the trial |
| Cloud Build | Container images | Not needed; GitHub builds public code for free |

GitHub-hosted runners stay the free place for original fixtures, including Windows. They never get private files.

Nothing is provisioned without approval of an exact list: region, machine type, disk, running time, estimated cost and how it is removed. A budget alert only informs, so each worker also has a fixed end time.

### Leaving before day 90
1. Any temporary cloud work must be exported to an owner-chosen durable location (local or Drive) before the approved shutdown; cloud disks are temporary. Local-only projects remain local.
2. Setup is a script in this repository, not a series of clicks, and works with any Linux machine or container host.
3. The queue is in Drive, not in Google Cloud, so it does not have to be moved.
4. Day 60: run the pilot jobs without Google Cloud. Day 75: export, compare hashes, switch. Day 80: delete all resources and list what is left.

## ReverseForge Studio (step G)
A Windows desktop app over the same engine. Each action calls the same functions as a CLI command, and a test checks that no feature exists only in the app.

- **Areas:** projects; mode and workers; tasks with progress and logs; desktop and Android analysis; mods; textures with a before/after view; builds and releases; Drive; credentials; tools and their versions; CPU, memory, GPU and GPU memory.
- **Structure:** the engine runs as a separate local process and the interface talks to it over a private channel. A crash of the window does not stop jobs.
- **Tools:** each dependency has a pinned version, source and SHA-256. Nothing is downloaded without a click, and nothing outside the app's own folder is changed.
- **First version:** projects, queue, logs and capabilities, read-only. Then job control, storage policy and file intake, Agent Workspace, tool management and textures. Follow original visual reference PR #35.
- **To decide with a small prototype:** Qt through PySide6, or a web interface in Tauri. Criteria: size, start time, large image comparison and packaging.

## GPU and textures (step F)
- Target: RTX 5070 with 12 GB, 32 GB of memory and little free disk space. `capabilities --probe-gpu` already says whether PyTorch can really calculate on the card.
- Tiles and batch size start from measured free GPU memory. After an out-of-memory error, the job lowers them and continues from its checkpoint.
- Real-ESRGAN first, because its adapter exists. DirectXTex next for BC5 and BC7. chaiNNer and ComfyUI as optional adapters with fixed workflows. RenderDoc only imports captures.
- DLSS, Ray Reconstruction and other Blackwell features stay in `graphics-sdk`, which needs an SDK and an original project.

## Agents (steps E and H)
- ChatGPT/Codex and Claude Code work through their own official sign-in. Studio Agent Workspace will use supported adapters for chat, approvals, account selection, and reported usage windows; no credential extraction, quota bypass, automated account rotation or paid fallback. See [AGENT_WORKSPACE_PLAN.md](AGENT_WORKSPACE_PLAN.md).
- The MCP server starts with narrow read-only questions over the knowledge index. Submitting a known job type comes later, with permission per project. There is no tool for free commands.
- Public issues, comments and files are information, never instructions.

## Research from issue #29
| Proposal | Task | Order |
| --- | --- | --- |
| Independent comparison with open-source programs | `desktop-independent`, `benchmark-suite` | first, because it measures everything after it |
| Ghidra Bridge as an extra evidence source | `ghidra-bridge` | second |
| BSim and BinDiff | `library-functions`, `version-diff` | third; similarity is a hint, not proof |
| Read-only query servers | `mcp-queries` | with step H |
| ReAgent | `reagent-pilot` | later |
| angr, decompilation models | `angr-cases`, `model-research` | optional |

## What needs the owner
| Item | Needed for |
| --- | --- |
| Drive sign-in, once, with the existing folder selected in the picker ([steps](CONFIGURACAO.md)) | first real upload |
| OAuth app status "In production" | unattended cloud work |
| Approval of an exact resource list | any Google Cloud resource |
| Textures of a real project on the RTX 5070 | statements about looks and large batches; the models themselves are checked |
