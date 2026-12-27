# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Teach: functions are drawn here and pictures are marked. Nothing is started from this page; see the page Run."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QTabWidget, QVBoxLayout, QWidget

from ..chooser import Chooser, function_options
from ..diagram import Diagram
from ..names import LocalNames
from ..pictures import PicturesTab
from ..programpage import ProgramPage
from ..widgets import button, label, row


class TeachPage(ProgramPage):
    key = "teach"

    def build_active(self) -> None:
        t = self.t
        new = (f"+ {t('fn.new')}", self.new_function)
        self.choice, self.names_of = (Chooser(self.ctx, t("fn.function"), lambda: function_options(self), "functions", new) for _ in range(2))
        for choice in (self.choice, self.names_of):
            choice.chosen.connect(self._function_chosen)
        self.diagram = Diagram(self, "", t("fn.first"))
        board = QWidget()
        inside = QVBoxLayout(board)
        inside.setContentsMargins(0, 6, 0, 0)
        inside.addLayout(row(label(t("fn.function"), wrap=False), self.choice, button(t("fn.new"), self.new_function, "primary"), button(t("fn.properties"), lambda: self.diagram.draw(""))))
        inside.addLayout(row(button(t("action.rename"), self.rename), button(t("action.copy"), self.copy), button(t("action.delete"), self.delete), button(t("window.opening"), self.add_opening)))
        inside.addWidget(self.diagram, 1)
        self.pictures = PicturesTab(self)
        self.tabs = QTabWidget()
        self.tabs.addTab(board, t("teach.tab_board"))
        self.tabs.addTab(self.pictures, t("teach.tab_pictures"))
        self.locals = LocalNames(self, lambda: self.diagram.draw())
        names = QWidget()
        around = QVBoxLayout(names)
        around.setContentsMargins(0, 6, 0, 0)
        around.addWidget(label(t("names.local_help"), "muted"))
        around.addLayout(row(label(t("fn.function"), wrap=False), self.names_of))
        around.addWidget(self.locals, 1)
        self.tabs.addTab(names, t("teach.tab_names"))
        self.tabs.currentChanged.connect(lambda _i: self.locals.load(self.diagram.key))
        self.box.addWidget(label(t("teach.help"), "muted"))
        self.box.addWidget(self.tabs, 1)
        self.show_function("")

    # -- functions -------------------------------------------------------------------------------------------
    def show_function(self, key: str) -> None:
        """Show this function, or the one shown before, or the first."""
        wanted = next((k for k in (key, self.diagram.key) if k in self.program.functions), next(iter(self.program.functions), ""))
        for choice in (self.choice, self.names_of):
            choice.set_value(wanted)
        if key and key == wanted:
            self.ctx.used("functions", key)
        self.diagram.show_drawing(wanted)
        self.locals.load(wanted)

    def show_box(self, _tab: str, function: str, node: str) -> None:
        self.tabs.setCurrentIndex(0)
        self.show_function(function)
        self.diagram.show_box(node)
        self.ensureWidgetVisible(self.diagram.view)

    def _function_chosen(self, key: str) -> None:
        self.show_function(key)

    def new_function(self) -> None:
        name, made = self.ctx.ask_text(self.t("fn.name"), ""), []
        if name is not None and self.change(lambda: made.append(self.program.add_function(name)), "message.saved"):
            self.show_function(made[0])

    def rename(self) -> None:
        key = self.diagram.key
        name = self.ctx.ask_text(self.t("fn.name"), self.program.function_name(key)) if key else None
        if name is not None and self.change(lambda: self.program.rename_function(key, name), "message.saved"):
            self.show_function(key)

    def copy(self) -> None:
        key, made = self.diagram.key, []
        name = self.ctx.ask_text(self.t("fn.name"), f"{self.program.function_name(key)}_2") if key else None
        if name is not None and self.change(lambda: made.append(self.program.copy_function(key, name)), "message.saved"):
            self.show_function(made[0])

    def delete(self) -> None:
        key = self.diagram.key
        if key and self.ctx.confirm(self.t("action.delete"), self.t("fn.delete", function=self.program.function_name(key))):
            if self.change(lambda: self.program.delete_function(key), "message.deleted"):
                self.show_function("")

    def add_opening(self) -> None:
        """Only when the owner asks for it. The pictures in it are empty; the owner chooses them."""
        word, made = self.t("window.opening_name"), []
        names, n = {f["name"].casefold() for f in self.program.functions.values()}, 1
        while (name := word if n == 1 else f"{word}_{n}").casefold() in names:
            n += 1
        if self.change(lambda: made.append(self.program.add_opening(name)), "window.opening_made"):
            self.show_function(made[0])
            self.tabs.setCurrentIndex(0)

    # -- while it is shown --------------------------------------------------------------------------------------
    def refresh(self) -> None:
        if self.active and self.pictures.windows.isVisible():
            self.pictures.windows.refresh()

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        if self.active and not self.ctx.live:
            self.show_function("")  # a run may have kept pictures
            self.pictures.fill()

    def hideEvent(self, event: Any) -> None:
        if self.active and not event.spontaneous():  # another page was opened
            self.pictures.end_capture()
        super().hideEvent(event)
