<p align="center">
  <img src="https://raw.githubusercontent.com/nadeo360/friedafetch-dropit/main/assets/logo@2x.png" alt="Frieda Drop It!" width="620">
</p>

<p align="center">
  <a href="https://github.com/nadeo360/friedafetch-dropit/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/nadeo360/friedafetch-dropit/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/nadeo360/friedafetch-dropit/actions/workflows/validate.yml"><img alt="hassfest & HACS" src="https://github.com/nadeo360/friedafetch-dropit/actions/workflows/validate.yml/badge.svg"></a>
  <a href="https://github.com/nadeo360/friedafetch-dropit/actions/workflows/security.yml"><img alt="Sicherheitsprüfungen" src="https://github.com/nadeo360/friedafetch-dropit/actions/workflows/security.yml/badge.svg"></a>
  <a href="https://github.com/nadeo360/friedafetch-dropit/releases"><img alt="Release" src="https://img.shields.io/github/v/release/nadeo360/friedafetch-dropit?display_name=tag"></a>
  <a href="https://github.com/nadeo360/friedafetch-dropit/blob/main/LICENSE"><img alt="MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
</p>

<p align="center"><a href="https://github.com/nadeo360/friedafetch-dropit/blob/main/README.md">English</a> · <b>Deutsch</b></p>

# Frieda Drop It! – Löschanträge an Datenhändler für Frieda

**Drop It** schickt Datenhändlern, Adresshändlern und Werbedaten-Firmen in deinem Namen Anträge nach der DSGVO:
Löschung (Art. 17), Widerspruch gegen Werbung und Profiling (Art. 21) und die Bitte, dich auf die interne
Sperrliste zu setzen. Danach behält Drop It die Fristen im Blick, erinnert, erkennt Antworten und Rückläufer und
legt dir einen fertigen Beschwerde-Entwurf hin, wenn eine Firma schweigt. Vom Umfang her erinnert das an Dienste wie
Incogni, läuft aber vollständig in deinem Home Assistant.

Drop It ist eine Erweiterung von [Frieda](https://github.com/nadeo360/friedafetch) und verschickt die Briefe über
das Mailkonto eines Frieda-Kontos – bei iCloud, Gmail, Telekom, GMX, WEB.DE, Posteo, mailbox.org oder jedem anderen
Anbieter, den Frieda anbindet. Ein zweites Passwort ist nicht nötig.

> **Nichts geht von allein hinaus:** Briefe verschickt Drop It erst, wenn du im Panel eine Runde startest (mit
> Rückfrage) oder eine einzelne Firma anstößt. Zum Ausprobieren gibt es einen **Testmodus** in den Optionen: Dann geht
> jeder Brief nur an dich selbst, mit dem echten Empfänger im Betreff.

## Was Drop It tut

1. **Firmenliste.** Rund 850 Firmen aus zwei offenen Quellen:
   - der Datenbank von [datenanfragen.de](https://github.com/datenanfragen/data) (CC0): europäische Adresshändler,
     Werbedaten-Firmen und Auskunfteien mit ihrem Datenschutz-Kontakt;
   - dem [kalifornischen Register der Datenhändler](https://cppa.ca.gov/data_broker_registry/) (amtliches
     Verzeichnis): rund 530 US-Datenhändler mit Kontakt-Adresse.

   Aufgenommen werden nur Firmen, die **ausschließlich** als Adresshandel, Werbedaten oder Auskunftei eingetragen
   sind. Plattformen, bei denen du ein Konto haben könntest (Google, Payback, Vergleichsportale, Shops), fehlen mit
   Absicht: Ein Löschantrag dort könnte dein Konto schließen.
2. **Runde starten („Aus!“).** Alle Firmen deiner Auswahl kommen in eine Warteschlange. Drop It schickt einzeln
   höchstens 20 Briefe pro Tag (einstellbar bis 50), nur zwischen 7 und 21 Uhr. So wirken die Briefe nicht wie
   Spam.
3. **Briefe.** Deutsch an deutschsprachige Firmen, sonst Englisch. Nicht-europäische Firmen werden auf Art. 3
   Abs. 2 DSGVO hingewiesen. **Auskunfteien** (z. B. SCHUFA) bekommen nur ein Auskunftsersuchen (Art. 15) und sind
   standardmäßig aus: Bei ihnen ist eine Löschung selten zulässig oder sinnvoll. Jeder Brief trägt ein Zeichen wie
   `[DI-7K3QPX]` im Betreff.
4. **Fristen.** Nach einem Monat ohne Antwort (Art. 12 Abs. 3 DSGVO) geht eine Erinnerung mit 14 Tagen Nachfrist
   hinaus. Bleibt auch die ohne Antwort, steht ein Beschwerde-Entwurf für die Aufsichtsbehörde bereit. Den schickst
   du selbst ab, Drop It versendet nie Beschwerden.
5. **Antworten.** Alle 30 Minuten sieht Drop It in allen Ordnern nach – Posteingang, Spam, Papierkorb und
   eigene Ordner, in die Regeln Mails verschieben; nicht in Gesendet, Entwürfe und Ausgang (bei Gmail genügen „Alle
   Nachrichten“, Spam und Papierkorb): Antworten erkennt es am Zeichen im Betreff oder
   an der Domain der Firma, an der Ticketnummer der Firma oder, bei Rückläufern, am Zeichen im zurückgekommenen Brief.
   Zugeordnete Mails liest Drop It lokal mit festen Regeln (keine KI, nichts verlässt Home Assistant):
   - **Eingangsbestätigungen** von Ticketsystemen („Request received“, „Ihre Nachricht ist bei uns eingegangen und wird
     unter der Ticketnummer … geführt“, automatisch gekennzeichnete Mails) zeigen **Eingang bestätigt**. Der Antrag läuft weiter, Frist und Erinnerung bleiben, die
     Ticketnummer merkt sich Drop It für spätere Antworten.
   - Bei **echten Antworten** schlägt Drop It ein Ergebnis vor – „gelöscht“, „keine Daten“ oder „abgelehnt“ – das du
     nach kurzem Lesen mit einem Klick übernimmst. Will die Firma eine Bestätigung (Link, Ausweis) oder verweist sie auf ein Formular oder eine Opt-out-Seite,
     landet die Firma bei **Braucht dich**. Drop It klickt nie Links an und schließt nichts von selbst ab.

   **Antwort lesen** und **Bestätigung lesen** zeigen dir die Mail als reinen Text – frisch aus dem Postfach geholt,
   auch wenn du sie inzwischen verschoben hast. Gespeichert werden nur Absender, Betreff, Ticketnummer und Vorschlag.
6. **Wiederholen.** Viele Händler kaufen Daten nach. Erledigte Firmen bekommen nach 6 Monaten (einstellbar, 0 = nie)
   automatisch einen neuen Brief.

## Die Frieda-Familie

| Modul | Wofür |
|---|---|
| [**Frieda**](https://github.com/nadeo360/friedafetch) (`friedafetch`) | MCP-Connector: gibt KI-Assistenten kontrollierten Zugriff auf Mail, Kalender, Kontakte und Notizen – bei iCloud, Gmail, Telekom, GMX, WEB.DE, Posteo, mailbox.org oder jedem IMAP-Anbieter. Grundlage der Erweiterungen. |
| [**Frieda Postfach**](https://github.com/nadeo360/friedafetch-mail) (`friedafetch_mail`) | Posteingangs-Automatik: Regeln mit Push, Belege, Pakete, Tagesüberblick, optionale KI-Sortierung. |
| [**Frieda Drop It!**](https://github.com/nadeo360/friedafetch-dropit) (`friedafetch_dropit`) | Löschanträge nach der DSGVO an Datenhändler: Versand in Runden, Fristen, Erinnerungen, Beschwerde-Entwürfe. |

Alle drei installierst du über den Marketplace (HACS). Die Erweiterungen hängen sich an ein Konto, das du in Frieda eingerichtet
hast, nutzen dessen Verbindung und zeigen im Panel dieselbe Kontoauswahl mit den Namen aus Frieda.

## Voraussetzungen

- Home Assistant 2026.10 oder neuer
- **Frieda 3.0 oder neuer** (`friedafetch`; bei älteren Versionen bittet eine Reparatur ums Update) mit einem Konto,
  in dem E-Mail eingeschaltet ist. Drop It nutzt dessen Verbindung und fragt selbst nie nach Login oder Passwort. Ist
  das Konto schreibgeschützt, verschickt Drop It nichts. Konten in Frieda ohne Drop It erscheinen in der Kontoauswahl
  des Panels mit *Einrichten*.

## Installation

1. Home Assistant 2026.11 oder neuer: [Dieses Repository im Marketplace öffnen](https://my.home-assistant.io/redirect/hacs_repository/?owner=nadeo360&repository=friedafetch-dropit&category=integration) oder Einstellungen → Marketplace → **Add from link** und `nadeo360/friedafetch-dropit` eingeben. Vor 2026.11: HACS → ⋮ → Benutzerdefinierte Repositories → `https://github.com/nadeo360/friedafetch-dropit`, Typ *Integration*.
2. **Frieda Drop It!** herunterladen und Home Assistant neu starten.
3. Einstellungen → Geräte & Dienste → Integration hinzufügen → **Frieda Drop It!**, Frieda-Konto wählen und deine
   Angaben eintragen.

**Manuell:** Das ZIP eines [Releases](https://github.com/nadeo360/friedafetch-dropit/releases) nach
`/config/custom_components/friedafetch_dropit/` entpacken und neu starten. `scripts/verify_release.sh` prüft vorher
Prüfsumme und signierte Herkunft (Sigstore). Beim Start vergleicht Drop It seine Dateien mit der Liste im Release
und meldet per Reparatur, wenn etwas fehlt oder nicht passt.

## Einrichtung und Optionen

| Bereich | Einstellung | Standard |
|---|---|---|
| Persönliche Angaben | Name, Anschrift, frühere Anschriften, weitere E-Mail-Adressen, Land | – |
| Welche Firmen | Europa, USA, Auskunfteien, Wiederholen nach … Monaten | an, an, aus, 6 |
| Versand und Testmodus | Testmodus (Briefe nur an mich), Briefe pro Tag (1–50) | aus, 20 |

Briefe pro Tag und Testmodus stellst du auch direkt im Panel unter **Einstellungen → Versand** ein, für jedes Konto
einzeln. Weniger Briefe am Tag wirken unauffälliger, die Runde dauert dafür länger.

Gib nur an, was die Firmen zum Finden deiner Daten brauchen. Ein Geburtsdatum fragt Drop It bewusst nicht ab: Fragt
eine Firma nach, entscheidest du im Einzelfall.

**Testmodus (optional).** Schaltest du ihn ein (Panel oder Optionen), geht jeder Brief an die Adresse des Frieda-Kontos,
mit dem Hinweis `[TEST → empfaenger@firma]` im Betreff – gut, um Briefe und Vorlagen erst an dir selbst zu prüfen.
Schaltest du ihn wieder aus, vergisst Drop It alle Testläufe – auch die Firmen, die eine Testrunde noch in der
Warteschlange hatte –, damit nichts als gesendet gilt, was nie eine Firma erreicht hat, und kein Testlauf echt
weitergeht. Ohne Testmodus fragt das Panel vor jeder Runde noch einmal nach, ob echte Briefe hinausgehen sollen.

## Panel

In der Seitenleiste erscheint **Frieda Drop It!** (nur für Admins), gebaut mit der Frieda-Design-Bibliothek. Hast du
Drop It für mehrere Frieda-Konten eingerichtet (je Konto ein Eintrag), wählst du das Konto oben rechts im Dropdown.

- **Übersicht:** Stand als Ring-Diagramm, Kennzahlen, Schaltfläche *Aus! – Runde starten*, *Nach Antworten suchen*,
  die **Warteschlange** in der Reihenfolge, in der die Briefe rausgehen (mit dem Grund, falls gerade nichts geht),
  und die nächsten **Fristen**.
- **Firmen:** alle Firmen mit Suche, Filter nach Stand und Region und aufklappbaren Zeilen mit Verlauf. Dort siehst
  du jeden Brief als Vorschau, hältst das Ergebnis fest (*Daten gelöscht*, *Keine Daten*, *Abgelehnt*), setzt zurück
  oder schließt eine Firma aus. *Jetzt senden* stellt eine einzelne Firma ganz nach vorn und schickt ihren Brief
  sofort, soweit Tageslimit, Versandzeit und die zwei Minuten Abstand zwischen zwei Briefen es erlauben; sonst geht
  er als Erstes raus, sobald sie es tun. Gut, um den Testmodus mit einem Brief statt einer ganzen Runde auszuprobieren.
- **Aufgaben:** was Drop It nicht allein kann: Antworten prüfen, Webformulare, Identitätsnachweise, Beschwerden.
- **Einstellungen:**
  - **Briefvorlagen:** Betreff und Text von Löschantrag, Auskunft und Erinnerung, jeweils Deutsch und Englisch, je
    Konto anpassbar. Platzhalter wie `{company}`, `{name}`, `{identity}` (Name, Anschriften, Mailadressen),
    `{territorial}` (Hinweis auf Art. 3 Abs. 2 DSGVO für Firmen außerhalb der EU), `{ref}` und `{sent_date}` fügst
    du per Klick ein. `{identity}` muss in Anträgen bleiben; das Zeichen `[DI-…]` hängt Drop It immer an den
    Betreff. Die Vorschau zeigt den Brief an eine Beispielfirma mit deinen Angaben. *Standard wiederherstellen*
    holt den mitgelieferten Text zurück.
  - **Firmenliste:** Stand, Anzahl, Herkunft und letzte Prüfung. *Auf Aktualisierung prüfen* lädt beide Quellen neu,
    baut die Liste nach denselben Regeln und zeigt, was neu ist, was entfällt und welche Adressen sich ändern.
    Erst *Übernehmen* macht sie gültig, für alle Konten. Firmen mit laufendem Antrag bleiben immer erhalten.

## Entitäten und Ereignisse

| Entität | Bedeutung |
|---|---|
| `sensor.drop_it_…_offene_antrage` | Gesendete Anträge, die auf Antwort warten |
| `sensor.drop_it_…_zu_erledigen` | Antworten, Formulare, Rückläufer, Beschwerden |
| `sensor.drop_it_…_erledigt` | Abgeschlossene Anträge |
| `sensor.drop_it_…_warteschlange` | Briefe, die noch hinausgehen |
| `button.drop_it_…_aus_runde_starten` | Startet eine Runde |
| `todo.drop_it_…_aufgaben` | Aufgaben; Abhaken schließt den Antrag ab („von Hand erledigt“) |

Aktion `friedafetch_dropit.start_round` (nur Admins). Ereignis `friedafetch_dropit_event` mit `type` =
`reply`, `acknowledged`, `overdue`, `failed` oder `round_done` und dem Namen der Firma, für eigene Automationen. Persönliche Daten
stehen nie im Ereignis.

## Grenzen

- Für US-Firmen gilt die DSGVO nur, soweit sie Daten von Menschen in der EU verarbeiten. Nicht alle antworten.
  Die US-Gesetze (CCPA, Kaliforniens Lösch-Portal DROP) gelten nur für Einwohner Kaliforniens.
- Firmen, die nur Webformulare annehmen oder einen Ausweis verlangen, landen als Aufgabe bei dir.
- Ob eine Antwort „gelöscht“ oder „abgelehnt“ bedeutet, entscheidest du. Drop It wertet Antworten nicht aus.
- Jeder Anbieter begrenzt den Versand pro Tag (iCloud etwa 1.000 Mails, Gmail etwa 500, andere oft weniger). Drop It
  bleibt weit darunter (Standard 20 am Tag, höchstens 50, mindestens zwei Minuten Abstand), deine normale Post läuft
  also weiter. Rückläufer von veralteten Adressen
  werden zu Aufgaben; viele davon in kurzer Zeit wären für den Ruf des Kontos das größere Risiko als die Menge.
- Auch im Testmodus schickt eine ganze Runde bis zum Tageslimit – nur an dich. Für einen ersten Versuch besser
  einzelne Firmen anstoßen.
- Drop It ist keine Rechtsberatung.

## Sicherheit und Datenschutz

Siehe [SECURITY.md](https://github.com/nadeo360/friedafetch-dropit/blob/main/SECURITY.md). Kurz: Deine Angaben bleiben in Home Assistant und sind in Diagnosedaten
ausgeblendet. Briefe gehen nur an Adressen aus der Firmenliste (mitgeliefert oder von dir nach Prüfung übernommen),
nie an Adressen aus eingehenden Mails.
Alle Panel-Befehle, die Aktion, die Schaltfläche und das Abhaken einer Aufgabe sind nur für Admins; die
Aufgabenliste nennt die Firma, nie den Betreff ihrer Antwort.

## Entwicklung

Wie du Fehler meldest, Ideen einbringst und Pull Requests schickst: [CONTRIBUTING.md](https://github.com/nadeo360/friedafetch-dropit/blob/main/CONTRIBUTING.md).
Die Architektur beschreibt das arc42-Dokument [docs/architecture.de.md](https://github.com/nadeo360/friedafetch-dropit/blob/main/docs/architecture.de.md).

```bash
git clone https://github.com/nadeo360/friedafetch ../friedafetch            # Frieda für die Tests
ln -s ../../friedafetch/custom_components/friedafetch custom_components/friedafetch
uv pip install -r requirements/test.txt -r requirements/lint.txt            # Python 3.14
pytest -q && ruff check custom_components tests scripts tools
python3 scripts/build_catalog.py --fetch       # Firmenliste neu erzeugen
python scripts/build_icons.py                  # Icons und Logos aus den SVGs (resvg-py, pillow)
```

Releases baut `scripts/release.py` (wie bei Frieda und Frieda Postfach): erst alle Prüfungen der CI lokal, dann
`main` und Tag, das ZIP mit signierter Herkunft und eine Prüfung des fertigen ZIPs.

## Hinweis zum Einsatz von KI

Dieses Projekt wurde mit Unterstützung von KI-Werkzeugen (Claude) entwickelt. Code, Texte und Briefe wurden
geprüft, bevor sie aufgenommen wurden.

## Rechtliche Hinweise

Siehe [NOTICE.md](https://github.com/nadeo360/friedafetch-dropit/blob/main/NOTICE.md): Herkunft und Lizenzen der Firmenliste, Haftung, Marken.

## Lizenz

MIT, siehe [LICENSE](https://github.com/nadeo360/friedafetch-dropit/blob/main/LICENSE). Die Firmenliste enthält Daten unter CC0-1.0 (datenanfragen.de) und amtliche Daten des
Staates Kalifornien.
