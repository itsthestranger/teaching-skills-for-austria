#!/usr/bin/env python3
"""Read, change and compare a teacher's own worksheet (Word).

    python3 plugin/scripts/arbeitsblatt.py lesen blatt.docx [--json original.json] [--bilder ordner]
    python3 plugin/scripts/arbeitsblatt.py aendern blatt.docx aenderungen.json -o neu.docx
    python3 plugin/scripts/arbeitsblatt.py geruest neu.docx -o anpassung.json
    python3 plugin/scripts/arbeitsblatt.py vergleichen original.json anpassung.json [--wortgleich]

`lesen` numbers every paragraph (a1, a2, ...), also in tables, text boxes, header and footer.
`aendern` replaces, removes and inserts text and pictures by these numbers and leaves everything else in the
file alone: layout, fonts, pictures, tables. The original file is never written.
`geruest` turns a sheet into a material file whose solutions only need to be filled in.
`vergleichen` shows whether each part of the original is accounted for in the adapted material
file and which numbers differ, so that nothing disappears unnoticed.

Text notation: ⇥ is a tab, ⏎ a line break, ⟨Bild 1⟩ a picture or drawing, ⟦3/4⟧ or
⟨Formel 1⟩ an equation, ⟨Kästchen 1⟩ a form checkbox, ⟨Fußnote 1⟩ a note reference, ⟨Feld 1⟩ a
computed value such as the page number, ⟨Umbruch 1⟩ a page or column break. These markers must stay in a changed text, in the same order.
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
V = "{urn:schemas-microsoft-com:vml}"
WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"

SKRIPTE = Path(__file__).resolve().parents[1] / "skills/at-unterrichtsplanung/scripts"
OBJEKT = 0xF0000  # characters no font uses stand for pictures and equations inside a text
ARTEN = "Bild|Zeichnung|Formel|Objekt|Kästchen|Fußnote|Feld|Umbruch|Ausrichtung"
MARKE = re.compile(rf"⟨(?:{ARTEN}) \d+⟩|⟦[^⟧]*⟧")
BILDTAGS = (W + "drawing", W + "pict", W + "object", MC + "AlternateContent")
FEST = {W + "footnoteReference": "Fußnote", W + "endnoteReference": "Fußnote",
        W + "ptab": "Ausrichtung", W + "br": "Umbruch", W + "fldSimple": "Feld"}
UNGUELTIG = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\U000f0000-\U000f07ff]")
# Wingdings characters as old sheets store them; other fonts show nothing there.
SYMBOLE = str.maketrans(dict.fromkeys("\uf06f\uf071\uf072\uf0a8", "☐") | {"\uf0fc": "✓", "\uf04a": "☺"})


KI_HINWEIS = "Mit KI angepasst."


class Fehler(ValueError):
    """A problem the caller can fix; the message is shown as it is."""


# ---------------------------------------------------------------------------
# One paragraph as text
# ---------------------------------------------------------------------------


def _bruch(el: Any) -> str | None:
    """'3/4' when the equation is exactly one fraction of plain text, else None."""
    kinder = [k for k in el if k.tag != M + "oMathParaPr"]
    if el.tag == M + "oMathPara":
        return _bruch(kinder[0]) if len(kinder) == 1 else None
    if len(kinder) != 1 or kinder[0].tag != M + "f":
        return None
    teile = []
    for name in ("num", "den"):
        teil = kinder[0].find(M + name)
        if teil is None or any(k.tag not in (M + "r", M + "ctrlPr") for k in teil):
            return None
        teile.append("".join(t.text or "" for t in teil.iter(M + "t")))
    return "/".join(teile)


def _eigene_zeichnung(o: Any) -> bool:
    """A drawing made by this plugin's renderer (or inserted by `aendern`)."""
    doc_pr = next(o.iter(WP + "docPr"), None)
    return (o.tag == MC + "AlternateContent" and doc_pr is not None
            and re.fullmatch(r"Abbildung \d+", doc_pr.get("name", "")) is not None
            and bool(doc_pr.get("descr")))


def _link(instr: str | None) -> bool:
    return str(instr or "").strip().upper().startswith("HYPERLINK")


class Absatz:
    """A w:p split into slots (consecutive text of one run) and fixed objects."""

    def __init__(self, p: Any):
        self.p = p
        self._neu_lesen()

    def _neu_lesen(self) -> None:
        self.folge: list[tuple[str, Any]] = []  # ("slot", (run, elements)) or ("objekt", element)
        self.art: dict[int, str] = {}  # position in folge -> kind of a fixed object
        self._felder: list[dict] = []  # open complex fields
        self._lies(self.p)

    def _objekt(self, el: Any, art: str = "") -> None:
        self.art[len(self.folge)] = art or FEST.get(el.tag, "")
        self.folge.append(("objekt", el))

    def _lies(self, el: Any) -> None:
        for kind in el:
            tag = kind.tag
            if not isinstance(tag, str) or tag in (W + "pPr", W + "del", W + "moveFrom"):
                continue
            if tag == W + "r":
                self._lies_run(kind)
            elif tag in (M + "oMath", M + "oMathPara"):
                self._objekt(kind)
            elif tag == W + "sdtPr":
                continue
            elif tag == W + "fldSimple" and not _link(kind.get(W + "instr")):
                self._objekt(kind)  # the shown value is computed again by Word
            else:  # w:hyperlink, w:ins, w:sdt, w:smartTag, w:fldSimple ...
                self._lies(kind)

    def _lies_run(self, run: Any) -> None:
        offen: list | None = None
        for kind in run:
            tag = kind.tag
            if tag == W + "fldChar":
                self._feld(kind)
                offen = None
                continue
            if tag == W + "instrText" and self._felder:
                self._felder[-1]["instr"] += kind.text or ""
            if any(f["verdeckt"] for f in self._felder):
                continue
            ist_text = tag in (W + "t", W + "tab", W + "cr", W + "noBreakHyphen") or (
                tag == W + "br" and kind.get(W + "type", "textWrapping") == "textWrapping")
            if ist_text:
                if offen is None:
                    offen = []
                    self.folge.append(("slot", (run, offen)))
                offen.append(kind)
                continue
            if tag in BILDTAGS or tag == W + "sym" or tag in FEST:
                self._objekt(kind)
            if tag not in (W + "rPr", W + "lastRenderedPageBreak"):
                offen = None

    def _feld(self, el: Any) -> None:
        """Complex field: a checkbox or a computed value is one fixed object, a link is text."""
        art = el.get(W + "fldCharType")
        if art == "begin":
            self._felder.append({"el": el, "instr": "", "verdeckt": False, "fertig": False})
            return
        if not self._felder:
            return  # belongs to a field that began in an earlier paragraph
        feld = self._felder[-1]
        if not feld["fertig"]:
            feld["fertig"] = True
            kasten = "CHECKBOX" in feld["instr"].upper() or next(
                feld["el"].iter(W + "checkBox"), None) is not None
            aussen = any(f["verdeckt"] for f in self._felder[:-1])
            if not aussen and (kasten or (feld["instr"].strip() and not _link(feld["instr"]))):
                self._objekt(feld["el"], "Kästchen" if kasten else "Feld")
                feld["verdeckt"] = True
        if art == "end":
            self._felder.pop()

    def verborgen(self) -> str:
        """Text with the format "hidden", which Word neither shows nor prints."""
        return "".join(self._slot_text(x[1]) for art, x in self.folge if art == "slot"
                       and x[0].find(f"{W}rPr/{W}vanish") is not None
                       and x[0].find(f"{W}rPr/{W}vanish").get(W + "val", "1") not in ("0", "false"))

    @property
    def objekte(self) -> list:
        return [x for art, x in self.folge if art == "objekt"]

    @staticmethod
    def _slot_text(elemente: list) -> str:
        zeichen = {W + "tab": "\t", W + "br": "\n", W + "cr": "\n", W + "noBreakHyphen": "‑"}
        return "".join(zeichen.get(e.tag, e.text or "") for e in elemente)

    def roh(self) -> str:
        """The text, with one private-use character for each object."""
        out, n = [], 0
        for art, x in self.folge:
            if art == "objekt":
                out.append(chr(OBJEKT + n))
                n += 1
            else:
                out.append(self._slot_text(x[1]))
        return "".join(out)

    def setze(self, neu: str) -> None:
        """Replace the text. Kept characters keep their format, new ones take their neighbour's."""
        slots = [x for art, x in self.folge if art == "slot"]
        if not slots:
            if self.objekte:
                raise Fehler("dieser Absatz enthält nur ein Bild oder eine Formel, keinen Text")
            raise Fehler("dieser Absatz enthält keinen Text")
        # owner[i]: index of the slot that owns character i, None for an object
        alt, besitzer, n, k = "", [], 0, 0
        for art, x in self.folge:
            if art == "objekt":
                alt += chr(OBJEKT + n)
                besitzer.append(None)
                n += 1
            else:
                text = self._slot_text(x[1])
                alt += text
                besitzer += [k] * len(text)
                k += 1
        teile: list[list[str]] = [[] for _ in slots]
        laenge = [besitzer.count(i) for i in range(len(slots))]
        in_link = [next((x for x in run.iterancestors(W + "hyperlink")), None) for run, _ in slots]
        nach_link: list[tuple[Any, str]] = []
        # Objects are fixed points: compare the stretches between them one by one.
        def stuecke(text: str) -> list[str]:
            return re.split(f"[{chr(OBJEKT)}-{chr(OBJEKT + 0x7FF)}]", text)

        pos = 0
        for a, b in zip(stuecke(alt), stuecke(neu)):
            eigen = besitzer[pos:pos + len(a)]
            pos += len(a) + 1
            if not a and b:
                # No text here before: continue the nearest slot, before or after the object.
                davor = [s for s in besitzer[:pos - 1] if s is not None]
                danach = [s for s in besitzer[pos - 1:] if s is not None]
                if len(stuecke(alt)) > 1:
                    raise Fehler("neben dem Bild oder der Formel stand bisher kein Text; dort lässt "
                                 "sich keiner ergänzen")
                teile[(davor or danach or [0])[0]].append(b)
                continue
            # Word by word, so that a replaced number is not mixed from two formats.
            wa, wb = re.findall(r"\w+|\W", a), re.findall(r"\w+|\W", b)
            start = [0]
            for w in wa:
                start.append(start[-1] + len(w))
            ops = [list(o) for o in SequenceMatcher(None, wa, wb, False).get_opcodes()]
            for o, folgt in zip(ops, ops[1:]):
                # "1) |Rechne": of equal places for a new word take the one where the format changes.
                if o[0] != "insert" or folgt[0] != "equal":
                    continue
                _, i1, _, j1, j2 = o
                for v in range(1, folgt[2] - i1):
                    if wb[j1 + v - 1] != wb[j2 + v - 1]:
                        break
                    if eigen[start[i1 + v] - 1] != eigen[start[i1 + v]]:
                        o[1:] = [i1 + v, i1 + v, j1 + v, j2 + v]
                        folgt[1], folgt[3] = i1 + v, j2 + v
                        o.append(range(start[i1], start[i1 + v]))
                        break
            for op, i1, i2, j1, j2, *mit in ops:
                for i in (mit[0] if mit else ()):  # kept characters the insertion has passed
                    teile[eigen[i]].append(a[i])
                if op == "equal":
                    for i in range(start[i1], start[i2]):
                        teile[eigen[i]].append(a[i])
                elif j2 > j1:
                    stueck, i = "".join(wb[j1:j2]), start[i1]
                    if op == "replace":
                        teile[eigen[i]].append(stueck)
                        continue
                    # Between two formats: the longer one is the text, the shorter a bold "1)".
                    links = eigen[i - 1] if i else None
                    rechts = eigen[i] if i < len(eigen) else None
                    wahl = [k for k in (links, rechts) if k is not None]
                    frei = [k for k in wahl if in_link[k] is None or links == rechts]
                    if frei:
                        teile[max(frei, key=lambda k: laenge[k])].append(stueck)
                    else:  # after a link at the end: ordinary text, not part of the link
                        nach_link.append((in_link[links if links is not None else rechts], stueck))
        for (run, elemente), stueck in zip(slots, teile):
            self._schreibe(run, elemente, "".join(stueck))
        for link, stueck in nach_link:
            run = link.makeelement(W + "r", {})
            muster = next((r for i, (r, _) in enumerate(slots) if in_link[i] is None), None)
            if muster is not None and muster.find(W + "rPr") is not None:
                run.append(copy.deepcopy(muster.find(W + "rPr")))
            t = run.makeelement(W + "t", {})
            run.append(t)
            link.addnext(run)
            self._schreibe(run, [t], stueck)
        self._neu_lesen()

    @staticmethod
    def _schreibe(run: Any, elemente: list, text: str) -> None:
        if Absatz._slot_text(elemente) == text:
            return
        ort = list(run).index(elemente[0])
        for e in elemente:
            run.remove(e)
        for stueck in re.findall(r"[^\t\n]+|\t|\n", text):
            if stueck in "\t\n":
                e = run.makeelement(W + ("tab" if stueck == "\t" else "br"), {})
            else:
                e = run.makeelement(W + "t", {})
                e.text = stueck
                e.set(XML_SPACE, "preserve")
            run.insert(ort, e)
            ort += 1


# ---------------------------------------------------------------------------
# The whole file
# ---------------------------------------------------------------------------


class Blatt:
    """An opened worksheet with numbered paragraphs."""

    def __init__(self, pfad: Path):
        try:
            import docx
        except ImportError as exc:
            raise Fehler("python-docx fehlt: python3 -m pip install python-docx") from exc
        if pfad.suffix.lower() != ".docx":
            raise Fehler(f"{pfad.name}: nur .docx. Andere Dateien (.doc, .docm, .odt) zuerst umwandeln: "
                         "soffice --headless --convert-to docx <datei>")
        try:
            self.dok = docx.Document(str(pfad))
        except Exception as exc:  # noqa: BLE001 -- damaged or foreign file
            raise Fehler(f"{pfad.name} lässt sich nicht als Word-Datei öffnen: {exc}") from exc
        self.teile: list[dict] = []
        self.absatz: dict[str, Absatz] = {}
        self.doppelt: dict[str, list] = {}
        self._part: dict[str, Any] = {}
        self.inhalt: dict[str, list[str]] = {}  # text box -> numbers of the paragraphs inside
        self._notizen: dict[str, dict[str, str]] = {}
        self.marken: dict[str, list[str]] = {}
        self._zaehler: Counter = Counter()
        self.bilder: list[tuple[str, Any]] = []
        self.objekt: dict[str, tuple[str, Any]] = {}  # "Bild 1" -> (paragraph number, element)
        koerper = self.dok.element.body
        self.nachverfolgt = any(True for _ in koerper.iter(W + "ins", W + "del"))
        self._sammle(koerper, self.dok.part, "")
        gesehen = set()
        for rel in self.dok.part.rels.values():
            ort = {"header": "Kopfzeile", "footer": "Fußzeile"}.get(rel.reltype.rsplit("/", 1)[-1])
            if ort and not rel.is_external and id(rel.target_part) not in gesehen:
                gesehen.add(id(rel.target_part))
                teil = rel.target_part
                if hasattr(teil, "element"):
                    self._sammle(teil.element, teil, ort)

    def _sammle(self, el: Any, part: Any, ort: str) -> None:
        for kind in el:
            tag = kind.tag
            if tag == W + "p":
                self._nimm(kind, part, ort)
            elif tag == W + "tbl":
                name = f"{ort}, Tabelle" if ort else "Tabelle"
                for z, zeile in enumerate(kind.iter(W + "tr"), 1):
                    if next(zeile.iterancestors(W + "tbl")) is not kind:
                        continue  # row of a nested table, reached through its cell
                    zellen = [c for c in zeile.iter(W + "tc")
                              if next(c.iterancestors(W + "tr")) is zeile]
                    for s, zelle in enumerate(zellen, 1):
                        self._sammle(zelle, part, f"{name} Zeile {z} Spalte {s}")
            elif tag in (W + "sdt", W + "sdtContent", W + "ins", W + "customXml"):
                self._sammle(kind, part, ort)

    def _nimm(self, p: Any, part: Any, ort: str) -> None:
        a = Absatz(p)
        marken, namen, zeichnungen = [], [], []
        arten = [a.art[i] for i, (art, _) in enumerate(a.folge) if art == "objekt"]
        fussnoten = []
        for o, fest in zip(a.objekte, arten):
            if fest:
                self._zaehler[fest] += 1
                marken.append(f"⟨{fest} {self._zaehler[fest]}⟩")
                if fest == "Fußnote":
                    fussnoten.append(self._notiz(o))
                continue
            bruch = _bruch(o) if o.tag.startswith(M) else None
            if bruch is not None:
                marken.append(f"⟦{bruch}⟧")
                continue
            blips = [b.get(R + "embed") for b in o.iter(A + "blip") if b.get(R + "embed")]
            blips += [b.get(R + "id") for b in o.iter(V + "imagedata") if b.get(R + "id")]
            art = ("Formel" if o.tag.startswith(M) else "Bild" if blips
                   else "Zeichnung" if o.tag != W + "sym" else "Objekt")
            self._zaehler[art] += 1
            marken.append(f"⟨{art} {self._zaehler[art]}⟩")
            namen.append((f"{art} {self._zaehler[art]}", o))
            if _eigene_zeichnung(o):
                zeichnungen.append(next(o.iter(WP + "docPr")).get("descr", ""))
            zeichnungen += dict.fromkeys(f"WordArt: {x.get('string')}" for x in o.iter(V + "textpath")
                                         if x.get("string"))
            for i, rid in enumerate(dict.fromkeys(blips)):  # a group holds several pictures
                if rid in part.rels and not part.rels[rid].is_external:
                    self.bilder.append((f"{art} {self._zaehler[art]}{'abcdefghijklmnopqrstuvwxyz'[i % 26] if i else ''}",
                                        part.rels[rid].target_part))
        nr = None
        if a.roh().strip() or marken:
            nr = f"a{len(self.teile) + 1}"
            self.absatz[nr], self.marken[nr], self._part[nr] = a, marken, part
            teil = {"id": nr, "text": self.text(nr)}
            self.objekt.update({name: (nr, o) for name, o in namen})
            if zeichnungen:
                teil["zeichnungen"] = zeichnungen
            if any(fussnoten):
                teil["fussnoten"] = fussnoten
            if a.verborgen().strip():
                teil["verborgen"] = a.verborgen()
            if ort:
                teil["ort"] = ort
            num = p.find(f"{W}pPr/{W}numPr")
            stil = p.find(f"{W}pPr/{W}pStyle")
            if num is not None or (stil is not None and "list" in stil.get(W + "val", "").lower()):
                teil["liste"] = True
            self.teile.append(teil)
        # Text boxes hold paragraphs of their own. Word stores each box twice (a modern and a
        # fallback drawing); the second copy follows the first when the text changes.
        for o in a.objekte:
            if _eigene_zeichnung(o):
                continue  # labels inside a generated drawing, described by its alternative text
            boxen = [b for b in o.iter(W + "txbxContent")
                     if not any(x is not o and x.tag == W + "txbxContent" and o in x.iterancestors()
                                for x in b.iterancestors())]
            haupt = [b for b in boxen if not any(True for _ in b.iterancestors(MC + "Fallback"))]
            neben = [b for b in boxen if b not in haupt]
            if not haupt:
                haupt, neben = neben, []
            for i, box in enumerate(haupt):
                vorher = len(self.teile)
                self._sammle(box, part, f"{ort + ', ' if ort else ''}Textfeld")
                if nr is not None:
                    self.inhalt.setdefault(nr, []).extend(t["id"] for t in self.teile[vorher:])
                if i < len(neben):
                    zwilling = [q for q in neben[i].iter(W + "p") if Absatz(q).roh().strip()]
                    neue = self.teile[vorher:]
                    if len(zwilling) == len(neue):
                        for t, q in zip(neue, zwilling):
                            self.doppelt.setdefault(t["id"], []).append(q)

    def _notiz(self, ref: Any) -> str:
        """The text of a footnote or endnote."""
        art = "footnotes" if ref.tag == W + "footnoteReference" else "endnotes"
        if art not in self._notizen:
            from lxml import etree
            self._notizen[art] = {}
            for rel in self.dok.part.rels.values():
                if rel.reltype.endswith("/" + art):
                    for n in etree.fromstring(rel.target_part.blob):
                        self._notizen[art][n.get(W + "id")] = "".join(
                            t.text or "" for t in n.iter(W + "t")).strip()
        return self._notizen[art].get(ref.get(W + "id"), "")

    def text(self, nr: str) -> str:
        """Readable text of a paragraph with markers."""
        roh = self.absatz[nr].roh().replace("\t", "⇥").replace("\n", "⏎")
        for i, marke in enumerate(self.marken[nr]):
            roh = roh.replace(chr(OBJEKT + i), marke)
        return roh

    def _neuer_rohtext(self, nr: str, neu: str) -> str:
        alt, gefunden = self.marken[nr], MARKE.findall(neu)
        if gefunden != alt:
            raise Fehler(f"{nr}: Diese Marken müssen unverändert und in derselben Reihenfolge "
                         f"bleiben: {' '.join(alt) or '(keine)'}. Im neuen Text stehen: "
                         f"{' '.join(gefunden) or '(keine)'}. Brüche und Formeln lassen sich hier "
                         "nicht ändern; dafür das Blatt neu aufbauen.")
        zahl = iter(range(len(alt)))
        roh = MARKE.sub(lambda _: chr(OBJEKT + next(zahl)), neu)
        return roh.replace("⇥", "\t").replace("⏎", "\n")

    def ersetze(self, nr: str, neu: str) -> None:
        if not neu.strip():
            raise Fehler(f"{nr}: leerer Text. Zum Löschen „entfernen“ verwenden.")
        roh = self._neuer_rohtext(nr, neu)
        try:
            self.absatz[nr].setze(roh)
            for q in self.doppelt.get(nr, []):
                zwilling = Absatz(q)
                if len(zwilling.objekte) == len(self.marken[nr]):
                    zwilling.setze(roh)
        except Fehler as exc:
            raise Fehler(f"{nr}: {exc}") from exc

    def fuege_ein(self, nach: Any, wie: str, text: str) -> Any:
        """A new paragraph after element *nach* that looks like paragraph *wie*."""
        if MARKE.search(text):
            raise Fehler("„einfuegen“ kann keine Bilder, Brüche oder Formeln anlegen; dafür das "
                         "Blatt neu aufbauen")
        vorlage = self.absatz[wie]
        slots = [x for art, x in vorlage.folge if art == "slot" and vorlage._slot_text(x[1]).strip()]
        if not slots:
            raise Fehler(f"„wie“: {wie} enthält keinen Text, dessen Format übernommen werden kann")
        p = nach.makeelement(W + "p", {})
        ppr = vorlage.p.find(W + "pPr")
        if ppr is not None:
            ppr = copy.deepcopy(ppr)
            for tag in ("sectPr", "pPrChange"):
                for e in ppr.findall(W + tag):
                    ppr.remove(e)
            p.append(ppr)
        run = p.makeelement(W + "r", {})
        # the longest stretch is the running text; the first is often a bold "1)"
        rpr = max(slots, key=lambda x: len(vorlage._slot_text(x[1])))[0].find(W + "rPr")
        if rpr is not None:
            run.append(copy.deepcopy(rpr))
        t = run.makeelement(W + "t", {})
        run.append(t)
        p.append(run)
        Absatz._schreibe(run, [t], text.replace("⇥", "\t").replace("⏎", "\n"))
        self._setze_danach(nach, p)
        return p

    @staticmethod
    def _setze_danach(nach: Any, p: Any) -> None:
        """Insert *p* after *nach*. A section break stays at the end of its section."""
        umbruch = nach.find(f"{W}pPr/{W}sectPr")
        if umbruch is not None:
            ppr = p.find(W + "pPr")
            if ppr is None:
                ppr = p.makeelement(W + "pPr", {})
                p.insert(0, ppr)
            ppr.append(umbruch)
        nach.addnext(p)

    def _zeichne(self, block: Any, nr: str, breite: float | None) -> list:
        """Runs with the picture of a visual block, drawn by the renderer of the lesson skill."""
        if not isinstance(block, dict):
            raise Fehler("Ein Baustein ist ein Objekt, z. B. {\"type\": \"menge\", \"bild\": \"apfel\", "
                         "\"anzahl\": 9}")
        sys.path.insert(0, str(SKRIPTE))
        import render_lesson_docx as renderer

        block = dict(block)
        if block.get("type") not in renderer.VISUAL_TYPES:
            raise Fehler(f"Als Bild geht nur eine Abbildung ({', '.join(renderer.VISUAL_TYPES)}), nicht "
                         f"„{block.get('type')}“")
        if self._part[nr] is not self.dok.part:
            raise Fehler("In Kopf- und Fußzeile lassen sich keine Bilder einsetzen")
        if next(self.absatz[nr].p.iterancestors(W + "txbxContent"), None) is not None:
            raise Fehler("In ein Textfeld lassen sich keine Abbildungen einsetzen. „nach“ einen Absatz "
                         "außerhalb des Textfelds nennen.")
        if breite is None:
            breite = self._platz(self.absatz[nr].p)
        vorher = set(self.dok.element.body)
        if block["type"] == "foto":
            foto = renderer.resolve_foto(block, breite)
            if foto.get("error"):
                raise Fehler(f"Foto: {foto['error']}")
            from docx.shared import Pt
            lauf = self.dok.add_paragraph().add_run()
            bild = lauf.add_picture(str(foto["path"]), width=Pt(foto["width"]))
            bild._inline.docPr.set("descr", str(block.get("beschreibung", "")))
        else:
            if "breite_mm" in block:
                mm = block.pop("breite_mm")
                if type(mm) not in (int, float) or mm < 20:
                    raise Fehler("„breite_mm“ ist eine Zahl ab 20")
                breite = mm * 72 / 25.4
            zeichnung = renderer.build_drawing(block, breite)
            if zeichnung.error:
                raise Fehler(f"Abbildung: {zeichnung.error}")
            renderer._add_drawing(self.dok, zeichnung)
        neue = [e for e in self.dok.element.body if e not in vorher]
        for e in neue:
            self.dok.element.body.remove(e)
        runs = [r for e in neue for r in e.iter(W + "r")
                if any(k.tag in (W + "drawing", MC + "AlternateContent") for k in r)]
        return runs

    def _platz(self, p: Any) -> float:
        """Width in points that is free where paragraph *p* stands: cell, column or page."""
        zelle = next(p.iterancestors(W + "tc"), None)
        if zelle is not None:
            tabelle = next(zelle.iterancestors(W + "tbl"))
            raster = [int(g.get(W + "w") or 0) for g in tabelle.findall(f"{W}tblGrid/{W}gridCol")]
            zeile = next(zelle.iterancestors(W + "tr"))

            def spanne(c: Any) -> int:
                g = c.find(f"{W}tcPr/{W}gridSpan")
                return int(g.get(W + "val")) if g is not None else 1

            davor = 0
            for c in zeile.iter(W + "tc"):
                if c is zelle:
                    break
                if next(c.iterancestors(W + "tr")) is zeile:
                    davor += spanne(c)
            breite = sum(raster[davor:davor + spanne(zelle)])
            if breite:
                return max(breite / 20 - 12, 20)
        # The section of a paragraph is described by the next section break after it.
        oben = p
        while oben.getparent() is not None and oben.getparent().tag != W + "body":
            oben = oben.getparent()
        sekt = None
        for e in [oben, *oben.itersiblings()]:
            sekt = e if e.tag == W + "sectPr" else e.find(f"{W}pPr/{W}sectPr")
            if sekt is not None:
                break
        groesse = sekt.find(W + "pgSz") if sekt is not None else None
        rand = sekt.find(W + "pgMar") if sekt is not None else None
        if groesse is None or rand is None:
            return 450.0
        breite = (int(groesse.get(W + "w")) - int(rand.get(W + "left")) - int(rand.get(W + "right"))) / 20
        spalten = sekt.find(W + "cols")
        n = int(spalten.get(W + "num") or 1) if spalten is not None else 1
        if n > 1:
            breite = (breite - (n - 1) * int(spalten.get(W + "space") or 720) / 20) / n
        return breite

    def tausche_bild(self, name: str, block: Any) -> None:
        """Put a drawing in the place of picture *name* ("Bild 1"), if possible no wider than it was."""
        nr, alt = self.objekt[name]
        umfang = next(alt.iter(WP + "extent"), None)
        breite = int(umfang.get("cx")) / 12700 if umfang is not None else None
        try:
            runs = self._zeichne(block, nr, breite)
        except Fehler:
            if breite is None:
                raise
            runs = self._zeichne(block, nr, None)  # does not fit the old size: use the full width
        neu = [k for r in runs for k in r if k.tag in (W + "drawing", MC + "AlternateContent")]
        for k in reversed(neu):
            alt.addnext(k)
        alt.getparent().remove(alt)

    def fuege_bild_ein(self, nach: Any, nr: str, block: Any) -> Any:
        """A new paragraph after element *nach* that holds only the drawing."""
        runs = self._zeichne(block, nr, None)
        p = nach.makeelement(W + "p", {})
        for r in runs:
            p.append(r)
        self._setze_danach(nach, p)
        return p

    def fusszeile(self, text: str) -> int:
        """Add a small line to every footer that is printed; returns how many were changed."""
        from docx.shared import Pt, RGBColor

        n, gesehen = 0, set()
        for i, abschnitt in enumerate(self.dok.sections):
            arten = [abschnitt.footer]
            if abschnitt.different_first_page_header_footer:
                arten.append(abschnitt.first_page_footer)
            if self.dok.settings.odd_and_even_pages_header_footer:
                arten.append(abschnitt.even_page_footer)
            for f in arten:
                if i and f.is_linked_to_previous:
                    continue
                if id(f.part) in gesehen:  # two sections may share one footer
                    continue
                gesehen.add(id(f.part))
                absaetze = f.paragraphs
                p = absaetze[-1] if absaetze and not absaetze[-1].text.strip() \
                    and not Absatz(absaetze[-1]._p).objekte else f.add_paragraph()
                r = p.add_run(text)
                r.font.size, r.font.color.rgb = Pt(8), RGBColor(0x66, 0x66, 0x66)
                n += 1
        return n

    def entferne(self, ids: list[str]) -> list[str]:
        """Remove paragraphs. A table row whose whole text is removed goes completely."""
        hinweise, weg = [], set(ids)
        nach_p = {id(a.p): nr for nr, a in self.absatz.items()}
        zeilen: dict[int, Any] = {}
        for nr in ids:
            zeile = next(self.absatz[nr].p.iterancestors(W + "tr"), None)
            if zeile is not None:
                zeilen[id(zeile)] = zeile
        erledigt = set()
        for zeile in zeilen.values():
            drin = {nach_p[id(p)] for p in zeile.iter(W + "p") if id(p) in nach_p}
            if not drin <= weg:
                continue
            if any(True for _ in zeile.iter(W + "vMerge")):
                hinweise.append("Eine Tabellenzeile mit verbundenen Zellen wurde nur geleert, nicht "
                                "entfernt: bitte ansehen.")
                continue
            tabelle = next(zeile.iterancestors(W + "tbl"))  # the row may sit in a content control
            zeile.getparent().remove(zeile)
            if next(tabelle.iter(W + "tr"), None) is None:
                self._loesche_block(tabelle)
            erledigt |= drin
        for nr in ids:
            if nr in erledigt:
                continue
            p = self.absatz[nr].p
            self._loesche_block(p)
            for q in self.doppelt.get(nr, []):
                self._loesche_block(q)
        return hinweise

    @staticmethod
    def _loesche_block(el: Any) -> None:
        eltern = el.getparent()
        if eltern is None:
            return
        ppr = el.find(W + "pPr") if el.tag == W + "p" else None
        abschnitt = ppr is not None and ppr.find(W + "sectPr") is not None
        geschwister = [k for k in eltern if k.tag == W + "p" and k is not el]
        davor, danach = el.getprevious(), el.getnext()
        if davor is not None and danach is not None and davor.tag == danach.tag == W + "tbl":
            abschnitt = True  # without a paragraph between them Word joins the two tables
        letzter = eltern.tag in (W + "tc", W + "txbxContent", W + "hdr", W + "ftr",
                                 W + "sdtContent") and (
            not geschwister or (eltern.tag == W + "tc" and eltern[-1] is el
                                and eltern[-2].tag != W + "p"))
        if el.tag == W + "p" and (abschnitt or letzter):
            for kind in list(el):  # Word needs this paragraph: empty it instead
                if kind.tag != W + "pPr":
                    el.remove(kind)
        else:
            eltern.remove(el)

    def vergroessere(self, faktor: float) -> None:
        """Scale every explicit font size, in the text and in the styles."""
        wurzeln = [self.dok.styles.element] + list(
            {id(p): p.element for p in [self.dok.part, *self._part.values()]}.values())
        rel = [r.target_part for r in self.dok.part.rels.values()
               if r.reltype.endswith("/numbering") and hasattr(r.target_part, "element")]
        wurzeln += [p.element for p in rel]
        for wurzel in wurzeln:
            for e in wurzel.iter(W + "sz", W + "szCs"):
                try:
                    alt = float(e.get(W + "val"))
                except (TypeError, ValueError):
                    continue
                e.set(W + "val", str(max(2, round(alt * faktor))))
            for h in wurzel.iter(W + "trHeight"):
                if h.get(W + "hRule") == "exact" and h.get(W + "val"):
                    h.set(W + "val", str(round(float(h.get(W + "val")) * faktor)))
            for sp in wurzel.iter(W + "spacing"):  # fixed line heights would cut larger type
                if sp.get(W + "lineRule") in ("exact", "atLeast") and sp.get(W + "line"):
                    sp.set(W + "line", str(round(float(sp.get(W + "line")) * faktor)))
        stile = self.dok.styles.element
        standard = stile.find(f"{W}docDefaults/{W}rPrDefault/{W}rPr/{W}sz")
        if standard is None:
            normal = self.dok.styles.default(1)  # paragraph
            if normal is not None and normal.font.size is None:
                from docx.shared import Pt
                normal.font.size = Pt(round(20 * faktor) / 2)  # Word's built-in 10 pt


# ---------------------------------------------------------------------------
# Numbers
# ---------------------------------------------------------------------------

_ZAHL = re.compile(r"\d+(?:[  .]\d{3})+(?!\d)|\d+(?:,\d+)?")


def zahlen(text: str) -> list[str]:
    """Numbers of a task, without its own numbering and without pictures."""
    text = re.sub(r"⟨[^⟩]*⟩|\[(?:Bild|Zeichnung|Formel)[^\]]*\]", " ", text).replace("**", "")
    text = re.sub(r"^\s*(?:Aufgabe|Übung|Nr\.?)\s*\d+[a-z]?\s*[.:)]?", " ", text)
    text = re.sub(r"(?:^|(?<=[⇥⏎\n]))\s*\(?\d{1,2}[.)](?=\s|⇥|$)", " ", text, flags=re.M)
    return [re.sub(r"[  .]", "", z) for z in _ZAHL.findall(text)]


def _zahlen_diff(alt: str, neu: str) -> tuple[list[str], list[str]]:
    a, b = Counter(zahlen(alt)), Counter(zahlen(neu))
    return list((a - b).elements()), list((b - a).elements())


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def _json(pfad: str) -> Any:
    try:
        return json.loads(Path(pfad).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Fehler(f"{pfad}: {exc}") from exc


def lesen(args: argparse.Namespace) -> int:
    if args.json and Path(args.json).suffix.lower() != ".json":
        raise Fehler("--json braucht einen Dateinamen mit .json.")
    blatt = Blatt(Path(args.docx))
    if not blatt.teile:
        raise Fehler("Die Datei enthält keinen lesbaren Text. Vielleicht ist das Blatt ein Bild: "
                     "dann ansehen und neu aufbauen.")
    for t in blatt.teile:
        zusatz = "".join([f" [{t['ort']}]" if "ort" in t else "", " [Liste]" if "liste" in t else ""])
        print(f"{t['id']}{zusatz}: {t['text']}"
              + "".join(f"  ({z})" for z in t.get("zeichnungen", []))
              + "".join(f"  (Fußnote: {z})" for z in t.get("fussnoten", []))
              + (f"  [ACHTUNG, verborgener Text, wird nicht gedruckt: „{t['verborgen']}“]"
                 if "verborgen" in t else ""))
    if args.json:
        Path(args.json).write_text(json.dumps({"datei": Path(args.docx).name, "teile": blatt.teile},
                                              ensure_ascii=False, indent=1), encoding="utf-8")
    if args.bilder and blatt.bilder:
        ordner = Path(args.bilder)
        ordner.mkdir(parents=True, exist_ok=True)
        for name, part in blatt.bilder:
            endung = Path(str(part.partname)).suffix
            ziel = ordner / f"{name.lower().replace(' ', '_')}{endung}"
            ziel.write_bytes(part.blob)
            print(f"⟨{name}⟩ -> {ziel}")
    elif blatt.bilder:
        print(f"Hinweis: {len(blatt.bilder)} Bild(er); mit --bilder <ordner> herausschreiben und ansehen.")
    if blatt.nachverfolgt:
        print("Hinweis: Die Datei enthält nachverfolgte Änderungen. Gelesen wird der Stand mit "
              "allen Einfügungen und ohne die Löschungen.")
    return 0


FELDER = {"texte", "entfernen", "einfuegen", "bilder", "schrift_faktor", "ki_hinweis"}


def _bildnachweis(bausteine: list) -> str:
    sys.path.insert(0, str(SKRIPTE))
    from lesson_common import picture_credit
    return picture_credit(bausteine) if bausteine else ""


def anwenden(quelle: Path, auftrag: Any, ziel: Path) -> list[str]:
    """Apply a change order and return the report. Writes only *ziel*."""
    if not isinstance(auftrag, dict) or not auftrag or set(auftrag) - FELDER:
        raise Fehler(f"Der Auftrag ist ein Objekt mit den Feldern {', '.join(sorted(FELDER))}.")
    if ziel.suffix.lower() != ".docx":
        raise Fehler("-o braucht einen Dateinamen mit .docx.")
    if ziel.exists() and ziel.samefile(quelle):
        raise Fehler("Das Original wird nie überschrieben: anderen Namen bei -o angeben.")
    blatt = Blatt(quelle)
    texte, weg = auftrag.get("texte", {}), auftrag.get("entfernen", [])
    neu = auftrag.get("einfuegen", [])
    if not isinstance(texte, dict) or not all(isinstance(v, str) for v in texte.values()):
        raise Fehler("„texte“ ist ein Objekt {\"a3\": \"neuer Text\"}.")
    bilder = auftrag.get("bilder", {})
    if not isinstance(weg, list) or not isinstance(neu, list) or not isinstance(bilder, dict) \
            or not all(isinstance(e, dict) and not set(e) - {"nach", "wie", "text", "baustein"}
                       and ("baustein" in e) != bool(str(e.get("text") or "").strip()) for e in neu):
        raise Fehler("„entfernen“ ist eine Liste von Nummern, „bilder“ {\"Bild 1\": Baustein}, "
                     "„einfuegen“ eine Liste aus {\"nach\": \"a3\", \"wie\": \"a2\", \"text\": \"…\"} oder "
                     "{\"nach\": \"a3\", \"baustein\": {…}}.")
    def zeichen(text: str) -> str:
        if UNGUELTIG.search(text):
            raise Fehler(f"Unerlaubtes Steuerzeichen im Text: {text!r}")
        return text.replace("\r\n", "⏎").replace("\n", "⏎").replace("\r", "⏎").replace("\t", "⇥")

    texte = {nr: zeichen(v) for nr, v in texte.items()}
    neu = [{**e, "text": zeichen(str(e["text"]))} if "text" in e else e for e in neu]
    genannt = [*texte, *weg, *(e.get("nach") for e in neu), *(e["wie"] for e in neu if "wie" in e)]
    fremd = [str(n) for n in genannt if n not in blatt.absatz]
    if fremd:
        raise Fehler(f"Diese Nummern gibt es im Original nicht: {', '.join(fremd)}.")
    unbekannt = [str(b) for b in bilder if b not in blatt.objekt]
    if unbekannt:
        raise Fehler(f"Diese Bilder gibt es im Original nicht: {', '.join(unbekannt)}. Vorhanden: "
                     f"{', '.join(blatt.objekt) or 'keine'}.")
    if any(blatt.objekt[b][0] in weg for b in bilder):
        raise Fehler("Ein Bild wird zugleich getauscht und mit seinem Absatz entfernt.")
    for b in bilder:
        nr = blatt.objekt[b][0]
        if nr in blatt.inhalt:
            raise Fehler(f"⟨{b}⟩ ist ein Textfeld mit dem Text {', '.join(blatt.inhalt[nr])}. Diesen Text "
                         "ändern, statt die Zeichnung zu tauschen.")
    for nr in weg:
        offen = [n for n in blatt.inhalt.get(nr, []) if n not in weg]
        if offen:
            raise Fehler(f"{nr} enthält ein Textfeld mit {', '.join(offen)}; diese ebenfalls unter "
                         "„entfernen“ nennen oder den Absatz behalten.")
    if set(texte) & set(weg):
        raise Fehler(f"Zugleich geändert und entfernt: {', '.join(sorted(set(texte) & set(weg)))}.")
    weg = list(dict.fromkeys(weg))
    faktor = auftrag.get("schrift_faktor")
    if faktor is not None and not (type(faktor) in (int, float) and 0.5 <= faktor <= 3):
        raise Fehler("„schrift_faktor“ ist eine Zahl zwischen 0.5 und 3, z. B. 1.25.")

    vorher = {t["id"]: t["text"] for t in blatt.teile}
    bericht = []
    # Insert first: the template paragraphs still have their original text and format.
    letzter: dict[str, Any] = {}
    for e in neu:
        anker = letzter.get(e["nach"], blatt.absatz[e["nach"]].p)
        if e["nach"] in weg:
            zeile = next(anker.iterancestors(W + "tr"), None)
            if zeile is not None:
                raise Fehler(f"Nach {e['nach']} soll eingefügt werden, der Absatz steht aber in einer "
                             "Tabelle und wird entfernt. Stattdessen seinen Text ersetzen.")
        if "baustein" in e:
            letzter[e["nach"]] = blatt.fuege_bild_ein(anker, e["nach"], e["baustein"])
            bericht.append(f"nach {e['nach']} eingefügt: Abbildung {e['baustein'].get('type')}")
            continue
        letzter[e["nach"]] = blatt.fuege_ein(anker, e.get("wie", e["nach"]), str(e["text"]))
        bericht.append(f"nach {e['nach']} eingefügt: {e['text']}")
    for nr, text in texte.items():
        blatt.ersetze(nr, text)
        fort, dazu = _zahlen_diff(vorher[nr], text)
        bericht.append(f"{nr} vorher:  {vorher[nr]}\n{' ' * len(nr)} nachher: {blatt.text(nr)}"
                       + (f"\n{' ' * len(nr)} Zahlen: {', '.join(fort) or '-'} → {', '.join(dazu) or '-'}"
                          if fort or dazu else ""))
        if any(True for _ in blatt.absatz[nr].p.iter(W + "hyperlink")):
            bericht.append(f"{' ' * len(nr)} Achtung: Der Link in {nr} führt weiter auf die alte Adresse.")
    for name, block in bilder.items():  # last: replacing text needs the paragraph as it was read
        blatt.tausche_bild(name, block)
        bericht.append(f"{name} (in {blatt.objekt[name][0]}) ersetzt: Abbildung {block.get('type')}")
    for nr in weg:
        bericht.append(f"{nr} entfernt: {vorher[nr]}")
    bericht += blatt.entferne(weg)
    if faktor is not None:
        blatt.vergroessere(float(faktor))
        bericht.append(f"Schrift × {faktor}")
    fuss = []
    if auftrag.get("ki_hinweis", bool(texte or neu or bilder)):
        fuss.append(KI_HINWEIS)
    bausteine = [*bilder.values(), *(e["baustein"] for e in neu if "baustein" in e)]
    fuss.append(_bildnachweis(bausteine))
    fuss += dict.fromkeys(f"Foto: {b['quelle']}." for b in bausteine
                          if b.get("type") == "foto" and b.get("quelle"))
    fuss = " ".join(filter(None, fuss))
    fusszeilen = blatt.fusszeile(fuss) if fuss else 0
    if fuss:
        bericht.append(f"Fußzeile ergänzt: {fuss}")
    ziel.parent.mkdir(parents=True, exist_ok=True)
    # Read the result back before it gets its name: exactly the ordered changes, nothing else.
    soll: list[str] = []
    for t in blatt.teile:
        nr = t["id"]
        if nr not in weg:
            soll.append(texte.get(nr, vorher[nr]))
        soll += [e.get("text", "⟨Bild 0⟩") for e in neu if e["nach"] == nr]
    soll += [fuss] * fusszeilen

    def ohne_nummern(texte_: list[str]) -> Counter:
        return Counter(re.sub(r"⟨(\w+) \d+⟩", lambda m: "⟨Bild⟩" if m[1] == "Zeichnung"
                              else f"⟨{m[1]}⟩", x) for x in texte_)

    entwurf = ziel.with_name(f".{ziel.stem}.entwurf.docx")
    try:
        blatt.dok.save(str(entwurf))
        ist = ohne_nummern([t["text"] for t in Blatt(entwurf).teile])
        if ist != ohne_nummern(soll):
            fehlt = list((ohne_nummern(soll) - ist).elements())
            zuviel = list((ist - ohne_nummern(soll)).elements())
            raise Fehler("Kontrolle nach dem Schreiben gescheitert, nichts wurde gespeichert. Es fehlt: "
                         f"{' | '.join(fehlt[:5]) or '-'}. Unerwartet: {' | '.join(zuviel[:5]) or '-'}")
        entwurf.replace(ziel)
    finally:
        entwurf.unlink(missing_ok=True)
    bericht.append(f"Unverändert: {len(vorher) - len({*texte, *weg, *(blatt.objekt[b][0] for b in bilder)})} von {len(vorher)} Absätzen.")
    return bericht


def aendern(args: argparse.Namespace) -> int:
    print("\n".join(anwenden(Path(args.docx), _json(args.auftrag), Path(args.ausgabe))))
    print(f"wrote {args.ausgabe}")
    return 0


PLATZHALTER = "beschreiben, was zu sehen ist"
_BEGINN = re.compile(r"^\s*(?:(?:Aufgabe|Übung|Nr\.?)\s*(\d{1,2}[a-z]?)\s*[.:)]?"
                     r"|\(?(\d{1,2})\s*[.)](?!\d))\s*")
_KOPF = re.compile(r"\b(?:Name|Klasse|Datum|Vorname|Nachname)\b")
_STERN = re.compile(r"^\s*(?:[★☆✶✱]|\*(?!\*)|Für Schnelle)")


def geruest_aus(teile: list[dict], stufe: str = "", fach: str = "") -> dict:
    """A material file with the wording of the sheet; solutions are left empty on purpose."""
    rahmen, vorspann, aufgaben = [], [], []
    texte = {t["id"]: t for t in teile}
    text_ = {t["id"]: re.sub(r"^(?:⟨Umbruch \d+⟩|\s)+", "", t["text"]) for t in teile}
    # Sheets numbered by Word itself have no typed "1.": there every list item starts a task.
    getippt = any(_BEGINN.match(text_[t["id"]]) and not t.get("ort") for t in teile)
    titel = next((i for i, x in text_.items() if re.search(r"\w", MARKE.sub("", x))
                  and not texte[i].get("ort") and not _KOPF.search(x)), None)
    for t in teile:
        nr, ort = t["id"], t.get("ort", "")
        m = _BEGINN.match(text_[nr])
        if ort.startswith(("Kopfzeile", "Fußzeile")):
            rahmen.append(nr)
        elif not ort and (m or _STERN.match(text_[nr]) or (not getippt and t.get("liste"))):
            nummer = (m[1] or m[2]) if m else ""
            if not m and t.get("liste"):
                nummer = str(len(aufgaben) + 1)
            aufgaben.append((nummer, [nr], [(ort, text_[nr][m.end():] if m else text_[nr], t)]))
        elif aufgaben:
            aufgaben[-1][1].append(nr)
            aufgaben[-1][2].append((ort, t["text"], t))
        elif nr == titel or (_KOPF.search(text_[nr]) and len(text_[nr].split()) < 12):
            rahmen.append(nr)
        else:  # reading text, word box, example: pupils need it, so the check file does too
            vorspann.append(nr)
    if not aufgaben:  # nothing numbered: one task to be divided by hand
        ids = vorspann or [i for i in rahmen if not texte[i].get("ort")]
        aufgaben = [("", ids, [(texte[i].get("ort", ""), text_[i], texte[i]) for i in ids])]
        rahmen, vorspann = [i for i in rahmen if i not in ids], []
    if vorspann:
        aufgaben.insert(0, (None, vorspann, [(texte[i].get("ort", ""), text_[i], texte[i])
                                             for i in vorspann]))
    shared: dict[str, Any] = {}
    blatt, loesungen, zuordnung = [], [], {}
    n = 0
    for nummer, ids, stuecke in aufgaben:
        zeilen: list[str] = []
        zeile_vorher = None
        for ort, text, t in stuecke:
            zeile = re.sub(r" Spalte \d+$", "", ort) if "Tabelle" in ort else None
            text = re.sub(r"⟨Feld \d+⟩", "", re.sub(r"⟨Kästchen \d+⟩", "☐", text))
            text = re.sub(r"⟨Umbruch \d+⟩", "⏎", re.sub(r"⟨Ausrichtung \d+⟩", "⇥", text))
            text = re.sub(r"(?<=\S)(?=⟨Fußnote)", " ", text.translate(SYMBOLE))
            text = text.replace("⇥", "   ").replace("⏎", "\n")
            # Our own drawings name themselves, but on purpose without the answer (a count, a
            # time). Only a word list is complete as it is.
            bekannt, noten = iter(t.get("zeichnungen", [])), iter(t.get("fussnoten", []))

            def beschrieben(m: re.Match) -> str:
                alt = next({"Zeichnung": bekannt, "Fußnote": noten}.get(m[2], iter(())), "")
                fertig = alt.startswith(("Wörterliste", "WordArt")) or (m[2] == "Fußnote" and alt)
                offen = "" if fertig else PLATZHALTER
                return f"[{m[1]}: {'; '.join(filter(None, (alt, offen)))}]"

            text = re.sub(r"⟨((Bild|Zeichnung|Formel|Objekt|Fußnote) \d+)⟩", beschrieben, text)
            if zeile is not None and zeile == zeile_vorher:
                zeilen[-1] += "   |   " + text
            else:
                zeilen.append(text)
            zeile_vorher = zeile
        if nummer is None:
            shared["vorspann"] = {"type": "paragraph", "text": "\n".join(zeilen).strip()}
            zuordnung["vorspann"] = ids
            blatt.append({"type": "from_shared", "key": "vorspann"})
            continue
        n += 1
        key = f"p{n}"
        shared[key] = {"student": "\n".join(zeilen).strip(),
                       "loesung": {"ergebnis": "", "rechenweg": [], "pruefung": []}}
        zuordnung[key] = ids
        label = {"label": nummer} if nummer else {}
        blatt.append({"type": "group", "blocks": [{"type": "from_shared", "key": key, **label},
                                                  {"type": "answer_box", "zeilen": 4}]})
        loesungen.append({"type": "loesung", "key": key, **label})
    titel = MARKE.sub("", text_[titel]).strip() if titel in rahmen else "Arbeitsblatt"
    kopf = {"grade": stufe, "subject": fach}
    return {"shared": {**kopf, **shared},
            "documents": [
                {"id": "arbeitsblatt", "audience": "student", "title": titel, **kopf,
                 "sections": [{"heading": "", "blocks": blatt}]},
                {"id": "loesungen", "audience": "teacher", "title": f"Lösungen: {titel}", **kopf,
                 "sections": [{"heading": "", "blocks": loesungen}]}],
            "anpassung": {"rahmen": rahmen, "zuordnung": zuordnung, "weggelassen": {}, "neu": {}}}


def _teile(pfad: str) -> list[dict]:
    if Path(pfad).suffix.lower() == ".docx":
        return Blatt(Path(pfad)).teile
    daten = _json(pfad)
    teile = daten.get("teile") if isinstance(daten, dict) else None
    if not isinstance(teile, list) or not teile or not all(
            isinstance(t, dict) and isinstance(t.get("id"), str) and isinstance(t.get("text"), str)
            for t in teile):
        raise Fehler("Das Original braucht {\"teile\": [{\"id\": \"a1\", \"text\": \"…\"}]}.")
    return teile


def geruest(args: argparse.Namespace) -> int:
    ziel = Path(args.ausgabe)
    if ziel.exists():
        raise Fehler(f"{ziel} gibt es schon; nichts überschrieben.")
    teile = _teile(args.blatt)
    if not teile:
        raise Fehler("Das Blatt enthält keinen Text.")
    for t in teile:
        if "verborgen" in t:
            print(f"ACHTUNG: {t['id']} enthält verborgenen Text („{t['verborgen']}“); er steht auch in der "
                  "neuen Datei und gehört auf kein Blatt für Kinder.")
    daten = geruest_aus(teile, args.stufe, args.fach)
    ziel.write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")
    for key, ids in daten["anpassung"]["zuordnung"].items():
        inhalt = daten["shared"][key]
        print(f"{key}: {', '.join(ids)}: {(inhalt.get('student') or inhalt.get('text') or '')[:70]!r}")
    print(f"rahmen: {', '.join(daten['anpassung']['rahmen']) or '-'}")
    print(f"wrote {ziel}. Zuordnung ansehen, dann loesung ausfüllen und Bilder beschreiben.")
    return 0


def abgleich(teile: list[dict], material: Any, wortgleich: bool = False) -> tuple[list[str], list[str]]:
    """(problems, notes) for an adapted material file against the parts of the original."""
    import pruefe_aufgaben as pa

    if not isinstance(material, dict) or not isinstance(material.get("documents"), list):
        raise Fehler("Die Materialdatei braucht „documents“.")
    text = {t["id"]: t["text"] for t in teile}
    if len(text) != len(teile):
        raise Fehler("Im Original kommt eine Nummer doppelt vor.")
    anp = material.get("anpassung")
    if not isinstance(anp, dict):
        raise Fehler("In der Materialdatei fehlt „anpassung“ mit „zuordnung“.")
    zuordnung, weg = anp.get("zuordnung", {}), anp.get("weggelassen", {})
    neu, rahmen = anp.get("neu", {}), anp.get("rahmen", [])
    if not (isinstance(zuordnung, dict) and isinstance(weg, dict) and isinstance(neu, dict)
            and isinstance(rahmen, list) and all(isinstance(v, list) for v in zuordnung.values())):
        raise Fehler("„anpassung“: zuordnung {\"p1\": [\"a3\"]}, weggelassen und neu "
                     "{\"a9\": \"Grund\"}, rahmen [\"a1\"].")
    probleme, hinweise = [], []
    shared = pa._dict(material.get("shared"))
    genannt = [n for v in zuordnung.values() for n in v] + list(weg) + list(rahmen)
    for n in dict.fromkeys(genannt):
        if n not in text:
            probleme.append(f"{n} gibt es im Original nicht.")
    for n in text:
        if n not in genannt:
            probleme.append(f"{n} fehlt in „anpassung“: „{text[n][:80]}“")
        elif n in weg and any(n in v for v in zuordnung.values()):
            probleme.append(f"{n} ist zugleich zugeordnet und weggelassen.")
    for wo, grund in [*weg.items(), *neu.items()]:
        if not isinstance(grund, str) or not grund.strip():
            probleme.append(f"{wo}: Grund fehlt.")

    gezeigt: dict[str, list[str]] = {}
    for doc_id, pfad, doc in pa._dokumente(material):
        if pa._ist_schuelerdokument(doc_id, doc):
            for ab in pa._liste(doc.get("sections")):
                for e in pa._ereignisse(pa._liste(pa._dict(ab).get("blocks")), shared, pfad):
                    if e.block.get("type") == "from_shared":
                        gezeigt.setdefault(str(e.block.get("key")), []).append(doc_id)
    for key in gezeigt:
        if key not in zuordnung and key not in neu and pa._ist_facettiert(shared.get(key)):
            probleme.append(f"Aufgabe {key} steht weder in „zuordnung“ noch in „neu“.")
    for key, ids in zuordnung.items():
        if key not in shared:
            probleme.append(f"„{key}“ gibt es in shared nicht.")
            continue
        if key not in gezeigt:
            probleme.append(f"„{key}“ steht auf keinem Blatt für Schüler:innen.")
        zeilen = [z for b in pa._schuelerbloecke(key, shared)
                  if b.get("type") not in pa._GEZEICHNET + ("foto",)
                  for z in pa._block_zeilen(b, shared, set())]
        if PLATZHALTER in "\n".join(zeilen):
            probleme.append(f"{key}: Ein Bild ist noch nicht beschrieben („{PLATZHALTER}“).")
        alt = "\n".join(text[n] for n in ids if n in text)
        fort, dazu = _zahlen_diff(alt, "\n".join(zeilen))
        if fort or dazu:
            satz = (f"{key} ({', '.join(ids)}): andere Zahlen, nur im Original: "
                    f"{', '.join(fort) or '-'}; nur im neuen Blatt: {', '.join(dazu) or '-'}")
            (probleme if wortgleich else hinweise).append(satz)
    orte = {t["id"]: t.get("ort", "") for t in teile}
    titel = {str(d.get("title", "")).strip() for _, _, d in pa._dokumente(material)}
    for n in rahmen:
        if n in text and not orte[n].startswith(("Kopfzeile", "Fußzeile")) \
                and text[n].strip() not in titel and not _KOPF.search(text[n]):
            hinweise.append(f"nur als Rahmen gezählt, wird nicht geprüft: {n}: „{text[n][:60]}“")
    hinweise += [f"weggelassen {n}: „{text.get(n, '')[:60]}“, Grund: {g}" for n, g in weg.items()]
    hinweise += [f"neu {k}: {g}" for k, g in neu.items()]
    return probleme, hinweise


def vergleichen(args: argparse.Namespace) -> int:
    probleme, hinweise = abgleich(_teile(args.original), _json(args.material), args.wortgleich)
    for p in probleme:
        print(f"PROBLEM  {p}")
    for h in hinweise:
        print(f"Hinweis  {h}")
    print(f"{len(probleme)} Problem(e), {len(hinweise)} Hinweis(e). Jeder Hinweis muss gewollt sein."
          if probleme or hinweise else "Alles aus dem Original ist zugeordnet, die Zahlen sind gleich.")
    return 1 if probleme else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="befehl", required=True)
    p = sub.add_parser("lesen", help="Absätze nummeriert ausgeben")
    p.add_argument("docx")
    p.add_argument("--json", metavar="DATEI")
    p.add_argument("--bilder", metavar="ORDNER")
    p.set_defaults(func=lesen)
    p = sub.add_parser("aendern", help="Texte im Original-Layout ändern")
    p.add_argument("docx")
    p.add_argument("auftrag")
    p.add_argument("-o", "--ausgabe", required=True)
    p.set_defaults(func=aendern)
    p = sub.add_parser("geruest", help="Materialdatei mit leeren Lösungen anlegen")
    p.add_argument("blatt", help=".docx oder original.json")
    p.add_argument("-o", "--ausgabe", required=True)
    p.add_argument("--stufe", default="", help='z. B. "3. Schulstufe" oder "2. Klasse"')
    p.add_argument("--fach", default="", help="z. B. Mathematik")
    p.set_defaults(func=geruest)
    p = sub.add_parser("vergleichen", help="Original und Materialdatei abgleichen")
    p.add_argument("original", help=".docx oder original.json")
    p.add_argument("material")
    p.add_argument("--wortgleich", action="store_true", help="andere Zahlen sind ein Problem")
    p.set_defaults(func=vergleichen)
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except (Fehler, OSError) as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.exit(main())
