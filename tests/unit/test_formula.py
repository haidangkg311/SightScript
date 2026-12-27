# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Formulas and global variables of the owner."""

import pytest

from sightscript.training import formula

pytestmark = pytest.mark.vplan("V24")


STORE = {"c1": {"name": "$store", "grow": False, "fields": ["id", "food", "wood"], "rows": [
    {"id": "1001", "food": "5.2M", "wood": "800K"}, {"id": "1002", "food": "100K"}, {"id": "Farm b", "food": "=2*3", "wood": "$n + 1"}]}}  # fmt: skip


def book(cells=None, variables=None, **more):
    tables = {"t1": {"name": "Kho", "cols": 5, "rows": 6, "cells": cells or {}}}
    return formula.Book(variables or {}, tables | more, STORE)


def test_values_and_arithmetic():
    b = book({"B2": "$food", "C2": "100K", "D2": "=@B2+@C2", "A1": "Food 1", "B5": "SUM(@B2:@D4)"}, {"$food": 5_200_000.0, "$id": "Farm 01"})
    for text, value in {"5.2M": 5_200_000, "1,234": 1234, "-3": -3, "$food": 5_200_000, "$FOOD - 200K": 5_000_000, "@D2": 5_300_000, "@kho@d2 * 2": 10_600_000,
                        "MIN($food, @C2; 7M)": 100_000, "MAX(@A1:@C2)": 5_200_000, "=(1+2)*3/4": 2.25, "-(2+$food)": -5_200_002, "@B5": 10_600_000,
                        "Farm 01": "Farm 01", "$id": "Farm 01", "Level 7": "Level 7", "": None, "@E6": None, "$none": None}.items():  # fmt: skip
        assert b.value(text) == value, text


@pytest.mark.parametrize(
    ("text", "code"),
    [("$none + 1", "FORMULA_EMPTY"), ("$id * 2", "FORMULA_TEXT"), ("$food / (1-1)", "FORMULA_ZERO"), ("@Z2", "FORMULA_CELL"), ("@A9 + 1", "FORMULA_CELL"),
     ("=1 +", "FORMULA_SYNTAX"), ("$food food", "FORMULA_SYNTAX"), ("=(1+2", "FORMULA_SYNTAX"), ("SQRT($food)", "FORMULA_SYNTAX"), ("@A1", "FORMULA_CYCLE"), ("SUM(@B3:@B4)", "FORMULA_EMPTY")],
)  # fmt: skip
def test_errors_are_named(text, code):
    b = book({"A1": "@A2", "A2": "@A1 + 1"}, {"$id": "x", "$food": 4.0})
    with pytest.raises(formula.FormulaError) as error:
        b.value(text)
    assert error.value.code == code


def test_comparisons():
    b = book({"B2": "3"}, {"$id": 1001.0, "$name": "Farm  A"})
    assert b.holds("$id", "=", "1001") == (True, "1001 = 1001") and b.holds("$id", "≠", "1002")[0] and b.holds("@B2", "<", "$id")[0]
    assert b.holds("$name", "=", "farm a")[0] and not b.holds("$name", "=", "farm b")[0] and not b.holds("$name", "=", "5")[0]
    for left, op, code in (("$gone", "≠", "FORMULA_EMPTY"), ("$name", ">", "FORMULA_TEXT")):  # neither yes nor no
        with pytest.raises(formula.FormulaError) as error:
            b.holds(left, op, "5")
        assert error.value.code == code


def test_two_tables_need_a_name_outside():
    b = book({"A1": "1"}, None, t2={"name": "Two", "cols": 2, "rows": 2, "cells": {"A1": "2", "B1": "@A1", "B2": "SUM(@kho@A1:@A2)"}})
    assert b.value("@two@B1") == 2 and b.value("@two@B2") == 1
    with pytest.raises(formula.FormulaError, match="FORMULA_TABLE"):
        b.value("@A1")


def test_cells_are_written_short_in_any_case_and_the_old_way_is_understood():
    b = book({"A1": "4", "B2": "@a1 + @A@1", "C1": "me@a1.com"})
    assert [b.value(x) for x in ("@A1", "@a1", "@a@1", "@KHO@a1", "@kho@A@1", "@b2", "SUM(@a1:@B2)")] == [4, 4, 4, 4, 4, 8, 12]
    assert b.value("@c1") == "me@a1.com"  # an address is no formula
    assert formula.tidy('@a@1 + @Kho@b2 - "@a@1"') == '@A1 + @Kho@B2 - "@a@1"' and formula.tidy("me@a@1") == "me@a@1" and formula.target_of(" @b@2 ") == "@B2"
    for wrong in ("@a 1", "@1a", "@abc1", "@a1b"):
        with pytest.raises(formula.FormulaError):
            formula.check(f"={wrong} + 1")


def test_a_component_is_read_by_key_and_field():
    b = book({"A1": "$store", "B1": "$store[1001].food"}, {"$id": 1002.0, "$text": "1001", "$n": 3.0, "$who": "FARM  b"})
    for text, value in {"$store[$id].food": 100_000, "$STORE[$text].FOOD": 5_200_000, "$store[1001].wood": 800_000, "$store[$who].id": "Farm b", '$store["farm b"].wood + 1': 5, "$store[$id].wood": None,
                        "COUNT($store)": 3, "count( $Store ) * 2": 6, "$store[$store[1001].id].food / 2": 2_600_000, "@A1": "store", "@B1 * 2": 10_400_000, "$store[1001].id": 1001,
                        '$store[$id - 1].food & "x"': "5200000x", "SUM(@A1:@B1)": 5_200_000}.items():  # fmt: skip
        assert b.value(text) == value, text
    for text, code in {"$store[7].food": "COMPONENT_ID", "$store[farm1].food": "COMPONENT_ID", "$store[$id].gold": "COMPONENT_NO_FIELD", "$store[$gone].food": "FORMULA_EMPTY", "$store[$id].wood + 1": "FORMULA_EMPTY",
                       "$store + 1": "COMPONENT_WHOLE", "$store": "COMPONENT_WHOLE", "$id[1].x": "COMPONENT_NONE", "COUNT($id)": "COMPONENT_NONE", "$store[$id]": "COMPONENT_FIELD", "$store[$id].": "COMPONENT_FIELD",
                       "$store[].food": "COMPONENT_NO_ID", '$store[$id, "food"]': "COMPONENT_OLD", "$store[$id": "FORMULA_SYNTAX", "=COUNT(3)": "FORMULA_SYNTAX"}.items():  # fmt: skip
        with pytest.raises(formula.FormulaError, match=code):
            b.value(text)
    assert formula.target_of(" $Store[ @e@2 ] . Food ") == "$store[@E2].food" and formula.item_of("$store[1].a") == "$store" and not formula.item_of("$store") and not formula.item_of("$store[1]")
    for wrong in ("$store[1].a + $store[2].a", "$store[1]", "$store[].a", '$store[1, "a"]'):
        with pytest.raises(formula.FormulaError):
            formula.target_of(wrong)
    assert formula.uses_in("$a[$b].x + COUNT($c) + $d + SUM($e)") == ({"$a", "$c"}, {"$b", "$d", "$e"})
    with pytest.raises(formula.FormulaError, match="LOCAL_ONLY"):
        formula.check("$store[1].food", inside=True)
    assert [(x.component, x.field, x.entry) for x in formula.spots('$a[$b[1].x].y + $c["f 1"].z & "$d[1].q" + $e[2]')] == [("$a", "y", None), ("$b", "x", "1"), ("$c", "z", "f 1"), ("$e", "", "2")]
    assert [formula.key_text(k) for k in ("1001", "farm1", "farm 1", "007", "1.5M", "12345678901234567", "-3")] == ["1001", "farm1", '"farm 1"', '"007"', '"1.5M"', '"12345678901234567"', '"-3"']
    assert formula.same_key("12345678901234567", "12345678901234567") and formula.same_key("007", "007") and formula.same_key("1,001", 1001.0) and not formula.same_key("a", 1.0)


def test_texts_are_joined_and_formulas_move_along():
    b = book({"B2": "5.2M"}, {"$id": 1001.0, "$n": 2.0, "$who": "Farm"})
    for text, value in {'"a" & "b" & $n': "ab2", '$who & " " & 1 + 1': "Farm 2", '="x" & @b2': "x5200000", '"a" & "b"': '"a" & "b"', '$who': "Farm"}.items():
        assert b.value(text) == value, text
    for text in ('$who & $none', '$who &', '& $who', '$who "x"'):
        with pytest.raises(formula.FormulaError):
            b.value(text)
    assert formula.Scope({"n": 3.0}).value('"team" & n') == "team3" and formula.locals_in('"team" & n') == {"n"}
    formula.check('"team" & n', inside=True)
    assert formula.shift('@A1 + SUM(@b2:@Kho@C3) & "@A1"', 1, 2) == '@B3 + SUM(@C4:@Kho@D5) & "@A1"' and formula.shift("$x = @A1:@B2", 0, 1) == "$x = @A2:@B3"
    with pytest.raises(formula.FormulaError, match="FORMULA_CELL"):
        formula.shift("@A2 + @B1", 0, -1)


def test_names_in_short():
    for text, names in {"id, a b ,, c": ["id", "a b", "c"], "x{1-3}": ["x1", "x2", "x3"], "t{1-2}_{men, level}": ["t1_men", "t1_level", "t2_men", "t2_level"], "f{08-10}\n9; 7\t5": ["f08", "f09", "f10", "9", "7", "5"], " ": []}.items():
        assert formula.expand(text) == names, text
    for text, code in {"a{1-": "NAME_LIST", "a}": "NAME_LIST", "a{b{c}}": "NAME_LIST", "a{3-1}": "NAME_LIST", "a, A": "COMPONENT_TWICE", "a{1-400}{1-2}": "TABLE_SIZE", "a{1-900}": "NAME_LIST", "$a": "NAME_LIST"}.items():
        with pytest.raises(formula.FormulaError, match=code):
            formula.expand(text)
    assert formula.entry_target(" $Store[ $id ]") == "$store[$id]" and formula.entry_of("$store[$id]") == "$store"
    for text in ("$store", "$store[$id].a", "$store[]", "@A1"):
        with pytest.raises(formula.FormulaError, match="ROW_TARGET"):
            formula.entry_target(text)


def test_conditions_like_in_a_program():
    b = book({}, {"$a": 5.0, "$b": 3.0, "$c": 9.0, "$t": "Farm"})
    for text, truth in {"$a > $b && $a < $c || $a > $b && $a != $b": True, "$a > 5 || $a == 5": True, "$a >= 6 || $a <= 4": False, "$a > 9 && $b > 1 || $c == 9": True, "$a > 9 && ($b > 1 || $c == 9)": False,
                        "($a + 1) * 2 > 11": True, "(($a + 1) > 3) && ($a = 5)": True, "($a > 1)": True, '$t == "farm"': True, '$t & 1 != "farm1"': False, "$store[1002].food ≥ 100K": True, "3 > 2": True,
                        "$a ≠ $b && $a ≤ 5": True, "$a > 1 || $gone > 1": True, "$a > 9 && $gone / 0 > (1 + 2)": False, "($a > 9 && ($gone > 1 || $gone < 3)) || $b == 3": True, "COUNT($store) == 3": True}.items():  # fmt: skip
        assert b.test(text)[0] is truth, text
        formula.check_condition(text)
    assert b.test("$a > $b && $a < $c")[1] == "5 > 3; 5 < 9"
    for text, code in {"$gone > 1": "FORMULA_EMPTY", "$a < 9 && $gone > 1": "FORMULA_EMPTY", '$t > 1': "FORMULA_TEXT"}.items():
        with pytest.raises(formula.FormulaError, match=code):
            b.test(text)
        formula.check_condition(text)  # well written
    for text in ("", "$a", "$a > 1 &&", "$a > 1 && $b", "1 < $a < 9", "($a > 1", "$a > 1)", "$a => 1", "$a > 1 & $b > 1", "$a > > 1", "$a > 1 || ($b", "&& $a > 1", "$a >", "$a > 1 $b < 2"):
        with pytest.raises(formula.FormulaError):
            formula.check_condition(text)
        with pytest.raises(formula.FormulaError):
            b.test(text) if text != "$a > 1 || ($b" else formula.check_condition(text)
    formula.check_condition("a > b || a == 2", inside=True)
    with pytest.raises(formula.FormulaError, match="LOCAL_ONLY"):
        formula.check_condition("a > 1 || $b > 1", inside=True)
    assert formula.Scope({"a": 2.0}).test("a > 1 && a < 3")[0] and formula.locals_in("a > b && c || d") == {"a", "b", "c", "d"} and formula.rename_local('a > b && a == "a"', "a", "x") == 'x > b && x == "a"'


def test_numbers_that_are_written_as_constants():
    b = book({"A1": "$90", "B1": "$c = $1.5M"}, {"$a": 1.0})
    for text, value in {"$90": 90, " $90 ": 90, "$a + $90": 91, "@A1 + $c": 1_500_090, "$90 + 1": 91, "-$5": -5, "($2 + 3) * $2": 10, "costs $5": "costs $5", "$5 pack": "$5 pack"}.items():
        assert b.value(text) == value, text
    assert [formula.constant(t) for t in ("$90", " -$5K", "90", "$90 + 1", "$a", "", None, "$9x")] == [90, -5000, None, None, None, None, None, None]
    for text in ("$90", "$90 = 5", "$90[1, 2]"):
        with pytest.raises(formula.FormulaError):
            formula.target_of(text)
    with pytest.raises(formula.FormulaError, match="CONSTANT_LEFT"):
        formula.check("$90 = 5")
    with pytest.raises(formula.FormulaError, match="CONSTANT_LEFT"):
        formula.key_name("$90")
    formula.check("a + $90", inside=True)
    formula.check_condition("$a == $90")
    assert formula.Scope({"a": 1.0}).value("a + $90") == 91 and formula.names_in("$90 + $a") == {"$a"} and formula.locals_in("a + $9K") == {"a"}
    assert formula.rename_key('$id + $ID2 + "$id" + $Id', "$id", "$x") == '$x + $ID2 + "$id" + $x'
