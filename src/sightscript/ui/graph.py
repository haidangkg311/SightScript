# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The drawing of a function: blocks with a small picture, joined by wires. It shows and reports; the page changes the project."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QCursor, QFont, QKeySequence, QPainter, QPainterPath, QPainterPathStroker, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QApplication, QGraphicsItem, QGraphicsPathItem, QGraphicsScene, QGraphicsView

from .widgets import COLORS

WIDTH, HEAD, LINE, THUMB = 216.0, 62.0, 22.0, 46.0
TONES = {"ok": "ok", "yes": "ok", "no": "warn", "error": "bad", "skip": "warn"}  # every other output is a case of a parallel box


@dataclass
class BlockView:
    key: str
    title: str
    kind: str
    x: float
    y: float
    outputs: Sequence[tuple[str, str]]  # (output, its name)
    picture: QPixmap | None = None
    first: bool = False
    news: int = 0  # pictures that wait to be taught
    to: Mapping[str, str] = field(default_factory=dict)  # output: box, or "box.port"
    entry: bool = True  # wires for the order can end here
    slots: Sequence[tuple[str, str]] = ()  # (what a value can be plugged into, its name), on the left
    gives: Sequence[tuple[str, str]] = ()  # (a value it has, its name), on the right behind the outputs
    links: Mapping[str, tuple[str, str]] = field(default_factory=dict)  # slot: (box, value)
    aims: Sequence[str] | None = None  # boxes it points to with dashed lines; None when it is not such a box


class Block(QGraphicsItem):
    def __init__(self, view: BlockView) -> None:
        super().__init__()
        self.view, self.busy = view, False
        self.wires: list[Wire] = []
        self.given: set[str] = set()  # values that a wire takes somewhere
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setPos(view.x, view.y)
        self.setZValue(1)
        self.setToolTip(f"{view.kind}: {view.title}")

    @property
    def height(self) -> float:
        return HEAD + LINE * max(len(self.view.outputs) + len(self.view.gives), len(self.view.slots)) + 6

    def boundingRect(self) -> QRectF:
        return QRectF(-10, -10, WIDTH + 20, self.height + 20)

    def dots(self) -> list[tuple[str, str, QPointF]]:
        """(sort, name, place): "to" for the order, "give" and "slot" for values, "aim" for the dashed lines."""
        v = self.view
        right = [("to", k) for k, _ in v.outputs] + [("give", k) for k, _ in v.gives]
        out = [(sort, k, QPointF(WIDTH, HEAD + LINE * (n + 0.5))) for n, (sort, k) in enumerate(right)]
        out += [("slot", k, QPointF(0, HEAD + LINE * (n + 0.5))) for n, (k, _) in enumerate(v.slots)]
        return out + ([("aim", "", QPointF(WIDTH, HEAD / 2))] if v.aims is not None else [])

    def spot(self, sort: str, name: str) -> QPointF:
        """Where a dot is, relative to the block. A wire to the block itself ends at its head."""
        if sort == "head":
            return QPointF(WIDTH / 2, 0)
        return next((at for s, k, at in self.dots() if (s, k) == (sort, name)), QPointF(0, HEAD / 2))

    def dot_at(self, point: QPointF, *sorts: str) -> tuple[str, str] | None:
        """The dot under a point of the block; the whole end of its line counts."""
        for sort, name, at in self.dots():
            near = point.x() <= 34 if at.x() == 0 else point.x() >= WIDTH - 34
            if near and abs(point.y() - at.y()) <= LINE / 2 and (not sorts or sort in sorts):
                return sort, name
        return None

    def line_at(self, point: QPointF, sort: str) -> str:
        """The slot or value in whose line a wire was dropped, anywhere over the width of the block."""
        return next((k for s, k, at in self.dots() if s == sort and abs(point.y() - at.y()) <= LINE / 2), "")

    def itemChange(self, change: Any, value: Any) -> Any:
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            for wire in self.wires:
                wire.lay()
        return super().itemChange(change, value)

    def paint(self, painter: QPainter, _option: Any, _widget: Any = None) -> None:
        v, c = self.view, COLORS
        edge = c["warn"] if self.busy else c["strong_focus"] if self.isSelected() else c["border"]
        painter.setPen(QPen(QColor(edge), 3 if self.busy or self.isSelected() else 1.2))
        painter.setBrush(QColor(c["select"] if self.busy else c["card"]))
        painter.drawRoundedRect(QRectF(0, 0, WIDTH, self.height), 8, 8)
        left = 10.0
        if v.picture is not None:
            room = QRectF(8, 8, THUMB * 1.3, THUMB)
            size = v.picture.size().scaled(room.size().toSize(), Qt.AspectRatioMode.KeepAspectRatio)
            at = QRectF(room.x() + (room.width() - size.width()) / 2, room.y() + (room.height() - size.height()) / 2, size.width(), size.height())
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(at, v.picture, QRectF(v.picture.rect()))
            left = room.right() + 8
        font = QFont(painter.font())
        font.setPixelSize(11)
        painter.setFont(font)
        painter.setPen(QColor(c["muted"]))
        painter.drawText(QRectF(left, 8, WIDTH - left - 8, 15), Qt.AlignmentFlag.AlignLeft, ("▶ " if v.first else "") + v.kind)
        font.setPixelSize(13)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor(c["text"]))
        painter.drawText(QRectF(left, 24, WIDTH - left - 8, 34), Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWrapAnywhere, v.title)
        font.setBold(False)
        font.setPixelSize(12)
        painter.setFont(font)
        words = {("to", k): text for k, text in v.outputs} | {("give", k): text for k, text in v.gives} | {("slot", k): text for k, text in v.slots}
        arrives = {port for w in self.wires if w.sort == "to" and w.end is self and (port := w.slot)}
        middle, metrics = Qt.AlignmentFlag.AlignVCenter, painter.fontMetrics()
        left_lines, right_lines = {s.y() for sort, _k, s in self.dots() if sort == "slot"}, {s.y() for sort, _k, s in self.dots() if sort in ("to", "give")}
        for sort, name, spot in self.dots():
            color = QColor(c[TONES.get(name, "info") if sort == "to" else "warn" if sort == "aim" else "data"])
            on_left = sort == "slot"
            shared = spot.y() in left_lines and spot.y() in right_lines
            room = QRectF(12 if on_left or not shared else WIDTH / 2, spot.y() - LINE / 2, WIDTH / 2 - 14 if shared else WIDTH - 24, LINE)
            painter.setPen(color)
            text = metrics.elidedText(words.get((sort, name), ""), Qt.TextElideMode.ElideRight, int(room.width()))
            painter.drawText(room, (Qt.AlignmentFlag.AlignLeft if on_left else Qt.AlignmentFlag.AlignRight) | middle, text)
            used = name in v.links or name.partition(".")[2] in arrives if on_left else v.to.get(name) if sort == "to" else v.aims if sort == "aim" else name in self.given
            painter.setPen(QPen(color, 2))
            painter.setBrush(color if used else QColor(c["window"]))
            painter.drawEllipse(spot, 6, 6)
        if v.entry:
            painter.setPen(QPen(QColor(c["info"]), 2))
            painter.setBrush(QColor(c["window"]))
            painter.drawEllipse(QPointF(0, HEAD / 2), 5, 5)
        if v.news:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(c["danger"]))
            painter.drawRoundedRect(QRectF(WIDTH - 26, -9, 32, 18), 9, 9)
            painter.setPen(QColor("#ffffff"))
            painter.drawText(QRectF(WIDTH - 26, -9, 32, 18), Qt.AlignmentFlag.AlignCenter, f"+{v.news}")


class Wire(QGraphicsPathItem):
    """``sort``: "to" for the order, "give" (or "slot", drawn backwards) for a value, "aim" for what a skipping box points to."""

    def __init__(self, sort: str, start: Block, output: str, end: Block | None, slot: str = "") -> None:
        super().__init__()
        self.sort, self.start, self.output, self.end, self.slot, self.taken = sort, start, output, end, slot, False
        self.loose = QPointF()  # where the end is while it is being drawn
        self.head = QPolygonF()
        if end is not None:
            self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
            start.wires.append(self)
            end.wires.append(self)
            if sort == "give":
                start.given.add(output)
        self.lay()

    def lay(self) -> None:
        a = self.start.pos() + self.start.spot(self.sort, self.output)
        if self.end is None:
            b = self.loose
        elif self.sort == "aim":
            b = self.end.pos() + self.end.spot("head", "")
        else:
            b = self.end.pos() + self.end.spot("slot", self.slot if self.sort == "give" else f"ports.{self.slot}" if self.slot else "")
        path = QPainterPath(a)
        if self.sort == "aim":
            path.cubicTo(a + QPointF(40, 0), b - QPointF(0, 70), b)
            self.head = QPolygonF([b, b + QPointF(-6, -11), b + QPointF(6, -11)])
        else:
            back = -1 if self.sort == "slot" else 1  # it leaves on the left
            far = (b.x() - a.x()) * back
            bend = back * (max(50.0, far / 2) if far > 0 else min(220.0, 80 - far / 3))
            path.cubicTo(a + QPointF(bend, 0), b - QPointF(bend, 0), b)
            self.head = QPolygonF([b, b + QPointF(-11 * back, -6), b + QPointF(-11 * back, 6)])
        self.setPath(path)

    def boundingRect(self) -> QRectF:
        return super().boundingRect().adjusted(-14, -14, 14, 14)

    def shape(self) -> QPainterPath:
        wide = QPainterPathStroker()
        wide.setWidth(12)
        return wide.createStroke(self.path())

    def paint(self, painter: QPainter, _option: Any, _widget: Any = None) -> None:
        tone = TONES.get(self.output, "info") if self.sort == "to" else "warn" if self.sort == "aim" else "data"
        color = QColor(COLORS["strong_focus"] if self.isSelected() else COLORS[tone])
        painter.setPen(QPen(color, 4 if self.taken or self.isSelected() else 2, Qt.PenStyle.SolidLine if self.end and self.sort != "aim" else Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(self.path())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(color))
        painter.drawPolygon(self.head)


class GraphView(QGraphicsView):
    """Drag a block to move it, drag from a dot on its right side to another block to join them, Delete removes the choice.

    Dragging over an empty place chooses every block it touches, Ctrl adds to the choice; the right or the middle button moves the drawing.
    """

    chosen = Signal(str)  # a block, or "" for none and for several
    joined = Signal(str, str, str)  # block, output, the block it leads to, "block.port" for one of several ("" removes the wire)
    linked = Signal(str, str, str, str)  # block, its value, the block that takes it, where; without a first block the wire is removed
    aimed = Signal(str, str, bool)  # block, the block it points to, on or off
    moved = Signal(dict)  # {block: (x, y)}
    removed = Signal(list)
    asked = Signal(str, float, float)  # "copy" or "paste" by the keys, "menu" by the right button; the place under the pointer
    dropped = Signal(str, float, float)  # a tool of the palette was dropped here
    loose = Signal(str, str, str, float, float)  # sort of the dot, block, its name: a wire that ends in the open

    def __init__(self) -> None:
        super().__init__()
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setMinimumSize(220, 260)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAcceptDrops(True)
        self.blocks: dict[str, Block] = {}
        self.wires: list[Wire] = []
        self._drawing: Wire | None = None
        self._quiet = False
        self._sweep: list[str] | None = None  # what was chosen before the mouse was pressed at an empty place
        self._pan: tuple[QPointF, bool] | None = None  # where the drawing is held, and whether it was moved
        self._scene.selectionChanged.connect(self._selection)

    def show_blocks(self, views: Sequence[BlockView], select: Sequence[str] = ()) -> None:
        self._quiet, self._drawing, self._sweep = True, None, None
        self.setBackgroundBrush(QColor(COLORS["field"]))
        self._scene.clear()
        self.blocks = {v.key: Block(v) for v in views}
        for block in self.blocks.values():
            self._scene.addItem(block)
        self.wires = []
        for b in self.blocks.values():
            for output, to in b.view.to.items():
                end, _, port = to.partition(".")
                if end in self.blocks:
                    self.wires.append(Wire("to", b, output, self.blocks[end], port))
            self.wires += [Wire("give", self.blocks[start], port, b, slot) for slot, (start, port) in b.view.links.items() if start in self.blocks]
            self.wires += [Wire("aim", b, "", self.blocks[end]) for end in b.view.aims or () if end in self.blocks]
        for wire in self.wires:
            self._scene.addItem(wire)
        for key in select:
            if key in self.blocks:
                self.blocks[key].setSelected(True)
        self._scene.setSceneRect(self._scene.itemsBoundingRect().adjusted(-400, -300, 400, 300))
        self._quiet = False

    def mark(self, busy: str, taken: Sequence[tuple[str, str]] = ()) -> None:
        """Where a run is, and the wires it took last."""
        for key, block in self.blocks.items():
            if block.busy != (key == busy):
                block.busy = key == busy
                block.update()
        for wire in self.wires:
            wire.taken = wire.sort == "to" and (wire.start.view.key, wire.output) in taken
            wire.update()

    def selected(self) -> str:
        """The one that is chosen; nothing when there are several."""
        found = self.selection()
        return found[0] if len(found) == 1 else ""

    def selection(self) -> list[str]:
        return [k for k, b in self.blocks.items() if b.isSelected()]

    def choose_all(self) -> None:
        self._quiet = True
        for block in self.blocks.values():
            block.setSelected(True)
        self._quiet = False
        self._selection()

    def _selection(self) -> None:
        if self._quiet or self._sweep is not None:  # while the mouse still moves nothing is built anew
            return
        self.chosen.emit(self.selected())

    def fit(self, least: float = 0.35) -> None:
        area = self._scene.itemsBoundingRect().adjusted(-30, -30, 30, 30)
        if self.blocks:
            self.fitInView(area, Qt.AspectRatioMode.KeepAspectRatio)
            scale = min(max(self.transform().m11(), least), 1.0)  # never too small to read
            if scale != self.transform().m11():
                self.resetTransform()
                self.scale(scale, scale)
                first = next((b for b in self.blocks.values() if b.view.first), next(iter(self.blocks.values())))
                self.centerOn(area.center() if scale == 1 else first.pos() + QPointF(0.4 * self.viewport().width() / scale, HEAD))

    def first_fit(self) -> None:
        self.fit(0.65)

    def zoom(self, factor: float) -> None:
        if 0.2 < self.transform().m11() * factor < 3:
            self.scale(factor, factor)

    def _block_at(self, point: QPointF) -> Block | None:
        return next((b for b in self.blocks.values() if QRectF(-14, -8, WIDTH + 24, b.height + 16).contains(b.mapFromScene(point))), None)

    # -- mouse and keys -----------------------------------------------------------------------------------------
    def wheelEvent(self, event: Any) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom(1.15 if event.angleDelta().y() > 0 else 1 / 1.15)
            event.accept()
        else:
            super().wheelEvent(event)

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            at = self.mapToScene(event.position().toPoint())
            block = self._block_at(at)
            dot = block.dot_at(block.mapFromScene(at)) if block else None
            if block and dot:
                self._drawing = Wire(dot[0], block, dot[1], None)
                self._drawing.loose = at
                self._drawing.lay()
                self._scene.addItem(self._drawing)
                return
            if self.itemAt(event.position().toPoint()) is None:
                self._sweep = self.selection()
        elif event.button() in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
            self._pan = event.position(), False
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: Any) -> None:
        if self._drawing is not None:
            self._drawing.loose = self.mapToScene(event.position().toPoint())
            self._drawing.lay()
            return
        if self._pan is not None:
            way = event.position() - self._pan[0]
            if self._pan[1] or way.manhattanLength() >= QApplication.startDragDistance():
                self._pan = event.position(), True
                self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                for bar, by in ((self.horizontalScrollBar(), way.x()), (self.verticalScrollBar(), way.y())):
                    bar.setValue(bar.value() - round(by))
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: Any) -> None:
        if self._drawing is not None:
            wire, self._drawing = self._drawing, None
            self._scene.removeItem(wire)
            at = self.mapToScene(event.position().toPoint())
            end = self._block_at(at)
            if end is not None and end is not wire.start:
                self._plugged(wire, end, end.mapFromScene(at))
            elif end is None and wire.sort != "aim" and (wire.loose - wire.start.pos() - wire.start.spot(wire.sort, wire.output)).manhattanLength() > 40:
                self.loose.emit(wire.sort, wire.start.view.key, wire.output, wire.loose.x(), wire.loose.y() - HEAD / 2)
            return
        if self._pan is not None and event.button() != Qt.MouseButton.LeftButton:
            moved_it, self._pan = self._pan[1], None
            self.viewport().unsetCursor()
            if event.button() == Qt.MouseButton.RightButton and not moved_it:
                at = self.mapToScene(event.position().toPoint())
                block = self._block_at(at)
                if block is not None and not block.isSelected():
                    self._scene.clearSelection()
                    block.setSelected(True)
                self.asked.emit("menu", at.x(), at.y())
            return
        super().mouseReleaseEvent(event)
        if self._sweep is not None and event.button() == Qt.MouseButton.LeftButton:
            for wire in self.wires:  # a wire is chosen only by a click on it
                wire.setSelected(False)
            before, self._sweep = self._sweep, None
            if self.selection() != before:
                self._selection()
        moved = {k: (b.x(), b.y()) for k, b in self.blocks.items() if (round(b.x()), round(b.y())) != (round(b.view.x), round(b.view.y))}
        for key, (x, y) in moved.items():
            self.blocks[key].view.x, self.blocks[key].view.y = x, y
        if moved:
            self.moved.emit(moved)

    def _plugged(self, wire: Wire, end: Block, at: QPointF) -> None:
        start, name, other = wire.start.view.key, wire.output, end.view.key
        if wire.sort == "give":
            self.linked.emit(start, name, other, end.line_at(at, "slot"))
        elif wire.sort == "slot":
            self.linked.emit(other, end.line_at(at, "give"), start, name)
        elif wire.sort == "aim":
            self.aimed.emit(start, other, True)
        else:
            slot = end.line_at(at, "slot")
            self.joined.emit(start, name, f"{other}.{slot.removeprefix('ports.')}" if slot.startswith("ports.") else other)

    def remove_selected(self) -> None:
        wire = next((w for w in self.wires if w.isSelected()), None)
        if wire is not None and wire.end is not None and wire.sort == "give":
            self.linked.emit("", "", wire.end.view.key, wire.slot)
        elif wire is not None and wire.end is not None and wire.sort == "aim":
            self.aimed.emit(wire.start.view.key, wire.end.view.key, False)
        elif wire is not None:
            self.joined.emit(wire.start.view.key, wire.output, "")
        elif self.selection():
            self.removed.emit(self.selection())

    def keyPressEvent(self, event: Any) -> None:
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.remove_selected()
        elif event.key() in (Qt.Key.Key_Plus, Qt.Key.Key_Equal, Qt.Key.Key_Minus):
            self.zoom(1 / 1.15 if event.key() == Qt.Key.Key_Minus else 1.15)
        elif event.matches(QKeySequence.StandardKey.SelectAll):
            self.choose_all()
        elif event.matches(QKeySequence.StandardKey.Copy) or event.matches(QKeySequence.StandardKey.Paste):
            at = self.pointer()
            self.asked.emit("copy" if event.matches(QKeySequence.StandardKey.Copy) else "paste", at.x(), at.y())
        else:
            super().keyPressEvent(event)

    def pointer(self) -> QPointF:
        """The place under the mouse, or the middle of what is shown when the mouse is somewhere else."""
        at, room = self.viewport().mapFromGlobal(QCursor.pos()), self.viewport().rect()
        return self.mapToScene(at if room.contains(at) else room.center())

    def contextMenuEvent(self, event: Any) -> None:
        """The menu opens when the right button is let go, for with the button held the drawing is moved."""
        if event.reason() == event.Reason.Keyboard:
            at = self.pointer()
            self.asked.emit("menu", at.x(), at.y())
        event.accept()

    # -- blocks from the list -----------------------------------------------------------------------------------------
    def dragEnterEvent(self, event: Any) -> None:
        if event.mimeData().hasText() and event.source() is not None:
            event.acceptProposedAction()

    def dragMoveEvent(self, event: Any) -> None:
        event.acceptProposedAction()

    def dropEvent(self, event: Any) -> None:
        at = self.mapToScene(event.position().toPoint())
        event.acceptProposedAction()
        self.dropped.emit(event.mimeData().text(), at.x() - WIDTH / 2, at.y() - HEAD / 2)
