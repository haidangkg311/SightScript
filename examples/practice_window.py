# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""A window to practise with. It has what makes automation hard: numbers that change, a slow page, a moving background and an offer in the way.

    python examples/practice_window.py            all of it
    python examples/practice_window.py --calm     nothing moves and nothing gets in the way
    python examples/practice_window.py --number 2 a second window with its own title
"""

from __future__ import annotations

import argparse
import random
import sys

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QApplication, QWidget

SIZE = (800, 500)
PLACES = {
    "start": [("open", "START", (300, 220, 200, 70), "#2f7d4f")],
    "loading": [],
    "home": [("collect", "COLLECT", (60, 380, 180, 60), "#2f7d4f"), ("list", "LIST", (310, 380, 180, 60), "#2a5f9e"), ("leave", "EXIT", (560, 380, 180, 60), "#9e3a2a")],
    "list": [("back", "BACK", (560, 380, 180, 60), "#2a5f9e")],
}
OFFER = [("close", "X", (570, 110, 40, 40), "#9e3a2a")]


class Practice(QWidget):
    def __init__(self, calm: bool = False, number: int = 1, seed: int | None = None) -> None:
        super().__init__()
        self.setWindowTitle(f"Practice {number}")
        self.setFixedSize(*SIZE)
        self.calm, self.chance = calm, random.Random(seed)
        self.page, self.offer, self.shift = "start", False, 0
        self.wood, self.stone, self.done = 1200, 350, 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.live)
        if not calm:
            self.timer.start(400)

    def live(self) -> None:
        """What moves by itself."""
        self.shift += 3
        self.wood += self.chance.randint(0, 9)
        if not self.calm and self.page == "home" and not self.offer and self.chance.random() < 0.03:
            self.offer = True
        self.update()

    def buttons(self) -> list[tuple[str, str, tuple[int, int, int, int], str]]:
        return OFFER if self.offer else PLACES[self.page]

    def press(self, name: str) -> None:
        if name == "open":
            self.page = "loading"
            QTimer.singleShot(300 if self.calm else self.chance.randint(800, 3500), self.loaded)
        elif name == "collect":
            self.stone, self.done = self.stone + 100, self.done + 1
        elif name == "close":
            self.offer = False
        else:
            self.page = {"list": "list", "back": "home", "leave": "start"}[name]
        self.update()

    def loaded(self) -> None:
        self.page = "home"
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        x, y = event.position().x(), event.position().y()
        for name, _text, box, _color in self.buttons():
            if QRectF(*box).contains(x, y):
                self.press(name)
                return

    def paintEvent(self, _event) -> None:  # type: ignore[no-untyped-def]
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#26303a"))
        for n in range(12):  # the background
            p.fillRect((n * 90 + self.shift) % (SIZE[0] + 90) - 90, 60, 45, 280, QColor("#2c3843"))
        self.write(p, (0, 10, 800, 40), {"start": "PRACTICE", "loading": "LOADING...", "home": "HOME", "list": "LIST"}[self.page], 20)
        if self.page == "home":
            for n, (name, value) in enumerate((("WOOD", self.wood), ("STONE", self.stone), ("DONE", self.done))):
                p.fillRect(200, 100 + n * 70, 400, 50, QColor("#161c22"))
                self.write(p, (210, 100 + n * 70, 150, 50), name, 16)
                self.write(p, (380, 100 + n * 70, 200, 50), f"{value:,}", 18)
        elif self.page == "list":
            for n in range(4):
                p.fillRect(100, 80 + n * 65, 600, 50, QColor("#161c22"))
                self.write(p, (110, 80 + n * 65, 150, 50), str(1001 + n), 18)
                self.write(p, (400, 80 + n * 65, 250, 50), f"{(n + 1) * 1250:,}", 18)
        if self.offer:
            p.fillRect(180, 100, 440, 260, QColor("#e0b040"))
            self.write(p, (180, 180, 440, 80), "SPECIAL OFFER", 22, "#201800")
        for _name, text, box, color in self.buttons():
            p.setBrush(QColor(color))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(*box), 8, 8)
            self.write(p, box, text, 18)
        p.end()

    @staticmethod
    def write(p: QPainter, box: tuple[int, int, int, int], text: str, size: int, color: str = "#ffffff") -> None:
        font = QFont("Arial")
        font.setPixelSize(size + 6)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor(color))
        p.drawText(QRectF(*box), int(Qt.AlignmentFlag.AlignCenter), text)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--calm", action="store_true")
    ap.add_argument("--number", type=int, default=1)
    args = ap.parse_args()
    app = QApplication(sys.argv[:1])
    window = Practice(args.calm, args.number)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
