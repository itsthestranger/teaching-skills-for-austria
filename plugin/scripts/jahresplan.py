#!/usr/bin/env python3
"""Year plan: an order with topics becomes a year plan with dates, official wording and gaps.

    python3 jahresplan.py --geruest auftrag.json          # what there is to plan, before choosing topics
    python3 jahresplan.py auftrag.json -o jahresplan.json

Claude proposes topics, their order and their length. This program does what must not be guessed:
it lays the topics onto the lessons that remain after holidays, inserts the official wording by ID and
reports what is missing. "Eingeplant" means scheduled, never taught or learned.

Without a timetable the weekly lessons are prorated by school days and rounded down over the whole year,
so the plan never claims more lessons than there are.

Exit codes: 0 written, 2 the order is invalid or cannot be met (reason on stderr).

Pure stdlib, offline, deterministic.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import schulkalender  # noqa: E402
from uebungen import AuftragFehler, K, _soll, _wahl, _zahl  # noqa: E402
from lesson_common import kompetenz_citation  # noqa: E402

SCHULARTEN = {"vs": "Volksschule", "ms": "Mittelschule", "ahs": "AHS-Unterstufe"}
FAECHER = {"D": "Deutsch", "M": "Mathematik", "SU": "Sachunterricht", "E": "Englisch"}
AHS_FORMEN = {"gymnasium": "Gymnasium", "realgymnasium": "Realgymnasium",
              "wirtschaftskundlich": "Wirtschaftskundliches Realgymnasium"}
ARTEN = {"thema": "", "wiederholung": "Wiederholung", "reserve": "Reserve"}
TAGE = ("Mo", "Di", "Mi", "Do", "Fr")
FELDER = ("schulart", "klasse", "fach", "land", "schuljahr", "wochenstunden", "ahs_form", "stundenplan", "ab",
          "semesterferien", "frei", "bereits_behandelt", "themen", "schule", "klasse_name", "lehrkraft")
THEMA_FELDER = ("titel", "stunden", "art", "kompetenzen", "anwendungsbereiche", "inhalte", "schularbeit",
                "beginn", "notiz")

#: Weekly lessons per grade in the tables of the curricula that apply without school-autonomous rules
#: (6th part of each; NOR40271469, NOR40271471, NOR40264238; read in the RIS on 2026-12-24).
STUNDENTAFEL = {
    ("vs", "D"): (7, 7, 7, 7), ("vs", "M"): (4, 4, 4, 4), ("vs", "SU"): (3, 3, 3, 3),
    ("ms", "D"): (4, 4, 4, 4), ("ms", "M"): (4, 4, 4, 3), ("ms", "E"): (4, 4, 3, 3),
    ("gymnasium", "D"): (4, 4, 4, 4), ("gymnasium", "M"): (4, 4, 3, 3), ("gymnasium", "E"): (4, 4, 4, 3),
    ("realgymnasium", "D"): (4, 4, 4, 4), ("realgymnasium", "M"): (4, 4, 4, 3),
    ("realgymnasium", "E"): (4, 4, 3, 3),
    ("wirtschaftskundlich", "D"): (4, 4, 4, 4), ("wirtschaftskundlich", "M"): (4, 4, 3, 3),
    ("wirtschaftskundlich", "E"): (4, 4, 3, 3)}

#: Tests per year, see at-leistungsfeststellung/references/recht.md
SCHULARBEITEN = {"D": (4, 6), "M": (4, 6), "E": (3, 4)}

GRUNDLAGEN = {"gesetz": "Gesetz", "verordnung": "Verordnung", "lehrkraft": "Angabe der Lehrkraft"}

# Rules of thumb of this project, not taken from any regulation.
LANG_WOCHEN = 5          # a topic longer than this should be split
RESERVE_ANTEIL = 0.05    # revision, reserve and unplanned lessons together
ABSTAND_TAGE = 21        # between two tests
ANLAUF_TAGE = 14         # no test this soon after the start of the year
FERIEN_AB_TAGEN = 6      # a break this long gets its own row

#: How binding the application items are, per subject: (sentence for the plan, does a missing one count as a gap?)
BINDUNG = {
    "SEK1.M": ("Die Anwendungsbereiche (A) sind laut Lehrplan verbindlich, ausgenommen Inhalte mit „allenfalls“.", True),
    "SEK1.D": ("Die Anwendungsbereiche (A) sind laut Lehrplan verbindlich zu behandeln.", True),
    "PRIM.D": ("Die Anwendungsbereiche (A) werden laut Lehrplan „schulstufenspezifisch und schülerinnen- und "
               "schülerorientiert ausgewählt“. Nicht eingeplante sind deshalb keine Lücke.", False),
    "PRIM.SU": ("Ob alle Anwendungsbereiche (A) vorkommen müssen, sagt der Lehrplan nicht. Nicht eingeplante sind "
                "deshalb nur zur Information aufgelistet.", False),
    "PRIM.M": ("Anwendungsbereiche nennt der Lehrplan für dieses Fach nicht.", False),
    "SEK1.E": ("Die Anwendungsbereiche stehen im Lehrplan als Fließtext und sind hier nicht aufgelistet.", False)}

AHS_WORTLAUT = ("Der amtliche Wortlaut stammt aus dem Lehrplan der Mittelschulen. Dieselben Kompetenzen stehen im "
                "Lehrplan der AHS, der bis 31. 8. 2027 gilt (NOR40264238; verglichen am 24. 12. 2026).")
AHS_NEU = ("**Neuer AHS-Lehrplan:** Ab 1. 9. 2027 gilt an der AHS ein neuer Lehrplan (BGBl. II Nr. 323/2026, "
           "NOR40281732). Er ist hier noch nicht erfasst; der Wortlaut in dieser Planung stammt aus dem Lehrplan der "
           "Mittelschulen. In Deutsch und Englisch sind einzelne Kompetenzen neu formuliert, Neues kann fehlen. "
           "Bitte vor dem Verwenden vergleichen.")
REIHENFOLGE = ("Themen, Reihenfolge und Stunden sind Vorschläge, kein amtlicher Text. Der Lehrplan legt innerhalb der "
               "Schulstufe keine Reihenfolge fest. „Eingeplant“ heißt nur, dass etwas in dieser Planung vorkommt.")


# --- dates and lessons ---------------------------------------------------------------------------------------

def _datum(wert, name: str) -> date:
    _soll(isinstance(wert, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", wert),
          f"„{name}“ muss ein Datum wie 2027-11-15 sein.")
    try:
        return date.fromisoformat(wert)
    except ValueError as exc:
        raise AuftragFehler(f"„{name}“: Das Datum {wert} gibt es nicht.") from exc


def _tag(d: date, jahr: bool = False) -> str:
    return f"{d.day}.\u00a0{d.month}." + (f"\u00a0{d.year}" if jahr else "")


def _spanne(von: date, bis: date) -> str:
    return _tag(von) if von == bis else f"{_tag(von)}\u00a0– {_tag(bis)}"


def _std(n: int) -> str:
    return f"{n} {'Stunde' if n == 1 else 'Stunden'}"


class Stunde:
    """One lesson. Without a timetable the week is certain and the day is only an estimate."""

    __slots__ = ("woche", "tag")

    def __init__(self, woche: dict, tag: date):
        self.woche, self.tag = woche, tag


def _wochenplan(auftrag: dict) -> tuple[int, dict | None, str]:
    """Lessons per week, timetable by weekday number, and a note if the number is assumed."""
    art, fach, klasse = auftrag["schulart"], auftrag["fach"], auftrag["klasse"]
    form = auftrag.get("ahs_form")
    _soll(form is None or (art == "ahs" and form in AHS_FORMEN),
          f"„ahs_form“ gibt es nur für die AHS: {', '.join(AHS_FORMEN)}.")
    schluessel = [form] if form else list(AHS_FORMEN) if art == "ahs" else [art]
    tafel = {STUNDENTAFEL[s, fach][klasse - 1] for s in schluessel}
    plan = auftrag.get("stundenplan")
    if plan is not None:
        _soll(isinstance(plan, dict) and plan and set(plan) <= set(TAGE)
              and all(type(n) is int and 1 <= n <= 4 for n in plan.values()),
              "„stundenplan“ braucht Tage mit Stundenzahl, z. B. {\"Mo\": 1, \"Do\": 2}.")
        summe = sum(plan.values())
        _soll(auftrag.get("wochenstunden", summe) == summe,
              f"Der Stundenplan hat {_std(summe)}, „wochenstunden“ sagt {auftrag.get('wochenstunden')}.")
        return summe, {TAGE.index(t): n for t, n in plan.items()}, ""
    if auftrag.get("wochenstunden") is not None:
        return _zahl(auftrag, "wochenstunden", None, 1, 12), None, ""
    _soll(len(tafel) == 1,
          f"{FAECHER[fach]} hat in der {klasse}. Klasse je nach AHS-Form verschieden viele Wochenstunden "
          f"({' oder '.join(map(str, sorted(tafel)))}). Bitte „wochenstunden“ oder „ahs_form“ angeben.")
    n = tafel.pop()
    return n, None, (f"**Wochenstunden:** {n} ist die Zahl aus der Stundentafel des Lehrplans. Die Schule kann davon "
                     "abweichen; bitte bestätigen oder ändern.")


def _stunden(kalender: dict, wochenstunden: int, plan: dict | None) -> list[Stunde]:
    aus: list[Stunde] = []
    tage_bisher = 0
    for woche in kalender["wochen"]:
        tage = [date.fromisoformat(t) for t in woche["schultage"]]
        if plan is not None:
            aus += [Stunde(woche, t) for t in tage for _ in range(plan.get(t.weekday(), 0))]
            continue
        vorher, tage_bisher = tage_bisher * wochenstunden // 5, tage_bisher + len(tage)
        n = tage_bisher * wochenstunden // 5 - vorher
        aus += [Stunde(woche, tage[i * len(tage) // n]) for i in range(n)]
    return aus


# --- curriculum ----------------------------------------------------------------------------------------------

class Lehrstoff:
    """Competences (K1, K2, …) and application items (A1, A2, …) of one subject and grade."""

    def __init__(self, shard: str, stufe: str):
        self.shard = shard
        kompetenzen = sorted(K.finde_kompetenz(shard, stufe=stufe), key=lambda k: (
            k["bereich_nummer"] is None, k["bereich_nummer"] or 0))
        self.quelle = kompetenzen[0]["provenienz"]
        self.eintraege: dict[str, dict] = {}   # id -> entry
        self.gruppen: list[tuple[str, list[str]]] = []
        self.nach_kuerzel: dict[str, str] = {}
        self.satz, self.luecke_zaehlt = BINDUNG[shard]
        bindung = self._bindung(shard)
        gesehen: set[str] = set()

        def anwendung(items: list, liste: list, kompetenz: str | None) -> None:
            for i in items:
                if i["id"] not in gesehen:
                    gesehen.add(i["id"])
                    self._neu("A", i["id"], i["text"], i["text"], i, liste, kompetenz, self._verbindlich(i))

        bereiche: dict[str, tuple[str, list]] = {}
        for k in kompetenzen:
            bereiche.setdefault(k["bereich_slug"], (k["bereich_name"], []))[1].append(k)
        if bindung == "bereich":   # an area can have items without a competence of its own
            for slug, name in self._bereiche(shard):
                bereiche.setdefault(slug, (name, []))
        for slug, (name, liste) in bereiche.items():
            ids: list[str] = []
            for k in liste:
                pflicht = "ja" if k["bereich_nummer"] or slug != "GZINTEGRATIV" else "gz"
                self._neu("K", k["id"], K.voller_wortlaut(k), k["text"], k, ids, None, pflicht)
                if bindung == "kompetenz":
                    anwendung(K.finde_anwendungsbereiche(k["id"]), ids, k["id"])
            if bindung == "bereich":
                anwendung(K.finde_anwendungsbereiche(fach=shard, stufe=stufe, bereich=slug), ids, None)
            self.gruppen.append((name, ids))
        if bindung == "stufe":
            ids = []
            anwendung(K.finde_anwendungsbereiche(fach=shard, stufe=stufe), ids, None)
            self.gruppen.append(("Anwendungsbereiche der Schulstufe", ids))

    def _neu(self, art, ident, volltext, text, satz, liste, kompetenz, pflicht) -> None:
        nr = f"{art}{sum(e['art'] == art for e in self.eintraege.values()) + 1}"
        self.eintraege[ident] = {"id": ident, "nr": nr, "art": art, "volltext": volltext, "text": text,
                                 "abbildungen": satz.get("abbildungen") or [], "kompetenz": kompetenz,
                                 "pflicht": pflicht}
        self.nach_kuerzel[nr] = ident
        liste.append(ident)

    @staticmethod
    def _bindung(shard: str) -> str:
        return K._index_laden(K._shard_verzeichnis(shard))["meta"]["anwendungsbereiche_bindung"]

    @staticmethod
    def _bereiche(shard: str) -> list[tuple[str, str]]:
        index = K._index_laden(K._shard_verzeichnis(shard))
        return [(t["slug"], t["name"]) for t in K._kompetenzbereich_dateien(index)]

    def _verbindlich(self, item: dict) -> str:
        """„ja“, „teils“ or „nein“. Only what „allenfalls“ refers to is optional, so an item with the
        word in the middle still has a binding part, although the dataset marks the whole item."""
        if not self.luecke_zaehlt:
            return "offen"
        if item.get("verbindlich"):
            return "ja"
        return "nein" if item["text"].lower().startswith("allenfalls") else "teils"

    def finde(self, wert, art: str, wo: str) -> str:
        name = {"K": "Kompetenz", "A": "Anwendungsbereich"}[art]
        ident = self.nach_kuerzel.get(wert, wert) if isinstance(wert, str) else ""
        eintrag = self.eintraege.get(ident)
        _soll(eintrag, f"{wo}: „{wert}“ ist kein {name} dieses Fachs und dieser Klasse. Kennungen zeigt "
                       "„--geruest“." if art == "A" else
                       f"{wo}: „{wert}“ ist keine {name} dieses Fachs und dieser Klasse. Kennungen zeigt „--geruest“.")
        _soll(eintrag["art"] == art, f"{wo}: „{wert}“ gehört in das andere Feld (Kompetenzen und "
                                     "Anwendungsbereiche sind getrennt).")
        return ident


# --- order ---------------------------------------------------------------------------------------------------

def _texte(wert, name: str) -> list[str]:
    _soll(isinstance(wert, list) and all(isinstance(t, str) and t.strip() for t in wert),
          f"„{name}“ ist eine Liste von Texten.")
    return [t.strip() for t in wert]


def _thema(t, nr: int, stoff: Lehrstoff, kalender: dict) -> dict:
    wo = f"Thema {nr}"
    _soll(isinstance(t, dict), f"{wo} muss ein JSON-Objekt sein.")
    fremd = sorted(set(t) - set(THEMA_FELDER))
    _soll(not fremd, f"{wo}: Unbekannte Felder: {', '.join(fremd)}.")
    _soll(isinstance(t.get("titel"), str) and t["titel"].strip(), f"{wo}: „titel“ fehlt.")
    wo = f"Thema {nr} („{t['titel'].strip()}“)"
    art = t.get("art", "thema")
    _soll(art in ARTEN, f"{wo}: „art“ muss eines von {', '.join(ARTEN)} sein.")
    _soll(type(t.get("stunden")) is int and t["stunden"] >= 1, f"{wo}: „stunden“ muss eine ganze Zahl ab 1 sein.")
    ids = {}
    for feld, kurz in (("kompetenzen", "K"), ("anwendungsbereiche", "A")):
        werte = t.get(feld, [])
        _soll(isinstance(werte, list), f"{wo}: „{feld}“ ist eine Liste von Kennungen.")
        ids[feld] = list(dict.fromkeys(stoff.finde(w, kurz, wo) for w in werte))
    # In mathematics an item belongs to one competence; planning it means working on that competence.
    for a in ids["anwendungsbereiche"]:
        k = stoff.eintraege[a]["kompetenz"]
        if k and k not in ids["kompetenzen"]:
            ids["kompetenzen"].append(k)
    arbeit, termin = t.get("schularbeit", False), None
    if isinstance(arbeit, dict):
        _soll(set(arbeit) == {"datum"}, f"{wo}: „schularbeit“ ist true oder {{\"datum\": \"2027-11-15\"}}.")
        termin, arbeit = _datum(arbeit["datum"], "schularbeit.datum"), True
        _soll(any(termin.isoformat() in w["schultage"] for w in kalender["wochen"]),
              f"{wo}: Der {_tag(termin, True)} ist kein Schultag in diesem Plan.")
    _soll(isinstance(arbeit, bool), f"{wo}: „schularbeit“ ist true oder {{\"datum\": \"2027-11-15\"}}.")
    _soll(art != "reserve" or not (arbeit or any(ids.values())),
          f"{wo}: Eine Reserve hat keine Kompetenzen und keine Schularbeit; sonst „wiederholung“ oder „thema“.")
    notiz = t.get("notiz", "")
    _soll(isinstance(notiz, str), f"{wo}: „notiz“ muss ein Text sein.")
    return {"nr": nr, "wo": wo, "titel": t["titel"].strip(), "art": art, "stunden": t["stunden"], **ids,
            "inhalte": _texte(t.get("inhalte", []), "inhalte"), "schularbeit": arbeit, "termin": termin,
            "beginn": _datum(t["beginn"], "beginn") if t.get("beginn") else None, "notiz": notiz.strip()}


def _lies(auftrag: dict) -> dict:
    """Everything that does not depend on the topics."""
    _soll(isinstance(auftrag, dict), "Der Auftrag muss ein JSON-Objekt sein.")
    fremd = sorted(set(auftrag) - set(FELDER))
    _soll(not fremd, f"Unbekannte Felder im Auftrag: {', '.join(fremd)}.")
    art = _wahl(auftrag, "schulart", None, tuple(SCHULARTEN))
    klasse = _zahl(auftrag, "klasse", None, 1, 4)
    fach = _wahl(auftrag, "fach", None, tuple(FAECHER))
    _soll((art, fach) != ("vs", "E"),
          "Englisch in der Volksschule ist im Datensatz nicht enthalten; dafür gibt es keine Jahresplanung.")
    _soll(art == "vs" or fach != "SU", "Sachunterricht gibt es nur in der Volksschule.")
    for feld in ("land", "schuljahr"):
        _soll(isinstance(auftrag.get(feld), str) and auftrag[feld].strip(), f"„{feld}“ fehlt.")
    for feld in ("schule", "klasse_name", "lehrkraft"):
        _soll(isinstance(auftrag.get(feld, ""), str), f"„{feld}“ muss ein Text sein.")
    if auftrag.get("ab") is not None:
        _datum(auftrag["ab"], "ab")
    wochenstunden, plan, annahme = _wochenplan(auftrag)
    kalender = schulkalender.kalender(
        auftrag["land"], auftrag["schuljahr"], art, semesterferien=auftrag.get("semesterferien"),
        frei=auftrag.get("frei") or (), ab=auftrag.get("ab"))
    stunden = _stunden(kalender, wochenstunden, plan)
    _soll(stunden, "In diesem Zeitraum gibt es keine Unterrichtsstunden.")
    stoff = Lehrstoff(*(("PRIM." + fach, f"SCH{klasse}") if art == "vs" else ("SEK1." + fach, f"K{klasse}")))
    erledigt = auftrag.get("bereits_behandelt", [])
    _soll(isinstance(erledigt, list), "„bereits_behandelt“ ist eine Liste von Kennungen.")
    erledigt = [stoff.finde(e, "A" if ".AB." in str(e) or str(e).startswith("A") and "." not in str(e) else "K",
                            "bereits_behandelt") for e in erledigt]
    return {"art": art, "klasse": klasse, "fach": fach, "wochenstunden": wochenstunden, "exakt": plan is not None,
            "annahme": annahme, "kalender": kalender, "stunden": stunden, "stoff": stoff, "erledigt": set(erledigt),
            "teil": bool(auftrag.get("ab")),
            "neuer_ahs_lehrplan": art == "ahs" and kalender["beginn"] >= "2027-09-01"}


def _verteile(themen: list[dict], g: dict) -> list[tuple[dict | None, list[Stunde]]]:
    """Topics one after another onto the lessons; ``None`` marks lessons that stay free."""
    stunden, aus, i = g["stunden"], [], 0
    bedarf = sum(t["stunden"] for t in themen)
    _soll(bedarf <= len(stunden),
          f"Die Themen brauchen {_std(bedarf)}, im Zeitraum gibt es {len(stunden)}. Bitte {bedarf - len(stunden)} "
          "streichen oder kürzen.")
    for t in themen:
        if t["beginn"]:
            ziel = next((j for j, s in enumerate(stunden) if s.tag >= t["beginn"]), None)
            _soll(ziel is not None and t["beginn"] >= date.fromisoformat(g["kalender"]["ab"]),
                  f"{t['wo']}: Der Beginn am {_tag(t['beginn'], True)} liegt außerhalb des geplanten Zeitraums.")
            if ziel < i:
                _soll(not g["exakt"] and i < len(stunden) and stunden[i].woche is stunden[ziel].woche,
                      f"{t['wo']} soll am {_tag(t['beginn'])} beginnen, die Themen davor reichen aber bis "
                      f"{_tag(stunden[i - 1].tag)}")
                ziel = i
            if ziel > i:
                aus.append((None, stunden[i:ziel]))
                i = ziel
        _soll(i + t["stunden"] <= len(stunden),
              f"{t['wo']} passt nicht mehr in das Schuljahr: {_std(t['stunden'])} geplant, ab "
              f"{_tag(stunden[i].tag) if i < len(stunden) else 'dort'} bleiben {len(stunden) - i}.")
        t["platz"] = stunden[i:i + t["stunden"]]
        aus.append((t, t["platz"]))
        i += t["stunden"]
    if i < len(stunden):
        aus.append((None, stunden[i:]))
    return aus


def _arbeiten(themen: list[dict]) -> list[dict]:
    """The planned tests in order of time; without a given date only the week is known."""
    aus = [{"thema": t, "tag": t["termin"] or t["platz"][-1].tag, "fix": bool(t["termin"])}
           for t in themen if t["schularbeit"]]
    aus.sort(key=lambda a: a["tag"])
    for nr, a in enumerate(aus, 1):
        a["nr"] = a["thema"]["arbeit_nr"] = nr
    return aus


def _pause(g: dict) -> list[dict]:
    """Breaks long enough for a row of their own."""
    aus = [{"name": f["name"], "von": date.fromisoformat(f["von"]), "bis": date.fromisoformat(f["bis"])}
           for f in g["kalender"]["ferien"]]
    return sorted((p for p in aus if (p["bis"] - p["von"]).days + 1 >= FERIEN_AB_TAGEN), key=lambda p: p["von"])


# --- hints ---------------------------------------------------------------------------------------------------

def _aufzaehlung(teile: list[str]) -> str:
    return teile[0] if len(teile) == 1 else f"{', '.join(teile[:-1])} und {teile[-1]}"


def _luecken(g: dict, themen: list[dict]) -> tuple[list[dict], list[dict]]:
    """Competences and binding application items that no topic contains."""
    drin = g["erledigt"] | {i for t in themen for f in ("kompetenzen", "anwendungsbereiche") for i in t[f]}
    offen = [e for i, e in g["stoff"].eintraege.items() if i not in drin and e["pflicht"] in ("ja", "teils")]
    return [e for e in offen if e["art"] == "K"], [e for e in offen if e["art"] == "A"]


def _hinweise(g: dict, themen: list[dict], verteilt: list, arbeiten: list[dict]) -> list[str]:
    aus, kalender = [], g["kalender"]
    if g["neuer_ahs_lehrplan"]:
        aus.append(AHS_NEU)
    kompetenzen, inhalte = _luecken(g, themen)
    if kompetenzen:
        aus.append(f"**Nicht eingeplante Kompetenzen:** {_aufzaehlung([e['nr'] for e in kompetenzen])}. Wortlaut im "
                   "Abschnitt „Was eingeplant ist“.")
    if inhalte:
        aus.append(f"**Nicht eingeplante verbindliche Anwendungsbereiche:** {_aufzaehlung([e['nr'] for e in inhalte])}.")
    ohne = [t["wo"] for t in themen if t["art"] == "thema" and not t["kompetenzen"] + t["anwendungsbereiche"]]
    if ohne:
        aus.append(f"**Ohne amtlichen Bezug:** {_aufzaehlung(ohne)}.")
    if g["annahme"]:
        aus.append(g["annahme"])

    fach, n = g["fach"], len(arbeiten)
    erlaubt = SCHULARBEITEN.get(fach) if g["art"] != "vs" or (g["klasse"] == 4 and fach != "SU") else None
    if erlaubt is None and n:
        aus.append("**Schularbeiten:** Der Lehrplan der Volksschule sieht sie nur auf der 4. Schulstufe in Deutsch und "
                   "Mathematik vor (Ausnahme: zweisprachig geführte Klassen).")
    elif erlaubt and g["teil"]:
        aus.append(f"**Schularbeiten:** {n} im geplanten Zeitraum. Der Lehrplan sieht {erlaubt[0]} bis {erlaubt[1]} im "
                   "ganzen Schuljahr vor; bitte die schon geschriebenen dazuzählen.")
    elif erlaubt and not erlaubt[0] <= n <= erlaubt[1]:
        aus.append(f"**Schularbeiten:** {n} geplant, der Lehrplan sieht {erlaubt[0]} bis {erlaubt[1]} im Schuljahr vor.")
    if erlaubt and g["art"] == "vs":
        zweites = sum(a["tag"] >= date.fromisoformat(kalender["semester2"]) for a in arbeiten)
        if zweites < 2:
            aus.append(f"**Schularbeiten im 2. Semester:** {zweites} geplant, der Lehrplan verlangt mindestens zwei.")
    nah = [f"{a['nr']}. und {b['nr']}." for a, b in zip(arbeiten, arbeiten[1:])
           if (b["tag"] - a["tag"]).days < ABSTAND_TAGE]
    if nah:
        aus.append(f"**Kurzer Abstand:** Zwischen der {_aufzaehlung(nah)} Schularbeit liegen weniger als "
                   f"{ABSTAND_TAGE // 7} Wochen (Faustregel dieses Projekts).")
    if arbeiten and not g["teil"] and \
            (arbeiten[0]["tag"] - date.fromisoformat(kalender["beginn"])).days < ANLAUF_TAGE:
        aus.append("**Frühe Schularbeit:** Die erste liegt in den ersten zwei Schulwochen (Faustregel dieses Projekts: "
                   "später).")
    for a in arbeiten:
        t = a["thema"]
        if a["fix"] and not t["platz"][0].tag <= a["tag"] <= t["platz"][-1].tag + timedelta(days=7):
            aus.append(f"**Schularbeit am {_tag(a['tag'])}** liegt nicht im Zeitraum von {t['wo']}.")
        if a["fix"] and g["exakt"] and all(s.tag != a["tag"] for s in g["stunden"]):
            aus.append(f"**Schularbeit am {_tag(a['tag'])}:** An diesem Tag hat das Fach laut Stundenplan keine Stunde.")
        if a["fix"] and any(0 < (a["tag"] - p["bis"]).days <= 4 for p in _pause(g)):
            aus.append(f"**Schularbeit am {_tag(a['tag'])}** liegt direkt nach den Ferien (Faustregel dieses Projekts: "
                       "später).")

    ws = g["wochenstunden"]
    lang = [t["wo"] for t in themen if t["art"] == "thema" and t["stunden"] > LANG_WOCHEN * ws]
    kurz = [t["wo"] for t in themen if t["art"] == "thema" and t["stunden"] < ws]
    if lang:
        aus.append(f"**Lange Blöcke:** {_aufzaehlung(lang)}: mehr als {LANG_WOCHEN} Wochen. Teilen macht den Plan "
                   "übersichtlicher (Faustregel dieses Projekts).")
    if kurz:
        aus.append(f"**Kurze Blöcke:** {_aufzaehlung(kurz)}: weniger als eine Woche.")
    frei = sum(len(s) for t, s in verteilt if t is None)
    luft = frei + sum(t["stunden"] for t in themen if t["art"] != "thema")
    if luft < RESERVE_ANTEIL * len(g["stunden"]):
        aus.append(f"**Wenig Luft:** Für Wiederholung und Reserve bleiben {luft} von {_std(len(g['stunden']))} (Faustregel "
                   "dieses Projekts: mindestens ein Zwanzigstel, besser ein Zehntel).")
    if frei:
        aus.append(f"**Nicht verplant:** {_std(frei)}.")
    if g["art"] == "ahs" and not g["neuer_ahs_lehrplan"]:
        aus.append(AHS_WORTLAUT)
    return aus


# --- document ------------------------------------------------------------------------------------------------

def _zeitraum(stunden: list[Stunde], g: dict) -> str:
    w1, w2 = stunden[0].woche, stunden[-1].woche
    if g["exakt"]:
        von, bis = stunden[0].tag, stunden[-1].tag
    else:
        von, bis = date.fromisoformat(w1["schultage"][0]), date.fromisoformat(w2["schultage"][-1])
    wochen = f"{w1['nr']}" if w1 is w2 else f"{w1['nr']}–{w2['nr']}"
    return f"**SW\u00a0{wochen}**\n{_spanne(von, bis)}"


def _stuecke(stunden: list[Stunde], grenzen: list[date]) -> list[list[Stunde]]:
    """Cut a topic where a break lies inside it."""
    aus: list[list[Stunde]] = []
    for s in stunden:
        neu = not aus or any(aus[-1][-1].tag < d <= s.tag for d in grenzen)
        aus.append([s]) if neu else aus[-1].append(s)
    return aus


def _uebersicht(g: dict, verteilt: list, arbeiten: list[dict]) -> list[dict]:
    """One table per semester, rows in order of time, breaks as rows of their own."""
    stoff, pausen = g["stoff"], _pause(g)
    semester2 = date.fromisoformat(g["kalender"]["semester2"])
    grenzen = [p["von"] for p in pausen] + [semester2]
    erste: dict[str, int] = {}
    zeilen: list[tuple[date, list[str]]] = []

    def kompetenz(ident: str, nr: int) -> str:
        e = stoff.eintraege[ident]
        neu = ident not in erste
        wo = erste.setdefault(ident, nr)
        return f"**{e['nr']}** {e['text']}" if neu else f"**{e['nr']}** wie bei Thema {wo}"

    for thema, stunden in verteilt:
        for teil, stueck in enumerate(_stuecke(stunden, grenzen)):
            zeit, n = _zeitraum(stueck, g), str(len(stueck))
            if thema is None:
                zeile = [zeit, n, "*nicht verplant*", "", "", ""]
            elif teil:
                zeile = [zeit, n, f"{thema['nr']}. {thema['titel']} *(Fortsetzung)*", "", "", ""]
            else:
                inhalte = [f"• {i}" for i in thema["inhalte"]]
                if thema["anwendungsbereiche"]:
                    nummern = [stoff.eintraege[a]["nr"] for a in thema["anwendungsbereiche"]]
                    inhalte.append(f"Amtlich: {', '.join(nummern)}")
                titel = f"**{thema['nr']}. {thema['titel']}**"
                if ARTEN[thema["art"]] and ARTEN[thema["art"]].lower() not in thema["titel"].lower():
                    titel += f"\n{ARTEN[thema['art']]}"
                zeile = [zeit, n, titel, "\n".join(kompetenz(k, thema["nr"]) for k in thema["kompetenzen"]),
                         "\n".join(inhalte), thema["notiz"]]
            if thema and thema["schularbeit"] and stueck[-1] is stunden[-1]:
                a = next(a for a in arbeiten if a["thema"] is thema)
                text = f"**{a['nr']}. Schularbeit**" + (f" am {_tag(a['tag'])}" if a["fix"] else
                                                       f" in SW\u00a0{stueck[-1].woche['nr']}")
                zeile[5] = "\n".join(filter(None, (text, zeile[5])))
            zeilen.append((stueck[0].tag, zeile))
    start, ende = (date.fromisoformat(g["kalender"][f]) for f in ("ab", "ende"))
    zeilen += [(p["von"], [_spanne(p["von"], p["bis"]), "", f"*{p['name']}*", "", "", ""])
               for p in pausen if start <= p["von"] < ende]
    zeilen.sort(key=lambda z: z[0])
    kopf = ["Zeitraum", "Std.", "Thema", "Kompetenzen (amtlich, gekürzt um den Satzanfang)", "Inhalte",
            "Schularbeit, Notizen"]
    aus = []
    for nr, teil in ((1, [z for d, z in zeilen if d < semester2]), (2, [z for d, z in zeilen if d >= semester2])):
        if any(z[1] for z in teil):
            std = sum(int(z[1] or 0) for z in teil)
            aus.append({"heading": f"Übersicht {nr}. Semester ({_std(std)})", "blocks": [
                {"type": "table", "headers": kopf, "rows": teil, "kompakt": True,
                 "breiten": [13, 5, 19, 33, 21, 13],
                 "abbildungen": _bilder(stoff.eintraege.values())}]})
    return aus


def _bilder(eintraege) -> list[dict]:
    aus = {b["token"]: b for e in eintraege for b in e["abbildungen"]}
    return list(aus.values())


def _abdeckung(g: dict, themen: list[dict]) -> dict:
    stoff, zeilen = g["stoff"], []
    for name, ids in stoff.gruppen:
        if not ids:
            continue
        zeilen.append(["", f"**{name}**", ""])
        for i in ids:
            e = stoff.eintraege[i]
            wo = [str(t["nr"]) for t in themen if i in t["kompetenzen"] + t["anwendungsbereiche"]]
            stand = [f"{'Thema' if len(wo) == 1 else 'Themen'} {', '.join(wo)}"] if wo else []
            if i in g["erledigt"]:
                stand.insert(0, "schon behandelt (laut Angabe)")
            if not stand:
                stand = {"ja": ["**nicht eingeplant**"], "teils": ["**nicht eingeplant** („allenfalls“ gilt nur für "
                                                                 "einen Teil)"],
                         "nein": ["nicht eingeplant (nicht verbindlich)"], "offen": ["nicht eingeplant"],
                         "gz": ["nur, wenn Geometrisches Zeichnen integriert unterrichtet wird"]}[e["pflicht"]]
            zeilen.append([f"**{e['nr']}**" if e["art"] == "K" else e["nr"], e["volltext"], "; ".join(stand)])
    return {"heading": "Was eingeplant ist", "blocks": [
        {"type": "paragraph", "text": f"Amtlicher Wortlaut, K = Kompetenz, A = Anwendungsbereich. {stoff.satz}" + (
            " Formeln sind Bilder aus dem RIS und dort teils am Rand abgeschnitten." if _bilder(
                stoff.eintraege.values()) else "")},
        {"type": "table", "headers": ["Nr.", "Amtlicher Wortlaut", "Eingeplant in"], "rows": zeilen, "kompakt": True,
         "breiten": [6, 72, 22], "abbildungen": _bilder(stoff.eintraege.values())},
        {"type": "paragraph", "text": f"Quelle: {kompetenz_citation(stoff.quelle)}"}]}


def _freie_tage(kalender: dict) -> list[list[str]]:
    zeilen = [(f["von"], [f["name"], _spanne(date.fromisoformat(f["von"]), date.fromisoformat(f["bis"])),
                          GRUNDLAGEN[f["grundlage"]]]) for f in kalender["ferien"]]
    drin = [(f["von"], f["bis"]) for f in kalender["ferien"]]
    einzeln = {f["datum"]: f["name"] for w in kalender["wochen"] for f in w["frei"]
               if not any(v <= f["datum"] <= b for v, b in drin)}
    zeilen += [(d, [name, _tag(date.fromisoformat(d)), GRUNDLAGEN["gesetz"]]) for d, name in einzeln.items()]
    return [z for _, z in sorted(zeilen, key=lambda z: z[0])]


def build(auftrag: dict) -> tuple[dict, list[str]]:
    """The material source and the hints for the teacher; raises :class:`AuftragFehler`."""
    g = _lies(auftrag)
    themen = auftrag.get("themen")
    _soll(isinstance(themen, list) and themen, "„themen“ fehlt. Kennungen und Stunden zeigt „--geruest“.")
    themen = [_thema(t, nr, g["stoff"], g["kalender"]) for nr, t in enumerate(themen, 1)]
    verteilt = _verteile(themen, g)
    arbeiten = _arbeiten(themen)
    hinweise = _hinweise(g, themen, verteilt, arbeiten)
    kalender, land = g["kalender"], g["kalender"]["land_name"]
    klasse = f"{g['klasse']}. {'Schulstufe' if g['art'] == 'vs' else 'Klasse'}"
    form = AHS_FORMEN.get(auftrag.get("ahs_form"), SCHULARTEN[g["art"]])
    beginn, ende = date.fromisoformat(kalender["ab"]), date.fromisoformat(kalender["ende"])
    luft = {a: sum(t["stunden"] for t in themen if t["art"] == a) for a in ARTEN}
    frei = len(g["stunden"]) - sum(luft.values())
    eckdaten = [
        f"**Zeitraum:** {_tag(beginn, True)} bis {_tag(ende, True)}, {land}",
        f"**Stunden:** {len(g['stunden'])} bei {g['wochenstunden']} in der Woche, davon {luft['wiederholung']} "
        f"Wiederholung, {luft['reserve']} Reserve" + (f", {frei} nicht verplant" if frei else ""),
        "**Stunden je Woche:** " + ("nach Stundenplan gerechnet." if g["exakt"] else
                                    "in Wochen mit freien Tagen anteilig gekürzt und über das Jahr abgerundet. Wo ein "
                                    "Thema mitten in der Woche wechselt, steht die Woche bei beiden.")]
    pruefen = hinweise + [f"**Ferien und freie Tage:** aus dem Gesetz berechnet (Stand {_tag(date.fromisoformat(kalender['stand']), True)}). Bitte mit dem "
                          "Kalender der Schule vergleichen, siehe letzter Abschnitt."]
    if arbeiten:
        pruefen.append("**Schularbeitstermine** legt die Lehrkraft mit Zustimmung der Schulleitung fest. Neuer Stoff aus "
                       "den letzten beiden Stunden davor ist ausgeschlossen (§ 7 Abs. 5 bis 7 "
                       "Leistungsbeurteilungsverordnung).")
    sections = [
        {"heading": "Auf einen Blick", "blocks": [
            {"type": "list", "items": eckdaten},
            {"type": "callout", "kind": "teacher-note", "label": "Vorschlag", "text": REIHENFOLGE},
            {"type": "list", "label": "Vor dem Verwenden prüfen", "items": pruefen}]},
        *_uebersicht(g, verteilt, arbeiten),
        _abdeckung(g, themen),
        {"heading": "Verwendete Termine", "blocks": [
            {"type": "table", "headers": ["Frei", "Datum", "Grundlage"], "rows": _freie_tage(kalender), "kompakt": True,
             "breiten": [35, 20, 45]},
            {"type": "list", "label": "Zu beachten", "items": list(kalender["hinweise"])}]}]
    if not kalender["hinweise"]:
        sections[-1]["blocks"].pop()
    meta = " · ".join(filter(None, (auftrag.get("schule", "").strip(), auftrag.get("klasse_name", "").strip(),
                                    auftrag.get("lehrkraft", "").strip())))
    quelle = {"shared": {"grade": klasse, "subject": FAECHER[g["fach"]]}, "documents": [
        {"id": "jahresplanung", "audience": "teacher", "format": "quer", "eyebrow": f"{klasse} · {form}",
         "title": f"Jahresplanung {FAECHER[g['fach']]} {kalender['schuljahr']}",
         **({"meta": meta} if meta else {}), "sections": sections}]}
    return quelle, hinweise


# --- overview for choosing topics ----------------------------------------------------------------------------

def geruest(auftrag: dict) -> str:
    """What there is to plan: wording with IDs, lessons, calendar. Topics in the order are ignored."""
    g = _lies(auftrag)
    kalender, stoff = g["kalender"], g["stoff"]
    status = {"ja": "", "teils": " [Teil mit „allenfalls“ nicht verbindlich]", "nein": " [nicht verbindlich]",
              "offen": "", "gz": " [nur bei integriertem Geometrischem Zeichnen]"}
    je = {n: sum(s.woche["semester"] == n for s in g["stunden"]) for n in (1, 2)}
    aus = [f"{FAECHER[g['fach']]}, {g['klasse']}. Klasse, {SCHULARTEN[g['art']]}, {kalender['land_name']}, "
           f"{kalender['schuljahr']}",
           f"Stunden: {len(g['stunden'])} (1. Semester {je[1]}, 2. Semester {je[2]}), {g['wochenstunden']} je Woche"
           + (" (angenommen aus der Stundentafel)" if g["annahme"] else ""),
           "", "Kennung oder Kürzel (K1, A1) im Auftrag verwenden. Wortlaut nicht abschreiben.", stoff.satz]
    for name, ids in stoff.gruppen:
        if ids:
            aus += ["", f"## {name}"]
        for i in ids:
            e = stoff.eintraege[i]
            text = re.sub(r"⟦ABB:[^⟧]*⟧", "[Formel]", e["volltext"])
            schon = " [bereits behandelt]" if i in g["erledigt"] else ""
            aus.append(f"{'' if e['art'] == 'K' else '  '}{e['nr']} {i}{status[e['pflicht']]}{schon}: {text}")
    aus += ["", "## Schulwochen (Stunden)"]
    for w in kalender["wochen"]:
        n = sum(s.woche is w for s in g["stunden"])
        if w["schultage"]:
            von, bis = date.fromisoformat(w["schultage"][0]), date.fromisoformat(w["schultage"][-1])
            aus.append(f"SW {w['nr']}: {_spanne(von, bis)}, {n}")
    aus += ["", "## Frei"] + [f"{name}: {tage}" + (f" ({grund})" if grund != GRUNDLAGEN["gesetz"] else "")
                             for name, tage, grund in _freie_tage(kalender)]
    hinweise = ([AHS_NEU] if g["neuer_ahs_lehrplan"] else [AHS_WORTLAUT] if g["art"] == "ahs" else []) \
        + ([g["annahme"]] if g["annahme"] else []) + list(kalender["hinweise"])
    return "\n".join(aus + (["", "## Hinweise"] + [f"- {h}" for h in hinweise] if hinweise else [])).replace("\u00a0", " ")


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("auftrag", help="Auftrag als JSON-Datei")
    ap.add_argument("-o", "--output", default="jahresplan.json")
    ap.add_argument("--geruest", action="store_true", help="nur zeigen, was zu planen ist")
    args = ap.parse_args(argv)
    try:
        auftrag = json.loads(Path(args.auftrag).read_text(encoding="utf-8"))
        if args.geruest:
            print(geruest(auftrag))
            return 0
        quelle, hinweise = build(auftrag)
        Path(args.output).write_text(json.dumps(quelle, ensure_ascii=False, indent=1), encoding="utf-8")
    except AuftragFehler as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Fehler: Auftrag konnte nicht verarbeitet werden: {exc}", file=sys.stderr)
        return 2
    for h in hinweise:
        print(f"Hinweis: {h.replace('**', '')}", file=sys.stderr)
    print(args.output)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
