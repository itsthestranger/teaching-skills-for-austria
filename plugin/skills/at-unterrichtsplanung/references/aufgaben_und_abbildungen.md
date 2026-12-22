# Aufgaben, Lösungen und Abbildungen

Gilt für beide Skills. Der Grundaufbau der Datei steht in `materialdatei.md`. Hier steht, wie Aufgaben in der Materialdatei angelegt werden, damit sie
gelöst, geprüft und sauber gedruckt werden können.

## 1. Jede Aufgabe trägt ihre Lösung

Jede Aufgabe mit Platz für eine Antwort liegt in `shared` und wird per `from_shared` eingebunden.
Das gilt auch für den Einstieg und das Exit-Ticket. Aufgabentext, Hinweis für die Lehrkraft und
Lösung stehen in einem Eintrag:

```json
"p2": {
  "student": "**Pizza.** Vergleiche ⟦5/8⟧ und ⟦3/4⟧. Welche Gruppe bekommt mehr pro Kind?",
  "teacher": "Hier hat der größere Bruch die kleineren Zahlen.",
  "loesung": {
    "ergebnis": "Gruppe Blau",
    "rechenweg": ["⟦3/4⟧ = ⟦6/8⟧", "⟦6/8⟧ > ⟦5/8⟧, also ⟦3/4⟧ > ⟦5/8⟧"],
    "typische_fehler": [{"antwort": "Gruppe Rot, weil 5 > 3 und 8 > 4",
                         "deutet_auf": "Vergleicht Zähler und Nenner wie einzelne ganze Zahlen."}],
    "pruefung": ["3/4 = 6/8", "3/4 > 5/8"]
  }
}
```

| Feld | Inhalt |
|---|---|
| `ergebnis` | die kurze, eindeutige Antwort |
| `rechenweg` | Lösungsschritte, so wie sie auf dieser Schulstufe gerechnet werden |
| `erwartung` | bei offenen Aufgaben: woran eine gute Antwort zu erkennen ist, dazu eine Beispielantwort |
| `visual` | gelöste Abbildung, z. B. der ausgefüllte Zahlenstrahl; auch `table`, `columns` oder eine Liste |
| `typische_fehler` | `antwort` und `deutet_auf`: was hinter einer falschen Antwort stecken kann |
| `pruefung` | Rechnungen für die maschinelle Prüfung, wird nie gedruckt |

- Pflicht ist `ergebnis` oder `erwartung`. Offene Schreib- und Gesprächsaufgaben haben selten ein
  einziges Ergebnis; dort nur `erwartung` verwenden.
- In Mathematik jede Zahl, auf die es ankommt, in `pruefung` absichern. Erlaubt sind Zahlen,
  `+ - * / ^`, Klammern und `= < > <= >= !=`, auch als Kette: `"2/3 < 3/4 < 5/6"`.
- `typische_fehler` sind Vermutungen dieser Skill, keine belegten Forschungsergebnisse und keine
  Diagnose. Nie eine Quelle dafür behaupten.
- Die Lösung erscheint nur im Dokument `loesungen` (Lehrkraft), über
  `{"type": "loesung", "key": "p2", "label": "2"}`. Dieselbe Nummer wie auf dem Arbeitsblatt
  verwenden. Zusätzliches Material auf dem Arbeitsblatt, das die Lösung verrät, vermeiden: Ein
  Bruchstreifen zum Färben bleibt dort leer.

## 2. Brüche

`⟦3/4⟧` druckt einen Bruch mit Bruchstrich, in Word als bearbeitbare Formel. `2⟦3/4⟧` ist eine
gemischte Zahl, `⟦/12⟧` lässt den Zähler zum Ausfüllen frei. Ein einfaches `3/4` bleibt Text und
gehört in Mathematik auf kein Arbeitsblatt. In `pruefung` und `position` steht dagegen `3/4`.
Wörtliche Lehrplanzitate nie verändern.

## 3. Abbildungen

Eine Abbildung gehört dorthin, wo sie beim Denken hilft oder wo die Kompetenz das Darstellen
verlangt. Als Dekoration weglassen. Alle Bausteine funktionieren in Word und HTML und bleiben in
Schwarz-Weiß lesbar. Bilder für Kinder (Tiere, Gegenstände, Zählbilder, Szenen, Bildkarten), eigene
Zeichnungen und Fotos: `bilder.md`, zu lesen, sobald Volksschulkinder oder Deutschlernende mit dem
Blatt arbeiten.

| Baustein | Beispiel |
|---|---|
| Bruchstreifen | `{"type": "bruchstreifen", "streifen": [{"teile": 4, "gefaerbt": 3, "label": "⟦3/4⟧"}, {"teile": 3}]}` |
| Zahlenstrahl | `{"type": "number_line", "min": 0, "max": 1, "ticks": 12, "marks": [{"position": "3/4", "label": "⟦3/4⟧"}]}` |
| Geometrische Figur | `{"type": "figur", "punkte": {"A": [0,0], "B": [6,0], "C": [6,4]}, "seiten": [{"von": "A", "nach": "B", "label": "6 cm"}, {"von": "B", "nach": "C", "label": "4 cm"}, {"von": "C", "nach": "A"}], "rechte_winkel": ["B"], "ecken_zeigen": true, "massstabsgetreu": true}` |
| Säulendiagramm | `{"type": "saeulendiagramm", "kategorien": ["Mo", "Di"], "werte": [4, null], "einheit": "Kinder", "achse_max": 10, "achse_schritt": 2}` |

- `ticks` ist die Zahl der Abschnitte. `0` ergibt einen leeren Strahl zum Einteilen.
  `tick_labels`: `"enden"` (Standard), `"alle"` oder eine Liste mit `ticks` + 1 Einträgen.
- `gefaerbt` weglassen, wenn die Schüler:innen selbst färben. `null` in `werte` lässt Platz für eine
  Säule, die sie selbst zeichnen.
- `figur`: Koordinaten im richtigen Verhältnis angeben. Ist sie das bewusst nicht, `massstabsgetreu`
  auf `false` setzen und „Skizze, nicht maßstabsgetreu“ dazuschreiben.
- `figur` mit `"raster": 1` legt Einheitsquadrate unter die Figur, z. B. zum Auszählen des
  Flächeninhalts. Keine eigenen Punkte dafür anlegen (höchstens 26 Punkte je Figur).
- `figur` mit `"einheit_mm": 10` druckt eine Einheit genau 10 mm groß. Das ist Pflicht, wenn die
  Schüler:innen messen oder der Text „1 Kästchen = 1 cm²“ sagt. Ohne diese Angabe wird jede Figur
  einzeln eingepasst und die Größe sagt nichts aus. Höchstens etwa 160 mm breit und 180 mm hoch,
  einschließlich Beschriftung. Soll gemessen werden, gehört zu „6 cm“ genau 6 cm: bei einer Einheit
  je cm also `10`. Der Lehrkraft dann sagen, dass mit 100 % („Tatsächliche Größe“) zu drucken ist.
- Figuren, die verglichen werden, bekommen dasselbe `einheit_mm`, z. B. nebeneinander in `columns`.
  Sonst wirkt die kleinere womöglich größer. Zwei Figuren in **einer** `figur` nur ohne `raster`: Das
  Raster füllt auch die Lücke dazwischen, und Kinder würden diese Kästchen mitzählen.
- `ecken_zeigen` ist an. `false` setzen, wenn die Eckpunkte in der Aufgabe nicht vorkommen oder ihre
  Buchstaben mit anderen Namen („Rechteck C“) verwechselt werden könnten.
- Abbildungen, die zur Aufgabe gehören, erscheinen nur dann auch im Plan, wenn sie als `stimulus` im
  Aufgabeneintrag stehen. Die gelöste Fassung gehört in `loesung.visual`.
- `beschreibung` ist der Alternativtext für Screenreader. Auf dem Arbeitsblatt darf er die Lösung
  nicht nennen.

## 4. Platz zum Schreiben

`{"type": "answer_box", "zeilen": 8, "lineatur": "linien"}` oder mit `"size": "small" | "med" | "large"`:

- `"karo"` für Rechnungen und Skizzen,
- `"linien"` für Sätze ab der 3. Schulstufe,
- `"volksschule"` für die Schreibschrift in der 1. und 2. Schulstufe,
- ohne `lineatur` eine freie Fläche.

Für Sätze immer `zeilen` angeben (1 bis 40): pro verlangtem Satz zwei Zeilen, bei „4 bis 5 Sätze“ also
zehn. In der 1. und 2. Schulstufe drei Zeilen pro Satz. Bei `"karo"` zählt `zeilen` die Kästchenreihen
zu 5 mm. Den Schreibplatz nie verkleinern, damit etwas auf eine Seite passt. Lieber eine Seite mehr
oder eine Aufgabe weniger.

Die Größe richtet sich nach der erwarteten Antwort. Leere halbe Seiten kosten Kopien und wirken auf
Kinder wie eine Aufforderung, viel zu schreiben.

## 5. Lesetexte

Ein Text, den die Schüler:innen lesen, markieren oder zusammenfassen, ist ein `lesetext`, kein
`paragraph`. Er liegt in `shared`:

```json
"igel": {
  "type": "lesetext",
  "titel": "Der Igel im Winter",
  "absaetze": ["Im Herbst frisst der Igel besonders viel. …", "Wenn es kalt wird, …"],
  "rand": true
}
```

- Auf dem Arbeitsblatt erscheint er groß, mit weitem Zeilenabstand zum Unterstreichen und mit
  nummerierten Absätzen. Im Plan steht er kompakt, mit der gezählten Wortzahl. Dafür
  den Text (bei Niveaus: jede Fassung) auch im Plan per `from_shared` einbinden.
- `"rand": true` fügt rechts eine Spalte „Notizen“ an, z. B. für Stichwörter je Absatz. Nur verwenden,
  wenn eine Aufgabe das verlangt.
- Aufgaben verweisen mit „Absatz 2“ auf den Text. Der Checker meldet Absätze, die es nicht gibt.
  `"nummerieren": false` ist für Gedichte und Geschichten gedacht, auf die niemand so verweist.
  Verse mit `\n` trennen, jede Strophe ist ein Absatz.
- `quelle` angeben, wenn der Text nicht für diese Stunde geschrieben wurde, z. B. „Text der Lehrkraft“.
  Fremde Texte nur verwenden, wenn die Lehrkraft sie mitliefert. Nie einen veröffentlichten Text aus
  dem Gedächtnis wiedergeben und nie eine Quelle erfinden.
- Selbst geschriebene Sachtexte enthalten nur Angaben, die sicher stimmen. Im Plan steht automatisch,
  dass sie zu prüfen sind; die Stellen, die am ehesten falsch sein könnten, der Lehrkraft nennen.
- Verlangte Länge einhalten: Die Wortzahl im gerenderten Plan mit dem Auftrag vergleichen.
- Beim Differenzieren sagen alle Fassungen dasselbe. Die leichtere hat kürzere Sätze, häufigere Wörter
  und eine Worterklärung (`bildwoerter`, siehe `bilder.md`; ohne Bilder `table` oder `list`, mit Überschrift in einer `group`), aber dieselben Absätze und dieselben Hauptaussagen. Jede Frage
  muss sich mit der eigenen Fassung beantworten lassen.
- Reihenfolge: Leseauftrag („Lies und unterstreiche …“), Text, Schreibaufgaben. Fachwörter im Auftrag
  beim ersten Mal erklären, z. B. „Schlüsselwörter sind die wichtigsten Wörter“.
- Text und Schreibaufgaben dürfen auf zwei Seiten stehen: `page_break` als letzter Baustein des
  Leseabschnitts, dann eine Namenszeile als `paragraph`. Der Lehrkraft sagen, dass einseitig zu
  drucken ist, damit beide Seiten nebeneinander liegen.
- Beim Unterstreichen gibt es kein Antwortfeld. Die Aufgabe trotzdem mit `loesung` in `shared` anlegen
  und auf das Lösungsblatt setzen. `visual` kann dort derselbe `lesetext` sein, mit den gesuchten
  Wörtern **fett**.
