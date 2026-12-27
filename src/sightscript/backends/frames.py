# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Where pictures come from."""

from __future__ import annotations

from ..vision.frame import Frame


class CaptureError(RuntimeError):
    """``code`` is a stable reason such as WINDOW_NOT_FOUND."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


ABSENT = ("WINDOW_NOT_FOUND", "WINDOW_NOT_SELECTED")  # there is no such window; another one may be open instead
RECOVERABLE = ("WINDOW_NOT_IN_FRONT", "WINDOW_MINIMIZED", "WINDOW_CHANGED")  # the owner can put it right


class NoFrameSource:
    """On a computer where windows can not be read."""

    desk = api = None

    def __init__(self, reason: str) -> None:
        self.reason = reason

    def keys(self) -> list[str]:
        return []

    def part(self, _key: str) -> None:
        return None

    def hidden(self, _key: str) -> bool:
        return False

    def open(self, _key: str = "") -> str:
        return self.reason

    def capture(self, behind: bool = False) -> Frame:
        raise CaptureError(self.reason)
