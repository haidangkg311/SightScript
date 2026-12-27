# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Finding and reading the windows that the owner chose, and opening their icons.

STATUS: tested on Linux against a pretend desktop only; the owner uses it on Windows.
"""

from __future__ import annotations

import ntpath
import os
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import numpy as np

from ...domain.clock import Clock
from ...vision.frame import Frame, WindowRef
from ..frames import ABSENT, CaptureError
from .behind import Desk, covered
from .win32 import WindowApi, WindowInfo

Grab = Callable[[tuple[int, int, int, int]], np.ndarray]


def mss_grab(rect: tuple[int, int, int, int]) -> np.ndarray:
    import mss  # optional dependency of the windows extra

    left, top, width, height = rect
    with mss.mss() as screen:
        shot = screen.grab({"left": left, "top": top, "width": width, "height": height})
    return np.asarray(shot)[:, :, :3].copy()


def same_exe(a: str, b: str) -> bool:
    return bool(a) and bool(b) and ntpath.normcase(ntpath.normpath(a)) == ntpath.normcase(ntpath.normpath(b))


class WindowSelector:
    """Finds exactly the window the owner selected: configured executable and/or exact title.

    Both may be functions, so that a changed setting counts at once.
    """

    def __init__(self, api: WindowApi, client_path: str | Callable[[], str], title: str | Callable[[], str]) -> None:
        self.api, self._path, self._title = api, client_path, title

    @property
    def client_path(self) -> str:
        return (self._path() if callable(self._path) else self._path).strip()

    @property
    def title(self) -> str:
        return (self._title() if callable(self._title) else self._title).strip()

    def find(self) -> WindowInfo:
        if not self.client_path and not self.title:
            raise CaptureError("WINDOW_NOT_SELECTED")
        path, title = self.client_path, self.title
        hits = [w for w in self.api.windows() if (not title or w.title == title) and (not path or same_exe(w.exe, path))]
        if not hits:
            raise CaptureError("WINDOW_NOT_FOUND")
        if len(hits) > 1:
            raise CaptureError("WINDOW_AMBIGUOUS")
        return hits[0]


class WindowsFrameSource:
    """Captures only the selected window's client area, and only while it is really visible."""

    def __init__(self, selector: WindowSelector, clock: Clock, grab: Grab = mss_grab) -> None:
        self.selector, self.clock, self.grab = selector, clock, grab
        self._count = 0
        self.clicker: Any = None  # used by the runs the owner starts
        self.desk: Desk | None = None  # allows reading while another window is in front
        self.read_behind = False  # whether the last picture was read while something covered the window

    def capture(self, behind: bool = False) -> Frame:
        """``behind``: also while the owner works in another window. An uncovered window is read from the screen as usual."""
        w = self.selector.find()
        if w.minimized:
            raise CaptureError("WINDOW_MINIMIZED")
        desk = self.desk if behind else None
        if not w.focused and desk is None:
            raise CaptureError("WINDOW_NOT_IN_FRONT")  # another window could be covering the pixels
        if w.client_rect[2] < 64 or w.client_rect[3] < 64:
            raise CaptureError("WINDOW_TOO_SMALL")
        when, mono = self.clock.now_utc(), self.clock.monotonic()
        if desk is None or w.focused or not covered(desk.window_at, w.hwnd, w.client_rect, desk.ignore):
            image, self.read_behind = self.grab(w.client_rect), False
        else:
            image, self.read_behind = self.behind_picture(w), True
        after = self.selector.find()
        if (after.hwnd, after.client_rect, after.dpi, after.focused) != (w.hwnd, w.client_rect, w.dpi, w.focused):
            raise CaptureError("WINDOW_CHANGED")
        self._count += 1
        ref = WindowRef(str(w.hwnd), w.title, (image.shape[1], image.shape[0]), w.dpi, w.focused, False)
        return Frame(f"win-{self._count}", image, when, mono, ref, "windows")

    def behind_picture(self, window: WindowInfo | None = None) -> np.ndarray:
        """What the window shows, even where others cover it. Some programs give only black here."""
        w = window or self.selector.find()
        if w.minimized:
            raise CaptureError("WINDOW_MINIMIZED")
        image = self.desk.picture(w.hwnd, (w.client_rect[2], w.client_rect[3])) if self.desk else None
        if image is None or float(image[::4, ::4].std()) < 2:
            raise CaptureError("BEHIND_BLACK")
        return image


class Windows:
    """All windows of the owner's list, each with a source of its own. The list may change at any time."""

    def __init__(self, entries: Callable[[], Sequence[Mapping[str, Any]]], make: Callable[[WindowSelector], WindowsFrameSource], api: WindowApi, desk: Desk | None = None,
                 start: Callable[[str], None] | None = None) -> None:  # fmt: skip
        self.entries, self.make, self.api, self.desk, self.start = entries, make, api, desk, start
        self._parts: dict[str, WindowsFrameSource] = {}

    def _entry(self, key: str) -> Mapping[str, Any]:
        return next((e for e in self.entries() if e["key"] == key), {})

    def keys(self) -> list[str]:
        return [e["key"] for e in self.entries()]

    def part(self, key: str) -> WindowsFrameSource | None:
        if not self._entry(key):
            return None
        if key not in self._parts:
            self._parts[key] = self.make(WindowSelector(self.api, lambda: self._entry(key).get("path", ""), lambda: self._entry(key).get("title", "")))
        return self._parts[key]

    def hidden(self, key: str) -> bool:
        """The owner wants this window to be ignored while another one is open."""
        other = self.part(self._entry(key).get("unless", ""))
        if other is None:
            return False
        try:
            other.selector.find()
        except CaptureError as exc:
            return exc.code not in ABSENT
        return True

    def open(self, key: str = "") -> str:
        """Without ``key``: the first window that has an icon."""
        found = [e for e in self.entries() if (e["key"] == key if key else e["icon"])]
        return IconOpener(lambda: found[0]["icon"] if found else "", self.start).open()


class IconOpener:
    """Opens the icon the owner chose, exactly as a double click does. Windows itself asks when it needs administrator rights."""

    KINDS = (".lnk", ".exe", ".url")

    def __init__(self, path: Callable[[], str], start: Callable[[str], None] | None = None) -> None:
        self._path, self._start = path, start or getattr(os, "startfile", None)

    @property
    def path(self) -> str:
        return self._path().strip()

    def open(self) -> str:
        """An empty text when Windows accepted it, else the reason."""
        if not self.path:
            return "ICON_MISSING"
        if not self.path.lower().endswith(self.KINDS) or not os.path.isfile(self.path):
            return "ICON_INVALID"
        if self._start is None:
            return "NOT_ON_WINDOWS"
        try:
            self._start(self.path)
        except OSError as exc:
            return "ICON_CANCELLED" if getattr(exc, "winerror", None) == 1223 else "LAUNCH_FAILED"  # 1223: the owner said no
        return ""
