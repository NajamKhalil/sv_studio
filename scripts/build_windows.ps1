[CmdletBinding()]
param(
    [string]$Python = "python",
    [string]$InnoCompiler = ""
)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Push-Location $root
try {
    & $Python -m venv build\packaging-env
    if ($LASTEXITCODE) { throw "Cannot create packaging environment" }
    $buildPython = Join-Path $root "build\packaging-env\Scripts\python.exe"
    & $buildPython -m pip install "pyinstaller==6.17.0" "build==1.3.0"
    if ($LASTEXITCODE) { throw "Cannot install build dependencies" }
    & $buildPython -m build
    if ($LASTEXITCODE) { throw "Python package build failed" }
    & $buildPython -m pip install "cryptography>=45,<47"
    if ($LASTEXITCODE) { throw "Cannot install protected-IP crypto dependency" }
    & $buildPython -m PyInstaller --noconfirm --clean packaging\windows\svstudio.spec
    if ($LASTEXITCODE) { throw "Standalone application build failed" }
    $version = (& $buildPython -c "from svstudio import __version__; print(__version__)").Trim()
    $release = Join-Path $root "dist\SVStudio-$version-windows-x64"
    if (Test-Path $release) { Remove-Item $release -Recurse -Force }
    New-Item -ItemType Directory -Path $release -Force | Out-Null
    Copy-Item dist\SVStudio $release -Recurse -Force
    $app = Join-Path $release "SVStudio"
    Copy-Item LICENSE $app
    Copy-Item docs\INSTALL.md (Join-Path $app "INSTALL.md")
    Set-Content (Join-Path $app "VERSION") $version
    foreach ($name in @("vcs", "simv", "dve", "vlogan", "urg", "vcd2vpd", "vpd2vcd")) {
        Set-Content (Join-Path $app "$name.cmd") "@echo off`r`n`"%~dp0svstudio.exe`" $name %*`r`n" -Encoding ASCII
    }
    Compress-Archive -Path "$release\*" -DestinationPath "$release.zip" -Force
    if (!$InnoCompiler) {
        $candidate = Get-Command ISCC.exe -ErrorAction SilentlyContinue
        if ($candidate) { $InnoCompiler = $candidate.Source }
    }
    if ($InnoCompiler) {
        & $InnoCompiler "/DAppVersion=$version" "/DSourceDir=$app" "/DOutputDir=$root\dist" packaging\windows\setup.iss
        if ($LASTEXITCODE) { throw "Windows installer build failed" }
    } else {
        Write-Host "Portable release built. Pass -InnoCompiler <path-to-ISCC.exe> to also build the Windows setup executable."
    }
    Get-FileHash "$release.zip" -Algorithm SHA256 | Format-List
    Write-Host "Release archive: $release.zip"
} finally {
    Pop-Location
}
