# Aufbau der Materialdatei

Gilt für alle Skills (`lesson.json`, `differenzierung.json`, …). Ein vollständiges Beispiel ist
`example_lesson.json` in diesem Ordner, für differenziertes Material (`niveau_spalte`) der in
`plugin/skills/at-differenzierung/references/`: als Muster für den Aufbau verwenden, nicht für Inhalte.

```json
{
  "shared": {
    "grade": "4. Schulstufe", "subject": "Mathematik", "duration": 50,
    "kompetenz": {"type": "kompetenzbezug", "kompetenz_id": "…", "text": "…", "quelle": {…}},
    "ki_regel": {"type": "ki_einsatz", "regel": "nicht"},
    "a1": {"student": "…", "teacher": "…", "loesung": {…}}
  },
  "documents": [
    {"id": "unterrichtsplanung", "audience": "teacher", "eyebrow": "4. Klasse · Mathematik",
     "title": "…", "meta": "4. Klasse · 50 Minuten",
     "sections": [{"heading": "Auf einen Blick",
                   "blocks": [{"type": "from_shared", "key": "kompetenz"}]}]},
    {"id": "schueler_material", "audience": "student", "title": "…",
     "meta": "Name: ____________________    Datum: ____________",
     "sections": [{"heading": "Aufgaben", "blocks": [
       {"type": "group", "blocks": [{"type": "from_shared", "key": "a1", "label": "1"},
                                    {"type": "answer_box", "size": "small", "lineatur": "karo"}]}]}]}
  ]
}
```

- `kompetenzbezug.text` ist `voller_wortlaut(kompetenz)`, `quelle` die unveränderte `provenienz`.
- `grade`: in der Volksschule „4. Schulstufe“, in der Sekundarstufe I „2. Klasse“. Davon hängt die
  Größe des Schreibplatzes ab.
- **`shared`-Einträge** sind ein Baustein, eine Liste von Bausteinen, ein Text oder ein Aufgabeneintrag
  mit `student`, `teacher`, `stimulus` (Text, Tabelle oder Abbildung zur Aufgabe) und `loesung`.
  Schüler:innen-Dokumente zeigen `student` und `stimulus`. Lehrkraft-Dokumente zeigen zusätzlich
  `teacher`.
- `label` bei `from_shared` nummeriert die Aufgabe. Hat sie einen `teacher`-Hinweis, steht die Nummer
  im Plan vor diesem Hinweis. Der Hinweis soll also so formuliert sein, dass er nach „2.“ passt.
- `"format": "quer"` bei einem Dokument druckt es im Querformat (A4) mit Titel und Seitenzahl auf jeder Seite, z. B. für breite Tabellen.
- `group` hält Aufgabe, Abbildung und Schreibplatz auf einer Seite zusammen.

## Bausteine

| `type` | Felder |
|---|---|
| `paragraph`, `instructions`, `h2`, `h3` | `text` |
| `labeled` | `label`, `text` |
| `list`, `checklist` | `items`, optional `label`; `"ordered": true` nummeriert |
| `callout` | `kind` (`student-task`, `student-note`, `teacher-note`, `special`), `label`, `text` |
| `table` | `headers`, `rows` (Liste von Zeilen); optional `"breiten": [3, 1, 4]` (Verhältnis der Spaltenbreiten, eine positive Zahl je Spalte, sonst gleich breit) und `"kompakt": true` (kleine Schrift, wenig Abstand, für dichte Tabellen der Lehrkraft), `"zwischenzeilen": [0, 4]` (Zeilen, ab 0 gezählt, deren erste Zelle als graue Überschrift über alle Spalten geht und bei der nächsten Zeile bleibt), `unterzeile` (kleiner Text darunter, z. B. die Quelle). Eine Zelle, die eine Liste von Texten ist, wird eine Aufzählung |
| `fill_table` | `headers`, `blank_rows` oder `rows` (eine leere Liste ist eine leere Zeile), `row_height_pt` |
| `cards` | `items`: Liste aus `title` und `text`, z. B. für das Einordnen des Exit-Tickets |
| `phase_header` | `name`, `minutes` |
| `columns` | `left`, `right`: je eine Liste von Bausteinen |
| `group` | `blocks`: bleibt auf einer Seite, auch mit Tabelle |
| `answer_box` | `zeilen` (Anzahl) oder `size`, `lineatur` |
| `lesetext` | `titel`, `absaetze`, optional `quelle`, `rand`, `nummerieren`: Text, mit dem gearbeitet wird, siehe `aufgaben_und_abbildungen.md` |
| `fill_in` | `label`, `size` (`short`, `med`, `long`) |
| `source_card` | `title`, `author`, `date`, `origin`, `text`: kurzer Auszug, nur echte, belegte Quellen |
| `page_break` | keine. Vor einem Exit-Ticket, das getrennt ausgeteilt wird, als **letzter** Baustein des Abschnitts davor |
| `from_shared` | `key`, optional `label` |
| `kompetenzbezug` | `kompetenz_id`, `text`, `quelle` |
| `uebergreifende_themen_tag` | `themen` |
| `herkunftsblock` | `amtlich`, `quelle` (amtlich) oder `quelle_hinweis` (Lehrkraft), `blocks` |
| `niveau_spalte` | `niveaus`: Liste aus `label` (`unter`, `auf`, `über`), `titel`, `blocks` |
| `ki_einsatz` | `regel`, optional `arbeitsschritte`, `hinweis` (Begründung oder Bedingung, nicht die Regel wiederholen) |
| `loesung` | `key`, `label`: nur im Dokument `loesungen` |
| Abbildungen | siehe `aufgaben_und_abbildungen.md` |
| Bilder für Kinder, Karten, Szenen, Fotos | siehe `bilder.md` |
| `aufgabengitter` | `items` (kurze Aufgaben), `spalten`, `nummeriert`; `____` ist eine Lücke |

In Texten sind `**fett**`, `*kursiv*`, `\n` für einen Zeilenumbruch und `⟦3/4⟧` für Brüche erlaubt,
sonst kein Markdown und kein HTML.

## Umfang

- Eine Stunde braucht meist ein Arbeitsblatt von ein bis zwei Seiten. Das Exit-Ticket kann getrennt
  dazukommen. Eine dritte Seite nur, wenn der Platz zum Schreiben sie verlangt.
- Die KI-Regel einmal pro Arbeitsblatt angeben, wenn sie für alle Aufgaben gilt, und bei einem
  getrennten Exit-Ticket noch einmal.
- Schriftgröße, KI-Hinweis und Fußzeile passt der Renderer bei `audience: "student"` selbst an:
  größere Schrift in der Volksschule, eine kurze Zeile „Arbeite hier ohne KI.“ (der `hinweis` steht
  dann nur im Plan) und statt des RIS-Hinweises „Mit KI erstellt.“ mit Seitenzahl. `body_size` und
  `footer_note` dafür nicht setzen.
- Auf jede Seite, die einzeln eingesammelt wird, gehört eine Namenszeile.
