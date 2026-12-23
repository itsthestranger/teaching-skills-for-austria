---
name: at-elternbrief
description: >
  Schreibt einen druckfertigen Elternbrief (Word, eine Seite) für Volksschule und Sekundarstufe I in
  Österreich, auf Deutsch und in einfacher Sprache, auf Wunsch mit Abschnitt zum Abtrennen: Ausflug,
  Wandertag, Projektwoche, Einladung zum Elternabend oder Schulfest, Ankündigung einer Schularbeit,
  neues Thema im Unterricht, Organisatorisches. Einsetzen, wenn eine Lehrkraft den Eltern oder
  Erziehungsberechtigten einer Klasse etwas mitteilen will. Diese Skill VOR jeder Rückfrage laden.
  NICHT für Briefe über ein einzelnes Kind (Verhalten, Leistung, Noten, Frühwarnung), nicht für
  Einwilligungen zu Fotos oder Daten, nicht für Übersetzungen, nicht für die Schularbeit selbst
  (dafür at-leistungsfeststellung) oder den Unterricht (dafür at-unterrichtsplanung).
license: Complete terms in LICENSE
---

# at-elternbrief

Ein Brief an alle Eltern einer Klasse. Er muss stimmen, auf eine Seite passen und auch von Eltern
verstanden werden, die noch Deutsch lernen. Deshalb entstehen immer zwei Fassungen mit denselben Angaben.

## 1. Grenzen

- **Nichts erfinden.** Fehlt ein Termin, ein Betrag oder ein Treffpunkt, bleibt eine Lücke zum Ausfüllen.
  Erlaubt ist ein Schlusssatz wie „Bei Fragen wenden Sie sich bitte an mich.“, aber keine zusätzliche Bitte an
  die Eltern. Nichts ergänzen, was nur wahrscheinlich ist: Jause, Regenschutz, Bankverbindung, Telefonnummer,
  Regeln der Schule. Solches in der Antwort vorschlagen, nicht in den Brief schreiben.
- **Kein einzelnes Kind.** Briefe über Verhalten, Leistung, Noten oder eine Frühwarnung nicht schreiben,
  auch nicht ohne Namen. Kurz sagen, warum (personenbezogen, teils mit Rechtsfolgen), und auf das Gespräch
  und die Vorlagen der Schule verweisen. Namen von Kindern nirgends übernehmen.
- **Keine Einwilligung** zu Fotos, Daten, Gesundheit oder Medikamenten: Dafür hat die Schule ein Formular.
  Den übrigen Brief trotzdem schreiben. Eine Anmeldung oder „gelesen“ im Abschnitt ist in Ordnung.
- **Nur Deutsch und einfaches Deutsch.** Wünscht die Lehrkraft eine andere Sprache: sagen, dass diese Skill nicht
  übersetzt, weil niemand die Übersetzung prüfen könnte, und die einfache Fassung anbieten.
- **Rechtliches** (Pflicht zur Teilnahme, Kostenersatz, Fristen) nicht behaupten.

## 2. Klären

Nötig sind **Anlass** und **Klasse**. Alles andere darf fehlen: sofort einen Entwurf mit Lücken machen und in
der Antwort nennen, was zu ergänzen ist, statt vorher viele Fragen zu stellen. Ein Datum ohne Jahr ist das
nächste, das kommt; das Jahr in der Antwort nennen. `briefdatum` nur angeben, wenn die Lehrkraft sagt, wann der
Brief hinausgeht, sonst bleibt eine Lücke; ebenso die Rückgabefrist. „Nächsten Freitag“ in ein Datum umrechnen und
ebenso nennen.

## 3. Auftrag schreiben

```json
{"anlass": "ausflug", "betreff": "Wandertag am 14. Mai", "schule": "Volksschule Musterdorf",
 "klasse": "3a", "briefdatum": "2027-05-03", "absender": "Maria Muster",
 "text": ["am Freitag, 14. Mai, wandern wir mit der Klasse auf den Schlossberg."],
 "text_einfach": ["wir machen einen Ausflug. Wir wandern auf den Schlossberg."],
 "angaben": {"datum": "Freitag, 2027-05-14", "beginn": "08:00", "ende": "12:30",
             "treffpunkt": {"text": "vor dem Haupteingang der Schule", "einfach": "bei der Schule, vor der Tür"},
             "kosten": 6, "mitnehmen": null},
 "schluss": ["Bei Fragen wenden Sie sich bitte an mich."],
 "schluss_einfach": ["Haben Sie Fragen? Bitte fragen Sie mich."],
 "abschnitt": {"bis": "2027-05-10",
               "text": {"text": "Ich habe den Brief zum Wandertag gelesen.", "einfach": "Ich habe den Brief gelesen."}}}
```

- `anlass`: `ausflug` (auch Wandertag, Projektwoche), `veranstaltung` (Elternabend, Fest), `schularbeit`
  (Ankündigung) oder `information` (alles andere). Davon hängt ab, welche Angaben erwartet werden;
  fehlende druckt das Programm als Lücke.
- `angaben`: `datum`, `datum_bis`, `treffzeit`, `beginn`, `ende`, `treffpunkt`, `ort`, `ziel`, `fach`, `stoff`, `kosten`,
  `bezahlung`, `mitnehmen`. `null` heißt: noch nicht bekannt, Lücke drucken. Trifft etwas nicht zu,
  gehört es in `"entfaellt": ["kosten"]`, aber nur, wenn die Lehrkraft das gesagt hat oder es sicher ist. Eigenes unter
  `"weitere": {"Busabfahrt": "7:45 Uhr"}`.
- Ein Datum ist `2027-05-14`, eine Uhrzeit `08:00`, Kosten sind eine Zahl in Euro. **Nennt die Lehrkraft einen
  Wochentag, gehört er dazu:** `"Freitag, 2027-05-14"`. Nur so fällt auf, wenn er nicht zum Datum passt. Sonst rechnet ihn
  das Programm.
- „Treffpunkt 7:30“ ist die `treffzeit`; `beginn` ist dann nicht nötig. Anzahlung und Zahlungsfrist stehen als
  Text in `bezahlung`; einen Restbetrag nicht selbst ausrechnen.
- Mehrtägig: `datum_bis` angeben. `beginn` und `ende` gelten dann für den ersten und den letzten Tag.
- Texte in `angaben` und `abschnitt` gelten für beide Fassungen, außer als `{"text": …, "einfach": …}`.
- `abschnitt` nur, wenn etwas zurückkommen soll. Sagt die Lehrkraft nicht, wofür, bestätigen die Eltern nur, dass
  sie den Brief gelesen haben; das in der Antwort nennen. In der einfachen Fassung heißt er „Zettel“. `text` ist der Satz über der Unterschrift; `auswahl` ergibt
  Kästchen, z. B. `["Ich komme.", "Ich kann nicht kommen."]`; `felder` ergibt Zeilen zum Ausfüllen,
  z. B. `["Anzahl der Personen"]`. Nur abfragen, was gebraucht wird, keine Gesundheitsdaten.
- Nach der Anrede geht es klein weiter („am Freitag …“), außer bei Hauptwörtern und „Sie“, „Ihr“.
- `"ki_hinweis": false` lässt „Mit KI erstellt.“ in der Fußzeile weg, wenn die Lehrkraft das will.

**Der Brief:** höflich, sachlich, zwei bis vier kurze Absätze. Das Wichtigste zuerst: was, wann, was die Eltern
tun sollen. Termin, Zeit und Kosten stehen in der Tabelle und werden im Text nicht wiederholt, höchstens
der Tag. Eltern mit „Sie“ ansprechen. Österreichisches Deutsch (Jänner, Jause, Hausübung,
Mitteilungsheft).

**Die einfache Fassung** sagt dasselbe, nichts weniger und nichts mehr:

- Ein Gedanke je Satz, höchstens zwölf Wörter, kein Nebensatz, wo es ohne geht.
- Häufige Wörter; Verben statt Hauptwörter („Sie bezahlen“, nicht „die Bezahlung erfolgt“). Kein Passiv, keine
  Redewendung, keine Abkürzung.
- Wörter der Schule, die Eltern kennen müssen, stehen lassen und kurz erklären: „Schularbeit: eine
  große Prüfung in der Klasse“.
- Was die Eltern tun sollen, steht in einem eigenen Satz: „Bitte unterschreiben Sie.“
- Erwachsene ansprechen, nicht Kinder.

**Neues Thema im Unterricht:** `information`; was die Kinder lernen, wozu, und ein bis drei Dinge, die zu Hause ohne
Material und Vorwissen gehen. Eltern sind keine Lehrkräfte: keine Erklärverfahren verlangen.
Gibt es eine Planung aus `at-unterrichtsplanung`, Inhalt daraus nehmen, aber in Alltagssprache.

## 4. Erzeugen und prüfen

```bash
python3 plugin/scripts/elternbrief.py auftrag.json -o brief.json
python3 plugin/skills/at-unterrichtsplanung/scripts/render_documents.py brief.json --format docx --outdir <ausgabeordner> --prefix wandertag_
```

Lehnt das Programm einen Auftrag ab (falscher Wochentag, Frist nach dem Termin), nennt es den Grund. Stammt
der Widerspruch von der Lehrkraft („Donnerstag, 14. Mai“, obwohl es ein Freitag ist), nicht selbst
entscheiden: das Datum als Lücke (`null`) drucken, den Tag auch im Text weglassen und mit beiden
Möglichkeiten nachfragen. Hinweise beheben oder der Lehrkraft nennen.

Dann selbst durchsehen:

1. **Jede Angabe im Brief** mit der Nachricht der Lehrkraft vergleichen. Steht etwas da, das sie nicht gesagt hat? Weg damit.
2. **Beide Fassungen nebeneinander:** Steht in der einfachen alles, was die Eltern tun müssen?
3. **Die fertigen Blätter ansehen,** sofern möglich (`soffice --headless --convert-to pdf`): je eine Seite, der
   Abschnitt unter der Unterschrift und nicht zerrissen. Zu lang: Text kürzen.

## 5. Antwort an die Lehrkraft

Kurz: die beiden Word-Dateien, dann **was noch auszufüllen ist**, dann was selbst angenommen wurde (Jahr,
Zweck des Abschnitts) und was nicht im Brief steht und warum. Die HTML-Dateien sind nur eine Vorschau. Höchstens ein Vorschlag, was noch in den Brief könnte. Daran erinnern, den Brief vor dem Austeilen zu
lesen; manche Schulen verlangen vorher das Einverständnis der Schulleitung.
