# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The list of windows: which ones there are, what opens them, and what the application sees of them."""

from __future__ import annotations

import ntpath
import os
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QFileInfo
from PySide6.QtWidgets import QFileIconProvider, QLabel, QWidget

from ..backends.frames import CaptureError
from ..domain.errors import DomainError
from .widgets import Card, Choice, Table, button, label, row

if TYPE_CHECKING:
    from .pictures import PicturesTab

STATES = {"WINDOW_NOT_FOUND": "closed", "WINDOW_NOT_SELECTED": "unset", "WINDOW_AMBIGUOUS": "several"}
TONES = {"open": "ok", "minimized": "warn", "several": "bad", "unset": "warn"}


def state_of(source: Any, key: str) -> str:
    """open, minimized, closed, unset, several, or off on a computer without Windows."""
    part = source.part(key)
    if part is None:
        return "off"
    try:
        return "minimized" if part.selector.find().minimized else "open"
    except CaptureError as exc:
        return STATES.get(exc.code, "closed")


class WindowsTab(Card):
    def __init__(self, page: PicturesTab, changed: Callable[[], Any]) -> None:
        super().__init__()
        self.page, self.ctx, self.t, self.changed = page, page.ctx, page.t, changed
        t = self.t
        self.table = Table([t(f"window.col_{k}") for k in ("window", "state", "title")], 150, t("pic.tab_windows"))
        self.table.refit = True
        self.table.chosen.connect(lambda _k: self.show_one())
        self.table.itemDoubleClicked.connect(lambda _i: self.rename())
        self.b_add, self.b_rename, self.b_delete = button(t("window.add"), self.add_window, "primary"), button(t("action.rename"), self.rename), button(t("action.delete"), self.delete)
        self.head = label("", "cardTitle")
        self.b_choose, self.b_capture = button(t("window.choose"), self.choose_window, tip=t("window.choose_tip")), button(t("window.capture"), lambda: page.capture(self.key))
        self.b_behind = button(t("window.behind"), self.look_behind, tip=t("window.behind_help"))
        self.picture, self.icon_name = QLabel(), label("", wrap=False)
        self.b_icon, self.b_open = button(t("window.icon_choose"), self.choose_icon), button(t("window.try_open"), self.open_icon, tip=t("window.try_open_tip"))
        self.unless = Choice([("", t("window.unless_none"))]).compact(14)
        self.unless.setAccessibleName(t("window.unless"))
        self.unless.setToolTip(t("window.unless_tip"))
        self.unless.activated.connect(lambda _i: self._change(unless=self.unless.value() or ""))
        self.unless_row = QWidget()
        self.unless_row.setLayout(row(label(t("window.unless"), wrap=False), self.unless))
        self.add(label(t("window.help"), "muted"), self.table, row(self.b_add, self.b_rename, self.b_delete), self.head, row(self.b_choose, self.b_capture), row(self.b_behind),
                 row(label(t("window.icon"), wrap=False), self.picture, self.icon_name), row(self.b_icon, self.b_open), self.unless_row,
                 label(t("window.opening_help"), "muted"), row(button(t("window.opening"), page.add_opening)))  # fmt: skip
        self.shown: Any = None
        self.refresh()
        self.table.select(self.table.keys()[0])

    @property
    def key(self) -> str:
        """The chosen line; without one the first window."""
        return str(self.table.key() or self.table.keys()[0])

    def entry(self) -> dict[str, Any]:
        return self.ctx.windows.get(self.key) or self.ctx.windows.all()[0]  # type: ignore[no-any-return]

    def refresh(self) -> None:
        """The states change by themselves, whenever a window is opened or closed."""
        t, lines = self.t, []
        for e in self.ctx.windows.all():
            state = state_of(self.page.source, e["key"])
            lines.append((e["key"], [self.ctx.window_title(e["key"]), (("● " if state in ("open", "minimized") else "○ ") + t(f"window.state_{state}"), TONES.get(state, "muted")), e["title"][:60] or "–"]))
        self.table.fill(lines)
        self.show_one()

    def show_one(self) -> None:
        entries, e = self.ctx.windows.all(), self.entry()
        if (e, entries) == self.shown:
            return
        self.shown = (e, entries)
        path = e["icon"]
        self.head.setText(self.ctx.window_title(e["key"]))
        self.icon_name.setText(ntpath.basename(path)[:34] or self.t("window.state_unset"))
        self.picture.setPixmap(QFileIconProvider().icon(QFileInfo(path)).pixmap(28, 28) if path else QLabel().pixmap())
        self.picture.setVisible(bool(path))
        self.b_open.setEnabled(bool(path))
        self.b_delete.setEnabled(len(entries) > 1)
        self.unless.set_options([("", self.t("window.unless_none")), *((o["key"], self.ctx.window_title(o["key"])) for o in entries if o["key"] != e["key"])], e["unless"])
        self.unless_row.setVisible(len(entries) > 1)

    # -- the list ------------------------------------------------------------------------------------------------
    def _edit(self, fn: Callable[[], Any]) -> bool:
        def go() -> None:
            if self.ctx.live:
                raise DomainError("RUN_ACTIVE")
            fn()

        good = self.ctx.run(go, "message.saved")
        self.shown = None
        self.refresh()
        if good:
            self.changed()
        return bool(good)

    def _change(self, **values: str) -> bool:
        key = self.key
        return self._edit(lambda: self.ctx.windows.change(key, **values))

    def add_window(self) -> None:
        made: list[str] = []
        if self._edit(lambda: made.append(self.ctx.windows.add())):
            self.table.select(made[0])

    def rename(self) -> None:
        name = self.ctx.ask_text(self.t("window.rename", window=self.t("window.number", number=self.entry()["number"])), self.entry()["name"])
        if name is not None:
            self._change(name=name)

    def delete(self) -> None:
        """Only a window that nothing taught belongs to: its pictures would be looked for nowhere."""
        key = self.key

        def go() -> None:
            used = self.page.program.windows_used().get(key)
            if used:
                raise DomainError("WINDOW_IN_USE", ", ".join(dict.fromkeys(used[:6])))
            self.ctx.windows.remove(key)

        if self.ctx.confirm(self.t("action.delete"), self.t("window.delete", window=self.ctx.window_title(key))):
            self._edit(go)

    # -- the chosen one ------------------------------------------------------------------------------------------
    def choose_icon(self) -> None:
        path = self.ctx.choose_icon(self.t("window.icon"), "*.lnk *.url *.exe")
        if path:
            self._change(icon=str(path))

    def open_icon(self) -> None:
        refusal = self.page.source.open(self.key)
        self.ctx.notify(self.t.code(refusal) if refusal else self.t("window.opened"), bool(refusal))

    def look_behind(self) -> None:
        """Show what the application sees of the window while others cover it."""
        key = self.key
        part = self.page.source.part(key)
        if part is None:
            self.ctx.notify(self.t("window.only_windows"), True)
            return
        try:
            image = part.behind_picture()
        except CaptureError as exc:
            self.ctx.notify(self.t.code(exc.code), True)
            return
        self.page.show_image(image, key)
        self.ctx.notify(self.t("window.behind_seen"), False)

    def choose_window(self) -> None:
        """From the windows that are open now. The program and the title are both kept, so nothing else is ever read."""
        api = self.page.source.api
        found = [w for w in api.windows() if w.pid != os.getpid()] if api else []
        if not found:
            self.ctx.notify(self.t("window.none" if api else "window.only_windows"), True)
            return
        chosen = self.ctx.choose(self.t("window.choose_help", window=self.ctx.window_title(self.key)), [((w.exe, w.title), f"{w.title[:60]} · {ntpath.basename(w.exe) or '?'}") for w in found])
        if chosen is not None:
            self._change(path=chosen[0], title=chosen[1])
