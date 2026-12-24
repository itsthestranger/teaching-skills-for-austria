#!/usr/bin/env python3
"""Year plan: an order with topics becomes a year plan with dates, official wording and gaps.

    python3 jahresplan.py --geruest auftrag.json          # what there is to plan, before choosing topics
    python3 jahresplan.py auftrag.json -o jahresplan.json

Claude proposes topics, their order and their length. This program does what must not be guessed:
it lays the topics onto the lessons that remain after holidays, inserts the official wording by ID,
keeps tests off days on which the law bars them and reports what is missing. "Eingeplant" means scheduled, never taught or learned.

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

SCHULARTEN = {"vs": "Volksschule", "ms": "Mittelschule", "ahs": "AHS-Unterstufe"}
FAECHER = {"D": "Deutsch", "M": "Mathematik", "SU": "Sachunterricht", "E": "Englisch"}
AHS_FORMEN = {"gymnasium": "Gymnasium", "realgymnasium": "Realgymnasium",
              "wirtschaftskundlich": "Wirtschaftskundliches Realgymnasium"}
ARTEN = {"thema": "", "wiederholung": "Wiederholung", "reserve": "Reserve"}
TAGE = ("Mo", "Di", "Mi", "Do", "Fr")
WOCHENTAGE = ("Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag")
FELDER = ("schulart", "klasse", "fach", "land", "schuljahr", "wochenstunden", "ahs_form", "stundenplan", "ab", "bis",
          "semesterferien", "frei", "bereits_behandelt", "schularbeiten_bisher", "gz_eigenes_fach", "ganzjaehrig", "themen",
          "schule", "klasse_name", "lehrkraft")
THEMA_FELDER = ("titel", "stunden", "wochen", "art", "kompetenzen", "anwendungsbereiche", "inhalte", "schularbeit",
                "beginn", "notiz")
STRANG_FELDER = ("titel", "kompetenzen", "anwendungsbereiche", "inhalte", "notiz")
SATZANFANG = "Die Schülerinnen und Schüler können"

#: Weekly lessons per grade in the tables of the curricula that apply without school-autonomous rules
#: (6th part of each; NOR40271469, NOR40271471, NOR40264238; read in the RIS on 2026-12-24). The curriculum for the
#: AHS from 1 September 2027 (NOR40281732) has the same numbers for these subjects.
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
KURZTEXT = 90            # longer application items appear as numbers in the overview; the appendix has the text
AUSZUG = 60              # a competence already quoted is recalled by the beginning of its wording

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


def _wtag(d: date, jahr: bool = False) -> str:
    return f"{WOCHENTAGE[d.weekday()]}, {_tag(d, jahr)}"


def _spanne(von: date, bis: date) -> str:
    return _tag(von) if von == bis else f"{_tag(von)}\u00a0– {_tag(bis)}"


def _std(n: int) -> str:
    return f"{n} {'Stunde' if n == 1 else 'Stunden'}"


class Stunde:
    """One lesson. Without a timetable the week is certain and the day is only an estimate."""

    __slots__ = ("woche", "tag", "nr")

    def __init__(self, woche: dict, tag: date):
        self.woche, self.tag, self.nr = woche, tag, 0


def _wochenplan(auftrag: dict, neuer_ahs_lehrplan: bool) -> tuple[int, dict | None, str]:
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
    tafel = "des Lehrplans" if not neuer_ahs_lehrplan else "des neuen AHS-Lehrplans (NOR40281732), gleich wie bisher"
    return n, None, (f"**Wochenstunden:** {n} ist die Zahl aus der Stundentafel {tafel}. Die Schule kann davon "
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
    for nr, s in enumerate(aus):
        s.nr = nr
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
        for name, ids in self.gruppen:
            for i in ids:
                self.eintraege[i]["bereich"] = name

    def _neu(self, art, ident, volltext, text, satz, liste, kompetenz, pflicht) -> None:
        nr = f"{art}{sum(e['art'] == art for e in self.eintraege.values()) + 1}"
        self.eintraege[ident] = {"id": ident, "nr": nr, "art": art, "volltext": volltext, "text": text,
                                 "abbildungen": satz.get("abbildungen") or [], "kompetenz": kompetenz,
                                 "pflicht": pflicht, "gz": pflicht == "gz"}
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

def _nb(text: str) -> str:
    """Keep numbers such as 1 000 on one line. Only for the teacher's texts, never for official wording."""
    return re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "\u00a0", text.strip())


def _texte(wert, name: str) -> list[str]:
    _soll(isinstance(wert, list) and all(isinstance(t, str) and t.strip() for t in wert),
          f"„{name}“ ist eine Liste von Texten.")
    return [_nb(t) for t in wert]


def _bezug(t: dict, stoff: Lehrstoff, wo: str) -> dict[str, list[str]]:
    """IDs of competences and application items named by a topic or strand."""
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
    return ids


def _eintrag(t, wo: str, felder: tuple) -> tuple[str, str]:
    """Checks shared by topics and strands; returns the place for messages and the note."""
    _soll(isinstance(t, dict), f"{wo} muss ein JSON-Objekt sein.")
    fremd = sorted(set(t) - set(felder))
    _soll(not fremd, f"{wo}: Unbekannte Felder: {', '.join(fremd)}.")
    _soll(isinstance(t.get("titel"), str) and t["titel"].strip(), f"{wo}: „titel“ fehlt.")
    wo = f"{wo} („{_nb(t['titel'])}“)"
    _soll(isinstance(t.get("notiz", ""), str), f"{wo}: „notiz“ muss ein Text sein.")
    return wo, _nb(t.get("notiz", ""))


def _thema(t, nr: int, letztes: bool, stoff: Lehrstoff) -> dict:
    if isinstance(t, dict) and t.get("art") == "reserve":
        t = {"titel": "Reserve", **t}
    wo, notiz = _eintrag(t, f"Eintrag {nr}", THEMA_FELDER)
    art = t.get("art", "thema")
    _soll(isinstance(art, str) and art in ARTEN, f"{wo}: „art“ muss eines von {', '.join(ARTEN)} sein.")
    laenge = {f: t[f] for f in ("stunden", "wochen") if t.get(f) is not None}
    rest = letztes and art == "reserve" and not laenge
    _soll(rest or len(laenge) == 1, f"{wo}: Entweder „stunden“ oder „wochen“ angeben. Nur eine Reserve ganz am Ende "
                                    "kommt ohne aus und nimmt alle übrigen Stunden.")
    for feld, n in laenge.items():
        _soll(type(n) is int and n >= 1, f"{wo}: „{feld}“ muss eine ganze Zahl ab 1 sein.")
    ids = _bezug(t, stoff, wo)
    arbeit, termin, ab = t.get("schularbeit", False), None, None
    form = f"{wo}: „schularbeit“ ist true, {{\"datum\": \"2027-11-15\"}} oder {{\"ab\": \"2027-11-15\"}}."
    if isinstance(arbeit, dict):
        _soll(set(arbeit) in ({"datum"}, {"ab"}), form)
        termin = _datum(arbeit["datum"], "schularbeit.datum") if "datum" in arbeit else None
        ab = _datum(arbeit["ab"], "schularbeit.ab") if "ab" in arbeit else None
        arbeit = True
    _soll(isinstance(arbeit, bool), form)
    _soll(art != "reserve" or not (arbeit or any(ids.values())),
          f"{wo}: Eine Reserve hat keine Kompetenzen und keine Schularbeit; sonst „wiederholung“ oder „thema“.")
    return {"wo": wo, "titel": _nb(t["titel"]), "art": art, **laenge, "rest": rest, **ids,
            "inhalte": _texte(t.get("inhalte", []), "inhalte"), "schularbeit": arbeit, "termin": termin, "termin_ab": ab,
            "beginn": _datum(t["beginn"], "beginn") if t.get("beginn") else None, "notiz": notiz}


def _themen(auftrag: dict, stoff: Lehrstoff) -> list[dict]:
    """Topics with their names. Only real topics are numbered, so that numbers can match book chapters."""
    roh = auftrag.get("themen")
    _soll(isinstance(roh, list) and roh, "„themen“ fehlt. Kennungen und Stunden zeigt „--geruest“.")
    themen, nr = [_thema(t, i, i == len(roh), stoff) for i, t in enumerate(roh, 1)], 0
    for t in themen:
        if t["art"] == "thema":
            nr += 1
            t["nr"], t["name"], t["wo"] = nr, f"Thema {nr}", f"Thema {nr} („{t['titel']}“)"
        else:
            t["nr"], t["wo"] = None, f"„{t['titel']}“"
            t["name"] = t["titel"] if t["titel"].lower().startswith("wiederholung") else f"Wiederholung „{t['titel']}“"
    return themen


def _straenge(auftrag: dict, stoff: Lehrstoff) -> list[dict]:
    """Strands that run all year beside the topics."""
    roh = auftrag.get("ganzjaehrig", [])
    _soll(isinstance(roh, list), "„ganzjaehrig“ ist eine Liste.")
    aus = []
    for i, t in enumerate(roh, 1):
        wo, notiz = _eintrag(t, f"„ganzjaehrig“, Eintrag {i}", STRANG_FELDER)
        aus.append({"wo": wo, "titel": _nb(t["titel"]), "name": f"„{_nb(t['titel'])}“", "art": "strang",
                    **_bezug(t, stoff, wo), "inhalte": _texte(t.get("inhalte", []), "inhalte"), "notiz": notiz})
    return aus


def _lies(auftrag: dict) -> dict:
    """Everything that does not depend on the topics."""
    _soll(isinstance(auftrag, dict), "Der Auftrag muss ein JSON-Objekt sein.")
    fremd = sorted(set(auftrag) - set(FELDER))
    _soll(not fremd, f"Unbekannte Felder im Auftrag: {', '.join(fremd)}.")
    art = _wahl(auftrag, "schulart", None, tuple(SCHULARTEN))
    klasse = _zahl(auftrag, "klasse", None, 1, 4)
    fach, faecher = auftrag.get("fach"), ("D", "M", "SU") if art == "vs" else ("D", "M", "E")
    _soll(isinstance(fach, str) and fach in faecher,
          f"„{fach}“: Für {SCHULARTEN[art]} gibt es hier nur {_aufzaehlung([f'{FAECHER[f]} ({f})' for f in faecher])}. "
          "Andere Fächer sind im Datensatz nicht enthalten.")
    _soll(isinstance(auftrag.get("land"), str) and auftrag["land"].strip(), "„land“ fehlt, z. B. \"Wien\".")
    _soll(isinstance(auftrag.get("schuljahr"), str) and auftrag["schuljahr"].strip(),
          "„schuljahr“ fehlt. Bitte angeben, z. B. \"2027/28\".")
    for feld in ("schule", "klasse_name", "lehrkraft"):
        _soll(isinstance(auftrag.get(feld, ""), str), f"„{feld}“ muss ein Text sein.")
    for feld in ("ab", "bis"):
        if auftrag.get(feld) is not None:
            _datum(auftrag[feld], feld)
    gz_fach = auftrag.get("gz_eigenes_fach")
    _soll(gz_fach is None or (type(gz_fach) is bool and art == "ms" and fach == "M"),
          "„gz_eigenes_fach“ ist true oder false und gilt nur für Mathematik in der Mittelschule.")
    bisher = auftrag.get("schularbeiten_bisher")
    if bisher is not None:
        _soll(auftrag.get("ab"), "„schularbeiten_bisher“ gibt es nur zusammen mit „ab“.")
        _zahl(auftrag, "schularbeiten_bisher", None, 0, 6)
    rahmen = {"semesterferien": auftrag.get("semesterferien"), "frei": auftrag.get("frei") or ()}
    voll = schulkalender.kalender(auftrag["land"], auftrag["schuljahr"], art, **rahmen)
    kalender = schulkalender.kalender(auftrag["land"], auftrag["schuljahr"], art, **rahmen, ab=auftrag.get("ab"),
                                      bis=auftrag.get("bis"))
    neu = art == "ahs" and kalender["beginn"] >= "2027-09-01"
    wochenstunden, plan, annahme = _wochenplan(auftrag, neu)
    stunden = _stunden(kalender, wochenstunden, plan)
    _soll(stunden, "In diesem Zeitraum gibt es keine Unterrichtsstunden.")
    stoff = Lehrstoff(*(("PRIM." + fach, f"SCH{klasse}") if art == "vs" else ("SEK1." + fach, f"K{klasse}")))
    if art == "ms":   # the table of the curriculum integrates it unless the school teaches it separately
        for e in stoff.eintraege.values():
            if e["pflicht"] == "gz":
                e["pflicht"] = "gz_fach" if gz_fach else "ja"
    erledigt = auftrag.get("bereits_behandelt", [])
    _soll(isinstance(erledigt, list), "„bereits_behandelt“ ist eine Liste von Kennungen.")
    erledigt = [stoff.finde(e, "A" if ".AB." in str(e) or str(e).startswith("A") and "." not in str(e) else "K",
                            "bereits_behandelt") for e in erledigt]
    return {"art": art, "klasse": klasse, "fach": fach, "wochenstunden": wochenstunden, "exakt": plan is not None,
            "annahme": annahme, "kalender": kalender, "stunden": stunden, "stoff": stoff, "erledigt": set(erledigt),
            "bisher": bisher, "ab": kalender["ab"] > voll["ab"], "bis": kalender["ende"] < voll["ende"],
            "schultage": [date.fromisoformat(t) for w in voll["wochen"] for t in w["schultage"]],
            "frei": {date.fromisoformat(f["datum"]): f["name"] for w in voll["wochen"] for f in w["frei"]},
            "ferien": [{**f, "von": date.fromisoformat(f["von"]), "bis": date.fromisoformat(f["bis"])}
                       for f in voll["ferien"]],
            "neuer_ahs_lehrplan": neu}


# --- laying the topics onto the lessons ------------------------------------------------------------------------

def _wochen_ende(stunden: list[Stunde], i: int, wochen: int) -> int | None:
    """Index after ``wochen`` school weeks from lesson ``i``, or None if the plan ends before. A week already
    begun counts if at least half of its lessons are left."""
    gruppen: list[list[int]] = []
    for j in range(i, len(stunden)):
        if gruppen and stunden[gruppen[-1][-1]].woche is stunden[j].woche:
            gruppen[-1].append(j)
        else:
            gruppen.append([j])
    if not gruppen:
        return None
    ganz = sum(s.woche is stunden[i].woche for s in stunden)
    noetig = wochen + (len(gruppen[0]) * 2 < ganz)
    return gruppen[noetig - 1][-1] + 1 if noetig <= len(gruppen) else None


def _verteile(themen: list[dict], g: dict) -> list[tuple[dict | None, list[Stunde]]]:
    """Topics one after another onto the lessons; ``None`` marks lessons that stay free."""
    stunden, aus, i = g["stunden"], [], 0
    for pos, t in enumerate(themen):
        if t["beginn"]:
            ziel = next((j for j, s in enumerate(stunden) if s.tag >= t["beginn"]), None)
            _soll(ziel is not None and t["beginn"] >= date.fromisoformat(g["kalender"]["ab"]),
                  f"{t['wo']}: Der Beginn am {_tag(t['beginn'], True)} liegt außerhalb des geplanten Zeitraums.")
            if ziel < i:
                _soll(not g["exakt"] and i < len(stunden) and stunden[i].woche is stunden[ziel].woche,
                      f"{t['wo']} soll am {_tag(t['beginn'])} beginnen, die Themen davor reichen aber bis "
                      f"{_tag(stunden[i - 1].tag)} Bitte davor um {_std(i - ziel)} kürzen.")
                ziel = i
            if ziel > i:
                aus.append((None, stunden[i:ziel]))
                i = ziel
        da = len(stunden) - i
        if t["rest"]:
            j = len(stunden)
        elif "wochen" in t:
            j = _wochen_ende(stunden, i, t["wochen"])
        else:
            j = i + t["stunden"] if t["stunden"] <= da else None
        if j is None:
            brauchen = [u.get("stunden") or u.get("wochen", 0) * g["wochenstunden"] for u in themen[pos:]]
            genau = "" if all("wochen" not in u for u in themen[pos:]) else "etwa "
            zu_viel = max(sum(brauchen) - da, 1)
            danach = len([u for u in themen[pos + 1:] if not u["rest"]])
            raise AuftragFehler(
                f"Die Themen haben {genau}{_std(zu_viel)} zu viel (im Zeitraum gibt es {len(stunden)}). Für {t['wo']} bleiben "
                f"{da} von {genau}{brauchen[0]}" + (f", für {danach} weitere danach keine" if danach else "") + ". Bitte Themen "
                "davor kürzen. Eine Reserve ganz am Ende ohne „stunden“ passt sich von selbst an.")
        t["platz"], t["stunden"] = stunden[i:j], j - i
        if j > i:
            aus.append((t, t["platz"]))
        i = j
    if i < len(stunden):
        aus.append((None, stunden[i:]))
    return aus


# --- tests ---------------------------------------------------------------------------------------------------

def _sperre(g: dict, tag: date) -> str:
    """Why the head has to refuse a test on this day (LBVO § 7 (7) lit. a), or an empty string."""
    davor = max((t for t in g["schultage"] if t < tag), default=None)
    gesetz = ("muss die Schulleitung den Termin ablehnen; nur aus besonderen Gründen kann sie zustimmen (§ 7 Abs. 7 "
              "lit. a Leistungsbeurteilungsverordnung)")
    if davor is None or (tag - davor).days > 3:
        return f"liegt direkt nach mindestens drei schulfreien Tagen. Dann {gesetz}."
    for f in g["ferien"]:
        if f["grundlage"] == "lehrkraft" and f["von"] < f["bis"] < tag and f["von"] > davor:
            return f"liegt direkt nach „{f['name']}“. Ist das eine mehrtägige Schulveranstaltung, {gesetz}."
    return ""


def _vor_weihnachten(g: dict, tag: date) -> bool:
    beginn = next(f["von"] for f in g["ferien"] if f["name"].startswith("Weihnachtsferien"))
    return 0 < (beginn - tag).days <= 7


def _warum_frei(g: dict, tag: date) -> str:
    if tag in g["frei"]:
        return g["frei"][tag]
    name = next((f["name"] for f in g["ferien"] if f["von"] <= tag <= f["bis"]), "")
    if name:
        return name.split(" (")[0]
    if tag.weekday() > 4:
        return ("Samstag", "Sonntag")[tag.weekday() - 5]
    return "schulfrei" if g["schultage"][0] <= tag <= g["schultage"][-1] else "außerhalb des Schuljahres"


def _einzelner_tag(g: dict, tag: date) -> bool:
    """A school day with free days on both sides, which schools like to declare free."""
    davor = max((t for t in g["schultage"] if t < tag), default=None)
    danach = min((t for t in g["schultage"] if t > tag), default=None)
    return bool(davor and danach) and (tag - davor).days > 1 and (danach - tag).days > 1


def _nahe_tage(g: dict, t: dict, tag: date) -> str:
    """The nearest days before and after on which a test is allowed. If the day lies outside the topic, the
    nearest day inside it is named as well."""
    def nahe(stunden: list[Stunde]) -> list[str]:
        tage = [s.tag for s in stunden] if g["exakt"] else [
            date.fromisoformat(d) for w in {s.woche["nr"]: s.woche for s in stunden}.values() for d in w["schultage"]]
        tage = [d for d in tage if not _sperre(g, d)]
        return [_wtag(d) for d in [d for d in tage if d < tag][-1:] + [d for d in tage if d > tag][:1]]
    eigene = nahe(t["platz"])
    if eigene and t["platz"][0].tag <= tag <= t["platz"][-1].tag:
        return " oder ".join(eigene)
    alle = nahe(g["stunden"])
    return " oder ".join(alle) + (f" In diesem Thema: {' oder '.join(eigene)}" if eigene and not set(eigene) & set(alle) else "")


def _pruefe_termin(g: dict, t: dict, verteilt: list) -> None:
    """A given date must be a school day within the lessons of its own topic, an earliest date not after them."""
    tag, stunden = t["termin"] or t["termin_ab"], g["stunden"]
    schultage = [date.fromisoformat(d) for w in g["kalender"]["wochen"] for d in w["schultage"]]
    if t["termin"] and tag not in schultage:
        grund = f"schulfrei: {_warum_frei(g, tag)}" if tag not in g["schultage"] else "außerhalb dieses Plans"
        nahe = _nahe_tage(g, t, tag)
        raise AuftragFehler(f"{t['wo']}: Am {_wtag(tag, True)} geht keine Schularbeit ({grund})." + (
            f" Nächste mögliche Unterrichtstage: {nahe} Bitte die Lehrkraft fragen." if nahe else ""))
    erste, letzte = t["platz"][0], t["platz"][-1]
    if g["exakt"]:
        vorher, nachher = tag < erste.tag, tag > letzte.tag
    else:
        vorher = tag < date.fromisoformat(erste.woche["montag"])
        nachher = tag > date.fromisoformat(letzte.woche["schultage"][-1])
    if not (nachher or vorher and t["termin"]):
        return
    bis_tag = sum(s.tag <= tag for s in stunden)
    ca = "" if g["exakt"] else "etwa "
    if nachher:
        n = max(bis_tag - letzte.nr - 1, 1)
        rat = f"Das Thema müsste {ca}{_std(n)} später enden: verlängern oder die Themen davor verlängern"
    else:
        n = max(erste.nr - bis_tag + 1, 1)
        rat = f"Das Thema müsste {ca}{_std(n)} früher beginnen: die Themen davor kürzen"
    # the topic whose lessons surround the day
    dort = next((u for u, st in reversed(verteilt) if u and u is not t and st[0].tag <= tag <= st[-1].tag), None)
    if dort and dort["art"] != "reserve":
        rat += f". Oder die Schularbeit bei {dort['wo']} eintragen"
    raise AuftragFehler(f"{t['wo']}: Die Schularbeit {'am' if t['termin'] else 'ab'} {_wtag(tag)} liegt nicht in der Zeit dieses "
                        f"Themas ({_spanne(erste.tag, letzte.tag)}). {rat}.")


def _arbeiten(themen: list[dict], verteilt: list, g: dict) -> list[dict]:
    """The planned tests in order of time. The day is known if it was given, or if the first allowed day from a date
    on was asked for and there is a timetable; otherwise only the week."""
    aus = []
    for t in themen:
        if not t["schularbeit"]:
            continue
        ab = t["termin_ab"]
        if t["termin"] or ab:
            _pruefe_termin(g, t, verteilt)
        if t["termin"]:
            aus.append({"thema": t, "tag": t["termin"], "fix": True, "stunde": None, "woche": None, "tage": [t["termin"]],
                        "sperre": _sperre(g, t["termin"])})
        else:
            def tage(s: Stunde) -> list[date]:
                """Days the lesson can stand for: its own, or any day of the week without a timetable."""
                alle = [s.tag] if g["exakt"] else [date.fromisoformat(d) for d in s.woche["schultage"]]
                return [d for d in alle if not ab or d >= ab]
            platz = [s for s in t["platz"] if tage(s)]
            erlaubt = [s for s in platz if any(not _sperre(g, d) for d in tage(s))]
            gut = [s for s in erlaubt if any(not _sperre(g, d) and not _vor_weihnachten(g, d) for d in tage(s))]
            s = (erlaubt or platz)[0] if ab else (gut or erlaubt or platz)[-1]
            in_woche = [s.tag] if ab and g["exakt"] else sorted(
                {u.tag for u in platz if u.woche is s.woche}) if g["exakt"] else tage(s)
            aus.append({"thema": t, "tag": s.tag, "fix": bool(ab and g["exakt"]), "stunde": s, "woche": s.woche,
                        "tage": [d for d in in_woche if not _sperre(g, d)] or in_woche,
                        "sperre": "" if erlaubt else _sperre(g, tage(s)[-1])})
        if aus[-1]["sperre"] and (nahe := _nahe_tage(g, t, aus[-1]["tag"])):
            aus[-1]["sperre"] += f" Mögliche Tage in der Nähe: {nahe}"
    aus.sort(key=lambda a: a["tag"])
    zaehlt = not g["ab"] or g["bisher"] is not None
    for nr, a in enumerate(aus, 1 + (g["bisher"] or 0)):
        a["name"] = f"{nr}. Schularbeit" if zaehlt else "Schularbeit"
        a["wann"] = f"am {_wtag(a['tag'])}" if a["fix"] else (
            f"in SW\u00a0{a['woche']['nr']} ({_spanne(a['tage'][0], a['tage'][-1])})")
    return aus


# --- hints ---------------------------------------------------------------------------------------------------

def _aufzaehlung(teile: list[str]) -> str:
    return teile[0] if len(teile) == 1 else f"{', '.join(teile[:-1])} und {teile[-1]}"


def _luecken(g: dict, bloecke: list[dict]) -> tuple[list[dict], list[dict]]:
    """Competences and binding application items that no topic or strand contains."""
    drin = g["erledigt"] | {i for t in bloecke for f in ("kompetenzen", "anwendungsbereiche") for i in t[f]}
    offen = [e for i, e in g["stoff"].eintraege.items() if i not in drin and e["pflicht"] in ("ja", "teils")]
    return [e for e in offen if e["art"] == "K"], [e for e in offen if e["art"] == "A"]


def _hinweise(g: dict, themen: list[dict], straenge: list[dict], verteilt: list,
              arbeiten: list[dict]) -> tuple[list[str], list[str]]:
    """(urgent hints for the first page, all others)."""
    eilig, aus, kalender = [], [], g["kalender"]
    if g["neuer_ahs_lehrplan"]:
        eilig.append(AHS_NEU)
    kompetenzen, inhalte = _luecken(g, themen + straenge)
    ende = _tag(date.fromisoformat(kalender["ende"]))
    luecken = eilig if not g["bis"] else aus
    if kompetenzen:
        luecken.append(("**Nicht eingeplante Kompetenzen:** " if not g["bis"] else f"**Nach dem {ende} noch offene "
                        "Kompetenzen:** ") + f"{_aufzaehlung([e['nr'] for e in kompetenzen])}. Wortlaut im Anhang."
                       + (" Darunter Geometrisches Zeichnen: Es gehört in der Mittelschule zu Mathematik, wenn es dort kein "
                          "eigenes Fach ist." if any(e["gz"] for e in kompetenzen) else ""))
    if inhalte:
        luecken.append(("**Nicht eingeplante verbindliche Anwendungsbereiche:** " if not g["bis"] else f"**Nach dem {ende} "
                        "noch offene verbindliche Anwendungsbereiche:** ") + f"{_nummern(inhalte)}. Wortlaut im Anhang.")
    eilig += [f"**{a['name']} bei {a['thema']['name']}, {a['wann']},** {a['sperre']}" for a in arbeiten if a["sperre"]]
    eilig += [f"**{a['name']} bei {a['thema']['name']}:** {_wtag(a['tage'][0])} ist ein einzelner Schultag zwischen freien Tagen "
              "und vielleicht schulautonom frei. Bitte prüfen." for a in arbeiten
              if not a["sperre"] and len(a["tage"]) == 1 and _einzelner_tag(g, a["tage"][0])]
    drin = {i for t in themen + straenge for i in t["kompetenzen"]}
    fertig = [e["nr"] for i, e in g["stoff"].eintraege.items() if i in g["erledigt"] - drin and e["art"] == "K"]
    if fertig:
        aus.append(f"**Schon behandelt und hier nicht wieder eingeplant:** {_aufzaehlung(fertig)}.")
    ohne = [t["wo"] for t in themen if t["art"] == "thema" and not t["kompetenzen"] + t["anwendungsbereiche"]]
    if ohne:
        aus.append(f"**Ohne amtlichen Bezug:** {_aufzaehlung(ohne)}.")
    if g["annahme"]:
        aus.append(g["annahme"])

    fach, n = g["fach"], len(arbeiten) + (g["bisher"] or 0)
    erlaubt = SCHULARBEITEN.get(fach) if g["art"] != "vs" or (g["klasse"] == 4 and fach != "SU") else None
    if erlaubt is None and arbeiten:
        aus.append("**Schularbeiten:** Der Lehrplan der Volksschule sieht sie nur auf der 4. Schulstufe in Deutsch und "
                   "Mathematik vor (Ausnahme: zweisprachig geführte Klassen).")
    elif erlaubt:
        rahmen = f"Der Lehrplan sieht {erlaubt[0]} bis {erlaubt[1]} im ganzen Schuljahr vor"
        if g["ab"] and g["bisher"] is None:
            aus.append(f"**Schularbeiten:** {n} im geplanten Zeitraum. {rahmen}; bitte die schon geschriebenen dazuzählen.")
        elif n > erlaubt[1] or (n < erlaubt[0] and not g["bis"]):
            aus.append(f"**Schularbeiten:** {n} " + (f"mit den {g['bisher']} schon geschriebenen" if g["bisher"] else "geplant")
                       + f". {rahmen}.")
    if erlaubt and g["art"] == "vs" and not g["bis"] and kalender["ab"] <= kalender["semester2"]:
        zweites = sum(a["tag"] >= date.fromisoformat(kalender["semester2"]) for a in arbeiten)
        if zweites < 2:
            aus.append(f"**Schularbeiten im 2. Semester:** {zweites} geplant, der Lehrplan verlangt mindestens zwei.")
    nah = [f"{a['thema']['name']} und {b['thema']['name']}" for a, b in zip(arbeiten, arbeiten[1:])
           if (b["tag"] - a["tag"]).days < ABSTAND_TAGE]
    if nah:
        aus.append(f"**Kurzer Abstand:** Zwischen den Schularbeiten bei {'; bei '.join(nah)} liegen weniger als "
                   f"{ABSTAND_TAGE // 7} Wochen (Faustregel dieses Projekts).")
    if arbeiten and (arbeiten[0]["tag"] - g["schultage"][0]).days < ANLAUF_TAGE:
        aus.append("**Frühe Schularbeit:** Die erste liegt in den ersten zwei Schulwochen (Faustregel dieses Projekts: "
                   "später).")
    for a in arbeiten:
        if a["fix"] and g["exakt"] and all(s.tag != a["tag"] for s in g["stunden"]):
            aus.append(f"**Schularbeit am {_wtag(a['tag'])}:** An diesem Tag hat das Fach laut Stundenplan keine Stunde.")
        if _vor_weihnachten(g, a["tag"]):
            aus.append(f"**Schularbeit bei {a['thema']['name']}** liegt in den letzten Tagen vor Weihnachten (Faustregel dieses "
                       "Projekts: früher).")

    ws = g["wochenstunden"]
    je_woche: dict[int, int] = {}
    for s in g["stunden"]:
        je_woche[s.woche["nr"]] = je_woche.get(s.woche["nr"], 0) + 1

    def ganze_woche(t: dict) -> bool:
        """At least one whole week of what the calendar leaves, or as many lessons as a normal week."""
        nrn = [s.woche["nr"] for s in t["platz"]]
        return len(nrn) >= ws or any(nrn.count(n) == je_woche[n] for n in set(nrn))
    lang = [t["wo"] for t in themen if t["art"] == "thema" and t["stunden"] > LANG_WOCHEN * ws]
    kurz = [t["wo"] for t in themen if t["art"] == "thema" and not ganze_woche(t)]
    if lang:
        aus.append(f"**Lange Blöcke:** {_aufzaehlung(lang)}: mehr als {LANG_WOCHEN} Wochen. Teilen macht den Plan "
                   "übersichtlicher (Faustregel dieses Projekts).")
    if kurz:
        aus.append(f"**Kurze Blöcke:** {_aufzaehlung(kurz)}: weniger als eine Woche.")
    frei = sum(len(s) for t, s in verteilt if t is None)
    if themen[-1]["rest"] and not themen[-1]["stunden"]:
        aus.append("**Reserve am Ende:** Dafür ist keine Stunde übrig.")
    luft = frei + sum(t["stunden"] for t in themen if t["art"] != "thema")
    if luft < RESERVE_ANTEIL * len(g["stunden"]):
        aus.append(f"**Wenig Luft:** Für Wiederholung und Reserve bleiben {luft} von {_std(len(g['stunden']))} (Faustregel "
                   "dieses Projekts: mindestens ein Zwanzigstel, besser ein Zehntel).")
    if frei:
        aus.append(f"**Nicht verplant:** {_std(frei)}.")
    semesterferien = next((f for f in kalender["ferien"] if f["name"].startswith("Semesterferien")), None)
    if g["bis"] and semesterferien and semesterferien["von"] > kalender["ende"]:
        aus.append(f"**Ende des Plans:** Danach beginnen am {_tag(date.fromisoformat(semesterferien['von']))} die Semesterferien. "
                   "Hat die Schule einen anderen Termin, ändert sich auch das Ende.")
    if g["art"] == "ahs" and not g["neuer_ahs_lehrplan"]:
        aus.append(AHS_WORTLAUT)
    return eilig, aus


# --- document ------------------------------------------------------------------------------------------------

def _schultage(woche: dict) -> str:
    return _spanne(date.fromisoformat(woche["schultage"][0]), date.fromisoformat(woche["schultage"][-1]))


def _nummern(eintraege: list[dict]) -> str:
    """A1–A4 und A7: runs of numbers are joined."""
    laeufe: list[list[int]] = []
    for n in sorted(int(e["nr"][1:]) for e in eintraege):
        if laeufe and laeufe[-1][-1] == n - 1:
            laeufe[-1].append(n)
        else:
            laeufe.append([n])
    art = eintraege[0]["nr"][0]
    return _aufzaehlung([teil for x in laeufe for teil in (
        [f"{art}{x[0]}–{art}{x[-1]}"] if len(x) > 2 else [f"{art}{n}" for n in x])])


def _zeitraum(stueck: list[Stunde], g: dict) -> str:
    """School weeks and dates. Without a timetable the day inside a shared week is only estimated."""
    alle, (s1, s2) = g["stunden"], (stueck[0], stueck[-1])
    w1, w2 = s1.woche, s2.woche
    if g["exakt"]:
        zeit = _spanne(s1.tag, s2.tag)
    else:
        geteilt = (s1.nr > 0 and alle[s1.nr - 1].woche is w1, s2.nr + 1 < len(alle) and alle[s2.nr + 1].woche is w2)
        von = f"ca.\u00a0{_tag(s1.tag)}" if geteilt[0] else _tag(date.fromisoformat(w1["schultage"][0]))
        bis = f"ca.\u00a0{_tag(s2.tag)}" if geteilt[1] else _tag(date.fromisoformat(w2["schultage"][-1]))
        zeit = von if von == bis else f"{von}\u00a0– {bis}"
    return f"**SW\u00a0{w1['nr']}" + (f"–{w2['nr']}" if w1 is not w2 else "") + f"**\n{zeit}"


def _pausen(g: dict) -> list[dict]:
    """Breaks with a row of their own: long ones, and every period of several days the teacher named.
    Overlapping ones are joined."""
    start, ende = (date.fromisoformat(g["kalender"][f]) for f in ("ab", "ende"))
    aus: list[dict] = []
    for f in sorted(g["ferien"], key=lambda f: (f["von"], -f["bis"].toordinal())):
        tage = (f["bis"] - f["von"]).days + 1
        if tage < (2 if f["grundlage"] == "lehrkraft" else FERIEN_AB_TAGEN) or not start < f["bis"] or f["von"] >= ende:
            continue
        if aus and f["von"] <= aus[-1]["bis"]:
            if f["bis"] > aus[-1]["bis"] or f["grundlage"] == "lehrkraft":
                aus[-1]["name"] += f", {f['name']}"
            aus[-1]["bis"] = max(aus[-1]["bis"], f["bis"])
        else:
            aus.append({"name": f["name"], "von": f["von"], "bis": f["bis"]})
    return aus


def _stuecke(stunden: list[Stunde], grenzen: list[date]) -> list[list[Stunde]]:
    """Cut a topic where a break lies inside it."""
    aus: list[list[Stunde]] = []
    for s in stunden:
        neu = not aus or any(aus[-1][-1].tag < d <= s.tag for d in grenzen)
        aus.append([s]) if neu else aus[-1].append(s)
    return aus


def _wortlaut_orte(themen: list[dict], straenge: list[dict]) -> dict[str, dict]:
    """Where the overview prints the wording of each competence: at its first place in reading order."""
    aus: dict[str, dict] = {}
    for b in straenge + themen:
        for k in b["kompetenzen"]:
            aus.setdefault(k, b)
    return aus


def _auszug(ident: str, stoff: Lehrstoff) -> str:
    """The beginning of the official wording, long enough to tell the competences of the class apart."""
    alle = {i: _ohne_satzanfang(e["volltext"]) for i, e in stoff.eintraege.items() if e["art"] == "K"}
    text = alle[ident]
    for laenge in range(AUSZUG, len(text), 20):
        kurz = text[:laenge + 1].rsplit(" ", 1)[0]
        if len(text) - len(kurz) > AUSZUG // 3 and not any(t.startswith(kurz) for i, t in alle.items() if i != ident):
            return kurz.rstrip(" ,;.:(–") + "\u00a0…"
    return text


def _kompetenzen(block: dict, orte: dict[str, dict], stoff: Lehrstoff) -> str:
    aus = []
    for i in block["kompetenzen"]:
        nr, ort, text = stoff.eintraege[i]["nr"], orte[i], _ohne_satzanfang(stoff.eintraege[i]["volltext"])
        if ort is not block and (kurz := _auszug(i, stoff)) != text:
            text = f"{kurz} (ganz bei {ort['name']})"
        aus.append(f"**{nr}** {text}")
    return "\n".join(aus)


def _ohne_satzanfang(volltext: str) -> str:
    """The official wording without exactly the opening words; conditions and levels stay."""
    return volltext[len(SATZANFANG):].lstrip(" ,") if volltext.startswith(SATZANFANG) else volltext


def _inhalte(block: dict, stoff: Lehrstoff) -> list[str]:
    items = [stoff.eintraege[a] for a in block["anwendungsbereiche"]]
    if not items:
        return block["inhalte"]
    # short items in full, the others by number: a cut in the middle of a phrase helps nobody
    ganz = [e for e in items if stoff.shard != "SEK1.M" and len(e["text"]) <= KURZTEXT]
    rest = [e for e in items if e not in ganz]
    return (block["inhalte"] + [f"**{e['nr']}** {e['text'].rstrip(' ;.,')}" for e in ganz]
            + ([f"{'Anwendungsbereich' if len(rest) == 1 else 'Anwendungsbereiche'} {_nummern(rest)}"] if rest else []))


def _uebersicht(g: dict, themen: list[dict], straenge: list[dict], verteilt: list, arbeiten: list[dict]) -> list[dict]:
    """Strands, then one table per semester: rows in order of time, breaks as rows of their own."""
    stoff, pausen, orte = g["stoff"], _pausen(g), _wortlaut_orte(themen, straenge)
    semester2 = date.fromisoformat(g["kalender"]["semester2"])
    grenzen = [p["von"] for p in pausen] + [semester2]
    zeilen: list[tuple[date, list, bool]] = []   # day, cells, is it a break row?
    belegt: list[tuple[int, int]] = []
    for thema, stunden in verteilt:
        stuecke = _stuecke(stunden, grenzen)
        haupt = 0   # the piece that carries the contents
        if thema:
            groesste = max(range(len(stuecke)), key=lambda i: (len(stuecke[i]), -i))
            haupt = groesste if len(stuecke[0]) * 2 < len(stuecke[groesste]) else 0
        for nr, stueck in enumerate(stuecke):
            belegt.append((stueck[0].woche["nr"], stueck[-1].woche["nr"]))
            zeit, n = _zeitraum(stueck, g), str(len(stueck))
            if thema is None:
                zeilen.append((stueck[0].tag, [zeit, n, "*nicht verplant*", "", "", ""], False))
                continue
            titel = (f"{thema['nr']}. " if thema["nr"] else "") + thema["titel"]
            wort = ARTEN[thema["art"]]
            if wort and wort.lower() not in thema["titel"].lower():
                titel = f"{wort}: {titel}"
            titel = f"**{titel}**" if nr == haupt else f"{titel} *({'Beginn' if nr < haupt else 'Fortsetzung'})*"
            zeile = [zeit, n, titel, "", "", ""]
            if nr == haupt:
                zeile[3:] = [_kompetenzen(thema, orte, stoff), _inhalte(thema, stoff), ""]
            else:
                zeile[4] = "Einstieg; Inhalte in der nächsten Zeile dieses Themas" if nr < haupt else "Inhalte wie oben"
            a = next((a for a in arbeiten if a["thema"] is thema), None)
            if nr == (_stueck_von(a, stuecke, g) if a else haupt):   # a note mostly concerns the test
                zeile[5] = "\n".join(filter(None, (a and f"**{a['name']}** {a['wann']}", thema["notiz"])))
            zeilen.append((stueck[0].tag, zeile, False))
    zeilen += [(p["von"], [f"**{p['name']}**, {_spanne(p['von'], p['bis'])}", *[""] * 5], True) for p in pausen]
    # a week that has school days but no lesson would otherwise vanish without a word
    grund = "laut Stundenplan keine Stunde" if g["exakt"] else "nur wenige Schultage, rechnerisch keine Stunde"
    for w in g["kalender"]["wochen"]:
        if not any(a <= w["nr"] <= b for a, b in belegt):
            zeilen.append((date.fromisoformat(w["schultage"][0]), [f"SW\u00a0{w['nr']}, {_schultage(w)}: {grund}", *[""] * 5],
                           True))
    zeilen.sort(key=lambda z: (z[0], not z[2]))

    letzte = "Schularbeit, Notizen" if arbeiten else "Notizen"
    amtlich = "Kompetenzen (amtlich)" if not g["neuer_ahs_lehrplan"] else "Kompetenzen (Wortlaut Mittelschule)"
    aus = []
    if straenge:
        aus.append({"heading": "Das ganze Jahr" if not (g["ab"] or g["bis"]) else "Den ganzen Zeitraum", "blocks": [
            {"type": "paragraph", "text": "Läuft neben den Themen. Die Zeit dafür steckt in den Stunden der Themen, es kommt "
                                          "keine dazu."},
            {"type": "table", "headers": ["Bereich", amtlich, "Inhalte", "Notizen"], "kompakt": True,
             "breiten": [18, 40, 25, 17] if any(s["notiz"] for s in straenge) else [18, 46, 28, 8],
             "rows": [[f"**{s['titel']}**", _kompetenzen(s, orte, stoff), _inhalte(s, stoff), s["notiz"]]
                      for s in straenge], "abbildungen": _bilder(stoff.eintraege.values())}]})
    for nr, teil in ((1, [z for z in zeilen if z[0] < semester2]), (2, [z for z in zeilen if z[0] >= semester2])):
        if all(z[2] for z in teil):
            continue
        aus.append({"heading": f"{nr}. Semester ({_std(sum(int(z[1][1] or 0) for z in teil))})", "blocks": [
            {"type": "table", "headers": ["Zeitraum", "Std.", "Thema", amtlich, "Inhalte", letzte],
             "rows": [z[1] for z in teil], "zwischenzeilen": [i for i, z in enumerate(teil) if z[2]], "kompakt": True,
             "breiten": [13, 4, 16, 30, 20, 17] if any(z[1][5] for z in zeilen) else [13, 4, 17, 36, 22, 8],
             "abbildungen": _bilder(stoff.eintraege.values())}]})
    return aus


def _stueck_von(a: dict, stuecke: list[list[Stunde]], g: dict) -> int:
    """Index of the piece in which the test lies."""
    if a["stunde"]:
        return next(i for i, st in enumerate(stuecke) if a["stunde"] in st)
    beginn = [st[0].tag if g["exakt"] else date.fromisoformat(st[0].woche["montag"]) for st in stuecke]
    return max([i for i, d in enumerate(beginn) if d <= a["tag"]], default=0)


def _bilder(eintraege) -> list[dict]:
    aus = {b["token"]: b for e in eintraege for b in e["abbildungen"]}
    return list(aus.values())


def _anhang(g: dict, themen: list[dict], straenge: list[dict]) -> dict:
    """Every official entry with its full wording and where it is planned."""
    stoff, zeilen, kopfzeilen = g["stoff"], [], []
    offen = {"ja": "**nicht eingeplant**", "teils": "**nicht eingeplant** („allenfalls“ gilt nur für einen Teil)",
             "nein": "nicht eingeplant (nicht verbindlich)", "offen": "nicht eingeplant",
             "gz": "nur, wenn Geometrisches Zeichnen integriert unterrichtet wird",
             "gz_fach": "Geometrisches Zeichnen ist ein eigenes Fach (laut Angabe)"}
    for name, ids in stoff.gruppen:
        if not ids:
            continue
        kopfzeilen.append(len(zeilen))
        zeilen.append([f"**{name}**", "", ""])
        for i in ids:
            e = stoff.eintraege[i]
            drin = [t for t in themen + straenge if i in t["kompetenzen"] + t["anwendungsbereiche"]]
            nummern = [str(t["nr"]) for t in drin if t["art"] == "thema"]
            stand = ["schon behandelt (laut Angabe)"] if i in g["erledigt"] else []
            if nummern:
                stand.append(f"{'Thema' if len(nummern) == 1 else 'Themen'} {', '.join(nummern)}")
            if any(t["art"] == "strang" for t in drin):
                stand.append("ganzjährig")
            if any(t["art"] == "wiederholung" for t in drin):
                stand.append("Wiederholung")
            zeilen.append([f"**{e['nr']}**" if e["art"] == "K" else e["nr"], e["volltext"],
                           "; ".join(stand) or offen[e["pflicht"]]])
    q = stoff.quelle
    bilder, neu = _bilder(stoff.eintraege.values()), g["neuer_ahs_lehrplan"]
    satz = stoff.satz if not neu else stoff.satz.replace("laut Lehrplan", "laut Lehrplan der Mittelschulen")
    return {"heading": f"Anhang: {'Wortlaut aus dem Lehrplan der Mittelschulen' if neu else 'amtlicher Wortlaut'} und wo er "
                       "eingeplant ist", "blocks": [
        {"type": "paragraph", "text": f"K = Kompetenz, A = Anwendungsbereich. {satz} Wortlaut und Zeichensetzung wie im "
                                      "RIS." + (" Formeln sind Bilder aus dem RIS und dort teils am Rand abgeschnitten."
                                                if bilder else "")},
        {"type": "table", "headers": ["Nr.", "Wortlaut (Mittelschule)" if neu else "Amtlicher Wortlaut", "Eingeplant in"], "rows": zeilen, "kompakt": True,
         "zwischenzeilen": kopfzeilen, "breiten": [6, 72, 22], "abbildungen": bilder,
         "unterzeile": f"Quelle: {q['kurztitel']}, {q['teil']}, {q['kundmachung']} (NOR: {q['nor']}; Stand: "
                       f"{_tag(date.fromisoformat(q['stand']), True)})" + (
                           ". Nicht der neue Lehrplan der AHS (NOR40281732)." if neu else "")}]}


def _freie_tage(kalender: dict) -> list[list[str]]:
    zeilen = [(f["von"], [f["name"], _spanne(date.fromisoformat(f["von"]), date.fromisoformat(f["bis"])),
                          GRUNDLAGEN[f["grundlage"]]]) for f in kalender["ferien"]]
    drin = [(f["von"], f["bis"]) for f in kalender["ferien"]]
    einzeln = {f["datum"]: f["name"] for w in kalender["wochen"] for f in w["frei"]
               if not any(v <= f["datum"] <= b for v, b in drin)}
    zeilen += [(d, [name, _tag(date.fromisoformat(d)), GRUNDLAGEN["gesetz"]]) for d, name in einzeln.items()]
    return [z for _, z in sorted(zeilen, key=lambda z: z[0])]


def _plane(auftrag: dict) -> tuple[dict, list[dict], list[dict], list, list[dict]]:
    g = _lies(auftrag)
    themen, straenge = _themen(auftrag, g["stoff"]), _straenge(auftrag, g["stoff"])
    verteilt = _verteile(themen, g)
    return g, themen, straenge, verteilt, _arbeiten(themen, verteilt, g)


def build(auftrag: dict) -> tuple[dict, list[str]]:
    """The material source and the hints for the teacher; raises :class:`AuftragFehler`."""
    return _dokument(auftrag, *_plane(auftrag))


def _dokument(auftrag: dict, g: dict, themen: list, straenge: list, verteilt: list, arbeiten: list) -> tuple[dict, list[str]]:
    eilig, weitere = _hinweise(g, themen, straenge, verteilt, arbeiten)
    kalender = g["kalender"]
    vs, k = g["art"] == "vs", g["klasse"]
    klasse = f"{k}. Klasse ({k}. Schulstufe)" if vs else f"{k}. Klasse"
    form = AHS_FORMEN.get(auftrag.get("ahs_form"), SCHULARTEN[g["art"]])
    beginn, ende = date.fromisoformat(kalender["ab"]), date.fromisoformat(kalender["ende"])
    luft = {a: sum(t["stunden"] for t in themen if t["art"] == a) for a in ARTEN}
    frei = len(g["stunden"]) - sum(luft.values())
    davon = [f"{n} {was}" for n, was in ((luft["wiederholung"], "Wiederholung"), (luft["reserve"], "Reserve"),
                                         (frei, "nicht verplant")) if n]
    blick = [{"type": "paragraph", "text":
              f"{kalender['land_name']}, {_tag(beginn, True)} bis {_tag(ende, True)}: {_std(len(g['stunden']))} "
              f"({g['wochenstunden']} je Woche)" + (f", davon {_aufzaehlung(davon)}" if davon else "") + "."
              + (f"\n**Schon behandelt (laut Angabe):** {_behandelt(g)}." if g["erledigt"] else "")}]
    if eilig:
        blick.append({"type": "list", "label": "Zuerst prüfen", "items": eilig})
    blick.append({"type": "paragraph", "text":
                  f"**K** = Kompetenz, {'Wortlaut der Mittelschule' if g['neuer_ahs_lehrplan'] else 'amtlich'}, hier ohne „Die "
                  "Schülerinnen und Schüler können“" + (
                      "; **A** = Anwendungsbereich" if any(e["art"] == "A" for e in g["stoff"].eintraege.values()) else "")
                  + " (voller Wortlaut im Anhang). Alles andere ist ein Vorschlag."})
    uebersicht = _uebersicht(g, themen, straenge, verteilt, arbeiten)
    geteilt = any("ca.\u00a0" in z[0] for u in uebersicht for b in u["blocks"] for z in b.get("rows", []))
    knapp = [str(w["nr"]) for w in kalender["wochen"] if not g["exakt"] and g["wochenstunden"] > 2
             and sum(s.woche is w for s in g["stunden"]) < 2]
    notizen = [REIHENFOLGE, *weitere,
               "**Stunden je Woche:** " + (
                   "nach Stundenplan gerechnet." if g["exakt"] else
                   "in Wochen mit freien Tagen anteilig gekürzt und über das Jahr abgerundet." + (
                       " „ca.“ steht, wo ein Thema mitten in der Woche wechselt; genau wird es mit dem Stundenplan."
                       if geteilt else "") + (
                       f" Wenige Schultage: In SW\u00a0{_aufzaehlung(knapp)} ist deshalb keine oder nur eine Stunde gerechnet."
                       if knapp else ""))]
    if arbeiten:
        notizen.append(
            "**Schularbeitstermine** legt die Lehrkraft mit Zustimmung der Schulleitung fest. Ausgeschlossen sind neuer Stoff "
            "aus den letzten beiden Stunden davor und in der Regel der Tag nach mindestens drei schulfreien Tagen oder nach "
            "einer mehrtägigen Schulveranstaltung (§ 7 Abs. 5 bis 7 Leistungsbeurteilungsverordnung).")
    notizen.append("**Ändern in Word:** Nummern, Zeiträume und Verweise wie „ganz bei Thema 3“ passen sich dort nicht an.")
    termine = [{"type": "table", "headers": ["Frei", "Datum", "Grundlage"], "rows": _freie_tage(kalender), "kompakt": True,
                "breiten": [35, 20, 45]}]
    if kalender["hinweise"]:
        termine.append({"type": "list", "label": "Zu beachten", "items": list(kalender["hinweise"])})
    sections = [{"heading": "Auf einen Blick", "blocks": blick},
                *uebersicht,
                {"heading": "Hinweise zum Plan", "blocks": [{"type": "list", "items": notizen}]},
                _anhang(g, themen, straenge),
                {"heading": "Verwendete Termine", "blocks": termine}]
    leer = "\u00a0" + "_" * 20
    meta = "    ".join(f"{name}:{chr(160) + _nb(auftrag.get(feld, '')) if auftrag.get(feld, '').strip() else leer}"
                       for name, feld in (("Schule", "schule"), ("Klasse", "klasse_name"), ("Lehrkraft", "lehrkraft")))
    titel = f"Jahresplanung {FAECHER[g['fach']]} {kalender['schuljahr']}"
    if g["ab"] or g["bis"]:
        titel = f"Planung {FAECHER[g['fach']]} {kalender['schuljahr']}, {_tag(beginn)} bis {_tag(ende, True)}"
    quelle = {"shared": {"grade": f"{k}. {'Schulstufe' if vs else 'Klasse'}", "subject": FAECHER[g["fach"]]}, "documents": [
        {"id": "jahresplanung", "audience": "teacher", "format": "quer", "eyebrow": f"{klasse} · {form}",
         "title": titel, "meta": meta, "sections": sections}]}
    return quelle, eilig + weitere


def _behandelt(g: dict) -> str:
    eintraege = [e for i, e in g["stoff"].eintraege.items() if i in g["erledigt"]]
    return "; ".join(filter(None, (
        ", ".join(f"{e['nr']} {e['bereich'].split(' (')[0]}" for e in eintraege if e["art"] == "K"),
        _nummern(items) if (items := [e for e in eintraege if e["art"] == "A"]) else "")))


def kurzuebersicht(g: dict, verteilt: list, arbeiten: list[dict]) -> str:
    """What the order turned into, as plain text: to check dates without rendering."""
    zeilen = [("Thema", "SW", "Zeit", "Std.", "Schularbeit")]
    for t, st in verteilt:
        a = next((a for a in arbeiten if a["thema"] is t), None) if t else None
        w1, w2 = st[0].woche["nr"], st[-1].woche["nr"]
        name = "(nicht verplant)" if t is None else (f"{t['nr']}. " if t["nr"] else "") + t["titel"]
        zeilen.append((name if len(name) <= 45 else name[:44] + "…", f"{w1}–{w2}" if w1 != w2 else str(w1),
                       _zeitraum(st, g).split("\n")[1], str(len(st)), a["wann"] if a else ""))
    breite = [max(len(z[i]) for z in zeilen) for i in range(4)]
    return "\n".join("  ".join([*(z[i].ljust(breite[i]) for i in range(4)), z[4]]).rstrip()
                     for z in zeilen).replace("\u00a0", " ")


# --- overview for choosing topics ----------------------------------------------------------------------------

def geruest(auftrag: dict) -> str:
    """What there is to plan: wording with IDs, lessons, calendar. Topics in the order are ignored."""
    g = _lies(auftrag)
    kalender, stoff = g["kalender"], g["stoff"]
    status = {"ja": "", "teils": " [Teil mit „allenfalls“ nicht verbindlich]", "nein": " [nicht verbindlich]",
              "offen": "", "gz": " [nur bei integriertem Geometrischem Zeichnen]", "gz_fach": " [eigenes Fach, hier nicht nötig]"}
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
            gz = " [Geometrisches Zeichnen: entfällt mit „gz_eigenes_fach“]" if e["gz"] and e["pflicht"] == "ja" else ""
            aus.append(f"{'' if e['art'] == 'K' else '  '}{e['nr']} {i}{status[e['pflicht']]}{gz}{schon}: {text}")
    aus += ["", "## Schulwochen (Schultage, Stunden, Stunden bis dahin)"]
    summe = 0
    for w in kalender["wochen"]:
        n = sum(s.woche is w for s in g["stunden"])
        summe += n
        aus.append(f"SW {w['nr']}: {_schultage(w)}, {n}, gesamt {summe}")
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
        plan = _plane(auftrag)
        quelle, hinweise = _dokument(auftrag, *plan)
        Path(args.output).write_text(json.dumps(quelle, ensure_ascii=False, indent=1), encoding="utf-8")
    except AuftragFehler as exc:
        print(f"Fehler: {exc}".replace("\u00a0", " "), file=sys.stderr)
        return 2
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Fehler: Auftrag konnte nicht verarbeitet werden: {exc}", file=sys.stderr)
        return 2
    print(kurzuebersicht(plan[0], plan[3], plan[4]))
    for h in hinweise:
        print(f"Hinweis: {h.replace('**', '')}".replace("\u00a0", " "), file=sys.stderr)
    print(args.output)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
