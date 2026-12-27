# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
from __future__ import annotations

import sys

import pytest
from PySide6.QtCore import QEvent
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QApplication

from sightscript.paths import DataPaths
from sightscript.ui.main import MainWindow


@pytest.fixture(scope="session")
def qt():
    app = QApplication.instance() or QApplication([])
    letters = QFontMetrics(app.font())
    assert letters.horizontalAdvance("iiii") < letters.horizontalAdvance("WWWW"), "Qt has found no fonts, so nothing about the layout can be tested"
    return app


@pytest.fixture(autouse=True)
def _no_silent_errors(monkeypatch):
    """Qt only prints an exception raised in a slot and goes on. Here it fails the test."""
    seen = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, value, _trace: seen.append(f"{kind.__name__}: {value}"))
    yield
    assert seen == []


@pytest.fixture
def make_window(qt, tmp_path):
    """Windows without native dialogs. Every text used in a test must exist in both languages."""
    opened = []

    def make(language=None, *, home="home", yes=True):
        w = MainWindow(DataPaths(tmp_path / home), language)
        w.asked = []

        w.ctx.confirm = lambda title, text: (w.asked.append((title, text)), yes)[1]
        w.ctx.open_file = w.ctx.save_file = w.ctx.choose_icon = w.ctx.ask_text = w.ctx.choose = w.ctx.ask_option = lambda *a: None
        w.show()
        opened.append(w)
        return w

    yield make
    for w in opened:
        missing = w.t.missing
        if w.isVisible():
            w.close()
        w.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        assert not missing


@pytest.fixture
def window(make_window):
    return make_window()
