# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Serialized SQLite repository. One writer lock, short explicit transactions."""

from __future__ import annotations

import json
import shutil
import sqlite3
import threading
import uuid
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any

from ..domain.clock import Clock, SystemClock, iso
from ..domain.config import spec_for
from ..domain.errors import DomainError
from .migrations import FIRST, MIGRATIONS, SCHEMA_VERSION

REDACT = ("password", "passwd", "secret", "token", "cookie", "otp", "credential", "text", "email")
Row = dict[str, Any]


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex}"


def redact(context: Mapping[str, Any]) -> Row:
    out: Row = {}
    for key, value in context.items():
        if any(word in key.casefold() for word in REDACT):
            out[key] = "[redacted]"
        elif isinstance(value, Mapping):
            out[key] = redact(value)
        else:
            out[key] = value
    return out


class Store:
    def __init__(self, path: Path | str, clock: Clock | None = None) -> None:
        self.path = path
        self.clock: Clock = clock or SystemClock()
        self._lock = threading.RLock()
        self._depth = 0
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        if path != ":memory:":
            self._db.execute("PRAGMA journal_mode = WAL")
            self._db.execute("PRAGMA synchronous = NORMAL")
        try:
            self._migrate()
        except BaseException:
            self._db.close()
            raise

    # -- infrastructure -------------------------------------------------
    def close(self) -> None:
        with self._lock:
            self._db.close()

    @contextmanager
    def tx(self) -> Iterator[None]:
        """Atomic block; nested blocks join the outer transaction."""
        with self._lock:
            if self._depth == 0:
                self._db.execute("BEGIN IMMEDIATE")
            self._depth += 1
            try:
                yield
            except BaseException:
                self._depth -= 1
                if self._depth == 0:
                    self._db.execute("ROLLBACK")
                raise
            self._depth -= 1
            if self._depth == 0:
                self._db.execute("COMMIT")

    def run(self, sql: str, args: Iterable[Any] | Mapping[str, Any] = ()) -> int:
        with self._lock:
            return self._db.execute(sql, args if isinstance(args, Mapping) else tuple(args)).rowcount

    def all(self, sql: str, args: Iterable[Any] = ()) -> list[Row]:
        with self._lock:
            return [dict(r) for r in self._db.execute(sql, tuple(args))]

    def one(self, sql: str, args: Iterable[Any] = ()) -> Row | None:
        rows = self.all(sql, args)
        return rows[0] if rows else None

    def insert(self, table: str, row: Mapping[str, Any], replace: bool = False) -> None:
        cols = ", ".join(row)
        marks = ", ".join("?" for _ in row)
        self.run(f"INSERT {'OR REPLACE ' if replace else ''}INTO {table} ({cols}) VALUES ({marks})", row.values())

    def update(self, table: str, where: Mapping[str, Any], values: Mapping[str, Any]) -> int:
        sets = ", ".join(f"{k} = ?" for k in values)
        cond = " AND ".join(f"{k} = ?" for k in where)
        return self.run(f"UPDATE {table} SET {sets} WHERE {cond}", (*values.values(), *where.values()))

    @property
    def schema_version(self) -> int:
        return int(self._db.execute("PRAGMA user_version").fetchone()[0])

    def _migrate(self) -> None:
        version = self.schema_version
        if version > SCHEMA_VERSION:
            raise DomainError("DB_TOO_NEW", f"{version}>{SCHEMA_VERSION}")
        if 0 < version < SCHEMA_VERSION and self.path != ":memory:":
            self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            shutil.copy2(self.path, f"{self.path}.v{version}.bak")
        for number, change in enumerate(MIGRATIONS, FIRST):
            if number <= version:
                continue
            script = f"BEGIN IMMEDIATE;\n{change}\nPRAGMA user_version = {number};\nCOMMIT;"
            try:
                self._db.executescript(script)
            except sqlite3.Error:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise

    # -- settings -------------------------------------------------------
    def setting(self, key: str) -> Any:
        spec = spec_for(key)
        row = self.one("SELECT value FROM app_settings WHERE key = ?", (key,))
        if row is None:
            return spec.default
        try:
            return spec.validate(json.loads(row["value"]))
        except (ValueError, DomainError):
            return spec.default

    def set_setting(self, key: str, value: Any) -> None:
        spec = spec_for(key)
        value = spec.validate(value)
        with self.tx():
            self.run(
                "INSERT INTO app_settings (key, value) VALUES (?, ?) "
                "ON CONFLICT (key) DO UPDATE SET value = excluded.value, revision = revision + 1",
                (key, json.dumps(value)),
            )
            self.audit("SETTING_CHANGED", key=key, value=value)

    def meta(self, key: str, default: str = "") -> str:
        row = self.one("SELECT value FROM meta WHERE key = ?", (key,))
        return row["value"] if row else default

    def set_meta(self, key: str, value: str) -> None:
        self.insert("meta", {"key": key, "value": value}, replace=True)

    # -- audit ----------------------------------------------------------
    def audit(
        self, code: str, severity: str = "INFO", *, correlation: str = "", session: str | None = None,
        account: str | None = None, **context: Any,
    ) -> None:  # fmt: skip
        self.insert(
            "audit_log",
            {
                "timestamp": iso(self.clock.now_utc()), "correlation_id": correlation, "session_id": session,
                "account_uuid": account, "stable_code": code, "severity": severity,
                "context": json.dumps(redact(context), default=str, sort_keys=True),
            },
        )  # fmt: skip

    def purge_logs(self, retention_days: int) -> int:
        cutoff = iso(self.clock.now_utc() - timedelta(days=retention_days))
        with self.tx():
            self.set_meta("retention_cutoff", cutoff or "")
            removed = self.run("DELETE FROM audit_log WHERE timestamp < ?", (cutoff,))
            self.run("DELETE FROM meta WHERE key = 'retention_cutoff'")
        return removed

    # -- accounts -------------------------------------------------------
    def accounts(self) -> list[Row]:
        return self.all("SELECT * FROM accounts ORDER BY position, character_id")

    def account(self, account_uuid: str) -> Row:
        row = self.one("SELECT * FROM accounts WHERE account_uuid = ?", (account_uuid,))
        if row is None:
            raise DomainError("ACCOUNT_NOT_FOUND", account_uuid)
        return row

    def save_account(self, *, character_id: str, name: str, kingdom: str = "", account_ref: str = "", account_uuid: str | None = None) -> str:
        character_id, name, kingdom = character_id.strip(), name.strip(), kingdom.strip()
        if not (character_id and name):
            raise DomainError("ACCOUNT_INCOMPLETE")
        clash = self.one("SELECT account_uuid FROM accounts WHERE character_id = ?", (character_id,))
        if clash and clash["account_uuid"] != account_uuid:
            raise DomainError("ACCOUNT_DUPLICATE_ID", character_id)
        values = {"character_id": character_id, "name": name, "kingdom": kingdom, "account_ref": account_ref}
        with self.tx():
            if account_uuid is None:
                account_uuid = new_id("acc")
                self.insert("accounts", {"account_uuid": account_uuid, "position": len(self.accounts()), "declared_slots": 0, **values})
            else:
                self.account(account_uuid)
                self.update("accounts", {"account_uuid": account_uuid}, values)
            self.audit("ACCOUNT_SAVED", account=account_uuid)
        return account_uuid

    def delete_account(self, account_uuid: str) -> None:
        self.account(account_uuid)
        with self.tx():
            try:
                self.run("DELETE FROM accounts WHERE account_uuid = ?", (account_uuid,))
            except sqlite3.IntegrityError as exc:
                raise DomainError("ACCOUNT_HAS_HISTORY", account_uuid) from exc
            self.audit("ACCOUNT_DELETED", "WARNING", account=account_uuid)

    # -- variables of the owner; the newest value replaces the one before
    def variables(self) -> list[Row]:
        return self.all("SELECT * FROM variables ORDER BY name")

    def set_variable(self, name: str, value: float | str) -> None:
        number, text = (None, value) if isinstance(value, str) else (float(value), "")
        self.insert("variables", {"name": name, "number": number, "text": text, "written_at": iso(self.clock.now_utc())}, replace=True)

    def rename_variable(self, name: str, new: str) -> None:
        self.run("UPDATE variables SET name = ? WHERE name = ?", (new, name))

    def delete_variable(self, name: str) -> None:
        self.run("DELETE FROM variables WHERE name = ?", (name,))
