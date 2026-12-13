# Contributing to Frieda Drop It

*Deutsche Fassung weiter unten.*

Thanks for wanting to help! Frieda Drop It is maintained by one person in their spare time – bug reports, ideas and
pull requests are welcome, answers may take a few days.

## Reporting bugs and ideas

- Please include the versions of Frieda Drop It, Frieda and Home Assistant, what you did and what happened.
- A log excerpt helps: **Settings → System → Logs**, filter for `friedafetch_dropit`. Diagnostics of the entry hide
  your name, addresses and e-mail addresses and can be attached.
- **Never post** your name and address, app-specific passwords, the text of replies from companies or references
  (`DI-…`). Remove personal data from logs and screenshots.
- **Security problems do not belong in an issue** – please report them privately as described in
  [SECURITY.md](SECURITY.md).
- Problems with the mail connection or the Frieda panel belong to
  [Frieda](https://github.com/nadeo360/friedafetch/issues).

## Companies in the list

- A wrong or outdated contact: please name the company, the source entry (id such as `da-acme` or `ca-1234`) and
  where the correct contact is published. Fixes for European companies are best made upstream at
  [datenanfragen/data](https://github.com/datenanfragen/data); the list is rebuilt from there.
- New companies are added only from sources whose licence allows redistribution under MIT (CC0, public records).

## Pull requests

- For larger changes please open an issue first.
- Ruff (lint and format) and the test suite must pass. Changes in behaviour come with tests.
- Please update both READMEs and both architecture documents ([docs/architecture.md](docs/architecture.md),
  [docs/architecture.de.md](docs/architecture.de.md)).
- Texts of the setup and options dialogs live in `translations/en.json` and `translations/de.json`; texts of the panel
  in `frontend/i18n.js` – keep both languages in sync.
- Nothing may make letters leave without the user's release: test mode stays the default, the confirmation for live
  mode stays, recipients come only from the list.

---

# Mitwirken an Frieda Drop It

Danke, dass du helfen willst! Frieda Drop It wird von einer Person in der Freizeit gepflegt – Fehlerberichte, Ideen
und Pull Requests sind willkommen, Antworten können ein paar Tage dauern.

## Fehler und Ideen melden

- Nenne bitte die Versionen von Frieda Drop It, Frieda und Home Assistant, was du getan hast und was passiert ist.
- Ein Log-Auszug hilft: **Einstellungen → System → Protokolle**, nach `friedafetch_dropit` filtern. Die Diagnosedaten
  des Eintrags blenden Name, Anschriften und E-Mail-Adressen aus und können angehängt werden.
- **Niemals posten:** Name und Anschrift, App-Passwörter, den Text von Antworten der Firmen oder Zeichen (`DI-…`).
  Entferne persönliche Daten aus Logs und Screenshots.
- **Sicherheitsprobleme gehören nicht in ein Issue** – bitte privat melden, wie in [SECURITY.md](SECURITY.md)
  beschrieben.
- Probleme mit der Mailverbindung oder dem Frieda-Panel gehören zu
  [Frieda](https://github.com/nadeo360/friedafetch/issues).

## Firmen in der Liste

- Ein falscher oder veralteter Kontakt: Nenne bitte die Firma, den Eintrag (z. B. `da-acme` oder `ca-1234`) und wo der
  richtige Kontakt veröffentlicht ist. Korrekturen an europäischen Firmen gehören am besten direkt zu
  [datenanfragen/data](https://github.com/datenanfragen/data); die Liste wird daraus neu gebaut.
- Neue Firmen kommen nur aus Quellen, deren Lizenz die Weitergabe unter MIT erlaubt (CC0, amtliche Daten).

## Pull Requests

- Bei größeren Änderungen bitte zuerst ein Issue öffnen.
- Ruff (Lint und Format) und die Tests müssen durchlaufen. Geändertes Verhalten kommt mit Tests.
- Bitte beide READMEs und beide Architektur-Dokumente aktualisieren.
- Texte der Einrichtungs- und Options-Dialoge stehen in `translations/en.json` und `translations/de.json`, Texte des
  Panels in `frontend/i18n.js` – beide Sprachen gleich halten.
- Nichts darf Briefe ohne Freigabe des Nutzers hinausschicken: Der Testmodus bleibt Standard, die Bestätigung für den
  Echtbetrieb bleibt, Empfänger kommen nur aus der Liste.
