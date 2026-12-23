#!/usr/bin/env python3
"""Build plugin/data/bilder from OpenMoji and our own drawings.

    npm pack openmoji@17.0.0 && tar xzf openmoji-17.0.0.tgz
    python3 data-pipeline/build_bilder.py package/

Reads `bilder/woerter.txt` (the curated picture dictionary) and flattens each SVG, colour and
black line art, into plain path data in the 72-unit square. Stops on anything it cannot convert
faithfully instead of dropping it.
"""
from __future__ import annotations

import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HIER = Path(__file__).resolve().parent
ROOT = HIER.parent
sys.path.insert(0, str(ROOT / "plugin/skills/at-unterrichtsplanung/scripts"))
from pictures import parse_path  # noqa: E402

ZIEL = ROOT / "plugin/data/bilder"
NAMEN = {"white": "FFFFFF", "black": "000000", "red": "FF0000", "none": None, "transparent": None}
ERBT = ("fill", "stroke", "stroke-width", "opacity")
IGNORIERT = {"defs", "title", "desc", "metadata", "namedview"}

# Corrections to single OpenMoji drawings (their licence asks for changes to be named).
# "vorher": shape painted first; "farben": colours exchanged.
KORREKTUR = {
    # The shell relies on a non-zero fill; Word fills even-odd and would leave a hole.
    "schnecke": {"vorher": ["M20 42A10 10 0 1 1 40 42A10 10 0 1 1 20 42Z", "6A462F", None, 0]},
    # Drawn as a chipmunk: red-brown fur without the pale side stripe is our native squirrel.
    "eichhörnchen": {"farben": {"A57939": "C0632F", "6A462F": "8A4420", "D0CFCE": "F3E3D3"}},
}


def farbe(wert: str | None, deckkraft: float) -> str | None:
    wert = (wert or "none").strip().lower()
    if wert in NAMEN:
        out = NAMEN[wert]
    elif re.fullmatch(r"#[0-9a-f]{3}", wert):
        out = "".join(c * 2 for c in wert[1:]).upper()
    elif re.fullmatch(r"#[0-9a-f]{6}", wert):
        out = wert[1:].upper()
    else:
        raise ValueError(f"Farbe {wert!r}")
    if out and deckkraft < 1:  # flat colour on white paper
        out = "".join(f"{round(int(out[i:i + 2], 16) * deckkraft + 255 * (1 - deckkraft)):02X}"
                      for i in (0, 2, 4))
    return out


def matrix(text: str | None) -> tuple:
    m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", text or ""):
        v = [float(x) for x in re.split(r"[\s,]+", args.strip())]
        if name == "matrix":
            t = tuple(v)
        elif name == "translate":
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale":
            t = (v[0], 0, 0, v[-1], 0, 0)
        elif name == "rotate":
            c, s = math.cos(math.radians(v[0])), math.sin(math.radians(v[0]))
            x, y = v[1:] if len(v) == 3 else (0, 0)
            t = (c, s, -s, c, x - c * x + s * y, y - s * x - c * y)
        else:
            raise ValueError(f"transform {name}")
        m = mal(m, t)
    return m


def mal(a: tuple, b: tuple) -> tuple:
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1],
            a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def pfad(tag: str, a: dict) -> str:
    z = lambda k, d=0.0: float(a.get(k, d))  # noqa: E731
    if tag == "path":
        return a.get("d", "")
    if tag in ("circle", "ellipse"):
        cx, cy = z("cx"), z("cy")
        rx, ry = (z("r"), z("r")) if tag == "circle" else (z("rx"), z("ry"))
        return f"M{cx - rx} {cy}A{rx} {ry} 0 1 1 {cx + rx} {cy}A{rx} {ry} 0 1 1 {cx - rx} {cy}Z"
    if tag == "line":
        return f"M{z('x1')} {z('y1')}L{z('x2')} {z('y2')}"
    if tag in ("polyline", "polygon"):
        zahlen = re.findall(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?", a.get("points", ""))
        return "M" + " ".join(zahlen) + ("Z" if tag == "polygon" else "")
    x, y, w, h = z("x"), z("y"), z("width"), z("height")
    rx = z("rx", z("ry"))
    ry = z("ry", rx)
    rx, ry = min(rx, w / 2), min(ry, h / 2)
    if not rx:
        return f"M{x} {y}H{x + w}V{y + h}H{x}Z"
    return (f"M{x + rx} {y}H{x + w - rx}A{rx} {ry} 0 0 1 {x + w} {y + ry}V{y + h - ry}"
            f"A{rx} {ry} 0 0 1 {x + w - rx} {y + h}H{x + rx}A{rx} {ry} 0 0 1 {x} {y + h - ry}"
            f"V{y + ry}A{rx} {ry} 0 0 1 {x + rx} {y}Z")


def text(befehle: list) -> str:
    def n(v):
        s = f"{v:.2f}".rstrip("0").rstrip(".")
        return "0" if s in ("", "-0") else s
    return "".join(b[0] + " ".join(map(n, b[1:])) for b in befehle)


def flach(knoten, geerbt: dict, m: tuple, aus: list) -> list:
    tag = knoten.tag.rsplit("}", 1)[-1]
    if tag in IGNORIERT or knoten.get("display") == "none":
        return aus
    if knoten.get("style") or knoten.get("class") or knoten.get("clip-path"):
        raise ValueError(f"{tag} mit style/class/clip-path")
    a = {**geerbt, **{k: knoten.get(k) for k in ERBT if knoten.get(k)}}
    if knoten.get("opacity"):
        a["opacity"] = str(float(geerbt.get("opacity", 1)) * float(knoten.get("opacity")))
    m = mal(m, matrix(knoten.get("transform")))
    if tag in ("svg", "g"):
        for kind in knoten:
            flach(kind, a, m, aus)
        return aus
    if tag not in ("path", "circle", "ellipse", "line", "polyline", "polygon", "rect"):
        raise ValueError(f"Element {tag}")
    deck = float(a.get("opacity", 1))
    fuell = farbe(a.get("fill", "black"), deck * float(knoten.get("fill-opacity") or 1))
    strich = farbe(a.get("stroke"), deck * float(knoten.get("stroke-opacity") or 1))
    if tag == "line":
        fuell = None
    daten = pfad(tag, knoten.attrib)
    if not daten.strip() or not (fuell or strich):
        return aus
    befehle = [(b[0], *(m[i % 2] * b[1 + i - i % 2] + m[2 + i % 2] * b[2 + i - i % 2] + m[4 + i % 2]
                        for i in range(len(b) - 1))) for b in parse_path(daten)]
    breite = float(re.sub("[a-z]+$", "", a.get("stroke-width") or "1"))
    breite *= math.sqrt(abs(m[0] * m[3] - m[1] * m[2]))
    aus.append([text(befehle), fuell, strich, round(breite, 2) if strich else 0])
    return aus


def lies(pfad_: Path) -> list:
    try:
        return flach(ET.parse(pfad_).getroot(), {}, (1, 0, 0, 1, 0, 0), [])
    except ValueError as exc:
        raise SystemExit(f"{pfad_.name}: {exc}")


def woerterbuch() -> tuple[dict, dict]:
    woerter, quellen, gruppe, gruppen = {}, {}, "", set()
    for zeile in (HIER / "bilder/woerter.txt").read_text(encoding="utf-8").splitlines():
        if zeile.startswith("## "):
            gruppe = zeile[3:].strip()
            gruppen.add(gruppe)
        if not zeile.strip() or zeile.startswith("#"):
            continue
        t = [x.strip() for x in zeile.split("|")] + [""] * 4
        quelle, wort, artikel, plural, suche = t[:5]
        key, stichwoerter, thema = wort.lower(), suche.split(), gruppe
        if gruppe == "eigene":
            thema = next((s for s in reversed(stichwoerter) if s in gruppen), "zuhause")
            stichwoerter = [s for s in stichwoerter if s not in gruppen]
        if key in woerter or artikel not in ("", "der", "die", "das") \
                or bool(artikel) != bool(plural):
            raise SystemExit(f"woerter.txt: {zeile}")
        woerter[key] = {"wort": wort, "artikel": artikel, "plural": plural, "gruppe": thema,
                        "suche": stichwoerter,
                        "quelle": "eigen" if quelle.startswith("eigen:") else f"openmoji:{quelle}"}
        quellen[key] = quelle
    return woerter, quellen


def main() -> int:
    paket = Path(sys.argv[1])
    woerter, quellen = woerterbuch()
    formen = {}
    for key, quelle in quellen.items():
        if quelle.startswith("eigen:"):
            datei = HIER / "bilder/eigene" / f"{quelle[6:]}.svg"
            alles = lies(datei)
            formen[key] = {"farbe": alles, "linie": [f for f in alles if f[2] == "000000"
                                                     or f[1] == "000000"]}
        else:
            bunt, k = lies(paket / f"color/svg/{quelle}.svg"), KORREKTUR.get(key, {})
            bunt = [[f[0], *(k.get("farben", {}).get(c, c) for c in f[1:3]), f[3]] for f in bunt]
            formen[key] = {"farbe": ([k["vorher"]] if "vorher" in k else []) + bunt,
                           "linie": lies(paket / f"black/svg/{quelle}.svg")}
    ZIEL.mkdir(parents=True, exist_ok=True)
    for name, daten in (("woerter", woerter), ("formen", formen)):
        zeilen = ",\n".join(f"{json.dumps(k, ensure_ascii=False)}:"
                            + json.dumps(v, ensure_ascii=False, separators=(",", ":"))
                            for k, v in daten.items())
        (ZIEL / f"{name}.json").write_text("{\n" + zeilen + "\n}\n", encoding="utf-8")
    print(f"{len(woerter)} Bilder")
    return 0


if __name__ == "__main__":
    sys.exit(main())
