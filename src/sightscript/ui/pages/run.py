# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Run: main. Only what is called from here happens; the functions themselves are drawn on the page Teach."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtWidgets import QHBoxLayout, QTabWidget, QVBoxLayout, QWidget

from ...training.program import MAIN
from ..chooser import Chooser, main_options
from ..diagram import Diagram
from ..names import GlobalNames
from ..programpage import ProgramPage
from ..runcard import RunCard
from ..widgets import button, label, row


class RunPage(ProgramPage):
    key = "run"

    def build_active(self) -> None:
        t = self.t
        self.live = RunCard(self)
        self.diagram = Diagram(self, MAIN, t("run.hint"))
        self.live.moved.connect(self._moved)
        self.live.moved.connect(self._values)
        self.diagram.only.connect(self.live.start)
        self.box.addWidget(label(t("run.help"), "muted"))
        self.mains = Chooser(self.ctx, t("tab.tabs"), lambda: main_options(self), "mains", (f"+ {t('tab.add')}", self.add))
        self.mains.chosen.connect(self._open)
        self.acts = {k: button(t(f"tab.{k}"), fn, "compact", t(f"tab.{k}_tip")) for k, fn in (("add", self.add), ("copy", self.copy), ("rename", self.rename), ("delete", self.delete))}
        line = QHBoxLayout()
        line.addWidget(label(t("tab.tabs"), wrap=False))
        line.addWidget(self.mains)
        line.addStretch(1)
        for act in self.acts.values():
            line.addWidget(act)
        self.box.addLayout(line)
        self.box.addWidget(self.live)
        self.box.addWidget(self.diagram, 1)
        log = QWidget()
        inside = QVBoxLayout(log)
        inside.setContentsMargins(0, 6, 0, 0)
        inside.addWidget(self.live.log)
        inside.addLayout(row(button(t("run.copy_log"), self.live.copy_log)))
        self.names = GlobalNames(self, lambda: self.diagram.draw(), own=True)
        self.below = QTabWidget()
        self.below.addTab(log, t("run.log"))
        self.below.addTab(self.names, t("run.names"))
        self.below.currentChanged.connect(lambda _i: self.names.load())
        self.box.addWidget(self.below)
        self._fill()
        self.diagram.show_drawing(MAIN)

    # -- tabs: each is a main of its own; one of them is open, and only that one is started -----------------------------
    def _fill(self) -> None:
        self.mains.set_value(self.program.data["tab"])
        self.acts["delete"].setEnabled(len(self.program.tabs) > 1)

    def _to(self, fn: Callable[[], Any], ok: str = "") -> None:
        """After a change of the tabs the open one is shown; a refused change leaves the bar as it was."""
        good = self.change(fn, ok)
        self._fill()
        if good:
            self.live.load()
            self.ctx.used("mains", self.program.data["tab"])
            self.diagram.show_drawing(MAIN)
            self.names.load()

    def _open(self, key: str) -> None:
        if key != self.program.data["tab"]:
            self._to(lambda: self.program.open_tab(key))

    def show_box(self, tab: str, _function: str, node: str) -> None:
        if tab != self.program.data["tab"]:
            self._to(lambda: self.program.open_tab(tab))
        if tab == self.program.data["tab"]:  # refused while something runs
            self.diagram.show_box(node)
            self.ensureWidgetVisible(self.diagram.view)

    def _named(self, action: str, name: str, fn: Callable[[str], Any]) -> None:
        given = self.ctx.ask_text(self.t(f"tab.{action}_name"), name)
        if given is not None:
            self._to(lambda: fn(given), "message.saved")

    def add(self) -> None:
        self._named("add", "", self.program.add_tab)

    def copy(self) -> None:
        key = self.program.data["tab"]
        self._named("add", self.t("tab.copy_of", name=self.program.main["name"]), lambda name: self.program.add_tab(name, key))

    def rename(self) -> None:
        key = self.program.data["tab"]
        given = self.ctx.ask_text(self.t("tab.rename_name"), self.program.main["name"])
        if given is not None and self.change(lambda: self.program.rename_tab(key, given), "message.saved"):
            self._fill()

    def delete(self) -> None:
        key = self.program.data["tab"]
        if self.ctx.confirm(self.t("tab.delete"), self.t("tab.delete_ask", name=self.program.main["name"], boxes=len(self.program.main["nodes"]))):
            self._to(lambda: self.program.delete_tab(key), "message.deleted")

    def _values(self) -> None:
        if self.below.currentIndex():
            self.names.load()

    def _moved(self) -> None:
        run = self.live.run
        if run is None:
            self.diagram.draw()  # pictures may have been kept
            return
        main = next((c.at for c in run.stack if c.function == MAIN), "")
        self.diagram.mark(main, [(node, port) for function, node, port in run.wires if function == MAIN][-1:])

    def stop_run(self) -> None:
        if self.active:
            self.live.stop()

    def end_run(self) -> None:
        if self.active:
            self.live.leave()

    def refresh(self) -> None:
        if self.active and not self.ctx.live:
            self.live.sync()
            self._values()

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        if self.active and not self.ctx.live:
            self._fill()
            self.diagram.fill_tools()
            self.diagram.draw()  # functions or pictures may have changed on the other page
