"""How binding an application item is: the word "allenfalls" makes only its own part optional."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin" / "scripts"))
import kompetenz as K  # noqa: E402
import pruefe_verankerung as P  # noqa: E402

A = "AT.LP23.SEK1.M.AB."
#: Every item the dataset flags as not binding, read one by one in the curriculum text. A change here
#: means the curriculum or the rule changed: read the text again before editing.
NEIN = {A + i for i in (
    "FIGUREN.K1.07", "FIGUREN.K2.13", "FIGUREN.K2.14", "FIGUREN.K2.15", "FIGUREN.K3.03", "FIGUREN.K3.07",
    "FIGUREN.K3.13", "FIGUREN.K4.07", "FIGUREN.K4.09", "VARIABLEN.K4.03", "VARIABLEN.K4.13")}
TEILWEISE = {A + i for i in (
    "DATEN.K2.05", "FIGUREN.K1.14", "FIGUREN.K1.18", "FIGUREN.K1.21", "FIGUREN.K2.05", "FIGUREN.K3.02",
    "FIGUREN.K3.06", "FIGUREN.K3.11", "FIGUREN.K4.04", "FIGUREN.K4.05", "FIGUREN.K4.13", "VARIABLEN.K3.10",
    "VARIABLEN.K3.12", "VARIABLEN.K3.14", "ZAHLEN.K1.08", "ZAHLEN.K1.10", "ZAHLEN.K2.01", "ZAHLEN.K2.02",
    "ZAHLEN.K2.03", "ZAHLEN.K2.17", "ZAHLEN.K4.02")}
ALLE = [(k["id"], i) for k in K.finde_kompetenz("SEK1.M") for i in K.finde_anwendungsbereiche(k["id"])]


def test_all_flagged_items_are_classified_as_read():
    found = {wert: {i["id"] for _, i in ALLE if i["verbindlichkeit"] == wert} for wert in ("ja", "teilweise", "nein")}
    assert found["nein"] == NEIN and len(NEIN) == 11
    assert found["teilweise"] == TEILWEISE and len(TEILWEISE) == 21
    assert len(found["ja"]) == 166
    assert all(i["verbindlich"] is (i["verbindlichkeit"] == "ja") for _, i in ALLE)
    assert all("allenfalls" not in i["text"].lower() for _, i in ALLE if i["verbindlichkeit"] == "ja")


def test_the_new_ahs_curriculum_marks_the_same_items():
    ahs = {i["id"]: i["verbindlichkeit"] for k in K.finde_kompetenz("AHS27.M") for i in K.finde_anwendungsbereiche(k["id"])}
    assert ahs == {i["id"].replace("AT.LP23.", "AT.AHS27."): i["verbindlichkeit"] for _, i in ALLE}


def test_other_subjects_have_only_binding_items():
    for fach in set(K.ALLE_FAECHER) - {"SEK1.M", "AHS27.M"}:
        for k in K.finde_kompetenz(fach):
            assert all(i["verbindlichkeit"] == "ja" for i in K.finde_anwendungsbereiche(k["id"]))


def test_partly_optional_items_are_core_and_enrichment():
    for kid in {kid for kid, _ in ALLE}:
        core = {i["id"] for i in K.finde_anwendungsbereiche(kid, nur_verbindlich=True)}
        extra = {i["id"] for i in K.finde_anwendungsbereiche(kid, nur_verbindlich=False)}
        assert core & extra <= TEILWEISE and not core & NEIN and extra <= TEILWEISE | NEIN
        assert {i["id"]: i["verbindlichkeit"] for i in K.finde_differenzierung(kid)["enrichment_items"]} == {
            i: "nein" if i in NEIN else "teilweise" for i in extra}


def test_nested_items_say_it_too():
    k = K.kompetenz_nach_id("AT.LP23.SEK1.M.ZAHLEN.K2.01")
    assert [i["verbindlichkeit"] for i in k["anwendungsbereiche"]] == ["teilweise", "teilweise", "teilweise", "ja"]


def _rules(kid: str, label: str, text: str) -> list[str]:
    k = K.kompetenz_nach_id(kid)
    anchor = {"type": "kompetenzbezug", "kompetenz_id": kid, "text": K.voller_wortlaut(k), "quelle": k["provenienz"]}
    return [v.regel for v in P.pruefe_daten([anchor, {"type": "list", "label": label, "items": [text]}])]


BINDEND, OPTIONAL = "Verbindliche Anwendungsbereiche", "Optionale Erweiterung (allenfalls, nicht verpflichtend)"


@pytest.mark.parametrize("wert, label, regel", [
    ("ja", BINDEND, None),
    ("ja", OPTIONAL, P.REGEL_VERBINDLICH_ALS_OPTIONAL),
    ("ja", P.LABEL_TEILWEISE, P.REGEL_VERBINDLICH_ALS_OPTIONAL),
    ("teilweise", BINDEND, None),
    ("teilweise", OPTIONAL, P.REGEL_VERBINDLICH_ALS_OPTIONAL),
    ("teilweise", P.LABEL_TEILWEISE, P.REGEL_KERN_FEHLT),
    ("teilweise", f"{BINDEND} {P.ZUSATZ_VERBINDLICH}", None),
    ("ja", f"{BINDEND} {P.ZUSATZ_VERBINDLICH}", None),
    ("nein", f"{BINDEND} {P.ZUSATZ_VERBINDLICH}", P.REGEL_OPTIONAL_ALS_VERBINDLICH),
    ("ja", "Nicht verbindlich", P.REGEL_VERBINDLICH_ALS_OPTIONAL),
    ("teilweise", "Unverbindliche Erweiterung", P.REGEL_VERBINDLICH_ALS_OPTIONAL),
    ("nein", "Nicht verbindlich", None),
    ("nein", "Zum Teil optional", P.REGEL_OPTIONAL_ALS_VERBINDLICH),
    ("ja", "Teilweise verbindlich", P.REGEL_VERBINDLICH_ALS_OPTIONAL),
    ("nein", BINDEND, P.REGEL_OPTIONAL_ALS_VERBINDLICH),
    ("nein", OPTIONAL, None),
    ("nein", P.LABEL_TEILWEISE, P.REGEL_OPTIONAL_ALS_VERBINDLICH),
])
def test_checker_on_every_kind_under_every_label(wert, label, regel):
    for kid, item in ALLE:
        if item["verbindlichkeit"] == wert:
            assert _rules(kid, label, item["text"]) == ([regel] if regel else []), item["id"]


def test_partly_optional_item_may_stand_in_both_lists():
    kid, item = next((k, i) for k, i in ALLE if i["id"] == A + "ZAHLEN.K2.01")
    k = K.kompetenz_nach_id(kid)
    anchor = {"type": "kompetenzbezug", "kompetenz_id": kid, "text": K.voller_wortlaut(k), "quelle": k["provenienz"]}
    blocks = [{"type": "list", "label": lb, "items": [item["text"]]} for lb in (P.LABEL_TEILWEISE, BINDEND)]
    assert P.pruefe_daten([anchor, *blocks]) == []
    assert [v.regel for v in P.pruefe_daten([anchor, blocks[0]])] == [P.REGEL_KERN_FEHLT]


def test_a_label_claiming_both_is_still_refused():
    assert P._labelart("Verbindliche und optionale Inhalte") == "vermischt"
    assert P._labelart("Verbindlich und nicht verbindlich") == "vermischt"
    assert P._labelart("Ablauf der Stunde") is None


def test_checker_still_wants_the_whole_text():
    kid, item = next((k, i) for k, i in ALLE if i["id"] == A + "ZAHLEN.K2.01")
    core, extra = item["text"].split("; ", 1)
    assert _rules(kid, BINDEND, core) == [P.REGEL_ERFUNDENES_VERBINDLICHES_ITEM]
    assert _rules(kid, P.LABEL_TEILWEISE, extra) == [P.REGEL_ERFUNDENES_OPTIONALES_ITEM]


def test_skills_name_the_label_the_checker_knows():
    for name in ("at-unterrichtsplanung/SKILL.md", "at-differenzierung/SKILL.md",
                 "at-differenzierung/references/mathematik.md"):
        assert P.LABEL_TEILWEISE in (ROOT / "plugin/skills" / name).read_text(encoding="utf-8"), name
    for name in ("at-unterrichtsplanung/SKILL.md", "at-differenzierung/SKILL.md"):
        assert P.ZUSATZ_VERBINDLICH in (ROOT / "plugin/skills" / name).read_text(encoding="utf-8"), name
    for name in ("at-unterrichtsplanung", "at-differenzierung"):
        text = (ROOT / "plugin/skills" / name / "references/example_lesson.json").read_text(encoding="utf-8")
        assert P.pruefe_daten(json.loads(text)) == []
