# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""V18, V22, V25: the desktop application, driven through its widgets on the offscreen platform."""

import json
import sys

import numpy as np
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QApplication, QComboBox, QDoubleSpinBox, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSpinBox

from sightscript import cli, update
from sightscript.backends.windows import shortcut
from sightscript.paths import DataPaths
from sightscript.ui import appicon
from sightscript.ui.context import SettingsForm
from sightscript.ui.main import PAGES, MainWindow, icon_here, run_gui
from sightscript.ui.widgets import THEMES, Table
from tests.pretend import component
from tests.ui.desktop import wait_for

KEYS = [p.key for p in PAGES]


def press(page, text):
    """Click the visible, enabled button with this caption."""
    found = [b for b in page.findChildren(QPushButton) if b.text() == text and b.isVisibleTo(page) and b.isEnabled()]
    assert found, f"no enabled button {text!r}"
    QTest.mouseClick(found[0], Qt.MouseButton.LeftButton)


def settle(n=6):
    for _ in range(n):
        QApplication.processEvents()


def activate(window):
    window.activateWindow()
    QApplication.setActiveWindow(window)
    QTest.qWait(20)


def fill(w):
    page = w.show_page("list")
    for number in ("1001", "1002"):
        page._load(None)
        page.fields["character_id"].setText(number)
        page.fields["name"].setText("Farm")
        press(page, w.t("action.save"))


# -- shell -------------------------------------------------------------------------------
@pytest.mark.vplan("V18")
def test_english_first_switch_without_restart_and_persistence(make_window):
    w = make_window()
    assert w.t.language == "en" and w.banner.text() == "Nothing is running" and KEYS[:3] == ["tables", "run", "teach"]
    w.show_page("list")
    runtime = w.ctx.runtime
    w.language.setCurrentIndex(1)
    settle()
    assert w.t.language == "vi" and w.banner.text() == "Đang rảnh"
    assert w.nav.currentRow() == KEYS.index("list") and w.ctx.runtime is runtime  # nothing restarted
    w.close()
    assert make_window().t.language == "vi"


@pytest.mark.vplan("V18")
@pytest.mark.parametrize("language", ["en", "vi"])
@pytest.mark.parametrize(("size", "stretch"), [((960, 600), 100), ((1360, 860), 100), ((960, 600), 135)])
def test_no_clipped_text_on_any_page(qt, make_window, request, language, size, stretch):
    """``stretch``: the letters of other systems are wider, and before the style of the application applies they are smaller."""
    if stretch != 100:
        usual, wide = qt.font(), QFont(qt.font())
        wide.setStretch(stretch)
        wide.setPixelSize(7)
        qt.setFont(wide)
        request.addfinalizer(lambda: qt.setFont(usual))
    w = make_window(language=language)
    w.resize(*size)
    fill(w)
    w.show_page("teach").add_opening()
    component(w.ctx.program(), "farm", "id go run", "1001 1002")
    w.ctx.program().add_unknown(np.zeros((90, 160, 3), np.uint8), "2030-01-01T10:00:00+00:00", "f1", "n1", "NOTHING_SEEN", "game")
    assert w.nav.sizeHintForColumn(0) <= w.nav.width()
    settle()
    short = [(x.text(), x.width(), x.sizeHint().width()) for x in (w.banner, w.b_reload, w.b_update, w.emergency) if x.width() < x.sizeHint().width()]
    assert not short, (w.font().family(), w.nav.width())
    assert w.nav.visualItemRect(w.nav.item(w.nav.count() - 1)).bottom() <= w.nav.viewport().height()
    for key in KEYS:
        page = w.show_page(key)
        views = [()] if key not in ("teach", "tables") else [(n,) for n in range(3)] if key == "tables" else [(0, None), (0, ""), (0, "n1"), (0, "n2"), *((1, n) for n in range(3))]
        for number in views:
            if number:
                page.tabs.setCurrentIndex(number[0])
                if key == "teach":
                    page.pictures.tabs.setCurrentIndex(number[1]) if number[0] else page.diagram.draw(number[1])
            settle()
            clipped = []
            for x in [*page.findChildren(QAbstractButton), *page.findChildren(QLabel)]:
                if not x.isVisible() or not x.text():
                    continue
                need = x.sizeHint() if not (isinstance(x, QLabel) and x.wordWrap()) else None
                height = need.height() if need else x.heightForWidth(x.width())
                if (need and x.width() < need.width() - 1) or x.height() < height - 1:
                    clipped.append((x.text(), x.size().toTuple(), height))
            assert not clipped, (key, number, clipped)
            assert page.horizontalScrollBar().maximum() == 0, (key, number)
            for table in (x for x in page.findChildren(Table) if x.isVisible() and not x.horizontalHeader().isHidden()):
                header = table.horizontalHeader()
                assert all(header.sectionSize(i) >= header.sectionSizeHint(i) for i in range(header.count() - 1))


@pytest.mark.vplan("V22")
def test_keyboard_navigation_and_accessible_names(window):
    activate(window)
    QTest.keyClick(window, Qt.Key.Key_3, Qt.KeyboardModifier.ControlModifier)
    assert window.nav.currentRow() == KEYS.index("teach")
    window.nav.setFocus()
    QTest.keyClick(window.nav, Qt.Key.Key_Down)
    assert window.nav.currentRow() == KEYS.index("list")
    for key in KEYS:
        page = window.show_page(key)
        for w in page.findChildren(QLineEdit) + page.findChildren(QComboBox) + page.findChildren(QSpinBox) + page.findChildren(QDoubleSpinBox):
            if isinstance(w.parent(), QComboBox | QSpinBox | QDoubleSpinBox) or not w.isVisible():
                continue
            assert w.focusPolicy() != Qt.FocusPolicy.NoFocus
            assert w.accessibleName() or w.placeholderText() if isinstance(w, QLineEdit) else w.accessibleName(), (key, w)
        assert all(e.tabChangesFocus() or e.isReadOnly() for e in page.findChildren(QPlainTextEdit))


@pytest.mark.vplan("V22")
def test_accounts_are_edited(window):
    page = window.show_page("list")
    fill(window)
    first = page.table.keys()[0]
    page.table.select(first)
    page.fields["name"].setText("Main")
    press(page, "Save")
    assert page.table.item(0, 1).text() == "Main"
    press(page, "New")
    page.fields["character_id"].setText("1002")
    page.fields["name"].setText("x")
    press(page, "Save")
    assert "ACCOUNT_DUPLICATE_ID" in window.message.text()
    page.table.select(first)
    press(page, "Delete")
    assert len(page.table.keys()) == 1


@pytest.mark.vplan("V19")
def test_log_filter_and_export(window, tmp_path):
    fill(window)
    window.ctx.store.set_setting("windows.behind", False)
    page = window.show_page("logs")
    everything = len(page.table.keys())
    page.code.setText("account")
    assert 0 < len(page.table.keys()) < everything
    page.table.select(page.table.keys()[0])
    assert "ACCOUNT" in json.loads(page.detail.toPlainText())["stable_code"]
    file = tmp_path / "log.jsonl"
    window.ctx.save_file = lambda *a: file
    press(page, "Export")
    assert len(file.read_text().splitlines()) == len(page.table.keys())


@pytest.mark.vplan("V22")
def test_settings_are_validated(window):
    page = window.show_page("settings")
    editors = {k: (f, e) for f in page.findChildren(SettingsForm) for k, e in f.editors.items()}
    form, edit = editors["ui.stop_hotkey"]
    edit.setText("X")
    form.save()
    assert "SETTING_INVALID" in window.message.text() and edit.text() == "Ctrl+Shift+X"
    form, edit = editors["privacy.log_retention_days"]
    edit.setValue(7)
    form.save()
    assert window.ctx.store.setting("privacy.log_retention_days") == 7
    page._purge()
    assert window.message.text() == "Deleted"


@pytest.mark.vplan("V21")
def test_the_command_line_starts_the_window_and_the_text_test(monkeypatch, capsys):
    started = []
    monkeypatch.setattr("sightscript.ui.main.run_gui", lambda paths, language, icon: started.append(language) or 0)
    assert cli.main(["--language", "vi"]) == 0 and started == ["vi"]
    assert cli.main(["ocr", "missing.png"]) == 2 and "error" in capsys.readouterr().err


# -- colours, reload and update ----------------------------------------------------------------
def contrast(a, b):
    def light(c):
        parts = [int(c[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        return sum(k * (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4) for k, p in zip((0.2126, 0.7152, 0.0722), parts, strict=True))

    hi, lo = sorted((light(a), light(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.vplan("V22")
@pytest.mark.parametrize("name", list(THEMES))
def test_colours_are_readable(name):
    c = THEMES[name]
    assert set(c) == set(THEMES["dark"])
    pairs = [(tone, back) for tone in ("text", "muted", "ok", "warn", "bad", "info") for back in ("card", "stripe", "window")]
    pairs += [("text", b) for b in ("field", "raised", "hover", "head", "select")] + [("nav_text", "nav"), ("real_text", "real"), ("tip_text", "tip")]
    low = {(a, b): round(contrast(c[a], c[b]), 2) for a, b in pairs if contrast(c[a], c[b]) < 4.5}
    low |= {b: contrast("#ffffff", c[b]) for b in ("primary", "danger", "nav_select", "nav_focus") if contrast("#ffffff", c[b]) < 4.5}
    assert not low


@pytest.mark.vplan("V22")
def test_dark_first_switch_without_restart_and_persistence(make_window):
    def shade(w):
        return w.grab().toImage().pixelColor(w.width() // 2, w.height() - 60).lightness()

    w = make_window()
    page, runtime = w.show_page("settings"), w.ctx.runtime
    settle()
    assert page.theme.value() == "dark" and shade(w) < 80 and QApplication.palette().base().color().lightness() < 80
    page.theme.set_value("light")
    settle()
    assert w.ctx.runtime is runtime and w.nav.currentRow() == KEYS.index("settings")
    assert w.show_page("settings").theme.value() == "light" and shade(w) > 200
    w.close()
    again = make_window()
    assert again.show_page("settings").theme.value() == "light"
    again.set_theme("dark")
    assert QApplication.palette().base().color().lightness() < 80


@pytest.mark.vplan("V25")
def test_reload_asks_while_a_run_is_working(make_window):
    w = make_window(yes=False)
    w.ctx.live = True
    w.b_reload.click()
    assert w.isVisible() and w.restart_notice is None and w.asked
    w.ctx.live = False
    w.b_reload.click()
    assert not w.isVisible() and w.restart_notice == "RELOADED"


@pytest.mark.vplan("V25")
@pytest.mark.parametrize(
    ("code", "changed", "restarts"), [("UPDATED", False, True), ("UP_TO_DATE", False, False), ("UP_TO_DATE", True, True), ("UPDATE_GIT_MISSING", False, False)]
)
def test_update_button_reloads_only_for_a_new_version(make_window, monkeypatch, code, changed, restarts):
    w = make_window()
    monkeypatch.setattr(update, "download", lambda *_a: update.UpdateResult(code))
    if changed:
        monkeypatch.setattr(update, "source_state", lambda _root: "newer")
    w.b_update.click()
    assert not w.b_update.isEnabled()
    for _ in range(200):
        if not w.updating:
            break
        QTest.qWait(10)
    assert (w.restart_notice == "UPDATED") is restarts and w.isVisible() is not restarts
    if not restarts:
        assert w.message.text() == w.t.code(code) and w.b_update.isEnabled()


@pytest.mark.vplan("V25")
def test_restart_happens_after_the_window_has_closed(make_window, monkeypatch, tmp_path):
    started = []
    monkeypatch.setattr(update, "restart", lambda args, notice: started.append((args, notice)))
    monkeypatch.setenv(update.NOTICE, "UPDATED")

    def loop(_self=None):
        [w] = [x for x in QApplication.topLevelWidgets() if isinstance(x, MainWindow) and x.isVisible()]
        assert w.message.text() == w.t.code("UPDATED") and update.NOTICE not in update.os.environ
        w.reload()
        assert not w.isVisible() and started == []
        return 0

    monkeypatch.setattr(QApplication, "exec", loop)
    assert run_gui(DataPaths(tmp_path / "home")) == 0
    assert started == [(["--data-dir", str(tmp_path / "home")], "RELOADED")]


def test_the_icon_of_the_application(make_window, monkeypatch):
    data = appicon.ico()
    count = int.from_bytes(data[4:6], "little")
    entries = [data[6 + 16 * i : 22 + 16 * i] for i in range(count)]
    for size, entry in zip(appicon.SIZES, entries, strict=True):
        length, start = int.from_bytes(entry[8:12], "little"), int.from_bytes(entry[12:16], "little")
        image = QImage.fromData(data[start : start + length], "PNG")
        assert entry[0] == size % 256 and (image.width(), image.height()) == (size, size) and image.pixelColor(size // 2, size // 2).alpha() == 255
    assert start + length == len(data)

    window, made = make_window(), []
    page = window.show_page("settings")
    assert page.b_icon.isEnabled() == (sys.platform == "win32")
    monkeypatch.setattr(shortcut, "create", lambda *a: made.append(a) or ("" if len(made) == 1 else "SHORTCUT_FAILED"))
    page.make_icon()
    assert made[0][0] == window.ctx.paths.root and made[0][2] is True and "SightScript" in window.message.text()
    page.make_icon()
    assert "SHORTCUT_FAILED" in window.message.text()


def test_the_start_file_puts_the_icon_into_the_folder(qt, tmp_path, monkeypatch):
    made = []
    monkeypatch.setattr(shortcut, "create", lambda *a, **kw: made.append((a, kw)) or "")
    monkeypatch.setattr(update, "checkout", lambda: tmp_path)
    icon_here(DataPaths(tmp_path / "home"))
    wait_for(lambda: made)
    [((data, icon, admin), kw)] = made
    assert data == tmp_path / "home" and icon[:4] == bytes((0, 0, 1, 0)) and admin and kw == {"to": tmp_path}
    monkeypatch.setattr(update, "checkout", lambda: None)  # a packaged application has no such folder
    icon_here(DataPaths(tmp_path / "home"))
    assert len(made) == 1
