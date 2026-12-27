# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""What is visible on one picture: the marks of the owner are searched, areas are read."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import cv2
import numpy as np

from ..vision.frame import to_gray
from ..vision.ocr import OcrEngine
from . import match
from .formula import number

if TYPE_CHECKING:
    from .program import Program

CHANGED = 20  # grey levels from which a pixel counts as different
SURE = 0.8  # confidence below which a text counts as unreadable
Box = tuple[float, float, float, float]
_NUMBER = re.compile(r"(?<![\d.,])\d[\d.,]*(?:\s?[KMB](?![A-Z]))?", re.I)
_PAIR = re.compile(r"(\d[\d.,]*)\s*/\s*(\d[\d.,]*)")


def number_of(text: str) -> float | None:
    """The number in a text: 100K is 100000, "Level 5" is 5, "3/5" is 3. None when there is none or more than one."""
    pair = _PAIR.search(text)
    if pair:
        return number(pair.group(1))
    found = _NUMBER.findall(text)
    return number(found[0]) if len(found) == 1 else None


def differ(one: np.ndarray, other: np.ndarray) -> bool:
    a, b = (cv2.resize(v, (160, 90), interpolation=cv2.INTER_AREA) for v in (one, other))
    return float(cv2.absdiff(a, b).mean()) >= match.MOVED


@dataclass
class Match:
    score: float
    needed: float
    center: tuple[float, float]  # relative to the picture
    box: Box

    @property
    def ok(self) -> bool:
        return self.score >= self.needed

    @property
    def percent(self) -> tuple[int, int]:
        """(reached, needed) for the owner. What was missed by a hair never looks as if it had been reached."""
        reached, needed = max(0, int(self.score * 100 + 0.05)), round(self.needed * 100)
        return (reached if self.ok else min(reached, needed - 1)), needed


@dataclass
class Look:
    """Every mark is examined at most once per picture."""

    program: Program
    image: np.ndarray
    ocr: OcrEngine | None = None
    window: str = ""  # its key, when it is known
    _found: dict[str, Match | None] = field(default_factory=dict)
    _read: dict[str, str | None] = field(default_factory=dict)
    _used: dict[str, match.Patch] = field(default_factory=dict)  # what fitted best, at the size of this picture
    _others: dict[str, Match | None] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.gray = to_gray(self.image)
        self.height, self.width = self.gray.shape

    def elsewhere(self, mark: str) -> bool:
        """The mark belongs to another window."""
        own = self.program.window_of(mark)
        return bool(own and self.window) and own != self.window

    def _taught(self, mark: str) -> dict[str, Any] | None:
        entry = self.program.marks.get(mark)
        if entry is None or self.elsewhere(mark):
            return None
        shape = self.width / self.height
        return min(entry["looks"], key=lambda v: (v["size"] != [self.width, self.height], round(abs(v["size"][0] / v["size"][1] - shape), 2), abs(v["size"][1] - self.height)), default=None)

    def box(self, mark: str) -> Box | None:
        look = self._taught(mark)
        return tuple(look["box"]) if look and "box" in look else None

    def line(self, mark: str) -> Box | None:
        look = self._taught(mark)
        return tuple(look["line"]) if look and "line" in look else None

    def find(self, mark: str) -> Match | None:
        """The best place of a marked picture; ``ok`` when it fits well enough."""
        if mark not in self._found:
            self._found[mark] = self._search(mark)
        return self._found[mark]

    def seen(self, ref: str) -> Match | None:
        """A mark, or a whole screen: everything it is recognized by must be there, so the weakest mark counts."""
        found = [self.find(m) for m in self.program.signs(ref)]
        known = [f for f in found if f is not None]
        return min(known, key=lambda f: f.score - f.needed) if known and len(known) == len(found) else None

    def _search(self, mark: str) -> Match | None:
        look = self._taught(mark)
        if look is None or not look.get("pictures"):
            return None
        views = [to_gray(v) for v in map(self.program.picture, look["pictures"]) if v is not None]
        if not views:
            return None  # the files are gone
        same, (x, y, w, h) = look["size"] == [self.width, self.height], look["box"]
        scale = 1.0 if same else min(self.width / look["size"][0], self.height / look["size"][1])
        needed_here, frame = self.program.needed(mark), self.program.marks[mark].get("round")
        less = 0.0 if same else match.LESS_SCALED
        patches = [(match.Patch(v, match.ellipse(*v.shape) if frame else None), needed_here - less) for v in views]
        alike = [v for v in views if v.shape == views[0].shape]
        if len(alike) > 1:
            merged = match.merged(alike)
            if frame and merged.mask is not None:
                merged.mask *= match.ellipse(*merged.mask.shape)
            if match.steady(merged):
                patches.append((merged, needed_here - (match.LESS_LEARNED if same else less)))
        best: Match | None = None
        for patch, needed in patches:
            fitted = patch.sized(scale) if scale != 1 else patch
            ph, pw = fitted.image.shape
            if min(ph, pw) < 6 or ph > self.height or pw > self.width:
                continue
            around = ((x + w / 2) * self.width, (y + h / 2) * self.height)
            if self.program.marks[mark]["anywhere"]:
                half = fitted.sized(0.5)
                if min(half.image.shape) >= 8:
                    _s, hx, hy = match.best(match.shrunk(self.gray, 0.5), half)
                    around = (2 * hx + pw / 2, 2 * hy + ph / 2)
                    score, center = match.near(self.gray, fitted, around, 0.01)
                else:
                    score, px, py = match.best(self.gray, fitted)
                    center = (px + pw / 2, py + ph / 2)
            else:
                score, center = match.near(self.gray, fitted, around, 0.03 if same else 0.12)
            if best is None or score - needed > best.score - best.needed:
                cx, cy = center[0] / self.width, center[1] / self.height
                best = Match(score, needed, (cx, cy), (cx - pw / 2 / self.width, cy - ph / 2 / self.height, pw / self.width, ph / self.height))
                self._used[mark] = fitted
        return best

    def other(self, mark: str) -> Match | None:
        """The most similar place in the whole window apart from the best one. For the display: it is slow, and a run does not need it."""
        if mark not in self._others:
            found, self._others[mark] = self.find(mark), None
            patch = self._used.get(mark)
            if found is not None and patch is not None:
                gray, (x, y, w, h) = self.gray.copy(), found.box
                x0, y0, x1, y1 = (max(0, round(v)) for v in (x * self.width, y * self.height, (x + w) * self.width, (y + h) * self.height))
                gray[y0:y1, x0:x1] = int(gray[y0:y1, x0:x1].mean()) if gray[y0:y1, x0:x1].size else 0  # so that it is not found again
                ph, pw = patch.image.shape
                half = patch.sized(0.5)
                if min(half.image.shape) >= 8:
                    _s, hx, hy = match.best(match.shrunk(gray, 0.5), half)
                    score, center = match.near(gray, patch, (2 * hx + pw / 2, 2 * hy + ph / 2), 0.01)
                else:
                    score, px, py = match.best(gray, patch)
                    center = (px + pw / 2, py + ph / 2)
                cx, cy = center[0] / self.width, center[1] / self.height
                self._others[mark] = Match(score, found.needed, (cx, cy), (cx - pw / 2 / self.width, cy - ph / 2 / self.height, pw / self.width, ph / self.height))
        return self._others[mark]

    def cut(self, box: Box) -> np.ndarray | None:
        """This part of the picture, for the display."""
        x, y, w, h = box
        part = self.image[max(0, round(y * self.height)) : round((y + h) * self.height), max(0, round(x * self.width)) : round((x + w) * self.width)]
        return part.copy() if part.size else None

    def read(self, mark: str) -> str | None:
        """The text in an area; None when it is unreadable, "" when there is nothing."""
        if mark not in self._read:
            box, text = self.box(mark), None
            if box is not None and self.ocr is not None:
                x, y, w, h = box
                part = self.image[round(y * self.height) : round((y + h) * self.height), round(x * self.width) : round((x + w) * self.width)]
                result = self.ocr.read(part)
                text = "" if not result.text.strip() else result.text.strip() if result.confidence >= SURE else None
            self._read[mark] = text
        return self._read[mark]

    def target(self, mark: str) -> tuple[float, float] | None:
        """Where to press: the point the owner chose on the picture, where it is now; the middle of an area."""
        if self.program.marks.get(mark, {}).get("kind") == "area":
            box = self.box(mark)
            return (box[0] + box[2] / 2, box[1] + box[3] / 2) if box else None
        found = self.find(mark)
        if not found or not found.ok:
            return None
        (x, y, w, h), (px, py) = found.box, self.program.point(mark)
        return x + w * px, y + h * py

    def changed(self, before: Look) -> float:
        """How much of the picture is different from an earlier one, in percent."""
        if self.gray.shape != before.gray.shape or self.window != before.window:
            return 100.0
        size = (320, max(1, round(320 * self.height / self.width)))
        now, then = (cv2.resize(g, size, interpolation=cv2.INTER_AREA) for g in (self.gray, before.gray))
        return float((cv2.absdiff(now, then) > CHANGED).mean() * 100)

    def differs(self, other: Look) -> bool:
        return (self.width, self.height) != (other.width, other.height) or differ(self.gray, other.gray)


@dataclass
class Views:
    """The pictures of one moment, one for each window. Every mark is looked for in the window it belongs to, or in all when it belongs to none."""

    program: Program
    looks: dict[str, Look] = field(default_factory=dict)

    def at(self, ref: str) -> Look | None:
        """The picture on which a mark or a screen has to be looked for."""
        own = self.program.window_of(ref)
        if own:
            return self.looks.get(own)
        looks = list(self.looks.values())
        if len(looks) < 2:
            return looks[0] if looks else None

        def fits(look: Look) -> float:
            found = look.seen(ref)
            return found.score - found.needed if found else -9.0

        return max(looks, key=fits)  # the first of equal ones

    def _ask(self, ref: str, question: Callable[[Look], Any]) -> Any:
        look = self.at(ref)
        return question(look) if look else None

    def find(self, mark: str) -> Match | None:
        return self._ask(mark, lambda look: look.find(mark))  # type: ignore[no-any-return]

    def seen(self, ref: str) -> Match | None:
        return self._ask(ref, lambda look: look.seen(ref))  # type: ignore[no-any-return]

    def read(self, mark: str) -> str | None:
        return self._ask(mark, lambda look: look.read(mark))  # type: ignore[no-any-return]
