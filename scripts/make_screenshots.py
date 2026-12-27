# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Render the documentation screenshots of the application's own interface, with a pretend game."""

# ruff: noqa: E402 (the platform and the path are set first)

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit

from sightscript.paths import DataPaths
from sightscript.training.program import MAIN
from sightscript.ui.main import PAGES, MainWindow
from tests.glyphs import GlyphOcr
from tests.pretend import SEARCH, Game, component, draw, noisy, taught
from tests.ui.desktop import connect

OUT = ROOT / "docs" / "screenshots"
NAMES = {"en": ("Send team", "Popup", "team", "Store"), "vi": ("Gửi đội", "Canh popup", "đội", "Kho")}


def example(w: MainWindow, game: Game, language: str) -> tuple[str, str, str]:
    """A small program: a function, a watch and main; returns the function, one of its boxes and one of main."""
    p = w.ctx.program()
    m = taught(p)
    name, popup, team, store = NAMES[language]
    f = p.add_function(name)
    boxes = {
        "see": ("see", {"images": [m["city"]]}),
        "scan": ("scan", {"image": m["teams"], "into": team}),
        "free": ("compare", {"left": team, "op": "<", "right": "5"}),
        "press": ("click", {"image": m["search"], "expect": m["find"]}),
    }
    keys = draw(p, f, boxes, "see.yes>scan scan.ok>free free.yes>press")
    p.set_output(f, "", team)
    watch = p.add_watch(popup, m["ok"])
    most = p.make_input(f, keys["free"], "right", {"en": "most", "vi": "tối_đa"}[language])
    calls = {"w": ("call", {"function": watch}), "a": ("call", {"function": f}), "z": ("wait", {"seconds": 60})}
    draw(p, MAIN, calls, "w.ok>a a.ok>z")
    amount, out, skip = p.add_box(MAIN, "input", 0, 230, value="5"), p.add_box(MAIN, "output", 600, 230, into="$team"), p.add_box(MAIN, "skip", 0, 360)
    p.connect(MAIN, amount, "", "n2", f"args.{most}")
    p.connect(MAIN, "n2", p.functions[f]["outputs"][0], out)
    p.aim(MAIN, skip, "n2", True)
    p.main["mode"] = "endless"
    first = p.data["tab"]
    p.add_tab({"en": "Test", "vi": "Thử_nghiệm"}[language], first)
    p.open_tab(first)
    p.set_cell(p.add_table(store), "A1", "$team + 1")
    w.ctx.store.set_variable("$team", 3.0)
    game.at = "shop"
    p.add_unknown(game.show(), "2030-01-01T10:00:00+00:00", f, keys["see"], "PICTURE_NOT_SEEN|city", "game")
    rows = component(p, "farm", "id food wood" if language == "en" else "id lua go", "1001 1002 farm1")
    for row, values in zip(rows, (("5.2M", "800K"), ("100K", "2M")), strict=False):
        row |= dict(zip(list(p.component("$farm")["fields"])[1:], values, strict=True))
    p.save()
    return f, keys["press"], out


def sight(w: MainWindow, game: Game, language: str) -> None:
    """Why something is not recognized, as the bar of a run shows it."""
    p = w.ctx.program()
    mark = next(k for k, m in p.marks.items() if m["name"] == "search")
    fn = p.add_function("Search")
    p.add_box(fn, "click", image=mark, delay=0, wait=60)
    p.add_tab("Search")
    p.open_tab(list(p.tabs)[-1])
    p.add_box(MAIN, "call", function=fn)
    noisy(game, SEARCH, 40)
    game.at, w.ctx.confirm = "city", lambda *_a: True
    live = w.show_page("run").live
    live.start()
    QTest.qWait(1500)
    live.bar.grab().save(str(OUT / f"run_sight_{language}.png"))
    live.stop()


def main() -> int:
    app = QApplication(sys.argv[:1])
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as home:
        for language in ("en", "vi"):
            w, game = MainWindow(DataPaths(Path(home) / language), language), Game()
            w.ctx.reader = GlyphOcr()
            w.resize(1360, 820)
            w.show()
            connect(w, game)
            w.ctx.store.save_account(character_id="1001", name="A")
            function, box, out = example(w, game, language)

            def shot(name: str, w: MainWindow = w, language: str = language) -> None:
                QTest.qWait(60)
                w.grab().scaledToWidth(1200).save(str(OUT / f"{name}_{language}.png"))

            page = w.show_page("teach")
            page.show_function(function)
            QTest.qWait(60)
            page.diagram.draw(box)
            shot("teach_board")
            page.tabs.setCurrentIndex(1)
            game.at = "city"
            page.pictures.show_image(game.show(), "game")
            for i, name in enumerate(("pictures", "windows", "unknown")):
                page.pictures.tabs.setCurrentIndex(i)
                page.pictures.windows.refresh()
                shot(f"teach_{name}")
            page.tabs.setCurrentIndex(2)
            shot("teach_names")
            for p in (p for p in PAGES if p.key != "teach"):
                for edit in w.show_page(p.key).findChildren(QLineEdit):  # no path of this computer in a picture
                    if home in edit.text():
                        edit.setText(edit.text().replace(str(Path(home) / language), "~/.local/share/sightscript"))
                if p.key == "run":
                    w.show_page(p.key).diagram.draw(out)
                    w.show_page(p.key).diagram.view.fit()
                shot(p.key)
                if p.key == "tables":
                    w.show_page(p.key).tabs.setCurrentIndex(1)
                    shot("tables_components")
                    w.show_page(p.key).tabs.setCurrentIndex(2)
                    shot("tables_variables")
            sight(w, game, language)
            w.close()
    app.processEvents()
    print(f"{len(list(OUT.glob('*.png')))} images in {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
