"""The practice skill: frontmatter claims only its own job, and its text matches the code."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "plugin/scripts"))
import uebungen  # noqa: E402
from test_skill_routing import parse_frontmatter  # noqa: E402

TEXT = (ROOT / "plugin/skills/at-uebungsmaterial/SKILL.md").read_text(encoding="utf-8")


def test_frontmatter_routes_other_requests_away():
    fm = parse_frontmatter(TEXT)
    assert fm["name"] == "at-uebungsmaterial"
    claims, excluded = fm["description"].split("NICHT", 1)
    assert "Übungsblatt" in claims and "Einheit" not in claims
    for other in ("at-unterrichtsplanung", "at-differenzierung", "Schularbeit"):
        assert other in excluded
    assert re.search(r"VOR jeder Rückfrage laden", claims)


def test_type_table_matches_the_generator():
    rows = dict(re.findall(r"^\| `(\w+)` \| (.+) \|$", TEXT, re.M))
    rows.pop("typ")  # table head
    assert rows.keys() == uebungen.TYPEN.keys()
    for typ, row in rows.items():
        allowed = set(uebungen.TYPEN[typ][1].split())
        named = {n for n in re.findall(r"`(\w+)`", row)}
        if typ != "lagewoerter":  # its row also names fields of the scene
            assert named <= allowed, typ


def test_example_order_works_and_paths_exist():
    order = json.loads(re.search(r"```json\n(.+?)```", TEXT, re.S).group(1))
    assert [d["id"] for d in uebungen.build(order)["documents"]] == \
        ["uebungsblatt_a", "uebungsblatt_b", "loesungen"]
    for path in re.findall(r"plugin/[\w/.-]+\.(?:py|md)", TEXT):
        assert (ROOT / path).is_file(), path
