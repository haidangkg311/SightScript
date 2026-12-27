# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
from __future__ import annotations

import json

from PySide6.QtWidgets import QLineEdit, QPlainTextEdit

from ...paths import atomic_write
from ..widgets import Choice, Table, button, label, row
from .base import Page

TONE = {"WARNING": "warn", "ERROR": "bad", "CRITICAL": "bad"}
LIMIT = 500


class LogPage(Page):
    key = "logs"

    def build(self) -> None:
        t = self.t
        self.account = Choice([(None, t("common.all")), *self.ctx.account_options()])
        self.severity = Choice([(None, t("common.all")), *((s, t.code(s)) for s in ("INFO", "WARNING", "ERROR", "CRITICAL"))])
        self.code = QLineEdit()
        self.code.setPlaceholderText(t("logs.code_hint"))
        self.code.setAccessibleName(t("logs.code_hint"))
        self.account.setAccessibleName(t("col.account"))
        self.severity.setAccessibleName(t("col.severity"))
        for w in (self.account, self.severity):
            w.currentIndexChanged.connect(lambda _i: self.refresh())
        self.code.textChanged.connect(lambda _t: self.refresh())
        self.table = Table([t("col.time"), t("col.severity"), t("col.event"), t("col.code"), t("col.account"), t("col.details")], 380, t("nav.logs"))
        self.table.chosen.connect(self._show)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setMinimumHeight(130)
        self.detail.setAccessibleName(t("col.details"))
        self.card("logs.events", row(label(t("col.account"), wrap=False), self.account, label(t("col.severity"), wrap=False), self.severity, self.code,
                                     button(t("logs.export"), self._export)), self.table, self.detail)  # fmt: skip
        self.rows: dict[int, dict[str, object]] = {}

    def query(self, limit: int = LIMIT) -> list[dict[str, object]]:
        where, args = ["1 = 1"], []
        if self.account.value():
            where.append("account_uuid = ?")
            args.append(self.account.value())
        if self.severity.value():
            where.append("severity = ?")
            args.append(self.severity.value())
        text = self.code.text().strip()
        if text:
            where.append("(instr(stable_code, ?) > 0 OR correlation_id = ? OR session_id = ?)")
            args += [text.upper(), text, text]
        return self.store.all(f"SELECT * FROM audit_log WHERE {' AND '.join(where)} ORDER BY id DESC LIMIT ?", (*args, limit))

    def _show(self, key: int | None) -> None:
        r = self.rows.get(key or -1)
        self.detail.setPlainText(json.dumps({**r, "context": json.loads(str(r["context"]))}, indent=2, ensure_ascii=False) if r else "")

    def _export(self) -> None:
        path = self.ctx.save_file(self.t("logs.export"), "activity-log.jsonl", "JSON Lines (*.jsonl)")
        if path:
            lines = [json.dumps(r, ensure_ascii=False) for r in self.query(1_000_000)]
            self.ctx.run(lambda: atomic_write(path, ("\n".join(lines) + "\n").encode()), "message.exported")

    def refresh(self) -> None:
        t, names = self.t, self.names()
        self.account.set_options([(None, t("common.all")), *self.ctx.account_options()])
        rows = self.query()
        self.rows = {int(str(r["id"])): r for r in rows}
        out = []
        for r in rows:
            context = json.loads(str(r["context"]))
            text = ", ".join(f"{k}={t.value(v) if isinstance(v, str) else v}" for k, v in context.items() if v not in (None, ""))
            code, severity = str(r["stable_code"]), str(r["severity"])
            out.append((r["id"], (t.when(str(r["timestamp"])), (t.code(severity), TONE.get(severity, "")), t.code(code), code,
                                  names.get(str(r["account_uuid"]), ""), text)))  # fmt: skip
        self.table.fill(out)
