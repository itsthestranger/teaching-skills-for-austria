# Copyright 2026 Anthropic, PBC
# Copyright 2026 Learning Commons
# SPDX-License-Identifier: Apache-2.0

"""Geometry and validation for every drawn block, shared by the HTML and DOCX renderers.

`build_drawing(block, width)` turns a visual block into one format-neutral `Drawing`: a size
in points plus an ordered list of primitives, or an error reason. The renderers only
serialise (`to_svg` here, DrawingML in render_lesson_docx.py); neither computes a position,
so the two formats cannot disagree about where something is drawn.

Primitives (coordinates in pt, origin top left, y grows downwards, later ones paint on top):
    ("line", x1, y1, x2, y2, width, color)
    ("rect", x, y, w, h, stroke|None, width, fill|None)
    ("ellipse", x, y, w, h, stroke|None, width, fill|None)     # x/y/w/h = bounding box
    ("polygon", [(x, y), ...], stroke|None, width, fill|None)
    ("text", x, y, w, h, string, size, bold[, "left"])         # centred in its box
    ("path", [("M", x, y), ("L", x, y), ("C", x1, y1, x2, y2, x, y), ("Z",)...],
             stroke|None, width, fill|None)                    # round caps, even-odd fill

The rule for invalid input: never raise, never draw something wrong. The reason is returned
and printed by the renderer as a visible German marker.
"""
from __future__ import annotations

import math
import re
from fractions import Fraction
from html import escape

# ---- fraction token ----------------------------------------------------------------------
# ⟦3/4⟧ = stacked fraction; numerator/denominator may be empty (a box to write in).
_PART = r"[0-9A-Za-z?+\-·]{0,6}"
FRACTION_RE = re.compile(r"⟦(" + _PART + r")/(" + _PART + r")⟧")

PICTURE_TYPES = ("bilder", "menge", "bildszene", "bildwoerter", "karten")  # pictures.py
EXERCISE_TYPES = ("zahlenmauer", "rechendreieck", "uhr", "schriftlich", "wortgitter")  # exercises.py
VISUAL_TYPES = ("bruchstreifen", "number_line", "zahlenstrahl", "figur", "saeulendiagramm",
                *PICTURE_TYPES, *EXERCISE_TYPES, "foto")  # foto: a file, see lesson_common

INK, GRID, SHADE, LIGHT = "222222", "AAB2BA", "B4BAC0", "ECEEF0"
MM = 72 / 25.4  # points per millimetre
# Largest figure, the same in both formats: about 162 mm wide, 180 mm high.
FIGURE_MAX_W, FIGURE_MAX_H = 460.0, 510.0

# XML 1.0 forbids these; hostile or garbled input must not break the document.
_XML_INVALID = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")


def clean(text) -> str:
    return _XML_INVALID.sub("", str(text))


def plain(text) -> str:
    """Text for alt texts and <title>: fraction tokens as 3/4, no markdown markers."""
    t = FRACTION_RE.sub(lambda m: f"{m.group(1) or '☐'}/{m.group(2) or '☐'}", clean(text))
    return t.replace("**", "")


# ---- numbers -----------------------------------------------------------------------------

_NUM_RE = re.compile(r"^([+-])?(?:(\d{1,9})\s+)?(\d{1,9})(?:\s*/\s*(\d{1,9})|[.,](\d{1,9}))?$")


def parse_number(value):
    """int/float, "0,5", "3/4", "⟦3/4⟧", "1 1/2" or "2⟦3/4⟧" -> Fraction; None if unreadable."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        if not math.isfinite(value) or abs(value) > 1e12:
            return None
        return Fraction(value).limit_denominator(10**9)
    if not isinstance(value, str) or len(value) > 40:
        return None
    s = value.strip().replace("−", "-")
    s = re.sub(r"(\d)\s*⟦", r"\1 ⟦", s).replace("⟦", "").replace("⟧", "")
    m = _NUM_RE.match(s.strip())
    if not m:
        return None
    sign, whole, num, den, dec = m.groups()
    if den is not None:
        if int(den) == 0:
            return None
        out = Fraction(int(num), int(den)) + int(whole or 0)
    elif whole is not None:
        return None
    elif dec is not None:
        out = Fraction(f"{num}.{dec}")
    else:
        out = Fraction(int(num))
    return -out if sign == "-" else out


def fmt_decimal(x: Fraction) -> str:
    s = f"{float(x):.4f}".rstrip("0").rstrip(".")
    return ("0" if s == "-0" else s).replace(".", ",")


def fmt_int(n: int) -> str:
    """82272 -> "82 272" with narrow no-break spaces; up to four digits stay unsplit (8220)."""
    return f"{n:,}".replace(",", "\u202f") if abs(n) >= 10_000 else str(n)


# ---- text metrics ------------------------------------------------------------------------
# Arial/Helvetica advance widths (1/1000 em), close enough for layout: every text box is
# centred on its anchor, so a small error is split evenly between both sides.

def _char_width(c: str) -> float:
    if c in "ijl'|\u202f":
        return 230
    if c in " .,:;!I/ft()[]-·„“‚‘":
        return 310
    if c in "r\"":
        return 370
    if c in "mM":
        return 850
    if c in "W":
        return 950
    if c in "w%":
        return 830
    if c.isupper():
        return 700
    if c in "csvxyzkJ":
        return 510
    if ord(c) >= 0x2190:  # arrows, shapes, symbols: a full em, or Word breaks the line
        return 1050
    return 560


def text_width(s: str, size: float, bold: bool = False) -> float:
    return sum(_char_width(c) for c in s) * size / 1000 * (1.07 if bold else 1.0)


class Box:
    """A laid-out piece of text: size plus primitives relative to its top left corner."""

    def __init__(self, w=0.0, h=0.0, prims=None):
        self.w, self.h, self.prims = w, h, prims or []

    def at(self, x: float, y: float) -> list:
        return [shift(p, x, y) for p in self.prims]

    def centred(self, cx: float, cy: float) -> list:
        return self.at(cx - self.w / 2, cy - self.h / 2)


def shift(p: tuple, dx: float, dy: float) -> tuple:
    k = p[0]
    if k == "line":
        return (k, p[1] + dx, p[2] + dy, p[3] + dx, p[4] + dy) + p[5:]
    if k == "polygon":
        return (k, [(x + dx, y + dy) for x, y in p[1]]) + p[2:]
    if k == "path":
        return (k, [(c[0], *(v + (dy if i % 2 else dx) for i, v in enumerate(c[1:])))
                    for c in p[1]]) + p[2:]
    return (k, p[1] + dx, p[2] + dy) + p[3:]


def _segments(text: str) -> list:
    out, pos = [], 0
    for m in FRACTION_RE.finditer(text):
        if m.start() > pos:
            out.append(("t", text[pos:m.start()]))
        out.append(("f", (m.group(1), m.group(2))))
        pos = m.end()
    if pos < len(text):
        out.append(("t", text[pos:]))
    return out


def line_box(text: str, size: float, bold: bool = False) -> Box:
    """One line of text, fraction tokens stacked with a bar."""
    segs = _segments(text)
    small = size * 0.85
    part_h = small * 1.15
    height = 2 * part_h + 2 if any(k == "f" for k, _ in segs) else size * 1.3
    x, prims = 0.0, []
    for kind, val in segs:
        if kind == "t":
            w = text_width(val, size, bold)
            if val.strip():
                lead = text_width(val[:len(val) - len(val.lstrip())], size, bold)
                core = val.strip()
                cw = text_width(core, size, bold)
                prims.append(("text", x + lead - 1, height / 2 - size * 0.65, cw + 2,
                              size * 1.3, core, size, bold))
            x += w
            continue
        num, den = val
        widths = [text_width(s, small, bold) if s else small for s in (num, den)]
        fw = max(widths) + 3
        for s, w, top in ((num, widths[0], 0.0), (den, widths[1], part_h + 2)):
            y = height / 2 - part_h - 1 + top
            if s:
                prims.append(("text", x + (fw - w) / 2 - 1, y, w + 2, part_h, s, small, bold))
            else:
                prims.append(("rect", x + (fw - small) / 2, y + 0.5, small, part_h - 1.5,
                              INK, 0.6, None))
        prims.append(("line", x, height / 2, x + fw, height / 2, 1.0 if bold else 0.7, INK))
        x += fw + 1
    return Box(x, height, prims)


def label_box(text, size: float, max_w: float, bold: bool = False, align: str = "center") -> Box:
    """Word-wrapped label. Shrinks (not below 6.5pt) before it breaks inside a word."""
    words = clean(text).replace("**", "").split()
    if not words:
        return Box()
    while size > 6.5 and any(line_box(w, size, bold).w > max_w for w in words):
        size -= 0.5
    pieces = []
    for word in words:
        while line_box(word, size, bold).w > max_w and len(word) > 1 and "⟦" not in word:
            cut = len(word) - 1
            while cut > 1 and text_width(word[:cut] + "-", size, bold) > max_w:
                cut -= 1
            pieces.append(word[:cut] + "-")
            word = word[cut:]
        pieces.append(word)
    lines, cur = [], ""
    for word in pieces:
        trial = f"{cur} {word}" if cur else word
        if cur and line_box(trial, size, bold).w > max_w:
            lines.append(cur)
            cur = word
        else:
            cur = trial
    lines.append(cur)
    if len(lines) > 12:
        lines = lines[:11] + ["…"]
    boxes = [line_box(ln, size, bold) for ln in lines]
    width = max(b.w for b in boxes)
    y, prims = 0.0, []
    for b in boxes:
        x = 0.0 if align == "left" else width - b.w if align == "right" else (width - b.w) / 2
        prims += [p + ("left",) if align == "left" and p[0] == "text" and len(b.prims) == 1 else p
                  for p in b.at(x, y)]
        y += b.h
    return Box(width, y, prims)


# ---- drawing -----------------------------------------------------------------------------

class Drawing:
    def __init__(self, width=0.0, height=0.0, items=None, alt="", error=None, exact=False):
        self.width, self.height = width, height
        self.exact = exact  # true-to-size: a renderer must never scale it
        self.items, self.alt, self.error = items or [], alt, error


class _Invalid(ValueError):
    pass


def _need(cond, reason: str) -> None:
    if not cond:
        raise _Invalid(reason)


def error_marker(reason: str) -> str:
    return f"[Abbildung fehlerhaft: {reason}]"


def _bounds(prims: list) -> tuple:
    xs, ys = [], []
    for p in prims:
        if p[0] == "line":
            xs += [p[1], p[3]]
            ys += [p[2], p[4]]
        elif p[0] == "polygon":
            xs += [x for x, _ in p[1]]
            ys += [y for _, y in p[1]]
        elif p[0] == "path":
            xs += [v for c in p[1] for v in c[1::2]]
            ys += [v for c in p[1] for v in c[2::2]]
        else:
            xs += [p[1], p[1] + p[3]]
            ys += [p[2], p[2] + p[4]]
    return min(xs), min(ys), max(xs), max(ys)


def _normalise(prims: list, pad: float = 2.0) -> tuple:
    """Shift everything so that nothing is clipped; returns (width, height, prims)."""
    x0, y0, x1, y1 = _bounds(prims)
    return (x1 - x0 + 2 * pad, y1 - y0 + 2 * pad,
            [shift(p, pad - x0, pad - y0) for p in prims])


def _overlap(a: tuple, b: tuple) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


# ---- Bruchstreifen -----------------------------------------------------------------------

def _bruchstreifen(blk: dict, width: float):
    raw = blk.get("streifen")
    _need(isinstance(raw, list) and 1 <= len(raw) <= 8, "1 bis 8 Streifen erwartet")
    strips = []
    for s in raw:
        _need(isinstance(s, dict), "jeder Streifen braucht „teile“")
        teile, voll = s.get("teile"), s.get("gefaerbt", 0)
        _need(type(teile) is int and 1 <= teile <= 24, "„teile“ muss zwischen 1 und 24 liegen")
        _need(type(voll) is int and 0 <= voll <= teile,
              "„gefaerbt“ muss zwischen 0 und „teile“ liegen")
        strips.append((teile, voll, clean(s.get("label") or "")))
    width = min(width, 440.0)
    size = 10.0
    above = width < 240 and any(len(plain(l)) > 6 for *_, l in strips)
    max_lab = width if above else width * 0.34
    labels = [label_box(l, size, max_lab, align="left" if above else "right")
              for *_, l in strips]
    col = 0.0 if above else max(b.w for b in labels)
    x0 = col + 8 if col else 1.0
    strip_w = width - x0 - 2
    prims, y = [], 0.0
    for (teile, voll, _), lab in zip(strips, labels):
        if above and lab.h:
            prims += lab.at(x0, y)
            y += lab.h + 2
        h = 22.0
        row = max(h, 0 if above else lab.h)
        top = y + (row - h) / 2
        cell = strip_w / teile
        for i in range(voll):
            prims.append(("rect", x0 + i * cell, top, cell, h, None, 0, SHADE))
        for i in range(1, teile):
            prims.append(("line", x0 + i * cell, top, x0 + i * cell, top + h, 0.8, INK))
        prims.append(("rect", x0, top, strip_w, h, INK, 1.1, None))
        if not above and lab.h:
            prims += lab.at(col - lab.w, y + (row - lab.h) / 2)
        y += row + 9
    parts = "; ".join(
        f"Streifen {i + 1}: {t} {'gleich große Teile' if t > 1 else 'Teil'}, {v or 'nichts'} davon gefärbt"
        + (f", beschriftet „{plain(l)}“" if l else "")
        for i, (t, v, l) in enumerate(strips))
    alt = (f"Bruchstreifen, {len(strips)} gleich lange Streifen. {parts}." if len(strips) > 1
           else f"Bruchstreifen. {parts}.")
    return prims, alt


# ---- Zahlenstrahl ------------------------------------------------------------------------

def _pack(centres: list, widths: list, total: float, gap: float = 3.0) -> list:
    """Move labels sideways, order preserved, until none overlap. `centres` sorted."""
    clusters = []  # [first index, last index, left edge]

    def place(i, j):
        offset, wanted = 0.0, 0.0
        for k in range(i, j + 1):
            wanted += centres[k] - widths[k] / 2 - offset
            offset += widths[k] + gap
        left = wanted / (j - i + 1)
        return [i, j, max(0.0, min(left, total - (offset - gap)))]

    for i in range(len(centres)):
        cur = place(i, i)
        while clusters:
            prev = clusters[-1]
            end = prev[2] + sum(widths[prev[0]:prev[1] + 1]) + gap * (prev[1] - prev[0] + 1)
            if end <= cur[2]:
                break
            clusters.pop()
            cur = place(prev[0], cur[1])
        clusters.append(cur)
    out = []
    for i, j, left in clusters:
        for k in range(i, j + 1):
            out.append(left + widths[k] / 2)
            left += widths[k] + gap
    return out


def _end_label(value, number) -> str:
    """The min/max label: a fraction string stays a fraction, numbers get a decimal comma."""
    if isinstance(value, str):
        s = value.strip()
        m = re.fullmatch(r"(\d{1,6})\s*/\s*(\d{1,6})", s)
        return f"⟦{m.group(1)}/{m.group(2)}⟧" if m else clean(s)
    return fmt_decimal(number) if number is not None else clean(value)


def _all_labels(lo: Fraction, hi: Fraction, ticks: int, as_fraction: bool) -> list:
    step = (hi - lo) / ticks
    den = math.lcm(lo.denominator, step.denominator)
    decimal = not as_fraction and den in (1, 2, 5, 10, 20, 50, 100, 1000)
    out = []
    for i in range(ticks + 1):
        v = lo + i * step
        if decimal or v.denominator == 1:
            out.append(fmt_decimal(v))
        else:
            out.append(f"{'−' if v < 0 else ''}⟦{abs(v.numerator) * den // v.denominator}/{den}⟧")
    return out


def _number_line(blk: dict, width: float):
    try:
        raw_ticks = None if blk.get("ticks") is None else int(blk.get("ticks"))
    except (TypeError, ValueError, OverflowError):
        raw_ticks = None
    is_blank = raw_ticks == 0
    ticks = 10 if raw_ticks is None else max(1, raw_ticks)
    _need(ticks <= 100, "höchstens 100 Abschnitte möglich")

    raw_marks = blk.get("marks") or []
    _need(isinstance(raw_marks, (list, tuple)) and len(raw_marks) <= 24,
          "„marks“ muss eine Liste mit höchstens 24 Einträgen sein")
    marks = []
    for m in raw_marks:
        if isinstance(m, dict):
            v = parse_number(m.get("position", m.get("value", m.get("x"))))
            lab = m.get("label")
        else:
            v, lab = parse_number(m), None
        _need(v is not None, "Markierung ohne lesbare Position")
        marks.append((v, "" if lab is None else clean(lab)))

    lo_raw, hi_raw = blk.get("min", 0), blk.get("max", 10)
    lo, hi = parse_number(lo_raw), parse_number(hi_raw)
    spec = blk.get("tick_labels") or "enden"
    if lo is None or hi is None:
        # Ends that are words or letters: still a drawable line, but nothing can be placed.
        _need(not marks and spec != "alle", "„min“ und „max“ müssen Zahlen sein")
    else:
        _need(hi > lo, "„max“ muss größer als „min“ sein")
        _need(all(lo <= v <= hi for v, _ in marks), "Markierung außerhalb von min und max")

    ends = [_end_label(lo_raw, lo), _end_label(hi_raw, hi)]
    if isinstance(spec, list):
        _need(len(spec) == ticks + 1, f"„tick_labels“ braucht {ticks + 1} Einträge")
        labels = [clean("" if s is None else s) for s in spec]
    elif spec == "alle" and not is_blank:
        as_fraction = any(isinstance(x, str) and "/" in x for x in (lo_raw, hi_raw))
        labels = _all_labels(lo, hi, ticks, as_fraction)
    else:
        _need(spec in ("enden", "alle"), "unbekannter Wert für „tick_labels“")
        labels = [ends[0]] + [""] * (ticks - 1) + [ends[1]]

    width = min(width, 440.0)
    end_w = max(line_box(labels[0], 9).w, line_box(labels[-1], 9).w)
    margin = min(max(10.0, end_w / 2 + 2), width * 0.2)
    x0, x1 = margin, width - margin

    def xpos(value: Fraction) -> float:
        return x0 + float((value - lo) / (hi - lo)) * (x1 - x0)

    # Tick labels: shrink first, then use two alternating rows, never drop one silently.
    step = (x1 - x0) / ticks
    shown = [i for i, s in enumerate(labels) if s]
    fit = None
    for rows in (1, 2):
        for size in (9.0, 8.0, 7.0, 6.0):
            boxes = {i: line_box(labels[i], size) for i in shown}
            if all((boxes[a].w + boxes[b].w) / 2 + 1.5 <= (b - a) * step
                   for a, b in zip(shown, shown[rows:])):
                fit = (rows, boxes)
                break
        if fit:
            break
    _need(fit, "zu viele oder zu lange Skalenbeschriftungen für diese Breite")
    rows, boxes = fit

    marks.sort(key=lambda m: m[0])
    named = [(v, lab) for v, lab in marks if lab]
    lab_boxes, centres, levels = [], [], []
    if named:
        for size in (9.5, 8.5, 7.5, 6.5):
            lab_boxes = [label_box(lab, size, min(120.0, width * 0.4), bold=True)
                         for _, lab in named]
            widths = [b.w for b in lab_boxes]
            if sum(widths) + 3 * len(widths) <= width:
                break
        nrows = 1 if sum(b.w + 3 for b in lab_boxes) <= width else 2
        _need(nrows == 1 or sum(b.w + 3 for b in lab_boxes) <= 2 * width - 80,
              "zu viele oder zu lange Markierungen für diese Breite")
        centres, levels = [0.0] * len(named), [i % nrows for i in range(len(named))]
        for level in range(nrows):
            idx = [i for i in range(len(named)) if levels[i] == level]
            packed = _pack([xpos(named[i][0]) for i in idx], [lab_boxes[i].w for i in idx], width)
            for i, c in zip(idx, packed):
                centres[i] = c

    row_h = max((b.h for b in lab_boxes), default=0.0)
    n_levels = max(levels, default=-1) + 1
    top_h = n_levels * (row_h + 2)
    y_line = max(top_h + (18.0 if named else 12.0), 22.0)
    prims = [("line", x0, y_line, x1, y_line, 1.4, INK)]
    if not is_blank:
        for i in range(ticks + 1):
            x = x0 + i * step
            prims.append(("line", x, y_line - 5, x, y_line + 5, 1.0, INK))
    for i in shown:
        row = shown.index(i) % rows
        tick_h = max(b.h for b in boxes.values())
        b = boxes[i]
        prims += b.centred(x0 + i * step, y_line + 7 + tick_h / 2 + row * (tick_h + 1))
    for v, _ in marks:
        x = xpos(v)
        prims.append(("polygon", [(x - 3.5, y_line - 9), (x + 3.5, y_line - 9), (x, y_line - 1)],
                      None, 0, INK))
    for (v, _), b, cx, level in zip(named, lab_boxes, centres, levels):
        top = level * (row_h + 2) + (row_h - b.h)
        x = xpos(v)
        bottom = top + b.h
        if abs(cx - x) > 2 or y_line - 9 - bottom > 12:
            prims.append(("line", cx, bottom + 0.5, x, y_line - 9.5, 0.5, INK))
        prims += b.centred(cx, top + b.h / 2)
    # Blank space above an unmarked line is room for the students' own marks.
    if not marks:
        prims.append(("line", x0, 0.0, x0, 0.0, 0, "FFFFFF"))

    alt = f"Zahlenstrahl von {plain(ends[0])} bis {plain(ends[1])}"
    alt += (", ohne Einteilung" if is_blank
            else f", in {ticks} gleich große Abschnitte geteilt" if ticks > 1 else ", ein Abschnitt")
    if marks:
        alt += f", {len(marks)} Markierung" + ("en" if len(marks) > 1 else "")
        names = [f"„{plain(lab)}“" for _, lab in marks if lab]
        if names:
            alt += " (beschriftet " + ", ".join(names) + ")"
    return prims, alt + "."


# ---- geometric figure --------------------------------------------------------------------

_LENGTH_RE = re.compile(r"^\s*(\d{1,6}(?:[.,]\d{1,4})?)\s*(mm|cm|dm|m|km|LE)\s*$")
_UNIT_MM = {"mm": 1.0, "cm": 10.0, "dm": 100.0, "m": 1000.0, "km": 1e6}


def _unit(dx: float, dy: float) -> tuple:
    n = math.hypot(dx, dy)
    return (dx / n, dy / n) if n > 1e-9 else (0.0, 0.0)


def _inside(x: float, y: float, segs: list) -> bool:
    hit = False
    for (ax, ay), (bx, by) in segs:
        if (ay > y) != (by > y) and x < ax + (y - ay) / (by - ay) * (bx - ax):
            hit = not hit
    return hit


def _seg_hits_box(a: tuple, b: tuple, box: tuple) -> bool:
    t0, t1 = 0.0, 1.0
    dx, dy = b[0] - a[0], b[1] - a[1]
    for p, q in ((-dx, a[0] - box[0]), (dx, box[2] - a[0]), (-dy, a[1] - box[1]),
                 (dy, box[3] - a[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return False
    return True


def _circle_hits_box(cx: float, cy: float, r: float, box: tuple) -> bool:
    near = math.hypot(cx - max(box[0], min(cx, box[2])), cy - max(box[1], min(cy, box[3])))
    far = max(math.hypot(cx - x, cy - y) for x in box[0::2] for y in box[1::2])
    return near <= r <= far


def _figur(blk: dict, width: float):
    raw = blk.get("punkte")
    _need(isinstance(raw, dict) and 1 <= len(raw) <= 26, "„punkte“ fehlt oder ist zu groß")
    pts = {}
    for name, xy in raw.items():
        _need(isinstance(xy, (list, tuple)) and len(xy) == 2, "jeder Punkt braucht zwei Koordinaten")
        x, y = parse_number(xy[0]), parse_number(xy[1])
        _need(x is not None and y is not None and abs(x) <= 10**6 and abs(y) <= 10**6,
              "Koordinaten müssen Zahlen sein")
        pts[clean(name)] = (float(x), float(y))

    def point(name) -> str:
        _need(clean(name) in pts, f"Punkt „{clean(name)[:12]}“ fehlt in „punkte“")
        return clean(name)

    sides = []
    for s in blk.get("seiten") or []:
        _need(isinstance(s, dict), "jede Seite braucht „von“ und „nach“")
        a, b = point(s.get("von")), point(s.get("nach"))
        _need(pts[a] != pts[b], f"Seite {a}{b} hat die Länge 0")
        sides.append((a, b, clean(s.get("label") or "")))
    circles = []
    for c in blk.get("kreise") or []:
        _need(isinstance(c, dict), "jeder Kreis braucht „mittelpunkt“ und „radius“")
        m = point(c.get("mittelpunkt"))
        r = parse_number(c.get("radius"))
        _need(r is not None and 0 < r <= 10**6, "Radius muss eine positive Zahl sein")
        circles.append((m, float(r), clean(c.get("label") or "")))
    _need(len(sides) <= 60 and len(circles) <= 12, "zu viele Seiten oder Kreise")
    _need(sides or circles, "weder „seiten“ noch „kreise“ angegeben")

    true_scale = blk.get("massstabsgetreu") is not False
    if true_scale:
        ratios = []
        for a, b, lab in sides:
            m = _LENGTH_RE.match(lab)
            if m:
                value = float(m.group(1).replace(",", ".")) * _UNIT_MM.get(m.group(2), 1.0)
                ratios.append(value / math.dist(pts[a], pts[b]))
        _need(not ratios or max(ratios) <= min(ratios) * 1.05,
              "Seitenbeschriftungen passen nicht zu den Koordinaten")

    right = []
    for name in blk.get("rechte_winkel") or []:
        v = point(name)
        nbrs = [b if a == v else a for a, b, _ in sides if v in (a, b)]
        _need(len(nbrs) >= 2, f"rechter Winkel bei {v}: dort treffen keine zwei Seiten aufeinander")
        pairs = [(p, q) for i, p in enumerate(nbrs) for q in nbrs[i + 1:]]
        dirs = lambda n: _unit(pts[n][0] - pts[v][0], pts[n][1] - pts[v][1])
        good = [(p, q) for p, q in pairs
                if abs(dirs(p)[0] * dirs(q)[0] + dirs(p)[1] * dirs(q)[1]) < 0.02]
        _need(good or not true_scale, f"bei {v} liegt kein rechter Winkel")
        right.append((v,) + (good or pairs)[0])

    xs = [x for x, _ in pts.values()] + [pts[m][0] + d * r for m, r, _ in circles for d in (-1, 1)]
    ys = [y for _, y in pts.values()] + [pts[m][1] + d * r for m, r, _ in circles for d in (-1, 1)]
    w_u, h_u = max(xs) - min(xs), max(ys) - min(ys)
    _need(w_u > 0 or h_u > 0, "Figur hat keine Ausdehnung")
    width = min(width, FIGURE_MAX_W)
    show = blk.get("ecken_zeigen") is not False
    bbox = (min(xs), min(ys), max(xs), max(ys))
    grid = None
    if blk.get("raster") is not None:
        grid = _grid_lines(blk["raster"], bbox)
        bbox = (grid[0][0], grid[1][0], grid[0][-1], grid[1][-1])

    def lay_out(scale: float) -> tuple:
        """Primitives at `scale` pt per coordinate unit, and their total size."""
        to_page = lambda p: ((p[0] - bbox[0]) * scale, (bbox[3] - p[1]) * scale)
        prims = _draw_figure(pts, sides, circles, right, show, to_page, scale, grid)
        x0, y0, x1, y1 = _bounds(prims)
        return prims, x1 - x0, y1 - y0

    unit_mm = blk.get("einheit_mm")
    if unit_mm is not None:
        unit_mm = parse_number(unit_mm)
        _need(unit_mm is not None and unit_mm > 0, "„einheit_mm“ muss größer als 0 sein")
        _need(true_scale, "„einheit_mm“ und „massstabsgetreu“: false widersprechen sich")
        unit_mm = float(unit_mm)

        def fits(mm: float) -> bool:
            _, w, h = lay_out(mm * MM)
            return w <= width - 4 and h <= FIGURE_MAX_H

        if not fits(unit_mm):
            low, high = 0.0, unit_mm
            for _ in range(30):
                mid = (low + high) / 2
                low, high = (mid, high) if fits(mid) else (low, mid)
            best = math.floor(low * 10) / 10
            _need(best > 0, "Figur passt auch verkleinert nicht an diese Stelle")
            raise _Invalid(f"Figur ist mit „einheit_mm“ {_decimal(unit_mm)} zu groß für diese "
                           f"Stelle; größter passender Wert: {_decimal(best)}")
        scale = unit_mm * MM
        _need(scale * max(w_u, h_u) >= 30, "Figur ist mit diesem „einheit_mm“ zu klein zum Lesen")
        prims = lay_out(scale)[0]
    else:
        # A worksheet figure needs about 80 x 60 mm. Very wide shapes and shapes side by
        # side may use more of the line so that their labels stay readable.
        stretch = max(1.0, w_u / h_u / 2 if h_u else 4.0, _side_by_side(pts, sides, circles))
        max_w = min(width - 30, 80 * MM * stretch)
        scale = min(max_w / w_u if w_u else math.inf, 60 * MM / h_u if h_u else math.inf)
        for _ in range(8):
            prims, total_w, _ = lay_out(scale)
            if total_w <= width - 4:
                break
            scale *= 0.82
        _need(total_w <= width - 4 and scale * max(w_u, h_u) >= 30,
              "Figur passt mit Beschriftungen nicht in die Breite")
    if grid:
        _need((grid[0][1] - grid[0][0]) * scale >= 2 * MM, "„raster“ ist zu fein zum Zählen")

    parts = []
    if show:
        parts.append(("Punkte " if len(pts) > 1 else "Punkt ") + ", ".join(plain(n) for n in pts))
    if sides:
        parts.append(f"{len(sides)} Strecken" if len(sides) > 1 else "eine Strecke")
    if circles:
        parts.append(f"{len(circles)} Kreise" if len(circles) > 1 else "ein Kreis")
    if right:
        parts.append("rechter Winkel bei " + ", ".join(v for v, _, _ in right))
    labs = [f"„{plain(l)}“" for *_, l in sides if l] + [f"„{plain(l)}“" for *_, l in circles if l]
    if labs:
        parts.append("Beschriftungen " + ", ".join(labs))
    if grid:
        parts.append("auf einem Raster")
    alt = "Geometrische Figur: " + "; ".join(parts) + "."
    if not true_scale:
        alt += " Nicht maßstabsgetreu."
    return prims, alt


def _decimal(v: float) -> str:
    return fmt_decimal(Fraction(v).limit_denominator(1000))


def _grid_lines(raw, bbox: tuple) -> tuple:
    """(x positions, y positions) of the grid: multiples of the step that enclose the figure."""
    step = parse_number(raw)
    _need(step is not None and step > 0, "„raster“ muss größer als 0 sein")
    out = []
    for lo, hi in ((bbox[0], bbox[2]), (bbox[1], bbox[3])):
        first = math.floor(Fraction(lo).limit_denominator(10**6) / step)
        last = math.ceil(Fraction(hi).limit_denominator(10**6) / step)
        last = max(last, first + 1)
        _need(last - first <= 60, "„raster“ ist zu fein (mehr als 60 Kästchen in einer Richtung)")
        out.append([float(k * step) for k in range(first, last + 1)])
    return tuple(out)


def _side_by_side(pts, sides, circles) -> int:
    """Number of separate shapes standing next to each other (disjoint horizontal ranges)."""
    parent = {n: n for n in pts}

    def root(n):
        while parent[n] != n:
            n = parent[n]
        return n

    for a, b, _ in sides:
        parent[root(a)] = root(b)
    spans = {}
    used = [(n, pts[n][0], pts[n][0]) for a, b, _ in sides for n in (a, b)]
    used += [(m, pts[m][0] - r, pts[m][0] + r) for m, r, _ in circles]
    for name, lo, hi in used:
        old = spans.get(root(name), (lo, hi))
        spans[root(name)] = (min(old[0], lo), max(old[1], hi))
    count, reach = 0, -math.inf
    for lo, hi in sorted(spans.values()):
        count += lo > reach
        reach = max(reach, hi)
    return count


def _draw_figure(pts, sides, circles, right, show, to_page, scale, grid=None) -> list:
    at = {n: to_page(p) for n, p in pts.items()}
    segs = [(at[a], at[b]) for a, b, _ in sides]
    rings = [(at[m], r * scale) for m, r, _ in circles]
    prims = [("ellipse", c[0] - r, c[1] - r, 2 * r, 2 * r, INK, 1.2, None) for c, r in rings]
    lines = list(segs)
    area, squares = None, []
    if grid:
        xs, ys = grid
        (left, top), (right_x, bottom) = to_page((xs[0], ys[-1])), to_page((xs[-1], ys[0]))
        area = (left, top, right_x, bottom)
        squares = [("line", to_page((x, ys[0]))[0], top, to_page((x, ys[0]))[0], bottom, 0.5, GRID)
                   for x in xs]
        squares += [("line", left, to_page((xs[0], y))[1], right_x, to_page((xs[0], y))[1],
                     0.5, GRID) for y in ys]
        prims = squares + [p[:6] + (2.0,) + p[7:] for p in prims]
    # On a grid the outline has to stand out clearly from the squares.
    stroke = 2.0 if grid else 1.2
    prims += [("line", a[0], a[1], b[0], b[1], stroke, INK) for a, b in segs]
    for v, p, q in right:
        o = at[v]
        u = _unit(at[p][0] - o[0], at[p][1] - o[1])
        w = _unit(at[q][0] - o[0], at[q][1] - o[1])
        d = min(9.0, 0.3 * math.dist(o, at[p]), 0.3 * math.dist(o, at[q]))
        c1, c3 = (o[0] + d * u[0], o[1] + d * u[1]), (o[0] + d * w[0], o[1] + d * w[1])
        c2 = (c1[0] + d * w[0], c1[1] + d * w[1])
        for a, b in ((c1, c2), (c2, c3)):
            prims.append(("line", a[0], a[1], b[0], b[1], 0.8, INK))
            lines.append((a, b))

    # Radius / diameter strokes are part of the figure, so labels must avoid them too.
    circle_labels = []
    for i, ((m, _, lab), (c, r)) in enumerate(zip(circles, rings)):
        if not lab:
            continue
        ang = math.radians(25 + 70 * sum(1 for other in circles[:i] if other[0] == m))
        d = (math.cos(ang), -math.sin(ang))
        kind = lab.strip()[:1].lower()
        if kind in ("r", "d"):
            a = (c[0] - r * d[0], c[1] - r * d[1]) if kind == "d" else c
            b = (c[0] + r * d[0], c[1] + r * d[1])
            prims.append(("line", a[0], a[1], b[0], b[1], 0.8, INK))
            lines.append((a, b))
            mid = (c[0] + r * d[0] / 2, c[1] + r * d[1] / 2)
            circle_labels.append((lab, mid, (-math.sin(ang), -math.cos(ang))))
        else:
            circle_labels.append((lab, (c[0] + r * d[0], c[1] + r * d[1]), d))

    dots = set()
    if show:
        dots = set(pts)
    else:
        dots = {m for m, _, _ in circles}
    for n in pts:
        if n in dots:
            x, y = at[n]
            prims.append(("ellipse", x - 1.8, y - 1.8, 3.6, 3.6, None, 0, INK))

    taken = [(x - 2, y - 2, x + 2, y + 2) for n, (x, y) in at.items() if n in dots]

    def free(box: tuple) -> bool:
        return (not any(_overlap(box, t) for t in taken)
                and not any(_seg_hits_box(a, b, box) for a, b in lines)
                and not any(_circle_hits_box(c[0], c[1], r, box) for c, r in rings))

    def place(lab: Box, box: tuple) -> None:
        if area and _overlap(box, area):  # keep grid lines out of the lettering
            # directly above the grid, so the backing never covers part of the outline
            prims.insert(len(squares), ("rect", box[0], box[1], lab.w, lab.h, None, 0, "FFFFFF"))
        prims.extend(lab.at(box[0], box[1]))

    def put(lab: Box, anchor: tuple, direction: tuple) -> None:
        dx, dy = direction
        base = abs(dx) * lab.w / 2 + abs(dy) * lab.h / 2 + 2
        # Walk outwards; if the preferred direction stays blocked, rotate it.
        for turn in (0, 30, -30, 60, -60, 90, -90, 180):
            t = math.radians(turn)
            ex, ey = dx * math.cos(t) - dy * math.sin(t), dx * math.sin(t) + dy * math.cos(t)
            for step in range(12):
                cx = anchor[0] + ex * (base + step * 2)
                cy = anchor[1] + ey * (base + step * 2)
                box = (cx - lab.w / 2, cy - lab.h / 2, cx + lab.w / 2, cy + lab.h / 2)
                if free(box):
                    taken.append(box)
                    place(lab, box)
                    return
        cx, cy = anchor[0] + dx * (base + 30), anchor[1] + dy * (base + 30)
        box = (cx - lab.w / 2, cy - lab.h / 2, cx + lab.w / 2, cy + lab.h / 2)
        taken.append(box)
        place(lab, box)

    centre = (sum(p[0] for p in at.values()) / len(at), sum(p[1] for p in at.values()) / len(at))

    def outward(mid: tuple, normal: tuple) -> tuple:
        nx, ny = normal
        plus = _inside(mid[0] + nx * 0.7, mid[1] + ny * 0.7, segs)
        minus = _inside(mid[0] - nx * 0.7, mid[1] - ny * 0.7, segs)
        if plus != minus:
            return (-nx, -ny) if plus else (nx, ny)
        dot = (mid[0] - centre[0]) * nx + (mid[1] - centre[1]) * ny
        return (-nx, -ny) if dot < 0 else (nx, ny)

    if show:
        for n, (x, y) in at.items():
            sx, sy = 0.0, 0.0
            for a, b, _ in sides:
                if n in (a, b):
                    u = _unit(at[b if a == n else a][0] - x, at[b if a == n else a][1] - y)
                    sx, sy = sx + u[0], sy + u[1]
            d = _unit(-sx, -sy)
            if d == (0.0, 0.0):
                d = _unit(x - centre[0], y - centre[1])
                if d == (0.0, 0.0):
                    d = (-0.7, 0.7)
            elif _inside(x + d[0] * 2, y + d[1] * 2, segs):  # reflex corner
                d = (-d[0], -d[1])
            put(line_box(n, 10, True), (x, y), d)
    for a, b, lab in sides:
        if lab:
            (ax, ay), (bx, by) = at[a], at[b]
            mid = ((ax + bx) / 2, (ay + by) / 2)
            u = _unit(bx - ax, by - ay)
            put(label_box(lab, 9.5, 110), mid, outward(mid, (-u[1], u[0])))
    for lab, anchor, direction in circle_labels:
        put(label_box(lab, 9.5, 110), anchor, direction)
    return prims


# ---- bar chart ---------------------------------------------------------------------------

def _nice_step(top: Fraction) -> Fraction:
    for exp in range(-3, 10):
        for base in (1, 2, 5):
            step = base * Fraction(10) ** exp
            if top / step <= 6:
                return step
    return top


def _saeulendiagramm(blk: dict, width: float):
    cats, vals = blk.get("kategorien"), blk.get("werte")
    _need(isinstance(cats, list) and 1 <= len(cats) <= 16, "1 bis 16 Kategorien erwartet")
    _need(isinstance(vals, list) and len(vals) == len(cats),
          "„werte“ und „kategorien“ sind nicht gleich lang")
    cats = [clean(c) for c in cats]
    values = []
    for v in vals:
        n = None if v is None else parse_number(v)
        _need(v is None or (n is not None and n >= 0), "Werte müssen Zahlen ab 0 oder null sein")
        values.append(n)
    top = blk.get("achse_max")
    step = blk.get("achse_schritt")
    if step is not None:
        step = parse_number(step)
        _need(step is not None and step > 0, "„achse_schritt“ muss größer als 0 sein")
    if top is not None:
        top = parse_number(top)
        _need(top is not None and top > 0, "„achse_max“ muss größer als 0 sein")
    else:
        peak = max((v for v in values if v is not None), default=Fraction(0))
        peak = peak or Fraction(10)
        step = step or _nice_step(peak)
        top = math.ceil(peak / step) * step
    step = step or _nice_step(top)
    _need(top / step <= 40, "zu viele Achsenschritte")
    _need((top / step).denominator == 1, "„achse_max“ ist kein Vielfaches von „achse_schritt“")
    _need(all(v is None or v <= top for v in values), "ein Wert ist größer als „achse_max“")

    width = min(width, 400.0)
    n_steps = int(top / step)
    ticks = [fmt_decimal(i * step) for i in range(n_steps + 1)]
    left = max(text_width(t, 8.5) for t in ticks) + 8
    plot_w = width - left - 4
    plot_h = 170.0
    col = plot_w / len(cats)
    unit = clean(blk.get("einheit") or "")
    prims = []
    y_top = 0.0
    if unit:
        u = label_box(unit, 9, width - 4, bold=True, align="left")
        prims += u.at(0, 0)
        y_top = u.h + 4
    y_top += 8
    y0 = y_top + plot_h
    gap_y = plot_h / n_steps
    for i, t in enumerate(ticks):
        y = y0 - i * gap_y
        if i:
            prims.append(("line", left, y, left + plot_w, y, 0.5, GRID))
        # With very fine steps only every k-th line is numbered; all lines stay drawn.
        every = max(1, math.ceil(10 / gap_y))
        if i % every == 0 and (i == n_steps or n_steps - i >= every) or i == n_steps:
            b = line_box(t, 8.5)
            prims += b.at(left - 5 - b.w, y - b.h / 2)
    show = blk.get("werte_zeigen") is True
    for i, v in enumerate(values):
        if v is None:
            continue
        x = left + i * col + col * 0.2
        h = float(v / top) * plot_h
        if h > 0:
            prims.append(("rect", x, y0 - h, col * 0.6, h, INK, 1.0, SHADE))
        if show:
            b = line_box(fmt_decimal(v), 9, True)
            prims += b.centred(x + col * 0.3, y0 - h - b.h / 2 - 1)
    prims.append(("line", left, y_top - 6, left, y0, 1.2, INK))
    prims.append(("line", left, y0, left + plot_w, y0, 1.2, INK))
    # Category labels: wrap to the column; very narrow columns use two alternating rows.
    rows = 1
    longest = max((text_width(w, 8) for c in cats for w in plain(c).split()), default=0)
    if longest > col - 2:
        rows = 2
    boxes = [label_box(c, 9 if rows == 1 else 8, rows * col - 3) for c in cats]
    row_h = max(b.h for b in boxes)
    for i, b in enumerate(boxes):
        cx = left + i * col + col / 2
        cx = max(b.w / 2, min(cx, width - b.w / 2))
        prims += b.at(cx - b.w / 2, y0 + 4 + (i % rows) * (row_h + 1))

    missing = [plain(c) for c, v in zip(cats, values) if v is None]
    alt = "Säulendiagramm" + (f" ({plain(unit)})" if unit else "")
    alt += ", Kategorien " + ", ".join(plain(c) for c in cats)
    alt += f"; Achse von 0 bis {fmt_decimal(top)} in Schritten von {fmt_decimal(step)}"
    if missing:
        alt += "; ohne Säule: " + ", ".join(missing)
    return prims, alt + "."


# ---- writing surfaces --------------------------------------------------------------------

def volksschule_row(school_year=None) -> float:
    """Height in points of one handwriting line including the gap below it."""
    return 3.8 * (5 if school_year is not None and school_year <= 1 else 4) * MM


def lineatur_drawing(kind: str, width: float, height: float, school_year=None) -> Drawing:
    """`karo` (5 mm squares) or `volksschule` (four-line handwriting system)."""
    height = max(20.0, min(float(height), 620.0))
    prims = []
    if kind == "karo":
        cell = 5 * MM
        cols, rows = max(2, int((width - 2) // cell)), max(2, round(height / cell))
        w, h = cols * cell, rows * cell
        prims += [("line", i * cell, 0.0, i * cell, h, 0.5, GRID) for i in range(cols + 1)]
        prims += [("line", 0.0, i * cell, w, i * cell, 0.5, GRID) for i in range(rows + 1)]
        alt = "Karierte Schreibfläche"
    else:
        band = (5 if school_year is not None and school_year <= 1 else 4) * MM
        row = volksschule_row(school_year)
        rows = max(2, round(height / row))
        w = width - 2
        for i in range(rows):
            y = i * row
            prims.append(("rect", 0.0, y + band, w, band, None, 0, LIGHT))
            prims += [("line", 0.0, y + k * band, w, y + k * band,
                       1.0 if k == 2 else 0.5, INK if k == 2 else GRID) for k in range(4)]
        alt = "Schreibzeilen mit Volksschul-Lineatur"
    w, h, prims = _normalise(prims, 0.5)
    return Drawing(w, h, prims, alt)


# ---- entry point -------------------------------------------------------------------------

_BUILDERS = {
    "bruchstreifen": _bruchstreifen,
    "number_line": _number_line,
    "zahlenstrahl": _number_line,
    "figur": _figur,
    "saeulendiagramm": _saeulendiagramm,
}


def _builder(kind):
    if kind in PICTURE_TYPES:
        from pictures import BUILDERS
        return BUILDERS[kind]
    if kind in EXERCISE_TYPES:
        from exercises import BUILDERS
        return BUILDERS[kind]
    return _BUILDERS[kind]


def build_drawing(blk: dict, width: float) -> Drawing:
    """Lay out a visual block for an available width in points. Never raises."""
    try:
        width = max(90.0, float(width))
        prims, alt = _builder(blk.get("type"))(blk, width)
        w, h, prims = _normalise(prims)
        _need(math.isfinite(w) and math.isfinite(h), "ungültige Zahlen")
        _need(w <= width + 6 and h <= 640, "Abbildung ist zu groß für die Seite")
    except _Invalid as exc:
        return Drawing(error=clean(exc))
    except Exception:  # model-written JSON: any surprise becomes a visible marker
        return Drawing(error="Angaben unvollständig oder unlesbar")
    custom = blk.get("beschreibung")
    return Drawing(w, h, prims, plain(custom) if custom else alt,
                   exact=blk.get("type") == "figur" and blk.get("einheit_mm") is not None)


# ---- SVG ---------------------------------------------------------------------------------

def _n(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _paint(stroke, width, fill) -> str:
    out = f' fill="#{fill}"' if fill else ' fill="none"'
    if stroke:
        out += f' stroke="#{stroke}" stroke-width="{_n(width)}"'
    return out


def to_svg(d: Drawing) -> str:
    """Inline SVG, one user unit = 1pt. Shrinks with a narrow container, never grows."""
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" role="img" '
           f'aria-label="{escape(d.alt, quote=True)}" viewBox="0 0 {_n(d.width)} {_n(d.height)}" '
           f'style="display:block;width:{_n(d.width)}pt;'
           f'max-width:{"none" if d.exact else "100%"};height:auto;'
           'font-family:Arial,Helvetica,sans-serif;'
           '-webkit-print-color-adjust:exact;print-color-adjust:exact">']
    for p in d.items:
        k = p[0]
        if k == "line":
            _, x1, y1, x2, y2, w, color = p
            if not w:
                continue
            out.append(f'<line x1="{_n(x1)}" y1="{_n(y1)}" x2="{_n(x2)}" y2="{_n(y2)}" '
                       f'stroke="#{color}" stroke-width="{_n(w)}"/>')
        elif k == "rect":
            _, x, y, w, h, stroke, sw, fill = p
            out.append(f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(w)}" height="{_n(h)}"'
                       f'{_paint(stroke, sw, fill)}/>')
        elif k == "ellipse":
            _, x, y, w, h, stroke, sw, fill = p
            out.append(f'<ellipse cx="{_n(x + w / 2)}" cy="{_n(y + h / 2)}" rx="{_n(w / 2)}" '
                       f'ry="{_n(h / 2)}"{_paint(stroke, sw, fill)}/>')
        elif k == "polygon":
            _, pts, stroke, sw, fill = p
            joined = " ".join(f"{_n(x)},{_n(y)}" for x, y in pts)
            out.append(f'<polygon points="{joined}"{_paint(stroke, sw, fill)}/>')
        elif k == "path":
            _, cmds, stroke, sw, fill = p
            data = "".join(c[0] + " ".join(_n(v) for v in c[1:]) for c in cmds)
            ends = ' stroke-linecap="round" stroke-linejoin="round"' if stroke else ""
            out.append(f'<path d="{data}" fill-rule="evenodd"{_paint(stroke, sw, fill)}{ends}/>')
        else:
            _, x, y, w, h, s, size, bold, *left = p
            weight = ' font-weight="700"' if bold else ""
            out.append(f'<text x="{_n(x + 1 if left else x + w / 2)}" '
                       f'y="{_n(y + h / 2 + size * 0.35)}" font-size="{_n(size)}" '
                       f'text-anchor="{"start" if left else "middle"}" fill="#{INK}"{weight}>'
                       f'{escape(clean(s), quote=True)}</text>')
    out.append("</svg>")
    return "".join(out)
