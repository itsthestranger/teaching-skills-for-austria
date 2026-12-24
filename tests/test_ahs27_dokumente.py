"""Documents for the AHS from 2027/28: anchored in its own curriculum, never mixed with the Mittelschule."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin" / "scripts"))
import kompetenz as K  # noqa: E402
import pruefe_verankerung as P  # noqa: E402
import uebungen  # noqa: E402

BEISPIELE = [ROOT / f"plugin/skills/{s}/references/example_lesson.json" for s in ("at-unterrichtsplanung", "at-differenzierung")]


def bezug(kid: str) -> dict:
    k = K.kompetenz_nach_id(kid)
    return {"type": "kompetenzbezug", "kompetenz_id": kid, "text": K.voller_wortlaut(k), "quelle": k["provenienz"]}


def fuer_die_ahs(daten):
    """The same lesson planned for an AHS class in 2027/28: IDs, wording, source and items of its curriculum."""
    texte = {}
    for fach in "DEM":
        for k in K.finde_kompetenz(f"SEK1.{fach}"):
            neu = k["id"].replace("LP23", "AHS27")
            texte |= {a["text"]: b["text"] for a, b in zip(K.finde_anwendungsbereiche(k["id"]), K.finde_anwendungsbereiche(neu))}

    def wandle(x):
        if isinstance(x, dict):
            if x.get("type") == "kompetenzbezug":
                return {**{k: wandle(v) for k, v in x.items()}, **bezug(x["kompetenz_id"].replace("LP23.SEK1", "AHS27.SEK1"))}
            if x.get("nor") == "NOR40271471":   # source of a block without an ID
                return bezug("AT.AHS27.SEK1.M.ZAHLEN.K1.01")["quelle"]
            return {k: wandle(v) for k, v in x.items()}
        if isinstance(x, list):
            return [wandle(v) for v in x]
        return texte.get(x, x.replace("AT.LP23.SEK1", "AT.AHS27.SEK1")) if isinstance(x, str) else x
    return wandle(copy.deepcopy(daten))


def regeln(daten) -> set[str]:
    return {v.regel for v in P.pruefe_daten(daten)}


@pytest.mark.parametrize("pfad", BEISPIELE, ids=lambda p: p.parent.parent.name)
def test_a_lesson_for_the_ahs_is_anchored_in_its_curriculum(pfad):
    daten = fuer_die_ahs(json.loads(pfad.read_text(encoding="utf-8")))
    assert "AT.AHS27.SEK1" in json.dumps(daten) and "NOR40271471" not in json.dumps(daten)
    assert regeln(daten) == set()


@pytest.mark.parametrize("pfad", BEISPIELE, ids=lambda p: p.parent.parent.name)
def test_one_id_of_the_other_curriculum_is_found(pfad):
    daten = fuer_die_ahs(json.loads(pfad.read_text(encoding="utf-8")))
    daten["shared"]["fremd"] = {"type": "paragraph", "text": "Baut auf AT.LP23.SEK1.M.ZAHLEN.K1.01 auf."}
    assert regeln(daten) == {P.REGEL_LEHRPLAENE_VERMISCHT}


def test_a_block_with_only_the_source_of_the_other_curriculum_is_found():
    original = json.loads(BEISPIELE[0].read_text(encoding="utf-8"))
    ahs = bezug("AT.AHS27.SEK1.M.ZAHLEN.K1.01")
    block = {"type": "herkunftsblock", "amtlich": True, "quelle": bezug("AT.LP23.SEK1.M.ZAHLEN.K1.01")["quelle"], "blocks": []}
    assert regeln(original) == set() and regeln([ahs, block]) == {P.REGEL_LEHRPLAENE_VERMISCHT}


def test_the_other_wording_or_source_under_an_id_is_found():
    """Every one of the 119 competences: also where both word it the same, the source gives it away."""
    for fach in "DEM":
        for k in K.finde_kompetenz(f"AHS27.{fach}"):
            neu, ms = bezug(k["id"]), bezug(k["id"].replace("AHS27", "LP23"))
            assert regeln([neu]) == regeln([ms]) == set()
            assert P.REGEL_PROVENIENZ_VERAENDERT in regeln([{**ms, "kompetenz_id": k["id"]}])
            assert P.REGEL_PROVENIENZ_VERAENDERT in regeln([{**neu, "kompetenz_id": ms["kompetenz_id"]}])
            if neu["text"] != ms["text"]:
                assert regeln([{**neu, "text": ms["text"]}]) == {P.REGEL_ZITAT_NICHT_WORTGETREU}


def test_primary_competences_may_stand_next_to_either():
    prim = bezug(K.finde_kompetenz("PRIM.M")[0]["id"])
    for fach in ("SEK1.M", "AHS27.M"):
        assert regeln([prim, bezug(K.finde_kompetenz(fach)[0]["id"])]) == set()


def test_practice_sheet_for_the_ahs():
    order = {"titel": "Brüche", "grade": "2. Klasse", "fach": "AHS27.M", "kompetenz_id": "AT.AHS27.SEK1.M.ZAHLEN.K2.02",
             "uebungen": [{"typ": "rechnen", "anzahl": 6}]}
    text = json.dumps(uebungen.build(order), ensure_ascii=False)
    assert "NOR40281732" in text and "NOR40271471" not in text
    del order["kompetenz_id"]
    assert uebungen.build(order)["shared"]["grade"] == "6. Schulstufe"
