# Next steps

State of 2026-12-24, branch `claude/teaching-skills-overview-gyimnr`. Decisions and their reasons are in
[deviations.md](deviations.md); this file lists only what is open.

## Suggested order (discussed with the owner, not yet decided)

0. **After v0.10.0, on the branch only (not in `main`, version not raised yet):** the AHS curriculum of 2027, the semester break of
   2027 for compulsory schools, three layout fixes. Decide with the owner: release as 0.11.0, or put it into the first release.
   `dist/` holds a build of this newer state; for v0.10.0 build from `main`.
1. **Publish release v0.10.0** (0.9.1 was never published). Merged into `main` as `d5643a0`; the owner publishes it, because this
   session type may not create releases. Tag `v0.10.0` on `main`, latest release, not a pre-release; text in
   [release-0.10.0.md](release-0.10.0.md); attach `teaching-skills-austria-app.zip` (`python3 scripts/build_app.py`, same bytes on
   every build) and `Anleitung-Lehrkraefte.pdf` (one A4 page made from `guide/anleitung-claude-app.md` with pandoc and
   Chromium). The owner received both files on 2026-12-24. The guide's download link works only after that; check it then.
2. Three to five teachers use it for about two weeks; short form: What did you ask for? What did you have to change?
   Would you use it again? Open question to the owner: are there teachers who would try it, which school type and subjects?
   Offered, not started: a short invitation and a feedback form in German.
3. Fix what they find.
4. Then one new thing at a time. Year planning (`at-jahresplanung`) is built and part of 0.10.0.

## Still to check

- `at-jahresplanung`: no teacher has used it yet, it has not run in the real Claude app, and no plan was opened in real Word.
- **Early January 2027: semester break of February 2028.** Look for a BGBl. II decree for the AHS (deadline 31 December 2026; last
  year's came between 16 and 30 December). If there is none, the hint for the AHS in 2027/28 can go (`jahr == 2026` in
  `_semesterferien()`). Volksschule and Mittelschule: gazettes on the websites of the Bildungsdirektionen; Salzburg and Tirol have
  no deadline. Repeat every year. The Vorarlberg and Tirol sites often reset connections; retrying works.
- **Layout fixes in real Word:** three-column differentiation plan (ID complete, boxes inside the columns), a nearly full worksheet
  page before a break, the letter's columns.
- **AHS27:** no skill has been run by a fresh agent with the new instructions, and the app's changed set-up (it copies the shared
  folder and unpacks the images) has not run in the real app. `at-unterrichtsplanung` has 198 of at most 200 files; if room is needed, add
  `data/abbildungen/NOR40271471` to `GEPACKT` in `build_app.py`.
- **App version** (`python3 scripts/build_app.py`, output in `dist/`, not committed). Works in the real app, see below.
  Not tried there: `at-differenzierung`, `at-arbeitsblatt-anpassen` (needs an uploaded file) and
  `at-leistungsfeststellung`; iPhone; organisation accounts; installing from GitHub instead of a ZIP.
- The German menu names in `guide/anleitung-claude-app.md` are unconfirmed; the owner was asked to compare them with the app.
- `at-leistungsfeststellung/references/recht.md` summarises the rules on tests as of 2026-12-23, now including the
  AHS lower secondary. Re-read it with every update of the dataset.
- **After 1 September 2027:** drop the old AHS text (NOR40264238, `AHS_WORTLAUT`) and the "ab 1. 9. 2027" wording.
- From the trial run of `at-leistungsfeststellung`, left open: the program does not see page breaks
  (it only warns above 18 lines).
- `at-elternbrief`: no parent or teacher has read a letter in simple German yet, and none was printed from Word. In a long letter
  the slip to cut off can split across two pages (LibreOffice).

Settled: the app version (owner, 2026-12-23: ZIP uploaded in the phone's browser, used in the Android app; practice sheet,
letter to parents and lesson plan all loaded the right skill and gave the expected material); printing in real Word (generated and adapted sheet, checked by the owner 2026-12-23); partial products in written multiplication (owner's choice, `teilprodukte: "faktor"`); the
self-drawn pictures (reviewed; six redrawn and blind-tested); tests carry points but never grades or a grading
key (owner's choice).

## Ideas, not started

- Feedback for pupils (deferred by the owner; if built, from the teacher's notes, not from pupils' work)
- Parent letters in other languages (deferred by the owner: a teacher could not check them)
- AI-resilient tasks, more subjects, one combined year plan for primary class teachers

## Good to know

- CI has no `yaml` module: run the tests in a virtual environment with only `requirements-dev.txt` before relying on them.
- Seen, not fixed (LibreOffice): a table that fills the last page exactly still gives a blank page; the title row of a three-level
  table can stand alone at the foot of a page.
- `at-unterrichtsplanung/references/mathematik.md` and `sprachen.md` still say the crosswalk to the Bildungsstandards is open; it is built.
- Never edit the app version; it is generated from `plugin/`. A path in a skill to another skill's file must be the full
  `plugin/skills/…` path, or it breaks there (`tests/test_build_app.py` checks this).
- The renderer scripts in `at-unterrichtsplanung/scripts` and `at-differenzierung/scripts` must be identical
  (except `render_all.sh`): edit the first, then copy.
- The exercise table in the `at-uebungsmaterial` SKILL.md must match `plugin/scripts/uebungen.py`;
  `at-leistungsfeststellung` refers to it. A new exercise type also needs an entry in `leistungsfeststellung.py`.
- The OpenMoji credit in the footer must stay.
- Fast test run (needs `pytest-xdist`): `python3 -m pytest -q -n 3 --ignore tests/test_plugin_smoke_test.py`
  takes about 15 s; `python3 -m pytest -q tests/test_plugin_smoke_test.py` about 70 s, alongside.
