# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Original 5x7 block font. The pretend game draws it and the reader of the tests reads it from pixels."""

from __future__ import annotations

import unicodedata

import cv2
import numpy as np

from sightscript.vision.ocr import OcrResult

UNREADABLE = "\ufffd"
ROWS, COLS, ADVANCE = 7, 5, 6

_HEX = {
    "A": "0E11111F111111", "B": "1E11111E11111E", "C": "0E11101010110E", "D": "1E11111111111E", "E": "1F10101E10101F",
    "F": "1F10101E101010", "G": "0E11101711110F", "H": "1111111F111111", "I": "0E04040404040E", "J": "0702020202120C",
    "K": "11121418141211", "L": "1010101010101F", "M": "111B1515111111", "N": "11191513111111", "O": "0E11111111110E",
    "P": "1E11111E101010", "Q": "0E11111115120D", "R": "1E11111E141211", "S": "0F10100E01011E", "T": "1F040404040404",
    "U": "1111111111110E", "V": "11111111110A04", "W": "11111115151B11", "X": "11110A040A1111", "Y": "11110A04040404",
    "Z": "1F01020408101F", "0": "0E11131519110E", "1": "040C040404040E", "2": "0E11010204081F", "3": "1F02040201110E",
    "4": "02060A121F0202", "5": "1F101E0101110E", "6": "0608101E11110E", "7": "1F010204080808", "8": "0E11110E11110E",
    "9": "0E11110F01020C", ".": "00000000000C0C", ",": "000000000C0408", ":": "000C0C000C0C00", "-": "0000001F000000",
    "/": "01010204081010", "%": "18190204081303", "+": "0004041F040400", "(": "02040808080402", ")": "08040202020408",
    "?": "0E110102040004", "!": "04040404040004",
}  # fmt: skip


def _bitmap(code: str) -> np.ndarray:
    rows = [int(code[i : i + 2], 16) for i in range(0, 14, 2)]
    return np.array([[(r >> (COLS - 1 - c)) & 1 for c in range(COLS)] for r in rows], dtype=np.uint8)


GLYPHS: dict[str, np.ndarray] = {ch: _bitmap(code) for ch, code in _HEX.items()}


def fold(text: str) -> str:
    """Upper-case ASCII form used by mock screens (Vietnamese diacritics removed)."""
    text = text.replace("đ", "d").replace("Đ", "D")
    stripped = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))
    return stripped.upper()


def render_mask(text: str, scale: int) -> np.ndarray:
    """1-channel 0/1 mask of ``text`` at ``scale`` pixels per font cell."""
    text = fold(text)
    mask = np.zeros((ROWS, max(1, len(text) * ADVANCE - 1)), dtype=np.uint8)
    for i, ch in enumerate(text):
        if ch == " ":
            continue
        mask[:, i * ADVANCE : i * ADVANCE + COLS] = GLYPHS.get(ch, GLYPHS["?"])
    return np.kron(mask, np.ones((scale, scale), dtype=np.uint8))


class GlyphOcr:
    """Segment light text on a dark panel by columns and compare cells with a glyph atlas."""

    name = "glyph-5x7/1"

    def __init__(self, min_contrast: int = 45, min_score: float = 0.80, min_margin: float = 0.035) -> None:
        self.min_contrast, self.min_score, self.min_margin = min_contrast, min_score, min_margin
        atlas: dict[int, list[tuple[str, np.ndarray]]] = {}
        for ch, bitmap in GLYPHS.items():
            cols = np.flatnonzero(bitmap.any(axis=0))
            trimmed = bitmap[:, cols[0] : cols[-1] + 1].astype(np.float32)
            atlas.setdefault(trimmed.shape[1], []).append((ch, trimmed))
        self._atlas = {w: ([ch for ch, _ in items], np.stack([g for _, g in items])) for w, items in atlas.items()}

    def read(self, image: np.ndarray) -> OcrResult:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
        if gray.size == 0:
            return OcrResult("", 0.0)
        low, high = np.percentile(gray, 5), float(gray.max())
        if high - low < self.min_contrast:
            return OcrResult("", 0.0)
        ink = (gray > (low + high) / 2).astype(np.uint8)
        rows = np.flatnonzero(ink.any(axis=1))
        top, bottom = int(rows[0]), int(rows[-1]) + 1
        cell = (bottom - top) / ROWS
        if cell < 1.5:
            return OcrResult(UNREADABLE, 0.0)
        columns = ink[top:bottom].any(axis=0)
        edges = np.flatnonzero(np.diff(np.concatenate(([0], columns.astype(np.int8), [0]))))
        spans = list(zip(edges[::2], edges[1::2], strict=True))
        line = gray[top:bottom].astype(np.float32)
        line = np.clip((line - low) / (high - low), 0, 1)
        text, worst, previous_end = "", 1.0, None
        for start, end in spans:
            if previous_end is not None and (start - previous_end) / cell > 5.5:
                text += " "
            previous_end = end
            ch, score = self._match(line[:, start:end], cell)
            text += ch
            worst = min(worst, score)
        return OcrResult(text, round(worst, 4))

    def _match(self, patch: np.ndarray, cell: float) -> tuple[str, float]:
        width = round(patch.shape[1] / cell)
        if not 1 <= width <= COLS:
            return UNREADABLE, 0.0
        grid = cv2.resize(patch, (width, ROWS), interpolation=cv2.INTER_AREA)
        if width not in self._atlas:
            return UNREADABLE, 0.0
        names, glyphs = self._atlas[width]
        scores = 1.0 - np.abs(glyphs - grid).mean(axis=(1, 2))
        best = int(scores.argmax())
        top = float(scores[best])
        runner_up = float(np.partition(scores, -2)[-2]) if len(names) > 1 else 0.0
        if top < self.min_score or top - runner_up < self.min_margin:
            return UNREADABLE, top
        return names[best], top


