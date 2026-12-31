param([switch]$Offline,[switch]$OnlineTest,[switch]$SkipTests,[string]$Iscc)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (Test-Path .tools\cargo\bin\rustup.exe) {
    $env:CARGO_HOME = "$PSScriptRoot\.tools\cargo"
    $env:RUSTUP_HOME = "$PSScriptRoot\.tools\rustup"
    $env:PATH = "$env:CARGO_HOME\bin;$PSScriptRoot\.tools\mingw64\bin;$env:PATH"
    $env:npm_config_cache = "$PSScriptRoot\.tools\npm"
}
$env:CARGO_BUILD_JOBS = 4
$env:CARGO_PROFILE_DEV_DEBUG = '0'
$env:CARGO_PROFILE_DEV_INCREMENTAL = 'false'
function Assert-MapperBuild([string]$task) {
    if ($LASTEXITCODE -ne 0) {throw "$task failed ($LASTEXITCODE)"}
}
if (!(Test-Path node_modules\.bin\vite.cmd)) {
    npm.cmd ci
    Assert-MapperBuild 'Install frontend dependencies'
}
New-Item -ItemType Directory -Force -Path output\portable,qa | Out-Null
npm.cmd run build
Assert-MapperBuild 'Frontend'
$cargoArgs = @('--manifest-path','src-tauri/Cargo.toml','--locked','--features','custom-protocol')
if ($Offline) {$cargoArgs += '--offline'}
if (!$SkipTests) {
    cargo test --release @cargoArgs
    Assert-MapperBuild 'Rust tests'
    npm.cmd test -- --reporter=list --output qa/test-out
    Assert-MapperBuild 'Edge tests'
}
cargo build --release @cargoArgs
Assert-MapperBuild 'Rust build'
Copy-Item -LiteralPath src-tauri\target\release\geopoint-studio.exe -Destination output\portable\GeoPointMapper2.exe
$dll = 'src-tauri\target\release\WebView2Loader.dll'
if (Test-Path $dll){Copy-Item -LiteralPath $dll -Destination output\portable}
node notices.mjs
Assert-MapperBuild 'Third-party notices'
Copy-Item -LiteralPath README.md,NOTICE.txt -Destination output\portable
if (!$SkipTests) {
    $nativeArgs=@('--self-test',('"'+(Resolve-Path -LiteralPath 'tests/legacy.gpmap').Path+'"'))
    if($OnlineTest){$nativeArgs+='--network-test'}
    $app = Start-Process -FilePath "$PSScriptRoot\output\portable\GeoPointMapper2.exe" -WindowStyle Hidden -WorkingDirectory "$PSScriptRoot\output\portable" -ArgumentList $nativeArgs -PassThru
    if (!$app.WaitForExit(85000) -or $app.ExitCode -ne 0) {throw "Native test failed ($($app.ExitCode))"}
    Write-Output 'Native test passed'
    if($OnlineTest){Write-Output 'Online test passed (desktop updater including fallback, WebView2 map)'}
}
$artifacts=@('output\GeoPointMapper-2.0.0-portable.zip')
$payload=@("output\portable\GeoPointMapper2.exe","output\portable\README.md","output\portable\NOTICE.txt")
if(Test-Path $dll){$payload+="output\portable\WebView2Loader.dll"}
Compress-Archive -LiteralPath $payload -DestinationPath $artifacts[0] -Force
if (!$Iscc){
 foreach ($path in @('.tools\inno\ISCC.exe','..\tools\innosetup\ISCC.exe',"$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe","$([Environment]::GetFolderPath('ProgramFilesX86'))\Inno Setup 6\ISCC.exe")) {
  if(Test-Path -LiteralPath $path){$Iscc=(Resolve-Path -LiteralPath $path).Path;break}
 }
}
if ($Iscc){
    & "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /platform:x64 /win32icon:src-tauri\icons\icon.ico /out:output\LegacyLauncher.exe LegacyLauncher.cs
    Assert-MapperBuild 'Legacy launcher'
    & $Iscc /Qp installer.iss
    Assert-MapperBuild 'Inno Setup'
    $artifacts+='output\GeoPointMapper-2.0.0-Setup-x64.exe'
} else {Write-Warning 'Specify -Iscc to build the installer.'}
$items=Get-Item -LiteralPath $artifacts | ForEach-Object { @{name=$_.Name;size_bytes=$_.Length;sha256=(Get-FileHash -LiteralPath $_.FullName).Hash.ToLowerInvariant()} }
$manifest=@{product='GeoPoint Mapper';version='2.0.0';tag='2.0.0';architecture='x64';build_type='release';release_notes=@{ru=(Get-Content -Encoding UTF8 -Raw CHANGELOG.md)};artifacts=@($items)} | ConvertTo-Json -Depth 4
[IO.File]::WriteAllText("$PSScriptRoot\output\release_manifest.json",$manifest,[Text.UTF8Encoding]::new($false))
Get-Item -LiteralPath $artifacts | Get-FileHash -Algorithm SHA256 | ForEach-Object {"$($_.Hash)  $(Split-Path -Leaf $_.Path)"} | Set-Content -Encoding ascii output\SHA256SUMS.txt

if (!$SkipTests -and $Iscc) {
    cargo test --release @cargoArgs -- --ignored check_packaged_updates
    Assert-MapperBuild 'Validate both packages with the desktop updater'
}
