"""Tests for plugin/scripts/pruefe_aufgaben.py (fixtures are built inline)."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "plugin" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import pruefe_aufgaben as P  # noqa: E402

SKRIPT = SCRIPTS / "pruefe_aufgaben.py"
BOX = {"type": "answer_box"}


def fs(key, label=None):
    blk = {"type": "from_shared", "key": key}
    if label:
        blk["label"] = label
    return blk


def gruppe(*blocks):
    return {"type": "group", "blocks": list(blocks)}


def lesson():
    """A clean mathematics lesson with a worksheet and an answer key."""
    return {
        "shared": {
            "subject": "Mathematik",
            "kompetenz": {"type": "kompetenzbezug", "kompetenz_id": "AT.LP23.SEK1.M.X.01",
                          "text": "vergleichen 3/4;"},
            "ki": {"type": "ki_einsatz", "regel": "nicht"},
            "p1": {
                "student": "Vergleiche ⟦3/4⟧ und ⟦2/3⟧. Was ist mehr?",
                "teacher": "Auf den Nenner achten.",
                "loesung": {"ergebnis": "⟦3/4⟧", "pruefung": ["3/4 > 2/3"]},
            },
            "p2": {
                "student": "Erkläre deinen Weg.",
                "loesung": {"erwartung": "Nennt den gemeinsamen Nenner."},
            },
        },
        "documents": [
            {"id": "plan", "audience": "teacher",
             "sections": [{"heading": "Plan", "blocks": [fs("kompetenz"), fs("p1")]}]},
            {"id": "blatt", "audience": "student", "title": "Arbeitsblatt",
             "sections": [{"heading": "Aufgaben", "blocks": [
                 fs("ki"), gruppe(fs("p1", "1"), dict(BOX)), gruppe(fs("p2", "2"), dict(BOX))]}]},
            {"id": "loesungen", "audience": "teacher",
             "sections": [{"heading": "Lösungen", "blocks": [
                 {"type": "loesung", "key": "p1", "label": "1"},
                 {"type": "loesung", "key": "p2", "label": "2"}]}]},
        ],
    }


def schueler(d):
    return d["documents"][1]["sections"][0]["blocks"]


def blatt(d):
    return d["documents"][2]["sections"][0]["blocks"]


def regeln(d):
    return [v.regel for v in P.pruefe_daten(d)]


def test_clean_lesson():
    assert regeln(lesson()) == []


def test_oral_lesson_and_teacher_answer_spaces_are_clean():
    d = lesson()
    d["documents"] = [d["documents"][0]]
    d["documents"][0]["sections"][0]["blocks"] += [{"type": "fill_table", "blank_rows": 3}]
    assert regeln(d) == []


@pytest.mark.parametrize("space", ["workspace", "answer_box", "labeled_box", "fill_in",
                                   "fill_table"])
def test_loesung_fehlt(space):
    d = lesson()
    schueler(d)[1]["blocks"][1] = {"type": space}
    assert regeln(d) == []
    del d["shared"]["p1"]["loesung"]
    assert P.REGEL_LOESUNG_FEHLT in regeln(d)


def test_empty_loesung_counts_as_missing_and_several_spaces_are_fine():
    d = lesson()
    schueler(d)[1]["blocks"] += [dict(BOX), dict(BOX)]
    assert regeln(d) == []
    d["shared"]["p2"]["loesung"] = {"ergebnis": " ", "erwartung": []}
    assert regeln(d).count(P.REGEL_LOESUNG_FEHLT) == 1


def test_unlabelled_task_without_loesung_is_found():
    d = lesson()
    d["shared"]["p3"] = {"student": "Berechne die Summe."}
    schueler(d).extend([fs("p3"), dict(BOX)])
    assert P.REGEL_LOESUNG_FEHLT in regeln(d)


@pytest.mark.parametrize("helper", [
    {"type": "paragraph", "text": "Ich denke, dass ______, weil ______."},
    {"type": "paragraph", "text": "Tipp: Zeichne einen Streifen."},
    {"type": "bruchstreifen", "streifen": [{"teile": 4}]},
    fs("ki"),
])
def test_helpers_between_task_and_space(helper):
    d = lesson()
    schueler(d)[1] = gruppe(fs("p1", "1"), helper, dict(BOX))
    assert regeln(d) == []
    schueler(d)[1:2] = [fs("p1", "1"), helper, dict(BOX)]
    assert regeln(d) == []


@pytest.mark.parametrize("blocks", [
    [gruppe({"type": "paragraph", "text": "Berechne 2 + 3."}, dict(BOX))],
    [{"type": "callout", "kind": "student-task", "text": "Deine Idee"}, dict(BOX), dict(BOX)],
    [{"type": "labeled_box", "label": "Was fällt dir auf?"}],
])
def test_inline_prompt_reported_once(blocks):
    d = lesson()
    schueler(d).extend(blocks)
    assert regeln(d) == [P.REGEL_NICHT_IN_SHARED]


def test_inline_prompt_without_any_task_in_section():
    d = lesson()
    d["documents"][1]["sections"].append({"heading": "Extra", "blocks": [
        {"type": "paragraph", "text": "Platz für Notizen"}, dict(BOX)]})
    assert regeln(d) == [P.REGEL_NICHT_IN_SHARED]


def test_loesungsblatt_rules():
    d = lesson()
    del d["documents"][2]
    assert regeln(d) == [P.REGEL_BLATT_FEHLT]

    d = lesson()
    blatt(d).pop()
    assert regeln(d) == [P.REGEL_BLATT_UNVOLLSTAENDIG]

    d = lesson()
    blatt(d).append({"type": "loesung", "key": "gibtsnicht"})
    assert regeln(d) == [P.REGEL_BLATT_UNVOLLSTAENDIG]

    d = lesson()
    d["documents"][2]["audience"] = "student"
    assert regeln(d) == [P.REGEL_BLATT_NICHT_LEHRKRAFT]


def test_loesung_block_in_student_document():
    d = lesson()
    schueler(d).append({"type": "columns", "left": [{"type": "loesung", "key": "p1"}]})
    assert regeln(d) == [P.REGEL_LOESUNG_IM_SCHUELERMATERIAL]


def test_nummer_abweichend():
    d = lesson()
    blatt(d)[0]["label"] = "3"
    assert regeln(d) == [P.REGEL_NUMMER]
    blatt(d)[0]["label"] = "1."
    assert regeln(d) == []


@pytest.mark.parametrize("text", [
    "3/4 > 2/3", "0,75 = 3/4 = 6:8", "1/2 < 2/3 <= 0.7 ≠ 1", "2 · 3 + 4 = 10", "-2^2 = -4",
    "(1+2)^2 ÷ 3 = 3", "2^-1 = 0,5", "0,1+0,2 = 0,3", "3/4 : (1/2) = 3/2",
])
def test_true_assertions(text):
    assert P.werte_aus(text) is True


def test_rechnung_falsch_and_chain():
    d = lesson()
    d["shared"]["p1"]["loesung"]["pruefung"] = ["1 < 2 < 2"]
    assert regeln(d) == [P.REGEL_RECHNUNG_FALSCH]


@pytest.mark.parametrize("text", [
    "__import__('os').system('x') = 1", "a = a", "1 +", "3", "1/0 = 1", "9^999999999 = 1",
    "2^2^12 = 1", "9" * 5000 + " = 1", "(" * 90 + "1" + ")" * 90 + " = 1",
    "((((99999999999^12)^12)^12)^12) = 1", "3/4 : 1/2 = 3/8", "1.000.000 = 1", 7, None,
])
def test_hostile_or_unreadable_assertions(text):
    d = lesson()
    d["shared"]["p1"]["loesung"]["pruefung"] = [text]
    start = time.time()
    assert regeln(d) == [P.REGEL_RECHNUNG_UNLESBAR]
    assert time.time() - start < 1


def test_pruefung_fehlt_only_for_mathematics_numbers():
    d = lesson()
    del d["shared"]["p1"]["loesung"]["pruefung"]
    assert regeln(d) == [P.REGEL_PRUEFUNG_FEHLT]
    d["shared"]["kompetenz"]["kompetenz_id"] = "AT.LP23.SEK1.D.X.01"
    assert regeln(d) == []


GUTE_BILDER = [
    {"type": "bruchstreifen", "streifen": [{"teile": 4, "gefaerbt": 4}, {"teile": 24}]},
    {"type": "zahlenstrahl", "min": 0, "max": "1", "ticks": 4,
     "marks": [{"position": "3/4"}], "tick_labels": ["0", "", "", "", "1"]},
    {"type": "number_line", "min": 0, "max": 1, "ticks": 0},
    {"type": "figur", "punkte": {"A": [0, 0], "B": [6, 0], "C": [6, 4]},
     "seiten": [{"von": "A", "nach": "B", "label": "6 cm"},
                {"von": "B", "nach": "C", "label": "40 mm"},
                {"von": "C", "nach": "A", "label": "x"}],
     "rechte_winkel": ["B"], "massstabsgetreu": True},
    {"type": "saeulendiagramm", "kategorien": ["a", "b"], "werte": [4, None], "achse_max": 10,
     "achse_schritt": 2},
]

SCHLECHTE_BILDER = [
    {"type": "bruchstreifen", "streifen": []},
    {"type": "bruchstreifen", "streifen": [{"teile": 25}]},
    {"type": "bruchstreifen", "streifen": [{"teile": 4, "gefaerbt": 5}]},
    {"type": "number_line", "min": 0, "max": 1, "marks": [{"position": 2}]},
    {"type": "number_line", "min": 1, "max": 1},
    {"type": "number_line", "min": 0, "max": 1, "ticks": 4, "tick_labels": ["0", "1"]},
    {"type": "figur", "punkte": {"A": [0, 0]}, "seiten": [{"von": "A", "nach": "Z"}]},
    {"type": "figur", "punkte": {"A": [0, 0]}, "rechte_winkel": ["Q"]},
    {"type": "figur", "punkte": {"A": [0, 0], "B": [6, 0], "C": [6, 4]},
     "seiten": [{"von": "A", "nach": "B", "label": "6 cm"},
                {"von": "B", "nach": "C", "label": "5 cm"}], "massstabsgetreu": True},
    {"type": "saeulendiagramm", "kategorien": ["a"], "werte": [4, 5]},
    {"type": "saeulendiagramm", "kategorien": ["a"], "werte": [11], "achse_max": 10},
]


@pytest.mark.parametrize("bild", GUTE_BILDER)
def test_valid_visuals(bild):
    d = lesson()
    d["shared"]["p1"]["loesung"]["visual"] = bild
    assert regeln(d) == []


@pytest.mark.parametrize("bild", SCHLECHTE_BILDER)
def test_invalid_visuals_also_inside_loesung(bild):
    d = lesson()
    d["shared"]["p1"]["loesung"]["visual"] = [bild]
    assert set(regeln(d)) == {P.REGEL_ABBILDUNG}


def test_bruch_ungesetzt():
    d = lesson()
    d["shared"]["p1"]["student"] = "Vergleiche 3/4 mit ⟦2/3⟧?"
    assert regeln(d) == [P.REGEL_BRUCH]


@pytest.mark.parametrize("text", [
    "Schuljahr 2026/27", "am 3/4/2026", "⟦3/4⟧ und 2⟦1/2⟧", "BGBl. II Nr. 178/2025",
    "Schuljahr 26/27",
])
def test_bruch_no_false_alarm(text):
    d = lesson()
    schueler(d).insert(0, {"type": "paragraph", "text": text})
    assert regeln(d) == []


def test_bruch_ignored_outside_mathematics():
    d = lesson()
    del d["shared"]["kompetenz"]["kompetenz_id"]
    d["shared"]["subject"] = "Musik"
    schueler(d).insert(0, {"type": "paragraph", "text": "Der 3/4 Takt"})
    assert regeln(d) == []


# --- mode 2 ----------------------------------------------------------------


def test_aufgabenblatt_tags_and_no_leak():
    d = lesson()
    d["shared"]["p1"]["teacher"] = "GEHEIM-LEHRER"
    d["shared"]["p1"]["loesung"] = {
        "ergebnis": "GEHEIM-ERGEBNIS", "rechenweg": ["GEHEIM-WEG"],
        "erwartung": "GEHEIM-ERWARTUNG", "pruefung": ["GEHEIM-PRUEFUNG"],
        "typische_fehler": [{"antwort": "GEHEIM-FEHLER", "deutet_auf": "GEHEIM-DEUTUNG"}],
        "visual": {"type": "bruchstreifen", "label": "GEHEIM-BILD",
                   "streifen": [{"teile": 3}]}}
    d["shared"]["nur_loesung"] = {"loesung": {"ergebnis": "GEHEIM-NUR"}}
    d["shared"]["liste"] = [{"text": "sichtbar", "loesung": "GEHEIM-LISTE"}]
    d["shared"]["block"] = {"type": "paragraph", "text": "Hallo", "teacher": "GEHEIM-BLOCK",
                            "loesung": {"ergebnis": "GEHEIM-BLOCKLOESUNG"}}
    schueler(d).extend([
        fs("nur_loesung"), fs("liste"), fs("block"),
        {"type": "loesung", "key": "p1", "label": "GEHEIM-LABEL"},
        {"type": "figur", "punkte": {"A": [0, 0]}, "beschreibung": "GEHEIM-ALT"},
        {"type": "table", "headers": ["Kopf"], "rows": [["Zelle"]]},
        {"type": "number_line", "min": 0, "max": 1, "ticks": 4,
         "marks": [{"position": "3/4", "label": "A"}]}])
    text = P.aufgabenblatt(d)
    assert "GEHEIM" not in text
    assert "[p1] 1." in text and "[p2] 2." in text
    for sichtbar in ("Arbeitsblatt", "Vergleiche", "Hallo", "Zelle", "ohne KI",
                     "Strich 3 von 4", "[Antwortfeld]"):
        assert sichtbar in text
    assert "3/4 und" not in text  # fraction tokens stay as written
    assert text.index("[p1]") < text.index("[p2]")


def test_aufgabenblatt_several_documents():
    d = lesson()
    zweites = copy.deepcopy(d["documents"][1])
    zweites["id"] = "blatt_b"
    d["documents"].append(zweites)
    text = P.aufgabenblatt(d)
    assert "Dokument: blatt " in text and "Dokument: blatt_b" in text
    assert "Dokument:" not in P.aufgabenblatt(d, "blatt_b")
    with pytest.raises(ValueError):
        P.aufgabenblatt(d, "plan")


# --- mode 3 ----------------------------------------------------------------


@pytest.mark.parametrize("soll, ist, status", [
    ("⟦3/4⟧", "3/4", P.GLEICH), ("⟦3/4⟧", "0,75.", P.GLEICH), ("3/4", "6/8", P.GLEICH),
    ("2⟦1/2⟧ cm", "2,5 cm", P.GLEICH), ("1.000 m", "1000 m", P.GLEICH),
    ("Gruppe Rot.", "gruppe  rot", P.GLEICH), ("3/4", "2/3", P.ABWEICHUNG),
    ("5 cm", "5 m", P.ABWEICHUNG), ("1.000", "1", P.ABWEICHUNG),
    ("3/4 l", "3/4", P.VON_HAND), ("Gruppe Rot", "Gruppe Blau", P.VON_HAND),
    ("3/4 und 2/3", "0,75 und 2/3", P.VON_HAND),
])
def test_vergleiche(soll, ist, status):
    assert P.vergleiche(soll, ist) == status


def status_von(blind, d=None):
    return {e["key"]: e["status"] for e in P.blindvergleich(d or lesson(), blind)}


def test_blind_statuses():
    ok = {"p1": {"ergebnis": "0,75", "unklar": ""}, "p2": {"ergebnis": "Nenner 12"}}
    assert status_von(ok) == {"p1": P.GLEICH, "p2": P.VON_HAND}
    assert status_von({"p1": {"ergebnis": "2/3"}}) == {"p1": P.ABWEICHUNG, "p2": P.FEHLT}
    assert status_von({"p1": {"ergebnis": "3/4", "unklar": "Welche?"}})["p1"] == P.UNKLAR
    assert [e["status"] for e in P.blindvergleich(lesson(), [ok, {"p1": "1/2"}])] == [
        P.GLEICH, P.ABWEICHUNG, P.VON_HAND]
    with pytest.raises(ValueError):
        P.blindvergleich(lesson(), "x")


def test_blind_text_never_claims_full_confirmation():
    offen = P.format_blind(P.blindvergleich(
        lesson(), {"p1": "3/4", "p2": "irgendwas"}), "x")
    assert "NICHT vollständig bestätigt" in offen and "p2" in offen
    assert "Alle Ergebnisse stimmen" not in offen


# --- CLI ---------------------------------------------------------------------


def lauf(tmp_path, daten, *args, blind=None):
    pfad = tmp_path / "lesson.json"
    pfad.write_text(daten if isinstance(daten, str) else json.dumps(daten), encoding="utf-8")
    cmd = [sys.executable, str(SKRIPT), str(pfad), *args]
    if blind is not None:
        (tmp_path / "blind.json").write_text(blind, encoding="utf-8")
        cmd += ["--blind", str(tmp_path / "blind.json")]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=30)


def test_cli_exit_codes(tmp_path):
    assert lauf(tmp_path, lesson()).returncode == 0
    kaputt = lesson()
    del kaputt["documents"][2]
    r = lauf(tmp_path, kaputt, "--json")
    assert r.returncode == 1
    assert json.loads(r.stdout)[0]["regel"] == P.REGEL_BLATT_FEHLT
    for unlesbar in ("{", "[]", "{}", "[" * 100000):
        assert lauf(tmp_path, unlesbar).returncode == 2
    assert lauf(tmp_path, lesson(), "--aufgabenblatt").returncode == 0
    assert lauf(tmp_path, lesson(), "--aufgabenblatt", "--dokument", "x").returncode == 2
    assert subprocess.run([sys.executable, str(SKRIPT), str(tmp_path / "fehlt.json")],
                          capture_output=True).returncode == 2


def test_cli_blind_exit_codes(tmp_path):
    hand = json.dumps({"p1": {"ergebnis": "3/4"}, "p2": {"ergebnis": "Text"}})
    assert lauf(tmp_path, lesson(), blind=hand).returncode == 0
    falsch = json.dumps({"p1": {"ergebnis": "1/4"}, "p2": {"ergebnis": "Text"}})
    assert lauf(tmp_path, lesson(), blind=falsch).returncode == 1
    assert lauf(tmp_path, lesson(), blind="{}").returncode == 1
    assert lauf(tmp_path, lesson(), blind="nein").returncode == 2


@pytest.mark.parametrize("block, fehlerhaft", [
    ({"type": "bruchstreifen", "streifen": [{"teile": 4, "gefaerbt": 2, "label": "⟦3/4⟧"}]}, True),
    ({"type": "bruchstreifen", "streifen": [{"teile": 4, "gefaerbt": 3, "label": "⟦3/4⟧"}]}, False),
    ({"type": "bruchstreifen", "streifen": [{"teile": 4, "label": "⟦3/4⟧"}]}, False),
    ({"type": "figur", "punkte": {"A": [0, 0], "B": [4, 1], "C": [0, 3]}, "rechte_winkel": ["A"],
      "seiten": [{"von": "A", "nach": "B"}, {"von": "C", "nach": "A"}]}, True),
    ({"type": "figur", "punkte": {"A": [0, 0], "B": [4, 0], "C": [0, 3]}, "rechte_winkel": ["A"],
      "seiten": [{"von": "A", "nach": "B"}, {"von": "C", "nach": "A"}]}, False),
])
def test_drawing_must_not_contradict_its_own_labels(block, fehlerhaft):
    meldungen = list(P._VISUAL_PRUEFER[block["type"]](block))
    assert bool(meldungen) is fehlerhaft, meldungen


def test_punctuation_between_words_is_not_a_difference():
    assert P.vergleiche("Umfang: 20 cm, Fläche: 24 cm²", "Umfang 20 cm Fläche 24 cm²") == P.GLEICH
    assert P.vergleiche("Umfang: 20 cm", "Umfang 21 cm") != P.GLEICH
    assert P.vergleiche("1,5", "15") == P.ABWEICHUNG
