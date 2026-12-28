# Private artifacts and resumable transfers

This keeps track of large files of a project and copies them to a private folder, such as an external drive, or to [Google Drive](DRIVE.md) if you connected it. With a folder, nothing leaves the computer.

```bash
$rf artifact-add $P inputs/tool.exe --origin "bought in 2024, my copy" --keep-until 2027-06-30 --authorized
$rf artifact-list $P --verify
$rf transfer-plan $P /mnt/private/my-app --id A-0123456789abcdef --authorized
$rf transfer-run $P private/transfers/PLAN.json --authorized       # run again after an interruption
$rf transfer-fetch $P /mnt/private/my-app --id A-0123456789abcdef --out inputs/restored.exe --authorized
```

- **Register:** `private/artifacts.json` holds path, size, SHA-256, origin, sensitivity and an optional date. Expired files are marked, never deleted.
- **List:** `ok` appears only with `--verify`, when every local file was read and matches. `listed` means that nothing was read, `incomplete` that local files are missing, and `changed` that one differs. `missing_without_stored_copy` names files with no copy on record. A copy on record was not checked by this command.
- **Plan:** shows the exact files, bytes, parts and a cost of zero. It refuses other remote addresses, because no adapter exists and the price is unknown, and stops when size or free space is not enough.
- **Destination:** an empty folder, or a store of the same project. A folder inside a Git repository is refused, because it could be published.
- **Limits hold when the plan runs:** the store is looked at again before the first write. If files that were already stored are now missing, the plan is refused instead of copying more than it showed. `--max-bytes` and free space are checked again too.
- **Links:** symlinks anywhere in a store, in the project paths used, or in unfinished copies are refused, also broken ones. So are unfinished copies with a second hard link.
- **Transfer:** files are copied in parts of 8 MiB, and the hash of each part is recorded. After an interruption, parts that still match are kept. The whole file is read back and hashed before it gets its final name.

Limits: a plan carries a hash, which finds damage but does not prove who wrote it. Every field is checked against the register, yet someone who can write to your project can also make a plan. The checks do not protect against another program that changes the folders during a transfer. Files are not encrypted, so use an encrypted drive for sensitive data. `sensitivity` does not stop a transfer to your own folder or Drive; it only keeps private files from cloud workers. The lock works on one Linux or macOS computer. Tested with a killed process and a 1 GB file, not with files of many gigabytes or a drive that was unplugged.
