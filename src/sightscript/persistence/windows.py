# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The list of windows that the owner chose. It belongs to this computer, so it is kept with the settings and not with what was taught.

An entry: ``key`` (what was taught refers to it), ``number`` (Window 1, 2, ...; never changes), ``name`` (of the owner, may be empty),
``path`` and ``title`` of the window, ``icon`` that opens it, and ``unless``: the key of a window that hides this one from a run while it is open.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from ..domain.errors import DomainError
from .store import Store

EMPTY = {"name": "", "path": "", "title": "", "icon": "", "unless": ""}
MOST = 20


class WindowList:
    def __init__(self, store: Store) -> None:
        self.store = store

    def all(self) -> list[dict[str, Any]]:
        text = self.store.setting("windows.list")
        if text:
            return [{**EMPTY, **entry} for entry in json.loads(text)]
        return self._earlier() or [{**EMPTY, "key": "w1", "number": 1}]

    def _earlier(self) -> list[dict[str, Any]]:
        """Settings from before the list name exactly two windows, and the first was looked at only while the second was closed."""
        path, title, icon, first_path, first_title = (self.store.setting(f"windows.{k}") for k in ("client_path", "window_title", "icon_path", "launcher_path", "launcher_title"))
        if not any((path, title, icon, first_path, first_title)):
            return []
        return [{**EMPTY, "key": "launcher", "number": 1, "path": first_path, "title": first_title, "icon": icon, "unless": "game"}, {**EMPTY, "key": "game", "number": 2, "path": path, "title": title}]

    def get(self, key: str) -> dict[str, Any] | None:
        return next((e for e in self.all() if e["key"] == key), None)

    def _save(self, entries: list[dict[str, Any]]) -> None:
        self.store.set_setting("windows.list", json.dumps(entries, ensure_ascii=False))

    def add(self) -> str:
        """The lowest number that is free, and a key that was never used, so that old pictures do not get a strange window."""
        entries = self.all()
        if len(entries) >= MOST:
            raise DomainError("WINDOW_MANY", str(MOST))
        last = max([self.store.setting("windows.last"), *(int(e["key"][1:]) for e in entries if e["key"][1:].isdecimal())])
        taken = {e["number"] for e in entries}
        with self.store.tx():
            self.store.set_setting("windows.last", last + 1)
            self._save([*entries, {**EMPTY, "key": f"w{last + 1}", "number": next(n for n in range(1, MOST + 2) if n not in taken)}])
        return f"w{last + 1}"

    def change(self, key: str, **values: str) -> None:
        entries = self.all()
        for e in entries:
            if e["key"] == key:
                e |= {k: " ".join(v.split())[:40] if k == "name" else v for k, v in values.items()}
        self._save(entries)

    def remove(self, key: str) -> None:
        entries = [e for e in self.all() if e["key"] != key]
        if not entries:
            raise DomainError("WINDOW_LAST")
        for e in entries:
            if e["unless"] == key:
                e["unless"] = ""
        self._save(sorted(entries, key=lambda e: int(e["number"])))

    def chosen(self) -> Mapping[str, bool]:
        """Every key, and whether a window has been chosen for it."""
        return {e["key"]: bool(e["path"] or e["title"]) for e in self.all()}
