#!/usr/bin/env python3
"""Aufgaben-Checker for a generated ``lesson.json``: tasks, answer key, visuals.

Three modes:

- ``pruefe_aufgaben.py lesson.json`` checks the tasks deterministically.
- ``... --aufgabenblatt`` prints what students see, without any solution, so a
  fresh reader can solve the worksheet blind.
- ``... --blind blindloesung.json`` compares that blind solution with the
  answer key. Blind file: ``{"p1": {"ergebnis": "...", "unklar": ""}}`` (or a
  list of such mappings).

Exit codes: 0 clean, 1 violations / open problems, 2 input not readable.

Pure stdlib, offline, deterministic. Never imports skill scripts and never
uses ``eval``: the ``pruefung`` assertions have their own small parser.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any, Iterator

REGEL_LOESUNG_FEHLT = "loesung-fehlt"
REGEL_NICHT_IN_SHARED = "aufgabe-nicht-in-shared"
REGEL_BLATT_FEHLT = "loesungsblatt-fehlt"
REGEL_BLATT_UNVOLLSTAENDIG = "loesungsblatt-unvollstaendig"
REGEL_BLATT_NICHT_LEHRKRAFT = "loesungsblatt-nicht-lehrkraft"
REGEL_LOESUNG_IM_SCHUELERMATERIAL = "loesung-im-schuelermaterial"
REGEL_NUMMER = "nummer-abweichend"
REGEL_RECHNUNG_FALSCH = "rechnung-falsch"
REGEL_RECHNUNG_UNLESBAR = "rechnung-unlesbar"
REGEL_PRUEFUNG_FEHLT = "pruefung-fehlt"
REGEL_ABBILDUNG = "abbildung-ungueltig"
REGEL_BRUCH = "bruch-ungesetzt"
REGEL_LESETEXT = "lesetext-ungueltig"

LOESUNGEN_ID = "loesungen"
ANTWORTFELDER = ("workspace", "answer_box", "labeled_box", "fill_in", "fill_table")
TEXTBLOECKE = ("paragraph", "labeled", "callout", "list", "h3", "instructions", "bullets",
               "subheading", "checklist")
#: Keys that never reach a student page.
GEHEIM = ("loesung", "teacher", "pruefung")


@dataclass(frozen=True)
class Verletzung:
    """One violation."""

    regel: str
    meldung: str
    pfad: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"regel": self.regel, "meldung": self.meldung, "pfad": self.pfad}


def _liste(wert: Any) -> list:
    return wert if isinstance(wert, list) else []


def _dict(wert: Any) -> dict:
    return wert if isinstance(wert, dict) else {}


def _nummer(label: Any) -> str:
    return str(label if label is not None else "").strip().rstrip(".:)").strip()


# ---------------------------------------------------------------------------
# Documents and shared content (mirrors lesson_common.py's expansion)
# ---------------------------------------------------------------------------


def _dokumente(daten: dict) -> list[tuple[str, str, dict]]:
    """``(id, pfad, dokument)`` for every document."""
    if isinstance(daten.get("documents"), list):
        return [(str(d.get("id") or f"document_{i + 1}"), f"$.documents[{i}]", d)
                for i, d in enumerate(daten["documents"]) if isinstance(d, dict)]
    return [(str(daten.get("id") or "document_1"), "$", daten)]


def _ist_schuelerdokument(doc_id: str, doc: dict) -> bool:
    # The renderers show the student facet for every audience except "teacher".
    return doc_id != LOESUNGEN_ID and doc.get("audience", "teacher") != "teacher"


def _shared(daten: dict, doc: dict) -> dict:
    return _dict(doc.get("shared", daten.get("shared")))


def _ist_block(wert: Any) -> bool:
    return isinstance(wert, dict) and ("type" in wert or "blocks" in wert)


def _als_bloecke(wert: Any) -> list[dict]:
    if wert is None or wert == "":
        return []
    if _ist_block(wert):
        return [wert]
    if isinstance(wert, dict):
        if wert.get("items"):
            return [dict(wert, type="list")]
        if wert.get("text"):
            return [dict(wert, type="labeled" if wert.get("label") else "paragraph")]
        return [{"type": "paragraph", "text": str(wert)}] if wert else []
    if isinstance(wert, list):
        if all(_ist_block(x) for x in wert):
            return list(wert)
        return [{"type": "list", "items": [str(x) for x in wert]}]
    return [{"type": "paragraph", "text": str(wert)}]


def _ist_facettiert(wert: Any) -> bool:
    return (isinstance(wert, dict) and not _ist_block(wert)
            and any(k in wert for k in ("teacher", "student", "stimulus", "loesung")))


def _ohne_geheimes(wert: Any) -> Any:
    if isinstance(wert, dict):
        return {k: _ohne_geheimes(v) for k, v in wert.items() if k not in GEHEIM}
    if isinstance(wert, list):
        return [_ohne_geheimes(v) for v in wert]
    return wert


def _schuelerbloecke(key: str, shared: dict) -> list[dict]:
    """What a ``from_shared`` of *key* puts on a student page."""
    if key == "standard":
        text = shared.get("standard_text")
        return [{"type": "callout", "kind": "special", "text": text}] if text else []
    wert = shared.get(key)
    facettiert = _ist_facettiert(wert)
    wert = _ohne_geheimes(wert)
    if facettiert:
        return _als_bloecke(wert.get("student")) + _als_bloecke(wert.get("stimulus"))
    return _als_bloecke(wert)


def _kinder(block: dict, pfad: str) -> list[tuple[str, list]]:
    """The nested block lists of a container block."""
    art = block.get("type")
    if art in ("group", "herkunftsblock"):
        return [(f"{pfad}.blocks", _liste(block.get("blocks")))]
    if art == "columns":
        return [(f"{pfad}.left", _liste(block.get("left"))),
                (f"{pfad}.right", _liste(block.get("right")))]
    if art == "niveau_spalte":
        return [(f"{pfad}.niveaus[{i}].blocks", _liste(_dict(n).get("blocks")))
                for i, n in enumerate(_liste(block.get("niveaus")))]
    return []


@dataclass
class _Ereignis:
    block: dict
    pfad: str
    gruppe: tuple[str, ...]  # paths of the enclosing groups
    fs: dict | None = None  # the from_shared block this content came from


def _ereignisse(bloecke: list, shared: dict, pfad: str, gruppe: tuple[str, ...] = (),
                fs: dict | None = None) -> Iterator[_Ereignis]:
    """Flatten a section in reading order; ``from_shared`` blocks are yielded
    themselves and then expanded to their student-visible content."""
    for i, block in enumerate(bloecke):
        if not isinstance(block, dict):
            continue
        hier = f"{pfad}[{i}]"
        if block.get("type") == "from_shared" and fs is None:
            yield _Ereignis(block, hier, gruppe)
            inhalt = _schuelerbloecke(str(block.get("key", "")), shared)
            yield from _ereignisse(inhalt, shared, f"$.shared.{block.get('key')}", gruppe, block)
            continue
        yield _Ereignis(block, hier, gruppe, fs)
        innen = gruppe + (hier,) if block.get("type") == "group" else gruppe
        for kind_pfad, kinder in _kinder(block, hier):
            yield from _ereignisse(kinder, shared, kind_pfad, innen, fs)


# ---------------------------------------------------------------------------
# Which tasks do students see, and which answer space belongs to which?
# ---------------------------------------------------------------------------

_IMPERATIV = re.compile(
    r"\b(?:Berechne|Rechne|Vergleiche|Erkläre|Begründe|Schreib|Zeichne|Male|Färbe|"
    r"Beschreibe|Nenne|Ordne|Kreuze|Unterstreiche|Finde|Ergänze|Miss|Bestimme|Lies|"
    r"Markiere|Trage|Entscheide|Überlege|Löse|Kürze|Erweitere|Schätze|Untersuche)[nt]?\b"
    r"|\bSchreibe\b")
_AUFGABENNUMMER = re.compile(r"^\**\s*(?:Aufgabe\s*)?\d{1,2}[a-z]?[.)](?:\s|\**$)")


def _ist_aufgaben_callout(block: dict) -> bool:
    art = block.get("kind") or block.get("role") or block.get("style") or "student-task"
    return block.get("type") == "callout" and str(art).lower() in (
        "student-task", "info", "activity")


def _wie_auftrag(block: dict) -> bool:
    """Does this inline block read like a task prompt (not like a helper)?"""
    if block.get("type") not in TEXTBLOECKE + ANTWORTFELDER:
        return False
    if _ist_aufgaben_callout(block):
        return True
    label = str(block.get("label") or "")
    texte = [label, str(block.get("text") or "")]
    texte += [x for x in _liste(block.get("items")) if isinstance(x, str)]
    if re.fullmatch(r"\s*(?:Aufgabe\s*)?\d{1,2}[a-z]?[.)]?\s*", label):
        return True
    return any(_AUFGABENNUMMER.match(t) or "?" in t or _IMPERATIV.search(t) for t in texte)


@dataclass
class _Aufgabe:
    key: str
    label: str
    pfad: str


def _analysiere(doc: dict, shared: dict, pfad: str
                ) -> tuple[list[_Aufgabe], list[Verletzung]]:
    """Student tasks of one document (in order) and prompts that are not in
    ``shared``."""
    aufgaben: list[_Aufgabe] = []
    verletzungen: list[Verletzung] = []
    gemeldet: set[str] = set()

    def merken(aufgabe: _Aufgabe) -> None:
        if all((a.key, a.label) != (aufgabe.key, aufgabe.label) for a in aufgaben):
            aufgaben.append(aufgabe)

    for s, sektion in enumerate(_liste(doc.get("sections"))):
        basis = f"{pfad}.sections[{s}].blocks"
        aktuell: _Aufgabe | None = None
        gruppe_aktuell: tuple[str, ...] = ()
        beantwortet = False
        inline: _Ereignis | None = None  # last prompt-like inline block
        letzter_text = basis
        for e in _ereignisse(_liste(_dict(sektion).get("blocks")), shared, basis):
            block, art = e.block, e.block.get("type")
            offen = aktuell is not None and not beantwortet
            if art == "from_shared" and e.fs is None:
                key = str(block.get("key", ""))
                wert = shared.get(key)
                inhalt = _schuelerbloecke(key, shared)
                if not inhalt:
                    continue
                auftrag = any(_wie_auftrag(b) for b in inhalt)
                stark = bool(
                    _nummer(block.get("label"))
                    or _dict(wert).get("loesung")
                    or (_ist_facettiert(wert) and auftrag)
                    or any(b.get("type") == "callout" and b.get("kind") == "student-task"
                           for b in inhalt))
                if stark or ((_ist_facettiert(wert) or auftrag) and not offen):
                    aktuell = _Aufgabe(key, _nummer(block.get("label")), e.pfad)
                    gruppe_aktuell, beantwortet, inline = e.gruppe, False, None
                    if stark:
                        merken(aktuell)
                continue
            if art not in ANTWORTFELDER:
                if e.fs is None:
                    letzter_text = e.pfad if art in TEXTBLOECKE else letzter_text
                    if _wie_auftrag(block):
                        inline = e
                continue
            # An answer space: find its prompt, looking within the group first.
            in_gruppe = (aktuell is not None and bool(gruppe_aktuell)
                         and e.gruppe[:len(gruppe_aktuell)] == gruppe_aktuell)
            prompt: str | None = None
            if not in_gruppe:
                eigene_gruppe = (inline is not None and bool(e.gruppe)
                                 and inline.gruppe == e.gruppe)
                if inline is not None and (eigene_gruppe or aktuell is None or beantwortet):
                    prompt = inline.pfad
                elif (aktuell is None or beantwortet) and e.fs is None and _wie_auftrag(block):
                    prompt = e.pfad
                elif aktuell is None:
                    prompt = letzter_text
            if prompt is not None:
                if prompt not in gemeldet:
                    gemeldet.add(prompt)
                    verletzungen.append(Verletzung(
                        REGEL_NICHT_IN_SHARED,
                        "Antwortfeld, dessen Aufgabe nicht per from_shared eingebunden ist; "
                        "so kann keine Lösung hinterlegt werden.", prompt))
                continue
            beantwortet = True
            merken(aktuell)
    return aufgaben, verletzungen


# ---------------------------------------------------------------------------
# Arithmetic assertions
# ---------------------------------------------------------------------------

MAX_LAENGE, MAX_EXPONENT, MAX_BITS, MAX_TIEFE = 200, 12, 4000, 30
_TOKEN = re.compile(r"\s*(?:(\d+(?:[.,]\d+)?)|(<=|>=|!=|[=<>≤≥≠+\-−*/·:÷^()]))")
_VERGLEICHE = {
    "=": lambda a, b: a == b, "<": lambda a, b: a < b, ">": lambda a, b: a > b,
    "<=": lambda a, b: a <= b, ">=": lambda a, b: a >= b, "!=": lambda a, b: a != b,
}
_VERGLEICH_ALIAS = {"≤": "<=", "≥": ">=", "≠": "!="}


class Unlesbar(ValueError):
    """The assertion cannot be parsed or evaluated."""


def _begrenzt(x: Fraction) -> Fraction:
    if x.numerator.bit_length() > MAX_BITS or x.denominator.bit_length() > MAX_BITS:
        raise Unlesbar("Zahl zu groß")
    return x


class _Parser:
    def __init__(self, text: str):
        if len(text) > MAX_LAENGE:
            raise Unlesbar(f"länger als {MAX_LAENGE} Zeichen")
        self.tokens: list[str] = []
        pos, text = 0, text.rstrip()
        while pos < len(text):
            m = _TOKEN.match(text, pos)
            if not m:
                raise Unlesbar(f"unbekanntes Zeichen {text[pos:].strip()[:1]!r}")
            self.tokens.append(m.group(1) or _VERGLEICH_ALIAS.get(m.group(2), m.group(2)))
            pos = m.end()
        self.i = 0
        self.tiefe = 0

    def peek(self) -> str | None:
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def nimm(self) -> str:
        t = self.peek()
        if t is None:
            raise Unlesbar("unvollständiger Ausdruck")
        self.i += 1
        return t

    def kette(self) -> bool:
        links, anzahl, wahr = self.summe(), 0, True
        while self.peek() in _VERGLEICHE:
            op = self.nimm()
            rechts = self.summe()
            wahr = _VERGLEICHE[op](links, rechts) and wahr
            links, anzahl = rechts, anzahl + 1
        if not anzahl or self.peek() is not None:
            raise Unlesbar("kein vollständiger Vergleich")
        return wahr

    def summe(self) -> Fraction:
        x = self.produkt()
        while self.peek() in ("+", "-", "−"):
            op = self.nimm()
            y = self.produkt()
            x = _begrenzt(x + y if op == "+" else x - y)
        return x

    def produkt(self) -> Fraction:
        x, doppelpunkt = self.vorzeichen(), False
        while self.peek() in ("*", "·", "/", ":", "÷"):
            op = self.nimm()
            # "a : b/c" would silently mean (a:b)/c; demand parentheses instead.
            if op == "/" and doppelpunkt:
                raise Unlesbar("nach ':' bitte den Bruch in Klammern setzen")
            doppelpunkt = doppelpunkt or op in (":", "÷")
            y = self.vorzeichen()
            if op in ("*", "·"):
                x = _begrenzt(x * y)
            elif y == 0:
                raise Unlesbar("Division durch null")
            else:
                x = _begrenzt(x / y)
        return x

    def vorzeichen(self) -> Fraction:
        minus = False
        while self.peek() in ("-", "−"):
            self.nimm()
            minus = not minus
        x = self.potenz()
        return -x if minus else x

    def potenz(self) -> Fraction:
        x = self.atom()
        if self.peek() != "^":
            return x
        self.nimm()
        negativ = self.peek() in ("-", "−")
        if negativ:
            self.nimm()
        e = self.nimm()
        if not e.isdigit() or int(e) > MAX_EXPONENT:
            raise Unlesbar(f"Exponent muss eine ganze Zahl bis {MAX_EXPONENT} sein")
        if negativ and x == 0:
            raise Unlesbar("Division durch null")
        if self.peek() == "^":
            raise Unlesbar("Mehrfachpotenz")
        return _begrenzt(x ** (-int(e) if negativ else int(e)))

    def atom(self) -> Fraction:
        t = self.nimm()
        if t == "(":
            self.tiefe += 1
            if self.tiefe > MAX_TIEFE:
                raise Unlesbar("zu tief geschachtelt")
            x = self.summe()
            if self.nimm() != ")":
                raise Unlesbar("Klammer fehlt")
            self.tiefe -= 1
            return x
        if t[0].isdigit():
            return Fraction(t.replace(",", "."))
        raise Unlesbar(f"Zahl erwartet statt {t!r}")


def werte_aus(behauptung: str) -> bool:
    """Evaluate one assertion exactly; raises :class:`Unlesbar`."""
    return _Parser(behauptung).kette()


# ---------------------------------------------------------------------------
# Visuals
# ---------------------------------------------------------------------------

_GEZEICHNET = ("bilder", "menge", "bildszene", "bildwoerter", "karten", "zahlenmauer",
               "rechendreieck", "uhr", "schriftlich", "wortgitter")
VISUALS = ("bruchstreifen", "number_line", "zahlenstrahl", "figur", "saeulendiagramm", "foto",
           *_GEZEICHNET)
_EINHEITEN = {"mm": 0.001, "cm": 0.01, "dm": 0.1, "m": 1.0, "km": 1000.0}
_LAENGE = re.compile(r"^(?:\w\s*=\s*)?(\d+(?:[.,]\d+)?)\s*(mm|cm|dm|km|m)?$")


def _zahl(wert: Any) -> Fraction | None:
    """A number, or a "3/4" / "0,75" string; None when it is neither."""
    if isinstance(wert, bool):
        return None
    try:
        if isinstance(wert, (int, float)):
            return Fraction(str(wert))
        if isinstance(wert, str) and re.fullmatch(
                r"\s*-?\d{1,9}(?:[.,]\d{1,9})?(?:\s*/\s*\d{1,9})?\s*", wert):
            return Fraction(re.sub(r"\s", "", wert).replace(",", "."))
    except (ValueError, ZeroDivisionError):
        return None
    return None


def _ganz(wert: Any) -> bool:
    return isinstance(wert, int) and not isinstance(wert, bool)


def _fehler_bruchstreifen(b: dict) -> Iterator[str]:
    streifen = _liste(b.get("streifen"))
    if not 1 <= len(streifen) <= 8:
        yield "streifen muss 1 bis 8 Streifen enthalten"
    for s in streifen:
        teile, farbe = _dict(s).get("teile"), _dict(s).get("gefaerbt", 0)
        if not _ganz(teile) or not 1 <= teile <= 24:
            yield f"teile={teile!r} muss zwischen 1 und 24 liegen"
        elif not _ganz(farbe) or not 0 <= farbe <= teile:
            yield f"gefaerbt={farbe!r} muss zwischen 0 und {teile} liegen"
        else:
            # A label that is itself a fraction must name what is drawn. Strips with nothing
            # coloured are for students to colour in, so there the label is the task.
            label = _zahl(str(_dict(s).get("label") or "").strip().strip("⟦⟧"))
            if farbe and label is not None and label != Fraction(farbe, teile):
                yield f"Beschriftung {_dict(s)['label']} passt nicht zu {farbe} von {teile} Teilen"


def _fehler_zahlenstrahl(b: dict) -> Iterator[str]:
    lo, hi = _zahl(b.get("min", 0)), _zahl(b.get("max", 10))
    if lo is None or hi is None or lo >= hi:
        yield "min und max müssen Zahlen mit min < max sein"
        return
    ticks = b.get("ticks", 10)
    if ticks is None:
        ticks = 10
    if not _ganz(ticks) or not 0 <= ticks <= 100:
        yield f"ticks={ticks!r} muss eine ganze Zahl von 0 bis 100 sein"
        ticks = None
    for m in _liste(b.get("marks")):
        roh = m.get("position", m.get("value", m.get("x"))) if isinstance(m, dict) else m
        pos = _zahl(roh)
        if pos is None or not lo <= pos <= hi:
            yield f"Markierung {roh!r} liegt nicht zwischen min und max"
    namen = b.get("tick_labels", "enden")
    if isinstance(namen, list):
        if ticks is not None and len(namen) != ticks + 1:
            yield f"tick_labels braucht {ticks + 1} Einträge, hat {len(namen)}"
    elif namen not in ("enden", "alle"):
        yield f"tick_labels={namen!r} ist unbekannt"


def _fehler_figur(b: dict) -> Iterator[str]:
    punkte = {}
    for name, xy in _dict(b.get("punkte")).items():
        koord = [_zahl(v) for v in _liste(xy)]
        if len(koord) != 2 or None in koord:
            yield f"Punkt {name} braucht zwei Koordinaten"
        else:
            punkte[name] = (float(koord[0]), float(koord[1]))
    if not _dict(b.get("punkte")):
        yield "punkte fehlt"
    elif len(b["punkte"]) > 26:
        yield "höchstens 26 Punkte; für Einheitsquadrate \"raster\": 1 verwenden"
    for name in ("einheit_mm", "raster"):
        if b.get(name) is not None and (_zahl(b[name]) is None or _zahl(b[name]) <= 0):
            yield f"{name} muss größer als 0 sein"

    def bekannt(name: Any) -> bool:
        return isinstance(name, str) and name in _dict(b.get("punkte"))

    massstab: list[tuple[str, float, str]] = []  # (side, label/drawn, unit kind)
    for seite in map(_dict, _liste(b.get("seiten"))):
        von, nach = seite.get("von"), seite.get("nach")
        if not (bekannt(von) and bekannt(nach)):
            yield f"Seite {von!r}-{nach!r} verweist auf einen unbekannten Punkt"
            continue
        m = _LAENGE.match(str(seite.get("label") or "").strip())
        if m and von in punkte and nach in punkte:
            gezeichnet = ((punkte[von][0] - punkte[nach][0]) ** 2
                          + (punkte[von][1] - punkte[nach][1]) ** 2) ** 0.5
            if gezeichnet == 0:
                yield f"Seite {von}{nach} hat die gezeichnete Länge 0"
                continue
            wert = float(m.group(1).replace(",", ".")) * _EINHEITEN.get(m.group(2), 1.0)
            massstab.append((f"{von}{nach}", wert / gezeichnet, "mass" if m.group(2) else ""))
    for k in map(_dict, _liste(b.get("kreise"))):
        radius = _zahl(k.get("radius"))
        if not bekannt(k.get("mittelpunkt")) or radius is None or radius <= 0:
            yield "Kreis braucht einen bekannten mittelpunkt und radius > 0"
    for w in _liste(b.get("rechte_winkel")):
        if not bekannt(w):
            yield f"rechter Winkel bei unbekanntem Punkt {w!r}"
            continue
        arme = [punkte[n] for t in map(_dict, _liste(b.get("seiten")))
                for m, n in ((t.get("von"), t.get("nach")), (t.get("nach"), t.get("von")))
                if m == w and bekannt(n) and n in punkte]
        if w not in punkte or len(arme) < 2:
            continue
        x, y = punkte[w]
        vektoren = [(px - x, py - y) for px, py in arme]
        if not any(abs(ax * bx + ay * by) <= 0.02 * math.hypot(ax, ay) * math.hypot(bx, by)
                   for i, (ax, ay) in enumerate(vektoren) for bx, by in vektoren[i + 1:]):
            yield f"Der Winkel bei {w} ist als rechter Winkel markiert, aber nicht so gezeichnet"
    if b.get("massstabsgetreu") is True and massstab:
        for art in ("mass", ""):
            gruppe = [(n, f) for n, f, a in massstab if a == art]
            if not gruppe:
                continue
            mitte = sorted(f for _, f in gruppe)[len(gruppe) // 2]
            falsch = [n for n, f in gruppe if mitte == 0 or abs(f / mitte - 1) > 0.03]
            if falsch:
                yield ("massstabsgetreu, aber die Seitenbeschriftungen passen nicht zu den "
                       f"Koordinaten (Seite {', '.join(falsch)})")


def _fehler_saeulen(b: dict) -> Iterator[str]:
    kategorien, werte = _liste(b.get("kategorien")), _liste(b.get("werte"))
    if not kategorien or len(kategorien) != len(werte):
        yield "kategorien und werte müssen gleich lang und nicht leer sein"
    zahlen = [_zahl(w) for w in werte if w is not None]
    if any(z is None or z < 0 for z in zahlen):
        yield "werte müssen Zahlen ab 0 oder null sein"
        return
    for name in ("achse_max", "achse_schritt"):
        if name in b and b[name] is not None:
            z = _zahl(b[name])
            if z is None or z <= 0:
                yield f"{name} muss größer als 0 sein"
            elif name == "achse_max" and any(w > z for w in zahlen):
                yield "ein Wert ist größer als achse_max"


def _renderer() -> Any:
    ordner = str(Path(__file__).resolve().parents[1] / "skills/at-unterrichtsplanung/scripts")
    if ordner not in sys.path:
        sys.path.insert(0, ordner)
    import visuals
    return visuals


def _fehler_gezeichnet(b: dict) -> Iterator[str]:
    """Pictures and practice forms: the drawing code itself says whether it can draw them."""
    fehler = _renderer().build_drawing(b, 470).error
    if fehler:
        yield fehler


def _fehler_foto(b: dict) -> Iterator[str]:
    _renderer()
    from lesson_common import resolve_foto
    fehler = resolve_foto(b, 470)["error"]
    if fehler:
        yield fehler


_VISUAL_PRUEFER = {
    **dict.fromkeys(_GEZEICHNET, _fehler_gezeichnet), "foto": _fehler_foto,
    "bruchstreifen": _fehler_bruchstreifen, "number_line": _fehler_zahlenstrahl,
    "zahlenstrahl": _fehler_zahlenstrahl, "figur": _fehler_figur,
    "saeulendiagramm": _fehler_saeulen,
}


def _alle_dicts(wert: Any, pfad: str = "$") -> Iterator[tuple[str, dict]]:
    if isinstance(wert, dict):
        yield pfad, wert
        for k, v in wert.items():
            yield from _alle_dicts(v, f"{pfad}.{k}")
    elif isinstance(wert, list):
        for i, v in enumerate(wert):
            yield from _alle_dicts(v, f"{pfad}[{i}]")


# ---------------------------------------------------------------------------
# Fractions written as bare text
# ---------------------------------------------------------------------------

_NACKTER_BRUCH = re.compile(
    r"(?<![\d/])(?<!\d[.,])(?<!Schuljahr )\d{1,3}/\d{1,3}(?![\d/]|[.,]\d)")
_KEIN_TEXT = ("type", "kind", "role", "style", "key", "id", "audience", "theme", "quelle",
              "abbildungen", "beschreibung", "position", "value", "min", "max", "punkte",
              "von", "nach", "mittelpunkt", "kompetenz_id", "quelle_hinweis")


def _texte(wert: Any, pfad: str) -> Iterator[tuple[str, str]]:
    if isinstance(wert, str):
        yield pfad, wert
    elif isinstance(wert, list):
        for i, v in enumerate(wert):
            yield from _texte(v, f"{pfad}[{i}]")
    elif isinstance(wert, dict):
        # Verbatim curriculum quotes are never touched.
        if wert.get("type") == "kompetenzbezug" or (
                wert.get("type") == "herkunftsblock" and wert.get("amtlich") is True):
            return
        for k, v in wert.items():
            if k not in _KEIN_TEXT + GEHEIM:
                yield from _texte(v, f"{pfad}.{k}")


# ---------------------------------------------------------------------------
# Whole-document check
# ---------------------------------------------------------------------------


def _hat_loesung(loesung: Any) -> bool:
    return any(str(x).strip() for name in ("ergebnis", "erwartung")
               for x in (lambda v: v if isinstance(v, list) else [v])(
                   _dict(loesung).get(name)) if x is not None)


def _ist_mathematik(daten: dict) -> tuple[bool, bool]:
    """``(competence id is mathematics, document is mathematics)``."""
    per_id = any(".M." in str(d.get("kompetenz_id", "")) for _, d in _alle_dicts(daten))
    fach = str(_dict(daten.get("shared")).get("subject", ""))
    return per_id, per_id or "mathematik" in fach.lower()


def pruefe_daten(daten: dict) -> list[Verletzung]:
    """Every violation in an already-parsed lesson document."""
    v: list[Verletzung] = []
    per_id, ist_mathe = _ist_mathematik(daten)
    dokumente = _dokumente(daten)
    blatt = next(((p, d) for i, p, d in dokumente if i == LOESUNGEN_ID), None)

    nummern: dict[str, set[str]] = {}  # key -> labels on the solution sheet
    if blatt:
        pfad, doc = blatt
        shared = _shared(daten, doc)
        if doc.get("audience") != "teacher":
            v.append(Verletzung(REGEL_BLATT_NICHT_LEHRKRAFT,
                                "Das Lösungsblatt braucht audience \"teacher\".", pfad))
        for s, sektion in enumerate(_liste(doc.get("sections"))):
            for e in _ereignisse(_liste(_dict(sektion).get("blocks")), shared,
                                 f"{pfad}.sections[{s}].blocks"):
                if e.block.get("type") != "loesung":
                    continue
                key = str(e.block.get("key", ""))
                nummern.setdefault(key, set()).add(_nummer(e.block.get("label")))
                if not _hat_loesung(_dict(shared.get(key)).get("loesung")):
                    v.append(Verletzung(
                        REGEL_BLATT_UNVOLLSTAENDIG,
                        f"loesung-Block verweist auf {key!r}, dafür gibt es in shared keine "
                        "Lösung.", e.pfad))

    erledigt: set[str] = set()
    hat_aufgaben = False
    for doc_id, pfad, doc in dokumente:
        if not _ist_schuelerdokument(doc_id, doc):
            continue
        shared = _shared(daten, doc)
        aufgaben, neue = _analysiere(doc, shared, pfad)
        v.extend(neue)
        hat_aufgaben = hat_aufgaben or bool(aufgaben or neue)
        for a in aufgaben:
            if not _hat_loesung(_dict(shared.get(a.key)).get("loesung")):
                if a.key not in erledigt:
                    v.append(Verletzung(
                        REGEL_LOESUNG_FEHLT,
                        f"Aufgabe {a.key!r} hat keine Lösung (loesung.ergebnis oder "
                        "loesung.erwartung).", a.pfad))
            if blatt:
                if a.key not in nummern:
                    if a.key not in erledigt:
                        v.append(Verletzung(
                            REGEL_BLATT_UNVOLLSTAENDIG,
                            f"Aufgabe {a.key!r} fehlt im Lösungsblatt.", a.pfad))
                elif a.label not in nummern[a.key] and (
                        a.label or any(re.search(r"\d", n) for n in nummern[a.key])):
                    v.append(Verletzung(
                        REGEL_NUMMER,
                        f"Aufgabe {a.key!r} hat im Schülerdokument die Nummer {a.label!r}, "
                        f"im Lösungsblatt {', '.join(map(repr, sorted(nummern[a.key])))}.",
                        a.pfad))
            erledigt.add(a.key)
        for s, sektion in enumerate(_liste(doc.get("sections"))):
            for e in _ereignisse(_liste(_dict(sektion).get("blocks")), shared,
                                 f"{pfad}.sections[{s}].blocks"):
                if e.block.get("type") == "loesung":
                    v.append(Verletzung(REGEL_LOESUNG_IM_SCHUELERMATERIAL,
                                        "loesung-Block in einem Schülerdokument.", e.pfad))
        v.extend(_pruefe_lesetexte(pfad, doc, shared))
        if ist_mathe:
            v.extend(_pruefe_brueche(pfad, doc, shared))
    if hat_aufgaben and not blatt:
        v.append(Verletzung(
            REGEL_BLATT_FEHLT,
            f"Es gibt Aufgaben für Schüler:innen, aber kein Dokument {LOESUNGEN_ID!r}."))

    for key, wert in _dict(daten.get("shared")).items():
        loesung = _dict(wert).get("loesung")
        if not isinstance(loesung, dict):
            continue
        v.extend(_pruefe_rechnungen(key, loesung, per_id))

    for pfad, block in _alle_dicts(daten):
        art = block.get("type")
        if isinstance(art, str) and art in _VISUAL_PRUEFER:
            v.extend(Verletzung(REGEL_ABBILDUNG, f"{art}: {grund}.", pfad)
                     for grund in _VISUAL_PRUEFER[art](block))
    return v


def _absaetze(b: dict) -> list[str]:
    """Paragraphs as the renderer counts them (lesson_common.lesetext_absaetze)."""
    roh = b.get("absaetze") or b.get("text") or []
    if isinstance(roh, str):
        roh = re.split(r"\n\s*\n", roh)
    return [str(a).strip() for a in _liste(roh) if a is not None and str(a).strip()]


_ABSATZ = re.compile(r"\bAbs(?:atz|ätzen?)\s+(\d{1,2})(?:\s*(?:bis|und|oder|[-–/,])\s*(\d{1,2}))?")


def _pruefe_lesetexte(pfad: str, doc: dict, shared: dict) -> Iterator[Verletzung]:
    """Reading texts have content, and "Absatz 3" in a task exists and is numbered."""
    texte, stellen = [], []
    for s, sektion in enumerate(_liste(doc.get("sections"))):
        for e in _ereignisse(_liste(_dict(sektion).get("blocks")), shared,
                             f"{pfad}.sections[{s}].blocks"):
            if e.block.get("type") == "lesetext":
                texte.append(e.block)
                if not _absaetze(e.block):
                    yield Verletzung(REGEL_LESETEXT, "Lesetext ohne absaetze.", e.pfad)
            elif e.block.get("type") != "from_shared":
                flach = {k: w for k, w in e.block.items()
                         if k not in ("blocks", "left", "right", "niveaus")}
                stellen += _texte(flach, e.pfad)
    if not texte:
        return
    hoechste = max((len(_absaetze(t)) for t in texte if t.get("nummerieren") is not False
                    and len(_absaetze(t)) > 1), default=0)
    for p, text in stellen:
        for m in _ABSATZ.finditer(text):
            if max(int(n) for n in m.groups() if n) > hoechste:
                yield Verletzung(
                    REGEL_LESETEXT, f"„{m.group(0)}“ gibt es nicht: Der Lesetext hat "
                    f"{hoechste or 'keine'} nummerierte Absätze.", p)


def _pruefe_brueche(pfad: str, doc: dict, shared: dict) -> Iterator[Verletzung]:
    stellen: dict[str, str] = {}
    for name in ("eyebrow", "title", "meta", "standard_text", "footer_note"):
        for p, t in _texte(doc.get(name), f"{pfad}.{name}"):
            stellen[p] = t
    for s, sektion in enumerate(_liste(doc.get("sections"))):
        basis = f"{pfad}.sections[{s}]"
        stellen.update(_texte(_dict(sektion).get("heading"), f"{basis}.heading"))
        for e in _ereignisse(_liste(_dict(sektion).get("blocks")), shared, f"{basis}.blocks"):
            if e.block.get("type") == "from_shared":
                continue
            # Containers are walked by _ereignisse itself.
            flach = {k: w for k, w in e.block.items()
                     if k not in ("blocks", "left", "right", "niveaus")}
            stellen.update(_texte(flach, e.pfad))
    for p, text in stellen.items():
        treffer = _NACKTER_BRUCH.findall(re.sub(r"⟦[^⟧]*⟧", " ", text))
        if treffer:
            yield Verletzung(
                REGEL_BRUCH,
                f"Bruch als Fließtext: {', '.join(treffer)}; bitte als ⟦Zähler/Nenner⟧ "
                "schreiben.", p)


def _pruefe_rechnungen(key: str, loesung: dict, per_id: bool) -> Iterator[Verletzung]:
    pfad = f"$.shared.{key}.loesung"
    roh = loesung.get("pruefung")
    behauptungen = [roh] if isinstance(roh, str) else _liste(roh)
    for i, b in enumerate(behauptungen):
        ort = f"{pfad}.pruefung[{i}]"
        try:
            if not isinstance(b, str):
                raise Unlesbar("keine Zeichenkette")
            if not werte_aus(b):
                yield Verletzung(REGEL_RECHNUNG_FALSCH, f"{key}: {b!r} ist falsch.", ort)
        except Unlesbar as exc:
            yield Verletzung(REGEL_RECHNUNG_UNLESBAR,
                             f"{key}: {str(b)[:80]!r} nicht auswertbar ({exc}).", ort)
    if per_id and not behauptungen and re.search(r"\d", str(loesung.get("ergebnis") or "")):
        yield Verletzung(REGEL_PRUEFUNG_FEHLT,
                         f"{key}: Ergebnis mit Zahl, aber keine pruefung.", pfad)


# ---------------------------------------------------------------------------
# Mode 2: the worksheet as plain text, without solutions
# ---------------------------------------------------------------------------

_KI = {"nicht": "ohne KI", "unterstuetzend": "KI unterstützend erlaubt",
       "arbeitsschritte": "KI nur für diese Arbeitsschritte"}


def _z(wert: Any) -> str:
    return "" if wert is None else str(wert)


def _mit_label(block: dict, text: str) -> str:
    label = _z(block.get("label")).rstrip(":")
    trenner = ": " if re.search(r"\w", label) else " "  # "★" braucht keinen Doppelpunkt
    return f"{label}{trenner}{text}" if label and text else label or text


def _zeile(zellen: list) -> str:
    return "| " + " | ".join(_z(c).strip() or "____" for c in zellen) + " |"


def _bildname(wert: Any) -> str:
    wert = wert if isinstance(wert, dict) else {"bild": wert}
    bild = f"Bild: {_z(wert['bild'])}" if wert.get("bild") else ""
    return ", ".join(t for t in (bild, _z(wert.get("wort")), _z(wert.get("text"))) if t)


def _gezeichnet_zeilen(b: dict) -> list[str]:
    art = b.get("type")

    def leer(v: Any) -> str:
        return "__" if v is None else str(v)

    if art == "foto":
        return [f"[Foto: {_z(b.get('beschreibung'))}]"]
    if art == "menge":
        if b.get("mengen"):
            return ["[Bilder zum Zählen] " + "; ".join(
                f"{chr(97 + i)}) {m.get('anzahl')} × {_z(m.get('bild'))}"
                for i, m in enumerate(map(_dict, _liste(b["mengen"]))))]
        menge = b.get("gruppen") or b.get("anzahl")
        return [f"[Bilder zum Zählen: {menge} × {_z(b.get('bild'))}]"]
    if art in ("bilder", "karten", "bildwoerter"):
        teile = _liste(b.get("woerter" if art == "bildwoerter" else art))
        zusatz = {"linie": "; darunter je eine Schreiblinie", "artikel": "; Artikel fehlt: ______",
                  "artikelwahl": "; darunter Wort und der / die / das zum Einkreisen",
                  "mehrzahl": "; Mehrzahl fehlt", "keine": ""}.get(str(b.get("beschriftung")), "")
        return [f"[{ {'bilder': 'Bilder', 'karten': 'Karten'}.get(art, 'Bildwörter') }{zusatz}]"] \
            + [f"  {i}. {_bildname(t)}" for i, t in enumerate(teile, 1)]
    if art == "bildszene":
        aus = ["[Bildszene]"]
        for t in map(_dict, _liste(b.get("teile"))):
            if t.get("wo"):
                bezug = " und ".join(map(_z, _liste(t.get("bezug")) or [t.get("bezug")]))
                aus.append(f"  {_z(t.get('bild'))}: {_z(t['wo'])} {bezug}")
            else:
                aus.append(f"  {_z(t.get('bild') or t.get('name') or 'eigene Form')} bei x "
                           f"{t.get('x', 'Mitte')}, y {t.get('y', 'unten')}")
        return aus + [f"  Beschriftung an {_z(l.get('ziel'))}: {_z(l.get('text')) or '______'}"
                      for l in map(_dict, _liste(b.get("beschriftungen")))]
    if art == "zahlenmauer":
        return ["[Zahlenmauern, unterste Reihe zuerst; jeder Stein ist die Summe der zwei Steine "
                "darunter]"] + ["  " + " | ".join(" ".join(map(leer, _liste(r))) for r in _liste(m))
                                for m in _liste(b.get("mauern"))]
    if art == "rechendreieck":
        return ["[Rechendreiecke: innen a, b, c; außen a+b, b+c, c+a]"] + [
            f"  innen {' '.join(map(leer, _liste(d.get('innen'))))}; "
            f"außen {' '.join(map(leer, _liste(d.get('aussen'))))}"
            for d in map(_dict, _liste(b.get("dreiecke")))]
    if art == "uhr":
        zeiger = b.get("zeiger", True) is not False
        return [f"[Uhren: {'Zeiger zeigen' if zeiger else 'ohne Zeiger, darunter steht'}] "
                + ", ".join(_z(_dict(u).get("zeit")) or "leer" for u in _liste(b.get("uhren")))]
    if art == "schriftlich":
        return ["[Schriftliche Rechnungen auf Karo] " + "; ".join(
            f" {_z(a.get('operation'))} ".join(map(str, _liste(a.get("zahlen"))))
            for a in map(_dict, _liste(b.get("aufgaben"))))]
    return ["[Wortgitter]"] + [f"  {' '.join(_z(z))}" for z in _liste(b.get("gitter"))]


def _visual_zeilen(b: dict) -> list[str]:
    """Only what is drawn: positions as seen, never coordinates or alt text."""
    art = b.get("type")
    kopf = [_z(b.get("label"))] if b.get("label") else []
    if art == "bruchstreifen":
        return kopf + [
            f"[Bruchstreifen: {_dict(s).get('teile')} gleiche Teile, davon "
            f"{_dict(s).get('gefaerbt', 0)} gefärbt] {_z(_dict(s).get('label'))}".rstrip()
            for s in _liste(b.get("streifen"))]
    if art in ("number_line", "zahlenstrahl"):
        lo, hi = _zahl(b.get("min", 0)), _zahl(b.get("max", 10))
        ticks = b.get("ticks", 10)
        ticks = ticks if _ganz(ticks) else 10
        namen = b.get("tick_labels", "enden")
        if isinstance(namen, list):
            schrift = "Beschriftung der Striche: " + ", ".join(_z(n) or "-" for n in namen)
        elif namen == "alle":
            schrift = f"alle Striche beschriftet, von {b.get('min', 0)} bis {b.get('max', 10)}"
        else:
            schrift = f"Enden beschriftet: {b.get('min', 0)} und {b.get('max', 10)}"
        aus = kopf + [f"[Zahlenstrahl: {ticks} Abschnitte; {schrift}]"]
        for m in _liste(b.get("marks")):
            m = m if isinstance(m, dict) else {"position": m}
            pos = _zahl(m.get("position", m.get("value", m.get("x"))))
            if pos is None or lo is None or hi is None or lo >= hi:
                continue
            anteil = (pos - lo) / (hi - lo)
            strich = anteil * ticks
            ort = (f"bei Strich {strich} von {ticks} (von links, Start = 0)"
                   if ticks and strich.denominator == 1
                   else f"bei etwa {float(anteil):.0%} der Strecke")
            aus.append(f"  Markierung {_z(m.get('label')) or '(ohne Namen)'} {ort}")
        return aus
    if art == "figur":
        aus = kopf + [f"[Figur mit den Punkten {', '.join(_dict(b.get('punkte')))}"
                      f"{', maßstabsgetreu' if b.get('massstabsgetreu') is True else ''}]"]
        for s in map(_dict, _liste(b.get("seiten"))):
            aus.append(f"  Seite {s.get('von')}{s.get('nach')}: "
                       f"{_z(s.get('label')) or 'ohne Beschriftung'}")
        for k in map(_dict, _liste(b.get("kreise"))):
            aus.append(f"  Kreis um {k.get('mittelpunkt')}: "
                       f"{_z(k.get('label')) or 'ohne Beschriftung'}")
        if b.get("rechte_winkel"):
            aus.append("  Rechte Winkel bei: " + ", ".join(map(_z, _liste(b["rechte_winkel"]))))
        return aus
    if art in _GEZEICHNET or art == "foto":
        return kopf + _gezeichnet_zeilen(b)
    werte = ", ".join(
        f"{k}: {'leer (selbst einzeichnen)' if w is None else w}"
        for k, w in zip(_liste(b.get("kategorien")), _liste(b.get("werte"))))
    return kopf + [f"[Säulendiagramm ({_z(b.get('einheit'))}), Achse ab 0 bis "
                   f"{b.get('achse_max', 'offen')}, Schritt {b.get('achse_schritt', 'offen')}] "
                   f"{werte}"]


def _block_zeilen(b: dict, shared: dict, tags: set[str], aus_shared: bool = False) -> list[str]:
    art = b.get("type")
    if art == "from_shared" and not aus_shared:
        key = str(b.get("key", ""))
        zeilen = []
        for kind in _schuelerbloecke(key, shared):
            zeilen += _block_zeilen(kind, shared, tags, True)
        nummer = _nummer(b.get("label"))
        kopf = f"{nummer}." if nummer else ""
        if key in tags:
            kopf = f"[{key}] {kopf}".rstrip()
        return ([kopf] if kopf and zeilen else []) + zeilen
    if art == "loesung":
        return []
    if art in ("group", "herkunftsblock", "columns", "niveau_spalte"):
        zeilen = []
        for i, (_, kinder) in enumerate(_kinder(b, "")):
            if art == "niveau_spalte":
                n = _dict(_liste(b.get("niveaus"))[i])
                zeilen.append(f"-- {_z(n.get('label'))} {_z(n.get('titel'))}".rstrip())
            for kind in kinder:
                zeilen += _block_zeilen(_dict(kind), shared, tags, aus_shared)
        return zeilen
    if art in VISUALS:
        return _visual_zeilen(b)
    if art in ("workspace", "answer_box", "labeled_box"):
        lineatur = f" ({b['lineatur']})" if b.get("lineatur") else ""
        return [_mit_label(b, f"[Antwortfeld{lineatur}]")]
    if art == "fill_in":
        return [_mit_label(b, "______")]
    if art in ("table", "data_table", "fill_table"):
        kopf = b.get("headers")
        aus = [_zeile(kopf if isinstance(kopf, list) else [kopf])] if kopf else []
        rows = b.get("rows")
        if isinstance(rows, list):
            for r in rows:
                zellen = r if isinstance(r, list) else list(r.values()) \
                    if isinstance(r, dict) else [r]
                aus.append(_zeile(zellen))
        elif rows and art != "fill_table":
            aus.append(_z(rows))
        else:
            aus.append(f"({_z(b.get('blank_rows') or rows or 3)} leere Zeilen zum Ausfüllen)")
        return ([_z(b["label"])] if b.get("label") else []) + aus
    if art == "cards":
        return [f"- {_z(c.get('title'))}: {_z(c.get('text'))}" if isinstance(c, dict)
                else f"- {c}" for c in _liste(b.get("items"))]
    if art == "phase_header":
        return [f"-- {_z(b.get('name'))}"]
    if art == "ki_einsatz":
        regel = str(b.get("regel") or "").strip().lower()
        schritte = ", ".join(map(_z, _liste(b.get("arbeitsschritte"))))
        erlaubt = regel in _KI and regel != "nicht"  # as printed: no reason for "ohne KI"
        return [" ".join(x for x in (f"KI-Einsatz: {_KI.get(regel, _KI['nicht'])}.", schritte,
                                     _z(b.get("hinweis")) if erlaubt else "") if x)]
    if art == "lesetext":
        absaetze = _absaetze(b)
        nummern = b.get("nummerieren") is not False and len(absaetze) > 1
        titel = _z(b.get("titel") or b.get("title"))
        return ([titel] if titel else []) + [
            f"({i}) {_z(a)}" if nummern else _z(a) for i, a in enumerate(absaetze, 1)] + (
            [f"Quelle: {_z(b['quelle'])}"] if b.get("quelle") else [])
    if art == "uebergreifende_themen_tag":
        return ["Themen: " + ", ".join(map(_z, _liste(b.get("themen"))))]
    if art == "source_card":
        teile = [_z(b.get(k)) for k in ("title", "author", "date", "origin", "excerpt", "text")]
        return [t for t in teile if t]
    text = _z(b.get("text") or b.get("body") or b.get("content"))
    zeilen = [_mit_label(b, text)] if text or b.get("label") else []
    return zeilen + [f"- {x}" for x in _liste(b.get("items")) if isinstance(x, str)]


def aufgabenblatt(daten: dict, dokument: str | None = None) -> str:
    """Plain-text sheet of everything students see. Raises ``ValueError`` for
    an unknown document id."""
    docs = [(i, p, d) for i, p, d in _dokumente(daten) if _ist_schuelerdokument(i, d)]
    if dokument is not None:
        docs = [x for x in docs if x[0] == dokument]
        if not docs:
            raise ValueError(f"kein Schülerdokument mit id {dokument!r}")
    if not docs:
        return "Keine Schülerdokumente vorhanden."
    aus: list[str] = []
    for doc_id, pfad, doc in docs:
        shared = _shared(daten, doc)
        tags = {a.key for a in _analysiere(doc, shared, pfad)[0]}
        sauber = _ohne_geheimes({k: w for k, w in doc.items() if k != "shared"})
        if len(docs) > 1:
            aus.append(f"===== Dokument: {doc_id} =====")
        aus += [_z(sauber[k]) for k in ("eyebrow", "title", "meta", "standard_text",
                                        "prerequisite_standard") if sauber.get(k)]
        for sektion in map(_dict, _liste(sauber.get("sections"))):
            aus += ["", f"## {_z(sektion.get('heading'))}"]
            for block in _liste(sektion.get("blocks")):
                aus += _block_zeilen(_dict(block), shared, tags)
        if sauber.get("footer_note"):
            aus += ["", _z(sauber["footer_note"])]
        aus.append("")
    return "\n".join(aus).rstrip()


# ---------------------------------------------------------------------------
# Mode 3: compare a blind solution with the answer key
# ---------------------------------------------------------------------------

GLEICH, ABWEICHUNG, VON_HAND = "uebereinstimmung", "abweichung", "von-hand-vergleichen"
FEHLT, UNKLAR = "blindloesung-fehlt", "unklar"
_OFFEN_SCHLECHT = (ABWEICHUNG, FEHLT, UNKLAR, REGEL_LOESUNG_FEHLT)
_REINE_ZAHL = re.compile(
    r"^(?P<waehrung>€\s*)?(?P<minus>[-−]\s*)?"
    r"(?:(?P<ganz>\d+) (?=\d+\s*/))?"
    r"(?P<zahl>[1-9]\d{0,2}(?:[. ]\d{3})+(?:\.\d+)?(?!\d)|\d+(?:\.\d+)?)"
    r"(?:\s*/\s*(?P<nenner>\d+))?"
    r"\s*(?P<einheit>(?:[^\W\d_]|[€%°])(?:[^\W\d_]|[€%°²³/])*)?$")


def _normal(text: Any) -> str:
    t = re.sub(r"(\d)⟦", r"\1 ⟦", str(text))
    t = re.sub(r"⟦([^⟧]*)⟧", r"\1", t).replace("**", "")
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)
    return " ".join(t.split()).casefold().rstrip(" .!;:")


def _als_zahl(text: str) -> tuple[Fraction, str] | None:
    """``(value, unit)`` when the whole (normalised) answer is one number."""
    m = _REINE_ZAHL.match(text) if len(text) <= 60 else None
    if not m:
        return None
    zahl = m.group("zahl")
    if re.fullmatch(r"[1-9]\d{0,2}(?:[. ]\d{3})+(?:\.\d+)?", zahl):
        # German thousands separators; a decimal comma is already a dot here.
        zahl = re.sub(r"[. ](?=\d{3}(?!\d))", "", zahl)
    wert = Fraction(zahl)
    if m.group("nenner"):
        if int(m.group("nenner")) == 0:
            return None
        wert /= int(m.group("nenner"))
    wert += int(m.group("ganz") or 0)
    einheit = "€" if m.group("waehrung") else m.group("einheit") or ""
    return (-wert if m.group("minus") else wert), einheit


def vergleiche(erwartet: str, blind: str) -> str:
    a, b = _normal(erwartet), _normal(blind)
    # "4 000 m" and "4000 m" are the same, also inside a longer answer.
    a, b = (re.sub(r"(?<![\d/])(\d{1,3})((?: \d{3})+)(?![\d/]| */)",
                   lambda m: m[1] + m[2].replace(" ", ""), t) for t in (a, b))
    # Punctuation between words never changes an answer ("Umfang: 20 cm, …").
    if re.sub(r"[:;,.](?=\s)", "", a) == re.sub(r"[:;,.](?=\s)", "", b):
        return GLEICH
    za, zb = _als_zahl(a), _als_zahl(b)
    if za is None or zb is None:
        return VON_HAND
    if za == zb:
        return GLEICH
    if za[0] == zb[0] and not (za[1] and zb[1]):
        return VON_HAND  # same number, one side without a unit
    return ABWEICHUNG


def blindvergleich(daten: dict, blind: Any) -> list[dict[str, str]]:
    """One result per student task (and per answer given for it). Raises
    ``ValueError`` when the blind file has the wrong shape."""
    mappings = blind if isinstance(blind, list) else [blind]
    if not all(isinstance(m, dict) for m in mappings):
        raise ValueError("Blindlösung muss ein Objekt {key: {ergebnis, unklar}} sein")
    aufgaben: dict[str, tuple[str, dict]] = {}
    for doc_id, pfad, doc in _dokumente(daten):
        if _ist_schuelerdokument(doc_id, doc):
            shared = _shared(daten, doc)
            for a in _analysiere(doc, shared, pfad)[0]:
                aufgaben.setdefault(a.key, (a.label, _dict(shared.get(a.key))))
    ergebnisse = []
    for key, (label, wert) in aufgaben.items():
        loesung = _dict(wert.get("loesung"))
        soll = _z(loesung.get("ergebnis")).strip()
        erwartung = loesung.get("erwartung")
        erwartung = " / ".join(map(_z, erwartung)) if isinstance(erwartung, list) \
            else _z(erwartung)
        antworten = [m[key] for m in mappings if key in m] or [None]
        for antwort in antworten:
            if isinstance(antwort, (str, int, float)):
                antwort = {"ergebnis": antwort}
            antwort = _dict(antwort)
            ist = _z(antwort.get("ergebnis")).strip()
            unklar = _z(antwort.get("unklar")).strip()
            if unklar:
                status = UNKLAR
            elif not _hat_loesung(loesung):
                status = REGEL_LOESUNG_FEHLT
            elif not ist:
                status = FEHLT
            elif not soll:
                status = VON_HAND
            else:
                status = vergleiche(soll, ist)
            ergebnisse.append({
                "key": key, "label": label, "status": status, "loesung": soll or erwartung,
                "blind": ist, "unklar": unklar})
    return ergebnisse


def format_blind(ergebnisse: list[dict[str, str]], quelle: str) -> str:
    zeilen = [f"pruefe_aufgaben --blind: {quelle}"]
    if not ergebnisse:
        zeilen.append("Keine Aufgaben für Schüler:innen gefunden.")
        return "\n".join(zeilen)
    for e in ergebnisse:
        nummer = f" {e['label']}." if e["label"] else ""
        zeilen.append(f"  [{e['key']}]{nummer} {e['status']}")
        if e["status"] != GLEICH:
            zeilen.append(f"      Lösungsblatt: {e['loesung'] or '-'}")
            zeilen.append(f"      Blindlösung:  {e['blind'] or '-'}")
        if e["unklar"]:
            zeilen.append(f"      Unklar:       {e['unklar']}")
    schlecht = sum(e["status"] in _OFFEN_SCHLECHT for e in ergebnisse)
    hand = [e["key"] for e in ergebnisse if e["status"] == VON_HAND]
    if schlecht:
        zeilen.append(f"{schlecht} Problem(e) -- nicht bestätigt.")
    if hand:
        zeilen.append(f"Noch zu entscheiden (von Hand vergleichen): {', '.join(hand)}. "
                      "Der Lauf ist damit NICHT vollständig bestätigt.")
    if not schlecht and not hand:
        zeilen.append("Alle Ergebnisse stimmen mit der Blindlösung überein.")
    return "\n".join(zeilen)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def format_text(verletzungen: list[Verletzung], quelle: str) -> str:
    zeilen = [f"pruefe_aufgaben: {quelle}"]
    if not verletzungen:
        zeilen.append("Keine Verletzungen in den automatisch prüfbaren Punkten.")
        return "\n".join(zeilen)
    zeilen.append(f"{len(verletzungen)} Verletzung(en):")
    for v in verletzungen:
        ort = f" ({v.pfad})" if v.pfad else ""
        zeilen.append(f"  - [{v.regel}]{ort}: {v.meldung}")
    return "\n".join(zeilen)


def _lade(pfad: str) -> Any:
    return json.loads(Path(pfad).read_text(encoding="utf-8"))


def _cli(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("lesson_json", help="Pfad zu einer lesson.json-Datei")
    modus = ap.add_mutually_exclusive_group()
    modus.add_argument("--aufgabenblatt", action="store_true",
                       help="Schülersicht als Text, ohne Lösungen")
    modus.add_argument("--blind", metavar="DATEI", help="Blindlösung (JSON) vergleichen")
    ap.add_argument("--dokument", metavar="ID", help="nur dieses Dokument (--aufgabenblatt)")
    ap.add_argument("--json", action="store_true", help="maschinenlesbarer JSON-Bericht")
    args = ap.parse_args(argv)

    try:
        daten = _lade(args.lesson_json)
        if not isinstance(daten, dict) or not (
                isinstance(daten.get("documents"), list)
                or isinstance(daten.get("sections"), list)):
            raise ValueError("kein lesson.json (documents bzw. sections fehlt)")
        if args.aufgabenblatt:
            print(aufgabenblatt(daten, args.dokument))
            return 0
        if args.blind:
            ergebnisse = blindvergleich(daten, _lade(args.blind))
            print(json.dumps(ergebnisse, ensure_ascii=False, indent=2) if args.json
                  else format_blind(ergebnisse, args.lesson_json))
            return 1 if any(e["status"] in _OFFEN_SCHLECHT for e in ergebnisse) else 0
        verletzungen = pruefe_daten(daten)
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Fehler: konnte nicht gelesen/geprüft werden: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps([v.to_dict() for v in verletzungen], ensure_ascii=False, indent=2))
    else:
        print(format_text(verletzungen, args.lesson_json))
    return 1 if verletzungen else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(_cli())
