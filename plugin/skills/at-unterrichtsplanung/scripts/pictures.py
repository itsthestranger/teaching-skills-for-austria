# Copyright 2026 Phillip Stranger
# SPDX-License-Identifier: Apache-2.0

"""Pictures for children: naming grids, counting sets, illustrated word lists, cut-out cards
and composed scenes. Builders for visuals.build_drawing(); same primitives, same rule for
invalid input (a German reason, never a wrong or silently missing picture).

The drawings live in plugin/data/bilder: `woerter.json` (German word, article, plural, topic)
and `formen.json` (vector outlines in a 72-unit square, in colour and as line art). They are
converted by data-pipeline/build_bilder.py; most come from OpenMoji (CC BY-SA 4.0), so a
document showing one names the source in its footer (see lesson_common.footer_text).
"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache

from visuals import INK, LIGHT, MM, Box, _bounds, _need, clean, label_box, shift, text_width

ARTICLE_COLOURS = {"der": "2F6DB5", "die": "C8322B", "das": "3F8F3A"}


# ---- SVG path data -----------------------------------------------------------------------

_PATH_TOKEN = re.compile(r"([MmLlHhVvCcSsQqTtAaZz])|([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)")
_ARITY = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


def _arc(x1, y1, rx, ry, phi, large, sweep, x2, y2) -> list:
    """Elliptical arc as cubic Béziers (SVG 1.1, appendix F.6)."""
    if (x1, y1) == (x2, y2):
        return []
    if not rx or not ry:
        return [("L", x2, y2)]
    rx, ry, phi = abs(rx), abs(ry), math.radians(phi)
    cos, sin = math.cos(phi), math.sin(phi)
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    xp, yp = cos * dx + sin * dy, -sin * dx + cos * dy
    lam = (xp / rx) ** 2 + (yp / ry) ** 2
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * yp * yp - ry * ry * xp * xp
    co = math.sqrt(max(0.0, num / (rx * rx * yp * yp + ry * ry * xp * xp)))
    co = -co if large == sweep else co
    cxp, cyp = co * rx * yp / ry, -co * ry * xp / rx
    cx, cy = cos * cxp - sin * cyp + (x1 + x2) / 2, sin * cxp + cos * cyp + (y1 + y2) / 2
    a1 = math.atan2((yp - cyp) / ry, (xp - cxp) / rx)
    a2 = math.atan2((-yp - cyp) / ry, (-xp - cxp) / rx)
    delta = a2 - a1
    if sweep and delta < 0:
        delta += 2 * math.pi
    elif not sweep and delta > 0:
        delta -= 2 * math.pi
    n = max(1, math.ceil(abs(delta) / (math.pi / 2) - 1e-9))
    step = delta / n
    k = 4 / 3 * math.tan(step / 4)

    def point(ux, uy):
        return cx + rx * ux * cos - ry * uy * sin, cy + rx * ux * sin + ry * uy * cos

    out = []
    for i in range(n):
        a, b = a1 + i * step, a1 + (i + 1) * step
        out.append(("C", *point(math.cos(a) - k * math.sin(a), math.sin(a) + k * math.cos(a)),
                    *point(math.cos(b) + k * math.sin(b), math.sin(b) - k * math.cos(b)),
                    *point(math.cos(b), math.sin(b))))
    out[-1] = out[-1][:5] + (x2, y2)
    return out


def _split_flags(data: str) -> str:
    """Arc flags may be written without separators ("0 01.5.5"): put spaces around them."""
    def arc(m):
        num = r"[\s,]*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)"
        one = re.compile(num * 3 + r"[\s,]*([01])[\s,]*([01])" + num * 2)
        return m.group(1) + " ".join(" ".join(g.groups()) for g in one.finditer(m.group(2)))
    return re.sub(r"([Aa])([^A-DF-Za-df-z]*)", arc, data)


def parse_path(data: str) -> list:
    """SVG path data -> absolute M/L/C/Z commands. ValueError if it is not path data."""
    data = _split_flags(str(data))
    if _PATH_TOKEN.sub("", data).strip(" ,\t\r\n"):
        raise ValueError("unlesbare Pfadangabe")
    tokens = [(m.group(1), m.group(2)) for m in _PATH_TOKEN.finditer(data)]
    out, i = [], 0
    x = y = sx = sy = 0.0
    prev, ctrl = "", (0.0, 0.0)
    cmd = ""
    while i < len(tokens):
        if tokens[i][0]:
            cmd = tokens[i][0]
            i += 1
        elif not cmd or cmd in "Zz":
            raise ValueError("Zahl ohne Befehl")
        up, rel = cmd.upper(), cmd.islower()
        n = _ARITY[up]
        args = [float(t[1]) for t in tokens[i:i + n] if t[1] is not None]
        if len(args) != n or (not out and up != "M"):
            raise ValueError("unvollständige Pfadangabe")
        i += n
        if up == "Z":
            out.append(("Z",))
            x, y = sx, sy
        elif up == "A":
            ex, ey = (args[5] + x, args[6] + y) if rel else args[5:]
            out += _arc(x, y, *args[:3], bool(args[3]), bool(args[4]), ex, ey)
            x, y = ex, ey
        else:
            if up == "H":
                args = [args[0] + (x if rel else 0), y]
            elif up == "V":
                args = [x, args[0] + (y if rel else 0)]
            elif rel:
                args = [v + (y if j % 2 else x) for j, v in enumerate(args)]
            if up in "MLHV":
                out.append(("M" if up == "M" else "L", *args))
                if up == "M":
                    sx, sy = args
                    cmd = "l" if rel else "L"
            elif up in "CS":
                if up == "S":
                    first = (2 * x - ctrl[0], 2 * y - ctrl[1]) if prev in "CS" and prev else (x, y)
                    args = [*first, *args]
                out.append(("C", *args))
                ctrl = (args[2], args[3])
            else:
                if up == "T":
                    q = (2 * x - ctrl[0], 2 * y - ctrl[1]) if prev in "QT" and prev else (x, y)
                    args = [*q, *args]
                qx, qy, ex, ey = args
                out.append(("C", x + 2 / 3 * (qx - x), y + 2 / 3 * (qy - y),
                            ex + 2 / 3 * (qx - ex), ey + 2 / 3 * (qy - ey), ex, ey))
                ctrl = (qx, qy)
            x, y = args[-2:]
        prev = up
    return out


# ---- library -----------------------------------------------------------------------------

def _load(name: str) -> dict:
    from lesson_common import _plugin_root
    path = _plugin_root() / "data" / "bilder" / name
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


@lru_cache(maxsize=1)
def words() -> dict:
    return _load("woerter.json")


@lru_cache(maxsize=1)
def _shapes() -> dict:
    return _load("formen.json")


def key_of(name) -> str:
    """Dictionary key for "igel", "Igel" or "der Igel"."""
    key = " ".join(str(name or "").split()).lower()
    if key not in words():
        key = re.sub(r"^(der|die|das) ", "", key)
    return key


def _entry(name) -> tuple[str, dict]:
    key = key_of(name)
    _need(key in words() and key in _shapes(),
          f"Bild „{clean(name)}“ gibt es nicht (Suche: plugin/scripts/bilder.py)")
    return key, words()[key]


@lru_cache(maxsize=256)
def _raw(key: str, line_art: bool) -> tuple:
    """(prims in library units, bounding box)"""
    prims = [("path", parse_path(d), stroke, width, fill)
             for d, fill, stroke, width in _shapes()[key]["linie" if line_art else "farbe"]]
    pads = [(p[3] / 2 if p[2] else 0) for p in prims]
    boxes = [_bounds([p]) for p in prims]
    return prims, (min(b[0] - w for b, w in zip(boxes, pads)),
                   min(b[1] - w for b, w in zip(boxes, pads)),
                   max(b[2] + w for b, w in zip(boxes, pads)),
                   max(b[3] + w for b, w in zip(boxes, pads)))


def _scaled(prims, f, dx, dy, flip=False) -> list:
    def pt(c):
        return (c[0], *(v * f + dy if i % 2 else (-v if flip else v) * f + dx
                        for i, v in enumerate(c[1:])))
    return [("path", [pt(c) for c in p[1]], p[2], max(0.5, p[3] * f) if p[2] else 0, p[4])
            for p in prims]


def picture(name, w: float, h: float, line_art=False, flip=False, fill=False) -> Box:
    """A picture cropped to its outline and fitted into w x h. Small motifs are not blown up
    beyond the library's own proportions unless `fill` is set."""
    key, _ = _entry(name)
    prims, (x0, y0, x1, y1) = _raw(key, line_art)
    f = min(w / (x1 - x0), h / (y1 - y0))
    if not fill:
        f = min(f, max(w, h) / 46)
    bw, bh = (x1 - x0) * f, (y1 - y0) * f
    return Box(bw, bh, _scaled(prims, f, (x1 if flip else -x0) * f, -y0 * f, flip))


def with_article(entry: dict) -> str:
    return f"{entry['artikel']} {entry['wort']}".strip()


# ---- shared option handling ----------------------------------------------------------------

def _number(blk, key, default, low, high):
    v = blk.get(key, default)
    _need(not isinstance(v, bool) and isinstance(v, (int, float)) and low <= v <= high,
          f"„{key}“ muss zwischen {low} und {high} liegen")
    return v


def _choice(blk, key, options):
    v = str(blk.get(key) or options[0]).lower()
    _need(v in options, f"„{key}“ muss {', '.join(options)} sein")
    return v


def _items(blk, key, most) -> list:
    raw = blk.get(key)
    _need(isinstance(raw, list) and 1 <= len(raw) <= most, f"„{key}“ braucht 1 bis {most} Einträge")
    out = []
    for r in raw:
        r = r if isinstance(r, dict) else {"bild": r}
        _need(r.get("bild") or r.get("text") or r.get("wort"), f"leerer Eintrag in „{key}“")
        out.append(r)
    return out


# ---- bilder: grid of pictures ---------------------------------------------------------------

def _caption(entry, item, mode, size, w) -> list:
    """Lines under a picture; None is a line to write on."""
    if item.get("text") is not None:
        return [clean(t) for t in str(item["text"]).split("\n")]
    if mode == "keine":
        return []
    if mode == "linie":
        return [None]
    article, word, plural = entry["artikel"], entry["wort"], entry["plural"]
    if mode == "wort":
        return [with_article(entry)]
    _need(article, f"„{word}“ hat keinen Artikel")
    if mode == "artikel":
        return [f"______ {word}"]
    if mode == "artikelwahl":
        return [word, ("der", "die", "das")]
    _need(plural and plural != "-", f"„{word}“ hat keine Mehrzahl")
    return [f"{article} {word}", None]


def _bilder(blk: dict, width: float):
    width -= 4  # the margin _normalise() adds
    items = _items(blk, "bilder", 40)
    line_art = _choice(blk, "stil", ("farbe", "umriss")) == "umriss"
    mode = _choice(blk, "beschriftung", ("wort", "linie", "artikel", "mehrzahl", "keine",
                                          "artikelwahl"))
    size = _number(blk, "schrift", 13, 8, 24)
    edge = _number(blk, "groesse_mm", 24, 10, 90) * MM
    cols = blk.get("spalten")
    if cols is None:
        most = min(max(1, int((width + 8) // max(edge + 14, 104))), 5)
        cols = math.ceil(len(items) / math.ceil(len(items) / most))  # no lone last picture
    _need(type(cols) is int and 1 <= cols <= 8, "„spalten“ muss zwischen 1 und 8 liegen")
    cell = width / cols
    edge = min(edge, cell - 10)
    _need(edge >= 24, "zu viele Spalten für diese Breite")
    colour = blk.get("artikelfarben") is True
    prims, names, y = [], [], 0.0
    for r in range(0, len(items), cols):
        row, bottom = items[r:r + cols], 0.0
        for c, item in enumerate(row):
            entry = {"artikel": "", "wort": "", "plural": ""}
            cx, top = (c + 0.5) * cell, y
            if item.get("bild"):
                key, entry = _entry(item["bild"])
                art = picture(key, edge, edge, line_art)
                prims += art.at(cx - art.w / 2, y + edge - art.h)
                names.append(entry["wort"])
                top = y + edge + 5
            if blk.get("nummeriert") is True:
                n = label_box(f"{r + c + 1}.", size, 40, bold=True)
                prims += n.at(c * cell, y)
            for text in _caption(entry, item, mode, size, cell - 8):
                if isinstance(text, tuple):  # words to choose from, with room to circle one
                    gap = min(cell / 3.1, 46)
                    top += 6
                    for i, word in enumerate(text):
                        lab = label_box(word, size, gap)
                        prims += lab.at(cx + (i - 1) * gap - lab.w / 2, top)
                    top += size * 1.3 + 8
                elif text is None:
                    top += 9 * MM
                    half = min(cell - 12, max(edge + 20, 90)) / 2
                    prims.append(("line", cx - half, top, cx + half, top, 0.8, INK))
                    top += 3
                else:
                    lab = label_box(text, size, cell - 6)
                    prims += lab.at(cx - lab.w / 2, top)
                    top += lab.h
            if colour and entry["artikel"] in ARTICLE_COLOURS and mode in ("wort", "mehrzahl"):
                prims.append(("rect", cx - 16, top + 1, 32, 3, None, 0,
                              ARTICLE_COLOURS[entry["artikel"]]))
                top += 4
            bottom = max(bottom, top)
        y = bottom + 10
    prims.append(("rect", 0, 0, width, 0.1, None, 0, None))
    # In a naming task the alt text must not hand out the answer.
    alt = ("Bilder: " + ", ".join(names)) if mode in ("wort", "keine", "mehrzahl") \
        else f"{len(names)} Bilder zum Benennen"
    return prims, alt


# ---- menge: a set to count --------------------------------------------------------------------

def _mengen(blk: dict, width: float, line_art: bool):
    """Several sets side by side, each with a line for its number."""
    items = _items(blk, "mengen", 12)
    size = _number(blk, "schrift", 13, 8, 24)
    cols = blk.get("spalten", 3)
    _need(type(cols) is int and 1 <= cols <= 4, "„spalten“ muss zwischen 1 und 4 liegen")
    cell = width / cols
    step = min(_number(blk, "groesse_mm", 9, 6, 15) * MM + 3, (cell - 32) / 5)
    prims, names, y = [], [], 0.0
    for r in range(0, len(items), cols):
        row = items[r:r + cols]
        for i in row:
            _need(type(i.get("anzahl")) is int and 1 <= i["anzahl"] <= 20,
                  "„anzahl“ muss zwischen 1 und 20 liegen")
        high = max(math.ceil(i["anzahl"] / 5) for i in row) * step
        for c, item in enumerate(row):
            key, entry = _entry(item.get("bild"))
            names.append(entry["wort"])
            x = c * cell + 18
            prims += label_box(f"{chr(97 + r + c)})", size * 0.85, 40).at(c * cell + 1, y)
            for i in range(item["anzahl"]):
                prims += picture(key, step - 3, step - 3, line_art).centred(
                    x + (i % 5 + 0.5) * step, y + (i // 5 + 0.5) * step)
            base = y + high + 9 * MM
            prims.append(("line", x, base, x + min(70, 5 * step), base, 0.8, INK))
        y += high + 9 * MM + 14
    prims.append(("rect", 0, 0, width, 0.1, None, 0, None))
    return prims, "Bilder zum Zählen: " + ", ".join(names)


def _menge(blk: dict, width: float):
    width -= 4  # the margin _normalise() adds
    line_art = _choice(blk, "stil", ("farbe", "umriss")) == "umriss"
    edge = _number(blk, "groesse_mm", 11, 6, 30) * MM
    if blk.get("mengen") is not None:
        return _mengen(blk, width, line_art)
    key, entry = _entry(blk.get("bild"))
    groups = blk.get("gruppen")
    step = edge + 4
    prims = []
    if groups is not None:
        _need(isinstance(groups, list) and 1 <= len(groups) <= 12
              and all(type(g) is int and 1 <= g <= 20 for g in groups),
              "„gruppen“ braucht 1 bis 12 Zahlen von 1 bis 20")
        x = y = row_h = 0.0
        for g in groups:
            cols = g if g <= 3 else math.ceil(math.sqrt(g))
            rows = math.ceil(g / cols)
            w, h = cols * step + 10, rows * step + 10
            if x and x + w > width:
                x, y, row_h = 0.0, y + row_h + 10, 0.0
            prims.append(("rect", x, y, w, h, INK, 0.8, None))
            for i in range(g):
                art = picture(key, edge, edge, line_art)
                prims += art.centred(x + 5 + (i % cols + 0.5) * step,
                                     y + 5 + (i // cols + 0.5) * step)
            x, row_h = x + w + 12, max(row_h, h)
        return prims, f"{len(groups)} Gruppen mit Bildern: {entry['wort']}"
    count = blk.get("anzahl")
    _need(type(count) is int and 1 <= count <= 100, "„anzahl“ muss zwischen 1 und 100 liegen")
    gap = 8.0  # after five: sets are easier to take in at a glance
    per_row = 10 if 10 * step + gap <= width else 5
    for i in range(count):
        c, r = i % per_row, i // per_row
        art = picture(key, edge, edge, line_art)
        prims += art.centred((c + 0.5) * step + (gap if c >= 5 else 0), (r + 0.5) * step)
    return prims, f"Bilder zum Zählen: {entry['wort']}"


# ---- bildwoerter: illustrated word list ---------------------------------------------------------

def _bildwoerter(blk: dict, width: float):
    width -= 4  # the margin _normalise() adds
    items = _items(blk, "woerter", 20)
    line_art = _choice(blk, "stil", ("farbe", "umriss")) == "umriss"
    size = _number(blk, "schrift", 12, 8, 20)
    edge = _number(blk, "groesse_mm", 15, 8, 40) * MM
    cols = blk.get("spalten", 1 if len(items) < 5 or width < 330 else 2)
    _need(cols in (1, 2) and type(cols) is int, "„spalten“ muss 1 oder 2 sein")
    has_art = any(i.get("bild") for i in items)
    cell = (width - 14 * (cols - 1)) / cols
    indent = edge + 10 if has_art else 0.0
    room = cell - indent
    _need(room >= 70, "zu schmal für eine Wörterliste")
    prims, names, y = [], [], 0.0
    for r in range(0, len(items), cols):
        cells = []
        for item in items[r:r + cols]:
            art, head = None, clean(item.get("wort") or "")
            if item.get("bild"):
                key, entry = _entry(item["bild"])
                art = picture(key, edge, edge, line_art)
                if not head:
                    head = with_article(entry)
                    if entry["artikel"] and entry["plural"] not in ("", "-", entry["wort"]):
                        head += f", die {entry['plural']}"
            _need(head, "ein Wort ohne Bild braucht „wort“")
            names.append(head)
            title = label_box(head, size, room, bold=True, align="left")
            note = label_box(item.get("text") or "", size, room, align="left")
            cells.append((art, title, note))
        height = max(max(a.h if a else 0, t.h + n.h) for a, t, n in cells)
        for c, (art, title, note) in enumerate(cells):
            x = c * (cell + 14)
            if art:
                prims += art.centred(x + edge / 2, y + height / 2)
            top = y + (height - title.h - note.h) / 2
            prims += title.at(x + indent, top) + note.at(x + indent, top + title.h)
        y += height + 8
    return prims, "Wörterliste: " + "; ".join(names)


# ---- karten: cards to cut out ----------------------------------------------------------------------

def _karten(blk: dict, width: float):
    width -= 4  # the margin _normalise() adds
    items = _items(blk, "karten", 40)
    line_art = _choice(blk, "stil", ("farbe", "umriss")) == "umriss"
    size = _number(blk, "schrift", 16, 8, 40)
    cols = blk.get("spalten", 4)
    _need(type(cols) is int and 1 <= cols <= 6, "„spalten“ muss zwischen 1 und 6 liegen")
    h = _number(blk, "hoehe_mm", 40, 20, 100) * MM
    colour = blk.get("artikelfarben") is True
    rows = math.ceil(len(items) / cols)
    _need(rows * h <= 700, f"zu hoch für eine Seite; höchstens {int(700 // h) * cols} Karten "
          "je Block, dann „page_break“")
    w = width / cols
    prims, names = [], []
    for i, item in enumerate(items):
        x, y = i % cols * w, i // cols * h
        prims.append(("rect", x, y, w, h, "8A9299", 0.7, None))
        lab = label_box(item.get("text") or "", size, w - 12)
        _need(lab.h <= h - 8, f"Kartentext zu lang: „{clean(item.get('text'))[:30]}“")
        if item.get("bild"):
            room = h - 16 - (lab.h + 4 if lab.h else 0)
            art = picture(item["bild"], w - 16, room, line_art)
            names.append(_entry(item["bild"])[1]["wort"])
            prims += art.centred(x + w / 2, y + 8 + room / 2)
            prims += lab.at(x + (w - lab.w) / 2, y + h - lab.h - 6)
        else:
            prims += lab.centred(x + w / 2, y + h / 2)
            names.append(clean(item.get("text")))
        article = str(item.get("text") or "").split(" ")[0]
        if colour and article in ARTICLE_COLOURS:
            prims.append(("rect", x + w / 2 - 20, y + (h + lab.h) / 2 + 3 if not item.get("bild")
                          else y + h - 5, 40, 3, None, 0, ARTICLE_COLOURS[article]))
    return prims, "Karten zum Ausschneiden: " + ", ".join(names)


# ---- bildszene: several pictures in one place ---------------------------------------------------------

# Where something rests on / hangs under a picture, as a fraction of its height from the top.
_SURFACE = {"sessel": 0.56, "bett": 0.36, "sofa": 0.55, "fauteuil": 0.55, "schaukel": 0.78,
            "teich": 0.55}
_UNDERSIDE = {"tisch": 0.2, "sessel": 0.68, "bett": 0.72, "schaukel": 0.85}
_OPENING = {"schachtel": 0.3, "kübel": 0.2, "nest": 0.45}
RELATIONS = ("auf", "unter", "neben", "links", "rechts", "vor", "hinter", "über", "in", "zwischen")
_GROUND = {"wiese": ("DDEFD3", "EAF4FB"), "zimmer": ("E9DFD2", "F8F5F0"),
           "schnee": ("FFFFFF", "DFEAF3"), "wasser": ("CFE6F5", "F1F8FC"),
           "strasse": ("D9DBDD", "EDF4FA"), "keiner": (None, None)}


def _place(item, box: Box, done: dict, order: list):
    """Left/top position of `box` from its relation to an already placed picture, plus the
    index it is drawn at."""
    rel = str(item["wo"]).lower().replace("ueber", "über")
    _need(rel in RELATIONS, f"„wo“ muss {', '.join(RELATIONS)} sein")
    refs = item.get("bezug")
    refs = refs if isinstance(refs, list) else [refs]
    names = [str(r if r in done else key_of(r)) for r in refs]
    for n in names:
        _need(n in done, f"„bezug“ {clean(n)} muss vorher in „teile“ stehen")
    key, x, y, w, h = done[names[0]]
    last = len(order)
    mid = x + (w - box.w) / 2
    if rel == "zwischen":
        _need(len(names) == 2, "„zwischen“ braucht zwei Einträge in „bezug“")
        a, b = sorted((done[n] for n in names), key=lambda d: d[1])
        gap = b[1] - (a[1] + a[3])
        _need(gap >= box.w, "zwischen den beiden Bildern ist zu wenig Platz")
        return a[1] + a[3] + (gap - box.w) / 2, max(a[2] + a[4], b[2] + b[4]) - box.h, last
    if rel == "auf":
        return mid, y + h * _SURFACE.get(key, 0.0) - box.h + 1, last
    if rel == "über":
        return mid, y - box.h - 6 * MM, last
    if rel == "unter":
        _need(key in _UNDERSIDE, f"unter „{key}“ ist kein Platz; „wo“ geht nur bei "
              + ", ".join(_UNDERSIDE))
        _need(box.h <= h * (1 - _UNDERSIDE[key]) + 1 and box.w <= w * 0.9,
              f"„{clean(item.get('bild'))}“ ist zu groß für den Platz unter „{key}“ (höchstens "
              f"{h * (1 - _UNDERSIDE[key]) / MM:.0f} mm)")
        return mid, y + h - box.h, last
    if rel == "in":
        _need(key in _OPENING, "„in“ geht nur bei " + ", ".join(_OPENING))
        _need(box.w <= w * 0.8, f"„{clean(item.get('bild'))}“ ist zu breit für „{key}“")
        # Drawn before the container, so that its front hides the lower part.
        return mid, y + h * _OPENING[key] - box.h * 0.7, order.index(names[0])
    if rel == "hinter":
        # Must stick out, or the picture would show nothing "behind" at all.
        _need(box.h > h * 1.15 or box.w > w * 1.15,
              f"„{clean(item.get('bild'))}“ wäre hinter „{key}“ nicht zu sehen; größer zeichnen")
        return mid + w * 0.2, y + h - box.h - 2 * MM, order.index(names[0])
    if rel == "vor":
        _need(box.h < h, f"„{clean(item.get('bild'))}“ würde „{key}“ verdecken; kleiner zeichnen")
        return mid, y + h - box.h + 4 * MM, last
    left = rel == "links"
    return (x - box.w - 4 * MM if left else x + w + 4 * MM), y + h - box.h, last


def _bildszene(blk: dict, width: float):
    line_art = _choice(blk, "stil", ("farbe", "umriss")) == "umriss"
    w_mm = _number(blk, "breite", 150, 30, 165)
    h_mm = _number(blk, "hoehe", 70, 20, 180)
    f = min(1.0, (width - 4) / (w_mm * MM)) * MM
    W, H = w_mm * f, h_mm * f
    parts = blk.get("teile")
    _need(isinstance(parts, list) and 1 <= len(parts) <= 40, "„teile“ braucht 1 bis 40 Einträge")
    ground = str(blk.get("hintergrund") or "keiner").lower().replace("ß", "ss")
    _need(ground in _GROUND, f"„hintergrund“ muss {', '.join(_GROUND)} sein")
    horizon = H * _number(blk, "horizont", 0.6, 0.1, 0.95)
    order, art, done, names = [], {}, {}, []
    for n, item in enumerate(parts):
        _need(isinstance(item, dict), "jedes Teil braucht „bild“ oder „pfad“")
        if item.get("pfad"):
            # Own shape in millimetres; `fuellung` a colour or null, `strich` in mm or 0.
            try:
                cmds = parse_path(item["pfad"])
            except ValueError as exc:
                _need(False, str(exc))
            colour = str(item.get("fuellung") or "").lstrip("#").upper()
            _need(not colour or re.fullmatch(r"[0-9A-F]{6}", colour), "„fuellung“ braucht #RRGGBB")
            pen = _number(item, "strich", 0.6, 0, 5)
            name = str(item.get("name") or f"form {n}")
            art[name] = [("path", [(c[0], *(v * f for v in c[1:])) for c in cmds],
                          "000000" if pen else None, pen * f, None if line_art else colour or None)]
            box = _bounds(art[name])
            _need(box[0] >= -1 and box[1] >= -1 and box[2] <= W + 1 and box[3] <= H + 1,
                  "ein „pfad“ ragt aus der Szene")
            done[name] = (name, box[0], box[1], box[2] - box[0], box[3] - box[1])
            order.append(name)
            continue
        key, entry = _entry(item.get("bild"))
        size = _number(item, "groesse", 25, 4, 170) * f
        box = picture(key, 1e6, size, line_art, item.get("spiegeln") is True, fill=True)
        name = str(item.get("name") or key)
        if name in done:
            name = f"{name} {n}"
        at = len(order)
        if item.get("wo"):
            x, y, at = _place(item, box, done, order)
        else:
            x = _number(item, "x", w_mm / 2, 0, w_mm) * f - box.w / 2
            y = _number(item, "y", h_mm * 0.85, 0, h_mm) * f - box.h
        _need(x >= -1 and y >= -1 and x + box.w <= W + 1 and y + box.h <= H + 1,
              f"„{entry['wort']}“ ragt aus der Szene")
        done[name] = (key, x, y, box.w, box.h)
        art[name] = box.at(x, y)
        order.insert(at, name)
        names.append(entry["wort"])
    soil, sky = _GROUND[ground]
    prims = []
    if sky and not line_art:
        prims += [("rect", 0, 0, W, horizon, None, 0, sky), ("rect", 0, horizon, W, H - horizon,
                                                             None, 0, soil)]
    if sky:
        prims.append(("line", 0, horizon, W, horizon, 0.7, "8A9299"))
    for name in order:
        prims += art[name]
    size = _number(blk, "schrift", 11, 8, 20)
    for lab in blk.get("beschriftungen") or []:
        _need(isinstance(lab, dict) and isinstance(lab.get("ort"), list) and len(lab["ort"]) == 2,
              "eine Beschriftung braucht „ort“ [x, y]")
        goal = lab.get("ziel")
        if isinstance(goal, str):
            goal = goal if goal in done else key_of(goal)
            _need(goal in done, f"Beschriftung: „{clean(goal)}“ ist nicht in der Szene")
            _, x, y, w, h = done[goal]
            tx, ty = x + w / 2, y + h / 2
        else:
            _need(isinstance(goal, list) and len(goal) == 2, "eine Beschriftung braucht „ziel“")
            tx, ty = (_number({"ziel": v}, "ziel", 0, 0, 200) * f for v in goal)
        lx, ly = (_number({"ort": v}, "ort", 0, 0, 200) * f for v in lab["ort"])
        if lab.get("text"):
            box = label_box(lab["text"], size, W / 2)
        else:
            box = Box(34 * MM, 8 * MM, [("line", 2, 7 * MM, 32 * MM, 7 * MM, 0.8, INK)])
        lx = min(max(lx, box.w / 2 + 2), W - box.w / 2 - 2)
        ly = min(max(ly, box.h / 2 + 2), H - box.h / 2 - 2)
        # The leader starts at the edge of the label that faces the target.
        if not lab.get("text"):
            box.h, box.prims = 2.0, [("line", 2, 1, box.w - 2, 1, 0.8, INK)]
        sx = min(max(tx, lx - box.w / 2), lx + box.w / 2)
        sy = ly + box.h / 2 + 1 if ty > ly + box.h / 2 else ly - box.h / 2 - 1 \
            if ty < ly - box.h / 2 else ly
        if not lab.get("text"):  # the leader runs into the end of the writing line
            sx, sy = (lx - box.w / 2 + 2 if tx < lx else lx + box.w / 2 - 2), ly
        prims += [("line", sx, sy, tx, ty, 0.8, INK),
                  ("ellipse", tx - 1.6, ty - 1.6, 3.2, 3.2, None, 0, INK)]
        if lab.get("text"):
            prims.append(("rect", lx - box.w / 2 - 2, ly - box.h / 2 - 1, box.w + 4, box.h + 2,
                          INK, 0.6, "FFFFFF"))
        prims += box.centred(lx, ly)
    if blk.get("rahmen", True) is not False:
        prims.append(("rect", 0, 0, W, H, "8A9299", 0.8, None))
    if blk.get("beschriftungen") and any(not l.get("text") for l in blk["beschriftungen"]):
        return prims, "Bild zum Beschriften"
    return prims, "Bild mit: " + ", ".join(names or ["eigener Zeichnung"])


BUILDERS = {"bilder": _bilder, "menge": _menge, "bildwoerter": _bildwoerter, "karten": _karten,
            "bildszene": _bildszene}
