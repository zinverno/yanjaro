#Requires -Version 7.2
[CmdletBinding()]
param([switch]$UseNative)
$ErrorActionPreference = 'Stop'
Set-Location (Resolve-Path "$PSScriptRoot\..\..")
$compiler = Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Inno Setup 6\ISCC.exe'
if (!(Test-Path $compiler)) { throw 'Install Inno Setup 6 with Russian messages' }
if (Test-Path dist\app) { throw 'Move the previous dist\app before rebuilding' }
if (!$UseNative) {
    # Build from a Linux filesystem to preserve executable bits and toolchain symlinks.
    wsl.exe --exec bash packaging/windows/prepare.sh
    if ($LASTEXITCODE) { throw 'Native build failed' }
}
python packaging/windows/build.py assemble dist
if ($LASTEXITCODE) { throw 'Assembly failed' }
$version = python -c "import tomllib; print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])"
if ($LASTEXITCODE) { throw 'Cannot read application version' }
& $compiler /Qp "/DSareoVersion=$version" packaging\windows\setup.iss
if ($LASTEXITCODE) { throw 'ISCC failed' }
$file = Get-Item "dist\installer\Sareo-Setup-$version-windows-x64.exe"
$sha = (Get-FileHash $file -Algorithm SHA256).Hash.ToLowerInvariant()
"$sha  $($file.Name)" | Set-Content "$($file.FullName).sha256" -Encoding ascii
New-Item -ItemType Directory -Force dist\report | Out-Null
[ordered]@{
    source = (git rev-parse HEAD)
    version = $version
    compiler = (Get-Item "$([IO.Path]::GetDirectoryName($compiler))\Compil32.exe").VersionInfo.ProductVersion
    compiler_sha256 = (Get-FileHash $compiler).Hash
    bytes = $file.Length
    signature = (Get-AuthenticodeSignature $file).Status.ToString()
    sha256 = $sha
} | ConvertTo-Json | Tee-Object -FilePath dist\report\build.json
