# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""English/Vietnamese texts with runtime switching. Missing texts fall back to English and are logged."""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..domain.clock import from_iso
from ..domain.errors import DomainError

LANGUAGES = {"en": "English", "vi": "Tiếng Việt"}
log = logging.getLogger(__name__)
_CODE = re.compile(r"[A-Z][A-Z0-9_]*(:.*)?(,[A-Z][A-Z0-9_]*(:.*)?)*")


@lru_cache
def catalog(language: str) -> dict[str, str]:
    data: dict[str, str] = json.loads((Path(__file__).with_name(f"{language}.json")).read_text("utf-8"))
    return data


class Translator:
    def __init__(self, language: str = "en", local_time: bool = True) -> None:
        if language not in LANGUAGES:
            raise ValueError(language)
        self.language = language
        self.local_time = local_time
        self.missing: set[str] = set()

    def __call__(self, key: str, **values: Any) -> str:
        text = catalog(self.language).get(key)
        if text is None:
            text = catalog("en").get(key)
            if key not in self.missing:
                self.missing.add(key)
                log.warning("missing translation %s for %s", key, self.language)
        if text is None:
            return key
        return text.format(**values) if values else text

    def code(self, code: object) -> str:
        """Readable text for a stable code. ``HEAD:detail`` keeps the detail, comma lists are translated one by one."""
        raw = str(code or "")
        if not _CODE.fullmatch(raw):
            return raw  # names, IDs and numbers are never translated
        if "," in raw:
            return ", ".join(self.code(part) for part in raw.split(","))
        head, _, detail = raw.partition(":")
        text = self(f"code.{head}")
        text = head if text == f"code.{head}" else text
        if not detail:
            return text
        known = f"code.{detail}" in catalog("en")
        return f"{text}: {self.code(detail) if known else detail}"

    def value(self, raw: object) -> str:
        """Log and list values may be codes, IDs or names: only codes with a text are translated."""
        text = str(raw)
        return self.code(text) if f"code.{text.partition(':')[0]}" in catalog("en") else text

    def error(self, exc: DomainError) -> str:
        """Translated message; the stable code stays visible so that logs and reports can be matched."""
        detail = exc.detail
        shown = self.code(detail) if f"code.{detail}" in catalog("en") else detail
        return f"{self.code(exc.code)} [{exc.code}]" + (f" – {shown}" if shown else "")

    # -- locale formats ------------------------------------------------------------
    def number(self, value: int | None) -> str:
        if value is None:
            return "–"
        text = f"{value:,}"
        return text.replace(",", ".") if self.language == "vi" else text

    def duration(self, seconds: float | None) -> str:
        if seconds is None:
            return "–"
        value = abs(int(seconds))
        days, rest = divmod(value, 86_400)
        text = f"{rest // 3600:02d}:{rest // 60 % 60:02d}:{rest % 60:02d}"
        if days:
            text = f"{days}{self('unit.day')} {text}"
        return f"-{text}" if seconds < 0 else text

    def when(self, value: str | datetime | None) -> str:
        moment = from_iso(value) if isinstance(value, str) else value
        if moment is None:
            return "–"
        moment = moment.astimezone() if self.local_time else moment.astimezone(UTC)
        if self.language == "vi":
            text = moment.strftime("%d/%m/%Y %H:%M:%S")
        else:
            text = f"{moment.strftime('%b')} {moment.day}, {moment.strftime('%Y %H:%M:%S')}"
        return text if self.local_time else f"{text} UTC"
