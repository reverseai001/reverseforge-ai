# Google Drive, credentials and local cache

Setup steps for the owner are in [CONFIGURACAO.md](CONFIGURACAO.md) (Portuguese). So far, the Drive code has only run against a local stand-in, `tests/fake_google.py`, which was written from Google's documentation. It has not been used with a real account.

```bash
rf="python -m reverseforge.cli"
$rf drive-connect --client-file client.json --folder LINK --allow-network
$rf project-mode $P --storage manual      # a new project is local-only
$rf transfer-plan $P gdrive: --id A-0123456789abcdef --authorized
$rf transfer-run $P private/transfers/PLAN.json --authorized      # run again after an interruption
$rf transfer-fetch $P gdrive: --id A-0123456789abcdef --authorized   # into runs/cache/
$rf cache-clean $P gdrive: --max-bytes 20000000000 --authorized   # only shows a list; --approve CODE removes it
```

`gdrive:` works wherever a store folder does. The rules of [ARTIFACTS.md](ARTIFACTS.md) stay valid. What may be sent or removed is in [STORAGE.md](STORAGE.md).

In the Studio, the page Armazenamento does the same (`reverseforge/moves.py`): one sign-in or transfer at a time, in a thread of the engine. The plan stays in the project and `private/transfers/last.json` names the last one, so a transfer that was paused, failed or was cut off is offered again, with the same list. Files are brought back only to the place that the register names, and only if nothing is there. The space of ReverseForge is the sum of the files that the app made; the space of the account comes from Google. Bringing back many files asks Google for the list once for each file, so thousands of small ones take long.

## Permission
- The only scope is `drive.file`. If Google grants anything else, the sign-in is dropped.
- The user selects one existing folder in Google's picker. Then the app writes, reads and removes one small file there. If that fails, nothing is saved. A folder made by the app is used only with `--own-folder`.
- The sign-in uses the system browser, PKCE, a random state and a loopback address.
- Only the app's own files are listed. Nothing else in the folder is read, moved or deleted.

## What is in the folder
```text
ReverseForge AI/              selected by the user
  my-app (1a2b3c4d)/          one for each project
    manifest-0001.json        names, sizes, hashes and origin of the files; the highest number is current
    objects/SHA-256           contents
    receipts/                 one for each finished transfer
    queue/                    shared jobs, if you use them
```
Manifests and receipts are never replaced. A change adds a version, and each version names its own hash, so a damaged one is not used and the older one stays. Old versions are small and are not removed. Names are readable, but the app finds its folders by private properties. Two folders for the same project are refused.

## Transfers
- A file of up to 5 MiB goes up whole, in one request, and the requests of one transfer share one connection. The local hash is checked before anything is sent. If the answer is lost, the file is looked for before it is sent again.
- A larger file goes up in parts of 8 MiB. After an interruption, Google is asked how much arrived. An unfinished upload is kept for a week.
- The last part is sent only if the whole source has the recorded hash. Then Google's own SHA-256 is compared. A copy counts as stored only if both match.
- The speed in the window is that of the last 30 seconds, and the time left uses the last two minutes, over all files together. Neither starts again with each file. Waiting for Google counts as time.
- Downloads keep a journal of part hashes and are hashed again at the end.
- Rate limits, server errors and lost connections are repeated up to six times with growing pauses.
- The address of an unfinished upload would let someone complete that upload. It is kept outside the project, in the user's local application folder. It counts only for the same file, store and folder, and Google cannot have more than was sent.
- The app removes no file in Drive. An upload with a wrong checksum stays there, does not count as a copy, and is named in the error.

## Cache
`cache-clean` manages only `runs/cache/`, where fetched copies go, and recorded results in `runs/jobs/`. It lists the oldest first until the limit is reached, and removes only the approved list. A file is removed only if it still matches the register, no waiting or running job reads it, and the store confirms an intact copy at that moment. The last look and the removal happen while the queue is locked, so no job can start to need the file in between. Google is asked shortly before, and must show the copy under its name in its folder. A change that you make in Drive after that answer cannot be noticed, so do not move files there while the cache is being cleaned. A job whose input was removed is refused with the command that brings it back. `inputs/` is never touched. After cleaning, `job-show` reports that result files are missing until they are fetched again.

## Credentials
- Windows Credential Manager, or the Linux desktop keyring through `secret-tool`. Without one of them, nothing is saved; there is no plain text fallback.
- A cloud environment can mount its secrets as files and set `REVERSEFORGE_SECRETS_DIR`. That folder is only read. The engine cannot check who else can read it.
- Values are never accepted on the command line and never printed. A job process gets neither values nor that variable.
- Requests with a credential go only to a fixed list of hosts, and redirects are not followed.

## Limits
- Programs that run under the same user account can read the same credential store. A job process is separate, but not a sandbox.
- Files are not encrypted before upload. Google can technically read them.
- The lock works on one computer. Two computers cannot damage a stored file, and the manifest keeps files that another one stored, except if both write it in the same moment. If both start the same project at once, Drive can end up with two folders, which are then refused.
- `project-rebuild` brings a project to a second computer, without its task history. See [WORKERS.md](WORKERS.md).
- macOS has no credential store here.
