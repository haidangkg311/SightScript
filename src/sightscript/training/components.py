# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Components of the owner: a name, a key field, at least one more field, and one entry for every key.

``$farm[1001].food`` is the field ``food`` of the entry 1001. An entry is kept as ``{field: what was typed}``. Tables only show such values;
they are not where the values are kept. The name of a component is never the name of a variable.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any

from ..domain.errors import DomainError
from .formula import (
    AREA,
    CELL,
    Book,
    Value,
    column,
    column_index,
    definition,
    entry_of,
    is_formula,
    item_of,
    key_name,
    key_text,
    local_name,
    names_in,
    plain,
    rename_key,
    same_key,
    split,
    spots,
    tidy,
    uses_in,
)

FIELDS_MOST, ENTRIES_MOST, TEXT_MOST = 60, 2000, 500


def entry_key(text: str) -> str:
    """What tells an entry from the others: a number or a text, never a formula."""
    text = " ".join(unicodedata.normalize("NFC", text).split())
    if not text or len(text) > 60 or '"' in text or is_formula(text):
        raise DomainError("COMPONENT_KEY_TEXT", text[:40])
    return text


class Components:
    """The part of ``Program`` that deals with components."""

    data: dict[str, Any]
    tables: Any
    tabs: Any
    components = property(lambda self: self.data["components"])

    # given by Program
    names_used: Callable[[], set[str]]
    variables: Callable[..., dict[str, str]]
    defined: Callable[[], dict[str, str]]
    _rewrite: Callable[..., None]
    _new: Callable[..., str]
    _place: Callable[[str, str], str]
    box_name: Callable[..., str]
    row_places: Callable[..., dict[str, str]]

    def book(self, variables: Mapping[str, Value] | None = None) -> Book:
        """Everything that formulas of main and of the tables can name."""
        return Book(variables or {}, self.tables, self.components)

    def component(self, name: str) -> dict[str, Any] | None:
        """By its name, such as ``$farm``."""
        return next((c for c in self.components.values() if c["name"] == name.lower()), None)

    def component_names(self) -> set[str]:
        return {c["name"] for c in self.components.values()}

    # -- what it is made of ------------------------------------------------------------------------------------------
    def set_component(self, key: str, name: str, fields: Sequence[tuple[str, str]], grow: bool = False, stored: Iterable[str] = ()) -> str:
        """Make a component (``key`` is empty) or change one. ``fields``: (its name until now or "", its name from now on), the key field first.

        ``stored``: variables that have a value now. Everything is refused or everything is done."""
        old = self.components[key] if key else None
        name = key_name("_".join(name.split()))
        if not name[1].isalpha():
            raise DomainError("FLOW_KEY")
        if old is None or name != old["name"]:
            self._free_component(name, stored)
        new = [local_name(n) for _o, n in fields]
        if len(new) < 2:
            raise DomainError("COMPONENT_LEAST")
        if len(new) > FIELDS_MOST:
            raise DomainError("TABLE_SIZE", str(len(new)))
        if twice := next((n for n in new if new.count(n) > 1), ""):
            raise DomainError("COMPONENT_TWICE", twice)
        if old is None:
            key = self._new(self.components, "c")
            self.components[key] = {"name": name, "fields": new, "rows": [], "grow": grow}
            return key
        kept = {o: n for (o, _n), n in zip(fields, new, strict=True) if o in old["fields"]}
        if kept.get(old["fields"][0]) != new[0]:
            raise DomainError("COMPONENT_KEY")
        for gone in (f for f in old["fields"] if f not in kept):
            if users := self.component_users(old["name"], gone):
                raise DomainError("COMPONENT_IN_USE", f".{gone}: {'; '.join(users[:4])}")
        changed = {o: n for o, n in kept.items() if o != n}
        if changed:
            self._rewrite(lambda text: self._other_fields(text, old["name"], changed), "$")
        old["rows"] = [{kept[f]: v for f, v in row.items() if f in kept} for row in old["rows"]]
        old |= {"fields": new, "grow": grow}
        if name != old["name"]:
            self.rename_component(old["name"], name, stored)
        return key

    def _free_component(self, name: str, stored: Iterable[str] = ()) -> None:
        """A component and a variable never have the same name, so that one can always tell what is meant."""
        single = {n for text in self.texts() for n in uses_in(text)[1]}
        if name in self.component_names() | self.variables().keys() | self.defined().keys() | set(stored) | single:
            raise DomainError("COMPONENT_NAME", name)

    def rename_component(self, old: str, new: str, stored: Iterable[str] = ()) -> str:
        new = key_name(new)
        own = self.component(old)
        assert own is not None
        if new == old:
            return new
        if not new[1].isalpha():
            raise DomainError("FLOW_KEY")
        self._free_component(new, stored)
        self._rewrite(lambda text: rename_key(text, old, new), "$")
        own["name"] = new
        return new

    def delete_component(self, key: str) -> None:
        if users := self.component_users(self.components[key]["name"]):
            raise DomainError("COMPONENT_IN_USE", "; ".join(users[:4]))
        del self.components[key]

    @staticmethod
    def _other_fields(text: str, name: str, names: Mapping[str, str]) -> str:
        text = unicodedata.normalize("NFC", text)
        for spot in sorted((s for s in spots(text) if s.component == name and s.field in names), key=lambda s: -s.at[0]):
            text = f"{text[: spot.at[0]]}{names[spot.field]}{text[spot.at[1] :]}"
        return text

    # -- where it is used ----------------------------------------------------------------------------------------------
    def texts(self) -> list[str]:
        """Every text of main and of the tables that can name something global."""
        out: list[str] = []

        def kept(text: str) -> str:
            out.append(text)
            return text

        self._rewrite(kept, "$")
        return out

    def component_users(self, name: str, field: str = "") -> list[str]:
        """Boxes, cells and entries that work with a component, or with one of its fields."""

        def uses(text: Any) -> bool:
            if not isinstance(text, str) or "$" not in text or name not in names_in(text):
                return False
            return not field or any(s.component == name and s.field == field for s in spots(text))

        out = []
        for tab in self.tabs.values():
            for n in tab["nodes"].values():
                texts = [*n.values(), *n.get("args", {}).values(), *n.get("outs", {}).values(), *(v for p in n.get("ports", []) for v in p.values())]
                whole = field and entry_of(n.get("row", "")) == name and any(uses(p) for p in self.row_places(n).values())
                if whole or any(uses(t) for t in texts):
                    out.append(f"{tab['name']} → {self.box_name('main', n) or n['kind']}")
        for key, table in self.tables.items():
            out += [self._place(key, cell) for cell, text in table["cells"].items() if uses(text)]
        for c in self.components.values():
            out += [f"{c['name']}[{row[c['fields'][0]]}]" for row in c["rows"] if any(uses(t) for t in row.values())]
        return out

    # -- entries ------------------------------------------------------------------------------------------------------
    def _entry(self, own: Mapping[str, Any], wanted: str) -> int | None:
        return next((i for i, row in enumerate(own["rows"]) if same_key(row[own["fields"][0]], wanted) or same_key(wanted, row[own["fields"][0]])), None)

    def add_entries(self, key: str, names: Iterable[str]) -> list[str]:
        """New keys at the end. One that is there already is refused, and then none is added."""
        own, made = self.components[key], []
        for name in map(entry_key, names):
            if self._entry(own, name) is not None:
                raise DomainError("COMPONENT_TWICE", name)
            if len(own["rows"]) >= ENTRIES_MOST:
                raise DomainError("COMPONENT_FULL", str(ENTRIES_MOST))
            own["rows"].append({own["fields"][0]: name})
            made.append(name)
        return made

    def set_entry(self, key: str, at: int, field: str, text: str) -> None:
        """Type into a field. Another key is followed wherever the entry is named directly."""
        own, text = self.components[key], text.strip()[:TEXT_MOST]
        row = own["rows"][at]
        if field != own["fields"][0]:
            if definition(text):
                raise DomainError("COMPONENT_VALUE", text[:40])
            row[field] = tidy(text)
            if not text:
                del row[field]
            return
        old, new = row[field], entry_key(text)
        if self._entry(own, new) not in (None, at):
            raise DomainError("COMPONENT_TWICE", new)
        row[field] = new

        def named(text: str) -> str:
            text = unicodedata.normalize("NFC", text)
            for spot in sorted((s for s in spots(text) if s.component == own["name"] and s.entry is not None and same_key(old, s.entry)), key=lambda s: -s.within[0]):
                text = f"{text[: spot.within[0]]}{key_text(new)}{text[spot.within[1] :]}"
            return text

        self._rewrite(named, "$")

    def drop_entries(self, key: str, at: Iterable[int]) -> None:
        gone = set(at)
        self.components[key]["rows"] = [row for i, row in enumerate(self.components[key]["rows"]) if i not in gone]

    def write_item(self, target: str, value: Value, book: Book) -> None:
        """An assignment to ``$farm[$id].food``. An entry with a new key is made only when the component allows it."""
        name, wanted, field = book.parts(target)
        own = book.component(name)
        if field not in own["fields"]:
            raise DomainError("COMPONENT_NO_FIELD", f"{name} .{field}")
        if field == own["fields"][0]:
            raise DomainError("COMPONENT_KEY", f"{name} .{field}")
        key = next(k for k, c in self.components.items() if c["name"] == name)
        try:
            at = book.entry(name, wanted)
        except DomainError as exc:
            if exc.code != "COMPONENT_ID" or not own["grow"]:  # a key that was misread must not make a new entry
                raise
            self.add_entries(key, [plain(wanted or 0.0)])
            at = len(own["rows"]) - 1
        self.components[key]["rows"][at][field] = plain(value)[:TEXT_MOST]

    # -- into a table -------------------------------------------------------------------------------------------------
    def export_cells(self, key: str, at: str, wanted: Sequence[int], with_key: bool, heads: bool, book: Book | None = None) -> dict[str, str]:
        """What stands in the cells from ``at`` on: one line for every entry, the fields in their order.

        The cells follow the component. With ``book`` they get the values of now instead."""
        own, (left, top) = self.components[key], split(at)
        fields = own["fields"] if with_key else own["fields"][1:]
        lines = [list(fields)] if heads else []
        for i in wanted:
            name = own["rows"][i][own["fields"][0]]
            texts = [f"{own['name']}[{key_text(name)}].{f}" for f in fields]
            if book is not None:
                texts = [plain(v) if (v := self._now(book, t)) is not None else "" for t in texts]
            lines.append(texts)
        if left + len(fields) > 60 or top + len(lines) - 1 > 500:
            raise DomainError("TABLE_SIZE", f"{len(fields)} × {len(lines)}")
        return {f"{column(left + c)}{top + r}": text for r, line in enumerate(lines) for c, text in enumerate(line)}

    @staticmethod
    def _now(book: Book, text: str) -> Value | None:
        try:
            return book.value(text)
        except DomainError:
            return None


# -- arrays of earlier versions ---------------------------------------------------------------------------------------------

def field_names(heads: Sequence[str]) -> list[str]:
    """Names of columns as fields: ``gold bars`` becomes ``gold_bars``."""
    out: list[str] = []
    for n, head in enumerate(heads, 1):
        name = "_".join(re.findall(r"\w+", unicodedata.normalize("NFC", head))).lower()[:36] or f"field_{n}"
        name = name if name[0].isalpha() and name not in ("sum", "min", "max") else f"f_{name}"
        base, again = name, 2
        while name in out:
            name, again = f"{base}_{again}", again + 1
        out.append(name)
    return out


def convert_arrays(program: Any) -> list[str]:
    """Every ``$store = @A1:@D10`` becomes a component, and its place in the table shows it. Returns the names that could not be converted."""
    tables, left_over = program.tables, []
    by_name = {t["name"].lower(): t for t in tables.values()}
    fields_of: dict[str, dict[str, str]] = {}
    grow = set(program.data.pop("grow", []))
    book = Book({}, tables)
    for table in list(tables.values()):
        for cell, text in list(table["cells"].items()):
            found = definition(text)
            m = AREA.fullmatch(found[1]) if found else None
            if found is None or m is None:
                continue
            try:
                home = by_name[(m[2] or table["name"]).lower()]
                (a, b), (c, d) = (column_index(m[3]), int(m[4])), (column_index(m[7]), int(m[8]))
                left, right, top, bottom = min(a, c), max(a, c), min(b, d), max(b, d)
                heads = [_shown(book, home, f"{column(x)}{top}") for x in range(left, right + 1)]
                lines = [line for line in range(top + 1, bottom + 1) if home["cells"].get(f"{column(left)}{line}", "").strip()]
                keys = [entry_key(_shown(book, home, f"{column(left)}{line}")) for line in lines]
                if right == left or (m[6] or "").lower() not in ("", home["name"].lower()) or any(same_key(k, o) for i, k in enumerate(keys) for o in keys[:i]):
                    raise DomainError("ARRAY_GONE")
            except (DomainError, KeyError):
                left_over.append(found[0])
                continue
            names = field_names(heads)

            rows = []
            for line, key in zip(lines, keys, strict=True):
                row = {names[0]: key}
                for x, name in enumerate(names[1:], left + 1):
                    if raw := home["cells"].get(f"{column(x)}{line}", ""):
                        row[name] = _with_table(raw, home["name"])
                rows.append(row)
            own = {"name": found[0], "fields": names, "rows": rows, "grow": found[0] in grow}
            program.components[program._new(program.components, "c")] = own
            fields_of[found[0]] = {" ".join(h.split()).casefold(): n for h, n in zip(heads, names, strict=True)}
            table["cells"][cell] = found[0]
            for line, key in zip(lines, keys, strict=True):
                for x, name in enumerate(names, left):
                    home["cells"][f"{column(x)}{line}"] = f"{found[0]}[{key_text(key)}].{name}"
    program._rewrite(lambda text: _new_way(text, fields_of), "$")
    return left_over


def _with_table(text: str, table: str) -> str:
    """Cells of the own table need its name when the text stands elsewhere."""

    def named(m: re.Match[str]) -> str:
        return m[0] if m[1] else f"@{table}@{m[2].upper()}{m[3]}"

    return "".join(p if p.startswith('"') else CELL.sub(named, p) for p in re.split(r'("[^"]*")', text))


def _shown(book: Book, table: Mapping[str, Any], cell: str) -> str:
    value = book.cell(table["name"].lower(), cell)
    return "" if value is None else plain(value)


def _new_way(text: str, fields: Mapping[str, Mapping[str, str]]) -> str:
    """``$store[$id, "food"]`` is ``$store[$id].food`` now. What was worked out, such as ``"team" & $n``, stays and is an error to be seen."""
    parts = re.compile(r'(\$[^\W\d]\w{0,39})(\s*\[(?:[^\[\]"#]|"[^"]*"|\$\w+\s*\[[^\[\]]*\]\.\w+)*?)\s*[,;]\s*"([^"]*)"\s*\]')

    def changed(m: re.Match[str]) -> str:
        field = fields.get(m[1].lower(), {}).get(" ".join(m[3].split()).casefold())
        return f"{m[1]}{m[2]}].{field}" if field else m[0]

    before = ""
    while before != text:  # one inside the other
        before, text = text, parts.sub(changed, text)
    return text


__all__ = ["Components", "convert_arrays", "entry_key", "entry_of", "item_of"]
