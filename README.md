# Agent Skills Unterrichtsplanung & Differenzierung

Zwei Claude-Skills für kompetenzorientierten Unterricht nach dem österreichischen **Lehrplan 2023**,
mit den amtlichen Kompetenzbeschreibungen als mitgeliefertem Datensatz aus dem
**Rechtsinformationssystem des Bundes (RIS)**.

Die Skills erfinden keine Kompetenzen. Jede Kompetenzformulierung, jeder Anwendungsbereich und jeder
Lehrstoffbezug in einem erzeugten Dokument stammt wörtlich aus dem Lehrplantext und trägt seine
Herkunft (RIS-NOR, BGBl.-Fundstelle, Abrufdatum) mit.

Das Ganze ist ein privates Open-Source-Vorhaben und keine fertige Lösung: eine durchgearbeitete
Fallstudie an sechs Fächern, die zeigt, wie weit man mit dem offen verfügbaren Verordnungstext
kommt. Was das rechtlich und fachlich bedeutet, steht gesammelt unter
[Ohne Gewähr](#ohne-gewähr).

---

## Für wen ist das?

Für Lehrkräfte der **Primarstufe (Volksschule)** und der **Sekundarstufe I (Mittelschule)**, die
Unterricht planen oder differenzieren und dabei nicht jedes Mal den Lehrplan aufschlagen wollen.

Programmierkenntnisse brauchen Sie keine, aber zweierlei schon: ein **kostenpflichtiges Claude-Abo**
(Pro, Max, Team oder Enterprise, im Gratis-Tarif gibt es keine Plugins) und **Claude Code**. Claude
Code steckt auch in der Claude-Desktop-App im Tab **Code**, ein Terminal ist also nicht nötig. Im
normalen Claude-Chat läuft das Plugin nicht, siehe [Wo es läuft](#wo-es-läuft).

---

## Die zwei Skills

### `at-unterrichtsplanung` — eine neue Einheit planen

Erzeugt aus einer Themenangabe **Unterrichtsplanung** und **Beobachtungsbogen** für die Lehrkraft
sowie **Schüler:innen-Material** für die Klasse.

Die Planung ist an eine konkrete amtliche Kompetenz gebunden, mit verbindlichen und
`allenfalls`-Anwendungsbereichen getrennt ausgewiesen, mit Rückgriff auf das Vorjahr (Spiralprinzip)
und mit den übergreifenden Themen verschlagwortet, die der Lehrplan für dieses Fach nennt.

> „Plane eine Einheit zu Bruchrechnen für die 2. Klasse Mathematik."

### `at-differenzierung` — eine bestehende Einheit in Niveaus bringen

Adaptiert eine **bestehende** Einheit zu 1 Differenzierungsplan (Lehrkraft) + 3 Niveau-Materialien
(Schüler:innen). Entscheidend: Die Achse, entlang derer differenziert wird, ist **amtlich, nicht
erfunden**, und sie hängt an der Stufe, nicht am Fach:

| | Achse | Niveaus |
|---|---|---|
| **Primarstufe** (D, M, SU) | aus Kompetenzbeschreibungen und Anwendungsbereichen je Schulstufe | grundlegend · erweitert · vertiefend |
| **Sekundarstufe I** (D, E, M) | Standard / Standard AHS, **ab der 2. Klasse** | Standard · Standard AHS |

Dazu kommt, wo der Lehrplan es hergibt: in **Mathematik Sek I** die `allenfalls`-Inhalte als
Anreicherung, in **Englisch** das GeR-Zielniveau pro Klasse (1. A1/A2 · 2. A2 · 3. A2+ · 4. A2+ mit
ausgewählten B1-Deskriptoren). Die Skill übernimmt die Achse, die der Datensatz für die gewählte
Kompetenz zurückgibt, keine andere.

> „Differenziere diese Einheit für eine heterogene 2. Klasse."

---

## Wo es läuft

| Umgebung | |
|---|---|
| Claude Code im Terminal | ✓ |
| Claude-Desktop-App, Tab **Code** | ✓ |
| Claude Code über SSH | ✓ |
| Claude Code im Browser (Cloud-Sitzung) | nur wenn das Plugin im Projekt-Repository eingetragen ist — hier nicht beschrieben |
| **Cowork** (`Customize → Plugins`) | ✓ laut Anthropic-Doku, für dieses Plugin nicht getestet |
| Claude-Chat (Tab **Chat**, `claude.ai`) | — Chat verwendet keine Plugins |
| WSL-Sitzungen unter Windows | — dort sind Plugins nicht verfügbar |

---

## Installation

### A) Claude-Desktop-App, ohne Terminal

1. Claude-App öffnen, oben auf den Tab **Code** wechseln (die App hat **Chat**, **Cowork**, **Code**).
2. Einen Ordner auswählen, in dem Sie arbeiten möchten. Dort landen später Ihre Dokumente.
3. Neben dem Eingabefeld auf **+** klicken → **Plugins** → **Add plugin**.
4. Die Marketplace-Adresse hinzufügen: `itsthestranger/teaching-skills-for-austria`
5. Das Plugin **Agent Skills Unterrichtsplanung & Differenzierung** installieren.

Bietet der Plugin-Browser kein Feld für eine Marketplace-Adresse an, führen Sie einmalig den ersten
Befehl aus Weg B aus. Desktop-App und CLI teilen sich dieselbe Konfiguration, danach steht der
Marketplace im Browser zur Auswahl. Über **+** → **Plugins** → **Manage plugins** können Sie das
Plugin später deaktivieren oder entfernen.

### B) Claude Code im Terminal

Zwei Befehle, ohne das Repository zu klonen:

```bash
claude plugin marketplace add itsthestranger/teaching-skills-for-austria
claude plugin install teaching-skills-austria@teaching-skills-austria
```

In einer laufenden Sitzung geht dasselbe mit `/plugin marketplace add …` und `/plugin install …`.
Meldet die Installation *„Run /reload-plugins to activate"*, führen Sie `/reload-plugins` aus.

### Danach

Eine Anfrage in natürlicher Sprache genügt, die passende Skill wird automatisch geladen. Für die
**DOCX**-Ausgabe wird `python-docx` beim ersten Rendern nachinstalliert. Schlägt das fehl (z. B. ohne
Internetzugang), erzeugen die Skills weiterhin HTML. Sie verlieren die Word-Datei, nicht die Inhalte.

---

## Welche Fächer sind abgedeckt?

Genau sechs Fach×Stufen-Kombinationen, bewusst nicht mehr:

| | Deutsch | Mathematik | Englisch | Sachunterricht |
|---|:---:|:---:|:---:|:---:|
| **Primarstufe** (1.–4. Schulstufe) | ✓ | ✓ | — | ✓ |
| **Sekundarstufe I** (1.–4. Klasse) | ✓ | ✓ | ✓ | — |

Englisch ist als *(Erste) Lebende Fremdsprache* nur in der Sekundarstufe I enthalten, Sachunterricht
nur in der Primarstufe. **Nicht enthalten:** Oberstufe, berufsbildende Schulen, iKMPLUS-Diagnostik,
Deutschförderklassen.

---

## Die Datengrundlage

Mitgeliefert und vollständig offline nutzbar: **247 Kompetenzen** über sechs Shards, mit
Anwendungsbereichen, Lehrstoffbezug, Vorläufer-/Folge-Verknüpfung und übergreifenden Themen, dazu
**268 Deskriptoren** der Bildungsstandards (D4, M4, D8, M8, E8) und **50 Zuordnungen** zwischen
beiden. Alle drei Quellen stammen ausschließlich aus RIS, Abrufdatum **27. 07. 2026**:

| Quelle | RIS-NOR | Fassung |
|---|---|---|
| Lehrplan der Volksschule | `NOR40271469` | BGBl. Nr. 134/1963 i. d. F. BGBl. II Nr. 178/2025 |
| Lehrpläne der Mittelschulen | `NOR40271471` | BGBl. II Nr. 185/2012 i. d. F. BGBl. II Nr. 178/2025 |
| Bildungsstandards-Verordnung | `NOR40255561` | BGBl. II Nr. 1/2009 i. d. F. BGBl. II Nr. 262/2023 |

Der mitgelieferte Lehrplantext ist die **konsolidierte RIS-Fassung** und dient nur der Information.
Rechtsverbindlich ist ausschließlich die im Bundesgesetzblatt (BGBl.) kundgemachte Fassung.

---

## Ihr eigenes Material

Legen Sie eigene Unterlagen in den Ordner `docs/` **Ihres Arbeitsverzeichnisses**, nach Fach und
Stufe:

```
docs/mathematik/K2/bruchrechnen.md
docs/sachunterricht/SCH4/oekosysteme.md
```

Die Skills lesen dieses Material und beziehen es ein, aber **niemals als amtlich**: Es bleibt sichtbar
von den Lehrplaninhalten getrennt und wird nie mitgeliefert oder weitergegeben. Rechte und
Autorschaft bleiben bei Ihnen. Ordnerkonventionen, Formate und Grenzen stehen in
[`docs/README.md`](docs/README.md).

`docs/` wird **relativ zu Ihrem Arbeitsverzeichnis** aufgelöst, nicht im installierten Plugin
gesucht. Arbeiten Sie deshalb in Ihrem eigenen Verzeichnis und legen Sie `docs/` dort an. Zur
Installation müssen Sie dieses Repository nicht herunterladen. Nur falls Sie es zur Entwicklung doch
klonen: Starten Sie Claude nicht darin, sonst wird dessen eigener `docs/`-Ordner verwendet, der nur
die Anleitung enthält. Die technischen Aufzeichnungen zum Bau des Datensatzes liegen getrennt davon
in `data-pipeline/notes/` und werden von den Skills nie gelesen.

---

## Zum Konnektor

Die Skills gehen auf Anthropics [`k12-teacher-skills`](https://github.com/anthropics/k12-teacher-skills)
zurück, die im Original auf den *Learning Commons Knowledge Graph* zugreifen. Dieser Konnektor deckt
Österreich nicht ab.

**Der gute Weg wäre ein offizieller Konnektor einer öffentlichen Stelle**, sinnvollerweise des BMBWF,
der über RIS hinausreicht: Lehrpläne, Bildungsstandards, Diagnostik und geprüftes Begleitmaterial aus
einer Hand, gepflegt von der zuständigen Stelle. Bis dahin arbeitet dieses Projekt mit dem, was offen
verfügbar ist: dem amtlichen Text aus RIS, aufbereitet und mitgeliefert. Der Zugriff läuft
absichtlich über eine Werkzeugschnittstelle, die ein späterer offizieller Konnektor ohne Bruch
bedienen könnte, ohne dass die Skills geändert werden müssten.

---

## Ohne Gewähr

**Kein amtliches Angebot.** Dies ist ein privates Open-Source-Vorhaben, kein Angebot des BMBWF, des
IQS oder einer anderen Behörde und mit keiner dieser Stellen abgestimmt. Es ist ebenso wenig ein
Angebot von Anthropic und von dort weder geprüft noch unterstützt; „Agent Skills" benennt die
verwendete Technik, keine Herkunft.

**Keine Zusicherung.** Das Plugin wird **ohne Gewähr** bereitgestellt, Nutzung auf eigene
Verantwortung. Die erzeugten Dokumente entstehen automatisiert und sind **vor dem Einsatz im
Unterricht fachlich zu prüfen**. Es wird nicht zugesichert, dass ein Ergebnis fachlich richtig,
vollständig, altersgemäß oder für Ihre Klasse geeignet ist. Die pädagogische Verantwortung bleibt
vollständig bei Ihnen als Lehrkraft. Diesen Hinweis und den Verordnungsvorbehalt trägt auch die
Fußzeile jedes erzeugten Dokuments. Rechtlich gilt der Gewährleistungsausschluss der
**Apache-2.0**-Lizenz ([`LICENSE`](LICENSE), Abschnitte 7 und 8).

**Vorab-Release.** Die Versionsnummer sagt dasselbe: **0.9.x**. Datensatz und Skills sind vollständig
und getestet, das Zusammenspiel aber nicht im Schulalltag erprobt. Rückmeldungen sind ausdrücklich
willkommen.

**Was das Plugin nicht tut:** Es beurteilt nicht (keine Noten, Schularbeiten oder Tests) und ersetzt
die fachliche Entscheidung nicht. Es kennt nur den Stand vom 27. 07. 2026, spätere Novellen fehlen
bis zur Neuerzeugung des Datensatzes. Typische Fehlvorstellungen sind noch nicht kuratiert: Die
Abfrage dazu gibt bewusst immer eine leere Liste zurück, solange keine fachdidaktisch belegten
Einträge mit Quellenangabe vorliegen. Lieber leer als erfunden.

---

## Lizenz

Code und Skills stehen unter **Apache-2.0** ([`LICENSE`](LICENSE)); Herkunft und Danksagungen stehen
in [`NOTICE`](NOTICE). Der Lehrplan- und Verordnungstext ist als Rechtsvorschrift gemeinfrei
(§ 7 UrhG). Ihr eigenes Material in `docs/` gehört Ihnen.

---

## In English

**Agent Skills Unterrichtsplanung & Differenzierung** — two Claude Agent Skills that help Austrian
teachers plan a lesson and differentiate it into ability tiers, working from the competence
descriptions of the Austrian national curriculum (*Lehrplan 2023*) for primary school and lower
secondary school.

The point of the project is the binding to official text. Every competence, application area and
curricular reference in a generated document is quoted verbatim from the published regulation and
carries its own provenance — the RIS record number, the *Bundesgesetzblatt* citation and the
retrieval date. The skills do not invent curriculum content, and where the data has nothing to say,
they return nothing rather than something plausible.

The curriculum text comes from the **Rechtsinformationssystem des Bundes (RIS)**, Austria's open
legal-information system, and ships with the plugin so it works offline. That is also the part worth
generalising: wherever a country publishes its curriculum as machine-readable law, this approach is
available today, without waiting for an official integration to exist.

This is a private open-source prototype and a deliberately narrow case study, not a finished product
and not an official offering. It is not affiliated with, reviewed by or endorsed by the Austrian
education ministry, any public authority, or Anthropic. Generated documents are drafts and must be
checked by a teacher before they are used with a class; pedagogical responsibility stays with the
teacher.

Installation, subject coverage, the data sources, the material folder and the full disclaimer are in
the German sections above. This summary deliberately repeats no commands, version numbers or
figures, so that each of those facts has exactly one place to be correct.
