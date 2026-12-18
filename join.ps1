$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
foreach ($name in @('orca-ide_1.4.314_amd64.deb', 'orca-windows-setup.exe')) {
    $out = [System.IO.File]::Create($name)
    try {
        Get-ChildItem "$name.part*" | Sort-Object Name | ForEach-Object {
            $in = [System.IO.File]::OpenRead($_.FullName)
            try { $in.CopyTo($out) } finally { $in.Dispose() }
        }
    } finally { $out.Dispose() }
}
foreach ($line in Get-Content SHA256SUMS.txt) {
    if ($line -match '^([0-9a-f]{64})\s+(.+)$') {
        $actual = (Get-FileHash $Matches[2] -Algorithm SHA256).Hash.ToLower()
        if ($actual -ne $Matches[1]) { throw "SHA256 mismatch: $($Matches[2])" }
        Write-Host "$($Matches[2]): OK"
    }
}
Write-Host 'OK: reassembled and verified'
