# Orca v1.4.314 (Linux deb + Windows x64)

Mirror of the x86-64 binaries from
<https://github.com/stablyai/orca/releases/tag/v1.4.314>, stored in this repo so the
tag can be synced without downloading GitHub Release assets.

Each binary exceeds GitHub's 100 MiB per-file git limit, so it is split into
90 MiB parts (`<name>.part001`, `<name>.part002`, ...). Reassemble and verify:

- Linux / macOS: `./join.sh`
- Windows PowerShell: `.\join.ps1`

| File | Size | Parts | SHA-256 |
| --- | ---: | ---: | --- |
| `orca-ide_1.4.314_amd64.deb` | 211,546,000 bytes | 3 | `6c0e41ce0da1df644b36fe18aa942cfec2dd4a52d94d1834b20c93400f540f32` |
| `orca-windows-setup.exe` | 223,105,416 bytes | 3 | `243381ab3caa115ebe28a5279788dcb6c6e1b0093a29f5248bd1aa09f97fec9a` |
