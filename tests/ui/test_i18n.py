# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""V18: complete English/Vietnamese texts for every key and every stable code the application can emit."""

import ast
import re
from pathlib import Path

import pytest

import sightscript
from sightscript.domain.config import SETTINGS
from sightscript.domain.errors import DomainError
from sightscript.i18n import Translator, catalog

pytestmark = pytest.mark.vplan("V18")
ROOT = Path(sightscript.__file__).parent
CODE = re.compile(r"[A-Z][A-Z0-9]*(_[A-Z0-9]+)+|[A-Z]{4,}")
TECHNICAL = {"PASS", "FAIL", "LOCALAPPDATA", "XDG_DATA_HOME", "SIGHTSCRIPT_HOME", "PYTHONPATH", "COMMIT", "ROLLBACK", "CREATE_NO_WINDOW", "GIT_TERMINAL_PROMPT", "HEAD", "LC_ALL",
             "SIGHTSCRIPT_NOTICE", "COUNT"}  # fmt: skip
PLAN = """nav.list|List|Danh sách
nav.logs|Activity Log|Nhật ký
nav.settings|Settings|Cài đặt"""


def fields(text):
    return sorted(re.findall(r"\{(\w+)\}", text))


def strings(path):
    """String constants, without docstrings."""
    tree = ast.parse(path.read_text("utf-8"))
    docs = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}
    return {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs}


def test_both_languages_have_the_same_keys_and_placeholders():
    en, vi = catalog("en"), catalog("vi")
    assert set(en) == set(vi)
    assert not [k for k in en if not en[k].strip() or not vi[k].strip()]
    assert not [k for k in en if fields(en[k]) != fields(vi[k])]


def test_vietnamese_is_translated():
    same = {k for k, v in catalog("en").items() if v == catalog("vi")[k]}
    assert same <= {"app.title", "col.character_id"}


def test_wording_of_the_plan():
    for line in PLAN.splitlines():
        key, en, vi = line.split("|")
        assert (catalog("en")[key], catalog("vi")[key]) == (en, vi)


def test_every_literal_key_exists():
    prefixes = {k.split(".")[0] for k in catalog("en")} - {"code", "windows", "ui", "privacy"}
    used = set()
    for path in (ROOT / "ui").rglob("*.py"):
        used |= {s for s in strings(path) if re.fullmatch(r"[a-z_]+\.[a-z_0-9]+", s) and s.split(".")[0] in prefixes}
    known = set(catalog("en"))
    built = {k for k in used if k.endswith("_") and any(x.startswith(k) for x in known)}  # f"training.kind_{kind}"
    assert len(used) > 200
    assert not used - set(SETTINGS) - known - built


def test_every_setting_has_a_text():
    need = {f"setting.{k}" for k in SETTINGS}
    assert not need - set(catalog("en"))


def test_every_stable_code_has_a_text():
    codes = set()
    for path in ROOT.rglob("*.py"):
        codes |= {s for s in strings(path) if CODE.fullmatch(s)}
    assert len(codes) > 90
    missing = {c for c in codes - TECHNICAL if f"code.{c}" not in catalog("en")}
    assert not missing, sorted(missing)


def test_formats_and_codes():
    en, vi = Translator("en", False), Translator("vi", False)
    assert (en.number(1_234_567), vi.number(1_234_567)) == ("1,234,567", "1.234.567")
    assert vi.duration(90_061) == "1ng 01:01:01"
    assert (en.duration(-60), en.duration(None)) == ("-00:01:00", "–")
    assert en.when("2030-01-02T03:04:05+00:00") == "Jan 2, 2030 03:04:05 UTC"
    assert vi.when("2030-01-02T03:04:05+00:00") == "02/01/2030 03:04:05 UTC"
    for plain in ("F001", "Twin Mill", "5", "NOTE"):  # NOTE: a name in capitals is not a code
        assert vi.code(plain) == plain == vi.value(plain)
    assert "[ACCOUNT_NOT_FOUND]" in vi.error(DomainError("ACCOUNT_NOT_FOUND"))  # the code itself is never translated


def test_missing_text_falls_back_to_english_and_is_logged(monkeypatch, caplog):
    from sightscript import i18n

    monkeypatch.setattr(i18n, "catalog", lambda lang: {"a.b": "Hello"} if lang == "en" else {})
    t = Translator("vi")
    assert (t("a.b"), t("x.y")) == ("Hello", "x.y")
    assert t.missing == {"a.b", "x.y"} and "a.b" in caplog.text
