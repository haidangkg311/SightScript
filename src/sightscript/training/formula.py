# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Formulas of the owner: ``$food`` is a global variable, ``@B2`` the cell in column B, row 2, ``@store@B2`` that of another table.

Inside a function there are only its own names, written plainly: ``food``. See ``Scope``.

``$store[$id].food`` is a value of a component (``components.py``): the field ``food`` of the entry whose key is ``$id``. ``[1001]`` and
``[farm1]`` name an entry directly. ``COUNT($store)`` counts the entries.

``"team" & $n`` joins texts. ``+ - * / ( )``, ``SUM MIN MAX`` with ranges (``@B2:@B5``) and numbers such as 500K are understood. What is empty is
never taken for 0: a formula that needs it has no result and says why.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from ..domain.errors import DomainError

Value = float | str
UNITS = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}
KEY = re.compile(r"\$[^\W\d]\w{0,39}")
CONST = re.compile(r"-?\s*\$(\d+(?:\.\d+)?[KMBkmb]?)")  # $90: a number, and what is set to it alone is locked
LOCAL = re.compile(r"[^\W\d]\w{0,39}")
DEFINE = re.compile(r"(\$[^\W\d]\w{0,39})\s*=(?!=)\s*(\S.*)", re.S)  # typed into a cell: $level = @A1
CELL = re.compile(r"(?<!\w)@(?:(\w+)@)?([A-Za-z]{1,2})@?(\d{1,3})(?!\w)")  # @B2, @store@b2, and @B@2 as it was written before
_TOKEN = re.compile(
    r'\s*(?:(?P<text>"[^"]*")|(?P<const>\$\d+(?:\.\d+)?[KMBkmb]?(?!\w))|(?P<var>\$[^\W\d]\w*)|(?P<cell>(?<!\w)@(?:\w+@)?[A-Za-z]{1,2}@?\d{1,3}(?!\w))|(?P<number>\d+(?:\.\d+)?[KMBkmb]?(?!\w))|(?P<name>[^\W\d]\w*)|(?P<op>&&|\|\||==|!=|>=|<=|[-+*/(),;:\[\]&<>=≠≥≤.]))'
)
AREA = re.compile(rf"({CELL.pattern})\s*:\s*({CELL.pattern})")  # $store = @A1:@D10 made an array of it, before there were components
ITEM = re.compile(r"(\$[^\W\d]\w{0,39})\s*\[(.*)\]\s*\.\s*([^\W\d]\w{0,39})", re.S)  # $store[$id].food
ENTRY = re.compile(r"(\$[^\W\d]\w{0,39})\s*\[(.*)\]", re.S)  # $store[$id]
NAMES_MOST = 500
COMPARE = {"==": "=", "!=": "≠", ">=": "≥", "<=": "≤", "=": "=", "≠": "≠", "≥": "≥", "≤": "≤", ">": ">", "<": "<"}  # as it may be written: as it is kept
OPS: dict[str, Callable[[float, float], bool]] = {
    "=": lambda a, b: a == b, "≠": lambda a, b: a != b, ">": lambda a, b: a > b, "≥": lambda a, b: a >= b, "<": lambda a, b: a < b, "≤": lambda a, b: a <= b,
}  # fmt: skip


class FormulaError(DomainError):
    pass


def number(token: str) -> float | None:
    """A text that is nothing but one number: 5.2M, 1,234,567, -3."""
    token = token.strip().upper().rstrip(".,")
    if token.startswith("-"):
        positive = number(token[1:]) if not token.startswith("--") else None
        return None if positive is None else -positive
    unit = UNITS.get(token[-1:], 0)
    digits = token[:-1].strip() if unit else token
    if unit and re.fullmatch(r"\d{1,3}\.\d{1,3}", digits):  # 1.234M is a little more than one million
        value = float(digits)
    elif re.fullmatch(r"\d{1,3}(?:([.,])\d{3})(?:\1\d{3})*", digits):  # 1,234,567 and 1.234.567
        value = float(re.sub("[.,]", "", digits))
    elif re.fullmatch(r"\d+(?:[.,]\d{1,2})?", digits):
        value = float(digits.replace(",", "."))
    else:
        return None
    return round(value * (unit or 1), 2)


def plain(value: Value) -> str:
    if isinstance(value, str):
        return value
    return str(int(value)) if value == int(value) else f"{value:.2f}".rstrip("0").rstrip(".")


def key_name(text: str) -> str:
    """``$name`` as it is stored: with the sign and in small letters."""
    if re.match(r"\s*\$\d", text):
        raise FormulaError("CONSTANT_LEFT", text.strip()[:40])
    name = "$" + unicodedata.normalize("NFC", text.strip().lstrip("$")).lower()
    if not KEY.fullmatch(name):
        raise FormulaError("FLOW_KEY")
    return name


def local_name(text: str) -> str:
    """A name inside a function, written like in a program: ``mine_level``."""
    name = "_".join(unicodedata.normalize("NFC", text).split()).lower()
    if not LOCAL.fullmatch(name) or name in ("sum", "min", "max"):
        raise FormulaError("LOCAL_NAME", text.strip()[:40])
    return name


def locals_in(text: str) -> set[str]:
    """The names of a function that a formula uses. Quoted texts, numbers and SUM( are none."""
    text, out, place = unicodedata.normalize("NFC", text), set(), 0
    while m := _TOKEN.match(text, place):
        if m.lastgroup == "name" and not text[m.end() :].lstrip().startswith("("):
            out.add(m["name"].lower())
        place = m.end()
    return out


def rename_local(text: str, old: str, new: str) -> str:
    parts = re.split(r'("[^"]*")', text)
    return "".join(p if p.startswith('"') else re.sub(rf"(?<![\w$@]){re.escape(old)}(?!\w)", new, p, flags=re.I) for p in parts)


def tidy(text: str) -> str:
    """Cells written in one way: ``@a1`` and ``@A@1`` become ``@A1``. Quoted texts stay as they are."""
    parts = re.split(r'("[^"]*")', text)
    return "".join(p if p.startswith('"') else CELL.sub(lambda m: f"@{m[1] + '@' if m[1] else ''}{m[2].upper()}{m[3]}", p) for p in parts)


def definition(text: str) -> tuple[str, str] | None:
    """``$level = @A1`` in a cell: the variable, and what it stands for."""
    m = DEFINE.fullmatch(unicodedata.normalize("NFC", text).strip())
    return (m[1].lower(), m[2]) if m else None


def shift(text: str, cols: int, rows: int) -> str:
    """A formula that is copied to another cell: the cells it names move along, as in other spreadsheets."""

    def moved(m: re.Match[str]) -> str:
        c, line = column_index(m[2]) + cols, int(m[3]) + rows
        if c < 0 or line < 1:
            raise FormulaError("FORMULA_CELL", m[0])
        return f"@{m[1] + '@' if m[1] else ''}{column(c)}{line}"

    parts = re.split(r'("[^"]*")', text)
    return "".join(p if p.startswith('"') else CELL.sub(moved, p) for p in parts)


def expand(text: str) -> list[str]:
    """A list of names in short: ``id, team{1-3}_{men,level}``. Separated by commas, semicolons or lines."""
    parts, depth = [""], 0
    for c in text:
        depth += (c == "{") - (c == "}")
        if depth not in (0, 1):
            raise FormulaError("NAME_LIST", text.strip()[:40])
        if c in ",;\n\t" and not depth:
            parts.append("")
        else:
            parts[-1] += c
    if depth:
        raise FormulaError("NAME_LIST", text.strip()[:40])
    out: list[str] = []
    for part in parts:
        made = [""]
        for piece in re.split(r"(\{[^}]*\})", " ".join(part.split())):
            choices = [piece]
            if piece.startswith("{"):
                span = re.fullmatch(r"\{\s*(\d{1,6})\s*-\s*(\d{1,6})\s*\}", piece)
                if span:
                    first, last = int(span[1]), int(span[2])
                    if not first <= last < first + NAMES_MOST:
                        raise FormulaError("NAME_LIST", piece[:40])
                    choices = [str(n).zfill(len(span[1]) if span[1].startswith("0") else 0) for n in range(first, last + 1)]
                else:
                    choices = [c.strip() for c in re.split("[,;]", piece[1:-1])]
            if len(made) * len(choices) > NAMES_MOST:
                raise FormulaError("TABLE_SIZE", part.strip()[:40])
            made = [a + b for a in made for b in choices]
        out += [name for name in (m.strip() for m in made) if name]
    if wrong := next((n for n in out if is_formula(n) or '"' in n), ""):
        raise FormulaError("NAME_LIST", wrong[:40])
    small = [n.casefold() for n in out]
    if twice := next((n for n in out if small.count(n.casefold()) > 1), ""):
        raise FormulaError("COMPONENT_TWICE", twice[:40])
    return out


def constant(text: Any) -> float | None:
    """The number when a text is nothing but ``$90``."""
    m = CONST.fullmatch(text.strip()) if isinstance(text, str) else None
    value = number(m[1]) if m else None
    return -value if value is not None and text.strip().startswith("-") else value


def rename_key(text: str, old: str, new: str) -> str:
    """Another name for a global variable. Quoted texts stay as they are."""
    parts = re.split(r'("[^"]*")', unicodedata.normalize("NFC", text))
    return "".join(p if p.startswith('"') else re.sub(rf"{re.escape(old)}(?!\w)", lambda _m: new, p, flags=re.I) for p in parts)


def _tokens(text: str) -> list[tuple[str, str, int, int]]:
    """(kind, token, where it begins, where it ends), as far as the text can be read."""
    out, place = [], 0
    while m := _TOKEN.match(text, place):
        kind = m.lastgroup or ""
        out.append((kind, m[kind], m.start(kind), m.end(kind)))
        place = m.end()
    return out


def item_of(text: str) -> str:
    """The component a text means one value of, such as ``$store[$id].food``; empty when it is something else."""
    m = ITEM.fullmatch(unicodedata.normalize("NFC", text).strip())
    return m[1].lower() if m else ""


def entry_of(text: str) -> str:
    """The component a text means a whole entry of: ``$store[$id]``."""
    m = ENTRY.fullmatch(unicodedata.normalize("NFC", text).strip())
    return m[1].lower() if m else ""


def uses_in(text: str) -> tuple[set[str], set[str]]:
    """The names that a formula takes as a component, and those that it takes as one value."""
    tokens = [(t.upper() if k == "name" else t) for k, t, _a, _b in _tokens(unicodedata.normalize("NFC", text))]
    components: set[str] = set()
    single: set[str] = set()
    for i, token in enumerate(tokens):
        if KEY.fullmatch(token):
            whole = tokens[i + 1 : i + 2] == ["["] or tokens[max(i - 2, 0) : i] == ["COUNT", "("]
            (components if whole else single).add(token.lower())
    return components, single


@dataclass
class Spot:
    """One ``$store[…].food`` in a text."""

    component: str
    field: str  # empty when it is missing
    at: tuple[int, int]  # where the name of the field stands
    entry: str | None  # the key when it is written down, None when it is worked out
    within: tuple[int, int]  # what stands between the brackets


def spots(text: str) -> list[Spot]:
    tokens, out = _tokens(text), []
    for i, (kind, name, _a, _b) in enumerate(tokens):
        if kind != "var" or i + 1 >= len(tokens) or tokens[i + 1][1] != "[":
            continue
        depth, end = 0, 0
        for n in range(i + 1, len(tokens)):
            depth += (tokens[n][1] == "[") - (tokens[n][1] == "]") if tokens[n][0] == "op" else 0
            if not depth:
                end = n
                break
        if not end:
            continue
        inner, after = tokens[i + 2 : end], tokens[end + 1 : end + 3]
        entry = None
        if len(inner) == 1 and inner[0][0] in ("text", "number", "name"):
            entry = inner[0][1][1:-1] if inner[0][0] == "text" else inner[0][1]
        named = len(after) == 2 and after[0][1] == "." and after[1][0] == "name"
        out.append(Spot(name.lower(), after[1][1].lower() if named else "", (after[1][2], after[1][3]) if named else (0, 0), entry, (tokens[i + 1][3], tokens[end][2])))
    return out


def same_key(raw: str, wanted: Value) -> bool:
    """Whether an entry with the key ``raw`` is the wanted one. Capital letters do not matter, and 1,001 is 1001."""
    if isinstance(wanted, float):
        return number(raw) == wanted
    return " ".join(raw.split()).casefold() == " ".join(wanted.split()).casefold()


def key_text(raw: str) -> str:
    """A key as it is written between the brackets."""
    value = number(raw)
    if value is not None and plain(value) == raw and len(raw) <= 15 and value >= 0 or LOCAL.fullmatch(raw):
        return raw
    return f'"{raw}"'


def column(index: int) -> str:
    return chr(65 + index) if index < 26 else chr(64 + index // 26) + chr(65 + index % 26)


def column_index(letters: str) -> int:
    out = 0
    for c in letters.upper():
        out = out * 26 + ord(c) - 64
    return out - 1


def split(name: str) -> tuple[int, int]:
    """Column (from 0) and line of a cell name such as B2."""
    letters = name.rstrip("0123456789")
    return column_index(letters), int(name[len(letters) :])


def is_formula(text: str) -> bool:
    if text.lstrip().startswith("=") or KEY.search(text) or CELL.search(text):
        return True
    return bool(re.search(r"\$\d", text) and re.fullmatch(r"[\s\d.$KMBkmb+*/()-]+", text))  # $90 + 5, but not "costs $5"


def timed(text: str) -> str:
    """A field for seconds: there ``60 * 2`` can only be meant as a calculation, so it needs no "=" in front."""
    return f"={text}" if re.fullmatch(r"[\d\s.+*/()-]*\d[\d\s.+*/()-]*", text) and number(text) is None else text


def names_in(text: str) -> set[str]:
    return {m.lower() for m in KEY.findall(unicodedata.normalize("NFC", text))}


class Book:
    """Variables and tables as they are now. Cells are worked out once per book."""

    def __init__(self, variables: Mapping[str, Value], tables: Mapping[str, Mapping[str, Any]], components: Mapping[str, Mapping[str, Any]] | None = None) -> None:
        self.variables = variables
        self.components = {c["name"]: c for c in (components or {}).values()}
        self.tables = {t["name"].lower(): t for t in tables.values()}
        self._cells: dict[tuple[str, str], Value | None] = {}
        self._busy: list[tuple[str, str]] = []
        self.defined: dict[str, tuple[str, str, str]] = {}  # variables that a cell stands for: table, cell, what was typed
        for table, content in self.tables.items():
            for cell, text in content["cells"].items():
                if found := definition(text):
                    self.defined.setdefault(found[0], (table, cell, found[1]))

    def variable(self, name: str) -> Value | None:
        """A variable set in a cell is worked out anew each time; it never has an old value."""
        if name in self.components:
            raise FormulaError("COMPONENT_WHOLE", name)
        if name not in self.defined:
            return self.variables.get(name)
        table, _cell, text = self.defined[name]
        return self._once(("$", name), text, table, name)

    # -- components ----------------------------------------------------------------------------------------------------
    def component(self, name: str) -> Mapping[str, Any]:
        if name not in self.components:
            raise FormulaError("COMPONENT_NONE", name)
        return self.components[name]

    def rows(self, name: str) -> list[Value]:
        """The keys of all entries, in their order."""
        own = self.component(name)
        return [row[own["fields"][0]] if number(row[own["fields"][0]]) is None else number(row[own["fields"][0]]) for row in own["rows"]]  # type: ignore[misc]

    def entry(self, name: str, wanted: Value | None) -> int:
        """Which entry is meant. Nothing is guessed: one that is not there is an error."""
        own = self.component(name)
        if wanted is None:
            raise FormulaError("FORMULA_EMPTY", name)
        for i, row in enumerate(own["rows"]):
            if same_key(row[own["fields"][0]], wanted):
                return i
        raise FormulaError("COMPONENT_ID", f"{name}[{plain(wanted)}]")

    def item_value(self, name: str, wanted: Value | None, field: str) -> Value | None:
        own = self.component(name)
        if field not in own["fields"]:
            raise FormulaError("COMPONENT_NO_FIELD", f"{name} .{field}")
        at = self.entry(name, wanted)
        return self._once((name, f"{at}.{field}"), own["rows"][at].get(field, ""), "", f"{name}[{plain(wanted or 0.0)}].{field}")

    def count(self, name: str) -> float:
        return float(len(self.component(name)["rows"]))

    def parts(self, target: str) -> tuple[str, Value | None, str]:
        """The component, the key and the field that ``$store[$id].food`` means now."""
        parser = _Parser(self, target, "")
        kind, name = parser._next()
        parser.at += 1
        if kind != "var" or parser._next() != ("op", "["):
            raise FormulaError("FORMULA_TARGET", target[:40])
        wanted, field = parser._entry()
        if parser.at < len(parser.tokens):
            raise FormulaError("FORMULA_TARGET", target[:40])
        return name.lower(), wanted, field

    def _once(self, at: tuple[str, str], text: str, home: str, shown: str) -> Value | None:
        if at not in self._cells:
            if at in self._busy:
                raise FormulaError("FORMULA_CYCLE", shown)
            self._busy.append(at)
            try:
                self._cells[at] = self.value(text, home)
            finally:
                self._busy.pop()
        return self._cells[at]

    def local(self, name: str) -> Value | None:
        raise FormulaError("FORMULA_SYNTAX", name)  # only functions have such names

    def place(self, table: str, letters: str, line: int, home: str = "") -> tuple[str, str]:
        """The table and the cell a reference means. Without a name it is the own table, or the only one there is."""
        table = (table or home).lower() or (next(iter(self.tables)) if len(self.tables) == 1 else "")
        if not table and self.tables:
            raise FormulaError("FORMULA_TABLE")
        found = self.tables.get(table)
        if found is None or not (column_index(letters) < found["cols"] and 1 <= line <= found["rows"]):
            raise FormulaError("FORMULA_CELL", f"@{letters.upper()}{line}")
        return table, f"{letters.upper()}{line}"

    def cell(self, table: str, name: str) -> Value | None:
        text = self.tables[table]["cells"].get(name, "")
        if found := definition(text):
            return found[0][1:]  # it reads as the name, as it is shown, so that no sum counts the value twice
        if text.strip().lower() in self.components:
            return text.strip().lower()[1:]
        return self._once((table, name), text, table, f"@{name}")

    def value(self, text: str, home: str = "") -> Value | None:
        """What was typed into a cell or a field: a formula, a number or a text. None when it is empty."""
        text = unicodedata.normalize("NFC", text).strip()
        if not text:
            return None
        if is_formula(text):
            return _Parser(self, text.removeprefix("="), home).result()
        found = number(text)
        return text if found is None else found

    def amount(self, text: str) -> float:
        value = self.value(text)
        if value is None:
            raise FormulaError("FORMULA_EMPTY")
        if isinstance(value, str):
            raise FormulaError("FORMULA_TEXT", value[:40])
        return value

    def holds(self, left: str, op: str, right: str) -> tuple[bool, str]:
        """Whether a comparison is true, and what was compared."""
        a, b = self.value(left), self.value(right)
        if a is None or b is None:
            raise FormulaError("FORMULA_EMPTY", (left if a is None else right).strip()[:40])
        return self.compare(a, op, b)

    def test(self, text: str) -> tuple[bool, str]:
        """Whether a condition such as ``$a > $b && $a < $c || $d == 0`` is true, and what was compared."""
        return _Condition(self, unicodedata.normalize("NFC", text).strip().removeprefix("="), "").truth()

    @staticmethod
    def compare(a: Value, op: str, b: Value) -> tuple[bool, str]:
        shown = f"{plain(a)} {op} {plain(b)}"
        if isinstance(a, float) and isinstance(b, float):
            return OPS[op](a, b), shown
        if op not in ("=", "≠"):
            raise FormulaError("FORMULA_TEXT", shown[:60])
        same = " ".join(plain(a).split()).casefold() == " ".join(plain(b).split()).casefold()
        return same is (op == "="), shown


class Scope(Book):
    """The names of one call of a function. What is outside is reached only through its inputs and outputs."""

    def __init__(self, names: Mapping[str, Value]) -> None:
        super().__init__({}, {})
        self.names = names

    def variable(self, name: str) -> Value | None:
        raise FormulaError("LOCAL_ONLY", name)

    def place(self, table: str, letters: str, line: int, home: str = "") -> tuple[str, str]:
        raise FormulaError("LOCAL_ONLY", f"@{letters.upper()}{line}")

    def component(self, name: str) -> Mapping[str, Any]:
        raise FormulaError("LOCAL_ONLY", name)

    def local(self, name: str) -> Value | None:
        if name not in self.names:
            raise FormulaError("FORMULA_EMPTY", name)
        return self.names[name]

    def value(self, text: str, home: str = "") -> Value | None:
        text = unicodedata.normalize("NFC", text).strip()
        if not text:
            return None
        found = number(text)
        return found if found is not None else _Parser(self, text.removeprefix("="), home).result()


class _AnyName(Scope):
    def __init__(self) -> None:
        super().__init__({})

    def local(self, name: str) -> Value | None:
        return 1.0


class _Anything(Book):
    """Every variable and cell is there: only the way a formula is written is examined."""

    def __init__(self) -> None:
        super().__init__({}, {})

    def variable(self, name: str) -> Value | None:
        return 1.0

    def place(self, table: str, letters: str, line: int, home: str = "") -> tuple[str, str]:
        return table, f"{letters.upper()}{line}"

    def cell(self, table: str, name: str) -> Value | None:
        return 1.0

    def item_value(self, name: str, wanted: Value | None, field: str) -> Value | None:
        return 1.0

    def count(self, name: str) -> float:
        return 1.0


def check(text: str, inside: bool = False) -> None:
    """Refuse what is not written as a formula should be. ``inside``: in a function."""
    if re.match(r"\s*\$\d\w*\s*=(?!=)", text):
        raise FormulaError("CONSTANT_LEFT", text.strip()[:40])
    try:
        (_AnyName() if inside else _Anything()).value(text)
    except FormulaError as exc:
        if exc.code not in ("FORMULA_ZERO", "FORMULA_TEXT"):
            raise


def check_condition(text: str, inside: bool = False) -> None:
    """Like ``check`` for a condition. Every part is looked at, also those that a run would not need."""
    try:
        _Condition(_AnyName() if inside else _Anything(), unicodedata.normalize("NFC", text).strip().removeprefix("="), "", whole=True).truth()
    except FormulaError as exc:
        if exc.code not in ("FORMULA_ZERO", "FORMULA_TEXT"):
            raise


def target_of(text: str) -> str:
    """Where a value can be written: a variable or one cell. Returned as it is stored."""
    text = text.strip()
    if text.startswith("@"):
        if not CELL.fullmatch(text):
            raise FormulaError("FORMULA_TARGET", text[:40])
        return tidy(text)
    if "[" in text:
        name, _wanted, field = _Anything().parts(text)
        m = ITEM.fullmatch(unicodedata.normalize("NFC", text))
        if m is None:
            raise FormulaError("FORMULA_TARGET", text[:40])
        return f"{name}[{tidy(m[2].strip())}].{field}"
    return key_name(text)


def entry_target(text: str) -> str:
    """A whole entry of a component, ``$store[$id]``, as it is stored."""
    text = text.strip()
    if not entry_of(text):
        raise FormulaError("ROW_TARGET", text[:40])
    try:
        return target_of(f"{text}.x")[: -len(".x")]
    except FormulaError as exc:
        raise FormulaError("ROW_TARGET", text[:40]) from exc


class _Parser:
    def __init__(self, book: Book, text: str, home: str) -> None:
        self.book, self.home, self.at = book, home, 0
        self.tokens: list[tuple[str, str]] = []
        place = 0
        while text[place:].strip():
            m = _TOKEN.match(text, place)
            if m is None or m.lastgroup is None:
                raise FormulaError("FORMULA_SYNTAX", text[place:].strip()[:20])
            kind, token = m.lastgroup, m.group(m.lastgroup)
            self.tokens.append(("number", token[1:]) if kind == "const" else (kind, token))
            place = m.end()

    def _next(self) -> tuple[str, str]:
        return self.tokens[self.at] if self.at < len(self.tokens) else ("", "")

    def _take(self, *ops: str) -> str:
        kind, text = self._next()
        if kind == "op" and text in ops:
            self.at += 1
            return text
        return ""

    def _need(self, *ops: str) -> str:
        got = self._take(*ops)
        if not got:
            raise FormulaError("FORMULA_SYNTAX", self._next()[1])
        return got

    def result(self) -> Value | None:
        out = self._joined()
        if self.at < len(self.tokens):
            raise FormulaError("FORMULA_SYNTAX", self._next()[1])
        return round(out, 6) if isinstance(out, float) else out

    def _joined(self) -> Value | None:
        """One value, or several made into one text with &."""
        parts = [self._part()]
        while self._take("&"):
            parts.append(self._part())
        if len(parts) == 1:
            return parts[0]
        if any(p is None for p in parts):
            raise FormulaError("FORMULA_EMPTY", "&")
        return "".join(plain(p) for p in parts if p is not None)

    def _part(self) -> Value | None:
        at, kind = self.at, self._next()[0]
        after = self.tokens[at + 1] if at + 1 < len(self.tokens) else ("", "")
        if kind in ("text", "number", "cell", "var") or kind == "name" and after != ("op", "("):
            value = self._atom()
            if self._next() == ("", "") or self._next()[0] == "op" and self._next()[1] not in ("+", "-", "*", "/", "(", "["):
                return value  # alone it may be a text, or empty
            self.at = at
        return self._sum()

    @staticmethod
    def _amount(value: Value | None, name: str) -> float:
        if value is None:
            raise FormulaError("FORMULA_EMPTY", name)
        if isinstance(value, str):
            raise FormulaError("FORMULA_TEXT", value[:40])
        return value

    def _sum(self) -> float:
        out = self._product()
        while op := self._take("+", "-"):
            other = self._product()
            out = out + other if op == "+" else out - other
        return out

    def _product(self) -> float:
        out = self._factor()
        while op := self._take("*", "/"):
            other = self._factor()
            if op == "/" and other == 0:
                raise FormulaError("FORMULA_ZERO")
            out = out * other if op == "*" else out / other
        return out

    def _factor(self) -> float:
        if self._take("-"):
            return -self._factor()
        if self._take("("):
            out = self._sum()
            self._need(")")
            return out
        kind, text = self._next()
        after = self.tokens[self.at + 1] if self.at + 1 < len(self.tokens) else ("", "")
        if kind == "name" and after == ("op", "("):
            return self._function(text.upper())
        return self._amount(self._atom(), text)

    def _atom(self) -> Value | None:
        kind, text = self._next()
        self.at += 1
        if kind == "number":
            return number(text)
        if kind == "text":
            return text[1:-1]
        if kind == "var":
            if self._next() == ("op", "["):
                return self.book.item_value(text.lower(), *self._entry())
            return self.book.variable(text.lower())
        if kind == "cell":
            return self.book.cell(*self._place(text))
        if kind == "name":
            return self.book.local(text.lower())
        raise FormulaError("FORMULA_SYNTAX", text)

    def _place(self, text: str) -> tuple[str, str]:
        m = CELL.fullmatch(text)
        assert m is not None
        return self.book.place(m[1] or "", m[2], int(m[3]), self.home)

    def _entry(self) -> tuple[Value | None, str]:
        """``[$id].food``: the key of an entry, and a field. A plain word between the brackets is the key itself."""
        self._need("[")
        kind, word = self._next()
        after = self.tokens[self.at + 1] if self.at + 1 < len(self.tokens) else ("", "")
        if kind == "name" and after == ("op", "]"):
            self.at += 1
            wanted: Value | None = word
        elif (kind, word) == ("op", "]"):
            raise FormulaError("COMPONENT_NO_ID", "[]")
        else:
            wanted = self._joined()
        if self._next()[1] in (",", ";"):
            raise FormulaError("COMPONENT_OLD")
        self._need("]")
        if not self._take("."):
            raise FormulaError("COMPONENT_FIELD")
        kind, field = self._next()
        if kind != "name":
            raise FormulaError("COMPONENT_FIELD", field)
        self.at += 1
        return wanted, field.lower()

    def _function(self, name: str) -> float:
        if name == "COUNT":
            self.at += 1
            self._need("(")
            kind, text = self._next()
            if kind != "var":
                raise FormulaError("FORMULA_SYNTAX", text or name)
            self.at += 1
            self._need(")")
            return self.book.count(text.lower())
        if name not in ("SUM", "MIN", "MAX"):
            raise FormulaError("FORMULA_SYNTAX", name)
        self.at += 1
        self._need("(")
        found: list[float] = []
        while True:
            after = self.tokens[self.at + 1] if self.at + 1 < len(self.tokens) else ("", "")
            if self._next()[0] == "cell" and after == ("op", ":"):
                found += self._range()
            else:
                found.append(self._sum())
            if self._need(",", ";", ")") == ")":
                break
        if not found:
            raise FormulaError("FORMULA_EMPTY", name)
        return {"SUM": sum, "MIN": min, "MAX": max}[name](found)  # type: ignore[operator, no-any-return]

    def _range(self) -> list[float]:
        """The numbers in a block of cells; empty cells and texts do not count."""
        first = self._next()[1]
        self.at += 2
        kind, last = self._next()
        if kind != "cell":
            raise FormulaError("FORMULA_SYNTAX", last)
        self.at += 1
        a, b = CELL.fullmatch(first), CELL.fullmatch(last)
        assert a is not None and b is not None
        table = self._place(first)[0]
        if self.book.place(b[1] or "", b[2], int(b[3]), table)[0] != table:
            raise FormulaError("FORMULA_CELL", last)
        cols, rows = sorted((column_index(a[2]), column_index(b[2]))), sorted((int(a[3]), int(b[3])))
        values = [self.book.cell(table, f"{column(c)}{r}") for r in range(rows[0], rows[1] + 1) for c in range(cols[0], cols[1] + 1)]
        return [v for v in values if isinstance(v, float)]


class _Condition(_Parser):
    """Comparisons joined with && and ||; && binds closer. What cannot change the result any more is not worked out, as in a program."""

    def __init__(self, book: Book, text: str, home: str, whole: bool = False) -> None:
        super().__init__(book, text, home)
        self.whole = whole  # only examine how it is written
        self.shown: list[str] = []

    def truth(self) -> tuple[bool, str]:
        if not self.tokens:
            raise FormulaError("CONDITION_FORM", "")
        out = self._either()
        if self.at < len(self.tokens):
            raise FormulaError("CONDITION_FORM", self._next()[1])
        return out, "; ".join(self.shown)

    def _pass_over(self, *ends: str) -> None:
        """Leave out what follows, up to one of ``ends`` or the bracket that closes this part."""
        depth = 0
        while self.at < len(self.tokens):
            kind, text = self.tokens[self.at]
            if kind == "op":
                if not depth and text in (*ends, ")"):
                    return
                depth += (text == "(") - (text == ")")
            self.at += 1

    def _either(self) -> bool:
        out = self._both()
        while self._take("||"):
            if out and not self.whole:
                self._pass_over()
            else:
                out = self._both() or out
        return out

    def _both(self) -> bool:
        out = self._one()
        while self._take("&&"):
            if not out and not self.whole:
                self._pass_over("||")
            else:
                out = self._one() and out
        return out

    def _is_group(self) -> bool:
        """Whether the bracket here holds comparisons, and not a part of a sum."""
        depth = 0
        for kind, text in self.tokens[self.at :]:
            if kind == "op":
                depth += (text == "(") - (text == ")")
                if text in COMPARE or text in ("&&", "||"):
                    return True
                if not depth:
                    return False
        return False

    def _one(self) -> bool:
        if self._next() == ("op", "(") and self._is_group():
            self._need("(")
            out = self._either()
            self._need(")")
            return out
        left_at, left = self.at, self._joined()
        op = self._take(*COMPARE)
        if not op:
            raise FormulaError("CONDITION_FORM", self._next()[1] or self.tokens[left_at][1])
        right_at, right = self.at, self._joined()
        if self._next()[1] in COMPARE:  # 1 < a < 5 says something else in a program
            raise FormulaError("CONDITION_FORM", self._next()[1])
        if self.whole:
            return True
        if left is None or right is None:
            raise FormulaError("FORMULA_EMPTY", self.tokens[left_at if left is None else right_at][1])
        out, shown = Book.compare(left, COMPARE[op], right)
        self.shown.append(shown)
        return out
