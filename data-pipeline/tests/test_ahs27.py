"""The AHS curriculum in force from 1 September 2027 (NOR40281732), shipped as ``AHS27.D/E/M``.

It holds the competences of the Mittelschule in slightly different wording. These tests pin what was found
when both were compared on 2026-12-24, and what must never happen: one curriculum quoted under the ID or the
source of the other, or a formula image of the other shown.

Offline, from the committed fixtures and the shipped data.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import jsonschema
import pytest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DATA = ROOT / "plugin" / "data"
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "schema"), str(ROOT / "plugin" / "scripts")]

import build_dataset as B  # noqa: E402
import fetch_ris_resources as F  # noqa: E402
import id_schema as ID  # noqa: E402
import kompetenz as K  # noqa: E402
import parse_lehrplan as P  # noqa: E402
import validate_dataset as V  # noqa: E402

NEU, MS = "NOR40281732", "NOR40271471"
FIXTURE = {"M": "ahs27_mathematik.xml", "D": "ahs27_deutsch.xml", "E": "ahs27_fremdsprache.xml"}
MANIFEST = json.loads((HERE.parent / "resources" / "manifest.json").read_text(encoding="utf-8"))
REGISTRY = json.loads((DATA / "abbildungen" / "registry.json").read_text(encoding="utf-8"))


def docs(shard: str) -> dict[str, dict]:
    folder = DATA / "kompetenzen" / Path(*shard.lower().split("."))
    return {p.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))}


def records(shard: str) -> dict[str, dict]:
    """Every competence and application item by ID, without the nested items."""
    out: dict[str, dict] = {}

    def walk(x):
        if isinstance(x, dict):
            if "id" in x and "text" in x:
                out[x["id"]] = {k: v for k, v in x.items() if k != "anwendungsbereiche"}
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for name, doc in docs(shard).items():
        if name != "index.json":
            walk(doc)
    return out


# --- the shipped files are what the source says ----------------------------------------------------------------

@pytest.mark.parametrize("fach", "DEM")
def test_shipped_files_are_rebuilt_from_the_committed_extract(fach):
    spec = P.SUBJECT_SPECS[f"AHS27.{fach}"]
    result = P.parse_lehrplan(HERE / "fixtures" / FIXTURE[fach], spec)
    assert P.actual_counts(result) == P.ERWARTET_BY_SPEC[spec.schluessel]
    parts = B.build_parts(result, spec, MANIFEST, REGISTRY)
    assert {**parts, "index.json": B.build_index(spec, parts)} == docs(spec.schluessel)
    # one known message per run of the parser: the list of processes in the competence model has no class
    erlaubt = {"liste_ohne_kontext": 1, "join_fuzzy": 3, "kompetenz_ohne_anwendungsblock": 2} if fach == "M" else (
        {"anwendungsbereiche_prosa": 4} if fach == "E" else {})
    assert {a: len(result.issues.by_art(a)) for a in {i.art for i in result.issues}} == erlaubt


@pytest.mark.parametrize("fach", "DEM")
def test_meta_names_source_and_validity(fach):
    for name, doc in docs(f"AHS27.{fach}").items():
        meta = doc["meta"]
        assert meta["provenienz"]["nor"] == NEU and "323/2026" in meta["lehrplan_fassung"], name
        assert meta["geltung"]["ab"] == MANIFEST["ahs"]["inkrafttretensdatum"] == "2027-09-01"
        assert meta["geltung"]["schulart"] == "ahs" and "Abs. 33 Z 1" in meta["geltung"]["fundstelle"]
        assert "Standard AHS" not in json.dumps(doc, ensure_ascii=False)
    assert all("geltung" not in d["meta"] for d in docs(f"SEK1.{fach}").values())


# --- the comparison with the Mittelschule ----------------------------------------------------------------------

@pytest.mark.parametrize("fach", "DEM")
def test_same_records_in_the_same_order(fach):
    ms, ahs = records(f"SEK1.{fach}"), records(f"AHS27.{fach}")
    assert [i.replace("AT.LP23.", "AT.AHS27.") for i in ms] == list(ahs)
    for a, b in zip(ms.values(), ahs.values()):
        for feld in ("stufe", "ordinal", "verbindlich", "art", "bereich_name"):
            assert a.get(feld) == b.get(feld), b["id"]
        for feld in ("kompetenz_id", "vorlaeufer", "folge", "wiederholung_von"):
            assert json.dumps(a.get(feld)).replace("AT.LP23.", "AT.AHS27.") == json.dumps(b.get(feld)), b["id"]


def _kern(text: str) -> str:
    """Wording without images, final punctuation, spacing, case and the two spellings of „mit Hilfe“."""
    text = re.sub(r"⟦[^⟧]*⟧", "", text).rstrip(" ;.,").lower()
    return re.sub(r"\s+", "", text)


def test_competences_that_are_worded_differently():
    """116 of 119 say the same; three name women and men; one of the 116 has a full stop instead of a semicolon."""
    anders = {}
    for fach in "DEM":
        ms = records(f"SEK1.{fach}")
        for i, r in records(f"AHS27.{fach}").items():
            if ID.parse_id(i).__class__ is ID.KompetenzId and _kern(r["text"]) != _kern(ms[i.replace("AHS27", "LP23")]["text"]):
                anders[i.removeprefix("AT.AHS27.SEK1.")] = r["text"]
    assert set(anders) == {"D.HOERENSPRECHEN.K1.03", "D.HOERENSPRECHEN.K2.02", "E.SPRECHEN.K1.01", "M.ZAHLEN.K4.01"}
    assert "adressatinnen- und adressaten-" in anders["D.HOERENSPRECHEN.K1.03"]
    assert "adressatinnen- und adressaten-" in anders["D.HOERENSPRECHEN.K2.02"]
    assert "der Gesprächspartnerin/ des Gesprächspartners" in anders["E.SPRECHEN.K1.01"]


def test_theme_nine_is_a_different_theme():
    for fach in "DEM":
        ms, ahs = (docs(f"{s}.{fach}")["index.json"]["meta"]["uebergreifende_themen_legende"] for s in ("SEK1", "AHS27"))
        assert {n for n in ms if ms[n] != ahs[n]} == {"3", "5", "7", "9", "13"}
        assert (ms["9"], ahs["9"]) == ("Sexualpädagogik", "Wissenschaftsbildung")
        assert set(docs(f"AHS27.{fach}")["index.json"]["meta"]["uebergreifende_themen_fach"]) <= set(ahs.values())
    kid = "SEK1.D.HOERENSPRECHEN.K2.03"
    assert "Sexualpädagogik" in K.finde_uebergreifende_themen(kompetenz_id=f"AT.LP23.{kid}")
    assert "Wissenschaftsbildung" in K.finde_uebergreifende_themen(kompetenz_id=f"AT.AHS27.{kid}")
    assert {t["fach"] for t in K.finde_uebergreifende_themen(thema="Wissenschaftsbildung")} == {"AHS27.D", "AHS27.E", "AHS27.M"}


def test_four_stems_keep_the_full_stop_of_the_source():
    punkt = {i.removeprefix("AT.AHS27.SEK1.") for f in "DEM" for i, r in records(f"AHS27.{f}").items()
             if r.get("stammsatz", "").endswith(".")}
    assert punkt == {"E.LESEN.K1.01", "E.LESEN.K1.02", "E.SCHREIBEN.K1.01", "E.SCHREIBEN.K1.02"}


# --- IDs -------------------------------------------------------------------------------------------------------

def test_an_id_belongs_to_exactly_one_curriculum():
    ids = [i for s in K.ALLE_FAECHER for i in records(s)]
    assert len(ids) == len(set(ids)) == 615 + 410
    for s in K.ALLE_FAECHER:
        for i in records(s):
            assert ID.shard_schluessel(ID.parse_id(i).lehrplan, ID.parse_id(i).band, ID.parse_id(i).fach) == s
            assert K._parse_id(i)["fach_schluessel"] == s


@pytest.mark.parametrize("ident", ["AT.AHS27.PRIM.M.ZAHLENDATEN.SCH1.01", "AT.AHS28.SEK1.M.ZAHLEN.K1.01",
                                   "AT.AHS27.M.ZAHLEN.K1.01", "AT.LP23.AHS27.M.ZAHLEN.K1.01"])
def test_ids_that_must_not_exist(ident):
    with pytest.raises(ID.IdSchemaError):
        ID.parse_id(ident)
    with pytest.raises(K.KompetenzFehler):
        K.kompetenz_nach_id(ident)
    muster = json.loads((HERE.parent / "schema" / "kompetenzen.schema.json").read_text(encoding="utf-8"))
    assert not re.match(muster["$defs"]["kompetenz"]["properties"]["id"]["pattern"], ident)


def test_format_id_takes_the_curriculum():
    assert ID.format_id("SEK1", "M", "ZAHLEN", "K1", 1, "AHS27") == "AT.AHS27.SEK1.M.ZAHLEN.K1.01"
    assert ID.format_item_id("SEK1", "D", "AB", "LESEN", "K1", 1, "AHS27") == "AT.AHS27.SEK1.D.AB.LESEN.K1.01"
    for falsch in (("PRIM", "M", "OPERATIONEN", "SCH1", 1, "AHS27"), ("SEK1", "M", "ZAHLEN", "K1", 1, "XY")):
        with pytest.raises(ID.IdSchemaError):
            ID.format_id(*falsch)


def _pruefe(tmp_path: Path, aendern) -> set[str]:
    """Rules the validator reports for a changed copy of the shipped AHS mathematics."""
    ziel = tmp_path / "ahs27" / "m"
    ziel.mkdir(parents=True)
    for name, doc in docs("AHS27.M").items():
        aendern(name, doc)
        (ziel / name).write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    report = V.run_validation(tmp_path, DATA / "abbildungen" / "registry.json")
    return {f.rule for f in report.findings} - {V.RULE_SIZE_TARGET_EXCEEDED, V.RULE_INDEX_MISMATCH}


def test_validator_reports_foreign_ids_and_images(tmp_path):
    assert _pruefe(tmp_path / "a", lambda name, doc: None) == set()

    def fremde_id(name, doc):
        if name == "daten.json":
            k = doc["kompetenzbereiche"][0]["kompetenzen"][0]
            k["id"] = k["id"].replace("AHS27", "LP23")
    assert V.RULE_ID_IN_WRONG_SHARD in _pruefe(tmp_path / "b", fremde_id)

    def fremdes_bild(name, doc):
        if name == "zahlen.json":
            a = next(b for k in doc["kompetenzbereiche"][0]["kompetenzen"] for i in k["anwendungsbereiche"] for b in i["abbildungen"])
            a["pfad"] = a["pfad"].replace(NEU, MS)   # the file exists there too, with another formula
    assert _pruefe(tmp_path / "c", fremdes_bild) == {V.RULE_ABBILDUNG_WRONG_DOCUMENT}


def test_schema_accepts_the_new_meta_and_rejects_a_wrong_one():
    schema = json.loads((HERE.parent / "schema" / "kompetenzen.schema.json").read_text(encoding="utf-8"))
    doc = docs("AHS27.E")["lesen.json"]
    jsonschema.validate(doc, schema)
    doc["meta"]["geltung"]["schulart"] = "ms"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(doc, schema)


# --- images ----------------------------------------------------------------------------------------------------

def test_same_file_name_means_a_different_picture():
    """Why the document belongs into the name."""
    gleich = [n for n in REGISTRY if "/" not in n and f"{NEU}/{n}" in REGISTRY]
    assert len(gleich) > 50
    assert all(REGISTRY[n]["sha256"] != REGISTRY[f"{NEU}/{n}"]["sha256"] for n in gleich)


def test_every_image_resolves_to_the_picture_of_its_own_document():
    genutzt = {MS: set(), NEU: set()}
    for shard, nor in (("SEK1.M", MS), ("AHS27.M", NEU)):
        for i, r in records(shard).items():
            tokens = re.findall(r"⟦ABB:([^⟧]*)⟧", r["text"])
            assert [a["datei"] for a in r["abbildungen"]] == tokens, i
            for a in r["abbildungen"]:
                eintrag, datei = REGISTRY[a["datei"]], ROOT / "plugin" / a["pfad"]
                assert a["token"] == f"⟦ABB:{a['datei']}⟧" and eintrag["nor"] == nor == datei.parent.name, i
                assert hashlib.sha256(datei.read_bytes()).hexdigest() == eintrag["sha256"], i
                assert eintrag["quelle_url"].endswith(f"/{nor}/{datei.name}")
                assert MANIFEST["ahs" if nor == NEU else "mittelschule"]["images"][datei.name]["sha256"] == eintrag["sha256"]
                genutzt[nor].add(datei.name)
    assert not {a["token"] for r in records("SEK1.M").values() for a in r["abbildungen"]} \
        & {a["token"] for r in records("AHS27.M").values() for a in r["abbildungen"]}
    assert {p.name for p in (DATA / "abbildungen" / NEU).iterdir()} == genutzt[NEU] and len(genutzt[NEU]) == 66


def test_registry_refuses_to_replace_an_image_of_another_document(tmp_path):
    spec = P.SUBJECT_SPECS["SEK1.M"]
    result = P.parse_lehrplan(HERE / "fixtures" / "sek1_mathematik.xml", spec)
    name, eintrag = next(iter(B.collect_abbildungen_registry_eintraege(result).items()))
    alt = tmp_path / "registry.json"
    alt.write_text(json.dumps({name: {**eintrag, "nor": "NOR00000001"}}), encoding="utf-8")
    with pytest.raises(B.BuildError, match="wrong formula"):
        B.load_or_build_abbildungen_registry(result, alt)


# --- which curriculum applies ----------------------------------------------------------------------------------

@pytest.mark.parametrize("schulart,stichtag,band", [
    ("ahs", "2027-08-31", "SEK1"), ("ahs", "2027-09-01", "AHS27"), ("ahs", "2026/27", "SEK1"), ("ahs", "2027/28", "AHS27"),
    ("ahs", "2031/32", "AHS27"), ("ms", "2027/28", "SEK1"), ("ms", "2030-01-10", "SEK1"), (None, "2027/28", "SEK1"),
    ("vs", "2027/28", "PRIM")])
def test_choice_of_curriculum(schulart, stichtag, band):
    wahl = K.lehrplan_fuer(schulart, stichtag)
    assert wahl["band"] == band and f"{band}.M" in K.ALLE_FAECHER
    assert ("Lehrplan der AHS, der ab 1. 9. 2027 gilt" in wahl["hinweis"]) == (band == "AHS27")
    assert ("Lehrplan der Mittelschulen" in wahl["hinweis"]) == (schulart in ("ahs", None) and band == "SEK1")


@pytest.mark.parametrize("schulart,stichtag", [("ahs", ""), ("ahs", None), ("ahs", "2027/29"), ("ahs", "2027"), ("nms", "2027/28")])
def test_choice_needs_a_school_type_and_a_day(schulart, stichtag):
    with pytest.raises(ValueError):
        K.lehrplan_fuer(schulart, stichtag)


def test_no_module_of_the_plugin_reads_todays_date():
    for name in ("kompetenz.py", "jahresplan.py", "pruefe_verankerung.py"):
        assert not re.search(r"\b(?:today|now|localtime|gmtime)\(", (ROOT / "plugin/scripts" / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("fach", "DEM")
def test_mittelschule_levels_are_not_shown_for_the_ahs(fach):
    for k in K.finde_kompetenz(f"SEK1.{fach}"):
        ms, ahs = K.finde_differenzierung(k["id"]), K.finde_differenzierung(k["id"], schulart="ahs")
        neu = K.finde_differenzierung(k["id"].replace("LP23", "AHS27"))
        assert "Standard AHS" not in json.dumps(ahs["achse"]) + json.dumps(neu["achse"])
        assert ahs["niveaus"] == neu["niveaus"] == ["grundlegend", "erweitert", "vertiefend"]
        assert ms["achse"]["niveaus"] == ["Standard", "Standard AHS"] == (ms["niveaus"] or ["Standard", "Standard AHS"])
        assert ahs["gers_stufe"] == ms["gers_stufe"] and [i["id"] for i in ahs["enrichment_items"]] == [i["id"] for i in ms["enrichment_items"]]
        assert (neu["gers_stufe"] or {}).get("satz") == (ms["gers_stufe"] or {}).get("satz")
        assert K.finde_differenzierung(k["id"], schulart="ms") == ms


@pytest.mark.parametrize("fach", "DEM")
def test_educational_standards_are_the_same_with_the_right_source(fach):
    for k in K.finde_kompetenz(f"AHS27.{fach}"):
        neu, ms = K.finde_bildungsstandard_bezug(k["id"]), K.finde_bildungsstandard_bezug(k["id"].replace("AHS27", "LP23"))
        assert neu["deskriptoren"] == ms["deskriptoren"] and len(neu["zuordnungen"]) == len(ms["zuordnungen"])
        assert all(z["lehrplan_fach"] == f"AHS27.{fach}" and z["lehrplan_provenienz"]["nor"] == NEU for z in neu["zuordnungen"])


def test_own_material_fits_both_curricula(tmp_path):
    (tmp_path / "mathematik").mkdir()
    (tmp_path / "mathematik" / "teiler__AT.LP23.SEK1.M.ZAHLEN.K2.01.md").write_text("Teiler suchen", encoding="utf-8")
    (tmp_path / "mathematik" / "brueche__AT.AHS27.SEK1.M.ZAHLEN.K2.02.md").write_text("Brüche", encoding="utf-8")
    for praefix in ("AT.LP23", "AT.AHS27"):
        for nr, text in (("01", "Teiler suchen"), ("02", "Brüche")):
            treffer = K.finde_lernaufgaben(kompetenz_id=f"{praefix}.SEK1.M.ZAHLEN.K2.{nr}", docs_root=tmp_path)
            assert treffer[0]["text"].strip() == text


# --- fetching --------------------------------------------------------------------------------------------------

def test_fetcher_never_takes_the_text_it_replaces():
    antworten = json.loads((HERE / "fixtures" / "ris_search_ahs.json").read_text(encoding="utf-8"))

    class Http:
        def get_json(self, url):
            return antworten[re.search(r"FassungVom=([\d-]+)", url)[1]]
    for heute in ("2026-12-24", "2027-08-31", "2027-09-01"):
        r = F.resolve_regulation("ahs", F.REGULATIONS["ahs"], heute, Http(), False, lambda *a: pytest.fail(str(a)))
        assert (r["nor"], r["inkrafttretensdatum"]) == (NEU, "2027-09-01")
    assert MANIFEST["ahs"]["nor"] == F.REGULATIONS["ahs"]["expected_nor"] == NEU
    assert MANIFEST["ahs"]["eli"] == r["eli"] and MANIFEST["ahs"]["kundmachungsorgan"] == r["kundmachungsorgan"]
