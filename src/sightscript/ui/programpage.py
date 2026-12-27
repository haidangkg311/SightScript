# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""What the pages share that work on the owner's program: changes, small pictures, values."""

from __future__ import annotations

import copy
from collections.abc import Callable, Iterator, MutableMapping, Sequence
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap

from ..domain.errors import DomainError
from ..training import formula
from ..vision.ocr import OcrUnavailable, make_engine
from .pages.base import Page
from .widgets import label, to_pixmap

IMAGES = "PNG/JPG (*.png *.jpg *.jpeg)"


class Variables(MutableMapping[str, formula.Value]):
    """The global $variables as they are stored, for formulas and runs."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self.known: dict[str, formula.Value] = {r["name"]: r["text"] if r["number"] is None else float(r["number"]) for r in store.variables()}

    def __getitem__(self, name: str) -> formula.Value:
        return self.known[name]

    def __setitem__(self, name: str, value: formula.Value) -> None:
        self.store.set_variable(name, value)
        self.known[name] = value

    def __delitem__(self, name: str) -> None:
        self.store.delete_variable(name)
        del self.known[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self.known)

    def __len__(self) -> int:
        return len(self.known)


class ProgramPage(Page):
    def build(self) -> None:
        self.active = True
        try:
            self.program = self.ctx.program()
        except DomainError as exc:  # never overwrite a file that could not be read
            self.active = False
            self.card("", label(self.t.error(exc), "muted"))
            return
        self.build_active()

    def build_active(self) -> None:
        raise NotImplementedError

    @property
    def source(self) -> Any:
        return self.ctx.runtime.source

    def engine(self) -> Any:
        """The local text recognition; None when it is not installed."""
        if self.ctx.reader is None:
            try:
                self.ctx.reader = make_engine()
            except OcrUnavailable:
                self.ctx.reader = False
        return self.ctx.reader or None

    def change(self, fn: Callable[[], Any], ok: str = "") -> bool:
        """One change of the program, saved at once. A refused one leaves everything as it was."""
        before = copy.deepcopy(self.program.data)

        def go() -> None:
            if self.ctx.live:
                raise DomainError("RUN_ACTIVE")
            try:
                fn()
                self.program.save()
            except Exception:  # also after a mistake of the application itself: nothing half done stays
                self.program.data = before
                raise

        return self.ctx.run(go, ok)

    def pixmap(self, ref: str) -> QPixmap | None:
        """The small picture of a mark or a screen."""
        marks = self.program.marks.get(ref, self.program.screens.get(ref, {}))
        key = (ref, f"{marks.get('looks') or marks.get('shot')}{marks.get('round', False)}")
        if key not in self.ctx.pixmaps:
            image = self.program.small_picture(ref)
            pixmap = to_pixmap(image.copy()) if image is not None else None
            self.ctx.pixmaps[key] = pixmap.scaled(160, 120, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation) if pixmap else None
        return self.ctx.pixmaps[key]

    def shown(self, value: formula.Value | None) -> str:
        """A value for the owner: numbers with separators."""
        if value is None:
            return ""
        if isinstance(value, float) and value == int(value):
            return self.t.number(int(value))
        return formula.plain(value)

    def problem_lines(self, found: Sequence[tuple[str, str]]) -> list[str]:
        lines = [f"✗ {self.t.code(code)}" + (f" ({where})" if where else "") for code, where in found]
        if any(m["kind"] == "area" for m in self.program.marks.values()) and self.engine() is None:
            lines.append("✗ " + self.t.code("OCR_UNAVAILABLE"))
        return lines

    def why(self, text: str) -> str:
        """A stored reason "CODE|detail" in words."""
        code, _, detail = text.partition("|")
        return self.t.code(code) + (f": {detail}" if detail else "")
