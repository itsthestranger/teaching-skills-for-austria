#!/usr/bin/env python3
# Copyright 2026 Phillip Stranger
# SPDX-License-Identifier: Apache-2.0
"""School calendar for year planning: weeks, school days and holidays of a school year.

    python3 schulkalender.py NÖ 2026/27 ms [--semesterferien 2027-02-01] [--ab 2027-01-07]
                             [--frei 2026-12-07 "Schulautonom frei"] [--json]

Everything is calculated from the law as read in the RIS on the date in STAND: Schulzeitgesetz 1985
§ 2 for the AHS, the law of each federal state for Volksschule and Mittelschule. Known decrees that
move the semester break are listed in VERLEGT. What the law leaves to schools and authorities is not
guessed; it comes from the teacher (`semesterferien`, `frei`) or is named in `hinweise`.
Sources and rules in words: plugin/skills/at-jahresplanung/references/recht.md.

Exit codes: 0 written, 2 invalid input (reason on stderr).

Pure stdlib, offline, deterministic: today's date is never read.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from uebungen import AuftragFehler, _soll  # noqa: E402

STAND = "2026-12-24"
TAG = timedelta(days=1)
#: The legal texts were read as valid from 2026/27; earlier decrees were not collected.
ERSTES_JAHR, LETZTES_JAHR = 2026, 2040

_PATRON, _TAG = "Festtag des Landespatrons", "schulfreier Tag des Bundeslandes"
#: name, aliases, group with early start (1st instead of 2nd Monday), Monday in February on
#: which the semester break starts, days that are free in this state only
LAENDER: dict[str, dict] = {
    "B": {"name": "Burgenland", "alias": "bgld", "frueh": True, "montag": 2, "tage": [(11, 11, _TAG)]},
    "K": {"name": "Kärnten", "alias": "ktn kaernten", "frueh": False, "montag": 2,
          "tage": [(10, 10, _TAG), (3, 19, _TAG)]},
    "N": {"name": "Niederösterreich", "alias": "nö noe niederoesterreich", "frueh": True, "montag": 1,
          "tage": [(11, 15, "Landesfeiertag")]},
    "O": {"name": "Oberösterreich", "alias": "oö ooe oberoesterreich", "frueh": False, "montag": 3,
          "tage": [(5, 4, _TAG)]},
    "S": {"name": "Salzburg", "alias": "sbg", "frueh": False, "montag": 2, "tage": [(9, 24, _TAG)]},
    "St": {"name": "Steiermark", "alias": "stmk", "frueh": False, "montag": 3, "tage": [(3, 19, _PATRON)]},
    "T": {"name": "Tirol", "alias": "tir", "frueh": False, "montag": 2, "tage": [(3, 19, _PATRON)]},
    "V": {"name": "Vorarlberg", "alias": "vbg vlbg", "frueh": False, "montag": 2, "tage": [(3, 19, _TAG)]},
    "W": {"name": "Wien", "alias": "", "frueh": True, "montag": 1, "tage": [(11, 15, _TAG)]},
}
SCHULARTEN = {"vs": "Volksschule", "ms": "Mittelschule", "ahs": "AHS-Unterstufe"}
#: Decrees moving the semester break: (first year, state) -> (Monday in February, {school type: source}).
#: Checked on the date in STAND: none for 2027/28 yet. For the AHS the minister decides (Federal Law Gazette), before the
#: calendar year preceding the break (SchZG § 2 (2a)); for Volksschule and Mittelschule the Bildungsdirektion, in a gazette of
#: its own (BD-EG § 34) that is on its website, not in the RIS.
_SBG = "Verordnung der Bildungsdirektion Salzburg vom 17. 4. 2026"
_VBG = "Verordnungsblatt der Bildungsdirektion Vorarlberg 2025 Nr. 17"
VERLEGT = {(2026, "S"): (3, {"ahs": "BGBl. II Nr. 343/2025", "vs": _SBG, "ms": _SBG}),
           (2026, "T"): (3, {"ahs": "BGBl. II Nr. 322/2025"}),
           (2026, "V"): (3, {"ahs": "BGBl. II Nr. 297/2025", "vs": _VBG, "ms": _VBG})}
#: Without a decree of its own, but in the holiday calendar the Bildungsdirektion published.
IM_FERIENKALENDER = {(2026, "T"): "Verordnungsblatt der Bildungsdirektion Tirol 2026, Stück II"}
#: For Volksschule and Mittelschule the law of these states has no rule for moving the semester break.
OHNE_VERLEGUNG = {"B", "St"}


def _iso(text, was: str) -> date:
    _soll(isinstance(text, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", text),
          f"{was}: Datum bitte als Jahr-Monat-Tag angeben, z. B. 2027-02-01, nicht „{text}“.")
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise AuftragFehler(f"{was}: Das Datum {text} gibt es nicht.") from None


def _d(tag: date, jahr: bool = True) -> str:
    return f"{tag.day}. {tag.month}." + (f" {tag.year}" if jahr else "")


def _montag(jahr: int, monat: int, n: int) -> date:
    erster = date(jahr, monat, 1)
    return erster + timedelta(days=(7 - erster.weekday()) % 7 + 7 * (n - 1))


def _samstag_ab(tag: date) -> date:
    return tag + timedelta(days=(5 - tag.weekday()) % 7)


def ostersonntag(jahr: int) -> date:
    """Gregorian Easter Sunday (anonymous algorithm)."""
    a, b, c = jahr % 19, jahr // 100, jahr % 100
    h = (19 * a + b - b // 4 - (8 * b + 13) // 25 + 15) % 30
    m = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    q = h + m - 7 * ((a + 11 * h + 22 * m) // 451) + 114
    return date(jahr, q // 31, q % 31 + 1)


def _tage(von: date, bis: date):
    while von <= bis:
        yield von
        von += TAG


def land_code(land) -> str:
    text = str(land).strip().rstrip(".").lower()
    for code, l in LAENDER.items():
        if text in (code.lower(), l["name"].lower(), *l["alias"].split()):
            return code
    raise AuftragFehler(f"Unbekanntes Bundesland „{land}“. Möglich sind: "
                        + ", ".join(l["name"] for l in LAENDER.values()) + ".")


def _erstes_jahr(schuljahr) -> int:
    m = re.fullmatch(r"\s*(\d{4})\s*[/–-]\s*(\d{4}|\d{2})\s*", str(schuljahr))
    _soll(m and int(m[2]) % 100 == (int(m[1]) + 1) % 100 and int(m[2]) in (int(m[1]) + 1, (int(m[1]) + 1) % 100),
          f"Das Schuljahr „{schuljahr}“ bitte in der Form 2026/27 angeben.")
    jahr = int(m[1])
    _soll(ERSTES_JAHR <= jahr <= LETZTES_JAHR,
          f"Berechnet werden die Schuljahre {ERSTES_JAHR}/{(ERSTES_JAHR + 1) % 100} "
          f"bis {LETZTES_JAHR}/{(LETZTES_JAHR + 1) % 100}, nicht {schuljahr}.")
    return jahr


def _semesterferien(code: str, jahr: int, art: str, wunsch) -> tuple[date, str, str, list[str]]:
    """Monday of the semester break, its name, its basis and hints."""
    gesetz = _montag(jahr + 1, 2, LAENDER[code]["montag"])
    name = "Semesterferien"
    if wunsch is not None:
        montag = _iso(wunsch, "Semesterferien")
        _soll(montag.weekday() == 0, f"Die Semesterferien beginnen an einem Montag, der {_d(montag)} ist keiner.")
        abstand = abs((montag - gesetz).days)
        _soll(abstand <= 21, f"Semesterferien ab {_d(montag)} passen nicht zum Schuljahr {jahr}/{(jahr + 1) % 100}: "
                             f"Nach dem Gesetz beginnen sie am {_d(gesetz)}.")
        hinweise = [] if abstand <= 7 else [
            f"Die angegebenen Semesterferien (ab {_d(montag)}) liegen mehr als eine Woche vom gesetzlichen Termin "
            f"({_d(gesetz)}) entfernt. Bitte prüfen."]
        return montag, name, "lehrkraft", hinweise
    if (jahr, code) in VERLEGT:
        n, quellen = VERLEGT[jahr, code]
        montag = _montag(jahr + 1, 2, n)
        if art in quellen:
            return montag, name, "verordnung", []
        return montag, f"{name} (Termin nicht bestätigt)", "verordnung", [
            f"Semesterferien nicht bestätigt: Verwendet ist der {_d(montag)}, wie im Ferienkalender der Bildungsdirektion "
            f"({IM_FERIENKALENDER[jahr, code]}). Eine Verordnung ist nur für die AHS belegt ({quellen['ahs']}); ohne eigene "
            f"Verordnung für die {SCHULARTEN[art]} wäre es der {_d(gesetz)}. Bitte an der Schule nachfragen."]
    if (art != "ahs" and code in OHNE_VERLEGUNG) or (art == "ahs" and jahr == 2026):
        return gesetz, name, "gesetz", []
    return gesetz, name, "gesetz", [
        f"Die Semesterferien ab {_d(gesetz)} sind aus dem Gesetz berechnet. Eine Verordnung kann sie um eine Woche "
        "verlegen."]


def _autonome_tage(code: str, jahr: int, art: str, angegeben: bool) -> str:
    """How many days the school itself may declare free (SchZG § 2 (5), § 8 (5))."""
    n = {6: 2, 0: 3, 5: 3}.get(date(jahr, 10, 26).weekday(), 4)
    fundstelle = "§ 2 Abs. 5 Schulzeitgesetz"
    if art != "ahs":
        n, fundstelle = n - 1, "§ 8 Abs. 5 Schulzeitgesetz"
    mehr = {"N": ", in besonderen Fällen bis zu zwei weitere", "V": ", in besonderen Fällen einen weiteren"}
    davor = "nur enthalten, soweit angegeben" if angegeben else "nicht enthalten"
    return (f"Schulautonome freie Tage sind {davor}. Die Schule kann höchstens {n} {'Tag' if n == 1 else 'Tage'} "
            f"schulfrei erklären ({fundstelle}){mehr.get(code, '') if art != 'ahs' else ''}; einzelne Tage kann auch die "
            "Bildungsdirektion festlegen.")


def kalender(land, schuljahr, schulart, *, semesterferien=None, frei=(), ab=None, bis=None) -> dict:
    """Calendar of one school year. All dates in the result are ISO strings.

    `semesterferien`: Monday on which the break starts, if the teacher knows it. `frei`: list of
    {"von", "bis" (optional), "name"}. `ab`, `bis`: the plan starts or ends on this day; days outside, and
    hints that only concern them, are dropped.

    `beginn` is always the start of the school year, `ende` the last school day, `ab` the first
    school day in `wochen`. `nr` counts the weeks that have school days, from the start of the
    school year, also when `ab` is given. `ferien` ends with the summer holidays.
    """
    code, jahr, planende = land_code(land), _erstes_jahr(schuljahr), bis
    art = {"volksschule": "vs", "mittelschule": "ms", "ahs-unterstufe": "ahs"}.get(
        str(schulart).strip().lower(), str(schulart).strip().lower())
    _soll(art in SCHULARTEN, f"Unbekannte Schulart „{schulart}“. Möglich sind: vs, ms, ahs.")
    l, pflichtschule = LAENDER[code], art != "ahs"

    beginn = _montag(jahr, 9, 1 if l["frueh"] else 2)
    sommer = _samstag_ab(date(jahr + 1, 6, 28) if l["frueh"] else date(jahr + 1, 7, 5))
    sommer_ende = _montag(jahr + 1, 9, 1 if l["frueh"] else 2) - TAG
    sem, sem_name, sem_grund, sem_hinweise = _semesterferien(code, jahr, art, semesterferien)
    # (last day the hint is about, or None if it always applies; text)
    hinweise: list[tuple[date | None, str]] = [(sem, h) for h in sem_hinweise]
    ostern = ostersonntag(jahr + 1)

    # free days; the first name given to a day stays
    freie: dict[date, str] = {}

    def frei_am(name: str, *tage: date) -> None:
        for t in tage:
            freie.setdefault(t, name)

    frei_am("Nationalfeiertag", date(jahr, 10, 26))
    frei_am("Allerheiligen", date(jahr, 11, 1))
    frei_am("Allerseelentag", date(jahr, 11, 2))
    frei_am("Mariä Empfängnis", date(jahr, 12, 8))
    frei_am("Staatsfeiertag", date(jahr + 1, 5, 1))
    himmelfahrt, fronleichnam = ostern + 39 * TAG, ostern + 60 * TAG
    frei_am("Christi Himmelfahrt", himmelfahrt)
    frei_am("Fronleichnam", fronleichnam)

    weihnacht_von, weihnacht_bis = date(jahr, 12, 24), date(jahr + 1, 1, 6)
    montag_23 = date(jahr, 12, 23).weekday() == 0
    # Upper Austria's law for compulsory schools leaves 23 December to a decree
    if montag_23 and not (pflichtschule and code == "O"):
        weihnacht_von -= TAG
    freitag_7 = date(jahr + 1, 1, 7).weekday() == 4
    if freitag_7 and pflichtschule and code == "V":
        weihnacht_bis += TAG
    ferien = [
        ("Herbstferien mit Feiertagen", date(jahr, 10, 26), date(jahr, 11, 2), "gesetz"),
        ("Weihnachtsferien", weihnacht_von, weihnacht_bis, "gesetz"),
        (sem_name, sem, sem + 5 * TAG, sem_grund),
        ("Osterferien", ostern - 8 * TAG, ostern + TAG, "gesetz"),
        ("Pfingstferien", ostern + 48 * TAG, ostern + 50 * TAG, "gesetz"),
    ]
    for name, von, bis, _ in ferien:
        frei_am(name.split(" (")[0].replace(" mit Feiertagen", ""), *_tage(von, bis))
    landestage = [(date(jahr if m > 8 else jahr + 1, m, t), name) for m, t, name in l["tage"]]
    offen = [_d(t) for t, _ in landestage if t.weekday() < 5 and t not in freie]
    if art == "ahs" and offen:
        hinweise.append((max(t for t, _ in landestage), f"{' und '.join(offen)}: Hier wie an den Pflichtschulen in {l['name']} als frei gezählt. Das "
                        "Schulzeitgesetz nennt für die AHS den Festtag des Landespatrons, aber kein Datum. Bitte prüfen."))
    for t, name in landestage:
        frei_am(name, t)
    if pflichtschule and code == "St":
        bruecken = (himmelfahrt + TAG, fronleichnam + TAG)
        frei_am("Freitag nach Christi Himmelfahrt", bruecken[0])
        frei_am("Freitag nach Fronleichnam", bruecken[1])
        hinweise.append((bruecken[1], f"Die Freitage {_d(bruecken[0], False)} und {_d(bruecken[1])} sind nach dem Landesgesetz frei; "
                        "die Bildungsdirektion kann stattdessen zwei andere Tage festlegen."))
    if montag_23 and weihnacht_von.day == 24:
        hinweise.append((date(jahr, 12, 23), f"Montag, {_d(date(jahr, 12, 23))}: in Oberösterreich nur frei, wenn die Bildungsdirektion das "
                        "verordnet. Hier als Schultag gezählt."))
    if freitag_7 and weihnacht_bis.day == 6:
        hinweise.append((date(jahr + 1, 1, 7), f"Freitag, {_d(date(jahr + 1, 1, 7))}: Er kann für einzelne Schulen frei sein. Hier als Schultag "
                        "gezählt."))

    _soll(isinstance(frei, (list, tuple)), "„frei“ muss eine Liste sein.")
    ende_schuljahr = sommer - TAG
    for e in frei:
        _soll(isinstance(e, dict) and "von" in e, "Jeder Eintrag in „frei“ braucht „von“, „name“ und bei Bedarf „bis“.")
        fremd = sorted(set(map(str, e)) - {"von", "bis", "name"})
        _soll(not fremd, f"„frei“ kennt nur „von“, „bis“ und „name“, nicht: {', '.join(fremd)}.")
        name = str(e.get("name") or "Schulfrei").strip()
        von = _iso(e["von"], name)
        bis = _iso(e["bis"], name) if e.get("bis") else von
        _soll(von <= bis, f"{name}: Das Ende ({_d(bis)}) liegt vor dem Beginn ({_d(von)}).")
        _soll(beginn <= von and bis <= ende_schuljahr,
              f"{name}: {_d(von)}" + (f" bis {_d(bis)}" if bis != von else "") + " liegt nicht im Unterrichtsjahr "
              f"({_d(beginn)} bis {_d(ende_schuljahr)}).")
        if all(t in freie or t.weekday() > 4 for t in _tage(von, bis)):
            hinweise.append((None, f"{name} ({_d(von)}) fällt auf ohnehin schulfreie Tage und ändert nichts."))
        frei_am(name, *_tage(von, bis))
        ferien.append((name, von, bis, "lehrkraft"))

    start = beginn
    if ab is not None:
        start = _iso(ab, "Beginn der Planung")
        _soll(beginn <= start <= ende_schuljahr, f"Beginn der Planung: Der {_d(start)} liegt nicht im Unterrichtsjahr "
                                                 f"({_d(beginn)} bis {_d(ende_schuljahr)}).")
    schluss = ende_schuljahr
    if planende is not None:
        schluss = _iso(planende, "Ende der Planung")
        _soll(start <= schluss <= ende_schuljahr, f"Ende der Planung: Der {_d(schluss)} liegt nicht zwischen dem {_d(start)} "
                                                  f"und dem {_d(ende_schuljahr)}.")
    # a break that begins right after the last day belongs to the plan: its end depends on it
    grenze = next((v for _, v, _, _ in ferien if schluss < v <= schluss + 3 * TAG), schluss) if planende else sommer
    wochen, nr, montag = [], 0, beginn
    while montag < sommer:
        werktage = [montag + i * TAG for i in range(5)]
        if any(t not in freie for t in werktage):
            nr += 1
            schultage = [t.isoformat() for t in werktage if t not in freie and start <= t <= schluss]
            if schultage:
                wochen.append({"nr": nr, "montag": montag.isoformat(), "schultage": schultage,
                               "frei": [{"datum": t.isoformat(), "name": freie[t]} for t in werktage
                                        if t in freie and start <= t <= schluss],
                               "semester": 1 if montag < sem else 2})
        montag += 7 * TAG
    _soll(wochen, "In diesem Zeitraum gibt es keinen Schultag.")

    if jahr > 2027:
        hinweise.append((None, "Das Schulzeitgesetz kann sich bis zu diesem Schuljahr noch ändern."))
    hinweise.append((None, _autonome_tage(code, jahr, art, bool(frei))))
    hinweise.append((None, f"Aus dem Gesetz berechnet (Stand {_d(date.fromisoformat(STAND))}). Bitte alle Termine mit dem Kalender "
                    "der Schule vergleichen."))
    ferien.append(("Hauptferien", sommer, sommer_ende, "gesetz"))
    ferien.sort(key=lambda f: (f[1], f[2]))
    return {
        "land": code, "land_name": l["name"], "schuljahr": f"{jahr}/{(jahr + 1) % 100:02d}", "schulart": art,
        "beginn": beginn.isoformat(), "ab": wochen[0]["schultage"][0], "ende": wochen[-1]["schultage"][-1],
        "semester2": (sem + 7 * TAG).isoformat(), "wochen": wochen,
        "ferien": [{"name": n, "von": v.isoformat(), "bis": b.isoformat(), "grundlage": g}
                   for n, v, b, g in ferien if b >= start and (planende is None or v <= grenze)],
        "hinweise": [h for d, h in hinweise if d is None or start <= d <= (sem if grenze == sem else schluss)], "stand": STAND,
    }


_WT = "Mo Di Mi Do Fr Sa So".split()


def _lesbar(k: dict) -> str:
    def f(iso: str, jahr: bool = True) -> str:
        t = date.fromisoformat(iso)
        return f"{_WT[t.weekday()]} {_d(t, jahr)}"

    tage = sum(len(w["schultage"]) for w in k["wochen"])
    grund = {"gesetz": "", "verordnung": " (Verordnung)", "lehrkraft": " (Angabe der Lehrkraft)"}
    aus = [f"Schuljahr {k['schuljahr']}, {k['land_name']}, {SCHULARTEN[k['schulart']]}",
           f"{f(k['ab'])} bis {f(k['ende'])}, 2. Semester ab {f(k['semester2'])}",
           f"{len(k['wochen'])} Wochen mit {tage} Schultagen", "", "Ferien und freie Zeiten:"]
    aus += [f"  {f(x['von'])}" + (f" bis {f(x['bis'])}" if x["bis"] != x["von"] else "")
            + f": {x['name']}{grund[x['grundlage']]}" for x in k["ferien"]]
    aus += ["", "Wochen:"]
    for w in k["wochen"]:
        zeile = f"  {w['nr']:>2}. Woche ab {_d(date.fromisoformat(w['montag']))}: {len(w['schultage'])} Schultage"
        if w["frei"]:
            zeile += "; frei: " + ", ".join(f"{f(x['datum'], False)} {x['name']}" for x in w["frei"])
        aus.append(zeile)
    return "\n".join(aus + ["", "Hinweise:"] + [f"  - {h}" for h in k["hinweise"]])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("land")
    ap.add_argument("schuljahr", help="z. B. 2026/27")
    ap.add_argument("schulart", help="vs, ms oder ahs")
    ap.add_argument("--semesterferien", help="Montag, an dem sie beginnen, z. B. 2027-02-15")
    ap.add_argument("--frei", nargs=2, action="append", default=[], metavar=("TAG", "NAME"),
                    help="ein Tag oder VON..BIS, mehrfach möglich")
    ap.add_argument("--ab", help="Planung beginnt an diesem Tag")
    ap.add_argument("--bis", help="Planung endet an diesem Tag")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    frei = []
    for tag, name in a.frei:
        von, _, bis = tag.partition("..")
        frei.append({"von": von, "name": name, **({"bis": bis} if bis else {})})
    try:
        k = kalender(a.land, a.schuljahr, a.schulart, semesterferien=a.semesterferien, frei=frei, ab=a.ab, bis=a.bis)
    except AuftragFehler as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 2
    print(json.dumps(k, ensure_ascii=False, indent=1) if a.json else _lesbar(k))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
