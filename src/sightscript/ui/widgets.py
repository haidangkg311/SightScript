# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Small shared widgets."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from typing import Any

from PySide6.QtCore import QEvent, QLineF, QObject, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPalette, QPen, QPixmap, QTransform
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QGraphicsItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..training.program import DEFAULTS

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "text": "#e4eaf1", "muted": "#a3b0bf", "window": "#12181f", "card": "#1b232d", "field": "#141b23", "raised": "#26313d", "hover": "#30404f",
        "head": "#26313d", "line": "#35424f", "border": "#566677", "grid": "#2a3541", "stripe": "#202a35", "off": "#1f2832", "off_text": "#8391a0",
        "select": "#2c4d70", "focus": "#6cb2f0", "strong_focus": "#ffffff", "nav": "#0d1319", "nav_text": "#d5dee8", "nav_select": "#28425f",
        "nav_focus": "#121b25", "primary": "#2566a8", "primary_off": "#27405a", "danger": "#b3261e", "danger_off": "#5a2b28", "action_off": "#a9b6c4",
        "ok": "#4fc78e", "warn": "#e3a948", "bad": "#ff8a80", "info": "#7dbcf5", "data": "#c9a2f5", "tip": "#e4eaf1", "tip_text": "#12181f",
        "real": "#1f3a57", "real_text": "#d3e6fa",
    },
    "light": {
        "text": "#1f2933", "muted": "#5f6b7a", "window": "#f3f5f8", "card": "#ffffff", "field": "#ffffff", "raised": "#ffffff", "hover": "#eef3f9",
        "head": "#e9edf2", "line": "#d5dbe3", "border": "#aab4c0", "grid": "#e3e8ee", "stripe": "#f8fafc", "off": "#f0f2f5", "off_text": "#7a8593",
        "select": "#cfe2f6", "focus": "#1d5fa8", "strong_focus": "#111827", "nav": "#1f2d3d", "nav_text": "#dfe6ee", "nav_select": "#2f4358",
        "nav_focus": "#3a5570", "primary": "#1d5fa8", "primary_off": "#b9cbe0", "danger": "#b3261e", "danger_off": "#e2bcb9", "action_off": "#ffffff",
        "ok": "#1b7f4b", "warn": "#9a5b00", "bad": "#b3261e", "info": "#1d5fa8", "data": "#7a3fb0", "tip": "#1f2933", "tip_text": "#ffffff",
        "real": "#dbe7f5", "real_text": "#143d6b",
    },
}  # fmt: skip
COLORS = dict(THEMES["dark"])  # the colours in use; read them when drawing, never at import
Cell = str | tuple[str, str]

STYLE = """
* { font-size: 13px; }
QMainWindow, QDialog, QScrollArea, #body { background: @window; }
QScrollArea { border: none; }
QLabel { color: @text; background: transparent; }
#pageTitle { font-size: 21px; font-weight: 600; }
#muted { color: @muted; }
#card { background: @card; border: 1px solid @line; border-radius: 8px; }
#notice { background: @card; border: 2px solid @danger; border-radius: 8px; }
#noticeGood { background: @card; border: 2px solid @line; border-radius: 8px; }
#noticeLines, #noticeArea { background: transparent; }
#cardTitle { font-size: 14px; font-weight: 600; }
#tileValue { font-size: 20px; font-weight: 600; }
#side { background: @nav; }
#nav { background: @nav; color: @nav_text; border: none; outline: 0; padding-top: 6px; }
#nav::item { padding: 9px 14px; border-left: 4px solid transparent; }
#nav::item:selected { background: @nav_select; color: white; border-left: 4px solid #6cb2f0; }
#nav:focus::item:selected { background: @nav_focus; }
#strip { background: @card; border-bottom: 1px solid @line; }
#realBanner { background: @real; color: @real_text; font-weight: 700; padding: 6px 12px; border-radius: 5px; }
QPushButton { background: @raised; color: @text; border: 1px solid @border; border-radius: 5px; padding: 6px 12px; }
QPushButton#small { padding: 6px 2px; min-width: 28px; }
QPushButton#small:focus { padding: 5px 1px; }
QPushButton#chooser { text-align: left; font-weight: 600; padding: 6px 12px; }
QPushButton#compact { padding: 6px 6px; }
QPushButton#compact:focus { padding: 5px 5px; }
QRadioButton::indicator { width: 12px; height: 12px; border-radius: 7px; border: 1px solid @border; background: @raised; }
QRadioButton::indicator:checked { border-color: @focus; background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5, stop:0 @focus, stop:0.6 @focus, stop:0.7 @raised, stop:1 @raised); }
QPushButton:hover { background: @hover; }
QPushButton:focus { border: 2px solid @focus; padding: 5px 11px; }
QPushButton:disabled { color: @off_text; background: @off; border-color: @line; }
QPushButton#primary { background: @primary; color: white; border-color: @primary; }
QPushButton#primary:disabled { background: @primary_off; color: @action_off; border-color: @primary_off; }
QPushButton#danger { background: @danger; color: white; border-color: @danger; font-weight: 600; }
QPushButton#danger:disabled { background: @danger_off; color: @action_off; border-color: @danger_off; }
QPushButton#primary:focus, QPushButton#danger:focus { border: 2px solid @strong_focus; }
QLineEdit, QPlainTextEdit, QTextBrowser, QListWidget {
  background: @field; color: @text; border: 1px solid @border; border-radius: 4px; padding: 4px; }
QLineEdit:focus, QPlainTextEdit:focus { border: 2px solid @focus; padding: 3px; }
QLineEdit:disabled { background: @off; color: @muted; }
QListWidget::indicator { width: 13px; height: 13px; border: 1px solid @border; border-radius: 3px; background: @raised; }
QListWidget::indicator:checked { background: @focus; border-color: @focus; }
QSpinBox, QDoubleSpinBox, QComboBox { min-height: 24px; }
QTableWidget { background: @card; color: @text; gridline-color: @grid; border: 1px solid @line; alternate-background-color: @stripe;
  selection-background-color: @select; selection-color: @text; }
QHeaderView::section { background: @head; color: @text; padding: 5px; border: none; border-right: 1px solid @line; font-weight: 600; }
QTabWidget::pane { border: 1px solid @line; background: @card; }
QTabBar::tab { background: @head; color: @text; padding: 7px 11px; border: 1px solid @line; }
QTabBar::tab:selected { background: @card; font-weight: 600; }
QStatusBar { background: @head; color: @text; }
QToolTip { background: @tip; color: @tip_text; }
"""


def set_theme(name: str) -> str:
    """Make ``name`` the current colours and return the style sheet for it."""
    COLORS.clear()
    COLORS.update(THEMES[name])
    return re.sub(r"@(\w+)", lambda m: COLORS[m[1]], STYLE)


def palette() -> QPalette:
    """Spin boxes, lists and check boxes stay native (Fusion); the palette gives them the same colours on every desktop."""
    c, role = COLORS, QPalette.ColorRole
    out = QPalette(QColor(c["raised"]), QColor(c["window"]))
    for name, color in ((role.Base, "field"), (role.AlternateBase, "stripe"), (role.Text, "text"), (role.WindowText, "text"),
                        (role.ButtonText, "text"), (role.Button, "raised"), (role.Window, "window"), (role.Highlight, "primary"),
                        (role.ToolTipBase, "tip"), (role.ToolTipText, "tip_text"), (role.PlaceholderText, "muted"), (role.Link, "info")):  # fmt: skip
        out.setColor(name, QColor(c[color]))
    out.setColor(role.HighlightedText, QColor("#ffffff"))
    for name in (role.Text, role.ButtonText, role.WindowText):
        out.setColor(QPalette.ColorGroup.Disabled, name, QColor(c["off_text"]))
    return out


def control_palette() -> QPalette:
    """For native controls: Fusion draws their outline a little darker than "window", which would vanish on a dark one."""
    out = palette()
    edge, dark = QColor(COLORS["border"]), QColor(COLORS["window"]).lightness() < 128
    out.setColor(QPalette.ColorRole.Window, edge.lighter(150) if dark else edge)
    return out


def button(text: str, slot: Callable[[], Any], kind: str = "", tip: str = "") -> QPushButton:
    b = QPushButton(text)
    b.setObjectName(kind)
    b.setToolTip(tip)
    b.clicked.connect(lambda _=False: slot())
    return b


def label(text: str = "", name: str = "", wrap: bool = True) -> QLabel:
    out = QLabel(text)
    out.setObjectName(name)
    out.setWordWrap(wrap)
    return out


def tone(target: QLabel, name: str) -> None:
    target.setStyleSheet(f"color: {COLORS[name or "text"]};")  # an empty sheet would keep the old colour


def row(*items: Any, stretch: bool = True) -> QHBoxLayout:
    box = QHBoxLayout()
    box.setSpacing(8)
    for item in items:
        if isinstance(item, QWidget):
            box.addWidget(item)
        elif isinstance(item, int):
            box.addSpacing(item)
        else:
            box.addLayout(item)
    if stretch:
        box.addStretch(1)
    return box


class Card(QFrame):
    def __init__(self, title: str = "") -> None:
        super().__init__()
        self.setObjectName("card")
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(14, 12, 14, 12)
        self.box.setSpacing(8)
        if title:
            self.box.addWidget(label(title, "cardTitle"))

    def add(self, *items: Any) -> Card:
        for item in items:
            if isinstance(item, QWidget):
                self.box.addWidget(item)
            else:
                self.box.addLayout(item)
        return self


class Table(QTableWidget):
    """Read-only table. Rows are ``(key, cells)``; a cell may carry a tone. Selection survives refreshes."""

    chosen = Signal(object)

    def __init__(self, headers: Sequence[str], height: int = 200, name: str = "") -> None:
        super().__init__(0, len(headers))
        self.setHorizontalHeaderLabels(list(headers))
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setAlternatingRowColors(True)
        self.setTabKeyNavigation(False)  # Tab moves on to the next control
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setStretchLastSection(True)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.setFixedHeight(height)
        self.setAccessibleName(name)
        self._rows: list[tuple[Any, tuple[Cell, ...]]] | None = None
        self._loading = self._fitted = False
        self.refit = False  # fit the columns to every change, for tables with names the owner types
        self.itemSelectionChanged.connect(self._changed)

    def _changed(self) -> None:
        if not self._loading:
            self.chosen.emit(self.key())

    def fill(self, rows: Sequence[tuple[Any, Sequence[Cell]]]) -> None:
        new = [(key, tuple(cells)) for key, cells in rows]
        if new == self._rows:
            return
        first = not self._rows
        selected = self.key()
        self._loading = True
        self._rows = new
        self.setRowCount(len(new))
        for r, (_, cells) in enumerate(new):
            for c, cell in enumerate(cells):
                text, color = cell if isinstance(cell, tuple) else (cell, "")
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                if color:
                    item.setForeground(QBrush(QColor(COLORS[color])))
                self.setItem(r, c, item)
        if (first or self.refit) and new:
            self._fit_columns()
        self.clearSelection()
        self._loading = False
        if selected is not None:
            self.select(selected, quiet=True)

    def _fit_columns(self) -> None:
        self._fitted = self.isVisible()  # sizes measured while hidden use the wrong font
        header = self.horizontalHeader()
        header.setStretchLastSection(False)
        self.resizeColumnsToContents()
        for i in range(self.columnCount()):
            self.setColumnWidth(i, min(340, max(self.columnWidth(i), header.sectionSizeHint(i)) + 10))
        header.setStretchLastSection(True)

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        if not self._fitted:
            self._fit_columns()

    def key(self) -> Any:
        rows = {i.row() for i in self.selectedItems()}
        return self._rows[rows.pop()][0] if rows and self._rows else None

    def keys(self) -> list[Any]:
        return [k for k, _ in self._rows or []]

    def select(self, key: Any, quiet: bool = False) -> bool:
        if key not in self.keys():
            return False
        self._loading = quiet
        self.selectRow(self.keys().index(key))
        self._loading = False
        return True


class Choice(QComboBox):
    """Combo box over ``(value, text)`` pairs."""

    def __init__(self, options: Sequence[tuple[Any, str]] = (), value: Any = None) -> None:
        super().__init__()
        calm(self)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.set_options(options, value)

    def set_options(self, options: Sequence[tuple[Any, str]], value: Any = None) -> None:
        keep = value if value is not None else self.value()
        new = list(options)
        if [(self.itemData(i), self.itemText(i)) for i in range(self.count())] == new and value is None:
            return
        blocked = self.blockSignals(True)
        self.clear()
        for data, text in new:
            self.addItem(text, data)
        self.blockSignals(blocked)  # a caller may have silenced the box itself
        self.set_value(keep)

    def compact(self, letters: int) -> Choice:
        """Long names do not push the page wider; the opened list still shows them whole."""
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(letters)
        self.setMaxVisibleItems(20)
        return self

    def showPopup(self) -> None:
        self.view().setMinimumWidth(min(self.view().sizeHintForColumn(0) + 32, 640))
        super().showPopup()

    def value(self) -> Any:
        return self.currentData()

    def set_value(self, value: Any) -> None:
        for i in range(self.count()):
            if self.itemData(i) == value:
                self.setCurrentIndex(i)
                return


class Whole(QDoubleSpinBox):
    """Whole numbers beyond the 32-bit range, with thousands separators."""

    def __init__(self, minimum: int = 0, maximum: int = 10**12, value: int = 0, step: int = 1) -> None:
        super().__init__()
        self.setDecimals(0)
        self.setRange(minimum, maximum)
        self.setSingleStep(step)
        self.setGroupSeparatorShown(True)
        self.setValue(value)
        self.setMinimumWidth(130)

    def whole(self) -> int:
        return int(self.value())


class _Scrolls(QObject):
    """Turning the wheel over a field that is not being edited scrolls the page and never changes the value."""

    def eventFilter(self, watched: Any, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Wheel and not watched.hasFocus():
            event.ignore()  # it goes on to the page
            return True
        return False


def calm(field: Any) -> Any:
    field.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # the wheel alone does not choose it
    field.installEventFilter(_Scrolls(field))
    return field


def seconds(value: float) -> QDoubleSpinBox:
    out: QDoubleSpinBox = calm(QDoubleSpinBox())
    out.setRange(0, 60)
    out.setDecimals(1)
    out.setSingleStep(0.1)
    out.setValue(value)
    return out


def default_box(name: str, value: float) -> QSpinBox | QDoubleSpinBox:
    """A field for one of the values that the settings give for all boxes."""
    usual, least, most = DEFAULTS[name]
    if isinstance(usual, int):
        return spin(int(least), int(most), int(value))
    out = seconds(value)
    out.setDecimals(2 if least == 0.05 else 1)
    out.setRange(least, most)
    out.setSingleStep(least if least else 0.5)
    out.setValue(value)
    return out


def spin(minimum: int, maximum: int, value: int) -> QSpinBox:
    out: QSpinBox = calm(QSpinBox())
    out.setRange(minimum, maximum)
    out.setValue(value)
    return out


def to_pixmap(image: Any) -> QPixmap:
    height, width = image.shape[:2]
    data = image[:, :, :3].tobytes()
    return QPixmap.fromImage(QImage(data, width, height, width * 3, QImage.Format.Format_BGR888).copy())


Roi = tuple[float, float, float, float]


class Canvas(QGraphicsView):
    """Image with zoom (wheel, +/-), pan (scroll bars, middle drag) and rectangles in normalized coordinates."""

    drawn = Signal(tuple)
    dragged = Signal(tuple)  # (x0, y0, x1, y1), when ``line`` is on
    clicked = Signal(float, float)  # a press without a stroke

    def __init__(self) -> None:
        super().__init__()
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setBackgroundBrush(QColor("#2b323b"))
        self.setMinimumSize(250, 260)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.size_px = (0, 0)
        self._items: list[Any] = []
        self._start: Any = None
        self._rubber: Any = None
        self._pan: Any = None
        self._fit = True
        self.line = False  # draw a drag from start to end instead of a rectangle
        self.round = False  # draw an ellipse

    def show_image(self, image: Any | None) -> None:
        self._scene.clear()
        self._items, self._rubber, self._start = [], None, None
        self.size_px = (0, 0)
        if image is not None:
            self.size_px = (image.shape[1], image.shape[0])
            self._scene.addPixmap(to_pixmap(image))
            self._scene.setSceneRect(QRectF(0, 0, *self.size_px))
            if self._fit:
                self.fit()

    def show_boxes(self, boxes: Sequence[tuple[Any, ...]]) -> None:
        """(place, name, colour) and, if it is round, True."""
        for item in self._items:
            self._scene.removeItem(item)
        self._items = []
        width, height = self.size_px
        if not width:
            return
        for (x, y, w, h), text, kind, *frame in boxes:
            pen = QPen(QColor({"ok": "#35d07f", "bad": "#ff6b5e", "info": "#ffd24a"}.get(kind, "#6cb2f0")))
            pen.setCosmetic(True)
            pen.setWidth(2)
            add = self._scene.addEllipse if any(frame) else self._scene.addRect
            self._items.append(add(x * width, y * height, w * width, h * height, pen))
            caption = self._scene.addSimpleText(text)
            caption.setBrush(pen.color())
            caption.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations)  # readable at any zoom
            wide, right = w >= 0.25, x + w / 2 >= 0.5  # a narrow box is named below it, towards the middle of the picture
            caption.setPos((x + w if wide or right else x) * width, (y if wide else y + h) * height)
            caption.setTransform(QTransform.fromTranslate(-caption.boundingRect().width() - 4 if wide or right else 0, 3))
            caption.setVisible(w >= 0.08)  # small boxes such as anchors are named by the list or table next to the image
            self._items[-1].setToolTip(text)
            self._items.append(caption)

    def show_line(self, x0: float, y0: float, x1: float, y1: float) -> None:
        """A drag: a line with a filled dot at its end."""
        width, height = self.size_px
        pen = QPen(QColor("#6cb2f0"))
        pen.setCosmetic(True)
        pen.setWidth(3)
        dot = max(4.0, width / 160)
        self._items.append(self._scene.addLine(QLineF(x0 * width, y0 * height, x1 * width, y1 * height), pen))
        self._items.append(self._scene.addEllipse(QRectF(x1 * width - dot, y1 * height - dot, 2 * dot, 2 * dot), pen, QBrush(pen.color())))

    def show_point(self, x: float, y: float) -> None:
        """Where a picture is pressed."""
        width, height = self.size_px
        dot, pen = max(3.0, width / 240), QPen(QColor("#ff6b5e"))
        pen.setCosmetic(True)
        self._items.append(self._scene.addEllipse(QRectF(x * width - dot, y * height - dot, 2 * dot, 2 * dot), pen, QBrush(pen.color())))

    def fit(self) -> None:
        self._fit = True
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def zoom(self, factor: float) -> None:
        self._fit = False
        if 0.05 < self.transform().m11() * factor < 20:
            self.scale(factor, factor)

    def resizeEvent(self, event: Any) -> None:
        super().resizeEvent(event)
        if self._fit and self.size_px[0]:
            self.fit()

    def wheelEvent(self, event: Any) -> None:
        self.zoom(1.15 if event.angleDelta().y() > 0 else 1 / 1.15)

    def keyPressEvent(self, event: Any) -> None:
        if event.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.zoom(1.15)
        elif event.key() == Qt.Key.Key_Minus:
            self.zoom(1 / 1.15)
        elif event.key() == Qt.Key.Key_0:
            self.fit()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.MiddleButton:
            self._pan = event.position()
        elif event.button() == Qt.MouseButton.LeftButton and self.size_px[0]:
            self._start = self.mapToScene(event.position().toPoint())
            pen = QPen(QColor("#ffd24a"))
            pen.setCosmetic(True)
            here = QRectF(self._start, self._start)
            self._rubber = self._scene.addLine(QLineF(self._start, self._start), pen) if self.line else self._scene.addEllipse(here, pen) if self.round else self._scene.addRect(here, pen)

    def mouseMoveEvent(self, event: Any) -> None:
        if self._pan is not None:
            delta = event.position() - self._pan
            self._pan = event.position()
            self.horizontalScrollBar().setValue(int(self.horizontalScrollBar().value() - delta.x()))
            self.verticalScrollBar().setValue(int(self.verticalScrollBar().value() - delta.y()))
        elif self._start is not None and self._rubber is not None:
            now = self.mapToScene(event.position().toPoint())
            if self.line:
                self._rubber.setLine(QLineF(self._start, now))
            else:
                self._rubber.setRect(QRectF(self._start, now).normalized())

    def mouseReleaseEvent(self, event: Any) -> None:
        self._pan = None
        if self._start is None or self._rubber is None:
            return
        if self.line:
            stroke, (width, height) = self._rubber.line(), self.size_px
            self._scene.removeItem(self._rubber)
            self._start = self._rubber = None
            if stroke.length() >= 8:
                ends = (stroke.x1() / width, stroke.y1() / height, stroke.x2() / width, stroke.y2() / height)
                self.dragged.emit(tuple(round(min(max(v, 0.0), 0.999), 5) for v in ends))
            return
        box = self._rubber.rect().intersected(self._scene.sceneRect())
        self._scene.removeItem(self._rubber)
        self._start = self._rubber = None
        if box.width() >= 4 and box.height() >= 4:
            width, height = self.size_px
            self.drawn.emit(tuple(round(v, 5) for v in (box.x() / width, box.y() / height, box.width() / width, box.height() / height)))
        elif self.size_px[0]:
            at = self.mapToScene(event.position().toPoint())
            self.clicked.emit(at.x() / self.size_px[0], at.y() / self.size_px[1])
