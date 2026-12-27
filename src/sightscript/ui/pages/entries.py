# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QFormLayout, QLineEdit

from ..widgets import Table, button, label, row
from .base import Page

FIELDS = {"character_id": "col.character_id", "name": "col.name", "kingdom": "col.kingdom", "account_ref": "accounts.ref"}


class ListPage(Page):
    """IDs and names that the owner uses often. The store calls them accounts, as in the first version."""

    key = "list"

    def build(self) -> None:
        t = self.t
        self.uid: str | None = None
        self.table = Table([t(k) for k in FIELDS.values()], 200, t("nav.list"))
        self.table.chosen.connect(self._load)
        self.card("accounts.list", self.table, row(button(t("action.new"), lambda: self._load(None)), button(t("action.delete"), self._delete)))
        self.fields = {key: QLineEdit() for key in FIELDS}
        form = QFormLayout()
        for key, widget in self.fields.items():
            widget.setAccessibleName(t(FIELDS[key]))
            form.addRow(label(t(FIELDS[key]), wrap=False), widget)
        self.card("accounts.edit", label(t("accounts.help"), "muted"), form, row(button(t("action.save"), self._save, "primary")))

    def _load(self, uid: str | None) -> None:
        self.uid = uid
        account: dict[str, Any] = self.store.account(uid) if uid else {}
        if uid is None:
            self.table.clearSelection()
        for key, widget in self.fields.items():
            widget.setText(account.get(key, ""))

    def _save(self) -> None:
        def save() -> None:
            self.uid = self.store.save_account(account_uuid=self.uid, **{key: widget.text() for key, widget in self.fields.items()})

        self.ctx.run(save, "message.saved")

    def _delete(self) -> None:
        if self.uid and self.ctx.confirm(self.t("action.delete"), self.t("accounts.confirm_delete", id=self.fields["character_id"].text())):
            uid = self.uid
            if self.ctx.run(lambda: self.store.delete_account(uid), "message.deleted"):
                self._load(None)

    def refresh(self) -> None:
        self.table.fill([(a["account_uuid"], [a[key] for key in FIELDS]) for a in self.store.accounts()])
