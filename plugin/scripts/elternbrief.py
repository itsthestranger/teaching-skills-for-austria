#!/usr/bin/env python3
"""Letter generator: an order becomes a letter to parents, in German and in simple German.

    python3 elternbrief.py auftrag.json -o brief.json

The facts (dates, times, places, costs) are given once and printed identically in both versions.
Weekdays are calculated. A fact that is missing becomes a gap to fill in and is reported; it is
never guessed.

Exit codes: 0 written, 2 the order is invalid or contradicts itself (reason on stderr).

Pure stdlib, offline, deterministic.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from uebungen import AuftragFehler, _soll  # noqa: E402

LUECKE = "____________________"
LISTE = "\n".join(["_" * 32] * 3)  # room to write down what to bring
TAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
MONATE = ("Jänner", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
          "Oktober", "November", "Dezember")
#: facts in printing order: label in the letter, label in simple German
ANGABEN = {
    "datum": ("Datum", "Wann?"), "treffzeit": ("Treffzeit", "Wann treffen wir uns?"),
    "beginn": ("Beginn", "Beginn"), "ende": ("Ende", "Ende"),
    "treffpunkt": ("Treffpunkt", "Wo treffen wir uns?"), "ort": ("Ort", "Wo?"),
    "ziel": ("Ziel", "Wohin?"), "fach": ("Fach", "Fach"), "stoff": ("Stoff", "Was kommt vor?"),
    "kosten": ("Kosten", "Was kostet es?"), "bezahlung": ("Bezahlung", "Wie bezahlen Sie?"),
    "mitnehmen": ("Bitte mitgeben", "Was braucht Ihr Kind?")}
#: facts parents need for each occasion; a missing one is printed as a gap
MEHRTAEGIG = {"beginn": "Beginn am ersten Tag", "ende": "Ende am letzten Tag"}
ERWARTET = {
    "ausflug": ("datum", "beginn", "ende", "treffpunkt", "kosten", "mitnehmen"),
    "veranstaltung": ("datum", "beginn", "ort"),
    "schularbeit": ("datum", "fach", "stoff"),
    "information": ()}
FELDER = {"anlass", "betreff", "betreff_einfach", "schule", "klasse", "briefdatum", "anrede", "absender",
          "angaben", "weitere", "entfaellt", "text", "text_einfach", "schluss", "schluss_einfach",
          "abschnitt", "ki_hinweis"}
ANREDE = "Liebe Eltern und Erziehungsberechtigte,"
MAX_WOERTER = 12  # per sentence in simple German
_MONAT = "|".join(MONATE + ("Januar",))
_DATUM = re.compile(rf"(?:({'|'.join(TAGE)}),? (?:den |dem )?)?(?<!\d)(\d{{1,2}})\. ?(?:({_MONAT})|(\d{{1,2}})\.)"
                    r"(?: ?(\d{4}))?")


def _datum(wert, wo: str) -> date:
    """2027-05-14, or "Freitag, 2027-05-14" when the teacher named the weekday: then it must be right."""
    m = re.fullmatch(rf"(?:({'|'.join(TAGE)}),? )?(\d{{4}}-\d\d-\d\d)", wert) if isinstance(wert, str) else None
    try:
        d = date.fromisoformat(m[2]) if m else None
    except ValueError:
        d = None
    _soll(d, f"„{wo}“ muss ein gültiges Datum der Form 2027-05-14 oder „Freitag, 2027-05-14“ sein.")
    _soll(not m[1] or m[1] == TAGE[d.weekday()],
          f"„{wo}“: Der {d.day}. {MONATE[d.month - 1]} {d.year} ist ein {TAGE[d.weekday()]}, kein {m[1]}.")
    return d


def _tag(d: date) -> str:
    return f"{TAGE[d.weekday()]}, {d.day}. {MONATE[d.month - 1]} {d.year}"


def _uhrzeit(wert, wo: str) -> tuple[int, int]:
    m = re.fullmatch(r"(\d{1,2}):(\d\d)", wert) if isinstance(wert, str) else None
    _soll(m and int(m[1]) < 24 and int(m[2]) < 60, f"„{wo}“ muss eine Uhrzeit der Form 08:00 sein.")
    return int(m[1]), int(m[2])


def _euro(wert) -> str:
    _soll(type(wert) in (int, float) and 0 <= wert < 10000 and round(wert, 2) == wert,
          "„kosten“ ist ein Betrag in Euro als Zahl (6 oder 6.5) oder ein Text.")
    return "keine" if wert == 0 else f"{wert:.2f}".replace(".", ",").replace(",00", "") + " Euro"


def _text(wert, wo: str) -> tuple[str, str]:
    """A text for both versions, or {"text": …, "einfach": …}."""
    if isinstance(wert, str):
        wert = {"text": wert, "einfach": wert}
    _soll(isinstance(wert, dict) and set(wert) == {"text", "einfach"}
          and all(isinstance(v, str) and v.strip() for v in wert.values()),
          f"„{wo}“ ist ein Text oder {{\"text\": …, \"einfach\": …}}. Unbekanntes als null angeben.")
    return wert["text"].strip(), wert["einfach"].strip()


def _absaetze(auftrag: dict, feld: str) -> list[str]:
    wert = auftrag.get(feld, [])
    wert = [wert] if isinstance(wert, str) else wert
    _soll(isinstance(wert, list) and all(isinstance(t, str) and t.strip() for t in wert),
          f"„{feld}“ ist eine Liste von Absätzen.")
    return [t.strip() for t in wert]


def _fakten(auftrag: dict) -> tuple[list[tuple[str, str, str, str]], list[str]]:
    """Rows (label, value, simple label, simple value) and the names of what is missing."""
    angaben, weitere = auftrag.get("angaben", {}), auftrag.get("weitere", {})
    _soll(isinstance(angaben, dict) and isinstance(weitere, dict), "„angaben“ und „weitere“ sind Objekte.")
    fremd = set(angaben) - set(ANGABEN) - {"datum_bis"}
    _soll(not fremd, f"Unbekannte Angabe: {', '.join(sorted(fremd))}. Eigenes gehört in „weitere“.")
    entfaellt = auftrag.get("entfaellt", [])
    _soll(isinstance(entfaellt, list) and all(e in ANGABEN for e in entfaellt),
          f"„entfaellt“ ist eine Liste aus: {', '.join(ANGABEN)}.")
    _soll(not set(entfaellt) & set(angaben), "Eine Angabe steht zugleich in „angaben“ und „entfaellt“.")

    tag = _datum(angaben["datum"], "datum") if angaben.get("datum") else None
    bis = _datum(angaben["datum_bis"], "datum_bis") if angaben.get("datum_bis") else None
    _soll(not bis or (tag and bis > tag), "„datum_bis“ muss nach „datum“ liegen.")
    zeiten = {f: _uhrzeit(angaben[f], f) for f in ("treffzeit", "beginn", "ende") if angaben.get(f)}
    for frueher, spaeter in (("treffzeit", "beginn"), ("treffzeit", "ende"), ("beginn", "ende")):
        if {frueher, spaeter} <= zeiten.keys() and not (bis and spaeter == "ende"):
            _soll(zeiten[frueher] < zeiten[spaeter] or (spaeter == "beginn" and zeiten[frueher] == zeiten[spaeter]),
                  f"„{spaeter}“ muss nach „{frueher}“ liegen.")

    zeilen, fehlt = [], []
    for feld, (label, einfach) in ANGABEN.items():
        if feld in entfaellt or (feld not in angaben and (
                feld not in ERWARTET[auftrag["anlass"]] or (feld == "beginn" and "treffzeit" in angaben))):
            continue
        if bis and feld in MEHRTAEGIG:
            label = einfach = MEHRTAEGIG[feld]
        wert = angaben.get(feld)
        if wert is None:
            fehlt.append(label)
            paar = (LISTE if feld == "mitnehmen" else LUECKE,) * 2
        elif feld == "datum":
            paar = (_tag(tag) + (f" bis {_tag(bis)}" if bis else ""),) * 2
        elif feld in ("treffzeit", "beginn", "ende"):
            h, m = _uhrzeit(wert, feld)
            paar = (f"{h}:{m:02d} Uhr",) * 2
        elif feld == "kosten" and not isinstance(wert, (str, dict)):
            paar = (_euro(wert),) * 2
        else:
            paar = _text(wert, feld)
        zeilen.append((label, paar[0], einfach, paar[1]))
    for label, wert in weitere.items():
        _soll(label.strip(), "In „weitere“ fehlt eine Bezeichnung.")
        if wert is None:
            fehlt.append(label)
        a, b = (LUECKE, LUECKE) if wert is None else _text(wert, label)
        zeilen.append((label, a, label, b))
    return zeilen, fehlt


def _abschnitt(auftrag: dict, einfach: bool) -> list[dict]:
    """The slip to cut off, kept together on one page."""
    a = auftrag.get("abschnitt")
    if a is None:
        return []
    _soll(isinstance(a, dict) and set(a) <= {"bis", "text", "auswahl", "felder"} and a.get("text"),
          "„abschnitt“ braucht „text“, dazu möglich: „bis“, „auswahl“, „felder“.")
    v = int(einfach)
    listen = {}
    for feld in ("auswahl", "felder"):
        _soll(isinstance(a.get(feld, []), list), f"„{feld}“ ist eine Liste.")
        listen[feld] = [_text(x, feld)[v] for x in a.get(feld, [])]
    frist = _tag(_datum(a["bis"], "bis")) if a.get("bis") else LUECKE
    bitte = "Bitte geben Sie diesen Zettel zurück bis" if einfach else "Bitte abtrennen und zurückgeben bis"
    zeile = lambda t: {"type": "paragraph", "text": t}  # noqa: E731
    return [{"type": "group", "blocks": [
        zeile("✂ " + "– " * (40 if einfach else 44)),
        zeile(f"{bitte}: **{frist}**"),
        zeile(f"**{_betreff(auftrag, einfach)}**"),
        zeile(f"Name des Kindes: ______________________________    Klasse: {auftrag['klasse']}"),
        zeile(_text(a["text"], "abschnitt.text")[v]),
        *(zeile(f"☐  {t}") for t in listen["auswahl"]),
        *(zeile(f"{t}: ______________________________") for t in listen["felder"]),
        zeile("\nDatum: ________________    Unterschrift: ______________________________")]}]


def _betreff(auftrag: dict, einfach: bool) -> str:
    return (einfach and auftrag.get("betreff_einfach") or auftrag["betreff"]).strip()


def build(auftrag: dict) -> dict:
    _soll(isinstance(auftrag, dict), "Der Auftrag ist ein JSON-Objekt.")
    fremd = set(auftrag) - FELDER
    _soll(not fremd, f"Unbekanntes Feld: {', '.join(sorted(fremd))}.")
    _soll(auftrag.get("anlass") in ERWARTET, f"„anlass“ ist eines von: {', '.join(ERWARTET)}.")
    for feld in ("betreff", "klasse"):
        _soll(isinstance(auftrag.get(feld), str) and auftrag[feld].strip(), f"„{feld}“ fehlt.")
    for feld in ("schule", "absender", "anrede", "betreff_einfach"):
        _soll(isinstance(auftrag.get(feld) or "", str), f"„{feld}“ ist ein Text.")
    _soll(isinstance(auftrag.get("ki_hinweis", True), bool), "„ki_hinweis“ ist true oder false.")
    _soll(_absaetze(auftrag, "text"), "„text“ fehlt: die Absätze des Briefes.")
    _soll(bool(auftrag.get("schluss_einfach")) <= bool(auftrag.get("text_einfach")),
          "„schluss_einfach“ ohne „text_einfach“.")

    zeilen, _ = _fakten(auftrag)
    _abschnitt(auftrag, False)  # refuses a malformed slip before its text is searched
    angaben = auftrag.get("angaben", {})
    brief = _datum(auftrag["briefdatum"], "briefdatum") if auftrag.get("briefdatum") else None
    tag = _datum(angaben["datum"], "datum") if angaben.get("datum") else None
    frist = (auftrag.get("abschnitt") or {}).get("bis") if isinstance(auftrag.get("abschnitt"), dict) else None
    frist = _datum(frist, "bis") if frist else None
    _soll(not (brief and tag) or brief <= tag, "Der Termin liegt vor dem Datum des Briefes.")
    _soll(not (brief and frist) or brief < frist, "Die Rückgabefrist liegt nicht nach dem Datum des Briefes.")
    _soll(not (frist and tag) or frist <= tag, "Die Rückgabefrist liegt nach dem Termin.")
    tabelle = [w for z in zeilen for w in (z[1], z[3])]
    for d, stelle in _daten_im_text(auftrag, tag or brief, tabelle):
        genannt = next(t for t in TAGE if stelle.startswith(t)) if stelle.startswith(TAGE) else None
        _soll(not genannt or not d or TAGE[d.weekday()] == genannt,
              f"„{stelle}“ stimmt nicht: Das ist ein {TAGE[d.weekday()] if d else ''}.")

    klasse = auftrag["klasse"].strip()
    klasse = klasse if "klasse" in klasse.lower() else f"Klasse {klasse}"
    dokumente = []
    for einfach in (False, True) if _absaetze(auftrag, "text_einfach") else (False,):
        endung = "_einfach" if einfach else ""
        absatz = lambda t: {"type": "paragraph", "text": t}  # noqa: E731
        bloecke = [absatz((auftrag.get("anrede") or ANREDE).strip()),
                   *map(absatz, _absaetze(auftrag, "text" + endung))]
        if zeilen:
            # the longest label, „Was braucht Ihr Kind?“ in 12 pt bold, needs 27 % to fit on one line
            bloecke.append({"type": "table", "headers": [], "breiten": [3, 7],
                            "rows": [[f"**{z[2 * einfach]}**", z[2 * einfach + 1]] for z in zeilen]})
        bloecke += [*map(absatz, _absaetze(auftrag, "schluss" + endung)),
                    absatz("Mit freundlichen Grüßen\n\n\n" + (auftrag.get("absender") or LUECKE).strip()),
                    *_abschnitt(auftrag, einfach)]
        dokumente.append({
            "id": "elternbrief" + endung, "audience": "student",
            "eyebrow": (auftrag.get("schule") or f"Schule: {LUECKE}").strip(),
            "title": _betreff(auftrag, einfach),
            "meta": f"{klasse} · {_tag(brief) if brief else f'Datum: {LUECKE}'}",
            "footer_note": "Mit KI erstellt." if auftrag.get("ki_hinweis", True) else " ",
            "theme": {"body_size": 12 if einfach else 11, "title_size": 18},
            "sections": [{"heading": "", "blocks": bloecke}]})
    return {"shared": {}, "documents": dokumente}


def _alle_texte(auftrag: dict, endung: str = "") -> list[str]:
    """Everything written freely, where a wrong date could hide."""
    v = int(bool(endung))
    abschnitt = auftrag.get("abschnitt")
    slip = [_text(abschnitt["text"], "abschnitt.text")[v]] if abschnitt else []
    return [_betreff(auftrag, bool(v)), *_absaetze(auftrag, "text" + endung),
            *_absaetze(auftrag, "schluss" + endung), *slip]


def _daten_im_text(auftrag: dict, bezug: date | None, tabelle: list[str] | None = None) -> list[tuple[date | None, str]]:
    """Every date written in the free text (or in `tabelle` too); without a year it is the one nearest to the event."""
    aus = []
    for t in _alle_texte(auftrag) + _alle_texte(auftrag, "_einfach") + (tabelle or []):
        for m in _DATUM.finditer(t):
            _, tag, name, zahl, jahr = m.groups()
            monat = int(zahl) if zahl else 1 if name == "Januar" else MONATE.index(name) + 1
            if not jahr and not bezug:
                aus.append((None, m[0]))
                continue
            moeglich = []
            for j in [int(jahr)] if jahr else range(bezug.year - 1, bezug.year + 2):
                try:
                    moeglich.append(date(j, monat, int(tag)))
                except ValueError:  # 31. April, or 29. Februar in most years
                    pass
            _soll(moeglich, f"„{m[0]}“ ist kein gültiges Datum.")
            aus.append((min(moeglich, key=lambda d: abs(d - (bezug or d))), m[0]))
    return aus


def hinweise_zum_auftrag(auftrag: dict) -> list[str]:
    """Not errors, but the teacher should hear about them."""
    zeilen, fehlt = _fakten(auftrag)
    aus = []
    fehlt += [name for feld, name in (("briefdatum", "Datum des Briefes"), ("schule", "Schule"),
                                      ("absender", "Name der Lehrkraft")) if not auftrag.get(feld)]
    abschnitt = auftrag.get("abschnitt")
    if abschnitt and not abschnitt.get("bis"):
        fehlt.append("Rückgabefrist")
    if fehlt:
        aus.append(f"Als Lücke gedruckt, bitte ergänzen: {', '.join(fehlt)}.")

    angaben = auftrag.get("angaben", {})
    termine = {n: _datum(w, n) for n, w in (("Termin", angaben.get("datum")), ("Ende", angaben.get("datum_bis")),
               ("Rückgabefrist", (abschnitt or {}).get("bis")), ("Briefdatum", auftrag.get("briefdatum"))) if w}
    for name in ("Termin", "Rückgabefrist"):
        if name in termine and termine[name].weekday() > 4:
            aus.append(f"{name}: {_tag(termine[name])} ist ein Wochenende. Absicht?")
    if auftrag["anlass"] == "schularbeit" and {"Termin", "Briefdatum"} <= termine.keys() \
            and (termine["Termin"] - termine["Briefdatum"]).days < 7:
        aus.append("Weniger als eine Woche bis zur Schularbeit: Der Stoff ist mindestens eine Woche vorher "
                   "bekannt zu geben (§ 7 Abs. 5 Leistungsbeurteilungsverordnung, Ausnahmen in Deutsch und "
                   "Fremdsprachen).")
    bezug = termine.get("Termin") or termine.get("Briefdatum")
    im_text = _daten_im_text(auftrag, bezug)
    alle = _daten_im_text(auftrag, bezug, [w for z in zeilen for w in (z[1], z[3])])
    bekannte_tage = {*termine.values(), *(d for d, _ in alle[len(im_text):])}
    for d, stelle in im_text:
        if d not in bekannte_tage:
            aus.append(f"„{stelle}“ steht im Text, aber nicht bei den Angaben. Bitte prüfen.")

    bekannt = " ".join(z[1] for z in zeilen)
    zahlen = lambda ts: set(re.findall(r"\d+(?:[:,.]\d+)?(?![\da-z])", " ".join(ts)))  # noqa: E731
    for m in dict.fromkeys(re.findall(r"\d+(?:[:.]\d\d)? Uhr|\d+(?:,\d\d)? ?(?:Euro|€)",
                                      " ".join(_alle_texte(auftrag) + _alle_texte(auftrag, "_einfach")))):
        kern = m.replace("€", "Euro").replace(".", ":").replace(",00", "")
        kern = re.sub(r"^0(?=\d)|(?<=\d)(?=Euro)", lambda g: " " if not g[0] else "", kern)
        kern = re.sub(r"^(\d+) Uhr", r"\1:00 Uhr", kern)
        if not re.search(rf"(?<![\d:,]){re.escape(kern)}", bekannt):
            aus.append(f"„{m}“ steht im Text, aber nicht bei den Angaben. Bitte prüfen.")
    if auftrag.get("text_einfach"):
        nur = zahlen(_alle_texte(auftrag)) ^ zahlen(_alle_texte(auftrag, "_einfach"))
        nur -= zahlen([bekannt])  # the table shows it in both versions
        if nur:
            aus.append(f"Zahl nur in einer der beiden Fassungen: {', '.join(sorted(nur))}.")
        for t in _alle_texte(auftrag, "_einfach"):
            for satz in re.split(rf"(?<=[.!?:])\s+(?=[A-ZÄÖÜ„\d])(?!(?:{_MONAT}))", t):
                if len(satz.split()) > MAX_WOERTER:
                    aus.append(f"Einfache Fassung, Satz mit mehr als {MAX_WOERTER} Wörtern: „{satz}“")
    else:
        aus.append("Keine Fassung in einfacher Sprache („text_einfach“ fehlt).")
    if re.search(r"einwillig|einverständnis|einverstanden|dsgvo|datenschutz|zustimm|stimmen sie\b[^.?!]*\bzu\b", json.dumps(
            auftrag, ensure_ascii=False), re.I):
        aus.append("Der Brief holt eine Zustimmung ein. Für Fotos, Daten und Gesundheit das Formular der "
                   "Schule verwenden; dieser Abschnitt ersetzt es nicht.")
    return aus


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("auftrag", help="Auftrag als JSON-Datei")
    ap.add_argument("-o", "--output", default="brief.json")
    args = ap.parse_args(argv)
    try:
        auftrag = json.loads(Path(args.auftrag).read_text(encoding="utf-8"))
        quelle = build(auftrag)
        hinweise = hinweise_zum_auftrag(auftrag)
        Path(args.output).write_text(json.dumps(quelle, ensure_ascii=False, indent=1), encoding="utf-8")
    except AuftragFehler as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Fehler: Auftrag konnte nicht verarbeitet werden: {exc}", file=sys.stderr)
        return 2
    for h in hinweise:
        print(f"Hinweis: {h}", file=sys.stderr)
    print(args.output)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
