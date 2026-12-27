# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Platform-specific data locations. ``SIGHTSCRIPT_HOME`` overrides everything."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

APP_DIR = "sightscript"


@dataclass(frozen=True)
class DataPaths:
    root: Path

    @classmethod
    def default(cls) -> DataPaths:
        override = os.environ.get("SIGHTSCRIPT_HOME")
        if override:
            return cls(Path(override))
        if sys.platform == "win32":
            base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        else:
            base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
        return cls(base / APP_DIR)

    @property
    def data(self) -> Path:
        return self.root / "data"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    @property
    def program(self) -> Path:
        """What the owner built: pictures, functions, main and tables."""
        return self.root / "profiles" / "program"

    @property
    def preferences(self) -> Path:
        return self.root / "preferences.json"

    @property
    def database(self) -> Path:
        return self.data / "live.db"

    def ensure(self) -> None:
        for path in (self.data, self.logs, self.program):
            path.mkdir(parents=True, exist_ok=True)


def atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class Preferences:
    """Language, colours and last mode; shared by all modes, contains nothing else."""

    DEFAULTS = {"language": "en", "theme": "dark"}
    ALLOWED = {"language": ("en", "vi"), "theme": ("dark", "light")}

    def __init__(self, path: Path) -> None:
        self._path = path
        self._values = dict(self.DEFAULTS)
        try:
            stored = json.loads(path.read_text("utf-8"))
        except (OSError, ValueError):
            stored = {}
        if isinstance(stored, dict):
            self._values.update({k: v for k, v in stored.items() if v in self.ALLOWED.get(k, ())})

    def get(self, key: str) -> str:
        return self._values[key]

    def set(self, key: str, value: Any) -> None:
        if value not in self.ALLOWED[key]:
            raise ValueError(f"invalid preference {key}={value!r}")
        self._values[key] = value
        atomic_write(self._path, json.dumps(self._values, indent=2).encode())
