# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
from __future__ import annotations

import os
import sys
from datetime import UTC, datetime

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32":  # without a screen Qt does not look for the letters of Windows itself, and draws a wide box for each
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "Fonts"))

from sightscript.persistence.store import Store
from tests.fakes import FakeClock

T0 = datetime(2030, 1, 1, 10, 0, tzinfo=UTC)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(T0)


@pytest.fixture
def store(clock):
    s = Store(":memory:", clock)
    yield s
    s.close()


@pytest.fixture(autouse=True)
def _isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGHTSCRIPT_HOME", str(tmp_path / "home"))


def pytest_collection_modifyitems(items):
    """Test-plan IDs go into the JUnit file, so the regression report counts what really ran."""
    for item in items:
        for mark in item.iter_markers("vplan"):
            item.user_properties.extend(("vplan", v) for v in mark.args)
