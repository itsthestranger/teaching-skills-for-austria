# Copyright 2026 Anthropic, PBC
# Copyright 2026 Learning Commons
# SPDX-License-Identifier: Apache-2.0

"""Shared-content helpers used by all artifact renderers.

The material-source JSON has a `shared` block holding every piece of content that appears in more
than one artifact (standard, anchor task, problems, exit ticket, look-fors, vocabulary,
misconceptions, sentence supports). Renderers expand it via `expand_from_shared`, so shared
content is written once and can never drift between artifacts.
"""
from __future__ import annotations

import os
import re
import sys
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from visuals import FRACTION_RE, MM, PICTURE_TYPES, VISUAL_TYPES, volksschule_row  # noqa: E402

# ---- render-time print-safety repair ---------------------------------------------------
# Two failure classes survive prompt instructions and are repaired structurally instead:
# (1) markdown pipe tables drawn inside prose fields print as literal '|' rows — convert
#     them to real `table` blocks; (2) the ■ unknown-number symbol appearing in an artifact
#     with no defining sentence in THAT artifact (look-fors carry ■ into the observation
#     sheet via from_shared, where the model writes no prose) — append the skill's standard
#     definition line to the first section that uses it.

_PIPE_LINE = re.compile(r"[^|\n]*\|[^|\n]+\|")            # a line with >=2 pipe chars
_SEP_LINE = re.compile(r"^\s*\|?[\s:|\-]+\|?\s*$")        # |---|:---| separator row
UNKNOWN_SYMBOL = "■"
_UNKNOWN_DEFINED = re.compile(
    r"(use|using|write|stands for|symbol|means)[^.]{0,50}■"
    r"|■[^.]{0,50}(for the|stands for|means|is the|if you need)", re.IGNORECASE)


def _parse_pipe_rows(lines: list[str]) -> list[list[str]]:
    rows = []
    for ln in lines:
        if _SEP_LINE.match(ln):
            continue
        rows.append([c.strip() for c in ln.strip().strip("|").split("|")])
    width = max((len(r) for r in rows), default=0)
    return [r + [""] * (width - len(r)) for r in rows]


_INLINE_SEP = re.compile(r"\|\s*:?-{2,}")  # an inline |--- separator (table collapsed to one line)
_BULLET_LINE = re.compile(r"^\s*(?:[•▪‣◦]|[-–])\s+")

# Enumerated sub-parts written mid-prose — "… from Task 1: (a) Predict … (b) Describe …" —
# read as a wall of text. Insert a line break before each "(a)"/"(1)" marker that follows
# sentence-ending punctuation, so every sub-part starts on its own line. Both renderers
# preserve single newlines as line breaks.
_ENUM_MIDPROSE = re.compile(r"(?<=[.!?:;])[ \t]+(?=\((?:[a-h]|\d{1,2})\)\s)")

# Standards bodies write sub-parts as "A. Describe ... B. Describe ..." mid-prose; a verbatim
# standard then renders as a wall of text. Break before each capital-letter marker -- but only
# when the text carries a real enumeration (both "A." and "B." present after sentence ends),
# so initials like "Emmett J. Scott" never trigger it.
_CAP_MARKER = re.compile(r"(?<=[.?])[ \t]+(?=([A-H])\.\s+[A-Z])")


def _repair_cap_subparts(text: str) -> str:
    letters = {m.group(1) for m in _CAP_MARKER.finditer(text)}
    if not {"A", "B"} <= letters:
        return text
    return _CAP_MARKER.sub("\n", text)



def _repair_enum_breaks(blk: dict) -> list[dict]:
    """Put mid-prose enumerated sub-parts ('(a) …', '(2) …') on their own lines."""
    if blk.get("type") == "group":
        return [dict(blk, blocks=[rb for b in blk.get("blocks", [])
                                  for rb in _repair_enum_breaks(b)])]
    if blk.get("type") == "columns":
        return [dict(blk,
                     left=[rb for b in blk.get("left", []) for rb in _repair_enum_breaks(b)],
                     right=[rb for b in blk.get("right", []) for rb in _repair_enum_breaks(b)])]
    if blk.get("type") == "niveau_spalte":
        return [dict(blk, niveaus=[
            dict(n, blocks=[rb for b in n.get("blocks", []) for rb in _repair_enum_breaks(b)])
            for n in blk.get("niveaus", [])])]
    if blk.get("type") == "herkunftsblock":
        return [dict(blk, blocks=[rb for b in blk.get("blocks", [])
                                  for rb in _repair_enum_breaks(b)])]
    if blk.get("type") in ("paragraph", "labeled", "callout") and isinstance(blk.get("text"), str):
        fixed = _repair_cap_subparts(_ENUM_MIDPROSE.sub("\n", blk["text"]))
        if fixed != blk["text"]:
            return [dict(blk, text=fixed)]
    return [blk]


def _repair_inline_bullets(blk: dict) -> list[dict]:
    """Split prose containing bullet-marked lines ('• item') into prose + bullets blocks.
    A paragraph renders newlines as spaces, so bullets written inside a text string run
    together into one unreadable line."""
    if blk.get("type") == "group":
        return [dict(blk, blocks=[rb for b in blk.get("blocks", [])
                                  for rb in _repair_inline_bullets(b)])]
    if blk.get("type") == "columns":
        return [dict(blk,
                     left=[rb for b in blk.get("left", []) for rb in _repair_inline_bullets(b)],
                     right=[rb for b in blk.get("right", []) for rb in _repair_inline_bullets(b)])]
    if blk.get("type") == "niveau_spalte":
        return [dict(blk, niveaus=[
            dict(n, blocks=[rb for b in n.get("blocks", []) for rb in _repair_inline_bullets(b)])
            for n in blk.get("niveaus", [])])]
    if blk.get("type") == "herkunftsblock":
        return [dict(blk, blocks=[rb for b in blk.get("blocks", [])
                                  for rb in _repair_inline_bullets(b)])]
    if blk.get("type") not in ("paragraph", "labeled") or not isinstance(blk.get("text"), str) \
            or "\n" not in blk["text"]:
        return [blk]
    lines = blk["text"].split("\n")
    if not any(_BULLET_LINE.match(ln) for ln in lines):
        return [blk]
    out: list[dict] = []
    buf: list[str] = []
    items: list[str] = []
    first = True

    def flush_text():
        nonlocal first
        t = "\n".join(buf).strip()
        if t:
            out.append(dict(blk, text=t) if first else {"type": "paragraph", "text": t})
            first = False
        buf.clear()

    def flush_items():
        nonlocal first
        if items:
            if first and blk.get("type") == "labeled" and blk.get("label"):
                # The block opens with bullets — keep its label as a lead-in line
                # instead of silently dropping it.
                out.append({"type": "labeled", "label": blk["label"], "text": ""})
            out.append({"type": "list", "items": list(items)})
            first = False
            items.clear()

    for ln in lines:
        if _BULLET_LINE.match(ln):
            flush_text()
            items.append(_BULLET_LINE.sub("", ln, count=1).strip())
        elif ln.strip():
            flush_items()
            buf.append(ln)
        else:
            buf.append(ln)  # blank line — stays in whichever prose run is open
    flush_items()
    flush_text()
    return out or [blk]


def _repair_pipe_tables(blk: dict) -> list[dict]:
    """Split a prose block containing a markdown pipe-table run into prose + table blocks."""
    if blk.get("type") == "group":
        return [dict(blk, blocks=[rb for b in blk.get("blocks", [])
                                  for rb in _repair_pipe_tables(b)])]
    if blk.get("type") == "columns":
        return [dict(blk,
                     left=[rb for b in blk.get("left", []) for rb in _repair_pipe_tables(b)],
                     right=[rb for b in blk.get("right", []) for rb in _repair_pipe_tables(b)])]
    if blk.get("type") == "niveau_spalte":
        return [dict(blk, niveaus=[
            dict(n, blocks=[rb for b in n.get("blocks", []) for rb in _repair_pipe_tables(b)])
            for n in blk.get("niveaus", [])])]
    if blk.get("type") == "herkunftsblock":
        return [dict(blk, blocks=[rb for b in blk.get("blocks", [])
                                  for rb in _repair_pipe_tables(b)])]
    if btype(blk) in ("list", "checklist"):
        # A pipe table inside a bullet item: split the list around it and lift the table out.
        out: list[dict] = []
        cur: list = []
        for item in blk.get("items", []):
            if isinstance(item, str) and _INLINE_SEP.search(item):
                pieces = _repair_pipe_tables({"type": "paragraph", "text": item})
                if any(p.get("type") == "table" for p in pieces):
                    if cur:
                        out.append(dict(blk, items=cur))
                        cur = []
                    out.extend(pieces)
                    continue
            cur.append(item)
        if cur:
            out.append(dict(blk, items=cur))
        return out or [blk]
    if blk.get("type") not in ("paragraph", "labeled", "callout") \
            or not isinstance(blk.get("text"), str):
        return [blk]
    text = blk["text"]
    if "\n" not in text and _INLINE_SEP.search(text):
        # Table collapsed onto one line — restore row boundaries ("| |" marks a row break).
        text = re.sub(r"\|\s+\|", "|\n|", text)
        blk = dict(blk, text=text)
    lines = blk["text"].split("\n")
    if any(_INLINE_SEP.search(ln) for ln in lines):
        # Prose sharing a line with a table row would be swallowed into the table —
        # split "intro text: | a | b |" and "| x | y | trailing text" onto separate lines.
        norm: list[str] = []
        for ln in lines:
            m = re.match(r"^([^|]*[^|\s])\s*(\|.+\|)\s*$", ln)
            if m and not _SEP_LINE.match(ln):
                norm += [m.group(1), m.group(2)]
                continue
            m = re.match(r"^\s*(\|.+\|)\s*([^|]+)$", ln)
            if m and not _SEP_LINE.match(ln):
                norm += [m.group(1), m.group(2)]
                continue
            norm.append(ln)
        lines = norm
    out: list[dict] = []
    buf: list[str] = []
    i, first = 0, True

    def flush():
        nonlocal first
        t = "\n".join(buf).strip()
        if t:
            out.append(dict(blk, text=t) if first else {"type": "paragraph", "text": t})
            first = False
        buf.clear()

    while i < len(lines):
        if _PIPE_LINE.search(lines[i]):
            j = i
            while j < len(lines) and (_PIPE_LINE.search(lines[j]) or _SEP_LINE.match(lines[j])):
                j += 1
            if sum(1 for k in range(i, j) if not _SEP_LINE.match(lines[k])) >= 2:
                flush()
                rows = _parse_pipe_rows(lines[i:j])
                out.append({"type": "table", "headers": rows[0],
                            "rows": rows[1:] or [[""] * len(rows[0])]})
                first = False
                i = j
                continue
        buf.append(lines[i])
        i += 1
    flush()
    return out or [blk]


def _doc_text(sections: list[dict]) -> str:
    parts: list[str] = []

    def walk(v):
        if isinstance(v, str):
            parts.append(v)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)

    walk(sections)
    return "\n".join(parts)



# Keys in `shared` that are document/identity metadata, never expanded as content blocks.
_IDENTITY_KEYS = {"grade", "subject", "duration", "curriculum", "standard_code",
                  "standard_text", "prerequisite_standard", "smps"}


def _is_block(v) -> bool:
    return isinstance(v, dict) and ("type" in v or "blocks" in v)


def _as_blocks(v) -> list[dict]:
    """Coerce a shared-registry value into renderer blocks. Accepts a block dict, a list of
    block dicts, a typeless dict carrying the text/label/items field shapes (the schema's
    stable contract — a `{label, text}` value renders as a labeled block, never as its
    Python repr), or anything else (-> a single paragraph)."""
    if v is None or v == "":
        return []
    if _is_block(v):
        return [v]
    if isinstance(v, dict) and v.get("items"):
        return [{"type": "list", **{k: v[k] for k in ("label", "items") if k in v}}]
    if isinstance(v, dict) and v.get("text"):
        btype = "labeled" if v.get("label") else "paragraph"
        return [{"type": btype, **{k: v[k] for k in ("label", "text") if k in v}}]
    if isinstance(v, list) and v and all(_is_block(x) for x in v):
        return list(v)
    if isinstance(v, list):
        return [{"type": "list", "items": [str(x) for x in v]}]
    return [{"type": "paragraph", "text": str(v)}]


def _facet_text(v) -> str:
    """Flatten a plain facet (string / paragraph / list blocks) to text, or '' if it
    contains richer blocks that should render as-is."""
    blocks = _as_blocks(v)
    if not blocks or not all(b.get("type") in ("paragraph", "list") for b in blocks):
        return ""
    return "\n".join(b.get("text", "") if b.get("type") == "paragraph"
                     else "\n".join(f"- {it}" for it in b.get("items", []))
                     for b in blocks)


def _faceted(val: dict, audience: str) -> list[dict]:
    """Expand a {teacher?, student?, stimulus?} value.

    Student pages: student facet, then stimulus — the worksheet reads task-then-surface —
    and nothing else: teacher script never reaches the worksheet, and a null/absent
    student facet renders nothing (so oral/teacher-led tasks leave no trace).

    Teacher pages: teacher facet as plain script, then the student facet (stimulus last)
    as ONE quoted "Students see" line — the teacher reads their own script and
    the exact prompt students will work from, the way a printed teacher edition shows both.
    Neither facet is a callout: callouts are reserved for the few moments a teacher must not
    miss, and a page where every task is boxed highlights nothing."""
    stimulus = list(_as_blocks(val.get("stimulus")))
    if audience != "teacher":
        return _as_blocks(val.get("student")) + stimulus
    # Script and prompt first, then the surface: above the task number, a drawing reads as
    # part of the previous task.
    out: list[dict] = []
    t_blocks = _as_blocks(val.get("teacher"))
    if len(t_blocks) == 1 and t_blocks[0].get("type") == "list":
        # A list-form script renders as a real list — one glanceable move per line —
        # not a paragraph with dash-prefixed lines.
        out.append(t_blocks[0])
    else:
        t = _facet_text(val.get("teacher"))
        if t:
            out.append({"type": "instructions", "text": t})
        else:
            out.extend(t_blocks)
    s = _facet_text(val.get("student"))
    if s:
        out.append({"type": "labeled", "label": "Sicht der Schüler:innen", "text": s})
    else:
        out.extend(_as_blocks(val.get("student")))
    return out + stimulus


def expand_from_shared(key: str, shared: dict, audience: str = "teacher",
                       blk: dict | None = None) -> list[dict]:
    """Expand a `{"type": "from_shared", "key": ...}` block into plain renderer blocks.

    The registry is freeform: any key the model registered in `shared` resolves the same way.
    The only special case is `standard`, which is stored under `standard_code`/`standard_text`
    rather than a single key.

    audience: "teacher" (lesson plan / observation) or "student" (worksheet).
    blk: the originating from_shared block — carries an optional `label` for numbered tasks.
    """
    shared = dict(shared or {})
    if key == "standard":
        if not (shared.get("standard_text") or shared.get("standard_code")):
            return []
        return [{"type": "callout", "kind": "special",
                 "label": f"{shared.get('standard_code', '')} — Angestrebter Standard".strip(" —"),
                 "text": shared.get("standard_text", "")}]

    val = shared.get(key)
    if isinstance(val, dict) and "loesung" in val:
        # The solution is teacher-only and only ever reaches a page through a `loesung` block.
        val = {k: v for k, v in val.items() if k != "loesung"}
    if val is None or val == "" or val == [] or val == {}:
        return []
    if key in _IDENTITY_KEYS:
        return [{"type": "paragraph", "text": str(val)}]

    if isinstance(val, dict) and not _is_block(val) and (
            "teacher" in val or "student" in val or "stimulus" in val):
        out = _faceted(val, audience)
    else:
        out = _as_blocks(val)

    # `{type: from_shared, key: p1, label: "1"}` — fold the label into the first text-bearing
    # block (scanning past leading diagram blocks, which have nothing to fold into) so a
    # numbered prompt renders on one line, not an orphan number above a paragraph.
    # A label must never render alone. Dispatch on that block's FIELDS, not its
    # type name — type names change (callout -> instructions broke the old version of
    # this); the text/label/items field shapes are the schema's stable contract.
    label = (blk or {}).get("label")
    if label and out:
        i = next((j for j, b in enumerate(out) if btype(b) not in VISUAL_TYPES
                  and (b.get("label") or b.get("text") or b.get("items"))), 0)
        first = out[i]
        if btype(first) in VISUAL_TYPES:  # a figure's label is its caption, not a task number
            out.insert(i, {"type": "labeled", "label": str(label), "text": ""})
        elif first.get("label"):
            out[i] = {**first, "label": f"{label}. {first['label']}"}
        elif first.get("text"):
            out[i] = {"type": "labeled", "label": str(label), "text": first["text"]}
        elif first.get("items"):
            items = list(first["items"])
            out[i] = {"type": "labeled", "label": str(label), "text": str(items[0])}
            if items[1:]:
                out.insert(i + 1, {**first, "items": items[1:]})
        else:
            out.insert(i, {"type": "labeled", "label": str(label), "text": ""})
    return out


_SHORT_PROMPT_CHARS = 700


def _short_prompt(val) -> str:
    """The student prompt for the answer sheet: complete, so the teacher can mark without the
    worksheet beside them. Only long passages (a reading text) are cut."""
    if isinstance(val, dict) and not _is_block(val) and (
            "student" in val or "stimulus" in val or "teacher" in val):
        blocks = _as_blocks(val.get("student")) or _as_blocks(val.get("stimulus"))
    else:
        blocks = _as_blocks(val)
    parts: list[str] = []
    for b in blocks:
        items = b.get("items")
        for text in [b.get("text"), *(items if isinstance(items, list) else [])]:
            if isinstance(text, str) and text.strip():
                parts.append(text.strip())
    line = "\n".join(parts).replace("**", "")
    if len(line) <= _SHORT_PROMPT_CHARS:
        return line
    cut = line.rfind(" ", 0, _SHORT_PROMPT_CHARS)
    head = line[:cut if cut > 0 else _SHORT_PROMPT_CHARS]
    if head.count("⟦") > head.count("⟧"):
        head = head[:head.rfind("⟦")]
    return head.rstrip(" ,;:") + " …"


def _text_or_list(label: str, value) -> list[dict]:
    """A str-or-list solution field: one labeled line, or a labelled bullet list."""
    if isinstance(value, list):
        items = [str(v) for v in value if v not in (None, "")]
        return [{"type": "list", "label": label, "items": items}] if items else []
    if value in (None, ""):
        return []
    return [{"type": "labeled", "label": label, "text": str(value)}]


def _steps_label(shared: dict) -> str:
    """"Rechenweg" if any task of the material calculates, else the neutral "Lösungsweg"."""
    steps = [v["loesung"].get("rechenweg") for v in shared.values()
             if isinstance(v, dict) and isinstance(v.get("loesung"), dict)]
    text = " ".join(str(x) for s in steps if s for x in (s if isinstance(s, list) else [s]))
    return "Rechenweg" if re.search(r"[=<>⟦]|\d\s*[+\-−·*:/]\s*\d", text) else "Lösungsweg"


def expand_loesung(blk: dict, shared: dict) -> list[dict]:
    """Teacher-only answer-sheet entry for one task. `pruefung` is never printed."""
    key = str(blk.get("key", ""))
    val = (shared or {}).get(key)
    sol = val.get("loesung") if isinstance(val, dict) else None
    label = str(blk.get("label") or "Aufgabe")
    if not isinstance(sol, dict) or not (sol.get("ergebnis") not in (None, "")
                                         or sol.get("erwartung")):
        # A silent gap would look like "nothing to check" on the answer sheet.
        return [{"type": "labeled", "label": label, "text": f"[Lösung fehlt: {key}]"}]
    prompt = _short_prompt({k: v for k, v in val.items() if k != "loesung"})
    out = [{"type": "labeled", "label": label, "text": prompt}]
    out += _text_or_list("Ergebnis", sol.get("ergebnis"))
    out += _text_or_list(_steps_label(shared), sol.get("rechenweg"))
    visual = sol.get("visual")
    for v in visual if isinstance(visual, list) else [visual]:
        if isinstance(v, dict) and btype(v) in VISUAL_TYPES + (
                "table", "columns", "group", "lesetext"):
            out.append(v)
        elif v:  # a dropped drawing must be visible (and fails the render), never silent
            out.append({"type": "paragraph", "text": "[Abbildung fehlerhaft: „visual“ kennt "
                        "diesen Baustein nicht]"})
    out += _text_or_list("Erwartung", sol.get("erwartung"))
    mistakes = []
    for m in sol.get("typische_fehler") or []:
        if isinstance(m, dict) and m.get("antwort") not in (None, ""):
            cause = m.get("deutet_auf")
            answer = str(m["antwort"]).strip()
            if not (answer.startswith("„") and answer.endswith("“")):
                answer = f"„{answer}“"
            mistakes.append(answer + (f" → {cause}" if cause else ""))
    out += _text_or_list("Typische Fehler", mistakes)
    return [{"type": "group", "blocks": out}]


def expand_blocks(blocks: list, shared: dict, audience: str = "teacher",
                  solutions: bool = False) -> list[dict]:
    """Replace from_shared and loesung blocks (recursing into containers). `loesung`
    blocks expand to nothing unless `solutions` is set, i.e. for a teacher document."""
    def inner(children):
        return expand_blocks(children, shared, audience, solutions)

    out: list[dict] = []
    for blk in blocks or []:
        btype = blk.get("type")
        if btype == "from_shared":
            out.extend(expand_from_shared(blk.get("key", ""), shared, audience, blk))
        elif btype == "loesung":
            if solutions:
                out.extend(expand_loesung(blk, shared))
        elif btype == "columns":
            out.append({"type": "columns",
                        "left": inner(blk.get("left", [])),
                        "right": inner(blk.get("right", []))})
        elif btype == "niveau_spalte":
            out.append({**blk, "niveaus": [
                {**n, "blocks": inner(n.get("blocks", []))}
                for n in blk.get("niveaus", [])]})
        elif btype == "herkunftsblock":
            out.append({**blk, "blocks": inner(blk.get("blocks", []))})
        elif btype == "group":
            out.append({**blk, "blocks": inner(blk.get("blocks", []))})
        else:
            out.append(blk)
    return out


_PROMPT_TYPES = ("paragraph", "labeled", "callout", "list", "h3")


def _pair_writing_space(blocks: list[dict]) -> list[dict]:
    """Glue a prompt block, any figures after it, and the workspace/answer_box that follows
    so a page break can never separate a question from its figure or writing space
    (renderers keep groups together). Types are compared post-alias (btype)."""
    out: list[dict] = []
    i = 0
    while i < len(blocks):
        b = blocks[i]
        if btype(b) in _PROMPT_TYPES or btype(b) in VISUAL_TYPES:
            j = i + 1
            # A labelled figure after a figure is the next exercise, not part of this one;
            # gluing them all together would push a whole page of exercises along.
            while j < len(blocks) and btype(blocks[j]) in VISUAL_TYPES and not (
                    blocks[j].get("label")
                    and (btype(b) in VISUAL_TYPES or j > i + 2)):
                j += 1
            figures = btype(b) in VISUAL_TYPES or j > i + 1
            writing = ("workspace", "labeled_box") if figures else ("workspace",)
            end = j + 1 if j < len(blocks) and btype(blocks[j]) in writing else j
            if end > i + 1:
                out.append({"type": "group", "blocks": blocks[i:end]})
                i = end
                continue
        out.append(b)
        i += 1
    return out


def _strip_heading_echo(section: dict) -> dict:
    """Drop a leading repeat of the section heading from the first text block —
    'If you finish early' + text starting 'If you finish early: …' prints twice."""
    heading = str(section.get("heading", "")).strip().rstrip(":").strip()
    blocks = section.get("blocks") or []
    if not heading or len(heading) < 4 or not blocks:
        return section
    first = blocks[0]
    btype = first.get("type")
    target = first if btype in ("paragraph", "labeled", "callout") else None
    if btype == "group" and first.get("blocks"):
        inner = first["blocks"][0]
        target = inner if inner.get("type") in ("paragraph", "labeled", "callout") else None
    if not target or not isinstance(target.get("text"), str):
        return section
    m = re.match(r"\s*\**" + re.escape(heading) + r"\**\s*[:!.—–-]\s*", target["text"],
                 re.IGNORECASE)
    if not m or not target["text"][m.end():].strip():
        return section
    fixed = dict(target, text=target["text"][m.end():])
    if btype == "group":
        new_first = dict(first, blocks=[fixed] + first["blocks"][1:])
    else:
        new_first = fixed
    return {**section, "blocks": [new_first] + blocks[1:]}


def _drop_idle_page_breaks(sections: list[dict]) -> list[dict]:
    """Without a page break that nothing follows (the end, or the next break): it would only
    print a blank page, or the footer note on a page of its own."""
    out = []
    follows = False
    for s in reversed(sections):
        blocks = []
        for b in reversed(s.get("blocks") or []):
            if btype(b) != "page_break":
                follows = True
            elif follows:
                follows = False
            else:
                continue
            blocks.append(b)
        follows = follows or bool(s.get("heading"))
        out.append({**s, "blocks": blocks[::-1]})
    return out[::-1]


def expand_document(data: dict, audience: str = "teacher") -> dict:
    """Return a copy of a document dict with all from_shared blocks expanded."""
    shared = data.get("shared", {})
    doc = dict(data)
    # Solutions need an explicit teacher audience: a document that says nothing about its
    # audience might be handed to students.
    solutions = audience == "teacher" and data.get("audience") == "teacher"
    doc["sections"] = [
        {**s, "blocks": expand_blocks(s.get("blocks", []), shared, audience, solutions)}
        for s in data.get("sections", [])
    ]
    # Print-safety repair pass — post-expansion so it covers model prose AND shared content,
    # in every artifact and both output formats (HTML and docx render through here).
    doc["sections"] = [
        {**s, "blocks": _pair_writing_space(
            [rb for b in s.get("blocks", [])
             for eb in _repair_enum_breaks(b)
             for tb in _repair_pipe_tables(eb)
             for rb in _repair_inline_bullets(tb)])}
        for s in doc["sections"]
    ]
    doc["sections"] = _drop_idle_page_breaks([_strip_heading_echo(s) for s in doc["sections"]])
    text = _doc_text(doc["sections"])
    if UNKNOWN_SYMBOL in text and not _UNKNOWN_DEFINED.search(text):
        for s in doc["sections"]:
            if UNKNOWN_SYMBOL in _doc_text([s]):
                s.setdefault("blocks", []).append(
                    {"type": "paragraph",
                     "text": "*The symbol ■ stands for the unknown number.*"})
                break
    return doc


# ============================================================================
# Shared rendering primitives — format-agnostic helpers used by every renderer.
# Moved from render_lesson_html.py so render_lesson_docx.py can import the same
# theme, alias, callout, and grade-band logic without duplication.
# ============================================================================

DEFAULT_FOOTER_NOTE = (
    "Konsolidierter RIS-Text, unverbindliche Fassung. Rechtsverbindlich ist die im "
    "Bundesgesetzblatt (BGBl.) kundgemachte Fassung. "
    "Ohne Gewähr: KI-generierter Entwurf, vor dem Einsatz fachlich prüfen."
)

# An answer sheet without any curriculum text (practice, an adapted worksheet).
PLAIN_FOOTER_NOTE = "Ohne Gewähr: KI-generierter Entwurf, vor dem Einsatz fachlich prüfen."

# A worksheet quotes no curriculum text, so the legal notice has nothing to refer to there; it
# stays on every teacher document. The AI label is needed on both.
STUDENT_FOOTER_NOTE = "Mit KI erstellt."


def _quotes_official_text(value) -> bool:
    if isinstance(value, dict):
        if value.get("type") == "kompetenzbezug" or (
                value.get("type") == "herkunftsblock" and value.get("amtlich") is True):
            return True
        value = list(value.values())
    return isinstance(value, list) and any(map(_quotes_official_text, value))


PICTURE_CREDIT = "Bilder: OpenMoji (openmoji.org), CC BY-SA 4.0."


def picture_credit(node) -> str:
    """Credit line if any block below `node` shows a licensed library picture, else ""."""
    from pictures import key_of, words

    def names(v):
        if isinstance(v, str):
            yield v
        elif isinstance(v, dict):
            yield v.get("bild")
        elif isinstance(v, list):
            for x in v:
                yield from names(x)

    if isinstance(node, dict):
        if node.get("type") in PICTURE_TYPES:
            shown = (n for k in ("bild", "bilder", "karten", "woerter", "teile",
                                      "mengen")
                     for n in names(node.get(k)))
            if any(str(words().get(key_of(n), {}).get("quelle", "")).startswith("openmoji")
                   for n in shown if n):
                return PICTURE_CREDIT
        node = list(node.values())
    if isinstance(node, list):
        return next(filter(None, map(picture_credit, node)), "")
    return ""


def footer_text(data: dict) -> str:
    """Closing note plus, where pictures are used, the credit their licence requires. The
    credit is added to a custom `footer_note` as well."""
    credit = picture_credit(data.get("sections"))
    return " ".join(filter(None, (_closing_note(data).rstrip(), credit)))


def _closing_note(data: dict) -> str:
    """Closing note of an already expanded document. Anything not marked as a student
    document, or quoting official text, carries the full legal notice."""
    if data.get("footer_note"):
        return str(data["footer_note"])
    if data.get("audience") == "student" and not data.get("standard_text") \
            and not _quotes_official_text(data.get("sections")):
        return STUDENT_FOOTER_NOTE
    if data.get("id") == "loesungen" and not data.get("standard_text") \
            and not _quotes_official_text([data.get("shared"), data.get("sections")]):
        return PLAIN_FOOTER_NOTE
    return DEFAULT_FOOTER_NOTE


DEFAULT_THEME = {
    "primary": "#17A267", "title_color": "#14613F",
    "text": "#222222", "muted": "#666666", "rule": "#D0D4D8", "border": "#CBD2D8",
    "title_size": 22, "body_size": 10.5,
}
HEX = re.compile(r"^#[0-9A-Fa-f]{3,8}$")

# Legacy block-type names -> canonical names. Keeps existing lesson JSONs rendering.
ALIASES = {"subheading": "h3", "bullets": "list", "answer_box": "workspace",
           "data_table": "table",
           # frame_bank retired as a component: legacy JSON renders as a plain
           # labeled list — sentence supports are ordinary text the model
           # composes, not a boxed special.
           "frame_bank": "list",
           "zahlenstrahl": "number_line"}


def btype(blk: dict) -> str:
    t = blk.get("type") or "paragraph"
    return ALIASES.get(t, t)


# Callout kinds: semantic name -> (icon, css class). Legacy `style`/`role` values map in.
# "kompetenz" is not selected via resolve_callout_kind() (kompetenzbezug is its own block
# type, not a callout `kind` value) — both renderers pull it directly by key so the
# kompetenzbezug block reuses the same icon/box machinery as an ordinary callout.
CALLOUT_KINDS = {
    "special":      ("⭐", "special"),
    "student-task": ("📌", "task"),
    "teacher-note": ("✋", "tnote"),
    "student-note": ("✋", "snote"),
    "kompetenz":    ("§", "kompetenz"),
}
CALLOUT_ALIASES = {
    "accent": "special", "standard": "special",
    "info": "student-task", "activity": "student-task",
    "note": "teacher-note", "tip": "teacher-note",
    "warning": "teacher-note", "caution": "teacher-note", "important": "special",
}


def resolve_callout_kind(blk: dict) -> str:
    raw = str(blk.get("kind") or blk.get("role") or blk.get("style") or "student-task").lower()
    return raw if raw in CALLOUT_KINDS else CALLOUT_ALIASES.get(raw, "student-task")


class Theme:
    def __init__(self, overrides: dict | None):
        t = dict(DEFAULT_THEME)
        t.update(overrides or {})
        self.raw = t
        self.answer_height, self.answer_gap, self.answer_row = 120.0, 22.0, 96.0
        self.ruled_default = False
        self.student_doc = False
        # Width in pt available to a figure at the current nesting level, and the school
        # year (for the handwriting lineatur). Both are set by the renderer.
        self.avail = 460.0
        self.school_year = None

    def set_audience(self, data: dict) -> None:
        """Audience and school year; worksheets get type children of that age can read
        unless the source sets `body_size` itself."""
        self.student_doc = data.get("audience") == "student"
        self.school_year = grade_number(data)
        if self.student_doc and not (data.get("theme") or {}).get("body_size"):
            year = self.school_year
            self.raw["body_size"] = (11 if year is None or year > 4 else 13 if year > 2 else 14)

    @contextmanager
    def narrowed(self, width: float):
        """Render nested content (column, tier, box) with a smaller available width."""
        outer, self.avail = self.avail, width
        try:
            yield
        finally:
            self.avail = outer

    def safe(self, key: str) -> str:
        val = str(self.raw.get(key, DEFAULT_THEME.get(key, "")))
        return val if HEX.match(val) else str(DEFAULT_THEME.get(key, "#222222"))


def meta_text(meta) -> str:
    """Normalize `meta` to a display string. The schema says it's a string, but models
    sometimes emit a list of {label, value} dicts — join those as 'Label: value · …'."""
    if isinstance(meta, dict):
        meta = [meta]
    if isinstance(meta, (list, tuple)):
        parts = []
        for item in meta:
            if isinstance(item, dict):
                label = str(item.get("label") or "").rstrip(":").strip()
                value = str(item.get("value") or item.get("text") or "").strip()
                parts.append(f"{label}: {value}" if label and value else (value or label))
            elif item:
                parts.append(str(item))
        return " · ".join(p for p in parts if p)
    return str(meta) if meta else ""


# Competence ids of lower secondary ("AT.LP23.SEK1.M.ZAHLEN.K2.01"): there "2. Klasse" is
# the second class of Sekundarstufe I, i.e. school year 6.
_SEK1_ID = re.compile(r"\.SEK1\.(?:[\w\-]+\.)*K[1-4](?!\d)")


def is_sek1(*values) -> bool:
    """True if any string anywhere inside `values` carries a SEK1 competence id."""
    stack = list(values)
    while stack:
        v = stack.pop()
        if isinstance(v, str):
            if _SEK1_ID.search(v):
                return True
        elif isinstance(v, dict):
            stack.extend(v.values())
        elif isinstance(v, list):
            stack.extend(v)
    return False


def grade_number(data: dict):
    """Best-effort school year: 0 for kindergarten, 1-12, or None. Primary school counts
    1-4; the classes 1-4 of a SEK1 document are school years 5-8. `data["_sek1"]` is the
    hint render_documents.build_doc derives from the whole multi-document source."""
    shared = data.get("shared") or {}
    sek1 = bool(data.get("_sek1")) or is_sek1(shared, data.get("sections"))

    def year(n: int, s: str) -> int:
        primary = "stufe" in s or "volksschule" in s or s.startswith("sch")
        return n + 4 if sek1 and 1 <= n <= 4 and not primary else n

    for src in (data.get("grade"), shared.get("grade") if isinstance(shared, dict) else None):
        s = str(src or "").strip().lower()
        if not s:
            continue
        if s == "k" or "kindergarten" in s or s.startswith("kind"):
            return 0
        m = re.search(r"\d{1,2}", s)
        if m:
            return year(int(m.group(0)), s)
    for which, src in (("eyebrow", data.get("eyebrow")), ("meta", meta_text(data.get("meta")))):
        s = str(src or "").lower()
        if "kindergarten" in s:
            return 0
        m = (re.search(r"\bgrade[:\s]*(k|\d{1,2})\b", s)
             or re.search(r"\b(\d{1,2})(?:st|nd|rd|th)[\s-]*grade\b", s))
        if not m and which == "eyebrow":
            m = re.search(r"^\s*(k|1[0-2]|[1-9])(?:st|nd|rd|th)?\b"
                          r"(?!\s*(?:min|minute|hour|problem|tier|page|point|task|question))", s)
        if m:
            g = m.group(1)
            return 0 if g == "k" else year(int(g), s)
    return None


def answer_profile(data: dict) -> tuple:
    """Grade-banded writing-space defaults:
    (height pt, ruled line gap pt, table-row pt, ruled by default).

    Math work space is open by default; a block's explicit `ruled: true`
    still gets the band's gap, so a grade-1 sentence answer gets K-2 pitch."""
    n = grade_number(data)
    if n is None:
        return 120.0, 22.0, 96.0, False
    shared = data.get("shared")
    shared = shared if isinstance(shared, dict) else {}
    # smps (Standards for Mathematical Practice) is the most reliable math signal — it is
    # math-only and the math reference mandates it, whereas shared.subject is often omitted.
    is_math = bool(shared.get("smps")) or "math" in " ".join(str(x or "") for x in (
        shared.get("subject"), data.get("eyebrow"), data.get("title"))).lower()
    if n <= 2:
        return 200.0, 40.0, 160.0, not is_math
    if n <= 5:
        return 150.0, 28.0, 126.0, not is_math
    if n <= 8:
        return 130.0, 24.0, 108.0, False
    return 116.0, 22.0, 96.0, False


WORKSPACE_SIZES = {"small": 70.0, "med": 130.0, "large": 220.0}
FILL_IN_CHARS = {"short": 12, "med": 28, "long": 60}  # underscore counts for non-CSS formats


def workspace_height(blk: dict, theme: Theme) -> float:
    """Resolve a workspace block's height in points (format-agnostic)."""
    h = blk.get("height_pt")
    if h is None:
        h = _lines_height(blk, theme)
    if h is None:
        h = WORKSPACE_SIZES.get(str(blk.get("size", "")).lower())
    if h is None:
        h = theme.answer_height
    try:
        return float(h)
    except (TypeError, ValueError):
        return float(theme.answer_height)


def _lines_height(blk: dict, theme: Theme):
    """Height for `zeilen` writing lines (`karo`: rows of squares), or None."""
    n = blk.get("zeilen")
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 40:
        return None
    kind = lineatur_kind(blk)
    if kind == "karo":
        return n * 5 * MM
    if kind == "volksschule":
        return n * volksschule_row(theme.school_year)
    return n * float(theme.answer_gap)


def lineatur_kind(blk: dict) -> str:
    """The writing surface a workspace asks for: "karo", "linien", "volksschule" or "" (as
    before: open space, or ruled when `ruled`/the grade band says so)."""
    kind = str(blk.get("lineatur") or "").strip().lower()
    return kind if kind in ("karo", "linien", "volksschule") else ""


def label_text(blk: dict) -> str:
    """Normalized label string — strips a trailing colon so renderers can add their own
    consistently without doubling it."""
    return str(blk.get("label", "")).rstrip(":")


def label_sep(label: str) -> str:
    """Separator after a label: numeric labels (task numbers like "1", "2a") get a period;
    word labels ("Anchor task", "Exit ticket") get a colon. A label that already ends in a
    period gets no extra separator."""
    s = label.strip()
    if s.endswith(".") or not re.search(r"\w", s):  # "★" stands on its own
        return ""
    return "." if re.fullmatch(r"\d+[a-z]?", s, re.IGNORECASE) else ":"


def normalize_text(text) -> str:
    """Format-agnostic text fixups applied before any inline-markdown parse."""
    t = str(text)
    t = re.sub(r"(?<!_)_{3,9}(?!_)", "______", t)
    t = re.sub(r"\s+\|\s+", " · ", t)
    return t


_MD_TOKEN = re.compile(r"(\*\*.+?\*\*|(?<!\*)\*(?!\s).+?(?<!\s)\*(?!\*)|\n)")


def md_tokens(text) -> list:
    """Parse mini-markdown into format-neutral tokens.

    Returns a list of (text, attrs) where attrs is a dict with optional 'bold',
    'italic', 'break' keys. normalize_text() is applied first."""
    t = normalize_text(text)
    out = []
    for part in _MD_TOKEN.split(t):
        if not part:
            continue
        if part == "\n":
            out.append(("", {"break": True}))
        elif part.startswith("**") and part.endswith("**"):
            out.append((part[2:-2], {"bold": True}))
        elif part.startswith("*") and part.endswith("*"):
            out.append((part[1:-1], {"italic": True}))
        else:
            out.append((part, {}))
    return out


def split_fractions(text) -> list[tuple[str, object]]:
    """Split text into ("text", str) and ("frac", (numerator, denominator)) parts."""
    text = str(text)
    parts: list[tuple[str, object]] = []
    pos = 0
    for m in FRACTION_RE.finditer(text):
        if m.start() > pos:
            parts.append(("text", text[pos:m.start()]))
        parts.append(("frac", (m.group(1), m.group(2))))
        pos = m.end()
    if pos < len(text):
        parts.append(("text", text[pos:]))
    return parts


def coerce_rows(rows) -> list[list]:
    """Normalize model-emitted table rows. Each row must be a list of cells, but models
    sometimes emit a bare string ("Total: $5.99"), a dict ({"label": ..., "value": ...}),
    or null — coerce instead of crashing (docx KeyError) or garbling (one cell per
    character); null becomes a blank write-in row."""
    if isinstance(rows, str):
        # The whole rows value drawn as one pipe string — restore rows and cells.
        rows = _parse_pipe_rows(rows.splitlines()) if "|" in rows else [[rows]]
    out: list[list] = []
    for r in rows or []:
        if isinstance(r, list):
            out.append(r)
        elif isinstance(r, dict):
            out.append(list(r.values()))
        elif r is None:
            out.append([])
        else:
            out.append([str(r)])
    return out


def coerce_headers(headers) -> list:
    """Normalize table headers. A bare string ("Item | Cost") is the pipe-joined header
    row a model meant — split it; a dict's values are its labels; any other non-list
    becomes a single header."""
    if isinstance(headers, list):
        return headers
    if not headers:
        return []
    if isinstance(headers, dict):
        return list(headers.values())
    s = str(headers)
    if "|" in s:
        parsed = _parse_pipe_rows([s])
        return parsed[0] if parsed else []
    return [s]


def is_quer(data: dict) -> bool:
    """True for a document in landscape (`"format": "quer"`); anything else is portrait."""
    return str(data.get("format") or "").strip().lower() == "quer"


def table_shares(blk: dict, ncols: int) -> list[float] | None:
    """Column widths of a table as shares of 1, or None for the default layout. `breiten` must
    hold one positive number per column; otherwise the columns are equal, with a warning, so
    that a wrong list never costs the reader the table."""
    raw = blk.get("breiten")
    if not raw and not blk.get("kompakt"):
        return None
    values = [v for v in raw if isinstance(v, (int, float)) and not isinstance(v, bool)
              and 0 < v < float("inf")] if isinstance(raw, list) else []
    if raw and (len(values) != len(raw) or len(raw) != ncols):
        print(f"warning: table: `breiten` needs {ncols} positive numbers, got {raw!r}; "
              "using equal columns", file=sys.stderr)
        values = []
    values = values or [1] * ncols
    return [v / sum(values) for v in values]


def cell_items(cell) -> list[str] | None:
    """The entries of a table cell written as a list, or None for an ordinary cell."""
    return [str(c) for c in cell if str(c).strip()] if isinstance(cell, list) else None


def cell_blank(cell) -> bool:
    return not (cell_items(cell) if isinstance(cell, list) else str(cell).strip())


def table_zwischenzeilen(blk: dict, rows: list) -> set[int]:
    """Rows printed as one shaded cell over the full width (`zwischenzeilen`, counted from 0).
    Only the first cell is printed there; anything that would be lost is reported."""
    raw = blk.get("zwischenzeilen") or []
    raw = raw if isinstance(raw, list) else [raw]
    good = {i for i in raw if isinstance(i, int) and not isinstance(i, bool) and 0 <= i < len(rows)}
    if len(good) != len(raw):
        print(f"warning: table: `zwischenzeilen` needs different row numbers from 0 to {len(rows) - 1}, "
              f"got {raw!r}; the others are ignored", file=sys.stderr)
    for i in sorted(good):
        if any(not cell_blank(c) for c in rows[i][1:]):
            print(f"warning: table: row {i} is a Zwischenzeile; only its first cell is printed",
                  file=sys.stderr)
    return good


def table_row_height(blk: dict, theme: Theme, *, full_blank: bool) -> float:
    """Minimum height (pt) for a table row containing empty writing-space cells.
    An explicit empty_row_height_pt / row_height_pt wins (floored at the 40pt
    writable minimum the deterministic checks enforce) — a sort grid whose cells
    take an X is deliberately shorter than a sentence row, and flooring it to
    the grade band printed near-blank pages of grid. The band sizes rows only
    when the model didn't say."""
    try:
        explicit = float(blk.get("empty_row_height_pt")
                         or blk.get("row_height_pt") or 0)
    except (TypeError, ValueError):
        explicit = 0.0
    band = theme.answer_row
    if theme.student_doc:
        if explicit:
            return max(explicit, 40.0)
        return band if full_blank else 0.45 * band
    return explicit or 36.0


def preamble_blocks(data: dict) -> list[dict]:
    """Top-level standard / prerequisite / practices blocks rendered between the header
    and the first section. Shared by both formats so the preamble can never drift."""
    blocks: list[dict] = []
    if data.get("standard_text"):
        label = f"{data.get('standard_code', '')} — Angestrebter Standard".strip(" —")
        blocks.append({"type": "callout", "kind": "special", "label": label,
                       "text": data["standard_text"]})
    if data.get("prerequisite_standard"):
        blocks.append({"type": "labeled", "label": "Baut auf",
                       "text": data["prerequisite_standard"]})
    if data.get("smps"):
        blocks.append({"type": "labeled", "label": "Prozessbezogene Kompetenzen",
                       "text": "; ".join(data["smps"])})
    return blocks


def build_header(data: dict) -> dict:
    """Format-agnostic header fields: eyebrow, title, meta string, optional name_line."""
    meta = meta_text(data.get("meta"))
    if not meta:
        bits = [data.get("standard_code"), data.get("grade"), data.get("duration"),
                data.get("curriculum")]
        if data.get("materials"):
            bits.append("Materialien: " + ", ".join(data["materials"]))
        meta = " · ".join(str(b) for b in bits if b)
    name_line = ""
    if meta and data.get("audience") == "student" and re.search(r"name\s*:", meta, re.I):
        name_line, meta = meta, ""
    return {"eyebrow": data.get("eyebrow", ""), "title": data.get("title", "Unterrichtsplanung"),
            "meta": meta, "name_line": name_line}


# niveau_spalte tier labels -> (display text, css/docx-safe slug, accent color). Colors
# reuse existing callout hues (tnote amber / special green / kompetenz indigo) rather than
# inventing a new palette, so "below/at/above level" reads as a natural extension of the
# existing icon-and-border visual language instead of a fourth unrelated color scheme.
# The literal label text still carries the distinction in B+W print; color is a bonus.
NIVEAU_KINDS = {
    "unter": ("Unter dem Niveau", "unter", "#E8C98A"),
    "auf":   ("Auf dem Niveau", "auf", "#5BB088"),
    "über":  ("Über dem Niveau", "ueber", "#7A8CC4"),
    "ueber": ("Über dem Niveau", "ueber", "#7A8CC4"),  # ASCII-typed alias for "über"
}


def resolve_niveau_kind(label) -> tuple[str, str, str]:
    """Resolve a niveau_spalte tier's `label` to (display text, css slug, accent color).
    An unrecognized label (a model-authored custom tier name) still renders — as its own
    text, a generic slug, and the neutral border color — rather than being dropped."""
    raw = str(label or "").strip()
    known = NIVEAU_KINDS.get(raw.lower())
    if known:
        return known
    return (raw or "Niveau", "sonst", "#CBD2D8")


def kompetenz_citation(quelle) -> str:
    """Format a `kompetenzbezug` block's `quelle` dict into one citation line —
    "kurztitel, teil, kundmachung (NOR: ...; Stand: ...)". Shared by both renderers so the
    legal citation that must accompany every quoted competence text can never drift or be
    dropped by one format and not the other."""
    q = quelle if isinstance(quelle, dict) else {}
    head = ", ".join(str(q[k]) for k in ("kurztitel", "teil", "kundmachung") if q.get(k))
    tail = "; ".join(f"{lbl}: {q[k]}" for k, lbl in (("nor", "NOR"), ("stand", "Stand"))
                     if q.get(k))
    if head and tail:
        return f"{head} ({tail})"
    return head or tail


# ============================================================================
# Origin marking (herkunftsblock) — distinguishes verbatim official-RIS content
# from teacher-supplied `docs/` material, per plan §6.6: "everything from docs/
# is presented as teacher-supplied and never as official/RIS". The amtlich
# branch reuses the kompetenz icon/accent (both mean "this is the official
# regulation text, cite your source" — see kompetenz_citation() above, the one
# legal citation format the project ships); the docs branch gets its own icon
# and accent so the two stay distinguishable by icon + label text alone in
# grayscale print, color being a bonus (same B+W-safe principle as every other
# callout kind in CALLOUT_KINDS).
# ============================================================================

HERKUNFT_ICON = {True: CALLOUT_KINDS["kompetenz"][0], False: "\U0001F4C1"}  # "\U0001F4C1" = folder
HERKUNFT_LABEL = {True: "Amtliche Quelle (RIS)", False: "Lehrkraft-Material (nicht amtlich)"}
HERKUNFT_SLUG = {True: "amtlich", False: "docs"}
HERKUNFT_ACCENT = {True: "#7A8CC4", False: "#B2652E"}


def resolve_herkunft(blk: dict) -> tuple[bool, str, str, str, str]:
    """Resolve a `herkunftsblock`'s `amtlich` field to (amtlich, label, icon, css
    slug, accent color). Only `amtlich is True` renders as official RIS content;
    any other value — False, missing, None, or a stray non-bool the model wrote —
    renders as teacher-supplied. Origin marking must never default to claiming
    official status when the flag is absent or ambiguous: a reader who cannot
    tell must be shown "not official", never the reverse."""
    amtlich = blk.get("amtlich") is True
    return (amtlich, HERKUNFT_LABEL[amtlich], HERKUNFT_ICON[amtlich],
            HERKUNFT_SLUG[amtlich], HERKUNFT_ACCENT[amtlich])


# ============================================================================
# AI-use rule per task (ki_einsatz) — the decision the KI-Strategie für Österreichs
# Schulen (BMB 2026, Perspektive 6) asks the teacher to make before a task and to make
# transparent to the class: AI "nicht, unterstützend oder für bestimmte Arbeitsschritte".
# Three values, nothing else. Wherever the value is missing, unknown, or names
# Arbeitsschritte without listing any, the block renders as the strictest rule ("ohne
# KI") — a worksheet must never grant more AI use than the author actually wrote down,
# the same "never default to the permissive reading" principle as resolve_herkunft().
# pruefe_verankerung.py reports those cases as violations, so the fallback is a print
# safety net, not a silent repair.
# ============================================================================

KI_REGELN = ("nicht", "unterstuetzend", "arbeitsschritte")
KI_ICON = "\U0001F916"  # robot face; the label text carries the meaning in B+W print
KI_LABEL = "KI-Einsatz"
KI_TEXT = {
    "nicht": "Ohne KI. Hier wird ohne KI-Werkzeuge gearbeitet.",
    "unterstuetzend": ("KI unterstützend erlaubt: für Rückfragen, Hinweise oder zum "
                       "Überprüfen. Die Lösung entsteht selbst."),
    "arbeitsschritte": "KI nur für diese Arbeitsschritte:",
}
KI_DOKUMENTIEREN = "KI-Einsatz dokumentieren und den eigenen Beitrag erläutern."


def resolve_ki_einsatz(blk: dict) -> tuple[str, str, list[str], str]:
    """Resolve a `ki_einsatz` block to (regel, text, arbeitsschritte, dokumentieren).

    `regel` is always one of KI_REGELN. `arbeitsschritte` is non-empty only for
    "arbeitsschritte", and only a real list of non-empty strings counts. `dokumentieren`
    is the reminder that learners document their AI use (Perspektive 6), present exactly
    when some AI use is allowed."""
    regel = str(blk.get("regel") or "").strip().lower()
    roh = blk.get("arbeitsschritte")
    schritte = [s.strip() for s in (roh if isinstance(roh, list) else [])
                if isinstance(s, str) and s.strip()]
    if regel not in KI_REGELN or (regel == "arbeitsschritte" and not schritte):
        regel = "nicht"
    if regel != "arbeitsschritte":
        schritte = []
    doku = "" if regel == "nicht" else KI_DOKUMENTIEREN
    return regel, KI_TEXT[regel], schritte, doku


# What the class reads: the same rule in one short sentence, addressed to the pupils.
KI_TEXT_SCHUELER = {
    "nicht": "Arbeite hier ohne KI.",
    "unterstuetzend": ("Du darfst KI für Fragen, Hinweise und zum Überprüfen verwenden. "
                       "Die Lösung findest du selbst."),
    "arbeitsschritte": "Du darfst KI nur dafür verwenden:",
}
KI_DOKUMENTIEREN_SCHUELER = ("Schreib dazu, wofür du KI verwendet hast und was du selbst "
                             "gemacht hast.")


def ki_anzeige(blk: dict, student: bool) -> dict:
    """Everything a renderer prints for a `ki_einsatz` block. On a worksheet "ohne KI" is one
    line: its `hinweis` is the reason for the rule and belongs to the teacher. Wherever some
    AI use is allowed the `hinweis` may restrict it, so there it always prints."""
    regel, text, schritte, doku = resolve_ki_einsatz(blk)
    hinweis = str(blk.get("hinweis") or "")
    if not student:
        return {"regel": regel, "icon": KI_ICON, "label": KI_LABEL, "text": text,
                "schritte": schritte, "hinweis": hinweis, "doku": doku}
    return {"regel": regel, "icon": "", "label": "KI", "text": KI_TEXT_SCHUELER[regel],
            "schritte": schritte, "hinweis": "" if regel == "nicht" else hinweis,
            "doku": KI_DOKUMENTIEREN_SCHUELER if doku else ""}


# ============================================================================
# Reading text (lesetext) — a text pupils work with: large type, open line spacing for
# underlining, numbered paragraphs to refer to, optional margin for notes.
# ============================================================================

LESETEXT_MARKER = "[Lesetext fehlt: „absaetze“ ist leer]"
LESETEXT_RAND = 125.0  # pt, note column
LESETEXT_NUMMER = 22.0  # pt, number column


def lesetext_absaetze(blk: dict) -> list[str]:
    raw = blk.get("absaetze") or blk.get("text") or []
    if isinstance(raw, str):
        raw = re.split(r"\n\s*\n", raw)
    return [str(a).strip() for a in (raw if isinstance(raw, list) else [])
            if a is not None and str(a).strip()]


def lesetext_nummeriert(blk: dict) -> bool:
    """Numbered unless switched off; a single paragraph needs no number."""
    return blk.get("nummerieren") is not False and len(lesetext_absaetze(blk)) > 1


def resolve_lesetext(blk: dict, theme: Theme) -> dict:
    """Format-neutral layout of a reading text. Teacher documents show it compactly, with
    its length and a reminder to check facts when no source is given."""
    absaetze = lesetext_absaetze(blk)
    year = theme.school_year
    quelle = str(blk.get("quelle") or "").strip()
    fuss = f"Quelle: {quelle}" if quelle else ""
    if theme.student_doc:
        size = 13.0 if year is None else 16.0 if year <= 2 else 14.0 if year <= 4 \
            else 13.0 if year <= 6 else 12.0
        size = max(size, float(theme.raw.get("body_size", 10.5)))
    else:
        size = float(theme.raw.get("body_size", 10.5))
        woerter = len(re.findall(r"\w+(?:[-’'.,]\w+)*", " ".join(absaetze).replace("*", "")))
        fuss = (f"{woerter} Wörter · "
                + (fuss or "Für diese Stunde verfasst: Sachangaben vor dem Einsatz prüfen."))
        if blk.get("zaehlen") is False:  # a solved gap text, not a text to work with
            fuss = f"Quelle: {quelle}" if quelle else ""
    return {"titel": str(blk.get("titel") or blk.get("title") or ""), "absaetze": absaetze,
            "nummern": lesetext_nummeriert(blk),
            "rand": blk.get("rand") is True and theme.student_doc,
            "size": size, "leading": 1.8 if theme.student_doc else 1.4, "fuss": fuss}


def resolve_foto(blk: dict, avail: float) -> dict:
    """A picture file supplied by the teacher. `quelle` is mandatory ("eigenes Foto" is fine):
    a picture without a source must not reach a class."""
    path = Path(str(blk.get("pfad") or "")).expanduser()
    out = {"path": path, "quelle": str(blk.get("quelle") or "").strip(),
           "alt": str(blk.get("beschreibung") or "").strip(), "error": None, "mime": ""}
    width = blk.get("breite_mm", 90)
    if isinstance(width, bool) or not isinstance(width, (int, float)) or not 10 <= width <= 180:
        out["error"] = "„breite_mm“ muss zwischen 10 und 180 liegen"
        return out
    out["width"] = min(width * MM, avail)
    try:
        with path.open("rb") as f:
            head = f.read(8)
    except OSError:
        out["error"] = f"Bilddatei „{path.name}“ nicht gefunden"
        return out
    out["mime"] = ("image/png" if head == b"\x89PNG\r\n\x1a\n"
                   else "image/jpeg" if head[:3] == b"\xff\xd8\xff" else "")
    if not out["mime"]:
        out["error"] = f"„{path.name}“ ist keine PNG- oder JPEG-Datei"
    elif not out["quelle"]:
        out["error"] = "„quelle“ fehlt (z. B. „eigenes Foto“ oder Urheber und Lizenz)"
    elif not out["alt"]:
        out["error"] = "„beschreibung“ fehlt (ein Satz: was ist zu sehen?)"
    return out


def resolve_aufgabengitter(blk: dict, theme: Theme) -> tuple[list[str], int, float, float]:
    """(items, columns, type size, row height) of a grid of short exercises. Type is a little
    larger than running text and rows leave room for handwriting."""
    raw = blk.get("items")
    items = [str(i) for i in raw if i not in (None, "")] if isinstance(raw, list) else []
    cols = blk.get("spalten", 3)
    cols = cols if type(cols) is int and 1 <= cols <= 6 else 3
    if blk.get("nummeriert"):
        items = [f"{chr(97 + n) if len(items) <= 26 else n + 1}) {i}" for n, i in enumerate(items)]
    size = float(theme.raw.get("body_size", 10.5)) + (1 if theme.student_doc else 0)
    return items, cols, size, size * (2.1 if theme.student_doc else 1.4)


# ============================================================================
# Inline formula images — ⟦ABB:datei⟧ tokens in verbatim-quoted competence text.
#
# The kompetenzbezug block quotes Austrian curriculum competences verbatim, as law.
# Some competences ship their formula portions as small inline PNGs in the source
# regulation rather than as text (see FINDINGS.md V-53); a `text` field marks each
# image's position with a ⟦ABB:datei⟧ token, and the carrying block's `abbildungen`
# list gives that token's file metadata. split_abbildungen() is the single place both
# renderers turn a token stream into ordered runs, so they can never disagree about
# where an image sits relative to the surrounding quoted text.
# ============================================================================

_ABB_TOKEN = re.compile(r"⟦ABB:[^⟧]*⟧")

ABB_SRC_PX, ABB_SRC_DPI = 17, 96
# Both renderers size the inline glyph off body_size using this ratio (source images
# are 17px @ 96dpi = 12.75pt at the default 10.5pt body size, ≈1.214x) rather than a
# fixed point size, so a theme's body_size override keeps the glyph proportionate to
# surrounding text instead of drifting fixed-size against a resized body font.
ABB_HEIGHT_RATIO = (ABB_SRC_PX / ABB_SRC_DPI * 72) / DEFAULT_THEME["body_size"]


def split_abbildungen(text, abbildungen) -> list[tuple[str, object]]:
    """Split `text` into an ordered sequence of ("text", str) / ("image", meta) parts
    around ⟦ABB:datei⟧ tokens, matching each token to its metadata dict in
    `abbildungen` (a block's `abbildungen` list, matched by the `token` field).

    A token with no matching metadata entry is kept as literal text rather than
    silently dropped — the caller renders it through whichever verbatim path is
    already in use, which is the safe failure mode for quoted legal text: a stray
    token character is visible and obviously wrong, a vanished one is not."""
    text = str(text or "")
    by_token = {a.get("token"): a for a in (abbildungen or []) if isinstance(a, dict)}
    parts: list[tuple[str, object]] = []
    pos = 0
    for m in _ABB_TOKEN.finditer(text):
        if m.start() > pos:
            parts.append(("text", text[pos:m.start()]))
        meta = by_token.get(m.group(0))
        parts.append(("image", meta) if meta is not None else ("text", m.group(0)))
        pos = m.end()
    if pos < len(text) or not parts:
        parts.append(("text", text[pos:]))
    return parts


def render_with_abbildungen(text, abbildungen, text_fn, image_fn) -> None:
    """Drive split_abbildungen() and dispatch each part to `text_fn` (a non-empty text
    segment) or `image_fn` (an image metadata dict), in order.

    This is the second half of the "one call site per renderer" fix (FINDINGS.md V-87):
    split_abbildungen() decides where the image sits, this decides how each renderer's
    markdown pass and image embedder compose around it, so add_md_abb()/md_abb() in the
    docx and html renderers can both stay one-line wrappers that never disagree with
    each other about run order. An empty text segment (e.g. two adjacent tokens, or a
    token at the very start/end of `text`) is never passed to `text_fn` — callers can
    assume every text segment they see is non-empty."""
    for kind, part in split_abbildungen(text, abbildungen):
        if kind == "text":
            if part:
                text_fn(part)
        else:
            image_fn(part)


def _plugin_root() -> Path:
    """Walk up from this script's location to find the plugin root, marked by a
    `.claude-plugin/` directory or, inside a self-contained skill (scripts/build_app.py),
    by the dataset itself. Falls back to this file's fixed
    `<plugin>/skills/<skill>/scripts/lesson_common.py` depth if no marker is found."""
    cur = Path(__file__).resolve().parent
    for _ in range(8):
        if (cur / ".claude-plugin").is_dir() or (cur / "data" / "kompetenzen").is_dir():
            return cur
        if cur.parent == cur:
            break
        cur = cur.parent
    return Path(__file__).resolve().parents[3]


def resolve_abbildung_path(pfad: str) -> Path:
    """Resolve an `abbildungen[].pfad` (relative to the plugin root) to an absolute
    path. Uses $CLAUDE_PLUGIN_ROOT when the runtime has set it (an installed plugin);
    otherwise walks up from this script's location to the plugin root, so the renderer
    behaves the same run from an installed plugin or straight out of a checkout."""
    root = os.environ.get("CLAUDE_PLUGIN_ROOT")
    if root and (Path(root) / str(pfad)).is_file():
        return (Path(root) / str(pfad)).resolve()
    return (_plugin_root() / str(pfad)).resolve()


def abbildung_missing_marker(meta: dict) -> str:
    """Visible fallback text for a referenced image file that isn't on disk (data
    pipeline not finished, or a partial install). This is legal text — a silently
    missing formula is worse than an obviously missing one."""
    name = (meta or {}).get("datei") or (meta or {}).get("pfad") or "?"
    return f"[Abbildung fehlt: {name}]"


def abbildung_alt(meta: dict) -> str:
    """Meaningful alt text for an inline formula image."""
    name = (meta or {}).get("datei") or (meta or {}).get("pfad") or "Abbildung"
    return f"Formel-Abbildung aus dem Lehrplantext ({name})"
