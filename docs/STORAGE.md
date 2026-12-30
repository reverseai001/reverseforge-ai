# What may leave a computer, and what is removed

Each project has a storage policy. It is separate from the mode, which only says where jobs run ([WORKERS.md](WORKERS.md)).

| Policy | What goes to Google Drive |
| --- | --- |
| `local-only` (default) | Nothing, not even the queue. No request about this project is made. `cloud`, `hybrid` and `gdrive:` are refused |
| `manual` | Only files whose exact list was shown and approved |
| `sync-keep-local` | Also finished results, by themselves. Files here stay. The store can be a private folder instead of Drive |

```bash
$rf project-mode $P --storage manual          # without options: show the settings
$rf project-mode $P --cache-bytes 50000000000 # disk budget for results and fetched copies, 20 GiB at first
```
In the Studio, use **Armazenamento** > **Alterar**.

## Approve a list
The first call shows files, sizes, destination and a code, and sends nothing. The code stands for exactly that list. If the list changed, look at it again.

| Action | First call | After approval |
| --- | --- | --- |
| Send chosen files | `transfer-plan $P gdrive: --id A-... --authorized` | `transfer-run $P PLAN --authorized` |
| Give a job to cloud workers | `job-start $P TYPE --id A-... --authorized` | the same with `--approve CODE` |
| Send finished results | `results-save $P --authorized` | the same with `--approve CODE` |
| Remove local copies | `cache-clean $P gdrive: --max-bytes N --authorized` | `cache-clean $P --approve CODE --authorized` |

A job for cloud workers also sends its description, progress and result through Drive. All of it stays there until you remove it by hand. A worker in the cloud can read private files only with `--share-private`.

## Removal
- Nothing is removed by itself, neither here nor in Drive. A removal here is not repeated in Drive, or the other way round.
- When the disk budget is full, `work-here` pauses before the next job and says so. The running job is finished first.
- `cache-clean` offers only fetched copies and recorded results. Each needs an intact copy in the store, checked for the preview and again before the removal. Files in `inputs/`, pinned files, files with a date in `keep_until` and files that a job reads are never offered. A code works once, for one day.
- `artifact-pin $P ID` protects a file or the whole result of a job. `--off` ends that.
- `file-remove $P --id A-... --result J-...` shows what would be removed: imported copies in `inputs/` and whole results. With `--approve CODE --authorized` it removes exactly that list. It needs no copy in the store, so the window asks the person first. What stays is named with its reason. Copies in Drive are never touched.
- An upload with a wrong checksum stays in Drive, does not count as a copy, and is named in the error.
- `drive-connect` removes the one small test file that it wrote just before. The pilots leave their test folder in Drive, unless you use `--trash-pilot-folder`.

## Backup of a whole project
`backup-make ROOT PLACE --authorized` stores a version of the whole project in a folder or, with `gdrive:`, in the connected Google Drive. In the Studio it is the card "Backup do projeto inteiro" on the page Armazenamento.

- **What goes:** every file of the project folder: inputs, results, conversations, teams, checkpoints, decisions, and the queue as one whole file, also while a worker writes in it. Only contents that the place does not have are copied. Small files travel together in packs.
- **What stays here, and is listed:** files that look like a key or password by their name or their text, links, and files that were in use. A person can include a file by its name. Caches and indexes are left out because the engine makes them again. Accounts of agents, keys and a linked game are not in the project folder at all.
- **Versions:** the list of a version is written last. A backup that is cut leaves the older versions whole, and what had arrived is not sent again. Nothing in the place is replaced or removed by itself. A version can have a name (`backup-name`), which stays on this computer.
- **Two copies of one project** have the same number. If the other copy stored a newer version, the engine stops and says so; with a yes both versions stay beside each other.
- **By itself:** off until the person turns it on for one project and one place. It looks every 15 minutes, hour, 4 hours or day while the Studio is open, and when a team stops. Without a change nothing is stored. An error stays on the card. A project that is only on this computer never sends anything: the Drive needs the policy `manual` or wider first.
- **Back:** `backup-restore PLACE FOLDER --authorized` writes into a new folder, checks each file by its SHA-256, and writes `project.json` last, so a restore that was cut is no project yet and goes on with the same folder. The restored folder is not opened in the place of the first one unless the person asks. Conversations start a new session of the agent with an extract of what was said, and open tasks wait for the person; finished steps are not repeated.
- `backup-check ROOT PLACE` tests every content of a version again: a folder is read, and Google tells the SHA-256 of its files. The result stays with the project: when, how many, what is missing, damaged or could not be asked. A check that did not end does not replace the last good one. `backup-list PLACE` names the versions.
- **Remove one version:** `backup-drop ROOT PLACE VERSION` shows what would go and gives a code; with `--approve CODE --authorized` it goes. A content that another version or a sent file uses stays. It is refused when another version cannot be read, because then nobody knows what it needs. From Drive it goes to the trash of Google; from a folder it is gone. Do not remove a version while another computer makes a backup of the same project.

Tested with folders and with a simulated Google Drive, also with killed processes and a bad network. **Not tested:** the real Google Drive of the owner, and restoring on a second real computer.

## Projects from before 3.0.5
Older settings did not ask, so they start as `local-only` in the mode `local`. `project-overview` and the Studio say so and show what was set before. Files, receipts and copies in the store stay as they are. Choose a policy to continue as before.

## Not covered
- A store in a private folder is used in every policy when a command names it. The engine cannot know whether another program syncs that folder.
- The budget is measured between jobs. One job can go over it, up to its own output limit. A temporary work folder does not count.
- Real Google Drive is still untested; see [DRIVE.md](DRIVE.md).

## Remove a project, a task or a job
| What | Where | What stays |
| --- | --- | --- |
| Take a project off the list | Project page, **Remover projeto…** | The whole folder |
| Move it to the trash | The same dialog | The folder gets another name in `.reverseforge-lixeira`, beside its old place on the same disk. **Projetos, Lixeira** brings it back. Nothing leaves the trash by itself, and it still uses space |
| Delete it for good | The same dialog or the trash, after typing its name | Backups, copies in Google Drive, linked games, and what a link in the folder points to |
| Delete works, searches and team tasks | **Organizar**, or at the end of a task | Accepted files, results, notes and counted tokens. Conversations and files in the folders of agents go only if you say so |
| Clear the queue | **Limpar fila** | Results, unless you choose to delete them too |
| Clear records | **Diagnóstico, Limpar registros** | Projects, checkpoints and history |

Something that works is never removed: stop it first. If a program has a file open, a move does not start, and a deletion says what is left. A copy in Google Drive is deleted only by you, in Google Drive.
