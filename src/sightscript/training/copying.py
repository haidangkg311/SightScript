# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Boxes that are copied from one drawing and put into the same or another one."""

from __future__ import annotations

import copy
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ..domain.errors import DomainError
from .program import ENDS, MAIN, Program, link, link_of, target

STEP = 30  # so far beside something that is there already


@dataclass
class Copied:
    place: str  # the drawing it comes from: a function, or a tab of the page Run
    in_main: bool
    nodes: dict[str, dict[str, Any]]
    start: str
    inputs: dict[str, dict[str, Any]] = field(default_factory=dict)  # what the function says about its inputs that were copied
    around: dict[str, dict[str, Any]] = field(default_factory=dict)  # boxes that were not copied, but give a value to one that was
    usual: dict[tuple[str, str], str] = field(default_factory=dict)  # (box, slot): what is written there without such a box


def _place(program: Program, key: str) -> str:
    return str(program.data["tab"]) if key == MAIN else key


def _same(a: Mapping[str, Any] | None, b: Mapping[str, Any]) -> bool:
    """Whether it is still the box it was; keys are used again after a deletion."""
    beside = ("x", "y", "to", "name")
    return a is not None and {k: v for k, v in a.items() if k not in beside} == {k: v for k, v in b.items() if k not in beside}


def copy_boxes(program: Program, key: str, chosen: Iterable[str]) -> Copied:
    drawing, wanted = program.drawing(key), set(chosen)
    nodes = {k: copy.deepcopy(n) for k, n in drawing["nodes"].items() if k in wanted}
    out = Copied(_place(program, key), key == MAIN, nodes, drawing["start"])
    if key != MAIN:
        names = {n["input"] for n in nodes.values() if n["kind"] == "input"}
        out.inputs = {i["name"]: copy.deepcopy(i) for i in drawing["inputs"] if i["name"] in names}
    for k, node in nodes.items():
        for slot in program.slots(node):
            found = link_of(program.slot(node, slot))
            if found and found[0] not in nodes and found[0] in drawing["nodes"]:
                out.around[found[0]] = copy.deepcopy(drawing["nodes"][found[0]])
                out.usual[k, slot] = program.unplugged(key, k, slot)
    return out


def _check(program: Program, copied: Copied, key: str) -> None:
    if copied.in_main != (key == MAIN):
        raise DomainError("PASTE_WHERE")
    functions = [n["function"] for n in copied.nodes.values() if n.get("function")]
    pictures = [r for n in copied.nodes.values() for r in program.refs(n)] + [i["default"] for i in copied.inputs.values() if i["type"] == "image" and i["default"]]
    if any(f not in program.functions for f in functions) or any(r not in program.marks and r not in program.screens for r in pictures):
        raise DomainError("PASTE_GONE")


def paste_boxes(program: Program, copied: Copied, key: str, x: float, y: float) -> list[str]:
    """Put them there with their upper left corner at this place. The wires between them come along.

    A value from a box that was not copied is taken from there again in the same drawing; elsewhere the usual value is
    written instead. Names inside a function mean the same thing wherever they stand, so an input that the function has
    already is joined, and one that it does not have is made.
    """
    _check(program, copied, key)
    nodes, names, made = program.drawing(key)["nodes"], dict[str, str](), list[str]()
    dx, dy = x - min(n["x"] for n in copied.nodes.values()), y - min(n["y"] for n in copied.nodes.values())
    while any(abs(n["x"] + dx - other["x"]) < STEP / 2 and abs(n["y"] + dy - other["y"]) < STEP / 2 for n in copied.nodes.values() for other in nodes.values()):
        dx, dy = dx + STEP, dy + STEP
    for old, node in sorted(copied.nodes.items(), key=lambda e: e[1]["kind"] != "input"):  # the inputs first: the others may work with their names
        at = round(node["x"] + dx), round(node["y"] + dy)
        if not copied.in_main and node["kind"] == "input":
            entry = copied.inputs[node["input"]]
            there = next((i for i in program.functions[key]["inputs"] if i["name"] == entry["name"]), None)
            if there is None:
                program.set_input(key, "", entry["name"], entry["type"], entry["default"], at=at)
            elif "image" in (there["type"], entry["type"]) and there["type"] != entry["type"]:
                raise DomainError("LOCAL_USED", entry["name"])
            names[old] = program.input_box(key, entry["name"])
            made += [names[old]] if there is None else []
            continue
        if not copied.in_main and node["kind"] == "output" and node["output"] not in program.functions[key]["outputs"]:
            program.functions[key]["outputs"].append(node["output"])
        names[old] = program._new(nodes, ENDS.get(node["kind"], "n"))
        nodes[names[old]] = {**copy.deepcopy(node), "x": at[0], "y": at[1]}
        made.append(names[old])
    if not made:  # nothing but inputs that are there already
        raise DomainError("LOCAL_USED", ", ".join(copied.inputs))
    for old, new in names.items():
        if new in made and copied.nodes[old]["kind"] != "input":
            _join(program, copied, key, old, names)
    drawing = program.drawing(key)
    if not drawing["start"]:
        first = [names[k] for k in (copied.start, *copied.nodes) if k in names and copied.nodes[k]["kind"] not in ENDS]
        drawing["start"] = first[0] if first else ""
    program.prune()
    return made


def _join(program: Program, copied: Copied, key: str, old: str, names: Mapping[str, str]) -> None:
    nodes = program.drawing(key)["nodes"]
    box = nodes[names[old]]
    ends = {port: target(to) for port, to in box["to"].items()}
    box["to"] = {port: names[end] + (f".{dot}" if dot else "") for port, (end, dot) in ends.items() if end in names}
    if "aims" in box:
        box["aims"] = [names[a] for a in box["aims"] if a in names]
    if box["kind"] == "call" and box["function"]:  # it may have other inputs and outputs by now
        fn = program.functions[box["function"]]
        box["args"] = {k: v for k, v in box["args"].items() if k in {i["name"] for i in fn["inputs"]}}
        box["outs"] = {k: v for k, v in box["outs"].items() if k in fn["outputs"]}
    for slot in program.slots(box):
        found = link_of(program.slot(box, slot))
        if found and found[0] in names:
            program.set_slot(box, slot, link(names[found[0]], found[1]))
        elif found and not (copied.place == _place(program, key) and _same(nodes.get(found[0]), copied.around.get(found[0], {}))):
            program.set_slot(box, slot, copied.usual.get((old, slot), ""))
