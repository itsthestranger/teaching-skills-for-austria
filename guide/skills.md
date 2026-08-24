# The two skills

Both skills are used in German, and everything they produce is in German.

## `at-unterrichtsplanung` — plan a new unit

From a topic, it produces a **lesson plan** (*Unterrichtsplanung*) and an **observation sheet**
(*Beobachtungsbogen*) for the teacher, plus **student material** (*Schüler:innen-Material*) for the
class.

The plan is bound to one specific official competence, with binding and `allenfalls`
("where appropriate") application areas listed separately, with a look back at the previous year
(spiral curriculum), and tagged with the cross-cutting themes the curriculum names for that subject.

> „Plane eine Einheit zu Bruchrechnen für die 2. Klasse Mathematik."

## `at-differenzierung` — tier an existing unit

Adapts an **existing** unit into 1 differentiation plan (teacher) + 3 tiered materials (students).

The point is that the axis along which the material is tiered is **taken from the curriculum, not
invented**, and it depends on the stage rather than the subject:

| | Axis | Tiers |
|---|---|---|
| **Primary** (German, maths, general studies) | from the competence descriptions and application areas per school year | grundlegend · erweitert · vertiefend |
| **Lower secondary** (German, English, maths) | Standard / Standard AHS, **from the second year on** | Standard · Standard AHS |

Where the curriculum offers more, the skills use it: in **lower secondary mathematics** the
`allenfalls` content as enrichment, in **English** the CEFR target level per year (1st A1/A2 ·
2nd A2 · 3rd A2+ · 4th A2+ with selected B1 descriptors). The skill uses the axis the dataset
returns for the chosen competence, and no other. In the first year of lower secondary the
Standard / Standard AHS axis does not exist yet, and the skill will say so rather than invent one.

> „Differenziere diese Einheit für eine heterogene 2. Klasse."

## Subject coverage

Exactly six subject×stage combinations, deliberately not more:

| | German | Mathematics | English | General studies |
|---|:---:|:---:|:---:|:---:|
| **Primary** (school years 1–4) | ✓ | ✓ | — | ✓ |
| **Lower secondary** (years 1–4) | ✓ | ✓ | ✓ | — |

English is included as *(Erste) Lebende Fremdsprache* in lower secondary only; *Sachunterricht*
(general studies) exists in primary only. **Not included:** upper secondary, vocational schools,
iKMPLUS diagnostics, *Deutschförderklassen*.

## What the skills will not do

They do not assess — no grades, no exams, no tests. They do not invent curriculum content: where
the dataset has nothing for a query, they return nothing rather than something plausible. Typical
misconceptions are not curated yet, so that query deliberately always returns an empty list until
subject-didactics entries with sources exist. Empty beats invented.

See [`examples/`](../examples/) for rendered output, and [`data.md`](data.md) for what the dataset
actually contains.
