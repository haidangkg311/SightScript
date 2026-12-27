# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Desktop shell: navigation, status strip, mode and language switching."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from threading import Thread
from typing import Any

from PySide6.QtCore import QLocale, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QListWidget, QMainWindow, QMessageBox, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from .. import update
from ..backends.windows import shortcut
from ..domain.errors import DomainError
from ..i18n import LANGUAGES, Translator
from ..paths import DataPaths, Preferences
from ..runtime import open_runtime
from ..training.program import MAIN
from . import appicon
from .context import Context
from .notices import Notices, Spot
from .pages.base import Page
from .pages.entries import ListPage
from .pages.logs import LogPage
from .pages.run import RunPage
from .pages.settings import SettingsPage
from .pages.tables import TablesPage
from .pages.teach import TeachPage
from .widgets import Choice, button, control_palette, label, palette, set_theme, tone
from .windowbox import state_of

PAGES: tuple[type[Page], ...] = (TablesPage, RunPage, TeachPage, ListPage, LogPage, SettingsPage)


class MainWindow(QMainWindow):
    downloaded = Signal(object)  # sent by the update thread

    def __init__(self, paths: DataPaths, language: str | None = None) -> None:
        super().__init__()
        self.paths = paths
        paths.ensure()
        self.prefs = Preferences(paths.preferences)
        if language:
            self.prefs.set("language", language)
        self.t = Translator(self.prefs.get("language"))
        self.ctx = Context(paths, self.prefs, self.t, open_runtime(paths))
        self.ctx.window, self.ctx.notify, self.ctx.changed = self, self.notify, self.refresh
        self.ctx.report = self.report
        self.notices = Notices(self, self.t, self.go_to_box, lambda: self.notify(self.t("notice.copied"), False))
        self.pages: dict[str, Page] = {}
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.refresh)
        self.restart_notice: str | None = None  # not None: start again after this window has closed
        self.updating = False
        self.started_from = update.source_state(update.checkout())
        self.downloaded.connect(self._downloaded)
        self._apply_theme()
        self.resize(1360, 860)
        self.setMinimumSize(960, 600)
        self.build(0)
        self.timer.start()

    # -- language and colours -------------------------------------------------------------
    def set_language(self, language: str) -> None:
        if language == self.t.language:
            return
        self.prefs.set("language", language)
        self.t = Translator(language)
        self.ctx.t = self.t
        self._rebuild()

    def _rebuild(self) -> None:
        self.build(self.nav.currentRow())

    def _apply_theme(self) -> None:
        theme, qt = self.prefs.get("theme"), QApplication.instance()
        sheet = set_theme(theme)
        if qt.property("theme") != theme:  # restyling visits every widget
            if QApplication.style().objectName() != "fusion":
                QApplication.setStyle("Fusion")
            QApplication.setPalette(palette())
            for control in ("QCheckBox", "QComboBox", "QSpinBox", "QDoubleSpinBox"):
                QApplication.setPalette(control_palette(), control)
            qt.setProperty("theme", theme)
        self.setStyleSheet(sheet)

    def set_theme(self, theme: str) -> None:
        if theme != self.prefs.get("theme"):
            self.prefs.set("theme", theme)
            self._apply_theme()
            self._rebuild()

    # -- update and restart -----------------------------------------------------------
    def reload(self, notice: str = "RELOADED") -> None:
        """Close and start again with the program files as they are now. Everything is already saved."""
        if self.updating:
            self.notify(self.t("message.updating"), False)
            return
        if self.ctx.live and not self.ctx.confirm(self.t("action.app_reload"), self.t("message.confirm_reload")):
            return
        self.restart_notice = notice
        if not self.close():
            self.restart_notice = None

    def update_app(self) -> None:
        """Download the newest version from the owner's repository and start again if there is one."""
        if self.updating:
            return
        self.updating = True
        self.b_update.setEnabled(False)
        self.notify(self.t("message.updating"), False)
        Thread(target=lambda: self.downloaded.emit(update.download(update.checkout(), update.find_git())), daemon=True).start()

    def _downloaded(self, result: update.UpdateResult) -> None:
        self.updating = False
        self.b_update.setEnabled(True)
        if result.code == "UPDATED":
            self.reload("UPDATED")
        elif result.code == "UP_TO_DATE" and update.source_state(update.checkout()) != self.started_from:
            self.reload("UPDATED")  # the files were already renewed, only the running program is old
        else:
            self.notify(self.t.code(result.code) + (f" ({result.detail})" if result.detail else ""), result.code != "UP_TO_DATE")

    # -- layout -----------------------------------------------------------------------
    def build(self, index: int) -> None:
        t = self.t
        locale = QLocale(QLocale.Language.Vietnamese if t.language == "vi" else QLocale.Language.English)
        QLocale.setDefault(locale)
        self.setLocale(locale)
        self.setWindowTitle(t("app.title"))
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        strip = QFrame()
        strip.setObjectName("strip")
        bar = QHBoxLayout(strip)
        bar.setContentsMargins(12, 8, 12, 8)
        bar.setSpacing(16)
        self.banner = label(t("strip.idle"), "realBanner", wrap=False)
        self.clock, self.client = (label("", wrap=False) for _ in range(2))
        self.client.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)  # gives way first
        self.clock.setMinimumWidth(1)  # and this one next
        self.language = Choice(list(LANGUAGES.items()), t.language)
        self.language.setAccessibleName(t("settings.language"))
        self.language.currentIndexChanged.connect(lambda _i: QTimer.singleShot(0, lambda: self.set_language(self.language.value())))
        self.emergency = button(t("action.emergency_stop"), self.emergency_stop, "danger", t("tip.emergency"))
        self.b_reload = button(t("action.app_reload"), self.reload, "", t("tip.reload"))
        self.b_update = button(t("action.app_update"), self.update_app, "", t("tip.update"))
        self.b_update.setEnabled(not self.updating)
        for w in (self.banner, self.clock, self.client):
            bar.addWidget(w)
        bar.setStretchFactor(self.client, 1)
        bar.addWidget(self.language)
        bar.addWidget(self.emergency)
        outer.addWidget(strip)
        middle = QHBoxLayout()
        middle.setSpacing(0)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setAccessibleName(t("app.navigation"))
        self.nav.addItems([t(f"nav.{p.key}") for p in PAGES])
        self.stack = QStackedWidget()
        self._end_runs()
        self.pages = {}
        for cls in PAGES:
            page = cls(self.ctx)
            self.pages[cls.key] = page
            self.stack.addWidget(page)
        self.nav.currentRowChanged.connect(self._switch)
        side = QFrame()
        side.setObjectName("side")
        below = QVBoxLayout(side)
        below.setContentsMargins(0, 0, 0, 8)
        below.addWidget(self.nav, 1)
        tools = QHBoxLayout()
        tools.setContentsMargins(8, 0, 8, 0)
        tools.addWidget(self.b_reload)
        tools.addWidget(self.b_update)
        below.addLayout(tools)
        middle.addWidget(side)
        middle.addWidget(self.stack, 1)
        outer.addLayout(middle, 1)
        self.setCentralWidget(root)
        for part in (self.nav, self.b_reload, self.b_update):  # only now they have the letters of the application, and with them their real size
            part.ensurePolished()
        self.nav.setFixedWidth(max(190, self.nav.sizeHintForColumn(0) + 44, self.b_reload.sizeHint().width() + self.b_update.sizeHint().width() + 16 + tools.spacing()))
        side.setFixedWidth(self.nav.width())
        self.message = label("", wrap=False)
        old = self.statusBar()
        for child in old.findChildren(QWidget):
            old.removeWidget(child)
        old.addWidget(self.message, 1)
        for old_key in getattr(self, "shortcuts", []):
            old_key.setParent(None)
        self.shortcuts = [QShortcut(QKeySequence(self.ctx.store.setting("ui.stop_hotkey")), self, self.emergency_stop)]
        self.shortcuts[0].setContext(Qt.ShortcutContext.ApplicationShortcut)
        for n in range(1, 10):
            self.shortcuts.append(QShortcut(QKeySequence(f"Ctrl+{n}"), self, lambda n=n: self._go_to(n)))
        with QSignalBlocker(self.nav):
            self.nav.setCurrentRow(index)
        self._switch(index)
        self.nav.setFocus()
        self.notices.t, self.notices.top = t, strip.sizeHint().height()
        self.notices.show_notices()  # above the new pages, with buttons in the language of now

    def _switch(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.refresh()

    def _go_to(self, number: int) -> None:
        if number <= len(PAGES):
            self.nav.setCurrentRow(number - 1)

    def _end_runs(self) -> None:
        if "run" in self.pages:
            self.pages["run"].end_run()  # type: ignore[attr-defined]

    def show_page(self, key: str) -> Page:
        self.nav.setCurrentRow([p.key for p in PAGES].index(key))
        return self.pages[key]

    # -- behaviour ----------------------------------------------------------------------
    def notify(self, text: str, error: bool) -> None:
        """One line at the bottom; an error is also shown so that it can not be missed."""
        self._say(text, error)
        if error:
            self.notices.add(self.t("notice.error"), [(text, None)], self._now())

    def _say(self, text: str, error: bool) -> None:
        self.message.setText(text.partition("\n")[0])
        self.message.setToolTip(text)
        tone(self.message, "bad" if error else "ok")

    def _now(self) -> str:
        return self.t.when(self.ctx.store.clock.now_utc())

    def report(self, key: str, title: str, lines: list[tuple[str, Spot | None]], extra: Callable[[], QWidget] | None = None) -> None:
        """Errors that belong together, each with the box it is about. Without lines: the last ones are solved."""
        if lines:
            self._say(lines[0][0] if len(lines) == 1 else title, True)
            self.notices.add(title, lines, self._now(), key, extra)
        else:
            self.notices.solve(key, title, self._now())

    def go_to_box(self, spot: Spot) -> None:
        """Open the drawing in which this box is and choose it."""
        tab, function, node = spot
        program = self.ctx.program()
        if tab not in program.tabs or function not in {MAIN, *program.functions} or node and node not in (program.tabs[tab] if function == MAIN else program.functions[function])["nodes"]:
            self.notify(self.t.code("BOX_GONE"), True)
            return
        self.show_page("run" if function == MAIN else "teach").show_box(*spot)  # type: ignore[attr-defined]

    def emergency_stop(self) -> None:
        self.pages["run"].stop_run()  # type: ignore[attr-defined]
        self.notify(self.t("message.emergency"), False)
        self.refresh()

    def refresh(self) -> None:
        t, source = self.t, self.ctx.runtime.source
        self.banner.setText(t("strip.running" if self.ctx.live else "strip.idle"))
        self.clock.setText(t.when(self.ctx.store.clock.now_utc()))
        self.client.setText(self._window_states(source))
        self.stack.currentWidget().refresh()  # type: ignore[attr-defined]

    def _window_states(self, source: Any) -> str:
        """The first windows of the list; all of them are on the tab Windows."""
        most, entries = 3 if self.width() >= 1200 else 2, self.ctx.windows.all()
        parts = [f"{self.t('window.number', number=e['number'])}: {self.t(f'window.state_{state_of(source, e["key"])}')}" for e in entries[:most]]
        return " · ".join(parts + ([f"+{len(entries) - most}"] if len(entries) > most else []))

    def closeEvent(self, event: Any) -> None:
        self.timer.stop()
        self._end_runs()
        self.ctx.runtime.close()
        event.accept()


def icon_here(paths: DataPaths) -> None:
    """Beside Start.cmd. It is made anew each time, so it is right again after the folder was moved."""
    root, data = update.checkout(), appicon.ico()
    if root is not None:
        Thread(target=lambda: print("icon:", shortcut.create(paths.root, data, True, to=root) or "ok"), daemon=True).start()


def run_gui(paths: DataPaths, language: str | None = None, icon: bool = False) -> int:
    qt = QApplication.instance() or QApplication(sys.argv[:1])
    qt.setApplicationName("sightscript")
    shortcut.identify()
    qt.setWindowIcon(appicon.icon())
    try:
        window = MainWindow(paths, language)
    except (DomainError, OSError) as exc:
        QMessageBox.critical(None, "SightScript", Translator(Preferences(paths.preferences).get("language")).error(exc) if isinstance(exc, DomainError) else str(exc))
        return 1
    notice = os.environ.pop(update.NOTICE, "")
    if notice:
        window.notify(window.t.code(notice), notice == "UPDATE_PACKAGES_FAILED")
    window.show()
    if icon:
        icon_here(paths)
    status = int(qt.exec())
    if window.restart_notice is not None:
        update.restart(["--data-dir", str(paths.root.absolute())], window.restart_notice)
    return status
