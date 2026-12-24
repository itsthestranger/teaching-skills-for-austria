---
name: at-leistungsfeststellung
description: >
  Entwirft eine Schularbeit, einen Test, eine Lernzielkontrolle oder einen unbenoteten Lernstand für
  Volksschule und Sekundarstufe I in Österreich: druckfertiges Blatt mit Punkten, auf Wunsch in den
  Varianten A und B, dazu Lösungen mit Bewertung je Aufgabe und ein Überblick, was geprüft wird.
  Einsetzen, wenn eine Lehrkraft eine Schularbeit, einen Test, eine Überprüfung oder Ansage zum Stoff
  einer Klasse erstellen will. Diese Skill VOR jeder Rückfrage laden. NICHT für Noten, Notenschlüssel
  oder das Korrigieren und Bewerten von Schülerarbeiten, nicht zum Üben (dafür at-uebungsmaterial),
  nicht für eine Unterrichtseinheit (dafür at-unterrichtsplanung), nicht für das Ändern eines
  vorhandenen Blatts (dafür at-arbeitsblatt-anpassen).
license: Complete terms in LICENSE
---

# at-leistungsfeststellung

Ein Entwurf, den die Lehrkraft prüft, ändert und verantwortet. Zahlen, Lösungen und Punktesummen
rechnet ein Programm.

## 1. Grenzen

- **Keine Noten.** Weder Note noch Notenschlüssel noch Prozentgrenzen vorschlagen, auch nicht auf
  Nachfrage. Kurz sagen, dass die Beurteilung bei der Lehrkraft liegt.
- **Keine Schülerarbeiten** auswerten, bepunkten oder vergleichen. Schickt die Lehrkraft welche, nichts
  daraus übernehmen und das sagen.
- **Rechtliches nur aus `plugin/skills/at-leistungsfeststellung/references/recht.md`,** nie aus dem
  Gedächtnis. Die Datei vor der Wahl der Art lesen. Die wichtigsten Regeln: Ein Test dauert höchstens
  15 Minuten und ist in Fächern mit mehr als einer Schularbeit je Semester unzulässig, also meist in Deutsch
  und Mathematik ab der 4. Schulstufe. Schularbeiten gibt es in der Volksschule nur auf der 4. Schulstufe
  in Deutsch und Mathematik. **Passt der Wunsch nicht dazu,** trotzdem gleich etwas
  Brauchbares liefern: einen `lernstand` mit der gewünschten Dauer. In der Antwort zuerst sagen, was nicht
  geht (mit Fundstelle), dann, dass dieses Blatt nicht beurteilt wird, und eine Schularbeit mit Punkten
  anbieten, wo der Lehrplan sie vorsieht. Nicht von selbst eine Schularbeit daraus machen: Ihre Zahl und
  ihre Termine sind festgelegt.
- Schulbuch- und Verlagsaufgaben nicht übernehmen, sondern eigene schreiben.

## 2. Klären

Nötig sind **Schulstufe**, **Thema** und **was davon im Unterricht schon geübt wurde**. Fehlt etwas,
**eine** Frage stellen und dabei gleich einen konkreten Aufbau vorschlagen. Art und Dauer selbst annehmen,
wenn sie fehlen, und in der Antwort nennen. „1. Klasse“ ist zweideutig: Schulart klären, wenn das Thema sie
nicht verrät.

Geprüft wird nur, was geübt wurde, auch in der Aufgabenform: Ein neues Format prüft das Verstehen der
Anweisung, nicht den Stoff. Die passende Kompetenz mit `finde_kompetenz` suchen
(`plugin/skills/at-unterrichtsplanung/references/kompetenzdaten.md`) und als `kompetenz_id` angeben; sie
steht dann wörtlich im Überblick. Prüft das Blatt mehrere Bereiche, eine Liste von IDs angeben. Passt
keine, weglassen und der Lehrkraft sagen, welche Aufgaben keine haben. Nie eine ID raten. In der Sekundarstufe I sagt
`lehrplan_fuer(schulart, stichtag)`, ob in `SEK1` oder (AHS ab 1. 9. 2027) in `AHS27` zu suchen ist; nie beide mischen. Suche (Volksschule
`SCH1` bis `SCH4`, Sekundarstufe I `K1` bis `K4`):

```bash
python3 -c "import sys; sys.path.insert(0, 'plugin/scripts'); import kompetenz as k
for x in k.finde_kompetenz('PRIM.M', 'SCH4'): print(x['id'], k.voller_wortlaut(x))"
```

## 3. Ein guter Test

- **Leicht beginnen**, damit alle hineinfinden. Aufgaben sind voneinander unabhängig: Wer Aufgabe 1 nicht
  kann, muss Aufgabe 2 trotzdem lösen können.
- **Mischung:** Der größere Teil der Punkte prüft Grundlegendes, mindestens eine Aufgabe verlangt
  Anwenden oder Begründen. In Deutsch und Fremdsprachen darf eine Schreibaufgabe den größeren Teil
  ausmachen. Jede Aufgabe zeigt etwas anderes; zweimal dasselbe kostet nur Zeit.
- **Punkte nach Aufwand und Gewicht,** nicht nach Schwierigkeit allein. Ganze Punkte, höchstens halbe.
- **Zeit:** Die Klasse braucht ein Mehrfaches der eigenen Lösungszeit. Zeit je Aufgabe schätzen,
  zusammenzählen und etwa ein Fünftel zum Durchlesen und Kontrollieren frei lassen.
- **Die Aufgabe sagt, wofür es Punkte gibt.** Zählt die Begründung oder ein ganzer Satz, steht das in der
  Anweisung.
- **Nur das prüfen, was gemeint ist:** In Mathematik kurze Sätze und bekannte Wörter. Keine Aufgabe
  verrät die Lösung einer anderen.
- **A und B gleich schwer.** Berechnete Aufgaben bekommen von selbst andere Zahlen. Bei eigenen Texten
  und Wörtern steht der Inhalt für B unter `variante_b`: gleiche Denkschritte, gleiche Textlänge, gleich
  viele Teile.

## 4. Auftrag schreiben

```json
{"art": "schularbeit", "dauer": 50, "hilfsmittel": "Geodreieck", "titel": "Bruchzahlen",
 "fach": "SEK1.M", "subject": "Mathematik", "grade": "2. Klasse", "varianten": 2, "seed": 1,
 "hinweise": ["Nicht vollständig gekürzte Ergebnisse geben halbe Punkte."],
 "uebungen": [
  {"typ": "brueche", "art": "kuerzen", "anzahl": 6, "punkte": 6,
   "bereich": "Brüche kürzen", "anforderung": "wissen"},
  {"typ": "frei", "zeilen": 6, "punkte": 4, "bereich": "Eine Aussage beurteilen", "anforderung": "begruenden",
   "student": "Lena sagt: „⟦3/8⟧ ist größer als ⟦3/5⟧, weil 8 größer ist als 5.“ Hat Lena recht? Begründe.",
   "loesung": {"ergebnis": "Nein, ⟦3/8⟧ < ⟦3/5⟧.", "erwartung": ["Achtel sind kleiner als Fünftel."],
               "pruefung": ["3/8 < 3/5"]},
   "bewertung": [{"punkte": 1, "fuer": "richtige Entscheidung"},
                 {"punkte": 3, "fuer": "Begründung über die Größe der Teile"}],
   "variante_b": {
    "student": "Emil sagt: „⟦2/9⟧ ist größer als ⟦2/7⟧, weil 9 größer ist als 7.“ Hat Emil recht? Begründe.",
    "loesung": {"ergebnis": "Nein, ⟦2/9⟧ < ⟦2/7⟧.", "erwartung": ["Neuntel sind kleiner als Siebtel."],
                "pruefung": ["2/9 < 2/7"]}}}]}
```

- `art`: `schularbeit`, `test`, `lernzielkontrolle` oder `lernstand`. Ein `lernstand` wird nicht beurteilt
  und hat keine Punkte.
- `dauer` in Minuten. `hilfsmittel` (erlaubte Hilfsmittel) steht auf dem Blatt, `hinweise` nur bei den
  Lösungen, z. B. ob Rechtschreibung zählt. Dass Folgefehler nicht gewertet
  werden, ergänzt das Programm. Beides mit der Lehrkraft abstimmen.
- `typ` und seine Angaben: Tabelle in `plugin/skills/at-uebungsmaterial/SKILL.md`, Abschnitt 3. Wortgitter
  und Buchstabensalat sind Rätsel und gehören nicht in einen Test.
- Je Aufgabe Pflicht: `punkte` (außer beim Lernstand), `bereich` (was sie zeigt) und `anforderung`
  (`wissen`, `anwenden`, `begruenden`).
- `bewertung`: Pflicht bei `frei`, sonst verteilt das Programm die Punkte gleichmäßig auf die Teile. Bei
  Zahlenmauern, Rechendreiecken und schriftlichem Rechnen eine eigene angeben, wenn auch
  Zwischenschritte zählen sollen. So formulieren, dass sie für A und B gilt.
- `material`: Bausteine zur Aufgabe, z. B. `lesetext`, `figur`, `table`, `bilder`; Aufbau in
  `plugin/skills/at-unterrichtsplanung/references/materialdatei.md`. Ein Lesetext steht vor der Aufgabe, alles
  andere zwischen Aufgabe und Schreibplatz. Es gilt für A und B, außer `variante_b` enthält ein eigenes
  `material`. Kurze Teilaufgaben als `aufgabengitter`; `table` druckt die erste Spalte fett.
- **Schreibaufgabe:** `frei` mit genügend `zeilen`, höchstens etwa 18 bis 20 je Seite; Notizen oder Angaben
  dazu gehören in `material`; die `bewertung` folgt den fachlichen Aspekten in
  `recht.md` (Deutsch: Inhalt, Ausdruck, Sprachrichtigkeit, Schreibrichtigkeit) und so, dass zwei Lehrkräfte auf dieselbe Punktezahl kämen.

## 5. Erzeugen und prüfen

```bash
python3 plugin/scripts/leistungsfeststellung.py auftrag.json -o test.json
python3 plugin/scripts/pruefe_aufgaben.py test.json
python3 plugin/skills/at-unterrichtsplanung/scripts/render_documents.py test.json --format docx --outdir <ausgabeordner>
```

Lehnt das Programm einen Auftrag ab, nennt es den Grund auf Deutsch. Hinweise, die es ausgibt, beheben
oder der Lehrkraft nennen. Änderungen immer im Auftrag machen, nie in `test.json`: Sonst stimmen Punkte
und Lösungen nicht mehr überein.

Danach ist die Prüfung in `plugin/skills/at-unterrichtsplanung/references/qualitaetspruefung.md` Pflicht:
**beide Varianten** blind lösen (Schritt B), kritisch durchsehen (C, soweit es keinen Stundenplan
voraussetzt) und die fertigen Blätter ansehen (D). Zusätzlich:

1. Bekäme eine richtige, aber anders formulierte Antwort nach der `bewertung` die volle Punktezahl?
2. Ist B wirklich gleich schwer wie A, Aufgabe für Aufgabe, und gleich viele Seiten lang?
3. Passt die Summe der geschätzten Zeiten zur Dauer?

## 6. Antwort an die Lehrkraft

Kurz: welche Dateien, was geprüft wird und mit welchem Gewicht, was selbst festgelegt wurde (Art, Dauer,
Punkte), was die Prüfung ergeben hat. Dann, was die Lehrkraft rechtlich noch beachten muss,
mit dem Stand der Regeln: bei einer Schularbeit Termin (nicht am ersten Tag nach drei oder mehr freien Tagen,
höchstens eine am Tag und zwei in der Woche), Ankündigung des Stoffs (Ausnahme für Deutsch und Fremdsprachen in `recht.md`) und kein neuer Stoff aus den letzten beiden Stunden; bei einem Test Ankündigung, Termin und
30 Minuten je Semester; bei einem Lernstand nichts davon. Dazu, dass Punkte und Bewertung vor dem Einsatz zu prüfen sind. Ein Angebot genügt, z. B. ein Übungsblatt zur Vorbereitung
mit anderen Zahlen. Nie behaupten, der Test sei fehlerfrei oder rechtskonform.
