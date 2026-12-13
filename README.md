<p align="center"><img src="assets/logo.png" alt="Frieda Drop It!" width="520"></p>

*English · [Deutsch](README.de.md)*

# Frieda Drop It – erasure requests to data brokers for Frieda

**Drop It** sends GDPR requests in your name to data brokers, address brokers and ad-tech data companies: erasure
(Article 17), objection to direct marketing and profiling (Article 21) and the request to be put on their internal
suppression list. It then keeps track of the deadlines, sends reminders, recognises replies and bounces and gives
you a ready-made complaint draft when a company stays silent. In scope it resembles services such as Incogni, but it
runs entirely in your Home Assistant.

Drop It is an extension of [Frieda](https://github.com/nadeo360/friedafetch) and sends the letters through the
iCloud mail account of a Frieda account. No second password is needed.

> **Status: local test version (0.1.0).** Not published yet. **Test mode** is on at first: every letter then goes to
> you only, with the real recipient in the subject.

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
5. **Replies.** Every 30 minutes Drop It looks into the inbox: it recognises replies by the reference in the subject or
   by the company's domain, and bounces by the reference in the returned letter. Only sender and subject are read;
   Drop It opens the content only of bounces, to find the reference.
6. **Repeat.** Many brokers buy data again. Settled companies automatically get a new letter after 6 months
   (adjustable, 0 = never).

## Requirements

- Home Assistant 2026.10 or later
- [Frieda](https://github.com/nadeo360/friedafetch) 2.0.4 or later with e-mail switched on. If the Frieda account is
  read-only, Drop It sends nothing.

## Installation (local, for testing)

Copy `custom_components/friedafetch_dropit` to `/config/custom_components/` and restart Home Assistant. Then go to
**Settings → Devices & services → Add integration → Frieda Drop It**, choose the Frieda account and enter your
details.

## Setup and options

| Section | Setting | Default |
|---|---|---|
| Personal details | Name, address, former addresses, further e-mail addresses, country | – |
| Which companies | Europe, USA, credit agencies, repeat after … months | on, on, off, 6 |
| Sending and test mode | Send real letters (only with confirmation), letters per day | off, 20 |

Give only what the companies need to find your data. Drop It deliberately does not ask for a date of birth: if a
company asks for it, you decide case by case.

**Test mode.** While it is on, every letter goes to the address of the Frieda account, marked
`[TEST → recipient@company]` in the subject. Switch it off only when the letters are right; a check box has to be
ticked for that. When switching, Drop It forgets all test runs, so nothing counts as sent that never reached a
company.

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
`overdue`, `failed` or `round_done` and the company's name, for your own automations. Personal data is never part of
the event.

## Limits

- The GDPR applies to US companies only as far as they process data of people in the EU. Not all of them answer. The
  US laws (CCPA, California's deletion platform DROP) apply to residents of California only.
- Companies that take requests only through web forms or want an ID document become a task for you.
- Whether a reply means "erased" or "refused" is your call. Drop It does not interpret replies.
- iCloud Mail allows about 1,000 messages a day per account. Drop It stays far below that (20 a day by default, at
  most 50, at least two minutes apart), so your normal mail keeps working. Bounces from outdated addresses become
  tasks; many of them in a short time would be the bigger risk for the account's reputation than the number.
- In test mode a full round also sends up to the daily limit, but to yourself – for a first try, push single
  companies instead.
- Drop It is not legal advice.

## Security and privacy

See [SECURITY.md](SECURITY.md). In short: your details stay in Home Assistant and are hidden in diagnostics. Letters
go only to addresses from the shipped company list, never to addresses taken from incoming mail. All panel commands
and the action are for admins only.

## Development

```bash
ln -s ~/ha-icloud-mcp/custom_components/friedafetch custom_components/friedafetch   # Frieda for the tests
~/ha-icloud-mcp/.venv314/bin/python -m pytest -q
~/ha-icloud-mcp/.venv314/bin/ruff check custom_components tests scripts
python3 scripts/build_catalog.py --fetch       # rebuild the company list
python scripts/build_icons.py                  # icons and logos from the SVGs (resvg-py, pillow)
```

Architecture: [docs/architecture.md](docs/architecture.md).

## Use of AI

This project was developed with the help of AI tools (Claude). Code, texts and letters were reviewed before they were
added.

## Legal notices

See [NOTICE.md](NOTICE.md): origin and licences of the company list, liability, trademarks.

## Licence

MIT, see [LICENSE](LICENSE). The company list contains data under CC0-1.0 (datenanfragen.de) and public records of
the State of California.
