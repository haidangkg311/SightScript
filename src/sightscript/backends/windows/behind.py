# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Watching a window while the owner works in another window, and fetching it to the front for one action.

Reading uses the documented ``PrintWindow`` call. Input is never sent to a covered window: the window is brought to the
front where the owner sees it, the picture is checked again, the ordinary visible click follows and the window the
owner was using gets the focus back. When Windows refuses to change the focus this is reported, not circumvented.

STATUS: UNVERIFIED on a real Windows host.
"""

from __future__ import annotations

import sys
from collections.abc import Callable, Collection
from threading import Event
from typing import Any, Protocol

import numpy as np

QUIET_MS = 800  # the owner is not typing or clicking when nothing arrived for this long
Rect = tuple[int, int, int, int]


class Desk(Protocol):
    ignore: set[int]  # windows that may lie on it, such as the bar of the run

    def window_at(self, x: int, y: int) -> int: ...

    def picture(self, hwnd: int, size: tuple[int, int]) -> np.ndarray | None: ...  # also works while it is covered

    def busy(self) -> bool: ...  # the owner is typing or using the mouse right now

    def fetch(self, hwnd: int) -> None: ...  # to the front, as far as Windows allows it

    def give_back(self) -> bool: ...  # the focus, to the window that had it before ``fetch``

    def minimize(self, hwnd: int, on: bool) -> None: ...  # or open it again

    def keep_on_top(self, hwnd: int) -> None: ...  # a window of this application, also above others that lie on top


def covered(window_at: Callable[[int, int], int], hwnd: int, rect: Rect, ignore: Collection[int] = ()) -> bool:
    """Whether another window lies on any of a grid of places all over the window."""
    left, top, width, height = rect
    xs = [left + 2 + (width - 5) * i // 11 for i in range(12)]
    ys = [top + 2 + (height - 5) * i // 8 for i in range(9)]
    return any(window_at(x, y) not in (hwnd, *ignore) for y in ys for x in xs)


class Win32Desk:  # pragma: no cover - needs Windows
    _u: Any
    _g: Any
    _before: int
    ignore: set[int]

    def __init__(self, window_at: Callable[[int, int], int]) -> None:
        if sys.platform != "win32":
            raise OSError("Win32Desk needs Windows")
        import ctypes
        from ctypes import wintypes

        self.window_at, self.ignore = window_at, set[int]()
        self._c, self._t = ctypes, wintypes
        u: Any = ctypes.WinDLL("user32")
        g: Any = ctypes.WinDLL("gdi32")
        handle, integer = ctypes.c_void_p, ctypes.c_int
        for function, result, arguments in (
            (u.GetDC, handle, [handle]), (u.ReleaseDC, integer, [handle, handle]), (u.PrintWindow, wintypes.BOOL, [handle, handle, wintypes.UINT]),
            (u.IsHungAppWindow, wintypes.BOOL, [handle]), (u.IsWindow, wintypes.BOOL, [handle]), (u.GetForegroundWindow, handle, []),
            (u.SetForegroundWindow, wintypes.BOOL, [handle]), (u.ShowWindow, wintypes.BOOL, [handle, integer]), (u.GetWindowLongW, wintypes.LONG, [handle, integer]),
            (u.SetWindowPos, wintypes.BOOL, [handle, handle, integer, integer, integer, integer, wintypes.UINT]),
            (u.GetAsyncKeyState, ctypes.c_short, [integer]), (u.GetLastInputInfo, wintypes.BOOL, [handle]),
            (g.CreateCompatibleDC, handle, [handle]), (g.CreateCompatibleBitmap, handle, [handle, integer, integer]), (g.SelectObject, handle, [handle, handle]),
            (g.DeleteObject, wintypes.BOOL, [handle]), (g.DeleteDC, wintypes.BOOL, [handle]),
            (g.GetDIBits, integer, [handle, handle, wintypes.UINT, wintypes.UINT, handle, handle, wintypes.UINT]),
        ):  # fmt: skip
            function.restype, function.argtypes = result, arguments
        self._u, self._g = u, g
        self._ticks: Any = ctypes.WinDLL("kernel32").GetTickCount
        self._ticks.restype = wintypes.DWORD
        self._before = 0

    def picture(self, hwnd: int, size: tuple[int, int]) -> np.ndarray | None:
        c, t, u, g = self._c, self._t, self._u, self._g
        if u.IsHungAppWindow(hwnd):
            return None  # it would not answer

        class Header(c.Structure):  # type: ignore[name-defined,misc]
            _fields_ = [("size", t.DWORD), ("width", t.LONG), ("height", t.LONG), ("planes", t.WORD), ("bits", t.WORD), ("compression", t.DWORD),
                        ("bytes", t.DWORD), ("x", t.LONG), ("y", t.LONG), ("used", t.DWORD), ("important", t.DWORD), ("colors", t.DWORD * 3)]  # fmt: skip

        width, height = size
        screen = u.GetDC(None)
        memory, bitmap = g.CreateCompatibleDC(screen), g.CreateCompatibleBitmap(screen, width, height)
        try:
            old = g.SelectObject(memory, bitmap)
            drawn = u.PrintWindow(hwnd, memory, 3)  # the client area only, with content drawn by the graphics card
            g.SelectObject(memory, old)
            header = Header(c.sizeof(Header) - 12, width, -height, 1, 32)  # negative: the first row is the top one
            pixels = c.create_string_buffer(width * height * 4)
            rows = g.GetDIBits(screen, bitmap, 0, height, pixels, c.byref(header), 0)
        finally:
            g.DeleteObject(bitmap)
            g.DeleteDC(memory)
            u.ReleaseDC(None, screen)
        return np.frombuffer(pixels, np.uint8).reshape(height, width, 4)[:, :, :3].copy() if drawn and rows == height else None

    def busy(self) -> bool:
        class LastInput(self._c.Structure):  # type: ignore[name-defined,misc]
            _fields_ = [("size", self._t.UINT), ("time", self._t.DWORD)]

        if any(self._u.GetAsyncKeyState(key) & 0x8000 for key in (1, 2, 4)):  # a mouse button is held
            return True
        last = LastInput(self._c.sizeof(LastInput), 0)
        return bool(self._u.GetLastInputInfo(self._c.byref(last))) and (self._ticks() - last.time) % 2**32 < QUIET_MS

    def fetch(self, hwnd: int) -> None:
        u = self._u
        self._before = int(u.GetForegroundWindow() or 0)
        if self._focus(hwnd) or u.GetWindowLongW(hwnd, -20) & 0x8:  # 8: it always lies on top anyway
            return
        # Windows keeps the focus where it is; the window can still be shown above the others until the click reaches it
        for place in (-1, -2):  # on top, and at once back to an ordinary window
            u.SetWindowPos(hwnd, place, 0, 0, 0, 0, 0x1 | 0x2 | 0x10)  # same size, same position, no focus

    def give_back(self) -> bool:
        hwnd, self._before = self._before, 0
        if not hwnd or not self._u.IsWindow(hwnd):
            return True
        self._u.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x1 | 0x2 | 0x10)  # above the window that was shown without taking the focus
        return self._focus(hwnd)

    def minimize(self, hwnd: int, on: bool) -> None:
        self._u.ShowWindow(hwnd, 7 if on else 9)  # minimized without taking the focus; restored to its size

    def keep_on_top(self, hwnd: int) -> None:
        self._u.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x1 | 0x2 | 0x10)  # same size, same position, no focus

    def _focus(self, hwnd: int) -> bool:
        self._u.SetForegroundWindow(hwnd)
        for _ in range(10):
            if int(self._u.GetForegroundWindow() or 0) == hwnd:
                return True
            Event().wait(0.03)
        return False
