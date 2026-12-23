"""Test generator and its skill: points always add up, no grades, versions really differ."""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin/scripts"))
import leistungsfeststellung as lf  # noqa: E402
import pruefe_aufgaben  # noqa: E402
import uebungen  # noqa: E402
from test_skill_routing import parse_frontmatter  # noqa: E402
from test_uebungen import BEISPIELE, WOERTER  # noqa: E402

SKILLS = ROOT / "plugin/skills"
TEXT = (SKILLS / "at-leistungsfeststellung/SKILL.md").read_text(encoding="utf-8")
ORDER = json.loads(re.search(r"```json\n(.+?)```", TEXT, re.S).group(1))
#: scorable parts of each example in BEISPIELE, counted by hand
TEILE = {"rechnen": 16, "einmaleins": 20, "zahlenmauer": 6, "rechendreieck": 6, "zahlenfolge": 6,
         "schriftlich": 4, "uhr": 8, "brueche": 8, "umwandeln": 8, "wortgitter": 4, "buchstabensalat": 3,
         "purzelsatz": 2, "lueckentext": 3, "bilder": 4, "lagewoerter": 2, "menge": 4}


def order(**kw) -> dict:
    return {**copy.deepcopy(ORDER), **kw}


def text(node) -> str:
    return json.dumps(node, ensure_ascii=False)


def test_example_of_the_skill_builds_two_sheets_and_a_key():
    src = lf.build(order())
    assert [d["id"] for d in src["documents"]] == ["test_a", "test_b", "loesungen"]
    assert not pruefe_aufgaben.pruefe_daten(src)
    a, b, key = src["documents"]
    assert "______ von 10" in text(a) and "Geodreieck" in text(b)
    assert src["shared"]["u1a"]["student"].endswith("**(6 Punkte)**")
    assert "Lena" in src["shared"]["u2a"]["student"] and "Emil" in src["shared"]["u2b"]["student"]
    assert src["shared"]["u1a"]["stimulus"] != src["shared"]["u1b"]["stimulus"]
    assert text(key).count("richtige Entscheidung") == 2  # once per version
    assert "Folgefehler" in text(key) and "Folgefehler" not in text([a, b])
    assert "Bewertung" not in text([a, b])


@pytest.mark.parametrize("typ", sorted(TEILE))
def test_points_are_spread_over_the_parts_that_are_printed(typ):
    n = TEILE[typ]
    u = {"typ": typ, **BEISPIELE[typ], "punkte": n / 2, "bereich": "x", "anforderung": "wissen"}
    src = lf.build(order(art="test", dauer=15, grade="3. Schulstufe", fach="PRIM.M", varianten=1, uebungen=[u]), WOERTER)
    assert f"({n} × 0,5)" in text(src["documents"][-1])


def test_every_type_can_be_scored():
    assert TEILE.keys() | {"frei"} == uebungen.TYPEN.keys()


@pytest.mark.parametrize("change, message", [
    (lambda o: o["uebungen"][1]["bewertung"].pop(), "ergibt 1 Punkt, die Aufgabe hat 4 Punkte"),
    (lambda o: o["uebungen"][1].pop("bewertung"), "braucht eine „bewertung“"),
    (lambda o: o["uebungen"][0].update(punkte=5), "nicht auf 6 Teile"),
    (lambda o: o["uebungen"][0].update(punkte=True), "halben Schritten"),
    (lambda o: o["uebungen"][0].update(punkte=0.3), "halben Schritten"),
    (lambda o: o["uebungen"][0].pop("punkte"), "„punkte“ fehlt"),
    (lambda o: o["uebungen"][0].pop("bereich"), "„bereich“ fehlt"),
    (lambda o: o["uebungen"][0].update(fuer_schnelle=True), "gibt es hier nicht"),
    (lambda o: o["uebungen"][0].update(material=[{"type": "loesung"}]), "„material“"),
    (lambda o: o.update(notenschluessel={"1": 90}), "entscheidet die Lehrkraft"),
    (lambda o: o.update(selbstkontrolle=True), "Unbekannte Felder"),
    (lambda o: o.update(art="lernstand"), "keine Punkte"),
    (lambda o: o.update(varianten=1), "variante_b"),
    (lambda o: o.update(art="test", dauer=16), "höchstens 15 Minuten"),
    (lambda o: o.update(art="lernzielkontrolle"), "höchstens 15 Minuten"),
    (lambda o: o["uebungen"].pop(), "mindestens zwei"),
])
def test_invalid_orders_are_refused(change, message):
    o = order()
    change(o)
    with pytest.raises(lf.AuftragFehler, match=re.escape(message)):
        lf.build(o)


def test_ungraded_check_shows_no_points():
    o = order(art="lernstand", hinweise=[])
    for u in o["uebungen"]:
        u.pop("punkte"), u.pop("bewertung", None)
    assert not re.search(r"\d Punkt|Punkte|Bewertung", text(lf.build(o)))


def test_reading_text_comes_before_the_task_and_figures_after_it():
    o = order()
    o["uebungen"][1]["material"] = [{"type": "table", "rows": [["7", "8"]]},
                                    {"type": "lesetext", "absaetze": ["Ein Text."]}]
    src = lf.build(o)
    blocks = src["documents"][0]["sections"][0]["blocks"]
    assert [b["type"] for b in blocks[-2:]] == ["lesetext", "group"]
    assert [b["type"] for b in src["shared"]["u2a"]["stimulus"]] == ["table", "answer_box"]


def test_version_b_can_have_its_own_material():
    o = order()
    o["uebungen"][1]["material"] = [{"type": "paragraph", "text": "Notiz A"}]
    o["uebungen"][1]["variante_b"]["material"] = [{"type": "paragraph", "text": "Notiz B"}]
    shared = lf.build(o)["shared"]
    assert "Notiz A" in text(shared["u2a"]) and "Notiz B" not in text(shared["u2a"])
    assert "Notiz B" in text(shared["u2b"]) and "Notiz A" not in text(shared["u2b"])
    o["uebungen"][1]["variante_b"]["punkte"] = 3
    with pytest.raises(lf.AuftragFehler, match="für A und B gleich"):
        lf.build(o)


def test_several_competences_are_quoted_in_the_overview():
    ids = ["AT.LP23.SEK1.M.ZAHLEN.K2.01", "AT.LP23.SEK1.M.ZAHLEN.K2.02"]
    src = lf.build(order(kompetenz_id=ids))
    keys = [b.get("key") for b in src["documents"][-1]["sections"][0]["blocks"][:2]]
    assert [src["shared"][k]["kompetenz_id"] for k in keys] == ids


def test_long_writing_space_and_short_schularbeit_are_reported():
    o = order(dauer=30)
    o["uebungen"][1]["zeilen"] = 22
    notes = " ".join(lf.hinweise_zum_auftrag(o))
    assert "eine Unterrichtsstunde" in notes and "Aufgabe 2: Mehr als 18" in notes


def test_same_content_on_a_and_b_is_reported():
    o = order()
    assert not lf.hinweise_zum_auftrag(o)
    del o["uebungen"][1]["variante_b"]
    assert "Aufgabe 2" in lf.hinweise_zum_auftrag(o)[0]


@pytest.mark.parametrize("change, expected", [
    ({"art": "test", "dauer": 15}, "§ 8 Abs. 13"),
    ({"art": "test", "fach": "PRIM.D", "grade": "4. Schulstufe"}, "§ 8 Abs. 13"),
    ({"art": "test", "fach": "PRIM.D", "grade": "3. Schulstufe"}, None),
    ({"art": "test", "fach": "PRIM.SU", "grade": "4. Schulstufe"}, None),
    ({"fach": "PRIM.M", "grade": "3. Schulstufe"}, "nur auf der 4. Schulstufe"),
    ({"fach": "PRIM.SU", "grade": "4. Schulstufe"}, "nur auf der 4. Schulstufe"),
    ({"fach": "PRIM.M", "grade": "4. Schulstufe"}, None),
    ({"fach": "SEK1.D"}, "Wörterbücher"),
    ({"fach": "SEK1.D", "hilfsmittel": "Österreichisches Wörterbuch"}, None),
])
def test_legal_notes_follow_school_and_subject(change, expected):
    notes = lf.hinweise_zum_auftrag(order(**change))
    assert (expected in notes[0]) if expected else not notes


def test_practice_sheets_accept_a_version_b_too():
    u = {"typ": "frei", "student": "A?", "loesung": "a", "variante_b": {"student": "B?", "loesung": "b"}}
    src = uebungen.build({"titel": "x", "grade": "3. Schulstufe", "varianten": 2, "uebungen": [u]})
    assert src["shared"]["u1b"]["student"] == "B?" and src["shared"]["u1a"]["student"] == "A?"


def test_routing_between_the_skills():
    fm = parse_frontmatter(TEXT)
    assert fm["name"] == "at-leistungsfeststellung" and len(fm["description"]) <= 1024
    claims, excluded = fm["description"].split("NICHT", 1)
    assert "Schularbeit" in claims and "VOR jeder Rückfrage laden" in claims
    for other in ("Noten", "Korrigieren", "at-uebungsmaterial", "at-unterrichtsplanung",
                  "at-arbeitsblatt-anpassen"):
        assert other in excluded
    for skill in ("at-uebungsmaterial", "at-arbeitsblatt-anpassen"):
        other = parse_frontmatter((SKILLS / skill / "SKILL.md").read_text(encoding="utf-8"))["description"]
        assert "at-leistungsfeststellung" in other.split("NICHT", 1)[1] and len(other) <= 1024


def test_paths_in_the_skill_exist():
    for path in re.findall(r"plugin/[\w/.-]+\.(?:py|md)", TEXT):
        assert (ROOT / path).is_file(), path


def test_search_command_of_the_skill_works():
    import subprocess
    command = re.search(r"```bash\n(python3 -c .+?)```", TEXT, re.S).group(1)
    for old, new in ((None, None), ("'PRIM.M', 'SCH4'", "'SEK1.D', 'K2'")):
        cmd = command.replace(old, new) if old else command
        run = subprocess.run(["bash", "-c", cmd], cwd=ROOT, capture_output=True, text=True)
        assert run.returncode == 0 and run.stdout.startswith("AT.LP23."), run.stderr
        assert (".K2." if old else ".SCH4.") in run.stdout
