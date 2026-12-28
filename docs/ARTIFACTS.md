# Private artifacts and resumable transfers

This keeps track of large files of a project and copies them to a private folder, such as an external drive. There is no network code, so nothing can be uploaded or charged.

```bash
$rf artifact-add $P inputs/tool.exe --origin "bought in 2024, my copy" --keep-until 2027-06-30 --authorized
$rf artifact-list $P --verify
$rf transfer-plan $P /mnt/private/my-app --id A-0123456789abcdef --authorized
$rf transfer-run $P private/transfers/PLAN.json --authorized       # run again after an interruption
$rf transfer-fetch $P /mnt/private/my-app --id A-0123456789abcdef --out inputs/restored.exe --authorized
```

- **Register:** `private/artifacts.json` holds path, size, SHA-256, origin, sensitivity and an optional date. Expired files are marked, never deleted.
- **Plan:** shows the exact files, bytes, parts and a cost of zero. It refuses remote addresses, because no adapter exists and the price is unknown, and stops when size or free space is not enough.
- **Destination:** an empty folder, or a store of the same project. A folder inside a Git repository is refused, because it could be published.
- **Transfer:** files are copied in parts of 8 MiB, and the hash of each part is recorded. After an interruption, parts that still match are kept. The whole file is read back and hashed before it gets its final name.

Limits: files are not encrypted, so use an encrypted drive for sensitive data. `sensitivity` is only recorded so far; it changes nothing while all stores are private folders. The lock works on one Linux or macOS computer. Tested with small files and a killed process, not with files of many gigabytes or a drive that was unplugged.
