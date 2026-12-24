---
name: at-uebungsmaterial
description: >
  Erstellt schnell ein druckfertiges Übungsblatt mit Lösungsblatt für Volksschule und Sekundarstufe I
  in Österreich: Kopfrechnen, Einmaleins, Zahlenmauern, Rechendreiecke, schriftliches Rechnen, Uhr, Maße umwandeln,
  Brüche, Wortgitter, Lückentext, Purzelsätze, Bilder benennen und zählen, Bildkarten, auch in zwei
  Varianten A und B. Einsetzen, wenn eine Lehrkraft Übungsmaterial, ein Arbeitsblatt zum Üben,
  Wiederholen oder Festigen, ein Lernspiel aus Karten oder Bildmaterial zum Deutschlernen will. Diese
  Skill VOR jeder Rückfrage laden. NICHT für eine ganze Unterrichtsstunde oder Einheit (dafür
  at-unterrichtsplanung), nicht für das Differenzieren einer bestehenden Einheit (dafür
  at-differenzierung), nicht für das Ändern eines
  vorhandenen Arbeitsblatts (dafür at-arbeitsblatt-anpassen), nicht für Schularbeit oder
  Test (dafür at-leistungsfeststellung).
license: Complete terms in LICENSE
---

# at-uebungsmaterial

Ein Übungsblatt für etwas, das im Unterricht schon eingeführt ist, samt Lösungsblatt. Es soll schnell
gehen und muss stimmen. Zahlen, Rätsel und Lösungen erzeugt deshalb ein Programm; hier werden nur
Übungen ausgewählt, die zur Klasse passen.

## 1. Verstehen, was geübt werden soll

Nötig sind das **Thema** und die **Schulstufe**. Fehlt eines davon, einmal danach fragen und dabei
gleich ein konkretes Blatt vorschlagen. Alles andere selbst festlegen und in der Antwort nennen.

- Volksschule: `"grade": "3. Schulstufe"`, `"fach": "PRIM.M"` / `PRIM.D` / `PRIM.SU`. Mittelschule und
  AHS-Unterstufe: `"grade": "1. Klasse"`, `"fach": "SEK1.M"` / `SEK1.D` / `SEK1.E`. „1. Klasse“ ist
  zweideutig: Nennt die Lehrkraft die Schulart nicht und verrät das Thema sie nicht, nachfragen.
- **Will die Lehrkraft eine Lehrplan-Verankerung**, die Kompetenz mit `finde_kompetenz` suchen
  (`plugin/skills/at-unterrichtsplanung/references/kompetenzdaten.md`; AHS ab 1. 9. 2027: Shards `AHS27.*`) und als `kompetenz_id` angeben;
  sie steht dann wörtlich auf dem Lösungsblatt. Sonst weglassen. Nie eine ID raten.
- Ein Übungsblatt ist keine Leistungsfeststellung: keine Punkte, keine Noten. Für einen Test
  oder eine Schularbeit gibt es `at-leistungsfeststellung`.

## 2. Ein gutes Übungsblatt

- **Zwei bis vier Übungen, eine Seite.** Lieber ein kurzes Blatt, das alle schaffen. Richtwerte je Seite:
  1. und 2. Schulstufe etwa 12 kurze Rechnungen und eine Übung mit Bildern; ab der 3. Schulstufe etwa
  20 Rechnungen und zwei kleinere Übungen.
- **Vom Leichten zum Schweren**, zuletzt eine Übung, bei der man denken muss, z. B. Zahlenmauer mit
  Lücken unten, Platzhalteraufgabe (`"luecke": "beliebig"`) oder eine eigene Frage mit `frei`.
- **Ein Lernziel.** Nur mischen, wenn das Unterscheiden geübt werden soll, z. B. mal und geteilt.
- Zahlenraum: 1. Schulstufe bis 20, 2. bis 100, 3. bis 1000, 4. darüber hinaus. Die Lehrkraft weiß es
  besser, wenn sie etwas anderes sagt.
- **Wer noch nicht lesen und schreiben kann** (Anfang der 1. Schulstufe, neu in Deutsch): einkreisen,
  verbinden, zeichnen statt schreiben, höchstens 6 bis 8 Bilder je Übung, vertraute Wörter. Der Lehrkraft
  sagen, dass sie die Anweisung vorliest und das erste Beispiel gemeinsam löst.
- Verschiedene Materialien (Blatt, Karten, zweites Thema) sind verschiedene Aufträge oder Dokumente, nicht
  ein langes Blatt.
- Wörter und Sätze selbst schreiben, passend zum Sachthema der Klasse, in österreichischem Deutsch.

## 3. Auftrag schreiben

```json
{"titel": "Einmaleins: 3er- und 4er-Reihe", "fach": "PRIM.M", "subject": "Mathematik",
 "grade": "3. Schulstufe", "varianten": 2, "seed": 1, "selbstkontrolle": true,
 "uebungen": [
  {"typ": "einmaleins", "reihen": [3, 4], "anzahl": 18},
  {"typ": "zahlenmauer", "anzahl": 3, "bis": 50}]}
```

`varianten: 2` ergibt Blatt A und B mit anderen Zahlen gleicher Schwierigkeit. `selbstkontrolle`
druckt die Lösungszahlen gemischt unten auf das Blatt. Eigene Texte und Wörter sind auf A und B gleich,
außer eine Übung nennt unter `variante_b` die Angaben, die auf B anders sind. Ein anderer `seed` ergibt neue Aufgaben. Jede
Übung nimmt mit `auftrag` eine eigene Anweisung in Kindersprache. `"fuer_schnelle": true` kennzeichnet
eine freiwillige Übung; sie zählt dann nicht zur Selbstkontrolle. Bis zur 2. Schulstufe höchstens etwa
15 Lösungszahlen, sonst wird das Suchen zur eigentlichen Aufgabe.

`"karten": {"bilder": ["tisch", "sessel"], "artikelfarben": false}` neben oder statt `uebungen` ergibt
ein eigenes Dokument mit Bildkarten und Wortkarten zum Ausschneiden (Memory, Zuordnen); 6 bis 12 Paare.

| `typ` | Angaben (Standard in Klammern) |
|---|---|
| `rechnen` | `operationen` (["+","-"], auch "·", ":"), `bis` (100), `anzahl` (12), `zehneruebergang` ("ohne"/"mit", sonst gemischt), `luecke` ("ergebnis"/"beliebig"), `rest` (false), `spalten` (3) |
| `einmaleins` | `reihen` (Pflicht), `richtung` ("gemischt"/"mal"/"in"), `anzahl` (20) |
| `zahlenmauer` | `stufen` (3/4), `bis` (20), `anzahl` (6), `schwierigkeit` ("leicht": nur addieren; "mittel": auch Lücken unten; "schwer": mehrere Schritte zurückrechnen) |
| `rechendreieck` | `bis` (20), `anzahl` (6), `schwierigkeit` ("mittel") |
| `zahlenfolge` | `schritte` ([2,5,10]), `bis` (100), `anzahl` (6), `richtung` ("vorwaerts"/"rueckwaerts"/"gemischt") |
| `schriftlich` | `operation` ("+"/"-"/"·"/":"), `stellen` (z. B. [4,3]), `anzahl` (6), `uebertrag` (true/false), `rest` (false), `null_im_ergebnis` (nur ":"; true: Ergebnis mit Null in der Mitte, z. B. 1218 : 6 = 203; false: nie; sonst gemischt), `teilprodukte` ("multiplikator"/"faktor"/"einer"/"null"), siehe unten |
| `uhr` | `genauigkeit` ("stunde"/"halbe"/"viertel"/"fuenf"/"minute"), `modus` ("ablesen"/"einzeichnen"), `anzahl` (8) |
| `brueche` | `art` ("kuerzen"/"erweitern"/"vergleichen"/"addieren"), `nenner_bis` (12), `anzahl` (8), `gleichnamig` (true) |
| `umwandeln` | `groesse` ("laenge"/"masse"/"zeit"/"hohlmass"/"geld"), `einheiten` (z. B. ["m","cm"], sonst alle), `anzahl` (8), `bis` (12: größte Zahl vor der größeren Einheit), `gemischt` (false; true: auch 3 m 5 cm), `spalten` (2) |
| `menge` | `bilder` (Pflicht), `bis` (10), `anzahl` (6): zählen und Zahl aufschreiben |
| `bilder` | `bilder` (Pflicht), `modus` ("schreiben"/"artikel"/"einkreisen"/"mehrzahl"). "einkreisen": der, die oder das, ohne zu schreiben |
| `lagewoerter` | `teile` (Pflicht) wie bei `bildszene` in `bilder.md`, mindestens zwei mit `wo` und `bezug`; `hintergrund`, `breite`, `hoehe`, `modus` ("einkreisen"/"schreiben"). Die Sätze entstehen aus dem Bild |
| `wortgitter` | `woerter` (Pflicht), `groesse` (12), `richtungen` (["rechts","unten"], auch "diagonal") |
| `buchstabensalat` | `woerter` (Pflicht) |
| `purzelsatz` | `saetze` (Pflicht); `{"satz": "…", "klein": true}` schreibt das erste Wort klein, damit es sich nicht verrät |
| `lueckentext` | `text` mit `[[Lücken]]`, `wortkasten` (true); in Mathematik mit Zahlen in den Lücken auch `pruefung`: die Rechnungen dazu |
| `frei` | `student` (Aufgabe), `loesung` (Text), `zeilen`: für alles andere |

- Bilder vorher suchen: `python3 plugin/scripts/bilder.py igel sessel`. Was es sonst mit Bildern gibt
  (Bildwörterlisten, Szenen, Fotos), steht in
  `plugin/skills/at-unterrichtsplanung/references/bilder.md`.
- `teilprodukte` legt fest, wo beim Malnehmen mit mehrstelligem Multiplikator die Teilprodukte auf dem
  Lösungsblatt stehen: `"faktor"` (Standard; höchste Stelle zuerst, das erste endet unter dem ersten Faktor),
  `"multiplikator"` (höchste Stelle zuerst, jedes unter seiner Ziffer des Multiplikators),
  `"einer"` (Einer zuerst, nach links eingerückt) oder `"null"` (höchste Stelle zuerst, mit
  angeschriebenen Nullen). Schulbücher machen das verschieden: die Lehrkraft
  fragen oder ihr sagen, welche Schreibweise gewählt wurde.
- Bei `purzelsatz` und `lueckentext` nur eine Lösung zulassen: Passt ein Wort in zwei Lücken, den Satz
  ändern. Bei `mehrzahl` und `artikel` nur Wörter, die das Bild eindeutig zeigt.

## 4. Erzeugen und prüfen

```bash
python3 plugin/scripts/uebungen.py auftrag.json -o uebung.json
python3 plugin/scripts/pruefe_aufgaben.py uebung.json
python3 plugin/skills/at-unterrichtsplanung/scripts/render_documents.py uebung.json --format docx --outdir <ausgabeordner>
```

Lehnt das Programm einen Auftrag ab, nennt es den Grund auf Deutsch; den Auftrag ändern, nie das
Ergebnis von Hand nachrechnen und eintragen. `uebung.json` ist eine gewöhnliche Materialdatei. Was
das Programm nicht kennt (z. B. ein Foto oder eine Bildwörterliste), dort ergänzen, nach
`plugin/skills/at-unterrichtsplanung/references/materialdatei.md`: Aufgabe **und** `loesung`
eintragen, beide Dokumente ergänzen, fortlaufend nummerieren, dann erneut prüfen.

In der Volksschule steht „ohne KI“ nur auf dem Lösungsblatt, ab der Sekundarstufe I auch auf dem
Übungsblatt.

Dann selbst durchsehen:

1. **Die fertigen Blätter ansehen** sofern ein Werkzeug dafür da ist (Word-Datei z. B. mit
   `soffice --headless --convert-to pdf` umwandeln, sonst die HTML-Vorschau): Passt alles auf
   die gewünschte Seitenzahl, ist genug Platz zum Schreiben, zeigt jedes Bild das richtige Wort? Die
   Word-Datei ist maßgeblich; die HTML-Vorschau wird beim Drucken etwas länger. Zu lang: weniger
   Aufgaben, nicht kleiner.
2. **Selbst geschriebene Texte, Sätze und `frei`-Aufgaben** lösen, ohne auf die Lösung zu sehen: Gibt es
   genau eine richtige Antwort? Stimmen alle Sachangaben? Berechnete Aufgaben brauchen das nicht.
3. **Kindersprache:** Versteht ein Kind dieser Schulstufe jede Anweisung allein?

Ohne `kompetenz_id` meldet `pruefe_verankerung.py` `kein-kompetenzbezug`; für ein Übungsblatt ist das in
Ordnung und kein Grund, eine Kompetenz zu ergänzen.

## 5. Antwort an die Lehrkraft

Kurz: welche Dateien, was darauf geübt wird, was selbst festgelegt wurde (Zahlenraum, Zahl der
Aufgaben), und ein Angebot, z. B. „Soll ich eine leichtere Fassung oder neue Zahlen machen?“. Bei
schriftlichem Rechnen dazusagen, welche Schreibweise das Lösungsblatt zeigt, und eine andere anbieten. Nie behaupten, das Blatt sei fehlerfrei.
