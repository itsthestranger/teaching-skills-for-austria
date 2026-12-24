"""Build breadth across all shards, six and since 2026-12 the three of the AHS from 2027 (E12-09, E12-10, E12-11).

Run:  .venv/bin/python -m pytest data-pipeline/tests -q

Unlike ``test_build_dataset.py`` -- which builds the real Sek I Mathematik
shard from ``resources/`` and is skipped entirely when that gitignored
directory is absent -- these tests run against the **committed** fixtures in
``tests/fixtures/``, so build breadth stays covered in a fresh clone and in CI.

Two bugs are pinned down here, both invisible while SEK1.M was the only
registered spec:

* **V-59 (E12-09)** -- routing keys on the area **slug**, not on
  ``bereich_nummer``. Only SEK1.M numbers its Kompetenzbereiche, so
  ``build_parts`` raised ``KeyError: None`` for the other five, and
  ``zusatzkompetenzen`` -- defined as "has no area number" -- would have
  swallowed every competence of those shards had the crash not fired first.
* **V-64 (E12-10)** -- ``art`` alone decides ``digitale_technologien``. The old
  partition also treated ``kompetenz_id is None`` as digital, which is true of
  every item under the coarse binding axes, so all 54 SEK1.D + 37 PRIM.D + 40
  PRIM.SU items would have shipped as digital-technology suggestions. Those
  items now live in ``meta.anwendungsbereiche_bloecke`` and are never pushed
  onto a competence record.
* **V-61 / V-58 (E12-11)** -- the differentiation axis comes from the regulation,
  not plan section 4.7, and ``kompetenz.stammsatz`` reaches the shard at all. The
  parser had captured the stem since E12-06, but the build's key whitelist
  dropped it, so the CEFR performance conditions that V-58 was raised about still
  did not ship.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import jsonschema
import pytest

_HERE = Path(__file__).resolve().parent
_DATA_PIPELINE = _HERE.parent
sys.path.insert(0, str(_DATA_PIPELINE))
sys.path.insert(0, str(_DATA_PIPELINE / "schema"))

import build_dataset as B  # noqa: E402
import parse_lehrplan as P  # noqa: E402

logging.getLogger("parse_lehrplan").setLevel(logging.CRITICAL)
logging.getLogger("build_dataset").setLevel(logging.CRITICAL)

FIXTURES = _HERE / "fixtures"

#: spec key -> (fixture, expected competences, expected areas, expected
#: zusatzkompetenzen). Counts are the frozen ERWARTET_* values (V-70); the
#: zusatz column is the E12-09 acceptance criterion: 2 for SEK1.M (the
#: GZ-integrative pair, FINDINGS V-57) and 0 everywhere else.
SHARDS = [
    ("SEK1.M", "sek1_mathematik.xml", 42, 4, 2),
    ("SEK1.D", "sek1_deutsch.xml", 40, 4, 0),
    ("SEK1.E", "sek1_fremdsprache.xml", 37, 4, 0),
    ("PRIM.D", "prim_deutsch.xml", 40, 4, 0),
    ("PRIM.M", "prim_mathematik.xml", 40, 4, 0),
    ("PRIM.SU", "prim_sachunterricht.xml", 48, 6, 0),
    ("AHS27.M", "ahs27_mathematik.xml", 42, 4, 2),
    ("AHS27.D", "ahs27_deutsch.xml", 40, 4, 0),
    ("AHS27.E", "ahs27_fremdsprache.xml", 37, 4, 0),
]

#: Enough manifest for build_provenienz(); the real file is gitignored. Values
#: are structurally shaped like the live entries, not copied from them -- these
#: tests assert routing, never provenance content.
FAKE_MANIFEST = {
    band: {
        "kurztitel": f"Testlehrplan {band}",
        "nor": "NOR00000000",
        "kundmachungsorgan": "BGBl. II Nr. 1/2023  ",
        "artikel_paragraph_anlage": "Anl. 1",
        "retrieval_date": "2026-01-01",
        "inkrafttretensdatum": "2027-09-01",
    }
    for band in ("mittelschule", "volksschule", "ahs")
}


def _schreibe_manifest(tmp_path: Path) -> Path:
    """FAKE_MANIFEST on disk, so the CLI's --manifest can point at it."""
    pfad = tmp_path / "manifest.json"
    pfad.write_text(json.dumps(FAKE_MANIFEST, ensure_ascii=False), encoding="utf-8")
    return pfad


def _baue(spec_key: str, fixture: str) -> dict[str, dict]:
    spec = P.SUBJECT_SPECS[spec_key]
    result = P.parse_lehrplan(FIXTURES / fixture, spec)
    registry = B.collect_abbildungen_registry_eintraege(result)
    return B.build_parts(result, spec, FAKE_MANIFEST, registry, modus="meta")


@pytest.mark.parametrize("spec_key,fixture,n_komp,n_bereiche,n_zusatz", SHARDS)
def test_builds_without_keyerror(spec_key, fixture, n_komp, n_bereiche, n_zusatz):
    """The headline E12-09 criterion: all six build at all."""
    dateien = _baue(spec_key, fixture)
    # one part per Kompetenzbereich, plus zusatz.json
    assert len(dateien) == n_bereiche + 1
    assert "zusatz.json" in dateien


@pytest.mark.parametrize("spec_key,fixture,n_komp,n_bereiche,n_zusatz", SHARDS)
def test_zusatzkompetenzen_means_no_official_area(spec_key, fixture, n_komp, n_bereiche, n_zusatz):
    """2 for SEK1.M, 0 for the other five -- on identity, not on a null number."""
    dateien = _baue(spec_key, fixture)
    assert len(dateien["zusatz.json"]["zusatzkompetenzen"]) == n_zusatz


@pytest.mark.parametrize("spec_key,fixture,n_komp,n_bereiche,n_zusatz", SHARDS)
def test_no_competence_is_lost_or_duplicated(spec_key, fixture, n_komp, n_bereiche, n_zusatz):
    """Routing must partition the competences, not drop or copy any."""
    dateien = _baue(spec_key, fixture)
    ids: list[str] = []
    for doc in dateien.values():
        for bereich in doc.get("kompetenzbereiche", []):
            ids += [k["id"] for k in bereich["kompetenzen"]]
        ids += [k["id"] for k in doc.get("zusatzkompetenzen", [])]
    assert len(ids) == n_komp
    assert len(set(ids)) == n_komp


@pytest.mark.parametrize("spec_key,fixture,n_komp,n_bereiche,n_zusatz", SHARDS)
def test_area_records_omit_bereich_nummer(spec_key, fixture, n_komp, n_bereiche, n_zusatz):
    """A competence under a real area never carries area attribution.

    This is the regression that the old ``ist_zusatz = bereich_nummer is None``
    test would have caused for the five unnumbered shards: every record would
    have been written as a zusatzkompetenz, carrying a null ``bereich_nummer``.

    The ``anwendungsbereiche`` key follows the binding axis (E12-10): under
    ``bindung: kompetenz`` every area record carries it, possibly empty, because
    the source really does attach items per competence. Under the coarse axes
    the key is absent -- those items live in ``meta.anwendungsbereiche_bloecke``,
    and an empty per-competence array would imply an attribution the regulation
    never makes.
    """
    dateien = _baue(spec_key, fixture)
    spec = P.SUBJECT_SPECS[spec_key]
    erwartet_key = spec.anwendungsbereiche_bindung == "kompetenz"
    for dateiname, doc in dateien.items():
        if dateiname == "zusatz.json":
            continue
        for bereich in doc["kompetenzbereiche"]:
            for k in bereich["kompetenzen"]:
                assert "bereich_nummer" not in k, (dateiname, k["id"])
                assert "bereich_name" not in k, (dateiname, k["id"])
                assert ("anwendungsbereiche" in k) == erwartet_key, (dateiname, k["id"])


@pytest.mark.parametrize("spec_key,fixture,n_komp,n_bereiche,n_zusatz", SHARDS)
def test_part_filenames_follow_the_area_slugs(spec_key, fixture, n_komp, n_bereiche, n_zusatz):
    dateien = _baue(spec_key, fixture)
    spec = P.SUBJECT_SPECS[spec_key]
    for dateiname, doc in dateien.items():
        if dateiname == "zusatz.json":
            continue
        slug = doc["kompetenzbereiche"][0]["slug"]
        assert dateiname == f"{slug.lower()}.json"
        # Every shipped area code is a frozen one (decision D2).
        assert slug in spec.bereich_slugs.values()


@pytest.mark.parametrize("spec_key,fixture,n_komp,n_bereiche,n_zusatz", SHARDS)
def test_combine_parts_round_trips(spec_key, fixture, n_komp, n_bereiche, n_zusatz):
    """combine_parts sorts areas; with every nummer None that must not raise.

    ``(True, None) < (True, None)`` compares None to None and raises
    TypeError, which is what the old two-element sort key did for all five
    unnumbered shards.
    """
    dateien = _baue(spec_key, fixture)
    gesamt = B.combine_parts(dateien)
    assert len(gesamt["kompetenzbereiche"]) == n_bereiche
    n = sum(len(b["kompetenzen"]) for b in gesamt["kompetenzbereiche"])
    assert n + len(gesamt["zusatzkompetenzen"]) == n_komp
    # Serialisable, and the index agrees with the parts it describes.
    index = B.build_index(P.SUBJECT_SPECS[spec_key], dateien)
    json.dumps(index, ensure_ascii=False)
    assert len(index["teile"]) == len(dateien)


@pytest.mark.parametrize("spec_key,fixture,n_komp,n_bereiche,n_zusatz", SHARDS)
def test_report_counts_agree_with_what_was_built(spec_key, fixture, n_komp, n_bereiche, n_zusatz):
    """zaehle() and build_parts() must share one identity test, not two."""
    spec = P.SUBJECT_SPECS[spec_key]
    result = P.parse_lehrplan(FIXTURES / fixture, spec)
    zahlen = B.zaehle(result)
    dateien = _baue(spec_key, fixture)
    assert zahlen["zusatzkompetenzen"] == len(dateien["zusatz.json"]["zusatzkompetenzen"])
    assert zahlen["zusatzkompetenzen"] == n_zusatz
    assert zahlen["kompetenzen_gesamt"] == n_komp
    assert zahlen["kompetenzbereiche"] == n_bereiche


# ---------------------------------------------------------------------------
# E12-10: meta.anwendungsbereiche_bloecke and the item partition (V-64)
# ---------------------------------------------------------------------------

SCHEMA_PATH = _DATA_PIPELINE / "schema" / "kompetenzen.schema.json"

#: spec key -> (fixture, total application items, expected block entries).
#: Blocks exist only under the two coarse binding axes; SEK1.M nests its items
#: under competences and SEK1.E/PRIM.M have no items at all.
ITEMS = [
    ("SEK1.M", "sek1_mathematik.xml", 237, 0),
    ("SEK1.D", "sek1_deutsch.xml", 54, 16),
    ("SEK1.E", "sek1_fremdsprache.xml", 0, 0),
    ("PRIM.D", "prim_deutsch.xml", 37, 4),
    ("PRIM.M", "prim_mathematik.xml", 0, 0),
    ("PRIM.SU", "prim_sachunterricht.xml", 40, 4),
]


def _alle_item_ids(gesamt: dict) -> list[str]:
    """Every application item id reachable in a recombined document."""
    ids: list[str] = []
    for bereich in gesamt["kompetenzbereiche"]:
        for k in bereich["kompetenzen"]:
            ids += [i["id"] for i in k.get("anwendungsbereiche", [])]
    for k in gesamt["zusatzkompetenzen"]:
        ids += [i["id"] for i in k.get("anwendungsbereiche", [])]
    ids += [i["id"] for i in gesamt["digitale_technologien_vorschlaege"]]
    for eintrag in gesamt["meta"].get("anwendungsbereiche_bloecke", {}).values():
        ids += [i["id"] for i in eintrag["items"]]
    return ids


@pytest.mark.parametrize("spec_key,fixture,n_items,n_bloecke", ITEMS)
def test_every_item_survives_recombination_exactly_once(spec_key, fixture, n_items, n_bloecke):
    """The headline E12-10 criterion.

    Both failure modes are real: under ``bindung: stufe`` the identical block is
    repeated in every area file, so a naive merge would multiply PRIM.D's 37
    items by 4; under ``bindung: bereich`` the files hold disjoint areas, so a
    plain school-year key would drop three of SEK1.D's four areas per year.
    """
    dateien = _baue(spec_key, fixture)
    ids = _alle_item_ids(B.combine_parts(dateien))
    assert len(ids) == n_items
    assert len(set(ids)) == n_items


@pytest.mark.parametrize("spec_key,fixture,n_items,n_bloecke", ITEMS)
def test_no_praezisierung_ships_as_a_digital_suggestion(spec_key, fixture, n_items, n_bloecke):
    """V-64: ``art`` alone decides, never ``kompetenz_id is None``.

    Before E12-10 all 54 SEK1.D + 37 PRIM.D + 40 PRIM.SU items would have shipped
    as digital-technology suggestions; none of the 131 carries that art.
    """
    dateien = _baue(spec_key, fixture)
    dt = dateien["zusatz.json"]["digitale_technologien_vorschlaege"]
    assert [i for i in dt if i["art"] != "digitale_technologien"] == []


@pytest.mark.parametrize("spec_key,fixture,n_items,n_bloecke", ITEMS)
def test_block_container_matches_the_binding_axis(spec_key, fixture, n_items, n_bloecke):
    dateien = _baue(spec_key, fixture)
    gesamt = B.combine_parts(dateien)
    bloecke = gesamt["meta"].get("anwendungsbereiche_bloecke", {})
    assert len(bloecke) == n_bloecke
    bindung = P.SUBJECT_SPECS[spec_key].anwendungsbereiche_bindung
    if bindung not in ("bereich", "stufe"):
        # Nothing coarse-attached exists, so the key must be absent entirely --
        # not present-and-empty, which would imply the axis applies here.
        assert "anwendungsbereiche_bloecke" not in gesamt["meta"]
    for eintrag in bloecke.values():
        assert eintrag["bindung"] == bindung
        if bindung == "bereich":
            # A recombined document must not depend on "the area is implied by
            # the file it came from".
            assert eintrag["bereich_name"]
            assert eintrag["bereich_slug"]
        else:
            assert "bereich_name" not in eintrag
            assert "bereich_slug" not in eintrag


@pytest.mark.parametrize("spec_key,fixture,n_items,n_bloecke", ITEMS)
def test_coarse_items_are_never_pushed_onto_a_competence(spec_key, fixture, n_items, n_bloecke):
    """No competence record may carry an invented link.

    Under ``bindung: bereich``/``stufe`` the regulation attaches items to an area
    or a school year across all competences; asserting a per-competence link is
    precisely the misattribution the verbatim discipline exists to prevent.
    """
    if P.SUBJECT_SPECS[spec_key].anwendungsbereiche_bindung == "kompetenz":
        pytest.skip("bindung: kompetenz genuinely does attach items per competence")
    dateien = _baue(spec_key, fixture)
    for dateiname, doc in dateien.items():
        for bereich in doc.get("kompetenzbereiche", []):
            for k in bereich["kompetenzen"]:
                assert "anwendungsbereiche" not in k, (dateiname, k["id"])
        for k in doc.get("zusatzkompetenzen", []):
            assert "anwendungsbereiche" not in k, (dateiname, k["id"])


def test_stufe_blocks_are_repeated_verbatim_in_every_area_part():
    """Plan section 5 B1: a skill loading one area file sees all of that year's
    items without reading a second file (decision of 2026-07-29)."""
    dateien = _baue("PRIM.D", "prim_deutsch.xml")
    area_parts = {n: d for n, d in dateien.items() if n != "zusatz.json"}
    assert len(area_parts) == 4
    referenz = None
    for name, doc in area_parts.items():
        bloecke = doc["meta"]["anwendungsbereiche_bloecke"]
        assert sorted(bloecke) == ["SCH1", "SCH2", "SCH3", "SCH4"], name
        if referenz is None:
            referenz = bloecke
        assert bloecke == referenz, f"{name} differs from the other area parts"
    # ... and zusatz.json carries none of it: it holds no Kompetenzbereich.
    assert "anwendungsbereiche_bloecke" not in dateien["zusatz.json"]["meta"]


def test_bereich_blocks_are_area_specific_and_keyed_without_collision():
    """SEK1.D has 16 blocks, four per class year -- one per area.

    Measured 2026-08-02: a plain school-year key collides four ways, so the key
    is ``<SLUG>.<STUFE>``. Each area part carries only its own four blocks.
    """
    dateien = _baue("SEK1.D", "sek1_deutsch.xml")
    area_parts = {n: d for n, d in dateien.items() if n != "zusatz.json"}
    assert len(area_parts) == 4
    gesehen: set[str] = set()
    for name, doc in area_parts.items():
        bloecke = doc["meta"]["anwendungsbereiche_bloecke"]
        assert len(bloecke) == 4, name
        slug = doc["kompetenzbereiche"][0]["slug"]
        assert sorted(bloecke) == sorted(f"{slug}.K{n}" for n in (1, 2, 3, 4)), name
        assert all(e["bereich_slug"] == slug for e in bloecke.values()), name
        assert not (gesehen & set(bloecke)), f"{name} repeats another area's keys"
        gesehen |= set(bloecke)
    assert len(gesehen) == 16


def test_combine_parts_rejects_conflicting_block_entries():
    """Same key, different content must fail loudly rather than pick a winner."""
    dateien = _baue("PRIM.D", "prim_deutsch.xml")
    namen = [n for n in dateien if n != "zusatz.json"]
    kaputt = json.loads(json.dumps(dateien[namen[0]]))
    kaputt["meta"]["anwendungsbereiche_bloecke"]["SCH1"]["items"] = []
    with pytest.raises(B.BuildError, match="different content"):
        B.combine_parts({**dateien, namen[0]: kaputt})


@pytest.mark.parametrize("spec_key,fixture,n_items,n_bloecke", ITEMS)
def test_every_part_validates_against_the_schema(spec_key, fixture, n_items, n_bloecke):
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    for dateiname, doc in _baue(spec_key, fixture).items():
        fehler = [f"{list(e.path)}: {e.message}" for e in validator.iter_errors(doc)]
        assert fehler == [], f"{spec_key}/{dateiname}: {fehler[:3]}"


# ---------------------------------------------------------------------------
# E12-11: meta completeness and the shipped competence stem (V-61, V-58)
# ---------------------------------------------------------------------------

#: spec key -> (fixture, axis typ, gilt_ab_stufe or None, bildungsstandard_bezug).
#: From the regulation, not plan section 4.7 (V-61): all three Sek I subjects
#: carry standard_standardplus from the 6. Schulstufe. Bildungsstandard coverage
#: measured 2026-08-02 against NOR40255561: "Sachunterricht" occurs 0 times.
META = [
    ("SEK1.M", "sek1_mathematik.xml", "standard_standardplus", "K2", "verordnet"),
    ("SEK1.D", "sek1_deutsch.xml", "standard_standardplus", "K2", "verordnet"),
    ("SEK1.E", "sek1_fremdsprache.xml", "standard_standardplus", "K2", "verordnet"),
    ("PRIM.D", "prim_deutsch.xml", "lehrplan_generisch", None, "verordnet"),
    ("PRIM.M", "prim_mathematik.xml", "lehrplan_generisch", None, "verordnet"),
    ("PRIM.SU", "prim_sachunterricht.xml", "lehrplan_generisch", None, "keine_verordnung"),
    ("AHS27.M", "ahs27_mathematik.xml", "lehrplan_generisch", None, "verordnet"),
    ("AHS27.D", "ahs27_deutsch.xml", "lehrplan_generisch", None, "verordnet"),
    ("AHS27.E", "ahs27_fremdsprache.xml", "lehrplan_generisch", None, "verordnet"),
]


@pytest.mark.parametrize("spec_key,fixture,typ,gilt_ab,bist", META)
def test_differentiation_axis_follows_the_regulation(spec_key, fixture, typ, gilt_ab, bist):
    """V-61 corrects plan section 4.7, which gave `gers` to the language
    subjects and `standard_standardplus` to mathematics alone."""
    meta = next(iter(_baue(spec_key, fixture).values()))["meta"]
    achse = meta["differenzierungs_achse"]
    assert achse["typ"] == typ
    assert achse.get("gilt_ab_stufe") == gilt_ab
    if typ == "standard_standardplus":
        assert achse["niveaus"] == ["Standard", "Standard AHS"]


def test_no_shard_falls_back_to_the_generic_axis_with_a_warning(caplog):
    """The acceptance criterion. An unregistered subject warns and takes the
    generic axis; the three primary shards take it by explicit registration, so
    the warning stays meaningful."""
    with caplog.at_level(logging.WARNING, logger="build_dataset"):
        for spec_key, fixture, *_ in META:
            _baue(spec_key, fixture)
    verdaechtig = [r.message for r in caplog.records if "differentiation axis" in r.message]
    assert verdaechtig == []
    for spec_key, *_ in META:
        assert spec_key in B.DIFFERENZIERUNGS_ACHSEN


def test_only_the_foreign_language_carries_the_cefr_sub_axis():
    """CEFR is an *additional* axis for SEK1.E and AHS27.E, not a replacement (V-61)."""
    built_gers: dict | None = None
    for spec_key, fixture, *_ in META:
        achse = next(iter(_baue(spec_key, fixture).values()))["meta"]["differenzierungs_achse"]
        assert ("gers" in achse) == (spec_key in ("SEK1.E", "AHS27.E")), spec_key
        if spec_key == "SEK1.E":
            built_gers = achse["gers"]
    assert built_gers is not None
    assert built_gers["niveaus"] == ["A1", "A2", "B1"]
    # E8-05/V-41: the source does state a target level per class year in
    # prose ("In allen vier Kompetenzbereichen wird das Zielniveau ...
    # angestrebt."), and parse_lehrplan.py's ZIELNIVEAU_RE now extracts it --
    # the *built* meta (through _build_differenzierungs_achse) carries the
    # real per-year mapping, sourced from ParseResult.zielniveau_je_stufe.
    assert built_gers["je_stufe_ausgewiesen"] is True
    assert set(built_gers["je_stufe"]) == {"K1", "K2", "K3", "K4"}
    assert built_gers["je_stufe"]["K1"]["niveau"] == "A1/A2"
    # The *static* registration table (DIFFERENZIERUNGS_ACHSEN) still carries
    # the honest placeholder False/no-je_stufe -- it is never itself asserted
    # true; only real parser output flips it, so a spec registered with a
    # gers sub-block but no matching extraction would ship False, not a
    # promise the data cannot back up.
    assert B.DIFFERENZIERUNGS_ACHSEN["SEK1.E"]["gers"]["je_stufe_ausgewiesen"] is False
    assert "je_stufe" not in B.DIFFERENZIERUNGS_ACHSEN["SEK1.E"]["gers"]


@pytest.mark.parametrize("spec_key,fixture,typ,gilt_ab,bist", META)
def test_bildungsstandard_bezug_is_data_not_a_hardcoded_exception(spec_key, fixture, typ, gilt_ab, bist):
    """E4-05 must read a data fact rather than special-casing Sachunterricht."""
    meta = next(iter(_baue(spec_key, fixture).values()))["meta"]
    assert meta["bildungsstandard_bezug"] == bist


@pytest.mark.parametrize("spec_key,fixture,typ,gilt_ab,bist", META)
def test_meta_mirrors_the_binding_axis(spec_key, fixture, typ, gilt_ab, bist):
    spec = P.SUBJECT_SPECS[spec_key]
    for dateiname, doc in _baue(spec_key, fixture).items():
        assert doc["meta"]["anwendungsbereiche_bindung"] == spec.anwendungsbereiche_bindung, dateiname


@pytest.mark.parametrize("spec_key,fixture,n_komp,n_bereiche,n_zusatz", SHARDS)
def test_every_competence_ships_a_nonempty_stammsatz(spec_key, fixture, n_komp, n_bereiche, n_zusatz):
    """The E12-11 acceptance criterion, and the point of V-58.

    The parser has captured the stem since E12-06, but the build's key whitelist
    dropped it, so it reached no shard. A faithful quotation is stammsatz + text;
    for SEK1.E the stem carries a load-bearing CEFR performance condition.
    """
    n = 0
    for doc in _baue(spec_key, fixture).values():
        records = [k for b in doc.get("kompetenzbereiche", []) for k in b["kompetenzen"]]
        records += doc.get("zusatzkompetenzen", [])
        for k in records:
            assert k.get("stammsatz"), (spec_key, k["id"])
            assert not k["text"].startswith(k["stammsatz"]), (
                f"{k['id']}: stammsatz must not be fused into text"
            )
            n += 1
    assert n == n_komp


def test_sek1_e_stems_reach_the_shard_verbatim():
    """V-58's regression: the qualifiers must survive into the built shard."""
    stems = set()
    for doc in _baue("SEK1.E", "sek1_fremdsprache.xml").values():
        for b in doc.get("kompetenzbereiche", []):
            stems |= {k["stammsatz"] for k in b["kompetenzen"]}
    qualifiziert = [s for s in stems if s != "Die Schülerinnen und Schüler können"]
    assert len(qualifiziert) >= 8, sorted(stems)
    assert any("Standardsprache gesprochen wird" in s for s in qualifiziert)


# ---------------------------------------------------------------------------
# E12-13: build CLI breadth -- expected counts and --verify for all six
# ---------------------------------------------------------------------------


def test_expected_build_counts_cover_every_registered_spec():
    assert set(B.ERWARTET_BUILD) == set(P.SUBJECT_SPECS)
    for schluessel, soll in B.ERWARTET_BUILD.items():
        assert soll, f"{schluessel}: an empty table makes --verify pass vacuously"
        assert set(soll) == set(B.ERWARTET_BUILD["SEK1.M"]), f"{schluessel}: tables must share one shape"


@pytest.mark.parametrize("spec_key,fixture,n_komp,n_bereiche,n_zusatz", SHARDS)
def test_expected_build_counts_match_the_fixtures(spec_key, fixture, n_komp, n_bereiche, n_zusatz):
    """The frozen table must agree with what the committed fixtures produce.

    Measured 2026-08-02: the fixtures reproduce the live documents exactly on
    every key, so a fresh clone verifies the same numbers as a run against the
    gitignored resources/.
    """
    result = P.parse_lehrplan(FIXTURES / fixture, P.SUBJECT_SPECS[spec_key])
    assert B.zaehle(result) == B.ERWARTET_BUILD[spec_key]


@pytest.mark.parametrize("spec_key,fixture,n_komp,n_bereiche,n_zusatz", SHARDS)
def test_verify_fails_loudly_on_a_real_regression(spec_key, fixture, n_komp, n_bereiche, n_zusatz, monkeypatch, tmp_path):
    """The E12-13 acceptance criterion.

    Before E12-13, `soll` was `ERWARTET_SEK1_M if spec == "SEK1.M" else {}`, and
    an empty table yields no mismatches -- so --verify printed VERIFY OK for
    five of the six shards without comparing anything. Perturbing the expected
    table proves the comparison actually runs for *this* spec.
    """
    kaputt = dict(B.ERWARTET_BUILD[spec_key])
    kaputt["kompetenzen_gesamt"] += 1
    monkeypatch.setitem(B.ERWARTET_BUILD, spec_key, kaputt)
    code = B._cli(["--spec", spec_key, "--source", str(FIXTURES / fixture),
                   "--manifest", str(_schreibe_manifest(tmp_path)), "--verify"])
    assert code == 1


@pytest.mark.parametrize("spec_key,fixture,n_komp,n_bereiche,n_zusatz", SHARDS)
def test_verify_passes_on_the_frozen_counts(spec_key, fixture, n_komp, n_bereiche, n_zusatz, tmp_path):
    code = B._cli(["--spec", spec_key, "--source", str(FIXTURES / fixture),
                   "--manifest", str(_schreibe_manifest(tmp_path)), "--verify"])
    assert code == 0


def test_verify_fails_rather_than_passes_for_an_unregistered_spec(monkeypatch, tmp_path):
    """Silence is the one thing a verifier must never do."""
    ohne = {k: v for k, v in B.ERWARTET_BUILD.items() if k != "PRIM.M"}
    monkeypatch.setattr(B, "ERWARTET_BUILD", ohne)
    code = B._cli(["--spec", "PRIM.M", "--source", str(FIXTURES / "prim_mathematik.xml"),
                   "--manifest", str(_schreibe_manifest(tmp_path)), "--verify"])
    assert code == 1


def test_default_source_is_not_a_second_table():
    """E12-13: reuse parse_lehrplan's band->document mapping, do not mint another.

    Two tables would be two things to keep in step.
    """
    for spec_key in P.SUBJECT_SPECS:
        assert B.default_source(spec_key) == P.default_source(spec_key)
    assert B.default_source("SEK1.ZZ") is None
    assert not hasattr(B, "DEFAULT_SOURCES"), "the second table should be gone"
