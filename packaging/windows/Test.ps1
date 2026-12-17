#Requires -Version 7.2
# Disposable runner only. Never uninstall or repair an existing installation.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') {
    throw 'Use the Sareo Windows workflow on a clean GitHub-hosted runner'
}
$dist = (Resolve-Path "$PSScriptRoot\..\..\dist").Path
$installer = (Get-Item "$dist\installer\Sareo-Setup-*-windows-x64.exe").FullName
$appDir = "$env:LOCALAPPDATA\Programs\Sareo"
$data = "$env:LOCALAPPDATA\Sareo"
$shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'Sareo.lnk'
$reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\Zinverno.Sareo_is1'
foreach ($p in @($appDir,$data,$shortcut,$reg)) {
    if (Test-Path $p) { throw 'Existing installation or profile' }
}
$report = "$dist\report"
$fixtures = "$dist\fixtures"
function Get-FixtureHashes {
    (Get-ChildItem -LiteralPath $fixtures -Recurse -File | Sort-Object FullName | Get-FileHash).Hash -join ','
}
$hashes = Get-FixtureHashes
if (!$hashes) { throw 'Missing fixtures' }
$evidence = [ordered]@{
    OS = (Get-CimInstance Win32_OperatingSystem).Caption
    build = [Environment]::OSVersion.Version.ToString()
    graphics = @((Get-CimInstance Win32_VideoController).Name)
    sound = @(Get-CimInstance Win32_SoundDevice | Select-Object Name,Status)
    networkRules = 0
    shortcut_ms = @()
}
$rules = @()
function Invoke-Setup([string]$Tool) {
    $proc = Start-Process -FilePath $Tool -ArgumentList '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-' -Wait -PassThru
    if ($proc.ExitCode -ne 0) { throw "Setup failed $($proc.ExitCode)" }
}
function Test-Shortcut {
    $lnk = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcut)
    if ($lnk.TargetPath -ne "$appDir\Sareo.exe") { throw 'Wrong shortcut target' }
    $timer = [Diagnostics.Stopwatch]::StartNew()
    Start-Process -FilePath $shortcut
    do {
        Start-Sleep -Milliseconds 100
        $proc = Get-Process -Name Sareo -ErrorAction SilentlyContinue
        if ($timer.Elapsed.TotalSeconds -gt 75) { throw 'No application window' }
    } until ($proc -and $proc.MainWindowHandle -ne 0)
    $evidence.shortcut_ms += $timer.ElapsedMilliseconds
    Write-Host "Window after $($timer.ElapsedMilliseconds) ms"
    if ($proc.Path -ne "$appDir\Sareo.exe" -or $proc.MainWindowTitle -notmatch 'Sareo') { throw 'Unexpected window' }
    $modules = $proc.Modules | Where-Object { $_.ModuleName -match '^(Qt6|python3|mpv-2|msvcp140(?!_win)|vcruntime140|qwindows|shiboken6)' }
    $evidence.modules = @($modules.ModuleName | Sort-Object)
    foreach ($dll in @('python313.dll','Qt6Quick.dll','qwindows.dll','mpv-2.dll')) {
        if ($dll -notin $evidence.modules) { throw "Missing $dll" }
    }
    foreach ($dll in $modules) {
        if (!$dll.FileName.StartsWith("$appDir\",[StringComparison]::OrdinalIgnoreCase)) { throw "External $($dll.ModuleName)" }
    }
    # Get-Process does not retain an exit handle unless it is opened before exit.
    $handle = $proc.Handle
    if (!$proc.CloseMainWindow()) { throw 'WM_CLOSE failed' }
    if (!$proc.WaitForExit(30000)) { throw 'Shutdown timed out' }
    Write-Host "Shortcut exit $($proc.ExitCode)"
    if ($proc.ExitCode -ne 0) { throw "Shortcut exit code <$($proc.ExitCode)>" }
}
function Test-Session([string]$Mode, [string]$Zoom) {
    $env:QT_SCALE_FACTOR = $Zoom
    & "$appDir\python.exe" -I -B -X utf8 -u "$PSScriptRoot\check.py" $fixtures "$report\$Mode" $Mode
    if ($LASTEXITCODE) { throw "Installed session failed ($Mode)" }
    if (Get-Process -Name Sareo,ffmpeg,ffprobe -ErrorAction SilentlyContinue) { throw 'Orphaned media process' }
}
try {
    foreach ($exe in @($installer,"$appDir\Sareo.exe","$appDir\python.exe","$appDir\ffmpeg.exe","$appDir\ffprobe.exe")) {
        $rules += New-NetFirewallRule -DisplayName 'Sareo offline CI' -Program $exe -Action Block -Direction Outbound -Profile Any
    }
    $evidence.networkRules = $rules.Count
    $decoy = New-Item -ItemType Directory -Path "$env:RUNNER_TEMP\Пустой каталог"
    Set-Location $decoy
    foreach ($name in @('mpv-2.dll','ffmpeg.exe','ffprobe.exe')) { Set-Content $name 'wrong file' }
    $env:PATH = "$decoy;$env:SystemRoot\System32;$env:SystemRoot"
    $env:PYTHONPATH = $env:QT_PLUGIN_PATH = $env:QML_IMPORT_PATH = $decoy.FullName
    Invoke-Setup $installer
    if (!(Test-Path $reg)) { throw 'Missing Apps registration' }
    foreach ($file in Get-ChildItem "$dist\app" -File -Recurse) {
        $path = $file.FullName.Substring("$dist\app\".Length)
        if ((Get-FileHash -LiteralPath $file.FullName).Hash -ne (Get-FileHash -LiteralPath "$appDir\$path").Hash) {
            throw "Changed installed file $path"
        }
    }
    $evidence.installedFiles = @(Get-ChildItem "$dist\app" -File -Recurse).Count
    try { Test-Shortcut } catch { $shortcutFailure = $_; Write-Warning $_ }
    Test-Session 'full' '1'
    if ($shortcutFailure) { throw $shortcutFailure }
    Invoke-Setup $installer
    Test-Session 'restored' '1.5'
    Invoke-Setup "$appDir\unins000.exe"
    if ((Test-Path "$appDir\Sareo.exe") -or (Test-Path $shortcut) -or (Test-Path $reg) -or
        !(Test-Path $data) -or (Get-FixtureHashes) -ne $hashes) { throw 'Uninstall changed data or left app registered' }
    Invoke-Setup $installer
    Test-Shortcut
    Test-Session 'reinstalled' '1'
    if ((Get-FixtureHashes) -ne $hashes) { throw 'Changed source media' }
    $evidence.result = 'ok'
} finally {
    $evidence | ConvertTo-Json -Depth 4 | Set-Content "$report\installed.json" -Encoding utf8
    $rules | Remove-NetFirewallRule
}
