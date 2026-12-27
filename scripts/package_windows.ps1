# Builds dist\SightScript\SightScript.exe on Windows. Run bootstrap_windows.ps1 first.
# STATUS: written on Linux, NOT RUN on Windows yet. The result is unsigned.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
$py = ".\.venv\Scripts\python.exe"
& $py -m PyInstaller --noconfirm packaging\sightscript.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
& ".\dist\SightScript\SightScript.exe" ocr
if ($LASTEXITCODE -ne 0) { throw "the packaged application failed its smoke test" }
Get-FileHash ".\dist\SightScript\SightScript.exe" -Algorithm SHA256
