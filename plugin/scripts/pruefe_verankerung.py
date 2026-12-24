#!/usr/bin/env python3
"""Verankerungs-Checker for a generated ``lesson.json`` (E6-04).

E6-03 already *specifies* the anchoring flow in
``plugin/skills/at-unterrichtsplanung/SKILL.md`` (Schritt 2/4) and
*demonstrates* it once in the shipped fixture. Nothing, however, mechanically
checks that any given emitted ``lesson.json`` actually honours that flow --
a plan with a paraphrased quote, a missing/altered provenance, an invented
"binding" item, or a merged binding/optional section would render
perfectly. This module is that check.

**Ground truth is exclusively :mod:`kompetenz` (this package's sibling
access layer).** Nothing here re-implements a lookup, reads
``plugin/data/`` directly, or hardcodes competence text -- every judgement
is "does this claim match what ``kompetenz.py`` actually returns for the
cited ID", never a self-referential shape check.

Violation classes, none of which requires anything to be non-empty:

- ``kein-kompetenzbezug`` -- no ``kompetenzbezug`` block anywhere in the
  document at all.
- ``id-unaufloesbar`` -- a ``kompetenzbezug`` block's ``kompetenz_id`` does
  not resolve via :func:`kompetenz.kompetenz_nach_id` (missing, malformed,
  or an Anwendungsitem ID mistaken for a competence ID).
- ``zitat-nicht-wortgetreu`` -- the block's ``text`` is not exactly
  :func:`kompetenz.voller_wortlaut` of the cited record (a paraphrase, a
  truncation, a dropped clause).
- ``provenienz-veraendert`` -- the block's ``quelle`` dict is not exactly
  the cited record's ``provenienz`` (a dropped/added/altered field, e.g. an
  edited ``stand``).
- ``verbindlich-optional-vermischt`` / ``erfundenes-verbindliches-item`` /
  ``erfundenes-optionales-item`` / ``optionales-item-als-verbindlich...`` /
  ``verbindliches-item-als-optional...`` -- see :func:`_pruefe_anwendungsblock`.
- ``lehrplaene-vermischt`` -- the document names IDs or the source of the Mittelschule
  (``AT.LP23.SEK1.``) and those of the AHS curriculum from 2027 (``AT.AHS27.``). A
  class has one curriculum; the two word the same competences differently.
- ``ki-einsatz-ungueltig`` -- a ``ki_einsatz`` block (per-task AI-use rule,
  KI-Strategie Perspektive 6) whose ``regel`` is not one of ``nicht`` /
  ``unterstuetzend`` / ``arbeitsschritte``, or that says ``arbeitsschritte``
  without listing any. The renderers print such a block as the strictest rule
  ("ohne KI"); this check makes sure that fallback is never relied on silently.
  Like every other rule here it only validates blocks that are present -- a
  document without any ``ki_einsatz`` block is not a violation.

**Critical constraint this module must never violate:** ``keine`` and
``prosa`` shards (``PRIM.M``, ``SEK1.E``) legitimately have *zero*
binding/optional application items -- :func:`kompetenz.finde_anwendungsbereiche`
returns ``[]`` for both flags there by design (V-77/V-79), and
``PRIM.M``'s Lehrstoff is its own competence quotation (V-45). This checker
therefore never demands that a binding or optional block exist -- it only
ever validates blocks that are actually present in the document against the
access layer, so a legitimately-empty shard cannot be made to fail by
inventing content to fill a document section that has nothing to put there.

Blocks are found by a generic, renderer-independent walk over every dict in
the document that carries a string ``"type"`` key (mirrors
``tests/test_planning_flow.py``'s ``_blocks`` helper) -- this module does
not import anything under ``plugin/skills/*/scripts/`` and does not expand
``from_shared`` references; the one real ``kompetenzbezug`` block a
``lesson.json`` carries lives directly in the document tree (typically
under ``shared``, which ``json.loads`` always visits before ``documents``
in file order), so the walk still finds and anchors it.

**Partly optional items** (SEK1.M, "…; allenfalls …" in the middle of an item)
are core content with an optional part. They belong, whole and verbatim, under
a binding label. As enrichment they need a block of their own whose label says
"Teilweise optional"; under a plain "optional" label they are reported, because
binding content would then be presented as dispensable.

A ``list`` block is only ever treated as a binding/optional claim when it
carries a string ``label`` matching ``verbindlich`` or
``optional``/``allenfalls`` (case-insensitive) -- an unlabelled ``list``
(ordinary lesson activities) is never touched.

Pure stdlib. Offline. Deterministic (no network, no randomness).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import kompetenz as K  # noqa: E402  pylint: disable=wrong-import-position

# ---------------------------------------------------------------------------
# Rule identifiers -- stable strings, so callers/tests assert on them.
# ---------------------------------------------------------------------------

REGEL_KEIN_ANKER = "kein-kompetenzbezug"
REGEL_ID_UNAUFLOESBAR = "id-unaufloesbar"
REGEL_ZITAT_NICHT_WORTGETREU = "zitat-nicht-wortgetreu"
REGEL_PROVENIENZ_VERAENDERT = "provenienz-veraendert"
REGEL_BLOECKE_VERMISCHT = "verbindlich-optional-vermischt"
REGEL_ERFUNDENES_VERBINDLICHES_ITEM = "erfundenes-verbindliches-item"
REGEL_ERFUNDENES_OPTIONALES_ITEM = "erfundenes-optionales-item"
REGEL_OPTIONAL_ALS_VERBINDLICH = "optionales-item-als-verbindlich-ausgegeben"
REGEL_VERBINDLICH_ALS_OPTIONAL = "verbindliches-item-als-optional-ausgegeben"
REGEL_KERN_FEHLT = "verbindlicher-teil-fehlt"
REGEL_LEHRPLAENE_VERMISCHT = "lehrplaene-vermischt"
REGEL_KI_EINSATZ_UNGUELTIG = "ki-einsatz-ungueltig"

#: The three AI-use rules the KI-Strategie names ("nicht, unterstützend oder für
#: bestimmte Arbeitsschritte"). Kept here rather than imported from the renderer's
#: lesson_common.py, because this module never imports skill scripts (see above).
KI_REGELN = ("nicht", "unterstuetzend", "arbeitsschritte")

#: A list block is a binding/optional claim only when its label matches one
#: of these -- an unlabelled list (ordinary lesson activities) never is.
_VERBINDLICH_LABEL = re.compile(r"verbindlich", re.IGNORECASE)
_OPTIONAL_LABEL = re.compile(r"optional|allenfalls|fakultativ", re.IGNORECASE)
#: A negated "verbindlich" is an optional label; it must never count as binding.
_NICHT_VERBINDLICH = re.compile(r"unverbindlich|nicht\s+(?:verbindlich|verpflichtend)", re.IGNORECASE)
#: Marks a block of items of which only the "allenfalls" part is optional.
_TEILWEISE_LABEL = re.compile(
    r"(?:teilweise|teils|zum teil)\s+(?:optional|fakultativ|unverbindlich|(?:nicht\s+)?verbindlich)", re.IGNORECASE)
LABEL_TEILWEISE = "Teilweise optional (nur der Teil mit „allenfalls“)"
#: Tells the reader of a binding list why some of its items contain "allenfalls".
ZUSATZ_VERBINDLICH = "(der Teil mit „allenfalls“ ist nicht verbindlich)"
_ZUSATZ = re.compile(r"\(der Teil mit [„“”\"»«]?allenfalls[„“”\"»«]? ist nicht verbindlich\)", re.IGNORECASE)


def _labelart(label: str) -> str | None:
    """``verbindlich``, ``optional``, ``teilweise``, ``vermischt`` or ``None`` (no claim)."""
    label = _ZUSATZ.sub("", label)
    if _TEILWEISE_LABEL.search(label):
        return "teilweise"
    rest = _NICHT_VERBINDLICH.sub("", label)
    verbindlich = bool(_VERBINDLICH_LABEL.search(rest))
    optional = rest != label or bool(_OPTIONAL_LABEL.search(rest))
    if verbindlich and optional:
        return "vermischt"
    return "verbindlich" if verbindlich else "optional" if optional else None


@dataclass(frozen=True)
class Verletzung:
    """One anchoring violation."""

    regel: str
    meldung: str
    pfad: str | None = None
    """In-document JSON-path locator, e.g. ``$.shared.kompetenz``."""

    def to_dict(self) -> dict[str, Any]:
        return {"regel": self.regel, "meldung": self.meldung, "pfad": self.pfad}


# ---------------------------------------------------------------------------
# Generic, renderer-independent block walk
# ---------------------------------------------------------------------------


def _iter_bloecke(wert: Any, pfad: str = "$") -> Iterator[tuple[str, dict[str, Any]]]:
    """Pre-order walk yielding ``(pfad, block)`` for every dict anywhere in
    *wert* that carries a string ``"type"`` key -- shared content and every
    document's own sections alike, in file order (``dict`` preserves
    ``json.loads`` insertion order, so ``shared`` is always visited before
    ``documents`` for a document shaped like the shipped fixtures)."""
    if isinstance(wert, dict):
        if isinstance(wert.get("type"), str):
            yield pfad, wert
        for schluessel, kind in wert.items():
            yield from _iter_bloecke(kind, f"{pfad}.{schluessel}")
    elif isinstance(wert, list):
        for i, kind in enumerate(wert):
            yield from _iter_bloecke(kind, f"{pfad}[{i}]")


# ---------------------------------------------------------------------------
# Per-block checks
# ---------------------------------------------------------------------------


def _pruefe_kompetenzbezug(
    pfad: str, block: dict[str, Any]
) -> tuple[list[Verletzung], str | None, dict[str, Any] | None]:
    """Validate one ``kompetenzbezug`` block against the access layer.

    Returns ``(verletzungen, kompetenz_id, datensatz)`` -- ``kompetenz_id``
    and ``datensatz`` are ``None`` whenever the ID itself does not resolve,
    since there is then nothing to check application items against.
    """
    verletzungen: list[Verletzung] = []
    kid = block.get("kompetenz_id")
    if not isinstance(kid, str) or not kid.strip():
        return (
            [Verletzung(REGEL_ID_UNAUFLOESBAR, "kompetenzbezug-Block ohne kompetenz_id", pfad)],
            None,
            None,
        )
    try:
        datensatz = K.kompetenz_nach_id(kid)
    except K.KompetenzFehler as exc:
        return (
            [Verletzung(
                REGEL_ID_UNAUFLOESBAR,
                f"kompetenz_id {kid!r} loest ueber kompetenz_nach_id nicht auf: {exc}",
                pfad,
            )],
            None,
            None,
        )

    erwarteter_wortlaut = K.voller_wortlaut(datensatz)
    if block.get("text") != erwarteter_wortlaut:
        verletzungen.append(
            Verletzung(
                REGEL_ZITAT_NICHT_WORTGETREU,
                f"Zitat fuer {kid} ist nicht wortgetreu -- erwartet {erwarteter_wortlaut!r}, "
                f"erhalten {block.get('text')!r}",
                pfad,
            )
        )
    if block.get("quelle") != datensatz["provenienz"]:
        verletzungen.append(
            Verletzung(
                REGEL_PROVENIENZ_VERAENDERT,
                f"quelle fuer {kid} entspricht nicht der von kompetenz_nach_id gelieferten "
                f"provenienz -- erwartet {datensatz['provenienz']!r}, erhalten {block.get('quelle')!r}",
                pfad,
            )
        )
    return verletzungen, kid, datensatz


def _ist_anwendungsblock(block: dict[str, Any]) -> bool:
    """A block is an application-area claim when it carries a string ``label``
    matching ``verbindlich``/``optional``/``allenfalls`` **and** an ``items``
    list -- regardless of its ``type``.

    Deliberately *not* keyed on ``type == "list"``: keying on the block type
    would let a plan evade the whole check by carrying the same labelled
    items in any other block shape, and an enforcement mechanism that a
    different block type walks straight through is not enforcement. An
    unlabelled list (ordinary lesson activities) is still never touched.
    """
    label = block.get("label")
    if not isinstance(label, str) or not isinstance(block.get("items"), list):
        return False
    return _labelart(label) is not None


def _pruefe_anwendungsblock(
    pfad: str,
    block: dict[str, Any],
    kandidaten: list[str],
    echte_items: dict[str, dict[str, str]],
) -> list[Verletzung]:
    """Validate one labelled block's items against the ``verbindlichkeit`` that
    ``finde_anwendungsbereiche(id)`` returns for them: a binding label allows
    ``ja`` and ``teilweise``, an optional one only ``nein``, and a "Teilweise
    optional" one only ``teilweise``.

    A block whose label matches *both* patterns is flagged immediately --
    binding and optional content must live in separate blocks, never one.
    Otherwise, an item of the wrong kind is reported as misclassified (smuggled
    across the binding/optional line), and an item that is not in the data at
    all as fabricated/paraphrased.

    *kandidaten* are the competence IDs this block may legitimately draw
    from -- the nearest preceding anchor when there is one, otherwise every
    resolved anchor in the document (see :func:`pruefe_daten`). An item
    counts as genuine when it belongs to *any* candidate, so
    the check never invents a violation merely because of block ordering.
    """
    label = block.get("label")
    if not isinstance(label, str):
        return []
    kennzeichnung = _labelart(label)
    if kennzeichnung is None:
        return []

    if kennzeichnung == "vermischt":
        return [
            Verletzung(
                REGEL_BLOECKE_VERMISCHT,
                f"Block mit Label {label!r} kennzeichnet verbindliche und optionale "
                "Anwendungsbereiche gleichzeitig -- diese muessen in getrennten Bloecken stehen",
                pfad,
            )
        ]

    if not kandidaten:
        # No resolved anchor anywhere in the document -- already reported as
        # REGEL_KEIN_ANKER / REGEL_ID_UNAUFLOESBAR, nothing to compare against.
        return []

    items = [i for i in block.get("items", []) if isinstance(i, str)]

    # text -> {"ja", "teilweise", "nein"}: a repeated text could differ between candidates
    echt: dict[str, set[str]] = {}
    for kid in kandidaten:
        if kid not in echte_items:
            echte_items[kid] = {i["text"]: i["verbindlichkeit"] for i in K.finde_anwendungsbereiche(kid)}
        for text, wert in echte_items[kid].items():
            echt.setdefault(text, set()).add(wert)

    if kennzeichnung == "verbindlich":
        art, erlaubt = "verbindlich", {"ja", "teilweise"}
        regel_erfunden = REGEL_ERFUNDENES_VERBINDLICHES_ITEM
    else:
        art, erlaubt = ("teilweise optional", {"teilweise"}) if kennzeichnung == "teilweise" else ("optional", {"nein"})
        regel_erfunden = REGEL_ERFUNDENES_OPTIONALES_ITEM

    bezug = ", ".join(repr(k) for k in kandidaten)
    verletzungen: list[Verletzung] = []
    for item in items:
        werte = echt.get(item)
        if werte is None:
            verletzungen.append(
                Verletzung(
                    regel_erfunden,
                    f"Item {item!r} ist als {art} ausgegeben, ist aber fuer {bezug} nicht in "
                    "finde_anwendungsbereiche(...) enthalten -- erfunden oder paraphrasiert",
                    pfad,
                )
            )
        elif not werte & erlaubt:
            if "teilweise" in werte:
                grund = (
                    "optional ist aber nur der Teil mit „allenfalls“. Unter die verbindlichen Items "
                    f"stellen oder in einen eigenen Block mit dem Label {LABEL_TEILWEISE!r}"
                )
            elif "nein" in werte:
                grund = "ist laut Lehrplan aber als Ganzes nicht verbindlich („allenfalls“)"
            else:
                grund = "ist laut Lehrplan aber als Ganzes verbindlich"
            verletzungen.append(
                Verletzung(
                    REGEL_OPTIONAL_ALS_VERBINDLICH if "nein" in werte else REGEL_VERBINDLICH_ALS_OPTIONAL,
                    f"Item {item!r} ist als {art} ausgegeben, {grund}",
                    pfad,
                )
            )
    return verletzungen


def _pruefe_ki_einsatz(block_pfad: str, block: dict[str, Any]) -> list[Verletzung]:
    """Validate one per-task AI-use rule block (see the module docstring)."""
    regel = block.get("regel")
    if not isinstance(regel, str) or regel.strip().lower() not in KI_REGELN:
        return [Verletzung(
            REGEL_KI_EINSATZ_UNGUELTIG,
            f"ki_einsatz.regel ist {regel!r}; erlaubt sind nur {', '.join(KI_REGELN)}",
            block_pfad,
        )]
    if regel.strip().lower() == "arbeitsschritte":
        schritte = block.get("arbeitsschritte")
        if not isinstance(schritte, list) or not any(
            isinstance(x, str) and x.strip() for x in schritte
        ):
            return [Verletzung(
                REGEL_KI_EINSATZ_UNGUELTIG,
                "ki_einsatz.regel ist 'arbeitsschritte', nennt aber keine Arbeitsschritte",
                block_pfad,
            )]
    return []


# ---------------------------------------------------------------------------
# Whole-document check
# ---------------------------------------------------------------------------


def pruefe_lesson(pfad: Path) -> list[Verletzung]:
    """Validate one ``lesson.json`` file. Returns every violation found (an
    empty list means the anchoring is enforced end to end)."""
    daten = json.loads(pfad.read_text(encoding="utf-8"))
    return pruefe_daten(daten)


def pruefe_daten(daten: Any) -> list[Verletzung]:
    """Same as :func:`pruefe_lesson`, over an already-parsed document -- the
    entry point ``at-differenzierung`` (E7) can reuse directly without a
    round trip through disk."""
    verletzungen: list[Verletzung] = []
    echte_items: dict[str, dict[str, str]] = {}
    bloecke = list(_iter_bloecke(daten))

    # Pass 1 -- validate every anchor and collect the resolved IDs with their
    # position. Two passes rather than one running "current anchor": a single
    # forward pass silently skips validation for any application block that
    # happens to precede the anchor in document order, so the *same* fabricated
    # item would pass or fail purely on block ordering. An enforcement check
    # must not depend on where in the file the author put the anchor.
    anker_gefunden = False
    aufgeloest: list[tuple[int, str]] = []
    for i, (block_pfad, block) in enumerate(bloecke):
        if block.get("type") != "kompetenzbezug":
            continue
        anker_gefunden = True
        neue, kid, _datensatz = _pruefe_kompetenzbezug(block_pfad, block)
        verletzungen.extend(neue)
        if kid is not None:
            aufgeloest.append((i, kid))

    alle_ids = [kid for _, kid in aufgeloest]

    # Pass 2 -- application blocks. The nearest *preceding* anchor governs when
    # there is one (the normal, unambiguous case); with none preceding, every
    # resolved anchor in the document is a candidate, so ordering can neither
    # hide a fabricated item nor invent a false positive.
    for i, (block_pfad, block) in enumerate(bloecke):
        if block.get("type") == "kompetenzbezug" or not _ist_anwendungsblock(block):
            continue
        vorher = [kid for j, kid in aufgeloest if j < i]
        kandidaten = [vorher[-1]] if vorher else alle_ids
        verletzungen.extend(
            _pruefe_anwendungsblock(block_pfad, block, kandidaten, echte_items)
        )

    # A partly optional item used as enrichment is core content as well, so it must
    # also stand in a binding block somewhere in the document.
    gelistet: dict[str, dict[str, str]] = {"verbindlich": {}, "teilweise": {}}
    for block_pfad, block in bloecke:
        if block.get("type") != "kompetenzbezug" and _ist_anwendungsblock(block):
            ziel = gelistet.get(_labelart(block["label"]) or "")
            if ziel is not None:
                for item in block["items"]:
                    if isinstance(item, str):
                        ziel.setdefault(item, block_pfad)
    bekannt = {text for werte in echte_items.values() for text, wert in werte.items() if wert == "teilweise"}
    for item, block_pfad in gelistet["teilweise"].items():
        if item in bekannt and item not in gelistet["verbindlich"]:
            verletzungen.append(
                Verletzung(
                    REGEL_KERN_FEHLT,
                    f"Item {item!r} steht nur als teilweise optional da. Der übrige Teil ist verbindlich: "
                    "das Item auch unter die verbindlichen Items stellen",
                    block_pfad,
                )
            )

    for block_pfad, block in bloecke:
        if block.get("type") == "ki_einsatz":
            verletzungen.extend(_pruefe_ki_einsatz(block_pfad, block))

    # by the IDs and, for blocks that carry only a source, by its document number
    text = json.dumps(daten, ensure_ascii=False)
    lehrplaene = {band for band, praefix in (("SEK1", "AT.LP23.SEK1."), ("AHS27", "AT.AHS27."))
                  if praefix in text or K.finde_kompetenz(f"{band}.M", stufe="K1")[0]["provenienz"]["nor"] in text}
    if len(lehrplaene) > 1:
        verletzungen.append(
            Verletzung(
                REGEL_LEHRPLAENE_VERMISCHT,
                "Das Dokument verwendet Kennungen oder Quellen der Mittelschule (AT.LP23.SEK1) und der AHS ab 2027 "
                "(AT.AHS27). Ein Dokument zitiert nur einen Lehrplan",
            )
        )

    if not anker_gefunden:
        verletzungen.insert(
            0, Verletzung(REGEL_KEIN_ANKER, "Kein kompetenzbezug-Block im Dokument gefunden")
        )
    return verletzungen


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def format_text(verletzungen: list[Verletzung], quelle: str) -> str:
    zeilen = [f"pruefe_verankerung: {quelle}"]
    if not verletzungen:
        zeilen.append("Keine Verletzungen -- Verankerung ist vollstaendig und quellengetreu.")
        return "\n".join(zeilen)
    zeilen.append(f"{len(verletzungen)} Verletzung(en):")
    for v in verletzungen:
        ort = f" ({v.pfad})" if v.pfad else ""
        zeilen.append(f"  - [{v.regel}]{ort}: {v.meldung}")
    return "\n".join(zeilen)


def _cli(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("lesson_json", help="Pfad zu einer lesson.json-Datei")
    ap.add_argument("--json", action="store_true", help="maschinenlesbarer JSON-Bericht")
    args = ap.parse_args(argv)

    pfad = Path(args.lesson_json)
    if not pfad.is_file():
        print(f"Fehler: Datei nicht gefunden: {pfad}", file=sys.stderr)
        return 2

    try:
        verletzungen = pruefe_lesson(pfad)
    except (json.JSONDecodeError, OSError, UnicodeDecodeError) as exc:
        print(f"Fehler: {pfad} konnte nicht gelesen/geparst werden: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps([v.to_dict() for v in verletzungen], ensure_ascii=False, indent=2))
    else:
        print(format_text(verletzungen, str(pfad)))

    return 1 if verletzungen else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(_cli())
