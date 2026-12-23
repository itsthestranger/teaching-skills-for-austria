# Qualitätsprüfung vor der Ausgabe

Gilt für alle Skills und ist Pflicht, sobald ein Schüler:innen-Dokument entsteht. Ohne
Schüler:innen-Dokument entfallen die Schritte A und B, Schritt C bleibt.

Der Grund: Ein Plan kann amtlich richtig verankert sein und trotzdem eine falsche Lösung, eine
unlösbare Aufgabe oder ein irreführendes Exit-Ticket enthalten. Wer die Aufgabe geschrieben hat,
übersieht solche Fehler leicht, weil die gemeinte Lösung schon im Kopf ist. Deshalb wird hier
zuerst gelöst und dann beurteilt.

## A. Maschinelle Prüfung

```bash
python3 plugin/scripts/pruefe_aufgaben.py <pfad>/lesson.json
```

Alle Meldungen beheben, dann erneut ausführen. Eine Rechnung in `pruefung` nie löschen oder
abschwächen, damit die Prüfung durchläuft: Zuerst klären, ob Aufgabe, Lösung oder Prüfung falsch ist.

## B. Blind lösen

1. Das Arbeitsblatt ohne Lösungen ausgeben:

   ```bash
   python3 plugin/scripts/pruefe_aufgaben.py <pfad>/lesson.json --aufgabenblatt
   ```

2. Alle Aufgaben lösen, ausschließlich mit diesem Text:
   - **Steht ein Agent-/Subagent-Werkzeug zur Verfügung**, einen frischen Agenten beauftragen. Er
     bekommt nur die Ausgabe aus Punkt 1 im Auftrag selbst, keinen Dateipfad und keinen Hinweis auf
     die Lösung. Auftrag: „Löse jede Aufgabe so, wie sie dasteht. Gib je Aufgabenschlüssel `ergebnis`
     an, kurz und in der verlangten Form. Trage bei `unklar` ein, was fehlt, mehrdeutig ist oder
     sich widerspricht; sonst bleibt es leer. Dass du nicht zeichnen kannst, ist keine
     Unklarheit: beschreibe, was einzutragen wäre. Antworte nur mit JSON:
     `{"p1": {"ergebnis": "…", "unklar": ""}}`“
   - **Sonst** selbst lösen, von Grund auf und schriftlich, ohne auf `loesung` zurückzugreifen. Das
     ist die schwächere Variante; in der Antwort an die Lehrkraft nicht als unabhängige Prüfung
     bezeichnen.
3. Die Antworten als `blindloesung.json` neben der Materialdatei speichern und vergleichen:

   ```bash
   python3 plugin/scripts/pruefe_aufgaben.py <pfad>/lesson.json --blind <pfad>/blindloesung.json
   ```

4. Jede Abweichung und jede Unklarheit klären. Liegt es an der Aufgabe, die Aufgabe ändern; liegt es
   an der Lösung, die Lösung ändern; hat sich nur der blinde Durchgang geirrt, das durch Nachrechnen
   zeigen. Ist eine gemeldete Unklarheit Absicht (eine Division mit Rest), `unklar` in
   `blindloesung.json` leeren und der Lehrkraft die Stelle nennen. Bei „von Hand vergleichen“ selbst entscheiden, ob beide Antworten dasselbe aussagen. Der Befehl
   endet dabei mit Status 0; erledigt ist der Schritt erst, wenn jede dieser Aufgaben entschieden ist.

## C. Kritisch durchsehen

Die Materialdatei jetzt lesen wie eine erfahrene Kollegin, die sie morgen unterrichten muss. Je
Punkt eine Stelle im Material suchen, die ihn belegt oder widerlegt. „Passt“ ohne Stelle zählt nicht.

Steht ein Agent-/Subagent-Werkzeug zur Verfügung, dafür einen zweiten frischen Agenten beauftragen, der
nur liest: Er bekommt den Pfad der Materialdatei, die Punkte 1 bis 15 und den Auftrag, nur echte
Mängel zu nennen, die schwersten zuerst, je mit Zitat, Folge im Unterricht und Ersatztext. Wer das
Material nicht geschrieben hat, findet deutlich mehr. Jeden Vorschlag prüfen, bevor er übernommen wird.

**Aufgaben**

1. **Falscher Weg, richtige Antwort?** Für jede Aufgabe die typischen Fehlstrategien durchspielen.
   Führt eine davon zum richtigen Ergebnis, die Zahlen, Wörter oder Beispiele ändern. Achtung bei
   Reihen: Gewinnt immer die größere Zahl oder stimmt immer die erste Aussage, fällt der Fehler nie auf.
2. **Nichts vorwegnehmen:** Kein Beispiel an der Tafel, kein Hinweis und keine Abbildung zeigt die
   Lösung einer Aufgabe, die danach kommt.
3. **Aussagen beurteilen:** Bei „Hat Mia recht?“ prüfen, ob die Aussage selbst, ihre Begründung oder
   beides falsch ist. Lösung, Hinweis und Einordnung müssen genau dazu passen.
4. **Exit-Ticket:** Es prüft die Zielkompetenz, nicht nur einen Teilschritt, und wird einzeln
   bearbeitet. Jede zu erwartende Antwort passt in genau eine Kategorie. Eingeordnet wird nach der
   Begründung: Eine richtige Wahl mit falscher Begründung ist nicht „Verstanden“.
5. **Schwierigkeiten:** Jede genannte Schwierigkeit kommt in mindestens einer Aufgabe wirklich vor und
   ist in sich schlüssig.
6. **Anspruch:** Die Aufgaben üben, was das Exit-Ticket verlangt, und nehmen den entscheidenden Schritt
   nicht ab. Mindestens eine Aufgabe verlangt Begründen, Vergleichen oder eigenes Entscheiden.

**Durchführbarkeit**

7. **Material:** Alles, was der Plan erwähnt, liegt bei oder ist in einer Schule üblich. Nichts
   ankündigen, was nicht mitgeliefert wird.
8. **Zeit:** Aufgaben je Phase zählen und Minuten je Aufgabe schätzen. Die Summe der Phasen ergibt die
   Dauer. Im Zweifel eine Aufgabe streichen oder als „Für Schnelle“ kennzeichnen.
9. **Hilfen:** Jede vorgeschlagene Hilfe führt bei dieser Aufgabe wirklich weiter. Eine Zeichnung hilft
   nicht, wenn der Unterschied zu klein zum Ablesen ist.
10. **Übereinstimmung:** Zahlen, Namen, Nummern und Aufgabentexte sind in allen Dokumenten gleich.

**Sprache und Fairness**

11. **Arbeitsanweisungen:** Kurze Sätze, ein Auftrag pro Satz, bekannte Wörter. Neue Fachwörter werden
   erklärt.
12. **Österreichisches Deutsch und Schulsystem:** z. B. Jänner, heuer, Schularbeit, Schulstufe,
    Mittelschule. Keine Begriffe aus deutschen Bundesländern.
13. **Kontexte:** glaubwürdig für Kinder in Österreich, ohne Klischees und ohne Beschämung. Kein Kind
    muss Privates preisgeben.
14. **Lesetexte:** Jede Frage lässt sich mit dem Text beantworten, und zwar nicht schon ohne ihn. Länge
   und Satzbau passen zur Schulstufe. Keine leichtere Fassung verlangt mehr als eine schwerere.
15. **Fachliche Richtigkeit:** Jede Sachaussage prüfen. Was nicht sicher ist, streichen oder in der
    Antwort als „bitte prüfen“ nennen.

Gefundene Mängel beheben und danach A erneut ausführen. Wurde eine Aufgabe geändert, auch B für diese
Aufgabe wiederholen. Höchstens zwei volle Durchgänge; was dann noch offen ist, der Lehrkraft offen
nennen, statt es zu verschweigen.

## D. Ausgabe ansehen

Nach dem Rendern, sofern ein Werkzeug zum Ansehen vorhanden ist: Arbeitsblatt und Lösungsblatt öffnen.
Prüfen, ob Brüche und Abbildungen richtig gezeichnet sind, nichts abgeschnitten ist und jede Aufgabe
bei ihrem Schreibplatz steht. Bei Figuren, die verglichen oder gemessen werden, stimmt das
Größenverhältnis. Jedes Bild zeigt wirklich das Wort, für das es steht, und ein Kind erkennt es. Enthält die Ausgabe `[Abbildung fehlerhaft: …]`, ist sie nicht fertig; der Renderer endet dann mit einem Fehler.
Wird hier noch etwas an Aufgabe, Lösung oder Zahlen geändert, A und für diese Aufgabe B wiederholen
und neu rendern.

## E. Was die Lehrkraft erfährt

In zwei bis drei Sätzen: was geprüft wurde, was dabei geändert wurde und was noch offen ist. Zum
Beispiel: „Alle fünf Aufgaben wurden ohne Lösungsblatt nachgerechnet, die Ergebnisse stimmen überein.
Aufgabe 2 hat neue Zahlen, weil auch ein falscher Weg zur richtigen Antwort geführt hätte. Bitte
prüfen Sie, ob 15 Minuten für Ihre Klasse reichen.“ Nie behaupten, das Material sei fehlerfrei. Die
Prüfung ersetzt den Blick der Lehrkraft nicht.
