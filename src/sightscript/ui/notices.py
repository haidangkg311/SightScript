# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Errors in the corner of the window. They stay until the owner closes them and never keep the rest of the window from being used."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from ..i18n import Translator
from .widgets import button, label, tone

Spot = tuple[str, str, str]  # tab of main, function (or main), box
Line = tuple[str, Spot | None]
WIDTH, TALLEST, MOST = 420, 200, 3


@dataclass
class Notice:
    key: str  # the same error again is counted, not shown twice
    title: str
    lines: list[Line]
    when: str
    good: bool = False
    count: int = 1
    extra: Callable[[], QWidget] | None = None  # makes something to be shown below the lines

    @property
    def text(self) -> str:
        return "\n".join([f"{self.title} · {self.when}" + (f" · ×{self.count}" if self.count > 1 else ""), *(text for text, _spot in self.lines)])


class Notices(QFrame):
    """A pile of errors above the pages, the newest first. It can be dragged aside; a click elsewhere, Esc or time do not close it."""

    def __init__(self, window: QWidget, t: Translator, go: Callable[[Spot], Any], copied: Callable[[], Any]) -> None:
        super().__init__(window)
        self.t, self.go, self.copied = t, go, copied
        self.notices: list[Notice] = []
        self.aside = QPoint(0, 0)  # how far the owner has dragged it
        self.top = 0
        self._held: QPoint | None = None
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(6)
        self.setFixedWidth(WIDTH)
        window.installEventFilter(self)
        self.hide()

    # -- what is in it ---------------------------------------------------------------------------------------------
    def add(self, title: str, lines: Sequence[Line], when: str, key: str = "", extra: Callable[[], QWidget] | None = None) -> None:
        key = key or "\n".join(text for text, _spot in lines)
        before = next((n for n in self.notices if n.key == key), None)
        again = before is not None and not before.good and before.lines == list(lines)
        self.notices = [Notice(key, title, list(lines), when, count=before.count + 1 if before and again else 1, extra=extra), *(n for n in self.notices if n is not before)]
        self.show_notices()

    def solve(self, key: str, title: str, when: str) -> None:
        """What was wrong is right now. It is said where the error stood; closing it is left to the owner."""
        for n in self.notices:
            if n.key == key:
                n.title, n.lines, n.when, n.good, n.count, n.extra = title, [], when, True, 1, None
                self.show_notices()

    def close_one(self, notice: Notice) -> None:
        self.notices = [n for n in self.notices if n is not notice]
        self.show_notices()

    def close_all(self) -> None:
        self.notices = []
        self.show_notices()

    # -- how it looks ----------------------------------------------------------------------------------------------
    def show_notices(self) -> None:
        self.setVisible(bool(self.notices))  # first, since what is not shown has no height
        shown = min(MOST, len(self.notices))
        self._fill(shown)
        while shown > 1 and self._height() > self._room():  # a small window
            shown -= 1
            self._fill(shown)
        self.place()
        self.raise_()

    def _fill(self, shown: int) -> None:
        while (item := self.box.takeAt(0)) is not None:
            old = item.widget()
            if old is not None:
                old.hide()
                old.deleteLater()  # it may be the one whose button was just pressed
        for notice in self.notices[:shown]:
            card = self._card(notice)
            self.box.addWidget(card)
            card.show()
            for area in card.findChildren(QScrollArea):  # as high as its lines, known only now
                lines = area.widget().layout()
                lines.activate()
                area.setFixedHeight(min(TALLEST, max(lines.totalHeightForWidth(WIDTH - 24), lines.totalMinimumSize().height()) + 2))
        if len(self.notices) > 1:
            foot, more = QFrame(), len(self.notices) - shown
            foot.setObjectName("noticeGood")
            line = QHBoxLayout(foot)
            line.setContentsMargins(12, 6, 8, 6)
            line.addWidget(label(self.t("notice.more", count=more) if more else "", wrap=False), 1)
            line.addWidget(button(self.t("notice.close_all"), self.close_all))
            self.box.addWidget(foot)
            foot.show()

    def _card(self, notice: Notice) -> QFrame:
        t, card = self.t, QFrame()
        card.setObjectName("noticeGood" if notice.good else "notice")
        card.setFixedWidth(WIDTH)
        inside = QVBoxLayout(card)
        inside.setContentsMargins(12, 8, 8, 8)
        title = label(("✓ " if notice.good else "⚠ ") + notice.title)
        title.setStyleSheet("font-weight: 600;")
        tone(title, "ok" if notice.good else "bad")
        close = button("✕", lambda: self.close_one(notice), "small", t("notice.close_tip"))
        close.setAccessibleName(t("common.close"))
        head = QHBoxLayout()
        head.addWidget(title, 1)
        head.addWidget(label(f"×{notice.count}", wrap=False) if notice.count > 1 else label("", wrap=False))
        head.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        inside.addLayout(head)
        if notice.lines:
            inside.addWidget(self._lines(notice.lines))
        if notice.extra is not None:
            inside.addWidget(notice.extra())
        copy = button(t("notice.copy"), lambda: self._copy(notice))
        foot = QHBoxLayout()
        foot.addWidget(label(notice.when, "muted", wrap=False), 1)
        if not notice.good:
            foot.addWidget(copy)
        inside.addLayout(foot)
        return card

    def _lines(self, lines: Sequence[Line]) -> QScrollArea:
        body, area = QWidget(), QScrollArea()
        body.setObjectName("noticeLines")
        inside = QVBoxLayout(body)
        inside.setContentsMargins(0, 0, 12, 0)
        for text, spot in lines:
            words = label(text)
            words.setTextFormat(Qt.TextFormat.PlainText)
            line = QHBoxLayout()
            line.addWidget(words, 1)
            if spot:
                line.addWidget(button(self.t("notice.go"), lambda spot=spot: self.go(spot), tip=self.t("notice.go_tip")), 0, Qt.AlignmentFlag.AlignTop)
            inside.addLayout(line)
        area.setObjectName("noticeArea")
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(body)
        return area

    def _copy(self, notice: Notice) -> None:
        QGuiApplication.clipboard().setText(notice.text)
        self.copied()

    # -- where it is -------------------------------------------------------------------------------------------------
    def _height(self) -> int:
        self.box.activate()
        return max(self.box.totalHeightForWidth(WIDTH), self.box.totalMinimumSize().height())

    def _room(self) -> int:
        return self.parentWidget().height() - self.top - 40

    def place(self) -> None:
        """Below the emergency stop at the right, or where it was dragged to, and always inside the window."""
        window = self.parentWidget()
        self.resize(WIDTH, self._height())
        x, y = window.width() - WIDTH - 24 + self.aside.x(), self.top + 8 + self.aside.y()
        self.move(max(0, min(x, window.width() - WIDTH)), max(self.top, min(y, window.height() - min(self.height(), 60))))

    def eventFilter(self, watched: Any, event: Any) -> bool:
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show) and self.notices:
            self.show_notices()
        return False

    def mousePressEvent(self, event: Any) -> None:
        self._held = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event: Any) -> None:
        if self._held is not None:
            to, start = event.globalPosition().toPoint() - self._held, QPoint(self.parentWidget().width() - WIDTH - 24, self.top + 8)
            self.aside = to - start
            self.place()
            self.aside = self.pos() - start

    def mouseReleaseEvent(self, _event: Any) -> None:
        self._held = None
