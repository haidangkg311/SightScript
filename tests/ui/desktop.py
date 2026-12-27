# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""A pretend desktop: a launcher, a game and the owner's other window. Nothing here is taken from a real game."""

from __future__ import annotations

from time import monotonic

import cv2
import numpy as np
from PySide6.QtTest import QTest

from sightscript.backends.windows.win32 import WindowInfo
from sightscript.persistence.windows import EMPTY, WindowList
from sightscript.runtime import windows_of

SIZE = (640, 360)
ENTRIES = [{**EMPTY, "key": "launcher", "number": 1, "title": "Start", "unless": "game"}, {**EMPTY, "key": "game", "number": 2, "title": "Game"}]
START = (260, 250, 120, 50)  # the button of the launcher


def texture(box, seed):
    small = np.random.default_rng(seed).integers(0, 255, (box[3] // 10, box[2] // 10, 3), np.uint8)
    return cv2.resize(small, (box[2], box[3]), interpolation=cv2.INTER_CUBIC)


class Client:
    """The windows, the screen and the mouse. A test says what the game shows and what a click does."""

    def __init__(self):
        self.size, self.launcher, self.game, self.front, self.minimized = SIZE, False, True, True, False
        self.ignore, self.above, self.typing, self.sees, self.refuse, self.fetched, self.returned = set(), False, 0, True, False, 0, 0
        self.clicks, self.started, self.moved = [], 0, True

    def windows(self):
        found = [WindowInfo(1, "Game", 7, r"C:\G\Game.exe", (100, 50, *self.size), 96, self.minimized, self.front)] if self.game else []
        return found + ([WindowInfo(2, "Start", 8, r"C:\G\Launcher.exe", (0, 0, *SIZE), 96, False, not (self.game and self.front))] if self.launcher else [])

    def show(self):
        raise NotImplementedError

    def hit(self, x, y):
        raise NotImplementedError

    def grab(self, rect):
        if rect[:2] == (0, 0):
            image = np.full((SIZE[1], SIZE[0], 3), 60, np.uint8)
            x, y, w, h = START
            image[y : y + h, x : x + w] = texture((0, 0, w, h), 8)
            return image
        image = self.show()
        return image if self.size == SIZE else cv2.resize(image, self.size, interpolation=cv2.INTER_AREA)

    def window_at(self, x, y):
        return 99 if self.above else 1 if self.game and self.front else 2

    def where(self):
        return 5, 6

    def move(self, x, y):
        return self.moved

    def click(self, x, y, hold=0):
        self.held = hold
        assert not self.above  # never at a covered window
        self.clicks.append((x, y))
        if self.game and self.front:
            self.hit((x - 100) * SIZE[0] / self.size[0], (y - 50) * SIZE[1] / self.size[1])
        else:
            bx, by, w, h = START
            assert bx <= x <= bx + w and by <= y <= by + h
            self.started += 1
            self.game = self.front = True
        return True

    def drag(self, *_ends):
        return True


class Desk:
    """The owner's other window lies on the game until the game is fetched."""

    def __init__(self, client):
        self.client, self.ignore, self.window_at = client, set(), client.window_at

    def picture(self, _hwnd, _size):
        return self.client.grab((100, 50, *self.client.size)) if self.client.sees else np.zeros((360, 640, 3), np.uint8)

    def busy(self):
        self.client.typing -= 1
        return self.client.typing >= 0

    def fetch(self, _hwnd):
        self.client.fetched += 1
        if not self.client.refuse:
            self.client.above, self.client.front = False, True

    def keep_on_top(self, _hwnd):
        self.client.raised = getattr(self.client, "raised", 0) + 1

    def minimize(self, _hwnd, on):
        self.client.minimized = on

    def give_back(self):
        self.client.returned += 1
        self.client.above, self.client.front = True, False
        return True


def roi(box):
    return box[0] / 640, box[1] / 360, box[2] / 640, box[3] / 360


def connect(w, client):
    """The two windows of the pretend desktop in the owner's list."""
    WindowList(w.ctx.store)._save(ENTRIES)
    w.ctx.runtime.source = windows_of(WindowList(w.ctx.store).all, w.ctx.store.clock, client, client, Desk(client), client.grab)
    return w.ctx.runtime.source


def wait_for(condition, seconds=5):
    end = monotonic() + seconds
    while not condition():
        assert monotonic() < end, "timed out"
        QTest.qWait(5)
