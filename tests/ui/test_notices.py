# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Errors stay in the corner until they are closed there."""

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel, QPushButton

from sightscript.training.program import MAIN


def texts(w):
    return [x.text() for x in w.notices.findChildren(QLabel) if x.isVisible() and x.text()]


def press(w, word, at=0):
    [b for b in w.notices.findChildren(QPushButton) if b.isVisible() and word in (b.text(), b.accessibleName())][at].click()


def test_an_error_goes_only_when_it_is_closed(make_window):
    w = make_window(language="en")
    assert w.notices.isHidden()
    w.notify("Saved", False)
    assert w.notices.isHidden() and w.message.text() == "Saved"
    w.notify("Broken", True)
    QTest.qWait(20)
    box = w.notices
    assert box.isVisible() and "Broken" in texts(w) and w.message.text() == "Broken"
    assert box.geometry().top() >= w.emergency.mapTo(w, QPoint(0, w.emergency.height())).y() and w.rect().contains(box.geometry())
    # a click elsewhere, Esc, another page, another message and the clock change nothing
    QTest.mouseClick(w.stack, Qt.MouseButton.LeftButton, pos=QPoint(60, 400))
    QTest.keyClick(w, Qt.Key.Key_Escape)
    w.show_page("settings")
    w.notify("Saved", False)
    w.refresh()
    assert box.isVisible() and "Broken" in texts(w)
    w.set_language("vi")
    QTest.qWait(20)
    assert box.isVisible() and "Broken" in texts(w) and [b for b in box.findChildren(QPushButton) if b.text() == "Chép"]
    press(w, "Chép")
    assert QGuiApplication.clipboard().text().endswith("\nBroken")
    press(w, "Đóng")
    assert box.isHidden() and not box.notices


def test_the_same_error_is_counted_and_many_are_piled_up(make_window):
    w = make_window(language="en")
    w.resize(1360, 860)
    for _ in range(3):
        w.notify("Same", True)
    assert len(w.notices.notices) == 1 and "×3" in texts(w) and "×3" in w.notices.notices[0].text
    for n in range(4):
        w.notify(f"Error {n}", True)
    w.notify("Same", True)
    assert [n.lines[0][0] for n in w.notices.notices] == ["Same", "Error 3", "Error 2", "Error 1", "Error 0"] and w.notices.notices[0].count == 4
    assert {"Same", "Error 3", "Error 2", "2 more"} <= set(texts(w)) and "Error 1" not in texts(w)
    press(w, "Close")
    assert {"Error 3", "Error 1", "1 more"} <= set(texts(w))
    w.resize(960, 600)
    w.notify("long " * 200, True)
    QTest.qWait(20)
    assert w.rect().contains(w.notices.geometry()) and "long " * 200 in texts(w)
    press(w, "Close all")
    assert w.notices.isHidden()


@pytest.mark.parametrize("size", [(960, 600), (1360, 860)])
@pytest.mark.parametrize("language", ["en", "vi"])
def test_nothing_is_cut_off_in_a_notice(make_window, language, size):
    w = make_window(language=language)
    w.resize(*size)
    w.report("check", w.t("notice.check", main="main", count=2), [("word " * 30, ("main1", MAIN, "")), ("short", None)])
    w.notify("wrong " * 40, True)
    QTest.qWait(30)
    seen = [x for x in [*w.notices.findChildren(QLabel), *w.notices.findChildren(QPushButton)] if x.isVisible() and x.text()]
    assert len(seen) > 6
    for x in seen:
        need = x.heightForWidth(x.width()) if isinstance(x, QLabel) and x.wordWrap() else x.sizeHint().height()
        assert x.height() >= need - 1 and (x.width() >= x.sizeHint().width() - 1 or isinstance(x, QLabel) and x.wordWrap()), x.text()


def test_it_can_be_dragged_aside_but_not_out_of_the_window(make_window):
    w = make_window(language="en")
    w.notify("Broken", True)
    box = w.notices
    start = box.pos()
    QTest.mousePress(box, Qt.MouseButton.LeftButton, pos=QPoint(20, 5))
    QTest.mouseMove(box, QPoint(-180, 105))
    QTest.mouseRelease(box, Qt.MouseButton.LeftButton)
    assert box.pos() == start + QPoint(-200, 100)
    w.notify("Another", True)
    assert box.pos() == start + QPoint(-200, 100)
    QTest.mousePress(box, Qt.MouseButton.LeftButton, pos=QPoint(20, 5))
    QTest.mouseMove(box, QPoint(5000, -5000))
    QTest.mouseRelease(box, Qt.MouseButton.LeftButton)
    assert w.rect().contains(box.geometry()) and box.y() >= box.top


def test_from_an_error_to_its_box(make_window):
    w = make_window(language="en")
    p = w.ctx.program()
    fn = p.add_function("F")
    wrong = p.add_box(fn, "assign", into="a", value="")
    call = p.add_box(MAIN, "call", function=fn)
    p.main["start"] = call
    p.save()
    run, teach = w.show_page("run"), w.pages["teach"]
    run.live.check()
    [notice] = w.notices.notices
    assert notice.key == "check" and notice.title == f"Check of main: {len(notice.lines)} errors" and ("main1", fn, wrong) in [spot for _text, spot in notice.lines]
    run.live.check()
    assert w.notices.notices[0].count == 2
    teach.tabs.setCurrentIndex(1)
    press(w, "Go to it", [spot for _text, spot in notice.lines].index(("main1", fn, wrong)))
    assert w.stack.currentWidget() is teach and teach.tabs.currentIndex() == 0 and teach.diagram.key == fn and teach.diagram.view.selected() == wrong and w.notices.isVisible()
    # a box of a main that is not open now
    other = p.add_tab("Other")
    p.open_tab(other)
    w.go_to_box(("main1", MAIN, call))
    assert w.stack.currentWidget() is run and p.data["tab"] == "main1" and run.diagram.view.selected() == call
    p.open_tab(other)
    w.ctx.live = True
    w.go_to_box(("main1", MAIN, call))  # not while something runs
    w.ctx.live = False
    assert p.data["tab"] == other and "RUN_ACTIVE" in w.message.text()
    p.open_tab("main1")
    # repaired: the notice says so and waits to be closed
    p.functions[fn]["nodes"][wrong]["value"] = "1"
    run.live.check()
    solved = next(n for n in w.notices.notices if n.key == "check")
    assert solved.good and not solved.lines and "no errors" in solved.title and w.notices.isVisible()
    p.functions[fn]["nodes"][wrong]["value"] = ""
    run.live.check()
    assert not w.notices.notices[0].good and w.notices.notices[0].count == 1
    w.go_to_box(("main1", fn, "n99"))
    assert "no longer exists" in w.message.text()
