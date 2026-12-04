[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Installer,
    [string]$TestRoot = $env:TEMP
)
$ErrorActionPreference = "Stop"
$key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{A52094D1-9D61-4B1F-9762-C425A38DD63D}_is1"
if (Test-Path $key) {
    throw "Installer lifecycle test requires a user account without SV Studio installed."
}
$before = [Environment]::GetEnvironmentVariable("Path", "User")
$target = Join-Path $TestRoot ("SV Studio installer test " + [Guid]::NewGuid())
$installed = $false
try {
    $process = Start-Process ([IO.Path]::GetFullPath($Installer)) -ArgumentList @(
        "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR=`"$target`""
    ) -PassThru -Wait
    if ($process.ExitCode -ne 0) { throw "Installer failed: $($process.ExitCode)" }
    $installed = $true
    if (!(Test-Path (Join-Path $target "svstudio.exe"))) { throw "Application not installed" }
    if (!(Test-Path $key)) { throw "Installed Apps registration missing" }
    $path = [Environment]::GetEnvironmentVariable("Path", "User")
    if (($path -split ";") -notcontains $target) { throw "PATH registration missing" }
    $shortcut = Join-Path ([Environment]::GetFolderPath("Programs")) "SV Studio\SV Studio.lnk"
    if (!(Test-Path $shortcut)) { throw "Start Menu shortcut missing" }
    Push-Location $TestRoot
    try {
        & (Join-Path $target "svstudio.exe") demo
        if ($LASTEXITCODE) { throw "Installed demo failed" }
        $gui = Start-Process (Join-Path $target "svstudio-desktop.exe") -PassThru
        try {
            if (!$gui.WaitForInputIdle(15000)) { throw "Desktop application did not initialize" }
            $gui.Refresh()
            if ($gui.MainWindowTitle -ne "SV Studio") { throw "Native application window missing" }
            if (!$gui.CloseMainWindow()) { throw "Cannot close desktop application" }
            if (!$gui.WaitForExit(10000)) { throw "Desktop application did not exit" }
            if ($gui.ExitCode -ne 0) { throw "Desktop application failed" }
        } finally {
            if (!$gui.HasExited) { $gui.Kill() }
        }
    } finally {
        Pop-Location
    }
} finally {
    if ($installed) {
        $process = Start-Process (Join-Path $target "unins000.exe") -ArgumentList @(
            "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"
        ) -PassThru -Wait
        if ($process.ExitCode -ne 0) { throw "Uninstaller failed: $($process.ExitCode)" }
    }
}
if (Test-Path $key) { throw "Uninstall registration was not removed" }
if (Test-Path (Join-Path $target "svstudio.exe")) { throw "Application was not removed" }
$after = [Environment]::GetEnvironmentVariable("Path", "User")
$beforeEntries = @($before -split ";" | Where-Object { $_ }) -join ";"
$afterEntries = @($after -split ";" | Where-Object { $_ }) -join ";"
if ($beforeEntries -ne $afterEntries) { throw "Uninstaller did not restore PATH entries" }
Write-Host "Install, Start Menu launch, demo, PATH registration and uninstall checks passed."
