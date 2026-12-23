# Next steps

State of 2026-12-23, branch `claude/teaching-skills-overview-gyimnr`. Decisions and their reasons are in
[deviations.md](deviations.md); this file lists only what is open.

## Still to check

- **App version** (`python3 scripts/build_app.py`, output in `dist/`, not committed): try it in the real Claude app. Open:
  does the upload work, does Claude follow the set-up section, is `python-docx` available, does the marketplace
  install from GitHub work in chat. Afterwards decide how teachers get the ZIP (e.g. a GitHub release).
- `at-leistungsfeststellung/references/recht.md` summarises the rules on tests as of 2026-12-23, now including the
  AHS lower secondary. Re-read it with every update of the dataset.
- **By 1 September 2027:** a new AHS curriculum (BGBl. II Nr. 323/2026, NOR40281732) replaces the current one. The
  coming Schularbeiten rules are already in `recht.md`; drop the old AHS source and the "ab 1. 9. 2027" wording then.
- From the trial run of `at-leistungsfeststellung`, left open: the program does not see page breaks
  (it only warns above 18 lines).
- `at-elternbrief`: no parent or teacher has read a letter in simple German yet, and none was printed from Word. Left
  open from its trial run: both table columns are equally wide (the renderer has no setting for it).

Settled: printing in real Word (generated and adapted sheet, checked by the owner 2026-12-23); partial products in written multiplication (owner's choice, `teilprodukte: "faktor"`); the
self-drawn pictures (reviewed; six redrawn and blind-tested); tests carry points but never grades or a grading
key (owner's choice).

## Ideas, not started

- Feedback for pupils (deferred by the owner; if built, from the teacher's notes, not from pupils' work)
- Parent letters in other languages (deferred by the owner: a teacher could not check them)
- Year planning, AI-resilient tasks, more subjects

## Good to know

- Never edit the app version; it is generated from `plugin/`. A path in a skill to another skill's file must be the full
  `plugin/skills/…` path, or it breaks there (`tests/test_build_app.py` checks this).
- The renderer scripts in `at-unterrichtsplanung/scripts` and `at-differenzierung/scripts` must be identical
  (except `render_all.sh`): edit the first, then copy.
- The exercise table in the `at-uebungsmaterial` SKILL.md must match `plugin/scripts/uebungen.py`;
  `at-leistungsfeststellung` refers to it. A new exercise type also needs an entry in `leistungsfeststellung.py`.
- The OpenMoji credit in the footer must stay.
- Fast test run (needs `pytest-xdist`): `python3 -m pytest -q -n 3 --ignore tests/test_plugin_smoke_test.py`
  takes about 15 s; `python3 -m pytest -q tests/test_plugin_smoke_test.py` about 70 s, alongside.
