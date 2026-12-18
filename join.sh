#!/bin/sh
set -eu
cd "$(dirname "$0")"
cat "orca-ide_1.4.314_amd64.deb".part* > "orca-ide_1.4.314_amd64.deb"
cat "orca-windows-setup.exe".part* > "orca-windows-setup.exe"
if command -v sha256sum >/dev/null 2>&1; then
  sha256sum -c SHA256SUMS.txt
else
  shasum -a 256 -c SHA256SUMS.txt
fi
echo "OK: reassembled and verified"
