param(
    [string]$OldSetup = "$PSScriptRoot\..\qa\GeoPointMapper-1.5.3-Setup-x64.exe",
    [string]$Setup = "$PSScriptRoot\..\output\GeoPointMapper-2.0.0-Setup-x64.exe"
)
$ErrorActionPreference = 'Stop'
$legacy = 'a36131620d60ca269d98735967f87a91ae8c52fad565b25f04eac857b345a6ab'
if ((Get-FileHash $OldSetup).Hash -ne '062711ce411ccfd8d1c6aa64e8d6751ae89480688133284ca414fe593d2a2968') {
    throw 'Expected the official 1.5.3 x64 installer'
}
$root = New-Item -ItemType Directory -Path "$PSScriptRoot\..\qa\Upgrade $([char]0x42F) $([guid]::NewGuid())"
function Invoke-TestSetup($file, $dir) {
    $args153 = '/SP- /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER /CLOSEAPPLICATIONS'
    $proc = Start-Process -FilePath $file -WindowStyle Hidden -Wait -PassThru -ArgumentList "$args153 /ISOLATED=1 `"/DIR=$dir`""
    if ($proc.ExitCode -ne 0) { throw "$file failed: $($proc.ExitCode)" }
}
$dir = Join-Path $root.FullName 'installed'
$old = Join-Path $dir 'GeoPointMapper.exe'
$new = Join-Path $dir 'GeoPointMapper2.exe'
Invoke-TestSetup $OldSetup $dir
if ((Get-FileHash $old).Hash -ne $legacy) { throw 'Unexpected 1.5.3 executable' }
Invoke-TestSetup $Setup $dir
$launcher = (Get-FileHash $old).Hash
if ($launcher -eq $legacy) { throw 'Legacy executable still active' }
Invoke-TestSetup $Setup $dir
if ((Get-FileHash $old).Hash -ne $launcher -or
    (Get-FileHash "$dir\GeoPointMapper-1.5.3.exe").Hash -ne $legacy) { throw 'Repeat install failed' }

# Exercise the exact executable path used by the 1.5.3 restart helper.
$project = Join-Path $root.FullName 'legacy project.gpmap'
Copy-Item "$PSScriptRoot\legacy.gpmap" $project
$helper = Start-Process -FilePath $old -WindowStyle Hidden -PassThru -ArgumentList "--self-test `"$project`""
$deadline = [datetime]::UtcNow.AddSeconds(10)
do {
    Start-Sleep -Milliseconds 50
    $app = Get-Process -Name GeoPointMapper2 -ErrorAction SilentlyContinue | Where-Object Path -eq $new
} until ($app -or [datetime]::UtcNow -gt $deadline)
if (!$app) { throw 'GeoPointMapper2.exe did not launch' }
$null = $app.Handle
if (!$helper.WaitForExit(5000) -or $helper.ExitCode -ne 0 -or
    !$app.WaitForExit(85000) -or $app.ExitCode -ne 0) { throw "Launch or self-test failed: $($app.ExitCode)" }
Write-Output "Self-test passed: $($app.ExitCode) ($new)"
Invoke-TestSetup "$dir\unins001.exe" $dir
if ((Get-FileHash $old).Hash -ne $legacy) { throw 'Failed to restore 1.5.3' }
Invoke-TestSetup "$dir\unins000.exe" $dir

$clean = Join-Path $root.FullName 'clean'
Invoke-TestSetup $Setup $clean
if ((Test-Path "$clean\GeoPointMapper.exe") -or !(Test-Path "$clean\GeoPointMapper2.exe")) { throw 'Unexpected clean install' }
Copy-Item $project "$clean\GeoPointMapper.exe"
Invoke-TestSetup $Setup $clean
if ((Get-FileHash "$clean\GeoPointMapper.exe").Hash -ne (Get-FileHash $project).Hash) { throw 'Unrelated file changed' }
Invoke-TestSetup "$clean\unins000.exe" $clean
Write-Output 'Rollback, clean install and unrelated file checks passed'
