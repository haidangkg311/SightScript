# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Thin ctypes wrapper. Importable everywhere; usable only on Windows.

Contains discovery, geometry and a polite WM_CLOSE. There is deliberately no function that sends mouse or
keyboard input, reads process memory, injects code or terminates a process.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class WindowInfo:
    hwnd: int
    title: str
    pid: int
    exe: str
    client_rect: tuple[int, int, int, int]  # left, top, width, height in physical screen pixels
    dpi: int
    minimized: bool
    focused: bool


class WindowApi(Protocol):
    def windows(self) -> list[WindowInfo]: ...



class Win32Api:
    _c: Any
    _u: Any
    _k: Any

    def __init__(self) -> None:
        if sys.platform != "win32":
            raise OSError("Win32Api needs Windows")
        import ctypes

        self._c = ctypes
        self._u = self._c.windll.user32
        self._k = self._c.windll.kernel32
        try:  # physical pixels, so capture and client rectangles agree at any scaling
            self._u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except AttributeError:
            pass

    def windows(self) -> list[WindowInfo]:
        import ctypes

        c, u = self._c, self._u
        found: list[WindowInfo] = []
        front = u.GetForegroundWindow()

        class Rect(ctypes.Structure):
            _fields_ = [(n, c.c_long) for n in ("left", "top", "right", "bottom")]

        class Point(ctypes.Structure):
            _fields_ = [("x", c.c_long), ("y", c.c_long)]

        def visit(hwnd: int, _param: int) -> bool:
            if not u.IsWindowVisible(hwnd):
                return True
            length = u.GetWindowTextLengthW(hwnd)
            if not length:
                return True
            title = c.create_unicode_buffer(length + 1)
            u.GetWindowTextW(hwnd, title, length + 1)
            pid = c.c_ulong()
            u.GetWindowThreadProcessId(hwnd, c.byref(pid))
            rect, origin = Rect(), Point(0, 0)
            u.GetClientRect(hwnd, c.byref(rect))
            u.ClientToScreen(hwnd, c.byref(origin))
            found.append(WindowInfo(
                int(hwnd), title.value, int(pid.value), self._exe(pid.value), (origin.x, origin.y, rect.right, rect.bottom),
                int(u.GetDpiForWindow(hwnd)), bool(u.IsIconic(hwnd)), hwnd == front,
            ))  # fmt: skip
            return True

        proto = c.WINFUNCTYPE(c.c_bool, c.c_void_p, c.c_void_p)
        u.EnumWindows(proto(visit), 0)
        return found

    def _exe(self, pid: int) -> str:
        """Image path through the documented limited-information query (no memory access)."""
        c, k = self._c, self._k
        k.OpenProcess.restype = c.c_void_p
        handle = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            size = c.c_ulong(1024)
            buffer = c.create_unicode_buffer(1024)
            ok = k.QueryFullProcessImageNameW(c.c_void_p(handle), 0, buffer, c.byref(size))
            return buffer.value if ok else ""
        finally:
            k.CloseHandle(c.c_void_p(handle))
