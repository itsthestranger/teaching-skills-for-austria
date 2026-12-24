#!/usr/bin/env python3
"""Practice-sheet generator: a short order becomes worksheet(s) plus answer key.

    python3 uebungen.py auftrag.json -o uebung.json

All numbers and puzzle structures are produced here, from a seed, so that the answer key
cannot disagree with the sheet. The output is an ordinary material source (see
references/materialdatei.md) for render_documents.py.

Exit codes: 0 written, 2 the order is invalid or cannot be met (reason on stderr). Never
emits fewer tasks than ordered, and never a task twice.

Pure stdlib, offline, deterministic.
"""
from __future__ import annotations

import argparse
import itertools
import json
import random
import re
import sys
from fractions import Fraction
from math import comb, gcd
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "skills" / "at-unterrichtsplanung" / "scripts"))

import kompetenz as K  # noqa: E402
import pruefe_aufgaben  # noqa: E402
import pruefe_verankerung  # noqa: E402
from visuals import EXERCISE_TYPES, PICTURE_TYPES, build_drawing, fmt_int, text_width  # noqa: E402

WOERTERBUCH = HERE.parent / "data" / "bilder" / "woerter.json"
NAME_ZEILE = "Name: ______________________    Datum: ______________"


class AuftragFehler(ValueError):
    """The order is invalid or cannot be met; the message is German."""


def _soll(cond, text: str) -> None:
    if not cond:
        raise AuftragFehler(text)


def _zahl(p: dict, name: str, default, lo: int, hi: int) -> int:
    v = p.get(name, default)
    _soll(type(v) is int and lo <= v <= hi, f"„{name}“ muss eine ganze Zahl von {lo} bis {hi} sein.")
    return v


def _wahl(p: dict, name: str, default, erlaubt: tuple):
    v = p.get(name, default)
    _soll(any(v == e and type(v) is type(e) for e in erlaubt),
          f"„{name}“ muss eines von {', '.join(json.dumps(e, ensure_ascii=False) for e in erlaubt)} sein.")
    return v


def _wortliste(p: dict, name: str, most: int = 30) -> list:
    v = p.get(name)
    _soll(isinstance(v, list) and 1 <= len(v) <= most and all(isinstance(x, str) and x.strip()
          for x in v), f"„{name}“ braucht 1 bis {most} Einträge (Texte).")
    return [x.strip() for x in v]


class Kontext:
    def __init__(self, jahr: int, mathe: bool, woerter: dict | None):
        self.jahr, self.mathe, self._woerter = jahr, mathe, woerter
        self.rng = random.Random(0)
        self.paar = random.Random(0)  # the same for both variants of an exercise
        self.benutzt: set = set()    # tasks already on this sheet
        self.verboten: set = set()   # tasks of the other variant
        self.start = 0               # letters already used by drawings of this exercise

    def folge(self, muster: list, n: int) -> list:
        """Which cells are given, for `n` puzzles: easy ones first (many given at the
        bottom), and the same for sheet A and B, so that both are equally hard."""
        wahl = [m for _ in range(n) for m in self.paar.sample(muster, len(muster))][:n]

        def grundzahl(z) -> bool:  # bottom row (0, c) of a wall, inner field "a" of a triangle
            return len(z) == 1 if isinstance(z, str) else z[0] == 0

        return sorted(wahl, key=lambda m: -sum(map(grundzahl, m)))

    @property
    def schrift(self) -> float:
        return 15.0 if self.jahr <= 2 else 14.0 if self.jahr <= 4 else 12.0

    @property
    def lineatur(self) -> str:
        return "volksschule" if self.jahr <= 2 else "linien"

    @property
    def woerter(self) -> dict:
        if self._woerter is None:
            try:
                self._woerter = json.loads(WOERTERBUCH.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise AuftragFehler(f"Bilderwörterbuch nicht lesbar ({WOERTERBUCH}).") from exc
        return self._woerter

    def waehle(self, kandidaten: list, anzahl: int) -> list:
        """`anzahl` keys out of `kandidaten`, not yet on the sheet and, if the pool allows
        it, not on the other variant either."""
        frei = [k for k in kandidaten if k not in self.benutzt]
        _soll(len(frei) >= anzahl, f"Nur {len(frei)} verschiedene Aufgaben möglich, "
              f"{anzahl} verlangt. Weniger Aufgaben oder größeren Zahlenraum wählen.")
        neu = [k for k in frei if k not in self.verboten]
        if len(neu) >= anzahl:
            out = self.rng.sample(neu, anzahl)
        else:
            rest = [k for k in frei if k in self.verboten]
            out = neu + self.rng.sample(rest, anzahl - len(neu))
            self.rng.shuffle(out)
        self.benutzt.update(out)
        return out

    def gemischt(self, werte: list) -> list:
        """A shuffled copy that differs from the input whenever that is possible."""
        out = list(werte)
        for _ in range(50):
            self.rng.shuffle(out)
            if out != list(werte):
                break
        return out


def _ergebnis(blocks: list, ergebnis, **extra) -> dict:
    return dict(blocks=blocks, ergebnis=ergebnis, **extra)


def _gitter(items: list, spalten: int, ctx: Kontext) -> dict:
    """A grid of short items; fewer columns if the longest item would wrap."""
    def breite(s: str) -> float:
        frac = re.sub(r"⟦[^⟧]*⟧", "000", s)
        return text_width(re.sub(r"_{3,9}", "______", frac), ctx.schrift) + 14
    widest = max(breite(i) for i in items)
    while spalten > 1 and widest > 460 / spalten:
        spalten -= 1
    return {"type": "aufgabengitter", "items": items, "spalten": spalten, "nummeriert": False}


RASTER = "Siehe unten, gleiche Anordnung wie am Arbeitsblatt."


def _raster_loesung(items: list, spalten: int, ctx: Kontext) -> dict:
    return {"type": "group", "blocks": [_gitter(items, spalten, ctx)]}


def _fett(x) -> str:
    return f"**{x}**"


# ---- rechnen / einmaleins ----------------------------------------------------------------

def _uebergang(op: str, a: int, b: int) -> str:
    """"mit", "ohne" or "" (neither: the ones add up to exactly ten)."""
    if op == "+":
        if a % 10 + b % 10 > 10:
            return "mit"
        x, y = a, b
        while x or y:
            if x % 10 + y % 10 > 9:
                return ""
            x, y = x // 10, y // 10
        return "ohne"
    if a % 10 < b % 10:
        return "mit" if a % 10 else ""
    x, y = a, b
    while x or y:
        if x % 10 < y % 10:
            return ""
        x, y = x // 10, y // 10
    return "ohne"


def _passt(op: str, a: int, b: int, r: int, bis: int, z, rest: bool) -> bool:
    if op == "+":
        ok = a + b <= bis
    elif op == "-":
        ok = a - b >= 1 and a <= bis
    elif op == "·":
        ok = a * b <= bis
    else:
        ok = b * a + r <= bis  # a = quotient, b = divisor
    return ok and (z is None or op not in "+-" or _uebergang(op, a, b) == z)


def _kandidaten(op: str, bis: int, z, rest: bool, rng) -> list:
    """Operand tuples without trivial cases; all of them for small ranges, else a sample."""
    out = []
    if op in "+-":
        klein = max(1, bis // 20) if bis > 100 else 1
        if bis <= 200:
            paare = ((a, b) for a in range(1, bis + 1) for b in range(1, bis + 1))
        else:
            paare = ((rng.randint(klein, bis), rng.randint(klein, bis)) for _ in range(60000))
        for a, b in paare:
            if _passt(op, a, b, 0, bis, z, False) and (bis < 20 or max(a, b) >= bis // 10):
                out.append((op, a, b, 0))
    else:
        grenze = min(1000, max(10, bis // 10))
        for x in range(2, 11):
            for y in range(2, min(grenze, bis // x) + 1):
                if op == "·":
                    out += [(op, x, y, 0)] + ([(op, y, x, 0)] if y > 10 else [])
                elif not rest:
                    out.append((op, y, x, 0))
                else:
                    out += [(op, y, x, r) for r in range(1, x) if x * y + r <= bis]
    return list(dict.fromkeys(out))


def _trivial(op: str, bis: int) -> list:
    """Last resort when the range is too small: at most one of these per exercise."""
    if op == "·":
        return [(op, a, 1, 0) for a in range(2, min(bis, 10) + 1)]
    if op == ":":
        return [(op, a, 1, 0) for a in range(2, min(bis, 10) + 1)]
    if op == "-":
        return [(op, a, a, 0) for a in range(1, min(bis, 10) + 1)]
    return [(op, a, 0, 0) for a in range(1, min(bis, 10) + 1)]


def _groesse(k: tuple) -> tuple:
    op, a, b, r = k
    return ({"+": a + b, "-": a, "·": a * b, ":": a * b + r}[op], a, b)


def _schluessel(k: tuple) -> tuple:
    op, a, b, r = k
    return (op, *sorted((a, b)), r) if op in "+·" else k


def _streue(pool: list, q: int, ctx: Kontext) -> list:
    """`q` tasks spread over the difficulty range of the pool."""
    pool = sorted(pool, key=_groesse)
    out = []
    for i in range(q):
        teil = pool[i * len(pool) // q:(i + 1) * len(pool) // q]
        neu = [k for k in teil if _schluessel(k) not in ctx.verboten]
        out.append(ctx.rng.choice(neu or teil))
    return out


def _paare(op: str, q: int, bis: int, z, rest: bool, ctx: Kontext) -> list:
    alle = _kandidaten(op, bis, z, rest, ctx.rng)
    ctx.rng.shuffle(alle)
    einmal: dict = {}
    for k in alle:
        if _schluessel(k) not in ctx.benutzt:
            einmal.setdefault(_schluessel(k), k)
    pool = list(einmal.values())
    if len(pool) < q:  # commuted twins only when there is no other way
        pool = [k for k in alle if k not in ctx.benutzt and _schluessel(k) not in ctx.benutzt]
    zusatz = []
    if len(pool) == q - 1 and z is None and not rest:
        zusatz = [k for k in _trivial(op, bis) if _schluessel(k) not in ctx.benutzt][:1]
    _soll(len(pool) + len(zusatz) >= q,
          f"Für „{op}“ bis {bis} gibt es mit diesen Vorgaben nur {len(pool) + len(zusatz)} "
          f"verschiedene Aufgaben, {q} verlangt.")
    out = (_streue(pool, q - len(zusatz), ctx) if pool else []) + zusatz
    ctx.benutzt.update(_schluessel(k) for k in out)
    return out


def _zeile(k: tuple, luecke: str, ctx: Kontext) -> tuple:
    """(printed item, solved item, number that fills the blank, assertion)."""
    op, a, b, r = k
    if op == ":":
        links, rechts, erg = a * b + r, b, a
    else:
        links, rechts, erg = a, b, {"+": a + b, "-": a - b, "·": a * b}[op]
    zeichen = "−" if op == "-" else op
    zahlen = (links, rechts, erg)
    teile = [fmt_int(x) for x in zahlen]
    if r:
        printed = f"{teile[0]} : {teile[1]} = ____ Rest ____"
        solved = f"{teile[0]} : {teile[1]} = {_fett(teile[2])} Rest {_fett(r)}"
        return printed, solved, None, f"{links} = {erg} * {rechts} + {r}"
    leer = 2 if luecke == "ergebnis" else ctx.rng.choice((0, 1, 2))
    zeigen = [t if i != leer else "____" for i, t in enumerate(teile)]
    loesen = [t if i != leer else _fett(t) for i, t in enumerate(teile)]
    fmt = "{} " + zeichen + " {} = {}"
    return (fmt.format(*zeigen), fmt.format(*loesen), zahlen[leer],
            f"{links} {op} {rechts} = {erg}")


def _aufgaben_zeilen(keys: list, luecke: str, spalten: int, ctx: Kontext, auftrag: str) -> dict:
    zeilen = [_zeile(k, luecke, ctx) for k in keys]
    return _ergebnis(
        [_gitter([z[0] for z in zeilen], spalten, ctx)], RASTER, auftrag=auftrag,
        visual=_raster_loesung([z[1] for z in zeilen], spalten, ctx),
        zahlen=[z[2] for z in zeilen if z[2] is not None], pruefung=[z[3] for z in zeilen])


def _aufwand(k: tuple) -> tuple:
    """How much mental work an item takes: digits that are not zero, then carrying, then size."""
    op, a, b, *_ = k
    ziffern = sum(z != "0" for z in f"{a}{b}")
    return (ziffern, _hat_uebertrag(op, [a, b]) if op in "+-" else False, a + b)


def t_rechnen(p: dict, ctx: Kontext) -> dict:
    ops = p.get("operationen", ["+", "-"])
    _soll(isinstance(ops, list) and ops and all(o in ("+", "-", "·", ":") for o in ops)
          and len(set(ops)) == len(ops), "„operationen“ ist eine Liste aus +, -, ·, :.")
    bis = _zahl(p, "bis", 100, 5, 1_000_000)
    n = _zahl(p, "anzahl", 12, 1, 60)
    spalten = _zahl(p, "spalten", 3, 1, 6)
    z = _wahl(p, "zehneruebergang", None, (None, "ohne", "mit"))
    luecke = _wahl(p, "luecke", "ergebnis", ("ergebnis", "beliebig"))
    rest = _wahl(p, "rest", False, (True, False))
    _soll(z is None or any(o in "+-" for o in ops), "„zehneruebergang“ gilt nur für + und -.")
    _soll(not rest or ":" in ops, "„rest“ gilt nur für die Operation „:“.")
    anteile = [n // len(ops) + (i < n % len(ops)) for i in range(len(ops))]
    keys = []
    for op, q in zip(ops, anteile):
        if q:
            keys += _paare(op, q, bis, z, rest and op == ":", ctx)
    if bis > 20:  # "3 + 89" is an unusual way to write it
        keys = [(k[0], k[2], k[1], *k[3:]) if k[0] == "+" and k[1] < 10 < k[2] else k
                for k in keys]
    # Easy thirds first; the operations stay mixed within a third.
    ctx.rng.shuffle(keys)
    keys.sort(key=_aufwand)
    drittel = -(-len(keys) // 3)
    keys = [k for s in range(0, len(keys), drittel)
            for k in ctx.rng.sample(keys[s:s + drittel], len(keys[s:s + drittel]))]
    return _aufgaben_zeilen(keys, luecke, spalten, ctx,
                            "Rechne aus." if luecke == "ergebnis" else "Welche Zahl fehlt?")


def t_einmaleins(p: dict, ctx: Kontext) -> dict:
    reihen = p.get("reihen")
    _soll(isinstance(reihen, list) and reihen and all(type(r) is int and 2 <= r <= 12 for r in reihen)
          and len(set(reihen)) == len(reihen), "„reihen“ braucht verschiedene Zahlen von 2 bis 12.")
    richtung = _wahl(p, "richtung", "gemischt", ("mal", "in", "gemischt"))
    n = _zahl(p, "anzahl", 20, 1, 60)
    spalten = _zahl(p, "spalten", 3, 1, 6)
    arten = {"mal": ["·"], "in": [":"], "gemischt": ["·", ":"]}[richtung]

    def key(op, k, r):  # ("·", k, r) is "k · r"; (":", k, r) is "k*r : r"
        return (op, k, r, 0)

    gruppen = [[key(op, k, r) for k in range(2, 11)] for r in reihen for op in arten]
    trivial = [key(op, 1, r) for r in reihen for op in arten]
    ctx.rng.shuffle(gruppen)
    keys: list = []

    def nimm(gruppe, streng) -> bool:
        frei = [k for k in gruppe if _schluessel(k) not in ctx.benutzt]
        if not streng:  # commuted twins (3·4 and 4·3) once nothing else is left
            frei = [k for k in gruppe if k not in ctx.benutzt]
        if not frei:
            return False
        neu = [k for k in frei if _schluessel(k) not in ctx.verboten]
        k = ctx.rng.choice(neu or frei)
        keys.append(k)
        ctx.benutzt.update({k, _schluessel(k)})
        return True

    for streng in (True, False):
        weiter = True
        while weiter and len(keys) < n:
            weiter = False
            for g in gruppen:
                if len(keys) < n:
                    weiter = nimm(g, streng) or weiter
    if len(keys) == n - 1:
        nimm(trivial, False)
    _soll(len(keys) == n, f"Mit diesen Reihen gibt es nur {len(keys)} verschiedene Rechnungen, "
          f"{n} verlangt.")
    ctx.rng.shuffle(keys)
    auftrag = {"mal": "Rechne die Malaufgaben aus.", "in": "Rechne die Geteiltaufgaben aus.",
               "gemischt": "Rechne aus. Achte auf das Zeichen: mal oder geteilt?"}[richtung]
    return _aufgaben_zeilen(keys, "ergebnis", spalten, ctx, auftrag)


# ---- Zahlenmauer / Rechendreieck ---------------------------------------------------------

def _loese(felder: dict, regeln: list) -> tuple:
    """Constraint propagation over (sum, part, part) rules: (all values, subtraction steps)
    or (None, 0). Solving this way proves that the blanks have exactly one solution."""
    werte, minus = dict(felder), 0
    while True:
        offen = [(s, a, b) for s, a, b in regeln
                 if sum(x not in werte for x in (s, a, b)) == 1]
        if not offen:
            break
        # additions first, so that `minus` counts only unavoidable subtractions
        s, a, b = next((r for r in offen if r[0] not in werte), offen[0])
        if s not in werte:
            werte[s] = werte[a] + werte[b]
        else:
            fehlt = a if a not in werte else b
            werte[fehlt] = werte[s] - werte[b if fehlt == a else a]
            minus += 1
    ok = all(s in werte and a in werte and b in werte for s, a, b in regeln)
    return (werte, minus) if ok else (None, 0)


def _muster(zellen: list, regeln: list, anzahl_vorgaben: int) -> list:
    """(given cells, subtraction steps) for every solvable choice of given cells."""
    out = []
    for vorgabe in itertools.combinations(zellen, anzahl_vorgaben):
        werte, minus = _loese({z: 1 for z in vorgabe}, regeln)
        if werte is not None:
            out.append((vorgabe, minus))
    return out


def _stufen(muster: list, schwierigkeit: str) -> list:
    hoechst = max(m for _, m in muster)
    if schwierigkeit == "leicht":
        return [v for v, m in muster if m == 0]
    if schwierigkeit == "mittel":
        return [v for v, m in muster if 0 < m < max(2, hoechst - 1)]
    return [v for v, m in muster if m >= max(2, hoechst - 1)]


def t_zahlenmauer(p: dict, ctx: Kontext) -> dict:
    stufen = _zahl(p, "stufen", 3, 3, 4)
    bis = _zahl(p, "bis", 20, 4, 100_000)
    n = _zahl(p, "anzahl", 6, 1, 12)
    schw = _wahl(p, "schwierigkeit", "mittel", ("leicht", "mittel", "schwer"))
    _soll(bis >= 2 ** (stufen - 1), f"Für {stufen} Stufen muss „bis“ mindestens {2 ** (stufen - 1)} sein.")
    zellen = [(r, c) for r in range(stufen) for c in range(stufen - r)]
    regeln = [((r, c), (r - 1, c), (r - 1, c + 1)) for r, c in zellen if r]
    muster = _stufen(_muster(zellen, regeln, stufen), schw)

    def mauer(basis):
        reihen = [list(basis)]
        while len(reihen[-1]) > 1:
            u = reihen[-1]
            reihen.append([u[i] + u[i + 1] for i in range(len(u) - 1)])
        return reihen

    gewichte = [comb(stufen - 1, i) for i in range(stufen)]
    pool: dict = {}
    for _ in range(6000):
        ziel = ctx.rng.randint(max(2 ** (stufen - 1), bis // 3), bis)
        basis, rest = [], ziel
        for i in ctx.rng.sample(range(stufen), stufen):
            spaeter = sum(gewichte) - gewichte[i] - sum(gewichte[j] for j, _ in basis)
            hoch = max(1, (rest - spaeter) // gewichte[i])
            v = ctx.rng.randint(1, max(1, min(hoch, 2 * ziel // 2 ** (stufen - 1) + 1)))
            basis.append((i, v))
            rest -= v * gewichte[i]
        b = tuple(v for _, v in sorted(basis))
        if mauer(b)[-1][0] <= bis:
            pool.setdefault(("mauer", *min(b, b[::-1])), b)
    keys = ctx.waehle(list(pool), n)
    keys.sort(key=lambda k: mauer(pool[k])[-1][0])
    folge = ctx.folge(muster, len(keys))
    frage, loesung, zahlen, pruefung = [], [], [], []
    for i, k in enumerate(keys):
        voll = mauer(pool[k])
        vorgabe = set(folge[i % len(folge)])
        frage.append([[v if (r, c) in vorgabe else None for c, v in enumerate(reihe)]
                      for r, reihe in enumerate(voll)])
        loesung.append(voll)
        zahlen += [voll[r][c] for r, c in zellen if (r, c) not in vorgabe]
        pruefung += [f"{voll[r - 1][c]} + {voll[r - 1][c + 1]} = {voll[r][c]}" for r, c in zellen if r]
    block = {"type": "zahlenmauer", "mauern": frage, "spalten": 3}
    return _ergebnis(
        [block], "Siehe ausgefüllte Mauern (ergänzte Steine grau).",
        auftrag="Rechne die Zahlenmauern. Zwei Steine nebeneinander ergeben zusammen den Stein darüber.",
        visual={**block, "mauern": loesung, "vorgabe": frage, "klein": True},
        zahlen=zahlen, pruefung=pruefung)


def t_rechendreieck(p: dict, ctx: Kontext) -> dict:
    bis = _zahl(p, "bis", 20, 4, 100_000)
    n = _zahl(p, "anzahl", 6, 1, 12)
    schw = _wahl(p, "schwierigkeit", "mittel", ("leicht", "mittel", "schwer"))
    zellen = ["a", "b", "c", "ab", "bc", "ca"]
    regeln = [("ab", "a", "b"), ("bc", "b", "c"), ("ca", "c", "a")]
    muster = _muster(zellen, regeln, 3)
    if schw == "leicht":
        muster = [v for v, m in muster if m == 0]
    elif schw == "mittel":
        muster = [v for v, m in muster if m in (1, 2)]
    else:
        muster = [v for v, m in muster if m >= 2]
    hoch = bis - 1
    pool: dict = {}
    for _ in range(6000):
        w = [ctx.rng.randint(1, min(hoch, max(3, bis * 2 // 3))) for _ in range(3)]
        if max(w[0] + w[1], w[1] + w[2], w[2] + w[0]) <= bis:
            pool.setdefault(("dreieck", *sorted(w)), w)
    keys = ctx.waehle(list(pool), n)
    keys.sort(key=lambda k: sum(k[1:]))
    folge = ctx.folge(muster, len(keys))
    frage, loesung, zahlen, pruefung = [], [], [], []
    for i, k in enumerate(keys):
        a, b, c = pool[k]
        werte = {"a": a, "b": b, "c": c, "ab": a + b, "bc": b + c, "ca": c + a}
        vorgabe = folge[i % len(folge)]
        zeig = {z: werte[z] if z in vorgabe else None for z in zellen}
        frage.append({"innen": [zeig["a"], zeig["b"], zeig["c"]],
                      "aussen": [zeig["ab"], zeig["bc"], zeig["ca"]]})
        loesung.append({"innen": [a, b, c], "aussen": [a + b, b + c, c + a]})
        zahlen += [werte[z] for z in zellen if z not in vorgabe]
        pruefung += [f"{a} + {b} = {a + b}", f"{b} + {c} = {b + c}", f"{c} + {a} = {c + a}"]
    block = {"type": "rechendreieck", "dreiecke": frage, "spalten": 3}
    return _ergebnis(
        [block], "Siehe ausgefüllte Dreiecke (ergänzte Zahlen fett).",
        auftrag="Rechne die Rechendreiecke. Zwei Zahlen innen ergeben zusammen die Zahl außen "
                "daneben.",
        visual={**block, "dreiecke": loesung, "vorgabe": frage, "klein": True},
        zahlen=zahlen, pruefung=pruefung)


# ---- Zahlenfolge -------------------------------------------------------------------------

def t_zahlenfolge(p: dict, ctx: Kontext) -> dict:
    n = _zahl(p, "anzahl", 6, 1, 14)
    bis = _zahl(p, "bis", 100, 10, 1_000_000)
    schritte = p.get("schritte", [2, 5, 10])
    _soll(isinstance(schritte, list) and schritte
          and all(type(s) is int and s >= 1 for s in schritte), "„schritte“ braucht Zahlen ab 1.")
    richtung = _wahl(p, "richtung", "vorwaerts", ("vorwaerts", "rueckwaerts", "gemischt"))
    gruppen = []
    for s in schritte:
        _soll(5 * s <= bis, f"Schritt {s} ist für „bis“ {bis} zu groß.")
        hoch = bis - 5 * s
        starts = set(range(0, hoch + 1, s))
        if len(starts) < n:  # few multiples: any start, still counting in equal steps
            starts |= set(range(0, min(hoch, 2000) + 1))
        starts = sorted(starts)
        if len(starts) > 400:
            starts = ctx.rng.sample(starts, 400)
        arten = {"vorwaerts": [1], "rueckwaerts": [-1], "gemischt": [1, -1]}[richtung]
        gruppen.append([("folge", a, s, d) for a in starts for d in arten])
    keys: list = []
    for i in range(n):
        for j in range(len(gruppen)):
            g = [k for k in gruppen[(i + j) % len(gruppen)] if k not in ctx.benutzt]
            if g:
                keys += ctx.waehle(g, 1)
                break
    _soll(len(keys) == n, f"Nicht genug verschiedene Zahlenfolgen bis {bis}.")
    frage, loesung, zahlen, pruefung = [], [], [], []
    for _, start, s, d in keys:
        folge = [start + i * s for i in range(6)][::d]
        texte = [fmt_int(x) for x in folge]
        frage.append(", ".join(texte[:3] + ["____"] * 3))
        loesung.append(", ".join(texte[:3] + [_fett(x) for x in texte[3:]]))
        zahlen += folge[3:]
        zeichen = "+" if d > 0 else "-"
        pruefung += [f"{folge[i]} {zeichen} {s} = {folge[i + 1]}" for i in range(5)]
    return _ergebnis([_gitter(frage, 1, ctx)], RASTER, auftrag="Wie geht es weiter? Setze die Zahlenfolgen fort.",
                     visual=_raster_loesung(loesung, 1, ctx), zahlen=zahlen, pruefung=pruefung)


# ---- schriftliches Rechnen ---------------------------------------------------------------

def _hat_uebertrag(op: str, zahlen: list) -> bool:
    spalten = max(len(str(z)) for z in zahlen)
    ziffern = [[z // 10 ** i % 10 for z in zahlen] for i in range(spalten)]
    if op == "+":
        return any(sum(s) > 9 for s in ziffern)
    return any(a < b for a, b in ziffern)


def t_schriftlich(p: dict, ctx: Kontext) -> dict:
    op = _wahl(p, "operation", "+", ("+", "-", "·", ":"))
    n = _zahl(p, "anzahl", 6, 1, 24)
    standard = {"+": [3, 3], "-": [3, 3], "·": [3, 1], ":": [3, 1]}[op]
    stellen = p.get("stellen", standard)
    _soll(isinstance(stellen, list) and all(type(s) is int and 1 <= s <= 6 for s in stellen)
          and (len(stellen) == 2 or (op == "+" and 2 <= len(stellen) <= 4)),
          "„stellen“ braucht die Stellenzahl jeder Zahl, z. B. [4, 3] (bei + bis zu vier).")
    ueber = _wahl(p, "uebertrag", None, (None, True, False))
    rest = _wahl(p, "rest", False, (True, False))
    null = _wahl(p, "null_im_ergebnis", None, (None, True, False))
    _soll(ueber is None or op in "+-", "„uebertrag“ gilt nur für + und -.")
    lage = _wahl(p, "teilprodukte", None, (None, "multiplikator", "faktor", "einer", "null"))
    _soll(lage is None or (op == "·" and stellen[1] > 1),
          "„teilprodukte“ gilt nur für · mit mehrstelligem Multiplikator.")
    _soll(not rest or op == ":", "„rest“ gilt nur für die Operation „:“.")
    _soll(null is None or op == ":", "„null_im_ergebnis“ gilt nur für die Operation „:“.")
    if op == "-":
        _soll(stellen[0] >= stellen[1], "Bei - braucht die erste Zahl mindestens so viele Stellen.")
    if op == "·":
        _soll(stellen[1] <= 3, "Der Multiplikator hat höchstens 3 Stellen.")
    if op == ":":
        _soll(stellen[1] <= 2 and stellen[0] > stellen[1], "Bei : z. B. stellen [4, 1] oder [4, 2].")

    def zahl(k: int) -> int:
        return ctx.rng.randint(10 ** (k - 1) if k > 1 else 2, 10 ** k - 1)

    pool: dict = {}
    for _ in range(200_000):
        if len(pool) >= max(60, 4 * n):
            break
        if op == "·":
            a = zahl(stellen[0])
            b = int("".join(str(ctx.rng.randint(2, 9)) for _ in range(stellen[1])))
            zahlen = [a, b]
        elif op == ":":
            d = ctx.rng.randint(2, 9) if stellen[1] == 1 else ctx.rng.randint(11, 99)
            unten, oben = 10 ** (stellen[0] - 1), 10 ** stellen[0] - 1
            q = ctx.rng.randint(max(2, -(-unten // d)), max(2, oben // d))
            r = ctx.rng.randint(1, d - 1) if rest else 0
            a = q * d + r
            if not unten <= a <= oben:
                continue
            if null is not None and ("0" in str(q)[1:-1]) != null:
                continue
            zahlen = [a, d]
        else:
            zahlen = [zahl(k) for k in stellen]
            if op == "-" and zahlen[0] <= zahlen[1]:
                continue
            if ueber is not None and _hat_uebertrag(op, zahlen) != ueber:
                continue
        schluessel = ("s", op, *(sorted(zahlen) if op == "+" else zahlen))
        pool.setdefault(schluessel, zahlen)
    keys = ctx.waehle(list(pool), n)
    aufgaben, ergebnisse, pruefung, zahlenliste = [], [], [], []
    for i, k in enumerate(keys):
        z = pool[k]
        aufgaben.append({"operation": op, "zahlen": z, "loesung": False,
                         **({"teilprodukte": lage} if lage else {})})
        if op == ":":
            q, r = divmod(z[0], z[1])
            ergebnisse.append(f"{chr(97 + i % 26)}) {fmt_int(q)}" + (f" Rest {r}" if r else ""))
            pruefung.append(f"{z[0]} = {q} * {z[1]} + {r}")
            if not rest:
                zahlenliste.append(q)
        else:
            erg = sum(z) if op == "+" else z[0] - z[1] if op == "-" else z[0] * z[1]
            ergebnisse.append(f"{chr(97 + i % 26)}) {fmt_int(erg)}")
            sign = {"+": " + ", "-": " - ", "·": " * "}[op]
            pruefung.append(f"{sign.join(str(x) for x in z)} = {erg}")
            zahlenliste.append(erg)
    spalten = _zahl(p, "spalten", 3 if op in "+-" else 2, 1, 6)
    # rows of drawings as separate blocks, so that a long set can break across pages
    bloecke, loesungen = [], []
    for start in range(0, n, spalten * 3):
        teil = aufgaben[start:start + spalten * 3]
        block = {"type": "schriftlich", "aufgaben": teil, "spalten": spalten}
        if n > 1:
            block["start"] = start
        bloecke.append(block)
        loesungen.append({**block, "klein": True,
                          "aufgaben": [{**a, "loesung": True} for a in teil]})
    wort = {"+": "Addiere", "-": "Subtrahiere", "·": "Multipliziere", ":": "Dividiere"}[op]
    text = ",   ".join(ergebnisse)
    if op == "·" and stellen[1] > 1 and lage is None:
        text += ". Wo die Teilprodukte stehen, ist je nach Schulbuch verschieden."
    return _ergebnis(bloecke, text, auftrag=f"{wort} schriftlich.",
                     visual=loesungen, zahlen=zahlenliste, pruefung=pruefung)


# ---- Uhr ---------------------------------------------------------------------------------

STUNDEN = ("eins", "zwei", "drei", "vier", "fünf", "sechs", "sieben", "acht", "neun", "zehn",
           "elf", "zwölf")


def t_uhr(p: dict, ctx: Kontext) -> dict:
    genau = _wahl(p, "genauigkeit", "viertel", ("stunde", "halbe", "viertel", "fuenf", "minute"))
    modus = _wahl(p, "modus", "ablesen", ("ablesen", "einzeichnen"))
    n = _zahl(p, "anzahl", 8, 1, 16)
    minuten = list(range(0, 60, {"stunde": 60, "halbe": 30, "viertel": 15, "fuenf": 5, "minute": 1}[genau]))
    stunden = list(range(1, 13))
    _soll(len(minuten) * 12 >= n, f"Bei Genauigkeit „{genau}“ gibt es nur {len(minuten) * 12} Uhrzeiten.")
    # spread the minute values: as equal a share of each as possible
    reihenfolge = ctx.rng.sample(minuten, len(minuten))
    keys: list = []
    i = 0
    while len(keys) < n:
        m = reihenfolge[i % len(minuten)]
        schon = {k[1] for k in keys}
        frei = [("uhr", h, m) for h in stunden if h not in schon and ("uhr", h, m) not in ctx.benutzt]
        frei = frei or [("uhr", h, m) for h in stunden if ("uhr", h, m) not in ctx.benutzt]
        if frei:
            keys += ctx.waehle(frei, 1)
        i += 1
        _soll(i < 2000, "Nicht genug verschiedene Uhrzeiten.")
    ctx.rng.shuffle(keys)

    def lesarten(h, m) -> str:
        text = f"{h}:{m:02d} oder {(h + 12) % 24}:{m:02d} Uhr"
        return text + (f" (halb {STUNDEN[h % 12]})" if m == 30 else "")

    zeiten = [f"{h}:{m:02d}" for _, h, m in keys]
    block = {"type": "uhr", "uhren": [{"zeit": z} for z in zeiten], "spalten": 4}
    if modus == "ablesen":
        block["beschriftung"] = "linie"
        auftrag = "Wie spät ist es? Schreib die Uhrzeit auf die Linie."
    else:
        block.update(beschriftung="zeit", zeiger=False)
        auftrag = ("Zeichne die Zeiger ein. Der kurze Zeiger zeigt die Stunde, der lange Zeiger "
                   "die Minuten.")
    loesung = {"type": "uhr", "spalten": 4, "beschriftung": "zeit", "klein": True,
               "uhren": [{"zeit": z} for z in zeiten]}
    ergebnis = ",   ".join(f"{chr(97 + i)}) {lesarten(h, m)}" if n > 1 else lesarten(h, m)
                           for i, (_, h, m) in enumerate(keys))
    return _ergebnis([block], ergebnis, auftrag=auftrag, visual=loesung,
                     pruefung=[f"{h} + 12 = {h + 12}" for _, h, _m in keys])


# ---- Brüche ------------------------------------------------------------------------------

def _bruch(z, n) -> str:
    return f"⟦{z}/{n}⟧"


def t_brueche(p: dict, ctx: Kontext) -> dict:
    art = _wahl(p, "art", "kuerzen", ("kuerzen", "erweitern", "vergleichen", "addieren"))
    bis = _zahl(p, "nenner_bis", 12, 3, 100)
    n = _zahl(p, "anzahl", 8, 1, 30)
    spalten = _zahl(p, "spalten", 3 if art != "addieren" else 2, 1, 4)
    gleich = _wahl(p, "gleichnamig", True, (True, False))
    _soll("gleichnamig" not in p or art == "addieren", "„gleichnamig“ gilt nur beim Addieren.")
    echte = [(z, q) for q in range(2, bis + 1) for z in range(1, q)]
    if art in ("kuerzen", "erweitern"):
        pool = [(art, z, q, k) for z, q in echte if gcd(z, q) == 1
                for k in range(2, bis // q + 1)]
    elif art == "vergleichen":
        pool = [(art, a, b, c, d) for a, b in echte for c, d in echte
                if (a, b) != (c, d) and Fraction(a, b) != Fraction(c, d)
                and (b == d or a == c or (b % d == 0 or d % b == 0))]
    else:
        pool = [(art, a, b, c, d) for a, b in echte for c, d in echte
                if (b == d) == gleich and (gleich or b % d == 0 or d % b == 0)
                and (a, b) <= (c, d) and Fraction(a, b) + Fraction(c, d) <= 1]
    _soll(pool, "Mit diesem „nenner_bis“ gibt es keine solchen Aufgaben.")
    keys = ctx.waehle(pool, n)
    frage, loesung, pruefung = [], [], []
    for k in keys:
        if art == "kuerzen":
            _, z, q, f = k
            frage.append(f"{_bruch(z * f, q * f)} = ________")
            loesung.append(f"{_bruch(z * f, q * f)} = **{_bruch(z, q)}**")
            pruefung.append(f"{z * f}/{q * f} = {z}/{q}")
        elif art == "erweitern":
            _, z, q, f = k
            frage.append(f"{_bruch(z, q)}  →  Nenner {q * f}: ________")
            loesung.append(f"{_bruch(z, q)} = **{_bruch(z * f, q * f)}**")
            pruefung.append(f"{z}/{q} = {z * f}/{q * f}")
        elif art == "vergleichen":
            _, a, b, c, d = k
            zeichen = "<" if Fraction(a, b) < Fraction(c, d) else ">"
            frage.append(f"{_bruch(a, b)}  ____  {_bruch(c, d)}")
            loesung.append(f"{_bruch(a, b)}  **{zeichen}**  {_bruch(c, d)}")
            pruefung.append(f"{a}/{b} {zeichen} {c}/{d}")
        else:
            _, a, b, c, d = k
            if ctx.rng.random() < 0.5:
                a, b, c, d = c, d, a, b
            nenner = max(b, d)
            zaehler = a * (nenner // b) + c * (nenner // d)
            summe = Fraction(zaehler, nenner)
            text = _bruch(zaehler, nenner)
            if summe == 1:
                text += " = 1"
            elif summe.denominator != nenner:
                text += f" = {_bruch(summe.numerator, summe.denominator)}"
            frage.append(f"{_bruch(a, b)} + {_bruch(c, d)} = ________")
            loesung.append(f"{_bruch(a, b)} + {_bruch(c, d)} = **{text}**")
            pruefung.append(f"{a}/{b} + {c}/{d} = {zaehler}/{nenner}")
    auftrag = {"kuerzen": "Kürze die Brüche so weit wie möglich.",
               "erweitern": "Erweitere jeden Bruch auf den angegebenen Nenner.",
               "vergleichen": "Vergleiche die Brüche. Setze <, > oder = ein.",
               "addieren": "Addiere die Brüche. Kürze, wenn möglich."}[art]
    return _ergebnis([_gitter(frage, spalten, ctx)], RASTER, auftrag=auftrag,
                     visual=_raster_loesung(loesung, spalten, ctx), pruefung=pruefung)


#: size of each unit in the smallest one; "dag" is everyday Austrian
EINHEITEN = {
    "laenge": {"km": 1_000_000, "m": 1000, "dm": 100, "cm": 10, "mm": 1},
    "masse": {"t": 1_000_000, "kg": 1000, "dag": 10, "g": 1},
    "zeit": {"h": 3600, "min": 60, "s": 1},
    "hohlmass": {"l": 1000, "dl": 100, "cl": 10, "ml": 1},
    "geld": {"€": 100, "Cent": 1},
}


def t_umwandeln(p: dict, ctx: Kontext) -> dict:
    groesse = _wahl(p, "groesse", "laenge", tuple(EINHEITEN))
    werte = EINHEITEN[groesse]
    einheiten = p.get("einheiten", list(werte))
    _soll(isinstance(einheiten, list) and len(einheiten) >= 2 and len(set(map(str, einheiten))) == len(einheiten)
          and all(e in werte for e in einheiten), f"„einheiten“: mindestens zwei aus {', '.join(werte)}.")
    n = _zahl(p, "anzahl", 8, 1, 30)
    bis = _zahl(p, "bis", 12, 2, 100)
    spalten = _zahl(p, "spalten", 2, 1, 3)
    gemischt = _wahl(p, "gemischt", False, (True, False))
    paare = [(g, k, werte[g] // werte[k]) for g in werte for k in werte
             if g in einheiten and k in einheiten and 1 < werte[g] // werte[k] <= 1000]
    _soll(paare, "Zwischen diesen Einheiten ist der Schritt zu groß.")
    formen = ["klein", "gross"] + (["zusammen", "zerlegen"] if gemischt else [])
    # Unit pairs and directions are the same on A and B; only the numbers differ.
    muster = []
    while len(muster) < n:
        runde = [(f, paar) for i, paar in enumerate(ctx.paar.sample(paare, len(paare)))
                 for f in [formen[(len(muster) + i) % len(formen)]]]
        muster += runde
    muster = sorted(muster[:n], key=lambda m: formen.index(m[0]) // 2)
    frage, loesung, pruefung, zahlen = [], [], [], []
    for form, (g, k, faktor) in muster:
        reste = [0] if form in ("klein", "gross") else \
            [x for x in range(1, faktor) if faktor < 1000 or x < 100 or x % 50 == 0]
        _, _, _, a, b = ctx.waehle([(form, g, k, a, b) for a in range(2, bis + 1) for b in reste], 1)[0]
        klein = a * faktor + b
        if form in ("klein", "zusammen"):
            links = f"{a} {g}" + (f" {b} {k}" if b else "")
            frage.append(f"{links} = ________ {k}")
            loesung.append(f"{links} = **{fmt_int(klein)}** {k}")
            zahlen.append(klein)
        elif form == "gross":
            frage.append(f"{fmt_int(klein)} {k} = ________ {g}")
            loesung.append(f"{fmt_int(klein)} {k} = **{a}** {g}")
            zahlen.append(a)
        else:
            frage.append(f"{fmt_int(klein)} {k} = ______ {g} ______ {k}")
            loesung.append(f"{fmt_int(klein)} {k} = **{a}** {g} **{b}** {k}")
            zahlen += [a, b]
        pruefung.append(f"{a} · {faktor}" + (f" + {b}" if b else "") + f" = {klein}")
    return _ergebnis([_gitter(frage, spalten, ctx)], RASTER, auftrag="Wandle um.",
                     visual=_raster_loesung(loesung, spalten, ctx), pruefung=pruefung, zahlen=zahlen)


# ---- words and sentences -----------------------------------------------------------------

#: Words that must not appear by chance in a letter grid, in any direction.
UNANSTAENDIG = (
    "SEX", "ARSCH", "FICK", "FOTZE", "HURE", "NUTTE", "TITTE", "PENIS", "VAGINA", "PORNO",
    "KACK", "PISS", "SCHEISS", "SCHEIẞ", "SCHEIß", "WICHS", "PUFF", "NAZI", "HITLER", "HEIL",
    "NEGER", "IDIOT", "DEPP", "TROTTEL", "BLÖD", "DUMM", "SAU", "MORD", "TOT", "GEIL",
    "POPO", "BUSEN", "KOTZ", "FURZ", "LUDER", "SPAST", "MONGO", "KILL", "SS", "KKK",
)
_RICHTUNGEN = {"rechts": (0, 1), "unten": (1, 0), "diagonal": (1, 1)}
_ALLE = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]
_FUELL = "EEEEEENNNNNIIIISSSSRRRRAAAATTTDDDHHUULLCGGMMOOBWFKZPVÄÖÜ"


def gross(wort: str) -> str:
    """Upper case that keeps ß (str.upper would turn it into SS)."""
    return "".join("ß" if c in "ßẞ" else c.upper() for c in wort)


def fundstellen(gitter: list, wort: str) -> list:
    """Distinct sets of cells that spell `wort` in any of the eight directions."""
    n, m, out = len(gitter), len(gitter[0]), {}
    for r, c in itertools.product(range(n), range(m)):
        for dr, dc in _ALLE:
            zellen = [(r + i * dr, c + i * dc) for i in range(len(wort))]
            if all(0 <= y < n and 0 <= x < m for y, x in zellen) \
                    and all(gitter[y][x] == ch for (y, x), ch in zip(zellen, wort)):
                out.setdefault(frozenset(zellen), zellen)
    return list(out.values())


def _gitter_bauen(woerter: list, n: int, richtungen: list, rng) -> tuple | None:
    feld = [[""] * n for _ in range(n)]
    plaetze = {}
    for w in sorted(woerter, key=len, reverse=True):
        moeglich = []
        for name in richtungen:
            dr, dc = _RICHTUNGEN[name]
            for r in range(n - dr * (len(w) - 1)):
                for c in range(n - dc * (len(w) - 1)):
                    zellen = [(r + i * dr, c + i * dc) for i in range(len(w))]
                    if all(feld[y][x] in ("", ch) for (y, x), ch in zip(zellen, w)) \
                            and any(not feld[y][x] for y, x in zellen):
                        moeglich.append((name, zellen))
        if not moeglich:
            return None
        # every allowed direction about equally often
        name = rng.choice(sorted({m[0] for m in moeglich}))
        zellen = rng.choice([z for d, z in moeglich if d == name])
        plaetze[w] = zellen
        for (y, x), ch in zip(zellen, w):
            feld[y][x] = ch
    for y, x in itertools.product(range(n), range(n)):
        feld[y][x] = feld[y][x] or rng.choice(_FUELL)
    return ["".join(z) for z in feld], plaetze


def gitter_sauber(gitter: list, plaetze: dict) -> bool:
    """Every word exactly once, and no rude word outside the placed words."""
    if any(len(fundstellen(gitter, w)) != 1 for w in plaetze):
        return False
    gesetzt = [set(z) for z in plaetze.values()]
    return not any(not any(set(z) <= g for g in gesetzt)
                   for bad in UNANSTAENDIG for z in fundstellen(gitter, bad))


def t_wortgitter(p: dict, ctx: Kontext) -> dict:
    roh = _wortliste(p, "woerter", 14)
    woerter = [gross(w) for w in roh]
    _soll(all(re.fullmatch(r"[A-ZÄÖÜß]{2,18}", w) for w in woerter),
          "Wörter im Wortgitter bestehen nur aus 2 bis 18 Buchstaben.")
    _soll(len(set(woerter)) == len(woerter), "Ein Wort steht doppelt in der Liste.")
    for a, b in itertools.permutations(woerter, 2):
        _soll(a not in b and a not in b[::-1],
              f"„{a}“ steckt in „{b}“ – so kann nicht jedes Wort genau einmal vorkommen.")
    richtungen = p.get("richtungen", ["rechts", "unten"])
    _soll(isinstance(richtungen, list) and richtungen
          and all(r in _RICHTUNGEN for r in richtungen), "„richtungen“: rechts, unten, diagonal.")
    groesse = _zahl(p, "groesse", 12, 5, 18)
    _soll(max(map(len, woerter)) <= groesse, "Ein Wort ist länger als das Gitter (groesse).")
    for _ in range(400):
        fertig = _gitter_bauen(woerter, groesse, richtungen, ctx.rng)
        if fertig and gitter_sauber(*fertig):
            break
    else:
        raise AuftragFehler("Die Wörter passen nicht sauber ins Gitter. Größeres „groesse“ oder "
                            "weniger Wörter wählen.")
    gitter, plaetze = fertig
    block = {"type": "wortgitter", "gitter": gitter}
    marken = [{"von": list(plaetze[w][0]), "bis": list(plaetze[w][-1])} for w in woerter]
    wege = {"rechts": "von links nach rechts", "unten": "von oben nach unten",
            "diagonal": "schräg nach unten"}
    wo = " und ".join(wege[r] for r in dict.fromkeys(richtungen))
    return _ergebnis(
        [block], ", ".join(f"{w} (Zeile {plaetze[g][0][0] + 1}, Spalte {plaetze[g][0][1] + 1})"
                           for w, g in zip(roh, woerter)),
        auftrag=f"Finde diese Wörter und kreise sie ein: **{', '.join(ctx.gemischt(roh))}**. "
                f"Sie stehen {wo}.",
        visual={**block, "markiert": marken, "klein": True})


def t_buchstabensalat(p: dict, ctx: Kontext) -> dict:
    woerter = _wortliste(p, "woerter", 20)
    items, loesung = [], []
    for i, w in enumerate(ctx.gemischt(woerter)):
        g = gross(w)
        _soll(g.isalpha() and len(set(g)) > 1, f"„{w}“ kann nicht als Buchstabensalat gedruckt werden.")
        for _ in range(200):
            neu = "".join(ctx.rng.sample(g, len(g)))
            if neu != g and neu not in {gross(x) for x in woerter}:
                break
        else:
            raise AuftragFehler(f"„{w}“ lässt sich nicht mischen.")
        buchstaben = " ".join(neu)
        items.append(f"{buchstaben}  →  ______________________________")
        loesung.append(f"{buchstaben}  →  **{w}**")
    return _ergebnis([{"type": "aufgabengitter", "items": items, "spalten": 1, "nummeriert": True}],
                     RASTER, auftrag="Welches Wort ist das? Schreib es richtig auf die Linie.",
                     visual={"type": "group", "blocks": [
                         {"type": "aufgabengitter", "items": loesung, "spalten": 2,
                          "nummeriert": True}]})


def t_purzelsatz(p: dict, ctx: Kontext) -> dict:
    saetze = p.get("saetze")
    _soll(isinstance(saetze, list) and 1 <= len(saetze) <= 10, "„saetze“ braucht 1 bis 10 Sätze.")
    bloecke, loesung = [], []
    zeilen = _zahl(p, "zeilen", 1 if ctx.jahr <= 2 else 2, 1, 4)
    for i, s in enumerate(saetze):
        klein = False
        if isinstance(s, dict):
            klein, s = s.get("klein") is True, s.get("satz")
        _soll(isinstance(s, str) and s.strip(), "Jeder Satz ist ein Text (oder {\"satz\", \"klein\"}).")
        woerter = [w for w in (re.sub(r"^[„“\"»«(]+|[.,;:!?…“\"»«)]+$", "", w)
                               for w in s.split()) if w and w not in ("–", "-")]
        _soll(3 <= len(woerter) <= 14 and len(set(woerter)) > 1,
              f"Ein Purzelsatz braucht 3 bis 14 Wörter: „{s}“")
        if klein:
            woerter[0] = woerter[0][0].lower() + woerter[0][1:]
        neu = ctx.gemischt(woerter)
        _soll(neu != woerter, f"„{s}“ lässt sich nicht mischen.")
        buchstabe = f"{chr(97 + i)}) " if len(saetze) > 1 else ""
        bloecke.append({"type": "paragraph", "text": buchstabe + "  /  ".join(neu)})
        bloecke.append({"type": "answer_box", "zeilen": zeilen, "lineatur": ctx.lineatur})
        loesung.append(buchstabe + s.strip())
    return _ergebnis(bloecke, None, auftrag="Bring die Wörter in die richtige Reihenfolge. "
                     "Schreib den Satz auf und vergiss das Satzzeichen nicht.",
                     erwartung=loesung + (["Andere sinnvolle und richtige Reihenfolgen gelten auch."]))


def t_lueckentext(p: dict, ctx: Kontext) -> dict:
    text = p.get("text")
    _soll(isinstance(text, str) and text.strip(), "„text“ fehlt, z. B. \"Der [[Igel]] schläft.\"")
    kasten = _wahl(p, "wortkasten", True, (True, False))
    luecke = re.compile(r"\[\[([^\[\]]+)\]\]")
    woerter = [w.strip() for w in luecke.findall(text)]
    _soll(woerter and all(woerter), "Der Text braucht Lücken in doppelten Klammern: [[Wort]].")
    _soll("[[" not in luecke.sub("", text) and "]]" not in luecke.sub("", text),
          "Eine Lücke ist nicht richtig geklammert.")
    pruefung = p.get("pruefung", [])
    _soll(isinstance(pruefung, list) and all(isinstance(x, str) for x in pruefung),
          "„pruefung“ ist eine Liste von Rechnungen, z. B. [\"3 · 4 = 12\"].")
    _soll(pruefung or not ctx.mathe or not any(re.search(r"\d", w) for w in woerter),
          "Lücken mit Zahlen brauchen „pruefung“: die Rechnungen dazu, z. B. [\"3 · 4 = 12\"].")
    # All gaps are as wide as the longest answer needs, so that the width gives nothing away.
    strich = "_" * min(40, max(14, 3 * max(map(len, woerter)) // 2))
    absaetze = [a.strip() for a in re.split(r"\n\s*\n", luecke.sub(strich, text)) if a.strip()]
    loesung = [a.strip() for a in re.split(r"\n\s*\n", luecke.sub(lambda m: f"**{m.group(1).strip()}**", text))
               if a.strip()]
    bloecke = []
    if kasten:
        w = ctx.gemischt(woerter)
        k = 4 if max(map(len, w)) <= 11 else 3
        k = min(k, len(w))
        rows = [(w[i:i + k] + [""] * k)[:k] for i in range(0, len(w), k)]
        bloecke.append({"type": "table", "rows": rows, "display": "large"})
    bloecke.append({"type": "lesetext", "absaetze": absaetze, "nummerieren": False})
    return _ergebnis(
        bloecke, ", ".join(woerter),
        auftrag="Setze die Wörter aus dem Kasten richtig ein." if kasten
        else "Welche Wörter fehlen? Schreib sie in die Lücken.",
        visual={"type": "lesetext", "absaetze": loesung, "nummerieren": False, "zaehlen": False},
        **({"pruefung": pruefung} if pruefung else {}))


def _bild(ctx: Kontext, key: str) -> dict:
    eintrag = ctx.woerter.get(key)
    _soll(isinstance(eintrag, dict) and eintrag.get("wort"),
          f"Für „{key}“ gibt es kein Bild im Bilderwörterbuch.")
    return eintrag


def t_bilder(p: dict, ctx: Kontext) -> dict:
    keys = _wortliste(p, "bilder", 24)
    _soll(len(set(keys)) == len(keys), "Ein Bild steht doppelt in der Liste.")
    modus = _wahl(p, "modus", "schreiben", ("schreiben", "artikel", "einkreisen", "mehrzahl"))
    keys = ctx.gemischt(keys)
    antworten = []
    for k in keys:
        e = _bild(ctx, k)
        if modus == "schreiben":
            antworten.append(e["wort"])
        elif modus in ("artikel", "einkreisen"):
            _soll(e.get("artikel"), f"Für „{k}“ fehlt der Artikel.")
            antworten.append(f"{e['artikel']} {e['wort']}")
        else:
            _soll(e.get("plural") not in (None, "", "-"), f"„{e['wort']}“ hat keine Mehrzahl.")
            antworten.append(f"die {e['plural']}")
    block = {"type": "bilder", "bilder": keys, "nummeriert": len(keys) > 1,
             "spalten": 3 if modus == "einkreisen" else 4,
             "beschriftung": {"schreiben": "linie", "einkreisen": "artikelwahl"}.get(modus, modus)}
    auftrag = {"schreiben": "Was siehst du? Schreib das Wort unter das Bild.",
               "artikel": "Der, die oder das? Schreib den Artikel vor das Wort.",
               "einkreisen": "Der, die oder das? Kreise ein.",
               "mehrzahl": "Schreib die Mehrzahl auf."}[modus]
    buchstaben = [f"{i + 1}. {a}" if len(antworten) > 1 else a for i, a in enumerate(antworten)]
    return _ergebnis([block], ",   ".join(buchstaben), auftrag=auftrag)


def t_menge(p: dict, ctx: Kontext) -> dict:
    keys = _wortliste(p, "bilder", 24)
    for k in keys:
        _bild(ctx, k)
    bis = _zahl(p, "bis", 10, 2, 20)
    n = _zahl(p, "anzahl", 6, 1, 12)
    _soll(n <= bis, f"Bis {bis} gibt es nur {bis} verschiedene Mengen, {n} verlangt.")
    # One or two objects need no counting; they appear only where the range forces them.
    kleinste = max(1, min(3, bis - 2 * n + 1))
    zahlen = [k[1] for k in ctx.waehle([("menge", z) for z in range(kleinste, bis + 1)], n)]
    folge = ctx.rng.sample(keys, len(keys))
    bloecke = [{"type": "menge", "mengen": [{"bild": folge[i % len(folge)], "anzahl": z}
                                            for i, z in enumerate(zahlen)]}]
    return _ergebnis(bloecke, ",   ".join(f"{chr(97 + i)}) {z}" for i, z in enumerate(zahlen)),
                     auftrag="Zähle. Wie viele sind es? Schreib die Zahl auf.",
                     pruefung=[f"{z} = {z}" for z in zahlen])


_LAGE = {"links": "neben", "rechts": "neben", "ueber": "über"}


def t_lagewoerter(p: dict, ctx: Kontext) -> dict:
    """Sentences about a scene. Where things are comes from the drawing itself."""
    modus = _wahl(p, "modus", "einkreisen", ("einkreisen", "schreiben"))
    teile = p.get("teile")
    _soll(isinstance(teile, list) and all(isinstance(t, dict) and t.get("bild") for t in teile),
          "„teile“ braucht Einträge mit „bild“ (siehe bilder.md, Szene).")
    namen = {}

    def dativ(name) -> str:
        e = _bild(ctx, namen.get(name, str(name).lower()))
        _soll(e["artikel"] and e["plural"] != "-", f"„{e['wort']}“ geht hier nicht (nur Einzahl).")
        return f"{'der' if e['artikel'] == 'die' else 'dem'} {e['wort']}"

    saetze = []
    for t in teile:
        e = _bild(ctx, t["bild"])
        namen[t.get("name") or t["bild"]] = t["bild"]
        if not t.get("wo"):
            continue
        _soll(e["artikel"] and e["plural"] != "-", f"„{e['wort']}“ geht hier nicht (nur Einzahl).")
        wo = _LAGE.get(str(t["wo"]).lower(), str(t["wo"]).lower())
        bezug = t.get("bezug") if isinstance(t.get("bezug"), list) else [t.get("bezug")]
        wer = f"{e['artikel'].capitalize()} {e['wort']}"
        _soll(all(wer != s[0] for s in saetze), f"„{e['wort']}“ kommt zweimal vor; der Satz "
              "wäre nicht eindeutig.")
        saetze.append((wer, wo, " und ".join(dativ(b) for b in bezug)))
    _soll(len(saetze) >= 2, "„lagewoerter“ braucht mindestens zwei Teile mit „wo“ und „bezug“.")
    ctx.rng.shuffle(saetze)
    szene = {"type": "bildszene", **{k: p[k] for k in ("teile", "hintergrund", "breite", "hoehe")
                                     if k in p}}
    woerter = [w for w in ("auf", "unter", "neben", "in", "vor", "hinter", "über", "zwischen")
               if w in {s[1] for s in saetze}]
    for w in ("auf", "unter", "neben"):  # never fewer than three words to choose from
        if len(woerter) < 3 and w not in woerter:
            woerter.append(w)
    if modus == "einkreisen":
        wahl = " \u2002/\u2002 ".join(woerter)
        zeilen = [f"{wer} ist \u2002{wahl}\u2002 {bezug}." for wer, _, bezug in saetze]
        auftrag = "Schau das Bild an. Kreise das richtige Wort ein."
        kasten = []
    else:
        zeilen = [f"{wer} ist ____ {bezug}." for wer, _, bezug in saetze]
        auftrag = "Schau das Bild an. Setze das richtige Wort ein."
        kasten = [{"type": "paragraph", "text": "**" + "** \u2003 **".join(woerter) + "**"}]
    return _ergebnis([szene, *kasten, _gitter(zeilen, 1, ctx)], RASTER, auftrag=auftrag,
                     visual=_raster_loesung([f"{wer} ist {_fett(wo)} {bezug}."
                                             for wer, wo, bezug in saetze], 1, ctx))


def t_frei(p: dict, ctx: Kontext) -> dict:
    student, loesung = p.get("student"), p.get("loesung")
    _soll(isinstance(student, str) and student.strip(), "„frei“ braucht den Aufgabentext „student“.")
    if isinstance(loesung, str) and loesung.strip():
        loesung = {"erwartung": loesung}
    _soll(isinstance(loesung, dict) and (loesung.get("ergebnis") or loesung.get("erwartung")),
          "„frei“ braucht eine „loesung“ (Text oder {ergebnis/erwartung, pruefung}).")
    zeilen = _zahl(p, "zeilen", 6 if ctx.mathe else 3, 1, 40)
    block = {"type": "answer_box", "zeilen": zeilen,
             "lineatur": "karo" if ctx.mathe else ctx.lineatur}
    return _ergebnis([block], None, auftrag=student.strip(), eigene=loesung)


#: typ -> (builder, allowed parameters besides "typ" and "auftrag")
TYPEN = {
    "rechnen": (t_rechnen, "operationen bis anzahl spalten zehneruebergang luecke rest"),
    "einmaleins": (t_einmaleins, "reihen richtung anzahl spalten"),
    "zahlenmauer": (t_zahlenmauer, "stufen bis anzahl schwierigkeit"),
    "rechendreieck": (t_rechendreieck, "bis anzahl schwierigkeit"),
    "zahlenfolge": (t_zahlenfolge, "anzahl bis schritte richtung"),
    "schriftlich": (t_schriftlich, "operation stellen anzahl uebertrag rest null_im_ergebnis "
                    "teilprodukte spalten"),
    "uhr": (t_uhr, "genauigkeit anzahl modus"),
    "brueche": (t_brueche, "art nenner_bis anzahl spalten gleichnamig"),
    "umwandeln": (t_umwandeln, "groesse einheiten anzahl bis gemischt spalten"),
    "wortgitter": (t_wortgitter, "woerter groesse richtungen"),
    "buchstabensalat": (t_buchstabensalat, "woerter"),
    "purzelsatz": (t_purzelsatz, "saetze zeilen"),
    "lueckentext": (t_lueckentext, "text wortkasten pruefung"),
    "bilder": (t_bilder, "bilder modus"),
    "lagewoerter": (t_lagewoerter, "teile hintergrund breite hoehe modus"),
    "menge": (t_menge, "bilder bis anzahl"),
    "frei": (t_frei, "student loesung zeilen"),
}
FELDER = ("karten", "titel", "fach", "grade", "subject", "kompetenz_id", "varianten", "seed",
          "selbstkontrolle", "uebungen")


# ---- assembly ----------------------------------------------------------------------------

def _kompetenz(kid: str) -> dict:
    try:
        datensatz = K.kompetenz_nach_id(kid)
    except (K.KompetenzFehler, ValueError, LookupError, OSError) as exc:
        raise AuftragFehler(f"Unbekannte Kompetenz-ID „{kid}“.") from exc
    block = {"type": "kompetenzbezug", "kompetenz_id": kid,
             "text": K.voller_wortlaut(datensatz), "quelle": datensatz["provenienz"]}
    if datensatz.get("abbildungen"):
        block["abbildungen"] = datensatz["abbildungen"]
    return block


def _selbstkontrolle(zahlen: list, nummern: list, rng) -> list:
    decoys: list = []
    anzahl = rng.choice((2, 3))
    spanne = max(5, max(zahlen) // 20)
    for _ in range(1000):
        if len(decoys) == anzahl:
            break
        d = rng.choice(zahlen) + rng.choice((-1, 1)) * rng.randint(1, spanne)
        if d >= 0 and d not in zahlen and d not in decoys:
            decoys.append(d)
    alle = zahlen + decoys
    rng.shuffle(alle)
    namen = str(nummern[0]) if len(nummern) == 1 else \
        ", ".join(map(str, nummern[:-1])) + f" und {nummern[-1]}"
    return [{"type": "group", "blocks": [
        {"type": "paragraph", "text": f"**Selbstkontrolle:** Hier stehen die Lösungen von Aufgabe "
         f"{namen}. Streiche jede Zahl durch, die du gerechnet hast. {len(decoys)} Zahlen "
         "bleiben übrig."},
        {"type": "paragraph", "text": "\u2003 ".join(map(fmt_int, alle))}]}]


def _karten(p, woerter: dict | None, titel: str) -> dict:
    """Memory cards as a document of its own: a page of pictures, then a page of words in the
    same order, so that a missing card is easy to spot."""
    _soll(isinstance(p, dict) and not set(p) - {"bilder", "artikelfarben"},
          "„karten“ braucht „bilder“ und kennt sonst nur „artikelfarben“.")
    ctx = Kontext(1, False, woerter)
    keys = _wortliste(p, "bilder", 24)
    _soll(len(keys) >= 2 and len(set(keys)) == len(keys), "„karten“: mindestens zwei, keines doppelt.")
    farben = _wahl(p, "artikelfarben", False, (True, False))
    eintraege = [_bild(ctx, k) for k in keys]
    bloecke = [{"type": "paragraph", "text": "Auf festes Papier drucken und an den Linien ausschneiden."}]
    for start in range(0, len(keys), 12):
        for karten in ([{"bild": k} for k in keys[start:start + 12]],
                       [{"text": f"{e['artikel']} {e['wort']}".strip()}
                        for e in eintraege[start:start + 12]]):
            if len(bloecke) > 1:
                bloecke.append({"type": "page_break"})
            bloecke.append({"type": "karten", "spalten": 3, "hoehe_mm": 50, "schrift": 20,
                            "karten": karten, "artikelfarben": farben})
    return {"id": "karten", "audience": "student", "title": f"Karten: {titel.strip()}",
            "sections": [{"heading": "", "blocks": bloecke}]}


def build(auftrag: dict, woerter: dict | None = None) -> dict:
    """The material source for an order; raises :class:`AuftragFehler`."""
    _soll(isinstance(auftrag, dict), "Der Auftrag muss ein JSON-Objekt sein.")
    unbekannt = sorted(set(auftrag) - set(FELDER))
    _soll(not unbekannt, f"Unbekannte Felder im Auftrag: {', '.join(unbekannt)}.")
    titel, grade = auftrag.get("titel"), auftrag.get("grade")
    _soll(isinstance(titel, str) and titel.strip(), "„titel“ fehlt.")
    _soll(isinstance(grade, str) and re.search(r"\d", grade),
          "„grade“ fehlt, z. B. „3. Schulstufe“ oder „1. Klasse“.")
    fach = str(auftrag.get("fach") or "PRIM.M")
    mathe = fach.endswith(".M")
    subject = str(auftrag.get("subject") or ("Mathematik" if mathe else ""))
    _soll(subject, "„subject“ fehlt, z. B. „Deutsch“.")
    mathe = mathe or "mathematik" in subject.lower()
    kid = auftrag.get("kompetenz_id")
    varianten = _wahl(auftrag, "varianten", 1, (1, 2))
    seed = _zahl(auftrag, "seed", 1, -10**12, 10**12)
    kontrolle = _wahl(auftrag, "selbstkontrolle", False, (True, False))
    uebungen = auftrag.get("uebungen")
    if uebungen is None and "karten" in auftrag:
        uebungen = []
    _soll(isinstance(uebungen, list) and (1 <= len(uebungen) <= 10 or "karten" in auftrag),
          "„uebungen“ braucht 1 bis 10 Einträge.")

    jahr = int(re.search(r"\d+", grade).group())
    sek1 = fach.startswith(("SEK1", "AHS27")) or ".SEK1." in str(kid or "")
    if sek1 and "stufe" not in grade.lower():
        jahr += 4
        if not kid:  # nothing else tells the renderers that "1. Klasse" is school year 5
            grade = f"{jahr}. Schulstufe"

    shared: dict = {"grade": grade, "subject": subject,
                    "ki_regel": {"type": "ki_einsatz", "regel": "nicht"}}
    if kid:
        _soll(isinstance(kid, str), "„kompetenz_id“ muss ein Text sein.")
        shared["kompetenz"] = _kompetenz(kid)

    ki_zeile = jahr > 4
    ctx = Kontext(jahr, mathe, woerter)
    blaetter, loesungsteile = [], []
    frueher: list = [set() for _ in uebungen]
    erste: dict = {}
    for v in range(varianten):
        suffix = "ab"[v] if varianten == 2 else ""
        ctx.benutzt = set()
        bloecke = []
        teil = []
        zahlen, nummern = [], []
        if ki_zeile:
            bloecke.append({"type": "from_shared", "key": "ki_regel"})
        elif v == 0:  # young children work on paper anyway: the rule is for the teacher
            teil.append({"type": "from_shared", "key": "ki_regel"})
        for i, u in enumerate(uebungen):
            _soll(isinstance(u, dict) and u.get("typ") in TYPEN,
                  f"Übung {i + 1}: „typ“ muss eines von {', '.join(TYPEN)} sein.")
            anders = u.get("variante_b", {})
            _soll(isinstance(anders, dict) and not {"typ", "variante_b"} & set(anders),
                  f"Übung {i + 1}: „variante_b“ enthält nur die Angaben, die auf Blatt B anders sind.")
            _soll("variante_b" not in u or varianten == 2,
                  f"Übung {i + 1}: „variante_b“ braucht \"varianten\": 2.")
            u = {**{k: w for k, w in u.items() if k != "variante_b"}, **(anders if v else {})}
            funktion, erlaubt = TYPEN[u["typ"]]
            frei = {"typ"} if u["typ"] == "frei" else {"typ", "auftrag"}
            frei |= {"fuer_schnelle"}
            zuviel = sorted(set(u) - set(erlaubt.split()) - frei)
            _soll(not zuviel, f"Übung {i + 1} ({u['typ']}): unbekannte Felder {', '.join(zuviel)}.")
            ctx.rng = random.Random(f"{seed}|{v}|{i}|{u['typ']}")
            ctx.paar = random.Random(f"{seed}|{i}|{u['typ']}")
            ctx.verboten = frueher[i]
            vorher = set(ctx.benutzt)
            try:
                for versuch in range(20):  # variant B must not repeat variant A by chance
                    r = funktion(u, ctx)
                    if v == 0 or (r["blocks"], r["auftrag"]) != erste[i] or u["typ"] == "frei":
                        break
                    ctx.benutzt = set(vorher)
                    ctx.rng = random.Random(f"{seed}|{v}|{i}|{u['typ']}|{versuch}")
                    ctx.paar = random.Random(f"{seed}|{i}|{u['typ']}")
            except AuftragFehler as exc:
                raise AuftragFehler(f"Übung {i + 1} ({u['typ']}): {exc}") from exc
            if r.get("ergebnis") == RASTER and not r["visual"]["blocks"][0]["nummeriert"]:
                # the key promises the arrangement of the sheet, whatever the width of the answers
                r["visual"]["blocks"][0]["spalten"] = next(
                    b["spalten"] for b in r["blocks"] if b["type"] == "aufgabengitter")
            if v == 0:
                erste[i] = (r["blocks"], r["auftrag"])
            frueher[i] = ctx.benutzt - vorher
            key, nr = f"u{i + 1}{suffix}", str(i + 1)
            eigener = u.get("auftrag")
            _soll(eigener is None or (isinstance(eigener, str) and eigener.strip()),
                  f"Übung {i + 1}: „auftrag“ muss ein Text sein.")
            extra = _wahl(u, "fuer_schnelle", False, (True, False))
            anweisung = ("**Für Schnelle:** " if extra else "") + (eigener or r["auftrag"])
            loesung = dict(r.get("eigene") or {})
            if r.get("ergebnis") is not None:
                loesung["ergebnis"] = r["ergebnis"]
            if r.get("erwartung"):
                loesung["erwartung"] = r["erwartung"]
            if r.get("visual"):
                loesung["visual"] = r["visual"]
            if r.get("pruefung"):
                loesung["pruefung"] = r["pruefung"]
            shared[key] = {"student": anweisung, "stimulus": r["blocks"],
                           "loesung": loesung}
            bloecke.append({"type": "group", "blocks": [
                {"type": "from_shared", "key": key, "label": nr}]})
            teil.append({"type": "loesung", "key": key, "label": nr})
            if r.get("zahlen") and not extra:  # nobody has to solve the extra exercise
                zahlen += r["zahlen"]
                nummern.append(i + 1)
        if kontrolle:
            _soll(zahlen, "„selbstkontrolle“ geht nur bei Übungen mit Zahlen als Ergebnis.")
            bloecke += _selbstkontrolle(zahlen, nummern, random.Random(f"{seed}|{v}|kontrolle"))
        name = titel.strip() + (f" · {suffix.upper()}" if suffix else "")
        blaetter.append({
            "id": "uebungsblatt" + (f"_{suffix}" if suffix else ""), "audience": "student",
            "eyebrow": f"Übung · {subject}", "title": name, "meta": NAME_ZEILE,
            "sections": [{"heading": "", "blocks": bloecke}]})
        loesungsteile.append({"heading": f"Blatt {suffix.upper()}" if suffix else "Lösungen",
                              "blocks": teil})
    if kid:
        loesungsteile[0]["blocks"].insert(0, {"type": "from_shared", "key": "kompetenz"})
    loesungen = {"id": "loesungen", "audience": "teacher", "eyebrow": f"Übung · {subject}",
                 "title": f"Lösungen: {titel.strip()}", "meta": "Nur für die Lehrkraft",
                 "sections": loesungsteile}
    if not kid:  # nothing official is quoted, so the notice about RIS text would be wrong
        loesungen["footer_note"] = "Ohne Gewähr: KI-generierter Entwurf, vor dem Einsatz fachlich prüfen."
    dokumente = [*blaetter, loesungen] if uebungen else []
    if "karten" in auftrag:
        dokumente.append(_karten(auftrag["karten"], woerter, titel))
    quelle = {"shared": shared, "documents": dokumente}
    _pruefe(quelle, bool(kid))
    return quelle


def _alle_bloecke(wert):
    if isinstance(wert, dict):
        yield wert
        for v in wert.values():
            yield from _alle_bloecke(v)
    elif isinstance(wert, list):
        for v in wert:
            yield from _alle_bloecke(v)


def _pruefe(quelle: dict, mit_kompetenz: bool) -> None:
    """Both checkers and every drawing; a sheet that would not render is never written."""
    for b in _alle_bloecke(quelle):
        if b.get("type") in EXERCISE_TYPES + PICTURE_TYPES:
            zeichnung = build_drawing(b, 460.0)
            _soll(not zeichnung.error, f"Abbildung nicht möglich: {zeichnung.error}.")
    fehler = [f"{v.regel}: {v.meldung}" for v in pruefe_aufgaben.pruefe_daten(quelle)]
    fehler += [f"{v.regel}: {v.meldung}" for v in pruefe_verankerung.pruefe_daten(quelle)
               if mit_kompetenz or v.regel != pruefe_verankerung.REGEL_KEIN_ANKER]
    _soll(not fehler, "Selbstprüfung fehlgeschlagen: " + " | ".join(fehler[:5]))


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("auftrag", help="Auftrag als JSON-Datei")
    ap.add_argument("-o", "--output", default="uebung.json")
    args = ap.parse_args(argv)
    try:
        auftrag = json.loads(Path(args.auftrag).read_text(encoding="utf-8"))
        quelle = build(auftrag)
        Path(args.output).write_text(json.dumps(quelle, ensure_ascii=False, indent=1),
                                     encoding="utf-8")
    except AuftragFehler as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Fehler: Auftrag konnte nicht verarbeitet werden: {exc}", file=sys.stderr)
        return 2
    print(args.output)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
