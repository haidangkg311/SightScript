# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""A pretend game with two accounts, and short ways to teach it. The names and places are made up here, not in the application."""

import json
import re

import numpy as np

from tests.glyphs import render_mask
from tests.ui.desktop import SIZE, Client, roi, texture

AVATAR, SEARCH, SWITCH = (10, 10, 50, 50), (20, 290, 60, 50), (560, 300, 60, 40)
FOOD, TEAMS, ID = (300, 6, 150, 24), (470, 6, 90, 24), (240, 100, 160, 24)
CLOSE, FIND, GATHER, BUY = (560, 60, 40, 40), (420, 270, 90, 40), (440, 180, 90, 40), (100, 200, 90, 40)
POPUP = (300, 140, 60, 40)
SCREENS = {"city": ((AVATAR, 31), (SEARCH, 32), (SWITCH, 33)), "profile": ((CLOSE, 35),), "panel": ((FIND, 43), (CLOSE, 35)), "mine": ((GATHER, 45),), "shop": ((BUY, 50),), "odd": ()}
TEXTS = {"city": ("food", "teams"), "profile": ("id",)}


class Game(Client):
    def __init__(self):
        super().__init__()
        self.at, self.who, self.lost, self.sent, self.unread, self.empty, self.popup, self.closed, self.drags = "city", "1001", 0, [], False, False, 0, 0, []
        self.data = {"1001": {"food": "5.2M", "teams": [3, 5]}, "1002": {"food": "100K", "teams": [4, 5]}}

    def text(self, name):
        own = self.data[self.who]
        return self.who if name == "id" else own["food"] if name == "food" else "{}/{}".format(*own["teams"])

    def show(self):
        image = np.full((SIZE[1], SIZE[0], 3), 40, np.uint8)
        for (x, y, w, h), seed in (*SCREENS[self.at], *(((POPUP, 60),) if self.popup > 0 else ())):
            image[y : y + h, x : x + w] = texture((0, 0, w, h), seed)
        for name in TEXTS.get(self.at, ()):
            x, y, _w, _h = {"id": ID, "food": FOOD, "teams": TEAMS}[name]
            mask = render_mask(self.text(name), 2)
            part = image[y + 5 : y + 5 + mask.shape[0], x + 6 : x + 6 + mask.shape[1]]
            part[mask > 0] = 70 if self.unread and name == "food" else 235
        return image

    def hit(self, x, y):
        places = [box for box, _seed in SCREENS[self.at]] if self.popup <= 0 else [POPUP]  # a popup is in front of everything
        hit = next((box for box in places if box[0] <= x <= box[0] + box[2] and box[1] <= y <= box[1] + box[3]), None)
        if self.lost:
            self.lost -= 1
        elif hit == POPUP:
            self.popup, self.closed = self.popup - 1, self.closed + 1
        elif self.at == "city" and hit in (AVATAR, SEARCH):
            self.at = "profile" if hit == AVATAR else "panel"
        elif self.at == "city" and hit == SWITCH:
            self.who = "1002" if self.who == "1001" else "1001"
        elif hit == CLOSE:
            self.at = "city"
        elif hit == FIND and not self.empty:
            self.at = "mine"
        elif hit == GATHER:
            self.data[self.who]["teams"][0] += 1
            self.sent.append(self.who)
            self.at = "city"
        elif hit == BUY:
            self.sent.append("bought")

    def drag(self, *ends):
        self.drags.append(ends)
        return True


PLACES = {
    "city": {"avatar": ("sign", AVATAR), "search": ("button", SEARCH), "switch": ("button", SWITCH), "food": ("area", FOOD), "teams": ("area", TEAMS), "swipe": ("drag", (0.6, 0.5, 0.2, 0.5))},
    "profile": {"close": ("button", CLOSE), "id": ("area", ID)}, "panel": {"find": ("button", FIND)}, "mine": {"gather": ("button", GATHER)}, "shop": {"buy": ("button", BUY)},
    "popup": {"ok": ("button", POPUP)},
}  # fmt: skip


def taught(program):
    """Every screen with its marks. Returns name: key."""
    names = {}
    for screen, marks in PLACES.items():
        game = Game()
        game.at, game.popup = ("odd", 1) if screen == "popup" else (screen, 0)
        image = game.show()
        names[screen] = program.add_screen(screen, image, "game")
        for name, (kind, shape) in marks.items():
            names[name] = program.add_mark(names[screen], name, kind)
            program.draw(names[name], image, shape if kind == "drag" else roi(shape))
    return names


def draw(program, function, boxes, wires):
    """Boxes as ``name: (kind, fields)``; wires as "a.yes>b" or "a.ok>g.p1", values as "a:value>b.image". "=pic" in a field is the input of that name."""
    keys = {name: program.add_box(function, kind, 300 * n, 0, **fields) for n, (name, (kind, fields)) in enumerate(boxes.items())}
    if function in program.functions:
        program.show_ends(function)
    for wire in wires.split():
        start, sort, port, end, slot = re.fullmatch(r"(\w+)([.:])(\w+)>(\w+)\.?([\w.]*)", wire).groups()
        start, end = keys.get(start, start), keys.get(end, end)
        if sort == ":":
            program.connect(function, start, port, end, slot)
        else:
            program.wire(function, start, port, f"{end}.{slot}" if slot else end)
    return keys


def older(program, schema):
    """The file as a version before the tabs wrote it, with one main and its numbers beside it."""
    data = json.loads(json.dumps(program.data)) | {"schema": schema}
    [main] = data.pop("tabs").values()
    data |= {k: main.pop(k) for k in ("mode", "minutes", "actions", "errors", "rest")} | {"main": {k: main[k] for k in ("nodes", "start")}}
    del data["tab"]
    program.folder.mkdir(parents=True, exist_ok=True)
    (program.folder / "program.json").write_text(json.dumps(data), "utf-8")


def noisy(game, box, much, seed=3):
    """The place looks different from what was taught."""
    show, (x, y, wide, high) = game.show, box
    noise = np.random.default_rng(seed).integers(-much, much + 1, (high, wide, 3))

    def changed():
        image = show()
        image[y : y + high, x : x + wide] = np.clip(image[y : y + high, x : x + wide].astype(int) + noise, 0, 255).astype(np.uint8)
        return image

    game.show = changed


def component(program, name, fields, keys="", grow=False):
    """A component with entries, in short. Returns its entries as they are kept."""
    key = program.set_component("", name, [("", f) for f in fields.split()], grow)
    program.add_entries(key, keys.split())
    return program.components[key]["rows"]
