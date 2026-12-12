#!/usr/bin/env python3
"""Mirror selected stablyai/orca release binaries into this repo, one tag per version.

For every synced upstream stable release this creates an orphan commit whose
tree contains ONLY that version's files, and tags it with the upstream tag
(e.g. v1.4.306). The binaries exceed GitHub's 100 MiB per-file git limit, so
each one is split into 90 MiB parts (<name>.part001, .part002, ...) alongside
SHA256SUMS.txt, MANIFEST.json and join scripts to reassemble + verify.

Synced assets (x86-64 only):
  - Linux:   orca-ide_<version>_amd64.deb
  - Windows: orca-windows-setup.exe

Selection logic:
  - INPUT_TAGS set        -> exactly those tags (skipping ones already here)
  - no version tags yet   -> latest INPUT_BACKFILL stable releases (default 3)
  - otherwise             -> stable releases newer than the newest local tag

Retention (INPUT_KEEP_LATEST, default 0 = keep everything): each version adds
~425 MB of already-compressed binaries, and upstream ships 2-3 stable
releases a day, so keeping every tag crosses GitHub's strongly-recommended
5 GB repository size within days. When set to N > 0, after syncing, version
tags older than the newest N are deleted from the remote (their orphan
commits become unreachable; GitHub reclaims the space on its next gc).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

UPSTREAM = "stablyai/orca"
CHUNK = 90 * 1024 * 1024  # 90 MiB, safely under GitHub's 100 MiB file limit
VERSION_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
WORKSPACE = os.environ.get("GITHUB_WORKSPACE") or os.getcwd()
MAIN_BRANCH = os.environ.get("MAIN_BRANCH") or "main"


def log(msg):
    print(msg, flush=True)


def parse_version(tag):
    m = VERSION_RE.match(tag or "")
    return tuple(int(x) for x in m.groups()) if m else None


def api_get(url):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "orca-release-sync",
        **({"Authorization": f"Bearer {os.environ['GH_TOKEN']}"}
           if os.environ.get("GH_TOKEN") else {}),
    })
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)


def fetch_stable_releases():
    releases = api_get(f"https://api.github.com/repos/{UPSTREAM}/releases?per_page=50")
    stable = [r for r in releases
              if not r.get("draft") and not r.get("prerelease")
              and parse_version(r.get("tag_name"))]
    stable.sort(key=lambda r: parse_version(r["tag_name"]), reverse=True)
    return stable


def fetch_release(tag):
    return api_get(f"https://api.github.com/repos/{UPSTREAM}/releases/tags/{tag}")


def select_releases(stable, existing_tags, backfill, explicit_tags):
    """Return releases to sync, oldest first."""
    existing = {t for t in existing_tags if parse_version(t)}
    if explicit_tags:
        by_tag = {r["tag_name"]: r for r in stable}
        picked = []
        for tag in explicit_tags:
            if tag in existing:
                log(f"skip {tag}: already synced")
            elif tag in by_tag:
                picked.append(by_tag[tag])
            else:
                picked.append(fetch_release(tag))
        return sorted(picked, key=lambda r: parse_version(r["tag_name"]))
    if not existing:
        picked = stable[:backfill]
    else:
        newest = max(parse_version(t) for t in existing)
        picked = [r for r in stable if parse_version(r["tag_name"]) > newest]
    return sorted(picked, key=lambda r: parse_version(r["tag_name"]))


def pick_assets(release):
    version = release["tag_name"][1:]  # strip leading v
    wanted = {
        f"orca-ide_{version}_amd64.deb": None,   # Linux x86-64
        "orca-windows-setup.exe": None,          # Windows x86-64
    }
    for asset in release.get("assets", []):
        if asset["name"] in wanted:
            wanted[asset["name"]] = asset
    missing = [n for n, a in wanted.items() if a is None]
    if missing:
        raise RuntimeError(f"{release['tag_name']}: missing upstream assets {missing}")
    return list(wanted.values())


def download(asset, dest):
    """Download via the public browser URL (no auth header to leak on redirect)."""
    last_err = None
    for attempt in range(1, 4):
        try:
            req = urllib.request.Request(asset["browser_download_url"],
                                         headers={"User-Agent": "orca-release-sync"})
            h = hashlib.sha256()
            size = 0
            with urllib.request.urlopen(req, timeout=300) as resp, open(dest, "wb") as f:
                while True:
                    block = resp.read(1024 * 1024)
                    if not block:
                        break
                    f.write(block)
                    h.update(block)
                    size += len(block)
            if size != asset["size"]:
                raise RuntimeError(f"size mismatch: got {size}, expected {asset['size']}")
            return size, h.hexdigest()
        except Exception as e:  # noqa: BLE001 - retry any transient failure
            last_err = e
            log(f"download {asset['name']} attempt {attempt} failed: {e}")
            time.sleep(10 * attempt)
    raise RuntimeError(f"download {asset['name']} failed: {last_err}")


def split_file(path, chunk=CHUNK):
    parts = []
    with open(path, "rb") as f:
        i = 1
        while True:
            data = f.read(chunk)
            if not data:
                break
            part = f"{path}.part{i:03d}"
            with open(part, "wb") as out:
                out.write(data)
            assert os.path.getsize(part) < 100 * 1024 * 1024
            parts.append(os.path.basename(part))
            i += 1
    os.remove(path)
    return parts


def write_helpers(staging, release, files):
    tag = release["tag_name"]
    names = [f["name"] for f in files]

    with open(os.path.join(staging, "SHA256SUMS.txt"), "w") as f:
        for item in files:
            f.write(f"{item['sha256']}  {item['name']}\n")

    manifest = {
        "version": tag,
        "source": f"https://github.com/{UPSTREAM}/releases/tag/{tag}",
        "published_at": release.get("published_at"),
        "chunk_bytes": CHUNK,
        "files": files,
    }
    with open(os.path.join(staging, "MANIFEST.json"), "w") as f:
        json.dump(manifest, f, indent=2)
        f.write("\n")

    join_sh = ["#!/bin/sh", "set -eu", 'cd "$(dirname "$0")"']
    for name in names:
        join_sh.append(f'cat "{name}".part* > "{name}"')
    join_sh += [
        "if command -v sha256sum >/dev/null 2>&1; then",
        "  sha256sum -c SHA256SUMS.txt",
        "else",
        "  shasum -a 256 -c SHA256SUMS.txt",
        "fi",
        'echo "OK: reassembled and verified"',
    ]
    sh_path = os.path.join(staging, "join.sh")
    with open(sh_path, "w", newline="\n") as f:
        f.write("\n".join(join_sh) + "\n")
    os.chmod(sh_path, 0o755)

    ps_names = ", ".join(f"'{n}'" for n in names)
    join_ps1 = f"""$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
foreach ($name in @({ps_names})) {{
    $out = [System.IO.File]::Create($name)
    try {{
        Get-ChildItem "$name.part*" | Sort-Object Name | ForEach-Object {{
            $in = [System.IO.File]::OpenRead($_.FullName)
            try {{ $in.CopyTo($out) }} finally {{ $in.Dispose() }}
        }}
    }} finally {{ $out.Dispose() }}
}}
foreach ($line in Get-Content SHA256SUMS.txt) {{
    if ($line -match '^([0-9a-f]{{64}})\\s+(.+)$') {{
        $actual = (Get-FileHash $Matches[2] -Algorithm SHA256).Hash.ToLower()
        if ($actual -ne $Matches[1]) {{ throw "SHA256 mismatch: $($Matches[2])" }}
        Write-Host "$($Matches[2]): OK"
    }}
}}
Write-Host 'OK: reassembled and verified'
"""
    with open(os.path.join(staging, "join.ps1"), "w", newline="\n") as f:
        f.write(join_ps1)

    rows = "\n".join(
        f"| `{f['name']}` | {f['size']:,} bytes | {len(f['parts'])} | `{f['sha256']}` |"
        for f in files)
    readme = f"""# Orca {tag} (Linux deb + Windows x64)

Mirror of the x86-64 binaries from
<https://github.com/{UPSTREAM}/releases/tag/{tag}>, stored in this repo so the
tag can be synced without downloading GitHub Release assets.

Each binary exceeds GitHub's 100 MiB per-file git limit, so it is split into
90 MiB parts (`<name>.part001`, `<name>.part002`, ...). Reassemble and verify:

- Linux / macOS: `./join.sh`
- Windows PowerShell: `.\\join.ps1`

| File | Size | Parts | SHA-256 |
| --- | ---: | ---: | --- |
{rows}
"""
    with open(os.path.join(staging, "README.md"), "w", newline="\n") as f:
        f.write(readme)


def git(*args, check=True):
    return subprocess.run(["git", *args], cwd=WORKSPACE, check=check,
                          capture_output=True, text=True)


def existing_tags():
    git("fetch", "--tags", "--force", "origin", check=False)
    out = git("tag", "--list").stdout
    return [t.strip() for t in out.splitlines() if t.strip()]


def sync_release(release):
    tag = release["tag_name"]
    staging = tempfile.mkdtemp(prefix=f"orca-{tag}-")
    tmp_branch = f"tmp-orca-sync-{tag}"
    try:
        files = []
        for asset in pick_assets(release):
            dest = os.path.join(staging, asset["name"])
            log(f"{tag}: downloading {asset['name']} ({asset['size']:,} bytes)")
            size, sha = download(asset, dest)
            parts = split_file(dest)
            log(f"{tag}: {asset['name']} sha256={sha} parts={len(parts)}")
            files.append({"name": asset["name"], "size": size,
                          "sha256": sha, "parts": parts})
        write_helpers(staging, release, files)

        # Orphan commit: the tag's tree contains only this version's files.
        git("branch", "-D", tmp_branch, check=False)
        git("switch", "--orphan", tmp_branch)
        try:
            for name in sorted(os.listdir(staging)):
                shutil.copy2(os.path.join(staging, name),
                             os.path.join(WORKSPACE, name))
            git("add", "-A")
            git("-c", "user.name=github-actions[bot]",
                "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                "commit", "-m", f"Orca {tag}: Linux deb + Windows x64 (split parts)")
            git("tag", tag)
            git("push", "origin", f"refs/tags/{tag}")
        finally:
            git("switch", "-f", MAIN_BRANCH, check=False)
            git("branch", "-D", tmp_branch, check=False)
        log(f"{tag}: pushed tag")
        return files
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def tags_to_prune(tags, keep_latest):
    """Version tags older than the newest `keep_latest`, oldest first.

    keep_latest <= 0 means keep everything. Non-version tags are never
    pruned. The newest tag is always kept (keep_latest >= 1), so the
    next scheduled run still knows where syncing left off and does not
    re-sync pruned versions.
    """
    if keep_latest <= 0:
        return []
    versions = sorted((t for t in tags if parse_version(t)),
                      key=parse_version)
    return versions[:-keep_latest] if len(versions) > keep_latest else []


def prune_old_tags(keep_latest):
    pruned = tags_to_prune(existing_tags(), keep_latest)
    for tag in pruned:
        git("push", "origin", f":refs/tags/{tag}")
        git("tag", "-d", tag, check=False)
        log(f"pruned old tag {tag} (keep_latest={keep_latest})")
    return pruned


def summary(lines):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a") as f:
            f.write("\n".join(lines) + "\n")


def self_test():
    stable = [{"tag_name": t} for t in
              ("v1.4.306", "v1.4.305", "v1.4.304", "v1.4.302")]
    got = [r["tag_name"] for r in select_releases(stable, [], 3, [])]
    assert got == ["v1.4.304", "v1.4.305", "v1.4.306"], got
    got = [r["tag_name"] for r in
           select_releases(stable, ["v1.4.304", "v1.4.305", "v1.4.306"], 3, [])]
    assert got == [], got  # older gaps are NOT backfilled on schedule
    got = [r["tag_name"] for r in select_releases(stable, ["v1.4.304"], 3, [])]
    assert got == ["v1.4.305", "v1.4.306"], got
    tags = ["v1.4.302", "v1.4.304", "v1.4.305", "v1.4.306", "nightly"]
    assert tags_to_prune(tags, 0) == []          # keep everything
    assert tags_to_prune(tags, 10) == []         # fewer than the limit
    assert tags_to_prune(tags, 2) == ["v1.4.302", "v1.4.304"]
    assert tags_to_prune(tags, 1) == ["v1.4.302", "v1.4.304", "v1.4.305"]
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "x.bin")
        with open(p, "wb") as f:
            f.write(b"a" * 250)
        parts = split_file(p, chunk=100)
        assert parts == ["x.bin.part001", "x.bin.part002", "x.bin.part003"]
        joined = b"".join(open(os.path.join(d, x), "rb").read() for x in parts)
        assert joined == b"a" * 250
    log("self-test OK")


def main():
    if "--self-test" in sys.argv:
        self_test()
        return
    backfill = int(os.environ.get("INPUT_BACKFILL") or 3)
    keep_latest = int(os.environ.get("INPUT_KEEP_LATEST") or 0)
    explicit = [t.strip() for t in (os.environ.get("INPUT_TAGS") or "").split(",")
                if t.strip()]
    stable = fetch_stable_releases()
    log(f"upstream latest stable: {stable[0]['tag_name']}")
    todo = select_releases(stable, existing_tags(), backfill, explicit)
    lines = ["## Orca sync", ""]
    if not todo:
        log("nothing to sync")
        lines.append("Already up to date.")
    for release in todo:  # oldest first; stop on failure so no gap is skipped
        files = sync_release(release)
        detail = ", ".join(f"{f['name']} ({len(f['parts'])} parts)" for f in files)
        lines.append(f"- `{release['tag_name']}`: {detail}")
    # Prune only after a fully successful sync, and never on an explicit
    # tag request (the caller asked for that specific older version).
    if keep_latest > 0 and not explicit:
        pruned = prune_old_tags(keep_latest)
        if pruned:
            lines.append(f"- pruned old tags (keep latest {keep_latest}): "
                         + ", ".join(f"`{t}`" for t in pruned))
    summary(lines)


if __name__ == "__main__":
    main()
