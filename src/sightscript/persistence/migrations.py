# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Incremental schema migrations. Never edit a released entry; append a new one."""

from __future__ import annotations

START = """
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1);
CREATE TABLE accounts (
  account_uuid TEXT PRIMARY KEY, character_id TEXT NOT NULL UNIQUE, name TEXT NOT NULL, kingdom TEXT NOT NULL,
  account_ref TEXT NOT NULL DEFAULT '', declared_slots INTEGER NOT NULL DEFAULT 0, position INTEGER NOT NULL DEFAULT 0);
CREATE TABLE variables (name TEXT PRIMARY KEY, number REAL, text TEXT NOT NULL, written_at TEXT NOT NULL);
CREATE TABLE audit_log (
  id INTEGER PRIMARY KEY, timestamp TEXT NOT NULL, correlation_id TEXT NOT NULL, session_id TEXT, account_uuid TEXT,
  stable_code TEXT NOT NULL, severity TEXT NOT NULL, context TEXT NOT NULL);
CREATE INDEX audit_by_code ON audit_log (stable_code);
CREATE TRIGGER audit_no_update BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER audit_no_delete BEFORE DELETE ON audit_log
  WHEN NOT EXISTS (SELECT 1 FROM meta WHERE key = 'retention_cutoff' AND OLD.timestamp < value)
  BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
"""

FIRST = 4  # the number of the first published schema
MIGRATIONS: tuple[str, ...] = (START,)
SCHEMA_VERSION = FIRST + len(MIGRATIONS) - 1
