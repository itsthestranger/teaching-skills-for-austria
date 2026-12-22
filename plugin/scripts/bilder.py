#!/usr/bin/env python3
# Copyright 2026 Phillip Stranger
# SPDX-License-Identifier: Apache-2.0
"""Bilder für Arbeitsblätter suchen.

    python3 plugin/scripts/bilder.py igel sessel "rad fahren"   # gibt es das Bild?
    python3 plugin/scripts/bilder.py --gruppe tiere             # alle Bilder eines Themas
    python3 plugin/scripts/bilder.py --gruppen                  # welche Themen gibt es?

Ausgabe je Bild: Schlüssel (für "bild"), Wort mit Artikel, Mehrzahl, Thema. Exit 1, wenn ein
gesuchtes Wort kein Bild hat; dann stehen ähnliche Bilder dabei.
"""
from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path

DATEN = Path(__file__).resolve().parents[1] / "data" / "bilder" / "woerter.json"


def lade() -> dict[str, dict]:
    return json.loads(DATEN.read_text(encoding="utf-8"))


def suche(wort: str, daten: dict[str, dict]) -> tuple[list[str], list[str]]:
    """(exact hits by key, plural or search word; similar keys)"""
    w = " ".join(wort.lower().split())
    for artikel in ("der ", "die ", "das "):
        w = w.removeprefix(artikel)
    genau = [k for k, e in daten.items()
             if w == k or w == e["plural"].lower() or w in (s.lower() for s in e["suche"])]
    genau.sort(key=lambda k: k != w)
    teil = [k for k in daten if len(w) > 2 and (w in k or (len(k) > 2 and k in w))]
    nah = difflib.get_close_matches(w, daten, n=4, cutoff=0.75)
    return genau, [k for k in dict.fromkeys(teil + nah) if k not in genau][:6]


def zeile(key: str, e: dict) -> str:
    wort = f"{e['artikel']} {e['wort']}".strip()
    mehrzahl = f", Mehrzahl: {e['plural']}" if e["plural"] not in ("", "-") else ""
    return f"{key:<22} {wort}{mehrzahl}  [{e['gruppe']}]"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("woerter", nargs="*")
    ap.add_argument("--gruppe", action="append", default=[])
    ap.add_argument("--gruppen", action="store_true")
    args = ap.parse_args(argv)
    daten = lade()
    gruppen = list(dict.fromkeys(e["gruppe"] for e in daten.values()))
    if args.gruppen or not (args.woerter or args.gruppe):
        print("Themen: " + ", ".join(gruppen))
        return 0
    status = 0
    for g in args.gruppe:
        if g.lower() not in gruppen:
            print(f"Thema „{g}“ gibt es nicht. Themen: {', '.join(gruppen)}")
            status = 1
        for k, e in daten.items():
            if e["gruppe"] == g.lower():
                print(zeile(k, e))
    for w in args.woerter:
        genau, nah = suche(w, daten)
        for k in genau:
            print(zeile(k, daten[k]))
        if not genau:
            status = 1
            print(f"KEIN BILD für „{w}“" + (f"; ähnlich: {', '.join(nah)}" if nah else ""))
    return status


if __name__ == "__main__":
    sys.exit(main())
