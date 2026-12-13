# Security

*English · [Deutsch weiter unten](#sicherheit)*

## Reporting a vulnerability

Please do **not** open public issues for security problems. Use GitHub's private reporting instead:
**Security → Report a vulnerability** in this repository. You will get a response within 7
days.

## Supported versions

Only the latest release is supported, together with the latest release of Frieda.

## Security model

Drop It writes formal letters in the user's name to several hundred companies. The model is built around that fact.

- **No own credentials or endpoints.** Drop It reuses the mail account of a Frieda account (its own IMAP connection
  from Frieda's `mail_factory`); the Apple ID and the app-specific password stay in Frieda's config entry. It opens no
  HTTP endpoint of its own.
- **Respects Frieda's switches.** With e-mail switched off in the Frieda account, Drop It neither sends nor reads.
  With Frieda's read-only mode on, it sends nothing.
- **Nothing on its own.** Setting up sends nothing. Letters go out only after the user starts a round in the panel
  (confirmed in a dialog naming the daily limit) or pushes a single company. An optional test mode sends every letter
  to the user's own address instead; switching it off forgets all test records, including companies a test round
  still had queued, so a test run never carries on for real.
- **Fixed recipients.** Letters go only to the contact address of a company in the catalogue: the shipped one
  (`data/brokers.json`, built by `scripts/build_catalog.py` from open sources, reviewed as a diff in the repository) or
  an update the user applied in the panel after seeing every changed address.
  No address is ever taken from an incoming mail, a reply or a web page. Complaints to authorities are only drafts;
  Drop It never sends them.
- **Rate limits.** At most `daily_limit` letters per 24 hours (default 20, hard maximum 50), one per three-minute
  tick, only between 07:00 and 21:00. After a send error sending pauses for 30 minutes; after three failed attempts
  the request is marked failed instead of retried forever.
- **No platforms with user accounts.** The catalogue only takes companies listed exclusively as address brokers, ad
  data companies or credit agencies, so an erasure request cannot close one of the user's own accounts (Google,
  Payback, shops). Credit agencies only get access requests, never erasure requests.
- **Data minimisation.** The letters contain name, address, optional former addresses and e-mail addresses – what a
  company needs to find the data. No date of birth, no ID document. The person's details are stored in the config
  entry's options (like every Home Assistant credential, in `.storage`), the requests in
  `.storage/friedafetch_dropit.<entry>` (written with private permissions). Removing the entry removes both.
- **Reading mail.** The reply scan reads sender and subject of recent messages in the account's folders except sent mail, drafts and the outbox (Frieda's search), never the
  content – except for bounces from `mailer-daemon`/`postmaster`, whose text is searched for the reference. Subjects of
  replies are stored (at most 200 characters) and shown escaped in the panel; Frieda's injection check marks
  suspicious ones. A mail matched to a company is read once more, locally, by fixed rules (`classify.py`: confirmation
  of receipt, ticket number, suggested outcome); only the result is stored, never the text, and links are never
  followed. *Read reply* (admins only) fetches one reply's text when you open it, shows it as escaped plain
  text without links or images and stores nothing of it.
- **Admins only.** The sidebar panel, all websocket commands (`friedafetch_dropit/*`) and the action
  `friedafetch_dropit.start_round` require an administrator. Inputs are validated by schema (fixed action names and
  outcomes); text fields are limited to 500 characters.
- **Diagnostics** leave out name, addresses, e-mail addresses, the account, references, reply senders and subjects and
  error texts; they contain counts and options only.
- **Events** (`friedafetch_dropit_event`) contain the company's name and the kind of event, never personal data.

- **Updating the list.** *Check for an update* downloads only from two fixed HTTPS addresses (the datenanfragen.de
  archive on GitHub and the CPPA registry), at most 20 MB each, reads the archive in memory (only
  `companies/*.json`, nothing written to disk) and builds the list with the same rules as the script. A result with
  fewer than 300 companies is rejected. Nothing changes until the user applies it; companies with running requests are
  never dropped.
- **Letter templates.** Placeholders are filled by a plain substitution of known names – no `str.format`, so a
  template cannot reach into Python objects. Unknown placeholders are refused, the identity block must stay in
  requests, the reference is always added to the subject; subject and text are length-limited.

### Threat model (short)

| Threat | Countermeasure |
|---|---|
| A bug or a wrong option sends hundreds of letters at once | Nothing without a round started by the user (confirmed), optional test mode, daily limit with hard maximum, one letter per tick, send window |
| A reply tricks Drop It into writing to someone else | Recipients come only from the catalogue; replies only change the status |
| An erasure request closes the user's own account | Mixed-category companies are excluded when the catalogue is built; a test guards it |
| Personal data leaks through diagnostics, logs or events | Redaction in diagnostics (tested), no personal data in logs or events |
| A non-admin user triggers letters | Admin-only panel, websocket commands and action |
| A manipulated catalogue redirects letters | Shipped list reviewed in the repository; updates only from fixed source URLs, shown as a diff of every changed address and applied only by the user |
| A manipulated source empties the list | Results with fewer than 300 companies are rejected; companies with requests always stay |
| A template runs code or leaks data | Plain substitution of six known placeholders, no format strings, admin-only editing |

## Checks in the repository

Ruff (including the bandit rules `S`), pytest with coverage floors, hypothesis fuzzing of the reference parser, and
the same CI, CodeQL, Scorecard and release attestation as the other Frieda repositories. Release zips carry an
`integrity.json`; on start Drop It compares its files with it and raises a repair when they differ.

---

# Sicherheit

## Sicherheitslücke melden

Bitte **keine** öffentlichen Issues für Sicherheitsprobleme. Nutze GitHubs private Meldung: **Security → Report a
vulnerability** in diesem Repository. Du bekommst innerhalb von 7 Tagen eine Antwort.

## Unterstützte Versionen

Nur die neueste Version, zusammen mit der neuesten Version von Frieda.

## Sicherheitsmodell

Drop It schreibt in deinem Namen förmliche Briefe an mehrere hundert Firmen. Darauf ist das Modell ausgelegt.

- **Keine eigenen Zugangsdaten oder Endpunkte.** Drop It nutzt das Mailkonto eines Frieda-Kontos (mit eigener
  IMAP-Verbindung aus Friedas `mail_factory`); Apple-ID und App-Passwort bleiben in Friedas Konfiguration. Es öffnet
  keinen eigenen HTTP-Endpunkt.
- **Achtet Friedas Schalter.** Ist E-Mail im Frieda-Konto aus, sendet und liest Drop It nichts. Ist Friedas
  Schreibschutz an, sendet es nichts.
- **Nichts von allein.** Die Einrichtung verschickt nichts. Briefe gehen erst hinaus, wenn du im Panel eine Runde
  startest (bestätigt in einem Dialog mit dem Tageslimit) oder eine einzelne Firma anstößt. Ein optionaler Testmodus
  schickt stattdessen jeden Brief an deine eigene Adresse; beim Ausschalten werden alle Testläufe vergessen, auch
  Firmen, die eine Testrunde noch in der Warteschlange hatte – ein Testlauf geht nie echt weiter.
- **Feste Empfänger.** Briefe gehen nur an die Kontaktadresse einer Firma aus der Liste: der mitgelieferten
  (`data/brokers.json`, erzeugt von `scripts/build_catalog.py` aus offenen Quellen, im Repository als Diff prüfbar)
  oder einer Aktualisierung, die der Nutzer im Panel übernommen hat, nachdem er jede geänderte Adresse sehen konnte. Nie wird eine Adresse aus einer eingehenden Mail, einer Antwort oder einer Webseite übernommen.
  Beschwerden an Behörden sind nur Entwürfe; Drop It verschickt sie nie.
- **Begrenzungen.** Höchstens `daily_limit` Briefe in 24 Stunden (Standard 20, festes Maximum 50), einer pro
  3-Minuten-Takt, nur zwischen 7 und 21 Uhr. Nach einem Sendefehler pausiert der Versand 30 Minuten; nach drei
  Fehlversuchen gilt der Antrag als fehlgeschlagen statt endlos wiederholt zu werden.
- **Keine Plattformen mit Nutzerkonten.** Die Liste enthält nur Firmen, die ausschließlich als Adresshandel,
  Werbedaten oder Auskunftei eingetragen sind. Ein Löschantrag kann so keines deiner eigenen Konten schließen
  (Google, Payback, Shops). Auskunfteien bekommen nur Auskunftsersuchen, nie Löschanträge.
- **Datensparsamkeit.** Die Briefe enthalten Name, Anschrift, optional frühere Anschriften und E-Mail-Adressen – was
  eine Firma zum Finden der Daten braucht. Kein Geburtsdatum, kein Ausweis. Deine Angaben liegen in den Optionen des
  Eintrags (wie alle Zugangsdaten in Home Assistant in `.storage`), die Anträge in
  `.storage/friedafetch_dropit.<eintrag>` (mit privaten Dateirechten). Das Entfernen des Eintrags entfernt beides.
- **Mail lesen.** Die Suche nach Antworten liest Absender und Betreff neuer Mails in den Ordnern des Kontos außer Gesendet, Entwürfe und Ausgang (Friedas Suche), nie
  den Inhalt – außer bei Rückläufern von `mailer-daemon`/`postmaster`, deren Text nach dem Zeichen durchsucht wird.
  Betreffs von Antworten werden gespeichert (höchstens 200 Zeichen) und im Panel maskiert angezeigt; Friedas
  Injection-Prüfung markiert verdächtige. Eine einer Firma zugeordnete Mail liest Drop It zusätzlich lokal mit festen
  Regeln (`classify.py`: Eingangsbestätigung, Ticketnummer, Ergebnis-Vorschlag); gespeichert wird nur das Ergebnis, nie
  der Text, und Links werden nie aufgerufen. *Antwort lesen* (nur Admins) holt den Text einer Antwort, wenn du sie
  öffnest, zeigt ihn maskiert als reinen Text ohne Links und Bilder und speichert nichts davon.
- **Nur Admins.** Panel, alle Websocket-Befehle (`friedafetch_dropit/*`) und die Aktion
  `friedafetch_dropit.start_round` verlangen Admin-Rechte. Eingaben werden per Schema geprüft (feste Aktionen und
  Ergebnisse); Textfelder sind auf 500 Zeichen begrenzt.
- **Diagnosedaten** lassen Name, Anschriften, E-Mail-Adressen, das Konto, Zeichen, Absender und Betreffs von
  Antworten und Fehlertexte weg; sie enthalten nur Zählungen und Optionen.
- **Ereignisse** (`friedafetch_dropit_event`) enthalten den Namen der Firma und die Art des Ereignisses, nie
  persönliche Daten.

- **Liste aktualisieren.** *Auf Aktualisierung prüfen* lädt nur von zwei festen HTTPS-Adressen (dem Archiv von
  datenanfragen.de auf GitHub und dem CPPA-Register), je höchstens 20 MB, liest das Archiv im Speicher (nur
  `companies/*.json`, nichts landet auf der Platte) und baut die Liste nach denselben Regeln wie das Skript. Ein
  Ergebnis mit weniger als 300 Firmen wird verworfen. Nichts ändert sich, bevor der Nutzer übernimmt; Firmen mit
  laufendem Antrag fallen nie heraus.
- **Briefvorlagen.** Platzhalter werden durch einfaches Ersetzen bekannter Namen gefüllt – kein `str.format`, eine
  Vorlage kann also nicht in Python-Objekte greifen. Unbekannte Platzhalter werden abgewiesen, der Identitätsblock
  muss in Anträgen bleiben, das Zeichen kommt immer in den Betreff; Betreff und Text sind in der Länge begrenzt.

### Bedrohungsmodell (kurz)

| Bedrohung | Gegenmaßnahme |
|---|---|
| Ein Fehler oder eine falsche Option verschickt Hunderte Briefe auf einmal | Nichts ohne eine vom Nutzer gestartete (bestätigte) Runde, optionaler Testmodus, Tageslimit mit festem Maximum, ein Brief pro Takt, Versandfenster |
| Eine Antwort bringt Drop It dazu, an jemand anderen zu schreiben | Empfänger kommen nur aus der Liste; Antworten ändern nur den Stand |
| Ein Löschantrag schließt ein eigenes Konto | Firmen mit gemischten Kategorien werden beim Bau der Liste ausgeschlossen; ein Test sichert das ab |
| Persönliche Daten gelangen in Diagnosedaten, Logs oder Ereignisse | Ausblenden in Diagnosedaten (getestet), keine persönlichen Daten in Logs oder Ereignissen |
| Ein Nicht-Admin löst Briefe aus | Panel, Websocket-Befehle und Aktion nur für Admins |
| Eine manipulierte Liste leitet Briefe um | Mitgelieferte Liste im Repository geprüft; Aktualisierungen nur von festen Quell-URLs, mit jeder geänderten Adresse angezeigt und nur vom Nutzer übernommen |
| Eine manipulierte Quelle leert die Liste | Ergebnisse mit weniger als 300 Firmen werden verworfen; Firmen mit Anträgen bleiben immer |
| Eine Vorlage führt Code aus oder gibt Daten preis | Einfaches Ersetzen von sechs bekannten Platzhaltern, keine Format-Strings, Bearbeiten nur für Admins |

## Prüfungen im Repository

Ruff (inklusive der Bandit-Regeln `S`), pytest mit Mindestabdeckung, Hypothesis-Fuzzing des Zeichen-Parsers sowie
dieselbe CI, CodeQL, Scorecard und Release-Attestierung wie in den anderen Frieda-Repositories. Release-ZIPs enthalten
eine `integrity.json`; beim Start vergleicht Drop It seine Dateien damit und meldet Abweichungen als Reparatur.
