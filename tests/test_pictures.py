"""Pictures: path reading, the shipped library, the blocks built on it, credits and photos."""
from __future__ import annotations

import base64
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugin/skills/at-unterrichtsplanung/scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "plugin/scripts"))

import bilder as bilder_cli  # noqa: E402
import pictures  # noqa: E402
import pruefe_aufgaben  # noqa: E402
from lesson_common import PICTURE_CREDIT, footer_text  # noqa: E402
from render_lesson_docx import render as render_docx  # noqa: E402
from render_lesson_html import render as render_html  # noqa: E402
from visuals import build_drawing  # noqa: E402

WORDS = pictures.words()
SHAPES = pictures._shapes()
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5E"
                       "rkJggg==")


def doc(*blocks, **extra):
    return {"title": "T", "audience": "student", "sections": [{"blocks": list(blocks)}], **extra}


# ---- path data ---------------------------------------------------------------------------

@pytest.mark.parametrize("data, expected", [
    ("M1 2L3 4Z", [("M", 1, 2), ("L", 3, 4), ("Z",)]),
    ("m1 2 3 4h1v-1", [("M", 1, 2), ("L", 4, 6), ("L", 5, 6), ("L", 5, 5)]),
    ("M0,0c1-1,2-1,3,0s2,1,3,0", [("M", 0, 0), ("C", 1, -1, 2, -1, 3, 0),
                                  ("C", 4, 1, 5, 1, 6, 0)]),
    ("M0 0L1 0ZL5 5", [("M", 0, 0), ("L", 1, 0), ("Z",), ("L", 5, 5)]),
])
def test_parse_path(data, expected):
    assert pictures.parse_path(data) == expected


def test_arc_with_glued_flags_stays_on_the_circle():
    cmds = pictures.parse_path("M10 0A10 10 0 11-10 0")
    assert cmds == pictures.parse_path("M10 0A10 10 0 1 1 -10 0")
    for c in cmds:
        assert math.hypot(*c[-2:]) == pytest.approx(10, abs=1e-6)


@pytest.mark.parametrize("bad", ["L1 1", "M1", "M1 1 X 2 2", "1 2", "M1 1L2"])
def test_parse_path_rejects_garbage(bad):
    with pytest.raises(ValueError):
        pictures.parse_path(bad)


# ---- library -------------------------------------------------------------------------------

def test_library_is_complete_and_consistent():
    assert len(WORDS) > 400 and WORDS.keys() == SHAPES.keys()
    for key, e in WORDS.items():
        assert key == e["wort"].lower()
        assert e["artikel"] in ("", "der", "die", "das")
        assert bool(e["artikel"]) == bool(e["plural"]), key
        for style in ("farbe", "linie"):
            assert SHAPES[key][style], key
            _, (x0, y0, x1, y1) = pictures._raw(key, style == "linie")
            assert -4 <= x0 < x1 <= 76 and -4 <= y0 < y1 <= 76, key


@pytest.mark.parametrize("key, article, plural", [
    ("sessel", "der", "Sessel"), ("paradeiser", "der", "Paradeiser"), ("keks", "das", "Kekse"),
    ("polster", "der", "Pölster"), ("semmel", "die", "Semmeln"), ("ei", "das", "Eier"),
    ("schultasche", "die", "Schultaschen")])
def test_austrian_words(key, article, plural):
    assert (WORDS[key]["artikel"], WORDS[key]["plural"]) == (article, plural)


def test_every_source_is_licensed():
    text = (ROOT / "plugin/data/bilder/LICENSE.md").read_text(encoding="utf-8")
    assert "CC BY-SA 4.0" in text and "OpenMoji" in (ROOT / "NOTICE").read_text(encoding="utf-8")
    for e in WORDS.values():
        assert e["quelle"] == "eigen" or e["quelle"].startswith("openmoji:")


# ---- blocks -----------------------------------------------------------------------------------

GOOD = [
    {"type": "bilder", "bilder": ["igel", "der Fuchs", "Reh"], "beschriftung": "linie"},
    {"type": "bilder", "bilder": ["igel", "eule"], "beschriftung": "artikelwahl"},
    {"type": "karten", "artikelfarben": True, "karten": [{"text": "der Hund"}]},
    {"type": "bilder", "bilder": ["igel"], "beschriftung": "mehrzahl", "stil": "umriss"},
    {"type": "menge", "bild": "apfel", "anzahl": 13},
    {"type": "menge", "bild": "apfel", "gruppen": [3, 3, 3]},
    {"type": "menge", "mengen": [{"bild": "apfel", "anzahl": 13}, {"bild": "igel", "anzahl": 4}]},
    {"type": "bildwoerter", "woerter": [{"bild": "dachs", "text": "ein Tier"},
                                        {"wort": "der Winterschlaf"}]},
    {"type": "karten", "karten": [{"bild": "hund", "text": "der Hund"}, {"text": "wau"}]},
    {"type": "bildszene", "hintergrund": "zimmer", "teile": [
        {"bild": "tisch", "x": 40, "y": 62, "groesse": 24},
        {"bild": "katze", "wo": "unter", "bezug": "tisch", "groesse": 11}],
     "beschriftungen": [{"ziel": "tisch", "ort": [100, 20]}]},
    {"type": "bildszene", "teile": [{"pfad": "M10 10H40V40H10Z", "fuellung": "#92D3F5"}]},
]


@pytest.mark.parametrize("width", [470, 230])
@pytest.mark.parametrize("blk", GOOD, ids=lambda b: b["type"])
def test_good_blocks_draw_within_the_width(blk, width):
    d = build_drawing(blk, width)
    assert not d.error and d.items and d.alt
    assert d.width <= width + 0.5


@pytest.mark.parametrize("blk, reason", [
    ({"type": "bilder", "bilder": ["quastenflosser"]}, "gibt es nicht"),
    ({"type": "bilder", "bilder": []}, "Einträge"),
    ({"type": "bilder", "bilder": ["milch"], "beschriftung": "mehrzahl"}, "keine Mehrzahl"),
    ({"type": "bilder", "bilder": ["schwimmen"], "beschriftung": "artikel"}, "keinen Artikel"),
    ({"type": "menge", "bild": "apfel", "anzahl": 0}, "anzahl"),
    ({"type": "menge", "bild": "apfel", "anzahl": True}, "anzahl"),
    ({"type": "bildszene", "teile": [{"bild": "igel", "x": 1}]}, "ragt aus der Szene"),
    ({"type": "bildszene", "teile": [{"bild": "igel", "wo": "unter", "bezug": "haus"}]}, "vorher"),
    ({"type": "bildszene", "teile": [{"bild": "haus", "x": 50, "y": 60},
                                     {"bild": "igel", "wo": "unter", "bezug": "haus"}]},
     "kein Platz"),
    ({"type": "bildszene", "teile": [{"bild": "haus", "x": 50, "y": 60, "groesse": 40},
                                     {"bild": "igel", "wo": "hinter", "bezug": "haus",
                                      "groesse": 10}]}, "nicht zu sehen"),
    ({"type": "bildszene", "teile": [{"pfad": "M1 1 quatsch"}]}, "Pfad"),
    ({"type": "karten", "karten": [{"text": "a"}] * 40}, "zu hoch"),
])
def test_bad_blocks_give_a_reason_and_the_checker_reports_it(blk, reason):
    assert reason in build_drawing(blk, 470).error
    assert any(reason in r for r in pruefe_aufgaben._VISUAL_PRUEFER[blk["type"]](blk))


def _scene_boxes(relation, **item):
    order, done = ["tisch"], {"tisch": ("tisch", 100.0, 100.0, 80.0, 60.0)}
    box = pictures.Box(20, 20)
    x, y, at = pictures._place({"wo": relation, "bezug": "tisch", "bild": "x", **item}, box, done,
                               order)
    return x, y, at


def test_relations_are_where_the_word_says():
    assert _scene_boxes("auf")[1] + 20 == pytest.approx(101)  # stands on the top edge
    x, y, _ = _scene_boxes("unter")
    assert 100 < x and x + 20 < 180 and y + 20 == 160 and y > 100 + 60 * 0.2
    assert _scene_boxes("links")[0] + 20 < 100
    assert _scene_boxes("rechts")[0] > 180
    assert _scene_boxes("über")[1] + 20 < 100


def test_what_is_in_or_behind_is_drawn_first():
    order, done = ["schachtel"], {"schachtel": ("schachtel", 0.0, 50.0, 60.0, 40.0)}
    assert pictures._place({"wo": "in", "bezug": "schachtel", "bild": "x"}, pictures.Box(30, 40),
                           done, order)[2] == 0
    assert pictures._place({"wo": "hinter", "bezug": "schachtel", "bild": "x"},
                           pictures.Box(30, 60), done, order)[2] == 0


def test_naming_task_does_not_give_the_answer_away():
    html = render_html(doc({"type": "bilder", "bilder": ["igel"], "beschriftung": "linie"}))
    assert "Igel" not in html


# ---- credit and photos ------------------------------------------------------------------------------

def test_credit_only_where_library_pictures_are_shown(tmp_path):
    shown = doc({"type": "group", "blocks": [{"type": "menge", "bild": "apfel", "anzahl": 2}]})
    own = doc({"type": "bilder", "bilder": ["tisch"]})
    assert PICTURE_CREDIT in footer_text(shown)
    assert PICTURE_CREDIT in footer_text({**shown, "footer_note": "Meine Schule"})
    assert "OpenMoji" not in footer_text(own)
    assert "OpenMoji" not in footer_text(doc({"type": "paragraph", "text": "Igel"}))
    assert PICTURE_CREDIT in render_html(shown)
    render_docx(shown, str(tmp_path / "a.docx"))
    import zipfile
    with zipfile.ZipFile(tmp_path / "a.docx") as z:
        parts = {n: z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(".xml")}
    assert any("OpenMoji" in t for n, t in parts.items() if "footer" in n)
    assert "a:cubicBezTo" in parts["word/document.xml"]


def test_photo(tmp_path):
    file = tmp_path / "beet.png"
    file.write_bytes(PNG)
    blk = {"type": "foto", "pfad": str(file), "beschreibung": "Ein Hochbeet", "quelle": "eigenes Foto"}
    html = render_html(doc(blk))
    assert "data:image/png;base64," in html and "Foto: eigenes Foto" in html
    render_docx(doc(blk), str(tmp_path / "a.docx"))
    for broken, reason in (({"quelle": ""}, "quelle"), ({"beschreibung": ""}, "beschreibung"),
                           ({"pfad": "fehlt.png"}, "nicht gefunden")):
        assert "[Abbildung fehlerhaft" in render_html(doc({**blk, **broken}))
        assert any(reason in r for r in pruefe_aufgaben._VISUAL_PRUEFER["foto"]({**blk, **broken}))


# ---- search tool and build ------------------------------------------------------------------------------

def test_search(capsys):
    assert bilder_cli.main(["Stuhl", "die Tomate"]) == 0
    out = capsys.readouterr().out
    assert "der Sessel" in out and "der Paradeiser" in out
    assert bilder_cli.main(["quastenflosser"]) == 1
    assert "KEIN BILD" in capsys.readouterr().out


def test_dictionary_source_matches_shipped_data():
    sys.path.insert(0, str(ROOT / "data-pipeline"))
    import build_bilder
    assert build_bilder.woerterbuch()[0] == WORDS


def test_every_key_in_the_reference_exists():
    import re
    text = (ROOT / "plugin/skills/at-unterrichtsplanung/references/bilder.md").read_text("utf-8")
    keys = re.findall(r'"(?:bild|bezug)": "([^"]+)"', text)
    for m in re.findall(r'"bilder": \[([^\]]+)\]', text):
        keys += re.findall(r'"([^"]+)"', m)
    assert keys and all(k in WORDS for k in keys)
