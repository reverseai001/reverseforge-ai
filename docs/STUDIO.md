# ReverseForge Studio

A window in Brazilian Portuguese over the same engine as the commands. It follows the visual reference in `docs/studio-preview.html` and `docs/STUDIO_DESIGN.md` of the branch `design/studio-visual-reference` (PR #35). Installing it on Windows: [CONFIGURACAO.md](CONFIGURACAO.md), section 0.

![Overview](images/studio-overview.webp)
![Texture lab](images/studio-textures.webp)

Both pictures show the real engine with projects and textures made for the tests.

## State
| Page | Works in the window | Only by command for now |
|---|---|---|
| Visão geral, Projetos, Fila | projects, search, mode, jobs with log, cancel, retry | |
| Texturas IA | choose and remove files, choose GPU or CPU, check the combination and the computer, queue, compare original and result, open, copy out and remove results; **Pacote de jogo**: a wish in plain words, the plan with its 13 steps, then a new package (the jobs `package-graphics`) | DDS preview |
| Engenharia reversa, Android | static inspection, functions in the index, identity of an APK | import of a decompilation, clean app work |
| Gráficos & GPU | live CPU, memory, disk and NVIDIA GPU with the last two minutes, recording with PresentMon, one report, comparison before and after | RenderDoc |
| Workers, Armazenamento, Configurações | start and stop a worker, storage policy and disk budget of each project, state of Drive and credentials, setup assistant, page Integrações e APIs for the keys of services, Google Drive: sign-in, approved uploads with progress and pause, restoring | cleaning up |
| Mods & jogos | eight sections: new mod, import, analyse, search with filters on five sites, and three more with a key, search and advice with an agent, library, tools, tests; a plan that runs real jobs | installing into a game, `mod-stack-plan` with loaders and versions |
| Builds & releases | all files that jobs made, with picture, format and size; open, find, export and remove, one or many; make a package, check it, copy it out, remove it | saving to the store of the project; packages above 2 GB; Nexus credits for files of other people |

A command shown there is the one that works on that computer, also when only the installer was used. A value that cannot be measured is shown as unavailable.

## Technology: Tauri
The same page (the visual reference) in both, on one Linux container on 2026-12-28:

| | Tauri 2.13.1 | PySide6 6.12.1 with WebEngine |
|---|---|---|
| Program size | 3.6 MB, uses the web view of the system | 668 MB installed, brings its own browser |
| Until the page was loaded | 902 to 1038 ms | 465 to 662 ms |
| Memory (PSS) | about 394 to 427 MB | about 474 to 481 MB |

Tauri was chosen for its size, because disk space is limited on the target computer. PySide6 started faster. On Windows, Tauri uses WebView2, which is part of Windows 11; these numbers were not measured there. The interface is plain HTML, CSS and JavaScript without a build step and does not know its shell, so this decision can be changed.

## Parts
- `studio/ui/`: the interface. No framework and no request to the network; the security policy of the page blocks both. Only the engine asks the public mod sites, after a click.
- `studio/src-tauri/`: a small window program. It starts the engine, passes one JSON line per call, opens the file dialogs of the system, opens pages of a few known mod sites in the browser, and nothing else.
- `reverseforge/studio.py`: the engine side. A fixed table of methods with typed parameters. There is no method for a command or a free path to read: files are chosen in a system dialog and copied into a project.
- No port is opened. The engine ends with the window; workers and the setup continue on purpose.
- A method that changes something needs `confirmed`, which the interface sends only after a click by the person. Text from the engine is never used as HTML.
- The list of projects is in `ReverseForge/studio.json` in the home folder, or below `REVERSEFORGE_HOME`. Removing a project from the list deletes no file.

## A newer version of the Studio
The version at the foot of the navigation opens a menu: look for an update, what changed, the official page. `reverseforge/updater.py` does the work and `studio/ui/updates.js` shows it.
- **One source:** the published releases of `reverseai001/reverseforge-ai` on GitHub. Nothing of the person is sent. By itself the Studio looks at most once a day, and only after the person turned it on. Drafts are never seen; releases for tests only with their own switch.
- **Offered only if it can be checked:** the installer needs the expected name, an address below the releases of that repository, and the SHA-256 that GitHub gives for the file. A release without them is named, with a link, and not offered.
- **Three steps, each a click:** look, download, install. A download can stop and go on. The SHA-256 is checked after the download and again right before the installer starts.
- **Installing:** refused while something works. Idle workers end by a marker file, the installer of Windows opens, and the window closes. Projects, keys and settings are in other folders than the program.
- **What it does not do:** the installer has no signature of a publisher, so SmartScreen still warns, and the SHA-256 proves only that the file is the one that GitHub holds. No going back to an older version. Nothing is published yet, so the whole way with a real release has never run.

Command: `python -m reverseforge.cli updates --allow-network`. Each new version puts its entry first in `NEWS` of `updates.js`; a test refuses a version without one.

## The look stays
The owner approved this look as permanent; the rule is in [AGENTS.md](../AGENTS.md). `studio/tests/visual.test.js` checks it against `studio/tests/visual/`:
- `style.json`: exact colors, type, sizes, spacing and corners of 60 parts, the frame, and the order of the navigation.
- One picture of each page at 1440×900, compared in blocks: up to 13% of a page may differ, as the owner chose on 2026-12-29. More than that needs the approval of the owner, and so does a new reference picture. A block differs by its mean color, or by the mean of the differences of its pixels, so parts that changed places are seen too. The test checks this about itself first. Numbers and times are hidden.

On 2026-12-28 the interface of PR #41 passed the same checks, except the pages Mods and Storage, which got new content in 3.0.3 and 3.0.5. On the same day the owner approved the pages Chat com IA and Contas de IA as part of the look, and later the new content of Builds & releases (3.7.0) and of Mods & jogos (3.9.0, and again as a workshop in 4.0.0).

## Development
```bash
python -m pip install -e '.[textures,bc7]'
node studio/tests/ui.test.js --shots shots      # needs playwright; tests the real engine and a stand-in
node studio/tests/visual.test.js                 # the look, see above
cd studio/src-tauri && cargo run                 # the window, with the engine of this checkout
python studio/build-engine.py && cd studio && npx @tauri-apps/cli@2 build    # installer, on Windows
```
The installer brings its own Python 3.13 with Pillow, NumPy, etcpak and Capstone (for the quick map of programs), all pinned by SHA-256. It is not signed, so Windows SmartScreen warns. It is made in the hosted job `studio` and is not published.
