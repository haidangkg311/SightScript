# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The window to practise with."""

import importlib.util
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest

FILE = Path(__file__).parents[2] / "examples" / "practice_window.py"


def test_the_practice_window_reacts_to_presses(qt):
    spec = importlib.util.spec_from_file_location("practice_window", FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    w = module.Practice(calm=True, number=2)
    w.show()

    def press(name):
        x, y, wide, high = next(b[2] for b in w.buttons() if b[0] == name)
        QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=QPoint(x + wide // 2, y + high // 2))
        w.grab()

    assert w.windowTitle() == "Practice 2" and not w.timer.isActive()
    press("open")
    assert w.page == "loading"
    QTest.qWait(450)
    assert w.page == "home"
    press("collect")
    assert (w.stone, w.done) == (450, 1)
    w.offer = True
    QTest.mouseClick(w, Qt.MouseButton.LeftButton, pos=QPoint(150, 410))  # the offer is in the way
    assert w.done == 1
    press("close")
    press("list")
    press("back")
    for _n in range(300):
        w.live()
    assert w.page == "home" and w.shift == 900 and not w.offer  # calm: nothing gets in the way
    press("leave")
    assert w.page == "start"
    w.close()
