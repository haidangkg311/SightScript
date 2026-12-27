# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Carries out the program of the owner in the windows that were chosen (``program.py`` stores it).

``main`` is worked through box by box; a call puts a function with names of its own on top. Every tick takes new pictures of
the windows that the box on top and the watches need; a mark is looked for in the window it belongs to.
Functions that were switched on as a watch look at it first: when one recognizes something it steps in, the others wait,
and afterwards the unfinished box goes on with a new picture. Many pictures are looked for at once, but there is one mouse.

Values travel over their own wires: a box keeps what it has read or worked out, and whoever is joined to it takes it from
there. In main an output box writes as soon as its value arrives. A gathering or spreading box works through its ports one
after the other, by name.

A picture that is not seen can be marked as no error by a skipping box. Otherwise, a box that fails and has no wire for that makes its function fail, and so on up to ``main``: the round has failed and the
picture is kept. Nothing is tried again except as often as the owner wrote.

Fixed on purpose: input only through ``backends/windows/click.py``, no text is ever typed, and marks that spend something
need the owner's yes every time.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, MutableMapping
from dataclasses import dataclass, field
from time import monotonic
from typing import Any

from ..backends.frames import ABSENT, RECOVERABLE, CaptureError
from ..domain.errors import DomainError
from ..vision.ocr import OcrEngine
from . import formula
from .look import Look, Match, Views, number_of
from .program import MAIN, Program, in_order, link_of, target
from .sight import Sight, reason

STABLE = 2  # equal readings in a row before anything is believed
WINDOW_WAIT_S = 300.0  # without any picture
REPEAT_S = 3.0  # a picture that is still there after it was dealt with is not taken for a new one before this time
CALM_S = 60.0  # after this a watch may step in as often as the owner wrote again
DEPTH, SWIFT = 20, 60  # calls within calls; boxes without a picture in one tick
UNSEEN = ("PICTURE_NOT_SEEN", "FLOW_ITEM_GONE", "NOTHING_SEEN")  # what a skipping box may take for "not today"
ENDS_RUN = ("CLICK_BLOCKED", "CLICK_NOT_DELIVERED")  # Windows refuses the mouse; another try would change nothing


@dataclass
class State:
    """The box that is being worked on."""

    since: float
    hits: dict[str, int] = field(default_factory=dict)
    done: int = 0  # presses
    last: float = 0.0  # the last press
    failed: int = 0
    allowed: str = ""  # the mark the owner said yes to
    text: str = ""  # the last reading
    before: Look | None = None  # the picture before the first press
    other: int = 0  # so many pictures in a row were different from it
    came: float | None = None  # when it began to wait out its delay
    ready: bool = False  # the delay is over
    port: str | None = ""  # of a gathering box: where the wire came in; None when one of its ways is done
    source: str = ""  # the box before
    best: dict[str, Match] = field(default_factory=dict)  # how close every mark has come since the last press


@dataclass
class Loop:
    """A loop that has begun."""

    first: float = 0.0
    last: float = 0.0
    step: float = 1.0
    rows: list[formula.Value] = field(default_factory=list)  # still to come
    of: int = 0  # so many laps are planned; 0: not known
    done: int = 0  # laps that have begun
    failed: bool = False  # the last one
    bad: int = 0  # so many in a row
    told: float = -1e9
    queue: dict[str, list[str]] = field(default_factory=dict)  # what boxes with ports were waiting for before this lap


@dataclass
class Call:
    function: str
    at: str
    state: State
    names: dict[str, formula.Value] = field(default_factory=dict)
    images: dict[str, str] = field(default_factory=dict)
    values: dict[str, formula.Value] = field(default_factory=dict)  # "box.dot": what boxes have given; pictures by their key
    frames: list[str] = field(default_factory=list)  # boxes to come back to when a way ends
    queue: dict[str, list[str]] = field(default_factory=dict)  # ports still to be dealt with, or already there
    due: dict[str, float] = field(default_factory=dict)  # "box/port": when it may be passed on
    loops: dict[str, Loop] = field(default_factory=dict)
    handled: dict[str, tuple[int, float]] = field(default_factory=dict)  # case: (times in a row, when)
    watch: Watch | None = None
    began: float = 0.0


@dataclass
class Watch:
    """A function that was switched on."""

    function: str
    box: Mapping[str, Any]  # the call in the caller, with what becomes of the outputs
    at: str
    names: dict[str, formula.Value]
    images: dict[str, str]
    caller: Call
    hits: dict[str, int] = field(default_factory=dict)
    fired: int = 0
    last: float = -1e9  # when it had finished
    gone: bool = True


@dataclass
class End:
    code: str
    where: str = ""
    text: str = ""
    actions: int = 0
    at: tuple[str, str] | None = None  # function and box
    sights: list[Sight] = field(default_factory=list)  # what it looked for when it failed


class _Failed(Exception):
    """The box did not work; ``code`` says why."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code, self.detail = code, detail


class ProgramRun:
    """Call ``step`` regularly until it returns the end. While ``asking`` it waits for ``answer``."""

    def __init__(self, source: Any, program: Program, audit: Callable[..., None], ocr: OcrEngine | None, *, stamp: Callable[[], str] = str, behind: bool = False,
                 memory: MutableMapping[str, formula.Value] | None = None, only: str = "", now: Callable[[], float] = monotonic) -> None:  # fmt: skip
        self.source, self.program, self.audit, self.ocr, self.stamp, self.behind, self.now = source, program, audit, ocr, stamp, behind, now
        self.views, self.frames, self.missed = Views(program), dict[str, tuple[Any, Any]](), dict[str, CaptureError]()  # of this tick, by window
        self.memory: MutableMapping[str, formula.Value] = {} if memory is None else memory  # the $variables; they outlive the run
        self.only = only  # one box of main instead of all
        self.endless = program.main["mode"] == "endless" and not only
        self.started = now()
        self.until = self.started + 60.0 * program.main["minutes"]
        self.lap, self.errors, self.actions = 1, 0, 0
        self.watches: dict[str, Watch] = {}
        self.stack: list[Call] = []
        self.rest_until = 0.0
        self.asking: tuple[str, str] | None = None  # (kind, text)
        self._answer: bool | None = None
        self.window, self.phase = "", "look"  # the window that was worked with last
        self._no_picture = 0.0
        self.moved = self.started  # when the screen may have changed last; delays count from here
        self._acted = False  # something was pressed in this tick, so its picture is old
        self._question = 0.0
        self.news: list[tuple[str, dict[str, Any]]] = []
        self.seen: dict[str, dict[str, formula.Value]] = {}  # function: its names with their last values, for the display
        self.held: list[Sight] = []  # what was looked for when a box failed last
        self.fault: tuple[str, str] | None = None  # the last box that no wire caught
        self.wires: list[tuple[str, str, str]] = []  # (function, box, output), the newest last
        self._begin_lap()
        audit("FLOW_STARTED", "WARNING", mode="only" if only else program.main["mode"], functions=len(program.functions))

    # -- for the display --------------------------------------------------------------------------------------
    @property
    def top(self) -> Call | None:
        return self.stack[-1] if self.stack else None

    def _box(self, call: Call) -> dict[str, Any]:
        return self.program.drawing(call.function)["nodes"][call.at]  # type: ignore[no-any-return]

    def _word(self, call: Call) -> str:
        box = self._box(call)
        return self.program.box_name(call.function, box) or str(box["kind"])

    def where(self) -> str:
        """What is being worked on, in the words of the owner."""
        call = self.top
        if call is None:
            return self.program.function_name(MAIN)
        return " → ".join([self.program.function_name(c.function) for c in self.stack[-2:]]) + f" · {self._word(call)}"

    # -- one tick ---------------------------------------------------------------------------------------------
    def step(self) -> End | None:
        if self.asking:
            return None
        if not self.endless:
            if self.now() >= self.until:
                return self._end("FLOW_TIME")
            if self.actions >= self.program.main["actions"]:
                return self._end("FLOW_ACTIONS")
        self.views, self.frames, self.missed, self._acted = Views(self.program), {}, {}, False
        try:
            self._look_into(self._windows(self.top) if self.top else [])
            self._look_beside()
        except CaptureError as exc:
            return self._blind(exc)
        if self._no_picture:  # the time without a picture does not count for any box
            self._shift(self.now() - self._no_picture)
            self._no_picture = 0.0
        if self._answer is None:  # an answer belongs to the box that asked
            self._watch()
        if self.top is None:
            self.phase = "rest"
            if self.now() < self.rest_until:
                return None
            if self._watching_only():
                self.phase = "watch"
                return None
            self.lap += 1
            self._begin_lap()
        for _n in range(SWIFT):
            try:
                going = self._advance()
            except CaptureError as exc:
                return self._blind(exc)
            if isinstance(going, End):
                return going
            if not going or self.top is None:
                return None
        return None

    # -- the windows --------------------------------------------------------------------------------------------
    @property
    def look(self) -> Look | None:
        """The picture that is kept when something goes wrong: of the window that was worked with last."""
        return self.views.looks.get(self.window)

    def _blind(self, exc: CaptureError) -> End | None:
        """No picture of a window that is needed now. The owner may put that right."""
        self.phase = {"WINDOW_MINIMIZED": "minimized", "BEHIND_BLACK": "dark"}.get(exc.code, "front")
        self._no_picture = self._no_picture or self.now()
        if exc.code not in (*RECOVERABLE, "BEHIND_BLACK", "WINDOW_TOO_SMALL") or self.now() - self._no_picture >= WINDOW_WAIT_S:
            return self._end(exc.code)
        return None

    def _order(self) -> list[str]:
        """Any window will do: first the one that was worked with last, then the others from the last to the first."""
        keys = self.source.keys()[::-1]
        return sorted(keys, key=lambda k: k != self.window)

    def _windows(self, call: Call) -> list[str]:
        """Where the pictures of a box are looked for."""
        box = self._box(call)
        if box["kind"] not in ("see", "click", "drag", "scan", "parallel"):
            return []
        refs = [*box.get("images", []), *(c["image"] for c in box.get("cases", [])), box.get("image", ""), box.get("expect", "")]
        return self._homes([found for r in refs if r and (found := self._ref(call, r))])

    def _homes(self, refs: list[str]) -> list[str]:
        out: list[str] = []
        for ref in refs:
            own = self.program.window_of(ref)
            out += [own] if own else self._order()
        return list(dict.fromkeys(out))

    def _view(self, key: str) -> bool:
        """Take the picture of a window, once in a tick. False when there is none; ``missed`` says why."""
        if key in self.frames or key in self.missed:
            return key in self.frames
        part = self.source.part(key)
        try:
            if part is None or self.source.hidden(key):
                raise CaptureError(ABSENT[0])
            self._set_view(key, part, part.capture(self.behind))
        except CaptureError as exc:
            self.missed[key] = exc
            return False
        return True

    def _set_view(self, key: str, part: Any, frame: Any) -> None:
        self.frames[key], self.views.looks[key] = (part, frame), Look(self.program, frame.image, self.ocr, key)

    def _look_into(self, keys: list[str]) -> None:
        """The windows a box needs. One of several is enough; when there is none, and not because it is closed, the run has to wait."""
        there = [k for k in keys if self._view(k)]
        if there:
            self.window = self.window if self.window in there else there[0]
            return
        for k in keys:
            if self.missed[k].code not in ABSENT:
                raise self.missed[k]

    def _look_beside(self) -> None:
        """The windows of the watches; and when nothing was needed, any window, so that an error has a picture to keep."""
        for watch in self.watches.values():
            for k in self._homes([ref for _port, ref in self._watched(watch) if ref]):
                self._view(k)
        if self.frames:
            self.window = self.window if self.window in self.frames else next(iter(self.frames))
        elif not any(self._view(k) for k in self._order()):
            for exc in self.missed.values():
                if exc.code not in ABSENT:
                    raise exc
        else:
            self.window = next(iter(self.frames))

    def _shift(self, seconds: float, calls: list[Call] | None = None) -> None:
        self.moved += seconds
        for call in self.stack if calls is None else calls:
            call.state.since += seconds
            call.state.last += seconds
            if call.state.came is not None:
                call.state.came += seconds
            call.due = {k: when + seconds for k, when in call.due.items()}

    def _begin_lap(self) -> None:
        start = self.only or self.program.main["start"]
        self.stack = [Call(MAIN, start, State(self.now()), began=self.now())]
        if self.endless:
            self.news.append(("lap", {"lap": self.lap}))

    def _watching_only(self) -> bool:
        """A single watch was tried out: it goes on until the time is over."""
        return bool(self.only) and bool(self.watches)

    # -- names and pictures ---------------------------------------------------------------------------------------
    def _book(self, call: Call) -> formula.Book:
        return self.program.book(self.memory) if call.function == MAIN else formula.Scope(call.names)

    def _ref(self, call: Call, ref: str) -> str:
        """The picture that is meant, also when it comes over a wire."""
        return ref if link_of(ref) is None else str(self._value(call, ref) or "")

    def _value(self, call: Call, text: str) -> formula.Value | None:
        """What a field holds: over its wire, or worked out. None when there is nothing yet."""
        found = link_of(text)
        if found is None:
            return self._book(call).value(text)
        box = self.program.drawing(call.function)["nodes"][found[0]]
        if box["kind"] != "input":
            return call.values.get(f"{found[0]}.{found[1]}")
        if call.function == MAIN:
            return box["image"] if box["type"] == "image" else self._book(call).value(box["value"])  # type: ignore[no-any-return]
        return call.images[box["input"]] if box["input"] in call.images else call.names.get(box["input"])

    def _need(self, call: Call, text: str) -> formula.Value:
        """Nothing is never taken for 0."""
        value = self._value(call, text)
        if value is None:
            raise _Failed("LINK_EMPTY" if link_of(text) else "FORMULA_EMPTY", self.program.shown(call.function, text)[:60])
        return value

    def _give(self, call: Call, node: str, port: str, value: formula.Value) -> None:
        """A box has something now. In main it is written wherever an output box is joined to it."""
        call.values[f"{node}.{port}"] = value
        if call.function == MAIN:
            for box in self.program.drawing(MAIN)["nodes"].values():
                if box["kind"] == "output" and box["into"] and link_of(box["value"]) == (node, port):
                    self._write(call, box["into"], value)

    def _write(self, call: Call, target: str, value: formula.Value) -> None:
        """Only main writes what everybody can see."""
        if call.function != MAIN:
            call.names[target] = value
            self.seen.setdefault(call.function, {})[target] = value
        elif target.startswith("@"):
            self.program.write_cell(target, value)
            self.program.save()
        elif formula.item_of(target):
            self.program.write_item(target, value, self.program.book(self.memory))
            self.program.save()
        else:
            self.memory[target.lower()] = value
        self.news.append(("var" if call.function == MAIN else "local", {"name": target, "value": formula.plain(value)}))

    def _seen(self, hits: dict[str, int], ref: str, best: dict[str, Match] | None = None) -> bool:
        """Recognized on enough pictures in a row. ``best`` keeps how close it came."""
        if best is not None and ref:
            for mark in self.program.signs(ref):
                now = self.views.find(mark)
                if now and (mark not in best or now.score - now.needed > best[mark].score - best[mark].needed):
                    best[mark] = now
        found = self.views.seen(ref) if ref else None
        hits[ref] = hits.get(ref, 0) + 1 if found and found.ok else 0
        return hits[ref] >= STABLE

    def _here(self, state: State, mark: str) -> bool:
        """The screen of an area or a drag is there; of one without any sign that can not be known."""
        return not self.program.signs(mark) or self._seen(state.hits, mark, state.best)

    # -- for the display: why something is not recognized ------------------------------------------------------------------
    def sights(self) -> list[Sight]:
        """What the box on top looks for, the closest first."""
        call = self.top
        if call is None:
            return []
        box, state = self._box(call), call.state
        if box["kind"] not in ("see", "click", "drag", "scan", "parallel"):
            return []
        refs = [*box.get("images", []), *(c["image"] for c in box.get("cases", [])), box.get("image", "")]
        if box.get("expect") and state.done >= box["times"]:
            refs = [box["expect"]]
        out: dict[str, Sight] = {}
        for ref in (self._ref(call, r) for r in refs if r):
            mark = self.program.mark_for(ref, box["kind"]) if box["kind"] in ("click", "drag", "scan") and refs != [box.get("expect")] else ref
            signs = self.program.signs(mark) if mark else []
            sight = min((self._sight(s, state, mark) for s in signs), key=lambda s: s.closeness, default=None)  # the weakest one decides
            if box["kind"] == "scan" and mark and (sight is None or sight.why == "ok"):
                sight = self._reading(mark)
            if sight is not None:
                out.setdefault(sight.mark, sight)
        found = sorted(out.values(), key=lambda s: -s.closeness)
        if box["kind"] in ("click", "drag") and state.done >= box["times"] and not box["expect"]:  # pressed: now it is good when it is gone
            for sight in found:
                sight.why = "still" if sight.now and sight.now.ok else "gone" if sight.now else sight.why
            return found
        for sight in found[:1]:  # slow, so only for the one that is shown first
            look = self.views.at(sight.mark)
            if look and sight.now and not sight.now.ok:
                sight.other = look.other(sight.mark)
                if sight.why in ("near", "far"):
                    sight.why = reason(sight.now, sight.other, False)
        return found

    def _absent(self, mark: str) -> str:
        """Why there is no picture of its window."""
        own = self.program.window_of(mark)
        exc = self.missed.get(own) if own else next(iter(self.missed.values()), None)
        if exc is not None and exc.code not in ABSENT:
            return {"WINDOW_MINIMIZED": "minimized", "BEHIND_BLACK": "dark"}.get(exc.code, "front")
        return "hidden" if own and self.source.hidden(own) else "closed"

    def _sight(self, mark: str, state: State, ref: str) -> Sight:
        look, best = self.views.at(mark), state.best.get(mark)
        if look is None:
            return Sight(mark, self._absent(mark), best=best)
        now, box = look.find(mark), look.box(mark)
        place = now.box if now and now.score > 0 else box
        steady = state.hits.get(ref, 0) >= STABLE
        why = "delay" if self.phase == "delay" else reason(now, None, steady)
        sizes = [v["size"] for v in self.program.marks[mark]["looks"]]
        return Sight(mark, why, now, best, seen=look.cut(place) if place else None, image=look.image, less=self.program.needed(mark) - now.needed if now else 0.0,
                     scaled=[look.width, look.height] not in sizes)  # fmt: skip

    def _reading(self, mark: str) -> Sight | None:
        look = self.views.at(mark)
        if look is None:
            return Sight(mark, self._absent(mark))
        box, text = look.box(mark), look.read(mark)
        return Sight(mark, "read" if text else "unread", seen=look.cut(box) if box else None, image=look.image, text=text)

    def look_again(self) -> None:
        """Something was changed by hand meanwhile: the box on top gets its full time once more."""
        if self.top:
            self.top.state.since, self.top.state.hits = self.now(), {}

    # -- functions that watch ----------------------------------------------------------------------------------------
    def _watched(self, watch: Watch) -> list[tuple[str, str]]:
        """What makes it step in: (way, picture)."""
        fn = self.program.functions[watch.function]
        start = fn["nodes"][fn["start"]]
        cases = [(c["id"], c["image"]) for c in start.get("cases", [])] or [("yes", i) for i in start.get("images", [])]
        probe = Call(watch.function, fn["start"], State(self.now()), watch.names, watch.images)
        return [(port, self._ref(probe, ref)) for port, ref in cases]

    def _watch(self) -> None:
        if not self.frames or any(c.watch for c in self.stack):
            return
        for watch in self.watches.values():
            fn, refs = self.program.functions[watch.function], self._watched(watch)
            seen = [(port, ref) for port, ref in refs if self._seen(watch.hits, ref)]
            if not any(watch.hits.get(ref) for _port, ref in refs):
                watch.gone = True
            if not seen or not (watch.gone or self.now() - watch.last >= REPEAT_S):
                continue
            if self.now() - watch.last >= CALM_S:
                watch.fired = 0
            watch.fired, watch.gone, watch.hits = watch.fired + 1, False, {}
            call = Call(watch.function, fn["start"], State(self.now()), dict(watch.names), dict(watch.images), watch=watch, began=self.now())
            self.seen[watch.function] = dict(watch.names)
            call.state.hits, call.state.ready = {seen[0][1]: STABLE}, True
            self.stack.append(call)
            self.news.append(("watch", {"function": fn["name"], "image": self.program.title(seen[0][1])}))
            return

    # -- one box --------------------------------------------------------------------------------------------------------
    def _advance(self) -> End | bool:
        """True when the next box can be worked on with the same pictures."""
        call = self.stack[-1]
        box, watch = self._box(call), call.watch
        try:
            if self._answer is False and box["kind"] != "ask":  # no to something that costs
                self._answer = None
                if not box["to"].get("error"):
                    return self._end("FLOW_REFUSED")
                raise _Failed("FLOW_REFUSED")
            if watch and watch.fired > self.program.functions[watch.function]["most"]:
                raise _Failed("WATCH_STUCK")
            self.phase = {"scan": "read", "wait": "wait", "see": "look", "parallel": "look"}.get(box["kind"], "act")
            for slot in self.program.slots(box):  # a picture that did not arrive is an error at once
                if self.program.slot_type(box, slot) == "image" and link_of(self.program.slot(box, slot)):
                    self._need(call, self.program.slot(box, slot))
            if not self._delayed(call, box):
                self.phase = "delay"
                return False
            self._look_into(self._windows(call))
            result = getattr(self, f"_do_{box['kind']}")(call, box)
        except _Failed as exc:
            return self._fail(exc.code, exc.detail)
        except DomainError as exc:
            return self._fail(exc.code, exc.detail)
        if result == "":  # a frame has pressed and looks again
            call.state, self.moved = State(self.now()), self.now()
            return False
        if isinstance(result, str):
            return self._out(result)
        return result if isinstance(result, End) else bool(result)

    def _seconds(self, call: Call, text: str) -> float:
        """A time that was written as a formula."""
        value = self._need(call, formula.timed(text))
        if isinstance(value, str):
            raise _Failed("FORMULA_TEXT", value[:40])
        return value

    def _delayed(self, call: Call, box: Mapping[str, Any]) -> bool:
        """Whether the delay of the box is over. Until then the box does not look at the screen; watches still do.

        It counts from when the screen may have changed last, so readings in a row wait only once. The time does not count for the box."""
        state, delay = call.state, self.program.value(box, "delay") if "delay" in box else 0
        if isinstance(delay, str) and not state.ready:
            delay = self._seconds(call, delay)
        if state.ready or isinstance(delay, str) or delay <= 0:
            state.ready = True
            return True
        now = self.now()
        state.came = now if state.came is None else state.came
        if now - self.moved < delay:
            return False
        state.since, state.last = state.since + now - state.came, state.last + now - state.came
        state.came, state.ready = None, True
        return True

    def _tell_scores(self, state: State) -> None:
        """For the log: how close the pictures came that were not seen."""
        self.held = self.sights()
        for mark, found in list(state.best.items())[:6]:
            reached, needed = found.percent
            self.news.append(("score_short" if found.ok else "score", {"image": self.program.title(mark), "score": reached, "needed": needed}))
        state.best.clear()

    def _patience(self, box: Mapping[str, Any]) -> float:
        """How long to wait for a picture: what the box says, or the skipping box that points to it."""
        skip = self._skipping()
        return float(skip[1]["skip_s"] if skip else self.program.value(box, "wait"))

    def _waited(self, call: Call, box: Mapping[str, Any]) -> bool:
        return self.now() - call.state.since >= self._patience(box)

    def _do_see(self, call: Call, box: Mapping[str, Any]) -> str | bool:
        refs = [self._ref(call, r) for r in box["images"]]
        if any([self._seen(call.state.hits, r, call.state.best) for r in refs]):  # all are looked at, so that all are counted
            return "yes"
        if not self._waited(call, box):
            return False
        self._tell_scores(call.state)
        return "no"

    def _do_parallel(self, call: Call, box: Mapping[str, Any]) -> str | bool | End:
        """Several pictures are watched at once; the upper one goes first."""
        state = call.state
        seen = {c["id"]: self._seen(state.hits, self._ref(call, c["image"]), state.best) for c in box["cases"]}
        for case in box["cases"]:
            ref, key = self._ref(call, case["image"]), f"{call.at}.{case['id']}"
            times, when = call.handled.get(key, (0, -1e9))
            if not state.hits.get(ref):
                when = -1e9  # it was gone, so it is a new one
                call.handled[key] = (times, when)
            if not seen[case["id"]] or self.now() - when < REPEAT_S:
                continue
            if times >= box["most"]:
                raise _Failed("CASE_STUCK", self.program.title(ref))
            if case["press"]:
                sent = self._press(call, "click", ref)
                if sent is not True:
                    return sent
            for other in box["cases"]:  # only the same one again and again counts as stuck
                name = f"{call.at}.{other['id']}"
                call.handled[name] = (0, call.handled.get(name, (0, -1e9))[1])
            call.handled[key] = (times + 1, self.now())
            self.news.append(("case", {"image": self.program.title(ref)}))
            to = box["to"].get(case["id"], "")
            if call.watch and not call.frames and call.at == self.program.functions[call.function]["start"]:
                if case["leave"]:
                    self._switch_off(call.function)
            elif not case["leave"]:
                if not to:
                    if case["press"]:
                        return ""
                    call.state = State(self.now())
                    return False
                call.frames.append(call.at)
            return str(case["id"])
        if self._waited(call, box):
            raise _Failed("NOTHING_SEEN")
        return False

    def _do_click(self, call: Call, box: Mapping[str, Any]) -> str | bool | End:
        state, ref, now, value = call.state, self._ref(call, box["image"]), self.now(), self.program.value
        expect, tries = self._ref(call, box["expect"]) if box["expect"] else "", int(value(box, "tries"))
        if state.failed or state.done >= box["times"]:
            if expect and self._seen(state.hits, expect, state.best) or not expect and (not tries or self._other(state, ref, box["kind"])):
                return "ok"
        if state.done >= box["times"]:
            self.phase = "check"
            if now - state.last < value(box, "expect_s"):
                return False
            state.failed += 1
            if state.failed > tries:
                raise _Failed("EXPECT_NOT_SEEN" if expect else "NOTHING_CHANGED", self.program.title(expect or ref))
            self.news.append(("again", {"box": self._word(call), "count": state.failed, "of": tries}))
            state.done, state.allowed, state.since = 0, "", now
        if state.done and now - state.last < value(box, "pause"):
            return False
        mark = self.program.mark_for(ref, box["kind"])
        if not mark or not self._here(state, mark):
            if now - max(state.since, state.last) >= self._patience(box):
                raise _Failed("FLOW_ITEM_GONE", self.program.title(ref))
            return False
        before = self.views.at(mark)
        sent = self._press(call, box["kind"], mark)
        if sent is True:
            state.before = state.before or before
            state.done, state.last, state.other = state.done + 1, self.now(), 0
            state.best.clear()
            return "ok" if state.done >= box["times"] and not expect and not tries else False
        return sent

    def _other(self, state: State, ref: str, kind: str) -> bool:
        """Whether a press has changed something: the picture is gone, or enough of the window looks different. Two pictures must agree."""
        now = self.views.looks.get(state.before.window) if state.before else None
        if now is None or state.before is None:
            return True  # the window is gone
        found = self.views.seen(ref) if kind != "drag" else None
        gone = kind != "drag" and not (found and found.ok)
        state.other = state.other + 1 if gone or now.changed(state.before) >= self.program.data["defaults"]["changed"] else 0
        return state.other >= STABLE

    _do_drag = _do_click

    def _do_scan(self, call: Call, box: Mapping[str, Any]) -> str | bool:
        """Two pictures in a row must say the same."""
        state, ref = call.state, self._ref(call, box["image"])
        mark = self.program.mark_for(ref, "scan")
        here = bool(mark) and self._here(state, mark)
        text = self.views.read(mark) if mark and here else None
        amount = number_of(text) if text else None
        lost = amount is None and (box["reads"] == "number" or box["reads"] == "auto" and any(c.isdigit() for c in text or ""))
        if text and not lost and state.text == text:
            self.news.append(("read", {"image": self.program.title(mark), "text": text}))
            value: formula.Value = text if amount is None or box["reads"] == "text" else amount
            if box["into"]:
                self._write(call, box["into"], value)
            self._give(call, call.at, "value", value)
            return "ok"
        state.text = "" if lost or not text else text
        if self._waited(call, box):
            raise _Failed("FLOW_UNREADABLE" if here else "FLOW_ITEM_GONE", self.program.title(mark or ref))
        return False

    def _do_compare(self, call: Call, box: Mapping[str, Any]) -> str:
        if box["test"]:
            holds, shown = self._book(call).test(box["test"])
        else:
            holds, shown = formula.Book.compare(self._need(call, box["left"]), box["op"], self._need(call, box["right"]))
        self.news.append(("yes" if holds else "no", {"text": shown}))
        return "yes" if holds else "no"

    def _do_assign(self, call: Call, box: Mapping[str, Any]) -> str:
        value = self._need(call, box["value"])
        if box["into"]:
            self._write(call, box["into"], value)
        self._give(call, call.at, "value", value)
        return "ok"

    def _do_wait(self, call: Call, box: Mapping[str, Any]) -> str | bool:
        return "ok" if self.now() - call.state.since >= self._seconds(call, box["seconds"]) else False

    def _do_open(self, call: Call, box: Mapping[str, Any]) -> str:
        refusal = self.source.open(box["window"])
        self._count("open", "", refusal, [])
        self._acted = True
        if refusal:
            raise _Failed(refusal)
        return "ok"

    def _do_ask(self, call: Call, box: Mapping[str, Any]) -> str | bool:
        if self._answer is None:
            self.asking, self._question = ("ask", box["text"]), self.now()
            return False
        answer, self._answer = self._answer, None
        return "yes" if answer else "no"

    def _do_end(self, call: Call, box: Mapping[str, Any]) -> End | bool:
        if box["after"] == "stop" and (call.watch or call.function == MAIN):
            return self._end("RUN_STOPPED", box["text"])
        if not box["good"]:
            return self._up("BOX_BAD_END", box["text"])
        after = box["after"] if call.watch else "resume"
        if after == "off":
            self._switch_off(call.function)
        end = self._return(call)
        if after == "again" and not end:
            self.news.append(("restart", {}))
            self.stack, self.rest_until = [], self.now()
            return self._begin_again()
        return end

    # -- loops ---------------------------------------------------------------------------------------------------------------
    def _begin_loop(self, call: Call, box: Mapping[str, Any]) -> Loop:
        """Where a loop begins and ends is settled when it is reached, not anew in every lap."""
        loop = call.loops[call.at] = Loop()
        if box["mode"] == "count":
            numbers = []
            for name in ("begin", "step", "last"):
                value = 0.0 if name == "last" and box["endless"] else self._need(call, box[name])
                if isinstance(value, str):
                    raise _Failed("FORMULA_TEXT", value[:40])
                numbers.append(value)
            loop.first, loop.step, loop.last = numbers
            if not loop.step:
                raise _Failed("LOOP_STEP")
            loop.of = 0 if box["endless"] else max(0, int((loop.last - loop.first) / loop.step + 1e-9) + 1) if (loop.last - loop.first) * loop.step >= 0 else 0
        return loop

    def _lap_value(self, call: Call, box: Mapping[str, Any], loop: Loop) -> formula.Value | None:
        """What the variable of a loop is in the lap to come; None when there is none left."""
        if box["mode"] == "count":
            return round(loop.first + loop.done * loop.step, 6) if box["endless"] or loop.done < loop.of else None
        if not loop.rows and (not loop.done or box["endless"]):  # an endless one begins again with the first row
            loop.rows = self._book(call).rows(box["array"])
            loop.of = 0 if box["endless"] else len(loop.rows)
            if not loop.rows and box["endless"]:
                raise _Failed("LOOP_EMPTY", box["array"])
        return loop.rows.pop(0) if loop.rows else None

    def _do_loop(self, call: Call, box: Mapping[str, Any]) -> str:
        """Like ``for`` and ``while``: the condition is looked at before every lap. What hangs on "each" comes back here by itself."""
        loop = call.loops.get(call.at) or self._begin_loop(call, box)
        loop.bad = loop.bad if loop.failed else 0
        loop.failed = False
        shown, value = "", None
        if box["mode"] != "while":
            value = self._lap_value(call, box, loop)
            if value is None:
                return self._loop_over(call, loop)
            if box["into"]:
                self._write(call, box["into"], value)
            self._give(call, call.at, "value", value)
            shown = f"{box['into']} = {formula.plain(value)}".removeprefix(" = ")
        if box["test"] and not box["endless"] and (loop.done or not box["once"]):
            holds, compared = self._book(call).test(box["test"])
            shown = "; ".join(p for p in (shown, compared) if p)
            if not holds:
                return self._loop_over(call, loop, shown)
        if box["mode"] == "while" and not box["endless"] and loop.done >= self.program.value(box, "laps"):
            raise _Failed("LOOP_MOST", shown)
        loop.done += 1
        loop.queue = {k: list(v) for k, v in call.queue.items()}
        if loop.done <= 10 or self.now() - loop.told >= 1:  # a loop without pictures can be very fast
            loop.told = self.now()
            self.news.append(("loop", {"lap": f"{loop.done}/{loop.of}" if loop.of else str(loop.done), "text": shown}))
        call.frames.append(call.at)
        return "each"

    def _loop_over(self, call: Call, loop: Loop, shown: str = "") -> str:
        del call.loops[call.at]
        self.news.append(("loop_done", {"laps": loop.done, "text": shown}))
        return "ok"

    def _next_lap(self, call: Call) -> bool:
        """After an error: whether a loop around it goes on with its next lap. Not when too many have failed in a row."""
        nodes = self.program.drawing(call.function)["nodes"]
        for n in range(len(call.frames) - 1, -1, -1):
            at = call.frames[n]
            loop = call.loops.get(at)
            if loop is None or not nodes[at].get("go_on"):
                continue
            loop.bad, loop.failed = loop.bad + 1, True
            facts = {"lap": loop.done, "count": loop.bad, "of": self.program.main["errors"]}
            if loop.bad >= self.program.main["errors"]:
                self.news.append(("loop_given_up", facts))
                continue
            self.news.append(("loop_failed", facts))
            call.frames, call.queue = call.frames[:n], loop.queue
            call.state, call.at, self.moved = State(self.now(), source=call.at), at, self.now()
            return True
        return False

    # -- one into many, many into one ----------------------------------------------------------------------------------------
    def _next_port(self, call: Call, box: Mapping[str, Any], queue: list[str]) -> str:
        """Take the port whose name comes first, and come back when its way has ended."""
        now = self.now()
        port = next(p for p in in_order(box["ports"]) if p["id"] in queue and call.due.get(f"{call.at}/{p['id']}", now) <= now)
        queue.remove(port["id"])
        call.due.pop(f"{call.at}/{port['id']}", None)
        call.frames.append(call.at)
        self.news.append(("port", {"name": port["name"]}))
        return str(port["id"])

    def _do_spread(self, call: Call, box: Mapping[str, Any]) -> str | bool:
        if call.at not in call.queue:
            if box["value"]:
                self._give(call, call.at, "value", self._need(call, box["value"]))
            call.queue[call.at] = [p["id"] for p in box["ports"] if p["id"] in box["to"]]
        if not call.queue[call.at]:
            nodes = self.program.drawing(call.function)["nodes"]
            later = next((k for k, there in call.queue.items() if there and nodes[k]["kind"] == "gather" and not nodes[k]["all"]), "")
            if later:  # the ways are done, and some of what they handed over still has to wait
                call.frames.append(call.at)
                call.state, call.at = State(self.now(), port=None, source=call.at), later
                return True
            del call.queue[call.at]
            return "ok"
        return self._next_port(call, box, call.queue[call.at])

    def _come_in(self, call: Call, box: Mapping[str, Any], port: str, queue: list[str]) -> None:
        """Something is at a port. With a time of its own it is passed on only after that; all ports count at once."""
        if port in queue:
            return
        queue.append(port)
        own = next(p for p in box["ports"] if p["id"] == port)
        seconds = self._seconds(call, own["wait"]) if own.get("wait") else 0.0
        call.due.pop(f"{call.at}/{port}", None)
        if seconds > 0:
            call.due[f"{call.at}/{port}"] = self.now() + seconds
            self.news.append(("port_timer", {"name": own["name"], "seconds": formula.plain(seconds)}))

    def left(self) -> float | None:
        """For the display: seconds until the box on top goes on or gives up; None when it does not wait for a time."""
        call, now = self.top, self.now()
        if self.phase == "rest":
            return max(0.0, self.rest_until - now)
        if call is None or self.phase in ("front", "minimized", "dark"):
            return max(0.0, self._no_picture + WINDOW_WAIT_S - now) if self._no_picture else None
        box, state = self._box(call), call.state
        try:
            if self.phase == "delay":
                delay = self.program.value(box, "delay")
                return max(0.0, (self._seconds(call, delay) if isinstance(delay, str) else delay) - (now - self.moved))
            if box["kind"] == "wait":
                return max(0.0, self._seconds(call, box["seconds"]) - (now - state.since))
            if self.phase == "check":
                return max(0.0, self.program.value(box, "expect_s") - (now - state.last))
            if box["kind"] in ("see", "parallel", "scan", "click", "drag"):
                return max(0.0, self._patience(box) - (now - (max(state.since, state.last) if box["kind"] in ("click", "drag") else state.since)))
        except (_Failed, DomainError):  # the box itself will say so
            return None
        return None

    def timers(self) -> list[tuple[str, float | None]]:
        """For the display: what the box on top waits for, and for how long; None for what has not come in yet, 0 when it is done."""
        call = self.top
        box = self._box(call) if call else {}
        if call is None or box["kind"] != "gather":
            return []
        there, now = call.queue.get(call.at, []), self.now()
        return [(p["name"], max(0.0, call.due.get(f"{call.at}/{p['id']}", now) - now) if p["id"] in there else None) for p in in_order(box["ports"]) if p["id"] in there or p.get("wait")]

    def _do_gather(self, call: Call, box: Mapping[str, Any]) -> str | bool:
        """Everything that has come in is passed on, one after the other; or, with ``all``, once when nothing is missing."""
        nodes = self.program.drawing(call.function)["nodes"]
        wired = {target(to)[1] for n in nodes.values() for to in n["to"].values() if target(to)[0] == call.at} - {""}
        port, begins = call.state.port, call.at not in call.queue
        queue = call.queue.setdefault(call.at, [])
        for p in box["ports"] if begins else ():  # a port that nothing leads to counts from the moment the box is reached
            if p.get("wait") and p["id"] not in wired:
                self._come_in(call, box, p["id"], queue)
        for p in box["ports"]:  # values are taken over at the moment of coming in
            if p["value"] and (p["id"] == port or port == "" and p["id"] not in wired):
                call.values[f"{call.at}/{p['id']}"] = self._need(call, p["value"])
                self._come_in(call, box, p["id"], queue)
        if port:
            before = nodes.get(call.state.source)
            given = next(iter(self.program.gives(before)), "") if before else ""
            if given and not next(p for p in box["ports"] if p["id"] == port)["value"] and f"{call.state.source}.{given}" in call.values:
                call.values[f"{call.at}/{port}"] = call.values[f"{call.state.source}.{given}"]
            self._come_in(call, box, port, queue)
        late = [p for p in queue if call.due.get(f"{call.at}/{p}", 0.0) > self.now()]
        if box["all"]:
            missing = [p["name"] for p in in_order(box["ports"]) if p["id"] in wired and p["id"] not in queue]
            if missing:
                self.news.append(("port_wait", {"names": ", ".join(missing)}))
                return "wait"
            if late:
                self.phase = "wait"
                return False
            del call.queue[call.at]
            for p in box["ports"]:
                call.due.pop(f"{call.at}/{p['id']}", None)
                value = self._need(call, p["value"]) if p["value"] else call.values.get(f"{call.at}/{p['id']}")
                if value is not None:
                    self._give(call, call.at, p["id"], value)
            return "ok"
        if not queue:
            del call.queue[call.at]
            return "ok"
        if len(late) == len(queue):
            if call.frames and call.queue.get(call.frames[-1]) and nodes[call.frames[-1]]["kind"] == "spread":
                return "wait"  # the other ways go on meanwhile
            self.phase = "wait"
            return False
        port = self._next_port(call, box, queue)
        value = call.values.get(f"{call.at}/{port}")
        call.values.pop(f"{call.at}.value", None)
        if value is not None:
            self._give(call, call.at, "value", value)
        return "each"

    # -- calls ------------------------------------------------------------------------------------------------------------
    def _do_call(self, call: Call, box: Mapping[str, Any]) -> str | bool:
        key = box["function"]
        fn = self.program.functions[key]
        names: dict[str, formula.Value] = {}
        images: dict[str, str] = {}
        for entry in fn["inputs"]:
            name, given = entry["name"], box["args"].get(entry["name"], "")
            if entry["type"] == "image":
                images[name] = str(self._need(call, given)) if link_of(given) else given or entry["default"]
                continue
            value = self._need(call, given) if given else formula.number(entry["default"]) if entry["type"] == "number" else entry["default"]
            if value is None:
                raise _Failed("FORMULA_EMPTY", f"{name} = {given or entry['default']}")
            if entry["type"] == "number" and isinstance(value, str):
                raise _Failed("FORMULA_TEXT", f"{name} = {value[:40]}")
            names[name] = value if entry["type"] == "number" else formula.plain(value)
        given = ", ".join([f"{k}={formula.plain(v)}" for k, v in names.items()] + [f"{k}=[{self.program.title(v)}]" for k, v in images.items()])
        if fn["kind"] == "watch":
            known = self.watches.get(key)
            if known:  # switched on again, for example in every round
                known.names, known.images, known.box, known.at, known.caller = names, images, box, call.at, call
            else:
                self.watches[key] = Watch(key, box, call.at, names, images, call)
                self.news.append(("watch_on", {"function": fn["name"], "given": given}))
            return "ok"
        if len(self.stack) >= DEPTH:
            raise _Failed("FLOW_TOO_DEEP")
        self.stack.append(Call(key, fn["start"], State(self.now()), names, images, began=self.now()))
        self.seen[key] = dict(names)
        self.news.append(("call", {"function": fn["name"], "given": given}))
        return True

    def _do_unwatch(self, _call: Call, box: Mapping[str, Any]) -> str:
        self._switch_off(box["function"])
        return "ok"

    def _switch_off(self, function: str) -> None:
        if self.watches.pop(function, None):
            self.news.append(("watch_off", {"function": self.program.function_name(function)}))

    def _hand_out(self, call: Call, to: Call, box: Mapping[str, Any], at: str) -> None:
        """The values at the output boxes go to the dots of the call, and to where its fields say."""
        program, row = self.program, box.get("row", "") if to.function == MAIN else ""
        places = {o: p for o, p in box["outs"].items() if p}
        if row:
            places = program.row_places(box) | places
        joined = [(link_of(n["value"]), n["into"]) for n in program.drawing(MAIN)["nodes"].values() if n["kind"] == "output" and n["into"]] if to.function == MAIN else []
        ends = []
        for out in [n for n in program.functions[call.function]["nodes"].values() if n["kind"] == "output"]:
            name = out["output"]
            ends.append((out, name, [p for p in (places.get(name, ""), *(into for source, into in joined if source == (at, name))) if p]))
        missing: set[str] = set()
        for out, name, targets in sorted(ends, key=lambda e: any(formula.item_of(p) for p in e[2])):  # first what says which row
            try:
                value = self._value(call, out["value"])
            except DomainError:  # worked out from something that was never written
                value = None
            if value is None:
                missing |= {p.lower() for p in targets}
                if place := places.get(name):  # what was there before stays
                    self.news.append(("not_set", {"name": name, "target": place}))
                continue
            for item in filter(formula.item_of, targets):  # never into the row of the one before
                if lost := formula.names_in(item) & missing:
                    raise formula.FormulaError("FORMULA_EMPTY", ", ".join(sorted(lost)))
            if place := places.get(name):
                self._write(to, place, value)
            elif row and not targets and not program.taken(MAIN, at, name):
                self.news.append(("no_column", {"name": name, "target": row}))
            self._give(to, at, name, value)

    def _return(self, call: Call) -> End | bool:
        """The function has worked: now, and only now, its outputs are handed out."""
        self.stack.pop()
        if call.watch:
            caller = call.watch.caller
            now = next((c for c in self.stack if c.function == caller.function == MAIN), caller)  # main may have begun anew
            try:
                self._hand_out(call, now, call.watch.box, call.watch.at)
            except DomainError as exc:  # a place that is not there: the round has failed, like after any error of a watch
                self.stack.append(call)
                self.news.append(("failed", {"box": self._word(call), "why": exc.code, "detail": exc.detail}))
                return self._up(exc.code, exc.detail)
            return self._watch_over(call)
        if call.function == MAIN:
            return self._lap_over(True)
        self.news.append(("return", {"function": self.program.function_name(call.function)}))
        caller = self.stack[-1]
        try:
            self._hand_out(call, caller, self._box(caller), caller.at)
        except DomainError as exc:
            return self._fail(exc.code, exc.detail)
        return self._out("ok")

    def _watch_over(self, call: Call) -> bool:
        assert call.watch is not None
        self._shift(self.now() - call.began)
        call.watch.last = self.moved = self.now()
        if self.top:  # the watch has changed the screen under it
            self.top.state.ready, self.top.state.hits = False, {}
        self.news.append(("watch_done", {"function": self.program.function_name(call.function)}))
        return False

    # -- what may be missing ----------------------------------------------------------------------------------------------------
    def _skipping(self) -> tuple[int, dict[str, Any]] | None:
        """The box that says "skip it" for the one that is worked on, or for a call it belongs to, and the place of that in the stack."""
        for i in range(len(self.stack) - 1, -1, -1):
            call, box, inner = self.stack[i], self._box(self.stack[i]), i == len(self.stack) - 1
            if inner and box["to"].get("no" if box["kind"] == "see" else "error") and box["kind"] != "call":
                return None  # the owner has drawn what to do then
            for node in self.program.drawing(call.function)["nodes"].values():
                if node["kind"] == "skip" and call.at in node["aims"]:
                    return i, node
            if call.watch or not inner and box["to"].get("error"):
                return None
        return None

    def _skip(self, at: int, skip: Mapping[str, Any], detail: str) -> End | bool:
        """Not seen, and that is all right: go on behind the box, or leave its function. The newest picture is kept to be looked at."""
        call = self.stack[-1]
        if self.look is not None and self.program.add_unknown(self.look.image, self.stamp(), call.function, call.at, f"SKIPPED|{detail}", self.window, latest=True):
            self.program.save()
        self.news.append(("skipped", {"box": self._word(call), "detail": detail}))
        inner = at == len(self.stack) - 1
        self.stack = self.stack[: at + 1]
        call = self.stack[-1]
        kind = self._box(call)["kind"]
        if call.function == MAIN or skip["what"] == "box" and kind != "parallel":
            return self._out("yes" if kind == "see" else "ok" if inner else "skip")
        self.stack.pop()
        if call.watch:
            return self._watch_over(call)
        return self._out("skip")

    def _lap_over(self, good: bool, code: str = "", where: str = "") -> End | bool:
        self.stack = []
        self.errors = 0 if good else self.errors + 1
        if not self.endless:
            if good and self._watching_only():
                return False
            return self._end("RUN_DONE" if good else "RUN_ERROR", code, where)
        self.news.append(("lap_ok" if good else "lap_failed", {"lap": self.lap, "count": self.errors, "of": self.program.main["errors"]}))
        if self.errors >= self.program.main["errors"]:
            return self._end("RUN_ERRORS", code, where)
        self.rest_until = self.now() + self.program.main["rest"]
        return False

    def _begin_again(self) -> bool:
        """A watch asked for the beginning of main."""
        self.lap += 1
        self._begin_lap()
        return False

    # -- how a box ends -----------------------------------------------------------------------------------------------------
    def _out(self, port: str) -> End | bool:
        call = self.stack[-1]
        box = self._box(call)
        self.wires = [*self.wires[-11:], (call.function, call.at, port)]
        to = box["to"].get(port, "") or (box["to"].get("ok", "") if port == "skip" else "")
        if port == "no" and box["kind"] == "see" and not to:
            return self._fail("PICTURE_NOT_SEEN", ", ".join(self.program.title(self._ref(call, r)) for r in box["images"]))
        if port in ("error", "skip") or box["kind"] in ("see", "click", "drag", "parallel", "open", "ask"):
            self.moved = self.now()
        if port != "error" and not any(c.watch for c in self.stack):
            for watch in self.watches.values():
                watch.fired = 0  # the work moves on, so nothing is stuck
        if call.function == MAIN and self.only:
            to = ""
        drawn = bool(to)
        if not to and call.frames:  # the way has ended: back to the box it came from
            to = call.frames[-1]
        if not to:
            nodes = self.program.drawing(call.function)["nodes"]
            for key, there in call.queue.items():  # a box that waits for all its ports would never have worked
                if nodes[key].get("all"):
                    call.at = key
                    return self._up("PORTS_MISSING", ", ".join(p["name"] for p in in_order(nodes[key]["ports"]) if p["id"] not in there))
            return self._return(call)
        way, entry = target(to) if drawn else (to, None)
        if way in call.frames:
            del call.frames[call.frames.index(way) :]
            entry = entry or None
        else:
            call.handled = {k: v for k, v in call.handled.items() if not k.startswith(f"{way}.")}
            call.loops.pop(way, None)  # it begins anew
            if self.program.drawing(call.function)["nodes"][way]["kind"] != "gather":  # what waits at a port stays there
                call.queue.pop(way, None)
        call.state = State(self.now(), port=entry, source=call.at)
        call.at = way
        return not self._acted

    def _fail(self, code: str, detail: str = "") -> End | bool:
        """The box has failed: its wire for that, or the function has failed as well."""
        call = self.stack[-1]
        box = self._box(call)
        if code in ("FLOW_ITEM_GONE", "NOTHING_SEEN", "EXPECT_NOT_SEEN"):
            self._tell_scores(call.state)
        elif code != "PICTURE_NOT_SEEN":  # that one was kept when the box gave up
            self.held = self.sights()
        skip = self._skipping() if code in UNSEEN and not (call.state.done or call.state.failed) else None
        if skip:
            return self._skip(*skip, detail)
        self.news.append(("failed", {"box": self._word(call), "why": code, "detail": detail}))
        if code in ENDS_RUN:
            return self._end(code, detail)
        if box["to"].get("error") and not (self.only and call.function == MAIN):
            return self._out("error")
        return self._up(code, detail)

    def _up(self, code: str, detail: str = "") -> End | bool:
        """Keep the picture, then leave every function until one has a wire for a failed call."""
        call, where = self.stack[-1], self.where()
        self.fault = (call.function, call.at)
        if self.look is not None and self.program.add_unknown(self.look.image, self.stamp(), call.function, call.at, f"{code}|{detail}", self.window):
            self.program.save()
            self.news.append(("kept", {"box": self._word(call)}))
        while True:
            if self._next_lap(self.stack[-1]):
                return False
            call = self.stack.pop()
            if call.watch:  # what a watch could not deal with stands in the way of everything
                return self._lap_over(False, code, where)
            if call.function == MAIN:
                return self._lap_over(False, code, where)
            self.news.append(("function_failed", {"function": self.program.function_name(call.function)}))
            caller = self.stack[-1]
            if self._box(caller)["to"].get("error") and not (self.only and caller.function == MAIN):
                return self._out("error")

    # -- the mouse --------------------------------------------------------------------------------------------------------------
    def answer(self, yes: bool) -> None:
        asked, self.asking = self.asking, None
        self._shift(self.now() - self._question)
        self._answer = yes
        call = self.top
        if asked and asked[0] == "costly" and yes and call:
            call.state.allowed, call.state.hits, self._answer = asked[1], {}, None  # look again: the picture is old by now

    def _count(self, what: str, mark: str, refusal: str, ends: list[tuple[float, float]]) -> None:
        self.actions += 1
        found = self.views.find(mark) if mark and what != "drag" else None
        self.audit("FLOW_ACTION", "WARNING", action=what, item=mark, result=refusal, points=[[round(v, 4) for v in p] for p in ends])
        self.news.append(("sent", {"what": what, "image": self.program.title(mark), "spots": ends, "refusal": refusal, "score": found.percent[0] if found else None}))

    def _ends(self, what: str, mark: str) -> list[tuple[float, float]]:
        look = self.views.at(mark)
        if look is None:
            return []
        if what == "drag":
            line = look.line(mark)
            return [(line[0], line[1]), (line[2], line[3])] if line else []
        target = look.target(mark)
        return [target] if target else []

    def _press(self, call: Call, what: str, ref: str) -> End | bool:
        """True when it was sent; False to come back with a new picture."""
        mark = self.program.mark_for(ref, what)
        ends, look = self._ends(what, mark), self.views.at(mark)
        if not ends or look is None:
            return False
        self.window = look.window
        source, frame = self.frames[self.window]
        if self.program.marks[mark]["costly"] and call.state.allowed != mark:
            self.asking, self._question = ("costly", mark), self.now()
            return False
        if not self.behind or frame.window.focused:
            return self._send(call, what, mark, ends, source, frame)
        if source.clicker.busy():  # never while the owner is typing or using the mouse
            self.phase, call.state.since = "busy", self.now()
            return False
        try:
            refusal = source.clicker.fetch(frame.window.window_id)
            if refusal:
                raise _Failed(refusal)
            fresh = source.capture(True)  # decided on what is visible now, not on the older picture
            self._set_view(self.window, source, fresh)
            found, ends = self.views.looks[self.window].seen(mark), self._ends(what, mark)
            again = self.views.at(mark)
            ends = ends if again and again.window == self.window else []
            if ends and (found is None or found.ok):
                return self._send(call, what, mark, ends, source, fresh)
        except CaptureError as exc:
            if exc.code not in RECOVERABLE:
                return self._end(exc.code)
        finally:
            source.clicker.give_back()
        return False

    def _send(self, call: Call, what: str, mark: str, ends: list[tuple[float, float]], source: Any, frame: Any) -> bool:
        window, size, hand = frame.window.window_id, frame.window.size, source.clicker
        hold = self.program.value(self._box(call), "hold")
        refusal = hand.click(window, size, ends[0], hold) if len(ends) == 1 else hand.drag(window, size, ends[0], ends[1], hold)
        self._count(what, mark, refusal, ends)
        self._acted = True
        if refusal:
            raise _Failed(refusal)
        return True

    def _end(self, code: str, text: str = "", where: str = "") -> End:
        self.audit("FLOW_FINISHED", "INFO", result=code, actions=self.actions)
        now = (self.top.function, self.top.at) if self.top else None
        return End(code, where or self.where(), text, self.actions, self.fault if where else now, self.held if where else [])
