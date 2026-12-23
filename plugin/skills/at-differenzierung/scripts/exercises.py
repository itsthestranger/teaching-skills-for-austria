# Copyright 2026 Anthropic, PBC
# Copyright 2026 Learning Commons
# SPDX-License-Identifier: Apache-2.0

"""Drawn exercise surfaces: number walls, calculation triangles, clocks, written arithmetic
on squared paper and word-search grids.

Each builder is `f(blk, width) -> (primitives, alt_text)` in the format of visuals.py.
Common optional fields: `spalten` (items per row, reduced if they do not fit), `start`
(index of the first item, for the letters a), b) …) and `klein` (compact, for answer keys).
"""
from __future__ import annotations

import math

from visuals import GRID, INK, LIGHT, MM, _need, fmt_int, shift, text_width

ZELLE = 5 * MM  # squared paper
KLEIN = 0.8


def _ganz(v, lo: int, hi: int) -> bool:
    return type(v) is int and lo <= v <= hi


def _text(cx: float, cy: float, s: str, size: float, bold: bool = False) -> tuple:
    w = text_width(s, size, bold) + 4
    return ("text", cx - w / 2, cy - size * 0.65, w, size * 1.3, s, size, bold)


def _liste(blk: dict, name: str, most: int) -> list:
    raw = blk.get(name)
    _need(isinstance(raw, list) and 1 <= len(raw) <= most,
          f"„{name}“ braucht 1 bis {most} Einträge")
    return raw


def _scale(p: tuple, f: float) -> tuple:
    k = p[0]
    if k == "line":
        return (k, p[1] * f, p[2] * f, p[3] * f, p[4] * f, p[5] * f, p[6])
    if k == "polygon":
        return (k, [(x * f, y * f) for x, y in p[1]], p[2], p[3] * f, p[4])
    if k == "path":
        return (k, [(c[0], *(v * f for v in c[1:])) for c in p[1]], p[2], p[3] * f, p[4])
    if k == "text":
        return (k, p[1] * f, p[2] * f, p[3] * f, p[4] * f, p[5], p[6] * f, p[7])
    return (k, p[1] * f, p[2] * f, p[3] * f, p[4] * f, p[5], p[6] * f, p[7])


def _raster(blk: dict, width: float, cells: list, default_cols: int, gap_x: float = 18.0,
            gap_y: float = 14.0, letters: bool = True) -> list:
    """Place equally sized cells [(width, height, primitives)] row by row, centred in
    columns across `width`."""
    cols = blk.get("spalten", default_cols)
    _need(_ganz(cols, 1, 6), "„spalten“ muss zwischen 1 und 6 liegen")
    start = blk.get("start", 0)
    _need(_ganz(start, 0, 25), "„start“ muss zwischen 0 und 25 liegen")
    f = KLEIN if blk.get("klein") else 1.0
    width = width - 6
    cw = max(w for w, _, _ in cells)
    ch = max(h for _, h, _ in cells)
    _need(cw * f <= width, "Abbildung ist für diese Breite zu groß")
    cols = max(1, min(cols, int((width + gap_x * f) // (cw * f + gap_x * f))))
    # a short answer-key row stays compact, a worksheet row uses the whole line
    slot = (cw + gap_x) * f if blk.get("klein") else width / cols
    prims = []
    for i, (w, _, content) in enumerate(cells):
        x = (i % cols) * slot / f + (slot / f - w) / 2
        y = (i // cols) * (ch + gap_y)
        prims += [shift(p, x, y) for p in content]
        if letters and len(cells) + start > 1:
            label = f"{chr(97 + (start + i) % 26)})"
            lx = (i % cols) * slot / f + 2
            prims.append(_text(lx + text_width(label, 11) / 2, y + 7, label, 11))
    # pin the full line width, so every row of a sheet is aligned alike
    if not blk.get("klein"):
        prims.append(("line", 0.0, 0.0, 0.0, 0.0, 0, "FFFFFF"))
        prims.append(("line", width / f, 0.0, width / f, 0.0, 0, "FFFFFF"))
    return [_scale(p, f) for p in prims] if f != 1.0 else prims


# ---- Zahlenmauer -------------------------------------------------------------------------

def _wert(v) -> str:
    _need(v is None or _ganz(v, 0, 10**7), "Werte müssen ganze Zahlen oder null sein")
    return "" if v is None else fmt_int(v)


def _zahlenmauer(blk: dict, width: float):
    walls = _liste(blk, "mauern", 12)
    given = blk.get("vorgabe")  # answer key: the printed walls, so that answers are shaded
    cells, words = [], []
    values = []
    for wall in walls:
        _need(isinstance(wall, list) and 2 <= len(wall) <= 5, "eine Mauer hat 2 bis 5 Reihen")
        base = len(wall[0]) if isinstance(wall[0], list) else 0
        _need(all(isinstance(r, list) and len(r) == base - i for i, r in enumerate(wall))
              and base == len(wall), "jede Reihe hat einen Stein weniger als die darunter")
        values.append([[_wert(v) for v in row] for row in wall])
    size = 15.0
    # four-brick walls use the smallest brick (12 mm), so that three still fit side by side
    narrow = 34.2 if max(len(w) for w in values) >= 4 else 40.0
    bw = max(narrow, max(text_width(v, size) for w in values for r in w for v in r) + 9)
    bh = 28.0
    for n, wall in enumerate(values):
        rows = len(wall)
        prims = []
        for r, row in enumerate(wall):
            y = (rows - 1 - r) * bh
            for c, v in enumerate(row):
                x = r * bw / 2 + c * bw
                answer = bool(given) and given[n][r][c] is None
                prims.append(("rect", x, y, bw, bh, INK, 1.0, LIGHT if answer else None))
                if v:
                    prims.append(_text(x + bw / 2, y + bh / 2, v, size, answer))
        cells.append((rows * bw, rows * bh, prims))
        words.append("; ".join(", ".join(v or "leer" for v in row) for row in wall))
    alt = "Zahlenmauern, Reihen von unten nach oben. " + " | ".join(words)
    return _raster(blk, width, cells, 3), alt


# ---- Rechendreieck -----------------------------------------------------------------------

def _rechendreieck(blk: dict, width: float):
    items = _liste(blk, "dreiecke", 12)
    given = blk.get("vorgabe")
    side = 120.0
    high = side * math.sqrt(3) / 2
    a, b, c = (0.0, high), (side, high), (side / 2, 0.0)
    g = (side / 2, high * 2 / 3)

    def mid(p, q):
        return ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)

    mids = [mid(a, b), mid(b, c), mid(c, a)]
    inner_at = [((p[0] + g[0]) / 2, (p[1] + g[1]) / 2) for p in (a, b, c)]
    normals = [(0.0, 1.0), (math.sqrt(3) / 2, -0.5), (-math.sqrt(3) / 2, -0.5)]
    cells, words, values = [], [], []
    for item in items:
        _need(isinstance(item, dict), "jedes Dreieck braucht „innen“ und „aussen“")
        inner, outer = item.get("innen"), item.get("aussen")
        _need(isinstance(inner, list) and isinstance(outer, list)
              and len(inner) == 3 and len(outer) == 3, "„innen“ und „aussen“ haben je 3 Werte")
        values.append(([_wert(v) for v in inner], [_wert(v) for v in outer]))
    # the corners hold four digits at full size; longer numbers are set smaller
    size = 15.0 * min(1.0, 34 / max(34, *(text_width(v, 15) for t in values for r in t for v in r)))
    for n, (inner, outer) in enumerate(values):
        prims = [("polygon", [a, b, c], INK, 1.3, None)]
        prims += [("line", g[0], g[1], m[0], m[1], 1.0, INK) for m in mids]
        for i, v in enumerate(inner):
            if v:
                answer = bool(given) and given[n]["innen"][i] is None
                prims.append(_text(inner_at[i][0], inner_at[i][1], v, size, answer))
        for i, v in enumerate(outer):
            dist = 17.0 if i == 0 else 25.0
            cx, cy = mids[i][0] + normals[i][0] * dist, mids[i][1] + normals[i][1] * dist
            bw = max(34.0, text_width(v, size) + 8)
            answer = bool(given) and given[n]["aussen"][i] is None
            prims.append(("rect", cx - bw / 2, cy - 13, bw, 26.0, INK, 1.0,
                          LIGHT if answer else None))
            if v:
                prims.append(_text(cx, cy, v, size, answer))
        x0 = min(p[1] for p in prims if p[0] == "rect") - 0.0
        x0 = min(0.0, x0)
        x1 = max(side, max(p[1] + p[3] for p in prims if p[0] == "rect"))
        cells.append((x1 - x0, high + 30, [shift(p, -x0, 0) for p in prims]))
        words.append("innen " + ", ".join(v or "leer" for v in inner)
                     + "; außen " + ", ".join(v or "leer" for v in outer))
    alt = "Rechendreiecke. " + " | ".join(words)
    return _raster(blk, width, cells, 3, gap_x=12.0, gap_y=16.0), alt


# ---- Uhr ---------------------------------------------------------------------------------

def _zeit(s) -> tuple:
    parts = str(s).split(":")
    _need(len(parts) == 2 and all(p.isdigit() and len(p) <= 2 for p in parts),
          "„zeit“ hat die Form 7:35")
    h, m = int(parts[0]), int(parts[1])
    _need(h <= 23 and m <= 59, "„zeit“ ist keine Uhrzeit")
    return h, m


def _uhr(blk: dict, width: float):
    items = _liste(blk, "uhren", 24)
    mode = blk.get("beschriftung", "linie")
    _need(mode in ("linie", "zeit", "keine"), "„beschriftung“ ist „linie“, „zeit“ oder „keine“")
    hands = blk.get("zeiger", True) is not False
    radius = 48.0
    cells, words = [], []

    def point(cx, cy, turn, r):
        ang = turn * 2 * math.pi
        return cx + r * math.sin(ang), cy - r * math.cos(ang)

    for item in items:
        _need(isinstance(item, dict), "jede Uhr braucht „zeit“")
        time = item.get("zeit")
        cx = cy = radius
        prims = [("ellipse", 0.0, 0.0, 2 * radius, 2 * radius, INK, 1.4, None)]
        for i in range(60):
            big = i % 5 == 0
            p, q = point(cx, cy, i / 60, radius - (6 if big else 3)), point(cx, cy, i / 60, radius)
            prims.append(("line", p[0], p[1], q[0], q[1], 1.4 if big else 0.5, INK))
        for i in range(1, 13):
            x, y = point(cx, cy, i / 12, radius - 11.5)
            prims.append(_text(x, y, str(i), 10.5, True))
        if hands and time is not None:
            h, m = _zeit(time)
            for turn, length, weight in (((h % 12 + m / 60) / 12, radius * 0.42, 3.8),
                                         (m / 60, radius * 0.66, 2.0)):
                x, y = point(cx, cy, turn, length)
                prims.append(("line", cx, cy, x, y, weight, INK))
        prims.append(("ellipse", cx - 3, cy - 3, 6.0, 6.0, None, 0, INK))
        caption = item.get("text")
        if caption is None and time is not None and (mode == "zeit" or not hands):
            h, m = _zeit(time)
            caption = f"{h}:{m:02d} Uhr"
        below = 2 * radius + 15
        if caption:
            prims.append(_text(cx, below, str(caption)[:30], 10.5, True))
        elif mode == "linie":
            prims.append(("line", cx - 38, below + 7, cx + 14, below + 7, 0.8, INK))
            prims.append(_text(cx + 28, below + 2, "Uhr", 11.0))
        cells.append((2 * radius, 2 * radius + 24, prims))
        words.append(str(caption) if caption else "leeres Zifferblatt" if not hands
                     or time is None else "Zeiger")
    alt = f"{len(items)} Uhren mit Zifferblatt: " + ", ".join(words) + "."
    return _raster(blk, width, cells, 4, gap_x=10.0, gap_y=12.0), alt


# ---- schriftliches Rechnen ---------------------------------------------------------------

# "multiplikator": highest place first, each product ends under its digit of the multiplier.
# "faktor" (default, the plugin owner's choice of 2026-12-22): highest place first, the first
# product ends under the first factor.
# "einer": ones first, each product ends under its digit of the multiplier.
# "null": highest place first, the empty places filled with zeros.
TEILPRODUKTE = ("multiplikator", "faktor", "einer", "null")


def _rechnung(task: dict) -> tuple:
    """(cells {(column, row): (char, is_answer)}, rules [(row, from, to)], columns, rows)."""
    op = task.get("operation")
    nums = task.get("zahlen")
    _need(op in ("+", "-", "·", ":"), "„operation“ ist +, -, · oder :")
    _need(isinstance(nums, list) and all(_ganz(n, 0, 10**7) for n in nums)
          and (len(nums) == 2 or (op == "+" and 2 <= len(nums) <= 4)),
          "„zahlen“ braucht zwei ganze Zahlen (bei + bis zu vier)")
    solved = task.get("loesung") is True
    cells: dict = {}
    rules: list = []

    def write(s: str, row: int, end: int, answer: bool = False):
        for k, ch in enumerate(s):
            if solved or not answer:
                cells[(end - len(s) + 1 + k, row)] = (ch, answer)

    if op in "+-":
        digits = max(len(str(n)) for n in nums)
        if op == "-":
            _need(nums[0] >= nums[1], "bei - muss die erste Zahl größer sein")
        cols = 1 + digits + (1 if op == "+" else 0)
        for row, n in enumerate(nums):
            write(str(n), row, cols - 1)
            if row:
                cells[(0, row)] = ("+" if op == "+" else "−", False)
        carry_row = len(nums)  # free row for the carried digits
        rules.append((carry_row + 1, 0, cols))
        total = sum(nums) if op == "+" else nums[0] - nums[1]
        write(str(total), carry_row + 1, cols - 1, True)
        return cells, rules, cols, carry_row + 2
    x, y = str(nums[0]), str(nums[1])
    if op == "·":
        _need(nums[1] > 0, "Multiplikator muss größer als 0 sein")
        # Where the partial products of a multi-digit multiplier end differs between schoolbooks.
        art = task.get("teilprodukte", "faktor")
        _need(art in TEILPRODUKTE, "„teilprodukte“ ist " + ", ".join(TEILPRODUKTE))
        # Under the first factor the products start one column further left than the task.
        left = 1 if art == "faktor" and len(y) > 1 else 0
        write(f"{x}·{y}", 0, left + len(x) + len(y))
        cols = left + len(x) + len(y) + 1
        rules.append((1, left, cols))
        if len(y) == 1:
            write(str(nums[0] * nums[1]), 1, cols - 1, True)
            return cells, rules, cols, 2
        first = left + len(x) + (1 if art != "faktor" else -1)
        ends = [first + i for i in range(len(y))]
        order = list(zip(y, ends))
        if art == "einer":
            order.reverse()
        for i, (d, end) in enumerate(order):
            if art == "null":
                d, end = d + "0" * (ends[-1] - end), ends[-1]
            write(str(nums[0] * int(d)), 1 + i, end, True)
        last = len(y) + 1  # free row for the carried digits
        rules.append((last + 1, 0, cols))
        write(str(nums[0] * nums[1]), last + 1, ends[-1], True)
        return cells, rules, cols, last + 2
    divisor = nums[1]
    _need(divisor > 0, "Division durch null")
    quotient, rest = divmod(nums[0], divisor)
    head = f"{x}:{y}="
    write(head, 0, len(head) - 1)
    write(str(quotient), 0, len(head) + len(str(quotient)) - 1, True)
    cols = len(head) + max(len(str(quotient)), len(str(nums[0] // divisor)))
    r, started, row = 0, False, 1
    for i, ch in enumerate(x):
        r = r * 10 + int(ch)
        started = started or r >= divisor or i == len(x) - 1
        r %= divisor
        if not started:
            continue
        if i + 1 < len(x):
            write(f"{r}{x[i + 1]}", row, i + 1, True)
        else:
            write(str(r), row, i, True)
        row += 1
    return cells, rules, cols, row


def _schriftlich(blk: dict, width: float):
    tasks = _liste(blk, "aufgaben", 24)
    _need(all(isinstance(t, dict) for t in tasks), "jede Aufgabe ist ein Objekt")
    cols = blk.get("spalten", 2)
    _need(_ganz(cols, 1, 6), "„spalten“ muss zwischen 1 und 6 liegen")
    done = [_rechnung(t) for t in tasks]
    need_w = max(d[2] for d in done) + 2
    need_h = max(d[3] for d in done) + 2  # one empty row above, one below
    gap = ZELLE
    fit = int(((width - 6 - (cols - 1) * gap) / cols) // ZELLE)
    while cols > 1 and fit < need_w:
        cols -= 1
        fit = int(((width - 6 - (cols - 1) * gap) / cols) // ZELLE)
    _need(fit >= need_w, "Rechnung ist für diese Breite zu lang")
    grid_w = need_w if blk.get("klein") else min(fit, need_w + 4)
    cells, words = [], []
    for task, (chars, rules, w, _) in zip(tasks, done):
        offset = (grid_w - w) // 2
        top = 13.0  # room for the letter above the grid
        prims = [("line", i * ZELLE, top, i * ZELLE, top + need_h * ZELLE, 0.5, GRID)
                 for i in range(grid_w + 1)]
        prims += [("line", 0.0, top + j * ZELLE, grid_w * ZELLE, top + j * ZELLE, 0.5, GRID)
                  for j in range(need_h + 1)]
        for (col, row), (ch, answer) in sorted(chars.items()):
            prims.append(_text((offset + col + 0.5) * ZELLE, top + (row + 1.5) * ZELLE, ch,
                               11.5, answer))
        for row, a, b in rules:
            y = top + (row + 1) * ZELLE
            prims.append(("line", (offset + a) * ZELLE, y, (offset + b) * ZELLE, y, 1.3, INK))
        cells.append((grid_w * ZELLE, top + need_h * ZELLE, prims))
        sign = {"-": "−"}.get(task["operation"], task["operation"])
        words.append(f" {sign} ".join(str(n) for n in task["zahlen"]))
    alt = "Schriftliche Rechnungen auf Karopapier: " + "; ".join(words) + "."
    local = dict(blk, spalten=cols)
    return _raster(local, width, cells, 2, gap_x=gap, gap_y=ZELLE), alt


# ---- Wortgitter --------------------------------------------------------------------------

def _wortgitter(blk: dict, width: float):
    rows = _liste(blk, "gitter", 20)
    _need(all(isinstance(r, str) and len(r) == len(rows[0]) for r in rows)
          and 2 <= len(rows[0]) <= 20, "alle Zeilen des Gitters müssen gleich lang sein (2 bis 20)")
    n, m = len(rows), len(rows[0])
    cell = min(23.0, (width - 8) / m)
    if blk.get("klein"):
        cell = min(cell, 17.0)
    _need(cell >= (14 if blk.get("klein") else 7 * MM), "Gitter ist für diese Breite zu breit")
    prims = [("line", c * cell, 0.0, c * cell, n * cell, 0.6, GRID) for c in range(1, m)]
    prims += [("line", 0.0, r * cell, m * cell, r * cell, 0.6, GRID) for r in range(1, n)]
    prims.append(("rect", 0.0, 0.0, m * cell, n * cell, INK, 1.2, None))
    for r, row in enumerate(rows):
        for c, ch in enumerate(row):
            prims.append(_text((c + 0.5) * cell, (r + 0.5) * cell, ch, cell * 0.6, True))
    marked = blk.get("markiert") or []
    _need(isinstance(marked, list), "„markiert“ muss eine Liste sein")
    for mark in marked:
        _need(isinstance(mark, dict), "jede Markierung braucht „von“ und „bis“")
        a, b = mark.get("von"), mark.get("bis")
        _need(all(isinstance(p, list) and len(p) == 2 and _ganz(p[0], 0, n - 1)
                  and _ganz(p[1], 0, m - 1) for p in (a, b)), "Markierung außerhalb des Gitters")
        ax, ay = (a[1] + 0.5) * cell, (a[0] + 0.5) * cell
        bx, by = (b[1] + 0.5) * cell, (b[0] + 0.5) * cell
        length = math.hypot(bx - ax, by - ay) or 1.0
        ux, uy = (bx - ax) / length, (by - ay) / length
        e, h = cell * 0.42, cell * 0.40
        nx, ny = -uy * h, ux * h
        prims.append(("polygon", [
            (ax - ux * e + nx, ay - uy * e + ny), (bx + ux * e + nx, by + uy * e + ny),
            (bx + ux * e - nx, by + uy * e - ny), (ax - ux * e - nx, ay - uy * e - ny)],
            INK, 1.6, None))
    alt = f"Buchstabengitter mit {n} Zeilen und {m} Spalten: " + ", ".join(rows) + "."
    if not blk.get("klein"):  # centred on the line
        dx = max(0.0, (width - 8 - m * cell) / 2)
        prims = [shift(p, dx, 0) for p in prims]
        prims.append(("line", 0.0, 0.0, 0.0, 0.0, 0, "FFFFFF"))
        prims.append(("line", width - 8, 0.0, width - 8, 0.0, 0, "FFFFFF"))
    return prims, alt


BUILDERS = {
    "zahlenmauer": _zahlenmauer,
    "rechendreieck": _rechendreieck,
    "uhr": _uhr,
    "schriftlich": _schriftlich,
    "wortgitter": _wortgitter,
}
