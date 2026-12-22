"""Geometry, validation and serialisation of the drawn blocks (scripts/visuals.py)."""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = REPO_ROOT / "plugin" / "skills" / "at-unterrichtsplanung" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import visuals  # noqa: E402
from render_lesson_html import render as render_html  # noqa: E402

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
M = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
SVG = "http://www.w3.org/2000/svg"


def build(block: dict, width: float = 460) -> visuals.Drawing:
    drawing = visuals.build_drawing(block, width)
    assert drawing.error is None, drawing.error
    return drawing


def of_kind(drawing, kind):
    return [p for p in drawing.items if p[0] == kind]


def number_line(**fields):
    return {"type": "number_line", "min": 0, "max": 1, "ticks": 12, **fields}


def axis(drawing):
    """The horizontal number line itself: the widest horizontal stroke."""
    return max((p for p in of_kind(drawing, "line") if p[2] == p[4]), key=lambda p: p[3] - p[1])


@pytest.mark.parametrize("position", [0.75, "3/4", "⟦3/4⟧", "0,75"])
def test_mark_sits_at_its_exact_position(position):
    drawing = build(number_line(ticks=10, marks=[{"position": position, "label": "x"}]))
    _, x0, _, x1, *_ = axis(drawing)
    (mark,) = of_kind(drawing, "polygon")
    tip_x = mark[1][2][0]
    assert (tip_x - x0) / (x1 - x0) == pytest.approx(0.75)


def test_ticks_are_evenly_spaced_and_blank_line_has_none():
    ticks = [p for p in of_kind(build(number_line()), "line") if p[1] == p[3] and p[4] > p[2]]
    xs = sorted(p[1] for p in ticks)
    assert len(xs) == 13
    assert {round(b - a, 6) for a, b in zip(xs, xs[1:])} == {round((xs[-1] - xs[0]) / 12, 6)}
    blank = build(number_line(ticks=0))
    assert [p for p in of_kind(blank, "line") if p[1] == p[3] and p[4] > p[2]] == []


def test_all_tick_labels_use_fractions_or_decimals():
    texts = [p[5] for p in of_kind(build(number_line(ticks=4, tick_labels="alle")), "text")]
    assert texts.count("4") == 3  # the three denominators
    texts = [p[5] for p in of_kind(build(number_line(ticks=10, tick_labels="alle")), "text")]
    assert "0,3" in texts


def test_close_labels_do_not_overlap():
    marks = [{"position": p, "label": f"Markierung {i}"} for i, p in enumerate((0.5, 0.51, 0.52))]
    labels = [p for p in of_kind(build(number_line(marks=marks)), "text")
              if p[5].startswith("Markierung")]
    boxes = sorted((p[1], p[1] + p[3], p[2], p[2] + p[4]) for p in labels)
    for a, b in zip(boxes, boxes[1:]):
        assert a[1] <= b[0] + 2 or a[3] <= b[2] or b[3] <= a[2]


def test_strips_have_equal_length_and_exact_parts():
    block = {"type": "bruchstreifen", "streifen": [
        {"teile": 4, "gefaerbt": 3, "label": "⟦3/4⟧"}, {"teile": 3, "label": "Gruppe Blau"},
        {"teile": 24, "gefaerbt": 24}]}
    drawing = build(block)
    outlines = [p for p in of_kind(drawing, "rect") if p[5] and p[4] == 22]
    assert len(outlines) == 3
    assert len({(p[1], p[3]) for p in outlines}) == 1
    shaded = [p for p in of_kind(drawing, "rect") if p[7] == visuals.SHADE]
    assert len(shaded) == 3 + 24
    assert shaded[0][3] == pytest.approx(outlines[0][3] / 4)


def test_figure_keeps_aspect_ratio_and_labels_sit_outside():
    block = {"type": "figur", "punkte": {"A": [0, 0], "B": [6, 0], "C": [6, 4], "D": [0, 4]},
             "seiten": [{"von": "A", "nach": "B", "label": "6 cm"}, {"von": "B", "nach": "C"},
                        {"von": "C", "nach": "D"}, {"von": "D", "nach": "A"}],
             "rechte_winkel": ["A"]}
    drawing = build(block)
    sides = [p for p in of_kind(drawing, "line") if p[5] == 1.2]
    bottom, right = sides[0], sides[1]
    assert (bottom[3] - bottom[1]) / (right[2] - right[4]) == pytest.approx(1.5)
    label = next(p for p in of_kind(drawing, "text") if p[5] == "6 cm")
    assert label[2] >= bottom[2]  # below the bottom side, i.e. outside the rectangle


def test_bar_heights_are_proportional_and_null_stays_empty():
    drawing = build({"type": "saeulendiagramm", "kategorien": ["Mo", "Di", "Mi"],
                     "werte": [4, None, 8], "achse_max": 10, "achse_schritt": 2})
    bars = of_kind(drawing, "rect")
    assert len(bars) == 2
    assert bars[1][4] == pytest.approx(2 * bars[0][4])
    assert bars[0][2] + bars[0][4] == pytest.approx(bars[1][2] + bars[1][4])


@pytest.mark.parametrize("block", [
    {"type": "bruchstreifen", "streifen": [{"teile": 25}]},
    {"type": "bruchstreifen", "streifen": [{"teile": 4, "gefaerbt": 5}]},
    {"type": "bruchstreifen", "streifen": []},
    number_line(min=1, max=0),
    number_line(marks=[2]),
    number_line(marks=[{"position": "drei Viertel", "label": "a"}]),
    number_line(ticks=100, tick_labels="alle"),
    number_line(tick_labels=["0", "1"]),
    {"type": "figur", "punkte": {"A": [0, 0]}, "seiten": [{"von": "A", "nach": "B"}]},
    {"type": "figur", "punkte": {"A": [0, 0], "B": [4, 0], "C": [2, 3]},
     "seiten": [{"von": "A", "nach": "B"}, {"von": "A", "nach": "C"}], "rechte_winkel": ["A"]},
    {"type": "figur", "punkte": {"A": [0, 0], "B": [6, 0], "C": [6, 4]},
     "seiten": [{"von": "A", "nach": "B", "label": "6 cm"},
                {"von": "B", "nach": "C", "label": "9 cm"}]},
    {"type": "saeulendiagramm", "kategorien": ["a"], "werte": [1, 2]},
    {"type": "saeulendiagramm", "kategorien": ["a"], "werte": [12], "achse_max": 10},
    {"type": "saeulendiagramm", "kategorien": ["a"], "werte": [-1]},
    {"type": "figur", "punkte": {"A": "x"}},
])
def test_invalid_data_gives_a_reason_and_draws_nothing(block):
    drawing = visuals.build_drawing(block, 460)
    assert drawing.error and drawing.items == []


@pytest.mark.parametrize("width", [120, 200, 460])
def test_drawings_stay_inside_the_available_width(width):
    blocks = [
        {"type": "bruchstreifen", "streifen": [{"teile": 8, "label": "Donaudampfschifffahrt"}]},
        number_line(marks=[{"position": 1, "label": "eine lange Beschriftung"}]),
        {"type": "figur", "punkte": {"A": [0, 0], "B": [9, 0], "C": [9, 2]},
         "seiten": [{"von": "A", "nach": "B", "label": "9 cm"}]},
        {"type": "saeulendiagramm", "kategorien": ["Montag", "Dienstag"], "werte": [1, 2]},
    ]
    for block in blocks:
        drawing = build(block, width)
        assert drawing.width <= width + 6
        for prim in drawing.items:
            x0, y0, x1, y1 = visuals._bounds([prim])
            assert x0 >= -0.01 and y0 >= -0.01
            assert x1 <= drawing.width + 0.01 and y1 <= drawing.height + 0.01


HOSTILE = '<script>x</script> & "q" \'a\' ]]>\x01'


def lesson(blocks, **extra):
    return {"title": "T", "audience": "student",
            "sections": [{"heading": "H", "blocks": blocks}], **extra}


def test_hostile_text_is_escaped_in_svg():
    html = render_html(lesson([{"type": "bruchstreifen", "beschreibung": HOSTILE,
                                "streifen": [{"teile": 2, "label": HOSTILE}]}]))
    assert "<script" not in html
    svg = html[html.index("<svg"):html.index("</svg>") + 6]
    root = ET.fromstring(svg)
    assert root.get("role") == "img" and root.get("aria-label").startswith("<script>")


def test_alt_text_describes_only_what_is_drawn():
    alt = build(number_line(marks=[{"position": "3/4", "label": "A"}])).alt
    assert "0,75" not in alt and "3/4" not in alt and "„A“" in alt


ALL_BLOCKS = [
    {"type": "paragraph", "text": "Vergleiche ⟦3/4⟧ und 2⟦/3⟧, nicht 3/4."},
    {"type": "bruchstreifen", "streifen": [{"teile": 4, "label": HOSTILE}]},
    number_line(marks=[{"position": "3/4", "label": "⟦3/4⟧"}]),
    {"type": "zahlenstrahl", "ticks": 0},
    {"type": "figur", "punkte": {"M": [0, 0]},
     "kreise": [{"mittelpunkt": "M", "radius": 2, "label": "r = 2 cm"}]},
    {"type": "columns", "left": [{"type": "workspace", "lineatur": "karo"}],
     "right": [{"type": "workspace", "lineatur": "volksschule"}]},
    {"type": "niveau_spalte", "niveaus": [
        {"label": "unter", "blocks": [number_line()]},
        {"label": "auf", "blocks": [{"type": "workspace", "lineatur": "linien"}]}]},
    {"type": "bruchstreifen", "streifen": [{"teile": 99}]},
]


def docx_bytes(tmp_path, name, data):
    pytest.importorskip("docx")
    from render_lesson_docx import render
    path = tmp_path / name
    render(data, str(path))
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist()}


def test_docx_is_deterministic_native_and_well_formed(tmp_path):
    first = docx_bytes(tmp_path, "a.docx", lesson(ALL_BLOCKS))
    assert first == docx_bytes(tmp_path, "b.docx", lesson(ALL_BLOCKS))
    assert not [n for n in first if n.startswith("word/media/")]
    root = ET.fromstring(first["word/document.xml"])
    ids = [e.get("id") for e in root.iter(f"{{{WP}}}docPr")]
    ids += [e.get("id") for e in root.iter() if e.tag.endswith("}cNvPr")]
    assert len(ids) == len(set(ids))
    assert all(e.get("descr") for e in root.iter(f"{{{WP}}}docPr"))
    assert len(list(root.iter(f"{{{M}}}f"))) == 2  # the two fractions in running text
    text = "".join(e.text or "" for e in root.iter(f"{{{W}}}t"))
    assert "⟦" not in text and "3/4" in text
    assert "[Abbildung fehlerhaft:" in text
    # The column drawings are narrower than the page.
    widths = [int(e.get("cx")) / 12700 for e in root.iter(f"{{{WP}}}extent")]
    assert max(widths) <= 7.1 * 72 + 6 and min(widths) < 260


def test_html_fraction_is_accessible():
    html = render_html(lesson(ALL_BLOCKS))
    assert 'role="img" aria-label="3/4"' in html
    assert "[Abbildung fehlerhaft:" in html and "⟦3/4⟧" not in html


def test_documents_without_new_features_get_no_extra_css():
    html = render_html(lesson([{"type": "paragraph", "text": "3/4"}]))
    assert ".frac" not in html and ".vis" not in html


def rectangle(**fields):
    return {"type": "figur", "punkte": {"A": [0, 0], "B": [6, 0], "C": [6, 4], "D": [0, 4]},
            "seiten": [{"von": a, "nach": b} for a, b in ("AB", "BC", "CD", "DA")], **fields}


def outline(drawing):
    heaviest = max(p[5] for p in of_kind(drawing, "line"))
    return [p for p in of_kind(drawing, "line") if p[5] == heaviest]


MM = 72 / 25.4


@pytest.mark.parametrize("unit_mm", [5, 10, "12,5"])
def test_einheit_mm_is_true_to_size(unit_mm):
    mm = float(str(unit_mm).replace(",", "."))
    drawing = build(rectangle(einheit_mm=unit_mm))
    bottom, right = outline(drawing)[:2]
    assert bottom[3] - bottom[1] == pytest.approx(6 * mm * MM)
    assert right[2] - right[4] == pytest.approx(4 * mm * MM)
    assert drawing.exact
    svg = visuals.to_svg(drawing)
    root = ET.fromstring(svg)
    # one user unit is one point, and nothing may shrink the picture
    assert float(root.get("style").split("width:")[1].split("pt")[0]) == pytest.approx(
        float(root.get("viewBox").split()[2]))
    assert "max-width:none" in svg


def test_einheit_mm_is_true_to_size_in_docx(tmp_path):
    xml = docx_bytes(tmp_path, "m.docx", lesson([rectangle(einheit_mm=10)]))["word/document.xml"]
    root = ET.fromstring(xml)
    widths = [int(e.get("cx")) for e in root.iter(f"{{{A}}}ext")]
    assert any(abs(w - 60 * 36000) <= 2 for w in widths)  # 36000 EMU per mm
    extent = next(root.iter(f"{{{WP}}}extent"))
    group = [e for e in root.iter(f"{{{A}}}chExt")][0]
    assert (extent.get("cx"), extent.get("cy")) == (group.get("cx"), group.get("cy"))


def test_einheit_mm_too_large_names_the_largest_fitting_value():
    drawing = visuals.build_drawing(rectangle(einheit_mm=40), 460)
    assert drawing.items == [] and "größter passender Wert" in drawing.error
    best = drawing.error.rsplit(": ", 1)[1].replace(",", ".")
    assert visuals.build_drawing(rectangle(einheit_mm=best), 460).error is None
    assert visuals.build_drawing(rectangle(einheit_mm=float(best) + 0.2), 460).error


def test_einheit_mm_contradicting_sketch_is_refused():
    assert visuals.build_drawing(rectangle(einheit_mm=10, massstabsgetreu=False), 460).error


@pytest.mark.parametrize("step,columns,rows", [(1, 7, 5), (2, 4, 3), (4, 3, 2)])
def test_raster_lines_sit_on_the_coordinates(step, columns, rows):
    drawing = build(rectangle(raster=step, einheit_mm=10))
    grid = [p for p in of_kind(drawing, "line") if p[6] == visuals.GRID]
    xs = sorted(p[1] for p in grid if p[1] == p[3])
    ys = sorted(p[2] for p in grid if p[2] == p[4])
    assert (len(xs), len(ys)) == (columns, rows)
    left, bottom = outline(drawing)[0][1], outline(drawing)[0][2]
    assert xs == pytest.approx([left + i * step * 10 * MM for i in range(columns)])
    assert ys[-1] == pytest.approx(bottom)
    assert min(p[5] for p in outline(drawing)) >= 4 * max(p[5] for p in grid)


@pytest.mark.parametrize("raster", [0, -1, "x", 0.01])
def test_unusable_raster_is_refused(raster):
    assert visuals.build_drawing(rectangle(raster=raster), 460).error


def test_automatic_size_is_modest_and_wider_for_shapes_side_by_side():
    bottom = outline(build(rectangle()))[0]
    assert bottom[3] - bottom[1] <= 80 * MM + 0.01
    two = rectangle()
    two["punkte"].update({"E": [7, 0], "F": [13, 0], "G": [13, 4], "H": [7, 4]})
    two["seiten"] += [{"von": a, "nach": b} for a, b in ("EF", "FG", "GH", "HE")]
    drawing = build(two)
    assert 100 * MM < drawing.width <= 460 and drawing.height <= 75 * MM
