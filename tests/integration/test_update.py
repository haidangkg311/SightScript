# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Update and restart, against a real local Git remote. No network and no real package installation."""

import subprocess
import sys
from pathlib import Path

import pytest

from sightscript import update

GIT = update.find_git()
pytestmark = [pytest.mark.vplan("V25"), pytest.mark.skipif(GIT is None, reason="NOT RUN: needs Git")]


def git(folder, *args):
    who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "safe.directory=*", "-c", "init.defaultBranch=main"]
    return subprocess.run([GIT, *who, *args], cwd=folder, check=True, capture_output=True, text=True).stdout.strip()


def commit(folder, name, text):
    (folder / name).write_text(text)
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", name)


@pytest.fixture
def folders(tmp_path):
    """The author's folder, the remote and the owner's clone."""
    author, remote, clone = tmp_path / "author", tmp_path / "remote.git", tmp_path / "clone"
    author.mkdir()
    git(author, "init", "-q")
    commit(author, "app.txt", "one")
    git(tmp_path, "clone", "-q", "--bare", str(author), str(remote))
    git(author, "remote", "add", "origin", str(remote))
    git(tmp_path, "clone", "-q", str(remote), str(clone))
    return author, clone


def publish(author, name="app.txt", text="two"):
    commit(author, name, text)
    git(author, "push", "-q", "origin", "HEAD")


def test_update_downloads_once(folders):
    author, clone = folders
    assert update.download(clone, GIT).code == "UP_TO_DATE"
    publish(author)
    result = update.download(clone, GIT)
    assert result.code == "UPDATED" and git(author, "rev-parse", "HEAD").startswith(result.detail)
    assert (clone / "app.txt").read_text() == "two"
    assert update.download(clone, GIT).code == "UP_TO_DATE"


def test_update_never_overwrites_the_owners_work(folders):
    author, clone = folders
    publish(author)
    (clone / "app.txt").write_text("mine")
    assert update.download(clone, GIT).code == "UPDATE_LOCAL_CHANGES"
    assert (clone / "app.txt").read_text() == "mine"
    commit(clone, "app.txt", "mine")
    assert update.download(clone, GIT).code == "UPDATE_DIVERGED"
    assert (clone / "app.txt").read_text() == "mine"


def test_own_commits_on_top_are_not_an_update(folders):
    _author, clone = folders
    commit(clone, "extra.txt", "x")
    assert update.download(clone, GIT).code == "UP_TO_DATE"


def test_update_reports_what_is_missing(folders, tmp_path):
    _author, clone = folders
    assert update.download(None, GIT).code == "UPDATE_NOT_A_CHECKOUT"
    assert update.download(clone, None).code == "UPDATE_GIT_MISSING"
    git(clone, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
    assert update.download(clone, GIT).code == "UPDATE_DOWNLOAD_FAILED"

    def slow(*_a):
        raise subprocess.TimeoutExpired("git", 1)

    assert update.download(clone, GIT, slow).code == "UPDATE_DOWNLOAD_FAILED"


def test_packages_are_installed_only_when_the_lists_changed(tmp_path):
    root, prefix, calls, status = tmp_path / "app", tmp_path / "venv", [], [0]
    (root / "requirements").mkdir(parents=True)
    prefix.mkdir()
    listed = root / "requirements" / f"{'windows' if sys.platform == 'win32' else 'linux'}-dev-py312.txt"
    listed.write_text("a==1")
    (root / "pyproject.toml").write_text("[project]")

    def install():
        calls.clear()
        return update.install_packages(root, prefix, lambda c: calls.append(c[5:]) or status[0])

    assert install() and calls == []  # not a virtual environment: leave the system alone
    (prefix / "pyvenv.cfg").write_text("")
    assert install() and calls == [["-r", str(listed)]]
    assert install() and calls == []
    listed.write_text("a==2")
    status[0] = 1
    assert not install() and not install() and calls  # tried again until it works
    status[0] = 0
    assert install() and calls and install() and calls == []
    (root / "pyproject.toml").write_text("[project]\n")
    assert install() and calls == [["--no-deps", "-e", str(root)]]


def test_helper_waits_for_the_old_application_and_starts_the_new_one(tmp_path):
    """A stand-in for the package shows when the helper went on and what it started."""
    package = tmp_path / "sightscript"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "update.py").write_text(Path(update.__file__).read_text("utf-8"), "utf-8")
    (package / "__main__.py").write_text("import os, sys\nprint('NEW', sys.argv[1:], os.environ.get('SIGHTSCRIPT_NOTICE'), flush=True)\n")
    old = "import time; from sightscript import update; update.restart(['--data-dir', 'x y'], 'UPDATED'); time.sleep(1); print('OLD ends', flush=True)"
    done = subprocess.run([sys.executable, "-c", old], cwd=tmp_path, env={**update.os.environ, "PYTHONPATH": str(tmp_path)}, capture_output=True, text=True, timeout=60)
    assert done.stdout.splitlines() == ["OLD ends", "NEW ['--data-dir', 'x y'] UPDATED"], done.stderr
