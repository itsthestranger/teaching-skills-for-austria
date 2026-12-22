"""The shipped worked examples must pass the same anchoring check every generated plan must pass.

Both SKILL.md files say no plan is output that fails ``pruefe_verankerung.py``. The worked
examples are what the skills (and ``examples/``) show as the model of a correct plan, so they are
held to that rule too. Until 2026-12 they quoted an invented sentence under the ID
``AT.LP23.SEK1.M.ZAHLEN.K2.01`` and nothing noticed, because no test ran the checker on them.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "plugin" / "scripts"))
import pruefe_aufgaben as PA  # noqa: E402  pylint: disable=wrong-import-position
import pruefe_verankerung as PV  # noqa: E402  pylint: disable=wrong-import-position

SKILLS = ("at-unterrichtsplanung", "at-differenzierung")


def _example(skill: str) -> dict:
    path = REPO_ROOT / "plugin" / "skills" / skill / "references" / "example_lesson.json"
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("skill", SKILLS)
def test_worked_example_passes_the_anchoring_check(skill):
    verletzungen = PV.pruefe_daten(_example(skill))
    assert verletzungen == [], "\n".join(PV.format_text(verletzungen, skill).splitlines()[1:])


@pytest.mark.parametrize("skill", SKILLS)
def test_worked_example_is_checked_not_vacuously_clean(skill):
    """A clean result must come from real anchors and real binding items, not from an
    example that simply carries nothing the checker looks at."""
    bloecke = [b for _p, b in PV._iter_bloecke(_example(skill))]
    assert any(b.get("type") == "kompetenzbezug" for b in bloecke)
    assert any(PV._ist_anwendungsblock(b) for b in bloecke)


@pytest.mark.parametrize("skill", SKILLS)
def test_worked_example_passes_the_task_check(skill):
    verletzungen = PA.pruefe_daten(_example(skill))
    assert verletzungen == [], [str(v) for v in verletzungen]


@pytest.mark.parametrize("skill", SKILLS)
def test_a_wrong_solution_in_the_worked_example_is_caught(skill):
    """The clean result above must come from real assertions."""
    daten = _example(skill)
    aufgabe = next(v for v in daten["shared"].values()
                   if isinstance(v, dict) and (v.get("loesung") or {}).get("pruefung"))
    aufgabe["loesung"]["pruefung"].append("3/4 < 2/3")
    assert "rechnung-falsch" in {v.regel for v in PA.pruefe_daten(daten)}
