"""Drawn exercise surfaces (exercises.py): what is on the paper is read back from the
drawing primitives and compared with independent arithmetic."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RENDER = ROOT / "plugin" / "skills" / "at-unterrichtsplanung" / "scripts"
sys.path.insert(0, str(RENDER))

import exercises  # noqa: E402
from visuals import MM, build_drawing  # noqa: E402

CELL = 5 * MM


def draw(block, width=460.0):
    d = build_drawing(block, width)
    assert d.error is None, d.error
    assert d.width <= width + 6 and d.alt
    return d


def texts(d):
    return [p for p in d.items if p[0] == "text"]


def rows_of(block):
    """The characters written into the squared grid, as {row: (first column, string)}."""
    d = draw(block)
    vertical = [p[1] for p in d.items if p[0] == "line" and p[1] == p[3] and p[4] > p[2]]
    top = min(p[2] for p in d.items if p[0] == "line" and p[1] == p[3] and p[4] > p[2])
    left = min(vertical)
    cells = {}
    for p in texts(d):
        col = round((p[1] + p[3] / 2 - left) / CELL - 0.5)
        row = math.floor((p[2] + p[4] / 2 - top) / CELL)
        cells[row, col] = p[5]
    out = {}
    for row in sorted({r for r, _ in cells}):
        cols = sorted(c for r, c in cells if r == row)
        out[row] = (cols[0], cols[-1], "".join(cells[row, c] for c in cols))
    return list(out.values())


def one(op, zahlen, solved=True):
    return {"type": "schriftlich", "spalten": 1,
            "aufgaben": [{"operation": op, "zahlen": zahlen, "loesung": solved}]}


def test_addition_and_subtraction_are_right_aligned():
    a, b, total = rows_of(one("+", [4587, 2648]))
    assert (a[2], b[2], total[2]) == ("4587", "+2648", "7235")
    assert a[1] == b[1] == total[1]
    assert [r[2] for r in rows_of(one("+", [4587, 2648], False))] == ["4587", "+2648"]
    assert rows_of(one("-", [8000, 637]))[-1][2] == "7363"


@pytest.mark.parametrize("a,b", [(473, 26), (805, 307), (92, 8), (4736, 59)])
def test_multiplication_partial_products_start_under_the_first_factor(a, b):
    rows = rows_of(one("·", [a, b]))
    head, *partials, total = rows
    assert head[2] == f"{a}·{b}" and int(total[2]) == a * b
    units_of_multiplier = head[1]
    if len(str(b)) == 1:
        assert total[1] == units_of_multiplier
    else:
        assert [int(p[2]) for p in partials] == [a * int(d) for d in str(b)]
        first_factor = units_of_multiplier - len(str(b)) - 1
        assert [p[1] for p in partials] == [first_factor + i for i in range(len(str(b)))]
        assert total[1] == partials[-1][1]


@pytest.mark.parametrize("a,b", [(7384, 4), (1205, 5), (999, 8), (4000, 25), (103, 3)])
def test_division_short_form(a, b):
    head, *rest = rows_of(one(":", [a, b]))
    assert head[2] == f"{a}:{b}={a // b}"
    # replay the printed remainders: each row is (previous remainder, next digit)
    digits = str(a)
    start = len(digits) - len(rest) + 1
    current = int(digits[:start])
    for i, (_, _, shown) in enumerate(rest):
        remainder = current % b
        if start + i < len(digits):
            assert shown == f"{remainder}{digits[start + i]}"
            current = remainder * 10 + int(digits[start + i])
        else:
            assert shown == str(remainder) == str(a % b)


def test_clock_hands():
    d = draw({"type": "uhr", "uhren": [{"zeit": "7:30"}], "beschriftung": "linie"})
    hands = [p for p in d.items if p[0] == "line" and p[5] in (3.8, 2.0)]
    assert len(hands) == 2
    angle = {p[5]: math.degrees(math.atan2(p[3] - p[1], p[2] - p[4])) % 360 for p in hands}
    assert angle[2.0] == pytest.approx(180) and angle[3.8] == pytest.approx(225)
    length = {p[5]: math.hypot(p[3] - p[1], p[4] - p[2]) for p in hands}
    assert length[3.8] < length[2.0]
    assert "7:30" not in d.alt and not any("7:30" in p[5] for p in texts(d))


def test_clock_without_hands_prints_the_time():
    d = draw({"type": "uhr", "uhren": [{"zeit": "7:30"}], "zeiger": False})
    assert not [p for p in d.items if p[0] == "line" and p[5] in (3.8, 2.0)]
    assert any(p[5] == "7:30 Uhr" for p in texts(d))


def test_number_wall_blanks_and_brick_size():
    d = draw({"type": "zahlenmauer", "mauern": [[[3, None, 4], [None, None], [None]]] * 4,
              "spalten": 3})
    bricks = [p for p in d.items if p[0] == "rect"]
    assert len(bricks) == 24 and all(p[3] >= 12 * MM and p[4] >= 9 * MM for p in bricks)
    assert sorted(p[5] for p in texts(d) if p[5].isdigit()) == ["3"] * 4 + ["4"] * 4


def test_word_grid_cells_are_large_enough():
    d = draw({"type": "wortgitter", "gitter": ["IGEL"] * 4,
              "markiert": [{"von": [0, 0], "bis": [0, 3]}]})
    letters = [p for p in texts(d)]
    assert len(letters) == 16
    assert letters[1][1] - letters[0][1] >= 7 * MM - 1
    assert [p for p in d.items if p[0] == "polygon"]


@pytest.mark.parametrize("block", [
    {"type": "zahlenmauer", "mauern": [[[1, 2], [3, 4]]]},
    {"type": "zahlenmauer", "mauern": []},
    {"type": "rechendreieck", "dreiecke": [{"innen": [1, 2], "aussen": [1, 2, 3]}]},
    {"type": "uhr", "uhren": [{"zeit": "25:00"}]},
    {"type": "schriftlich", "aufgaben": [{"operation": "-", "zahlen": [1, 2]}]},
    {"type": "schriftlich", "aufgaben": [{"operation": ":", "zahlen": [1, 0]}]},
    {"type": "wortgitter", "gitter": ["AB", "A"]},
])
def test_invalid_blocks_give_a_reason(block):
    assert build_drawing(block, 460).error


@pytest.mark.parametrize("width", [460.0, 300.0, 200.0])
def test_wraps_instead_of_overflowing(width):
    for block in ({"type": "uhr", "uhren": [{"zeit": "1:00"}] * 4},
                  {"type": "zahlenmauer", "mauern": [[[1, 2, 3, 4], [3, 5, 7], [8, 12], [20]]] * 4},
                  {"type": "rechendreieck",
                   "dreiecke": [{"innen": [1, 2, 3], "aussen": [3, 5, 4]}] * 4}):
        draw(block, width)


def test_copies_are_identical():
    other = ROOT / "plugin" / "skills" / "at-differenzierung" / "scripts" / "exercises.py"
    assert other.read_bytes() == (RENDER / "exercises.py").read_bytes()


def test_partial_products_can_follow_the_class_schoolbook():
    def rows(art):
        cells = exercises._rechnung({"operation": "·", "zahlen": [234, 56], "loesung": True,
                                     **({"teilprodukte": art} if art else {})})[0]
        width = max(c for c, _ in cells) + 1
        return ["".join(cells.get((c, r), " ")[0] for c in range(width)) for r in (0, 1, 2, 4)]

    assert rows("multiplikator") == ["234·56", " 1170 ", "  1404", " 13104"]
    assert rows(None) == rows("faktor") == [" 234·56", "1170   ", " 1404  ", "13104  "]
    assert rows("einer") == ["234·56", "  1404", " 1170 ", " 13104"]
    assert rows("null") == ["234·56", " 11700", "  1404", " 13104"]
