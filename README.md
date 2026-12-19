# Orca v1.4.315 (Linux deb + Windows x64)

Mirror of the x86-64 binaries from
<https://github.com/stablyai/orca/releases/tag/v1.4.315>, stored in this repo so the
tag can be synced without downloading GitHub Release assets.

Each binary exceeds GitHub's 100 MiB per-file git limit, so it is split into
90 MiB parts (`<name>.part001`, `<name>.part002`, ...). Reassemble and verify:

- Linux / macOS: `./join.sh`
- Windows PowerShell: `.\join.ps1`

| File | Size | Parts | SHA-256 |
| --- | ---: | ---: | --- |
| `orca-ide_1.4.315_amd64.deb` | 211,901,156 bytes | 3 | `32274d2cb241986455f40035e042d986fb5c41808389eb304e6da96cd59483b8` |
| `orca-windows-setup.exe` | 223,363,328 bytes | 3 | `7415dfa5891ae5a28d07b7e7a3fb4c2b961057cf9f672a6d0379b41af1aa0457` |
