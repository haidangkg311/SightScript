# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""A small bar on top of all windows that says what a run is doing. It never takes the focus from another window."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from .widgets import tone

GAP, SHOWN_AFTER_END_MS = 8, 12_000
SMALL = QSize(460, 92)


def place(size: QSize, window: QRect | None, screens: Sequence[QRect], clear: Sequence[QRect] = (), others: Sequence[QRect] = (), places: int = 3) -> QRect | None:
    """Beside the window when there is room, else over a part of it where nothing was taught; None when no place is left.

    ``others``: windows that are read as well. Pictures are taken from the screen, so the bar must not lie on anything that has to be recognized.
    ``places``: 1 only beside all windows, 2 also over the window where nothing was taught, 3 also over the others.
    """
    w, h = size.width(), size.height()
    if window is None:
        return QRect(screens[0].right() - w - GAP, screens[0].bottom() - h - GAP, w, h)
    x, y = window.center().x() - w // 2, window.center().y() - h // 2
    beside = [(x, window.top() - h - 40), (x, window.bottom() + GAP), (window.right() + GAP, window.top()), (window.left() - w - GAP, window.top())]
    beside += [(s.right() - w - GAP, s.bottom() - h - GAP) for s in screens]
    left, right, top, bottom = window.left() + GAP, window.right() - w - GAP, window.top() + GAP, window.bottom() - h - GAP
    over = [(x, top), (x, bottom), (left, top), (right, top), (left, bottom), (right, bottom), (left, y), (right, y)]
    for spots, avoid in ((beside, [window, *others]), (over, [*clear, *others]), (over, list(clear)))[:places]:
        for spot in spots:
            rect = QRect(*spot, w, h)
            if any(s.contains(rect) for s in screens) and not any(a.intersects(rect) for a in avoid):
                return rect
    return None


def to_logical(rect: tuple[int, int, int, int]) -> QRect:
    """Windows reports physical pixels, Qt places windows in scaled ones; every screen can have its own scale."""
    x, y, w, h = rect
    for screen in QGuiApplication.screens():
        g, ratio = screen.geometry(), screen.devicePixelRatio()
        if g.x() <= x + w // 2 < g.x() + g.width() * ratio and g.y() <= y + h // 2 < g.y() + g.height() * ratio:
            return QRect(round(g.x() + (x - g.x()) / ratio), round(g.y() + (y - g.y()) / ratio), round(w / ratio), round(h / ratio))
    return QRect(x, y, w, h)


class RunBar(QWidget):
    """It can be dragged anywhere. Lying on a window that is read it is in the picture as well: then the owner moves it away."""

    closed = Signal()  # by the owner

    def __init__(self, stop: Callable[[], None], stop_text: str, close_text: str, sight: QWidget, fold: Callable[[bool], None], open_: bool, tip: str, kept: str = "", keep: Callable[[str], None] = lambda _at: None, tips: tuple[str, str, str] = ("", "", "")) -> None:
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.WindowDoesNotAcceptFocus
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self._stop, self._texts, self.running = stop, (stop_text, close_text), False
        self.head, self.text = QLabel(), QLabel()
        self.head.setStyleSheet("font-weight: 600;")
        self.text.setWordWrap(True)
        self.left = QProgressBar()
        self.left.setTextVisible(False)
        self.left.setFixedHeight(5)
        self.button = QPushButton(stop_text)
        self.button.setObjectName("danger")
        self.button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.button.clicked.connect(lambda _=False: self._pressed())
        self.sight, self.wanted, self._fold = sight, open_, fold
        self.b_fold = QPushButton()
        self.b_fold.setObjectName("small")
        self.b_fold.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.b_fold.setToolTip(tip)
        self.b_fold.setAccessibleName(tip)
        self.b_fold.clicked.connect(lambda _=False: self.fold(not self.wanted))
        self.pinned, self.keep = self._kept(kept), keep  # where the owner has dragged it
        self.held: QPoint | None = None  # it is being dragged
        self.kept = False  # opened by the owner: there also without a run, until it is closed
        self.shut = False  # closed by the owner during this run
        self.b_close = QPushButton("✕")
        self.b_close.setObjectName("small")
        self.b_close.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.b_close.setToolTip(tips[2])
        self.b_close.setAccessibleName(tips[2])
        self.b_close.clicked.connect(lambda _=False: self.close_panel())
        self.b_back = QPushButton("⌖")
        self.b_back.setObjectName("small")
        self.b_back.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.b_back.setToolTip(tips[1])
        self.b_back.setAccessibleName(tips[1])
        self.b_back.clicked.connect(lambda _=False: self.pin(None))
        self.b_back.setVisible(self.pinned is not None)
        self.setToolTip(tips[0])
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        for b in (self.button, self.b_fold, self.b_back, self.b_close):
            b.setCursor(Qt.CursorShape.ArrowCursor)
        frame = QFrame(self)
        frame.setObjectName("card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)
        whole, line, words = QVBoxLayout(frame), QHBoxLayout(), QVBoxLayout()
        whole.setContentsMargins(12, 8, 12, 8)
        whole.addLayout(line)
        whole.addWidget(sight)
        sight.hide()
        for part in (self.head, self.text, self.left):
            words.addWidget(part)
        line.addLayout(words, 1)
        line.addWidget(self.button)
        line.addWidget(self.b_back)
        line.addWidget(self.b_fold)
        line.addWidget(self.b_close)
        self.setFixedSize(SMALL)
        self._sign()
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.timeout.connect(self.hide)

    # -- opened by the owner --------------------------------------------------------------------------------------
    def open_panel(self, head: str, text: str) -> None:
        """There from now on, at the place where the owner puts it, also past the edge of a screen. Opened anew it can be seen again."""
        self.kept, self.shut = True, False
        self._later.stop()
        if self.pinned is None or self.seen(self.pinned, self._size(self.wanted)) is None:
            area = QGuiApplication.primaryScreen().availableGeometry()
            size = self._size(True)
            self.pin(QPoint(area.right() - size.width() - GAP, area.bottom() - size.height() - GAP))
        self.b_back.setVisible(False)  # a panel that was opened stays where it is
        if not self.running:
            self.idle(head, text)

    def idle(self, head: str, text: str) -> None:
        self.running = False
        self.head.setText(head)
        self.text.setText(text)
        tone(self.text, "muted")
        self.left.setVisible(False)
        self.button.setVisible(False)
        self.follow(None, [])

    def close_panel(self) -> None:
        """Only the panel; a run goes on."""
        self.kept, self.shut = False, True
        self.b_back.setVisible(self.pinned is not None)
        self._later.stop()
        self.hide()
        self.closed.emit()

    def _pressed(self) -> None:
        if self.running:
            self._stop()
        else:
            self.hide()

    # -- where the owner wants it --------------------------------------------------------------------------------
    @staticmethod
    def _kept(text: str) -> QPoint | None:
        try:
            x, y = (int(v) for v in text.split(","))
        except ValueError:
            return None
        return QPoint(x, y)

    def pin(self, at: QPoint | None) -> None:
        """Stay there from now on, also in later runs; None: find a place by itself again."""
        self.pinned = at
        self.keep(f"{at.x()},{at.y()}" if at is not None else "")
        self.b_back.setVisible(at is not None and not self.kept)

    @staticmethod
    def seen(at: QPoint, size: QSize) -> QRect | None:
        """Its place when at least a part of it is on a screen; None when nobody could see it there."""
        rect = QRect(at, size)
        return rect if any(s.availableGeometry().intersects(rect) for s in QGuiApplication.screens()) else None

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.held = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event: Any) -> None:
        if self.held is not None:
            self.move(event.globalPosition().toPoint() - self.held)

    def mouseReleaseEvent(self, _event: Any) -> None:
        if self.held is not None:
            self.held = None
            self.pin(self.pos())

    def _sign(self) -> None:
        self.b_fold.setText("▴" if self.wanted else "▾")

    def fold(self, on: bool) -> None:
        """With or without the two pictures; kept for the next run."""
        self.wanted = on
        self._sign()
        self._fold(on)

    def _size(self, large: bool) -> QSize:
        if not large:
            return SMALL
        return QSize(SMALL.width(), SMALL.height() + max(self.sight.sizeHint().height(), self.sight.heightForWidth(SMALL.width() - 26)) + 12)

    def update_run(self, head: str, text: str, part_left: float) -> None:
        if not self.running:
            self.running = True
            self._later.stop()
            self.button.setVisible(True)
            self.button.setText(self._texts[0])
            self.left.setVisible(True)
        self.head.setText(head)
        self.text.setText(text)
        tone(self.text, "info")
        self.left.setValue(round(100 * part_left))

    def follow(self, window: tuple[int, int, int, int] | None, taught: Sequence[tuple[float, float, float, float]], others: Sequence[tuple[int, int, int, int]] = ()) -> None:
        """Stay next to the window that is worked with, or where the owner has put it."""
        if self.held is not None or self.shut:
            return
        area = to_logical(window) if window else None
        clear = [QRect(round(area.x() + (x - 0.03) * area.width()), round(area.y() + (y - 0.03) * area.height()), round((w + 0.06) * area.width()),
                       round((h + 0.06) * area.height())) for x, y, w, h in taught] if area else []  # fmt: skip
        screens, beside, spot = [s.availableGeometry() for s in QGuiApplication.screens()], [to_logical(o) for o in others], None
        large = self.wanted  # both pictures, always, unless the owner folds them away
        if large:
            self.sight.setVisible(True)
        if self.pinned is not None:
            spot = QRect(self.pinned, self._size(large)) if self.kept else self.seen(self.pinned, self._size(large))
        if spot is None and large:
            spot = place(self._size(True), area, screens, clear, beside, places=1)  # on a window that is read only when the owner drags it there
        if spot is None:  # no room for the pictures; they are on the page Run as well
            large, spot = False, place(SMALL, area, screens, clear, beside)
        self.sight.setVisible(large)
        self.setFixedSize(self._size(large))
        if spot is None:
            self.hide()
            return
        if self.pos() != spot.topLeft():
            self.move(spot.topLeft())
        if not self.isVisible():
            self.show()

    def finish(self, head: str, text: str, good: bool) -> None:
        self.running = False
        self.head.setText(head)
        self.text.setText(text)
        tone(self.text, "ok" if good else "bad")
        self.left.setVisible(False)
        self.button.setText(self._texts[1])
        if self.kept or self.shut:
            self.button.setVisible(False)
        elif good:
            self.sight.setVisible(False)
            self.setFixedSize(SMALL)
            self._later.start(SHOWN_AFTER_END_MS)  # after an error it stays until it is closed
        elif not self.isVisible():
            self.show()

    def dismiss(self, head: str = "", text: str = "") -> None:
        self.running = False
        self._later.stop()
        if self.kept:
            self.idle(head, text)
        else:
            self.hide()
