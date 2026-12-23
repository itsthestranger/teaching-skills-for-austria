"""The worksheet-adaptation skill: routing text, and its examples match the code."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin/scripts"))
import arbeitsblatt as ab  # noqa: E402
from test_skill_routing import parse_frontmatter  # noqa: E402

SKILLS = ROOT / "plugin/skills"
TEXT = (SKILLS / "at-arbeitsblatt-anpassen/SKILL.md").read_text(encoding="utf-8")


def test_frontmatter_routes_other_requests_away():
    fm = parse_frontmatter(TEXT)
    assert fm["name"] == "at-arbeitsblatt-anpassen"
    claims, excluded = fm["description"].split("NICHT", 1)
    assert "vorhandenes Arbeitsblatt" in claims and "VOR jeder Rückfrage laden" in claims
    for other in ("at-uebungsmaterial", "at-differenzierung", "at-unterrichtsplanung", "Schularbeiten"):
        assert other in excluded
    assert len(fm["description"]) <= 1024  # limit for skill descriptions
    practice = parse_frontmatter((SKILLS / "at-uebungsmaterial/SKILL.md").read_text(encoding="utf-8"))
    assert "at-arbeitsblatt-anpassen" in practice["description"].split("NICHT", 1)[1]


def test_paths_exist_and_example_fields_are_known():
    for path in re.findall(r"plugin/[\w/.-]+\.(?:py|md)", TEXT):
        assert (ROOT / path).is_file(), path
    order = json.loads(re.search(r"```json\n(\{\"texte\".+?)```", TEXT, re.S).group(1))
    assert set(order) <= ab.FELDER
    assert not [e for e in order["einfuegen"] if ("text" in e) == ("baustein" in e)]
    mapping = json.loads("{" + re.search(r"```json\n(\"anpassung\".+?)```", TEXT, re.S).group(1) + "}")
    assert set(mapping["anpassung"]) == {"rahmen", "zuordnung", "weggelassen", "neu"}
