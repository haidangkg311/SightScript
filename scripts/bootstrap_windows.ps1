# Windows setup inside .\.venv. No administrator rights, no services, no autostart.
# STATUS: written on Linux, NOT RUN completely on Windows yet. Report problems with the full output.
# Finds Python 3.12 by itself. To choose one: bootstrap_windows.ps1 -Python C:\path\to\python.exe
param([string]$Python = "")
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
function Run { & $args[0] @($args | Select-Object -Skip 1); if ($LASTEXITCODE -ne 0) { throw "failed: $args" } }

function Find-Python {
    # The registry entry works at once; PATH and the "py" launcher may need a new window or be missing.
    foreach ($root in "HKCU:\Software", "HKLM:\Software") {
        $key = Get-ItemProperty -Path "$root\Python\PythonCore\3.12\InstallPath" -ErrorAction SilentlyContinue
        if ($key -and $key.ExecutablePath -and (Test-Path $key.ExecutablePath)) { return $key.ExecutablePath }
    }
    foreach ($base in "$env:LOCALAPPDATA\Programs\Python", $env:ProgramFiles) {
        $exe = "$base\Python312\python.exe"
        if (Test-Path $exe) { return $exe }
    }
    throw "Python 3.12 (64-bit) not found. Install it with: winget install -e --id Python.Python.3.12 --scope user"
}

if (-not $Python) { $Python = Find-Python }
Write-Host "Using $Python"
Run $Python -c "import struct, sys; sys.exit(0 if sys.version_info[:2] == (3, 12) and struct.calcsize('P') == 8 else 'Python 3.12 64-bit is required')"
Run $Python -m venv .venv
$venv = ".\.venv\Scripts\python.exe"
Run $venv -m pip install --disable-pip-version-check -r requirements\windows-dev-py312.txt
Run $venv -m pip install --disable-pip-version-check --no-deps -e .
Run $venv -m sightscript --version
& $venv -m sightscript ocr
if ($LASTEXITCODE -ne 0) {
    Write-Warning "Text recognition does not work yet; everything else does. Often the Visual C++ runtime is missing: winget install -e --id Microsoft.VCRedist.2015+.x64"
}
Write-Host "Ready. Start with: .\.venv\Scripts\python.exe -m sightscript"
