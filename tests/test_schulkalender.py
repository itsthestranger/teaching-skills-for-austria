"""School calendar: dates follow the law of each state, and nothing uncertain is passed off as certain."""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "plugin/scripts/schulkalender.py"
sys.path.insert(0, str(SCRIPT.parent))
import schulkalender as sk  # noqa: E402
from uebungen import AuftragFehler  # noqa: E402

ARTEN = ("vs", "ms", "ahs")
ALLE = [(l, a) for l in sk.LAENDER for a in ARTEN]
JAHRE = range(sk.ERSTES_JAHR, sk.LETZTES_JAHR + 1)


def sj(jahr: int) -> str:
    return f"{jahr}/{(jahr + 1) % 100}"


def schultage(k: dict) -> list[str]:
    return [t for w in k["wochen"] for t in w["schultage"]]


def ferien(k: dict, name: str) -> dict:
    return next(f for f in k["ferien"] if f["name"].startswith(name))


# start, Monday of the semester break, first day of the summer holidays; read from the law and
# the three decrees, independently of the program
F, S1, S2, S3 = "2026-09-07", "2027-02-01", "2027-02-08", "2027-02-15"
TABELLE = {
    "2026/27": {"N": (F, S1, "2027-07-03"), "W": (F, S1, "2027-07-03"), "B": (F, S2, "2027-07-03"),
                "K": ("2026-09-14", S2, "2027-07-10"), "S": ("2026-09-14", S3, "2027-07-10"),
                "T": ("2026-09-14", S3, "2027-07-10"), "V": ("2026-09-14", S3, "2027-07-10"),
                "O": ("2026-09-14", S3, "2027-07-10"), "St": ("2026-09-14", S3, "2027-07-10")},
    "2027/28": {"N": ("2027-09-06", "2028-02-07", "2028-07-01"), "W": ("2027-09-06", "2028-02-07", "2028-07-01"),
                "B": ("2027-09-06", "2028-02-14", "2028-07-01"),
                **{l: ("2027-09-13", "2028-02-14", "2028-07-08") for l in "KSTV"},
                **{l: ("2027-09-13", "2028-02-21", "2028-07-08") for l in ("O", "St")}},
}
#: days off that apply in one state only, where they fall on a weekday outside holidays
LANDESTAGE = {
    "2026/27": {"B": ["2026-11-11"], "K": ["2027-03-19"], "O": ["2027-05-04"], "S": ["2026-09-24"],
                "St": ["2027-03-19"], "T": ["2027-03-19"], "V": ["2027-03-19"], "N": [], "W": []},
    "2027/28": {"B": ["2027-11-11"], "O": ["2028-05-04"], "S": ["2027-09-24"], "N": ["2027-11-15"],
                "W": ["2027-11-15"], "K": [], "St": [], "T": [], "V": []},
}


@pytest.mark.parametrize("jahr", TABELLE)
@pytest.mark.parametrize("land,art", ALLE)
def test_key_dates_of_every_state(jahr, land, art):
    k = sk.kalender(land, jahr, art)
    beginn, sem, sommer = TABELLE[jahr][land]
    assert k["beginn"] == k["ab"] == beginn
    assert ferien(k, "Semesterferien")["von"] == sem
    assert ferien(k, "Hauptferien")["von"] == sommer
    assert k["ende"] == (date.fromisoformat(sommer) - timedelta(1)).isoformat()
    assert k["semester2"] == (date.fromisoformat(sem) + timedelta(7)).isoformat()


@pytest.mark.parametrize("jahr", LANDESTAGE)
@pytest.mark.parametrize("land,art", ALLE)
def test_state_days(jahr, land, art):
    tage = set(schultage(sk.kalender(land, jahr, art)))
    assert not tage & set(LANDESTAGE[jahr][land])
    # and nobody else gets them
    fremde = {t for l, ts in LANDESTAGE[jahr].items() for t in ts} - set(LANDESTAGE[jahr][land])
    assert fremde <= tage


@pytest.mark.parametrize("jahr,von_bis", [
    ("2026/27", {"Herbst": ("2026-10-26", "2026-11-02"), "Weihnacht": ("2026-12-24", "2027-01-06"),
                 "Oster": ("2027-03-20", "2027-03-29"), "Pfingst": ("2027-05-15", "2027-05-17")}),
    ("2027/28", {"Herbst": ("2027-10-26", "2027-11-02"), "Weihnacht": ("2027-12-24", "2028-01-06"),
                 "Oster": ("2028-04-08", "2028-04-17"), "Pfingst": ("2028-06-03", "2028-06-05")})])
def test_holidays_shared_by_all_states(jahr, von_bis):
    k = sk.kalender("W", jahr, "ahs")
    for name, (von, bis) in von_bis.items():
        assert (ferien(k, name)["von"], ferien(k, name)["bis"]) == (von, bis)


@pytest.mark.parametrize("jahr,feste", [("2026/27", ["2026-12-08", "2027-05-06", "2027-05-27"]),
                                        ("2027/28", ["2027-12-08", "2028-05-01", "2028-05-25", "2028-06-15"])])
def test_public_holidays_are_named(jahr, feste):
    k = sk.kalender("NÖ", jahr, "ms")
    frei = {f["datum"]: f["name"] for w in k["wochen"] for f in w["frei"]}
    assert set(feste) <= set(frei) and all(frei.values())


def test_easter():
    # official dates spread over the possible range
    for tag in ("2024-03-31", "2025-04-20", "2027-03-28", "2028-04-16", "2035-03-25", "2038-04-25"):
        assert sk.ostersonntag(int(tag[:4])).isoformat() == tag


@pytest.mark.parametrize("land,art", ALLE)
def test_invariants_over_many_years(land, art):
    for jahr in JAHRE:
        k = sk.kalender(land, sj(jahr), art)
        tage, wochen = schultage(k), k["wochen"]
        assert 170 <= len(tage) <= 190 and tage == sorted(set(tage))
        assert all(date.fromisoformat(t).weekday() < 5 for t in tage)
        assert [w["nr"] for w in wochen] == list(range(1, len(wochen) + 1))
        for w in wochen:
            ganze = [(date.fromisoformat(w["montag"]) + timedelta(i)).isoformat() for i in range(5)]
            assert sorted(w["schultage"] + [f["datum"] for f in w["frei"]]) == ganze
            assert w["semester"] == (1 if w["montag"] < k["semester2"] else 2)
        assert not any(f["von"] <= t <= f["bis"] for f in k["ferien"] for t in tage)
        assert [f["von"] for f in k["ferien"]] == sorted(f["von"] for f in k["ferien"])
        naechstes = ferien(k, "Hauptferien")["bis"]
        assert (date.fromisoformat(naechstes) + timedelta(1)).weekday() == 0
        assert k["hinweise"][-1].endswith("mit dem Kalender der Schule vergleichen.")


def test_known_decrees():
    for land in "STV":
        for art in sk.SCHULARTEN:
            k = sk.kalender(land, "2026/27", art)
            offen = land == "T" and art != "ahs"  # no decree found, only the published holiday calendar
            assert ferien(k, "Semesterferien") == {
                "name": "Semesterferien" + " (Termin nicht bestätigt)" * offen, "von": "2027-02-15", "bis": "2027-02-20",
                "grundlage": "verordnung"}
            hinweise = [h for h in k["hinweise"] if "Semesterferien" in h]
            assert len(hinweise) == offen
            assert not offen or all(t in hinweise[0] for t in ("15. 2. 2027", "8. 2. 2027", "Ferienkalender"))
        # a teacher who knows the date settles it
        klar = sk.kalender(land, "2026/27", "vs", semesterferien="2027-02-08")
        assert ferien(klar, "Semesterferien") == {"name": "Semesterferien", "von": "2027-02-08", "bis": "2027-02-13",
                                                  "grundlage": "lehrkraft"}
        assert not any("Semesterferien" in h for h in klar["hinweise"])


def test_state_differences_for_compulsory_schools():
    # Styria: two Fridays, not for the AHS
    vs, ahs = (set(schultage(sk.kalender("St", "2026/27", a))) for a in ("vs", "ahs"))
    assert ahs - vs == {"2027-05-07", "2027-05-28"} and not vs - ahs
    # Vorarlberg: 7 January when it is a Friday
    assert "2028-01-07" not in schultage(sk.kalender("V", "2027/28", "ms"))
    assert "2028-01-07" in schultage(sk.kalender("V", "2027/28", "ahs"))
    assert "2028-01-07" in schultage(sk.kalender("T", "2027/28", "ms"))
    # 23 December when it is a Monday: free, except in Upper Austria's compulsory schools
    assert date(2030, 12, 23).weekday() == 0
    for land, art in ALLE:
        assert ("2030-12-23" in schultage(sk.kalender(land, "2030/31", art))) == (land == "O" and art != "ahs")


@pytest.mark.parametrize("jahr,ahs,pflicht", [("2026/27", 3, 2), ("2027/28", 4, 3), ("2031/32", 2, 1)])
def test_days_a_school_may_declare_free(jahr, ahs, pflicht):
    for art, n in (("ahs", ahs), ("vs", pflicht), ("ms", pflicht)):
        assert any(f"höchstens {n} Tag" in h for h in sk.kalender("W", jahr, art)["hinweise"])


def test_teacher_days_and_later_start():
    k = sk.kalender("W", "2026/27", "ms", ab="2027-01-13", frei=[
        {"von": "2026-12-07", "name": "Schulautonom"}, {"von": "2027-06-14", "bis": "2027-06-18", "name": "Projektwoche"},
        {"von": "2027-04-01", "name": "Brückentag"}])
    voll = sk.kalender("W", "2026/27", "ms")
    assert k["beginn"] == voll["beginn"] and k["ab"] == schultage(k)[0] == "2027-01-13"
    assert k["semester2"] == voll["semester2"]
    # week numbers stay those of the school year
    assert k["wochen"][0]["nr"] == next(w["nr"] for w in voll["wochen"] if w["montag"] == "2027-01-11")
    assert k["wochen"][0]["schultage"] == ["2027-01-13", "2027-01-14", "2027-01-15"]
    assert k["wochen"][0]["frei"] == []
    # a week that is free as a whole disappears, the holiday list keeps it
    assert "2027-06-14" not in [w["montag"] for w in k["wochen"]]
    assert {"name": "Projektwoche", "von": "2027-06-14", "bis": "2027-06-18", "grundlage": "lehrkraft"} in k["ferien"]
    assert "2027-04-01" not in schultage(k)
    assert not any(f["bis"] < "2027-01-13" for f in k["ferien"])


def test_free_day_without_effect_is_reported():
    k = sk.kalender("W", "2026/27", "ms", frei=[{"von": "2026-12-28", "name": "Zeugnis"}])
    assert any("Zeugnis" in h and "ändert nichts" in h for h in k["hinweise"])


def test_far_semester_break_is_questioned():
    k = sk.kalender("W", "2026/27", "ms", semesterferien="2027-02-15")
    assert any("mehr als eine Woche" in h for h in k["hinweise"])


@pytest.mark.parametrize("land", ["nö", "NOE", "Niederösterreich", " n "])
def test_names_of_states(land):
    assert sk.kalender(land, "2026/2027", "Mittelschule")["land"] == "N"


def test_salzburg_is_not_styria():
    assert (sk.land_code("S"), sk.land_code("St"), sk.land_code("Stmk."), sk.land_code("OÖ")) == ("S", "St", "St", "O")


@pytest.mark.parametrize("args,kw,grund", [
    (("Bayern", "2026/27", "vs"), {}, "Bundesland"),
    (("W", "2026/28", "vs"), {}, "2026/27"),
    (("W", "2026", "vs"), {}, "2026/27"),
    (("W", "2025/26", "vs"), {}, "Berechnet werden"),
    (("W", "2026/27", "bhs"), {}, "Schulart"),
    (("W", "2026/27", "vs"), {"semesterferien": "2027-02-02"}, "Montag"),
    (("W", "2026/27", "vs"), {"semesterferien": "2026-02-02"}, "passen nicht"),
    (("W", "2026/27", "vs"), {"semesterferien": "1.2.2027"}, "Jahr-Monat-Tag"),
    (("W", "2026/27", "vs"), {"ab": "2027-07-05"}, "nicht im Unterrichtsjahr"),
    (("W", "2026/27", "vs"), {"ab": "2027-02-30"}, "gibt es nicht"),
    (("W", "2026/27", "vs"), {"frei": [{"von": "2027-08-02", "name": "X"}]}, "nicht im Unterrichtsjahr"),
    (("W", "2026/27", "vs"), {"frei": [{"von": "2027-03-03", "bis": "2027-03-01", "name": "X"}]}, "vor dem Beginn"),
    (("W", "2026/27", "vs"), {"frei": ["2027-03-03"]}, "braucht"),
    (("W", "2026/27", "vs"), {"frei": [{"von": "2026-09-07", "bis": "2027-07-02", "name": "X"}]}, "keinen Schultag"),
])
def test_bad_input_is_refused_with_a_reason(args, kw, grund):
    with pytest.raises(AuftragFehler, match=grund):
        sk.kalender(*args, **kw)


def test_command_line():
    def lauf(*a):
        return subprocess.run([sys.executable, str(SCRIPT), *a], capture_output=True, text=True, encoding="utf-8")
    r = lauf("Tirol", "2026/27", "ahs", "--frei", "2027-05-03..2027-05-04", "Projekt", "--json")
    assert r.returncode == 0
    assert json.loads(r.stdout) == sk.kalender("T", "2026/27", "ahs", frei=[
        {"von": "2027-05-03", "bis": "2027-05-04", "name": "Projekt"}])
    r = lauf("Tirol", "2026/27", "ahs")
    assert r.returncode == 0 and "Semesterferien (Verordnung)" in r.stdout
    r = lauf("Tirol", "2026/27", "ahs", "--ab", "2028-01-01")
    assert r.returncode == 2 and "Unterrichtsjahr" in r.stderr and not r.stdout


def test_legal_notes_match_the_program():
    text = (ROOT / "plugin/skills/at-jahresplanung/references/recht.md").read_text(encoding="utf-8")
    assert "Der Lehrplan legt keine Reihenfolge fest" in text
    glatt = " ".join(text.split())
    for _, quellen in sk.VERLEGT.values():
        for quelle in quellen.values():
            assert (quelle.split("Nr. ")[1] if quelle.startswith("BGBl.") else quelle) in glatt
    assert all(quelle in glatt for quelle in sk.IM_FERIENKALENDER.values())
    for l in sk.LAENDER.values():
        zeile = next(z for z in text.splitlines() if z.startswith(f"| {l['name']} |"))
        for monat, tag, _ in l["tage"]:
            name = {3: "März", 5: "Mai", 9: "September", 10: "Oktober", 11: "November"}[monat]
            assert f"{tag}. {name}" in zeile


def test_hint_on_school_days_off_depends_on_what_the_teacher_gave():
    text = " ".join(sk.kalender("W", "2027/28", "ms")["hinweise"])
    assert "Schulautonome freie Tage sind nicht enthalten" in text
    given = sk.kalender("W", "2027/28", "ms", frei=[{"von": "2027-10-25", "name": "schulautonom frei"}])
    assert "nur enthalten, soweit angegeben" in " ".join(given["hinweise"])


def test_plan_can_end_early_and_drops_hints_outside_the_period():
    ganz = sk.kalender("St", "2027/28", "ms")
    k = sk.kalender("St", "2027/28", "ms", bis="2028-02-11")
    assert k["ende"] == "2028-02-11" and k["wochen"][-1]["semester"] == 1 and k["semester2"] == ganz["semester2"]
    assert [f["name"] for f in k["ferien"]] == ["Herbstferien mit Feiertagen", "Weihnachtsferien"]
    assert any("Fronleichnam" in h or "Die Freitage" in h for h in ganz["hinweise"])
    assert not any("Die Freitage" in h or "Semesterferien" in h for h in k["hinweise"])
    ab = sk.kalender("S", "2026/27", "ahs", ab="2027-01-11")
    assert not any("24. 9." in h.replace("\u00a0", " ") for h in ab["hinweise"])
    for bis in ("2027-09-01", "2028-08-01"):
        with pytest.raises(AuftragFehler, match="liegt nicht zwischen"):
            sk.kalender("St", "2027/28", "ms", bis=bis)
    with pytest.raises(AuftragFehler, match="nicht: ende"):
        sk.kalender("St", "2027/28", "ms", frei=[{"von": "2028-05-15", "ende": "2028-05-19"}])


def test_break_right_after_the_last_day_is_listed():
    k = sk.kalender("St", "2027/28", "ahs", bis="2028-02-18")
    assert [f["name"] for f in k["ferien"]][-1] == "Semesterferien" and "Semesterferien" in " ".join(k["hinweise"])
    assert "Semesterferien" not in str(sk.kalender("St", "2027/28", "ahs", bis="2028-02-11")["ferien"])
