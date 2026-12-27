# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""The program of the owner. Nothing about any other program is known here.

* Screens are captured pictures. On each the owner marks what it is recognized by (sign), buttons, areas to read and drags.
* Functions are drawings: boxes joined by wires, with inputs, outputs and names of their own. A function of the kind
  "watch" is switched on by a call and then steps in whenever its first box recognizes something.
* Wires of two kinds join boxes: ``to`` says what comes next, a link ("→n3.value" written in a field) says where a value
  or a picture comes from. Input and output boxes are the ends of a function; a call shows a dot for each of them.
* ``main`` is the only drawing that can be started. It calls functions and owns the global ``$variables`` and tables.

``run.py`` carries it out, ``look.py`` answers what is visible on one picture.
"""

from __future__ import annotations

import copy
import json
import re
import unicodedata
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path
from typing import Any

import numpy as np

from ..domain.errors import DomainError
from ..paths import atomic_write
from ..vision.frame import encode_png, load_image, to_gray, valid_roi
from . import match
from .components import Components, convert_arrays
from .formula import (
    AREA,
    CELL,
    Book,
    Value,
    check,
    check_condition,
    column,
    constant,
    definition,
    entry_of,
    is_formula,
    item_of,
    key_name,
    local_name,
    locals_in,
    names_in,
    number,
    plain,
    rename_key,
    rename_local,
    split,
    spots,
    target_of,
    tidy,
    timed,
    uses_in,
)
from .look import Look, differ

SCHEMA, MAIN = 7, "main"
RUN: dict[str, Any] = {"mode": "once", "minutes": 120, "actions": 500, "errors": 5, "rest": 2}  # how one tab of the page Run is carried out
MARKS = ("sign", "button", "area", "drag")
TYPES = ("image", "number", "text")
AFTER_WATCH = ("resume", "again", "off", "stop")
# Boxes. kind: (fields, outputs). A parallel box has one more output for each of its cases.
BOXES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "see": (("images", "delay", "wait"), ("yes", "no")),
    "click": (("image", "times", "delay", "wait", "tries", "expect_s", "hold", "pause", "expect"), ("ok", "error")),
    "drag": (("image", "times", "delay", "wait", "tries", "expect_s", "hold", "pause", "expect"), ("ok", "error")),
    "scan": (("image", "into", "reads", "delay", "wait"), ("ok", "error")),
    "parallel": (("cases", "delay", "wait", "most"), ("error",)),
    "compare": (("left", "op", "right", "test"), ("yes", "no", "error")),  # ``test``: several conditions in one line, instead of the others
    "loop": (("mode", "into", "begin", "last", "step", "array", "test", "once", "go_on", "laps", "endless"), ("each", "ok", "error")),  # what hangs on "each" comes back
    "assign": (("into", "value"), ("ok", "error")),
    "call": (("function", "args", "outs", "row"), ("ok", "error", "skip")),
    "unwatch": (("function",), ("ok",)),
    "wait": (("seconds",), ("ok",)),
    "open": (("window",), ("ok", "error")),  # opens its icon; without a window: the first one that has an icon
    "ask": (("text",), ("yes", "no")),
    "end": (("good", "after", "text"), ()),
    "gather": (("ports", "all"), ("ok",)),  # several wires into one; "each" for one after the other
    "spread": (("ports", "value"), ("ok",)),  # one wire into several; one more output for each port
    "input": (("input", "type", "image", "value"), ()),  # in a function: ``input`` names it; in main: a picture or a value
    "output": (("output", "into", "value"), ()),  # in a function: ``output`` names it; in main: where it is written
    "skip": (("aims", "skip_s", "what"), ()),  # for these boxes a picture that is not seen is no error
}
ENDS = {"input": "i", "output": "o", "skip": "k"}  # boxes that nothing leads to; the first letter of their keys
IN_FUNCTION = tuple(BOXES)
IN_MAIN = ("call", "compare", "loop", "assign", "wait", "unwatch", "ask", "end", *tuple(BOXES)[-5:])
PORTS_MOST = 8
FIELDS: dict[str, Any] = {
    "images": [], "image": "", "expect": "", "cases": [], "function": "", "args": {}, "outs": {}, "row": "", "into": "", "reads": "auto", "left": "", "op": "=", "right": "",
    "value": "", "seconds": "1", "text": "", "good": True, "after": "resume", "wait": None, "delay": None, "expect_s": None, "tries": None, "hold": None, "times": 1, "pause": None, "most": 10,
    "ports": [], "all": False, "input": "", "output": "", "type": "value", "aims": [], "skip_s": 5, "what": "function",
    "window": "", "test": "", "mode": "while", "begin": "1", "last": "", "step": "1", "array": "", "once": False, "go_on": False, "laps": None, "endless": False,
}  # fmt: skip
# What a box does that has None in such a field. The owner changes these in the settings: (value, least, most).
DEFAULTS: dict[str, tuple[float, float, float]] = {
    "delay": (1.0, 0.0, 60.0), "wait": (10, 1, 86_400), "tries": (3, 0, 99), "expect_s": (3, 1, 3600), "match": (92, 70, 99), "changed": (2.0, 0.1, 100.0),
    "hold": (0.3, 0.05, 5.0), "pause": (0.5, 0.0, 60.0), "laps": (100, 1, 100_000), "point_x": (50, 0, 100), "point_y": (50, 0, 100), "table_cols": (12, 3, 60), "table_rows": (30, 5, 500),
}  # fmt: skip
BEFORE = {"delay": 1.0, "wait": 10, "tries": 0, "expect_s": 10, "pause": 0.5}  # written in every box up to schema 3
EXPRESSIONS = ("left", "right", "value", "seconds", "begin", "last", "step")
LOOPS = ("while", "count", "rows")
UNKNOWN_MOST = 200
LINK = re.compile(r"→(\w+)\.(.+)")


def link(node: str, port: str) -> str:
    return f"→{node}.{port}"


def link_of(text: Any) -> tuple[str, str] | None:
    """(box, its dot) when a field takes its value over a wire."""
    m = LINK.fullmatch(text) if isinstance(text, str) else None
    return (m[1], m[2]) if m else None


def target(to: str) -> tuple[str, str]:
    """Where a wire ends: the box, and the port of a gathering box."""
    node, _, port = to.partition(".")
    return node, port


def in_order(ports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """By name as ASCII has it: "10" comes before "2", capitals before small letters."""
    return sorted(ports, key=lambda p: p["name"])


class Program(Components):
    """Everything in one folder. Every change is saved by the caller with ``save``."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.window_title: Callable[[str], str] = str  # how the owner calls a window; set by the interface
        self.data: dict[str, Any] = {"schema": SCHEMA, "screens": {}, "marks": {}, "functions": {}, "tabs": {"main1": {"name": MAIN, "nodes": {}, "start": "", **RUN}}, "tab": "main1", "tables": {}, "wide": True, "components": {}, "unknown": [],
                                     "defaults": {k: v[0] for k, v in DEFAULTS.items()}}  # fmt: skip
        self._pictures: dict[str, np.ndarray] = {}
        self._older = b""  # the file of an earlier version; kept beside the new one
        self.left_over: list[str] = []  # arrays of an earlier version that could not become components
        file = folder / "program.json"
        if file.exists():
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                old = data["schema"] in (2, 3, 4, 5)
                assert (old or data["schema"] in (6, SCHEMA)) and all(isinstance(data[k], dict) for k in ("screens", "marks", "functions", "main" if old else "tabs"))
                if old:  # there was one main only
                    main = data.pop("main")
                    data |= {"tabs": {"main1": {"name": MAIN, **main, **{k: data.pop(k, v) for k, v in RUN.items()}}}, "tab": "main1"}
                assert data["tab"] in data["tabs"]
            except (ValueError, KeyError, TypeError, AssertionError) as exc:
                raise DomainError("FLOW_FILE", file.name) from exc
            self.data |= data
            if not data.get("wide"):  # once: tables were small at first
                for table in self.tables.values():
                    table["cols"], table["rows"] = max(table["cols"], DEFAULTS["table_cols"][0]), max(table["rows"], DEFAULTS["table_rows"][0])
            self.data["defaults"] = {k: v[0] for k, v in DEFAULTS.items()} | self.data["defaults"]
            for _key, drawing in self.drawings():
                self._give_delays(drawing["nodes"])
                for node in drawing["nodes"].values():
                    if node["kind"] == "open":  # taught before there could be several icons
                        node.setdefault("window", "")
                    if node["kind"] == "compare":  # taught before there could be several conditions
                        node.setdefault("test", "")
            if data["schema"] < SCHEMA:
                self._older = file.read_bytes()
                self._rewrite(tidy)  # @A@1 is written @A1 now
            if data["schema"] < 7:
                self.left_over = convert_arrays(self)
            if data["schema"] < 4:
                for _key, drawing in self.drawings():
                    for node in drawing["nodes"].values():  # what was never changed follows the settings from now on
                        node |= {f: None for f in DEFAULTS if f in BOXES[node["kind"]][0] and node.get(f, BEFORE.get(f)) == BEFORE.get(f)}
            if data["schema"] == 2:
                self._upgrade()
            self.data["schema"] = SCHEMA
            self._name_ends()

    def _give_delays(self, nodes: dict[str, dict[str, Any]]) -> None:
        """For what was taught before boxes had a delay. For some hours it was called "settle" and belonged to the box before."""
        before: dict[str, float] = {}
        for node in nodes.values():
            seconds = node.pop("settle", None)
            todo, seen = [to for port, to in node["to"].items() if port not in ("no", "error")] if seconds is not None else [], set()
            while todo:
                key = target(todo.pop())[0]
                if key in seen or key not in nodes:
                    continue
                seen.add(key)
                if "delay" in BOXES[nodes[key]["kind"]][0]:
                    before[key] = max(before.get(key, 0.0), seconds)
                else:  # this one does not look at the screen, so the next one that does
                    todo += nodes[key]["to"].values()
        for key, node in nodes.items():
            if "delay" in BOXES[node["kind"]][0]:
                node.setdefault("delay", before.get(key, FIELDS["delay"]))

    def _upgrade(self) -> None:
        """Version 2 knew only names: inputs and outputs become boxes, and a name that stands alone becomes a wire."""
        for key, fn in self.functions.items():
            self.show_ends(key)
            for node in fn["nodes"].values():
                for slot in self.slots(node):
                    text = self.slot(node, slot)
                    if text and self.slot_type(node, slot) == "value" and not number(text) and locals_in(text) == {text.strip().lower()}:
                        self.set_slot(node, slot, self._source(key, text.strip().lower()))

    def _name_ends(self) -> None:
        """Input and output boxes that were made without a name could neither be used nor deleted: they get a free one."""
        for key, fn in self.functions.items():
            for kind in ("input", "output"):
                for node in [n for n in fn["nodes"].values() if n["kind"] == kind]:
                    declared = [i["name"] for i in fn["inputs"]] if kind == "input" else fn["outputs"]
                    if node[kind] in declared:
                        continue
                    taken, n = {*declared, *self.known(key)}, 1
                    while f"{kind}_{n}" in taken:
                        n += 1
                    node[kind] = f"{kind}_{n}"
                    if kind == "input":
                        fn["inputs"].append({"name": node[kind], "type": "number", "default": ""})
                    else:
                        fn["outputs"].append(node[kind])

    def show_ends(self, key: str) -> None:
        """A box for every input and output that has none, and wires instead of "=name"."""
        fn = self.functions[key]
        boxes = {n[f] for n in fn["nodes"].values() for f in ("input", "output") if n["kind"] == f}
        for name in (i["name"] for i in fn["inputs"]):
            if name not in boxes:
                self.add_box(key, "input", *self._beside(key, "input"), input=name)
        for name in fn["outputs"]:
            if name not in boxes:
                self.add_box(key, "output", *self._beside(key, "output"), output=name, value=self._source(key, name))
        for node in fn["nodes"].values():
            for slot in self.slots(node):
                if (text := self.slot(node, slot)).startswith("=") and self.input_box(key, text[1:]):
                    self.set_slot(node, slot, link(self.input_box(key, text[1:]), "value"))

    screens = property(lambda self: self.data["screens"])
    marks = property(lambda self: self.data["marks"])
    functions = property(lambda self: self.data["functions"])
    tables = property(lambda self: self.data["tables"])
    unknown = property(lambda self: self.data["unknown"])
    tabs = property(lambda self: self.data["tabs"])

    # -- files --------------------------------------------------------------------------------------------
    def save(self) -> None:
        for name in self._used() & self._pictures.keys():
            file = self.folder / name
            if not file.exists():
                atomic_write(file, encode_png(self._pictures[name]))
        file = self.folder / "program.json"
        if self._older:
            atomic_write(self.folder / f"program.schema{json.loads(self._older)['schema']}.json", self._older)
            self._older = b""
        if file.exists():
            atomic_write(self.folder / "program.previous.json", file.read_bytes())
        atomic_write(file, json.dumps(self.data, ensure_ascii=False, indent=1).encode())

    def _used(self) -> set[str]:
        names = {n for m in self.marks.values() for look in m["looks"] for n in (*look.get("pictures", []), look["shot"])}
        return names | {f["picture"] for f in self.unknown} | {s["shot"] for s in self.screens.values()}

    def picture(self, name: str) -> np.ndarray | None:
        if name not in self._pictures:
            try:
                self._pictures[name] = load_image(self.folder / name)
            except (OSError, ValueError):
                return None
        return self._pictures[name]

    def keep_picture(self, image: np.ndarray, folder: str = "pictures", stem: str = "") -> str:
        """Names are never used twice, so an older file always stays what it was."""
        if not stem:
            for known, old in list(self._pictures.items())[-12:]:
                if known.startswith(folder) and np.array_equal(old, image):
                    return known
        names = {p.name for p in (self.folder / folder).glob("*.png")} | {n.rpartition("/")[2] for n in self._pictures if n.startswith(folder)}
        n = 1 + max((int(m[1]) for m in (re.search(r"(\d+)\.png$", name) for name in names) if m), default=0)
        name = f"{folder}/{stem + '-' if stem else ''}{n:05d}.png"
        self._pictures[name] = image.copy()
        return name

    @staticmethod
    def _new(group: Mapping[str, Any], prefix: str) -> str:
        return f"{prefix}{1 + max((int(k[len(prefix):]) for k in group if k.startswith(prefix) and k[len(prefix):].isdecimal()), default=0)}"

    @staticmethod
    def _name(name: str, group: Mapping[str, Any], own: str = "") -> str:
        name = " ".join(unicodedata.normalize("NFC", name).split())[:60]
        if not name:
            raise DomainError("FLOW_NAME")
        if any(v["name"].casefold() == name.casefold() for k, v in group.items() if k != own):
            raise DomainError("FLOW_NAME_USED", name)
        return name

    @staticmethod
    def free_name(word: str, group: Mapping[str, Any]) -> str:
        taken, n = {v["name"].casefold() for v in group.values()}, 1
        while f"{word} {n}".casefold() in taken:
            n += 1
        return f"{word} {n}"

    # -- screens and marks ------------------------------------------------------------------------------------
    def of(self, screen: str) -> dict[str, Any]:
        return {k: m for k, m in self.marks.items() if m["screen"] == screen}

    def window_of(self, ref: str) -> str:
        """The key of the window to which a mark or a screen belongs. Empty: any."""
        return str(self.screens.get(self.marks.get(ref, {}).get("screen", ref), {}).get("window", ""))

    def windows_used(self) -> dict[str, list[str]]:
        """Key of a window: the screens and boxes that need it."""
        out: dict[str, list[str]] = {}
        for screen in self.screens.values():
            if screen["window"]:
                out.setdefault(screen["window"], []).append(screen["name"])
        for _key, drawing in self.drawings():
            for node in drawing["nodes"].values():
                if node["kind"] == "open" and node["window"]:
                    out.setdefault(node["window"], []).append(drawing["name"])
        return out

    def add_screen(self, name: str, image: np.ndarray, window: str = "") -> str:
        """``window`` is where the picture was taken; its marks are looked for only there. Empty: in all."""
        key = self._new(self.screens, "s")
        self.screens[key] = {"name": self._name(name, self.screens), "shot": self.keep_picture(image), "window": window}
        return key

    def add_mark(self, screen: str, name: str, kind: str) -> str:
        key = self._new(self.marks, "m")
        self.marks[key] = {"name": self._name(name, self.of(screen)), "screen": screen, "kind": kind, "looks": [], "anywhere": False, "costly": False}
        return key

    def rename(self, ref: str, name: str) -> None:
        if ref in self.screens:
            self.screens[ref]["name"] = self._name(name, self.screens, ref)
        else:
            self.marks[ref]["name"] = self._name(name, self.of(self.marks[ref]["screen"]), ref)

    def title(self, ref: str) -> str:
        """The name of a screen, or a mark with its screen."""
        if ref in self.marks:
            return f"{self.screens[self.marks[ref]['screen']]['name']} / {self.marks[ref]['name']}"
        return str(self.screens[ref]["name"]) if ref in self.screens else ""

    def signs(self, ref: str) -> list[str]:
        """The marks something is recognized by: the mark itself; for a screen its signs, or its first button."""
        if ref in self.marks:
            return [ref] if self.marks[ref]["kind"] in ("sign", "button") else self.signs(self.marks[ref]["screen"])
        own = self.of(ref)
        return [k for k, m in own.items() if m["kind"] == "sign"] or [k for k, m in own.items() if m["kind"] == "button"][:1]

    def mark_for(self, ref: str, box: str) -> str:
        """What a click, drag or scan works on when a whole screen was given."""
        if ref in self.marks:
            return ref
        kinds = {"click": ("button", "sign"), "drag": ("drag",), "scan": ("area",)}[box]
        return next((k for kind in kinds for k, m in self.of(ref).items() if m["kind"] == kind), "")

    def draw(self, mark: str, image: np.ndarray, shape: tuple[float, float, float, float]) -> None:
        """Mark it on a picture. A window of another size is kept beside the ones before."""
        entry, size = self.marks[mark], [int(image.shape[1]), int(image.shape[0])]
        new: dict[str, Any] = {"size": size, "shot": self.keep_picture(image)}
        if entry["kind"] == "drag":
            new["line"] = [round(float(v), 5) for v in shape]
        else:
            if not valid_roi(shape):
                raise DomainError("TEMPLATE_TOO_PLAIN")
            new["box"] = [round(float(v), 5) for v in shape]
            if entry["kind"] != "area":
                x, y, w, h = shape
                patch = image[round(y * size[1]) : round((y + h) * size[1]), round(x * size[0]) : round((x + w) * size[0])]
                gray = to_gray(patch)
                if min(gray.shape) < 8 or float((gray[match.ellipse(*gray.shape) > 0] if entry.get("round") else gray).std()) < 4:
                    raise DomainError("TEMPLATE_TOO_PLAIN")
                new["pictures"] = [self.keep_picture(patch)]
        entry["looks"] = [v for v in entry["looks"] if v["size"] != size] + [new]

    def needed(self, mark: str) -> float:
        """How alike a picture must be (0-1): its own number, or the one of the settings."""
        return float(self.marks[mark].get("match") or self.data["defaults"]["match"]) / 100

    def point(self, mark: str) -> tuple[float, float]:
        """Where a picture is pressed, from its upper left corner (0-1)."""
        own, usual = self.marks[mark].get("point"), self.data["defaults"]
        return (own[0], own[1]) if own else (usual["point_x"] / 100, usual["point_y"] / 100)

    def learn(self, mark: str, image: np.ndarray) -> None:
        """It is on this picture although it was not recognized: keep what it looks like now as well."""
        entry, height, width = self.marks[mark], image.shape[0], image.shape[1]
        look = next((v for v in entry["looks"] if v["size"] == [width, height]), None)
        if look is None or not look.get("pictures"):
            raise DomainError("LEARN_OTHER_SIZE")
        found = Look(self, image).find(mark)
        if found is None or found.score < match.LIKE:
            raise DomainError("LEARN_TOO_DIFFERENT")
        first = self.picture(look["pictures"][0])
        assert first is not None
        h, w = first.shape[:2]
        x = min(max(0, round(found.center[0] * width - w / 2)), width - w)
        y = min(max(0, round(found.center[1] * height - h / 2)), height - h)
        look["pictures"] = [*look["pictures"], self.keep_picture(image[y : y + h, x : x + w])][-match.VIEWS_KEPT :]

    def small_picture(self, ref: str) -> np.ndarray | None:
        """A mark as it was drawn, or a whole screen."""
        for look in self.marks.get(ref, {}).get("looks", [])[:1]:
            image = self.picture((look.get("pictures") or [look["shot"]])[0])
            if image is not None and "box" in look and not look.get("pictures"):
                (x, y, w, h), (width, height) = look["box"], look["size"]
                image = image[round(y * height) : round((y + h) * height), round(x * width) : round((x + w) * width)]
            if image is not None and image.size and self.marks[ref].get("round") and "box" in look and look.get("pictures"):
                image = image.copy()
                image[match.ellipse(*image.shape[:2]) == 0] //= 4  # what does not count
            return image if image is not None and image.size else None
        return self.picture(self.screens[ref]["shot"]) if ref in self.screens else None

    def delete(self, ref: str) -> None:
        """A screen goes with its marks. What a box uses is not deleted."""
        refs = [ref, *(self.of(ref) if ref in self.screens else ())]
        self._unused(refs)
        for r in refs:
            self.screens.pop(r, None)
            self.marks.pop(r, None)

    def _unused(self, refs: list[str]) -> None:
        users = [u for r in refs for u in self.users_of(r)]
        if users:
            raise DomainError("FLOW_IN_USE", "; ".join(users[:4]))

    def places(self, window: str = "") -> list[tuple[float, float, float, float]]:
        """Everything a run looks at or presses in a window, relative to it."""
        out: list[tuple[float, float, float, float]] = []
        for look in (look for k, m in self.marks.items() if not window or self.window_of(k) in ("", window) for look in m["looks"]):
            if "box" in look:
                out.append(tuple(look["box"]))
            else:
                x0, y0, x1, y1 = look["line"]
                out.append((min(x0, x1), min(y0, y1), abs(x1 - x0), abs(y1 - y0)))
        return out

    # -- functions --------------------------------------------------------------------------------------------
    def drawing(self, key: str) -> dict[str, Any]:
        """Of a function, of the open tab (``main``), or of any tab by its own key."""
        return self.main if key == MAIN else self.tabs.get(key) or self.functions[key]  # type: ignore[no-any-return]

    def drawings(self) -> Iterator[tuple[str, dict[str, Any]]]:
        """All of them, also the tabs that are not open."""
        yield from self.tabs.items()
        yield from self.functions.items()

    # -- tabs: several mains, of which the open one is shown and carried out ----------------------------------------------
    @property
    def main(self) -> dict[str, Any]:
        return self.tabs[self.data["tab"]]  # type: ignore[no-any-return]

    def add_tab(self, name: str, like: str = "") -> str:
        """A new main, empty or (``like``) a copy of another one. It is opened at once."""
        name = self._name(" ".join(name.split()), self.tabs)
        key = self._new(self.tabs, "main")
        self.tabs[key] = (copy.deepcopy(self.tabs[like]) if like else {"nodes": {}, "start": "", **RUN}) | {"name": name}
        self.data["tab"] = key
        return key

    def open_tab(self, key: str) -> None:
        assert key in self.tabs
        self.data["tab"] = key

    def rename_tab(self, key: str, name: str) -> None:
        self.tabs[key]["name"] = self._name(" ".join(name.split()), self.tabs, key)

    def delete_tab(self, key: str) -> None:
        if len(self.tabs) == 1:
            raise DomainError("TAB_LAST")
        at = list(self.tabs).index(key)
        del self.tabs[key]
        if self.data["tab"] == key:
            self.data["tab"] = list(self.tabs)[max(at - 1, 0)]

    def function_name(self, key: str) -> str:
        return str(self.main["name"]) if key == MAIN else str(self.functions[key]["name"]) if key in self.functions else ""

    def _ident(self, name: str, own: str = "") -> str:
        name = "_".join(re.findall(r"\w+", unicodedata.normalize("NFC", name)))
        if name.casefold() == MAIN:
            raise DomainError("FLOW_NAME_USED", name)
        return self._name(name, self.functions, own)

    def add_function(self, name: str, kind: str = "sequence") -> str:
        """``kind`` is "sequence" or "watch"."""
        key = self._new(self.functions, "f")
        self.functions[key] = {"name": self._ident(name), "kind": kind, "inputs": [], "outputs": [], "most": 10, "nodes": {}, "start": ""}
        return key

    def rename_function(self, key: str, name: str) -> None:
        self.functions[key]["name"] = self._ident(name, key)

    def copy_function(self, key: str, name: str) -> str:
        new = self.add_function(name)
        self.functions[new] |= {k: copy.deepcopy(v) for k, v in self.functions[key].items() if k != "name"}
        return new

    def delete_function(self, key: str) -> None:
        self._unused([key])
        del self.functions[key]

    def _calls(self, key: str) -> list[dict[str, Any]]:
        return [n for _k, d in self.drawings() for n in d["nodes"].values() if n["kind"] == "call" and n["function"] == key]

    def value(self, node: Mapping[str, Any], name: str) -> float:
        """What a box was told, or what the settings say for all of them."""
        own = node.get(name)
        return self.data["defaults"][name] if own is None else own  # type: ignore[no-any-return]

    def set_default(self, name: str, value: float) -> None:
        _usual, least, most = DEFAULTS[name]
        self.data["defaults"][name] = min(max(value, least), most)

    # -- inputs and outputs -------------------------------------------------------------------------------------
    def _beside(self, key: str, kind: str) -> tuple[float, float]:
        """A free place: inputs stand on the left of everything, outputs on the right."""
        own = [n for n in self.drawing(key)["nodes"].values() if n["kind"] == kind]
        rest = [n for n in self.drawing(key)["nodes"].values() if n["kind"] not in ENDS]
        if own:
            low = max(own, key=lambda n: n["y"])
            return low["x"], low["y"] + 130
        xs, ys = [n["x"] for n in rest] or [0], [n["y"] for n in rest] or [0]
        return (min(xs) - 300, min(ys)) if kind == "input" else (max(xs) + 300, min(ys))

    def input_box(self, key: str, name: str) -> str:
        return next((k for k, n in self.drawing(key)["nodes"].items() if n["kind"] == "input" and n["input"] == name), "")

    def _output_boxes(self, key: str, name: str) -> list[dict[str, Any]]:
        return [n for n in self.functions[key]["nodes"].values() if n["kind"] == "output" and n["output"] == name]

    def _source(self, key: str, name: str) -> str:
        """The wire to the only box that writes a name; the name itself when there are several, nothing when there is none."""
        found = [link(self.input_box(key, name), "value")] if self.input_box(key, name) else []
        for k, n in self.functions[key]["nodes"].items():
            found += [link(k, "value")] if n.get("into") == name else []
            found += [link(k, out) for out, to in n.get("outs", {}).items() if to == name]
        return found[0] if len(found) == 1 else name if found else ""

    def set_input(self, key: str, old: str, name: str, kind: str, default: str = "", at: tuple[float, float] | None = None) -> str:
        """Add an input (``old`` is empty) or change one; boxes and calls follow a new name."""
        fn, name = self.functions[key], local_name(name)
        if kind == "number" and default and number(default) is None:
            raise DomainError("FORMULA_TEXT", default)
        if any(name == other for other in self.known(key) if other != old):
            raise DomainError("LOCAL_USED", name)
        entry = next((i for i in fn["inputs"] if i["name"] == old), None)
        if entry is None:
            entry = {"name": name}
            fn["inputs"].append(entry)
            self.add_box(key, "input", *(at or self._beside(key, "input")), input=name)
        elif "image" in (kind, entry["type"]) and kind != entry["type"]:
            self._input_unused(key, old, wires=True)
        entry |= {"name": name, "type": kind, "default": default}
        if old and old != name:
            for node in fn["nodes"].values():
                if node.get("input") == old:
                    node["input"] = name
            self._rename_local(key, old, name)
            for node in self._calls(key):
                node["args"] = {name if k == old else k: v for k, v in node["args"].items()}
        return name

    def set_output(self, key: str, old: str, name: str, at: tuple[float, float] | None = None, value: str | None = None) -> str:
        """Add an output or give one another name. ``value`` is what it hands out; usually the name it is called like."""
        fn, name = self.functions[key], local_name(name)
        if name in fn["outputs"] and name != old:
            raise DomainError("LOCAL_USED", name)
        if not old:
            fn["outputs"].append(name)
            self.add_box(key, "output", *(at or self._beside(key, "output")), output=name, value=self._source(key, name) if value is None else value)
            return name
        if name != old:
            self._keep_places(key, old)
        fn["outputs"] = [name if o == old else o for o in fn["outputs"]]
        for node in self._output_boxes(key, old):
            node["output"] = name
        for _k, drawing in self.drawings():
            callers = {k for k, n in drawing["nodes"].items() if n["kind"] == "call" and n["function"] == key}
            for node in drawing["nodes"].values():
                for slot in self.slots(node):
                    if (found := link_of(self.slot(node, slot))) and found[0] in callers and found[1] == old:
                        self.set_slot(node, slot, link(found[0], name))
        for node in self._calls(key):
            node["outs"] = {name if k == old else k: v for k, v in node["outs"].items()}
        return name

    def _keep_places(self, key: str, output: str) -> None:
        """A call that writes a whole row finds the column by the name of the output. With a new name it is told where to write instead."""
        for tab in self.tabs.values():
            for node in tab["nodes"].values():
                if node["kind"] == "call" and node["function"] == key and node.get("row"):
                    try:
                        place = self.row_places(node).get(output)
                    except DomainError:
                        continue
                    if place:
                        node["outs"][output] = place

    def _input_unused(self, key: str, name: str, wires: bool = False) -> None:
        """Refuse when a formula works with the name, or (``wires``) when a wire leads from it."""
        nodes, box = self.functions[key]["nodes"], self.input_box(key, name)
        users = [f"{self.functions[key]['name']} → {self.box_name(key, n)}" for n in nodes.values()
                 if name in self._locals_of(n) or wires and any((found := link_of(self.slot(n, s))) and found[0] == box for s in self.slots(n))]  # fmt: skip
        if users:
            raise DomainError("FLOW_IN_USE", "; ".join(users[:4]))

    def drop_input(self, key: str, name: str) -> None:
        """What was joined to it gets its usual value back."""
        self._input_unused(key, name)
        fn, box = self.functions[key], self.input_box(key, name)
        usual = self._usual(key, name)
        for node in fn["nodes"].values():
            for slot in self.slots(node):
                if (found := link_of(self.slot(node, slot))) and found[0] == box:
                    self.set_slot(node, slot, usual)
        fn["inputs"] = [i for i in fn["inputs"] if i["name"] != name]
        self._drop_ends(key, "input", name)
        for node in self._calls(key):
            node["args"].pop(name, None)

    def _drop_ends(self, key: str, kind: str, name: str) -> None:
        nodes = self.functions[key]["nodes"]
        for k in [k for k, n in nodes.items() if n["kind"] == kind and n[kind] == name]:
            del nodes[k]

    def _usual(self, key: str, name: str) -> str:
        entry = next(i for i in self.functions[key]["inputs"] if i["name"] == name)
        return f'"{entry["default"]}"' if entry["type"] == "text" else str(entry["default"])

    def drop_output(self, key: str, name: str) -> None:
        """What was handed out stays inside the function."""
        fn = self.functions[key]
        fn["outputs"] = [o for o in fn["outputs"] if o != name]
        self._drop_ends(key, "output", name)
        for node in self._calls(key):
            node["outs"].pop(name, None)
        self.prune()

    def make_input(self, key: str, node: str, slot: str, name: str) -> str:
        """Turn what is written in a box into an input; the value of now is used when a call gives none."""
        box = self.functions[key]["nodes"][node]
        now, image = self.slot(box, slot), self.slot_type(box, slot) == "image"
        if link_of(now):
            raise DomainError("LOCAL_USED", self.shown(key, now))
        if not image and locals_in(now):
            raise DomainError("INPUT_FIXED")
        kind = "image" if image else "number" if not now or Book({}, {}).value(now.strip('"')).__class__ is float else "text"
        made = self.set_input(key, "", name, kind, now if image else now.strip('"'))
        self.set_slot(box, slot, link(self.input_box(key, made), "value"))
        return made

    def fix_input(self, key: str, node: str, slot: str) -> None:
        """The other way round: the usual value of the input is written in the box again."""
        nodes = self.functions[key]["nodes"]
        found = link_of(self.slot(nodes[node], slot))
        assert found is not None
        name = nodes[found[0]]["input"]
        self.set_slot(nodes[node], slot, self._usual(key, name))
        try:
            self._input_unused(key, name, wires=True)
        except DomainError:
            return  # another box still uses it
        self.drop_input(key, name)

    def is_input(self, key: str, text: str) -> bool:
        found = link_of(text)
        return key != MAIN and bool(found) and self.functions[key]["nodes"].get(found[0], {}).get("kind") == "input"  # type: ignore[index]

    # -- dots: what a box takes and what it gives -----------------------------------------------------------------------
    def slots(self, node: Mapping[str, Any]) -> list[str]:
        """Everything of a box that a value or a picture can be plugged into."""
        kind = node["kind"]
        if kind in ("input", "skip"):
            return []
        out = [f"images.{i}" for i in range(len(node.get("images", [])))] + [f for f in ("image", "expect") if f in node]
        out += [f"cases.{c['id']}" for c in node.get("cases", [])] + self.expressions(node)
        out += [f"args.{i['name']}" for i in self.functions.get(node.get("function"), {}).get("inputs", [])] if kind == "call" else []
        return out + ([f"ports.{p['id']}" for p in node["ports"]] if kind == "gather" else [])

    @staticmethod
    def waits(node: Mapping[str, Any]) -> list[tuple[dict[str, Any], str]]:
        """Where a box keeps a time that was written as a formula: the ports of a gathering box, and a delay."""
        ports = [(p, "wait") for p in node.get("ports", []) if p.get("wait")]
        return ports + ([(node, "delay")] if isinstance(node.get("delay"), str) else [])  # type: ignore[list-item]

    def set_wait(self, key: str, node: str, text: str, port: str = "") -> None:
        """Before a box looks at the screen, or before a port of a gathering box passes on: seconds, a name, or a calculation."""
        box, text = self.drawing(key)["nodes"][node], text.strip()[:300]
        check(timed(text), key != MAIN)
        if key == MAIN and text and number(text) is None and not is_formula(timed(text)):
            raise DomainError("FORMULA_TEXT", text[:40])
        text = tidy(text) if key == MAIN else text
        if port:
            next(p for p in box["ports"] if p["id"] == port)["wait"] = text
        else:
            seconds = number(text)
            box["delay"] = None if not text else text if seconds is None else max(0.0, seconds)

    @staticmethod
    def expressions(node: Mapping[str, Any]) -> list[str]:
        """The fields with a formula that count now. The others keep what is in them."""
        if node["kind"] == "loop":
            return ["begin", *([] if node["endless"] else ["last"]), "step"] if node["mode"] == "count" else []
        return [f for f in EXPRESSIONS if f in node and not node.get("test")]

    @staticmethod
    def _part(node: Mapping[str, Any], slot: str) -> tuple[Any, Any]:
        """The container and the key a slot is written in."""
        field, _, more = slot.partition(".")
        if field == "images":
            return node["images"], int(more)
        if field == "args":
            return node["args"], more
        if field in ("cases", "ports"):
            return next(c for c in node[field] if c["id"] == more), "image" if field == "cases" else "value"
        return node, field

    def slot(self, node: Mapping[str, Any], slot: str) -> str:
        part, key = self._part(node, slot)
        return str(part.get(key, "") if isinstance(part, dict) else part[key])

    def set_slot(self, node: Mapping[str, Any], slot: str, text: str) -> None:
        part, key = self._part(node, slot)
        if slot.startswith("args.") and not text:
            part.pop(key, None)
        else:
            part[key] = text

    def slot_type(self, node: Mapping[str, Any], slot: str) -> str:
        """ "image", "value", or "any" for what only passes something on."""
        field, _, more = slot.partition(".")
        if field == "args":
            return "image" if more in self._picture_inputs(node) else "value"
        return "any" if field == "ports" or node["kind"] == "spread" else "image" if field in ("images", "image", "expect", "cases") else "value"

    def gives(self, node: Mapping[str, Any]) -> list[str]:
        """The values a box has when it is done."""
        kind = node["kind"]
        if kind == "call":
            return list(self.functions.get(node["function"], {}).get("outputs", []))
        if kind == "gather":
            return [p["id"] for p in node["ports"]] if node["all"] else ["value"]
        return ["value"] if kind in ("input", "scan", "assign", "spread") or kind == "loop" and node["mode"] != "while" else []

    def give_type(self, key: str, node: str, port: str, seen: tuple[str, ...] = ()) -> str:
        box = self.drawing(key)["nodes"][node]
        if box["kind"] == "input":
            kind = box["type"] if key == MAIN else next(i["type"] for i in self.functions[key]["inputs"] if i["name"] == box["input"])
            return "image" if kind == "image" else "value"
        if box["kind"] not in ("gather", "spread") or node in seen:
            return "value"
        slots = [f"ports.{port}"] if box["kind"] == "gather" and box["all"] else self.slots(box)
        found = [link_of(self.slot(box, s)) for s in slots]
        return next((self.give_type(key, *f, (*seen, node)) for f in found if f and f[0] in self.drawing(key)["nodes"]), "any")

    def shown(self, key: str, text: str) -> str:
        """What a field holds, in the words of the owner: a picture, the box a wire comes from, or the text itself."""
        found = link_of(text)
        if found is None:
            return self.title(text) or text
        box = self.drawing(key)["nodes"].get(found[0])
        if box is None:
            return "?"
        if box["kind"] == "input":
            return f"⟨{self.box_name(key, box)}⟩"
        port = next((p["name"] for p in box.get("ports", []) if p["id"] == found[1]), found[1])
        return f"⟨{box.get('into') or self.box_name(key, box) or box['kind']}{'' if port == 'value' else f' → {port}'}⟩"

    def connect(self, key: str, start: str, port: str, end: str, slot: str = "") -> None:
        """Plug a value of one box into another. Without a dot the first one that fits and is free is taken."""
        nodes = self.drawing(key)["nodes"]
        source, box = nodes[start], nodes[end]
        port = port or next(iter(self.gives(source)), "")
        if not port or start == end:
            raise DomainError("LINK_NOTHING", self.box_name(key, source))
        kind = self.give_type(key, start, port)
        fresh = source["kind"] == "input" and self._fresh(key, start)  # it becomes what it is plugged into

        def fits(s: str) -> bool:
            return fresh or "any" in (kind, self.slot_type(box, s)) or kind == self.slot_type(box, s)

        if not slot:
            good = [s for s in self.slots(box) if fits(s) and s != "expect"]
            slot = next((s for s in good if not self.slot(box, s)), good[0] if good else "")
            if not slot and box["kind"] == "see" and "image" in (kind, "image" if fresh else ""):
                box["images"].append("")
                slot = f"images.{len(box['images']) - 1}"
        if not slot:
            raise DomainError("LINK_NO_SLOT", self.box_name(key, box))
        if not fits(slot):
            raise DomainError("LINK_TYPE")
        if key == MAIN and source["kind"] == "input" and box["kind"] == "output":
            raise DomainError("LINK_IDLE")
        if fresh:
            self._become(key, source, self.slot_type(box, slot), self.slot(box, slot))
        self.set_slot(box, slot, link(start, port))

    def _fresh(self, key: str, node: str) -> bool:
        """An input that nothing was said about and nothing is joined to yet."""
        nodes = self.drawing(key)["nodes"]
        box = nodes[node]
        if any((found := link_of(self.slot(n, s))) and found[0] == node for n in nodes.values() for s in self.slots(n)):
            return False
        if key == MAIN:
            return not box["image"] and not box["value"]
        entry = next(i for i in self.functions[key]["inputs"] if i["name"] == box["input"])
        return not entry["default"] and box["input"] not in {n for other in nodes.values() for n in self._locals_of(other)} and not any(box["input"] in c["args"] for c in self._calls(key))

    def _become(self, key: str, box: dict[str, Any], kind: str, now: str) -> None:
        """Take over the type and what was written there before."""
        now = "" if link_of(now) else now
        if key == MAIN:
            box["type"] = "image" if kind == "image" else "value"
            box["image" if kind == "image" else "value"] = now
            return
        entry = next(i for i in self.functions[key]["inputs"] if i["name"] == box["input"])
        if kind == "image":
            entry |= {"type": "image", "default": now}
        elif now and not locals_in(now):
            plain_text = now.strip('"')
            entry |= {"type": "number" if number(plain_text) is not None else "text", "default": plain_text}
        elif entry["type"] == "image":
            entry["type"] = "number"

    def unplug(self, key: str, node: str, slot: str) -> None:
        self.set_slot(self.drawing(key)["nodes"][node], slot, self.unplugged(key, node, slot))

    def unplugged(self, key: str, node: str, slot: str) -> str:
        """What is written there without the wire: the usual value of an input, or nothing."""
        box = self.drawing(key)["nodes"][node]
        found = link_of(self.slot(box, slot))
        name = self.drawing(key)["nodes"].get(found[0], {}).get("input", "") if found else ""
        return self._usual(key, name) if name and key != MAIN and not slot.startswith("args.") and box["kind"] != "output" else ""

    def taken(self, key: str, node: str, port: str) -> bool:
        """Whether a wire takes this value somewhere."""
        return any(link_of(self.slot(n, s)) == (node, port) for n in self.drawing(key)["nodes"].values() for s in self.slots(n))

    def aim(self, key: str, skip: str, node: str, on: bool) -> None:
        nodes = self.drawing(key)["nodes"]
        aims = nodes[skip]["aims"]
        if on and nodes[node]["kind"] not in (("call",) if key == MAIN else ("see", "click", "drag", "scan", "parallel", "call")):
            raise DomainError("SKIP_WHAT", self.box_name(key, nodes[node]))
        nodes[skip]["aims"] = [a for a in aims if a != node] + ([node] if on else [])

    def prune(self) -> None:
        """Take away wires that lead to or come from something that is gone."""
        for _key, drawing in self.drawings():
            nodes = drawing["nodes"]
            for box in nodes.values():
                for slot in self.slots(box):
                    if (found := link_of(self.slot(box, slot))) and (found[0] not in nodes or found[1] not in self.gives(nodes[found[0]])):
                        self.set_slot(box, slot, "")
                ports = {(k, p["id"]) for k, n in nodes.items() if n["kind"] == "gather" for p in n["ports"]} | {(k, "") for k in nodes}
                box["to"] = {port: to for port, to in box["to"].items() if target(to) in ports and port in self.outputs(box)}
                if "aims" in box:
                    box["aims"] = [a for a in box["aims"] if a in nodes]

    def fits(self, box: str) -> list[str]:
        """What can be chosen for a kind of box, screen by screen. "any": for the input of a call."""
        kinds = {"click": ("button", "sign", "area"), "drag": ("drag",), "scan": ("area",), "any": MARKS}.get(box, ("sign", "button"))
        out = []
        for screen in self.screens:
            if box in ("see", "any") and self.signs(screen):
                out.append(screen)
            out += [k for k, m in self.of(screen).items() if m["kind"] in kinds]
        return out

    def _picture_inputs(self, node: Mapping[str, Any]) -> set[str]:
        """The inputs of a called function that take a picture; what is given to the others is a formula."""
        return {i["name"] for i in self.functions.get(node.get("function"), {}).get("inputs", []) if i["type"] == "image"}

    def refs(self, node: Mapping[str, Any]) -> list[str]:
        """The pictures that are written in a box; what comes over a wire is not known here."""
        out = [*node.get("images", []), node.get("image", ""), node.get("expect", ""), *(c["image"] for c in node.get("cases", []))]
        pictures = self._picture_inputs(node)
        return [r for r in out + [v for k, v in node.get("args", {}).items() if k in pictures] if r and not link_of(r)]

    def pictures_of(self, key: str, node: Mapping[str, Any]) -> list[str]:
        """The same, with the usual pictures of the inputs that are plugged in."""
        out = self.refs(node)
        for found in (link_of(self.slot(node, s)) for s in self.slots(node)):
            box = self.drawing(key)["nodes"].get(found[0], {}) if found else {}
            if box.get("kind") == "input":
                out += [i["default"] for i in self.drawing(key).get("inputs", []) if i["name"] == box["input"] and i["type"] == "image"] + ([box["image"]] if box["image"] else [])
        return [r for r in dict.fromkeys(out) if r]

    def _locals_of(self, node: Mapping[str, Any]) -> set[str]:
        """Names a box reads or writes."""
        pictures = self._picture_inputs(node)
        texts = [node[f] for f in self.expressions(node)] + [node.get("test", "")] + [v for k, v in node.get("args", {}).items() if k not in pictures] + [where[f] for where, f in self.waits(node)]
        out = {n for t in texts for n in locals_in(t)}
        return out | ({node["into"]} if node.get("into") else set()) | {v for v in node.get("outs", {}).values() if v}

    def _rename_local(self, key: str, old: str, new: str) -> None:
        for node in self.functions[key]["nodes"].values():
            for f in (*EXPRESSIONS, "test"):
                if f in node and not link_of(node[f]):
                    node[f] = rename_local(node[f], old, new)
            for where, f in self.waits(node):
                where[f] = rename_local(where[f], old, new)
            if node.get("into") == old:
                node["into"] = new
            if "args" in node:
                pictures = self._picture_inputs(node)
                node["args"] = {k: v if k in pictures or link_of(v) else rename_local(v, old, new) for k, v in node["args"].items()}
                node["outs"] = {k: new if v == old else v for k, v in node["outs"].items()}

    def rename_name(self, key: str, old: str, new: str) -> str:
        """Another name for something inside a function: an input, an output, or what its boxes write."""
        fn, new = self.functions[key], local_name(new)
        if new == old:
            return new
        if new in (*self.known(key), *fn["outputs"]):
            raise DomainError("LOCAL_USED", new)
        entry = next((i for i in fn["inputs"] if i["name"] == old), None)
        if entry:
            self.set_input(key, old, new, entry["type"], entry["default"])
        else:
            self._rename_local(key, old, new)
        if old in fn["outputs"]:
            self.set_output(key, old, new)
        return new

    def _is_ref(self, text: str) -> bool:
        return text in self.marks or text in self.screens

    def known(self, key: str) -> list[str]:
        """Every name that exists inside a function: inputs and what its boxes write."""
        fn = self.functions[key]
        written = [w for n in fn["nodes"].values() for w in (n.get("into", ""), *n.get("outs", {}).values()) if w]
        return list(dict.fromkeys([i["name"] for i in fn["inputs"]] + written))

    # -- boxes ----------------------------------------------------------------------------------------------------
    def add_box(self, key: str, kind: str, x: float = 0, y: float = 0, **fields: Any) -> str:
        drawing = self.drawing(key)
        node = self._new(drawing["nodes"], ENDS.get(kind, "n"))
        drawing["nodes"][node] = {"kind": kind, "name": "", "x": round(x), "y": round(y), "to": {}, **{f: copy.deepcopy(FIELDS[f]) for f in BOXES[kind][0]}, **fields}
        if kind in ("gather", "spread") and not fields.get("ports"):
            for _n in range(2):
                self.add_port(key, node)
        if kind not in ENDS:
            drawing["start"] = drawing["start"] or node
        return node

    def delete_box(self, key: str, node: str) -> None:
        """An input or output goes with its last box."""
        drawing = self.drawing(key)
        kind = drawing["nodes"][node]["kind"]
        if key != MAIN and kind in ("input", "output"):
            name = drawing["nodes"][node][kind]
            declared = [i["name"] for i in drawing["inputs"]] if kind == "input" else drawing["outputs"]
            if name in declared and sum(n["kind"] == kind and n[kind] == name for n in drawing["nodes"].values()) == 1:
                (self.drop_input if kind == "input" else self.drop_output)(key, name)
                return
        del drawing["nodes"][node]
        if drawing["start"] == node:
            drawing["start"] = next((k for k, n in drawing["nodes"].items() if n["kind"] not in ENDS), "")
        self.prune()

    def add_port(self, key: str, node: str) -> str:
        """The next port of a gathering or spreading box; "01", "02", … so that they come in this order."""
        box = self.drawing(key)["nodes"][node]
        if len(box["ports"]) >= PORTS_MOST:
            raise DomainError("PORTS_MOST")
        port, n = self._new({p["id"]: p for p in box["ports"]}, "p"), 1
        while f"{n:02d}" in [p["name"] for p in box["ports"]]:
            n += 1
        box["ports"].append({"id": port, "name": f"{n:02d}"} | ({"value": "", "wait": ""} if box["kind"] == "gather" else {}))
        return port

    def name_port(self, key: str, node: str, port: str, name: str) -> None:
        box, name = self.drawing(key)["nodes"][node], " ".join(unicodedata.normalize("NFC", name).split())[:20]
        if not name:
            raise DomainError("FLOW_NAME")
        if any(p["name"] == name and p["id"] != port for p in box["ports"]):
            raise DomainError("FLOW_NAME_USED", name)
        next(p for p in box["ports"] if p["id"] == port)["name"] = name

    def drop_port(self, key: str, node: str, port: str) -> None:
        box = self.drawing(key)["nodes"][node]
        if len(box["ports"]) <= 2:
            raise DomainError("PORTS_LEAST")
        box["ports"] = [p for p in box["ports"] if p["id"] != port]
        self.prune()

    def add_case(self, key: str, node: str, image: str) -> str:
        cases = self.drawing(key)["nodes"][node]["cases"]
        case = self._new({c["id"]: c for c in cases}, "c")
        cases.append({"id": case, "image": image, "press": False, "leave": False})
        return case

    def drop_case(self, key: str, node: str, case: str) -> None:
        box = self.drawing(key)["nodes"][node]
        box["cases"] = [c for c in box["cases"] if c["id"] != case]
        box["to"].pop(case, None)

    @staticmethod
    def outputs(node: Mapping[str, Any]) -> list[str]:
        ports = [c["id"] for c in node.get("cases", [])] + ([p["id"] for p in in_order(node["ports"])] if node["kind"] == "spread" else [])
        return [*ports, *(["each"] if node["kind"] == "gather" and not node["all"] else []), *BOXES[node["kind"]][1]]

    def wire(self, key: str, node: str, port: str, to: str) -> None:
        """Every output leads to one box, or to one port of a gathering box; any number of wires may arrive."""
        box = self.drawing(key)["nodes"][node]
        if to and self.drawing(key)["nodes"][target(to)[0]]["kind"] in ENDS:
            raise DomainError("WIRE_END")
        end = self.drawing(key)["nodes"][to] if to and not target(to)[1] else {}
        if end.get("kind") == "gather" and not any(p["value"] for p in end["ports"]) and target(box["to"].get(port, ""))[0] != to:
            taken = {target(t)[1] for n in self.drawing(key)["nodes"].values() for t in n["to"].values() if target(t)[0] == to}
            free = next((p["id"] for p in in_order(end["ports"]) if p["id"] not in taken), "")
            to = f"{to}.{free or self.add_port(key, to)}"  # dropped on the box itself: the next free port, a new one if need be
        box["to"].pop(port, None)
        if to:
            box["to"][port] = to

    def box_name(self, key: str, node: Mapping[str, Any]) -> str:
        """The name the owner gave, else what the box works with."""
        if node["name"]:
            return str(node["name"])
        kind = node["kind"]
        if kind in ("call", "unwatch"):
            return self.function_name(node["function"]) or "…"
        if kind == "loop":
            what = {"while": "", "count": f"{node['into'] or 'i'} = {self.shown(key, node['begin']) or '…'} … {'∞' if node['endless'] else self.shown(key, node['last']) or '…'}", "rows": f"{node['into'] or '…'} ← {node['array'] or '…'}"}[node["mode"]]
            return " && ".join(p for p in (what, "" if node["endless"] else node["test"]) if p) or ("∞" if node["endless"] else "…")
        if kind == "compare" and node["test"]:
            return str(node["test"])
        if kind == "compare":
            return f"{self.shown(key, node['left']) or '…'} {node['op']} {self.shown(key, node['right']) or '…'}"
        if kind == "assign":
            return f"{node['into'] or '…'} = {self.shown(key, node['value']) or '…'}"
        if kind == "scan" and node["into"]:
            return f"{node['into']} ← {self.shown(key, node['image']) or '…'}"
        if kind in ("see", "click", "drag", "scan", "parallel"):
            slots = [s for s in self.slots(node) if s != "expect"]
            return ", ".join(t for t in (self.shown(key, self.slot(node, s)) for s in (slots if kind == "parallel" else slots[:1])) if t)[:60]
        if kind == "input":
            return str(node["input"] or (self.title(node["image"]) if node["type"] == "image" else node["value"]) or "…")
        if kind == "output":
            return str(node["output"] or node["into"] or "…")
        if kind in ("gather", "spread"):
            return " ".join(p["name"] for p in in_order(node["ports"]))
        if kind == "skip":
            return f"{node['skip_s']} s"
        if kind == "wait":
            return self.shown(key, node["seconds"])
        if kind == "open":
            return self.window_title(node["window"]) if node["window"] else ""
        return str(node.get("text") or "")

    @staticmethod
    def unfinished(node: Mapping[str, Any]) -> bool:
        """The box works with a picture and has none yet."""
        return node["kind"] in ("see", "click", "drag", "scan", "parallel")

    def users_of(self, ref: str) -> list[str]:
        """Boxes that work with a screen, a mark or a function."""
        out = []
        for key, d in self.drawings():
            out += [f"{d['name']} → {self.box_name(key, n) or n['kind']}" for n in d["nodes"].values() if ref in self.refs(n) or n.get("function") == ref]
            out += [f"{self.function_name(key)}({i['name']})" for i in d.get("inputs", []) if i["type"] == "image" and i["default"] == ref]
        return out

    def variables(self, own: bool = False) -> dict[str, str]:
        """Every global variable that main writes, and what writes it. ``own``: only the open tab."""
        out: dict[str, str] = {}
        for tab in [self.main] if own else self.tabs.values():
            nodes, several = tab["nodes"], f"{tab['name']}: " if len(self.tabs) > 1 else ""
            for n in nodes.values():
                if n.get("into", "").startswith("$") and not item_of(n["into"]):
                    found = link_of(n.get("value"))
                    call = nodes.get(found[0], {}) if found else {}
                    source = f"{several}{self.function_name(call['function'])} → {found[1]}" if found and call.get("kind") == "call" else tab["name"]
                    out.setdefault(n["into"], source)
                for name, target in [*n.get("outs", {}).items(), *(self.row_feeds(n).items() if n.get("row") else ())]:
                    if target.startswith("$") and not item_of(target):
                        out[target] = f"{several}{self.function_name(n['function'])} → {name}"
        return out

    # -- a function that fills a whole entry of a component: $store[$id] ---------------------------------------------------------------------
    def _free_outputs(self, box: Mapping[str, Any]) -> list[str]:
        fn = self.functions.get(box["function"])
        return [o for o in fn["outputs"] if not box["outs"].get(o)] if fn else []

    def row_feeds(self, box: Mapping[str, Any]) -> dict[str, str]:
        """Outputs with the name of a variable that says which row: ``id`` goes to ``$id`` first."""
        used = names_in(box["row"]) - {entry_of(box["row"])}
        return {o: f"${o}" for o in self._free_outputs(box) if f"${o}" in used}

    def row_places(self, box: Mapping[str, Any]) -> dict[str, str]:
        """Where every output goes that has no place of its own: into the field with its name."""
        own, out = self.component(entry_of(box["row"])), self.row_feeds(box)
        if own is None:
            raise DomainError("COMPONENT_NONE", entry_of(box["row"]))
        return out | {o: f"{box['row']}.{o}" for o in self._free_outputs(box) if o not in out and o in own["fields"][1:]}

    # -- what is known about every name --------------------------------------------------------------------------------------
    def _writes(self, node: Mapping[str, Any]) -> list[str]:
        """The names a box writes; no cells and no items of arrays."""
        found = [node.get("into", "") if node["kind"] != "loop" or node["mode"] != "while" else "", *node.get("outs", {}).values(), *(self.row_feeds(node).values() if node.get("row") else ())]
        return [w for w in found if w and not w.startswith("@") and "[" not in w]

    def _reads(self, node: Mapping[str, Any]) -> list[str]:
        """Every text of a box that takes something: formulas, and places that depend on a value."""
        out = [node[f] for f in self.expressions(node)] + [node.get(f, "") for f in ("test", "row", "array")] + list(node.get("args", {}).values())
        out += [t for t in (node.get("into", ""), *node.get("outs", {}).values()) if "[" in t or "@" in t]
        return [str(t) for t in out + [p.get("value", "") for p in node.get("ports", [])] + [where[f] for where, f in self.waits(node)] if t]

    def constants(self, key: str) -> dict[str, set[float]]:
        """Names that a box sets to a number like $90 and nothing else may write. Those of main count for all tabs."""
        out: dict[str, set[float]] = {}
        for nodes in [t["nodes"] for t in self.tabs.values()] if key == MAIN else [self.functions[key]["nodes"]]:
            for n in nodes.values():
                if n["kind"] == "assign" and n["into"] and (value := constant(n["value"])) is not None:
                    out.setdefault(n["into"], set()).add(value)
        return out

    def _lock_problems(self, key: str, node: Mapping[str, Any]) -> Iterator[tuple[str, str]]:
        """A constant is set once, or always to the same."""
        locked = self.constants(key)
        own = constant(node.get("value")) if node["kind"] == "assign" else None
        for name in self._writes(node):
            if name not in locked:
                continue
            if own is None:
                yield "CONSTANT_LOCKED", f"{name}: {next(w for w, n in self._writers(key, name) if constant(n.get('value')) is not None)}"
            elif len(locked[name]) > 1:
                yield "CONSTANT_TWICE", f"{name}: {', '.join(plain(v) for v in sorted(locked[name]))}"
            elif others := [w for w, writer in self._writers(key, name) if constant(writer.get("value")) is None]:
                yield "CONSTANT_LOCKED", f"{name}: {', '.join(others[:3])}"
            elif key != MAIN and name in [i["name"] for i in self.functions[key]["inputs"]]:
                yield "CONSTANT_LOCKED", name

    def _writers(self, key: str, name: str) -> list[tuple[str, Mapping[str, Any]]]:
        drawings = list(self.tabs.values()) if key == MAIN else [self.functions[key]]
        return [(f"{d['name']} → {self.box_name(key, n) or n['kind']}", n) for d in drawings for n in d["nodes"].values() if name in self._writes(n)]

    def globals_read(self, own: bool = False) -> dict[str, list[str]]:
        """Where every global variable is used. ``own``: only in the open tab."""
        out: dict[str, list[str]] = {}
        for tab in [self.main] if own else self.tabs.values():
            for n in tab["nodes"].values():
                for name in dict.fromkeys(x for text in self._reads(n) for x in names_in(text)):
                    out.setdefault(name, []).append(f"{tab['name']} → {self.box_name(MAIN, n) or n['kind']}")
        for key, table in {} if own else self.tables.items():
            for cell, text in table["cells"].items():
                found = definition(text)
                for name in names_in(found[1] if found else text):
                    out.setdefault(name, []).append(self._place(key, cell))
        for c in {} if own else self.components.values():
            for row in c["rows"]:
                for name in {n for text in row.values() for n in names_in(text)}:
                    out.setdefault(name, []).append(f"{c['name']}[{row[c['fields'][0]]}]")
        return out

    def global_kind(self, name: str) -> str:
        """component, constant, cell, main (a box writes it), unset (only read) or idle (nobody knows it)."""
        if name in self.component_names():
            return "component"
        for table in self.tables.values():
            for text in table["cells"].values():
                if (found := definition(text)) and found[0] == name:
                    return "constant" if constant(found[1]) is not None else "cell"
        if name in self.constants(MAIN):
            return "constant"
        return "main" if name in self.variables() else "unset" if name in self.names_used() else "idle"

    def rename_variable(self, old: str, new: str, stored: Iterable[str] = ()) -> str:
        """Another name for a global variable, in all tabs and tables. ``stored``: names that have a value now."""
        new = key_name(new)
        if new == old:
            return new
        if not new[1].isalpha():
            raise DomainError("FLOW_KEY")
        if new in self.component_names():
            raise DomainError("COMPONENT_NAME", new)
        if new in self.names_used() | self.variables().keys() | set(stored):
            raise DomainError("VARIABLE_USED", new)
        for tab in self.tabs.values():
            for node in tab["nodes"].values():
                if node.get("row"):  # there the output had the name of the variable
                    node["outs"] |= {o: v for o, v in self.row_feeds(node).items() if v == old}
        self._rewrite(lambda text: rename_key(text, old, new), "$")
        return new

    def locals_of(self, key: str) -> list[dict[str, Any]]:
        """Every name of a function: its kinds, who writes it and who uses it."""
        fn, locked, out = self.functions[key], self.constants(key), []
        links: dict[str, list[str]] = {}  # box: those that take its value over a wire
        for n in fn["nodes"].values():
            for slot in self.slots(n):
                if found := link_of(self.slot(n, slot)):
                    links.setdefault(found[0], []).append(self._used_by(key, n))
        for name in dict.fromkeys([*self.known(key), *fn["outputs"]]):
            entry = next((i for i in fn["inputs"] if i["name"] == name), None)
            kinds = [f"input_{entry['type']}"] if entry else ["constant"] if name in locked else ["inside"] if name in self.known(key) else []
            boxes = [k for k, n in fn["nodes"].items() if n["kind"] == "input" and n["input"] == name or name in self._writes(n)]
            used = [self._used_by(key, n) for n in fn["nodes"].values() if any(name in locals_in(t) for t in self._reads(n) if not link_of(t))] + [u for b in boxes for u in links.get(b, [])]
            out.append({"name": name, "kinds": kinds + ["output"] * (name in fn["outputs"]), "default": entry["default"] if entry else "",
                        "written": [self.box_name(key, n) or n["kind"] for n in fn["nodes"].values() if name in self._writes(n)], "used": list(dict.fromkeys(used))})  # fmt: skip
        return out

    def _used_by(self, key: str, node: Mapping[str, Any]) -> str:
        return self.box_name(key, node) or str(node["kind"])

    def names_used(self) -> set[str]:
        """Global variables that any tab or a table works with."""
        nodes = [n for tab in self.tabs.values() for n in tab["nodes"].values()]
        texts = [str(v) for n in nodes for f in (*EXPRESSIONS, "into", "row", "test", "array") if (v := n.get(f))]
        texts += [str(v) for n in nodes for f in ("args", "outs") for v in n.get(f, {}).values()]
        texts += [str(p.get(f, "")) for n in nodes for p in n.get("ports", []) for f in ("value", "wait")]
        return {name for text in texts + [c for t in self.tables.values() for c in t["cells"].values()] + [v for c in self.components.values() for r in c["rows"] for v in r.values()] for name in names_in(text)}

    # -- examples, only on request ----------------------------------------------------------------------------------
    def add_opening(self, name: str) -> str:
        """The usual order of opening a program. The pictures are left empty for the owner."""
        key = self.add_function(name)
        first = self.add_box(key, "parallel", 0, 0, wait=3, cases=[{"id": "c1", "image": "", "press": False, "leave": True}])
        start = self.add_box(key, "open", 300, 0)
        way = self.add_box(key, "parallel", 600, 0, wait=180, cases=[
            {"id": "c1", "image": "", "press": True, "leave": False}, {"id": "c2", "image": "", "press": True, "leave": False}, {"id": "c3", "image": "", "press": False, "leave": True},
        ])  # fmt: skip
        self.wire(key, first, "error", start)
        self.wire(key, start, "ok", way)
        return key

    def add_watch(self, name: str, ref: str) -> str:
        """A function that presses something away whenever it shows up."""
        key = self.add_function(name, "watch")
        self.add_box(key, "parallel", cases=[{"id": "c1", "image": ref, "press": True, "leave": False}])
        return key

    def simple_watches(self) -> list[str]:
        """Watches that can take one more picture to press away."""
        return [k for k, f in self.functions.items() if f["kind"] == "watch" and f["nodes"].get(f["start"], {}).get("kind") == "parallel"]

    def mains_using(self, key: str) -> list[str]:
        """The names of all mains that call a function, directly or through others."""
        out = []
        for tab in self.tabs.values():
            todo, seen = [tab], set()
            while todo:
                for n in todo.pop()["nodes"].values():
                    fn = n["function"] if n["kind"] == "call" else ""
                    if fn in self.functions and fn not in seen:
                        seen.add(fn)
                        todo.append(self.functions[fn])
            if key in seen:
                out.append(tab["name"])
        return out

    def called(self, key: str) -> bool:
        """Main switches it on or calls it, directly or through other functions."""
        todo, seen = [MAIN], {MAIN}
        while todo:
            for n in self.drawing(todo.pop())["nodes"].values():
                fn = n["function"] if n["kind"] == "call" else ""
                if fn in self.functions and fn not in seen:
                    seen.add(fn)
                    todo.append(fn)
        return key in seen

    # -- pictures of what nothing was taught for ---------------------------------------------------------------------
    def add_unknown(self, image: np.ndarray, at: str, function: str, node: str, why: str, window: str, latest: bool = False) -> bool:
        """The same screen at the same box is kept once. ``latest``: of this reason only the newest."""
        gray, tab = to_gray(image), self.data["tab"] if function == MAIN else ""
        same = [u for u in self.unknown if (u["function"], u["node"]) == (function, node) and (not tab or u.get("tab", "main1") == tab)]
        for old in same:
            known = self.picture(old["picture"])
            if known is not None and known.shape == image.shape and not differ(to_gray(known), gray):
                return False
        if latest:
            code = why.partition("|")[0]
            for old in [u for u in same if u["why"].partition("|")[0] == code]:
                self.drop_unknown(old["picture"])
                self.clean(old["picture"])
        if len(self.unknown) >= UNKNOWN_MOST:
            return False
        box = self.drawing(function)["nodes"][node]
        stem = re.sub(r"[^\w-]+", "_", f"{self.function_name(function)}-{self.box_name(function, box) or box['kind']}")[:60]
        self.unknown.append({"picture": self.keep_picture(image, "unknown", stem), "at": at, "function": function, "node": node, "why": why, "window": window, **({"tab": tab} if tab else {})})
        return True

    def place_of(self, unknown: Mapping[str, Any]) -> str:
        """The tab or function of the box; empty when it is gone."""
        key = unknown.get("tab", "main1") if unknown["function"] == MAIN else unknown["function"]
        return str(key) if key in self.tabs or key in self.functions else ""

    def drop_unknown(self, picture: str) -> None:
        self.data["unknown"] = [u for u in self.unknown if u["picture"] != picture]

    def clean(self, picture: str) -> None:
        """Remove the file of a picture that is no longer kept."""
        if picture not in self._used():
            self._pictures.pop(picture, None)
            (self.folder / picture).unlink(missing_ok=True)

    # -- tables ---------------------------------------------------------------------------------------------------
    def _table_name(self, name: str, own: str = "") -> str:
        return self._name("_".join(re.findall(r"\w+", unicodedata.normalize("NFC", name))), self.tables, own)

    def add_table(self, name: str) -> str:
        key = self._new(self.tables, "t")
        self.tables[key] = {"name": self._table_name(name), "cols": int(self.data["defaults"]["table_cols"]), "rows": int(self.data["defaults"]["table_rows"]), "cells": {}}
        return key

    def rename_table(self, key: str, name: str) -> None:
        old, new = self.tables[key]["name"], self._table_name(name, key)
        self.tables[key]["name"] = new
        pattern = re.compile(r"(?<!\w)@" + re.escape(old) + r"(?=@[A-Za-z]{1,2}@?\d)", re.I)
        self._rewrite(lambda text: pattern.sub("@" + new, text))

    def _rewrite(self, change: Callable[[str], str], sign: str = "@") -> None:
        """Every text of the tables and of main in which a cell can be named, or with "$" a variable."""
        nodes = [n for tab in self.tabs.values() for n in tab["nodes"].values()]
        inner = [n[f] for n in nodes for f in ("args", "outs") if f in n] + [p for n in nodes for p in n.get("ports", []) if isinstance(p, dict)]
        for part in [t["cells"] for t in self.tables.values()] + [r for c in self.components.values() for r in c["rows"]] + nodes + inner:
            part.update({k: change(v) for k, v in part.items() if isinstance(v, str) and sign in v})

    def resize_table(self, key: str, cols: int, rows: int) -> None:
        """Only at the end, so that no reference changes its meaning. Cells with content are never cut off."""
        table = self.tables[key]
        for name in table["cells"]:
            if split(name)[0] >= cols or split(name)[1] > rows:
                raise DomainError("TABLE_NOT_EMPTY", name)
        table["cols"], table["rows"] = min(max(cols, 1), 60), min(max(rows, 1), 500)

    def set_cell(self, key: str, name: str, text: str) -> None:
        if text.strip():
            if found := definition(text):
                if found[0] in self.component_names():
                    raise DomainError("COMPONENT_NAME", found[0])
                if AREA.fullmatch(found[1]):
                    raise DomainError("ARRAY_GONE", found[0])
                other = self.defined().get(found[0])
                if other and other != self._place(key, name):
                    raise DomainError("VARIABLE_DEFINED", f"{found[0]} {other}")
                if found[0] in self.variables():
                    raise DomainError("VARIABLE_WRITTEN", found[0])
            self.tables[key]["cells"][name] = tidy(text.strip())[:500]
        else:
            self.tables[key]["cells"].pop(name, None)

    def set_cells(self, key: str, new: Mapping[str, str]) -> None:
        """Many cells at once, all or none. The table grows as far as needed."""
        table = self.tables[key]
        filled = [split(name) for name, text in new.items() if text.strip()]
        cols, rows = max([c + 1 for c, _l in filled], default=1), max([line for _c, line in filled], default=1)
        if cols > 60 or rows > 500:
            raise DomainError("TABLE_SIZE", f"{column(cols - 1)}{rows}")
        table["cols"], table["rows"] = max(table["cols"], cols), max(table["rows"], rows)
        for name in new:
            table["cells"].pop(name, None)  # first, so that a variable can move from one cell to another
        for name, text in new.items():
            self.set_cell(key, name, text)

    def target(self, text: str) -> str:
        """Where main may write: never a component as a whole, which is no variable."""
        out = target_of(text)
        if out in self.component_names():
            raise DomainError("COMPONENT_WHOLE", out)
        return out

    def _place(self, key: str, name: str) -> str:
        return f"@{self.tables[key]['name']}@{name}"

    def defined(self) -> dict[str, str]:
        """Variables that are set in a cell, and that cell."""
        return {d[0]: self._place(key, name) for key, t in self.tables.items() for name, text in t["cells"].items() if (d := definition(text))}

    def write_cell(self, target: str, value: Value) -> None:
        """An assignment to ``@B2``: the value itself is written, not a formula."""
        key, name = self._cell_of(target)
        self._not_locked(key, name)
        self.set_cell(key, name, plain(value))

    def _cell_of(self, target: str) -> tuple[str, str]:
        """``@store@B2``: the key of the table, and the cell."""
        m = CELL.fullmatch(target.strip())
        assert m is not None
        table, name = self.book().place(m[1] or "", m[2], int(m[3]))
        return next(k for k, t in self.tables.items() if t["name"].lower() == table), name

    def _not_locked(self, key: str, cell: str) -> None:
        """A run never writes over the cell that sets a constant."""
        if (found := definition(self.tables[key]["cells"].get(cell, ""))) and constant(found[1]) is not None:
            raise DomainError("CONSTANT_LOCKED", f"{found[0]} {self._place(key, cell)}")

    # -- checks -----------------------------------------------------------------------------------------------------
    def reached(self, key: str) -> list[str]:
        """The boxes that wires lead to from the start."""
        d = self.drawing(key)
        todo, seen = [d["start"]], []
        while todo:
            n = todo.pop()
            if n in d["nodes"] and n not in seen:
                seen.append(n)
                todo += [target(to)[0] for to in d["nodes"][n]["to"].values()]
        return seen

    def problems(self, start: str = MAIN, stored: Mapping[str, Any] | None = None, only: str = "", windows: Mapping[str, bool] | None = None) -> list[tuple[str, str]]:
        """What would make a run fail: (code, where). ``only``: one box of main instead of all."""
        return list(self.faults(start, stored, only, windows))

    def faults(self, start: str = MAIN, stored: Mapping[str, Any] | None = None, only: str = "",
               windows: Mapping[str, bool] | None = None) -> dict[tuple[str, str], tuple[str, str]]:  # fmt: skip
        """The same, each with the function and the box it is about. ``windows``: those there are, and whether they were chosen."""
        out: list[tuple[tuple[str, str], tuple[str, str]]] = []
        todo, seen = [start], set()
        while todo:
            key = todo.pop()
            if key in seen:
                continue
            seen.add(key)
            d = self.drawing(key)
            nodes = [only] if only and key == start else self.reached(key)
            if not nodes:
                out.append((("GRAPH_EMPTY", self.function_name(key)), (key, "")))
            for n, box in d["nodes"].items():  # nothing leads to these, so they are looked at here
                if box["kind"] == "output" and not (only and key == MAIN):
                    where = f"{self.function_name(key)} → {self.box_name(key, box)}"
                    out += [((code, f"{where}{': ' + more if more else ''}"), (key, n)) for code, more in self._box_problems(key, box, stored or {})]
            if key != MAIN and d["kind"] == "watch" and (d["nodes"].get(d["start"]) or {}).get("kind") not in ("see", "parallel"):
                out.append((("WATCH_START", self.function_name(key)), (key, d["start"])))
            for n in nodes:
                node = d["nodes"][n]
                where = f"{self.function_name(key)} → {self.box_name(key, node) or node['kind']}"
                out += [((code, f"{where}{': ' + more if more else ''}"), (key, n)) for code, more in self._box_problems(key, node, stored or {})]
                used = {self.window_of(r): self.title(r) for r in self.pictures_of(key, node)} | ({node["window"]: ""} if node["kind"] == "open" else {})
                for window, ref in used.items() if windows is not None else ():
                    if window and not (windows or {}).get(window) and (window not in (windows or {}) or node["kind"] != "open"):
                        out.append((("WINDOW_GONE" if window not in (windows or {}) else "WINDOW_NOT_SELECTED", f"{where}{': ' + ref if ref else ''}"), (key, n)))
                if node.get("function") in self.functions:
                    todo.append(node["function"])
        out += [(("FUNCTION_CYCLE", self.function_name(k)), (k, "")) for k in seen if k != MAIN and self._calls_itself(k)]
        first: dict[tuple[str, str], tuple[str, str]] = {}
        for what, at in out:
            first.setdefault(what, at)
        return first

    def _calls_itself(self, key: str) -> bool:
        todo, seen = [key], set()
        while todo:
            for n in self.functions[todo.pop()]["nodes"].values():
                called = n["function"] if n["kind"] == "call" else ""
                if called == key:
                    return True
                if called in self.functions and called not in seen:
                    seen.add(called)
                    todo.append(called)
        return False

    def _box_problems(self, key: str, node: Mapping[str, Any], stored: Mapping[str, Any]) -> Iterator[tuple[str, str]]:
        kind, inside = node["kind"], key != MAIN
        nodes = self.drawing(key)["nodes"]

        def wire(text: str, wanted: str) -> Iterator[tuple[str, str]]:
            found = link_of(text)
            source = nodes.get(found[0]) if found else None
            if found is None or source is None or found[1] not in self.gives(source):
                yield "LINK_GONE", ""
            elif self.give_type(key, *found) not in (wanted, "any") and wanted != "any":
                yield "LINK_TYPE", self.shown(key, text)
            elif source["kind"] == "input":
                if not inside:
                    yield from picture(source["image"], "") if source["type"] == "image" else expression(source["value"])
            elif found[0] not in self.reached(key) and not (inside and kind == "output"):  # such an output just stays empty
                yield "LINK_IDLE", self.shown(key, text)

        def picture(ref: str, box: str) -> Iterator[tuple[str, str]]:
            if link_of(ref):
                yield from wire(ref, "image")
            elif not self._is_ref(ref):
                yield "FLOW_ITEM_MISSING", ""
            elif box in ("click", "drag", "scan"):
                mark = self.mark_for(ref, box)
                if not mark or (self.marks[mark]["kind"] == "drag") is not (box == "drag") or box == "scan" and self.marks[mark]["kind"] != "area":
                    yield f"MARK_{box.upper()}", self.title(ref)
            elif box == "see" and not self.signs(ref):
                yield "MARK_SEE", self.title(ref)

        def expression(text: str, test: bool = False) -> Iterator[tuple[str, str]]:
            if link_of(text):
                yield from wire(text, "value")
                return
            if not text.strip():
                yield "FLOW_VALUE_MISSING", ""
                return
            try:
                (check_condition if test else check)(text, inside)
                for m in CELL.finditer(text):
                    if inside:
                        raise DomainError("LOCAL_ONLY", m[0])
                    self.book().place(m[1] or "", m[2], int(m[3]))
            except DomainError as exc:
                yield exc.code, text.strip()
                return
            pictures = {i["name"] for i in self.functions[key]["inputs"] if i["type"] == "image"} if inside else set()
            values = [n for n in self.known(key) if n not in pictures] if inside else []
            whole, single = uses_in(text)
            unknown = locals_in(text) - set(values) if inside else single - self.component_names() - self.variables(own=True).keys() - stored.keys() - self.defined().keys()
            if unknown and (inside or names_in(text)):
                yield "LOCAL_UNKNOWN" if inside else "FORMULA_KEY", ", ".join(sorted(unknown))
            for name in sorted(whole) if not inside else ():
                own = self.component(name)
                if own is None:
                    yield "COMPONENT_NONE", name
                    continue
                for spot in (s for s in spots(text) if s.component == name):
                    if spot.field and spot.field not in own["fields"]:
                        yield "COMPONENT_NO_FIELD", f"{name} .{spot.field}"
                    if spot.entry is not None and not own["grow"] and self._entry(own, spot.entry) is None:
                        yield "COMPONENT_ID", f"{name}[{spot.entry}]"
            book = self.book(stored)
            for name in sorted(single & (self.defined().keys() | self.component_names())) if not inside else ():
                try:
                    book.variable(name)
                except DomainError as exc:
                    if exc.code != "FORMULA_EMPTY":  # the run itself may still fill the cell
                        yield exc.code, f"{name} {self.defined().get(name, '')}".rstrip()

        def written(text: str) -> Iterator[tuple[str, str]]:
            try:
                if not inside and (target_of(text).startswith("@") or item_of(text)):
                    yield from expression(text)
                    if text.strip().startswith("@"):
                        self._not_locked(*self._cell_of(text))
                    elif (own := self.component(item_of(text))) and text.rpartition(".")[2].strip().lower() == own["fields"][0]:
                        yield "COMPONENT_KEY", text
                elif not inside and target_of(text) in self.component_names():
                    yield "COMPONENT_WHOLE", text
                elif not inside and (cell := self.defined().get(target_of(text))):
                    yield "VARIABLE_DEFINED", f"{target_of(text)} {cell}"
            except DomainError as exc:
                yield exc.code, text

        yield from self._lock_problems(key, node)
        if kind == "see" and not node["images"] or kind == "parallel" and not node["cases"]:
            yield "FLOW_ITEM_MISSING", ""
        for ref in node.get("images", []):
            yield from picture(ref, "see")
        for case in node.get("cases", []):
            yield from picture(case["image"], "click" if case["press"] else "see")
        if "image" in node:
            yield from picture(node["image"], kind)
        if node.get("expect"):
            yield from picture(node["expect"], "see")
        if kind in ("gather", "spread"):
            filled = [p["value"] for p in node["ports"] if p["value"]] if kind == "gather" else [node["value"]] if node["value"] else []
            for text in filled:
                yield from wire(text, "any") if link_of(text) else expression(text)
            own = next(k for k, n in nodes.items() if n is node)
            used = [t for n in nodes.values() for t in n["to"].values() if target(t)[0] == own and target(t)[1]] if kind == "gather" else [p for p in node["ports"] if p["id"] in node["to"]]
            for where, f in self.waits(node):
                yield from expression(timed(where[f]))
            if not used and not (kind == "gather" and (filled or self.waits(node))):
                yield "PORTS_OPEN", ""
            return
        if kind == "output" and not (link_of(node["value"]) or inside and node["value"]):
            yield "OUTPUT_OPEN", ""
            return
        for f in self.expressions(node):
            yield from expression(timed(node[f]) if f == "seconds" else node[f])
        for where, f in self.waits(node):
            yield from expression(timed(where[f]))
        if node.get("test") and not node.get("endless"):
            yield from expression(node["test"], test=True)
        if kind == "loop":
            if not node["to"].get("each"):
                yield "LOOP_BODY", ""
            if node["mode"] == "while" and not (node["test"] or node["endless"]):
                yield "LOOP_OPEN", ""
            if node["mode"] == "rows":
                try:
                    if inside:
                        raise DomainError("LOCAL_ONLY", node["array"])
                    if self.component(node["array"]) is None:
                        raise DomainError("COMPONENT_NONE")
                except DomainError as exc:
                    yield exc.code, node["array"]
        if "into" in node and not (kind == "output" and inside) and not (kind == "loop" and (node["mode"] == "while" or node["mode"] == "count" and not node["into"])):
            own = next(k for k, n in nodes.items() if n is node)
            if not node["into"]:
                passed_on = any(target(t)[1] for t in node["to"].values())  # a gathering box takes the value along
                if not passed_on and not any((found := link_of(self.slot(n, s))) and found[0] == own for n in nodes.values() for s in self.slots(n)):
                    yield "FLOW_VALUE_MISSING", ""
            else:
                yield from written(node["into"])
        if kind not in ("call", "unwatch") or kind == "unwatch" and not node["function"]:
            return
        fn = self.functions.get(node["function"])
        if fn is None:
            yield "FUNCTION_MISSING", ""
            return
        if kind == "call":
            for i in fn["inputs"]:
                given = node["args"].get(i["name"], "")
                if i["type"] == "image":
                    if given or not self._is_ref(i["default"]):
                        yield from ((code, i["name"]) for code, _more in picture(given, "")) if given else iter([("INPUT_MISSING", i["name"])])
                elif given:
                    yield from expression(given)
                elif not i["default"]:
                    yield "INPUT_MISSING", i["name"]
            for text in node["outs"].values():
                if text:
                    yield from written(text)
            if node.get("row") and not inside:
                if own_c := self.component(entry_of(node["row"])):
                    yield from written(f"{node['row']}.{own_c['fields'][1]}")
                else:
                    yield "COMPONENT_NONE", node["row"]
                for text in self.row_feeds(node).values():
                    yield from written(text)
                try:
                    if not self.row_places(node).keys() - self.row_feeds(node).keys():
                        yield "ROW_NOTHING", node["row"]
                except DomainError:
                    pass  # said above


