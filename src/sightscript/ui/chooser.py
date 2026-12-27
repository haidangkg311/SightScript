# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Choosing one of many functions or mains: a button that shows the present one, and a window with a search field and the ones used last on top."""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QEvent, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QGuiApplication
from PySide6.QtWidgets import QAbstractItemView, QDialog, QHeaderView, QLineEdit, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from ..i18n import Translator
from .widgets import COLORS, button, label, row

NEW = "+"  # the answer when something new is wanted
RECENT_MOST = 5
KEY = Qt.ItemDataRole.UserRole


@dataclass(frozen=True)
class Option:
    key: str
    name: str
    info: str = ""
    idle: bool = False  # nobody uses it: pale


def simple(text: str) -> str:
    """For searching: neither capitals nor accents matter, and "_" is a space. ``Đổi_hộp`` is found with "doi hop"."""
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D").replace("_", " "))
    return "".join(c for c in text if not unicodedata.combining(c)).casefold()


class ChooserDialog(QDialog):
    """It is closed only with ✕ or by choosing: a click beside it, a single click on a line or Esc change nothing."""

    def __init__(self, t: Translator, title: str, options: Sequence[Option], now: str, recent: Sequence[str], new: str, parent: QWidget | None) -> None:
        super().__init__(parent)
        self.t, self.options, self.now, self.chosen = t, list(options), now, ""
        self.recent = [k for k in recent if any(o.key == k for o in options)][:RECENT_MOST]
        self.setWindowTitle(title)
        self.setWindowModality(Qt.WindowModality.WindowModal)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("chooser.search"))
        self.search.setAccessibleName(t("chooser.search"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _s: self.fill())
        self.search.installEventFilter(self)
        self.list = QTreeWidget()
        self.list.setColumnCount(2)
        self.list.setHeaderHidden(True)
        self.list.setRootIsDecorated(False)
        self.list.setStyleSheet("QTreeWidget::item { padding: 5px 2px; }")  # easy to hit
        self.list.setAccessibleName(title)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.header().setStretchLastSection(False)
        self.list.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.list.header().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.list.itemDoubleClicked.connect(lambda _i, _c: self.choose())
        self.list.itemSelectionChanged.connect(lambda: self.b_choose.setEnabled(bool(self.key())))  # with the mouse a line becomes the current one before it is selected
        self.list.installEventFilter(self)
        self.none = label(t("chooser.none"), "muted")
        self.b_choose = button(t("chooser.choose"), self.choose, "primary")
        inside = QVBoxLayout(self)
        inside.addWidget(self.search)
        inside.addWidget(self.list, 1)
        inside.addWidget(self.none)
        tools = row(self.b_choose, *([button(new, lambda: self._take(NEW))] if new else []))
        inside.addLayout(tools)
        inside.addWidget(label(t("chooser.help"), "muted"))
        self.resize(500, min(520, QGuiApplication.primaryScreen().availableGeometry().height() // 2 + 60))
        self.fill()
        self.search.setFocus()

    def fill(self) -> None:
        """The ones used last on top while nothing is searched for; the present one is chosen."""
        words = simple(self.search.text()).split()
        found = [o for o in self.options if all(w in simple(f"{o.name} {o.info}") for w in words)]
        by_key = {o.key: o for o in found}
        last = [by_key[k] for k in self.recent if k in by_key] if not words and len(self.options) > RECENT_MOST else []
        self.list.clear()
        if last:
            self._head(self.t("chooser.recent"))
            for o in last:
                self._line(o)
        if last or words:
            self._head(self.t("chooser.found" if words else "chooser.all", count=len(found)))
        for o in found:
            self._line(o)
        self.none.setVisible(not found)
        lines = [i for i in (self.list.topLevelItem(n) for n in range(self.list.topLevelItemCount())) if i.data(0, KEY) is not None]
        wanted = next((i for i in lines if i.data(0, KEY) == self.now and not words), lines[0] if lines else None)
        if wanted is not None:
            self.list.setCurrentItem(wanted)
        self.b_choose.setEnabled(bool(lines))

    def _head(self, text: str) -> None:
        item = QTreeWidgetItem([text, ""])
        item.setFlags(Qt.ItemFlag.ItemIsEnabled)
        item.setForeground(0, QBrush(QColor(COLORS["muted"])))
        font = QFont(self.list.font())
        font.setBold(True)
        item.setFont(0, font)
        self.list.addTopLevelItem(item)

    def _line(self, o: Option) -> None:
        item = QTreeWidgetItem([("● " if o.key == self.now else "   ") + o.name, o.info])
        item.setData(0, KEY, o.key)
        item.setToolTip(0, o.name)
        item.setToolTip(1, o.info)
        item.setForeground(1, QBrush(QColor(COLORS["muted"])))
        if o.idle:
            item.setForeground(0, QBrush(QColor(COLORS["muted"])))
        self.list.addTopLevelItem(item)

    def key(self) -> str | None:
        item = self.list.currentItem()
        return item.data(0, KEY) if item is not None and item.isSelected() else None  # type: ignore[no-any-return]

    def choose(self) -> None:
        key = self.key()
        if key is not None:
            self._take(key)

    def _take(self, key: str) -> None:
        self.chosen = key
        self.accept()

    def step(self, by: int) -> None:
        """Up and down, past the headings, also while something is typed."""
        at, count = self.list.indexOfTopLevelItem(self.list.currentItem()) if self.list.currentItem() else -1, self.list.topLevelItemCount()
        at += by
        while 0 <= at < count:
            item = self.list.topLevelItem(at)
            if item.data(0, KEY) is not None:
                self.list.setCurrentItem(item)
                return
            at += by

    def eventFilter(self, watched: Any, event: Any) -> bool:
        if event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                self.step(-1 if event.key() == Qt.Key.Key_Up else 1)
                return True
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.choose()
                return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event: Any) -> None:
        if event.key() == Qt.Key.Key_Escape:  # a slip must not close it
            event.accept()
            return
        super().keyPressEvent(event)


class Chooser(QPushButton):
    """Shows the present one; a click opens the window above."""

    chosen = Signal(str)

    def __init__(self, ctx: Any, title: str, options: Callable[[], Sequence[Option]], kind: str = "", new: tuple[str, Callable[[], Any]] | None = None) -> None:
        super().__init__()
        self.ctx, self.title, self.options, self.kind, self.new = ctx, title, options, kind, new
        self._key = ""
        self.setObjectName("chooser")
        self.setMinimumWidth(110)
        self.clicked.connect(lambda _=False: self.ask())

    def value(self) -> str:
        return self._key

    def set_value(self, key: str) -> None:
        self._key = key
        name = next((o.name for o in self.options() if o.key == key), "")
        self.setText(f"{(name if len(name) <= 28 else name[:27] + '…') or '–'}  ▾".replace("&", "&&"))
        self.setToolTip(name)
        self.setAccessibleName(f"{self.title}: {name}")

    def ask(self) -> None:
        options = self.options()
        key = self.ctx.ask_option(self.title, options, self._key, self.ctx.recent(self.kind) if self.kind else [], self.new[0] if self.new else "")
        if key is None:
            return
        if key == NEW and self.new:
            self.new[1]()
        elif key != self._key:
            self.chosen.emit(key)


# -- what there is to choose from ---------------------------------------------------------------------------------------------
def function_options(page: Any, fits: Callable[[str, dict[str, Any]], bool] = lambda _k, _f: True) -> list[Option]:
    t, program, out = page.t, page.program, []
    for key, f in program.functions.items():
        if fits(key, f):
            mains = program.mains_using(key)
            where = ", ".join(mains[:2]) + (" …" if len(mains) > 2 else "") if mains else t("chooser.unused")
            words = [*([t("fn.watch_short")] if f["kind"] == "watch" else []), t("chooser.boxes", count=len(f["nodes"])), where]
            out.append(Option(key, f["name"], " · ".join(words), not mains))
    return out


def main_options(page: Any) -> list[Option]:
    t = page.t
    return [Option(k, tab["name"], f"{t('chooser.boxes', count=len(tab['nodes']))} · {t('run.mode_' + tab['mode'])}") for k, tab in page.program.tabs.items()]


def newest(ctx: Any, program: Any) -> list[str]:
    """The functions that have a button beside the drawing of main: all while they are few, else the ones used last."""
    if len(program.functions) <= RECENT_MOST:
        return list(program.functions)
    keys = [k for k in ctx.recent("functions") if k in program.functions]
    return (keys + [k for k in program.functions if k not in keys])[:RECENT_MOST]

