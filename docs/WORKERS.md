# Workers on several computers

A worker in the cloud and one on your own computer can share the jobs of a project through the connected Google Drive. Nobody opens a port: each side only asks Google. This page extends [JOBS.md](JOBS.md) and [DRIVE.md](DRIVE.md); their rules stay valid.

**State:** the queue was tested against the local stand-in for Google Drive only. The setup was tested on hosted Linux and Windows runners. Nothing ran on Google Cloud, with a real Drive account or on the owner's computer yet.

## Set up a worker
```bash
python scripts/setup-worker.py                 # shows what it would download
python scripts/setup-worker.py --authorized    # JDK 25, Ghidra 12.2 and a Python environment
```
- Windows and Linux on x64, Python 3.11 or newer. Everything goes into one folder, `ReverseForge` in the user's home; `--into` changes it. `--no-ghidra` leaves out the JDK and Ghidra.
- JDK and Ghidra come from fixed addresses with a pinned SHA-256. Pillow and the build tool come from pypi.org.
- No administrator, no system setting, no service, no automatic start. Delete the folder to remove it.
- On Windows, Ghidra does not start if the folder of the JDK has a letter like ã. The setup refuses such a folder; use for example `--into C:\ReverseForge`. Projects can be in folders with accents.
- The start command is `rf` (Linux) or `rf.cmd` (Windows).

As a container, for any host: `docker build -f scripts/worker.Dockerfile -t reverseforge-worker .` The image runs as a normal user and holds no credential and no project.

## Share jobs
```bash
$rf transfer-plan $P gdrive: --id A-0123456789abcdef --authorized && $rf transfer-run $P private/transfers/PLAN.json --authorized
$rf job-submit $P decompile --id A-0123456789abcdef --mode cloud --share-private --shared --authorized
$rf job-list $P --shared
$rf job-fetch $P J-...            # result into runs/jobs/, checked
```
On the other computer, with its own Drive connection:
```bash
$rf worker-run FOLDER --shared --project PROJECT_ID --location cloud --idle-seconds 900 --authorized
```
If `FOLDER` does not exist, it is rebuilt from the manifest in Drive. `project-rebuild FOLDER` does only that. Names, hashes and origins come back; contents are fetched one by one when a job needs them. The task history stays in the original project.

`job-show`, `job-cancel` and `job-retry` also accept `--shared`. Without it, all commands use the local queue as before.

## Mode of a project
One setting decides where jobs run, so the other commands do not have to be told each time.
```bash
$rf project-mode $P --mode hybrid --cache-bytes 20000000000   # without options: show it
$rf job-start $P decompile --id A-0123456789abcdef --authorized
$rf work-here $P --idle-seconds 3600 --authorized
$rf project-overview $P --online
```
| Mode | `job-start` | `work-here` on this computer |
| --- | --- | --- |
| `local` (default) | queue of this computer; no network | runs all jobs |
| `cloud` | stores the files in Drive and uses the shared queue | refuses; only cloud workers run jobs |
| `hybrid` | shared queue; any worker that fits | runs jobs of both queues |

In `hybrid`, private files stay on this computer unless `project-mode --share-private` allows cloud workers to read them. While Drive is not connected, `hybrid` uses the local queue and says so, and `cloud` refuses.

## Results and disk space
**Owner correction, not yet implemented:** the current automatic behaviour described below is superseded by [AGENT_WORKSPACE_PLAN.md](AGENT_WORKSPACE_PLAN.md). Do not enable automatic result saving or cleanup on real user data. A project's default must be local-only, and upload/retention choices are independent of execution location. No automatic deletion from Drive or project files. The new policy is a release gate for real use.
- With a store (`--store gdrive:` or a private folder), finished results are recorded and copied there before the next job starts. Then the oldest fetched files and results are removed until the cache limit is met. Only checked copies count, and `inputs/` is never touched.
- `results-save` does the same by hand; `--fetch` first brings finished shared jobs here. `results-restore PROJECT JOB` brings removed files back and checks the whole result.
- If Drive cannot be reached, results stay here and are saved next time. A changed result is not saved.
- A result with more than 1000 files is not saved automatically.

## Which workers are there
A worker of the shared queue announces itself: a random number for the computer, `cloud` or `local`, system, known tools, memory and free disk space. No computer or user name. `job-list --shared` lists workers of the last week, and `job-route --shared` says who can take a job and whether your own computer is needed. This is information only; the queue decides who gets a job.

## Why Drive and not Firestore
| | Queue in Drive | Firestore |
| --- | --- | --- |
| New service, account or cost | none | Google Cloud project; may need active billing after the trial |
| After the trial ends | keeps working | has to be moved |
| Access | same narrow permission as the files | another credential |
| One winner per attempt | a file ID can be created only once | transactions |
| Speed | seconds; workers ask every 30 seconds | faster |

Jobs here take minutes, so speed does not decide. An export is not needed to leave Google Cloud, because nothing of the queue is there.

## How it decides
Drive has no transactions, but [creates a file with a given ID only once](https://developers.google.com/workspace/drive/api/guides/create-file); a second try gets an error.
- **Attempt.** Each job gets its attempt IDs when it is submitted. Who creates the file with the next one has the job. A lost answer is recognized by a random mark.
- **Outcome.** Each job has one outcome ID. The first file with it counts: done, failed or cancelled. So a cancelled job never gets a result, and a job never gets two.
- **Lease.** 10 minutes, renewed every minute, measured with Google's clock. An expired attempt cannot renew, publish or close the job. A worker without connection stops about 2 minutes before its lease ends.
- **Result.** Files are uploaded first, then a record with their hashes, then the outcome. If the upload breaks, the next attempt on the same computer continues with the finished work.
- **No commands.** A worker builds each job again from the register and compares it, as with the local queue. A changed job file is skipped. `job-fetch` checks record, paths, sizes and hashes before a result appears.
- **Privacy.** Private files need `--share-private` for `cloud` and `hybrid`. A job with `--mode local` is taken only by workers started with `--location local`, but its files are in Drive.
- `cache-clean` leaves files alone that a shared job reads on that computer.

## Google Cloud trial: list for approval
Nothing is created by the engine. `scripts/gcp-plan.py` prints the list, the estimate and every command, including those that remove everything:
```bash
python scripts/gcp-plan.py --cloud-project YOUR-PROJECT --project PROJECT_ID --commit COMMIT_OF_MAIN
```
| Resource | Value |
| --- | --- |
| Machine | 1 × `e2-standard-2` (2 vCPU, 8 GB), Debian 12, `us-central1-a`, no GPU |
| Running time | 2 hours; then Google [deletes the machine](https://docs.cloud.google.com/compute/docs/instances/limit-vm-runtime), even if the worker hangs |
| Disk | 30 GB, deleted with the machine |
| Network | own network without incoming rules; one temporary address for outgoing connections |
| Permission | one service account that can read one secret |
| Secret | the Drive connection, sent by `credential-pipe` without showing it |
| Estimate | about 0.15 USD of trial credit for the 2 hours, without network traffic ([machines](https://cloud.google.com/products/compute/pricing/general-purpose), [disk](https://cloud.google.com/compute/disks-image-pricing), [address](https://cloud.google.com/vpc/network-pricing), checked 2026-12-28) |

The Drive connection gives access to the files that the app made or that you selected, not to the rest of your Drive. For runs later than 7 days after the sign-in, the OAuth app needs the status "In production". Do not upgrade the account.

## Limits
- `scripts/gcp-startup.sh` was only checked for syntax. The container was tested without network and without Drive.
- A job process is not a sandbox. It runs as the same user as the worker, and that user can read the mounted Drive connection.
- `--location` is what the person who starts the worker says. It is not proved.
- Google's list of files can be a few seconds old. That can delay a job, but not give it to two workers.
- If two computers submit the same job in the same moment, it can run twice. One of the two entries counts.
- Results go up file by file, so a job with thousands of images is slow to upload.
- Old queue files stay in Drive. They are small.
- Both sides need the same engine version.
