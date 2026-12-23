#!/usr/bin/env python3
"""Test generator: an order becomes a test (one or two versions) plus answer key with points.

    python3 leistungsfeststellung.py auftrag.json -o test.json

Tasks, numbers and answers come from uebungen.py. This program adds what a test needs: points
that add up, a scoring guide for every task, and the overview for the teacher. It never
proposes a grade or a key from points to grades; that decision is the teacher's.

Exit codes: 0 written, 2 the order is invalid or cannot be met (reason on stderr).

Pure stdlib, offline, deterministic.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import uebungen  # noqa: E402
from uebungen import AuftragFehler, _pruefe, _soll, _wahl, _zahl  # noqa: E402

ARTEN = {"schularbeit": "Schularbeit", "test": "Test", "lernzielkontrolle": "Lernzielkontrolle",
         "lernstand": "Lernstand"}
ANFORDERUNGEN = {"wissen": "Wissen und Können", "anwenden": "Anwenden",
                 "begruenden": "Begründen und Problemlösen"}
#: fields of the order that uebungen.py does not know
EIGENE = ("art", "dauer", "hilfsmittel", "hinweise")
FREMDE = ("titel", "fach", "grade", "subject", "kompetenz_id", "varianten", "seed", "uebungen")
EIGENE_JE_AUFGABE = ("punkte", "bewertung", "bereich", "anforderung", "material")
#: material that stands before the task; everything else belongs between task and answer
VORAN = ("lesetext", "source_card")
MATERIAL = VORAN + ("paragraph", "table", "list", "figur", "number_line", "zahlenstrahl", "bruchstreifen",
                    "saeulendiagramm", "aufgabengitter", "foto", "bilder", "bildszene", "bildwoerter")
NAME_ZEILE = "Name: ______________________    Klasse: ________    Datum: ____________"
FOLGEFEHLER = "Folgefehler werden nicht gewertet (§ 15 Abs. 3 Leistungsbeurteilungsverordnung)."
KEINE_NOTE = "Die Beurteilung trifft die Lehrkraft. Ein Notenschlüssel ist absichtlich nicht enthalten."

_ZAEHLBAR = {  # what one point-bearing part of a task is called
    "rechnen": "Rechnung", "einmaleins": "Rechnung", "brueche": "Rechnung", "umwandeln": "Umwandlung", "schriftlich": "Rechnung",
    "zahlenfolge": "Zahlenfolge", "zahlenmauer": "Mauer", "rechendreieck": "Rechendreieck",
    "uhr": "Uhr", "menge": "Anzahl", "bilder": "Antwort", "buchstabensalat": "Wort",
    "wortgitter": "Wort", "lueckentext": "Lücke", "purzelsatz": "Satz", "lagewoerter": "Satz"}
_LISTEN = {"schriftlich": "aufgaben", "zahlenmauer": "mauern", "rechendreieck": "dreiecke",
           "uhr": "uhren", "menge": "mengen", "bilder": "bilder", "rechnen": "items",
           "einmaleins": "items", "brueche": "items", "umwandeln": "items", "zahlenfolge": "items",
           "buchstabensalat": "items", "lagewoerter": "items"}


def _teile(u: dict, bloecke: list) -> int:
    """How many separately scorable parts the printed task has."""
    typ = u["typ"]
    if typ == "wortgitter":
        return len(u["woerter"])
    if typ == "purzelsatz":
        return len(u["saetze"])
    if typ == "lueckentext":
        return len(re.findall(r"\[\[[^\[\]]+\]\]", u["text"]))
    return sum(len(b[_LISTEN[typ]]) for b in bloecke if _LISTEN[typ] in b)


def _punkte(wert, wo: str) -> Fraction:
    _soll(type(wert) in (int, float) and 0 < wert <= 100 and (wert * 2) == int(wert * 2),
          f"{wo}: „punkte“ muss eine Zahl von 0,5 bis 100 in halben Schritten sein.")
    return Fraction(wert)


def _de(p: Fraction) -> str:
    return str(p.numerator) if p.denominator == 1 else f"{float(p):.1f}".replace(".", ",")


def _pkt(p: Fraction) -> str:
    return f"{_de(p)} {'Punkt' if p == 1 else 'Punkte'}"


def _bewertung(u: dict, punkte: Fraction, teile: int | None, wo: str) -> dict:
    """The scoring guide as one block. Its points always add up to those of the task."""
    eigene = u.get("bewertung")
    if eigene is not None:
        _soll(isinstance(eigene, list) and eigene and all(
            isinstance(b, dict) and set(b) == {"punkte", "fuer"} and isinstance(b["fuer"], str)
            and b["fuer"].strip() for b in eigene),
            f"{wo}: „bewertung“ ist eine Liste aus {{\"punkte\": …, \"fuer\": \"…\"}}.")
        zeilen = [(_punkte(b["punkte"], wo), b["fuer"].strip()) for b in eigene]
        summe = sum(p for p, _ in zeilen)
        _soll(summe == punkte, f"{wo}: Die Bewertung ergibt {_pkt(summe)}, die Aufgabe hat {_pkt(punkte)}.")
        return {"type": "list", "label": f"Bewertung ({_pkt(punkte)})",
                "items": [f"{_pkt(p)}: {fuer}" for p, fuer in zeilen]}
    _soll(teile, f"{wo}: Eine Aufgabe mit eigenem Text braucht eine „bewertung“: wofür es welche Punkte gibt.")
    je = punkte / teile
    _soll((je * 2).denominator == 1,
          f"{wo}: {_pkt(punkte)} lassen sich nicht auf {teile} Teile aufteilen. „punkte“ auf ein "
          f"Vielfaches von {_de(Fraction(teile, 2))} setzen oder „bewertung“ angeben.")
    return {"type": "labeled", "label": f"Bewertung ({_pkt(punkte)})",
            "text": f"je {_ZAEHLBAR[u['typ']]} {_pkt(je)} ({teile} × {_de(je)})"}


def build(auftrag: dict, woerter: dict | None = None) -> dict:
    """The material source for a test order; raises :class:`AuftragFehler`."""
    _soll(isinstance(auftrag, dict), "Der Auftrag muss ein JSON-Objekt sein.")
    _soll(not [k for k in auftrag if "note" in k.lower()],
          "Noten und Notenschlüssel erstellt dieses Programm nicht. Das entscheidet die Lehrkraft.")
    zuviel = sorted(set(auftrag) - set(EIGENE) - set(FREMDE))
    _soll(not zuviel, f"Unbekannte Felder im Auftrag: {', '.join(zuviel)}.")
    art = _wahl(auftrag, "art", None, tuple(ARTEN))
    dauer = _zahl(auftrag, "dauer", None, 5, 200)
    _soll(art not in ("test", "lernzielkontrolle") or dauer <= 15,
          "Ein Test oder eine beurteilte Lernzielkontrolle darf höchstens 15 Minuten dauern (§ 8 Abs. 4 "
          "Leistungsbeurteilungsverordnung). Zuerst prüfen, ob ein Test in diesem Fach zulässig ist (§ 8 "
          "Abs. 13); sonst „lernstand“ oder „schularbeit“.")
    hilfsmittel = auftrag.get("hilfsmittel", "")
    _soll(isinstance(hilfsmittel, str), "„hilfsmittel“ muss ein Text sein.")
    hinweise = auftrag.get("hinweise", [])
    _soll(isinstance(hinweise, list) and all(isinstance(h, str) and h.strip() for h in hinweise),
          "„hinweise“ ist eine Liste von Texten für die Lehrkraft.")
    aufgaben = auftrag.get("uebungen")
    _soll(isinstance(aufgaben, list) and aufgaben and all(isinstance(u, dict) for u in aufgaben),
          "„uebungen“ braucht 1 bis 10 Einträge.")
    _soll(art != "schularbeit" or len(aufgaben) >= 2 or not str(auftrag.get("fach") or "PRIM.M").endswith(".M"),
          "Eine Mathematik-Schularbeit braucht mindestens zwei voneinander unabhängige Aufgaben (§ 7 Abs. 4 "
          "Leistungsbeurteilungsverordnung).")
    mit_punkten = art != "lernstand"
    for i, u in enumerate(aufgaben, 1):
        wo = f"Aufgabe {i}"
        _soll("fuer_schnelle" not in u, f"{wo}: „fuer_schnelle“ gibt es hier nicht.")
        _soll(isinstance(u.get("bereich"), str) and u["bereich"].strip(),
              f"{wo}: „bereich“ fehlt: Was zeigt diese Aufgabe? Z. B. „Brüche vergleichen“.")
        _soll(u.get("anforderung") in ANFORDERUNGEN,
              f"{wo}: „anforderung“ muss eines von {', '.join(ANFORDERUNGEN)} sein.")
        _soll(mit_punkten == ("punkte" in u) and (mit_punkten or "bewertung" not in u),
              f"{wo}: „punkte“ fehlt." if mit_punkten else
              f"{wo}: Ein Lernstand wird nicht beurteilt und hat keine Punkte.")
        anders = u.get("variante_b", {})
        _soll(isinstance(anders, dict) and not set(anders) & (set(EIGENE_JE_AUFGABE) - {"material"}),
              f"{wo}: Punkte, Bewertung, Bereich und Anforderung gelten für A und B gleich.")
        for material in (u.get("material", []), anders.get("material", [])):
            _soll(isinstance(material, list) and all(
                isinstance(b, dict) and b.get("type") in MATERIAL for b in material),
                f"{wo}: „material“ ist eine Liste von Bausteinen: {', '.join(MATERIAL)}.")

    def ohne_eigene(u: dict) -> dict:
        rein = {k: v for k, v in u.items() if k not in EIGENE_JE_AUFGABE}
        if "variante_b" in rein:
            rein["variante_b"] = ohne_eigene(rein["variante_b"])
        return rein

    kids = auftrag.get("kompetenz_id")
    kids = kids if isinstance(kids, list) else [kids] if kids else []
    _soll(all(isinstance(k, str) and k for k in kids) and len(set(kids)) == len(kids) <= 4,
          "„kompetenz_id“ ist eine ID oder eine Liste von bis zu vier verschiedenen IDs.")
    quelle = uebungen.build(
        {**{k: v for k, v in auftrag.items() if k in FREMDE},
         "kompetenz_id": kids[0] if kids else None,
         "uebungen": [ohne_eigene(u) for u in aufgaben]}, woerter)
    shared, (*blaetter, loesungen) = quelle["shared"], quelle["documents"]
    kopf = f"{ARTEN[art]} · {shared['subject']}"
    alle_punkte = [_punkte(u["punkte"], f"Aufgabe {i}") for i, u in enumerate(aufgaben, 1)] \
        if mit_punkten else []
    gesamt = sum(alle_punkte)

    for v, blatt in enumerate(blaetter):
        suffix = "ab"[v] if len(blaetter) == 2 else ""
        blatt.update(id="test" + (f"_{suffix}" if suffix else ""), eyebrow=kopf, meta=NAME_ZEILE)
        rahmen = [f"**Zeit:** {dauer} Minuten"]
        rahmen += [f"**Punkte:** ______ von {_de(gesamt)}"] if mit_punkten else []
        rahmen += [f"**Erlaubt:** {hilfsmittel.strip()}"] if hilfsmittel.strip() else []
        neu: list = [{"type": "paragraph", "text": " \u2003 ".join(rahmen)}]
        nr = 0
        for block in blatt["sections"][0]["blocks"]:
            if block.get("type") == "group":
                u, key = aufgaben[nr], f"u{nr + 1}{suffix}"
                eintrag = shared[key]
                teile = None if u["typ"] == "frei" else \
                    _teile({**u, **(u.get("variante_b", {}) if v else {})}, eintrag["stimulus"])
                if mit_punkten:
                    p = alle_punkte[nr]
                    bewertung = _bewertung(u, p, teile, f"Aufgabe {nr + 1}")
                    eintrag["student"] += f" **({_pkt(p)})**"
                    teil = loesungen["sections"][v]["blocks"]
                    stelle = next(i for i, b in enumerate(teil) if b.get("key") == key)
                    teil[stelle] = {"type": "group", "blocks": [teil[stelle], bewertung]}
                material = {**u, **(u.get("variante_b", {}) if v else {})}.get("material", [])
                neu += [b for b in material if b["type"] in VORAN]
                eintrag["stimulus"] = [b for b in material if b["type"] not in VORAN] + eintrag["stimulus"]
                nr += 1
            neu.append(block)
        blatt["sections"][0]["blocks"] = neu

    spalten = ["Aufgabe", "Was sie zeigt", "Anforderung"]
    zeilen = [[str(i), u["bereich"].strip(), ANFORDERUNGEN[u["anforderung"]]]
              for i, u in enumerate(aufgaben, 1)]
    if mit_punkten:
        spalten += ["Punkte", "Anteil"]
        for zeile, p in zip(zeilen, alle_punkte):
            zeile += [_de(p), f"{round(float(100 * p / gesamt))} %"]
        zeilen.append(["Summe", "", "", _de(gesamt), ""])
    ueberblick = [{"type": "table", "headers": spalten, "rows": zeilen}]
    hinweise = ([FOLGEFEHLER] if mit_punkten else []) + [h.strip() for h in hinweise]
    if hinweise:
        ueberblick.append({"type": "list", "label": "Hinweise", "items": hinweise})
    ueberblick.append({"type": "paragraph", "text": KEINE_NOTE if mit_punkten else
                       "Dieser Lernstand dient nur der Information und wird nicht beurteilt."})
    # The competence, if any, was put before the first answer; it belongs to the overview.
    erste = loesungen["sections"][0]["blocks"]
    if erste and erste[0].get("key") == "kompetenz":
        weitere = {f"kompetenz_{i}": uebungen._kompetenz(k) for i, k in enumerate(kids[1:], 2)}
        shared.update(weitere)
        ueberblick[:0] = [erste.pop(0), *({"type": "from_shared", "key": k} for k in weitere)]
    loesungen.update(eyebrow=kopf, title=f"Lösungen und Punkte: {auftrag['titel'].strip()}"
                     if mit_punkten else loesungen["title"])
    loesungen["sections"].insert(0, {"heading": "Überblick", "blocks": ueberblick})
    _pruefe(quelle, bool(kids))
    return quelle


def hinweise_zum_auftrag(auftrag: dict) -> list[str]:
    """Not errors, but the teacher should hear about them."""
    art, fach = auftrag["art"], str(auftrag.get("fach") or "PRIM.M")
    prim, zweig = fach.startswith("PRIM"), fach.rsplit(".", 1)[-1]
    vierte = int(re.search(r"\d+", auftrag["grade"]).group()) == 4
    aus = []
    if art in ("test", "lernzielkontrolle") and zweig in ("D", "M", "E") and (vierte or not prim):
        aus.append("Tests sind in Fächern mit mehr als einer Schularbeit je Semester unzulässig, an der AHS in "
                   "allen Schularbeitsfächern (§ 8 Abs. 13 Leistungsbeurteilungsverordnung). Bitte prüfen.")
    if art == "schularbeit" and prim and not (vierte and zweig in ("D", "M")):
        aus.append("Der Lehrplan der Volksschule sieht Schularbeiten nur auf der 4. Schulstufe in Deutsch und "
                   "Mathematik vor (Ausnahme: zweisprachig geführte Klassen).")
    if art == "schularbeit" and not 45 <= auftrag["dauer"] <= 50:
        aus.append("Eine Schularbeit dauert eine Unterrichtsstunde, wenn der Lehrplan nichts anderes bestimmt "
                   "(§ 7 Abs. 1 Leistungsbeurteilungsverordnung). Dauer bitte prüfen.")
    lang = [str(i) for i, u in enumerate(auftrag["uebungen"], 1) if u.get("zeilen", 0) > 18]
    if lang:
        aus.append(f"Aufgabe {', '.join(lang)}: Mehr als 18 Zeilen passen mit einer längeren Angabe nicht auf "
                   "eine Seite; dann rutschen alle Zeilen auf die nächste. Seite ansehen.")
    if art == "schularbeit" and len(auftrag["uebungen"]) < 2:
        aus.append("Nur eine Aufgabe: Das braucht einen fachlichen Grund (§ 7 Abs. 4 "
                   "Leistungsbeurteilungsverordnung).")
    if art == "schularbeit" and not prim and zweig in ("D", "E") \
            and "wörterb" not in auftrag.get("hilfsmittel", "").lower():
        aus.append("Der Lehrplan verlangt, Wörterbücher zu ermöglichen (in der Fremdsprache nach Maßgabe der "
                   "Aufgabenstellung); „hilfsmittel“ nennt keines.")
    if auftrag.get("varianten") == 2:
        gleich = [str(i) for i, u in enumerate(auftrag["uebungen"], 1)
                  if u["typ"] in ("frei", "lueckentext", "purzelsatz", "lagewoerter", "bilder",
                                  "wortgitter", "buchstabensalat") and not u.get("variante_b")]
        if gleich:
            aus.append(f"Aufgabe {', '.join(gleich)}: Inhalt auf A und B gleich (kein „variante_b“).")
    if all(u["anforderung"] == "wissen" for u in auftrag["uebungen"]):
        aus.append("Alle Aufgaben prüfen nur Wissen und Können; keine verlangt Anwenden oder Begründen.")
    return aus


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("auftrag", help="Auftrag als JSON-Datei")
    ap.add_argument("-o", "--output", default="test.json")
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
    for h in hinweise_zum_auftrag(auftrag):
        print(f"Hinweis: {h}", file=sys.stderr)
    print(args.output)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
