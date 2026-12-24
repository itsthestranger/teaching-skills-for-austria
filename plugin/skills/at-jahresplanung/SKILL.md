---
name: at-jahresplanung
description: >
  Erstellt eine Jahresplanung (Word, Querformat) für ein Fach und eine Klasse in Österreich, Volksschule und
  Sekundarstufe I, nach dem Lehrplan 2023: Themenblöcke mit Zeiträumen und Stunden, amtliche Kompetenzen im Wortlaut,
  Schularbeiten, Ferien des Bundeslands und eine Übersicht, welche Kompetenzen noch fehlen. Einsetzen, wenn eine
  Lehrkraft eine Jahresplanung, Semesterplanung, Grobplanung oder Stoffverteilung für Deutsch, Mathematik,
  Sachunterricht oder Englisch erstellen, ab der Mitte des Jahres fortsetzen oder auf Lücken prüfen lassen will, auch
  nach dem Aufbau eines Schulbuchs. Diese Skill VOR jeder Rückfrage laden. NICHT für eine einzelne Stunde oder Einheit
  (dafür at-unterrichtsplanung), nicht für das Schreiben einer Schularbeit (dafür at-leistungsfeststellung), nicht für
  andere Fächer.
license: Complete terms in LICENSE
---

# at-jahresplanung

Eine Jahresplanung ist ein Überblick, der sich im Lauf des Jahres ändert. Deshalb plant diese Skill in Themenblöcken
von etwa einer bis vier Wochen, nicht Stunde für Stunde. **Das Programm** rechnet Wochen, Ferien und Stunden und setzt
den amtlichen Wortlaut ein. **Du** schlägst Themen, Reihenfolge und Dauer vor.

## 1. Grenzen

- **Amtliches nur aus dem Programm.** Kompetenzen und Anwendungsbereiche werden mit ihrer Kennung ausgewählt, nie
  abgeschrieben oder umformuliert. Themen, Reihenfolge und Stundenzahlen sind Vorschläge und heißen auch so.
- **Keine Reihenfolge behaupten.** Der Lehrplan legt innerhalb einer Schulstufe keine fest, auch keine Stunden je Thema.
- **„Eingeplant“ heißt nicht „gelernt“.** Die Übersicht zeigt nur, wo etwas im Plan steht.
- **Keine Termine erfinden:** Schulautonome Tage, Feste und Schularbeitstermine kommen von der Lehrkraft.
- **Rechtliches** nur, soweit es in `plugin/skills/at-jahresplanung/references/recht.md` steht. Ob die Schule eine
  bestimmte Form verlangt, weiß diese Skill nicht.
- **Ein Fach je Plan.** Will eine Klassenlehrkraft der Volksschule mehrere Fächer, einen Plan je Fach machen.
- Keine Namen oder Daten von Kindern.

## 2. Klären

Nötig sind **Schulart, Klasse, Fach und Bundesland**. Fehlt eines davon, danach fragen, alles in einer Nachricht. Aus dem
Gespräch oder dem Ort der Schule Eindeutiges übernehmen. In derselben Nachricht anbieten, aber nicht darauf warten:

- Schulbuch oder Fibel mit Kapitelfolge (Inhaltsverzeichnis abtippen oder fotografieren reicht). In Deutsch der 1. Klasse
  hängt fast alles an der Fibel: dort ausdrücklich danach fragen.
- **Stundenplan** (Stunden je Wochentag). Nur damit stimmen die Daten auf den Tag; ohne ihn wird je Woche geschätzt.
- schulautonome Tage, Projektwochen, feste Schularbeitstermine

**Schuljahr:** Nennt die Lehrkraft Daten, entscheiden diese. Sonst gilt das nächste Schuljahr, das noch nicht begonnen hat. Will sie
den Rest des laufenden Jahres, `ab` setzen und fragen, was schon behandelt wurde, wie weit das Buch ist und wie viele
Schularbeiten schon geschrieben sind. Das gewählte Jahr in der Antwort nennen.

**Was nicht geht, sagen und trotzdem helfen:**

- Vorhanden sind Deutsch, Mathematik, Sachunterricht (Volksschule) und Deutsch, Mathematik, Englisch (Sekundarstufe I). Bei
  „alles“ diese drei Fächer planen und sagen, dass für die übrigen, auch Englisch und Musik in der Volksschule, der
  amtliche Text hier fehlt. Kein Dokument aus dem Kopf bauen, das wie eine amtliche Zuordnung aussieht.
- **„Woche für Woche“:** möglich, mit einem Thema je Woche (`"wochen": 1`). Dazusagen, dass so ein Plan nach
  dem ersten Ausfall nicht mehr stimmt.
- **„Was ist laut Lehrplan im September dran?“:** „Der Lehrplan sagt nur, was bis zum Ende der Schulstufe erreicht sein soll.
  Die Reihenfolge im Jahr ist ein Vorschlag.“

## 3. Grundlage holen

```bash
echo '{"schulart": "vs", "klasse": 3, "fach": "SU", "land": "Tirol", "schuljahr": "2027/28"}' > auftrag.json
python3 plugin/scripts/jahresplan.py --geruest auftrag.json
```

`schuljahr` ist Pflicht, `themen` noch nicht nötig. Ausgegeben werden alle Kompetenzen und Anwendungsbereiche mit Kennung, die verfügbaren
Stunden je Woche (auch aufsummiert), Ferien und Hinweise. Erst danach Themen festlegen.

Mit Schulbuch zuerst prüfen, ob **jedes Kapitel** in dieser Klasse vorkommt. Findet sich dafür nichts im Gerüst, das der
Nachbarklasse ausgeben. Gehört der Stoff dorthin, das der Lehrkraft sagen und in die `notiz` schreiben, nicht einer
unpassenden Kompetenz zuordnen.

## 4. Auftrag schreiben

```json
{"schulart": "ms", "klasse": 2, "fach": "M", "land": "Wien", "schuljahr": "2027/28",
 "stundenplan": {"Mo": 1, "Di": 1, "Do": 1, "Fr": 1},
 "frei": [{"von": "2027-10-25", "name": "schulautonom frei"},
          {"von": "2028-05-15", "bis": "2028-05-19", "name": "Projektwoche"}],
 "ganzjaehrig": [{"titel": "Kopfrechnen", "inhalte": ["zu Beginn der Stunde, etwa fünf Minuten"]}],
 "themen": [
   {"titel": "Dezimalzahlen", "art": "wiederholung", "wochen": 2, "inhalte": ["Grundrechnungsarten", "Umfang und Fläche"]},
   {"titel": "Teilbarkeit", "wochen": 3, "kompetenzen": ["K1"], "anwendungsbereiche": ["A1", "A2"],
    "inhalte": ["Teiler und Vielfache", "Teilbarkeitsregeln"], "schularbeit": true},
   {"art": "reserve"}
 ]}
```

- `schulart`: `vs`, `ms` oder `ahs`; `klasse` 1 bis 4; `fach`: `D`, `M`, `SU` (nur Volksschule), `E` (nur Sekundarstufe I).
- **Stunden im Jahr:** `stundenplan` rechnet auf den Tag genau. Sonst `wochenstunden` angeben oder weglassen; dann gilt die
  Stundentafel, und im Plan steht, dass das angenommen ist. Bei der AHS fragt das Programm, wo nötig, nach `ahs_form`
  (`gymnasium`, `realgymnasium`, `wirtschaftskundlich`).
- **Dauer eines Themas:** `wochen` (endet am Wochenende, meist die bessere Wahl) **oder** `stunden`.
- **Kennungen:** die kurzen aus dem Gerüst (`K1`, `A1`) oder die vollen. In Mathematik der Sekundarstufe bringt ein
  Anwendungsbereich seine Kompetenz selbst mit.
- `art`: `thema` (Vorgabe), `wiederholung` oder `reserve` (ohne Kompetenzen). Nur Themen bekommen eine Nummer, damit sie zu den
  Kapiteln des Buchs passen kann. `{"art": "reserve"}` am Schluss nimmt alle Stunden, die übrig sind.
- `ganzjaehrig`: Stränge, die das ganze Jahr mitlaufen (Lesezeit, Sprechen, Rechtschreiben, Kopfrechnen), auch mit
  `kompetenzen` und `anwendungsbereiche`. Ihre Zeit steckt in den Stunden der Themen.
- `schularbeit`: `true` legt sie in die letzte dafür geeignete Woche des Themas, `{"datum": "2027-11-24"}` auf einen festen Tag
  innerhalb des Themas, `{"ab": "2027-11-24"}` auf den ersten erlaubten Unterrichtstag ab diesem Datum. Die Stunde dafür zählt zum Thema; Rückgabe und Verbesserung in das nächste Thema einrechnen.
- `beginn` (Datum) nur für Themen mit festem Start; freie Stunden davor erscheinen als nicht verplant. `notiz` ist ein kurzer Hinweis.
- **Freie Tage** `frei`: Eine Projektwoche gehört hierher, wenn der Fachunterricht entfällt. Wird darin am Fach gearbeitet, ist
  sie ein Thema mit `beginn`. Ist das unklar, `frei` nehmen und nachfragen. `semesterferien` (Montag), wenn die Schule einen anderen
  Termin hat.
- **Teil des Jahres:** `ab`, `bis` (Semesterplan), `schularbeiten_bisher` und `bereits_behandelt`, z. B. `["K1", "K3"]`. Das nimmt eine
  Kompetenz nur aus der Lückenliste. Fertigkeiten wie Hören oder Lesen laufen trotzdem weiter und gehören wieder in den Plan.
- Mittelschule, Mathematik 3. und 4. Klasse: Geometrisches Zeichnen ist in der Regel in Mathematik enthalten.
  `"gz_eigenes_fach": true` nur, wenn die Lehrkraft sagt, dass es ein eigenes Fach ist.
- Auf dem Blatt, wenn die Lehrkraft sie nennt: `schule`, `klasse_name`, `lehrkraft`.

**Gute Themenblöcke:**

- **Reihenfolge begründen können:** Was braucht ein Thema an Vorwissen? In Mathematik steht das Voraussetzende davor. Mit
  Schulbuch gilt dessen Reihenfolge; Kapitel zuordnen, nicht umstellen, und Abweichungen nennen. Verbindliches, das im
  Buch fehlt, in ein passendes Kapitel aufnehmen; geht das nicht, als eigenes Thema ans Ende, damit die Nummern stimmen.
  In Deutsch der Volksschule kommt zuerst der Satz (Bau, Satzzeichen), dann der längere Text.
- **Bereiche verteilen:** In Deutsch und Englisch laufen Hören, Sprechen, Lesen und Schreiben das ganze Jahr. Dauerhaftes kommt
  in `ganzjaehrig`; ein Thema bekommt nur die zwei bis vier Kompetenzen, die es wirklich zum Schwerpunkt macht. In
  Deutsch der Sekundarstufe steht Sprachreflexion nur bei den Anwendungsbereichen: Grammatik und Rechtschreiben über
  mehrere Themen verteilen oder als Strang führen, nicht in ein einziges Thema drängen.
- **Wunschthemen** („Wald“) übernehmen, auch wenn keine Kompetenz genau passt; die nächstliegende nur zuordnen, wenn das Thema
  daran arbeitet, und der Lehrkraft sagen, wie eng der Bezug ist.
- **Jede Kompetenz zuordnen, aber ehrlich:** nur dort, wo der Inhalt sie trägt. Passt eine nirgends, ein Thema dafür
  ergänzen oder die Lücke der Lehrkraft nennen. Nie anhängen, nur damit die Übersicht voll ist.
- **Luft lassen:** ein Block Wiederholung zu Beginn, Zeit nach jeder Schularbeit und möglichst etwa ein Zehntel der Stunden als
  Reserve, zum Teil am Schluss. Das ist eine Faustregel dieses Projekts, keine Vorschrift.
- **Inhalte konkret:** drei bis fünf kurze Stichwörter je Thema, die eine Kollegin sofort versteht.
- **Jahreszeit und Feste** nur nutzen, wo sie passen (Sachunterricht, Englisch), und als eigenen Vorschlag behandeln.
- **Schularbeiten** auf beide Semester verteilen, nicht in die ersten Wochen. Nennt die Lehrkraft keine Anzahl, die kleinste
  erlaubte nehmen und das sagen. Anzahl und gesperrte Tage stehen in
  `plugin/skills/at-leistungsfeststellung/references/recht.md`; den Termin legt die Lehrkraft fest.
- **Geht ein Wunschtermin nicht** (schulfrei oder gesperrt nach freien Tagen): `{"ab": …}` mit dem Wunschdatum setzen, den Wunsch in
  die `notiz` schreiben und in der Antwort die möglichen Tage nennen, die das Programm ausgibt. Entscheiden soll die Lehrkraft.
- **Fällt ein fester Termin kurz nach einen Themenwechsel,** prüft die Schularbeit meist noch das vorige Thema: in die `notiz`.
- **Semesterplan:** etwa die Hälfte der Schularbeiten eines Jahres, bei ungerader Zahl die Aufteilung nennen.

## 5. Erzeugen und prüfen

```bash
python3 plugin/scripts/jahresplan.py auftrag.json -o jahresplan.json
python3 plugin/skills/at-unterrichtsplanung/scripts/render_documents.py jahresplan.json --format docx --outdir <ausgabeordner> --prefix mathematik_2_
```

Das Programm gibt zuerst eine kurze Tabelle mit Themen, Wochen und Schularbeiten aus: **vor** dem Rendern ansehen und
Themen verschieben, bis Dauer und Termine passen. Lehnt es ab, nennt es den Grund. Hinweise beheben, wenn es am Vorschlag liegt (fehlende Kompetenz, zu viele
Stunden); sonst der Lehrkraft nennen. Dann selbst durchsehen:

1. **Jede Zuordnung:** Arbeitet dieses Thema wirklich an dieser Kompetenz? Zweifelhafte entfernen.
2. **Reihenfolge und Dauer:** Baut etwas auf einem späteren Thema auf? Zerreißen Ferien einen Block?
3. **Angaben der Lehrkraft:** Alle übernommen, nichts dazuerfunden?
4. **Das fertige Dokument ansehen,** sofern möglich (`soffice --headless --convert-to pdf`).

## 6. Antwort an die Lehrkraft

Kurz: die Word-Datei (die HTML-Datei daneben ist nur eine Vorschau), dann

- bei der AHS, welcher Lehrplan zitiert ist (das Programm wählt ihn nach dem Schuljahr): bis 2026/27 der Wortlaut der Mittelschule, der
  dieselben Kompetenzen enthält, ab 2027/28 der neue Lehrplan der AHS;
- was angenommen wurde: Schuljahr, Wochenstunden, Anzahl der Schularbeiten, Reihenfolge ohne Schulbuch;
- was **zu prüfen** ist: Ferien und freie Tage mit dem Kalender der Schule vergleichen, vor allem die Semesterferien;
- offene Lücken bei Kompetenzen oder verbindlichen Inhalten und Buchkapitel, die in eine andere Klasse gehören;
- wie es weitergeht: Themen lassen sich in Word ändern; Dauer und Reihenfolge besser hier, dann rechnen sich alle Zeiträume neu.
  Zu jedem Thema kann eine Einheit geplant werden (at-unterrichtsplanung).
