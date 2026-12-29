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

## Projects from before 3.0.5
Older settings did not ask, so they start as `local-only` in the mode `local`. `project-overview` and the Studio say so and show what was set before. Files, receipts and copies in the store stay as they are. Choose a policy to continue as before.

## Not covered
- A store in a private folder is used in every policy when a command names it. The engine cannot know whether another program syncs that folder.
- The budget is measured between jobs. One job can go over it, up to its own output limit. A temporary work folder does not count.
- Real Google Drive is still untested; see [DRIVE.md](DRIVE.md).
