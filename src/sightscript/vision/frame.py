# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Frames, window identity and image helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

Roi = tuple[float, float, float, float]  # x, y, w, h in 0..1 of the client area
MAX_PIXELS = 40_000_000


@dataclass(frozen=True)
class WindowRef:
    window_id: str
    title: str = ""
    size: tuple[int, int] = (1280, 720)
    dpi: int = 96
    focused: bool = True
    minimized: bool = False


@dataclass(frozen=True)
class Frame:
    frame_id: str
    image: np.ndarray = field(repr=False, compare=False)
    captured_at: datetime
    captured_mono: float
    window: WindowRef
    source: str  # "windows"; tests use other names


def valid_roi(roi: Roi) -> bool:
    x, y, w, h = roi
    return 0 <= x < 1 and 0 <= y < 1 and w > 0 and h > 0 and x + w <= 1.0001 and y + h <= 1.0001


def to_gray(image: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image


def decode_image(data: bytes) -> np.ndarray:
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if data else None
    if image is None:
        raise ValueError("IMAGE_UNREADABLE")
    if image.shape[0] * image.shape[1] > MAX_PIXELS:
        raise ValueError("IMAGE_TOO_LARGE")
    return image


def encode_png(image: np.ndarray) -> bytes:
    ok, data = cv2.imencode(".png", image, [cv2.IMWRITE_PNG_COMPRESSION, 3])
    if not ok:
        raise ValueError("IMAGE_ENCODE_FAILED")
    return data.tobytes()


def load_image(path: Path) -> np.ndarray:
    return decode_image(path.read_bytes())
