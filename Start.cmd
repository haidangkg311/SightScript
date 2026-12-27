@echo off
rem Double click to open the application. Windows asks for administrator rights; answer Yes.
rem It also puts the icon "SightScript" into this folder. Both do the same.
setlocal
set "SS_PYTHON=%~dp0.venv\Scripts\pythonw.exe"
if not exist "%SS_PYTHON%" goto setup
"%~dp0.venv\Scripts\python.exe" -c "import sightscript" >nul 2>nul
if not errorlevel 1 goto start
:setup
echo Setting up. This takes some minutes and needs the internet.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\bootstrap_windows.ps1"
"%~dp0.venv\Scripts\python.exe" -c "import sightscript" >nul 2>nul
if errorlevel 1 goto failed
:start
set "SS_DATA=%SIGHTSCRIPT_HOME%"
if not defined SS_DATA set "SS_DATA=%LOCALAPPDATA%\sightscript"
powershell -NoProfile -Command "try { Start-Process -Verb RunAs -FilePath $env:SS_PYTHON -ArgumentList ('-m sightscript --icon --data-dir ' + [char]34 + $env:SS_DATA + [char]34) -ErrorAction Stop } catch { Write-Host $_; exit 1 }"
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo The application was not started. / Chua mo duoc app.
pause
exit /b 1
