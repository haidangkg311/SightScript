# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Builds what the application needs from the user's data directory."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Any

from .backends.frames import NoFrameSource
from .domain.clock import SystemClock
from .paths import DataPaths
from .persistence.store import Store
from .persistence.windows import WindowList


@dataclass
class Runtime:
    paths: DataPaths
    store: Store
    source: Any  # the windows that the owner chose

    def close(self) -> None:
        self.store.close()


def open_runtime(paths: DataPaths) -> Runtime:
    paths.ensure()
    store = Store(paths.database, SystemClock())
    return Runtime(paths, store, _windows(store) if sys.platform == "win32" else NoFrameSource("NOT_ON_WINDOWS"))


def _windows(store: Store) -> Any:  # pragma: no cover - needs Windows
    from .backends.windows.behind import Win32Desk
    from .backends.windows.click import Win32Mouse
    from .backends.windows.client import mss_grab
    from .backends.windows.win32 import Win32Api

    mouse = Win32Mouse()
    return windows_of(WindowList(store).all, store.clock, Win32Api(), mouse, Win32Desk(mouse.window_at), mss_grab)


def windows_of(entries: Any, clock: Any, api: Any, mouse: Any, desk: Any, grab: Any, start: Any = None) -> Any:
    """The chosen windows, read and pressed with these means. The tests give pretend ones."""
    from .backends.windows.click import WindowClicker
    from .backends.windows.client import Windows, WindowSelector, WindowsFrameSource

    def make(selector: WindowSelector) -> WindowsFrameSource:
        part = WindowsFrameSource(selector, clock, grab)
        part.clicker = WindowClicker(selector, mouse)
        part.desk = part.clicker.desk = desk
        return part

    return Windows(entries, make, api, desk, start)
