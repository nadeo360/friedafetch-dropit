<p align="center">
  <img src="https://raw.githubusercontent.com/nadeo360/friedafetch-dropit/main/assets/logo@2x.png" alt="Frieda Drop It!" width="620">
</p>

<p align="center">
  <a href="https://github.com/nadeo360/friedafetch-dropit/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/nadeo360/friedafetch-dropit/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://github.com/nadeo360/friedafetch-dropit/actions/workflows/validate.yml"><img alt="hassfest & HACS" src="https://github.com/nadeo360/friedafetch-dropit/actions/workflows/validate.yml/badge.svg"></a>
  <a href="https://github.com/nadeo360/friedafetch-dropit/actions/workflows/security.yml"><img alt="Security checks" src="https://github.com/nadeo360/friedafetch-dropit/actions/workflows/security.yml/badge.svg"></a>
  <a href="https://github.com/nadeo360/friedafetch-dropit/releases"><img alt="Release" src="https://img.shields.io/github/v/release/nadeo360/friedafetch-dropit?display_name=tag"></a>
  <a href="https://github.com/nadeo360/friedafetch-dropit/blob/main/LICENSE"><img alt="MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a>
</p>

<p align="center"><b>English</b> · <a href="https://github.com/nadeo360/friedafetch-dropit/blob/main/README.de.md">Deutsch</a></p>

# Frieda Drop It! – erasure requests to data brokers for Frieda

**Drop It** sends GDPR requests in your name to data brokers, address brokers and ad-tech data companies: erasure
(Article 17), objection to direct marketing and profiling (Article 21) and the request to be put on their internal
suppression list. It then keeps track of the deadlines, sends reminders, recognises replies and bounces and gives
you a ready-made complaint draft when a company stays silent. In scope it resembles services such as Incogni, but it
runs entirely in your Home Assistant.

Drop It is an extension of [Frieda](https://github.com/nadeo360/friedafetch) and sends the letters through the mail
account of a Frieda account – at iCloud, Gmail, Telekom, GMX, WEB.DE, Posteo, mailbox.org or any other provider
Frieda connects to. No second password is needed.

> **Nothing goes out on its own:** Drop It sends letters only when you start a round in the panel (it asks once
> more) or push a single company. For trying it out there is a **test mode** in the options: every letter then goes
> to you only, with the real recipient in the subject.

## What Drop It does

1. **Company list.** About 850 companies from two open sources:
   - the [datenanfragen.de](https://github.com/datenanfragen/data) database (CC0): European address brokers, ad-tech
     data companies and credit agencies with their privacy contact;
   - the [California Data Broker Registry](https://cppa.ca.gov/data_broker_registry/) (public record): about 530 US
     data brokers with their contact address.

   Only companies listed **exclusively** as address brokers, ad data companies or credit agencies are included.
   Platforms where you may have an account (Google, Payback, comparison portals, shops) are left out on purpose: an
   erasure request there could close your account.
2. **Start a round ("Drop it!").** Every company in your selection goes into a queue. Drop It sends at most 20 letters
   a day (adjustable up to 50), one at a time, only between 07:00 and 21:00, so the letters do not look like spam.
3. **Letters.** German to German-speaking companies, English otherwise. Companies outside the EU are reminded of
   Article 3(2) GDPR. **Credit agencies** (such as SCHUFA) only get an access request (Article 15) and are off by
   default: erasure is rarely allowed or wise there. Every letter carries a reference such as `[DI-7K3QPX]` in its
   subject.
4. **Deadlines.** After one month without an answer (Article 12(3) GDPR) a reminder with a further 14 days goes out.
   If that is not answered either, a complaint draft for the supervisory authority is ready. You lodge it yourself;
   Drop It never sends complaints.
5. **Replies.** Every 30 minutes Drop It looks into every folder – inbox, spam, trash and own folders rules move
   mail into; not sent mail, drafts and the outbox (at Gmail, "All Mail", spam and trash are enough): it recognises replies by the reference in the subject or
   by the company's domain, by the company's ticket number or, for bounces, by the reference in the returned letter.
   Drop It reads matched mails locally with fixed rules (no AI, nothing leaves Home Assistant):
   - **Confirmations of receipt** from ticket systems ("Request received", "your message has been received and is logged
     under ticket number …", mails flagged as automatic) show **Receipt confirmed**. The request keeps running, deadline and reminder stay, and Drop
     It remembers the ticket number for later replies.
   - For **real answers** Drop It suggests an outcome – "deleted", "no data" or "refused" – which you apply with one
     click after a quick read. If the company wants a confirmation (link, ID) or points to a form or an opt-out page, the company goes to
     **Needs you**. Drop It never clicks links and never settles anything on its own.

   **Read reply** and **Read confirmation** show you the mail as plain text – fetched from the mailbox right then,
   found again even if you moved it since. Only sender, subject, ticket number and suggestion are stored.
6. **Repeat.** Many brokers buy data again. Settled companies automatically get a new letter after 6 months
   (adjustable, 0 = never).

## The Frieda family

| Module | What for |
|---|---|
| [**Frieda**](https://github.com/nadeo360/friedafetch) (`friedafetch`) | MCP connector: gives AI assistants controlled access to mail, calendars, contacts and notes – at iCloud, Gmail, Telekom, GMX, WEB.DE, Posteo, mailbox.org or any IMAP provider. The base of the extensions. |
| [**Frieda Postfach**](https://github.com/nadeo360/friedafetch-mail) (`friedafetch_mail`) | Inbox automation: rules with push, receipts, parcels, the daily overview, optional AI sorting. |
| [**Frieda Drop It!**](https://github.com/nadeo360/friedafetch-dropit) (`friedafetch_dropit`) | GDPR erasure requests to data brokers: sending in rounds, deadlines, reminders, complaint drafts. |

All three install through the Marketplace (HACS). The extensions attach to an account you set up in Frieda, use its
connection and show the same account switch in their panels, with the names from Frieda.

## Requirements

- Home Assistant 2026.10 or later
- **Frieda 3.0 or later** (`friedafetch`; with an older version a repair asks for the update) with an account that
  has e-mail switched on. Drop It uses its connection and never asks for a login or password itself. If the account
  is read-only, Drop It sends nothing. Frieda accounts without Drop It show up in the panel's account switch with
  *Set up*.

## Installation

1. Home Assistant 2026.11 or later: [open this repository in the Marketplace](https://my.home-assistant.io/redirect/hacs_repository/?owner=nadeo360&repository=friedafetch-dropit&category=integration) or Settings → Marketplace → **Add from link** and enter `nadeo360/friedafetch-dropit`. Before 2026.11: HACS → ⋮ → Custom repositories → `https://github.com/nadeo360/friedafetch-dropit`, type *Integration*.
2. Download **Frieda Drop It!** and restart Home Assistant.
3. Settings → Devices & services → Add integration → **Frieda Drop It!**, choose the Frieda account and enter your
   details.

**By hand:** unpack the zip of a [release](https://github.com/nadeo360/friedafetch-dropit/releases) into
`/config/custom_components/friedafetch_dropit/` and restart. `scripts/verify_release.sh` checks its checksum and
signed provenance (Sigstore) first. On start Drop It compares its files with the list in the release and raises a
repair when something is missing or does not match.

## Setup and options

| Section | Setting | Default |
|---|---|---|
| Personal details | Name, address, former addresses, further e-mail addresses, country | – |
| Which companies | Europe, USA, credit agencies, repeat after … months | on, on, off, 6 |
| Sending and test mode | Test mode (letters to me only), letters per day (1–50) | off, 20 |

You can also set letters per day and test mode right in the panel under **Settings → Sending**, for each account on
its own. Fewer letters a day look less conspicuous; the round takes longer.

Give only what the companies need to find your data. Drop It deliberately does not ask for a date of birth: if a
company asks for it, you decide case by case.

**Test mode (optional).** Switched on (panel or options), every letter goes to the address of the Frieda account, marked
`[TEST → recipient@company]` in the subject – a good way to check letters and templates on yourself first. When you
switch it off again, Drop It forgets all test runs – including the companies a test round still had in the queue –,
so nothing counts as sent that never reached a company and no test run carries on for real. Without
test mode the panel asks once more before every round whether real letters should go out.

## Panel

**Frieda Drop It!** appears in the sidebar (admins only), built with the Frieda design library. If you set up Drop It
for several Frieda accounts (one entry per account), choose the account in the dropdown at the top right.

- **Overview:** status as a ring chart, key figures, the button *Drop it! – start a round*, *Look for replies*, the
  **queue** in the order the letters go out (with the reason when nothing can go right now) and the next
  **deadlines**.
- **Companies:** every company with search, filters by status and region and expandable rows with their history.
  There you preview every letter, record the outcome (*Data erased*, *No data held*, *Refused*), reset or exclude a
  company. *Send now* puts a single company at the front of the queue and sends its letter at once, as long as the
  daily limit, the sending hours and the two-minute gap between letters allow it; otherwise it goes out first as soon
  as they do. A good way to try test mode with one letter instead of a whole round.
- **Tasks:** what Drop It cannot do alone: reviewing replies, web forms, proof of identity, complaints.
- **Settings:**
  - **Letter templates:** subject and text of the erasure request, the access request and the reminder, each in
    German and English, adjustable per account. Placeholders such as `{company}`, `{name}`, `{identity}` (name,
    addresses, e-mail addresses), `{territorial}` (the Article 3(2) GDPR paragraph for companies outside the EU),
    `{ref}` and `{sent_date}` are inserted with a click. `{identity}` must stay in requests; Drop It always adds the
    reference `[DI-…]` to the subject. The preview shows the letter to an example company with your details.
    *Restore standard* brings back the shipped text.
  - **Company list:** date, number, origin and last check. *Check for an update* loads both sources again, builds the
    list by the same rules and shows what is new, what drops out and which addresses change. Only *Apply* makes it
    the list in use, for all accounts. Companies with a running request always stay.

## Entities and events

| Entity | Meaning |
|---|---|
| `sensor.drop_it_…_open_requests` | Sent requests waiting for an answer |
| `sensor.drop_it_…_to_do` | Replies, web forms, bounces, complaints |
| `sensor.drop_it_…_settled` | Settled requests |
| `sensor.drop_it_…_queue` | Letters still to go out |
| `button.drop_it_…_drop_it_start_a_round` | Starts a round |
| `todo.drop_it_…_tasks` | Tasks; ticking one off settles the request ("settled by hand") |

Action `friedafetch_dropit.start_round` (admins only). Event `friedafetch_dropit_event` with `type` = `reply`,
`acknowledged`, `overdue`, `failed` or `round_done` and the company's name, for your own automations. Personal data is never part of
the event.

## Limits

- The GDPR applies to US companies only as far as they process data of people in the EU. Not all of them answer. The
  US laws (CCPA, California's deletion platform DROP) apply to residents of California only.
- Companies that take requests only through web forms or want an ID document become a task for you.
- Whether a reply means "erased" or "refused" is your call. Drop It does not interpret replies.
- Every provider limits sending per day (iCloud about 1,000 messages, Gmail about 500, others often fewer). Drop It
  stays far below that (20 a day by default, at most 50, at least two minutes apart), so your normal mail keeps
  working. Bounces from outdated addresses become
  tasks; many of them in a short time would be the bigger risk for the account's reputation than the number.
- In test mode a full round also sends up to the daily limit, but to yourself – for a first try, push single
  companies instead.
- Drop It is not legal advice.

## Security and privacy

See [SECURITY.md](https://github.com/nadeo360/friedafetch-dropit/blob/main/SECURITY.md). In short: your details stay in Home Assistant and are hidden in diagnostics. Letters
go only to addresses from the company list (shipped, or an update you applied after reviewing it), never to addresses
taken from incoming mail. All panel commands, the action, the button and ticking off a task are for admins only;
the task list names the company, never the subject of its reply.

## Development

How to report bugs, suggest ideas and send pull requests: [CONTRIBUTING.md](https://github.com/nadeo360/friedafetch-dropit/blob/main/CONTRIBUTING.md).
The architecture is described in the arc42 document [docs/architecture.md](https://github.com/nadeo360/friedafetch-dropit/blob/main/docs/architecture.md).

```bash
git clone https://github.com/nadeo360/friedafetch ../friedafetch            # Frieda for the tests
ln -s ../../friedafetch/custom_components/friedafetch custom_components/friedafetch
uv pip install -r requirements/test.txt -r requirements/lint.txt            # Python 3.14
pytest -q && ruff check custom_components tests scripts tools
python3 scripts/build_catalog.py --fetch       # rebuild the company list
python scripts/build_icons.py                  # icons and logos from the SVGs (resvg-py, pillow)
```

Releases are built by `scripts/release.py` (as for Frieda and Frieda Postfach): every CI check locally first, then
`main` and the tag, the zip with signed provenance and a check of the finished zip.

## Use of AI

This project was developed with the help of AI tools (Claude). Code, texts and letters were reviewed before they were
added.

## Legal notices

See [NOTICE.md](https://github.com/nadeo360/friedafetch-dropit/blob/main/NOTICE.md): origin and licences of the company list, liability, trademarks.

## Licence

MIT, see [LICENSE](https://github.com/nadeo360/friedafetch-dropit/blob/main/LICENSE). The company list contains data under CC0-1.0 (datenanfragen.de) and public records of
the State of California.
