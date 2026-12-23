# Next steps

State of 2026-12-23, branch `claude/teaching-skills-overview-gyimnr`. Decisions and their reasons are in
[deviations.md](deviations.md); this file lists only what is open.

## Still to check

- Open and print a generated sheet and an adapted sheet in real Word. So far: schema validation and
  LibreOffice only.
- `at-leistungsfeststellung/references/recht.md` summarises the rules on tests as of 2026-12-23. The AHS
  curriculum was not read. Re-read it with every update of the dataset.
- Small findings of the trial run of `at-leistungsfeststellung`, left open: the program does not see page breaks
  (it only warns above 18 lines), written division cannot ask for a zero inside the quotient, and
  generated numbers are printed without thousands spaces.

Settled: partial products in written multiplication (owner's choice, `teilprodukte: "faktor"`); the
self-drawn pictures (reviewed; six redrawn and blind-tested); tests carry points but never grades or a grading
key (owner's choice).

## Ideas, not started

- Feedback for pupils (deferred by the owner; if built, from the teacher's notes, not from pupils' work),
  parent letters
- Year planning, AI-resilient tasks, more subjects, running in the normal Claude app

## Good to know

- The renderer scripts in `at-unterrichtsplanung/scripts` and `at-differenzierung/scripts` must be identical
  (except `render_all.sh`): edit the first, then copy.
- The exercise table in the `at-uebungsmaterial` SKILL.md must match `plugin/scripts/uebungen.py`;
  `at-leistungsfeststellung` refers to it. A new exercise type also needs an entry in `leistungsfeststellung.py`.
- The OpenMoji credit in the footer must stay.
- Fast test run (needs `pytest-xdist`): `python3 -m pytest -q -n 3 --ignore tests/test_plugin_smoke_test.py`
  takes about 15 s; `python3 -m pytest -q tests/test_plugin_smoke_test.py` about 70 s, alongside.
