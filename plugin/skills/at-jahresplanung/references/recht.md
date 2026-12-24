# Rechtliche Grundlagen der Jahresplanung

Quelle: Lehrplan der Volksschule (NOR40271469), Lehrpläne der Mittelschulen (NOR40271471), Lehrplan der AHS (Anlage A,
NOR40264238, gültig bis 31. 8. 2027, und NOR40281732, gültig ab 1. 9. 2027; in allen Punkten hier gleich),
Schulunterrichtsgesetz (SchUG), Schulzeitgesetz 1985 (SchZG) und die Schulzeitgesetze der Länder, gelesen im RIS am 24. 12. 2026. Von der AHS ist nur die Unterstufe erfasst. Zusammengefasst, nur Text in
Anführungszeichen ist wörtlich; keine Rechtsauskunft. Verbindlich ist das Gesetzblatt. Nicht geprüft sind Erlässe,
Dienstrecht, Sonderformen und schulautonome Regelungen.

## Planung

| Regel | Fundstelle |
|---|---|
| „Die Unterrichtsplanung beginnt mit einer Jahresplanung, die bei Bedarf adaptiert wird.“ | Lehrplan VS, MS und AHS, je 3. Teil |
| Mittelschule und AHS: Im Lauf des Schuljahres kommen mittel- und kurzfristige Planungen dazu | Lehrplan MS und AHS, je 3. Teil |
| Die Planung berücksichtigt die Kompetenzen und die Bildungsstandards | SchUG § 17 Abs. 1a Z 3 |
| Die Lehrkraft arbeitet eigenständig und verantwortlich und festigt den Lehrstoff durch Übungen | SchUG § 17 Abs. 1 |

- **Inhalt und Form** einer Jahresplanung geben die gelesenen Texte nicht vor. Ob eine Schule sie schriftlich oder in einer
  bestimmten Vorlage verlangt, weiß die Schule.
- **Reihenfolge:** Der Lehrplan legt keine Reihenfolge fest und verteilt keinen Stoff auf Semester, Monate oder Jahreszeiten.
  Nicht schreiben, er „erlaube“ eine freie Reihenfolge.
- **Wiederholung** ist verlangt, aber ohne Stundenzahl. In Mathematik (Mittelschule, AHS) heißt es: „Die aufbauende Struktur
  der Mathematik erfordert das Wiederholen und Festigen des Vorwissens“. Pufferzeit kommt nicht vor; sie ist ein Rat, keine
  Vorschrift.
- **Schularbeiten:** Die Anzahl steht in `plugin/skills/at-leistungsfeststellung/references/recht.md`.
- **Gesperrte Termine:** Die Schulleitung muss einen Termin ablehnen, der direkt auf mindestens drei schulfreie Tage
  hintereinander (das Wochenende zählt mit) oder auf eine mehrtägige Schulveranstaltung folgt; aus besonderen Gründen kann sie
  zustimmen. An allgemeinbildenden Schulen sind außerdem höchstens eine Schularbeit am Tag und zwei in der Woche erlaubt und keine ab der
  fünften Unterrichtsstunde (Leistungsbeurteilungsverordnung § 7 Abs. 7 lit. a und b, gelesen am 24. 12. 2026). Den ersten Punkt
  prüft das Programm, den zweiten kann es nicht prüfen, weil es die anderen Fächer nicht kennt.

## Wie verbindlich sind die Anwendungsbereiche?

| Fach | Status |
|---|---|
| Mathematik MS, AHS | verbindlich, außer den mit „allenfalls“ gekennzeichneten Inhalten |
| Deutsch MS, AHS | „sind verbindlich zu behandeln“ |
| Englisch MS, AHS | „haben repräsentativen Charakter“: Themenfelder als Beispiele |
| Deutsch VS | „werden schulstufenspezifisch und schülerinnen- und schülerorientiert ausgewählt“ |
| Sachunterricht VS | keine Aussage gefunden |
| Mathematik VS | gibt es nicht, nur Kompetenzbeschreibungen |

**Geometrisches Zeichnen** in der 3. und 4. Klasse Mathematik: In der **Mittelschule** gehört die Kompetenz dazu. Es „ist im
Pflichtgegenstand Mathematik zu integrieren“, außer die Schule führt es als eigenen Pflichtgegenstand (Lehrplan MS, 6. Teil,
Fußnoten zu den Stundentafeln). Im Auftrag heißt das `"gz_eigenes_fach": true`. An der **AHS** gilt sie nur, wenn die Schule Geometrisches
Zeichnen integriert unterrichtet.

## Wochenstunden (Stundentafeln, je 6. Teil)

Werte ohne schulautonome Änderung, 1. bis 4. Stufe. **Immer von der Lehrkraft bestätigen lassen.**

| Schulart | Deutsch | Mathematik | Englisch (Lebende Fremdsprache) | Sachunterricht |
|---|---|---|---|---|
| Volksschule | 7 / 7 / 7 / 7 | 4 / 4 / 4 / 4 | integriert / integriert / 1 / 1 | 3 / 3 / 3 / 3 |
| Mittelschule | 4 / 4 / 4 / 4 | 4 / 4 / 4 / 3 | 4 / 4 / 3 / 3 | – |
| Gymnasium | 4 / 4 / 4 / 4 | 4 / 4 / 3 / 3 | 4 / 4 / 4 / 3 | – |
| Realgymnasium | 4 / 4 / 4 / 4 | 4 / 4 / 4 / 3 | 4 / 4 / 3 / 3 | – |
| Wirtschaftskundliches Realgymnasium | 4 / 4 / 4 / 4 | 4 / 4 / 3 / 3 | 4 / 4 / 3 / 3 | – |

Volksschulen dürfen je Schulstufe um höchstens eine Wochenstunde abweichen, insgesamt um höchstens vier. In Mittelschule
und AHS verteilt die Schule die Stunden selbst auf die Klassen.

## Schulkalender

`plugin/scripts/schulkalender.py` rechnet nach diesen Regeln.

| Regel | Fundstelle |
|---|---|
| Beginn: erster Montag im September (Burgenland, Niederösterreich, Wien), sonst zweiter Montag | SchZG § 2 Abs. 1 |
| Semesterferien, eine Woche: ab dem ersten (Niederösterreich, Wien), zweiten (Burgenland, Kärnten, Salzburg, Tirol, Vorarlberg) oder dritten Montag im Februar (Oberösterreich, Steiermark) | SchZG § 2 Abs. 2 Z 1 |
| Hauptferien: ab dem Samstag von 28. 6. bis 4. 7. (Burgenland, Niederösterreich, Wien), sonst von 5. bis 11. 7. | SchZG § 2 Abs. 2 Z 2 |
| Frei: Samstage, Sonntage, Feiertage, Allerseelen, 27. bis 31. Oktober, 24. Dezember bis 6. Jänner (23. Dezember, wenn Montag), Samstag vor Palmsonntag bis Ostermontag, Samstag vor Pfingsten bis Pfingstmontag | SchZG § 2 Abs. 4 |
| Schulautonom frei (AHS): höchstens zwei Tage, wenn der 26. Oktober ein Sonntag ist, drei bei Montag oder Samstag, sonst vier. Volksschule und Mittelschule: ein Tag weniger, solange es Herbstferien gibt | SchZG § 2 Abs. 5, § 8 Abs. 5 |

Diese Regeln gelten unmittelbar nur für die AHS. Für **öffentliche Volks- und Mittelschulen** gilt das Landesgesetz. Es stimmt
damit überein, bis auf diese Punkte:

| Land | Zusätzlich frei oder anders | Fundstelle |
|---|---|---|
| Burgenland | 11. November | Bgld. PflSchG § 48 (LBG40024839) |
| Kärnten | 10. Oktober, 19. März | K-SchG § 74 (LKT40016992) |
| Niederösterreich | 15. November | NÖ PflSchG § 83 (LNO40062503) |
| Oberösterreich | 4. Mai; der 23. Dezember als Montag nur durch Verordnung | Oö. SchZG § 2 (LOO40023614) |
| Salzburg | 24. September | SchulzeitG 2018 § 2 (LSB40025996) |
| Steiermark | 19. März; Freitag nach Christi Himmelfahrt und nach Fronleichnam, wenn der Samstag frei ist (Tausch durch Verordnung möglich) | Schulzeit-AusfG § 2 (LST40029542) |
| Tirol | 19. März | SchOG 1991 §§ 109, 110 (LTI40047583, LTI40047584) |
| Vorarlberg | 19. März; 7. Jänner, wenn Freitag | PflSchZG §§ 2, 3 (LVB40040739, LVB40042855) |
| Wien | 15. November | WrSchG § 56 (LWI40015345) |

## Grenzen des Kalenders

- **Semesterferien können um eine Woche verlegt werden.** Für die AHS verordnet das der Minister (Bundesgesetzblatt), für Volks-
  und Mittelschulen die Bildungsdirektion in ihrem eigenen Verordnungsblatt (Bildungsdirektionen-Einrichtungsgesetz § 34). Das
  steht auf ihrer Website, nicht im RIS.
- **Februar 2027:** in Salzburg, Tirol und Vorarlberg ab 15. 2. statt ab 8. 2.
  - AHS: BGBl. II Nr. 343/2025 (Salzburg), 322/2025 (Tirol), 297/2025 (Vorarlberg).
  - Volks- und Mittelschulen: Verordnung der Bildungsdirektion Salzburg vom 17. 4. 2026 (Nr. 22); Verordnungsblatt der
    Bildungsdirektion Vorarlberg 2025 Nr. 17.
  - Volks- und Mittelschulen in Tirol: keine Verordnung gefunden. Der Ferienkalender im Verordnungsblatt der Bildungsdirektion
    Tirol 2026, Stück II, nennt aber den 15. 2. Das Programm nimmt ihn an und sagt dazu, dass er nicht bestätigt ist.
- **Februar 2028:** Am 24. 12. 2026 war keine Verlegung zu finden, weder im RIS noch in den Verordnungsblättern der
  Bildungsdirektionen Salzburg, Tirol und Vorarlberg; die der anderen Länder wurden nicht gelesen. Sie kann noch kommen: für die AHS bis 31. 12. 2026
  („vor Beginn des Kalenderjahres zu erlassen, das den Semesterferien vorangeht“, SchZG § 2 Abs. 2a). Dieselbe Frist gilt für
  Volks- und Mittelschulen in Kärnten, Niederösterreich, Oberösterreich, Vorarlberg und Wien. Die Gesetze von Salzburg und
  Tirol nennen keine Frist. Burgenland und Steiermark sehen dort keine Verlegung vor.
- **AHS:** Das Gesetz nennt den Festtag des Landespatrons ohne Datum. Das Programm nimmt die Tage aus der Tabelle oben.
- **Nicht berechenbar:** schulautonome Tage, von der Bildungsdirektion freigegebene Tage, ein freier 23. Dezember oder
  7. Jänner für einzelne Schulen, Entfall der Herbstferien, Schulsamstage, Schließungen, Abweichungen an Privatschulen.
- Deshalb gehört zu jeder Planung der Satz: Termine mit dem Kalender der Schule vergleichen.
