# Bilder für Kinder

Die Bibliothek enthält rund 400 einfache, gezeichnete Bilder in einem einheitlichen Stil, jeweils
farbig und als Umriss zum Anmalen, mit Artikel und Mehrzahl in österreichischem Deutsch (Sessel,
Paradeiser, Kasten, Haube).

## 1. Wann ein Bild hilft

- **Ja:** Wörter für Kinder, die noch nicht sicher lesen oder Deutsch lernen; neue Wörter eines
  Lesetexts; Zählen und Malnehmen; Lagewörter; ein Vorgang oder Gegenstand, über den gesprochen wird.
- **Nein:** als Schmuck. Ein Bild ohne Aufgabe lenkt beim Lesen ab. Ab der Sekundarstufe I nur, wenn die
  Aufgabe es braucht; der Stil wirkt für ältere Schüler:innen schnell kindisch.
- **Verrät das Bild die Antwort?** Bei „Welches Tier ist gemeint?“ gehört das Bild ins Lösungsblatt.
- Bilder zeigen den Gegenstand vereinfacht. Für Bestimmungsübungen (Baumarten, Vogelarten) oder den
  Körperbau eines Tieres reichen sie nicht: dafür ein Foto der Lehrkraft oder das echte Ding.

## 2. Bild suchen (Pflicht vor der Verwendung)

```bash
python3 plugin/scripts/bilder.py igel sessel "rad fahren"
python3 plugin/scripts/bilder.py --gruppe tiere
```

Nur Schlüssel verwenden, die hier erscheinen. Gibt es kein Bild: ein anderes Wort wählen, selbst
zeichnen (Abschnitt 4), ein Foto der Lehrkraft einbinden (Abschnitt 5) oder ein Feld lassen, in das
die Kinder zeichnen. Nie ein ähnliches Bild unter falschem Namen verwenden.

## 3. Bausteine

| Zweck | Beispiel |
|---|---|
| Bilder benennen | `{"type": "bilder", "bilder": ["igel", "fuchs", "reh"], "beschriftung": "linie", "spalten": 3}` |
| Zählen | `{"type": "menge", "bild": "apfel", "anzahl": 13}` |
| Mehrere Mengen, je mit Schreiblinie | `{"type": "menge", "mengen": [{"bild": "apfel", "anzahl": 7}, {"bild": "igel", "anzahl": 5}]}` |
| Malnehmen, teilen | `{"type": "menge", "bild": "biene", "gruppen": [4, 4, 4]}` |
| Wörter erklären | `{"type": "bildwoerter", "label": "Wörter zum Text", "woerter": [{"bild": "dachs", "text": "ein Tier mit schwarz-weißem Kopf"}, {"wort": "der Winterschlaf", "text": "…"}]}` |
| Karten zum Ausschneiden | `{"type": "karten", "spalten": 4, "karten": [{"bild": "hund"}, {"text": "der Hund"}, {"bild": "katze", "text": "die Katze"}]}` |
| Szene | siehe unten |

- `beschriftung` bei `bilder`: `"wort"` (Standard, mit Artikel), `"linie"` (zum Schreiben),
  `"artikel"` („______ Igel“), `"artikelwahl"` (der, die, das zum Einkreisen), `"mehrzahl"` (Wort und Schreiblinie), `"keine"`. Eigener Text unter
  einem Bild: `{"bild": "igel", "text": "Igor"}`.
- `"stil": "umriss"` zum Anmalen und für Schwarz-Weiß-Kopien; `groesse_mm` für die Bildgröße (zum
  Anmalen 40 bis 60).
- `"artikelfarben": true` (bei `bilder` und `karten`) unterstreicht der blau, die rot, das grün. Nur
  verwenden, wenn die Lehrkraft es wünscht: Jede Klasse hat ihre eigenen Farben. Sonst anbieten.
- `karten`: `spalten` und `hoehe_mm` bestimmen die Größe; für Kinderhände 3 Spalten und 50 mm.
- Die Fußzeile nennt die Quelle der Bilder selbst (OpenMoji, CC BY-SA 4.0). Nicht entfernen.

### Szene

Mehrere Bilder in einem Rahmen, z. B. für Lagewörter, Erzählanlässe oder Suchaufträge. Maße in mm,
`x` ist die Mitte und `y` die Unterkante eines Bildes, `groesse` seine Höhe.

```json
{"type": "bildszene", "hintergrund": "zimmer", "breite": 160, "hoehe": 70, "teile": [
  {"bild": "tisch", "x": 40, "y": 62, "groesse": 24},
  {"bild": "katze", "wo": "unter", "bezug": "tisch", "groesse": 11},
  {"bild": "schachtel", "x": 130, "y": 62, "groesse": 16},
  {"bild": "teddybär", "wo": "in", "bezug": "schachtel", "groesse": 16}]}
```

- `wo` statt Koordinaten, sobald die Lage Teil der Aufgabe ist: `auf`, `unter`, `neben`, `links`,
  `rechts`, `vor`, `hinter`, `über`, `in`, `zwischen` (dann `"bezug": ["haus", "zaun"]`). Was sich
  nicht eindeutig zeigen lässt, lehnt der Renderer ab und nennt den Grund. `links` und `rechts`
  gelten vom Blatt aus gesehen.
- `hintergrund`: `keiner`, `wiese`, `zimmer`, `schnee`, `wasser`, `strasse`. `"spiegeln": true` dreht
  ein Bild um. Kommt ein Bild zweimal vor, `"name"` vergeben.
- `beschriftungen`: `{"text": "die Blüte", "ziel": [60, 18], "ort": [100, 12]}` setzt ein Schild mit
  Linie; ohne `text` eine Schreiblinie. `ziel` ist ein Punkt oder der Name eines Bildes.

## 4. Selbst zeichnen

Was fehlt und sich einfach darstellen lässt (ein Diagramm, ein Gerät, ein Gemüse), geht als Pfad in der
Szene: `{"name": "deckel", "pfad": "M10 20 H50 V60 H10 Z", "fuellung": "#92D3F5", "strich": 0.6}`.
Die Angaben sind SVG-Pfade in mm.

- Große, geschlossene Grundformen, wenige Teile, schwarzer Strich, zwei bis vier kräftige Farben: Blau
  `#92D3F5`, Rot `#EA5A47`, Gelb `#FCEA2B`, Grün `#B1CC33`, Dunkelgrün `#5C9E31`, Braun `#A57939`,
  Grau `#D0CFCE`. Ein ganzes Motiv passt etwa in 40 × 40 mm.
- Das Ergebnis **ansehen**, bevor es in einem Dokument bleibt. Erkennt man es nicht auf den ersten Blick,
  weglassen. Menschen, Gesichter und Tiere nicht selbst zeichnen.
- Fachliche Zeichnungen (Blüte, Stromkreis) der Lehrkraft als selbst gezeichnet nennen, damit sie sie
  prüft.

## 5. Fotos der Lehrkraft

`{"type": "foto", "pfad": "docs/schulgarten.jpg", "beschreibung": "Ein Hochbeet mit Salat", "quelle": "eigenes Foto", "breite_mm": 90}`

- JPEG oder PNG. `beschreibung` und `quelle` sind Pflicht; die Quelle steht klein unter dem Bild.
- Nur Dateien, die die Lehrkraft nennt oder die in `docs/` liegen. Keine Bilder aus dem Netz holen. Bei
  fremden Bildern die Lehrkraft nach Urheber und Lizenz fragen.
- Sind Kinder erkennbar, darauf hinweisen, dass dafür die Einwilligung nötig ist.
