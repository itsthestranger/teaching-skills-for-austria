---
name: at-arbeitsblatt-anpassen
description: >
  Passt ein vorhandenes Arbeitsblatt der Lehrkraft an (Word, PDF, Foto oder eingefügter Text;
  Volksschule und Sekundarstufe I in Österreich): leichter oder anspruchsvoller, einfachere Sprache,
  für Kinder, die Deutsch lernen, andere Zahlen als Variante B, kürzer, größere Schrift, Fehler
  suchen, Lösungsblatt dazu. Word-Dateien behalten dabei ihr Layout und ihre Bilder. Einsetzen, sobald
  eine Lehrkraft ein eigenes Blatt mitbringt und es ändern, prüfen oder lösen lassen will. Diese Skill
  VOR jeder Rückfrage laden. NICHT für ein neues Blatt ohne Vorlage (dafür at-uebungsmaterial), nicht
  für eine ganze Einheit in Niveaustufen mit Differenzierungsplan (dafür at-differenzierung), nicht
  für neue Stunden (dafür at-unterrichtsplanung), nicht für Schularbeiten und Tests (dafür
  at-leistungsfeststellung) oder das Korrigieren von Schülerarbeiten.
license: Complete terms in LICENSE
---

# at-arbeitsblatt-anpassen

Die Lehrkraft hat ein Blatt, das sie kennt und mag. Geändert wird, was sie verlangt, und sonst nichts.
Was auffällt (ein Rechenfehler, eine unklare Frage), wird gemeldet, nicht stillschweigend geändert. Nur
wenn eine Aufgabe so nicht lösbar ist (vier Kästchen, aber „1 bis 5“), sie in der neuen Fassung
berichtigen und das in der Antwort deutlich sagen.

## 1. Das Blatt lesen

- **Word:** `python3 plugin/scripts/arbeitsblatt.py lesen blatt.docx --json original.json --bilder bilder/`
  nummeriert jeden Absatz (`a1`, `a2`, …), auch in Tabellen, Textfeldern, Kopf- und Fußzeile. Jedes Bild
  ansehen: Oft steckt die halbe Aufgabe darin. Das Blatt auch als Ganzes ansehen, sofern möglich
  (`soffice --headless --convert-to pdf`). Meldet das Programm verborgenen Text (oft Lösungen), das der
  Lehrkraft sagen: Er wird nicht gedruckt, steht aber in der Datei. Ältere Formate zuerst mit
  `soffice --headless --convert-to docx` umwandeln.
- **PDF oder Foto:** ansehen, jede Seite, und den Text vollständig abschreiben, nicht zusammenfassen:
  `original.json` mit `{"teile": [{"id": "a1", "text": "…"}]}`, je Teilaufgabe ein Eintrag, Bilder als
  `[Bild: was zu sehen ist]`. Unleserliches nicht raten, sondern die Lehrkraft fragen.
- **Eingefügter Text:** ebenso in `original.json` ablegen.

Vor der Arbeit prüfen:

- **Personenbezogenes:** Namen von Kindern, Noten, ausgefüllte Antworten nirgends übernehmen, auch nicht
  in `original.json`, und der Lehrkraft sagen, dass sie auf dem Blatt stehen. Die leere Namenszeile bleibt.
- **Fremde Werke:** Ist es erkennbar eine Schulbuch- oder Verlagsseite (Verlagsname, ISBN, ©), sie nicht
  nachbauen oder abändern. Stattdessen eigene Aufgaben zur selben Fertigkeit anbieten
  (`at-uebungsmaterial`) und kurz sagen, warum. Ein eigenes Lösungsblatt dazu ist möglich.
- **Schularbeit oder Test:** nicht anpassen. Einen neuen Entwurf zum selben Thema
  (`at-leistungsfeststellung`) oder ein Übungsblatt anbieten.

## 2. Klären, was geändert werden soll

Steht der Wunsch schon da, sofort arbeiten. Ist unklar, was „anpassen“ heißt, **eine** Frage stellen,
mit einem konkreten Vorschlag zu genau diesem Blatt. Fehlt die Schulstufe, sie aus dem Blatt schließen und
in der Antwort nennen.

| Wunsch | Was sich ändert | Was gleich bleibt |
|---|---|---|
| **Text zu schwer, einfachere Sprache** | kurze Sätze, ein Auftrag je Satz, häufige Wörter, schwierige Wörter erklärt | Zahlen, Rechenwege, Anspruch der Aufgabe, Fachwörter, die gelernt werden sollen |
| **Für Deutschlernende** | wie oben, dazu Bilder zu wichtigen Nomen, Satzanfänge, ein Beispiel | das Lernziel; nichts Kindisches für ältere Schüler:innen |
| **Leichter** | Zwischenschritte, ein gelöstes Beispiel mit anderen Zahlen, kleinere Zahlen, weniger Aufgaben gleicher Art | das Lernziel und mindestens eine Aufgabe zum Denken |
| **Anspruchsvoller** | begründen, vergleichen, Fehler finden, eigene Aufgabe erfinden | Thema und Umfang; nicht einfach mehr oder größere Zahlen |
| **Variante B** | Zahlen, Reihenfolge der Antworten, die Anzahl auf Zählbildern; Namen nur auf Wunsch | Aufgabentyp und Schwierigkeit: gleich viele Stellen, Zehnerübergang wo vorher einer war, gleich glatte Ergebnisse |
| **Kürzer** | Wiederholungen gleicher Art fallen weg | von jeder Art mindestens eine Aufgabe, die leichteste zum Einstieg |
| **Größer, übersichtlicher** | `schrift_faktor`, mehr Platz, eine Aufgabe je Absatz | der Wortlaut |
| **Fehler suchen** | nichts; Liste der Funde mit Vorschlag | alles, bis die Lehrkraft zustimmt |
| **Nur Lösungsblatt** | nichts am Blatt | alles |

- Sätze, die in Mathematik die Beziehung ausdrücken („um 5 mehr“, „fünfmal so viel“), beim Vereinfachen
  nicht verändern: Daran hängt die Aufgabe.
- Fachwörter des Originals vorher auflisten und nachher suchen. Eines, das fehlt, wieder einsetzen und
  erklären, außer es ist für das Thema unwichtig.
- Mehrere Wünsche zusammen (leichter **und** mit Bildern): die passenden Zeilen verbinden, aber nur so viel
  ändern, wie für das genannte Problem nötig ist.
- Eine Hilfe darf die Lösung nicht verraten: Der Satzanfang „… bleiben übrig“ verrät den Rest, ein
  Beispiel direkt vor einer Textaufgabe die Rechenart. Beispiele zeigen, **wie** man etwas aufschreibt.
- Bilder und Worterklärungen stehen direkt bei der Aufgabe, in der das Wort vorkommt, und nur für Wörter,
  ohne die sie nicht zu verstehen ist.
- Nach geänderten Zahlen den **ganzen** Text lesen: Passen Bild, Tabelle, Antwortsatz, Mehrzahl und die
  späteren Teilaufgaben noch? Ist das Ergebnis noch sinnvoll (keine halben Kinder)?
- Österreichisches Deutsch verwenden (Sessel, Jänner, Schulstufe). Den Ton der Lehrkraft (du oder ihr, ihre
  Zeichen und Überschriften) beibehalten.
- Auf ein leichteres Blatt gehört kein Hinweis, dass es das leichtere ist. Dateinamen neutral halten,
  sie stehen oft in der Fußzeile.
- Mehrere Fassungen desselben Blattes: je Fassung ein eigener Durchgang vom Original aus.

## 3. Den Weg wählen

**A. Im Original ändern** (Standard bei Word, auch für Deutschlernende und Variante B). Layout, Schriften
und Bilder bleiben. Geeignet für Wortlaut, Zahlen, Kürzen, ergänzte Sätze, zusätzliche oder getauschte
Bilder und größere Schrift.

**B. Neu aufbauen.** Bei PDF, Foto und Text, oder wenn sich Brüche als Formel, Schreibplatz und
Tabellen oder der ganze Aufbau ändern müssen. Der Lehrkraft vorher oder in der Antwort sagen, dass das
Blatt dann anders aussieht. Ihre Bilder kommen als `foto` mit (`quelle`: „Blatt der Lehrkraft“).

### Weg A

```json
{"texte": {"a3": "1. Rechne aus: 57 + 28 = ____", "a7": "Wie viele Birnen? ⟨Bild 1⟩"},
 "entfernen": ["a9"],
 "einfuegen": [{"nach": "a3", "wie": "a4", "text": "Beispiel: 41 + 19 = 60"},
               {"nach": "a1", "baustein": {"type": "bilder", "bilder": ["birne", "ei"], "spalten": 4}}],
 "bilder": {"Bild 1": {"type": "menge", "bild": "birne", "anzahl": 9}},
 "schrift_faktor": 1.25}
```

```bash
python3 plugin/scripts/arbeitsblatt.py aendern blatt.docx aenderungen.json -o blatt_neu.docx
```

- Immer die Nummern des **Originals** verwenden. `⇥` ist ein Tabulator, `⏎` ein Zeilenumbruch. Alles in
  `⟨…⟩` (Bild, Zeichnung, Formel, Kästchen, Fußnote, Feld, Umbruch, Ausrichtung) und `⟦3/4⟧` muss im neuen
  Text in derselben Reihenfolge stehen bleiben.
- `wie` nennt den Absatz, dessen Aussehen übernommen wird. Wird eine Aufgabe entfernt, die Nummern der
  folgenden anpassen; bei `[Liste]` zählt Word selbst.
- `bilder` ersetzt ein Bild, `einfuegen` mit `baustein` setzt eines dazu. Erlaubt sind alle Abbildungen aus
  `plugin/skills/at-unterrichtsplanung/references/bilder.md` (vorher lesen und das Bild dort suchen) und
  Abschnitt 3 von `plugin/skills/at-unterrichtsplanung/references/aufgaben_und_abbildungen.md`. `breite_mm`
  begrenzt die Breite. Ein Foto der Lehrkraft geht als `foto` (`pfad`, `quelle`, `beschreibung`). In
  Textfelder lassen sich keine Abbildungen einsetzen.
- Führt ein Link nach der Änderung noch auf die alte Adresse, steht das im Bericht: der Lehrkraft sagen.
- In die Fußzeile kommt „Mit KI angepasst.“ und, wo nötig, die Bildquelle. Will die Lehrkraft den Hinweis
  nicht, `"ki_hinweis": false`; die Bildquelle bleibt.
- Eine Tabellenzeile verschwindet, wenn alle ihre Texte in `entfernen` stehen.
- `schrift_faktor` verschiebt Tabulatoren und Umbrüche: danach Kopfzeile und Seitenzahl ansehen.
- Den Bericht lesen: Er zeigt vorher, nachher und jede geänderte Zahl. Steht dort etwas, das nicht verlangt
  war, zurücknehmen.

### Weg B

Eine Materialdatei schreiben, nach `plugin/skills/at-unterrichtsplanung/references/materialdatei.md` und
`plugin/skills/at-unterrichtsplanung/references/aufgaben_und_abbildungen.md`, mit Bildern nach
`plugin/skills/at-unterrichtsplanung/references/bilder.md`. Lange Reihen gleicher Rechnungen erzeugt
`plugin/scripts/uebungen.py` sicherer als von Hand (siehe `at-uebungsmaterial`).

- Einen Lesetext der Lehrkraft als `lesetext` mit `"quelle": "Text der Lehrkraft, vereinfacht"`.
- Mit größerer Schrift und genug Schreibplatz werden aus einer Seite oft zwei. Das ist in Ordnung, drei
  sind zu viel: dann lieber Hilfen oder eine Aufgabe weglassen. Der Lehrkraft die Seitenzahl nennen. Seite 2
  beginnt mit einer neuen Aufgabe.
- Neutrale Aufgabenzeichen wie ★ in den Text der Aufgabe schreiben, nicht als `label`.

## 4. Lösungsblatt und Abgleich

Immer ein Lösungsblatt mitliefern, auch wenn nur das Blatt verlangt war: Ohne Lösung ist nicht
geprüft, ob die Aufgaben aufgehen. Das Gerüst dafür entsteht aus dem Blatt selbst:

```bash
# Weg A: aus dem geänderten Word-Blatt.  Weg B: aus original.json, als Anfang für das neue Blatt
python3 plugin/scripts/arbeitsblatt.py geruest blatt_neu.docx -o anpassung.json --stufe "3. Schulstufe" --fach Mathematik
```

`anpassung.json` ist eine Materialdatei mit `arbeitsblatt` und `loesungen`. Zuerst die ausgegebene Zuordnung
ansehen: Stehen nur Name und Überschrift unter `rahmen` (sie werden nicht geprüft), Lesetext, Wörterkasten
und Beispiel unter `vorspann`, beginnt jede Aufgabe an der richtigen Stelle? Dann
für jede Aufgabe `loesung` ausfüllen und fremde Bilder beschreiben (`[Bild 1: 7 Äpfel]`). Bei Weg A den
Wortlaut sonst nicht anrühren; das Arbeitsblatt darin wird nur geprüft, nicht gedruckt. Bei Weg B
Aufgaben, Abbildungen und Schreibplatz ausarbeiten und festhalten, was aus dem Original wurde:

```json
"anpassung": {
  "rahmen": ["a1", "a2"],
  "zuordnung": {"p1": ["a3", "a4"], "p2": ["a5"]},
  "weggelassen": {"a9": "dritte Aufgabe gleicher Art"},
  "neu": {"p6": "Begründung ergänzt"}
}
```

```bash
# Weg A: gegen das geänderte Blatt.  Weg B: vergleichen original.json anpassung.json
python3 plugin/scripts/arbeitsblatt.py vergleichen blatt_neu.docx anpassung.json --wortgleich

python3 plugin/scripts/pruefe_aufgaben.py anpassung.json
python3 plugin/skills/at-unterrichtsplanung/scripts/render_documents.py anpassung.json --format docx --outdir <ausgabeordner> --prefix bauernmarkt_b_
```

`--prefix` nennt Thema und Fassung, damit mehrere Fassungen einander nicht überschreiben. Bei Weg A die letzte Zeile mit `--only loesungen`. Bei Weg B nennt der Abgleich jede geänderte Zahl, auch die aus
Beispielen; jede muss gewollt sein. Jede Meldung `PROBLEM` beheben.

Danach `plugin/skills/at-unterrichtsplanung/references/qualitaetspruefung.md`, Schritte B und D: blind
lösen und das fertige Blatt neben dem Original ansehen. Passt es noch auf dieselbe Seitenzahl? Steht jedes
Bild noch bei seiner Aufgabe? Von Schritt C gelten die Punkte 1 bis 3 und 9 bis 15. `pruefe_verankerung.py` ist
hier nicht nötig; eine Lehrplanstelle nur ergänzen, wenn die Lehrkraft sie will.

## 5. Antwort an die Lehrkraft

Kurz, in dieser Reihenfolge:

1. die Dateien (nur die Word-Dateien; die HTML-Dateien sind eine Vorschau),
2. was geändert wurde, je Aufgabe höchstens eine Zeile, und was entfallen ist,
3. **was im Original aufgefallen ist**, mit Vorschlag: „In Aufgabe 4 geht 35 : 4 nicht auf. Absicht?“,
4. was offen ist, z. B. eine unleserliche Stelle.

Nie behaupten, das Blatt sei fehlerfrei. Das Original bleibt unverändert; das dazusagen.
