"""The per-task AI-use rule (``ki_einsatz``) — KI-Strategie für Österreichs Schulen, Perspektive 6.

Before a task, the teacher decides whether AI may be used "nicht, unterstützend oder für bestimmte
Arbeitsschritte" and makes that decision transparent to the class. This file pins the three
guarantees the block makes:

1. **Never more permissive than written.** Both renderers print the block from
   ``lesson_common.resolve_ki_einsatz``; anything missing, unknown, or ``arbeitsschritte`` without
   listed steps comes out as the strictest rule, "ohne KI".
2. **Never relied on silently.** ``pruefe_verankerung.py`` reports exactly those cases as
   ``ki-einsatz-ungueltig``, and stays silent on documents that carry no such block at all.
3. **Present in the rendered bytes,** in both formats and both skills, with the documentation
   reminder whenever some AI use is allowed and never when it is not.
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS = ("at-differenzierung", "at-unterrichtsplanung")
sys.path.insert(0, str(REPO_ROOT / "plugin" / "scripts"))
import pruefe_verankerung as PV  # noqa: E402  pylint: disable=wrong-import-position


def _lesson_common(skill: str):
    path = REPO_ROOT / "plugin" / "skills" / skill / "scripts" / "lesson_common.py"
    spec = importlib.util.spec_from_file_location(f"lesson_common_{skill}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


LC = _lesson_common("at-unterrichtsplanung")


# ---------------------------------------------------------------------------
# resolve_ki_einsatz: the one place the rule is decided
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("blk", [
    {"type": "ki_einsatz"},
    {"type": "ki_einsatz", "regel": None},
    {"type": "ki_einsatz", "regel": ""},
    {"type": "ki_einsatz", "regel": "erlaubt"},
    {"type": "ki_einsatz", "regel": "voll"},
    {"type": "ki_einsatz", "regel": 1},
    {"type": "ki_einsatz", "regel": "arbeitsschritte"},
    {"type": "ki_einsatz", "regel": "arbeitsschritte", "arbeitsschritte": []},
    {"type": "ki_einsatz", "regel": "arbeitsschritte", "arbeitsschritte": ["", "  "]},
    {"type": "ki_einsatz", "regel": "arbeitsschritte", "arbeitsschritte": "nicht als Liste"},
])
def test_anything_unclear_renders_as_the_strictest_rule(blk):
    regel, text, schritte, doku = LC.resolve_ki_einsatz(blk)
    assert regel == "nicht"
    assert text == LC.KI_TEXT["nicht"]
    assert schritte == []
    assert doku == ""


def test_the_three_rules_resolve_as_written():
    assert LC.resolve_ki_einsatz({"regel": "nicht"})[0] == "nicht"
    assert LC.resolve_ki_einsatz({"regel": " Unterstuetzend "})[0] == "unterstuetzend"
    regel, _text, schritte, doku = LC.resolve_ki_einsatz(
        {"regel": "arbeitsschritte", "arbeitsschritte": ["Ergebnis prüfen", ""]})
    assert regel == "arbeitsschritte"
    assert schritte == ["Ergebnis prüfen"]
    assert doku == LC.KI_DOKUMENTIEREN


def test_steps_are_dropped_unless_the_rule_is_arbeitsschritte():
    _regel, _text, schritte, _doku = LC.resolve_ki_einsatz(
        {"regel": "unterstuetzend", "arbeitsschritte": ["Gliederung"]})
    assert schritte == []


@pytest.mark.parametrize("regel,erlaubt", [
    ("nicht", False), ("unterstuetzend", True), ("arbeitsschritte", True)])
def test_documentation_reminder_exactly_when_ai_is_allowed(regel, erlaubt):
    blk = {"regel": regel, "arbeitsschritte": ["Ergebnis prüfen"]}
    doku = LC.resolve_ki_einsatz(blk)[3]
    assert doku == (LC.KI_DOKUMENTIEREN if erlaubt else "")


def test_renderer_and_checker_agree_on_the_allowed_values():
    assert tuple(LC.KI_REGELN) == tuple(PV.KI_REGELN)


# ---------------------------------------------------------------------------
# pruefe_verankerung: invalid blocks are reported, absent blocks are not
# ---------------------------------------------------------------------------

def _ki_verletzungen(daten) -> list:
    return [v for v in PV.pruefe_daten(daten) if v.regel == PV.REGEL_KI_EINSATZ_UNGUELTIG]


@pytest.mark.parametrize("blk", [
    {"type": "ki_einsatz"},
    {"type": "ki_einsatz", "regel": "erlaubt"},
    {"type": "ki_einsatz", "regel": "arbeitsschritte"},
    {"type": "ki_einsatz", "regel": "arbeitsschritte", "arbeitsschritte": [" "]},
    {"type": "ki_einsatz", "regel": "arbeitsschritte", "arbeitsschritte": "nicht als Liste"},
])
def test_checker_reports_invalid_blocks(blk):
    daten = {"documents": [{"sections": [{"blocks": [blk]}]}]}
    verletzungen = _ki_verletzungen(daten)
    assert len(verletzungen) == 1
    assert verletzungen[0].pfad == "$.documents[0].sections[0].blocks[0]"


@pytest.mark.parametrize("blk", [
    {"type": "ki_einsatz", "regel": "nicht"},
    {"type": "ki_einsatz", "regel": "unterstuetzend", "hinweis": "Nur zum Prüfen."},
    {"type": "ki_einsatz", "regel": "arbeitsschritte", "arbeitsschritte": ["Ergebnis prüfen"]},
])
def test_checker_accepts_valid_blocks(blk):
    assert _ki_verletzungen({"documents": [{"sections": [{"blocks": [blk]}]}]}) == []


def test_checker_finds_blocks_inside_shared_and_tiers():
    daten = {
        "shared": {"ki": {"type": "ki_einsatz", "regel": "falsch"}},
        "documents": [{"sections": [{"blocks": [{
            "type": "niveau_spalte",
            "niveaus": [{"label": "über", "blocks": [{"type": "ki_einsatz"}]}],
        }]}]}],
    }
    assert len(_ki_verletzungen(daten)) == 2


def test_a_document_without_any_rule_is_not_a_violation():
    assert _ki_verletzungen({"documents": [{"sections": [{"blocks": [
        {"type": "paragraph", "text": "Aufgabe ohne Regelblock"}]}]}]}) == []


@pytest.mark.parametrize("skill", SKILLS)
def test_worked_examples_carry_only_valid_rules(skill):
    pfad = REPO_ROOT / "plugin" / "skills" / skill / "references" / "example_lesson.json"
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    assert any(b.get("type") == "ki_einsatz" for _p, b in PV._iter_bloecke(daten))
    assert _ki_verletzungen(daten) == []


# ---------------------------------------------------------------------------
# Rendered bytes, both formats, both skills
# ---------------------------------------------------------------------------

def _data(blocks: list[dict]) -> dict:
    return {"title": "KI-Test", "sections": [{"heading": "Aufgaben", "blocks": blocks}]}


ALLE_DREI = [
    {"type": "ki_einsatz", "regel": "nicht"},
    {"type": "ki_einsatz", "regel": "unterstuetzend", "hinweis": "Nur mit freigegebener App."},
    {"type": "ki_einsatz", "regel": "arbeitsschritte",
     "arbeitsschritte": ["Eigene Lösung mit einer KI-Erklärung vergleichen"]},
]


def _render(skill: str, fmt: str, data: dict, tmp_path: Path) -> Path:
    cli = REPO_ROOT / "plugin" / "skills" / skill / "scripts" / f"render_lesson_{fmt}.py"
    src = tmp_path / "data.json"
    src.write_text(json.dumps(data), encoding="utf-8")
    out = tmp_path / f"out.{fmt}"
    result = subprocess.run([sys.executable, str(cli), str(src), "-o", str(out)],
                            cwd=REPO_ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr or result.stdout
    return out


@pytest.mark.parametrize("skill", SKILLS)
def test_html_renders_all_three_rules(skill, tmp_path):
    html = _render(skill, "html", _data(ALLE_DREI), tmp_path).read_text(encoding="utf-8")
    for regel in LC.KI_REGELN:
        assert f'class="ki-regel ki-{regel}"' in html
    assert html.count(f"<b>{LC.KI_LABEL}:</b>") == 3
    assert LC.KI_TEXT["nicht"] in html
    assert "Eigene Lösung mit einer KI-Erklärung vergleichen" in html
    assert "Nur mit freigegebener App." in html
    assert html.count(LC.KI_DOKUMENTIEREN) == 2


@pytest.mark.parametrize("skill", SKILLS)
def test_html_renders_an_unknown_rule_as_ohne_ki(skill, tmp_path):
    html = _render(skill, "html", _data([{"type": "ki_einsatz", "regel": "alles"}]),
                   tmp_path).read_text(encoding="utf-8")
    assert 'class="ki-regel ki-nicht"' in html
    assert LC.KI_TEXT["nicht"] in html
    assert LC.KI_DOKUMENTIEREN not in html


def _docx_texts(path: Path) -> list[str]:
    docx = pytest.importorskip("docx", reason="python-docx is optional; DOCX tests are skipped")
    return [p.text for p in docx.Document(str(path)).paragraphs]


@pytest.mark.parametrize("skill", SKILLS)
def test_docx_renders_all_three_rules(skill, tmp_path):
    texts = _docx_texts(_render(skill, "docx", _data(ALLE_DREI), tmp_path))
    rule_lines = [t for t in texts if f"{LC.KI_LABEL}:" in t]
    assert len(rule_lines) == 3
    for regel in LC.KI_REGELN:
        assert any(LC.KI_TEXT[regel] in t for t in rule_lines)
    assert "Eigene Lösung mit einer KI-Erklärung vergleichen" in texts
    assert "Nur mit freigegebener App." in texts
    assert texts.count(LC.KI_DOKUMENTIEREN) == 2


@pytest.mark.parametrize("skill", SKILLS)
def test_docx_renders_steps_without_a_list_as_ohne_ki(skill, tmp_path):
    texts = _docx_texts(_render(
        skill, "docx", _data([{"type": "ki_einsatz", "regel": "arbeitsschritte"}]), tmp_path))
    assert any(LC.KI_TEXT["nicht"] in t for t in texts)
    assert LC.KI_DOKUMENTIEREN not in texts
