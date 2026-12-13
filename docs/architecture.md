# Architecture documentation (arc42)

**English** · [Deutsch](architecture.de.md)

This document describes the architecture of **Frieda Drop It** (`friedafetch_dropit`), the extension of
[Frieda](https://github.com/nadeo360/friedafetch) for erasure requests to data brokers, following the
[arc42](https://arc42.org) template. Status: Drop It 0.3.1 (December 2026), Frieda 3.0.1.

---

## 1. Introduction and goals

### 1.1 Requirements overview

Data brokers, address brokers and ad-tech data companies collect and sell data about people. The GDPR gives everyone
the right to erasure (Article 17), to object (Article 21) and of access (Article 15), with a one-month deadline for the
answer (Article 12(3)). Services such as Incogni exercise these rights for a fee. Drop It does the same inside your own
Home Assistant:

- a maintained list of companies from open sources,
- requests in rounds, sent through the mail account of a Frieda account (any provider Frieda supports),
- deadlines, reminders and a complaint draft,
- recognising replies and bounces,
- regular repetition,
- a panel, entities and events for the overview and your own automations.

### 1.2 Quality goals

| Priority | Goal | Meaning |
|---|---|---|
| 1 | Safety against wrong sending | No letter leaves Home Assistant that the user has not knowingly released; never to wrong recipients, never in bulk |
| 2 | Data minimisation | Only the necessary details in letters; nothing personal in diagnostics, logs or events |
| 3 | Traceability | For every company it is visible what was sent and received when |
| 4 | Consistent use | Panel built with the Frieda design library, like Frieda and Frieda Postfach |
| 5 | Maintainable list | Company list built reproducibly from its sources, reviewable as a diff |

### 1.3 Stakeholders

| Role | Expectation |
|---|---|
| User (admin of the Home Assistant instance) | Less data held by brokers, without writing every letter |
| Companies written to | Clear, complete requests with a reference they can match |
| Supervisory authorities | For complaints, a clean account with dates and references |

## 2. Constraints

- Home Assistant 2026.10+, custom integration without Python requirements of its own.
- Depends on Frieda ≥ 3.0 (extension interface, `mail_factory`, display names), like Frieda Postfach.
- SMTP/IMAP of the account's provider (iCloud, Gmail, Telekom, GMX … or any IMAP server) through Frieda; no
  credentials of its own.
- Only sources whose licences allow redistribution in an MIT project (CC0, public records).
- Released like the other Frieda modules: `scripts/release.py`, a signed zip, `integrity.json`, Marketplace (HACS).

## 3. Context and scope

### 3.1 Business context

```
             User (admin)
                  │ details, start a round, record outcomes
                  ▼
        ┌────────────────────┐   requests, reminders     ┌─────────────────────┐
        │  Frieda Drop It    │ ─────────────────────────▶ │ Data brokers (EU/US)│
        │  (Home Assistant)  │ ◀───────────────────────── │                     │
        └────────────────────┘   replies, bounces         └─────────────────────┘
                  │ complaint draft (the user lodges it)
                  ▼
        Data protection supervisory authority
```

### 3.2 Technical context

| Partner | Channel | Content |
|---|---|---|
| Frieda (`friedafetch`) | Python, the account's `ICloudClients` | own IMAP connection, `async_send`, `async_search`, `async_get_message` |
| Mail provider of the account | SMTP (TLS or STARTTLS), IMAP (TLS) through Frieda | sending letters, reading the inbox |
| Browser (panel) | Home Assistant websocket, admins only | `friedafetch_dropit/state`, `round`, `push`, `mark`, `letter`, `scan`, `sending` (letters per day, test mode → options), `reply` |
| Automations | entities, action, event | counters, button, to-do list, `friedafetch_dropit_event` |
| Sources of the list | only when building (`scripts/build_catalog.py`) | datenanfragen/data (Git), CPPA registry (CSV) |

## 4. Solution strategy

- **Extension rather than a new stack:** sending and mail access come from Frieda; Drop It holds only the domain logic
  and the user interface.
- **One state machine per company** (`campaign.py`), driven by two timers: every 3 minutes deadlines and at most one
  letter, every 30 minutes the search for replies.
- **Safe by default:** nothing without a round started by the user, a confirmation, daily limit, sending window, fixed recipients; test mode on request.
- **The list as source code, updates only with consent:** `data/brokers.json` is built by a script and checked in. In
  the panel the user can have the list rebuilt by the same rules; it applies only once they accept the changes
  shown.

## 5. Building block view

### 5.1 Level 1

```
custom_components/friedafetch_dropit/
├── __init__.py      setup, attaching to Frieda, timers, action start_round
├── campaign.py      state machine, queue, sending, deadlines, replies, decisions
├── classify.py      fixed rules for replies: confirmation of receipt, ticket numbers, suggested outcome
├── catalog.py       load and filter the company list (region, country, credit agencies)
├── catalog_build.py build the list from its sources (stdlib only; also used by the script)
├── catalog_update.py update: download, compare, apply after consent; the stored list
├── letters.py       letters as templates with placeholders (erasure/access, reminder), complaint; reference
├── config_flow.py   setup (account, person) and options (person, companies, sending)
├── sensor.py        counters: open, to do, settled, queue
├── button.py        "Drop it!" – start a round
├── todo.py          tasks; ticking one off settles it
├── frontend.py      panel and websocket commands (admins only)
├── diagnostics.py   diagnostics without personal data
├── data/brokers.json
└── frontend/        panel.js, i18n.js, icon.svg (uses /friedafetch_static/ui.js)
```

### 5.2 States of a request

```
 new ──round──▶ queued ──send──▶ sent ──1 month──▶ remind ──send──▶ reminded ──14 days──▶ overdue
  │                               │                                    │                     │
  │ (web form only) ▶ form        └──────────── reply ─────────────────┴─────▶ answered ◀───┘
  │                               └──────────── bounce ──────────────────────▶ failed
  │                                                  user: done(deleted|no_data|refused|manual)
  └── user: exclude ▶ excluded                                       │ after repeat_months
                                                                     └──────────▶ queued
```

The user sets `action` when the company needs something from them. `failed` also follows three send errors.

## 6. Runtime view

### 6.1 A round

1. The user presses "Drop it!" (panel, button or action). `start_round` sets every company in the selection without a
   running request to `queued` (in order: Europe first); companies without an e-mail address become `form`.
2. Every 3 minutes `async_tick` checks the deadlines and then – unless something blocks, within the sending window and
   under the daily limit and at least two minutes after the last letter – sends exactly one letter. Companies the
   user pushed come first, then reminders, then the round.
3. The letter gets a new reference, goes out through Frieda's `async_send` (in test mode to the user's own address)
   and is stored in Frieda's "Sent" folder. The request becomes `sent` with a deadline one month later.

### 6.2 Replies and bounces

1. Every 30 minutes (and 2 minutes after start) `async_scan` searches every folder of `async_mailboxes()` except sent mail, drafts, the outbox and notes (with an "all mail"
   folder: that one, spam and trash; at most 60 folders) since the oldest open request (at most
   100 hits).
2. The user's own addresses are skipped (test letters). A reference in the subject or the company's domain (also a
   subdomain) or a remembered ticket number of the company matches the mail. `classify.read` reads subject, text and
   headers locally with fixed rules: confirmation of receipt (RFC 3834 headers, typical subjects, "automatic" plus "we
   will get back to you") → `ack`, the status stays, event `acknowledged`; otherwise → `answered` with `suggest`
   (deleted, no_data, refused), or `action` for verify/form, event `reply`. A second mail only worded like a
   confirmation counts as the answer (ticket systems keep the subject). When the rules change (`classify.RULES`), open replies are read once more.
3. Sender `mailer-daemon`/`postmaster`: fetch the text, look for the reference → `failed` ("bounced").
4. Seen Message-IDs are remembered (at most 1000) so nothing counts twice.

### 6.3 Switching test mode off and on

Test mode is the option `test_mode` (off by default). When it is switched off, the entry reloads, `async_load` sees
`live` and deletes every record with `test=true` together with the send counter, and the ones a test round queued
(`queued_test`), so no test round carries on for real. In live mode the panel asks with a
dialog before every round.

### 6.4 Pushing a single company

*Send now* (websocket `friedafetch_dropit/push`) sets the company to `queued` with `priority`, then runs one send step
at once unless the block, the hours, the daily limit or the two-minute gap hold it back. The answer says whether the
letter went out or what it waits for. Running requests and excluded companies are refused.

### 6.5 An own letter template

The *Settings* tab loads the templates (`friedafetch_dropit/templates`), shows the standard or the own version and sends
changes to `template_preview` (example company, nothing stored) or `template_save`. `check_template` checks
placeholders, the required block and the length; the template lives in the account's store and applies to every
following letter.

### 6.6 Updating the company list

1. `catalog_check` downloads the datenanfragen.de archive and the CPPA registry CSV (at most 20 MB each), reads only
   `companies/*.json` in memory, builds the list with `catalog_build` and compares: new, dropped, changed addresses.
   Fewer than 300 companies count as a fault. The result waits in memory.
2. `catalog_apply` applies it: companies with requests are carried over from the old list, the list is stored in
   `.storage/friedafetch_dropit.catalog` and handed to every account (`use_catalog`).
3. At start the stored list is used unless it is older than the shipped one.

## 7. Deployment view

One folder `custom_components/friedafetch_dropit` next to `friedafetch` in `/config`. Data: options in the config
entry, requests in `.storage/friedafetch_dropit.<entry_id>`. Static files under `/friedafetch_dropit_static`, panel at
`/frieda-drop-it`.

## 8. Cross-cutting concepts

### 8.1 Security

See [SECURITY.md](../SECURITY.md): confirmation, optional test mode, limits, fixed recipients, no platforms with user accounts,
admins only, diagnostics without personal data, Frieda's read-only mode is respected.

### 8.2 Persistence

`Store` per account (version 1, private) with `records`, `sent_log` (last 24 h), `seen`, `last_scan`, `templates`;
plus a shared store `friedafetch_dropit.catalog` with the applied list and the date of the last check; delayed saving (2 s), saved at
once when unloading. At most 30 history entries per request.

### 8.3 Error handling

Send errors pause sending for 30 minutes and count attempts; after three attempts `failed`. Errors of the search are
shown as `last_error` in the panel and the next run tries again. Without Frieda there is a repair issue.

### 8.4 User interface

Panel with three tabs (Overview, Companies, Tasks) built from Frieda's design library (`UI_API` 5): cards, tables with
expandable rows, ⋮ menus, segment filters, paging, confirmation dialog. No hover tooltips. Refreshes every 30 seconds.

### 8.5 Internationalisation

User interface and translations in German and English. Letters in German to German-speaking companies when the user
lives in DE, AT or CH, English otherwise.

### 8.6 Testing and quality assurance

pytest with `pytest-homeassistant-custom-component` against the real Frieda (symlink), the state machine at fixed
points in time, websocket including the admin check, redaction of diagnostics, Hypothesis for the reference parser;
Ruff with the bandit rules; coverage floors in `pyproject.toml`.

## 9. Architecture decisions

| No. | Decision | Reason |
|---|---|---|
| ADR-1 | Its own integration rather than a module of Frieda Postfach | Own purpose, own risk (sending in someone's name), own release cycle |
| ADR-2 | Only CC0 and public-record sources | CC BY-NC-SA (Optery, BADBOOL) would bind the whole list |
| ADR-3 | Only "pure" data broker categories | Erasure requests to platforms could close the user's own accounts |
| ADR-4 | Credit agencies get access requests only, off by default | Erasure is rarely allowed; access is the sensible first step |
| ADR-5 | Test mode optional (off by default since 0.2); rounds only at the push of a button, with a confirmation; test runs forgotten when it is switched off | Who knows the letters need not switch first; no bulk sending without a conscious decision; no false "sent" status |
| ADR-6 | Complaints only as drafts | Authorities have their own forms; the decision stays with the user |
| ADR-7 | Matching by the reference in the subject, else by domain | Robust without analysing content; replies usually keep the subject |
| ADR-8 | No date of birth, no ID document | Data minimisation; requests for more become a task for the user |
| ADR-9 | Templates with an own placeholder substitution instead of `str.format` or Jinja | No code runs from user text; six fixed placeholders are enough |
| ADR-10 | List update in the panel, but only with the changes shown and the user's consent | Current data without a new release; recipients never change unnoticed |
| ADR-11 | One entry per Frieda account, chosen in the panel by a dropdown | Separate persons, limits and templates; changing commands never fall back to another account |

## 10. Quality requirements

| Scenario | Expectation |
|---|---|
| The user starts a round in test mode | No letter to any company; all to the user's own address, with the recipient in the subject |
| A round with 800 companies in live mode | At most 20 (or the limit) letters per 24 h, by day only |
| SMTP is down | 30-minute pause, `failed` after three attempts, the rest of the queue goes on afterwards |
| The user pushes 30 companies within a minute | One letter at once, the others at least two minutes apart, within the daily limit |
| A company answers from a ticket address | Matched by the reference in the subject |
| Diagnostics are pasted into an issue | No name, no address, no e-mail address, no reference |

## 11. Risks and technical debt

- Contacts in the sources go stale; bounces become visible but are not corrected automatically.
- Replies without a reference from foreign domains are not recognised.
- Many US companies do not answer GDPR requests; a complaint against them has little effect.
- No CI in a public repository yet, no release script, no browser tests of the panel.

## 12. Glossary

| Term | Meaning |
|---|---|
| Round | Queuing, once, every company without a running request |
| Reference | `DI-XXXXXX` in the subject, to match replies |
| Test mode | Letters go to the user only |
| Suppression list | A company's internal list so data is not collected again |
