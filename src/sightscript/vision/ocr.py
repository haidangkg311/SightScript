# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Reading text from a picture, on this computer and without a network."""

from __future__ import annotations

from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Protocol

import cv2
import numpy as np

from ..domain.errors import DomainError


@dataclass(frozen=True)
class OcrResult:
    text: str
    confidence: float  # engine score, not a probability


class OcrUnavailable(DomainError):
    def __init__(self, detail: str = "") -> None:
        super().__init__("OCR_UNAVAILABLE", detail)


class OcrEngine(Protocol):
    name: str

    def read(self, image: np.ndarray) -> OcrResult: ...


class RapidOcrAdapter:
    """Real text recognition (extra ``ocr``): RapidOCR with the PP-OCRv6 model that its package contains.

    Runs on the CPU and offline. Only the recognition step is used, because the owner has already marked where
    the text is. Reads one line of English text and numbers; the model has no accented Vietnamese letters.
    """

    name = "rapidocr-ppocrv6/1"

    def __init__(self, engine: Any = None) -> None:
        self._engine = engine if engine is not None else self._load()

    @staticmethod
    def _load() -> Any:
        try:
            import rapidocr
            from rapidocr import RapidOCR
        except ImportError as exc:  # not installed, or a system library such as the Visual C++ runtime is missing
            raise OcrUnavailable(str(exc)) from exc
        model = next(iter(sorted((Path(rapidocr.__file__).parent / "models").glob("PP-OCRv6_rec_*.onnx"))), None)
        if model is None:  # never let the library download one
            raise OcrUnavailable("PP-OCRv6_rec")
        try:
            return RapidOCR(params={
                "Global.log_level": "error", "Global.use_det": False, "Global.use_cls": False, "Global.use_rec": True,
                "Rec.model_path": str(model), "EngineConfig.onnxruntime.intra_op_num_threads": 2,
            })  # fmt: skip
        except Exception as exc:  # the library raises many kinds of errors while loading
            raise OcrUnavailable(f"{type(exc).__name__}: {exc}") from exc

    def read(self, image: np.ndarray) -> OcrResult:
        """Two looks at the same text with different margins. Digits are only believed when both agree."""
        if image.size == 0 or min(image.shape[:2]) < 4:
            return OcrResult("", 0.0)
        color = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR) if image.ndim == 2 else image
        height = color.shape[0]
        color = trim_sides(color, height // 4)
        first, second = self._look(color, max(2, height // 8)), self._look(color, height)
        if first.text != second.text:
            return OcrResult(first.text or second.text, 0.0)
        return OcrResult(first.text, min(first.confidence, second.confidence))

    def _look(self, color: np.ndarray, border: int) -> OcrResult:
        padded = cv2.copyMakeBorder(color, 0, 0, border, border, cv2.BORDER_REPLICATE)
        found = self._engine(padded, use_det=False, use_cls=False, use_rec=True)
        texts, scores = found.txts or (), found.scores or ()
        text = " ".join(str(t).strip() for t in texts if str(t).strip())
        return OcrResult(text, round(min((float(s) for s in scores), default=0.0), 4) if text else 0.0)


def trim_sides(color: np.ndarray, margin: int) -> np.ndarray:
    """Cut empty space left and right of the text. Short text in a wide region is otherwise misread."""
    gray = cv2.cvtColor(color, cv2.COLOR_BGR2GRAY).astype(np.float32)
    distance = np.abs(gray - float(np.median(gray)))
    ink = np.flatnonzero((distance > max(30.0, float(np.percentile(distance, 99.5)) / 2)).any(axis=0))
    if ink.size == 0:
        return color
    return color[:, max(0, int(ink[0]) - margin) : int(ink[-1]) + 1 + margin]


@cache
def make_engine() -> OcrEngine:
    """Keeps no state between reads, so one instance is enough. Loading the model takes a second."""
    return RapidOcrAdapter()
