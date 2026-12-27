# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Update and restart from inside the application. Contacts the owner's own Git remote only when the owner asks for it.

Run as ``python -m sightscript.update <arguments>`` it is the helper of a restart: it waits until the old application
has closed, installs changed packages (Windows locks files that are in use) and starts the application again.
Only the standard library may be imported here.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

NOTICE = "SIGHTSCRIPT_NOTICE"  # tells the restarted application what to report
STAMP = "sightscript-packages.txt"  # what was installed last, kept in the environment
GIT_TIMEOUT_S = 120  # a sign-in window of Git may be open meanwhile
Run = Callable[[Sequence[str], Path, float], tuple[int, str]]


@dataclass(frozen=True)
class UpdateResult:
    code: str  # UPDATED, UP_TO_DATE or a reason why nothing was changed
    detail: str = ""


def windowed() -> bool:
    """Started from the icon on the desktop: a Python without a console."""
    return Path(sys.executable.replace("\\", "/")).stem.lower() == "pythonw"


def checkout() -> Path | None:
    """The folder with the source and its Git data; None for a packaged application."""
    root = Path(__file__).resolve().parents[2]
    return None if getattr(sys, "frozen", False) or not (root / ".git").exists() else root


def _run(command: Sequence[str], cwd: Path, timeout: float) -> tuple[int, str]:
    env = os.environ | {"GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}  # never wait for a password in a hidden console
    done = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))  # fmt: skip
    return done.returncode, (done.stdout + done.stderr).strip()


def find_git() -> str | None:
    known = [Path(os.environ.get(k, "")) / tail for k, tail in (("ProgramFiles", "Git/cmd/git.exe"), ("LOCALAPPDATA", "Programs/Git/cmd/git.exe"))]
    return shutil.which("git") or next((str(p) for p in known if p.is_absolute() and p.is_file()), None)


def download(root: Path | None, git: str | None, run: Run = _run) -> UpdateResult:
    """Fetch and fast-forward. Local changes and local commits are never overwritten."""
    if root is None:
        return UpdateResult("UPDATE_NOT_A_CHECKOUT")
    if git is None:
        return UpdateResult("UPDATE_GIT_MISSING")

    def call(*args: str) -> tuple[int, str]:
        # The application already runs the code in this folder, so its owner (a shared drive) does not matter to Git either.
        return run([git, "-c", f"safe.directory={root.as_posix()}", *args], root, GIT_TIMEOUT_S)

    try:
        status, text = call("fetch", "--quiet")
        if status:
            return UpdateResult("UPDATE_DOWNLOAD_FAILED", _last_line(text))
        status, target = call("rev-parse", "--verify", "@{u}")
        if status:
            return UpdateResult("UPDATE_DOWNLOAD_FAILED", _last_line(target))
        if call("merge-base", "--is-ancestor", target, "HEAD")[0] == 0:
            return UpdateResult("UP_TO_DATE")
        if call("merge-base", "--is-ancestor", "HEAD", target)[0]:
            return UpdateResult("UPDATE_DIVERGED")
        status, text = call("merge", "--ff-only", "--quiet", target)
        if status:
            return UpdateResult("UPDATE_LOCAL_CHANGES", _last_line(text))
        return UpdateResult("UPDATED", target[:7])
    except (OSError, subprocess.TimeoutExpired) as exc:
        return UpdateResult("UPDATE_DOWNLOAD_FAILED", type(exc).__name__)


def _last_line(text: str) -> str:
    return text.splitlines()[-1][:200] if text else ""


def source_state(root: Path | None) -> str:
    """Changes whenever a source file of the application changes. Used to see that the running program is older."""
    if root is None:
        return ""
    digest = hashlib.sha256()
    for folder, subfolders, names in os.walk(root / "src" / "sightscript"):
        subfolders[:] = sorted(set(subfolders) - {"__pycache__"})
        for name in sorted(names):
            if name.endswith((".py", ".json")):
                info = os.stat(os.path.join(folder, name))
                digest.update(f"{folder}|{name}|{info.st_size}|{info.st_mtime_ns}\n".encode())
    return digest.hexdigest()


def install_packages(root: Path, prefix: Path, run: Callable[[Sequence[str]], int]) -> bool:
    """Install what the requirement list names, only if it changed since the last time. False when it failed."""
    system = "windows" if sys.platform == "win32" else "linux"
    listed, project = root / "requirements" / f"{system}-dev-py312.txt", root / "pyproject.toml"
    if not listed.is_file() or not (prefix / "pyvenv.cfg").is_file():
        return True
    wanted = [hashlib.sha256(p.read_bytes()).hexdigest() for p in (listed, project)]
    stamp = prefix / STAMP
    known = stamp.read_text("utf-8").split() if stamp.is_file() else ["", wanted[1]]
    if known == wanted:
        return True
    pip = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check"]
    if known[0] != wanted[0] and run([*pip, "-r", str(listed)]):
        return False
    if known[1:] != wanted[1:] and run([*pip, "--no-deps", "-e", str(root)]):
        return False
    stamp.write_text("\n".join(wanted), "utf-8")
    return True


def _found(env: dict[str, str]) -> dict[str, str]:
    """Let Python find the application in this folder, also when installing it anew has failed."""
    root = checkout()
    if root is not None:
        env["PYTHONPATH"] = os.pathsep.join([str(root / "src"), *(p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p and p != str(root / "src"))])
    return env


def restart(arguments: Sequence[str], notice: str = "") -> subprocess.Popen[bytes]:
    """Start the helper. It goes on when this process ends, because its input is then closed."""
    env = {k: v for k, v in os.environ.items() if k != NOTICE} | ({NOTICE: notice} if notice else {})
    helper = [] if getattr(sys, "frozen", False) else ["-m", "sightscript.update"]
    waits_on, _kept_open = os.pipe()  # the system closes the other end when this process is really gone, not earlier
    try:
        return subprocess.Popen([sys.executable, *helper, *arguments], env=_found(env), stdin=waits_on)
    finally:
        os.close(waits_on)


def main(arguments: Sequence[str]) -> int:
    if sys.stdin is not None:
        sys.stdin.buffer.read()  # returns when the old application has ended
    root = checkout()
    # Without a console there is nothing that pip could write to, and it would stop.
    quiet: dict[str, Any] = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL, "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)} if windowed() else {}
    try:
        ready = root is None or install_packages(root, Path(sys.prefix), lambda c: subprocess.call(c, cwd=root, stdin=subprocess.DEVNULL, **quiet))
    except OSError:
        ready = False
    if not ready:
        os.environ[NOTICE] = "UPDATE_PACKAGES_FAILED"
    return subprocess.call([sys.executable, "-m", "sightscript", *arguments], stdin=subprocess.DEVNULL, env=_found(dict(os.environ)))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
