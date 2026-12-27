# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Pictures: capture a window, mark what matters on it, keep everything in a library, and teach what was unknown."""

from __future__ import annotations

from time import monotonic
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QColor, QIcon
from PySide6.QtWidgets import QApplication, QCheckBox, QLineEdit, QScrollArea, QSplitter, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from ..backends.frames import ABSENT, RECOVERABLE, CaptureError
from ..domain.errors import DomainError
from ..training.formula import FormulaError, local_name
from ..training.look import Look
from ..vision.frame import load_image
from .programpage import IMAGES
from .widgets import COLORS, Canvas, Card, Choice, Table, button, default_box, label, row, tone
from .windowbox import WindowsTab

if TYPE_CHECKING:
    from .pages.teach import TeachPage

CAPTURE_WAIT_S, CAPTURE_TICK_MS = 30.0, 400  # time to bring the window to the front
BOX_FOR = {"sign": "see", "button": "click", "area": "scan", "drag": "drag"}


class PicturesTab(QWidget):
    def __init__(self, page: TeachPage) -> None:
        super().__init__()
        self.page, self.ctx, self.t = page, page.ctx, page.t
        t = self.t
        self.image: Any = None
        self.look: Look | None = None
        self.shot_window, self.screen = "", ""  # where the picture was taken; the screen it belongs to, "" for a new one
        self.last_shot: tuple[Any, str] | None = None
        self.redraw = ""  # the mark that is drawn anew with the next stroke
        self.order: dict[str, Any] | None = None  # an unknown picture that is being taught
        self.filling = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._try_capture)
        self.deadline, self.settled, self.role = 0.0, False, ""
        self.pointing = ""  # the mark whose point is chosen with the next click
        self.shown: tuple[int, bool] | None = None  # the window that was brought to the front, and whether it was minimized
        self.b_capture = button(t("pic.capture"), lambda: self.capture(), "primary")
        self.b_last = button(t("pic.last"), self.show_last, "compact")
        self.source_choice = Choice().compact(14)
        self.source_choice.setMinimumWidth(80)  # its list opens as wide as it needs
        self.source_choice.setAccessibleName(t("pic.from"))
        self.source_choice.setToolTip(t("pic.from_tip"))
        self.b_last.setEnabled(False)
        self.into = Choice([("", t("pic.new_screen"))]).compact(14)
        self.into.setAccessibleName(t("pic.into"))
        self.into.currentIndexChanged.connect(lambda _i: self._into_chosen())
        self.line = QCheckBox(t("pic.line"))
        self.line.toggled.connect(lambda on: self._shape("line", self.round, on))
        self.round = QCheckBox(t("pic.round"))
        self.round.setToolTip(t("pic.round_tip"))
        self.round.toggled.connect(lambda on: self._shape("round", self.line, on))
        self.canvas = Canvas()
        self.canvas.setAccessibleName(t("pic.canvas"))
        self.canvas.drawn.connect(self._drawn)
        self.canvas.dragged.connect(self._drawn)
        self.canvas.clicked.connect(self._pointed)
        self.hint = label(t("pic.hint_capture"), "muted")
        left = QWidget()
        inside = QVBoxLayout(left)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.addLayout(row(self.source_choice, self.b_capture))
        inside.addLayout(row(button(t("pic.import"), self.import_image, "compact"), self.b_last))
        inside.addLayout(row(self.line, self.round))
        inside.addLayout(row(label(t("pic.into"), wrap=False), self.into))
        inside.addWidget(self.canvas, 1)
        inside.addWidget(self.hint)
        self.windows = WindowsTab(self, self._window_names)
        self.tabs = QTabWidget()
        for key, tab in (("pic.tab_library", self._library()), ("pic.tab_windows", self.windows), ("pic.tab_unknown", self._unknown())):
            tab.box.addStretch(1)
            around = QScrollArea()
            around.setWidgetResizable(True)
            around.setWidget(tab)
            self.tabs.addTab(around, t(key))
        self._window_names()
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(left)
        split.addWidget(self.tabs)
        left.setMinimumWidth(286)
        self.tabs.setMinimumWidth(412)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        split.setChildrenCollapsible(False)
        split.setMinimumHeight(600)
        around = QVBoxLayout(self)
        around.setContentsMargins(0, 6, 0, 0)
        around.addWidget(split)
        self.fill()

    @property
    def program(self) -> Any:
        return self.page.program

    @property
    def source(self) -> Any:
        return self.page.source

    def add_opening(self) -> None:
        self.page.add_opening()

    # -- the picture that is shown -----------------------------------------------------------------------------
    def show_image(self, image: Any, window: str = "", screen: str | None = None) -> None:
        """Without ``screen`` it is recognized, if it is a known one."""
        self.image, self.shot_window, self.redraw = image, window, ""
        self.look = Look(self.program, image, self.ctx.reader or None, window)
        self.canvas.show_image(image)
        self.screen = screen if screen is not None else self._recognized()
        self.fill()
        self._say()

    def _recognized(self) -> str:
        assert self.look is not None
        best = {s: f.score - f.needed for s in self.program.screens if (f := self.look.seen(s)) and f.ok}
        return max(best, key=lambda s: best[s]) if best else ""

    def _say(self, text: str = "") -> None:
        t = self.t
        if not text:
            text = t("pic.hint_capture") if self.image is None else t("pic.hint_known", screen=self.program.title(self.screen)) if self.screen else t("pic.hint_new")
        self.hint.setText(text)
        tone(self.hint, "info" if self.redraw or self.order or self.pointing else "muted")

    def _shape(self, name: str, other: QCheckBox, on: bool) -> None:
        setattr(self.canvas, name, on)
        if on:
            other.setChecked(False)

    def _into_chosen(self) -> None:
        if not self.filling:
            self.screen = self.into.value() or ""
            self.fill()
            self._say()

    def show_last(self) -> None:
        if self.last_shot:
            self.show_image(*self.last_shot)

    # -- capturing ----------------------------------------------------------------------------------------------
    def capture(self, role: str = "") -> None:
        """Read-only: brings the window to the front, takes the picture and puts it back. Without ``role``: the chosen window.

        When Windows does not let it come to the front, the owner does that and the picture is taken then."""
        if self.timer.isActive():
            self.end_capture()
            self.ctx.notify(self.t("pic.capture_cancelled"), False)
            return
        self.deadline, self.settled, self.role = monotonic() + CAPTURE_WAIT_S, False, role or self.source_choice.value() or ""
        self.ctx.aside(True)
        self._bring()
        self._try_capture()

    def _bring(self) -> None:
        desk = self.source.desk
        for role in self._roles():
            part = self.source.part(role)
            try:
                window = part.selector.find() if part is not None and desk is not None else None
            except CaptureError:
                continue
            if window is None:
                continue
            if window.minimized or not window.focused:
                self.shown = (int(window.hwnd), window.minimized)
                if window.minimized:
                    desk.minimize(window.hwnd, False)
                desk.fetch(window.hwnd)
            return

    def _put_back(self) -> None:
        """This application is in front again, and the window is as it was before."""
        shown, self.shown = self.shown, None
        desk = self.source.desk
        if shown is None or desk is None:
            return
        if shown[1]:
            desk.minimize(shown[0], True)
        desk.give_back()

    def _roles(self) -> list[str]:
        """The window to capture; for "any" those that are open, from the last to the first."""
        return [self.role] if self.role else [k for k in self.source.keys()[::-1] if not self.source.hidden(k)]

    def _window_names(self) -> None:
        """The list of windows has changed."""
        entries = [(e["key"], self.ctx.window_title(e["key"])) for e in self.ctx.windows.all()]
        now = self.source_choice.value()
        self.source_choice.set_options([("", self.t("pic.from_any")), *entries], now if now in dict(entries) else "")
        self.window_choice.set_options([("", self.t("pic.window_any")), *entries], self.window_choice.value())

    def _grab(self) -> tuple[Any, str]:
        reason: CaptureError | None = None
        for role in self._roles():
            part = self.source.part(role)
            try:
                if part is not None:
                    return part.capture().image, role
            except CaptureError as exc:
                if reason is None or exc.code not in ABSENT:
                    reason = exc
                if exc.code not in ABSENT:
                    break
        raise reason or CaptureError("WINDOW_NOT_SELECTED")

    def _try_capture(self) -> None:
        t = self.t
        try:
            if self.source.api is None:
                raise CaptureError("NOT_ON_WINDOWS")
            image, window = self._grab()
        except CaptureError as exc:
            self.settled = False
            if exc.code in RECOVERABLE and monotonic() < self.deadline:
                self.b_capture.setText(t("pic.capture_cancel"))
                self.ctx.notify(t("pic.capture_wait"), False)
                self.timer.start(CAPTURE_TICK_MS)
                return
            self.end_capture()
            self.ctx.notify(t("pic.capture_failed", reason=t.code(exc.code)), True)
            return
        if not self.settled:  # one more look, so that no half-restored window is taken
            self.settled = True
            self.timer.start(CAPTURE_TICK_MS)
            return
        self.end_capture()
        self.order = None
        self._keep(image, window)
        self.ctx.notify(t("pic.capture_done"), False)
        QApplication.beep()
        QApplication.alert(self.window())

    def _keep(self, image: Any, window: str) -> None:
        self.last_shot = (image, window)
        self.b_last.setEnabled(True)
        self.show_image(image, window)
        self.tabs.setCurrentIndex(0)

    def end_capture(self) -> None:
        self.timer.stop()
        self.b_capture.setText(self.t("pic.capture"))
        self._put_back()
        self.ctx.aside(False)

    def import_image(self) -> None:
        path = self.ctx.open_file(self.t("pic.import"), IMAGES)
        if path:

            def go() -> None:
                try:
                    self._keep(load_image(path), "")
                except ValueError as exc:
                    raise DomainError("BUNDLE_IMAGE", path.name) from exc

            self.ctx.run(go)

    # -- marking --------------------------------------------------------------------------------------------------
    def _drawn(self, shape: tuple[float, float, float, float]) -> None:
        if self.image is None:
            return
        if self.redraw:
            self._drawn_again(shape)
            return
        t, order, target = self.t, self.order, self._target()
        kinds = ("drag",) if self.canvas.line else ("button",) if order and order["way"] == "watch" else ("button", "area", "sign")
        box_text = t("pic.add_box", function=self.program.function_name(target)) if target else ""
        name = self.program.free_name(t("pic.auto_mark"), self.program.of(self.screen) if self.screen else {})
        made: list[str] = []
        wanted = bool(order and order["way"] == "box")  # the owner pressed "new box"; otherwise a mark is only kept
        answer = self.ctx.ask_mark(name, kinds, box_text, wanted)

        def go() -> None:
            assert answer is not None
            screen = self.screen or self.program.add_screen(self.program.free_name(t("pic.auto_screen"), self.program.screens), self.image, self.shot_window)
            made.extend((self.program.add_mark(screen, answer[0], answer[1]), screen))
            if self.canvas.round and answer[1] != "area":
                self.program.marks[made[0]]["round"] = True
            self.program.draw(made[0], self.image, shape)

        while answer is not None and not self.page.change(go, "message.saved"):  # for example a name that is taken: the stroke is not lost
            made.clear()
            answer = self.ctx.ask_mark(answer[0], kinds, box_text, answer[2])
        if answer is None:
            return
        self.screen = made[1]
        self.look = Look(self.program, self.image, self.ctx.reader or None, self.shot_window)
        self.fill(made[0])
        self._say()
        if order and order["way"] == "watch":
            self._press_away(made[0])
        elif answer[2] and target:
            self._add_box(made[0], answer[1], target)
        self._order_done()

    def _target(self) -> str:
        """The function a new box goes to."""
        if self.order:
            return str(self.order["function"]) if self.order["way"] == "box" else ""
        return str(self.page.diagram.key)

    def _drawn_again(self, shape: tuple[float, float, float, float]) -> None:
        mark = self.redraw
        if (self.program.marks[mark]["kind"] == "drag") is not self.canvas.line:
            return

        def go() -> None:
            self.program.marks[mark]["round"] = self.canvas.round and self.program.marks[mark]["kind"] in ("sign", "button")
            self.program.draw(mark, self.image, shape)

        if self.page.change(go, "message.saved"):
            self.redraw = ""
            self.look = Look(self.program, self.image, self.ctx.reader or None, self.shot_window)
            self.fill(mark)
            self._order_done()
            self._say()

    def _add_box(self, mark: str, kind: str, function: str) -> None:
        """A box for what was just marked, behind the last one: "mark it and there is a box"."""
        board, order, tool = self.page.diagram, self.order, BOX_FOR[kind]
        if board.key != function:
            self.page.show_function(function)
        fields: dict[str, Any] = {"images": [mark]} if tool == "see" else {"image": mark}
        if tool == "scan":
            try:
                fields["into"] = local_name(self.program.marks[mark]["name"])
            except FormulaError:
                fields["into"] = f"x{mark[1:]}"
        after = order["node"] if order else None
        if after in board.nodes:
            box = board.nodes[after]
            port = "no" if box["kind"] == "see" else "error"
            made = board.add(tool, None, None, after=after, port=port if port not in box["to"] else "", **fields)
        else:
            made = board.add(tool, **fields)
        if made:
            self.ctx.notify(self.t("pic.box_added", box=self.t(f"box.{tool}"), function=self.program.function_name(function)), False)

    # -- the library --------------------------------------------------------------------------------------------------
    def _library(self) -> Card:
        t = self.t
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("pic.search"))
        self.search.setAccessibleName(t("pic.search"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _s: self.fill())
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([t("pic.name"), t("pic.kind"), t("pic.now")])
        self.tree.setAccessibleName(t("pic.tab_library"))
        self.tree.setIconSize(QSize(56, 34))
        self.tree.setMinimumHeight(260)
        self.tree.setColumnWidth(0, 190)
        self.tree.setColumnWidth(1, 90)
        self.tree.currentItemChanged.connect(lambda *_a: self._chosen())
        self.name = QLineEdit()
        self.name.setAccessibleName(t("pic.name"))
        self.name.editingFinished.connect(self._rename)
        self.window_choice = Choice([("", t("pic.window_any"))])
        self.window_choice.setAccessibleName(t("pic.window"))
        self.window_choice.activated.connect(lambda _i: self._flag("window", self.window_choice.value()))
        self.anywhere, self.costly = QCheckBox(t("pic.anywhere")), QCheckBox(t("pic.costly"))
        self.anywhere.clicked.connect(lambda on: self._flag("anywhere", on))
        self.costly.clicked.connect(lambda on: self._flag("costly", on))
        self.framed = QCheckBox(t("pic.framed"))
        self.framed.setToolTip(t("pic.round_tip"))
        self.framed.clicked.connect(lambda on: self._flag("round", on))
        self.match = default_box("match", self.program.data["defaults"]["match"])
        self.match.setAccessibleName(t("panel.match"))
        self.match.setToolTip(t("panel.match_tip"))
        self.match.valueChanged.connect(lambda n: self.filling or self._flag("match", n))
        self.b_match = button("↺", lambda: self._flag("match", None), "small", t("panel.follow"))
        self.b_match.setAccessibleName(t("panel.follow"))
        self.match_row = QWidget()
        self.match_row.setLayout(row(label(t("panel.match"), wrap=False), self.match, self.b_match))
        self.b_again, self.b_learn, self.b_delete = button(t("pic.redraw"), self.draw_again), button(t("pic.learn"), self.learn, tip=t("pic.learn_tip")), button(t("action.delete"), self.delete)
        self.note = label("", "muted")
        self.b_point, self.b_center = button(t("pic.point"), self.choose_point, tip=t("pic.point_tip")), button("↺", self.reset_point, "small", t("panel.follow"))
        self.b_center.setAccessibleName(t("panel.follow"))
        self.window_row = QWidget()
        self.window_row.setLayout(row(label(t("pic.window"), wrap=False), self.window_choice))
        return Card().add(label(t("pic.library_help"), "muted"), self.search, self.tree, self.name, self.window_row, self.anywhere, self.framed, self.costly, self.match_row,
                          row(self.b_point, self.b_center), row(self.b_again, self.b_learn, self.b_delete), self.note)  # fmt: skip

    def key(self) -> str:
        entry = self.tree.currentItem()
        return str(entry.data(0, Qt.ItemDataRole.UserRole)) if entry else ""

    def fill(self, select: str | None = None) -> None:
        """The library, and the marks on the picture that is shown."""
        p, t = self.program, self.t
        select, words = self.key() if select is None else select, self.search.text().casefold().split()
        self.filling = True
        self.tree.clear()
        for screen, entry in p.screens.items():
            marks = {k: m for k, m in p.of(screen).items() if all(w in p.title(k).casefold() for w in words)}
            if words and not marks and not all(w in entry["name"].casefold() for w in words):
                continue
            top = self._entry(screen, entry["name"], t("pic.screen"), self._now(screen))
            self.tree.addTopLevelItem(top)
            for k, m in marks.items():
                top.addChild(self._entry(k, m["name"], t(f"pic.kind_{m['kind']}"), self._now(k) if m["kind"] in ("sign", "button") else ("", "")))
            top.setExpanded(bool(words) or screen == self.screen or select in marks)
        self.into.set_options([("", t("pic.new_screen")), *((k, s["name"]) for k, s in p.screens.items())], self.screen if self.screen in p.screens else "")
        for entry in self._entries():
            if entry.data(0, Qt.ItemDataRole.UserRole) == select:
                self.tree.setCurrentItem(entry)
        self.filling = False
        self._details()
        self._boxes()
        self.fill_unknown()

    def _entries(self) -> list[QTreeWidgetItem]:
        tops = [entry for i in range(self.tree.topLevelItemCount()) if (entry := self.tree.topLevelItem(i))]
        return [e for top in tops for e in (top, *(top.child(i) for i in range(top.childCount())))]

    def _entry(self, ref: str, name: str, kind: str, now: tuple[str, str]) -> QTreeWidgetItem:
        entry, pixmap = QTreeWidgetItem([name, kind, now[0]]), self.page.pixmap(ref)
        entry.setData(0, Qt.ItemDataRole.UserRole, ref)
        entry.setToolTip(0, self.program.title(ref))
        if pixmap is not None:
            entry.setIcon(0, QIcon(pixmap))
        if now[1]:
            entry.setForeground(2, QBrush(QColor(COLORS[now[1]])))
        return entry

    def _now(self, ref: str) -> tuple[str, str]:
        """Whether it is recognized on the picture that is shown."""
        if self.look is None:
            return "", ""
        if ref in self.program.screens and not self.program.signs(ref):
            return self.t("pic.no_sign"), "warn"
        found = self.look.seen(ref)
        if found is None:
            return "–", "muted"
        reached, needed = found.percent
        return (f"✓ {reached}% / {needed}%", "ok") if found.ok else (f"✗ {reached}% / {needed}%", "muted")

    def _boxes(self) -> None:
        if self.image is None or self.look is None:
            return
        boxes, lines = [], []
        for k, m in self.program.of(self.screen).items() if self.screen else ():
            if m["kind"] == "drag":
                line = self.look.line(k)
                lines += [line] if line else []
                continue
            found = self.look.find(k) if m["kind"] != "area" else None
            box = found.box if found and found.ok else self.look.box(k)
            if box:
                boxes.append((box, m["name"], "info" if m["kind"] == "area" else "ok" if found and found.ok else "bad", m.get("round", False)))
        self.canvas.show_boxes(boxes)
        ref = self.key()
        at = self.look.target(ref) if self.program.marks.get(ref, {}).get("kind") in ("sign", "button") else None
        if at:
            self.canvas.show_point(*at)
        for ends in lines:
            self.canvas.show_line(*ends)

    def _chosen(self) -> None:
        if self.filling:
            return
        ref = self.key()
        screen = ref if ref in self.program.screens else self.program.marks.get(ref, {}).get("screen", "")
        if screen and screen != self.screen:
            self._show_stored(screen, ref)
        else:
            self._details()

    def _show_stored(self, screen: str, select: str) -> None:
        looks = self.program.marks.get(select, {}).get("looks", [])
        image = self.program.picture(looks[0]["shot"] if looks else self.program.screens[screen]["shot"])
        if image is not None:
            self.order = None
            self.show_image(image, self.program.screens[screen]["window"], screen)
            self.fill(select)

    def _details(self) -> None:
        p, ref = self.program, self.key()
        mark, screen = p.marks.get(ref), p.screens.get(ref)
        entry = mark or screen
        self.name.setText(entry["name"] if entry else "")
        for widget, on in ((self.name, entry), (self.window_row, screen), (self.anywhere, mark and mark["kind"] in ("sign", "button")), (self.framed, mark and mark["kind"] in ("sign", "button")),
                           (self.match_row, mark and mark["kind"] in ("sign", "button")), (self.b_match, mark and mark.get("match")), (self.costly, mark and mark["kind"] != "area"),
                           (self.b_point, mark and mark["kind"] in ("sign", "button")), (self.b_center, mark and mark.get("point")), (self.b_again, mark), (self.b_learn, mark and mark["kind"] in ("sign", "button")), (self.b_delete, entry)):  # fmt: skip
            widget.setVisible(bool(on))
        if screen:
            self.window_choice.set_value(screen["window"])
        if mark:
            self.anywhere.setChecked(mark["anywhere"])
            self.framed.setChecked(bool(mark.get("round")))
            self.match.blockSignals(True)
            self.match.setValue(round(p.needed(ref) * 100))
            self.match.blockSignals(False)
            self.costly.setChecked(mark["costly"])
        self.note.setText(self._note(ref, mark))

    def _note(self, ref: str, mark: dict[str, Any] | None) -> str:
        t, p = self.t, self.program
        lines = []
        if mark and mark["kind"] == "area" and self.look is not None and self.look.box(ref):
            self.look.ocr = self.page.engine()
            text = self.look.read(ref) if self.look.ocr else None
            lines.append(t("pic.reads", text=text or t("pic.reads_nothing")) if self.look.ocr else t.code("OCR_UNAVAILABLE"))
        if mark:
            lines.append(t("pic.sizes", sizes=", ".join("{}×{}".format(*look["size"]) for look in mark["looks"]) or "–"))
        users = p.users_of(ref) if ref else []
        if users:
            lines.append(t("pic.used", users="; ".join(users[:5])))
        return "\n".join(lines)

    def _rename(self) -> None:
        ref, name = self.key(), self.name.text()
        entry = self.program.marks.get(ref) or self.program.screens.get(ref)
        if entry and name.strip() != entry["name"]:
            self.page.change(lambda: self.program.rename(ref, name), "message.saved")
            self.fill()

    def _flag(self, name: str, value: Any) -> None:
        ref = self.key()
        entry = self.program.marks if ref in self.program.marks else self.program.screens
        self.page.change(lambda: entry[ref].update({name: value}))
        if self.image is not None:
            self.look = Look(self.program, self.image, self.ctx.reader or None, self.shot_window)
        self.fill()

    def choose_point(self) -> None:
        """The next click on the picture says where it is pressed."""
        ref = self.key()
        if ref not in self.program.marks or self.look is None:
            return
        found = self.look.find(ref)
        if not found or not found.ok:
            self.ctx.notify(self.t("pic.point_unseen"), True)
            return
        self.pointing, self.redraw = ref, ""
        self._say(self.t("pic.hint_point", mark=self.program.title(ref)))

    def _pointed(self, x: float, y: float) -> None:
        mark, self.pointing = self.pointing, ""
        found = self.look.find(mark) if mark in self.program.marks and self.look else None
        if not found or not found.ok:
            return
        left, top, wide, high = found.box
        at = [round((x - left) / wide, 3), round((y - top) / high, 3)]
        if not all(0 <= v <= 1 for v in at):
            self.pointing = mark  # beside it: ask again
            self.ctx.notify(self.t("pic.point_outside"), True)
            return
        self.page.change(lambda: self.program.marks[mark].update(point=at), "message.saved")
        self._say()
        self.fill(mark)

    def reset_point(self) -> None:
        ref = self.key()
        self.page.change(lambda: self.program.marks[ref].pop("point", None))
        self.fill(ref)

    def draw_again(self) -> None:
        """The next stroke replaces the mark for this window size; on another size it is kept beside the others."""
        ref = self.key()
        if ref not in self.program.marks or self.image is None:
            return
        self.redraw = ref
        self.line.setChecked(self.program.marks[ref]["kind"] == "drag")
        self.round.setChecked(bool(self.program.marks[ref].get("round")))
        self._say(self.t("pic.hint_redraw", mark=self.program.title(ref)))

    def learn(self) -> None:
        ref = self.key()
        if self.image is not None and self.page.change(lambda: self.program.learn(ref, self.image), "pic.learned"):
            self.look = Look(self.program, self.image, self.ctx.reader or None, self.shot_window)
            self.fill()

    def delete(self) -> None:
        ref = self.key()
        if ref and self.ctx.confirm(self.t("action.delete"), self.t("pic.delete", name=self.program.title(ref))):
            if self.page.change(lambda: self.program.delete(ref), "message.deleted"):
                self.screen = "" if ref == self.screen else self.screen
                self.fill("")

    # -- pictures of what was not known ---------------------------------------------------------------------------------
    def _unknown(self) -> Card:
        t = self.t
        self.unknown = Table([t("pic.at"), t("pic.box"), t("pic.why")], 230, t("pic.tab_unknown"))
        self.unknown.refit = True
        self.unknown.chosen.connect(lambda _k: self.show_unknown())
        self.ways = {k: button(t(f"pic.way_{k}"), lambda k=k: self.teach(k), tip=t(f"pic.way_{k}_tip")) for k in ("more", "box", "watch")}
        return Card().add(label(t("pic.unknown_help"), "muted"), self.unknown, *self.ways.values(), row(button(t("action.delete"), self.drop_unknown), button(t("pic.drop_all"), self.drop_all)))

    def fill_unknown(self) -> None:
        p, rows = self.program, []
        for u in reversed(p.unknown):
            place = p.place_of(u)
            nodes = p.drawing(place)["nodes"] if place else {}
            name = (p.box_name(place, nodes[u["node"]]) or self.t(f"box.{nodes[u['node']]['kind']}")) if u["node"] in nodes else "?"
            where = f"{p.drawing(place)['name'] if place else '?'} → {name}"
            rows.append((u["picture"], (self.t.when(u["at"]) if "T" in u["at"] else u["at"], where, self.page.why(u["why"]))))
        self.unknown.fill(rows)
        self.tabs.setTabText(2, self.t("pic.tab_unknown") + (f" ({len(rows)})" if rows else ""))

    def _chosen_unknown(self) -> dict[str, Any] | None:
        return next((u for u in self.program.unknown if u["picture"] == self.unknown.key()), None)

    def show_unknown(self) -> None:
        found = self._chosen_unknown()
        image = self.program.picture(found["picture"]) if found else None
        if found and image is not None:
            self.order = None
            self.show_image(image, found["window"])

    def teach(self, way: str) -> None:
        """What to do with an unknown picture: ``more`` for the box, a new ``box``, or a ``watch``."""
        found = self._chosen_unknown()
        if found is None or self.program.picture(found["picture"]) is None:
            self.ctx.notify(self.t("pic.choose_unknown"), True)
            return
        self.show_unknown()
        known = found["function"] in self.program.functions and found["node"] in self.program.functions[found["function"]]["nodes"]
        if way != "watch" and not known:
            self.ctx.notify(self.t.code("BOX_GONE"), True)
            return
        self.order = {"way": way, **found}
        if way == "more":
            self._teach_more(found)
        else:
            self._say(self.t(f"pic.hint_{way}", function=self.program.function_name(found["function"])))

    def _teach_more(self, found: dict[str, Any]) -> None:
        """What the box waits for is here, but looks different: learn it, or let the owner show where it is."""
        p, fn = self.program, self.program.functions[found["function"]]
        marks = list(dict.fromkeys(m for ref in p.pictures_of(found["function"], fn["nodes"][found["node"]]) for m in p.signs(ref) or [ref] if m in p.marks))
        mark = marks[0] if len(marks) == 1 else self.ctx.choose(self.t("pic.which_mark"), [(m, p.title(m)) for m in marks]) if marks else None
        if mark is None:
            self.order = None
            self._say(self.t("pic.no_mark"))
            return
        if self.page.change(lambda: p.learn(mark, self.image), "pic.learned"):
            self._order_done()
            return
        self.redraw = mark
        self.line.setChecked(p.marks[mark]["kind"] == "drag")
        self.round.setChecked(bool(p.marks[mark].get("round")))
        self._say(self.t("pic.hint_redraw", mark=p.title(mark)))

    def _press_away(self, mark: str) -> None:
        """Put the button into a function that watches, a new one or one there is."""
        p, watches = self.program, self.program.simple_watches()
        chosen = self.ctx.choose(self.t("pic.which_watch"), [("", self.t("pic.new_watch")), *((k, p.functions[k]["name"]) for k in watches)]) if watches else ""
        if chosen is None:
            return
        made: list[str] = []

        def go() -> None:
            if chosen:
                fn = p.functions[chosen]
                p.add_case(chosen, fn["start"], mark)
                fn["nodes"][fn["start"]]["cases"][-1]["press"] = True
                made.append(chosen)
            else:
                made.append(p.add_watch(p.free_name(self.t("pic.auto_watch"), {k: {"name": f["name"].replace("_", " ")} for k, f in p.functions.items()}), mark))

        if self.page.change(go):
            self.page.show_function(made[0])
            name = p.function_name(made[0])
            self.ctx.notify(self.t("pic.watch_added" if p.called(made[0]) else "pic.watch_call", function=name), False)

    def _order_done(self) -> None:
        order, self.order = self.order, None
        if order:
            self._drop([order["picture"]])
            self._say()

    def _drop(self, pictures: list[str]) -> None:
        def go() -> None:
            for picture in pictures:
                self.program.drop_unknown(picture)

        if self.page.change(go):
            for picture in pictures:
                self.program.clean(picture)
        self.fill_unknown()

    def drop_unknown(self) -> None:
        found = self._chosen_unknown()
        if found:
            self._drop([found["picture"]])

    def drop_all(self) -> None:
        if self.program.unknown and self.ctx.confirm(self.t("pic.drop_all"), self.t("pic.drop_all_confirm", count=len(self.program.unknown))):
            self._drop([u["picture"] for u in self.program.unknown])
