#!/usr/bin/env python3
# Copyright 2026 Anthropic, PBC
# Copyright 2026 Learning Commons
# SPDX-License-Identifier: Apache-2.0

"""Render lesson JSON -> a styled, self-contained HTML preview (the teacher-facing view).

Visual design principles:
  - Minimal color. Callouts are distinguished by an icon prefix, not background fill, so they
    survive B+W printing. Student worksheets avoid color entirely.
  - Horizontal rule above each H1 section; no colored section bars.
  - Bullets over paragraphs wherever possible.
  - Shorter student tasks may use a 2-column layout to save pages.
  - Student worksheets follow: task -> instructions -> reminders -> workspace.

Block types (canonical names; legacy aliases accepted, see ALIASES in lesson_common):
  paragraph, labeled, list, h2, h3, callout, table, cards, columns, group, page_break,
  phase_header, fill_in, instructions, workspace, checklist, kompetenzbezug,
  uebergreifende_themen_tag, niveau_spalte, herkunftsblock, bruchstreifen, number_line,
  figur, saeulendiagramm, loesung

Usage:
    python render_lesson_html.py lesson.json -o lesson_preview.html
"""
from __future__ import annotations

import argparse
import base64
import json
import re
import sys
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lesson_common import (  # noqa: E402
    DEFAULT_THEME, Theme, CALLOUT_KINDS,
    btype as _btype, resolve_callout_kind as _resolve_callout_kind,
    answer_profile, expand_document, build_header, preamble_blocks,
    workspace_height, normalize_text, label_text, label_sep, table_row_height,
    coerce_headers, coerce_rows, kompetenz_citation, resolve_niveau_kind, resolve_herkunft,
    split_abbildungen, resolve_abbildung_path, abbildung_missing_marker, abbildung_alt,
    render_with_abbildungen, footer_text, ki_anzeige, resolve_lesetext, resolve_aufgabengitter, resolve_foto,
    LESETEXT_MARKER, LESETEXT_NUMMER, LESETEXT_RAND,
    lineatur_kind, is_quer, table_shares, cell_items, cell_blank, table_zwischenzeilen,
)
from visuals import (  # noqa: E402
    FRACTION_RE, VISUAL_TYPES, build_drawing, lineatur_drawing, error_marker, to_svg, plain,
)

FILL_IN_SIZES = {"short": "6em", "med": "14em", "long": "100%"}

_MIXED_FRACTION = re.compile(r"(\d*)" + FRACTION_RE.pattern)
# theme.css keeps the rules for fractions and figures below this line; they are only
# embedded in pages that need them.
_CSS_EXTRAS = "/* === Brueche und Abbildungen === */"
_CSS_QUER = "/* === Querformat === */"
_CSS_DICHT = "/* === Tabellen mit Spaltenbreiten === */"


# A competence ID has no spaces: <wbr> lets a narrow column break it after a dot, and unlike an
# invisible character it is not copied with the text.
_KOMPETENZ_ID = re.compile(r"\bAT\.[A-Z]+\d+(?:\.[A-Z0-9]+)+")


def _fraction_html(m) -> str:
    whole, num, den = m.groups()
    label = f"{num or '☐'}/{den or '☐'}"
    parts = "".join(f"<span aria-hidden=\"true\">{v or '<i class=\"frac-box\"></i>'}</span>"
                    for v in (num, den))
    frac = f"<span class=\"frac\" role=\"img\" aria-label=\"{label}\">{parts}</span>"
    return f"<span class=\"mixed\">{whole}{frac}</span>" if whole else frac


def md(text) -> str:
    t = escape(normalize_text(text), quote=True)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<i>\1</i>", t)
    # Preserve line structure: text fields use \n for meaningful line breaks (sub-parts,
    # multi-paragraph callouts). Collapsing them produced unreadable prose blobs.
    t = re.sub(r"[ \t]*\n[ \t]*", "<br>", t)
    t = _KOMPETENZ_ID.sub(lambda m: m[0].replace(".", ".<wbr>"), t)
    return _MIXED_FRACTION.sub(_fraction_html, t)


def md_abb(text, abbildungen) -> str:
    """md(), but first resolving any ⟦ABB:datei⟧ tokens in `text` into inline <img>
    tags via the shared render_with_abbildungen()/split_abbildungen() helpers, when the
    carrying block supplies an `abbildungen` array. Markdown-rendered text (through md(),
    unchanged) and image markup (through _abbildung_img) compose in the token's exact
    position — this is the general-block counterpart of verbatim_html(), which stays the
    no-markdown path reserved for kompetenzbezug's quoted competence text.

    Identical to md(text) when `abbildungen` is falsy, so every block that carries no
    `abbildungen` (every block in today's goldens) renders byte-identically."""
    if not abbildungen:
        return md(text)
    parts: list[str] = []
    render_with_abbildungen(text, abbildungen, lambda part: parts.append(md(part)),
                             lambda meta: parts.append(_abbildung_img(meta)))
    return "".join(parts)


def _abbildung_img(meta: dict) -> str:
    """One inline formula image as a self-contained <img> (base64 data URI, so the
    standalone HTML preview never depends on a relative path to the plugin's data
    directory) — or, if the file is absent or unreadable, a visible inline marker.
    Never raises."""
    path = resolve_abbildung_path((meta or {}).get("pfad", ""))
    try:
        data = base64.b64encode(path.read_bytes()).decode("ascii") if path.is_file() else None
    except OSError:
        data = None
    if data is None:
        marker = escape(abbildung_missing_marker(meta), quote=True)
        return f"<span class=\"abb-missing\" role=\"img\" aria-label=\"{marker}\">{marker}</span>"
    alt = escape(abbildung_alt(meta), quote=True)
    return f"<img class=\"abb\" src=\"data:image/png;base64,{data}\" alt=\"{alt}\">"


def verbatim_html(text, abbildungen=None) -> str:
    """Render `text` with NO markdown parsing (escape + literal <br> for real
    newlines only) — the html twin of render_lesson_docx.add_verbatim(). `abbildungen`,
    if given, resolves ⟦ABB:datei⟧ tokens to inline <img> tags via the shared
    split_abbildungen() helper, at their exact position in the quoted text."""
    out = []
    for kind, part in split_abbildungen(text, abbildungen):
        if kind == "text":
            out.append(escape(str(part), quote=True).replace("\n", "<br>"))
        else:
            out.append(_abbildung_img(part))
    return "".join(out)


def answer_space(blk: dict, theme) -> str:
    """Writing space: blank, ruled lines, squared paper or handwriting lines."""
    h = workspace_height(blk, theme)
    kind = lineatur_kind(blk)
    if kind in ("karo", "volksschule"):
        drawing = lineatur_drawing(kind, theme.avail, h, theme.school_year)
        return f"<div class=\"vis\">{to_svg(drawing)}</div>"
    if kind == "linien" or blk.get("ruled", theme.ruled_default):
        gap = float(theme.answer_gap)
        n = max(2, int(round(h / gap)))
        lines = f"<div class=\"ansline\" style=\"height:{gap:g}pt\"></div>" * n
        return f"<div class=\"ans\">{lines}</div>"
    return f"<div class=\"ans\" style=\"height:{h:g}pt\"></div>"


def foto_html(blk: dict, theme) -> str:
    foto = resolve_foto(blk, theme.avail)
    if foto["error"]:
        body = f"<p class=\"vis-error\">{escape(error_marker(foto['error']), quote=True)}</p>"
    else:
        data = base64.b64encode(foto["path"].read_bytes()).decode("ascii")
        body = (f"<img src=\"data:{foto['mime']};base64,{data}\" "
                f"alt=\"{escape(foto['alt'], quote=True)}\" "
                f"style=\"width:{foto['width']:.1f}pt;max-width:100%\">"
                f"<div class=\"foto-quelle\">Foto: {md(foto['quelle'])}</div>")
    label = f"<div class=\"vis-label\">{md(label_text(blk))}</div>" if blk.get("label") else ""
    return f"<div class=\"vis\">{label}{body}</div>"


def visual_html(blk: dict, theme) -> str:
    if blk.get("type") == "foto":
        return foto_html(blk, theme)
    drawing = build_drawing(blk, theme.avail)
    label = (f"<div class=\"vis-label\">{md(label_text(blk))}</div>"
             if blk.get("label") else "")
    body = (f"<p class=\"vis-error\">{escape(error_marker(drawing.error), quote=True)}</p>"
            if drawing.error else to_svg(drawing))
    return f"<div class=\"vis\">{label}{body}</div>"


def lesetext_html(blk: dict, theme: Theme) -> str:
    lt = resolve_lesetext(blk, theme)
    if not lt["absaetze"]:
        return f"<p class=\"vis-error\">{md(LESETEXT_MARKER)}</p>"
    title = f"<div class=\"lt-titel\">{md(lt['titel'])}</div>" if lt["titel"] else ""
    num_w = f"style=\"width:{LESETEXT_NUMMER:g}pt\""
    rand_w = f"style=\"width:{LESETEXT_RAND:g}pt\""
    rows = ""
    for i, a in enumerate(lt["absaetze"], 1):
        rows += ("<tr>" + (f"<td class=\"lt-nr\" {num_w}>{i}</td>" if lt["nummern"] else "")
                 + f"<td>{md(a)}</td>"
                 + (f"<td class=\"lt-rand\" {rand_w}>{'Notizen' if i == 1 else ''}</td>" if lt["rand"] else "") + "</tr>")
    foot = f"<p class=\"kb-cite\">{md(lt['fuss'])}</p>" if lt["fuss"] else ""
    return (f"<div class=\"lesetext\" style=\"font-size:{lt['size']:g}pt;"
            f"line-height:{lt['leading']:g}\">{title}<table>{rows}</table>{foot}</div>")


def css(theme: Theme, extras: bool = False, quer: bool = False, dicht: bool = False) -> str:
    """All styling lives in theme.css (next to this script) so the designer can edit it
    directly. CSS custom properties carry the few themeable values."""
    css_path = Path(__file__).resolve().parent / "theme.css"
    base = css_path.read_text(encoding="utf-8") if css_path.exists() else ""
    base, _, dicht_css = base.partition(_CSS_DICHT)
    base, _, quer_css = base.partition(_CSS_QUER)
    base = base.rstrip() + "\n"
    base, _, rest = base.partition(_CSS_EXTRAS)
    if extras:
        base += _CSS_EXTRAS + rest
    else:
        base = base.rstrip() + "\n"
    # Parts only some documents need; the others keep their stylesheet unchanged.
    if quer:
        base = base.rstrip() + "\n" + _CSS_QUER + quer_css.rstrip() + "\n"
    if dicht:
        base = base.rstrip() + "\n" + _CSS_DICHT + dicht_css
    if not base.strip():
        print(f"warning: {css_path} not found — output will be unstyled", file=sys.stderr)
    try:
        title_size = float(theme.raw.get("title_size", DEFAULT_THEME["title_size"]))
    except (TypeError, ValueError):
        title_size = DEFAULT_THEME["title_size"]
    try:
        body_size = float(theme.raw.get("body_size", DEFAULT_THEME["body_size"]))
    except (TypeError, ValueError):
        body_size = DEFAULT_THEME["body_size"]
    root = (":root{"
            f"--primary:{theme.safe('primary')};--title-color:{theme.safe('title_color')};"
            f"--text:{theme.safe('text')};--muted:{theme.safe('muted')};"
            f"--rule:{theme.safe('rule')};--border:{theme.safe('border')};"
            f"--title-size:{title_size}pt;--body-size:{body_size}pt"
            "}")
    return root + "\n" + base


def render_block(blk: dict, theme: Theme) -> str:
    # Adding a block type or text field? Render it in render_lesson_docx.py in
    # the same commit — the html and docx renderers must emit the same text.
    t = _btype(blk)
    if t == "paragraph":
        return f"<p>{md_abb(blk.get('text', ''), blk.get('abbildungen'))}</p>"
    if t == "labeled":
        lbl = label_text(blk)
        return (f"<p><b>{md(lbl)}{label_sep(lbl)}</b> "
                f"{md_abb(blk.get('text', ''), blk.get('abbildungen'))}</p>")
    if t == "h2":
        return f"<div class=\"h2\">{md(blk.get('text', ''))}</div>"
    if t == "h3":
        return f"<div class=\"h3\">{md(blk.get('text', ''))}</div>"
    if t == "instructions":
        return f"<p class=\"instr\">{md_abb(blk.get('text', ''), blk.get('abbildungen'))}</p>"
    if t in ("list", "checklist"):
        cls = ' class="check"' if t == "checklist" else ""
        tag = "ol" if blk.get("ordered") else "ul"
        items = "".join(f"<li>{md_abb(i, blk.get('abbildungen'))}</li>"
                        for i in blk.get("items", []))
        head = (f"<p class=\"listlabel\"><b>{md(label_text(blk))}</b></p>"
                if blk.get("label") else "")
        return f"{head}<{tag}{cls}>{items}</{tag}>"
    if t == "callout":
        # Models sometimes write "body"/"content" for the content key — tolerate rather than
        # silently rendering an empty box.
        text = blk.get("text") or blk.get("body") or blk.get("content") or ""
        kind = _resolve_callout_kind(blk)
        icon, klass = CALLOUT_KINDS[kind]
        label = label_text(blk)
        head = (f"<div class=\"co-label\"><span class=\"co-icon\">{icon}</span>"
                f"<b>{md(label)}</b></div>" if label
                else f"<div class=\"co-label\"><span class=\"co-icon\">{icon}</span></div>")
        body = (f"<p style=\"margin:0\">{md_abb(text, blk.get('abbildungen'))}</p>"
                if text else "")
        return f"<div class=\"co {klass}\">{head}{body}</div>"
    if t == "cards":
        items = [c if isinstance(c, dict) else {"title": str(c), "text": ""}
                 for c in blk.get("items", [])]
        cards = "".join(
            "<div class=\"card\">"
            f"<div class=\"card-title\">{md(c.get('title', ''))}</div>"
            f"<div class=\"card-body\">{md_abb(c.get('text', ''), blk.get('abbildungen'))}"
            "</div></div>"
            for c in items)
        return f"<div class=\"cards\">{cards}</div>"
    if t == "fill_in":
        size = FILL_IN_SIZES.get(str(blk.get("size", "med")).lower(), FILL_IN_SIZES["med"])
        line = f"<span class=\"fillin\" style=\"width:{size}\"></span>"
        if blk.get("label"):
            return f"<p class=\"fillin-row\"><b>{md(label_text(blk))}:</b> {line}</p>"
        return f"<p class=\"fillin-row\">{line}</p>"
    if t == "phase_header":
        mins = blk.get("minutes")
        right = f"<span class=\"mins\">{md(mins)} min</span>" if mins is not None else ""
        return (f"<div class=\"h2 phase\"><span>{md(blk.get('name', ''))}</span>"
                f"{right}</div>")
    if t == "group":
        inner = "".join(render_block(b, theme) for b in blk.get("blocks", []))
        return f"<div style=\"page-break-inside:avoid\">{inner}</div>"
    if t == "workspace":
        return answer_space(blk, theme)
    if t == "labeled_box":
        label = md(label_text(blk))
        head = f"<p class=\"listlabel\"><b>{label}</b></p>" if label else ""
        return f"{head}{answer_space(blk, theme)}"
    if t == "page_break":
        return "<hr class=\"pagebreak\">"
    if t == "table":
        headers = coerce_headers(blk.get("headers"))
        head = ""
        if headers:
            head = ("<tr>" + "".join(f"<th>{md(str(h).rstrip(': '))}</th>" for h in headers)
                    + "</tr>")
        rows = []
        kompakt = bool(blk.get("kompakt"))
        writing_space = not kompakt or blk.get("empty_row_height_pt") or blk.get("row_height_pt")
        body_rows = coerce_rows(blk.get("rows"))
        ncols = max(len(headers), max((len(r) for r in body_rows), default=1), 1)
        zwischen = table_zwischenzeilen(blk, body_rows)
        for n, r in enumerate(body_rows):
            if n in zwischen:
                text = md_abb(r[0], blk.get("abbildungen")) if r else ""
                rows.append(f"<tr class=\"zwischen\"><td colspan=\"{ncols}\">{text}</td></tr>")
                continue
            # An underscore run is the model writing "blank to fill in" — render it as a
            # real blank cell, not literal underscores.
            r = ["" if str(c).strip().strip("_") == "" and "_" in str(c) else c for c in r]
            full_blank = all(cell_blank(c) for c in r)
            row_h = table_row_height(blk, theme, full_blank=full_blank)
            cells = []
            for c in r:
                style = ""
                if cell_items(c):
                    items = "".join(f"<li>{md_abb(i, blk.get('abbildungen'))}</li>" for i in cell_items(c))
                    cells.append(f"<td><ul class=\"zelle\">{items}</ul></td>")
                    continue
                c = "" if isinstance(c, list) else c
                if writing_space and not str(c).strip():  # td height acts as a minimum; the row still grows
                    style = f" style=\"height:{row_h:g}pt\""
                cells.append(f"<td{style}>{md_abb(c, blk.get('abbildungen'))}</td>")
            rows.append("<tr>" + "".join(cells) + "</tr>")
        classes = [] if headers else ["headless"]
        if blk.get("display") == "large":
            classes.append("display-large")
        after = (f"<p class=\"unterzeile\">{md(blk['unterzeile'])}</p>" if blk.get("unterzeile") else "")
        shares = table_shares(blk, ncols)
        if shares:
            classes += ["spalten"] + (["kompakt"] if kompakt else [])
            cols = "".join(f"<col style=\"width:{100 * s:.3f}%\">" for s in shares)
            # A real thead repeats on every printed page.
            head = f"<colgroup>{cols}</colgroup>" + (f"<thead>{head}</thead>" if head else "")
            return (f"<table lang=\"de\" class=\"{' '.join(classes)}\">{head}"
                    f"<tbody>{''.join(rows)}</tbody></table>{after}")
        klass = f" class=\"{' '.join(classes)}\"" if classes else ""
        return f"<table{klass}>{head}{''.join(rows)}</table>{after}"
    if t == "columns":
        with theme.narrowed((theme.avail - 24) / 2):
            left = "".join(render_block(b, theme) for b in blk.get("left", []))
            right = "".join(render_block(b, theme) for b in blk.get("right", []))
        return f"<div class=\"cols\"><div>{left}</div><div>{right}</div></div>"
    if t == "source_card":
        bits = " · ".join(md(str(blk.get(k))) for k in ("author", "date", "origin")
                          if blk.get(k))
        title = md(blk.get("title", ""))
        excerpt = md_abb(blk.get("excerpt") or blk.get("text") or "", blk.get("abbildungen"))
        meta = f"<span class=\"sc-meta\"> — {bits}</span>" if bits else ""
        return (f"<div class=\"sourcecard\"><div class=\"sc-head\"><b>{title}</b>{meta}</div>"
                f"<div class=\"sc-body\">{excerpt}</div></div>")
    if t == "fill_table":
        headers = coerce_headers(blk.get("headers"))
        row_h = table_row_height(blk, theme, full_blank=True)
        head = ("<tr>" + "".join(f"<th>{md(h)}</th>" for h in headers) + "</tr>") if headers else ""
        try:
            cols = max(1, len(headers) or int(blk.get("cols") or 2))
        except (TypeError, ValueError):
            cols = 2
        cols = min(cols, 12)
        rows_val = blk.get("rows")
        if isinstance(rows_val, list):
            # Mixed rows: a non-empty list renders its cells (a worked example);
            # an empty list [] renders a blank write-in row.
            body = ""
            for r in coerce_rows(rows_val[:50]):
                cells = r[:cols]
                cells += [""] * (cols - len(cells))
                # Underscore runs are write-in blanks, not text (same rule as `table`,
                # and as the docx fill_table path which forwards through _emit_table).
                cells = ["" if str(c).strip().strip("_") == "" and "_" in str(c) else c
                         for c in cells]
                tds = "".join(
                    f"<td>{md_abb(c, blk.get('abbildungen'))}</td>" if str(c).strip()
                    else f"<td style=\"height:{row_h:g}pt\"></td>" for c in cells)
                body += f"<tr>{tds}</tr>"
        else:
            try:
                n = int(blk.get("blank_rows") or rows_val or 3)
            except (TypeError, ValueError):
                n = 3
            n = min(max(1, n), 50)
            body = ("<tr>" + (f"<td style=\"height:{row_h:g}pt\"></td>" * cols) + "</tr>") * n
        return f"<table>{head}{body}</table>"
    if t in VISUAL_TYPES:
        return visual_html(blk, theme)
    if t == "kompetenzbezug":
        # Legally load-bearing: the quote must render as an exact quotation (verbatim —
        # no markdown bold/italic parsing, no reflow) and its citation must always
        # accompany it. Reuses the callout icon/box machinery via CALLOUT_KINDS.
        icon, klass = CALLOUT_KINDS["kompetenz"]
        kid = blk.get("kompetenz_id", "")
        head = (f"<div class=\"co-label\"><span class=\"co-icon\">{icon}</span>"
                f"<b>Kompetenzbezug</b>"
                + (f" <span class=\"kb-id\">{md(kid)}</span>" if kid else "") + "</div>")
        raw = str(blk.get("text", ""))
        quote = verbatim_html(raw, blk.get("abbildungen"))
        body = f"<p class=\"kb-quote\">„{quote}“</p>" if raw else ""
        cite = kompetenz_citation(blk.get("quelle"))
        foot = (f"<p class=\"kb-cite\">Quelle: {md(cite)}</p>" if cite else "")
        return f"<div class=\"co {klass}\">{head}{body}{foot}</div>"
    if t == "uebergreifende_themen_tag":
        label = md(label_text(blk)) if blk.get("label") else "Übergreifende Themen"
        chips = "".join(f"<span class=\"tag-chip\">{md(str(th))}</span>"
                        for th in blk.get("themen", []))
        return f"<div class=\"tagrow\"><span class=\"tagrow-label\">{label}:</span>{chips}</div>"
    if t == "niveau_spalte":
        # Three (or however many) differentiation tiers side by side. Each tier is its own
        # nested block list (expanded/repaired upstream in expand_document — see
        # lesson_common's niveau_spalte branches), rendered through the normal
        # render_block() dispatch, so official curriculum blocks (e.g. kompetenzbezug) and
        # teacher-authored prose keep whatever visual distinction they already have.
        tiers = []
        count = max(1, len(blk.get("niveaus", [])))
        for n in blk.get("niveaus", []):
            disp, slug, _color = resolve_niveau_kind(n.get("label"))
            titel = (f"<span class=\"niveau-titel\">{md(n.get('titel', ''))}</span>"
                     if n.get("titel") else "")
            with theme.narrowed((theme.avail - 14 * (count - 1)) / count - 27):
                body = "".join(render_block(b, theme) for b in n.get("blocks", []))
            tiers.append(f"<div class=\"niveau niveau-{slug}\">"
                         f"<div class=\"niveau-head\"><span class=\"niveau-label\">{md(disp)}"
                         f"</span>{titel}</div>{body}</div>")
        return f"<div class=\"niveau-row\">{''.join(tiers)}</div>"
    if t == "herkunftsblock":
        # Origin marking: distinguishes verbatim official-RIS content from teacher-supplied
        # docs/ material (plan §6.6). Reuses the callout box/icon machinery; the official
        # branch's citation reuses kompetenz_citation() (the one legal citation format the
        # project ships), the docs branch gets a plain free-text origin note instead.
        amtlich, label, icon, slug, _accent = resolve_herkunft(blk)
        head = (f"<div class=\"co-label\"><span class=\"co-icon\">{icon}</span>"
                f"<b>{label}</b></div>")
        with theme.narrowed(theme.avail - 28):
            body = "".join(render_block(b, theme) for b in blk.get("blocks", []))
        foot_text = ""
        if amtlich:
            cite = kompetenz_citation(blk.get("quelle"))
            if cite:
                foot_text = f"Quelle: {cite}"
        else:
            hinweis = blk.get("quelle_hinweis")
            if hinweis:
                foot_text = f"Herkunft: {hinweis}"
        foot = f"<p class=\"kb-cite\">{md(foot_text)}</p>" if foot_text else ""
        return f"<div class=\"co herkunft-{slug}\">{head}{body}{foot}</div>"
    if t == "ki_einsatz":
        # Per-task AI-use rule (KI-Strategie, Perspektive 6). Deliberately compact — it sits
        # next to every task — and never more permissive than written: resolve_ki_einsatz()
        # maps anything missing or unknown to "ohne KI".
        ki = ki_anzeige(blk, theme.student_doc)
        icon = f"<span class=\"co-icon\">{ki['icon']}</span> " if ki["icon"] else ""
        body = f"<p>{icon}<b>{ki['label']}:</b> {md(ki['text'])}</p>"
        if ki["schritte"]:
            body += "<ul>" + "".join(f"<li>{md(s)}</li>" for s in ki["schritte"]) + "</ul>"
        if ki["hinweis"]:
            body += f"<p>{md(ki['hinweis'])}</p>"
        if ki["doku"]:
            body += f"<p class=\"kb-cite\">{md(ki['doku'])}</p>"
        return f"<div class=\"ki-regel ki-{ki['regel']}\">{body}</div>"
    if t == "aufgabengitter":
        items, cols, size, row_h = resolve_aufgabengitter(blk, theme)
        cells = "".join(f"<div>{md(i)}</div>" for i in items)
        return (f"<div class=\"gitter\" style=\"grid-template-columns:repeat({cols},1fr);"
                f"font-size:{size:g}pt;grid-auto-rows:minmax({row_h:g}pt,auto)\">{cells}</div>"
                if items else "")
    if t == "lesetext":
        return lesetext_html(blk, theme)
    # NEVER dump raw JSON into the page — a printed worksheet with {"type": ...} on it is a
    # blocking print-safety failure (seen in real model output: "list" and "labeled_box").
    if blk.get("text"):
        return f"<p>{md_abb(blk.get('text'), blk.get('abbildungen'))}</p>"
    if blk.get("items"):
        return ("<ul>" + "".join(f"<li>{md_abb(i, blk.get('abbildungen'))}</li>"
                                 for i in blk.get("items", [])) + "</ul>")
    # Unknown type with no renderable content: emit nothing. (No debug comment — the type
    # string is model-controlled and could contain "-->" to break out of an HTML comment.)
    return ""


def render(data: dict) -> str:
    data = expand_document(data, data.get("audience", "teacher"))
    theme = Theme(data.get("theme"))
    (theme.answer_height, theme.answer_gap,
     theme.answer_row, theme.ruled_default) = answer_profile(data)
    theme.set_audience(data)
    if is_quer(data):
        theme.avail = 700.0
    hdr = build_header(data)
    out = ["<div class=\"hdr\">"]
    if hdr["eyebrow"]:
        out.append(f"<div class=\"eyebrow\">{md(hdr['eyebrow'])}</div>")
    out.append(f"<div class=\"title\">{md(hdr['title'])}</div>")
    if hdr["meta"]:
        out.append(f"<div class=\"meta\">{md(hdr['meta'])}</div>")
    out.append("</div>")
    if hdr["name_line"]:
        out.append(f"<p class=\"nameline\">{md(hdr['name_line'])}</p>")

    for blk in preamble_blocks(data):
        out.append(render_block(blk, theme))

    LIGHT_TYPES = {"paragraph", "labeled", "list", "checklist", "h2", "h3", "callout",
                   "instructions"}
    HEAVY_TYPES = {"group", "workspace", "labeled_box", *VISUAL_TYPES}
    for section in data.get("sections", []):
        heading = str(section.get("heading") or "").rstrip(": ")
        h1 = f"<div class=\"h1\"><span>{md(heading)}</span></div>" if heading else ""
        # The section heading + leading light blocks + the first atomic item
        # (group/workspace) print as one unbreakable unit, so an instructions box never
        # strands above a page break while its first problem starts the next page.
        blocks = list(section.get("blocks", []))
        unit = [h1]
        glued = 0
        while blocks and glued < 4 and _btype(blocks[0]) in LIGHT_TYPES:
            unit.append(render_block(blocks.pop(0), theme))
            glued += 1
        if blocks and _btype(blocks[0]) in HEAVY_TYPES:
            unit.append(render_block(blocks.pop(0), theme))
        if len(unit) > 1:
            out.append("<div style=\"page-break-inside:avoid\">" + "".join(unit) + "</div>")
        else:
            out.append(h1)
        for blk in blocks:
            out.append(render_block(blk, theme))

    out.append(f"<div class=\"footer\">{md(footer_text(data))}</div>")

    raw_title = str(data.get("title", "Unterrichtsplanung"))
    title = escape(plain(raw_title) if FRACTION_RE.search(raw_title) else raw_title, quote=True)
    body = "".join(out)
    extras = any(f"class=\"{c}" in body for c in ("frac", "vis"))
    dicht = any(c in body for c in ("<table lang=\"de\" class=\"", "<tr class=\"zwischen\"",
                                    "<ul class=\"zelle\"", "<p class=\"unterzeile\""))
    return ("<!DOCTYPE html><html><head><meta charset=\"utf-8\"><title>" + title
            + "</title><style>" + css(theme, extras, is_quer(data), dicht) + "</style></head><body>"
            f"<div class=\"page{' schueler' if theme.student_doc else ''}\">" + body + "</div></body></html>")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", help="lesson JSON file")
    ap.add_argument("-o", "--output", default="lesson_preview.html")
    args = ap.parse_args()
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    Path(args.output).write_text(render(data), encoding="utf-8")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
