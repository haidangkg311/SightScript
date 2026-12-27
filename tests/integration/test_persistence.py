# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""V19: transactions, migrations and privacy."""

import sqlite3

import pytest

from sightscript.domain.errors import DomainError
from sightscript.paths import DataPaths, Preferences, atomic_write
from sightscript.persistence.migrations import MIGRATIONS, SCHEMA_VERSION
from sightscript.persistence.store import Store, redact
from sightscript.persistence.windows import EMPTY, WindowList


def add(store, cid="F001", **kw):
    return store.save_account(character_id=cid, name=kw.pop("name", "A"), **kw)


@pytest.mark.vplan("V19")
def test_interrupted_write_rolls_back(store):
    add(store)
    with pytest.raises(RuntimeError), store.tx():
        store.run("UPDATE accounts SET name = 'half'")
        with store.tx():
            store.set_meta("x", "1")
        raise RuntimeError("power loss")
    assert store.accounts()[0]["name"] == "A" and store.meta("x") == ""


@pytest.mark.vplan("V19")
def test_a_later_schema_keeps_the_data_and_makes_a_backup(tmp_path, monkeypatch):
    path = tmp_path / "x.db"
    old = Store(path)
    add(old, name="Old")
    old.close()
    monkeypatch.setattr("sightscript.persistence.store.MIGRATIONS", (*MIGRATIONS, "CREATE TABLE more (a);"))
    monkeypatch.setattr("sightscript.persistence.store.SCHEMA_VERSION", SCHEMA_VERSION + 1)
    store = Store(path)
    assert store.schema_version == SCHEMA_VERSION + 1 and store.accounts()[0]["name"] == "Old" and store.all("SELECT * FROM more") == []
    store.close()
    assert (tmp_path / f"x.db.v{SCHEMA_VERSION}.bak").exists()


@pytest.mark.vplan("V19")
def test_failed_migration_leaves_old_version_and_newer_db_is_refused(tmp_path, monkeypatch):
    path = tmp_path / "x.db"
    Store(path).close()
    monkeypatch.setattr("sightscript.persistence.store.MIGRATIONS", (*MIGRATIONS, "CREATE TABLE ok (a); CREATE TABLE meta (b);"))
    monkeypatch.setattr("sightscript.persistence.store.SCHEMA_VERSION", SCHEMA_VERSION + 1)
    with pytest.raises(sqlite3.Error):
        Store(path)
    monkeypatch.undo()
    store = Store(path)
    assert store.schema_version == SCHEMA_VERSION and not store.all("SELECT * FROM sqlite_master WHERE name = 'ok'")
    store.run("PRAGMA user_version = 99")
    store.close()
    with pytest.raises(DomainError, match="DB_TOO_NEW"):
        Store(path)


@pytest.mark.vplan("V19")
def test_audit_is_append_only_redacted_and_has_retention(store, clock):
    store.audit("X", password="hunter2", nested={"api_token": "abc", "ok": 1}, text="private words")
    row = store.one("SELECT * FROM audit_log")
    assert "hunter2" not in row["context"] and "abc" not in row["context"] and "private" not in row["context"]
    for sql in ("UPDATE audit_log SET stable_code = 'Y'", "DELETE FROM audit_log"):
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            store.run(sql)
    clock.advance(31 * 86400)
    store.audit("NEW")
    assert store.purge_logs(30) == 1
    assert [r["stable_code"] for r in store.all("SELECT stable_code FROM audit_log")] == ["NEW"]
    assert redact({"Session_Cookie": 1, "a": 2}) == {"Session_Cookie": "[redacted]", "a": 2}


def test_accounts(store):
    uid = add(store)
    with pytest.raises(DomainError, match="ACCOUNT_DUPLICATE_ID"):
        add(store)
    twin = add(store, "F002")  # the same name is fine: the ID tells them apart
    with pytest.raises(DomainError, match="ACCOUNT_INCOMPLETE"):
        add(store, " ")
    add(store, account_uuid=uid, name="Renamed", kingdom="K")
    assert store.account(uid)["name"] == "Renamed" and uid.startswith("acc-")
    store.delete_account(twin)
    assert [a["account_uuid"] for a in store.accounts()] == [uid]
    with pytest.raises(DomainError, match="ACCOUNT_NOT_FOUND"):
        store.account(twin)


def test_what_the_application_does_not_know_stays(tmp_path, clock):
    """Tables and settings that this version does not use are not touched."""
    path = tmp_path / "live.db"
    old = Store(path, clock)
    uid = add(old)
    old.insert("app_settings", {"key": "of.another_version", "value": "5"})
    old.run("CREATE TABLE other (account_uuid TEXT REFERENCES accounts)")
    old.run("INSERT INTO other VALUES (?)", (uid,))
    old.set_variable("$food", 5.0)
    old.close()
    again = Store(path, clock)
    assert again.accounts()[0]["account_uuid"] == uid and again.variables()[0]["number"] == 5
    add(again, account_uuid=uid, name="B")
    assert len(again.all("SELECT * FROM other")) == 1 and again.all("SELECT * FROM app_settings")
    again.close()


def test_preferences_and_atomic_write(tmp_path, monkeypatch):
    p = Preferences(tmp_path / "p.json")
    assert p.get("language") == "en" and p.get("theme") == "dark"
    p.set("language", "vi")
    assert Preferences(tmp_path / "p.json").get("language") == "vi"
    with pytest.raises(ValueError):
        p.set("language", "xx")
    (tmp_path / "p.json").write_text("{broken")
    assert Preferences(tmp_path / "p.json").get("language") == "en"
    atomic_write(tmp_path / "f", b"one")
    monkeypatch.setattr("os.replace", lambda *_: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(OSError):
        atomic_write(tmp_path / "f", b"two")
    assert (tmp_path / "f").read_bytes() == b"one" and len(list(tmp_path.iterdir())) == 2


def test_the_data_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("SIGHTSCRIPT_HOME", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert DataPaths.default().root == tmp_path / "sightscript"
    monkeypatch.setenv("SIGHTSCRIPT_HOME", str(tmp_path / "x"))
    assert DataPaths.default().root == tmp_path / "x"


def test_the_two_windows_of_earlier_versions_become_the_list(store):
    windows = WindowList(store)
    assert windows.all() == [{**EMPTY, "key": "w1", "number": 1}] and windows.chosen() == {"w1": False}
    for key, value in {"client_path": "C:/G.exe", "window_title": "G", "icon_path": "C:/i.lnk", "launcher_path": "C:/L.exe", "launcher_title": "L"}.items():
        store.set_setting(f"windows.{key}", value)
    first, second = windows.all()
    assert (first["key"], first["number"], first["title"], first["icon"], first["unless"]) == ("launcher", 1, "L", "C:/i.lnk", "game")
    assert (second["key"], second["number"], second["path"], second["unless"]) == ("game", 2, "C:/G.exe", "")
    assert windows.add() == "w1" and [e["number"] for e in windows.all()] == [1, 2, 3] and store.setting("windows.client_path") == "C:/G.exe"
    windows.remove("game")
    assert windows.get("launcher")["unless"] == "" and windows.add() == "w2" and [(e["key"], e["number"]) for e in windows.all()] == [("launcher", 1), ("w1", 3), ("w2", 2)]
    for key in ("launcher", "w1"):
        windows.remove(key)
    with pytest.raises(DomainError, match="WINDOW_LAST"):
        windows.remove("w2")
    for _n in range(19):
        windows.add()
    with pytest.raises(DomainError, match="WINDOW_MANY"):
        windows.add()
