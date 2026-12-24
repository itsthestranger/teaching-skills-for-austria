"""Year plan: lessons are never overstated, official wording is untouched, gaps are named."""
from __future__ import annotations

import copy
import json
import random
import re
import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin/scripts"))
import jahresplan as jp  # noqa: E402
import kompetenz as K  # noqa: E402
import pruefe_aufgaben  # noqa: E402
import pruefe_verankerung  # noqa: E402
from uebungen import AuftragFehler  # noqa: E402


def a(von: int, bis: int) -> list[str]:
    return [f"A{i}" for i in range(von, bis + 1)]


MATHE = {
    "schulart": "ms", "klasse": 2, "fach": "M", "land": "Wien", "schuljahr": "2027/28",
    "schule": "Mittelschule Musterdorf", "klasse_name": "2b",
    "stundenplan": {"Mo": 1, "Di": 1, "Do": 1, "Fr": 1}, "frei": [{"von": "2028-05-26", "name": "schulautonom frei"}],
    "themen": [
        {"titel": "Wiederholung: Rechnen mit Dezimalzahlen", "art": "wiederholung", "stunden": 8, "kompetenzen": ["K3"],
         "anwendungsbereiche": ["A12"], "inhalte": ["Grundrechnungsarten", "Überschlagen", "Rechteck und Quader"]},
        {"titel": "Teiler und Vielfache", "stunden": 12, "kompetenzen": ["K1"], "anwendungsbereiche": a(1, 4),
         "inhalte": ["Teiler, Vielfache, Primzahlen", "Teilbarkeitsregeln", "ggT und kgV"], "schularbeit": True},
        {"titel": "Brüche darstellen und vergleichen", "stunden": 14, "kompetenzen": ["K2"],
         "anwendungsbereiche": a(5, 8), "inhalte": ["Erweitern und Kürzen", "Bruch, Dezimalzahl, Prozent",
                                                   "Brüche ordnen"]},
        {"titel": "Rechnen mit Brüchen", "stunden": 20, "kompetenzen": ["K3"], "anwendungsbereiche": a(13, 19),
         "inhalte": ["Addieren und Subtrahieren", "Multiplizieren und Dividieren", "Rechenregeln", "Sachaufgaben"],
         "schularbeit": True, "notiz": "Bruchstreifen bereitlegen"},
        {"titel": "Winkel, Koordinaten und Symmetrie", "stunden": 14, "kompetenzen": ["K7", "K8"],
         "anwendungsbereiche": a(31, 38), "inhalte": ["Koordinatensystem", "Winkelpaare", "Strecken- und "
                                                      "Winkelsymmetrale", "kongruente Figuren"]},
        {"titel": "Ganze Zahlen", "stunden": 8, "anwendungsbereiche": ["A9", "A10", "A11", "A20"],
         "inhalte": ["Zahlengerade", "Temperaturen und Kontostände"], "schularbeit": {"datum": "2028-02-15"}},
        {"titel": "Gleichungen", "stunden": 12, "kompetenzen": ["K5", "K6"], "anwendungsbereiche": ["A24", "A25", "A27",
                                                                                                   "A28", "A30"],
         "inhalte": ["Texte in Gleichungen übersetzen", "Umkehren von Rechenoperationen"]},
        {"titel": "Dreiecke und Vierecke", "stunden": 18, "kompetenzen": ["K9"], "anwendungsbereiche": a(39, 43),
         "inhalte": ["Winkelsumme", "Konstruieren", "Flächeninhalt"], "schularbeit": True},
        {"titel": "Proportionalität und Prozent", "stunden": 16, "kompetenzen": ["K4", "K5", "K6"],
         "anwendungsbereiche": ["A21", "A22", "A23", "A26", "A29"],
         "inhalte": ["direkt und indirekt proportional", "Prozentrechnung im Alltag", "Formeln"], "schularbeit": True},
        {"titel": "Daten", "stunden": 8, "kompetenzen": ["K10"], "anwendungsbereiche": a(46, 50),
         "inhalte": ["relative Häufigkeit", "Diagramme lesen und zeichnen"]},
        {"titel": "Reserve", "art": "reserve", "stunden": 14}]}

SACHUNTERRICHT = {
    "schulart": "vs", "klasse": 3, "fach": "SU", "land": "NÖ", "schuljahr": "2027/28",
    "themen": [
        {"titel": "Zusammen in der Klasse", "stunden": 9, "kompetenzen": ["AT.LP23.PRIM.SU.SOZIALWISS.SCH3.01"],
         "anwendungsbereiche": ["A2"], "inhalte": ["Regeln vereinbaren", "Kinderrechte"]},
        {"titel": "Unsere Gemeinde", "stunden": 12, "kompetenzen": ["AT.LP23.PRIM.SU.SOZIALWISS.SCH3.02",
                                                                 "AT.LP23.PRIM.SU.GEOGRAFIE.SCH3.01"],
         "anwendungsbereiche": ["A3", "A5"], "inhalte": ["Gemeindeamt", "Ortsplan lesen"], "notiz": "Lehrausgang"},
        {"titel": "Früher und heute", "stunden": 12, "kompetenzen": ["AT.LP23.PRIM.SU.HISTORISCH.SCH3.01",
                                                                  "AT.LP23.PRIM.SU.HISTORISCH.SCH3.02"],
         "anwendungsbereiche": ["A4", "A6"], "inhalte": ["Zeitleiste", "Leben der Großeltern"]},
        {"titel": "Wetter und Klima", "stunden": 12, "kompetenzen": ["AT.LP23.PRIM.SU.NATURWISS.SCH3.01"],
         "anwendungsbereiche": ["A8"], "inhalte": ["Wetter beobachten", "Wasserkreislauf"]},
        {"titel": "Strom und Magnete", "stunden": 12, "kompetenzen": ["AT.LP23.PRIM.SU.TECHNIK.SCH3.01",
                                                                   "AT.LP23.PRIM.SU.TECHNIK.SCH3.02"],
         "anwendungsbereiche": ["A10"], "inhalte": ["Stromkreis bauen", "Magnetspiel"]},
        {"titel": "Stoffe verändern sich", "stunden": 9, "kompetenzen": ["AT.LP23.PRIM.SU.NATURWISS.SCH3.02"],
         "anwendungsbereiche": ["A9"], "inhalte": ["Lösen, Mischen, Trennen", "Versuche protokollieren"]},
        {"titel": "Pflanzen und Tiere im Frühling", "stunden": 12, "anwendungsbereiche": ["A1"],
         "inhalte": ["Vom Samen zur Pflanze"], "beginn": "2028-03-20"},
        {"titel": "Vom Bauernhof in den Supermarkt", "stunden": 12, "kompetenzen": ["AT.LP23.PRIM.SU.WIRTSCHAFT.SCH3.01",
                                                                                 "AT.LP23.PRIM.SU.WIRTSCHAFT.SCH3.02"],
         "anwendungsbereiche": ["A7"], "inhalte": ["Der Weg der Milch", "Einkaufen und Werbung"]},
        {"titel": "Unterwegs mit Bus und Bahn", "stunden": 6, "kompetenzen": ["AT.LP23.PRIM.SU.GEOGRAFIE.SCH3.02"],
         "inhalte": ["Fahrplan lesen", "Verkehrsmittel vergleichen"]},
        {"titel": "Wiederholung und Reserve", "art": "reserve", "stunden": 6}]}


def kurz(schulart, klasse, fach, **kw) -> dict:
    """An order that plans everything there is, two competences per topic."""
    order = {"schulart": schulart, "klasse": klasse, "fach": fach, "land": "Tirol", "schuljahr": "2026/27", **kw}
    stoff = jp._lies(order)["stoff"]
    ks = [e["nr"] for e in stoff.eintraege.values() if e["art"] == "K"]
    items = [e["nr"] for e in stoff.eintraege.values() if e["art"] == "A"]
    order["themen"] = [{"titel": f"Block {i // 2 + 1}", "stunden": 12, "kompetenzen": ks[i:i + 2],
                        "anwendungsbereiche": items[i // 2::(len(ks) + 1) // 2], "schularbeit": i in (0, 2, 4, 6)}
                       for i in range(0, len(ks), 2)]
    order["themen"].append({"titel": "Reserve", "art": "reserve", "stunden": 10})
    return order


ALLE = {"SEK1.M": MATHE, "PRIM.SU": SACHUNTERRICHT, "SEK1.D": kurz("ms", 1, "D"), "SEK1.E": kurz("ahs", 4, "E"),
        "PRIM.D": kurz("vs", 4, "D"), "PRIM.M": kurz("vs", 4, "M")}


def order(basis=MATHE, **kw) -> dict:
    neu = copy.deepcopy(basis)
    for k, v in kw.items():
        neu.pop(k, None) if v is None else neu.__setitem__(k, v)
    return neu


def dok(quelle: dict) -> dict:
    return quelle["documents"][0]


PLAN = ("1. Semester", "2. Semester")
ANHANG = "Anhang"


def tabellen(quelle: dict, anfang) -> list[list[str]]:
    return [z for s in dok(quelle)["sections"] if s["heading"].startswith(anfang)
            for b in s["blocks"] if b["type"] == "table" for z in b["rows"]]


def text(node) -> str:
    return json.dumps(node, ensure_ascii=False)


@pytest.mark.parametrize("shard", sorted(ALLE))
def test_official_wording_is_byte_identical_and_complete(shard):
    quelle, _ = jp.build(order(ALLE[shard]))
    stufe = ("SCH" if shard.startswith("PRIM") else "K") + str(ALLE[shard]["klasse"])
    zellen = [z[1] for z in tabellen(quelle, ANHANG)]
    ks = K.finde_kompetenz(shard, stufe=stufe)
    items = {i["id"]: i["text"] for k in ks for i in K.finde_anwendungsbereiche(k["id"])}
    assert all(zellen.count(K.voller_wortlaut(k)) == 1 for k in ks)
    assert all(t in zellen for t in items.values())
    alle = text(tabellen(quelle, PLAN))
    drin = {jp._lies(order(ALLE[shard]))["stoff"].finde(i, "K", "") for t in ALLE[shard]["themen"]
            for i in t.get("kompetenzen", [])}
    assert len(drin) >= len(ks) - 1
    for k in ks:
        kurz = K.voller_wortlaut(k).removeprefix("Die Schülerinnen und Schüler können").lstrip(" ,")
        assert k["bereich_slug"] == "GZINTEGRATIV" or alle.count(json.dumps(kurz, ensure_ascii=False)[1:-1]) == 1
    assert ks[0]["provenienz"]["nor"] in text(quelle)
    assert not pruefe_aufgaben.pruefe_daten(quelle)
    assert [v.regel for v in pruefe_verankerung.pruefe_daten(quelle)] == [pruefe_verankerung.REGEL_KEIN_ANKER]


@pytest.mark.parametrize("fach,klassen,band", [("M", 4, "PRIM"), ("D", 4, "PRIM"), ("SU", 4, "PRIM"),
                                               ("M", 4, "SEK1"), ("D", 4, "SEK1"), ("E", 4, "SEK1")])
def test_every_application_item_of_the_dataset_is_offered(fach, klassen, band):
    """Also those of areas without a competence, and no markdown sign that would change the wording."""
    bindung = jp.Lehrstoff._bindung(f"{band}.{fach}")
    alle = {i["id"] for datei in K._shard_verzeichnis(f"{band}.{fach}").glob("*.json")
            if datei.name != "index.json"
            for i in K._anwendungsbereiche_aus_teil(json.loads(datei.read_text(encoding="utf-8")))
            if i["art"] == "praezisierung"}
    gefunden = set()
    for n in range(1, klassen + 1):
        stoff = jp.Lehrstoff(f"{band}.{fach}", ("SCH" if band == "PRIM" else "K") + str(n))
        gefunden |= {i for i, e in stoff.eintraege.items() if e["art"] == "A"}
        assert not [e["id"] for e in stoff.eintraege.values() if re.search(r"[*_\\]|⟦(?!ABB)", e["volltext"])]
    assert gefunden == alle and (bool(alle) == (bindung in ("kompetenz", "bereich", "stufe")))


@pytest.mark.parametrize("shard", sorted(ALLE))
def test_hours_in_the_overview_add_up(shard):
    quelle, _ = jp.build(order(ALLE[shard]))
    g = jp._lies(order(ALLE[shard]))
    assert sum(int(z[1] or 0) for z in tabellen(quelle, PLAN)) == len(g["stunden"])


@pytest.mark.parametrize("n", range(1, 13))
def test_lessons_without_timetable_are_never_overstated(n):
    g = jp._lies(order(stundenplan=None, wochenstunden=n))
    tage = 0
    for w in g["kalender"]["wochen"]:
        tage += len(w["schultage"])
        bisher = sum(s.woche["nr"] <= w["nr"] for s in g["stunden"])
        assert bisher <= tage * n / 5 < bisher + 1
    voll = [w for w in g["kalender"]["wochen"] if len(w["schultage"]) == 5]
    assert {sum(s.woche is w for s in g["stunden"]) for w in voll} == {n}


def test_with_a_timetable_only_real_days_count():
    g = jp._lies(order())
    tage = [t for w in g["kalender"]["wochen"] for t in w["schultage"]]
    assert len(g["stunden"]) == sum(date.fromisoformat(t).weekday() in (0, 1, 3, 4) for t in tage)
    assert "2028-05-26" not in {s.tag.isoformat() for s in g["stunden"]}


def pausen(quelle: dict) -> list[str]:
    return [b["rows"][i][0] for s in dok(quelle)["sections"] if s["heading"].startswith(PLAN)
            for b in s["blocks"] for i in b["zwischenzeilen"]]


def test_breaks_are_rows_in_order_and_cut_a_topic():
    quelle, _ = jp.build(order())
    zeilen = tabellen(quelle, PLAN)
    assert [n.split("**")[1].split()[0] for n in pausen(quelle)] == ["Herbstferien", "Weihnachtsferien",
                                                                     "Semesterferien", "Osterferien"]
    assert not any(any(z[1:]) for z in zeilen if z[0] in pausen(quelle))
    i = next(i for i, z in enumerate(zeilen) if "Weihnachtsferien" in z[0])
    assert zeilen[i - 1][2] == "4. Winkel, Koordinaten und Symmetrie *(Beginn)*" and not zeilen[i - 1][3]
    assert zeilen[i + 1][2] == "**4. Winkel, Koordinaten und Symmetrie**" and zeilen[i + 1][3], "contents in the long piece"
    koepfe = [s["heading"] for s in dok(quelle)["sections"]]
    assert koepfe[0] == "Auf einen Blick" and koepfe[1].startswith("1. Sem") and koepfe[2].startswith("2. Sem")
    assert koepfe[3::2] == ["Hinweise zum Plan", "Verwendete Termine"] and koepfe[4].startswith(ANHANG)


def test_wording_stands_once_at_its_first_place():
    zeilen = tabellen(jp.build(order())[0], PLAN)
    assert text(zeilen).count("mit Proportionalitäten und Prozenten arbeiten.") == 1
    assert zeilen[0][2].startswith("**Wiederholung") and zeilen[0][3].endswith("auf der Zahlengeraden deuten;")
    assert next(z for z in zeilen if z[2].startswith("**3. "))[3] == (
        "**K3** Rechenoperationen mit nichtnegativen Bruchzahlen durchführen\u00a0… "
        "(ganz bei Wiederholung: Rechnen mit Dezimalzahlen)")


@pytest.mark.parametrize("shard", sorted(ALLE))
def test_excerpts_are_verbatim_and_tell_competences_apart(shard):
    for klasse in range(1, 5):
        art = ALLE[shard]["schulart"]
        stoff = jp._lies({**ALLE[shard], "klasse": klasse, "stundenplan": {"Mo": 1}, "wochenstunden": 1})["stoff"]
        ks = [e for e in stoff.eintraege.values() if e["art"] == "K"]
        kurz_ = [jp._auszug(e["id"], stoff).removesuffix("\u00a0…") for e in ks]
        assert len(set(kurz_)) == len(ks), (art, klasse)
        assert all(jp._ohne_satzanfang(e["volltext"]).startswith(k) for e, k in zip(ks, kurz_))


def test_conditions_and_levels_stay_in_the_overview():
    """In English the opening of the sentence also carries the level."""
    alle = text(tabellen(jp.build(kurz("ahs", 3, "E", wochenstunden=3))[0], PLAN))
    assert "**K1** wenn klar und deutlich und nicht zu schnell in Standardsprache gesprochen wird, einfache" in alle
    assert "**K4** auf einfache Art" in alle and "**K7** in einfacher Sprache" in alle


def test_gaps_are_named_and_optional_items_are_not_gaps():
    o = order()
    o["themen"][-2]["kompetenzen"], o["themen"][-2]["anwendungsbereiche"] = [], []
    quelle, hinweise = jp.build(o)
    h = " ".join(hinweise)
    assert "Kompetenzen:** K10." in h
    assert "Anwendungsbereiche:** A46–A50." in h, "A50 is optional only in part"
    stand = {z[0].strip("*"): z[2] for z in tabellen(quelle, ANHANG)}
    assert stand["K10"] == "**nicht eingeplant**" and stand["A44"] == "nicht eingeplant (nicht verbindlich)"
    assert "nur für einen Teil" in stand["A50"] and stand["K3"] == "Themen 3, 5; Wiederholung"


def test_a_complete_plan_reports_no_gap():
    _, hinweise = jp.build(order())
    assert not [h for h in hinweise if "Nicht eingeplant" in h or "Lange" in h or "Luft" in h]


def test_an_item_brings_its_competence_along():
    quelle, _ = jp.build(order())  # „Ganze Zahlen“ lists only items
    zeile = next(z for z in tabellen(quelle, PLAN) if z[2].startswith("**5. "))
    assert zeile[3] == ("**K2** nichtnegative Dezimal- und Bruchzahlen sowie ganze Zahlen\u00a0… (ganz bei Thema 2)\n"
                        "**K3** Rechenoperationen mit nichtnegativen Bruchzahlen durchführen\u00a0… "
                        "(ganz bei Wiederholung: Rechnen mit Dezimalzahlen)")
    assert zeile[4][-1] == "Anwendungsbereiche A9–A11 und A20"


def test_primary_items_are_listed_but_not_reported_as_gaps():
    o = order(SACHUNTERRICHT)
    o["themen"][5]["anwendungsbereiche"] = []
    quelle, hinweise = jp.build(o)
    assert "Anwendungsbereiche:**" not in " ".join(hinweise)
    stand = {z[0].strip("*"): z[2] for z in tabellen(quelle, ANHANG)}
    assert stand["A9"] == "nicht eingeplant"
    assert "sagt der Lehrplan nicht" in text(quelle)


def test_geometric_drawing_belongs_to_maths_unless_it_is_a_subject():
    o = kurz("ms", 3, "M")
    gz = next(e["nr"] for e in jp._lies(o)["stoff"].eintraege.values() if e["gz"])
    for t in o["themen"]:
        t["kompetenzen"] = [k for k in t.get("kompetenzen", []) if k != gz]
    quelle, hinweise = jp.build(o)
    assert f"Kompetenzen:** {gz}. " in hinweise[0] and "Geometrisches Zeichnen: Es gehört" in hinweise[0]
    assert "gz_eigenes_fach" in jp.geruest(o)
    for anders in ({"gz_eigenes_fach": True}, {"schulart": "ahs", "wochenstunden": 4}):
        quelle, hinweise = jp.build({**o, **anders})
        assert "Nicht eingeplante Kompetenzen" not in " ".join(hinweise)
        assert "Geometrisches Zeichnen" in text(tabellen(quelle, ANHANG))


def test_mid_year_plan():
    o = order(ab="2028-02-14", bereits_behandelt=["K1", *a(1, 4)], stundenplan=None, themen=[
        {"titel": "Prozent", "stunden": 16, "kompetenzen": ["K4"], "anwendungsbereiche": a(21, 23), "schularbeit": True},
        {"titel": "Reserve", "art": "reserve", "stunden": 8}])
    quelle, hinweise = jp.build(o)
    h = " ".join(hinweise)
    assert "K2, K3, K5" in h and "1 im geplanten Zeitraum" in h and "nicht wieder eingeplant:** K1." in h
    assert dok(quelle)["title"] == "Planung Mathematik 2027/28, 14.\u00a02. bis 30.\u00a06.\u00a02028"
    assert "K1 Zahlen und Maße; A1–A4" in text(dok(quelle)["sections"][0])
    assert dok(quelle)["sections"][1]["heading"].startswith("2. Semester")
    assert "Weihnachtsferien" not in text(tabellen(quelle, PLAN))
    stand = {z[0].strip("*"): z[2] for z in tabellen(quelle, ANHANG)}
    assert stand["K1"] == "schon behandelt (laut Angabe)"
    assert "**Schularbeit** in SW" in text(tabellen(quelle, PLAN)), "no number without knowing how many there were"
    quelle, hinweise = jp.build({**o, "schularbeiten_bisher": 2})
    assert "**3. Schularbeit** in SW" in text(tabellen(quelle, PLAN))
    assert "3 mit den 2 schon geschriebenen" in " ".join(hinweise)
    assert "Schularbeiten:**" not in " ".join(jp.build({**o, "schularbeiten_bisher": 3})[1])


def test_plan_for_one_semester():
    o = order(bis="2028-02-04", themen=order()["themen"][:4] + [{"art": "reserve"}])
    quelle, hinweise = jp.build(o)
    h = " ".join(hinweise)
    assert [s["heading"][:11] for s in dok(quelle)["sections"][1:3]] == ["1. Semester", "Hinweise zu"]
    assert "Nicht verplant" not in h and "Schularbeiten:**" not in h and "Nicht eingeplant" not in h
    assert "Nach dem 4.\u00a02. noch offene Kompetenzen:** K4" in h
    assert "noch offen" not in text(dok(quelle)["sections"][0]) and "Osterferien" not in text(quelle)
    assert dok(quelle)["title"].endswith("6.\u00a09. bis 4.\u00a02.\u00a02028")
    # the end depends on the break that follows
    assert "Danach beginnen am 7.\u00a02. die Semesterferien" in h and "Semesterferien" in text(tabellen(quelle, "Verwendete"))


def test_fixed_start_leaves_a_visible_gap():
    quelle, hinweise = jp.build(order(SACHUNTERRICHT))
    zeilen = tabellen(quelle, PLAN)
    i = next(i for i, z in enumerate(zeilen) if z[2].startswith("**7. "))
    assert "20.\u00a03." in zeilen[i][0] and zeilen[i - 1][2] == "*nicht verplant*"
    assert any("Nicht verplant" in h for h in hinweise)


def test_words_that_claim_too_much_do_not_occur():
    for o in ALLE.values():
        t = text(jp.build(order(o))[0])
        assert "behandelt" not in t.replace("zu behandeln", "") and "gelernt" not in t
        assert "keine Reihenfolge fest" in t


def test_assumed_hours_are_marked():
    assert any("Stundentafel" in h for h in jp.build(order(SACHUNTERRICHT))[1])
    assert not any("Stundentafel" in h for h in jp.build(order())[1])


def test_ahs_hours_and_curriculum():
    o = kurz("ahs", 3, "M", wochenstunden=3)
    del o["wochenstunden"]
    with pytest.raises(AuftragFehler, match="3 oder 4"):
        jp.build(o)
    quelle, hinweise = jp.build({**o, "ahs_form": "realgymnasium"})
    assert "verglichen am" in " ".join(hinweise) and "Realgymnasium" in dok(quelle)["eyebrow"]
    quelle, hinweise = jp.build({**o, "ahs_form": "gymnasium", "schuljahr": "2027/28"})
    assert "NOR: NOR40281732" in text(quelle) and "Kompetenzen (amtlich)" in text(quelle)
    assert "Mittelschule" not in text(quelle) + " ".join(hinweise)
    assert "AHS" not in " ".join(jp.build(order())[1])


@pytest.mark.parametrize("fach", "DEM")
def test_ahs_quotes_its_own_curriculum_from_2027(fach):
    o = {k: v for k, v in kurz("ahs", 1, fach, wochenstunden=4).items()}
    for jahr, praefix, nor in (("2026/27", "AT.LP23.SEK1.", "NOR40271471"), ("2027/28", "AT.AHS27.SEK1.", "NOR40281732"),
                               ("2030/31", "AT.AHS27.SEK1.", "NOR40281732")):
        g = jp._lies({**o, "schuljahr": jahr})
        assert {i[:len(praefix)] for i in g["stoff"].eintraege} == {praefix}
        assert g["stoff"].quelle["nor"] == nor
        quelle, hinweise = jp.build({**o, "schuljahr": jahr})
        assert set(re.findall("NOR402[0-9]+", text(quelle))) == {nor} | ({"NOR40264238"} if jahr == "2026/27" else set())
        assert ("Lehrplan der Mittelschulen" in " ".join(hinweise)) == (jahr == "2026/27")
        assert praefix in jp.geruest({**o, "schuljahr": jahr})
    ms = jp._lies({**o, "schulart": "ms", "schuljahr": "2027/28"})["stoff"]
    assert ms.quelle["nor"] == "NOR40271471"
    # the short names stay the same from one curriculum to the other
    assert [e["nr"] for e in ms.eintraege.values()] == [e["nr"] for e in g["stoff"].eintraege.values()]


def test_a_stem_ending_in_a_full_stop_is_cut_cleanly():
    stoff = jp.Lehrstoff("AHS27.E", "K1")
    voll = next(e["volltext"] for e in stoff.eintraege.values() if "können. einfache Arbeits" in e["volltext"])
    assert jp._ohne_satzanfang(voll) == "einfache Arbeitsanweisungen und Mitteilungen verstehen."
    for e in stoff.eintraege.values():
        assert re.match(r"\w", jp._ohne_satzanfang(e["volltext"]))


@pytest.mark.parametrize("klasse,jahr,form,erwartet", [
    (4, "2027/28", "realgymnasium", True), (4, "2027/28", None, True), (4, "2027/28", "gymnasium", False),
    (3, "2027/28", "realgymnasium", False), (4, "2028/29", "realgymnasium", False), (4, "2026/27", "realgymnasium", False)])
def test_special_forms_change_one_year_later(klasse, jahr, form, erwartet):
    o = {**kurz("ahs", klasse, "D"), "schuljahr": jahr} | ({"ahs_form": form} if form else {})
    assert ("A/m2 und A/sp" in " ".join(jp.build(o)[1])) == erwartet == ("A/m2 und A/sp" in jp.geruest(o))


@pytest.mark.parametrize("aendern,teil", [
    (lambda o: [t.pop("schularbeit", None) for t in o["themen"][3:]], "1 geplant. Der Lehrplan sieht 4 bis 6"),
    (lambda o: o["themen"][2].update(schularbeit={"datum": "2027-10-22"}), "Kurzer Abstand"),
    (lambda o: o["themen"][0].update(schularbeit={"datum": "2027-09-13"}), "Frühe Schularbeit"),
    (lambda o: o["themen"][5].update(schularbeit={"datum": "2028-02-02"}), "laut Stundenplan keine Stunde"),
    (lambda o: (o["themen"][3].update(stunden=24), o["themen"].pop()), "Lange Blöcke"),
    (lambda o: o["themen"][9].update(stunden=2), "Kurze Blöcke"),
    (lambda o: o["themen"][9].update(kompetenzen=[], anwendungsbereiche=[]), "Ohne amtlichen Bezug"),
    (lambda o: (o["themen"][-1].update(art="thema"), o["themen"][0].update(art="thema"),
                o["themen"][-1].update(kompetenzen=["K1"])), "Wenig Luft"),
])
def test_hints(aendern, teil):
    o = order()
    aendern(o)
    _, hinweise = jp.build(o)
    assert teil in " ".join(hinweise)


def test_tests_in_primary_school():
    assert not any("Schularbeit" in h for h in jp.build(order(ALLE["PRIM.D"]))[1] if "sieht" in h)
    o = order(ALLE["PRIM.D"])
    for t in o["themen"]:
        t.pop("schularbeit", None)
    h = " ".join(jp.build(o)[1])
    assert "0 geplant" in h and "2. Semester:** 0" in h
    o = kurz("vs", 3, "M")
    assert "nur auf der 4. Schulstufe" in " ".join(jp.build(o)[1])
    assert "1. Schularbeit" in text(jp.build(o)[0])


@pytest.mark.parametrize("kw,teil", [
    ({"schulart": "vs", "fach": "E"}, r"Deutsch \(D\), Mathematik \(M\) und Sachunterricht \(SU\)"),
    ({"fach": "SU"}, r"Deutsch \(D\), Mathematik \(M\) und Englisch \(E\)"),
    ({"fach": "Musik"}, "nicht enthalten"), ({"fach": ["M"]}, "nicht enthalten"),
    ({"schuljahr": None}, "Bitte angeben, z. B."),
    ({"frei": [{"von": "2028-05-15", "ende": "2028-05-19", "name": "Projektwoche"}]}, "nicht: ende"),
    ({"bis": "2027-09-01"}, "liegt nicht zwischen"),
    ({"schularbeiten_bisher": 1}, "nur zusammen mit „ab“"),
    ({"schulart": "ahs", "gz_eigenes_fach": True}, "Mittelschule"),
    ({"ganzjaehrig": {}}, "eine Liste"), ({"ganzjaehrig": [{"titel": "Lesen", "stunden": 3}]}, "Unbekannte Felder"),
    ({"ganzjaehrig": [{"titel": "Lesen", "kompetenzen": ["K99"]}]}, "keine Kompetenz"),
    ({"klasse": 5}, "klasse"),
    ({"land": None}, "land"),
    ({"land": "Bayern"}, "Bundesland"),
    ({"themen": None}, "themen"),
    ({"noten": 1}, "Unbekannte Felder"),
    ({"ahs_form": "gymnasium"}, "nur für die AHS"),
    ({"wochenstunden": 5}, "Stundenplan hat 4 Stunden"),
    ({"stundenplan": {"So": 1}}, "stundenplan"),
    ({"ab": "2028-02-30"}, "gibt es nicht"),
    ({"bereits_behandelt": ["K77"]}, "keine Kompetenz"),
])
def test_refused_orders(kw, teil):
    with pytest.raises(AuftragFehler, match=teil):
        jp.build(order(**kw))


@pytest.mark.parametrize("thema,teil", [
    ({"kompetenzen": ["AT.LP23.SEK1.M.ZAHLEN.K3.01"]}, "dieser Klasse"),
    ({"kompetenzen": ["AT.LP23.SEK1.D.LESEN.K2.01"]}, "dieses Fachs"),
    ({"kompetenzen": ["erfunden"]}, "erfunden"),
    ({"kompetenzen": [3]}, "keine Kompetenz"),
    ({"kompetenzen": ["A1"]}, "anderes?"),
    ({"anwendungsbereiche": ["A99"]}, "kein Anwendungsbereich"),
    ({"stunden": 0}, "stunden"), ({"stunden": 2.5}, "stunden"), ({"stunden": True}, "stunden"),
    ({"stunden": 400}, "bleiben 110 von 400"),
    ({"wochen": 2}, "Entweder"), ({"art": ["thema"]}, "art"), ({"stunden": None}, "Entweder"),
    ({"titel": " "}, "titel"), ({"art": "projekt"}, "art"), ({"dauer": 3}, "Unbekannte Felder"),
    ({"schularbeit": {"datum": "2027-12-25"}}, "Weihnachtsferien"),
    ({"schularbeit": "ja"}, "schularbeit"),
    ({"art": "reserve"}, "Reserve"),
    ({"beginn": "2027-09-20"}, "reichen aber bis"),
    ({"beginn": "2028-08-01"}, "außerhalb"),
    ({"beginn": "2028-06-26"}, "für 7 weitere danach keine"),
])
def test_refused_topics(thema, teil):
    o = order()
    o["themen"][3].update(thema)
    with pytest.raises(AuftragFehler, match=teil):
        jp.build(o)


# --- tests on barred days, sizing, strands -------------------------------------------------------------------

LBVO = "§ 7 Abs. 7 lit. a Leistungsbeurteilungsverordnung"


def fuell(*themen, **kw) -> dict:
    """Maths, one lesson on Mo, Di, Do, Fr, unless changed; the rest of the year is reserve."""
    return order(frei=kw.pop("frei", None), themen=[*themen, {"art": "reserve"}], **kw)


def block(stunden=None, **kw) -> dict:
    return {"titel": "Block", "kompetenzen": ["K1"], **({"stunden": stunden} if stunden else {}), **kw}


def bis_tag(tag: date, **kw) -> int:
    """Number of lessons up to and including this day."""
    return sum(s.tag <= tag for s in jp._lies(fuell(block(4), **kw))["stunden"])


def test_day_after_three_free_days_is_barred_by_law():
    """LBVO § 7 (7) lit. a: also after a long weekend, not only after holidays."""
    pfingsten = {"stundenplan": {"Di": 2, "Do": 2}}
    for datum, kw, gesperrt in (("2028-06-06", pfingsten, True), ("2028-06-08", pfingsten, False),
                                ("2028-01-07", {}, True), ("2028-01-10", {}, False), ("2027-09-13", {}, False)):
        eilig = text(dok(jp.build(order(frei=None, themen=[block(bis_tag(date.fromisoformat(datum), **kw), schularbeit={"datum": datum}),
                                                         {"art": "reserve"}],
                                        **kw))[0])["sections"][0])
        assert (LBVO in eilig) == gesperrt, datum


def test_day_after_a_school_event_is_barred():
    for von, bis, datum, wort in (("2028-05-15", "2028-05-19", "2028-05-22", "drei schulfreien Tagen"),
                                  ("2028-05-16", "2028-05-17", "2028-05-18", "Ist das eine mehrtägige Schulveranstaltung")):
        o = fuell(block(125, schularbeit={"datum": datum}), frei=[{"von": von, "bis": bis, "name": "Projektwoche"}])
        quelle, hinweise = jp.build(o)
        assert LBVO in " ".join(hinweise) and wort in " ".join(hinweise)
        assert any(z.startswith("**Projektwoche**") for z in pausen(quelle))


def test_undated_test_avoids_barred_days_and_the_week_before_christmas():
    # the topic ends on Fri 7 January, the day after the holidays
    n = bis_tag(date(2028, 1, 7))
    quelle, hinweise = jp.build(fuell(block(n, schularbeit=True)))
    zelle = next(z[5] for z in tabellen(quelle, PLAN) if "Schularbeit" in z[5])
    assert "in SW\u00a015 (13.\u00a012." in zelle and LBVO not in " ".join(hinweise)
    # nothing but the barred day: say so
    quelle, hinweise = jp.build(fuell(block(n - 1), block(1, schularbeit=True)))
    assert LBVO in text(dok(quelle)["sections"][0])
    # nothing but the last week before Christmas
    vor = bis_tag(date(2027, 12, 17))
    _, hinweise = jp.build(fuell(block(vor), block(3, schularbeit=True)))
    assert "vor Weihnachten" in " ".join(hinweise) and LBVO not in " ".join(hinweise)


def test_barred_day_of_the_chosen_week_is_left_out():
    n = bis_tag(date(2028, 4, 21))
    quelle, _ = jp.build(fuell(block(n, schularbeit=True)))
    assert "(20.\u00a04.\u00a0– 21.\u00a04.)" in text(tabellen(quelle, PLAN)), "not Tuesday, the day after Easter"


def test_dated_test_stands_in_the_row_and_semester_of_its_day():
    for datum, davor in ((date(2027, 12, 16), "Weihnachtsferien"), (date(2028, 1, 31), "Semesterferien")):
        n = bis_tag(datum) + 14   # the topic goes on after the break
        quelle, _ = jp.build(fuell(block(n, schularbeit={"datum": datum.isoformat()})))
        zeilen = tabellen(quelle, PLAN)
        i = next(i for i, z in enumerate(zeilen) if "Schularbeit" in z[5])
        assert davor in zeilen[i + 1][0], "the break follows, the semester break at the end of the first table"
        halb = [s["heading"][0] for s in dok(quelle)["sections"][1:3] if "Schularbeit**" in text(s)]
        assert halb == ["1"]


@pytest.mark.parametrize("datum,teile", [
    ("2027-12-24", ["Weihnachtsferien", "Donnerstag, 23.", "Montag, 10."]),
    ("2027-10-26", ["schulfrei", "Montag, 25.", "Donnerstag, 4."]),
    ("2027-11-13", ["Samstag"]), ("2027-11-15", ["schulfreier Tag des Bundeslandes"]),
    ("2027-12-16", ["liegt nicht in der Zeit", "Thema 2", "später enden", "bei Thema 2"]),
])
def test_impossible_dates_are_explained(datum, teile):
    with pytest.raises(AuftragFehler) as e:
        jp.build(fuell(block(20, schularbeit={"datum": datum}), block(60)))
    assert all(x in str(e.value) for x in teile), str(e.value)


def test_barred_day_names_allowed_days_of_the_topic():
    """28 February 2028 follows the break in Upper Austria."""
    linz = {"land": "OÖ", "stundenplan": {"Mo": 1, "Di": 1, "Mi": 1, "Fr": 1}}
    n = bis_tag(date(2028, 2, 28), **linz)
    quelle, hinweise = jp.build(fuell(block(n - 6), block(12, schularbeit={"datum": "2028-02-28"}), **linz))
    assert any("Mögliche Tage in der Nähe: Freitag, 18.\u00a02. oder Dienstag, 29.\u00a02." in h for h in hinweise)
    # the first allowed day from the date on, with and without a timetable
    themen = [block(n - 6), block(12, schularbeit={"ab": "2028-02-28"}, notiz="Wunsch: 28. 2.")]
    quelle, hinweise = jp.build(fuell(*themen, **linz))
    zeilen = [z for z in tabellen(quelle, PLAN) if z[5]]
    assert [z[5] for z in zeilen] == ["**1. Schularbeit** am Dienstag, 29.\u00a02.\nWunsch: 28. 2."]
    assert "28.\u00a02." in zeilen[0][0] and LBVO not in " ".join(hinweise), "the note stands beside the test"
    quelle, _ = jp.build(fuell(*themen, land="OÖ", stundenplan=None))
    assert re.search(r"in SW.\d+ \(29\.\u00a02\.", text(tabellen(quelle, PLAN)))
    with pytest.raises(AuftragFehler, match="liegt nicht in der Zeit"):
        jp.build(fuell(block(12, schularbeit={"ab": "2028-02-28"}), **linz))
    with pytest.raises(AuftragFehler, match="schularbeit"):
        jp.build(fuell(block(12, schularbeit={"ab": "2028-02-28", "datum": "2028-02-28"})))


def test_date_outside_the_topic_also_names_a_day_inside():
    with pytest.raises(AuftragFehler, match="In diesem Thema: Freitag, 8."):
        jp.build(fuell(block(20, schularbeit={"datum": "2027-12-24"})))


def test_isolated_school_day_may_be_free():
    n = bis_tag(date(2027, 10, 25))
    _, hinweise = jp.build(fuell(block(n, schularbeit={"datum": "2027-10-25"})))
    assert any("25.\u00a010." in h and "vielleicht schulautonom frei" in h for h in hinweise)
    _, hinweise = jp.build(fuell(block(n, schularbeit={"datum": "2027-10-22"})))
    assert "schulautonom frei" not in " ".join(hinweise)


def test_cut_topic_leaves_no_blank_contents_and_empty_notes_are_narrow():
    zeilen = tabellen(jp.build(order())[0], PLAN)
    assert all(z[4] for z in zeilen if "Fortsetzung" in z[2] or "Beginn" in z[2])
    assert any(z[4] == "Inhalte wie oben" for z in zeilen)
    breiten = [dok(jp.build(fuell(block(20, **kw)))[0])["sections"][1]["blocks"][0]["breiten"][-1]
               for kw in ({}, {"notiz": "Lehrausgang"})]
    assert breiten == [8, 17]


def test_no_room_for_the_reserve_and_weeks_with_few_days_are_said():
    n = len(jp._lies(fuell(block(1)))["stunden"])
    assert "Dafür ist keine Stunde übrig" in " ".join(jp.build(fuell(block(n)))[1])
    alles = text(jp.build(fuell(block(20), land="Steiermark", stundenplan=None))[0])
    assert re.search(r"In SW.7\b[^.]* ist deshalb keine oder nur eine Stunde", alles)
    assert "ist deshalb keine oder nur eine Stunde" not in text(jp.build(order())[0])


def test_date_before_the_topic_says_how_much_to_shorten():
    with pytest.raises(AuftragFehler, match="5 Stunden früher beginnen"):
        jp.build(fuell(block(20), block(20, schularbeit={"datum": "2027-10-01"})))


@pytest.mark.parametrize("plan", [{}, {"stundenplan": None}, {"stundenplan": None, "wochenstunden": 3}])
def test_weeks_end_at_week_boundaries(plan):
    quelle, _ = jp.build(fuell(block(wochen=3), block(5), block(wochen=2), block(wochen=1), **plan))
    g, themen, *_ = jp._plane(fuell(block(wochen=3), block(5), block(wochen=2), block(wochen=1), **plan))
    for t in (themen[0], themen[2], themen[3]):
        letzte = t["platz"][-1]
        assert g["stunden"][letzte.nr + 1].woche is not letzte.woche
    assert len({s.woche["nr"] for s in themen[0]["platz"]}) == 3
    assert len({s.woche["nr"] for s in themen[3]["platz"]}) == 1
    assert not [z for z in tabellen(quelle, PLAN) if "nicht verplant" in z[2]]


def test_reserve_at_the_end_takes_the_rest_even_if_nothing_is_left():
    n = len(jp._lies(fuell(block(1)))["stunden"])
    for stunden, rest in ((n - 9, 9), (n, 0)):
        quelle, _ = jp.build(fuell(block(stunden)))
        assert ("9 Reserve" if rest else "Woche).") in text(quelle)
    with pytest.raises(AuftragFehler, match="zu viel"):
        jp.build(fuell(block(n + 1)))
    with pytest.raises(AuftragFehler, match="ganz am Ende"):
        jp.build(order(themen=[{"art": "reserve"}, block(4)]))


def test_strands_come_first_and_count_as_planned():
    o = kurz("vs", 1, "D")
    o["themen"][0]["kompetenzen"] = ["K3"]
    o["ganzjaehrig"] = [{"titel": "Erzählkreis", "kompetenzen": ["K1", "K3"], "anwendungsbereiche": ["A1"],
                         "inhalte": ["Montagskreis"], "notiz": "täglich 10 Minuten"}]
    quelle, hinweise = jp.build(o)
    strang = dok(quelle)["sections"][1]
    assert strang["heading"] == "Das ganze Jahr" and "Stunden der Themen" in text(strang)
    zeile = strang["blocks"][1]["rows"][0]
    assert zeile[1].startswith("**K1** in verschiedenen") and "ganz bei" not in zeile[1]
    assert "(ganz bei „Erzählkreis“)" in tabellen(quelle, PLAN)[0][3]
    stand = {z[0].strip("*"): z[2] for z in tabellen(quelle, ANHANG)}
    assert stand["K1"] == "ganzjährig" and "ganzjährig" in stand["K3"] and "K1" not in " ".join(hinweise)


def test_official_items_are_readable_outside_maths():
    zelle = tabellen(jp.build(order(SACHUNTERRICHT))[0], PLAN)[0][4]
    assert zelle == ["Regeln vereinbaren", "Kinderrechte", "**A2** Kinderrechte und Diversität"]


def test_week_without_a_lesson_is_explained_and_estimates_are_marked():
    zeilen = tabellen(jp.build(order(stundenplan=None, frei=None, land="Steiermark"))[0], PLAN)
    assert any(z[0].startswith("SW\u00a07, 25.") and "keine Stunde" in z[0] for z in zeilen)
    assert any("ca.\u00a0" in z[0] for z in zeilen)
    assert "ca." not in text(tabellen(jp.build(order())[0], PLAN))


def test_short_hint_compares_with_the_lessons_the_week_has():
    """The week from 7 to 10 December has three lessons on this timetable; a topic that fills it is not short."""
    themen = [block(wochen=1) for _ in range(20)]
    assert "Kurze Blöcke" not in " ".join(jp.build(fuell(*themen))[1])


def test_first_page_fields_and_wording():
    leer = order(SACHUNTERRICHT)
    quelle, _ = jp.build(leer)
    assert dok(quelle)["meta"].count("_" * 20) == 3 and dok(quelle)["eyebrow"].startswith("3. Klasse (3. Schulstufe)")
    assert dok(quelle)["sections"][1]["blocks"][0]["headers"][-1] == "Notizen"
    assert "____" in dok(jp.build(order())[0])["meta"] and "2b" in dok(jp.build(order())[0])["meta"]
    assert "Zuerst prüfen" not in text(jp.build(order())[0])
    leer["themen"][0].update(titel="Zahlen bis 1 000", inhalte=["bis 10 000", "im Jahr 2028 300"])
    alles = text(tabellen(jp.build(leer)[0], PLAN))
    assert "Zahlen bis 1\u00a0000" in alles and "10\u00a0000" in alles
    assert not re.search(r"\d{4}-\d{2}-\d{2}", text(dok(quelle)))


def test_random_orders_keep_the_books():
    """Lessons, days, order and tests stay consistent whatever is ordered."""
    r = random.Random(7)
    gebaut = 0
    for _ in range(500):
        art = r.choice(["vs", "ms", "ahs"])
        o = {"schulart": art, "klasse": r.randint(1, 4), "fach": r.choice("DM"), "land": r.choice("B K N O S St T V W".split()),
             "schuljahr": f"{(j := r.randint(2026, 2032))}/{(j + 1) % 100:02d}"}
        if r.random() < .5:
            o["stundenplan"] = {d: r.randint(1, 2) for d in r.sample(jp.TAGE, r.randint(1, 5))}
        else:
            o["wochenstunden"] = r.randint(1, 7)
        if r.random() < .3:
            o["ab"] = f"{j}-11-{r.randint(3, 28):02d}"
        if r.random() < .3:
            o["bis"] = f"{j + 1}-03-{r.randint(1, 31):02d}"
        if r.random() < .5:
            tag = r.randint(1, 20)
            o["frei"] = [{"von": f"{j + 1}-01-{tag:02d}", "bis": f"{j + 1}-01-{tag + r.randint(0, 9):02d}", "name": "Projekt"}]
        o["themen"] = []
        for i in range(r.randint(1, 12)):
            t = {"titel": f"T{i}", "art": r.choice(["thema"] * 4 + ["wiederholung"]), "kompetenzen": [f"K{r.randint(1, 8)}"],
                 r.choice(["stunden", "wochen"]): r.randint(1, 5)}
            if r.random() < .3:
                t["schularbeit"] = r.choice([True, {"ab": f"{j}-09-01"}])
            o["themen"].append(t)
        o["themen"].append({"art": "reserve"})
        try:
            g, themen, _, verteilt, arbeiten = plan = jp._plane(o)
        except AuftragFehler as e:
            assert "zu viel" in str(e), (str(e), o)
            continue
        gebaut += 1
        quelle, _ = jp._dokument(o, *(plan[:2]), [], *plan[3:])
        assert [s.nr for _, st in verteilt for s in st] == list(range(len(g["stunden"])))
        zeilen = [(z, i in b["zwischenzeilen"]) for s in dok(quelle)["sections"] if s["heading"].startswith(PLAN)
                  for b in s["blocks"] for i, z in enumerate(b["rows"])]
        assert sum(int(z[1]) for z, pause in zeilen if not pause) == len(g["stunden"])
        frei = {f["datum"] for w in g["kalender"]["wochen"] for f in w["frei"]}
        assert not {s.tag.isoformat() for s in g["stunden"]} & frei
        nrn = [int(m[1]) for z, _ in zeilen if (m := re.match(r"\**(\d+)\. ", z[2]))]
        assert nrn == sorted(nrn) and set(nrn) == {t["nr"] for t in themen if t["nr"]}
        assert sum("Schularbeit" in z[5] for z, _ in zeilen) == len(arbeiten) == sum(t["schularbeit"] for t in themen)
        for a in arbeiten:
            assert a["stunde"] in a["thema"]["platz"]
            if not a["sperre"] and g["exakt"]:
                assert (a["tag"] - max(d for d in g["schultage"] if d < a["tag"])).days <= 3
    assert gebaut > 200


def test_command_line(tmp_path, capsys):
    auftrag, ziel = tmp_path / "auftrag.json", tmp_path / "plan.json"
    auftrag.write_text(json.dumps(order(themen=None)), encoding="utf-8")
    assert jp.main(["--geruest", str(auftrag)]) == 0
    aus = capsys.readouterr().out
    assert "SW 2: 13. 9. – 17. 9., 4, gesamt 8" in aus
    assert "K1 AT.LP23.SEK1.M.ZAHLEN.K2.01: Die Schülerinnen" in aus and "1. Semester" in aus and "Herbstferien" in aus
    assert jp.main([str(auftrag), "-o", str(ziel)]) == 2 and not ziel.exists()
    assert "themen" in capsys.readouterr().err
    auftrag.write_text(json.dumps(order()), encoding="utf-8")
    assert jp.main([str(auftrag), "-o", str(ziel)]) == 0
    assert json.loads(ziel.read_text(encoding="utf-8")) == jp.build(order())[0]
    aus = capsys.readouterr().out
    assert re.search(r"^5\. Ganze Zahlen +20–22 +.* 8 +am Dienstag, 15\. 2\.$", aus, re.M), aus


def test_renders_as_word_and_html(tmp_path):
    docx = pytest.importorskip("docx", reason="python-docx is optional")
    import render_lesson_docx
    import render_lesson_html
    from render_documents import build_doc
    quelle, _ = jp.build(order())
    daten = build_doc(quelle, dok(quelle))
    render_lesson_docx.render(daten, str(tmp_path / "plan.docx"))
    seite = docx.Document(str(tmp_path / "plan.docx")).sections[0]
    assert seite.page_width > seite.page_height
    html = render_lesson_html.render(daten)
    assert "⟦" not in html.split("</style>")[1] and "Weihnachtsferien" in html
