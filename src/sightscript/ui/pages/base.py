# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget

from ..context import Context
from ..widgets import Card, label


class Page(QScrollArea):
    """Scrollable page. ``build`` creates widgets once, ``refresh`` re-reads the store."""

    key = ""

    def __init__(self, ctx: Context) -> None:
        super().__init__()
        self.ctx, self.t = ctx, ctx.t
        self.setWidgetResizable(True)
        body = QWidget()
        body.setObjectName("body")
        self.box = QVBoxLayout(body)
        self.box.setContentsMargins(12, 14, 12, 14)
        self.box.setSpacing(12)
        self.box.addWidget(label(self.heading(), "pageTitle"))
        self.build()
        self.box.addStretch(1)
        self.setWidget(body)

    def heading(self) -> str:
        return self.t(f"nav.{self.key}")

    def build(self) -> None:
        raise NotImplementedError

    def refresh(self) -> None:
        raise NotImplementedError

    def card(self, title: str, *items: Any) -> Card:
        card = Card(self.t(title) if title else "").add(*items)
        self.box.addWidget(card)
        return card

    @property
    def store(self) -> Any:
        return self.ctx.store

    def names(self) -> dict[str, str]:
        return {a["account_uuid"]: a["character_id"] for a in self.store.accounts()}
