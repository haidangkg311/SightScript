# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Starts, shows and stops main."""

from __future__ import annotations

import copy
import math
import platform
from datetime import datetime
from time import monotonic
from typing import Any

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QApplication, QCheckBox, QLabel, QPlainTextEdit

from .. import __version__
from ..backends.frames import CaptureError
from ..domain.clock import iso
from ..domain.errors import DomainError
from ..training import run as engine
from ..training.program import MAIN
from ..training.sight import Sight, adjust
from .programpage import ProgramPage, Variables
from .runbar import RunBar
from .sightview import SightView
from .widgets import Card, Choice, button, label, row, spin, tone

TICK_MS = 400  # a full-size window takes noticeable time to copy
LIMITS = {"minutes": (1, 1440), "actions": (1, 100_000), "errors": (1, 999), "rest": (0, 86_400)}
ONLY_FOR = {"once": ("minutes", "actions"), "endless": ("errors", "rest")}


class RunCard(Card):
    moved = Signal()  # after every step, and once at the end

    def __init__(self, page: ProgramPage) -> None:
        super().__init__()
        self.page, self.ctx, self.t = page, page.ctx, page.t
        self.run: engine.ProgramRun | None = None
        t, data = self.t, page.program.main
        self.mode = Choice([(k, t(f"run.mode_{k}")) for k in ("once", "endless")], data["mode"])
        self.mode.setAccessibleName(t("run.mode"))
        self.mode.currentIndexChanged.connect(lambda _i: self._limit("mode", self.mode.value()))
        self.limits, self.names = {}, {}
        for key, (low, high) in LIMITS.items():
            box = self.limits[key] = spin(low, high, data[key])
            box.setAccessibleName(t(f"run.{key}"))
            box.valueChanged.connect(lambda n, key=key: self._limit(key, n))
            self.names[key] = label(t(f"run.{key}"), wrap=False)
        self.behind = QCheckBox(t("run.behind"))
        self.behind.toggled.connect(lambda on: page.store.set_setting("windows.behind", on))
        self.b_run = button(t("run.start"), self.start, "primary")
        self.b_check = button(t("run.check"), self.check)
        self.note: QLabel = label("")
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setTabChangesFocus(True)
        self.log.setAccessibleName(t("run.log"))
        self.log.setMinimumHeight(220)
        self.sight = self.sight_view()  # on the page; the bar has one of its own
        self.sight.hide()
        store = page.store
        self.bar = RunBar(self.stop, t("run.stop"), t("common.close"), self.sight_view(), lambda on: store.set_setting("ui.sight", on), store.setting("ui.sight"), t("sight.fold"),
                          store.setting("ui.sight_at"), lambda at: store.set_setting("ui.sight_at", at), (t("sight.drag"), t("sight.back"), t("sight.close")))  # fmt: skip
        self.bar.closed.connect(self._panel_closed)
        self.b_panel = button(t("sight.open"), self.switch_panel, tip=t("sight.open_tip"))
        self.on_top = QTimer(self)
        self.on_top.setInterval(500)
        self.on_top.timeout.connect(self._keep_on_top)
        self.on_top.start()
        self.hidden_for = False  # a picture is being taken
        self.ctx.aside = self.aside
        if store.setting("ui.panel"):
            QTimer.singleShot(0, self, self._panel)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.since, self.last = 0.0, ""
        self._filling = False
        if page.source.desk is None:
            self.b_run.setEnabled(False)
            self.b_run.setToolTip(t("window.only_windows"))
        self.add(row(self.b_run, self.b_check, self.mode, self.b_panel), row(*(w for k in LIMITS for w in (self.names[k], self.limits[k]))), self.behind, self.note, self.sight)
        self.sync()

    @property
    def program(self) -> Any:
        return self.page.program

    def sync(self) -> None:
        self._filling = True
        mode = self.program.main["mode"]
        self.mode.set_value(mode)
        for key, box in self.limits.items():
            box.setVisible(key in ONLY_FOR[mode])
            self.names[key].setVisible(key in ONLY_FOR[mode])
        self.behind.setChecked(self.page.store.setting("windows.behind"))
        self._filling = False

    def load(self) -> None:
        """Another tab was opened: it has its own numbers."""
        self._filling = True
        for key, box in self.limits.items():
            box.setValue(self.program.main[key])
        self._filling = False
        self.note.setText("")
        self.sync()

    def _limit(self, name: str, value: Any) -> None:
        if not self._filling:
            self.page.change(lambda: self.program.main.update({name: value}))
            self.sync()

    def check(self, only: str = "") -> bool:
        """What a run still lacks, and what the owner may have forgotten."""
        program, t = self.program, self.t
        found = program.faults(stored=Variables(self.page.store), only=only, windows=self.ctx.windows.chosen() if self.page.source.api else None)
        lines, tab = self.page.problem_lines(list(found)), program.data["tab"]
        spots = [(tab, *at) for at in found.values()] + [None] * (len(lines) - len(found))
        title = t("notice.check", main=program.main["name"], count=len(lines)) if lines else t("notice.solved")
        self.ctx.report("check", title, list(zip(lines, spots, strict=True)))
        self.note.setText("\n".join(lines or [t("run.ready")] + self.reminders()))
        tone(self.note, "bad" if lines else "ok")
        return not found

    def reminders(self) -> list[str]:
        program, t, out = self.program, self.t, []
        for n in program.reached(MAIN):
            box = program.drawing(MAIN)["nodes"][n]
            fn = program.functions.get(box.get("function", ""), {"outputs": []})
            free = [name for name in fn["outputs"] if not box.get("outs", {}).get(name) and not program.taken(MAIN, n, name)] if box["kind"] == "call" else []
            if free:
                out.append("• " + t("run.free_outputs", function=fn["name"], names=", ".join(free)))
        idle = [f["name"] for k, f in program.functions.items() if f["kind"] == "watch" and not program.called(k)]
        return out + (["• " + t("run.idle_watches", names=", ".join(idle))] if idle else [])

    def start(self, only: str = "") -> None:
        t, page, data = self.t, self.page, self.program.main
        if self.run is not None:
            self.stop()
            return
        if self.ctx.live:
            self.ctx.notify(t.code("RUN_ACTIVE"), True)
            return
        if not self.check(only):
            return
        endless = data["mode"] == "endless" and not only
        text = t("run.confirm_endless", errors=data["errors"]) if endless else t("run.confirm_once", minutes=data["minutes"], actions=data["actions"])
        if not self.ctx.confirm(f"{t('run.start')}: {data['name']}", text):
            return

        def go() -> None:
            source = page.source
            desk = source.desk
            if desk is not None:
                desk.ignore = {int(self.bar.winId())}
            behind = desk is not None and self.behind.isChecked()
            reads = any(m["kind"] == "area" for m in self.program.marks.values())
            self.run = engine.ProgramRun(source, self.program, page.store.audit, page.engine() if reads else None, stamp=lambda: iso(page.store.clock.now_utc()),
                                         behind=behind, memory=Variables(page.store), only=only)  # fmt: skip
            self.run.seen = self.ctx.seen
            self.bar.shut = False
            self.ctx.live = True
            self.b_run.setText(t("run.stop"))
            self.bar.setStyleSheet(page.window().styleSheet())
            self.log.clear()
            self.since, self.last = monotonic(), ""
            self.bar.sight.empty()
            self.sight.hide()
            self.write(f"SightScript {__version__} · {datetime.now():%d/%m/%Y %H:%M} · {platform.system()} {platform.release()} · {data['name']} · {t('run.log_behind', on=t('common.yes' if behind else 'common.no'))}")
            self.timer.start(TICK_MS)
            self._show(self.run)

        self.ctx.run(go)

    # -- why something is not recognized ----------------------------------------------------------------------------
    def sight_view(self, sights: list[Sight] | None = None) -> SightView:
        view = SightView(self.t, lambda ref: self.page.pixmap(ref), lambda ref: self.program.title(ref), self.adjust)
        if sights:
            view.show_sights(sights)
        return view

    def adjust(self, sight: Sight, what: str) -> None:
        """The only change that is allowed during a run: it is made between two steps, and concerns this one picture."""
        program, t = self.program, self.t
        before = copy.deepcopy(program.marks.get(sight.mark))

        def go() -> None:
            if before is None:
                raise DomainError("FLOW_ITEM_MISSING")
            try:
                adjust(program, sight, what)
                program.save()
            except Exception:
                program.marks[sight.mark] = before
                raise

        if self.ctx.run(go):
            text = t(f"sight.done_{what}", image=program.title(sight.mark), percent=program.marks[sight.mark].get("match") or "")
            self.ctx.notify(text, False)
            if self.run is not None:
                self.run.look_again()
                self.write(text)

    def _show_sights(self, sights: list[Sight]) -> None:
        """What was shown last stays while the run is busy with something else, so that it can be read."""
        if sights:
            for view in (self.sight, self.bar.sight):
                view.show_sights(sights)
            self.sight.setVisible(True)

    # -- the log ------------------------------------------------------------------------------------------------
    def write(self, text: str) -> None:
        minutes, seconds = divmod(int(monotonic() - self.since), 60)
        self.log.appendPlainText(f"{minutes}:{seconds:02d}  {text}")
        if self.log.document().blockCount() > 6000:  # an endless run must not fill the memory
            self.log.setPlainText("\n".join(self.log.toPlainText().split("\n")[-4000:]))

    def _news(self, run: engine.ProgramRun) -> None:
        t = self.t
        for kind, facts in run.news:
            words = dict(facts)
            if "why" in words:
                words["why"] = t.code(words["why"]) + (f": {words['detail']}" if words["detail"] else "")
            if kind == "sent":
                spots = " → ".join(f"{x:.0%}, {y:.0%}" for x, y in words["spots"])
                result = f"{t.code(words['refusal'])} [{words['refusal']}]" if words["refusal"] else t("run.sent_ok") + (t("run.alike", score=words["score"]) if words["score"] is not None else "")
                self.write(f"   {t(f'box.{words["what"]}')} {words['image']} ({spots}): {result}" if spots else f"   {t(f'box.{words["what"]}')}: {result}")
                continue
            self.write(t(f"news.{kind}", **words))
        run.news.clear()

    # -- the panel, also without a run ------------------------------------------------------------------------------
    @property
    def panel_on(self) -> bool:
        """Whether there is a panel, also when it lies outside the screen or steps aside for a moment."""
        return self.bar.kept or self.bar.isVisible() or self.run is not None and not self.bar.shut

    def switch_panel(self) -> None:
        """The button opens it, and closes it wherever it is."""
        if self.panel_on:
            self.bar.close_panel()
        else:
            self.page.store.set_setting("ui.panel", True)
            self._panel()
        self._name_panel()

    def _name_panel(self) -> None:
        text = self.t("sight.off" if self.panel_on else "sight.open")
        if self.b_panel.text() != text:
            self.b_panel.setText(text)
            self.b_panel.setToolTip(self.t("sight.close" if self.panel_on else "sight.open_tip"))

    def _panel_closed(self) -> None:
        self.page.store.set_setting("ui.panel", False)
        self._name_panel()

    def _panel(self) -> None:
        self.bar.setStyleSheet(self.page.window().styleSheet())
        if self.run is None:
            self.bar.sight.empty()
        self.bar.open_panel(self.t("sight.idle_head"), self.t("sight.idle"))
        if self.run is not None:
            self._show(self.run)
        self._keep_on_top()

    def _keep_on_top(self) -> None:
        """A program may put itself on top as well; the newest one lies above."""
        self._name_panel()
        desk = self.page.source.desk
        if desk is not None and self.bar.isVisible():
            desk.keep_on_top(int(self.bar.winId()))

    def aside(self, on: bool) -> None:
        """While a picture of a window is taken, nothing of this application may lie on it."""
        if on and self.bar.isVisible():
            self.hidden_for = True
            self.bar.hide()
        elif not on and self.hidden_for:
            self.hidden_for = False
            self.bar.show()

    def leave(self) -> None:
        """The page goes away: the application is closed, or built anew in another language."""
        self.end()
        self.on_top.stop()
        self.bar.hide()
        self.bar.deleteLater()

    def _show(self, run: engine.ProgramRun) -> None:
        t, data = self.t, self.program.main
        self._news(run)
        text, head = t(f"run.phase_{run.phase}"), run.where()
        sights, left = run.sights(), run.left()
        what = self.program.title(sights[0].mark) if sights else ""
        said = text  # without the seconds, so that the log gets it once
        waiting = " · ".join(name + (" …" if left is None else f" {left:.0f} s" if left > 0 else " ✓") for name, left in run.timers()) if run.phase == "wait" else ""
        if said != self.last and run.phase in ("front", "minimized", "dark", "busy"):
            self.write(text)
        self.last = said
        if waiting:
            text += f": {waiting}"
        elif left is not None:  # what it waits for, for how long still, and what happens then
            text = t(f"run.left_{run.phase}" if run.phase in ("delay", "look", "act", "read", "check") and what else "run.left", text=text, image=what, seconds=math.ceil(left))
        count = t("run.bar", actions=run.actions) + (f" · {t('run.lap', lap=run.lap)}" if run.endless else "")
        watching = [self.program.function_name(k) for k in run.watches]
        self.note.setText("\n".join([head, text, count, *([t("run.watching", names=", ".join(watching))] if watching else [])]))
        tone(self.note, "info")
        self.bar.update_run(head, f"{text}\n{count}", 1.0 if run.endless else max(0.0, (run.until - monotonic()) / (60 * data["minutes"])))
        self._show_sights(sights)
        rects = {}
        for key in run.source.keys():
            try:
                window = run.source.part(key).selector.find()
            except CaptureError:
                continue
            if not window.minimized:
                rects[key] = window.client_rect
        now = rects.pop(run.window, None)
        self.bar.follow(now, self.program.places(run.window), list(rects.values()))
        self.moved.emit()

    # -- one step and the end ---------------------------------------------------------------------------------------
    def _tick(self) -> None:
        run = self.run
        if run is None or self.bar.held is not None:  # no press while the owner drags the bar
            return
        try:
            end = run.step()
        except OSError as exc:  # the disk is full or the folder is gone
            end = engine.End("FLOW_DISK", run.where(), str(exc.strerror or ""), run.actions)
        if end is not None:
            self._ended(run, end)
            return
        self._show(run)
        if run.asking:
            self.timer.stop()  # nothing is pressed meanwhile
            kind, text = run.asking
            question = self.t("run.ask_costly", image=self.program.title(text)) if kind == "costly" else text or self.t("run.ask_go_on")
            QApplication.beep()
            QApplication.alert(self.page.window())
            yes = self.ctx.confirm(self.t("run.start"), question)
            if self.run is run:  # not stopped while the question was open
                run.answer(yes)
                self.timer.start(TICK_MS)

    def _ended(self, run: engine.ProgramRun, end: engine.End) -> None:
        t, good = self.t, end.code in ("RUN_DONE", "RUN_STOPPED") or bool(run.only and end.code == "FLOW_TIME")
        kept = any(kind == "kept" for kind, _ in run.news)
        self._news(run)
        detail = t.code(end.text) if end.code in ("RUN_ERROR", "RUN_ERRORS") else end.text
        text = t.code(end.code) + (f": {detail}" if detail else "")
        report = t("run.report", where=end.where, actions=end.actions)
        self.write(f"{text} [{end.code}{f' · {end.text}' if detail != end.text else ''}]")
        self.write(report)
        self.end(bar=False)
        self.note.setText("\n".join([text, report, *([t("run.kept")] if kept else [])]))
        tone(self.note, "ok" if good else "bad")
        self.bar.finish(f"{t('run.start')}: {self.program.main['name']}" if good else end.where, t.code(end.code) if good else detail if end.code in ("RUN_ERROR", "RUN_ERRORS") and detail else text, good)  # where, and why
        if good:
            self.ctx.notify(t.code(end.code), False)
        else:
            self._show_sights(end.sights)
            self.ctx.report(f"run {text} {end.where}", t("notice.run", main=self.program.main["name"]), [(f"{text}\n{end.where}", (self.program.data["tab"], *end.at) if end.at else None)],
                            (lambda: self.sight_view(end.sights)) if end.sights else None)  # fmt: skip
        QApplication.beep()
        QApplication.alert(self.page.window())

    def stop(self) -> None:
        run = self.run
        if run is None:
            return
        self._news(run)
        self.write(self.t("run.stopped"))
        self.page.store.audit("FLOW_FINISHED", "INFO", result="CANCELLED", actions=run.actions)
        self.end()
        self.note.setText(self.t("run.stopped"))
        tone(self.note, "info")

    def end(self, bar: bool = True) -> None:
        self.timer.stop()
        if bar:
            self.bar.dismiss(self.t("sight.idle_head"), self.t("sight.idle"))
        self.b_run.setText(self.t("run.start"))
        if self.run is not None:
            self.run, self.ctx.live = None, False
            self.moved.emit()

    def copy_log(self) -> None:
        QApplication.clipboard().setText(self.log.toPlainText())
        self.ctx.notify(self.t("run.log_copied"), False)


