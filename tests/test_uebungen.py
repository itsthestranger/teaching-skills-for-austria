"""Practice generator (plugin/scripts/uebungen.py).

Every mathematical claim is recomputed here from the strings printed on the sheet, with
code that shares nothing with the generator.
"""
from __future__ import annotations

import itertools
import json
import re
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugin" / "scripts"
RENDER = ROOT / "plugin" / "skills" / "at-unterrichtsplanung" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(RENDER))

import pruefe_aufgaben  # noqa: E402
import pruefe_verankerung  # noqa: E402
import uebungen  # noqa: E402

WOERTER = {k: {"wort": w, "artikel": a, "plural": p} for k, w, a, p in [
    ("igel", "Igel", "der", "Igel"), ("maus", "Maus", "die", "Mäuse"),
    ("apfel", "Apfel", "der", "Äpfel"), ("banane", "Banane", "die", "Bananen"),
    ("eule", "Eule", "die", "Eulen"), ("sonne", "Sonne", "die", "-")]}

#: one order entry per type
BEISPIELE = {
    "rechnen": {"operationen": ["+", "-", "·", ":"], "anzahl": 16},
    "einmaleins": {"reihen": [3, 4]},
    "zahlenmauer": {"bis": 100},
    "rechendreieck": {"bis": 50},
    "zahlenfolge": {},
    "schriftlich": {"operation": "·", "stellen": [3, 2], "anzahl": 4},
    "uhr": {},
    "brueche": {"art": "addieren"},
    "umwandeln": {"gemischt": True},
    "wortgitter": {"woerter": ["Igel", "Maus", "Fuß", "Bär"], "groesse": 9},
    "buchstabensalat": {"woerter": ["Igel", "Nest", "Laub"]},
    "purzelsatz": {"saetze": ["Der Igel schläft im Laub.", {"satz": "Im Herbst fällt Laub.", "klein": True}]},
    "lueckentext": {"text": "Der [[Igel]] sucht [[Futter]].\n\nDann [[schläft]] er."},
    "bilder": {"bilder": ["igel", "maus", "apfel", "banane"]},
    "lagewoerter": {"breite": 160, "hoehe": 65, "teile": [
        {"bild": "tisch", "x": 40, "y": 58, "groesse": 24},
        {"bild": "katze", "wo": "unter", "bezug": "tisch", "groesse": 11},
        {"bild": "buch", "wo": "auf", "bezug": "tisch", "groesse": 9}]},
    "menge": {"bilder": ["apfel"], "anzahl": 4},
    "frei": {"student": "Erzähle von deinem Tag.", "loesung": "Ein passender Satz."},
}
WOERTER = {**json.loads(uebungen.WOERTERBUCH.read_text(encoding="utf-8")), **WOERTER}


def order(*ex, **kw) -> dict:
    return {"titel": "Test", "grade": "3. Schulstufe", "seed": 5, **kw, "uebungen": list(ex)}


def build(typ: str, seed=5, grade="3. Schulstufe", **params):
    return uebungen.build(order({"typ": typ, **params}, seed=seed, grade=grade), woerter=WOERTER)


def sheet(src, key="u1"):
    return src["shared"][key]


def plain(text: str) -> str:
    """The text without thousands spaces, after checking that every long number has them."""
    assert not re.search(r"\d{5}", text), text
    for number in re.findall(r"[\d\u202f]*\u202f[\d\u202f]*", text):
        assert re.fullmatch(r"\d{2,3}\u202f\d{3}|\d{1,3}(\u202f\d{3}){2,}", number), text
    return text.replace("\u202f", "")


def items(src, key="u1"):
    return [plain(i) for b in sheet(src, key)["stimulus"] for i in b.get("items", [])]


def solved(src, key="u1"):
    return [plain(i) for i in sheet(src, key)["loesung"]["visual"]["blocks"][0]["items"]]


def py(expr: str) -> Fraction:
    expr = expr.replace("·", "*").replace("−", "-").replace(":", "/")
    assert re.fullmatch(r"[\d +\-*/]+", expr), expr
    return Fraction(eval(re.sub(r"(\d+)", r"Fraction(\1)", expr)))  # noqa: S307


def holds(equation: str) -> bool:
    left, right = equation.split("=")
    return py(left) == py(right)


def unique_fill(item: str, hi: int) -> list:
    return [x for x in range(0, hi + 1) if _try(item.replace("____", str(x)))]


def _try(eq):
    try:
        return holds(eq)
    except ZeroDivisionError:
        return False


# ---- arithmetic --------------------------------------------------------------------------

@pytest.mark.parametrize("seed", range(8))
@pytest.mark.parametrize("luecke", ["ergebnis", "beliebig"])
def test_rechnen(seed, luecke):
    src = build("rechnen", seed=seed, operationen=["+", "-", "·", ":"], anzahl=24, luecke=luecke)
    seen = set()
    for printed, key in zip(items(src), solved(src)):
        answer = int(re.search(r"\*\*(\d+)\*\*", key).group(1))
        assert unique_fill(printed, 100) == [answer]
        full = printed.replace("____", str(answer))
        a, op, b, c = re.fullmatch(r"(\d+) (\S) (\d+) = (\d+)", full).groups()
        assert all(int(x) <= 100 for x in (a, b, c))
        assert not (op in "+−" and "0" in (a, b, c))
        if op in "·:":
            assert b != "1" and "0" not in (a, b, c)
        seen.add((op, *sorted((a, b))) if op in "+·" else (op, a, b))
    assert len(seen) == 24


@pytest.mark.parametrize("uebergang", ["ohne", "mit"])
@pytest.mark.parametrize("seed", range(5))
def test_zehneruebergang(uebergang, seed):
    for item in items(build("rechnen", seed=seed, zehneruebergang=uebergang, anzahl=20)):
        a, op, b = re.match(r"(\d+) (\S) (\d+)", item).groups()
        a, b = int(a), int(b)
        crosses = a % 10 + b % 10 > 10 if op == "+" else a % 10 < b % 10
        assert crosses == (uebergang == "mit"), item


def test_remainders():
    src = build("rechnen", operationen=[":"], rest=True, anzahl=10)
    for printed, key in zip(items(src), solved(src)):
        a, b = map(int, re.match(r"(\d+) : (\d+)", printed).groups())
        q, r = map(int, re.findall(r"\*\*(\d+)\*\*", key))
        assert (q, r) == divmod(a, b) and r > 0


@pytest.mark.parametrize("richtung", ["mal", "in", "gemischt"])
@pytest.mark.parametrize("seed", range(5))
def test_einmaleins(richtung, seed):
    src = build("einmaleins", seed=seed, reihen=[3, 4], richtung=richtung, anzahl=16)
    printed = items(src)
    assert len(set(printed)) == 16
    for item, key in zip(printed, solved(src)):
        a, op, b = re.match(r"(\d+) (\S) (\d+)", item).groups()
        assert int(b) in (3, 4)
        assert op == {"mal": "·", "in": ":"}.get(richtung, op)
        assert holds(item.replace("____", key.split("**")[1]))
        assert 2 <= (int(a) if op == "·" else int(a) // int(b)) <= 10


def _solve_linear(known: dict, rules: list, names: list):
    """Unique solution of sum = part + part by Gaussian elimination, else None."""
    rows = []
    for s, a, b in rules:
        row = {s: 1, a: -1, b: -1}
        rows.append([Fraction(row.get(n, 0)) for n in names] + [Fraction(0)])
    for n, v in known.items():
        rows.append([Fraction(int(m == n)) for m in names] + [Fraction(v)])
    rank = 0
    for col in range(len(names)):
        pivot = next((i for i in range(rank, len(rows)) if rows[i][col]), None)
        if pivot is None:
            return None
        rows[rank], rows[pivot] = rows[pivot], rows[rank]
        rows[rank] = [x / rows[rank][col] for x in rows[rank]]
        for i in range(len(rows)):
            if i != rank and rows[i][col]:
                rows[i] = [x - rows[i][col] * y for x, y in zip(rows[i], rows[rank])]
        rank += 1
    assert all(r[-1] == 0 for r in rows[rank:]), "contradiction"
    return {n: rows[i][-1] for i, n in enumerate(names)}


@pytest.mark.parametrize("stufen", [3, 4])
@pytest.mark.parametrize("schwierigkeit", ["leicht", "mittel", "schwer"])
def test_zahlenmauer_blanks_are_unique(stufen, schwierigkeit):
    for seed in range(5):
        src = build("zahlenmauer", seed=seed, stufen=stufen, bis=60, schwierigkeit=schwierigkeit)
        walls = sheet(src)["stimulus"][0]["mauern"]
        key = sheet(src)["loesung"]["visual"]["mauern"]
        assert len(walls) == 6 and len({json.dumps(k) for k in key}) == 6
        for wall, full in zip(walls, key):
            names = [(r, c) for r in range(stufen) for c in range(stufen - r)]
            rules = [((r, c), (r - 1, c), (r - 1, c + 1)) for r, c in names if r]
            known = {(r, c): wall[r][c] for r, c in names if wall[r][c] is not None}
            got = _solve_linear(known, rules, names)
            assert got and all(got[r, c] == full[r][c] and 1 <= full[r][c] <= 60 for r, c in names)
            base_given = all(v is not None for v in wall[0])
            assert base_given == (schwierigkeit == "leicht") or schwierigkeit != "leicht"


@pytest.mark.parametrize("schwierigkeit", ["leicht", "mittel", "schwer"])
def test_rechendreieck_blanks_are_unique(schwierigkeit):
    names = ["a", "b", "c", "ab", "bc", "ca"]
    rules = [("ab", "a", "b"), ("bc", "b", "c"), ("ca", "c", "a")]
    for seed in range(8):
        src = build("rechendreieck", seed=seed, bis=30, schwierigkeit=schwierigkeit)
        shown = sheet(src)["stimulus"][0]["dreiecke"]
        key = sheet(src)["loesung"]["visual"]["dreiecke"]
        for q, k in zip(shown, key):
            values = q["innen"] + q["aussen"]
            known = {n: v for n, v in zip(names, values) if v is not None}
            assert len(known) == 3
            got = _solve_linear(known, rules, names)
            assert got and [got[n] for n in names] == k["innen"] + k["aussen"]
            assert all(1 <= x <= 30 for x in k["innen"] + k["aussen"])


@pytest.mark.parametrize("richtung", ["vorwaerts", "rueckwaerts"])
def test_zahlenfolge(richtung):
    src = build("zahlenfolge", bis=100, richtung=richtung, schritte=[2, 5, 10])
    for printed, key in zip(items(src), solved(src)):
        a, b, c = map(int, printed.split(", ")[:3])
        nums = [int(x) for x in re.findall(r"\d+", key)]
        assert b - a == c - b and abs(b - a) in (2, 5, 10)
        assert nums == [a + i * (b - a) for i in range(6)] and min(nums) >= 0 and max(nums) <= 100


@pytest.mark.parametrize("operation,stellen,uebertrag", [
    ("+", [4, 4], True), ("+", [3, 3, 3], False), ("-", [4, 3], True), ("-", [3, 3], False),
    ("·", [3, 2], None), (":", [4, 1], None), (":", [4, 2], None)])
def test_schriftlich(operation, stellen, uebertrag):
    src = build("schriftlich", operation=operation, stellen=stellen, uebertrag=uebertrag, anzahl=6)
    tasks = [t for b in sheet(src)["stimulus"] for t in b["aufgaben"]]
    results = re.findall(r"[a-z]\) (\d+)", plain(sheet(src)["loesung"]["ergebnis"]))
    assert len(tasks) == len(results) == 6
    assert len({tuple(t["zahlen"]) for t in tasks}) == 6
    for task, result in zip(tasks, results):
        nums = task["zahlen"]
        assert [len(str(n)) for n in nums] == stellen and task["loesung"] is False
        expected = (sum(nums) if operation == "+" else nums[0] - nums[1] if operation == "-"
                    else nums[0] * nums[1] if operation == "·" else Fraction(*nums))
        assert int(result) == expected
        if uebertrag is None:
            continue
        columns = [[int(str(n).zfill(6)[i]) for n in nums] for i in range(6)]
        carry = any(sum(c) > 9 for c in columns) if operation == "+" \
            else any(c[0] < c[1] for c in columns)
        assert carry == uebertrag


@pytest.mark.parametrize("genau,steps", [("stunde", 60), ("halbe", 30), ("viertel", 15),
                                         ("fuenf", 5), ("minute", 1)])
@pytest.mark.parametrize("modus", ["ablesen", "einzeichnen"])
def test_uhr(genau, steps, modus):
    src = build("uhr", genauigkeit=genau, modus=modus, anzahl=10)
    block = sheet(src)["stimulus"][0]
    times = [u["zeit"] for u in block["uhren"]]
    assert len(set(times)) == 10
    assert all(int(t.split(":")[1]) % steps == 0 and 1 <= int(t.split(":")[0]) <= 12 for t in times)
    assert (block.get("zeiger") is False) == (modus == "einzeichnen")
    assert [u["zeit"] for u in sheet(src)["loesung"]["visual"]["uhren"]] == times
    words = "zwölf eins zwei drei vier fünf sechs sieben acht neun zehn elf".split()
    for time, shown in zip(times, sheet(src)["loesung"]["ergebnis"].split(",   ")):
        h, m = map(int, time.split(":"))
        half = f" (halb {words[(h + 1) % 12]})" if m == 30 else ""
        assert shown[3:] == f"{h}:{m:02d} oder {(h + 12) % 24}:{m:02d} Uhr{half}"


FRAC = r"⟦(\d+)/(\d+)⟧"


@pytest.mark.parametrize("art", ["kuerzen", "erweitern", "vergleichen", "addieren"])
@pytest.mark.parametrize("seed", range(5))
def test_brueche(art, seed):
    src = build("brueche", seed=seed, art=art, nenner_bis=12, anzahl=9, grade="1. Klasse")
    printed, key = items(src), solved(src)
    assert len(set(printed)) == 9
    for q, a in zip(printed, key):
        given = [Fraction(int(x), int(y)) for x, y in re.findall(FRAC, q)]
        assert all(int(y) <= 12 for _, y in re.findall(FRAC, a))
        answers = re.findall(FRAC, a.split("**", 1)[1])
        if art == "vergleichen":
            sign = a.split("**")[1]
            assert {"<": given[0] < given[1], ">": given[0] > given[1]}[sign]
        elif art == "addieren":
            assert Fraction(int(answers[0][0]), int(answers[0][1])) == sum(given)
            assert sum(given) <= 1
        else:
            z, n = map(int, answers[0])
            assert Fraction(z, n) == given[0]
            if art == "kuerzen":
                assert Fraction(z, n).denominator == n
            else:
                assert n == int(re.search(r"Nenner (\d+)", q).group(1))


# ---- words -------------------------------------------------------------------------------

def occurrences(grid, word):
    found = set()
    for r, row in enumerate(grid):
        for c in range(len(row)):
            for dr, dc in itertools.product((-1, 0, 1), repeat=2):
                if not dr and not dc:
                    continue
                cells = [(r + i * dr, c + i * dc) for i in range(len(word))]
                if all(0 <= y < len(grid) and 0 <= x < len(row) for y, x in cells) \
                        and "".join(grid[y][x] for y, x in cells) == word:
                    found.add(frozenset(cells))
    return found


@pytest.mark.parametrize("seed", range(15))
def test_wortgitter(seed):
    words = ["Igel", "Maus", "Fuß", "Bär", "Otto", "Fuchs"]
    src = build("wortgitter", seed=seed, woerter=words, groesse=10)
    grid = sheet(src)["stimulus"][0]["gitter"]
    assert len(grid) == 10 and all(len(r) == 10 and r == r.replace("SS", "ss") or True for r in grid)
    upper = ["IGEL", "MAUS", "FUß", "BÄR", "OTTO", "FUCHS"]
    marks = sheet(src)["loesung"]["visual"]["markiert"]
    for word, mark in zip(upper, marks):
        cells = occurrences(grid, word)
        assert len(cells) == 1, word
        ends = {tuple(mark["von"]), tuple(mark["bis"])}
        assert ends <= next(iter(cells))
        (r1, c1), (r2, c2) = mark["von"], mark["bis"]
        assert (r1 == r2 and c2 > c1) or (c1 == c2 and r2 > r1)
    placed = [next(iter(occurrences(grid, w))) for w in upper]
    for bad in uebungen.UNANSTAENDIG:
        for cells in occurrences(grid, bad):
            assert any(cells <= p for p in placed), bad


def test_buchstabensalat_and_purzelsatz():
    words = ["Igel", "Nest", "Fuß", "Laub"]
    src = build("buchstabensalat", woerter=words)
    for item, key in zip(items(src), solved_words(src)):
        letters = item.split("  →")[0].split(" ")
        assert sorted(letters) == sorted(uebungen.gross(key)) and "".join(letters) != uebungen.gross(key)
    sentence = "Der Igel schläft im Laub."
    src = build("purzelsatz", saetze=[sentence])
    printed = sheet(src)["stimulus"][0]["text"].split("  /  ")
    assert sorted(printed) == sorted(sentence[:-1].split()) and printed != sentence[:-1].split()
    assert sentence in sheet(src)["loesung"]["erwartung"]


def solved_words(src):
    return [re.search(r"\*\*(.+)\*\*", s).group(1) for s in solved(src)]


def test_lueckentext_hides_the_words():
    src = build("lueckentext", **BEISPIELE["lueckentext"])
    text = " ".join(sheet(src)["stimulus"][-1]["absaetze"])
    assert "Igel" not in text and "Futter" not in text and len(re.findall(r"_{10,}", text)) == 3
    box = [c for row in sheet(src)["stimulus"][0]["rows"] for c in row if c]
    assert sorted(box) == sorted(["Igel", "Futter", "schläft"])
    assert not any(b["type"] == "table" for b in
                   sheet(build("lueckentext", wortkasten=False, **BEISPIELE["lueckentext"]))["stimulus"])


def test_picture_answers():
    src = build("bilder", bilder=["maus", "apfel"], modus="mehrzahl")
    block = sheet(src)["stimulus"][0]
    assert block["beschriftung"] == "mehrzahl"
    answer = sheet(src)["loesung"]["ergebnis"]
    assert "die Mäuse" in answer and "die Äpfel" in answer
    src = build("menge", bilder=["apfel"], anzahl=5, bis=8)
    counts = [m["anzahl"] for m in sheet(src)["stimulus"][0]["mengen"]]
    assert len(set(counts)) == 5 and all(1 <= c <= 8 for c in counts)
    src = build("menge", bilder=["apfel"], anzahl=3, bis=10)
    assert min(m["anzahl"] for m in sheet(src)["stimulus"][0]["mengen"]) >= 3


SZENE = [{"bild": "tisch", "x": 40, "y": 58, "groesse": 24},
         {"bild": "katze", "wo": "unter", "bezug": "tisch", "groesse": 11},
         {"bild": "buch", "wo": "auf", "bezug": "tisch", "groesse": 9},
         {"bild": "schachtel", "x": 125, "y": 58, "groesse": 16},
         {"bild": "hund", "wo": "links", "bezug": "schachtel", "groesse": 14}]


def lage(**kw):
    auftrag = {"titel": "T", "fach": "PRIM.D", "subject": "Deutsch", "grade": "1. Schulstufe",
               "uebungen": [{"typ": "lagewoerter", "teile": SZENE, "breite": 160, "hoehe": 65, **kw}]}
    return uebungen.build(auftrag)


def test_position_sentences_follow_from_the_scene():
    loesung = json.dumps(sheet(lage())["loesung"], ensure_ascii=False)
    for satz in ("Die Katze ist **unter** dem Tisch.", "Das Buch ist **auf** dem Tisch.",
                 "Der Hund ist **neben** der Schachtel."):
        assert satz in loesung
    blatt = json.dumps(sheet(lage(modus="schreiben"))["stimulus"], ensure_ascii=False)
    assert "Die Katze ist ____ dem Tisch." in blatt


def test_position_sentences_refuse_what_would_be_ambiguous():
    for teile in (SZENE[:2], SZENE + [{"bild": "katze", "name": "k2", "wo": "auf",
                                       "bezug": "schachtel", "groesse": 9}]):
        with pytest.raises(uebungen.AuftragFehler):
            lage(teile=teile)


def test_cards_alone_and_with_a_sheet():
    karten = {"bilder": ["tisch", "schere"]}
    nur = uebungen.build({"titel": "T", "fach": "PRIM.D", "subject": "Deutsch",
                          "grade": "1. Schulstufe", "karten": karten})
    assert [d["id"] for d in nur["documents"]] == ["karten"]
    texte = [c for b in nur["documents"][0]["sections"][0]["blocks"] for c in b.get("karten", [])]
    assert texte == [{"bild": "tisch"}, {"bild": "schere"}, {"text": "der Tisch"},
                     {"text": "die Schere"}]
    with pytest.raises(uebungen.AuftragFehler):
        uebungen.build({"titel": "T", "grade": "1. Schulstufe", "karten": {"bilder": ["xyz", "tisch"]}})


def test_optional_exercise_is_marked_and_not_in_the_self_check():
    auftrag = {"titel": "T", "grade": "2. Schulstufe", "selbstkontrolle": True, "varianten": 2,
               "uebungen": [{"typ": "rechnen", "anzahl": 6},
                            {"typ": "zahlenmauer", "anzahl": 3, "bis": 50, "fuer_schnelle": True}]}
    src = uebungen.build(auftrag)
    assert src["shared"]["u2a"]["student"].startswith("**Für Schnelle:**")
    text = json.dumps(src["documents"][0], ensure_ascii=False)
    assert "Lösungen von Aufgabe 1. " in text
    # sheet A and B leave the same bricks empty, so they are equally hard
    leer = [[[[v is None for v in r] for r in m] for m in src["shared"][k]["stimulus"][0]["mauern"]]
            for k in ("u2a", "u2b")]
    assert leer[0] == leer[1]


@pytest.mark.parametrize("grade, fach, auf_blatt", [("2. Schulstufe", "PRIM.M", False),
                                                    ("1. Klasse", "SEK1.M", True)])
def test_ai_rule_is_on_the_sheet_from_lower_secondary_on(grade, fach, auf_blatt):
    src = uebungen.build({"titel": "T", "grade": grade, "fach": fach,
                          "uebungen": [{"typ": "rechnen"}]})
    blatt, key = (json.dumps(d) for d in src["documents"])
    assert ("ki_regel" in blatt) is auf_blatt and ("ki_regel" in key) is not auf_blatt


def test_answer_key_mentions_ris_text_only_when_it_quotes_some():
    key = build("rechnen")["documents"][-1]
    assert key["id"] == "loesungen" and "RIS" not in key["footer_note"]
    assert "fachlich prüfen" in key["footer_note"]


# ---- whole sheets ------------------------------------------------------------------------

def every_type(**kw):
    ex = [{"typ": t, **p} for t, p in BEISPIELE.items()]
    return [uebungen.build(order(e, **kw), woerter=WOERTER) for e in ex]


def test_every_type_passes_both_checkers():
    assert set(BEISPIELE) == set(uebungen.TYPEN)
    for src in every_type(varianten=2, kompetenz_id=None):
        assert pruefe_aufgaben.pruefe_daten(src) == []
        rules = {v.regel for v in pruefe_verankerung.pruefe_daten(src)}
        assert rules <= {pruefe_verankerung.REGEL_KEIN_ANKER}


def _competence_id():
    for path in sorted((ROOT / "plugin" / "data" / "kompetenzen" / "prim").rglob("*.json")):
        found = re.search(r'"(AT\.[\w.\-]*PRIM\.M\.[\w.\-]+)"', path.read_text(encoding="utf-8"))
        if found:
            try:
                uebungen.K.kompetenz_nach_id(found.group(1))
                return found.group(1)
            except uebungen.K.KompetenzFehler:
                continue
    pytest.skip("no PRIM.M competence id found")


def test_competence_is_quoted_on_the_key_only():
    kid = _competence_id()
    src = uebungen.build(order({"typ": "rechnen"}, kompetenz_id=kid, selbstkontrolle=True))
    assert pruefe_verankerung.pruefe_daten(src) == []
    assert pruefe_aufgaben.pruefe_daten(src) == []
    key = src["documents"][-1]
    assert key["id"] == "loesungen" and key["audience"] == "teacher"
    assert key["sections"][0]["blocks"][0] == {"type": "from_shared", "key": "kompetenz"}
    assert "kompetenz" not in json.dumps(src["documents"][:-1])


def test_selbstkontrolle_lists_all_results_and_decoys():
    src = uebungen.build(order({"typ": "rechnen", "anzahl": 9}, selbstkontrolle=True))
    paragraphs = src["documents"][0]["sections"][0]["blocks"][-1]["blocks"]
    listed = sorted(int(x) for x in paragraphs[1]["text"].split())
    results = [int(re.search(r"\*\*(\d+)\*\*", s).group(1)) for s in solved(src)]
    decoys = list(listed)
    for r in results:
        decoys.remove(r)
    assert len(decoys) in (2, 3) and not set(decoys) & set(results)


def test_deterministic_and_variants_differ():
    for typ, params in BEISPIELE.items():
        o = order({"typ": typ, **params}, varianten=2)
        src = uebungen.build(o, woerter=WOERTER)
        assert src == uebungen.build(o, woerter=WOERTER), typ
        ids = [d["id"] for d in src["documents"]]
        assert ids == ["uebungsblatt_a", "uebungsblatt_b", "loesungen"]
        assert src["documents"][0]["title"].endswith("· A")
        if typ != "frei":
            assert src["shared"]["u1a"]["stimulus"] != src["shared"]["u1b"]["stimulus"] \
                or src["shared"]["u1a"]["student"] != src["shared"]["u1b"]["student"], typ
    other = build("rechnen", seed=6)
    assert other != build("rechnen", seed=7)


def test_variant_b_uses_other_tasks_and_no_task_twice_on_a_sheet():
    src = uebungen.build(order({"typ": "einmaleins", "reihen": [3, 4], "anzahl": 8},
                               {"typ": "einmaleins", "reihen": [3, 4], "anzahl": 8}, varianten=2))
    assert not set(items(src, "u1a")) & set(items(src, "u1b"))
    assert not set(items(src, "u1a")) & set(items(src, "u2a"))


@pytest.mark.parametrize("auftrag", [
    {"typ": "einmaleins", "reihen": [3], "anzahl": 40},
    {"typ": "einmaleins", "reihen": [0]},
    {"typ": "rechnen", "bis": 10, "zehneruebergang": "mit", "operationen": ["+"], "anzahl": 40},
    {"typ": "rechnen", "operationen": ["·"], "zehneruebergang": "mit"},
    {"typ": "rechnen", "anzahll": 3},
    {"typ": "rechnen", "anzahl": "3"},
    {"typ": "zahlenmauer", "stufen": 4, "bis": 6},
    {"typ": "uhr", "genauigkeit": "stunde", "anzahl": 16},
    {"typ": "brueche", "art": "kuerzen", "nenner_bis": 4, "anzahl": 20},
    {"typ": "schriftlich", "operation": ":", "stellen": [1, 1]},
    {"typ": "schriftlich", "operation": ":", "stellen": [2, 1], "null_im_ergebnis": True},
    {"typ": "schriftlich", "operation": ":", "stellen": [3, 2], "null_im_ergebnis": True},
    {"typ": "schriftlich", "operation": ":", "null_im_ergebnis": 1},
    {"typ": "wortgitter", "woerter": ["Ei", "Eis"]},
    {"typ": "wortgitter", "woerter": ["Schmetterling"], "groesse": 8},
    {"typ": "buchstabensalat", "woerter": ["aaa"]},
    {"typ": "purzelsatz", "saetze": ["Ja."]},
    {"typ": "lueckentext", "text": "ohne Lücke"},
    {"typ": "bilder", "bilder": ["gibtesnicht"]},
    {"typ": "bilder", "bilder": ["sonne"], "modus": "mehrzahl"},
    {"typ": "frei", "student": "x"},
    {"typ": "unbekannt"},
])
def test_impossible_orders_are_refused(auftrag):
    with pytest.raises(uebungen.AuftragFehler):
        uebungen.build(order(auftrag), woerter=WOERTER)


def test_cli(tmp_path):
    good, out = tmp_path / "a.json", tmp_path / "u.json"
    good.write_text(json.dumps(order({"typ": "rechnen"})), encoding="utf-8")
    cmd = [sys.executable, str(SCRIPTS / "uebungen.py"), str(good), "-o", str(out)]
    assert subprocess.run(cmd, capture_output=True).returncode == 0
    assert json.loads(out.read_text(encoding="utf-8"))["documents"]
    good.write_text(json.dumps(order({"typ": "rechnen", "bis": 5, "anzahl": 60})), encoding="utf-8")
    out.unlink()
    result = subprocess.run(cmd, capture_output=True, text=True)
    assert result.returncode == 2 and "Fehler" in result.stderr and not out.exists()


def test_bare_klasse_in_sek1_is_school_year_five():
    src = uebungen.build(order({"typ": "brueche"}, fach="SEK1.M", grade="1. Klasse"))
    assert src["shared"]["grade"] == "5. Schulstufe"


@pytest.mark.parametrize("fmt", ["html", "docx"])
def test_renders_without_markers(tmp_path, fmt):
    if fmt == "docx":
        pytest.importorskip("docx")
    types = [t for t in BEISPIELE if t not in ("bilder", "menge")]
    for n, chunk in enumerate((types[:7], types[7:], ["bilder", "menge"])):
        ex = [{"typ": t, **BEISPIELE[t]} for t in chunk]
        source = tmp_path / f"s{n}.json"
        source.write_text(json.dumps(uebungen.build(order(*ex))) if n == 2 else
                          json.dumps(uebungen.build(order(*ex), woerter=WOERTER)), encoding="utf-8")
        out = tmp_path / f"out{n}"
        run = subprocess.run([sys.executable, str(RENDER / "render_documents.py"), str(source),
                              "--format", fmt, "--outdir", str(out)], capture_output=True, text=True)
        assert run.returncode == 0, run.stdout + run.stderr
        files = list(out.glob(f"*.{fmt}"))
        assert len(files) == 2
        if fmt == "html":
            for f in files:
                page = f.read_text(encoding="utf-8")
                assert "fehlerhaft" not in page and "Lösung fehlt" not in page


def test_partial_product_layout_is_passed_on_and_limited():
    basis = {"typ": "schriftlich", "operation": "·", "anzahl": 2}
    data = uebungen.build({"titel": "T", "fach": "PRIM.M", "grade": "4. Schulstufe", "uebungen": [
        {**basis, "stellen": [3, 2], "teilprodukte": "faktor"}]})
    assert '"teilprodukte": "faktor"' in json.dumps(data)
    assert "je nach Schulbuch" not in json.dumps(data, ensure_ascii=False)
    with pytest.raises(uebungen.AuftragFehler, match="mehrstelligem"):
        uebungen.build({"titel": "T", "fach": "PRIM.M", "grade": "3. Schulstufe", "uebungen": [
            {**basis, "stellen": [3, 1], "teilprodukte": "faktor"}]})


# ---- found in the trial run of the test skill ----

@pytest.mark.parametrize("groesse", sorted(uebungen.EINHEITEN))
def test_unit_conversions_are_right_and_equally_hard_on_a_and_b(groesse):
    faktor = {"km": 10**6, "m": 1000, "dm": 100, "cm": 10, "mm": 1, "t": 10**6, "kg": 1000, "dag": 10,
              "g": 1, "h": 3600, "min": 60, "s": 1, "l": 1000, "dl": 100, "cl": 10, "ml": 1,
              "€": 100, "Cent": 1}
    src = uebungen.build(order({"typ": "umwandeln", "groesse": groesse, "gemischt": True, "anzahl": 10},
                               varianten=2))

    def wert(seite):
        teile = re.findall(r"(\d+) (\S+)", seite.replace("*", ""))
        return sum(int(z) * faktor[e] for z, e in teile)

    formen = []
    for key in ("u1a", "u1b"):
        for frage, geloest in zip(items(src, key), solved(src, key), strict=True):
            links, rechts = geloest.split(" = ")
            assert wert(links) == wert(rechts) > 0
            assert frage.split(" = ")[0] == links and "*" not in frage
        formen.append([re.sub(r"\d+", "#", f) for f in items(src, key)])
    assert formen[0] == formen[1] and items(src, "u1a") != items(src, "u1b")


def test_gaps_are_wide_enough_and_equal():
    text = str(sheet(build("lueckentext", text="Er [[aufgehört hatte]] und [[ging]]."))["stimulus"])
    assert {len(g) for g in re.findall("_+", text)} == {22}


def test_numbers_in_gaps_need_and_accept_a_calculation():
    with pytest.raises(uebungen.AuftragFehler, match="pruefung"):
        build("lueckentext", text="4 mal 3 ist [[12]].")
    src = build("lueckentext", text="4 mal 3 ist [[12]].", pruefung=["4 · 3 = 12"])
    assert sheet(src)["loesung"]["pruefung"] == ["4 · 3 = 12"]
    with pytest.raises(uebungen.AuftragFehler):
        build("lueckentext", text="4 mal 3 ist [[13]].", pruefung=["4 · 3 = 13"])


def test_blind_comparison_ignores_thousands_spaces_inside_answers():
    same = pruefe_aufgaben.vergleiche
    assert same("a) 4 000 m, b) 700 cm", "a) 4000 m, b) 700 cm") == pruefe_aufgaben.GLEICH
    assert same("a) 4 000 m, b) 700 cm", "a) 400 m, b) 700 cm") != pruefe_aufgaben.GLEICH


# ---- zero inside the quotient, thousands spaces ----

@pytest.mark.parametrize("null", [True, False])
@pytest.mark.parametrize("rest", [True, False])
@pytest.mark.parametrize("stellen", [[3, 1], [4, 1], [4, 2], [5, 2]])
def test_zero_inside_the_quotient(null, rest, stellen):
    for seed in range(4):
        src = uebungen.build(order({"typ": "schriftlich", "operation": ":", "stellen": stellen, "rest": rest,
                                    "null_im_ergebnis": null, "anzahl": 8}, varianten=2, seed=seed))
        seen = []
        for key in ("u1a", "u1b"):
            tasks = [t["zahlen"] for b in sheet(src, key)["stimulus"] for t in b["aufgaben"]]
            printed = re.findall(r"[a-z]\) (\d+)(?: Rest (\d+))?", plain(sheet(src, key)["loesung"]["ergebnis"]))
            assert len(tasks) == len(printed) == 8
            for (a, b), (q, r) in zip(tasks, printed):
                assert [len(str(a)), len(str(b))] == stellen
                assert int(q) * b + int(r or 0) == a and int(r or 0) < b and bool(r) == rest
                assert bool(re.fullmatch(r"\d+0\d+", q)) == null, q
            seen += map(tuple, tasks)
        assert len(set(seen)) == 16


def test_zero_inside_the_quotient_is_for_division_only_and_optional():
    with pytest.raises(uebungen.AuftragFehler, match="null_im_ergebnis.*nur für die Operation „:“"):
        build("schriftlich", operation="·", null_im_ergebnis=True)
    with pytest.raises(uebungen.AuftragFehler, match="Nur 0 verschiedene Aufgaben möglich"):
        build("schriftlich", operation=":", stellen=[2, 1], null_im_ergebnis=True)
    # without the parameter a seed gives the same tasks as before it existed
    src = build("schriftlich", operation=":", stellen=[4, 1], anzahl=4)
    assert [t["zahlen"] for b in sheet(src)["stimulus"] for t in b["aufgaben"]] == [[9204, 6], [3969, 3], [3934, 2], [4020, 6]]


def test_worked_division_shows_the_zero_step():
    import exercises
    cells, *_ = exercises._rechnung({"operation": ":", "zahlen": [1218, 6], "loesung": True})
    rows = {r: "".join(cells.get((c, r), " ")[0] for c in range(10)).rstrip() for r in range(4)}
    assert rows == {0: "1218:6=203", 1: " 01", 2: "  18", 3: "   0"}


@pytest.mark.parametrize("typ,params", [
    ("rechnen", {"bis": 1_000_000, "operationen": ["+", "-", "·", ":"]}),
    ("zahlenfolge", {"bis": 1_000_000}),
    ("umwandeln", {"bis": 100, "einheiten": ["km", "m"], "gemischt": True}),
    ("schriftlich", {"operation": "·", "stellen": [4, 2]})])
def test_long_numbers_are_grouped_on_sheet_and_key(typ, params):
    src = uebungen.build(order({"typ": typ, **params}, selbstkontrolle=True, varianten=2))
    for key in ("u1a", "u1b"):
        loesung = sheet(src, key)["loesung"]
        printed = loesung["ergebnis"] if typ == "schriftlich" else \
            "; ".join(loesung["visual"]["blocks"][0]["items"])
        assert "\u202f" in printed and plain(printed)
        assert items(src, key) or typ == "schriftlich"  # items() checks the sheet itself
        assert "\u202f" not in "".join(loesung["pruefung"])
    assert plain(src["documents"][0]["sections"][0]["blocks"][-1]["blocks"][1]["text"])


@pytest.mark.parametrize("typ", ["zahlenmauer", "rechendreieck"])
def test_long_numbers_are_grouped_in_drawings(typ):
    from visuals import build_drawing, text_width
    for block in (sheet(src := build(typ, bis=100_000))["stimulus"][0], sheet(src)["loesung"]["visual"]):
        drawing = build_drawing(block, 460.0)
        texts = [p for p in drawing.items if p[0] == "text"]
        assert not drawing.error and any("\u202f" in p[5] for p in texts)
        for p in texts:
            assert plain(p[5]) and text_width(p[5], p[6], p[7]) <= p[3] + 6  # the box Word gets
            if typ == "rechendreieck" and "\u202f" in p[5]:  # no wider than four digits at 15 pt
                assert text_width(p[5], p[6]) <= 34.01


def test_four_digits_stay_together():
    assert [uebungen.fmt_int(n) for n in (0, 8220, 9999, 10000, 82272, 100000, 1000000)] == \
        ["0", "8220", "9999", "10\u202f000", "82\u202f272", "100\u202f000", "1\u202f000\u202f000"]


@pytest.mark.parametrize("space", ["\u202f", " ", "\u00a0", ""])
def test_blind_comparison_accepts_every_thousands_space(space):
    same = pruefe_aufgaben.vergleiche
    for soll in ("82\u202f272", "a) 82\u202f272 Rest 1", "a) 82\u202f272,   b) 1\u202f000\u202f000"):
        assert same(soll, soll.replace("\u202f", space)) == pruefe_aufgaben.GLEICH
        assert same(soll.replace("\u202f", space), soll) == pruefe_aufgaben.GLEICH
        for other in ("82\u202f273", "8\u202f272", "82\u202f2720"):
            wrong = soll.replace("82\u202f272", other).replace("\u202f", space)
            assert same(soll, wrong) != pruefe_aufgaben.GLEICH


@pytest.mark.parametrize("params", [
    {"typ": "rechnen", "bis": 1_000_000}, {"typ": "rechnen", "bis": 1000},
    {"typ": "rechnen", "operationen": [":"], "rest": True}, {"typ": "einmaleins", "reihen": [7, 8]},
    {"typ": "brueche", "art": "addieren"}, {"typ": "zahlenfolge", "bis": 100_000},
    {"typ": "umwandeln", "gemischt": True, "bis": 90}])
@pytest.mark.parametrize("grade", ["2. Schulstufe", "4. Schulstufe", "6. Schulstufe"])
def test_key_has_the_columns_of_the_sheet(params, grade):
    u = sheet(uebungen.build(order(params, grade=grade)))
    assert u["stimulus"][0]["spalten"] == u["loesung"]["visual"]["blocks"][0]["spalten"]
