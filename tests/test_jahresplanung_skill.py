"""The skill text for year plans: routing, and that what it promises matches the programs."""
from __future__ import annotations

import re
from pathlib import Path

from test_skill_routing import parse_frontmatter  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "plugin/skills/at-jahresplanung/SKILL.md").read_text(encoding="utf-8")


def test_routing():
    fm = parse_frontmatter(TEXT)
    assert fm["name"] == "at-jahresplanung" and len(fm["description"]) <= 1024
    claims, excluded = fm["description"].split("NICHT", 1)
    assert "Jahresplanung" in claims and "Schularbeiten" in claims
    assert "at-unterrichtsplanung" in excluded and "at-leistungsfeststellung" in excluded


def test_every_field_of_an_order_is_explained():
    program = (ROOT / "plugin/scripts/jahresplan.py").read_text(encoding="utf-8")
    for field in ("ahs_form", "stundenplan", "wochenstunden", "ab", "semesterferien", "frei", "bereits_behandelt",
                  "schularbeit", "beginn", "notiz", "schule", "klasse_name", "lehrkraft", "anwendungsbereiche",
                  "wochen", "bis", "ganzjaehrig", "schularbeiten_bisher", "gz_eigenes_fach"):
        assert f'"{field}"' in program and re.search(rf'[`"]{field}[`"]', TEXT), field
