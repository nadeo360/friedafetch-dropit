# Architekturdokumentation (arc42)

[English](architecture.md) · **Deutsch**

Dieses Dokument beschreibt die Architektur von **Frieda Drop It** (`friedafetch_dropit`), der Erweiterung von
[Frieda](https://github.com/nadeo360/friedafetch) für Löschanträge an Datenhändler, nach der Vorlage
[arc42](https://arc42.org). Stand: Drop It 0.3.1 (Dezember 2026), Frieda 3.0.1.

---

## 1. Einführung und Ziele

### 1.1 Aufgabenstellung

Datenhändler, Adresshändler und Werbedaten-Firmen sammeln und verkaufen Daten über Menschen. Die DSGVO gibt jedem das
Recht auf Löschung (Art. 17), Widerspruch (Art. 21) und Auskunft (Art. 15), mit einer Antwortfrist von einem Monat
(Art. 12 Abs. 3). Dienste wie Incogni setzen diese Rechte gegen Gebühr für einen um. Drop It macht dasselbe im
eigenen Home Assistant:

- eine gepflegte Liste von Firmen aus offenen Quellen,
- Anträge in Runden, verschickt über das Mailkonto eines Frieda-Kontos (jeder Anbieter, den Frieda kennt),
- Fristen, Erinnerungen und ein Beschwerde-Entwurf,
- Erkennen von Antworten und Rückläufern,
- regelmäßige Wiederholung,
- ein Panel, Entitäten und Ereignisse für die Übersicht und eigene Automationen.

### 1.2 Qualitätsziele

| Priorität | Ziel | Bedeutung |
|---|---|---|
| 1 | Sicherheit vor Fehlversand | Kein Brief verlässt Home Assistant, den der Nutzer nicht bewusst freigegeben hat; nie an falsche Empfänger, nie in Massen |
| 2 | Datensparsamkeit | Nur die nötigen Angaben in Briefen; nichts Persönliches in Diagnose, Logs, Ereignissen |
| 3 | Nachvollziehbarkeit | Zu jeder Firma ist sichtbar, was wann gesendet und empfangen wurde |
| 4 | Einheitliche Bedienung | Panel mit der Frieda-Design-Bibliothek, wie Frieda und Frieda Postfach |
| 5 | Wartbarkeit der Liste | Firmenliste reproduzierbar aus Quellen gebaut, als Diff prüfbar |

### 1.3 Stakeholder

| Rolle | Erwartung |
|---|---|
| Nutzer (Admin der Home-Assistant-Instanz) | Weniger Daten bei Händlern, ohne jeden Brief selbst zu schreiben |
| Angeschriebene Firmen | Klare, vollständige, zuordenbare Anträge mit Zeichen |
| Aufsichtsbehörden | Bei Beschwerden eine saubere Darstellung mit Daten und Zeichen |

## 2. Randbedingungen

- Home Assistant 2026.10+, Custom Integration ohne eigene Python-Abhängigkeiten.
- Abhängig von Frieda ≥ 3.0 (Erweiterungs-Schnittstelle, `mail_factory`, Anzeigenamen), wie Frieda Postfach.
- SMTP/IMAP des Anbieters des Kontos (iCloud, Gmail, Telekom, GMX … oder jeder IMAP-Server) über Frieda; keine
  eigenen Zugangsdaten.
- Nur Quellen mit Lizenzen, die eine Weitergabe im MIT-Projekt erlauben (CC0, amtliche Daten).
- Veröffentlicht wie die anderen Frieda-Module: `scripts/release.py`, signiertes ZIP, `integrity.json`, Marketplace (HACS).

## 3. Kontextabgrenzung

### 3.1 Fachlicher Kontext

```
             Nutzer (Admin)
                  │ Angaben, Runde starten, Ergebnisse festhalten
                  ▼
        ┌────────────────────┐   Anträge, Erinnerungen   ┌─────────────────────┐
        │  Frieda Drop It    │ ─────────────────────────▶ │ Datenhändler (EU/US)│
        │  (Home Assistant)  │ ◀───────────────────────── │                     │
        └────────────────────┘   Antworten, Rückläufer    └─────────────────────┘
                  │ Beschwerde-Entwurf (Nutzer reicht ein)
                  ▼
        Datenschutz-Aufsichtsbehörde
```

### 3.2 Technischer Kontext

| Partner | Kanal | Inhalt |
|---|---|---|
| Frieda (`friedafetch`) | Python, `ICloudClients` des Kontos | eigene IMAP-Verbindung, `async_send`, `async_search`, `async_get_message` |
| Mail-Anbieter des Kontos | SMTP (TLS oder STARTTLS), IMAP (TLS) über Frieda | Briefe senden, Posteingang lesen |
| Browser (Panel) | Home-Assistant-Websocket, nur Admins | `friedafetch_dropit/state`, `round`, `push`, `mark`, `letter`, `scan`, `sending` (Briefe pro Tag, Testmodus → Optionen), `reply` |
| Automationen | Entitäten, Aktion, Ereignis | Zähler, Button, To-do-Liste, `friedafetch_dropit_event` |
| Quellen der Liste | nur beim Bau (`scripts/build_catalog.py`) | datenanfragen/data (Git), CPPA-Register (CSV) |

## 4. Lösungsstrategie

- **Erweiterung statt Eigenbau:** Versand und Mailzugriff kommen von Frieda; Drop It enthält nur Fachlogik und
  Oberfläche.
- **Eine Zustandsmaschine je Firma** (`campaign.py`), getaktet von zwei Zeitgebern: alle 3 Minuten Fristen und
  höchstens ein Brief, alle 30 Minuten die Suche nach Antworten.
- **Sicherheit durch Voreinstellung:** nichts ohne Runde des Nutzers, Rückfrage, Tageslimit, Versandfenster, feste Empfänger; Testmodus auf Wunsch.
- **Liste als Quellcode, Aktualisierung nur mit Zustimmung:** `data/brokers.json` wird von einem Skript gebaut und
  eingecheckt. Im Panel kann der Nutzer die Liste nach denselben Regeln neu bauen lassen; sie gilt erst, wenn er die
  angezeigten Änderungen übernimmt.

## 5. Bausteinsicht

### 5.1 Ebene 1

```
custom_components/friedafetch_dropit/
├── __init__.py      Einrichtung, Anbindung an Frieda, Zeitgeber, Aktion start_round
├── campaign.py      Zustandsmaschine, Warteschlange, Versand, Fristen, Antworten, Entscheidungen
├── classify.py      feste Regeln für Antworten: Eingangsbestätigung, Ticketnummern, Ergebnis-Vorschlag
├── catalog.py       Firmenliste laden und filtern (Region, Land, Auskunfteien)
├── catalog_build.py Liste aus den Quellen bauen (nur Standardbibliothek; auch vom Skript genutzt)
├── catalog_update.py Aktualisierung: laden, vergleichen, nach Zustimmung übernehmen; gespeicherte Liste
├── letters.py       Briefe als Vorlagen mit Platzhaltern (Löschung/Auskunft, Erinnerung), Beschwerde; Zeichen
├── config_flow.py   Einrichtung (Konto, Person) und Optionen (Person, Firmen, Versand)
├── sensor.py        Zähler: offen, zu erledigen, erledigt, Warteschlange
├── button.py        „Aus!“ – Runde starten
├── todo.py          Aufgaben; Abhaken schließt ab
├── frontend.py      Panel und Websocket-Befehle (nur Admins)
├── diagnostics.py   Diagnose ohne persönliche Daten
├── data/brokers.json
└── frontend/        panel.js, i18n.js, icon.svg (nutzt /friedafetch_static/ui.js)
```

### 5.2 Zustände eines Antrags

```
 new ──Runde──▶ queued ──Versand──▶ sent ──1 Monat──▶ remind ──Versand──▶ reminded ──14 Tage──▶ overdue
  │                                  │                                      │                     │
  │ (nur Formular) ▶ form            └────────── Antwort ──────────────────┴─────▶ answered ◀────┘
  │                                  └────────── Rückläufer ────────────────────▶ failed
  │                                                            Nutzer: done(deleted|no_data|refused|manual)
  └── Nutzer: exclude ▶ excluded                                         │ nach repeat_months
                                                                         └──────────▶ queued
```

`action` setzt der Nutzer, wenn die Firma etwas von ihm braucht. `failed` entsteht auch nach drei Sendefehlern.

## 6. Laufzeitsicht

### 6.1 Eine Runde

1. Der Nutzer drückt „Aus!“ (Panel, Button oder Aktion). `start_round` setzt alle Firmen der Auswahl ohne laufenden
   Antrag auf `queued` (mit Reihenfolge: Europa zuerst); Firmen ohne E-Mail werden zu `form`.
2. Alle 3 Minuten prüft `async_tick`: Fristen, dann – falls nichts blockiert, im Versandfenster und unter dem
   Tageslimit und mindestens zwei Minuten nach dem letzten Brief – genau einen Brief. Vom Nutzer angestoßene Firmen
   gehen vor, dann Erinnerungen, dann die Runde.
3. Der Brief bekommt ein neues Zeichen, geht über Friedas `async_send` (im Testmodus an die eigene Adresse) und
   landet in Friedas „Gesendet“-Ordner. Der Antrag wird `sent` mit Frist +1 Monat.

### 6.2 Antworten und Rückläufer

1. Alle 30 Minuten (und 2 Minuten nach dem Start) sucht `async_scan` in allen Ordnern aus `async_mailboxes()` außer Gesendet, Entwürfe, Ausgang und
   Notizen (mit einem Ordner „Alle Nachrichten“: dieser, Spam und Papierkorb; höchstens 60 Ordner) seit dem ältesten offenen
   Antrag (höchstens 100 Treffer).
2. Eigene Adressen werden übersprungen (Testbriefe). Ein Zeichen im Betreff oder die Domain der Firma (auch
   Subdomain) oder eine gemerkte Ticketnummer der Firma ordnet die Mail zu. `classify.read` liest Betreff, Text und
   Kopfzeilen lokal mit festen Regeln: Eingangsbestätigung (RFC-3834-Kopfzeilen, typische Betreffs, „automatisch“ plus
   „wir melden uns“) → `ack`, Stand bleibt, Ereignis `acknowledged`; sonst → `answered` mit `suggest` (deleted, no_data,
   refused) bzw. `action` bei verify/form, Ereignis `reply`. Ein zweites Mal nur „bestätigungsartig“ formuliert zählt als
   Antwort (Ticketsysteme behalten den Betreff). Ändern sich die Regeln (`classify.RULES`), werden offene Antworten einmal nachgelesen.
3. Absender `mailer-daemon`/`postmaster`: Text holen, Zeichen suchen → `failed` („bounced“).
4. Gesehene Message-IDs werden gemerkt (höchstens 1000), damit nichts doppelt zählt.

### 6.3 Testmodus aus- und einschalten

Der Testmodus ist die Option `test_mode` (Standard aus). Wird er ausgeschaltet, lädt der Eintrag neu, `async_load`
sieht `live` und löscht alle Datensätze mit `test=true` samt Versandzähler, dazu die von einer Testrunde
eingereihten (`queued_test`), damit keine Testrunde echt weiterläuft. Im Echtbetrieb fragt das Panel vor jeder
Runde mit einem Dialog nach.

### 6.4 Einzelne Firma anstoßen

*Jetzt senden* (Websocket `friedafetch_dropit/push`) setzt die Firma auf `queued` mit `priority` und führt sofort
einen Versandschritt aus, außer Sperre, Uhrzeit, Tageslimit oder die zwei Minuten Abstand halten ihn auf. Die Antwort
sagt, ob der Brief raus ist oder worauf er wartet. Laufende Anträge und ausgeschlossene Firmen werden abgewiesen.

### 6.5 Eigene Briefvorlage

Der Reiter *Einstellungen* lädt die Vorlagen (`friedafetch_dropit/templates`), zeigt Standard oder eigene Fassung und
schickt Änderungen an `template_preview` (Beispielfirma, nichts gespeichert) oder `template_save`. `check_template`
prüft Platzhalter, Pflichtblock und Länge; die Vorlage liegt im Store des Kontos und gilt für alle folgenden Briefe.

### 6.6 Firmenliste aktualisieren

1. `catalog_check` lädt das Archiv von datenanfragen.de und die CSV des CPPA-Registers (je höchstens 20 MB), liest im
   Speicher nur `companies/*.json`, baut die Liste mit `catalog_build` und vergleicht: neu, entfallen, geänderte
   Adressen. Weniger als 300 Firmen gelten als Fehler. Das Ergebnis wartet im Speicher.
2. `catalog_apply` übernimmt es: Firmen mit Anträgen aus der alten Liste werden mitgenommen, die Liste wird in
   `.storage/friedafetch_dropit.catalog` gespeichert und allen Konten gegeben (`use_catalog`).
3. Beim Start gilt die gespeicherte Liste, wenn sie nicht älter ist als die mitgelieferte.

## 7. Verteilungssicht

Ein Ordner `custom_components/friedafetch_dropit` neben `friedafetch` in `/config`. Daten: Optionen im
Config-Eintrag, Anträge in `.storage/friedafetch_dropit.<entry_id>`. Statische Dateien unter
`/friedafetch_dropit_static`, Panel `/frieda-drop-it`.

## 8. Querschnittliche Konzepte

### 8.1 Sicherheit

Siehe [SECURITY.md](../SECURITY.md): Rückfrage, optionaler Testmodus, Limits, feste Empfänger, keine Plattformen mit
Nutzerkonten, nur Admins, Diagnose ohne Personendaten, Friedas Schreibschutz wird beachtet.

### 8.2 Persistenz

`Store` je Konto (Version 1, privat) mit `records`, `sent_log` (letzte 24 h), `seen`, `last_scan`, `templates`;
dazu ein gemeinsamer Store `friedafetch_dropit.catalog` mit übernommener Liste und Prüfdatum; verzögertes Speichern (2 s),
sofortiges Speichern beim Entladen. Je Antrag höchstens 30 Verlaufseinträge.

### 8.3 Fehlerbehandlung

Sendefehler pausieren den Versand 30 Minuten und zählen Versuche; nach drei Versuchen `failed`. Fehler der Suche
werden als `last_error` im Panel gezeigt, der nächste Lauf versucht es erneut. Fehlt Frieda, gibt es ein
Repair-Issue.

### 8.4 Bedienoberfläche

Panel mit drei Reitern (Übersicht, Firmen, Aufgaben) aus Friedas Design-Bibliothek (`UI_API` 5): Karten, Tabellen mit
aufklappbaren Zeilen, ⋮-Menüs, Segmentfilter, Paging, Bestätigungsdialog. Keine Hover-Tooltips. Aktualisierung alle
30 Sekunden.

### 8.5 Internationalisierung

Oberfläche und Übersetzungen Deutsch und Englisch. Briefe Deutsch an deutschsprachige Firmen, wenn der Nutzer in DE,
AT oder CH lebt, sonst Englisch.

### 8.6 Test und Qualitätssicherung

pytest mit `pytest-homeassistant-custom-component` gegen die echte Frieda (Symlink), Zustandsmaschine mit
festgelegten Zeitpunkten, Websocket inklusive Admin-Prüfung, Diagnose-Ausblendung, Hypothesis für den Zeichen-Parser;
Ruff mit Bandit-Regeln; Mindestabdeckung in `pyproject.toml`.

## 9. Architekturentscheidungen

| Nr. | Entscheidung | Begründung |
|---|---|---|
| ADR-1 | Eigene Integration statt Modul in Frieda Postfach | Eigener Zweck, eigenes Risiko (Versand in fremdem Namen), eigener Release-Takt |
| ADR-2 | Nur CC0- und amtliche Quellen | CC BY-NC-SA (Optery, BADBOOL) würde die ganze Liste binden |
| ADR-3 | Nur „reine“ Datenhändler-Kategorien | Löschanträge an Plattformen könnten eigene Konten schließen |
| ADR-4 | Auskunfteien nur Auskunft, standardmäßig aus | Löschung selten zulässig; Auskunft ist der sinnvolle erste Schritt |
| ADR-5 | Testmodus optional (Standard aus, seit 0.2); Runden nur auf Knopfdruck mit Rückfrage; Testläufe beim Ausschalten vergessen | Wer die Briefe kennt, muss nicht erst umschalten; kein Massenversand ohne bewusste Entscheidung; kein falscher „gesendet“-Stand |
| ADR-6 | Beschwerden nur als Entwurf | Behörden haben eigene Formulare; die Entscheidung bleibt beim Nutzer |
| ADR-7 | Zuordnung über Zeichen im Betreff, ersatzweise Domain | Robust ohne Inhaltsanalyse; Antworten behalten meist den Betreff |
| ADR-8 | Kein Geburtsdatum, kein Ausweis | Datensparsamkeit; Nachfragen landen als Aufgabe beim Nutzer |
| ADR-9 | Vorlagen mit eigenem Platzhalter-Ersetzen statt `str.format` oder Jinja | Keine Code-Ausführung aus Nutzertext; sechs feste Platzhalter reichen |
| ADR-10 | Listen-Update im Panel, aber nur mit Anzeige der Änderungen und Zustimmung | Aktualität ohne neues Release; Empfänger ändern sich nie unbemerkt |
| ADR-11 | Ein Eintrag je Frieda-Konto, Auswahl im Panel per Dropdown | Getrennte Personen, Limits und Vorlagen; ändernde Befehle fallen nie auf ein anderes Konto zurück |

## 10. Qualitätsanforderungen

| Szenario | Erwartung |
|---|---|
| Nutzer startet eine Runde im Testmodus | Kein Brief an eine Firma; alle an die eigene Adresse, mit Empfänger im Betreff |
| Runde mit 800 Firmen im Echtbetrieb | Höchstens 20 (bzw. Limit) Briefe je 24 h, nur tagsüber |
| SMTP fällt aus | 30 Minuten Pause, nach drei Versuchen `failed`, Rest der Warteschlange läuft danach weiter |
| Nutzer stößt 30 Firmen in einer Minute an | Ein Brief sofort, die anderen mit mindestens zwei Minuten Abstand, im Tageslimit |
| Firma antwortet von einer Ticket-Adresse | Zuordnung über das Zeichen im Betreff |
| Diagnose wird in ein Issue kopiert | Kein Name, keine Anschrift, keine Mailadresse, kein Zeichen |

## 11. Risiken und technische Schulden

- Kontakte in den Quellen veralten; Rückläufer werden sichtbar, aber nicht automatisch korrigiert.
- Antworten ohne Zeichen von fremden Domains werden nicht erkannt.
- Viele US-Firmen antworten nicht auf DSGVO-Anträge; eine Beschwerde gegen sie hat wenig Wirkung.
- Noch keine CI im öffentlichen Repository, kein Release-Skript, keine Browsertests des Panels.

## 12. Glossar

| Begriff | Bedeutung |
|---|---|
| Runde | Einmaliges Einreihen aller Firmen ohne laufenden Antrag |
| Zeichen | Referenz `DI-XXXXXX` im Betreff zur Zuordnung von Antworten |
| Testmodus | Briefe gehen nur an den Nutzer selbst |
| Sperrliste | Interne Liste einer Firma, damit Daten nicht erneut erhoben werden |
