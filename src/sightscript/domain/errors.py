# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Domain errors carry a stable code; the UI translates ``error.<code>``."""

from __future__ import annotations


class DomainError(ValueError):
    def __init__(self, code: str, detail: str = "", **context: object) -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail
        self.context = context
