# orca-release

Mirror of the **Linux (deb) + Windows x86-64** binaries from
[stablyai/orca](https://github.com/stablyai/orca/releases), stored as git tags
so a version can be synced by tag without downloading GitHub Release assets.

## Layout

- `main` — only the sync workflow, script and this README. No binaries.
- Tag `vX.Y.Z` (e.g. `v1.4.306`) — an orphan commit containing **only that
  version's files**:
  - `orca-ide_X.Y.Z_amd64.deb.part001`, `.part002`, ... (Linux x86-64)
  - `orca-windows-setup.exe.part001`, `.part002`, ... (Windows x86-64)
  - `SHA256SUMS.txt`, `MANIFEST.json`, `join.sh`, `join.ps1`, `README.md`

Each binary is larger than GitHub's 100 MiB per-file git limit
(deb ≈ 206 MB, exe ≈ 218 MB), so it is split into 90 MiB parts.

## Getting a version

Sync / clone the tag you need, then reassemble and verify:

```sh
git clone --branch v1.4.306 --depth 1 https://github.com/ytingchou/orca-release.git
cd orca-release
./join.sh        # Linux / macOS: creates the .deb and .exe, checks SHA-256
```

On Windows, run `.\join.ps1` in PowerShell instead. Both scripts rebuild the
original files byte-for-byte and verify them against `SHA256SUMS.txt`.

## Automation

`.github/workflows/sync-orca-releases.yml` runs every 6 hours (and on manual
dispatch). It checks upstream stable releases (prereleases and the Android
builds are ignored) and, for each release newer than the newest local tag,
downloads the deb + exe, splits them, and pushes a new tag. The first run
backfills the latest 2 stable releases, and only the latest 2 version
tags are kept (older ones are deleted automatically). To sync a specific older version,
run the workflow manually with the `tags` input (e.g. `v1.4.302`).

Note: each version is roughly 425 MB and upstream ships 2-3 stable releases
a day, so this repo keeps only the latest 2 version tags (roughly 850 MB of
binaries); older tags are deleted automatically after each successful sync.
Change the `INPUT_KEEP_LATEST` fallback in
`.github/workflows/sync-orca-releases.yml` to retain a different count
(`0` keeps everything).
