# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Finding a small picture in a large one."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import cv2
import numpy as np

# How alike it must be is set by the owner (92 % at first). A picture in another window size or one put together from several is
# never quite the same, so less is asked of it: measured with several pictures right 0.90-1.00, other buttons up to 0.82.
LESS_SCALED, LESS_LEARNED = 0.06, 0.04
STEADY, VIEWS_KEPT = 12, 6  # grey levels a steady pixel may change; pictures kept per thing
LIKE = 0.4  # below this it is another screen, not another view of the same one
MOVED = 1.5  # mean change of the picture (grey levels) after something happened
Point = tuple[float, float]


@dataclass
class Patch:
    """What a point looks like. With several pictures only the pixels that stay the same count: not the city behind a button."""

    image: np.ndarray
    mask: np.ndarray | None = None

    def sized(self, scale: float) -> Patch:
        return Patch(shrunk(self.image, scale), None if self.mask is None else (shrunk(self.mask, scale) > 0.5).astype(np.float32))


def ellipse(height: int, width: int) -> np.ndarray:
    """The round part of a frame. A little smaller than the frame, so that the edge of a button does not count."""
    out = np.zeros((height, width), np.float32)
    center, axes = ((width - 1) / 2, (height - 1) / 2), (width * 0.48, height * 0.48)
    y, x = np.ogrid[:height, :width]
    out[((x - center[0]) / axes[0]) ** 2 + ((y - center[1]) / axes[1]) ** 2 <= 1] = 1
    return out


def merged(views: Sequence[np.ndarray]) -> Patch:
    if len(views) == 1:
        return Patch(views[0])
    stack = np.stack(views).astype(np.float32)
    return Patch(stack.mean(0), (stack.max(0) - stack.min(0) <= STEADY).astype(np.float32))


def steady(patch: Patch) -> bool:
    """Whether enough is left to recognize something by."""
    if patch.mask is None:
        return True
    kept = patch.mask > 0
    return float(kept.mean()) >= 0.15 and int(kept.sum()) >= 60 and float(patch.image[kept].std()) >= 6


def best(area: np.ndarray, wanted: Patch) -> tuple[float, int, int]:
    patch, mask = wanted.image, wanted.mask
    if patch.shape[0] > area.shape[0] or patch.shape[1] > area.shape[1]:
        return 0.0, 0, 0
    if mask is not None:
        return best_masked(area.astype(np.float32), patch.astype(np.float32), mask)
    _, score, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(area, patch, cv2.TM_CCOEFF_NORMED))
    seen = area[y : y + patch.shape[0], x : x + patch.shape[1]]
    ratio = (float(seen.mean()) + 1) / (float(patch.mean()) + 1)  # correlation ignores a dimmed background
    return (float(score) if np.isfinite(score) and 0.6 <= ratio <= 1.6 else 0.0), x, y


def best_masked(area: np.ndarray, patch: np.ndarray, mask: np.ndarray) -> tuple[float, int, int]:
    """The same correlation as above, over the pixels of the mask only."""
    n = float(mask.sum())
    if n < 1:
        return 0.0, 0, 0
    wanted = (patch - float((patch * mask).sum()) / n) * mask
    total = cv2.matchTemplate(area, mask, cv2.TM_CCORR)
    spread = np.maximum(cv2.matchTemplate(area * area, mask, cv2.TM_CCORR) - total * total / n, n)  # flat places are no match
    scores = cv2.matchTemplate(area, wanted, cv2.TM_CCORR) / np.sqrt(spread * max(float((wanted * wanted).sum()), 1.0))
    _, score, _, (x, y) = cv2.minMaxLoc(scores)
    ratio = (float(total[y, x]) / n + 1) / (float((patch * mask).sum()) / n + 1)
    return (float(score) if np.isfinite(score) and 0.6 <= ratio <= 1.6 else 0.0), x, y


def near(gray: np.ndarray, wanted: Patch, center: Point, reach: float) -> tuple[float, Point]:
    """Best place of ``patch`` around ``center``; ``reach`` is a part of the picture size."""
    height, width = gray.shape
    patch = wanted.image
    rx, ry = patch.shape[1] / 2 + reach * width, patch.shape[0] / 2 + reach * height
    x0, y0 = max(0, int(center[0] - rx)), max(0, int(center[1] - ry))
    score, x, y = best(gray[y0 : max(y0, int(center[1] + ry) + 1), x0 : max(x0, int(center[0] + rx) + 1)], wanted)
    return score, (x0 + x + patch.shape[1] / 2, y0 + y + patch.shape[0] / 2)


def shrunk(image: np.ndarray, scale: float) -> np.ndarray:
    if abs(scale - 1) < 1e-3:
        return image
    size = max(1, round(image.shape[1] * scale)), max(1, round(image.shape[0] * scale))
    return cv2.resize(image, size, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
