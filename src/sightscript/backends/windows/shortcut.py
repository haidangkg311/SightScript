# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The icon on the desktop or in the folder of the application. With administrator rights Windows itself asks at every start; nothing here goes around that question."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

NAME = "SightScript.lnk"
IDENTITY = "SightScript.Desktop"
# Every value comes in through the environment, so no path is ever read as a command. Byte 0x15, bit 0x20 of a shortcut is
# "Run as administrator" in its properties. It is finished in the data folder first: its place never gets half of one.
SCRIPT = """
$ErrorActionPreference = 'Stop'
$made = Join-Path $env:fm_folder $env:fm_name
$link = (New-Object -ComObject WScript.Shell).CreateShortcut($made)
$link.TargetPath = $env:fm_target
$link.Arguments = $env:fm_arguments
$link.WorkingDirectory = $env:fm_start
$link.IconLocation = $env:fm_icon + ',0'
$link.Save()
$bytes = [IO.File]::ReadAllBytes($made)
if ($env:fm_admin -eq '1') { $bytes[0x15] = $bytes[0x15] -bor 0x20 }
[IO.File]::WriteAllBytes($made, $bytes)
$to = $env:fm_to
if (-not $to) { $to = [Environment]::GetFolderPath('Desktop') }
Move-Item -LiteralPath $made -Destination (Join-Path $to $env:fm_name) -Force
"""
Run = Callable[[Sequence[str], Mapping[str, str]], int]


def _run(command: Sequence[str], values: Mapping[str, str]) -> int:
    done = subprocess.run(command, env=os.environ | values, stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # fmt: skip
    if done.returncode:
        print(done.stderr.decode(errors="replace")[:2000], file=sys.stderr)
    return done.returncode


def create(data: Path, icon: bytes, admin: bool, python: Path | None = None, run: Run | None = None, to: Path | None = None) -> str:
    """Put the icon on the desktop (or into the folder ``to``), in place of an older one. An empty text when it worked, else the reason."""
    if run is None and sys.platform != "win32":
        return "NOT_ON_WINDOWS"
    python, data = python or Path(sys.executable), data.absolute()
    packaged = bool(getattr(sys, "frozen", False))
    target = python if packaged else python.with_name("pythonw.exe")  # the same Python without the black window
    if not target.is_file():
        return "SHORTCUT_FAILED"
    # The data folder is written down: another administrator account would otherwise begin with an empty one of its own.
    arguments = [*([] if packaged else ["-m", "sightscript"]), "--data-dir", str(data)]
    system = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    try:
        data.mkdir(parents=True, exist_ok=True)
        (data / "app.ico").write_bytes(icon)
        failed = (run or _run)([str(system / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"), "-NoProfile", "-NonInteractive", "-Command", SCRIPT], {
            "fm_folder": str(data), "fm_name": NAME, "fm_target": str(target), "fm_arguments": subprocess.list2cmdline(arguments),
            "fm_start": str(target.parent), "fm_icon": str(data / "app.ico"), "fm_admin": "1" if admin else "0", "fm_to": str(to or ""),
        })  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return "SHORTCUT_FAILED"
    return "SHORTCUT_FAILED" if failed else ""


def is_admin() -> bool | None:
    """Whether this application has administrator rights now. None where there is no such thing."""
    if sys.platform != "win32":
        return None
    import ctypes

    return bool(ctypes.windll.shell32.IsUserAnAdmin())


def identify() -> None:
    """Without this the taskbar shows the icon of Python."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(IDENTITY)


def alert(text: str) -> None:
    """For a start that fails before there is a window."""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text[:1500], "SightScript", 0x10)
