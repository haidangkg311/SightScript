# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Editable settings with type/range validation."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .errors import DomainError


@dataclass(frozen=True)
class SettingSpec:
    key: str
    default: Any
    kind: type
    minimum: float | None = None
    maximum: float | None = None
    choices: tuple[Any, ...] | None = None
    section: str = "general"
    check: Callable[[Any], bool] | None = None

    def validate(self, value: Any) -> Any:
        if self.kind is int and (isinstance(value, bool) or not isinstance(value, int)):
            raise DomainError("SETTING_INVALID", self.key, key=self.key)
        if self.kind is float and isinstance(value, int) and not isinstance(value, bool):
            value = float(value)
        if not isinstance(value, self.kind):
            raise DomainError("SETTING_INVALID", self.key, key=self.key)
        number: Any = value
        if self.minimum is not None and number < self.minimum:
            raise DomainError("SETTING_RANGE", self.key, key=self.key)
        if self.maximum is not None and number > self.maximum:
            raise DomainError("SETTING_RANGE", self.key, key=self.key)
        if self.choices is not None and value not in self.choices:
            raise DomainError("SETTING_CHOICE", self.key, key=self.key)
        if self.check is not None and not self.check(value):
            raise DomainError("SETTING_INVALID", self.key, key=self.key)
        return value


def _is_shortcut(text: str) -> bool:
    """At least one modifier and one key, so that ordinary typing can never trigger it."""
    *modifiers, key = text.split("+")
    return bool(modifiers) and all(m in ("Ctrl", "Alt", "Shift", "Meta") for m in modifiers) and bool(re.fullmatch(r"[A-Z0-9]|F([1-9]|1[0-2])|Esc|Pause", key))


def _s(key: str, default: Any, lo: float | None = None, hi: float | None = None, **kw: Any) -> SettingSpec:
    return SettingSpec(key, default, type(default), lo, hi, section=key.split(".")[0], **kw)


SETTINGS: dict[str, SettingSpec] = {
    s.key: s
    for s in (
        _s("windows.client_path", ""),
        _s("windows.window_title", ""),
        _s("windows.icon_path", ""),
        _s("windows.launcher_path", ""),
        _s("windows.launcher_title", ""),
        _s("windows.behind", True),
        _s("windows.list", ""),  # see persistence/windows.py; the paths and titles above are only read while this is empty
        _s("windows.last", 0),
        _s("privacy.log_retention_days", 30, 1, 3650),
        _s("ui.sight", True),
        _s("ui.recent", ""),  # functions and mains that were used last, as JSON
        _s("ui.panel", False),  # the owner has opened the panel: it is there from the start
        _s("ui.sight_at", ""),  # where the owner has put the bar of a run: "x,y"
        _s("ui.stop_hotkey", "Ctrl+Shift+X", check=_is_shortcut),
    )
}


def spec_for(key: str) -> SettingSpec:
    try:
        return SETTINGS[key]
    except KeyError:
        raise DomainError("SETTING_UNKNOWN", key, key=key) from None
