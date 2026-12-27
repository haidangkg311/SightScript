# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""One visible left click or drag for the owner's tests and runs. The only place in the project that sends input.

It uses the documented ``SendInput`` call with fixed, plain movements. Nothing is hidden or randomized, and
nothing is tried when Windows or the client refuses it.
"""

from __future__ import annotations

import sys
from threading import Event
from typing import Any, Protocol

from ..frames import CaptureError
from .behind import Desk, covered
from .client import WindowSelector

HOLD_S = 0.06  # programs that look at the mouse once per picture miss a shorter press
SETTLE_S = 0.25  # a window that was covered draws itself again
DRAG_STEPS, DRAG_STEP_S = 15, 0.03  # a straight line at constant speed


MOVE = 0x0001 | 0x8000 | 0x4000  # move, absolute, all screens


class Mouse(Protocol):
    def window_at(self, x: int, y: int) -> int: ...

    def where(self) -> tuple[int, int]: ...

    def move(self, x: int, y: int) -> bool: ...  # False when the pointer did not get there

    def click(self, x: int, y: int, hold: float) -> bool: ...  # ``hold``: seconds until the button is released

    def drag(self, x0: int, y0: int, x1: int, y1: int, hold: float) -> bool: ...


class WindowClicker:
    """Clicks inside the selected window only, after checking that the point really belongs to it."""

    def __init__(self, selector: WindowSelector, mouse: Mouse) -> None:
        self.selector, self.mouse = selector, mouse
        self.desk: Desk | None = None
        self._fetched = False
        self._pointer = (0, 0)

    def busy(self) -> bool:
        return self.desk is not None and self.desk.busy()

    def fetch(self, hwnd: str) -> str:
        """Bring the window to the front for one action. The caller must look at it again and always call ``give_back``."""
        if self.desk is None:
            return "WINDOW_NOT_IN_FRONT"
        self._pointer = self.mouse.where()
        self.desk.fetch(int(hwnd))
        self._fetched = True
        Event().wait(SETTLE_S)
        try:
            w = self.selector.find()
        except CaptureError as exc:
            return exc.code
        hidden = str(w.hwnd) != hwnd or w.minimized or covered(self.desk.window_at, w.hwnd, w.client_rect, self.desk.ignore)
        return "WINDOW_NOT_FETCHED" if hidden else ""

    def give_back(self) -> bool:
        self._fetched = False
        Event().wait(HOLD_S)  # the program reads the release of the button first
        self.mouse.move(*self._pointer)  # back to where the owner had it
        return self.desk is None or self.desk.give_back()

    def click(self, hwnd: str, size: tuple[int, int], point: tuple[float, float], hold: float = HOLD_S) -> str:
        """``point`` is relative (0-1) to the picture that was recognized. Returns a reason when it did not work."""
        spots = self._spots(hwnd, size, point)
        return spots if isinstance(spots, str) else "" if self.mouse.click(*spots[0], hold) else "CLICK_BLOCKED"

    def drag(self, hwnd: str, size: tuple[int, int], start: tuple[float, float], end: tuple[float, float], hold: float = HOLD_S) -> str:
        spots = self._spots(hwnd, size, start, end)
        return spots if isinstance(spots, str) else "" if self.mouse.drag(*spots[0], *spots[1], hold) else "CLICK_BLOCKED"

    def _spots(self, hwnd: str, size: tuple[int, int], *points: tuple[float, float]) -> str | list[tuple[int, int]]:
        """Screen positions, with the pointer already at the first one; otherwise the reason why nothing may be pressed."""
        try:
            w = self.selector.find()
        except CaptureError as exc:
            return exc.code
        left, top, width, height = w.client_rect
        if str(w.hwnd) != hwnd or (width, height) != size:
            return "WINDOW_CHANGED"
        if w.minimized or not (w.focused or self._fetched):
            return "WINDOW_NOT_IN_FRONT"
        if not all(0 <= v < 1 for p in points for v in p):
            return "CLICK_OUTSIDE_WINDOW"
        spots = [(left + int(x * width), top + int(y * height)) for x, y in points]
        if any(self.mouse.window_at(x, y) != w.hwnd for x, y in spots):
            return "CLICK_COVERED"
        return spots if self.mouse.move(*spots[0]) else "CLICK_NOT_DELIVERED"


class Win32Mouse:  # pragma: no cover - needs Windows
    _user: Any
    _input: Any
    _mouse: Any
    _point: Any
    _size: int

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OSError("Win32Mouse needs Windows")
        import ctypes
        from ctypes import wintypes

        class MouseInput(ctypes.Structure):
            _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("data", wintypes.DWORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]  # fmt: skip

        class Input(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("mouse", MouseInput)]  # MouseInput is the largest member of the union

        user: Any = ctypes.WinDLL("user32", use_last_error=True)
        user.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        user.WindowFromPoint.argtypes, user.WindowFromPoint.restype = [wintypes.POINT], ctypes.c_void_p
        user.GetAncestor.argtypes, user.GetAncestor.restype = [ctypes.c_void_p, wintypes.UINT], ctypes.c_void_p
        user.SendInput.argtypes, user.SendInput.restype = [wintypes.UINT, ctypes.POINTER(Input), ctypes.c_int], wintypes.UINT
        self._user, self._input, self._mouse, self._point, self._size = user, Input, MouseInput, wintypes.POINT, ctypes.sizeof(Input)

    def window_at(self, x: int, y: int) -> int:
        found = self._user.WindowFromPoint(self._point(x, y))
        return int(self._user.GetAncestor(found, 2) or 0) if found else 0  # 2 = top-level window

    def where(self) -> tuple[int, int]:
        at = self._point()
        self._user.GetCursorPos(at)
        return int(at.x), int(at.y)

    def move(self, x: int, y: int) -> bool:
        """Windows reports no error when a program with higher rights refuses input, but the pointer then stays where it was."""
        self._send((*self._scaled(x, y), MOVE))
        Event().wait(HOLD_S)
        at = self._point()
        return bool(self._user.GetCursorPos(at)) and abs(at.x - x) <= 3 and abs(at.y - y) <= 3

    def click(self, x: int, y: int, hold: float) -> bool:
        spot = self._scaled(x, y)
        pressed = self._send((*spot, MOVE | 0x0002))
        Event().wait(hold)
        return self._send((*spot, MOVE | 0x0004)) and pressed

    def drag(self, x0: int, y0: int, x1: int, y1: int, hold: float) -> bool:
        ok = self._send((*self._scaled(x0, y0), MOVE | 0x0002))
        for i in range(1, DRAG_STEPS + 1):
            Event().wait(DRAG_STEP_S)
            ok &= self._send((*self._scaled(x0 + (x1 - x0) * i // DRAG_STEPS, y0 + (y1 - y0) * i // DRAG_STEPS), MOVE))
        Event().wait(hold)  # a map that is let go while it moves would slide on
        return self._send((*self._scaled(x1, y1), MOVE | 0x0004)) and ok  # the button is released in every case

    def _scaled(self, x: int, y: int) -> tuple[int, int]:
        left, top, width, height = (self._user.GetSystemMetrics(n) for n in (76, 77, 78, 79))  # all screens together
        return round((x - left) * 65535 / max(1, width - 1)), round((y - top) * 65535 / max(1, height - 1))

    def _send(self, *events: tuple[int, int, int]) -> bool:
        items = (self._input * len(events))(*(self._input(0, self._mouse(x, y, 0, flags, 0, 0)) for x, y, flags in events))
        return int(self._user.SendInput(len(events), items, self._size)) == len(events)
