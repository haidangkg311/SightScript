# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The grid of the tables and of the components: cells that show a result and are edited as they were typed."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QItemSelectionModel, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QKeySequence
from PySide6.QtWidgets import QStyledItemDelegate, QTableWidget, QTableWidgetItem

from .widgets import COLORS


class Cell(QTableWidgetItem):
    """Shows the result; editing shows what was typed."""

    def __init__(self, raw: str, shown: str) -> None:
        super().__init__()
        self.raw, self.shown, self.color = raw, shown, ""

    def data(self, role: int) -> Any:
        if role == Qt.ItemDataRole.EditRole:
            return self.raw
        if role == Qt.ItemDataRole.DisplayRole:
            return self.shown
        return super().data(role)

    def setData(self, role: int, value: Any) -> None:
        if role == Qt.ItemDataRole.EditRole:
            self.raw = str(value or "")
        super().setData(role, value)

    def put(self, raw: str, shown: str, tip: str, color: str, number: bool) -> None:
        """Changed in place: the table may be in the middle of handling this very cell."""
        self.raw, self.shown, self.color = raw, shown, color
        self.setToolTip(tip or raw)
        self.setForeground(QBrush(QColor(COLORS[color or "text"])))
        self.setTextAlignment((Qt.AlignmentFlag.AlignRight if number else Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter)


CELLS = "application/x-sightscript-cells"  # what was typed, beside the plain values that other programs take
KEYS = (("copy", QKeySequence.StandardKey.Copy), ("cut", QKeySequence.StandardKey.Cut), ("paste", QKeySequence.StandardKey.Paste), ("clear", QKeySequence.StandardKey.Delete),
        ("undo", QKeySequence.StandardKey.Undo), ("redo", QKeySequence.StandardKey.Redo))  # fmt: skip
UNDO_MOST = 100


class Grid(QTableWidget):
    """Works like other spreadsheets: a block is chosen with the mouse or Shift, then copied, pasted or cleared."""

    asked = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setSelectionMode(QTableWidget.SelectionMode.ContiguousSelection)

    def keyPressEvent(self, event: Any) -> None:
        for name, key in KEYS:
            if event.matches(key) or name == "redo" and event.keyCombination() == QKeySequence("Ctrl+Y")[0] or name == "clear" and event.key() == Qt.Key.Key_Backspace:
                self.asked.emit(name)
                return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.down()
            return
        super().keyPressEvent(event)

    def closeEditor(self, editor: Any, hint: Any) -> None:
        super().closeEditor(editor, hint)
        if hint == QStyledItemDelegate.EndEditHint.SubmitModelCache:  # the key Enter
            self.down()

    def down(self) -> None:
        self.setCurrentCell(min(self.currentRow() + 1, self.rowCount() - 1), self.currentColumn(), QItemSelectionModel.SelectionFlag.ClearAndSelect)

    def block(self) -> tuple[int, int, int, int]:
        """What is chosen: first column and row (from 0), columns, rows."""
        found = self.selectedRanges()
        if not found:
            return max(self.currentColumn(), 0), max(self.currentRow(), 0), 1, 1
        return found[0].leftColumn(), found[0].topRow(), found[0].columnCount(), found[0].rowCount()
