# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Two small pictures side by side: what was taught and what is seen, with how alike they are, the reason in words and what helps."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..i18n import Translator
from ..training.sight import Sight
from .widgets import COLORS, button, label, to_pixmap, tone

WIDE, HIGH = 132, 84
GOOD, CLOSE = ("ok", "again", "read", "gone"), ("near", "delay", "moved", "still")


class SightView(QWidget):
    def __init__(self, t: Translator, sample: Callable[[str], QPixmap | None], title: Callable[[str], str], adjust: Callable[[Sight, str], Any]) -> None:
        super().__init__()
        self.t, self.sample, self.title, self.adjust = t, sample, title, adjust
        self.sights: list[Sight] = []
        self.at = 0
        self.held = ""  # the mark that the owner turned to with the arrows
        self.name = label("", wrap=False)
        self.name.setStyleSheet("font-weight: 600;")
        self.b_back, self.b_next = button("◂", lambda: self.turn(-1), "small", t("sight.others")), button("▸", lambda: self.turn(1), "small", t("sight.others"))
        self.taught, self.seen = QLabel(), QLabel()
        self.score, self.needed = label("", wrap=False), label("", "muted", wrap=False)
        self.why, self.more = label(""), label("", "muted")
        self.acts = {k: button(t(f"sight.{k}"), lambda k=k: self._act(k), tip=t(f"sight.{k}_tip")) for k in ("lower", "learn", "anywhere")}
        for b in (*self.acts.values(), self.b_back, self.b_next):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the bar lies over other programs and must not take the keyboard
        head = QHBoxLayout()
        head.addWidget(self.name, 1)
        head.addWidget(self.b_back)
        head.addWidget(self.b_next)
        pictures = QHBoxLayout()
        for text, picture in (("sight.taught", self.taught), ("sight.seen", self.seen)):
            picture.setFixedSize(WIDE, HIGH)
            picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
            column = QVBoxLayout()
            column.setSpacing(2)
            column.addWidget(label(t(text), "muted", wrap=False))
            column.addWidget(picture)
            pictures.addLayout(column)
        numbers = QVBoxLayout()
        numbers.setSpacing(0)
        numbers.addStretch(1)
        numbers.addWidget(self.score)
        numbers.addWidget(self.needed)
        numbers.addStretch(1)
        pictures.addLayout(numbers, 1)
        tools = QHBoxLayout()
        for b in self.acts.values():
            tools.addWidget(b)
        tools.addStretch(1)
        inside = QVBoxLayout(self)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.setSpacing(4)
        inside.addLayout(head)
        inside.addLayout(pictures)
        inside.addWidget(self.why)
        inside.addWidget(self.more)
        inside.addLayout(tools)

    def show_sights(self, sights: Sequence[Sight]) -> None:
        self.sights = list(sights)
        kept = next((i for i, s in enumerate(self.sights) if s.mark == self.held), None)
        self.held, self.at = (self.held, kept) if kept is not None else ("", 0)
        self._draw()

    def empty(self) -> None:
        """Nothing is looked for: only where the pictures will be."""
        self.sights, self.held = [], ""
        for part in (self.name, self.score, self.needed, self.why, self.more):
            part.setText("")
        self.why.setText(self.t("sight.idle_view"))
        tone(self.why, "muted")
        for place in (self.taught, self.seen):
            self._picture(place, None, COLORS["line"])
        for b in (*self.acts.values(), self.b_back, self.b_next):
            b.setVisible(False)

    def turn(self, by: int) -> None:
        if self.sights:
            self.at = (self.at + by) % len(self.sights)
            self.held = self.sights[self.at].mark
            self._draw()

    @property
    def sight(self) -> Sight | None:
        return self.sights[self.at] if self.sights else None

    def _act(self, what: str) -> None:
        if self.sight:
            self.adjust(self.sight, what)

    def _picture(self, place: QLabel, pixmap: QPixmap | None, color: str) -> None:
        place.setStyleSheet(f"border: 2px solid {color}; background: {COLORS['field']};")
        if pixmap is None or pixmap.isNull():
            place.setText("–")
        else:
            place.setPixmap(pixmap.scaled(WIDE - 6, HIGH - 6, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def _draw(self) -> None:
        s, t = self.sight, self.t
        if s is None:
            return
        mood = "ok" if s.why in GOOD else "warn" if s.why in CLOSE else "bad"
        self.name.setText(self.title(s.mark)[:44] + (f"  ({self.at + 1}/{len(self.sights)})" if len(self.sights) > 1 else ""))
        self.b_back.setVisible(len(self.sights) > 1)
        self.b_next.setVisible(len(self.sights) > 1)
        self._picture(self.taught, self.sample(s.mark), COLORS["line"])
        self._picture(self.seen, to_pixmap(s.seen) if s.seen is not None else None, COLORS[mood])
        reading = s.why in ("read", "unread")
        self.score.setText((f"“{(s.text or '')[:12]}”" if s.text else "?") if reading else f"{s.now.percent[0]}%" if s.now else "–")
        self.score.setStyleSheet(f"font-size: 24px; font-weight: 700; color: {COLORS[mood]};")
        self.needed.setText("" if reading or s.now is None else t("sight.needed", needed=s.now.percent[1]))
        missing = s.now.percent[1] - s.now.percent[0] if s.now else 0
        self.why.setText(("✓ " if mood == "ok" else "✗ " if mood == "bad" else "● ") + t(f"sight.why_{s.why}", missing=missing))
        tone(self.why, mood)
        notes = [t("sight.best", best=s.best.percent[0])] if s.best and not reading else []
        notes += [t("sight.other", other=max(0, s.other.percent[0]))] if s.other else []
        notes += [t("sight.scaled")] if s.scaled else []
        self.more.setText(" · ".join(notes))
        self.more.setVisible(bool(notes))
        advice = s.advice
        lower = self.acts["lower"]
        lower.setText(t("sight.lower_to", percent=s.lower) if s.lower else t("sight.lower"))
        lower.setToolTip(t("sight.risky" if s.risky else "sight.lower_tip"))
        lower.setVisible(s.lower is not None)
        self.acts["learn"].setVisible(not reading and not s.pressed and s.image is not None and s.now is not None and not s.now.ok and s.now.score >= 0.4 and not s.scaled)
        self.acts["anywhere"].setVisible(s.why == "moved")
        if s.risky and s.lower is not None and advice != "lower":
            self.why.setText(self.why.text() + " " + t("sight.careful"))
        for name, b in self.acts.items():
            if b.objectName() != ("primary" if name == advice else ""):
                b.setObjectName("primary" if name == advice else "")
                b.style().unpolish(b)
                b.style().polish(b)
