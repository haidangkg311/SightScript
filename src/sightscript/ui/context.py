# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""What every page needs: runtime, texts, dialogs and error reporting."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QCheckBox, QFileDialog, QFormLayout, QInputDialog, QLineEdit, QMessageBox, QWidget

from ..domain.config import SETTINGS
from ..domain.errors import DomainError
from ..i18n import Translator
from ..paths import DataPaths, Preferences
from ..persistence.windows import WindowList
from .widgets import Choice, Whole, button, label, row

if TYPE_CHECKING:
    from ..runtime import Runtime
    from ..training.copying import Copied
    from ..training.program import Program


class Context:
    def __init__(self, paths: DataPaths, prefs: Preferences, t: Translator, runtime: Runtime) -> None:
        self.paths, self.prefs, self.t, self.runtime = paths, prefs, t, runtime
        self.window: QWidget | None = None
        self.reader: Any = None  # the text recognition, loaded once
        self._program: Any = None
        self.pixmaps: dict[Any, Any] = {}  # small pictures of the marks
        self.seen: dict[str, dict[str, Any]] = {}  # function: its names with the values of the last run
        self.renamed = 0  # how often a global variable got another name
        self.aside: Callable[[bool], None] = lambda _on: None  # hides the panel while a picture is taken
        self.live = False  # the owner's program is running
        self.copied: Copied | None = None  # boxes of a drawing, for any other drawing
        self.notify: Callable[[str, bool], None] = lambda _text, _error: None
        self.report: Callable[..., None] = lambda *_a: None
        self.changed: Callable[[], None] = lambda: None

    def recent(self, kind: str) -> list[str]:
        """Keys of the functions or mains that were used last, the newest first."""
        try:
            return [str(k) for k in json.loads(self.store.setting("ui.recent") or "{}").get(kind, [])]
        except (ValueError, AttributeError):
            return []

    def used(self, kind: str, key: str) -> None:
        now = self.recent(kind)
        if key and now[:1] != [key]:
            kept = {k: self.recent(k) for k in ("functions", "mains")} | {kind: [key, *(k for k in now if k != key)][:12]}
            self.store.set_setting("ui.recent", json.dumps(kept))

    def program(self) -> Program:
        """Everything the owner built; the pages share one object."""
        from ..training.program import Program

        if self._program is None:
            self._program = Program(self.paths.program)
            self._program.window_title = self.window_title
        return self._program  # type: ignore[no-any-return]

    @property
    def store(self) -> Any:
        return self.runtime.store

    @property
    def windows(self) -> WindowList:
        return WindowList(self.store)

    def window_title(self, key: str) -> str:
        """Window 2, or Window 2 · Browser when the owner gave it a name."""
        entry = self.windows.get(key)
        if entry is None:
            return self.t("window.gone")
        return self.t("window.number", number=entry["number"]) + (f" · {entry['name']}" if entry["name"] else "")

    def run(self, fn: Callable[[], Any], ok: str = "") -> bool:
        """Run a user command; refusals become a readable message, never a crash or a silent no-op."""
        try:
            fn()
        except DomainError as exc:
            self.notify(self.t.error(exc), True)
            return False
        except (OSError, UnicodeDecodeError) as exc:
            self.notify(self.t("error.file", detail=str(exc)), True)
            return False
        except Exception as exc:  # a mistake of the application: the owner must see that nothing happened
            self.notify(self.t("error.inside", detail=f"{type(exc).__name__}: {exc}"), True)
            raise
        if ok:
            self.notify(self.t(ok), False)
        self.changed()
        return True

    # -- dialogs; tests replace these ------------------------------------------------
    def confirm(self, title: str, text: str) -> bool:
        box = QMessageBox(QMessageBox.Icon.Question, title, text, QMessageBox.StandardButton.NoButton, self.window)
        yes = box.addButton(self.t("action.confirm"), QMessageBox.ButtonRole.AcceptRole)
        no = box.addButton(self.t("action.cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(no)
        box.exec()
        return box.clickedButton() is yes

    def open_file(self, title: str, pattern: str) -> Path | None:
        name, _ = QFileDialog.getOpenFileName(self.window, title, "", pattern)
        return Path(name) if name else None

    def ask_text(self, title: str, value: str) -> str | None:
        text, ok = QInputDialog.getText(self.window, title, title, text=value)
        return text if ok else None

    def ask_option(self, title: str, options: Sequence[Any], now: str, recent: Sequence[str], new: str) -> str | None:
        """One of many, with a search field. ``chooser.NEW`` when something new is wanted."""
        from .chooser import ChooserDialog

        dialog = ChooserDialog(self.t, title, options, now, recent, new, self.window)
        return dialog.chosen if dialog.exec() else None

    def choose_icon(self, title: str, pattern: str) -> Path | None:
        """A shortcut itself, not the program behind it: its start options would be lost."""
        desktop = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)
        name, _ = QFileDialog.getOpenFileName(self.window, title, desktop, pattern, options=QFileDialog.Option.DontResolveSymlinks)
        return Path(name) if name else None

    def choose(self, title: str, options: Sequence[tuple[Any, str]]) -> Any:
        """One of ``(value, text)``, or None."""
        texts = [f"{i}. {text}" for i, (_value, text) in enumerate(options, 1)]  # two windows may have the same name
        text, ok = QInputDialog.getItem(self.window, title, title, texts, 0, False)
        return options[texts.index(text)][0] if ok else None

    def choose_picture(self, title: str, entries: Sequence[Any]) -> str:
        """One of ``(picture, text, small picture)``, or an empty text."""
        from .picker import PictureDialog

        dialog = PictureDialog(self.t, title, entries, self.window)
        return dialog.ref() if dialog.exec() else ""

    def ask_mark(self, name: str, kinds: Sequence[str], box_text: str, add: bool = False) -> tuple[str, str, bool] | None:
        """(name, kind, with a box) for something that was just marked. ``add``: whether the box is ticked at first."""
        from .picker import MarkDialog

        dialog = MarkDialog(self.t, name, kinds, box_text, self.window, add)
        return dialog.answer() if dialog.exec() else None

    def ask_component(self, outputs: Sequence[tuple[str, list[str]]], before: Any = None) -> tuple[str, list[tuple[str, str]], bool] | None:
        """(name, fields as (until now, from now on) with the key first, whether new keys are added by a run)"""
        from .picker import ComponentDialog

        dialog = ComponentDialog(self.t, outputs, self.window, before)
        return dialog.answer() if dialog.exec() else None

    def ask_export(self, components: Sequence[tuple[str, dict[str, Any]]], name: str, table: str, at: str) -> dict[str, Any] | None:
        from .picker import ExportDialog

        dialog = ExportDialog(self.t, components, name, table, at, self.window)
        return dialog.answer() if dialog.exec() else None

    def save_file(self, title: str, name: str, pattern: str) -> Path | None:
        chosen, _ = QFileDialog.getSaveFileName(self.window, title, name, pattern)
        return Path(chosen) if chosen else None

    def account_options(self) -> list[tuple[str, str]]:
        return [(a["account_uuid"], f"{a['character_id']} · {a['name']} · {a['kingdom']}") for a in self.store.accounts()]


class SettingsForm(QWidget):
    """Editors for a set of registered settings. Invalid input is refused and the last valid value returns."""

    def __init__(self, ctx: Context, keys: Sequence[str]) -> None:
        super().__init__()
        self.ctx, self.editors = ctx, {}
        t = ctx.t
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        for key in keys:
            editor = self._editor(key)
            editor.setAccessibleName(t(f"setting.{key}"))
            self.editors[key] = editor
            text = t(f"setting.{key}")
            form.addRow(label(text, wrap=False), editor)
        form.addRow(row(button(t("action.save"), self.save, "primary"), button(t("action.reload"), self.load)))
        self.load()

    def _editor(self, key: str) -> QWidget:
        spec = SETTINGS[key]
        if spec.kind is bool:
            return QCheckBox()
        if spec.choices:
            return Choice([(c, str(c)) for c in spec.choices])
        if spec.kind is int:
            return Whole(int(spec.minimum or 0), int(spec.maximum if spec.maximum is not None else 10**12))
        return QLineEdit()

    def value(self, key: str) -> Any:
        editor = self.editors[key]
        if isinstance(editor, QCheckBox):
            return editor.isChecked()
        if isinstance(editor, Choice):
            return editor.value()
        return editor.whole() if isinstance(editor, Whole) else editor.text().strip()

    def load(self) -> None:
        for key, editor in self.editors.items():
            value = self.ctx.store.setting(key)
            if isinstance(editor, QCheckBox):
                editor.setChecked(value)
            elif isinstance(editor, Choice):
                editor.set_value(value)
            elif isinstance(editor, Whole):
                editor.setValue(value)
            else:
                editor.setText(value)

    def save(self) -> None:
        def write() -> None:
            with self.ctx.store.tx():
                for key in self.editors:
                    if self.value(key) != self.ctx.store.setting(key):
                        self.ctx.store.set_setting(key, self.value(key))

        self.ctx.run(write, "message.saved")
        self.load()
