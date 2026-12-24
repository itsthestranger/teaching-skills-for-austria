"""Year plan: lessons are never overstated, official wording is untouched, gaps are named."""
from __future__ import annotations

import copy
import json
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
         "inhalte": ["Zahlengerade", "Temperaturen und Kontostände"], "schularbeit": {"datum": "2028-02-18"}},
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


def tabellen(quelle: dict, anfang: str) -> list[list[str]]:
    return [z for s in dok(quelle)["sections"] if s["heading"].startswith(anfang)
            for b in s["blocks"] if b["type"] == "table" for z in b["rows"]]


def text(node) -> str:
    return json.dumps(node, ensure_ascii=False)


@pytest.mark.parametrize("shard", sorted(ALLE))
def test_official_wording_is_byte_identical_and_complete(shard):
    quelle, _ = jp.build(order(ALLE[shard]))
    stufe = ("SCH" if shard.startswith("PRIM") else "K") + str(ALLE[shard]["klasse"])
    zellen = [z[1] for z in tabellen(quelle, "Was eingeplant ist")]
    ks = K.finde_kompetenz(shard, stufe=stufe)
    items = {i["id"]: i["text"] for k in ks for i in K.finde_anwendungsbereiche(k["id"])}
    assert all(zellen.count(K.voller_wortlaut(k)) == 1 for k in ks)
    assert all(t in zellen for t in items.values())
    alle = text(tabellen(quelle, "Übersicht"))
    drin = {jp._lies(order(ALLE[shard]))["stoff"].finde(i, "K", "") for t in ALLE[shard]["themen"]
            for i in t.get("kompetenzen", [])}
    assert len(drin) >= len(ks) - 1
    assert all(json.dumps(k["text"], ensure_ascii=False)[1:-1] in alle for k in ks if k["bereich_slug"] != "GZINTEGRATIV")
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
    assert sum(int(z[1] or 0) for z in tabellen(quelle, "Übersicht")) == len(g["stunden"])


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


def test_breaks_are_rows_in_order_and_cut_a_topic():
    quelle, _ = jp.build(order())
    themen = [z[2] for z in tabellen(quelle, "Übersicht")]
    namen = [t for t in themen if t.startswith("*") and "erien" in t]
    assert [n.split()[0].strip("*") for n in namen] == ["Herbstferien", "Weihnachtsferien", "Semesterferien", "Osterferien"]
    i = themen.index("*Weihnachtsferien*")
    assert themen[i - 1:i + 2:2] == ["**5. Winkel, Koordinaten und Symmetrie**",
                                     "5. Winkel, Koordinaten und Symmetrie *(Fortsetzung)*"]
    assert [s["heading"][:23] for s in dok(quelle)["sections"][1:3]] == ["Übersicht 1. Semester (", "Übersicht 2. Semester ("]


def test_wording_stands_once_in_the_overview():
    alle = text(tabellen(jp.build(order())[0], "Übersicht"))
    assert alle.count("mit Proportionalitäten und Prozenten arbeiten.") == 1
    assert "**K3** wie bei Thema 1" in alle


def test_gaps_are_named_and_optional_items_are_not_gaps():
    o = order()
    o["themen"][-2]["kompetenzen"], o["themen"][-2]["anwendungsbereiche"] = [], []
    quelle, hinweise = jp.build(o)
    h = " ".join(hinweise)
    assert "Kompetenzen:** K10." in h
    assert "Anwendungsbereiche:** A46, A47, A48, A49 und A50." in h, "A50 is optional only in part"
    stand = {z[0].strip("*"): z[2] for z in tabellen(quelle, "Was eingeplant ist")}
    assert stand["K10"] == "**nicht eingeplant**" and stand["A44"] == "nicht eingeplant (nicht verbindlich)"
    assert "nur für einen Teil" in stand["A50"] and stand["K3"] == "Themen 1, 4, 6"


def test_a_complete_plan_reports_no_gap():
    _, hinweise = jp.build(order())
    assert not [h for h in hinweise if "Nicht eingeplant" in h or "Lange" in h or "Luft" in h]


def test_an_item_brings_its_competence_along():
    quelle, _ = jp.build(order())  # „Ganze Zahlen“ lists only items
    zeile = next(z for z in tabellen(quelle, "Übersicht") if z[2].startswith("**6. "))
    assert "**K2** wie bei Thema 3\n**K3** wie bei Thema 1" == zeile[3]


def test_primary_items_are_listed_but_not_reported_as_gaps():
    o = order(SACHUNTERRICHT)
    o["themen"][5]["anwendungsbereiche"] = []
    quelle, hinweise = jp.build(o)
    assert "Anwendungsbereiche:**" not in " ".join(hinweise)
    stand = {z[0].strip("*"): z[2] for z in tabellen(quelle, "Was eingeplant ist")}
    assert stand["A9"] == "nicht eingeplant"
    assert "sagt der Lehrplan nicht" in text(quelle)


def test_integrated_drawing_is_no_gap():
    o = kurz("ms", 3, "M")
    gz = next(e["nr"] for e in jp._lies(o)["stoff"].eintraege.values() if "GZINTEGRATIV" in e["id"])
    for t in o["themen"]:
        t["kompetenzen"] = [k for k in t.get("kompetenzen", []) if k != gz]
    quelle, hinweise = jp.build(o)
    assert "Nicht eingeplante Kompetenzen" not in " ".join(hinweise)
    assert "Geometrisches Zeichnen integriert" in text(tabellen(quelle, "Was eingeplant ist"))


def test_mid_year_plan():
    o = order(ab="2028-02-14", bereits_behandelt=["K1", *a(1, 4)], stundenplan=None, themen=[
        {"titel": "Prozent", "stunden": 16, "kompetenzen": ["K4"], "anwendungsbereiche": a(21, 23), "schularbeit": True},
        {"titel": "Reserve", "art": "reserve", "stunden": 8}])
    quelle, hinweise = jp.build(o)
    h = " ".join(hinweise)
    assert "K2, K3, K5" in h and "K1," not in h and "1 im geplanten Zeitraum" in h
    assert [s["heading"][:21] for s in dok(quelle)["sections"][1:2]] == ["Übersicht 2. Semester"]
    assert "14.\u00a02.\u00a02028" in text(quelle) and "Weihnachtsferien" not in text(tabellen(quelle, "Übersicht"))
    stand = {z[0].strip("*"): z[2] for z in tabellen(quelle, "Was eingeplant ist")}
    assert stand["K1"] == "schon behandelt (laut Angabe)"


def test_fixed_start_leaves_a_visible_gap():
    quelle, hinweise = jp.build(order(SACHUNTERRICHT))
    zeilen = tabellen(quelle, "Übersicht")
    i = next(i for i, z in enumerate(zeilen) if z[2].startswith("**7. "))
    assert "20.\u00a03." in zeilen[i][0] and zeilen[i - 1][2] == "*nicht verplant*"
    assert any("Nicht verplant" in h for h in hinweise)


def test_words_that_claim_too_much_do_not_occur():
    for o in ALLE.values():
        t = text(jp.build(order(o))[0])
        assert "behandelt" not in t.replace("zu behandeln", "") and "gelernt" not in t
        assert "keine Reihenfolge fest" in t and "Wochenstunden:** " in t or o is MATHE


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
    assert hinweise[0].startswith("**Neuer AHS-Lehrplan") and "323/2026" in text(quelle)
    assert "Neuer AHS-Lehrplan" in jp.geruest({**o, "ahs_form": "gymnasium", "schuljahr": "2027/28"})
    assert "AHS" not in " ".join(jp.build(order())[1])


@pytest.mark.parametrize("aendern,teil", [
    (lambda o: [t.pop("schularbeit", None) for t in o["themen"][3:]], "1 geplant, der Lehrplan sieht 4 bis 6"),
    (lambda o: o["themen"][2].update(schularbeit={"datum": "2027-12-06"}), "Kurzer Abstand"),
    (lambda o: o["themen"][0].update(schularbeit={"datum": "2027-09-13"}), "Frühe Schularbeit"),
    (lambda o: o["themen"][5].update(schularbeit={"datum": "2028-05-08"}), "nicht im Zeitraum"),
    (lambda o: o["themen"][5].update(schularbeit={"datum": "2028-03-15"}), "laut Stundenplan keine Stunde"),
    (lambda o: o["themen"][7].update(schularbeit={"datum": "2028-04-18"}), "direkt nach den Ferien"),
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


@pytest.mark.parametrize("kw,teil", [
    ({"schulart": "vs", "fach": "E"}, "nicht enthalten"),
    ({"fach": "SU"}, "nur in der Volksschule"),
    ({"fach": "BE"}, "fach"),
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
    ({"stunden": 400}, "im Zeitraum gibt es"),
    ({"titel": " "}, "titel"), ({"art": "projekt"}, "art"), ({"dauer": 3}, "Unbekannte Felder"),
    ({"schularbeit": {"datum": "2027-12-25"}}, "kein Schultag"),
    ({"schularbeit": "ja"}, "schularbeit"),
    ({"art": "reserve"}, "Reserve"),
    ({"beginn": "2027-09-20"}, "reichen aber bis"),
    ({"beginn": "2028-08-01"}, "außerhalb"),
    ({"beginn": "2028-06-26"}, "passt nicht mehr"),
])
def test_refused_topics(thema, teil):
    o = order()
    o["themen"][3].update(thema)
    with pytest.raises(AuftragFehler, match=teil):
        jp.build(o)


def test_command_line(tmp_path, capsys):
    auftrag, ziel = tmp_path / "auftrag.json", tmp_path / "plan.json"
    auftrag.write_text(json.dumps(order(themen=None)), encoding="utf-8")
    assert jp.main(["--geruest", str(auftrag)]) == 0
    aus = capsys.readouterr().out
    assert "K1 AT.LP23.SEK1.M.ZAHLEN.K2.01: Die Schülerinnen" in aus and "1. Semester" in aus and "Herbstferien" in aus
    assert jp.main([str(auftrag), "-o", str(ziel)]) == 2 and not ziel.exists()
    assert "themen" in capsys.readouterr().err
    auftrag.write_text(json.dumps(order()), encoding="utf-8")
    assert jp.main([str(auftrag), "-o", str(ziel)]) == 0
    assert json.loads(ziel.read_text(encoding="utf-8")) == jp.build(order())[0]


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
