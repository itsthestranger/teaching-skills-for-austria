# The dataset

Everything the skills need is bundled with the plugin and works offline. All of it comes from the
**Rechtsinformationssystem des Bundes (RIS)** — Austria's federal legal information system — and
nowhere else. No IQS material, no university material, no scraping.

## What is in it

**247 competences** for primary school and Mittelschule in six shards, and **119 for the AHS from 1 September 2027** in three
more, with application areas, curricular references, predecessor
and successor links and cross-cutting themes, plus **268 descriptors** of the educational standards
(*Bildungsstandards*: D4, M4, D8, M8, E8) and **50 assignments** between the two.

Every competence carries its own provenance: the RIS record number (NOR), the *Bundesgesetzblatt*
citation and the retrieval date. That provenance is reproduced in the generated documents, so any
statement in a lesson plan can be traced back to the published regulation.

## Sources

Retrieved **27 July 2026**, the AHS curriculum on **24 December 2026**:

| Source | RIS NOR | Version |
|---|---|---|
| Lehrplan der Volksschule (primary curriculum) | `NOR40271469` | BGBl. Nr. 134/1963 as amended by BGBl. II Nr. 178/2025 |
| Lehrpläne der Mittelschulen (lower secondary curricula) | `NOR40271471` | BGBl. II Nr. 185/2012 as amended by BGBl. II Nr. 178/2025 |
| Lehrpläne – allgemeinbildende höhere Schulen (AHS curriculum), lower secondary, **in force from 1 September 2027** | `NOR40281732` | BGBl. Nr. 88/1985 as amended by BGBl. II Nr. 323/2026 |
| Bildungsstandards-Verordnung (educational standards) | `NOR40255561` | BGBl. II Nr. 1/2009 as amended by BGBl. II Nr. 262/2023 |

## Which curriculum is quoted in lower secondary

| Class | Curriculum quoted |
|---|---|
| Mittelschule | Mittelschule |
| AHS, school year 2026/27 | Mittelschule: the AHS curriculum in force until 31 August 2027 holds the same competences (compared on 24 December 2026) and is not in the dataset |
| AHS from 2027/28 | the AHS curriculum in force from 1 September 2027, for the 1st to 4th class |

One document quotes one curriculum. The two say almost the same: of the 119 competences three are worded differently, to name
women and men. What changes are the cross-cutting themes (*Wissenschaftsbildung* is new, four have new names). The levels
"Standard" and "Standard AHS" belong to the Mittelschule and are not used for AHS classes.

**Not covered:** upper secondary, and the special forms of the AHS. Realgymnasien with a focus on the arts or on sports
(annexes A/m2 and A/sp) change to the new curriculum in the 4th class only on 1 September 2028; the year plan says so.

## The published version takes precedence

The bundled curriculum text is the **consolidated RIS version** and is provided for information
only. Only the version promulgated in the *Bundesgesetzblatt* (BGBl.) is legally binding. Generated
documents carry this reservation in their footer.

The dataset knows the state of the law on the day each source was retrieved. Amendments published after that
are missing until the dataset is rebuilt.

## A note on the ministry

The curricula were issued while the responsible ministry was still the *Bundesministerium für
Bildung, Wissenschaft und Forschung* (BMBWF). Since 1 April 2025 the responsible ministry is the
*Bundesministerium für Bildung* (BMB). The regulation text quoted by the skills keeps its original
wording, including the former ministry name, because it is quoted verbatim from the published law.
