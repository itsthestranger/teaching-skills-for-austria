# Example output

Four documents as the plugin renders them, so you can see what comes out without installing
anything:

| File | |
|---|---|
| [`unterrichtsplanung.html`](unterrichtsplanung.html) | the lesson plan, for the teacher |
| [`schueler_material.html`](schueler_material.html) | the worksheet, for the class |
| [`loesungen.html`](loesungen.html) | the answer key, for the teacher |
| [`beobachtungsbogen.html`](beobachtungsbogen.html) | the observation sheet, for the teacher |

GitHub shows `.html` files as source. Download them, or open the raw file in a browser, to see them
laid out.

**What these are, exactly.** They are rendered from `example_lesson.json`, the worked example that
ships with the skill — not captured from a live session. So they show the document format, the
provenance binding and the tone faithfully, but they are not a sample of what a model produced on
any particular day. Real output varies with the request.

Regenerate them with:

```bash
python plugin/skills/at-unterrichtsplanung/scripts/render_documents.py \
  plugin/skills/at-unterrichtsplanung/references/example_lesson.json \
  --format html --outdir examples/
```

## The part worth looking at

Every competence in a generated document is quoted from the regulation and carries where it came
from. This is the top of the lesson plan, verbatim:

> **§ Kompetenzbezug** `AT.LP23.SEK1.M.ZAHLEN.K2.02`
>
> „Die Schülerinnen und Schüler können nichtnegative Dezimal- und Bruchzahlen sowie ganze Zahlen
> interpretieren, darstellen und vergleichen;“
>
> Quelle: Lehrpläne der Mittelschulen, ACHTER TEIL, BGBl. II Nr. 185/2012 zuletzt geändert durch
> BGBl. II Nr. 178/2025 (NOR: NOR40271471; Stand: 2026-07-27)

The quoted sentence is the competence as the curriculum states it, not a paraphrase — the trailing
semicolon included, because in the regulation the sentence continues into a list. The source line
underneath is what makes it checkable: the section of the regulation, the *Bundesgesetzblatt*
citation, the RIS record number and the date the text was retrieved. The binding application areas
the lesson works on follow in their own box, also quoted word for word, and the same check that
every generated plan must pass (`plugin/scripts/pruefe_verankerung.py`) runs on this example in the
test suite.

Material of your own is kept visibly apart from that. In the same document:

> **📁 Lehrkraft-Material (nicht amtlich)**
>
> Bruchstreifen herstellen: Den Papierstreifen in so viele gleich große Teile teilen, wie der Nenner
> sagt. Dann so viele Teile einfärben, wie der Zähler sagt. […]
>
> Herkunft: `docs/mathematik/K2/bruch_merkblatt.md`

And every document for the teacher that comes with curriculum text ends with the same footer (the
worksheet only says *Mit KI erstellt.*, "made with AI", and an answer key without such text leaves
out the first two sentences):

> Konsolidierter RIS-Text, unverbindliche Fassung. Rechtsverbindlich ist die im Bundesgesetzblatt
> (BGBl.) kundgemachte Fassung. Ohne Gewähr: KI-generierter Entwurf, vor dem Einsatz fachlich
> prüfen.
