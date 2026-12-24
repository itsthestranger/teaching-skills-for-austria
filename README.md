# AI Skills Unterrichtsplanung & Differenzierung

Seven Claude skills that help Austrian teachers plan a school year or a lesson, differentiate it into ability tiers,
make quick practice sheets, adapt worksheets they already have, draft tests and write letters to parents, working from the official competence descriptions of the Austrian national curriculum
(*Lehrplan 2023*), primary and lower secondary. The skills speak German; this README is in English.

> **A prototype, not a product.** It works and it is tested, but it has never been through a school
> year. Anyone is welcome to use it — and to know exactly what it is not: it is not an offering of
> the education ministry (BMB), the IQS or Anthropic, and none of them has reviewed it. Generated
> documents are drafts and **must be checked by a teacher before they are used with a class**.
> → [`guide/legal.md`](guide/legal.md)

---

## Why this exists

Anthropic's *Claude for Teachers* skills query the *Learning Commons Knowledge Graph*. Austria has
no equivalent. What Austria does have is the **Rechtsinformationssystem des Bundes (RIS)**, where
the curriculum is published as a regulation and can be queried over an open API — and that gets you
surprisingly far. This project pulls the official text out of RIS and ships it with the plugin, so
every competence and curricular reference in a generated document is **quoted verbatim from the
regulation** and carries its provenance. Nothing is invented; where the data says nothing, nothing
comes out.

The better answer would be an official connector from a public body — the BMB, sensibly — covering
curricula, educational standards, diagnostics and vetted material from one source, queryable by any
AI system, so that every teacher gets results that demonstrably match Austrian standards. Until then
this is how far the open data alone gets you, built so an official connector could slot in later
without the skills changing. You have to start somewhere — the longer argument is in the blog post
[*An opportunity*](https://strangeprojects.com/blog/an-opportunity/).

---

## What the skills do

| Skill | What you get |
|---|---|
| **`at-jahresplanung`** — plan the year | an editable year plan for one subject: topics with dates and lessons, official competences, what is still missing |
| **`at-unterrichtsplanung`** — plan a new unit | lesson plan + observation sheet (teacher), student material (class) + answer key |
| **`at-differenzierung`** — tier an existing unit | 1 differentiation plan (teacher) + 3 tiered materials (students) + answer key |
| **`at-uebungsmaterial`** — quick practice | exercise sheet(s), optionally in versions A and B (students) + answer key |
| **`at-arbeitsblatt-anpassen`** — adapt your own worksheet | your sheet, changed as you asked; Word files keep their layout + answer key |
| **`at-leistungsfeststellung`** — draft a test | test with points, optionally in versions A and B (students) + answer key with scoring guide; no grades |
| **`at-elternbrief`** — write to parents | a one-page letter in German and in simple German, optionally with a slip to cut off |

The axis a unit is tiered along comes from the curriculum rather than from me: *grundlegend ·
erweitert · vertiefend* in primary school and the AHS, *Standard / Standard AHS* in the Mittelschule from the
second year on. Six subject×stage combinations: **primary** German, mathematics, general studies ·
**lower secondary** German, mathematics, English, for the AHS from 2027/28 with its new curriculum. Details and exact axes in
[`guide/skills.md`](guide/skills.md); output to look at without installing anything in
[`examples/`](examples/).

---

## Getting started

For ordinary Claude chat there is a separate ZIP version, tried successfully in the
Android app: see route C in
[`guide/installation.md`](guide/installation.md). The established way needs a paid Claude subscription and Claude Code — also in the Claude desktop app under the **Code**
tab, so no terminal required.

```bash
claude plugin marketplace add itsthestranger/teaching-skills-for-austria
claude plugin install teaching-skills-austria@teaching-skills-austria
```

Without a terminal, supported environments, what comes next:
[`guide/installation.md`](guide/installation.md)

---

## Read more

| | |
|---|---|
| [`guide/skills.md`](guide/skills.md) | What the skills produce, coverage, differentiation axes |
| [`guide/installation.md`](guide/installation.md) | Installation and supported environments |
| [`guide/anleitung-claude-app.md`](guide/anleitung-claude-app.md) | One-page guide in German for teachers using the Claude app |
| [`guide/data.md`](guide/data.md) | RIS sources, versions, scope, precedence of the published text |
| [`guide/your-material.md`](guide/your-material.md) | Feeding in your own material |
| [`guide/legal.md`](guide/legal.md) | Warranty, limits, what the plugin does not do |
| [`examples/`](examples/) | Generated documents, no installation needed |

Apache-2.0 ([`LICENSE`](LICENSE)) · attribution in [`NOTICE`](NOTICE) · pictures from
[OpenMoji](https://openmoji.org) under CC BY-SA 4.0
([details](plugin/data/bilder/LICENSE.md)) · derived from Anthropic's
[`k12-teacher-skills`](https://github.com/anthropics/k12-teacher-skills) · curriculum text public
domain under § 7 UrhG. Feel free to take a look, or to improve on any of it.

*Auf Deutsch: Sieben Claude-Skills für Jahres- und Unterrichtsplanung, Differenzierung, Übungsmaterial, das Anpassen eigener Arbeitsblätter, Tests und Elternbriefe nach dem Lehrplan 2023,
Primarstufe und Sekundarstufe I. Kein amtliches Angebot des BMB, des IQS oder von Anthropic. Die
Skills und alle erzeugten Dokumente sind auf Deutsch; die Anleitung unter [`guide/`](guide/) ist
englisch. Erzeugte Dokumente sind Entwürfe und vor dem Einsatz im Unterricht fachlich zu prüfen.*
