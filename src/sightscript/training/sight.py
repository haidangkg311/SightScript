# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Why a picture is recognized or not, in a form that can be shown: what was taught, what is seen, and how far apart they are."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from .look import Match
from .program import DEFAULTS

NEAR = 0.10  # so little is missing that it is probably the right thing
APART = 0.15  # so much less alike the next best place must be before asking for less is safe
SLIGHT = 0.05  # more than this is not a matter of the threshold
LEAST = DEFAULTS["match"][1]


@dataclass
class Sight:
    """One mark at one moment."""

    mark: str
    why: str  # ok, again, near, far, moved, nothing, delay, closed, hidden, minimized, dark, front, read, unread; after a press: still, gone
    now: Match | None = None
    best: Match | None = None  # since the box began
    other: Match | None = None  # the most similar other place
    seen: np.ndarray | None = None  # the part of the window that is compared
    image: np.ndarray | None = None  # the whole window, to learn from
    text: str | None = None  # of an area that is read
    less: float = 0.0  # so much less is asked at another window size or after learning
    scaled: bool = False  # the window has another size than any that was taught

    @property
    def top(self) -> Match | None:
        """The closest it came."""
        known = [m for m in (self.now, self.best) if m is not None]
        return max(known, key=lambda m: m.score - m.needed) if known else None

    @property
    def pressed(self) -> bool:
        """It was recognized and pressed; how alike it is now says nothing about the threshold."""
        return self.why in ("still", "gone")

    @property
    def closeness(self) -> float:
        return self.now.score - self.now.needed if self.now else -9.0

    @property
    def lower(self) -> int | None:
        """The threshold in percent with which the closest would have been enough. None when that does not help or is too low."""
        top = self.top
        if self.pressed or top is None or top.ok and self.now is not None and self.now.ok:
            return None
        wanted = math.floor((top.score + self.less) * 100 + 1e-6) - 1
        return wanted if wanted >= LEAST else None

    @property
    def risky(self) -> bool:
        """With less asked, another place would be taken for it as well, or nearly."""
        return self.other is not None and self.top is not None and self.top.score - self.other.score < APART

    @property
    def advice(self) -> str:
        """What probably helps: lower, learn, anywhere, or nothing that can be done with a button."""
        if self.why == "moved":
            return "anywhere"
        top = self.top
        if self.pressed or top is None or self.image is None or top.ok:
            return ""
        if self.lower and not self.risky and top.needed - top.score <= SLIGHT:
            return "lower"
        return "learn" if top.needed - top.score <= NEAR * 2 else ""


def reason(now: Match | None, other: Match | None, steady: bool) -> str:
    """For a picture whose window can be seen."""
    if now is None:
        return "nothing"
    if now.ok:
        return "ok" if steady else "again"
    if other is not None and other.ok:
        return "moved"
    alone = other is not None and now.score >= 0.55 and now.score - other.score >= 0.25  # nothing else comes close to it
    return "near" if now.needed - now.score <= NEAR or alone else "far"


def adjust(program: Any, sight: Sight, what: str) -> None:
    """One of the remedies, for this mark only."""
    if what == "lower" and sight.lower:
        program.marks[sight.mark]["match"] = sight.lower
    elif what == "learn" and sight.image is not None:
        program.learn(sight.mark, sight.image)
    elif what == "anywhere":
        program.marks[sight.mark]["anywhere"] = True
