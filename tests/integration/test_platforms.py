# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""V24, V20: the Windows boundary with a pretend system, and the ban on hidden input."""

import ast
import sys
from pathlib import Path

import numpy as np
import pytest
from PySide6.QtCore import QRect, QSize
from PySide6.QtTest import QTest

import sightscript
from sightscript import cli
from sightscript.backends.frames import CaptureError
from sightscript.backends.windows import shortcut
from sightscript.backends.windows.behind import covered
from sightscript.backends.windows.click import WindowClicker
from sightscript.backends.windows.client import IconOpener, WindowSelector, WindowsFrameSource
from sightscript.backends.windows.win32 import Win32Api, WindowInfo
from sightscript.domain.errors import DomainError
from sightscript.paths import DataPaths
from sightscript.runtime import open_runtime
from sightscript.ui.runbar import place
from tests.ui.desktop import Client, wait_for

INPUT_MODULES = ("pyautogui", "pynput", "pydirectinput", "keyboard", "mouse", "win32api", "autoit", "uinput", "evdev")
GAME = WindowInfo(7, "Game", 99, r"C:\Games\Client.exe", (10, 20, 1280, 720), 96, False, True)


class FakeApi:
    def __init__(self, *windows):
        self.list = list(windows)

    def windows(self):
        return self.list


def change(w, **kw):
    return WindowInfo(**{**vars(w), **kw})


@pytest.mark.vplan("V24")
@pytest.mark.parametrize(
    ("windows", "path", "title", "code"),
    [
        ([], "", "Game", "WINDOW_NOT_FOUND"), ([GAME], "", "", "WINDOW_NOT_SELECTED"), ([GAME, change(GAME, hwnd=8)], "", "Game", "WINDOW_AMBIGUOUS"),
        ([GAME], r"C:\Other.exe", "Game", "WINDOW_NOT_FOUND"), ([change(GAME, minimized=True)], "", "Game", "WINDOW_MINIMIZED"),
        ([change(GAME, focused=False)], "", "Game", "WINDOW_NOT_IN_FRONT"), ([change(GAME, client_rect=(0, 0, 5, 5))], "", "Game", "WINDOW_TOO_SMALL"),
    ],
)  # fmt: skip
def test_capture_refuses_anything_but_the_visible_selected_window(clock, windows, path, title, code):
    source = WindowsFrameSource(WindowSelector(FakeApi(*windows), path, title), clock, grab=lambda r: pytest.fail("captured"))
    with pytest.raises(CaptureError, match=code):
        source.capture()


@pytest.mark.vplan("V24")
def test_capture_client_area_only_and_detects_change_during_grab(clock):
    api = FakeApi(GAME, change(GAME, hwnd=1, title="Mail"))
    seen = []

    def grab(rect):
        seen.append(rect)
        return np.zeros((rect[3], rect[2], 3), np.uint8)

    frame = WindowsFrameSource(WindowSelector(api, r"c:\games\client.exe", "Game"), clock, grab).capture()
    assert seen == [(10, 20, 1280, 720)] and frame.window.size == (1280, 720) and frame.source == "windows"

    def moving(rect):
        api.list[0] = change(GAME, dpi=144)
        return grab(rect)

    with pytest.raises(CaptureError, match="WINDOW_CHANGED"):
        WindowsFrameSource(WindowSelector(api, "", "Game"), clock, moving).capture()


@pytest.mark.vplan("V24")
def test_click_needs_the_same_window_in_front():
    game = Client()
    clicker = WindowClicker(WindowSelector(game, "", "Game"), game)
    assert clicker.click("2", (640, 360), (0.5, 0.5)) == "WINDOW_CHANGED" == clicker.click("1", (800, 600), (0.5, 0.5))
    assert clicker.click("1", (640, 360), (1.0, 0.5)) == "CLICK_OUTSIDE_WINDOW"
    game.above = True
    assert clicker.click("1", (640, 360), (0.5, 0.5)) == "CLICK_COVERED"
    game.above, game.moved = False, False
    assert clicker.click("1", (640, 360), (0.5, 0.5)) == "CLICK_NOT_DELIVERED"
    game.front = False
    assert clicker.click("1", (640, 360), (0.5, 0.5)) == "WINDOW_NOT_IN_FRONT" and game.clicks == []


@pytest.mark.vplan("V24")
def test_icon_problems_are_named(tmp_path):
    path, opened = tmp_path / "Game.lnk", []

    def refuse(_name):
        error = OSError("x")
        error.winerror = 1223
        raise error

    assert IconOpener(lambda: " ", opened.append).open() == "ICON_MISSING"
    assert IconOpener(lambda: str(path), opened.append).open() == "ICON_INVALID"
    path.write_bytes(b"x")
    assert IconOpener(lambda: str(path), opened.append).open() == "" and opened == [str(path)]
    assert IconOpener(lambda: str(path), refuse).open() == "ICON_CANCELLED"
    (tmp_path / "x.bat").write_bytes(b"x")
    assert IconOpener(lambda: str(tmp_path / "x.bat"), opened.append).open() == "ICON_INVALID" and len(opened) == 1


@pytest.mark.vplan("V24")
def test_a_window_on_a_corner_counts_as_covering():
    rect = (100, 50, 640, 360)
    assert not covered(lambda _x, _y: 1, 1, rect)
    assert covered(lambda x, y: 9 if x > 700 and y > 380 else 1, 1, rect)
    assert not covered(lambda x, y: 9 if x > 700 and y > 380 else 1, 1, rect, {9})


@pytest.mark.vplan("V24")
def test_the_bar_never_covers_the_game_or_what_was_taught():
    screen, size = QRect(0, 0, 1920, 1080), QSize(460, 92)
    small = QRect(300, 200, 1280, 720)
    spot = place(size, small, [screen])
    assert screen.contains(spot) and not spot.intersects(small)
    full = QRect(0, 0, 1920, 1080)
    taught = [QRect(700, 0, 500, 120), QRect(700, 950, 500, 130)]
    spot = place(size, full, [screen], taught)
    assert full.contains(spot) and not any(spot.intersects(t) for t in taught)
    assert place(size, full, [screen], [full]) is None
    second = QRect(1920, 0, 1920, 1080)
    assert second.contains(place(size, full, [screen, second], [full]))  # a second screen is better than any part of the game
    assert screen.contains(place(size, None, [screen]))


@pytest.mark.vplan("V24")
@pytest.mark.skipif(sys.platform == "win32", reason="checks the non-Windows fallback")
def test_without_windows_nothing_can_be_captured(tmp_path):
    runtime = open_runtime(DataPaths(tmp_path))
    with pytest.raises(CaptureError, match="NOT_ON_WINDOWS"):
        runtime.source.capture()
    runtime.close()


@pytest.mark.vplan("V24")
@pytest.mark.windows
@pytest.mark.skipif(sys.platform != "win32", reason="NOT RUN: needs a real Windows host")
def test_real_windows_enumeration():
    assert Win32Api().windows()


@pytest.mark.windows
@pytest.mark.vplan("V24")
@pytest.mark.skipif(sys.platform != "win32", reason="NOT RUN: needs a real Windows host")
def test_real_mouse_clicks_a_window_of_this_test():
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    from PySide6.QtWidgets import QPushButton

    from sightscript.backends.windows.click import Win32Mouse
    from sightscript.backends.windows.win32 import Win32Api

    pressed = []
    button = QPushButton("SightScript click check")
    button.setWindowTitle("SightScript click check")
    button.clicked.connect(lambda: pressed.append(1))
    button.resize(400, 300)
    button.show()
    button.raise_()
    button.activateWindow()
    QTest.qWait(500)
    selector = WindowSelector(Win32Api(), "", "SightScript click check")
    found = selector.find()
    if not found.focused:
        pytest.skip("NOT RUN: Windows kept another window in front")
    assert WindowClicker(selector, Win32Mouse()).click(str(found.hwnd), found.client_rect[2:], (0.5, 0.5)) == ""
    wait_for(lambda: pressed)
    QTest.qWait(200)
    assert pressed == [1]
    button.close()
    assert app is not None


@pytest.mark.vplan("V20")
def test_source_contains_no_input_injection_or_forced_kill():
    """Only this one file may send a click, and only through the documented call."""
    banned = {*INPUT_MODULES} - {"win32api"}
    calls = ("SendInput", "mouse_event", "keybd_event", "SetCursorPos", "TerminateProcess", "ReadProcessMemory", "WriteProcessMemory",
             "SetWindowsHookEx", "CreateRemoteThread", "taskkill")  # fmt: skip
    for file in Path(sightscript.__file__).parent.rglob("*.py"):
        tree = ast.parse(file.read_text("utf-8"))
        for node in ast.walk(tree):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            assert not {n.split(".")[0] for n in names} & banned, file
            if file.name == "click.py" and isinstance(node, ast.Attribute) and node.attr == "SendInput":
                continue
            if isinstance(node, ast.Attribute):
                assert node.attr not in calls, (file, node.attr)
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "sleep":
                raise AssertionError(f"sleep in {file}")


@pytest.mark.parametrize(("keys", "ok"), [("Ctrl+Shift+X", True), ("Alt+F12", True), ("X", False), ("Ctrl+", False), ("", False), ("Ctrl+Foo", False)])
def test_stop_shortcut_needs_a_modifier(store, keys, ok):
    if ok:
        assert store.set_setting("ui.stop_hotkey", keys) or store.setting("ui.stop_hotkey") == keys
    else:
        with pytest.raises(DomainError, match="SETTING_INVALID"):
            store.set_setting("ui.stop_hotkey", keys)


def test_the_desktop_icon_starts_this_python_and_asks_windows_for_the_rights(tmp_path):
    scripts, data, calls = tmp_path / "Scripts", tmp_path / "dữ liệu của tôi", []
    scripts.mkdir()
    python = scripts / "python.exe"

    def create(admin, result=0):
        return shortcut.create(data, b"icon", admin, python, lambda command, values: calls.append((command, values)) or result)

    assert create(True) == "SHORTCUT_FAILED" and not calls  # no Python without a console there
    (scripts / "pythonw.exe").write_bytes(b"")
    assert create(True) == "" and create(False) == "" and create(True, 1) == "SHORTCUT_FAILED"
    command, values = calls[0]
    assert command[0].endswith("powershell.exe") and command[-1] == shortcut.SCRIPT and str(data) not in " ".join(command)
    assert values["fm_target"] == str(scripts / "pythonw.exe") and values["fm_arguments"] == f'-m sightscript --data-dir "{data}"'
    assert [v["fm_admin"] for _c, v in calls] == ["1", "0", "1"] and (data / "app.ico").read_bytes() == b"icon"
    shortcut.create(data, b"icon", True, python, lambda command, values: calls.append((command, values)) or 0, to=tmp_path)
    assert calls[0][1]["fm_to"] == "" and calls[-1][1]["fm_to"] == str(tmp_path) and "$env:fm_to" in shortcut.SCRIPT


def test_the_start_file_only_names_what_is_there():
    root = Path(sightscript.__file__).parents[2]
    raw = (root / "Start.cmd").read_bytes()
    text = raw.decode("ascii")  # other letters would depend on the code page
    assert raw.count(b"\n") == raw.count(b"\r\n") and "-Verb RunAs" in text and (root / "scripts" / "bootstrap_windows.ps1").is_file()
    assert {line.split("goto ")[1] for line in text.splitlines() if "goto " in line} == {line[1:] for line in text.splitlines() if line.startswith(":")}
    arguments = text.split("('-m sightscript ")[1].split("'")[0].split()
    parsed = cli._parser().parse_args([*arguments, "x"])
    assert parsed.icon and parsed.data_dir == Path("x")


@pytest.mark.skipif(sys.platform == "win32", reason="would put a real icon on the desktop")
def test_no_desktop_icon_elsewhere(tmp_path):
    assert shortcut.create(tmp_path, b"", True) == "NOT_ON_WINDOWS" and shortcut.is_admin() is None
    shortcut.identify()
    shortcut.alert("nothing happens")


def test_without_a_console_messages_go_into_a_file(tmp_path, monkeypatch, capsys):
    told = []
    monkeypatch.setattr(sys, "executable", r"D:\Farm\.venv\Scripts\pythonw.exe")
    monkeypatch.setattr(cli.shortcut, "alert", told.append)
    monkeypatch.setattr(cli, "_ocr", lambda _image: (_ for _ in ()).throw(ValueError("broken")))
    out, err = sys.stdout, sys.stderr
    try:
        assert cli.main(["--data-dir", str(tmp_path), "ocr"]) == 2
        sys.stderr.close()
    finally:
        sys.stdout, sys.stderr = out, err
    assert told == ["error: broken"] and "error: broken" in (tmp_path / "logs" / "app.log").read_text("utf-8")
