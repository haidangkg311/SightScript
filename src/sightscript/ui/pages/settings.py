# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QFormLayout, QLineEdit

from ...backends.windows import shortcut
from ...domain.errors import DomainError
from ...i18n import LANGUAGES
from ...training.program import DEFAULTS
from .. import appicon
from ..context import SettingsForm
from ..programpage import ProgramPage
from ..widgets import Choice, button, default_box, label, row


class SettingsPage(ProgramPage):
    key = "settings"

    def build(self) -> None:
        t, window = self.t, self.ctx.window
        self.language = Choice(list(LANGUAGES.items()), t.language)
        self.language.currentIndexChanged.connect(lambda _i: QTimer.singleShot(0, lambda: window.set_language(self.language.value())))
        self.language.setAccessibleName(t("settings.language"))
        self.theme = Choice([(name, t(f"settings.theme_{name}")) for name in ("dark", "light")], self.ctx.prefs.get("theme"))
        self.theme.setAccessibleName(t("settings.theme"))
        self.theme.currentIndexChanged.connect(lambda _i: QTimer.singleShot(0, lambda: window.set_theme(self.theme.value())))
        form = QFormLayout()
        form.addRow(label(t("settings.language"), wrap=False), self.language)
        form.addRow(label(t("settings.theme"), wrap=False), self.theme)
        self.card("settings.general", form, SettingsForm(self.ctx, ["ui.stop_hotkey"]), label(t("settings.hotkey_help"), "muted"))
        self._icon()
        self._defaults()
        self.card("settings.privacy", label(t("settings.privacy_help"), "muted"), SettingsForm(self.ctx, ["privacy.log_retention_days"]),
                  row(button(t("settings.purge"), self._purge)))  # fmt: skip
        form = QFormLayout()
        for key, path in (("root", self.ctx.paths.root), ("database", self.ctx.paths.database), ("program", self.ctx.paths.program)):
            edit = QLineEdit(str(path))
            edit.setReadOnly(True)
            edit.setAccessibleName(t(f"settings.path_{key}"))
            form.addRow(label(t(f"settings.path_{key}"), wrap=False), edit)
        self.card("settings.data", form, label(t("settings.data_help"), "muted"))

    # -- the icon on the desktop -----------------------------------------------------------------------------------------
    def _icon(self) -> None:
        t, now = self.t, shortcut.is_admin()
        self.admin = QCheckBox(t("settings.icon_admin"))
        self.admin.setChecked(True)
        self.b_icon = button(t("settings.icon_make"), self.make_icon)
        state = label(t("window.only_windows") if now is None else t("settings.icon_now", state=t("common.yes" if now else "common.no")), "muted")
        self.b_icon.setEnabled(now is not None)
        self.admin.setEnabled(now is not None)
        self.card("settings.icon", label(t("settings.icon_help"), "muted"), self.admin, row(self.b_icon), state)

    def make_icon(self) -> None:
        def go() -> None:
            if code := shortcut.create(self.ctx.paths.root, appicon.ico(), self.admin.isChecked()):
                raise DomainError(code)

        self.ctx.run(go, "settings.icon_made")

    # -- what every box does unless it was told something else ----------------------------------------------------------
    def _defaults(self) -> None:
        t = self.t
        self.defaults: dict[str, Any] = {}
        try:
            self.program = self.ctx.program()
        except DomainError as exc:
            self.card("settings.defaults", label(t.error(exc), "muted"))
            return
        form = QFormLayout()
        for name in DEFAULTS:
            box = self.defaults[name] = default_box(name, self.program.data["defaults"][name])
            box.setAccessibleName(t(f"panel.{name}"))
            box.setToolTip(t(f"panel.{name}_tip"))
            box.valueChanged.connect(lambda n, name=name: self._default(name, n))
            form.addRow(label(t(f"panel.{name}"), wrap=False), box)
        self.card("settings.defaults", label(t("settings.defaults_help"), "muted"), form, row(button(t("settings.defaults_reset"), self.reset_defaults)))

    def _default(self, name: str, value: float) -> None:
        if value != self.program.data["defaults"][name] and not self.change(lambda: self.program.set_default(name, value)):
            self._fill_defaults()

    def _fill_defaults(self) -> None:
        for name, box in self.defaults.items():
            box.blockSignals(True)
            box.setValue(self.program.data["defaults"][name])
            box.blockSignals(False)

    def reset_defaults(self) -> None:
        self.change(lambda: self.program.data.update(defaults={k: v[0] for k, v in DEFAULTS.items()}), "message.saved")
        self._fill_defaults()

    def _purge(self) -> None:
        if self.ctx.confirm(self.t("settings.purge"), self.t("settings.confirm_purge")):
            self.ctx.run(lambda: self.store.purge_logs(self.store.setting("privacy.log_retention_days")), "message.deleted")

    def refresh(self) -> None:
        """Nothing here changes by itself."""
