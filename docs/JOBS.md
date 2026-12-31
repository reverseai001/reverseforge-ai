# Jobs and workers

A job describes work on recorded files of a private project. A worker takes jobs that fit the computer it runs on. Both work on Linux and Windows. There is no service, no network code and no cost.

```bash
$rf artifact-add $P inputs/tool.exe --origin "my program" --authorized    # prints the ID
$rf capabilities                                                          # what this computer can do
$rf job-submit $P decompile --id A-0123456789abcdef --param max_functions=1500 --dry-run --authorized
$rf job-submit $P decompile --id A-0123456789abcdef --param max_functions=1500 --authorized
$rf worker-run $P --location local --authorized                           # runs until nothing fits
$rf job-list $P
$rf job-show $P J-...                                                     # events, log and checked result
```

To let the mode of the project decide where a job runs, use `job-start` and `work-here` ([WORKERS.md](WORKERS.md)). `job-route` explains which workers fit, `job-cancel` stops a job and `job-retry` continues it. Set `GHIDRA_HOME` for `decompile` jobs.

| Type | Work | After an interruption |
| --- | --- | --- |
| `inspect` | Format, headers and next step | continues with the next file |
| `map` | functions, calls and used texts of native programs in seconds, without code; needs Capstone. With `deepen`, one file and then Ghidra where the map leaves doubt | goes on with the next file; with `deepen`, starts over |
| `decompile` | Ghidra export, ready for `knowledge-import`; with `functions`, only the chosen ones | starts over |
| `texture-2x` | Color textures at twice the size with Lanczos, on the CPU | continues with the next image |
| `texture-upscale` | Textures of one kind at 2 or 4 times the size, on the GPU or CPU ([TEXTURE_UPSCALE.md](TEXTURE_UPSCALE.md)), as PNG or DDS ([DDS.md](DDS.md)) | continues inside the image |

## From the map to the code
```
$rf job-submit $P map --id A-0123456789abcdef --param deepen=auto --authorized                       # the map, then Ghidra where it is worth it
$rf job-submit $P map --id A-NEW --id A-OLD --param since=A-OLD --param deepen=auto --authorized          # a new version: only what changed is read
$rf job-submit $P targeted --id A-0123456789abcdef --authorized                                    # how deep, in one word
$rf job-submit $P decompile --id A-0123456789abcdef --param functions=0x140001000,0x140002340 --authorized  # 1 to 300 addresses
```
- **`deepen`:** up to 3,000 functions, an unfinished map, more than a quarter of guessed starts, or a processor the map was not measured with: Ghidra reads the whole program. A larger program with a firm map: Ghidra reads up to 40 doubtful and central functions. `escalation.json` keeps the decision and its reasons.
- **`since`:** the new version comes first, the old one second. `versions.json` says which functions are the same, changed, new or gone ([MEMORIA.md](MEMORIA.md)); with `deepen`, Ghidra reads only the changed and new ones, up to 300, and `escalation.json` says how many are left.
- **Depths:** `quick` is `map`, `targeted` is `map` with `deepen`, `deep` is `decompile`, `complete` is `decompile` up to 20,000 functions. .NET, Java and Android programs get `outline` or `source`. `state` tells for each program how deep it was read, how many functions have no code, and why it is not complete.
- **Going on later:** a `decompile` that did not read every function leaves the analyzed program in `private/ghidra/` (the last three programs, not part of a backup). A later job for more functions of the same file goes on from there and analyzes nothing again. If the project does not fit, for example after an update, it begins from the start.
- **When the time ends:** Ghidra stops searching at 65% and reading at 85% of its time, so that what it has is written. Such a result carries `cut_by_time` and always counts as partial.
- **`functions`:** Ghidra gets the starts from the map and does not analyze the rest. On a program of 8 MB that took 160 seconds; the whole analysis had not finished after 30 minutes. The code is a little less exact than after a whole analysis: [BENCHMARK.md](BENCHMARK.md), section 15.
- The index keeps both readings. `show` of a function says when the other tool differs, and `show differences` lists all differences.

## A step that a person does on another computer
Some steps need a game, a graphics card or a tool with a window, and no worker can do them. `handover.py` writes such a step down and checks it after.
```bash
$rf handover-make $P A-0123456789abcdef --next "Export the list of files." --tool Example --version 1.2 --page https://example.org \
    --expect list.txt --good "One line for each file." --undo "Delete the output folder." --out FOLDER --authorized   # H-....json and a page to read
$rf handover-check H-....json INPUTS OUTPUTS --worked yes --out H-....back.json                                      # there, without the project
$rf handover-back $P H-....back.json --authorized                                                                   # here again
$rf handover-list $P
```
- The packet has names, sizes and hashes, never a file and never a folder of a computer.
- `check` compares the inputs by hash and looks for the expected files. States: `open`, `worked`, `failed` (the person says so), `incomplete` (an expected file is not there or is empty), `other_files` (the step was done with other files).
- A step made with `--after H-...` waits until that one has `worked`. This is what the person said, together with files that are there; it is not a proof.
- Packets and answers are checked as foreign data. Nothing in them is run.

## Rules
- **No commands.** A job has a known type and checked parameters. Before a job runs, it is built again from the register and compared, so an edited queue cannot widen it.
- **Mode.** `--mode local` is the default. `cloud` and `hybrid` let a cloud worker read the files, so private files also need `--share-private`.
- **Same work, same ID.** The ID covers files, parameters, limits and engine version. Submitting a job again returns the existing one.
- **Lease.** A worker holds a job for 60 seconds and renews it. If the worker disappears, another one continues from the checkpoint. A worker whose lease has ended cannot renew it, publish or close the job, even if nobody else has taken it.
- **Cancel.** If a job is cancelled before its result is published, nothing is published and the checkpoint stays for `job-retry`. This holds until the last step.
- **Result.** It appears in `runs/jobs/ID/` in one step, with a hash for each file. `job-show`, and a worker that finds a result after a crash, check the job, the record, the exact set of files, sizes and hashes. A job that leaves no files fails.
- **Limits.** Time, output size and number of attempts are enforced. Memory and disk space are checked before the start; `--keep-free` keeps 5 GiB of the disk free. Logs stop at 1 MiB per attempt. The cost limit is always zero.
- **Credentials.** The job process gets a short list of environment variables. Keys and tokens are not on it.

## GPU check
`capabilities` lists NVIDIA cards. That does not prove that a program can use them. `--probe-gpu` starts the installed PyTorch and compares a matrix product and a convolution with the CPU. It also finds PyTorch builds without code for the card, which is the usual problem with RTX 50 cards: they need a build with CUDA 12.8 or newer.

## Limits
- The queue is one file for workers on one computer. Do not put it on a network or cloud drive. Cloud and local workers can share jobs with `--shared`, see [WORKERS.md](WORKERS.md).
- The job process is a separate process, not a sandbox. It runs engine code on untrusted files, as the CLI does.
- Memory use is not limited while a job runs.
- The GPU check was tested with recorded answers only, not with a real card.
- A job can be queued or repeated only while its files are here.
- The ID of a job finds damage and mix-ups. It is not a permission: someone who can write to the project folder can queue any known job for recorded files.
- Links are refused in project, store, job and knowledge folders. On Windows this includes junctions. Commands that only read a single file or a mod folder still check for symlinks only.
